"""Тесты чистой логики масштабирования."""
from __future__ import annotations

from app.scaler import Metrics, ScalingPolicy, decide_target


P = ScalingPolicy(min_replicas=1, max_replicas=5, per_agent_capacity=2.0, step=1)


def test_zero_pressure_holds_minimum():
    assert decide_target(Metrics(pending=0, total_load=0, current_replicas=1), P) == 1


def test_zero_pressure_scales_down_one_step():
    # хочется свернуться до min=1, но за один тик не более чем на step=1
    assert decide_target(Metrics(pending=0, total_load=0, current_replicas=3), P) == 2


def test_high_pressure_scales_up_one_step():
    # pressure=10 → raw=5 (capacity 2), but current=1 → шаг 1 → 2
    assert decide_target(Metrics(pending=10, total_load=0, current_replicas=1), P) == 2


def test_target_clamped_to_max():
    # pressure=100 → raw 50 → max=5; шагом 1 от current=2 → 3
    assert decide_target(Metrics(pending=100, total_load=0, current_replicas=2), P) == 3


def test_target_clamped_to_min():
    assert decide_target(Metrics(pending=0, total_load=0, current_replicas=1), P) == 1


def test_small_delta_applies_immediately():
    # delta=1 ≤ step=1 → возвращается целевое значение, не шаг
    assert decide_target(Metrics(pending=4, total_load=0, current_replicas=1), P) == 2


def test_load_counts_in_pressure():
    # pending=0, load=6, capacity 2 → target ceil(6/2)=3
    # current=1 → шаг 1 → 2
    assert decide_target(Metrics(pending=0, total_load=6, current_replicas=1), P) == 2
