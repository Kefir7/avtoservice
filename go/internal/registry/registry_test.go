package registry

import "testing"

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
