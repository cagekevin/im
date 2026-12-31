/* K 线底层由 TradingView Lightweight Charts 渲染。
 * 指标模块只输出图元；本文件负责将图元接入图表、周期联动与生命周期。
 */
(function () {
  "use strict";
  const indicators = [];
  const colors = new Map();
  function color(name) {
    if (!name) return "";
    if (!colors.has(name)) {
      const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      if (!value) console.warn("[chart] 缺少颜色变量", name);
      colors.set(name, value);
    }
    return colors.get(name);
  }
  function registerIndicator(mod) {
    if (!mod || !mod.id || !mod.name || typeof mod.build !== "function" ||
        indicators.some(item => item.id === mod.id)) {
      throw new Error("[chart] 指标注册无效");
    }
    indicators.push(mod);
  }
  function createLink() {
    const listeners = new Set();
    return {
      range: null,
      cross: null,
      subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
      publish(kind, value, source) {
        this[kind] = value;
        for (const fn of listeners) if (fn !== source) fn(kind, value);
      }
    };
  }
  // 以真实时间联动不同周期。逻辑坐标可越过首尾，保留右侧空白。
  function timeAt(times, index) {
    if (times.length === 1) return times[0] + index * 86400;
    const left = Math.max(0, Math.min(times.length - 2, Math.floor(index)));
    return times[left] + (index - left) * (times[left + 1] - times[left]);
  }
  function indexAt(times, time) {
    if (times.length === 1) return (time - times[0]) / 86400;
    let lo = 0, hi = times.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (times[mid] <= time) lo = mid;
      else hi = mid;
    }
    return lo + (time - times[lo]) / (times[hi] - times[lo]);
  }
  function roundRect(ctx, x, y, w, h, radius) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, radius);
    ctx.fill();
  }
  const dashes = { solid: [], dotted: [2, 3], dashed: [4, 3] };

  // 系列扩展只绘制指标图元。蜡烛、价格轴、时间轴和交互由图表库负责。
  class Overlay {
    constructor(stage, bars, getLayers) {
      this.stage = stage;
      this.bars = bars;
      this.getLayers = getLayers;
      const renderer = { draw: target => this.draw(target) };
      this.views = [{ zOrder: () => stage === "under" ? "bottom" : "top", renderer: () => renderer }];
    }
    attached({ chart, series, requestUpdate }) {
      this.chart = chart;
      this.series = series;
      this.update = requestUpdate;
    }
    detached() { this.chart = this.series = this.update = null; }
    paneViews() { return this.views; }
    draw(target) {
      if (!this.chart || !this.series) return;
      const scale = this.chart.timeScale();
      const range = scale.getVisibleLogicalRange();
      if (!range) return;
      const x = i => scale.logicalToCoordinate(i);
      const y = p => p == null ? null : this.series.priceToCoordinate(p);
      target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
        const badges = [];
        ctx.save();
        ctx.beginPath();
        ctx.rect(0, 0, mediaSize.width, mediaSize.height);
        ctx.clip();
        for (const layer of this.getLayers()) {
          if ((layer.stage || "over") !== this.stage) continue;
          if (layer.kind === "line" && Array.isArray(layer.points)) {
            ctx.save();
            ctx.strokeStyle = color(layer.color);
            ctx.globalAlpha = layer.alpha ?? 1;
            ctx.lineWidth = layer.width || 1;
            ctx.setLineDash(dashes[layer.dash] || []);
            ctx.beginPath();
            let drawing = false;
            for (const point of layer.points) {
              const px = point && x(point.i), py = point && y(point.price);
              if (px == null || py == null) { drawing = false; continue; }
              if (drawing) ctx.lineTo(px, py);
              else { ctx.moveTo(px, py); drawing = true; }
            }
            ctx.stroke();
            ctx.restore();
          } else if (layer.kind === "rect") {
            const x0 = x(layer.i0), x1 = x(layer.i1), y0 = y(layer.priceHigh), y1 = y(layer.priceLow);
            if ([x0, x1, y0, y1].some(v => v == null)) continue;
            const left = Math.min(x0, x1), top = Math.min(y0, y1);
            const w = Math.max(1, Math.abs(x1 - x0)), h = Math.max(1, Math.abs(y1 - y0));
            ctx.save();
            ctx.fillStyle = ctx.strokeStyle = color(layer.color);
            ctx.globalAlpha = layer.fillAlpha || 0;
            ctx.fillRect(left, top, w, h);
            ctx.globalAlpha = 1;
            ctx.lineWidth = layer.width || 1;
            ctx.setLineDash(dashes[layer.dash] || []);
            ctx.strokeRect(left, top, w, h);
            ctx.restore();
          } else if ((layer.kind === "marker" || layer.kind === "tag") &&
                     layer.i >= Math.floor(range.from) && layer.i <= Math.ceil(range.to)) {
            const bar = this.bars[layer.i], px = x(layer.i);
            if (!bar || px == null) continue;
            const py = y(layer.price ?? (layer.anchor === "above" ? bar.h : bar.l));
            if (py == null) continue;
            const fill = color(layer.color || layer.bgColor);
            if (!fill) continue;
            ctx.save();
            ctx.fillStyle = fill;
            if (layer.shape === "circle") {
              ctx.beginPath(); ctx.arc(px, py, 3.5, 0, Math.PI * 2); ctx.fill();
            } else if (layer.kind === "tag") {
              const h = layer.height || 15, w = layer.width || 28;
              const top = layer.anchor === "above" ? y(bar.h) - h - 5 : y(bar.l) + 5;
              roundRect(ctx, px - w / 2, top, w, h, layer.radius || 5);
              ctx.fillStyle = color(layer.textColor || "--white");
              ctx.font = '10px -apple-system, "PingFang SC", sans-serif';
              ctx.textAlign = "center"; ctx.textBaseline = "middle";
              ctx.fillText(layer.text || "", px, top + h / 2);
            } else if (layer.text) {
              const fs = layer.fontSize || 12;
              ctx.font = fs + 'px -apple-system, "PingFang SC", sans-serif';
              const high = y(bar.h), low = y(bar.l);
              const above = Math.abs(py - high) <= Math.abs(py - low);
              badges.push({ px, py, fs, above, edge: above ? high : low,
                w: ctx.measureText(layer.text).width + 10, h: fs + 6,
                text: layer.text, fill, ink: color(layer.textColor || "--ink") });
              if (layer.shape === "arrowUp" || layer.shape === "arrowDown") {
                const dir = layer.shape === "arrowUp" ? 1 : -1;
                ctx.beginPath(); ctx.moveTo(px, py);
                ctx.lineTo(px - 4, py + dir * 7); ctx.lineTo(px + 4, py + dir * 7);
                ctx.closePath(); ctx.fill();
              }
            }
            ctx.restore();
          }
        }
        // 同侧标签错开，并用引线指回真实锚点。
        const placed = [];
        for (const b of badges.sort((a, c) => a.px - c.px)) {
          const left = Math.max(0, Math.min(mediaSize.width - b.w, b.px - b.w / 2));
          let top = b.above ? b.edge - b.h - 6 : b.edge + 6;
          const step = b.above ? -1 : 1;
          while (placed.some(p => left < p.left + p.w + 3 && left + b.w + 3 > p.left &&
                   top < p.top + p.h + 3 && top + b.h + 3 > p.top)) {
            top += step * (b.h + 3);
            if (top < 0 || top + b.h > mediaSize.height) break;
          }
          top = Math.max(0, Math.min(mediaSize.height - b.h, top));
          placed.push({ left, top, w: b.w, h: b.h });
          ctx.save();
          ctx.strokeStyle = b.fill; ctx.globalAlpha = 0.55;
          ctx.beginPath(); ctx.moveTo(b.px, b.py);
          ctx.lineTo(left + b.w / 2, b.above ? top + b.h : top); ctx.stroke();
          ctx.globalAlpha = 1; ctx.fillStyle = b.fill;
          roundRect(ctx, left, top, b.w, b.h, 3);
          ctx.fillStyle = b.ink; ctx.font = b.fs + 'px -apple-system, "PingFang SC", sans-serif';
          ctx.textAlign = "center"; ctx.textBaseline = "middle";
          ctx.fillText(b.text, left + b.w / 2, top + b.h / 2);
          ctx.restore();
        }
        ctx.restore();
      });
    }
  }

  function render(box, opts) {
    box._ladderCleanup?.();
    box.textContent = "";
    const bars = opts.bars || [];
    if (!bars.length) {
      const empty = document.createElement("div");
      empty.className = "chart-empty";
      empty.textContent = "未接入（该周期没有数据）";
      box.appendChild(empty);
      return;
    }
    const times = bars.map(b => Date.parse(b.ts) / 1000);
    if (times.some((t, i) => !Number.isFinite(t) || (i && t <= times[i - 1]))) {
      throw new Error("K 线时间无效或未严格递增");
    }
    const byTime = new Map(times.map((t, i) => [t, bars[i]]));
    const intraday = !["daily", "weekly", "monthly"].includes(opts.level);
    const label = t => {
      const ts = byTime.get(t)?.ts;
      return ts ? ts.slice(0, 10) + (intraday ? " " + ts.slice(11, 16) : "") : "";
    };
    const host = document.createElement("div");
    box.appendChild(host);
    const chart = LightweightCharts.createChart(host, {
      layout: { background: { type: "solid", color: color("--surface") },
        textColor: color("--muted"), fontSize: 12, attributionLogo: false },
      grid: { vertLines: { color: color("--line-soft") }, horzLines: { color: color("--line-soft") } },
      rightPriceScale: { borderColor: color("--line"), scaleMargins: { top: 0.12, bottom: 0.12 } },
      timeScale: { borderColor: color("--line"), timeVisible: intraday, secondsVisible: false,
        rightOffset: 4, tickMarkFormatter: t => {
          const text = label(t);
          return text ? (intraday ? text.slice(5) : text.slice(5)) : null;
        } },
      localization: { timeFormatter: t => label(t) || "" },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
      handleScroll: true, handleScale: true
    });
    const series = chart.addSeries(LightweightCharts.CandlestickSeries, {
      upColor: color("--up"), downColor: color("--down"),
      wickUpColor: color("--up"), wickDownColor: color("--down"),
      borderVisible: false
    });
    series.setData(bars.map((b, i) => ({ time: times[i], open: b.o, high: b.h, low: b.l, close: b.c })));
    const readout = document.createElement("div");
    readout.className = "chart-hover-info";
    readout.hidden = true;
    host.appendChild(readout);
    host.className = "chart-engine";
    function showBar(bar) {
      readout.hidden = !bar;
      if (!bar) return;
      readout.textContent = bar.ts.slice(0, 16).replace("T", " ") +
        "  开 " + bar.o.toFixed(2) + "  高 " + bar.h.toFixed(2) +
        "  低 " + bar.l.toFixed(2) + "  收 " + bar.c.toFixed(2);
    }
    let layers = opts.layers || [];
    const under = new Overlay("under", bars, () => layers);
    const over = new Overlay("over", bars, () => layers);
    series.attachPrimitive(under);
    series.attachPrimitive(over);
    const scale = chart.timeScale();
    const link = opts.link || createLink();
    let applying = false, interacting = false, wheelTimer;
    function receive(kind, value) {
      applying = true;
      try {
        if (kind === "range" && value) {
          const last = times.length - 1;
          const from = Math.max(0, Math.min(last, indexAt(times, value.from)));
          const to = Math.max(from + 1, Math.min(last + 4, indexAt(times, value.to)));
          scale.setVisibleLogicalRange({ from, to });
        } else if (kind === "cross") {
          if (value == null) { chart.clearCrosshairPosition(); showBar(null); }
          else {
            const i = Math.max(0, Math.min(times.length - 1, Math.round(indexAt(times, value))));
            chart.setCrosshairPosition(bars[i].c, times[i], series);
            showBar(bars[i]);
          }
        }
      } finally { applying = false; }
    }
    const unsubscribe = link.subscribe(receive);
    if (link.range) receive("range", link.range);
    else {
      const initial = { from: Math.max(0, times.length - 120), to: times.length + 3 };
      scale.setVisibleLogicalRange(initial);
      link.range = { from: timeAt(times, initial.from), to: timeAt(times, initial.to) };
    }
    function rangeChanged(range) {
      if (applying || !interacting || !range) return;
      link.publish("range", { from: timeAt(times, range.from), to: timeAt(times, range.to) }, receive);
    }
    function crossMoved(param) {
      if (applying || !param.point) return;
      showBar(byTime.get(param.time));
      link.publish("cross", typeof param.time === "number" ? param.time : null, receive);
    }
    function startInteraction() { interacting = true; }
    function endInteraction() { interacting = false; }
    function wheelInteraction() {
      interacting = true;
      clearTimeout(wheelTimer);
      wheelTimer = setTimeout(endInteraction, 300);
    }
    function leave() { showBar(null); link.publish("cross", null, receive); }
    scale.subscribeVisibleLogicalRangeChange(rangeChanged);
    chart.subscribeCrosshairMove(crossMoved);
    host.addEventListener("pointerdown", startInteraction);
    window.addEventListener("pointerup", endInteraction);
    host.addEventListener("wheel", wheelInteraction, { passive: true });
    host.addEventListener("pointerleave", leave);
    function resize() {
      const width = Math.max(1, box.clientWidth);
      const desired = opts.fitViewport
        ? window.innerHeight - Math.max(box.getBoundingClientRect().top, 100) - 24
        : Math.round(width * (opts.heightRatio || 0.55));
      const height = opts.height || Math.max(opts.minHeight || 240, Math.min(opts.maxHeight || 520, desired));
      host.style.height = height + "px";
      chart.resize(width, height);
    }
    const observer = new ResizeObserver(resize);
    observer.observe(box);
    window.addEventListener("resize", resize);
    resize();
    box._ladderCleanup = () => {
      unsubscribe();
      clearTimeout(wheelTimer);
      observer.disconnect();
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointerup", endInteraction);
      chart.remove();
      box._ladderCleanup = null;
    };
    return {
      setLayout(multi) {
        opts.fitViewport = !multi;
        opts.minHeight = multi ? 190 : 250;
        opts.maxHeight = multi ? 350 : 1000;
        opts.heightRatio = multi ? .35 : .65;
        resize();
      },
      setLayers(next) {
        layers = Array.isArray(next) ? next : [];
        under.update?.();
        over.update?.();
      },
      takeScreenshot() { return chart.takeScreenshot(true, false); }
    };
  }

  window.LadderChart = {
    render, createLink, registerIndicator,
    listIndicators: () => indicators.slice(),
    resetTip() {}
  };
})();
