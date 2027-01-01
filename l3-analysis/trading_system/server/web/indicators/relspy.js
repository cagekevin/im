/* 相对SPY指标：数据取 seriesLevel.indicators.relspy（各周期后端都算）。
 * 只做「数据 → 通用副图规格」：主图不叠线，副图一条橙线 + 蓝点 marker；
 * 颜色与样式交给 chart.js / tokens.css，不在这里硬编码。
 */
(function () {
  "use strict";
  window.LadderChart.registerIndicator({
    id: "relspy",
    name: "相对SPY",
    build: function () { return []; },
    pane: function (seriesLevel) {
      var data = seriesLevel && seriesLevel.indicators && seriesLevel.indicators.relspy;
      if (!data || data.error || !Array.isArray(data.line)) return null;
      var hasValue = data.line.some(function (v) { return v != null && Number.isFinite(Number(v)); });
      if (!hasValue) return null;
      var bars = seriesLevel.bars || [];
      var tsToI = {};
      for (var i = 0; i < bars.length; i++) tsToI[bars[i].ts] = i;
      var markers = (data.blueDots || []).map(function (ts) {
        return tsToI[ts];
      }).filter(function (i) { return i !== undefined; }).map(function (i) {
        return { i: i, color: "--relspy-blue-dot" };
      });
      return {
        id: "relspy",
        lines: [{
          values: data.line,
          color: "--relspy-line",
          width: 2,
          fitVisible: true,
          markers: markers
        }]
      };
    }
  });
})();
