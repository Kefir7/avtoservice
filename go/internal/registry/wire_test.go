package registry

import (
	"bytes"
	"testing"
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
