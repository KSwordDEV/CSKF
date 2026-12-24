# Proxmox 与 KVM 虚拟化攻击面

本文对应 `RED-HANDOFF.md` 的 R-AUDIT-41 行，范围包括 Proxmox VE 管理面与认证、集群/存储/迁移接口、虚拟机与宿主权限边界、快照/备份与版本差异。全文只做机制拆解与防御核对，示例主机、用户、存储与 ID 均使用 `<UPPER>` 占位符或私网网段，不提供针对第三方部署的攻击步骤。证据状态：**静态摘录**（对照固定 commit 的官方文档与 QEMU QMP 定义摘录，未在本机部署 Proxmox 或 QEMU 靶场）。

## 1. 范围与上游原文

机制拆解基于以下库内原文副本，完整来源、commit、许可与校验值见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：

- [pve-docs: pveum.adoc](上游原文/pve-docs/pveum.adoc)、[pvecm.adoc](上游原文/pve-docs/pvecm.adoc)、[pveproxy.adoc](上游原文/pve-docs/pveproxy.adoc)、[vzdump.adoc](上游原文/pve-docs/vzdump.adoc)、[qm.adoc](上游原文/pve-docs/qm.adoc)
- [qemu: qapi/migration.json](上游原文/qemu/qapi/migration.json)、[qapi/qmp-dispatch.c](上游原文/qemu/qapi/qmp-dispatch.c)、[hmp-commands.hx](上游原文/qemu/hmp-commands.hx)

## 2. 机制与材料拆解

### 2.1 管理面与认证：root@pam 与 API Token

[pveum.adoc](上游原文/pve-docs/pveum.adoc) 第 45–47 行规定用户标识形式为 `<userid>@<realm>`，第 69–71 行写明 `root` 用户可通过 Linux PAM realm 登录且是「unconfined administrator」，不可删除。第 60–63 行还给出用户禁用/过期后的会话边界：已存在的任务（例如终端会话）不会因用户禁用或到期自动终止。这一条对事件响应直接相关：撤销账号不等于终止已建立的 API/终端会话。

第 84–116 行 `[[pveum_tokens]]` 说明 API Token 提供对大多数 REST API 的无状态访问，但虚拟机/系统控制台端点例外，仍需用户 privileges；Token 分两类：
- **Separated privileges**（默认新建行为）：Token 需由 ACL 显式授权，有效权限是用户权限与 Token 权限的交集；
- **Full privileges**：Token 权限与所属用户相同，原文要求「Disable Privilege Separation only when the integration genuinely needs the user's full permissions」。

Token 可设 `expire`（Unix epoch 秒），过期后认证代码拒绝请求；Token 值仅在生成时显示一次；调用时设置 HTTP 头 `Authorization` 为 `PVEAPIToken=USER@REALM!TOKENID=UUID` 形式。审计关注点：是否给 `root@pam` 或高权限用户创建了 Full privileges Token、是否缺失 `expire`、以及 `PVEAPIToken` 出现在代理/应用日志中。

[pveproxy.adoc](上游原文/pve-docs/pveproxy.adoc) 对应 REST API 与 Web 管理入口；管理面认证日志、HTTP 访问日志与 Token 审计记录是还原管理操作的第一手材料。

### 2.2 集群通信与迁移接口

[pvecm.adoc](上游原文/pve-docs/pvecm.adoc) 第 27–38 行说明 `pvecm` 用 Corosync Cluster Engine 组成多主集群，节点可执行所有管理任务，配置通过 Corosync 实时复制到所有节点；`pmxcfs` 承载配置文件分发。第 62–72 行列出集群要求，明确「An SSH tunnel on TCP port 22 between nodes is required」，并建议为集群流量使用独立物理网卡、2 节点集群可配 QDevice 外部投票。集群的信任因此同时落在 Corosync 通信、节点间 SSH 与共享配置分发三条链上：任一节点的 `root` 权限或 SSH 信任被滥用，都可能横向影响全集群配置。

[qemu/qapi/migration.json](上游原文/qemu/qapi/migration.json) 定义 QMP 迁移参数与统计字段（含 `mbps`、`downtime-bytes`、`multifd-bytes`、`postcopy-requests`、`duplicate`/`normal` 页统计等，各带 since 版本注释）；[qapi/qmp-dispatch.c](上游原文/qemu/qapi/qmp-dispatch.c) 实现 QMP 命令分发；[hmp-commands.hx](上游原文/qemu/hmp-commands.hx) 定义 HMP 命令。QMP/HMP 是 KVM/QEMU 管理面：能访问 QMP socket 或 HMP 监视器的主体，可影响虚拟机状态与迁移，因此监视器 socket 的文件权限和所在管理网络是宿主边界的重要组成。

[qm.adoc](上游原文/pve-docs/qm.adoc) 中可见版本差异线索：第 169 行提到实时迁移与含 RAM 快照依赖机器版本兼容，第 230–233 行说明含 RAM 快照无法直接更改机器版本、需要加载快照挽救数据，第 870 行指出保存/恢复内存的操作（快照、实时迁移、休眠）受相关特性约束，第 1094 行提到启用 VNC clipboard 时不能实时迁移。升级前后核对机器版本、快照类型与迁移前提，可避免因版本差异误判迁移失败为攻击行为。

### 2.3 快照、备份与存储面

[vzdump.adoc](上游原文/pve-docs/vzdump.adoc) 描述 `vzdump` 备份方式与转储选项；[qm.adoc](上游原文/pve-docs/qm.adoc) 第 1638–1641 行列出快照模式备份与运行中 VM 无 RAM 快照。备份与快照既是恢复能力也是证据来源：备份目标（如 PBS 或独立存储）若与集群共享同一管理员凭据域，删除快照/备份会同时破坏恢复与取证材料。原文与补写分开，具体备份存储配置按现场版本核对。

### 2.4 版本差异与核对前提

- `pve-docs` 与 `qemu` 固定在不同 commit，Proxmox VE 随版本切换 QEMU 机器版本、默认特性与备份实现；核对 `qm.adoc` 中关于含 RAM 快照、实时迁移与 VNC clipboard 的限制时，须先读取现场 PVE 版本对应的文档，不把固定 commit 的描述当作所有版本的行为。
- `pveum.adoc` 的 API Token 权限分离与 `expire` 字段是原文明确给出的能力；旧版或自定义 realm 下字段名称与默认值可能不同，核对以现场 `pveum` 输出为准。
- `qapi/migration.json` 中每个统计字段带有 `since` 版本注释（例如 `multifd-bytes` 自 3.0、`postcopy-requests` 自 2.7），低版本 QEMU 不会输出全部字段；缺失字段不等于迁移未发生。
- 管理面日志是否覆盖 `PVEAPIToken` 与 `Authorization` 头取决于代理日志格式；按最小字段原则应记录 Token ID 与主体而不记录 Token 值。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 管理面认证与 Token 异常 | `pveproxy`/API 访问日志中的 `Authorization: PVEAPIToken=...`、`caller` 主体、来源 IP、Token `expire` 与权限分离位 | 自动化备份/编排工具使用 Token 属正常；核对 Full privileges、无过期时间、异常来源 IP |
| 已禁用主体仍活跃 | `pveum` 用户禁用/过期事件与后续任务日志 | 任务启动时间早于禁用时间属原文允许的存量会话；按会话创建时间区分 |
| 集群配置复制与节点加入 | Corosync 成员变更、`pvecm add`/`del` 记录、`pmxcfs` 配置文件哈希变化、节点间 22/tcp SSH 连接 | 计划内扩缩容与网络抖动会触发；与变更单及节点证书/指纹核对 |
| 迁移与 QMP/HMP 调用 | 迁移任务日志、QMP 命令审计、`migration.json` 统计字段（迁移速率、停机时间、postcopy 请求）、宿主 QMP socket 访问 | 负载均衡和高可用切换会产生正常迁移；核对发起主体、源/目标节点及时间窗 |
| 快照/备份删除 | `vzdump` 任务记录、存储侧对象删除事件、快照列表差异 | 例行保留策略清理会命中；与备份策略白名单及恢复窗口核对 |
| 虚拟机到宿主边界 | 宿主 `qemu`/`kvm` 进程异常子进程、非常规设备/直通设备变更、QMP socket 权限变更 | 热插拔与virtfs/共享目录为合法功能；按资产基线核对设备与 capability 变更 |

ATT&CK 映射：已确认 `T1078.003`（Valid Accounts: Local Accounts，`root@pam` 本地 PAM 管理员）、`T1490`（Inhibit System Recovery，删除快照/备份阻碍恢复）。集群配置分发、QMP/Migration 横向移动的 ATT&CK 编号 **写卡时核对**，不凭猜测补 ID。

核对清单（仅隔离自建 PVE/KVM 实验环境）：

1. 列举用户与 realm，标记 `root@pam` 与具备管理员权限的账号；检查 API Token 的权限分离位、ACL 与 `expire`。
2. 核对集群节点列表、Corosync 环与节点间 22/tcp SSH 信任，记录未知节点或指纹变化。
3. 检查 QMP/HMP socket 路径与权限，确认管理网络隔离。
4. 对照现场版本核对 VM 机器版本、含 RAM 快照与实时迁移前提，区分版本不兼容与异常迁移。
5. 核对备份目标、保留策略与删除审计，确保备份管理员凭据与虚拟化管理员凭据分离。

### 3.1 只读核对片段（不执行迁移或删除）

以下片段只比对本地导出的管理面日志与快照清单，不调用 PVE API 写接口、不访问 QMP socket。

```bash
# 输入：<AUDIT_JSON> 为授权隔离环境导出的管理面访问日志（JSON Lines，已脱敏）。
# 作用：统计 PVEAPIToken 认证来源分布与失败比例，定位异常管理入口。
# 注意：只输出 Token 标识与聚合计数，不打印 Authorization 完整值。
jq -rs '
  map(select(.auth_scheme == "PVEAPIToken")) |
  group_by([.token_id, .remote_addr])[] |
  {
    token_id: .[0].token_id,
    remote: .[0].remote_addr,
    requests: length,
    denied: (map(select(.status >= 400)) | length),
    first: (map(.ts) | min),
    last: (map(.ts) | max)
  }
' <AUDIT_JSON>
```

条件：日志格式已按最小字段原则脱敏，且仅覆盖自建隔离集群；若日志中未记录 `token_id`，须先从代理访问日志补齐白名单字段再做统计。
检测/噪声：自动化编排与备份系统长期固定来源调用属正常；将新增来源 IP、高失败比例与 Full privileges Token 三项叠加作为复核条件。

### 3.2 证据缺口登记

| 缺口场景 | 可验证结论 | 不可推断结论 |
| --- | --- | --- |
| 只有集群配置副本，无管理面认证日志 | 当前用户、ACL、Token 与集群节点配置 | 谁在何时创建或使用了某个 Token |
| 只有迁移任务结果，无 QMP 审计 | 迁移发生的时间与源/目标节点 | 迁移指令由哪个管理主体下发 |
| 只有备份策略，无存储侧对象日志 | 策略规定的保留窗口 | 备份对象是否被提前删除或外泄 |

## 4. 来源与许可

- 来源：`proxmox/pve-docs`（Proxmox Server Solutions GmbH）、`qemu/qemu`（QEMU 项目），原始地址与固定 commit 见 [上游原文/README.md](上游原文/README.md)；库内相对链接见第 1 节。
- 取得时间：2026-12-24；许可：pve-docs 为 GNU Free Documentation License 1.3，QEMU 为 GPL-2.0；**独立归档，不并入自写 MIT 内容**。正文为库内补写（MIT），只摘录机制事实并给出相对链接，未改写或重新许可原文。
- 适用条件：用于授权隔离虚拟化实验的版本核对与防御设计；证据状态为 `静态摘录`，未在本机部署 Proxmox VE 或 QEMU、未执行迁移/快照/备份操作。上游原文内部跨页链接未展开。
