"use strict";
// 应用入口：只做装配与全局壳（全局搜索、一次点击委托、快捷键、启动）；页面与工具在各自模块。
import { state } from "./state.js";
import { $, esc, modal, message } from "./ui.js";
import { overview } from "./api.js";
import { startRouter, openStock, loadPage } from "./router.js";
import { bindSplitters } from "./splitter.js";
import { loadMarket } from "./market.js";
import * as sectors from "./sectors.js";
import * as stocks from "./stocks.js";
import * as stock from "./stock.js";
import { bindTools, opendStatus, polling, dataActions as toolsDataActions, clickActions as toolsClickActions } from "./tools.js";
const appDataActions = {
  open: d => {
    if(state.page==="stocks") stocks.selectInlineStock(d.open);
    else {state.navRows=undefined;openStock(d.open);}
  },
  globalOpen: d => {
    $("search-results").hidden=true;$("global-search").value="";state.navRows=undefined;openStock(d.globalOpen);
  },
  peer: d => {state.navRows=undefined;openStock(d.peer);},
};
const appClickActions = {
  retry: () => loadPage(!!$("view").querySelector(".panel")),
  "close-dialog": () => $("dialog").close(),
};
const dataActions = Object.assign({}, appDataActions, sectors.dataActions, stocks.dataActions, stock.dataActions, toolsDataActions);
const clickActions = Object.assign({}, appClickActions, sectors.clickActions, stocks.clickActions, toolsClickActions);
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
    (i===searchActive?' class="active"':'')+'>'+esc(r.symbol)+'</button>').join("")||'<div class="empty">无匹配</div>';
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
  else if(e.key==="Enter"){e.preventDefault();dataActions.globalOpen({globalOpen:searchMatches[searchActive].symbol});}
}
function bindClickDelegation() {
  document.addEventListener("click",async e=>{
    const el=e.target.closest("button");
    if(!el) {
      const stockRow=e.target.closest("[data-stock-row]");
      if(stockRow){stocks.selectInlineStock(stockRow.dataset.stockRow);return;}
      const sectorRow=e.target.closest("[data-sector]");
      if(sectorRow)sectors.selectSector(sectorRow.dataset.sector);
      return;
    }
    const d=el.dataset, action=d.action;
    try {
      for (const key of Object.keys(dataActions)) {
        if (key in d) {await dataActions[key](d, el);return;}
      }
      if (action && Object.hasOwn(clickActions, action)) await clickActions[action](d, el);
    }catch(err){modal("操作失败",message(err));}
  });
  document.addEventListener("click",e=>{if(!e.target.closest(".search-wrap"))$("search-results").hidden=true;});
}
function bindKeyboard() {
  document.addEventListener("keydown",e=>{
    if(!["stock","stocks"].includes(state.page) || $("dialog").open || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey ||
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
  new ResizeObserver(()=>document.documentElement.style.setProperty("--topbar-height",
    document.querySelector(".topbar").getBoundingClientRect().height+"px")).observe(document.querySelector(".topbar"));
  startRouter({market:loadMarket, sectors:sectors.loadSectors, stocks:stocks.loadStocks, stock:stock.loadStockPage});
  opendStatus();
  loadSearch();
  // 只刷新已启用轮询的显示数据，不启动抓取，不打断正在编辑的对话框。
  setInterval(()=>{
    if(polling && !$("dialog").open && document.visibilityState==="visible") loadPage(true);
  },60000);
}
boot();
