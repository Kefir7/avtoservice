package registry

import (
	"testing"
	"time"
)

func TestRegistration(t *testing.T) {
	r := New()
	q := Request{Type: "REGISTER", Node: Node{ID: "b", Role: "ingest"}}
	if r.Reply(q)["type"] != "ERROR" {
		t.Fatal("missing address")
	}
	q.Host = "localhost"
	q.Port = 50051
	for _, id := range []string{"b", "a", "a"} {
		q.ID = id
		if r.Reply(q)["type"] != "REGISTER_OK" {
			t.Fatal(id)
		}
	}
	nodes := r.Reply(Request{Type: "LIST", Node: Node{Role: "ingest"}})["nodes"].([]Node)
	if len(nodes) != 2 || nodes[0].ID != "a" {
		t.Fatal(nodes)
	}
}
func TestExpiry(t *testing.T) {
	r := New()
	now := time.Now()
	r.now = func() time.Time { return now }
	n := Node{Role: "worker", ID: "w"}
	r.Reply(Request{Type: "REGISTER", Node: n})
	now = now.Add(5 * time.Second)
	hb := Request{Type: "HEARTBEAT", Node: n, Version: 1}
	if reply := r.Reply(hb); reply["type"] != "HEARTBEAT_ACK" || reply["config"] != nil {
		t.Fatal(reply)
	}
	now = now.Add(5 * time.Second)
	list := Request{Type: "LIST", Node: n}
	if len(r.Reply(list)["nodes"].([]Node)) != 1 {
		t.Fatal("premature expiry")
	}
	now = now.Add(2 * time.Second)
	if len(r.Reply(list)["nodes"].([]Node)) != 0 || r.Reply(hb)["type"] != "ERROR" {
		t.Fatal("expired node")
	}
}

func TestStatusKeepsMissingNode(t *testing.T) {
	r := New()
	n := Node{ID: "writer", Role: "xlsx_writer"}
	r.Reply(Request{Type: "REGISTER", Node: n})
	r.now = func() time.Time { return time.Now().Add(7 * time.Second) }
	reply := r.Reply(Request{Type: "STATUS"})
	nodes := reply["nodes"].([]NodeStatus)
	if len(nodes) != 1 || nodes[0].Alive || !nodes[0].Enabled {
		t.Fatal(reply)
	}
}
