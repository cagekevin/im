/* 指标模块：蓝梯+CD（从原 chart.js 迁出；PLAN-31）。
 *
 * 只做「数据 → 通用图元」：数据取 seriesLevel.indicators.ladder；
 * 颜色/宽度/位置与原 chart.js 里的硬编码逐项一致（颜色仍是 css 变量）。
 */
(function () {
  "use strict";

  // 数组 → 折线图元；null 处断开成独立线段（保持原 drawLadder 的断线语义）。
  function pushSeries(layers, arr, color, width, alpha, stage) {
    if (!Array.isArray(arr)) return;
    var seg = [];
    function flush() {
      if (seg.length > 1) {
        layers.push({
          kind: "line", points: seg, color: color, width: width,
          alpha: alpha, dash: "solid", stage: stage
        });
      }
      seg = [];
    }
    for (var i = 0; i < arr.length; i++) {
      var v = arr[i];
      if (v === null || v === undefined) { flush(); continue; }
      seg.push({ i: i, price: v });
    }
    flush();
  }

  window.LadderChart.registerIndicator({
    id: "ladder",
    name: "蓝梯+CD",
    build: function (seriesLevel) {
      var data = (seriesLevel && seriesLevel.indicators &&
                  seriesLevel.indicators.ladder) || {};
      var bars = (seriesLevel && seriesLevel.bars) || [];
      var layers = [];

      // 黄梯在蜡烛下、蓝梯在蜡烛上（与原 chart.js 绘制顺序一致）
      pushSeries(layers, data.yellowUpper, "--yellow", 1.1, 0.75, "under");
      pushSeries(layers, data.yellowLower, "--yellow", 1.1, 0.45, "under");
      pushSeries(layers, data.blueUpper, "--blue", 1.4, 1, "over");
      pushSeries(layers, data.blueLower, "--blue", 1.1, 0.65, "over");

      // CD 买入/卖出徽标：后端给的是 ts 列表，按图上 bars 的 ts 对齐到 bar 下标
      var tsToI = {};
      for (var i = 0; i < bars.length; i++) tsToI[bars[i].ts] = i;
      (data.cdBuy || []).forEach(function (ts) {
        var idx = tsToI[ts];
        if (idx === undefined) return;
        layers.push({
          kind: "tag", i: idx, anchor: "below", text: "买入",
          bgColor: "--up", textColor: "--white",
          width: 28, height: 15, radius: 5, stage: "over"
        });
      });
      (data.cdSell || []).forEach(function (ts) {
        var idx = tsToI[ts];
        if (idx === undefined) return;
        layers.push({
          kind: "tag", i: idx, anchor: "above", text: "卖出",
          bgColor: "--down", textColor: "--white",
          width: 28, height: 15, radius: 5, stage: "over"
        });
      });
      return layers;
    }
  });
})();
