# 事件流（唯一真相）

> **只追加，不修改，不删除。** 所有状态都由事件推导出来。

## 为什么用事件流

这套体系的核心是纪律留痕。任何操作都要能回看：
- 这只票上次进观察池是什么时候？
- 我为什么移出它？
- 那天如果按规矩做会怎样？

如果用一张可变的表（观察池列表），历史会被覆盖，这些问不了。

## 事件格式

每行一条 JSON：

```json
{"date":"2026-11-27","type":"cd","symbol":"US.QQQ","level":"daily","direction":"buy"}
{"date":"2026-12-03","type":"remove","symbol":"US.QQQ","level":"daily","reason":"跌破下沿"}
{"date":"2026-12-04","type":"open","symbol":"US.QQQ","level":"daily","price":672.16,"resonance":2}
{"date":"2026-12-10","type":"close","symbol":"US.QQQ","level":"daily","price":690.00,"reason":"破下沿"}
```

## 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `date` | ✅ | 事件日期 YYYY-MM-DD |
| `type` | ✅ | `cd` / `remove` / `open` / `close` |
| `symbol` | ✅ | 统一符号 US.XXX |
| `level` | ✅ | `daily` / `30m` / `2h` / `4h` / `weekly` |
| `direction` | 仅 cd | `buy`（抄底）/ `sell`（卖出） |
| `price` | 仅 open/close | 成交价 |
| `reason` | 仅 remove/close | 移除或平仓原因 |
| `resonance` | 可选 | 开仓时的共振级 |
| `note` | 可选 | 备注 |

## 为什么移除要带 level

同一只票，日线出 CD 和 30 分钟出 CD 是两件事。
移除日线的观察，不影响 30 分钟的观察。

## 推导规则

```
观察池 = 有 cd 事件 且 没有对应 remove 事件的 (symbol, level)
持仓   = 有 open 事件 且 没有对应 close 事件的 (symbol, level)
账本   = 所有 close 事件 + 对应的 open
```

**注意：配对靠 (symbol, level)，不是只靠 symbol。**
