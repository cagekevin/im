"""Authoritative direction-aware R calculation; offline plan and live projection share it."""

def plan_rr(entry, stop, target, *, direction="long", stop_buffer=0, min_rr=None):
    """按方向算单目标赔率。stop_buffer 是失效价外的不利成交缓冲。"""
    sign = {"long": 1, "short": -1}[direction]
    if sign * (entry - stop) <= 0:
        return None
    effective_stop = stop - sign * stop_buffer
    risk = sign * (entry - effective_stop)
    reward = sign * (target - entry)
    out = {"risk_pct": risk / entry * 100, "reward_pct": reward / entry * 100,
           "rr": reward / risk, "risk_per_share": risk, "effective_stop": effective_stop}
    if min_rr is not None:
        out["entry_limit"] = (target + min_rr * effective_stop) / (1 + min_rr)
    return out

