package dashboard

import (
	"github.com/gorilla/websocket"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestBroadcast(t *testing.T) {
	live := &Live{DB: fakeDB{}}
	server := httptest.NewServer(live)
	defer server.Close()
	check := func(ws *websocket.Conn, kind string, online bool) {
		t.Helper()
		ws.SetReadDeadline(time.Now().Add(3 * time.Second))
		var u update
		if err := ws.ReadJSON(&u); err != nil || u.Type != kind || u.Online != online {
			t.Fatal(u, err)
		}
	}
	clients := make([]*websocket.Conn, 2)
	for i := range clients {
		ws, _, err := websocket.DefaultDialer.Dial("ws"+strings.TrimPrefix(server.URL, "http"), nil)
		if err != nil {
			t.Fatal(err)
		}
		defer ws.Close()
		clients[i] = ws
		check(ws, "snapshot", false)
	}
	if err := live.refresh(nil, nil); err != nil {
		t.Fatal(err)
	}
	if err := live.refresh([]int{1}, nil); err != nil {
		t.Fatal(err)
	}
	live.Offline()
	for _, ws := range clients {
		check(ws, "snapshot", true)
		check(ws, "upsert", true)
		check(ws, "status", false)
	}
}
