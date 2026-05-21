---
role: room_search
subscribes:
  - tasks.search
publishes:
  - tasks.search.result
queue_group: room-search-workers
state:
  enabled: true
  prefix: "search:"
---

# Room Search Agent

## Назначение
Поиск свободных номеров по критериям (отель, город, даты, число гостей).

## Бизнес-правила
1. Принимает `SearchRequest` (hotel/city/check_in/check_out/guests/order_id).
2. Проверяет кеш Redis по детерминированному хешу запроса (`search:cache:<sha1>`).
   - HIT — отдаёт результат из кеша.
   - MISS — фильтрует in-memory каталог отелей, складывает результат на 60 секунд.
3. Публикует `SearchResult` (список номеров) в `tasks.search.result`.

## Очередь
Подписан в queue-group `room-search-workers` — горизонтально масштабируется,
сообщение получает ровно один экземпляр.
