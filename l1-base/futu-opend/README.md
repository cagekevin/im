# futu-opend · 富途 OpenD 实时行情抓数脚本

## 它做什么 / 不做什么
- **做**：连本机 OpenD，快速获取当前市场的实时快照（价/量/成交额/更新时间），原样输出。
- **不做**：任何信号判断、买卖建议、涨跌归因。判断由大模型按 `l3-analysis/review-system/docs/分析框架.md` 执行。
- 优势（相对 REST）：**实时**——当前报价/盘口/逐笔，REST 拿不到。这就是"快速获取当前市场"。

## 文件
| 文件 | 用途 |
|---|---|
| `futu_common.py` | 公共：读配置、连 OpenD、查登录态、重定向 SDK 日志目录 |
| `check.py` | 验证连通与登录态 |
| `snapshot.py` | 读配置标的 → 拉实时快照 → 原样打印 |

## 环境（已备好）
- 本地 venv：`d:\.dsh\im\.venv`，已装 futu-api 10.12.7208 + pandas 3.1.1 + numpy 2.5.5
- 标的配置：`rules/config/富途标的配置.md`（11 个标的，脚本读取，不硬编码）
- 零正则（编码准则第三条），语法检查全过

## 一个环境坑（已解决）
futu SDK 导入时固定往 `appdata/com.futunn.FutuOpenD` 写日志，本机该路径无权限。
解决：`futu_common.py` 在 import futu 前把 `appdata` 指向工作区 `.futu-appdata/`。已验证可正常 import。

## 现在的状态：缺 OpenD 程序 + 登录（2026-11-25 实测）
OpenD 未启动时 `check.py` 报 `WSAECONNREFUSED`——先启动 GUI 版 OpenD 并登录。
按编码准则第五条，这是缺口，如实记录，不假装能用。

## 要用起来（用户做，我做不了这部分）
1. 安装 Futu OpenD 程序（GUI），用**你自己的富途账号**登录，确认界面显示已登录、行情权限已开通
2. 确认监听 `127.0.0.1:11111`（默认端口；改了就设环境变量 `FUTU_OPEND_PORT`）
3. 验证：`cd futu-opend && ../.venv/Scripts/python.exe check.py` → 看 `行情登录(qot_logined): True`
4. 拉快照：`../.venv/Scripts/python.exe snapshot.py`

## 配置 / 规则
- 改标的：只改 `rules/config/富途标的配置.md`，不动代码
- 主机/端口：环境变量 `FUTU_OPEND_HOST` / `FUTU_OPEND_PORT`（默认 127.0.0.1:11111）
- SDK 只连本机的你自己的 OpenD 账号；账号/权限绑定用户，不能共享

## 已知坑（来自富途文档，判断时计入）
- `get_market_snapshot` 单次最多 400 个标的
- OTC 标的会整批报错 → 需二分拆批跳过（当前脚本未实现，遇到再加）
- 板块涨跌幅 ≠ 成分股加权平均；板块里混杠杆/单股衍生品
- YTD 掩盖路径，看路径要拉 K 线
