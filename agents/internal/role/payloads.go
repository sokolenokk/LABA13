package role

// Payload-схемы сообщений между агентами и оркестратором.
// Все поля совместимы с JSON-форматом из CLAUDE.md §5.

type SearchRequest struct {
	Hotel    string `json:"hotel,omitempty"`     // опционально: конкретный отель
	City     string `json:"city,omitempty"`      // опционально: фильтр по городу
	CheckIn  string `json:"check_in"`            // YYYY-MM-DD
	CheckOut string `json:"check_out"`           // YYYY-MM-DD
	Guests   int    `json:"guests"`
	OrderID  string `json:"order_id,omitempty"`  // сквозной id заявки (для pipeline)
}

type RoomOffer struct {
	Hotel    string  `json:"hotel"`
	City     string  `json:"city"`
	Rating   float64 `json:"rating"`
	RoomID   string  `json:"room_id"`
	Capacity int     `json:"capacity"`
	Price    int     `json:"price"`
}

type SearchResult struct {
	OrderID string      `json:"order_id,omitempty"`
	Rooms   []RoomOffer `json:"rooms"`
}

// BookingBid — оркестратор просит ставки на бронь.
type BookingBid struct {
	OrderID  string    `json:"order_id"`
	Room     RoomOffer `json:"room"`
	CheckIn  string    `json:"check_in"`
	CheckOut string    `json:"check_out"`
	Guests   int       `json:"guests"`
}

// BookingOffer — ответ booking-агента на bid (для шага 8).
type BookingOffer struct {
	AgentID string  `json:"agent_id"`
	OrderID string  `json:"order_id"`
	Cost    float64 `json:"cost"`
}

// BookingAssign — оркестратор назначает конкретного победителя.
type BookingAssign struct {
	AgentID  string    `json:"agent_id"`  // получатель фильтрует свои
	OrderID  string    `json:"order_id"`
	Room     RoomOffer `json:"room"`
	CheckIn  string    `json:"check_in"`
	CheckOut string    `json:"check_out"`
	Guests   int       `json:"guests"`
}

type BookingResult struct {
	OrderID   string `json:"order_id"`
	AgentID   string `json:"agent_id"`
	BookingID string `json:"booking_id,omitempty"`
	Status    string `json:"status"` // "booked" | "rejected"
	Reason    string `json:"reason,omitempty"`
	Amount    int    `json:"amount,omitempty"`
}

type PaymentRequest struct {
	OrderID   string `json:"order_id"`
	BookingID string `json:"booking_id"`
	Amount    int    `json:"amount"`
}

type PaymentResult struct {
	OrderID   string `json:"order_id"`
	BookingID string `json:"booking_id"`
	Status    string `json:"status"` // "paid" | "failed"
	Reason    string `json:"reason,omitempty"`
	TxnID     string `json:"txn_id,omitempty"`
}

type CancellationRequest struct {
	OrderID   string `json:"order_id"`
	BookingID string `json:"booking_id"`
}

type CancellationResult struct {
	OrderID   string `json:"order_id"`
	BookingID string `json:"booking_id"`
	Status    string `json:"status"` // "cancelled" | "not_found"
	Refund    int    `json:"refund,omitempty"`
}
