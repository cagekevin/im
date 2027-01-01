"use strict";
// 股票页：列表/排序/行内选中、买点标记、筛选器与列设置弹窗；上下键切股的导航逻辑。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, levelLabel, displayTime, modal, modalContent, dialogToken, message, table, stockLink, spark } from "./ui.js";
import { fetchStocksList, postConcepts, isAbortError } from "./api.js";
import { go, currentRequest, isCurrentRequest, isCurrentRefresh, refreshPage } from "./router.js";
import { loadDetail, cancelDetail, stockNavRows } from "./stock.js";
import { applySplitWidths } from "./splitter.js";
let filterLevel="daily", expression=null, columns=[], stockSort=null, stockDesc=true;
let rows=[], allCount=0, levels=[], levelLabels={}, buyPointLabels={}, scanner=null;
let draft=null, columnDraft=new Set(), pageSignal=null;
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
export async function loadStocks(id, {signal}={}) {
  pageSignal=signal;
  const d=await fetchStocksList({
    level:filterLevel,
    expression:expression||{required:{conditions:[]}},
    sortBy:stockSort||undefined,
    sortOrder:stockSort?(stockDesc?"desc":"asc"):undefined,
    columns:requestedColumns()
  },{signal});
  if(!isCurrentRequest(id))return;
  allCount=d.allCount; levels=d.levels||[];
  levelLabels=d.levelLabels||{}; buyPointLabels=d.buyPointLabels||{};
  scanner=d.scanner;
  stockSort=d.sortBy||null; stockDesc=d.sortOrder!=="asc";
  rows=d.rows;
  renderStocks();
}
export async function refreshStocks(id, {signal}={}) {
  const d=await fetchStocksList({
    level:filterLevel,
    expression:expression||{required:{conditions:[]}},
    sortBy:stockSort||undefined,
    sortOrder:stockSort?(stockDesc?"desc":"asc"):undefined,
    columns:requestedColumns()
  },{signal});
  if(!isCurrentRefresh(id) || state.page!=="stocks")return;
  const prevSymbol=state.symbol;
  allCount=d.allCount; levels=d.levels||[];
  levelLabels=d.levelLabels||{}; buyPointLabels=d.buyPointLabels||{};
  scanner=d.scanner;
  stockSort=d.sortBy||null; stockDesc=d.sortOrder!=="asc";
  rows=d.rows;
  if(!$("stock-toolbar") || !$("stock-table") || !$("inline-detail")) { renderStocks(); return; }
  refreshStocksToolbar();
  const selected=rows.find(r=>r.symbol===prevSymbol)||rows[0];
  state.symbol=selected?.symbol||null;
  renderStockTable({preserveScroll:true});
  if(!selected) {
    cancelDetail();
    window.LadderChart?.destroyAll();
    $("inline-detail").innerHTML='<div class="empty">没有匹配股票</div>';
    return;
  }
  const scrollY=window.scrollY;
  await loadDetail(currentRequest(), true, {
    symbol:selected.symbol, rows, levels, levelLabels, buyPointLabels, level:null
  }, [pageSignal, signal], {refresh:selected.symbol===prevSymbol});
  if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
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
  return '<div class="toolbar">'+
    '<button data-action="filters">筛选'+(expression?" · 已应用":"")+'</button>'+
    (expression?'<button data-action="clear-filter">清除筛选</button>':"")+
    '<button data-action="columns">列设置</button><span class="muted" id="stock-count"></span></div>'+
    (presets.length?'<div class="stock-presets"><span class="muted">快速筛选</span><div class="preset-strip">'+
      '<button data-preset="" class="'+(!expression?"active":"")+'">全部</button>'+
      presetItems.join("")+
      '</div></div>':"")+
    (expression?'<div class="filter-summary muted">'+esc(describeExpression(expression))+'</div>':"");
}
function bindToolbar() {
  const meta=scanner;
  document.querySelectorAll("[data-preset]").forEach(b=>b.onclick=()=>{
    const p=b.dataset.preset?(meta.presets||[]).find(x=>x.id===b.dataset.preset):null;
    expression=p?structuredClone(meta.presetExpressions[p.id]):null;
    stockSort=p?.sort_by||null; stockDesc=(p?.sort_order||"desc")!=="asc";
    refreshPage();
  });
}
function refreshStocksToolbar() {
  const host=$("stock-toolbar");
  if(!host)return;
  const strip=host.querySelector(".preset-strip");
  const scrollLeft=strip?.scrollLeft||0;
  host.innerHTML=toolbarHtml();
  bindToolbar();
  const nextStrip=host.querySelector(".preset-strip");
  if(nextStrip)nextStrip.scrollLeft=scrollLeft;
}
function renderStocks() {
  $("view").innerHTML='<section class="panel stock-toolbar" id="stock-toolbar">'+toolbarHtml()+'</section>'+
    '<div class="stock-workspace split"><section class="panel stock-results"><div id="stock-table"></div></section>'+
    '<div class="splitter" role="separator" aria-orientation="vertical" tabindex="0" aria-label="拖动调整列表宽度" data-splitter="stocks"></div>'+
    '<div id="inline-detail" class="detail-main"></div></div>';
  applySplitWidths($("view"));
  bindToolbar();
  const strip=document.querySelector(".preset-strip"), chosen=strip?.querySelector(".active");
  if(chosen)strip.scrollLeft=Math.max(0,chosen.offsetLeft-strip.offsetLeft-strip.clientWidth/2+chosen.clientWidth/2);
  renderStockTable();
  selectInlineStock(state.symbol);
}
export function selectInlineStock(symbol, level="") {
  const selected=rows.find(r=>r.symbol===symbol)||rows[0];
  state.symbol=selected?.symbol||null;
  document.querySelectorAll("[data-stock-row]").forEach(row=>row.classList.toggle("selected",row.dataset.stockRow===state.symbol));
  if(!selected){cancelDetail();window.LadderChart?.destroyAll();$("inline-detail").innerHTML='<div class="empty">没有匹配股票</div>';return;}
  loadDetail(currentRequest(),true,{
    symbol:selected.symbol,rows,levels,levelLabels,buyPointLabels,level:level||null
  },pageSignal,{refresh:false});
}
function buyPointCell(points,symbol) {
  if(!Array.isArray(points) || !points.length)return '<span class="muted">无数据</span>';
  const hits=points.filter(p=>p.types?.length);
  if(!hits.length)return '<span class="muted">'+(points.some(p=>p.types==null)?"数据不全":"无买点")+'</span>';
  return hits.flatMap(p=>p.types.map(t=>'<button class="buy-point" data-buy-open="'+esc(t)+'" data-buy-level="'+esc(p.level)+'" data-buy-symbol="'+esc(symbol)+'" title="'+esc(p.asOf?displayTime(p.asOf):"时间未知")+'">'+
    esc(levelLabel(levelLabels,p.level))+' '+esc(buyPointLabels?.[t]||t)+'</button>')).join(" ");
}
function renderStockTable(options={}) {
  const sort=(label,k)=>'<button class="head-button" data-stock-sort="'+esc(k)+'">'+esc(label)+(stockSort===k?(stockDesc?" ↓":" ↑"):"")+'</button>';
  const fieldValue=(k,v)=>{
    if(v==null)return "—";
    if(typeof v==="number")return v.toLocaleString("en-US",{maximumFractionDigits:2});
    if(typeof v==="boolean")return v?"是":"否";
    if(Array.isArray(v))return v.join("、");
    return String(v);
  };
  const body=rows.map((r,i)=>{
    return '<tr data-stock-row="'+esc(r.symbol)+'" class="'+(r.symbol===state.symbol?'selected':'')+'"><td>'+stockLink(r)+'</td>'+
      '<td title="'+esc(displayTime(r.asOf))+'">'+fmt(r.price)+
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
  $("stock-count").textContent="显示 "+rows.length+" / "+allCount;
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
  const token=modal("筛选器",'<div class="empty">正在读取筛选字段…</div>',"","dialog-filter");
  try {
    const meta=getScanner();
    if(token!==dialogToken() || !$("dialog").open)return;
    draft=structuredClone(expression||{required:{conditions:[]},groups:[],group_join:"any"});
    draft.required ||= {conditions:[]}; draft.required.conditions ||= []; draft.groups ||= [];
    const presets=meta.presets||[];
    modalContent("筛选器",
      '<div class="filter-bar">'+
        '<label class="filter-inline"><span>预设</span><select id="preset-select"><option value="">自定义</option>'+presets.map(p=>
          '<option value="'+esc(p.id)+'" '+(JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(expression)?"selected":"")+'>'+esc(meta.labels?.preset?.[p.id]||p.name||p.id)+'</option>').join("")+'</select></label>'+
      '</div>'+
      '<div id="condition-list" class="filter-list"></div>',
      '<button data-action="clear-filter">清除全部</button>'+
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
    modalContent("筛选器",message(e),"",token);
  }
}
function conditionArray(section) {
  return section==="r"?draft.required.conditions:draft.groups[Number(section.slice(1))].conditions;
}
function renderConditions() {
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
    return '<div class="condition-row"><div class="condition-field"><select data-field-key="'+key+'" aria-label="字段">'+fields.map(([keyName,meta])=>
      '<option value="'+esc(meta.column)+'" '+(meta.column===f.column?"selected":"")+'>'+esc(labels[keyName]||keyName)+'</option>').join("")+'</select>'+levelSelect+'</div>'+value+
      '<button class="text-button filter-remove" data-remove-condition="'+key+'">移除</button></div>';
  }).join("");
  const card=(id,title,sub,conditions,headExtra="")=>'<section class="filter-card">'+
    '<header class="filter-card-head"><div class="filter-card-title"><b>'+title+'</b>'+sub+'</div>'+
    '<div class="filter-card-actions">'+headExtra+'<button class="filter-add" data-add-condition="'+id+'">＋ 添加条件</button></div></header>'+
    (conditions.length?'<div class="condition-head" aria-hidden="true"><span>字段</span><span>条件值</span><span></span></div><div class="filter-rows">'+rowsFor(id,conditions)+'</div>':
      '<div class="filter-empty">还没有条件，点右上角「添加条件」</div>')+'</section>';
  const join=draft.groups.length?'<div class="filter-join"><span>条件组之间</span><select id="group-join"><option value="any" '+(draft.group_join!=="all"?"selected":"")+'>任一组满足</option><option value="all" '+(draft.group_join==="all"?"selected":"")+'>全部组满足</option></select></div>':"";
  $("condition-list").innerHTML=card("r","必须满足",'<span class="muted">全部条件同时成立</span>',draft.required.conditions)+join+
    draft.groups.map((g,i)=>card("g"+i,"条件组 "+(i+1),
      '<label class="filter-inline">组内 <select data-group-match="'+i+'"><option value="all" '+(g.match!=="any"?"selected":"")+'>全部满足</option><option value="any" '+(g.match==="any"?"selected":"")+'>任一满足</option></select></label>',
      g.conditions||[],'<button class="text-button filter-remove-group" data-remove-group="'+i+'">移除组</button>')).join("");
  $("condition-list").onchange=e=>{
    const t=e.target,d=t.dataset;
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
  const token=modal("列设置",'<div class="empty">正在读取字段…</div>');
  try {
    const meta=getScanner();
    if(token!==dialogToken() || !$("dialog").open)return;
    const labels=meta.labels?.fields||{};
    columnDraft=new Set(columns);
    modalContent("列设置",'<input id="column-search" placeholder="搜索字段" aria-label="搜索字段"><div id="column-options"></div>',
      '<button class="primary" data-action="apply-columns">应用</button>',token);
    const fields=meta.columnFields||[];
    const render=()=>{
      const q=$("column-search").value.trim().toLowerCase();
      const groups=new Map();
      for(const f of fields) {
        const label=labels[f.key]||f.key;
        if(q && ![label,f.key,f.column].some(v=>String(v).toLowerCase().includes(q)))continue;
        if(!groups.has(f.group))groups.set(f.group,[]);
        groups.get(f.group).push('<label><input type="checkbox" data-column="'+esc(f.column)+'" '+
          (columnDraft.has(f.column)?"checked":"")+'> '+esc(label)+'</label>');
      }
      $("column-options").innerHTML=[...groups].map(([g,items])=>'<section class="column-group"><h3>'+
        esc(meta.labels?.groups?.[g]||g)+'</h3><div class="column-options">'+items.join("")+'</div></section>').join("")||
        '<div class="empty">无匹配字段</div>';
    };
    $("column-search").oninput=render;
    $("column-options").onchange=e=>{
      const c=e.target.dataset.column;if(c==null)return;
      if(e.target.checked)columnDraft.add(c);else columnDraft.delete(c);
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
function addGroup() {draft.groups.push({match:"all",enabled:true,conditions:[]});renderConditions();}
function addCondition(section) {conditionArray(section).push({});renderConditions();}
function removeCondition(key) {
  const [sectionId,i]=key.split(":");conditionArray(sectionId).splice(Number(i),1);renderConditions();
}
function removeGroup(index) {draft.groups.splice(Number(index),1);renderConditions();}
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
  const nav=state.page==="stocks"?rows:stockNavRows();
  const i=nav.findIndex(r=>r.symbol===state.symbol),next=nav[i+dir];
  if(i>=0 && next) {
    if(state.page==="stocks") {
      selectInlineStock(next.symbol);
      document.querySelector(".stock-results tr.selected")?.scrollIntoView({block:"nearest"});
    } else go("stock",next.symbol);
  }
}

let stockMenu=null;
function closeStockMenu() {
  stockMenu?.remove();stockMenu=null;
}
function chooseConceptRemoval(symbol, concepts) {
  if(concepts.length===1)return removeStockMembership(symbol,concepts[0]);
  modal("移出概念清单",'<div class="dialog-fields"><label for="remove-concept">选择概念</label>'+
    '<select id="remove-concept">'+concepts.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join("")+'</select></div>',
    '<button class="danger" data-action="remove-stock-concept" data-symbol="'+esc(symbol)+'">移出</button>');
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
  buttons[1].onclick=()=>{closeStockMenu();removeStockMembership(symbol);};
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
  buyOpen: d => selectInlineStock(d.buySymbol,d.buyLevel),
  stockSort: d => setStockSort(d.stockSort),
  removeCondition: d => removeCondition(d.removeCondition),
  addCondition: d => addCondition(d.addCondition),
  removeGroup: d => removeGroup(d.removeGroup),
};
export const clickActions = {
  "remove-stock-concept": (_,el) => removeStockMembership(el.dataset.symbol,$("remove-concept").value),
  filters: () => openFilters(),
  columns: () => openColumns(),
  "add-group": () => addGroup(),
  "apply-filter": () => applyFilter(),
  "clear-filter": () => clearFilter(),
  "apply-columns": () => applyColumns(),
};
