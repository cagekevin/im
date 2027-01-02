/* K 线底层由 TradingView Lightweight Charts 渲染。
 * 指标模块只输出图元；本文件是图表子系统的唯一 owner：图元接入、周期联动、
 * 实例注册表与 mount/update/destroy 生命周期都只在这里。
 */
(function () {
  "use strict";
  const indicators = [];
  const colors = new Map();
  const missingColors = new Set();
  // 图表实例唯一注册表：box 元素 → handle。页面只经 mount/update/destroy 操作实例。
  const mounts = new Map();
  function color(name) {
    if (!name) return "";
    if (!colors.has(name)) {
      const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      if (!value) {
        if (!missingColors.has(name)) {
          missingColors.add(name);
          console.warn("[chart] 缺少颜色变量", name);
        }
        return "";
      }
      colors.set(name, value);
    }
    return colors.get(name);
  }
  function registerIndicator(mod) {
    if (!mod || !mod.id || !mod.name || typeof mod.build !== "function") {
      throw new Error("[chart] 指标模块缺少 id/name/build");
    }
    if (indicators.some(item => item.id === mod.id)) {
      throw new Error("[chart] 指标 id 重复：" + mod.id);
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
  // 布局尺寸唯一 owner：调用方只传 multi 布尔，不再重抄数字。
  // 高度都按视口剩余高度算：单图占满；多周期 2×2 网格按「网格顶到视口底」对半分两行（填满）。
  const layouts = {
    single: { minHeight: 250, maxHeight: 1000 },
    multi: { rows: 2, minHeight: 190, maxHeight: 1000 }
  };

  // 系列扩展只绘制指标图元。蜡烛、价格轴、时间轴和交互由图表库负责。
  class Overlay {
    constructor(stage, getBars, getLayers) {
      this.stage = stage;
      this.getBars = getBars;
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
      const bars = this.getBars();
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
            const stroke = color(layer.color);
            if (!stroke) continue;
            ctx.save();
            ctx.strokeStyle = stroke;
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
            const stroke = color(layer.color);
            const fill = layer.fillColor ? color(layer.fillColor) : stroke;
            if (!stroke || !fill) continue;
            const x0 = x(layer.i0), x1 = x(layer.i1), y0 = y(layer.priceHigh), y1 = y(layer.priceLow);
            if ([x0, x1, y0, y1].some(v => v == null)) continue;
            const left = Math.min(x0, x1), top = Math.min(y0, y1);
            const w = Math.max(1, Math.abs(x1 - x0)), h = Math.max(1, Math.abs(y1 - y0));
            ctx.save();
            ctx.fillStyle = fill;
            ctx.globalAlpha = layer.fillAlpha || 0;
            ctx.fillRect(left, top, w, h);
            ctx.globalAlpha = 1;
            ctx.strokeStyle = stroke;
            ctx.lineWidth = layer.width || 1;
            ctx.setLineDash(dashes[layer.dash] || []);
            ctx.strokeRect(left, top, w, h);
            ctx.restore();
          } else if ((layer.kind === "marker" || layer.kind === "tag") &&
                     layer.i >= Math.floor(range.from) && layer.i <= Math.ceil(range.to)) {
            const bar = bars[layer.i], px = x(layer.i);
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
            } else {
              const fs = layer.fontSize || 12;
              if (layer.shape === "arrowUp" || layer.shape === "arrowDown") {
                const s = Math.max(6, fs * 0.62);
                const dir = layer.shape === "arrowUp" ? 1 : -1;
                ctx.beginPath(); ctx.moveTo(px, py);
                ctx.lineTo(px - s * 0.62, py + dir * s);
                ctx.lineTo(px + s * 0.62, py + dir * s);
                ctx.closePath(); ctx.fill();
              }
              if (layer.text) {
                ctx.font = fs + 'px -apple-system, "PingFang SC", sans-serif';
                const high = y(bar.h), low = y(bar.l);
                const above = Math.abs(py - high) <= Math.abs(py - low);
                badges.push({ px, py, fs, above, edge: above ? high : low,
                  w: ctx.measureText(layer.text).width + 10, h: fs + 6,
                  text: layer.text, fill, ink: color(layer.textColor || "--ink") });
              }
            }
            ctx.restore();
          }
        }
        // 标签按碰撞逐个平移，并用引线指回真实锚点。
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

  function renderEmpty(box) {
    const empty = document.createElement("div");
    empty.className = "chart-empty";
    empty.textContent = "未接入（该周期没有数据）";
    box.appendChild(empty);
  }

  // 周期时间格式与通用图表配置只在这里维护；页面挂载与离屏截图共用同一套配色/刻度。
  function levelFormat(level, byTime) {
    const intraday = !["daily", "weekly", "monthly"].includes(level);
    const label = t => {
      const ts = byTime.get(t)?.ts;
      return ts ? ts.slice(0, 10) + (intraday ? " " + ts.slice(11, 16) : "") : "";
    };
    const tickTypes = LightweightCharts.TickMarkType;
    const tickLabel = (t, type) => {
      const ts = byTime.get(t)?.ts;
      if (!ts) return null;
      if (type === tickTypes.Year) return ts.slice(0, 4);
      if (type === tickTypes.Month) return ts.slice(0, 7);
      if (type === tickTypes.DayOfMonth) return ts.slice(5, 10);
      if (type === tickTypes.Time) return ts.slice(11, 16);
      if (type === tickTypes.TimeWithSeconds) return ts.slice(11, 19);
      return label(t) || null;
    };
    return { intraday, label, tickLabel };
  }

  function chartBaseOptions(level, byTime, size) {
    const { intraday, label, tickLabel } = levelFormat(level, byTime);
    return {
      ...(size ? { width: size.width, height: size.height } : {}),
      layout: { background: { type: "solid", color: color("--surface") },
        textColor: color("--muted"), fontSize: 12, attributionLogo: false },
      grid: { vertLines: { color: color("--line-soft") }, horzLines: { color: color("--line-soft") } },
      rightPriceScale: { borderColor: color("--line"), scaleMargins: { top: 0.12, bottom: 0.12 } },
      timeScale: { borderColor: color("--line"), timeVisible: intraday, secondsVisible: false,
        rightOffset: 4, tickMarkFormatter: (t, type) => tickLabel(t, type) },
      localization: { timeFormatter: t => label(t) || "" },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
      handleScroll: true, handleScale: true
    };
  }

  function mount(box, opts) {
    if (mounts.has(box)) destroy(box);
    box.textContent = "";
    const initialBars = opts.bars || [];
    if (!initialBars.length) {
      renderEmpty(box);
      return null;
    }
    let bars = initialBars;
    let times = bars.map(b => Date.parse(b.ts) / 1000);
    if (times.some((t, i) => !Number.isFinite(t) || (i && t <= times[i - 1]))) {
      throw new Error("K 线时间无效或未严格递增");
    }
    let byTime = new Map(times.map((t, i) => [t, bars[i]]));
    let chart = null;
    try {
      if (typeof LightweightCharts === "undefined") throw new Error("图表引擎未加载");
      const level = opts.level || "daily";
      const host = document.createElement("div");
      box.appendChild(host);
      chart = LightweightCharts.createChart(host, chartBaseOptions(level, byTime));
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
      const fmtPrice = v => v == null || !Number.isFinite(Number(v)) ? "—" : Number(v).toFixed(2);
      function showBar(bar) {
        readout.hidden = !bar;
        if (!bar) return;
        readout.textContent = "开 " + fmtPrice(bar.o) + "  高 " + fmtPrice(bar.h) +
          "  低 " + fmtPrice(bar.l) + "  收 " + fmtPrice(bar.c);
      }
      let layers = opts.layers || [];
      const under = new Overlay("under", () => bars, () => layers);
      const over = new Overlay("over", () => bars, () => layers);
      series.attachPrimitive(under);
      series.attachPrimitive(over);
      // 副图：指标模块给出的 pane 规格（柱 + 线）挂主图下方独立 pane（LWC 原生 addPane），
      // 同一张图共用时间轴、缩放与十字光标；开关只增删 pane，不另建图表实例。
      const paneViews = new Map();
      function syncPaneData(view) {
        const spec = view.spec;
        if (view.hist) {
          const vals = (spec.hist && spec.hist.values) || [];
          view.hist.setData(times.map((t, i) => {
            const v = vals[i];
            if (!Number.isFinite(v)) return null;
            return { time: t, value: v,
              color: color(v >= 0 ? spec.hist.upColor : spec.hist.downColor) };
          }).filter(Boolean));
        }
        (spec.lines || []).forEach((line, k) => {
          const vals = line.values || [];
          view.lines[k]?.setData(times.map((t, i) =>
            Number.isFinite(vals[i]) ? { time: t, value: vals[i] } : null).filter(Boolean));
          const markers = (line.markers || []).map(marker => {
            const i = typeof marker === "number" ? marker : marker && marker.i;
            if (!Number.isInteger(i) || i < 0 || i >= times.length) return null;
            return {
              time: times[i],
              position: "inBar",
              color: color((marker && marker.color) || line.color || "--blue"),
              shape: "circle"
            };
          }).filter(Boolean);
          view.markerApis[k]?.setMarkers(markers);
        });
      }
      function createPaneView(spec) {
        const pane = chart.addPane();
        const index = pane.paneIndex();
        const view = { spec, pane, hist: null, lines: [], markerApis: [] };
        if (spec.hist) {
          view.hist = chart.addSeries(LightweightCharts.HistogramSeries, {
            lastValueVisible: false, priceLineVisible: false,
            priceFormat: { type: "price", precision: 3, minMove: 0.001 }
          }, index);
          view.hist.createPriceLine({ price: 0, color: color("--line"), lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Dotted, axisLabelVisible: false });
        }
        (spec.lines || []).forEach((line, k) => {
          const lineOptions = {
            color: color(line.color), lineWidth: line.width || 1,
            lastValueVisible: false, priceLineVisible: false,
            crosshairMarkerVisible: false
          };
          // 副图线可选按当前可见区间自动缩放（上下各留 6% 边距），
          // 避免新增副图时价格刻度仍按全历史定范围、上下出现大块空白。
          if (line.fitVisible) {
            lineOptions.autoscaleInfoProvider = original => {
              const range = scale?.getVisibleLogicalRange?.();
              const vals = ((view.spec.lines || [])[k] || {}).values || [];
              if (!range || !times.length) return original();
              const from = Math.max(0, Math.ceil(range.from));
              const to = Math.min(times.length - 1, Math.floor(range.to));
              let min = Infinity, max = -Infinity;
              for (let i = from; i <= to; i++) {
                const v = vals[i];
                if (Number.isFinite(v)) { if (v < min) min = v; if (v > max) max = v; }
              }
              if (!Number.isFinite(min) || !Number.isFinite(max)) return original();
              const pad = (max - min) * 0.06 || 0.01;
              return { priceRange: { minValue: min - pad, maxValue: max + pad } };
            };
          }
          const lineSeries = chart.addSeries(LightweightCharts.LineSeries, lineOptions, index);
          view.lines.push(lineSeries);
          view.markerApis.push(
            typeof LightweightCharts.createSeriesMarkers === "function"
              ? LightweightCharts.createSeriesMarkers(lineSeries, [])
              : null
          );
        });
        chart.panes()[0].setStretchFactor(3);
        pane.setStretchFactor(1);
        return view;
      }
      function destroyPaneView(view) {
        for (const s of [...view.lines, ...(view.hist ? [view.hist] : [])]) {
          try { chart.removeSeries(s); } catch (_) { /* 副图已随实例销毁 */ }
        }
        if (chart.panes().length > 1) {
          try { chart.removePane(view.pane); } catch (_) { /* 空副图已被自动移除 */ }
        }
      }
      function setPanes(next) {
        const specs = Array.isArray(next) ? next.filter(Boolean) : [];
        const wanted = new Set(specs.map(s => s.id));
        for (const [id, view] of [...paneViews]) {
          if (wanted.has(id)) continue;
          destroyPaneView(view);
          paneViews.delete(id);
        }
        let added = false;
        for (const spec of specs) {
          const view = paneViews.get(spec.id);
          if (view) view.spec = spec;
          else { paneViews.set(spec.id, createPaneView(spec)); added = true; }
        }
        for (const view of paneViews.values()) syncPaneData(view);
        if (added) {
          const range = scale?.getVisibleLogicalRange?.();
          if (range) program(() => scale.setVisibleLogicalRange(range));
        }
      }
      const scale = chart.timeScale();
      const link = opts.link || createLink();
      // 程序性改范围（接收联动、初值、resize、setData 复位）打标记：LWC 在下一帧 rAF 落地并同步回调
      // rangeChanged；同一帧里 resize 与设范围可能各触发一条通知，所以标记不被通知消费，
      // 由挂在 LWC 之后的那一帧兜底 rAF 统一清除（范围没变不回调时也会走到）。
      let remote = false, remoteFrame = 0;
      function program(fn) {
        remote = true;
        fn();
        if (remoteFrame) cancelAnimationFrame(remoteFrame);
        remoteFrame = requestAnimationFrame(() => { remoteFrame = 0; remote = false; });
      }
      function receive(kind, value) {
        if (kind === "range" && value) {
          if (!times.length) return;
          const last = times.length - 1;
          const from = Math.max(0, Math.min(last, indexAt(times, value.from)));
          const to = Math.max(from + 1, Math.min(last + 4, indexAt(times, value.to)));
          program(() => scale.setVisibleLogicalRange({ from, to }));
        } else if (kind === "cross") {
          if (value == null || !times.length) { chart.clearCrosshairPosition(); showBar(null); }
          else {
            const i = Math.max(0, Math.min(times.length - 1, Math.round(indexAt(times, value.time))));
            chart.setCrosshairPosition(value.price ?? bars[i].c, times[i], series);
            showBar(bars[i]);
          }
        }
      }
      const unsubscribe = link.subscribe(receive);
      if (link.range) receive("range", link.range);
      else {
        const initial = { from: Math.max(0, times.length - 120), to: times.length + 3 };
        program(() => scale.setVisibleLogicalRange(initial));
        link.range = { from: timeAt(times, initial.from), to: timeAt(times, initial.to) };
      }
      function rangeChanged(range) {
        if (!range || remote || !times.length) return;
        link.publish("range", { from: timeAt(times, range.from), to: timeAt(times, range.to) }, receive);
      }
      let lastBar = null, lastCrossTime, lastCrossPrice;
      function crossMoved(param) {
        if (!param.point || !times.length) return;
        const bar = byTime.get(param.time) || null;
        if (bar !== lastBar) { lastBar = bar; showBar(bar); }
        const time = typeof param.time === "number" ? param.time : null;
        // 光标落在副图 pane 时没有主图价格，只联动时间（联动图收到 null 用该根收盘价定位）。
        const price = (param.paneIndex ?? 0) === 0 ? series.coordinateToPrice(param.point.y) : null;
        if (time === lastCrossTime && price === lastCrossPrice) return;
        lastCrossTime = time; lastCrossPrice = price;
        link.publish("cross", time == null ? null : { time, price }, receive);
      }
      function leave() {
        lastBar = null; lastCrossTime = lastCrossPrice = undefined;
        showBar(null);
        link.publish("cross", null, receive);
      }
      scale.subscribeVisibleLogicalRangeChange(rangeChanged);
      chart.subscribeCrosshairMove(crossMoved);
      host.addEventListener("pointerleave", leave);
      let multi = !!opts.multi;
      let width = 0, height = 0;
      function resize() {
        const spec = layouts[multi ? "multi" : "single"];
        const nextWidth = Math.max(1, box.clientWidth);
        const grid = box.closest(".chart-grid");
        const panel = box.closest(".chart-panel");
        const chrome = panel ? Math.max(0, panel.offsetHeight - panel.clientHeight) : 0;
        let desired;
        if (multi) {
          const css = grid ? getComputedStyle(grid) : null;
          const gap = css ? parseFloat(css.rowGap) || 0 : 0;
          const pad = css ? (parseFloat(css.paddingTop) || 0) + (parseFloat(css.paddingBottom) || 0) : 0;
          if (grid && grid.clientHeight) {
            desired = (grid.clientHeight - pad - gap * (spec.rows - 1)) / spec.rows - chrome;
          } else {
            const top = (grid || box).getBoundingClientRect().top;
            desired = (window.innerHeight - Math.max(top, 100) - 24 - pad - gap * (spec.rows - 1)) / spec.rows;
          }
        } else if (grid && grid.clientHeight) {
          desired = grid.clientHeight - chrome;
        } else {
          desired = window.innerHeight - Math.max(box.getBoundingClientRect().top, 100) - 24;
        }
        const nextHeight = Math.max(spec.minHeight, Math.min(spec.maxHeight, Math.round(desired)));
        if (nextWidth === width && nextHeight === height) return;
        width = nextWidth; height = nextHeight;
        host.style.height = height + "px";
        program(() => chart.resize(width, height));
      }
      const observer = new ResizeObserver(resize);
      observer.observe(box);
      window.addEventListener("resize", resize);
      resize();
      setPanes(opts.panes || []);
      let destroyed = false;
      function destroyInstance() {
        if (destroyed) return;
        destroyed = true;
        unsubscribe();
        observer.disconnect();
        window.removeEventListener("resize", resize);
        host.removeEventListener("pointerleave", leave);
        if (remoteFrame) cancelAnimationFrame(remoteFrame);
        paneViews.clear();
        chart.remove();
        mounts.delete(box);
        if (box.firstChild === host) box.textContent = "";
      }
      function setData(nextBars) {
        if (destroyed) return;
        const next = nextBars || [];
        if (!next.length) {
          bars = [];
          times = [];
          byTime = new Map();
          series.setData([]);
          lastBar = null; lastCrossTime = lastCrossPrice = undefined;
          showBar(null);
          chart.clearCrosshairPosition();
          under.update?.();
          over.update?.();
          for (const view of paneViews.values()) syncPaneData(view);
          return;
        }
        const nextTimes = next.map(b => Date.parse(b.ts) / 1000);
        if (nextTimes.some((t, i) => !Number.isFinite(t) || (i && t <= nextTimes[i - 1]))) {
          throw new Error("K 线时间无效或未严格递增");
        }
        const prevVisible = times.length ? scale.getVisibleLogicalRange() : null;
        bars = next;
        times = nextTimes;
        byTime = new Map(times.map((t, i) => [t, bars[i]]));
        series.setData(bars.map((b, i) => ({ time: times[i], open: b.o, high: b.h, low: b.l, close: b.c })));
        lastBar = null; lastCrossTime = lastCrossPrice = undefined;
        showBar(null);
        if (prevVisible) {
          const last = times.length - 1;
          const from = Math.max(0, Math.min(last, prevVisible.from));
          const to = Math.max(from + 1, Math.min(last + 4, prevVisible.to));
          // setData 后等图表库完成本帧重绘再恢复用户视口，避免被自动回最新 K 线覆盖。
          if (remoteFrame) cancelAnimationFrame(remoteFrame);
          remote = true;
          remoteFrame = requestAnimationFrame(() => {
            remoteFrame = 0;
            if (destroyed) return;
            program(() => scale.setVisibleLogicalRange({ from, to }));
          });
        } else if (link.range) {
          receive("range", link.range);
        } else {
          const initial = { from: Math.max(0, times.length - 120), to: times.length + 3 };
          program(() => scale.setVisibleLogicalRange(initial));
          link.range = { from: timeAt(times, initial.from), to: timeAt(times, initial.to) };
        }
        under.update?.();
        over.update?.();
        for (const view of paneViews.values()) syncPaneData(view);
        if (link.cross) receive("cross", link.cross);
        else chart.clearCrosshairPosition();
      }
      const priceLines = new Map();
      function setPriceLines(next) {
        const ids = new Set(next.map(item=>item.id));
        for (const [id, line] of priceLines) {
          if(!ids.has(id)){series.removePriceLine(line);priceLines.delete(id);}
        }
        for (const item of next) {
          const options={price:item.price,title:item.title,color:color(item.color),
                         axisLabelTextColor:color("--surface"),
                         lineWidth:item.lineWidth??1,lineStyle:item.lineStyle??2,axisLabelVisible:true};
          const line=priceLines.get(item.id);
          if(line)line.applyOptions(options);
          else priceLines.set(item.id,series.createPriceLine(options));
        }
      }
      setPriceLines(opts.priceLines||[]);
      const handle = {
        setPriceLines,
        setData,
        setLayout(next) { multi = !!next; resize(); },
        setLayers(next) {
          layers = Array.isArray(next) ? next : [];
          under.update?.();
          over.update?.();
        },
        setPanes,
        destroy: destroyInstance
      };
      mounts.set(box, handle);
      return handle;
    } catch (error) {
      if (chart) {
        try { chart.remove(); } catch (_) { /* 初始化失败时清理半成品 */ }
      }
      box.textContent = "";
      throw error;
    }
  }

  // 离屏纯 K 线截图：只渲染蜡烛与坐标轴，不叠页面指标、不读页面实例状态。
  function screenshot(opts) {
    const bars = opts.bars || [];
    if (!bars.length || typeof LightweightCharts === "undefined") return null;
    const level = opts.level || "daily";
    const width = Math.max(1, Math.round(opts.width || 1000));
    const height = Math.max(1, Math.round(opts.height || 260));
    const times = bars.map(b => Date.parse(b.ts) / 1000);
    if (times.some((t, i) => !Number.isFinite(t) || (i && t <= times[i - 1]))) return null;
    const byTime = new Map(times.map((t, i) => [t, bars[i]]));
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;left:-99999px;top:0;width:" + width +
      "px;height:" + height + "px;pointer-events:none;";
    document.body.appendChild(host);
    let chart = null;
    try {
      chart = LightweightCharts.createChart(host, {
        ...chartBaseOptions(level, byTime, { width, height }),
        handleScroll: false, handleScale: false
      });
      const series = chart.addSeries(LightweightCharts.CandlestickSeries, {
        upColor: color("--up"), downColor: color("--down"),
        wickUpColor: color("--up"), wickDownColor: color("--down"),
        borderVisible: false
      });
      series.setData(bars.map((b, i) => ({ time: times[i], open: b.o, high: b.h, low: b.l, close: b.c })));
      chart.timeScale().fitContent();
      return chart.takeScreenshot();
    } catch (_) {
      return null;
    } finally {
      if (chart) {
        try { chart.remove(); } catch (_) { /* 离屏清理失败不影响返回截图 */ }
      }
      host.remove();
    }
  }

  function destroy(box) {
    const handle = mounts.get(box);
    if (handle) handle.destroy();
  }

  function destroyAll() {
    for (const handle of [...mounts.values()]) handle.destroy();
  }

  // 数据刷新入口：已有实例只换数据/图层/布局，保留 link 的缩放范围与十字光标。
  function update(box, opts) {
    const existing = mounts.get(box);
    const nextBars = opts.bars || [];
    if (!existing) return mount(box, opts);
    if (!nextBars.length) {
      destroy(box);
      box.textContent = "";
      renderEmpty(box);
      return null;
    }
    existing.setData(nextBars);
    existing.setLayers(opts.layers || []);
    existing.setPriceLines(opts.priceLines || []);
    existing.setPanes(opts.panes || []);
    existing.setLayout(!!opts.multi);
    return existing;
  }

  window.LadderChart = {
    mount, update, destroy, destroyAll, createLink, screenshot, registerIndicator,
    listIndicators: () => indicators.slice()
  };
})();
