package registry

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

// Change runs on the registry host. Only users with filesystem access may edit settings.
func Change(path string, args []string) (int, error) {
	lock := path + ".lock"
	if err := os.Mkdir(lock, 0700); err != nil {
		return 0, err
	}
	defer os.Remove(lock)
	cfg, err := readConfig(path)
	if err != nil {
		return 0, err
	}
	invalid := errors.New("проверьте команду, ID узла и значение")
	switch {
	case len(args) == 3 && (args[0] == "ingest" || args[0] == "worker"):
		id := strings.TrimSpace(args[1])
		if id == "" || args[2] != "on" && args[2] != "off" {
			return 0, invalid
		}
		flags := cfg.Ingest
		if args[0] == "worker" {
			flags = cfg.Worker
		}
		flags[id] = args[2] == "on"
	case len(args) == 2 && args[0] == "report_interval":
		v, err := strconv.ParseFloat(args[1], 64)
		if err != nil || !(v > 0 && v <= 9e9) {
			return 0, invalid
		}
		cfg.Report = v
	default:
		return 0, invalid
	}
	cfg.Version++
	f, err := os.CreateTemp(filepath.Dir(path), ".registry-*")
	if err != nil {
		return 0, err
	}
	defer os.Remove(f.Name())
	encoder := json.NewEncoder(f)
	encoder.SetIndent("", "  ")
	err = encoder.Encode(cfg)
	closeErr := f.Close()
	if err != nil {
		return 0, err
	}
	if closeErr != nil {
		return 0, closeErr
	}
	if _, err = readConfig(f.Name()); err != nil {
		return 0, err
	}
	if err = os.Rename(f.Name(), path); err != nil {
		return 0, err
	}
	return cfg.Version, nil
}
