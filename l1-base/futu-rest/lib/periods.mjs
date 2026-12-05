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
// winDefault 是旧的时间窗口参数，`--bars 0` 时才用它。
export const PERIODS = {
  daily: { ktype: 2, label: '日线', intraday: false, winArg: 'years', winDefault: 2, barsDefault: 370 },
  '30m': { ktype: 8, label: '30分钟', intraday: true, winArg: 'months', winDefault: 3, barsDefault: 370 },
  '60m': { ktype: 9, label: '60分钟', intraday: true, winArg: 'months', winDefault: 3, barsDefault: 370 },
  '2h': { ktype: 14, label: '2小时', intraday: true, winArg: 'months', winDefault: 3, barsDefault: 370 },
  '4h': { ktype: 15, label: '4小时', intraday: true, winArg: 'months', winDefault: 3, barsDefault: 370 },
  weekly: { ktype: 3, label: '周线', intraday: false, winArg: 'years', winDefault: 2, barsDefault: 370 },
};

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
