"use strict";
// 数据读取唯一入口：所有服务端读写与 URL 都在这里；不碰 DOM、不改 state。
export async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok || data.error) throw new Error(data.error?.message || data.error || response.statusText);
  return data;
}
export function overview(view, extra={}) {
  return api("/api/overview?"+new URLSearchParams({view,...Object.fromEntries(Object.entries(extra).filter(([,v])=>v!=null && v!==""))}));
}
export function fetchStocksList(body) {
  return api("/api/stocks/list", body);
}
export function fetchScanner(level, expression) {
  return api("/api/scanner", {level, expression});
}
export function fetchStock(symbol, levels, factsCard=false, chanlun=false) {
  const qs = "levels="+encodeURIComponent(levels.join(","))+(factsCard?"&factsCard=1":"")+(chanlun?"&chanlun=1":"");
  return api("/api/stock/"+encodeURIComponent(symbol)+"?"+qs);
}
export function fetchSectorMembers(concept, sub) {
  return overview("stocks", {scope:"sector", concept, sub});
}
export function fetchLedger() {
  return overview("ledger");
}
export function fetchSettings() {
  return api("/api/settings");
}
export function saveSettings(section, payload) {
  return api("/api/settings", {section, payload});
}
export function setAlerts(enabled) {
  return api("/api/alerts", {enabled});
}
export function fetchOpend() {
  return api("/api/opend");
}
export function startStopOpend(running) {
  return api("/api/fetch", {source:"opend", action:running?"start":"stop"});
}
export function postFetch(body={}) {
  return api("/api/fetch", body);
}
export function postExternal() {
  return api("/api/external", {});
}
export function postRun() {
  return api("/api/run", {write:true, level:"all"});
}
export function fetchJob(jobId) {
  return api("/api/job/"+encodeURIComponent(jobId));
}
export function fetchLog() {
  return api("/api/log");
}
export function postConcepts(body) {
  return api("/api/concepts", body);
}
