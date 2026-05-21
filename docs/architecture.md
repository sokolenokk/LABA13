# Архитектура системы

Мультиагентная система бронирования гостиниц состоит из пяти процессов поверх
общей инфраструктуры (NATS / Redis / Jaeger). Все сервисы поднимаются одной
командой `docker compose up --build`.

## Состав

| Компонент | Язык / стек | Назначение |
|---|---|---|
| **orchestrator** | Python 3.11, FastAPI, asyncio, nats-py | принимает HTTP-заявку, ведёт pipeline, web-дашборд |
| **room-search** агент | Go | поиск номеров по фильтрам |
| **booking** агент (n штук) | Go | участие в аукционе и атомарная бронь |
| **payment** агент | Go | псевдо-эквайринг |
| **cancellation** агент | Go | отмена брони и возврат |
| **llm-agent** | Python 3.11, httpx | OpenRouter / DeepSeek для консьержа |
| **autoscaler** | Python 3.11, docker SDK | следит за метриками в Redis и сам поднимает/гасит booking-агентов |
| **NATS 2.10** | — | брокер событий |
| **Redis 7** | — | состояние (брони, кеш, счётчики, зеркало задач оркестратора) |
| **Jaeger** | — | OTLP-приёмник трасс + UI на `:16686` |

Все 4 Go-роли собираются из **одного** бинарника `agents/cmd/agent`: при
старте контейнер читает `CONFIG_PATH=…/<role>.md`, и в зависимости от
содержимого YAML-frontmatter регистрирует нужный Handler.

## Диаграмма

```mermaid
flowchart LR
  user["👤 пользователь<br/>браузер :8000"]
  dash["FastAPI orchestrator<br/>+ dashboard"]
  user --> dash

  subgraph infra["инфраструктура"]
    nats[(NATS)]
    redis[(Redis)]
    jaeger[(Jaeger)]
  end

  dash <--> nats
  dash --> redis

  subgraph go_agents["Go-агенты (универсальный бинарь + md-конфиг)"]
    rs["room-search"]
    b1["booking #1"]
    b2["booking #2 ..."]
    pay["payment"]
    can["cancellation"]
  end

  rs <--> nats
  b1 <--> nats
  b2 <--> nats
  pay <--> nats
  can <--> nats
  rs --> redis
  b1 --> redis
  b2 --> redis

  llm["llm-agent (Python)<br/>DeepSeek via OpenRouter"]
  llm <--> nats

  scaler["autoscaler<br/>Docker SDK"]
  scaler -->|read metrics| redis
  scaler -.->|start/stop| b2

  rs -. trace .-> jaeger
  b1 -. trace .-> jaeger
  pay -. trace .-> jaeger
  dash -. trace .-> jaeger
```

## Поток данных (happy path)

1. **HTTP** `POST /api/booking` → оркестратор регистрирует `TaskRecord` в
   Redis (зеркало) и публикует Envelope в `tasks.search`.
2. **room-search** ловит сообщение, ищет номера в статичном каталоге
   (`agents/internal/role/catalog.go`), кеширует ответ в Redis на 60с,
   публикует в `tasks.search.result`.
3. Оркестратор выбирает комнату с наибольшим рейтингом и запускает аукцион:
   публикует в `tasks.booking.bid` (см. `docs/auction.md`).
4. Несколько **booking**-агентов в queue-group `booking-workers` считают
   cost-функцию из конфига и публикуют офферы в `tasks.booking.offer`.
5. Оркестратор ждёт `AUCTION_WINDOW` (1.5с по умолчанию), выбирает минимальный
   cost и шлёт `tasks.booking.assign` с `agent_id` победителя.
6. Победитель атомарно захватывает номер через Redis `SETNX room:…`,
   публикует `tasks.booking.result` (booked) **и сам же** `tasks.payment`
   с суммой.
7. **payment** имитирует эквайринг и публикует `tasks.payment.result`.
8. Оркестратор переводит задачу в `done`. Дашборд видит её мгновенно
   (polling `/api/tasks` раз в 2с).

Ветка отмены идёт по `POST /api/tasks/{order_id}/cancel` → `tasks.cancellation`
→ **cancellation**-агент → `tasks.cancellation.result`.

## Состояние в Redis

| Префикс | Кто пишет | Что |
|---|---|---|
| `booking:room:<hotel>:<room>:<date>` | booking | атомарный захват номера (SETNX) |
| `booking:order:<order_id>` | booking | детали брони (для отмены) |
| `booking:agent:load:<agent_id>` | booking | счётчик заказов агента (вход в cost) |
| `search:cache:<hash>` | room-search | кеш поиска на 60с |
| `orch:task:<order_id>` | orchestrator | JSON-снимок TaskRecord |
| `orch:tasks` | orchestrator | SET всех order_id для warmup |

Префиксы `booking:` и `search:` задаются в `agents/configs/<role>.md`
полем `state.prefix` — обёртка `state.Store` сама добавляет их к ключам,
поэтому в коде роли префикс не виден.

## Где смотреть

- Дашборд: <http://localhost:8000>
- Jaeger UI: <http://localhost:16686>
- NATS monitoring: <http://localhost:8222>
- `redis-cli`: `docker compose exec redis redis-cli` → `KEYS '*'`
