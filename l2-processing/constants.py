"""跨模块常量：唯一 owner。

为什么要单独一个文件（2026-12-04 审计第 6 条）：
- `scan.LEVELS` 和 `events.VALID_LEVELS` 原本各写一份，顺序还不一样；
  `data/kline/` 下已经多出一个 60m 目录，加级别要改两处。
- 四指数在 `executor.INDICES` 和 `build_site_data.py` 里各写一份。

这里只放"改了必须全系统同步"的东西。不是配置——配置在 rules/config/。
"""

# 级别：从长到短。顺序只在这里排一次，其他地方一律引用
LEVELS = ("weekly", "daily", "4h", "2h", "30m")

# 级别中文名（Python 侧唯一一份）。前端 JS 有一份用于渲染，跨语言无法共用。
LEVEL_CN = {"weekly": "周线", "daily": "日线", "4h": "4小时",
            "2h": "2小时", "30m": "30分钟"}

# 大盘四指数：破位数决定额度，缺一只按最坏计（见 executor.breach_state）
INDICES = ("US.SPY", "US.QQQ", "US.DIA", "US.IWM")
