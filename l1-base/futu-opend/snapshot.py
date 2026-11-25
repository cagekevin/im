"""快速获取当前市场：读配置标的 → 拉实时快照 → 原样输出。不做任何信号判断。"""
from futu_common import connect, check_login, load_symbols
from futu import RET_OK

symbols = load_symbols("实时快照标的")
print("标的(来自配置):", symbols)

ctx = connect()
try:
    qot, trd, _ = check_login(ctx)
    print("行情登录:", qot)
    if not qot:
        print("快照: 跳过（行情未登录）")
    else:
        ret, data = ctx.get_market_snapshot(symbols)
        if ret == RET_OK:
            cols = ["code", "last_price", "prev_close_price", "volume", "turnover", "update_time"]
            exist = [c for c in cols if c in data.columns]
            print(data[exist].to_string(index=False))
        else:
            print("快照抓取失败:", data)
finally:
    ctx.close()
