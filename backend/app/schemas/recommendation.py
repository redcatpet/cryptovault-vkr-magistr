"""Pydantic schemas for the portfolio-recommendation endpoint.

The recommendation engine reports per-security target weights (no fixed
cluster table — targets are derived from the volatility distribution of
each user's actual portfolio), the σ_p^max admissibility threshold, the
universe-level Q33/Q67/σ_max distribution snapshot, and the list of
concrete buy/sell actions.
"""

from pydantic import BaseModel

from app.models.risk_profile import RiskProfileType


class HoldingTargetRead(BaseModel):
    ticker: str
    name: str
    quantity: int
    volatility_annualised: float
    risk_group: str          # 'low' | 'mid' | 'high'
    f_coef: float
    w_tilde: float
    target_weight: float
    current_weight: float
    target_value: float
    current_value: float
    delta_weight: float


class ActionItemRead(BaseModel):
    ticker: str
    name: str
    action: str              # 'buy' | 'sell'
    shares: int
    current_price: float
    amount_currency: float
    amount_pct: float
    note: str


class RecommendationResponse(BaseModel):
    profile_type: RiskProfileType
    portfolio_id: int
    portfolio_value: float
    sigma_p_max: float
    universe_q33: float
    universe_q67: float
    universe_sigma_max: float
    holdings: list[HoldingTargetRead]
    actions: list[ActionItemRead]
    all_holdings_exceed_admissible: bool = False
    unclassified_value: float = 0.0
    unclassified_tickers: list[str] = []
