"""交易成本的唯一 owner。

为什么单独一个模块：
"一笔交易扣多少钱"原来散在三个地方（平仓的 pnl、额度计算、账本收益率），
三处各写一遍，哪天改成"双边 2 块"就会改漏。

口径（用户 2026-12-04 定）：
- 买入收 1 块，卖出收 1 块，**每笔单边 1 元**。
- 所以一笔完整交易共 2 元。
- 金额 = 每笔 × 笔数，与成交价、股数无关。

这里只算钱，不做判断。要不要因为这个不开仓，是 L3 的事。
"""

DEFAULT_PER_ORDER = 1.0


def per_order(params):
    """读 params.json 的单边佣金。缺配置就用默认 1 元，但要能被看见。"""
    cfg = (params or {}).get("commission") or {}
    v = cfg.get("perOrder")
    return DEFAULT_PER_ORDER if v is None else float(v)


def buy(params, orders=1):
    """买入成本：单边佣金 × 下单笔数。"""
    return round(per_order(params) * orders, 2)


def sell(params, orders=1):
    """卖出成本。和买入同价，但**分开算**——两边费率将来可能不一样。"""
    return round(per_order(params) * orders, 2)


def unrealized(position, price, params):
    """按展示价估算平仓净收益，含已付买入费和预计卖出费。"""
    entry, qty, fee = position.get("entry"), position.get("qty"), position.get("fee")
    if price is None or entry is None or not qty or fee is None:
        return {"pnl": None, "ret": None}
    cost = entry * qty + fee
    pnl = round((price - entry) * qty - fee - sell(params), 2)
    return {"pnl": pnl, "ret": round(pnl / cost * 100, 2) if cost else None}


