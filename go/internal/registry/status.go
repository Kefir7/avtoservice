package registry

import (
	"errors"
	"net"
	"time"
)

type NodeStatus struct {
	Node
	LastSeen time.Time `json:"last_seen"`
	Alive    bool      `json:"alive"`
	Enabled  bool      `json:"enabled"`
}
type Status struct {
	Type     string       `json:"type"`
	Nodes    []NodeStatus `json:"nodes"`
	Version  int          `json:"config_version"`
	Interval float64      `json:"report_interval"`
}

func FetchStatus(addr string) (Status, error) {
	var s Status
	conn, err := net.DialTimeout("tcp", addr, 2*time.Second)
	if err != nil {
		return s, err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(2 * time.Second))
	if err = writeFrame(conn, Response{"type": "STATUS"}); err != nil {
		return s, err
	}
	if err = decodeFrame(conn, &s); err != nil {
		return s, err
	}
	if s.Type != "STATUS" || s.Nodes == nil {
		return s, errors.New("некорректный ответ реестра")
	}
	return s, nil
}
