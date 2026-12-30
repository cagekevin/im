"use strict";
// 顶栏弹窗与数据操作：账本、设置、数据工具、任务进度、OpenD 开关。
import { state } from "./state.js";
import { $, esc, modal, modalContent, message, table, levelLabel } from "./ui.js";
import { fetchOpend, startStopOpend, fetchLedger, fetchSettings, saveSettings, setAlerts, postRun, postFetch, postExternal, fetchJob, fetchLog } from "./api.js";
import { loadPage } from "./router.js";
export let polling=false;
export async function opendStatus() {
  try {
    const d=await fetchOpend(); $("opend-switch").checked=d.running;
    $("opend-switch").disabled=false; polling=!!d.running;
  } catch(e) {$("opend-switch").disabled=true;$("opend-switch").title=e.message;}
}
async function showLedger() {
  modal("账本",'<div class="empty">正在加载…</div>');
  try {
    const d=await fetchLedger();
    const rows=(d.ledger||[]).map(r=>'<tr><td>'+esc(r.symbol)+'</td><td>'+esc(levelLabel(d.levelLabels||state.levelLabels,r.level))+'</td><td>'+esc(r.openDate??"—")+'</td><td>'+esc(r.entry??"—")+'</td><td>'+esc(r.closeReasonText||"—")+'</td></tr>');
    modalContent("账本",'<div class="dialog-summary"><div><span>持仓</span><strong>'+d.positions.length+'</strong></div>'+
      '<div><span>已完成记录</span><strong>'+d.ledger.length+'</strong></div></div>'+
      '<h3>交易记录</h3><section class="dialog-workspace">'+table(["股票","周期","日期","价格","说明"],rows)+'</section>');
  }catch(e){modalContent("账本",message(e));}
}
async function openSettings() {
  modal("设置",'<div class="empty">正在加载…</div>');
  try {
    const d=await fetchSettings();
    modalContent("设置",'<div class="dialog-form dialog-section"><h3>OpenD 周期</h3>'+
      '<div class="dialog-fields"><label for="opend-periods">周期名称</label><input id="opend-periods" aria-describedby="periods-hint" value="'+esc((d.opend?.periods||[]).join(","))+'"></div>'+
      '<p id="periods-hint" class="muted">多个周期用逗号分隔。</p>'+
      '<div class="dialog-actions"><button class="primary" data-action="save-opend">保存周期</button><span id="opend-result" role="status"></span></div></div>'+
      '<div class="dialog-form dialog-section"><h3>通知</h3>'+
      '<label class="switch"><input id="alerts-enabled" type="checkbox" '+(d.alerts?.enabled?"checked":"")+'> 告警总开关</label>'+
      '<p class="muted">通知凭据'+(d.notify?.tokenConfigured?"已配置":"未配置")+'</p>'+
      '<div class="dialog-fields"><label for="notify-token">新 Token</label><input id="notify-token" type="password" autocomplete="new-password" placeholder="留空保持原值">'+
      '<label for="notify-channel">频道 ID</label><input id="notify-channel" value="'+esc(d.notify?.channelId||"")+'"></div>'+
      '<div class="dialog-actions"><button class="primary" data-action="save-notify">保存通知设置</button><span id="settings-result" role="status"></span></div></div>');
    $("alerts-enabled").onchange=async e=>{
      const el=e.target, desired=el.checked, result=$("settings-result");el.disabled=true;
      try {const r=await setAlerts(desired);el.checked=r.enabled;}
      catch(err){el.checked=!desired;result.textContent=err.message;}
      finally{el.disabled=false;}
    };
  }catch(e){modalContent("设置",message(e));}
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
// 拉取、外部同步与扫描共用任务状态；关闭弹窗不会中断任务。
const tasks=new Map();
let shownTask=null;
const taskNames={fetch:"拉取行情",external:"同步外部数据",run:"执行扫描"};
function updateTaskUI() {
  document.querySelectorAll("[data-start-task]").forEach(b=>{
    const t=tasks.get(b.dataset.startTask);
    b.disabled=t?.status==="running";
    b.textContent=taskNames[b.dataset.startTask]+(t?.status==="running"?"…":"");
  });
  const status=$("task-status");
  status.hidden=!tasks.size;
  if(tasks.size) {
    const running=[...tasks.values()].filter(t=>t.status==="running").length;
    status.textContent=running?"任务运行中 · "+running:"查看任务结果";
  }
  if(shownTask && $("dialog").open && $("dialog-title").textContent==="任务进度") {
    const t=tasks.get(shownTask);
    if(!t)return;
    $("task-meta").textContent=taskNames[shownTask]+" · "+({running:"运行中",done:"已完成",failed:"失败"}[t.status]||t.status)+(t.summary?" · "+t.summary:"");
    const progress=$("task-progress");
    if(t.progress?.total>0) {
      progress.max=t.progress.total;progress.value=t.progress.done||0;progress.hidden=false;
    } else if(t.status==="running") {progress.removeAttribute("value");progress.hidden=false;}
    else progress.hidden=true;
    $("task-log").textContent=(t.log||[]).join("\n")||"等待输出…";
  }
}
function showTask(kind) {
  shownTask=kind;
  modal("任务进度",'<div id="task-tabs" class="dialog-actions">'+[...tasks.keys()].map(k=>
    '<button data-show-task="'+k+'" class="'+(k===kind?"active":"")+'">'+taskNames[k]+'</button>').join("")+
    '</div><p id="task-meta" role="status"></p><progress id="task-progress" hidden></progress>'+
    '<section class="dialog-workspace dialog-log-area"><h3>日志</h3><pre id="task-log" class="dialog-log"></pre></section>');
  updateTaskUI();
}
async function startTask(kind) {
  if(tasks.get(kind)?.status==="running")return;
  const t={status:"running",log:[]};tasks.set(kind,t);
  showTask(kind);
  try {
    if(kind==="run") {
      const r=await postRun();
      t.log=[r.log||"无日志"];t.summary="耗时 "+r.elapsed+" 秒";
      t.status=r.ok===false?"failed":"done";
    } else {
      const r=kind==="external"?await postExternal():await postFetch({});
      t.jobId=r.jobId;
      if(!t.jobId)throw new Error("服务未返回任务编号");
      while(t.status==="running") {
        const job=await fetchJob(t.jobId);
        t.status=job.status;t.summary=job.summary;t.log=job.log||[];t.progress=job.progress;
        updateTaskUI();
        if(t.status==="running")await new Promise(r=>setTimeout(r,1500));
      }
    }
    if(t.status==="done")loadPage(true);
  } catch(e) {t.status="failed";t.summary=e.message;t.log.push(e.message);}
  finally {updateTaskUI();}
}
function openTools() {
  modal("数据工具",'<div class="dialog-actions"><button data-start-task="fetch">拉取行情</button>'+
    '<button data-start-task="external">同步外部数据</button>'+
    '<button data-start-task="run">执行扫描</button>'+
    '<button data-tool="log">查看日志</button></div>'+
    '<section class="dialog-workspace dialog-log-area"><h3>输出</h3><pre id="tool-output" class="dialog-log">选择操作后显示结果。</pre></section>');
  updateTaskUI();
}
async function runTool(tool) {
  const out=$("tool-output");if(!out || tool!=="log")return;
  try {
    out.textContent="正在执行…";
    let d=await fetchLog();
    while(d.jobId && ["running","pending","queued"].includes(d.status||"running")) {
      await new Promise(r=>setTimeout(r,1200));
      d=await fetchJob(d.jobId);
      out.textContent=JSON.stringify(d,null,2);
    }
    out.textContent=(d.lines||[]).join("\n");
  }catch(e){out.textContent=e.message;}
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
  $("task-status").onclick=()=>showTask([...tasks.keys()].at(-1));
  document.querySelectorAll("[data-start-task]").forEach(b=>b.onclick=()=>startTask(b.dataset.startTask));
}
export const dataActions = {
  showTask: d => showTask(d.showTask),
  startTask: d => startTask(d.startTask),
  tool: d => runTool(d.tool),
};
export const clickActions = {
  "save-notify": () => saveNotify(),
  "save-opend": () => saveOpend(),
};
