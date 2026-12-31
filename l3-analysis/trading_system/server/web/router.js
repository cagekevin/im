"use strict";
// 路由与页面切换：hash 路由、go/openStock、滚动恢复、请求序号；页面 loader 在启动时注入，不反向 import 页面模块。
import { state } from "./state.js";
import { $, esc, clearChart, message } from "./ui.js";
let previousPage=null;
let loaders={};
export function go(page, symbol) {
  const hash = "#/"+page+(symbol?"/"+encodeURIComponent(symbol):"");
  if (location.hash === hash) route(); else location.hash=hash;
}
export function openStock(symbol, fromRows) {
  if (fromRows) state.navRows = fromRows.slice();
  go("stock",symbol);
}
export function route() {
  if(previousPage) state.scroll[previousPage]=window.scrollY;
  const [raw, symbol] = location.hash.slice(2).split("/");
  const keepStockView=state.page==="stock" && raw==="stock" && !!symbol && !!document.querySelector(".detail-layout");
  state.page = ["market","sectors","stocks","stock"].includes(raw) ? raw : "market";
  previousPage=state.page;
  if (symbol) state.symbol = decodeURIComponent(symbol);
  $("current-symbol").textContent = state.symbol || "";
  document.querySelectorAll("[data-page]").forEach(a => {
    if (a.dataset.page === state.page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  loadPage(keepStockView);
}
export async function loadPage(keep=false) {
  const id=++state.request;
  if(!keep) {
    clearChart();
    $("view").innerHTML='<div class="empty">正在加载…</div>';
  }
  try {
    const loader=loaders[state.page];
    if(loader) await loader(id);
    if(id===state.request && !keep) requestAnimationFrame(()=>{
      window.scrollTo(0,state.scroll[state.page]||0);
    });
  } catch(e) {
    if(id===state.request) {
      if(keep) {
        $("refresh-error")?.remove();
        $("view").insertAdjacentHTML("afterbegin",'<div id="refresh-error" class="error" role="alert">刷新失败，保留上次数据 · '+esc(e.message)+' <button data-action="retry">重试</button></div>');
      } else $("view").innerHTML=message(e)+'<button data-action="retry">重试</button>';
    }
  }
}
export function startRouter(pageLoaders) {
  loaders=pageLoaders;
  window.addEventListener("hashchange",route);
  route();
}
