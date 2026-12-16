package dashboard

import (
	"context"
	"encoding/json"
	"lab4.local/autoservice/internal/database"
	"net/http"
	"time"
)

type Source interface {
	Orders(context.Context, []int) ([]database.Order, error)
}

func Routes(db Source) *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/orders", func(w http.ResponseWriter, r *http.Request) {
		ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
		defer cancel()
		w.Header().Set("Cache-Control", "no-store")
		rows, err := db.Orders(ctx, nil)
		if err != nil {
			http.Error(w, "Заказы временно недоступны", 503)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(rows)
	})
	return mux
}
