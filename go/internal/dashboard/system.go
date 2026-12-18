package dashboard

import (
	"context"
	"encoding/json"
	"net/http"
	"sync"
	"time"

	"lab4.local/autoservice/internal/registry"
)

type systemState struct {
	registry.Status
	Online  bool      `json:"online"`
	Updated time.Time `json:"updated"`
}

func Monitor(ctx context.Context, addr string) http.HandlerFunc {
	var mu sync.RWMutex
	var state systemState
	go func() {
		ticker := time.NewTicker(2 * time.Second)
		defer ticker.Stop()
		for {
			s, err := registry.FetchStatus(addr)
			mu.Lock()
			state.Online = err == nil
			if err == nil {
				state.Status = s
				state.Updated = time.Now()
			}
			mu.Unlock()
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
			}
		}
	}()
	return func(w http.ResponseWriter, r *http.Request) {
		mu.RLock()
		snapshot := state
		mu.RUnlock()
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Cache-Control", "no-store")
		json.NewEncoder(w).Encode(snapshot)
	}
}
