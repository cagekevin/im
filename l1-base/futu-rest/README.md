# futu-rest · 富途 REST 抓数脚本

## 来源
从 GitHub `cagekevin/futu`（commit `f7dd156`）的路径 `data-layer/vendor/futu-src/fetch/rest/` 原样拷贝，共 7 个文件：

| 文件 | 用途 |
|---|---|
| `lib/futu-client.mjs` | 唯一签名/请求出口（Ed25519 签名、apiGet/apiPost/historyKline/syncTime） |
| `lib/periods.mjs` | 周期枚举（1分/5分/…/日/周/月）与 barKey 去重函数 |
| `kline.mjs` | 批量拉 K 线落盘，每次全量 370 根（闸门跳过已最新） |
| `watchlist.mjs` | 所有自选分组 → 标的并集落盘 |
| `fundamentals.mjs` | 基本面（ROE/PE/PB/分析师预期/分红/拆合股） |
| `depth.mjs` | 探测某周期历史深度 |
| `validate.mjs` | 本地数据体检（不改数据） |

## 依赖
- Node v24.15.0（实测可用）
- 只用 Node 内置模块（crypto/fs/os/path/url）+ fetch，**无第三方依赖**
- 只连富途官方 API：`https://webapi.futunn.com`

## 状态：已接通（2026-12-15）
凭据统一放**仓库根 `.env`**（`.gitignore` 已忽略，绝不上传），与 Discord 共用同一份。
实测 `kline.mjs --list ... --period daily` 拉 US.NVDA 370 根成功。

## 要用起来（补凭据）
1. 去 https://open.futunn.com 创建 AppKey，生成 Ed25519 密钥对，把公钥上传 Dashboard，给 AppKey 勾好权限
2. 仓库根放私钥 PEM 并在 `.env` 配两行（Python 侧 `common/envfile.py`、Node 侧 `futu-client.mjs` 读同一格式）：
   - `private_key.pem`（Ed25519 私钥，chmod 600，`.gitignore` 已忽略 `*.pem`）
   - `.env`：`FUTU_APPKEY=<AppKey ID>`、`FUTU_PRIVATE_KEY_PATH=private_key.pem`
3. 冒烟测试：`node lib/futu-client.mjs selftest`；再 `kline.mjs` 拉一次确认
4. 之后按需跑 `kline.mjs` / `fundamentals.mjs` / `watchlist.mjs`

## 角色（遵守编码准则）
这些脚本**只负责抓数据**，不做任何"是不是信号"的判断。判断由 L3（`l3-analysis/trading_system/decide.py`）执行，口径见 `蓝黄梯子-PRD.md`。抓回来的数据按 `rules/数据与教训.md` 第一节校验 5 字段契约。

## 已知硬规则（来自富途文档）
- `-12006` = 鉴权失败 → 停，去核对 AppKey/公钥，重试无用
- `-12009`/HTTP 439 = 未授权 → 去 Dashboard 勾权限
- 限流 `ret_code=-11`（可能藏在 HTTP 200 里）→ 按服务端 retry after 等
- K 线最多 370 根/次，翻页 `end` 取本页最早那根不减 1 天
- 分钟线用 time_key 去重，日线用 date 去重；过滤正在形成的占位 K 线

## 本地改动记录（相对上游 commit f7dd156）

按 `AGENTS.md`「编码准则」的"零正则"，做了一处修改：

- `kline.mjs:323`：`marketToday.replace(/-/g, '')` → `marketToday.split('-').join('')`
- 功能完全等价（`'2026-11-25'` 两种写法都得 `20261125`），已做语法检查和等价验证。
- 其余 6 个文件原样未改。

原因：正则把判断/匹配逻辑编码化，违反"规则在文档、代码只抓数不判断"的总纲，且是编码准则明令的红线。**拷入第三方代码也要过我们的准则**——这次是拷进来后复查才发现，已修正并留痕。

## L1 适配层（adapter.py）

REST 脚本产物是富途自己的富 JSON（`l1-base/data/kline/<period>/*.json`、`data/fundamentals/*.json`），
`adapter.py` 只把 K线富 JSON 转成 L1 统一的 8 字段 JSON Lines，已注册进 `datasources/fetch.py`（仅 kline 模式）：
- 凭据到位后：先跑 `node kline.mjs` 落盘 → L1 自动能读到（`fetch.py --source futu_rest`）
- 凭据没配：无产物，适配器如实报缺口，降级链自动跳过（不造假）
- 已用样例数据验证：转换后 8 字段齐全、统一校验器 0 问题
- K线产物路径要一致：REST 脚本落 `工作区根/data/kline/`，适配器读同一位置
