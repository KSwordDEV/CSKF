# Sigma 规则编写模板

适用系统与版本：Sigma 规范 v2.1.0（含 Correlation Rules 规范）与 pySigma 0.x；目标日志源涵盖 Windows Security/Sysmon、PowerShell Operational、System 服务日志、Linux auditd 进程执行、Zeek/DNS 查询及 AWS CloudTrail 审计事件 ｜ 权限与前提：本地编辑与离线转换权限（Python 3、`pysigma` 与目标后端插件）；规则上线依赖源端已开启对应审计与采集（如 4688 命令行 GPO、PowerShell 4104 GPO、Sysmon 安装配置、CloudTrail Trail `IsLogging`） ｜ 完整命令：`sigma convert -t <TARGET> -p <PIPELINE> <RULE_PATH>`（批量转换需把被引用的子规则与 correlation 规则一起作为输入传入转换器）；合成测试事件用 Python `json.dumps` 生成到 `<LOG_PATH>` 或离线测试目录 ｜ 预期输出或字段样例：`sigma convert` 退出码 0 输出后端查询；正测试样例（含合成标记的命令/事件）满足选择段逻辑，负测试样例（白名单/正常路径/低计数）不满足 ｜ 失败或空结果判据：正样例不命中先查字段名是否匹配后端映射、正则子集是否含 `\d` 等不支持元字符、选择段布尔连接符是否写反；负样例也命中先查过滤段是否被写进正向条件或 `1 of them` 误包了 filter 段 ｜ 对应事件与日志字段：模板使用 `<EVENT_ID>` 取值如 4688、4104、7045、4625、4624、4728/4732 及 Sysmon 1；测试输入日志路径占位 `<LOG_PATH>`，规则文件占位 `<RULE_PATH>` ｜ 来源与许可：SigmaHQ 规范 v2.1.0（Public Domain）与库内既有 Sigma 示例交叉核对，2026-12-24 取得；模板文本为本项目补写（MIT），未在靶场实测 ｜ 证据状态：文档核对

## 适用系统与版本

本卡给出按事件/技术分类的可直接复制修改的 Sigma 模板，并配套说明选择段结构、时间窗写法、误报排除与测试样例构造方法。使用前阅读 [Sigma 规则结构与字段映射](Sigma规则结构.md) 了解修饰符与字段映射约束，以及本目录字段表确认目标字段实际叫什么：

- Windows 字段对照：[Windows 安全事件字段表](../字段与事件/Windows安全事件.md)、[Windows 系统与应用事件字段表](../字段与事件/Windows系统事件.md)、[Sysmon 事件类型表](../字段与事件/Sysmon事件.md)。
- Linux / 网络 / 云字段对照：[Linux auditd 字段表](../字段与事件/auditd记录.md)、[Zeek 日志字段表](../字段与事件/Zeek日志.md)、[云审计日志字段表](../字段与事件/云审计日志.md)。
- Sigma 规范离线原文（库内已归档）：[Rules Specification v2.1.0](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-rules-specification.md)、[Correlation Specification](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-correlation-rules-specification.md)。

**关于「时间窗」的关键规范事实（v2.1.0）**：旧版资料常在普通规则顶层写 `timeframe: 5m` 配合 `count()`（老 Sigma 语法）。在本库归档的 **Sigma Rules Specification v2.1.0 正文已不包含顶层 `timeframe` 属性**——现代多事件时间窗聚合写在独立的 **`correlation:` 块（或独立 meta-rule 文件）**里，用 `timespan`（格式为数字加一个小写单位字母：`10s`、`15m`、`2h`、`1d`，**不能写 `1h30m`，要换算成 `90m`**）声明时间窗。因此下文的「时间窗模板」统一采用规范 v2.1.0 的 `correlation` 结构；若你维护的后端仍只支持旧式 `timeframe` 查询语法，需按该后端转换插件文档单独处理。

## 权限与前提

- 本地编写与转换模板只需只读规则文件、在测试目录写转换结果；**不需要也不应在未授权主机上执行模板中的可疑命令行字符串**（下文所有测试输入都是直接写 JSON 文本的静态合成事件，不执行命令本身）。
- 模板中的 `id:` 均为合法的合成 UUID 字符串（满足 UUID 格式校验），**部署多套模板前必须为每条规则重新生成唯一 UUID**（例如 `python3 -c "import uuid; print(uuid.uuid4())"`），同时按需给规则填唯一 `name:` 供 correlation 引用。
- 模板中的占位符统一尖括号：`<USER>`、`<DOMAIN>`、`<TARGET_IP>`、`<HOSTNAME>`、`<MARKER>`（合成测试标记字符串）、`<RULE_PATH>`、`<LOG_PATH>`、`<TARGET>`（转换 target 名）、`<PIPELINE>`（转换 pipeline 名）。把占位符用于 `title`/`id` 以外的值字段时，**最终部署前要把占位符替换成真实业务值或管道变量**——不要把字面 `<USER>` 留在生产规则里导致规则匹配不到任何人（检测规则不是命令卡，`<...>` 占位在 Sigma 值字段里会被当作普通字符匹配！）。本模板代码块中用尖括号占位处都明确注释了用途。
- 关于字段名：以下模板默认使用 Sigma 标准抽象字段名（如 Windows 进程创建的 `Image`、`CommandLine`、`ParentImage`；`dns_query` 类别的 `query`）。**如果后端管道不做自动字段映射**（例如直接把规则喂给按原始 Sysmon XML 平铺键建索引的管道），需先确认目标字段在索引中的真实键名（如 Sysmon 1 原始平铺索引里可能也叫 `Image`/`CommandLine`，而 ECS 索引里是 `process.executable`/`process.command_line`）。

## 完整命令

以下命令用于在本地对模板文件做离线转换验证与合成事件离线匹配测试（只读规则文件，转换结果输出到标准输出或测试输出目录）。

### 1. 离线转换单模板文件与多文档 correlation 集合

```bash
# 1) 查看本机可用 target 与 pipeline（名字以本机插件输出为准）
sigma plugin list
sigma list targets 2>/dev/null || true
sigma list pipelines 2>/dev/null || true

# 2) 转换单文件模板（把 <TARGET> 换成如 splunk、es-qs/dsl 等本机插件支持的 target 名，<PIPELINE> 换成对应处理管道名）
sigma convert -t <TARGET> -p <PIPELINE> "<RULE_PATH>"

# 3) 转换包含 correlation 的规则：被引用的子规则必须与 correlation 规则一起交给转换器，
#    把相关 .yml 放在同一目录 <RULE_DIR> 下整体转换，避免 pySigma 找不到 rules 引用的规则 id/name
sigma convert -t <TARGET> -p <PIPELINE> "<RULE_DIR>"
```

参数说明：`sigma convert` 对目录输入会扫描目录下规则文件（包括子目录，具体参数以 `sigma convert --help` 为准）；`-p` 可重复指定多个处理管道（先后顺序影响字段映射与值转换）；转换结果应人工检查三点：(a) 索引/通道/数据源过滤是否生成；(b) 字段名是否已映射成目标 SIEM 字段；(c) 排除条件是否带 `NOT`（而不是把 filter 变成了正向条件）。

### 2. 生成合成测试事件 JSONL（不执行任何攻击命令，仅写测试文本）

```bash
python3 - <<'PY'
import json

# 把下面 JSON 写成符合目标后端字段结构的测试文档（示例用原始平铺字段名 Image/CommandLine/EventID，
# 若你的 pipeline 映射到 ECS process.executable 等字段，请按映射后的字段名生成测试文档，
# 或直接在测试环境用 Sigma 转换出的查询对测试数据做后端回放验证）。
positive = {
    "EventID": 1,
    "Image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
    "CommandLine": "powershell.exe -NoProfile -enc <SYNTH_BASE64_LAB>",
    "ParentImage": "C:\\Windows\\System32\\cmd.exe",
    "Computer": "<HOSTNAME>",
    "User": "<DOMAIN>\\<USER>",
    "timestamp": "2026-12-24T08:00:01Z"
}
negative = {
    "EventID": 1,
    "Image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
    "CommandLine": "powershell.exe -NoProfile -Command Get-ChildItem",
    "ParentImage": "C:\\Windows\\System32\\explorer.exe",
    "Computer": "<HOSTNAME>",
    "User": "<DOMAIN>\\<USER>",
    "timestamp": "2026-12-24T08:00:05Z"
}
out_path = "<LOG_PATH>"  # 替换为测试输出 jsonl 文件路径，如 /tmp/sigma_synth_events.jsonl
with open(out_path, "w", encoding="utf-8") as f:
    for obj in (positive, negative):
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
print("wrote synthetic test documents to", out_path)
PY
```

代码说明：这里只生成 JSON 测试文件，不执行 `powershell.exe`；注意 `-enc` 后占位值 `<SYNTH_BASE64_LAB>` 是文本标记，若测试 `-enc` 正则或 base64 修饰符规则，请用 Python `base64.b64encode(b'synthetic-lab-command')` 离线生成合法 Base64 字符串填入，确保编码串本身合法可解码。

## 预期输出或字段样例

### 模板 1：Windows 进程创建——编码/混淆 PowerShell 启动（Sysmon 1 或进程创建类别）

适用数据源：`category: process_creation, product: windows`（后端管道映射到 Sysmon 1 或 Security 4688；若直接限定 Sysmon 用 `product: windows, service: sysmon` 并按需加 `EventID: 1`；若限定 Security 4688 用 `product: windows, service: security` 加 `EventID: 4688`）。

```yaml
title: Lab PowerShell Encoded Command Template
id: 10000001-0000-4000-8000-000000000001
name: lab_ps_encoded_command_template
status: experimental
description: Detects PowerShell launched with encoded command style flags for offline template validation
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    service: sysmon
detection:
    selection:
        EventID: 1
        Image|endswith:
            - '\powershell.exe'
            - '\pwsh.exe'
        CommandLine|contains|windash: '-enc'
    filter_explicit_lab_only:
        # 仅在需要收窄到特定测试标记时启用，正常生产模板可去掉 filter 与 and not filter_explicit_lab_only
        CommandLine|contains: '<SYNTH_MARKER>'
    condition: selection
fields:
    - Image
    - CommandLine
    - ParentImage
    - User
    - Computer
falsepositives:
    - Legitimate administrative automation using encoded scripts or configuration management agents
level: medium
tags:
    - attack.execution
    - attack.t1059.001
```

要点与误报说明：
- 本模板只保留正向 `selection` 与 `condition: selection`，未留未引用的过滤块；添加白名单排除段时务必同步改 `condition`（或删掉不用的选择段，避免未引用块干扰维护）。
- `CommandLine|contains|windash: '-enc'` 会匹配 `-enc` 及其横杠/斜杠变体（如 `/enc`），也能命中 `-encodedcommand`（因为 `contains` 是子串包含）；但它**也会误命中 `-encoding` 参数**（PowerShell 正常脚本常用 `-encoding UTF8` 传参）！若要精确匹配 `-enc` 或 `-encodedcommand` 参数 token，可把该条件改为正则选择段：
  `CommandLine|re: '-(enc|encodedcommand)([ \t]|$)'`（大小写敏感默认开，若需忽略大小写用 `CommandLine|re.i: '-(enc|encodedcommand)([ \t]|$)'`；注意正则子集不支持 `\s`，所以用 `[ \t]` 字符类匹配参数后的空白或直接到字符串末尾的 `$` 锚点）。用这条正则替换 `selection` 中的 `CommandLine|contains|windash` 一行即可减少 `-encoding` 误报。

### 模板 2：PowerShell Script Block Logging 4104——含空格边界正则与排除段

适用数据源：Windows PowerShell Operational 通道 `EventID: 4104`（需开启脚本块 GPO 日志）。演示正则 PCRE 子集安全写法（`[0-9]`/`[ \t]` 代替 `\d`/`\s`）与 `selection and not filter` 结构。

正则大小写说明：内联标志 `(?i)` 不属于规范附录列出的 PCRE 子集语法（部分后端支持、部分转换插件报错），Sigma 标准的大小写忽略写法是子修饰符 `|re.i`（如 `ScriptBlockText|re.i: ...`）。下面模板统一用规范支持的字符类与 `|re.i`：

```yaml
title: Lab PowerShell 4104 DownloadString Web Client Template
id: 10000003-0000-4000-8000-000000000003
name: lab_ps_4104_downloadstring_webclient
status: experimental
description: Detects script blocks containing DownloadString or WebClient download method names
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    service: powershell
detection:
    selection:
        EventID: 4104
        ScriptBlockText|contains:
            - 'DownloadString'
            - 'DownloadFile'
    selection_token:
        # 规范 PCRE 子集：[A-Za-z0-9_] 代替 \w，[ \t] 代替 \s；re.i 让正则忽略大小写
        ScriptBlockText|re.i: '(^|[ \t(;])(iwr|irm|curl)[ \t]+https?://'
    filter_benign_marker:
        ScriptBlockText|contains: '# approved-admin-script'
    condition: (selection or selection_token) and not filter_benign_marker
fields:
    - ScriptBlockId
    - MessageNumber
    - MessageTotal
    - ScriptBlockText
    - Path
falsepositives:
    - Internal deployment scripts that download packages over HTTP(S) without the approved comment marker
    - Security training or documentation review scripts displaying command strings
level: medium
tags:
    - attack.execution
    - attack.t1059.001
    - attack.t1105
```

误报与测试判据：
- 正测试：合成 `ScriptBlockText: "$wc = New-Object Net.WebClient; $wc.DownloadString('http://192.0.2.10/a.txt')"` → `selection` 命中（含 `DownloadString`），`filter_benign_marker` 不含批准注释 → 应命中。
- 负测试：合成 `ScriptBlockText: "# approved-admin-script\nInvoke-WebRequest http://<INTERNAL_MIRROR>/pkg"` → `filter_benign_marker` 命中 → `not filter` 排除，不告警。
- 注意 `selection` 字段值列表默认 OR：写 `'DownloadString'` 或 `'DownloadFile'` 任一出现即命中；若要求同一脚本块两个词都出现需写 `ScriptBlockText|contains|all: [...]`。
- 长脚本跨 `MessageNumber` 分片：若 `DownloadString` 与 `http://` 被拆在不同分片，`ScriptBlockText` 单字段在分片文档里不完整，单文档匹配可能漏掉跨片组合——本模板用 `contains` 单关键词列表（同一分片内出现即命中）降低跨片漏报，但仍需接受分片截断带来的固有限制。

### 模板 3：System 服务安装 7045——未加引号可疑路径与 Temp 目录服务路径

适用数据源：`System` 通道 `EventID: 7045`（提供程序 Service Control Manager；对应字段表见 [Windows 系统与应用事件字段表](../字段与事件/Windows系统事件.md)）。与 Security 4697（`ServiceFileName`）区别：7045 的二进制路径字段是 `ImagePath`。

```yaml
title: Lab Windows Service Installed From Temp Path Template
id: 10000004-0000-4000-8000-000000000004
name: lab_win_service_from_temp_7045
status: experimental
description: Detects System 7045 service creation pointing to user temp or AppData directories
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    service: system
detection:
    selection:
        EventID: 7045
        ImagePath|contains:
            - '\AppData\Local\Temp\'
            - '\Windows\Temp\'
            - '\Users\Public\'
    filter_known_updaters:
        # 占位白名单示例：部署前替换为组织内已知合法的临时目录更新程序路径模式或删除该 filter
        ServiceName|startswith: '<TRUSTED_UPDATER_PREFIX>'
    condition: selection and not filter_known_updaters
fields:
    - ServiceName
    - ImagePath
    - AccountName
    - ServiceType
    - StartType
    - Computer
falsepositives:
    - Legitimate software installers or enterprise deployment agents that run services from staging temp directories
level: high
tags:
    - attack.persistence
    - attack.t1543.003
```

正测试合成 JSON 字段：`EventID: 7045`、`ImagePath: "C:\\Windows\\Temp\\synth_svc.exe -arg"`、`ServiceName: "SynthSvc7045"` → 命中。负测试：`ImagePath: "C:\\Windows\\System32\\svchost.exe -k netsvcs"` 不含 Temp 路径 → 不命中。若需要补充 Security 日志覆盖，可另写姊妹规则用 `product: windows, service: security` + `EventID: 4697` + `ServiceFileName|contains`（字段名不同，不要在 4697 里照抄 `ImagePath`）。

### 模板 4：域/本地特权组新增成员 4728 与 4732（注意组名与被加成员的键名差异）

适用数据源：`Security` 日志 `EventID: 4728`（全局安全组成员添加，域控）/ `4732`（本地安全组成员添加，成员机或 DC）。`TargetUserName`/`TargetSid` 是**组**，`MemberSid`/`MemberName` 才是**被加入的成员**。

```yaml
title: Lab Privileged Group Membership Added Template
id: 10000005-0000-4000-8000-000000000005
name: lab_privileged_group_member_added
status: experimental
description: Detects members added to privileged groups by TargetSid (built-in Administrators) or Domain Admins RID suffix
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    service: security
detection:
    selection_builtin_admin:
        EventID: 4732
        TargetSid: 'S-1-5-32-544'        # 内置 Administrators 组恒定 SID（即使本地组被改名也命中）
    selection_domain_admins:
        EventID: 4728
        TargetSid|endswith: '-512'       # Domain Admins RID 512 后缀（配合前缀 S-1-5-21- 更严）
    filter_machine_account_member:
        # 机器账户被加入特定计算机管理组等正常自动化场景可在此按需排除，示例排除成员名为机器$形态：
        # 注意 TargetUserName 是组名，机器成员名在 MemberName；若 MemberName 为空(-)时 ends-with 不匹配不会误排
        MemberName|endswith: '$'
    condition: (selection_builtin_admin or selection_domain_admins) and not filter_machine_account_member
fields:
    - TargetUserName
    - TargetSid
    - MemberSid
    - MemberName
    - SubjectUserName
    - SubjectUserSid
    - Computer
falsepositives:
    - Authorized helpdesk or directory provisioning workflows adding administrators during scheduled maintenance
level: high
tags:
    - attack.persistence
    - attack.privilege-escalation
    - attack.t1098
```

正测试合成：`EventID: 4728`、`TargetSid: "S-1-5-21-111122223333-44445555-512"`（示例域 SID 合成数字）、`MemberSid: "S-1-5-21-...-12345"` → `selection_domain_admins` 命中（`TargetSid|endswith: '-512'`）。注意如果组织里有其他自定义全局组 RID 恰好以 `-512` 结尾？RID 是连字符后整段数字，`-512` 精确匹配尾段 `-512` 不会匹配 `-1512`（因为 `-1512` 末尾是 `-1512` 不含 `-512` 子串吗？检查：字符串 `...-1512` 的最后 4 个字符是 `1512` 前面还有 `-` 成 `-1512`（5 字符），`endswith: '-512'` 要求最后 4 个字符为 `-512`，而 `-1512` 最后 4 个字符是 `1512`（不含横杠）！所以 `endswith: '-512'` 安全，不会误匹配 `-1512`）。更严谨可写 `TargetSid|re: '^S-1-5-21-[0-9]+-[0-9]+-[0-9]+-512$'`（全部数字用 `[0-9]+` 符合正则子集）。

### 模板 5：Linux 进程执行（auditd execve 映射）——Shell 网络工具组合参数

适用数据源：Linux `category: process_creation, product: linux`（后端管道可能映射到 auditd execve 日志或 Sysmon for Linux；管道负责把 `Image`/`CommandLine` 映射到实际审计字段，如 `exe` 与拼接后的 `CommandLine`）。若直接写原始 auditd 字段管道，需按管道字段约定调整字段名。

```yaml
title: Lab Linux Network Utility Shell Command Template
id: 10000006-0000-4000-8000-000000000006
name: lab_linux_netcat_shell_command
status: experimental
description: Detects common Linux network utilities executed with shell execution flags
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: linux
    category: process_creation
detection:
    selection_tool:
        Image|endswith:
            - '/nc'
            - '/ncat'
            - '/socat'
    selection_flags:
        CommandLine|contains:
            - ' -e '
            - ' exec:'
            - '/bin/sh'
            - '/bin/bash'
    filter_lab_test:
        CommandLine|contains: 'synth-approved-net-test'
    condition: selection_tool and selection_flags and not filter_lab_test
fields:
    - Image
    - CommandLine
    - User
    - Hostname
falsepositives:
    - Legitimate network troubleshooting scripts using netcat with exec option
level: medium
tags:
    - attack.execution
    - attack.t1059.004
    - attack.command-and-control
```

误报说明：管道把 auditd `EXECVE` 参数拼成带前后空格的 `CommandLine` 时 `' -e '`（带空格）才能命中独立参数 `-e`；若命令行末尾就是 `-e`（无尾随空格）会漏掉尾参，可在生产规则增加 `' -e'` 结尾匹配或 `-e` 单独参数列表形态（按后端 CommandLine 拼接格式验证）。测试样例字段名 `Image`/`CommandLine` 若映射到 ECS 应为 `process.executable`/`process.command_line`，回放测试时确认后端字段名。

### 模板 6：DNS 查询异常形态（`category: dns_query`，`query` 字段与 `|re` 长度边界）

适用数据源：Sigma 抽象 `dns_query` 类别——在 Zeek 数据源对应 `dns.log` 的 `query` 字段，在 Sysmon 22 数据源标准字段是 `QueryName`（后端管道负责 `query` ↔ `QueryName` 映射；若直接对 Sysmon 22 写不映射的规则需用 `QueryName`）。下面使用标准类别字段 `query`：

```yaml
title: Lab Long DNS Query Name Template
id: 10000007-0000-4000-8000-000000000007
name: lab_dns_long_query_label
status: experimental
description: Matches DNS query names containing a very long single label which may indicate encoded data exfiltration
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    category: dns_query
detection:
    selection:
        query|re: '^[A-Za-z0-9-]{52,63}\.'   # 首段标签 52–63 字符：用规范字符类与 {n,m} 闭区间量词，上限取 DNS 单标签协议上限 63
    filter_reverse_arpa:
        query|endswith: '.in-addr.arpa'
    condition: selection and not filter_reverse_arpa
fields:
    - query
    - src_ip
    - src_port
    - dst_ip
    - dst_port
falsepositives:
    - Legitimate CDN, certificate validation (ACME DNS-01), or cloud service names using long first labels
level: medium
tags:
    - attack.command-and-control
    - attack.t1071.004
    - attack.exfiltration
```

正则子集核查：`{52,63}` 属于规范允许的 `{n,m}` 闭区间量词，上下界都是明确整数（比 `{n,}` 开区间写法兼容性更好），且上限 63 严格贴合 DNS 单标签协议 63 字符上限。正测试 `query: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.<DOMAIN>"`（60 个 a 加后缀）命中；普通 `www.example.com` 不命中。`src_ip`/`src_port` 在 `fields` 里只是输出字段名提示，Zeek 原始字段名是 `id.orig_h`——若后端无自动字段映射，`fields` 列表项也应改成对应索引真实字段（如 Zeek 原始键 `id.orig_h`）。

### 模板 7：AWS CloudTrail 敏感 IAM 变更（CloudTrail 字段直接匹配）

适用数据源：`product: aws, service: cloudtrail`。字段名按 CloudTrail 记录顶层键（`eventSource`、`eventName`、`userIdentity.type`、`errorCode` 存在性判断）写；若后端 ECS 映射为 `aws.cloudtrail.*` 或扁平化 `userIdentity.type` 字符串键，以转换 pipeline 的字段映射表为准。

```yaml
title: Lab AWS Privileged IAM Policy Attachment Template
id: 10000008-0000-4000-8000-000000000008
name: lab_aws_iam_policy_attachment
status: experimental
description: Detects IAM policy attachment or access key creation events in CloudTrail
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: aws
    service: cloudtrail
detection:
    selection:
        eventSource: 'iam.amazonaws.com'
        eventName:
            - 'AttachUserPolicy'
            - 'AttachRolePolicy'
            - 'CreateAccessKey'
    filter_aws_service_internal:
        # 排除 AWS 服务内部自动调用类事件（AwsServiceEvent 由 AWS 服务触发而非直接 IAM 控制台/CLI 调用）
        eventType: 'AwsServiceEvent'
    condition: selection and not filter_aws_service_internal
fields:
    - eventTime
    - eventName
    - userIdentity.arn
    - userIdentity.principalId
    - sourceIPAddress
    - awsRegion
falsepositives:
    - Authorized IAM automation or administrators granting permissions during approved change windows
level: high
tags:
    - attack.persistence
    - attack.privilege-escalation
    - attack.t1098
    - attack.t1098.001
```

测试判据：正样例 JSON 带 `"eventSource": "iam.amazonaws.com", "eventName": "AttachUserPolicy", "eventType": "AwsApiCall"` → 命中；带 `"eventType": "AwsServiceEvent"` 的同 `eventName` 事件被 `filter_aws_service_internal` 排除（注意 `filter` 排除的是整个 map，若 filter map 写多个键它们之间是 AND，只写一个键 `eventType` 就只按这个键排除）。`errorCode` 存在性条件（只报成功的权限授予）需要 `errorCode` 字段不存在判断：部分管道支持 `errorCode|exists: false`，可在目标管道验证支持后加一个 `selection_success` 组合，本模板保守不默认加 `exists` 以避免后端 `exists` 语义差异漏报失败/成功边界。

### 模板 8：时间窗聚合（Correlation Rules）——按来源与目标的失败登录爆发（`event_count`）

现代规范写法（v2.1.0 Correlation 规范）：子规则 + 顶层带 `correlation:` 的 meta-rule。可以把下面多个文档用 `---` 分隔保存在同一个 `.yml` 文件里，或拆成多个文件放在同一目录一起转换。`rules` 里引用子规则的 `id`（UUID，最稳定）或 `name`（规范允许 `id` 或 `name`，按 `name` 引用要求工具支持名称映射，下面用 `id` 引用最通用）。

```yaml
title: Lab Failed Logon Single Event Template
id: 10000009-0000-4000-8000-000000000009
name: lab_failed_logon_4625_single
status: experimental
description: Base selection of failed network logon events (4625 type 3) for correlation
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    service: security
detection:
    selection:
        EventID: 4625
        LogonType: 3
        IpAddress|cidr: '192.0.2.0/24'  # 示例网段占位：部署时替换为目标监控网段或删掉 IP 限制行
    filter_local_loopback:
        IpAddress:
            - '-'
            - '127.0.0.1'
            - '::1'
    condition: selection and not filter_local_loopback
level: informational
---
title: Lab Failed Network Logon Burst By Source IP
id: 1000000a-0000-4000-8000-00000000000a
status: experimental
description: Correlation: >=20 failed type-3 logons from the same source IP within 5 minutes
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
correlation:
    type: event_count
    rules:
        - 10000009-0000-4000-8000-000000000009
    group-by:
        - IpAddress
    timespan: 5m
    condition:
        gte: 20
falsepositives:
    - Vulnerability scanners or monitoring probes performing repeated authentication checks from a single IP
level: high
tags:
    - attack.credential-access
    - attack.t1110
```

规范要点核对（已按归档 Correlation Spec 验证）：
- `type: event_count` 必填 `rules`、`group-by`、`timespan`、`condition`。
- `timespan: 5m` 格式严格是「整数 + 小写字母 `s`/`m`/`h`/`d`」，写 `5M`（大写）或 `1h30m` 均不符合规范格式。
- `group-by` 指定分组作用域（本例按源 `IpAddress` 分组计数；若还想按目标主机分别计数，把 `- Computer` 也加进 `group-by` 列表，多字段之间是 AND）。**注意 `group-by` 用的是子规则/后端归一化后的字段名**：如果后端 ECS 把 `IpAddress` 映射成了 `source.ip`，group-by 字段名也需与转换管道输出一致（按本机转换结果核对）。
- `condition: {gte: 20}` 表示窗口内匹配子规则的事件数 ≥20（计数，不是 distinct 值计数；要去重计数见模板 10 `value_count`）。
- `level` 在 correlation 块所在的 meta-rule 顶层声明（规范中 correlation 的 `level` 是命中关联条件后的严重级别调整）。

误报与测试样例：正测试构造 20 条同一 `IpAddress: "192.0.2.50"`、`LogonType: 3`、`EventID: 4625` 的事件，`TimeCreated` 落在 5 分钟窗口内（如 `08:00:00Z` 到 `08:04:59Z`）→ 满足 `gte: 20`；负测试把 20 条拉长到 `08:00:00Z`–`08:10:00Z`（10 分钟）→ 在滚动窗口（sliding window）后端下不满足 5 分钟内 ≥20（但在固定时间桶窗口后端可能仍满足——见下方静态边界陷阱）。

### 模板 9：跨字段去重计数与跨规则时序（`value_count` 与 `temporal_ordered` 多文档模板）

下面给出两个独立模板示例（每个是独立 `.yml` 文件内容，实际使用时分文件保存或按 `---` 组合对应子规则）。

#### 9A. `value_count`：同一源 IP 在 10 分钟内尝试不同用户名爆破/密码喷洒（密码喷洒 vs 单账号爆破区分）

```yaml
title: Lab Distinct Usernames Per Source IP Template
id: 1000000b-0000-4000-8000-00000000000b
name: lab_distinct_username_value_count
status: experimental
description: Correlation value_count over distinct TargetUserName per source IpAddress within 10m
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    service: security
detection:
    selection:
        EventID: 4625
        LogonType: 3
    condition: selection
---
title: Lab Password Spraying Many Distinct Users Template
id: 1000000c-0000-4000-8000-00000000000c
status: experimental
description: Correlation: >=10 distinct TargetUserName values in failed logons from one IpAddress in 10m
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
correlation:
    type: value_count
    rules:
        - 1000000b-0000-4000-8000-00000000000b
    group-by:
        - IpAddress
    timespan: 10m
    condition:
        field: TargetUserName
        gte: 10
level: high
falsepositives:
    - Load balancers, proxy health checks or misconfigured service accounts cycling through usernames
tags:
    - attack.credential-access
    - attack.t1110.003
```

规范要点：`value_count` 的 `condition` 内**必须写 `field: TargetUserName`**（字段名嵌在 `condition` 映射里，与 `gte` 同级，这是按规范示例核对的位置），含义是统计每个 `group-by` 分组内 `field` 字段的**不同值（distinct）个数**达到 `gte: 10`。如果把 `field` 错写到 `correlation` 顶层而不是 `condition` 里，会不符合规范校验要求。

#### 9B. `temporal_ordered`：先多次失败后紧接一次登录成功（基于 `name` 引用的有序时序）

规范要求：`temporal` 与 `temporal_ordered` 必填 `rules`、`group-by`、`timespan`（规范示例在要求全部子规则出现时**不写 `condition`**；当写 `condition` 时其语义是窗口内匹配的不同事件类型/规则数阈值）。下面按规范示例省略 `condition`，默认要求 `rules` 列表中的两类规则按列出顺序发生：

```yaml
title: Lab Many Failed Logins Sub Rule
id: 1000000d-0000-4000-8000-00000000000d
name: lab_many_failed_logins_sub
status: experimental
description: Base event for failed logon used by temporal_ordered correlation
logsource:
    product: windows
    service: security
detection:
    selection:
        EventID: 4625
    condition: selection
---
title: Lab Successful Logon Sub Rule
id: 1000000e-0000-4000-8000-00000000000e
name: lab_successful_logon_sub
status: experimental
description: Base event for successful logon used by temporal_ordered correlation
logsource:
    product: windows
    service: security
detection:
    selection:
        EventID: 4624
    condition: selection
---
title: Lab Failed Logons Then Success Ordered Template
id: 1000000f-0000-4000-8000-00000000000f
status: experimental
description: Correlation: failed logon rule match followed by successful logon rule match within 30m on same host and target user
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
correlation:
    type: temporal_ordered
    rules:
        - lab_many_failed_logins_sub
        - lab_successful_logon_sub
    group-by:
        - TargetUserName
        - Computer
    timespan: 30m
falsepositives:
    - Users mistyping passwords several times before a successful interactive or network logon (very common!)
level: low
tags:
    - attack.credential-access
    - attack.t1110
```

关键限制与陷阱（按 Correlation 规范说明）：
- `temporal_ordered` 只是要求两类规则各至少出现一次且顺序正确；子规则本身若是「单条 4625」而不是「单账号窗口内已失败多次的聚合子规则」，那么「1 次手滑密码错 + 随后 1 次正常登录」也会命中！上面规范示例中的 `many_failed_logins` 本身是一条 `event_count` 聚合规则（`type: event_count` 先聚出「失败次数 ≥5」的中间规则），再把这个聚合子规则放进 `temporal_ordered.rules` 才能表达「多次失败 → 一次成功」。因此本模板 `level` 故意设为 `low` 并注明「用户手滑密码错误是极高频正常行为」——生产高置信规则应当把第一个 `rules` 引用换成 `event_count` 子规则（或用多层关联链）。`rules` 支持引用其他 correlation 规则实现链式关联（规范明确允许 `rules` 引用 Sigma 或 Correlation 规则以链式组合）。
- **时序跨字段不一致陷阱**：`group-by` 用 `TargetUserName` 对 4625 和 4624 都适用（两者都有 `TargetUserName` 字段）。如果你想按「源 IP」关联，注意有的成功事件 `IpAddress` 为 `-`（本地登录）或 4625/4624 的 `IpAddress` 口径不同；若两个子规则字段名不同（如 Sysmon `SourceIp` vs Security `IpAddress`），规范提供 `aliases` 属性把不同字段映射成统一别名再放进 `group-by`（`group-by` 写别名），具体别名映射语法参考 Correlation 规范的「Field Name Aliases」一节并用 pySigma 实际转换验证后端支持。
- **固定时间桶边界漏报（规范明确提示）**：Correlation 规范指出，如果后端只支持固定静态时间边界（如按整点小时切片）而非滑动时间窗，一个 `timespan: 1h` 只能匹配落在同一个完整时间桶内的所有事件，跨桶边界（前 5 分钟与后 5 分钟）的事件组合会漏报。做爆破/暴破后成功检测回归测试时，必须专门测试**跨桶边界（如 `:59` 分到下一小时 `:01` 分）**的合成样例，若后端有边界限制需在调度层配置重叠窗口（如每小时跑前 65 分钟数据去重告警）缓解。

## 失败或空结果判据

- 模板 YAML 加载报 `mapping key already defined` 或某条件静默消失：同一个 `selection` map 里写了两遍相同字段名（例如两行 `CommandLine|contains:`）。YAML 解析器默认后者覆盖前者，不产生报错！写多个同字段子串条件必须合并成值列表 `CommandLine|contains: [...]`（配 `|all` 表示都要满足，默认 OR 表示任一满足）。建议用 `yaml.load(..., Loader=UniqueKeyLoader)`（自定义禁止重复键的 Loader）或本文结构卡脚本辅助检查。
- 转换报 `correlation` 找不到 `rules` 中引用的 UUID/`name`：被引用的子规则文件没有一起传给 `sigma convert`（例如只对 correlation 单文件运行 `sigma convert ... correlation_only.yml`，pySigma 找不到同目录的另外几个子规则文件）。把子规则与 correlation 文件一起放入 `<RULE_DIR>` 后对整个目录转换。
- 转换报 `timespan` 校验错误或 `condition` 结构错误：`timespan` 写成 `1h30m`（正确是 `90m`）或 `30M`（大写 M，正确 `30m`）；`value_count` 漏了 `condition.field`；`event_count` 漏了 `group-by`/`timespan`/`condition`；`temporal`/`temporal_ordered` 多写了不符合 schema 的 `condition` 子键。按本卡「规范要点」段落核对必填键清单。
- 正测试样例命中、负测试样例也命中（误报不受控）：
  1. `condition` 忘了写 `and not filter_xxx`，或写成了 `1 of them`（把非下划线开头的 `filter_xxx` 纳入了 `them` 的 OR 分支）。统一把过滤块命名为 `_filter_xxx` 或显式在 `condition` 写 `selection and not filter_xxx`。
  2. `filter` 块内写了多个键值但你以为是「或」：`filter: {A: 1, B: 2}` 是 `A==1 AND B==2` 才排除，只想按 A 排除时 filter 里只放一个字段条件。反过来 filter 内字段值列表 `A: [1, 2]` 是 OR（A 为 1 或 2 都排除），这正是白名单常用的写法。
  3. `contains` 值太短（如 `'ps'`、`'sh'`、`'net'` 当子串匹配 `CommandLine` 会命中大量无关单词如 `system`/`powershell`/`path`）。加路径分隔符或参数空格边界（如 `'\net.exe '` 或 `' net '`），或用 `Image|endswith` 精确匹配可执行文件后缀路径。
- 正测试样例不命中（漏报）排查顺序：
  1. 先打印本机 `sigma convert` 生成的后端查询语句，逐字段与测试文档 JSON 的键名/值比对：索引/通道过滤是否命中测试文档的索引或 `winlog.channel`？`EventID` 字段在测试 JSON 里是否存在、类型是否匹配（整数 `4688` vs 字符串 `'4688'`）？
  2. 检查 `Image`/`CommandLine` 字段映射：测试文档写的是原始 XML 字段名 `CommandLine`，而转换出的查询查的是 `process.command_line`——两者不一致时不是规则逻辑错，而是测试文档字段结构没按目标后端 schema 造。统一测试文档字段名与后端查询字段名。
  3. 检查正则子集：`re` 值里含 `\d`/`\s`/`\b`/`(?i)`/`(?:...)` 时，后端生成的正则与规范预期不一致或转换器拒绝编译——全部改成规范 PCRE 子集字符类（`[0-9]`、`[ \t]`、`[A-Za-z0-9_]`），大小写用 `|re.i`。
  4. 检查时间窗测试数据：所有测试 JSON 的时间戳字段是否在查询工具使用的时间字段上（例如测试数据写了 `TimeCreated` 但 SIEM 只索引了 `@timestamp`，回放查询根本没把时间过滤应用到你的测试字段上）。构造回放测试数据时必须填充 SIEM 实际用于时间过滤的字段（如 `@timestamp` 或 `event.created`），并覆盖窗口内、窗口边界上和窗口外三档时间点验证时间窗过滤确实生效。

库内可对照参考的既有规则短示例（都写明了字段前提与未实测状态）：
- [为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)
- [为 System 7045 写服务路径候选规则](../../Sigma规则/为%20System%207045%20写服务路径候选规则.md)
- [关联同一账户先失败后成功的登录事件](../../Sigma规则/关联同一账户先失败后成功的登录事件.md)
- [按主机统计五分钟内的服务路径候选事件](../../Sigma规则/按主机统计五分钟内的服务路径候选事件.md)

## 证据状态

文档核对：模板语法按 Sigma Rules Specification v2.1.0 与 Correlation Rules Specification（库内归档固定提交原文）核对，包含 `correlation` 各类型必填键、`timespan` 格式、`condition.field` 嵌套、`rules` 按 `id`/`name` 引用、`temporal` 边界限制等；未在本机安装 pySigma 实际转换，也未在 SIEM 靶场回放测试样例验证命中率。模板 `id` 为合法合成 UUID（前缀 `100000xx` 仅用于本卡示例区分），正式入库部署前请重新生成真实随机 UUID 并按实际环境调整占位网段与白名单。

## 来源与许可

- 来源：SigmaHQ Sigma Rules Specification v2.1.0 与 Correlation Rules Specification（SigmaHQ），上游仓库 `https://github.com/SigmaHQ/sigma-specification`（提交 `ba9251aa834b11a70dbf80836b453dba99c5159e`，Public Domain）；库内原文 [sigma-rules-specification.md](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-rules-specification.md) 与 [sigma-correlation-rules-specification.md](../Sigma与YARA规则拆解/上游原文/sigma-correlation-rules-specification.md)；Modifiers Appendix v2.1.0 库内 [sigma-appendix-modifiers.md](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-appendix-modifiers.md)；核对/取得日期 2026-12-24。
- 来源：pySigma 文档与源码（SigmaHQ），`https://github.com/SigmaHQ/pySigma`；版本 pySigma 0.x（归档参考提交 `becabfe1816500ae67230c756578f86c995b6e0e`，源码 LGPL-2.1）；CLI 转换参数以目标环境 `sigma convert --help` 为准；核对日期 2026-12-24。
- 字段参考（对应日志源的官方事件字段说明，许可见各字段表文末）：
  * [Windows 安全事件字段表](../字段与事件/Windows安全事件.md)、[Windows 系统与应用事件字段表](../字段与事件/Windows系统事件.md)、[Sysmon 事件类型表](../字段与事件/Sysmon事件.md)（Microsoft 文档 CC BY 4.0 及项目补写）；
  * [Linux auditd 字段表](../字段与事件/auditd记录.md)、[Zeek 日志字段表](../字段与事件/Zeek日志.md)、[云审计日志字段表](../字段与事件/云审计日志.md)（项目补写部分 MIT，上游字段文档版权各归原发布者）。
- 本文全部 Sigma 模板 YAML、测试样例生成脚本与判读说明为本项目补写（原创部分采用 MIT 许可，与第三方 SigmaHQ 官方规则库常见的 DRL-1.1 区分；若后续从 SigmaHQ 官方规则库复制第三方规则入库，必须保留原规则的 `id`/`author`/`license` 与 DRL-1.1 许可声明，不得改标 MIT。参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
