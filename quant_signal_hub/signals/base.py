from __future__ import annotations

from abc import ABC
from typing import Any, Sequence

from quant_signal_hub.core.contracts import FinancialSnapshot, MarketBar, PlotOverlaySpec, SignalCard, SignalFamily, parse_iso_ts

class FeatPlugin(ABC):
    """Base contract for atomic A-family (quant/macro) and B-family (earnings) plugins."""
    feat_id: str
    name_zh: str
    family: SignalFamily
    knowledge_card_path: str

    def plot_spec(self) -> PlotOverlaySpec | None:
        return None

    @staticmethod
    def filter_closed_bars(bars: Sequence[MarketBar]) -> list[MarketBar]:
        return [bar for bar in bars if bar.closed]

    @staticmethod
    def filter_published_snapshots(snapshots: Sequence[FinancialSnapshot], as_of_ts: str) -> list[FinancialSnapshot]:
        cutoff = parse_iso_ts(as_of_ts)
        published = [s for s in snapshots if parse_iso_ts(s.published_at) <= cutoff]
        return sorted(published, key=lambda s: (parse_iso_ts(s.published_at), s.fiscal_period))

    def evaluate_series(self, symbol: str, bars: Sequence[MarketBar], context: dict[str, Any] | None = None) -> list[SignalCard]:
        raise NotImplementedError(f"{self.feat_id} does not implement evaluate_series")

    def evaluate_latest(self, symbol: str, bars: Sequence[MarketBar], context: dict[str, Any] | None = None) -> SignalCard:
        series = self.evaluate_series(symbol, bars, context=context)
        if not series:
            raise ValueError(f"{self.feat_id}: no closed bars available for {symbol}")
        return series[-1]

    def evaluate_financials(self, symbol: str, snapshots: Sequence[FinancialSnapshot], as_of_ts: str, context: dict[str, Any] | None = None) -> SignalCard:
        raise NotImplementedError(f"{self.feat_id} does not implement evaluate_financials")

    def spec_dict(self) -> dict[str, Any]:
        spec = self.plot_spec()
        return {"feat_id": self.feat_id, "name_zh": self.name_zh, "family": self.family.value, "knowledge_card_path": self.knowledge_card_path, "plot_spec": spec.to_dict() if spec else None}
