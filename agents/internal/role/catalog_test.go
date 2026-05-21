package role

import (
	"testing"
)

func TestFindRoomsHotelFilter(t *testing.T) {
	rooms := findRooms(SearchRequest{Hotel: "Marriott", Guests: 2})
	if len(rooms) == 0 {
		t.Fatal("expected Marriott rooms")
	}
	for _, r := range rooms {
		if r.Hotel != "Marriott" {
			t.Errorf("got hotel %s in Marriott filter", r.Hotel)
		}
	}
}

func TestFindRoomsCityFilter(t *testing.T) {
	rooms := findRooms(SearchRequest{City: "Saint-Petersburg"})
	if len(rooms) == 0 {
		t.Fatal("expected SPb rooms")
	}
	for _, r := range rooms {
		if r.City != "Saint-Petersburg" {
			t.Errorf("got city %s in SPb filter", r.City)
		}
	}
}

func TestFindRoomsCapacityFilter(t *testing.T) {
	// 4 гостя → подходят только Hilton-201 (cap=4) и Ibis-21 (cap=4)
	rooms := findRooms(SearchRequest{Guests: 4})
	if len(rooms) != 2 {
		t.Fatalf("got %d rooms for guests=4, want 2: %#v", len(rooms), rooms)
	}
	for _, r := range rooms {
		if r.Capacity < 4 {
			t.Errorf("got room cap=%d", r.Capacity)
		}
	}
}

func TestFindRoomsEmptyWhenNoMatch(t *testing.T) {
	rooms := findRooms(SearchRequest{Hotel: "Ritz-Carlton"})
	if len(rooms) != 0 {
		t.Fatalf("expected empty, got %v", rooms)
	}
}

func TestFindRoomsZeroGuestsAcceptsAll(t *testing.T) {
	// Guests=0 — фильтр по вместимости отключается, возвращаются все номера каталога.
	rooms := findRooms(SearchRequest{})
	total := 0
	for _, h := range DefaultCatalog {
		total += len(h.Rooms)
	}
	if len(rooms) != total {
		t.Fatalf("got %d, want all %d", len(rooms), total)
	}
}

func TestHotelRatingKnown(t *testing.T) {
	if r := hotelRating("Marriott"); r < 4.5 || r > 4.9 {
		t.Errorf("Marriott rating %v out of expected range", r)
	}
}

func TestHotelRatingUnknownFallback(t *testing.T) {
	if r := hotelRating("Unknown Inn"); r != 3.0 {
		t.Errorf("unknown hotel rating = %v, want 3.0 fallback", r)
	}
}
