"""跨模块常量：只放"改了必须全系统同步、且不属于任何一层配置"的东西。

历史（2026-12-04 审计第 6 条）：
`scan.LEVELS` 和 `events.VALID_LEVELS` 原本各写一份，顺序还不一样；
四指数在 `executor.INDICES` 和 `build_site_data.py` 里各写一份。

**2026-12-05 又拆了一次（Plan7）：**
原来这里还有 `LEVELS` / `LEVEL_CN` / `LEVEL_BARS_5D` / `LEVEL_CLOSE_ET`。
那是在替 **L1** 声明"我有哪几个周期"——而磁盘上 weekly 是空目录、2h/4h 各 1 只。
现在：

| 想知道什么 | 去哪问 |
|---|---|
| 磁盘上实际有哪些周期 | `l2_in.kline_levels()`（探测） |
| 周期名的语法（几分钟、中文名、谁更长） | `periods.py` |
| 这一轮要算哪些周期 | L3 的意图（配置文件） |

这里只剩**四指数**：它们不是数据能力，是"大盘看哪四只"——按 PRD 5.1 定死的规则常量。
"""

# 大盘四指数：破位数决定额度，缺一只按最坏计（见 executor.breach_state）
INDICES = ("US.SPY", "US.QQQ", "US.DIA", "US.IWM")
