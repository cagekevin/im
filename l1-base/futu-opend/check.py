"""验证 OpenD 连通与登录态。只报告状态，不判断能不能用。"""
from futu_common import connect, check_login

ctx = connect()
try:
    qot, trd, raw = check_login(ctx)
    print("行情登录(qot_logined):", qot)
    print("交易登录(trd_logined):", trd)
    print("原始状态:", raw)
finally:
    ctx.close()
