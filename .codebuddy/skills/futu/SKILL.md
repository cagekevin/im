---
name: futu
description: >-
  富途牛牛 / futu 一站式助手总入口。用户提到以下任一内容时使用：富途、牛牛、futu、
  行情、报价、价格、K线、快照、买卖盘、摆盘、逐笔、成交、分时、搜索、选股、板块、
  资金流向、资金分布、净流入、净流出、主力、大单小单、谁在买谁在卖、买卖经纪商、卖空、做空、沽空、
  技术面、技术信号、K线形态、形态识别、形态突破、金叉、死叉、超买超卖、MACD、RSI、KDJ、CCI、BOLL、MA、WMSR、VR、PSY、OSC、BIAS、ARBR、
  异动、异常、期权、期权链、行权价、到期日、Call、Put、认购、认沽、IV、隐含波动率、PCR、牛熊证、街货、期权大单、聪明钱、smart money、unusual options activity、
  新闻、公告、研报、资讯、个股解读、stock digest、
  社区情绪、散户情绪、讨论热度、看多看空、
  到价提醒、报价提醒、价格提醒、提醒设置、闹钟、加个闹钟、设闹钟、定时提醒、盯盘提醒、set_price_reminder、get_price_reminder、
  买入、卖出、下单、撤单、改单、交易、持仓、资金、账户、订单、委托、加密货币、BTC、ETH、
  财报、业绩、利润表、资产负债表、现金流、估值、分红、派息、回购、拆合股、股东、持股变动、机构持仓、内部人交易、公司概况、高管、十大经纪商、
  事件合约、预测市场、Kalshi、技术指标、indicator、
  安装 / 启动 / 配置 OpenD、升级 futu-api SDK、搭建富途 API 开发环境。
  宽泛的“XX 异动 / XX 有没有异常”也由本技能处理（自动并行资金面、技术面、衍生品三类）。
allowed-tools: Bash Read Write Edit
metadata:
  version: 0.1.0
  author: Futu
license: MIT
---

# 富途助手（统一入口 / 按需路由）

本技能是**所有富途（牛牛）相关请求的唯一入口**。命中后**不要直接作答**，先按下表定位到唯一（或一组）子指南，用 Read 读取该指南后再按其工作流执行。

## 0. 高频任务直达（先看这里，别翻全库）

「闹钟」= 「到价提醒」= `set_price_reminder`。用户说**加闹钟 / 设闹钟 / 设个提醒 / 跌到 X 告诉我**，指的都是富途 App 到价提醒，不是项目 L3 的 Discord 告警。

**在本项目（`D:\project\im`）里，直接用封装好的单命令入口**——它已经处理了 SDK 日志权限、venv python、note 20 字上限、查重、理由台账：

```bash
python agents/scripts/alarm.py list US.ATEN
python agents/scripts/alarm.py add US.ATEN --down 34.05 --why "<为什么这个价位>" --watch "<触发时看什么>"
python agents/scripts/alarm.py del US.ATEN --id <key>
```

`--why` / `--watch` 必填，缺了直接拒。

**不在该项目里、或需要 `MODIFY` / `DEL_ALL` / `ENABLE` / `DISABLE` 时**，才直接调本 skill 的脚本：

| 用户说 | 命令 |
|---|---|
| 加个闹钟 / 跌到 X 提醒我 | `python futuapi/scripts/quote/set_price_reminder.py US.XXX --op ADD --type PRICE_DOWN --value X --note "理由"` |
| 涨到 X 提醒我 | 同上，`--type PRICE_UP` |
| 我设了哪些闹钟 | `python futuapi/scripts/quote/get_price_reminder.py US.XXX` |
| 删闹钟 | `... --op DEL --reminder-id <key>` |

**直接调 skill 脚本前**：`export APPDATA=D:\\project\\im\\.tmp-appdata`（否则 futu SDK 写 `%APPDATA%\com.futunn.FutuOpenD\Log` 报 PermissionError）；用 `.venv/Scripts/python.exe`。
**先 get 再 ADD**：同价位同方向重复加会被富途拒或重复推。

## 1. 路由表（按意图只读命中的子指南）

| 用户意图 / 关键词 | 读取 |
|---|---|
| 行情 / 报价 / 价格 / K线 / 快照 / 买卖盘 / 逐笔 / 分时 / 搜索 / 选股 / 板块 / 财报 / 估值 / 分红 / 回购 / 股东 / 机构持仓 / 内部人交易 / 公司概况 / 高管 / 十大经纪商 / 期权链 / 行权价 / IV / Greeks / 期货 / 加密货币 / 下单 / 撤单 / 改单 / 持仓 / 资金 / 账户 / 订单 / 订阅推送 / 预测市场 | `futuapi/GUIDE.md`（该指南内部再按子主题二级路由） |
| 到价提醒 / 报价提醒 / 价格提醒 / 提醒设置 / 设到价 / 设提醒 / **闹钟 / 加个闹钟 / 设闹钟 / 定时提醒 / 盯盘提醒** / set_price_reminder / get_price_reminder | 直接读 `futuapi/references/quote-commands.md` 的「到价提醒」章节（第 313 行起），不用再绕 `futuapi/GUIDE.md` |
| 资金动向 / 资金异动 / 净流入 / 净流出 / 主力 / 大单小单 / 谁在买谁在卖 / 买卖经纪商 / 卖空 / 做空 / 沽空 / 资金分布 / 资金流向 | `futu-capital-anomaly/GUIDE.md` |
| 技术面 / 技术信号 / K线形态 / 形态突破 / 金叉死叉 / 超买超卖 / MACD / RSI / KDJ / CCI / BOLL / MA / WMSR / VR / PSY / OSC / BIAS / ARBR | `futu-technical-anomaly/GUIDE.md` |
| 期权 / 牛熊证 / 街货 / IV / 隐含波动率 / PCR / 期权大单 / 聪明钱 / smart money / unusual options activity / 大资金押注 | `futu-derivatives-anomaly/GUIDE.md` |
| 新闻 / 公告 / 研报 / 资讯 / 新闻速览 / news roundup | `futu-news-search/GUIDE.md` |
| 个股新闻解读 / stock digest / 单股摘要 / 利好利空判断 | `futu-stock-digest/GUIDE.md` |
| 社区情绪 / 散户情绪 / 讨论热度 / 看多看空 / portfolio sentiment | `futu-comment-sentiment/GUIDE.md` |
| 安装 / 下载 / 启动 / 配置 OpenD、升级 futu-api SDK、搭建富途 API 开发环境、环境检查失败 | `install-opend/GUIDE.md` |

## 2. 组合与兜底

- **宽泛异动**：用户只说“XX 异动 / XX 有没有异常 / XX 有没有问题”而**未指明维度**时 → 同时读取并执行 `futu-capital-anomaly/GUIDE.md`、`futu-technical-anomaly/GUIDE.md`、`futu-derivatives-anomaly/GUIDE.md` 三个指南，按各自模板合并输出（资金面 / 技术面 / 衍生品三类）。
- **多标的情绪**：一个或多个标的的社区情绪 → `futu-comment-sentiment/GUIDE.md`。
- **意图不清或跨类**：先读最相关的一个；仍无法判断时，向用户澄清一句再决定，不要凭猜。

## 3. 读取与路径规则

- 子指南路径**相对本 SKILL.md 所在目录**（即系统提示的 "Base directory for this skill"）：例如 `futuapi/GUIDE.md`、`futu-capital-anomaly/GUIDE.md`。
- 子指南正文里出现的 `scripts/xxx.py`、`references/xxx.md`、`docs/xxx.md`，一律**相对该子指南所在目录**解析（例如 `futu-capital-anomaly/scripts/handle_capital_anomaly.py`）。
- **只读命中的那一（组）指南**，不要全量读取所有指南，避免浪费上下文。

## 4. 公共规则（所有子指南共用）

- **代码格式**：港股 `HK.00700`、美股 `US.AAPL`、沪 `SH.600519`、深 `SZ.000001`、新 `SG.D05`、马 `MY.1155`、日 `JP.7203`、加密 `CC.BTC`。中文名 / 英文名 / Ticker 先归一化；市场有歧义时先问用户。
- **常用映射**：腾讯 `HK.00700` · 阿里巴巴 `HK.09988` · 苹果 `US.AAPL` · 特斯拉 `US.TSLA` · 英伟达 `US.NVDA` · 微软 `US.MSFT` · 谷歌 `US.GOOG` · 亚马逊 `US.AMZN` · Meta `US.META` · 台积电 `US.TSM` · 贵州茅台 `SH.600519` · 宁德时代 `SZ.300750`。
- **语言**：跟随用户语言回复；代码、API 名称、参数名等技术术语保持原文不翻译。
- **数据诚实**：不臆造数据；接口失败、无权限、无数据时如实说明，不用猜测填充。
- **消息分析框架（解读新闻/异动/情绪时必用）**：市场对待消息是**单步因果**——因为这个，所以那个；不要替它加推理层。判断任何消息只问两句：
  1. **是不是增量？** 市场之前没想到、没 price in 才算。已被预期消化的，再好的数字也不构成利好（例：谷歌 Q3 超预期仍大跌）。
  2. **方向是否明确？** 能干净归为利好或利空才算。定性不了的（例：离变现很远的实验室展示、脑机接口 demo），不算有效催化剂，别拿来解释涨跌。
  两条都满足 → 可直接说"因为这个所以涨/跌"；任一不满足 → 如实说这条解释不了，不要硬编因果，也不要顺着用户把单步因果说成绝对——**启发式好用不等于客观事实**，遇到反例（多因叠加、超预期反跌、同一逻辑不同时点反向）要指出来。
  **表达**：催化剂一两句话讲完，先给增量判断和方向，再给结论。不要堆三层推演、不要把分析者的思考过程当成交易者的决策依据。
- **免责**：所有面向用户的输出结尾附“以上内容基于公开信息整理，不构成投资建议”类声明。
- **交易安全**：交易类默认模拟环境，实盘须用户明确要求并二次确认（详见 `futuapi/GUIDE.md`）。

## 5. 子指南清单

| 文件 | 覆盖范围 |
|---|---|
| `futuapi/GUIDE.md` | 富途 OpenAPI 编程助手：行情 / 期权 / 基本面 / 交易 / 加密货币 / 订阅推送 / 预测市场（内部二级路由到 `references/*.md`） |
| `futu-capital-anomaly/GUIDE.md` | 资金面异动检测 |
| `futu-technical-anomaly/GUIDE.md` | 技术面异动检测 |
| `futu-derivatives-anomaly/GUIDE.md` | 衍生品（期权 / 牛熊证）异动检测 |
| `futu-news-search/GUIDE.md` | 新闻 / 公告 / 研报检索 |
| `futu-stock-digest/GUIDE.md` | 单股新闻解读摘要 |
| `futu-comment-sentiment/GUIDE.md` | 社区讨论情绪聚合 |
| `install-opend/GUIDE.md` | OpenD 安装 / 升级 / 启动 / 配置 与 futu-api SDK 升级 |
