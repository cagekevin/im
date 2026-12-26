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
    activeScreenId: null,   // 当前选中的本地形态胶囊（与预设互斥）
    draft: null, committed: null,
    sortBy: null, sortOrder: "desc",
    level: "daily",        // 本地列周期（切周期整屏本地列切换）
    clLevels: [],          // 缠论胶囊选中的周期（按界面高→低顺序；PLAN-32）
    result: null,
    columnMeta: null,      // column(snake) -> {camel, kind, label, available, group}
    // 默认全收起：首屏直接看到结果表（对方形态；展开是例外，不是常态）。
    collapsed: { fundamental: true, technical: true, rating: true, chanlun: true },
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

  // 展示文案全部来自服务端下发的 labels（config/scanner_labels.json），前端零内嵌。
  // label 组名：fields / groups / preset / sePatternPrimary / actionState / ibdIndustryGroup。
  function label(group, v) {
    if (v === null || v === undefined || v === "") return "—";
    var map = (S.labels || {})[group] || {};
    return map[v] || String(v);   // 未收录的原样显示，不伪造
  }
  function presetName(p) {
    var cn = label("preset", p.id);
    return cn === String(p.id) ? (p.short_name || p.id) : cn;
  }
  function defaultSort() { return S.boot.defaultSort; }   // 唯一来源：服务端 boot
  // 枚举值下拉：value 是真实存储值，显示文案从 labels.enum 取（无映射则原样）。
  function enumSelect(values, current, onChange, labelGroup) {
    var sel = document.createElement("select");
    values.forEach(function (v) {
      var o = document.createElement("option");
      o.value = v; o.textContent = label(labelGroup || "enum", v);
      if (current === v) o.selected = true;
      sel.appendChild(o);
    });
    sel.onchange = function () { onChange(sel.value); };
    return sel;
  }
  // 分组渲染图标（纯展示细节）；文案从 labels.groups 取。
  var GROUPS = [
    { id: "fundamental", icon: "▤" },
    { id: "technical", icon: "⌁" },
    { id: "rating", icon: "★" },
    { id: "chanlun", icon: "◎" }
  ];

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
      // 只收可筛选字段：series（如 spark）无 kind，不进筛选下拉（数组不能比较大小）。
      if (!col || !rec.kind) return;
      // 同一真列被多个 camel 映射时（如 currentPrice/price）取首个，不复制第二份。
      if (!meta[col]) {
        // 展示文案从 labels.fields 按 camel 取（字段表不再带 label）；这里只存数据属性。
        meta[col] = { camel: camel, kind: rec.kind,
                      available: rec.available, group: rec.group || "technical" };
      }
    });
    return meta;
  }
  function fieldLabel(field) {
    var m = S.columnMeta && S.columnMeta[field];
    if (!m) return field;
    var txt = label("fields", m.camel);
    return txt + (m.available === false ? "（无数据）" : "");
  }

  // ---------- 状态 action ----------

  function activeScreen() {
    return S.activeScreenId
      ? (S.boot.localScreens || []).filter(function (x) { return x.id === S.activeScreenId; })[0]
      : null;
  }

  function loadPreset(id) {
    var expr = id && S.boot.presetExpressions
      ? S.boot.presetExpressions[id] : null;
    S.activePresetId = id || null;
    S.activeScreenId = null;     // 点预设/全部 → 退出形态胶囊；对方预设全日线，隐藏周期行
    S.clLevels = [];
    syncLevelRow();
    paintClLevels();
    if (expr) {
      S.draft = clone(expr);
      S.presetSnapshot = clone(expr);
      var p = (S.boot.presets || []).filter(function (x) { return x.id === id; })[0];
      S.sortBy = (p && p.sort_by) || defaultSort();
      S.sortOrder = (p && p.sort_order) || "desc";
    } else {
      S.draft = emptyExpression();
      S.presetSnapshot = clone(S.draft);
      S.sortBy = defaultSort();
      S.sortOrder = "desc";
    }
    S.committed = clone(S.draft);
    run().catch(showFatal);
  }

  // 选本地形态胶囊：设表达式 + 按 levelLocked 锁周期 + 跑筛选。
  function loadLocalScreen(id) {
    var prev = activeScreen();
    var scr = (S.boot.localScreens || []).filter(function (x) { return x.id === id; })[0];
    if (!scr) return;
    if (scr.needsLevels) {
      // 缠论任务周期由用户勾：同任务数量时保留已勾的（如买点↔卖点互切），否则清空
      if (!prev || prev.needsLevels !== scr.needsLevels) S.clLevels = [];
    } else {
      S.clLevels = [];
    }
    S.activeScreenId = id;
    S.activePresetId = null;
    S.draft = clone(scr.expression);
    S.presetSnapshot = clone(S.draft);
    S.sortBy = defaultSort();
    S.sortOrder = "desc";
    if (scr.levelLocked) S.level = scr.levelLocked;   // 高开低走强制日线
    syncLevelRow();
    paintClLevels();
    paintLocalScreens();
    paintLevels();
    if (scr.needsLevels && S.clLevels.length !== scr.needsLevels) {
      showClLevelRequirement(scr);
      return;
    }
    run().catch(showFatal);
  }

  // 周期行显隐：只有选中"高点回踩"（levelLocked=null 的本地形态）才显示；
  // 缠论任务的周期行另起一行（scanner-cl-level-row），由用户勾 2/3 个周期。
  function syncLevelRow() {
    var row = document.getElementById("scanner-level-row");
    var clRow = document.getElementById("scanner-cl-level-row");
    var scr = activeScreen();
    var isCl = !!(scr && scr.needsLevels);
    if (row) row.hidden = isCl || !(scr && !scr.levelLocked);
    if (clRow) {
      clRow.hidden = !isCl;
      var needEl = document.getElementById("scanner-cl-level-need");
      if (needEl) {
        needEl.textContent = isCl
          ? ("该任务可选周期数量 : " + scr.needsLevels + "（高→低）")
          : "";
      }
    }
    if (scr && scr.levelLocked) S.level = scr.levelLocked;   // 防御：锁日线的形态永远 daily
  }

  // 周期按钮高亮（模块级，DOM 定位；loadLocalScreen 在渲染外也要调）
  function paintLevels() {
    var row = document.getElementById("scanner-level-row");
    if (!row) return;
    row.querySelectorAll("[data-level]").forEach(function (b) {
      b.classList.toggle("on", b.getAttribute("data-level") === S.level);
    });
  }

  function paintClLevels() {
    var row = document.getElementById("scanner-cl-level-row");
    if (!row) return;
    row.querySelectorAll("[data-cl-level]").forEach(function (b) {
      b.classList.toggle("on", S.clLevels.indexOf(b.getAttribute("data-cl-level")) >= 0);
    });
  }

  // 周期按界面顺序取（高→低），不按点击顺序——照她页面 `.map` 的 DOM 顺序口径
  function collectClLevels() {
    var row = document.getElementById("scanner-cl-level-row");
    if (!row) return [];
    var out = [];
    row.querySelectorAll("[data-cl-level]").forEach(function (b) {
      if (b.classList.contains("on")) out.push(b.getAttribute("data-cl-level"));
    });
    return out;
  }

  function showClLevelRequirement(scr) {
    var box = document.getElementById("scanner-result-body");
    if (box) {
      clear(box);
      box.appendChild(h("div", "empty",
        "该任务可选周期数量 : " + scr.needsLevels +
        "，请在上方「缠论周期」里勾选 " + scr.needsLevels + " 个周期（高→低）"));
    }
  }

  // 形态胶囊高亮（与预设胶囊同一排，按 data-screen 定位）
  function paintLocalScreens() {
    document.querySelectorAll("[data-screen]").forEach(function (b) {
      b.classList.toggle("on", b.getAttribute("data-screen") === (S.activeScreenId || ""));
    });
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
      sortOrder: S.sortOrder,
      level: S.level,
      clLevels: S.clLevels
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
      var sel = enumSelect(["true", "false"], cond.value ? "true" : "false", function (v) {
        cond.value = v === "true"; onChange();
      });
      return sel;
    }
    if (kind === "categorical") {
      var wrap = h("div", "scan-val-wrap");
      var mode = enumSelect(["include", "exclude"], cond.mode || "include", function (v) {
        cond.mode = v; onChange();
      });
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
      head.appendChild(h("span", "scan-fgroup-icon", g.icon));
      head.appendChild(h("span", "scan-fgroup-title", label("groups", g.id)));
      if (mine.length) head.appendChild(h("span", "scan-active-badge", mine.length + " 项"));
      var caret = h("span", "scan-fgroup-caret", S.collapsed[g.id] ? "⌄" : "⌃");
      head.appendChild(caret);
      head.onclick = function () { S.collapsed[g.id] = !S.collapsed[g.id]; paintRequired(); };
      box.appendChild(head);

      if (!S.collapsed[g.id]) {
        var body = h("div", "scan-fgroup-body");
        // 本段条件就地改引用；值变化/增删都 300ms 防抖提交（对方口径）。
        body.appendChild(condList(mine, function () { paintRequired(); scheduleCommit(); }, conds));
        var add = h("button", "btn", "+ 加 " + label("groups", g.id) + " 条件");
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
    var activeScr = activeScreen();
    var name = activeScr ? activeScr.name : (activePreset ? presetName(activePreset) : "自定义筛选");
    var clInfo = (S.result && S.result.clLevels && S.result.clLevels.length)
      ? (" · 缠论 " + S.result.clLevels.join("+") +
         " 快照 " + (S.result.chanlunAsOf || "—"))
      : "";
    big.appendChild(h("span", "scan-count-preset",
      name + (hasUnsaved() ? " [已修改]" : "") +
      " · 外部数据 " + ((S.result && S.result.asOf) || "—") +
      " · 本地周期 " + (S.level || "—") +
      " · 本地数据 " + ((S.result && S.result.localAsOf) || "—") + clInfo));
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

  // 展示列定义（加列/改列唯一入口）。fields 用字段表 camelCase key，经 columnMeta 查真列。
  // 复合列由多个字段在展示层组合；renderer 是固定渲染器名（见 renderCell）。
  var DISPLAY_COLS = [
    { header: "标的",       fields: ["symbol"],                         renderer: "sym",       align: "left",   sort: "symbol" },
    { header: "阶段",       fields: ["stage"],                          renderer: "stage",     align: "center" },
    { header: "RS 趋势",    fields: ["rsRating","rs1m","rs3m","rs12m"],  renderer: "rs",        align: "center", sort: "rs_rating" },
    { header: "价格 / 当日", fields: ["localChg","spark"],               renderer: "price",     align: "left",   sort: "chg" },
    { header: "高点回踩",   fields: ["ema50Retest","ema50Trigger","ema50PullbackAtr","ema50SwingHigh"], renderer: "retest", align: "left", sort: "ema50_trigger" },
    { header: "高开低走",   fields: ["gapFade","gapFadeGapPct","gapFadeClosePos"], renderer: "gapfade", align: "left", sort: "gap_fade_close_pos" },
    { header: "概念",       fields: ["concept"],                        renderer: "concept",   align: "left",   sort: "concept" },
    { header: "行业",       fields: ["ibdIndustryGroup"],               renderer: "text",      align: "left",   sort: "ibd_industry_group" },
    { header: "行业排名",   fields: ["ibdGroupRank"],                   renderer: "grouprank", align: "right",  sort: "ibd_group_rank" },
    { header: "综合",       fields: ["compositeScore"],                 renderer: "score",     align: "center", sort: "composite_score", heat: true },
    { header: "米勒维尼",   fields: ["minerviniScore"],                 renderer: "score",     align: "center", sort: "minervini_score", heat: true },
    { header: "CANSLIM",    fields: ["canslimScore"],                   renderer: "score",     align: "center", sort: "canslim_score", heat: true },
    { header: "新股",       fields: ["ipoScore"],                       renderer: "score",     align: "center", sort: "ipo_score", heat: true },
    { header: "自定义",     fields: ["customScore"],                    renderer: "score",     align: "center", sort: "custom_score", heat: true },
    { header: "放量突破",   fields: ["volBreakthroughScore"],           renderer: "score",     align: "center", sort: "volume_breakthrough_score", heat: true },
    { header: "形态分",     fields: ["seSetupScore"],                   renderer: "score",     align: "center", sort: "se_setup_score", heat: true },
    { header: "形态",       fields: ["sePatternPrimary"],               renderer: "text",      align: "left",   sort: "se_pattern_primary", pattern: true },
    { header: "操作状态",   fields: ["actionState"],                    renderer: "action",    align: "center", sort: "action_state" },
    { header: "评级",       fields: ["rating"],                         renderer: "rating",    align: "center" }
  ];
  function colValue(r, camel) {
    var rec = (S.fields || {})[camel];
    var col = rec ? rec.column : null;
    return col ? r[col] : r[camel];
  }

  function sortMark(id) {
    if (S.sortBy !== id) return "";
    return S.sortOrder === "desc" ? " ↓" : " ↑";
  }
  // 分数 heat 分档照搬对方 scoreHeat.js：绿 5 档(60/68/76/84/92)、红 3 档(≤40/27/14)、
  // 分数热图档位。档位数必须与 CSS --heat-up-1..5 / --heat-down-1..3 一致（PLAN-27 §14.3.1）。
  var HEAT_BANDS = { up: [60, 68, 76, 84, 92], down: [40, 27, 14], neutral: [40, 60] };
  // 40-60 中性；0 表示"算不出"不着色（不是弱分）。颜色本身在 CSS 变量里，这里只给档位类名。
  function heatLevel(v) {
    if (isMissing(v)) return "na";
    var n = Number(v);
    if (Number(n.toFixed(1)) === 0) return "na";   // 0 = 算不出，不着色
    if (n >= HEAT_BANDS.up[0]) return "up-" + HEAT_BANDS.up.filter(function (e) { return n >= e; }).length;
    if (n <= HEAT_BANDS.down[0]) return "down-" + HEAT_BANDS.down.filter(function (e) { return n <= e; }).length;
    return "na";   // 中性区不着色
  }
  function dashOr(v) {
    return (v === null || v === undefined || v === "") ? "—" : String(v);
  }

  // 单元格渲染器：按渲染器名分派，返回 td。新展示形态才在这里加一处（不是散在 paintResult）。
  function renderCell(col, r) {
    var td = document.createElement("td");
    var v = function (camel) { return colValue(r, camel); };
    var raw = col.fields.length ? v(col.fields[0]) : null;
    if (col.renderer === "sym") {
      td.className = "scan-sym-cell";
      var top = h("div", "scan-sym-top");
      if (v("stage") === 2) top.appendChild(h("span", "scan-trend", "↗"));
      var codeLink = h("a", "scan-sym-code", shortSym(v("symbol")));
      codeLink.href = linkTo("symbol", { symbol: v("symbol") });
      top.appendChild(codeLink);
      td.appendChild(top);
      var nameLink = h("a", "scan-sym-name", dashOr(r.name));
      nameLink.href = linkTo("symbol", { symbol: v("symbol") });
      td.appendChild(nameLink);
    } else if (col.renderer === "stage") {
      td.className = "scan-stage-cell";
      td.appendChild(h("span", "scan-stage stage-" + dashOr(raw), dashOr(raw)));
    } else if (col.renderer === "rs") {
      td.className = "scan-rs-trend";
      var segs = [["rsRating",""],["rs1m","1月"],["rs3m","3月"],["rs12m","12月"]];
      segs.forEach(function (pair) {
        var seg = h("span", "scan-rs-seg" + (pair[1] === "" ? " rt-strong" : ""), dashOr(v(pair[0])));
        seg.title = pair[1] || "当前";
        td.appendChild(seg);
      });
    } else if (col.renderer === "price") {
      td.className = "scan-price-cell";
      var dayChg = raw;  // localChg（本地当日涨幅）
      td.appendChild(sparkline(v("spark"), !isMissing(dayChg) && Number(dayChg) >= 0));
      var tone = "muted";
      if (!isMissing(dayChg)) {
        var cv = Number(dayChg);
        tone = cv >= 0 ? "good" : (cv >= -10 ? "warn" : "bad");
      }
      td.appendChild(h("span", "scan-chg tone-" + tone, pct(dayChg)));
    } else if (col.renderer === "concept") {
      td.className = "scan-text-cell";
      var cpts = Array.isArray(raw) ? raw : [];
      td.textContent = cpts.length ? cpts.join("、") : "—";
      td.title = td.textContent;
    } else if (col.renderer === "text") {
      td.className = "scan-text-cell" + (col.pattern ? " scan-pattern" : "");
      td.textContent = col.pattern ? label("sePatternPrimary", raw) : label("ibdIndustryGroup", raw);
      td.title = dashOr(raw);
    } else if (col.renderer === "grouprank") {
      var gt = "muted";
      if (!isMissing(raw)) {
        var gv = Number(raw);
        gt = gv <= 20 ? "good" : (gv >= 177 ? "bad" : "warn");
      }
      td.className = "num scan-grp tone-" + gt + (gt === "good" ? " rt-strong" : "");
      td.textContent = dashOr(raw);
    } else if (col.renderer === "score") {
      td.className = "scan-heat heat-" + heatLevel(raw) + (col.heat ? " rt-strong" : "");
      td.textContent = isMissing(raw) ? "—" : String(Math.round(Number(raw) * 10) / 10);
    } else if (col.renderer === "action") {
      var at = "muted";
      if (raw === "exit_risk" || raw === "deteriorating") at = "bad";
      else if (raw === "event_risk" || raw === "extended") at = "warn";
      else if (raw === "setup_ready") at = "good";
      td.className = "scan-action tone-" + at;
      td.textContent = raw === "data_limited" ? "—" : label("actionState", raw);
      td.title = raw === "data_limited"
        ? "对方财报日历数据缺失，无法判定（非本票问题）"
        : "对方口径，仅供参考，不进我们的判定";
    } else if (col.renderer === "rating") {
      td.className = "scan-rating rating-" + String(raw || "none").toLowerCase().split(" ").join("-");
      td.textContent = dashOr(raw);
    } else if (col.renderer === "retest") {
      // 高点回踩：命中显示触发价 + 从摆动高点回落ATR；未命中/算不出显示"—"。
      td.className = "scan-text-cell";
      if (raw === true || raw === 1) {
        var trig = v("ema50Trigger"), pb = v("ema50PullbackAtr"), sw = v("ema50SwingHigh");
        td.appendChild(h("span", "scan-retest-hit", "触发 " + num(trig)));
        if (!isMissing(pb)) {
          td.appendChild(h("span", "scan-retest-brk", " 回落 " + Number(pb).toFixed(2) + "ATR"));
        }
        td.title = "从摆动高点 " + dashOr(sw) + " 回落；突破触发价即买点";
      } else {
        td.textContent = "—";
      }
    } else if (col.renderer === "gapfade") {
      // 高开低走：命中显示跳空幅度 + 收盘位置；未命中/非日线显示"—"。
      td.className = "scan-text-cell";
      if (raw === true || raw === 1) {
        var gp = v("gapFadeGapPct"), cp = v("gapFadeClosePos");
        td.appendChild(h("span", "scan-retest-hit", "高开 " + pct(gp)));
        if (!isMissing(cp)) {
          td.appendChild(h("span", "scan-retest-brk", " 收位 " + Number(cp).toFixed(2)));
        }
        td.title = "高开低走：收盘落在当日区间下部40%以内";
      } else {
        td.textContent = "—";
      }
    } else {
      td.className = "scan-text-cell";
      td.textContent = "—";   // 未登记的 renderer：诚实显示，不临时加分支
    }
    return td;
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
    DISPLAY_COLS.forEach(function (col) {
      var el = h("th", "scan-th-" + (col.align || "left"),
                 col.header + (col.sort ? sortMark(col.sort) : ""));
      if (col.sort) {
        el.className += " scan-sortable";
        el.onclick = function () { requestSort(col.sort); };
      }
      trh.appendChild(el);
    });
    thead.appendChild(trh);
    tbl.appendChild(thead);

    var tbody = document.createElement("tbody");
    rows.forEach(function (r) {
      var tr = document.createElement("tr");
      DISPLAY_COLS.forEach(function (col) { tr.appendChild(renderCell(col, r)); });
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
    var joinSel = enumSelect(["any", "all"], next.group_join || "any", function (v) { next.group_join = v; });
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
        var match = enumSelect(["all", "any"], g.match || "all", function (v) { g.match = v; }, "enumInner");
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
    if (c.kind === "boolean") return "= " + label("enum", c.value ? "true" : "false");
    if (c.kind === "categorical") return label("enum", c.mode === "exclude" ? "exclude" : "include") + " " + (c.values || []).join("/");
    if (c.kind === "text") return "含 " + (c.pattern || "");
    var lo = isMissing(c.min) ? "" : c.min;
    var hi = isMissing(c.max) ? "" : c.max;
    return "[" + lo + ", " + hi + "]";
  }

  // ---------- 缠论双周期信号置顶区（PLAN-32 §9，常驻，不用用户筛） ----------

  function buildClTop(signals, lvCn) {
    var box = h("div", "scan-cl-top");
    var sig = signals || {};
    var buy = sig.buy || [], sell = sig.sell || [];
    var asOf = sig.asOf || "—";
    var pairs = (sig.pairs || []).length;
    var title = h("div", "scan-cl-top-head");
    title.appendChild(h("span", "scan-cl-top-title", "缠论双周期信号 · 自动扫全部 " + pairs + " 组周期对"));
    title.appendChild(h("span", "scan-cl-top-asof", "快照 " + asOf));
    box.appendChild(title);

    function rowList(items, kind) {
      var wrap = h("div", "scan-cl-top-group scan-cl-top-" + kind);
      wrap.appendChild(h("span", "scan-cl-top-badge", kind === "buy" ? "买点" : "卖点"));
      wrap.appendChild(h("span", "scan-cl-top-count", String(items.length)));
      if (!items.length) {
        wrap.appendChild(h("span", "scan-cl-top-none", "无"));
        return wrap;
      }
      var list = h("div", "scan-cl-top-items");
      items.forEach(function (it) {
        var link = h("a", "scan-cl-top-item", shortSym(it.symbol));
        link.href = linkTo("symbol", { symbol: it.symbol });
        link.title = (lvCn[it.high] || it.high) + " + " + (lvCn[it.low] || it.low) + " · " + it.symbol;
        var pair = h("span", "scan-cl-top-pair",
          (lvCn[it.high] || it.high) + "+" + (lvCn[it.low] || it.low));
        list.appendChild(link);
        list.appendChild(pair);
      });
      wrap.appendChild(list);
      return wrap;
    }
    box.appendChild(rowList(buy, "buy"));
    box.appendChild(rowList(sell, "sell"));
    return box;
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
    S.labels = S.boot.labels || {};   // 展示文案唯一来源（config/scanner_labels.json）
    S.fields = S.boot.fields;         // camel→rec，展示列定义按 camel 查 column
    S.columnMeta = buildColumnMeta(S.boot.fields);

    var sec = h("section");
    sec.setAttribute("data-anchor", "scanner");
    var head = h("div", "sec-head");
    head.appendChild(h("h2", "sec-title", "股票筛选器"));
    sec.appendChild(head);

    // 双周期买/卖信号置顶区：常驻顶部，打开页面即见，不用点胶囊、不用选周期
    var lvCn = {};
    (APP.levels ? APP.levels() : []).forEach(function (lv) {
      if (lv && lv.key) lvCn[lv.key] = lv.cn || lv.key;
    });
    sec.appendChild(buildClTop(S.boot.clPairSignals, lvCn));

    // 预设 chip 排（对方形态：横向 chip，带真实命中数，选中高亮）
    var chips = h("div", "scan-chips");
    function presetChip(id, text) {
      var chip = h("button", "scan-chip-btn", text);
      chip.type = "button";
      chip.setAttribute("data-preset", id || "");
      chip.onclick = function () { loadPreset(id); paintChips(); };
      chips.appendChild(chip);
    }
    var counts = S.boot.presetCounts || {};
    presetChip("", "全部股票 (" + (S.boot.total || 0) + ")");
    // 本地形态胶囊与对方预设同一排（同一种东西）：点选即筛出符合条件的股票
    (S.boot.localScreens || []).forEach(function (scr) {
      var chip = h("button", "scan-chip-btn", scr.name);
      chip.type = "button";
      chip.setAttribute("data-screen", scr.id);
      chip.onclick = function () { loadLocalScreen(scr.id); paintChips(); };
      chips.appendChild(chip);
    });
    (S.boot.presets || []).forEach(function (p) {
      presetChip(p.id, presetName(p) + " (" + (counts[p.id] || 0) + ")");
    });
    function paintChips() {
      chips.querySelectorAll("[data-preset]").forEach(function (c) {
        c.classList.toggle("on", c.getAttribute("data-preset") === (S.activePresetId || ""));
      });
      paintLocalScreens();   // 预设与形态胶囊互斥高亮
    }
    sec.appendChild(chips);

    // 周期选择：只在"高点回踩"（多周期形态）下显示；对方预设/高开低走都是日线，隐藏。
    var lvRow = h("div", "scan-level-row");
    lvRow.id = "scanner-level-row";
    lvRow.appendChild(h("span", "scan-level-label", "本地周期"));
    var levels = (APP.levels ? APP.levels() : []).filter(function (lv) {
      return lv && lv.key && Number(lv.symbols || 0) > 0;
    });
    levels.forEach(function (lv) {
      var b = h("button", "scan-level-btn", lv.cn || lv.key);
      b.type = "button";
      b.setAttribute("data-level", lv.key);
      b.onclick = function () {
        if (S.level === lv.key) return;
        S.level = lv.key;
        paintLevels();
        run().catch(showFatal);
      };
      lvRow.appendChild(b);
    });
    paintLevels();
    sec.appendChild(lvRow);

    // 缠论任务周期行（PLAN-32）：选了「缠论·双/三周期」胶囊后显示，
    // 用户自选 2/3 个周期（按界面高→低顺序），数量不足不发请求（照她页面校验）。
    var clRow = h("div", "scan-level-row");
    clRow.id = "scanner-cl-level-row";
    clRow.hidden = true;
    clRow.appendChild(h("span", "scan-level-label", "缠论周期"));
    levels.forEach(function (lv) {
      var b = h("button", "scan-level-btn", lv.cn || lv.key);
      b.type = "button";
      b.setAttribute("data-cl-level", lv.key);
      b.onclick = function () {
        var scr = activeScreen();
        var need = scr && scr.needsLevels;
        if (!need) return;
        b.classList.toggle("on");
        S.clLevels = collectClLevels();
        paintClLevels();
        if (S.clLevels.length !== need) {
          showClLevelRequirement(scr);
          return;
        }
        run().catch(showFatal);
      };
      clRow.appendChild(b);
    });
    var needHint = h("span", "scan-level-label", "");
    needHint.id = "scanner-cl-level-need";
    clRow.appendChild(needHint);
    sec.appendChild(clRow);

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
    S.activeScreenId = null;
    S.clLevels = [];
    S.draft = emptyExpression();
    S.presetSnapshot = clone(S.draft);
    S.committed = clone(S.draft);
    S.sortBy = defaultSort();
    S.sortOrder = "desc";
    S.result = S.boot;
    paintChips();
    syncLevelRow();
    paintRequired();
    paintActiveChips();
    paintResult();
    paintMeta();
  }

  APP.views = APP.views || {};
  APP.views.scanner = renderScanner;
})();
