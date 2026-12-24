# Quant Signal Hub (`quant-signal-hub`)

> **渐进式开源量化信号工具箱 & 多角色事件推演副驾驶**  
> *Headless Quant & Earnings Signal Engine · Progressive Feat-by-Feat Knowledge Base · Event-Driven Multi-Role Copilot*

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](./LICENSE)
[![PR Policy](https://img.shields.io/badge/Governance-1_Issue_%3D_1_PR_%3D_1_Feat-emerald.svg)](./CONTRIBUTING.md)
[![Causality](https://img.shields.io/badge/Zero_Lookahead-Prefix_Tested-orange.svg)](./CONTRIBUTING.md#2-零未来函数与闭合-k-线铁律-zero-lookahead-proof)

---

## 1. 为什么要做这个项目？（解决什么痛点）

绝大多数个人量化/投研项目容易死在两个极端：
1. **一次性黑盒堆砌**：AI 一口气生成十几个指标揉成一个“综合 75 分”再配几万字教材，维护者自己没亲手推过一遍，既不敢信、也坚持读不下去；
2. **让大模型“算命猜涨跌”**：直接把 K 线或财报丢给单个 LLM 喊单，既有数字幻觉，又缺乏对**未来确定性二元事件（FOMC / CPI / 财报日）**的排雷护栏。

**`quant-signal-hub`** 采用 **「重无头内核、轻前端外壳、逐个 Feat 闯关合入」** 的架构哲学：
- **1 Issue = 1 PR = 1 个彻底吃透的原子信号（`Feat`）**：不搞拍脑袋综合总分。每学透并审阅通过一个量价宏观信号或财报提取指标，才通过一个百行级小 PR 将它挂载上墙；
- **量价宏观 + 财报指标提取双族合一**：把「硬财务三表指标 + 财报指引提取」与「K 线/宏观时间序列指标」统一抽象为标准信号灯（`SignalCard`）；
- **算术归 Python，提取与多空辩论归 Agent**：所有指标、分位数、财务比率与仓位止损 **100% 由严格因果 Python 计算**；Agent 仅负责防遗忘知识库问答（RAG）以及结合**未来 7~14 天重磅事件日历**做多空对辩与 `If-Then` 应对剧本。

---

## 2. 五大核心模块架构（5-Module Headless Core）

```mermaid
flowchart TD
    subgraph M1["1. 数据底座 (Data & Catalyst Hub)"]
        D1["行情与宏观流<br/>(美股/Crypto 闭合K线 · VIX · 美债 · HY OAS · 资金费率)"]
        D2["结构化财报流<br/>(三表硬数据 FCF/毛利/负债/股本 + 财报/电话会文本)"]
        D3["未来事件日历<br/>(未来 7~14 天 FOMC / CPI / 非农 / 财报发布日 / 交割日)"]
    end

    subgraph M2["2. 双族信号计算引擎 (Pluggable Signal Engine)"]
        S1["A族 · 量价与宏观信号胶囊<br/>(纯 Python 严格零未来函数计算)"]
        S2["B族 · 财报解读与指标信号胶囊<br/>(Python算硬财务比率 + LLM按Schema提指引)"]
    end

    subgraph M3["3. 信号理解知识库 (Signal Knowledge Base)"]
        K1["已解锁 Feat 原理/公式/失效边界卡"]
        K2["历史正反验真战例库 & 本地扩展知识包"]
    end

    subgraph M4["4. Agent 盘面分析 + 未来大事件推演"]
        A1["多头共振点 vs 空头/事件排雷官对辩<br/>(Bull / Base / Bear 事件影响树 + 历史反例警示)"]
    end

    subgraph M5["5. 操作建议与风控护栏 (Action Playbook)"]
        P1["红线硬拦截 (禁赌财报/财务红灯/逆势补仓)<br/>+ If-Then 触发剧本 & 以损定仓/ATR止损"]
    end

    M1 --> M2
    M2 --> M3
    M2 --> M4
    D3 --> M4
    M3 <-->|"防遗忘问答 / 检索历史反例"| M4
    M4 --> M5
```

> **外壳解耦原则**：以上 5 大模块全部通过类型化 JSON API（及可选 MCP 接口）暴露，前端 Web 实时监控台仅作薄渲染层，在 Agent 时代可随时低成本换肤或重构。

---

## 3. 立仓规矩：Issue & PR 六条铁律（规矩立住不烧心）

完整规范见 [`CONTRIBUTING.md`](./CONTRIBUTING.md)，所有人类维护者与 AI 协作 Agent（主控 `Carbon` / 执行 `Neon` / `Claude` / `Codex`）必须严格遵守：

1. **原子化小步 PR（`1 Issue = 1 PR = 1 Feat`）**：严禁巨型 PR。单个信号 Feat 核心逻辑净增控制在 **~250 行以内**，确保人类维护者 10 分钟内能完整读懂并审阅。
2. **零未来函数单测证明（`Zero-Lookahead Proof`）**：所有时间序列信号必须附带**前缀截断一致性单测**（`compute(bars[:t]) == compute(bars[:T])[t]`）及未收盘 K 线隔离单测。
3. **算术与推理物理隔离（`Software Computes, LLM Extracts/Reasons`）**：任何价格指标、分位数、财务比率、止损仓位严禁由 LLM 心算；财报定性提取必须遵循 `Pydantic/JSON Schema` 并附原文引用片段。
4. **无知识卡不合入（`No Feat Without a Knowledge Card`）**：每个信号 PR 必须同步提交 `docs/signals/<feat_id>.md`（大白话原理、精确公式/字段、历史失效陷阱）。
5. **PR 必填「3 分钟人类审阅导读」**：PR 描述必须提炼该信号直觉、关键代码行指路与失效场景，让 Review 过程本身成为最高效的学习闭环。
6. **开源洁癖与版权边界**：零密钥（`.env`）、零大体积行情缓存入库；第三方个人私享语料统一挂载于本地忽略目录 `local_knowledge/`，绝不污染公开 Git 历史。

---

## 4. 待实现功能路线图（Roadmap · Issue 驱动）

每项功能均通过独立的 **GitHub Issue $\rightarrow$ Feature Branch $\rightarrow$ PR** 推进：

### Phase 0：五模块无头内核骨架与插件契约
- [ ] **Core Contracts & Registry**：定义统一的 `SignalCard`、`FeatPlugin`、`PlotConfig`、`CatalystEvent` 数据契约与插件自动发现机制
- [ ] **CI Gate & Test Harness**：零未来函数前缀测试基类（`PrefixInvarianceTestCase`）与 GitHub Actions 自动门禁

### Phase 1：数据底座与未来事件日历（Data & Catalyst Hub）
- [ ] **Market & Macro Feed**：免 Key / `OpenBB` 兼容的美股核心标的 + 主流 Crypto 闭合 K 线与宏观序列（VIX、美债收益率、HY OAS、资金费率）拉取与本地缓存
- [ ] **Upcoming Catalyst Calendar**：未来 7~14 天宏观重磅日程（FOMC / CPI / 非农）与监控标的财报日倒计时总线
- [ ] **Structured Financials Feed**：上市公司财务三表硬数据（营收、毛利率、FCF、净负债、总股本变化）标准化拉取接口

### Phase 2：A 族 · 量价与宏观信号胶囊（逐个 Feat 学习解锁）
- [ ] **`Feat #A01` 宏观防雷锚**：`VIX / VIX3M` 期限结构倒挂 + 单日 `>3σ` 尾部冲击警报 + 高收益债利差（HY OAS）危机线
- [ ] **`Feat #A02` 大跌日真龙头筛选**：Beta 调整抗跌超额收益 $\alpha_{\text{down}}$ + `<SMA200` / 急跌破位残骸前置剔除
- [ ] **`Feat #A03` 右侧趋势结构与量能确认**：`EMA20 / SMA50 / EMA200` 多周期状态 + 尾盘承接位置（`CLV`）与缩量假突破过滤
- [ ] **`Feat #A04` Crypto 专属拥挤度与微观流**：永续合约年化资金费率拥挤预警 + 主动买盘占比（`TBR`）异常监控

### Phase 3：B 族 · 财报解读与指标提取信号胶囊
- [ ] **`Feat #B01` 财务生存质量与稀释排雷灯**：自由现金流覆盖率（FCF vs CapEx）、净负债压力与股本增发稀释排雷（区分真现金牛与高危融资股）
- [ ] **`Feat #B02` 财报预期差与指引提取器**：硬业绩同比/环比 + LLM 结构化提取管理层 Guidance 上下调、CapEx 口径变化与核心风险点（附原文锚点）

### Phase 4：知识库问答 + 多空对辩与操作建议 Agent
- [ ] **Signal Knowledge Store & RAG**：基于本地 `SQLite FTS5` / 混合检索的信号知识卡与历史正反案例问答引擎（支持挂载本地 `local_knowledge/`）
- [ ] **Event & Scenario Multi-Role Analyst**：借鉴 `TradingAgents` 的「多头共振研究员 vs 空头事件排雷官」对辩推演 + 未来 7 天大事件影响树
- [ ] **Risk-Guarded Action Playbook**：防逆势补仓 / 防赌二元财报硬拦截 + `3-4-3` 以损定仓与 `ATR` 止损 `If-Then` 剧本生成器

### Phase 5：轻量可插拔实时盯盘工作台（Thin Web Shell）
- [ ] **Live Signal & Catalyst Workbench**：基于 `FastAPI` + `TradingView Lightweight Charts` 的清爽三栏工作台（左/中：已解锁信号灯与 K 线叠加 + 顶部事件倒计时；右：知识库问答与多空推演 Copilot）

---

## 5. 站在巨人肩膀上：精选开源参考图谱

我们在架构设计中吸收了社区最优秀的开源金融终端与多智能体项目经验，整理了一份适合平时深入研读的源码导读清单：
👉 **[`docs/AWESOME_OPEN_SOURCE_REFERENCES.md` — 开源量化终端与金融 Agent 精品收藏夹](./docs/AWESOME_OPEN_SOURCE_REFERENCES.md)**

---

## 免责声明 (Disclaimer)

本项目仅用于量化信号方法论学习、财报结构化工程研究与软件架构探索，**不构成任何投资建议，亦不包含任何自动实盘下单逻辑**。市场有风险，交易需独立判断并自负盈亏。
