# 上游原文说明：Apache CALDERA 报告接口、Executor 清理与 Link 状态源码

- 来源：<https://github.com/mitre/caldera>（Apache 孵化项目），固定提交 `8c9808b888bb913323976ef8a1ecca18cd482945`，取得时间 2026-12-24（`git clone --depth 1`）。
- 许可：**Apache License 2.0**（全文见 [LICENSE](LICENSE)，归属声明见 [NOTICE](NOTICE)，`Apache Caldera, Copyright 2026 The Apache Software Foundation`）。第三方原文**独立归档，不并入自写 MIT 内容**，修改再分发须保留许可证与 NOTICE。
- 未重复归档说明：`app/objects/c_operation.py`（含 `report()` 第 312–347 行、`event_logs()` 第 349–352 行、`_convert_link_to_event_log()` 第 388 行起）与 `app/service/planning_svc.py` 已在库内 [知识库/红队与对抗/方法论/评估/上游原文/CALDERA](../../../../../红队与对抗/方法论/评估/上游原文/CALDERA/app/objects/c_operation.py) 归档（同一提交 `8c9808b888bb913323976ef8a1ecca18cd482945`），本目录不再复制。

## 文件说明

- `app/service/rest_svc.py`：`display_operation_report`（第 133–146 行）按 `format` 分发 `op.report`（默认 `full-report`）或 `op.event_logs`。
- `app/api/v2/handlers/operation_api.py`：REST v2 路由 `POST /operations/{id}/report` 与 `POST /operations/{id}/event-logs` 及 schema 响应描述。
- `app/objects/secondclass/c_executor.py`：`ExecutorSchema` 的 `command`、`timeout`（默认 60）、`cleanup = ma.fields.List(ma.fields.String())` 等字段定义。
- `app/objects/secondclass/c_link.py`：`states` 枚举（`HIGH_VIZ=-5`、`DISCARD=-2`、`EXECUTE=-3`、`SUCCESS=0` 等）与 `can_ignore()`（第 221–222 行：状态属于 `DISCARD` 或 `HIGH_VIZ` 时可忽略）。
- `app/objects/c_ability.py`：`AbilitySchema` 的 `ability_id`、`tactic`、`technique_name`、`technique_id`、`privilege`、`repeatable`、`buckets` 字段，供报告字段与 ATT&CK 映射核对。
