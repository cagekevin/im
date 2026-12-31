"use strict";
// 大盘页：主要指数、市场健康、外部市场广度、本地样本广度。
import { $, esc, fmt, pct, tone, panel, table, spark, stockLink, displayTime, linePlot, bindPlots } from "./ui.js";
import { overview } from "./api.js";
import { isCurrentRequest, isCurrentRefresh } from "./router.js";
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
export function renderMarket(d) {
  const health=d.health, hist=(health?.history||[]).map(x=>({date:x.date,value:x.exposureScore}));
  const ext=d.breadth?.history||[];
  const benchmark=new Map((d.benchmark?.points||[]).map(p=>[p.date,p.close]));
  const benchmarkSeries=days=>({name:(d.benchmark?.symbol||"基准").replace("US.",""),
    scale:"price",points:days.map(date=>({date,value:benchmark.get(date)??null}))});
  const latest=ext.slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).at(-1);
  const count=v=>v==null?"—":Number(v).toLocaleString("en-US");
  const breadthStats=latest?'<div class="stats market-facts"><span>上涨 <b class="up">'+count(latest.advancing_count)+'</b></span>'+
    '<span>下跌 <b class="down">'+count(latest.declining_count)+'</b></span><span>平盘 '+count(latest.unchanged_count)+'</span>'+
    '<span>52 周新高 / 新低 '+count(latest.new_high_52week_count)+' / '+count(latest.new_low_52week_count)+'</span>'+
    '<span class="muted">涨跌样本 '+count(latest.advance_decline_eligible_count)+'</span></div>':'';
  const breadthSample='<div class="stats muted">均线样本 50 日 '+count(latest?.sma50_eligible_count)+' · 200 日 '+count(latest?.sma200_eligible_count)+'</div>';
  const breadthSeries=[
    {name:"站上 50 日均线 %",scale:"percent",points:ext.map(x=>({date:x.date,value:x.above_sma50_pct,n:x.sma50_eligible_count}))},
    {name:"站上 200 日均线 %",scale:"percent",points:ext.map(x=>({date:x.date,value:x.above_sma200_pct,n:x.sma200_eligible_count}))},
    benchmarkSeries(ext.map(x=>x.date))
  ];
  const local=d.localBreadth||{}, dates=local.dates||[];
  const localSeries=[
    {name:"CD 买入 %",scale:"percent",points:dates.map((date,i)=>({date,value:local.buyP?.[i],n:local.n?.[i]}))},
    {name:"CD 卖出 %",scale:"percent",points:dates.map((date,i)=>({date,value:local.sellP?.[i],n:local.n?.[i]}))},
    benchmarkSeries(dates)
  ];
  const indexRows=d.indices.map(r=>'<tr><td>'+stockLink(r)+
    (r.name && r.name!==r.symbol?' <span class="muted">'+esc(r.name)+'</span>':"")+
    '</td><td>'+fmt(r.price)+'</td><td class="'+tone(r.change)+'">'+pct(r.change)+'</td><td>'+spark(r.spark)+'</td><td class="muted">'+esc(displayTime(r.asOf))+'</td></tr>');
  const healthHtml=health ? '<div class="stats"><strong>'+esc(health.stance||"—")+'</strong><span>评分 <b>'+fmt(health.exposureScore,1)+'</b></span><span>派发日 <b>'+esc(health.distributionDays??"—")+'</b></span><span>VIX <b>'+fmt(health.vix)+'</b></span><span>趋势 <b>'+esc(health.trend||"—")+'</b></span></div>'+
    '<div class="components">'+(health.components||[]).map(c=>'<span>'+esc(c.label)+' '+fmt(c.value,1)+'</span>').join("")+'</div>'+
    linePlot("health",[{name:"评分",points:hist}]) : '<div class="empty">暂无市场健康数据</div>';
  $("view").innerHTML=panel("主要指数",table(["代码 / 名称","最新价","日涨跌","近期走势","行情时间"],indexRows),'<span class="muted">观测时间 '+esc(d.refreshedAt?displayTime(d.refreshedAt):"—")+'</span>')+
    '<div class="grid">'+panel("市场健康",healthHtml, '<span class="muted">'+esc(health?.date||"")+'</span>')+
    panel("全市场广度",breadthStats+breadthSample+linePlot("breadth",breadthSeries),'<span class="muted">'+esc(latest?.date||"")+'</span>')+'</div>'+
    panel("本地样本广度",'<div class="stats market-facts"><span>上涨 <b class="up">'+count(local.upC?.at(-1))+'</b></span><span>下跌 <b class="down">'+count(local.downC?.at(-1))+'</b></span>'+
      '<span>CD 买入 '+count(local.buyC?.at(-1))+' · 卖出 '+count(local.sellC?.at(-1))+'</span><span class="muted">有效样本 '+count(local.n?.at(-1))+' · '+esc(dates.at(-1)||"")+'</span></div>'+linePlot("local",localSeries));
  bindPlots({health:[{name:"评分",points:hist}],breadth:breadthSeries,local:localSeries});
}