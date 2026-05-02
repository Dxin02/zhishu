# Real Validation Artifacts

这个目录只保存真实资料验证产物，不用于玩具样例。

## 当前 baseline

当前保留的 run 是现阶段可用 baseline：

- `paper-pdf-mineru-hybrid-20260430c`
- `tcm-pdf-book-mineru-hybrid-20260430b`
- `x02-pdf-mineru-hybrid-20260430b`
- `mineru-default-selection-20260430a`
- `mineru-service-smoke-20260430a`

这些 run 足够证明当前 ingest / chunk / retrieval 达到后续功能开发所需的可用状态。除非后续功能暴露具体问题，或需要替换 baseline，暂不继续做 RAG 优化。

## 保留规则

- 所有真实验证统一落到 `.artifacts/runs/<case-name>/`。
- 每个 baseline case 至少保留 `manifest.json`、关键 summary、必要的 retrieval/chat 输出。
- 临时调试 run 不长期保留；验证结束后要删除或明确升级为 baseline。
- 替换 baseline 前必须比较旧/新 `manifest.json`、source metadata、retrieval summary，并同步更新 `docs/agent/CURRENT_STATE.md` 和 `docs/agent/MODULE_STATUS.md`。
- 不使用自动删除的临时目录作为里程碑验证依据。
- 这个目录默认不纳入 Git，只保留本说明文件。
