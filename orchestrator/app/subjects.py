"""NATS subjects — единый список (см. CLAUDE.md §5)."""

SEARCH_REQUEST = "tasks.search"
SEARCH_RESULT = "tasks.search.result"

BOOKING_BID = "tasks.booking.bid"
BOOKING_OFFER = "tasks.booking.offer"
BOOKING_ASSIGN = "tasks.booking.assign"
BOOKING_RESULT = "tasks.booking.result"

PAYMENT_REQUEST = "tasks.payment"
PAYMENT_RESULT = "tasks.payment.result"

CANCELLATION_REQUEST = "tasks.cancellation"
CANCELLATION_RESULT = "tasks.cancellation.result"

LLM_QUERY = "tasks.llm.query"
LLM_RESPONSE = "tasks.llm.response"
