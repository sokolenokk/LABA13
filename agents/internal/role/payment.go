package role

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"math/rand"
	"time"

	"github.com/google/uuid"

	"github.com/lab13/agents/internal/message"
)

func init() {
	Register("payment", func(actx AgentCtx) (Handler, error) {
		return &paymentHandler{actx: actx}, nil
	})
}

type paymentHandler struct{ actx AgentCtx }

func (h *paymentHandler) Handle(ctx context.Context, subject string, env message.Envelope) error {
	var req PaymentRequest
	if err := env.Decode(&req); err != nil {
		return fmt.Errorf("decode payment: %w", err)
	}

	// Имитация задержки платёжного шлюза.
	time.Sleep(time.Duration(200+rand.Intn(400)) * time.Millisecond)

	result := PaymentResult{
		OrderID:   req.OrderID,
		BookingID: req.BookingID,
	}
	// 90% успеха — характерная цифра для учебной демонстрации pipeline.
	if rand.Float64() < 0.9 {
		result.Status = "paid"
		result.TxnID = uuid.NewString()
	} else {
		result.Status = "failed"
		result.Reason = "gateway_declined"
	}

	log.Printf("[%s] payment order=%s amount=%d status=%s",
		h.actx.AgentID, req.OrderID, req.Amount, result.Status)

	return h.publish(env, result)
}

func (h *paymentHandler) publish(in message.Envelope, res PaymentResult) error {
	raw, err := json.Marshal(res)
	if err != nil {
		return err
	}
	out := message.Envelope{
		TaskID:  in.TaskID,
		TraceID: in.TraceID,
		Type:    "payment_result",
		Payload: raw,
		Metadata: message.Metadata{
			Timestamp:    time.Now().UTC().Format(time.RFC3339Nano),
			PipelineStep: in.Metadata.PipelineStep + 1,
			SourceAgent:  h.actx.AgentID,
		},
	}
	data, _ := out.Marshal()
	return h.actx.Bus.Publish("tasks.payment.result", data)
}
