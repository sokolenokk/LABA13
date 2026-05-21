package nats

import (
	"fmt"
	"log"
	"time"

	natsgo "github.com/nats-io/nats.go"
)

// Bus — тонкая обёртка над nats.Conn, скрывающая queue-группы и сериализацию.
type Bus struct {
	Conn       *natsgo.Conn
	QueueGroup string
}

// Connect устанавливает соединение с ретраями.
func Connect(url, name string) (*natsgo.Conn, error) {
	opts := []natsgo.Option{
		natsgo.Name(name),
		natsgo.MaxReconnects(-1),
		natsgo.ReconnectWait(2 * time.Second),
		natsgo.DisconnectErrHandler(func(_ *natsgo.Conn, err error) {
			if err != nil {
				log.Printf("nats disconnected: %v", err)
			}
		}),
		natsgo.ReconnectHandler(func(c *natsgo.Conn) {
			log.Printf("nats reconnected to %s", c.ConnectedUrl())
		}),
	}
	return natsgo.Connect(url, opts...)
}

// Handler — обработчик входящего raw-сообщения NATS.
type Handler func(subject string, data []byte) error

// Subscribe вешает подписку. Если QueueGroup задана — используется queue subscription.
func (b *Bus) Subscribe(subject string, h Handler) (*natsgo.Subscription, error) {
	cb := func(msg *natsgo.Msg) {
		if err := h(msg.Subject, msg.Data); err != nil {
			log.Printf("handler error on %s: %v", msg.Subject, err)
		}
	}
	if b.QueueGroup != "" {
		return b.Conn.QueueSubscribe(subject, b.QueueGroup, cb)
	}
	return b.Conn.Subscribe(subject, cb)
}

// Publish отправляет байты на subject.
func (b *Bus) Publish(subject string, data []byte) error {
	if err := b.Conn.Publish(subject, data); err != nil {
		return fmt.Errorf("publish %s: %w", subject, err)
	}
	return nil
}
