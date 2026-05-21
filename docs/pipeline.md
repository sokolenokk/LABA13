# Pipeline задач

Каждая бронь — это асинхронная цепочка из нескольких шагов. Оркестратор
не «дёргает» агентов RPC-стилем: он только публикует события и реагирует
на ответы.

## Машина состояний

```
   POST /api/booking
          │
          ▼
   ┌──────────┐  rooms found  ┌──────────┐  offers > 0  ┌──────────┐
   │searching │──────────────►│  bidding │─────────────►│ booking  │
   └─────┬────┘               └────┬─────┘              └────┬─────┘
         │ no_rooms                │ no_bidders               │ booked
         │                         │                          │
         ▼                         ▼                          ▼
      failed                    failed                     paying
                                                              │ paid
                                                              ▼
                                                            done
                                                              │ POST /cancel
                                                              ▼
                                                         cancelling ─► cancelled
```

Любая ошибка (booking `rejected`, payment `failed`) → статус `failed`.

## Сабжекты NATS

| Сабжект | Кто публикует | Кто слушает |
|---|---|---|
| `tasks.search` | orchestrator | room-search (queue=`room-search-workers`) |
| `tasks.search.result` | room-search | orchestrator |
| `tasks.booking.bid` | orchestrator | booking (queue=`booking-workers`) |
| `tasks.booking.offer` | booking | orchestrator |
| `tasks.booking.assign` | orchestrator | booking (агент фильтрует по `agent_id`) |
| `tasks.booking.result` | booking | orchestrator |
| `tasks.payment` | booking (после успешного assign) | payment (queue=`payment-workers`) |
| `tasks.payment.result` | payment | orchestrator |
| `tasks.cancellation` | orchestrator | cancellation |
| `tasks.cancellation.result` | cancellation | orchestrator |
| `tasks.llm.query` | dashboard | llm-agent |
| `tasks.llm.response` | llm-agent | orchestrator (LLMProxy) |

## Формат сообщения

См. `agents/internal/message/envelope.go` и `orchestrator/app/message.py`.
Один и тот же Envelope ходит между Go и Python:

```json
{
  "task_id": "uuid",
  "trace_id": "32 hex символа (OTel)",
  "type": "search | booking_assign | payment_result | …",
  "payload": { ... },
  "metadata": {
    "timestamp": "2026-05-21T18:00:00Z",
    "retry_count": 0,
    "pipeline_step": 3,
    "source_agent": "booking-abc123"
  }
}
```

`trace_id` оркестратор кладёт реальный (из `start_as_current_span`), агенты
включают его в свои спаны — в Jaeger UI весь путь заказа схлопывается
в одну трассу.

## Почему payment-запрос публикует booking, а не оркестратор

Если бы оркестратор сам публиковал `tasks.payment` после получения
`booking.result`, между «бронь в Redis» и «начало оплаты» возникала бы
гонка: дашборд мог увидеть `booked` раньше, чем NATS-сообщение долетит до
payment-агента. Поскольку booking-агент атомарно делает оба действия
(SETNX → публикация двух сообщений), путь короче и устойчивее к падениям.

## Таймауты

Все таймауты — env-переменные оркестратора (см. `app/config.py`):

| ENV | По умолчанию | Что |
|---|---|---|
| `SEARCH_TIMEOUT` | 5.0 с | (зарезервировано) |
| `AUCTION_WINDOW` | 1.5 с | окно сбора офферов |
| `BOOKING_TIMEOUT` | 5.0 с | (зарезервировано) |
| `PAYMENT_TIMEOUT` | 5.0 с | (зарезервировано) |

Сейчас «горит» только `AUCTION_WINDOW` — остальные таймауты живут на
стороне Go-агентов (NATS reply-pattern). Если агент молчит дольше окна,
задача висит в текущем статусе; восстановление после рестарта оркестратора
обеспечивает warmup из Redis (см. `docs/architecture.md`).
