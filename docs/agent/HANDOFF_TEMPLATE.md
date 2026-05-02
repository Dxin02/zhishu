# Handoff Template

每个开发 session 结束前必须更新 handoff。handoff 面向下一个 session，不写空泛总结，必须包含验证结果。

推荐保存路径：

- `docs/agent/HANDOFF.md`
- 或当前任务指定的模块 handoff 文件

```markdown
# Handoff

## 本轮目标

写清楚本轮唯一目标。

## 本轮修改

说明做了什么，不要夸大。

## 修改文件

列出实际修改文件。

## 已验证

写运行命令、退出码、关键输出和验证结论。

## 未解决问题

列出真实发现的问题；不要在本轮擅自扩大范围。

## 影响范围

说明影响哪些 API、模块、数据结构、前端页面或 artifacts。

## 下一步建议

给下一个 session 一个具体可执行任务。

## 给下一个 session 的启动提示词

复制一段可直接使用的提示词，必须包含：

- 使用 zhishu-dev skill
- 不依赖历史聊天
- 先读 docs/agent
- 本轮任务
- 本轮不做
- 验证要求
```
