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
    "；来源 facts 表；configHash " + (meta.configHash || "—") +
    "；引擎 " + (meta.engineVersion || "—") + "。");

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
      lines.push("    " + (b.dir === "up" ? "↑" : "↓") + p2(b.from) + "->" + p2(b.to) +
        " (" + b.fromDate + "->" + b.toDate + ") " + (b.done ? "完成" : "未完成"));
    });
    var xdsk = st.xd_strokes || { items: [] };
    if ((xdsk.items || []).length) {
      lines.push("  段路径" + trunc(xdsk) + ":");
      (xdsk.items || []).forEach(function (b) {
        lines.push("    " + (b.dir === "up" ? "↑" : "↓") + p2(b.from) + "->" + p2(b.to) +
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
  lines.push("【指标原理、数据边界与体检】以上缠论标注由逐根前缀实时计算，会随新 K 线重绘、事后补标或消失，" +
    "不是固定历史事实，也不能当成确定买卖信号。未完成笔/未锁死边界仅作动态参考，" +
    "已标「ZG已锁死/ZD已锁死」的区间视为静态主边界。");
  lines.push("机器分解只是「结合律/多义性」下的一种合法划分，并非唯一答案；美股大缺口可等价视为一段极强推动，" +
    "且易造成包含关系吞掉真实极值——有附图时须以真实 K 线核验并简述一次常见引擎异常（自引用中枢框、" +
    "跨断崖关联旧框、MACD 红绿柱极性异常、吞极值），不展开刷屏。");
  lines.push("数据边界（严禁脑补）：事实卡已在背驰力度证据中下发 MACD 黄白线（DIF/DEA）末端与区间数值，" +
    "可据此判断黄白线相对零轴的位置；未下发均线数值及 1m/5m K 线，" +
    "若缺失 RS/ATR14/成交量/半日市标记/net4% 或附图，仅在开头一次注明假设口径，不反复免责。");
  lines.push("");
  lines.push("【分析目标】回答第一句先用一句话给 " + meta.symbol + " 做总结（必须带上股票名称），" +
    "点明它当前处在什么状态、值不值得动；随后请以「缠论为主干、价格行为作辅助、ATR 与盈亏比作后置风控体检卡」的实战顺序作答，" +
    "核心讲清「结构怎么生长、当下值不值得动、值多少钱风险、不回调怎么办」。" +
    "必须按以下 4 步顺序输出，不得上来就堆砌横线价位与 R:R 表：");
  lines.push("1. 同源去重与缠论级别递归（主干）：");
  lines.push("   - 同源合并：合并走同一波路径的周期，避免把同一走势的多周期标签重复计数；");
  lines.push("   - 走势类型与三类背驰分级：严格区分「盘整」（单个中枢）与「趋势」（至少两个同向不重叠同级中枢），" +
    "并按标签权重区分 QS（趋势背驰，才具备转势潜质）/ PZ（盘整背驰，通常只回拉原中枢）/ BI（笔背驰，仅管一笔）；" +
    "同时核查背驰真伪（bc=true/false、MACD 面积与时间跨度是否对称），并提示强动能下「背了又背」失效风险。" +
    "背驰发生后须交代三种标准演化（回原中枢震荡、级别扩展、反向新趋势），不得把一次背驰直接等同于 V 反主升/主跌；");
  lines.push("   - 中枢状态、九笔升级与中阴阶段：重点结合「构成笔数」与 GG/DD 相对中轴 (ZG+ZD)/2 的偏移" +
    "评估震荡强弱；若构成笔数 ≥ 9，须提示中枢正在向更高一级别扩展/升级，不能再按小中枢对待。" +
    "若前一段趋势刚结束而新方向中枢未成形、信号反复拉锯，须定性为「中阴阶段」，禁用单边思维追涨杀跌；");
  lines.push("   - 买卖点层级、转化与完全分类：按安全边际与爆发力区分 1B/1S（左侧试错最轻）、2B/2S 与 L2B/L2S" +
    "（确认不破前极值较稳健）、3B/3S（脱离中枢爆发强）及 2B+3B 重合共振（通常最扎实）；" +
    "明确转化路径（如 1B 破新低转为背驰延伸、3B 跌回 ZG 内转中枢震荡/扩展），并围绕" +
    "「大级别离开与回归、中枢新生 vs 延伸/扩展、三买/三卖是否破坏」给出 2–3 条互斥演进分支。" +
    "二买/三买买的是「次级别回调走势完成 + 区间套确认」，而非提前在静态横线盲接；" +
    "若三买失效重回旧中枢，不得硬把交界口包装成好买点；");
  lines.push("   - 同级别分解与级别对应：锚定周线 / 日线 / 4h 的中枢突破、回踩确认与中枢迁移，" +
    "操作级别一经选定须贯彻始终（什么级别的买点只期待对应级别的目标空间，不拿 30m 买点硬套周线主升，" +
    "除非后续逐级生长升级）；仅当个股 RS 强势（如综合或 3月 ≥ 85 的主升领涨股）、确有必要更快上车防踏空时，" +
    "才可下沉至 30m/60m 找顺势次级别确认并注明其在大级别中的定位；");
  lines.push("   - 单独核查【小转大】可能性（双向适用，不限于高 RS 股）：当大级别尚无标准背驰（bc=false）" +
    "或处于加速延伸段时，不得直接判定“无背驰所以不能反转”，须列出小转大观察分支——" +
    "严禁仅凭单个 30m/60m 笔背驰（BI）盲目抄底摸顶；真小转大至少须满足" +
    "「次级别转折后反向力度直接破坏前一中枢或关键极值 + 回抽不出新低/新高（确认次级别 2B/2S 或 3B/3S）」。" +
    "顶部小转大优先用于高 RS 持仓防守/减仓警示，底部小转大在未完成大级别确认前仅作 0.25R–0.4R 轻仓试错；" +
    "防守位必须锁在触发它的 30m/60m 极值或破坏中枢边沿（close[1]），亏损严禁往 4h/daily 挪" +
    "（受最小 30m 周期限制，仅能观测 30m/60m→4h/daily 级小转大，盘中更小级别 V 反须结合附图核验）。");
  lines.push("2. 核心静态边界（3–4 道，注明缠论身份，不罗列杂碎价位）与【当下可执行度评级：A / B / C】" +
    "——必须三选一，不得把所有标的笼统写成“位置不好、再等等”：");
  lines.push("   - A 级（标准高赔率边界，可按 1.0R 计划执行）：现价距清晰边界 ≤ 0.5×ATR14，" +
    "结构确认到位且含滑点 T2 盈亏比 ≥ 2.0:1，方向与大盘/RS 不冲突；");
  lines.push("   - B 级（强势顺势 / 浅回踩试错，允许 0.3R–0.5R 小仓或分批）：领涨/主升结构" +
    "（如 RS 综合或 3月 ≥ 85、距 52 周高点较近或 FTD 后顺势回踩），或已走出上述确认结构的底部小转大，" +
    "即使含滑点 T2 盈亏比落在 1.3:1–1.9:1，也应明确标为“小仓可控试错”，并给出加仓确认条件；");
  lines.push("   - C 级（真观望 / 中轴噪点 / 中阴期，0R 空仓）：位于箱体中轴（约 30%–70% 分位）、" +
    "窄箱小于单日 ATR14、处于中阴阶段或九笔升级前混沌期、三买失效后的扩张交界口，或含滑点 T2 盈亏比 < 1.3:1。");
  lines.push("3. 交易摩擦校准（用于调整进法、止损宽度与仓位，而非一票否决）：");
  lines.push("   - 拥挤逆势/弱势修复边界：优先防假突破与扫损，等扫损收回或缩短持有期待；");
  lines.push("   - 强趋势/真领涨股顺势承接边界（如高 RS 股回踩刚突破的前高或周线 ZG）：" +
    "显眼位置常吸引机构承接，允许 B 级小仓参与，不可仅因“大家都能看到”就机械否定；");
  lines.push("   - 补答两句：① 若多数人已看到该买点，它是否已通过涨幅计价，哪条核心假设一旦证伪会引发踩踏？" +
    "② 【反踏空校核】若结论为观望或死等深回踩，须标明现价距最近可升格为 A/B 级的价位还有几个 ATR14；" +
    "若未来 5 个交易日不给回踩反而放量突破，明确写清是放弃认踏空还是切入哪套突破跟随预案。");
  lines.push("4. 后置风控核验与实战剧本（2–4 档，按赔率优先、大盘与 RS 概率加权排序）：");
  lines.push("   - 每档须写明：对应缠论分类与买卖点类型、逻辑级别、触发/证伪与转化条件、主防守、远端 OCO、" +
    "T1/T2 空间（须匹配逻辑级别）、名义与含滑点 R:R、打平胜率与建议仓位（R）；");
  lines.push("   - 防拥挤间距：相邻独立剧本的入场价（或前一剧本止损与下一入场）间距原则上 ≥ 1.0–1.5×ATR14；" +
    "若距离过近导致 1–2 个交易日内可能连续触发，必须合并或删掉偏弱/窄止损噪音档，" +
    "只留 2 个左右真正拉开空间的主剧本（纯日内小级别位须单标“仅日内参考，不计入波段主剧本”）；");
  lines.push("   - 冷却纪律：同一标的逻辑止损出局后执行冷却（同日或同根逻辑 K 线内不立刻接相邻剧本），" +
    "待次级别结构重新稳定后再评估；");
  lines.push("   - 保持独立判断：若用户追问某价位为何未纳入主剧本，须基于缠论结构与风险逻辑客观回答，" +
    "不得为迎合提问而临时改口、硬换大级别横线凑止损。");
  lines.push("");
  lines.push("【止损与赔率口径】风控铁律不变（与同级别分解一致）：");
  lines.push("- 按交易逻辑所属级别（非下单周期）定防守位，主规则 close[1] 越过防守位" +
    "（次根开盘离场），外侧另配 1.5–2.0×ATR14 远端 OCO 硬 Stop 防闪崩；" +
    "亏损时严禁把止损往大级别挪。");
  lines.push("- 滑点缓冲透明列示（例如 4h 约 0.25–0.35×ATR14，daily 约 0.50–0.60×ATR14），" +
    "同时并列「名义 R:R」与「含滑点估算 R:R」。");
  lines.push("- 区分 T1（第一确认/减仓位，检验有无呼吸空间）与 T2（波段主目标，用来核算主要盈亏比）；" +
    "高波动标的（ATR14 ≥ 7%）须提示用缩小仓位匹配宽止损，不要因单一贴脸小阻力或高波动就机械否决全部机会。");
  lines.push("- 入场价必须与触发方式一致：限价单才能按支撑/阻力位本身核算 R:R；" +
    "若触发要求“收线确认/收回某位”，必须按确认价（非极值价）核算，不得偷用更便宜的挂单价。");
  lines.push("- 禁止主观编造绝对胜率区间（如“约 50%–55%”），统一改写为含滑点 T2 对应的" +
    "「打平胜率 = 1/(1+R:R)」，再定性说明大盘环境（exposureScore / 广度 / 派发日）与个股 RS 是推高还是压低胜率。");
  lines.push("- 当 OCO 设于防守位外侧时，须一并写出从入场价到 OCO 的最坏风险倍数，" +
    "确认按建议仓位（0.3R–1.0R）核算不失控（名义止损宽度禁令与 B 级下沉例外见下方两段）。");
  lines.push("- 强势浅回调（B 级）T2 口径：当标的满足 RS ≥ 85 且处于前高/52 周高点附近、" +
    "上方无清晰大级别中枢压制时，前高（GG）仅作 T1（过关/减仓位），不得封死作 T2；" +
    "T2 改按 1.0× 前一段同级别推动幅度的等幅测算（或 入场价 + 3.0×ATR14）核算波段盈亏比。");
  lines.push("- 30m/60m 下沉滑点与紧凑止损例外：仅限 B 级高 RS 领涨股下沉至 30m/60m 找顺势浅回踩时，" +
    "滑点缓冲下调至 0.15–0.20×ATR14；若防守位锚定清晰的 30m/60m 锁死中枢边界或次级别 2B 极值，" +
    "允许名义止损放宽至 ≥ 0.35×ATR14 作为 B 级试错主剧本（非高 RS 股仍严格执行 ≥ 0.5×ATR14 禁令）。");
  return lines.join("\n");
}