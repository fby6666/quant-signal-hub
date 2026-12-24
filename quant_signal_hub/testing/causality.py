from __future__ import annotations

from typing import Any, Sequence

from quant_signal_hub.core.contracts import FinancialSnapshot, MarketBar, parse_iso_ts
from quant_signal_hub.signals.base import FeatPlugin

def assert_prefix_invariance(plugin: FeatPlugin, symbol: str, bars: Sequence[MarketBar], check_indices: Sequence[int] | None = None, context: dict[str, Any] | None = None) -> None:
    """Prove evaluate_series(bars[:t+1])[-1] == evaluate_series(bars)[t] for every checked t."""
    closed_bars = FeatPlugin.filter_closed_bars(bars)
    if not closed_bars:
        raise AssertionError("assert_prefix_invariance requires at least one closed bar")
    full = plugin.evaluate_series(symbol, closed_bars, context=context)
    if len(full) != len(closed_bars):
        raise AssertionError(f"{plugin.feat_id}: expected {len(closed_bars)} cards, got {len(full)}")
    for t in (range(len(closed_bars)) if check_indices is None else check_indices):
        prefix = plugin.evaluate_series(symbol, closed_bars[: t + 1], context=context)
        if len(prefix) != t + 1 or prefix[-1].to_dict() != full[t].to_dict():
            raise AssertionError(f"{plugin.feat_id} lookahead detected at t={t}")

def assert_ignores_unclosed_bar(plugin: FeatPlugin, symbol: str, closed_bars: Sequence[MarketBar], unclosed_bar: MarketBar, context: dict[str, Any] | None = None) -> None:
    """Prove appending an unclosed bar (closed=False) leaves evaluate_latest identical."""
    if unclosed_bar.closed:
        raise AssertionError("unclosed_bar must have closed=False")
    base = plugin.evaluate_latest(symbol, list(closed_bars), context=context).to_dict()
    with_open = plugin.evaluate_latest(symbol, [*closed_bars, unclosed_bar], context=context).to_dict()
    if with_open != base:
        raise AssertionError(f"{plugin.feat_id} consumed unclosed bar: {base} != {with_open}")

def assert_respects_published_at(plugin: FeatPlugin, symbol: str, snapshots: Sequence[FinancialSnapshot], as_of_ts: str, context: dict[str, Any] | None = None) -> None:
    """Prove snapshots with published_at > as_of_ts are strictly ignored."""
    cutoff = parse_iso_ts(as_of_ts)
    published = [s for s in snapshots if parse_iso_ts(s.published_at) <= cutoff]
    if len(published) == len(snapshots):
        raise AssertionError("assert_respects_published_at requires at least one unpublished snapshot")
    base = plugin.evaluate_financials(symbol, published, as_of_ts, context=context).to_dict()
    with_future = plugin.evaluate_financials(symbol, list(snapshots), as_of_ts, context=context).to_dict()
    if with_future != base:
        raise AssertionError(f"{plugin.feat_id} leaked snapshot after {as_of_ts}: {base} != {with_future}")
