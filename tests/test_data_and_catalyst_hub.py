from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from quant_signal_hub.core import CatalystEvent, MarketBar
from quant_signal_hub.data import (
    AssetCategory,
    DEFAULT_WATCHLIST,
    WatchlistAsset,
    build_upcoming_catalysts,
    evaluate_binary_guardrail,
    load_market_hub_snapshot,
    load_watchlist,
    parse_cboe_csv_bars,
    parse_fred_csv_bars,
    parse_nasdaq_earnings_rows,
    parse_okx_daily_bars,
    parse_okx_funding_rate,
    parse_tencent_us_bars,
    parse_treasury_csv_bars,
    parse_yahoo_chart_bars,
    sync_market_hub,
)
from quant_signal_hub.data import cli as data_cli

NY_TZ = ZoneInfo("America/New_York")


class TestWatchlist(unittest.TestCase):
    def test_default_watchlist_coverage(self) -> None:
        by_sym = {a.symbol: a for a in DEFAULT_WATCHLIST}
        self.assertEqual(len(DEFAULT_WATCHLIST), 18)
        self.assertEqual(by_sym["SPY"].tencent_symbol, "usSPY.N")
        self.assertEqual(by_sym["NVDA"].tencent_symbol, "usNVDA.OQ")
        self.assertEqual(by_sym["BTC-USDT"].okx_inst_id, "BTC-USDT")
        self.assertEqual(by_sym["HY_OAS"].fred_series_id, "BAMLH0A0HYM2")
        self.assertEqual(by_sym["US10Y"].yahoo_symbol, "^TNX")

    def test_load_watchlist_default_and_custom(self) -> None:
        self.assertEqual(load_watchlist(None), DEFAULT_WATCHLIST)
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.json"
            self.assertEqual(load_watchlist(missing), DEFAULT_WATCHLIST)
            custom = Path(tmp) / "custom.json"
            custom.write_text(json.dumps([
                {"symbol": "NVDA", "name_zh": "英伟达", "category": "US_EQUITY", "benchmark": "SMH", "yahoo_symbol": "NVDA"},
            ]), encoding="utf-8")
            loaded = load_watchlist(custom)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].category, AssetCategory.US_EQUITY)


class TestZeroLookaheadFeeds(unittest.TestCase):
    def test_yahoo_drops_intraday_unclosed_session_bar(self) -> None:
        # Regular session: 2026-06-15 09:30 ET (13:30 UTC) -> 16:00 ET (20:00 UTC)
        reg_start = int(datetime(2026, 6, 15, 13, 30, tzinfo=timezone.utc).timestamp())
        reg_end = int(datetime(2026, 6, 15, 20, 0, tzinfo=timezone.utc).timestamp())
        prev_day = int(datetime(2026, 6, 12, 13, 30, tzinfo=timezone.utc).timestamp())
        payload = {
            "chart": {
                "result": [{
                    "meta": {"currentTradingPeriod": {"regular": {"start": reg_start, "end": reg_end}}},
                    "timestamp": [prev_day, reg_start],
                    "indicators": {"quote": [{
                        "open": [100.0, 102.0], "high": [105.0, 106.0],
                        "low": [99.0, 101.0], "close": [103.0, 104.5], "volume": [1_000, 500],
                    }]},
                }]
            }
        }
        # Mid-session (15:00 UTC < 20:00 UTC): strictly drops active bar
        mid_session = int(datetime(2026, 6, 15, 15, 0, tzinfo=timezone.utc).timestamp())
        bars_mid = parse_yahoo_chart_bars(payload, now_ts=mid_session)
        self.assertEqual(len(bars_mid), 1)
        self.assertTrue(bars_mid[0].timestamp.startswith("2026-06-12"))
        self.assertTrue(bars_mid[0].closed)

        # Post-close (20:10 UTC >= 20:00 UTC): keeps closed session bar
        after_close = int(datetime(2026, 6, 15, 20, 10, tzinfo=timezone.utc).timestamp())
        bars_after = parse_yahoo_chart_bars(payload, now_ts=after_close, scale=0.1)
        self.assertEqual(len(bars_after), 2)
        self.assertAlmostEqual(bars_after[-1].close, 10.45, places=6)

    def test_tencent_us_excludes_today_before_1605_et(self) -> None:
        payload = {"data": {"usSPY.N": {"qfqday": [
            ["2026-06-12", "595.0", "598.4", "599.0", "594.0", "50000"],
            ["2026-06-15", "599.0", "601.2", "602.0", "598.5", "30000"],
        ]}}}
        before = datetime(2026, 6, 15, 16, 4, tzinfo=NY_TZ)
        after = datetime(2026, 6, 15, 16, 5, tzinfo=NY_TZ)
        self.assertEqual(len(parse_tencent_us_bars(payload, "usSPY.N", before)), 1)
        bars_after = parse_tencent_us_bars(payload, "usSPY.N", after)
        self.assertEqual(len(bars_after), 2)
        self.assertEqual(bars_after[-1].close, 601.2)
        self.assertTrue(all(b.closed for b in bars_after))

    def test_okx_requires_confirm_1_and_prior_utc_day(self) -> None:
        d_prev_ms = str(int(datetime(2026, 6, 14, 0, 0, tzinfo=timezone.utc).timestamp() * 1000))
        d_prev2_ms = str(int(datetime(2026, 6, 13, 0, 0, tzinfo=timezone.utc).timestamp() * 1000))
        d_today_ms = str(int(datetime(2026, 6, 15, 0, 0, tzinfo=timezone.utc).timestamp() * 1000))
        payload = {"code": "0", "data": [
            [d_today_ms, "105000", "106000", "104000", "105500", "100", "0", "0", "1"],  # today -> drop
            [d_prev_ms, "104000", "105000", "103000", "104800", "200", "0", "0", "0"],   # confirm=0 -> drop
            [d_prev2_ms, "102000", "104200", "101500", "104000", "300", "0", "0", "1"],  # valid closed bar
        ]}
        bars = parse_okx_daily_bars(payload, today_utc="2026-06-15")
        self.assertEqual(len(bars), 1)
        self.assertEqual(bars[0].timestamp, "2026-06-13T00:00:00Z")
        self.assertEqual(bars[0].close, 104000.0)
        self.assertTrue(bars[0].closed)

    def test_okx_funding_rate_annualization(self) -> None:
        res = parse_okx_funding_rate({"code": "0", "data": [{"fundingRate": "0.0001"}]})
        self.assertAlmostEqual(res["funding_rate_8h_pct"], 0.01, places=6)
        self.assertAlmostEqual(res["funding_rate_ann_pct"], 10.95, places=4)

    def test_fred_csv_skips_missing_and_converts_hy_oas_pct_to_bps(self) -> None:
        csv_text = "\n".join([
            "DATE,BAMLH0A0HYM2",
            "2026-06-11,3.41",
            "2026-06-12,.",
            "2026-06-13,3.52",
            "2026-06-14,352.0",
            "2026-06-16,3.99",  # > max_date -> excluded
        ])
        bars = parse_fred_csv_bars(csv_text, scale=100.0, max_date="2026-06-15")
        self.assertEqual(len(bars), 3)
        self.assertAlmostEqual(bars[0].close, 341.0, places=4)
        self.assertAlmostEqual(bars[1].close, 352.0, places=4)
        self.assertAlmostEqual(bars[2].close, 352.0, places=4)  # already bps -> no double scaling
        self.assertTrue(all(b.closed for b in bars))

    def test_cboe_and_treasury_official_csv_parsers(self) -> None:
        cboe_csv = "DATE,OPEN,HIGH,LOW,CLOSE\n12/22/2026,18.10,18.50,17.20,17.30\n12/23/2026,17.26,17.50,15.68,15.68\n12/25/2026,16.0,16.0,16.0,16.0\n"
        vix_bars = parse_cboe_csv_bars(cboe_csv, max_date="2026-12-24")
        self.assertEqual(len(vix_bars), 2)
        self.assertAlmostEqual(vix_bars[-1].close, 15.68)
        self.assertTrue(all(b.closed for b in vix_bars))

        ust_csv = 'Date,"2 Yr","10 Yr","30 Yr"\n12/23/2026,4.31,4.59,4.78\n12/22/2026,4.29,4.55,4.74\n'
        ust10 = parse_treasury_csv_bars(ust_csv, "10 Yr", max_date="2026-12-24")
        self.assertEqual([b.close for b in ust10], [4.55, 4.59])

    def test_sync_market_hub_atomic_persist_and_fallbacks(self) -> None:
        mini_wl = (
            WatchlistAsset("NVDA", "英伟达", AssetCategory.US_EQUITY, "SMH", "NVDA", "usNVDA.OQ"),
            WatchlistAsset("BTC-USDT", "比特币", AssetCategory.CRYPTO, "BTC-USDT", okx_inst_id="BTC-USDT"),
            WatchlistAsset("US10Y", "美债10Y%", AssetCategory.MACRO_SERIES, yahoo_symbol="^TNX", fred_series_id="DGS10"),
            WatchlistAsset("HY_OAS", "高收益利差bps", AssetCategory.MACRO_SERIES, fred_series_id="BAMLH0A0HYM2"),
        )
        prev_ts = int(datetime(2026, 6, 12, 13, 30, tzinfo=timezone.utc).timestamp())

        def fake_http(url: str, headers: dict[str, str] | None = None) -> str:
            if "yahoo.com" in url and "NVDA" in url:
                raise RuntimeError("yahoo_timeout")
            if "gtimg.cn" in url:
                return json.dumps({"data": {"usNVDA.OQ": {"qfqday": [["2026-06-12", "145", "146.8", "147", "144", "999"]]}}})
            if "okx.com/api/v5/market/candles" in url:
                ms = str(int(datetime(2026, 6, 14, 0, 0, tzinfo=timezone.utc).timestamp() * 1000))
                return json.dumps({"code": "0", "data": [[ms, "104000", "105000", "103500", "104850", "500", "0", "0", "1"]]})
            if "funding-rate" in url:
                return json.dumps({"code": "0", "data": [{"fundingRate": "0.0001"}]})
            if "id=DGS10" in url:
                raise RuntimeError("fred_down")
            if "yahoo.com" in url and ("%5ETNX" in url or "^TNX" in url):
                return json.dumps({"chart": {"result": [{"meta": {}, "timestamp": [prev_ts], "indicators": {"quote": [{"open": [42.5], "high": [43.0], "low": [42.4], "close": [42.8], "volume": [0]}]}}]}})
            if "id=BAMLH0A0HYM2" in url:
                return "DATE,BAMLH0A0HYM2\n2026-06-12,3.18\n"
            raise AssertionError(f"Unexpected URL: {url}")

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "market_hub_snapshot.json"
            now = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)
            snap = sync_market_hub(mini_wl, cache, now=now, http_get_text=fake_http, max_workers=4)
            self.assertEqual(snap["errors"], {})
            self.assertAlmostEqual(snap["bars"]["NVDA"][-1].close, 146.8)
            self.assertAlmostEqual(snap["bars"]["US10Y"][-1].close, 4.28)
            self.assertAlmostEqual(snap["bars"]["HY_OAS"][-1].close, 318.0)
            self.assertAlmostEqual(snap["funding"]["BTC-USDT"]["funding_rate_ann_pct"], 10.95)

            reloaded = load_market_hub_snapshot(cache)
            self.assertIsInstance(reloaded["bars"]["NVDA"][0], MarketBar)
            self.assertEqual(reloaded["bars"]["HY_OAS"][-1].close, 318.0)


class TestCatalystHubAndGuardrail(unittest.TestCase):
    def test_nasdaq_earnings_filters_unwatched_tickers(self) -> None:
        payload = {"data": {"rows": [
            {"symbol": "XYZ", "time": "time-after-hours", "epsForecast": "$0.50"},
            {"symbol": "MU", "time": "time-after-hours", "epsForecast": "$1.62"},
            {"symbol": "NVDA", "time": "time-pre-market", "epsForecast": "$0.95"},
        ]}}
        events = parse_nasdaq_earnings_rows(payload, "2026-06-17", watched_equities={"MU", "NVDA"})
        self.assertEqual([e.affected_symbols for e in events], [("MU",), ("NVDA",)])
        self.assertIn("AMC 盘后", events[0].title_zh)
        self.assertIn("BMO 盘前", events[1].title_zh)
        self.assertIn("$1.62", events[0].notes_zh)

    def test_watchlist_driven_horizon_and_category_filtering(self) -> None:
        as_of = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)
        extras = (
            CatalystEvent("PAST-1", "过期事件", "EARNINGS", "2026-06-14T20:00:00Z", "HIGH", ("MU",)),
            CatalystEvent("FAR-1", "超过14天事件", "EARNINGS", "2026-07-05T20:00:00Z", "HIGH", ("MU",)),
            CatalystEvent("UNWATCHED-1", "未关注标的", "EARNINGS", "2026-06-18T20:00:00Z", "HIGH", ("XYZ",)),
            CatalystEvent("EARN-MU-2026-06-17", "MU 财报", "EARNINGS", "2026-06-17T20:05:00Z", "HIGH", ("MU",)),
        )
        full = build_upcoming_catalysts(DEFAULT_WATCHLIST, as_of, 14, custom_events_path=None, extra_events=extras)
        ids = [e.event_id for e in full]
        self.assertNotIn("PAST-1", ids)
        self.assertNotIn("FAR-1", ids)
        self.assertNotIn("UNWATCHED-1", ids)
        self.assertIn("FOMC-2026-06-17", ids)
        self.assertIn("EARN-MU-2026-06-17", ids)
        self.assertIn("QUADWITCH-2026-06-19", ids)
        # Chronological sorting verified
        self.assertEqual(ids, [e.event_id for e in sorted(full, key=lambda x: x.scheduled_at)])

        # Removing CRYPTO removes BTC-USDT from macro affected_symbols
        no_crypto_wl = tuple(a for a in DEFAULT_WATCHLIST if a.category != AssetCategory.CRYPTO)
        no_crypto = build_upcoming_catalysts(no_crypto_wl, as_of, 14, custom_events_path=None, extra_events=extras)
        fomc_nc = next(e for e in no_crypto if e.event_id == "FOMC-2026-06-17")
        self.assertNotIn("BTC-USDT", fomc_nc.affected_symbols)

        # Removing US_EQUITY drops MU earnings; crypto-only drops Quadruple Witching too
        crypto_only = tuple(a for a in DEFAULT_WATCHLIST if a.category == AssetCategory.CRYPTO)
        c_events = build_upcoming_catalysts(crypto_only, as_of, 14, custom_events_path=None, extra_events=extras)
        c_ids = [e.event_id for e in c_events]
        self.assertNotIn("EARN-MU-2026-06-17", c_ids)
        self.assertNotIn("QUADWITCH-2026-06-19", c_ids)
        self.assertEqual(next(e for e in c_events if e.event_id == "FOMC-2026-06-17").affected_symbols, ("BTC-USDT",))

    def test_live_earnings_graceful_fallback_and_custom_json(self) -> None:
        as_of = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)

        def flaky_nasdaq(url: str, headers: dict[str, str] | None = None) -> str:
            if "2026-06-17" in url:
                return json.dumps({"data": {"rows": [
                    {"symbol": "NVDA", "time": "time-after-hours", "epsForecast": "$1.10"},
                    {"symbol": "XYZ", "time": "time-after-hours", "epsForecast": "$0.20"},
                ]}})
            raise RuntimeError("rate_limited")

        with tempfile.TemporaryDirectory() as tmp:
            custom_file = Path(tmp) / "custom_catalysts.json"
            custom_file.write_text(json.dumps([{
                "event_id": "CUSTOM-NVDA-KEYNOTE",
                "title_zh": "NVDA 开发者大会主题演讲",
                "category": "COMPANY",
                "scheduled_at": "2026-06-20T16:00:00Z",
                "impact_level": "MEDIUM",
                "affected_symbols": ["NVDA", "XYZ"],
                "notes_zh": "观察 Blackwell 产能指引",
            }]), encoding="utf-8")
            evs = build_upcoming_catalysts(
                DEFAULT_WATCHLIST, as_of, 14, custom_events_path=custom_file,
                fetch_live_earnings=True, http_get_text=flaky_nasdaq,
            )
            by_id = {e.event_id: e for e in evs}
            self.assertIn("EARN-NVDA-2026-06-17", by_id)
            self.assertNotIn("EARN-XYZ-2026-06-17", by_id)
            self.assertEqual(by_id["CUSTOM-NVDA-KEYNOTE"].affected_symbols, ("NVDA",))

    def test_binary_guardrail_thresholds(self) -> None:
        as_of = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)
        earn_72h = CatalystEvent("E1", "MU 财报", "EARNINGS", "2026-06-18T12:00:00Z", "HIGH", ("MU",))
        earn_73h = CatalystEvent("E2", "MU 财报", "EARNINGS", "2026-06-18T13:00:00Z", "HIGH", ("MU",))
        macro_24h = CatalystEvent("M1", "FOMC", "MACRO", "2026-06-16T12:00:00Z", "HIGH", ("SPY",))
        macro_25h = CatalystEvent("M2", "FOMC", "MACRO", "2026-06-16T13:00:00Z", "HIGH", ("SPY",))
        liq_6h = CatalystEvent("L1", "四巫日", "LIQUIDITY", "2026-06-15T18:00:00Z", "MEDIUM", ("SPY",))

        self.assertEqual(evaluate_binary_guardrail(earn_72h, as_of), (72.0, True))
        self.assertEqual(evaluate_binary_guardrail(earn_73h, as_of), (73.0, False))
        self.assertEqual(evaluate_binary_guardrail(macro_24h, as_of), (24.0, True))
        self.assertEqual(evaluate_binary_guardrail(macro_25h, as_of), (25.0, False))
        self.assertEqual(evaluate_binary_guardrail(liq_6h, as_of), (6.0, False))


class TestRadarCLI(unittest.TestCase):
    def test_cli_demo_renders_cleanly_offline(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = data_cli.main(["--demo"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("[DEMO]", out)
        self.assertIn("FOMC", out)
        self.assertIn("MU 财报发布", out)
        self.assertIn("[🔒 禁赌锁激活]", out)
        self.assertIn("VIX/VIX3M=", out)
        self.assertIn("HY_OAS=318bps", out)
        self.assertIn("BTC_Funding_Ann=", out)

    def test_cli_cache_renders_from_saved_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "market_hub_snapshot.json"
            cache.write_text(json.dumps({
                "as_of_ts": "2026-06-15T12:00:00Z",
                "source_mode": "live",
                "bars": {"SPY": [{"timestamp": "2026-06-12T21:00:00Z", "open": 598.0, "high": 599.0, "low": 597.0, "close": 598.4, "volume": 1000.0, "closed": True}]},
                "funding": {},
                "errors": {},
            }), encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = data_cli.main(["--cache", "--cache-path", str(cache)])
            out = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("[CACHE]", out)
            self.assertIn("SPY=598.40", out)


if __name__ == "__main__":
    unittest.main()
