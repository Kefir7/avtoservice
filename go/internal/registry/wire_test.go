package registry

import (
	"bytes"
	"testing"
	"testing/iotest"
)

func TestWire(t *testing.T) {
	var b bytes.Buffer
	if err := writeFrame(&b, Response{"type": "REGISTER", "node_id": "узел"}); err != nil {
		t.Fatal(err)
	}
	r, err := readFrame(&b)
	if err != nil || r.ID != "узел" {
		t.Fatal(r, err)
	}
	for _, data := range [][]byte{{0, 0, 0, 0}, {0, 0, 0, 5, 1}, {1, 0, 0, 0}, {0, 0, 0, 1, 255}} {
		if _, err := readFrame(bytes.NewReader(data)); err == nil {
			t.Fatal(data)
		}
	}
}

func TestFragmentedStatus(t *testing.T) {
	var buf bytes.Buffer
	r := New()
	r.Reply(Request{Type: "REGISTER", Node: Node{Role: "worker", ID: "worker-1"}})
	if err := writeFrame(&buf, r.Reply(Request{Type: "STATUS"})); err != nil {
		t.Fatal(err)
	}
	var s Status
	if err := decodeFrame(iotest.OneByteReader(&buf), &s); err != nil || s.Version != 1 || len(s.Nodes) != 1 || !s.Nodes[0].Alive {
		t.Fatal(s, err)
	}
}
