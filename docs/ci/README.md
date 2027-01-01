# CI 配置

`check.yml.example` 是完整的 GitHub Actions 配置，但因为推送用的 token
没有 `workflow` 权限（GitHub 对 OAuth App 的限制），无法直接提交到
`.github/workflows/`。

**启用方式**（二选一）：

1. 在 GitHub 网页上手动创建 `.github/workflows/check.yml`，内容复制 `check.yml.example`
2. 给 token 加 `workflow` scope 后，把本文件移到 `.github/workflows/check.yml`

**在 CI 启用之前，本地跑同样的事**：

```
cd l2-compute && python -m unittest discover -s tests
cd l2-compute && python tests/mutation_check.py
python docs/probe4.py
```

这就是 5 个 step 的全部内容（分层与所有权 / 编码准则 / 业务测试 / 变异检查 / 文档路由），红了就是违规。
