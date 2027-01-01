# 06 · 把缠论引擎移植成 Rust 的写法指南

> 2027-01-01 建。来路：在 `locus-rebuild` 把 `l2-compute/chanlun_core.py` 逐层移植成 Locus 公式 DSL 的阶段 1–4（合并K线→分型→笔→线段→走势段），实测 NVDA 全历史 7029 根逐根一致、AAPL 全历史 11606 根只差 1 根（t=2559）；项目到阶段 4 因 Locus 4096 语句上限停止。那份活儿证明了这个引擎可以被逐根复刻，也暴露了所有会翻车的地方。本文把这些整理成「要把它写成 Rust 该怎么做」的施工说明。
>
> 读完这篇你应该知道：**怎么分层、每层对应哪些 Python 函数、Rust 侧怎么建模才不丢语义、怎么验证算做对了、哪些坑绝不能踩。**

## 0. 一句话

**能做成，而且比 Locus DSL 那条路容易得多**——Rust 有真正的引用、结构体、哈希表和堆，Python 里那些「对象身份 / 共享可变引用」的语义能直接还原。前提只有一条：**把 `chanlun_core.py` 当规范逐行复刻，再用逐根黄金对拍证明它一致**，不能按缠论教科书重写。

## 1. 移植对象与现状

| 项 | 内容 |
|---|---|
| 算法本体 | `l2-compute/chanlun_core.py`（2740 行，原样搬自 `liverpooler001/chanlun-pro-replica` commit `a0f49c0`） |
| 调用入口 | `l2-compute/chanlun.py::compute(bars, config)` |
| 配置 | `l3-analysis/trading_system/config/chanlun.json`（im 里 `__cal_*` 全开；Rust 侧必须按调用方传入的最终 config 跑，别拿 Python 模块里的默认值凑合） |
| 当前状态 | 还没有 Rust 实现；`locus-rebuild` 有 Locus DSL 写的阶段 1–4 和全套对照工具可当参考 |
| 已验证的边界 | 阶段 1–4（合并K线→分型→笔→线段→走势段）：NVDA 7029 根全历史逐根 bad=0；AAPL 11606 根 bad=1（t=2559，对象实例差异）。阶段 5–7（中枢、背驰/买卖点、MACD 汇总）还没移植过，难度不定更大，但要照同样方法验 |

## 2. 什么叫「一致」

**逐根一致**：同一段 CSV 输入，**每根 bar 处理完之后**每一层的状态都与 Python 相等——不是「最后画出来差不多」。对比容差为 0，浮点用 `f64` 精确 `==`（Python 用 `==`，全流程无 epsilon）。

每根 bar 建议快照这些量（照 `trace_export.py` 的 snapshot 字段）：

- `n`：合并K线根数；`a`/`b`/`c`：分型/笔/线段的规模；`tail`：末线关键字段
- `zn`/`za`/`zb`/`zc`/`ztail`：走势段（zsds）的数量、端点/端值校验和、末段字段
- 后续层（中枢/买卖点）照此加：每层数量 + 末元素全字段 + 汇总校验和

**第一根分叉的 bar 就是唯一要查的东西**。不要看总差异，直接二分定位到「第几根 bar、哪一层、哪个字段、exp/got 各是什么」。

## 3. 分层地图（Python → Rust 模块）

行号以当前 2740 行版 `chanlun_core.py` 为准，会漂；找不到时按函数名搜。

| 层 | Python（类 / 函数） | Rust 建议模块 | 验收层 |
|---|---|---|---|
| 合并K线 | `CK`(32)、`_klines_baohan`(248)、`process_cl_kline`(286) | `kline.rs` | `n` |
| 分型 | `FX`(49)、`_create_fx`(316)、`process_fx`(340) | `fx.rs` | `a` |
| 笔 | `BI`(103)、`_bi_check_bi_fx_ok`(403)、`_mk_bi`(442)、`process_bi`(449)、`_bi_std_split`(528)、`_bi_special_bi_split`(579) | `bi.rs` | `b` |
| 线对象/区间 | `TZXL`(794)、`XLFX`(830)、`XD`(862)、`_line_qj`(1545)、`_line_zs_hl`(1558)、`_process_line_hl`(1568)、`_line_ukey`(1533) | `line.rs` | `c` / `tail` |
| 线段/走势段/趋势段（同一函数三种 base） | `process_up_line`(1607)、`_xd_line_to_tzxl`(909)、`_xd_get_up_line_next_line`(914)、`_xd_done_pre_xd`(945)、`_xd_cal_line_xlfx`(967)、`_xd_get_next_tzfx`(1115)、`_xd_get_up_line_tzxl_info`(1172)、`_xd_check_xd_is_ok`(1227)、`_xd_add_up_line`(1288)、`_xd_update_tzfx`(1326)、`_xd_split_optimal_hl_ll`(1370)、`_xd_check_and_split_up_line`(1439) | `up_line.rs` | `zn/za/zb/zc/ztail` |
| 中枢 | `ZS`(1977)、`create_zs`(2000)、`create_dn_zs`(2075)、`zss_is_qs`(2091)、`create_zs_list`(2125)、`_process_bz_zs`(1911)、`process_zs`(1942) | `zs.rs` | 中枢数量+末元素 |
| 指标 / 背驰 / 买卖点 | `MMD`(75)、`BC`(88)、`process_idx`(2584，MACD)、`query_macd_ld`(2222)、`compare_ld_beichi`(2263)、`beichi_line`(2318)、`beichi_pz`(2331)、`beichi_qs`(2347)、`_lines_level_ld`(2375)、`process_mmd`(2401)、`user_custom_mmd`(2278) | `mmd.rs` | 买卖点/背驰数+末元素 |
| 输出 | `get_idx`(2612)、`KDict`(2652) 及各 `_cl_get_*` 属性访问器(2666–2723) | `out.rs`（serde 结构） | 全量 |

### 每根 bar 的调用顺序（`process_klines` 692–793，必须一字不差照抄）

```
process_cl_kline()                              # 合并K线
process_idx()                                   # MACD（每根都算）
v19 = process_fx()                              # 分型
v20 = process_bi() if v19 else False            # 笔
重算所有笔的 high/low（按 bi_qj/zs_qj 口径：dd 直接端点，否则 _process_line_hl）
v21 = process_up_line("bi") if __cal_xd and v20 else False          # 线段 xds
v22 = process_up_line("xd") if __cal_zsd and v21 else False         # 走势段 zsds
v23 = process_up_line("zsd") if __cal_qsd and v22 else False        # 趋势段 qsds
if v20: process_zs(["bi"])
if __cal_xd_zss and v21: process_zs(["xd"])
if __cal_zsd_zss and v22: process_zs(["zsd"])
if __cal_qsd_zss and v23: process_zs(["qsd"])
if v20: process_mmd(["bi"])
if __cal_xd_mmd and v21: process_mmd(["xd"])
if __cal_zsd_mmd and v22: process_mmd(["zsd"])
if __cal_qsd_mmd and v23: process_mmd(["qsd"])
```

要点：
- **`v19 → v20 → v21 → v22 → v23` 的 return bool 级联是流程的一部分**，不是可有可无的优化；少一层不跑，后面那层的序号全变。
- `process_klines` 开头还有「删掉最后一根已处理 K 线再增量重放」的批量入口逻辑（`del self.src_klines[-1]`、同 `t` 覆盖/全等去重/乱序跳过），如果 Rust 侧是逐根喂数据，也要照抄这一段对重复 bar 的处理语义。
- 配置键默认值彼此不同（代码里 `__cal_xd` 默认 1，`__cal_zsd`/`__cal_qsd` 等默认 0）；**以最终传入 config 为准**，同 im 的 `chanlun.json` 是 `__cal_*` 全开。

## 4. Rust 建模：怎么才不丢语义（最值钱的一节）

### 4.1 对象身份与共享可变引用（头号杀手）

Python 里有大量「看起来像值比较、实际在比对象身份」和「同一个对象被共享后原地被改」的代码，**逐根一致与否往往就取决于这些**：

1. **`str(XLFX)` 含对象 repr → 比的是身份**
   `process_up_line` 里：
   ```python
   if v64.type == "up" and str(v64.ding_fx) != str(v65["line_ding"]["fxs"][-1]):
       v66 = True
   ```
   `XLFX.__str__` → `str(xl)` → `TZXL.__str__` 里写着 `line {self.line}`，其中 `self.line` 是 `BI`/`XD` 对象，默认 `__str__` 打印 `<chanlun_core.XD object at 0x10f...>`——**含内存地址**。所以两个特征序列分型只要底层 `line` 不是同一个实例，`str` 就不等，哪怕数值完全一样。
   Rust 做法：给每个 `BI`/`XD` 分配单调唯一 `obj_id: u64`；比较处按「原意」写 `a_ding_xlfx.line_id != b_ding_xlfx.line_id`（或必要时给 `XLFX`/`TZXL` 实现含 `obj_id` 的 `Display` 使输出与 Python 同构）。**不要顺手改成比字段值**——那会把原本走删除重建的路径错走成优化捷径。
2. **共享可变：旧对象会被别处刷新**
   `_process_line_hl`：
   ```python
   if isinstance(line, XD):
       line.start = line.start_line.start
       line.end = line.end_line.end
   ```
   每根 bar 都拿末线 `v54[-1]` 调一次，等于把线段对象的起止端点指针重指到 `start_line`/`end_line` 的端点上。所以「旧对象」的内容会被外部改掉，凡共享这个对象的引用者都看到新值。
3. **新建 vs 原地改，结果相反（AAPL t=2558 vs 2559）**
   - 2558：旧对象被原地刷成与新对象等值 → `_line_ukey` 相等 → gate 走优化捷径。
   - 2559：新分型产生了新值（55.25），旧对象的值停在 53.625 → ukey 不等 → gate 不成立 → 走删除重建。
   - 这两根差别**不是数值问题而是对象实例问题**：只靠值快照模拟会在其中一边错。

**Rust 推荐两种建模，选一个就从头用到尾：**

- **模型 A（最贴近 Python）**：`Rc<RefCell<Fx>>`、`Rc<RefCell<Bi>>`、`Rc<RefCell<Xd>>`，端点就是 `Option<Rc<RefCell<Fx>>>`；身份 = `Rc::ptr_eq`；要「新实例」就 `Rc::new(...)`，要「原地改」就 `borrow_mut()`。和 Python 语义一一对应，出错概率最小。
- **模型 B（更 Rust）**：arena `Vec<Option<Xd>>` + 句柄 `struct LineId(u32)`；每次 Python `XD(...)` 新建就分配新 id，绝不复用；`start_line: LineId`、`ding_fx / di_fx: XlfxId`；身份 = id 相等。更省内存、借用检查好过，但**必须在每个 Python 会新建对象的地方都分配新 id**，漏一个就退化成「值相等但身份不同」的 bug。

> 反例存档：Locus DSL 没有对象引用，只能用「指针下标 + 代次 + 值快照」硬模拟，AAPL 2559 就是模拟到第三层（代次）仍差的一根。Rust 有 `Rc`/arena，这一步不该省，也不该用「值复制」偷懒。

### 4.2 `_line_ukey` 递归比较

```python
def _line_ukey(self, _l):
    ukey = f"{_l.index}_{_l.start.k.date}_{_l.end.k.date}_{_l.start.val}_{_l.end.val}_" \
           f"{_l.start.index}_{_l.end.index}_{_l.start.done}_{_l.end.done}_{_l.is_done()}"
    if isinstance(_l, XD):
        ukey += f"__start_line__{self._line_ukey(_l.start_line)}"
        ukey += f"__end_line__{self._line_ukey(_l.end_line)}"
        ukey += f"__xl_ding__{self._line_ukey(_l.ding_fx.xl.pre_line)}"
        ukey += f"__xl_di__{self._line_ukey(_l.di_fx.xl.pre_line)}"
    return ukey
```

- 里面混合了 **值**（index、date、val、done）、**浮点文本**、**递归子 ukey**；`XD` 部分递归 `start_line / end_line / ding_fx.xl.pre_line / di_fx.xl.pre_line`。
- 建议**不拼字符串**，写成结构化比较 `line_ukey_eq(a, b)`：逐分量 `==`，`XD` 则递归比四个子项。若原代码把它当字典键（例如 `_CL__last_up_line_end_ukey`），Rust 用能 `Eq + Hash` 的结构化 key（递归键）或按 Python 排版后的 `String`，但不能两套判定并存。
- 真要拼字符串就要小心 **Python `str(float)` 与 Rust `f64::to_string()` 格式不同**（科学计数法阈值、`1e+21`、末尾 `.0` 等）。能不比串就不比串。
- 递归深度：`pre_line` 链是线性的、有限长；Rust 递归函数没问题，但 arena 版可以迭代化避免长历史爆栈。

### 4.3 gate：`process_up_line` 的 youhua 前置条件

```python
if self.config.get("__cal_xd_youhua", "1"):
    if v64.end_line.index <= v56[-1].index and \
       self._line_ukey(v64.end_line) == self._line_ukey(v56[v64.end_line.index]):
        # 只有在「旧末段 end_line 与新算的 v56[end_line.index] 是同一个东西」时才做特征序列分型优化
        ...
        if v66 is False:
            return False
# 否则：删除失效的最后线段（while True ... del v54[-1] ...）重建
```

- 这就是全流程最敏感的分叉点：**`ukey` 相等 → 早退捷径；不等 → 删除重建**。同一根 bar 两边结果可能一样，也可能完全不同，长期演化会差出一整段。
- 已被实测的分叉样例（写单测）：
  - NVDA t=871：`xds[8]` 换成等值新实例 → ukey 相等 → 走捷径；
  - NVDA t=6411：`xds[58]` 的 EL 498→500 延伸 → ukey 不等 → 重建；
  - NVDA t=6429：等值新实例 → 相等 → 捷径；
  - NVDA t=6469：旧对象 `done=False`、新对象 `True` → ukey 不等 → 重建；
  - AAPL t=2558：旧对象被 `_process_line_hl` 刷成等值 → 捷径；
  - AAPL t=2559：旧对象停在 53.625、新对象 55.25 → 重建。

### 4.4 `bool` 身份与 `None` / `-1` 哨兵

- 原文有 `v63.done = (v61.done is True)`、`if v64.is_done() is False and v64.is_qk() is False`：Python 里 `is True / is False` 是身份判断，好在 `done` 只会是 `True/False`（不是 `None`），Rust 用 `bool` 即可，但**不要改成 `Option<bool>`**。
- `start_fx` / `end_fx` 可以是 `None`（笔未完成时）；`None` 和 `-1` 哨兵含义不同，照抄 `Option<T>` 的位置，别统一成 `-1`。
- Rust 没有 Python truthiness：`if v66 is False` 就写 `if !v66`，`if len(x) != 0` 写 `!x.is_empty()`，别学成 `if x`。

### 4.5 容器、顺序、浮点

- `v56[-1]` → `.last().unwrap()`；`v54.pop()` 弹尾；切片 `v56[a:b]` 语义照抄。
- 字典保持 Python 插入序（如 `type_bi_zss`、`zs_type_mmds` 等）：输出要稳定时用 `IndexMap` 或 `Vec<(K,V)>`，别用 `HashMap` 直接迭代。
- 排序用稳定排序（`sorted(key=..., reverse=True)` ↔ `sort_by(|a,b| ...)`，Rust 的 `sort_by` 是稳定排序，`sort_unstable_by` 不是）。
- 全程 `f64`，比较用 `==`，不加 epsilon；不要 `f32`，不要为了「优雅」引入 Kahan/定点。

### 4.6 别把动态方法缓存成字段

`XD.is_done()` = `self.done`；`XD.is_qk()` 按类型取 `ding_fx.qk` / `di_fx.qk`；`BI.ding_high()` / `di_low()` 是属性计算。照抄成方法/函数，不要顺手「缓存成字段」——上游更新 `done/qk` 时缓存不刷新就错了。

## 5. 验证：逐根黄金对拍（没有这个不算做完）

### 5.1 现成参考资产（在 `locus-rebuild`，只读参考，**不复制进 im**）

| 路径 | 用途 |
|---|---|
| `/Users/kevin/Documents/Project/locus-rebuild/locus/trace_export.py` | `run_trace`：逐根 bar 导出 snapshot（`n/a/b/c/tail/zn/za/zb/zc/ztail`）为 golden JSON |
| `.../locus/compare_locus_trace.py` | `python compare_locus_trace.py nvda_full` / `aapl_full`：与 golden 逐根比，打印第一根分叉 |
| `.../locus/difftest.py` | `check_csv(csv, formula)` 切片对拍（bad/首分叉/max_xds/bars） |
| `.../tests/data/nvda_full.csv`、`aapl_full.csv` | NVDA 7029 根 / AAPL 11606 根原始输入 |
| `.../tests/golden/nvda_full_xd.json`、`aapl_full_xd.json` | 上面两段数据的逐根 golden |

注意：这些 golden 是「阶段 1–4」粒度（`xd` 层 + `zsds` 末段校验和），Rust 侧到阶段 5 之后要按同样思路自己扩 golden 字段（中枢/买卖点各层）。

### 5.2 Rust 侧要做的对拍设施

1. 一个 CLI：`chanlun-rs trace --csv <file> --config <chanlun.json> --out <trace.json>`，输出 JSON 与 `trace_export.py` 的 snapshot 同构、同字段名。
2. 一个 diff 脚本：按 bar 逐字段比较，输出「t=首分叉、层、字段、exp、got」；容差 0。
3. 对拍档位（从易到难，全过才升档）：
   - 切片：`/tmp/_pref_nvda_full_1100.csv`（NVDA 前 1100 根）、`/tmp/_pref_aapl_full_1700.csv`（AAPL 前 1700 根）
   - 全历史：NVDA 7029 根 → AAPL 11606 根
   - fuzz：≥150 组随机切片/重采样（参考 `locus/stress_diff.py`）
   - 交叉：6×370 等固定窗口切片

### 5.3 失败处理 SOP

1. 只找**第一根**分叉 bar `t`，不看总计。
2. 在该层两边打印同一份状态（分型列表、笔端点、末段字段、ukey 分量拆开对比）。
3. 把差异归因到一条具体 Python 行/分支（多半是：对象身份、原地刷新、ukey 的某个分量、缓存/去重顺序、边界 `>` vs `>=`）。
4. 修 Rust；先跑「该切片 + 上一档全量」回归，再升档。
5. 每修一个分叉，把该案例（t + 期望/实际）补成固定单测，防回去。

## 6. 施工顺序（里程碑，逐层验收）

| 里程碑 | 内容 | 通过门槛（全部 bad=0） |
|---|---|---|
| M0 基建 | 读 CSV → bars；config 载入；trace CLI + diff 脚本骨架 | 工具能跑空 |
| M1 前三级 | 合并K线 → 分型 → 笔 | NVDA 1100、AAPL 1700 切片 → 两全历史 `a/b` 层 |
| M2 线段 | `TZXL/XLFX/XD`、`process_up_line("bi")` | 两全历史 `c/tail` 层 |
| M3 走势段 | `process_up_line("xd")`（复用同引擎） | 两全历史 `zn/za/zb/zc/ztail` |
| M4 中枢 | `process_zs`（bi/xd/zsd/qsd 四类）、`ZS` | 四类中枢逐根一致 |
| M5 指标与买卖点 | `process_idx`（MACD）、`process_mmd`、`beichi_*` | 买卖点/背驰逐根一致 |
| M6 收口 | `get_idx` 同构输出、与 im 字段对齐 | 全字段 + 性能记录 |

顺序不能跳：后一层读的是前一层的对象引用/端点，前面错一个，后面全歪。

## 7. 不要做的事

- **不要按缠论教科书重写**：这里的「定义」= `chanlun_core.py` 的实际行为（含捷径、对象身份、原地刷新）。
- **不要顺手修 bug / 改名 / 合并函数**：行为不变优先；要改先另立 Plan 并让 Python 侧先改、重新产 golden。
- **不要调换调用顺序、不要省略条件**：`v19→v20→v21→v22→v23` 与 `if v20: process_zs(["bi"])` 这些不是装饰。
- **不要提前优化**：先把逐根一致做出来再谈 arena 复用 / 并行 / SIMD；正确之前的性能没意义。
- **不要用近似/容差**：浮点 `==`，容差 0。
- **不要把 `Rc<RefCell>` 改成「值相等就随便 clone」**：clone 出一份新值会毁掉共享语义（AAPL 2559 这类分叉就是这么来的）。
- **不要拿旧 golden 当圣旨**：Python 侧若改过，按当日代码重跑 golden；Rust 对拍对的是「当前 Python」。

## 8. 验收清单（DoD）

- [ ] `chanlun-rs` 在 NVDA 7029 根、AAPL 11606 根上逐根快照全字段 bad=0（阶段 1–4 字段）
- [ ] 切片、fuzz、固定窗口对拍全过
- [ ] 阶段 5–7（中枢、背驰/买卖点、MACD）完成并逐根对拍（golden 字段相应扩展后）
- [ ] 用当下代码现产 golden 重对一次通过（证明不依赖陈旧数据）
- [ ] 输出结构能对上 im `chanlun.py::compute` 的返回（或另附适配层）
- [ ] 记录 release 模式 bars/s、内存，供以后对比

## 9. 参考资产

- 原理复盘：`/Users/kevin/Documents/Project/locus-rebuild/docs/缠论指标-系统性原理与路线.md`
- Python 端优化指南：`/Users/kevin/Documents/Project/locus-rebuild/docs/chanlun_core-Python优化指南.md`
- 本仓缠论文档：`docs/缠论/README.md` 及各分篇（01–05）
