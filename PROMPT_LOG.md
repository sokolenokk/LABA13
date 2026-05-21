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
**Результат:** Добавлены файлы `agents/internal/role/{room_search,booking,payment,cancellation,catalog,payloads}.go`, обновлены 4 конфига. `go vet ./...` и `go test ./...` проходят. Коммитим как «feat(roles): business logic for 4 roles + actualized markdown configs».
