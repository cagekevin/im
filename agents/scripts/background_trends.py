"""大盘背景 · 趋势看板（Canvas，数据从原始 JSON 现算注入，无硬编码）。

数据全部来自 background.py 同源的原始 JSON。本脚本只做"时序数值 → DATA → Canvas 折线"
的机械映射，不含 AI 判断。判断层由 --analysis 传入，Fact Drawer 内嵌 background.txt 全文。
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _boot_agents
import background as bg
import l1_out

EXT = bg.EXT


def series_from_dir(dirpath, keyfn, maxn=None):
    out = []
    files = sorted(f for f in glob.glob(os.path.join(dirpath, '*.json')) if '.meta.' not in f)
    if maxn:
        files = files[-maxn:]
    for f in files:
        d = bg._load(f)
        if not d:
            continue
        date = d.get('date') or os.path.basename(f)[:-5]
        v = keyfn(d)
        if v is not None:
            out.append({'date': date, 'v': v})
    return out


def cum_series(daily, names):
    """对 daily=[(date,{name:net})] 的全部 name 算 20 天累计净贡献曲线，按末值降序。
    不取、不筛：全部簇都进数据，折线/排序/大数字统一用 20 天累计净贡献一个口径。"""
    out = []
    for n in names:
        cum = 0; vals = []
        for d, st in daily:
            cum += st.get(n, 0); vals.append(cum)
        out.append({'name': n, 'vals': vals, 'total': vals[-1] if vals else 0})
    out.sort(key=lambda x: -x['total'])
    return out


def build_data():
    data = {}
    # 环境（压缩到最少，只留 exposure 一条主线）
    mh_dir = l1_out.market_health_dir()
    data['exposure'] = series_from_dir(mh_dir, lambda d: d.get('exposure_score'), 128)

    days = bg._contribs()
    data['dates'] = [d for d, _ in days]
    # 大盘宽度：每日涨4%家数 / 跌4%家数 / 净贡献（从贡献明细全市场加总）
    up4, dn4, net = [], [], []
    for d, st in days:
        u = sum(v[0] for v in st.values())
        n = sum(v[1] for v in st.values())
        up4.append({'date': d, 'v': u})
        dn4.append({'date': d, 'v': n})
        net.append({'date': d, 'v': u - n})
    data['up4'] = up4
    data['dn4'] = dn4
    data['netDaily'] = net

    members_doc = bg._load(bg.MEMBERS_PATH)
    members = members_doc.get('members', {}) if members_doc else {}
    terms = bg._load_terms()
    micro_zh = bg._load(bg.MICRO_ZH_PATH) or {}

    def zh(name, kind):
        return bg._zh(name, terms, kind, micro_zh)

    # 层级映射：micro→tag→category（严格一对一，已核实）
    micro2tag, tag2cat = {}, {}
    for sym, ms in members.items():
        for x in ms:
            micro2tag[x['name']] = x['tag']
            tag2cat[x['tag']] = x['category']

    # ===== 板块主体：theme 三层全部簇，按 20 天累计排序（不取不筛），带层级归属 =====
    for level, kind, key in [('category', 'category', 'major'),
                             ('tag', 'tag', 'tag'),
                             ('name', 'micro', 'micro')]:
        daily = bg._theme_daily_stats(members, level)
        segs = bg._segments(daily)
        nets = {n: [bg._seg_net(seg, n, 'theme') for _, _, seg in segs]
                for n in set().union(*(set(st) for _, st in daily)) if daily}
        allpos = {n for n, vals in nets.items() if all(bg.is_persistent(v) for v in vals)}
        # 候选：全部簇（不再只取全正）
        cand = set(nets)
        curve = cum_series(daily, cand)
        seg_map = {c['name']: nets.get(c['name'], [[], [], []]) for c in curve}
        for c in curve:
            c['label'] = zh(c['name'], kind)
            vals = seg_map[c['name']]
            c['n3'], c['n10'], c['n20'] = sum(vals[0]), sum(vals[1]), sum(vals[2])
            a, b, cc = c['n3'], c['n10'], c['n20']
            c['state'] = '三段持续' if c['name'] in allpos else ('W1正中期弱' if a > 0 and (b <= 0 or cc <= 0) else ('脉冲/退潮' if a <= 0 else '中期改善'))
            c['allpos'] = c['name'] in allpos
            # 层级归属：tag 带 category，micro 带 tag + category
            if level == 'tag':
                c['category'] = tag2cat.get(c['name'], '')
                c['catLabel'] = zh(c['category'], 'category')
            elif level == 'name':
                c['tag'] = micro2tag.get(c['name'], '')
                c['tagLabel'] = zh(c['tag'], 'tag')
                c['category'] = tag2cat.get(c['tag'], '')
                c['catLabel'] = zh(c['category'], 'category')
        for c in curve:
            c['members'] = sum(1 for v in members.values() if any(x[level] == c['name'] for x in v))
        data[key] = {'allpos_count': len(allpos), 'curves': curve, 'total': len(cand)}

    # ===== IBD 行业组：逐日净贡献趋势（取贡献最大的组）=====
    # days = [(date, {group:[up,down]})]
    grp_daily = []
    for d, st in days:
        grp_daily.append((d, {g: v[0] - v[1] for g, v in st.items()}))
    # 按 20 天累计净贡献排序取前 12
    totals = defaultdict(int)
    for d, st in grp_daily:
        for g, v in st.items():
            totals[g] += v
    all_groups = sorted(totals, key=lambda g: -totals[g])  # 全部 IBD 组，不取不筛
    gcurve = []
    for g in all_groups:
        cum = 0; vals = []
        for d, st in grp_daily:
            cum += st.get(g, 0); vals.append(cum)
        gcurve.append({'name': zh(g, 'group'), 'vals': vals, 'total': totals[g]})
    data['ibdGroups'] = gcurve

    # ===== 连正热度表：板块连正天数（非「持续」） =====
    board = bg._board(days)
    data['board'] = [{'name': zh(g, 'group'), 'days': n, 'status': st} for g, n, st in board]

    # ===== 组方向：真强组 + 升幅榜 =====
    groups = bg._load(os.path.join(EXT, 'groups.json'))
    data['strongGroups'] = []
    data['movers'] = []
    if groups:
        for x in bg._strong_groups(groups):
            data['strongGroups'].append({'name': zh(x.get('industry_group'), 'group'),
                                          'rs': x.get('avg_rs_rating'), 'n': x.get('num_stocks'),
                                          'w1': x.get('rank_change_1w'), 'm1': x.get('rank_change_1m'),
                                          'm3': x.get('rank_change_3m'), 'm6': x.get('rank_change_6m')})
        for x in groups.get('payload', {}).get('movers', {}).get('gainers', []):
            data['movers'].append({'name': zh(x.get('industry_group'), 'group'),
                                    'chg': x.get('rank_change_1m'), 'rs': x.get('avg_rs_rating'),
                                    'n': x.get('num_stocks'), 'rs80': x.get('pct_rs_above_80')})

    # ===== RRG 象限分布（含关键对比，从原始数字现算）=====
    rrg = bg._load(os.path.join(EXT, 'rrg.json'))
    data['rrg'] = {}
    if rrg:
        rows = rrg.get('payload', {}).get('groups', {}).get('groups', [])
        q = defaultdict(int)
        for x in rows:
            q[x.get('quadrant')] += 1
        data['rrg'] = {zh(k, 'rrg_quadrant'): v for k, v in q.items()}
        # 关键对比（事实，从象限直接加总）
        lead = q.get('Leading', 0); weak = q.get('Weakening', 0)
        improve = q.get('Improving', 0); lag = q.get('Lagging', 0)
        data['rrgStats'] = {
            'total': len(rows),
            'strong': lead + weak,      # 强侧：x≥100
            'weakside': improve + lag,  # 弱侧：x<100
            'accel': lead,              # 加速：y≥100 且强
            'decel': weak,              # 减速：强但 y<100
            'leading': lead, 'weakening': weak, 'improving': improve, 'lagging': lag,
        }

    return data


CSS = r"""
:root{--bg:#0b0e14;--panel:#121722;--panel2:#181f2e;--line:#263044;--lineSoft:#1d2536;
--text:#e6ebf5;--muted:#8d99b2;--dim:#64708a;--accent:#4f9cf9;--green:#34d399;--red:#fb7185;--gold:#fbbf24}
*{box-sizing:border-box}
html,body{margin:0;padding:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif;line-height:1.55}
.wrap{max-width:1360px;margin:0 auto;padding:20px 20px 60px}
h1{font-size:clamp(19px,2.4vw,26px);margin:0 0 4px}
.sub{color:var(--muted);font-size:13px}
.topbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:12px;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:14px}
.pills{display:flex;gap:8px;flex-wrap:wrap}
.pill{padding:4px 10px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid transparent}
.pill.f{background:rgba(79,156,249,.14);color:#93c5fd;border-color:rgba(79,156,249,.35)}
.pill.j{background:rgba(251,191,36,.14);color:#fde68a;border-color:rgba(251,191,36,.38)}
.nav{position:sticky;top:0;z-index:30;background:rgba(11,14,20,.9);backdrop-filter:blur(10px);border-bottom:1px solid var(--lineSoft);margin:0 -20px 18px;padding:8px 20px;display:flex;gap:6px;overflow-x:auto}
.nav a{color:var(--muted);font-size:12.5px;font-weight:500;padding:6px 11px;border-radius:8px;white-space:nowrap}
.nav a:hover{background:var(--panel2);color:var(--text)}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:16px}
.panel.judge{background:#1d160c;border-color:#6b4717}
.panel h2{font-size:15px;margin:0 0 12px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.tag{font-size:11px;padding:2px 8px;border-radius:6px;font-weight:600}
.tag.f{background:rgba(79,156,249,.14);color:#93c5fd}
.tag.j{background:rgba(251,191,36,.14);color:#fde68a}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:14px}
.chart{background:#0e131c;border:1px solid var(--lineSoft);border-radius:8px;padding:12px}
.chart h3{font-size:13px;margin:0 0 2px;color:var(--gold);font-weight:600}
.chart .cs{font-size:11px;color:var(--dim);margin-bottom:8px}
canvas{width:100%;height:auto;display:block;border-radius:6px}
.lg{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px;font-size:11px;color:var(--muted)}
.lg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px}
.src{color:var(--dim);font-size:10.5px;margin-top:8px;border-top:1px dashed var(--line);padding-top:6px}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:14px}
.kpi .k{background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.kpi .k .n{font-size:22px;font-weight:700}.kpi .k .l{font-size:11px;color:var(--muted)}
.jcard{background:#241a0c;border:1px solid #5a3f16;border-radius:8px;padding:12px 14px;margin-bottom:10px}
.jcard h3{font-size:13.5px;color:#fde68a;margin:0 0 6px}
.jcard p{font-size:12.5px;margin:4px 0}
details{background:var(--panel2);border:1px solid var(--lineSoft);border-radius:8px;padding:10px 14px;margin-bottom:10px}
summary{cursor:pointer;font-weight:600;font-size:13px}
pre.raw{white-space:pre-wrap;word-break:break-word;font:11.5px/1.5 ui-monospace,Menlo,monospace;color:#cbd5e1;max-height:420px;overflow:auto;margin-top:10px}
.tip{position:fixed;display:none;pointer-events:none;background:#1e293b;border:1px solid #334155;border-radius:6px;padding:6px 9px;font-size:11.5px;color:#e2e8f0;z-index:100;box-shadow:0 4px 16px rgba(0,0,0,.5)}
.note{background:rgba(79,156,249,.08);border:1px solid rgba(79,156,249,.25);border-radius:8px;padding:10px 14px;font-size:12.5px;color:#cbd5e1;margin-bottom:14px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px}
.scard{background:#0e131c;border:1px solid var(--lineSoft);border-radius:8px;padding:9px 11px}
.sc-h{font-size:11.5px;color:#cbd5e1;height:30px;line-height:1.3;overflow:hidden}
.sc-n{font-size:20px;font-weight:700;margin:2px 0}
.scard canvas{width:100%;height:66px}
.sc-m{font-size:10px;color:var(--dim);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cmp{display:flex;align-items:center;gap:10px;margin:7px 0;font-size:12px}
.cmp-l{width:170px;color:#cbd5e1;text-align:right;flex:none}
.cmp-bar{flex:1;height:16px;background:#1e2738;border-radius:8px;overflow:hidden}
.cmp-fill{height:100%;border-radius:8px;opacity:.9}
.cmp-v{width:56px;color:#e6ebf5;font-weight:600;font-variant-numeric:tabular-nums}
.badge{font-size:9px;padding:1px 5px;border-radius:4px;font-weight:600;vertical-align:middle}
.badge.ok{background:rgba(52,211,153,.16);color:#6ee7b7}
.badge.no{background:rgba(148,163,184,.14);color:#94a3b8}
.tree-cat{margin:8px 0 8px 0;padding-left:10px;border-left:2px solid #2b4f78}
.tree-tag{margin:6px 0 6px 14px;padding-left:10px;border-left:2px solid #5a3f16}
.tree-cat>summary{color:#93c5fd;font-size:12.5px}
.tree-tag>summary{color:#fcd34d;font-size:12px}
"""

JS = r"""
function prep(canvas,cssH){
  const dpr=window.devicePixelRatio||1,rect=canvas.getBoundingClientRect();
  const w=Math.max(320,rect.width||600),h=cssH;
  canvas.width=w*dpr;canvas.height=h*dpr;
  const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);
  return {ctx,w,h};
}
function showTip(e,html){const t=document.getElementById('tip');t.innerHTML=html;t.style.display='block';t.style.left=Math.min(window.innerWidth-190,e.clientX+12)+'px';t.style.top=Math.min(window.innerHeight-100,e.clientY+12)+'px';}
function hideTip(){document.getElementById('tip').style.display='none';}
function drawTrend(canvasId,series,opts){
  opts=opts||{};const canvas=document.getElementById(canvasId);if(!canvas)return;
  const {ctx,w,h}=prep(canvas,opts.height||240);ctx.clearRect(0,0,w,h);
  const padL=opts.padL||44,padR=opts.padR||16,padT=opts.padT||14,padB=opts.padB||26;
  const pw=w-padL-padR,ph=h-padT-padB;
  let all=[];series.forEach(s=>{const vals=s.pts?s.pts.map(p=>p.v):s.vals;all=all.concat(vals.filter(v=>v!==null&&v!==undefined));});
  if(!all.length)return;
  let lo=Math.min(...all),hi=Math.max(...all);
  if(opts.zero){lo=Math.min(lo,0);hi=Math.max(hi,0);}
  if(lo===hi){lo-=1;hi+=1;}
  const pad=(hi-lo)*0.08;lo-=pad;hi+=pad;
  const N=Math.max(...series.map(s=>(s.pts||s.vals||[]).length));
  const X=i=>padL+(i/(N-1||1))*pw,Y=v=>padT+ph*(hi-v)/(hi-lo);
  ctx.strokeStyle='#263044';ctx.lineWidth=1;ctx.font='10.5px sans-serif';ctx.fillStyle='#64708a';ctx.textAlign='right';
  for(let g=0;g<=4;g++){const v=lo+(hi-lo)*g/4,y=Y(v);ctx.beginPath();ctx.moveTo(padL,y);ctx.lineTo(w-padR,y);ctx.stroke();ctx.fillText(v.toFixed(opts.dec||0),padL-6,y+3);}
  if(lo<0&&hi>0){ctx.strokeStyle='#475569';ctx.setLineDash([4,3]);ctx.beginPath();ctx.moveTo(padL,Y(0));ctx.lineTo(w-padR,Y(0));ctx.stroke();ctx.setLineDash([]);}
  const dates=series[0].pts?series[0].pts.map(p=>p.date):(series[0].dates||[]);
  if(dates.length){ctx.fillStyle='#64708a';ctx.textAlign='center';const step=Math.max(1,Math.ceil(dates.length/6));
    for(let i=0;i<dates.length;i+=step){ctx.fillText(String(dates[i]).slice(5),X(i),h-8);}}
  series.forEach(s=>{
    const vals=s.pts?s.pts.map(p=>p.v):s.vals;
    ctx.strokeStyle=s.color||'#4f9cf9';ctx.lineWidth=2;ctx.lineJoin='round';ctx.beginPath();
    let started=false;
    vals.forEach((v,i)=>{if(v===null||v===undefined){started=false;return;}const x=X(i),y=Y(v);if(!started){ctx.moveTo(x,y);started=true;}else ctx.lineTo(x,y);});
    ctx.stroke();
    s._pts=vals.map((v,i)=>({x:X(i),y:Y(v),v,date:dates[i]}));
  });
  canvas._series=series;canvas._N=N;canvas._padL=padL;canvas._pw=pw;
}
// 饼图：RRG 象限分布
function drawDonut(canvasId, parts, colors){
  const canvas=document.getElementById(canvasId);if(!canvas)return;
  const dpr=window.devicePixelRatio||1,rect=canvas.getBoundingClientRect();
  const w=Math.max(260,rect.width||320),h=200;
  canvas.width=w*dpr;canvas.height=h*dpr;
  const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
  const cx=w*0.32,cy=h*0.5,r=72,total=parts.reduce((a,b)=>a+b.v,0)||1;
  let start=-Math.PI/2;
  parts.forEach((p,i)=>{
    const sweep=2*Math.PI*p.v/total,end=start+sweep;
    ctx.beginPath();ctx.moveTo(cx,cy);ctx.arc(cx,cy,r,start,end);ctx.closePath();
    ctx.fillStyle=colors[i];ctx.globalAlpha=0.85;ctx.fill();ctx.globalAlpha=1;
    start=end;
  });
  ctx.beginPath();ctx.arc(cx,cy,40,0,7);ctx.fillStyle='#0e131c';ctx.fill();
  ctx.fillStyle='#e6ebf5';ctx.font='bold 20px sans-serif';ctx.textAlign='center';ctx.fillText(total,cx,cy+7);
  // 图例
  let ly=28;
  parts.forEach((p,i)=>{
    ctx.fillStyle=colors[i];ctx.fillRect(w*0.58,ly-9,10,10);
    ctx.fillStyle='#cbd5e1';ctx.font='11.5px sans-serif';ctx.textAlign='left';
    ctx.fillText(p.name+'  '+p.v+'  ('+Math.round(100*p.v/total)+'%)',w*0.58+15,ly);
    ly+=26;
  });
}
// 小倍数卡片：单条迷你折线 + 大数字，一眼看出趋势和强度
function drawSpark(canvasId, vals, color){
  const canvas=document.getElementById(canvasId);if(!canvas)return;
  const {ctx,w,h}=prep(canvas,66);ctx.clearRect(0,0,w,h);
  const pad=4,lo=Math.min(...vals,0),hi=Math.max(...vals,0);
  const range=(hi-lo)||1;
  const X=i=>pad+(w-2*pad)*(i/(vals.length-1||1));
  const Y=v=>h-pad-(h-2*pad)*(v-lo)/range;
  if(lo<0&&hi>0){ctx.strokeStyle='#334155';ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(pad,Y(0));ctx.lineTo(w-pad,Y(0));ctx.stroke();ctx.setLineDash([]);}
  ctx.fillStyle=color+'22';ctx.beginPath();ctx.moveTo(X(0),h-pad);
  vals.forEach((v,i)=>ctx.lineTo(X(i),Y(v)));
  ctx.lineTo(X(vals.length-1),h-pad);ctx.closePath();ctx.fill();
  ctx.strokeStyle=color;ctx.lineWidth=2;ctx.beginPath();
  vals.forEach((v,i)=>i?ctx.lineTo(X(i),Y(v)):ctx.moveTo(X(i),Y(v)));
  ctx.stroke();
  ctx.fillStyle=color;ctx.beginPath();ctx.arc(X(vals.length-1),Y(vals[vals.length-1]),3,0,7);ctx.fill();
}
function bindHover(){
  document.querySelectorAll('canvas.trend').forEach(cv=>{
    cv.onmousemove=e=>{const r=cv.getBoundingClientRect(),x=e.clientX-r.left;
      if(!cv._N)return;const i=Math.round((x-cv._padL)/cv._pw*(cv._N-1));
      let html='',ok=false;
      (cv._series||[]).forEach(s=>{const p=s._pts&&s._pts[i];if(p&&p.v!==null&&p.v!==undefined){html+='<div><i style="display:inline-block;width:8px;height:8px;background:'+s.color+';border-radius:2px;margin-right:5px"></i>'+s.name+' <b>'+p.v+'</b>'+(p.date?' <span style="color:#64708a">'+p.date+'</span>':'')+'</div>';ok=true;}});
      if(ok)showTip(e,html);else hideTip();
    };
    cv.onmouseleave=hideTip;
  });
}
const PAL=['#4f9cf9','#34d399','#fb7185','#a78bfa','#fbbf24','#22d3ee','#f472b6','#60a5fa','#4ade80','#fb923c','#c084fc','#2dd4bf'];
function renderAll(){
  const D=DATA;
  // 大盘：宽度涨跌家数（两条线）+ 净贡献 + Exposure
  drawTrend('cvWidth',[{name:'涨4%家数',color:'#34d399',pts:D.up4},{name:'跌4%家数',color:'#fb7185',pts:D.dn4}],{height:210,zero:true});
  drawTrend('cvNetDaily',[{name:'全市场净贡献',color:'#4f9cf9',pts:D.netDaily}],{height:190,zero:true});
  drawTrend('cvExposure',[{name:'Exposure',color:'#fbbf24',pts:D.exposure}],{height:190,zero:true});
  // 板块：全部簇小倍数卡片，默认前20，展开全部时惰性渲染
  function cardHTML(c,id){
    const last=c.vals[c.vals.length-1];
    const slope5=last-c.vals[Math.max(0,c.vals.length-6)];
    const col=last>=0?'#34d399':'#fb7185';
    const arrow=slope5>2?'↑':(slope5<-2?'↓':'→');
    const acol=slope5>2?'#34d399':(slope5<-2?'#fb7185':'#8d99b2');
    const badge=c.allpos?'<span class="badge ok">三段持续</span>':'<span class="badge no">'+c.state+'</span>';
    return '<div class="scard"><div class="sc-h">'+c.label+' '+badge+'</div>'+
      '<div class="sc-n" style="color:'+col+'">'+(last>=0?'+':'')+last+
        ' <span style="font-size:12px;color:'+acol+'">'+arrow+' '+slope5+'</span></div>'+
      '<canvas id="'+id+'"></canvas>'+
      '<div class="sc-m">3d '+c.n3+' · 10d '+c.n10+' · 20d '+c.n20+' · '+c.members+'只</div></div>';
  }
  function paintCards(curves,host,prefix,limit){
    const sub=curves.slice(0,limit);
    host.innerHTML=sub.map((c,i)=>cardHTML(c,prefix+'-'+i)).join('');
    sub.forEach((c,i)=>drawSpark(prefix+'-'+i,c.vals,c.vals[c.vals.length-1]>=0?'#34d399':'#fb7185'));
  }
  function groupBy(curves,key){const g={};curves.forEach(c=>{(g[c[key]]=g[c[key]]||[]).push(c);});return g;}
  // major：平铺（只6个）
  const majorHost=document.getElementById('cards-major');
  if(majorHost&&D.major) paintCards(D.major.curves,majorHost,'sp-major',20);
  // tag：按 category 分组，组内前8默认显示
  const tagHost=document.getElementById('cards-tag');
  if(tagHost&&D.tag){
    const byCat=groupBy(D.tag.curves,'catLabel');
    let html='';
    Object.keys(byCat).sort().forEach((cat,ci)=>{
      const list=byCat[cat];
      html+='<details class="tree-cat"><summary>'+cat+' · '+list.length+' 个 tag</summary><div class="cards" id="tag-cat-'+ci+'"></div></details>';
    });
    tagHost.innerHTML=html;
    Object.keys(byCat).sort().forEach((cat,ci)=>{
      const el=document.getElementById('tag-cat-'+ci);
      paintCards(byCat[cat],el,'tag'+ci,8);
    });
  }
  // micro：按 category → tag 两层分组，组内前6默认显示
  const micHost=document.getElementById('cards-micro');
  if(micHost&&D.micro){
    const byCat=groupBy(D.micro.curves,'catLabel');
    let html='';let ci=0;
    Object.keys(byCat).sort().forEach(cat=>{
      const byTag=groupBy(byCat[cat],'tagLabel');
      html+='<details class="tree-cat"><summary>'+cat+' · '+byCat[cat].length+' 个 micro / '+Object.keys(byTag).length+' 个 tag</summary>';
      Object.keys(byTag).sort().forEach((tag,ti)=>{
        html+='<details class="tree-tag"><summary>'+tag+' · '+byTag[tag].length+' 个 micro</summary><div class="cards" id="mic-'+ci+'-'+ti+'"></div></details>';
      });
      html+='</details>';ci++;
    });
    micHost.innerHTML=html;
    ci=0;
    Object.keys(byCat).sort().forEach(cat=>{
      const byTag=groupBy(byCat[cat],'tagLabel');
      Object.keys(byTag).sort().forEach((tag,ti)=>{
        const el=document.getElementById('mic-'+ci+'-'+ti);
        paintCards(byTag[tag],el,'mic'+ci+'-'+ti,6);
      });
      ci++;
    });
  }
  // RRG 象限饼图
  if(D.rrgStats){
    const s=D.rrgStats;
    drawDonut('cvRrg',[
      {name:'走弱(强但减速)',v:s.weakening},{name:'落后(弱且继续弱)',v:s.lagging},
      {name:'领先(强且加速)',v:s.leading},{name:'改善(由弱转强)',v:s.improving}
    ],['#fb7185','#64748b','#34d399','#4f9cf9']);
  }
  // IBD 组：全部，前20 + 展开全部
  const host=document.getElementById('cards-ibd');
  if(host){
    const gs=D.ibdGroups;
    function ibdCard(g,id){
      const last=g.vals[g.vals.length-1],slope5=last-g.vals[Math.max(0,g.vals.length-6)];
      const col=last>=0?'#34d399':'#fb7185';
      const arrow=slope5>2?'↑':(slope5<-2?'↓':'→');
      const acol=slope5>2?'#34d399':(slope5<-2?'#fb7185':'#8d99b2');
      return '<div class="scard"><div class="sc-h">'+g.name+'</div>'+
        '<div class="sc-n" style="color:'+col+'">'+(last>=0?'+':'')+last+
          ' <span style="font-size:12px;color:'+acol+'">'+arrow+' '+slope5+'</span></div>'+
        '<canvas id="'+id+'"></canvas><div class="sc-m">20d累计 '+g.total+'</div></div>';
    }
    const top=gs.slice(0,20);
    host.innerHTML=top.map((g,i)=>ibdCard(g,'sp-ibd-'+i)).join('');
    top.forEach((g,i)=>drawSpark('sp-ibd-'+i,g.vals,g.vals[g.vals.length-1]>=0?'#34d399':'#fb7185'));
    const allHost=document.getElementById('cards-ibd-all');
    if(allHost){
      const det=allHost.closest('details');
      det.addEventListener('toggle',()=>{
        if(det.open && !allHost.dataset.done){
          allHost.innerHTML=gs.map((g,i)=>ibdCard(g,'spa-ibd-'+i)).join('');
          gs.forEach((g,i)=>drawSpark('spa-ibd-'+i,g.vals,g.vals[g.vals.length-1]>=0?'#34d399':'#fb7185'));
          allHost.dataset.done='1';
        }
      });
    }
  }
  bindHover();
}
window.addEventListener('load',renderAll);
window.addEventListener('resize',()=>{clearTimeout(window._rz);window._rz=setTimeout(renderAll,150);});
"""


def _split_md_blocks(md):
    """按行首 "### " 标题切块。"""
    blocks, cur = [], []
    for line in md.split("\n"):
        if line.startswith("###") and len(line) > 3 and line[3].isspace():
            if cur:
                blocks.append("\n".join(cur))
            cur = [line[3:].lstrip()]
        else:
            cur.append(line)
    blocks.append("\n".join(cur))
    return blocks


def _strip_dash(text):
    """去掉行首的 "- " 列表标记。"""
    s = text.lstrip()
    return s[1:].lstrip() if s.startswith("-") else s


def _bold(text):
    """把成对的 **…** 换成 <b>…</b>。"""
    parts = text.split("**")
    if len(parts) < 3:
        return text
    out = parts[0]
    i = 1
    while i + 1 < len(parts):
        out += ("<b>" + parts[i] + "</b>") if parts[i] else "****"
        out += parts[i + 1]
        i += 2
    if i < len(parts):
        out += "**" + parts[i]
    return out


def build_html(data, analysis_md, raw_txt):
    import html as H
    p = ['<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
         '<title>大盘背景 · 趋势看板</title>', '<style>' + CSS + '</style></head><body><div class="wrap">']
    p.append('<div class="topbar"><div><h1>大盘背景 · 趋势看板</h1>'
             '<div class="sub">基准日 2026-12-18 · 趋势由原始 JSON 现算注入，机械映射，无 AI 判断</div></div>'
             '<div class="pills"><span class="pill f">事实层 · 可逐字核对</span>'
             '<span class="pill j">判断层 · AI 推演</span></div></div>')
    p.append('<div class="nav"><a href="#kpi">总览</a><a href="#market">大盘宽度</a>'
             '<a href="#sector-major">6大类</a><a href="#sector-tag">Tag</a>'
             '<a href="#sector-micro">Micro</a><a href="#sector-ibd">IBD组</a>'
             '<a href="#board">热点表</a><a href="#groups">组方向</a><a href="#rrg">RRG</a>'
             '<a href="#judge">判断</a><a href="#drawer">事实对照</a></div>')

    last = lambda k: (data[k][-1]['v'] if data.get(k) else '—')
    p.append('<section class="panel" id="kpi"><h2>当前截面 <span class="tag f">FACT</span></h2><div class="kpi">')
    for val, lab in [(data['up4'][-1]['v'], '涨4%家数'), (data['dn4'][-1]['v'], '跌4%家数'),
                     (last('exposure'), 'Exposure'), (sum(1 for b in data['board'] if b['status'] == bg.BOARD_LBL_MORE), bg.BOARD_LBL_MORE),
                     (data['tag']['allpos_count'], '三段持续Tag'), (data['micro']['allpos_count'], '三段持续Micro'),
                     (len(data['strongGroups']), '真强组')]:
        p.append(f'<div class="k"><div class="n">{val}</div><div class="l">{lab}</div></div>')
    p.append('</div><div class="note"><b>阅读顺序</b>：大盘（能不能做）→ 板块（做什么）→ 组方向（谁强）。'
             '板块用<b>小倍数卡片</b>：每张卡一个簇的独立折线 + 大数字（末值）+ 非重叠三段 W1/W2/W3，按末值从强到弱排队，一眼看出谁最强、谁在掉头。'
             '「三段持续」= W1/W2/W3 各自合计净>0 且净正占比≥60%；热点表「连正 N 天」只作短期连贯度，不叫持续。</div></section>')

    # ===== 大盘宽度在最前 =====
    p.append('<section class="panel" id="market"><h2>① 大盘宽度：涨4% / 跌4%（20 交易日） <span class="tag f">FACT</span></h2>'
             '<div class="grid">'
             '<div class="chart"><h3>涨跌家数</h3><div class="cs">绿=涨4%家数，红=跌4%家数；看谁压过谁</div><canvas id="cvWidth" class="trend"></canvas>'
             '<div class="src">来源：breadth_contrib 逐日明细 :: 全市场 up4 / down4 加总</div></div>'
             '<div class="chart"><h3>净贡献（涨4%−跌4%）</h3><div class="cs">在零轴上方=当日净正；连续在上方=宽度改善</div><canvas id="cvNetDaily" class="trend"></canvas>'
             '<div class="src">来源：同上 :: up4 − down4</div></div>'
             '<div class="chart"><h3>Exposure 评分</h3><div class="cs">0–100 趋势距离评分（非仓位%）</div><canvas id="cvExposure" class="trend"></canvas>'
             '<div class="src">来源：market-health/*.json :: exposure_score</div></div>'
             '</div></section>')

    # ===== 板块：全部簇小倍数卡片（默认前20，可展开全部）=====
    for sec, key, zhname, desc in [('sector-major', 'major', '② 大类趋势', '6 大类只做导航，不单独定方向；按 20 天累计排会把脉冲排前面，看 badge 状态分辨'),
                                   ('sector-tag', 'tag', '③ Tag 趋势', 'tag 层，全部有信号簇'),
                                   ('sector-micro', 'micro', '④ Micro 趋势', 'micro 层，最细业务，全部有信号簇')]:
        d = data[key]
        p.append(f'<section class="panel" id="{sec}"><h2>{zhname} <span class="tag f">FACT</span> '
                 f'<span class="sub">全部 {d["total"]} 个（三段持续 {d["allpos_count"]}）· 按 20 天累计净贡献降序</span></h2>'
                 f'<div class="cs" style="margin-bottom:10px">{desc}。<b>统一口径</b>：折线=20 天累计净贡献，大数字=末值（同口径），箭头=近 5 天斜率，绿正红负，'
                 f'<span class="badge ok">全正</span>=W1/W2/W3 三段各自达标（真持续），其余标具体状态。'
                 f'有涨有跌，尾部是净流出。</div>'
                 f'<div class="cards" id="cards-{key}"></div>'
                 + ('' if key == 'major' else f'<div class="cs" style="margin-top:8px">按层级组织：' + ('category → tag' if key == 'tag' else 'category → tag → micro') + '，点分组展开；每组内按 20 天累计降序，前几个默认显示。</div>')
                 + f'<div class="src">来源：breadth_contrib 逐日明细 + theme_members.json 现算（复用 background.py 的 _theme_daily_stats）</div></section>')

    # IBD 组小倍数
    p.append(f'<section class="panel" id="sector-ibd"><h2>⑤ IBD 行业组趋势 <span class="tag f">FACT</span> '
             f'<span class="sub">全部 {len(data["ibdGroups"])} 组 · 按 20 天累计净贡献降序</span></h2>'
             '<div class="cs" style="margin-bottom:10px">官方行业口径（对照 theme）；统一口径：折线=20 天累计，大数字=末值，箭头=近 5 天斜率。默认前 20，展开看全部（含负值尾部）。</div>'
             '<div class="cards" id="cards-ibd"></div>'
             '<details><summary>展开全部 '+str(len(data['ibdGroups']))+' 个 IBD 组（含负值尾部）</summary>'
             '<div class="cards" id="cards-ibd-all"></div></details>'
             '<div class="src">来源：breadth_contrib 逐日明细 :: group up4%-down4%，官方 IBD 行业口径</div></section>')

    # 连正热度表（点火雷达，非「持续」）
    cont = [b for b in data['board'] if b['status'] == bg.BOARD_LBL_MORE]
    obs = [b for b in data['board'] if b['status'] == bg.BOARD_LBL_ENTER]
    p.append(f'<section class="panel" id="board"><h2>板块连正热度表（点火雷达，非「持续」） <span class="tag f">FACT</span> '
             f'<span class="sub">{bg.BOARD_LBL_MORE} {len(cont)} / {bg.BOARD_LBL_ENTER} {len(obs)}</span></h2><div class="grid">')
    p.append(f'<div class="chart"><h3>{bg.BOARD_LBL_MORE}（短期连贯度）</h3><table><thead><tr><th>板块</th><th>连正天数</th></tr></thead><tbody>'
             + ''.join(f'<tr><td>{H.escape(b["name"])}</td><td class="num">{b["days"]}</td></tr>' for b in cont)
             + '</tbody></table></div>')
    p.append('<details><summary>' + bg.BOARD_LBL_ENTER + ' — 展开看全部 '+str(len(obs))+' 个</summary>'
             '<div class="chart"><table><thead><tr><th>板块</th><th>连续天数</th></tr></thead><tbody>'
             + ''.join(f'<tr><td>{H.escape(b["name"])}</td><td class="num">{b["days"]}</td></tr>' for b in obs)
             + '</tbody></table></div></details></div></section>')

    # 组方向
    p.append(f'<section class="panel" id="groups"><h2>组方向：真强组 / 升幅榜 <span class="tag f">FACT</span></h2><div class="grid">')
    p.append('<div class="chart"><h3>真持续强组（RS≥70+n≥8+四周期全正）</h3><table><thead><tr><th>组</th><th>RS</th><th>n</th><th>1周</th><th>1月</th><th>3月</th><th>6月</th></tr></thead><tbody>'
             + ''.join(f'<tr><td>{H.escape(g["name"])}</td><td class="num">{g["rs"]}</td><td class="num">{g["n"]}</td><td class="num">{g["w1"]}</td><td class="num">{g["m1"]}</td><td class="num">{g["m3"]}</td><td class="num">{g["m6"]}</td></tr>' for g in data['strongGroups'])
             + '</tbody></table></div>')
    p.append('<div class="chart"><h3>1 月升幅榜（蹿得快≠真强）</h3><table><thead><tr><th>组</th><th>+名次</th><th>RS</th><th>n</th><th>RS≥80%</th></tr></thead><tbody>'
             + ''.join(f'<tr><td>{H.escape(g["name"])}</td><td class="num">+{g["chg"]}</td><td class="num">{g["rs"]}</td><td class="num">{g["n"]}</td><td class="num">{g["rs80"]}</td></tr>' for g in data['movers'])
             + '</tbody></table></div></div></section>')

    # RRG 象限独立 section：饼图 + 关键对比
    st = data.get('rrgStats', {})
    if st:
        p.append(f'<section class="panel" id="rrg"><h2>RRG 象限分布：强侧还是弱侧、加速还是减速 <span class="tag f">FACT</span> '
                 f'<span class="sub">{st["total"]} 组</span></h2><div class="grid">')
        p.append('<div class="chart"><h3>四象限占比</h3><div class="cs">x=RS-Ratio（强/弱），y=RS-Momentum（加速/减速）。'
                 '<b>坐标日期 = 周起始 2026-12-13，非 12-18 当日</b>（as_of 12-18）；看尾巴方向</div>'
                 '<canvas id="cvRrg"></canvas></div>')
        p.append('<div class="chart"><h3>关键对比（从象限直接加总）</h3>')
        # 强侧 vs 弱侧
        p.append(f'<div class="cmp"><div class="cmp-l">强侧 Leading+Weakening</div>'
                 f'<div class="cmp-bar"><div class="cmp-fill" style="width:{100*st["strong"]/st["total"]:.0f}%;background:#34d399"></div></div>'
                 f'<div class="cmp-v">{st["strong"]} 组</div></div>')
        p.append(f'<div class="cmp"><div class="cmp-l">弱侧 Improving+Lagging</div>'
                 f'<div class="cmp-bar"><div class="cmp-fill" style="width:{100*st["weakside"]/st["total"]:.0f}%;background:#fb7185"></div></div>'
                 f'<div class="cmp-v">{st["weakside"]} 组</div></div>')
        p.append('<div class="cs" style="margin:10px 0 6px">强组内部：加速 vs 减速</div>')
        p.append(f'<div class="cmp"><div class="cmp-l">加速 Leading</div>'
                 f'<div class="cmp-bar"><div class="cmp-fill" style="width:{100*st["accel"]/(st["accel"]+st["decel"] or 1):.0f}%;background:#34d399"></div></div>'
                 f'<div class="cmp-v">{st["accel"]} 组</div></div>')
        p.append(f'<div class="cmp"><div class="cmp-l">减速 Weakening</div>'
                 f'<div class="cmp-bar"><div class="cmp-fill" style="width:{100*st["decel"]/(st["accel"]+st["decel"] or 1):.0f}%;background:#fbbf24"></div></div>'
                 f'<div class="cmp-v">{st["decel"]} 组</div></div>')
        p.append('<div class="src">来源：context/rrg.json :: groups[].quadrant；current.date 为周起始日，看尾巴方向</div></div></div></section>')

    if analysis_md:
        p.append('<section class="panel judge" id="judge"><h2>收口判断 <span class="tag j">JUDGE · AI 推演</span></h2>'
                 '<div class="sub" style="color:#fcd34d;font-size:12px;margin-bottom:12px">每条判断附"错了会怎样"；不构成买卖指令</div>')
        for block in _split_md_blocks(analysis_md):
            if not block.strip():
                continue
            lines = block.strip().split('\n')
            title, body = lines[0].strip(), '\n'.join(lines[1:]).strip()
            bh = ''
            for para in body.split('\n'):
                para = para.strip()
                if not para:
                    continue
                para = H.escape(_strip_dash(para))
                para = _bold(para)
                bh += f'<p>{para}</p>'
            p.append(f'<div class="jcard"><h3>{H.escape(title)}</h3>{bh}</div>')
        p.append('</section>')

    p.append('<section class="panel" id="drawer"><h2>完整事实文本对照 <span class="tag f">FACT</span></h2>'
             '<details open><summary>展开 / 收起 background.txt 全文（逐字核对）</summary>'
             f'<pre class="raw">{H.escape(raw_txt)}</pre></details></section>')
    p.append('</div><div class="tip" id="tip"></div>')
    p.append('<script>const DATA=' + json.dumps(data, ensure_ascii=False) + ';</script>')
    p.append('<script>' + JS + '</script></body></html>')
    return '\n'.join(p)


def main():
    ap = argparse.ArgumentParser(description='大盘背景趋势看板（数据从原始JSON注入）')
    ap.add_argument('--analysis', help='AI 判断 markdown 文件')
    ap.add_argument('--txt', default=os.path.join(_boot_agents.OUTPUT_DIR, 'context', 'background.txt'))
    ap.add_argument('--out', default=os.path.join(_boot_agents.OUTPUT_DIR, 'context', 'trend_dashboard.html'))
    args = ap.parse_args()
    data = build_data()
    analysis = open(args.analysis, encoding='utf-8').read() if args.analysis and os.path.exists(args.analysis) else None
    raw = open(args.txt, encoding='utf-8').read() if os.path.exists(args.txt) else '（无 background.txt）'
    out = build_html(data, analysis, raw)
    open(args.out, 'w', encoding='utf-8').write(out)
    print(f'写入 {args.out}（{len(out)} 字符）')
    for k, v in data.items():
        if isinstance(v, list) and v and isinstance(v[0], dict) and 'v' in v[0]:
            print(f'  {k}: {len(v)} 点')


if __name__ == '__main__':
    main()
