# OSSEM-DM 与 ATT&CK 数据源模型逐段拆解

对应归档原文：
- [`../上游原文/OSSEM-DM/process_created_process.yml`](../上游原文/OSSEM-DM/process_created_process.yml)（51 行，提交 `9f9373d86ab9dab66445ecbb0a0db1c3d440852f`）
- [`../上游原文/OSSEM-DM/process_created_file.yml`](../上游原文/OSSEM-DM/process_created_file.yml)（53 行，同提交）
- [`../上游原文/attack-datasources/process.yml`](../上游原文/attack-datasources/process.yml)（68 行，提交 `5d50f731de441eb09078623a2c29cc3420a01949`，上游仓库已归档）

## 1. `OSSEM-DM`：把“安全行为”拆解为可验证的事件关系

OSSEM-DM（Open Source Security Events Metadata - Detection Model）采用 **源实体（Source）— 动作（Relationship）— 目标实体（Target）** 三元组描述可观测安全事件，避免检测工程师只背诵零散事件 ID 而忽略跨平台等价关系：

- **`process_created_process.yml`**：
  - **L2 `name: Process created Process`**：定义“进程创建进程”这一核心关系。
  - **L15 `- event_id: '4688'`**（参考微软官方文档 L49）：列出 Windows Security 日志中对应的 4688 事件，同时在同文件映射 Sysmon Event ID 1、Linux auditd `EXECVE` 等多平台等价遥测。这种多源并列结构直接用于盘点“单源失效时是否存在替代遥测”。
- **`process_created_file.yml`**：
  - **L2 `name: Process created File`**：将进程落地文件行为映射到 Sysmon Event ID 11（`FileCreate`）、Windows 对象访问审计与 Linux 文件系统审计。在遥测盲区分析中，它直观揭示了**无文件反射加载**之所以能规避文件创建检测，是因为其根本不经过 `Process created File` 关系边。

## 2. `attack-datasources/process.yml`：ATT&CK 数据源与数据组件分层

- **L1 `name: Process`** 与 **L3 `collection_layers: [Host]`**：明确进程数据源属于主机采集层，网络旁路（Suricata/Zeek）无法原生提供进程级上下文，必须依赖主机侧日志关联。
- **数据组件拆分**：
  - **L20 `- name: Process Creation`**（`activity` 类）：记录新进程诞生，是绝大多数 EDR 与 Sysmon 部署中最稳固的基线覆盖。
  - **L57 `- name: OS API Execution`**（`activity` 类）：记录进程调用底层操作系统 API（如内存分配、远程线程创建、令牌操作）。该组件恰恰是**覆盖差异最大、盲区最多**的区域——仅靠基础 Windows 审计日志完全无法观测 `OS API Execution`，必须依赖用户态 Hook（易被 Direct Syscall 绕过）或内核态 ETW-TI（需 PPL 权限）。
- **状态类 vs 活动类（`information` vs `activity`）**：`process.yml` 区分静态快照型信息（如 `Process Metadata`）与实时事件型活动（如 `Process Creation`、`OS API Execution`）；在评估遥测覆盖时，静态轮询（如 osquery 定时查进程表）对短生命周期恶意进程存在天然时间窗盲区，不能替代实时事件流。
