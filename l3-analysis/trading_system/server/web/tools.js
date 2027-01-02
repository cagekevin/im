"use strict";
// 顶栏弹窗与数据操作：账本、设置、数据工具、任务进度、OpenD 开关。
import { $, esc, fmt, pct, tone, displayTime, modal, modalContent, dialogToken, message, table, levelLabel, symbolLabel } from "./ui.js";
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
  const token=modal("交易账本",'<div class="empty">正在加载…</div>',"","dialog-ledger","查看当前持仓与已完成交易的盈亏。");
  try {
    const d=await fetchLedger();
    if(token!==dialogToken() || !$("dialog").open)return;
    const pnlCell=v=>'<td class="'+tone(v)+'">'+(v==null?"—":(v>0?"+":"")+fmt(v))+'</td>';
    const retCell=v=>'<td class="'+tone(v)+'">'+pct(v)+'</td>';
    const base=r=>'<tr><td>'+esc(symbolLabel(r.symbol))+'</td><td>'+esc(levelLabel(d.levelLabels||{},r.level))+'</td>'+
      '<td>'+esc(r.openDate??"—")+'</td>';
    const positions=(d.positions||[]).map(r=>base(r)+'<td>'+esc(r.days??"—")+'</td><td>'+esc(r.qty??"—")+'</td>'+
      '<td>'+fmt(r.entry)+'</td><td title="'+esc((r.priceSource==="futu_push"?"实时推送":r.priceSource==="futu_snapshot"?"实时快照":"本地行情")+" · "+displayTime(r.priceAsOf))+'">'+fmt(r.price)+
      '<small class="ledger-price-time">'+esc(r.priceAsOf?displayTime(r.priceAsOf):"无行情")+'</small></td>'+pnlCell(r.pnl)+retCell(r.ret)+'</tr>');
    const closed=(d.ledger||[]).map(r=>base(r)+'<td>'+esc(r.closeDate??"—")+'</td><td>'+esc(r.days??"—")+'</td>'+
      '<td>'+esc(r.qty??"—")+'</td><td>'+fmt(r.entry)+'</td><td>'+fmt(r.exit)+'</td>'+pnlCell(r.pnl)+retCell(r.ret)+
      '<td>'+esc(r.closeReasonText||"—")+'</td></tr>');
    modalContent("交易账本",'<section class="dialog-section"><div class="section-heading"><h3>当前持仓 · '+positions.length+'</h3>'+
      '<p>浮动盈亏按最新可用行情估算，含买入及预计卖出佣金。金额单位为美元。</p></div>'+
      table(["股票","周期","开仓日期","天数","股数","成本价","最新价","预估盈亏","收益率"],positions)+'</section>'+
      '<section class="dialog-section"><div class="section-heading"><h3>已完成交易 · '+closed.length+'</h3><p>盈亏为账本记录的净收益。</p></div>'+
      table(["股票","周期","开仓日期","平仓日期","天数","股数","买入价","卖出价","净盈亏","收益率","说明"],closed)+'</section>',"",token);
  }catch(e){
    if(token!==dialogToken())return;
    modalContent("交易账本",message(e),'<button class="primary" data-action="retry-ledger">重新加载</button>',token);
  }
}
async function openSettings() {
  const token=modal("系统设置",'<div class="empty">正在加载…</div>',"","dialog-settings","管理 Discord 非告警通知连接。");
  try {
    const d=await fetchSettings();
    if(token!==dialogToken() || !$("dialog").open)return;
    modalContent("系统设置",'<div class="dialog-form dialog-section"><div class="section-heading"><h3>通知</h3></div>'+
      '<p class="credential-status">通知凭据 <span class="status-badge">'+(d.notify?.tokenConfigured?"已配置":"未配置")+'</span></p>'+
      '<div class="dialog-fields"><label for="notify-token">新 Token</label><input id="notify-token" type="password" autocomplete="new-password" placeholder="留空保持原值">'+
      '<label for="notify-channel">频道 ID</label><input id="notify-channel" value="'+esc(d.notify?.channelId||"")+'"></div>'+
      '<div class="dialog-actions"><button class="primary" data-action="save-notify">保存通知设置</button><span id="settings-result" role="status"></span></div></div>',"",token);

  }catch(e){
    if(token!==dialogToken())return;
    modalContent("系统设置",message(e),'<button class="primary" data-action="retry-settings">重新加载</button>',token);
  }
}
function setFeedback(node, text, failed=false) {
  node.textContent=text;
  node.dataset.result=failed?"failed":"saved";
}
async function saveNotify() {
  const tokenInput=$("notify-token"), result=$("settings-result");
  try {
    const token=tokenInput.value.trim(), channelId=$("notify-channel").value.trim();
    const payload={};if(token)payload.token=token;if(channelId)payload.channelId=channelId;
    await saveSettings("notify",payload);
    tokenInput.value="";setFeedback(result,"已保存");
  } catch(err) {setFeedback(result,err.message,true);}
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
    const list=[...tasks.values()].filter(t=>t.jobId && ["running","unknown"].includes(t.status))
      .map(t=>({jobId:t.jobId,kind:t.kind}));
    if(list.length)localStorage.setItem(STORAGE_KEY,JSON.stringify(list));
    else localStorage.removeItem(STORAGE_KEY);
  } catch { /* 存储不可用时仅保留内存任务 */ }
}
function taskDuration(seconds) {
  if(seconds==null || !Number.isFinite(seconds))return "";
  const s=Math.max(0,Math.floor(seconds));
  return String(Math.floor(s/60)).padStart(2,"0")+":"+String(s%60).padStart(2,"0");
}
function latestTask(kind) {
  return [...tasks.entries()].reverse().find(([,t])=>t.kind===kind);
}
function updateTaskUI() {
  const status=$("task-status");
  const all=[...tasks.values()];
  status.hidden=!all.length;
  if(all.length) {
    const running=all.filter(t=>t.status==="running").length;
    status.textContent=running?"任务运行中 · "+running:"查看任务结果";
  }
  if(!$("dialog").open || $("dialog-title").textContent!=="数据工具")return;
  for(const row of document.querySelectorAll("[data-task-row]")) {
    const kind=row.dataset.taskRow, entry=latestTask(kind), t=entry?.[1];
    const button=row.querySelector("[data-start-task]"), info=row.querySelector(".task-row-status");
    const progress=row.querySelector("progress"), retry=row.querySelector("[data-check-job]");
    const running=t?.status==="running", unknown=t?.status==="unknown";
    button.disabled=running||unknown;
    button.textContent=running?"运行中":unknown?"待核实":t?"重跑":kind==="run"?"扫描":"开始";
    retry.hidden=!unknown;
    if(unknown)retry.dataset.checkJob=entry[0];
    info.hidden=!t;
    if(!t){progress.hidden=true;continue;}
    const elapsed=running && t.startedAt!=null?(Date.now()-t.startedAt)/1000:t.elapsed;
    const duration=taskDuration(elapsed);
    const parts=[{running:"运行中",done:"已结束",failed:"失败",unknown:"无法确认任务状态",unconfirmed:"结果未确认，请核对账本"}[t.status]||t.status];
    if(running && t.progress?.total>0)parts.push((t.progress.done||0)+" / "+t.progress.total+" 项 · "+
      Math.floor((t.progress.done||0)/t.progress.total*100)+"%");
    if(duration)parts.push((running?"已运行 ":"耗时 ")+duration);
    if(!running && t.summary)parts.push(t.summary);
    const text=parts.join(" · ");
    if(info.textContent!==text)info.textContent=text;
    info.dataset.status=t.status;
    progress.hidden=!running;
    if(running && t.progress?.total>0) {
      progress.max=t.progress.total;progress.value=t.progress.done||0;
    } else progress.removeAttribute("value");
  }
  const out=$("task-log");
  const source=$("task-log-source");
  if(source) {
    for(const option of source.options)if(option.value!=="service")option.disabled=!latestTask(option.value);
    if(shownTask && tasks.has(shownTask) && source.dataset.task!==shownTask) {
      source.value=tasks.get(shownTask).kind;source.dataset.task=shownTask;
    }
  }
  if(out && shownTask && tasks.has(shownTask)) {
    const text=(tasks.get(shownTask).log||[]).join("\n")||"等待输出…";
    if(out.textContent!==text)out.textContent=text;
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
      current.elapsed=job.elapsed;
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
      t.status="unknown";t.summary="状态查询失败 · "+e.message;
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
  const t={kind:"run",status:"running",log:[],startedAt:Date.now()};tasks.set(key,t);
  updateTaskUI();
  try {
    const r=await postRun();
    t.log=[r.log||"无日志"];t.elapsed=r.elapsed;
    t.status=r.ok===false?"failed":"done";
    if(r.ok===false)t.summary="没有可判定的标的";
  } catch(e) {
    t.status=e.name==="TimeoutError" || e instanceof TypeError?"unconfirmed":"failed";
    t.summary=e.message;t.elapsed=(Date.now()-t.startedAt)/1000;t.log.push(e.message);
  }
  updateTaskUI();
  if(t.status==="done")refreshPage();
}
async function startJobTask(kind) {
  const existing=[...tasks.entries()].find(([,t])=>t.kind===kind && t.status==="running");
  if(existing){shownTask=existing[0];updateTaskUI();return;}
  const pendingKey="pending:"+kind;
  tasks.delete(pendingKey);
  shownTask=pendingKey;
  const pending={kind,status:"running",log:[],pending:true,startedAt:Date.now()};
  tasks.set(pendingKey,pending);
  updateTaskUI();
  try {
    const r=kind==="external"?await postExternal():await postFetch({});
    if(!r.jobId)throw new Error("服务未返回任务编号");
    tasks.delete(pendingKey);
    const jobId=r.jobId;
    if(shownTask===pendingKey)shownTask=jobId;
    const task={jobId,kind,status:"running",log:[],summary:null,progress:null,startedAt:pending.startedAt};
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
function checkJob(id) {
  const t=tasks.get(id);
  if(!t || t.status!=="unknown" || !t.jobId)return;
  t.status="running";t.summary=null;
  updateTaskUI();pollJob(t.jobId);
}
function openTools() {
  if(!shownTask || !tasks.has(shownTask))shownTask=[...tasks.keys()].at(-1)||null;
  const row=(kind,description)=>'<section class="tool-row" data-task-row="'+kind+'">'+
    '<div class="tool-row-head"><h3>'+taskNames[kind]+'</h3><button data-start-task="'+kind+'">'+(kind==="run"?"扫描":"开始")+'</button></div>'+
    '<p class="tool-description">'+description+'</p><div class="tool-progress"><progress hidden></progress>'+
    '<p class="task-row-status" role="status" hidden></p><button class="text-button" data-check-job="" hidden>重新查询</button></div></section>';
  modal("数据工具",'<div class="tool-list">'+
    row("fetch","更新清单股票的本地 K 线。")+
    row("external","更新市场健康、广度及 RS。")+
    row("run","补充事实表，执行交易判定并写入账本。")+'</div>'+
    '<details class="task-log-details"><summary>查看日志</summary><label class="filter-inline">日志来源 '+
    '<select id="task-log-source"><option value="service">服务日志</option><option value="fetch">拉取行情</option>'+
    '<option value="external">同步外部数据</option><option value="run">执行扫描</option></select></label>'+
    '<pre id="task-log" class="dialog-log">选择日志来源。</pre></details>');
  const source=$("task-log-source");
  source.onchange=()=>{
    const entry=latestTask(source.value);
    shownTask=entry?.[0]||null;source.dataset.task=shownTask||"";
    if(shownTask)updateTaskUI();
    else showLog();
  };
  $("dialog-body").querySelector(".task-log-details").ontoggle=e=>{
    if(e.target.open && source.value==="service" && !shownTask)showLog();
  };
  updateTaskUI();
}
async function showLog() {
  const out=$("task-log");if(!out)return;
  shownTask=null;
  try {
    out.textContent="正在读取…";
    const d=await fetchLog();
    if(shownTask===null && out.isConnected && $("task-log-source")?.value==="service")out.textContent=(d.lines||[]).join("\n")||"暂无日志";
  }catch(e){if(shownTask===null && out.isConnected && $("task-log-source")?.value==="service")out.textContent=e.message;}
}
export function bindTools() {
  setInterval(()=>{
    if($("dialog").open && $("dialog-title").textContent==="数据工具")updateTaskUI();
  },1000);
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
  checkJob: d => checkJob(d.checkJob),
};
export const clickActions = {
  "retry-ledger": () => showLedger(),
  "retry-settings": () => openSettings(),
  "save-notify": () => saveNotify(),
};
