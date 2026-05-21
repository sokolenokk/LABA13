package config

import "testing"

const sample = `---
role: booking
subscribes:
  - tasks.booking.bid
  - tasks.booking.assign
publishes:
  - tasks.booking.offer
queue_group: booking-workers
state:
  enabled: true
  prefix: "booking:"
auction:
  enabled: true
  cost_formula: "load_factor * 10 + (5 - hotel_rating) * 5"
---

# Booking Agent

body text here
`

func TestParseValid(t *testing.T) {
	cfg, err := Parse([]byte(sample))
	if err != nil {
		t.Fatalf("parse: %v", err)
	}
	if cfg.Role != "booking" {
		t.Errorf("role = %q, want booking", cfg.Role)
	}
	if len(cfg.Subscribes) != 2 {
		t.Errorf("subscribes len = %d, want 2", len(cfg.Subscribes))
	}
	if !cfg.State.Enabled || cfg.State.Prefix != "booking:" {
		t.Errorf("state = %+v", cfg.State)
	}
	if !cfg.Auction.Enabled || cfg.Auction.CostFormula == "" {
		t.Errorf("auction = %+v", cfg.Auction)
	}
	if cfg.Body == "" {
		t.Errorf("body should not be empty")
	}
}

func TestParseMissingFrontmatter(t *testing.T) {
	if _, err := Parse([]byte("# just a markdown")); err == nil {
		t.Fatal("expected error for missing frontmatter")
	}
}

func TestParseMissingRole(t *testing.T) {
	in := "---\nsubscribes: [foo]\n---\nbody"
	if _, err := Parse([]byte(in)); err == nil {
		t.Fatal("expected error for missing role")
	}
}

func TestParseWithBOM(t *testing.T) {
	in := append([]byte{0xEF, 0xBB, 0xBF}, []byte(sample)...)
	if _, err := Parse(in); err != nil {
		t.Fatalf("parse with BOM: %v", err)
	}
}
