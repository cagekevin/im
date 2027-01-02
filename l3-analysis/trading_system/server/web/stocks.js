"use strict";
// 股票页：列表/排序/行内选中、买点标记、筛选器与列设置弹窗；上下键切股的导航逻辑。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, levelLabel, displayTime, symbolLabel, modal, modalContent, modalActions, dialogToken, message, table, stockLink, spark, asOfDate, consensusAsOfDate } from "./ui.js";
import { fetchStocksList, postConcepts, isAbortError, overview, saveSettings } from "./api.js";
import { currentRequest, isCurrentRequest, isCurrentRefresh, refreshPage, replaceStocksSymbol } from "./router.js";
import { loadDetail, cancelDetail } from "./stock.js";
import { applySplitWidths } from "./splitter.js";
const FILTER_ICON='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 5h18l-7 8v6l-4-2v-4z"/></svg>';
const COLUMNS_ICON='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/></svg>';
const CLEAR_ICON='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
const GEAR_ICON='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1.03 1.56V21a2 2 0 0 1-4 0v-.09a1.7 1.7 0 0 0-1.11-1.56 1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.7 1.7 0 0 0 .34-1.87 1.7 1.7 0 0 0-1.56-1.03H3a2 2 0 0 1 0-4h.09a1.7 1.7 0 0 0 1.56-1.11 1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.7 1.7 0 0 0 1.87.34H9a1.7 1.7 0 0 0 1.03-1.56V3a2 2 0 0 1 4 0v.09a1.7 1.7 0 0 0 1.03 1.56 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87V9c.15.62.68 1.06 1.31 1.11H21a2 2 0 0 1 0 4h-.09a1.7 1.7 0 0 0-1.51 1z"/></svg>';
let filterLevel="daily", expression=null, columns=[], stockSort=null, stockDesc=true;
let conceptScope=null, concepts=[];
let rows=[], allCount=0, levels=[], levelLabels={}, buyPointLabels={}, scanner=null;
let draft=null, columnDraft=new Set(), pageSignal=null;
let planRegistry=null, planBusy=false, pendingPlanDelete=null;
const isPlans=()=>state.page==="plans";
// concept 不是展示列，但右键“移出概念清单”需要；由前端显式随列表请求，服务端不做暗留。
function requestedColumns() { return [...new Set([...columns,"concept"])]; }
function fieldKey(column) {
  const found=Object.entries(scanner?.fields||{}).find(([,f])=>f.column===column);
  return found?found[0]:column;
}
function fieldLabel(column) {
  const labels=scanner?.labels?.fields||{};
  return labels[column]||labels[fieldKey(column)]||column;
}
function listRequest() {
  return {
    level:filterLevel,
    expression:expression||{required:{conditions:[]}},
    scope:conceptScope?"concept":undefined,
    concept:conceptScope||undefined,
    sortBy:stockSort||undefined,
    sortOrder:stockSort?(stockDesc?"desc":"asc"):undefined,
    columns:requestedColumns()
  };
}
export async function loadStocks(id, {signal, context}={}) {
  pageSignal=signal;
  if(isPlans()) {
    const d=await overview("plans", planListQuery(), {signal});
    if(!isCurrentRequest(id))return;
    applyPlanList(d);
    renderStocks();
    if(planManagerOpen())renderPlanManager();
    return;
  }
  if(context?.resetFilters) {
    expression=null; conceptScope=null; stockSort=null; stockDesc=true;
  }
  const d=await fetchStocksList(listRequest(),{signal});
  if(!isCurrentRequest(id))return;
  allCount=d.allCount; concepts=d.concepts||[];
  if(conceptScope && !concepts.includes(conceptScope)) conceptScope=null;
  levels=d.levels||[];
  levelLabels=d.levelLabels||{}; buyPointLabels=d.buyPointLabels||{};
  scanner=d.scanner;
  stockSort=d.sortBy||null; stockDesc=d.sortOrder!=="asc";
  rows=d.rows;
  renderStocks({strictSymbol:!!context?.resetFilters});
}
export async function refreshStocks(id, {signal}={}) {
  if(isPlans()) {
    const d=await overview("plans", planListQuery(), {signal});
    if(!isCurrentRefresh(id)||!isPlans())return;
    const prev=state.symbol;
    applyPlanList(d);
    if(!$("inline-detail")) {renderStocks();return;}
    const selected=rows.find(r=>r.symbol===prev)||rows[0];
    state.symbol=selected?.symbol||null;
    renderStockTable({preserveScroll:true});
    if(planManagerOpen())renderPlanManager();
    if(!selected){selectInlineStock(null);return;}
    replaceStocksSymbol(state.symbol);
    await loadDetail(currentRequest(),{symbol:state.symbol,rows,levels,levelLabels,plans:true},[pageSignal,signal],{refresh:prev===state.symbol});
    return;
  }
  const d=await fetchStocksList(listRequest(),{signal});
  if(!isCurrentRefresh(id) || state.page!=="stocks")return;
  const prevSymbol=state.symbol;
  allCount=d.allCount; concepts=d.concepts||[];
  if(conceptScope && !concepts.includes(conceptScope)) conceptScope=null;
  levels=d.levels||[];
  levelLabels=d.levelLabels||{}; buyPointLabels=d.buyPointLabels||{};
  scanner=d.scanner;
  stockSort=d.sortBy||null; stockDesc=d.sortOrder!=="asc";
  rows=d.rows;
  if(!$("stock-toolbar") || !$("stock-table") || !$("inline-detail")) { renderStocks(); return; }
  refreshStocksToolbar();
  const selected=rows.find(r=>r.symbol===prevSymbol)||rows[0];
  state.symbol=selected?.symbol||null;
  renderStockTable({preserveScroll:true});
  replaceStocksSymbol(state.symbol);
  if(!selected) {
    cancelDetail();
    window.LadderChart?.destroyAll();
    $("inline-detail").innerHTML='<div class="empty">没有匹配股票</div>';
    return;
  }
  const scrollY=window.scrollY;
  await loadDetail(currentRequest(), {
    symbol:selected.symbol, rows, levels, levelLabels, buyPointLabels, level:null
  }, [pageSignal, signal], {refresh:selected.symbol===prevSymbol});
  if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
}
function planListQuery() {
  return {sortBy:stockSort||undefined,sortOrder:stockSort?(stockDesc?"desc":"asc"):undefined};
}
function applyPlanList(d) {
  rows=d.rows||[];levels=d.levels||[];levelLabels=d.levelLabels||{};planRegistry=d.registered??null;
  stockSort=d.sortBy||null;stockDesc=d.sortOrder!=="asc";
}
const PLAN_DELETE_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/></svg>';
function planManagerOpen() {return $("dialog").open&&$("dialog").classList.contains("dialog-plans");}
function planManagerFooter() {
  const count='<span class="dialog-footer-note">已关注 '+rows.length+' / 已登记 '+(planRegistry?.length??"—")+'</span>';
  if(!pendingPlanDelete)return count+'<button data-action="close-dialog">完成</button>';
  return '<span class="dialog-footer-note">删除 '+esc(symbolLabel(pendingPlanDelete))+' 的全部剧本并移出关注？</span><button data-action="plan-cancel-delete"'+(planBusy?' disabled':'')+'>取消</button><button class="danger" data-action="plan-confirm-delete"'+(planBusy?' disabled':'')+'>删除剧本</button>';
}
function renderPlanManager(error="") {
  if(!planManagerOpen())return;
  const body=$("dialog-body"), scroll=body.scrollTop, token=dialogToken();
  const active=new Set(rows.map(r=>r.symbol));
  const records=planRegistry||[];
  const someActive=records.some(r=>active.has(r.symbol));
  const allActive=records.length>0&&records.every(r=>active.has(r.symbol));
  const allDisabled=planBusy||!records.length;
  if(pendingPlanDelete&&!records.some(r=>r.symbol===pendingPlanDelete))pendingPlanDelete=null;
  const list=records.map(r=>'<tr><td><b>'+esc(symbolLabel(r.symbol))+'</b></td><td title="'+esc(r.asOf)+'">'+esc(asOfDate(r.asOf)||"—")+'</td><td><input type="checkbox" data-plan-toggle="'+esc(r.symbol)+'" aria-label="关注 '+esc(symbolLabel(r.symbol))+'"'+(active.has(r.symbol)?' checked':'')+(planBusy?' disabled':'')+'></td><td><button class="icon-button" data-plan-delete="'+esc(r.symbol)+'" title="删除 '+esc(symbolLabel(r.symbol))+' 的完整剧本" aria-label="删除 '+esc(symbolLabel(r.symbol))+' 的完整剧本"'+(planBusy?' disabled':'')+'>'+PLAN_DELETE_ICON+'</button></td></tr>');
  const allHeader='<label title="全选盘中关注"><input type="checkbox" data-plan-all aria-label="全选盘中关注"'+(allActive?' checked':'')+(allDisabled?' disabled':'')+'> 全选</label>';
  const content=planRegistry===null?'<div class="empty">服务尚未加载新版剧本注册表，请重启服务后刷新。</div>':table(["股票","剧本日期",allHeader,"操作"],list,"plan-manager-table");
  modalContent("管理剧本",'<div id="plan-manager-status" role="status" class="dialog-result" data-result="failed">'+esc(error)+'</div>'+content,planManagerFooter(),token);
  body.scrollTop=scroll;
  const allBox=body.querySelector("[data-plan-all]");
  if(allBox) {
    allBox.indeterminate=someActive&&!allActive;
    allBox.onchange=()=>changeAllPlans(allBox.checked?"enable_all":"disable_all",allBox).catch(e=>modal("操作失败",message(e)));
  }
  body.querySelectorAll("[data-plan-toggle]").forEach(input=>{input.onchange=()=>changePlan(input.dataset.planToggle,input.checked?"enable":"disable",input).catch(e=>modal("操作失败",message(e)));});
}
function openPlanManager() {
  pendingPlanDelete=null;
  modal("管理剧本","", "", "dialog-plans");
  renderPlanManager();
  return refreshPage();
}
function requestPlanDelete(symbol) {
  pendingPlanDelete=symbol;
  modalActions(planManagerFooter());
}
async function changePlan(symbol,action,control) {
  if(!symbol)return;
  return writePlan({symbol,action},control);
}
async function changeAllPlans(action,control) {
  if(!action)return;
  return writePlan({action},control);
}
async function writePlan(payload,control) {
  if(planBusy)return;
  planBusy=true;
  if(control)control.disabled=true;
  if(planManagerOpen()) {
    $("dialog-body").querySelectorAll("button,input").forEach(el=>el.disabled=true);
    modalActions(planManagerFooter());
  }
  let error="";
  try {
    await saveSettings("trade_plans",payload);
    pendingPlanDelete=null;
    await refreshPage();
    if($("refresh-error"))error="操作已保存，刷新失败，请关闭弹窗后重试。";
  } catch(e) {
    if(!planManagerOpen())throw e;
    error=e.message;
  } finally {
    planBusy=false;
    if(control)control.disabled=false;
    if(planManagerOpen())renderPlanManager(error);
  }
}
function toolbarHtml() {
  const meta=scanner;
  const presets=meta?.presets||[];
  const active=presets.find(p=>JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(expression));
  const presetName=p=>meta.labels?.preset?.[p.id]||p.name||p.id;
  const presetItems=[];
  const groupName=g=>meta.labels?.presetGroups?.[g]||g||"";
  let currentGroup=null, groupButtons=null;
  const flushGroup=()=>{
    if(!groupButtons) return;
    if(currentGroup!=null) {
      presetItems.push('<div class="preset-group-box"><span class="preset-group" aria-label="分组：'+esc(groupName(currentGroup))+'">'+esc(groupName(currentGroup))+'</span>'+groupButtons.join("")+'</div>');
    } else {
      presetItems.push(...groupButtons);
    }
    groupButtons=null;
  };
  presets.forEach(p=>{
    const g=p.group||null;
    if(groupButtons && g!==currentGroup) flushGroup();
    if(!groupButtons){ currentGroup=g; groupButtons=[]; }
    groupButtons.push('<button data-preset="'+esc(p.id)+'" class="'+(active?.id===p.id?"active":"")+'">'+esc(presetName(p))+'</button>');
  });
  flushGroup();
  const conceptItems=concepts.map(name=>'<button data-concept-scope="'+esc(name)+'" class="'+(conceptScope===name?"active":"")+'">'+esc(name)+'</button>').join("");
  const conceptRow=concepts.length?'<div class="stock-presets"><span class="muted">概念板块</span><div class="preset-strip" data-concept-strip>'+
    '<button data-concept-scope="" class="'+(!conceptScope?"active":"")+'">全部</button>'+
    conceptItems+'</div></div>':"";
  const filterTitle=expression?"筛选 · 已应用":"筛选";
  const filterTip=expression?filterTitle+"："+describeExpression(expression):filterTitle;
  const filterButton='<button type="button" class="icon-button'+(expression?" active":"")+'" data-action="filters" title="'+esc(filterTip)+'" aria-label="'+esc(filterTip)+'">'+FILTER_ICON+'</button>'+
    (expression?'<button type="button" class="icon-button" data-action="clear-filter" title="清除筛选" aria-label="清除筛选">'+CLEAR_ICON+'</button>':"");
  const columnsButton='<button type="button" class="icon-button" data-action="columns" title="列设置" aria-label="列设置">'+COLUMNS_ICON+'</button>';
  return '<div class="toolbar stock-toolbar-main">'+filterButton+columnsButton+
    (presets.length?'<span class="muted stock-toolbar-label">快速筛选</span><div class="preset-strip">'+
      '<button data-preset="" class="'+(!expression?"active":"")+'">全部</button>'+
      presetItems.join("")+'</div>':"")+
    '</div>'+
    conceptRow;
}
function bindToolbar() {
  const meta=scanner;
  document.querySelectorAll("[data-preset]").forEach(b=>b.onclick=()=>{
    const p=b.dataset.preset?(meta.presets||[]).find(x=>x.id===b.dataset.preset):null;
    expression=p?structuredClone(meta.presetExpressions[p.id]):null;
    stockSort=p?.sort_by||null; stockDesc=(p?.sort_order||"desc")!=="asc";
    refreshPage();
  });
  document.querySelectorAll("[data-concept-scope]").forEach(b=>b.onclick=()=>{
    const next=b.dataset.conceptScope||null;
    if(next===conceptScope)return;
    conceptScope=next;
    refreshPage();
  });
}
function refreshStocksToolbar() {
  const host=$("stock-toolbar");
  if(!host)return;
  const scrolls=[...host.querySelectorAll(".preset-strip")].map(el=>el.scrollLeft);
  host.innerHTML=toolbarHtml();
  bindToolbar();
  host.querySelectorAll(".preset-strip").forEach((el,i)=>{el.scrollLeft=scrolls[i]||0;});
}
function renderStocks(options={}) {
  const plans=isPlans();
  $("view").innerHTML=(plans?'':'<section class="panel stock-toolbar" id="stock-toolbar">'+toolbarHtml()+'</section>')+
    '<div class="stock-workspace split"><section class="panel stock-results">'+
    '<div id="stock-table"></div></section>'+
    '<div class="splitter" role="separator" aria-orientation="vertical" tabindex="0" aria-label="拖动调整列表宽度" data-splitter="stocks"></div>'+
    '<div id="inline-detail" class="detail-main"></div></div>';
  applySplitWidths($("view"));
  if(!plans)bindToolbar();
  document.querySelectorAll("#stock-toolbar .preset-strip").forEach(strip=>{
    const chosen=strip.querySelector(".active");
    if(chosen)strip.scrollLeft=Math.max(0,chosen.offsetLeft-strip.offsetLeft-strip.clientWidth/2+chosen.clientWidth/2);
  });
  renderStockTable();
  selectInlineStock(state.symbol, "", !!options.strictSymbol);
}
export function selectInlineStock(symbol, level="", strict=false) {
  const wanted=symbol||null;
  const matched=wanted?rows.find(r=>r.symbol===wanted):rows[0];
  const selected=matched || (strict?null:rows[0]);
  if(!selected) {
    state.symbol=null;
    document.querySelectorAll("[data-stock-row]").forEach(row=>row.classList.remove("selected"));
    cancelDetail();
    window.LadderChart?.destroyAll();
    $("inline-detail").innerHTML=(strict&&wanted&&rows.length)
      ?'<div class="empty">该股票不在 Watchlist：'+esc(symbolLabel(wanted))+'</div>'
      :(isPlans()?'<div class="empty">在左侧「管理剧本」中添加盘中关注</div>':'<div class="empty">没有匹配股票</div>');
    replaceStocksSymbol(null);
    return;
  }
  state.symbol=selected.symbol;
  document.querySelectorAll("[data-stock-row]").forEach(row=>row.classList.toggle("selected",row.dataset.stockRow===state.symbol));
  revealSelectedStockRow();
  replaceStocksSymbol(state.symbol);
  loadDetail(currentRequest(),{
    symbol:selected.symbol,rows,levels,levelLabels,buyPointLabels,level:level||null,plans:isPlans()
  },pageSignal,{refresh:false});
}
function revealSelectedStockRow() {
  const wrap=document.querySelector(".stock-results .table-wrap");
  const row=wrap?.querySelector("tr.selected");
  if(!wrap || !row)return;
  const r=row.getBoundingClientRect(), w=wrap.getBoundingClientRect();
  if(r.top<w.top+2)wrap.scrollTop+=r.top-w.top-2;
  else if(r.bottom>w.bottom-2)wrap.scrollTop+=r.bottom-w.bottom+2;
}
function buyPointCell(points,symbol) {
  if(!Array.isArray(points) || !points.length)return '<span class="muted">无数据</span>';
  const hits=points.filter(p=>p.types?.length);
  if(!hits.length)return '<span class="muted">'+(points.some(p=>p.types==null)?"数据不全":"无买点")+'</span>';
  return hits.flatMap(p=>p.types.map(t=>'<button class="buy-point" data-buy-open="'+esc(t)+'" data-buy-level="'+esc(p.level)+'" data-buy-symbol="'+esc(symbol)+'" title="'+esc(p.asOf?displayTime(p.asOf):"时间未知")+'">'+
    esc(levelLabel(levelLabels,p.level))+' '+esc(buyPointLabels?.[t]||t)+'</button>')).join(" ");
}
function dateWarnFor(value, baselineDate) {
  if(!baselineDate)return "";
  const date=asOfDate(value);
  if(date===baselineDate)return "";
  return '<span class="date-warn" title="'+esc(value?displayTime(value):"无行情")+'">'+esc(date?date.slice(5):"无行情")+'</span>';
}
function renderStockTable(options={}) {
  const sort=(label,k)=>'<button class="head-button" data-stock-sort="'+esc(k)+'">'+esc(label)+(stockSort===k?(stockDesc?" ↓":" ↑"):"")+'</button>';
  if(isPlans()) {
    const baselineDate=consensusAsOfDate(rows);
    const planRows=rows.map(r=>'<tr data-stock-row="'+esc(r.symbol)+'" class="'+(r.symbol===state.symbol?'selected':'')+'"><td>'+stockLink(r)+'</td><td title="'+esc(displayTime(r.asOf))+'"><span class="stock-price-cell">'+fmt(r.price)+dateWarnFor(r.asOf,baselineDate)+'</span></td><td class="'+tone(r.change)+'">'+pct(r.change)+'</td><td>'+fmt(r.rs,0)+'</td><td><button type="button" class="icon-button" data-plan-remove="'+esc(r.symbol)+'" title="移出盘中关注，保留剧本" aria-label="移出 '+esc(symbolLabel(r.symbol))+' 的盘中关注">'+CLEAR_ICON+'</button></td></tr>');
    const planBody=planRows.length?planRows:['<tr><td colspan="5" class="empty">暂无盘中关注</td></tr>'];
    const manage='<button type="button" class="head-button" data-action="plan-manage" title="管理剧本" aria-label="管理剧本">'+GEAR_ICON+'</button>';
    $("stock-table").innerHTML=table([sort("股票","symbol"),sort("最新价","price"),sort("涨跌幅","change"),sort("RS","rs"),manage],planBody,"plan-focus-table");
    return;
  }
  const fieldValue=(k,v)=>{
    if(v==null)return "—";
    if(typeof v==="number")return v.toLocaleString("en-US",{maximumFractionDigits:2});
    if(typeof v==="boolean")return v?"是":"否";
    if(Array.isArray(v))return v.join("、");
    return String(v);
  };
  const baselineDate=consensusAsOfDate(rows);
  const dateWarn=r=>dateWarnFor(r.asOf,baselineDate);
  const body=rows.map((r,i)=>{
    return '<tr data-stock-row="'+esc(r.symbol)+'" class="'+(r.symbol===state.symbol?'selected':'')+'"><td>'+stockLink(r)+'</td>'+
      '<td title="'+esc(displayTime(r.asOf))+'"><span class="stock-price-cell">'+fmt(r.price)+dateWarn(r)+'</span>'+
        '</td>'+
      '<td class="'+tone(r.change)+'">'+pct(r.change)+'</td><td class="stock-spark" title="近 60 日收盘走势">'+spark(r.spark, r.change>0?"var(--up)":r.change<0?"var(--down)":"var(--blue)")+'</td><td>'+fmt(r.rs,0)+'</td>'+
      '<td class="buy-points">'+buyPointCell(r.clBuyPoints,r.symbol)+'</td>'+
      columns.map(k=>{
        const src=r.extra?.fieldSources?.[k];
        return '<td'+(src?' title="'+esc(src.asOf?displayTime(src.asOf):"时间未知")+'"':"")+'>'+
          esc(fieldValue(k,r.extra?.[k]))+'</td>';
      }).join("")+
      '</tr>';
  });
  const oldWrap=options.preserveScroll?document.querySelector(".stock-results .table-wrap"):null;
  const scrollTop=oldWrap?oldWrap.scrollTop:0, scrollLeft=oldWrap?oldWrap.scrollLeft:0;
  $("stock-table").innerHTML=table([sort("代码","symbol"),sort("最新价","price"),sort("日涨跌","change"),
    '<span title="近 60 日收盘走势">走势</span>',sort("RS","rs"),
    '<span title="各周期最新笔的买点，悬停查看数据时间">缠购买点</span>',
    ...columns.map(k=>sort(fieldLabel(k),k))],body,"stock-table");
  if(options.preserveScroll) {
    const wrap=document.querySelector(".stock-results .table-wrap");
    if(wrap){wrap.scrollTop=scrollTop;wrap.scrollLeft=scrollLeft;}
  }
}
function condValue(v) {
  if(typeof v==="number")return Number.isInteger(v)?v.toLocaleString("en-US"):String(v);
  return String(v);
}
function describeCondition(c) {
  const labels=scanner?.labels||{};
  const key=fieldKey(c.field);
  const prefix=fieldLabel(c.field)+(c.level?"（"+levelLabel(levelLabels,c.level)+"）":"");
  if(c.kind==="range"){
    const min=c.min==null?null:condValue(c.min);
    const max=c.max==null?null:condValue(c.max);
    if(min!==null&&max!==null&&c.min===c.max){
      const name=labels[key]?.[min];
      return prefix+" = "+(name?name+"（"+min+"）":min);
    }
    const bounds=[min!==null?"≥"+min:"",max!==null?"≤"+max:""].filter(Boolean);
    return prefix+(bounds.length?" "+bounds.join(" 且 "):"");
  }
  if(c.kind==="boolean")return prefix+(c.value?" 成立":" 不成立");
  if(c.kind==="categorical"){
    const names=(c.values||[]).map(v=>labels[key]?.[v]||v);
    return prefix+" = "+names.join("、");
  }
  return prefix+" "+(c.pattern||(c.values||[]).join(","));
}
function conditionNotes(expr) {
  const labels=scanner?.labels||{};
  const notes=[];
  const push=n=>{ if(n&&!notes.includes(n))notes.push(n); };
  (expr?.required?.conditions||[]).forEach(c=>{
    const key=fieldKey(c.field);
    push(labels.fieldNotes?.[key]);
    if(c.kind==="categorical")(c.values||[]).forEach(v=>push(labels.patternNotes?.[v]));
    if(c.pattern)push(labels.patternNotes?.[c.pattern]);
  });
  return notes;
}
function describeExpression(expr) {
  const required=(expr?.required?.conditions||[]).map(describeCondition).join(" · ");
  const groups=(expr?.groups||[]).length?expr.groups.length+" 个条件组":"";
  const base=[required,groups].filter(Boolean).join(" · ")||"未设置条件";
  const notes=conditionNotes(expr);
  return base+(notes.length?" ｜ 注："+notes.join("；"):"");
}
function getScanner() { return scanner; }
async function openFilters() {
  const token=modal("股票筛选",'<div class="empty">正在读取筛选字段…</div>',"","dialog-filter","设置必须满足的条件和补充条件组。应用后更新股票列表。");
  try {
    const meta=getScanner();
    if(token!==dialogToken() || !$("dialog").open)return;
    draft=structuredClone(expression||{required:{conditions:[]},groups:[],group_join:"any"});
    draft.required ||= {conditions:[]}; draft.required.conditions ||= []; draft.groups ||= [];
    const presets=meta.presets||[];
    modalContent("股票筛选",
      '<section class="filter-bar"><div class="section-heading"><h3>筛选预设</h3><p>从预设开始，或直接编辑下方条件。</p></div>'+
        '<label class="filter-inline"><span>选择预设</span><select id="preset-select" data-dialog-focus><option value="">自定义</option>'+presets.map(p=>
          '<option value="'+esc(p.id)+'" '+(JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(expression)?"selected":"")+'>'+esc(meta.labels?.preset?.[p.id]||p.name||p.id)+'</option>').join("")+'</select></label>'+
      '</section>'+
      '<div id="condition-list" class="filter-list"></div>',
      '<button class="text-button" data-action="clear-draft">清除条件</button>'+
      '<button data-action="add-group">＋ 添加条件组</button>'+
      '<button class="primary" data-action="apply-filter">应用筛选</button>',token);
    $("preset-select").onchange=e=>{
      const exp=meta.presetExpressions?.[e.target.value];
      if(exp) {
        draft=structuredClone(exp); draft.required ||= {conditions:[]};
        draft.required.conditions ||= []; draft.groups ||= []; renderConditions();
      }
    };
    renderConditions();
  } catch(e){
    if(isAbortError(e) || token!==dialogToken())return;
    modalContent("股票筛选",message(e),"",token);
  }
}
function conditionArray(section) {
  return section==="r"?draft.required.conditions:draft.groups[Number(section.slice(1))].conditions;
}
function renderConditions() {
  const list=$("condition-list"), scrollTop=list.scrollTop;
  const fields=(scanner?.filterFields||[]).map(f=>[f.key,f]);
  const labels=scanner?.labels?.fields||{};
  const rowsFor=(id,conditions)=>conditions.map((c,i)=>{
    const choice=fields.find(([,f])=>f.column===c.field)||fields[0]; if(!choice)return "";
    const [k,f]=choice; if(!c.field){c.field=f.column;c.kind=f.kind;if(f.kind==="boolean")c.value=true;}
    const key=id+":"+i;
    const level=c.level||filterLevel;
    const levelSelect=f.leveled?'<select class="condition-level" data-cond-level="'+key+'" aria-label="缠论周期">'+
      levels.map(l=>'<option value="'+esc(l)+'" '+(l===level?"selected":"")+'>'+esc(levelLabel(levelLabels,l))+'</option>').join("")+'</select>':"";
    const value=c.kind==="range"
      ? '<div class="condition-value"><input type="number" step="any" data-bound="min" data-condition="'+key+'" placeholder="最小" value="'+esc(c.min??"")+'"><span class="condition-sep">至</span><input type="number" step="any" data-bound="max" data-condition="'+key+'" placeholder="最大" value="'+esc(c.max??"")+'"></div>'
      : c.kind==="boolean"
      ? '<div class="condition-value"><select data-bound="value" data-condition="'+key+'"><option value="true" '+(c.value!==false?"selected":"")+'>是</option><option value="false" '+(c.value===false?"selected":"")+'>否</option></select></div>'
      : c.kind==="categorical"
      ? '<div class="condition-value"><input data-bound="values" data-condition="'+key+'" placeholder="多个值用逗号分隔" value="'+esc((c.values||[]).join(","))+'"></div>'
      : '<div class="condition-value"><input data-bound="pattern" data-condition="'+key+'" placeholder="包含文字" value="'+esc(c.pattern||"")+'"></div>';
    return '<div class="condition-row"><div class="condition-field"><select data-field-key="'+key+'" aria-label="指标">'+fields.map(([keyName,meta])=>
      '<option value="'+esc(meta.column)+'" '+(meta.column===f.column?"selected":"")+'>'+esc(labels[keyName]||keyName)+'</option>').join("")+'</select></div>'+value+(levelSelect||'<span class="condition-no-level muted">—</span>')+
      '<button class="text-button filter-remove" data-remove-condition="'+key+'">移除</button></div>';
  }).join("");
  const card=(id,title,sub,conditions,headExtra="")=>'<section class="filter-card">'+
    '<header class="filter-card-head"><div class="filter-card-title"><b>'+title+'</b>'+sub+'</div>'+
    '<div class="filter-card-actions">'+headExtra+'<button class="filter-add" data-add-condition="'+id+'">＋ 添加条件</button></div></header>'+
    (conditions.length?'<div class="condition-head" aria-hidden="true"><span>指标</span><span>判断范围</span><span>周期</span><span></span></div><div class="filter-rows">'+rowsFor(id,conditions)+'</div>':
      '<div class="filter-empty">还没有条件，点右上角「添加条件」</div>')+'</section>';
  const join=draft.groups.length?'<div class="filter-join"><strong>并且满足补充条件</strong><label for="group-join">组间关系</label><select id="group-join"><option value="any" '+(draft.group_join!=="all"?"selected":"")+'>任一组满足</option><option value="all" '+(draft.group_join==="all"?"selected":"")+'>全部组满足</option></select></div>':"";
  list.innerHTML=card("r","必须满足",'<span class="muted">全部条件同时成立</span>',draft.required.conditions)+join+
    draft.groups.map((g,i)=>card("g"+i,"条件组 "+(i+1),
      '<label class="filter-inline">组内 <select data-group-match="'+i+'"><option value="all" '+(g.match!=="any"?"selected":"")+'>全部满足</option><option value="any" '+(g.match==="any"?"selected":"")+'>任一满足</option></select></label>',
      g.conditions||[],'<button class="text-button filter-remove-group" data-remove-group="'+i+'">移除组</button>')).join("");
  list.scrollTop=scrollTop;
  $("condition-list").onchange=e=>{
    const t=e.target,d=t.dataset;
    if($("preset-select"))$("preset-select").value="";
    if(t.id==="group-join"){draft.group_join=t.value;return;}
    if(d.groupMatch!=null){draft.groups[Number(d.groupMatch)].match=t.value;return;}
    if(d.condLevel) {
      const [sectionId,i]=d.condLevel.split(":");conditionArray(sectionId)[i].level=t.value;return;
    }
    const key=d.fieldKey||d.condition; if(!key)return;
    const [sectionId,i]=key.split(":");const arr=conditionArray(sectionId);
    if(d.fieldKey) {
      const f=fields.find(([,v])=>v.column===t.value)?.[1];
      if(f)arr[i]={field:f.column,kind:f.kind,...(f.kind==="boolean"?{value:true}:{}),
        ...(f.leveled?{level:arr[i]?.level||filterLevel}:{})};
      renderConditions();return;
    }
    const c=arr[i],bound=d.bound;
    if(bound==="min"||bound==="max") c[bound]=t.value===""?null:Number(t.value);
    else if(bound==="value") c.value=t.value==="true";
    else if(bound==="values"){c.values=t.value.split(",").map(x=>x.trim()).filter(Boolean);c.mode="include";}
    else c[bound]=t.value;
  };
}
async function openColumns() {
  const token=modal("列设置",'<div class="empty">正在读取字段…</div>',"","dialog-columns","选择股票列表中需要显示的字段。应用后更新表格。");
  try {
    const meta=getScanner();
    if(token!==dialogToken() || !$("dialog").open)return;
    const labels=meta.labels?.fields||{};
    columnDraft=new Set(columns);
    modalContent("列设置",'<div class="columns-layout">'+
      '<nav id="column-groups" class="column-nav" aria-label="字段分类"></nav>'+
      '<section class="column-browser"><label class="column-search-label" for="column-search">搜索全部字段</label>'+
      '<input id="column-search" placeholder="输入字段名称或代码" autocomplete="off" data-dialog-focus>'+
      '<div id="column-options" class="column-results"></div></section></div>',
      '<span id="column-count" class="dialog-footer-note" role="status"></span>'+
      '<button class="primary" data-action="apply-columns">应用列设置</button>',token);
    const groups=new Map();
    for(const f of meta.columnFields||[]) {
      if(!groups.has(f.group))groups.set(f.group,[]);
      groups.get(f.group).push(f);
    }
    let active=null;
    const groupEntries=[...groups.entries()];
    const updateCount=()=>{
      $("column-count").textContent="已选 "+columnDraft.size+" 列";
    };
    const render=()=>{
      const q=$("column-search").value.trim().toLowerCase();
      const nav=$("column-groups");
      nav.innerHTML=[null,...groupEntries.map(([g])=>g)].map((g,i)=>
        '<button type="button" data-column-group="'+i+'" aria-current="'+(active===g?"true":"false")+'">'+
        esc(g===null?"全部字段":meta.labels?.groups?.[g]||g)+'</button>').join("");
      const shown=groupEntries.filter(([g])=>q || active===null || active===g);
      $("column-options").innerHTML=shown.map(([g,items])=>{
        const matches=items.filter(f=>!q || [labels[f.key]||f.key,f.key,f.column]
          .some(v=>String(v).toLowerCase().includes(q)));
        if(!matches.length)return "";
        return '<section class="column-group"><h3>'+esc(meta.labels?.groups?.[g]||g)+'</h3>'+
          '<div class="column-options">'+matches.map(f=>'<label class="column-option"><input type="checkbox" data-column="'+esc(f.column)+'" '+
          (columnDraft.has(f.column)?"checked":"")+'><span>'+esc(labels[f.key]||f.key)+'</span></label>').join("")+'</div></section>';
      }).join("")||'<div class="empty">没有匹配的字段</div>';
      updateCount();
    };
    $("column-groups").onclick=e=>{
      const button=e.target.closest("[data-column-group]");if(!button)return;
      active=button.dataset.columnGroup==="0"?null:groupEntries[Number(button.dataset.columnGroup)-1][0];
      $("column-search").value="";
      render();
      $("column-options").scrollTop=0;
      $("column-groups").querySelector('[aria-current="true"]')?.focus({preventScroll:true});
    };
    $("column-search").oninput=()=>{active=null;render();$("column-options").scrollTop=0;};
    $("column-options").onchange=e=>{
      const c=e.target.dataset.column;if(c==null)return;
      if(e.target.checked)columnDraft.add(c);else columnDraft.delete(c);
      updateCount();
    };
    render();
  } catch(e){
    if(isAbortError(e) || token!==dialogToken())return;
    modalContent("列设置",message(e),"",token);
  }
}
function setStockSort(k) {
  stockDesc=stockSort===k?!stockDesc:true;
  stockSort=k;refreshPage();
}
function markCustom() { if($("preset-select"))$("preset-select").value=""; }
function addGroup() {draft.groups.push({match:"all",enabled:true,conditions:[]});markCustom();renderConditions();}
function addCondition(section) {conditionArray(section).push({});markCustom();renderConditions();}
function removeCondition(key) {
  const [sectionId,i]=key.split(":");conditionArray(sectionId).splice(Number(i),1);markCustom();renderConditions();
}
function removeGroup(index) {draft.groups.splice(Number(index),1);markCustom();renderConditions();}
function clearDraft() {
  draft={required:{conditions:[]},groups:[],group_join:"any"};
  $("preset-select").value="";
  renderConditions();
}
function applyFilter() {
  draft.groups=draft.groups.filter(g=>(g.conditions||[]).length);
  expression=draft.required.conditions.length||draft.groups.length?draft:null;
  $("dialog").close();refreshPage();
}
function clearFilter() {
  expression=null;if($("dialog").open)$("dialog").close();refreshPage();
}
function applyColumns() {columns=[...columnDraft];$("dialog").close();refreshPage();}
export function stepStock(dir) {
  const i=rows.findIndex(r=>r.symbol===state.symbol),next=rows[i+dir];
  if(i>=0 && next) {
    selectInlineStock(next.symbol);
    document.querySelector(".stock-results tr.selected")?.scrollIntoView({block:"nearest"});
  }
}

let stockMenu=null;
function closeStockMenu() {
  stockMenu?.remove();stockMenu=null;
}
function chooseConceptRemoval(symbol, concepts) {
  modal("移出概念清单",'<div class="confirm-details"><p>确认后将从所选概念移出此股票。</p>'+
    '<div class="dialog-fields"><label>股票</label><strong>'+esc(symbolLabel(symbol))+'</strong>'+
    '<label for="remove-concept">概念</label><select id="remove-concept">'+
    concepts.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join("")+'</select></div></div>',
    '<button data-action="close-dialog">取消</button><button class="danger" data-action="remove-stock-concept" data-symbol="'+esc(symbol)+'">确认移出</button>',
    "dialog-confirm");
}
function confirmWatchlistRemoval(symbol) {
  modal("移出 Watchlist",'<div class="confirm-details"><p>将从所有概念中移除此股票。若仍有持仓，系统扫描时会按规则处理平仓。</p>'+
    '<div class="dialog-fields"><span>股票</span><strong>'+esc(symbolLabel(symbol))+'</strong></div></div>',
    '<button data-action="close-dialog">取消</button><button class="danger" data-action="remove-stock-watchlist" data-symbol="'+esc(symbol)+'">确认移出</button>',
    "dialog-confirm");
}
async function removeStockMembership(symbol, concept) {
  try {
    await postConcepts({action:"remove",symbol,...(concept?{concept}:{})});
    document.dispatchEvent(new Event("watchlist-changed"));
    if($("dialog").open)$("dialog").close();
    if(state.page==="stocks")await refreshPage();
  } catch(e) {modal("移除失败",message(e));}
}
document.addEventListener("contextmenu",e=>{
  closeStockMenu();
  const row=e.target.closest("[data-stock-row]");
  if(state.page!=="stocks" || !row)return;
  e.preventDefault();
  const symbol=row.dataset.stockRow;
  const concepts=rows.find(r=>r.symbol===symbol)?.extra?.concept||[];
  const menu=document.createElement("div");
  menu.className="popover stock-context-menu";menu.setAttribute("role","menu");
  menu.innerHTML='<button role="menuitem" '+(!concepts.length?"disabled":"")+'>移出概念清单</button>'+
    '<button role="menuitem" '+(!concepts.length?"disabled":"")+'>移出 Watchlist</button>';
  const buttons=menu.querySelectorAll("button");
  buttons[0].onclick=()=>{closeStockMenu();chooseConceptRemoval(symbol,concepts);};
  buttons[1].onclick=()=>{closeStockMenu();confirmWatchlistRemoval(symbol);};
  document.body.append(menu);stockMenu=menu;
  menu.style.left=Math.max(0,Math.min(e.clientX,window.innerWidth-menu.offsetWidth))+'px';
  menu.style.top=Math.max(0,Math.min(e.clientY,window.innerHeight-menu.offsetHeight))+'px';
  menu.querySelector("button:not(:disabled)")?.focus();
  menu.addEventListener("keydown",ev=>{
    if(ev.key==="Escape"){ev.preventDefault();closeStockMenu();row.querySelector("button")?.focus();}
    if(ev.key==="ArrowDown"||ev.key==="ArrowUp"){
      ev.preventDefault();const enabled=[...menu.querySelectorAll("button:not(:disabled)")];
      const i=enabled.indexOf(document.activeElement),step=ev.key==="ArrowDown"?1:-1;
      enabled[(i+step+enabled.length)%enabled.length]?.focus();
    }
  });
});
document.addEventListener("click",e=>{if(stockMenu && !stockMenu.contains(e.target))closeStockMenu();},true);
window.addEventListener("scroll",closeStockMenu,true);
window.addEventListener("resize",closeStockMenu);
window.addEventListener("hashchange",closeStockMenu);
export const dataActions = {
  planRemove: (d,el) => changePlan(d.planRemove,"disable",el),
  planDelete: d => requestPlanDelete(d.planDelete),
  buyOpen: d => selectInlineStock(d.buySymbol,d.buyLevel),
  stockSort: d => setStockSort(d.stockSort),
  removeCondition: d => removeCondition(d.removeCondition),
  addCondition: d => addCondition(d.addCondition),
  removeGroup: d => removeGroup(d.removeGroup),
};
export const clickActions = {
  "plan-manage": () => openPlanManager(),
  "plan-cancel-delete": () => requestPlanDelete(null),
  "plan-confirm-delete": (_,el) => changePlan(pendingPlanDelete,"clear",el),
  "remove-stock-concept": (_,el) => removeStockMembership(el.dataset.symbol,$("remove-concept").value),
  "remove-stock-watchlist": (_,el) => removeStockMembership(el.dataset.symbol),
  filters: () => openFilters(),
  columns: () => openColumns(),
  "add-group": () => addGroup(),
  "apply-filter": () => applyFilter(),
  "clear-filter": () => clearFilter(),
  "clear-draft": () => clearDraft(),
  "apply-columns": () => applyColumns(),
};
