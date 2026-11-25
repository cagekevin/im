# L3 观察清单（L3 想要什么的意图）

> 这里不是数据源配置（那是 L1 的事），是 **L3 的观察意图**——L3 想看哪些标的。
> 需求单的"标的集"字段引用这里的名字，不每次抄代码。

## 清单注册表

| 名字 | 含义 | 来源 | 数量 |
|---|---|---|---|
| `futu:ETF组` | 你富途账户的自选「ETF」分组（全量，不过滤类型） | OpenD `get_user_security("ETF")` | 71（实时拉） |
| `shepherd:核心` | Shepherd 框架核心观察：大盘/板块/黄金/债券 | 下面显式列出 | 见下 |

## futu:ETF组
- 解析方式：L1 查 `futu_opend` 的 `get_user_security("ETF")`，全量取回，**不区分 ETF/PLATE/FUTURE**（用户 2026-11-25 定的：默认 OpenD+REST，不过滤类型）。
- 数量会随你富途自选变化 → 每次按需拉，不快照固化。

## shepherd:核心（框架要的，显式列）
- 大盘基准：US.SPY、US.QQQ、US.DIA
- 基础设施：US.SOXX、US.SMH
- 板块：US.XLE、US.XLF
- 资产：US.GLD、US.HYG、US.TLT
- 波动率代理：US.VXX（富途无 US.VIX，用 VXX 代理，见 OpenD 配置）

> 和 futu:ETF组 可能重叠（如 SMH 都在）——需求单里引用即可，L1 解析时去重。

## 用法
L3 写需求单时，`标的集: futu:ETF组` 或 `标的集: shepherd:核心`，L1 按注册表解析成具体代码。
新增观察清单：改这里，不改代码。
