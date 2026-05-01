"""Portfolio and transaction business logic."""

from __future__ import annotations

from decimal import Decimal
from typing import Iterable

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.metrics import portfolio_operations, transactions_recorded
from app.integrations.coingecko import CoinGeckoError, get_coingecko
from app.models.portfolio import (
    Holding,
    Portfolio,
    Transaction,
    TransactionType,
)
from app.models.user import User
from app.schemas.portfolio import (
    HoldingWithMarket,
    PortfolioCreate,
    PortfolioSummary,
    PortfolioUpdate,
    TransactionCreate,
)

logger = get_logger(__name__)

ZERO = Decimal("0")


def _to_decimal(value) -> Decimal:
    """Normalise any incoming number to Decimal without losing precision.
    Converts via `str()` because `Decimal(float)` inherits float's binary imprecision.
    """
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


# ---------------------------------------------------------------- Portfolios


async def list_portfolios(db: AsyncSession, user: User) -> list[Portfolio]:
    result = await db.scalars(
        select(Portfolio).where(Portfolio.user_id == user.id).order_by(Portfolio.created_at.desc())
    )
    return list(result.all())


async def create_portfolio(
    db: AsyncSession, user: User, payload: PortfolioCreate
) -> Portfolio:
    portfolio = Portfolio(
        user_id=user.id,
        name=payload.name,
        description=payload.description,
    )
    db.add(portfolio)
    await db.commit()
    await db.refresh(portfolio)
    portfolio_operations.labels(operation="create").inc()
    return portfolio


async def get_portfolio(
    db: AsyncSession, user: User, portfolio_id: int
) -> Portfolio:
    portfolio = await db.get(Portfolio, portfolio_id)
    if not portfolio or portfolio.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")
    return portfolio


async def update_portfolio(
    db: AsyncSession, user: User, portfolio_id: int, payload: PortfolioUpdate
) -> Portfolio:
    portfolio = await get_portfolio(db, user, portfolio_id)
    if payload.name is not None:
        portfolio.name = payload.name
    if payload.description is not None:
        portfolio.description = payload.description
    await db.commit()
    await db.refresh(portfolio)
    return portfolio


async def delete_portfolio(
    db: AsyncSession, user: User, portfolio_id: int
) -> None:
    portfolio = await get_portfolio(db, user, portfolio_id)
    await db.delete(portfolio)
    await db.commit()


# ---------------------------------------------------------------- Transactions


async def list_transactions(
    db: AsyncSession, user: User, portfolio_id: int
) -> list[Transaction]:
    await get_portfolio(db, user, portfolio_id)
    result = await db.scalars(
        select(Transaction)
        .where(Transaction.portfolio_id == portfolio_id)
        .order_by(Transaction.executed_at.desc())
    )
    return list(result.all())


async def create_transaction(
    db: AsyncSession, user: User, portfolio_id: int, payload: TransactionCreate
) -> Transaction:
    portfolio = await get_portfolio(db, user, portfolio_id)
    tx = Transaction(
        portfolio_id=portfolio.id,
        coin_id=payload.coin_id,
        symbol=payload.symbol.upper(),
        name=payload.name,
        tx_type=payload.tx_type,
        quantity=_to_decimal(payload.quantity),
        price=_to_decimal(payload.price),
        fee=_to_decimal(payload.fee),
        notes=payload.notes,
        executed_at=payload.executed_at,
    )
    db.add(tx)
    await db.flush()

    await _recompute_holding(db, portfolio_id, payload.coin_id, payload.symbol, payload.name)
    await db.commit()
    await db.refresh(tx)
    transactions_recorded.labels(tx_type=payload.tx_type.value).inc()
    return tx


async def delete_transaction(
    db: AsyncSession, user: User, portfolio_id: int, tx_id: int
) -> None:
    await get_portfolio(db, user, portfolio_id)
    tx = await db.get(Transaction, tx_id)
    if not tx or tx.portfolio_id != portfolio_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    coin_id, symbol, name = tx.coin_id, tx.symbol, tx.name
    await db.delete(tx)
    await db.flush()
    await _recompute_holding(db, portfolio_id, coin_id, symbol, name)
    await db.commit()


async def _recompute_holding(
    db: AsyncSession,
    portfolio_id: int,
    coin_id: str,
    symbol: str,
    name: str,
) -> None:
    """Re-derive the aggregated holding from all transactions for a coin.

    O(n) in the number of transactions for this coin in this portfolio. For
    typical B2C use (<1000 tx per user) this is fine; for heavy users we'd
    switch to an incremental update on create/delete.
    """
    txs = list(
        await db.scalars(
            select(Transaction).where(
                Transaction.portfolio_id == portfolio_id,
                Transaction.coin_id == coin_id,
            )
        )
    )
    quantity = ZERO
    total_cost = ZERO
    for tx in txs:
        q = _to_decimal(tx.quantity)
        p = _to_decimal(tx.price)
        if tx.tx_type in (TransactionType.BUY, TransactionType.TRANSFER_IN):
            quantity += q
            total_cost += q * p
        else:  # SELL or TRANSFER_OUT
            if quantity > 0:
                avg_cost = total_cost / quantity
                total_cost -= min(q, quantity) * avg_cost
            quantity -= q
            if quantity < 0:
                quantity = ZERO
                total_cost = ZERO

    holding = await db.scalar(
        select(Holding).where(
            Holding.portfolio_id == portfolio_id,
            Holding.coin_id == coin_id,
        )
    )

    if quantity <= 0 and holding:
        await db.delete(holding)
        return
    if quantity <= 0:
        return

    avg_price = total_cost / quantity if quantity else ZERO
    if holding is None:
        holding = Holding(
            portfolio_id=portfolio_id,
            coin_id=coin_id,
            symbol=symbol.upper(),
            name=name,
            quantity=quantity,
            avg_buy_price=avg_price,
            total_cost=total_cost,
        )
        db.add(holding)
    else:
        holding.symbol = symbol.upper()
        holding.name = name
        holding.quantity = quantity
        holding.avg_buy_price = avg_price
        holding.total_cost = total_cost


# ---------------------------------------------------------------- Summary / market


async def list_holdings(
    db: AsyncSession, user: User, portfolio_id: int
) -> list[Holding]:
    await get_portfolio(db, user, portfolio_id)
    result = await db.scalars(
        select(Holding).where(Holding.portfolio_id == portfolio_id)
    )
    return list(result.all())


async def build_summary(
    db: AsyncSession, user: User, portfolio_id: int
) -> PortfolioSummary:
    portfolio = await get_portfolio(db, user, portfolio_id)
    holdings = await list_holdings(db, user, portfolio_id)

    prices: dict[str, Decimal | None] = {}
    images: dict[str, str] = {}
    if holdings:
        coin_ids = [h.coin_id for h in holdings]
        cg = get_coingecko()
        try:
            markets = await cg.list_coins_markets(
                vs_currency=(user.display_currency or "usd").lower(),
                per_page=len(coin_ids),
                ids=coin_ids,
                price_change_percentage="",
            )
        except (CoinGeckoError, Exception) as exc:
            # Keep holdings visible with "price unavailable" instead of fake 0 —
            # UI rendered $0 would mislead the user into thinking their portfolio
            # crashed. We log so the operator knows upstream is down.
            logger.warning("portfolio.coingecko_unavailable", error=str(exc))
            markets = []
        for row in markets:
            price = row.get("current_price")
            prices[row["id"]] = _to_decimal(price) if price is not None else None
            if row.get("image"):
                images[row["id"]] = row["image"]

    total_market = ZERO
    total_cost = ZERO
    have_any_price = False
    enriched: list[HoldingWithMarket] = []
    for h in holdings:
        qty = _to_decimal(h.quantity)
        cost = _to_decimal(h.total_cost)
        current_price = prices.get(h.coin_id)
        if current_price is not None:
            have_any_price = True
            market_value = current_price * qty
            total_market += market_value
        else:
            market_value = None
        total_cost += cost

        pnl: Decimal | None = None
        pnl_pct: Decimal | None = None
        if market_value is not None:
            pnl = market_value - cost
            if cost > 0:
                pnl_pct = (pnl / cost) * 100

        enriched.append(
            HoldingWithMarket(
                id=h.id,
                portfolio_id=h.portfolio_id,
                coin_id=h.coin_id,
                symbol=h.symbol,
                name=h.name,
                quantity=float(qty),
                avg_buy_price=float(_to_decimal(h.avg_buy_price)),
                total_cost=float(cost),
                current_price=float(current_price) if current_price is not None else None,
                market_value=float(market_value) if market_value is not None else None,
                unrealized_pnl=float(pnl) if pnl is not None else None,
                unrealized_pnl_percent=float(pnl_pct) if pnl_pct is not None else None,
                image=images.get(h.coin_id),
            )
        )

    if total_market > 0:
        for h in enriched:
            if h.market_value and h.market_value > 0:
                h.allocation_percent = (h.market_value / float(total_market)) * 100

    pnl_total = total_market - total_cost
    pnl_pct_total = (pnl_total / total_cost * 100) if total_cost > 0 else ZERO

    enriched.sort(key=lambda x: (x.market_value or 0.0), reverse=True)

    return PortfolioSummary(
        portfolio=portfolio,  # type: ignore[arg-type]
        total_cost=float(total_cost),
        market_value=float(total_market),
        unrealized_pnl=float(pnl_total),
        unrealized_pnl_percent=float(pnl_pct_total),
        holdings=enriched,
    )
