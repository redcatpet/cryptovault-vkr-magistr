"""Tests for the analytics math helpers."""

from app.services.analytics_service import (
    _max_drawdown,
    _mean,
    _pearson,
    _returns_from_prices,
    _std,
)


def test_returns_basic() -> None:
    assert _returns_from_prices([100, 110, 99]) == [0.1, -0.1]


def test_std_zero_for_single_value() -> None:
    assert _std([1.0]) == 0.0


def test_pearson_perfect_positive() -> None:
    a = [1.0, 2.0, 3.0, 4.0]
    b = [2.0, 4.0, 6.0, 8.0]
    assert abs(_pearson(a, b) - 1.0) < 1e-9


def test_pearson_perfect_negative() -> None:
    a = [1.0, 2.0, 3.0, 4.0]
    b = [4.0, 3.0, 2.0, 1.0]
    assert abs(_pearson(a, b) + 1.0) < 1e-9


def test_max_drawdown() -> None:
    prices = [100, 120, 90, 95, 80, 85]
    # peak 120 → 80 = 33.333%
    assert round(_max_drawdown(prices), 2) == 33.33


def test_mean_empty() -> None:
    assert _mean([]) == 0.0
