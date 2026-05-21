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

# Room Search Agent (заглушка — детали в шаге 4)
