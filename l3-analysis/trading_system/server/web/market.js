"use strict";
// 大盘页：主要指数、市场健康、外部市场广度、本地样本广度。
import { $, esc, fmt, pct, tone, panel, displayTime, linePlot, bindPlots, symbolLabel } from "./ui.js";
import { overview } from "./api.js";
import { isCurrentRequest, isCurrentRefresh } from "./router.js";
import { renderBreadthDetail, bindBreadthDetail } from "./breadth.js";
import { renderEarningsCalendar, bindEarningsCalendar } from "./earnings.js";
export async function loadMarket(id, {signal}={}) {
  const d=await overview("market", {}, {signal}); if(!isCurrentRequest(id))return;
  renderMarket(d);
}
export async function refreshMarket(id, {signal}={}) {
  const scrollY=window.scrollY;
  const d=await overview("market", {}, {signal});
  if(!isCurrentRefresh(id))return;
  renderMarket(d);
  if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
}
function smoothLine(points) {
  if (points.length === 1) return "M " + points[0][0].toFixed(2) + " " + points[0][1].toFixed(2);
  const n = points.length;
  let path = "M " + points[0][0].toFixed(2) + " " + points[0][1].toFixed(2);
  for (let i = 0; i < n - 1; i++) {
    const p0 = points[Math.max(0, i - 1)];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[Math.min(n - 1, i + 2)];
    const c1x = p1[0] + (p2[0] - p0[0]) / 6;
    const c1y = p1[1] + (p2[1] - p0[1]) / 6;
    const c2x = p2[0] - (p3[0] - p1[0]) / 6;
    const c2y = p2[1] - (p3[1] - p1[1]) / 6;
    path += " C " + c1x.toFixed(2) + " " + c1y.toFixed(2) + ", " +
      c2x.toFixed(2) + " " + c2y.toFixed(2) + ", " +
      p2[0].toFixed(2) + " " + p2[1].toFixed(2);
  }
  return path;
}

function sparklineArea(values, color) {
  const a = (values || []).filter(v => v != null && Number.isFinite(Number(v))).map(Number);
  if (a.length < 2) return "";
  const w = 320, h = 90, pad = 5;
  const lo = Math.min(...a), hi = Math.max(...a);
  const span = hi - lo || Math.max(Math.abs(hi) * 0.01, 1);
  const pts = a.map((v, i) => [
    i / (a.length - 1) * w,
    pad + (1 - (v - lo) / span) * (h - pad * 2),
  ]);
  const line = smoothLine(pts);
  const area = line + " L " + pts[pts.length - 1][0].toFixed(2) + " " + h +
    " L " + pts[0][0].toFixed(2) + " " + h + " Z";
  return '<svg viewBox="0 0 ' + w + ' ' + h + '" preserveAspectRatio="none" aria-hidden="true">' +
    '<path d="' + area + '" fill="' + color + '" fill-opacity="0.18" stroke="none"/>' +
    '<path d="' + line + '" fill="none" stroke="' + color + '" stroke-width="2" ' +
    'vector-effect="non-scaling-stroke" stroke-linejoin="round" stroke-linecap="round"/>' +
    '</svg>';
}

function indexCard(r) {
  const values = (r.spark || []).filter(v => v != null && Number.isFinite(Number(v))).map(Number);
  const recent = values.slice(-30);
  const period = recent.length > 1 ? (recent[recent.length - 1] / recent[0] - 1) * 100 : null;
  const periodTone = period == null ? "" : (period >= 0 ? "up" : "down");
  const color = period != null && period < 0 ? "var(--down)" : "var(--up)";
  const days = Math.max(recent.length - 1, 0);
  const periodHtml = period == null ? "—" : '<span>' + days + 'D</span> <b>' +
    (period >= 0 ? "▲" : "▼") + ' ' + Math.abs(period).toFixed(1) + '%</b>';
  const symbol = String(r.symbol || "");
  const short = symbolLabel(symbol);
  const name = r.name && r.name !== symbol && r.name !== short ? r.name : "";
  const price = r.price == null ? "—" : "$" + fmt(r.price);
  return '<article class="index-card">' +
    '<div class="index-card-top"><button type="button" class="index-symbol" data-open="' + esc(symbol) + '">' + esc(short) + '</button>' +
      '<span class="index-day">1D <b class="' + tone(r.change) + '">' + pct(r.change) + '</b></span></div>' +
    '<div class="index-name">' + esc(name) + '</div>' +
    '<div class="index-price">' + price + '</div>' +
    '<div class="index-spark">' + sparklineArea(recent, color) + '</div>' +
    '<div class="index-period ' + periodTone + '">' + periodHtml + '</div>' +
  '</article>';
}

export function renderMarket(d) {
  const health=d.health, hist=(health?.history||[]).map(x=>({date:x.date,value:x.exposureScore}));
  const ext=d.breadth?.history||[];
  const benchmark=new Map((d.benchmark?.points||[]).map(p=>[p.date,p.close]));
  const benchmarkSeries=days=>({name:symbolLabel(d.benchmark?.symbol||"基准"),
    scale:"price",color:"var(--blue)",points:days.map(date=>({date,value:benchmark.get(date)??null}))});
  const latest=ext.slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).at(-1);
  const count=v=>v==null?"—":Number(v).toLocaleString("en-US");
  const breadthSample='<div class="stats muted">均线样本 50 日 '+count(latest?.sma50_eligible_count)+' · 200 日 '+count(latest?.sma200_eligible_count)+'</div>';
  const breadthSeries=[
    {name:"站上 50 日均线 %",scale:"percent",color:"var(--up)",points:ext.map(x=>({date:x.date,value:x.above_sma50_pct,n:x.sma50_eligible_count}))},
    {name:"站上 200 日均线 %",scale:"percent",color:"var(--amber)",points:ext.map(x=>({date:x.date,value:x.above_sma200_pct,n:x.sma200_eligible_count}))},
    benchmarkSeries(ext.map(x=>x.date))
  ];
  const local=d.localBreadth||{}, dates=local.dates||[];
  const localSeries=[
    {name:"CD 买入 %",scale:"percent",color:"var(--up)",points:dates.map((date,i)=>({date,value:local.buyP?.[i],n:local.n?.[i]}))},
    {name:"CD 卖出 %",scale:"percent",color:"var(--down)",points:dates.map((date,i)=>({date,value:local.sellP?.[i],n:local.n?.[i]}))},
    benchmarkSeries(dates)
  ];
  const healthHtml=health ? '<div class="stats"><strong>'+esc(health.stance||"—")+'</strong><span>评分 <b>'+fmt(health.exposureScore,1)+'</b></span><span>派发日 <b>'+esc(health.distributionDays??"—")+'</b></span><span>VIX <b>'+fmt(health.vix)+'</b></span><span>趋势 <b>'+esc(health.trend||"—")+'</b></span></div>'+
    '<div class="components">'+(health.components||[]).map(c=>'<span>'+esc(c.label)+' '+fmt(c.value,1)+'</span>').join("")+'</div>'+
    linePlot("health",[{name:"评分",points:hist}]) : '<div class="empty">暂无市场健康数据</div>';
  const indexCards = d.indices.length
    ? '<div class="index-cards">'+d.indices.map(indexCard).join("")+'</div>'
    : '<div class="empty">暂无指数数据</div>';
  $("view").innerHTML=panel("主要指数",indexCards,'<span class="muted">观测时间 '+esc(d.refreshedAt?displayTime(d.refreshedAt):"—")+'</span>')+
    '<div class="grid">'+panel("市场健康",healthHtml, '<span class="muted">'+esc(health?.date||"")+'</span>')+
    panel("全市场广度",breadthSample+linePlot("breadth",breadthSeries),'<span class="muted">'+esc(latest?.date||"")+'</span>')+'</div>'+
    panel("本地样本广度",'<div class="stats market-facts"><span>上涨 <b class="up">'+count(local.upC?.at(-1))+'</b></span><span>下跌 <b class="down">'+count(local.downC?.at(-1))+'</b></span>'+
      '<span>CD 买入 '+count(local.buyC?.at(-1))+' · 卖出 '+count(local.sellC?.at(-1))+'</span><span class="muted">有效样本 '+count(local.n?.at(-1))+' · '+esc(dates.at(-1)||"")+'</span></div>'+linePlot("local",localSeries))+
    renderBreadthDetail(d.breadth, d.benchmark) +
    renderEarningsCalendar(d.earningsCalendar);
  bindPlots({health:[{name:"评分",points:hist}],breadth:breadthSeries,local:localSeries});
  bindBreadthDetail(d.breadth, d.benchmark);
  bindEarningsCalendar();
}