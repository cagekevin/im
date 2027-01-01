"use strict";
// 大盘页底部「市场广度」区块：比例条 + 指标卡 + 4%+ 涨跌家数与 SPY 叠加图。
// 数据来自 read_model.terminal_page("market").breadth 快照投影，不读原始 K 线、不请求外部接口。
import { esc, symbolLabel } from "./ui.js";

const RANGE_KEYS = ["1M", "3M"];
const RANGE_LABELS = { "1M": "近1月", "3M": "近3月" };
let selectedRange = "1M";
let chartObserver = null;

const CONTEXT_METRICS = [
  { key: "t2108_pct", label: "40日线之上", countField: "t2108_count", eligibleField: "t2108_eligible_count",
    info: "站上 40 日均线的有效样本占比。" },
  { key: "above_sma20_pct", label: "20日线之上", countField: "above_sma20_count", eligibleField: "sma20_eligible_count",
    info: "站上 20 日均线的有效样本占比。" },
  { key: "above_sma50_pct", label: "50日线之上", countField: "above_sma50_count", eligibleField: "sma50_eligible_count",
    info: "站上 50 日均线的有效样本占比。" },
  { key: "above_sma200_pct", label: "200日线之上", countField: "above_sma200_count", eligibleField: "sma200_eligible_count",
    info: "站上 200 日均线的有效样本占比。" },
  { key: "down_20pct_from_high_pct", label: "距高点超20%", countField: "down_20pct_from_high_count",
    eligibleField: "off_high_eligible_count", info: "较 52 周高点回撤至少 20% 的有效样本占比。" },
  { key: "atr_10x_extension_count", label: "10倍真实波幅", eligibleField: "atr_extension_eligible_count",
    info: "高于 20 日均线至少 10 倍 14 日平均真实波幅的股票家数。" },
  { key: "broad_universe_count", label: "全市场样本",
    info: "全市场样本股票总数。" },
];

const HEALTH_DEFS = [
  { leftKey: "advancing_count", rightKey: "declining_count", neutralKey: "unchanged_count",
    eligibleKey: "advance_decline_eligible_count", mode: "advance",
    leftLabel: "上涨", rightLabel: "下跌",
    leftInfo: "收盘价高于上一交易日收盘价的有效样本。",
    rightInfo: "收盘价低于上一交易日收盘价的有效样本。" },
  { leftKey: "new_high_52week_count", rightKey: "new_low_52week_count", neutralKey: null,
    eligibleKey: "high_low_52week_eligible_count", mode: "highlow",
    leftLabel: "52周新高", rightLabel: "52周新低",
    leftInfo: "最高价高于此前 251 个交易日所有最高价的有效样本。",
    rightInfo: "最低价低于此前 251 个交易日所有最低价的有效样本。" },
];

function num(v) {
  return v != null && Number.isFinite(Number(v)) ? Number(v) : null;
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function infoIcon(text) {
  return text ? '<span class="breadth-info" title="' + esc(text) + '" aria-label="' + esc(text) + '">i</span>' : "";
}

function formatContextValue(row, metric) {
  if (metric.key === "broad_universe_count") {
    const broad = num(row[metric.key]);
    return broad == null ? "—" : String(broad);
  }
  const eligible = metric.eligibleField ? num(row[metric.eligibleField]) : null;
  if (eligible == null || eligible <= 0) return "—";
  if (metric.countField) {
    const count = num(row[metric.countField]);
    if (count == null) return "—";
    const percentage = num(row[metric.key]);
    const value = percentage == null ? (count / eligible) * 100 : percentage;
    return value.toFixed(2) + "% (" + count + " / " + eligible + ")";
  }
  const value = num(row[metric.key]);
  return (value == null ? "—" : String(value)) + " / " + eligible;
}

function healthCard(row, def) {
  const left = num(row[def.leftKey]) ?? 0;
  const right = num(row[def.rightKey]) ?? 0;
  const neutral = def.neutralKey ? (num(row[def.neutralKey]) ?? 0) : 0;
  const eligible = num(row[def.eligibleKey]);
  const denominator = def.mode === "advance" ? (eligible ?? 0) : left + right;
  const available = denominator > 0;
  const leftPct = available ? clamp(left / denominator * 100, 0, 100) : 0;
  const rightPct = available ? clamp(right / denominator * 100, 0, 100) : 0;
  const neutralPct = available ? clamp(neutral / denominator * 100, 0, Math.max(0, 100 - leftPct - rightPct)) : 0;
  const totalPct = Math.max(0, 100 - leftPct - rightPct - neutralPct);
  const leftValue = available ? left + " (" + leftPct.toFixed(1) + "%)" : "—";
  const rightValue = available ? right + " (" + rightPct.toFixed(1) + "%)" : "—";
  const eligibleText = eligible == null ? "—" : String(eligible);
  const caption = def.mode === "advance"
    ? eligibleText + " 只涨跌有效样本"
    : eligibleText + " 只新高/新低有效样本";
  const toneLeft = def.mode === "advance" ? "breadth-adv" : "breadth-newhigh";
  const toneRight = def.mode === "advance" ? "breadth-dec" : "breadth-newlow";
  const segLeft = def.mode === "advance" ? "breadth-seg-adv" : "breadth-seg-high";
  const segRight = def.mode === "advance" ? "breadth-seg-dec" : "breadth-seg-low";
  const segments = available
    ? '<span class="breadth-seg '+segLeft+'" style="flex:0 0 ' + leftPct.toFixed(3) + '%"></span>' +
      (neutralPct > 0 ? '<span class="breadth-seg breadth-seg-flat" style="flex:0 0 ' + neutralPct.toFixed(3) + '%"></span>' : '') +
      (totalPct > 0 ? '<span class="breadth-seg breadth-seg-flat" style="flex:0 0 ' + totalPct.toFixed(3) + '%"></span>' : '') +
      '<span class="breadth-seg '+segRight+'" style="flex:0 0 ' + rightPct.toFixed(3) + '%"></span>'
    : "";
  const aria = def.leftLabel + " " + leftPct.toFixed(1) + "%，" + def.rightLabel + " " + rightPct.toFixed(1) + "%" +
    (def.neutralKey ? "，平盘 " + neutralPct.toFixed(1) + "%" : "");
  return '<div class="breadth-health-card">' +
    '<div class="breadth-health-head">' +
      '<div class="breadth-health-side '+toneLeft+'"><div class="breadth-health-label">'+esc(def.leftLabel)+infoIcon(def.leftInfo)+'</div>' +
        '<div class="breadth-health-value">'+leftValue+'</div></div>' +
      '<div class="breadth-health-side right '+toneRight+'"><div class="breadth-health-label">'+esc(def.rightLabel)+infoIcon(def.rightInfo)+'</div>' +
        '<div class="breadth-health-value">'+rightValue+'</div></div>' +
    '</div>' +
    '<div class="breadth-health-bar" role="img" aria-label="'+esc(aria)+'">'+segments+'</div>' +
    '<div class="breadth-health-caption">'+esc(caption)+'</div>' +
  '</div>';
}

function contextCard(row, metric) {
  return '<div class="breadth-metric">' +
    '<div class="breadth-metric-label">'+esc(metric.label)+infoIcon(metric.info)+'</div>' +
    '<div class="breadth-metric-value">'+esc(formatContextValue(row, metric))+'</div>' +
  '</div>';
}

export function renderBreadthDetail(breadth, benchmark) {
  const detail = breadth || {};
  const current = detail.current || {};
  const chartRows = Array.isArray(detail.chartData) ? detail.chartData : [];
  if (!Object.keys(current).length && !chartRows.length) {
    return '<section class="breadth-detail" data-breadth-detail><div class="empty">暂无市场广度明细数据</div></section>';
  }
  const symbol = symbolLabel((benchmark && benchmark.symbol) || "US.SPY");
  const bars = HEALTH_DEFS.map(def => healthCard(current, def)).join("");
  const metrics = CONTEXT_METRICS.map(metric => contextCard(current, metric)).join("");
  const ranges = RANGE_KEYS.map(range => {
    const active = range === selectedRange;
    return '<button type="button" data-breadth-range="'+range+'" class="'+(active ? "active" : "") +
      '" aria-pressed="'+(active ? "true" : "false")+'">'+RANGE_LABELS[range]+'</button>';
  }).join("");
  return '<section class="breadth-detail" data-breadth-detail>' +
    '<div class="breadth-summary">' +
      '<div class="breadth-health-grid">'+bars+'</div>' +
      '<div class="breadth-metrics">'+metrics+'</div>' +
    '</div>' +
    '<div class="breadth-chart-card">' +
      '<div class="breadth-chart-head">' +
        '<h3 class="breadth-chart-title">市场广度（涨跌超4%家数）与 '+esc(symbol)+' 叠加</h3>' +
        '<div class="breadth-range" role="group" aria-label="图表周期">'+ranges+'</div>' +
      '</div>' +
      '<div class="breadth-chart-host" data-breadth-chart></div>' +
      '<div class="breadth-chart-legend">' +
        '<span class="breadth-legend-item"><span class="breadth-legend-mark breadth-legend-up"></span>涨超4%</span>' +
        '<span class="breadth-legend-item"><span class="breadth-legend-mark breadth-legend-down"></span>跌超4%</span>' +
        '<span class="breadth-legend-item"><span class="breadth-legend-mark breadth-legend-spy"></span>'+esc(symbol)+'</span>' +
      '</div>' +
      '<div class="breadth-chart-note">' +
        '<span><b class="breadth-note-green">绿色：</b>单日涨超4%家数</span>' +
        '<span><b class="breadth-note-red">红色：</b>单日跌超4%家数</span>' +
        '<span><b class="breadth-note-blue">蓝色：</b>'+esc(symbol)+' 价格</span>' +
      '</div>' +
    '</div>' +
  '</section>';
}

function chartRowsFor(breadth, benchmark, range) {
  const source = range === "3M" ? (breadth.history || []) : (breadth.chartData || []);
  const overlay = new Map();
  for (const point of ((benchmark && benchmark.points) || [])) {
    if (point && point.date) overlay.set(point.date, num(point.close));
  }
  const rows = [];
  for (const point of source) {
    if (!point || !point.date) continue;
    rows.push({
      date: String(point.date),
      up: num(point.stocks_up_4pct),
      down: num(point.stocks_down_4pct),
      spy: overlay.has(point.date) ? overlay.get(point.date) : null,
    });
  }
  rows.sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
  return rows;
}

function monthLabel(date) {
  const text = String(date || "");
  if (text.length < 7) return text;
  const year = Number(text.slice(2, 4));
  const month = Number(text.slice(5, 7));
  if (!Number.isFinite(year) || month < 1 || month > 12) return text;
  return String(year).padStart(2, "0") + "年" + month + "月";
}

function longDateLabel(date) {
  const text = String(date || "");
  if (text.length < 10) return text;
  const year = text.slice(0, 4);
  const month = Number(text.slice(5, 7));
  const day = Number(text.slice(8, 10));
  if (month < 1 || month > 12 || !Number.isFinite(day)) return text;
  return year + "年" + month + "月" + day + "日";
}

function niceStep(raw) {
  const value = Math.max(Number(raw) || 0, 1e-9);
  const power = 10 ** Math.floor(Math.log10(value));
  const n = value / power;
  const factor = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return factor * power;
}

function smoothPath(points) {
  if (!points.length) return "";
  if (points.length === 1) return "M " + points[0][0].toFixed(2) + " " + points[0][1].toFixed(2);
  const n = points.length;
  const dx = [];
  const slope = [];
  for (let i = 0; i < n - 1; i++) {
    dx.push(points[i + 1][0] - points[i][0]);
    slope.push((points[i + 1][1] - points[i][1]) / (dx[i] || 1));
  }
  const tangent = [slope[0]];
  for (let i = 1; i < n - 1; i++) {
    if (slope[i - 1] * slope[i] <= 0) {
      tangent.push(0);
    } else {
      const w1 = 2 * dx[i] + dx[i - 1];
      const w2 = dx[i] + 2 * dx[i - 1];
      tangent.push((w1 + w2) / (w1 / slope[i - 1] + w2 / slope[i]));
    }
  }
  tangent.push(slope[n - 2]);
  let path = "M " + points[0][0].toFixed(2) + " " + points[0][1].toFixed(2);
  for (let i = 0; i < n - 1; i++) {
    const p0 = points[i], p1 = points[i + 1];
    const third = dx[i] / 3;
    const c1x = p0[0] + third;
    const c1y = p0[1] + third * tangent[i];
    const c2x = p1[0] - third;
    const c2y = p1[1] - third * tangent[i + 1];
    path += " C " + c1x.toFixed(2) + " " + c1y.toFixed(2) + ", " + c2x.toFixed(2) + " " + c2y.toFixed(2) +
      ", " + p1[0].toFixed(2) + " " + p1[1].toFixed(2);
  }
  return path;
}

function formatAxisCount(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return String(Math.round(n));
}

function drawChart(host, breadth, benchmark) {
  const rows = chartRowsFor(breadth, benchmark, selectedRange);
  if (!rows.length) {
    host.innerHTML = '<div class="empty">暂无走势数据</div>';
    return;
  }
  const width = Math.max(340, Math.round(host.getBoundingClientRect().width || host.clientWidth || 1100));
  const height = width < 640 ? 300 : 430;
  const left = 58;
  const right = width < 640 ? 52 : 64;
  const top = 14;
  const bottom = 34;
  const plotW = width - left - right;
  const plotH = height - top - bottom;
  const n = rows.length;
  const xAt = i => left + (n === 1 ? plotW / 2 : (i / (n - 1)) * plotW);

  let maxCount = 0;
  let spyMin = null, spyMax = null;
  for (const row of rows) {
    if (row.up != null) maxCount = Math.max(maxCount, row.up);
    if (row.down != null) maxCount = Math.max(maxCount, row.down);
    if (row.spy != null) {
      spyMin = spyMin == null ? row.spy : Math.min(spyMin, row.spy);
      spyMax = spyMax == null ? row.spy : Math.max(spyMax, row.spy);
    }
  }
  const countStep = niceStep(Math.max(maxCount, 1) / 4);
  const countMax = Math.max(countStep, Math.ceil(Math.max(maxCount, 1) / countStep) * countStep);
  const countTicks = [];
  for (let v = countMax; v > -1e-9; v -= countStep) countTicks.push(Math.round(v * 1e6) / 1e6);
  if (!countTicks.length || countTicks[countTicks.length - 1] !== 0) countTicks.push(0);

  let spyStep = null, spyLo = null, spyHi = null, spyTicks = [];
  if (spyMin != null && spyMax != null) {
    const span = spyMax - spyMin || Math.max(Math.abs(spyMax) * 0.01, 1);
    const pad = span * 0.08;
    spyStep = niceStep((span + pad * 2) / 4);
    spyLo = Math.floor((spyMin - pad) / spyStep) * spyStep;
    spyHi = Math.ceil((spyMax + pad) / spyStep) * spyStep;
    if (spyHi === spyLo) spyHi += spyStep;
    for (let v = spyHi; v >= spyLo - 1e-9; v -= spyStep) spyTicks.push(Math.round(v * 100) / 100);
  }
  const yCount = v => top + (countMax - v) / countMax * plotH;
  const ySpy = v => top + (spyHi - v) / (spyHi - spyLo) * plotH;

  const tickCount = Math.min(n, Math.max(2, Math.floor(plotW / 88)));
  const tickIndices = [];
  for (let j = 0; j < tickCount; j++) {
    const idx = tickCount === 1 ? 0 : Math.round(j * (n - 1) / (tickCount - 1));
    if (!tickIndices.includes(idx)) tickIndices.push(idx);
  }

  let svg = "";
  for (const value of countTicks) {
    const y = yCount(value);
    svg += '<line x1="' + left + '" x2="' + (width - right) + '" y1="' + y.toFixed(2) + '" y2="' + y.toFixed(2) +
      '" stroke="var(--line-soft)" stroke-dasharray="3 3"/>';
  }
  for (const idx of tickIndices) {
    const x = xAt(idx);
    svg += '<line x1="' + x.toFixed(2) + '" x2="' + x.toFixed(2) + '" y1="' + top + '" y2="' + (top + plotH) +
      '" stroke="var(--line-soft)" stroke-dasharray="3 3"/>';
  }
  svg += '<line x1="' + left + '" x2="' + left + '" y1="' + top + '" y2="' + (top + plotH) + '" stroke="var(--line)"/>';
  if (spyTicks.length) {
    svg += '<line x1="' + (width - right) + '" x2="' + (width - right) + '" y1="' + top + '" y2="' + (top + plotH) + '" stroke="var(--line)"/>';
  }
  svg += '<line x1="' + left + '" x2="' + (width - right) + '" y1="' + (top + plotH) + '" y2="' + (top + plotH) + '" stroke="var(--line)"/>';

  for (const value of countTicks) {
    svg += '<text x="' + (left - 8) + '" y="' + (yCount(value) + 4).toFixed(2) + '" text-anchor="end" font-size="11" fill="var(--muted)">' +
      esc(formatAxisCount(value)) + '</text>';
  }
  if (spyTicks.length) {
    for (const value of spyTicks) {
      svg += '<text x="' + (width - right + 8) + '" y="' + (ySpy(value) + 4).toFixed(2) + '" text-anchor="start" font-size="11" fill="var(--muted)">$' +
        esc(Number(value).toFixed(0)) + '</text>';
    }
  }
  svg += '<text x="14" y="' + (top + plotH / 2) + '" transform="rotate(-90 14 ' + (top + plotH / 2) + ')" text-anchor="middle" font-size="12" fill="var(--muted)">家数</text>';
  if (spyTicks.length) {
    const rightLabel = symbolLabel((benchmark && benchmark.symbol) || "US.SPY") + " 价格";
    svg += '<text x="' + (width - 15) + '" y="' + (top + plotH / 2) + '" transform="rotate(90 ' + (width - 15) + ' ' + (top + plotH / 2) + ')" text-anchor="middle" font-size="12" fill="var(--muted)">' + esc(rightLabel) + '</text>';
  }
  for (const idx of tickIndices) {
    const x = xAt(idx);
    svg += '<text x="' + x.toFixed(2) + '" y="' + (height - 10) + '" text-anchor="middle" font-size="11" fill="var(--muted)">' +
      esc(monthLabel(rows[idx].date)) + '</text>';
  }

  const baseline = top + plotH;
  const upPts = [], downPts = [], spyPts = [];
  rows.forEach((row, i) => {
    const x = xAt(i);
    if (row.up != null) upPts.push([x, yCount(row.up)]);
    if (row.down != null) downPts.push([x, yCount(row.down)]);
    if (row.spy != null && spyTicks.length) spyPts.push([x, ySpy(row.spy)]);
  });
  function area(points) {
    if (!points.length) return "";
    const line = smoothPath(points);
    if (points.length === 1) {
      const x = points[0][0], y = points[0][1];
      return "M " + x.toFixed(2) + " " + baseline.toFixed(2) + " L " + x.toFixed(2) + " " + y.toFixed(2) +
        " L " + x.toFixed(2) + " " + baseline.toFixed(2) + " Z";
    }
    const first = points[0][0], last = points[points.length - 1][0];
    return line + " L " + last.toFixed(2) + " " + baseline.toFixed(2) + " L " + first.toFixed(2) + " " + baseline.toFixed(2) + " Z";
  }
  svg += '<path d="' + area(upPts) + '" fill="var(--up)" fill-opacity="0.25" stroke="none"/>';
  svg += '<path d="' + area(downPts) + '" fill="var(--down)" fill-opacity="0.25" stroke="none"/>';
  if (upPts.length) svg += '<path d="' + smoothPath(upPts) + '" fill="none" stroke="var(--up)" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>';
  if (downPts.length) svg += '<path d="' + smoothPath(downPts) + '" fill="none" stroke="var(--down)" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>';
  if (spyPts.length) svg += '<path d="' + smoothPath(spyPts) + '" fill="none" stroke="var(--blue)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>';
  svg += '<line class="breadth-chart-cursor" x1="-1" x2="-1" y1="' + top + '" y2="' + (top + plotH) + '" stroke="var(--faint)" stroke-dasharray="2 2"/>';

  host.innerHTML = '<svg class="breadth-chart-svg" role="img" aria-label="市场广度涨跌超4%家数与基准叠加图" viewBox="0 0 ' + width + ' ' + height + '" width="' + width + '" height="' + height + '">' + svg + '</svg>' +
    '<div class="breadth-chart-tooltip" hidden></div>';
  const svgEl = host.querySelector("svg");
  const tooltip = host.querySelector(".breadth-chart-tooltip");
  const cursor = host.querySelector(".breadth-chart-cursor");
  const hit = i => {
    const row = rows[clamp(i, 0, n - 1)];
    const x = xAt(clamp(i, 0, n - 1));
    cursor.setAttribute("x1", x.toFixed(2));
    cursor.setAttribute("x2", x.toFixed(2));
    tooltip.innerHTML = '<div class="breadth-tip-date">' + esc(longDateLabel(row.date)) + '</div>' +
      '<div><span class="breadth-tip-dot breadth-tip-up"></span>涨超4%：<b>' + (row.up == null ? "—" : row.up) + '</b></div>' +
      '<div><span class="breadth-tip-dot breadth-tip-down"></span>跌超4%：<b>' + (row.down == null ? "—" : row.down) + '</b></div>' +
      '<div><span class="breadth-tip-dot breadth-tip-spy"></span>' + esc(symbolLabel((benchmark && benchmark.symbol) || "US.SPY")) + '：<b>' +
      (row.spy == null ? "—" : "$" + Number(row.spy).toFixed(2)) + '</b></div>';
    tooltip.hidden = false;
    const svgRect = svgEl.getBoundingClientRect();
    const scale = svgRect.width ? width / svgRect.width : 1;
    let tipLeft = x / scale + 12;
    const maxLeft = host.clientWidth - tooltip.offsetWidth - 4;
    tipLeft = Math.max(4, Math.min(Math.max(4, maxLeft), tipLeft));
    tooltip.style.left = tipLeft + "px";
    tooltip.style.top = "12px";
  };
  svgEl.addEventListener("pointermove", event => {
    const rect = svgEl.getBoundingClientRect();
    if (!rect.width) return;
    const raw = (event.clientX - rect.left) * (width / rect.width);
    const i = n <= 1 ? 0 : Math.round((raw - left) / plotW * (n - 1));
    hit(i);
  });
  svgEl.addEventListener("pointerleave", () => {
    tooltip.hidden = true;
    cursor.setAttribute("x1", "-1");
    cursor.setAttribute("x2", "-1");
  });
}

export function bindBreadthDetail(breadth, benchmark) {
  const root = document.querySelector("[data-breadth-detail]");
  if (!root) return;
  const host = root.querySelector("[data-breadth-chart]");
  if (!host) return;
  if (chartObserver) {
    chartObserver.disconnect();
    chartObserver = null;
  }
  const buttons = root.querySelectorAll("[data-breadth-range]");
  for (const button of buttons) {
    button.addEventListener("click", () => {
      const range = button.getAttribute("data-breadth-range");
      if (!RANGE_KEYS.includes(range) || range === selectedRange) return;
      selectedRange = range;
      for (const item of buttons) {
        const active = item === button;
        item.classList.toggle("active", active);
        item.setAttribute("aria-pressed", active ? "true" : "false");
      }
      drawChart(host, breadth || {}, benchmark);
    });
  }
  drawChart(host, breadth || {}, benchmark);
  let lastWidth = Math.round(host.getBoundingClientRect().width);
  chartObserver = new ResizeObserver(() => {
    if (!host.isConnected) {
      if (chartObserver) {
        chartObserver.disconnect();
        chartObserver = null;
      }
      return;
    }
    const nextWidth = Math.round(host.getBoundingClientRect().width);
    if (!nextWidth || nextWidth === lastWidth) return;
    lastWidth = nextWidth;
    drawChart(host, breadth || {}, benchmark);
  });
  chartObserver.observe(host);
}
