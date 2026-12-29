"""RS 原始行到指定标的投影。"""

def _rating(v):
    """RS 分位 → 整数。算不出返回 None（不填 0）。"""
    if v is None:
        return None
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def select_rows(rows, wanted):
    """从一片 chunk 里筛出 wanted 的票。没拿到 RS 的票不写入。

    两层输出（2026-12-19）：
    - 顶层 5 字段是历史投影，页面/板块层/测试都读它，保持兼容不删；
    - `full` 是对方该行的**全部原始字段**（125 列原样），供筛选器按任意字段过滤。
      字段以对方快照为准，不在我们这边维护第二份字段清单——对方加字段自动可用。
    """
    out = {}
    for row in rows:
        code = row.get("symbol")
        if not code:
            continue
        sym = str(code) if str(code).startswith("US.") else "US." + str(code)
        if sym not in wanted:
            continue
        rs = _rating(row.get("rs_rating"))
        if rs is None:
            continue
        out[sym] = {
            "rs": rs,
            "rs1m": _rating(row.get("rs_rating_1m")),
            "rs3m": _rating(row.get("rs_rating_3m")),
            "rs12m": _rating(row.get("rs_rating_12m")),
            "stage": row.get("stage"),
            "full": row,
        }
    return out


