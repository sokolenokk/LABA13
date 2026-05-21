# Распределённая трассировка

Все сервисы шлют OpenTelemetry-спаны в Jaeger (OTLP gRPC на `:4317`).
Готовое UI: <http://localhost:16686>.

## Что трассируется

| Сервис | Span'ы |
|---|---|
| orchestrator (Python) | `orchestrator.start_booking`, `pipeline.auction`, авто-инструментация FastAPI (`POST /api/booking` и др.) |
| Go-агенты (room-search / booking / payment / cancellation) | `handle <subject>` для каждого NATS-сообщения, с атрибутами `agent.id`, `agent.role`, `task.id`, `envelope.trace_id` |

## Как объединяется trace по сервисам

Оркестратор в `start_booking` создаёт span и кладёт его **trace_id**
(`32 hex символа`) в `Envelope.trace_id` — это поле живёт в каждом NATS-сообщении
от Go-агентов. Когда `role.SubscribeAll` (см. `agents/internal/role/role.go`)
обрабатывает входящее сообщение, он парсит этот trace_id и стартует свой
span как **child** под общим trace (`ContextWithRemoteSpanContext`).
В Jaeger UI вся цепочка заказа схлопывается в один trace: открыли заказ
→ видим `orchestrator.start_booking`, `handle tasks.search`, три параллельных
`handle tasks.booking.bid`, `handle tasks.booking.assign`, `handle tasks.payment`.

> ℹ️ Формальный W3C `traceparent` (через NATS headers) мы не используем —
> trace_id передаётся через поле в JSON-envelope. Это проще, и для
> лабораторной этого достаточно. Spans под `pipeline.auction` иногда
> остаются в отдельном trace, потому что аукцион запускается через
> `asyncio.create_task` и теряет родительский OTel-контекст — это лечится
> подменой на `asyncio.shield + ContextManager`, но в scope лабораторной
> не входит.

## Как найти трассу заказа

1. Откройте дашборд: <http://localhost:8000>
2. В таблице задач кликните на `order_id`
3. На странице задачи — ссылка «trace_id → Jaeger» (`http://localhost:16686/trace/<id>`)

Или напрямую в Jaeger UI:

- **Service**: `orchestrator`
- **Operation**: `pipeline.auction` — видны все аукционы
- Кликаете на нужный — справа дерево всех спанов и сервисов

## Полезные атрибуты в Jaeger UI

- `auction.window_s` — окно окна сбора офферов
- `auction.offers_count` — сколько booking-агентов ответило
- `auction.winner` / `auction.winner_cost` — кто и какой ценой выиграл
- `task.id` / `order.id` — для поиска по конкретной задаче
- `agent.role` / `agent.id` — фильтр по конкретному экземпляру агента

## Отключение трассировки

Уберите `OTEL_EXPORTER_OTLP_ENDPOINT` из `.env` или из `docker-compose.yml`
у соответствующего сервиса. И Go, и Python в этом режиме отдают no-op
shutdown без сетевых вызовов — пайплайн работает как раньше.

## Локальная диагностика

```bash
docker compose logs jaeger | head
docker compose exec orchestrator python -c \
  "from app.tracing import init_tracing; print(init_tracing('test', 'jaeger:4317'))"
```

Если Jaeger не получает спаны — проверьте, что у сервиса есть переменная
`OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317` (она проставлена для всех
агентов в `docker-compose.yml`).
