"""L1 基础数据层统一入口：单主源 + 替补降级链。

策略：只用一个源出数。主源跑不通（异常/无记录/全缺口）才降级到下一个替补。
降级链读自 rules/数据源符号配置.md，不硬编码。

用法：
  python fetch.py --mode quote|realtime|kline [--save]
  python fetch.py --mode quote --source yahoo   # 手动指定源，跳过降级链

做三件事：抓数 → 统一格式 → 契约校验。可选落盘。不做任何信号判断。
"""
import sys
import os
import io
import contextlib
import argparse
from source_records import validate_lines, save_lines, load_fallback_chain
import tencent
import yahoo
import importlib.util

# 加载富途 REST 适配层（在 l1-base/futu-rest/ 下，读 REST 脚本已落盘的产物转统一格式）
_rest_adapter_path = os.path.join(os.path.dirname(__file__), "..", "futu-rest", "adapter.py")
_spec = importlib.util.spec_from_file_location("futu_rest_adapter", _rest_adapter_path)
_rest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rest)

# 加载富途 OpenD 适配层（实时快照转统一格式；需 OpenD 已启动登录）
_opend_dir = os.path.join(os.path.dirname(__file__), "..", "futu-opend")
_opend_spec = importlib.util.spec_from_file_location("futu_opend_adapter", os.path.join(_opend_dir, "adapter.py"))
_opend = importlib.util.module_from_spec(_opend_spec)
# futu-opend 的 adapter import futu_common，需要把该目录加入 sys.path
sys.path.insert(0, os.path.abspath(_opend_dir))
_opend_spec.loader.exec_module(_opend)
sys.path.remove(os.path.abspath(_opend_dir))


def _opend_quote():
    """OpenD 实时快照 → 统一格式（OpenD 的职责：实时行情）。"""
    _opend.snapshot()


def _rest_kline():
    """REST 只有历史 K线产物（无实时快照），所以 quote 模式也返回 kline 收盘。
    注意：REST 脚本需先单独跑过（node kline.mjs），凭据到位后才有产物。"""
    _rest.kline()


# 适配器注册表：源名 → 按模式抓数的函数。新增源在这里登记（这是注册表，不是判断逻辑）。
ADAPTERS = {
    "tencent": {"quote": tencent.realtime, "realtime": tencent.realtime, "kline": tencent.kline},
    "yahoo": {"quote": yahoo.quote, "realtime": yahoo.quote, "kline": yahoo.kline},
    "futu_opend": {"quote": _opend_quote, "realtime": _opend_quote},  # OpenD 抓实时
    "futu_rest": {"kline": _rest_kline},  # REST 只抓 K线；实时归 OpenD/Yahoo/腾讯
}


def capture(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn()
    return [x for x in buf.getvalue().split("\n") if x.strip()]


def main():
    ap = argparse.ArgumentParser(description="L1 基础数据层统一入口（单源+降级）")
    ap.add_argument("--mode", default="quote", choices=["quote", "realtime", "kline"])
    ap.add_argument("--source", default=None, help="手动指定源，跳过降级链")
    ap.add_argument("--save", action="store_true", help="落盘到 data/基础数据/")
    args = ap.parse_args()

    chain = [args.source] if args.source else load_fallback_chain(args.mode)
    chosen, lines = None, []

    for src in chain:
        entry = ADAPTERS.get(src)
        if entry is None:
            print("[L1降级] %s 未接入（缺依赖），跳过" % src, file=sys.stderr)
            continue
        fn = entry.get(args.mode)
        if fn is None:
            print("[L1降级] %s 不支持模式 %s，跳过" % (src, args.mode), file=sys.stderr)
            continue
        try:
            got = capture(fn)
        except Exception as e:
            print("[L1降级] %s 抓数失败: %s" % (src, e), file=sys.stderr)
            continue
        # 只有"真失败"才降级：0 条记录 = 源没给任何东西
        # 部分成功（有记录但有缺口）不降级——照实报缺口，够不够用是 L3 的判断
        if not got:
            print("[L1降级] %s 返回 0 条记录，降级" % src, file=sys.stderr)
            continue
        chosen, lines = src, got
        break

    if chosen is None:
        print("[L1] 所有源均不可用，无数据输出（不造假）", file=sys.stderr)
        return

    # 如实报告本次结果：拿到多少、缺多少、有什么问题——不判断"够不够用"
    recs, problems, gaps = validate_lines(lines, mode=args.mode)
    print("[L1] 源=%s 记录=%d 缺口=%d 契约问题=%d" % (chosen, recs, gaps, len(problems)), file=sys.stderr)
    for p in problems[:10]:
        print("[L1校验] " + p, file=sys.stderr)

    for line in lines:
        print(line)

    if args.save:
        path = save_lines(lines, chosen, args.mode)
        print("[L1落盘] " + path, file=sys.stderr)


if __name__ == "__main__":
    main()
