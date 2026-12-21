# Sigma 规则结构与字段修饰符

依据 Sigma 规则规范 v2.1.0（2025-08-02 发布）整理。原文见 [Sigma 规则规范](原文/Sigma规范/specification/sigma-rules-specification.md)，字段修饰符见 [Sigma 修饰符附录](原文/Sigma规范/specification/sigma-appendix-modifiers.md)；两份文件同属 SigmaHQ/sigma-specification 仓库（固定提交 `ba9251aa834b11a70dbf80836b453dba99c5159e`，公共领域）。本文为中文拆解，规则示例取自规范原文，未运行任何转换器或检测规则。

## 文件骨架与字段

一份 Sigma 规则是一个 YAML 文档。文件结构（规范原文第 51 行起）：

```yaml
title
id [optional]
name [optional]
related [optional]
taxonomy [optional]
status [optional]
description [optional]
license [optional]
references [optional]
author [optional]
date [optional]
modified [optional]
logsource
   category [optional]
   product [optional]
   service [optional]
   definition [optional]
detection
   {search-identifier}
   condition
fields [optional]
falsepositives [optional]
level [optional]
tags [optional]
scope [optional]
```

| 字段 | 规范要求 | 作用与取值 |
| --- | --- | --- |
| `title` | 必需 | 规则要检测什么，最长 256 字符 |
| `id` | 可选 | UUID v4；规则逻辑大改、派生出并存的新规则、合并规则时应给新 id |
| `name` | 可选 | 关联规则引用用的唯一可读名；`related` 之外的规则引用优先看它 |
| `related` | 可选 | 关系列表，`type` 取 `derived`、`obsolete`、`merged`、`renamed`、`similar` |
| `taxonomy` | 可选 | 缺省 `sigma`；其他取值须由工具处理或转成默认分类法 |
| `status` | 可选 | `stable`、`test`、`experimental`、`deprecated`、`unsupported` |
| `description` | 可选 | 规则的准确描述，最长 65,535 字符 |
| `license` | 可选 | SPDX 标识 |
| `author` | 可选 | 作者，多人用逗号分隔 |
| `references` | 可选 | 规则依据的来源 |
| `date` / `modified` | 可选 | ISO 8601 `YYYY-MM-DD` |
| `logsource` | 必需 | 日志来源，见下节 |
| `detection` | 必需 | 搜索标识符与 `condition` |
| `fields` | 可选 | 触发后建议展示给分析人员的字段 |
| `falsepositives` | 可选 | 已知误报列表 |
| `level` | 可选 | `informational`、`low`、`medium`、`high`、`critical` |
| `tags` | 可选 | 命名空间标签，见“标签与分类法” |
| `scope` | 可选 | 规则适用范围的限定（如 `server`） |

YAML 书写约定（规范原文第 92 行起）：UTF-8、LF 换行、4 空格缩进、键名小写、字符串值用单引号（值内含单引号时可用双引号）、数值不加引号。文件名约定：小写字母与数字、用 `_` 代替空格、`.yml` 扩展名、长度 10–70 字符。

## logsource：日志源抽象

`logsource` 描述规则要作用在哪种日志上。`category`、`product`、`service` 会被转换器自动求值，`definition` 只给读者看，转换器不解析。

- `category`：按逻辑组选日志，例如 `process_creation`、`webserver`、`antivirus`。
- `product`：按产品选日志，例如 `windows`、`apache`、`check point fw1`。
- `service`：在 product 之下选更具体的子集，例如 `sshd`、`security`、`onelogin.events`。
- `definition`：额外交代日志配置前提，例如需要开启的审计策略。

这三个值小写，空格写成 `_`，允许 `.` 与 `-`（规范原文第 324–325 行）。`category`、`product`、`service` 可以单独使用，也可以任意组合。一个关键设计是：同一个检测逻辑写一份规则，靠 logsource 让转换器决定落到哪个索引，例如 `product: windows` 可以在 Splunk 里被映射成 `_index=logstash-windows*`，在 Elasticsearch 里被映射成对应索引配置（规范原文第 332–333 行）。

## detection：列表、映射与展开规则

`detection` 由若干搜索标识符（search-identifier）和必需的 `condition` 组成。搜索标识符的值有两种结构：

- **列表**：元素之间是 `OR`；列表元素可以是字符串，也可以每个元素是一个“字段→值”的小映射。
- **映射**：元素之间是 `AND`；键是字段名，值可以是一个值或一个值列表。

规范原文给出的两个例子：

```yaml
detection:
    selection:
        EventLog: Security
        EventID:
            - 517
            - 1102
    condition: selection
```

这里先 `AND` 合并映射内各元素，再对 `EventID` 的列表取 `OR`：`EventLog=Security` 且 (`EventID=517` 或 `EventID=1102`)。

```yaml
detection:
    selection:
        - Image|endswith: '\\example.exe'
        - Description|contains: 'Test executable'
```

列表元素的每个小映射先各自求值，元素之间 `OR`。

### 关键字搜索

只用列表、不带字段名的搜索标识符按整个事件做关键字搜索，列表内 `OR`：

```yaml
detection:
    mimikatz_keywords:
        - 'event::clear'
        - 'event::drop'
    condition: mimikatz_keywords
```

要让关键字之间变成 `AND`，用 `|all` 修饰符：

```yaml
detection:
    keywords_cmdlet:
        '|all':
            - 'OabVirtualDirectory'
            - ' -ExternalUrl '
    condition: keywords_cmdlet
```

### 通配符与转义

- 所有值按不区分大小写的字符串处理；正则表达式默认区分大小写。
- 字符串里可用 `*`（任意长度）与 `?`（单字符）通配符。
- `startswith`、`endswith`、`contains` 分别等价于把值写成 `值*`、`*值`、`*值*`。
- 反斜杠 `\` 用于转义 `*`、`?` 与 `\`。规范列出的四种组合：`\*` 匹配字面 `*`；`\\*` 是“反斜杠后接通配符”；`\\\*` 让反斜杠与 `*` 都按字面处理；三到四个反斜杠都表示两个反斜杠，推荐写四个（规范原文第 385–395 行）。

### 特殊值与字段存在性

- 空字符串写作 `''`；空值写作 `null`。
- `null` 不能和字符串值放进同一个列表（两者类型不同）。规范给的正确写法是单独建一个 `selection`，在 `condition` 里取反：

```yaml
detection:
    selection:
        EventID: 4738
    filter:
        PasswordLastSet: null
    condition: selection and not filter
```

- `exists` 修饰符检查字段是否存在（不检查值是否为空或 null）：

```yaml
detection:
    selection:
        EventID: 4738
        PasswordLastSet|exists: true
    condition: selection
```

### 字段名约定

规范在 Field Usage 一节给出三条：优先用已有字段映射名；新字段或罕见字段按日志里原样使用并去掉空格（如 `New Value` → `NewValue`）；Windows 事件 XML 里 `<System>` 头部的标签与属性名用下划线连接（如 `Provider_Name`、`Execution_ProcessID`），`<EventData>` 里 `Data` 的 `Name` 属性就是字段名（如 `User`、`ServiceName`）。

## 值修饰符

修饰符追加在字段名后，用 `|` 分隔，可以链式书写：`fieldname|mod1|mod2: value`，按给定顺序应用。规范把修饰符分成两类：

- **转换型（transformation）**：改变值本身，例如 Base64 编码；与后端无关。
- **类型型（type）**：告诉后端这个值要按别的语义处理，例如 `re` 表示正则；必须由后端支持。

| 类别 | 修饰符 | 语义 |
| --- | --- | --- |
| 通用 | `all` | 把值列表的 `OR` 改成 `AND`；单个值不允许使用 |
| 通用 | `startswith` / `endswith` / `contains` | 值位于字段开头 / 结尾 / 任意位置 |
| 通用 | `exists` | 字段存在或不存在（布尔值），只检查存在性 |
| 通用 | `cased` | 值区分大小写；Sigma 默认不区分大小写 |
| 通用 | `neq` | 字段不等于给定值 |
| 字符串 | `windash` | 生成 `-`、`/`、`–`、`—`、`―` 五种字符的全部替换组合 |
| 字符串 | `re` | 按正则处理，默认区分大小写；只支持规范列出的 PCRE 元字符，其余不支持 |
| 正则子修饰符 | `i` / `m` / `s` | 不区分大小写 / 多行（`^`、`$` 匹配行首行尾）/ 单行（`.` 匹配换行） |
| 编码 | `base64` | 值做 Base64 |
| 编码 | `base64offset` | 生成偏移 0–2 字节的三种变体，用于值出现在编码串任意位置的情况 |
| 编码 | `utf16le` / `utf16be` / `utf16` | 转 UTF-16 LE / BE，其中 `utf16` 会前置 BOM `FF FE` |
| 编码 | `wide` | `utf16le` 的别名 |
| 数值 | `lt` / `lte` / `gt` / `gte` / `neq` | 小于 / 小于等于 / 大于 / 大于等于 / 不等于 |
| 时间 | `minute` / `hour` / `day` / `week` / `month` / `year` | 从日期里取对应数值；规范明确警告它不处理时区或格式转换 |
| IP | `cidr` | 值按 CIDR 网段匹配，支持 IPv4 与 IPv6 |
| 专用 | `expand` | 展开占位符；自 Sigma 1.1 起占位符必须配合它才会被处理 |
| 专用 | `fieldref` | 把字符串当作字段引用，与匹配事件里的另一个字段比较；可与 `neq` 组合 |

来源：规范原文 [Value Modifiers 一节](原文/Sigma规范/specification/sigma-rules-specification.md) 与 [修饰符附录](原文/Sigma规范/specification/sigma-appendix-modifiers.md)。修饰符附录末尾的修订记录显示：`fieldref` 于 v1.0.4 加入，`neq` 与时间修饰符于 v2.1.0 加入。

### 占位符

占位符的写法是 `%name%`，在转换或使用时才确定最终含义：可以替换成值列表、替换成查询表达式，或在查表时使用。规范列出的标准占位符有 `%Administrators%`、`%JumpServers%`、`%Workstations%`、`%Servers%`、`%DomainControllers%`；也可以自定义。

- 没有 `expand` 时，`field: %name%` 把 `%name%` 当字面值。
- 写了 `expand` 时，`field|expand: %name%` 才把 `%name%` 当占位符。
- `\%plain%name%` 里的 `%plain` 按普通文本处理。
- 工具如果处理不了占位符，规范要求它拒绝该规则。

## condition 语法

`condition` 是必需字段，是整条规则最复杂的部分。支持：

- 逻辑：`and`、`or`、`not`、括号。
- 集合量词：`1 of them`、`all of them`、`1 of selection*`、`all of selection*`。`them` 指所有不以 `_` 开头的搜索标识符；模式匹配用 `*` 通配任意字符。
- `condition` 也可以写成列表，列表内多项按 `OR` 生成多条查询。

优先级从低到高（规范原文第 681–687 行）：`or` → `and` → `not` → `x of search-identifier` → `( expression )`。

规范明确指出：`all of them` 不推荐使用，因为它不允许下游用户像 `1 of selection*` 那样只挑自己关心的搜索标识符；要表达“所有 selection 都要匹配”时，推荐写 `all of selection*`（规范原文第 658 行）。

```yaml
condition: 1 of selection* and not 1 of filter*
```

## 关联规则（correlation）

关联规则是第二个规范文档，用多文档 YAML（`---`）把若干基础规则与关联规则写在一个文件里。只有最外层关联规则可以定义 `status`、`level`、`date` 等元信息；被引用的规则只是构造复杂检测的组件（[关联规则规范](原文/Sigma规范/specification/sigma-correlation-rules-specification.md) 第 103 行）。文件名约定与规则相同，推荐用 `mr_` 前缀。

`correlation` 段的必需与可选属性：

| 属性 | 必需性 | 说明 |
| --- | --- | --- |
| `type` | 必需 | 关联类型 |
| `rules` | 必需 | 被引用的规则 id 或 `name`；可再关联到关联规则，形成链 |
| `group-by` | 必需 | 分组字段，多个字段之间 `AND` |
| `timespan` | 必需 | 时间窗，格式 `数字+小写单位`：`s`、`m`、`h`、`d`，如 `90m` 表示 1h30 |
| `condition` | 必需 | 只能有一个比较条件映射，可组合两个表达区间 |
| `aliases` | 可选 | 字段别名，让 `group-by` 能在不同规则的不同字段名之间聚合 |
| `generate` | 可选 | 是否把被引用规则也作为独立规则转换，默认否 |

`condition` 的比较符：`gt`、`gte`、`lt`、`lte`、`eq`、`neq`；组合写法示例（101 到 200）：

```yaml
condition:
  gt: 100
  lte: 200
```

关联类型（规范列出的有）：`event_count`、`value_count`、`temporal`、`temporal_ordered`、`value_sum`、`value_avg`、`value_percentile`。区别：

| 类型 | 计数对象 | 额外要求 |
| --- | --- | --- |
| `event_count` | 时间窗内事件数 | `group-by`、`timespan`、`condition` |
| `value_count` | 指定字段的不同取值数 | 还须在 `condition` 里写 `field` |
| `temporal` | 各被引用规则是否都出现，顺序任意 | `rules`、`group-by`、`timespan` |
| `temporal_ordered` | 同 `temporal`，且按 `rules` 给定顺序出现 | 同上 |
| `value_sum` / `value_avg` / `value_percentile` | 字段数值的求和 / 平均 / 分位数 | 还要在 `condition` 里写 `field` 与比较符 |

例如“同一主机一小时内不少于 100 次失败登录”：

```yaml
title: Many failed logins
id: 0e95725d-7320-415d-80f7-004da920fc11
correlation:
    type: event_count
    rules:
        - 5638f7c0-ac70-491d-8465-2a65075e0d86
    group-by:
        - ComputerName
    timespan: 1h
    condition:
        gte: 100
```

同一个 `group-by` 里多个字段为 `AND`。`temporal_ordered` 只使用关联规则自己的 `group-by`，不沿用被引用规则的（规范示例里 `many_failed_logins` 按 `ComputerName` 分组，而关联规则只按 `User` 分组）。

### 字段别名

不同事件里同一个概念落在不同字段（如一个规则里是 `destination.ip`，另一个是 `source.ip`）。`aliases` 把别名映射到各被引用规则里的实际字段名，再在 `group-by` 里引用别名：

```yaml
correlation:
    type: temporal
    rules:
        - internal_error
        - new_network_connection
    group-by:
        - internal_ip
        - remote_ip
    timespan: 10s
    aliases:
        internal_ip:
            internal_error: destination.ip
            new_network_connection: source.ip
```

使用 `aliases` 时，被引用的规则必须定义 `name` 属性，用来在别名映射里指代规则。

### 后端兼容性

关联规则可能超出目标后端能力。规范要求转换后端：

- 对**必须**满足但后端不支持的能力（如能聚合计数却不能对计数结果加阈值、不能按给定条件分组、链式关联只能生成到中间一层）必须报错；
- 对**应当**满足但后端只能部分支持的能力应发出警告，例如：能识别时间关系但无法识别事件顺序；时间窗被截成固定边界（`timespan: 1h` 只在整点小时内匹配，跨整点的事件会漏报）。

## 全局过滤器（filter）

过滤器规范定义的是“全局 meta 规则”：对多条已有规则统一加上排除条件，用于环境里固定会误报的应用。它不是一个普通检测规则：没有 `level`、`status`，文件推荐 `mf_` 前缀，包含 `title`（必需）、`id`（可选）、`logsource`（必需）和 `filter`（必需）。`filter` 段里有 `rules`（要加过滤的规则 id 或 name 列表）、`selection`、`condition`。

```yaml
title: Filter Administrator account
description: The valid administrator account start with adm_
logsource:
    category: process_creation
    product: windows
filter:
    rules:
        - 6f3e2987-db24-4c78-a860-b4f4095a7095
    selection:
        User|startswith: 'adm_'
    condition: selection
```

原文见 [过滤器规范](原文/Sigma规范/specification/sigma-filters-specification.md)。

## 标签与分类法

`tags` 规范：小写字母、数字、下划线、连字符，不含空格，用 `.` 作命名空间分隔。标签附录定义了这些命名空间：`attack`、`car`、`cve`、`d3fend`、`detection`、`stp`、`tlp`。例：`attack.t1078`（技术）、`attack.discovery`（战术）、`cve.2021-44228`（CVE）、`d3fend.d3-am`、`tlp.amber`。原文见 [标签附录](原文/Sigma规范/specification/sigma-appendix-tags.md)。

`taxonomy` 默认是 `sigma`，定义字段名、字段值、logsource 名称的写法；使用非默认分类法时，工具必须能处理或转回默认分类法（规则规范第 209–217 行）。

## SigmaHQ 仓库额外约定

规则规范与 SigmaHQ 仓库的写法约定是两份文档：前者定义格式，后者约束进入 SigmaHQ 规则库的规则。后者（原文 [sigmahq-rule-convention.md](原文/Sigma规范/sigmahq/sigmahq-rule-convention.md)）补充的要点：

- 仓库内规则把 `status`、`description`、`references`、`author`、`date`、`tags`、`falsepositives`、`level` 都列为必需段；
- 标题用 Title Case；
- 新规则 `status` 从 `experimental` 起步；
- 描述解释规则检测什么，惯例以 `Detects` 开头；
- 缩进推荐 4 空格。

## 版本迁移（v1 → v2 → v2.1）

依据 [v1→v2 说明](原文/Sigma规范/other/version-1.0-2.0.md) 与 [v2.0→v2.1 说明](原文/Sigma规范/other/version-2.0-2.1.md)、各规范文件末尾的 History 段：

- **sigmac 于 2024-08-01 停止维护**，legacy-sigmatools 仓库已归档；`pySigma` 与 `sigma-cli` 完整支持 v2 规范。
- `date` 只推荐 `YYYY-MM-DD`，不再支持 `YYYY/MM/DD`。
- `tags` 的 ATT&CK、CVE、Detection 命名空间把下划线和点改成连字符。
- `related` 的 `type: obsoletes` 改为 `obsolete`。
- Rx-Schema 被 JSON Schema 取代（仓库 `json-schema/` 目录）。
- 旧式聚合表达式与 `near` 操作符被废弃，改为 meta/correlation 规则。
- 新增过滤器规范。
- v2.1.0 增加 `neq` 修饰符、时间修饰符、`value_sum` / `value_avg` / `value_percentile` 三种 metric 关联、通用网络分类法（记录见版本说明与各文件 History）。

## 常见写错点

| 写法 | 问题 | 正确做法 |
| --- | --- | --- |
| `Field: [ '', null ]` | `null` 与字符串类型不同，不能同列在一个值列表 | 拆成独立 selection，在 condition 里取反 |
| 单个值加 `\|all` | 规范明确禁止单值使用 `all` | 改为新 selection 或改条件 |
| 关键字列表想表达 `AND` | 列表默认 `OR` | 用 `'\|all':` 包一层 |
| 用 `all of them` 表达“全部 search identifier” | 规范不推荐，妨碍下游过滤 | `all of selection*` |
| 以为 `contains` 需要手写 `*` | 修饰符会自动加通配 | `Field\|contains: 'x'`；需要通配符时直接写 `*`/`?` |
| 认为 `re` 默认不区分大小写 | 规则与正则默认都是区分大小写 | 需要时加 `\|re\|i` |
| 用 `wide` 以为是真正 UTF-16 任意字符 | `wide` 只是把 ASCII 字节与 0x00 交替 | 非 ASCII 文本需要时用编码修饰符或自行确认 |
| 用占位符不加 `expand` | 自 v1.1 起 `%name%` 被当字面值 | `field\|expand: %name%` |
| 指望时间修饰符处理时区 | 规范警告不处理时区或格式转换 | 先在日志侧统一时区/格式 |
| `exists` 当“非空”用 | 它只验证字段存在，不验证值 | 需要非空时用 `neq: null`/具体值条件 |

## 来源与许可

- 原文来源：`SigmaHQ/sigma-specification`，固定提交 `ba9251aa834b11a70dbf80836b453dba99c5159e`（2026-06-09T17:23:16Z）。
- 许可：Sigma 规范与 Sigma 标志为公共领域（见 [LICENSE](原文/Sigma规范/LICENSE)）。
- 本文为中文拆解，例句取自规范原文；未安装、未运行 sigma-cli / pySigma，未转换或执行任何规则，未读取真实日志。
