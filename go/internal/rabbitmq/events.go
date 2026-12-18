package rabbitmq

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"github.com/rabbitmq/amqp091-go"
	"lab4.local/autoservice/internal/config"
	"net/url"
	"time"
)

type Event struct {
	Type     string      `json:"type"`
	ID       int         `json:"order_id,omitempty"`
	SendID   string      `json:"send_id,omitempty"`
	Node     string      `json:"node_id"`
	Time     time.Time   `json:"ts"`
	ReportID string      `json:"report_id,omitempty"`
	IDs      []int       `json:"order_ids,omitempty"`
	Count    int         `json:"orders_count"`
	Revenue  json.Number `json:"revenue"`
	Orders   []struct {
		ID      int `json:"order_id"`
		Version int `json:"order_version"`
	} `json:"orders,omitempty"`
	Marked []int `json:"marked_order_ids,omitempty"`
}

func Parse(body []byte) (Event, bool) {
	var e Event
	if json.Unmarshal(body, &e) != nil || e.Time.IsZero() {
		return e, false
	}
	switch e.Type {
	case "ORDER_CREATED", "ORDER_PROCESSING", "ORDER_STORED":
		return e, e.ID > 0 && e.SendID != ""
	case "REPORT_BUILT":
		return e, e.ReportID != "" && e.Revenue != "" && e.Count >= 0
	}
	return e, false
}
func (e Event) Changed() []int {
	switch e.Type {
	case "ORDER_STORED":
		return []int{e.ID}
	case "REPORT_BUILT":
		return e.IDs
	}
	return nil
}

// Consume requests a snapshot after binding, so events cannot fall into a startup gap.
func Consume(ctx context.Context, c config.Dashboard, handle func(Event) error) error {
	u := url.URL{Scheme: "amqp", Host: c.Broker, User: url.UserPassword("lab4_dashboard", c.BrokerPassword)}
	conn, err := amqp091.DialConfig(u.String(), amqp091.Config{Vhost: c.VHost})
	if err != nil {
		return err
	}
	defer conn.Close()
	ch, err := conn.Channel()
	if err != nil {
		return err
	}
	q, err := ch.QueueDeclare("dashboard."+rand.Text(), false, true, true, false, nil)
	if err != nil {
		return err
	}
	if err = ch.QueueBind(q.Name, "", "events", false, nil); err != nil {
		return err
	}
	if err = ch.Qos(20, 0, false); err != nil {
		return err
	}
	deliveries, err := ch.ConsumeWithContext(ctx, q.Name, "", false, true, false, false, nil)
	if err != nil {
		return err
	}
	if err = handle(Event{}); err != nil {
		return err
	}
	for msg := range deliveries {
		if event, ok := Parse(msg.Body); ok {
			if err = handle(event); err != nil {
				return err
			}
		}
		if err = msg.Ack(false); err != nil {
			return err
		}
	}
	return errors.New("подписка на events закрыта")
}
