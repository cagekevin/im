"use strict";
// 缠论事实卡 → 文本的纯模板渲染：无 DOM、无请求、无 state，只格式化 L2 返回的 card。
import { fmt, levelLabel } from "./ui.js";
function isMissing(v) {return v===null || v===undefined;}
function num(v,n=2) {return fmt(v,n);}
export function buildChanlunCopyText(card, levelLabels) {
  if (!card) return "";
  var lines = [];
  var meta = card.meta || {};
  var p2 = function (v) { return v === null || v === undefined ? "—" : Number(v).toFixed(2); };
  var trunc = function (o) { return o && o.truncated ? "（共 " + o.total + " 条，列最近 " + o.shown + " 条）" : ""; };
  var pathStats = function (b) {
    var parts = [];
    if (b.chg_pct !== null && b.chg_pct !== undefined) parts.push((b.chg_pct >= 0 ? "+" : "") + p2(b.chg_pct) + "%");
    if (b.bars !== null && b.bars !== undefined) parts.push(b.bars + "根");
    if (b.speed_pct_per_bar !== null && b.speed_pct_per_bar !== undefined) {
      parts.push("均速" + (b.speed_pct_per_bar >= 0 ? "+" : "") + p2(b.speed_pct_per_bar) + "%/根");
    }
    return parts.length ? " (" + parts.join("，") + ")" : "";
  };
  lines.push("== " + meta.symbol + " 缠论事实卡（纯事实，判定请自行给出）==");
  if (card.rs) {
    var r = card.rs, rsDate = r.rsAsOf ? String(r.rsAsOf).slice(0, 10) : "—";
    var segs = ["RS 相对强度（全市场百分位）: " + (isMissing(r.rs) ? "—" : r.rs)];
    if (r.rs1m !== null && r.rs1m !== undefined) segs.push("1月 " + r.rs1m);
    if (r.rs3m !== null && r.rs3m !== undefined) segs.push("3月 " + r.rs3m);
    if (r.rs12m !== null && r.rs12m !== undefined) segs.push("12月 " + r.rs12m);
    segs.push("快照 " + rsDate);
    lines.push(segs.join(" · "));
    if (!isMissing(r.week52HighDist) || !isMissing(r.week52LowDist)) {
      var priceDate = r.week52AsOf ? String(r.week52AsOf).slice(0, 10) : "—";
      lines.push("  52周位置(本地 " + priceDate +
        "): 距最高收盘 " + (isMissing(r.week52HighDist) ? "—" : num(r.week52HighDist, 2) + "%") +
        "（0=最高，负值=低于最高）· 高于最低收盘 " +
        (isMissing(r.week52LowDist) ? "—" : num(r.week52LowDist, 2) + "%"));
    }
    if (!isMissing(r.marketCapUsd) || !isMissing(r.atr14Pct)) {
      var cap = r.marketCapUsd;
      var capTxt = isMissing(cap) ? "—"
        : (cap >= 1e12 ? num(cap / 1e12, 2) + "万亿美元"
           : (cap >= 1e8 ? num(cap / 1e8, 1) + "亿美元" : num(cap, 0) + "美元"));
      lines.push("  市值(RS快照 " + rsDate + ") " + capTxt +
        " · ATR14日均波幅 " + (isMissing(r.atr14Pct) ? "—" : num(r.atr14Pct, 2) + "%") +
        "（供 OCO 远端 Stop 留 1.5–2 倍）");
    }
  }
  lines.push("参考收盘 " + p2(meta.closeRef) + "；asOf " + (meta.asOfTs || "—") +
    (meta.tz ? " (tz " + meta.tz + ")" : "") +
    "；ATR14 " + (isMissing(meta.atr14Abs) ? "—" : p2(meta.atr14Abs)) +
    "；来源 facts 表；configHash " + (meta.configHash || "—") +
    "；引擎 " + (meta.engineVersion || "—") + "。");
  var mlevels = meta.levels || {};
  var dataIssues = [];
  Object.keys(card.timeframe_state || {}).forEach(function (lv) {
    var m = mlevels[lv] || {};
    var st = card.timeframe_state[lv] || {};
    if (m.error) dataIssues.push(levelLabel(levelLabels, lv) + " 缠论算不出");
    else if (st.status !== "ok") dataIssues.push(levelLabel(levelLabels, lv) + " 无K线");
    else if (m.staleVsDaily) dataIssues.push(levelLabel(levelLabels, lv) + " 落后日线(" +
      String((mlevels.daily || {}).asOfTs || "").slice(0, 10) + ")");
  });
  lines.push("数据完整性：" + (dataIssues.length ? dataIssues.join("；") : "各周期齐全，无落后"));

  // 1) 价位阶梯（按价格降序，距参考收盘的绝对差与百分比；默认展开 ±窗口内，远端折叠）
  var win = meta.ladderWindowPct;
  var ladder = card.anchor_price_map || [];
  var shownLadder = ladder.filter(function (a) { return a.in_window !== false; });
  var farCount = ladder.length - shownLadder.length;
  lines.push("");
  lines.push("【价位阶梯】按价格降序，距参考收盘 " + p2(meta.closeRef) + " 的绝对差/百分比" +
    (win ? "（±" + win + "% 内）" : "") + ":");
  shownLadder.forEach(function (a) {
    lines.push("  " + p2(a.price) + "  " +
      (a.dist_abs === null || a.dist_abs === undefined ? "" :
        (a.dist_abs >= 0 ? "+" : "") + p2(a.dist_abs) + " / " +
        (a.dist_pct >= 0 ? "+" : "") + p2(a.dist_pct) + "%") +
      "  [" + (a.sources || []).join("；") + "]");
  });
  if (farCount > 0) {
    lines.push("  （另有 " + farCount + " 个远端价位在 ±" + (win || "—") + "% 外，已折叠）");
  }

  // 2) 跨周期数值相等事实（精确相等，不造共振结论）
  var eq = card.cross_tf_equalities || {};
  lines.push("");
  lines.push("【跨周期数值相等】");
  (eq.identical_active_zs || []).forEach(function (z) {
    lines.push("  活跃中枢 [" + p2(z.zd) + ", " + p2(z.zg) + "] 数值相同: " + z.levels.join("、"));
  });
  (eq.shared_price_anchors || []).forEach(function (s) {
    lines.push("  价位 " + p2(s.price) + " 来源: " + (s.sources || []).join("；"));
  });
  if (!(eq.identical_active_zs || []).length && !(eq.shared_price_anchors || []).length) {
    lines.push("  无");
  }

  // 3) 各周期状态（笔路径 / 中枢 / 事件，均显式截断）
  var order = Object.keys(card.timeframe_state || {});
  order.forEach(function (lv) {
    var st = card.timeframe_state[lv];
    var m = (meta.levels || {})[lv] || {};
    lines.push("");
    lines.push("[" + (levelLabel(levelLabels, lv)) + "] " + m.bars + "根 · asOf " +
      (m.asOfTs || "—") + " · 收盘 " + p2(m.close) +
      (m.windowStart ? " · 起 " + m.windowStart : ""));
    if (m.error) { lines.push("  缠论算不出: " + m.error); return; }
    if (st.status !== "ok") { lines.push("  无K线"); return; }
    var c = st.counts || {};
    lines.push("  笔" + c.bis + " / 线段" + c.xds + " / 笔中枢" + c.bi_zss +
      " / 段中枢" + c.xd_zss);
    if (st.active_zs) {
      var az = st.active_zs;
      lines.push("  活跃笔中枢 [" + p2(az.zd) + ", " + p2(az.zg) + "] " +
        (az.done ? "完成" : "未完成") +
        (az.dd !== null && az.dd !== undefined ? " · DD " + p2(az.dd) : "") +
        (az.gg !== null && az.gg !== undefined ? " · GG " + p2(az.gg) : "") +
        (az.lines !== null && az.lines !== undefined ? " · 构成笔数 " + az.lines : "") +
        (az.zg_locked === true ? " · ZG已锁死" :
          (az.zg_locked === false && az.zg_cap !== null && az.zg_cap !== undefined
            ? " · ZG未锁死 · H1/H2较低值 " + p2(az.zg_cap) : "")) +
        (az.zd_locked === true ? " · ZD已锁死" :
          (az.zd_locked === false && az.zd_cap !== null && az.zd_cap !== undefined
            ? " · ZD未锁死 · L1/L2较高值 " + p2(az.zd_cap) : "")) +
        (az.box_atr !== null && az.box_atr !== undefined
          ? " · 箱宽 " + p2(az.box_atr) + "×ATR14" : "") +
        (st.close_zone ? " · 收盘位置 " + st.close_zone.enum +
          (st.close_zone.pos_in_zs_pct !== null && st.close_zone.pos_in_zs_pct !== undefined
            ? "(" + st.close_zone.pos_in_zs_pct + "%)" : "") +
          (st.close_zone.dist_to_zg_pct !== null && st.close_zone.dist_to_zg_pct !== undefined
            ? " · 距ZG " + (st.close_zone.dist_to_zg_pct >= 0 ? "+" : "") +
              st.close_zone.dist_to_zg_pct + "%" : "") : ""));
    }
    if (st.active_xd_zs) {
      var axd = st.active_xd_zs;
      lines.push("  活跃段中枢 [" + p2(axd.zd) + ", " + p2(axd.zg) + "] " +
        (axd.done ? "完成" : "未完成"));
    }
    var sk = st.strokes || { items: [] };
    lines.push("  笔路径" + trunc(sk) + ":");
    (sk.items || []).forEach(function (b) {
      lines.push("    " + (b.dir === "up" ? "↑" : "↓") + p2(b.from) + "->" + p2(b.to) + pathStats(b) +
        " (" + b.fromDate + "->" + b.toDate + ") " + (b.done ? "完成" : "未完成"));
    });
    var xdsk = st.xd_strokes || { items: [] };
    if ((xdsk.items || []).length) {
      lines.push("  段路径" + trunc(xdsk) + ":");
      (xdsk.items || []).forEach(function (b) {
        lines.push("    " + (b.dir === "up" ? "↑" : "↓") + p2(b.from) + "->" + p2(b.to) + pathStats(b) +
          " (" + b.fromDate + "->" + b.toDate + ") " + (b.done ? "完成" : "未完成"));
      });
    }
    var evText = function (o) {
      if (!o || !(o.items || []).length) return "无";
      return o.items.map(function (x) {
        var s = (x.date || "—") + " " + x.rule_tag + "@" + p2(x.price);
        if (x.is_done === false) s += " [未完成]";
        if (x.first_seen_ts) {
          s += " [首现 " + String(x.first_seen_ts).slice(0, 16) +
            " · 滞后 " + (x.lag_bars === null || x.lag_bars === undefined ? "?" : x.lag_bars) + "根" +
            " · 距今 " + (x.bars_ago === null || x.bars_ago === undefined ? "?" : x.bars_ago) + "根]";
        }
        if (x.ref_anchor && x.ref_anchor.length) {
          s += " [关联中枢 " + x.ref_anchor.map(function (r) {
            return "[" + p2(r.zd) + ", " + p2(r.zg) + "]";
          }).join("|") + "]";
        }
        if (x.evidence && x.evidence.length) {
          s += " [力度 " + x.evidence.map(function (e) {
            var line = function (o) {
              return o ? (o.end + "[" + o.min + "," + o.max + "]") : "";
            };
            var seg = function (tag, bars, rng, sum, up, down, dif, dea) {
              return tag + "(" +
                (bars !== null && bars !== undefined ? bars + "根," : "") +
                (rng !== null && rng !== undefined ? "振幅" + rng + "%," : "") +
                (sum !== null && sum !== undefined ? "MACD面积" + sum + "," : "") +
                (up !== null && up !== undefined ? "红柱" + up : "") +
                (down !== null && down !== undefined ? ",绿柱" + down : "") +
                (dif ? ",DIF" + line(dif) : "") +
                (dea ? ",DEA" + line(dea) : "") + ")";
            };
            return "bc=" + e.bc + " " +
              seg("当前段", e.curr_bars, e.curr_range_pct,
                e.curr_macd_hist_sum, e.curr_macd_hist_up_sum, e.curr_macd_hist_down_sum,
                e.curr_dif, e.curr_dea) +
              " vs " +
              seg("对比段", e.compare_bars, e.compare_range_pct,
                e.macd_hist_sum, e.macd_hist_up_sum, e.macd_hist_down_sum,
                e.dif, e.dea);
          }).join("|") + "]";
        }
        return s;
      }).join("；");
    };
    lines.push("  买卖点" + trunc(st.mmds) + ": " + evText(st.mmds));
    lines.push("  背驰" + trunc(st.bcs) + ": " + evText(st.bcs));
  });

  // 4) 增量事实清单（最后一根相对前一根的状态变更）
  var rd = card.recent_events_diff || {};
  var rdKeys = Object.keys(rd);
  if (rdKeys.length) {
    lines.push("");
    lines.push("【增量变更·最后一根相对前一根】");
    rdKeys.forEach(function (lv) {
      var d = rd[lv];
      if (!d || d.mode !== "replay") return;
      var a = (d.added || []).map(function (x) {
        return (x.rule_tag || "—") + "@" + String(x.anchor_ts || "—").slice(0, 16);
      });
      var r = (d.removed || []).map(function (x) {
        return (x.rule_tag || "—") + "@" + String(x.anchor_ts || "—").slice(0, 16);
      });
      var m = (d.mutated || []).map(function (x) {
        return String(x.from_ts || "—").slice(0, 16) + "->" + String(x.to_ts || "—").slice(0, 16);
      });
      lines.push("  " + (levelLabel(levelLabels, lv)) + ": added=" + (a.join(",") || "无") +
        "；removed=" + (r.join(",") || "无") +
        "；笔端点变更=" + (m.join(",") || "无"));
    });
  }
  return lines.join("\n");
}