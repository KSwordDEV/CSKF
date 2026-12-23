# Kerberos 基础票据操作（R-IDN-03）

- 服务：Kerberos KDC 与本地 Kerberos 票据缓存 ｜ 端口：88/udp、88/tcp ｜ 动作：查看、申请、验证和销毁 TGT/TGS，检查 ccache 与 keytab，处理无缓存与 KDC 不可达分支 ｜ 工具：`kinit`、`klist`、`kdestroy`、`kvno`、`ktutil` ｜ 适用系统与版本：Kali GNU/Linux Rolling（MIT Kerberos 1.22.3；本地隔离 MIT KDC 实测） ｜ 前提：仅在授权的 Kerberos 域或隔离 KDC 中操作；需要正确的 `<REALM>`、KDC 地址、DNS/主机解析与账户口令或 keytab；本机未制造时钟偏差，时钟偏差分支按文档核对 ｜ 占位符：`<REALM>`、`<USER>`、`<PASSWORD>`、`<KEYTAB>`、`<CCACHE>`、`<SPN>`、`<KDC_HOST>` ｜ 证据状态：靶场实测

## 查看与申请票据

`klist -c <CCACHE>`
条件：需要读取指定 ccache 文件中的当前票据时使用；`<CCACHE>` 为本地票据缓存路径。
作用：列出默认 principal、有效期与服务票据；无缓存时返回 `No credentials cache found`，可先确认 `KRB5CCNAME` 或 `-c` 是否指向正确文件。
`KRB5CCNAME=<CCACHE> klist`
条件：需要临时指定环境变量中的 ccache 而不改系统配置时使用。
作用：`KRB5CCNAME` 选择票据缓存，`klist` 显示其中的 TGT/TGS；与 `klist -c` 结果一致。
`KRB5CCNAME=<CCACHE> kinit <USER>@<REALM>`
条件：KDC 可达、主机名与 `<REALM>` 配置正确、账户口令已知且账户允许交互认证时使用。
作用：向 KDC 申请初始 TGT 并写入指定 ccache；交互终端会提示输入口令，测试脚本可通过标准输入提供，避免把口令写入命令历史。
`KRB5CCNAME=<CCACHE> kinit -k -t <KEYTAB> <SPN>@<REALM>`
条件：已有授权 keytab 且该 keytab 对应的服务账号可申请初始票据时使用；keytab 属高敏凭据。
作用：`-k` 使用 keytab 替代口令，`-t <KEYTAB>` 指定 keytab 路径；成功后 ccache 中出现对应 principal 的 TGT。
`kvno <SPN>`
条件：当前 ccache 已有 TGT，且需要验证某服务 SPN 可申请服务票据时使用。
作用：向 KDC 请求 `<SPN>` 的服务票据并打印 KVNO；`klist` 随后可看到新增的 `HTTP/...` 等服务票据。
`kdestroy -c <CCACHE>`
条件：测试结束或切换身份前需要销毁指定 ccache 时使用。
作用：清空 `<CCACHE>` 中的票据；随后 `klist -c <CCACHE>` 应回到无缓存状态。

## 票据与 keytab 排错

`klist -k -t <KEYTAB>`
条件：需要在不发起认证的情况下核对 keytab 内 principal、KVNO 与时间戳时使用。
作用：列出 keytab 条目；文件不存在或路径错误时返回 `Key table file ... not found`。
`KRB5_TRACE=/dev/stderr kinit <USER>@<REALM>`
条件：`kinit` 失败且需要定位 KDC 请求、预认证或时钟错误时使用。
作用：把 MIT Kerberos 调试信息输出到标准错误，可看到请求的 KDC、加密类型与错误码；输出可能含敏感 principal 信息。
`kinit nonexistent@<REALM>`
条件：验证客户端对错误 realm 或不存在 KDC 的失败输出时使用。
作用：在本地未配置该 realm 时返回 `Cannot find KDC for realm "..."` 或类似错误，用于区分名称错误与网络问题。
`ktutil`
条件：需要通过交互式工具查看、添加或删除 keytab 条目时使用；自动化场景优先用 `kinit -k` 与 `klist -k -t`。
作用：进入 MIT keytab 管理工具；修改 keytab 前应确认目标权限与备份，生产环境不要随意覆盖。

## 预期输出与失败分支

- `klist: No credentials cache found (filename: ...)`：尚未 kinit、ccache 已销毁或 `KRB5CCNAME` 指向错误文件；先检查缓存路径。
- `kinit: Cannot find KDC for realm "..."`：`/etc/krb5.conf` 的 realm/KDC 配置、DNS 或 `<KDC_HOST>` 不可达；核对 realm 名称与 88 端口。
- `Clock skew too great`：客户端与 KDC 时间偏差超过允许时钟偏移；先同步时间（NTP/chrony），不要在命令中绕过校验；本机未制造该偏差，按 MIT Kerberos 文档核对。
- `Preauthentication failed` 或反复提示口令：账户口令错误、账户状态受限或 KDC 要求预认证；确认 `<USER>`、口令与域策略。
- `kinit: Key table file '...' not found`：`<KEYTAB>` 路径错误或文件未部署；检查权限，不要将 keytab 复制到无关位置。
- `kvno` 返回 `Server not found in Kerberos database`：`<SPN>` 未注册或拼写错误；先用 `klist` 确认已有 TGT，再核对服务主体名称。
- 使用自建 KDC 时 `kinit` 成功但 `klist` 仍为空：检查 `KRB5CCNAME` 是否被 shell 覆盖，确认命令与 `klist` 使用同一缓存路径。

## 对应检测观测

- 域控 4768（AS-REQ/TGT）与 4769（TGS-REQ）事件、失败错误码、客户端 IP 与加密类型；异常大量 TGT 请求可对应口令猜测或票据枚举。
- 主机侧 `kinit`/`klist`/`kdestroy` 命令历史、`/tmp` 或用户目录下 ccache 文件创建与访问、keytab 文件读取与权限变化。
- `KRB5_TRACE` 调试输出与 KDC 日志中的预认证失败、时钟偏差或未知 principal；同时观察 88/tcp/udp 连接。
- 对服务票据的异常请求（如对多个 SPN 批量 `kvno`/GetST）应结合 4769 服务名、来源账户与目标服务日志关联。

## 来源与许可

- MIT Kerberos 1.22.3 `kinit`/`klist`/`kdestroy`/`kvno`/`ktutil` 手册与 `kadmin.local` 文档（Kali GNU/Linux Rolling 本地隔离 KDC 实测，2026-12-23）。
- MIT Kerberos 项目文档：realm 配置、keytab、时钟偏差与预认证；`krb5.conf(5)`、`kinit(1)`、`klist(1)`。
- 许可：MIT Kerberos MIT License；本卡仅记录隔离环境命令与失败分支，实际域操作需遵守授权范围。
