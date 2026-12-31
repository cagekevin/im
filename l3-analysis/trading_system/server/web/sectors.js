"use strict";
// 板块页：板块比较表、选中板块的走势与成员列表、维护板块弹窗。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, signed, levelLabel, panel, table, linePlot, bindPlots, message, modal, modalActions } from "./ui.js";
import { overview, fetchSectorMembers, postConcepts, isAbortError } from "./api.js";
import { go, openStock, isCurrentRequest, isCurrentRefresh } from "./router.js";
const sectorSplit=window.matchMedia("(min-width: 900px)");
const sortLabels={rs:"RS",d5:"5 日 RS 变化",d20:"20 日 RS 变化",rankChange:"排名变化",r20:"20 日超额",r60:"60 日超额",daily:"当日"};
let tableScroll={top:0,left:0};
let sectorData=null, sectorLevelLabels={};
let sectorView={name:null,sub:null,sort:"rs",desc:true};
let pageSignal=null;
let memberAbort=null;
// 板块成员按 RS 降序、缺 RS 排末尾。列表、跳转和个股页组内名次共用这一个比较器。
export function sortedSectorMembers(rows) {
  return rows.slice().sort((a,b)=>a.rs==null?(b.rs==null?0:1):b.rs==null?-1:b.rs-a.rs);
}
export async function loadSectors(id, {signal}={}) {
  pageSignal=signal;
  const d=await overview("sectors", {}, {signal}); if(!isCurrentRequest(id))return;
  sectorData=d;sectorLevelLabels=d.levelLabels||{}; renderSectors();
}
export async function refreshSectors(id, {signal}={}) {
  const scrollY=window.scrollY;
  const d=await overview("sectors", {}, {signal});
  if(!isCurrentRefresh(id))return;
  sectorData=d;sectorLevelLabels=d.levelLabels||{};
  if(state.page!=="sectors")return;
  renderSectors({preserveMemberScroll:true, signal});
  if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
}
export function renderSectors(options={}) {
  const d=sectorData; if(!d)return;
  const oldWrap=document.querySelector(".sector-workspace .table-wrap");
  if(oldWrap)tableScroll={top:oldWrap.scrollTop,left:oldWrap.scrollLeft};
  const oldMember=document.querySelector(".sector-member-list");
  const memberScroll=options.preserveMemberScroll && oldMember ? oldMember.scrollTop : 0;
  const key=sectorView.sort;
  const get=(r,k)=>k==="d5"?r.changes?.["5"]:k==="d20"?r.changes?.["20"]:
    k==="r20"?r.returns?.["20"]?.excess:k==="r60"?r.returns?.["60"]?.excess:k==="daily"?r.dailyAvg:r[k];
  const rows=d.rows.slice().sort((a,b)=>{
    const x=get(a,key),y=get(b,key);if(x==null)return y==null?0:1;if(y==null)return -1;
    return (x-y)*(sectorView.desc?-1:1);
  });
  const sort=(label,k)=>'<button class="head-button" data-sector-sort="'+k+'">'+label+(key===k?(sectorView.desc?" ↓":" ↑"):"")+'</button>';
  const sortControl='<label class="sector-sort-control">排序 <select id="sector-sort">'+
    Object.entries(sortLabels).map(([k,v])=>
      '<option value="'+k+'" '+(k===key?"selected":"")+'>'+v+'</option>').join("")+
    '</select></label><button class="sector-sort-control" data-action="reverse-sector-sort" aria-label="切换排序方向">'+(sectorView.desc?"↓":"↑")+'</button>';
  let plots={};
  if(sectorSplit.matches && !rows.some(r=>r.name===sectorView.name))sectorView.name=rows[0]?.name||null;
  const selected=rows.find(r=>r.name===sectorView.name);
  let detail="";
  if(selected) {
    const rs=[{name:"RS 均值",points:selected.rsHistory,total:selected.total,connectGaps:true}];
    const curve=[{name:"成员等权走势",scale:"curve",points:selected.curve,total:selected.total,digits:3}];
    if(selected.curveBenchmark?.length)curve.push({name:"SPY",scale:"curve",points:selected.curveBenchmark,digits:3});
    plots={sectorRs:rs,sectorCurve:curve};
    const subs=d.subgroups.filter(x=>x.concept===selected.name && x.sub);
    const overlaps=(selected.overlaps||[]).map(o=>esc(o.name)+' '+o.shared+'/'+selected.total+'（'+o.members.map(esc).join("·")+'）').join("；");
    detail='<div class="sector-detail-inner">'+
      '<div class="sector-detail-title"><strong>'+esc(selected.name)+'</strong>'+
      '<span class="muted">'+selected.total+' 只成员 · RS '+esc(selected.rsDate||"—")+' · '+esc(levelLabel(sectorLevelLabels,"daily"))+' '+esc(selected.dailyDate||"—")+'</span></div>'+
      (overlaps?'<div class="sector-note muted">重叠：'+overlaps+'</div>':"")+
      '<div class="sector-figures">'+
        '<span>'+sortLabels.d5+' <b class="'+tone(selected.changes?.["5"])+'">'+signed(selected.changes?.["5"])+'</b></span>'+
        '<span>'+sortLabels.d20+' <b class="'+tone(selected.changes?.["20"])+'">'+signed(selected.changes?.["20"])+'</b></span>'+
        '<span>'+sortLabels.rankChange+' <b class="'+tone(selected.rankChange)+'">'+(selected.rankChange==null?"—":(selected.rankChange>0?"+":"")+selected.rankChange)+'</b></span>'+
        ["20","60"].map(n=>{const ret=selected.returns?.[n]||{};
          return '<span title="'+esc("成员等权收益 "+pct(ret.value))+'">'+sortLabels["r"+n]+' <b class="'+tone(ret.excess)+'">'+pct(ret.excess)+'</b></span>';}).join("")+
      '</div>'+
      '<div class="grid plot-grid">'+linePlot("sectorRs",rs)+linePlot("sectorCurve",curve)+'</div>'+
      (selected.curveReason?'<div class="toolbar muted">'+esc(selected.curveReason)+'</div>':"")+
      '<div class="sector-members"><div class="toolbar"><b>成员</b><span id="sector-extremes" class="muted"></span>'+
      (subs.length?'<select id="sector-member-sub" aria-label="成员子类"><option value="">全部成员</option>'+
        subs.map(x=>'<option value="'+esc(x.sub)+'" '+(sectorView.sub===x.sub?'selected':'')+'>'+esc(x.sub)+'</option>').join("")+'</select>':"")+
      '</div><div class="sector-member-list"><div class="empty">正在读取成员…</div></div></div></div>';
  }
  const body=rows.map(r=>'<tr data-sector="'+esc(r.name)+'" class="'+(r.name===sectorView.name?'selected':'')+'"><td><button class="text-button link" data-open-sector="'+esc(r.name)+'" aria-expanded="'+(r.name===sectorView.name)+'">'+esc(r.name)+'</button> <small class="muted">'+r.total+' 只</small></td>'+
    '<td>'+fmt(r.rs,1)+'</td>'+
    ["5","20"].map(n=>'<td class="'+tone(r.changes?.[n])+'">'+signed(r.changes?.[n])+'</td>').join("")+
    '<td class="'+tone(r.rankChange)+'">'+(r.rankChange==null?"—":(r.rankChange>0?"+":"")+r.rankChange)+'</td>'+
    ["20","60"].map(n=>{const ret=r.returns?.[n]||{};
      return '<td class="'+tone(ret.excess)+'"'+(ret.value!=null?' title="'+esc("成员等权收益 "+pct(ret.value))+'">':"")+'>'+pct(ret.excess)+'</td>';}).join("")+
    '<td class="'+tone(r.dailyAvg)+'">'+(r.dailyN?pct(r.dailyAvg)+' · <span class="up">'+r.up+'↑</span> <span class="down">'+r.down+'↓</span>':"—")+'</td></tr>'+
    (!sectorSplit.matches && r.name===sectorView.name?'<tr class="sector-detail"><td colspan="8">'+detail+'</td></tr>':""));
  const bench=d.benchmark||{};
  const benchNote=bench.date?'<div class="sector-benchmark muted">基准 '+esc(bench.symbol||"")+'：20 日 '+pct(bench.returns?.["20"])+' · 60 日 '+pct(bench.returns?.["60"])+'（'+esc(bench.date)+'）</div>':"";
  $("view").innerHTML='<div class="sector-workspace '+(sectorSplit.matches?'sector-split split':'')+'">'+
    panel("板块比较",table(["板块",sort(sortLabels.rs,"rs"),sort(sortLabels.d5,"d5"),sort(sortLabels.d20,"d20"),sort(sortLabels.rankChange,"rankChange"),sort(sortLabels.r20,"r20"),sort(sortLabels.r60,"r60"),sort(sortLabels.daily,"daily")],body)+benchNote,'<div class="inline"><button data-action="manage-sectors">维护板块</button>'+sortControl+'</div>')+
    (sectorSplit.matches?'<div class="splitter splitter-static" aria-hidden="true"></div><section class="panel sector-inspector">'+(detail||'<div class="empty">暂无板块</div>')+'</section>':"")+'</div>';
  bindPlots(plots);
  if(selected) {
    if($("sector-member-sub"))$("sector-member-sub").onchange=e=>{
      sectorView.sub=e.target.value;loadSectorMembers(selected.name,sectorView.sub);
    };
    loadSectorMembers(selected.name,sectorView.sub||null,{scrollTop:memberScroll,signal:options.signal||null});
  }
  const wrap=document.querySelector(".sector-workspace .table-wrap");
  if(wrap){
    wrap.addEventListener("scroll",()=>{tableScroll={top:wrap.scrollTop,left:wrap.scrollLeft};},{passive:true});
    wrap.scrollTop=tableScroll.top;wrap.scrollLeft=tableScroll.left;
  }
  $("sector-sort").onchange=e=>{sectorView.sort=e.target.value;sectorView.desc=true;renderSectors();};
}
export function selectSector(name) {
  if(sectorView.name===name)return;
  const row=[...document.querySelectorAll("[data-sector]")].find(el=>el.dataset.sector===name);
  if(!row)return;
  const top=row.getBoundingClientRect().top, wrap=row.closest(".table-wrap");
  const left=wrap.scrollLeft, scroll=wrap.scrollTop;
  sectorView.name=name;sectorView.sub=null;renderSectors();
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
sectorSplit.addEventListener("change",()=>{if(state.page==="sectors" && sectorData)renderSectors();});
function setSectorSort(k) {
  sectorView.desc=sectorView.sort===k?!sectorView.desc:true;
  sectorView.sort=k;renderSectors();
}
function reverseSectorSort() {
  sectorView.desc=!sectorView.desc;renderSectors();
}
export async function loadSectorMembers(concept,sub,options={}) {
  const host=document.querySelector(".sector-member-list");if(!host)return;
  const scrollTop=options.scrollTop||0;
  const extraSignal=options.signal||null;
  const request=host._request=(host._request||0)+1;
  memberAbort?.abort();
  const controller=new AbortController();
  memberAbort=controller;
  const links=[];
  for(const source of [pageSignal, extraSignal]) {
    if(!source)continue;
    if(source.aborted)controller.abort();
    else {
      const onAbort=()=>controller.abort();
      source.addEventListener("abort",onAbort,{once:true});
      links.push([source,onAbort]);
    }
  }
  host.innerHTML='<div class="empty">正在读取成员…</div>';
  try {
    const d=await fetchSectorMembers(concept,sub,{signal:controller.signal});
    if(!host.isConnected || request!==host._request)return;
    const rows=sortedSectorMembers(d.rows);
    host._rows=rows;
    host._meta={levels:d.levels||[],levelLabels:d.levelLabels||{},buyPointLabels:d.buyPointLabels||{}};
    const scored=rows.filter(r=>r.rs!=null);
    const extremes=$("sector-extremes");
    if(extremes && scored.length)extremes.textContent="RS 最高 "+scored[0].symbol+" "+fmt(scored[0].rs,0)+" · 最低 "+scored[scored.length-1].symbol+" "+fmt(scored[scored.length-1].rs,0);
    host.innerHTML=rows.map(r=>{
      const k=r.rs!=null?scored.indexOf(r)+1:null;
      return '<button data-member-stock="'+esc(r.symbol)+'"><span>'+(k!=null?'<small class="muted">#'+k+'</small> ':"")+esc(r.symbol)+' · '+esc(r.name)+'</span>'+
        '<span class="muted">RS '+fmt(r.rs,0)+' · 20 日涨跌 <b class="'+tone(r.chg20)+'">'+pct(r.chg20)+'</b> · 日涨跌 <b class="'+tone(r.change)+'">'+pct(r.change)+'</b></span></button>';
    }).join("")||'<div class="empty">暂无成员</div>';
    if(scrollTop)host.scrollTop=scrollTop;
  } catch(e) {
    if(isAbortError(e))return;
    if(host.isConnected && request===host._request)host.innerHTML=message(e);
  } finally {
    for(const [source,onAbort] of links)source.removeEventListener("abort",onAbort);
  }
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
        (sectorData?.rows||[]).map(r=>'<option>'+esc(r.name)+'</option>').join("")+'</select>'+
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
    const sectors=await overview("sectors");
    sectorData=sectors;sectorLevelLabels=sectors.levelLabels||{};
    if(resultNode)resultNode.textContent="已保存";
    if(state.page==="sectors") {
      const scrollY=window.scrollY;
      renderSectors({preserveMemberScroll:true});
      if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
    }
  } catch(e) {if(resultNode)resultNode.textContent=e.message; else throw e;}
}
// 每个元素只携带一个动作属性；动作分发不再依赖模块注册顺序。
export const dataActions = {
  openSector: async d => {
    const concept=d.openSector;
    const sub=sectorView.name===concept?sectorView.sub:null;
    try {
      const members=await fetchSectorMembers(concept,sub,{signal:pageSignal});
      const rows=sortedSectorMembers(members.rows);
      if(rows[0])openStock(rows[0].symbol,{rows,levels:members.levels||[],levelLabels:members.levelLabels||{},buyPointLabels:members.buyPointLabels||{}});
    } catch(e) {
      if(!isAbortError(e))modal("读取成员失败",message(e));
    }
  },
  goSector: d => { sectorView.name=d.goSector; sectorView.sub=null; go("sectors"); },
  selectSector: d => selectSector(d.selectSector),
  sectorSort: d => setSectorSort(d.sectorSort),
  memberStock: (d, el) => {
    const wrap=document.querySelector(".sector-workspace .table-wrap");
    if(wrap)tableScroll={top:wrap.scrollTop,left:wrap.scrollLeft};
    const list=el.closest(".sector-member-list");
    const rows=list?._rows;
    if(rows)openStock(d.memberStock,{rows,...(list._meta||{})});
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
