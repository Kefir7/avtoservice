package registry

import (
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"net"
	"time"
	"unicode/utf8"
)

const maxFrame = 10 << 20

type Node struct {
	ID   string `json:"node_id"`
	Role string `json:"role"`
	Host string `json:"host,omitempty"`
	Port int    `json:"port,omitempty"`
}
type Request struct {
	Node
	Type    string `json:"type"`
	Version int    `json:"config_version"`
}
type Response map[string]any

func readFrame(r io.Reader) (Request, error) {
	var req Request
	err := decodeFrame(r, &req)
	return req, err
}
func decodeFrame(r io.Reader, dst any) error {
	var size uint32
	if err := binary.Read(r, binary.BigEndian, &size); err != nil {
		return err
	}
	if size == 0 || size > maxFrame {
		return errors.New("invalid frame size")
	}
	body := make([]byte, size)
	if _, err := io.ReadFull(r, body); err != nil {
		return err
	}
	if !utf8.Valid(body) {
		return errors.New("invalid UTF-8")
	}
	return json.Unmarshal(body, dst)
}

func writeFrame(w io.Writer, msg Response) error {
	body, err := json.Marshal(msg)
	if err != nil {
		return err
	}
	if len(body) > maxFrame {
		return errors.New("response too large")
	}
	if err = binary.Write(w, binary.BigEndian, uint32(len(body))); err != nil {
		return err
	}
	_, err = w.Write(body)
	return err
}
func ServeConn(c net.Conn, reply func(Request) Response) {
	defer c.Close()
	for {
		c.SetReadDeadline(time.Now().Add(5 * time.Minute))
		req, err := readFrame(c)
		if err != nil {
			return
		}
		c.SetWriteDeadline(time.Now().Add(5 * time.Second))
		if writeFrame(c, reply(req)) != nil {
			return
		}
	}
}
