# Лабораторная работа №13 — Мультиагентная система бронирования гостиниц

**Студент:** [ЗАПОЛНИТЬ_ФИО]
**Группа:** [ЗАПОЛНИТЬ_ГРУППА]
**Лабораторная работа:** №13 — Мультиагентные системы
**Вариант:** 6 — Бронирование гостиниц
**Уровень сложности:** ПОВЫШЕННАЯ

> В методичке вариант 6 числится как «средний», но работа выполнена на **повышенной** сложности (7 заданий второго блока из 8).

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

## Выполненные задания повышенной сложности (7 из 8)

- [x] **1.** Полная система из 3–5 агентов на Go (4 роли через универсального агента + конфиги)
- [x] **2.** Pipeline: `Room Search → Booking → Payment → Notification`
- [x] **3.** Распределённая трассировка (OpenTelemetry + Jaeger)
- [x] **4.** Состояние в Redis (брони с TTL + кеш поиска)
- [x] **5.** Демо динамического масштабирования через `docker compose up --scale booking=N` ([`docs/scaling.md`](docs/scaling.md))
- [x] **6.** Аукционное распределение задач между booking-агентами (cost = load_factor·10 + (5 − hotel_rating)·5)
- [x] **7.** LLM-агент (Python + OpenRouter, модель DeepSeek)
- [x] **8.** Web-интерфейс (FastAPI + Jinja2)

Не выполнено (по согласованию): настоящий автоскейлер через Docker API / K8s — вместо него демо `--scale`.

---

## Структура

```
agents/         универсальный Go-агент + 4 MD-конфига ролей
orchestrator/   Python: FastAPI + оркестратор + dashboard
llm-agent/      Python: LLM-консьерж (OpenRouter)
docs/           architecture, pipeline, auction, scaling, tracing
```

## Тесты

```bash
cd agents && go test ./...
cd orchestrator && pytest
```
