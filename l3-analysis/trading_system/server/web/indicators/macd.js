/* 指标模块：MACD 副图。
 *
 * 数据取 seriesLevel.indicators.macd —— L2 缠论引擎同一次 compute_with_zs 算出的
 * dif/dea/hist（TA-Lib 12/26/9，柱 = 2×(DIF−DEA)），与 bars 等长，预热期 null。
 * 本文件不做任何口径换算、不在前端另算公式：只把数据翻成副图规格（柱 + 两条线）；
 * 颜色只写 style.css 的 CSS 变量名。算不出（error）返回 null，不画假柱。
 */
(function () {
  "use strict";

  window.LadderChart.registerIndicator({
    id: "macd",
    name: "MACD",
    build: function () { return []; },   // 不在主图画图元：MACD 走独立副图 pane
    pane: function (seriesLevel) {
      var data = seriesLevel && seriesLevel.indicators && seriesLevel.indicators.macd;
      if (!data || data.error) return null;
      return {
        id: "macd",
        hist: { values: data.hist || [], upColor: "--up", downColor: "--down" },
        lines: [
          { values: data.dif || [], color: "--macd-dif", width: 1 },
          { values: data.dea || [], color: "--macd-dea", width: 1 }
        ]
      };
    }
  });
})();
