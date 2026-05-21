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

# Payment Agent (заглушка — детали в шаге 4)
