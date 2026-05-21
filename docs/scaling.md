# Масштабирование booking-агентов

Лабораторная работа требует «динамическое масштабирование». По согласованию с
преподавателем мы делаем **упрощённую** версию: реальный автоскейлер через
Docker API/K8s — за рамками, а демонстрация горизонтального масштабирования
делается одной командой `docker compose --scale`.

---

## Запуск трёх booking-агентов параллельно

```bash
cp .env.example .env                     # один раз, перед первым запуском
docker compose up --scale booking=3 --build
```

Можно одновременно масштабировать любые stateless-агенты:

```bash
docker compose up --scale booking=3 --scale room-search=2 --build
```

`payment` и `cancellation` тоже масштабируемы (queue-group в NATS делит
сообщения round-robin), но в учебной демо в этом нет смысла.

---

## Почему это работает

| # | Что | Куда уходит сообщение |
|---|---|---|
| 1 | Три экземпляра `lab13-booking-1/2/3` подписаны в одну queue-group `booking-workers` | каждый `tasks.booking.bid` приходит **всем** трём (см. ниже) |
| 2 | `tasks.booking.bid` оркестратор шлёт через **обычный subject**, без queue-group | NATS доставляет всем подписчикам — нужно всем для торгов |
| 3 | `tasks.booking.assign` оркестратор шлёт тоже без queue-group, но с `agent_id` победителя | каждый агент проверяет `agent_id` и работает только если он совпадает |
| 4 | `tasks.payment` (которое публикует booking-winner) и `tasks.search` идут в queue-group | сработает ровно один экземпляр |

Это даёт честный аукцион (все ставят) плюс однократное исполнение работы.

---

## Демо-проверка (по шагам)

### 1. Поднять стек

```bash
docker compose up --scale booking=3 --build -d
docker compose ps
```

Ждём, пока `lab13-orchestrator` и `lab13-jaeger` встанут в `Up`/`Up (healthy)`.

### 2. Отправить заявку

```bash
curl -X POST http://localhost:8000/api/booking \
  -H 'Content-Type: application/json' \
  -d '{"hotel":"Hilton","check_in":"2026-06-01","check_out":"2026-06-05","guests":2}'
```

Ответ: `{"order_id":"…","status":"searching","task_id":"…"}`.

### 3. Посмотреть аукцион в логах booking-агентов

```bash
docker compose logs booking | grep -E "bid|booked"
```

Ожидаемый вывод (3 разных `agent_id`, 3 разных `cost`, один `booked`):

```
booking-1 | [booking-a1b2c3d4] bid order=ord-1 cost=2.000 load=0.00
booking-2 | [booking-e5f6g7h8] bid order=ord-1 cost=2.000 load=0.00
booking-3 | [booking-i9j0k1l2] bid order=ord-1 cost=2.000 load=0.00
booking-1 | [booking-a1b2c3d4] booked order=ord-1 booking=… room=room:Marriott:301:2026-06-01
```

### 4. Посмотреть аукцион в Jaeger

1. Откройте <http://localhost:16686>
2. **Service** = `orchestrator`, **Operation** = `pipeline.auction`
3. Выберите свежий trace
4. В дереве справа увидите span `pipeline.auction` и под ним три параллельных
   `handle tasks.booking.bid` от трёх booking-агентов (см. `agent.id` в атрибутах).

### 5. Посмотреть состояние в Redis

```bash
docker compose exec redis redis-cli KEYS '*'
docker compose exec redis redis-cli GET "agent:load:booking-a1b2c3d4"
docker compose exec redis redis-cli KEYS "room:*"
```

После нескольких заявок счётчики `agent:load:*` начнут расходиться —
победителем будет агент с меньшей загрузкой (механика балансировки cost-функции).

### 6. Стресс — серия заявок

```bash
for i in {1..10}; do
  curl -sS -X POST http://localhost:8000/api/booking \
    -H 'Content-Type: application/json' \
    -d "{\"hotel\":\"\",\"check_in\":\"2026-06-0$((i%9+1))\",\"check_out\":\"2026-06-0$((i%9+2))\",\"guests\":2}" \
    | jq -c '.order_id'
done

docker compose exec redis redis-cli --scan --pattern 'agent:load:*' | xargs -I{} sh -c \
  'echo -n "{} = "; docker compose exec redis redis-cli GET "{}"'
```

Распределение счётчиков `agent:load:*` не должно быть «всё одному» — это и есть
визуальная подпись работающего аукциона.

---

## Чек-лист готовности к сдаче

После прогона выше:

- [ ] `docker compose up --scale booking=3 --build` поднимает всё без падений
- [ ] Дашборд `:8000` рендерит таблицу задач, статусы меняются в реальном времени
- [ ] В логах `docker compose logs booking | grep bid` ≥ 3 разных `agent_id` на одну заявку
- [ ] В Jaeger UI у `pipeline.auction` ≥ 2 дочерних спана с разными `agent.id`
- [ ] `redis-cli` показывает заполненные `agent:load:*` (распределение, а не нули)
- [ ] `curl -X POST /api/tasks/<id>/cancel` приводит задачу к статусу `cancelled`

---

## Когда хочется реального автоскейлера

Можно встроить cAdvisor + Docker API или K8s HPA, ориентируясь на:

- среднюю загрузку (Redis `agent:load:*`)
- длину очереди ждущих заказов в NATS (через JetStream API)

В рамках лабораторной мы это **не делаем** — см. CLAUDE.md §2 «Не делаем (явно)».

## Известные ограничения

- Redis в проекте одиночный (для прод-сценария понадобится Redis Cluster).
  С хоста проброшен порт 6379. Если он у вас занят локальным Redis,
  создайте `docker-compose.override.yml` (он в .gitignore) с
  ремапом — пример лежит в `docker-compose.override.example.yml`.
- `room:…` ключи в Redis имеют TTL = срок проживания + 24ч. Если у вас
  поток в сотни тысяч заявок — пересмотрите политику очистки.
- При `--scale orchestrator=N` нужно поднять отдельно — у него фиксированный
  `container_name` и проброс порта 8000. Сейчас это не нужно.
