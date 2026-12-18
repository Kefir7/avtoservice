package registry

import "testing"

func TestAdmin(t *testing.T) {
	path := t.TempDir() + "/config.json"
	r, err := Open(path)
	if err != nil {
		t.Fatal(err)
	}
	n := Node{ID: "ingest-1", Role: "ingest", Host: "localhost", Port: 50051}
	r.Reply(Request{Type: "REGISTER", Node: n})
	for i, args := range [][]string{{"ingest", n.ID, "off"}, {"worker", "w", "off"}, {"report_interval", "3.5"}} {
		if version, err := Change(path, args); err != nil || version != i+2 {
			t.Fatal(version, err)
		}
	}
	if _, err := Change(path, []string{"report_interval", "NaN"}); err == nil {
		t.Fatal("invalid interval accepted")
	}
	reply := r.Reply(Request{Type: "HEARTBEAT", Node: n, Version: 1})
	cfg := reply["config"].(Config)
	if cfg.Version != 4 || cfg.Report != 3.5 || cfg.enabled(n) || cfg.Worker["w"] {
		t.Fatal(cfg)
	}
	restarted, err := Open(path)
	if err != nil || restarted.config.Version != 4 || restarted.config.enabled(n) {
		t.Fatal(err)
	}
}
