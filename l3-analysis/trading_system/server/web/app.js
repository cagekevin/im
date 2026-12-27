/* 蓝黄梯子 · 前端表现层（L3）。
 * 严格遵循：不计算、不判断、不硬编码文案、无数据不画假图、时间标 ET、只记账不下单。
 */
(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

  var viewEl = document.getElementById("view");
  var metaEl = document.getElementById("meta");
  var footSrcEl = document.getElementById("foot-src");
  var footStatusEl = document.getElementById("foot-status");

  var LEVELS = [];
  var LEVEL_MAP = Object.create(null);
  var UI = { decisionAction: {}, position: {} };
  var DISCIPLINE = [];
  var SYMBOLS = [];    // 搜索联想用：随 /api/health 下发的 watchlist 清单
  var HEALTH = null;   // boot() 取一次，各视图共用；不再每页重取 /api/health
  var STARRED_SYMBOLS = []; // 收藏清单：所有卡片星标状态共用；POST /api/starred 后更新
  var STOCK_LEVELS = []; // 当前个股页的周期视图；切股票时保持宫格
  var STOCK_LINK = null; // 当前个股页的图表联动窗口；切股票时保持缩放
  var LIST_SCREEN = "";  // 个股页左侧列表的一级筛选（""=全部标的 / 缠论胶囊 id）
  var LIST_PERIOD = "all"; // 二级周期筛选（"all"=任一周期命中 / 具体周期）

  var STATIC = !!document.getElementById("snapshot-data");
  var SNAPSHOT = null;
  var activeCleanups = [];

  function registerCleanup(fn) {
    if (typeof fn === "function") activeCleanups.push(fn);
  }

  function runCleanups(root) {
    while (activeCleanups.length) {
      var fn = activeCleanups.pop();
      try { fn(); } catch (e) {}
    }
    if (!root) return;
    var hosts = root.querySelectorAll(".chart-box > div, .chart-box");
    for (var i = 0; i < hosts.length; i++) {
      if (typeof hosts[i]._ladderCleanup === "function") {
        hosts[i]._ladderCleanup();
        hosts[i]._ladderCleanup = null;
      }
    }
  }

  function rebuildLevelMap() {
    LEVEL_MAP = Object.create(null);
    for (var i = 0; i < LEVELS.length; i++) {
      var lv = LEVELS[i];
      if (lv && lv.key) LEVEL_MAP[lv.key] = lv.cn || lv.key;
    }
  }

  function levelName(key) {
    return LEVEL_MAP[key] || key;
  }

  // ---------- 快照与路由 ----------
  function readSnapshot() {
    var el = document.getElementById("snapshot-data");
    if (!el) return null;
    try { return JSON.parse(el.textContent || "null"); } catch (e) { return null; }
  }

  function routeInfo() {
    if (STATIC) {
      var raw = (location.hash || "#/daily").slice(1);
      var qidx = raw.indexOf("?");
      var path = qidx >= 0 ? raw.slice(0, qidx) : raw;
      var query = qidx >= 0 ? raw.slice(qidx + 1) : "";
      var parts = path.split("/").filter(function (x) { return !!x; });
      var params = {};
      if (query) {
        new URLSearchParams(query).forEach(function (v, k) { params[k] = v; });
      }
      return {
        view: parts[0] || "daily",
        value: parts.slice(1).map(function (x) { return decodeURIComponent(x); }).join("/"),
        params: params
      };
    }

    var qs = new URLSearchParams(location.search);
    var view = qs.get("view") || "daily";
    var value = "";
    if (qs.get("symbol")) {
      view = "symbol";
      value = qs.get("symbol");
    } else if (view === "concept") {
      value = qs.get("name") || "";
    }
    return {
      view: view,
      value: value,
      params: {
        sub: qs.get("sub"),
        levels: qs.get("levels") || qs.get("level"),
        date: qs.get("date"),
        win: qs.get("win"),
        list: qs.get("list"),
        listPeriod: qs.get("listPeriod")
      }
    };
  }

  // 详情页之间跳转时把当前图表时间窗口写进 URL——新标签页是独立 JS 环境，
  // 内存里的 STOCK_LINK 带不过去，URL 是唯一能跨标签页传递它的地方。
  // 只有用户手动缩放过才带；没缩放过就各家用自己的默认视图。
  function windowParam() {
    if (!STOCK_LINK || !STOCK_LINK.userAdjusted) return "";
    if (STOCK_LINK.centerTs == null || STOCK_LINK.spanMs == null) return "";
    return "&win=" + Math.round(STOCK_LINK.centerTs) + "," + Math.round(STOCK_LINK.spanMs);
  }

  function linkTo(view, params) {
    params = params || {};
    if (!STATIC) {
      if (view === "daily") {
        return "/?view=daily" + (params.date ? "&date=" + encodeURIComponent(params.date) : "");
      }
      if (view === "ledger") return "/?view=ledger";
      if (view === "scanner") return "/?view=scanner";
      if (view === "concept") {
        return "/?view=concept&name=" + encodeURIComponent(params.name || "") +
          (params.sub ? "&sub=" + encodeURIComponent(params.sub) : "");
      }
      if (view === "symbol") {
        var lv = params.levels ||
          (STOCK_LEVELS.length ? STOCK_LEVELS.join(",") : "");
        var ls = params.list !== undefined ? params.list : (LIST_SCREEN || "");
        var lp = params.listPeriod !== undefined ? params.listPeriod : (LIST_PERIOD || "all");
        return "/?symbol=" + encodeURIComponent(params.symbol || "") +
          (lv ? "&levels=" + encodeURIComponent(lv) : "") +
          (ls ? "&list=" + encodeURIComponent(ls) : "") +
          (ls && lp && lp !== "all" ? "&listPeriod=" + encodeURIComponent(lp) : "") +
          windowParam();
      }
      return "/";
    }

    var hash = "#/" + view;
    if (view === "concept") hash += "/" + encodeURIComponent(params.name || "");
    if (view === "symbol") hash += "/" + encodeURIComponent(params.symbol || "");
    var q = [];
    if (params.sub) q.push("sub=" + encodeURIComponent(params.sub));
    if (params.levels) q.push("levels=" + encodeURIComponent(params.levels));
    else if (view === "symbol" && STOCK_LEVELS.length) {
      q.push("levels=" + encodeURIComponent(STOCK_LEVELS.join(",")));
    }
    return hash + (q.length ? "?" + q.join("&") : "");
  }

  // 站内导航只有一个入口，按正常网页习惯：在线一律原地 pushState + boot()，
  // 浏览器后退/前进天然记住来源，不靠手工 back 参数，也不默认开新标签。
  // 用户想并排对照自己按 Cmd/Ctrl/中键，全局 click 委托对修饰键放行、交给浏览器。
  // 静态快照是离线档案、无 K 线，保持 hash 原位切换。
  function navigate(href) {
    if (STATIC) {
      location.hash = href;
      return;
    }
    if (window.history && history.pushState) {
      history.pushState(null, "", href);
      boot();
    } else {
      location.href = href;
    }
  }

  // ---------- 基础 DOM 与格式化工具 ----------
  function h(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function svgEl(tag, attrs) {
    var el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (var k in attrs) {
        if (attrs[k] !== undefined && attrs[k] !== null) el.setAttribute(k, String(attrs[k]));
      }
    }
    return el;
  }

  function cellOf(label, cls, text) {
    var td = h("td", cls, text);
    td.setAttribute("data-th", label);
    return td;
  }

  function clear(el) {
    while (el.firstChild) el.removeChild(el.firstChild);
  }

  function isMissing(v) {
    return v === null || v === undefined || v === "" || isNaN(v);
  }

  function num(v, digits) {
    if (isMissing(v)) return "—";
    return Number(v).toFixed(digits === undefined ? 2 : digits);
  }

  function pct(v) {
    if (isMissing(v)) return "—";
    var n = Number(v);
    return (n > 0 ? "+" : "") + n.toFixed(2) + "%";
  }

  function money(v) {
    if (isMissing(v)) return "—";
    var n = Number(v);
    var abs = "$" + Math.abs(Math.round(n)).toLocaleString("en-US");
    return n < 0 ? "−" + abs : abs;
  }

  function cls4(v) {
    if (isMissing(v)) return "muted";
    return Number(v) > 0 ? "up" : (Number(v) < 0 ? "down" : "muted");
  }

  function shortSym(s) {
    return String(s || "").replace(/^US\./, "");
  }

  function versionText(v) {
    if (!v) return "—";
    var m = String(v).match(/^(\d{4}-\d{2}-\d{2})(?:\.(\d+))?$/);
    return m ? (m[1] + (m[2] ? " rev." + m[2] : "")) : String(v);
  }

  function fmtTs(ts) {
    if (!ts) return "—";
    return String(ts).slice(5, 10) + " " + String(ts).slice(11, 16);
  }

  // 两个日期串（YYYY-MM-DD 前缀）相差的天数；缺任一返回 null，不猜。
  function daysBetween(from, to) {
    if (!from || !to) return null;
    var a = Date.parse(String(from).slice(0, 10) + "T00:00:00Z");
    var b = Date.parse(String(to).slice(0, 10) + "T00:00:00Z");
    if (isNaN(a) || isNaN(b)) return null;
    return Math.round((b - a) / 86400000);
  }

  // 全站数据时间只在顶部显示一次，去框化行内遥测条（2026-12-06）。
  // status 支持 "标签 值 · 标签 值" 形式，值自动加粗。
  var _lastRefreshAt = null;
  var _refreshTimer = null;

  function setMeta(status, asOf, refreshedAt) {
    metaEl.textContent = "";
    metaEl.style.display = "";
    if (refreshedAt) _lastRefreshAt = refreshedAt;

    function stat(label, value, cls) {
      var sp = h("span", "tb-stat" + (cls ? " " + cls : ""));
      sp.appendChild(document.createTextNode(label + " "));
      sp.appendChild(h("b", null, value));
      return sp;
    }
    function sep() { return h("span", "tb-dot-sep", "·"); }

    // 日期只出现一次：观察台右上已有日期选择器（显示"你在看哪天"），
    // 这里就不再重复输出"数据截止"日期，否则顶部两个日期并排。
    // 其他页面没有选择器，仍由这里显示数据截止日。
    var pickSlot = document.getElementById("datepick-slot");
    var hasPicker = !!(pickSlot && pickSlot.childNodes.length);
    if (!hasPicker) {
      var dateStat = h("span", "tb-stat");
      dateStat.appendChild(h("b", null, asOf ? String(asOf).slice(5, 10) : "—"));
      metaEl.appendChild(dateStat);
    }

    // 刷新时刻徽章：放到顶部正中的独立槽位，不跟 status 挤在左边。
    var clockEl = document.getElementById("clock-slot");
    if (clockEl) clockEl.textContent = "";
    if (_lastRefreshAt) {
      var badge = h("span", "refresh-badge", String(_lastRefreshAt).slice(11, 16));
      badge.title = "数据截止 " + (asOf ? fmtTs(asOf) : "—") +
                    " ET · 刷新于 " + fmtTs(_lastRefreshAt) + " ET";
      (clockEl || metaEl).appendChild(badge);
      // 新鲜度状态灯：每分钟刷新成功就保持绿；超过 1 分钟没再刷新就变灰，
      // 说明这个时刻已经不是最新的。70 秒 = 60 秒刷新间隔 + 10 秒余量，避免刚好卡点闪灰。
      var remain = 70000 - (Date.now() - Date.parse(_lastRefreshAt));
      if (remain > 0) {
        badge.classList.add("on");
        if (_refreshTimer) clearTimeout(_refreshTimer);
        _refreshTimer = setTimeout(function () { badge.classList.remove("on"); }, remain);
      }
    }

    if (status) {
      var parts = String(status).split(" · ");
      for (var i = 0; i < parts.length; i++) {
        // 徽章已经挪到中间的槽位，meta 里可能只剩 status——第一个前面不再补分隔点。
        if (metaEl.childNodes.length) metaEl.appendChild(sep());
        var seg = parts[i];
        var m = seg.match(/^(.*?) ([-+0-9—.]+.*)$/);
        if (m) {
          metaEl.appendChild(stat(m[1], m[2]));
        } else {
          metaEl.appendChild(h("span", "tb-stat", seg));
        }
      }
    }
  }

  function hasPosition(p) {
    return p === 0 || p === 1 || p === 2;
  }

  function posGlyph(p) {
    return h("span", "badge-glyph", p === 2 ? "▲" : (p === 0 ? "▼" : "■"));
  }

  // 位置 + 距梯沿合一：图标表三态，数字表距离，颜色按位置。
  // 基准由 L2 按 position 选好：站上看上沿，带内/跌破看下沿——数字正负同义（正=在参考沿上方）。
  // 这里只负责把基准写成小字，不在前端重算。
  function posDist(p, dist) {
    if (!hasPosition(p)) return h("span", "faint", "—");
    var el = h("span", "pos-dist p" + p);
    var main = h("span", "pos-dist-main");
    main.appendChild(posGlyph(p));
    main.appendChild(document.createTextNode(pct(dist)));
    el.appendChild(main);
    el.appendChild(h("span", "dist-label", p === 2 ? "距蓝梯上沿" : "距蓝梯下沿"));
    return el;
  }

  function actionBadge(action, reasonText, reasonCode) {
    var label = (action === "skip" && reasonText)
      ? reasonText
      : ((UI.decisionAction && UI.decisionAction[action]) || action || "—");
    var clsMap = {
      open: "badge badge-open",
      close: "badge badge-close",
      skip: "badge badge-skip",
      expired: "badge badge-expired",
      none: "badge badge-none"
    };
    var b = h("span", clsMap[action] || "badge badge-none", label);
    if (reasonCode) b.title = reasonCode;
    return b;
  }

  function renderConcepts(conceptsList) {
    var frag = document.createDocumentFragment();
    var list = Array.isArray(conceptsList) ? conceptsList : [];
    if (!list.length) {
      frag.appendChild(h("span", "faint", "—"));
      return frag;
    }
    // 概念标签可点：直接进该概念页（和首页概念卡同一路由）。
    // 行里的 concepts 只有名字、不带子类，点进去就是概念主页面——不猜 sub。
    var cb = h("a", "concept-tag", list[0]);
    cb.href = linkTo("concept", { name: list[0] });
    if (list.length > 1) cb.title = list.join(" · ") + "（点进第一个）";
    frag.appendChild(cb);
    if (list.length > 1) {
      frag.appendChild(h("span", "concept-more", "+" + (list.length - 1)));
    }
    return frag;
  }

  // 信号池每行的迷你走势：CD 日至今收盘价折线 + 蓝梯带 + 逐根 CD 买卖标记。
  // 蓝梯带用本行当前的 blueUpper/blueLower（行里已有），折线与带共用 Y 轴。
  // 后端只给收盘序列和同下标的 CD 标记，这里不重算指标、不换周期。
  function sparkline(vals, cd, blueUpper, blueLower, chg) {
    if (!Array.isArray(vals) || vals.length < 1) return null;
    var hasBand = !isMissing(blueUpper) && !isMissing(blueLower) && Number(blueUpper) >= Number(blueLower);
    var lo = Math.min.apply(null, vals);
    var hi = Math.max.apply(null, vals);
    if (hasBand) {
      lo = Math.min(lo, Number(blueLower));
      hi = Math.max(hi, Number(blueUpper));
    }
    var padY = (hi - lo) * 0.1 || 1;
    lo -= padY; hi += padY;
    var span = hi - lo || 1;

    var W = 140, H = 54, L = 4, R = 26, T = 4, B = 4;
    var plotW = W - L - R, plotH = H - T - B;
    var y = function (v) { return T + (hi - v) / span * plotH; };
    // 单点（如刚入池的周线）没有折线可连，坐标放中轴——蓝梯带照样表达位置。
    var x = function (i) {
      return vals.length === 1 ? L + plotW * 0.5 : L + plotW * i / (vals.length - 1);
    };

    // 线色只认今日涨跌（日线口径，切周期不变），CD 标记另按下标着色：
    // 涨绿、跌红、平或无数据灰。走势本身只画形状，不再自己定颜色。
    var color;
    if (isMissing(chg)) {
      color = "#64748b";
    } else {
      var c = Number(chg);
      color = c > 0 ? "#15803d" : (c < 0 ? "#b91c1c" : "#64748b");
    }
    var svg = svgEl("svg", {
      viewBox: "0 0 " + W + " " + H,
      "class": "spark", preserveAspectRatio: "none", role: "img"
    });

    if (hasBand) {
      var yu = y(Number(blueUpper)), yd = y(Number(blueLower));
      svg.appendChild(svgEl("rect", {
        x: L, y: yu.toFixed(1), width: plotW, height: Math.max(1, yd - yu).toFixed(1),
        fill: "#eff6ff", stroke: "#bfdbfe", "stroke-width": "1", rx: 2
      }));
      // 上下沿数值标在带子右端，复用大盘卡刻度的思路。
      [[num(blueUpper), yu + 3], [num(blueLower), yd + 8]].forEach(function (t) {
        var tx = svgEl("text", {
          x: W - R + 3, y: t[1].toFixed(1), "font-size": "8", fill: "#64748b"
        });
        tx.textContent = t[0];
        svg.appendChild(tx);
      });
    }

    if (vals.length > 1) {
      var pts = [];
      for (var i = 0; i < vals.length; i++) {
        pts.push(x(i).toFixed(1) + "," + y(vals[i]).toFixed(1));
      }
      svg.appendChild(svgEl("polyline", {
        points: pts.join(" "), fill: "none", stroke: color,
        "stroke-width": "1.6", "stroke-linejoin": "round", "stroke-linecap": "round",
        "vector-effect": "non-scaling-stroke"
      }));
    }

    // CD 标记：只有这根 Bar 真有 cdBuy/cdSell 才画实心圆，没信号就不画。
    // 折线颜色=今日涨跌，点色=CD 方向，两种语义分开。
    // 老快照没有 cd 数组，同样不画标记。
    var cdColor = { buy: "#15803d", sell: "#b91c1c", both: "#0f172a" };
    var cdLabel = { buy: "CD 抄底", sell: "CD 卖出", both: "CD 抄底+卖出" };
    for (var j = 0; j < vals.length; j++) {
      var mk = cd && cd[j];
      if (!mk) continue;
      var dot = svgEl("circle", {
        cx: x(j).toFixed(1), cy: y(vals[j]).toFixed(1), r: "3.6",
        fill: cdColor[mk.type], stroke: "#fff", "stroke-width": "1"
      });
      var tip = svgEl("title");
      tip.textContent = String(mk.date).slice(5) + " " + cdLabel[mk.type];
      dot.appendChild(tip);
      svg.appendChild(dot);
    }
    return svg;
  }

  function lagText(min) {
    if (isMissing(min)) return "滞后未知";
    var n = Math.round(Number(min));
    if (n < 60) return "滞后 " + n + " 分钟";
    if (n < 60 * 48) return "滞后 " + Math.round(n / 60) + " 小时";
    return "滞后 " + Math.round(n / 1440) + " 天";
  }

  // ---------- 账本审计文案 ----------
  function buyText(x) {
    var parts = [];
    if (x.cdDate) {
      var lv = x.cdLevel ? ("（" + levelName(x.cdLevel) + "）") : "";
      var waited = (x.watchDays === null || x.watchDays === undefined)
        ? "" : "（CD 后第 " + x.watchDays + " 天）";
      parts.push("CD " + lv + " " + String(x.cdDate).slice(5) + waited);
    }
    return parts.join(" · ") || "—";
  }

  // 概念是标的的身份标签，不是买入理由——做成可点徽章挂在标的列，
  // 与全站 concept-tag 同款（首页卡片 / 详情页共用）。
  function conceptBadge(x) {
    if (!x.concept) return null;
    var a = h("a", "concept-tag ledger-concept", x.concept);
    a.href = linkTo("concept", { name: x.concept });
    return a;
  }

  // ---------- 网络与反馈 ----------
  async function api(path) {
    if (STATIC) {
      var text = String(path);
      var qidx = text.indexOf("?");
      var p = qidx >= 0 ? text.slice(0, qidx) : text;
      var query = qidx >= 0 ? text.slice(qidx + 1) : "";
      var qs = new URLSearchParams(query);
      if (p === "/api/health") return SNAPSHOT.health;
      if (p === "/api/overview") {
        var ocn = qs.get("concept") || "";
        var osub = qs.get("sub") || "";
        if (!ocn) return { daily: SNAPSHOT.daily };
        return {
          daily: SNAPSHOT.daily,
          concept: SNAPSHOT.concepts[ocn + "|" + osub] ||
            { error: { message: "快照里没有这个概念" } }
        };
      }
      if (p.indexOf("/api/stock/") === 0) {
        var sym = decodeURIComponent(p.slice("/api/stock/".length));
        return SNAPSHOT.stocks[sym] ||
          { error: { message: "快照里没有这个标的" } };
      }
      throw new Error("静态快照不支持 " + path);
    }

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

  async function post(path, body) {
    if (STATIC) throw new Error("静态快照不执行写入操作");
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
    return post("/api/events", body);
  }

  // ---------- 星标：唯一的写入口 ----------
  // 所有卡片和个股详情页都调这一个，不在多处各写一遍 POST /api/starred。
  // 收藏只决定进不进收藏区，不置顶（2026-12-08 取消）。
  // onChanged(res) 给调用方做局部动作（收藏区移除卡片；详情页无需）。
  // 收藏状态全站只有一份：STARRED_SYMBOLS。任何按钮写成功后更新它，
  // 再把页面上所有同 symbol 的按钮重画——卡片、个股页不会不同步。
  function paintAllStarButtons(symbol, on) {
    document.querySelectorAll(".star-btn[data-star-sym]").forEach(function (b) {
      if (b.getAttribute("data-star-sym") === symbol) paintStarButton(b, on);
    });
  }

  function bindStarButton(btn, symbol, onChanged) {
    if (btn.__starBound) return;
    btn.__starBound = true;
    btn.setAttribute("data-star-sym", symbol);
    function setBusy(v) {
      btn.disabled = v;
      btn.classList.toggle("busy", v);
    }
    btn.addEventListener("click", function () {
      var next = !btn.classList.contains("on");
      setBusy(true);
      post("/api/starred", { symbol: symbol, starred: next }).then(function (res) {
        if (Array.isArray(res.starredSymbols)) STARRED_SYMBOLS = res.starredSymbols;
        paintAllStarButtons(symbol, next);
        setBusy(false);
        if (onChanged) onChanged(res);
      }).catch(function (err) {
        setBusy(false);
        flash("星标未保存：" + err.message, false);
      });
    });
  }

  function paintStarButton(btn, on) {
    btn.classList.toggle("on", on);
    btn.title = on ? "取消收藏" : "收藏";
  }

  function copyText(txt) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(txt).catch(function () {
        fallbackCopy(txt);
      });
    }
    fallbackCopy(txt);
    return Promise.resolve();
  }

  function fallbackCopy(txt) {
    var ta = document.createElement("textarea");
    ta.value = txt;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
  }

  function flash(text, ok) {
    var old = document.getElementById("flash");
    if (old && old.parentNode) old.parentNode.removeChild(old);

    var box = h("div", "flash " + (ok ? "ok" : "bad"));
    box.id = "flash";
    box.setAttribute("role", "status");

    var msg = h("div", "flash-msg", String(text));
    var acts = h("div", "flash-actions");

    var copyBtn = h("button", "btn btn-xs", "复制");
    copyBtn.type = "button";
    copyBtn.addEventListener("click", function () {
      copyText(String(text)).then(function () {
        copyBtn.textContent = "已复制";
        setTimeout(function () { copyBtn.textContent = "复制"; }, 1500);
      });
    });

    var closeBtn = h("button", "btn btn-xs", "关闭");
    closeBtn.type = "button";
    closeBtn.addEventListener("click", function () {
      if (box.parentNode) box.parentNode.removeChild(box);
    });

    acts.appendChild(copyBtn);
    acts.appendChild(closeBtn);
    box.appendChild(msg);
    box.appendChild(acts);

    viewEl.parentNode.insertBefore(box, viewEl);
    setTimeout(function () {
      if (box.parentNode) box.parentNode.removeChild(box);
    }, ok ? 9000 : 14000);
  }

  function renderStatus(g3Passed, info) {
    if (!footStatusEl) return;
    info = info || {};
    var parts = [];
    if (info.paramsVersion) parts.push("参数 " + versionText(info.paramsVersion));
    if (g3Passed) parts.push("影子校验已通过");
    footStatusEl.textContent = parts.join(" · ");
  }

  // ---------- 弹窗 ----------
  function openModal(title, bodyNode, onOk, okText) {
    var mask = h("div", "modal-mask");
    var box = h("div", "modal");
    box.appendChild(h("div", "modal-head", title));

    var body = h("div", "modal-body");
    body.appendChild(bodyNode);
    box.appendChild(body);

    var errBox = h("div", "modal-err");
    errBox.hidden = true;
    box.appendChild(errBox);

    var foot = h("div", "modal-foot");
    var cancelBtn = h("button", "btn", "取消");
    cancelBtn.type = "button";
    var okBtn = h("button", "btn btn-primary", okText || "确定");
    okBtn.type = "button";
    foot.appendChild(cancelBtn);
    foot.appendChild(okBtn);
    box.appendChild(foot);
    mask.appendChild(box);
    document.body.appendChild(mask);

    function close() {
      if (mask.parentNode) mask.parentNode.removeChild(mask);
    }

    cancelBtn.addEventListener("click", close);
    mask.addEventListener("click", function (ev) {
      if (ev.target === mask) close();
    });

    okBtn.addEventListener("click", function () {
      okBtn.disabled = true;
      okBtn.classList.add("busy");
      Promise.resolve().then(onOk).then(function () {
        close();
      }).catch(function (err) {
        okBtn.disabled = false;
        okBtn.classList.remove("busy");
        errBox.hidden = false;
        errBox.textContent = (err && err.message) || String(err);
      });
    });

    return close;
  }

  function removeWatchDialog(sym, level, events, onDone) {
    // events 是这张卡的全部入池信号 [{level, eventId}]。
    // 只藏显示、不写账本：下一次 CD 是新 eventId，会自动回到信号池。
    // 为什么不写 watch_remove / 为什么不填原因：理由只写在后端 read_model.hidden_ids()，
    // 前端不重复——改这里前先读那段，别把"暂时不看"改回"彻底放弃"。
    var current = null;
    for (var i = 0; i < events.length; i++) {
      if (events[i].level === level) { current = events[i].eventId; break; }
    }
    if (!current) return Promise.reject(new Error("这条入池信号没有编号，无法隐藏"));

    var allIds = events.map(function (e) { return e.eventId; }).filter(Boolean);
    var wrap = h("div");
    wrap.appendChild(h("div", "modal-label",
      "把 " + shortSym(sym) + " 从信号池隐藏："));
    var allLabel = h("label", "modal-radio");
    var rAll = h("input");
    rAll.type = "radio";
    rAll.name = "hide-scope";
    rAll.checked = true;
    allLabel.appendChild(rAll);
    allLabel.appendChild(document.createTextNode(
      "全部周期（" + allIds.length + " 条信号）"));
    wrap.appendChild(allLabel);
    var oneLabel = h("label", "modal-radio");
    var rOne = h("input");
    rOne.type = "radio";
    rOne.name = "hide-scope";
    oneLabel.appendChild(rOne);
    oneLabel.appendChild(document.createTextNode("仅当前周期 " + level));
    if (events.length < 2) oneLabel.hidden = true;
    wrap.appendChild(oneLabel);
    wrap.appendChild(h("div", "modal-note",
      "仅从信号池隐藏，不影响账本和开仓判定；该票以后再出 CD 会自动回来。"));

    openModal("移出信号池", wrap, function () {
      var ids = rAll.checked ? allIds : [current];
      return post("/api/hidden", { eventIds: ids, hidden: true }).then(function () {
        flash("已从信号池隐藏 " + shortSym(sym) +
          "（" + ids.length + " 条信号）", true);
        return onDone();
      });
    }, "确认隐藏");
  }

  function addMemberDialog(concept, sub, onDone) {
    var wrap = h("div");
    wrap.appendChild(h("div", "modal-label",
      "添加成员到「" + concept + (sub ? " · " + sub : "") + "」"));
    var input = h("input", "modal-input");
    input.type = "text";
    input.placeholder = "输入富途代码，如 US.NVDA";
    wrap.appendChild(input);
    wrap.appendChild(h("div", "modal-note",
      "添加后自动抓取六周期 K 线（REST，不占 OpenD 额度）；仅添加个股，不添加 ETF 或指数。"));

    openModal("添加概念成员", wrap, function () {
      var sym = (input.value || "").trim().toUpperCase();
      if (!sym) return Promise.reject(new Error("代码不能为空"));
      return post("/api/concepts", {
        action: "add",
        concept: concept,
        sub: sub,
        symbol: sym
      }).then(function (res) {
        // 清单写入成功后立刻触发抓数，不等它跑完：抓数是后台 job，
        // 进度在设置页的同步面板看。没数据时页面照实显示，不填 0。
        // make_ready 与异常清单「补拉异常数据」同一套：抓完 K 线顺带补事实表 + RS 投影，
        // 新票一步到位，不必再单独补拉（判定扫描仍走 /api/run，两者一致）。
        if (res && res.deduped) {
          flash(sym + " 已在 " + concept + " 中，未重复抓数", true);
          return onDone();
        }
        return post("/api/fetch", { symbols: [sym], make_ready: true }).then(function () {
          flash("已添加 " + sym + " 到 " + concept + "，正在后台抓取六周期 K 线并补事实表与 RS 投影；完成后刷新页面", true);
          return onDone();
        });
      });
    }, "添加");

    input.focus();
  }

  function removeMemberDialog(concept, sub, symbol, onDone) {
    var wrap = h("div");
    wrap.appendChild(h("div", "modal-label",
      "从「" + concept + (sub ? " · " + sub : "") + "」移除 " + shortSym(symbol) + "？"));
    wrap.appendChild(h("div", "modal-note",
      "只从概念清单移除，不影响已有账本记录和 K 线数据。"));
    openModal("移除概念成员", wrap, function () {
      return post("/api/concepts", {
        action: "remove", concept: concept, sub: sub, symbol: symbol
      }).then(function () {
        flash("已从 " + concept + " 移除 " + shortSym(symbol), true);
        return onDone();
      });
    }, "确认移除");
  }

  function addConceptDialog(onDone) {
    var wrap = h("div");
    wrap.appendChild(h("div", "modal-label", "新概念名称"));
    var input = h("input", "modal-input");
    input.type = "text";
    input.placeholder = "例如：光通信";
    wrap.appendChild(input);
    wrap.appendChild(h("div", "modal-note",
      "新建后到概念详情页添加成员。"));

    openModal("新建概念", wrap, function () {
      var name = (input.value || "").trim();
      if (!name) return Promise.reject(new Error("概念名不能为空"));
      return post("/api/concepts", {
        action: "addconcept",
        concept: name
      }).then(function () {
        flash("已新建概念：" + name, true);
        return onDone();
      });
    }, "新建");

    input.focus();
  }

  // ---------- 通用表格骨架 ----------
  function buildCardTable(cols, rows, rowBuilder) {
    var wrap = h("div", "tbl-wrap cards-wrap");
    var tbl = h("table", "cards");
    var thead = h("thead");
    var trHead = h("tr");
    for (var i = 0; i < cols.length; i++) {
      trHead.appendChild(h("th", cols[i][1], cols[i][0]));
    }
    thead.appendChild(trHead);
    tbl.appendChild(thead);

    var frag = document.createDocumentFragment();
    for (var r = 0; r < rows.length; r++) {
      frag.appendChild(rowBuilder(rows[r]));
    }
    var tbody = h("tbody");
    tbody.appendChild(frag);
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    return wrap;
  }

  // ---------- 公共卡片骨架（大盘 / 收藏 / 信号池 / 概念成员共用） ----------
  // 一只票 + 一个周期 = 一张卡，每卡自带周期 Tab（概念页点一张卡会联动全部）。
  // opts:
  //   meta(x)      副标题文字
  //   foot(x)      footer 节点（黄梯 / 操作按钮 / 移除）
  // 概念标签、星标、周期 Tab、折线、位置都内置——全站卡片同款。
  //   defaultLevel 首帧周期
  //   chgOf(x)     今日涨跌的来源；默认 x.chg，概念成员行注入 brief 查询
  //                （成员行不带行情字段，守卫守的就是这条）
  // 价格时刻小标：只在有实时快照时出现（quote.priceAsOf）。
  function priceAtTag(asOf) {
    if (!asOf) return null;
    var el = h("span", "price-at", String(asOf).slice(11, 16));
    el.title = "价格截至 " + fmtTs(asOf) + " ET";
    return el;
  }

  function makePoolCard(x, opts) {
    opts = opts || {};
    var chgOf = opts.chgOf || function (row) { return row.chg; };
    var chg = chgOf(x);
    var byLevel = x.byLevel || {};
    var symHref = linkTo("symbol", { symbol: x.symbol });
    var card = h("div", "pool-card" + (x.canOpen === true ? " can-open" : ""));
    card.setAttribute("data-sym", x.symbol);

    var top = h("div", "pool-card-top");
    var idBox = h("div", "pool-card-id");
    var symRow = h("div", "pool-card-sym-row");
    var symLink = h("a", "pool-card-sym", shortSym(x.symbol));
    symLink.href = symHref;
    if (x.name) symLink.title = x.name;
    symRow.appendChild(symLink);
    // 个股 RS：紧贴代码放一个小徽章，不另起一行；查不到就不渲染。
    var cardRs = rsOf(x.symbol);
    if (cardRs !== null) {
      var rsBadge = h("span", "rs-badge", cardRs);
      rsBadge.title = "相对强度（全市场百分位）";
      symRow.appendChild(rsBadge);
    }
    // 收藏按钮所有卡都有：收藏 = 进收藏区，不置顶。静态快照只读不写。
    if (!STATIC && x.symbol) {
      var starBtn = h("button", "star-btn", "★");
      starBtn.type = "button";
      var isStarred = STARRED_SYMBOLS.indexOf(x.symbol) >= 0;
      paintStarButton(starBtn, isStarred);
      bindStarButton(starBtn, x.symbol, opts.onStarChanged);
      symRow.appendChild(starBtn);
    }
    // 概念标签所有卡都显示（有才出，没有不出）——和星标一样内置。
    var conceptFrag = renderConcepts(x.concepts);
    if (conceptFrag.childNodes.length) symRow.appendChild(conceptFrag);
    idBox.appendChild(symRow);
    idBox.appendChild(h("div", "pool-card-meta", opts.meta ? opts.meta(x) : ""));
    top.appendChild(idBox);
    var priceBox = h("div", "pool-card-price");
    // 今日涨跌固定日线口径，切周期不变——创建时设一次，paint 不碰。
    // 行级 chg（quote 顶层投影），和折线颜色同源。
    priceBox.appendChild(h("div", "pool-card-chg " + cls4(chg), pct(chg)));
    var closeEl = h("div", "pool-card-close", "");
    priceBox.appendChild(closeEl);
    top.appendChild(priceBox);
    card.appendChild(top);

    // 周期控制器插槽：由调用方塞入 makePoolSeg(el)。
    var segSlot = h("div", "pool-card-seg");
    card.appendChild(segSlot);

    var slice = h("div", "pool-card-slice");
    var sparkBox = h("div");
    sparkBox.style.flex = "0 0 auto";
    slice.appendChild(sparkBox);
    var stats = h("div", "pool-card-stats");
    var posBox = h("div");
    stats.appendChild(posBox);
    slice.appendChild(stats);
    card.appendChild(slice);

    if (opts.foot) card.appendChild(opts.foot(x));

    function paint(lv) {
      var v = byLevel[lv] || {};
      closeEl.textContent = "";
      closeEl.appendChild(h("span", null, num(v.close)));
      var at = priceAtTag(x.priceAsOf);
      if (at) closeEl.appendChild(at);
      sparkBox.textContent = "";
      sparkBox.appendChild(sparkline(v.spark, v.sparkCd, v.blueUpper, v.blueLower, chg) || h("span", "faint", "—"));
      sparkBox.title = levelName(lv) + " · 该周期 CD 日起收盘走势（含蓝梯带与 CD 买卖标记）";
      posBox.textContent = "";
      posBox.appendChild(posDist(v.position, v.distBlueUpper));
    }

    // 首帧：有 byLevel 取默认周期；归档页没有 byLevel 时退回行自带字段。
    var first = opts.defaultLevel || "daily";
    if (byLevel[first]) {
      paint(first);
    } else {
      closeEl.textContent = "";
      closeEl.appendChild(h("span", null, num(x.close)));
      var at0 = priceAtTag(x.priceAsOf);
      if (at0) closeEl.appendChild(at0);
      sparkBox.appendChild(sparkline(x.spark, x.sparkCd, x.blueUpper, x.blueLower, chg) || h("span", "faint", "—"));
      posBox.appendChild(posDist(x.position, x.distBlueUpper));
    }

    card.addEventListener("click", function (ev) {
      if (ev.target.closest("button, a")) return;
      navigate(symHref);
    });

    return { card: card, paint: paint, segSlot: segSlot };
  }

  // 公共周期 Tab。全站只认 byLevel 一种数据形状：
  //   keys   = 这个视图有数据的全部周期（不是"有信号的周期"）
  //   value  = 该周期切片，cdBuy/cdSell 画底部三态线（绿/红/各半）
  // 点哪个周期由 onPick 决定影响范围（本卡 or 全部卡）。
  // 概念页传的是板块级 byLevel（任一成员命中即 true），形状相同。
  function makePoolSeg(byLevel, onPick, initial) {
    var wrap = h("div", "pool-card-seg");
    var seg = h("div", "pool-seg");
    var pills = [];
    Object.keys(byLevel || {}).forEach(function (lv) {
      var v = byLevel[lv] || {};
      var buy = !!v.cdBuy, sell = !!v.cdSell;
      // 状态也挂在按钮上：文字颜色跟 CD 走（绿字/红字/都有=黑字），
      // 线只负责画在按钮底边。两处读同一对布尔，不另造数据。
      var sig = buy && sell ? "both" : (buy ? "buy" : (sell ? "sell" : ""));
      var btn = h("button", "pool-seg-btn" + (sig ? " seg-" + sig : ""));
      btn.type = "button";
      btn.setAttribute("data-level", lv);
      btn.appendChild(h("span", "seg-label", levelName(lv)));
      if (buy || sell) {
        var bar = h("i", "cd-bar " + sig);
        bar.title = levelName(lv) + " 近 5 日 " +
          (buy && sell ? "抄底 + 卖出" : (buy ? "抄底" : "卖出"));
        btn.appendChild(bar);
      }
      btn.title = "切到 " + levelName(lv) + " 的行情（只改展示，不影响判定）";
      btn.addEventListener("click", function (ev) {
        ev.stopPropagation();
        setActive(lv);
        onPick(lv);
      });
      seg.appendChild(btn);
      pills.push({ lv: lv, el: btn });
    });
    if (!pills.length) seg.appendChild(h("span", "faint", "—"));
    wrap.appendChild(seg);

    function setActive(lv) {
      for (var i = 0; i < pills.length; i++) {
        pills[i].el.classList.toggle("on", pills[i].lv === lv);
      }
    }
    if (initial) setActive(initial);
    return { el: wrap, setActive: setActive };
  }

  // ---------- 摘要卡与大盘卡 ----------
  function statCard(label, val, hint, cls) {
    var c = h("div", "card");
    c.appendChild(h("div", "card-label", label));
    c.appendChild(h("div", "card-num" + (cls ? " " + cls : ""), val));
    if (hint) c.appendChild(h("div", "card-hint", hint));
    return c;
  }

  // 大盘 / 收藏共用：黄梯区间。
  // CD 命中已由周期 Tab 底部的绿/红线表达，这里不再重复列一遍周期名。
  function ladderFoot(x) {
    var foot = h("div", "mk-foot");
    foot.appendChild(h("span", "mk-yellow",
      "黄梯 " + num(x.yellowLower) + " ~ " + num(x.yellowUpper)));
    return foot;
  }

  // ---------- 外部数据：大盘健康 & 全市场 RS（只展示，不进判定） ----------
  // stance → 颜色照对方组件（MarketHealthExposure.jsx），不自行改配色。
  var STANCE_COLORS = {
    "Power Trend": "#2e7d32",
    "Confirmed Uptrend": "#66bb6a",
    "Uptrend Under Pressure": "#f9a825",
    "Downtrend/Caution": "#ef6c00",
    "Correction — In Cash": "#c62828"
  };
  function stanceColor(stance) {
    return STANCE_COLORS[stance] || "#9e9e9e";
  }

  var STANCE_LABELS = {
    "Power Trend": "强势趋势",
    "Confirmed Uptrend": "确认上升趋势",
    "Uptrend Under Pressure": "承压上升趋势",
    "Downtrend/Caution": "下降趋势 / 谨慎",
    "Correction — In Cash": "调整 — 持币"
  };
  function stanceText(stance) {
    return STANCE_LABELS[stance] || stance || "—";
  }

  var TREND_LABELS = { up: "上升", down: "下降", neutral: "中性" };
  function trendText(trend) {
    return TREND_LABELS[trend] || trend || "-";
  }

  var COMPONENT_LABELS = {
    base: "基准分",
    below_200dma: "200 日均线下方",
    dist_from_200dma: "距 200 日均线",
    dist_from_50dma: "距 50 日均线",
    dist_200dma: "距 200 日均线",
    dist_50dma: "距 50 日均线",
    distribution_drag: "派发拖累",
    heavy_distribution: "重度派发",
    ma_alignment: "均线排列",
    vix_elevated_penalty: "VIX 偏高扣分",
    vix_penalty: "VIX 扣分",
    net4pct_penalty: "净涨 4% 扣分",
    distribution: "派发"
  };
  function componentLabel(key) {
    return COMPONENT_LABELS[key] || humanizeKey(key);
  }

  // 全站只有 HEALTH 一份；不另存 RS_MAP / GROUP_RS（副本刷新后不同步）。
  function healthPayload() { return (HEALTH && HEALTH.marketHealth) || null; }
  function rsPayload() { return (HEALTH && HEALTH.rs) || null; }

  function rsOf(sym) {
    var rs = rsPayload();
    if (!rs || !rs.bySymbol) return null;
    var rec = rs.bySymbol[sym];
    var v = (rec && typeof rec === "object") ? rec.rs : rec;
    return (v === undefined || v === null || isNaN(v)) ? null : Number(v);
  }

  function cardRsOf(c) {
    var rs = rsPayload();
    if (!rs || !rs.groups) return null;
    for (var i = 0; i < rs.groups.length; i++) {
      var g = rs.groups[i];
      if (g.name === c.concept && (g.sub || "") === (c.sub || "")) {
        var v = g.rs;
        return (v === undefined || v === null || isNaN(v)) ? null : Number(v);
      }
    }
    return null;
  }

  // 多周期表按“概念组”排序用：同一父概念有多个子类时取最强子类 RS；
  // 没有任何 RS 的组返回 null，排最后。
  function conceptRsOf(name) {
    var rs = rsPayload();
    if (!rs || !rs.groups || !name) return null;
    var best = null;
    for (var i = 0; i < rs.groups.length; i++) {
      var g = rs.groups[i];
      if (g.name !== name) continue;
      var v = g.rs;
      if (v === undefined || v === null || isNaN(v)) continue;
      v = Number(v);
      if (best === null || v > best) best = v;
    }
    return best;
  }

  function humanizeKey(key) {
    return String(key).split("_").map(function (part) {
      return part ? part.charAt(0).toUpperCase() + part.slice(1) : "";
    }).join(" ");
  }

  function isoParts(iso) {
    var s = String(iso || "");
    if (s.length < 10) return null;
    var mi = Number(s.slice(5, 7));
    var di = Number(s.slice(8, 10));
    if (!mi || mi < 1 || mi > 12 || isNaN(di)) return null;
    return { month: mi, day: di };
  }

  function slashDate(iso) {
    var d = isoParts(iso);
    return d ? (d.month + "/" + d.day) : String(iso || "");
  }

  // 周期文案照对方规则：rally_attempt / correction / uptrend(有无跟随日)。
  function cycleText(p) {
    if (!p) return "—";
    if (p.cycleState === "rally_attempt") return "反弹尝试第 " + p.rallyDay + " 天";
    if (p.cycleState === "correction") return "调整";
    if (p.cycleState === "uptrend") {
      return p.followThroughDate
        ? ("上升趋势（跟随日 " + p.followThroughDate + "）")
        : "上升趋势";
    }
    return "—";
  }

  function divergenceText(mh) {
    var d = mh.breadthDivergence;
    if (!d || d.flagged !== true) return null;
    var lows = d.new_low_52week_count;
    var highs = d.new_high_52week_count;
    var extra = lows > highs
      ? ("，新低 " + lows + " 只 / 新高 " + highs + " 只") : "";
    return "背离：指数距高点 " + num(Math.abs(d.index_off_high_pct), 1) +
      "%，" + num(d.above_sma200_pct, 0) +
      "% 的股票在 200 日均线上方" + extra;
  }

  var FTD_TEMPLATE_SESSIONS = 5;

  function templateEntriesText(q) {
    var entries = q.new_template_entries;
    if (entries === null || entries === undefined) return null;
    var counted = entries + " 只新进多头排列";
    var known = q.template_entry_sessions;
    var window = q.template_window_sessions;
    if (known === FTD_TEMPLATE_SESSIONS) {
      return counted + "（" + FTD_TEMPLATE_SESSIONS + " 个交易日内）";
    }
    var soFar = window < FTD_TEMPLATE_SESSIONS ? "，截至目前" : "";
    if (known === window) {
      return counted + "（已统计 " + window + "/" + FTD_TEMPLATE_SESSIONS +
        " 个交易日" + soFar + "）";
    }
    return counted + "（按 " + known + "/" + window +
      " 个交易日统计" + soFar + "）";
  }

  function ftdQualityText(q) {
    if (!q) return null;
    var parts = [];
    if (q.near_high_share !== null && q.near_high_share !== undefined) {
      parts.push("4% 涨幅股中 " + num(q.near_high_share * 100, 0) + "% 接近高点（" +
        q.up_4pct_near_high_count + " / " + q.stocks_up_4pct + "）");
    }
    var te = templateEntriesText(q);
    if (te) parts.push(te);
    if (!parts.length) return null;
    return "跟随日 " + slashDate(q.ftd_date) + "：" + parts.join(" · ");
  }

  // 半圆仪表：150x150，r=64.5、w=21，角度照对方。
  var GAUGE_C = 75;
  var GAUGE_R = 64.5;
  var GAUGE_W = 21;

  function gaugeArc(score) {
    var angle = Math.PI * (1 - score / 100);
    var x = GAUGE_C + GAUGE_R * Math.cos(angle);
    var y = GAUGE_C - GAUGE_R * Math.sin(angle);
    return "M" + (GAUGE_C - GAUGE_R) + "," + GAUGE_C +
      "A" + GAUGE_R + "," + GAUGE_R + ",0,0,1," +
      x.toFixed(3) + "," + y.toFixed(3);
  }

  function inkOn(hex) {
    var s = String(hex || "").replace("#", "");
    if (s.length !== 6) return "#fff";
    var r = parseInt(s.slice(0, 2), 16);
    var g = parseInt(s.slice(2, 4), 16);
    var b = parseInt(s.slice(4, 6), 16);
    return ((0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.6) ? "#0f172a" : "#fff";
  }

  function exposureGauge(score, color) {
    var wrap = h("div", "mh-gauge");
    var svg = svgEl("svg", {
      // 只留上半圆（含描边），下半格是空白，会把 stance 徽章推得很远
      viewBox: "0 0 150 86", width: "100%", height: "100%",
      role: "img", "aria-label": "仓位评分 " + num(score, 0) + " / 100"
    });
    svg.appendChild(svgEl("path", {
      d: gaugeArc(100), fill: "none", stroke: "var(--line)",
      "stroke-width": GAUGE_W, "stroke-linecap": "round"
    }));
    var value = Number(score);
    if (!isNaN(value) && value > 0) {
      svg.appendChild(svgEl("path", {
        d: gaugeArc(Math.min(100, value)), fill: "none", stroke: color,
        "stroke-width": GAUGE_W, "stroke-linecap": "round"
      }));
    }
    wrap.appendChild(svg);
    var over = h("div", "mh-gauge-text");
    var big = h("div", "mh-gauge-score", num(score, 0));
    big.style.color = color;
    over.appendChild(big);
    over.appendChild(h("div", "mh-gauge-cap", "/ 100 仓位"));
    wrap.appendChild(over);
    return wrap;
  }

  var mhGradSeq = 0;

  function exposureTimeline(history, color) {
    var wrap = h("div", "mh-timeline");
    var tip = h("div", "mh-tip");
    tip.hidden = true;
    wrap.appendChild(tip);

    var H = 170;
    var ML = 30, MR = 8, MT = 6, MB = 20;
    var W = 420, plotL = ML, plotR = W - MR, plotB = H - MB;
    var last = history.length - 1;
    var step = 0;
    var gradId = "mh-grad-" + (++mhGradSeq);
    var cross, crossLine, crossDot;

    var svg = svgEl("svg", {
      viewBox: "0 0 " + W + " " + H, "class": "mh-timeline-svg",
      role: "img", "aria-label": "仓位评分走势"
    });
    wrap.appendChild(svg);

    function xAt(i) { return last > 0 ? plotL + i * step : (plotL + plotR) / 2; }
    function yAt(v) {
      return plotB - (Math.min(100, Math.max(0, Number(v))) / 100) * (plotB - MT);
    }
    function hasScore(p) {
      return p && p.exposureScore !== null && p.exposureScore !== undefined &&
        !isNaN(p.exposureScore);
    }

    function draw() {
      clear(svg);
      var defs = svgEl("defs", {});
      var grad = svgEl("linearGradient", { id: gradId, x1: "0", y1: "0", x2: "0", y2: "1" });
      grad.appendChild(svgEl("stop", { offset: "0%", "stop-color": color, "stop-opacity": "0.4" }));
      grad.appendChild(svgEl("stop", { offset: "100%", "stop-color": color, "stop-opacity": "0.02" }));
      defs.appendChild(grad);
      svg.appendChild(defs);

      [0, 25, 50, 75, 100].forEach(function (tick) {
        svg.appendChild(svgEl("line", {
          x1: plotL, x2: plotR, y1: yAt(tick), y2: yAt(tick),
          stroke: "var(--line-strong)", "stroke-opacity": "0.35", "stroke-dasharray": "3 3"
        }));
        var t = svgEl("text", {
          x: plotL - 6, y: yAt(tick), "text-anchor": "end",
          "dominant-baseline": "middle", "font-size": "10", fill: "var(--faint)"
        });
        t.textContent = String(tick);
        svg.appendChild(t);
      });

      var tickCount = Math.min(history.length, Math.max(2, Math.floor((plotR - plotL) / 80)));
      var idxs = [];
      for (var k = 0; k < tickCount; k++) {
        var idx = tickCount > 1 ? Math.round(k * last / (tickCount - 1)) : 0;
        if (idxs.indexOf(idx) < 0) idxs.push(idx);
      }
      idxs.forEach(function (i) {
        var xt = svgEl("text", {
          x: xAt(i), y: H - 6,
          "text-anchor": (last > 0 && i === last) ? "end" : "middle",
          "font-size": "10", fill: "var(--faint)"
        });
        xt.textContent = slashDate(history[i].date);
        svg.appendChild(xt);
      });

      var segments = [];
      var run = [];
      history.forEach(function (p, i) {
        if (hasScore(p)) {
          run.push([xAt(i), yAt(p.exposureScore)]);
        } else if (run.length) {
          segments.push(run);
          run = [];
        }
      });
      if (run.length) segments.push(run);

      segments.forEach(function (seg) {
        if (seg.length === 1) {
          svg.appendChild(svgEl("circle", {
            cx: seg[0][0], cy: seg[0][1], r: 2.5, fill: color
          }));
          return;
        }
        var d = "M" + seg[0][0] + "," + seg[0][1];
        for (var i = 1; i < seg.length; i++) d += "L" + seg[i][0] + "," + seg[i][1];
        var area = d + "L" + seg[seg.length - 1][0] + "," + plotB +
          "L" + seg[0][0] + "," + plotB + "Z";
        svg.appendChild(svgEl("path", { d: area, fill: "url(#" + gradId + ")" }));
        svg.appendChild(svgEl("path", {
          d: d, fill: "none", stroke: color, "stroke-width": 2
        }));
      });

      function markers(flag, fill, stroke, strokeWidth) {
        history.forEach(function (p, i) {
          if (!p[flag] || !hasScore(p)) return;
          svg.appendChild(svgEl("circle", {
            cx: xAt(i), cy: yAt(p.exposureScore), r: 4,
            fill: fill, stroke: stroke, "stroke-width": strokeWidth
          }));
        });
      }
      markers("followThrough", "#2563eb", "var(--card)", 1.5);
      markers("failedFtd", "var(--card)", "#b91c1c", 2);

      cross = svgEl("g", {});
      cross.style.display = "none";
      crossLine = svgEl("line", {
        y1: MT, y2: plotB, stroke: "var(--muted)", "stroke-opacity": "0.5"
      });
      crossDot = svgEl("circle", { r: 4, fill: color, stroke: "var(--card)", "stroke-width": 1.5 });
      cross.appendChild(crossLine);
      cross.appendChild(crossDot);
      svg.appendChild(cross);
    }

    function layout(width) {
      var next = Math.max(260, Math.round(width || 0));
      if (!next) return;
      W = next;
      plotR = W - MR;
      plotB = H - MB;
      step = last > 0 ? (plotR - plotL) / last : 0;
      svg.setAttribute("viewBox", "0 0 " + W + " " + H);
      draw();
    }

    layout(420);
    requestAnimationFrame(function () { layout(wrap.clientWidth); });
    if (typeof ResizeObserver !== "undefined") {
      var ro = new ResizeObserver(function () { layout(wrap.clientWidth); });
      ro.observe(wrap);
      registerCleanup(function () { ro.disconnect(); });
    }

    function showAt(i) {
      var p = history[i];
      if (!p) return;
      var x = xAt(i);
      crossLine.setAttribute("x1", x);
      crossLine.setAttribute("x2", x);
      if (hasScore(p)) {
        crossDot.setAttribute("cx", x);
        crossDot.setAttribute("cy", yAt(p.exposureScore));
        crossDot.style.display = "";
      } else {
        crossDot.style.display = "none";
      }
      cross.style.display = "";
      clear(tip);
      tip.appendChild(h("div", "mh-tip-date", p.date || ""));
      tip.appendChild(h("div", "mh-tip-score",
        num(p.exposureScore, 0) + " · " + stanceText(p.stance)));
      var cyc = cycleText(p);
      if (cyc !== "—") tip.appendChild(h("div", "mh-tip-cycle", cyc));
      if (p.followThrough) tip.appendChild(h("div", "ftd", "● 跟随日"));
      if (p.failedFtd) tip.appendChild(h("div", "fftd", "○ 跟随日失败"));
      tip.hidden = false;
      tip.style.left = (x / W * 100) + "%";
      tip.style.transform = x > W / 2
        ? "translateX(calc(-100% - 8px))" : "translateX(8px)";
    }

    function hideTip() {
      if (cross) cross.style.display = "none";
      tip.hidden = true;
    }

    svg.addEventListener("pointermove", function (ev) {
      if (!history.length) return;
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var x = (ev.clientX - rect.left) * (W / rect.width);
      var i = step ? Math.min(last, Math.max(0, Math.round((x - plotL) / step))) : 0;
      showAt(i);
    });
    svg.addEventListener("pointerleave", hideTip);

    return wrap;
  }

  function mhCompRow(label, value, cls) {
    var row = h("div", "mh-why-row");
    row.appendChild(h("span", "mh-why-key", label));
    row.appendChild(h("span", "mh-why-val" + (cls ? " " + cls : ""), value));
    return row;
  }

  function marketHealthSection() {
    var sec = h("section");
    sec.setAttribute("data-anchor", "health");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "大盘健康与仓位"));
    var mh = healthPayload();
    if (mh) {
      head.appendChild(h("span", "sec-count",
        (mh.date ? String(mh.date).slice(5) : "—") + " · " + (mh.benchmarkSymbol || "")));
    }
    sec.appendChild(head);

    if (!mh) {
      sec.appendChild(h("div", "empty", "无数据"));
      return sec;
    }

    var color = stanceColor(mh.stance);
    var panel = h("div", "mh-panel");
    var grid = h("div", "mh-grid");

    // 左：仪表 + stance + 读数 + 两条提示
    var left = h("div");
    left.appendChild(exposureGauge(mh.exposureScore, color));
    var chipWrap = h("div", "mh-stance");
    var chip = h("span", "mh-chip", stanceText(mh.stance));
    chip.style.background = color;
    chip.style.color = inkOn(color);
    chipWrap.appendChild(chip);
    left.appendChild(chipWrap);

    var readout = h("div", "mh-readout");
    var bd = mh.breadthDivergence || {};
    var newHigh = bd.new_high_52week_count;
    var newLow = bd.new_low_52week_count;
    var highLowText = (newHigh !== null && newHigh !== undefined &&
      newLow !== null && newLow !== undefined)
      ? (String(newHigh) + " / " + String(newLow)) : "-";
    [
      ["派发日", mh.distributionDays !== null && mh.distributionDays !== undefined ? String(mh.distributionDays) : "-"],
      ["趋势", trendText(mh.trend)],
      ["市场周期", cycleText(mh)],
      ["VIX", mh.vix !== null && mh.vix !== undefined ? num(mh.vix, 1) : "-"],
      ["52周新高/新低", highLowText]
    ].forEach(function (pair) {
      readout.appendChild(h("span", "mh-readout-label", pair[0]));
      readout.appendChild(h("span", "mh-readout-val", pair[1]));
    });
    left.appendChild(readout);

    var divText = divergenceText(mh);
    if (divText) left.appendChild(h("span", "mh-note warn", divText));
    var ftdText = ftdQualityText(mh.ftdQuality);
    if (ftdText) left.appendChild(h("span", "mh-note muted", ftdText));
    grid.appendChild(left);

    // 中：60 天 exposure 折线（history 全量）
    var mid = h("div");
    var midHead = h("div", "mh-col-head");
    midHead.appendChild(h("span", null, "仓位评分走势"));
    var legend = h("div", "mh-legend");
    var hasFtd = (mh.history || []).some(function (p) { return p.followThrough; });
    var hasFailed = (mh.history || []).some(function (p) { return p.failedFtd; });
    if (hasFtd) legend.appendChild(h("span", "ftd", "● 跟随日"));
    if (hasFailed) legend.appendChild(h("span", "fftd", "○ 跟随日失败"));
    midHead.appendChild(legend);
    mid.appendChild(midHead);
    mid.appendChild(mh.history && mh.history.length
      ? exposureTimeline(mh.history, color)
      : h("div", "empty", "无数据"));
    grid.appendChild(mid);

    // 右：Why this score（base 单列，其余按返回的键渲染）
    var why = h("div", "mh-why");
    why.appendChild(h("div", "mh-why-title", "评分构成"));
    var comp = mh.components || {};
    var base = comp.base !== undefined && comp.base !== null ? comp.base : 0;
    why.appendChild(mhCompRow("基准分", num(base, 0), ""));
    Object.keys(comp).forEach(function (key) {
      if (key === "base") return;
      var isCap = key.slice(-4) === "_cap";
      var label = componentLabel(isCap ? key.slice(0, -4) : key);
      var val = comp[key];
      var text = isCap
        ? ("上限 " + num(val, 0))
        : ((Number(val) > 0 ? "+" : "") + num(val, 0));
      var cls = isCap ? "cap" : (Number(val) < 0 ? "neg" : "pos");
      why.appendChild(mhCompRow(label, text, cls));
    });
    grid.appendChild(why);

    panel.appendChild(grid);
    sec.appendChild(panel);
    return sec;
  }

  function marketSection(d) {
    var sec = h("section");
    sec.setAttribute("data-anchor", "market");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "大盘指数"));
    sec.appendChild(head);

    if (!d.market || !d.market.length) {
      sec.appendChild(h("div", "empty", "暂无大盘数据"));
      return sec;
    }

    var grid = h("div", "pool-grid");
    var frag = document.createDocumentFragment();

    d.market.forEach(function (m) {
      var current = m.level || "daily";
      var api = makePoolCard(m, {
        defaultLevel: current,
        meta: function () { return "大盘基准"; },
        foot: ladderFoot
      });
      var seg = makePoolSeg(m.byLevel || {}, function (lv) { api.paint(lv); }, current);
      api.segSlot.appendChild(seg.el);
      frag.appendChild(api.card);
    });

    grid.appendChild(frag);
    sec.appendChild(grid);
    return sec;
  }

  // ---------- CD 广度：全市场每天有多少比例的票出了 CD（对比 SPY 收盘价） ----------
  // 数据由后端从 L2 事实表现算，前端只读 d.cdBreadth 的几列数组，不重算任何指标。
  // 上下两条矮折线共享横轴：上 SPY 收盘价、下当前口径的 CD 广度百分比。
  function cdBreadthSection(d) {
    var cb = d.cdBreadth;
    var sec = h("section");
    sec.setAttribute("data-anchor", "cd-breadth");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "CD 广度 · 全市场"));
    if (!cb || !cb.dates || !cb.dates.length) {
      sec.appendChild(head);
      sec.appendChild(h("div", "empty", "无数据"));
      return sec;
    }

    var N = cb.dates.length;
    var MODES = [
      { key: "buy", label: "买入", color: "var(--up)" },
      { key: "sell", label: "卖出", color: "var(--down)" },
      { key: "both", label: "同时", color: "var(--up)" },
      { key: "net", label: "涨跌", color: "var(--neutral)", centered: true }
    ];
    var mode = "buy";
    var view = { lo: 0, hi: N - 1 };   // 可见窗口（下标），内联图与放大图共用
    var charts = [];                  // 所有图表实例，缩放/切换口径时一起重画
    var tabBtns = [];
    var W = 1000, H = 60, PADY = 5;

    function modeOf(k) {
      return MODES.filter(function (m) { return m.key === k; })[0];
    }
    function syncTabs() {
      tabBtns.forEach(function (x) { x.el.classList.toggle("on", x.key === mode); });
    }
    function makeTabs() {
      var tabs = h("div", "pool-seg cdb-tabs");
      MODES.forEach(function (m) {
        var b = h("button", "pool-seg-btn", m.label);
        b.type = "button";
        b.addEventListener("click", function () {
          mode = m.key;
          syncTabs();
          draw();
        });
        tabs.appendChild(b);
        tabBtns.push({ key: m.key, el: b });
      });
      return tabs;
    }
    head.appendChild(makeTabs());
    var zoomBtn = h("button", "btn cdb-zoom-btn", "放大");
    zoomBtn.type = "button";
    zoomBtn.addEventListener("click", openModal);
    head.appendChild(zoomBtn);
    syncTabs();
    sec.appendChild(head);

    function xOf(i) { return (i - view.lo) / (view.hi - view.lo) * W; }
    function lineOf(vals, yOf) {
      var pts = [], run = [];
      var from = Math.max(0, Math.floor(view.lo) - 1);
      var to = Math.min(N - 1, Math.ceil(view.hi) + 1);
      for (var i = from; i <= to; i++) {
        var v = vals[i];
        if (v === null || v === undefined) {
          if (run.length > 1) pts.push(run.join(" "));
          run = [];
          continue;
        }
        run.push(xOf(i).toFixed(1) + "," + yOf(v).toFixed(1));
      }
      if (run.length > 1) pts.push(run.join(" "));
      return pts;
    }
    function draw() {
      var lo = Math.max(0, Math.floor(view.lo));
      var hi = Math.min(N - 1, Math.ceil(view.hi));
      var cur = modeOf(mode);
      charts.forEach(function (c) {
        // 上图 SPY：纵轴按当前可见区间定，放大后细节才撑得开
        var spyVals = cb.spy, vlo = Infinity, vhi = -Infinity;
        for (var i = lo; i <= hi; i++) {
          var v = spyVals[i];
          if (v === null || v === undefined) continue;
          if (v < vlo) vlo = v;
          if (v > vhi) vhi = v;
        }
        if (vlo === Infinity) { vlo = 0; vhi = 1; }
        var spyY = function (v) { return H - PADY - (v - vlo) / (vhi - vlo || 1) * (H - 2 * PADY); };
        var r0 = c.rows[0];
        clear(r0.svg);
        r0.svg.appendChild(svgEl("polyline", {
          points: lineOf(spyVals, spyY).join(" "), fill: "none",
          stroke: "var(--blue)", "stroke-width": 1.4, class: "cdb-line"
        }));
        clear(r0.ylab);
        r0.ylab.appendChild(h("span", null, vhi.toFixed(0)));
        r0.ylab.appendChild(h("span", "cdb-ylab-lo", vlo.toFixed(0)));

        // 下图：CD 广度（0→峰值，0 在底）或涨跌净占比（-100→+100，0 居中）
        var r1 = c.rows[1];
        clear(r1.svg);
        clear(r1.ylab);
        if (mode === "net") {
          // 涨-跌净占比：0 轴居中，上下 ±100%
          var netY = function (v) { return H / 2 - v / 100 * (H / 2 - PADY); };
          r1.svg.appendChild(svgEl("line", {
            x1: 0, y1: H / 2, x2: W, y2: H / 2,
            stroke: "var(--line-strong)", "stroke-width": 1, "stroke-dasharray": "4 4"
          }));
          r1.svg.appendChild(svgEl("polyline", {
            points: lineOf(cb.netP, netY).join(" "), fill: "none",
            stroke: cur.color, "stroke-width": 1.6, class: "cdb-line"
          }));
          r1.ylab.appendChild(h("span", null, "+100%"));
          r1.ylab.appendChild(h("span", "cdb-ylab-mid", "0"));
          r1.ylab.appendChild(h("span", "cdb-ylab-lo", "-100%"));
        } else {
          // CD 广度：0 到可见区间的峰值（至少 2%，平线也看得见）
          // "同时"模式画两条线（买入绿 + 卖出红），纵轴取两者峰值。
          var keys = mode === "both" ? ["buy", "sell"] : [mode];
          var peak = 0;
          keys.forEach(function (k) {
            var arr = cb[k + "P"];
            for (var j = lo; j <= hi; j++) { if (arr[j] !== null && arr[j] > peak) peak = arr[j]; }
          });
          peak = Math.max(2, Math.ceil(peak / 2) * 2);
          var pctY = function (v) { return H - PADY - v / peak * (H - 2 * PADY); };
          keys.forEach(function (k) {
            var kc = modeOf(k);
            r1.svg.appendChild(svgEl("polyline", {
              points: lineOf(cb[k + "P"], pctY).join(" "), fill: "none",
              stroke: kc.color, "stroke-width": 1.6, class: "cdb-line"
            }));
          });
          r1.ylab.appendChild(h("span", null, peak + "%"));
          r1.ylab.appendChild(h("span", "cdb-ylab-lo", "0"));
        }
      });
    }
    function clampView(lo, hi) {
      var span = hi - lo;
      lo = Math.max(0, Math.min(lo, N - 1 - span));
      view.lo = lo;
      view.hi = lo + span;
    }
    function zoomAt(frac, deltaY) {
      var span = view.hi - view.lo;
      var ns = Math.max(8, Math.min(N - 1, span * (deltaY < 0 ? 0.8 : 1.25)));
      if (ns === span) return;
      var anchor = view.lo + frac * span;
      clampView(anchor - frac * ns, anchor + (1 - frac) * ns);
      draw();
    }
    function resetView() {
      view.lo = 0; view.hi = N - 1;
      draw();
    }
    function bindInteractions(c) {
      var host = c.host, plot = c.rows[0].plot, drag = null;
      host.addEventListener("wheel", function (e) {
        e.preventDefault();
        var pr = plot.getBoundingClientRect();
        zoomAt(Math.max(0, Math.min(1, (e.clientX - pr.left) / pr.width)), e.deltaY);
      }, { passive: false });
      host.addEventListener("pointerdown", function (e) {
        if (e.button !== 0) return;
        drag = { x: e.clientX, span: view.hi - view.lo, lo: view.lo };
        try { host.setPointerCapture(e.pointerId); } catch (err) {}
      });
      host.addEventListener("pointermove", function (e) {
        if (drag) {
          var pr = plot.getBoundingClientRect();
          var d = (e.clientX - drag.x) / pr.width * drag.span;
          clampView(drag.lo - d, drag.lo - d + drag.span);
          draw();
          c.cross.style.display = "none"; c.tip.style.display = "none";
          return;
        }
        var br = host.getBoundingClientRect(), pr2 = plot.getBoundingClientRect();
        var frac = (e.clientX - pr2.left) / pr2.width;
        if (frac < 0 || frac > 1) { c.cross.style.display = "none"; c.tip.style.display = "none"; return; }
        var i = Math.max(0, Math.min(N - 1, Math.round(view.lo + frac * (view.hi - view.lo))));
        var px = (pr2.left - br.left) + frac * pr2.width;
        c.cross.style.display = ""; c.cross.style.left = px + "px";
        c.tip.style.display = "";
        var total = cb.n[i], html = "<b>" + cb.dates[i] + "</b>"
          + "<br>SPY " + (cb.spy[i] == null ? "—" : cb.spy[i].toFixed(2));
        if (mode === "net") {
          var np = cb.netP[i];
          html += "<br><span style=\"color:var(--neutral)\">涨跌 "
            + (np == null ? "—" : "涨 " + cb.upC[i] + " / 跌 " + cb.downC[i]
               + " / 总 " + total + " = " + (np > 0 ? "+" : "") + np + "%") + "</span>";
        } else {
          var lines = mode === "both" ? ["buy", "sell"] : [mode];
          lines.forEach(function (k) {
            var kc = modeOf(k), p = cb[k + "P"][i], cnt = cb[k + "C"][i];
            html += "<br><span style=\"color:" + kc.color + "\">" + kc.label
              + " " + (p == null ? "—" : cnt + "/" + total + " = " + p + "%") + "</span>";
          });
        }
        c.tip.innerHTML = html;
        var tw = c.tip.offsetWidth, tx = px + 12;
        if (tx + tw > br.width) tx = px - tw - 12;
        c.tip.style.left = Math.max(0, tx) + "px";
        c.tip.style.top = Math.max(0, e.clientY - br.top - 10) + "px";
      });
      function endDrag() { drag = null; }
      host.addEventListener("pointerup", endDrag);
      host.addEventListener("pointercancel", endDrag);
      host.addEventListener("pointerleave", function () {
        if (drag) return;
        c.cross.style.display = "none"; c.tip.style.display = "none";
      });
      host.addEventListener("dblclick", resetView);
    }
    function makeChart(host) {
      var rows = [];
      ["spy", "breadth"].forEach(function () {
        var row = h("div", "cdb-row");
        var ylab = h("div", "cdb-ylab");
        var plot = h("div", "cdb-plot");
        var svg = svgEl("svg", { viewBox: "0 0 1000 60", preserveAspectRatio: "none", class: "cdb-svg" });
        plot.appendChild(svg);
        row.appendChild(ylab); row.appendChild(plot);
        host.appendChild(row);
        rows.push({ ylab: ylab, svg: svg, plot: plot });
      });
      var cross = h("div", "cdb-cross"); cross.style.display = "none";
      var tip = h("div", "cdb-tip"); tip.style.display = "none";
      host.appendChild(cross); host.appendChild(tip);
      var c = { host: host, rows: rows, cross: cross, tip: tip };
      bindInteractions(c);
      return c;
    }

    var modal = null;
    function onKey(e) { if (e.key === "Escape") closeModal(); }
    function closeModal() {
      if (!modal) return;
      document.removeEventListener("keydown", onKey);
      if (modal.parentNode) modal.parentNode.removeChild(modal);
      charts = charts.filter(function (c) { return c.host.parentNode !== null; });
      modal = null;
    }
    function openModal() {
      if (modal) return;
      modal = h("div", "cdb-modal");
      var bar = h("div", "cdb-modal-bar");
      bar.appendChild(h("span", "sec-title", "CD 广度 · 全市场"));
      bar.appendChild(makeTabs());
      bar.appendChild(h("span", "cdb-modal-hint", "滚轮缩放 · 拖拽平移 · 双击复位"));
      var closeBtn = h("button", "btn cdb-modal-close", "关闭");
      closeBtn.type = "button";
      closeBtn.addEventListener("click", closeModal);
      bar.appendChild(closeBtn);
      modal.appendChild(bar);
      var mBody = h("div", "cdb-body cdb-modal-body");
      modal.appendChild(mBody);
      charts.push(makeChart(mBody));
      document.body.appendChild(modal);
      document.addEventListener("keydown", onKey);
      syncTabs();
      draw();
    }

    var body = h("div", "cdb-body");
    sec.appendChild(body);
    charts.push(makeChart(body));
    draw();
    registerCleanup(function () { closeModal(); });
    return sec;
  }

  // ---------- 收藏区：与大盘同款卡，名单来自 config/starred.json ----------
  // 行情不是这里算的：每行的 byLevel 由 read_model 走 quote + _card_by_level 组装，
  // 和信号池 / 概念成员 / 大盘是同一份。前端只按周期切展示。
  function starredSection(d) {
    var rows = Array.isArray(d.starred) ? d.starred : [];
    var sec = h("section");
    sec.setAttribute("data-anchor", "starred");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "收藏"));
    head.appendChild(h("span", "sec-count", rows.length + " 只"));
    sec.appendChild(head);

    if (!rows.length) {
      var empty = h("div", "empty");
      empty.appendChild(h("b", null, "还没有收藏的票"));
      empty.appendChild(h("div", null,
        "在信号池卡片或个股页点 ★ 收藏，这里会列出它们的多周期行情。"));
      sec.appendChild(empty);
      return sec;
    }

    var grid = h("div", "pool-grid");
    var frag = document.createDocumentFragment();
    rows.forEach(function (x) {
      var api = makePoolCard(x, {
        defaultLevel: x.level,
        meta: function () { return "收藏"; },
        foot: ladderFoot,
        // 收藏区点★取消收藏 → 这张卡立刻移除（不整页刷新，保住滚动位置）。
        onStarChanged: function (res) {
          if (res && res.starred === false && api.card.parentNode) {
            api.card.parentNode.removeChild(api.card);
          }
        }
      });
      var seg = makePoolSeg(x.byLevel || {}, function (lv) { api.paint(lv); }, x.level);
      api.segSlot.appendChild(seg.el);
      frag.appendChild(api.card);
    });
    grid.appendChild(frag);
    sec.appendChild(grid);
    return sec;
  }

  // ---------- 复用个股表（信号池 + 概念成员） ----------
  function stockTable(rows, opts) {
    opts = opts || {};
    var sec = h("section");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", opts.heading || "标的清单"));
    if (opts.countText) head.appendChild(h("span", "sec-count", opts.countText));
    sec.appendChild(head);

    if (!rows || !rows.length) {
      var empty = h("div", "empty");
      empty.appendChild(h("b", null, opts.emptyTitle || "暂无标的"));
      empty.appendChild(h("div", null, opts.emptyText || ""));
      if (opts.emptyWhy) empty.appendChild(h("div", "why", opts.emptyWhy));
      sec.appendChild(empty);
      return sec;
    }

    var grid = h("div", "pool-grid");
    rows.forEach(function (w) {
      var api = makePoolCard(w, {
        defaultLevel: w.level,
        meta: function (x) {
          // 末段是**入池周期**（x.level）：这只票是因为哪个周期出 CD 才进的池。
          // 卡片上不重复列"有几个周期"——分段控制器已经能切，数字是冗余。
          // 周期名走 levelName()，和别处同一份映射，不另拼。
          return "入池 " + (x.cdDate ? String(x.cdDate).slice(5) : "—")
            + " · " + ((x.days === null || x.days === undefined) ? "—" : x.days + " 天")
            + " · " + levelName(x.level);
        },
        foot: function (x) {
          // 底部：状态 + 操作按钮（功能原样保留）
          var foot = h("div", "pool-card-foot");
          foot.appendChild(actionBadge(x.action, x.reasonText, x.reason));
          if (opts.showActions) {
            var acts = h("div", "pool-card-acts");
            if (x.canOpen === true) {
              var bOpen = h("button", "btn btn-open btn-xs", "模拟开仓");
              bOpen.type = "button";
              bOpen.setAttribute("data-open-sym", x.symbol);
              bOpen.setAttribute("data-open-level", x.level);
              acts.appendChild(bOpen);
            }
            var bRm = h("button", "btn btn-remove btn-xs", "移出信号池");
            bRm.type = "button";
            bRm.setAttribute("data-remove-sym", x.symbol);
            bRm.setAttribute("data-remove-level", x.level);
            bRm.setAttribute("data-remove-events", JSON.stringify(x.entryEvents || []));
            acts.appendChild(bRm);
            foot.appendChild(acts);
          }
          return foot;
        }
      });
      var seg = makePoolSeg(w.byLevel || {}, function (lv) { api.paint(lv); }, w.level);
      api.segSlot.appendChild(seg.el);
      // 内容签名：局部刷新时据此判断这张卡要不要重建（选中周期不算内容）。
      api.card.__sig = JSON.stringify(w);
      grid.appendChild(api.card);
    });

    sec.appendChild(grid);
    return sec;
  }

  // ---------- 信号池：整段构建 / 局部刷新 ----------
  function watchCountText(d, watchlist) {
    return watchlist.length + " 条 · 日期 " + (d.date || "—");
  }

  function watchSectionEl(d) {
    var watchlist = Array.isArray(d.watchlist) ? d.watchlist : [];
    var sec = stockTable(watchlist, {
      heading: "信号池",
      countText: watchCountText(d, watchlist),
      emptyTitle: d.isToday === false ? "该交易日观察池为空" : "今日观察池为空",
      emptyText: "CD 触发后进入观察池；当前事件数 " + (d.eventsCount || 0) + "。",
      emptyWhy: d.archived ? "历史归档视图仅展示已落盘记录，不重算。" : "无信号属于正常状态，并非系统故障。",
      showActions: true
    });
    sec.setAttribute("data-watch-section", "1");
    sec.setAttribute("data-anchor", "watch");
    return sec;
  }

  // 记录每张卡当前选中的周期（.pool-card 的 data-sym + .pool-seg-btn.on 的 data-level）。
  function capturePoolLevels(root) {
    var picked = Object.create(null);
    var cards = root.querySelectorAll(".pool-card");
    for (var i = 0; i < cards.length; i++) {
      var sym = cards[i].getAttribute("data-sym");
      var on = cards[i].querySelector(".pool-seg-btn.on");
      if (sym && on) picked[sym] = on.getAttribute("data-level");
    }
    return picked;
  }

  // 重建后把周期选择点回去；点按钮走原有 onPick（重绘该卡），不新增状态。
  function restorePoolLevels(root, picked) {
    var cards = root.querySelectorAll(".pool-card");
    for (var i = 0; i < cards.length; i++) {
      var lv = picked[cards[i].getAttribute("data-sym")];
      if (!lv) continue;
      var btns = cards[i].querySelectorAll(".pool-seg-btn");
      for (var k = 0; k < btns.length; k++) {
        if (btns[k].getAttribute("data-level") === lv) {
          if (!btns[k].classList.contains("on")) btns[k].click();
          break;
        }
      }
    }
  }

  // 重画前读一次、重画后写回。DOM 自己就是 owner，这里不新增状态源。
  // 三个实时页面共用一份——各写一套的话，漏一处就会"每分钟重置一次用户操作"。
  function captureGroupCollapse(root) {
    var out = {};
    var groups = root.querySelectorAll("tr.grp-header-row[data-collapse-key]");
    for (var i = 0; i < groups.length; i++) {
      var g = groups[i];
      out[g.getAttribute("data-collapse-key")] = !g.classList.contains("collapsed");
    }
    return out;
  }

  function restoreGroupCollapse(root, saved) {
    if (!saved) return;
    var groups = root.querySelectorAll("tr.grp-header-row[data-collapse-key]");
    for (var i = 0; i < groups.length; i++) {
      var g = groups[i];
      var expanded = saved[g.getAttribute("data-collapse-key")];
      if (expanded) setGroupCollapsed(g, false);
    }
  }

  function captureViewContext(root, key) {
    var ops = root.querySelector(".ops-panel");
    var sidebar = root.querySelector(".stock-sidebar-list");
    var layout = root.querySelector(".detail-layout");
    return {
      key: key,
      scrollY: window.scrollY,
      opsOpen: ops ? ops.open : null,
      levels: capturePoolLevels(root),
      groups: captureGroupCollapse(root),
      sidebarTop: sidebar ? sidebar.scrollTop : null,
      sidebarOpen: !!(layout && layout.classList.contains("sidebar-open")),
      crossTs: STOCK_LINK ? STOCK_LINK.crossTs : null,
      crossPrice: STOCK_LINK ? STOCK_LINK.crossPrice : null
    };
  }

  function restoreViewContext(root, c) {
    if (!c) return;
    if (c.levels && Object.keys(c.levels).length) restorePoolLevels(root, c.levels);
    restoreGroupCollapse(root, c.groups);
    if (c.opsOpen !== null) {
      var ops = root.querySelector(".ops-panel");
      if (ops) ops.open = c.opsOpen;
    }
    var sidebar = root.querySelector(".stock-sidebar-list");
    if (sidebar && c.sidebarTop !== null) sidebar.scrollTop = c.sidebarTop;
    var layout = root.querySelector(".detail-layout");
    if (layout && c.sidebarOpen) layout.classList.add("sidebar-open");
    if (STOCK_LINK) {
      STOCK_LINK.crossTs = c.crossTs;
      STOCK_LINK.crossPrice = c.crossPrice;
    }
    // 只有同一页重画才恢复滚动：从别的页切进来不该沿用旧位置。
    var r = routeInfo();
    var nowKey = r.view + "|" + (r.value || "");
    if (c.key === nowKey) window.scrollTo(0, c.scrollY);
  }

  // 按 data-sym 复用卡片：签名没变的卡保留原节点（选中周期、滚动位置都不丢），
  // 变了的整卡替换，新数据里没有的移出。新卡事件由调用方随后 bindWatchActions 补绑。
  function reconcilePoolGrid(oldGrid, newGrid) {
    var oldCards = [];
    var i, el;
    for (i = 0; i < oldGrid.children.length; i++) {
      el = oldGrid.children[i];
      if (el.classList && el.classList.contains("pool-card")) oldCards.push(el);
    }
    var oldBySym = Object.create(null);
    for (i = 0; i < oldCards.length; i++) {
      var os = oldCards[i].getAttribute("data-sym");
      if (os && !oldBySym[os]) oldBySym[os] = oldCards[i];
    }

    var newCards = [];
    for (i = 0; i < newGrid.children.length; i++) {
      el = newGrid.children[i];
      if (el.classList && el.classList.contains("pool-card")) newCards.push(el);
    }

    var kept = Object.create(null);
    var cursor = null;
    for (i = 0; i < newCards.length; i++) {
      var n = newCards[i];
      var sym = n.getAttribute("data-sym");
      var o = sym ? oldBySym[sym] : null;
      var node;
      if (o && o.__sig === n.__sig) {
        node = o;
      } else {
        if (o && o.parentNode === oldGrid) oldGrid.removeChild(o);
        node = n;
      }
      var ref = cursor ? cursor.nextSibling : oldGrid.firstChild;
      if (node !== ref) oldGrid.insertBefore(node, ref);
      kept[sym] = true;
      cursor = node;
    }

    for (i = 0; i < oldCards.length; i++) {
      var c = oldCards[i];
      if (!kept[c.getAttribute("data-sym")] && c.parentNode === oldGrid) {
        oldGrid.removeChild(c);
      }
    }
  }

  function bindWatchActions(sec, onRefresh) {
    function setBusy(btn, busy) {
      btn.disabled = busy;
      btn.classList.toggle("busy", busy);
    }

    // 收藏按钮由 makePoolCard 内置，收藏不置顶（2026-12-08），这里不再重排卡片。

    sec.querySelectorAll("button[data-open-sym]").forEach(function (btn) {
      if (btn.__watchActionBound) return;
      btn.__watchActionBound = true;
      btn.addEventListener("click", function () {
        var sym = btn.getAttribute("data-open-sym");
        var level = btn.getAttribute("data-open-level");
        setBusy(btn, true);
        postEvent({ type: "open", symbol: sym, level: level }).then(function (r) {
          if (r.deduped) {
            flash("已记账（幂等去重）：" + (r.tradeId || shortSym(sym)) + "，未重复开仓", true);
          } else {
            flash("已记模拟开仓 · " + shortSym(sym) + "（" + level + "）按 " +
              fmtTs(r.signalAt) + " 收盘价 " + num(r.price) + " 成交 · " +
              lagText(r.lagMin) + " · 佣金 " + num(r.fee), true);
          }
          // 局部刷新可能复用这张卡；不复位 busy 的话按钮会一直停在“忙”。
          setBusy(btn, false);
          return onRefresh();
        }).catch(function (err) {
          setBusy(btn, false);
          flash("模拟开仓未写入：" + err.message + "（账本未改动）", false);
        });
      });
    });

    sec.querySelectorAll("button[data-remove-sym]").forEach(function (btn) {
      if (btn.__watchActionBound) return;
      btn.__watchActionBound = true;
      btn.addEventListener("click", function () {
        var sym = btn.getAttribute("data-remove-sym");
        var level = btn.getAttribute("data-remove-level");
        var events = [];
        try { events = JSON.parse(btn.getAttribute("data-remove-events") || "[]"); }
        catch (e) { events = []; }
        removeWatchDialog(sym, level, events, onRefresh);
      });
    });
  }

  // ---------- 概念卡片网格 ----------
  function conceptSection(d, onRefresh) {
    var sec = h("section");
    sec.setAttribute("data-anchor", "concepts");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "概念板块"));
    head.appendChild(h("span", "sec-count", (d.concepts ? d.concepts.length : 0) + " 个"));

    var addConceptBtn = h("button", "btn btn-sm", "+ 新建概念");
    addConceptBtn.type = "button";
    addConceptBtn.addEventListener("click", function () {
      addConceptDialog(onRefresh);
    });
    head.appendChild(addConceptBtn);
    sec.appendChild(head);

    if (!d.concepts || !d.concepts.length) {
      var empty = h("div", "empty");
      empty.appendChild(h("b", null, "暂无概念板块"));
      empty.appendChild(h("div", null, "可点击上方“+ 新建概念”或检查概念配置。"));
      sec.appendChild(empty);
      return sec;
    }

    var grid = h("div", "grid grid-concepts");
    var frag = document.createDocumentFragment();

    // 每张概念/子类卡按自己的 RS 排：有数的在前，没数的在后，同分保持原顺序。
    var concepts = d.concepts.slice().sort(function (a, b) {
      var ra = cardRsOf(a), rb = cardRsOf(b);
      if (ra === null && rb === null) return 0;
      if (ra === null) return 1;
      if (rb === null) return -1;
      return rb - ra;
    });

    concepts.forEach(function (c) {
      var card = h("a", "concept-card");
      card.href = linkTo("concept", { name: c.concept, sub: c.sub || "" });

      // 第一行只放名称 + 涨跌幅，子板块另起一行。
      // 三个挤一行时，名称会被压成"网络 / 安全"两行——那是标题，最不该断的地方。
      var top = h("div", "cc-top");
      var line = h("div", "cc-line");
      line.appendChild(h("span", "cc-title", c.concept));
      // 每张卡用自己的成员算 RS，子类不共用父组；样式与个股卡一致。
      var grs = cardRsOf(c);
      if (grs !== null) {
        var grsBadge = h("span", "rs-badge", grs);
        grsBadge.title = "本卡成员相对强度（全市场百分位）";
        line.appendChild(grsBadge);
      }
      // 涨跌幅放右上角：成员当日涨跌的等权平均（read_model 已算好，不在这里重算）。
      if (!isMissing(c.chg)) {
        var chgEl = h("span", "cc-chg " + (Number(c.chg) >= 0 ? "up" : "down"), pct(c.chg));
        chgEl.title = "成员当日涨跌幅（等权平均）";
        line.appendChild(chgEl);
      }
      top.appendChild(line);
      if (c.sub) top.appendChild(h("div", "cc-sub", c.sub));
      card.appendChild(top);

      // 双向对峙能量条：左绿=抄底，右红=卖出，中间周期；0 折叠成淡横线。
      // 条长 = 命中数 / 板块成员数（占比），跨卡片可比；数字仍是绝对只数。
      var cd = c.cdByLevel || {};
      var total = Math.max(1, Number(c.members || 0));

      var bars = h("div", "cc-bars");
      var head = h("div", "cc-bars-head");
      head.appendChild(h("span", "cc-buy", "← 抄底"));
      head.appendChild(h("span", null, "周期"));
      head.appendChild(h("span", "cc-sell", "卖出 →"));
      bars.appendChild(head);

      LEVELS.forEach(function (lv) {
        var x = cd[lv.key] || {};
        var buy = Number(x.buy || 0), sell = Number(x.sell || 0);
        var row = h("div", "cc-bar-row");

        var left = h("div", "cc-bar-side left");
        if (buy > 0) {
          left.appendChild(h("span", "cc-bar-num buy", buy));
          var bf = h("i", "cc-bar-fill buy");
          bf.style.width = (buy / total * 100) + "%";
          left.appendChild(bf);
        } else {
          left.appendChild(h("i", "cc-bar-zero"));
        }
        row.appendChild(left);

        row.appendChild(h("span", "cc-bar-lv" + (buy || sell ? " on" : ""), lv.cn || lv.key));

        var right = h("div", "cc-bar-side right");
        if (sell > 0) {
          var sf = h("i", "cc-bar-fill sell");
          sf.style.width = (sell / total * 100) + "%";
          right.appendChild(sf);
          right.appendChild(h("span", "cc-bar-num sell", sell));
        } else {
          right.appendChild(h("i", "cc-bar-zero"));
        }
        row.appendChild(right);
        bars.appendChild(row);
      });
      card.appendChild(bars);

      var foot = h("div", "cc-foot");
      foot.appendChild(h("span", null, "成员 " + (c.members || 0)));
      card.appendChild(foot);

      frag.appendChild(card);
    });

    grid.appendChild(frag);
    sec.appendChild(grid);
    return sec;
  }

  // ---------- 多周期表（观察台 + 概念页共用） ----------
  // 9 列复合矩阵：标的 / 最新价 / 今日涨跌 + 6 个周期（位置+距梯沿+CD 合一）。
  // 概念用可折叠通栏头，替代死板的 rowspan。（2026-12-06）
  // 折叠状态 owner = DOM 自身（组头的 collapsed class），不另建全局状态源。
  // 点组头只切本组 DOM：明细行 hidden + 汇总格显隐 + colSpan，
  // **不 replaceWith 整段**——那会丢 data-anchor、把页面滚动跳走。
  // 跨刷新由 captureViewContext/restoreViewContext 读写这份 DOM 状态。

  function setGroupCollapsed(gtr, collapsed) {
    var first = gtr.querySelector("td");
    var sums = gtr.querySelectorAll("td.grp-col-sum");
    var table = gtr.closest("table");
    var spanCount = table ? table.querySelectorAll("thead th").length : 0;
    gtr.classList.toggle("collapsed", collapsed);
    first.colSpan = collapsed ? 4 : spanCount;
    // 汇总格只在折叠时显示
    for (var i = 0; i < sums.length; i++) sums[i].hidden = !collapsed;
    // 明细行：从组头往后，直到下一个组头为止
    var row = gtr.nextElementSibling;
    while (row && !row.classList.contains("grp-header-row")) {
      if (row.classList.contains("stock-row")) row.hidden = collapsed;
      row = row.nextElementSibling;
    }
  }

  function multiPeriodTable(rows, heading, countText, emptyText) {
    var sec = h("section");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", heading));
    head.appendChild(h("span", "sec-count", countText));
    sec.appendChild(head);

    if (!rows || !rows.length) {
      sec.appendChild(h("div", "empty", emptyText || "暂无多周期数据"));
      return sec;
    }

    var activeLevels = LEVELS.filter(function (lv) {
      return Number(lv.symbols || 0) > 0;
    });

    var wrap = h("div", "matrix-wrap");
    var scroll = h("div", "matrix-scroll");
    var tbl = h("table", "mp-new");
    var thead = h("thead");
    var trh = h("tr");

    var thSym = h("th", "col-sym", "标的 / 细分");
    var thPrice = h("th", "col-price", "最新价");
    var thChg = h("th", "col-chg", "今日涨跌");
    var thRs = h("th", "col-rs", "RS");
    trh.appendChild(thSym);
    trh.appendChild(thPrice);
    trh.appendChild(thChg);
    trh.appendChild(thRs);
    activeLevels.forEach(function (lv) {
      trh.appendChild(h("th", "col-tf", lv.cn || lv.key));
    });
    thead.appendChild(trh);
    tbl.appendChild(thead);

    // 按首概念聚合：组间按最强成员的位置，组内保持 brief 的传入顺序。
    var groups = [];
    var groupByName = Object.create(null);
    for (var gi = 0; gi < rows.length; gi++) {
      var gname = (rows[gi].concepts && rows[gi].concepts[0]) || "";
      if (!groupByName[gname]) {
        groupByName[gname] = { name: gname, rows: [] };
        groups.push(groupByName[gname]);
      }
      groupByName[gname].rows.push(rows[gi]);
    }

    // 组间按概念 RS 排：有数的在前，没数的在后，同分保持 brief 原顺序。
    groups.sort(function (a, b) {
      var ra = conceptRsOf(a.name), rb = conceptRsOf(b.name);
      if (ra === null && rb === null) return 0;
      if (ra === null) return 1;
      if (rb === null) return -1;
      return rb - ra;
    });

    var frag = document.createDocumentFragment();
    groups.forEach(function (group) {
      // 组头：默认折叠。状态只在 DOM 上（collapsed class），不再用全局 map，
      // 也不按状态分支建不同 DOM——两套都建好，点一下只切显隐。
      var gtr = h("tr", "grp-header-row collapsed");
      // 刷新前后靠这个 key 找回同一组（DOM 是 owner，全局表只是临时快照）
      gtr.setAttribute("data-collapse-key", heading + "|" + (group.name || "未分类"));
      var gtd = h("td");
      gtd.colSpan = 4;
      var flex = h("div", "grp-header-flex");
      var left = h("div", "grp-left");
      left.appendChild(h("span", "grp-caret", "▼"));
      left.appendChild(h("span", "grp-name", group.name || "未分类"));
      left.appendChild(h("span", "grp-count", group.rows.length + " 只"));
      flex.appendChild(left);
      gtd.appendChild(flex);
      gtr.appendChild(gtd);

      // 汇总格跟在组名格后面，各占一个 col-tf 列，和表头对齐；只在折叠时显示。
      activeLevels.forEach(function (lv) {
        var buy = 0, sell = 0;
        group.rows.forEach(function (x) {
          var p = (x.periods || {})[lv.key];
          if (!p) return;
          // both 时两个方向各计一次：和明细列一致，不吞 sell。
          if (p.cdBuy) buy++;
          if (p.cdSell) sell++;
        });
        var pill = h("td", "grp-col-sum");
        if (buy || sell) {
          if (buy) pill.appendChild(h("span", "grp-mini-badge buy", "买" + buy));
          if (sell) pill.appendChild(h("span", "grp-mini-badge sell", "卖" + sell));
        } else {
          pill.appendChild(h("span", "faint", "—"));
        }
        gtr.appendChild(pill);
      });
      gtr.addEventListener("click", function () {
        setGroupCollapsed(gtr, !gtr.classList.contains("collapsed"));
      });
      frag.appendChild(gtr);

      group.rows.forEach(function (x) {
        var tr = h("tr", "stock-row");
        tr.hidden = true;   // 默认折叠；setGroupCollapsed 切显隐
        tr.setAttribute("data-href", linkTo("symbol", { symbol: x.symbol }));

        var tdSym = h("td", "td-sym");
        var main = h("div", "sym-main");
        var a = h("a", "sym-code", shortSym(x.symbol));
        a.href = linkTo("symbol", { symbol: x.symbol });
        main.appendChild(a);
        // 共振 ≥2 才标数字，否则留白降噪
        var hit = 0;
        var pv = x.periods || {};
        // 数的是"有信号的周期数"，both 仍算一个周期，不是两次。
        for (var kk in pv) { if (pv[kk] && (pv[kk].cdBuy || pv[kk].cdSell)) hit++; }
        if (hit >= 2) main.appendChild(h("span", "sym-res-dot", hit + " 共振"));
        tdSym.appendChild(main);
        tdSym.appendChild(h("div", "sym-sub", x.name || ((x.concepts && x.concepts.join(" / ")) || "")));
        tr.appendChild(tdSym);

        var tdPrice = h("td", "td-price", num(x.close));
        var priceAt = priceAtTag(x.priceAsOf);
        if (priceAt) tdPrice.appendChild(priceAt);
        tr.appendChild(tdPrice);
        tr.appendChild(h("td", "td-chg " + cls4(x.chg), pct(x.chg)));
        var tdRs = h("td", "td-rs");
        var rowRs = rsOf(x.symbol);
        if (rowRs !== null) tdRs.appendChild(h("span", "rs-num", rowRs));
        tr.appendChild(tdRs);

        var periods = x.periods || {};
        activeLevels.forEach(function (lv) {
          var td = h("td", "td-tf");
          var p = periods[lv.key];
          if (!p) {
            td.appendChild(h("span", "faint", "—"));
            tr.appendChild(td);
            return;
          }
          var cellCls = "tf-cell" + (p.cdBuy ? " has-buy" : "")
            + (p.cdSell ? " has-sell" : "");
          var cell = h("div", cellCls);
          var top = h("div", "tf-top-line");
          var pos = p.position;
          top.appendChild(h("span", "dist-label p" + pos,
            pos === 2 ? "距上沿" : "距下沿"));
          top.appendChild(h("span", "dist-val p" + pos, pct(p.distBlueUpper)));
          cell.appendChild(top);
          var lvLabel = lv.cn || lv.key;
          // 既有抄底又有卖出时两个 pill 都出，不再吞掉 sell。
          if (p.cdBuy) {
            var pillB = h("span", "cd-pill buy", levelName(lv.key));
            pillB.title = lvLabel + " 近 5 日 抄底 · " + (p.asOf || "");
            cell.appendChild(pillB);
          }
          if (p.cdSell) {
            var pillS = h("span", "cd-pill sell", levelName(lv.key));
            pillS.title = lvLabel + " 近 5 日 卖出 · " + (p.asOf || "");
            cell.appendChild(pillS);
          }
          td.appendChild(cell);
          tr.appendChild(td);
        });

        tr.addEventListener("click", function (ev) {
          if (ev.target.closest("a")) return;
          navigate(linkTo("symbol", { symbol: x.symbol }));
        });
        frag.appendChild(tr);
      });
    });

    var tbody = h("tbody");
    tbody.appendChild(frag);
    tbl.appendChild(tbody);
    scroll.appendChild(tbl);
    wrap.appendChild(scroll);
    sec.appendChild(wrap);
    return sec;
  }

  function allStockSection(d) {
    var sec = multiPeriodTable(d.brief, "全部标的多周期",
      (d.brief ? d.brief.length : 0) + " 只 · 周期由长到短",
      "暂无多周期摘要数据");
    sec.setAttribute("data-anchor", "all");
    return sec;
  }

  // 把异常点名的票/周期聚合成 /api/fetch 的参数（只补 K 线，尽力而为）。
  // 缺票清单用服务端给的结构化 symbols——detail 文案只列前 3 只，不能反推。
  function anomalyFetchBody(anomalies) {
    var watch = (HEALTH && Array.isArray(HEALTH.symbols)) ? HEALTH.symbols : null;
    var syms = [];
    var levels = [];
    for (var i = 0; i < anomalies.length; i++) {
      var a = anomalies[i];
      var listed = Array.isArray(a.symbols) ? a.symbols.slice() : [];
      if (a.symbol) listed.push(a.symbol);
      for (var j = 0; j < listed.length; j++) {
        var s = listed[j];
        // 只保留清单内成员（/api/fetch 只认清单），去重后传给抓数。
        if ((!watch || watch.indexOf(s) >= 0) && syms.indexOf(s) < 0) syms.push(s);
      }
      if (a.level && levels.indexOf(a.level) < 0) levels.push(a.level);
    }
    var body = { make_ready: true };
    if (syms.length) body.symbols = syms;
    if (levels.length) body.periods = levels;
    return body;
  }

  // ---------- 异常清单 ----------
  function anomalySection(d, onFinished) {
    var anomalies = Array.isArray(d.anomalies) ? d.anomalies : [];
    var sec = h("section");
    sec.setAttribute("data-anomaly-section", "1");
    sec.__sig = JSON.stringify(anomalies);
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "异常清单"));
    head.appendChild(h("span", "sec-count", anomalies.length + " 项"));
    sec.appendChild(head);

    if (!anomalies.length) {
      sec.appendChild(h("div", "empty", "无异常记录"));
      return sec;
    }

    // 标题栏挂「补拉异常数据」按钮：只抓异常点名的票与周期，补不到照实留着。
    // 复用 fetchBar 的 job 轮询模具，按钮通过 mountBtn 放进标题栏。
    if (!STATIC) {
      var fetchBody = anomalyFetchBody(anomalies);
      if (fetchBody.symbols && fetchBody.symbols.length) {
        sec.appendChild(fetchBar(onFinished, {
          label: "补拉异常数据",
          busyLabel: "补拉中…",
          hint: "补齐异常点名的 " + fetchBody.symbols.length + " 只：K 线 · 事实表 · RS 投影（尽力而为）",
          body: fetchBody,
          mountBtn: head,
          btnClass: "btn-sm",
          doneFlash: "异常数据补拉完成（" + fetchBody.symbols.length + " 只）",
          failFlash: "异常数据补拉失败，详见任务日志",
        }));
      }
    }

    var wrap = h("div", "tbl-wrap");
    var frag = document.createDocumentFragment();
    for (var i = 0; i < anomalies.length; i++) {
      var a = anomalies[i];
      var row = h("div", "anomaly-row");
      row.appendChild(h("span", "anomaly-kind", a.kind || "ANOMALY"));
      var desc = (a.symbol ? shortSym(a.symbol) + (a.level ? " · " + a.level : "") + " — " : "") +
        (a.detail || "");
      row.appendChild(h("span", "anomaly-detail", desc));
      frag.appendChild(row);
    }
    wrap.appendChild(frag);
    sec.appendChild(wrap);
    return sec;
  }

  // ---------- 维护面板 ----------
  function opsSubText(n) {
    return STATIC ? ("异常 " + n + " 项 · 静态快照不执行操作")
                  : ("行情同步 · 指标扫描 · 异常 " + n + " 项");
  }

  function opsPanel(d, onFinished) {
    var n = (d.anomalies || []).length;
    var box = h("details", "ops-panel");
    var sum = h("summary", "ops-summary");
    sum.appendChild(h("span", "ops-icon", "⚙"));
    sum.appendChild(h("span", "ops-title", "数据维护"));
    sum.appendChild(h("span", "ops-sub", opsSubText(n)));
    box.appendChild(sum);

    var body = h("div", "ops-body");
    if (!STATIC) {
      body.appendChild(fetchBar(onFinished));
      body.appendChild(externalBar(onFinished));
      body.appendChild(runBar(onFinished));
    }
    body.appendChild(anomalySection(d, onFinished));
    box.appendChild(body);
    return box;
  }

  // opts 可选：{label, busyLabel, hint, body, mountBtn, btnClass, doneFlash, failFlash}
  // 默认即「同步行情」；异常清单的「补拉异常数据」复用同一套轮询，不另写一份。
  function fetchBar(onFinished, opts) {
    opts = opts || {};
    var idleLabel = opts.label || "同步行情";
    var busyLabel = opts.busyLabel || "同步中…";
    var wrap = h("div", "op-bar");
    var btn = h("button", "btn" + (opts.btnClass ? " " + opts.btnClass : ""), idleLabel);
    btn.type = "button";
    if (opts.hint) btn.title = opts.hint;
    var hint = h("span", "op-hint", opts.hint || "拉取交易清单内标的的 L1 原始 K 线");

    var progWrap = h("div", "progress-wrap");
    progWrap.hidden = true;
    var track = h("div", "progress-track");
    var fill = h("div", "progress-fill");
    track.appendChild(fill);
    var progMeta = h("div", "progress-meta", "等待任务…");
    progWrap.appendChild(track);
    progWrap.appendChild(progMeta);

    var logBox = h("pre", "job-log");
    logBox.hidden = true;

    var pollTimer = null;
    var pollToken = 0;   // 每次 stop 递增：已发出的请求回来后据此判断要不要续 polls

    function stopPoll() {
      pollToken++;
      if (pollTimer) {
        clearTimeout(pollTimer);
        pollTimer = null;
      }
    }

    registerCleanup(stopPoll);

    // 按钮挂在别处（异常清单标题栏）时，进度/日志条点击后才出现，不空占一行。
    if (opts.mountBtn) wrap.hidden = true;

    function setBtnState(state, label) {
      btn.disabled = state === "busy";
      btn.classList.toggle("busy", state === "busy");
      btn.textContent = label;
    }

    btn.addEventListener("click", function () {
      stopPoll();
      setBtnState("busy", busyLabel);
      hint.textContent = "正在创建同步任务…";
      if (opts.mountBtn) wrap.hidden = false;
      progWrap.hidden = false;
      fill.style.width = "0%";
      progMeta.textContent = "0 / 0";
      logBox.hidden = false;
      logBox.textContent = "";

      // 先捕获 token 再发 POST：POST 在途时若组件被清理（cleanup 递增 token），
      // 回调里仍拿旧值，迟到结果会被丢弃，不会再续轮询。
      var myToken = pollToken;
      post("/api/fetch", opts.body || {}).then(function (res) {
        if (myToken !== pollToken) return;
        var jobId = res.jobId;
        if (!jobId) throw new Error("未返回 jobId");
        hint.textContent = "任务 " + jobId + " 进行中";

        // 串行轮询：上一发回来（或失败）后才排下一发，慢网络不会并发堆叠。
        function pollOnce() {
          api("/api/job/" + encodeURIComponent(jobId)).then(function (job) {
            if (myToken !== pollToken) return;   // 已 stop，丢弃迟到结果
            var done = (job.progress && job.progress.done) || 0;
            var total = (job.progress && job.progress.total) || 0;
            var ratio = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
            fill.style.width = ratio + "%";
            progMeta.textContent = "进度 " + done + " / " + total + "（" + ratio + "%）";

            var lines = Array.isArray(job.log) ? job.log.slice(-40) : [];
            logBox.textContent = lines.join("\n");
            logBox.scrollTop = logBox.scrollHeight;

            if (job.status === "done") {
              stopPoll();
              fill.style.width = "100%";
              setBtnState("idle", idleLabel);
              hint.textContent = "同步完成";
              flash(opts.doneFlash || ("行情同步完成（" + done + "/" + total + "）"), true);
              if (onFinished) onFinished();
            } else if (job.status === "failed") {
              stopPoll();
              setBtnState("idle", idleLabel);
              hint.textContent = "同步失败";
              flash(opts.failFlash || "行情同步失败，详见任务日志", false);
            } else {
              pollTimer = setTimeout(pollOnce, 1500);
            }
          }).catch(function (err) {
            if (myToken !== pollToken) return;
            stopPoll();
            setBtnState("idle", idleLabel);
            hint.textContent = "状态查询失败";
            flash("查询任务状态失败：" + err.message, false);
          });
        }
        pollOnce();
      }).catch(function (err) {
        stopPoll();
        setBtnState("idle", idleLabel);
        hint.textContent = "启动失败";
        flash("启动行情同步失败：" + err.message, false);
      });
    });

    (opts.mountBtn || wrap).appendChild(btn);
    wrap.appendChild(hint);
    wrap.appendChild(progWrap);
    wrap.appendChild(logBox);
    return wrap;
  }

  // 外部数据：与「同步行情」同一模具（按钮 + 进度 + 日志 + pollToken）。
  // 独立 job，不占 tick 锁；点一次抓一次，不判断"是否最新"。
  function externalBar(onFinished) {
    var wrap = h("div", "op-bar");
    var btn = h("button", "btn", "同步外部数据");
    btn.type = "button";
    var hint = h("span", "op-hint", "拉取大盘健康 / 宽度与 RS（近 5 个交易日）");

    var progWrap = h("div", "progress-wrap");
    progWrap.hidden = true;
    var track = h("div", "progress-track");
    var fill = h("div", "progress-fill");
    track.appendChild(fill);
    var progMeta = h("div", "progress-meta", "等待任务…");
    progWrap.appendChild(track);
    progWrap.appendChild(progMeta);

    var logBox = h("pre", "job-log");
    logBox.hidden = true;

    var pollTimer = null;
    var pollToken = 0;

    function stopPoll() {
      pollToken++;
      if (pollTimer) {
        clearTimeout(pollTimer);
        pollTimer = null;
      }
    }

    registerCleanup(stopPoll);

    function setBtnState(state, label) {
      btn.disabled = state === "busy";
      btn.classList.toggle("busy", state === "busy");
      btn.textContent = label;
    }

    btn.addEventListener("click", function () {
      stopPoll();
      setBtnState("busy", "同步中…");
      hint.textContent = "正在创建同步任务…";
      progWrap.hidden = false;
      fill.style.width = "0%";
      progMeta.textContent = "0 / 0";
      logBox.hidden = false;
      logBox.textContent = "";

      var myToken = pollToken;
      post("/api/external", {}).then(function (res) {
        if (myToken !== pollToken) return;
        var jobId = res.jobId;
        if (!jobId) throw new Error("未返回 jobId");
        hint.textContent = "任务 " + jobId + " 进行中";

        function pollOnce() {
          api("/api/job/" + encodeURIComponent(jobId)).then(function (job) {
            if (myToken !== pollToken) return;
            var done = (job.progress && job.progress.done) || 0;
            var total = (job.progress && job.progress.total) || 0;
            var ratio = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
            fill.style.width = ratio + "%";
            progMeta.textContent = "进度 " + done + " / " + total + "（" + ratio + "%）";

            var lines = Array.isArray(job.log) ? job.log.slice(-40) : [];
            logBox.textContent = lines.join("\n");
            logBox.scrollTop = logBox.scrollHeight;

            if (job.status === "done") {
              stopPoll();
              fill.style.width = "100%";
              setBtnState("idle", "同步外部数据");
              hint.textContent = "同步完成";
              flash("外部数据同步完成", true);
              // 外部数据只在 /api/health 里下发；重画前先换掉全局 HEALTH，
              // 否则页面还是同步前的那份快照。
              api("/api/health").then(function (h) {
                HEALTH = h;
              }).catch(function () {}).then(function () {
                if (onFinished) onFinished();
              });
            } else if (job.status === "failed") {
              stopPoll();
              setBtnState("idle", "同步外部数据");
              hint.textContent = "同步失败";
              flash("外部数据同步失败，详见任务日志", false);
            } else {
              pollTimer = setTimeout(pollOnce, 1500);
            }
          }).catch(function (err) {
            if (myToken !== pollToken) return;
            stopPoll();
            setBtnState("idle", "同步外部数据");
            hint.textContent = "状态查询失败";
            flash("查询任务状态失败：" + err.message, false);
          });
        }
        pollOnce();
      }).catch(function (err) {
        stopPoll();
        setBtnState("idle", "同步外部数据");
        hint.textContent = "启动失败";
        flash("启动外部数据同步失败：" + err.message, false);
      });
    });

    wrap.appendChild(btn);
    wrap.appendChild(hint);
    wrap.appendChild(progWrap);
    wrap.appendChild(logBox);
    return wrap;
  }

  function runBar(onFinished) {
    var wrap = h("div", "op-bar");
    var btn = h("button", "btn btn-primary", "执行扫描");
    btn.type = "button";
    var hint = h("span", "op-hint",
      "计算 L2 指标与 L3 判定并写入账本（幂等，重复执行不会产生重复记录）");

    btn.addEventListener("click", function () {
      btn.disabled = true;
      btn.classList.add("busy");
      btn.textContent = "扫描中…";
      hint.textContent = "正在扫描，预计 5–15 秒（全周期）";

      post("/api/run", { write: true, level: "all" }).then(function (r) {
        var logText = r.log || "";
        var match = logText.match(/已写入[:：]\s*(.+)/);
        var summary = match ? match[1] : "本轮执行完毕";
        flash("扫描完成（耗时 " + num(r.elapsed, 1) + "s）· " + summary, r.ok !== false);
        return onFinished();
      }).catch(function (err) {
        btn.disabled = false;
        btn.classList.remove("busy");
        btn.textContent = "执行扫描";
        // 409 = 定时那轮正持有整轮锁（含抓数）。不是失败，是"现在轮不到你"。
        if (err.status === 409) {
          hint.textContent = "上一轮还在跑，稍后再试";
          flash((err.payload && err.payload.message) || "上一轮还在跑，稍后再试", true);
          return;
        }
        hint.textContent = "执行失败，可重试";
        flash("扫描失败：" + err.message + "（未写入新记录）", false);
      });
    });

    wrap.appendChild(btn);
    wrap.appendChild(hint);
    return wrap;
  }

  // ---------- 日历选择与快照按钮 ----------
  function clearDatePicker() {
    var slot = document.getElementById("datepick-slot");
    if (slot) clear(slot);
  }

  function datePicker(d) {
    var slot = document.getElementById("datepick-slot");
    if (!slot || STATIC) return;
    clear(slot);
    if (!d.recentDates || !d.recentDates.length) return;

    var wrap = h("div", "calpick");
    var btn = h("button", "calpick-btn");
    btn.type = "button";
    btn.appendChild(h("span", "calpick-icon", "▦"));
    btn.appendChild(h("span", null, d.date || d.recentDates[0]));
    btn.appendChild(h("span", "calpick-caret", "▾"));
    btn.setAttribute("aria-haspopup", "true");

    var pop = h("div", "calpick-pop");
    pop.hidden = true;

    var available = Object.create(null);
    var months = Object.create(null);
    for (var r = 0; r < d.recentDates.length; r++) {
      var dsItem = d.recentDates[r];
      available[dsItem] = true;
      months[dsItem.slice(0, 7)] = true;
    }
    var latest = d.recentDates[0];
    var viewYM = (d.date || latest).slice(0, 7);

    function prevYM(ym, delta) {
      var p = ym.split("-");
      var dt = new Date(Number(p[0]), Number(p[1]) - 1 + delta, 1);
      return dt.getFullYear() + "-" + (dt.getMonth() + 1 < 10 ? "0" : "") + (dt.getMonth() + 1);
    }

    function drawMonth() {
      clear(pop);
      var parts = viewYM.split("-");
      var year = Number(parts[0]);
      var mon = Number(parts[1]);

      var head = h("div", "cal-head");
      var prev = h("button", "cal-nav", "‹");
      prev.type = "button";
      var next = h("button", "cal-nav", "›");
      next.type = "button";
      prev.disabled = !months[prevYM(viewYM, -1)];
      next.disabled = !months[prevYM(viewYM, 1)];
      prev.addEventListener("click", function () { viewYM = prevYM(viewYM, -1); drawMonth(); });
      next.addEventListener("click", function () { viewYM = prevYM(viewYM, 1); drawMonth(); });
      head.appendChild(prev);
      head.appendChild(h("span", "cal-title", year + " 年 " + mon + " 月"));
      head.appendChild(next);
      pop.appendChild(head);

      var grid = h("div", "cal-grid");
      for (var w = 0; w < WEEKDAYS.length; w++) {
        grid.appendChild(h("div", "cal-wd", WEEKDAYS[w]));
      }

      var firstDow = (new Date(year, mon - 1, 1).getDay() + 6) % 7;
      var daysInMon = new Date(year, mon, 0).getDate();
      for (var b = 0; b < firstDow; b++) {
        grid.appendChild(h("div", "cal-cell cal-blank"));
      }

      for (var day = 1; day <= daysInMon; day++) {
        var ds = viewYM + "-" + (day < 10 ? "0" : "") + day;
        var on = ds === d.date;
        var can = !!available[ds];
        var cell = h("a", "cal-cell" + (can ? " can" : " off") + (on ? " on" : ""), String(day));
        if (can) {
          cell.href = ds === latest ? "/?view=daily" : "/?view=daily&date=" + encodeURIComponent(ds);
          if (ds === latest) cell.title = "今天";
          cell.addEventListener("click", function () { close(); });
        }
        grid.appendChild(cell);
      }
      pop.appendChild(grid);

      if (!d.isToday) {
        var back = h("a", "cal-today", "回到今天");
        back.href = linkTo("daily", {});
        pop.appendChild(back);
      }
    }

    function close() {
      pop.hidden = true;
      btn.setAttribute("aria-expanded", "false");
      document.removeEventListener("click", onOutside, true);
      document.removeEventListener("keydown", onKey, true);
    }

    function onOutside(ev) {
      if (!wrap.contains(ev.target)) close();
    }

    function onKey(ev) {
      if (ev.key === "Escape") close();
    }

    registerCleanup(close);

    btn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      var opening = pop.hidden;
      if (opening) drawMonth();
      pop.hidden = !opening;
      btn.setAttribute("aria-expanded", String(opening));
      if (opening) {
        document.addEventListener("click", onOutside, true);
        document.addEventListener("keydown", onKey, true);
      } else {
        document.removeEventListener("click", onOutside, true);
        document.removeEventListener("keydown", onKey, true);
      }
    });

    wrap.appendChild(btn);
    wrap.appendChild(pop);
    slot.appendChild(wrap);
  }

  function mountSnapshotButton() {
    var slot = document.getElementById("snapshot-slot");
    if (!slot || STATIC || slot.childNodes.length) return;

    var btn = h("button", "snap-btn");
    btn.type = "button";
    btn.title = "生成静态快照（单文件，可离线查看）";
    btn.innerHTML = '<svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true">' +
      '<path d="M3 5.5h3l1.2-1.6h5.6L14 5.5h3v10H3z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/>' +
      '<circle cx="10" cy="10.5" r="2.8" fill="none" stroke="currentColor" stroke-width="1.4"/>' +
      '</svg>';

    btn.addEventListener("click", async function () {
      btn.disabled = true;
      try {
        var r = await post("/api/snapshot", {});
        if (r.url) {
          window.open(r.url, "_blank");
          flash("快照已生成：" + r.date + "（" + num(r.kb, 0) + " KB）", true);
        } else {
          flash("快照未生成：" + (r.reason || "未知原因"), false);
        }
      } catch (err) {
        flash("生成快照失败：" + err.message, false);
      } finally {
        btn.disabled = false;
      }
    });

    slot.appendChild(btn);
  }

  // ---------- OpenD 自动刷新 ----------
  // 触发与渲染解耦：这里只判断"该不该刷"、按当前路由分派到对应渲染器。
  // 用户上下文（滚动 / 折叠 / 卡片周期 / 图表缩放）由 captureViewContext /
  // restoreViewContext 统一读写，三个页面共用一份，不在各渲染器里各写一套。
  var AUTO_REFRESH_MS = 60000;
  var autoRefreshTimer = null;
  var autoRefreshGen = 0;

  // 会实时刷新的页面：只要是"今天"的在线视图就算；历史回看（带 date）走归档，不刷。
  // 设置页没有行情数字、静态页物理上不可变，都不纳入。
  var LIVE_VIEWS = { daily: true, concept: true, symbol: true, ledger: true, scanner: false };

  function autoRefreshAllowed() {
    if (STATIC) return false;
    if (document.visibilityState !== "visible") return false;
    if (document.querySelector(".modal-mask")) return false;
    if (viewEl.querySelector(".ops-panel .busy")) return false;  // 同步/扫描 job 进行中
    var r = routeInfo();
    return !!(LIVE_VIEWS[r.view] && !r.params.date);
  }

  // 按当前路由重画当前视图——不写死 renderDaily，四个页面都吃同一份实时快照。
  function refreshCurrentView() {
    var r = routeInfo();
    if (r.view === "concept") return renderConcept(r.value, r.params.sub);
    if (r.view === "symbol") {
      var sel = (r.params.levels || "").split(",").filter(function (x) { return !!x; });
      if (!sel.length) sel = STOCK_LEVELS.slice();
      return renderStock(r.value, sel);
    }
    if (r.view === "ledger") return renderLedger();
    if (r.view === "scanner") return APP.views.scanner ? APP.views.scanner() : null;
    return renderDaily("");
  }

  function scheduleAutoRefresh() {
    if (autoRefreshTimer !== null) clearTimeout(autoRefreshTimer);
    var gen = autoRefreshGen;
    autoRefreshTimer = setTimeout(async function () {
      autoRefreshTimer = null;
      if (gen !== autoRefreshGen) return;
      try {
        if (autoRefreshAllowed()) await refreshCurrentView();
      } catch (e) {}
      if (gen === autoRefreshGen) scheduleAutoRefresh();
    }, AUTO_REFRESH_MS);
  }

  function stopAutoRefresh() {
    autoRefreshGen++;
    if (autoRefreshTimer !== null) {
      clearTimeout(autoRefreshTimer);
      autoRefreshTimer = null;
    }
  }

  // 顶部常驻：OpenD 盘中开关。显示归显示，判定仍认已收盘事实（B 方案）。
  function mountOpenDButton() {
    var slot = document.getElementById("opend-slot");
    if (!slot || STATIC || slot.childNodes.length) return;

    var btn = h("button", "sched-btn");
    btn.type = "button";
    btn.disabled = true;

    function paint(running) {
      btn.textContent = running ? "OpenD 盘中" : "OpenD 关";
      btn.classList.toggle("is-on", !!running);
      btn.title = running
        ? "全部清单标的的实时价格（每分钟一轮）；梯子/CD/位置与判定仍认已收盘事实。点一下关闭"
        : "开启后更新全部清单标的的实时价格；每分钟一轮，重启即清空。点一下开启";
    }

    api("/api/opend").then(function (r) {
      paint(r.running);
      btn.disabled = false;
      if (r.running) scheduleAutoRefresh();
    }).catch(function (err) {
      btn.textContent = "OpenD ?";
      btn.title = "读不到 OpenD 状态：" + err.message;
      btn.disabled = false;
    });

    btn.addEventListener("click", async function () {
      var want = btn.classList.contains("is-on") ? "stop" : "start";
      btn.disabled = true;
      try {
        var r = await post("/api/fetch", { source: "opend", action: want });
        paint(r.running);
        if (r.running) scheduleAutoRefresh(); else stopAutoRefresh();
        flash(r.running ? "OpenD 盘中已开启 · 观察台每分钟自动更新"
                        : "OpenD 已关闭，页面退回 REST 收盘事实", true);
      } catch (err) {
        flash("切换 OpenD 失败：" + err.message, false);
      } finally {
        btn.disabled = false;
      }
    });

    slot.appendChild(btn);
  }

  // ---------- 定时开关（右上角） ----------
  // 这个按钮只改"定时要不要敲门"，不改判定口径：
  // 暂停之后到点不抓数、不判定；手动点"抓数据/计算"照样能跑。
  function paintScheduler(btn, s) {
    var on = !!(s && s.enabled);
    btn.classList.toggle("is-on", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.title = on
      ? "定时已开启：到点自动抓数并判定。点一下关闭"
      : "定时已关闭：到点不抓数、不判定（手动点按钮不受影响）。点一下开启";
    btn.textContent = on ? "定时开" : "定时关";
  }

  function mountSchedulerButton() {
    var slot = document.getElementById("scheduler-slot");
    if (!slot || STATIC || slot.childNodes.length) return;

    var btn = h("button", "sched-btn");
    btn.type = "button";
    btn.disabled = true;
    paintScheduler(btn, { enabled: false });

    api("/api/scheduler").then(function (s) {
      paintScheduler(btn, s);
      btn.disabled = false;
    }).catch(function (err) {
      btn.title = "读不到定时状态：" + err.message;
      btn.disabled = false;
    });

    btn.addEventListener("click", async function () {
      var want = !btn.classList.contains("is-on");
      btn.disabled = true;
      try {
        var s = await post("/api/scheduler", { enabled: want });
        paintScheduler(btn, s);
        flash(want ? "定时已开启" : "定时已关闭：到点不再抓数或判定", true);
      } catch (err) {
        flash("切换定时失败：" + err.message, false);
      } finally {
        btn.disabled = false;
      }
    });

    slot.appendChild(btn);
  }

  // ---------- 系统日志（右上角） ----------
  // 定时"跑没跑"和"没信号"在页面上长得一样。日志里每次真的跑一轮都有一行，
  // 点开就能对上——所以不再另存一份"上次运行结果"。
  function mountLogButton() {
    var slot = document.getElementById("log-slot");
    if (!slot || STATIC || slot.childNodes.length) return;

    var btn = h("button", "sched-btn log-btn");
    btn.type = "button";
    btn.title = "系统日志：每轮跑完一行（抓几个周期、补几根、开平几条）";
    btn.appendChild(h("span", null, "日志"));
    slot.appendChild(btn);

    var panel = null;

    function close() {
      if (panel && panel.parentNode) panel.parentNode.removeChild(panel);
      panel = null;
    }

    function open() {
      close();
      panel = h("div", "log-panel");

      var head = h("div", "log-head");
      head.appendChild(h("b", null, "系统日志"));

      var pick = h("select", "log-pick");
      [["tick", "定时 / 一轮"], ["server", "服务"]].forEach(function (o) {
        var opt = h("option", null, o[1]);
        opt.value = o[0];
        pick.appendChild(opt);
      });

      var copy = h("button", "btn btn-xs", "复制");
      copy.type = "button";
      copy.addEventListener("click", function () {
        copyText(body.textContent).then(function () {
          copy.textContent = "已复制";
          setTimeout(function () { copy.textContent = "复制"; }, 1500);
        });
      });
      var refresh = h("button", "btn btn-xs", "刷新");
      refresh.type = "button";
      var shut = h("button", "btn btn-xs", "关闭");
      shut.type = "button";
      head.appendChild(pick);
      head.appendChild(copy);
      head.appendChild(refresh);
      head.appendChild(shut);

      var body = h("pre", "log-body", "加载中…");
      panel.appendChild(head);
      panel.appendChild(body);
      document.body.appendChild(panel);

      async function load() {
        try {
          var d = await api("/api/log?name=" + encodeURIComponent(pick.value) + "&lines=300");
          if (d.missing) {
            body.textContent = "（还没有这个日志）";
          } else {
            body.textContent = (d.lines || []).join("\n") || "（空）";
          }
          body.scrollTop = body.scrollHeight;
        } catch (err) {
          body.textContent = "读取失败：" + err.message;
        }
      }

      pick.addEventListener("change", load);
      refresh.addEventListener("click", load);
      shut.addEventListener("click", close);
      load();
    }

    btn.addEventListener("click", function () {
      if (panel) close(); else open();
    });
  }

  // 写操作（开仓 / 移出观察池）后：数据仍从服务端重取，但不推倒整页。
  // 只按 data-sym 复用信号池卡片，最后恢复滚动位置和各卡选中周期。
  async function refreshDailyPools(date, onPoolChange) {
    closeDailyMenu();
    var query = date ? "?date=" + encodeURIComponent(date) : "";
    var d = (await api("/api/overview" + query)).daily;

    var scrollY = window.scrollY;
    var picked = capturePoolLevels(viewEl);

    renderStatus(d.g3Passed, d);
    setMeta("", d.asOf, d.refreshedAt);

    // 异常清单也跟数据走：开仓后 held 变化会让 stale_data / position_without_bar 互换。
    // 用签名判断，变了才替换；只动清单和计数，不重建 opsPanel（保留折叠状态和轮询计时器）。
    var oldAnom = viewEl.querySelector("[data-anomaly-section]");
    var anomSig = JSON.stringify(Array.isArray(d.anomalies) ? d.anomalies : []);
    if (oldAnom && oldAnom.__sig !== anomSig) {
      if (oldAnom.parentNode) oldAnom.parentNode.replaceChild(anomalySection(d, onPoolChange), oldAnom);
      var opsSub = viewEl.querySelector(".ops-sub");
      if (opsSub) opsSub.textContent = opsSubText(Array.isArray(d.anomalies) ? d.anomalies.length : 0);
    }

    var watchSec = viewEl.querySelector("[data-watch-section]");
    if (watchSec) {
      var fresh = watchSectionEl(d);
      var oldGrid = watchSec.querySelector(".pool-grid");
      var newGrid = fresh.querySelector(".pool-grid");
      if (oldGrid && newGrid) {
        reconcilePoolGrid(oldGrid, newGrid);
        var countEl = watchSec.querySelector(".sec-count");
        if (countEl) {
          var watchlist = Array.isArray(d.watchlist) ? d.watchlist : [];
          countEl.textContent = watchCountText(d, watchlist);
        }
        bindWatchActions(watchSec, onPoolChange);
      } else {
        watchSec.parentNode.replaceChild(fresh, watchSec);
        bindWatchActions(fresh, onPoolChange);
      }
    }

    restorePoolLevels(viewEl, picked);
    window.scrollTo(0, scrollY);

    var srcName = (d.market && d.market[0] && d.market[0].source) || "—";
    footSrcEl.textContent = "数据源 " + srcName + (d.scope ? " · " + d.scope : "");
  }

  // ---------- 视图 1：每日观察台 / 历史回看 ----------
  async function renderDaily(date) {
    closeDailyMenu();
    var query = date ? "?date=" + encodeURIComponent(date) : "";
    var d = (await api("/api/overview" + query)).daily;

    // 重画前读上下文，append 后写回——三个实时页面共用同一对函数。
    var ctxBack = captureViewContext(viewEl, "daily|");

    renderStatus(d.g3Passed, d);
    // 先出日期选择器：setMeta 靠它判断"日期已经有人显示了"，不再重复输出一个日期。
    datePicker(d);
    setMeta("", d.asOf, d.refreshedAt);
    runCleanups(viewEl);
    clear(viewEl);

    var refreshFn = function () { return renderDaily(date); };
    // 开仓 / 移出观察池走局部刷新：数据照旧重取，但页面不整体重建。
    var poolRefresh = function () { return refreshDailyPools(date, poolRefresh); };
    var frag = document.createDocumentFragment();
    frag.appendChild(opsPanel(d, refreshFn));

    frag.appendChild(marketHealthSection());

    frag.appendChild(marketSection(d));

    frag.appendChild(cdBreadthSection(d));

    frag.appendChild(conceptSection(d, refreshFn));

    // 收藏是"当前意图"。历史回看没见过那一天的收藏清单，不拿今天的名单冒充。
    if (d.isToday !== false) frag.appendChild(starredSection(d));

    var watchSec = watchSectionEl(d);
    bindWatchActions(watchSec, poolRefresh);
    frag.appendChild(watchSec);

    frag.appendChild(allStockSection(d));

    viewEl.appendChild(frag);

    restoreViewContext(viewEl, ctxBack);

    var srcName = (d.market && d.market[0] && d.market[0].source) || "—";
    footSrcEl.textContent = "数据源 " + srcName + (d.scope ? " · " + d.scope : "");
  }

  // ---------- 视图 2：模拟账本 ----------
  async function renderLedger() {
    var d = (await api("/api/overview")).daily;
    renderStatus(d.g3Passed, d);
    var acc = d.account || {};
    var positions = Array.isArray(d.positions) ? d.positions : [];
    var ledger = Array.isArray(d.ledger) ? d.ledger : [];

    // 持仓 / 平仓共用列（标的→盈亏比例），逐列对齐；一列一字段。
    // 级别并入标的格；盈亏列名中性（持仓是浮动、平仓是已实现，各自 tooltip 说明）。
    // 只有平仓才有的：卖出时间 / 卖出信号 / 最大浮盈 / 最大浮亏——持仓不摆空列。
    var COMMON_COLS = [
      ["标的", ""], ["买入时间", ""], ["买入信号", "why-cell"],
      ["买入价", "num"], ["现价/卖价", "num"],
      ["盈亏金额", "num"], ["盈亏比例", "num"]
    ];
    var POS_COLS = COMMON_COLS.concat([
      ["持有天", "num"]
    ]);
    var CLOSED_COLS = COMMON_COLS.concat([
      ["卖出时间", ""], ["卖出信号", "why-cell"], ["持有天", "num"],
      ["最大浮盈", "num hide-sm"], ["最大浮亏", "num hide-sm"]
    ]);

    // 浮动盈亏按日线当前价算（brief 全屏只存一份）：(现价 − 成本) × 数量 − 买入费。
    // 账本不存这个实时数，按 symbol 查行情现算，标"随行情变"。
    var briefBySym = Object.create(null);
    (Array.isArray(d.brief) ? d.brief : []).forEach(function (r) {
      if (r && r.symbol) briefBySym[r.symbol] = r;
    });
    function floatPnl(p) {
      var row = briefBySym[p.symbol];
      if (!row || isMissing(row.close) ||
          isMissing(p.entry) || isMissing(p.qty)) return null;
      return (Number(row.close) - Number(p.entry)) * Number(p.qty)
        - (Number(p.fee) || 0);
    }

    setMeta("持仓 " + (acc.openCount ?? 0) + " 笔 · 已平 " + (acc.closedCount ?? 0) + " 笔", d.asOf, d.refreshedAt);
    clearDatePicker();
    var ctxBack = captureViewContext(viewEl, "ledger|");
    runCleanups(viewEl);
    clear(viewEl);

    var frag = document.createDocumentFragment();

    var accGrid = h("div", "grid grid-account");
    accGrid.appendChild(statCard("本金", money(acc.capital), "参数 " + versionText(d.paramsVersion)));
    accGrid.appendChild(statCard("持仓占用", money(acc.openCost), (acc.openCount ?? 0) + " 笔未平成本"));
    accGrid.appendChild(statCard("可用现金", money(acc.cash), "本金 − 占用 + 已实现"));
    accGrid.appendChild(statCard("已实现盈亏", money(acc.realized),
      (acc.closedCount ?? 0) + " 笔已平（含佣金）", cls4(acc.realized)));
    accGrid.appendChild(statCard("累计佣金", money(acc.fees),
      "持仓买入手续费 " + money(acc.openFee)));
    var sAcc = h("section");
    sAcc.appendChild(accGrid);
    frag.appendChild(sAcc);

    // 持仓表
    var sPos = h("section");
    var hPos = h("div", "sec-head");
    hPos.appendChild(h("h2", "sec-title", "当前持仓"));
    hPos.appendChild(h("span", "sec-count", positions.length + " 笔"));
    sPos.appendChild(hPos);

    if (!positions.length) {
      sPos.appendChild(h("div", "empty", "当前无模拟持仓"));
    } else {
      sPos.appendChild(buildCardTable(POS_COLS, positions, function (p) {
        var tr = h("tr");
        var tdSym = h("td");
        tdSym.setAttribute("data-th", "标的");
        var a = h("a", "sym", shortSym(p.symbol));
        a.href = linkTo("symbol", { symbol: p.symbol });
        tdSym.appendChild(a);
        tdSym.appendChild(h("span", "ledger-level", p.level || "—"));
        var cb = conceptBadge(p);
        if (cb) tdSym.appendChild(cb);
        tr.appendChild(tdSym);

        tr.appendChild(cellOf("买入时间", null, fmtTs(p.signalAt) + " → " + fmtTs(p.filledAt)));
        tr.appendChild(cellOf("买入信号", "why-cell", buyText(p)));
        tr.appendChild(cellOf("买入价", "num", num(p.entry)));

        var row = briefBySym[p.symbol];
        var live = row && !isMissing(row.close) ? Number(row.close) : null;
        tr.appendChild(cellOf("现价/卖价", "num",
          isMissing(live) ? "—" : num(live)));

        var fp = floatPnl(p);
        var fpCell = cellOf("盈亏金额", "num " + cls4(fp), fp === null ? "—" : money(fp));
        fpCell.title = "浮动盈亏，按日线最新价现算、随行情变：(现价 − 成本) × 数量 − 买入费";
        tr.appendChild(fpCell);

        var ratio = null;
        if (fp !== null && !isMissing(p.entry) && !isMissing(p.qty)) {
          var invested = Number(p.entry) * Number(p.qty) + (Number(p.fee) || 0);
          if (invested) ratio = fp / invested * 100;
        }
        var rCell = cellOf("盈亏比例", "num " + cls4(ratio), pct(ratio));
        rCell.title = "浮动比例，与已平仓同口径：盈亏 ÷ (成本×数量+买入费)";
        tr.appendChild(rCell);

        tr.appendChild(cellOf("持有天", "num", daysBetween(p.openDate, d.asOf) ?? "—"));
        return tr;
      }));
    }
    frag.appendChild(sPos);

    // 已平仓表
    var sClosed = h("section");
    var hClosed = h("div", "sec-head");
    hClosed.appendChild(h("h2", "sec-title", "已平仓账本"));
    hClosed.appendChild(h("span", "sec-count", ledger.length + " 笔"));
    sClosed.appendChild(hClosed);

    if (!ledger.length) {
      var empL = h("div", "empty");
      empL.appendChild(h("b", null, "暂无已平仓记录"));
      empL.appendChild(h("div", null, "当前事件流共 " + (d.eventsCount || 0) + " 条。"));
      empL.appendChild(h("div", "why", "有完整开平仓闭环事件后，将在此按后端口径展示。"));
      sClosed.appendChild(empL);
    } else {
      sClosed.appendChild(buildCardTable(CLOSED_COLS, ledger, function (x) {
        var tr = h("tr");
        var tdSym = h("td");
        tdSym.setAttribute("data-th", "标的");
        var a = h("a", "sym", shortSym(x.symbol));
        a.href = linkTo("symbol", { symbol: x.symbol });
        tdSym.appendChild(a);
        tdSym.appendChild(h("span", "ledger-level", x.level || "—"));
        var cb = conceptBadge(x);
        if (cb) tdSym.appendChild(cb);
        tr.appendChild(tdSym);

        tr.appendChild(cellOf("买入时间", null, fmtTs(x.signalAt) + " → " + fmtTs(x.filledAt)));
        tr.appendChild(cellOf("买入信号", "why-cell", buyText(x)));
        tr.appendChild(cellOf("买入价", "num", num(x.entry)));
        tr.appendChild(cellOf("现价/卖价", "num", num(x.exit)));
        var pnlC = cellOf("盈亏金额", "num " + cls4(x.pnl), money(x.pnl));
        pnlC.title = "已实现盈亏（含双边佣金），已落袋";
        tr.appendChild(pnlC);
        var retC = cellOf("盈亏比例", "num " + cls4(x.ret), pct(x.ret));
        retC.title = "净收益率，与持仓同口径：盈亏 ÷ (成本×数量+买入费)";
        tr.appendChild(retC);
        tr.appendChild(cellOf("卖出时间", null, x.closeDate || "—"));
        tr.appendChild(cellOf("卖出信号", "why-cell", x.closeReasonText || x.closeDetail || "—"));
        tr.appendChild(cellOf("持有天", "num",
          (x.days === null || x.days === undefined) ? "—" : x.days));
        tr.appendChild(cellOf("最大浮盈", "num hide-sm " + cls4(x.maxGain), pct(x.maxGain)));
        tr.appendChild(cellOf("最大浮亏", "num hide-sm " + cls4(x.maxLoss), pct(x.maxLoss)));
        return tr;
      }));
    }
    frag.appendChild(sClosed);

    // 六条纪律自查表
    var sDisc = h("section");
    var hDisc = h("div", "sec-head");
    hDisc.appendChild(h("h2", "sec-title", "纪律自查清单"));
    sDisc.appendChild(hDisc);

    var wDisc = h("div", "tbl-wrap");
    var tDisc = h("table");
    var thDisc = h("thead");
    var trDiscH = h("tr");
    [["#", "num"], ["纪律", ""], ["规则说明", ""], ["自查状态", ""]].forEach(function (c) {
      trDiscH.appendChild(h("th", c[1], c[0]));
    });
    thDisc.appendChild(trDiscH);
    tDisc.appendChild(thDisc);

    var tbDisc = h("tbody");
    if (!DISCIPLINE.length) {
      var trEmptyD = h("tr");
      trEmptyD.appendChild(h("td", "faint", "—"));
      var tdNoD = h("td", "faint", "后端未下发纪律清单");
      tdNoD.colSpan = 3;
      trEmptyD.appendChild(tdNoD);
      tbDisc.appendChild(trEmptyD);
    } else {
      var discFrag = document.createDocumentFragment();
      for (var di = 0; di < DISCIPLINE.length; di++) {
        var item = DISCIPLINE[di];
        var tr = h("tr");
        tr.appendChild(h("td", "num faint", item.no));
        tr.appendChild(h("td", null, item.title || "—"));
        tr.appendChild(h("td", "muted", item.rule || "—"));
        var stText = item.auto ? "待逐笔判定" : "需人工勾选";
        var tdSt = h("td", null, "");
        tdSt.appendChild(h("span", "badge badge-none", stText));
        tr.appendChild(tdSt);
        discFrag.appendChild(tr);
      }
      tbDisc.appendChild(discFrag);
    }
    tDisc.appendChild(tbDisc);
    wDisc.appendChild(tDisc);
    sDisc.appendChild(wDisc);
    frag.appendChild(sDisc);

    // 复盘入口（未开放，禁用）
    var sRev = h("section");
    var hRev = h("div", "sec-head");
    hRev.appendChild(h("h2", "sec-title", "复盘记录"));
    hRev.appendChild(h("span", "sec-count", "未开放"));
    sRev.appendChild(hRev);

    var revBox = h("div", "empty");
    revBox.appendChild(h("b", null, "复盘写入尚未开放"));
    revBox.appendChild(h("div", null, "当前阶段暂不开放复盘事件提交。"));
    var revBtn = h("button", "btn", "复盘未开放");
    revBtn.type = "button";
    revBtn.disabled = true;
    revBtn.style.marginTop = "10px";
    revBox.appendChild(revBtn);
    sRev.appendChild(revBox);
    frag.appendChild(sRev);

    viewEl.appendChild(frag);
    footSrcEl.textContent = "模拟账本";
    restoreViewContext(viewEl, ctxBack);
  }

  // ---------- 视图 3：概念详情 ----------
  async function renderConcept(name, sub) {
    // 一次请求拿全屏：服务端用同一个 ctx 出观察台 + 概念详情，只 build 一轮。
    // 原来 Promise.all 两个请求，服务端把同一轮算了两遍。
    var ov = await api("/api/overview?concept=" + encodeURIComponent(name) +
      (sub ? "&sub=" + encodeURIComponent(sub) : ""));
    var d = ov.concept || {};
    var daily = ov.daily || {};
    // 概念名详情页标题里已有，顶部只放全站统一的数据时间。
    setMeta("", daily.asOf || d.asOf, daily.refreshedAt || d.refreshedAt);
    clearDatePicker();
    var ctxBack = captureViewContext(viewEl, "concept|" + name + "|" + (sub || ""));
    runCleanups(viewEl);
    clear(viewEl);

    var frag = document.createDocumentFragment();

    var topBar = h("div", "detail-top");
    var back = h("a", "btn btn-sm", "← 返回观察台");
    back.href = linkTo("daily", {});
    topBar.appendChild(back);
    topBar.appendChild(h("h2", "sec-title", name + (sub ? " · " + sub : "")));
    topBar.appendChild(h("span", "sec-count", ((d.summary && d.summary.members) ?? 0) + " 只成员"));
    if (!STATIC) {
      var addBtn = h("button", "btn btn-xs btn-quiet", "+ 加成员");
      addBtn.type = "button";
      addBtn.style.marginLeft = "auto";
      addBtn.addEventListener("click", function () {
        addMemberDialog(name, sub || "", function () { return renderConcept(name, sub); });
      });
      topBar.appendChild(addBtn);
    }
    frag.appendChild(topBar);

    var sm = d.summary || {};
    var dates = Array.isArray(d.dates) ? d.dates : [];
    var members = Array.isArray(d.members) ? d.members : [];

    var sumGrid = h("div", "grid grid-summary");
    sumGrid.appendChild(statCard("站上蓝梯", sm.above ?? 0, null, "up"));
    sumGrid.appendChild(statCard("蓝梯带内", sm.inside ?? 0, null));
    sumGrid.appendChild(statCard("跌破下沿", sm.below ?? 0, null, "down"));
    sumGrid.appendChild(statCard("CD 命中",
      (sm.buyHits ?? 0) + " / " + (sm.sellHits ?? 0),
      "近 5 日"));
    var sSum = h("section");
    sSum.appendChild(sumGrid);
    frag.appendChild(sSum);

    if (!sm.haveData) {
      var emp = h("div", "empty");
      emp.appendChild(h("b", null, "该概念成员暂无可用 K 线数据"));
      emp.appendChild(h("div", null, "成员数 " + (sm.members ?? 0) + "，有数据成员 0 只（属数据未就绪，非无信号）。"));
      frag.appendChild(emp);
      // 不提前返回：成员表必须始终可见，否则数据没就绪时反而没法移除成员。
    }

    // 成员过滤与周期并集都是读模型的活，服务端已算好；前端只格式化。
    // 在线接口直接给 d.brief；静态快照为省体积不内嵌，退回按成员过滤 daily.brief。
    var briefRows;
    if (Array.isArray(d.brief)) {
      briefRows = d.brief;
    } else {
      var memberSet = Object.create(null);
      members.forEach(function (m) {
        if (m && m.symbol) memberSet[m.symbol] = true;
      });
      briefRows = ((daily && Array.isArray(daily.brief)) ? daily.brief : [])
        .filter(function (r) { return r && memberSet[r.symbol]; });
    }
    frag.appendChild(multiPeriodTable(briefRows, "板块成员",
      briefRows.length + " 只 · 多周期", "暂无成员多周期数据"));

    // 成员行不带行情字段（守卫守的就是这条）：卡片要显示今日涨跌、折线要着色，
    // 按 symbol 从 daily.brief 查那一份，注入给 makePoolCard。
    var briefBySym = Object.create(null);
    briefRows.forEach(function (r) {
      if (r && r.symbol) briefBySym[r.symbol] = r;
    });
    var chgFromBrief = function (row) {
      return (briefBySym[row.symbol] || {}).chg;
    };

    var sMat = h("section");
    var hMat = h("div", "sec-head");
    hMat.appendChild(h("h2", "sec-title", "各周期 CD 命中"));
    hMat.appendChild(h("span", "sec-count", "近 5 日"));
    sMat.appendChild(hMat);

    // 每只成员卡自带周期 Tab：谁在哪个周期 CD 看自己卡的绿红线。
    // 点任一 Tab，所有成员卡一起切到该周期——保留横向对比，不需要全局 Tab。
    var matCards = [];
    var matSegs = [];
    function applyMatLevel(lv) {
      for (var i = 0; i < matCards.length; i++) matCards[i].paint(lv);
      for (var j = 0; j < matSegs.length; j++) matSegs[j].setActive(lv);
    }

    var grid = h("div", "pool-grid");
    var matFrag = document.createDocumentFragment();
    members.forEach(function (item) {
      var ownLevels = Object.keys(item.byLevel || {});
      var ownInitial = ownLevels.indexOf("daily") >= 0 ? "daily" : (ownLevels[0] || "daily");
      var api = makePoolCard(item, {
        defaultLevel: ownInitial,
        chgOf: chgFromBrief,
        meta: function (x) {
          return "入池 " + (x.cdDate ? String(x.cdDate).slice(5) : "—")
            + " · " + ((x.days === null || x.days === undefined) ? "—" : x.days + " 天");
        },
        foot: function (x) {
          var foot = h("div", "mk-foot");
          foot.appendChild(h("span", "mk-yellow",
            "黄梯 " + num(x.yellowLower) + " ~ " + num(x.yellowUpper)));
          // CD 命中由本卡自带的周期 Tab 绿/红线表达，底部不重复列。
          if (!STATIC) {
            var rmBtn = h("button", "btn btn-xs btn-quiet", "移除");
            rmBtn.type = "button";
            rmBtn.addEventListener("click", function () {
              removeMemberDialog(name, sub || "", x.symbol,
                function () { return renderConcept(name, sub); });
            });
            foot.appendChild(rmBtn);
          }
          return foot;
        }
      });
      // 本卡的 Tab 读自己的 byLevel（周期列表 + CD 线都是这只票的）。
      var seg = makePoolSeg(item.byLevel || {}, applyMatLevel, ownInitial);
      api.segSlot.appendChild(seg.el);
      matSegs.push(seg);
      matCards.push(api);
      matFrag.appendChild(api.card);
    });
    grid.appendChild(matFrag);
    sMat.appendChild(grid);
    frag.appendChild(sMat);

    viewEl.appendChild(frag);
    footSrcEl.textContent = "概念详情 · " + name + (sub ? " · " + sub : "") + " · " + (dates.length ? dates.length + " 日" : "近 5 日");
    restoreViewContext(viewEl, ctxBack);
  }

  // ---------- 视图 4：个股详情 ----------
  function legendItem(color, label) {
    var span = h("span");
    var dot = document.createElement("i");
    dot.style.background = color;
    span.appendChild(dot);
    span.appendChild(document.createTextNode(label));
    return span;
  }

  function factCard(label, val, cls) {
    var f = h("div", "fact" + (cls ? " " + cls : ""));
    f.appendChild(h("div", "k", label));
    f.appendChild(h("div", "v", val));
    return f;
  }

  // 抬头卡：身份 + 概念 + 日线行情遥测，数据全来自 quote（唯一实体）。
  function stockHero(symbol, q) {
    var hero = h("div", "stock-hero");
    var left = h("div", "hero-left");
    // 站内一律原地 pushState，后退天然回来源（概念页 / 观察台）；
    // 直接打开详情页无站内历史时兜底回观察台。
    var backBtn = h("a", "btn btn-sm", "← 返回");
    backBtn.href = linkTo("daily", {});
    backBtn.addEventListener("click", function (ev) {
      if (history.length > 1) {
        ev.preventDefault();
        history.back();
      }
    });
    left.appendChild(backBtn);
    left.appendChild(h("div", "hero-divider"));

    var idBox = h("div", "hero-identity");
    var titleRow = h("div", "hero-title-row");
    titleRow.appendChild(h("span", "hero-sym", shortSym(symbol)));
    if (q && q.name) titleRow.appendChild(h("span", "hero-name", q.name));
    titleRow.appendChild(h("span", "stock-code", symbol));
    // 个股 RS：代码旁与卡片同款小徽章；查不到就不渲染。
    var heroRs = rsOf(symbol);
    if (heroRs !== null) {
      var heroRsBadge = h("span", "rs-badge", heroRs);
      heroRsBadge.title = "相对强度（全市场百分位）";
      titleRow.appendChild(heroRsBadge);
    }
    // 收藏紧跟代码（Mockup 布局），与信号池共用 bindStarButton。
    var starBtn = null;
    if (!STATIC) {
      starBtn = h("button", "star-btn", "★");
      starBtn.type = "button";
      titleRow.appendChild(starBtn);
    }
    idBox.appendChild(titleRow);

    var tagRow = h("div", "hero-tags-row");
    (q && q.concepts || []).forEach(function (c) {
      tagRow.appendChild(h("span", "concept-tag", c));
    });
    if (q && q.inPool) {
      tagRow.appendChild(h("span", "pool-status-pill",
        "信号池中 · 入池 " + (q.cdDate ? String(q.cdDate).slice(5) : "—")));
    }
    if (tagRow.childNodes.length) idBox.appendChild(tagRow);
    left.appendChild(idBox);
    hero.appendChild(left);

    var right = h("div", "hero-right");
    if (q) {
      var closeBox = h("div", "hero-metric");
      closeBox.appendChild(h("span", "hero-metric-label",
        q.priceAsOf ? "最新价（实时）" : "最新收盘（日线）"));
      var priceEl = h("span", "hero-price", num(q.close));
      var priceAt2 = priceAtTag(q.priceAsOf);
      if (priceAt2) priceEl.appendChild(priceAt2);
      closeBox.appendChild(priceEl);
      right.appendChild(closeBox);
      var chgBox = h("div", "hero-metric");
      chgBox.appendChild(h("span", "hero-metric-label", "今日涨跌"));
      chgBox.appendChild(h("span", "hero-chg " + cls4(q.chg), pct(q.chg)));
      right.appendChild(chgBox);
      var posBox = h("div", "hero-metric");
      posBox.appendChild(h("span", "hero-metric-label", "日线蓝梯位置"));
      posBox.appendChild(posDist(q.position, q.distBlueUpper));
      right.appendChild(posBox);
    }
    hero.appendChild(right);

    if (starBtn) {
      paintStarButton(starBtn, STARRED_SYMBOLS.indexOf(symbol) >= 0);
      bindStarButton(starBtn, symbol);
    }
    return hero;
  }

  // 业务信息：静态知识（role/oneLiner/催化剂/风险/怎么看/同业），有就渲染。
  function businessInfo(p, symbol, levels) {
    if (!p) return null;
    var sec = h("section");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "业务信息"));
    sec.appendChild(head);
    var card = h("div", "biz-profile");

    // 顶部：角色定位 + 一句话
    var head = h("div", "biz-head");
    head.appendChild(h("div", "biz-role", p.role || ""));
    head.appendChild(h("div", "biz-one", p.oneLiner || ""));
    card.appendChild(head);

    // 催化剂 / 风险 双栏
    if ((p.catalysts && p.catalysts.length) || (p.risks && p.risks.length)) {
      var body = h("div", "biz-body");
      var grid = h("div", "biz-grid");
      [["催化剂", p.catalysts, "cat"], ["风险", p.risks, "risk"]].forEach(function (col) {
        var box = h("div", "biz-col " + col[2]);
        box.appendChild(h("h4", null, col[0]));
        var ul = h("ul");
        (col[1] || []).forEach(function (t) { ul.appendChild(h("li", null, t)); });
        box.appendChild(ul);
        grid.appendChild(box);
      });
      body.appendChild(grid);
      card.appendChild(body);
    }

    // 复盘视角
    if (p.howToThink) {
      var wrap = h("div", "biz-think-wrap");
      var think = h("div", "biz-think");
      think.appendChild(h("b", null, "复盘视角"));
      think.appendChild(document.createTextNode(p.howToThink));
      wrap.appendChild(think);
      card.appendChild(wrap);
    }

    // 同业胶囊
    if (p.peers && p.peers.length) {
      var peers = h("div", "biz-peers");
      peers.appendChild(h("span", "label", "同业"));
      p.peers.forEach(function (s) {
        var a = h("a", null, shortSym(s));
        a.href = linkTo("symbol", { symbol: s, levels: levels.join(",") });
        peers.appendChild(a);
      });
      card.appendChild(peers);
    }
    sec.appendChild(card);
    return sec;
  }

  // ---------- 个股详情：左侧可筛标的列表 ----------
  // 一级 Tab（列表模式）+ 二级 Tab（周期）+ 行内命中周期徽章；
  // 切 Tab 只局部重取 /api/sidebar-list，不整页重载详情；URL 携带筛选条件。
  function stockSidebar(opts) {
    var current = opts.current;
    var state = {
      rows: opts.rows || [],
      levels: opts.levels.slice(),
      screen: opts.screen || "",
      period: opts.period || "all",
      meta: opts.meta || { screens: [{ id: "", name: "全部标的" }], levels: [], lv_short: {} }
    };
    var aside = h("aside", "stock-sidebar");
    var head = h("div", "stock-sidebar-head");
    var title = h("span", "stock-sidebar-title");
    var count = h("span", "stock-sidebar-count");
    head.appendChild(title);
    head.appendChild(count);
    aside.appendChild(head);

    var tabs = h("div", "sidebar-tabs");
    var subTabs = h("div", "sidebar-subtabs");
    aside.appendChild(tabs);
    aside.appendChild(subTabs);

    var list = h("div", "stock-sidebar-list");
    aside.appendChild(list);
    var rowEls = [];

    function updateUrl() {
      if (STATIC || !window.history || !history.replaceState) return;
      history.replaceState(null, "", linkTo("symbol", {
        symbol: current, levels: state.levels,
        list: state.screen, listPeriod: state.period
      }));
    }

    function refresh(meta) {
      if (meta) state.meta = meta;
      var scr = state.meta.screens || [];
      var active = scr.filter(function (s) { return s.id === state.screen; })[0];
      title.textContent = active ? active.name : "全部标的";
      count.textContent = state.rows.length + " 只";

      // 一级 Tab：列表模式
      clear(tabs);
      scr.forEach(function (s) {
        var b = h("button", "sidebar-tab" + (s.id === state.screen ? " on" : ""), s.name);
        b.type = "button";
        b.addEventListener("click", function () { select(s.id, "all"); });
        tabs.appendChild(b);
      });

      // 二级 Tab：周期（仅在选中缠论胶囊时显示；all=任一周期命中）
      clear(subTabs);
      if (state.screen && state.meta.levels && state.meta.levels.length) {
        var short = state.meta.lv_short || {};
        var opts2 = [["all", "全周期"]].concat(state.meta.levels.map(function (lv) {
          return [lv, short[lv] || levelName(lv)];
        }));
        opts2.forEach(function (o) {
          var b = h("button", "sidebar-subtab" + (state.period === o[0] ? " on" : ""), o[1]);
          b.type = "button";
          b.addEventListener("click", function () { select(state.screen, o[0]); });
          subTabs.appendChild(b);
        });
      }

      // 列表行
      clear(list);
      rowEls = [];
      var currentRow = null;
      state.rows.forEach(function (r) {
        var row = h("a", "stock-sidebar-row" + (r.symbol === current ? " on" : ""));
        row.href = linkTo("symbol", {
          symbol: r.symbol, levels: state.levels,
          list: state.screen, listPeriod: state.period
        });
        var code = h("span", "stock-sidebar-code");
        code.appendChild(document.createTextNode(shortSym(r.symbol)));
        if (state.screen && r.hit_levels && r.hit_levels.length) {
          var badge = h("span", "stock-sidebar-badges");
          r.hit_levels.forEach(function (lv) {
            badge.appendChild(h("i", "sidebar-lv-badge", short[lv] || lv));
          });
          code.appendChild(badge);
        }
        row.appendChild(code);
        var priceSpan = h("span", "stock-sidebar-price", num(r.close));
        var priceAt3 = priceAtTag(r.priceAsOf);
        if (priceAt3) priceSpan.appendChild(priceAt3);
        row.appendChild(priceSpan);
        row.appendChild(h("span", "stock-sidebar-chg " + cls4(r.chg), pct(r.chg)));
        list.appendChild(row);
        rowEls.push(row);
        if (r.symbol === current) currentRow = row;
      });
      if (currentRow) {
        setTimeout(function () {
          if (currentRow.scrollIntoView) currentRow.scrollIntoView({ block: "nearest" });
        }, 0);
      }
    }

    function select(screen, period) {
      state.screen = screen;
      state.period = period || "all";
      updateUrl();
      if (STATIC) return;
      api("/api/sidebar-list?screen=" + encodeURIComponent(state.screen) +
          "&period=" + encodeURIComponent(state.period)).then(function (data) {
        state.rows = data.rows || [];
        refresh(data);
        if (opts.onRowsChange) opts.onRowsChange(state.rows);
      }).catch(function () {});
    }

    refresh(opts.meta);
    return {
      aside: aside,
      list: list,
      setLevels: function (sel) {
        state.levels = sel.slice();
        var lv = sel.join(",");
        for (var i = 0; i < rowEls.length; i++) {
          rowEls[i].href = linkTo("symbol", {
            symbol: state.rows[i].symbol, levels: lv,
            list: state.screen, listPeriod: state.period
          });
        }
        updateUrl();
      }
    };
  }

  function mountStockLayout(frag, opts) {
    var layout = h("div", "detail-layout");
    var main = h("div", "detail-main");
    var sidebar = stockSidebar(opts);

    var toggle = h("button", "btn btn-sm sidebar-toggle", "☰");
    toggle.type = "button";
    toggle.setAttribute("aria-label", "标的列表");
    toggle.addEventListener("click", function () {
      layout.classList.toggle("sidebar-open");
    });

    main.appendChild(toggle);
    main.appendChild(frag);
    layout.appendChild(sidebar.aside);
    layout.appendChild(main);
    sidebar.list.addEventListener("click", function (ev) {
      if (ev.target.closest("a")) layout.classList.remove("sidebar-open");
    });
    return { layout: layout, sidebar: sidebar };
  }

  function bindStockKeys(getRows, current, getLevels) {
    function onKey(ev) {
      if (ev.key !== "ArrowUp" && ev.key !== "ArrowDown") return;
      if (ev.metaKey || ev.ctrlKey || ev.altKey || ev.shiftKey) return;
      var el = document.activeElement;
      var tag = el && el.tagName ? el.tagName.toLowerCase() : "";
      if (tag === "input" || tag === "textarea" || tag === "select" ||
          (el && el.isContentEditable)) return;
      var rows = getRows();
      if (!rows.length) return;
      var idx = -1;
      for (var i = 0; i < rows.length; i++) {
        if (rows[i].symbol === current) { idx = i; break; }
      }
      ev.preventDefault();
      var next = idx;
      if (ev.key === "ArrowDown") next = Math.min(rows.length - 1, idx + 1);
      else next = Math.max(0, idx - 1);
      if (next === idx) return;   // 到顶/到底停住，不循环
      navigate(linkTo("symbol", {
        symbol: rows[next].symbol, levels: getLevels().join(",")
      }));
    }
    window.addEventListener("keydown", onKey);
    registerCleanup(function () { window.removeEventListener("keydown", onKey); });
  }

  // 复制兜底：无 clipboard API（非 HTTPS / 老浏览器）时用临时 textarea + execCommand
  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
    return ok;
  }

  // 把 L2 算好的 factsCard（纯事实单一真源）渲染成易读文本。
  // 前端零计算、零口径：只做固定模板渲染，不拼结构、不翻译、不判重合、不写形容词。
  function buildChanlunCopyText(card) {
    if (!card) return "";
    var lines = [];
    var meta = card.meta || {};
    var p2 = function (v) { return v === null || v === undefined ? "—" : Number(v).toFixed(2); };
    var trunc = function (o) { return o && o.truncated ? "（共 " + o.total + " 条，列最近 " + o.shown + " 条）" : ""; };
    lines.push("== " + meta.symbol + " 缠论事实卡（纯事实，判定请自行给出）==");
    var mh = healthPayload();
    if (mh) {
      var bd = mh.breadthDivergence || {};
      var sgn = function (v) {
        return isMissing(v) ? "—" : (v > 0 ? "+" : "") + num(v, 2) + "%";
      };
      var hl = (!isMissing(bd.new_high_52week_count) && !isMissing(bd.new_low_52week_count))
        ? (bd.new_high_52week_count + " / " + bd.new_low_52week_count) : "—";
      lines.push("【大盘基准·" + (mh.benchmarkSymbol || "") + " " + (mh.date || "—") + "】" +
        "站上200日均线占比 " + num(bd.above_sma200_pct, 2) + "%" +
        " · 距52周高点 " + sgn(bd.index_off_high_pct) +
        " · 52周新高/新低 " + hl +
        " · 派发日 " + (isMissing(mh.distributionDays) ? "—" : mh.distributionDays) +
        " · 最近FTD触发日(非当日) " + (mh.followThroughDate || "—") +
        " · VIX " + num(mh.vix, 1));
      var hist = mh.history || [];
      if (hist.length) {
        var tail = hist.slice(-20);
        lines.push("  近" + tail.length + "日大盘分(exposureScore): " +
          tail.map(function (p) {
            return String(p.date || "").slice(5) + " " + num(p.exposureScore, 1);
          }).join(" → "));
      }
      lines.push("  【大盘口径·外部 stock-screener，见 docs/参考-stock-screener完整算法.md §7】" +
        "派发日=近25交易日(约5周)内基准跌幅≥0.2%且成交量>前一日；" +
        "站上200日均线占比=全市场收盘>MA200比例；" +
        "52周新高/新低=近52周(约250交易日)创新高/新低家数；" +
        "大盘分(0–100)=50起 +clamp((收盘/MA200−1)×250,±30) +clamp((收盘/MA50−1)×250,±12) " +
        "+(MA50≥MA200?+8:−8) −min(20,3×max(0,派发日−3)) −(net4%<0?6:0) −(VIX>20?8:0) −(VIX>30?10:0)，" +
        "硬上限:收盘<MA200封顶50、派发日≥8封顶45，FTD保底45；" +
        "近20日序列=history 最近20个交易日(约4周)的大盘分，用来看变化方向。" +
        "【时效】本行读数均为快照当日(" + (mh.date || "—") + ")，仅最近FTD触发日与近20日序列是历史；" +
        "公式含net4%项但快照未下发当日net4%值，故无法逐项复算大盘分。");
    }
    if (card.rs && card.rs.rs !== null && card.rs.rs !== undefined) {
      var r = card.rs, rsDoc = rsPayload(), segs = ["RS 相对强度（全市场百分位）: " + r.rs];
      if (r.rs1m !== null && r.rs1m !== undefined) segs.push("1月 " + r.rs1m);
      if (r.rs3m !== null && r.rs3m !== undefined) segs.push("3月 " + r.rs3m);
      if (r.rs12m !== null && r.rs12m !== undefined) segs.push("12月 " + r.rs12m);
      if (rsDoc && rsDoc.asOf) segs.push("快照 " + String(rsDoc.asOf).slice(0, 10));
      if (rsDoc && rsDoc.universe) segs.push("全市场 " + rsDoc.universe + " 只");
      lines.push(segs.join(" · "));
      if (!isMissing(r.week52HighDist) || !isMissing(r.week52LowDist)) {
        var rsDate = (rsDoc && rsDoc.asOf) ? String(rsDoc.asOf).slice(0, 10) : "—";
        lines.push("  52周位置(RS快照 " + rsDate +
          "): 距52周高 " + (isMissing(r.week52HighDist) ? "—" : num(r.week52HighDist, 2) + "%") +
          "（0=在最高，越大离高越远）· 高于52周低 " +
          (isMissing(r.week52LowDist) ? "—" : num(r.week52LowDist, 2) + "%"));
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
      lines.push("[" + (levelName(lv) || lv) + "] " + m.bars + "根 · asOf " +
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
              var seg = function (tag, bars, rng, sum, up, down) {
                return tag + "(" +
                  (bars !== null && bars !== undefined ? bars + "根," : "") +
                  (rng !== null && rng !== undefined ? "振幅" + rng + "%," : "") +
                  (sum !== null && sum !== undefined ? "MACD面积" + sum + "," : "") +
                  (up !== null && up !== undefined ? "红柱" + up : "") +
                  (down !== null && down !== undefined ? ",绿柱" + down : "") + ")";
              };
              return "bc=" + e.bc + " " +
                seg("当前段", e.curr_bars, e.curr_range_pct,
                  e.curr_macd_hist_sum, e.curr_macd_hist_up_sum, e.curr_macd_hist_down_sum) +
                " vs " +
                seg("对比段", e.compare_bars, e.compare_range_pct,
                  e.macd_hist_sum, e.macd_hist_up_sum, e.macd_hist_down_sum);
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
        lines.push("  " + (levelName(lv) || lv) + ": added=" + (a.join(",") || "无") +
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
    lines.push("数据边界（严禁脑补）：事实卡未下发 MACD 黄白线（DIF/DEA）、均线数值及 1m/5m K 线，" +
      "不得编造“黄白线已回抽零轴”“均线飞吻/唇吻/湿吻”或“5m 精确定位”等结论；若缺失 RS/ATR14/成交量/" +
      "半日市标记/net4% 或附图，仅在开头一次注明假设口径，不反复免责。");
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
    lines.push("- 若名义止损宽度 < 0.5×ATR14，须标红提示“窄分母虚高 R:R”，不得仅凭此当主剧本；" +
      "当 OCO 设于防守位外侧时，须一并写出从入场价到 OCO 的最坏风险倍数，" +
      "确认按建议仓位（0.3R–1.0R）核算不失控。");
    return lines.join("\n");
  
  }

  async function renderStock(symbol, levels, win, listScreen, listPeriod) {
    STOCK_LEVELS = levels.slice();
    LIST_SCREEN = listScreen || "";
    LIST_PERIOD = listPeriod || "all";
    clearDatePicker();
    var ctxBack = captureViewContext(viewEl, "symbol|" + symbol);
    runCleanups(viewEl);
    clear(viewEl);
    renderStatus((HEALTH || {}).g3Passed, {});

    var frag = document.createDocumentFragment();
    var allLevels = LEVELS.filter(function (lv) { return Number(lv.symbols || 0) > 0; })
                          .map(function (lv) { return lv.key; });

    // 静态快照：只有摘要，没有 K 线；沿用旧分支但用新抬头卡。
    if (STATIC) {
      var sd = SNAPSHOT.stocks[symbol] || {};
      var f = sd.facts || {};
      var sq = ((SNAPSHOT.daily && SNAPSHOT.daily.brief) || []).find(function (x) {
        return x.symbol === symbol;
      });
      frag.appendChild(stockHero(symbol, sq));
      frag.appendChild(h("div", "chart-empty", "静态快照不含 K 线"));
      var sFact = h("section");
      var hFact = h("div", "sec-head");
      hFact.appendChild(h("h2", "sec-title", "观察事实"));
      hFact.appendChild(h("span", "sec-count", "数据截止 " + fmtTs(f.ts)));
      sFact.appendChild(hFact);
      var facts = h("div", "facts");
      facts.appendChild(factCard("收盘价", num(f.c)));
      facts.appendChild(factCard("最高 / 最低", num(f.h) + " / " + num(f.l)));
      facts.appendChild(factCard("涨跌幅", pct(f.chg)));
      facts.appendChild(factCard("CD 命中", (f.cdBuyCount || 0) + " 次", "buy"));
      facts.appendChild(factCard("CD 命中", (f.cdSellCount || 0) + " 次", "sell"));
      facts.appendChild(factCard("蓝梯", num(f.blueUpper) + " / " + num(f.blueLower)));
      sFact.appendChild(facts);
      frag.appendChild(sFact);
      var allBrief = (SNAPSHOT.daily && SNAPSHOT.daily.brief) || [];
      var concept = (sq && sq.concepts && sq.concepts[0]) || "";
      var brief = concept ? allBrief.filter(function (x) {
        return x && x.concepts && x.concepts[0] === concept;
      }) : (sq ? [sq] : []);
      frag.appendChild(multiPeriodTable(brief, "全周期共振速览",
        brief.length + " 只 · 板块 " + (concept || "未分类"), "该标的没有多周期摘要"));
      var biz = businessInfo(sd.profile, symbol, levels);
      if (biz) frag.appendChild(biz);
      var sideRows = (SNAPSHOT.daily && SNAPSHOT.daily.brief) || [];
      var mounted = mountStockLayout(frag, {
        rows: sideRows, current: symbol, levels: levels,
        screen: "", period: "all",
        meta: { screens: [{ id: "", name: "全部标的" }], levels: [], lv_short: {} }
      });
      viewEl.appendChild(mounted.layout);
      bindStockKeys(function () { return sideRows; }, symbol, function () { return levels; });
      footSrcEl.textContent = "静态快照 · " + (sd.source || "L1/L2");
      return;
    }

    // 一次请求拿全部周期：切换周期只显示/隐藏，不再整页刷新。
    // 左侧列表独立走 /api/sidebar-list（同一 ctx 口径、可按缠论胶囊+周期筛），与详情并行取。
    var pair = await Promise.all([
      api("/api/stock/" + encodeURIComponent(symbol) +
        "?levels=" + encodeURIComponent(allLevels.join(","))),
      api("/api/sidebar-list?screen=" + encodeURIComponent(LIST_SCREEN) +
        "&period=" + encodeURIComponent(LIST_PERIOD))
    ]);
    var payload = pair[0];
    var listData = pair[1];
    var series = payload.series || {};
    var q = payload.quote;
    frag.appendChild(stockHero(symbol, q));
    if (payload.reason === "no_data") {
      frag.appendChild(h("div", "chart-empty",
        "该标的在清单里，但还没有 K 线数据（未接入）"));
    }
    setMeta(shortSym(symbol) + " · " + levels.join(" / "), payload.asOf);

    // 控制台：周期胶囊（带 CD 小圆点）在左，预设在右。
    var toolbar = h("div", "chart-toolbar");
    var picker = h("div", "tf-picker");
    var pills = {};
    allLevels.forEach(function (lv) {
      var btn = h("button", "tf-btn", levelName(lv));
      btn.type = "button";
      var pv0 = q && q.periods && q.periods[lv];
      var buy0 = !!(pv0 && pv0.cdBuy), sell0 = !!(pv0 && pv0.cdSell);
      if (buy0 || sell0) {
        btn.insertBefore(h("i", "tf-dot " +
          (buy0 && sell0 ? "both" : (buy0 ? "buy" : "sell"))), btn.firstChild);
        btn.title = "近 5 日 " + (buy0 && sell0 ? "抄底 + 卖出"
          : (buy0 ? "抄底" : "卖出"));
      } else {
        btn.title = "近 5 日无 CD 信号";
      }
      pills[lv] = btn;
      picker.appendChild(btn);
    });
    toolbar.appendChild(picker);

    var presets = h("div", "preset-group toolbar-right");
    // 四宫格是固定周期组合（2026-12-08 改）：之前取 allLevels.slice(0, 4)，
    // 追加周期（收藏票的 15m）会混进宫格。没数据的周期由 apply() 过滤，照实显示。
    // "全部"仍用 allLevels（已按 symbols>0 过滤过）。
    [["日线专注", ["daily"]],
     ["四宫格01", ["weekly", "daily", "2h", "30m"]],
     ["四宫格02", ["weekly", "daily", "4h", "60m"]],
     ["全部", allLevels]].forEach(function (p) {
      if (!p[1].length) return;             // 没有可用周期就不出这个按钮
      var btn = h("button", "preset-btn", p[0]);
      btn.type = "button";
      btn.addEventListener("click", function () { apply(p[1]); });
      presets.appendChild(btn);
    });
    toolbar.appendChild(presets);

    // ---- 指标开关（TV 式，PLAN-31）：注册表驱动，可任意勾选叠加；记忆在 localStorage ----
    var IND_KEY = "chart.indicators";
    var registry = window.LadderChart.listIndicators ? window.LadderChart.listIndicators() : [];
    var selectedInd = {};
    function loadSelectedIndicators() {
      // 默认只开「蓝梯+CD」保持现有页面；「缠论」手动勾上（勾上后默认显示原仓库默认全部层）
      try {
        var raw = localStorage.getItem(IND_KEY);
        if (raw) {
          var arr = JSON.parse(raw);
          if (Array.isArray(arr)) return arr;
        }
      } catch (e) {}
      return ["ladder"];
    }
    loadSelectedIndicators().forEach(function (id) { selectedInd[id] = true; });

    // 指标模块只收该周期整段 seriesLevel；返回图元数组由渲染器统一画
    function buildLayers(seriesLevel) {
      var layers = [];
      registry.forEach(function (mod) {
        if (!selectedInd[mod.id]) return;
        try {
          var got = mod.build(seriesLevel);
          if (Array.isArray(got)) layers = layers.concat(got);
        } catch (e) {
          console.error("[indicator] " + mod.id + " build 失败", e);
        }
      });
      return layers;
    }
    var chartHandles = {};   // lv -> render 返回的 {setLayers}（切指标不重置缩放）
    function redrawIndicatorLayers() {
      allLevels.forEach(function (lv) {
        var handle = chartHandles[lv];
        if (handle) handle.setLayers(buildLayers(series[lv] || {}));
      });
    }
    function indicatorError(id) {
      var msg = "";
      allLevels.forEach(function (lv) {
        var ind = (series[lv] || {}).indicators || {};
        var c = ind[id];
        if (!msg && c && c.error) msg = c.error;
      });
      return msg;
    }
    var indWrap = h("div", "ind-picker");
    var indBtn = h("button", "preset-btn ind-btn", "指标 ▾");
    indBtn.type = "button";
    indBtn.title = "选指标（可同时开多个）";
    var indPanel = h("div", "ind-panel");
    if (!registry.length) {
      // 指标脚本没加载到（典型：浏览器缓存了旧 index.html / 旧 chart.js）→ 明确说出来，不装空面板
      var emptyItem = h("div", "ind-item faint", "指标脚本未加载，请强制刷新（Ctrl+F5）");
      indPanel.appendChild(emptyItem);
    }
    registry.forEach(function (mod) {
      var item = h("label", "ind-item");
      var cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = !!selectedInd[mod.id];
      cb.addEventListener("change", function () {
        if (cb.checked) selectedInd[mod.id] = true;
        else delete selectedInd[mod.id];
        var ids = registry.filter(function (m) { return selectedInd[m.id]; })
                          .map(function (m) { return m.id; });
        try { localStorage.setItem(IND_KEY, JSON.stringify(ids)); } catch (e) {}
        redrawIndicatorLayers();
      });
      item.appendChild(cb);
      item.appendChild(h("span", null, mod.name));
      var errMsg = indicatorError(mod.id);
      if (errMsg) {
        var eb = h("span", "ind-err", "算不出");
        eb.title = errMsg;
        item.appendChild(eb);
      }
      indPanel.appendChild(item);
    });
    indBtn.addEventListener("click", function () { indPanel.classList.toggle("on"); });
    // TV 式：点面板外 / 按 Esc 收起；监听挂 document，切屏用 registerCleanup 清掉
    function onIndDocClick(ev) {
      if (!indWrap.contains(ev.target)) indPanel.classList.remove("on");
    }
    function onIndDocKey(ev) {
      if (ev.key === "Escape") indPanel.classList.remove("on");
    }
    document.addEventListener("click", onIndDocClick);
    document.addEventListener("keydown", onIndDocKey);
    registerCleanup(function () {
      document.removeEventListener("click", onIndDocClick);
      document.removeEventListener("keydown", onIndDocKey);
    });
    indWrap.appendChild(indBtn);
    indWrap.appendChild(indPanel);
    presets.insertBefore(indWrap, presets.firstChild);

    // 一键复制缠论数据（渲染 L2 算好的 factsCard 纯事实卡，前端零计算/零口径）。
    // factsCard 默认不随个股页下发（逐根回放 ~3~7 s），点按钮时才按需取一次。
    var copyBtn = h("button", "preset-btn", "复制缠论数据");
    copyBtn.type = "button";
    copyBtn.title = "复制本标的全部周期的缠论事实卡（只含事实，供 AI 分析）到剪贴板";
    function flashBtn(btn, ok) {
      var old = btn.textContent;
      btn.textContent = ok ? "已复制 ✓" : "复制失败";
      setTimeout(function () { btn.textContent = old; }, 1600);
    }
    copyBtn.addEventListener("click", async function () {
      if (copyBtn.disabled) return;
      copyBtn.disabled = true;
      var old = copyBtn.textContent;
      copyBtn.textContent = "生成中…";
      try {
        var fc = await api("/api/stock/" + encodeURIComponent(symbol) +
          "?levels=" + encodeURIComponent(allLevels.join(",")) + "&factsCard=1");
        copyBtn.textContent = old;
        if (!fc || !fc.factsCard) { flashBtn(copyBtn, false); return; }
        var text = buildChanlunCopyText(fc.factsCard);
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { flashBtn(copyBtn, true); },
            function () { flashBtn(copyBtn, fallbackCopy(text)); });
        } else {
          flashBtn(copyBtn, fallbackCopy(text));
        }
      } catch (e) {
        copyBtn.textContent = old;
        flashBtn(copyBtn, false);
      } finally {
        copyBtn.disabled = false;
      }
    });
    presets.appendChild(copyBtn);

    // 一键复制截图：日线 + 60m 各最近 200 根纯 K 线（不叠指标），带标的/周期/截至日期标题，
    // 上下拼一张 PNG 写剪贴板。离屏渲染不复用页面 canvas，故不受当前勾选周期/缩放影响。
    var shotBtn = h("button", "preset-btn", "复制截图");
    shotBtn.type = "button";
    shotBtn.title = "复制日线 + 60分钟各最近 200 根纯 K 线（含标的与周期标题），拼成一张图片";
    function dataUrlToBlob(url) {
      var bin = atob(url.split(",")[1]);
      var arr = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      return new Blob([arr], { type: "image/png" });
    }
    shotBtn.addEventListener("click", function () {
      var W = 1000, H = 260, HEAD = 30, GAP = 8;
      var holder = h("div");
      holder.style.cssText = "position:fixed;left:-99999px;top:0;width:" + W + "px;pointer-events:none;";
      document.body.appendChild(holder);
      var charts = [];
      var css = getComputedStyle(document.documentElement);
      var cardBg = css.getPropertyValue("--card").trim() || "#ffffff";
      var ink = css.getPropertyValue("--ink").trim() || "#111827";
      ["daily", "60m"].forEach(function (lv) {
        var d = series[lv] || {};
        var bars = Array.isArray(d.bars) ? d.bars : [];
        if (!bars.length) return;
        var slice = bars.slice(-200);
        var host = h("div");
        holder.appendChild(host);
        var handle = window.LadderChart.render(host, {
          bars: slice, level: lv,
          link: window.LadderChart.createLink(),
          minHeight: H, maxHeight: H, heightRatio: 0.26,
          defaultBars: 200, layers: [], showVolume: true
        });
        if (handle) {
          if (handle.paintNow) handle.paintNow();
          if (handle.canvas) {
            charts.push({
              canvas: handle.canvas,
              title: symbol + " · " + levelName(lv) + "（" + lv + "） · 最近 " +
                slice.length + " 根 · 截至 " + String(slice[slice.length - 1].ts || "").slice(0, 10)
            });
          }
        }
      });
      var ok = false;
      if (charts.length && navigator.clipboard && window.ClipboardItem) {
        try {
          var out = document.createElement("canvas");
          var unit = HEAD + H;
          out.width = W;
          out.height = charts.length * unit + (charts.length - 1) * GAP;
          var octx = out.getContext("2d");
          octx.fillStyle = cardBg;
          octx.fillRect(0, 0, out.width, out.height);
          charts.forEach(function (c, idx) {
            var y = idx * (unit + GAP);
            octx.fillStyle = cardBg;
            octx.fillRect(0, y, W, HEAD);
            octx.fillStyle = ink;
            octx.font = 'bold 14px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
            octx.textAlign = "left";
            octx.textBaseline = "middle";
            octx.fillText(c.title, 12, y + HEAD / 2);
            octx.drawImage(c.canvas, 0, y + HEAD, W, H);
          });
          var blob = dataUrlToBlob(out.toDataURL("image/png"));
          navigator.clipboard.write([new ClipboardItem({ "image/png": blob })])
            .then(function () { flashBtn(shotBtn, true); },
                  function () { flashBtn(shotBtn, false); });
          ok = true;
        } catch (e) { ok = false; }
      }
      Array.prototype.forEach.call(holder.children, function (host) {
        if (host._ladderCleanup) host._ladderCleanup();
      });
      holder.remove();
      if (!ok) flashBtn(shotBtn, false);
    });
    presets.appendChild(shotBtn);
    frag.appendChild(toolbar);

    // 图表网格：所有周期一次渲染，切换只切可见性（LadderChart 状态不丢）。
    var grid = h("div", "chart-grid");
    if (!STOCK_LINK) STOCK_LINK = window.LadderChart.createLink();
    var link = STOCK_LINK;
    // 新标签页从 URL 还原上一页带来的时间窗口（跨标签页只有 URL 能传）。
    // 只在本页尚无用户调整时套用；格式不对就忽略，走下面的默认视图，不猜不补 0。
    if (win && !link.userAdjusted) {
      var wParts = win.split(",");
      if (wParts.length === 2) {
        var wCenter = Number(wParts[0]);
        var wSpan = Number(wParts[1]);
        if (isFinite(wCenter) && isFinite(wSpan) && wSpan >= 60000) {
          link.centerTs = wCenter;
          link.spanMs = wSpan;
          link.userAdjusted = true;
        }
      }
    }
    // 用户手动缩放/平移过 → 切股票保留同一时间窗口；否则回到各票默认视图。
    if (!link.userAdjusted) {
      link.centerTs = null;
      link.spanMs = null;
    }
    link.crossTs = null;
    link.crossPrice = null;
    var panels = {};
    allLevels.forEach(function (lv) {
      var d = series[lv] || {};
      var bars = Array.isArray(d.bars) ? d.bars : [];
      var panel = h("div", "chart-panel");
      panel.setAttribute("data-level", lv);
      var ph = h("div", "panel-head");
      var pl = h("div", "panel-head-left");
      pl.appendChild(h("span", "panel-name", levelName(lv)));
      var pv = q && q.periods && q.periods[lv];
      if (pv) pl.appendChild(posDist(pv.position, pv.distBlueUpper));
      if (pv && pv.cdBuy) pl.appendChild(h("span", "badge sig-buy", "抄底"));
      if (pv && pv.cdSell) pl.appendChild(h("span", "badge sig-sell", "卖出"));
      ph.appendChild(pl);
      var pr = h("div", "panel-head-right");
      if (pv) {
        pr.appendChild(h("span", "panel-stat", "蓝梯 " + num(pv.blueUpper) + " ~ " + num(pv.blueLower)));
      }
      if (d.lagging) {
        // 名字说清算法（ADR-0006）：判的是"本周期末根早于日线末根"，
        // 不是"这根 K 线没走完"。悬停给出两边具体时间，不用猜。
        var lagTag = h("span", "lag-pill", "末根未同步");
        lagTag.title = "本周期末根 " + fmtTs(d.asOf) + "，日线已到 " + fmtTs(d.dailyAsOf);
        pr.appendChild(lagTag);
      }
      ph.appendChild(pr);
      panel.appendChild(ph);

      if (bars.length && !d.error) {
        var box = h("div", "chart-box");
        var host = h("div");
        box.appendChild(host);
        panel.appendChild(box);
        chartHandles[lv] = window.LadderChart.render(host, {
          bars: bars, level: lv, link: link,
          minHeight: 180, maxHeight: 500,
          heightRatio: 0.38,
          layers: buildLayers(d)
        });
      } else {
        panel.appendChild(h("div", "chart-empty", "无数据（不画空坐标系）"));
      }
      panels[lv] = panel;
      grid.appendChild(panel);
    });
    frag.appendChild(grid);

    // 底部：跨周期速览复用 mp-new 矩阵。数据仍是 stock_page 那一份 brief，
    // 只按当前票的第一个概念过滤出同板块成员——不再只画自己。
    var allBrief = Array.isArray(payload.brief) ? payload.brief : [];
    var concept = (q && q.concepts && q.concepts[0]) || "";
    var brief = concept ? allBrief.filter(function (x) {
      return x && x.concepts && x.concepts[0] === concept;
    }) : (q ? [q] : []);
    frag.appendChild(multiPeriodTable(brief, "全周期共振速览",
      brief.length + " 只 · 板块 " + (concept || "未分类"), "该标的没有多周期摘要"));
    var biz = businessInfo(payload.profile, symbol, levels);
    if (biz) frag.appendChild(biz);

    var sideRows = Array.isArray(listData.rows) ? listData.rows : [];
    var mounted = mountStockLayout(frag, {
      rows: sideRows, current: symbol, levels: levels,
      screen: listData.screen || "", period: listData.period || "all",
      meta: listData,
      onRowsChange: function (rows) { sideRows = rows; }
    });
    viewEl.appendChild(mounted.layout);
    bindStockKeys(function () { return sideRows; }, symbol, function () { return levels; });

    function apply(sel) {
      sel = sel.filter(function (lv) { return !!panels[lv]; });
      if (!sel.length) sel = ["daily"];
      levels = sel;
      STOCK_LEVELS = sel.slice();
      mounted.sidebar.setLevels(sel);   // 侧边栏跳转保留当前宫格
      grid.className = "chart-grid" + (sel.length > 1 ? (sel.length >= 5 ? " cols-3" : " multi") : "");
      allLevels.forEach(function (lv) {
        panels[lv].style.display = sel.indexOf(lv) >= 0 ? "" : "none";
        pills[lv].classList.toggle("on", sel.indexOf(lv) >= 0);
      });
      // URL 只改参数，不刷新页面，也不新增历史记录。
      if (window.history && history.replaceState) {
        history.replaceState(null, "", linkTo("symbol", {
          symbol: symbol, levels: sel.join(",")
        }));
      }
      setMeta(shortSym(symbol) + " · " + sel.join(" / "), payload.asOf);
    }
    // 周期胶囊单选：点一个只显示它；多宫格交给右侧预设。
    allLevels.forEach(function (lv) {
      pills[lv].addEventListener("click", function () {
        if (levels.length === 1 && levels[0] === lv) return;
        apply([lv]);
      });
    });
    apply(levels);

    footSrcEl.textContent = "";
    restoreViewContext(viewEl, ctxBack);
  }

  // ---------- 观察台分区跳转：顶栏「观察台」的箭头 ----------
  // 双段按钮：文字照常走软路由切视图；箭头展开本页分区清单，点一项滚过去。
  // 清单从已渲染的 section[data-anchor] 读，标题取 .sec-title，不另维护一份文案。
  var dailyMenuWrap = null;
  var dailyMenuBtn = null;
  var dailyMenuPanel = null;

  function closeDailyMenu() {
    if (!dailyMenuPanel || dailyMenuPanel.hidden) return;
    dailyMenuPanel.hidden = true;
    dailyMenuPanel.textContent = "";
    if (dailyMenuBtn) dailyMenuBtn.setAttribute("aria-expanded", "false");
    document.removeEventListener("click", onDailyMenuOutside, true);
    document.removeEventListener("keydown", onDailyMenuKey, true);
  }

  function onDailyMenuOutside(ev) {
    if (dailyMenuWrap && !dailyMenuWrap.contains(ev.target)) closeDailyMenu();
  }

  function onDailyMenuKey(ev) {
    if (ev.key === "Escape") closeDailyMenu();
  }

  function mountDailyMenu() {
    if (STATIC || dailyMenuWrap) return;
    dailyMenuWrap = document.getElementById("daily-split");
    dailyMenuBtn = document.getElementById("daily-menu-btn");
    dailyMenuPanel = document.getElementById("daily-menu");
    if (!dailyMenuWrap || !dailyMenuBtn || !dailyMenuPanel) return;

    dailyMenuBtn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      if (!dailyMenuPanel.hidden) { closeDailyMenu(); return; }

      // 非观察台页没有分区可列，箭头等同点「观察台」回首页。
      if (routeInfo().view !== "daily") {
        navigate(linkTo("daily", {}));
        return;
      }

      var secs = viewEl.querySelectorAll("section[data-anchor]");
      dailyMenuPanel.textContent = "";
      for (var i = 0; i < secs.length; i++) {
        (function (sec) {
          var title = sec.querySelector(".sec-title");
          var label = title ? String(title.textContent || "").trim() : "";
          if (!label) return;
          var item = h("button", null, label);
          item.type = "button";
          item.addEventListener("click", function () {
            closeDailyMenu();
            if (sec.scrollIntoView) sec.scrollIntoView({ behavior: "smooth", block: "start" });
          });
          dailyMenuPanel.appendChild(item);
        })(secs[i]);
      }

      dailyMenuPanel.hidden = false;
      dailyMenuBtn.setAttribute("aria-expanded", "true");
      document.addEventListener("click", onDailyMenuOutside, true);
      document.addEventListener("keydown", onDailyMenuKey, true);
    });
  }

  // ---------- 顶部代码跳转 + 清单联想 ----------
  // 清单来自 health.symbols（watchlist 唯一 owner），纯本地子串匹配，不发请求。
  var jumpForm = document.getElementById("jump-form");
  var jumpInput = document.getElementById("jump-input");
  var jumpList = h("div", "search-suggest");
  jumpForm.appendChild(jumpList);
  var suggestItems = [];
  var suggestAt = -1;

  function normSym(v) {
    var s = String(v || "").trim().toUpperCase();
    if (s.indexOf("US.") === 0) s = s.slice(3);
    return s;
  }
  function closeSuggest() {
    jumpList.textContent = "";
    jumpList.classList.remove("on");
    suggestItems = [];
    suggestAt = -1;
  }
  function paintSuggestAt() {
    var nodes = jumpList.children;
    for (var i = 0; i < nodes.length; i++) {
      nodes[i].classList.toggle("on", i === suggestAt);
    }
  }
  function openSuggest() {
    var q = normSym(jumpInput.value);
    if (!q) { closeSuggest(); return; }
    var hits = [];
    for (var i = 0; i < SYMBOLS.length && hits.length < 8; i++) {
      var full = SYMBOLS[i];
      var code = normSym(full);
      if (code.indexOf(q) >= 0) hits.push(full);
    }
    if (!hits.length) { closeSuggest(); return; }
    suggestItems = hits;
    suggestAt = -1;
    jumpList.textContent = "";
    hits.forEach(function (full) {
      var it = h("div", "suggest-item", full);
      it.addEventListener("mousedown", function (ev) {
        ev.preventDefault();
        navigate(linkTo("symbol", { symbol: full }));
      });
      jumpList.appendChild(it);
    });
    jumpList.classList.add("on");
  }
  jumpInput.addEventListener("input", openSuggest);
  jumpInput.addEventListener("keydown", function (ev) {
    if (!suggestItems.length) return;
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      suggestAt = ev.key === "ArrowDown"
        ? (suggestAt + 1) % suggestItems.length
        : (suggestAt <= 0 ? suggestItems.length - 1 : suggestAt - 1);
      paintSuggestAt();
    } else if (ev.key === "Escape") {
      closeSuggest();
    }
  });
  jumpInput.addEventListener("blur", function () { closeSuggest(); });
  jumpForm.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var sym = (jumpInput.value || "").trim().toUpperCase();
    if (!sym && suggestAt < 0) return;
    if (suggestAt >= 0) {
      navigate(linkTo("symbol", { symbol: suggestItems[suggestAt] }));
      return;
    }
    if (sym.indexOf(".") < 0) sym = "US." + sym;
    navigate(linkTo("symbol", { symbol: sym }));
  });

  // 在线：站内 <a> 统一走软路由；静态：交给 hashchange。
  if (!STATIC) {
    document.addEventListener("click", function (ev) {
      if (ev.defaultPrevented || ev.button !== 0 ||
          ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
      if (!a || a.target || a.hasAttribute("download")) return;
      var href = a.getAttribute("href");
      if (!href || href.charAt(0) === "#") return;
      var url;
      try { url = new URL(href, location.href); } catch (e) { return; }
      if (url.origin !== location.origin) return;
      ev.preventDefault();
      navigate(url.pathname + url.search + url.hash);
    });
    // 键盘原地切换会 pushState，浏览器前进/后退必须重绘当前视图。
    window.addEventListener("popstate", function () { boot(); });
  }

  // ---------- 视图 4：设置 ----------
  //
  // 两条时间线，各管一件事：
  //   数据刷新（slots）—— 到点抓全周期、补表、出当天快照
  //   推送（notifyAt）—— 一天只发一次结论到 Discord
  // 两者互不依赖：推送时刻不在刷新时段上时，只读事实表发，不抓盘。

  async function renderSettings() {
    clearDatePicker();
    runCleanups(viewEl);
    clear(viewEl);
    if (STATIC) {
      viewEl.appendChild(h("div", "empty", "静态快照不含设置页，请打开实时页面。"));
      return;
    }
    var d = await api("/api/settings");
    if (footStatusEl) footStatusEl.textContent = "设置";
    var frag = document.createDocumentFragment();
    frag.appendChild(scheduleSection(d.schedule));
    frag.appendChild(alertsSection(d.alerts));
    frag.appendChild(opendSection(d.opend));
    viewEl.appendChild(frag);
  }

  function alertsSection(cfg) {
    var sec = h("section", "set-section");
    sec.appendChild(h("h1", "set-title", "告警推送"));
    sec.appendChild(h("p", "set-subtitle",
      "数据一变就按 config/alerts.json 的规则求值，命中时发一条 Discord 消息（embed 卡片）。关掉后两个出口都不求值；单条规则在文件里用 enabled 控制。"));

    var on = !!(cfg && cfg.enabled);
    var btn = h("button", "btn " + (on ? "btn-primary" : ""),
                on ? "告警已开启" : "告警已关闭");
    btn.type = "button";
    var result = h("div", "set-result");
    function paint(s) {
      on = !!(s && s.enabled);
      btn.textContent = on ? "告警已开启" : "告警已关闭";
      btn.classList.toggle("btn-primary", on);
    }
    paint(cfg);
    btn.addEventListener("click", function () {
      var want = !on;
      btn.disabled = true;
      post("/api/alerts", { enabled: want }).then(function (s) {
        btn.disabled = false;
        paint(s);
        result.textContent = want ? "已开启：数据更新时求值并推送" : "已关闭：不再求值、不再推送";
      }).catch(function (err) {
        btn.disabled = false;
        result.textContent = "切换失败：" + err.message;
      });
    });
    var actions = h("div", "set-actions");
    actions.appendChild(result);
    actions.appendChild(btn);
    sec.appendChild(actions);
    return sec;
  }

  function opendSection(cfg) {
    var sec = h("section", "set-section");
    sec.appendChild(h("h1", "set-title", "OpenD 盘中"));
    sec.appendChild(h("p", "set-subtitle",
      "轮询周期与回看根数。只对收藏且标了 useOpenD 的票生效；不改判定与账本。"));

    var all = ["daily", "1m", "5m", "15m", "30m", "60m", "2h", "4h"];
    var chosen = {};
    (cfg && cfg.periods ? cfg.periods : []).forEach(function (p) { chosen[p] = true; });
    var boxes = {};
    all.forEach(function (p) {
      var lab = h("label", "opend-period");
      var cb = h("input");
      cb.type = "checkbox";
      cb.checked = !!chosen[p];
      boxes[p] = cb;
      lab.appendChild(cb);
      lab.appendChild(document.createTextNode(" " + p));
      sec.appendChild(lab);
    });

    var save = h("button", "btn btn-primary", "保存 OpenD 设置");
    save.type = "button";
    var result = h("div", "set-result");
    save.addEventListener("click", function () {
      var ps = all.filter(function (p) { return boxes[p].checked; });
      save.disabled = true;
      post("/api/settings", { section: "opend", payload: { periods: ps } })
        .then(function (r) {
          save.disabled = false;
          result.textContent = "已保存 · " + (r.diff || []).length + " 项变更";
        }).catch(function (err) {
          save.disabled = false;
          result.textContent = "保存失败：" + err.message;
        });
    });
    var actions = h("div", "set-actions");
    actions.appendChild(result);
    actions.appendChild(save);
    sec.appendChild(actions);
    return sec;
  }

  function scheduleSection(s) {
    var sec = h("section", "set-section");

    var top = h("div", "set-top");
    var titleBox = h("div");
    titleBox.appendChild(h("h1", "set-title", "自动化调度配置"));
    titleBox.appendChild(h("p", "set-subtitle", "可视化编辑调度时刻，保存后同步至后端配置"));
    top.appendChild(titleBox);
    sec.appendChild(top);

    var grid = h("div", "set-grid");
    var refresh = timeGroup(
      "数据刷新",
      "到点抓全周期、补事实表、出当天快照。只决定什么时候抓，不管什么时候发。",
      s.slots || []);
    var push = timeGroup(
      "推送",
      "到点把结论发到 Discord。落在刷新时段上就刷完发，不落在就只发不抓。",
      s.notifyAt || []);
    grid.appendChild(refresh.el);
    grid.appendChild(push.el);
    sec.appendChild(grid);

    var actions = h("div", "set-actions");
    var save = h("button", "btn btn-primary", "保存设置");
    save.type = "button";
    var result = h("div", "set-result");
    actions.appendChild(result);
    actions.appendChild(save);
    sec.appendChild(actions);

    var before = { slots: (s.slots || []).slice(), notifyAt: (s.notifyAt || []).slice() };

    async function write(payload, isUndo) {
      save.disabled = true;
      try {
        var r = await post("/api/settings", { section: "schedule", payload: payload });
        clear(result);
        result.appendChild(document.createTextNode(
          (isUndo ? "已撤销" : "已保存") + " · 变更：" + diffText(r.diff)));
        if (!isUndo && r.diff.length) {
          var undo = h("button", "btn btn-sm", "撤销");
          undo.type = "button";
          undo.addEventListener("click", function () {
            undo.disabled = true;
            write(before, true);
          });
          result.appendChild(document.createTextNode(" "));
          result.appendChild(undo);
        }
        if (isUndo) await renderSettings();
      } catch (e) {
        flash(e.message, false);
      } finally {
        save.disabled = false;
      }
    }

    save.addEventListener("click", function () {
      write({ slots: refresh.values(), notifyAt: push.values() }, false);
    });

    return sec;
  }

  /**
   * 一组时刻：每行一个 HH:MM，行标题就是那个时刻本身。
   * 刷新和推送都是这个形状，所以只有一份实现。
   */
  function timeGroup(title, desc, times) {
    var group = h("section", "set-group");
    var head = h("div", "set-group-head");
    head.appendChild(h("h2", "set-group-title", title));
    head.appendChild(h("p", "set-group-desc", desc));
    group.appendChild(head);

    var count = h("span", "set-card-count", (times.length ? times.length : 1) + " 个时刻");
    head.appendChild(count);

    var body = h("div", "set-group-body");
    var list = h("div", "set-pills");
    body.appendChild(list);
    var rows = [];

    function syncCount() { count.textContent = rows.length + " 个时刻"; }

    var add = h("button", "set-pill set-pill-add", "+ 添加时刻");
    add.type = "button";
    add.addEventListener("click", function () { addRow(""); });

    function addRow(t) {
      var pill = h("div", "set-pill");
      pill.appendChild(h("span", "set-pill-dot"));

      var input = h("input", "set-time");
      input.type = "text";
      input.value = t || "";
      input.placeholder = "16:00";
      input.maxLength = 5;
      pill.appendChild(input);

      var del = h("button", "set-pill-x", "×");
      del.type = "button";
      del.title = "移除时刻";
      pill.appendChild(del);
      list.insertBefore(pill, add);

      var item = { row: pill, input: input };
      del.addEventListener("click", function () {
        // 至少留一行：空表等于把这件事关掉，那件事归顶栏的暂停按钮。
        if (rows.length <= 1) return;
        var i = rows.indexOf(item);
        if (i < 0) return;
        rows.splice(i, 1);
        list.removeChild(pill);
        syncCount();
      });
      rows.push(item);
      syncCount();
      return item;
    }

    list.appendChild(add);
    (times.length ? times : [""]).forEach(addRow);
    group.appendChild(body);

    return {
      el: group,
      values: function () {
        return rows.map(function (r) { return String(r.input.value).trim(); });
      }
    };
  }

  function diffText(diff) {
    if (!diff || !diff.length) return "无";
    return diff.map(function (x) {
      if (x.field === "slots") {
        return "刷新时刻 " + (x.from || []).join(" / ") + " → " + x.to.join(" / ");
      }
      if (x.field === "notifyAt") {
        return "推送时刻 " + (x.from || []).join(" / ") + " → " + x.to.join(" / ");
      }
      return String(x.field);
    }).join("；");
  }

  // ---------- 启动入口 ----------
  async function boot() {
    // K 线浮窗是全局单例、挂在 document.body 上，不属于任何一屏。
    // 切视图时它不一定收到 mouseleave（面板被替换/宿主已脱离文档），
    // 所以每次进 boot 先无条件收掉，免得它跟到别的页面。
    if (window.LadderChart && window.LadderChart.resetTip) {
      window.LadderChart.resetTip();
    }
    runCleanups(viewEl);
    if (STATIC && !SNAPSHOT) SNAPSHOT = readSnapshot();
    var r = routeInfo();
    var viewName = r.view;
    if (viewName !== "symbol") STOCK_LEVELS = [];
    var symbol = viewName === "symbol" ? r.value : "";
    var name = viewName === "concept" ? r.value : "";
    var sub = r.params.sub || "";
    var levelsParam = r.params.levels || "";
    var date = r.params.date || "";
    LIST_SCREEN = r.params.list || "";
    LIST_PERIOD = r.params.listPeriod || "all";

    var activeNav = symbol ? "" : viewName;
    document.querySelectorAll("[data-nav]").forEach(function (a) {
      a.classList.toggle("on", a.getAttribute("data-nav") === activeNav);
      if (a.parentNode && a.parentNode.classList.contains("nav-split")) {
        a.parentNode.classList.toggle("on", a.getAttribute("data-nav") === activeNav);
      }
    });
    closeDailyMenu();
    mountDailyMenu();
    mountSnapshotButton();
    mountOpenDButton();
    mountSchedulerButton();
    mountLogButton();

    try {
      if (STATIC && !SNAPSHOT) throw new Error("静态快照数据缺失");
      var srP = STATIC ? Promise.resolve(null) : api("/api/starred");
      var pair = await Promise.all([srP, api("/api/health")]);
      if (!STATIC) {
        var sr = pair[0];
        STARRED_SYMBOLS = Array.isArray(sr.starredSymbols) ? sr.starredSymbols : [];
      }
      var health = pair[1];
      HEALTH = health;
      LEVELS = Array.isArray(health.levels) ? health.levels : [];
      SYMBOLS = Array.isArray(health.symbols) ? health.symbols : [];
      rebuildLevelMap();
      if (!LEVELS.length) {
        throw new Error("后端 /api/health 未下发周期表（levels 为空）");
      }
      var sel = (levelsParam || "").split(",").filter(function (x) { return !!x; });
      if (!sel.length) {
        var firstAvail = LEVELS.find(function (lv) { return Number(lv.symbols || 0) > 0; });
        sel = [health.defaultLevel || (firstAvail && firstAvail.key) || LEVELS[0].key];
      }
      UI = health.ui || UI;
      DISCIPLINE = Array.isArray(health.discipline) ? health.discipline : [];

      if (symbol) {
        await renderStock(symbol, sel, r.params.win, LIST_SCREEN, LIST_PERIOD);
      } else if (viewName === "concept" && name) {
        await renderConcept(name, sub);
      } else if (viewName === "ledger") {
        await renderLedger();
      } else if (viewName === "scanner") {
        if (!APP.views.scanner) throw new Error("筛选器仅在在线模式可用（静态快照不含筛选数据）");
        await APP.views.scanner();
      } else if (viewName === "settings") {
        await renderSettings();
      } else {
        await renderDaily(date);
      }
    } catch (err) {
      clearDatePicker();
      clear(viewEl);
      var box = h("div", "empty");
      box.appendChild(h("b", null, "终端加载失败"));
      box.appendChild(h("div", null, err.message || String(err)));
      viewEl.appendChild(box);
      if (footStatusEl) footStatusEl.textContent = "—";
    }
  }

  // 公共层出口：独立视图文件（scanner.js）从这里取工具并注册 APP.views.*。
  // 唯一一份工具实现在本闭包内，暴露引用而非复制，避免两处工具分叉（PLAN-27 §3.5）。
  window.APP = {
    STATIC: STATIC,
    h: h, clear: clear, api: api, post: post, openModal: openModal,
    pct: pct, num: num, isMissing: isMissing, shortSym: shortSym,
    linkTo: linkTo,
    levels: function () { return LEVELS.slice(); },   // 公共层只读引用（筛选器周期选择用）
    views: {}
  };

  boot();
  if (STATIC) window.addEventListener("hashchange", boot);
})();