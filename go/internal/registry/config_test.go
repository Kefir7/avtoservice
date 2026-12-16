package registry

import (
	"os"
	"testing"
)

func TestReload(t *testing.T) {
	path := t.TempDir() + "/registry.json"
	r, err := Open(path)
	if err != nil {
		t.Fatal(err)
	}
	n := Node{ID: "w", Role: "worker"}
	r.Reply(Request{Type: "REGISTER", Node: n})
	for _, data := range []string{`{"version":2,"worker_enabled":{"w":false},"report_interval":12}`, `{`, `{"version":1}`, `{"version":3,"worker_enabled":{"w":null}}`} {
		if err = os.WriteFile(path, []byte(data), 0600); err != nil {
			t.Fatal(err)
		}
		reply := r.Reply(Request{Type: "HEARTBEAT", Node: n, Version: 1})
		if reply["config_version"] != 2 || reply["config"].(Config).Report != 12 || len(r.Reply(Request{Type: "LIST", Node: n})["nodes"].([]Node)) != 0 {
			t.Fatal(reply)
		}
	}
}
