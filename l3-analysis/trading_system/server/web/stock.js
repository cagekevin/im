"use strict";
// 股票页右侧详情渲染：多周期图、指标开关、复制缠论与截图、公司业务；不再承担独立个股页面壳与导航。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, levelLabel, priceSourceLabel, displayTime, message, modal, symbolLabel, toast, asOfDate, consensusAsOfDate } from "./ui.js";
import { overview, fetchStock, fetchConceptMembers, isAbortError } from "./api.js";
import { isCurrentRequest } from "./router.js";
import { buildChanlunCopyText } from "./chanlun_copy.js";
import { sortedConceptMembers } from "./concepts.js";
const PROFILE_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7"/></svg>';
const COPY_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
const SHOT_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 4v16h16"/><path d="M7 15l4-4 3 2 5-7"/><path d="M16 6h3v3"/></svg>';
let detailContext=null, detailProfile=null;
let playbook=null, activeScene=null, liveStatus={}, planQuote={};
let stockActiveLevel="daily";
let stockChartPreset=null;
const LAYER_STORAGE_KEY="stock-layers";
const STOCK_LAYER_IDS=["ladder","chanlun","macd","relspy","plan"];
const STOCK_LAYER_DEFAULTS=["chanlun","plan"];
function loadStockLayers() {
  try {
    const raw=localStorage.getItem(LAYER_STORAGE_KEY);
    if(raw===null)return [...STOCK_LAYER_DEFAULTS];
    const list=JSON.parse(raw);
    if(!Array.isArray(list))return [...STOCK_LAYER_DEFAULTS];
    return STOCK_LAYER_IDS.filter(id=>list.includes(id));
  } catch { return [...STOCK_LAYER_DEFAULTS]; }
}
function saveStockLayers() {
  try { localStorage.setItem(LAYER_STORAGE_KEY, JSON.stringify(stockLayers)); } catch {}
}
let stockLayers=loadStockLayers();
let detailRequest=0;
let detailAbort=null;
let copyRequest=0, copyAbort=null;
let shotRequest=0, shotAbort=null;
// 面板元数据（level / DOM / 当前 series）；实例创建、数据更新、销毁统一经 LadderChart.mount/update/destroy。
const chartEntries=new Map();
const LAYER_TOGGLES=[["ladder","蓝黄梯 / CD"],["chanlun","缠论"],["macd","MACD"],["relspy","相对SPY"],["plan","剧本"]];
function layerTogglesHtml(plans) {
  return LAYER_TOGGLES.filter(([id])=>id!=="plan"||plans).map(([l,text])=>'<label class="switch"><input type="checkbox" data-layer="'+l+'" '+(stockLayers.includes(l)?"checked":"")+'>'+text+'</label>').join("");
}
let chartSeries={}, chartLink=null, chartSymbol=null, chartSwitchRequest=0, chartSwitchAbort=null;
function linkSignals(controller, signals) {
  const list=Array.isArray(signals)?signals:[signals];
  for(const source of list) {
    if(!source)continue;
    if(source.aborted)controller.abort();
    else source.addEventListener("abort",()=>controller.abort(),{once:true});
  }
}
export function cancelDetail() {
  ++detailRequest;
  detailAbort?.abort();
  cancelCopy();
  cancelShot();
  ++chartSwitchRequest;
  chartSwitchAbort?.abort();
}
function setIconButtonState(button, state, title) {
  if(!button)return;
  button.classList.toggle("busy",state==="busy");
  button.classList.toggle("done",state==="done");
  button.title=title;
  button.setAttribute("aria-label",title);
}
function cancelCopy() {
  ++copyRequest;
  copyAbort?.abort();
  copyAbort=null;
  const button=$("copy-chanlun");
  if(button){button.disabled=false;setIconButtonState(button,"idle","复制缠论数据");}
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
  let succeeded=false;
  button.disabled=true;setIconButtonState(button,"busy","生成中…");
  try {
    const d=await fetchStock(symbol, levels, true, false, {signal,plans:!!detailContext?.plans});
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
          '<textarea class="dialog-copy" aria-label="缠论数据" readonly>'+esc(text)+'</textarea>');return;
      }
    }
    if(!active())return;
    succeeded=true;setIconButtonState(button,"done","已复制");
    toast("已复制缠论数据");
  } catch(e) {
    if(isAbortError(e))return;
    if(active())modal("复制缠论数据",message(e));
  }
  finally {
    if(copyAbort===controller)copyAbort=null;
    if(request===copyRequest && symbol===state.symbol && button.isConnected) {
      button.disabled=false;
      if(!succeeded)setIconButtonState(button,"idle","复制缠论数据");
      else setTimeout(()=>{if(button.isConnected && request===copyRequest)setIconButtonState(button,"idle","复制缠论数据");},1600);
    }
  }
}
function cancelShot() {
  ++shotRequest;
  shotAbort?.abort();
  shotAbort=null;
  const button=$("copy-shot");
  if(button){button.disabled=false;setIconButtonState(button,"idle","复制截图");}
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
  let succeeded=false;
  button.disabled=true;setIconButtonState(button,"busy","生成中…");
  try {
    const d=await fetchStock(symbol, ["daily","60m"], false, false, {signal});
    if(!active())return;
    const W=1000, H=260, HEAD=30, GAP=8;
    const labels=detailContext?.levelLabels || {};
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
    succeeded=true;setIconButtonState(button,"done","已复制");
    toast("已复制截图");
  } catch(e) {
    if(isAbortError(e))return;
    if(active())modal("复制截图",message(e));
  } finally {
    if(shotAbort===controller)shotAbort=null;
    if(request===shotRequest && symbol===state.symbol && button.isConnected) {
      button.disabled=false;
      if(!succeeded)setIconButtonState(button,"idle","复制截图");
      else setTimeout(()=>{if(button.isConnected && request===shotRequest)setIconButtonState(button,"idle","复制截图");},1600);
    }
  }
}
function profileContent(p) {
  if(!p)return "";
  const list=(title,items,cls)=>items?.length?'<section class="profile-section '+cls+'"><h3>'+title+
    '</h3><ul>'+items.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul></section>':"";
  return '<div class="profile-body">'+
    (p.role||p.oneLiner?'<section class="profile-intro"><h3>公司定位</h3>'+(p.role?'<strong>'+esc(p.role)+'</strong>':"")+
      (p.oneLiner?'<p>'+esc(p.oneLiner)+'</p>':"")+'</section>':"")+
    '<div class="profile-columns">'+list("催化剂",p.catalysts,"profile-catalysts")+
      list("风险",p.risks,"profile-risks")+'</div>'+
    (p.howToThink?'<section class="profile-section"><h3>复盘视角</h3><p>'+esc(p.howToThink)+'</p></section>':"")+'</div>';
}
function openProfile() {
  if(!detailProfile)return;
  modal("公司业务 · "+symbolLabel(state.symbol),profileContent(detailProfile),"","dialog-profile","公司定位、催化剂与风险。");
}
const chartPresets={
  quadA:["weekly","daily","2h","30m"],quadB:["weekly","daily","4h","60m"]
};
function stockLevels() {
  const levels=detailContext?.levels;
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
function identityHtml(symbol, displayName, concepts) {
  const code=symbolLabel(symbol);
  return '<h1 id="detail-title">'+esc(code)+
    (displayName && displayName!==symbol && displayName!==code?' <small>'+esc(displayName)+'</small>':"")+'</h1>'+
    ((concepts||[]).length?'<div class="stock-detail-concepts" aria-label="所属板块">'+
      concepts.map(c=>'<button data-go-concept="'+esc(c)+'">'+esc(c)+'</button>').join("")+'</div>':"");
}
function priceContentHtml(q) {
  const title=esc('行情时间 '+displayTime(q.priceAsOf)+' · RS 日期 '+(q.rsAsOf||"—"));
  const baselineDate=consensusAsOfDate(detailContext?.rows||[]);
  const date=asOfDate(q.priceAsOf);
  const warn=baselineDate && date!==baselineDate
    ?'<span class="date-warn" title="'+esc('行情时间 '+displayTime(q.priceAsOf))+'">'+esc(date?date.slice(5):"无行情")+'</span>':"";
  return '<span class="detail-metric" title="'+title+'"><small>最新价</small> '+fmt(q.price)+warn+'</span> '+
    '<span class="detail-metric" title="'+title+'"><small>涨跌</small> <b class="'+tone(q.change)+'">'+pct(q.change)+'</b></span> '+
    '<span class="detail-metric" title="'+title+'"><small>RS</small> '+fmt(q.rs,0)+'</span>';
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
  const profileButton=$("profile-button");
  if(profileButton)profileButton.onclick=openProfile;
  const fullscreen=document.querySelector(".chart-fullscreen");
  if(fullscreen)fullscreen.onclick=()=>toggleChartFullscreen(fullscreen);
  document.querySelectorAll("[data-layer]").forEach(el=>el.onchange=()=>{
    const set=new Set(stockLayers);el.checked?set.add(el.dataset.layer):set.delete(el.dataset.layer);
    stockLayers=[...set];
    saveStockLayers();
    for(const entry of chartEntries.values()) {
      if(!entry.host?.isConnected)continue;
      updateChartEntry(entry, chartSeries[entry.level]||entry.series||{}, !!entry.multi);
    }
    if(el.dataset.layer==="chanlun")switchCharts();
  });
}
export async function loadDetail(id, context, signals=null, options={}) {
  const refresh=!!options.refresh;
  const requestId=++detailRequest;
  detailAbort?.abort();
  cancelCopy();
  cancelShot();
  ++chartSwitchRequest;chartSwitchAbort?.abort();
  const controller=new AbortController();
  detailAbort=controller;
  linkSignals(controller, signals);
  detailContext=context;
  if(context?.level){stockActiveLevel=context.level;stockChartPreset=null;}
  const host=$("inline-detail");
  if(!host)return;
  const existingLayout=host.querySelector(".detail-layout");
  const symbol=context.symbol || state.symbol;
  const preserve=refresh && !!existingLayout && host.isConnected && chartSymbol===symbol;
  if(!preserve && !existingLayout)host.innerHTML='<div class="empty">正在加载 K 线…</div>';
  if(existingLayout)existingLayout.querySelector(".detail-main")?.setAttribute("aria-busy","true");
  const levels=context.levels?.length?context.levels:[stockActiveLevel];
  if(!levels.includes(stockActiveLevel)){stockActiveLevel=levels.includes("daily")?"daily":levels[0];stockChartPreset=null;}
  const selected=chartLevels().filter(l=>levels.includes(l));
  const wanted=selected.length?selected:[stockActiveLevel];
  let d;
  try {
    d=await fetchStock(symbol, wanted, false, stockLayers.includes("chanlun"), {signal:controller.signal,plans:!!context.plans});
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
  if(!preserve)activeScene=null;
  playbook=context.plans?d.playbook:null;
  liveStatus=d.liveStatus||{};planQuote=q;
  if(!playbook?.scenes?.some(x=>x.rank===activeScene))activeScene=playbook?.scenes?.[0]?.rank??null;
  const displayName=q.name||d.profile?.name||"";
  const labels=context.levelLabels||{};
  detailProfile=d.profile||null;
  if(!preserve) {
    const profileButton='<button id="profile-button" type="button" class="icon-button"'+
      (detailProfile?' title="公司业务" aria-label="公司业务"':" hidden title=\"公司业务\" aria-label=\"公司业务\"")+'>'+PROFILE_ICON+'</button>';
    const markup='<div class="detail-layout inline-chart"><div class="detail-main"><section class="panel">'+
      (context.plans?'<div id="plan-scenarios" role="tablist" aria-label="剧本"></div>':'')+
      '<div class="panel-head stock-detail-head"><div class="stock-detail-identity">'+identityHtml(symbol,displayName,q.concepts||[])+'</div>'+
      '<div class="stock-detail-quote"><div id="detail-price">'+priceContentHtml(q)+'</div></div>'+
      '<div class="stock-detail-actions">'+profileButton+'<button id="copy-chanlun" type="button" class="icon-button" title="复制缠论数据" aria-label="复制缠论数据">'+COPY_ICON+'</button><button id="copy-shot" type="button" class="icon-button" title="复制日线 + 60分钟各最近 200 根纯 K 线（含标的与周期标题），拼成一张图片" aria-label="复制截图">'+SHOT_ICON+'</button></div></div>'+
      (context.plans?'<div id="plan-scene-info"></div>':'')+
      '<div class="toolbar chart-tools"><div class="tf-picker">'+tfPickerHtml(levels,labels)+'</div>'+
      '<select id="chart-preset" aria-label="多周期"><option value="">多周期</option>'+presetOptionsHtml(labels)+'</select>'+
      layerTogglesHtml(!!context.plans)+
      '<span id="chart-switch-status" role="status" hidden></span>'+
      '<button type="button" class="icon-button chart-fullscreen" aria-label="全屏" title="全屏">'+FULLSCREEN_ICON+'</button></div>'+
      '<div class="chart-stage"><div class="chart-grid '+(stockChartPreset?"multi":"")+'"></div></div></section></div></div>';
    host.innerHTML=markup;
    bindDetailControls();
  } else {
    const identity=existingLayout.querySelector(".stock-detail-identity");
    if(identity)identity.innerHTML=identityHtml(symbol,displayName,q.concepts||[]);
    const price=existingLayout.querySelector("#detail-price");
    if(price)price.innerHTML=priceContentHtml(q);
    const profileButton=existingLayout.querySelector("#profile-button");
    if(profileButton){profileButton.hidden=!detailProfile;profileButton.title="公司业务";profileButton.setAttribute("aria-label","公司业务");}
    const picker=existingLayout.querySelector(".tf-picker");
    if(picker)picker.innerHTML=tfPickerHtml(levels,labels);
    const presetSel=existingLayout.querySelector("#chart-preset");
    if(presetSel)presetSel.innerHTML='<option value="">多周期</option>'+presetOptionsHtml(labels);
    bindDetailControls();
  }
  renderPlanScenes();
  syncChartPanels(wanted, !!stockChartPreset, preserve);
  if(!context.plans)attachConceptContext(q.concepts||[], symbol, requestId, controller.signal);
}
// K 线图全屏：全屏的是图表所在的 section.panel（标题/价格/工具栏/K线图，不含浮层）。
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
    window.LadderChart.update(entry.host,{bars:sd.bars||[],level:entry.level,link:chartLink,layers:chartLayers(sd),panes:chartPanes(sd),priceLines:planLines(),multi});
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
  document.querySelectorAll(".tf-picker [data-chart-level]").forEach(el=>{
    el.classList.toggle("active",!multi && el.dataset.chartLevel===stockActiveLevel);
  });
  const presetSel=$("chart-preset");
  if(presetSel)presetSel.value=stockChartPreset||"";
}
// 股票页详情所属板块上下文：板块名次取自同一份 overview("concepts")，组内名次按成员行已给的 RS 枚举位置。
async function attachConceptContext(concepts, symbol, requestId, signal) {
  const buttons=[...document.querySelectorAll(".stock-detail-concepts button")];
  if(!buttons.length)return;
  let conceptOverview;
  try {conceptOverview=await overview("concepts", {}, {signal});} catch(e) {return;}
  if(requestId!==detailRequest || signal.aborted)return;
  const rows=conceptOverview.rows||[];
  for(const btn of buttons) {
    const name=btn.dataset.goConcept;
    btn.textContent=name;
    const row=rows.find(r=>r.name===name);
    if(!row || row.rank==null)continue;
    const rankText=name+" #"+row.rank+"/"+rows.length;
    btn.title=rankText;btn.setAttribute("aria-label",rankText);
    let members;
    try {members=await fetchConceptMembers(name,undefined,{signal});} catch(e) {
      if(isAbortError(e)||signal.aborted)return;
      continue;
    }
    if(requestId!==detailRequest || signal.aborted)return;
    const scored=sortedConceptMembers(members.rows||[]).filter(r=>r.rs!=null);
    const idx=scored.findIndex(r=>r.symbol===symbol);
    if(idx<0)continue;
    const full=rankText+" · 组内 "+(idx+1)+"/"+scored.length;
    btn.title=full;btn.setAttribute("aria-label",full);
  }
}
async function switchCharts() {
  const grid=document.querySelector(".detail-main .chart-grid"), status=$("chart-switch-status");
  if(!grid || !status || chartSymbol!==state.symbol)return;
  chartSwitchAbort?.abort();
  const controller=new AbortController();
  chartSwitchAbort=controller;
  linkSignals(controller, [detailAbort?.signal]);
  const request=++chartSwitchRequest;
  const wanted=displayedChartLevels();
  const withChanlun=stockLayers.includes("chanlun");
  const missing=wanted.filter(l=>!Object.hasOwn(chartSeries,l) ||
    (withChanlun && chartSeries[l].bars?.length && !Object.hasOwn(chartSeries[l].indicators||{},"chanlun")));
  status.hidden=!missing.length;
  status.textContent=missing.length?"正在加载周期…":"";
  try {
    if(missing.length) {
      const d=await fetchStock(chartSymbol,missing,false,withChanlun,{signal:controller.signal,plans:!!detailContext?.plans});
      liveStatus={...liveStatus,...(d.liveStatus||{})};
      if(request!==chartSwitchRequest || !grid.isConnected)return;
      chartSeries=Object.assign({},chartSeries,d.series||{});
    }
    if(request!==chartSwitchRequest || !grid.isConnected)return;
    syncChartPanels(wanted, !!stockChartPreset, false);
    renderPlanScenes();
    status.hidden=true;
  } catch(error) {
    if(isAbortError(error))return;
    if(request===chartSwitchRequest && status.isConnected) {
      status.textContent=error.message;status.hidden=false;
    }
  }
}
function selectedScene() {return playbook?.scenes?.find(x=>x.rank===activeScene);}
function rrText(value) {return Number.isFinite(value)?value.toFixed(2)+"R":"—";}
let planTipEl=null, planTipTimer=0;
function planTipNode() {
  if(!planTipEl||!planTipEl.isConnected) {
    planTipEl=document.createElement("div");
    planTipEl.className="plan-tip";
    planTipEl.setAttribute("role","tooltip");
    planTipEl.hidden=true;
    document.body.appendChild(planTipEl);
    planTipEl.addEventListener("mouseenter",()=>clearTimeout(planTipTimer));
    planTipEl.addEventListener("mouseleave",hidePlanTip);
  }
  return planTipEl;
}
function hidePlanTip() {
  clearTimeout(planTipTimer);
  if(planTipEl)planTipEl.hidden=true;
}
function scheduleHidePlanTip() {
  clearTimeout(planTipTimer);
  planTipTimer=setTimeout(hidePlanTip,150);
}
function sceneTipHtml(scene) {
  const meta=[scene.logicLevel?"逻辑周期 "+scene.logicLevel:"",scene.probTag||""].filter(Boolean).join(" · ");
  return '<div class="plan-tip-title">'+esc(planDirectionLabel(scene.dir)+" · "+(scene.title||""))+'</div>'+
    (meta?'<div class="plan-tip-meta">'+esc(meta)+'</div>':"")+
    (scene.why?'<div class="plan-tip-why">'+esc(scene.why)+'</div>':"")+
    (scene.trigger?'<div class="plan-tip-sec"><b>触发条件</b><span>'+esc(scene.trigger)+'</span></div>':"")+
    (scene.note?'<div class="plan-tip-sec"><b>备注</b><span>'+esc(scene.note)+'</span></div>':"");
}
let planTipAnchor=null;
function showPlanTip(anchor,scene) {
  clearTimeout(planTipTimer);
  if(planTipEl&&!planTipEl.hidden&&planTipAnchor===anchor)return;
  const tip=planTipNode();
  tip.innerHTML=sceneTipHtml(scene);
  tip.hidden=false;
  planTipAnchor=anchor;
  const r=anchor.getBoundingClientRect();
  const spaceBelow=window.innerHeight-r.bottom-14, spaceAbove=r.top-14;
  const below=spaceBelow>=200||spaceBelow>=spaceAbove;
  tip.style.maxHeight=Math.max(120,Math.min(Math.round(window.innerHeight*0.7),Math.max(below?spaceBelow:spaceAbove,120)))+"px";
  const w=tip.offsetWidth, h=tip.offsetHeight;
  const left=Math.max(8,Math.min(r.left,window.innerWidth-w-8));
  const top=below?r.bottom+6:Math.max(8,r.top-h-6);
  tip.style.left=left+"px";
  tip.style.top=top+"px";
}
window.addEventListener("scroll",e=>{if(!planTipEl||e.target!==planTipEl)hidePlanTip();},true);
function renderPlanScenes() {
  const host=$("plan-scenarios"), info=$("plan-scene-info");if(!host||!info){hidePlanTip();return;}
  const data=liveStatus[stockActiveLevel]||{};
  const source=priceSourceLabel(planQuote.priceSource);
  const status=data.state==="active"?"已订阅"+(data.barsCount?" · 近期 "+data.barsCount+" 根":"")+(data.coverage?" · "+data.coverage:""):data.reason||"未取得实时K线";
  const scenes=playbook?.scenes||[];
  const signature=scenes.map(x=>x.rank+"|"+x.dir+"|"+(x.dirLabel||x.title)).join("\u0001");
  if(!scenes.length) {
    if(host.dataset.planSig!==""){host.innerHTML='<span class="muted">待发布剧本</span>';host.dataset.planSig="";}
  } else if(host.dataset.planSig!==signature) {
    host.dataset.planSig=signature;
    host.innerHTML=scenes.map(x=>'<button role="tab" aria-selected="'+(activeScene===x.rank)+'" data-plan-scene="'+x.rank+'" data-dir="'+esc(x.dir)+'" aria-label="'+esc(planDirectionLabel(x.dir)+" · "+x.title)+'" class="'+(activeScene===x.rank?'active':'')+'"><span class="plan-tab-dot" aria-hidden="true"></span>'+esc(x.dirLabel||x.title)+'</button>').join("")+(state.symbol?'<a class="plan-doc-link" href="/playbook/'+encodeURIComponent(state.symbol)+'" target="_blank" rel="noopener" title="在新标签页打开完整剧本">完整剧本 ↗</a>':"");
    host.querySelectorAll("button[data-plan-scene]").forEach(btn=>{
      const scene=scenes.find(s=>s.rank===Number(btn.dataset.planScene));
      if(!scene)return;
      btn.addEventListener("mouseenter",()=>showPlanTip(btn,scene));
      btn.addEventListener("mouseleave",scheduleHidePlanTip);
      btn.addEventListener("focus",()=>showPlanTip(btn,scene));
      btn.addEventListener("blur",hidePlanTip);
    });
  }
  host.querySelectorAll("button[data-plan-scene]").forEach(btn=>{
    const on=Number(btn.dataset.planScene)===activeScene;
    btn.classList.toggle("active",on);
    btn.setAttribute("aria-selected",String(on));
  });
  info.innerHTML='<span class="muted" title="'+esc(status)+'">'+esc(source)+' · '+esc(displayTime(planQuote.priceAsOf))+' · '+esc(status)+'</span>';
}
function sceneZones(scene) {
  const zones=new Map();
  for(const level of scene?.price_levels||[]) {
    const roles=Array.isArray(level.roles)?level.roles:[];
    const idx=level.zone??0;
    const zone=zones.get(idx)||{};
    if(roles.includes("zone_low"))zone.low=level.price;
    if(roles.includes("zone_high"))zone.high=level.price;
    zones.set(idx,zone);
  }
  return [...zones.values()].filter(z=>Number.isFinite(z.low)&&Number.isFinite(z.high)&&z.high!==z.low);
}
function planLines() {
  if(!stockLayers.includes("plan"))return [];
  const scene=selectedScene();if(!scene)return [];
  const lines=[];
  const dir=scene.dir, baseColor=planDirectionColor(dir), targetColor=planDirectionColor(dir,"target");
  for(const [i,level] of (scene.price_levels||[]).entries()) {
    if(!Number.isFinite(level.price))continue;
    const roles=Array.isArray(level.roles)?level.roles:[];
    const zoneLow=roles.includes("zone_low"),zoneHigh=roles.includes("zone_high");
    const titles=[];
    if(zoneLow||zoneHigh)titles.push(zoneLow&&zoneHigh?"观察位":"观察区"+(zoneLow?" 下沿":" 上沿"));
    if(roles.includes("entry"))titles.push("参考入场");
    if(roles.includes("stop"))titles.push("结构失效");
    if(roles.includes("target"))titles.push((level.label||"目标")+" · "+rrText(level.planR??level.nominalR)+" → "+rrText(level.remainingR));
    else if(roles.includes("level"))titles.push(level.label||"结构位");
    let color=baseColor,lineStyle=2,lineWidth=1;
    if(roles.includes("stop")){color=planDirectionColor(dir,"stop");lineStyle=3;lineWidth=2;}
    else if(roles.includes("entry")){color=planDirectionColor(dir,"entry");lineStyle=3;lineWidth=2;}
    else if(roles.includes("target"))color=targetColor;
    lines.push({id:"level-"+i,price:level.price,title:titles.join(" / "),color,lineStyle,lineWidth});
    if(roles.includes("target")&&Number.isFinite(level.high))
      lines.push({id:"level-"+i+"-high",price:level.high,title:(level.label||"目标")+" 上沿 · "+rrText(level.planRHigh??level.nominalRHigh)+" → "+rrText(level.remainingRHigh),color:targetColor,lineStyle:2,lineWidth:1});
  }
  return lines;
}
const PLAN_DIRECTIONS={
  long:{label:"多头",line:"--plan-long",entry:"--plan-long-entry",target:"--plan-long-target",stop:"--plan-short"},
  short:{label:"空头",line:"--plan-short",entry:"--plan-short-entry",target:"--plan-short-target",stop:"--plan-long"},
  watch:{label:"观察",line:"--plan-neutral",entry:"--plan-neutral",target:"--plan-neutral-target",stop:"--plan-neutral"}
};
function planDirectionLabel(dir) { return PLAN_DIRECTIONS[dir]?.label || "方向未注明"; }
function planDirectionColor(dir,role="line") {
  const colors=PLAN_DIRECTIONS[dir]||PLAN_DIRECTIONS.watch;
  return colors[role]||colors.line;
}
function chartLayers(series) {
  const layers=(window.LadderChart?.listIndicators()||[]).filter(x=>stockLayers.includes(x.id)).flatMap(x=>x.build(series));
  if(stockLayers.includes("plan")) {
    const scene=selectedScene();
    for(const z of sceneZones(scene))layers.push({kind:"rect",stage:"under",i0:0,i1:(series.bars||[]).length-1,priceHigh:z.high,priceLow:z.low,color:planDirectionColor(scene.dir),fillColor:"--yellow",fillAlpha:0.07,dash:"dotted"});
  }
  return layers;
}
function chartPanes(series) {
  return (window.LadderChart?.listIndicators()||[])
    .filter(x=>stockLayers.includes(x.id) && typeof x.pane==="function")
    .flatMap(x=>{const pane=x.pane(series);return pane?[pane]:[];});
}
export const dataActions = {
  planScene: d => {activeScene=Number(d.planScene);renderPlanScenes();syncChartPanels(displayedChartLevels(),!!stockChartPreset,true);},
  chartLevel: d => { stockActiveLevel=d.chartLevel; stockChartPreset=null; switchCharts(); },
};
