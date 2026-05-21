package role

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"strconv"
	"time"

	"github.com/google/uuid"

	"github.com/lab13/agents/internal/auction"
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
		return h.handleBid(ctx, env)
	case "tasks.booking.assign":
		return h.handleAssign(ctx, env)
	default:
		log.Printf("[%s] unexpected subject %s", h.actx.AgentID, subject)
		return nil
	}
}

// handleBid считает cost-функцию из конфига и публикует BookingOffer.
// Если номер уже занят кем-то — оффер не отправляем (нет смысла торговаться).
func (h *bookingHandler) handleBid(ctx context.Context, env message.Envelope) error {
	if !h.actx.Cfg.Auction.Enabled {
		return nil
	}
	var bid BookingBid
	if err := env.Decode(&bid); err != nil {
		return fmt.Errorf("decode bid: %w", err)
	}

	// Проверяем, не занят ли уже номер: если занят — не участвуем в торгах.
	roomKey := fmt.Sprintf("room:%s:%s:%s", bid.Room.Hotel, bid.Room.RoomID, bid.CheckIn)
	if cur, err := h.actx.State.Get(ctx, roomKey); err == nil && cur != "" {
		log.Printf("[%s] skip bid order=%s room=%s already booked", h.actx.AgentID, bid.OrderID, roomKey)
		return nil
	}

	loadFactor := h.currentLoadFactor(ctx)
	cost, err := auction.Eval(h.actx.Cfg.Auction.CostFormula, map[string]float64{
		"load_factor":  loadFactor,
		"hotel_rating": bid.Room.Rating,
		"price":        float64(bid.Room.Price),
		"guests":       float64(bid.Guests),
	})
	if err != nil {
		return fmt.Errorf("cost formula: %w", err)
	}

	offer := BookingOffer{
		AgentID: h.actx.AgentID,
		OrderID: bid.OrderID,
		Cost:    cost,
	}
	raw, _ := json.Marshal(offer)
	out := message.Envelope{
		TaskID:  env.TaskID,
		TraceID: env.TraceID,
		Type:    "booking_offer",
		Payload: raw,
		Metadata: message.Metadata{
			Timestamp:    time.Now().UTC().Format(time.RFC3339Nano),
			PipelineStep: env.Metadata.PipelineStep + 1,
			SourceAgent:  h.actx.AgentID,
		},
	}
	data, _ := out.Marshal()
	log.Printf("[%s] bid order=%s cost=%.3f load=%.2f", h.actx.AgentID, bid.OrderID, cost, loadFactor)
	return h.actx.Bus.Publish("tasks.booking.offer", data)
}

// currentLoadFactor читает счётчик "agent:load:<self>" и нормализует к [0..1+].
// Считаем, что 10 одновременных бронирований = 1.0; больше — допускаем рост выше 1.
func (h *bookingHandler) currentLoadFactor(ctx context.Context) float64 {
	if !h.actx.State.Enabled() {
		return 0
	}
	raw, err := h.actx.State.Get(ctx, "agent:load:"+h.actx.AgentID)
	if err != nil || raw == "" {
		return 0
	}
	n, err := strconv.ParseFloat(raw, 64)
	if err != nil {
		return 0
	}
	return n / 10.0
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
