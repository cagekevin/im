/* 股票筛选器视图（L3 · 只显示不判断）。
 *
 * 从 app.js 拆出的独立视图（PLAN-27 §3.5）。状态模型照搬对方 stock-screener：
 * canonical expression 为唯一状态，draft/committed 双层，预设=快照，
 * 快捷层读写 required.conditions、高级弹窗读写 groups/group_join，共享同一 draft。
 * 本文件零计算、零字段映射：筛选在服务端 scanner_expr，公共工具经 window.APP 取用。
 */
(function () {
  "use strict";

  var APP = window.APP;
  if (!APP) {
    var view = document.getElementById("view");
    if (view) view.textContent = "筛选器加载失败：公共层未就绪";
    return;
  }
  var h = APP.h, clear = APP.clear, api = APP.api, post = APP.post;
  var openModal = APP.openModal, pct = APP.pct, num = APP.num;
  var isMissing = APP.isMissing, shortSym = APP.shortSym, linkTo = APP.linkTo;

  // 模块级单例：一屏只有一个筛选器视图。
  var S = {
    boot: null, static: !!APP.STATIC,
    activePresetId: null, presetSnapshot: null,
    draft: null, committed: null,
    sortBy: null, sortOrder: "desc",
    result: null,
    columnMeta: null,      // column(snake) -> {camel, kind, label, available, group}
    // 默认全收起：首屏直接看到结果表（对方形态；展开是例外，不是常态）。
    collapsed: { fundamental: true, technical: true, rating: true },
    filtersOpen: false,    // Filters 整块默认收起（对方形态）
    commitTimer: null      // 300ms 防抖（照搬对方 useScanResultsController）
  };

  var COMMIT_DELAY = 300;

  function scheduleCommit() {
    if (S.commitTimer !== null) clearTimeout(S.commitTimer);
    S.commitTimer = setTimeout(function () {
      S.commitTimer = null;
      run().catch(showFatal);
    }, COMMIT_DELAY);
  }

  var GROUPS = [
    { id: "fundamental", label: "基本面" },
    { id: "technical", label: "技术面" },
    { id: "rating", label: "评级 / 评分" }
  ];

  // 预设中文展示名：按 id 映射，只改显示、不改对方原样搬运的预设定义。
  var PRESET_CN = {
    minervini: "米勒维尼趋势", canslim: "CANSLIM", vcp: "VCP 形态",
    blue_dot_leaders: "蓝点龙头", correction_survivors: "抗跌幸存者",
    vol_break: "放量突破", episodic_pivot: "事件拐点", momentum: "动量龙头",
    kell_growth: "凯尔成长", rs_power: "RS 强势", leaders_in_leading_groups: "强势行业龙头",
    new_highs: "新高放量", growth: "成长火箭", tight: "紧致形态", ipo: "新股",
    pocket_pivot: "口袋枢轴", power_trend: "强势趋势", accumulation: "吸筹",
    se_cup_handle: "杯柄形态", se_double_bottom: "双底形态", se_high_tight_flag: "高位紧旗",
    se_first_pullback: "首次回踩", se_three_weeks_tight: "三周紧致",
    se_nr7_inside_day: "NR7 内包日", gainers_4pct: "涨超4%", movers_9m: "9月异动",
    movers_20_weekly: "周涨20%", club_97: "97 俱乐部"
  };
  function presetName(p) { return PRESET_CN[p.id] || p.short_name; }

  // 行业/形态中文展示映射（IBD 分类的中文译名；不改数据源真值）。
  var PATTERN_CN = {
    cup_with_handle: "杯柄", high_tight_flag: "高位紧旗",
    nr7_inside_day: "NR7内包", three_weeks_tight: "三周紧致"
  };
  // 对方 action_state（操作状态）中文映射。仅显示参考，不进我们的判定。
  var ACTION_CN = {
    exit_risk: "退出风险", deteriorating: "恶化中", event_risk: "事件风险",
    extended: "过度延伸", data_limited: "数据不足", setup_ready: "形态就绪",
    watch: "观察"
  };
  var INDUSTRY_CN = {
    "Aerospace/Defense": "航空航天/国防", "Auto Manufacturers": "汽车制造",
    "Banks-Foreign": "外资银行", "Bldg-Heavy Construction": "重型建筑",
    "Chemicals-Specialty": "特种化工", "Comml Svcs-Advertising": "广告服务",
    "Comp Sftwr-Spec Enterprs": "专用企业级软件", "Computer Sftwr-Database": "数据库软件",
    "Computer Sftwr-Design": "设计软件", "Computer Sftwr-Desktop": "桌面软件",
    "Computer Sftwr-Edu/Media": "教育/媒体软件", "Computer Sftwr-Enterprse": "企业级软件",
    "Computer Sftwr-Financial": "金融软件", "Computer Sftwr-Security": "安全软件",
    "Computer-Data Storage": "数据存储", "Computer-Hardware/Perip": "计算机硬件/外设",
    "Computer-Integrated Syst": "集成系统", "Computer-Networking": "网络设备",
    "Computer-Tech Services": "技术服务", "Diversified Operations": "多元经营",
    "Elec-Contract Mfg": "电子代工", "Elec-Semicondctor Fablss": "无晶圆半导体",
    "Elec-Semiconductor Equip": "半导体设备", "Elec-Semiconductor Mfg": "半导体制造",
    "Electrical-Power/Equipmt": "电力设备", "Electronic-Parts": "电子元件",
    "Energy-Alternative/Other": "替代能源", "Finance-Consumer Loans": "消费信贷",
    "Finance-CrdtCard/PmtPr": "信用卡/支付", "Finance-ETF / ETN": "ETF/ETN",
    "Finance-Invest Bnk/Bkrs": "投资银行/券商", "Finance-Investment Mgmt": "投资管理",
    "Financial Svcs-Specialty": "特色金融服务", "Group not available": "无行业分组",
    "Internet-Content": "互联网内容", "Internet-Network Sltns": "网络解决方案",
    "Leisure-Movies & Related": "影视娱乐", "Machinery-Gen Industrial": "通用工业机械",
    "Media-Diversified": "多元媒体", "Media-Radio/Tv": "广播电视",
    "Medical-Biomed/Biotech": "生物医药", "Medical-Diversified": "多元医疗",
    "Medical-Ethical Drugs": "处方药", "Medical-Systems/Equip": "医疗系统/设备",
    "Metal Proc & Fabrication": "金属加工", "Mining-Gold/Silver/Gems": "金银宝石采矿",
    "Mining-Metal Ores": "金属矿采", "Retail-Internet": "互联网零售",
    "Retail-Major Disc Chains": "大型折扣连锁", "Retail/Whlsle-Bldg Prds": "建材零售/批发",
    "Telecom Svcs-Cable/Satl": "有线/卫星通信", "Telecom Svcs-Wireless": "无线通信",
    "Telecom-Consumer Prods": "电信消费产品", "Telecom-Fiber Optics": "光纤",
    "Telecom-Infrastructure": "电信基础设施", "Utility-Electric Power": "电力"
  };
  function cn(map, v) {
    if (v === null || v === undefined || v === "") return "—";
    return map[v] || String(v);   // 未收录的原样显示，不伪造
  }

  function clone(v) {
    if (typeof structuredClone === "function") return structuredClone(v);
    return JSON.parse(JSON.stringify(v));
  }
  function stableKey(v) { return JSON.stringify(v); }
  function emptyExpression() {
    return { expression_version: 1,
             required: { id: "required", name: "Always require", match: "all",
                         enabled: true, conditions: [] },
             group_join: "any", groups: [] };
  }
  function condsOf(expr) {
    return (expr && expr.required && expr.required.conditions) || [];
  }

  function buildColumnMeta(fields) {
    var meta = Object.create(null);
    Object.keys(fields || {}).forEach(function (camel) {
      var rec = fields[camel] || {};
      var col = rec.column;
      if (!col) return;
      // 同一真列被多个 camel 映射时（如 currentPrice/price）取首个，不复制第二份。
      if (!meta[col]) {
        meta[col] = { camel: camel, kind: rec.kind, label: rec.label || col,
                      available: rec.available, group: rec.group || "technical" };
      }
    });
    return meta;
  }
  function fieldLabel(field) {
    var m = S.columnMeta && S.columnMeta[field];
    if (!m) return field;
    return m.label + (m.available === false ? "（无数据）" : "");
  }

  // ---------- 状态 action ----------

  function loadPreset(id) {
    var expr = id && S.boot.presetExpressions
      ? S.boot.presetExpressions[id] : null;
    S.activePresetId = id || null;
    if (expr) {
      S.draft = clone(expr);
      S.presetSnapshot = clone(expr);
      var p = (S.boot.presets || []).filter(function (x) { return x.id === id; })[0];
      S.sortBy = (p && p.sort_by) || "rs_rating";
      S.sortOrder = (p && p.sort_order) || "desc";
    } else {
      S.draft = emptyExpression();
      S.presetSnapshot = clone(S.draft);
      S.sortBy = "rs_rating";
      S.sortOrder = "desc";
    }
    S.committed = clone(S.draft);
    run().catch(showFatal);
  }

  function applyBuilder(next) {
    S.draft.group_join = next.group_join;
    S.draft.groups = clone(next.groups);
    paintMeta();
    run().catch(showFatal);   // 弹窗"应用"是明确动作，立即提交
  }

  function requestSort(field) {
    if (S.sortBy === field) {
      S.sortOrder = S.sortOrder === "desc" ? "asc" : "desc";
    } else {
      S.sortBy = field;
      S.sortOrder = "desc";
    }
    run().catch(showFatal);
  }

  function hasUnsaved() {
    return stableKey(S.draft) !== stableKey(S.presetSnapshot);
  }

  async function run() {
    S.committed = clone(S.draft);
    var d = await post("/api/scanner", {
      presetId: S.activePresetId,
      expression: S.committed,
      sortBy: S.sortBy,
      sortOrder: S.sortOrder
    });
    if (d.error) throw new Error(d.error);
    S.result = d;
    paintResult();
    paintMeta();
    paintActiveChips();
  }

  function showFatal(err) {
    var box = document.getElementById("scanner-result-body");
    if (!box) return;
    clear(box);
    box.appendChild(h("div", "empty", "筛选失败：" + ((err && err.message) || String(err))));
  }

  // ---------- condition 编辑器（快捷层与弹窗共用） ----------

  function fieldOptions(selected) {
    var frag = document.createDocumentFragment();
    Object.keys(S.columnMeta).sort().forEach(function (col) {
      var o = document.createElement("option");
      o.value = col;
      o.textContent = fieldLabel(col);
      if (col === selected) o.selected = true;
      frag.appendChild(o);
    });
    return frag;
  }

  function defaultCond() {
    var cols = Object.keys(S.columnMeta);
    var col = cols.filter(function (c) { return S.columnMeta[c].kind === "range"; })[0] || cols[0];
    if (!col) return null;
    return makeCondFor(col);
  }

  function makeCondFor(col) {
    var kind = S.columnMeta[col].kind;
    if (kind === "boolean") return { kind: "boolean", field: col, value: true };
    if (kind === "categorical") return { kind: "categorical", field: col, values: [], mode: "include" };
    if (kind === "text") return { kind: "text", field: col, pattern: "" };
    return { kind: "range", field: col, min: null, max: null };
  }

  function valueNode(cond, onChange) {
    var kind = cond.kind;
    if (kind === "boolean") {
      var sel = document.createElement("select");
      [["true", "是"], ["false", "否"]].forEach(function (kv) {
        var o = document.createElement("option");
        o.value = kv[0]; o.textContent = kv[1];
        if ((cond.value ? "true" : "false") === kv[0]) o.selected = true;
        sel.appendChild(o);
      });
      sel.onchange = function () { cond.value = sel.value === "true"; onChange(); };
      return sel;
    }
    if (kind === "categorical") {
      var wrap = h("div", "scan-val-wrap");
      var mode = document.createElement("select");
      [["include", "属于"], ["exclude", "不属于"]].forEach(function (kv) {
        var o = document.createElement("option");
        o.value = kv[0]; o.textContent = kv[1];
        if ((cond.mode || "include") === kv[0]) o.selected = true;
        mode.appendChild(o);
      });
      mode.onchange = function () { cond.mode = mode.value; onChange(); };
      var inp = document.createElement("input");
      inp.type = "text";
      inp.value = (cond.values || []).join(",");
      inp.placeholder = "值1,值2";
      inp.onchange = function () {
        cond.values = inp.value.split(",").map(function (x) { return x.trim(); }).filter(Boolean);
        onChange();
      };
      wrap.appendChild(mode); wrap.appendChild(inp);
      return wrap;
    }
    var wrap2 = h("div", "scan-val-wrap");
    if (kind === "text") {
      var t = document.createElement("input");
      t.type = "text";
      t.value = cond.pattern || "";
      t.placeholder = "包含文字";
      t.onchange = function () { cond.pattern = t.value; onChange(); };
      wrap2.appendChild(t);
      return wrap2;
    }
    var lo = document.createElement("input");
    lo.type = "text"; lo.className = "scan-val-num";
    lo.value = isMissing(cond.min) ? "" : String(cond.min);
    lo.placeholder = "最小";
    lo.onchange = function () { cond.min = lo.value === "" ? null : Number(lo.value); onChange(); };
    var hi = document.createElement("input");
    hi.type = "text"; hi.className = "scan-val-num";
    hi.value = isMissing(cond.max) ? "" : String(cond.max);
    hi.placeholder = "最大";
    hi.onchange = function () { cond.max = hi.value === "" ? null : Number(hi.value); onChange(); };
    wrap2.appendChild(lo); wrap2.appendChild(h("span", "scan-val-sep", "~")); wrap2.appendChild(hi);
    return wrap2;
  }

  function condRow(cond, conds, onChange, onDelete) {
    var row = h("div", "scan-cond-row");
    var fs = document.createElement("select");
    fs.appendChild(fieldOptions(cond.field));
    fs.onchange = function () {
      var next = makeCondFor(fs.value);
      var idx = conds.indexOf(cond);
      if (idx >= 0) conds[idx] = next;
      onChange(true);   // 字段切换 → 整块重绘（kind 变了，值控件要换）
    };
    row.appendChild(fs);
    row.appendChild(valueNode(cond, function () { onChange(false); }));
    if (onDelete) {
      var del = h("button", "btn-ghost", "×");
      del.type = "button";
      del.title = "删除条件";
      del.onclick = onDelete;
      row.appendChild(del);
    }
    return row;
  }

  function condList(conds, onChange, removeFrom) {
    var box = h("div", "scan-cond-list");
    var owner = removeFrom || conds;   // 显示子集时，删除要作用于原数组
    conds.forEach(function (cond) {
      box.appendChild(condRow(cond, owner, onChange, function () {
        var idx = owner.indexOf(cond);
        if (idx >= 0) owner.splice(idx, 1);
        onChange(true);
      }));
    });
    if (!conds.length) box.appendChild(h("div", "scan-hint", "尚未添加条件（不过滤，显示全部清单票）"));
    return box;
  }

  // ---------- 渲染：快捷层 / 元信息 / 结果 ----------

  function paintRequired() {
    var host = document.getElementById("scanner-required");
    if (!host) return;
    clear(host);

    var conds = S.draft.required.conditions;
    var badge = document.getElementById("scanner-filter-count");
    if (badge) { clear(badge); if (conds.length) badge.appendChild(h("span", "scan-active-badge", conds.length)); }

    GROUPS.forEach(function (g) {
      // 本段的条件（按字段 group 归属）；字段可能是未知列，归 technical 兜底。
      var mine = conds.filter(function (c) {
        var m = S.columnMeta[c.field];
        return (m ? m.group : "technical") === g.id;
      });
      var box = h("div", "scan-fgroup");
      var head = h("div", "scan-fgroup-head");
      var icon = g.id === "fundamental" ? "▤" : (g.id === "technical" ? "⌁" : "★");
      head.appendChild(h("span", "scan-fgroup-icon", icon));
      head.appendChild(h("span", "scan-fgroup-title", g.label));
      if (mine.length) head.appendChild(h("span", "scan-active-badge", mine.length + " 项"));
      var caret = h("span", "scan-fgroup-caret", S.collapsed[g.id] ? "⌄" : "⌃");
      head.appendChild(caret);
      head.onclick = function () { S.collapsed[g.id] = !S.collapsed[g.id]; paintRequired(); };
      box.appendChild(head);

      if (!S.collapsed[g.id]) {
        var body = h("div", "scan-fgroup-body");
        // 本段条件就地改引用；值变化/增删都 300ms 防抖提交（对方口径）。
        body.appendChild(condList(mine, function () { paintRequired(); scheduleCommit(); }, conds));
        var add = h("button", "btn", "+ 加 " + g.label + " 条件");
        add.type = "button";
        add.onclick = function () {
          var cols = Object.keys(S.columnMeta).filter(function (col) {
            return S.columnMeta[col].group === g.id;
          });
          if (!cols.length) return;
          var col = cols.filter(function (c) { return S.columnMeta[c].kind === "range"; })[0] || cols[0];
          var c = makeCondFor(col);
          conds.push(c);
          S.collapsed[g.id] = false;
          paintRequired();
          scheduleCommit();
        };
        body.appendChild(add);
        box.appendChild(body);
      }
      host.appendChild(box);
    });
  }

  function paintActiveChips() {
    var host = document.getElementById("scanner-active");
    if (!host) return;
    clear(host);
    var conds = S.draft.required.conditions;
    if (!conds.length) return;
    host.appendChild(h("span", "scan-active-label", "已启用："));
    conds.forEach(function (c) {
      var chip = h("span", "scan-chip", fieldLabel(c.field) + " " + condText(c));
      var x = h("button", "btn-ghost", "×");
      x.type = "button";
      x.onclick = function () {
        var idx = conds.indexOf(c);
        if (idx >= 0) conds.splice(idx, 1);
        paintRequired(); paintActiveChips();
        scheduleCommit();
      };
      chip.appendChild(x);
      host.appendChild(chip);
    });
  }

  function paintMeta() {
    var host = document.getElementById("scanner-meta");
    if (!host) return;
    clear(host);
    var total = (S.result && S.result.total) || 0;
    var scanned = (S.result && S.result.scanned) || 0;
    var big = h("div", "scan-count");
    big.appendChild(h("span", "scan-count-num", String(total)));
    big.appendChild(h("span", "scan-count-unit", " 只命中 · 共扫描 " + scanned + " 只"));
    var activePreset = (S.boot && S.boot.presets || []).filter(function (p) {
      return p.id === S.activePresetId;
    })[0];
    var name = activePreset ? presetName(activePreset) : "自定义筛选";
    big.appendChild(h("span", "scan-count-preset",
      name + (hasUnsaved() ? " [已修改]" : "") + " · 数据 " + ((S.result && S.result.asOf) || "—")));
    host.appendChild(big);
  }

  // 价格迷你走势：把服务端给的收盘数组映射成 SVG 折线（纯显示变换，不碰业务）。
  function sparkline(closes, up) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 100 28");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "scan-spark");
    if (!closes || closes.length < 2) return svg;
    var lo = Math.min.apply(null, closes), hi = Math.max.apply(null, closes);
    var span = hi - lo || 1;
    var color = up ? "var(--up)" : "var(--down)";
    var pts = closes.map(function (v, i) {
      var x = (i / (closes.length - 1)) * 100;
      var y = 26 - ((v - lo) / span) * 24;
      return x.toFixed(2) + "," + y.toFixed(2);
    }).join(" ");
    // 面积填充（对方是绿/红面积图，不是细线）：闭合到基线。
    var area = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
    area.setAttribute("points", "0,28 " + pts + " 100,28");
    area.setAttribute("fill", up ? "var(--up-bg)" : "var(--down-bg)");
    svg.appendChild(area);
    var poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    poly.setAttribute("points", pts);
    poly.setAttribute("fill", "none");
    poly.setAttribute("stroke", color);
    poly.setAttribute("stroke-width", "1.6");
    poly.setAttribute("vector-effect", "non-scaling-stroke");
    svg.appendChild(poly);
    return svg;
  }

  // 分数 heatmap 列（对方截图右侧色块）；RS 是数字、不做柱状图。
  var SCORE_COLS = [
    { id: "composite_score", label: "综合", sortable: true },
    { id: "minervini_score", label: "米勒维尼", sortable: true },
    { id: "canslim_score", label: "CANSLIM", sortable: true },
    { id: "ipo_score", label: "新股", sortable: true },
    { id: "custom_score", label: "自定义", sortable: true },
    { id: "volume_breakthrough_score", label: "放量突破", sortable: true },
    { id: "se_setup_score", label: "形态", sortable: true }
  ];

  function sortMark(id) {
    if (S.sortBy !== id) return "";
    return S.sortOrder === "desc" ? " ↓" : " ↑";
  }
  // 分数 heat 分档照搬对方 scoreHeat.js：绿 5 档(60/68/76/84/92)、红 3 档(≤40/27/14)、
  // 40-60 中性；0 表示"算不出"不着色（不是弱分）。颜色本身在 CSS 变量里，这里只给档位类名。
  function heatLevel(v) {
    if (isMissing(v)) return "na";
    var n = Number(v);
    if (Number(n.toFixed(1)) === 0) return "na";   // 0 = 算不出，不着色
    if (n >= 60) {
      var step = [60, 68, 76, 84, 92].filter(function (e) { return n >= e; }).length;
      return "up-" + step;
    }
    if (n <= 40) {
      var dstep = [40, 27, 14].filter(function (e) { return n <= e; }).length;
      return "down-" + dstep;
    }
    return "na";   // 40-60 中性
  }
  function dashOr(v) {
    return (v === null || v === undefined || v === "") ? "—" : String(v);
  }

  function paintResult() {
    var host = document.getElementById("scanner-result-body");
    if (!host) return;
    clear(host);
    var rows = ((S.result && S.result.rows) || []);
    if (!rows.length) { host.appendChild(h("div", "empty", "没有命中的清单票")); return; }

    var wrap = h("div", "tbl-wrap");
    var tbl = h("table", "scan-grid");
    var thead = document.createElement("thead");
    var trh = document.createElement("tr");
    // align 必须与对应 td 一致，否则表头居中、数据右/左对齐，看起来就是"没对齐"。
    function th(label, id, sortable, align) {
      var el = h("th", "scan-th-" + (align || "left"), label + (sortable ? sortMark(id) : ""));
      if (sortable) { el.className += " scan-sortable"; el.onclick = function () { requestSort(id); }; }
      trh.appendChild(el);
    }
    th("标的", "symbol", true, "left");
    th("阶段", "stage", false, "center");
    th("RS 趋势", "rs_rating", true, "center");   // 四档：当前/1M/3M/12M
    th("价格 / 当日", "price_change_1d", true, "left");
    th("概念", "concept", true, "left");    // 服务端 _sort_key 按显示值（顿号连接）排序
    th("行业", "ibd_industry_group", true, "left");
    th("行业排名", "ibd_group_rank", true, "right");
    SCORE_COLS.forEach(function (c) { th(c.label, c.id, c.sortable, "center"); });
    th("形态", "se_pattern_primary", true, "left");
    th("操作状态", "action_state", true, "center");
    th("评级", "rating", false, "center");
    thead.appendChild(trh);
    tbl.appendChild(thead);

    var tbody = document.createElement("tbody");
    rows.forEach(function (r) {
      var tr = document.createElement("tr");

      // SYM：代码 + 公司名（都可点进个股详情，走 linkTo 唯一入口）
      var sym = document.createElement("td");
      sym.className = "scan-sym-cell";
      var symTop = h("div", "scan-sym-top");
      if (r.stage === 2) symTop.appendChild(h("span", "scan-trend", "↗"));
      var codeLink = h("a", "scan-sym-code", shortSym(r.symbol));
      codeLink.href = linkTo("symbol", { symbol: r.symbol });
      symTop.appendChild(codeLink);
      sym.appendChild(symTop);
      var nameLink = h("a", "scan-sym-name", dashOr(r.name));
      nameLink.href = linkTo("symbol", { symbol: r.symbol });
      sym.appendChild(nameLink);
      tr.appendChild(sym);

      // 阶段 Stage：对方 rt-stage-{n} 带底色徽章（2绿/3黄/4红/1·未知灰）
      var stg = document.createElement("td");
      stg.className = "scan-stage-cell";
      var stageBadge = h("span", "scan-stage stage-" + dashOr(r.stage), dashOr(r.stage));
      stg.appendChild(stageBadge);
      tr.appendChild(stg);

      // RS 趋势：当前 / 1M / 3M / 12M 四档（对方柱图我们改成数字，用户定不做柱图）
      var rs = document.createElement("td");
      rs.className = "scan-rs-trend";
      [["rs_rating", ""], ["rs_rating_1m", "1月"], ["rs_rating_3m", "3月"], ["rs_rating_12m", "12月"]].forEach(function (kv) {
        var cell = h("span", "scan-rs-seg" + (kv[1] === "" ? " rt-strong" : ""), dashOr(r[kv[0]]));
        cell.title = kv[1] || "当前";
        rs.appendChild(cell);
      });
      tr.appendChild(rs);

      // 价格：迷你走势图 + 当日涨跌（用 price_change_1d=真实涨幅%，不是 pct_day=百分位）
      var px = document.createElement("td");
      px.className = "scan-price-cell";
      var dayChg = r.price_change_1d;
      var isUp = !isMissing(dayChg) && Number(dayChg) >= 0;
      px.appendChild(sparkline(r.spark, isUp));
      var chg = document.createElement("span");
      // 对方 getGrowthColor：正绿 / ≥-10 黄 / <-10 红
      var chgTone = "muted";
      if (!isMissing(dayChg)) {
        var cv = Number(dayChg);
        chgTone = cv >= 0 ? "good" : (cv >= -10 ? "warn" : "bad");
      }
      chg.className = "scan-chg tone-" + chgTone;
      chg.textContent = pct(dayChg);
      px.appendChild(chg);
      tr.appendChild(px);

      // 概念（清单反查，可能多个）
      var cptTd = document.createElement("td");
      cptTd.className = "scan-text-cell";
      var cpts = Array.isArray(r.concept) ? r.concept : [];
      cptTd.textContent = cpts.length ? cpts.join("、") : "—";
      cptTd.title = cptTd.textContent;
      tr.appendChild(cptTd);
      var indTd = document.createElement("td");
      indTd.className = "scan-text-cell";
      indTd.textContent = cn(INDUSTRY_CN, r.ibd_industry_group);
      indTd.title = dashOr(r.ibd_industry_group);
      tr.appendChild(indTd);

      // GRP 行业排名
      var grp = document.createElement("td");
      var grpTone = "muted";
      if (!isMissing(r.ibd_group_rank)) {
        var gv = Number(r.ibd_group_rank);
        grpTone = gv <= 20 ? "good" : (gv >= 177 ? "bad" : "warn");
      }
      grp.className = "num scan-grp tone-" + grpTone + (grpTone === "good" ? " rt-strong" : "");
      grp.textContent = dashOr(r.ibd_group_rank);
      tr.appendChild(grp);

      // 7 个分数 heatmap 色块（对方：只 composite 粗体 rt-strong，其余默认 400）
      SCORE_COLS.forEach(function (c) {
        var v = r[c.id];
        var td = document.createElement("td");
        td.className = "scan-heat heat-" + heatLevel(v) +
          (c.id === "composite_score" ? " rt-strong" : "");
        td.textContent = isMissing(v) ? "—" : String(Math.round(Number(v) * 10) / 10);
        tr.appendChild(td);
      });

      // 形态
      var pat = document.createElement("td");
      pat.className = "scan-text-cell scan-pattern";
      pat.textContent = cn(PATTERN_CN, r.se_pattern_primary);
      pat.title = dashOr(r.se_pattern_primary);
      tr.appendChild(pat);

      // 操作状态（对方口径，仅供参考；data_limited=对方缺财报日历，算不出显示—）
      var act = document.createElement("td");
      var actTone = "muted";
      if (r.action_state === "exit_risk" || r.action_state === "deteriorating") actTone = "bad";
      else if (r.action_state === "event_risk" || r.action_state === "extended") actTone = "warn";
      else if (r.action_state === "setup_ready") actTone = "good";
      act.className = "scan-action tone-" + actTone;
      act.textContent = r.action_state === "data_limited" ? "—" : cn(ACTION_CN, r.action_state);
      act.title = r.action_state === "data_limited"
        ? "对方财报日历数据缺失，无法判定（非本票问题）"
        : "对方口径，仅供参考，不进我们的判定";
      tr.appendChild(act);

      // 评级 Rate
      var rate = document.createElement("td");
      rate.className = "scan-rating rating-" + String(r.rating || "none").toLowerCase().split(" ").join("-");
      rate.textContent = dashOr(r.rating);
      tr.appendChild(rate);

      tbody.appendChild(tr);
    });
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    host.appendChild(wrap);
  }

  // ---------- 高级弹窗：groups / group_join ----------

  function openBuilder() {
    var next = clone(S.draft);
    var body = h("div", "scan-builder");

    // required 只读展示
    body.appendChild(h("div", "mh-col-head", "始终满足（由快捷条件管理，此处只读）"));
    var req = h("div", "scan-req-readonly");
    var reqConds = condsOf(next);
    if (!reqConds.length) req.appendChild(h("div", "scan-hint", "无"));
    reqConds.forEach(function (c) {
      req.appendChild(h("span", "scan-chip", fieldLabel(c.field) + " " + condText(c)));
    });
    body.appendChild(req);

    // group_join
    var joinWrap = h("div", "scan-join");
    joinWrap.appendChild(h("span", null, "条件组之间："));
    var joinSel = document.createElement("select");
    [["any", "满足任一"], ["all", "全部满足"]].forEach(function (kv) {
      var o = document.createElement("option");
      o.value = kv[0]; o.textContent = kv[1];
      if ((next.group_join || "any") === kv[0]) o.selected = true;
      joinSel.appendChild(o);
    });
    joinSel.onchange = function () { next.group_join = joinSel.value; };
    joinWrap.appendChild(joinSel);
    body.appendChild(joinWrap);

    // groups 卡片
    var groupsBox = h("div", "scan-groups");
    function paintGroups() {
      clear(groupsBox);
      next.groups.forEach(function (g, gi) {
        var card = h("div", "scan-group");
        var head = h("div", "scan-group-head");
        var name = document.createElement("input");
        name.type = "text"; name.value = g.name || ("条件组 " + (gi + 1));
        name.onchange = function () { g.name = name.value; };
        head.appendChild(name);
        var match = document.createElement("select");
        [["all", "组内全部"], ["any", "组内任一"]].forEach(function (kv) {
          var o = document.createElement("option");
          o.value = kv[0]; o.textContent = kv[1];
          if ((g.match || "all") === kv[0]) o.selected = true;
          match.appendChild(o);
        });
        match.onchange = function () { g.match = match.value; };
        head.appendChild(match);
        var dup = h("button", "btn-ghost", "复制");
        dup.type = "button";
        dup.onclick = function () { next.groups.push(clone(g)); paintGroups(); };
        head.appendChild(dup);
        var del = h("button", "btn-ghost", "删除组");
        del.type = "button";
        del.onclick = function () { next.groups.splice(gi, 1); paintGroups(); };
        head.appendChild(del);
        card.appendChild(head);
        card.appendChild(condList(g.conditions, function (redraw) {
          if (redraw) paintGroups();
        }));
        var add = h("button", "btn", "+ 加条件");
        add.type = "button";
        add.onclick = function () {
          var c = defaultCond();
          if (c) { g.conditions.push(c); paintGroups(); }
        };
        card.appendChild(add);
        groupsBox.appendChild(card);
      });
      if (!next.groups.length) groupsBox.appendChild(h("div", "scan-hint", "无自定义条件组"));
    }
    paintGroups();
    body.appendChild(groupsBox);

    var addGroup = h("button", "btn", "+ 加条件组");
    addGroup.type = "button";
    addGroup.onclick = function () {
      next.groups.push({ id: "setup-" + Date.now(), name: "条件组 " + (next.groups.length + 1),
                         match: "all", enabled: true, conditions: [] });
      paintGroups();
    };
    body.appendChild(addGroup);

    openModal("高级组合条件", body, function () {
      // 校验：启用的组必须至少 1 个有效条件，否则抛错阻止关闭（openModal 已处理）。
      for (var i = 0; i < next.groups.length; i++) {
        var g = next.groups[i];
        if (g.enabled !== false && !(g.conditions && g.conditions.length)) {
          throw new Error("条件组「" + (g.name || (i + 1)) + "」还没有条件");
        }
      }
      applyBuilder(next);
    }, "应用");
  }

  function condText(c) {
    if (c.kind === "boolean") return "= " + (c.value ? "是" : "否");
    if (c.kind === "categorical") return (c.mode === "exclude" ? "不属于 " : "属于 ") + (c.values || []).join("/");
    if (c.kind === "text") return "含 " + (c.pattern || "");
    var lo = isMissing(c.min) ? "" : c.min;
    var hi = isMissing(c.max) ? "" : c.max;
    return "[" + lo + ", " + hi + "]";
  }

  // ---------- 入口 ----------

  async function renderScanner() {
    clear(document.getElementById("view"));

    if (S.static) {
      var sec0 = h("section");
      sec0.setAttribute("data-anchor", "scanner");
      sec0.appendChild(h("h2", "sec-title", "股票筛选器"));
      sec0.appendChild(h("div", "empty",
        "静态快照不含筛选数据，筛选器仅在在线模式可用。请打开在线版查看。"));
      document.getElementById("view").appendChild(sec0);
      return;
    }

    S.boot = await api("/api/scanner");
    if (!S.boot || S.boot.error) throw new Error((S.boot && S.boot.error) || "筛选器启动失败");
    S.columnMeta = buildColumnMeta(S.boot.fields);

    var sec = h("section");
    sec.setAttribute("data-anchor", "scanner");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "股票筛选器"));
    sec.appendChild(head);

    // 预设 chip 排（对方形态：横向 chip，带真实命中数，选中高亮）
    var chips = h("div", "scan-chips");
    function presetChip(id, label) {
      var chip = h("button", "scan-chip-btn", label);
      chip.type = "button";
      chip.setAttribute("data-preset", id || "");
      chip.onclick = function () { loadPreset(id); paintChips(); };
      chips.appendChild(chip);
    }
    var counts = S.boot.presetCounts || {};
    presetChip("", "全部股票 (" + (S.boot.total || 0) + ")");
    (S.boot.presets || []).forEach(function (p) {
      presetChip(p.id, presetName(p) + " (" + (counts[p.id] || 0) + ")");
    });
    function paintChips() {
      chips.querySelectorAll("[data-preset]").forEach(function (c) {
        c.classList.toggle("on", c.getAttribute("data-preset") === (S.activePresetId || ""));
      });
    }
    sec.appendChild(chips);

    // 元信息条（计数）——对方是带边框的圆角卡片，大数字
    var meta = h("div", "scan-meta");
    meta.id = "scanner-meta";
    sec.appendChild(meta);

    // Filters：整行卡片；三段条件藏在 ⌄ 里，默认完全不显示（对方形态）
    var cbox = h("div", "scan-conds");
    var fhead = h("div", "scan-fhead");
    fhead.appendChild(h("span", "scan-fhead-icon", "⇄"));
    fhead.appendChild(h("span", "scan-fhead-title", "筛选"));
    var countBadge = h("span", "scan-fhead-count", "");
    countBadge.id = "scanner-filter-count";
    fhead.appendChild(countBadge);
    var builderBtn = h("button", "btn", "高级组合");
    builderBtn.type = "button";
    builderBtn.onclick = openBuilder;
    fhead.appendChild(builderBtn);

    // 右侧：active chips + Reset + 展开三段开关
    var fright = h("div", "scan-fhead-right");
    var active = h("div", "scan-active-row");
    active.id = "scanner-active";
    fright.appendChild(active);
    var resetBtn = h("button", "btn-ghost", "重置");
    resetBtn.type = "button";
    resetBtn.onclick = function () { loadPreset(S.activePresetId); paintChips(); };
    fright.appendChild(resetBtn);
    var toggle = h("button", "scan-expand-btn", "⌄");
    toggle.type = "button";
    toggle.title = "展开/收起筛选条件";
    toggle.onclick = function () {
      S.filtersOpen = !S.filtersOpen;
      toggle.textContent = S.filtersOpen ? "⌃" : "⌄";
      reqWrap.hidden = !S.filtersOpen;
    };
    fright.appendChild(toggle);
    fhead.appendChild(fright);
    cbox.appendChild(fhead);

    var reqWrap = h("div", "scan-filter-body");
    reqWrap.hidden = true;              // 默认收起：首屏只留一行 Filters
    var reqHost = h("div", "scan-cond-list");
    reqHost.id = "scanner-required";
    reqWrap.appendChild(reqHost);
    cbox.appendChild(reqWrap);
    sec.appendChild(cbox);

    // 结果区
    var result = h("div", "scan-result");
    result.id = "scanner-result";
    var resultBar = h("div", "scan-result-bar");
    resultBar.appendChild(h("span", "scan-result-cap", "市值单位：美元"));
    result.appendChild(resultBar);
    var resultBody = h("div", "scan-result-body");
    resultBody.id = "scanner-result-body";
    result.appendChild(resultBody);
    sec.appendChild(result);

    document.getElementById("view").appendChild(sec);

    // 初始：空表达式 = 用 GET 返回的 rows（全部清单票），不额外请求。
    S.activePresetId = null;
    S.draft = emptyExpression();
    S.presetSnapshot = clone(S.draft);
    S.committed = clone(S.draft);
    S.sortBy = "rs_rating";
    S.sortOrder = "desc";
    S.result = S.boot;
    paintChips();
    paintRequired();
    paintActiveChips();
    paintResult();
    paintMeta();
  }

  APP.views = APP.views || {};
  APP.views.scanner = renderScanner;
})();
