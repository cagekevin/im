"""价格阈值告警填值工具：填票/价/方向/原因，生成一条合法规则追加到 alerts.json。

为什么存在（2026-12-13 用户定）：手填规则 JSON 时比较符方向、字段名、why 结构
容易填错。本脚本把结构字段全部填死，只留需要人判断的五个参数；方向自动推导
比较符，避免把"跌破"填成 ">"。

归属：告警域的 CLI 前端，不是新概念。规则格式/校验的 owner 是 alert_service.py，
本脚本只调它的 `_valid_rule`（不另写校验，否则两份规则必然分叉）；写盘走
atomic_json.write_json（唯一原子写实现），路径走 paths_l3（不自己拼）。

用法：
  python3 make_alert.py US.SPY 686.75 down \
      --quote "用户原话" --brief "精炼的一句原因"
  python3 make_alert.py US.SPY 722.21 up \
      --quote "用户原话" --brief "精炼的一句原因"

  direction: down=跌破(close < 价) / up=涨破(close > 价)，也收中文"跌破/涨破"。
  --quote 必填且原样留档（告警 SOP：原因必须来自用户原话，不许 agent 编）。
  --brief 必填，精炼后显示在推送卡片。
"""
import _boot_trading  # noqa: E402,F401  sys.path 只 here 设一次

import argparse  # noqa: E402
import sys  # noqa: E402

import alert_service  # noqa: E402  _valid_rule：规则校验的唯一 owner
import atomic_json  # noqa: E402  write_json：原子写唯一实现
import paths_l3 as paths  # noqa: E402
import timeutil  # noqa: E402  today：notedAt 用美东当天


# 方向 → (比较符, 中文词)。中文别名一并收，免得填错方向。
_DIRECTION = {
    "down": ("<", "跌破"),
    "up": (">", "涨破"),
    "跌破": ("<", "跌破"),
    "涨破": (">", "涨破"),
}


def build_rule(symbol, price, direction, quote, brief):
    """构造一条规则 dict。结构字段填死，比较符由方向推导。"""
    op, word = _DIRECTION[direction]
    return {
        "name": "%s 日线%s %s" % (symbol.split(".")[-1], word, price),
        "enabled": True,
        "symbols": [symbol],
        "window": "day",
        "match": "all",
        "conditions": [
            {"level": "daily", "field": "close", "op": op, "value": price}
        ],
        "why": {
            "notedAt": timeutil.today(),
            "quote": quote,
            "brief": brief,
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="价格阈值告警：填数值生成合法规则")
    ap.add_argument("symbol", help="标的代码，如 US.SPY")
    ap.add_argument("price", type=float, help="阈值价，如 686.75")
    ap.add_argument("direction", help="down/跌破=收破该价，up/涨破=收上该价")
    ap.add_argument("--quote", required=True, help="用户原话，原样留档")
    ap.add_argument("--brief", required=True, help="精炼后的一句话原因，推送显示")
    args = ap.parse_args(argv)

    if args.direction not in _DIRECTION:
        ap.error("direction 只能是 down/跌破 或 up/涨破，收到 %r" % args.direction)

    rule = build_rule(args.symbol, args.price, args.direction,
                      args.quote, args.brief)

    # 校验复用唯一 owner，非法规则一律不落盘。
    if alert_service._valid_rule(rule) is None:
        print("规则校验失败，未写入：%s" % rule["name"], file=sys.stderr)
        return 2

    path = paths.alerts_config_path()
    doc = atomic_json.read_json(path, default=None)
    if not isinstance(doc, dict) or not isinstance(doc.get("rules"), list):
        print("规则文件缺失或格式不对，未写入：%s" % path, file=sys.stderr)
        return 2

    # 同名去重：重复运行不追加，也不改已有规则。
    if any(isinstance(r, dict) and r.get("name") == rule["name"]
           for r in doc["rules"]):
        print("同名规则已存在，未重复写入：%s" % rule["name"], file=sys.stderr)
        return 1

    doc["rules"].append(rule)
    atomic_json.write_json(path, doc)
    op = _DIRECTION[args.direction][0]
    print("已写入：%s" % rule["name"])
    print("  条件：daily close %s %s" % (op, args.price))
    print("  文件：%s" % paths.rel(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
