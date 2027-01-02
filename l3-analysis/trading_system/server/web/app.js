"use strict";
// 应用入口：只做装配与全局壳（全局搜索、一次点击委托、快捷键、启动）；页面与工具在各自模块。
import { state } from "./state.js";
import { $, esc, modal, message, symbolLabel } from "./ui.js";
import { overview } from "./api.js";
import { startRouter, openStock, refreshPage, retryPage } from "./router.js";
import { bindSplitters } from "./splitter.js";
import { loadMarket, refreshMarket } from "./market.js";
import * as concepts from "./concepts.js";
import * as stocks from "./stocks.js";
import * as stock from "./stock.js";
import { bindTools, opendStatus, polling, dataActions as toolsDataActions, clickActions as toolsClickActions } from "./tools.js";
const appDataActions = {
  open: d => {
    if(state.page==="stocks" || state.page==="plans") stocks.selectInlineStock(d.open);
    else openStock(d.open);
  },
  globalOpen: d => {
    $("search-results").hidden=true;$("global-search").value="";openStock(d.globalOpen);
  },
};
const appClickActions = {
  retry: () => retryPage(),
  "close-dialog": () => $("dialog").close(),
};
function dataAttrName(key) {
  let out="data-";
  for(const ch of key) {
    const lower=ch.toLowerCase();
    out+=ch===lower?ch:"-"+lower;
  }
  return out;
}
function buildActionTable(label, groups) {
  const table=new Map();
  for(const [source, actions] of groups) {
    for(const [key, fn] of Object.entries(actions||{})) {
      if(table.has(key)) {
        const prev=table.get(key);
        throw new Error("重复注册"+label+"动作："+key+"（"+prev.source+" / "+source+"）");
      }
      table.set(key,{fn,source});
    }
  }
  return table;
}
const dataActions=buildActionTable("数据",[
  ["app",appDataActions],["concepts",concepts.dataActions],["stocks",stocks.dataActions],
  ["stock",stock.dataActions],["tools",toolsDataActions],
]);
const clickActions=buildActionTable("点击",[
  ["app",appClickActions],["concepts",concepts.clickActions],["stocks",stocks.clickActions],
  ["tools",toolsClickActions],
]);
const dataAttrKeys=new Map();
for(const key of dataActions.keys()) {
  const attr=dataAttrName(key);
  if(dataAttrKeys.has(attr)) throw new Error("数据动作属性重复："+attr);
  dataAttrKeys.set(attr,key);
}
let searchRows=[];
let searchRequest=0;
let searchMatches=[];
let searchActive=0;
async function loadSearch() {
  const request=++searchRequest;
  try {
    const data=await overview("stocks");
    if(request===searchRequest)searchRows=data.rows;
  } catch(e){if(request===searchRequest)$("global-search").title=e.message;}
}
// 回车/上下键选：光标只在候选表上移动，选中项高亮并可滚进可视区。
function renderSearch() {
  const q=$("global-search").value.trim().toLowerCase(), box=$("search-results");
  if(!q){box.hidden=true;searchMatches=[];return;}
  searchMatches=searchRows.filter(r=>r.symbol.toLowerCase().includes(q)).slice(0,20);
  if(searchActive>=searchMatches.length)searchActive=Math.max(searchMatches.length-1,0);
  box.innerHTML=searchMatches.map((r,i)=>'<button data-global-open="'+esc(r.symbol)+'"'+
    (i===searchActive?' class="active"':'')+'>'+esc(symbolLabel(r.symbol))+'</button>').join("")||'<div class="empty">无匹配</div>';
  box.hidden=false;
  box.querySelector(".active")?.scrollIntoView({block:"nearest"});
}
function onSearchKey(e) {
  if(e.isComposing)return;
  if(e.key==="Escape"){$("global-search").value="";searchActive=0;renderSearch();return;}
  if($("search-results").hidden || !searchMatches.length)return;
  const last=searchMatches.length-1;
  if(e.key==="ArrowDown"){e.preventDefault();searchActive=Math.min(searchActive+1,last);renderSearch();}
  else if(e.key==="ArrowUp"){e.preventDefault();searchActive=Math.max(searchActive-1,0);renderSearch();}
  else if(e.key==="Enter"){e.preventDefault();dataActions.get("globalOpen").fn({globalOpen:searchMatches[searchActive].symbol});}
}
function bindClickDelegation() {
  document.addEventListener("click",async e=>{
    const el=e.target.closest("button");
    if(!el) {
      const stockRow=e.target.closest("[data-stock-row]");
      if(stockRow){stocks.selectInlineStock(stockRow.dataset.stockRow);return;}
      const conceptRow=e.target.closest("[data-concept]");
      if(conceptRow)concepts.selectConcept(conceptRow.dataset.concept);
      return;
    }
    try {
      const actionAttrs=el.getAttributeNames().filter(name=>dataAttrKeys.has(name));
      if(actionAttrs.length>1) throw new Error("元素同时携带多个数据动作属性："+actionAttrs.join(", "));
      const clickAction=el.dataset.action;
      if(actionAttrs.length && clickAction) throw new Error("元素同时携带点击动作和数据动作："+clickAction);
      if(actionAttrs.length===1) {
        const key=dataAttrKeys.get(actionAttrs[0]);
        await dataActions.get(key).fn(el.dataset, el);
        return;
      }
      if(clickAction && clickActions.has(clickAction)) await clickActions.get(clickAction).fn(el.dataset, el);
    }catch(err){modal("操作失败",message(err));}
  });
  document.addEventListener("click",e=>{if(!e.target.closest(".search-wrap"))$("search-results").hidden=true;});
}
function bindKeyboard() {
  document.addEventListener("keydown",e=>{
    if(!["stocks","plans"].includes(state.page) || $("dialog").open || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey ||
       e.target.closest("input,textarea,select,[contenteditable=true]"))return;
    if(e.key==="ArrowUp" || e.key==="ArrowDown") {
      e.preventDefault();
      if(!e.repeat)stocks.stepStock(e.key==="ArrowUp"?-1:1);
    }
  });
}
function boot() {
  bindTools();
  bindClickDelegation();
  bindKeyboard();
  bindSplitters();
  $("global-search").oninput=()=>{searchActive=0;renderSearch();};
  $("global-search").onkeydown=onSearchKey;
  document.addEventListener("watchlist-changed",()=>{
    searchRows=[];$("search-results").hidden=true;
    loadSearch();
  });
  new ResizeObserver(()=>document.documentElement.style.setProperty("--topbar-h",
    document.querySelector(".topbar").getBoundingClientRect().height+"px")).observe(document.querySelector(".topbar"));
  startRouter({
    market: {load:loadMarket, refresh:refreshMarket},
    concepts: {load:concepts.loadConcepts, refresh:concepts.refreshConcepts},
    stocks: {load:stocks.loadStocks, refresh:stocks.refreshStocks},
    plans: {load:stocks.loadStocks, refresh:stocks.refreshStocks},
  });
  opendStatus();
  loadSearch();
  // 只刷新已启用轮询的显示数据，不启动抓取，不打断正在编辑的对话框；刷新不重建页面与图表。
  let lastRefresh=Date.now();
  function autoRefresh(force=false) {
    const now=Date.now();
    const interval=state.page==="plans"?15000:60000;
    if((force||now-lastRefresh>=interval) && (polling||state.page==="plans") && !$("dialog").open && document.visibilityState==="visible") {lastRefresh=now;refreshPage(true);}
  }
  setInterval(()=>autoRefresh(),5000);
  document.addEventListener("visibilitychange",()=>autoRefresh(true));
  window.__appBooted=true;
}
boot();
