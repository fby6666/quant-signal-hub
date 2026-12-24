from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from quant_signal_hub.core.contracts import FinancialSnapshot, MarketBar, SignalCard, SignalFamily
from quant_signal_hub.signals.base import FeatPlugin

class SignalRegistry:
    """Registry enforcing unique feat_id and mandatory knowledge card provenance."""
    def __init__(self) -> None:
        self._plugins: dict[str, FeatPlugin] = {}

    def register(self, plugin: FeatPlugin, *, repo_root: Path | str | None = None, require_knowledge_card: bool = True) -> None:
        if not plugin.feat_id or plugin.feat_id in self._plugins:
            raise ValueError(f"Invalid or duplicate feat_id: {plugin.feat_id!r}")
        if require_knowledge_card:
            if not plugin.knowledge_card_path or not (Path(repo_root or ".") / plugin.knowledge_card_path).is_file():
                raise FileNotFoundError(f"{plugin.feat_id}: knowledge card not found at {plugin.knowledge_card_path!r}")
        self._plugins[plugin.feat_id] = plugin

    def get(self, feat_id: str) -> FeatPlugin:
        return self._plugins[feat_id]

    def list_specs(self) -> list[dict[str, Any]]:
        return [plugin.spec_dict() for plugin in self._plugins.values()]

    def evaluate_all(self, symbol: str, *, bars: Sequence[MarketBar] | None = None, snapshots: Sequence[FinancialSnapshot] | None = None, as_of_ts: str | None = None, context: dict[str, Any] | None = None) -> list[SignalCard]:
        cards: list[SignalCard] = []
        for plugin in self._plugins.values():
            if plugin.family is SignalFamily.QUANT_MACRO and bars is not None:
                cards.append(plugin.evaluate_latest(symbol, bars, context=context))
            elif plugin.family is SignalFamily.EARNINGS_FUNDAMENTAL and snapshots is not None and as_of_ts:
                cards.append(plugin.evaluate_financials(symbol, snapshots, as_of_ts, context=context))
        return cards
