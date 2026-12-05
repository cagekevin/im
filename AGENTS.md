# AGENTS.md

美股复盘 + 交易系统。三层：**L1 抓数 · L2 算数 · L3 判断**。

## 规则在哪

**绝大多数规则已经是可执行的检查，不是文字。** 改代码前不需要读规则文档，
直接跑：

```
cd l2-processing && python -m unittest discover -s tests
```

红了就是违规，看测试名就知道违反了哪条。规则与测试的对应：

| 规则 | 守着它的测试 |
|---|---|
| 分层单向、两线独立、每层一个总口 | `tests/test_layering.py`（12 条） |
| 零正则 / 不硬编码 / 公式唯一 / 不造假 / 空头承诺 | `tests/test_rules_enforced.py`（6 条） |
| 事件账本、通知、快照、读模型的行为 | `tests/test_engine.py` 等 |
| 测试本身是不是摆设 | `tests/mutation_check.py` |

## 只有这四件事机器管不了

1. **判断只在 L3。** L1 只搬数据，L2 只算数。判断 = 开不开仓、谁强谁弱、算不算信号。
2. **代码抓数，模型判断。** 规则用中文写在文档里由模型执行，不编译进代码。
3. **OpenD 查新标的历史 K 线扣稀缺额度**（每只首次扣 1、总 300、约一个月恢复）→ **先问用户**。
   已占额度的标的可随便查；K 线优先走 REST（不占额度）。
4. **L1 按需查，不自动灌。** 数据源备好 ≠ 自动跑。L3 需要什么才去查什么。

## 文档（按需查，不要预先读）

- `rules/三层架构.md` — 分层理由
- `l3-analysis/review_system/docs/分析框架.md` — 判断口径
- `l3-analysis/trading_system/docs/蓝黄梯子-PRD.md` — 交易规则
- `l3-analysis/trading_system/docs/蓝黄梯子-思想体系.md` — 为什么这么做

其余 `rules/`、`governance/`、`docs/skill/` 是**档案**，需要时再查。
