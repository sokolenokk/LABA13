package role

import (
	"context"
	"encoding/hex"
	"fmt"
	"log"

	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/codes"
	"go.opentelemetry.io/otel/trace"

	"github.com/lab13/agents/internal/config"
	"github.com/lab13/agents/internal/message"
	"github.com/lab13/agents/internal/nats"
	"github.com/lab13/agents/internal/state"
	"github.com/lab13/agents/internal/tracing"
)

// parseTraceID превращает 32-hex строку из envelope.trace_id в OTel TraceID.
func parseTraceID(s string) (trace.TraceID, bool) {
	if len(s) != 32 {
		return trace.TraceID{}, false
	}
	raw, err := hex.DecodeString(s)
	if err != nil || len(raw) != 16 {
		return trace.TraceID{}, false
	}
	var tid trace.TraceID
	copy(tid[:], raw)
	if !tid.IsValid() {
		return trace.TraceID{}, false
	}
	return tid, true
}

// AgentCtx — то, что роль получает при запуске. Через него она ходит в NATS/Redis
// и читает свой конфиг.
type AgentCtx struct {
	AgentID string
	Cfg     *config.Config
	Bus     *nats.Bus
	State   *state.Store
}

// Handler — то, что роль умеет: обрабатывать пришедшее сообщение по конкретному subject.
// Должен быть thread-safe (queue-группа NATS вызывает параллельно).
type Handler interface {
	Handle(ctx context.Context, subject string, env message.Envelope) error
}

// Factory создаёт Handler для конкретной роли.
type Factory func(AgentCtx) (Handler, error)

var registry = map[string]Factory{}

// Register должна вызываться из init() каждой роли.
func Register(name string, f Factory) {
	if _, exists := registry[name]; exists {
		panic("role already registered: " + name)
	}
	registry[name] = f
}

// Build находит фабрику и собирает Handler по роли из конфига.
func Build(actx AgentCtx) (Handler, error) {
	f, ok := registry[actx.Cfg.Role]
	if !ok {
		return nil, fmt.Errorf("unknown role %q (registered: %v)", actx.Cfg.Role, names())
	}
	return f(actx)
}

// Has сообщает, зарегистрирована ли фабрика для роли.
func Has(name string) bool {
	_, ok := registry[name]
	return ok
}

func names() []string {
	out := make([]string, 0, len(registry))
	for k := range registry {
		out = append(out, k)
	}
	return out
}

// SubscribeAll вешает на bus все subjects из конфига и роутит входящие в Handler.
// Каждое сообщение оборачивается в OpenTelemetry-span с атрибутами роли/subject/task_id.
// Если envelope.TraceID валидный 32-hex (отправил оркестратор), span стартует как child
// под общим trace — в Jaeger UI вся цепочка заказа схлопывается в одну трассу.
func SubscribeAll(actx AgentCtx, h Handler) error {
	tracer := tracing.Tracer("lab13/agent/" + actx.Cfg.Role)
	for _, subj := range actx.Cfg.Subscribes {
		subj := subj
		_, err := actx.Bus.Subscribe(subj, func(subject string, data []byte) error {
			env, err := message.Unmarshal(data)
			if err != nil {
				log.Printf("[%s] bad envelope on %s: %v", actx.AgentID, subject, err)
				return nil
			}
			parentCtx := context.Background()
			if tid, ok := parseTraceID(env.TraceID); ok {
				sc := trace.NewSpanContext(trace.SpanContextConfig{
					TraceID:    tid,
					SpanID:     trace.SpanID{1, 2, 3, 4, 5, 6, 7, 8}, // фейковый parent span id — Jaeger подсунет наш как корень в этом trace_id
					TraceFlags: trace.FlagsSampled,
					Remote:     true,
				})
				parentCtx = trace.ContextWithRemoteSpanContext(parentCtx, sc)
			}
			ctx, span := tracer.Start(parentCtx, "handle "+subject,
				trace.WithSpanKind(trace.SpanKindConsumer),
				trace.WithAttributes(
					attribute.String("messaging.system", "nats"),
					attribute.String("messaging.destination", subject),
					attribute.String("agent.id", actx.AgentID),
					attribute.String("agent.role", actx.Cfg.Role),
					attribute.String("task.id", env.TaskID),
					attribute.String("envelope.trace_id", env.TraceID),
				),
			)
			defer span.End()
			if err := h.Handle(ctx, subject, env); err != nil {
				span.RecordError(err)
				span.SetStatus(codes.Error, err.Error())
				return err
			}
			return nil
		})
		if err != nil {
			return fmt.Errorf("subscribe %s: %w", subj, err)
		}
		log.Printf("[%s] subscribed to %s (queue=%q)", actx.AgentID, subj, actx.Cfg.QueueGroup)
	}
	return nil
}
