// Package auction содержит вычислитель cost-функции для аукциона booking-агентов.
//
// Формула задаётся в Markdown-конфиге роли (поле auction.cost_formula), например:
//
//	cost_formula: "load_factor * 10 + (5 - hotel_rating) * 5"
//
// Поддерживаются:
//   - переменные (передаются как map[string]float64)
//   - литералы (целые и дробные)
//   - бинарные операции + - * /
//   - круглые скобки
//   - унарный минус
//
// Намеренно простой парсер без сторонних зависимостей — для лабораторной достаточно.
package auction

import (
	"fmt"
	"strconv"
	"strings"
	"unicode"
)

// Eval разбирает формулу и подставляет значения переменных.
func Eval(formula string, vars map[string]float64) (float64, error) {
	p := &parser{src: formula, pos: 0, vars: vars}
	p.skipSpace()
	val, err := p.parseExpr()
	if err != nil {
		return 0, err
	}
	p.skipSpace()
	if p.pos != len(p.src) {
		return 0, fmt.Errorf("auction: unexpected trailing %q in formula", p.src[p.pos:])
	}
	return val, nil
}

type parser struct {
	src  string
	pos  int
	vars map[string]float64
}

func (p *parser) peek() byte {
	if p.pos >= len(p.src) {
		return 0
	}
	return p.src[p.pos]
}

func (p *parser) skipSpace() {
	for p.pos < len(p.src) && (p.src[p.pos] == ' ' || p.src[p.pos] == '\t') {
		p.pos++
	}
}

// expr := term (("+" | "-") term)*
func (p *parser) parseExpr() (float64, error) {
	left, err := p.parseTerm()
	if err != nil {
		return 0, err
	}
	for {
		p.skipSpace()
		c := p.peek()
		if c != '+' && c != '-' {
			return left, nil
		}
		p.pos++
		right, err := p.parseTerm()
		if err != nil {
			return 0, err
		}
		if c == '+' {
			left += right
		} else {
			left -= right
		}
	}
}

// term := factor (("*" | "/") factor)*
func (p *parser) parseTerm() (float64, error) {
	left, err := p.parseFactor()
	if err != nil {
		return 0, err
	}
	for {
		p.skipSpace()
		c := p.peek()
		if c != '*' && c != '/' {
			return left, nil
		}
		p.pos++
		right, err := p.parseFactor()
		if err != nil {
			return 0, err
		}
		if c == '*' {
			left *= right
		} else {
			if right == 0 {
				return 0, fmt.Errorf("auction: division by zero")
			}
			left /= right
		}
	}
}

// factor := ("-" factor) | "(" expr ")" | number | identifier
func (p *parser) parseFactor() (float64, error) {
	p.skipSpace()
	c := p.peek()
	if c == 0 {
		return 0, fmt.Errorf("auction: unexpected end of formula")
	}
	if c == '-' {
		p.pos++
		v, err := p.parseFactor()
		if err != nil {
			return 0, err
		}
		return -v, nil
	}
	if c == '(' {
		p.pos++
		v, err := p.parseExpr()
		if err != nil {
			return 0, err
		}
		p.skipSpace()
		if p.peek() != ')' {
			return 0, fmt.Errorf("auction: missing ')'")
		}
		p.pos++
		return v, nil
	}
	if isDigit(c) || c == '.' {
		return p.parseNumber()
	}
	if isIdentStart(c) {
		return p.parseIdent()
	}
	return 0, fmt.Errorf("auction: unexpected character %q at position %d", c, p.pos)
}

func (p *parser) parseNumber() (float64, error) {
	start := p.pos
	dot := false
	for p.pos < len(p.src) {
		c := p.src[p.pos]
		if isDigit(c) {
			p.pos++
			continue
		}
		if c == '.' && !dot {
			dot = true
			p.pos++
			continue
		}
		break
	}
	v, err := strconv.ParseFloat(p.src[start:p.pos], 64)
	if err != nil {
		return 0, fmt.Errorf("auction: bad number %q: %w", p.src[start:p.pos], err)
	}
	return v, nil
}

func (p *parser) parseIdent() (float64, error) {
	start := p.pos
	for p.pos < len(p.src) && isIdentPart(p.src[p.pos]) {
		p.pos++
	}
	name := p.src[start:p.pos]
	v, ok := p.vars[strings.ToLower(name)]
	if !ok {
		return 0, fmt.Errorf("auction: unknown variable %q", name)
	}
	return v, nil
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

func isIdentStart(c byte) bool {
	return unicode.IsLetter(rune(c)) || c == '_'
}

func isIdentPart(c byte) bool {
	return isIdentStart(c) || isDigit(c)
}
