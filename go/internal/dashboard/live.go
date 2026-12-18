package dashboard

import (
	"context"
	"github.com/gorilla/websocket"
	"lab4.local/autoservice/internal/database"
	"lab4.local/autoservice/internal/rabbitmq"
	"log"
	"net/http"
	"slices"
	"sync"
	"time"
)

type Live struct {
	DB      Source
	history []rabbitmq.Event
	reports []rabbitmq.Event
	mu      sync.Mutex
	clients map[chan update]bool
	online  bool
}
type update struct {
	Events []rabbitmq.Event `json:"events,omitempty"`
	Type   string           `json:"type"`
	Rows   []database.Order `json:"rows"`
	Online bool             `json:"online"`
}

func (l *Live) broadcast(u update) {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.online = u.Online
	for _, event := range u.Events {
		if event.Type == "REPORT_BUILT" {
			l.reports = slices.DeleteFunc(l.reports, func(old rabbitmq.Event) bool { return old.ReportID == event.ReportID })
			l.reports = append(l.reports, event)
			if len(l.reports) > 100 {
				l.reports = l.reports[1:]
			}
		} else {
			l.history = append(l.history, event)
			if len(l.history) > 1000 {
				l.history = l.history[1:]
			}
		}
	}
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
func (l *Live) Handle(event rabbitmq.Event) error {
	if event.Type == "" {
		return l.refresh(nil, nil)
	}
	events := []rabbitmq.Event{event}
	if ids := event.Changed(); len(ids) > 0 {
		return l.refresh(ids, events)
	}
	l.broadcast(update{Type: "event", Online: true, Events: events})
	return nil
}
func (l *Live) refresh(ids []int, events []rabbitmq.Event) error {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	rows, err := l.DB.Orders(ctx, ids)
	if err != nil {
		return err
	}
	kind := "upsert"
	if len(ids) == 0 {
		kind = "snapshot"
		// VPS viewer accounts may have SELECT only on order tables.
		if source, ok := l.DB.(interface {
			RecentReports(context.Context) ([][]byte, error)
		}); ok {
			payloads, err := source.RecentReports(ctx)
			if err != nil {
				log.Print("История Excel недоступна, ожидаем REPORT_BUILT: ", err)
			}
			for _, payload := range payloads {
				if e, ok := rabbitmq.Parse(payload); ok && e.Type == "REPORT_BUILT" {
					events = append(events, e)
				}
			}
		}
	}
	l.broadcast(update{Type: kind, Rows: rows, Online: true, Events: events})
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
	events := slices.Concat(l.history, l.reports)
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
	if err != nil || write(update{Type: "snapshot", Rows: rows, Online: online, Events: events}) != nil {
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
