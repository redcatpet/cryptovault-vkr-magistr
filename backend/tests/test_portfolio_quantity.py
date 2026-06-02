"""Validation for MOEX share quantities."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.portfolio import TransactionType
from app.schemas.portfolio import TransactionCreate
from app.services.portfolio_service import _assert_can_reduce_holding


def _payload(quantity: float) -> dict:
    return {
        "ticker": "SBER",
        "name": "Сбербанк",
        "tx_type": TransactionType.BUY,
        "quantity": quantity,
        "price": 250.0,
        "fee": 0.0,
        "executed_at": datetime.now(timezone.utc),
    }


def test_transaction_quantity_accepts_whole_shares() -> None:
    tx = TransactionCreate(**_payload(10))
    assert tx.quantity == 10


def test_transaction_quantity_rejects_fractional_shares() -> None:
    with pytest.raises(ValidationError):
        TransactionCreate(**_payload(10.5))


def test_cannot_sell_missing_holding() -> None:
    with pytest.raises(HTTPException) as exc:
        _assert_can_reduce_holding(
            current_quantity=Decimal("0"),
            requested_quantity=Decimal("1"),
            ticker="SBER",
        )
    assert exc.value.status_code == 400


def test_cannot_sell_more_than_current_holding() -> None:
    with pytest.raises(HTTPException) as exc:
        _assert_can_reduce_holding(
            current_quantity=Decimal("3"),
            requested_quantity=Decimal("4"),
            ticker="SBER",
        )
    assert exc.value.status_code == 400


def test_can_sell_current_holding_quantity() -> None:
    _assert_can_reduce_holding(
        current_quantity=Decimal("3"),
        requested_quantity=Decimal("3"),
        ticker="SBER",
    )
