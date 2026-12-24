# 开源量化终端与金融 Agent 精品收藏夹（精选源码导读）

> 这份清单专门收集了目前 GitHub 上在 **金融数据底座、模块化终端看板、多智能体投研推理、量化因子与图表引擎** 五个方向最值得细读的开源作品。平时有空挑感兴趣的点进去看它们的架构设计，能少走大量弯路。

---

## 一、金融数据底座与模块化工作台

### 1. OpenBB Platform (`OpenBB-finance/OpenBB`)
- **链接**：<https://github.com/OpenBB-finance/OpenBB>
- **体量 / 协议**：`60k+ Stars` · `Apache-2.0`
- **一句话定位**：目前开源金融数据层事实上的行业标准（"Connect once, consume everywhere"）。
- **最值得看哪部分**：
  - `openbb_platform/core/`：看它如何把杂乱的美股、Crypto、FRED 宏观利率、SEC 财报三表、宏观经济与财报日历统一抽象成标准化的 Provider 接口，并同时暴露为 Python SDK、FastAPI 和 MCP Server。
- **避坑提示**：不要一上来装全量 Provider（依赖极重），按需只装核心包与免 Key 扩展（如 `yfinance`、`fred`、`sec`）最清爽。

### 2. OpenBB Workspace & Custom Backends (`OpenBB-finance/workspace` & `backends-for-openbb`)
- **链接**：
  - 前端工作台：<https://github.com/OpenBB-finance/workspace>
  - 自定义插件后端模板：<https://github.com/OpenBB-finance/backends-for-openbb>
- **协议**：`Apache-2.0`（2026 年 8 月全面开源）
- **一句话定位**：机构级可拖拽金融看板 + 原生 MCP AI Copilot。
- **最值得看哪部分**：
  - 重点看 `backends-for-openbb` 里的 **`widgets.json` 声明式协议**！它把每个后端指标/表格接口用一段极简 JSON 描述成前端卡片，这正是我们「学一个 Feat 挂一张信号卡」最理想的解耦范式。

---

## 二、金融多智能体（Multi-Agent）投研与防幻觉架构

### 3. TradingAgents (`TauricResearch/TradingAgents`)
- **链接**：<https://github.com/TauricResearch/TradingAgents>
- **一句话定位**：模拟真实对冲基金投委会分工的多智能体交易研究框架。
- **最值得看哪部分**：
  - **Bull vs. Bear Researcher（多空强制辩论机制）** + **Risk Manager（风控官拦截）** 的 Prompt 与状态图编排。单个大模型极易顺着用户产生“确认偏误”，强制让一个空头 Agent 专门找事件雷区和反例泼冷水，建议质量会质变。
- **避坑提示**：原版全流程多轮辩论延迟高、费 Token；实战中应先把定量信号用 Python 算成精简 JSON，只让多空双角色做 1 轮结构化交锋。

### 4. FinRobot (`AI4Finance-Foundation/FinRobot`)
- **链接**：<https://github.com/AI4Finance-Foundation/FinRobot>
- **一句话定位**：哥大 / AI4Finance 社区维护的金融 Agent 平台，主打严谨的财报与投研工作流。
- **最值得看哪部分**：
  - 它的核心设计哲学：**"Models reason, software computes, agents orchestrate, systems verify"**，以及它如何结合结构化财务三表数据与定性文本做 Financial Chain-of-Thought（金融思维链）研报拆解。

### 5. Dexter (`virattt/dexter`) & AI Hedge Fund (`virattt/ai-hedge-fund`)
- **链接**：
  - Dexter（自主财报深研 Agent）：<https://github.com/virattt/dexter>
  - AI Hedge Fund（大师风格多 Agent）：<https://github.com/virattt/ai-hedge-fund>
- **一句话定位**：代码极度干净易读的金融 Agent 爆款学习项目（被称为 *"Claude Code for finance"*）。
- **最值得看哪部分**：
  - `dexter` 的 **任务拆解 -> 调财务 API 查表 -> 自我校验（Self-Validation）** 循环写得非常精炼，非常适合作为我们「B 族：财报解读与指标提取」模块的源码参考！

### 6. ValueCell (`ValueCell-ai/valuecell`)
- **链接**：<https://github.com/ValueCell-ai/valuecell>
- **一句话定位**：支持美股 / Crypto / 港 A 股与 TradingView 图表集成的开源本地多 Agent 投研桌面端。
- **最值得看哪部分**：看它如何在本地把行情看盘界面、新闻/事件检索 Agent 与多模型路由捏合在同一个工作区里。

---

## 三、经典量化策略、指标可视化与因子研究底座

### 7. Freqtrade (`freqtrade/freqtrade` + `freqtrade/frequi`)
- **链接**：<https://github.com/freqtrade/freqtrade> ｜ 前端：<https://github.com/freqtrade/frequi>
- **体量**：`35k+ Stars`
- **最值得看哪部分**：
  - 它的 **回测防未来函数检查工具（`lookahead-analysis`）**！它会自动通过截断喂数据来抓出策略里偷看未来的 Bug——我们仓库的 `PrefixInvarianceTestCase` 正是吸取这一经典思路。
  - `FreqUI` 的 **`plot_config` 声明式画图配置**：Python 里用字典指定主图画哪条均线、副图画哪个柱子，前端自动渲染。

### 8. Jesse (`jesse-ai/jesse`)
- **链接**：<https://github.com/jesse-ai/jesse>
- **一句话定位**：Python 量化框架里代码品味和整洁度极高的代表作（自带 Web 看板与 MCP 支持）。
- **最值得看哪部分**：指标模块（`indicators/`）的纯函数设计与极简可读的策略 API 封装。

### 9. Microsoft Qlib (`microsoft/qlib`) & RD-Agent (`microsoft/RD-Agent`)
- **链接**：<https://github.com/microsoft/qlib> ｜ <https://github.com/microsoft/RD-Agent>
- **一句话定位**：微软亚洲研究院开源的 AI 量化因子研究平台与自动化因子挖掘 Agent。
- **最值得看哪部分**：当你后面想系统学习「如何科学评估一个单因子的 IC / RankIC / 分层回测单调性」时，Qlib 的评估体系是教科书级别的。

---

## 四、现代金融看板前端与 Agent 状态联动组件

### 10. TradingView Lightweight Charts (`tradingview/lightweight-charts`) & Python 封装
- **链接**：
  - 官方核心库（Apache-2.0）：<https://github.com/tradingview/lightweight-charts>
  - Python DataFrame 直出封装：<https://github.com/louisnw01/lightweight-charts-python>
- **最值得看哪部分**：极致高性能、零臃肿的 HTML5 Canvas K 线与自定义标记（Markers / PriceLines）API，是自建轻量信号台的首选图表轮子。

### 11. OpenStock (`Open-Dev-Society/OpenStock`) & CopilotKit (`CopilotKit/CopilotKit`)
- **链接**：
  - OpenStock：<https://github.com/Open-Dev-Society/OpenStock>
  - CopilotKit：<https://github.com/CopilotKit/CopilotKit>
- **最值得看哪部分**：
  - `CopilotKit` 的 **AG-UI 协议（`useCopilotReadable`）**：展示了前端看板如何把“用户当前正在看哪只标的、哪些信号灯亮红了”实时同步给右侧 AI 聊天栏，实现真正的看板级副驾驶联动。
