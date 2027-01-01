"use strict";
// 顶栏弹窗与数据操作：账本、设置、数据工具、任务进度、OpenD 开关。
import { $, esc, modal, modalContent, dialogToken, message, table, levelLabel, symbolLabel } from "./ui.js";
import { fetchOpend, startStopOpend, fetchLedger, fetchSettings, saveSettings, postRun, postFetch, postExternal, fetchJob, fetchLog } from "./api.js";
import { refreshPage } from "./router.js";
export let polling=false;
export async function opendStatus() {
  try {
    const d=await fetchOpend(); $("opend-switch").checked=d.running;
    $("opend-switch").disabled=false; polling=!!d.running;
  } catch(e) {$("opend-switch").disabled=true;$("opend-switch").title=e.message;}
}
async function showLedger() {
  const token=modal("账本",'<div class="empty">正在加载…</div>');
  try {
    const d=await fetchLedger();
    if(token!==dialogToken() || !$("dialog").open)return;
    const rows=(d.ledger||[]).map(r=>'<tr><td>'+esc(symbolLabel(r.symbol))+'</td><td>'+esc(levelLabel(d.levelLabels||{},r.level))+'</td><td>'+esc(r.openDate??"—")+'</td><td>'+esc(r.entry??"—")+'</td><td>'+esc(r.closeReasonText||"—")+'</td></tr>');
    modalContent("账本",'<div class="dialog-summary"><div><span>持仓</span><strong>'+d.positionsCount+'</strong></div>'+
      '<div><span>已完成记录</span><strong>'+d.ledger.length+'</strong></div></div>'+
      '<h3>交易记录</h3><section class="dialog-workspace">'+table(["股票","周期","日期","价格","说明"],rows)+'</section>',"",token);
  }catch(e){
    if(token!==dialogToken())return;
    modalContent("账本",message(e),"",token);
  }
}
async function openSettings() {
  const token=modal("设置",'<div class="empty">正在加载…</div>');
  try {
    const d=await fetchSettings();
    if(token!==dialogToken() || !$("dialog").open)return;
    modalContent("设置",'<div class="dialog-form dialog-section"><h3>OpenD 周期</h3>'+
      '<div class="dialog-fields"><label for="opend-periods">周期名称</label><input id="opend-periods" aria-describedby="periods-hint" value="'+esc((d.opend?.periods||[]).join(","))+'"></div>'+
      '<p id="periods-hint" class="muted">多个周期用逗号分隔。</p>'+
      '<div class="dialog-actions"><button class="primary" data-action="save-opend">保存周期</button><span id="opend-result" role="status"></span></div></div>'+
      '<div class="dialog-form dialog-section"><h3>通知</h3>'+
      '<label class="switch"><input id="alerts-enabled" type="checkbox" '+(d.alerts?.enabled?"checked":"")+'> 告警总开关</label>'+
      '<p class="muted">通知凭据'+(d.notify?.tokenConfigured?"已配置":"未配置")+'</p>'+
      '<div class="dialog-fields"><label for="notify-token">新 Token</label><input id="notify-token" type="password" autocomplete="new-password" placeholder="留空保持原值">'+
      '<label for="notify-channel">频道 ID</label><input id="notify-channel" value="'+esc(d.notify?.channelId||"")+'"></div>'+
      '<div class="dialog-actions"><button class="primary" data-action="save-notify">保存通知设置</button><span id="settings-result" role="status"></span></div></div>',"",token);
    $("alerts-enabled").onchange=async e=>{
      const el=e.target, desired=el.checked, result=$("settings-result");el.disabled=true;
      try {const r=await saveSettings("alerts",{enabled:desired});el.checked=r.enabled;}
      catch(err){el.checked=!desired;result.textContent=err.message;}
      finally{el.disabled=false;}
    };
  }catch(e){
    if(token!==dialogToken())return;
    modalContent("设置",message(e),"",token);
  }
}
async function saveNotify() {
  const tokenInput=$("notify-token"), result=$("settings-result");
  try {
    const token=tokenInput.value.trim(), channelId=$("notify-channel").value.trim();
    const payload={};if(token)payload.token=token;if(channelId)payload.channelId=channelId;
    await saveSettings("notify",payload);
    tokenInput.value="";result.textContent="已保存";
  } catch(err) {result.textContent=err.message;}
}
async function saveOpend() {
  const result=$("opend-result");
  try {
    await saveSettings("opend",{periods:$("opend-periods").value.split(",").map(x=>x.trim()).filter(Boolean)});
    result.textContent="已保存";
  } catch(err) {result.textContent=err.message;}
}
// 拉取、外部同步与扫描共用任务状态；服务端任务以 jobId 为准，刷新后按已保存的 jobId 恢复。
const STORAGE_KEY="trading-tool-jobs";
const tasks=new Map();
const pollers=new Set();
let shownTask=null;
const taskNames={fetch:"拉取行情",external:"同步外部数据",run:"执行扫描"};
function loadStoredJobs() {
  try {
    const raw=localStorage.getItem(STORAGE_KEY);
    if(!raw)return [];
    const list=JSON.parse(raw);
    if(!Array.isArray(list))return [];
    return list.filter(item=>item && typeof item.jobId==="string" && item.jobId);
  } catch { return []; }
}
function persistJobs() {
  try {
    const list=[...tasks.values()].filter(t=>t.jobId && t.status==="running")
      .map(t=>({jobId:t.jobId,kind:t.kind}));
    if(list.length)localStorage.setItem(STORAGE_KEY,JSON.stringify(list));
    else localStorage.removeItem(STORAGE_KEY);
  } catch { /* 存储不可用时仅保留内存任务 */ }
}
function updateTaskUI() {
  document.querySelectorAll("[data-start-task]").forEach(b=>{
    const kind=b.dataset.startTask;
    const running=[...tasks.values()].some(t=>t.kind===kind && t.status==="running");
    b.disabled=running;
    b.textContent=taskNames[kind]+(running?"…":"");
  });
  const status=$("task-status");
  const all=[...tasks.values()];
  status.hidden=!all.length;
  if(all.length) {
    const running=all.filter(t=>t.status==="running").length;
    status.textContent=running?"任务运行中 · "+running:"查看任务结果";
  }
  if(shownTask && $("dialog").open && $("dialog-title").textContent==="数据工具") {
    const t=tasks.get(shownTask);
    if(!t)return;
    $("task-meta").textContent=taskNames[t.kind]+" · "+({running:"运行中",done:"已完成",failed:"失败"}[t.status]||t.status)+(t.summary?" · "+t.summary:"");
    const progress=$("task-progress");
    if(t.progress?.total>0) {
      progress.max=t.progress.total;progress.value=t.progress.done||0;progress.hidden=false;
    } else if(t.status==="running") {progress.removeAttribute("value");progress.hidden=false;}
    else progress.hidden=true;
    $("task-log").textContent=(t.log||[]).join("\n")||"等待输出…";
  }
}
function sleep(ms) { return new Promise(resolve=>setTimeout(resolve,ms)); }
async function pollJob(jobId) {
  if(pollers.has(jobId))return;
  pollers.add(jobId);
  try {
    while(true) {
      const t=tasks.get(jobId);
      if(!t || t.status!=="running")break;
      const job=await fetchJob(jobId);
      const current=tasks.get(jobId);
      if(!current || current.status!=="running")break;
      current.kind=job.kind||current.kind;
      current.status=job.status;current.summary=job.summary;current.log=job.log||[];current.progress=job.progress;
      updateTaskUI();
      if(current.status!=="running") {
        persistJobs();
        if(current.status==="done")refreshPage();
        break;
      }
      await sleep(1500);
    }
  } catch(e) {
    const t=tasks.get(jobId);
    if(t && t.status==="running") {
      t.status="failed";t.summary=e.message;t.log=[...(t.log||[]),e.message];
    }
    persistJobs();updateTaskUI();
  } finally {
    pollers.delete(jobId);
  }
}
async function startRunTask() {
  const key="run";
  if(tasks.get(key)?.status==="running"){shownTask=key;updateTaskUI();return;}
  shownTask=key;
  const t={kind:"run",status:"running",log:[]};tasks.set(key,t);
  updateTaskUI();
  try {
    const r=await postRun();
    t.log=[r.log||"无日志"];t.summary="耗时 "+r.elapsed+" 秒";
    t.status=r.ok===false?"failed":"done";
  } catch(e) {t.status="failed";t.summary=e.message;t.log.push(e.message);}
  updateTaskUI();
  if(t.status==="done")refreshPage();
}
async function startJobTask(kind) {
  const existing=[...tasks.entries()].find(([,t])=>t.kind===kind && t.status==="running");
  if(existing){shownTask=existing[0];updateTaskUI();return;}
  const pendingKey="pending:"+kind;
  tasks.delete(pendingKey);
  shownTask=pendingKey;
  const pending={kind,status:"running",log:[],pending:true};
  tasks.set(pendingKey,pending);
  updateTaskUI();
  try {
    const r=kind==="external"?await postExternal():await postFetch({});
    if(!r.jobId)throw new Error("服务未返回任务编号");
    tasks.delete(pendingKey);
    const jobId=r.jobId;
    if(shownTask===pendingKey)shownTask=jobId;
    const task={jobId,kind,status:"running",log:[],summary:null,progress:null};
    tasks.set(jobId,task);
    persistJobs();updateTaskUI();
    await pollJob(jobId);
  } catch(e) {
    if(tasks.has(pendingKey)) {
      const t=tasks.get(pendingKey);
      t.pending=false;t.status="failed";t.summary=e.message;t.log=[e.message];
    }
    updateTaskUI();
  }
}
async function startTask(kind) {
  if(kind==="run")return startRunTask();
  return startJobTask(kind);
}
function restoreJobs() {
  for(const item of loadStoredJobs()) {
    if(tasks.has(item.jobId))continue;
    const kind=taskNames[item.kind]?item.kind:"fetch";
    const t={jobId:item.jobId,kind,status:"running",log:[],summary:null,progress:null};
    tasks.set(item.jobId,t);
    pollJob(item.jobId);
  }
  updateTaskUI();
}
function openTools() {
  modal("数据工具",'<div class="dialog-actions"><button data-start-task="fetch">拉取行情</button>'+
    '<button data-start-task="external">同步外部数据</button>'+
    '<button data-start-task="run">执行扫描</button>'+
    '<button data-tool="log">查看日志</button></div>'+
    '<p id="task-meta" role="status"></p><progress id="task-progress" hidden></progress>'+
    '<section class="dialog-workspace dialog-log-area"><h3>输出</h3><pre id="task-log" class="dialog-log">选择操作后显示结果。</pre></section>');
  if(!shownTask || !tasks.has(shownTask))shownTask=[...tasks.keys()].at(-1)||null;
  updateTaskUI();
}
async function showLog() {
  const out=$("task-log");if(!out)return;
  shownTask=null;
  $("task-meta").textContent="";$("task-progress").hidden=true;
  try {
    out.textContent="正在读取…";
    const d=await fetchLog();
    if(shownTask===null && out.isConnected)out.textContent=(d.lines||[]).join("\n")||"暂无日志";
  }catch(e){if(shownTask===null && out.isConnected)out.textContent=e.message;}
}
export function bindTools() {
  $("opend-switch").onchange=async e=>{
    const el=e.target, desired=el.checked;el.disabled=true;
    try {
      const d=await startStopOpend(desired);
      el.checked=d.running; polling=!!d.running;
    } catch(err){el.checked=!desired;modal("OpenD",message(err));}
    finally {el.disabled=false;}
  };
  $("ledger-button").onclick=showLedger;
  $("settings-button").onclick=openSettings;
  $("tools-button").onclick=openTools;
  $("task-status").onclick=()=>{shownTask=[...tasks.keys()].at(-1)||null;openTools();};
  restoreJobs();
}
export const dataActions = {
  startTask: d => startTask(d.startTask),
  tool: () => showLog(),
};
export const clickActions = {
  "save-notify": () => saveNotify(),
  "save-opend": () => saveOpend(),
};
