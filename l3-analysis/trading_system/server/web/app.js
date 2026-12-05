/* 蓝黄梯子 · 前端。
 *
 * 五条红线（Plan4 §七）：
 *   1 不直连行情源   2 不算 EMA/CD/额度   3 不判断"能不能开"
 *   4 不直接写文件   5 不用示例数据兜底
 *
 * 所以这里只有：fetch、拼 DOM、点链接。任何数字都来自 API 原样。
 */
(function () {
  "use strict";

  var view = document.getElementById("view");
  var meta = document.getElementById("meta");
  var banner = document.getElementById("banner");

  // 周期表**不写在这里**：由 /api/health 的 levels 下发（owner 是后端 /api/health）。
  // 原来这里硬编码一份，加一个周期要改 constants.py + app.js 两处并重启——
  // 架构 2.6 说"周期是数据频道，不是算法变体"，那就不能写进代码。
  var LEVELS = [];
  // 状态文案、六条纪律、周期表**全部来自后端**（owner：trading_system/config/*.json）。
  // 前端硬编码一份 = 同一套规则在文档、后端、前端各一份，改一处漏两处。
  var UI = { decisionAction: {}, position: {} };
  var DISCIPLINE = [];

  // ---------- 小工具 ----------
  function h(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  // 手机上表格翻成卡片时，data-th 就是卡片里的字段名
  function cellOf(label, cls, text) {
    var c = h("td", cls, text);
    c.setAttribute("data-th", label);
    return c;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function num(v, digits) {
    if (v === null || v === undefined || isNaN(v)) return "—";
    return Number(v).toFixed(digits === undefined ? 2 : digits);
  }
  function pct(v) {
    if (v === null || v === undefined || isNaN(v)) return "—";
    return (v > 0 ? "+" : "") + Number(v).toFixed(2) + "%";
  }
  function cls4(v) { return v > 0 ? "up" : (v < 0 ? "down" : "muted"); }
  // 位置文案来自 trading_system/config/ui.json（后端下发），不在这里写死"站上蓝梯"
  function posText(p) {
    return (UI.position || {})[String(p)] || "—";
  }
  function fmtTs(ts) {
    if (!ts) return "—";
    return ts.slice(5, 10) + " " + ts.slice(11, 16) + " ET";
  }
  function shortSym(s) { return String(s || "").replace(/^US\./, ""); }

  async function api(path) {
    var r = await fetch(path);
    var d = null;
    try { d = await r.json(); } catch (e) { d = null; }
    if (!r.ok) {
      var err = new Error((d && d.error && d.error.message) || ("HTTP " + r.status));
      err.payload = d;
      err.status = r.status;
      throw err;
    }
    return d;
  }

  // 写事件：只发命令，价与判定全由后端给。
  // 请求体只带 type/symbol/level（移出另带 reason）——带 price 会被 422。
  // 通用 POST。postEvent 是它的特例（固定打到 /api/events）。
  async function post(path, body) {
    var r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    });
    var d = null;
    try { d = await r.json(); } catch (e) { d = null; }
    if (!r.ok) {
      var err = new Error((d && d.error && d.error.message) || ("HTTP " + r.status));
      err.payload = d;
      err.status = r.status;
      throw err;
    }
    return d;
  }

  async function postEvent(body) {
    var r = await fetch("/api/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    var d = null;
    try { d = await r.json(); } catch (e) { d = null; }
    if (!r.ok) {
      var err = new Error((d && d.error && d.error.message) || ("HTTP " + r.status));
      err.payload = d;
      err.status = r.status;
      throw err;
    }
    return d;
  }

  // 一次性的结果提示。不弹 alert：alert 会打断、还不能复制。
  function flash(text, ok) {
    var old = document.getElementById("flash");
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var n = h("div", "flash " + (ok ? "ok" : "bad"), text);
    n.id = "flash";
    var main = document.getElementById("view");
    main.parentNode.insertBefore(n, main);
    setTimeout(function () {
      if (n.parentNode) n.parentNode.removeChild(n);
    }, ok ? 8000 : 12000);
  }

  // 共振级：算不出就说算不出，**不许用 1 兜底**（P7-f）
  function resonanceText(v) {
    if (v === null || v === undefined || v === "" || isNaN(v)) return "算不出";
    return Number(v) + " 级";
  }

  // 分钟 → 人话。账本上"滞后 1020"没人有感觉，"滞后 17 小时"才有。
  function lagText(min) {
    if (min === null || min === undefined || isNaN(min)) return "滞后未知";
    if (min < 60) return "滞后 " + Math.round(min) + " 分钟";
    if (min < 60 * 48) return "滞后 " + Math.round(min / 60) + " 小时";
    return "滞后 " + Math.round(min / 1440) + " 天";
  }

  // ---------- 账本行的三句人话（都只搬后端给的字段，不重算） ----------
  // 「为什么买」：原因 + CD 日（等了几天）+ 共振 + 概念
  function buyText(x) {
    var parts = [];
    if (x.buyReasonText) parts.push(String(x.buyReasonText).replace(/^开仓[:：]/, ""));
    if (x.cdDate) {
      var waited = (x.watchDays === null || x.watchDays === undefined)
        ? "" : "（CD 后第 " + x.watchDays + " 天）";
      parts.push("CD " + String(x.cdDate).slice(5) + waited);
    }
    if (x.resonance) parts.push("共振 " + x.resonance + " 级");
    if (x.concept) parts.push(x.concept);
    return parts.join(" · ") || "—";
  }

  // 「信号 → 成交」：三个时间缺一不可（PRD 4.4），否则分不清策略差还是数据慢
  function flowText(x) {
    var a = x.signalAt ? fmtTs(x.signalAt) : "—";
    var b = x.filledAt ? fmtTs(x.filledAt) : "—";
    return a + " → " + b + " · " + lagText(x.lagMin);
  }

  // 「谁写的」：机器人的哪一轮 tick，还是人在页面上点的
  function srcText(x) {
    var who = x.source === "user" ? "手点"
      : (x.source === "auto" ? "机器人" : (x.source || "—"));
    var run = String(x.runId || "");
    var p = run.split("-");            // run-20261204-160500
    if (p.length >= 3 && p[2].length >= 4) {
      return who + " · " + p[2].slice(0, 2) + ":" + p[2].slice(2, 4);
    }
    return who;
  }

  // 买入成本：金额 + 佣金分开写，别让人以为 10000 是全部花掉的
  function costText(x) {
    var amt = (x.amount === null || x.amount === undefined) ? null : money(x.amount);
    var fee = x.buyFee;
    if (amt === null && !fee) return "—";
    if (!fee) return amt;
    return (amt || "—") + " + 费 " + money(fee);
  }

  // ---------- 横幅（G-3 闸门） ----------
  function setBanner(g3Passed, d) {
    clear(banner);
    banner.hidden = false;
    banner.className = g3Passed ? "banner ok" : "banner";

    var parts = [];
    if (!g3Passed) parts.push("影子运行中");
    if (d.paramsVersion) parts.push("参数 " + d.paramsVersion);
    if (d.asOf) parts.push("数据截止 " + fmtTs(d.asOf));
    if (!g3Passed) parts.push("不作为交易依据");
    banner.textContent = parts.join(" · ");
  }

  // ---------- 每日观察台 ----------
  // 日期条：最近 10 个交易日，点一下看那天。
  // 数据来自后端 recentDates（事实表里真实存在的 asOf），不是前端算日历——
  // 前端算会给出周末/节假日，点了是空的，人以为系统坏了。
  function dateBar(d) {
    if (!d.recentDates || !d.recentDates.length) return null;
    var sec = h("section", "datebar");
    var t = h("div", "datebar-title", d.isToday ? "回看" : "历史");
    sec.appendChild(t);

    var bar = h("div", "datebar-btns");
    d.recentDates.forEach(function (ds) {
      var on = ds === d.date;
      var b = h("a", "datebtn" + (on ? " on" : ""), ds.slice(5));
      // 今天用 /?view=daily，历史用 /?view=daily&date=YYYY-MM-DD
      var today = d.recentDates[0];
      b.href = ds === today ? "/?view=daily" : "/?view=daily&date=" + ds;
      b.title = ds + (on ? "（当前）" : "");
      bar.appendChild(b);
    });
    sec.appendChild(bar);

    if (!d.isToday) {
      var back = h("a", "datebtn datebtn-today", "回到今天");
      back.href = "/?view=daily";
      sec.appendChild(back);
    }
    return sec;
  }

  // 「跑一轮」：拉数据 → 算 L2 → 写事件。跑完自动刷新。
  //
  // 三件事必须说清楚，否则人不知道按钮在干什么：
  //   1 它写**真账本**（不是演练）
  //   2 幂等，点几次都不会造出重复交易
  //   3 要几秒，期间按钮禁用
  function runBar(d) {
    var sec = h("div", "runbar");
    var btn = h("button", "btn btn-run", "跑一轮");
    btn.type = "button";
    var hint = h("span", "runbar-hint",
      "拉数据 → 算 L2 → 写账本。幂等，重复点不会造出重复交易。");

    btn.addEventListener("click", function () {
      btn.disabled = true;
      btn.classList.add("busy");
      btn.textContent = "跑中…";
      hint.textContent = "正在跑，通常 5-15 秒（要扫 6 个周期 × 86 只票）";

      post("/api/run", { write: true, level: "all" }).then(function (r) {
        var log = r.log || "";
        // 从日志里抠出"已写入"那一行给人看，不把整段日志糊到页面上
        var m = log.match(/已写入：(.+)/);
        flash("跑完（" + r.elapsed + " 秒）· " + (m ? m[1] : "见控制台"),
              r.ok);
        return renderDaily();
      }).catch(function (e) {
        btn.disabled = false;
        btn.classList.remove("busy");
        btn.textContent = "跑一轮";
        hint.textContent = "";
        flash("跑失败：" + e.message, false);
      });
    });

    sec.appendChild(btn);
    sec.appendChild(hint);
    return sec;
  }

  // ---------- 清单编辑弹窗 ----------
  //
  // 为什么用自建弹窗不用 prompt()：prompt 不能校验、不能显示错误、
  // 而且在某些浏览器里被拦截。清单是**人的意图**，改它必须能看清改了什么。
  function modal(title, bodyNode, onOk, okText) {
    var mask = h("div", "modal-mask");
    var box = h("div", "modal");
    var head = h("div", "modal-head", title);
    box.appendChild(head);

    var body = h("div", "modal-body");
    body.appendChild(bodyNode);
    box.appendChild(body);

    var errBox = h("div", "modal-err");
    errBox.hidden = true;
    box.appendChild(errBox);

    var foot = h("div", "modal-foot");
    var cancel = h("button", "btn", "取消");
    cancel.type = "button";
    var ok = h("button", "btn btn-primary", okText || "确定");
    ok.type = "button";
    foot.appendChild(cancel);
    foot.appendChild(ok);
    box.appendChild(foot);
    mask.appendChild(box);
    document.body.appendChild(mask);

    function close() { if (mask.parentNode) mask.parentNode.removeChild(mask); }
    cancel.addEventListener("click", close);
    mask.addEventListener("click", function (e) { if (e.target === mask) close(); });

    ok.addEventListener("click", function () {
      ok.disabled = true;
      onOk().then(function () {
        close();
      }).catch(function (e) {
        ok.disabled = false;
        errBox.hidden = false;
        errBox.textContent = e.message || String(e);
      });
    });
    return close;
  }

  function addMemberDialog(concept, sub) {
    var wrap = h("div");
    var label = h("div", "modal-label",
      "加到「" + concept + (sub ? " · " + sub : "") + "」");
    wrap.appendChild(label);
    var input = h("input", "modal-input");
    input.type = "text";
    input.placeholder = "US.RCAT（富途代码，必须大写）";
    wrap.appendChild(input);
    var note = h("div", "modal-note",
      "加之前会检查这只票有没有 K 线。没有的话先抓数据再加。");
    wrap.appendChild(note);

    modal("加成员", wrap, function () {
      var sym = (input.value || "").trim().toUpperCase();
      if (!sym) return Promise.reject(new Error("代码不能为空"));
      return post("/api/watchlist", {
        action: "add", concept: concept, sub: sub, symbol: sym
      }).then(function (r) {
        flash("已加 " + sym + " 到 " + concept, true);
        return renderDaily();
      });
    }, "加进去");

    input.focus();
  }

  function addConceptDialog() {
    var wrap = h("div");
    wrap.appendChild(h("div", "modal-label", "新概念名"));
    var input = h("input", "modal-input");
    input.type = "text";
    input.placeholder = "例如：军工";
    wrap.appendChild(input);
    wrap.appendChild(h("div", "modal-note",
      "新建后是空的，再加成员。概念只放个股，不放 ETF / 板块指数。"));

    modal("新建概念", wrap, function () {
      var name = (input.value || "").trim();
      if (!name) return Promise.reject(new Error("概念名不能为空"));
      return post("/api/watchlist", {
        action: "addconcept", concept: name
      }).then(function () {
        flash("已新建概念：" + name, true);
        return renderDaily();
      });
    }, "新建");

    input.focus();
  }

  async function renderDaily(date) {
    var d = await api("/api/daily" + (date ? "?date=" + encodeURIComponent(date) : ""));
    setBanner(d.g3Passed, d);
    meta.textContent = "破位 " + d.breachCount + "/4 · 额度 " + num(d.quotaPct, 0) + "%";

    clear(view);

    // 日期条（最近 10 个交易日）
    var db = dateBar(d);
    if (db) view.appendChild(db);

    // 两个按钮，**顺序就是真实流程**：先抓数据（L1），再跑一轮（L2+L3）。
    // 为什么分两个而不是一个「一键全干」：
    // 抓数可能因为网络/额度失败，而算数是纯本地的。
    // 合成一个按钮，失败时分不清是哪一步断的。
    view.appendChild(fetchBar());
    view.appendChild(runBar(d));

    // 摘要
    var opens = d.watchlist.filter(function (w) { return w.action === "open"; }).length;
    var closes = d.positions.length;
    var cards = h("div", "grid cards");
    // 展示词只从后端下发的 UI 取。缺配置就不写死一份——那是第二份真相。
    cards.appendChild(card(UI.decisionAction.open, opens,
      opens ? "按额度与概念排序后" : "没有满足五步条件的标的"));
    cards.appendChild(card("持仓", closes, closes ? "逐笔盯下沿" : "无持仓"));
    cards.appendChild(card("异常", d.anomalies.length, d.anomalies.length ? "只显示，不处理" : "无"));
    cards.appendChild(card("大盘额度", num(d.quotaPct, 0) + "%", "破位 " + d.breachCount + "/4（有效 " + d.breachEffective + "）"));
    var s1 = h("section");
    s1.appendChild(cards);
    view.appendChild(s1);

    // 大盘
    view.appendChild(marketSection(d));

    // 观察池
    var ws = watchSection(d);
    view.appendChild(ws);
    bindWatchActions(ws);

    // 概念（今日 CD，不是共振）
    if (d.concepts.length) {
      var cs = conceptSection(d);
      view.appendChild(cs);
      var ac = cs.querySelector(".btn-addconcept");
      if (ac) ac.addEventListener("click", addConceptDialog);
    }

    // 全部标的（brief 一次用上，每只都能点）
    if (d.brief.length) view.appendChild(allStockSection(d));

    // 异常
    view.appendChild(anomalySection(d));

    document.getElementById("foot-src").textContent =
      "数据来源 " + (d.market[0] ? d.market[0].source : "—") + " · " + (d.scope || "");
  }

  function card(label, value, hint, cls) {
    var c = h("div", "card");
    c.appendChild(h("div", "label", label));
    c.appendChild(h("div", "num" + (cls ? " " + cls : ""), value));
    if (hint) c.appendChild(h("div", "hint", hint));
    return c;
  }

  function money(v) {
    if (v === null || v === undefined || isNaN(v)) return "—";
    var n = Number(v);
    var s = "$" + Math.abs(Math.round(n)).toLocaleString("en-US");
    if (n < 0) return "−" + s;
    return s;
  }

  function marketSection(d) {
    var sec = h("section");
    var t = h("h2", null, "大盘");
    sec.appendChild(t);
    var g = h("div", "grid market");
    d.market.forEach(function (m) {
      var c = h("div", "card");
      var head = h("div", "mk-head");
      var a = h("a", "mk-sym sym", shortSym(m.symbol));
      a.href = "/?symbol=" + encodeURIComponent(m.symbol);
      head.appendChild(a);
      var pos = posText(m.position);
      head.appendChild(h("span", "mk-pos pos-" + m.position, pos));
      c.appendChild(head);

      var p = h("div", "mk-prices");
      p.appendChild(spanB("收 ", num(m.close)));
      p.appendChild(spanB("上 ", num(m.blueUp)));
      p.appendChild(spanB("下 ", num(m.blueDn)));
      c.appendChild(p);

      var f = h("div", "hint", "黄梯 " + num(m.yellowLower) + " ~ " + num(m.yellowUp) +
        " · 截止 " + fmtTs(m.asOf));
      c.appendChild(f);
      g.appendChild(c);
    });
    sec.appendChild(g);
    return sec;
  }

  function spanB(label, val) {
    var s = document.createElement("span");
    s.appendChild(document.createTextNode(label));
    var b = h("b", null, val);
    s.appendChild(b);
    return s;
  }

  // ---------- 个股表（**信号池和概念页共用这一个**）----------
  //
  // 为什么必须共用（2026-12-05 用户指出）：
  // 两个页面看的是同一批票的同一批字段。抄一份过去叫"看起来一样"，
  // 不叫复用——改一处漏一处，两个页面就开始显示不同，而没人会发现。
  //
  // 调用方只提供数据和两个开关：
  //   rows    每行一只票（字段口径由后端统一，前端不重算）
  //   opts.showActions  要不要"模拟开仓/人工移出"按钮（概念页不要）
  //   opts.emptyText    空态文案
  //   opts.heading      标题
  //   opts.countText    标题右侧的小字
  function stockTable(rows, opts) {
    opts = opts || {};
    var sec = h("section");
    var t = h("h2", null, opts.heading || "标的 ");
    if (opts.countText) t.appendChild(h("span", "count", opts.countText));
    sec.appendChild(t);

    if (!rows.length) {
      var e = h("div", "empty");
      e.appendChild(h("b", null, opts.emptyTitle || "没有标的"));
      e.appendChild(document.createTextNode(opts.emptyText || ""));
      sec.appendChild(e);
      return sec;
    }

    var cols = [["标的", ""], ["级别", ""], ["CD 日", ""], ["入池", "num"],
                ["现价", "num"], ["上沿", "num"], ["距上沿", "num"],
                ["位置", ""], ["共振", "num"], ["状态", ""]];
    if (opts.showActions) cols.push(["操作", "act"]);

    var wrap = h("div", "tbl-wrap cards-wrap");
    var tbl = h("table", "cards");
    var thead = h("thead");
    var tr = h("tr");
    cols.forEach(function (c) {
      var cls = c[1];
      if (c[0] === "入池" || c[0] === "距上沿") cls += " hide-sm";
      tr.appendChild(h("th", cls, c[0]));
    });
    thead.appendChild(tr);
    tbl.appendChild(thead);

    var tb = h("tbody");
    rows.forEach(function (w) {
      var r = h("tr");
      var c0 = h("td");
      c0.setAttribute("data-th", "标的");
      var a = h("a", "sym", shortSym(w.symbol));
      a.href = "/?symbol=" + encodeURIComponent(w.symbol);
      if (w.name) a.title = w.name;
      c0.appendChild(a);
      r.appendChild(c0);

      r.appendChild(cellOf("级别", null, w.level));
      r.appendChild(cellOf("CD 日", null, (w.cdDate || "").slice(5) || "—"));
      r.appendChild(cellOf("入池", "num hide-sm",
        (w.days === null || w.days === undefined) ? "—" : w.days + " 天"));
      r.appendChild(cellOf("现价", "num", num(w.close)));
      r.appendChild(cellOf("上沿", "num", num(w.blueUpper)));
      r.appendChild(cellOf("距上沿", "num hide-sm " + cls4(w.distBlueUpper),
        pct(w.distBlueUpper)));

      // 梯子位置：站上 / 带内 / 跌破，颜色区分
      var posCls = w.position === 2 ? "up" : (w.position === 0 ? "down" : "muted");
      r.appendChild(cellOf("位置", posCls, posText(w.position)));

      r.appendChild(cellOf("共振", "num", resonanceText(w.resonance)));

      // 状态：skip 直接显示人话，原始原因码放 title
      var label = (w.action === "skip" && w.reasonText)
        ? w.reasonText : (UI.decisionAction[w.action] || w.action);
      var st = cellOf("状态", null, "");
      var tag = h("span", "tag " + w.action, label);
      tag.title = w.reason || "";
      st.appendChild(tag);
      r.appendChild(st);

      if (opts.showActions) {
        // **不判断能不能开**：只看后端给的 canOpen 布尔值
        var act = cellOf("操作", "act", "");
        if (w.canOpen) {
          var bOpen = h("button", "btn btn-open", "模拟开仓");
          bOpen.type = "button";
          bOpen.setAttribute("data-open-sym", w.symbol);
          bOpen.setAttribute("data-open-level", w.level);
          act.appendChild(bOpen);
        }
        var bRm = h("button", "btn btn-remove", "人工移出");
        bRm.type = "button";
        bRm.setAttribute("data-remove-sym", w.symbol);
        bRm.setAttribute("data-remove-level", w.level);
        act.appendChild(bRm);
        r.appendChild(act);
      }
      tb.appendChild(r);
    });
    tbl.appendChild(tb);
    wrap.appendChild(tbl);
    sec.appendChild(wrap);
    return sec;
  }

  function watchSection(d) {
    return stockTable(d.watchlist, {
      heading: "观察池 ",
      countText: d.watchlist.length + " 只",
      emptyTitle: "观察池为空",
      emptyText: "CD 触发才会入池，现在一条记录都没有。" +
        "事件流 " + (d.eventsCount || 0) + " 条 —— 这不是故障，是还没有信号。",
      showActions: true,
    });
  }

  // 写入口的两颗按钮。都在这里绑，因为只有这里拿到的是"当前这一份 d"。
  function bindWatchActions(sec) {
    function lock(btn) { btn.disabled = true; btn.classList.add("busy"); }

    sec.querySelectorAll("button[data-open-sym]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var sym = btn.getAttribute("data-open-sym");
        var level = btn.getAttribute("data-open-level");
        lock(btn);
        postEvent({ type: "open", symbol: sym, level: level }).then(function (r) {
          if (r.deduped) {
            flash("已经记过了：" + r.tradeId + "（没有重复记账）", true);
          } else {
            flash("已记 1 笔 · " + shortSym(sym) + " " + level +
              " 按 " + fmtTs(r.signalAt) + " 收盘价 " + num(r.price) +
              " 成交，" + lagText(r.lagMin) +
              " · 佣金 " + num(r.fee) + " 元", true);
          }
          return renderDaily();
        }).catch(function (e) {
          btn.disabled = false;
          btn.classList.remove("busy");
          flash("没写成：" + e.message + "（账本一个字节都没变）", false);
        });
      });
    });

    sec.querySelectorAll("button[data-remove-sym]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var sym = btn.getAttribute("data-remove-sym");
        var level = btn.getAttribute("data-remove-level");
        var reason = window.prompt(
          "移出 " + shortSym(sym) + "（" + level + "）的原因？\n" +
          "· 移出只影响「能不能开新仓」，不动已有持仓（仍按该级别蓝梯下沿平仓）\n" +
          "· 这句话是唯一的证据，三个月后只能靠它回忆为什么放弃", "");
        if (reason === null) return;   // 取消 = 不写
        if (!reason.trim()) {
          flash("原因不能为空：写了才知道当时为什么放弃", false);
          return;
        }
        lock(btn);
        postEvent({ type: "watch_remove", symbol: sym, level: level,
                    reason: reason.trim() }).then(function (r) {
          flash(r.deduped ? "它早就不在池里了（没有重复记录）"
                          : "已移出 " + shortSym(sym) + "：" + r.reason, true);
          return renderDaily();
        }).catch(function (e) {
          btn.disabled = false;
          btn.classList.remove("busy");
          flash("没移出：" + e.message, false);
        });
      });
    });
  }

  // 叫"今日 CD"不叫"共振"：这里数的是**今天这一根**的命中，
  // PRD 5.6 的共振是 5 个交易日窗口且不跨子类。名字叫错比不显示更糟。
  // 概念区：**卡片，不是表格**。
  //
  // 为什么是卡片（2026-12-05 用户定）：
  // 概念是一个个独立的"板块"，不是一个需要逐行比对的清单。
  // 表格强迫人从左往右读 6 列，而人真正想看的是"哪个板块在动"——
  // 那是扫一眼卡片颜色就能得到的，不需要读数字。
  //
  // 卡片里只放三个数：成员、抄底、卖出。**不放"有数据"**——
  // 那是数据质量问题，不是板块状态；放在卡片上会让人以为"有数据"是个指标。
  // 数据缺失由异常清单统一报。
  function conceptSection(d) {
    var sec = h("section");
    var total = 0, have = 0;
    d.concepts.forEach(function (c) { total += c.members; have += c.haveData; });

    var t = h("h2", null, "概念 ");
    t.appendChild(h("span", "count", d.concepts.length + " 个板块"));
    var addC = h("button", "btn btn-sm btn-addconcept", "+ 新建概念");
    addC.type = "button";
    t.appendChild(addC);
    sec.appendChild(t);

    if (!d.concepts.length) {
      var note = h("div", "empty");
      note.appendChild(h("b", null, "清单里没有概念"));
      note.appendChild(document.createTextNode("概念定义在 config/watchlist.json。"));
      sec.appendChild(note);
      return sec;
    }

    var g = h("div", "grid concepts");
    d.concepts.forEach(function (c) {
      var card = h("a", "concept-card");
      card.href = "/?view=concept&name=" + encodeURIComponent(c.concept) +
        (c.sub ? "&sub=" + encodeURIComponent(c.sub) : "");

      var head = h("div", "cc-head");
      head.appendChild(h("span", "cc-name", c.concept));
      if (c.sub) head.appendChild(h("span", "cc-sub", c.sub));
      card.appendChild(head);

      // 两个数并排：抄底 / 卖出。有命中才上色，没有就灰色。
      var nums = h("div", "cc-nums");
      var buy = h("div", "cc-num" + (c.buyHits ? " buy" : ""));
      buy.appendChild(h("b", null, c.buyHits));
      buy.appendChild(h("span", null, "抄底"));
      nums.appendChild(buy);

      var sell = h("div", "cc-num" + (c.sellHits ? " sell" : ""));
      sell.appendChild(h("b", null, c.sellHits));
      sell.appendChild(h("span", null, "卖出"));
      nums.appendChild(sell);
      card.appendChild(nums);

      // 成员数放脚注，弱化——它是分母，不是结论
      var foot = h("div", "cc-foot");
      foot.appendChild(h("span", null, c.members + " 个成员"));
      // 「+ 加成员」：卡片本身是链接，按钮必须阻止冒泡，否则会跳走
      var addM = h("button", "btn btn-xs btn-addmember", "+ 成员");
      addM.type = "button";
      addM.setAttribute("data-concept", c.concept);
      addM.setAttribute("data-sub", c.sub || "");
      addM.addEventListener("click", function (ev) {
        ev.preventDefault();
        ev.stopPropagation();
        addMemberDialog(c.concept, c.sub || "");
      });
      foot.appendChild(addM);
      card.appendChild(foot);

      g.appendChild(card);
    });
    sec.appendChild(g);
    return sec;
  }


  function allStockSection(d) {
    var sec = h("section");
    var t = h("h2", null, "全部标的 ");
    t.appendChild(h("span", "count", d.brief.length + " 只 · 各周期"));
    sec.appendChild(t);

    // 周期列：从后端下发（health.levels），不在这里写死
    var levels = LEVELS.filter(function (x) { return x.symbols > 0; })
      .map(function (x) { return x.key; });
    // 按从长到短（后端 order 过，这里保持顺序）

    var wrap = h("div", "tbl-wrap");
    var scroll = h("div", "tbl-scroll");
    var tbl = h("table", "multi-level");
    var thead = h("thead");

    // 两行表头：第一行分组（基本信息 / 各周期），第二行具体列
    var tr1 = h("tr");
    var thBase = h("th", "grp", "标的");
    thBase.colSpan = 2;
    tr1.appendChild(thBase);
    levels.forEach(function (lv) {
      var th = h("th", "grp", lv);
      th.colSpan = 3;   // 每个周期三列：位置 / 距上 / CD
      tr1.appendChild(th);
    });
    tr1.appendChild(h("th", "grp", "收盘"));
    thead.appendChild(tr1);

    var tr2 = h("tr");
    tr2.appendChild(h("th", "", ""));
    tr2.appendChild(h("th", "hide-sm", "名称"));
    levels.forEach(function (lv) {
      tr2.appendChild(h("th", "num sub", "位"));
      tr2.appendChild(h("th", "num sub", "距上"));
      tr2.appendChild(h("th", "sub cd-col", "CD"));
    });
    tr2.appendChild(h("th", "num sub", "价"));
    thead.appendChild(tr2);
    tbl.appendChild(thead);

    var tb = h("tbody");
    d.brief.forEach(function (x) {
      var r = h("tr");
      var td = h("td");
      var a = h("a", "sym", shortSym(x.symbol));
      a.href = "/?symbol=" + encodeURIComponent(x.symbol);
      td.appendChild(a);
      r.appendChild(td);
      r.appendChild(h("td", "muted hide-sm", x.name || "—"));

      levels.forEach(function (lv) {
        var p = (x.periods || {})[lv];
        if (!p) {
          r.appendChild(h("td", "num faint", "—"));
          r.appendChild(h("td", "num faint", "—"));
          r.appendChild(h("td", "num faint", "—"));
          return;
        }
        // 位置：上 / 带 / 下，颜色区分
        var posTxt = p.pos === 2 ? "上" : (p.pos === 0 ? "下" : "带");
        var posCls = p.pos === 2 ? "up" : (p.pos === 0 ? "down" : "muted");
        r.appendChild(h("td", "num " + posCls, posTxt));
        r.appendChild(h("td", "num " + cls4(p.dist), pct(p.dist)));

        // CD 单独一列：**买和卖都要能看见**。
        // 原来挤在"位置"格里，一个字"上"后面跟个"抄"，人扫不出来。
        // CD 用**徽章**（.tag，和状态列同一个样式），不用自定义小方块。
        // 同一张页面上"标记"只有一个视觉语言，人才不用每次重新认。
        var cdCell = h("td", "num cd-col");
        if (p.cd === "buy") {
          cdCell.appendChild(h("span", "tag open", "买"));
        } else if (p.cd === "sell") {
          cdCell.appendChild(h("span", "tag close", "卖"));
        } else {
          cdCell.appendChild(h("span", "faint", "—"));
        }
        if (p.cd) cdCell.title = lv + " 最近 5 个交易日 CD " +
          (p.cd === "buy" ? "抄底" : "卖出") + " · " + (p.asOf || "");
        r.appendChild(cdCell);
      });

      r.appendChild(h("td", "num", num(x.close)));
      tb.appendChild(r);
    });
    tbl.appendChild(tb);
    scroll.appendChild(tbl);
    wrap.appendChild(scroll);
    sec.appendChild(wrap);

    var note = h("div", "empty");
    note.appendChild(h("b", null, "怎么读"));
    note.appendChild(document.createTextNode(
      "每只票一行，各周期横向铺开。位 = 站上/带内/跌破蓝梯（上/带/下），距上 = 距蓝梯上沿的百分比。" +
      "「抄」「卖」= 该周期最近 5 个交易日内出过 CD。"));
    sec.appendChild(note);
    return sec;
  }


  function anomalySection(d) {
    var sec = h("section");
    var t = h("h2", null, "异常 ");
    t.appendChild(h("span", "count", d.anomalies.length + " 项"));
    sec.appendChild(t);

    if (!d.anomalies.length) {
      sec.appendChild(h("div", "empty", "无异常"));
      return sec;
    }
    var wrap = h("div", "tbl-wrap");
    d.anomalies.forEach(function (a) {
      var row = h("div", "anomaly");
      row.appendChild(h("span", "kind", a.kind));
      row.appendChild(h("span", "detail", (a.symbol ? shortSym(a.symbol) + " · " : "") + (a.detail || "")));
      wrap.appendChild(row);
    });
    sec.appendChild(wrap);
    return sec;
  }

  // ---------- 账本 ----------
  // 所有字段都由 /api/daily 的 positions / ledger / account 原样给出，
  // 前端不重算收益率、不重算浮盈浮亏（口径在 events._pair，只有那一份）。
  // 六条纪律**不写在这里**：由 /api/health 的 discipline 下发，
  // owner 是 trading_system/config/discipline.json（来源：执行手册·纪律总表）。

  async function renderLedger() {
    var d = await api("/api/daily");
    setBanner(d.g3Passed, d);
    var a = d.account;
    meta.textContent = "持仓 " + a.openCount + " 笔 · 已平 " + a.closedCount + " 笔";
    clear(view);

    var cards = h("div", "grid cards");
    cards.appendChild(card("本金", money(a.capital), "参数 " + (d.paramsVersion || "—")));
    cards.appendChild(card("持仓占用", money(a.openCost), a.openCount + " 笔未平（按成本）"));
    cards.appendChild(card("可用现金", money(a.cash), "本金 − 成本 + 已实现"));
    cards.appendChild(card("已实现盈亏", money(a.realized),
      a.closedCount + " 笔已平（已扣佣金）", a.realized > 0 ? "up" : (a.realized < 0 ? "down" : "")));
    cards.appendChild(card("累计佣金", money(a.fees),
      "买入 " + money(a.openFee) + " 在持仓 · 单边 $1/笔"));
    var s1 = h("section");
    s1.appendChild(cards);
    view.appendChild(s1);

    // 持仓
    var s2 = h("section");
    var t2 = h("h2", null, "持仓 ");
    t2.appendChild(h("span", "count", d.positions.length + " 笔"));
    s2.appendChild(t2);
    if (!d.positions.length) {
      s2.appendChild(h("div", "empty", "无持仓"));
    } else {
      var wrap2 = h("div", "tbl-wrap cards-wrap");
      var tbl2 = h("table", "cards");
      var th2 = h("thead");
      var tr2 = h("tr");
      [["标的", ""], ["级别", ""], ["开仓日", ""], ["成本价", "num"], ["数量", "num"],
       ["共振", "num"], ["买入理由", ""], ["信号 → 成交", ""], ["买入成本", "num"],
       ["谁写的", ""]].forEach(function (c) {
        tr2.appendChild(h("th", c[1], c[0]));
      });
      th2.appendChild(tr2);
      tbl2.appendChild(th2);
      var tb2 = h("tbody");
      d.positions.forEach(function (p) {
        var r = h("tr");
        var td = h("td");
        td.setAttribute("data-th", "标的");
        var link = h("a", "sym", shortSym(p.symbol));
        link.href = "/?symbol=" + encodeURIComponent(p.symbol);
        td.appendChild(link);
        r.appendChild(td);
        r.appendChild(cellOf("级别", null, p.level));
        r.appendChild(cellOf("开仓日", null, p.openDate || "—"));
        r.appendChild(cellOf("成本价", "num", num(p.entry)));
        r.appendChild(cellOf("数量", "num",
          p.qty === null || p.qty === undefined ? "—" : Number(p.qty).toFixed(2)));
        r.appendChild(cellOf("共振", "num", resonanceText(p.resonance)));
        r.appendChild(cellOf("买入理由", "why-cell", buyText(p)));
        r.appendChild(cellOf("信号 → 成交", "why-cell", flowText(p)));
        r.appendChild(cellOf("买入成本", "num", costText(p)));
        r.appendChild(cellOf("谁写的", "why-cell", srcText(p)));
        tb2.appendChild(r);
      });
      tbl2.appendChild(tb2);
      wrap2.appendChild(tbl2);
      s2.appendChild(wrap2);
    }
    view.appendChild(s2);

    // 账本
    var s3 = h("section");
    var t3 = h("h2", null, "已平仓 ");
    t3.appendChild(h("span", "count", d.ledger.length + " 笔"));
    s3.appendChild(t3);

    if (!d.ledger.length) {
      var e = h("div", "empty");
      e.appendChild(h("b", null, "还没有平仓记录"));
      e.appendChild(document.createTextNode(
        "账本由事件流推导，events.jsonl 现在 " + d.eventsCount + " 条。"));
      e.appendChild(h("div", "why",
        "等影子运行真的开出一笔、按纪律平掉，这里才有东西。空着不是故障。"));
      s3.appendChild(e);
    } else {
      var wrap3 = h("div", "tbl-wrap cards-wrap");
      var tbl3 = h("table", "cards");
      var th3 = h("thead");
      var tr3 = h("tr");
      [["标的", ""], ["级别", ""], ["共振", "num"], ["观察天", "num"],
       ["开仓", "num"], ["平仓", "num"], ["持有天", "num"],
       ["佣金", "num"], ["净收益率", "num"],
       ["毛收益", "num hide-sm"], ["最大浮盈", "num hide-sm"], ["最大浮亏", "num hide-sm"],
       ["买入理由", ""], ["信号 → 成交", ""], ["谁写的", ""], ["平仓原因", ""]]
        .forEach(function (c) { tr3.appendChild(h("th", c[1], c[0])); });
      th3.appendChild(tr3);
      tbl3.appendChild(th3);

      var tb3 = h("tbody");
      d.ledger.forEach(function (x) {
        var r = h("tr");
        var td = h("td");
        td.setAttribute("data-th", "标的");
        var link = h("a", "sym", shortSym(x.symbol));
        link.href = "/?symbol=" + encodeURIComponent(x.symbol);
        td.appendChild(link);
        r.appendChild(td);
        r.appendChild(cellOf("级别", null, x.level));
        r.appendChild(cellOf("共振", "num", resonanceText(x.resonance)));
        r.appendChild(cellOf("观察天", "num", x.watchDays === null || x.watchDays === undefined ? "—" : x.watchDays));
        r.appendChild(cellOf("开仓", "num", (x.openDate || "—") + " @ " + num(x.entry)));
        r.appendChild(cellOf("平仓", "num", (x.closeDate || "—") + " @ " + num(x.exit)));
        r.appendChild(cellOf("持有天", "num", x.days === null || x.days === undefined ? "—" : x.days));
        r.appendChild(cellOf("佣金", "num faint", x.fee ? money(x.fee) : "—"));
        r.appendChild(cellOf("净收益率", "num " + cls4(x.ret), pct(x.ret)));
        r.appendChild(cellOf("毛收益", "num hide-sm faint", pct(x.grossRet)));
        r.appendChild(cellOf("最大浮盈", "num hide-sm " + cls4(x.maxGain), pct(x.maxGain)));
        r.appendChild(cellOf("最大浮亏", "num hide-sm " + cls4(x.maxLoss), pct(x.maxLoss)));
        r.appendChild(cellOf("买入理由", "why-cell", buyText(x)));
        r.appendChild(cellOf("信号 → 成交", "why-cell", flowText(x)));
        r.appendChild(cellOf("谁写的", "why-cell", srcText(x)));
        r.appendChild(cellOf("平仓原因", "muted",
          x.closeReasonText || x.closeDetail || "—"));
        tb3.appendChild(r);
      });
      tbl3.appendChild(tb3);
      wrap3.appendChild(tbl3);
      s3.appendChild(wrap3);
    }
    view.appendChild(s3);

    // 纪律自查
    var s4 = h("section");
    s4.appendChild(h("h2", null, "纪律自查"));
    var wrap4 = h("div", "tbl-wrap");
    var tbl4 = h("table");
    var th4 = h("thead");
    var tr4 = h("tr");
    ["#", "纪律", "怎么判定", "状态"].forEach(function (x, i) {
      tr4.appendChild(h("th", i === 0 ? "num" : "", x));
    });
    th4.appendChild(tr4);
    tbl4.appendChild(th4);
    var tb4 = h("tbody");
    if (!DISCIPLINE.length) {
      tb4.appendChild(h("tr", null, "")).appendChild(
        h("td", "faint", "后端没有下发纪律清单（discipline 为空）"));
    }
    DISCIPLINE.forEach(function (item) {
      var r = h("tr");
      r.appendChild(h("td", "num faint", item.no));
      r.appendChild(h("td", null, item.title));
      r.appendChild(h("td", "muted", item.rule));
      // 判定逻辑还没实现（HANDOFF A-3），所以这里只能说"待判定"，
      // 不许假装已经查过。auto=false 的那条永远要人勾。
      r.appendChild(h("td", "faint",
        item.auto
          ? (d.ledger.length ? "待逐笔判定" : "还没有平仓记录")
          : "需人工勾选"));
      tb4.appendChild(r);
    });
    tbl4.appendChild(tb4);
    wrap4.appendChild(tbl4);
    s4.appendChild(wrap4);
    view.appendChild(s4);

    // 复盘入口
    var s5 = h("section");
    s5.appendChild(h("h2", null, "复盘"));
    var box = h("div", "empty");
    box.appendChild(h("b", null, "复盘要写事件，现在还不能点"));
    box.appendChild(document.createTextNode(
      "写入口（模拟开仓 / 人工移出 / 复盘）属于 P4-d，必须等影子运行满 5 个交易日。"));
    var btn = h("button", "tab", "保存复盘（未开放）");
    btn.disabled = true;
    btn.style.marginTop = "10px";
    box.appendChild(btn);
    s5.appendChild(box);
    view.appendChild(s5);
  }

  // ---------- 详情页 ----------
  // ---------- 概念详情页 ----------
  // 进去看三件事：这个板块最近十天哪天出了 CD、成员现在站在梯子哪、整体几只跌破。
  // 数据全部来自 /api/concept/{name}，前端不重算。
  async function renderConcept(name, sub) {
    var q = "?days=10" + (sub ? "&sub=" + encodeURIComponent(sub) : "");
    var d = await api("/api/concept/" + encodeURIComponent(name) + q);
    meta.textContent = name + (sub ? " · " + sub : "");
    clear(view);

    // 标题 + 返回
    var head = h("section", "concept-head");
    var back = h("a", "datebtn", "← 回观察台");
    back.href = "/?view=daily";
    head.appendChild(back);
    var title = h("h2", null, name + (sub ? " · " + sub : ""));
    title.appendChild(h("span", "count", d.summary.members + " 个成员"));
    head.appendChild(title);
    view.appendChild(head);

    // 汇总卡：梯子位置分布 + CD 命中
    var sm = d.summary;
    var cards = h("div", "grid cards");
    cards.appendChild(card("站上蓝梯", sm.above, "position = 2"));
    cards.appendChild(card("带内", sm.inside, "position = 1"));
    cards.appendChild(card("跌破下沿", sm.below, "position = 0"));
    cards.appendChild(card("窗口内抄底", sm.buyHits + " / " + sm.haveData,
      "最近 " + d.dates.length + " 个交易日"));
    var s1 = h("section");
    s1.appendChild(cards);
    view.appendChild(s1);

    if (sm.haveData === 0) {
      var e = h("div", "empty");
      e.appendChild(h("b", null, "这个板块没有一只成员有数据"));
      e.appendChild(document.createTextNode(
        sm.members + " 个成员，0 个在事实表里。不是「没信号」，是「没数据」。"));
      view.appendChild(e);
      return;
    }

    // 成员表：**直接复用信号池那张表**，只是不给操作按钮。
    // 概念页不该有"模拟开仓"——开仓是信号池的事，概念只回答"往哪看"。
    var memberSec = stockTable(d.members, {
      heading: "成员 ",
      countText: d.members.length + " 只 · " + d.dates.length + " 个交易日",
      showActions: false,
    });
    view.appendChild(memberSec);

    // 最近 10 日 CD 矩阵：单独一张窄表，只标哪天出了 CD。
    // 为什么不并进上面那张：上面一行是"这只票现在什么状态"，
    // 这张一行是"这十天哪天出过信号"——两个时间尺度，并在一起会看花。
    var sec2 = h("section");
    var t2 = h("h2", null, "最近 " + d.dates.length + " 日 CD ");
    t2.appendChild(h("span", "count", "抄底 / 卖出分开"));
    sec2.appendChild(t2);

    var w2 = h("div", "tbl-wrap");
    var sc2 = h("div", "tbl-scroll");
    var t2b = h("table", "concept-tbl");
    var th2 = h("thead");
    var tr2 = h("tr");
    tr2.appendChild(h("th", "", "标的"));
    d.dates.forEach(function (ds) {
      tr2.appendChild(h("th", "num cd-day", ds.slice(5)));
    });
    th2.appendChild(tr2);
    t2b.appendChild(th2);

    var tb2 = h("tbody");
    d.members.forEach(function (m) {
      var r = h("tr");
      var c0 = h("td");
      c0.setAttribute("data-th", "标的");
      var a = h("a", "sym", shortSym(m.symbol));
      a.href = "/?symbol=" + encodeURIComponent(m.symbol);
      c0.appendChild(a);
      r.appendChild(c0);
      d.dates.forEach(function (ds) {
        var c = h("td", "num cd-day");
        c.setAttribute("data-th", ds.slice(5));
        if (m.cdBuy.indexOf(ds) >= 0) {
          var b = h("span", "tag open", "买");
          b.title = "CD 抄底 · " + ds;
          c.appendChild(b);
        } else if (m.cdSell.indexOf(ds) >= 0) {
          var sl = h("span", "tag close", "卖");
          sl.title = "CD 卖出 · " + ds;
          c.appendChild(sl);
        }
        r.appendChild(c);
      });
      tb2.appendChild(r);
    });
    t2b.appendChild(tb2);
    sc2.appendChild(t2b);
    w2.appendChild(sc2);
    sec2.appendChild(w2);
    view.appendChild(sec2);

    var note = h("div", "empty");
    note.appendChild(h("b", null, "位置口径"));
    note.appendChild(document.createTextNode(
      "站上 = 收盘在蓝梯上沿之上；带内 = 在蓝梯上下沿之间；跌破 = 在下沿之下。" +
      "CD 用日线，窗口 " + d.dates.length + " 个交易日。"));
    view.appendChild(note);

    document.getElementById("foot-src").textContent =
      "概念 " + name + (sub ? " · " + sub : "") + " · 日线 · " + d.dates.length + " 个交易日";
  }

  async function renderStock(symbol, level) {
    var d;
    try {
      d = await api("/api/stock/" + encodeURIComponent(symbol) + "?levels=" + encodeURIComponent(level));
    } catch (e) {
      clear(view);
      var box = h("div", "empty");
      box.appendChild(h("b", null, e.status === 404 ? "不在标的池" : "打不开这张图"));
      box.appendChild(document.createTextNode(e.message));
      box.appendChild(h("div", "why", "代码：" + symbol));
      view.appendChild(box);
      return;
    }

    var health = await api("/api/health");
    // 横幅报的是**市场日线**的截止，不是当前周期的。
    // 30m 停在 12-02 时，如果横幅写 12-02，读起来像"全市场停在 12-02"。
    // 周期自己的落后由下面那行 lag-note 说。
    setBanner(health.g3Passed, { asOf: d.dailyAsOf || d.asOf });
    meta.textContent = "详情 · " + shortSym(symbol);
    clear(view);

    var back = h("a", "back", "← 返回观察台");
    back.href = "/";
    view.appendChild(back);

    var head = h("div", "stock-head");
    head.appendChild(h("span", "stock-name", shortSym(symbol)));
    head.appendChild(h("span", "stock-code", symbol));
    if (d.asOf) head.appendChild(h("span", "muted", "数据截止 " + fmtTs(d.asOf)));
    view.appendChild(head);

    if (d.lagging && d.dailyAsOf) {
      view.appendChild(h("p", "lag-note",
        "该周期落后：最后一根 " + fmtTs(d.asOf) + "，日线已到 " + fmtTs(d.dailyAsOf)));
    }

    // 周期切换
    var tabs = h("div", "tabs");
    LEVELS.forEach(function (lv) {
      var hasData = Number(lv.symbols || 0) > 0;
      var label = lv.cn + (hasData ? "" : "（未接入）");
      var b = h("button", "tab" + (lv.key === level ? " on" : "") + (hasData ? "" : " tab-off"), label);
      b.title = hasData ? ("L1 有 " + lv.symbols + " 只") : "L1 没有这个周期的数据";
      if (hasData) {
        b.addEventListener("click", function () {
          location.href = "/?symbol=" + encodeURIComponent(symbol) + "&level=" + lv.key;
        });
      } else {
        b.disabled = true;
      }
      tabs.appendChild(b);
    });
    view.appendChild(tabs);

    if (!d.bars.length) {
      var e2 = h("div", "empty");
      e2.appendChild(h("b", null, "未接入"));
      e2.appendChild(document.createTextNode(
        (d.source && d.source.indexOf("derived") >= 0) ? "该周期由 L2 从日线聚合，L1 未提供原始周线。" : "该周期没有数据。"));
      e2.appendChild(h("div", "why", "不画空坐标系——那会被读成“没有信号”。"));
      view.appendChild(e2);
      return;
    }

    var box = h("div", "chart-box");
    var legend = h("div", "chart-legend");
    legend.appendChild(legendItem("#2563eb", "蓝梯"));
    legend.appendChild(legendItem("#ca8a04", "黄梯"));
    legend.appendChild(legendItem("#16a34a", "涨"));
    legend.appendChild(legendItem("#dc2626", "跌"));
    box.appendChild(legend);

    var chartEl = h("div");
    box.appendChild(chartEl);
    view.appendChild(box);

    window.LadderChart.render(chartEl, {
      bars: d.bars, level: level,
      blueUpper: d.blueUpper, blueLower: d.blueLower,
      yellowUpper: d.yellowUpper, yellowLower: d.yellowLower,
      cdBuy: d.cdBuy, cdSell: d.cdSell
    });

    // 观察事实
    var last = d.bars[d.bars.length - 1];
    var facts = h("div", "facts");
    facts.appendChild(fact("收盘", num(last.c)));
    facts.appendChild(fact("最高 / 最低", num(last.h) + " / " + num(last.l)));
    facts.appendChild(fact("CD 抄底", d.cdBuy.length + " 次"));
    facts.appendChild(fact("CD 卖出", d.cdSell.length + " 次"));
    facts.appendChild(fact("K 线根数", d.bars.length));
    var sec = h("section");
    sec.appendChild(h("h2", null, "观察事实"));
    sec.appendChild(facts);
    view.appendChild(sec);

    if (d.cdBuy.length || d.cdSell.length) {
      var s3 = h("section");
      s3.appendChild(h("h2", null, "CD 标记"));
      var wrap = h("div", "tbl-wrap");
      var tbl = h("table");
      var tb = h("tbody");
      d.cdBuy.slice(-10).reverse().forEach(function (ts) {
        var r = h("tr");
        r.appendChild(h("td", "muted", "抄底"));
        r.appendChild(h("td", null, fmtTs(ts)));
        tb.appendChild(r);
      });
      d.cdSell.slice(-10).reverse().forEach(function (ts) {
        var r = h("tr");
        r.appendChild(h("td", "muted", "卖出"));
        r.appendChild(h("td", null, fmtTs(ts)));
        tb.appendChild(r);
      });
      tbl.appendChild(tb);
      wrap.appendChild(tbl);
      s3.appendChild(wrap);
      view.appendChild(s3);
    }
  }

  function legendItem(color, label) {
    var s = document.createElement("span");
    var i = document.createElement("i");
    i.style.background = color;
    s.appendChild(i);
    s.appendChild(document.createTextNode(label));
    return s;
  }

  function fact(k, v) {
    var c = h("div", "fact");
    c.appendChild(h("div", "k", k));
    c.appendChild(h("div", "v", v));
    return c;
  }

  // ---------- 跳转 ----------
  document.getElementById("jump-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var v = document.getElementById("jump-input").value.trim().toUpperCase();
    if (!v) return;
    if (v.indexOf(".") < 0) v = "US." + v;
    location.href = "/?symbol=" + encodeURIComponent(v);
  });

  // ---------- boot ----------
  async function boot() {
    var qs = new URLSearchParams(location.search);
    var symbol = qs.get("symbol");
    var level = qs.get("level");
    var date = qs.get("date");          // 回看某天（只对观察台有效）
    var concept = qs.get("name");       // 概念详情
    var conceptSub = qs.get("sub");
    var viewName = qs.get("view") || "daily";

    // 导航高亮：详情页两边都不亮
    var active = symbol ? "" : viewName;
    Array.prototype.forEach.call(document.querySelectorAll("[data-nav]"), function (a) {
      if (a.getAttribute("data-nav") === active) a.classList.add("on");
    });

    try {
      // 周期表从后端拿。拿不到就明确报错，不退回写死的五个——
      // 那会让人以为"配置改了没生效"，其实是被前端兜底盖住了。
      var health = await api("/api/health");
      LEVELS = health.levels || [];   // 保留 symbols 覆盖数：没数据的档要置灰
      if (!LEVELS.length) throw new Error("后端没有下发周期表（levels 为空）");
      if (!level) level = health.defaultLevel || (LEVELS.find(function (x) { return x.symbols > 0; }) || {}).key;
      UI = health.ui || UI;
      DISCIPLINE = health.discipline || [];

      if (symbol) await renderStock(symbol, level);
      else if (viewName === "concept" && concept) await renderConcept(concept, conceptSub);
      else if (viewName === "ledger") await renderLedger();
      else await renderDaily(date);
    } catch (e) {
      clear(view);
      var box = h("div", "empty");
      box.appendChild(h("b", null, "加载失败"));
      box.appendChild(document.createTextNode(e.message || String(e)));
      view.appendChild(box);
      banner.hidden = true;
    }
  }

  boot();
})();
