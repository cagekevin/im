"use strict";
// 路由与页面切换：hash 路由、go/openStock、滚动恢复、请求生命周期与页面 loader 注入。
// 股票页是唯一详情工作区：`#/stocks/US.XXX` 直达选中该票；旧 `#/stock/US.XXX` 兼容重定向。
import { state } from "./state.js";
import { $, esc, resetPlots, message } from "./ui.js";
import { isAbortError } from "./api.js";
let previousPage=null;
let loaders={};
let requestId=0;
let pageAbort=null;
let refreshId=0;
let refreshAbort=null;
const PAGES=["market","concepts","stocks","plans"];
function stockHash(symbol) { return "#/stocks"+(symbol?"/"+encodeURIComponent(symbol):""); }
export function replaceStocksSymbol(symbol) {
  const hash=state.page==="plans"?"#/plans"+(symbol?"/"+encodeURIComponent(symbol):""):stockHash(symbol);
  if(location.hash!==hash) history.replaceState(null,"",hash);
}
function singleParam(parts, index) {
  return parts[index]?decodeURIComponent(parts[index]):null;
}
function parseHash() {
  const parts=location.hash.slice(2).split("/");
  let raw=parts[0]||"market";
  const symbol=singleParam(parts,1);
  if(raw==="stock") {
    raw="stocks";
    const target=stockHash(symbol);
    if(location.hash!==target) history.replaceState(null,"",target);
  }
  return {page:PAGES.includes(raw)?raw:"market", symbol};
}
function abortRefresh() {
  refreshId++;
  refreshAbort?.abort();
  refreshAbort=null;
}
export function currentRequest() { return requestId; }
export function isCurrentRequest(id) { return id === requestId; }
export function isCurrentRefresh(id) { return id === refreshId; }
export function go(page, symbol) {
  const hash="#/"+page+(symbol?"/"+encodeURIComponent(symbol):"");
  if (location.hash === hash) { route(); return; }
  history.pushState(null, "", hash);  // 改 hash 会让浏览器找不到锚点就滚到顶；pushState 不滚动
  route();
}
export function openStock(symbol) {
  const hash=stockHash(symbol);
  if(state.page==="stocks") {
    if(location.hash===hash) { route(); return; }
    history.replaceState(null,"",hash);  // 页内跳转直接换当前票，不堆逐只股票历史
  } else {
    history.pushState(null,"",hash);
  }
  route();
}
export function route() {
  if(previousPage) state.scroll[previousPage]=window.scrollY;
  const parsed=parseHash();
  state.page=parsed.page;
  previousPage=state.page;
  if(parsed.symbol) state.symbol=parsed.symbol;
  document.querySelectorAll("[data-page]").forEach(a => {
    if (a.dataset.page === state.page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  const context=state.page==="stocks" && parsed.symbol ? {resetFilters:true} : undefined;
  loadPage(context);
}
export async function loadPage(context=undefined) {
  const id=++requestId;
  abortRefresh();
  pageAbort?.abort();
  const controller=new AbortController();
  pageAbort=controller;
  window.LadderChart?.destroyAll();
  resetPlots();
  $("view").innerHTML='<div class="empty">正在加载…</div>';
  try {
    const loader=loaders[state.page];
    if(loader?.load) await loader.load(id, {signal:controller.signal, context});
    if(id===requestId) requestAnimationFrame(()=>{
      if(id===requestId) window.scrollTo(0,state.scroll[state.page]||0);
    });
  } catch(e) {
    if(isAbortError(e)) return;
    if(id===requestId) $("view").innerHTML=message(e)+'<button data-action="retry">重试</button>';
  }
}
export async function refreshPage(skipBusy=false) {
  const page=state.page;
  const loader=loaders[page];
  if(!loader?.refresh || (skipBusy && refreshAbort)) return;
  const id=++refreshId;
  refreshAbort?.abort();
  const controller=new AbortController();
  refreshAbort=controller;
  try {
    await loader.refresh(id, {signal:controller.signal});
    if(id===refreshId && refreshAbort===controller) $("refresh-error")?.remove();
  } catch(e) {
    if(isAbortError(e)) return;
    if(id===refreshId && state.page===page) {
      $("refresh-error")?.remove();
      $("view").insertAdjacentHTML("afterbegin",'<div id="refresh-error" class="error" role="alert">刷新失败，保留上次数据 · '+esc(e.message)+' <button data-action="retry">重试</button></div>');
    }
  } finally {
    if(refreshAbort===controller)refreshAbort=null;
  }
}
export function retryPage() {
  if($("view").querySelector(".panel")) return refreshPage();
  return loadPage();
}
export function startRouter(pageLoaders) {
  loaders=pageLoaders;
  window.addEventListener("hashchange",route);
  route();
}
