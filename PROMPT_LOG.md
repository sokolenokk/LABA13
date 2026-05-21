# Журнал промптов

Журнал работы с Claude Code (Opus 4.7) при выполнении лабораторной работы №13.
Заполняется по ходу работы. Каждая запись — отдельный шаг проекта.

---

## [2026-05-21 14:45] Шаг 1: скелет проекта
**Модель:** Claude Code (Opus 4.7)
**Цель:** Развернуть структуру каталогов и пустые манифесты по плану из CLAUDE.md (раздел 4).
**Промпт (суть):** «Создай скелет проекта по структуре из CLAUDE.md: agents/, orchestrator/, llm-agent/, docs/, README.md, PROMPT_LOG.md, docker-compose.yml, .env.example, .gitignore.»
**Результат:** Дерево каталогов создано, заведены пустые `go.mod`, `requirements.txt`, минимальные `main.py`, шаблон `.env.example`, базовый `.gitignore` (CLAUDE.md и .env исключены из репозитория). Коммит `6dba758`.

## [2026-05-21 14:48] Шаг 2: базовый NATS + инфраструктура в Compose
**Модель:** Claude Code (Opus 4.7)
**Цель:** Поднять NATS, Redis, Jaeger в `docker-compose.yml` с healthcheck и общей сетью `lab13-net`.
**Промпт (суть):** «Сконфигурируй docker-compose: nats:2.10 (порты 4222/8222), redis:7 с volume, jaeger:all-in-one (OTLP 4317/4318, UI 16686), сеть lab13-net, healthchecks. Сервисы оркестратора и агентов пока заглушки.»
**Результат:** `docker-compose.yml` готов, инфраструктурные сервисы стартуют, healthchecks проходят. Часть коммита `6dba758` (инфраструктура шла единой единицей со скелетом).

## [2026-05-21 14:55] Шаг 3: универсальный Go-агент (core)
**Модель:** Claude Code (Opus 4.7)
**Цель:** Реализовать ядро универсального Go-агента: парсер Markdown-конфигов (YAML frontmatter + тело), обёртки NATS/Redis/OpenTelemetry, реестр ролей.
**Промпт (суть):** «Сделай парсер `configs/*.md`: вынь YAML frontmatter в структуру (`role`, `subscribes`, `publishes`, `queue_group`, `state`, `auction`), оставь тело markdown для людей. Добавь wrapper-ы для NATS (подписки/публикация/queue group), Redis-клиент, инициализацию OTel/OTLP. Сделай реестр ролей через интерфейс `Role.Handle(msg)` и заглушку `noop` для всех ролей на этом шаге.»
**Результат:** Готовы пакеты `internal/config`, `internal/nats`, `internal/state`, `internal/tracing`, `internal/role` (интерфейс + noop). `cmd/agent/main.go` читает `CONFIG_PATH`, поднимает подписки. Unit-тесты для парсера конфигов проходят. Коммит `ca53e24`.

## [2026-05-21 15:02] Шаг 4: бизнес-логика 4 ролей + актуальные конфиги
**Модель:** Claude Code (Opus 4.7)
**Цель:** Реализовать роли `room_search`, `booking`, `payment`, `cancellation` и довести их Markdown-конфиги до читабельного вида с описанием бизнес-правил, ставок аукциона и схем NATS.
**Промпт (суть):** «На базе универсального агента (шаг 3) реализуй 4 роли. `room_search` отвечает на `tasks.search` из статичного каталога отелей (`catalog.go`) и возвращает варианты в `tasks.search.result`. `booking` участвует в аукционе: на `tasks.booking.bid` считает cost (`load_factor*10 + (5-hotel_rating)*5`) и отправляет `BookingOffer`; на `tasks.booking.assign` атомарно захватывает номер через `SETNX booking:room:...`, инкрементит счётчик загрузки, публикует `BookingResult` и `PaymentRequest`. `payment` — псевдо-эквайринг (детерминированный успех/неуспех по `order_id`). `cancellation` — отменяет бронь и публикует событие возврата. Обнови соответствующие markdown-конфиги: описание, бизнес-правила, формула cost, queue_group.»
**Результат:** Добавлены файлы `agents/internal/role/{room_search,booking,payment,cancellation,catalog,payloads}.go`, обновлены 4 конфига. `go vet ./...` и `go test ./...` проходят. Коммит `4096420`.

## [2026-05-21 15:25] Шаг 5: Python-оркестратор (FastAPI + NATS-клиент + POST /booking)
**Модель:** Claude Code (Opus 4.7)
**Цель:** Поднять полноценный Python-оркестратор, который принимает HTTP-заявку на бронирование и публикует первое сообщение pipeline в NATS (`tasks.search`). Подписку на результаты добавим на шаге 6.
**Промпт (суть):** «Раскатай `orchestrator/app/`: `config.py` (env-настройки), `subjects.py` (единые NATS-сабжекты), `message.py` (Envelope, совместимый с Go-конвертом — task_id/trace_id/type/payload/metadata + source_agent/reply_to), `nats_client.py` (обёртка над `nats-py` с publish/subscribe), `state.py` (in-memory TaskStore + TaskRecord c историей переходов), `orchestrator.py` (логика `start_booking`: генерация order_id/trace_id, регистрация задачи в статусе `searching`, публикация Envelope в `tasks.search`), `api/routes.py` (`POST /api/booking`, `GET /api/tasks`, `GET /api/tasks/{id}` с валидацией дат через pydantic). `main.py` собирает приложение через FastAPI lifespan (подключение NATS на старте, drain на shutdown). Добавь pytest-тесты с моком NATS, чтобы убедиться, что POST публикует search-сабжект, задача появляется в списке и невалидные даты возвращают 422.»
**Результат:** Готовы модули `app/{config,subjects,message,nats_client,state,orchestrator}.py`, `app/api/routes.py`, обновлён `app/main.py` (lifespan, /health показывает статус NATS). Тесты `orchestrator/tests/test_api_booking.py` (3 шт.) проходят в локальном venv с python3.13. Коммит `f92287d`.

## [2026-05-21 15:45] Шаг 6: pipeline-движок (search → booking → payment, отмена)
**Модель:** Claude Code (Opus 4.7)
**Цель:** Подключить подписки оркестратора на result-сабжекты и реализовать конечный автомат задачи: `searching → booking → paying → done/failed` плюс ветка отмены.
**Промпт (суть):** «Добавь `app/pipeline.py` с классом `Pipeline`, который в `start()` подписывается на `tasks.search.result`, `tasks.booking.result`, `tasks.payment.result`, `tasks.cancellation.result`. Логика переходов: search.result → выбрать комнату с максимальным рейтингом → опубликовать `tasks.booking.assign` (на шаге 6 без аукциона, прямой assign; шаг 8 заменит на bid). booking.result со status=booked → перейти в `paying` без публикации payment (его уже отправил Go-агент booking сам — это видно в `agents/internal/role/booking.go:111-130`). payment.result со status=paid → `done`, иначе `failed`. Добавь `request_cancellation(order_id)` для эндпоинта `POST /api/tasks/{id}/cancel`. Подключи Pipeline в lifespan `main.py`, добавь маршрут отмены. Тесты pytest-asyncio: вызовы handler-методов напрямую с FakeNats — что subscribe регистрирует 4 сабжекта, search→assign выбирает Marriott (рейтинг выше Hilton), пустой rooms → failed, booked → paying БЕЗ публикации payment, rejected → failed с reason, paid → done, отмена без booking_id → None.»
**Результат:** Создан `orchestrator/app/pipeline.py`, обновлён `main.py` (запуск Pipeline в lifespan), добавлен `POST /api/tasks/{order_id}/cancel` в `routes.py`. Тесты `tests/test_pipeline.py` (9 шт.) + старые (3 шт.) — все 12 зелёные. Pipeline замкнут: оркестратор только наблюдает за `booking.result`/`payment.result`, а payment-запрос инициирует сам booking-агент (это сохраняет атомарность «забронировал → попросил оплатить» на стороне Go).
