package rabbitmq

import (
	"os"
	"slices"
	"testing"
)

func TestEvents(t *testing.T) {
	for name, want := range map[string][]int{"order_created": nil, "order_processing": nil, "order_stored": {99000001}, "report_built": {99000003}} {
		data, err := os.ReadFile("../../../examples/" + name + ".json")
		event, ok := Parse(data)
		if err != nil || !ok || !slices.Equal(event.Changed(), want) {
			t.Fatal(name, err)
		}
	}
}
