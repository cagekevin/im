"use strict";
// 路由与页面切换：hash 路由、go/openStock、滚动恢复、请求生命周期与页面 loader 注入。
// 两类加载严格分开：loadPage 是换页/换上下文（会销毁图表与走势图实例），
// refreshPage 只刷新当前页数据（不销毁页面 DOM / 图表实例 / 滚动位置）。
import { state } from "./state.js";
import { $, esc, resetPlots, message, symbolLabel } from "./ui.js";
import { isAbortError } from "./api.js";
let previousPage=null;
let loaders={};
let requestId=0;
let pageAbort=null;
let refreshId=0;
let refreshAbort=null;
let pendingStockContext;
function normalizeStockContext(context) {
  if (context == null) return null;
  if (Array.isArray(context)) return {rows:context.slice(), levels:[], levelLabels:{}, buyPointLabels:{}, level:null};
  return {
    rows:(context.rows||[]).slice(),
    levels:(context.levels||[]).slice(),
    levelLabels:context.levelLabels||{},
    buyPointLabels:context.buyPointLabels||{},
    level:context.level||null,
  };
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
  const hash = "#/"+page+(symbol?"/"+encodeURIComponent(symbol):"");
  if (location.hash === hash) { route(); return; }
  history.pushState(null, "", hash);  // 改 hash 会让浏览器找不到锚点就滚到顶；pushState 不滚动
  route();
}
export function openStock(symbol, context) {
  pendingStockContext = normalizeStockContext(context);
  go("stock",symbol);
}
export function route() {
  if(previousPage) state.scroll[previousPage]=window.scrollY;
  const [raw, symbol] = location.hash.slice(2).split("/");
  const keepStockView=state.page==="stock" && raw==="stock" && !!symbol && !!document.querySelector(".detail-layout");
  state.page = ["market","concepts","stocks","stock"].includes(raw) ? raw : "market";
  previousPage=state.page;
  if (symbol) state.symbol = decodeURIComponent(symbol);
  $("current-symbol").textContent = symbolLabel(state.symbol || "");
  document.querySelectorAll("[data-page]").forEach(a => {
    if (a.dataset.page === state.page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  const context=pendingStockContext;
  pendingStockContext=undefined;
  loadPage(keepStockView, state.page==="stock" ? context : undefined);
}
export async function loadPage(keep=false, context=undefined) {
  const id=++requestId;
  abortRefresh();
  pageAbort?.abort();
  const controller=new AbortController();
  pageAbort=controller;
  if(!keep) {
    window.LadderChart?.destroyAll();
    resetPlots();
    $("view").innerHTML='<div class="empty">正在加载…</div>';
  }
  try {
    const loader=loaders[state.page];
    if(loader?.load) await loader.load(id, {signal:controller.signal, context});
    if(id===requestId && !keep) requestAnimationFrame(()=>{
      if(id===requestId) window.scrollTo(0,state.scroll[state.page]||0);
    });
  } catch(e) {
    if(isAbortError(e)) return;
    if(id===requestId) {
      if(keep) {
        $("refresh-error")?.remove();
        $("view").insertAdjacentHTML("afterbegin",'<div id="refresh-error" class="error" role="alert">刷新失败，保留上次数据 · '+esc(e.message)+' <button data-action="retry">重试</button></div>');
      } else $("view").innerHTML=message(e)+'<button data-action="retry">重试</button>';
    }
  }
}
export async function refreshPage() {
  const page=state.page;
  const loader=loaders[page];
  if(!loader?.refresh) return;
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
  }
}
export function retryPage() {
  if($("view").querySelector(".panel")) return refreshPage();
  return loadPage(false);
}
export function startRouter(pageLoaders) {
  loaders=pageLoaders;
  window.addEventListener("hashchange",route);
  route();
}
