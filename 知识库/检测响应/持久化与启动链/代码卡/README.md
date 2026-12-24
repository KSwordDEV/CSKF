# 持久化深化代码卡（R-PERS-02/05/06/07）

本目录收录 RED-HANDOFF 第 41 节的代码卡，与 [命令卡](../命令卡/README.md) 配套。每张卡提供离线只读核对脚本，逐段解析与可拼合代码块对应，输出 JSON 报告；证据状态均为文档核对，未在目标平台实测。

| 编号 | 代码卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-PERS-02 | [Windows认证与扩展.md](Windows认证与扩展.md) | Windows 认证包与通知包、Network Provider、COR_PROFILER、Office T1137 与浏览器/IDE 扩展目录核对 | 文档核对 |
| R-PERS-05 | [macOS补缺.md](macOS补缺.md) | LaunchAgents/Daemons、SMAppService/BTM、配置描述文件与 Managed Login Items、授权插件、Periodic/emond、Folder Actions 核对 | 文档核对 |
| R-PERS-06 | [云与SaaS持久化.md](云与SaaS持久化.md) | Entra 应用凭据/FIC/授权同意/PIM eligible、AWS 角色信任与联合令牌、GCP SA key/WIF、邮箱规则与委派导出核对 | 文档核对 |
| R-PERS-07 | [容器与CI持久化.md](容器与CI持久化.md) | Kubernetes 准入 webhook、static Pod、RBAC 聚合与 SA 令牌、GitHub App/Deploy key/OIDC subject、Runner/Job、vSphere VIB 导出核对 | 文档核对 |

## 通用约定

- 脚本均为 Python 3.11+ 标准库实现，保存为卡内首段注释给出的文件名；各段按序拼合后执行 `python3 -m py_compile <FILE>` 校验。
- 配置合并顺序为 `命令行参数 > CSKF_* 环境变量 > JSON 字段 > 默认值`；`--selftest` 只校验配置字段，不访问系统盘或网络。
- 所有卡只读取本地文件与目录，不发起网络请求、不写入系统配置；退出码 0–4（成功、参数、内部、JSON、权限）。
- 平台字段与检测映射依据库内拆解文档与供应商公开文档整理，证据状态为文档核对。

## 相关

- 命令卡：[../命令卡/README.md](../命令卡/README.md)
- 主题入口：[../README.md](../README.md)
- 机制与检测映射：[../Windows启动链全景/README.md](../Windows启动链全景/README.md)、[../Linux持久化全景/README.md](../Linux持久化全景/README.md)、[../macOS持久化/README.md](../macOS持久化/README.md)
- 相邻资料：[../../Sigma规则/README.md](../../Sigma规则/README.md)、[../../../云与容器/云SaaS红队/命令卡/README.md](../../../云与容器/云SaaS红队/命令卡/README.md)、[../../../供应链/README.md](../../../供应链/README.md)

## 来源与许可

库内出处：项目补写（MIT）；通用约定与目录结构依据 [数据契约](../../../../项目文档/数据契约.md) 与 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md) 整理；各卡未实测，证据状态为文档核对。

<!-- kb-navigation:start -->

- [Windows认证与扩展.md](Windows认证与扩展.md)
- [macOS补缺.md](macOS补缺.md)
- [云与SaaS持久化.md](云与SaaS持久化.md)
- [容器与CI持久化.md](容器与CI持久化.md)

<!-- kb-navigation:end -->
