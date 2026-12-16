package dashboard

import (
	"context"
	"github.com/gorilla/websocket"
	"lab4.local/autoservice/internal/database"
	"net/http"
	"sync"
	"time"
)

type Live struct {
	DB      Source
	mu      sync.Mutex
	clients map[chan update]bool
	online  bool
}
type update struct {
	Type   string           `json:"type"`
	Rows   []database.Order `json:"rows"`
	Online bool             `json:"online"`
}

func (l *Live) broadcast(u update) {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.online = u.Online
	for c := range l.clients {
		select {
		case c <- u:
		default:
			// A slow reader must reconnect for a fresh snapshot.
			delete(l.clients, c)
			close(c)
		}
	}
}
func (l *Live) Offline() { l.broadcast(update{Type: "status"}) }
func (l *Live) Refresh(ids []int) error {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	rows, err := l.DB.Orders(ctx, ids)
	if err != nil {
		return err
	}
	kind := "upsert"
	if len(ids) == 0 {
		kind = "snapshot"
	}
	l.broadcast(update{kind, rows, true})
	return nil
}
func (l *Live) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	var upgrader websocket.Upgrader
	ws, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		return
	}
	defer ws.Close()
	queue := make(chan update, 32)
	l.mu.Lock()
	if l.clients == nil {
		l.clients = make(map[chan update]bool)
	}
	l.clients[queue] = true
	online := l.online
	l.mu.Unlock()
	defer func() { l.mu.Lock(); delete(l.clients, queue); l.mu.Unlock() }()
	done := make(chan struct{})
	ws.SetReadLimit(1024)
	ws.SetReadDeadline(time.Now().Add(time.Minute))
	ws.SetPongHandler(func(string) error { return ws.SetReadDeadline(time.Now().Add(time.Minute)) })
	go func() {
		defer close(done)
		for {
			if _, _, err := ws.ReadMessage(); err != nil {
				return
			}
		}
	}()
	write := func(u update) error {
		ws.SetWriteDeadline(time.Now().Add(5 * time.Second))
		return ws.WriteJSON(u)
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	rows, err := l.DB.Orders(ctx, nil)
	cancel()
	if err != nil || write(update{"snapshot", rows, online}) != nil {
		return
	}
	ticker := time.NewTicker(20 * time.Second)
	defer ticker.Stop()
	for {
		select {
		case <-done:
			return
		case u, ok := <-queue:
			if !ok || write(u) != nil {
				return
			}
		case <-ticker.C:
			if ws.WriteControl(websocket.PingMessage, nil, time.Now().Add(5*time.Second)) != nil {
				return
			}
		}
	}
}
