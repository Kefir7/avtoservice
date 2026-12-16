package rabbitmq

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"github.com/rabbitmq/amqp091-go"
	"lab4.local/autoservice/internal/config"
	"net/url"
)

func changed(body []byte) []int {
	var event struct {
		Type string `json:"type"`
		ID   int    `json:"order_id"`
		IDs  []int  `json:"order_ids"`
	}
	if json.Unmarshal(body, &event) != nil {
		return nil
	}
	switch event.Type {
	case "ORDER_STORED":
		if event.ID > 0 {
			return []int{event.ID}
		}
	case "REPORT_BUILT":
		return event.IDs
	}
	return nil
}

// Consume requests a snapshot after binding, so events cannot fall into a startup gap.
func Consume(ctx context.Context, c config.Dashboard, refresh func([]int) error) error {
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
	if err = refresh(nil); err != nil {
		return err
	}
	for msg := range deliveries {
		if ids := changed(msg.Body); len(ids) > 0 {
			if err = refresh(ids); err != nil {
				return err
			}
		}
		if err = msg.Ack(false); err != nil {
			return err
		}
	}
	return errors.New("подписка на events закрыта")
}
