from __future__ import annotations

import csv, io, json, os, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Sequence
from zoneinfo import ZoneInfo

from quant_signal_hub.core.contracts import MarketBar
from quant_signal_hub.data.watchlist import AssetCategory, DEFAULT_WATCHLIST, WatchlistAsset

NY_TZ = ZoneInfo("America/New_York")
DEFAULT_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
HttpGetText = Callable[[str, Optional[dict[str, str]]], str]

def default_http_get_text(url: str, headers: dict[str, str] | None = None, timeout: float = 4.0) -> str:
    req = urllib.request.Request(url, headers={**DEFAULT_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")

def parse_yahoo_chart_bars(payload: dict[str, Any], now_ts: int, *, scale: float = 1.0, normalize_yield_idx: bool = False) -> list[MarketBar]:
    """Parse Yahoo v8 chart JSON into strictly closed daily MarketBars."""
    results = (payload.get("chart") or {}).get("result") or []
    if not results:
        return []
    item = results[0]
    reg = ((item.get("meta") or {}).get("currentTradingPeriod") or {}).get("regular") or {}
    reg_s, reg_e = reg.get("start"), reg.get("end")
    q = ((item.get("indicators") or {}).get("quote") or [{}])[0]
    ts_l, o_l, h_l, l_l, c_l = item.get("timestamp") or [], q.get("open") or [], q.get("high") or [], q.get("low") or [], q.get("close") or []
    by_day: dict[str, MarketBar] = {}
    for ts, o, h, l, c, v in zip(ts_l, o_l, h_l, l_l, c_l, q.get("volume") or [0.0] * len(c_l)):
        if ts is None or None in (o, h, l, c):
            continue
        ti = int(ts)
        if ti > now_ts or (reg_s is not None and reg_e is not None and now_ts < int(reg_e) and ti >= int(reg_s)):
            continue
        s = (0.1 if float(c) > 20.0 else 1.0) if normalize_yield_idx else scale
        dt = datetime.fromtimestamp(ti, tz=timezone.utc)
        by_day[dt.strftime("%Y-%m-%d")] = MarketBar(dt.strftime("%Y-%m-%dT%H:%M:%SZ"), round(float(o) * s, 6), round(float(h) * s, 6), round(float(l) * s, 6), round(float(c) * s, 6), float(v or 0.0), True)
    return [by_day[d] for d in sorted(by_day)]

def parse_tencent_us_bars(payload: dict[str, Any], tencent_symbol: str, ny_now: datetime) -> list[MarketBar]:
    """Parse Tencent US daily klines, dropping today's NY bar before 16:05 ET."""
    ny = ny_now.astimezone(NY_TZ) if ny_now.tzinfo else ny_now.replace(tzinfo=NY_TZ)
    ny_today, closed_today = ny.strftime("%Y-%m-%d"), (ny.hour, ny.minute) >= (16, 5)
    sym_data = (payload.get("data") or {}).get(tencent_symbol) or {}
    bars = [MarketBar(f"{str(r[0])[:10]}T21:00:00Z", float(r[1]), float(r[3]), float(r[4]), float(r[2]), float(r[5]), True)
            for r in (sym_data.get("qfqday") or sym_data.get("day") or [])
            if len(r) >= 6 and (str(r[0])[:10] < ny_today or (str(r[0])[:10] == ny_today and closed_today))]
    return sorted(bars, key=lambda b: b.timestamp)

def parse_okx_daily_bars(payload: dict[str, Any], today_utc: str) -> list[MarketBar]:
    """Parse OKX 1Dutc candles, requiring confirm=='1' AND date < today_utc."""
    by_day: dict[str, MarketBar] = {}
    for r in payload.get("data") or []:
        if len(r) >= 9 and str(r[8]) == "1":
            d = datetime.fromtimestamp(int(r[0]) / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
            if d < today_utc:
                by_day[d] = MarketBar(f"{d}T00:00:00Z", float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]), True)
    return [by_day[d] for d in sorted(by_day)]

def parse_okx_funding_rate(payload: dict[str, Any]) -> dict[str, float]:
    """Parse OKX swap funding rate into 8h % and annualized % (rate * 3 * 365 * 100)."""
    rows = payload.get("data") or []
    if not rows or rows[0].get("fundingRate") in (None, ""):
        return {}
    rate = float(rows[0]["fundingRate"])
    return {"funding_rate_8h_pct": round(rate * 100.0, 6), "funding_rate_ann_pct": round(rate * 3.0 * 365.0 * 100.0, 4)}

def parse_cboe_csv_bars(csv_text: str, *, max_date: str | None = None, limit: int = 400) -> list[MarketBar]:
    """Parse official Cboe CDN daily CSV (MM/DD/YYYY,OPEN,HIGH,LOW,CLOSE)."""
    by_day: dict[str, MarketBar] = {}
    for r in csv.reader(io.StringIO(csv_text)):
        if len(r) >= 5 and "/" in r[0] and r[4].strip() not in ("", "."):
            d = datetime.strptime(r[0].strip(), "%m/%d/%Y").strftime("%Y-%m-%d")
            if not (max_date and d > max_date):
                c = float(r[4])
                o, h, l = (float(r[1]) if r[1].strip() else c), (float(r[2]) if r[2].strip() else c), (float(r[3]) if r[3].strip() else c)
                by_day[d] = MarketBar(f"{d}T21:15:00Z", o, h, l, c, 0.0, True)
    bars = [by_day[d] for d in sorted(by_day)]
    return bars[-limit:] if limit > 0 else bars

def parse_treasury_csv_bars(csv_text: str, col_name: str, *, max_date: str | None = None) -> list[MarketBar]:
    """Parse official U.S. Treasury daily par yield curve CSV for col_name (e.g. '10 Yr', '30 Yr')."""
    by_day: dict[str, MarketBar] = {}
    for r in csv.DictReader(io.StringIO(csv_text)):
        raw_d, raw_v = (r.get("Date") or "").strip(), (r.get(col_name) or "").strip()
        if "/" in raw_d and raw_v not in ("", ".", "N/A"):
            d = datetime.strptime(raw_d, "%m/%d/%Y").strftime("%Y-%m-%d")
            if not (max_date and d > max_date):
                v = float(raw_v)
                by_day[d] = MarketBar(f"{d}T21:00:00Z", v, v, v, v, 0.0, True)
    return [by_day[d] for d in sorted(by_day)]

def parse_fred_csv_bars(csv_text: str, *, scale: float = 1.0, max_date: str | None = None) -> list[MarketBar]:
    """Parse FRED DATE,VALUE CSV; skips '.' rows and converts BAMLH0A0HYM2 % (<30) *100 -> bps."""
    by_day: dict[str, MarketBar] = {}
    for r in csv.reader(io.StringIO(csv_text)):
        if len(r) >= 2 and (d := r[0].strip()) and d[0].isdigit() and (raw := r[1].strip()) not in ("", ".") and not (max_date and d > max_date):
            v = float(raw)
            v = round((v * 100.0 if v < 30.0 else v) if scale == 100.0 else v * scale, 6)
            by_day[d] = MarketBar(f"{d}T21:00:00Z", v, v, v, v, 0.0, True)
    return [by_day[d] for d in sorted(by_day)]

def _fetch_asset(asset: WatchlistAsset, now_utc: datetime, get_text: HttpGetText) -> tuple[str, list[MarketBar], dict[str, float], str]:
    now_ts, today_utc, ny_now, last_err = int(now_utc.timestamp()), now_utc.strftime("%Y-%m-%d"), now_utc.astimezone(NY_TZ), ""
    if asset.category == AssetCategory.CRYPTO and asset.okx_inst_id:
        try:
            bars = parse_okx_daily_bars(json.loads(get_text(f"https://www.okx.com/api/v5/market/candles?instId={asset.okx_inst_id}&bar=1Dutc&limit=120", None)), today_utc)
            fund = parse_okx_funding_rate(json.loads(get_text(f"https://www.okx.com/api/v5/public/funding-rate?instId={asset.okx_inst_id}-SWAP", None)))
            return asset.symbol, bars, fund, ""
        except Exception as exc:
            return asset.symbol, [], {}, str(exc)
    attempts: list[Callable[[], list[MarketBar]]] = []
    if asset.cboe_symbol:
        attempts.append(lambda: parse_cboe_csv_bars(get_text(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{asset.cboe_symbol}_History.csv", None), max_date=today_utc))
    if asset.treasury_col:
        yr = now_utc.year
        ust_url = f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yr}/all?type=daily_treasury_yield_curve&field_tdr_date_value={yr}&page&_format=csv"
        attempts.append(lambda: parse_treasury_csv_bars(get_text(ust_url, None), asset.treasury_col, max_date=today_utc))
    if asset.tencent_symbol:
        attempts.append(lambda: parse_tencent_us_bars(json.loads(get_text(f"https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get?param={asset.tencent_symbol},day,,,260,qfq", None)), asset.tencent_symbol, ny_now))
    if asset.yahoo_symbol:
        norm_y, enc_sym = asset.yahoo_symbol in ("^TNX", "^TYX"), urllib.parse.quote(asset.yahoo_symbol)
        for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
            attempts.append(lambda h=host, norm_y=norm_y, enc_sym=enc_sym: parse_yahoo_chart_bars(json.loads(get_text(f"https://{h}/v8/finance/chart/{enc_sym}?range=1y&interval=1d", None)), now_ts, normalize_yield_idx=norm_y))
    if asset.fred_series_id:
        s = 100.0 if asset.fred_series_id == "BAMLH0A0HYM2" else 1.0
        attempts.append(lambda s=s: parse_fred_csv_bars(get_text(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={asset.fred_series_id}", None), scale=s, max_date=today_utc))
    for fn in attempts:
        try:
            if bars := fn():
                return asset.symbol, bars, {}, ""
        except Exception as exc:
            last_err = str(exc)
    return asset.symbol, [], {}, last_err or "no_data"

def sync_market_hub(watchlist: Sequence[WatchlistAsset] = DEFAULT_WATCHLIST, cache_path: Path = Path("data_cache/market_hub_snapshot.json"), *, now: datetime | None = None, http_get_text: HttpGetText | None = None, max_workers: int = 8) -> dict[str, Any]:
    """Concurrently fetch closed market/macro bars + funding and persist atomically to JSON."""
    now_utc = datetime.now(timezone.utc) if now is None else (now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc))
    getter, bars_map, funding_map, errors = http_get_text or default_http_get_text, {}, {}, {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for sym, bars, funding, err in pool.map(lambda a: _fetch_asset(a, now_utc, getter), watchlist):
            bars_map[sym] = bars
            if funding:
                funding_map[sym] = funding
            if err:
                errors[sym] = err
    snap = {"as_of_ts": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), "source_mode": "live", "bars": bars_map, "funding": funding_map, "errors": errors}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_path.with_suffix(cache_path.suffix + ".tmp")
    tmp.write_text(json.dumps({**snap, "bars": {k: [asdict(b) for b in v] for k, v in bars_map.items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, cache_path)
    return snap

def load_market_hub_snapshot(cache_path: Path = Path("data_cache/market_hub_snapshot.json")) -> dict[str, Any]:
    """Load persisted market hub snapshot and reconstruct MarketBar instances."""
    raw = json.loads(cache_path.read_text(encoding="utf-8"))
    raw["bars"] = {sym: [MarketBar(**b) for b in rows] for sym, rows in (raw.get("bars") or {}).items()}
    return raw
