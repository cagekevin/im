# futu-opend · 富途 OpenD 实时行情抓数脚本

## 它做什么 / 不做什么
- **做**：连本机 OpenD，快速获取当前市场的实时快照（价/量/成交额/更新时间），原样输出。
- **不做**：任何信号判断、买卖建议、涨跌归因。判断由 L3（`l3-analysis/trading_system/decide.py`）执行。
- 优势（相对 REST）：**实时**——当前报价/盘口/逐笔，REST 拿不到。这就是"快速获取当前市场"。

## 文件
| 文件 | 用途 |
|---|---|
| `futu_common.py` | 公共：读配置、连 OpenD、查登录态、重定向 SDK 日志目录 |
| `check.py` | 验证连通与登录态 |
| `adapter.py` | 抓数入口：`--mode kline` 历史 K 线 / `--mode quote` 实时快照 → stdout JSON Lines |
| `snapshot.py` | 读配置标的 → 拉实时快照 → 原样打印 |

## 环境（已备好）
- 解释器：项目根 `.venv` 或 `uv run --with futu-api`（要能 import futu / pandas / numpy）
- 标的配置：`futu-opend/config.json`（11 个标的，`snapshot.py` 读；`富途标的配置.md` 是说明）
- 零正则（编码准则第三条），语法检查全过

## 一个环境坑（已解决）
futu SDK 导入时固定往 `appdata/com.futunn.FutuOpenD` 写日志，本机该路径无权限。
解决：`futu_common.py` 在 import futu 前把 `appdata` 指向工作区 `.futu-appdata/`。已验证可正常 import。

## 现在的状态：已就绪（2026-12-20 实测）

> 本节取代 2026-11-25 的"缺程序/缺登录"旧记录——那份已过时，禁止再引用。
> **OpenD 是我们的实时行情渠道**（报价/盘口/逐笔/推送，REST 拿不到）。

实测：
- `127.0.0.1:11111` 有 `Futu_OpenD` 进程在监听
- `python3 check.py` → `行情登录(qot_logined): True`、`交易登录(trd_logined): True`、`program_status: READY`

## 验证当前状态（以命令为准，不引用文档快照）
```
lsof -nP -iTCP:11111 -sTCP:LISTEN              # 看 OpenD 在听
cd l1-base/futu-opend && python3 check.py      # 看 qot_logined / trd_logined / READY
python3 snapshot.py                            # 拉实时快照
```

## 约束
- OpenD 账号/行情权限绑用户本机，不共享。
- 查新标的历史 K 线扣稀缺额度（每只首次扣 1、总 300、约一个月恢复）→ 先问用户（AGENTS 第七节第 5 条）。
- 若哪天 OpenD 没启动：`check.py` 报 `WSAECONNREFUSED`，先启动 GUI 版 OpenD 并登录。

## 配置 / 规则
- 改配置标的：只改 `futu-opend/config.json`（说明见 `富途标的配置.md`），不动代码
- 主机/端口：环境变量 `FUTU_OPEND_HOST` / `FUTU_OPEND_PORT`（默认 127.0.0.1:11111）
- SDK 只连本机的你自己的 OpenD 账号；账号/权限绑定用户，不能共享

## 已知坑（来自富途文档，判断时计入）
- `get_market_snapshot` 单次最多 400 个标的
- OTC 标的会整批报错 → 需二分拆批跳过（当前脚本未实现，遇到再加）
- 板块涨跌幅 ≠ 成分股加权平均；板块里混杠杆/单股衍生品
- YTD 掩盖路径，看路径要拉 K 线
