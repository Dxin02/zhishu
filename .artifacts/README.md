# Real Validation Artifacts

这个目录只用于保存真实资料验证产物，不用于玩具样例。

约定：

- 所有真实验证统一落到 `.artifacts/runs/<case-name>/`
- 每个 case 至少保留：
  - `manifest.json`
  - `workspace/data/sources/...`
  - `workspace/data/jobs/...`
  - 检索预览结果（如有）
- 不使用自动删除的临时目录作为里程碑验证依据
- 这个目录默认不纳入 Git，只保留本说明文件
