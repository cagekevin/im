# datasources · L1 基础数据层

## 角色
基础数据层——给大模型分析准备"粮食"。只做三件事：抓数、转统一格式、契约校验。**不做任何判断**（判断在 L3，见 `AGENTS.md`）。

## 架构：一个主源 + 替补降级链
**不是所有源并列跑**。默认只用主源出数；主源跑不通才按顺序降级到替补。降级链读自 `datasources/数据源符号配置.md`（不硬编码）。

| 模式 | 主源 | 替补顺序 |
|---|---|---|
| 实时行情 quote/realtime | Yahoo（chart API） | 富途OpenD → 富途REST → 腾讯（兜底） |
| 历史K线 kline | 富途 REST（已通，2年740根） | Yahoo → 腾讯（美股仅2根，兜底） |

"跑不通"判定：抛异常 / 无记录 / 全缺口。全部失败则输出空，不造假。

## 统一输出格式（硬契约）
8 字段 JSON Lines，顺序固定：`symbol, name, value, unit, ts, source, field, raw`。详见 `rules/数据与教训.md` 第二节。
- `value` 统一数值（两位）或 null；`raw` 保留源原值可追溯
- 缺口写 `value:null + raw:"ERROR:原因"`
- 契约校验结果写 stderr，数据写 stdout

## 文件
| 文件 | 用途 |
|---|---|
| `common.py` | 配置读取、降级链读取、记录生成、契约校验、落盘 |
| `tencent.py` | 腾讯适配器：realtime / kline |
| `yahoo.py` | Yahoo 适配器：quote / kline |
| `fetch.py` | **统一入口**：单源+降级链+校验+落盘 |

## 用法（统一入口）
```bash
cd datasources
../.venv/Scripts/python.exe fetch.py --mode quote            # 默认：腾讯主源
../.venv/Scripts/python.exe fetch.py --mode kline            # 历史K线
../.venv/Scripts/python.exe fetch.py --mode quote --save     # 落盘到 data/基础数据/
../.venv/Scripts/python.exe fetch.py --mode quote --source yahoo  # 手动指定，跳过降级
```
落盘文件：`data/基础数据/{源}_{模式}.jsonl`，供 L2 加工层读取。

## 实测结果（2026-11-25）
- 默认 quote：主源 Yahoo，72 条（9 标的×8 字段，其中 Yahoo 不提供的字段为 null 缺口），0 结构问题 ✅
- 降级测试：模拟腾讯失败 → 自动降级 Yahoo ✅
- Yahoo 曾出现单标的 SSL 缺口，如实记为 `value:null+ERROR`，不静默 ✅
- 契约复验：落盘文件 72 条全通过 ✅
- 自建代码零正则 ✅

## 状态
腾讯/Yahoo 实测可用；富途 REST 已配通（历史 K 线/基本面/自选股）。富途 OpenD 已就绪（2026-12-20 实测 11111 在听、qot/trd 登录 True、READY），是**实时行情渠道**（报价/盘口/逐笔/推送）——但本 datasources 模块仍只走腾讯/Yahoo 的网页源，未接 OpenD/REST；OpenD 脚本在 `l1-base/futu-opend/`，不在此链路。按"暂时不接也按规范放好"——已放好。

## 数据源可靠性（判断时计入）
- 两源都是"一手·市场数据"级，是市场价不是基本面。
- 同一标的时点可能不同（腾讯实时 vs Yahoo 收盘），以 `ts` 为准。
- 改标的/符号/字段位置/降级顺序：只改 `datasources/数据源符号配置.md`。
