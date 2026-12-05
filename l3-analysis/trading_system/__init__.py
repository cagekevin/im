"""交易线（蓝黄梯子）。

**这个包不许 import review_system。** 两条线是两个系统，不是一个大系统的两个模块。
包结构本身保证这一点：它们没有共同的父包 `l3-analysis` 的 `__init__.py`，
所以 `import review_system` 必须靠 sys.path 才能成功——而那正是我们要禁的。

本包对外只暴露判定和编排，内部结构（ledger / server）不对外。
"""
