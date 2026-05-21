package role

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"time"

	"github.com/lab13/agents/internal/message"
)

func init() {
	Register("cancellation", func(actx AgentCtx) (Handler, error) {
		return &cancellationHandler{actx: actx}, nil
	})
}

type cancellationHandler struct{ actx AgentCtx }

func (h *cancellationHandler) Handle(ctx context.Context, subject string, env message.Envelope) error {
	var req CancellationRequest
	if err := env.Decode(&req); err != nil {
		return fmt.Errorf("decode cancellation: %w", err)
	}

	orderKey := "order:" + req.OrderID
	orderRaw, err := h.actx.State.Get(ctx, orderKey)
	if err != nil {
		return fmt.Errorf("get order: %w", err)
	}

	res := CancellationResult{OrderID: req.OrderID, BookingID: req.BookingID}

	if orderRaw == "" {
		res.Status = "not_found"
	} else {
		var order map[string]any
		if err := json.Unmarshal([]byte(orderRaw), &order); err == nil {
			roomKey := fmt.Sprintf("room:%s:%s:%s",
				order["hotel"], order["room_id"], order["check_in"])
			_ = h.actx.State.Del(ctx, roomKey)
			if agentID, ok := order["agent_id"].(string); ok {
				_, _ = h.actx.State.Decr(ctx, "agent:load:"+agentID)
			}
			if price, ok := order["price"].(float64); ok {
				res.Refund = int(price)
			}
		}
		_ = h.actx.State.Del(ctx, orderKey)
		res.Status = "cancelled"
	}

	log.Printf("[%s] cancellation order=%s status=%s", h.actx.AgentID, req.OrderID, res.Status)

	raw, _ := json.Marshal(res)
	out := message.Envelope{
		TaskID:  env.TaskID,
		TraceID: env.TraceID,
		Type:    "cancellation_result",
		Payload: raw,
		Metadata: message.Metadata{
			Timestamp:   time.Now().UTC().Format(time.RFC3339Nano),
			SourceAgent: h.actx.AgentID,
		},
	}
	data, _ := out.Marshal()
	return h.actx.Bus.Publish("tasks.cancellation.result", data)
}
