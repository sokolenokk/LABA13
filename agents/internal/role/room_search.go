package role

import (
	"context"
	"crypto/sha1"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"log"
	"time"

	"github.com/lab13/agents/internal/message"
)

func init() {
	Register("room_search", func(actx AgentCtx) (Handler, error) {
		return &roomSearchHandler{actx: actx}, nil
	})
}

type roomSearchHandler struct{ actx AgentCtx }

func (h *roomSearchHandler) Handle(ctx context.Context, subject string, env message.Envelope) error {
	var req SearchRequest
	if err := env.Decode(&req); err != nil {
		return fmt.Errorf("decode search request: %w", err)
	}

	// Кеш в Redis по хешу запроса (поле — детерминированный JSON).
	cacheKey := "cache:" + searchHash(req)
	if cached, err := h.actx.State.Get(ctx, cacheKey); err == nil && cached != "" {
		log.Printf("[%s] search cache HIT for %s", h.actx.AgentID, cacheKey)
		return h.publishResult(env, []byte(cached))
	}

	rooms := findRooms(req)
	result := SearchResult{OrderID: req.OrderID, Rooms: rooms}
	raw, err := json.Marshal(result)
	if err != nil {
		return err
	}

	// Кешируем на 60 секунд (для учебного сценария достаточно).
	if h.actx.State.Enabled() {
		_ = h.actx.State.Set(ctx, cacheKey, string(raw), 60*time.Second)
	}

	log.Printf("[%s] search order=%s found=%d", h.actx.AgentID, req.OrderID, len(rooms))
	return h.publishResult(env, raw)
}

func (h *roomSearchHandler) publishResult(in message.Envelope, payload []byte) error {
	out := message.Envelope{
		TaskID:  in.TaskID,
		TraceID: in.TraceID,
		Type:    "search_result",
		Payload: payload,
		Metadata: message.Metadata{
			Timestamp:    time.Now().UTC().Format(time.RFC3339Nano),
			PipelineStep: in.Metadata.PipelineStep + 1,
			SourceAgent:  h.actx.AgentID,
		},
	}
	data, err := out.Marshal()
	if err != nil {
		return err
	}
	for _, subj := range h.actx.Cfg.Publishes {
		if err := h.actx.Bus.Publish(subj, data); err != nil {
			return err
		}
	}
	return nil
}

func searchHash(r SearchRequest) string {
	// Детерминированный ключ — собираем строкой, OrderID исключаем (он у каждого заказа свой,
	// а кеш должен совпадать для одинаковых критериев).
	src := fmt.Sprintf("h=%s|c=%s|in=%s|out=%s|g=%d", r.Hotel, r.City, r.CheckIn, r.CheckOut, r.Guests)
	sum := sha1.Sum([]byte(src))
	return hex.EncodeToString(sum[:])
}
