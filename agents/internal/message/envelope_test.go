package message

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestNewProducesValidEnvelope(t *testing.T) {
	type p struct {
		Name string `json:"name"`
	}
	env, err := New("test", p{Name: "Hilton"})
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	if env.TaskID == "" {
		t.Fatal("TaskID is empty")
	}
	if env.Type != "test" {
		t.Fatalf("Type = %s, want test", env.Type)
	}
	if env.Metadata.Timestamp == "" {
		t.Fatal("Metadata.Timestamp is empty")
	}
}

func TestMarshalUnmarshalRoundtrip(t *testing.T) {
	type p struct {
		Hotel string `json:"hotel"`
		N     int    `json:"n"`
	}
	in, err := New("booking_assign", p{Hotel: "Hilton", N: 3})
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	in.TraceID = "trace-1"
	in.Metadata.SourceAgent = "booking-1"
	in.Metadata.PipelineStep = 2

	data, err := in.Marshal()
	if err != nil {
		t.Fatalf("Marshal: %v", err)
	}
	out, err := Unmarshal(data)
	if err != nil {
		t.Fatalf("Unmarshal: %v", err)
	}
	if out.TaskID != in.TaskID || out.TraceID != "trace-1" {
		t.Fatalf("ids lost: %#v", out)
	}
	if out.Metadata.SourceAgent != "booking-1" || out.Metadata.PipelineStep != 2 {
		t.Fatalf("metadata lost: %#v", out.Metadata)
	}

	var decoded p
	if err := out.Decode(&decoded); err != nil {
		t.Fatalf("Decode: %v", err)
	}
	if decoded.Hotel != "Hilton" || decoded.N != 3 {
		t.Fatalf("payload lost: %#v", decoded)
	}
}

func TestUnmarshalRejectsBadJSON(t *testing.T) {
	if _, err := Unmarshal([]byte("not json")); err == nil {
		t.Fatal("expected error on bad json")
	}
}

func TestEnvelopeIsJSONCompatibleAcrossLanguages(t *testing.T) {
	// Проверяем, что внешний JSON соответствует контракту из CLAUDE.md §5:
	// верхний уровень — task_id / trace_id / type / payload / metadata.
	env, _ := New("search", map[string]any{"order_id": "o-1"})
	data, _ := env.Marshal()
	var raw map[string]json.RawMessage
	if err := json.Unmarshal(data, &raw); err != nil {
		t.Fatalf("unmarshal: %v", err)
	}
	for _, k := range []string{"task_id", "type", "payload", "metadata"} {
		if _, ok := raw[k]; !ok {
			t.Errorf("missing top-level field %s in %s", k, data)
		}
	}
	// TraceID опционален (omitempty)
	if !strings.Contains(string(data), `"order_id":"o-1"`) {
		t.Errorf("payload not embedded as raw JSON: %s", data)
	}
}
