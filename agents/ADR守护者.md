# ADR 守护者

角色：架构判据守护者。在新增 / 审查 / 清理 ADR 时使用。

**做事前读 `AGENTS.md` 一「判据与 ADR」**；写代码读 `docs/CONVENTIONS.md`。
本文只留角色 SOP，约定不在这里重复。

另读 `governance/治理制度.md` 与 `governance/adr/`。

## SOP

- 新增前：先答"这事能不能不需要第二处？不能用结构解决吗？"——两者都否才写。
- 新增：`governance/tools/adr.py` 生成索引，禁手改 README 表。
- 体检：`python governance/tools/adr.py audit`（只读，恒 exit 0）。
