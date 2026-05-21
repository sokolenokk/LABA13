# Масштабирование booking-агентов

В работе **два** способа масштабирования:

1. **Автоматический** — отдельный сервис `autoscaler/` через Docker SDK сам поднимает
   и гасит booking-контейнеры в зависимости от метрик. Это реализация задания
   №5 («автозапуск дополнительных экземпляров при длине очереди > N»).
2. **Ручной** — `docker compose up --scale booking=N` для демонстрации,
   что queue-group и аукцион работают корректно при любом количестве агентов.

---

## Автоскейлер (`autoscaler/`)

Сервис стартует вместе со стеком (`docker compose up --build`). Раз в
`AUTOSCALE_INTERVAL` секунд (по умолчанию 5) он:

1. Читает из Redis:
   - **`pending`** — число активных задач (`orch:tasks` с статусом
     `searching/bidding/booking/paying/cancelling`)
   - **`load`** — сумма всех `booking:agent:load:*`
2. Считает целевое число агентов:
   ```
   pressure = pending + load
   target   = ceil(pressure / AUTOSCALE_PER_AGENT)
   target   = clamp(target, AUTOSCALE_MIN, AUTOSCALE_MAX)
   ```
3. Двигается к target шагом не более `AUTOSCALE_STEP` за тик (антишторм).
4. Через Docker SDK поднимает или гасит контейнеры booking-сервиса (клонирует
   существующий шаблон с теми же env, сетью и labels compose-проекта).

### Параметры (env-переменные)

| ENV | По умолчанию | Что |
|---|---|---|
| `AUTOSCALE_INTERVAL` | `5` сек | период тика |
| `AUTOSCALE_MIN` | `1` | минимум booking-агентов |
| `AUTOSCALE_MAX` | `5` | максимум booking-агентов |
| `AUTOSCALE_PER_AGENT` | `2.0` | «комфортная» нагрузка на одного агента |
| `AUTOSCALE_STEP` | `1` | сколько максимум менять за один тик |
| `AUTOSCALE_SERVICE` | `booking` | имя compose-сервиса для масштабирования |
| `COMPOSE_PROJECT_NAME` | `lab13` | проект, в котором ищем контейнеры |

### Как убедиться, что работает

```bash
docker compose logs -f autoscaler | grep tick
```

Пример вывода под нагрузкой (10 заявок подряд):

```
tick pending=4 load=2 current=1 target=2     # +1
tick pending=6 load=5 current=2 target=3     # +1
tick pending=4 load=8 current=3 target=4     # +1
tick pending=1 load=10 current=4 target=5    # +1 (упёрся в MAX)
tick pending=0 load=0 current=5 target=1     # …пресс упал, начнёт гасить
tick pending=0 load=0 current=5 target=4     # −1
tick pending=0 load=0 current=4 target=3     # −1
```

В Docker Desktop / `docker ps` увидите, что число booking-контейнеров
действительно меняется.

### Доступ к Docker daemon

Контейнер autoscaler монтирует `/var/run/docker.sock` — это даёт ему
возможность управлять контейнерами на хосте. В прод-сценарии этот доступ
ограничивают через socket proxy или dedicated user.

---

## Запуск трёх booking-агентов параллельно (ручной режим)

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

- [ ] `docker compose up --build` поднимает всё без падений, включая `lab13-autoscaler`
- [ ] Дашборд `:8000` рендерит таблицу задач, статусы меняются в реальном времени
- [ ] `docker compose logs autoscaler | grep tick` показывает реальные tick-строки
- [ ] При стрессе (5–10 заявок подряд) число booking-контейнеров в `docker ps` растёт
- [ ] В логах `docker compose logs booking | grep bid` ≥ 3 разных `agent_id` на одну заявку
- [ ] В Jaeger UI один заказ — одна трасса с несколькими сервисами
- [ ] `redis-cli` показывает заполненные `booking:agent:load:*` (распределение, а не нули)
- [ ] `curl -X POST /api/tasks/<id>/cancel` приводит задачу к статусу `cancelled`

---

## Расширения

Если захочется пойти дальше учебного автоскейлера:

- **Kubernetes HPA** вместо Docker SDK — те же метрики (Redis-ключи) можно
  выставить через Prometheus exporter, HPA подцепится через
  `custom.metrics.k8s.io`.
- **JetStream-метрики** — длина очереди прямо из NATS (сейчас мы считаем
  только активные задачи в Redis, а не реальные неподтверждённые сообщения).
- **Predictive scaling** — учитывать тренд (последние 5 тиков), а не
  мгновенное давление.

## Известные ограничения

- Redis в проекте одиночный (для прод-сценария понадобится Redis Cluster).
  С хоста проброшен порт 6379. Если он у вас занят локальным Redis,
  создайте `docker-compose.override.yml` (он в .gitignore) с
  ремапом — пример лежит в `docker-compose.override.example.yml`.
- `room:…` ключи в Redis имеют TTL = срок проживания + 24ч. Если у вас
  поток в сотни тысяч заявок — пересмотрите политику очистки.
- При `--scale orchestrator=N` нужно поднять отдельно — у него фиксированный
  `container_name` и проброс порта 8000. Сейчас это не нужно.
