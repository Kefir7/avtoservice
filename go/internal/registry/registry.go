package registry

import (
	"sort"
	"strings"
	"sync"
	"time"
)

type Config struct {
	Version   int             `json:"version"`
	Heartbeat float64         `json:"heartbeat_interval"`
	Report    float64         `json:"report_interval"`
	Ingest    map[string]bool `json:"ingest_enabled"`
	Worker    map[string]bool `json:"worker_enabled"`
}

func defaults() Config { return Config{1, 2, 60, map[string]bool{}, map[string]bool{}} }

type entry struct {
	Node
	seen time.Time
}
type Registry struct {
	path   string
	mu     sync.Mutex
	nodes  map[string]entry
	config Config
	now    func() time.Time
}

func New() *Registry {
	return &Registry{nodes: make(map[string]entry), config: defaults(), now: time.Now}
}
func validRole(role string) bool {
	switch role {
	case "client", "ingest", "worker", "report_service", "xlsx_writer":
		return true
	}
	return false
}
func failure(msg string) Response { return Response{"type": "ERROR", "message": msg} }
func (r *Registry) Reply(q Request) Response {
	r.mu.Lock()
	defer r.mu.Unlock()
	now := r.now()
	if r.path != "" {
		if next, err := readConfig(r.path); err == nil && next.Version > r.config.Version {
			r.config = next
		}
	}
	cfg := r.config
	ttl := time.Duration(cfg.Heartbeat * 3 * float64(time.Second))
	alive := func(e entry) bool { return now.Sub(e.seen) <= ttl }
	switch q.Type {
	case "STATUS":
		nodes := []NodeStatus{}
		for _, e := range r.nodes {
			nodes = append(nodes, NodeStatus{e.Node, e.seen, alive(e), cfg.enabled(e.Node)})
		}
		sort.Slice(nodes, func(i, j int) bool { return nodes[i].ID < nodes[j].ID })
		return Response{"type": "STATUS", "nodes": nodes, "config_version": cfg.Version, "report_interval": cfg.Report}
	case "HEARTBEAT":
		e, ok := r.nodes[q.ID]
		if !ok || !alive(e) {
			return failure("Требуется регистрация")
		}
		e.seen = now
		r.nodes[q.ID] = e
		result := Response{"type": "HEARTBEAT_ACK", "config_version": cfg.Version}
		if q.Version != cfg.Version {
			result["config"] = cfg
		}
		return result
	case "REGISTER":
		if strings.TrimSpace(q.ID) == "" || !validRole(q.Role) {
			return failure("Некорректная регистрация")
		}
		if q.Role == "ingest" && (strings.TrimSpace(q.Host) == "" || q.Port < 1 || q.Port > 65535) {
			return failure("Укажите адрес ingest")
		}
		r.nodes[q.ID] = entry{q.Node, now}
		return Response{"type": "REGISTER_OK", "config_version": cfg.Version, "config": cfg}
	case "LIST":
		if !validRole(q.Role) {
			return failure("Некорректная роль")
		}
		nodes := []Node{}
		for _, e := range r.nodes {
			if alive(e) && e.Role == q.Role && cfg.enabled(e.Node) {
				nodes = append(nodes, e.Node)
			}
		}
		sort.Slice(nodes, func(i, j int) bool { return nodes[i].ID < nodes[j].ID })
		return Response{"type": "NODES", "nodes": nodes}
	}
	return failure("Неизвестная команда")
}
