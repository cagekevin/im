/* 指标模块：缠论（PLAN-31）。
 *
 * 数据取 seriesLevel.indicators.chanlun —— 形状就是原仓库 cl_data_to_tv_chart 的 9 个键
 * （fxs/bis/xds/zsds/bi_zss/xd_zss/zsd_zss/bcs/mmds），只把 time 换成 bar 下标。
 * 本文件不做任何口径换算：分型/笔/线段/走势段/中枢/背驰/买卖点 的取舍与文字都由 L2 给，
 * 这里只按原仓库 charts.js 的配色与形状翻译成通用图元。
 * 默认可见类别由后端 config/chanlun.json 的 chart_show_* 决定（关掉的类别 L2 返回空数组）。
 */
(function () {
  "use strict";

  function lineLayer(p0, p1, done, color, width) {
    return {
      kind: "line",
      points: [{ i: p0.time, price: p0.price }, { i: p1.time, price: p1.price }],
      color: color, width: width, alpha: 1,
      dash: done ? "solid" : "dotted", stage: "over"
    };
  }

  function zsLayer(z, color, width) {
    // 原仓库 points = [(startTime, zg), (endTime, zd)]
    return {
      kind: "rect",
      i0: z.points[0].time, i1: z.points[1].time,
      priceHigh: z.points[0].price, priceLow: z.points[1].price,
      color: color, width: width,
      fillAlpha: 0.05,              // TV transparency 95 → 填充 5%
      dash: (z.linestyle === "0") ? "solid" : "dotted", stage: "over"
    };
  }

  window.LadderChart.registerIndicator({
    id: "chanlun",
    name: "缠论",
    build: function (seriesLevel) {
      var data = (seriesLevel && seriesLevel.indicators &&
                  seriesLevel.indicators.chanlun) || {};
      if (data.error) return [];    // 算不出：不画假图，菜单里显示原因
      var layers = [];
      var i, a, done;

      // 绘制顺序：分型 → 笔 → 线段 → 走势段 → 各类中枢 → 背驰 → 买卖点（原仓库同序）
      if (Array.isArray(data.fxs)) {
        for (i = 0; i < data.fxs.length; i++) {
          var fx = data.fxs[i];
          layers.push({
            kind: "marker",
            i: fx.points[0].time, price: fx.points[0].price, shape: "circle",
            color: fx.text === "ding" ? "--cl-ding" : "--cl-di",
            stage: "over"
          });
        }
      }
      var lineDefs = [
        ["bis", "--cl-bi", 1],
        ["xds", "--cl-xd", 2],
        ["zsds", "--cl-zsd", 3]
      ];
      for (var li = 0; li < lineDefs.length; li++) {
        var def = lineDefs[li];
        var arr = data[def[0]];
        if (!Array.isArray(arr)) continue;
        for (i = 0; i < arr.length; i++) {
          a = arr[i];
          done = a.linestyle === "0";
          layers.push(lineLayer(a.points[0], a.points[1], done, def[1], def[2]));
        }
      }
      var zsDefs = [
        ["bi_zss", "--cl-bi", 1],
        ["xd_zss", "--cl-xd", 2],
        ["zsd_zss", "--cl-zsd", 2]
      ];
      for (var zi = 0; zi < zsDefs.length; zi++) {
        var zd = zsDefs[zi];
        var zarr = data[zd[0]];
        if (!Array.isArray(zarr)) continue;
        for (i = 0; i < zarr.length; i++) {
          layers.push(zsLayer(zarr[i], zd[1], zd[2]));
        }
      }
      // 背驰：balloon 气泡，底色/边 #D1D4DC、文字 #fccbcd、fontsize 12；
      // TV transparency 70 = 底色 30% 不透明（fillAlpha 0.3），边和文字实心。
      if (Array.isArray(data.bcs)) {
        for (i = 0; i < data.bcs.length; i++) {
          var bc = data.bcs[i];
          layers.push({
            kind: "marker", i: bc.points.time, price: bc.points.price,
            shape: "balloon", text: bc.text,
            color: "--cl-bcs", textColor: "--cl-bc-text",
            fontSize: 12, fillAlpha: 0.3, stage: "over"
          });
        }
      }
      // 买卖点：含 "B" → arrow_up #FA8072；否则 arrow_down #1E90FF；fontsize 12。
      // TV transparency 80 = 文字底色 20% 不透明（textBgAlpha 0.2），箭头/文字实心。
      if (Array.isArray(data.mmds)) {
        for (i = 0; i < data.mmds.length; i++) {
          var mmd = data.mmds[i];
          var isBuy = (mmd.text || "").indexOf("B") >= 0;
          var mColor = isBuy ? "--cl-mmd-up" : "--cl-mmd-down";
          layers.push({
            kind: "marker", i: mmd.points.time, price: mmd.points.price,
            shape: isBuy ? "arrowUp" : "arrowDown",
            text: mmd.text,
            color: mColor, textColor: mColor, textBg: mColor, textBgAlpha: 0.2,
            fontSize: 12, stage: "over"
          });
        }
      }
      return layers;
    }
  });
})();
