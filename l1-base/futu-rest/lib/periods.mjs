// 周期定义的**唯一出处**。
//
// kline.mjs / validate.mjs / 以后的脚本都从这里读 ——
// 别各自维护一份，否则加周期时必然有一处忘了改（validate 只查 daily 就是这么来的）。
//
// ktype 是富途的 K 线类型编号；intraday 决定「去重/排序键」用哪个字段。

// barsDefault = 每个周期抓多少根（**按根数**，不按时间窗口）。
// 370 的依据（2026-12-06，纯数学，不是拍的）：
//   · 黄梯 EMA(89) 首值取 x[0]，误差按 (1-2/90)^m 衰减；
//     m=370 时残留 0.025%，m=205 时 1%，m=90 时 13% —— 90 根根本不够。
//   · 蓝梯 EMA(24) / CD 的 MACD(26) 在 100 根内就收敛到 0.1%。
//   · pct250 需要 250 根。
//   取三者最大并留余量 -> 370（也是接口单页上限，正好一次请求）。
// **所有周期都是 370，一页。不许按周期调大**（调大只会多一页、多一次请求）。
//
// **六个周期的抓数方式完全一致**：同样 370 根、同样的翻页停止条件、都不设时间窗口。
// 没有"周线看 2 年、分钟线看 3 个月"这种按周期各设一套窗口的做法——
// 那会让六个周期变成六套抓数规则，改一处漏五处。
// **富途支持的周期枚举**（数据商事实，不是我们的选择）。
//
// 来源与实测：
//   · 文档枚举（`docs/archive/富途资料/富途数据通道说明.md`）：
//     1=1分 6=5分 7=15分 8=30分 9=60分 14=120分 2=日 3=周 4=月
//   · 实测补充：4h 用的是 ktype 15（文档没列，但 `_manifest.json` 里是 15，
//     抓回来的数据正常）。以磁盘上的 manifest 为准。
//
// **这张表是完整的枚举，不是"我们要用哪些"。** 加一个周期时：
//   · 富途本来就支持（在这张表里）→ 什么都不用改，直接在 extraPeriods 里写
//   · 富途新增了类型 → 这里加一行，仅此而已
// 不在这个枚举里的名字，富途抓不到——`kline.mjs` 会报"未知周期"。
export const FUTU_KTYPE = {
  '1m': 1, '5m': 6, '15m': 7, '30m': 8, '60m': 9,
  '2h': 14, '4h': 15,
  daily: 2, weekly: 3, monthly: 4,
};

// 从周期名推导展示/行为属性。**不写死每个周期的配置**——
// 名字里已经含有"多少分钟"，`intraday` 由它推出来。
//
// 为什么不再给每个周期手写一行 {ktype, label, intraday}：
// 那样加 5m 要改代码，而 5m 只是"富途支持的一个类型"，属于数据不是逻辑。
// 现在加周期只加 FUTU_KTYPE 一行（富途新增类型时），
// 或者什么都不用加（富途早就支持、只是我们之前没用）。
function describe(name) {
  const ktype = FUTU_KTYPE[name];
  if (ktype == null) return null;
  // 日/周/月是"按天以上"的周期，没有盘中切分；其余都是盘中周期
  const intraday = !['daily', 'weekly', 'monthly'].includes(name);
  return {
    ktype,
    intraday,
    label: labelOf(name),
    barsDefault: 370,
  };
}

function labelOf(name) {
  if (name === 'daily') return '日线';
  if (name === 'weekly') return '周线';
  if (name === 'monthly') return '月线';
  if (name.endsWith('m')) return name.slice(0, -1) + '分钟';
  if (name.endsWith('h')) return name.slice(0, -1) + '小时';
  return name;
}

// **所有富途支持的周期**，按枚举生成。加类型只改 FUTU_KTYPE。
export const PERIODS = Object.fromEntries(
  Object.keys(FUTU_KTYPE).map((name) => [name, describe(name)])
);

export const PERIOD_NAMES = Object.keys(PERIODS);

/**
 * 去重 / 排序键。
 *
 * 日线用 `date`；**分钟线必须用 `time_key`** —— 同一天有多根，
 * 用 `date` 判递增会满屏误报，去重还会把一天压成一根。
 */
export function barKeyFn(period) {
  const { intraday } = PERIODS[period];
  return (bar) => (intraday ? bar.time_key : bar.date);
}
