---
role: payment
subscribes:
  - tasks.payment
publishes:
  - tasks.payment.result
queue_group: payment-workers
state:
  enabled: false
---

# Payment Agent

## Назначение
Имитация работы платёжного шлюза (учебный сценарий).

## Бизнес-правила
1. Принимает `PaymentRequest{order_id, booking_id, amount}`.
2. Имитирует задержку 200–600 мс.
3. С вероятностью 90% — `status:"paid"` с `txn_id` (UUID).
   С вероятностью 10% — `status:"failed", reason:"gateway_declined"`.
4. Публикует `PaymentResult` в `tasks.payment.result`.

## Очередь
Queue-group `payment-workers` — масштабируется горизонтально.
