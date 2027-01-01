"use strict";
// 大盘页底部「财报日历」区块：未来两周、周一到周五五列卡片。
// 数据来自 read_model.terminal_page("market").earningsCalendar（外部 stock-screener
// home.json 的 earnings_calendar 快照投影）；股票链接统一跳转 Finviz 行情页。
import { esc, symbolLabel } from "./ui.js";

let currentCalendar = { weeks: [] };
let selectedWeek = 0;
let searchText = "";

const WEEKDAY_CN = { MON: "周一", TUE: "周二", WED: "周三", THU: "周四", FRI: "周五" };

function localDate() {
  const d = new Date();
  const p = n => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
}

function weekTabLabel(week, index) {
  const start = String(week?.weekStart || "");
  const end = String(week?.weekEnd || "");
  const today = localDate();
  if (start && end && start <= today && today <= end) return "本周";
  if (start && start > today) {
    const days = Math.round((Date.parse(start + "T00:00:00") - Date.parse(today + "T00:00:00")) / 86400000);
    if (days <= 7) return "下周";
  }
  return "第 " + (index + 1) + " 周";
}

function weekRange(week) {
  if (!week || !week.weekStart || !week.weekEnd) return "—";
  return week.weekStart + " ~ " + week.weekEnd;
}

function formatCap(value) {
  if (value == null || !Number.isFinite(Number(value)) || Number(value) <= 0) return "—";
  const n = Number(value);
  if (n >= 1e12) return "$" + (n / 1e12).toFixed(2) + "T";
  if (n >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6) return "$" + (n / 1e6).toFixed(1) + "M";
  if (n >= 1e3) return "$" + (n / 1e3).toFixed(1) + "K";
  return "$" + n.toFixed(0);
}

function finvizUrl(symbol) {
  return "https://finviz.com/quote.ashx?t=" + encodeURIComponent(String(symbol || ""));
}

function entryHtml(entry) {
  const symbol = String(entry?.symbol || "");
  const name = entry?.name || "—";
  const chips = [];
  if (entry?.epsNextQ != null && Number.isFinite(Number(entry.epsNextQ))) {
    chips.push('<span class="earnings-chip" title="下季度 EPS 预期">预期EPS ' + Number(entry.epsNextQ).toFixed(2) + '</span>');
  }
  if (entry?.lastSurprisePct != null && Number.isFinite(Number(entry.lastSurprisePct))) {
    const v = Number(entry.lastSurprisePct);
    chips.push('<span class="earnings-chip ' + (v >= 0 ? "up" : "down") +
      '" title="上次财报 EPS 超预期百分比">上次 ' + (v >= 0 ? "+" : "") + v.toFixed(1) + '%</span>');
  }
  return '<article class="earnings-entry">' +
    '<div class="earnings-entry-top">' +
      '<a class="earnings-symbol" href="' + esc(finvizUrl(symbol)) + '" target="_blank" rel="noopener noreferrer" title="在 Finviz 查看 ' + esc(symbolLabel(symbol)) + '">' + esc(symbolLabel(symbol)) + '</a>' +
      '<span class="earnings-cap" title="市值">' + esc(formatCap(entry?.marketCapUsd)) + '</span>' +
    '</div>' +
    '<div class="earnings-name" title="' + esc(name) + '">' + esc(name) + '</div>' +
    (chips.length ? '<div class="earnings-chips">' + chips.join("") + '</div>' : "") +
  '</article>';
}

function filteredDays(week, needle) {
  const q = String(needle || "").trim().toLowerCase();
  return (week?.days || []).map(day => {
    const entries = (day.entries || []).filter(entry => {
      if (!q) return true;
      return String(entry.symbol || "").toLowerCase().includes(q) ||
        String(entry.name || "").toLowerCase().includes(q);
    });
    return { ...day, count: entries.length, entries };
  });
}

function dayHtml(day) {
  const count = Number.isFinite(Number(day.count)) ? Number(day.count) : (day.entries || []).length;
  const weekday = WEEKDAY_CN[day.weekday] || day.weekday || "";
  const dayNum = String(day.date || "").slice(8, 10) || "—";
  return '<div class="earnings-day">' +
    '<div class="earnings-day-head">' +
      '<span class="earnings-weekday">' + esc(weekday) + '</span>' +
      '<span class="earnings-daynum">' + esc(dayNum) + '</span>' +
      '<span class="earnings-daycount">' + count + '</span>' +
    '</div>' +
    ((day.entries || []).length
      ? (day.entries || []).map(entryHtml).join("")
      : '<div class="earnings-empty">无财报</div>') +
  '</div>';
}

function gridHtml(week, needle) {
  const days = filteredDays(week, needle);
  const total = days.reduce((sum, day) => sum + (Number(day.count) || 0), 0);
  const grid = '<div class="earnings-grid">' + days.map(dayHtml).join("") + '</div>';
  const note = '<div class="earnings-note">每交易日最多显示 20 家（按市值排序），日期来自 Yahoo Finance 预期，可能变动；股票代码点击跳转 Finviz。</div>';
  if (!total && String(needle || "").trim()) {
    return '<div class="empty">没有匹配的财报</div>' + note;
  }
  return grid + note;
}

function weekTotal(week, needle) {
  if (!String(needle || "").trim() && week && week.total != null) return Number(week.total);
  return filteredDays(week, needle).reduce((sum, day) => sum + (Number(day.count) || 0), 0);
}

function sectionHtml() {
  const weeks = currentCalendar.weeks || [];
  if (!weeks.length) return "";
  if (selectedWeek < 0 || selectedWeek >= weeks.length) selectedWeek = 0;
  const week = weeks[selectedWeek];
  return '<section class="panel earnings-panel" id="earnings-calendar">' +
    '<div class="panel-head earnings-head">' +
      '<h2>财报日历</h2>' +
      '<div class="panel-aside earnings-controls">' +
        '<div class="earnings-weeks" role="group" aria-label="财报周">' +
          weeks.map((w, i) => '<button type="button" data-earnings-week="' + i + '" class="' + (i === selectedWeek ? "active" : "") + '">' + esc(weekTabLabel(w, i)) + '</button>').join("") +
        '</div>' +
        '<span class="earnings-range" id="earnings-range">' + esc(weekRange(week)) + '</span>' +
        '<span class="earnings-total" id="earnings-total">' + weekTotal(week, searchText) + ' 家</span>' +
        '<input type="search" id="earnings-search" class="earnings-search" placeholder="搜索代码或公司名" aria-label="搜索财报日历" value="' + esc(searchText) + '">' +
      '</div>' +
    '</div>' +
    '<div class="earnings-body" id="earnings-body">' + gridHtml(week, searchText) + '</div>' +
  '</section>';
}

function refreshBody() {
  const weeks = currentCalendar.weeks || [];
  const week = weeks[selectedWeek];
  if (!week) return;
  const body = document.getElementById("earnings-body");
  const total = document.getElementById("earnings-total");
  if (body) body.innerHTML = gridHtml(week, searchText);
  if (total) total.textContent = weekTotal(week, searchText) + " 家";
}

export function renderEarningsCalendar(calendar) {
  currentCalendar = calendar && Array.isArray(calendar.weeks) ? calendar : { weeks: [] };
  if (selectedWeek >= currentCalendar.weeks.length) selectedWeek = Math.max(0, currentCalendar.weeks.length - 1);
  return sectionHtml();
}

export function bindEarningsCalendar() {
  const root = document.getElementById("earnings-calendar");
  if (!root) return;
  root.querySelectorAll("[data-earnings-week]").forEach(button => {
    button.onclick = () => {
      selectedWeek = Number(button.dataset.earningsWeek) || 0;
      root.querySelectorAll("[data-earnings-week]").forEach(b => b.classList.toggle("active", b === button));
      const range = document.getElementById("earnings-range");
      if (range) range.textContent = weekRange((currentCalendar.weeks || [])[selectedWeek]);
      refreshBody();
    };
  });
  const input = document.getElementById("earnings-search");
  if (input) {
    input.oninput = () => {
      searchText = input.value;
      refreshBody();
    };
  }
}
