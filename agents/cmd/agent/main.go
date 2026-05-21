package main

import (
	"context"
	"log"
	"os"
	"os/signal"
	"syscall"

	"github.com/google/uuid"

	"github.com/lab13/agents/internal/config"
	natsbus "github.com/lab13/agents/internal/nats"
	"github.com/lab13/agents/internal/role"
	"github.com/lab13/agents/internal/state"
	"github.com/lab13/agents/internal/tracing"
)

func main() {
	cfgPath := mustEnv("CONFIG_PATH")
	natsURL := envOr("NATS_URL", "nats://nats:4222")
	redisURL := envOr("REDIS_URL", "redis://redis:6379/0")
	otlp := os.Getenv("OTEL_EXPORTER_OTLP_ENDPOINT")

	cfg, err := config.LoadFromFile(cfgPath)
	if err != nil {
		log.Fatalf("config: %v", err)
	}

	agentID := cfg.Role + "-" + uuid.NewString()[:8]
	log.Printf("[%s] starting (role=%s, config=%s)", agentID, cfg.Role, cfgPath)

	// Tracing (полноценно — на шаге 9).
	shutdown, err := tracing.Init(context.Background(), envOr("OTEL_SERVICE_NAME", cfg.Role), otlp)
	if err != nil {
		log.Fatalf("tracing init: %v", err)
	}
	defer shutdown(context.Background())

	// NATS.
	nc, err := natsbus.Connect(natsURL, agentID)
	if err != nil {
		log.Fatalf("nats connect: %v", err)
	}
	defer nc.Drain()
	bus := &natsbus.Bus{Conn: nc, QueueGroup: cfg.QueueGroup}

	// Redis (опционально, по флагу в конфиге).
	store, err := state.NewStore(redisURL, cfg.State.Prefix, cfg.State.Enabled)
	if err != nil {
		log.Fatalf("state init: %v", err)
	}

	// Если роль ещё не реализована — регистрируем noop под её именем,
	// чтобы агент честно подписался и логировал входящие.
	if !roleRegistered(cfg.Role) {
		log.Printf("[%s] role %q not registered, falling back to noop", agentID, cfg.Role)
		role.RegisterNoop(cfg.Role)
	}

	actx := role.AgentCtx{
		AgentID: agentID,
		Cfg:     cfg,
		Bus:     bus,
		State:   store,
	}
	h, err := role.Build(actx)
	if err != nil {
		log.Fatalf("role build: %v", err)
	}
	if err := role.SubscribeAll(actx, h); err != nil {
		log.Fatalf("subscribe: %v", err)
	}

	log.Printf("[%s] ready", agentID)
	waitForSignal()
	log.Printf("[%s] shutting down", agentID)
}

func mustEnv(k string) string {
	v := os.Getenv(k)
	if v == "" {
		log.Fatalf("env %s is required", k)
	}
	return v
}

func envOr(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func waitForSignal() {
	ch := make(chan os.Signal, 1)
	signal.Notify(ch, syscall.SIGINT, syscall.SIGTERM)
	<-ch
}

// roleRegistered — лёгкая проверка, что фабрика для роли есть.
// Реализована через попытку Build на пустом ctx без NATS — но это дорого.
// Проще: добавим в role публичный Has().
func roleRegistered(name string) bool {
	return role.Has(name)
}
