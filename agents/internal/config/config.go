package config

import (
	"bytes"
	"errors"
	"fmt"
	"os"
	"strings"

	"gopkg.in/yaml.v3"
)

// Config — данные роли, прочитанные из Markdown-конфига.
// Источник — frontmatter (YAML между --- ---) в файле configs/<role>.md.
type Config struct {
	Role       string      `yaml:"role"`
	Subscribes []string    `yaml:"subscribes"`
	Publishes  []string    `yaml:"publishes"`
	QueueGroup string      `yaml:"queue_group"`
	State      StateCfg    `yaml:"state"`
	Auction    AuctionCfg  `yaml:"auction"`
	Settings   map[string]any `yaml:"settings"`

	// Body — текст после frontmatter (для человека-читателя, в логике не используется).
	Body string `yaml:"-"`
}

type StateCfg struct {
	Enabled bool   `yaml:"enabled"`
	Prefix  string `yaml:"prefix"`
}

type AuctionCfg struct {
	Enabled     bool   `yaml:"enabled"`
	CostFormula string `yaml:"cost_formula"`
}

// LoadFromFile читает MD-файл, выделяет frontmatter и распаковывает в Config.
func LoadFromFile(path string) (*Config, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("read config %s: %w", path, err)
	}
	return Parse(raw)
}

// Parse выделяет YAML frontmatter между первыми двумя строками "---"
// и парсит его. Тело сохраняется в Config.Body.
func Parse(raw []byte) (*Config, error) {
	front, body, err := splitFrontmatter(raw)
	if err != nil {
		return nil, err
	}

	var cfg Config
	if err := yaml.Unmarshal(front, &cfg); err != nil {
		return nil, fmt.Errorf("parse frontmatter: %w", err)
	}
	cfg.Body = string(body)

	if cfg.Role == "" {
		return nil, errors.New("config: role is required")
	}
	return &cfg, nil
}

func splitFrontmatter(raw []byte) (front, body []byte, err error) {
	// Допускаем UTF-8 BOM и CRLF в начале файла.
	raw = bytes.TrimPrefix(raw, []byte{0xEF, 0xBB, 0xBF})
	trim := bytes.TrimLeft(raw, " \t\r\n")
	if !bytes.HasPrefix(trim, []byte("---")) {
		return nil, nil, errors.New("config: missing frontmatter (---)")
	}

	lines := strings.SplitN(string(trim), "\n", 2)
	if len(lines) < 2 {
		return nil, nil, errors.New("config: malformed frontmatter")
	}
	rest := lines[1]

	end := strings.Index(rest, "\n---")
	if end < 0 {
		return nil, nil, errors.New("config: frontmatter not terminated by ---")
	}
	front = []byte(rest[:end])
	tail := rest[end+len("\n---"):]
	tail = strings.TrimLeft(tail, "\r\n")
	body = []byte(tail)
	return front, body, nil
}
