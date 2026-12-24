# 上游原文说明：红队失败案例与复盘方法

本目录为 [失败复盘.md](../失败复盘.md) 的上游原文归档，取得日期 2026-12-24。归档只含纯文本源码与许可，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（6 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 上游：<https://github.com/mitre/caldera>，提交 `8c9808b888bb913323976ef8a1ecca18cd482945`（`git clone --depth 1` 默认分支 HEAD，日期 2026-12-23）。
- 许可：Apache License 2.0，原文随附 `CALDERA/LICENSE`（15,888 字节）。**独立归档，不并入自写 MIT 内容。**
- 归档边界：CALDERA 的 `plugins/` 为 git submodule，浅克隆未展开，故未收录插件源码；未复制二进制、测试数据与前端静态资源。所有源码按仓库相对路径保存在 `CALDERA/` 下。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `CALDERA/LICENSE` | Apache-2.0 许可原文。 |
| `CALDERA/app/objects/c_operation.py` | `Operation` 状态机、`States`（含 `OUT_OF_TIME`/`FINISHED`/`CLEANUP`）、`_check_reason_skipped` 跳过根因、`_get_operation_metadata_for_event_log`、`_emit_state_change_event`、`_get_attack_metadata_for_event_log`。 |
| `CALDERA/app/objects/c_agent.py` | 代理 `trusted` 标记、`paw` 标识与权限判定，用于「不可信代理/权限不足」根因核对。 |
| `CALDERA/app/service/event_svc.py` | `EventService.fire_event` 的 UTC 时间戳与 exchange/queue 事件总线，用于时间线字段核对。 |
| `CALDERA/app/service/knowledge_svc.py` | 事实与关系存储接口，用于证据链与事实依赖核对。 |
| `CALDERA/app/service/planning_svc.py` |  planner 生成/过滤链路的入口，用于「规划与能力选择」失败分类核对。 |

## 校验与限制

- 复验：在本目录执行 `Get-FileHash` 或 `sha256sum -c SHA256SUMS.txt` 逐项比对；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为上述提交号。
- 未安装、启动或运行 CALDERA，也未执行任何能力/链路；正文只做静态摘录与方法论补写，不得把上游字段写成靶场实测。
