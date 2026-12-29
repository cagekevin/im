/* 图表渲染器（Canvas 视口渲染 + 多周期联动）。**不认识任何具体指标**。
 *
 * 分层（PLAN-31）：
 *   - 本文件只画：网格/坐标轴、蜡烛、通用图元（line/rect/marker/tag）、十字线、浮窗。
 *   - 指标数据→图元 的翻译归 web/indicators/<id>.js，经 registerIndicator 注册。
 *   - 颜色唯一 owner 仍是 style.css 的 :root 变量；图元里只写变量名（如 "--cl-bi"）。
 *
 * 优化重点（保持原样）：
 * 1. rAF 渲染合帧与脏值检测
 * 2. 预计算 Float64Array 时间戳，交互零对象分配
 * 3. 缓存 getBoundingClientRect，消除高频鼠标/触摸事件中的 Forced Reflow
 * 4. 涨/跌蜡烛分批合并 Path 绘制
 * 5. 自动清理全局事件监听与 ResizeObserver
 */
(function () {
  "use strict";

  var BAR_W_MIN = 0.4, BAR_W_MAX = 20, DEFAULT_BARS = 120;
  var RIGHT_GAP_RATIO = 0.035;
  var PAD = { l: 12, r: 58, t: 10, b: 24 };
  var FONT = '10px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
  var TAG_FONT = '9px -apple-system, "PingFang SC", sans-serif';
  // 指标注册表：唯一注册口。模块 = {id, name, build(seriesLevel) -> layers[]}。
  var INDICATORS = [];
  function registerIndicator(mod) {
    if (!mod || !mod.id || !mod.name || typeof mod.build !== "function") {
      throw new Error("[chart] 指标模块不合法：需要 {id, name, build}");
    }
    for (var i = 0; i < INDICATORS.length; i++) {
      if (INDICATORS[i].id === mod.id) {
        throw new Error("[chart] 指标 id 重复: " + mod.id);
      }
    }
    INDICATORS.push({ id: mod.id, name: mod.name, build: mod.build });
  }
  function listIndicators() {
    return INDICATORS.slice();
  }
  var DASHES = { solid: [], dotted: [2, 3], dashed: [4, 3] };

  // 颜色唯一 owner 是 style.css 的 :root 变量。Canvas 的 fillStyle 不认 var()，
  // 所以这里把变量解析成实际值——JS 里不再自己写死任何颜色。
  // 以前这里是 12 个字面量，和 CSS 里的同名变量各说各话：蜡烛的涨跌绿红
  // 与 --up / --down 根本不是同一个色，两处都"对"才是真的坏。
  var cssCache = {};
  function cssVar(name) {
    var v = cssCache[name];
    if (v) return v;
    v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    if (v) { cssCache[name] = v; return v; }
    // 变量不存在时不兜一个相近的颜色：兜了就看不出 CSS 坏了。
    // 也不缓存空值——CSS 可能刚加载好，下一次再取。
    console.warn("[theme] 缺少 CSS 变量 " + name);
    return "";
  }

  var tip = null;
  var tipVisible = false;
  var tipLastIdx = -1;
  var tipLastHost = null;

  function tooltip() {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "tip tip-kline";
      document.body.appendChild(tip);
    }
    return tip;
  }

  function hideTip() {
    if (!tipVisible) return;
    tipVisible = false;
    tipLastIdx = -1;
    tipLastHost = null;
    tooltip().classList.remove("on");
  }

  function fmt(v) {
    if (v === null || v === undefined) return "—";
    if (Math.abs(v) >= 1000) return v.toFixed(0);
    return v.toFixed(2);
  }

  function fmtPct(v) {
    if (v === null || v === undefined || isNaN(v)) return "—";
    var n = Number(v);
    return (n > 0 ? "+" : "") + n.toFixed(2) + "%";
  }

  function labelOf(ts, level, full) {
    if (!ts) return "";
    var day = full ? ts.slice(0, 10) : ts.slice(5, 10);
    return ["daily","weekly","monthly"].includes(level) ? day : day + " " + ts.slice(11, 16);
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function niceStep(rough) {
    if (!(rough > 0) || !isFinite(rough)) return 1;
    var exp = Math.floor(Math.log(rough) / Math.LN10);
    var mag = Math.pow(10, exp);
    var f = rough / mag;
    var nice = f <= 1 ? 1 : (f <= 2 ? 2 : (f <= 2.5 ? 2.5 : (f <= 5 ? 5 : 10)));
    return nice * mag;
  }

  function niceRange(lo, hi, targetTicks) {
    if (!isFinite(lo) || !isFinite(hi)) return { lo: 0, hi: 1, step: 0.25 };
    if (hi - lo < 1e-9) hi = lo + 1;
    var step = niceStep((hi - lo) / (targetTicks || 5));
    return {
      lo: Math.floor(lo / step) * step,
      hi: Math.ceil(hi / step) * step,
      step: step
    };
  }

  // 全局共享 ResizeObserver，减少多图实例开销
  var resizeCallbacks = typeof WeakMap !== "undefined" ? new WeakMap() : null;
  var sharedRO = (typeof ResizeObserver !== "undefined" && resizeCallbacks)
    ? new ResizeObserver(function (entries) {
        for (var i = 0; i < entries.length; i++) {
          var cb = resizeCallbacks.get(entries[i].target);
          if (cb) cb();
        }
      })
    : null;

  // ---- 联动总线：多个图共享一个时间窗口 ----
  function createLink() {
    return {
      centerTs: null,
      spanMs: null,
      crossTs: null,
      crossPrice: null,       // 十字横线对应的价格（不是某根 K 线的收盘价）
      userAdjusted: false,    // 用户是否手动缩放/平移过（切股票时决定是否复用窗口）
      listeners: [],
      notifyPending: false,
      onUpdate: function (fn) {
        this.listeners.push(fn);
      },
      offUpdate: function (fn) {
        var idx = this.listeners.indexOf(fn);
        if (idx >= 0) this.listeners.splice(idx, 1);
      },
      notify: function (except) {
        var self = this;
        if (this.notifyPending) return;
        this.notifyPending = true;
        requestAnimationFrame(function () {
          self.notifyPending = false;
          var list = self.listeners;
          for (var i = 0; i < list.length; i++) {
            if (list[i] !== except) list[i](self);
          }
        });
      }
    };
  }

  function render(box, opts) {
    if (typeof box._ladderCleanup === "function") {
      box._ladderCleanup();
      box._ladderCleanup = null;
    }

    box.textContent = "";
    var bars = opts.bars || [];
    var level = opts.level || "daily";
    var HEIGHT = opts.height || 0;
    var autoHeight = !opts.height;
    var minHeight = opts.minHeight || 240;
    var maxHeight = opts.maxHeight || 520;
    var heightRatio = opts.heightRatio || 0.55;
    var link = opts.link || createLink();
    // 通用图元列表（由各指标模块经 registerIndicator 产出），渲染器不认识指标名。
    var currentLayers = Array.isArray(opts.layers) ? opts.layers : [];

    if (!bars.length) {
      var empty = document.createElement("div");
      empty.className = "chart-empty";
      empty.textContent = "未接入（该周期没有数据）";
      box.appendChild(empty);
      return;
    }

    var canvas = document.createElement("canvas");
    canvas.className = "ladder-canvas";
    canvas.style.cursor = "crosshair";
    box.appendChild(canvas);

    var ctx = canvas.getContext("2d", { alpha: true });
    var dpr = Math.min(window.devicePixelRatio || 1, 2);

    // 预计算时间戳，避免渲染循环与高频交互重复计算
    var len = bars.length;
    var times = new Float64Array(len);
    for (var ti = 0; ti < len; ti++) {
      var parsed = Date.parse(bars[ti].ts);
      times[ti] = isNaN(parsed) ? 0 : parsed;
    }

    var W = 0;
    var start = Math.max(0, len - DEFAULT_BARS);
    var followLatest = true;
    var barW = 6;
    var userZoomed = false;
    var crossIdx = null;
    var crossY = null;              // 横线所在的画布 Y（鼠标实际高度）；联动图无本机鼠标时为 null
    var viewHi = 0, viewScaleY = 1; // 当前 paint 的价格映射，供鼠标事件把 Y 反算成价格
    var priceAnchor = null;         // 缩放锚点 { price, y }：光标下那根 K 线的价格停在 y 不动
    var drag = null;
    var pinch = null;
    var touchStart = null;
    var paintPending = false;
    var cachedLeft = 0;
    var cachedTop = 0;
    var rectDirty = true;

    function refreshRect() {
      var r = canvas.getBoundingClientRect();
      cachedLeft = r.left;
      cachedTop = r.top;
      rectDirty = false;
    }

    function localX(clientX) {
      if (rectDirty) refreshRect();
      return clientX - cachedLeft;
    }

    function localY(clientY) {
      if (rectDirty) refreshRect();
      return clientY - cachedTop;
    }

    function plotW() { return W - PAD.l - PAD.r; }
    function autoBarWidth() {
      // 短历史周期（如周线只有 66 根）不能按 120 根算宽度，
      // 否则 visibleSlots > len，start 被夹到 0，最新 Bar 跑到画面中间/左边。
      // opts.defaultBars 供离屏截图指定要展示的根数（如 200）。
      var target = Math.min(opts.defaultBars || DEFAULT_BARS, len);
      return Math.max(BAR_W_MIN, Math.min(BAR_W_MAX, plotW() / target));
    }
    function visibleSlots() {
      return Math.max(1, Math.floor(plotW() * (1 - RIGHT_GAP_RATIO) / barW));
    }
    function firstIndex() {
      return Math.max(0, Math.floor(start));
    }
    function clampStart(s) {
      return Math.max(0, Math.min(Math.max(0, len - visibleSlots()), s));
    }
    function xOf(i) {
      return PAD.l + (i - start) * barW + barW * 0.5;
    }
    function idxAt(px) {
      // start 现在可能是浮点（亚像素平移），但十字光标必须落在整数 bar 上。
      return Math.floor(start + (px - PAD.l) / barW);
    }

    function lowerBound(t) {
      var lo = 0, hi = len;
      while (lo < hi) {
        var mid = (lo + hi) >> 1;
        if (times[mid] < t) lo = mid + 1;
        else hi = mid;
      }
      return lo;
    }

    function nearestIndex(t) {
      var hi = lowerBound(t);
      if (hi <= 0) return 0;
      if (hi >= len) return len - 1;
      return (t - times[hi - 1] <= times[hi] - t) ? hi - 1 : hi;
    }

    function schedulePaint() {
      if (paintPending) return;
      paintPending = true;
      requestAnimationFrame(function () {
        paintPending = false;
        paint();
      });
    }

    // ---- 时间窗口 ⇄ 本地视图 ----
    function pushToLink() {
      var i0 = Math.floor(clampStart(start));
      var i1 = Math.min(len - 1, i0 + Math.max(1, visibleSlots()) - 1);
      var t0 = times[i0];
      var t1 = times[i1];
      if (!t0 || !t1) return;
      link.centerTs = (t0 + t1) * 0.5;
      link.spanMs = Math.max(60000, t1 - t0);
      link.notify(redrawFromLink);
    }

    function deriveFromLink() {
      if (link.centerTs == null || link.spanMs == null) return false;
      var half = link.spanMs * 0.5;
      var i0 = lowerBound(link.centerTs - half);
      if (i0 >= len) i0 = len - 1;
      var i1 = lowerBound(link.centerTs + half) - 1;
      if (i1 < 0) i1 = 0;
      var n = Math.max(1, i1 - i0 + 1);
      start = clampStart(i0);
      barW = Math.max(BAR_W_MIN, Math.min(BAR_W_MAX, plotW() * (1 - RIGHT_GAP_RATIO) / n));
      return true;
    }

    function redrawFromLink() {
      deriveFromLink();
      if (link.crossTs != null) {
        crossIdx = nearestIndex(link.crossTs);
      } else {
        crossIdx = null;
      }
      schedulePaint();
    }
    link.onUpdate(redrawFromLink);

    // ---- Y 轴：可见窗口的 bars + 所有图元的价格（对一切图层同一规则） ----
    function visibleLoHi(end) {
      var lo = Infinity, hi = -Infinity;
      var first = firstIndex();
      for (var i = first; i < end; i++) {
        var b = bars[i];
        if (b.l < lo) lo = b.l;
        if (b.h > hi) hi = b.h;
      }
      for (var li = 0; !opts.fitPrice && li < currentLayers.length; li++) {
        var L = currentLayers[li];
        if (!L) continue;
        if (L.kind === "line" && Array.isArray(L.points)) {
          for (var pi = 0; pi < L.points.length; pi++) {
            var pt = L.points[pi];
            if (!pt || pt.i < first || pt.i >= end) continue;
            if (pt.price < lo) lo = pt.price;
            if (pt.price > hi) hi = pt.price;
          }
        } else if (L.kind === "rect") {
          if (L.i1 >= first && L.i0 < end) {
            if (L.priceHigh < lo) lo = L.priceHigh;
            if (L.priceHigh > hi) hi = L.priceHigh;
            if (L.priceLow < lo) lo = L.priceLow;
            if (L.priceLow > hi) hi = L.priceLow;
          }
        } else if (L.kind === "marker") {
          if (L.i >= first && L.i < end) {
            if (L.price < lo) lo = L.price;
            if (L.price > hi) hi = L.price;
          }
        }
      }
      if (!isFinite(lo) || !isFinite(hi)) { lo = 0; hi = 1; }
      return { lo: lo, hi: hi };
    }

    function yRange(end) {
      var vis = visibleLoHi(end);
      var pad = (vis.hi - vis.lo) * 0.12 || 1;
      return niceRange(vis.lo - pad, vis.hi + pad, 5);
    }

    // ---- 通用图元绘制（line / rect / marker / tag）。坐标：i=bar 下标，price=价格 ----
    function drawStage(stage, r, scaleY, first, end) {
      function yOf(p) {
        return PAD.t + (r.hi - p) * scaleY;
      }
      function clipPlot() {
        ctx.save();
        ctx.beginPath();
        ctx.rect(PAD.l, PAD.t, plotW(), HEIGHT - PAD.t - PAD.b);
        ctx.clip();
      }
      // ---- 文字徽章避让：对所有带 text 的 marker 一视同仁（渲染器不认识具体指标）----
      // 按锚点在 K 线的位置分「上/下」两侧：笔顶/卖点排在该 K 线上方，笔底/买点排在下方，
      // 不压住 K 线和笔；同侧横向重叠的聚成一簇、竖向依次错开。箭头仍锚在价位，引线连回。
      var badgeOf = {};   // layer 下标 -> {x, y, w, h, fs, ax, ay, color, textColor, text}
      (function layoutBadges() {
        var items = [];
        for (var li = 0; li < currentLayers.length; li++) {
          var L = currentLayers[li];
          if (!L || (L.stage || "over") !== stage || L.kind !== "marker" || !L.text) continue;
          if (L.shape !== "arrowUp" && L.shape !== "arrowDown" && L.shape !== "balloon") continue;
          if (L.i < first || L.i >= end) continue;
          var fs = L.fontSize || 12;
          ctx.font = fs + 'px -apple-system, "PingFang SC", sans-serif';
          var w = Math.ceil(ctx.measureText(L.text).width) + 10;
          var h = fs + 6;
          var bar = bars[L.i];
          var my = yOf(L.price);
          var barHigh = yOf(bar ? bar.h : L.price);   // y 越小越靠上
          var barLow = yOf(bar ? bar.l : L.price);
          // 锚点靠近 K 线上沿 → 放上方；靠近下沿 → 放下方。
          var side = (my - barHigh) <= (barLow - my) ? "up" : "down";
          items.push({
            li: li, mx: xOf(L.i), my: my, side: side,
            barHigh: barHigh, barLow: barLow, w: w, h: h, fs: fs,
            color: L.color, textColor: L.textColor, text: L.text
          });
        }
        // 上、下两侧各自聚簇，彼此不混（否则一上一下会串成一簇）
        var GAP = 3;
        for (var s = 0; s < 2; s++) {
          var side = s === 0 ? "up" : "down";
          var sideItems = items.filter(function (x) { return x.side === side; });
          sideItems.sort(function (a, b) { return a.mx - b.mx; });
          var clusters = [];
          for (var k = 0; k < sideItems.length; k++) {
            var it = sideItems[k];
            var last = clusters[clusters.length - 1];
            if (last && it.mx - it.w * 0.5 < last.right + 4) {
              last.items.push(it);
              last.right = Math.max(last.right, it.mx + it.w * 0.5);
            } else {
              clusters.push({ items: [it], right: it.mx + it.w * 0.5 });
            }
          }
          for (var c = 0; c < clusters.length; c++) {
            var cl = clusters[c];
            var cx = 0, edge = side === "up" ? Infinity : -Infinity;
            for (var j = 0; j < cl.items.length; j++) {
              cx += cl.items[j].mx;
              edge = side === "up"
                ? Math.min(edge, cl.items[j].barHigh)
                : Math.max(edge, cl.items[j].barLow);
            }
            cx /= cl.items.length;
            var cursor = side === "up" ? edge - 6 : edge + 6;
            for (var j = 0; j < cl.items.length; j++) {
              var it2 = cl.items[j];
              var by = side === "up"
                ? Math.max(PAD.t + 2, cursor - it2.h)
                : Math.min(HEIGHT - PAD.b - it2.h - 2, cursor);
              badgeOf[it2.li] = {
                x: cx - it2.w * 0.5, y: by, w: it2.w, h: it2.h, fs: it2.fs,
                ax: it2.mx, ay: it2.my, color: it2.color,
                textColor: it2.textColor, text: it2.text
              };
              cursor = side === "up" ? by - GAP : by + it2.h + GAP;
            }
          }
        }
      })();
      for (var li = 0; li < currentLayers.length; li++) {
        var L = currentLayers[li];
        if (!L || (L.stage || "over") !== stage) continue;

        if (L.kind === "line" && Array.isArray(L.points)) {
          var lc = cssVar(L.color);
          if (!lc) continue;
          clipPlot();
          ctx.globalAlpha = (L.alpha === undefined || L.alpha === null) ? 1 : L.alpha;
          ctx.strokeStyle = lc;
          ctx.lineWidth = L.width || 1;
          ctx.setLineDash(DASHES[L.dash] || []);
          ctx.beginPath();
          var began = false;
          for (var pi = 0; pi < L.points.length; pi++) {
            var pt = L.points[pi];
            if (!pt) { began = false; continue; }
            var px = xOf(pt.i);
            var py = yOf(pt.price);
            if (!began) { ctx.moveTo(px, py); began = true; }
            else ctx.lineTo(px, py);
          }
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.restore();
        } else if (L.kind === "rect") {
          var rc = cssVar(L.color);
          if (!rc) continue;
          clipPlot();
          var rx0 = xOf(L.i0), rx1 = xOf(L.i1);
          var rx = Math.min(rx0, rx1);
          var rw = Math.max(1, Math.abs(rx1 - rx0));
          var ryh = yOf(L.priceHigh), ryl = yOf(L.priceLow);
          var ry = Math.min(ryh, ryl);
          var rh = Math.max(1, Math.abs(ryh - ryl));
          if (L.fillAlpha) {
            ctx.globalAlpha = L.fillAlpha;
            ctx.fillStyle = rc;
            ctx.fillRect(rx, ry, rw, rh);
            ctx.globalAlpha = 1;
          }
          if ((L.width || 1) > 0) {
            ctx.strokeStyle = rc;
            ctx.lineWidth = L.width || 1;
            ctx.setLineDash(DASHES[L.dash] || []);
            ctx.strokeRect(rx, ry, rw, rh);
            ctx.setLineDash([]);
          }
          ctx.restore();
        } else if (L.kind === "marker") {
          var mc = cssVar(L.color);
          if (!mc) continue;
          var mx = xOf(L.i);
          var my = yOf(L.price);
          var fs = L.fontSize || 12;
          var mFont = fs + 'px -apple-system, "PingFang SC", sans-serif';
          var mText = L.text || "";
          clipPlot();
          ctx.fillStyle = mc;
          if (L.shape === "circle") {
            // 分型点：实心圆点
            ctx.beginPath();
            ctx.arc(mx, my, 3.5, 0, Math.PI * 2);
            ctx.fill();
          } else if (L.shape === "arrowUp" || L.shape === "arrowDown") {
            // 箭头：尖端锚在 price 上，买入朝上、卖出朝下；文字由下方徽章层统一绘制。
            var s = Math.max(6, fs * 0.62);
            var up = L.shape === "arrowUp";
            ctx.beginPath();
            ctx.moveTo(mx, my);
            ctx.lineTo(mx - s * 0.62, my + (up ? s : -s));
            ctx.lineTo(mx + s * 0.62, my + (up ? s : -s));
            ctx.closePath();
            ctx.fill();
          }
          ctx.restore();
        } else if (L.kind === "tag") {
          var bg = cssVar(L.bgColor);
          if (!bg || L.i < 0 || L.i >= len) continue;
          var tb = bars[L.i];
          if (!tb) continue;
          var tW = L.width || 28, tH = L.height || 15, tR = L.radius || 5;
          var tcx = xOf(L.i);
          var ty;
          if (L.anchor === "above") ty = Math.max(yOf(tb.h) - tH - 5, PAD.t + 2);
          else ty = Math.min(yOf(tb.l) + 5, HEIGHT - PAD.b - tH - 2);
          ctx.fillStyle = bg;
          roundRect(ctx, tcx - tW * 0.5, ty, tW, tH, tR);
          ctx.fill();
          ctx.fillStyle = cssVar(L.textColor || "--white");
          ctx.font = TAG_FONT;
          ctx.textAlign = "center";
          ctx.fillText(L.text || "", tcx, ty + tH * 0.5 + 3.5);
        }
      }
      // ---- 文字徽章统一绘制：实心底色 + 语义字色 + 细引线连回锚点 ----
      // 放在所有图元之后，保证徽章清晰可读、不被蜡烛/线遮住。
      clipPlot();
      for (var bi in badgeOf) {
        var B = badgeOf[bi];
        var bgc = cssVar(B.color);
        if (!bgc) continue;
        // 引线：从锚点连到徽章靠近它的一边（上方簇接底边、下方簇接顶边）
        var attachY = B.y + B.h * 0.5 < B.ay ? B.y + B.h : B.y;
        ctx.strokeStyle = bgc;
        ctx.globalAlpha = 0.5;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(B.ax, B.ay);
        ctx.lineTo(B.x + B.w * 0.5, attachY);
        ctx.stroke();
        ctx.globalAlpha = 1;
        // 实心底 + 语义字色（不透明，避免浅底浅字糊在一起）
        ctx.fillStyle = bgc;
        roundRect(ctx, B.x, B.y, B.w, B.h, 3);
        ctx.fill();
        ctx.fillStyle = cssVar(B.textColor || "--ink");
        ctx.font = B.fs + 'px -apple-system, "PingFang SC", sans-serif';
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(B.text, B.x + B.w * 0.5, B.y + B.h * 0.5);
        ctx.textBaseline = "alphabetic";
      }
      ctx.restore();
    }

    function paint() {
      if (W <= 0) return;
      // 用户没碰过图之前，绘制时始终贴最新 Bar；联动不能改这个默认视角。
      if (followLatest) start = clampStart(len - visibleSlots());
      ctx.clearRect(0, 0, W, HEIGHT);

      var slots = visibleSlots();
      var first = firstIndex();
      var end = Math.min(len, Math.ceil(start + slots + 1));
      var plotH = HEIGHT - PAD.t - PAD.b;
      var r = yRange(end);
      if (priceAnchor) {
        // 锚点价格必须留在原屏幕高度：把自动算出的价格范围整体平移，跨度不变。
        var span = r.hi - r.lo;
        var anchoredHi = priceAnchor.price + (priceAnchor.y - PAD.t) * span / plotH;
        r = { lo: anchoredHi - span, hi: anchoredHi, step: r.step };
      }
      var spanY = r.hi - r.lo;
      var scaleY = plotH / spanY;
      var step = Math.max(1, Math.ceil(slots / 8));
      viewHi = r.hi;
      viewScaleY = scaleY;

      // 1. 背景网格：合并路径一次性 stroke
      ctx.font = FONT;
      ctx.fillStyle = cssVar("--faint");
      ctx.strokeStyle = cssVar("--grid");
      ctx.lineWidth = 1;
      ctx.textAlign = "left";

      ctx.beginPath();
      var firstTick = Math.ceil(r.lo / r.step) * r.step;
      var maxTick = r.hi + r.step * 0.001;
      for (var v = firstTick; v <= maxTick; v += r.step) {
        var yy = PAD.t + (r.hi - v) * scaleY;
        ctx.moveTo(PAD.l, yy);
        ctx.lineTo(W - PAD.r, yy);
        ctx.fillText(fmt(v), W - PAD.r + 7, yy + 3.5);
      }
      ctx.stroke();

      ctx.strokeStyle = cssVar("--grid-soft");
      ctx.beginPath();
      for (var gi = first; gi < end; gi += step) {
        var tx = xOf(gi);
        ctx.moveTo(tx, PAD.t);
        ctx.lineTo(tx, HEIGHT - PAD.b);
      }
      ctx.stroke();

      // 2. 底层图元（蜡烛之前）：各指标模块 stage="under" 的图层
      drawStage("under", r, scaleY, first, end);

      // 3. 蜡烛图：按涨/跌分两批合并 Path 绘制，大幅减少状态切换与 draw call
      var bodyW = Math.max(1, barW * 0.62);
      var halfBody = bodyW * 0.5;
      ctx.lineWidth = 1;

      for (var pass = 0; pass < 2; pass++) {
        var isUpPass = pass === 0;
        var candleColor = isUpPass ? cssVar("--up") : cssVar("--down");
        ctx.strokeStyle = candleColor;
        ctx.fillStyle = candleColor;
        ctx.beginPath();

        for (var ci = first; ci < end; ci++) {
          var b = bars[ci];
          if ((b.c >= b.o) !== isUpPass) continue;
          var cx = xOf(ci);
          var yh = PAD.t + (r.hi - b.h) * scaleY;
          var yl = PAD.t + (r.hi - b.l) * scaleY;
          ctx.moveTo(cx, yh);
          ctx.lineTo(cx, yl);

          var top = PAD.t + (r.hi - (b.c >= b.o ? b.c : b.o)) * scaleY;
          var bot = PAD.t + (r.hi - (b.c >= b.o ? b.o : b.c)) * scaleY;
          var hRect = bot - top;
          ctx.fillRect(cx - halfBody, top, bodyW, hRect > 1 ? hRect : 1);
        }
        ctx.stroke();
      }

      // 3.5 上层图元（蜡烛之后）：各指标模块 stage="over" 的图层
      drawStage("over", r, scaleY, first, end);

      // 3.6 成交量柱：仅 opts.showVolume（「复制截图」给外部 AI 用，页面主图不开）。
      // 坐标复用 xOf / bodyW，底部独立带、半透明按涨跌着色，不叠指标、不动价格映射。
      if (opts.showVolume) {
        var volH = Math.max(16, (HEIGHT - PAD.t - PAD.b) * 0.18);
        var volTop = HEIGHT - PAD.b - volH;
        var vmax = 0;
        for (var vi = first; vi < end; vi++) {
          var vv = bars[vi].v;
          if (vv != null && vv > vmax) vmax = vv;
        }
        if (vmax > 0) {
          ctx.save();
          ctx.globalAlpha = 0.28;
          for (var vi = first; vi < end; vi++) {
            var vb = bars[vi];
            if (vb.v == null) continue;
            ctx.fillStyle = cssVar(vb.c >= vb.o ? "--up" : "--down");
            var bh = (vb.v / vmax) * volH;
            ctx.fillRect(xOf(vi) - bodyW * 0.5, volTop + volH - bh, bodyW, bh);
          }
          ctx.restore();
        }
      }

      // 4. 时间轴文字：刻度 + 最新日期（固定显示在右下）
      // 先量「最新 …」的真实宽度算其左缘，刻度标签右缘落入则跳过，避免叠字。
      var lastBar = bars[len - 1];
      var lastX = xOf(len - 1);
      ctx.font = FONT;
      var latestText = "最新 " + labelOf(lastBar.ts, level, true);
      var latestRight = Math.min(W - PAD.r - 2, Math.max(PAD.l + 64, lastX + 12));
      var latestLeft = latestRight - ctx.measureText(latestText).width;
      ctx.fillStyle = cssVar("--faint");
      ctx.textAlign = "center";
      var previousRight = PAD.l;
      for (var xi = first; xi < end; xi += step) {
        var lblX = xOf(xi);
        var lbl = labelOf(bars[xi].ts, level, false);
        var lblW = ctx.measureText(lbl).width;
        if (lblX - lblW / 2 < previousRight + 6 || lblX + lblW / 2 > latestLeft - 8) continue;
        ctx.fillText(lbl, lblX, HEIGHT - 8);
        previousRight = lblX + lblW / 2;
      }
      ctx.fillStyle = cssVar("--blue");
      ctx.textAlign = "right";
      ctx.fillText(latestText, latestRight, HEIGHT - 8);

      // 5. 最新价标尺
      var lastY = PAD.t + (r.hi - lastBar.c) * scaleY;
      if (lastY >= PAD.t && lastY <= HEIGHT - PAD.b) {
        var lastColor = (lastBar.chg || 0) >= 0 ? cssVar("--up") : cssVar("--down");
        ctx.strokeStyle = lastColor;
        ctx.globalAlpha = 0.5;
        ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.moveTo(PAD.l, lastY);
        ctx.lineTo(W - PAD.r, lastY);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalAlpha = 1;

        var tagH = 28;
        var tagY = Math.max(PAD.t, Math.min(lastY - tagH * 0.5, HEIGHT - PAD.b - tagH));
        ctx.fillStyle = lastColor;
        roundRect(ctx, W - PAD.r + 2, tagY, PAD.r - 4, tagH, 3);
        ctx.fill();

        ctx.fillStyle = cssVar("--white");
        ctx.font = FONT;
        ctx.textAlign = "center";
        ctx.fillText(fmt(lastBar.c), W - PAD.r * 0.5, tagY + 11);
        ctx.fillText(fmtPct(lastBar.chg), W - PAD.r * 0.5, tagY + 23);
      }

      // 6. 十字线：竖线吸附 K 线（读时间），横线跟随鼠标所在高度（读价格）。
      //    正经软件就是这样：横线画在你指的那条价格线上，标签显示那条线的价格，
      //    不是那根 K 线的收盘价。联动图没有本机鼠标，用 link.crossPrice 反算回自己的 Y。
      if (crossIdx !== null && crossIdx >= start && crossIdx < end) {
        var cx2 = xOf(crossIdx);
        var cb = bars[crossIdx];
        var crossPx = (crossY !== null)
          ? crossY
          : (link.crossPrice != null && isFinite(link.crossPrice))
            ? PAD.t + (r.hi - link.crossPrice) * scaleY
            : PAD.t + (r.hi - cb.c) * scaleY;
        crossPx = Math.max(PAD.t, Math.min(crossPx, HEIGHT - PAD.b));
        var crossPrice = r.hi - (crossPx - PAD.t) / scaleY;

        ctx.strokeStyle = cssVar("--faint");
        ctx.setLineDash([3, 3]);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(cx2, PAD.t);
        ctx.lineTo(cx2, HEIGHT - PAD.b);
        ctx.moveTo(PAD.l, crossPx);
        ctx.lineTo(W - PAD.r, crossPx);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.fillStyle = cssVar("--muted");
        roundRect(ctx, W - PAD.r + 2, crossPx - 9, PAD.r - 4, 18, 3);
        ctx.fill();
        ctx.fillStyle = cssVar("--white");
        ctx.font = FONT;
        ctx.textAlign = "center";
        ctx.fillText(fmt(crossPrice), W - PAD.r * 0.5, crossPx + 3.5);

        var tl = labelOf(cb.ts, level, true);
        var tw2 = ctx.measureText(tl).width + 12;
        var txx = Math.max(PAD.l, Math.min(cx2, W - PAD.r - tw2));
        ctx.fillStyle = cssVar("--muted");
        roundRect(ctx, txx, HEIGHT - PAD.b + 1, tw2, 16, 3);
        ctx.fill();
        ctx.fillStyle = cssVar("--white");
        ctx.textAlign = "left";
        ctx.fillText(tl, txx + 6, HEIGHT - PAD.b + 12);
      }
    }

    function showTip(clientX, clientY, idx) {
      if (idx < 0 || idx >= len) {
        hideTip();
        return;
      }
      var t = tooltip();
      if (tipLastIdx !== idx || tipLastHost !== canvas) {
        var b = bars[idx];
        function tipCell(label, value, chgCls) {
          var c = document.createElement("span");
          c.className = "tip-cell" + (chgCls ? " " + chgCls : "");
          var k = document.createElement("span");
          k.className = "tip-k";
          k.textContent = label;
          var v = document.createElement("span");
          v.className = "tip-v";
          v.textContent = value;
          c.appendChild(k);
          c.appendChild(v);
          return c;
        }
        t.textContent = "";
        var headRow = document.createElement("div");
        headRow.className = "tip-row tip-head";
        headRow.appendChild(tipCell(
          labelOf(b.ts, level, true) + (level === "daily" ? " 16:00" : ""), ""));
        var chg = (b.chg || 0) >= 0 ? "up" : "down";
        headRow.appendChild(tipCell("涨跌幅", fmtPct(b.chg), chg));
        t.appendChild(headRow);

        var valsRow = document.createElement("div");
        valsRow.className = "tip-row tip-vals";
        valsRow.appendChild(tipCell("开", fmt(b.o)));
        valsRow.appendChild(tipCell("高", fmt(b.h)));
        valsRow.appendChild(tipCell("低", fmt(b.l)));
        valsRow.appendChild(tipCell("收", fmt(b.c)));
        t.appendChild(valsRow);
        tipLastIdx = idx;
        tipLastHost = canvas;
      }
      if (!tipVisible) {
        tipVisible = true;
        t.classList.add("on");
      }
      // 固定在图表面板顶栏（周期名与蓝梯之间），不跟随鼠标——
      // 跟着鼠标移到右边会挡住价格轴。鼠标移走时 hideTip 会隐藏。
      var panel = canvas.closest ? canvas.closest(".chart-panel") : null;
      var head = panel ? panel.querySelector(".panel-head") : null;
      if (head) {
        var hr = head.getBoundingClientRect();
        var tw = t.offsetWidth || 120;
        var left = Math.max(8, Math.min(hr.left + (hr.width - tw) / 2,
                                        window.innerWidth - tw - 8));
        t.style.left = Math.round(left) + "px";
        t.style.top = Math.round(Math.max(8, hr.top - 4)) + "px";
      } else {
        // 没有 panel-head 的宿主（别的调用方）：退回跟随鼠标，避免浮窗乱跑。
        var tw2 = t.offsetWidth || 120;
        var left2 = clientX + 14;
        if (left2 + tw2 > window.innerWidth - 8) left2 = clientX - tw2 - 14;
        t.style.left = left2 + "px";
        t.style.top = Math.max(8, clientY - 20) + "px";
      }
    }

    // ---- 交互 ----
    // 平移按像素连续（不再量化到整根），缩放保持锚点下那根 bar 不动。
    function panByPx(dx) {
      var next = clampStart(start + dx / barW);
      if (Math.abs(next - start) < 1e-6) return;
      start = next;
      link.userAdjusted = true;
      schedulePaint();
      pushToLink();
    }

    function zoomAt(px, factor, py) {
      var next = Math.max(BAR_W_MIN, Math.min(BAR_W_MAX, barW * factor));
      if (Math.abs(next - barW) < 1e-6) return;
      // 锚点是十字竖线指的那根 bar（整数下标）：缩放前后它的中心都在原位。
      var anchorX = xOf(idxAt(px));
      var frac = (anchorX - PAD.l) / barW;
      var target = start + frac * (1 - barW / next);
      // clampStart 的上限由 barW 决定：必须先换宽度再夹，否则放大时用旧上限把 start 夹得太靠左，
      // 光标下那根 K 线会被推出画面右边界。
      barW = next;
      start = clampStart(target);
      // 光标横线对应的价格也钉在原来的高度，X/Y 都以光标下的 K 线为中心。
      priceAnchor = { price: viewHi - (py - PAD.t) / viewScaleY, y: py };
      userZoomed = true;
      followLatest = false;
      link.userAdjusted = true;
      schedulePaint();
      pushToLink();
    }

    // 双击回到最新：宽度回自动、贴最新 Bar，联动的其它周期也一起回最新。
    function onDoubleClick() {
      userZoomed = false;
      priceAnchor = null;
      followLatest = true;
      link.userAdjusted = false;
      barW = autoBarWidth();
      start = clampStart(len - visibleSlots());
      schedulePaint();
      pushToLink();
    }

    function onMouseEnter() {
      refreshRect();
    }

    function onMouseMove(ev) {
      var px = localX(ev.clientX);
      if (drag) {
        var nextStart = clampStart(drag.start + (drag.px - px) / barW);
        if (Math.abs(nextStart - start) > 1e-6) {
          start = nextStart;
          link.userAdjusted = true;
          schedulePaint();
          pushToLink();
        }
        return;
      }

      var nextIdx = idxAt(px);
      var nextY = localY(ev.clientY);
      // 鼠标在同一根 K 线内上下移动，idx 不变但横线高度变了，也要重绘。
      if (nextIdx !== crossIdx || Math.abs(nextY - (crossY === null ? -1 : crossY)) > 0.5) {
        crossIdx = nextIdx;
        crossY = nextY;
        if (crossIdx >= 0 && crossIdx < len) {
          link.crossTs = times[crossIdx];
        } else {
          link.crossTs = null;
        }
        // 用当前价格映射把鼠标高度反算成价格，供联动的其它周期画同一条价格线。
        link.crossPrice = viewHi - (crossY - PAD.t) / viewScaleY;
        link.notify(redrawFromLink);
        schedulePaint();
      }
      showTip(ev.clientX, ev.clientY, crossIdx);
    }

    function onMouseDown(ev) {
      refreshRect();
      followLatest = false;
      drag = { px: localX(ev.clientX), start: start };
      canvas.style.cursor = "grabbing";
    }

    function onMouseUp() {
      if (drag) {
        drag = null;
        canvas.style.cursor = "crosshair";
      }
    }

    function onMouseLeave() {
      if (!drag) {
        if (crossIdx !== null) {
          crossIdx = null;
          crossY = null;
          link.crossTs = null;
          link.crossPrice = null;
          link.notify(redrawFromLink);
          schedulePaint();
        }
        hideTip();
      }
    }

    function onWheel(ev) {
      ev.preventDefault();
      var px = localX(ev.clientX);
      var py = localY(ev.clientY);

      // 滚轮 / 触控板捏合统一缩放；平移只走拖拽，不再由 wheel 承担。
      // line/page 模式的滚轮先换算成像素。
      var dy = ev.deltaY;
      if (ev.deltaMode === 1) dy *= 16;
      else if (ev.deltaMode === 2) dy *= plotW();
      dy = Math.max(-80, Math.min(80, dy));
      zoomAt(px, Math.exp(-dy * 0.0025), py);
    }

    function dist(t) {
      var dx = t[0].clientX - t[1].clientX;
      var dy = t[0].clientY - t[1].clientY;
      return Math.sqrt(dx * dx + dy * dy) || 1;
    }

    function onTouchStart(ev) {
      refreshRect();
      followLatest = false;
      if (ev.touches.length === 1) {
        touchStart = { px: localX(ev.touches[0].clientX), start: start };
      } else if (ev.touches.length === 2) {
        // 记下捏合开始时手指中心对应的那根 bar，缩放后它必须还在中心。
        var cx = (ev.touches[0].clientX + ev.touches[1].clientX) * 0.5;
        pinch = {
          d: dist(ev.touches),
          w: barW,
          frac: (localX(cx) - PAD.l) / barW,
          start: start
        };
        touchStart = null;
      }
    }

    function onTouchMove(ev) {
      if (ev.touches.length === 2 && pinch) {
        ev.preventDefault();
        var nextW = Math.max(BAR_W_MIN, Math.min(BAR_W_MAX,
          pinch.w * dist(ev.touches) / pinch.d));
        if (Math.abs(nextW - barW) > 1e-4) {
          // 手指中心那根 bar 的位置不变：start + frac 在缩放前后相等。
          var nextStart = clampStart(pinch.start + pinch.frac * (1 - pinch.w / nextW));
          barW = nextW;
          start = nextStart;
          userZoomed = true;
          followLatest = false;
          link.userAdjusted = true;
          schedulePaint();
          pushToLink();
        }
      } else if (ev.touches.length === 1 && touchStart) {
        var px = localX(ev.touches[0].clientX);
        var nextS = clampStart(touchStart.start + (touchStart.px - px) / barW);
        if (Math.abs(nextS - start) > 1e-6) {
          start = nextS;
          link.userAdjusted = true;
          schedulePaint();
          pushToLink();
        }
      }
    }

    function onTouchEnd(ev) {
      if (!ev.touches || ev.touches.length < 2) pinch = null;
      if (!ev.touches || ev.touches.length === 0) touchStart = null;
    }

    function onWindowScrollOrResize() {
      rectDirty = true;
    }

    canvas.addEventListener("mouseenter", onMouseEnter);
    canvas.addEventListener("mousemove", onMouseMove);
    canvas.addEventListener("mousedown", onMouseDown);
    canvas.addEventListener("dblclick", onDoubleClick);
    document.addEventListener("mouseup", onMouseUp);
    canvas.addEventListener("mouseleave", onMouseLeave);
    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.addEventListener("touchstart", onTouchStart, { passive: true });
    canvas.addEventListener("touchmove", onTouchMove, { passive: false });
    canvas.addEventListener("touchend", onTouchEnd, { passive: true });
    window.addEventListener("scroll", onWindowScrollOrResize, { passive: true });

    function resize() {
      var nextW = Math.max(240, box.clientWidth);
      var desiredHeight = opts.fitViewport
        ? window.innerHeight - Math.max(box.getBoundingClientRect().top, 100) - 24
        : Math.round(nextW * heightRatio);
      var nextH = autoHeight
        ? Math.max(minHeight, Math.min(maxHeight, desiredHeight))
        : HEIGHT;
      if (nextW === W && nextH === HEIGHT &&
          canvas.width === Math.round(nextW * dpr) &&
          canvas.height === Math.round(nextH * dpr)) {
        rectDirty = true;
        return;
      }
      W = nextW;
      HEIGHT = nextH;
      priceAnchor = null;
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(HEIGHT * dpr);
      canvas.style.width = W + "px";
      canvas.style.height = HEIGHT + "px";
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      rectDirty = true;

      if (!userZoomed && link.centerTs == null) barW = autoBarWidth();
      start = clampStart(start);
      schedulePaint();

      if (link.centerTs == null) pushToLink();
      else redrawFromLink();
    }

    if (sharedRO && resizeCallbacks) {
      resizeCallbacks.set(box, resize);
      sharedRO.observe(box);
    } else {
      window.addEventListener("resize", resize);
    }

    // 注册清理函数，防止切换视图/周期后泄漏全局监听器和闭包包体
    box._ladderCleanup = function () {
      link.offUpdate(redrawFromLink);
      document.removeEventListener("mouseup", onMouseUp);
      window.removeEventListener("scroll", onWindowScrollOrResize);
      if (sharedRO && resizeCallbacks) {
        sharedRO.unobserve(box);
        resizeCallbacks.delete(box);
      } else {
        window.removeEventListener("resize", resize);
      }
      hideTip();
    };

    resize();
    // 指标开关切换用：换图元不销毁实例，缩放窗口 / link 联动状态保留。
    // canvas / paintNow 供离屏纯 K 线截图（复制截图按钮）用，不改业务语义。
    return {
      setLayers: function (next) {
        currentLayers = Array.isArray(next) ? next : [];
        schedulePaint();
      },
      canvas: canvas,
      paintNow: function () {
        paintPending = false;
        paint();
      }
    };
  }

  // 切页/切视图时由 app.js 调一次，把浮窗无条件收掉。
  //
  // 为什么需要它：`hideTip()` 第一行是 `if (!tipVisible) return`——浮窗一旦
  // 因为某些路径（面板被替换、宿主节点已脱离文档）没走到 onMouseLeave，
  // 标志位就停在 true。此时各图表的 `_ladderCleanup()` 里那句 hideTip()
  // 会被这个早退挡掉，浮窗就留在页面上跟着走。
  // 这里不看标志位，直接清：浮窗是全局单例挂 body 上的，它不属于任何一屏。
  function resetTip() {
    tipVisible = false;
    tipLastIdx = -1;
    tipLastHost = null;
    if (tip) tip.classList.remove("on");
  }

  window.LadderChart = {
    render: render,
    createLink: createLink,
    resetTip: resetTip,
    registerIndicator: registerIndicator,
    listIndicators: listIndicators
  };
})();
