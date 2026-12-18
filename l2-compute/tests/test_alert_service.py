"""PLAN-13 告警服务：数据驱动的信号推送器。

测的是会真实破坏系统的契约：求值口径（all/any、跨周期对齐）、
去重（同一时点只推一次、新时点可推、改配置重推）、开关、作用域、
不碰账本、通知文案。不测纯展示文案的排版。

用临时目录隔离 config/state，mock 掉 Telegram——测试绝不往真状态写假信号。
"""
import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

_L2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_L3 = os.path.abspath(os.path.join(_L2, "..", "l3-analysis", "trading_system"))
for _p in (_L2, _L3, os.path.join(_L3, "ledger"), os.path.join(_L3, "server")):
    sys.path.insert(0, _p)

import alert_service  # noqa: E402
import live_state  # noqa: E402
import paths_l3 as paths  # noqa: E402
import timeutil  # noqa: E402

# 冻结“现在”：本文件的夹具 asOf 是固定的 2026-12-10~12-17；真实时钟一过
# SEEN_DAYS(=7) 天，_hits_for 的 age 过滤就会把夹具当陈旧数据丢掉（2026-12-18 实测
# 20 条全挂）。这里是测契约，不是测日历——统一把 timeutil.now_iso 钉死在 12-16，
# 夹具就与真实时间解耦。
FROZEN_NOW_ISO = "2026-12-16T16:00:00-05:00"


def _row(ts, pos=1, cd=False, field=None, value=None):
    r = {"asOf": ts, "position": pos, "cdBuy": cd, "cdSell": False,
         "blueOverYellow": False, "close": 10.0, "chg": 0.0,
         "chg20": 0.0, "chg60": 0.0}
    if field is not None:
        r[field] = value
    return r


class AlertCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = os.path.join(self.tmp, "alerts.json")
        self.state = os.path.join(self.tmp, "state.json")
        self._cfg_p = mock.patch.object(paths, "alerts_config_path", return_value=self.cfg)
        self._state_p = mock.patch.object(paths, "alerts_state_path", return_value=self.state)
        self._now_p = mock.patch.object(timeutil, "now_iso", return_value=FROZEN_NOW_ISO)
        self._cfg_p.start()
        self._state_p.start()
        self._now_p.start()
        self.addCleanup(self._cfg_p.stop)
        self.addCleanup(self._state_p.stop)
        self.addCleanup(self._now_p.stop)

        live_state.clear()
        self.addCleanup(live_state.clear)
        self.sent = []   # 每次 send 调用存 (embeds, cfg)
        self._cfg_read = mock.patch.object(
            alert_service.notify_discord, "_read_config",
            return_value={"token": "x", "channelId": "1"}).start()
        self._send = mock.patch.object(
            alert_service.notify_discord, "send",
            side_effect=lambda embeds, cfg: self.sent.append(embeds) or (True, "ok")).start()
        # 纪律提示也走 _post 真发网络——测试必须 mock 掉，绝不往真频道发消息
        self._advice = mock.patch.object(
            alert_service.notify_discord, "push_advice",
            return_value={"skipped": "test"}).start()
        self.addCleanup(mock.patch.stopall)

    def sent_text(self):
        """把所有已发 embed 展平成一段文本，便于用子串断言。"""
        out = []
        for embeds in self.sent:
            for e in embeds:
                out.append(e.get("title", ""))
                out.append(e.get("description", ""))
                for f in e.get("fields", []):
                    out.append(f.get("name", ""))
                    out.append(f.get("value", ""))
        return "\n".join(out)

    def write_rules(self, rules):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"rules": rules}, f)
        os.utime(self.cfg, (1000, 1000))

    def enable(self):
        alert_service.set_enabled(True)

    def state_doc(self):
        with open(self.state, encoding="utf-8") as f:
            return json.load(f)

    def ctx(self, facts=None, rs=None):
        f = facts or {}
        c = mock.Mock()
        c.facts.side_effect = lambda lv, sym: list(f.get((lv, sym), []))
        c.rs_of.side_effect = lambda sym: (rs or {}).get(sym)
        # window() 的测试替身：从 facts 里取窗口内最新一根 cdBuy/cdSell 命中行。
        # 生产 owner 是 data_ctx.window()；这里只按它的语义喂数据，不复现 bars_per_5_days。
        def fake_window(level, symbol):
            rows = f.get((level, symbol), [])
            buy = next((r for r in reversed(rows) if r.get("cdBuy")), None)
            sell = next((r for r in reversed(rows) if r.get("cdSell")), None)
            return buy, sell
        c.window.side_effect = fake_window
        return c

    def rule(self, conds, name="R", match="all", **scope):
        r = {"name": name, "enabled": True, "match": match, "conditions": conds}
        r.update(scope)  # symbols=[...] 或 concept="..."
        return r

    def ctx_with_concepts(self, facts, concepts=None):
        """带概念成员表的 ctx（概念 scope 测试用，不用 Mock 自动造）。"""
        c = self.ctx(facts)
        c.members_by_concept.return_value = concepts or {}
        return c


class TestEvaluation(AlertCase):
    def test_window_uses_bars_per_day(self):
        """窗口 = 最近一个交易日 N 根：30m 取 13、4h 取 2（§十清单第 2 项）。

        盯 `_hits_for` 传给 `_window` 的 n——根数口径由 periods.bars_per_day
        推导（不是告警另存一张表），这条锁的就是"告警没有第二套根数表"。
        """
        self.enable()
        t = "2026-12-10T15:00:00-05:00"
        seen_n = []
        real_window = alert_service._window

        def spy(ctx, level, sym, n):
            seen_n.append((level, n))
            return real_window(ctx, level, sym, n)

        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True},
            {"level": "4h", "field": "position", "op": "==", "value": 2},
        ])])
        facts = {
            ("30m", "US.A"): [_row(t, cd=True)],
            ("4h", "US.A"): [_row(t, pos=2)],
        }
        with mock.patch.object(alert_service, "_window", side_effect=spy):
            alert_service.evaluate(self.ctx(facts), ["US.A"])
        self.assertIn(("30m", 13), seen_n, "30m 窗口应是 13 根")
        self.assertIn(("4h", 2), seen_n, "4h 窗口应是 2 根")

    def test_all_and_any(self):
        self.enable()
        now = timeutil.now_iso()
        rows = [_row(now, pos=2, cd=True)]
        self.write_rules([self.rule([
            {"level": "daily", "field": "position", "op": "==", "value": 2},
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True},
        ], name="both")])
        self.assertEqual(alert_service.evaluate(self.ctx({("daily", "US.A"): rows}), ["US.A"]), 1)
        self.assertEqual(len(self.sent), 1)

        # any：只满足一条也算
        self.sent = []
        self.write_rules([self.rule([
            {"level": "daily", "field": "position", "op": "==", "value": 2},
            {"level": "daily", "field": "cdBuy", "op": "==", "value": False},
        ], name="either", match="any")])
        self.assertEqual(alert_service.evaluate(self.ctx({("daily", "US.A"): rows}), ["US.A"]), 1)

    def test_cross_period_alignment_uses_shortest_as_axis(self):
        """4h 条件 + 30m 条件：以 30m 为轴，4h 取 ts<=t 最后一根。"""
        self.enable()
        t1 = "2026-12-10T09:30:00-05:00"
        t2 = "2026-12-10T10:00:00-05:00"
        facts = {
            ("30m", "US.A"): [_row(t1, pos=0), _row(t2, pos=0, cd=True)],
            ("4h", "US.A"): [_row("2026-12-10T09:00:00-05:00", pos=2)],
        }
        self.write_rules([self.rule([
            {"level": "4h", "field": "position", "op": "==", "value": 2},
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True},
        ])])
        out = alert_service.evaluate(self.ctx(facts), ["US.A"])
        self.assertEqual(out, 1, "30m 出 CD、4h 在蓝梯上 → 应命中")

    def test_multiple_hits_one_message_newest_first(self):
        """一个交易日多个时点命中：合并成一条消息，按 ts 倒序，全部列出。"""
        self.enable()
        old = "2026-12-10T09:30:00-05:00"
        new = "2026-12-10T10:00:00-05:00"
        facts = {("30m", "US.A"): [_row(old, cd=True), _row(new, cd=True)]}
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.A"]), 2)
        self.assertEqual(len(self.sent), 1, "多条命中合成一条消息（一个 embed）")
        self.assertLess(self.sent_text().index("12-10 10:00"),
                        self.sent_text().index("12-10 09:30"), "最新的排前面")
        self.assertIn("共 2 条", self.sent_text())

    def test_same_ts_deduped_new_ts_pushable(self):
        """同一时点重复求值不重推；下一根 Bar 有新 ts 可推。"""
        self.enable()
        t1 = "2026-12-10T09:30:00-05:00"
        t2 = "2026-12-10T10:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        c1 = self.ctx({("30m", "US.A"): [_row(t1, cd=True)]})
        self.assertEqual(alert_service.evaluate(c1, ["US.A"]), 1)
        # 同 ts 再来（position 从 1 抖到 2 再抖回，仍是同一根 Bar）
        c2 = self.ctx({("30m", "US.A"): [_row(t1, pos=2, cd=True)]})
        self.assertEqual(alert_service.evaluate(c2, ["US.A"]), 0, "同一时点不重推")
        # 新 ts
        c3 = self.ctx({("30m", "US.A"): [_row(t1), _row(t2, cd=True)]})
        self.assertEqual(alert_service.evaluate(c3, ["US.A"]), 1, "新时点可推")

    def test_config_mtime_change_repushes_once(self):
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        c = self.ctx({("30m", "US.A"): [_row(t, cd=True)]})
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 1)
        os.utime(self.cfg, (2000, 2000))
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 1, "改配置后允许重推一次")

    def test_master_switch_off_returns_zero(self):
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        self.assertEqual(alert_service.evaluate(
            self.ctx({("30m", "US.A"): [_row(t, cd=True)]}), ["US.A"]), 0)
        self.assertEqual(self.sent, [], "总开关关：不读规则、不取数、不推")

    def test_rule_enabled_false_skipped_but_keeps_its_seen(self):
        """单条 enabled=false：不推，但不许丢掉它已有的 seen（§六）。"""
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        r = self.rule([{"level": "30m", "field": "cdBuy", "op": "==", "value": True}])
        r["enabled"] = False
        self.write_rules([r])
        key = alert_service._dedup_key("R", "US.A", t, 1000)
        doc = {"version": 1, "enabled": True,
               "rules": {"R": {"seen": {key: True}, "configMtime": 1000}}}
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        self.assertEqual(alert_service.evaluate(
            self.ctx({("30m", "US.A"): [_row(t, cd=True)]}), ["US.A"]), 0)
        self.assertIn(key, self.state_doc()["rules"]["R"]["seen"],
                      "禁用一条规则不该清掉它的去重记录")

    def test_send_failure_does_not_throw_and_still_records_seen(self):
        """Telegram 发送失败：不抛、不影响其他规则、seen 照记（§七/§十一）。"""
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True}], name="A")])
        self._send.side_effect = lambda text, cfg: (False, "HTTP 429")
        c = self.ctx({("daily", "US.A"): [_row(t, cd=True)]})
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 1,
                         "发送失败不影响命中计数")
        self.assertTrue(self.state_doc()["rules"]["A"]["seen"], "发送失败也要记 seen")
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 0, "失败后不补推")

    def test_state_survives_reload(self):
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        c = self.ctx({("30m", "US.A"): [_row(t, cd=True)]})
        alert_service.evaluate(c, ["US.A"])
        doc = self.state_doc()
        self.assertTrue(doc["enabled"])
        self.assertTrue(doc["rules"]["R"]["seen"], "seen 要落盘，重启读回")
        self.assertEqual(doc["rules"]["R"]["configMtime"], 1000)
        # 重建状态读取路径（模拟重启）后仍不重推
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 0)

    def test_seen_pruned_after_seven_days(self):
        """超过 7 天的 seen 要清掉——否则状态文件无限长大（§五）。"""
        self.enable()
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True}])])
        old = "2026-01-01T10:00:00-05:00"
        key = alert_service._dedup_key("R", "US.A", old, 1000)
        doc = {"version": 1, "enabled": True,
               "rules": {"R": {"seen": {key: True}, "configMtime": 1000}}}
        with open(self.state, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        # 用一条今天不命中的规则触发一轮写入（seen 仍会被 prune）
        c = self.ctx({("daily", "US.A"): [_row(timeutil.now_iso(), cd=False)]})
        alert_service.evaluate(c, ["US.A"])
        self.assertNotIn(key, self.state_doc()["rules"]["R"]["seen"],
                         "7 天前的 seen 必须清掉")

    def test_no_telegram_config_still_records_seen(self):
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        self._cfg_read.return_value = None
        c = self.ctx({("30m", "US.A"): [_row(t, cd=True)]})
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 1, "命中数照记")
        self.assertEqual(self.sent, [], "缺配置跳过发送")
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 0, "没发出去也算 seen，不补推")

    def test_stale_bar_older_than_seen_days_not_pushed(self):
        """陈旧 Bar（距 now 超过 SEEN_DAYS 的 7 天）不得推——age 过滤是契约。

        冻结时钟下这条才可重复：旧夹具是 12-01（距冻结 now 15 天），必须 0 命中。
        """
        self.enable()
        old = "2026-12-01T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        c = self.ctx({("30m", "US.A"): [_row(old, cd=True)]})
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 0)
        self.assertEqual(self.sent, [], "陈旧信号不推")


class TestScope(AlertCase):
    """PLAN-24：scope 只缩小范围、不扩大数据源；三种写法 + 单票多周期共振。"""

    def test_symbols_scope_only_matches_named_stocks(self):
        self.enable()
        t = "2026-12-10T15:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "4h", "field": "position", "op": "==", "value": 2}],
            name="CLSK4h", symbols=["US.CLSK"])])
        facts = {("4h", "US.CLSK"): [_row(t, pos=2)],
                 ("4h", "US.MARA"): [_row(t, pos=2)]}
        # 出口给两只票，但 scope 只要 CLSK
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK", "US.MARA"]), 1)
        self.assertIn("US.CLSK", self.sent_text())
        self.assertNotIn("US.MARA", self.sent_text(), "scope 外的票不该推")

    def test_concept_scope_uses_member_list(self):
        self.enable()
        t = "2026-12-10T15:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "4h", "field": "position", "op": "==", "value": 2}],
            name="币系", concept="比特币")])
        facts = {("4h", "US.CLSK"): [_row(t, pos=2)],
                 ("4h", "US.MARA"): [_row(t, pos=2)],
                 ("4h", "US.SPY"): [_row(t, pos=2)]}
        ctx = self.ctx_with_concepts(facts, {"比特币": ["US.CLSK", "US.MARA"]})
        self.assertEqual(alert_service.evaluate(ctx, ["US.CLSK", "US.MARA", "US.SPY"]), 2)
        self.assertIn("US.CLSK", self.sent_text())
        self.assertIn("US.MARA", self.sent_text())
        self.assertNotIn("US.SPY", self.sent_text(), "概念外的票不推")

    def test_scope_intersects_with_exit_symbols(self):
        """scope 只缩小范围：出口没给的票，写在 scope 里也不推（不扩大数据源）。"""
        self.enable()
        t = "2026-12-10T15:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "4h", "field": "position", "op": "==", "value": 2}],
            name="双票", symbols=["US.CLSK", "US.MARA"])])
        facts = {("4h", "US.CLSK"): [_row(t, pos=2)],
                 ("4h", "US.MARA"): [_row(t, pos=2)]}
        # 出口只给 CLSK：MARA 虽有数据且写在 scope 里，但不在出口范围内
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 1)
        self.assertIn("US.CLSK", self.sent_text())
        self.assertNotIn("US.MARA", self.sent_text(), "出口没给的票不推")

    def test_single_stock_multi_period_cd_resonance(self):
        """单票多周期共振：4h+30m 同一时点都出 CD 才命中（现有跨周期对齐）。"""
        self.enable()
        t = "2026-12-10T10:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "4h", "field": "cdBuy", "op": "==", "value": True},
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}],
            name="CLSK共振", symbols=["US.CLSK"])])
        # 两个周期同一时点出 CD
        facts = {("4h", "US.CLSK"): [_row(t, cd=True)],
                 ("30m", "US.CLSK"): [_row(t, cd=True)]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 1)
        self.assertIn("CLSK共振", self.sent_text())

    def test_multi_period_requires_all_levels_hit(self):
        """只一个周期出 CD、另一个没出 → 不命中（match=all）。"""
        self.enable()
        t = "2026-12-10T10:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "4h", "field": "cdBuy", "op": "==", "value": True},
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}],
            name="CLSK共振", symbols=["US.CLSK"])])
        facts = {("4h", "US.CLSK"): [_row(t, cd=True)],
                 ("30m", "US.CLSK"): [_row(t, cd=False)]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 0)

    def test_field_derived_from_fact_includes_new_metrics(self):
        """PLAN-24 §2.4：field 白名单从 Fact 派生，L2 新指标自动可用。"""
        import l2_out
        # distHigh 是 Fact 里已有、旧硬编码白名单里没有的字段
        self.assertIn("distHigh", alert_service.FIELDS)
        self.assertIn("pct250", alert_service.FIELDS)
        self.assertNotIn("asOf", alert_service.FIELDS, "元数据不是信号字段")
        self.assertNotIn("bars", alert_service.FIELDS)

    def test_uncomputable_field_is_no_signal(self):
        """PLAN-25：字段算不出（行里没这个字段）= 没有信号，不报错。"""
        self.enable()
        t = "2026-12-10T15:00:00-05:00"
        self.write_rules([self.rule([
            {"level": "daily", "field": "pct250", "op": ">", "value": 80}],
            name="高分位")])
        # 行里没有 pct250（前提不足没算）→ 条件不成立 → 不推
        row = _row(t)  # 默认字段里没有 pct250
        self.assertEqual(alert_service.evaluate(
            self.ctx({("daily", "US.A"): [row]}), ["US.A"]), 0)


class TestEventAndWindow(AlertCase):
    """PLAN-24 阶段二：cross_up 当天事件、5day 窗口 CD、多票累计共振。"""

    def _bar(self, ts, close, upper=10.0, lower=9.0, cd=False):
        return {"asOf": ts, "close": close, "blueUpper": upper, "blueLower": lower,
                "cdBuy": cd, "cdSell": False, "position": 1,
                "blueOverYellow": False, "chg": 0.0, "chg20": 0.0, "chg60": 0.0}

    def test_cross_up_today_fires(self):
        """今天从下方穿出上沿 → 命中（event=cross_up，当天事件）。"""
        self.enable()
        self.write_rules([{"name": "穿蓝梯", "enabled": True, "symbols": ["US.CLSK"],
                           "window": "day", "match": "all",
                           "conditions": [{"level": "4h", "event": "cross_up"}]}])
        facts = {("4h", "US.CLSK"): [
            self._bar("2026-12-10T12:00:00-05:00", 9.5),   # 昨收 < 上沿
            self._bar("2026-12-10T16:00:00-05:00", 10.5),  # 今收 > 上沿 → 穿出
        ]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 1)
        self.assertIn("穿出蓝梯上沿", self.sent_text())

    def test_cross_up_only_above_no_fire(self):
        """一直在上沿上方（没穿的动作）→ 不命中——这是事件不是状态。"""
        self.enable()
        self.write_rules([{"name": "穿蓝梯", "enabled": True, "symbols": ["US.CLSK"],
                           "window": "day", "match": "all",
                           "conditions": [{"level": "4h", "event": "cross_up"}]}])
        facts = {("4h", "US.CLSK"): [
            self._bar("2026-12-10T12:00:00-05:00", 11.0),  # 昨已在上方
            self._bar("2026-12-10T16:00:00-05:00", 11.5),  # 今仍在上方，没穿
        ]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 0)

    def test_5day_window_cd_hit(self):
        """5day 窗口：CD 出现在窗口内任一根 → 命中（状态口径，同 ctx.window_hits）。"""
        self.enable()
        self.write_rules([{"name": "5日CD", "enabled": True, "symbols": ["US.CLSK"],
                           "window": "5day", "match": "all",
                           "conditions": [{"level": "30m", "field": "cdBuy",
                                           "op": "==", "value": True}]}])
        # 最后一根没 CD，但窗口前面某根有 → 5day 命中。
        # asOf 用相对 now 的日期：写死日期会随真实时间流逝越过 SEEN_DAYS 被 prune，
        # 测试就与时间相关、必然腐坏（2026-12-16 实测踩到）。
        now = timeutil.parse(timeutil.now_iso())
        yesterday = (now - datetime.timedelta(days=1)).isoformat()
        facts = {("30m", "US.CLSK"): [
            self._bar(yesterday, 10.0, cd=True),
            self._bar(timeutil.now_iso(), 10.0, cd=False),
        ]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 1)

    def test_group_incremental_3_then_4(self):
        """多票共振：第 3 只达阈值推一次，第 4 只再推一次（用户明确）。"""
        self.enable()
        self.write_rules([{"name": "共振", "enabled": True,
                           "concept": "比特币", "window": "5day",
                           "group": {"min": 3}, "match": "all",
                           "conditions": [{"level": "30m", "field": "cdBuy",
                                           "op": "==", "value": True}]}])
        syms = ["US.MAIA", "US.CLSK", "US.MARA", "US.RIOT"]
        concepts = {"比特币": syms}
        def facts_for(hit):
            return {("30m", s): [self._bar("2026-12-10T10:00:00-05:00", 10.0,
                                            cd=(s in hit))] for s in syms}
        ctx = self.ctx_with_concepts(facts_for({"US.MAIA"}), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 0, "1 只不推")
        ctx = self.ctx_with_concepts(facts_for({"US.MAIA", "US.CLSK"}), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 0, "2 只不推")
        ctx = self.ctx_with_concepts(facts_for({"US.MAIA", "US.CLSK", "US.MARA"}), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 1, "3 只推一次")
        self.assertIn("3 只共振", self.sent_text())
        ctx = self.ctx_with_concepts(facts_for(set(syms)), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 1, "4 只再推一次")
        self.assertIn("4 只共振", self.sent_text())

    def test_group_same_set_not_repushed(self):
        """集合缩小再涨回同一组 → 不重推（去重锚定集合，不是时间）。"""
        self.enable()
        self.write_rules([{"name": "共振", "enabled": True,
                           "concept": "比特币", "window": "5day",
                           "group": {"min": 2}, "match": "all",
                           "conditions": [{"level": "30m", "field": "cdBuy",
                                           "op": "==", "value": True}]}])
        syms = ["US.A", "US.B", "US.C"]
        concepts = {"比特币": syms}
        def facts_for(hit):
            return {("30m", s): [self._bar("2026-12-10T10:00:00-05:00", 10.0,
                                            cd=(s in hit))] for s in syms}
        ctx = self.ctx_with_concepts(facts_for({"US.A", "US.B"}), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 1, "2 只推")
        # 集合缩到 1（不推），再回到 {A,B}：同一集合，不重推
        ctx = self.ctx_with_concepts(facts_for({"US.A"}), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 0, "缩到 1 不推")
        ctx = self.ctx_with_concepts(facts_for({"US.A", "US.B"}), concepts)
        self.assertEqual(alert_service.evaluate(ctx, syms), 0, "回到同一集合不重推")


class TestDayWindow(AlertCase):
    """有限交易日观察窗：startDate 起前 N 个交易日，逐日判一次。"""

    def rule_days(self, days=5, start="2026-12-14", **extra):
        r = {"name": "NFLX观察", "enabled": True, "symbols": ["US.NFLX"],
             "window": "day", "days": days, "startDate": start, "match": "all",
             "conditions": [{"level": "daily", "field": "position", "op": "==", "value": 2}]}
        r.update(extra)
        return r

    def bars(self, *day_pos):
        """(日期, position) → 日线行，每天一根 16:00 ET。"""
        return [{"asOf": "2026-12-%02dT16:00:00-05:00" % d, "position": p,
                 "cdBuy": False, "cdSell": False, "blueOverYellow": False,
                 "close": 10.0, "chg": 0.0, "chg20": 0.0, "chg60": 0.0}
                for d, p in day_pos]

    def test_each_day_in_window_pushes_once(self):
        """在蓝梯的每天都推一次；同一天重复求值不重推。"""
        self.enable()
        self.write_rules([self.rule_days()])
        facts = {("daily", "US.NFLX"): self.bars((14, 2), (15, 2), (16, 2))}
        c1 = self.ctx(facts)
        self.assertEqual(alert_service.evaluate(c1, ["US.NFLX"]), 3)
        self.assertEqual(len(self.sent), 1, "三天命中合一条消息，不逐条刷屏")
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.NFLX"]), 0,
                         "同一天重复求值不重推")

    def test_not_in_ladder_that_day_no_push(self):
        """某天不在蓝梯 → 那天不推；后面在的那天照推，不中断观察。"""
        self.enable()
        self.write_rules([self.rule_days()])
        facts = {("daily", "US.NFLX"): self.bars((14, 2), (15, 1), (16, 2))}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.NFLX"]), 2)
        self.assertNotIn("12-15 16:00", self.sent_text(), "不在的那天不推")
        self.assertIn("12-16 16:00", self.sent_text())

    def test_window_stops_after_n_trading_days(self):
        """第 N+1 个交易日不再评估——观察自动结束。"""
        self.enable()
        self.write_rules([self.rule_days(days=2)])
        facts = {("daily", "US.NFLX"): self.bars((14, 2), (15, 2), (16, 2), (17, 2))}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.NFLX"]), 2,
                         "只观察前 2 个交易日")
        self.assertNotIn("12-16", self.sent_text())

    def test_start_date_filters_earlier_days(self):
        """startDate 之前的 Bar 不算观察窗内。"""
        self.enable()
        self.write_rules([self.rule_days(start="2026-12-15", days=2)])
        facts = {("daily", "US.NFLX"): self.bars((12, 2), (13, 2), (15, 2), (16, 2))}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.NFLX"]), 2)
        self.assertNotIn("12-12", self.sent_text())
        self.assertNotIn("12-13", self.sent_text())

    def test_invalid_days_rule_skipped(self):
        """days 与 startDate 必须成对；互斥 window；条件只能 daily。"""
        self.enable()
        bad = [
            {"startDate": None},                           # 缺 startDate
            {"days": None},                                # 缺 days
            {"days": 0, "startDate": "2026-12-14"},
            {"days": 5, "startDate": "2026-12-14", "window": "5day"},
            {"days": 5, "startDate": "not-a-date"},
        ]
        for extra in bad:
            with self.subTest(extra=extra):
                self.write_rules([self.rule_days(**extra)])
                facts = {("daily", "US.NFLX"): self.bars((14, 2))}
                self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.NFLX"]), 0)

        # 非 daily 条件不合法
        r = self.rule_days()
        r["conditions"] = [{"level": "30m", "field": "position", "op": "==", "value": 2}]
        self.write_rules([r])
        self.assertEqual(alert_service.evaluate(
            self.ctx({("daily", "US.NFLX"): self.bars((14, 2))}), ["US.NFLX"]), 0)


class TestLiveAndMessage(AlertCase):
    def test_live_bar_merged_and_marked_preview(self):
        """live 未收盘那根用 time_key→美东 ISO 并进窗口，文案标"盘中预览"。"""
        self.enable()
        t = "2026-12-10T10:00:00-05:00"  # 美东
        # app.py 写的是 UTC 毫秒 time_key；bar_as_of 转回美东 ISO
        import datetime
        ms = int(datetime.datetime.fromisoformat(t).timestamp() * 1000)
        fact = mock.Mock()
        fact.asOf = "2026-12-10T15:00:00Z"  # 被换成 fetched_at 的样子
        from l2_out import Fact
        real = Fact(symbol="US.A", level="30m", asOf=fact.asOf, close=10.0,
                    open=9.0, high=11.0, low=8.0, blueUpper=12.0, blueLower=9.0,
                    blueMid=10.5, yellowUpper=13.0, yellowLower=8.5,
                    yellowMid=10.75, position=0, blueOverYellow=False, bars=90,
                    cdBuy=True, cdSell=False, chg=0.0, chg20=0.0, chg60=0.0,
                    distHigh=0.0, pct250=50.0, distBlueUpper=0.0)
        live_state.set_snapshot({("US.A", "30m"): {
            "raw": {ms: {"time_key": ms, "close": 10.0}},
            "fact": real, "fetched_at": "2026-12-10T15:00:00Z"}})

        self.write_rules([self.rule([
            {"level": "30m", "field": "cdBuy", "op": "==", "value": True}])])
        c = self.ctx({("30m", "US.A"): []})  # REST 没有这根
        self.assertEqual(alert_service.evaluate(c, ["US.A"]), 1)
        self.assertIn("盘中预览", self.sent_text())
        self.assertIn("12-10 10:00 ET", self.sent_text(),
                      "时点应是 bar 的 time_key 转出的美东时刻，不是 fetched_at")

    def test_rs_missing_shows_dash_and_is_not_a_condition(self):
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True}])])
        c = self.ctx({("daily", "US.A"): [_row(t, cd=True)]}, rs={})
        alert_service.evaluate(c, ["US.A"])
        self.assertIn("RS —", self.sent_text(), "没有 RS 写 —，不填 0")
        c.rs_of.assert_called_with("US.A")

    def test_message_uses_plain_words_and_only_shows_matched_condition(self):
        """文案说人话；any 规则只列真正命中的那条，不把未成立的也列上去。"""
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        # any：cdBuy 命中，position==2 不成立（实际是 0）
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True},
            {"level": "daily", "field": "position", "op": "==", "value": 2},
        ], name="日线CD或站上", match="any")])
        c = self.ctx({("daily", "US.A"): [_row(t, pos=0, cd=True)]})
        alert_service.evaluate(c, ["US.A"])
        msg = self.sent_text()
        self.assertIn("触发 CD 买信号", msg, "条件要翻成人话")
        self.assertNotIn("站上蓝梯", msg, "any 规则里没命中的条件不该列出来")
        self.assertNotIn("cdBuy==true", msg, "不该出现规则表达式原文")

    def test_embeds_pack_many_hits_and_lose_none(self):
        """按 description 容量打包：一个塞多条，超了才另开；每条命中都在、不丢。"""
        hits = []
        for i in range(60):
            hits.append(("规则%d" % i, "US.S%d" % i,
                         "2026-12-10T%02d:00:00-05:00" % (9 + i // 60),
                         ["4h 站上蓝梯", "30m 触发 CD 买信号"],
                         False, 50, None))
        embeds = alert_service._embeds(hits)
        # 60 条短命中一个 embed 装得下；用长文案迫使分页，同时验证不丢
        self.assertGreaterEqual(len(embeds), 1)
        joined = " ".join(e["description"] for e in embeds)
        for i in range(60):
            self.assertIn("US.S%d" % i, joined, "第 %d 条命中不能丢" % i)
        self.assertIn("共 60 条", embeds[0]["title"])
        for e in embeds:
            self.assertLessEqual(len(e["description"]), alert_service.MAX_DESC,
                                 "每个 embed 的 description 在 Discord 上限内")

    def test_embeds_page_when_description_exceeds_limit(self):
        """description 超 6000 时分页，标题标页码，不丢命中。"""
        long_text = "很长的人话条件" * 130  # 单条 description 约 1000+ 字
        hits = [("规则%d" % i, "US.S%d" % i, "2026-12-10T10:00:00-05:00",
                 [long_text], False, 50, None) for i in range(12)]
        embeds = alert_service._embeds(hits)
        self.assertGreater(len(embeds), 1, "超长文案应分成多个 embed")
        self.assertIn("第 1/", embeds[0]["title"], "多 embed 时标题标页码")
        joined = " ".join(e["description"] for e in embeds)
        for i in range(12):
            self.assertIn("US.S%d" % i, joined, "第 %d 条命中不能丢" % i)

    def test_why_brief_is_shown_in_card(self):
        """用户关注原因（brief）推送时带出来；原话/日期留档不推。"""
        self.enable()
        t = "2026-12-10T15:00:00-05:00"
        self.write_rules([{
            "name": "CLSK穿蓝梯", "enabled": True, "symbols": ["US.CLSK"],
            "window": "day",
            "conditions": [{"level": "4h", "event": "cross_up"}],
            "why": {"notedAt": "2026-12-12",
                    "quote": "它已经连续半年4小时从来都没有突破过",
                    "brief": "4h 半年未突破，盯首次穿蓝梯上沿"},
        }])
        def bar(ts, close):
            return {"asOf": ts, "close": close, "blueUpper": 10.0, "blueLower": 9.0,
                    "cdBuy": False, "cdSell": False, "position": 1,
                    "blueOverYellow": False, "chg": 0.0, "chg20": 0.0, "chg60": 0.0}
        facts = {("4h", "US.CLSK"): [
            bar("2026-12-10T12:00:00-05:00", 9.5),
            bar(t, 10.5),
        ]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.CLSK"]), 1)
        msg = self.sent_text()
        self.assertIn("关注原因：4h 半年未突破，盯首次穿蓝梯上沿", msg)
        self.assertNotIn("连续半年4小时", msg, "原话留档，不推给用户")

    def test_single_embed_has_no_page_label(self):
        """没超限时一个 embed，标题不带页码——不制造噪音。"""
        hits = [("R", "US.A", "2026-12-10T09:30:00-05:00",
                 ["4h 站上蓝梯"], False, None, None)]
        embeds = alert_service._embeds(hits)
        self.assertEqual(len(embeds), 1)
        self.assertNotIn("第 1/", embeds[0]["title"])

    def test_message_has_no_trade_advice(self):
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True}])])
        alert_service.evaluate(self.ctx({("daily", "US.A"): [_row(t, cd=True)]}), ["US.A"])
        for word in ("开仓", "平仓", "买入建议", "卖出建议"):
            self.assertNotIn(word, self.sent_text())

    def test_scope_only_given_symbols(self):
        """作用域由调用方给：传谁算谁，不自己扫全清单。"""
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True}])])
        facts = {("daily", "US.A"): [_row(t, cd=True)],
                 ("daily", "US.B"): [_row(t, cd=True)]}
        self.assertEqual(alert_service.evaluate(self.ctx(facts), ["US.A"]), 1)
        self.assertIn("US.A", self.sent_text())
        self.assertNotIn("US.B", self.sent_text())


class TestCallSites(AlertCase):
    """两个数据出口把正确的范围传给 evaluate——推错票比不推更糟（§十清单第 10 项）。"""

    def test_live_exit_scope_is_starred_opend(self):
        """live 出口只推收藏且 useOpenD 的票，不是全清单。"""
        import app as server_app
        import dataclasses as dc
        from l2_out import Fact

        fact = Fact(symbol="US.STAR", level="daily", asOf="2026-12-10T16:00:00-05:00",
                    close=10.0, open=9.0, high=11.0, low=8.0,
                    blueUpper=12.0, blueLower=9.0, blueMid=10.5,
                    yellowUpper=13.0, yellowLower=8.5, yellowMid=10.75,
                    position=1, blueOverYellow=False, bars=370,
                    cdBuy=False, cdSell=False, chg=0.0,
                    chg20=0.0, chg60=0.0, distHigh=0.0, pct250=50.0,
                    distBlueUpper=0.0)
        import json as _json
        line = _json.dumps({"symbol": "US.STAR", "period": "daily",
                            "fetched_at": "2026-12-10T20:00:00Z",
                            "bars": [{"time_key": 1765396800000, "close": 10.0}]})

        class Proc:
            returncode = 0
            stdout = line
            stderr = ""

        seen = {}
        def fake_evaluate(ctx, symbols):
            seen["symbols"] = list(symbols)
            return 0

        with mock.patch.object(server_app, "_market_closed_reason", return_value=None), \
                mock.patch.object(server_app.read_model, "starred_opend",
                                  return_value=["US.STAR"]), \
                mock.patch.object(server_app, "_poll_periods", return_value=["daily"]), \
                mock.patch.object(server_app._subprocess, "run", return_value=Proc()), \
                mock.patch.object(server_app.scan, "scan_one", return_value=(fact, [], None)), \
                mock.patch.object(alert_service, "evaluate", side_effect=fake_evaluate):
            server_app._opend_kline_tick()

        self.assertEqual(seen.get("symbols"), ["US.STAR"],
                         "live 出口的 evaluate 只收 starred_opend() 的票")

    def test_rest_exit_scope_is_watchlist_union_positions(self):
        """REST 出口 = 清单全部 ∪ 持仓，持仓即使移出清单也要盯。"""
        import tick

        seen = {}
        def fake_evaluate(ctx, symbols):
            seen["symbols"] = list(symbols)
            return 0

        class IntentCtx:
            watch_symbols = ["US.WATCH"]
            state = {"positions": [{"symbol": "US.HELD"}, {"symbol": "US.WATCH"}]}
            def build(self):
                return {"decisions": [], "anomalies": [], "as_of": "x"}

        inst = IntentCtx()
        with mock.patch.object(tick.data_ctx, "RoundContext", return_value=inst), \
                mock.patch.object(tick.periods, "order", side_effect=lambda x: list(x)), \
                mock.patch.object(tick, "fetch", return_value={}), \
                mock.patch.object(tick.executor, "fill_facts", return_value=0), \
                mock.patch.object(tick.executor, "commit", return_value={}), \
                mock.patch.object(tick.store, "clear_cache"), \
                mock.patch.object(tick.notify, "generate", return_value=[]), \
                mock.patch.object(alert_service, "evaluate", side_effect=fake_evaluate):
            tick._round("manual", "2026-12-10T16:00:00-05:00", None)

        self.assertEqual(set(seen.get("symbols", [])), {"US.WATCH", "US.HELD"},
                         "REST 出口要传清单 ∪ 持仓")


class TestNotTouchLedger(AlertCase):
    def test_evaluate_does_not_write_events_or_facts(self):
        """告警只读——不碰账本、不写事实表。"""
        self.enable()
        t = "2026-12-10T09:30:00-05:00"
        self.write_rules([self.rule([
            {"level": "daily", "field": "cdBuy", "op": "==", "value": True}])])
        c = self.ctx({("daily", "US.A"): [_row(t, cd=True)]})
        before = list(c.facts("daily", "US.A"))
        alert_service.evaluate(c, ["US.A"])
        self.assertEqual(list(c.facts("daily", "US.A")), before, "事实没被改")


if __name__ == "__main__":
    unittest.main()
