# 字段与事件

本目录收录日志字段、事件与跨源检测映射参考卡（[BLUE-HANDOFF.md](../../../../BLUE-HANDOFF.md)「三、日志字段、事件与检测映射」B-FLD-01 至 B-FLD-09）。每张卡给出对应日志源的字段名、字段含义与格式、示例字段值、关联键、只读查询命令与空结果判据，供编写 Sigma 规则、SIEM 查询和跨源取证时直接核对字段名，避免把组名当用户名、把父进程 PID 当子进程 PID 或把 UTC 当本地时间等常见误读。

所有卡片证据状态均为 `文档核对`：字段定义与命令对照官方文档整理，未在真实靶场生成事件日志实测；标「版本核对」或「以 XML / `#fields` 头为准」的字段在不同版本或配置下会变化，写自动规则前先在目标环境抽样核对原始记录。

## 卡片列表

| 编号 | 卡片 | 一句话用途 | 证据状态 |
| --- | --- | --- | --- |
| B-FLD-01 | [Windows安全事件.md](Windows安全事件.md) | 4624/4625/4648/4672/4688/4697/4720/4726/4728/4732/4768/4769/4776/5140/5145 关键字段、组与成员键名区别、Kerberos 十六进制状态码与共享前缀 | 文档核对 |
| B-FLD-02 | [Windows系统事件.md](Windows系统事件.md) | System 7045/7034/7036、WMI-Activity、TaskScheduler、WinRM、PowerShell 4103/4104（分片拼接）与 AMSI 事件字段与通道前提 | 文档核对 |
| B-FLD-03 | [Sysmon事件.md](Sysmon事件.md) | Sysmon 1/3/7/8/10/11/12/13/17/18/19/20/22 字段含义、`ProcessGuid` 关联、默认开关与配置排除排查 | 文档核对 |
| B-FLD-04 | [auditd记录.md](auditd记录.md) | Linux auditd `execve`/`connect`/`openat`/`setuid` 记录字段、`auid`/`serial` 语义、`PROCTITLE` 与 `SOCKADDR` 十六进制解码 | 文档核对 |
| B-FLD-05 | [Zeek日志.md](Zeek日志.md) | `conn`/`http`/`dns`/`smb_*`/`kerberos`/`ntlm`/`ssh` 关键字段、`uid`/`fuid` 关联、TSV 空值与 unset 头部定义 | 文档核对 |
| B-FLD-06 | [Suricata与NetFlow.md](Suricata与NetFlow.md) | Suricata EVE JSON 各 `event_type` 字段、`flow_id` 精度陷阱、时间基准（`timestamp` vs `flow.start`）与 NetFlow v5/v9/IPFIX 流字段对齐 | 文档核对 |
| B-FLD-07 | [云审计日志.md](云审计日志.md) | CloudTrail、Azure Activity/Entra 登录与审核、GCP Audit Log 关键字段、主体与委派链映射、成功/失败判据差异 | 文档核对 |
| B-FLD-08 | [跨源对齐.md](跨源对齐.md) | 时区/夏令时/时钟偏差/采集延迟与 epoch 单位归一、进程 `ProcessGuid`/PID/`LogonId`、SID/`auid`/Entra `userId`/IAM `principalId` 跨源主体对齐方法与陷阱 | 文档核对 |
| B-FLD-09 | [事件缺失判据.md](事件缺失判据.md) | 查不到日志时区分「未发生、配置未开/排除、采集传输丢失或滚动覆盖、权限或查询过滤」四类根因的正对照与只读核查命令 | 文档核对 |
| B-AUDIT-19 | [SaaS审计.md](SaaS审计.md) | Salesforce EventLogFile、Atlassian 审计记录、Snowflake ACCOUNT_USAGE 的登录/权限/导出/集成字段与规则方向 | 文档核对 |

## 使用约定

- 表中命令默认只读查询本地或离线副本日志；远程读取与修改审计策略需在明确授权环境执行。
- 占位符统一用 `<EVENT_ID>`、`<LOG_PATH>`、`<LOG_CHANNEL>`、`<USER>`、`<TARGET_IP>`、`<DOMAIN>`、`<HOSTNAME>`、`<UID>` 等尖括号写法；示例 IP 使用回环、私网或 RFC 5737 文档网段，不写实账号与生产敏感日志内容。
- 规则结构、模板与 correlation 时间窗聚合写法见并列目录 [规则工程](../规则工程/README.md)。
