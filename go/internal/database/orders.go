package database

import (
	"context"
	"github.com/jackc/pgx/v5/pgxpool"
	"lab4.local/autoservice/internal/config"
	"net/url"
	"os"
	"strings"
	"time"
)

type Service struct {
	Name     string `json:"name"`
	Quantity int    `json:"quantity"`
}
type Order struct {
	Version  int        `json:"order_version"`
	SendID   *string    `json:"send_id"`
	ID       int        `json:"order_id"`
	Date     string     `json:"order_date"`
	Car      string     `json:"car"`
	Services []Service  `json:"services"`
	Mechanic string     `json:"mechanic"`
	Status   string     `json:"status"`
	Reported *time.Time `json:"reported_at"`
}
type Store struct {
	*pgxpool.Pool
	query string
}

func Open(ctx context.Context, c config.Dashboard, path string) (*Store, error) {
	sql, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	u := url.URL{Scheme: "postgres", Host: c.PG, User: url.UserPassword(c.User, c.Password), Path: "/" + c.Database, RawQuery: "connect_timeout=5"}
	pool, err := pgxpool.New(ctx, u.String())
	if err != nil {
		return nil, err
	}
	return &Store{pool, strings.TrimSuffix(strings.TrimSpace(string(sql)), ";")}, nil
}

// An empty ID list requests a full snapshot.
func (s *Store) Orders(ctx context.Context, ids []int) ([]Order, error) {
	query := s.query
	var args []any
	if len(ids) > 0 {
		query = "SELECT * FROM (" + query + ") AS dashboard WHERE order_id = ANY($1::int[])"
		args = append(args, ids)
	}
	rows, err := s.Query(ctx, query, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	result := []Order{}
	for rows.Next() {
		var o Order
		var day time.Time
		if err := rows.Scan(&o.ID, &day, &o.Car, &o.Services, &o.Mechanic, &o.Status, &o.Reported, &o.Version, &o.SendID); err != nil {
			return nil, err
		}
		o.Date = day.Format(time.DateOnly)
		result = append(result, o)
	}
	return result, rows.Err()
}
