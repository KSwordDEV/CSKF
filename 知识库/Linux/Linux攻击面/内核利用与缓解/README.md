# 内核利用与缓解

本专题回应 RED-HANDOFF 扩展研究方向中「Linux 主机与内核攻击面」组的研究问题：SMEP/SMAP、KASLR、KPTI、CFI、stack protector、slab 随机化、ret2dir、modprobe_path、userfaultfd、io_uring、nftables、netfilter 与内核漏洞。

本页为项目补写的研究专题说明，证据状态为 **文档核对**。正文用于组织资料、核对机制与制定授权环境检查步骤；未归档上游原文，未在真实目标执行，也不把规划、来源报告或静态说明当作实测结论。

## 核心问题拆解

- SMEP/SMAP、KASLR、KPTI、CFI、stack protector、slab 随机化、ret2dir、modprobe_path、userfaultfd、io_uring、nftables、netfilter 与内核漏洞

- 记录条件：组件或系统版本、主体与权限、配置来源、触发输入、失败结果和恢复方式。
- 核对面：正常路径、边界输入、拒绝路径、部分成功/超时以及策略或配置变更后的行为。

## 机制与参与方

Linux 主机边界涉及账户与权限传递、文件与挂载、服务管理、LSM、网络过滤和内核接口。核对时记录发行版、内核版本、补丁、systemd 配置和容器/命名空间状态，区分配置错误、权限边界和内核漏洞。

| 参与方或组件 | 主要作用 | 核对问题 |
| --- | --- | --- |
| 用户与权限 | UID/GID、capability、sudo、polkit 与 PAM | 权限传递、配置文件所有权和环境变量 |
| 文件与进程 | 文件描述符、符号链接、IPC、挂载和命名空间 | 继承、传播和跨命名空间访问 |
| 服务管理 | systemd unit、timer、socket 与环境文件 | 运行用户、路径权限和重载行为 |
| 内核接口 | syscall、LSM、eBPF、模块与网络过滤 | 加载权限、策略模式和版本差异 |
| 审计与日志 | auditd、journald、内核日志和包管理记录 | 字段覆盖、日志权限和留存 |

## 常见失效与判断误区

- 只检查文件权限，忽略 capability、sudoers、polkit 和服务运行账户。
- 挂载传播、符号链接或 /proc、/sys 暴露让受限进程访问宿主资源。
- SELinux/AppArmor 处于宽容模式或 profile 过宽，与实际策略不一致。
- 升级内核、容器运行时或 systemd 单元后，旧配置和模块仍被加载。

## 观测与取证字段

- auditd、auth.log/secure、journald 中的登录、sudo 和权限拒绝。
- 进程 capability、namespace、cgroup、挂载和文件描述符。
- LSM 策略状态、内核模块、eBPF 程序和内核日志。
- systemd 单元、timer、包安装脚本和配置差异。

记录时同时保存时间来源、主体标识、对象标识、策略/版本、请求或会话标识和结果；跨主机或跨云调查先校验时钟与时区。日志缺失时先检查采集配置、过滤规则和版本，再判断为未发生。

## 授权环境验证步骤

1. 在隔离虚拟机记录发行版、内核、LSM 和默认权限基线。
2. 用普通测试用户核对文件/目录、sudo、polkit 和服务单元权限。
3. 测试命名空间、挂载传播与 LSM 强制模式对访问的实际限制。
4. 记录恢复：卸载测试模块、还原 policy 和单元文件并核对日志。

验证前确认书面授权、隔离环境和快照；只生成合成身份与测试数据。每一步记录前置条件、实际观察、失败分支和恢复结果。

## 资料线索

以下为公开文档、标准或工具的检索线索，正式引用前核对版本、条款与许可：

- Linux 内核文档、man-pages、capabilities 与 namespaces 文档
- systemd、SELinux、AppArmor 与 auditd 官方文档
- MITRE ATT&CK Linux 技术与 CIS Linux Benchmark
- 发行版安全公告与 LWN 等公开内核资料

## 目录关系

- [上级分组](../README.md)
- 本专题属于 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 候选研究方向的交付入口。

## 来源与适用

本页为项目补写内容，采用 MIT 许可；编写日期 2026-12-24，作者 WangWei_CM。材料依据为 RED-HANDOFF 表格中的研究问题及上列公开标准/文档线索，未保存第三方原文；引用或再分发第三方资料时遵循其原许可。
