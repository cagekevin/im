// 批量拉 K 线并落盘（周线 / 日线 / 4 小时 / 2 小时 / 60 分钟 / 30 分钟）—— 全量 370 根 + 交易日闸门
//
// 用法：
//   node l1-base/futu-rest/kline.mjs                          默认：日线
//   node l1-base/futu-rest/kline.mjs --period 30m             拉 30 分钟
//   node l1-base/futu-rest/kline.mjs --period weekly          拉周线
//   node l1-base/futu-rest/kline.mjs --period 30m --only US.AAPL,US.TSLA
//   node l1-base/futu-rest/kline.mjs --budget 240             跑满 240 秒优雅退出，可反复续跑
//   node l1-base/futu-rest/kline.mjs --gap 1000               加大请求间隔（被限流时）
//   node l1-base/futu-rest/kline.mjs --check                  只体检不下载（三个周期一起查，纯本地）
//
// **六个周期用同一套抓数规则**：都抓 370 根、都按根数停、都不设时间窗口。
// 周期之间只差两件数据源本身决定的事：`ktype`（富途的编号）和 `intraday`
// （决定去重键与翻页方式）。
//
// 两层，从便宜到贵：
//   ① 交易日闸门：用交易日历算出各市场「最近一个交易日」。已有文件的 last_date 已到该日
//      且最后一根不是今天 ⇒ 跳过，**0 次请求**。
//   ② 全量拉取：每次拉满 370 根覆盖。REST 不扣额度，拉 1 根和拉 370 根耗时一样
//      （固定成本是签名 + RTT + 服务端查询），所以不做增量 merge / 修正 / 复权对照。
//      删掉那套机制的逐项理由见 docs/plan/PLAN-14-2026-12-09-REST全量抓数.md。
//
// ⚠️ 全量覆盖必须有残缺守卫：接口可能提前返回不足 370 根（甚至 0 根）。
//    已有文件比这次拉回的多时判失败、不写盘，否则会把好数据写坏。
//
// 接口：GET /api/v1.0/quote/{symbol}/history-kline   （num 上限 370）
// 限频：实测比 60 次/30 秒更紧，**日内多页翻页时容易被限流**；默认间隔 700ms，
//       futu-client 已内置 ret_code -11 自动退避（按服务端给的 retry after 等待）。
//
// ⚠️ 日内 K 线（30m/60m/2h/4h）与日线/周线的两个关键差异（数据源语义，非配置）：
//   1. 同一天有多根 ⇒ 去重键必须用 **time_key**，不能用 date（会把一天压成一根）
//   2. 翻页时 end 取「本页最早那根的日期」**不减 1 天**，否则同日后半段会被跳过
//
// ⚠️ end 是**不含**边界（2026-12-08 实测）：
//   30m end=12-07 → 最新 12-04；end=12-08 → 最新 12-07。
//   所以日内第一页 end 必须传「明天」，否则当天整天的 K 线被排除。
//   日线/周线数据源语义不同（end=今天能拿到今天），保持 todayISO() 不动。
//
//   翻页边界（2026-12-08 逐条推演，2026-12-09 全量化后仍成立）：
//   ① 漏拉一两天：last_date 落后于 gate ⇒ 闸门不跳过；pull 从明天往前翻页，
//      中间缺的天数全部补进来（370 根对 30m 约覆盖 12 个交易日，漏一周也够）。
//      结论：翻页补齐，不是只补最后一根。
//   ② 周末 / 长假后第一次拉：end=明天从周一往前翻，补齐周末后第一天的 13 根（实测 357→370）。
//      周末本身不产生假 bar：实测 end=12-05/06/07 都只返回周五最后一根。
//      跨月/跨年/闰年由 nextDayISO 的 setUTCDate 处理（12-31→01-01、02-28→02-29 实测）。
//   ③ 盘中半成品：接口对正在形成的那根返回没有 OHLC 的占位条，pull() 直接丢掉；
//      盘后定稿值由下一次全量拉取覆盖。闸门不会误跳过当天：
//      last_date=今天 ⇒ lastISO < marketToday 为 false。
//
// 产物：
//   l1-base/data/kline/<period>/<SYMBOL>.json   每只一个文件（全量覆盖，每轮重写）
//   l1-base/data/kline/<period>/_manifest.json  汇总索引
import { mkdirSync, writeFileSync, existsSync, readFileSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { apiGet, historyKline, syncTime } from './lib/futu-client.mjs';
import { PERIODS, barKeyFn } from './lib/periods.mjs';
import { ROOT, klineDir } from '../paths.mjs';

// ---------------------------------------------------------------- 参数
const argv = process.argv.slice(2);
const arg = (name, def) => {
  const i = argv.indexOf(`--${name}`);
  return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : def;
};
const flag = (name) => argv.includes(`--${name}`);

const PERIOD = arg('period', 'daily');
const CFG = PERIODS[PERIOD];
if (!CFG) throw new Error(`未知周期 ${PERIOD}，可选: ${Object.keys(PERIODS).join(' / ')}`);

const OUT_DIR = klineDir(PERIOD);
mkdirSync(OUT_DIR, { recursive: true });

// 目标根数。**六个周期同一个值，不按周期区分。**
// **硬上限 370：所有周期一页抓完，不许超过。**
// 370 是接口单次 num 的上限，也已经覆盖 EMA(89) 收敛和 pct250。
// 传 390 不会多抓，只会被夹到 370 —— 多一页就是多一次请求。
const BARS_MAX = 370;
// 传 0 / 非法值都退回周期默认（370），**不再有"按时间窗口翻页"的回退路径**。
// 时间窗口是旧的抓数方式，六个周期各设一套，和"统一按根数抓"是两套规则。
const BARS = Math.min(Number(arg('bars', CFG.barsDefault)) || CFG.barsDefault, BARS_MAX);
const ONLY = arg('only', '') ? arg('only').split(',') : null;
const TYPES = arg('types', '') ? arg('types').split(',') : null;
const GAP_MS = Number(arg('gap', 700));
const BUDGET_S = Number(arg('budget', 0));
const MAX_PAGES = 60;

// ---------------------------------------------------------------- 工具
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const todayISO = () => new Date().toISOString().slice(0, 10);
const daysAgoISO = (n) => new Date(Date.now() - n * 86400_000).toISOString().slice(0, 10);
const ymdToISO = (d) => `${String(d).slice(0, 4)}-${String(d).slice(4, 6)}-${String(d).slice(6, 8)}`;
const prevDayISO = (ymd) => {
  const dt = new Date(`${ymdToISO(ymd)}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() - 1);
  return dt.toISOString().slice(0, 10);
};
const nextDayISO = (iso) => {
  const dt = new Date(`${iso}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + 1);
  return dt.toISOString().slice(0, 10);
};

/** 去重/排序键（日线 date / 分钟线 time_key）—— 定义在 lib/periods.mjs */
const barKey = barKeyFn(PERIOD);

function loadExisting(symbol) {
  const f = join(OUT_DIR, `${symbol}.json`);
  if (!existsSync(f)) return null;
  try {
    return JSON.parse(readFileSync(f, 'utf8'));
  } catch {
    return null;
  }
}

/** 从 today 往前翻页，拿满 BARS 根就停 */
async function pull(symbol) {
  const bars = new Map();
  // 富途 historyKline 的 end 是**不含**边界：传今天拿不到今天的 bar。
  // 日线/周线实测传今天能拿到今天（数据源语义不同），但日内周期必须传明天。
  // 2026-12-08 实测：30m end=12-07 → 最新 12-04；end=12-08 → 最新 12-07。
  let end = CFG.intraday ? nextDayISO(todayISO()) : todayISO();
  let pages = 0;
  let volumePrecision = 0;
  let prevEarliest = null;

  for (let p = 0; p < MAX_PAGES; p++) {
    // 够根数就停。**六个周期同一个停止条件**，不看时间窗口。
    if (bars.size >= BARS) break;
    // num = 这次还要几根；第一页恒为 BARS（默认 370），一页拿满就停。
    const want = Math.min(370, BARS - bars.size);
    const r = await historyKline(symbol, { end, num: want, ktype: CFG.ktype });
    if (r.ret_code !== 0) return { ok: false, error: `${r.ret_code} ${r.ret_msg}` };

    const list = r.data?.kline_list ?? [];
    if (r.data?.volume_precision != null) volumePrecision = r.data.volume_precision;
    if (list.length === 0) break;

    pages++;
    for (const b of list) {
      // 丢掉「半成品」bar：接口对**正在形成**的那根会返回没有 OHLC 的占位条
      // （加密 7×24 最常见 —— 它的当前 bar 永远在形成中）。
      // 不丢的话下游会在 b['open'] 上直接 KeyError（转 Parquet 时踩过）。
      if (b.open == null || b.high == null || b.low == null || b.close == null) continue;
      bars.set(barKey(b), b);
    }

    if (bars.size >= BARS) break;   // 本页拿够就停

    const earliest = list[0];

    // 日内：end 用当天（不减 1），否则同日后半段会被跳过；靠 time_key 去重处理重叠
    end = CFG.intraday ? ymdToISO(earliest.date) : prevDayISO(earliest.date);
    if (CFG.intraday) {
      if (prevEarliest !== null && earliest.time_key >= prevEarliest) break; // 无进展，防死循环
      prevEarliest = earliest.time_key;
    }
    await sleep(GAP_MS);
  }

  // 还原成交量：接口对部分品类（加密/外汇）会把 volume 放大 10^n 倍，须除以 10^n
  if (volumePrecision > 0) {
    for (const [k, b] of bars) bars.set(k, { ...b, volume: b.volume / 10 ** volumePrecision });
  }
  return { ok: true, bars, pages, volumePrecision };
}

function save(s, bars, volumePrecision = 0) {
  // 硬上限是每周期 370 根，多余的从**头部**丢最早的根，保留最近 370。
  // 全量拉取一页拿满即停，这里仍裁剪是为了兜住历史遗留的超限文件。
  const sorted = [...bars.values()].sort((a, b) => barKey(a) - barKey(b)).slice(-BARS);
  // 名字从 **bar 里取**，不是从清单取。
  // 清单只给 code（"我要抓谁"是调用方的决定），名字是富途返回的元数据。
  // 富途每根 bar 都带 name（英文）/ sc_name（简体）/ tc_name（繁体），
  // 顶层原来写的是 s.name —— 清单没给就是 undefined，JSON 直接丢掉，
  // 于是下游页面名称列全是"—"。
  const nm = s.name || sorted.at(-1)?.sc_name || sorted.at(-1)?.name || null;
  writeFileSync(
    join(OUT_DIR, `${s.code}.json`),
    JSON.stringify(
      {
        symbol: s.code,
        name: nm,
        stock_type: s.type,
        period: PERIOD,
        fetched_at: new Date().toISOString(),
        ktype: CFG.ktype,
        autype: 1,
        // volume 已按此精度还原（真实成交量 = 接口原值 / 10^volume_precision）
        volume_precision: volumePrecision,
        count: sorted.length,
        first_date: sorted.at(0)?.date ?? null,
        last_date: sorted.at(-1)?.date ?? null,
        // 日内周期用 time_key 定位首末根（date 只到「天」）
        first_time: sorted.at(0)?.time_key ?? null,
        last_time: sorted.at(-1)?.time_key ?? null,
        bars: sorted,
      },
      null,
      2
    )
  );
  return sorted;
}

// ---------------------------------------------------------------- 标的清单
// **L1 不认识任何一方的清单。** 抓哪些票由调用方通过 --list 传进来。
//
// 为什么（2026-12-05）：原来这里硬编码读交易线的 symbols.json，
// 于是 L1 知道了"交易线把清单放在哪"——复盘线要抓数时就得借用交易线的清单，
// 两条线因此被绑在一起。清单是各线的意图，L1 只该回答"你点的这些，我抓"。
//
//   --list <path>   标的清单 JSON，形如 {"symbols":[{"code":"US.SPY",...}]}
//                   不传则报错：没有清单就不知道抓谁，不许猜。
const LIST_FILE = arg('list', '');
if (!LIST_FILE) {
  throw new Error('缺少 --list <清单文件>。抓哪些标的是调用方的决定，L1 不替你选。');
}
const listPath = isAbsolute(LIST_FILE) ? LIST_FILE : join(ROOT, LIST_FILE);
if (!existsSync(listPath)) throw new Error(`缺少清单文件 ${listPath}`);
let symbols = JSON.parse(readFileSync(listPath, 'utf8')).symbols;
if (!Array.isArray(symbols) || symbols.length === 0) {
  throw new Error(`清单 ${listPath} 里没有 symbols，拒绝空跑`);
}
if (ONLY) symbols = symbols.filter((s) => ONLY.includes(s.code));
if (TYPES) symbols = symbols.filter((s) => TYPES.includes(s.type));

// ---------------------------------------------------------------- 完整性检查（--check）
// 纯本地：不连网络、不消耗任何额度、不写任何文件。
// 以「该周期里最新的那一天」为基准，把每个标的分成 完整 / 落后 / 缺失。
// ⚠️ 基准取自数据本身 —— 如果**所有**标的都停在上周，它也会显示「完整」，
//    所以要同时看一眼「最新」那一列对不对。
if (flag('check')) {
  const fmt = (name, v) => {
    if (v == null) return '—';
    if (!PERIODS[name].intraday) return String(v);
    return new Date(v).toISOString().slice(0, 16).replace('T', ' ') + 'Z';
  };

  // ⚠️ 基准必须**按市场**取 —— 各市场交易日历不同：
  //    加密 7×24（周末照样跑）、A股国庆休市、美股正常。
  //    混在一起比，会被加密顶到「今天」，其他市场全成假警报。
  const byMarket = new Map();
  for (const s of symbols) {
    const m = s.code.split('.')[0];
    if (!byMarket.has(m)) byMarket.set(m, []);
    byMarket.get(m).push(s);
  }
  const markets = [...byMarket.keys()].sort();

  console.log(`标的清单 ${symbols.length} 只 | ${markets.length} 个市场（--only / --types 已生效）\n`);
  console.log('周期   市场   实有/应有    最新               完整   落后   缺失');

  for (const [name, cfg] of Object.entries(PERIODS)) {
    const dir = klineDir(name);
    for (const mkt of markets) {
      const rows = byMarket.get(mkt).map((s) => {
        const f = join(dir, `${s.code}.json`);
        if (!existsSync(f)) return { code: s.code, state: 'missing' };
        try {
          const d = JSON.parse(readFileSync(f, 'utf8'));
          const key = cfg.intraday ? d.last_time : d.last_date;
          const n = Array.isArray(d.bars) ? d.bars.length : 0;
          return key == null ? { code: s.code, state: 'missing' }
            : { code: s.code, key, n };
        } catch {
          return { code: s.code, state: 'missing' };
        }
      });

      const have = rows.filter((r) => r.key != null);
      // 基准取**众数**，不取最大值 —— 少数品种带盘前/盘后数据（时间戳更晚），
      // 用最大值当基准会把绝大多数正常标的误判成「落后」。
      const counts = new Map();
      for (const r of have) counts.set(r.key, (counts.get(r.key) ?? 0) + 1);
      let latest = null;
      let best = -1;
      for (const [k, n] of counts) {
        if (n > best) {
          best = n;
          latest = k;
        }
      }
      const complete = have.filter((r) => r.key >= latest).length;
      const behind = have.filter((r) => r.key < latest);
      const missing = rows.filter((r) => r.state === 'missing');

      console.log(
        `${name.padEnd(7)}${mkt.padEnd(7)}${String(have.length).padStart(4)}/${String(rows.length).padEnd(5)}` +
          `${fmt(name, latest).padEnd(19)}${String(complete).padStart(4)}` +
          `${String(behind.length).padStart(7)}${String(missing.length).padStart(7)}`
      );

      if (missing.length) {
        const list = missing.map((r) => r.code).slice(0, 20).join(' ');
        console.log(`  缺失(${missing.length}): ${list}${missing.length > 20 ? ` …+${missing.length - 20}` : ''}`);
      }
      if (behind.length && behind.length <= 8) {
        console.log(`  落后: ${behind.map((r) => `${r.code}(${fmt(name, r.key)})`).join(' ')}`);
      }
      // 根数够不够：数据"完整"不等于"够算"。EMA(89) 要 ~300 根才收敛，
      // pct250 要 250 根。不足就明说，别等到指标全是 None 才发现。
      const want = cfg.barsDefault ?? 0;
      const short = want ? have.filter((r) => (r.n ?? 0) < want) : [];
      if (short.length) {
        const least = Math.min(...have.map((r) => r.n ?? 0));
        console.log(`  根数不足(<${want}): ${short.length} 只，最少 ${least} 根` +
          `  ${short.map((r) => `${r.code}(${r.n})`).slice(0, 8).join(' ')}`);
      }
    }
  }

  console.log('\n补齐：node l1-base/futu-rest/kline.mjs --list <清单> --period <weekly|daily|4h|2h|60m|30m>');
  process.exit(0);
}

await syncTime();

// ---------------------------------------------------------------- 交易日闸门
const markets = [...new Set(symbols.map((s) => s.code.split('.')[0]))];
const latestTradingDay = {};
for (const m of markets) {
  const r = await apiGet('/api/v1.0/quote/trading-days', { market: m, start: daysAgoISO(45), end: todayISO() });
  latestTradingDay[m] = r.ret_code === 0 && r.data?.trading_days?.length ? r.data.trading_days.at(-1).time : null;
  await sleep(GAP_MS);
}
console.log(`交易日闸门: ${markets.map((m) => `${m}=${latestTradingDay[m] ?? 'n/a'}`).join('  ')}`);
console.log(
  `周期 ${CFG.label}(${PERIOD}) | 标的 ${symbols.length} 只 | 全量 ${BARS} 根 | 间隔 ${GAP_MS}ms\n`
);

// ---------------------------------------------------------------- 主循环
const manifest = [];
const stat = { new: 0, refreshed: 0, unchanged: 0, failed: 0 };
const startedAt = Date.now();

for (const [i, s] of symbols.entries()) {
  const tag = `[${String(i + 1).padStart(4)}/${symbols.length}] ${s.code.padEnd(14)}`;
  const existing = loadExisting(s.code);
  const gate = latestTradingDay[s.code.split('.')[0]];

  if (BUDGET_S && (Date.now() - startedAt) / 1000 > BUDGET_S) {
    console.log(`\n⏱ 达到时间预算 ${BUDGET_S}s，提前结束（再次运行自动续拉）`);
    break;
  }

  // ① 闸门：已到最近交易日 **且最后一根不是「标的市场今天」** → 0 请求。
  //    必须用标的市场本地日期（见 time_zone），不能用本机日期，否则港股白天跑美股会误跳过。
  const tzMin = existing?.bars?.at(-1)?.time_zone ?? 0;
  const marketToday = new Date(Date.now() + tzMin * 60_000).toISOString().slice(0, 10);
  const lastISO = existing ? ymdToISO(existing.last_date) : null;
  if (existing && gate && lastISO < marketToday && lastISO >= gate) {
    stat.unchanged++;
    manifest.push({ ...s, action: 'unchanged', count: existing.count, last: existing.last_date });
    process.stdout.write(`${tag} · 已最新\n`);
    continue;
  }

  try {
    const r = await pull(s.code);
    if (!r.ok) throw new Error(r.error);

    // 残缺守卫：接口可能提前返回空页/部分页（pull 在 list.length===0 时 break）。
    // 已有文件比这次拉回的多 ⇒ 全量覆盖会把好数据写坏，判失败、不写盘。
    // 新标的没有 existing，按"有多少算多少"照常写（CONVENTIONS 6.3）。
    // 阈值取 min(existing.count, BARS_MAX)=370：历史遗留超限文件（如 383 根）本来就该裁到 370；
    // --bars 调小也不许覆盖掉已有历史（它是上限，不是删历史的开关）。
    if (existing && r.bars.size < Math.min(existing.count ?? 0, BARS_MAX)) {
      throw new Error(`本次只拉回 ${r.bars.size} 根，已有 ${existing.count} 根，拒绝覆盖`);
    }

    const sorted = save(s, r.bars, r.volumePrecision);
    const action = existing ? 'refreshed' : 'new';
    stat[action]++;
    manifest.push({ ...s, action, count: sorted.length, last: sorted.at(-1)?.date, pages: r.pages });
    process.stdout.write(`${tag} ✓ ${action.padEnd(13)} ${String(sorted.length).padStart(6)} 根 / ${r.pages} 页\n`);
  } catch (e) {
    stat.failed++;
    manifest.push({ ...s, action: 'failed', error: e.message });
    process.stdout.write(`${tag} ✗ ${e.message}\n`);
  }

  await sleep(GAP_MS);
}

// ---------------------------------------------------------------- 汇总
writeFileSync(
  join(OUT_DIR, '_manifest.json'),
  JSON.stringify(
    { fetched_at: new Date().toISOString(), period: PERIOD, ktype: CFG.ktype, bars: BARS, latest_trading_day: latestTradingDay, stat, items: manifest },
    null,
    2
  )
);

console.log(
  `\n完成: 新标的 ${stat.new} | 全量刷新 ${stat.refreshed} | 已最新 ${stat.unchanged} | 失败 ${stat.failed}`
);
