package role

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"time"

	"github.com/google/uuid"

	"github.com/lab13/agents/internal/message"
)

func init() {
	Register("booking", func(actx AgentCtx) (Handler, error) {
		return &bookingHandler{actx: actx}, nil
	})
}

type bookingHandler struct{ actx AgentCtx }

func (h *bookingHandler) Handle(ctx context.Context, subject string, env message.Envelope) error {
	switch subject {
	case "tasks.booking.bid":
		// Полноценная аукционная логика — шаг 8. Пока no-op,
		// чтобы шаги 4 и 8 не конфликтовали.
		return nil
	case "tasks.booking.assign":
		return h.handleAssign(ctx, env)
	default:
		log.Printf("[%s] unexpected subject %s", h.actx.AgentID, subject)
		return nil
	}
}

func (h *bookingHandler) handleAssign(ctx context.Context, env message.Envelope) error {
	var a BookingAssign
	if err := env.Decode(&a); err != nil {
		return fmt.Errorf("decode assign: %w", err)
	}
	// Если назначено не нам — игнорируем (assign рассылается по общему subject).
	if a.AgentID != "" && a.AgentID != h.actx.AgentID {
		return nil
	}

	roomKey := fmt.Sprintf("room:%s:%s:%s", a.Room.Hotel, a.Room.RoomID, a.CheckIn)
	ttl := stayDuration(a.CheckIn, a.CheckOut) + 24*time.Hour
	bookingID := uuid.NewString()

	ok, err := h.actx.State.SetNX(ctx, roomKey, bookingID, ttl)
	if err != nil {
		return fmt.Errorf("setnx room: %w", err)
	}
	if !ok {
		log.Printf("[%s] room %s already booked", h.actx.AgentID, roomKey)
		return h.publishResult(env, BookingResult{
			OrderID: a.OrderID, AgentID: h.actx.AgentID,
			Status: "rejected", Reason: "room_taken",
		}, false)
	}

	// Запись заказа — для cancellation и наблюдения.
	orderKey := "order:" + a.OrderID
	orderPayload, _ := json.Marshal(map[string]any{
		"booking_id": bookingID,
		"hotel":      a.Room.Hotel,
		"room_id":    a.Room.RoomID,
		"check_in":   a.CheckIn,
		"check_out":  a.CheckOut,
		"guests":     a.Guests,
		"price":      a.Room.Price,
		"agent_id":   h.actx.AgentID,
	})
	_ = h.actx.State.Set(ctx, orderKey, string(orderPayload), ttl)

	// Загрузка агента — для cost-функции аукциона (шаг 8 будет читать).
	_, _ = h.actx.State.Incr(ctx, "agent:load:"+h.actx.AgentID)

	log.Printf("[%s] booked order=%s booking=%s room=%s",
		h.actx.AgentID, a.OrderID, bookingID, roomKey)

	return h.publishResult(env, BookingResult{
		OrderID: a.OrderID, AgentID: h.actx.AgentID,
		BookingID: bookingID, Status: "booked", Amount: a.Room.Price,
	}, true)
}

func (h *bookingHandler) publishResult(in message.Envelope, res BookingResult, alsoPayment bool) error {
	raw, err := json.Marshal(res)
	if err != nil {
		return err
	}
	out := message.Envelope{
		TaskID:  in.TaskID,
		TraceID: in.TraceID,
		Type:    "booking_result",
		Payload: raw,
		Metadata: message.Metadata{
			Timestamp:    time.Now().UTC().Format(time.RFC3339Nano),
			PipelineStep: in.Metadata.PipelineStep + 1,
			SourceAgent:  h.actx.AgentID,
		},
	}
	data, _ := out.Marshal()
	if err := h.actx.Bus.Publish("tasks.booking.result", data); err != nil {
		return err
	}

	// Если бронь успешна — публикуем задачу на оплату.
	if alsoPayment {
		pay := PaymentRequest{
			OrderID: res.OrderID, BookingID: res.BookingID, Amount: res.Amount,
		}
		payRaw, _ := json.Marshal(pay)
		payEnv := message.Envelope{
			TaskID:  in.TaskID,
			TraceID: in.TraceID,
			Type:    "payment_request",
			Payload: payRaw,
			Metadata: message.Metadata{
				Timestamp:    time.Now().UTC().Format(time.RFC3339Nano),
				PipelineStep: in.Metadata.PipelineStep + 2,
				SourceAgent:  h.actx.AgentID,
			},
		}
		payData, _ := payEnv.Marshal()
		if err := h.actx.Bus.Publish("tasks.payment", payData); err != nil {
			return err
		}
	}
	return nil
}

func stayDuration(checkIn, checkOut string) time.Duration {
	in, err1 := time.Parse("2006-01-02", checkIn)
	out, err2 := time.Parse("2006-01-02", checkOut)
	if err1 != nil || err2 != nil || !out.After(in) {
		return 24 * time.Hour
	}
	return out.Sub(in)
}
