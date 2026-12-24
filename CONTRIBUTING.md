# Contributing & Issue / PR Constitution（立仓规矩）

> **核心信条：规矩立住不烧心。**  
> 本项目既是开源量化信号与财报分析工具箱，也是维护者逐个吃透量化特征（`Feat`）的实战研习工程。无论代码由人类编写还是由 AI Agent（如主控 `Carbon` 调度的 `Neon`、`Claude`、`Codex`）提交，**违反以下任何一条红线的 PR 一律退回重做，绝不合入 `main`**。

---

## 1. 原子化工作流：`1 Issue = 1 PR = 1 Atomic Feat`

1. **无 Issue 不写代码**：任何新信号、新财报提取器、数据源接入或重构，必须先使用 `.github/ISSUE_TEMPLATE/` 创建清晰的 GitHub Issue，明确「做什么、数学/Schema 定义是什么、怎么验收」。
2. **分支命名规范**：
   - 信号与业务功能：`feat/issue-<编号>-<简短英文名>`（例：`feat/issue-2-vix-term-structure`）
   - 缺陷修复：`fix/issue-<编号>-<简短英文名>`
   - 文档与知识卡增补：`docs/issue-<编号>-<简短英文名>`
3. **严格控制单 PR 体量（防审阅疲劳硬上限）**：
   - 单个信号 Feat PR 的核心业务代码（不含测试与 Markdown 知识卡）原则上 **净增不超过 `250` 行**。
   - **严禁夹带私货**：一个 PR 只允许解锁 **1 个** 信号或完成 **1 个** 明确的子模块，严禁“顺手改了前端又顺手加了三个指标”。如果任务过大，必须先在 Issue 层拆小。

---

## 2. 零未来函数与闭合 K 线铁律（Zero-Lookahead Proof）

凡触及时间序列、技术指标、宏观序列或回测统计的 PR，必须在 `tests/` 下提交自动化单元测试并证明以下两条不变性：

1. **前缀截断一致性（Prefix Invariance）**：
   对任意历史时刻 $t < T$，传入截断序列 `bars[:t+1]` 计算出的时刻 $t$ 信号值与分位数，必须与传入完整序列 `bars[:T+1]` 在时刻 $t$ 的结果 **逐位严格相等**（严禁全量 `StandardScaler`、全样本均值/分位数、或 `bfill` 偷看未来）。
2. **未收盘数据隔离（Closed-Bar Only）**：
   默认信号判定只消费 `closed == True` 的已完成周期数据；跨市场或跨频率对齐（如 8h 资金费率、季度财报对齐日线）必须严格使用**实际披露时间戳 `published_at <= bar_close_ts`** 向后填充，绝不允许按财报所属会计期末提前对齐！

---

## 3. 算术与推理物理隔离（Software Computes, LLM Extracts/Reasons）

1. **严禁大模型心算金融数字**：
   所有均线、波动率、抗跌 $\alpha_{\text{down}}$、分位数、自由现金流比率（FCF）、毛利率变化、股本稀释率、以损定仓股数/币数、ATR 止损位，**100% 由纯 Python 确定性函数计算并附带单元测试**。
2. **财报解读定性提取规范**：
   LLM 在财报模块中只允许承担**结构化信息提取**（如管理层 Guidance 上调/下调、CapEx 口径变化、关键风险提示），输出必须通过严格的 `Pydantic / Typed Schema` 校验，且每个定性结论必须附带 **`evidence_quote`（财报原文短句引用）**，无原文依据时必须标记为 `UNKNOWN`。
3. **交易建议 Agent 输出规范**：
   严禁输出“预计明天上涨，建议买入”式算命结论；必须输出 **「多头共振依据 + 空头与未来事件排雷（含历史相似反例） + `If-Then` 触发剧本与硬止损位」**。

---

## 4. 无知识卡不合入（No Feat Without a Knowledge Card）

每新增一个量价宏观信号（A 族）或财报指标信号（B 族），PR 必须同步新增或更新 `docs/signals/<feat_id>.md`，包含固定四要素：
1. **第一性原理（Why it works）**：用大白话讲清楚背后的市场微观机制或基本面逻辑；
2. **精确公式 / 提取口径（Exact Spec）**：数学公式、输入字段、绿/黄/红灯阈值定义；
3. **失效边界与常见死法（Failure Modes）**：什么市场环境下这个信号会骗人？（必须列反例）；
4. **自测思考题（1~2 题）**：供维护者日后复习自检，并自动纳入本地知识库 RAG 索引。

---

## 5. PR 必填「3 分钟人类审阅导读」

所有 PR 必须完整填写 `.github/pull_request_template.md`：
- 顶部提供 **「📖 3 分钟人类审阅导读」**，用不超过 5 句话交代清楚核心逻辑，并精确指出最关键的代码文件路径与函数名；
- 本地测试（`python3 -m unittest discover -s tests -p "test_*.py" -v`）与 GitHub Actions CI 必须 **100% 全绿** 后，才允许交由人类 Maintainer 最终拍板 Merge。

---

## 6. 开源洁癖与版权安全（Open-Source Hygiene）

1. **零密钥与零脏缓存**：严禁提交任何 API Key、Token、`.env`、或大于 `250KB` 的行情快照文件（使用 `.env.example` 与小型确定性测试 Fixture）。
2. **版权干净**：公开仓库只收录原创代码、数学规格与自写知识卡；任何个人收集的第三方 KOL 逐字语料一律存放在本地 `.gitignore` 覆盖的 `local_knowledge/` 目录，按需本地挂载检索。
