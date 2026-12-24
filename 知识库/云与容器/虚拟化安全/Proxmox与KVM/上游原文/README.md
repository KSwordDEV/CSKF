# 上游原文：Proxmox VE 与 KVM/QEMU

本目录保存 [Proxmox与KVM](../README.md) 引用的上游原文副本，原文与补写分开；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 2026-12-24，方式均为 `git clone --depth 1 --filter=blob:none --sparse` 后按路径稀疏检出。

| 项目目录 | 来源 URL | 固定 commit | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `pve-docs/` | https://github.com/proxmox/pve-docs | `a253d3b3f2488a87286ff0e4b444b75ef9c2a970` | GNU Free Documentation License 1.3（`LICENSE`） | `pveum.adoc`（`root@pam`、API Token 与权限分离）；`pvecm.adoc`（Corosync 集群、节点加入、22/tcp SSH 隧道要求）；`pveproxy.adoc`（API/Web 代理入口）；`vzdump.adoc`（备份模式与转储选项）；`qm.adoc`（QEMU 虚拟机、在线迁移与快照/机器版本约束） |
| `qemu/` | https://github.com/qemu/qemu | `096b0687e608d8b29fb16768af27c46bb4a44da1` | GPL-2.0（`LICENSE`；另见 `COPYING`） | `qapi/migration.json`（QMP 迁移参数与统计字段）；`qapi/qmp-dispatch.c`（QMP 命令分发）；`hmp-commands.hx`（HMP 命令定义） |

许可边界：以上两份上游分别为 GFDL-1.3 与 GPL-2.0，**独立归档，不并入自写 MIT 内容**；正文只摘录机制事实和字段名并给出相对链接，不改写或重新许可原文。适用条件：仅用于授权隔离靶场或自建虚拟化实验的版本差异与防御核对，不提供针对第三方部署的攻击步骤。
