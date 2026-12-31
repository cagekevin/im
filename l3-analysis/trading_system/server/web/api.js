"use strict";
// 数据读取唯一入口：所有服务端读写与 URL 都在这里；不碰 DOM、不改 state。
const DEFAULT_TIMEOUT_MS = 30000;
function abortError(message) {
  const err = new Error(message);
  err.name = "AbortError";
  return err;
}
export function isAbortError(error) {
  return error?.name === "AbortError";
}
export async function api(path, body, options = {}) {
  const {signal, timeoutMs = DEFAULT_TIMEOUT_MS} = options;
  const controller = new AbortController();
  let timedOut = false;
  const timer = timeoutMs > 0 ? setTimeout(() => { timedOut = true; controller.abort(); }, timeoutMs) : null;
  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onAbort, {once:true});
  }
  try {
    const init = body === undefined ? {} : {
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
    };
    const response = await fetch(path, {...init, signal:controller.signal});
    const text = await response.text();
    let data = {};
    if (text) {
      try { data = JSON.parse(text); }
      catch { throw new Error(response.ok ? "服务返回了无法解析的数据" : "请求失败（HTTP "+response.status+"）"); }
    }
    if (!response.ok || data.error) {
      const err = data.error;
      const msg = typeof err === "string" ? err : (err?.message || response.statusText || "请求失败（HTTP "+response.status+"）");
      throw new Error(msg);
    }
    return data;
  } catch (error) {
    if (signal?.aborted) throw abortError("请求已取消");
    if (timedOut) {
      const err = new Error("请求超时，请稍后重试");
      err.name = "TimeoutError";
      throw err;
    }
    throw error;
  } finally {
    if (timer != null) clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", onAbort);
  }
}
export function overview(view, extra={}, options) {
  return api("/api/overview?"+new URLSearchParams({view,...Object.fromEntries(Object.entries(extra).filter(([,v])=>v!=null && v!==""))}), undefined, options);
}
export function fetchStocksList(body, options) {
  return api("/api/stocks/list", body, options);
}
export function fetchScanner(level, expression, metaOnly = false, options) {
  return api("/api/scanner", {level, expression, metaOnly}, options);
}
export function fetchStock(symbol, levels, factsCard=false, chanlun=false, options) {
  const qs = "levels="+encodeURIComponent(levels.join(","))+(factsCard?"&factsCard=1":"")+(chanlun?"&chanlun=1":"");
  return api("/api/stock/"+encodeURIComponent(symbol)+"?"+qs, undefined, options);
}
export function fetchSectorMembers(concept, sub, options) {
  return overview("stocks", {scope:"sector", concept, sub}, options);
}
export function fetchLedger(options) {
  return overview("ledger", {}, options);
}
export function fetchSettings(options) {
  return api("/api/settings", undefined, options);
}
export function saveSettings(section, payload, options) {
  return api("/api/settings", {section, payload}, options);
}
export function setAlerts(enabled, options) {
  return api("/api/alerts", {enabled}, options);
}
export function fetchOpend(options) {
  return api("/api/opend", undefined, options);
}
export function startStopOpend(running, options) {
  return api("/api/fetch", {source:"opend", action:running?"start":"stop"}, options);
}
export function postFetch(body={}, options) {
  return api("/api/fetch", body, options);
}
export function postExternal(options) {
  return api("/api/external", {}, options);
}
export function postRun(options) {
  return api("/api/run", {write:true, level:"all"}, {timeoutMs:300000, ...options});
}
export function fetchJob(jobId, options) {
  return api("/api/job/"+encodeURIComponent(jobId), undefined, options);
}
export function fetchLog(options) {
  return api("/api/log", undefined, options);
}
export function postConcepts(body, options) {
  return api("/api/concepts", body, options);
}
