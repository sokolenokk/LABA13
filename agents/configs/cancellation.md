---
role: cancellation
subscribes:
  - tasks.cancellation
publishes:
  - tasks.cancellation.result
queue_group: cancellation-workers
state:
  enabled: true
  prefix: "booking:"
---

# Cancellation Agent

## Назначение
Отмена брони и расчёт возврата.

## Бизнес-правила
1. Принимает `CancellationRequest{order_id, booking_id}`.
2. Читает `booking:order:<order_id>` из Redis.
   - Если нет — `status:"not_found"`.
   - Если есть — удаляет ключ номера `booking:room:<hotel>:<room>:<check_in>`,
     декрементит загрузку агента `booking:agent:load:<agent_id>`,
     возвращает `refund = price`, `status:"cancelled"`.
3. Публикует `CancellationResult` в `tasks.cancellation.result`.

## Очередь
Queue-group `cancellation-workers` — масштабируется.
