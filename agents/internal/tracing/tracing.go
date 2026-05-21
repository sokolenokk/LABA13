package tracing

import (
	"context"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/trace"
)

// Полноценный экспорт в Jaeger включается на шаге 9.
// Пока — noop TracerProvider, чтобы код, обращающийся к otel.Tracer, не падал.

func Init(ctx context.Context, serviceName, otlpEndpoint string) (func(context.Context) error, error) {
	_ = serviceName
	_ = otlpEndpoint
	otel.SetTracerProvider(otel.GetTracerProvider())
	return func(context.Context) error { return nil }, nil
}

func Tracer(name string) trace.Tracer {
	return otel.Tracer(name)
}
