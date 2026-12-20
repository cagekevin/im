"""主题三栏浏览器：大类 → tag → 该 tag 的详情（含 Subtheme 表格与股票明细）。

数据从 theme_members.json + breadth_contrib 现算，无硬编码、无 AI 判断。
三栏平级点选不折叠；布局参考截图，功能保留股票级下钻。
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'l1-base'))
import background as bg
import l1_out


def build_data():
    members_doc = bg._load(bg.MEMBERS_PATH)
    members = members_doc.get('members', {})
    terms = bg._load_terms()
    micro_zh = bg._load(bg.MICRO_ZH_PATH) or {}
    def zh(n, k):
        s = bg._zh(n, terms, k, micro_zh)
        return s.split('（')[0] if '（' in s else s  # 只取中文，去英文原名

    # 公司数：每个 category/tag/micro 有多少 ticker
    cat_n, tag_n, mic_n = defaultdict(set), defaultdict(set), defaultdict(set)
    tag2cat, mic2tag = {}, {}
    for sym, ms in members.items():
        for x in ms:
            cat_n[x['category']].add(sym)
            tag_n[x['tag']].add(sym)
            mic_n[x['name']].add(sym)
            tag2cat[x['tag']] = x['category']
            mic2tag[x['name']] = x['tag']

    # RS History（唯一 owner = l1_out.rs_history_dir / rs_history_path）：
    # 逐日 {symbol: rs_rating} + 最新一天的展示字段（stage/action_state/setup/枢轴距离）
    rs_days, rs_dates, company_name, rs_meta = [], [], {}, {}
    for f in sorted(glob.glob(os.path.join(l1_out.rs_history_dir(), '*.json'))):
        if f.endswith('.meta.json'):
            continue
        doc = bg._load(f)
        if not doc or 'columns' not in doc:
            continue
        cols = doc['columns']
        ix = {c: i for i, c in enumerate(cols)}
        si, ri = ix['symbol'], ix['rs_rating']
        snap = {r[si]: r[ri] for r in doc.get('rows', []) if r[si] and r[ri] is not None}
        rs_days.append(snap)
        rs_dates.append(os.path.basename(f)[:-5])
        for r in doc.get('rows', []):
            s = r[si]
            if not s:
                continue
            if r[ix['company_name']]:
                company_name[s] = r[ix['company_name']]
            rs_meta[s] = {
                'stage': r[ix['stage']], 'stage_name': r[ix['stage_name']],
                'action': r[ix['action_state']],
                'setup': bool(r[ix['se_setup_ready']]) if r[ix['se_setup_ready']] is not None else None,
                'dist': r[ix['se_distance_to_pivot_pct']],
                'extended': bool(r[ix['se_extended_from_pivot']]) if r[ix['se_extended_from_pivot']] is not None else None,
            }

    def avg(vals):
        return round(sum(vals) / len(vals), 1) if vals else None

    def group_rs(syms):
        """某簇：逐日 RS 均值曲线 + 3/10/20 变化 + 最新有 RS 的成员数 n。"""
        curve, n = [], 0
        for snap in rs_days:
            vals = [snap[s] for s in syms if s in snap]
            curve.append(avg(vals))
        if rs_days:
            n = sum(1 for s in syms if s in rs_days[-1])
        def chg(w):
            if len(rs_days) <= w:
                return None
            a, b = rs_days[-1], rs_days[-1 - w]
            both = [a[s] - b[s] for s in syms if s in a and s in b]
            return avg(both)
        return {'curve': curve, 'rs3': chg(3), 'rs10': chg(10), 'rs20': chg(20), 'rsn': n}

    def stock_rs(sym):
        cur = rs_days[-1].get(sym) if rs_days else None
        def chg(w):
            if len(rs_days) <= w or sym not in rs_days[-1] or sym not in rs_days[-1 - w]:
                return None
            return round(rs_days[-1][sym] - rs_days[-1 - w][sym], 1)
        return {'rs': cur, 'rs3': chg(3), 'rs10': chg(10), 'rs20': chg(20),
                **rs_meta.get(sym, {})}

    cat_rs = {c: group_rs(cat_n[c]) for c in cat_n}
    tag_rs = {t: group_rs(tag_n[t]) for t in tag_n}
    mic_rs = {m: group_rs(mic_n[m]) for m in mic_n}
    def rskey(level, k):
        v = level[k]['rs20']
        return -(v if v is not None else -1e9)
    # 方向优先：大类/tag/micro 按 RS 20日变化降序
    cats = []
    for cat in sorted(cat_n, key=lambda c: rskey(cat_rs, c)):
        tags = []
        for tag in sorted([t for t in tag_n if tag2cat[t] == cat], key=lambda t: rskey(tag_rs, t)):
            micros = []
            for mic in sorted([m for m in mic_n if mic2tag[m] == tag], key=lambda m: rskey(mic_rs, m)):
                stocks = []
                for sym in sorted(mic_n[mic]):
                    stocks.append({'sym': sym, 'name': company_name.get(sym, sym), **stock_rs(sym)})
                stocks.sort(key=lambda s: -(s['rs20'] if s['rs20'] is not None else -1e9))
                micros.append({'name': zh(mic, 'micro'), 'en': mic,
                               'n': len(mic_n[mic]), **mic_rs[mic], 'stocks': stocks})
            tags.append({'name': zh(tag, 'tag'), 'en': tag,
                         'n': len(tag_n[tag]), **tag_rs[tag], 'micros': micros})
        cats.append({'name': zh(cat, 'category'), 'en': cat,
                     'n': len(cat_n[cat]), **cat_rs[cat], 'tags': tags})
    return {'asof': members_doc.get('_source', {}).get('asof'), 'total': len(members),
            'dates': rs_dates, 'cats': cats}


CSS = r"""
:root{--bg:#fff;--panel:#fff;--line:#e5e7eb;--soft:#f3f4f6;--text:#1f2937;--muted:#6b7280;--sel:#e8f0fe;--acc:#2563eb;--green:#16a34a;--red:#dc2626}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--text);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.app{display:flex;height:100vh;overflow:hidden}
.col{height:100vh;overflow-y:auto;background:var(--panel)}
.c1{width:210px;flex:none;border-right:1px solid var(--line)}
.c2{width:320px;flex:none;border-right:1px solid var(--line)}
.c3{flex:1;padding:24px 30px}
.hd{padding:13px 16px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--panel);z-index:2;font-weight:600}
.hd .sub{color:var(--muted);font-size:11px;font-weight:400;margin-top:3px}
.all{padding:10px 16px;border-bottom:1px solid var(--line);color:var(--muted);display:flex;justify-content:space-between}
.row{padding:10px 16px;cursor:pointer;display:flex;justify-content:space-between;gap:8px;border-bottom:1px solid var(--soft)}
.row:hover{background:var(--soft)}
.row.sel{background:var(--sel);color:var(--acc)}
.row .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .nm small{color:var(--muted);font-weight:400}
.row .cnt{color:var(--muted);font-variant-numeric:tabular-nums;flex:none}
.badges{display:flex;gap:4px;flex:none}
.badge{min-width:36px;text-align:center;border-radius:5px;padding:2px 4px;background:var(--soft);font-variant-numeric:tabular-nums;line-height:1.25;font-size:12px;font-weight:700}
.badge.p{color:var(--green)}.badge.n{color:var(--red)}
.bhead{display:flex;gap:4px;flex:none;padding:6px 16px;border-bottom:1px solid var(--line);background:var(--soft);position:sticky;top:48px;z-index:1}
.bhead .bl{width:36px;text-align:center;font-size:9px;color:var(--muted);cursor:pointer;user-select:none}
.bhead .bl:hover{color:var(--text)}
.bhead .bl.sk{color:var(--acc);font-weight:700}
.rtitle{font-size:22px;font-weight:700;margin:0 0 4px}
.hint{color:var(--muted);font-size:12px;margin:2px 0 14px}
.kpis{display:flex;gap:10px;margin:0 0 16px;flex-wrap:wrap}
.kpi{background:var(--soft);border-radius:6px;padding:8px 12px}
.kpi .n{font-size:18px;font-weight:700}.kpi .l{font-size:11px;color:var(--muted)}
.chart{border:1px solid var(--line);border-radius:8px;padding:12px;margin-bottom:16px}
.chart h3{font-size:13px;margin:0 0 8px;color:var(--acc)}
canvas{width:100%;height:150px;display:block}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left}
th{color:var(--muted);font-weight:500}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr:hover td{background:var(--soft)}
.microw{cursor:pointer}.microw:hover td{background:var(--sel)}
.bar{position:relative;display:inline-block;width:54px;height:9px;vertical-align:middle;margin-left:6px;background:var(--soft);border-radius:2px}
.bar:before{content:"";position:absolute;left:50%;top:0;bottom:0;width:1px;background:#9ca3af}
.bar i{position:absolute;top:1px;bottom:1px;border-radius:2px}
.bar i.p{right:50%;background:var(--green)}.bar i.n{left:50%;background:var(--red)}
.pos{color:var(--green)}.neg{color:var(--red)}
.stockrow td{background:#fafafa}
.subtheme{border-top:1px solid var(--line);padding:10px 0}
.subtheme:first-of-type{border-top:none}
.sub-head{display:flex;justify-content:space-between;gap:12px;font-weight:600;font-size:13px}
.sub-head span:last-child{color:var(--muted);font-weight:400;font-size:11px;white-space:nowrap}
details.zero{margin-top:6px}details.zero summary{cursor:pointer;color:var(--muted);font-size:12px;padding:4px 0}
.empty{color:var(--muted);padding:40px;text-align:center}
"""

JS = r"""
let CATS=[],CI=0,TI=0,SORTK='rs20';
function setSort(k){SORTK=k;renderC2();}
function line(canvasId,vals,color){
  const cv=document.getElementById(canvasId);if(!cv)return;
  const dpr=devicePixelRatio||1,w=cv.clientWidth||500,h=150;
  cv.width=w*dpr;cv.height=h*dpr;const x=cv.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,w,h);
  const pad=6,lo=Math.min(...vals,0),hi=Math.max(...vals,0),rg=(hi-lo)||1;
  const X=i=>pad+(w-2*pad)*(i/(vals.length-1||1)),Y=v=>h-pad-(h-2*pad)*(v-lo)/rg;
  if(lo<0&&hi>0){x.strokeStyle='#9ca3af';x.setLineDash([3,3]);x.beginPath();x.moveTo(pad,Y(0));x.lineTo(w-pad,Y(0));x.stroke();x.setLineDash([]);}
  x.fillStyle=color+'22';x.beginPath();x.moveTo(X(0),h-pad);vals.forEach((v,i)=>x.lineTo(X(i),Y(v)));x.lineTo(X(vals.length-1),h-pad);x.closePath();x.fill();
  x.strokeStyle=color;x.lineWidth=2;x.beginPath();vals.forEach((v,i)=>i?x.lineTo(X(i),Y(v)):x.moveTo(X(i),Y(v)));x.stroke();
}
function fmt(v){return (v>0?'+':'')+v;}
function barHTML(v,max){
  if(!v)return '<span class="bar"></span>';
  const w=Math.min(50,Math.abs(v)/max*50);
  return '<span class="bar"><i class="'+(v>0?'p':'n')+'" style="width:'+w+'%"></i></span>';
}
function cell(v,max){
  const cls=v>0?'pos':v<0?'neg':'';
  return '<td class="num '+cls+'">'+fmt(v)+barHTML(v,max)+'</td>';
}
function renderC1(){
  let h='<div class="all"><span>All companies</span><span>'+DATA.total+'</span></div>';
  CATS.forEach((c,i)=>{h+='<div class="row '+(i===CI?'sel':'')+'" onclick="selCat('+i+')"><span class="nm">'+c.name+'</span><span class="cnt">'+c.n+'</span></div>';});
  document.getElementById('c1').innerHTML=h;
}
function badges(t){
  return '<span class="badges">'+[t.rs3,t.rs10,t.rs20].map(v=>{
    if(v===null||v===undefined)return '<span class="badge">—</span>';
    return '<span class="badge '+(v>0?'p':v<0?'n':'')+'">'+fmt(v)+'</span>';
  }).join('')+'</span>';
}
function renderC2(){
  const c=CATS[CI];
  const cols=[['rs3','ΔRS 3日'],['rs10','ΔRS 10日'],['rs20','ΔRS 20日']];
  let h='<div class="bhead"><span style="flex:1"></span>'+cols.map(([k,l])=>'<span class="bl '+(k===SORTK?'sk':'')+'" onclick="setSort(\''+k+'\')">'+l+'</span>').join('')+'</div>';
  const idx=c.tags.map((t,j)=>j).sort((a,b)=>{
    const va=c.tags[a][SORTK], vb=c.tags[b][SORTK];
    return (vb===null?-Infinity:vb)-(va===null?-Infinity:va);
  });
  idx.forEach(j=>{
    const t=c.tags[j];
    h+='<div class="row '+(j===TI?'sel':'')+'" onclick="selTag('+j+')"><span class="nm">'+t.name+' <small>('+t.n+')</small></span>'+badges(t)+'</div>';
  });
  document.getElementById('c2').innerHTML=h;
}
const STAGE={1:'Basing',2:'Advancing',3:'Topping',4:'Declining'};
function ncell(v){return v===null||v===undefined?'<td class="num">—</td>':'<td class="num">'+v+'</td>';}
function renderC3(){
  const c=CATS[CI],t=c.tags[TI];
  let h='<div class="rtitle">'+t.name+'</div>';
  h+='<div class="hint">'+c.name+' · '+t.n+' 家公司 · RS=相对强度百分位(0–100)，ΔRS=变化 · 数据日期 '+DATA.dates[DATA.dates.length-1]+'</div>';
  h+='<div class="chart"><h3>成员 RS 均值逐日曲线（'+DATA.dates[0]+' → '+DATA.dates[DATA.dates.length-1]+'）</h3><canvas id="cvCum"></canvas></div>';
  let allStocks=[];
  t.micros.forEach(m=>allStocks=m.stocks.concat(allStocks));
  const gx20=Math.max(1,...allStocks.map(s=>Math.abs(s.rs20||0)));
  t.micros.forEach(m=>{
    h+='<div class="subtheme">';
    h+='<div class="sub-head"><span>'+m.name+'</span><span>'+m.n+' 家 · RS均值领跑 · 3日 '+fmt(m.rs3)+' · 20日 '+fmt(m.rs20)+'</span></div>';
    h+='<table style="font-size:12px"><thead><tr><th>代码</th><th>公司</th><th class="num">RS</th><th class="num">3日</th><th class="num">10日</th><th class="num">20日</th><th>阶段</th><th>状态</th><th class="num">距枢轴%</th></tr></thead><tbody>';
    m.stocks.forEach(s=>{
      const state=s.extended?'延伸':(s.setup?'到位':(s.action||'—'));
      h+='<tr><td>'+s.sym+'</td><td>'+s.name+'</td>'
        +ncell(s.rs)+cell(s.rs3,gx20)+cell(s.rs10,gx20)+cell(s.rs20,gx20)
        +'<td>'+(s.stage?STAGE[s.stage]||s.stage:'—')+'</td><td>'+state+'</td>'
        +ncell(s.dist===null||s.dist===undefined?null:Math.round(s.dist*10)/10)+'</tr>';
    });
    h+='</tbody></table></div>';
  });
  document.getElementById('c3').innerHTML=h;
  line('cvCum',t.curve.filter(v=>v!==null),'#2563eb');
}
function selCat(i){CI=i;TI=0;renderC1();renderC2();renderC3();}
function selTag(j){TI=j;renderC1();renderC2();renderC3();}
function render(){
  CATS=DATA.cats;
  let bi=0,bj=0,best=-Infinity;
  CATS.forEach((c,i)=>c.tags.forEach((t,j)=>{const v=t.rs20===null?-Infinity:t.rs20;if(v>best){best=v;bi=i;bj=j;}}));
  CI=bi;TI=bj;
  renderC1();renderC2();renderC3();
}
window.addEventListener('load',render);
"""


def build_html(data):
    return f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0"><title>主题浏览器 · 大盘背景</title>
<style>{CSS}</style></head><body>
<div class="app">
<div class="col c1"><div class="hd">主题大类<div class="sub">asof {data['asof']} · 点大类 → 二级</div></div><div id="c1"></div></div>
<div class="col c2"><div class="hd">二级分类<div class="sub">点 tag → 详情</div></div><div id="c2"></div></div>
<div class="col c3" id="c3"></div>
</div>
<script>const DATA={json.dumps(data, ensure_ascii=False)};</script>
<script>{JS}</script></body></html>'''


def main():
    ap = argparse.ArgumentParser(description='主题三栏浏览器（大类→tag→详情）')
    ap.add_argument('--out', default=os.path.join(ROOT, 'output', 'context', 'theme_browser.html'))
    args = ap.parse_args()
    data = build_data()
    out = build_html(data)
    open(args.out, 'w', encoding='utf-8').write(out)
    print(f'写入 {args.out}（{len(out)} 字符）')
    print('大类:', len(data['cats']), '| tag:', sum(len(c['tags']) for c in data['cats']), '| micro:', sum(len(t['micros']) for c in data['cats'] for t in c['tags']))


if __name__ == '__main__':
    main()
