package state

import (
	"context"
	"fmt"
	"time"

	"github.com/redis/go-redis/v9"
)

// Store — обёртка над Redis с автоматическим префиксом ключей роли.
// Если Enabled = false, методы возвращают nil/zero — позволяет ролям без состояния
// не тащить отдельную ветку.
type Store struct {
	rdb     *redis.Client
	prefix  string
	enabled bool
}

func NewStore(url, prefix string, enabled bool) (*Store, error) {
	if !enabled {
		return &Store{enabled: false}, nil
	}
	opts, err := redis.ParseURL(url)
	if err != nil {
		return nil, fmt.Errorf("parse redis url: %w", err)
	}
	rdb := redis.NewClient(opts)
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	if err := rdb.Ping(ctx).Err(); err != nil {
		return nil, fmt.Errorf("redis ping: %w", err)
	}
	return &Store{rdb: rdb, prefix: prefix, enabled: true}, nil
}

func (s *Store) Enabled() bool { return s != nil && s.enabled }

func (s *Store) key(k string) string { return s.prefix + k }

func (s *Store) Set(ctx context.Context, k, v string, ttl time.Duration) error {
	if !s.Enabled() {
		return nil
	}
	return s.rdb.Set(ctx, s.key(k), v, ttl).Err()
}

func (s *Store) Get(ctx context.Context, k string) (string, error) {
	if !s.Enabled() {
		return "", nil
	}
	v, err := s.rdb.Get(ctx, s.key(k)).Result()
	if err == redis.Nil {
		return "", nil
	}
	return v, err
}

func (s *Store) Del(ctx context.Context, k string) error {
	if !s.Enabled() {
		return nil
	}
	return s.rdb.Del(ctx, s.key(k)).Err()
}

// SetNX — атомарное "захвати, если свободно". Возвращает true, если ключ был создан.
func (s *Store) SetNX(ctx context.Context, k, v string, ttl time.Duration) (bool, error) {
	if !s.Enabled() {
		return true, nil
	}
	return s.rdb.SetNX(ctx, s.key(k), v, ttl).Result()
}

// Incr — атомарный инкремент (для счётчиков загрузки агентов в аукционе).
func (s *Store) Incr(ctx context.Context, k string) (int64, error) {
	if !s.Enabled() {
		return 0, nil
	}
	return s.rdb.Incr(ctx, s.key(k)).Result()
}

func (s *Store) Decr(ctx context.Context, k string) (int64, error) {
	if !s.Enabled() {
		return 0, nil
	}
	return s.rdb.Decr(ctx, s.key(k)).Result()
}

// Raw возвращает нижележащий клиент — для нечастых нестандартных операций.
func (s *Store) Raw() *redis.Client { return s.rdb }
