"use strict";
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v, digits=2) => v == null || !Number.isFinite(Number(v)) ? "—" : Number(v).toFixed(digits);
const pct = v => v == null ? "—" : (Number(v)>0?"+":"")+fmt(v)+"%";
const tone = v => v > 0 ? "up" : v < 0 ? "down" : "";
const signed = v => v == null ? "—" : (v>0?"+":"")+fmt(v,1);
const levelLabel = l => ({weekly:"周线",daily:"日线",monthly:"月线","4h":"4 小时","2h":"2 小时","60m":"60 分钟","30m":"30 分钟"}[l]||l);
const state = {
  page:"market", symbol:null, level:"daily", filterLevel:"daily", layers:["ladder"],
  sector:null, sectorSort:"rs", sectorDesc:true,
  stockSort:null, stockDesc:true, query:"", navQuery:"", expression:null,
  columns:[], rows:[], allRows:[],
  levels:[], scanner:null, sectorData:null, marketData:null, stockData:null,
  detail:null, request:0, detailRequest:0, scroll:{}, filterOpen:false
};
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok || data.error) throw new Error(data.error?.message || data.error || response.statusText);
  return data;
}
function message(error) { return '<div class="error" role="alert">'+esc(error.message || error)+'</div>'; }
function modalContent(title, html, actions="") {
  if (!$("dialog").open || $("dialog-title").textContent!==title) return;
  $("dialog-body").innerHTML='<div class="dialog-content">'+html+'</div>';
  $("dialog-body").scrollTop=0;
  $("dialog-footer").innerHTML=actions||'<button data-action="close-dialog">关闭</button>';
}
function modal(title, html, actions="") {
  $("dialog-title").textContent=title;
  if (!$("dialog").open) $("dialog").showModal();
  modalContent(title,html,actions);
}
function go(page, symbol) {
  const hash = "#/"+page+(symbol?"/"+encodeURIComponent(symbol):"");
  if (location.hash === hash) route(); else location.hash=hash;
}
function openStock(symbol, fromRows, context=null, buyType="", buyLevel="") {
  if (fromRows) state.navRows = fromRows.slice();
  state.navBuyType=buyType;state.navBuyLevel=buyLevel;
  if(buyLevel) {state.chartPreset=null;state.level=buyLevel;}
  state.navBuyType="";state.navBuyLevel="";
  state.navQuery="";
  go("stock",symbol);
}
let previousPage=null;
function route() {
  if(previousPage) state.scroll[previousPage]=window.scrollY;
  const [raw, symbol] = location.hash.slice(2).split("/");
  state.page = ["market","sectors","stocks","stock"].includes(raw) ? raw : "market";
  previousPage=state.page;
  if (symbol) state.symbol = decodeURIComponent(symbol);
  $("current-symbol").textContent = state.symbol || "";
  document.querySelectorAll("[data-page]").forEach(a => {
    if (a.dataset.page === state.page) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  loadPage();
}
let activeCharts=[];
let plotObserver=null;
function clearChart() {
  if (plotObserver) { plotObserver.disconnect(); plotObserver=null; }
  document.querySelectorAll(".chart-host").forEach(host=>host._ladderCleanup?.());
  activeCharts=[];
  window.LadderChart?.resetTip();
}
function panel(title, content, aside="") {
  return '<section class="panel"><div class="panel-head"><h2>'+esc(title)+'</h2>'+aside+'</div>'+content+'</section>';
}
function table(headers, rows, cls="") {
  return '<div class="table-wrap"><table class="'+cls+'"><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join("")+
    '</tr></thead><tbody>'+ (rows.length?rows.join(""):'<tr><td colspan="'+headers.length+'" class="empty">暂无数据</td></tr>')+'</tbody></table></div>';
}
function spark(values, color="var(--blue)") {
  const a=(values||[]).filter(v=>v!=null && Number.isFinite(Number(v))).map(Number);
  if (a.length<2) return '<span class="muted">—</span>';
  const lo=Math.min(...a), hi=Math.max(...a), span=hi-lo || 1;
  const points=a.map((v,i)=>(i/(a.length-1)*116+2).toFixed(1)+","+(28-(v-lo)/span*25).toFixed(1)).join(" ");
  return '<svg class="spark" viewBox="0 0 120 32" aria-hidden="true"><polyline points="'+points+'" fill="none" stroke="'+color+'" stroke-width="1.6"/></svg>';
}
const plotColors=["#007aff","#16834b","#b17932","#8b63c7"];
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
function linePlot(id, series) {
  if (!plotDates(series).length || !series.some(s=>(s.points||[]).some(p=>p.value!=null&&Number.isFinite(Number(p.value)))))
    return '<div class="empty">暂无走势数据</div>';
  const scales=[...new Set(series.map(plotScale))];
  const legends=series.map((s,j)=>'<span class="plot-key"><i style="background:'+plotColors[j%plotColors.length]+'"></i>'+
    esc(s.name)+(scales.length>1?' <small>'+ (scales.indexOf(plotScale(s))===0?'左轴':'右轴')+'</small>':'')+'</span>');
  return '<div class="plot-wrap" data-plot="'+esc(id)+'"><div class="plot-legend">'+legends.join("")+'</div>'+
    '<svg role="img" aria-label="走势"></svg><div class="plot-readout muted" hidden></div></div>';
}
function bindPlots(defs) {
  if (plotObserver) plotObserver.disconnect();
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
        html+='<line x1="'+left+'" x2="'+(width-right)+'" y1="'+y+'" y2="'+y+'" stroke="#e5e5ea"/>';
        scales.slice(0,2).forEach((k,j)=>{
          const b=bounds[j];if(!b || (width<240 && i%2)) return;
          const value=b[1]-(b[1]-b[0])*i/4;
          const digits=(b[1]-b[0])/4<0.1?3:1;
          html+='<text x="'+(j?width-right+5:left-5)+'" y="'+y+'" dominant-baseline="middle" text-anchor="'+(j?'start':'end')+'" font-size="11" fill="#6e6e73">'+fmt(Math.abs(value)<1e-9?0:value,digits)+'</text>';
        });
      }
      series.forEach((s,j)=>{
        const b=bounds[scales.indexOf(plotScale(s))];if(!b)return;
        let path="",drawing=false;
        dates.forEach((date,i)=>{
          const v=maps[j].get(date);
          if(v==null || !Number.isFinite(Number(v))) {drawing=false;return;}
          const y=top+(b[1]-Number(v))/(b[1]-b[0])*h;
          path+=(drawing?" L":" M")+x(i).toFixed(2)+" "+y.toFixed(2);drawing=true;
        });
        html+='<path d="'+path+'" fill="none" stroke="'+plotColors[j%plotColors.length]+'" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>';
      });
      html+='<line class="plot-cursor" x1="-1" x2="-1" y1="'+top+'" y2="'+(height-bottom)+'" stroke="#86868b"/>';
      html+='<text x="'+left+'" y="'+(height-5)+'" font-size="11" fill="#6e6e73">'+esc(dates[0])+'</text>';
      if(w>145 && dates.length>1) html+='<text x="'+(width-right)+'" y="'+(height-5)+'" text-anchor="end" font-size="11" fill="#6e6e73">'+esc(dates.at(-1))+'</text>';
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
function displayTime(value) {
  if(!value)return "无行情";
  const s=String(value);return s.length>=16?s.slice(0,10)+" "+s.slice(11,16):s;
}
function overview(view, extra={}) {
  return api("/api/overview?"+new URLSearchParams({view,...Object.fromEntries(Object.entries(extra).filter(([,v])=>v!=null && v!==""))}));
}
function stockLink(r) {
  return '<button class="text-button link" data-open="'+esc(r.symbol)+'">'+esc(r.symbol)+'</button>';
}
async function loadPage(keep=false) {
  const id=++state.request;
  if(!keep) {
    clearChart();
    $("view").innerHTML='<div class="empty">正在加载…</div>';
  }
  try {
    if (state.page==="market") {
      const d=await overview("market"); if(id!==state.request)return;
      clearChart();state.marketData=d; renderMarket(d);
    } else if (state.page==="sectors") {
      const d=await overview("sectors"); if(id!==state.request)return;
      clearChart();state.sectorData=d; renderSectors();
    } else if (state.page==="stocks") {
      await loadStocks(id);
    } else {
      if (!state.symbol) {
        const d=await overview("stocks"); if(id!==state.request)return;
        state.navRows=d.rows; if (!d.rows.length) { $("view").innerHTML='<div class="empty">暂无本地股票数据</div>';return; }
        go("stock",d.rows[0].symbol);return;
      }
      await loadDetail(id);
    }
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
function renderMarket(d) {
  const health=d.health, hist=(health?.history||[]).map(x=>({date:x.date,value:x.exposureScore}));
  const ext=d.breadth?.history||[];
  const benchmark=new Map((d.benchmark?.points||[]).map(p=>[p.date,p.close]));
  const benchmarkSeries=days=>({name:(d.benchmark?.symbol||"基准").replace("US.",""),
    scale:"price",points:days.map(date=>({date,value:benchmark.get(date)??null}))});
  const latest=ext.slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).at(-1);
  const count=v=>v==null?"—":Number(v).toLocaleString("en-US");
  const breadthStats=latest?'<div class="stats market-facts"><span>上涨 <b class="up">'+count(latest.advancing_count)+'</b></span>'+
    '<span>下跌 <b class="down">'+count(latest.declining_count)+'</b></span><span>平盘 '+count(latest.unchanged_count)+'</span>'+
    '<span>52 周新高 / 新低 '+count(latest.new_high_52week_count)+' / '+count(latest.new_low_52week_count)+'</span>'+
    '<span class="muted">涨跌样本 '+count(latest.advance_decline_eligible_count)+'</span></div>':'';
  const breadthSample='<div class="stats muted">均线样本 50 日 '+count(latest?.sma50_eligible_count)+' · 200 日 '+count(latest?.sma200_eligible_count)+'</div>';
  const breadthSeries=[
    {name:"站上 50 日均线 %",scale:"percent",points:ext.map(x=>({date:x.date,value:x.above_sma50_pct,n:x.sma50_eligible_count}))},
    {name:"站上 200 日均线 %",scale:"percent",points:ext.map(x=>({date:x.date,value:x.above_sma200_pct,n:x.sma200_eligible_count}))},
    benchmarkSeries(ext.map(x=>x.date))
  ];
  const local=d.localBreadth||{}, dates=local.dates||[];
  const localSeries=[
    {name:"CD 买入 %",scale:"percent",points:dates.map((date,i)=>({date,value:local.buyP?.[i],n:local.n?.[i]}))},
    {name:"CD 卖出 %",scale:"percent",points:dates.map((date,i)=>({date,value:local.sellP?.[i],n:local.n?.[i]}))},
    benchmarkSeries(dates)
  ];
  const indexRows=d.indices.map(r=>'<tr><td>'+stockLink(r)+' <span class="muted">'+esc(r.name)+'</span></td><td>'+fmt(r.price)+'</td><td class="'+tone(r.change)+'">'+pct(r.change)+'</td><td>'+spark(r.spark)+'</td><td class="muted">'+esc(displayTime(r.asOf))+'</td></tr>');
  const healthHtml=health ? '<div class="stats"><strong>'+esc(health.stance||"—")+'</strong><span>评分 <b>'+fmt(health.exposureScore,1)+'</b></span><span>派发日 <b>'+esc(health.distributionDays??"—")+'</b></span><span>VIX <b>'+fmt(health.vix)+'</b></span><span>趋势 <b>'+esc(health.trend||"—")+'</b></span></div>'+
    '<div class="components">'+Object.entries(health.components||{}).map(([k,v])=>'<span>'+esc(({base:"基础分",dist_from_200dma:"距 200 日均线",dist_from_50dma:"距 50 日均线",distribution_drag:"派发扣分",ma_alignment:"均线排列"})[k]||k)+' '+fmt(v,1)+'</span>').join("")+'</div>'+
    linePlot("health",[{name:"评分",points:hist}]) : '<div class="empty">暂无市场健康数据</div>';
  $("view").innerHTML='<div class="page-heading"><h1>大盘</h1><span class="muted">刷新 '+esc(d.refreshedAt)+'</span><button data-action="retry">刷新</button></div>'+
    panel("主要指数",table(["代码 / 名称","最新价","日涨跌","近期走势","数据时间"],indexRows))+
    '<div class="grid">'+panel("市场健康",healthHtml, '<span class="muted">'+esc(health?.date||"")+'</span>')+
    panel("外部市场广度",breadthStats+breadthSample+linePlot("breadth",breadthSeries),'<span class="muted">'+esc(latest?.date||"")+'</span>')+'</div>'+
    panel("本地样本广度",'<div class="stats market-facts"><span>上涨 <b class="up">'+count(local.upC?.at(-1))+'</b></span><span>下跌 <b class="down">'+count(local.downC?.at(-1))+'</b></span>'+
      '<span>CD 买入 '+count(local.buyC?.at(-1))+' · 卖出 '+count(local.sellC?.at(-1))+'</span><span class="muted">有效样本 '+count(local.n?.at(-1))+' · '+esc(dates.at(-1)||"")+'</span></div>'+linePlot("local",localSeries));
  bindPlots({health:[{name:"评分",points:hist}],breadth:breadthSeries,local:localSeries});
}
const sectorSplit=window.matchMedia("(min-width: 700px)");
function missingSample(n,total,label) {
  if(n==null || n>=total || !total)return "";
  return ' <small class="sample-gap" title="'+esc(label)+'有 '+n+' 只有效数据，板块共 '+total+' 只">'+
    (n===0?"无数据":(total-n)+" 无数据")+'</small>';
}
function renderSectors() {
  const d=state.sectorData; if(!d)return;
  const oldWrap=document.querySelector(".sector-split .table-wrap");
  const scroll=oldWrap?{top:oldWrap.scrollTop,left:oldWrap.scrollLeft}:null;
  const key=state.sectorSort;
  const get=(r,k)=>k==="d5"?r.changes?.["5"]:k==="d20"?r.changes?.["20"]:k==="r20"?r.returns?.["20"]?.value:k==="r60"?r.returns?.["60"]?.value:
    (k==="up"||k==="down")&&!r.dailyN?null:r[k];
  const rows=d.rows.slice().sort((a,b)=>{
    const x=get(a,key),y=get(b,key);if(x==null)return y==null?0:1;if(y==null)return -1;
    return (x-y)*(state.sectorDesc?-1:1);
  });
  const sort=(label,k)=>'<button class="head-button" data-sector-sort="'+k+'">'+label+(key===k?(state.sectorDesc?" ↓":" ↑"):"")+'</button>';
  const sortControl='<label class="sector-sort-control">排序 <select id="sector-sort">'+
    Object.entries({rs:"RS",d5:"5 日 RS 变化",d20:"20 日 RS 变化",rankChange:"排名变化",r20:"20 日收益",r60:"60 日收益",up:"上涨家数",down:"下跌家数"}).map(([k,v])=>
      '<option value="'+k+'" '+(k===key?"selected":"")+'>'+v+'</option>').join("")+
    '</select></label><button class="sector-sort-control" data-action="reverse-sector-sort" aria-label="切换排序方向">'+(state.sectorDesc?"↓":"↑")+'</button>';
  let plots={};
  if(sectorSplit.matches && !rows.some(r=>r.name===state.sector))state.sector=rows[0]?.name||null;
  const selected=rows.find(r=>r.name===state.sector);
  let detail="";
  if(selected) {
    const rs=[{name:"RS 均值",points:selected.rsHistory,total:selected.total}];
    const curve=[{name:"成员等权走势（起点 1）",points:selected.curve,total:selected.total,digits:3}];
    plots={sectorRs:rs,sectorCurve:curve};
    const subs=d.subgroups.filter(x=>x.concept===selected.name && x.sub);
    detail='<div class="sector-detail-inner">'+
      '<div class="sector-detail-title"><strong>'+esc(selected.name)+'</strong>'+
      '<span class="muted">'+selected.total+' 只成员 · RS '+esc(selected.rsDate||"—")+' · 日线 '+esc(selected.dailyDate||"—")+'</span></div>'+
      '<div class="sector-figures">'+
        '<span>5 日 RS <b class="'+tone(selected.changes?.["5"])+'">'+signed(selected.changes?.["5"])+'</b></span>'+
        '<span>20 日 RS <b class="'+tone(selected.changes?.["20"])+'">'+signed(selected.changes?.["20"])+'</b></span>'+
        '<span>排名变化 <b class="'+tone(selected.rankChange)+'">'+(selected.rankChange==null?"—":(selected.rankChange>0?"+":"")+selected.rankChange)+'</b></span>'+
        ["20","60"].map(n=>'<span>'+n+' 日收益 <b class="'+tone(selected.returns?.[n]?.value)+'">'+pct(selected.returns?.[n]?.value)+'</b></span>').join("")+
      '</div>'+
      '<div class="grid plot-grid">'+linePlot("sectorRs",rs)+linePlot("sectorCurve",curve)+'</div>'+
      (selected.rsN<selected.total?'<div class="muted">RS '+missingSample(selected.rsN,selected.total,"RS")+'</div>':"")+
      (selected.curveN<selected.total?'<div class="muted">等权走势 '+missingSample(selected.curveN,selected.total,"等权走势")+'</div>':"")+
      (selected.curveReason?'<div class="toolbar muted">'+esc(selected.curveReason)+'</div>':"")+
      (Object.values(selected.comparisons||{}).some(c=>c.coverageChanged)?'<details class="sector-comparison"><summary>比较期样本变化</summary>'+
        [5,20].map(n=>{
          const c=selected.comparisons?.[n];if(!c)return '<div>'+n+' 日前 · 无比较数据</div>';
          return '<div>'+n+' 日 · '+esc(c.dates.join(" → "))+' · 板块样本 '+esc(c.members.join(" → "))+
            ' · 有 RS 代码数 '+esc(c.universe.join(" → "))+' · 参排板块 '+esc(c.ranked.join(" → "))+'</div>';
        }).join("")+'</details>':"")+
      '<div class="sector-members"><div class="toolbar"><b>成员</b>'+
      (subs.length?'<select id="sector-member-sub" aria-label="成员子类"><option value="">全部成员</option>'+
        subs.map(x=>'<option value="'+esc(x.sub)+'" '+(state.sectorSub===x.sub?'selected':'')+'>'+esc(x.sub)+'</option>').join("")+'</select>':"")+
      '</div><div class="sector-member-list"><div class="empty">正在读取成员…</div></div></div></div>';
  }
  const body=rows.map(r=>'<tr data-sector="'+esc(r.name)+'" class="'+(r.name===state.sector?'selected':'')+'"><td><button class="text-button link" data-select-sector="'+esc(r.name)+'" aria-expanded="'+(r.name===state.sector)+'">'+esc(r.name)+'</button></td>'+
    '<td>'+fmt(r.rs,1)+missingSample(r.rsN,r.total,"RS")+'</td>'+
    ["5","20"].map(n=>'<td class="'+tone(r.changes?.[n])+'">'+signed(r.changes?.[n])+
      (r.comparisons?.[n]?.coverageChanged?' <span class="coverage-mark" title="比较期样本或参排范围发生变化">＊</span>':"")+'</td>').join("")+
    '<td class="'+tone(r.rankChange)+'">'+(r.rankChange==null?"—":(r.rankChange>0?"+":"")+r.rankChange)+
      '</td>'+
    ["20","60"].map(n=>'<td class="'+tone(r.returns?.[n]?.value)+'">'+pct(r.returns?.[n]?.value)+missingSample(r.returns?.[n]?.n,r.total,n+" 日收益")+'</td>').join("")+
    '<td><span class="up">'+(r.dailyN?r.up:"—")+'</span> / <span class="down">'+(r.dailyN?r.down:"—")+'</span>'+missingSample(r.dailyN,r.total,"当日涨跌")+'</td></tr>'+
    (!sectorSplit.matches && r.name===state.sector?'<tr class="sector-detail"><td colspan="8">'+detail+'</td></tr>':""));
  $("view").innerHTML='<div class="page-heading"><h1>板块</h1><button data-action="retry">刷新</button><button data-action="manage-sectors">维护板块</button></div>'+
    '<div class="sector-workspace '+(sectorSplit.matches?'sector-split':'')+'">'+
    panel("板块比较",table(["板块",sort("RS","rs"),sort("5 日变化","d5"),sort("20 日变化","d20"),sort("排名变化","rankChange"),sort("20 日收益","r20"),sort("60 日收益","r60"),sort("涨","up")+" / "+sort("跌","down")],body),'<div class="inline">'+sortControl+'</div>')+
    (sectorSplit.matches?'<section class="panel sector-inspector">'+(detail||'<div class="empty">暂无板块</div>')+'</section>':"")+'</div>';
  bindPlots(plots);
  if(selected) {
    if($("sector-member-sub"))$("sector-member-sub").onchange=e=>{
      state.sectorSub=e.target.value;loadSectorMembers(selected.name,state.sectorSub);
    };
    loadSectorMembers(selected.name,state.sectorSub||null);
  }
  const wrap=document.querySelector(".sector-split .table-wrap");
  if(wrap && scroll){wrap.scrollTop=scroll.top;wrap.scrollLeft=scroll.left;}
  $("sector-sort").onchange=e=>{state.sectorSort=e.target.value;state.sectorDesc=true;renderSectors();};
}
function selectSector(name) {
  if(state.sector===name)return;
  const row=[...document.querySelectorAll("[data-sector]")].find(el=>el.dataset.sector===name);
  if(!row)return;
  const top=row.getBoundingClientRect().top, wrap=row.closest(".table-wrap");
  const left=wrap.scrollLeft, scroll=wrap.scrollTop;
  state.sector=name;state.sectorSub=null;renderSectors();
  const next=[...document.querySelectorAll("[data-sector]")].find(el=>el.dataset.sector===name);
  if(!next)return;
  next.closest(".table-wrap").scrollLeft=left;
  next.closest(".table-wrap").scrollTop=scroll;
  next.querySelector("button").focus({preventScroll:true});
  if(sectorSplit.matches)return;
  window.scrollBy(0,next.getBoundingClientRect().top-top);
  const detail=next.nextElementSibling;
  if(detail?.classList.contains("sector-detail")) {
    const y=detail.getBoundingClientRect().top;
    const room=Math.min(250,window.innerHeight*0.4);
    if(y>window.innerHeight-room)window.scrollBy(0,y-(window.innerHeight-room));
  }
}
sectorSplit.addEventListener("change",()=>{if(state.page==="sectors" && state.sectorData)renderSectors();});
async function loadSectorMembers(concept,sub) {
  const host=document.querySelector(".sector-member-list");if(!host)return;
  const request=host._request=(host._request||0)+1;
  host.innerHTML='<div class="empty">正在读取成员…</div>';
  try {
    const d=await overview("stocks",{scope:"sector",concept,sub});
    if(!host.isConnected || request!==host._request)return;
    const rows=d.rows.slice().sort((a,b)=>a.rs==null?(b.rs==null?0:1):b.rs==null?-1:b.rs-a.rs);
    host._rows=rows;state.levels=d.levels||state.levels;
    host.innerHTML=rows.map(r=>'<button data-member-stock="'+esc(r.symbol)+'"><span>'+esc(r.symbol)+' · '+esc(r.name)+'</span><span class="muted">RS '+fmt(r.rs,0)+'</span></button>').join("")||'<div class="empty">暂无成员</div>';
  } catch(e) {if(host.isConnected && request===host._request)host.innerHTML=message(e);}
}

function usesPeriod(columns,expr,meta) {
  const fields=new Map(Object.values(meta?.fields||{}).map(f=>[f.column,f]));
  const keys=[...columns,...(expr?.required?.conditions||[]).map(c=>c.field),
    ...(expr?.groups||[]).flatMap(g=>(g.conditions||[]).map(c=>c.field))];
  return keys.some(k=>fields.has(k) && fields.get(k).source!=="external" && !fields.get(k).level);
}
async function loadStocks(id) {
  const args={level:state.filterLevel};
  const [d, scan]=await Promise.all([
    overview("stocks",args),
    state.expression || state.columns.length ? api("/api/scanner",{...args,expression:state.expression||{required:{conditions:[]}}}) : Promise.resolve(null),
    getScanner().catch(()=>null)
  ]);
  if(id!==state.request)return;
  clearChart();
  state.stockData=d; state.allRows=d.rows; state.levels=d.levels;
  if(scan) state.scanner=scan;
  state.evaluable=scan?.evaluable??d.rows.length;
  const by=new Map((scan?.rows||[]).map(r=>[r.symbol,r]));
  state.rows=d.rows.filter(r=>!state.expression || by.has(r.symbol)).map(r=>({...r,extra:by.get(r.symbol)||{}}));
  renderStocks();
}
function sortedRows() {
  let rows=state.rows.filter(r=>(r.symbol+" "+r.name).toLowerCase().includes(state.query.toLowerCase()));
  const k=state.stockSort;
  if(k) rows=rows.slice().sort((a,b)=>{
    const x=k in a?a[k]:a.extra?.[k],y=k in b?b[k]:b.extra?.[k];
    if(x==null)return y==null?0:1;if(y==null)return -1;
    return (typeof x==="number" && typeof y==="number"?x-y:String(x).localeCompare(String(y)))*(state.stockDesc?-1:1);
  });
  return rows;
}
function renderStocks() {
  const meta=state.scanner;
  const presets=(meta?.presets||[]).filter(p=>allowedExpression(meta.presetExpressions?.[p.id]));
  const active=presets.find(p=>JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(state.expression));
  const presetName=p=>meta.labels?.preset?.[p.id]||p.name||p.id;
  $("view").innerHTML='<div class="page-heading"><h1>股票</h1><button data-action="retry">刷新</button></div>'+
    '<section class="panel stock-toolbar"><div class="toolbar"><input id="stock-query" placeholder="搜索代码或名称" value="'+esc(state.query)+'">'+
    '<button data-action="filters">筛选'+(state.expression?" · 已应用":"")+'</button>'+
    (state.expression?'<button data-action="clear-filter">清除筛选</button>':"")+
    (usesPeriod(state.columns,state.expression,state.scanner)?'<label>数据周期 <select id="filter-level">'+state.levels.map(l=>'<option value="'+esc(l)+'" '+(l===state.filterLevel?"selected":"")+'>'+esc(levelLabel(l))+'</option>').join("")+'</select></label>':"")+
    '<button data-action="columns">列设置</button><span class="muted" id="stock-count"></span></div>'+
    (presets.length?'<div class="stock-presets"><span class="muted">快速筛选</span><div class="preset-strip">'+
      '<button data-preset="" class="'+(!state.expression?"active":"")+'">全部</button>'+
      presets.map(p=>'<button data-preset="'+esc(p.id)+'" class="'+(active?.id===p.id?"active":"")+'">'+esc(presetName(p))+'</button>').join("")+
      '</div><select id="preset-jump" aria-label="选择筛选预设"><option value="">预设列表</option>'+
      presets.map(p=>'<option value="'+esc(p.id)+'">'+esc(presetName(p))+'</option>').join("")+'</select></div>':"")+
    (state.expression?'<div class="filter-summary muted">'+esc(describeExpression(state.expression))+'</div>':"")+
    '</section><div class="stock-workspace"><section class="panel stock-results"><div id="stock-table"></div></section>'+
    '<div id="inline-detail" class="detail-main"></div></div>';
  const applyPreset=id=>{
    state.expression=id?structuredClone(meta.presetExpressions[id]):null;
    loadPage(true);
  };
  document.querySelectorAll("[data-preset]").forEach(b=>b.onclick=()=>applyPreset(b.dataset.preset));
  if($("preset-jump"))$("preset-jump").onchange=e=>{if(e.target.value)applyPreset(e.target.value);};
  const strip=document.querySelector(".preset-strip"), chosen=strip?.querySelector(".active");
  if(chosen)strip.scrollLeft=Math.max(0,chosen.offsetLeft-strip.offsetLeft-strip.clientWidth/2+chosen.clientWidth/2);
  $("stock-query").addEventListener("input",e=>{
    state.query=e.target.value;renderStockTable();selectInlineStock(state.symbol);
  });
  if($("filter-level"))$("filter-level").onchange=e=>{state.filterLevel=e.target.value;loadPage();};
  renderStockTable();
  selectInlineStock(state.symbol);
}
function selectInlineStock(symbol, level="") {
  const rows=sortedRows();
  const selected=rows.find(r=>r.symbol===symbol)||rows[0];
  state.symbol=selected?.symbol||null;
  state.navRows=rows;
  state.navBuyType="";state.navBuyLevel="";state.navQuery="";
  if(level){state.level=level;state.chartPreset=null;}
  document.querySelectorAll("[data-stock-row]").forEach(row=>row.classList.toggle("selected",row.dataset.stockRow===state.symbol));
  if(!selected){++state.detailRequest;clearChart();$("inline-detail").innerHTML='<div class="empty">没有匹配股票</div>';return;}
  loadDetail(state.request,true);
}
function buyPointCell(points,symbol) {
  if(!Array.isArray(points) || !points.length)return '<span class="muted">无数据</span>';
  const hits=points.filter(p=>p.types?.length);
  if(!hits.length)return '<span class="muted">'+(points.some(p=>p.types==null)?"数据不全":"无买点")+'</span>';
  return hits.flatMap(p=>p.types.map(t=>'<button class="buy-point" data-buy-open="'+esc(t)+'" data-buy-level="'+esc(p.level)+'" data-buy-symbol="'+esc(symbol)+'" title="'+esc(p.asOf||"时间未知")+'">'+
    esc(levelLabel(p.level))+' '+esc(buyLabels[t]||t)+'</button>')).join(" ");
}
function sourceLabel(source) {
  return ({futu_snapshot:"OpenD 快照",local:"本地 REST",derived:"本地计算",external:"外部日度"})[source]||"无数据";
}
function renderStockTable() {
  const rows=sortedRows();
  const sort=(label,k)=>'<button class="head-button" data-stock-sort="'+esc(k)+'">'+esc(label)+(state.stockSort===k?(state.stockDesc?" ↓":" ↑"):"")+'</button>';
  const labels=state.scanner?.labels?.fields||{};
  const fieldName=k=>{
    const found=Object.entries(state.scanner?.fields||{}).find(([,f])=>f.column===k);
    return labels[k]||(found?labels[found[0]]||found[0]:k);
  };
  const fieldValue=(k,v)=>{
    if(v==null)return "—";
    if(typeof v==="number")return v.toLocaleString("en-US",{maximumFractionDigits:2});
    if(typeof v==="boolean")return v?"是":"否";
    if(Array.isArray(v))return v.join("、");
    return String(v);
  };
  const body=rows.map((r,i)=>{
    return '<tr data-stock-row="'+esc(r.symbol)+'" class="'+(r.symbol===state.symbol?'selected':'')+'"><td><span class="stock-cell">'+stockLink(r)+' <span class="stock-name muted" title="'+esc(r.name)+'">'+esc(r.name)+'</span></span></td>'+
      '<td title="'+esc(sourceLabel(r.priceSource)+" · "+(r.asOf||"无行情"))+'">'+fmt(r.price)+
        (r.priceSource==="external"?' <small class="muted">外部</small>':"")+'</td>'+
      '<td class="'+tone(r.change)+'">'+pct(r.change)+'</td><td>'+fmt(r.rs,0)+'</td>'+
      '<td class="buy-points">'+buyPointCell(r.clBuyPoints,r.symbol)+'</td>'+
      state.columns.map(k=>{
        const src=r.extra?.fieldSources?.[k];
        return '<td'+(src?' title="'+esc(sourceLabel(src.source)+" · "+(src.asOf||"时间未知"))+'"':"")+'>'+
          esc(fieldValue(k,r.extra?.[k]))+(src?.source==="external"?' <small class="muted">外部</small>':"")+'</td>';
      }).join("")+
      '</tr>';
  });
  $("stock-count").textContent="显示 "+rows.length+" / "+state.allRows.length;
  $("stock-table").innerHTML=table([sort("代码 / 名称","symbol"),sort("最新价","price"),sort("日涨跌","change"),sort("RS","rs"),
    '<span title="各周期最新笔的买点，悬停查看数据时间">缠购买点</span>',
    ...state.columns.map(k=>sort(fieldName(k),k))],body,"stock-table");
}
function describeExpression(expr) {
  const label=field=>{
    const found=Object.entries(state.scanner?.fields||{}).find(([,f])=>f.column===field);
    return state.scanner?.labels?.fields?.[field] || (found && (state.scanner?.labels?.fields?.[found[0]]||found[0])) || field;
  };
  const required=(expr?.required?.conditions||[]).map(c=>label(c.field)+" "+
    (c.kind==="range"?[c.min==null?"":("≥"+c.min),c.max==null?"":("≤"+c.max)].filter(Boolean).join(" "):
      c.kind==="boolean"?String(c.value):c.pattern|| (c.values||[]).join(","))).join(" · ");
  return [required,(expr?.groups||[]).length?expr.groups.length+" 个条件组":""].filter(Boolean).join(" · ")||"未设置条件";
}
function allowedField(k,f) {
  return f.shape!=="series";
}
let draft=null, filterMeta=null;
async function getScanner() {
  if(!filterMeta) filterMeta=await api("/api/scanner",{level:state.filterLevel,expression:{required:{conditions:[]}}});
  state.scanner=filterMeta;
  return filterMeta;
}
function allowedExpression(expr) {
  const conditions=[...(expr?.required?.conditions||[]),...(expr?.groups||[]).flatMap(g=>g.conditions||[])];
  return conditions.every(c=>allowedField(c.field,{column:c.field}));
}
async function openFilters() {
  modal("筛选器",'<div class="empty">正在读取筛选字段…</div>');
  try {
    const meta=await getScanner();
    draft=structuredClone(state.expression||{required:{conditions:[]},groups:[],group_join:"any"});
    draft.required ||= {conditions:[]}; draft.required.conditions ||= []; draft.groups ||= [];
    const presets=(meta.presets||[]).filter(p=>allowedExpression(meta.presetExpressions?.[p.id]));
    modalContent("筛选器",
      '<label id="draft-level-wrap" hidden>数据周期 <select id="draft-level">'+state.levels.map(l=>'<option value="'+esc(l)+'" '+(l===state.filterLevel?"selected":"")+'>'+esc(levelLabel(l))+'</option>').join("")+'</select></label>'+
      '<label>预设 <select id="preset-select"><option value="">自定义</option>'+presets.map(p=>
        '<option value="'+esc(p.id)+'" '+(JSON.stringify(meta.presetExpressions[p.id])===JSON.stringify(state.expression)?"selected":"")+'>'+esc(meta.labels?.preset?.[p.id]||p.name||p.id)+'</option>').join("")+'</select></label>'+
      '<div id="condition-list"></div>',
      '<button data-action="add-group">添加条件组</button><button data-action="clear-filter">清除</button>'+
      '<button data-action="close-dialog">取消</button><button class="primary" data-action="apply-filter">应用筛选</button>');
    $("preset-select").onchange=e=>{
      const exp=meta.presetExpressions?.[e.target.value];
      if(exp) {
        draft=structuredClone(exp); draft.required ||= {conditions:[]};
        draft.required.conditions ||= []; draft.groups ||= []; renderConditions();
      }
    };
    renderConditions();
  } catch(e){modalContent("筛选器",message(e));}
}
function conditionArray(section) {
  return section==="r"?draft.required.conditions:draft.groups[Number(section.slice(1))].conditions;
}
function renderConditions() {
  $("draft-level-wrap").hidden=!usesPeriod([],draft,filterMeta);
  const fields=Object.entries(filterMeta.fields||{}).filter(([k,f])=>allowedField(k,f));
  const labels=filterMeta.labels?.fields||{};
  const section=(id,title,conditions)=>'<section class="condition-section"><div class="inline"><b>'+title+'</b>'+
    (id==="r"?"":'<button data-remove-group="'+id.slice(1)+'">移除组</button>')+'</div>'+
    (conditions.length?'<div class="condition-head" aria-hidden="true"><span>字段</span><span>范围 / 值</span></div>':"")+
    conditions.map((c,i)=>{
      const choice=fields.find(([,f])=>f.column===c.field)||fields[0]; if(!choice)return "";
      const [k,f]=choice; if(!c.field){c.field=f.column;c.kind=f.kind;if(f.kind==="boolean")c.value=true;}
      const key=id+":"+i;
      const input=c.kind==="range"?'<input type="number" step="any" data-bound="min" data-condition="'+key+'" placeholder="最小" value="'+esc(c.min??"")+'">'+
        '<input type="number" step="any" data-bound="max" data-condition="'+key+'" placeholder="最大" value="'+esc(c.max??"")+'">':
        c.kind==="boolean"?'<select data-bound="value" data-condition="'+key+'"><option value="true" '+(c.value!==false?"selected":"")+'>是</option><option value="false" '+(c.value===false?"selected":"")+'>否</option></select>':
        c.kind==="categorical"?'<input data-bound="values" data-condition="'+key+'" placeholder="值，用逗号分隔" value="'+esc((c.values||[]).join(","))+'">':
        '<input data-bound="pattern" data-condition="'+key+'" placeholder="包含文字" value="'+esc(c.pattern||"")+'">';
      return '<div class="condition-row"><select data-field-key="'+key+'">'+fields.map(([keyName,meta])=>
        '<option value="'+esc(meta.column)+'" '+(meta.column===f.column?"selected":"")+'>'+esc(labels[keyName]||keyName)+'</option>').join("")+'</select>'+input+
        '<button data-remove-condition="'+key+'">移除</button></div>';
    }).join("")+'<button data-add-condition="'+id+'">添加条件</button></section>';
  $("condition-list").innerHTML=section("r","必须满足",draft.required.conditions)+
    (draft.groups.length?'<label>条件组之间 <select id="group-join"><option value="any" '+(draft.group_join!=="all"?"selected":"")+'>任一组</option><option value="all" '+(draft.group_join==="all"?"selected":"")+'>全部组</option></select></label>':"")+
    draft.groups.map((g,i)=>section("g"+i,"第 "+(i+1)+" 组 · "+(g.match==="any"?"任一条件":"全部条件")+
      ' <select data-group-match="'+i+'"><option value="all" '+(g.match!=="any"?"selected":"")+'>全部</option><option value="any" '+(g.match==="any"?"selected":"")+'>任一</option></select>',g.conditions||[])).join("");
  $("condition-list").onchange=e=>{
    const t=e.target,d=t.dataset;
    if(t.id==="group-join"){draft.group_join=t.value;return;}
    if(d.groupMatch!=null){draft.groups[Number(d.groupMatch)].match=t.value;return;}
    const key=d.fieldKey||d.condition; if(!key)return;
    const [sectionId,i]=key.split(":");const arr=conditionArray(sectionId);
    if(d.fieldKey) {
      const f=fields.find(([,v])=>v.column===t.value)?.[1];
      if(f)arr[i]={field:f.column,kind:f.kind,...(f.kind==="boolean"?{value:true}:{})};
      renderConditions();return;
    }
    const c=arr[i],bound=d.bound;
    if(bound==="min"||bound==="max") c[bound]=t.value===""?null:Number(t.value);
    else if(bound==="value") c.value=t.value==="true";
    else if(bound==="values"){c.values=t.value.split(",").map(x=>x.trim()).filter(Boolean);c.mode="include";}
    else c[bound]=t.value;
  };
}
let columnDraft=new Set();
async function openColumns() {
  modal("列设置",'<div class="empty">正在读取字段…</div>');
  try {
    const meta=await getScanner(), labels=meta.labels?.fields||{};
    columnDraft=new Set(state.columns);
    modalContent("列设置",'<input id="column-search" placeholder="搜索字段" aria-label="搜索字段"><div id="column-options"></div>',
      '<button data-action="close-dialog">取消</button><button class="primary" data-action="apply-columns">应用</button>');
    const seen=new Set(["symbol","rs","rs_rating","current_price","close","chg",
      "cl_single_buy","cl_second_buy","cl_three_buy"]);
    const fields=Object.entries(meta.fields).filter(([k,f])=>{
      if(!allowedField(k,f) || seen.has(f.column))return false;
      seen.add(f.column);return true;
    });
    const render=()=>{
      const q=$("column-search").value.trim().toLowerCase();
      const groups=new Map();
      for(const [k,f] of fields) {
        const label=labels[k]||k;
        if(q && ![label,k,f.column].some(v=>String(v).toLowerCase().includes(q)))continue;
        if(!groups.has(f.group))groups.set(f.group,[]);
        groups.get(f.group).push('<label><input type="checkbox" data-column="'+esc(f.column)+'" '+
          (columnDraft.has(f.column)?"checked":"")+'> '+esc(label)+'</label>');
      }
      $("column-options").innerHTML=[...groups].map(([g,items])=>'<section class="column-group"><h3>'+
        esc(meta.labels?.groups?.[g]||g)+'</h3><div class="column-options">'+items.join("")+'</div></section>').join("")||
        '<div class="empty">无匹配字段</div>';
    };
    $("column-search").oninput=render;
    $("column-options").onchange=e=>{
      const c=e.target.dataset.column;if(c==null)return;
      if(e.target.checked)columnDraft.add(c);else columnDraft.delete(c);
    };
    render();
  } catch(e){modalContent("列设置",message(e));}
}
// 仅格式化 L2 返回的事实卡，按需获取，不在打开图表时回放。
function isMissing(v) {return v===null || v===undefined;}
function num(v,n=2) {return fmt(v,n);}
  function buildChanlunCopyText(card) {
    if (!card) return "";
    var lines = [];
    var meta = card.meta || {};
    var p2 = function (v) { return v === null || v === undefined ? "—" : Number(v).toFixed(2); };
    var trunc = function (o) { return o && o.truncated ? "（共 " + o.total + " 条，列最近 " + o.shown + " 条）" : ""; };
    lines.push("== " + meta.symbol + " 缠论事实卡（纯事实，判定请自行给出）==");
    if (card.rs && card.rs.rs !== null && card.rs.rs !== undefined) {
      var r = card.rs, rsDoc = null, segs = ["RS 相对强度（全市场百分位）: " + r.rs];
      if (r.rs1m !== null && r.rs1m !== undefined) segs.push("1月 " + r.rs1m);
      if (r.rs3m !== null && r.rs3m !== undefined) segs.push("3月 " + r.rs3m);
      if (r.rs12m !== null && r.rs12m !== undefined) segs.push("12月 " + r.rs12m);
      if (rsDoc && rsDoc.asOf) segs.push("快照 " + String(rsDoc.asOf).slice(0, 10));
      if (rsDoc && rsDoc.universe) segs.push("全市场 " + rsDoc.universe + " 只");
      lines.push(segs.join(" · "));
      if (!isMissing(r.week52HighDist) || !isMissing(r.week52LowDist)) {
        var rsDate = (rsDoc && rsDoc.asOf) ? String(rsDoc.asOf).slice(0, 10) : "—";
        lines.push("  52周位置(RS快照 " + rsDate +
          "): 距52周高 " + (isMissing(r.week52HighDist) ? "—" : num(r.week52HighDist, 2) + "%") +
          "（0=在最高，越大离高越远）· 高于52周低 " +
          (isMissing(r.week52LowDist) ? "—" : num(r.week52LowDist, 2) + "%"));
        var cap = r.marketCapUsd;
        var capTxt = isMissing(cap) ? "—"
          : (cap >= 1e12 ? num(cap / 1e12, 2) + "万亿美元"
             : (cap >= 1e8 ? num(cap / 1e8, 1) + "亿美元" : num(cap, 0) + "美元"));
        lines.push("  市值(RS快照 " + rsDate + ") " + capTxt +
          " · ATR14日均波幅 " + (isMissing(r.atr14Pct) ? "—" : num(r.atr14Pct, 2) + "%") +
          "（供 OCO 远端 Stop 留 1.5–2 倍）");
      }
    }
    lines.push("参考收盘 " + p2(meta.closeRef) + "；asOf " + (meta.asOfTs || "—") +
      (meta.tz ? " (tz " + meta.tz + ")" : "") +
      "；来源 facts 表；configHash " + (meta.configHash || "—") +
      "；引擎 " + (meta.engineVersion || "—") + "。");

    // 1) 价位阶梯（按价格降序，距参考收盘的绝对差与百分比；默认展开 ±窗口内，远端折叠）
    var win = meta.ladderWindowPct;
    var ladder = card.anchor_price_map || [];
    var shownLadder = ladder.filter(function (a) { return a.in_window !== false; });
    var farCount = ladder.length - shownLadder.length;
    lines.push("");
    lines.push("【价位阶梯】按价格降序，距参考收盘 " + p2(meta.closeRef) + " 的绝对差/百分比" +
      (win ? "（±" + win + "% 内）" : "") + ":");
    shownLadder.forEach(function (a) {
      lines.push("  " + p2(a.price) + "  " +
        (a.dist_abs === null || a.dist_abs === undefined ? "" :
          (a.dist_abs >= 0 ? "+" : "") + p2(a.dist_abs) + " / " +
          (a.dist_pct >= 0 ? "+" : "") + p2(a.dist_pct) + "%") +
        "  [" + (a.sources || []).join("；") + "]");
    });
    if (farCount > 0) {
      lines.push("  （另有 " + farCount + " 个远端价位在 ±" + (win || "—") + "% 外，已折叠）");
    }

    // 2) 跨周期数值相等事实（精确相等，不造共振结论）
    var eq = card.cross_tf_equalities || {};
    lines.push("");
    lines.push("【跨周期数值相等】");
    (eq.identical_active_zs || []).forEach(function (z) {
      lines.push("  活跃中枢 [" + p2(z.zd) + ", " + p2(z.zg) + "] 数值相同: " + z.levels.join("、"));
    });
    (eq.shared_price_anchors || []).forEach(function (s) {
      lines.push("  价位 " + p2(s.price) + " 来源: " + (s.sources || []).join("；"));
    });
    if (!(eq.identical_active_zs || []).length && !(eq.shared_price_anchors || []).length) {
      lines.push("  无");
    }

    // 3) 各周期状态（笔路径 / 中枢 / 事件，均显式截断）
    var order = Object.keys(card.timeframe_state || {});
    order.forEach(function (lv) {
      var st = card.timeframe_state[lv];
      var m = (meta.levels || {})[lv] || {};
      lines.push("");
      lines.push("[" + (levelLabel(lv) || lv) + "] " + m.bars + "根 · asOf " +
        (m.asOfTs || "—") + " · 收盘 " + p2(m.close) +
        (m.windowStart ? " · 起 " + m.windowStart : ""));
      if (m.error) { lines.push("  缠论算不出: " + m.error); return; }
      if (st.status !== "ok") { lines.push("  无K线"); return; }
      var c = st.counts || {};
      lines.push("  笔" + c.bis + " / 线段" + c.xds + " / 笔中枢" + c.bi_zss +
        " / 段中枢" + c.xd_zss);
      if (st.active_zs) {
        var az = st.active_zs;
        lines.push("  活跃笔中枢 [" + p2(az.zd) + ", " + p2(az.zg) + "] " +
          (az.done ? "完成" : "未完成") +
          (az.dd !== null && az.dd !== undefined ? " · DD " + p2(az.dd) : "") +
          (az.gg !== null && az.gg !== undefined ? " · GG " + p2(az.gg) : "") +
          (az.lines !== null && az.lines !== undefined ? " · 构成笔数 " + az.lines : "") +
          (az.zg_locked === true ? " · ZG已锁死" :
            (az.zg_locked === false && az.zg_cap !== null && az.zg_cap !== undefined
              ? " · ZG未锁死 · H1/H2较低值 " + p2(az.zg_cap) : "")) +
          (az.zd_locked === true ? " · ZD已锁死" :
            (az.zd_locked === false && az.zd_cap !== null && az.zd_cap !== undefined
              ? " · ZD未锁死 · L1/L2较高值 " + p2(az.zd_cap) : "")) +
          (st.close_zone ? " · 收盘位置 " + st.close_zone.enum +
            (st.close_zone.pos_in_zs_pct !== null && st.close_zone.pos_in_zs_pct !== undefined
              ? "(" + st.close_zone.pos_in_zs_pct + "%)" : "") +
            (st.close_zone.dist_to_zg_pct !== null && st.close_zone.dist_to_zg_pct !== undefined
              ? " · 距ZG " + (st.close_zone.dist_to_zg_pct >= 0 ? "+" : "") +
                st.close_zone.dist_to_zg_pct + "%" : "") : ""));
      }
      if (st.active_xd_zs) {
        var axd = st.active_xd_zs;
        lines.push("  活跃段中枢 [" + p2(axd.zd) + ", " + p2(axd.zg) + "] " +
          (axd.done ? "完成" : "未完成"));
      }
      var sk = st.strokes || { items: [] };
      lines.push("  笔路径" + trunc(sk) + ":");
      (sk.items || []).forEach(function (b) {
        lines.push("    " + (b.dir === "up" ? "↑" : "↓") + p2(b.from) + "->" + p2(b.to) +
          " (" + b.fromDate + "->" + b.toDate + ") " + (b.done ? "完成" : "未完成"));
      });
      var xdsk = st.xd_strokes || { items: [] };
      if ((xdsk.items || []).length) {
        lines.push("  段路径" + trunc(xdsk) + ":");
        (xdsk.items || []).forEach(function (b) {
          lines.push("    " + (b.dir === "up" ? "↑" : "↓") + p2(b.from) + "->" + p2(b.to) +
            " (" + b.fromDate + "->" + b.toDate + ") " + (b.done ? "完成" : "未完成"));
        });
      }
      var evText = function (o) {
        if (!o || !(o.items || []).length) return "无";
        return o.items.map(function (x) {
          var s = (x.date || "—") + " " + x.rule_tag + "@" + p2(x.price);
          if (x.is_done === false) s += " [未完成]";
          if (x.first_seen_ts) {
            s += " [首现 " + String(x.first_seen_ts).slice(0, 16) +
              " · 滞后 " + (x.lag_bars === null || x.lag_bars === undefined ? "?" : x.lag_bars) + "根" +
              " · 距今 " + (x.bars_ago === null || x.bars_ago === undefined ? "?" : x.bars_ago) + "根]";
          }
          if (x.ref_anchor && x.ref_anchor.length) {
            s += " [关联中枢 " + x.ref_anchor.map(function (r) {
              return "[" + p2(r.zd) + ", " + p2(r.zg) + "]";
            }).join("|") + "]";
          }
          if (x.evidence && x.evidence.length) {
            s += " [力度 " + x.evidence.map(function (e) {
              var line = function (o) {
                return o ? (o.end + "[" + o.min + "," + o.max + "]") : "";
              };
              var seg = function (tag, bars, rng, sum, up, down, dif, dea) {
                return tag + "(" +
                  (bars !== null && bars !== undefined ? bars + "根," : "") +
                  (rng !== null && rng !== undefined ? "振幅" + rng + "%," : "") +
                  (sum !== null && sum !== undefined ? "MACD面积" + sum + "," : "") +
                  (up !== null && up !== undefined ? "红柱" + up : "") +
                  (down !== null && down !== undefined ? ",绿柱" + down : "") +
                  (dif ? ",DIF" + line(dif) : "") +
                  (dea ? ",DEA" + line(dea) : "") + ")";
              };
              return "bc=" + e.bc + " " +
                seg("当前段", e.curr_bars, e.curr_range_pct,
                  e.curr_macd_hist_sum, e.curr_macd_hist_up_sum, e.curr_macd_hist_down_sum,
                  e.curr_dif, e.curr_dea) +
                " vs " +
                seg("对比段", e.compare_bars, e.compare_range_pct,
                  e.macd_hist_sum, e.macd_hist_up_sum, e.macd_hist_down_sum,
                  e.dif, e.dea);
            }).join("|") + "]";
          }
          return s;
        }).join("；");
      };
      lines.push("  买卖点" + trunc(st.mmds) + ": " + evText(st.mmds));
      lines.push("  背驰" + trunc(st.bcs) + ": " + evText(st.bcs));
    });

    // 4) 增量事实清单（最后一根相对前一根的状态变更）
    var rd = card.recent_events_diff || {};
    var rdKeys = Object.keys(rd);
    if (rdKeys.length) {
      lines.push("");
      lines.push("【增量变更·最后一根相对前一根】");
      rdKeys.forEach(function (lv) {
        var d = rd[lv];
        if (!d || d.mode !== "replay") return;
        var a = (d.added || []).map(function (x) {
          return (x.rule_tag || "—") + "@" + String(x.anchor_ts || "—").slice(0, 16);
        });
        var r = (d.removed || []).map(function (x) {
          return (x.rule_tag || "—") + "@" + String(x.anchor_ts || "—").slice(0, 16);
        });
        var m = (d.mutated || []).map(function (x) {
          return String(x.from_ts || "—").slice(0, 16) + "->" + String(x.to_ts || "—").slice(0, 16);
        });
        lines.push("  " + (levelLabel(lv) || lv) + ": added=" + (a.join(",") || "无") +
          "；removed=" + (r.join(",") || "无") +
          "；笔端点变更=" + (m.join(",") || "无"));
      });
    }
    return lines.join("\n");
  }

async function copyChanlun() {
  const button=$("copy-chanlun"), symbol=state.symbol;
  if(!button)return;
  button.disabled=true;button.textContent="生成中…";
  try {
    const levels=state.levels.length?state.levels:["weekly","daily","4h","2h","60m","30m"];
    const d=await api("/api/stock/"+encodeURIComponent(symbol)+"?levels="+encodeURIComponent(levels.join(","))+"&factsCard=1");
    if(!d.factsCard)throw new Error("没有可复制的缠论事实卡");
    const text=buildChanlunCopyText(d.factsCard);
    try {await navigator.clipboard.writeText(text);}
    catch(err) {
      const input=document.createElement("textarea");input.value=text;
      input.style.position="fixed";input.style.opacity="0";document.body.appendChild(input);input.select();
      const copied=document.execCommand("copy");input.remove();
      if(!copied) {modal("缠论数据",'<textarea class="copy-text" readonly>'+esc(text)+'</textarea>');return;}
    }
    button.textContent="已复制";
  } catch(e) {modal("复制缠论数据",message(e));}
  finally {button.disabled=false;setTimeout(()=>{if(button.isConnected)button.textContent="复制缠论数据";},1600);}
}
function profileSection(p) {
  if(!p)return "";
  const list=(title,items)=>items?.length?'<div><h3>'+title+'</h3><ul>'+items.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ul></div>':"";
  return '<section class="panel profile-panel"><div class="panel-head"><h2>公司业务</h2><span class="muted">静态资料</span></div>'+
    '<div class="profile-body"><b>'+esc(p.role||"")+'</b><p>'+esc(p.oneLiner||"")+'</p>'+
    '<div class="grid">'+list("催化剂",p.catalysts)+list("风险",p.risks)+'</div>'+
    (p.howToThink?'<p><b>复盘视角</b> · '+esc(p.howToThink)+'</p>':"")+
    (p.peers?.length?'<div class="toolbar">同业 '+p.peers.map(x=>'<button data-peer="'+esc(x)+'">'+esc(x)+'</button>').join("")+'</div>':"")+'</div></section>';
}
const buyLabels={"1buy":"一买","2buy":"二买","l2buy":"类二买","3buy":"三买","l3buy":"类三买"};
const chartPresets={
  quadA:["weekly","daily","2h","30m"],quadB:["weekly","daily","4h","60m"]
};
function chartLevels() {
  if(state.chartPreset==="all")return state.levels;
  return chartPresets[state.chartPreset]||[state.level];
}
function navMatches() {
  return (state.navRows||[]).filter(r=>{
    const hit=(r.clBuyPoints||[]).some(p=>(!state.navBuyLevel||p.level===state.navBuyLevel) &&
      (p.types||[]).includes(state.navBuyType));
    return (!state.navBuyType||hit) &&
      (r.symbol+" "+r.name).toLowerCase().includes(state.navQuery.toLowerCase());
  });
}
function alignBuyChart(symbol) {
  if(!state.navBuyType)return;
  const r=(state.navRows||[]).find(x=>x.symbol===symbol);
  const match=(r?.clBuyPoints||[]).find(p=>(!state.navBuyLevel||p.level===state.navBuyLevel) &&
    (p.types||[]).includes(state.navBuyType));
  if(match) {
    state.level=match.level;
    if(state.chartPreset && !chartLevels().includes(match.level))state.chartPreset=null;
  }
}
function renderNav() {
  const host=$("nav-list");if(!host)return;
  const rows=navMatches();
  host.innerHTML=rows.map(r=>{
    return '<button data-nav-stock="'+esc(r.symbol)+'" class="'+(r.symbol===state.symbol?"selected":"")+'">'+
      '<span>'+esc(r.symbol)+' <small class="muted">'+esc(r.name)+'</small>'+
      '</span><span class="'+tone(r.change)+'">'+pct(r.change)+'</span></button>';
  }).join("")||'<div class="empty">没有符合条件的股票</div>';
  const selected=host.querySelector(".selected");
  if(selected) {
    const rect=selected.getBoundingClientRect(),box=host.getBoundingClientRect();
    if(rect.top<box.top)host.scrollTop-=box.top-rect.top;
    else if(rect.bottom>box.bottom)host.scrollTop+=rect.bottom-box.bottom;
  }
}
async function loadDetail(id, inline=false) {
  const detailRequest=++state.detailRequest;
  const host=inline?$("inline-detail"):$("view");
  if(!host)return;
  if(inline){clearChart();host.innerHTML='<div class="empty">正在加载 K 线…</div>';}
  if(!state.navRows) {
    const d=await overview("stocks");if(id!==state.request)return;
    state.navRows=d.rows;state.levels=d.levels;
  }
  const symbol=state.symbol;
  const matches=navMatches();
  const hasBuyMatch=true;

  const levels=state.levels.length?state.levels:["weekly","daily","4h","2h","60m","30m"];
  const selected=chartLevels().filter(l=>levels.includes(l));
  let d;
  try {
    d=await api("/api/stock/"+encodeURIComponent(symbol)+"?levels="+encodeURIComponent((selected.length?selected:[state.level]).join(",")));
  } catch(error) {
    if(id===state.request && detailRequest===state.detailRequest && host.isConnected)host.innerHTML=message(error);
    return;
  }
  if(id!==state.request || detailRequest!==state.detailRequest || !host.isConnected)return;
  clearChart();state.detail=d;
  const q=d.quote||{}, series=d.series?.[state.level]||{};
  const navHas=matches.some(r=>r.symbol===symbol);
  const last=series.bars?.at(-1);
  const volume=v=>v==null?"—":Number(v).toLocaleString("en-US");
  host.innerHTML=(inline?'<div class="detail-layout inline-chart">':'<div class="detail-layout"><aside class="panel"><div class="panel-head"><h2>股票导航</h2><span class="muted">↑ ↓ 切换</span></div>'+
    '<div class="nav-filters">'+
    (state.navBuyType?'<div class="buy-context"><span>'+esc(levelLabel(state.navBuyLevel))+' · '+esc(buyLabels[state.navBuyType])+'</span><button data-clear-buy>清除</button></div>':"")+
    '<input id="nav-query" placeholder="搜索导航股票" value="'+esc(state.navQuery)+'"><span class="muted">'+matches.length+' 只</span></div>'+
    (!navHas?'<div class="muted toolbar">当前股票不在导航结果中</div>':"")+
    '<div class="stock-nav" id="nav-list"></div></aside>')+'<div class="detail-main"><section class="panel">'+
    '<div class="panel-head"><h1 id="detail-title">'+esc(symbol)+' <small>'+esc(q.name||d.profile?.name||"")+'</small></h1>'+
    '<span id="detail-price"><span class="detail-metric"><small>最新价</small> '+fmt(q.close)+'</span> <span class="detail-metric"><small>涨跌</small> <b class="'+tone(q.chg)+'">'+pct(q.chg)+'</b></span> <span class="detail-metric"><small>RS</small> '+fmt(q.rs,0)+'</span></span></div>'+
    '<div class="toolbar muted">'+esc(displayTime(q.priceAsOf))+' · RS '+esc(q.rsAsOf||"—")+' · '+
      (q.concepts||[]).map(c=>'<button data-select-sector="'+esc(c)+'" data-go-sector="'+esc(c)+'">'+esc(c)+'</button>').join("")+
      '<button id="copy-chanlun">复制缠论数据</button></div>'+
    '<div class="toolbar chart-tools"><div class="tf-picker">'+levels.map(l=>'<button data-chart-level="'+esc(l)+'" class="'+(l===state.level && !state.chartPreset?"active":"")+'">'+esc(levelLabel(l))+'</button>').join("")+'</div>'+
    '<select id="chart-preset" aria-label="多周期"><option value="">多周期</option>'+
    Object.entries({"quadA":"周 / 日 / 2h / 30m","quadB":"周 / 日 / 4h / 60m","all":"全部周期"}).map(([k,v])=>'<option value="'+k+'" '+(state.chartPreset===k?"selected":"")+'">'+v+'</option>').join("")+'</select>'+
    ["ladder","chanlun"].map((l,i)=>'<label class="switch"><input type="checkbox" data-layer="'+l+'" '+(state.layers.includes(l)?"checked":"")+'>'+["蓝黄梯 / CD","缠论"][i]+'</label>').join("")+
    '</div>'+
    (!state.chartPreset && last?'<div class="stats chart-facts"><span>开 '+fmt(last.o)+'</span><span>高 '+fmt(last.h)+'</span><span>低 '+fmt(last.l)+'</span><span>收 '+fmt(last.c)+'</span><span>量 '+volume(last.v)+'</span></div>':"")+
    (!hasBuyMatch?'<div class="empty">没有符合所选买点的股票，请调整筛选。</div>':
      '<div class="chart-grid '+(state.chartPreset?"multi":"")+'">'+(selected.length?selected:[state.level]).map(l=>{
        const sd=d.series?.[l]||{};
        return '<section class="chart-panel"><div class="chart-caption"><b>'+esc(levelLabel(l))+'</b><span class="muted">'+esc(sd.asOf?displayTime(sd.asOf):sd.reason||"无数据")+'</span></div>'+
          '<div class="chart-host" data-chart-host="'+esc(l)+'"></div></section>';
      }).join("")+'</div>')+'</section>'+profileSection(d.profile)+'</div></div>';
  if($("nav-query"))$("nav-query").oninput=e=>{state.navQuery=e.target.value;renderNav();};
  $("chart-preset").onchange=e=>{state.chartPreset=e.target.value||null;refreshDetail();};
  if($("copy-chanlun"))$("copy-chanlun").onclick=copyChanlun;
  document.querySelectorAll("[data-layer]").forEach(el=>el.onchange=()=>{
    const set=new Set(state.layers);el.checked?set.add(el.dataset.layer):set.delete(el.dataset.layer);
    state.layers=[...set];activeCharts.forEach(({handle,series})=>handle?.setLayers(chartLayers(series)));
  });
  renderNav();
  if(hasBuyMatch) {
    const link=window.LadderChart.createLink();
    document.querySelectorAll("[data-chart-host]").forEach(host=>{
      const level=host.dataset.chartHost, sd=d.series?.[level]||{};
      const handle=window.LadderChart.render(host,{bars:sd.bars||[],level,link,layers:chartLayers(sd),
        fitPrice:true,showVolume:true,fitViewport:!state.chartPreset,minHeight:state.chartPreset?190:250,
        maxHeight:state.chartPreset?350:1000,heightRatio:state.chartPreset ? .35 : .65});
      activeCharts.push({handle,series:sd});
    });
  }
}
function refreshDetail() {
  if(state.page==="stocks")loadDetail(state.request,true);
  else loadPage();
}
function chartLayers(series) {
  return (window.LadderChart?.listIndicators()||[]).filter(x=>state.layers.includes(x.id)).flatMap(x=>x.build(series));
}
function stepStock(dir) {
  const rows=navMatches();
  const i=rows.findIndex(r=>r.symbol===state.symbol),next=rows[i+dir];
  if(i>=0 && next) {
    if(state.page==="stocks") {
      selectInlineStock(next.symbol);
      document.querySelector(".stock-results tr.selected")?.scrollIntoView({block:"nearest"});
    } else go("stock",next.symbol);
  }
}
async function opendStatus() {
  try {
    const d=await api("/api/opend"); $("opend-switch").checked=d.running;
    $("opend-switch").disabled=false; polling=!!d.running;
  } catch(e) {$("opend-switch").disabled=true;$("opend-switch").title=e.message;}
}
$("opend-switch").onchange=async e=>{
  const el=e.target, desired=el.checked;el.disabled=true;
  try {
    const d=await api("/api/fetch",{source:"opend",action:desired?"start":"stop"});
    el.checked=d.running; polling=!!d.running;
  } catch(err){el.checked=!desired;modal("OpenD",message(err));}
  finally {el.disabled=false;}
};
let searchRows=[], polling=false;
async function loadSearch() {
  try {searchRows=(await overview("stocks")).rows;}
  catch(e){$("global-search").title=e.message;}
}
$("global-search").oninput=e=>{
  const q=e.target.value.trim().toLowerCase(), box=$("search-results");
  if(!q){box.hidden=true;return;}
  const rows=searchRows.filter(r=>(r.symbol+" "+r.name).toLowerCase().includes(q)).slice(0,20);
  box.innerHTML=rows.map(r=>'<div class="search-result"><button data-global-open="'+esc(r.symbol)+'">'+esc(r.symbol)+' · '+esc(r.name)+'</button></div>').join("")||'<div class="empty">无匹配</div>';
  box.hidden=false;
};
document.addEventListener("click",e=>{if(!e.target.closest(".search-wrap"))$("search-results").hidden=true;});
async function showLedger() {
  modal("账本",'<div class="empty">正在加载…</div>');
  try {
    const d=await overview("ledger");
    const rows=(d.ledger||[]).map(r=>'<tr><td>'+esc(r.symbol)+'</td><td>'+esc(r.level)+'</td><td>'+esc(r.openDate||r.date||"—")+'</td><td>'+esc(r.price??r.openPrice??"—")+'</td><td>'+esc(r.reason||r.closeReasonText||"—")+'</td></tr>');
    modalContent("账本",'<p class="muted">持仓 '+d.positions.length+' · 已完成记录 '+d.ledger.length+'</p>'+
      table(["股票","周期","日期","价格","说明"],rows));
  }catch(e){modalContent("账本",message(e));}
}
$("ledger-button").onclick=showLedger;
$("settings-button").onclick=async()=>{
  modal("设置",'<div class="empty">正在加载…</div>');
  try {
    const d=await api("/api/settings");
    modalContent("设置",'<h3>OpenD 周期</h3>'+
      '<label>周期名称，用逗号分隔 <input id="opend-periods" value="'+esc((d.opend?.periods||[]).join(","))+'"></label>'+
      '<button data-action="save-opend">保存周期</button><hr><h3>通知</h3>'+
      '<label class="switch"><input id="alerts-enabled" type="checkbox" '+(d.alerts?.enabled?"checked":"")+'> 告警总开关</label>'+
      '<p class="muted">通知凭据'+(d.notify?.tokenConfigured?"已配置":"未配置")+'</p>'+
      '<label>新 Token <input id="notify-token" type="password" autocomplete="new-password" placeholder="留空保持原值"></label>'+
      '<label>频道 ID <input id="notify-channel" value="'+esc(d.notify?.channelId||"")+'"></label>'+
      '<button data-action="save-notify">保存通知设置</button><p id="settings-result" class="muted"></p>');
    $("alerts-enabled").onchange=async e=>{
      const el=e.target, desired=el.checked;el.disabled=true;
      try {const r=await api("/api/alerts",{enabled:desired});el.checked=r.enabled;}
      catch(err){el.checked=!desired;$("settings-result").textContent=err.message;}
      finally{el.disabled=false;}
    };
  }catch(e){modalContent("设置",message(e));}
};
// 拉取、外部同步与扫描共用任务状态；关闭弹窗不会中断任务。
const tasks=new Map();
let shownTask=null;
const taskNames={fetch:"拉取行情",external:"同步外部数据",run:"执行扫描",local_metrics:"补算本地指标"};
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
  modal("任务进度",'<div id="task-tabs" class="toolbar">'+[...tasks.keys()].map(k=>
    '<button data-show-task="'+k+'" class="'+(k===kind?"active":"")+'">'+taskNames[k]+'</button>').join("")+
    '</div><p id="task-meta" role="status"></p><progress id="task-progress" hidden></progress><pre id="task-log" class="tool-output"></pre>');
  updateTaskUI();
}
async function startTask(kind) {
  if(tasks.get(kind)?.status==="running")return;
  if(kind==="run" && !confirm("执行扫描会使用本地数据计算，并按现有规则写入账本。继续？"))return;
  const t={status:"running",log:[]};tasks.set(kind,t);
  showTask(kind);
  try {
    if(kind==="run") {
      const r=await api("/api/run",{write:true,level:"all"});
      t.log=[r.log||"无日志"];t.summary="耗时 "+r.elapsed+" 秒";
      t.status=r.ok===false?"failed":"done";
    } else {
      const r=kind==="local_metrics"?await api("/api/fetch",{source:"local_metrics"}):await api("/api/"+kind,{});
      t.jobId=r.jobId;
      if(!t.jobId)throw new Error("服务未返回任务编号");
      while(t.status==="running") {
        const job=await api("/api/job/"+encodeURIComponent(t.jobId));
        t.status=job.status;t.summary=job.summary;t.log=job.log||[];t.progress=job.progress;
        updateTaskUI();
        if(t.status==="running")await new Promise(r=>setTimeout(r,1500));
      }
    }
    if(t.status==="done" && !$("dialog").open)loadPage(true);
  } catch(e) {t.status="failed";t.summary=e.message;t.log.push(e.message);}
  finally {updateTaskUI();}
}
document.querySelectorAll("[data-start-task]").forEach(b=>b.onclick=()=>startTask(b.dataset.startTask));
$("task-status").onclick=()=>showTask([...tasks.keys()].at(-1));
$("tools-button").onclick=()=>{
  modal("数据工具",'<div class="toolbar"><button data-start-task="fetch">拉取行情</button>'+
    '<button data-start-task="external">同步外部数据</button><button data-start-task="local_metrics">补算本地指标</button>'+
    '<button data-start-task="run">执行扫描</button>'+
    '<button data-tool="log">查看日志</button></div><pre id="tool-output" class="tool-output">选择操作后显示结果。</pre>');
  updateTaskUI();
};
async function runTool(tool) {
  const out=$("tool-output");if(!out)return;
  try {
    out.textContent="正在执行…";
    let d=tool==="log"?await api("/api/log"):await api("/api/"+tool,{});
    while(d.jobId && ["running","pending","queued"].includes(d.status||"running")) {
      await new Promise(r=>setTimeout(r,1200));
      d=await api("/api/job/"+encodeURIComponent(d.jobId));
      out.textContent=JSON.stringify(d,null,2);
    }
    out.textContent=tool==="log"?(d.lines||[]).join("\n"):JSON.stringify(d,null,2);
  }catch(e){out.textContent=e.message;}
}
document.addEventListener("click",async e=>{
  const el=e.target.closest("button");
  if(!el) {
    const stock=e.target.closest("[data-stock-row]");
    if(stock){selectInlineStock(stock.dataset.stockRow);return;}
    const row=e.target.closest("[data-sector]");
    if(row)selectSector(row.dataset.sector);
    return;
  }
  const d=el.dataset, action=d.action;
  try {
    if(d.buyOpen) {
      selectInlineStock(d.buySymbol,d.buyLevel);return;
    }
    if(d.clearBuy!=null) {
      state.navBuyType="";state.navBuyLevel="";loadPage();return;
    }
    if(d.open){
      if(state.page==="stocks") selectInlineStock(d.open);
      else {state.navRows=undefined;openStock(d.open);}
      return;
    }
    if(d.globalOpen){$("search-results").hidden=true;$("global-search").value="";state.navRows=undefined;openStock(d.globalOpen);return;}
    if(d.navStock){alignBuyChart(d.navStock);go("stock",d.navStock);return;}
    if(d.chartPreset){state.chartPreset=state.chartPreset===d.chartPreset?null:d.chartPreset;refreshDetail();return;}
    if(d.chartLevel){state.level=d.chartLevel;state.chartPreset=null;refreshDetail();return;}
    if(d.peer){state.navRows=undefined;openStock(d.peer);return;}
    if(d.goSector){state.sector=d.goSector;state.sectorSub=null;go("sectors");return;}
    if(d.selectSector){selectSector(d.selectSector);return;}
    if(d.sectorSort){
      state.sectorDesc=state.sectorSort===d.sectorSort?!state.sectorDesc:true;
      state.sectorSort=d.sectorSort;renderSectors();return;
    }
    if(d.memberStock){
      const rows=el.closest(".sector-member-list")?._rows;
      if(rows)openStock(d.memberStock,rows);return;
    }
    if(d.stockSort){
      state.stockDesc=state.stockSort===d.stockSort?!state.stockDesc:true;
      state.stockSort=d.stockSort;renderStockTable();state.navRows=sortedRows();return;
    }
    if(d.showTask){showTask(d.showTask);return;}
    if(d.startTask){await startTask(d.startTask);return;}
    if(d.tool){await runTool(d.tool);return;}
    if(d.removeCondition!=null){
      const [sectionId,i]=d.removeCondition.split(":");conditionArray(sectionId).splice(Number(i),1);renderConditions();return;
    }
    if(d.addCondition!=null){conditionArray(d.addCondition).push({});renderConditions();return;}
    if(d.removeGroup!=null){draft.groups.splice(Number(d.removeGroup),1);renderConditions();return;}
    if(action==="retry"){loadPage(!!$("view").querySelector(".panel"));return;}
    if(action==="close-dialog"){$("dialog").close();return;}
    if(action==="reverse-sector-sort"){state.sectorDesc=!state.sectorDesc;renderSectors();return;}
    if(action==="filters"){openFilters();return;}
    if(action==="columns"){openColumns();return;}
    if(action==="add-group"){draft.groups.push({match:"all",enabled:true,conditions:[]});renderConditions();return;}
    if(action==="apply-filter"){
      draft.groups=draft.groups.filter(g=>(g.conditions||[]).length);
      state.expression=draft.required.conditions.length||draft.groups.length?draft:null;
      state.filterLevel=$("draft-level").value;
      $("dialog").close();loadPage(true);return;
    }
    if(action==="clear-filter"){state.expression=null;if($("dialog").open)$("dialog").close();loadPage(true);return;}
    if(action==="apply-columns"){
      state.columns=[...columnDraft];
      $("dialog").close();loadPage();return;
    }
    if(action==="manage-sectors"){
      modal("维护板块",'<label>板块名称 <input id="new-sector"></label><button data-action="new-sector">新建</button>'+
        '<hr><label>板块 <select id="manage-concept">'+(state.sectorData?.rows||[]).map(r=>'<option>'+esc(r.name)+'</option>').join("")+'</select></label>'+
        '<label>子类 <input id="manage-sub"></label><label>代码 <input id="manage-symbol"></label>'+
        '<button data-action="add-member">添加成员</button><button data-action="remove-member">移除成员</button><p id="manage-result"></p>');return;
    }
    if(["new-sector","add-member","remove-member"].includes(action)){
      const body=action==="new-sector"?{action:"addconcept",concept:$("new-sector").value.trim()}:
        {action:action==="add-member"?"add":"remove",concept:$("manage-concept").value,sub:$("manage-sub").value.trim(),symbol:$("manage-symbol").value.trim().toUpperCase()};
      if(action==="remove-member" && !confirm("移除此成员？"))return;
      await api("/api/concepts",body);$("manage-result").textContent="已保存";
      const result=await overview("sectors");state.sectorData=result;
      if(state.page==="sectors")renderSectors();return;
    }
    if(action==="save-notify"){
      const token=$("notify-token").value.trim(), channelId=$("notify-channel").value.trim();
      const payload={};if(token)payload.token=token;if(channelId)payload.channelId=channelId;
      await api("/api/settings",{section:"notify",payload});
      $("notify-token").value="";$("settings-result").textContent="已保存";return;
    }
    if(action==="save-opend"){
      await api("/api/settings",{section:"opend",payload:{periods:$("opend-periods").value.split(",").map(x=>x.trim()).filter(Boolean)}});
      $("dialog").close();return;
    }
  }catch(err){modal("操作失败",message(err));}
});
document.addEventListener("keydown",e=>{
  if(!["stock","stocks"].includes(state.page) || $("dialog").open || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey ||
     e.target.closest("input,textarea,select,[contenteditable=true]"))return;
  if(e.key==="ArrowUp" || e.key==="ArrowDown") {
    e.preventDefault();
    if(!e.repeat)stepStock(e.key==="ArrowUp"?-1:1);
  }
});
window.addEventListener("hashchange",route);
new ResizeObserver(()=>document.documentElement.style.setProperty("--topbar-height",
  document.querySelector(".topbar").getBoundingClientRect().height+"px")).observe(document.querySelector(".topbar"));
route();
opendStatus();
loadSearch();

// 只刷新已启用轮询的显示数据，不启动抓取，不打断正在编辑的对话框。
setInterval(()=>{
  if(polling && !$("dialog").open && document.visibilityState==="visible") loadPage(true);
},60000);
