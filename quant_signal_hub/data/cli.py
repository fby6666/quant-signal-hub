from __future__ import annotations

import argparse, json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from quant_signal_hub.core.contracts import CatalystEvent, MarketBar, parse_iso_ts
from quant_signal_hub.data.catalysts import build_upcoming_catalysts, evaluate_binary_guardrail
from quant_signal_hub.data.feeds import load_market_hub_snapshot, sync_market_hub
from quant_signal_hub.data.watchlist import AssetCategory, DEFAULT_WATCHLIST, WatchlistAsset, load_watchlist

DEMO_AS_OF = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)
DEMO_CLOSES = {"SPY": 598.4, "QQQ": 514.2, "SMH": 268.5, "NVDA": 146.8, "MSFT": 472.1, "AVGO": 224.6, "META": 642.3, "GOOGL": 192.4, "MU": 118.75, "TSLA": 328.9, "BTC-USDT": 104850.0, "ETH-USDT": 3120.5, "SOL-USDT": 182.4, "VIX": 15.8, "VIX3M": 18.25, "US10Y": 4.28, "US30Y": 4.56, "HY_OAS": 318.0}

def build_demo_snapshot(watchlist: Sequence[WatchlistAsset] = DEFAULT_WATCHLIST) -> tuple[dict[str, Any], list[CatalystEvent]]:
    bars = {a.symbol: [MarketBar("2026-06-12T21:00:00Z", c, c, c, c, 1e6, True)] for a in watchlist if (c := DEMO_CLOSES.get(a.symbol)) is not None}
    snap = {"as_of_ts": DEMO_AS_OF.strftime("%Y-%m-%dT%H:%M:%SZ"), "source_mode": "demo", "bars": bars, "funding": {"BTC-USDT": {"funding_rate_8h_pct": 0.0112, "funding_rate_ann_pct": 12.264}}, "errors": {}}
    demo_earn = CatalystEvent("EARN-MU-2026-06-17", "MU 财报发布 (AMC 盘后)", "EARNINGS", "2026-06-17T20:05:00Z", "HIGH", ("MU",), "EPS预期: $1.62")
    return snap, build_upcoming_catalysts(watchlist, DEMO_AS_OF, 14, custom_events_path=None, extra_events=(demo_earn,))

def render_radar_report(snapshot: dict[str, Any], watchlist: Sequence[WatchlistAsset], catalysts: Sequence[CatalystEvent], as_of: datetime) -> str:
    lines = [f"=== Quant Signal Hub | Data & 14D Catalyst Radar [{str(snapshot.get('source_mode', 'unknown')).upper()}] ===",
             f"Snapshot As-Of: {snapshot.get('as_of_ts', 'N/A')} | Watchlist Assets: {len(watchlist)}", "",
             "--- Upcoming 14-Day Catalysts (Watchlist-Filtered) ---"]
    if not catalysts:
        lines.append("  (No upcoming catalysts matching current watchlist in next 14 days)")
    for ev in catalysts:
        hrs, locked = evaluate_binary_guardrail(ev, as_of)
        lines.append(f"  [T-{hrs / 24.0:4.1f}d] [{ev.category:<9}] {ev.title_zh} | 标的:{','.join(ev.affected_symbols)}{' [🔒 禁赌锁激活]' if locked else ''}")
    bars_map, fund_map = snapshot.get("bars") or {}, snapshot.get("funding") or {}
    lines += ["", "--- Latest Closed Market & Macro Readings ---"]
    for cat in (AssetCategory.US_INDEX, AssetCategory.US_EQUITY, AssetCategory.CRYPTO, AssetCategory.MACRO_SERIES):
        items = [f"{a.symbol}={(f'{b[-1].close:.0f}bps' if a.symbol == 'HY_OAS' else f'{b[-1].close:.2f}') if (b := bars_map.get(a.symbol)) else 'N/A'}" for a in watchlist if a.category == cat]
        if cat == AssetCategory.MACRO_SERIES:
            vb, v3b = bars_map.get("VIX") or [], bars_map.get("VIX3M") or []
            if vb and v3b and v3b[-1].close > 0:
                items.append(f"VIX/VIX3M={vb[-1].close / v3b[-1].close:.3f}")
            if "funding_rate_ann_pct" in (bf := fund_map.get("BTC-USDT") or {}):
                items.append(f"BTC_Funding_Ann={bf['funding_rate_ann_pct']:.2f}%")
        lines.append(f"  {cat.value:<12}: " + " | ".join(items))
    return "\n".join(lines)

def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Quant Signal Hub Data & 14-Day Catalyst Radar CLI")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--sync", action="store_true", help="Fetch live closed bars & catalyst calendar")
    g.add_argument("--cache", action="store_true", help="Read cached market_hub_snapshot.json")
    g.add_argument("--demo", action="store_true", help="Render deterministic offline demo fixture")
    p.add_argument("--cache-path", type=Path, default=Path("data_cache/market_hub_snapshot.json"))
    args, wl = p.parse_args(argv), load_watchlist()
    if args.sync:
        snap = sync_market_hub(wl, args.cache_path)
        as_of = parse_iso_ts(snap["as_of_ts"])
        cats = build_upcoming_catalysts(wl, as_of, fetch_live_earnings=True)
        raw_cache = json.loads(args.cache_path.read_text(encoding="utf-8"))
        raw_cache["catalysts"] = [c.to_dict() for c in cats]
        args.cache_path.write_text(json.dumps(raw_cache, ensure_ascii=False, indent=2), encoding="utf-8")
    elif args.cache:
        snap = {**load_market_hub_snapshot(args.cache_path), "source_mode": "cache"}
        as_of = parse_iso_ts(snap["as_of_ts"])
        cached_cats = tuple(CatalystEvent(**{**c, "affected_symbols": tuple(c.get("affected_symbols") or ())}) for c in (snap.get("catalysts") or ()))
        cats = build_upcoming_catalysts(wl, as_of, extra_events=cached_cats)
    else:
        snap, cats, as_of = *build_demo_snapshot(wl), DEMO_AS_OF
    print(render_radar_report(snap, wl, cats, as_of))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
