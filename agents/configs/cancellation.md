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

# Cancellation Agent (заглушка — детали в шаге 4)
