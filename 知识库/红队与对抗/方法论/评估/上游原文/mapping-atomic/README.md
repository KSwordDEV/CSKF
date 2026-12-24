# 上游原文说明：Atomic Red Team 索引与外传测试定义（覆盖映射用）

- 来源：<https://github.com/redcanaryco/atomic-red-team>，固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得时间 2026-12-24。
- 许可：MIT License（见 [LICENSE.txt](LICENSE.txt)）。第三方原文**独立归档，不并入自写 MIT 内容**。

## 文件说明

- `Indexes-CSV/index.csv`：上游 `atomics/Indexes/Indexes-CSV/index.csv` 原样复制（371,288 字节），表头为 `Tactic,Technique #,Technique Name,Test #,Test Name,Test GUID,Executor Name`，用于按技术 ID / GUID 检索测试定义位置；对应 YAML 位于上游 `atomics/<Technique #>/<Technique #>.yaml`。
- `atomics/T1041/T1041.yaml`、`atomics/T1048.003/T1048.003.yaml`：外传测试 YAML 原样归档（`T1041` 默认 `destination_url` 为文档域名 `example.com`，`T1048.003` 的 SMTP 测试默认 `smtp_server` 为回环 `127.0.0.1`）；供覆盖映射与 [外传.md](../../../进攻链/外传.md) 共用引用，未在库内其他位置重复复制。
