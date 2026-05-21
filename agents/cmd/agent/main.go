package main

import (
	"log"
	"os"
	"time"
)

func main() {
	cfgPath := os.Getenv("CONFIG_PATH")
	if cfgPath == "" {
		log.Fatal("CONFIG_PATH is required")
	}
	log.Printf("[stub] universal agent starting with config=%s", cfgPath)
	log.Println("[stub] real implementation comes in step 3 — sleeping forever")
	for {
		time.Sleep(time.Hour)
	}
}
