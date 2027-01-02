"use strict";
// 公共组件与展示格式化：DOM 原语、数字/文案格式、弹窗、面板/表格、走势图。只认入参，不读 state、不发请求。
export const $ = id => document.getElementById(id);
export const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
export const fmt = (v, digits=2) => v == null || !Number.isFinite(Number(v)) ? "—" : Number(v).toFixed(digits);
export const pct = v => v == null ? "—" : (Number(v)>0?"+":"")+fmt(v)+"%";
export const tone = v => v > 0 ? "up" : v < 0 ? "down" : "";
export const signed = v => v == null ? "—" : (v>0?"+":"")+fmt(v,1);
// 展示用股票代码：只去开头的市场前缀，原始 symbol 仍用于接口、路由与数据属性。
export const symbolLabel = v => {
  const s=String(v ?? "");
  return s.startsWith("US.")?s.slice(3):s;
};
// 周期中文名 / 买点中文名不在这里定义：分别由服务端 periods.cn() / chanlun_screen.mmd_cn() 下发。
export const levelLabel = (labels, l) => labels?.[l] || l;
// 实时报价来源（quote.priceSource）唯一文案表：futu_push / futu_snapshot 来自 OpenD，local 来自 REST 正式收盘。
const PRICE_SOURCE_LABELS = {futu_push:"OpenD 订阅价", futu_snapshot:"OpenD 快照", local:"正式收盘价"};
export const priceSourceLabel = v => PRICE_SOURCE_LABELS[v] || "正式收盘价";
export function displayTime(value) {
  if(!value)return "无行情";
  const s=String(value);
  if(s.length<16 || (s[10]!=="T" && s[10]!==" ")) return s;
  const off=s.length>=22?s.slice(-6):"";
  const tz=(off.length===6 && (off[0]==="+"||off[0]==="-") && off[5]===":")?" UTC"+off:"";
  return s.slice(0,10)+" "+s.slice(11,16)+tz;
}
export function asOfDate(value) {
  const s=value?String(value).slice(0,10):"";
  return /^\d{4}-\d{2}-\d{2}$/.test(s)?s:"";
}
export function consensusAsOfDate(rows, key="asOf") {
  const counts=new Map();
  for(const r of rows||[]) {
    const d=asOfDate(r?.[key]);
    if(d)counts.set(d,(counts.get(d)||0)+1);
  }
  let best="", bestCount=0;
  for(const [date,count] of counts) {
    if(count>bestCount || (count===bestCount && date>best)){best=date;bestCount=count;}
  }
  return best;
}
export function message(error) { return '<div class="error" role="alert"><strong>操作未完成</strong><span>'+esc(error.message || error)+'</span></div>'; }
let toastTimer=0;
export function toast(text, type="success", duration=2200) {
  let root=$("toast-root");
  if(!root) {
    root=document.createElement("div");
    root.id="toast-root";
    root.className="toast-root";
    root.setAttribute("role","status");
    root.setAttribute("aria-live","polite");
    root.setAttribute("aria-atomic","true");
    document.body.appendChild(root);
  }
  let el=root.querySelector(".toast");
  if(!el) {
    el=document.createElement("div");
    el.className="toast";
    root.appendChild(el);
  }
  el.className="toast "+(type||"success")+" show";
  el.textContent=text;
  el.hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>{el.classList.remove("show");el.hidden=true;},duration);
}
export function modalActions(actions="") {
  const footer=$("dialog-footer");
  footer.innerHTML=actions;
  footer.hidden=!actions;
}
let dialogSession=0;
export function dialogToken() { return dialogSession; }
export function modalContent(title, html, actions="", token) {
  if (!$("dialog").open || $("dialog-title").textContent!==title) return;
  if (token !== undefined && token !== dialogSession) return;
  $("dialog-body").innerHTML='<div class="dialog-content">'+html+'</div>';
  $("dialog-body").scrollTop=0;
  modalActions(actions);
  $("dialog-body").querySelector("[data-dialog-focus]")?.focus({preventScroll:true});
}
export function modal(title, html, actions="", cls="", description="") {
  dialogSession++;
  $("dialog").className=cls;
  $("dialog-title").textContent=title;
  $("dialog-description").textContent=description;
  $("dialog-description").hidden=!description;
  if (!$("dialog").open) $("dialog").showModal();
  modalContent(title,html,actions,dialogSession);
  return dialogSession;
}
export function panel(title, content, aside="", cls="") {
  return '<section class="panel'+(cls?' '+cls:'')+'"><div class="panel-head"><h2>'+esc(title)+'</h2>'+
    (aside?'<div class="panel-aside">'+aside+'</div>':"")+'</div>'+content+'</section>';
}
export function table(headers, rows, cls="") {
  return '<div class="table-wrap"><table class="'+cls+'"><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join("")+
    '</tr></thead><tbody>'+ (rows.length?rows.join(""):'<tr><td colspan="'+headers.length+'" class="empty">暂无数据</td></tr>')+'</tbody></table></div>';
}
export function spark(values, color="var(--blue)") {
  const a=(values||[]).filter(v=>v!=null && Number.isFinite(Number(v))).map(Number);
  if (a.length<2) return '<span class="muted">—</span>';
  const lo=Math.min(...a), hi=Math.max(...a), span=hi-lo || 1;
  const points=a.map((v,i)=>(i/(a.length-1)*116+2).toFixed(1)+","+(28-(v-lo)/span*25).toFixed(1)).join(" ");
  return '<svg class="spark" viewBox="0 0 120 32" aria-hidden="true"><polyline points="'+points+'" fill="none" stroke="'+color+'" stroke-width="1.6"/></svg>';
}
export function stockLink(r) {
  return '<button class="text-button link" data-open="'+esc(r.symbol)+'">'+esc(symbolLabel(r.symbol))+'</button>';
}
const plotColors=["var(--blue)","var(--up)","var(--amber)","var(--violet)"];
const plotColor=(s,j)=>s.color||plotColors[j%plotColors.length];
function plotDates(series) {
  return [...new Set(series.flatMap(s=>(s.points||[]).map(p=>p.date).filter(Boolean)))].sort().slice(-120);
}
function plotScale(s) { return s.scale||s.name; }
function plotBounds(values) {
  if (!values.length) return null;
  const min=Math.min(...values), max=Math.max(...values);
  const raw=(max-min || Math.max(Math.abs(max)*0.1,1))/4;
  const power=10**Math.floor(Math.log10(raw));
  const step=([1,2,2.5,5,10].find(n=>n*power>=raw)||10)*power;
  let lo=Math.floor(min/step)*step, hi=Math.ceil(max/step)*step;
  if(lo===hi) {lo-=step;hi+=step;}
  return [lo,hi];
}
export function linePlot(id, series) {
  if (!plotDates(series).length || !series.some(s=>(s.points||[]).some(p=>p.value!=null&&Number.isFinite(Number(p.value)))))
    return '<div class="empty">暂无走势数据</div>';
  const scales=[...new Set(series.map(plotScale))];
  const legends=series.map((s,j)=>'<span class="plot-key"><i style="background:'+plotColor(s,j)+'"></i>'+
    esc(s.name)+(scales.length>1?' <small>'+ (scales.indexOf(plotScale(s))===0?'左轴':'右轴')+'</small>':'')+'</span>');
  return '<div class="plot-wrap" data-plot="'+esc(id)+'"><div class="plot-legend">'+legends.join("")+'</div>'+
    '<svg role="img" aria-label="走势"></svg><div class="plot-readout muted" hidden></div></div>';
}
let plotObserver=null;
export function resetPlots() {
  if (plotObserver) { plotObserver.disconnect(); plotObserver=null; }
}
export function bindPlots(defs) {
  resetPlots();
  plotObserver=new ResizeObserver(entries=>{
    for(const entry of entries) entry.target._drawPlot?.();
  });
  for (const [id,series] of Object.entries(defs)) {
    const host=document.querySelector('[data-plot="'+id+'"]'); if (!host) continue;
    const svg=host.querySelector("svg"), dates=plotDates(series);
    const maps=series.map(s=>new Map((s.points||[]).map(p=>[p.date,p.value])));
    const scales=[...new Set(series.map(plotScale))];
    const bounds=scales.map(k=>plotBounds(series.flatMap((s,j)=>plotScale(s)===k?
      dates.map(d=>maps[j].get(d)).filter(v=>v!=null&&Number.isFinite(Number(v))).map(Number):[])));
    let geom=null, lastWidth=0, lastHeight=0;
    host._drawPlot=()=>{
      const width=Math.round(svg.getBoundingClientRect().width), height=Math.round(svg.getBoundingClientRect().height);
      if(width<100 || height<80 || (width===lastWidth && height===lastHeight)) return;
      lastWidth=width;lastHeight=height;
      const left=48,right=scales.length>1?53:12,top=12,bottom=26;
      const w=width-left-right,h=height-top-bottom;
      const x=i=>left+(dates.length===1?0.5:i/(dates.length-1))*w;
      geom={left,w,x};
      svg.setAttribute("viewBox","0 0 "+width+" "+height);
      let html="";
      for(let i=0;i<=4;i++) {
        const y=top+i*h/4;
        html+='<line x1="'+left+'" x2="'+(width-right)+'" y1="'+y+'" y2="'+y+'" stroke="var(--line-soft)"/>';
        scales.slice(0,2).forEach((k,j)=>{
          const b=bounds[j];if(!b || (width<240 && i%2)) return;
          const value=b[1]-(b[1]-b[0])*i/4;
          const digits=(b[1]-b[0])/4<0.1?3:1;
          html+='<text x="'+(j?width-right+5:left-5)+'" y="'+y+'" dominant-baseline="middle" text-anchor="'+(j?'start':'end')+'" font-size="11" fill="var(--muted)">'+fmt(Math.abs(value)<1e-9?0:value,digits)+'</text>';
        });
      }
      series.forEach((s,j)=>{
        const b=bounds[scales.indexOf(plotScale(s))];if(!b)return;
        let path="",drawing=false;
        dates.forEach((date,i)=>{
          const v=maps[j].get(date);
          if(v==null || !Number.isFinite(Number(v))) {if(!s.connectGaps)drawing=false;return;}
          const y=top+(b[1]-Number(v))/(b[1]-b[0])*h;
          path+=(drawing?" L":" M")+x(i).toFixed(2)+" "+y.toFixed(2);drawing=true;
        });
        html+='<path d="'+path+'" fill="none" stroke="'+plotColor(s,j)+'" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>';
      });
      html+='<line class="plot-cursor" x1="-1" x2="-1" y1="'+top+'" y2="'+(height-bottom)+'" stroke="var(--faint)"/>';
      html+='<text x="'+left+'" y="'+(height-5)+'" font-size="11" fill="var(--muted)">'+esc(dates[0])+'</text>';
      if(w>145 && dates.length>1) html+='<text x="'+(width-right)+'" y="'+(height-5)+'" text-anchor="end" font-size="11" fill="var(--muted)">'+esc(dates.at(-1))+'</text>';
      svg.innerHTML=html;
    };
    host._drawPlot();
    plotObserver.observe(svg);
    svg.addEventListener("pointermove",e=>{
      if(!geom)return;
      const r=svg.getBoundingClientRect(), raw=e.clientX-r.left;
      const i=Math.max(0,Math.min(dates.length-1,Math.round((raw-geom.left)/geom.w*(dates.length-1))));
      const cursor=svg.querySelector(".plot-cursor"), x=geom.x(i);
      if(cursor){cursor.setAttribute("x1",x);cursor.setAttribute("x2",x);}
      const readout=host.querySelector(".plot-readout");
      readout.textContent=dates[i]+" · "+series.map(s=>{
        const p=(s.points||[]).find(p=>p.date===dates[i]);
        return s.name+" "+fmt(p?.value,s.digits||2)+(p?.n==null || (s.total!=null && p.n===s.total)?"":"（样本 "+p.n+"）");
      }).join(" · ");
      readout.hidden=false;
    });
    svg.addEventListener("pointerleave",()=>{
      host.querySelector(".plot-readout").hidden=true;
      const cursor=svg.querySelector(".plot-cursor");
      if(cursor){cursor.setAttribute("x1",-1);cursor.setAttribute("x2",-1);}
    });
  }
}
