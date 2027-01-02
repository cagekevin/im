"use strict";
// 板块页：板块比较表、选中板块的走势与成员列表、维护板块弹窗。
import { state } from "./state.js";
import { $, esc, fmt, pct, tone, signed, levelLabel, panel, table, linePlot, bindPlots, message, modal, modalActions, symbolLabel } from "./ui.js";
import { overview, fetchConceptMembers, postConcepts, isAbortError } from "./api.js";
import { go, openStock, isCurrentRequest, isCurrentRefresh } from "./router.js";
const conceptSplit=window.matchMedia("(min-width: 900px)");
const MANAGE_ICON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4z"/></svg>';
const sortLabels={rs:"RS",d5:"5 日 RS 变化",d20:"20 日 RS 变化",rankChange:"排名变化",r20:"20 日超额",r60:"60 日超额",daily:"当日"};
let tableScroll={top:0,left:0};
let conceptData=null, conceptLevelLabels={};
let conceptView={name:null,sub:null,sort:"rs",desc:true};
let pageSignal=null;
let memberAbort=null;
// 板块成员按 RS 降序、缺 RS 排末尾。列表、跳转和个股页组内名次共用这一个比较器。
export function sortedConceptMembers(rows) {
  return rows.slice().sort((a,b)=>a.rs==null?(b.rs==null?0:1):b.rs==null?-1:b.rs-a.rs);
}
export async function loadConcepts(id, {signal}={}) {
  pageSignal=signal;
  const d=await overview("concepts", {}, {signal}); if(!isCurrentRequest(id))return;
  conceptData=d;conceptLevelLabels=d.levelLabels||{}; renderConcepts();
}
export async function refreshConcepts(id, {signal}={}) {
  const scrollY=window.scrollY;
  const d=await overview("concepts", {}, {signal});
  if(!isCurrentRefresh(id))return;
  conceptData=d;conceptLevelLabels=d.levelLabels||{};
  if(state.page!=="concepts")return;
  renderConcepts({preserveMemberScroll:true, signal});
  if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
}
export function renderConcepts(options={}) {
  const d=conceptData; if(!d)return;
  const oldWrap=document.querySelector(".concept-workspace .table-wrap");
  if(oldWrap)tableScroll={top:oldWrap.scrollTop,left:oldWrap.scrollLeft};
  const oldMember=document.querySelector(".concept-member-list");
  const memberScroll=options.preserveMemberScroll && oldMember ? oldMember.scrollTop : 0;
  const key=conceptView.sort;
  const get=(r,k)=>k==="d5"?r.changes?.["5"]:k==="d20"?r.changes?.["20"]:
    k==="r20"?r.returns?.["20"]?.excess:k==="r60"?r.returns?.["60"]?.excess:k==="daily"?r.dailyAvg:r[k];
  const rows=d.rows.slice().sort((a,b)=>{
    const x=get(a,key),y=get(b,key);if(x==null)return y==null?0:1;if(y==null)return -1;
    return (x-y)*(conceptView.desc?-1:1);
  });
  const sort=(label,k)=>'<button class="head-button" data-concept-sort="'+k+'">'+label+(key===k?(conceptView.desc?" ↓":" ↑"):"")+'</button>';
  const sortControl='<label class="concept-sort-control">排序 <select id="concept-sort">'+
    Object.entries(sortLabels).map(([k,v])=>
      '<option value="'+k+'" '+(k===key?"selected":"")+'>'+v+'</option>').join("")+
    '</select></label><button class="concept-sort-control" data-action="reverse-concept-sort" aria-label="切换排序方向">'+(conceptView.desc?"↓":"↑")+'</button>';
  let plots={};
  if(conceptSplit.matches && !rows.some(r=>r.name===conceptView.name))conceptView.name=rows[0]?.name||null;
  const selected=rows.find(r=>r.name===conceptView.name);
  let detail="";
  if(selected) {
    const rs=[{name:"RS 均值",points:selected.rsHistory,total:selected.total,connectGaps:true}];
    const curve=[{name:"成员等权走势",scale:"curve",points:selected.curve,total:selected.total,digits:3}];
    if(selected.curveBenchmark?.length)curve.push({name:"SPY",scale:"curve",points:selected.curveBenchmark,digits:3});
    plots={conceptRs:rs,conceptCurve:curve};
    const subs=d.subs.filter(x=>x.concept===selected.name && x.sub);
    const overlaps=(selected.overlaps||[]).map(o=>esc(o.name)+' '+o.shared+'/'+selected.total+'（'+o.members.map(esc).join("·")+'）').join("；");
    detail='<div class="concept-detail-inner">'+
      '<div class="concept-detail-title"><strong>'+esc(selected.name)+'</strong>'+
      '<span class="muted">'+selected.total+' 只成员 · RS '+esc(selected.rsAsOf||"—")+' · '+esc(levelLabel(conceptLevelLabels,"daily"))+' '+esc(selected.dailyDate||"—")+'</span></div>'+
      (overlaps?'<div class="concept-note muted">重叠：'+overlaps+'</div>':"")+
      '<div class="concept-figures">'+
        '<span>'+sortLabels.d5+' <b class="'+tone(selected.changes?.["5"])+'">'+signed(selected.changes?.["5"])+'</b></span>'+
        '<span>'+sortLabels.d20+' <b class="'+tone(selected.changes?.["20"])+'">'+signed(selected.changes?.["20"])+'</b></span>'+
        '<span>'+sortLabels.rankChange+' <b class="'+tone(selected.rankChange)+'">'+(selected.rankChange==null?"—":(selected.rankChange>0?"+":"")+selected.rankChange)+'</b></span>'+
        ["20","60"].map(n=>{const ret=selected.returns?.[n]||{};
          return '<span title="'+esc("成员等权收益 "+pct(ret.value))+'">'+sortLabels["r"+n]+' <b class="'+tone(ret.excess)+'">'+pct(ret.excess)+'</b></span>';}).join("")+
      '</div>'+
      '<div class="grid plot-grid">'+linePlot("conceptRs",rs)+linePlot("conceptCurve",curve)+'</div>'+
      (selected.curveReason?'<div class="toolbar muted">'+esc(selected.curveReason)+'</div>':"")+
      '<div class="concept-members"><div class="toolbar"><b>成员</b><span id="concept-extremes" class="muted"></span>'+
      (subs.length?'<select id="concept-member-sub" aria-label="成员子类"><option value="">全部成员</option>'+
        subs.map(x=>'<option value="'+esc(x.sub)+'" '+(conceptView.sub===x.sub?'selected':'')+'>'+esc(x.sub)+'</option>').join("")+'</select>':"")+
      '</div><div class="concept-member-list"><div class="empty">正在读取成员…</div></div></div></div>';
  }
  const body=rows.map(r=>'<tr data-concept="'+esc(r.name)+'" class="'+(r.name===conceptView.name?'selected':'')+'"><td><button class="text-button link" data-open-concept="'+esc(r.name)+'" aria-expanded="'+(r.name===conceptView.name)+'">'+esc(r.name)+'</button> <small class="muted">'+r.total+' 只</small></td>'+
    '<td>'+fmt(r.rs,1)+'</td>'+
    ["5","20"].map(n=>'<td class="'+tone(r.changes?.[n])+'">'+signed(r.changes?.[n])+'</td>').join("")+
    '<td class="'+tone(r.rankChange)+'">'+(r.rankChange==null?"—":(r.rankChange>0?"+":"")+r.rankChange)+'</td>'+
    ["20","60"].map(n=>{const ret=r.returns?.[n]||{};
      return '<td class="'+tone(ret.excess)+'"'+(ret.value!=null?' title="'+esc("成员等权收益 "+pct(ret.value))+'"':"")+'>'+pct(ret.excess)+'</td>';}).join("")+
    '<td class="'+tone(r.dailyAvg)+'">'+(r.dailyN?pct(r.dailyAvg)+' · <span class="up">'+r.up+'↑</span> <span class="down">'+r.down+'↓</span>':"—")+'</td></tr>'+
    (!conceptSplit.matches && r.name===conceptView.name?'<tr class="concept-detail"><td colspan="8">'+detail+'</td></tr>':""));
  const bench=d.benchmark||{};
  const benchNote=bench.date?'<div class="concept-benchmark muted">基准 '+esc(symbolLabel(bench.symbol||""))+'：20 日 '+pct(bench.returns?.["20"])+' · 60 日 '+pct(bench.returns?.["60"])+'（'+esc(bench.date)+'）</div>':"";
  $("view").innerHTML='<div class="concept-workspace '+(conceptSplit.matches?'concept-split split':'')+'">'+
    panel("板块比较",table(["板块",sort(sortLabels.rs,"rs"),sort(sortLabels.d5,"d5"),sort(sortLabels.d20,"d20"),sort(sortLabels.rankChange,"rankChange"),sort(sortLabels.r20,"r20"),sort(sortLabels.r60,"r60"),sort(sortLabels.daily,"daily")],body)+benchNote,'<div class="inline"><button type="button" class="icon-button" data-action="manage-concepts" title="维护板块" aria-label="维护板块">'+MANAGE_ICON+'</button>'+sortControl+'</div>')+
    (conceptSplit.matches?'<div class="splitter splitter-static" aria-hidden="true"></div><section class="panel concept-inspector">'+(detail||'<div class="empty">暂无板块</div>')+'</section>':"")+'</div>';
  bindPlots(plots);
  if(selected) {
    if($("concept-member-sub"))$("concept-member-sub").onchange=e=>{
      conceptView.sub=e.target.value;loadConceptMembers(selected.name,conceptView.sub);
    };
    loadConceptMembers(selected.name,conceptView.sub||null,{scrollTop:memberScroll,signal:options.signal||null});
  }
  const wrap=document.querySelector(".concept-workspace .table-wrap");
  if(wrap){
    wrap.addEventListener("scroll",()=>{tableScroll={top:wrap.scrollTop,left:wrap.scrollLeft};},{passive:true});
    wrap.scrollTop=tableScroll.top;wrap.scrollLeft=tableScroll.left;
  }
  $("concept-sort").onchange=e=>{conceptView.sort=e.target.value;conceptView.desc=true;renderConcepts();};
}
export function selectConcept(name) {
  if(conceptView.name===name)return;
  const row=[...document.querySelectorAll("[data-concept]")].find(el=>el.dataset.concept===name);
  if(!row)return;
  const top=row.getBoundingClientRect().top, wrap=row.closest(".table-wrap");
  const left=wrap.scrollLeft, scroll=wrap.scrollTop;
  conceptView.name=name;conceptView.sub=null;renderConcepts();
  const next=[...document.querySelectorAll("[data-concept]")].find(el=>el.dataset.concept===name);
  if(!next)return;
  next.closest(".table-wrap").scrollLeft=left;
  next.closest(".table-wrap").scrollTop=scroll;
  next.querySelector("button").focus({preventScroll:true});
  if(conceptSplit.matches)return;
  window.scrollBy(0,next.getBoundingClientRect().top-top);
  const detail=next.nextElementSibling;
  if(detail?.classList.contains("concept-detail")) {
    const y=detail.getBoundingClientRect().top;
    const room=Math.min(250,window.innerHeight*0.4);
    if(y>window.innerHeight-room)window.scrollBy(0,y-(window.innerHeight-room));
  }
}
conceptSplit.addEventListener("change",()=>{if(state.page==="concepts" && conceptData)renderConcepts();});
function setConceptSort(k) {
  conceptView.desc=conceptView.sort===k?!conceptView.desc:true;
  conceptView.sort=k;renderConcepts();
}
function reverseConceptSort() {
  conceptView.desc=!conceptView.desc;renderConcepts();
}
export async function loadConceptMembers(concept,sub,options={}) {
  const host=document.querySelector(".concept-member-list");if(!host)return;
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
    const d=await fetchConceptMembers(concept,sub,{signal:controller.signal});
    if(!host.isConnected || request!==host._request)return;
    const rows=sortedConceptMembers(d.rows);
    const scored=rows.filter(r=>r.rs!=null);
    const extremes=$("concept-extremes");
    if(extremes && scored.length)extremes.textContent="RS 最高 "+symbolLabel(scored[0].symbol)+" "+fmt(scored[0].rs,0)+" · 最低 "+symbolLabel(scored[scored.length-1].symbol)+" "+fmt(scored[scored.length-1].rs,0);
    host.innerHTML=rows.map(r=>{
      const k=r.rs!=null?scored.indexOf(r)+1:null;
      const code=symbolLabel(r.symbol), name=r.name && r.name!==r.symbol && r.name!==code ? ' · '+esc(r.name) : '';
      return '<button data-member-stock="'+esc(r.symbol)+'"><span>'+(k!=null?'<small class="muted">#'+k+'</small> ':"")+esc(code)+name+'</span>'+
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
function manageSymbolInput() {
  const raw=$("manage-symbol").value.trim().toUpperCase();
  if(!raw)return "";
  return raw.startsWith("US.")?raw:"US."+raw;
}
function openManageConcepts() {
  pendingRemoval=null;
  modal("维护板块",'<div class="dialog-form dialog-section"><div class="section-heading"><h3>创建板块</h3><p>输入名称，建立新的板块。</p></div>'+
      '<div class="dialog-fields"><label for="new-concept">板块名称</label><div class="dialog-actions">'+
      '<input id="new-concept" placeholder="输入新板块名称" autocomplete="off">'+
      '<button class="primary" data-action="new-concept">新建</button></div></div></div>'+
    '<div class="dialog-form dialog-section"><div class="section-heading"><h3>管理成员</h3><p>选择板块并填写股票代码。移除前会再次确认。</p></div>'+
      '<div class="dialog-fields">'+
      '<label for="manage-concept">板块</label><select id="manage-concept">'+
        (conceptData?.rows||[]).map(r=>'<option>'+esc(r.name)+'</option>').join("")+'</select>'+
      '<label for="manage-sub">子类</label><input id="manage-sub" placeholder="输入子类" autocomplete="off">'+
      '<label for="manage-symbol">代码</label><input id="manage-symbol" placeholder="例如 AAPL" autocomplete="off"></div>'+
      '<div class="dialog-actions"><button class="primary" data-action="add-member">添加成员</button>'+
      '<button data-action="remove-member">移除成员</button></div>'+
    '<p id="manage-result" role="status" aria-live="polite"></p></div>');
  for(const id of ["manage-concept","manage-sub","manage-symbol"]) {
    $(id).addEventListener("input",()=>{if(pendingRemoval)cancelMemberRemoval();});
  }
}
function requestMemberRemoval() {
  if(!$("manage-concept").value || !manageSymbolInput()) {
    $("manage-result").textContent="请先选择板块并填写股票代码。";
    return;
  }
  pendingRemoval={action:"remove",concept:$("manage-concept").value,sub:$("manage-sub").value.trim(),symbol:manageSymbolInput()};
  const {concept,sub,symbol}=pendingRemoval;
  $("manage-result").textContent='确认移除 '+concept+(sub?" / "+sub:"")+" · "+symbolLabel(symbol)+'？';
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
  if(body)return saveConceptMember("remove-member",body);
}
async function saveConceptMember(action, removal=null) {
  const resultNode=$("manage-result");
  try {
    if(pendingRemoval)cancelMemberRemoval();
    const body=removal || (action==="new-concept"?{action:"addconcept",concept:$("new-concept").value.trim()}:
      {action:"add",concept:$("manage-concept").value,sub:$("manage-sub").value.trim(),symbol:manageSymbolInput()});
    await postConcepts(body);
    document.dispatchEvent(new Event("watchlist-changed"));
    const concepts=await overview("concepts");
    conceptData=concepts;conceptLevelLabels=concepts.levelLabels||{};
    if(resultNode)resultNode.textContent="已保存";
    if(state.page==="concepts") {
      const scrollY=window.scrollY;
      renderConcepts({preserveMemberScroll:true});
      if(window.scrollY!==scrollY)window.scrollTo(0,scrollY);
    }
  } catch(e) {if(resultNode)resultNode.textContent=e.message; else throw e;}
}
// 每个元素只携带一个动作属性；动作分发不再依赖模块注册顺序。
export const dataActions = {
  openConcept: async d => {
    const concept=d.openConcept;
    const sub=conceptView.name===concept?conceptView.sub:null;
    try {
      const members=await fetchConceptMembers(concept,sub,{signal:pageSignal});
      const rows=sortedConceptMembers(members.rows);
      if(rows[0])openStock(rows[0].symbol);
    } catch(e) {
      if(!isAbortError(e))modal("读取成员失败",message(e));
    }
  },
  goConcept: d => { conceptView.name=d.goConcept; conceptView.sub=null; go("concepts"); },
  selectConcept: d => selectConcept(d.selectConcept),
  conceptSort: d => setConceptSort(d.conceptSort),
  memberStock: d => {
    const wrap=document.querySelector(".concept-workspace .table-wrap");
    if(wrap)tableScroll={top:wrap.scrollTop,left:wrap.scrollLeft};
    openStock(d.memberStock);
  },
};
export const clickActions = {
  "reverse-concept-sort": () => reverseConceptSort(),
  "manage-concepts": () => openManageConcepts(),
  "new-concept": () => saveConceptMember("new-concept"),
  "add-member": () => saveConceptMember("add-member"),
  "remove-member": () => requestMemberRemoval(),
  "cancel-remove-member": () => cancelMemberRemoval(),
  "confirm-remove-member": () => confirmMemberRemoval(),
};
