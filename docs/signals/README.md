# Signal Knowledge Base Index (`docs/signals/`)

> **铁律：无知识卡不合入（No Feat Without a Knowledge Card）**  
> 每新增一个量价宏观信号（A 族 `QUANT_MACRO`）或财报基本面信号（B 族 `EARNINGS_FUNDAMENTAL`），必须在本目录同步创建 `docs/signals/<feat_id>.md`。`SignalRegistry.register(..., require_knowledge_card=True)` 会在注册期强制校验该文件存在。

## 每张信号知识卡必填四要素

每份 `docs/signals/<feat_id>.md` 必须包含以下 4 个固定章节（同时作为本地 RAG 问答与防遗忘复习索引）：

1. **第一性原理（Why it works）**：用大白话讲清该信号背后的市场微观结构、流动性机制或财务基本面逻辑，拒绝玄学黑盒。
2. **精确公式 / 提取口径（Exact Spec）**：给出确定性 Python 计算公式、输入字段（`MarketBar` / `FinancialSnapshot`）、时间对齐规则（闭合 K 线或 `published_at <= as_of_ts`）以及 `BULL / NEUTRAL / WARN / DANGER / INACTIVE` 信号灯阈值定义。
3. **失效边界与常见死法（Failure Modes）**：明确指出在哪些市场环境或财报口径异常下该信号会产生假信号，至少列出 1 个具体反例。
4. **自测思考题（Self-Check Questions）**：提供 1~2 道简短思考题，帮助 Maintainer 在日后复盘或审阅新信号时快速自检。

## 已解锁信号目录（Unlocked Feats）

| `feat_id` | 族别 (`SignalFamily`) | 中文名称 | 知识卡路径 | 状态 |
| --- | --- | --- | --- | --- |
| *(Phase 0 骨架初始化中)* | — | 待 Phase 2 (`A01`~`A04`) 与 Phase 3 (`B01`~`B02`) 逐个 PR 解锁 | — | `BOOTSTRAP` |
