"use strict";
// 个股工作区：详情、多周期图、左侧导航、上下键切股（stepStock 在 stocks.js）、复制缠论动作。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, levelLabel, displayTime, message, modal, panel, clearChart, activeCharts } from "./ui.js";
import { overview, fetchStock } from "./api.js";
import { go } from "./router.js";
import { buildChanlunCopyText } from "./chanlun_copy.js";
export async function loadStockPage(id) {
  if (!state.symbol) {
    const d=await overview("stocks"); if(id!==state.request)return;
    state.navRows=d.rows; state.levels=d.levels||[]; state.levelLabels=d.levelLabels||{}; state.buyPointLabels=d.buyPointLabels||{};
    if (!d.rows.length) { $("view").innerHTML='<div class="empty">暂无本地股票数据</div>';return; }
    go("stock",d.rows[0].symbol);return;
  }
  await loadDetail(id);
}
async function copyChanlun() {
  const button=$("copy-chanlun"), symbol=state.symbol;
  if(!button)return;
  button.disabled=true;button.textContent="生成中…";
  try {
    const levels=state.levels.length?state.levels:[state.level];
    const d=await fetchStock(symbol, levels, true);
    if(!d.factsCard)throw new Error("没有可复制的缠论事实卡");
    const text=buildChanlunCopyText(d.factsCard, state.levelLabels);
    try {await navigator.clipboard.writeText(text);}
    catch(err) {
      const input=document.createElement("textarea");input.value=text;
      input.style.position="fixed";input.style.opacity="0";document.body.appendChild(input);input.select();
      const copied=document.execCommand("copy");input.remove();
      if(!copied) {modal("缠论数据",'<p class="muted">自动复制失败，请选中以下内容手动复制。</p>'+
        '<textarea class="dialog-workspace dialog-copy" aria-label="缠论数据" readonly>'+esc(text)+'</textarea>');return;}
    }
    button.textContent="已复制";
  } catch(e) {modal("复制缠论数据",message(e));}
  finally {button.disabled=false;setTimeout(()=>{if(button.isConnected)button.textContent="复制缠论数据";},1600);}
}
function profileSection(p) {
  if(!p)return "";
  const list=(title,items)=>items?.length?'<div><h3>'+title+'</h3><ul>'+items.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul></div>':"";
  return panel("公司业务",'<div class="profile-body"><b>'+esc(p.role||"")+'</b><p>'+esc(p.oneLiner||"")+'</p>'+
    '<div class="grid">'+list("催化剂",p.catalysts)+list("风险",p.risks)+'</div>'+
    (p.howToThink?'<p><b>复盘视角</b> · '+esc(p.howToThink)+'</p>':"")+
    (p.peers?.length?'<div class="toolbar">同业 '+p.peers.map(x=>'<button data-peer="'+esc(x)+'">'+esc(x)+'</button>').join("")+'</div>':"")+'</div>',"","profile-panel");
}
const chartPresets={
  quadA:["weekly","daily","2h","30m"],quadB:["weekly","daily","4h","60m"]
};
let chartSeries={}, chartLink=null, chartSymbol=null, chartSwitchRequest=0;
function chartLevels() {
  if(state.chartPreset==="all")return state.levels;
  return chartPresets[state.chartPreset]||[state.level];
}
function renderNav() {
  const host=$("nav-list");if(!host)return;
  const rows=state.navRows||[];
  host.innerHTML=rows.map(r=>{
    return '<button data-nav-stock="'+esc(r.symbol)+'" title="'+esc(r.symbol+(r.name && r.name!==r.symbol?" "+r.name:""))+'" class="'+(r.symbol===state.symbol?"selected":"")+'">'+
      '<span class="stock-nav-identity"><span>'+esc(r.symbol)+'</span>'+(r.name && r.name!==r.symbol?'<small class="muted">'+esc(r.name)+'</small>':"")+
      '</span><span class="'+tone(r.change)+'">'+pct(r.change)+'</span></button>';
  }).join("")||'<div class="empty">没有符合条件的股票</div>';
  const count=$("nav-count");
  if(count)count.textContent=rows.length+" 只";
  const selected=host.querySelector(".selected");
  if(selected) {
    const rect=selected.getBoundingClientRect(),box=host.getBoundingClientRect();
    if(rect.top<box.top)host.scrollTop-=box.top-rect.top;
    else if(rect.bottom>box.bottom)host.scrollTop+=rect.bottom-box.bottom;
  }
}
export async function loadDetail(id, inline=false) {
  ++chartSwitchRequest;
  const detailRequest=++state.detailRequest;
  const host=inline?$("inline-detail"):$("view");
  if(!host)return;
  const existingLayout=host.querySelector(".detail-layout");
  if(!existingLayout && inline)host.innerHTML='<div class="empty">正在加载 K 线…</div>';
  if(existingLayout)existingLayout.querySelector(".detail-main")?.setAttribute("aria-busy","true");
  if(!state.navRows) {
    const d=await overview("stocks");if(id!==state.request)return;
    state.navRows=d.rows;state.levels=d.levels;
    state.levelLabels=d.levelLabels||{};state.buyPointLabels=d.buyPointLabels||{};
  }
  const symbol=state.symbol;
  const matches=state.navRows||[];

  const levels=state.levels.length?state.levels:[state.level];
  const selected=chartLevels().filter(l=>levels.includes(l));
  let d;
  try {
    d=await fetchStock(symbol, selected.length?selected:[state.level], false, state.layers.includes("chanlun"));
  } catch(error) {
    if(id===state.request && detailRequest===state.detailRequest && host.isConnected) {
      existingLayout?.querySelector(".detail-main")?.removeAttribute("aria-busy");
      if(existingLayout)existingLayout.querySelector(".detail-main").insertAdjacentHTML("afterbegin",message(error));
      else host.innerHTML=message(error);
    }
    return;
  }
  if(id!==state.request || detailRequest!==state.detailRequest || !host.isConnected)return;
  clearChart();
  chartSeries=d.series||{};
  chartLink=window.LadderChart.createLink();
  chartSymbol=symbol;
  const q=d.quote||{}, series=d.series?.[state.level]||{};
  const navHas=matches.some(r=>r.symbol===symbol);
  const last=series.bars?.at(-1);
  const displayName=q.name||d.profile?.name||"";
  const markup=(inline?'<div class="detail-layout inline-chart">':'<div class="detail-layout"><aside class="panel"><div class="panel-head"><h2>股票导航</h2><span class="muted"><span id="nav-count">'+matches.length+' 只</span> · ↑ ↓ 切换</span></div>'+
    (!navHas?'<div class="muted toolbar">当前股票不在导航结果中</div>':"")+
    '<div class="stock-nav" id="nav-list"></div></aside>'+
    '<div class="splitter" role="separator" aria-orientation="vertical" tabindex="0" aria-label="拖动调整导航栏宽度" data-splitter="detail"></div>')+'<div class="detail-main"><section class="panel">'+
    '<div class="panel-head stock-detail-head"><div class="stock-detail-identity"><h1 id="detail-title">'+esc(symbol)+
    (displayName && displayName!==symbol?' <small>'+esc(displayName)+'</small>':"")+'</h1>'+
    ((q.concepts||[]).length?'<div class="stock-detail-sectors" aria-label="所属板块">'+
      q.concepts.map(c=>'<button data-select-sector="'+esc(c)+'" data-go-sector="'+esc(c)+'">'+esc(c)+'</button>').join("")+'</div>':"")+'</div>'+
    '<button id="copy-chanlun">复制缠论数据</button></div>'+
    '<div class="stock-detail-summary"><div id="detail-price"><span class="detail-metric"><small>最新价</small> '+fmt(q.close)+'</span> <span class="detail-metric"><small>涨跌</small> <b class="'+tone(q.chg)+'">'+pct(q.chg)+'</b></span> <span class="detail-metric"><small>RS</small> '+fmt(q.rs,0)+'</span></div>'+
    '<div class="stock-detail-times"><span>行情时间 '+esc(displayTime(q.priceAsOf))+'</span><span>RS 日期 '+esc(q.rsAsOf||"—")+'</span></div></div>'+
    '<div class="toolbar chart-tools"><div class="tf-picker">'+levels.map(l=>'<button data-chart-level="'+esc(l)+'" class="'+(l===state.level && !state.chartPreset?"active":"")+'">'+esc(levelLabel(state.levelLabels,l))+'</button>').join("")+'</div>'+
    '<select id="chart-preset" aria-label="多周期"><option value="">多周期</option>'+
    Object.entries({"quadA":chartPresets.quadA,"quadB":chartPresets.quadB,"all":null}).map(([k,ls])=>'<option value="'+k+'" '+(state.chartPreset===k?"selected":"")+'>'+esc(ls?ls.map(l=>levelLabel(state.levelLabels,l)).join(" / "):"全部周期")+'</option>').join("")+'</select>'+
    ["ladder","chanlun"].map((l,i)=>'<label class="switch"><input type="checkbox" data-layer="'+l+'" '+(state.layers.includes(l)?"checked":"")+'>'+["蓝黄梯 / CD","缠论"][i]+'</label>').join("")+
    '<span id="chart-switch-status" role="status" hidden></span></div>'+
    '<div class="stats chart-facts" '+(state.chartPreset||!last?'hidden':'')+'>'+barFacts(last)+'</div>'+
    '<div class="chart-grid '+(state.chartPreset?"multi":"")+'">'+(selected.length?selected:[state.level]).map(l=>{
      const sd=d.series?.[l]||{};
      return '<section class="chart-panel"><div class="chart-caption"><b>'+esc(levelLabel(state.levelLabels,l))+'</b><span class="muted">'+esc(sd.asOf?displayTime(sd.asOf):"无数据")+'</span></div>'+
        '<div class="chart-host" data-chart-host="'+esc(l)+'"></div></section>';
    }).join("")+'</div></section>'+profileSection(d.profile)+'</div></div>';
  const keepNav=!inline && existingLayout?.querySelector(":scope > aside");
  const scrollY=window.scrollY;
  if(keepNav) {
    const template=document.createElement("template");
    template.innerHTML=markup;
    existingLayout.querySelector(".detail-main").replaceWith(template.content.querySelector(".detail-main"));
  } else host.innerHTML=markup;
  $("chart-preset").onchange=e=>{state.chartPreset=e.target.value||null;switchCharts();};
  if($("copy-chanlun"))$("copy-chanlun").onclick=copyChanlun;
  document.querySelectorAll("[data-layer]").forEach(el=>el.onchange=()=>{
    const set=new Set(state.layers);el.checked?set.add(el.dataset.layer):set.delete(el.dataset.layer);
    state.layers=[...set];activeCharts.forEach(({handle,series})=>handle?.setLayers(chartLayers(series)));
    if(el.dataset.layer==="chanlun")switchCharts();
  });
  if(keepNav) {
    document.querySelectorAll("#nav-list [data-nav-stock]").forEach(button=>{
      button.classList.toggle("selected",button.dataset.navStock===symbol);
    });
  } else renderNav();
  document.querySelectorAll("[data-chart-host]").forEach(host=>{
    mountChart(host,host.dataset.chartHost,!!state.chartPreset);
  });
  if(!inline && window.scrollY!==scrollY)window.scrollTo(0,scrollY);
}
function barFacts(last) {
  return last?'<span>开 '+fmt(last.o)+'</span><span>高 '+fmt(last.h)+'</span><span>低 '+fmt(last.l)+'</span><span>收 '+fmt(last.c)+'</span>':"";
}
function mountChart(host,level,multi) {
  const sd=chartSeries[level]||{};
  try {
    const handle=window.LadderChart.render(host,{bars:sd.bars||[],level,link:chartLink,layers:chartLayers(sd),multi});
    activeCharts.push({handle,series:sd,level,host,multi});
  } catch(error) {
    host.innerHTML=message(error);
    activeCharts.push({handle:null,series:sd,level,host,multi});
  }
}
async function switchCharts() {
  const grid=document.querySelector(".detail-main .chart-grid"), status=$("chart-switch-status");
  if(!grid || !status || chartSymbol!==state.symbol)return;
  const request=++chartSwitchRequest;
  const levels=state.levels.length?state.levels:[state.level];
  const selected=chartLevels().filter(l=>levels.includes(l));
  const wanted=selected.length?selected:[state.level];
  const withChanlun=state.layers.includes("chanlun");
  const missing=wanted.filter(l=>!Object.hasOwn(chartSeries,l) ||
    (withChanlun && chartSeries[l].bars?.length && !Object.hasOwn(chartSeries[l].indicators||{},"chanlun")));
  status.hidden=!missing.length;
  status.textContent=missing.length?"正在加载周期…":"";
  try {
    if(missing.length) {
      const d=await fetchStock(chartSymbol,missing,false,withChanlun);
      if(request!==chartSwitchRequest || !grid.isConnected)return;
      Object.assign(chartSeries,d.series||{});
    }
    if(request!==chartSwitchRequest || !grid.isConnected)return;
    const multi=!!state.chartPreset;
    grid.classList.toggle("multi",multi);
    for(let i=activeCharts.length-1;i>=0;i--) {
      const item=activeCharts[i];
      if(wanted.includes(item.level))continue;
      item.host._ladderCleanup?.();
      item.host.closest(".chart-panel")?.remove();
      activeCharts.splice(i,1);
    }
    for(const level of wanted) {
      let item=activeCharts.find(c=>c.level===level);
      if(item) {
        if(item.series!==chartSeries[level]) {
          item.series=chartSeries[level];
          item.handle?.setLayers(chartLayers(item.series));
        }
        grid.appendChild(item.host.closest(".chart-panel"));
        if(item.multi!==multi){item.handle?.setLayout(multi);item.multi=multi;}
      } else {
        const panel=document.createElement("section");
        panel.className="chart-panel";
        const sd=chartSeries[level]||{};
        panel.innerHTML='<div class="chart-caption"><b>'+esc(levelLabel(state.levelLabels,level))+
          '</b><span class="muted">'+esc(sd.asOf?displayTime(sd.asOf):"无数据")+
          '</span></div><div class="chart-host"></div>';
        const host=panel.querySelector(".chart-host");
        host.dataset.chartHost=level;
        grid.appendChild(panel);
        mountChart(host,level,multi);
      }
    }
    const facts=document.querySelector(".detail-main .chart-facts");
    const last=chartSeries[state.level]?.bars?.at(-1);
    if(facts){facts.hidden=multi||!last;facts.innerHTML=barFacts(last);}
    document.querySelectorAll(".tf-picker [data-chart-level]").forEach(el=>{
      el.classList.toggle("active",!multi && el.dataset.chartLevel===state.level);
    });
    $("chart-preset").value=state.chartPreset||"";
    status.hidden=true;
  } catch(error) {
    if(request===chartSwitchRequest && status.isConnected) {
      status.textContent=error.message;status.hidden=false;
    }
  }
}
function chartLayers(series) {
  return (window.LadderChart?.listIndicators()||[]).filter(x=>state.layers.includes(x.id)).flatMap(x=>x.build(series));
}
export const dataActions = {
  navStock: d => go("stock", d.navStock),
  chartLevel: d => { state.level=d.chartLevel; state.chartPreset=null; switchCharts(); },
};
