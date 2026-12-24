from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

class AssetCategory(str, Enum):
    US_INDEX = "US_INDEX"
    US_EQUITY = "US_EQUITY"
    CRYPTO = "CRYPTO"
    MACRO_SERIES = "MACRO_SERIES"

@dataclass(frozen=True)
class WatchlistAsset:
    symbol: str
    name_zh: str
    category: AssetCategory
    benchmark: str = ""
    yahoo_symbol: str = ""
    tencent_symbol: str = ""
    okx_inst_id: str = ""
    fred_series_id: str = ""
    cboe_symbol: str = ""
    treasury_col: str = ""

_I, _E, _C, _M = AssetCategory.US_INDEX, AssetCategory.US_EQUITY, AssetCategory.CRYPTO, AssetCategory.MACRO_SERIES
DEFAULT_WATCHLIST: tuple[WatchlistAsset, ...] = (
    WatchlistAsset("SPY", "标普500 ETF", _I, "SPY", "SPY", "usSPY.N"),
    WatchlistAsset("QQQ", "纳指100 ETF", _I, "SPY", "QQQ", "usQQQ.OQ"),
    WatchlistAsset("SMH", "半导体 ETF", _I, "QQQ", "SMH", "usSMH.OQ"),
    WatchlistAsset("NVDA", "英伟达", _E, "SMH", "NVDA", "usNVDA.OQ"),
    WatchlistAsset("MSFT", "微软", _E, "QQQ", "MSFT", "usMSFT.OQ"),
    WatchlistAsset("AVGO", "博通", _E, "SMH", "AVGO", "usAVGO.OQ"),
    WatchlistAsset("META", "Meta", _E, "QQQ", "META", "usMETA.OQ"),
    WatchlistAsset("GOOGL", "谷歌", _E, "QQQ", "GOOGL", "usGOOGL.OQ"),
    WatchlistAsset("MU", "美光科技", _E, "SMH", "MU", "usMU.OQ"),
    WatchlistAsset("TSLA", "特斯拉", _E, "QQQ", "TSLA", "usTSLA.OQ"),
    WatchlistAsset("BTC-USDT", "比特币", _C, "BTC-USDT", okx_inst_id="BTC-USDT"),
    WatchlistAsset("ETH-USDT", "以太坊", _C, "BTC-USDT", okx_inst_id="ETH-USDT"),
    WatchlistAsset("SOL-USDT", "Solana", _C, "BTC-USDT", okx_inst_id="SOL-USDT"),
    WatchlistAsset("VIX", "恐慌指数 VIX", _M, yahoo_symbol="^VIX", cboe_symbol="VIX"),
    WatchlistAsset("VIX3M", "3M 波动率", _M, yahoo_symbol="^VIX3M", cboe_symbol="VIX3M"),
    WatchlistAsset("US10Y", "美债10Y%", _M, yahoo_symbol="^TNX", fred_series_id="DGS10", treasury_col="10 Yr"),
    WatchlistAsset("US30Y", "美债30Y%", _M, yahoo_symbol="^TYX", fred_series_id="DGS30", treasury_col="30 Yr"),
    # FRED BAMLH0A0HYM2 reports % pts (e.g. 3.12 -> 312 bps); feeds.py scales <30 * 100 -> bps.
    WatchlistAsset("HY_OAS", "高收益信用利差bps", _M, fred_series_id="BAMLH0A0HYM2"),
)

def load_watchlist(custom_path: Path | None = None) -> tuple[WatchlistAsset, ...]:
    """Load watchlist from custom JSON if provided and present, else DEFAULT_WATCHLIST."""
    if custom_path is None or not custom_path.exists():
        return DEFAULT_WATCHLIST
    raw = json.loads(custom_path.read_text(encoding="utf-8"))
    rows = raw["assets"] if isinstance(raw, dict) else raw
    return tuple(WatchlistAsset(**{**row, "category": AssetCategory(row["category"])}) for row in rows)
