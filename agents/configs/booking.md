---
role: booking
subscribes:
  - tasks.booking.bid
  - tasks.booking.assign
publishes:
  - tasks.booking.offer
  - tasks.booking.result
  - tasks.payment
queue_group: booking-workers
state:
  enabled: true
  prefix: "booking:"
auction:
  enabled: true
  cost_formula: "load_factor * 10 + (5 - hotel_rating) * 5"
---

# Booking Agent (заглушка — детали в шаге 4)
