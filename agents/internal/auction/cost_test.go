package auction

import (
	"math"
	"testing"
)

func TestEvalFormulas(t *testing.T) {
	cases := []struct {
		name    string
		formula string
		vars    map[string]float64
		want    float64
	}{
		{
			name:    "booking cost formula from booking.md",
			formula: "load_factor * 10 + (5 - hotel_rating) * 5",
			vars:    map[string]float64{"load_factor": 0.2, "hotel_rating": 4.6},
			want:    0.2*10 + (5-4.6)*5,
		},
		{
			name:    "simple add/sub",
			formula: "1 + 2 - 3",
			vars:    nil,
			want:    0,
		},
		{
			name:    "precedence",
			formula: "2 + 3 * 4",
			vars:    nil,
			want:    14,
		},
		{
			name:    "parens",
			formula: "(2 + 3) * 4",
			vars:    nil,
			want:    20,
		},
		{
			name:    "unary minus",
			formula: "-2 * 3",
			vars:    nil,
			want:    -6,
		},
		{
			name:    "case insensitive vars",
			formula: "Hotel_Rating",
			vars:    map[string]float64{"hotel_rating": 4.7},
			want:    4.7,
		},
		{
			name:    "float",
			formula: "1.5 * 2",
			vars:    nil,
			want:    3.0,
		},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got, err := Eval(tc.formula, tc.vars)
			if err != nil {
				t.Fatalf("eval: %v", err)
			}
			if math.Abs(got-tc.want) > 1e-9 {
				t.Fatalf("eval = %v, want %v", got, tc.want)
			}
		})
	}
}

func TestEvalErrors(t *testing.T) {
	cases := []struct {
		name    string
		formula string
	}{
		{"missing paren", "(1 + 2"},
		{"unknown var", "foo + 1"},
		{"trailing garbage", "1 + 2 garbage"},
		{"div zero", "1 / 0"},
		{"empty", ""},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := Eval(tc.formula, nil); err == nil {
				t.Fatalf("expected error for %q", tc.formula)
			}
		})
	}
}
