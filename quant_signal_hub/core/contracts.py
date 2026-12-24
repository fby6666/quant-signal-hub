from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

def parse_iso_ts(ts: str) -> datetime:
    """Parse ISO-8601 string into a UTC-aware datetime for causal ordering."""
    dt = datetime.fromisoformat(f"{ts[:-1]}+00:00" if ts.endswith("Z") else ts)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

def _to_jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _to_jsonable(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    return {k: _to_jsonable(v) for k, v in value.items()} if isinstance(value, dict) else value

class _JsonContract:
    def to_dict(self) -> dict[str, Any]:
        return _to_jsonable(self)

class SignalState(str, Enum):
    BULL = "BULL"
    NEUTRAL = "NEUTRAL"
    WARN = "WARN"
    DANGER = "DANGER"
    INACTIVE = "INACTIVE"

class SignalFamily(str, Enum):
    QUANT_MACRO = "QUANT_MACRO"
    EARNINGS_FUNDAMENTAL = "EARNINGS_FUNDAMENTAL"

@dataclass(frozen=True)
class MarketBar:
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    closed: bool = True

@dataclass(frozen=True)
class FinancialSnapshot:
    symbol: str
    fiscal_period: str
    published_at: str
    revenue: float
    gross_profit: float
    operating_cash_flow: float
    capex: float
    total_debt: float
    cash_and_equivalents: float
    diluted_shares: float

    @property
    def free_cash_flow(self) -> float:
        return self.operating_cash_flow - abs(self.capex)

    @property
    def net_debt(self) -> float:
        return self.total_debt - self.cash_and_equivalents

@dataclass(frozen=True)
class PlotOverlaySpec(_JsonContract):
    pane: Literal["main", "sub"] = "sub"
    series_type: Literal["line", "histogram", "area", "baseline"] = "line"
    label: str = ""
    color: str = "#2962FF"
    thresholds: tuple[float, ...] = ()
    markers: tuple[dict[str, Any], ...] = ()

@dataclass(frozen=True)
class SignalCard(_JsonContract):
    feat_id: str
    name_zh: str
    family: SignalFamily
    symbol: str
    as_of_ts: str
    state: SignalState
    primary_value: float | None
    metrics: dict[str, float | str | bool]
    summary_zh: str
    knowledge_card_path: str
    plot_spec: PlotOverlaySpec | None = None

@dataclass(frozen=True)
class CatalystEvent(_JsonContract):
    event_id: str
    title_zh: str
    category: str
    scheduled_at: str
    impact_level: str
    affected_symbols: tuple[str, ...]
    notes_zh: str = ""

@dataclass(frozen=True)
class PlaybookAdvice(_JsonContract):
    symbol: str
    as_of_ts: str
    bull_thesis: tuple[str, ...] = ()
    bear_and_catalyst_risks: tuple[str, ...] = ()
    hard_guardrail_triggered: bool = False
    guardrail_reason_zh: str = ""
    if_then_scenarios: tuple[str, ...] = ()
