"""变异检查：把实现故意改坏，确认对应测试会红。

为什么需要它：
测试可以写得很像样，却永远为真——比如"同一个函数调两次，比较两次结果"，
或者"断言 cash == capital - cost - realized"，而这恰好是 cash 的定义式。
那种测试只会让人误以为有保护，实际什么都没拦住。

判据只有一条：**把实现改坏，它红不红。** 不红 = 摆设。

跑法（在 l2-compute/ 下）：
    python3 tests/mutation_check.py

输出：
    ✅ 改坏之后测试变红 —— 这条测试真能发现问题
    ❌ 改坏之后仍然全绿 —— 这条测试是摆设，删掉或重写

它不属于日常回归（不走 unittest discover，名字不以 test_ 开头），
只在"新增一条关键测试之后"跑一遍，证明它不是摆设。
"""
import os
import shutil
import subprocess
import sys

L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = L2  # 测试从 l2-compute/ 跑
L3 = os.path.abspath(os.path.join(L2, "..", "l3-analysis", "trading_system"))

# (说明, 文件, 原文, 改成, 应该变红的测试)
CASES = [
    ("价格被重算成 fact.close（不跟判定价）",
     "executor.py",
     '"price": d.price, "qty": qty, "amount": params["positionSize"],',
     '"price": (f.close if f else d.price), "qty": qty, "amount": params["positionSize"],',
     "tests.test_events_api.TestHumanSameShapeAsRobot.test_price_comes_from_the_decision"),

    ("账本丢掉买入理由",
     "events.py",
     '"buyReason": op.get("reason"),',
     '"buyReason": None,',
     "tests.test_events_api.TestLedgerExplainsWhy.test_ledger_row_answers_why"),

    ("持仓丢掉买入理由",
     "events.py",
     '"buyReason": op.get("reason"),',
     '"buyReason": None,',
     "tests.test_events_api.TestLedgerExplainsWhy.test_position_row_answers_why_too"),

    ("lagMin 不回退（signalAt 与 lagMin 不同源）",
     "executor.py",
     '"lagMin": _lag_min(signal_at, b["observed_at"]),',
     '"lagMin": _lag_min(d.signalAt, b["observed_at"]),',
     "tests.test_events_api.TestLagIsExplained.test_signal_and_lag_use_the_same_value"),

    ("移出不在池的票不再拒绝（静默写成功）",
     "decide.py",
     '    return {"ok": False, "code": "not_in_pool",\n            "message": "该标的不在观察池，没有可移出的对象"}',
     '    return {"ok": True}',
     "tests.test_events_api.TestWatchRemove.test_not_in_pool_is_rejected_not_silently_written"),

    ("所有 already_open 都当 deduped（分不清同 Bar 与推进 Bar）",
     "decide.py",
     '        dup = _open_by_signal(symbol, level, d.signalAt or d.date, evs)\n        if dup:',
     '        dup = _open_by_signal(symbol, level, d.signalAt or d.date, evs)\n        if True:',
     "tests.test_events_api.TestDuplicateSubmit.test_new_bar_after_advance_is_already_open"),

    ("移出不检查原因（空原因也写）",
     "server/app.py",
     '    if not reason:\n        return _err(422, "schema_invalid",',
     '    if False:\n        return _err(422, "schema_invalid",',
     "tests.test_events_api.TestWatchRemove.test_reason_required"),

    ("写入口接受 price（开后门）",
     "server/app.py",
     '    if "price" in body:',
     '    if False and "price" in body:',
     "tests.test_events_api.TestNoBackdoor.test_price_in_body_is_rejected"),

    ("derive 丢掉持仓 fee（现金虚高）",
     "events.py",
     '"fee": v.get("fee") or 0,',
     '"fee": 0,',
     "tests.test_events_api.TestPositionCarriesBuyFee.test_derive_keeps_fee_on_position"),

    ("账户不算持仓佣金（openFee 恒 0）",
     "server/read_model.py",
     'open_fee = sum(p.get("fee") or 0 for p in positions)',
     "open_fee = 0",
     "tests.test_server.TestReadModelShape.test_account_adds_up"),

    ("概念成员行又内嵌整份 quote",
     "server/read_model.py",
     '    row["haveData"] = True\n    row.update({',
     '    row["haveData"] = True\n    row.update(q.to_dict())\n    row.update({',
     "tests.test_server.TestQuoteIsSingleSource"
     ".test_concept_member_row_references_brief_instead_of_copying_quote"),

    ("概念页又造第二个 ctx",
     "server/read_model.py",
     "    daily_payload = daily(date, ctx)",
     "    daily_payload = daily(date)",
     "tests.test_server.TestOneScreenOneRequest"
     ".test_overview_concept_uses_one_ctx_and_one_build"),

    ("概念页 daily 不再带 brief（成员行无处解析行情）",
     "server/read_model.py",
     '            "brief": [r for r in (daily_payload.get("brief") or [])\n'
     '                      if r.get("symbol") in member_set],',
     '            "brief": [],',
     "tests.test_server.TestConceptMembersUseDailyBrief"
     ".test_rows_are_state_only_and_brief_is_the_single_source"),
]


def run_test(name):
    r = subprocess.run([sys.executable, "-m", "unittest", name],
                       cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0


def main():
    ok = True
    for desc, rel, old, new, test in CASES:
        # 2026-12-05 两层迁移：server/* + executor.py → L3 trading_system/；
        # events.py/writer.py → L2 trading/；其余仍在 L2 根。
        if rel.startswith("server/") or rel in ("executor.py", "decide.py", "notify.py"):
            base = L3
        elif rel in ("events.py", "writer.py", "money.py", "concepts.py", "reset.py"):
            base = os.path.join(L3, "ledger")
        else:
            base = L2
        path = os.path.join(base, rel)
        bak = path + ".bak_mut"
        shutil.copy2(path, bak)
        try:
            src = open(path, encoding="utf-8").read()
            if src.count(old) != 1:
                print("!! 替换点不唯一/不存在：%s（命中 %d 次）"
                      % (rel, src.count(old)))
                ok = False
                continue
            open(path, "w", encoding="utf-8").write(src.replace(old, new))

            if run_test(test):
                print("❌ %-44s 测试没红 —— 摆设" % desc)
                ok = False
            else:
                print("✅ %-44s 红（%s）" % (desc, test.split(".")[-1]))
        finally:
            shutil.move(bak, path)

    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=ROOT, capture_output=True, text=True)
    print()
    print("恢复后全量：", "全绿 ✅" if r.returncode == 0
          else "仍红 ❌\n" + r.stderr[-1500:])
    return 0 if ok and r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
