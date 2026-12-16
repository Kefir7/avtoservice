package registry

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
)

// Accept the same registry.json file as the Python test server.
func readConfig(path string) (Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return Config{}, err
	}
	cfg := defaults()
	cfg.Version = 0
	data = bytes.TrimPrefix(data, []byte{0xef, 0xbb, 0xbf})
	// encoding/json otherwise silently accepts null for numeric and boolean values.
	var raw any
	if err = json.Unmarshal(data, &raw); err != nil {
		return cfg, err
	}
	if hasNull(raw) {
		return cfg, errors.New("null в настройках реестра")
	}
	if err = json.Unmarshal(data, &cfg); err != nil {
		return cfg, err
	}
	if cfg.Version < 1 || cfg.Heartbeat < 0.001 || cfg.Heartbeat > 3e9 || cfg.Report <= 0 || cfg.Report > 9e9 {
		return cfg, errors.New("некорректная версия или интервал")
	}
	return cfg, nil
}
func hasNull(v any) bool {
	if v == nil {
		return true
	}
	if fields, ok := v.(map[string]any); ok {
		for _, field := range fields {
			if hasNull(field) {
				return true
			}
		}
	}
	return false
}
func Open(path string) (*Registry, error) {
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return nil, err
	}
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err == nil {
		enc := json.NewEncoder(f)
		enc.SetIndent("", "  ")
		err = enc.Encode(defaults())
		closeErr := f.Close()
		if err != nil {
			return nil, err
		}
		if closeErr != nil {
			return nil, closeErr
		}
	} else if !errors.Is(err, os.ErrExist) {
		return nil, err
	}
	r := New()
	r.path = path
	r.config, err = readConfig(path)
	return r, err
}
func (c Config) enabled(n Node) bool {
	var flags map[string]bool
	switch n.Role {
	case "worker":
		flags = c.Worker
	case "ingest":
		flags = c.Ingest
	}
	enabled, exists := flags[n.ID]
	return !exists || enabled
}
