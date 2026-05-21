---
role: booking
subscribes:
  - tasks.booking.bid
  - tasks.booking.assign
publishes:
  - tasks.booking.offer
  - tasks.booking.result
  - tasks.payment
queue_group: ""
state:
  enabled: true
  prefix: "booking:"
auction:
  enabled: true
  cost_formula: "load_factor * 10 + (5 - hotel_rating) * 5"
---

# Booking Agent

## Назначение
Бронирование выбранного номера; участник аукциона.

## Бизнес-правила
1. На `tasks.booking.bid` — считает свою cost-функцию и публикует `BookingOffer`
   (логика аукциона — шаг 8).
2. На `tasks.booking.assign` (с `agent_id == <свой>`):
   - Атомарно захватывает номер: `SETNX booking:room:<hotel>:<room>:<check_in>`
     с TTL до даты выезда + 24ч.
   - Сохраняет заказ `booking:order:<order_id>` (для cancellation и наблюдения).
   - Инкрементит счётчик загрузки `booking:agent:load:<agent_id>` (вход в cost).
   - Публикует `BookingResult{status:"booked"}` и `PaymentRequest` на `tasks.payment`.
   - При коллизии номера — публикует `BookingResult{status:"rejected", reason:"room_taken"}`.

## Очередь
`queue_group` пустой — bid рассылается **всем** booking-агентам (для аукциона).
Adresный фильтр для assign — по `agent_id` в payload.

## Cost-функция
`load_factor * 10 + (5 - hotel_rating) * 5`
- `load_factor` — текущее число активных броней агента
- `hotel_rating` — рейтинг отеля 1..5

Чем меньше cost — тем выгоднее агенту взять заказ.
