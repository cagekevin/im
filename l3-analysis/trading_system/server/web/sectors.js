"use strict";
// 板块页：板块比较表、选中板块的走势与成员列表、维护板块弹窗。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, signed, levelLabel, panel, table, linePlot, bindPlots, clearChart, message, modal, modalActions } from "./ui.js";
import { overview, fetchSectorMembers, postConcepts } from "./api.js";
import { go, openStock } from "./router.js";
const sectorSplit=window.matchMedia("(min-width: 700px)");
const sortLabels={rs:"RS",d5:"5 日 RS 变化",d20:"20 日 RS 变化",rankChange:"排名变化",r20:"20 日收益",r60:"60 日收益",up:"涨",down:"跌"};
let tableScroll={top:0,left:0};
function sampleTitle(n,total,label) {
  if(n==null || n>=total || !total)return "";
  return ' title="'+esc(label+'有 '+n+' 只有效数据，板块共 '+total+' 只')+'"';
}
export async function loadSectors(id) {
  const d=await overview("sectors"); if(id!==state.request)return;
  clearChart();state.sectorData=d;state.levelLabels=d.levelLabels||{}; renderSectors();
}
export function renderSectors() {
  const d=state.sectorData; if(!d)return;
  const oldWrap=document.querySelector(".sector-workspace .table-wrap");
  if(oldWrap)tableScroll={top:oldWrap.scrollTop,left:oldWrap.scrollLeft};
  const key=state.sectorSort;
  const get=(r,k)=>k==="d5"?r.changes?.["5"]:k==="d20"?r.changes?.["20"]:k==="r20"?r.returns?.["20"]?.value:k==="r60"?r.returns?.["60"]?.value:
    (k==="up"||k==="down")&&!r.dailyN?null:r[k];
  const rows=d.rows.slice().sort((a,b)=>{
    const x=get(a,key),y=get(b,key);if(x==null)return y==null?0:1;if(y==null)return -1;
    return (x-y)*(state.sectorDesc?-1:1);
  });
  const sort=(label,k)=>'<button class="head-button" data-sector-sort="'+k+'">'+label+(key===k?(state.sectorDesc?" ↓":" ↑"):"")+'</button>';
  const sortControl='<label class="sector-sort-control">排序 <select id="sector-sort">'+
    Object.entries(sortLabels).map(([k,v])=>
      '<option value="'+k+'" '+(k===key?"selected":"")+'>'+v+'</option>').join("")+
    '</select></label><button class="sector-sort-control" data-action="reverse-sector-sort" aria-label="切换排序方向">'+(state.sectorDesc?"↓":"↑")+'</button>';
  let plots={};
  if(sectorSplit.matches && !rows.some(r=>r.name===state.sector))state.sector=rows[0]?.name||null;
  const selected=rows.find(r=>r.name===state.sector);
  let detail="";
  if(selected) {
    const rs=[{name:"RS 均值",points:selected.rsHistory,total:selected.total,connectGaps:true}];
    const curve=[{name:"成员等权走势（起点 1）",points:selected.curve,total:selected.total,digits:3}];
    plots={sectorRs:rs,sectorCurve:curve};
    const subs=d.subgroups.filter(x=>x.concept===selected.name && x.sub);
    detail='<div class="sector-detail-inner">'+
      '<div class="sector-detail-title"><strong>'+esc(selected.name)+'</strong>'+
      '<span class="muted">'+selected.total+' 只成员 · RS '+esc(selected.rsDate||"—")+' · '+esc(levelLabel(state.levelLabels,"daily"))+' '+esc(selected.dailyDate||"—")+'</span></div>'+
      '<div class="sector-figures">'+
        '<span>5 日 RS <b class="'+tone(selected.changes?.["5"])+'">'+signed(selected.changes?.["5"])+'</b></span>'+
        '<span>20 日 RS <b class="'+tone(selected.changes?.["20"])+'">'+signed(selected.changes?.["20"])+'</b></span>'+
        '<span>排名变化 <b class="'+tone(selected.rankChange)+'">'+(selected.rankChange==null?"—":(selected.rankChange>0?"+":"")+selected.rankChange)+'</b></span>'+
        ["20","60"].map(n=>'<span>'+n+' 日收益 <b class="'+tone(selected.returns?.[n]?.value)+'">'+pct(selected.returns?.[n]?.value)+'</b></span>').join("")+
      '</div>'+
      '<div class="grid plot-grid">'+linePlot("sectorRs",rs)+linePlot("sectorCurve",curve)+'</div>'+
      (selected.curveReason?'<div class="toolbar muted">'+esc(selected.curveReason)+'</div>':"")+
      '<div class="sector-members"><div class="toolbar"><b>成员</b>'+
      (subs.length?'<select id="sector-member-sub" aria-label="成员子类"><option value="">全部成员</option>'+
        subs.map(x=>'<option value="'+esc(x.sub)+'" '+(state.sectorSub===x.sub?'selected':'')+'>'+esc(x.sub)+'</option>').join("")+'</select>':"")+
      '</div><div class="sector-member-list"><div class="empty">正在读取成员…</div></div></div></div>';
  }
  const body=rows.map(r=>'<tr data-sector="'+esc(r.name)+'" class="'+(r.name===state.sector?'selected':'')+'"><td><button class="text-button link" data-open-sector="'+esc(r.name)+'" aria-expanded="'+(r.name===state.sector)+'">'+esc(r.name)+'</button></td>'+
    '<td'+sampleTitle(r.rsN,r.total,"RS")+'>'+fmt(r.rs,1)+'</td>'+
    ["5","20"].map(n=>'<td class="'+tone(r.changes?.[n])+'">'+signed(r.changes?.[n])+'</td>').join("")+
    '<td class="'+tone(r.rankChange)+'">'+(r.rankChange==null?"—":(r.rankChange>0?"+":"")+r.rankChange)+
      '</td>'+
    ["20","60"].map(n=>'<td class="'+tone(r.returns?.[n]?.value)+'"'+sampleTitle(r.returns?.[n]?.n,r.total,n+" 日收益")+'>'+pct(r.returns?.[n]?.value)+'</td>').join("")+
    '<td'+sampleTitle(r.dailyN,r.total,"当日涨跌")+'><span class="up">'+(r.dailyN?r.up:"—")+'</span> / <span class="down">'+(r.dailyN?r.down:"—")+'</span></td></tr>'+
    (!sectorSplit.matches && r.name===state.sector?'<tr class="sector-detail"><td colspan="8">'+detail+'</td></tr>':""));
  $("view").innerHTML='<div class="sector-workspace '+(sectorSplit.matches?'sector-split':'')+'">'+
    panel("板块比较",table(["板块",sort(sortLabels.rs,"rs"),sort(sortLabels.d5,"d5"),sort(sortLabels.d20,"d20"),sort(sortLabels.rankChange,"rankChange"),sort(sortLabels.r20,"r20"),sort(sortLabels.r60,"r60"),sort(sortLabels.up,"up")+" / "+sort(sortLabels.down,"down")],body),'<div class="inline"><button data-action="manage-sectors">维护板块</button>'+sortControl+'</div>')+
    (sectorSplit.matches?'<section class="panel sector-inspector">'+(detail||'<div class="empty">暂无板块</div>')+'</section>':"")+'</div>';
  bindPlots(plots);
  if(selected) {
    if($("sector-member-sub"))$("sector-member-sub").onchange=e=>{
      state.sectorSub=e.target.value;loadSectorMembers(selected.name,state.sectorSub);
    };
    loadSectorMembers(selected.name,state.sectorSub||null);
  }
  const wrap=document.querySelector(".sector-workspace .table-wrap");
  if(wrap){
    wrap.addEventListener("scroll",()=>{tableScroll={top:wrap.scrollTop,left:wrap.scrollLeft};},{passive:true});
    wrap.scrollTop=tableScroll.top;wrap.scrollLeft=tableScroll.left;
  }
  $("sector-sort").onchange=e=>{state.sectorSort=e.target.value;state.sectorDesc=true;renderSectors();};
}
export function selectSector(name) {
  if(state.sector===name)return;
  const row=[...document.querySelectorAll("[data-sector]")].find(el=>el.dataset.sector===name);
  if(!row)return;
  const top=row.getBoundingClientRect().top, wrap=row.closest(".table-wrap");
  const left=wrap.scrollLeft, scroll=wrap.scrollTop;
  state.sector=name;state.sectorSub=null;renderSectors();
  const next=[...document.querySelectorAll("[data-sector]")].find(el=>el.dataset.sector===name);
  if(!next)return;
  next.closest(".table-wrap").scrollLeft=left;
  next.closest(".table-wrap").scrollTop=scroll;
  next.querySelector("button").focus({preventScroll:true});
  if(sectorSplit.matches)return;
  window.scrollBy(0,next.getBoundingClientRect().top-top);
  const detail=next.nextElementSibling;
  if(detail?.classList.contains("sector-detail")) {
    const y=detail.getBoundingClientRect().top;
    const room=Math.min(250,window.innerHeight*0.4);
    if(y>window.innerHeight-room)window.scrollBy(0,y-(window.innerHeight-room));
  }
}
sectorSplit.addEventListener("change",()=>{if(state.page==="sectors" && state.sectorData)renderSectors();});
function setSectorSort(k) {
  state.sectorDesc=state.sectorSort===k?!state.sectorDesc:true;
  state.sectorSort=k;renderSectors();
}
function reverseSectorSort() {
  state.sectorDesc=!state.sectorDesc;renderSectors();
}
export async function loadSectorMembers(concept,sub) {
  const host=document.querySelector(".sector-member-list");if(!host)return;
  const request=host._request=(host._request||0)+1;
  host.innerHTML='<div class="empty">正在读取成员…</div>';
  try {
    const d=await fetchSectorMembers(concept,sub);
    if(!host.isConnected || request!==host._request)return;
    const rows=d.rows.slice().sort((a,b)=>a.rs==null?(b.rs==null?0:1):b.rs==null?-1:b.rs-a.rs);
    host._rows=rows;state.levels=d.levels||state.levels;
    state.levelLabels=d.levelLabels||state.levelLabels;state.buyPointLabels=d.buyPointLabels||state.buyPointLabels;
    host.innerHTML=rows.map(r=>'<button data-member-stock="'+esc(r.symbol)+'"><span>'+esc(r.symbol)+' · '+esc(r.name)+'</span><span class="muted">RS '+fmt(r.rs,0)+'</span></button>').join("")||'<div class="empty">暂无成员</div>';
  } catch(e) {if(host.isConnected && request===host._request)host.innerHTML=message(e);}
}
let pendingRemoval=null;
function openManageSectors() {
  pendingRemoval=null;
  modal("维护板块",'<div class="dialog-form dialog-section"><h3>创建板块</h3>'+
      '<div class="dialog-fields"><label for="new-sector">板块名称</label><div class="dialog-actions">'+
      '<input id="new-sector" placeholder="输入新板块名称" autocomplete="off">'+
      '<button class="primary" data-action="new-sector">新建</button></div></div></div>'+
    '<div class="dialog-form dialog-section"><h3>管理成员</h3>'+
      '<div class="dialog-fields">'+
      '<label for="manage-concept">板块</label><select id="manage-concept">'+
        (state.sectorData?.rows||[]).map(r=>'<option>'+esc(r.name)+'</option>').join("")+'</select>'+
      '<label for="manage-sub">子类</label><input id="manage-sub" placeholder="输入子类" autocomplete="off">'+
      '<label for="manage-symbol">代码</label><input id="manage-symbol" placeholder="例如 US.AAPL" autocomplete="off"></div>'+
      '<div class="dialog-actions"><button class="primary" data-action="add-member">添加成员</button>'+
      '<button data-action="remove-member">移除成员</button></div>'+
    '<p id="manage-result" role="status" aria-live="polite"></p></div>');
}
function requestMemberRemoval() {
  pendingRemoval={action:"remove",concept:$("manage-concept").value,sub:$("manage-sub").value.trim(),symbol:$("manage-symbol").value.trim().toUpperCase()};
  const {concept,sub,symbol}=pendingRemoval;
  $("manage-result").textContent='确认移除 '+concept+(sub?" / "+sub:"")+" · "+symbol+'？';
  modalActions('<button data-action="cancel-remove-member">取消</button><button class="danger" data-action="confirm-remove-member">移除</button>');
}
function cancelMemberRemoval() {
  pendingRemoval=null;
  modalActions();
  if($("manage-result"))$("manage-result").textContent="";
}
function confirmMemberRemoval() {
  const body=pendingRemoval;
  cancelMemberRemoval();
  if(body)return saveSectorMember("remove-member",body);
}
async function saveSectorMember(action, removal=null) {
  const resultNode=$("manage-result");
  try {
    if(pendingRemoval)cancelMemberRemoval();
    const body=removal || (action==="new-sector"?{action:"addconcept",concept:$("new-sector").value.trim()}:
      {action:"add",concept:$("manage-concept").value,sub:$("manage-sub").value.trim(),symbol:$("manage-symbol").value.trim().toUpperCase()});
    await postConcepts(body);
    document.dispatchEvent(new Event("watchlist-changed"));
    resultNode.textContent="已保存";
    const sectors=await overview("sectors");state.sectorData=sectors;
    if(state.page==="sectors")renderSectors();
  } catch(e) {if(resultNode)resultNode.textContent=e.message; else throw e;}
}
// 事件表：goSector 必须在 selectSector 之前（个股页的概念按钮同时带两个属性，原行为是先去板块页）。
export const dataActions = {
  openSector: async d => {
    const concept=d.openSector;
    const sub=state.sector===concept?state.sectorSub:null;
    try {
      const members=await fetchSectorMembers(concept,sub);
      const rows=members.rows.slice().sort((a,b)=>a.rs==null?(b.rs==null?0:1):b.rs==null?-1:b.rs-a.rs);
      if(rows[0])openStock(rows[0].symbol,rows);
    } catch(e) {modal("读取成员失败",message(e));}
  },
  goSector: d => { state.sector=d.goSector; state.sectorSub=null; go("sectors"); },
  selectSector: d => selectSector(d.selectSector),
  sectorSort: d => setSectorSort(d.sectorSort),
  memberStock: (d, el) => {
    const wrap=document.querySelector(".sector-workspace .table-wrap");
    if(wrap)tableScroll={top:wrap.scrollTop,left:wrap.scrollLeft};
    const rows=el.closest(".sector-member-list")?._rows;
    if(rows)openStock(d.memberStock,rows);
  },
};
export const clickActions = {
  "reverse-sector-sort": () => reverseSectorSort(),
  "manage-sectors": () => openManageSectors(),
  "new-sector": () => saveSectorMember("new-sector"),
  "add-member": () => saveSectorMember("add-member"),
  "remove-member": () => requestMemberRemoval(),
  "cancel-remove-member": () => cancelMemberRemoval(),
  "confirm-remove-member": () => confirmMemberRemoval(),
};
