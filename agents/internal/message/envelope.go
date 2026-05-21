package message

import (
	"encoding/json"
	"time"

	"github.com/google/uuid"
)

// Envelope — единый формат сообщения между всеми участниками системы.
// Соответствует контракту из CLAUDE.md §5.
type Envelope struct {
	TaskID   string          `json:"task_id"`
	TraceID  string          `json:"trace_id,omitempty"`
	Type     string          `json:"type"`
	Payload  json.RawMessage `json:"payload"`
	Metadata Metadata        `json:"metadata"`
}

type Metadata struct {
	Timestamp    string `json:"timestamp"`
	RetryCount   int    `json:"retry_count"`
	PipelineStep int    `json:"pipeline_step,omitempty"`
	SourceAgent  string `json:"source_agent,omitempty"`
	ReplyTo      string `json:"reply_to,omitempty"`
}

// New возвращает заготовку Envelope с заполненными TaskID и Timestamp.
func New(typ string, payload any) (Envelope, error) {
	raw, err := json.Marshal(payload)
	if err != nil {
		return Envelope{}, err
	}
	return Envelope{
		TaskID:  uuid.NewString(),
		Type:    typ,
		Payload: raw,
		Metadata: Metadata{
			Timestamp: time.Now().UTC().Format(time.RFC3339Nano),
		},
	}, nil
}

// Decode разбирает payload в произвольную структуру.
func (e Envelope) Decode(v any) error {
	return json.Unmarshal(e.Payload, v)
}

// Marshal — удобная обёртка для публикации.
func (e Envelope) Marshal() ([]byte, error) {
	return json.Marshal(e)
}

// Unmarshal — разбор входящего сообщения NATS.
func Unmarshal(data []byte) (Envelope, error) {
	var e Envelope
	err := json.Unmarshal(data, &e)
	return e, err
}
