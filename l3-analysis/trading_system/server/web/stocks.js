"use strict";
// 股票页：列表/排序/行内选中、买点标记、筛选器与列设置弹窗；上下键切股的导航逻辑。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, levelLabel, displayTime, modal, modalContent, message, table, stockLink, spark, clearChart } from "./ui.js";
import { overview, fetchStocksList, fetchScanner } from "./api.js";
import { go, loadPage } from "./router.js";
import { loadDetail, navMatches } from "./stock.js";
function fieldLabel(column) {
  const labels=state.scanner?.labels?.fields||{};
  const found=Object.entries(state.scanner?.fields||{}).find(([,f])=>f.column===column);
  return labels[column]||(found?labels[found[0]]||found[0]:column);
}
function usesPeriod(columns,expr,meta) {
  const fields=new Map(Object.values(meta?.fields||{}).map(f=>[f.column,f]));
  const keys=[...columns,...(expr?.required?.conditions||[]).map(c=>c.field),
    ...(expr?.groups||[]).flatMap(g=>(g.conditions||[]).map(c=>c.field))];
  return keys.some(k=>fields.has(k) && fields.get(k).source!=="external" && !fields.get(k).level);
}
export async function loadStocks(id) {
  const d=await fetchStocksList({
    level:state.filterLevel,
    expression:state.expression||{required:{conditions:[]}},
    sortBy:state.stockSort||undefined,
    sortOrder:state.stockSort?(state.stockDesc?"desc":"asc"):undefined
  });
  if(id!==state.request)return;
  clearChart();
  state.allCount=d.allCount; state.levels=d.levels;
  state.levelLabels=d.levelLabels||{}; state.buyPointLabels=d.buyPointLabels||{};
  state.scanner=d.scanner;
  state.stockSort=d.sortBy||null; state.stockDesc=d.sortOrder!=="asc";
  state.rows=d.rows;
  renderStocks();
}
function sortedRows() {
  return state.rows.filter(r=>(r.symbol+" "+r.name).toLowerCase().includes(state.query.toLowerCase()));
}
function renderStocks() {
  const meta=state.scanner;
  const presets=meta?.presets||[];
  const active=presets.find(p=>JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(state.expression));
  const presetName=p=>meta.labels?.preset?.[p.id]||p.name||p.id;
  $("view").innerHTML='<section class="panel stock-toolbar"><div class="toolbar"><input id="stock-query" placeholder="搜索代码或名称" value="'+esc(state.query)+'">'+
    '<button data-action="filters">筛选'+(state.expression?" · 已应用":"")+'</button>'+
    (state.expression?'<button data-action="clear-filter">清除筛选</button>':"")+
    (usesPeriod(state.columns,state.expression,state.scanner)?'<label>筛选周期 <select id="filter-level">'+state.levels.map(l=>'<option value="'+esc(l)+'" '+(l===state.filterLevel?"selected":"")+'>'+esc(levelLabel(state.levelLabels,l))+'</option>').join("")+'</select></label>':"")+
    '<button data-action="columns">列设置</button><span class="muted" id="stock-count"></span></div>'+
    (presets.length?'<div class="stock-presets"><span class="muted">快速筛选</span><div class="preset-strip">'+
      '<button data-preset="" class="'+(!state.expression?"active":"")+'">全部</button>'+
      presets.map(p=>'<button data-preset="'+esc(p.id)+'" class="'+(active?.id===p.id?"active":"")+'">'+esc(presetName(p))+'</button>').join("")+
      '</div></div>':"")+
    (state.expression?'<div class="filter-summary muted">'+esc(describeExpression(state.expression))+'</div>':"")+
    '</section><div class="stock-workspace"><section class="panel stock-results"><div id="stock-table"></div></section>'+
    '<div id="inline-detail" class="detail-main"></div></div>';
  const applyPreset=id=>{
    state.expression=id?structuredClone(meta.presetExpressions[id]):null;
    loadPage(true);
  };
  document.querySelectorAll("[data-preset]").forEach(b=>b.onclick=()=>applyPreset(b.dataset.preset));
  const strip=document.querySelector(".preset-strip"), chosen=strip?.querySelector(".active");
  if(chosen)strip.scrollLeft=Math.max(0,chosen.offsetLeft-strip.offsetLeft-strip.clientWidth/2+chosen.clientWidth/2);
  $("stock-query").addEventListener("input",e=>{
    state.query=e.target.value;renderStockTable();selectInlineStock(state.symbol);
  });
  if($("filter-level"))$("filter-level").onchange=e=>{state.filterLevel=e.target.value;loadPage();};
  renderStockTable();
  selectInlineStock(state.symbol);
}
export function selectInlineStock(symbol, level="") {
  const rows=sortedRows();
  const selected=rows.find(r=>r.symbol===symbol)||rows[0];
  state.symbol=selected?.symbol||null;
  state.navRows=rows;
  state.navQuery="";
  if(level){state.level=level;state.chartPreset=null;}
  document.querySelectorAll("[data-stock-row]").forEach(row=>row.classList.toggle("selected",row.dataset.stockRow===state.symbol));
  if(!selected){++state.detailRequest;clearChart();$("inline-detail").innerHTML='<div class="empty">没有匹配股票</div>';return;}
  loadDetail(state.request,true);
}
function buyPointCell(points,symbol) {
  if(!Array.isArray(points) || !points.length)return '<span class="muted">无数据</span>';
  const hits=points.filter(p=>p.types?.length);
  if(!hits.length)return '<span class="muted">'+(points.some(p=>p.types==null)?"数据不全":"无买点")+'</span>';
  return hits.flatMap(p=>p.types.map(t=>'<button class="buy-point" data-buy-open="'+esc(t)+'" data-buy-level="'+esc(p.level)+'" data-buy-symbol="'+esc(symbol)+'" title="'+esc(p.asOf?displayTime(p.asOf):"时间未知")+'">'+
    esc(levelLabel(state.levelLabels,p.level))+' '+esc(state.buyPointLabels?.[t]||t)+'</button>')).join(" ");
}
function renderStockTable() {
  const rows=sortedRows();
  const sort=(label,k)=>'<button class="head-button" data-stock-sort="'+esc(k)+'">'+esc(label)+(state.stockSort===k?(state.stockDesc?" ↓":" ↑"):"")+'</button>';
  const fieldValue=(k,v)=>{
    if(v==null)return "—";
    if(typeof v==="number")return v.toLocaleString("en-US",{maximumFractionDigits:2});
    if(typeof v==="boolean")return v?"是":"否";
    if(Array.isArray(v))return v.join("、");
    return String(v);
  };
  const body=rows.map((r,i)=>{
    return '<tr data-stock-row="'+esc(r.symbol)+'" class="'+(r.symbol===state.symbol?'selected':'')+'"><td><span class="stock-cell">'+stockLink(r)+
        (r.name && r.name!==r.symbol?' <span class="stock-name muted" title="'+esc(r.name)+'">'+esc(r.name)+'</span>':"")+
        '</span></td>'+
      '<td title="'+esc(displayTime(r.asOf))+'">'+fmt(r.price)+
        '</td>'+
      '<td class="'+tone(r.change)+'">'+pct(r.change)+'</td><td class="stock-spark" title="近 60 日收盘走势">'+spark(r.spark, r.change>0?"var(--up)":r.change<0?"var(--down)":"var(--blue)")+'</td><td>'+fmt(r.rs,0)+'</td>'+
      '<td class="buy-points">'+buyPointCell(r.clBuyPoints,r.symbol)+'</td>'+
      state.columns.map(k=>{
        const src=r.extra?.fieldSources?.[k];
        return '<td'+(src?' title="'+esc(src.asOf?displayTime(src.asOf):"时间未知")+'">':"")+'>'+
          esc(fieldValue(k,r.extra?.[k]))+'</td>';
      }).join("")+
      '</tr>';
  });
  $("stock-count").textContent="显示 "+rows.length+" / "+state.allCount;
  $("stock-table").innerHTML=table([sort("代码 / 名称","symbol"),sort("最新价","price"),sort("日涨跌","change"),
    '<span title="近 60 日收盘走势">走势</span>',sort("RS","rs"),
    '<span title="各周期最新笔的买点，悬停查看数据时间">缠购买点</span>',
    ...state.columns.map(k=>sort(fieldLabel(k),k))],body,"stock-table");
}
function describeExpression(expr) {
  const label=fieldLabel;
  const required=(expr?.required?.conditions||[]).map(c=>label(c.field)+" "+
    (c.kind==="range"?[c.min==null?"":("≥"+c.min),c.max==null?"":("≤"+c.max)].filter(Boolean).join(" "):
      c.kind==="boolean"?(c.value?"是":"否"):c.pattern|| (c.values||[]).join(","))).join(" · ");
  return [required,(expr?.groups||[]).length?expr.groups.length+" 个条件组":""].filter(Boolean).join(" · ")||"未设置条件";
}
let draft=null, filterMeta=null;
async function getScanner() {
  if(!filterMeta) filterMeta=await fetchScanner(state.filterLevel,{required:{conditions:[]}});
  state.scanner=filterMeta;
  return filterMeta;
}
async function openFilters() {
  modal("筛选器",'<div class="empty">正在读取筛选字段…</div>');
  try {
    const meta=await getScanner();
    draft=structuredClone(state.expression||{required:{conditions:[]},groups:[],group_join:"any"});
    draft.required ||= {conditions:[]}; draft.required.conditions ||= []; draft.groups ||= [];
    const presets=meta.presets||[];
    modalContent("筛选器",
      '<label id="draft-level-wrap" hidden>筛选周期 <select id="draft-level">'+state.levels.map(l=>'<option value="'+esc(l)+'" '+(l===state.filterLevel?"selected":"")+'>'+esc(levelLabel(state.levelLabels,l))+'</option>').join("")+'</select></label>'+
      '<label>预设 <select id="preset-select"><option value="">自定义</option>'+presets.map(p=>
        '<option value="'+esc(p.id)+'" '+(JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(state.expression)?"selected":"")+'>'+esc(meta.labels?.preset?.[p.id]||p.name||p.id)+'</option>').join("")+'</select></label>'+
      '<div id="condition-list"></div>',
      '<button data-action="add-group">添加条件组</button><button data-action="clear-filter">清除</button>'+
      '<button data-action="close-dialog">取消</button><button class="primary" data-action="apply-filter">应用筛选</button>');
    $("preset-select").onchange=e=>{
      const exp=meta.presetExpressions?.[e.target.value];
      if(exp) {
        draft=structuredClone(exp); draft.required ||= {conditions:[]};
        draft.required.conditions ||= []; draft.groups ||= []; renderConditions();
      }
    };
    renderConditions();
  } catch(e){modalContent("筛选器",message(e));}
}
function conditionArray(section) {
  return section==="r"?draft.required.conditions:draft.groups[Number(section.slice(1))].conditions;
}
function renderConditions() {
  $("draft-level-wrap").hidden=!usesPeriod([],draft,filterMeta);
  const fields=(filterMeta.filterFields||[]).map(f=>[f.key,f]);
  const labels=filterMeta.labels?.fields||{};
  const section=(id,title,conditions)=>'<section class="condition-section"><div class="inline"><b>'+title+'</b>'+
    (id==="r"?"":'<button data-remove-group="'+id.slice(1)+'">移除组</button>')+'</div>'+
    (conditions.length?'<div class="condition-head" aria-hidden="true"><span>字段</span><span>范围 / 值</span></div>':"")+
    conditions.map((c,i)=>{
      const choice=fields.find(([,f])=>f.column===c.field)||fields[0]; if(!choice)return "";
      const [k,f]=choice; if(!c.field){c.field=f.column;c.kind=f.kind;if(f.kind==="boolean")c.value=true;}
      const key=id+":"+i;
      const input=c.kind==="range"?'<input type="number" step="any" data-bound="min" data-condition="'+key+'" placeholder="最小" value="'+esc(c.min??"")+'">'+
        '<input type="number" step="any" data-bound="max" data-condition="'+key+'" placeholder="最大" value="'+esc(c.max??"")+'">':
        c.kind==="boolean"?'<select data-bound="value" data-condition="'+key+'"><option value="true" '+(c.value!==false?"selected":"")+'>是</option><option value="false" '+(c.value===false?"selected":"")+'>否</option></select>':
        c.kind==="categorical"?'<input data-bound="values" data-condition="'+key+'" placeholder="值，用逗号分隔" value="'+esc((c.values||[]).join(","))+'">':
        '<input data-bound="pattern" data-condition="'+key+'" placeholder="包含文字" value="'+esc(c.pattern||"")+'">';
      return '<div class="condition-row"><select data-field-key="'+key+'">'+fields.map(([keyName,meta])=>
        '<option value="'+esc(meta.column)+'" '+(meta.column===f.column?"selected":"")+'>'+esc(labels[keyName]||keyName)+'</option>').join("")+'</select>'+input+
        '<button data-remove-condition="'+key+'">移除</button></div>';
    }).join("")+'<button data-add-condition="'+id+'">添加条件</button></section>';
  $("condition-list").innerHTML=section("r","必须满足",draft.required.conditions)+
    (draft.groups.length?'<label>条件组之间 <select id="group-join"><option value="any" '+(draft.group_join!=="all"?"selected":"")+'>任一组</option><option value="all" '+(draft.group_join==="all"?"selected":"")+'>全部组</option></select></label>':"")+
    draft.groups.map((g,i)=>section("g"+i,"第 "+(i+1)+" 组 · "+(g.match==="any"?"任一条件":"全部条件")+
      ' <select data-group-match="'+i+'"><option value="all" '+(g.match!=="any"?"selected":"")+'>全部</option><option value="any" '+(g.match==="any"?"selected":"")+'>任一</option></select>',g.conditions||[])).join("");
  $("condition-list").onchange=e=>{
    const t=e.target,d=t.dataset;
    if(t.id==="group-join"){draft.group_join=t.value;return;}
    if(d.groupMatch!=null){draft.groups[Number(d.groupMatch)].match=t.value;return;}
    const key=d.fieldKey||d.condition; if(!key)return;
    const [sectionId,i]=key.split(":");const arr=conditionArray(sectionId);
    if(d.fieldKey) {
      const f=fields.find(([,v])=>v.column===t.value)?.[1];
      if(f)arr[i]={field:f.column,kind:f.kind,...(f.kind==="boolean"?{value:true}:{})};
      renderConditions();return;
    }
    const c=arr[i],bound=d.bound;
    if(bound==="min"||bound==="max") c[bound]=t.value===""?null:Number(t.value);
    else if(bound==="value") c.value=t.value==="true";
    else if(bound==="values"){c.values=t.value.split(",").map(x=>x.trim()).filter(Boolean);c.mode="include";}
    else c[bound]=t.value;
  };
}
let columnDraft=new Set();
async function openColumns() {
  modal("列设置",'<div class="empty">正在读取字段…</div>');
  try {
    const meta=await getScanner(), labels=meta.labels?.fields||{};
    columnDraft=new Set(state.columns);
    modalContent("列设置",'<input id="column-search" placeholder="搜索字段" aria-label="搜索字段"><div id="column-options"></div>',
      '<button data-action="close-dialog">取消</button><button class="primary" data-action="apply-columns">应用</button>');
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
  } catch(e){modalContent("列设置",message(e));}
}
function setStockSort(k) {
  state.stockDesc=state.stockSort===k?!state.stockDesc:true;
  state.stockSort=k;loadPage(true);
}
function addGroup() {draft.groups.push({match:"all",enabled:true,conditions:[]});renderConditions();}
function addCondition(section) {conditionArray(section).push({});renderConditions();}
function removeCondition(key) {
  const [sectionId,i]=key.split(":");conditionArray(sectionId).splice(Number(i),1);renderConditions();
}
function removeGroup(index) {draft.groups.splice(Number(index),1);renderConditions();}
function applyFilter() {
  draft.groups=draft.groups.filter(g=>(g.conditions||[]).length);
  state.expression=draft.required.conditions.length||draft.groups.length?draft:null;
  state.filterLevel=$("draft-level").value;
  $("dialog").close();loadPage(true);
}
function clearFilter() {
  state.expression=null;if($("dialog").open)$("dialog").close();loadPage(true);
}
function applyColumns() {state.columns=[...columnDraft];$("dialog").close();loadPage();}
export function stepStock(dir) {
  const rows=navMatches();
  const i=rows.findIndex(r=>r.symbol===state.symbol),next=rows[i+dir];
  if(i>=0 && next) {
    if(state.page==="stocks") {
      selectInlineStock(next.symbol);
      document.querySelector(".stock-results tr.selected")?.scrollIntoView({block:"nearest"});
    } else go("stock",next.symbol);
  }
}
export const dataActions = {
  buyOpen: d => selectInlineStock(d.buySymbol,d.buyLevel),
  stockSort: d => setStockSort(d.stockSort),
  removeCondition: d => removeCondition(d.removeCondition),
  addCondition: d => addCondition(d.addCondition),
  removeGroup: d => removeGroup(d.removeGroup),
};
export const clickActions = {
  filters: () => openFilters(),
  columns: () => openColumns(),
  "add-group": () => addGroup(),
  "apply-filter": () => applyFilter(),
  "clear-filter": () => clearFilter(),
  "apply-columns": () => applyColumns(),
};