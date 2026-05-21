# Лабораторная работа №13 — Мультиагентная система бронирования гостиниц

**Студент:** Соколовский Степан Васильевич
**Группа:** 221131
**Лабораторная работа:** №13 — Мультиагентные системы
**Вариант:** 6 — Бронирование гостиниц
**Уровень сложности:** ПОВЫШЕННАЯ

---

## Архитектура

- **4 Go-агента** (универсальный бинарь + Markdown-конфиги ролей):
  Room Search, Booking, Payment, Cancellation
- **1 Python LLM-агент** (OpenRouter API) — консьерж
- **Python-оркестратор** (asyncio + nats-py + FastAPI)
- **Брокер:** NATS 2.10
- **Состояние:** Redis 7
- **Трассировка:** Jaeger + OpenTelemetry (OTLP)
- **Web-дашборд:** FastAPI + Jinja2

Подробнее: [`docs/architecture.md`](docs/architecture.md).

---

## Запуск

```bash
cp .env.example .env
# впишите OPENROUTER_API_KEY (можно оставить пустым — LLM-агент уйдёт в fallback)
docker compose up --build
```

### Доступ
- Dashboard: <http://localhost:8000>
- Jaeger UI: <http://localhost:16686>
- NATS monitoring: <http://localhost:8222>

### Масштабирование booking-агентов (аукцион)
```bash
docker compose up --scale booking=3 --build
```

---

## Выполненные задания повышенной сложности (8 из 8)

- [x] **1.** Полная система из 3–5 агентов на Go (4 роли через универсального агента + конфиги)
- [x] **2.** Pipeline: `Room Search → Booking → Payment` плюс ветка отмены (`Cancellation`)
- [x] **3.** Распределённая трассировка (OpenTelemetry + Jaeger), [`docs/tracing.md`](docs/tracing.md)
- [x] **4.** Состояние в Redis (брони с TTL, кеш поиска, зеркало задач оркестратора с warmup после рестарта)
- [x] **5.** Динамическое автомасштабирование: отдельный сервис `autoscaler/` через Docker SDK раз в N секунд читает метрики из Redis (`pending` + `agent:load:*`) и поднимает/гасит booking-контейнеры в пределах `[min, max]`, [`docs/scaling.md`](docs/scaling.md)
- [x] **6.** Аукционное распределение задач между booking-агентами (cost-формула из md-конфига роли), [`docs/auction.md`](docs/auction.md)
- [x] **7.** LLM-агент (Python + OpenRouter, модель DeepSeek; mock-fallback без ключа)
- [x] **8.** Web-интерфейс (FastAPI + Jinja2) — форма брони, LLM-чат, список задач с polling, страница деталей со ссылкой на Jaeger trace

Все 8 заданий выполнены.

---

## Структура

```
agents/         универсальный Go-агент + 4 MD-конфига ролей + cost-калькулятор аукциона
orchestrator/   Python: FastAPI + pipeline + аукцион + Redis-зеркало + dashboard
llm-agent/      Python: LLM-консьерж (OpenRouter / DeepSeek)
autoscaler/     Python: автоскейлер booking-агентов через Docker SDK + метрики из Redis
docs/           architecture, pipeline, auction, scaling, tracing
PROMPT_LOG.md   журнал работы с Claude Code (Opus 4.7), пошагово
```

## Тесты

```bash
cd agents      && go test ./...                          # 4 пакета (auction, config, message, role)
cd orchestrator && python -m venv .venv && \
                  .venv/bin/pip install -r requirements-dev.txt && \
                  .venv/bin/python -m pytest tests/       # 34 кейса
cd llm-agent   && python -m venv .venv && \
                  .venv/bin/pip install -r requirements-dev.txt && \
                  .venv/bin/python -m pytest tests/       # 7 кейсов
cd autoscaler  && python -m venv .venv && \
                  .venv/bin/pip install -r requirements-dev.txt && \
                  .venv/bin/python -m pytest tests/       # 12 кейсов
```

Все Python-зависимости тестов (`fakeredis`, `pytest-asyncio`) — в `requirements-dev.txt`,
в production-образ не попадают: каждый Dockerfile ставит только `requirements.txt`.

## REST API оркестратора

| Метод | Путь | Что |
|---|---|---|
| `POST` | `/api/booking` | новая бронь — `{hotel, city, check_in, check_out, guests}` |
| `GET`  | `/api/tasks` | список задач со статусами |
| `GET`  | `/api/tasks/{order_id}` | детали задачи |
| `POST` | `/api/tasks/{order_id}/cancel` | отмена брони |
| `POST` | `/api/llm/query` | вопрос к LLM-консьержу |
| `GET`  | `/api/llm/{task_id}` | результат LLM-запроса |
| `GET`  | `/health` | состояние NATS + Redis |
