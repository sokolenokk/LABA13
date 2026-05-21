package role

import (
	"context"
	"log"

	"github.com/lab13/agents/internal/message"
)

// noopHandler — заглушка, которая логирует входящие сообщения.
// Используется по умолчанию, пока конкретная роль не зарегистрирована (шаг 4).
type noopHandler struct {
	actx AgentCtx
}

func (n *noopHandler) Handle(_ context.Context, subject string, env message.Envelope) error {
	log.Printf("[%s/noop] subject=%s task=%s type=%s", n.actx.AgentID, subject, env.TaskID, env.Type)
	return nil
}

// RegisterNoop — для тестов и временных конфигов.
func RegisterNoop(name string) {
	Register(name, func(actx AgentCtx) (Handler, error) {
		return &noopHandler{actx: actx}, nil
	})
}
