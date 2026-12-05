/* 自绘 SVG 蜡烛图。不引图表库。
 *
 * 为什么自绘（Plan4 §六）：阶段 5 的每日快照要求"单文件、CSS/JS 全内联、< 2MB"。
 * 用了库，那时要么内联 300KB，要么重写一套；自绘一次，两处复用。
 *
 * 硬约束（PRD 3.2.2）：
 * - 蜡烛，不是收盘价折线（折线抹掉插针，而插针是判假突破的依据）
 * - 时间轴各自独立，一律美东
 * - 无数据写"未接入"，不画空坐标系
 * - CD 标记挂在该根 K 线的收盘时刻上
 */
(function () {
  "use strict";

  var NS = "http://www.w3.org/2000/svg";
  var BAR_W = 7;        // 每根占的横向像素（含间隙）
  var HEIGHT = 340;

  function el(name, attrs) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) {
      if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    }
    return n;
  }

  function text(x, y, str, anchor, size, fill) {
    var t = el("text", {
      x: x, y: y, "text-anchor": anchor || "middle",
      "font-size": size || 10, fill: fill || "#9ca3af"
    });
    t.textContent = str;
    return t;
  }

  function fmt(v) {
    if (v === null || v === undefined) return "—";
    if (Math.abs(v) >= 1000) return v.toFixed(0);
    if (Math.abs(v) >= 10) return v.toFixed(2);
    return v.toFixed(2);
  }

  function labelOf(ts, level) {
    if (!ts) return "";
    var day = ts.slice(5, 10);
    if (level === "daily") return day;
    return day + " " + ts.slice(11, 16);
  }

  function pathOf(arr, x, y) {
    var d = "";
    for (var i = 0; i < arr.length; i++) {
      if (arr[i] === null || arr[i] === undefined) continue;
      d += (d ? "L" : "M") + x(i).toFixed(1) + " " + y(arr[i]).toFixed(1);
    }
    return d;
  }

  var tip = null;
  function tooltip() {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "tip";
      document.body.appendChild(tip);
    }
    return tip;
  }

  function render(box, opts) {
    box.textContent = "";
    var bars = opts.bars || [];
    var level = opts.level || "daily";

    if (!bars.length) {
      var empty = document.createElement("div");
      empty.className = "chart-empty";
      empty.textContent = "未接入（该周期没有数据）";
      box.appendChild(empty);
      return;
    }

    var padL = 54, padR = 14, padT = 14, padB = 26;
    var W = Math.max(padL + padR + bars.length * BAR_W, 320);
    var plotW = W - padL - padR;
    var plotH = HEIGHT - padT - padB;

    var lo = Infinity, hi = -Infinity;
    bars.forEach(function (b) {
      lo = Math.min(lo, b.l); hi = Math.max(hi, b.h);
    });
    [opts.blueUpper, opts.blueLower, opts.yellowUpper, opts.yellowLower].forEach(function (arr) {
      if (!arr) return;
      arr.forEach(function (v) { if (v !== null && v !== undefined) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
    });
    if (!isFinite(lo) || !isFinite(hi)) lo = 0, hi = 1;
    var pad = (hi - lo) * 0.06 || 1;
    lo -= pad; hi += pad;

    function x(i) { return padL + i * BAR_W + BAR_W / 2; }
    function y(v) { return padT + (hi - v) / (hi - lo) * plotH; }

    var svg = el("svg", { width: W, height: HEIGHT, viewBox: "0 0 " + W + " " + HEIGHT });
    var g = el("g", {});
    svg.appendChild(g);

    // 横向网格 + 价格刻度
    for (var k = 0; k <= 4; k++) {
      var v = lo + (hi - lo) * k / 4;
      var yy = y(v);
      g.appendChild(el("line", { x1: padL, x2: W - padR, y1: yy, y2: yy, stroke: "#f1f2f4" }));
      g.appendChild(text(padL - 6, yy + 3.5, fmt(v), "end", 10, "#9ca3af"));
    }

    // 黄梯（在下，视觉上像背景）
    g.appendChild(el("path", { d: pathOf(opts.yellowUpper || [], x, y), fill: "none", stroke: "#ca8a04", "stroke-width": 1.1, opacity: 0.75 }));
    g.appendChild(el("path", { d: pathOf(opts.yellowLower || [], x, y), fill: "none", stroke: "#ca8a04", "stroke-width": 1.1, opacity: 0.45 }));

    // 蜡烛
    bars.forEach(function (b, i) {
      var up = b.c >= b.o;
      var color = up ? "#16a34a" : "#dc2626";
      var cx = x(i);
      g.appendChild(el("line", { x1: cx, x2: cx, y1: y(b.h), y2: y(b.l), stroke: color, "stroke-width": 1 }));
      var top = y(Math.max(b.o, b.c));
      var bot = y(Math.min(b.o, b.c));
      g.appendChild(el("rect", {
        x: cx - 2.5, y: top, width: 5,
        height: Math.max(1, bot - top), fill: color
      }));
    });

    // 蓝梯（在上，压住蜡烛）
    g.appendChild(el("path", { d: pathOf(opts.blueUpper || [], x, y), fill: "none", stroke: "#2563eb", "stroke-width": 1.4 }));
    g.appendChild(el("path", { d: pathOf(opts.blueLower || [], x, y), fill: "none", stroke: "#2563eb", "stroke-width": 1.1, opacity: 0.65 }));

    // CD 标记：挂在该根 K 线的收盘时刻
    function marks(list, dir) {
      if (!list || !list.length) return;
      var set = {};
      list.forEach(function (t) { set[t] = true; });
      bars.forEach(function (b, i) {
        if (!set[b.ts]) return;
        var cx = x(i);
        if (dir === "buy") {
          var yy = Math.min(y(b.l) + 10, padT + plotH - 2);
          g.appendChild(el("path", { d: "M" + cx + " " + yy + " l4.5 6.5 l-9 0 z", fill: "#2563eb" }));
        } else {
          var yt = Math.max(y(b.h) - 10, padT + 2);
          g.appendChild(el("path", { d: "M" + cx + " " + yt + " l4.5 -6.5 l-9 0 z", fill: "#ca8a04" }));
        }
      });
    }
    marks(opts.cdBuy, "buy");
    marks(opts.cdSell, "sell");

    // 时间轴
    var step = Math.max(1, Math.ceil(bars.length / 12));
    for (var i = 0; i < bars.length; i += step) {
      g.appendChild(text(x(i), HEIGHT - 8, labelOf(bars[i].ts, level), "middle", 10, "#9ca3af"));
    }

    // 十字线
    var cross = el("g", { opacity: 0 });
    var vline = el("line", { y1: padT, y2: padT + plotH, stroke: "#94a3b8", "stroke-dasharray": "3 3" });
    var hline = el("line", { x1: padL, x2: W - padR, stroke: "#94a3b8", "stroke-dasharray": "3 3" });
    cross.appendChild(vline);
    cross.appendChild(hline);
    svg.appendChild(cross);

    function hide() {
      cross.setAttribute("opacity", 0);
      tooltip().classList.remove("on");
    }

    function showAt(clientX, clientY) {
      var rect = svg.getBoundingClientRect();
      var px = clientX - rect.left;
      var idx = Math.round((px - padL - BAR_W / 2) / BAR_W);
      if (idx < 0 || idx >= bars.length) { hide(); return; }

      var b = bars[idx];
      var cx = x(idx);
      vline.setAttribute("x1", cx); vline.setAttribute("x2", cx);
      hline.setAttribute("y1", y(b.c)); hline.setAttribute("y2", y(b.c));
      cross.setAttribute("opacity", 1);

      var t = tooltip();
      var lines = [
        labelOf(b.ts, level) + (level === "daily" ? " 16:00 ET" : " ET"),
        "开 " + fmt(b.o) + "　高 " + fmt(b.h),
        "低 " + fmt(b.l) + "　收 " + fmt(b.c)
      ];
      var bu = opts.blueUpper && opts.blueUpper[idx];
      var bl = opts.blueLower && opts.blueLower[idx];
      if (bu !== null && bu !== undefined) lines.push("蓝梯 " + fmt(bl) + " ~ " + fmt(bu));
      t.textContent = lines.join("\n");
      t.style.whiteSpace = "pre";
      t.classList.add("on");
      var tw = t.offsetWidth || 120;
      var left = clientX + 14;
      if (left + tw > window.innerWidth - 8) left = clientX - tw - 14;
      t.style.left = left + "px";
      t.style.top = Math.max(8, clientY - 20) + "px";
    }

    svg.addEventListener("mousemove", function (ev) {
      showAt(ev.clientX, ev.clientY);
    });
    svg.addEventListener("mouseleave", hide);

    // 触屏：单指出十字线 + 横滑，双指缩放（PRD 3.4）
    var hideTimer = null;
    var pinch = null;
    var scale = 1;
    var MIN_SCALE = 1, MAX_SCALE = 3;

    // 滚动的不是内层 div，是外层 .chart-box（它有 overflow-x）。
    // 设在内层等于没设——746 根的图会停在最左边，也就是三年前。
    var scroller = box.closest(".chart-box") || box.parentNode || box;

    function dist(t) {
      var dx = t[0].clientX - t[1].clientX;
      var dy = t[0].clientY - t[1].clientY;
      return Math.sqrt(dx * dx + dy * dy) || 1;
    }

    /** 缩放 = 改 svg 的 CSS 宽度。SVG 有 viewBox，是矢量，放大不糊。
     *  anchor 是手指中心相对可视区的 x，缩放后要让它留在原地。 */
    function applyScale(next, anchor) {
      next = Math.min(MAX_SCALE, Math.max(MIN_SCALE, next));
      if (Math.abs(next - scale) < 0.002) return;
      var ratio = next / scale;
      scale = next;
      svg.style.width = (W * scale) + "px";
      scroller.scrollLeft = (scroller.scrollLeft + anchor) * ratio - anchor;
    }

    function onTouch(ev) {
      if (!ev.touches || ev.touches.length !== 1) return;
      var t0 = ev.touches[0];
      if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
      showAt(t0.clientX, t0.clientY);
    }

    svg.addEventListener("touchstart", function (ev) {
      if (ev.touches.length === 2) {
        pinch = { d: dist(ev.touches), s: scale };
        hide();
        return;
      }
      onTouch(ev);
    }, { passive: true });

    svg.addEventListener("touchmove", function (ev) {
      if (ev.touches.length === 2 && pinch) {
        ev.preventDefault();                     // 双指时别让浏览器缩放整页
        var rect = scroller.getBoundingClientRect();
        var center = (ev.touches[0].clientX + ev.touches[1].clientX) / 2 - rect.left;
        applyScale(pinch.s * (dist(ev.touches) / pinch.d), center);
        return;
      }
      if (ev.touches.length === 1) onTouch(ev);   // 单指：十字线跟随，同时允许横滑
    }, { passive: false });

    svg.addEventListener("touchend", function (ev) {
      if (!ev.touches || ev.touches.length < 2) pinch = null;
      hideTimer = setTimeout(hide, 3000);         // 留 3 秒够看，再自动收
    }, { passive: true });

    box.appendChild(svg);
    scroller.scrollLeft = scroller.scrollWidth;
  }

  window.LadderChart = { render: render };
})();
