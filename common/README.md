# common · 与层无关的工具

> **这里只放"哪一层都可能用、且不包含业务含义"的东西。**

## 现在有什么

| 文件 | 干什么 |
|---|---|
| `_boot_common.py` | 本目录的 sys.path 设置点（只加自己，保证 common 不认识任何层） |
| `filelock.py` | 跨平台排他锁（Unix 用 flock，Windows 用 O_EXCL 建锁文件） |
| `appendlog.py` | 只追加日志的原语：锁 + fsync + 一次写多行 |
| `timeutil.py` | 时间原语：当前时刻（美东）、ISO8601 解析（唯一入口，Z→+00:00、拒 naive）、自然日差 |
| `atomic_json.py` | 配置原子写/读唯一入口：锁 + tmp + fsync + replace + 回读 |
| `envfile.py` | 仓库根 `.env` 读写唯一入口（`KEY=VALUE`） |
| `snapshot_store.py` | 通用本地文件快照发布深模块（`SnapshotStore.current()/publish(changes)` + `Snapshot` 只读句柄）；给未来实时行情落盘数据用，当前无业务调用方，不接事实表/OpenD |

## 为什么单独一层

这些工具**不属于任何一层**：

- 不是 L1（它们不抓数）
- 不是 L2（它们不计算）
- 不是 L3（它们不判断）

但它们又**被多层使用**：

```
L2  l2-compute/scan.py               用 timeutil
L2  l2-compute/l2_out.py             用 atomic_json 写事实表
L3  trading_system/ledger/writer.py  用 appendlog + filelock 写 events.jsonl
L3  trading_system/server/app.py     用 atomic_json / filelock / timeutil
```

放在 L2 里就是"L3 依赖 L2 的工具"——虽然方向没错，但**语义错了**：
L3 借的不是"计算能力"，是"写文件的能力"。

## 规矩

- **本目录不许 import L1 / L2 / L3 的任何东西。** 它是叶子。
- 只放"没有业务含义"的工具。带业务判断的（比如"事件要幂等"）归各层。
- 加新文件前先问：它真的和业务无关吗？
