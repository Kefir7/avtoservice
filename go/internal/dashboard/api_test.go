package dashboard

import (
	"context"
	"errors"
	"lab4.local/autoservice/internal/database"
	"net/http/httptest"
	"strings"
	"testing"
)

type fakeDB struct{ err error }

func (f fakeDB) Orders(context.Context, []int) ([]database.Order, error) {
	return []database.Order{}, f.err
}
func TestOrders(t *testing.T) {
	for code, err := range map[int]error{200: nil, 503: errors.New("secret")} {
		w := httptest.NewRecorder()
		Routes(fakeDB{err}).ServeHTTP(w, httptest.NewRequest("GET", "/api/orders", nil))
		if w.Code != code || strings.Contains(w.Body.String(), "secret") || code == 200 && w.Body.String() != "[]\n" {
			t.Fatal(w)
		}
	}
}
