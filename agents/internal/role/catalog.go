package role

// Hotel — статичный каталог отелей. Лежит в коде, потому что lab — учебная,
// и реальный сторонний источник тут не нужен.
type Hotel struct {
	Name   string
	City   string
	Rating float64
	Rooms  []Room
}

type Room struct {
	ID       string
	Capacity int
	Price    int
}

var DefaultCatalog = []Hotel{
	{
		Name: "Hilton", City: "Moscow", Rating: 4.6,
		Rooms: []Room{
			{ID: "101", Capacity: 2, Price: 8500},
			{ID: "102", Capacity: 2, Price: 8500},
			{ID: "201", Capacity: 4, Price: 14000},
		},
	},
	{
		Name: "Marriott", City: "Moscow", Rating: 4.7,
		Rooms: []Room{
			{ID: "301", Capacity: 2, Price: 9200},
			{ID: "302", Capacity: 3, Price: 11500},
		},
	},
	{
		Name: "Ibis", City: "Saint-Petersburg", Rating: 4.1,
		Rooms: []Room{
			{ID: "11", Capacity: 2, Price: 5400},
			{ID: "12", Capacity: 2, Price: 5400},
			{ID: "21", Capacity: 4, Price: 8900},
		},
	},
	{
		Name: "Azimut", City: "Saint-Petersburg", Rating: 4.3,
		Rooms: []Room{
			{ID: "501", Capacity: 2, Price: 6200},
			{ID: "502", Capacity: 3, Price: 8400},
		},
	},
}

// findRooms возвращает варианты, удовлетворяющие фильтрам запроса.
func findRooms(req SearchRequest) []RoomOffer {
	var out []RoomOffer
	for _, h := range DefaultCatalog {
		if req.Hotel != "" && h.Name != req.Hotel {
			continue
		}
		if req.City != "" && h.City != req.City {
			continue
		}
		for _, r := range h.Rooms {
			if req.Guests > 0 && r.Capacity < req.Guests {
				continue
			}
			out = append(out, RoomOffer{
				Hotel: h.Name, City: h.City, Rating: h.Rating,
				RoomID: r.ID, Capacity: r.Capacity, Price: r.Price,
			})
		}
	}
	return out
}

// hotelRating возвращает рейтинг отеля по имени (для cost-функции аукциона).
func hotelRating(name string) float64 {
	for _, h := range DefaultCatalog {
		if h.Name == name {
			return h.Rating
		}
	}
	return 3.0
}
