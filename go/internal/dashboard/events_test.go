package dashboard

import (
	"lab4.local/autoservice/internal/rabbitmq"
	"os"
	"testing"
)

func TestEventReplay(t *testing.T) {
	live := Live{DB: fakeDB{}}
	for _, name := range []string{"order_created", "order_processing", "order_stored", "report_built", "report_built"} {
		data, err := os.ReadFile("../../../examples/" + name + ".json")
		if err != nil {
			t.Fatal(err)
		}
		event, ok := rabbitmq.Parse(data)
		if !ok {
			t.Fatal(name)
		}
		if err = live.Handle(event); err != nil {
			t.Fatal(err)
		}
	}
	if len(live.history) != 3 || len(live.reports) != 1 || live.reports[0].Revenue.String() != "1100.00" {
		t.Fatal(live.history, live.reports)
	}
}
