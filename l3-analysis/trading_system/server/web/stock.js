"use strict";
// 个股工作区：详情、多周期图、左侧导航、上下键切股（stepStock 在 stocks.js）、复制缠论与截图动作。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, levelLabel, displayTime, message, modal, panel, symbolLabel } from "./ui.js";
import { overview, fetchStock, fetchConceptMembers, isAbortError } from "./api.js";
import { go, currentRequest, isCurrentRequest, isCurrentRefresh } from "./router.js";
import { buildChanlunCopyText } from "./chanlun_copy.js";
import { sortedConceptMembers } from "./concepts.js";
import { applySplitWidths } from "./splitter.js";
let stockNavCtx={rows:[],levels:[],levelLabels:{},buyPointLabels:{}};
let detailContext=null;
let stockActiveLevel="daily";
let stockChartPreset=null;
let stockLayers=["chanlun"];
let detailRequest=0;
let detailAbort=null;
let copyRequest=0, copyAbort=null;
let shotRequest=0, shotAbort=null;
let pageSignal=null;
// 面板元数据（level / DOM / 当前 series）；实例创建、数据更新、销毁统一经 LadderChart.mount/update/destroy。
const chartEntries=new Map();
let chartSeries={}, chartLink=null, chartSymbol=null, chartSwitchRequest=0, chartSwitchAbort=null;
function linkSignals(controller, signals) {
  const list=Array.isArray(signals)?signals:[signals];
  for(const source of list) {
    if(!source)continue;
    if(source.aborted)controller.abort();
    else source.addEventListener("abort",()=>controller.abort(),{once:true});
  }
}
export function stockNavRows() { return stockNavCtx.rows; }
export function cancelDetail() {
  ++detailRequest;
  detailAbort?.abort();
  cancelCopy();
  cancelShot();
  ++chartSwitchRequest;
  chartSwitchAbort?.abort();
}
export async function loadStockPage(id, {signal, context}={}) {
  pageSignal=signal;
  if(context && context.rows?.length) {
    stockNavCtx={rows:context.rows.slice(),levels:(context.levels||[]).slice(),
      levelLabels:context.levelLabels||{},buyPointLabels:context.buyPointLabels||{}};
  }
  const needsNav=context===null || !stockNavCtx.rows.length ||
    (state.symbol && !stockNavCtx.rows.some(r=>r.symbol===state.symbol));
  if(needsNav) {
    const d=await overview("stocks", {}, {signal});
    if(!isCurrentRequest(id))return;
    stockNavCtx={rows:d.rows||[],levels:d.levels||[],levelLabels:d.levelLabels||{},buyPointLabels:d.buyPointLabels||{}};
  } else if(!stockNavCtx.levels.length) {
    try {
      const d=await overview("stocks", {}, {signal});
      if(!isCurrentRequest(id))return;
      stockNavCtx.levels=d.levels||[];
      stockNavCtx.levelLabels=d.levelLabels||{};
      stockNavCtx.buyPointLabels=d.buyPointLabels||{};
    } catch(error) {
      if(isAbortError(error) || !isCurrentRequest(id))return;
    }
  }
  if (!state.symbol) {
    if (!stockNavCtx.rows.length) { $("view").innerHTML='<div class="empty">暂无本地股票数据</div>';return; }
    go("stock",stockNavCtx.rows[0].symbol);return;
  }
  const detailCtx=Object.assign({},stockNavCtx,{symbol:state.symbol,level:context?.level||null});
  await loadDetail(id, false, detailCtx, signal, {refresh:false});
}
export async function refreshStockPage(id, {signal}={}) {
  if(!isCurrentRefresh(id) || state.page!=="stock" || !state.symbol)return;
  const detailCtx=Object.assign({},stockNavCtx,{symbol:state.symbol});
  await loadDetail(currentRequest(), false, detailCtx, [pageSignal, signal], {refresh:true});
}
function cancelCopy() {
  ++copyRequest;
  copyAbort?.abort();
  copyAbort=null;
  const button=$("copy-chanlun");
  if(button){button.disabled=false;button.textContent="复制缠论数据";}
}
async function copyChanlun() {
  const button=$("copy-chanlun"), symbol=state.symbol;
  if(!button)return;
  const request=++copyRequest;
  copyAbort?.abort();
  const controller=new AbortController();
  copyAbort=controller;
  const signal=controller.signal;
  const levels=stockLevels();
  const active=()=>request===copyRequest && copyAbort===controller &&
    symbol===state.symbol && button.isConnected;
  button.disabled=true;button.textContent="生成中…";
  try {
    const d=await fetchStock(symbol, levels, true, false, {signal});
    if(!active())return;
    if(!d.factsCard)throw new Error("没有可复制的缠论事实卡");
    const cardText=buildChanlunCopyText(d.factsCard, detailContext?.levelLabels || {});
    const text=(d.factsPrompt ? d.factsPrompt + "\n\n" : "") + cardText;
    try {
      if(!active())return;
      await navigator.clipboard.writeText(text);
    }
    catch(err) {
      if(!active())return;
      const input=document.createElement("textarea");input.value=text;
      input.style.position="fixed";input.style.opacity="0";document.body.appendChild(input);input.select();
      const copied=document.execCommand("copy");input.remove();
      if(!copied) {
        if(!active())return;
        modal("缠论数据",'<p class="muted">自动复制失败，请选中以下内容手动复制。</p>'+
          '<textarea class="dialog-workspace dialog-copy" aria-label="缠论数据" readonly>'+esc(text)+'</textarea>');return;
      }
    }
    if(!active())return;
    button.textContent="已复制";
  } catch(e) {
    if(isAbortError(e))return;
    if(active())modal("复制缠论数据",message(e));
  }
  finally {
    if(copyAbort===controller)copyAbort=null;
    if(request===copyRequest && symbol===state.symbol && button.isConnected) {
      button.disabled=false;
      setTimeout(()=>{if(button.isConnected && request===copyRequest)button.textContent="复制缠论数据";},1600);
    }
  }
}
function cancelShot() {
  ++shotRequest;
  shotAbort?.abort();
  shotAbort=null;
  const button=$("copy-shot");
  if(button){button.disabled=false;button.textContent="复制截图";}
}
async function copyChartShot() {
  const button=$("copy-shot"), symbol=state.symbol;
  if(!button || button.disabled)return;
  const request=++shotRequest;
  shotAbort?.abort();
  const controller=new AbortController();
  shotAbort=controller;
  const signal=controller.signal;
  const active=()=>request===shotRequest && shotAbort===controller &&
    symbol===state.symbol && button.isConnected;
  button.disabled=true;button.textContent="生成中…";
  let status="";
  try {
    const d=await fetchStock(symbol, ["daily","60m"], false, false, {signal});
    if(!active())return;
    const W=1000, H=260, HEAD=30, GAP=8;
    const labels=detailContext?.levelLabels || stockNavCtx.levelLabels || {};
    const charts=[];
    for(const lv of ["daily","60m"]) {
      const raw=d?.series?.[lv]?.bars;
      const bars=Array.isArray(raw)?raw:[];
      const slice=bars.slice(-200);
      if(!slice.length)continue;
      const canvas=window.LadderChart?.screenshot?.({bars:slice, level:lv, width:W, height:H});
      if(!canvas)continue;
      const last=slice[slice.length-1];
      charts.push({
        canvas,
        title: symbol+" · "+levelLabel(labels,lv)+"（"+lv+"） · 最近 "+slice.length+
          " 根 · 截至 "+String(last.ts||"").slice(0,10)
      });
    }
    if(!charts.length)throw new Error("没有可复制的 K 线图");
    if(!navigator.clipboard?.write || !window.ClipboardItem)throw new Error("当前浏览器不支持复制图片");
    const out=document.createElement("canvas");
    const unit=HEAD+H;
    out.width=W;
    out.height=charts.length*unit+(charts.length-1)*GAP;
    const octx=out.getContext("2d");
    const css=getComputedStyle(document.documentElement);
    const bg=css.getPropertyValue("--surface").trim()||"#ffffff";
    const ink=css.getPropertyValue("--ink").trim()||"#111827";
    octx.fillStyle=bg;octx.fillRect(0,0,out.width,out.height);
    charts.forEach((c,idx)=>{
      const y=idx*(unit+GAP);
      octx.fillStyle=bg;octx.fillRect(0,y,W,HEAD);
      octx.fillStyle=ink;
      octx.font='bold 14px -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
      octx.textAlign="left";octx.textBaseline="middle";
      octx.fillText(c.title,12,y+HEAD/2);
      octx.drawImage(c.canvas,0,y+HEAD,W,H);
    });
    const blob=await new Promise((resolve,reject)=>{
      out.toBlob(b=>b?resolve(b):reject(new Error("生成图片失败")),"image/png");
    });
    await navigator.clipboard.write([new ClipboardItem({"image/png":blob})]);
    if(!active())return;
    status="已复制";
  } catch(e) {
    if(isAbortError(e))return;
    if(active()){status="复制失败";modal("复制截图",message(e));}
  } finally {
    if(shotAbort===controller)shotAbort=null;
    if(request===shotRequest && symbol===state.symbol && button.isConnected) {
      button.disabled=false;
      button.textContent=status||"复制截图";
      setTimeout(()=>{if(button.isConnected && request===shotRequest)button.textContent="复制截图";},1600);
    }
  }
}
function profileSection(p) {
  if(!p)return "";
  const list=(title,items)=>items?.length?'<div><h3>'+title+'</h3><ul>'+items.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul></div>':"";
  return panel("公司业务",'<div class="profile-body"><b>'+esc(p.role||"")+'</b><p>'+esc(p.oneLiner||"")+'</p>'+
    '<div class="grid">'+list("催化剂",p.catalysts)+list("风险",p.risks)+'</div>'+
    (p.howToThink?'<p><b>复盘视角</b> · '+esc(p.howToThink)+'</p>':"")+
    (p.peers?.length?'<div class="toolbar">同业 '+p.peers.map(x=>'<button data-peer="'+esc(x)+'">'+esc(symbolLabel(x))+'</button>').join("")+'</div>':"")+'</div>',"","profile-panel");
}
const chartPresets={
  quadA:["weekly","daily","2h","30m"],quadB:["weekly","daily","4h","60m"]
};
function stockLevels() {
  const levels=detailContext?.levels || stockNavCtx.levels;
  return levels?.length ? levels : [stockActiveLevel];
}
function chartLevels() {
  if(stockChartPreset==="all")return stockLevels();
  return chartPresets[stockChartPreset]||[stockActiveLevel];
}
function displayedChartLevels() {
  const levels=stockLevels();
  const selected=chartLevels().filter(l=>levels.includes(l));
  return selected.length?selected:[stockActiveLevel];
}
function renderNav(options={}) {
  const host=$("nav-list");if(!host)return;
  const ensureSelected=options.ensureSelected!==false;
  const scrollTop=host.scrollTop;
  const rows=stockNavCtx.rows||[];
  host.innerHTML=rows.map(r=>{
    const code=symbolLabel(r.symbol), name=r.name && r.name!==r.symbol && r.name!==code ? r.name : "";
    return '<button data-nav-stock="'+esc(r.symbol)+'" title="'+esc(code+(name?" "+name:""))+'" class="'+(r.symbol===state.symbol?"selected":"")+'">'+
      '<span class="stock-nav-identity"><span>'+esc(code)+'</span>'+(name?'<small class="muted">'+esc(name)+'</small>':"")+
      '</span><span class="'+tone(r.change)+'">'+pct(r.change)+'</span></button>';
  }).join("")||'<div class="empty">没有符合条件的股票</div>';
  const count=$("nav-count");
  if(count)count.textContent=rows.length+" 只";
  if(!ensureSelected) {
    host.scrollTop=scrollTop;
    return;
  }
  const selected=host.querySelector(".selected");
  if(selected) {
    const rect=selected.getBoundingClientRect(),box=host.getBoundingClientRect();
    if(rect.top<box.top)host.scrollTop-=box.top-rect.top;
    else if(rect.bottom>box.bottom)host.scrollTop+=rect.bottom-box.bottom;
  }
}
function identityHtml(symbol, displayName, concepts) {
  const code=symbolLabel(symbol);
  return '<h1 id="detail-title">'+esc(code)+
    (displayName && displayName!==symbol && displayName!==code?' <small>'+esc(displayName)+'</small>':"")+'</h1>'+
    ((concepts||[]).length?'<div class="stock-detail-concepts" aria-label="所属板块">'+
      concepts.map(c=>'<button data-go-concept="'+esc(c)+'">'+esc(c)+'</button>').join("")+'</div>':"");
}
function priceContentHtml(q) {
  return '<span class="detail-metric"><small>最新价</small> '+fmt(q.price)+'</span> '+
    '<span class="detail-metric"><small>涨跌</small> <b class="'+tone(q.change)+'">'+pct(q.change)+'</b></span> '+
    '<span class="detail-metric"><small>RS</small> '+fmt(q.rs,0)+'</span>';
}
function timesHtml(q) {
  return '<span>行情时间 '+esc(displayTime(q.priceAsOf))+'</span><span>RS 日期 '+esc(q.rsAsOf||"—")+'</span>';
}
function tfPickerHtml(levels, labels) {
  return levels.map(l=>'<button data-chart-level="'+esc(l)+'" class="'+(l===stockActiveLevel && !stockChartPreset?"active":"")+'">'+esc(levelLabel(labels,l))+'</button>').join("");
}
function presetOptionsHtml(labels) {
  return Object.entries({"quadA":chartPresets.quadA,"quadB":chartPresets.quadB,"all":null}).map(([k,ls])=>
    '<option value="'+k+'" '+(stockChartPreset===k?"selected":"")+'>'+esc(ls?ls.map(l=>levelLabel(labels,l)).join(" / "):"全部周期")+'</option>').join("");
}
function bindDetailControls() {
  const preset=$("chart-preset");
  if(preset)preset.onchange=e=>{stockChartPreset=e.target.value||null;switchCharts();};
  const copy=$("copy-chanlun");
  if(copy)copy.onclick=copyChanlun;
  const shot=$("copy-shot");
  if(shot)shot.onclick=copyChartShot;
  const fullscreen=document.querySelector(".chart-fullscreen");
  if(fullscreen)fullscreen.onclick=()=>toggleChartFullscreen(fullscreen);
  document.querySelectorAll("[data-layer]").forEach(el=>el.onchange=()=>{
    const set=new Set(stockLayers);el.checked?set.add(el.dataset.layer):set.delete(el.dataset.layer);
    stockLayers=[...set];
    for(const entry of chartEntries.values()) {
      if(!entry.host?.isConnected)continue;
      updateChartEntry(entry, chartSeries[entry.level]||entry.series||{}, !!entry.multi);
    }
    if(el.dataset.layer==="chanlun")switchCharts();
  });
}
export async function loadDetail(id, inline=false, context=null, signals=null, options={}) {
  const refresh=!!options.refresh;
  const requestId=++detailRequest;
  detailAbort?.abort();
  cancelCopy();
  cancelShot();
  ++chartSwitchRequest;chartSwitchAbort?.abort();
  const controller=new AbortController();
  detailAbort=controller;
  linkSignals(controller, signals);
  const ctx=context || stockNavCtx;
  detailContext=ctx;
  if(context?.level){stockActiveLevel=context.level;stockChartPreset=null;}
  const host=inline?$("inline-detail"):$("view");
  if(!host)return;
  const existingLayout=host.querySelector(".detail-layout");
  const symbol=ctx.symbol || state.symbol;
  const preserve=refresh && !!existingLayout && host.isConnected && chartSymbol===symbol;
  if(!preserve && !existingLayout && inline)host.innerHTML='<div class="empty">正在加载 K 线…</div>';
  if(existingLayout)existingLayout.querySelector(".detail-main")?.setAttribute("aria-busy","true");
  const matches=ctx.rows||[];
  const levels=ctx.levels?.length?ctx.levels:[stockActiveLevel];
  const selected=chartLevels().filter(l=>levels.includes(l));
  const wanted=selected.length?selected:[stockActiveLevel];
  let d;
  try {
    d=await fetchStock(symbol, wanted, false, stockLayers.includes("chanlun"), {signal:controller.signal});
  } catch(error) {
    if(isAbortError(error))return;
    if(isCurrentRequest(id) && requestId===detailRequest && host.isConnected) {
      existingLayout?.querySelector(".detail-main")?.removeAttribute("aria-busy");
      if(existingLayout)existingLayout.querySelector(".detail-main").insertAdjacentHTML("afterbegin",message(error));
      else host.innerHTML=message(error);
    }
    return;
  }
  if(!isCurrentRequest(id) || requestId!==detailRequest || !host.isConnected)return;
  existingLayout?.querySelector(".detail-main")?.removeAttribute("aria-busy");
  // 必须在 destroyAll / 替换 DOM 之前读：这两步会让文档变矮，浏览器把滚动位置夹小
  const scrollY=window.scrollY;
  if(!preserve) {
    window.LadderChart?.destroyAll();
    chartEntries.clear();
    chartLink=window.LadderChart?.createLink?.() || null;
    chartSeries=d.series||{};
    chartSymbol=symbol;
  } else {
    chartSeries=Object.assign({},chartSeries,d.series||{});
  }
  const q=d.quote||{}, series=chartSeries[stockActiveLevel]||{};
  const navHas=matches.some(r=>r.symbol===symbol);
  const last=series.bars?.at(-1);
  const displayName=q.name||d.profile?.name||"";
  const labels=ctx.levelLabels||{};
  if(!preserve) {
    const markup=(inline?'<div class="detail-layout inline-chart">':'<div class="detail-layout split"><aside class="panel"><div class="panel-head"><h2>股票导航</h2><span class="muted"><span id="nav-count">'+matches.length+' 只</span> · ↑ ↓ 切换</span></div>'+
      (!navHas?'<div class="muted toolbar">当前股票不在导航结果中</div>':"")+
      '<div class="stock-nav" id="nav-list"></div></aside>'+
      '<div class="splitter" role="separator" aria-orientation="vertical" tabindex="0" aria-label="拖动调整导航栏宽度" data-splitter="detail"></div>')+'<div class="detail-main"><section class="panel">'+
      '<div class="panel-head stock-detail-head"><div class="stock-detail-identity">'+identityHtml(symbol,displayName,q.concepts||[])+'</div>'+
      '<div class="stock-detail-actions"><button id="copy-chanlun" type="button">复制缠论数据</button><button id="copy-shot" type="button" title="复制日线 + 60分钟各最近 200 根纯 K 线（含标的与周期标题），拼成一张图片">复制截图</button></div></div>'+
      '<div class="stock-detail-summary"><div id="detail-price">'+priceContentHtml(q)+'</div>'+
      '<div class="stock-detail-times">'+timesHtml(q)+'</div></div>'+
      '<div class="toolbar chart-tools"><div class="tf-picker">'+tfPickerHtml(levels,labels)+'</div>'+
      '<select id="chart-preset" aria-label="多周期"><option value="">多周期</option>'+presetOptionsHtml(labels)+'</select>'+
      [["ladder","蓝黄梯 / CD"],["chanlun","缠论"],["macd","MACD"],["relspy","相对SPY"]].map(([l,text])=>'<label class="switch"><input type="checkbox" data-layer="'+l+'" '+(stockLayers.includes(l)?"checked":"")+'>'+text+'</label>').join("")+
      '<span id="chart-switch-status" role="status" hidden></span>'+
      '<button type="button" class="chart-fullscreen" aria-label="全屏" title="全屏">'+FULLSCREEN_ICON+'</button></div>'+
      '<div class="stats chart-facts" '+(stockChartPreset||!last?'hidden':'')+'>'+barFacts(last)+'</div>'+
      '<div class="chart-grid '+(stockChartPreset?"multi":"")+'"></div></section>'+
      '<div id="profile-slot">'+profileSection(d.profile)+'</div></div></div>';
    const keepNav=!inline && existingLayout?.querySelector(":scope > aside");
    if(keepNav) {
      const template=document.createElement("template");
      template.innerHTML=markup;
      existingLayout.querySelector(".detail-main").replaceWith(template.content.querySelector(".detail-main"));
    } else host.innerHTML=markup;
    applySplitWidths(host);
    bindDetailControls();
    if(keepNav) {
      document.querySelectorAll("#nav-list [data-nav-stock]").forEach(button=>{
        button.classList.toggle("selected",button.dataset.navStock===symbol);
      });
    } else renderNav();
  } else {
    const identity=existingLayout.querySelector(".stock-detail-identity");
    if(identity)identity.innerHTML=identityHtml(symbol,displayName,q.concepts||[]);
    const price=existingLayout.querySelector("#detail-price");
    if(price)price.innerHTML=priceContentHtml(q);
    const times=existingLayout.querySelector(".stock-detail-times");
    if(times)times.innerHTML=timesHtml(q);
    const profileSlot=existingLayout.querySelector("#profile-slot");
    if(profileSlot)profileSlot.innerHTML=profileSection(d.profile);
    const picker=existingLayout.querySelector(".tf-picker");
    if(picker)picker.innerHTML=tfPickerHtml(levels,labels);
    const presetSel=existingLayout.querySelector("#chart-preset");
    if(presetSel)presetSel.innerHTML='<option value="">多周期</option>'+presetOptionsHtml(labels);
    bindDetailControls();
    const navHost=$("nav-list");
    const navScroll=navHost?.scrollTop||0;
    if(navHost)renderNav({ensureSelected:false});
    if(navHost)navHost.scrollTop=navScroll;
  }
  syncChartPanels(wanted, !!stockChartPreset, preserve);
  if(!inline && window.scrollY!==scrollY)window.scrollTo(0,scrollY);
  attachConceptContext(q.concepts||[], symbol, requestId, controller.signal);
}
// K 线图全屏：全屏的是图表所在的 section.panel（标题/价格/工具栏/K线图，不含下方公司业务）。
// 走浏览器原生 Fullscreen API，ESC 由浏览器原生退出；fullscreenchange 同步按钮图标。
const FULLSCREEN_ICON='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/></svg>';
const EXIT_FULLSCREEN_ICON='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"/></svg>';
function toggleChartFullscreen(button) {
  if(document.fullscreenElement){document.exitFullscreen?.();return;}
  const target=button.closest("section.panel");
  if(!target?.requestFullscreen)return;
  target.requestFullscreen().catch(error=>console.warn("[chart] 无法进入全屏",error));
}
function syncChartFullscreenButtons() {
  const active=document.fullscreenElement;
  document.querySelectorAll(".chart-fullscreen").forEach(button=>{
    const on=!!active && button.closest("section.panel")===active;
    button.innerHTML=on?EXIT_FULLSCREEN_ICON:FULLSCREEN_ICON;
    const label=on?"退出全屏":"全屏";
    button.title=label;
    button.setAttribute("aria-label",label);
  });
}
document.addEventListener("fullscreenchange",syncChartFullscreenButtons);
function ensureChartEntry(level) {
  let entry=chartEntries.get(level);
  if(entry && entry.host?.isConnected)return entry;
  if(entry) {
    window.LadderChart?.destroy(entry.host);
    entry.panel?.remove();
    chartEntries.delete(level);
  }
  const panel=document.createElement("section");
  panel.className="chart-panel";
  panel.innerHTML='<div class="chart-host"></div>';
  const host=panel.querySelector(".chart-host");
  host.dataset.chartHost=level;
  entry={level,host,panel,series:null,multi:null,rendered:false};
  chartEntries.set(level,entry);
  return entry;
}
function updateChartEntry(entry, sd, multi) {
  try {
    window.LadderChart.update(entry.host,{bars:sd.bars||[],level:entry.level,link:chartLink,layers:chartLayers(sd),panes:chartPanes(sd),multi});
    entry.series=sd;
    entry.multi=multi;
    entry.rendered=true;
    entry.host.removeAttribute("aria-busy");
  } catch(error) {
    window.LadderChart?.destroy(entry.host);
    entry.host.innerHTML=message(error);
    entry.series=sd;
    entry.multi=multi;
    entry.rendered=false;
  }
}
function syncChartPanels(wanted, multi, forceData=false) {
  const grid=document.querySelector(".detail-main .chart-grid");
  if(!grid)return;
  grid.classList.toggle("multi",multi);
  for(const [level,entry] of [...chartEntries]) {
    if(wanted.includes(level))continue;
    window.LadderChart?.destroy(entry.host);
    entry.panel?.remove();
    chartEntries.delete(level);
  }
  for(const level of wanted) {
    const entry=ensureChartEntry(level);
    const sd=chartSeries[level]||{};
    grid.appendChild(entry.panel);
    const changed=entry.series!==sd;
    if(changed || entry.multi!==multi || forceData || !entry.rendered) {
      updateChartEntry(entry, sd, multi);
    }
  }
  const facts=document.querySelector(".detail-main .chart-facts");
  const last=chartSeries[stockActiveLevel]?.bars?.at(-1);
  if(facts){facts.hidden=multi||!last;facts.innerHTML=barFacts(last);}
  document.querySelectorAll(".tf-picker [data-chart-level]").forEach(el=>{
    el.classList.toggle("active",!multi && el.dataset.chartLevel===stockActiveLevel);
  });
  const presetSel=$("chart-preset");
  if(presetSel)presetSel.value=stockChartPreset||"";
}
// 个股页所属板块上下文：板块名次取自同一份 overview("concepts")，组内名次按成员行已给的 RS 枚举位置。
async function attachConceptContext(concepts, symbol, requestId, signal) {
  const buttons=[...document.querySelectorAll(".stock-detail-concepts button")];
  if(!buttons.length)return;
  let conceptOverview;
  try {conceptOverview=await overview("concepts", {}, {signal});} catch(e) {return;}
  if(requestId!==detailRequest || signal.aborted)return;
  const rows=conceptOverview.rows||[];
  for(const btn of buttons) {
    const name=btn.dataset.goConcept;
    const row=rows.find(r=>r.name===name);
    if(!row || row.rank==null)continue;
    btn.textContent=name+" #"+row.rank+"/"+rows.length;
    let members;
    try {members=await fetchConceptMembers(name,undefined,{signal});} catch(e) {
      if(isAbortError(e)||signal.aborted)return;
      continue;
    }
    if(requestId!==detailRequest || signal.aborted)return;
    const scored=sortedConceptMembers(members.rows||[]).filter(r=>r.rs!=null);
    const idx=scored.findIndex(r=>r.symbol===symbol);
    if(idx<0)continue;
    btn.textContent=name+" #"+row.rank+"/"+rows.length+" · 组内 "+(idx+1)+"/"+scored.length;
  }
}
function barFacts(last) {
  return last?'<span>开 '+fmt(last.o)+'</span><span>高 '+fmt(last.h)+'</span><span>低 '+fmt(last.l)+'</span><span>收 '+fmt(last.c)+'</span>':"";
}
async function switchCharts() {
  const grid=document.querySelector(".detail-main .chart-grid"), status=$("chart-switch-status");
  if(!grid || !status || chartSymbol!==state.symbol)return;
  chartSwitchAbort?.abort();
  const controller=new AbortController();
  chartSwitchAbort=controller;
  linkSignals(controller, [pageSignal]);
  const request=++chartSwitchRequest;
  const wanted=displayedChartLevels();
  const withChanlun=stockLayers.includes("chanlun");
  const missing=wanted.filter(l=>!Object.hasOwn(chartSeries,l) ||
    (withChanlun && chartSeries[l].bars?.length && !Object.hasOwn(chartSeries[l].indicators||{},"chanlun")));
  status.hidden=!missing.length;
  status.textContent=missing.length?"正在加载周期…":"";
  try {
    if(missing.length) {
      const d=await fetchStock(chartSymbol,missing,false,withChanlun,{signal:controller.signal});
      if(request!==chartSwitchRequest || !grid.isConnected)return;
      chartSeries=Object.assign({},chartSeries,d.series||{});
    }
    if(request!==chartSwitchRequest || !grid.isConnected)return;
    syncChartPanels(wanted, !!stockChartPreset, false);
    status.hidden=true;
  } catch(error) {
    if(isAbortError(error))return;
    if(request===chartSwitchRequest && status.isConnected) {
      status.textContent=error.message;status.hidden=false;
    }
  }
}
function chartLayers(series) {
  return (window.LadderChart?.listIndicators()||[]).filter(x=>stockLayers.includes(x.id)).flatMap(x=>x.build(series));
}
function chartPanes(series) {
  return (window.LadderChart?.listIndicators()||[])
    .filter(x=>stockLayers.includes(x.id) && typeof x.pane==="function")
    .flatMap(x=>{const pane=x.pane(series);return pane?[pane]:[];});
}
export const dataActions = {
  navStock: d => go("stock", d.navStock),
  chartLevel: d => { stockActiveLevel=d.chartLevel; stockChartPreset=null; switchCharts(); },
};
