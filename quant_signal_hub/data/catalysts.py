from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence
from zoneinfo import ZoneInfo

from quant_signal_hub.core.contracts import CatalystEvent, parse_iso_ts
from quant_signal_hub.data.feeds import HttpGetText, default_http_get_text
from quant_signal_hub.data.watchlist import AssetCategory, WatchlistAsset

NY_TZ = ZoneInfo("America/New_York")
FOMC_DATES = (
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-16",
    "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-10-27", "2027-12-08",
)
NASDAQ_HEADERS = {"Accept": "application/json, text/plain, */*", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}

def _et_utc(d: date, h: int, m: int) -> str:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=NY_TZ).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _nth_wd(year: int, month: int, wd: int, nth: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(wd - first.weekday()) % 7 + 7 * (nth - 1))

def evaluate_binary_guardrail(event: CatalystEvent, as_of: datetime) -> tuple[float, bool]:
    """Return (hours_until, lock_triggered): EARNINGS <=72h (T<=3d), HIGH MACRO <=24h."""
    as_of_utc = as_of.replace(tzinfo=timezone.utc) if as_of.tzinfo is None else as_of.astimezone(timezone.utc)
    hrs = round((parse_iso_ts(event.scheduled_at) - as_of_utc).total_seconds() / 3600.0, 2)
    cat, imp = event.category.upper(), event.impact_level.upper()
    return hrs, (0.0 <= hrs <= 72.0 and cat == "EARNINGS") or (0.0 <= hrs <= 24.0 and cat == "MACRO" and imp == "HIGH")

def _generate_macro_calendar(us_syms: tuple[str, ...], crypto_syms: tuple[str, ...]) -> list[CatalystEvent]:
    both = us_syms + crypto_syms
    if not both:
        return []
    out = [CatalystEvent(f"FOMC-{ds}", "美联储 FOMC 利率决议", "MACRO", _et_utc(date.fromisoformat(ds), 14, 0), "HIGH", both, "14:00 ET 公布") for ds in FOMC_DATES]
    for y in (2026, 2027):
        for m in range(1, 13):
            nfp, cpi = _nth_wd(y, m, 4, 1), _nth_wd(y, m, 2, 2)
            if nfp.month == 1 and nfp.day == 1:
                nfp += timedelta(days=7)
            out += [CatalystEvent(f"NFP-{nfp}", "美国非农就业报告 (NFP)", "MACRO", _et_utc(nfp, 8, 30), "HIGH", both, "非农公布日 08:30 ET"),
                    CatalystEvent(f"CPI-{cpi}", "美国 CPI 通胀窗口", "MACRO", _et_utc(cpi, 8, 30), "HIGH", both, "月中 CPI 常规窗口")]
            if us_syms and m in (3, 6, 9, 12):
                qw = _nth_wd(y, m, 4, 3)
                out.append(CatalystEvent(f"QUADWITCH-{qw}", "美股季度四巫日", "LIQUIDITY", _et_utc(qw, 16, 0), "MEDIUM", us_syms, "期权/期货集中到期"))
        out.append(CatalystEvent(f"YEAREND-{y}-12-24", "欧美年末低流动性窗口", "LIQUIDITY", _et_utc(date(y, 12, 24), 13, 0), "MEDIUM", both, "圣诞-元旦薄流动性"))
    return out

def parse_nasdaq_earnings_rows(payload: dict[str, Any], event_date: str, watched_equities: set[str]) -> list[CatalystEvent]:
    """Parse Nasdaq earnings calendar payload, keeping ONLY watched US_EQUITY symbols."""
    d, events = date.fromisoformat(event_date), []
    for row in (payload.get("data") or {}).get("rows") or []:
        if not (sym := str(row.get("symbol") or "").strip().upper()) or sym not in watched_equities:
            continue
        rt = str(row.get("time") or "").lower()
        tag, h, m = ("BMO 盘前", 8, 0) if ("pre" in rt or rt == "bmo") else (("AMC 盘后", 16, 5) if ("after" in rt or rt == "amc") else ("TBD 待定", 16, 0))
        events.append(CatalystEvent(f"EARN-{sym}-{event_date}", f"{sym} 财报发布 ({tag})", "EARNINGS", _et_utc(d, h, m), "HIGH", (sym,), f"EPS预期: {str(row.get('epsForecast') or 'N/A').strip()}"))
    return events

def load_custom_catalysts(custom_events_path: Path | None) -> list[CatalystEvent]:
    if custom_events_path is None or not custom_events_path.exists():
        return []
    try:
        return [CatalystEvent(**{**r, "affected_symbols": tuple(r.get("affected_symbols") or ())}) for r in json.loads(custom_events_path.read_text(encoding="utf-8"))]
    except Exception:
        return []

def build_upcoming_catalysts(watchlist: Sequence[WatchlistAsset], as_of: datetime, horizon_days: int = 14, *, custom_events_path: Path | None = Path("data_cache/custom_catalysts.json"), extra_events: Sequence[CatalystEvent] = (), fetch_live_earnings: bool = False, http_get_text: HttpGetText | None = None) -> list[CatalystEvent]:
    """Build watchlist-filtered catalysts within [as_of, as_of + horizon_days], sorted chronologically."""
    as_of_utc = as_of.replace(tzinfo=timezone.utc) if as_of.tzinfo is None else as_of.astimezone(timezone.utc)
    end_utc, watched = as_of_utc + timedelta(days=horizon_days), {a.symbol for a in watchlist}
    us_all = [a.symbol for a in watchlist if a.category in (AssetCategory.US_INDEX, AssetCategory.US_EQUITY)]
    us_syms = tuple([s for s in ("SPY", "QQQ") if s in watched] or us_all[:2])
    crypto_all = [a.symbol for a in watchlist if a.category == AssetCategory.CRYPTO]
    crypto_syms = ("BTC-USDT",) if "BTC-USDT" in watched else tuple(crypto_all[:1])
    watched_eq = {a.symbol.upper() for a in watchlist if a.category == AssetCategory.US_EQUITY}
    candidates = _generate_macro_calendar(us_syms, crypto_syms) + load_custom_catalysts(custom_events_path) + list(extra_events)
    if fetch_live_earnings and watched_eq:
        getter = http_get_text or default_http_get_text
        weekdays = [d.isoformat() for off in range(horizon_days + 1) if (d := (as_of_utc + timedelta(days=off)).date()).weekday() < 5]
        def _safe_day(ds: str) -> list[CatalystEvent]:
            try:
                return parse_nasdaq_earnings_rows(json.loads(getter(f"https://api.nasdaq.com/api/calendar/earnings?date={ds}", NASDAQ_HEADERS)), ds, watched_eq)
            except Exception:
                return []
        with ThreadPoolExecutor(max_workers=10) as pool:
            for rows in pool.map(_safe_day, weekdays):
                candidates.extend(rows)
    dedup: dict[str, CatalystEvent] = {}
    for ev in candidates:
        if as_of_utc <= parse_iso_ts(ev.scheduled_at) <= end_utc and (matched := tuple(s for s in ev.affected_symbols if s in watched)):
            dedup[ev.event_id] = CatalystEvent(ev.event_id, ev.title_zh, ev.category, ev.scheduled_at, ev.impact_level, matched, ev.notes_zh)
    return sorted(dedup.values(), key=lambda e: (parse_iso_ts(e.scheduled_at), e.event_id))
