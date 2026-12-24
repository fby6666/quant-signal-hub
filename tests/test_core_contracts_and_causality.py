from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Sequence

from quant_signal_hub import (
    CatalystEvent,
    FeatPlugin,
    FinancialSnapshot,
    MarketBar,
    PlaybookAdvice,
    PlotOverlaySpec,
    SignalCard,
    SignalFamily,
    SignalRegistry,
    SignalState,
)
from quant_signal_hub.testing import (
    assert_ignores_unclosed_bar,
    assert_prefix_invariance,
    assert_respects_published_at,
)


def _sample_closed_bars() -> list[MarketBar]:
    closes = [100.0, 102.0, 101.0, 105.0, 108.0, 104.0]
    return [
        MarketBar(
            timestamp=f"2026-01-0{idx + 1}T21:00:00Z",
            open=c - 1.0,
            high=c + 1.5,
            low=c - 2.0,
            close=c,
            volume=1_000_000.0 + idx * 50_000.0,
            closed=True,
        )
        for idx, c in enumerate(closes)
    ]


def _sample_snapshots() -> list[FinancialSnapshot]:
    return [
        FinancialSnapshot(
            symbol="NVDA",
            fiscal_period="2025Q3",
            published_at="2025-11-20T21:20:00Z",
            revenue=35_000.0,
            gross_profit=26_000.0,
            operating_cash_flow=18_000.0,
            capex=2_000.0,
            total_debt=10_000.0,
            cash_and_equivalents=38_000.0,
            diluted_shares=24_800.0,
        ),
        # Earlier fiscal period amended & published AFTER as_of_ts to test strict published_at gating
        FinancialSnapshot(
            symbol="NVDA",
            fiscal_period="2025Q2_RESTATED",
            published_at="2026-03-01T21:00:00Z",
            revenue=30_000.0,
            gross_profit=21_000.0,
            operating_cash_flow=5_000.0,
            capex=4_000.0,
            total_debt=15_000.0,
            cash_and_equivalents=20_000.0,
            diluted_shares=24_900.0,
        ),
        FinancialSnapshot(
            symbol="NVDA",
            fiscal_period="2025Q4",
            published_at="2026-02-26T21:20:00Z",
            revenue=40_000.0,
            gross_profit=30_000.0,
            operating_cash_flow=22_000.0,
            capex=-3_000.0,
            total_debt=9_000.0,
            cash_and_equivalents=43_000.0,
            diluted_shares=24_700.0,
        ),
    ]


class CausalDummyQuantPlugin(FeatPlugin):
    """Valid causal A-family plugin: expanding mean over closed bars only."""

    feat_id = "dummy_a01_causal_mean"
    name_zh = "因果递增均值测试信号"
    family = SignalFamily.QUANT_MACRO
    knowledge_card_path = "docs/signals/dummy_a01_causal_mean.md"

    def plot_spec(self) -> PlotOverlaySpec:
        return PlotOverlaySpec(pane="main", series_type="line", label="Causal Mean", color="#16A34A", thresholds=(0.0,))

    def evaluate_series(
        self, symbol: str, bars: Sequence[MarketBar], context: dict[str, Any] | None = None
    ) -> list[SignalCard]:
        closed = self.filter_closed_bars(bars)
        cards: list[SignalCard] = []
        running_sum = 0.0
        for idx, bar in enumerate(closed, start=1):
            running_sum += bar.close
            avg = running_sum / idx
            state = SignalState.BULL if bar.close >= avg else SignalState.WARN
            cards.append(
                SignalCard(
                    feat_id=self.feat_id,
                    name_zh=self.name_zh,
                    family=self.family,
                    symbol=symbol,
                    as_of_ts=bar.timestamp,
                    state=state,
                    primary_value=round(avg, 6),
                    metrics={"close": bar.close, "expanding_mean": round(avg, 6), "bar_count": idx},
                    summary_zh=f"收盘价 {bar.close:.2f} vs 因果均值 {avg:.2f}",
                    knowledge_card_path=self.knowledge_card_path,
                    plot_spec=self.plot_spec(),
                )
            )
        return cards


class CausalDummyEarningsPlugin(FeatPlugin):
    """Valid causal B-family plugin: strictly filters by published_at <= as_of_ts."""

    feat_id = "dummy_b01_fcf_margin"
    name_zh = "自由现金流利润率测试信号"
    family = SignalFamily.EARNINGS_FUNDAMENTAL
    knowledge_card_path = "docs/signals/dummy_b01_fcf_margin.md"

    def evaluate_financials(
        self, symbol: str, snapshots: Sequence[FinancialSnapshot], as_of_ts: str, context: dict[str, Any] | None = None
    ) -> SignalCard:
        published = self.filter_published_snapshots(snapshots, as_of_ts)
        if not published:
            return SignalCard(
                feat_id=self.feat_id,
                name_zh=self.name_zh,
                family=self.family,
                symbol=symbol,
                as_of_ts=as_of_ts,
                state=SignalState.INACTIVE,
                primary_value=None,
                metrics={"published_count": 0},
                summary_zh="截至评估时刻尚无已披露财报",
                knowledge_card_path=self.knowledge_card_path,
            )
        latest = published[-1]
        fcf_margin = round(latest.free_cash_flow / latest.revenue, 6)
        state = SignalState.BULL if fcf_margin >= 0.25 else SignalState.NEUTRAL
        return SignalCard(
            feat_id=self.feat_id,
            name_zh=self.name_zh,
            family=self.family,
            symbol=symbol,
            as_of_ts=as_of_ts,
            state=state,
            primary_value=fcf_margin,
            metrics={
                "fiscal_period": latest.fiscal_period,
                "published_at": latest.published_at,
                "fcf": latest.free_cash_flow,
                "net_debt": latest.net_debt,
            },
            summary_zh=f"{latest.fiscal_period} FCF 利润率 {fcf_margin:.2%}",
            knowledge_card_path=self.knowledge_card_path,
        )


class LeakyGlobalMeanPlugin(FeatPlugin):
    """Deliberately leaky plugin: peeks at global mean across all future bars."""

    feat_id = "leaky_global_mean"
    name_zh = "偷看未来全局均值错误信号"
    family = SignalFamily.QUANT_MACRO
    knowledge_card_path = "docs/signals/leaky.md"

    def evaluate_series(
        self, symbol: str, bars: Sequence[MarketBar], context: dict[str, Any] | None = None
    ) -> list[SignalCard]:
        closed = self.filter_closed_bars(bars)
        global_mean = sum(b.close for b in closed) / len(closed)
        return [
            SignalCard(
                feat_id=self.feat_id,
                name_zh=self.name_zh,
                family=self.family,
                symbol=symbol,
                as_of_ts=bar.timestamp,
                state=SignalState.BULL if bar.close >= global_mean else SignalState.DANGER,
                primary_value=round(global_mean, 6),
                metrics={"global_mean": round(global_mean, 6)},
                summary_zh="错误使用了全样本均值",
                knowledge_card_path=self.knowledge_card_path,
            )
            for bar in closed
        ]


class LeakyUnclosedBarPlugin(FeatPlugin):
    """Deliberately leaky plugin: forgets filter_closed_bars and consumes closed=False bars."""

    feat_id = "leaky_unclosed_bar"
    name_zh = "误用未收盘K线错误信号"
    family = SignalFamily.QUANT_MACRO
    knowledge_card_path = "docs/signals/leaky.md"

    def evaluate_series(
        self, symbol: str, bars: Sequence[MarketBar], context: dict[str, Any] | None = None
    ) -> list[SignalCard]:
        return [
            SignalCard(
                feat_id=self.feat_id,
                name_zh=self.name_zh,
                family=self.family,
                symbol=symbol,
                as_of_ts=bar.timestamp,
                state=SignalState.NEUTRAL,
                primary_value=bar.close,
                metrics={"closed": bar.closed},
                summary_zh="未过滤未收盘K线",
                knowledge_card_path=self.knowledge_card_path,
            )
            for bar in bars
        ]


class LeakyFiscalPeriodPlugin(FeatPlugin):
    """Deliberately leaky earnings plugin: sorts by fiscal_period and ignores published_at."""

    feat_id = "leaky_fiscal_period"
    name_zh = "按会计期末提前偷看财报错误信号"
    family = SignalFamily.EARNINGS_FUNDAMENTAL
    knowledge_card_path = "docs/signals/leaky.md"

    def evaluate_financials(
        self, symbol: str, snapshots: Sequence[FinancialSnapshot], as_of_ts: str, context: dict[str, Any] | None = None
    ) -> SignalCard:
        ordered = sorted(snapshots, key=lambda s: s.fiscal_period)
        latest = ordered[-1]
        return SignalCard(
            feat_id=self.feat_id,
            name_zh=self.name_zh,
            family=self.family,
            symbol=symbol,
            as_of_ts=as_of_ts,
            state=SignalState.BULL,
            primary_value=round(latest.free_cash_flow / latest.revenue, 6),
            metrics={"fiscal_period": latest.fiscal_period, "snapshot_count": len(ordered)},
            summary_zh="错误按 fiscal_period 排序未过滤 published_at",
            knowledge_card_path=self.knowledge_card_path,
        )


class CoreContractsAndCausalityTest(unittest.TestCase):
    def test_contract_serialization_and_financial_properties(self) -> None:
        snap_pos_capex = FinancialSnapshot(
            symbol="MSFT",
            fiscal_period="2025Q4",
            published_at="2026-01-29T21:05:00Z",
            revenue=65_000.0,
            gross_profit=45_000.0,
            operating_cash_flow=25_000.0,
            capex=8_000.0,
            total_debt=45_000.0,
            cash_and_equivalents=75_000.0,
            diluted_shares=7_450.0,
        )
        self.assertAlmostEqual(snap_pos_capex.free_cash_flow, 17_000.0)
        self.assertAlmostEqual(snap_pos_capex.net_debt, -30_000.0)

        snap_neg_capex = FinancialSnapshot(
            symbol="T",
            fiscal_period="2025Q4",
            published_at="2026-01-29T12:00:00Z",
            revenue=30_000.0,
            gross_profit=18_000.0,
            operating_cash_flow=10_000.0,
            capex=-4_500.0,
            total_debt=120_000.0,
            cash_and_equivalents=5_000.0,
            diluted_shares=7_200.0,
        )
        self.assertAlmostEqual(snap_neg_capex.free_cash_flow, 5_500.0)
        self.assertAlmostEqual(snap_neg_capex.net_debt, 115_000.0)

        plot = PlotOverlaySpec(
            pane="sub",
            series_type="histogram",
            label="VIX Term Ratio",
            color="#EF4444",
            thresholds=(1.0, 1.15),
            markers=({"time": "2026-01-05", "text": "Invert"},),
        )
        card = SignalCard(
            feat_id="a01_vix_term",
            name_zh="VIX 期限结构",
            family=SignalFamily.QUANT_MACRO,
            symbol="SPY",
            as_of_ts="2026-01-05T21:00:00Z",
            state=SignalState.DANGER,
            primary_value=1.18,
            metrics={"vix": 28.4, "vix3m": 24.1, "inverted": True},
            summary_zh="短端恐慌倒挂，禁止逆势加仓",
            knowledge_card_path="docs/signals/a01_vix_term.md",
            plot_spec=plot,
        )
        event = CatalystEvent(
            event_id="fomc-2026-01",
            title_zh="美联储 FOMC 利率决议",
            category="MACRO",
            scheduled_at="2026-01-28T19:00:00Z",
            impact_level="HIGH",
            affected_symbols=("SPY", "QQQ", "BTC-USDT"),
            notes_zh="关注点阵图与降息预期差",
        )
        advice = PlaybookAdvice(
            symbol="NVDA",
            as_of_ts="2026-01-05T21:00:00Z",
            bull_thesis=("因果均线多头排列",),
            bear_and_catalyst_risks=("未来 3 天内公布 CPI",),
            hard_guardrail_triggered=True,
            guardrail_reason_zh="财报/宏观二元事件窗口禁止重仓追高",
            if_then_scenarios=("若 CPI 低于预期且收盘站稳 EMA20，按 3-4-3 试仓",),
        )

        for payload in (plot.to_dict(), card.to_dict(), event.to_dict(), advice.to_dict()):
            encoded = json.dumps(payload, ensure_ascii=False)
            self.assertEqual(json.loads(encoded), payload)

        card_dict = card.to_dict()
        self.assertEqual(card_dict["family"], "QUANT_MACRO")
        self.assertEqual(card_dict["state"], "DANGER")
        self.assertEqual(card_dict["plot_spec"]["thresholds"], [1.0, 1.15])
        self.assertEqual(event.to_dict()["affected_symbols"], ["SPY", "QQQ", "BTC-USDT"])
        self.assertTrue(advice.to_dict()["hard_guardrail_triggered"])

    def test_registry_enforcement_and_evaluation(self) -> None:
        quant_plugin = CausalDummyQuantPlugin()
        earnings_plugin = CausalDummyEarningsPlugin()

        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            registry = SignalRegistry()

            # Missing knowledge card must be rejected when require_knowledge_card=True
            with self.assertRaises(FileNotFoundError):
                registry.register(quant_plugin, repo_root=root, require_knowledge_card=True)

            # Create knowledge cards and register cleanly
            for plugin in (quant_plugin, earnings_plugin):
                card_file = root / plugin.knowledge_card_path
                card_file.parent.mkdir(parents=True, exist_ok=True)
                card_file.write_text(f"# {plugin.feat_id}\n", encoding="utf-8")
                registry.register(plugin, repo_root=root, require_knowledge_card=True)

            # Duplicate feat_id must be rejected
            with self.assertRaises(ValueError):
                registry.register(quant_plugin, repo_root=root, require_knowledge_card=True)

            self.assertIs(registry.get(quant_plugin.feat_id), quant_plugin)

            # require_knowledge_card=False allows sandbox/test registration without card file
            dev_registry = SignalRegistry()
            dev_registry.register(LeakyGlobalMeanPlugin(), repo_root=root, require_knowledge_card=False)
            self.assertEqual(len(dev_registry.list_specs()), 1)

            specs = registry.list_specs()
            self.assertEqual(len(specs), 2)
            self.assertEqual(json.loads(json.dumps(specs, ensure_ascii=False)), specs)
            self.assertEqual(specs[0]["feat_id"], quant_plugin.feat_id)
            self.assertEqual(specs[1]["family"], "EARNINGS_FUNDAMENTAL")

            cards = registry.evaluate_all(
                "NVDA",
                bars=_sample_closed_bars(),
                snapshots=_sample_snapshots(),
                as_of_ts="2026-01-15T00:00:00Z",
            )
            self.assertEqual(len(cards), 2)
            self.assertEqual(cards[0].feat_id, quant_plugin.feat_id)
            self.assertEqual(cards[1].feat_id, earnings_plugin.feat_id)
            self.assertEqual(cards[1].metrics["fiscal_period"], "2025Q3")

    def test_valid_causal_plugins_pass_all_three_causality_guards(self) -> None:
        bars = _sample_closed_bars()
        unclosed_bar = MarketBar(
            timestamp="2026-01-07T15:30:00Z",
            open=104.0,
            high=150.0,
            low=103.0,
            close=149.0,
            volume=9_000_000.0,
            closed=False,
        )
        quant_plugin = CausalDummyQuantPlugin()
        assert_prefix_invariance(quant_plugin, "NVDA", bars)
        assert_prefix_invariance(quant_plugin, "NVDA", bars, check_indices=[0, 2, 5])
        assert_ignores_unclosed_bar(quant_plugin, "NVDA", bars, unclosed_bar)

        earnings_plugin = CausalDummyEarningsPlugin()
        assert_respects_published_at(
            earnings_plugin,
            "NVDA",
            _sample_snapshots(),
            as_of_ts="2026-01-15T00:00:00Z",
        )
        # Also verify an amended earlier fiscal_period (2025Q2_RESTATED published 2026-03-01) is ignored on 2026-02-27
        assert_respects_published_at(
            earnings_plugin,
            "NVDA",
            _sample_snapshots(),
            as_of_ts="2026-02-27T00:00:00Z",
        )

    def test_leaky_plugins_are_caught_by_causality_guards(self) -> None:
        bars = _sample_closed_bars()
        unclosed_bar = MarketBar(
            timestamp="2026-01-07T15:30:00Z",
            open=104.0,
            high=150.0,
            low=103.0,
            close=149.0,
            volume=9_000_000.0,
            closed=False,
        )

        with self.assertRaises(AssertionError):
            assert_prefix_invariance(LeakyGlobalMeanPlugin(), "NVDA", bars)

        with self.assertRaises(AssertionError):
            assert_ignores_unclosed_bar(LeakyUnclosedBarPlugin(), "NVDA", bars, unclosed_bar)

        with self.assertRaises(AssertionError):
            assert_respects_published_at(
                LeakyFiscalPeriodPlugin(),
                "NVDA",
                _sample_snapshots(),
                as_of_ts="2026-01-15T00:00:00Z",
            )

        with self.assertRaises(AssertionError):
            assert_respects_published_at(
                LeakyFiscalPeriodPlugin(),
                "NVDA",
                _sample_snapshots(),
                as_of_ts="2026-02-27T00:00:00Z",
            )


if __name__ == "__main__":
    unittest.main()
