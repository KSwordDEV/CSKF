# Sigma 规则结构与字段映射

适用系统与版本：Sigma 规则规范 v2.1.0（2025-08-02）与 pySigma 0.x（Python `sigma` CLI，归档参考 pySigma 提交 `becabfe1816500ae67230c756578f86c995b6e0e`）；后端插件如 Splunk/Elasticsearch/Lucene/KQL 按各插件版本区分 ｜ 权限与前提：本地安装 Python 3.10+、`pip install pysigma` 及目标后端插件（如 `pysigma-backend-splunk`、`pysigma-backend-elasticsearch` 等，插件名以 `sigma plugin find` 查询为准）；只读写本地 `<RULE_PATH>` 文件，不需要连接真实靶机 ｜ 完整命令：`sigma --version`、`sigma plugin list`、`sigma list targets`、`sigma list pipelines`、`sigma convert -t <TARGET> -p <PIPELINE> <RULE_PATH>`（校验参数支持 `sigma check <RULE_PATH>` 若本机版本提供） ｜ 预期输出或字段样例：合法规则转换退出码为 0 并输出后端查询文本；YAML 解析错误、未定义 selection 名、`|all` 用在标量或未知管道会报具体错误并返回非零退出码 ｜ 失败或空结果判据：转换成功但后端查询与预期逻辑不同，多因字段未映射、关键词选择段被当全文匹配、`1 of them` 把 `filter_*` 算进去、双引号反斜杠被 YAML 转义或 `|re` 使用了非支持元字符 ｜ 对应事件与日志字段：Sigma 规则本身通过 `logsource` 绑定日志源（`category`/`product`/`service`），用 `<EVENT_ID>`（Windows EventID，如 `4688`）或 `type` 等条件字段约束事件；离线测试输入与日志文件占位 `<LOG_PATH>`、`<RULE_PATH>` ｜ 来源与许可：Sigma 规范（Public Domain）与 pySigma 源码（LGPL-2.1），本库已归档固定提交原文可直接阅读；项目补写说明部分 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

- 规范版本：本文按本库归档的 **Sigma Rules Specification v2.1.0**（发布日期 2025-08-02，提交 `ba9251aa834b11a70dbf80836b453dba99c5159e`，许可 Public Domain）核对。库内原文可直接离线阅读：
  * [Sigma Rules Specification v2.1.0 原文](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-rules-specification.md)
  * [Sigma Modifiers Appendix v2.1.0 原文](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-appendix-modifiers.md)
  * [Sigma Correlation Rules Specification 原文](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-correlation-rules-specification.md)
  * 库内对 pySigma `modifiers.py` / `pipeline.py` 的源码拆解：[Sigma 修饰符与管道转换拆解](../Sigma与YARA规则拆解/拆解注释/Sigma修饰符与管道转换拆解.md)
- 工具版本：现代工具链使用 **pySigma**（Python 包名 `pysigma`，命令行入口 `sigma convert`）；旧版 `sigmac`（sigma 4.x 自带 Perl/Python 老工具链）已停止演进，其 `--config` 配置文件格式与 pySigma 的 Processing Pipeline YAML **不兼容**，不要把网上的老 `sigmac` 参数直接套到 `sigma convert`。
- 规则文件：普通 UTF-8 YAML（`.yml` 或 `.yaml`），同一文件可用 `---` 分隔多个 YAML 文档存放多条规则（或关联规则与引用子规则）；单规则规范结构由必选与可选键组成。

## 权限与前提

- 本地离线转换只需本机 Python 环境与目标后端转换插件，**不需要访问目标主机、域控或 SIEM**。转换出的查询字符串不会自动部署到 SIEM；只有人工或部署脚本显式推送到 SIEM 才会生效。
- 日志前提：`logsource` 只是声明规则期望的数据源，**不会开启目标系统的审计策略、不会开启 Sysmon、不会安装采集 agent**。`logsource.definition` 字段是给人读的说明文本，转换器不会把 `definition` 变成过滤条件（这是最常见的误解之一）。
- 后端字段映射前提：规则里写的字段名（如 `Image`、`CommandLine`、`EventID`）是 **Sigma 抽象字段名**（或该 taxonomy 定义的名字），后端插件与 Processing Pipeline 负责把它们映射到目标索引实际字段（如 ECS 的 `process.executable`、`winlog.event_id`）。规则 `fields:` 键只声明「结果展示哪些字段」，也不会自动做字段映射。
- 占位符：`<RULE_PATH>`（单条规则或规则目录路径）、`<OUT_DIR>`（转换输出目录占位）、`<PIPELINE>`（转换管道名称或管道 YAML 路径）、`<TARGET>`（后端 target 名）、`<DOMAIN>`、`<USER>`、`<TARGET_IP>`、`<EVENT_ID>`、`<LOG_PATH>`（离线测试日志文件占位）。

## 完整命令

### 1. 离线检查本机 pySigma 版本、已装插件、可用 target 与 pipeline

```bash
# 查看 pySigma CLI 版本与支持的子命令（以本机 --help 输出为准）
sigma --version
sigma --help
sigma convert --help

# 列出当前环境已安装的 pySigma 插件（后端插件与管道插件是否就位）
sigma plugin list

# 列出当前可使用的后端 target 与处理管道名（不同 pySigma 版本子命令分组略有差异，若 list 子命令不存在按上方 --help 提示执行）
sigma list targets
sigma list pipelines
```

参数就地说明：`sigma convert --help` 是最可靠的参数依据；`-t/--target` 指定目标后端格式（由后端插件提供），`-p/--pipeline` 可重复传入多个处理管道（按顺序叠加处理，如先做字段映射再套厂商预设管道）或直接指向自定义 pipeline YAML 文件路径，`-o` 指定输出目录/文件（具体行为看 `--help` 中 `-o` 说明，有的版本 `-o` 为输出目录，单文件输出用 shell 重定向 `>` 更稳妥）。

### 2. 转换规则为后端查询语句并查看输出

```bash
# 模板写法：把 <TARGET>、<PIPELINE>、<RULE_PATH> 替换为本机插件支持的名字与本地规则文件路径
sigma convert -t <TARGET> -p <PIPELINE> "<RULE_PATH>"

# 常用示例形态（target 与 pipeline 名称以本机 sigma list targets / 插件 README 为准）：
# 转换到 Splunk 搜索语句（安装 pysigma-backend-splunk 后）
sigma convert -t splunk "<RULE_PATH>"

# 将规则目录批量转换输出到本地目录（-d/--output 参数以 sigma convert --help 实际定义为目录参数为准，若 -d 是其他含义请改用 --help 给出的输出目录参数）
sigma convert -t <TARGET> -p <PIPELINE> -o "<OUT_DIR>" "<RULE_PATH>"

# 若当前 pySigma 版本提供 check 子命令，先做语法/模式校验再转换
sigma check "<RULE_PATH>"
```

参数就地说明：`sigma convert -t <TARGET> "<RULE_PATH>"` 只读规则文件并把生成的后端查询打印到 stdout（退出码 `0` 表示转换流程完成，**不代表查询在你的 SIEM 索引里能查出数据**）；管道 `-p` 没给或管道名不存在时，pySigma 会报 pipeline 找不到或字段未映射警告——注意 stderr 里的 `Condition`/字段映射提示，很多转换「成功退出但查询里仍是原字段名」就是因为没传后端推荐的 `-p` 管道。

### 3. 本地静态 lint 自检脚本（Python 标准库 + PyYAML，离线只读规则文件）

```bash
python3 - <<'PY'
import sys, yaml, re

path = "<RULE_PATH>"  # 单条规则 YAML 文件路径
with open(path, "r", encoding="utf-8") as f:
    docs = [d for d in yaml.safe_load_all(f) if isinstance(d, dict)]

ALLOWED_STATUS = {"stable", "test", "experimental", "deprecated", "unsupported"}
ALLOWED_LEVEL = {"informational", "low", "medium", "high", "critical"}
# 规范 v2.1.0 修饰符名（不含 re 的子修饰符 i/m/s，它们用 |re.i 等形式）
KNOWN_MODS = {
    "all","startswith","endswith","contains","exists","cased","neq",
    "windash","re","re.i","re.m","re.s","base64","base64offset",
    "utf16le","utf16be","utf16","wide","lt","lte","gt","gte",
    "minute","hour","day","week","month","year","cidr","expand","fieldref"
}
RESERVED = {"and","or","not","of","all","them"}

def check_doc(d, idx):
    print(f"--- doc {idx}: {d.get('title')!r} ---")
    if "detection" in d:
        if "logsource" not in d and "correlation" not in d:
            print("WARN: detection rule missing logsource")
        st = d.get("status")
        if st and st not in ALLOWED_STATUS:
            print("ERROR: invalid status:", st)
        lv = d.get("level")
        if lv and lv not in ALLOWED_LEVEL:
            print("ERROR: invalid level:", lv)
        det = d["detection"]
        cond = det.get("condition")
        sels = [k for k in det if k != "condition"]
        print("selections:", sels, "condition:", cond)
        for k in sels:
            if k.lower() in RESERVED:
                print("ERROR: reserved selection name:", k)
            body = det[k]
            # 统计字段修饰符
            items = body if isinstance(body, list) else [body]
            for it in items:
                if isinstance(it, dict):
                    for fld, val in it.items():
                        parts = fld.split("|")
                        for m in parts[1:]:
                            if m not in KNOWN_MODS:
                                print("WARN: uncommon modifier chain part:", m, "in", fld)
                        if "all" in parts[1:] and not isinstance(val, list):
                            print("ERROR: |all applied to non-list value on", fld)
                        if "re" in parts[1:]:
                            # 规范 PCRE 子集之外的常见不兼容构造提示
                            vals = val if isinstance(val, list) else [val]
                            for v in vals:
                                for bad in (r"\d", r"\w", r"\s", "(?=", "(?!", "(?:", r"\b"):
                                    if bad in str(v):
                                        print("WARN: regex contains metachar outside Sigma spec subset:", bad, "in", v)
                elif isinstance(it, (str, int)):
                    # 非字典元素：字符串列表即 keyword 全文检索（非字段匹配）
                    pass
        # condition 引用的标识符是否都定义过（跳过 1/all/of/them/not/and/or 与通配模式）
        conds = cond if isinstance(cond, list) else [cond]
        for c in conds:
            if not isinstance(c, str):
                continue
            tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_*]*", c)
            for tok in tokens:
                if tok in ("and", "or", "not", "of", "all"):
                    continue
                if tok == "them":
                    continue
                if "*" in tok:
                    if not any(re.fullmatch(re.escape(tok).replace(r"\*", ".*"), s) for s in sels):
                        print("ERROR: pattern matches no selection:", tok)
                elif tok not in sels:
                    print("ERROR: undefined selection referenced in condition:", tok)
    elif "correlation" in d:
        corr = d["correlation"]
        for req in ("type", "rules", "group-by", "timespan"):
            if req not in corr:
                print("ERROR: correlation missing mandatory key:", req)
        if not re.fullmatch(r"\d+[smhd]", str(corr.get("timespan", ""))):
            print("ERROR: timespan must be <digits><s|m|h|d> lowercase, got:", corr.get("timespan"))
        if corr.get("type") in ("event_count", "value_count"):
            if "condition" not in corr:
                print("ERROR:", corr.get("type"), "requires condition")
        if corr.get("type") in ("value_count", "value_sum", "value_avg", "value_percentile"):
            if not isinstance(corr.get("condition"), dict) or "field" not in corr["condition"]:
                print("ERROR: value_* correlation requires 'field' inside condition")

for i, doc in enumerate(docs, 1):
    check_doc(doc, i)
print("static lint finished")
PY
```

代码说明：依赖 PyYAML（`pip install pyyaml`；若装 `pysigma` 环境通常已带 `yaml` 模块）。脚本只读文件不执行 YAML 中的任何代码（用 `yaml.safe_load_all` 不用 `yaml.load`），能提前抓到规范里最典型的几类错误（`|all` 用在标量、`condition` 引用不存在名字、correlation `timespan` 格式写错或漏 `group-by`）。

## 预期输出或字段样例

### 1. Sigma 规则顶层属性清单（规范 v2.1.0）

| 属性 | 是否必填（普通检测规则） | 合法取值 / 格式 | 说明与约束 |
| --- | --- | --- | --- |
| `title` | 是 | 字符串（简洁标题） | 规则名称展示，非唯一键；推荐以技术行为命名而非直接写内部编号堆砌 |
| `id` | 推荐（关联引用需要） | 字符串 UUID（规范建议随机生成 UUID v4） | 全局唯一标识；规则逻辑大改、派生新规则且保留旧规则同时启用、或合并规则时应换**新 `id`**；不要全库复制同一个 `id` |
| `name` | 否 | 字符串（**唯一**、人类可读名，建议无空格 snake_case 如 `my_rule_name`） | 供关联规则（correlation `rules:`）按名字引用（比 `id` 可读）；引用它的工具必须能完成 `name` → `id` 映射，且 `name` 本身在规则集中保持唯一 |
| `related` | 否 | 对象列表：`{id: <UUID>, type: ...}`（关联类型如 `derived`/`obsolete` 等按规范值） | 用于追踪派生、废弃替代关系；`status: deprecated` 常用 `related` 指向替代规则 |
| `taxonomy` | 否 | 默认 `sigma`；自定义 taxonomy 名 | 决定字段名、字段值、logsource 命名的体系（如默认 taxonomy 下进程路径字段是 `Image`/`CommandLine`，某些自定义 taxonomy 用 `process_command_line` 命名——混用 taxonomy 字段名而不转换就会字段失配） |
| `status` | 否 | `stable`、`test`、`experimental`、`deprecated`、`unsupported` 五选一 | 规范定义值；`experimental` 表示可能有噪声或误报，不代表「已实测通过」 |
| `description` | 推荐 | 字符串 | 简述检测对象、前提与命中含义；`description` 不进入匹配条件 |
| `license` | 否 | 许可标识字符串（如 `MIT`、`DRL-1.1`、`CC0-1.0` 等） | 规则自身许可证；收录第三方规则库（如 SigmaHQ 官方规则常见 `DRL-1.1` Detection Rule License）时必须保留原许可标注，不要把第三方规则改标 MIT |
| `author` | 否 | 字符串 | 作者标识 |
| `references` | 否 | URL 字符串列表 | 参考出处列表 |
| `date` / `modified` | 否（部分规则集要求） | 日期字符串（`YYYY-MM-DD`，部分规范版本允许 ISO 时间） | 创建与最后修改日期 |
| `logsource` | 是（普通检测规则） | map：`category`、`product`、`service`、`definition` | 指定数据源定位（见下节）；关联规则（带顶层 `correlation:` 的 meta-rule）不用 `logsource`/`detection` |
| `detection` | 是（普通检测规则） | map：若干 search identifier + `condition` | 匹配逻辑主体（见下节） |
| `fields` | 否 | 字段名字符串列表（如 `- Image`、`- CommandLine`） | 声明命中后希望后端展示的字段列表；**纯输出元信息**，不用于过滤匹配 |
| `falsepositives` | 否（强烈推荐写） | 字符串列表 | 已知的误报场景描述（如 `Normal administration scripts`），供下游处置参考 |
| `level` | 否 | `informational`、`low`、`medium`、`high`、`critical` | 严重级别标签（供 SIEM 告警优先级使用）；与 Suricata 的 `severity` 数字方向不同，Sigma `critical` 最严重 |
| `tags` | 否 | 字符串列表（如 `attack.execution`、`attack.t1059.001`、`attack.persistence`） | 标签（常挂 ATT&CK 战术/技术编号 `attack.t<编号>`，大小写惯例以小写/上游约定为准）；tags 不参与检测匹配 |
| `scope` | 否 | 字符串列表（如 `[server]`，限定规则适用的机器/平台范围语义） | 用于声明规则适用于特定类型主机（如仅服务器存在的注册表路径），具体消费由下游工具解释 |

### 2. `logsource` 结构

| 键 | 示例值 | 作用与陷阱 |
| --- | --- | --- |
| `category` | `process_creation`、`network_connection`、`dns_query`、`registry_set`、`registry_add`、`file_event`、`webserver`、`proxy`、`firewall` 等 | 跨产品抽象的事件类别。例如 `category: process_creation` 可对应 Windows Sysmon 1、Windows Security 4688、Linux auditd `execve` 或 EDR 进程事件——具体映射哪张表由后端 processing pipeline 决定。因此 `process_creation` 下写字段 `CommandLine` 依赖管道把 `CommandLine` 映射到目标字段 |
| `product` | `windows`、`linux`、`macos`、`zeek`、`suricata`、`aws`、`azure`、`gcp`、`m365`、`okta` 等 | 产品/平台标识；后端按 `product` 选择索引/数据表（例如 `product: windows` + `service: security` → Windows 安全事件索引/`winlog.channel="Security"` 过滤） |
| `service` | `security`、`system`、`sysmon`、`powershell`、`taskscheduler`、`wmi`、`winrm`、`amsi`、`auditd`、`cloudtrail` 等 | 具体日志通道/服务；常与 `product` 搭配（如 `product: windows, service: security` 与 `product: windows, service: sysmon` 是两套字段体系——Security 4688 是 `NewProcessName`，Sysmon 1 是 `Image`） |
| `definition` | 任意说明文本，如 `"Requires Audit Process Creation and command line GPO"` | **纯文本说明字段**。很多新手以为在 `definition` 写「开启进程命令行日志」规则就会自动检查或要求该开关——不会！转换器原样忽略它，必须在部署检查卡中单独验证采集开关 |

后端数据源映射示例（概念性说明，具体索引名以本机后端配置为准）：

| `logsource` 写法 | 常见对应数据源 | 常见事件标识字段（写 `detection` 时用） |
| --- | --- | --- |
| `product: windows, service: security` | Windows `Security` 通道日志 | `EventID`（如 `EventID: 4688` 或列表 `[4624, 4625]`；后端若映射成字符串 `event.code` 由管道处理数值类型转换） |
| `product: windows, service: sysmon` 或 `category: process_creation, product: windows`（后端映射为 Sysmon 时） | Sysmon `Operational` 通道或进程创建管道 | Sysmon 用 `EventID`（或直接 `logsource` 已限定类别时部分后端不再自动加 EventID 过滤——**写 `EventID` 最显式稳妥**，但如果管道按 `logsource` 已经过滤了特定事件类型，重复 `EventID` 也是一致约束） |
| `product: windows, service: system` | `System` 通道 | `EventID: 7045`（服务安装）、`EventID: 7036` |
| `product: windows, service: powershell` | `Microsoft-Windows-PowerShell/Operational` | `EventID: 4104` / `4103` |

### 3. `detection`：选择段（search identifier）、值与条件表达式

#### 3.1 三种基本选择段结构

```yaml
detection:
    # 结构 A：字段-值映射（map）。同一 map 内不同字段之间是 AND 关系
    selection_proc:
        EventID: 1
        Image|endswith: '\powershell.exe'

    # 结构 B：值列表。同一字段下写 YAML 列表，默认列表元素之间是 OR 关系；
    # 加 |all 修饰符后列表元素之间变为 AND
    selection_cmd_or:
        CommandLine|contains:
            - 'encodedcommand'
            - 'downloadstring'
    selection_cmd_and:
        CommandLine|contains|all:
            - 'certutil'
            - '-decode'

    # 结构 C：关键字列表（selection 下直接写字符串列表，不写 字段名: 值）
    # 表示对整条事件的默认全文/消息文本做关键词搜索，不绑定具体字段！
    selection_keyword:
        - 'suspicious-lab-keyword-1'
        - 'suspicious-lab-keyword-2'

    # 结构 D：map 的列表（多个 map 元素之间是 OR 关系，单个 map 内部各字段仍 AND）
    selection_multi_map:
        - Image|endswith: '\cmd.exe'
          CommandLine|contains: 'whoami'
        - Image|endswith: '\powershell.exe'
          CommandLine|contains: 'Get-Process'

    condition: selection_proc and 1 of selection_cmd*
```

#### 3.2 条件表达式（`condition`）运算符语义

| 写法 | 逻辑含义 | 注意事项 |
| --- | --- | --- |
| `selection` | 单个命名搜索标识符成立 | `condition` 的值本身写成单个字符串（最常见） |
| `cond_a and not filter_a` | 满足 `cond_a` 且不满足 `filter_a`（支持 `and`/`or`/`not` 与括号 `( )` 组合） | 运算符优先级遵循括号优先、`not` 高于 `and`/`or` 的常规逻辑；复杂组合务必加括号明确 |
| `1 of selection*` | 匹配名字符合模式 `selection*` 的搜索标识符中**至少 1 个**（`*` 为任意字符通配，可放任意位置如 `*cmd`） | 若模式匹配不到任何已定义标识符，转换器会报错或给出无效条件（取决于工具版本，写静态检查脚本已覆盖此检查） |
| `all of filter_*` | 匹配 `filter_*` 的所有标识符全部成立 | 过滤常用；名字模式里写错通配位置会漏选或报错 |
| `1 of them` | 所有已定义、**且名字不以 `_` 开头的 search identifier** 的 OR | **高频大坑**：`them` 包含 `filter_xxx` 块！若你把过滤块命名为 `filter_main` 又写 `condition: 1 of them`，只要过滤块命中（即正常行为）条件就为真，规则变成只报正常行为！避免办法：要么用显式 `selection and not filter` 条件，要么把内部排除辅助块命名为 `_filter_xxx`（下划线开头的不计入 `them`），要么用 `1 of selection*` |
| `all of them` | 上述所有非下划线开头标识符的 AND | 规范明确不推荐滥用 `all of them`（下游用户无法方便地排除其中某条子选择来调优误报）；优先写 `all of selection*` |
| `condition` 写成 YAML 列表（如 `- cond1`、`- cond2`） | 列表中每个条件表达式分别生成一条查询（逻辑上 OR） | 部分后端/平台对多查询列表支持不同，转换后确认是否生成多条独立查询而不是合并逻辑 |

#### 3.3 特殊字段值与修饰符（对照 Modifiers Appendix v2.1.0）

| 修饰符 / 语法 | 类别 | 语义与组合示例 | 限制与常见错误 |
| --- | --- | --- | --- |
| `startswith`、`endswith`、`contains` | 通用字符串修饰 | `Image\|endswith: '\cmd.exe'`、`CommandLine\|contains: 'http://'`；不加修饰符的字符串默认**精确全等**（等价通配无 `*`，不是子串匹配） | 想匹配子串却忘了加 `\|contains` 是最常见漏报：写 `CommandLine: 'powershell'` 只会匹配整条命令行恰好是 `powershell` 这 10 个字符的事件，带路径或参数都不命中 |
| `all` | 通用列表连接符 | `Field\|contains\|all: ['a', 'b']` 把该字段列表默认 OR 改成 AND | **只允许作用于列表值**：对标量写 `Field\|all: 'a'` 在 pySigma 解析阶段直接抛异常（`modifiers.py` 中 `SigmaAllModifier` 明确拒绝标量） |
| `exists` | 通用字段存在性 | `TargetObject\|exists: true`（布尔值 true 或 false，不是字符串 `'true'`） | 只检查字段**是否存在**，不检查值是否非空：`exists: true` 对空字符串字段也会判存在；`exists: false` 表示字段不存在（不等价于「字段存在但值为空」） |
| `cased` | 通用大小写敏感 | `CommandLine\|cased: 'PowerShell'` | **Sigma 默认匹配是不区分大小写的**；加了 `cased` 才区分大小写（某些后端本身区分大小写或有特殊排序规则时仍需按目标行为验证） |
| `neq`（v2.1.0 新增） | 通用/数值不等 | `TargetUserName\|neq: 'SYSTEM'`；常与 `fieldref` 配合：`TargetUserName\|neq\|fieldref` 语义按 `fieldref` 引用比较 | 与 `not` 条件/排除选择段语义接近但后端生成形式不同；空字段对 `neq` 的匹配行为依后端三值逻辑（NULL 比较）可能漏掉字段不存在的事件——想排除某值且兼容字段缺失时用 `selection and not filter` 形式更直观可控（仍需按后端 null 行为验证） |
| `windash` | 字符串 Windows 横杠变体 | `CommandLine\|contains\|windash: '-enc'`（或在参数串上展开 `-`、`/` 等） | 自动展开 ASCII 连字符 `-`、斜杠 `/` 与多种 Unicode 横线字符（`–`、`—`、`―`）的组合排列，省去手工穷举 `-enc`/`/enc`；展开排列数随横线个数指数增长，避免在含多个 `-` 的长句上直接套 `windash` |
| `re` 与子修饰符 `re.i`/`re.m`/`re.s` | 正则表达式 | `Image\|re: '^[A-Za-z]:\\\\Windows\\\\System32\\\\[^\\\\]+\\.exe$'`（注意 YAML 单引号内反斜杠按 Sigma 转义规则处理，实际示例见下方代码块） | 规范限定 PCRE 的**受限子集**：支持 `.`、`^`、`$`、`*`、`+`、`?`、`{n,m}`、`[a-z]`、`[^a-z]`、`|`、分组 `()`；**不支持** `\d`、`\w`、`\s`、`\b`、非捕获组 `(?:...)`、前瞻断言 `(?=`/`(?!`、反向引用等！写 `[0-9]` 代替 `\d`；正则默认**区分大小写**（与 Sigma 默认字符串相反），忽略大小写用 `\|re.i` 子修饰符写法 |
| `base64` / `base64offset` | 编码变换 | `CommandLine\|base64offset: 'FromBase64String'` | `base64` 直接编码整串；`base64offset` 生成前缀偏移 0/1/2 字节对齐的三组候选子串（解决目标串在 Base64 流中未 3 字节对齐的问题）。**太短的词编码后只有几个字符，误报极高**（短子串在 Base64 随机串里常见），且编码修饰符展开的是子串搜索语义而非整行锚定 |
| `utf16le`（别名 `wide`）/ `utf16be` / `utf16` | 编码变换 | 把字符串值转为对应 UTF-16 字节编码表示 | `utf16`（带 BOM 版本，前缀 `FF FE`）匹配文件开头字节序标记，一般不适合搜任意命令行子串；宽字符匹配常用 `wide`（`utf16le` 别名） |
| `lt` / `lte` / `gt` / `gte` | 数值比较 | `DestinationPort\|lt: 1024`、`ProcessId\|gte: 4` | 只适用于数值字段；对字符串路径字段用 `lt` 会报类型错误或生成无意义比较。目标值给数字（整数） |
| `minute`/`hour`/`day`/`week`/`month`/`year` | 时间分量提取 | `EventTime\|hour: 2`（日期字段提取小时 0–23，`minute` 0–59，`day` 1–31，`week` 1–52，`month` 1–12） | 规范附录**明确警告**：这些修饰符**不处理时区转换**也不处理格式转换！若 `EventTime` 是 UTC 而你想判断「本地凌晨 2 点」，用 `hour: 2` 会按 UTC 小时过滤，结果差 8 小时 |
| `cidr` | IP 网段 | `DestinationIp\|cidr: '10.0.0.0/8'`（或 CIDR 字符串列表） | 值应为 CIDR 字符串（IP/掩码位数），不要再加 `*` 通配符；支持 IPv4 与 IPv6 |
| `fieldref` | 跨字段引用比较 | 例：比较同一事件两个字段 `SourceImage\|fieldref` 或 `TargetUserName\|neq\|fieldref: 'AnotherField'`（值位置写目标字段名字符串，如 `FieldA\|fieldref: FieldB`） | 含义是把右侧字符串当**同一条事件内另一个字段的字段名引用**而不是字面字符串！典型用途：检测 `TargetObject` 与某字段相等、或 `Image` 不等于 `ParentImage`；只有后端支持跨字段比较才能生成有效查询 |
| `expand` 与 `%placeholder%` | 管道占位符展开 | `DestinationIp\|cidr\|expand: '%dc_cidrs%'` 或 `Image\|expand: '%allowed_images%'` | 自 Sigma 1.1 起，**只有加了 `\|expand` 修饰符的 `%name%` 才被当作占位符交给 Processing Pipeline 展开**；不加 `expand` 时 `%name%` 按字面百分号字符串处理（想要字面 `%` 也可用 `\%` 转义）。若写了 `expand` 但转换管道没提供该 placeholder 的值表，pySigma 会报占位符无法解析/展开错误 |

修饰符链顺序与组合注意：

- 同一字段上修饰符用竖线连接：`Field|m1|m2: value`。修饰符按链顺序传递中间类型（源码拆解见 [Sigma 修饰符与管道转换拆解](../Sigma与YARA规则拆解/拆解注释/Sigma修饰符与管道转换拆解.md)：每个修饰符有输入/输出类型检查，例如编码类把 `SigmaString` 变成 `SigmaExpansion` 后，不能再接仅接受普通字符串的修饰符）。
- 实践中稳妥写法：先写不含通配符的字面子串值 + `contains`/`endswith`，再按需组合 `all`（对列表生效）、`cased`、`windash`；不要在一个字段上堆叠 4 层以上编码+正则+子串修饰符导致后端不支持。
- `null` 与空字符串值：写 `Field: null`（YAML 空值）匹配字段不存在或空值场景（后端对 `null` 生成 `field: *` 取反或不存在的判断方式不一）；写 `Field: ''`（单引号空串）匹配**空字符串值**。规范在「空值字段示例」中同时展示 `selection_empty1: {FieldB: ''}` 与 `selection_empty2: {FieldB: null}` 并配 `condition: selection_main and 1 of selection_empty*` 就是为了让规则兼容「空串」与「字段缺失」两种日志形态——只用其中一个在另一种形态上会漏报。

#### 3.4 转义与通配符（规范 Escape Character 原文核对结论）

Sigma 字符串中的通配符是 `*`（任意字符序列）和 `?`（单个字符）；反斜杠 `\` 用来转义 `*`、`?` 和 `\` 自身。规范明确总结的写法：

| 想表达的目标值（字面前/通配意图） | YAML 单引号内 Sigma 写法 | 说明 |
| --- | --- | --- |
| 普通路径 `C:\Windows\cmd.exe`（反斜杠后不是通配符） | `'C:\Windows\cmd.exe'` | 反斜杠后不是 `*`/`?`/`\` 时，单写 `\` 就是普通反斜杠（规范推荐简单写法） |
| 通配匹配 `C:\Windows\` 下任意路径（反斜杠 + 通配符 `*`） | `'C:\Windows\*'` 或按双反斜杠惯例 `'C:\Windows\\*'`（注意解释区别） | **关键陷阱**：当反斜杠紧邻通配符 `*` 时，`\*` 被解释成「字面量星号」而不是「反斜杠 + 任意字符」！若目录根路径以 `\` 结尾紧跟 `*`，必须把反斜杠本身转义写成 `\\*`，即反斜杠字面 + 通配符语义 |
| 字面量 `*`（不想当通配） | `'\*'` | `\*` 表示一个普通星号字符 |
| 字面量反斜杠 + 通配符星号 | `'\\*'` | 两个反斜杠表示一个字面 `\`，紧跟的 `*` 是通配符 |
| 字面量反斜杠 + 字面量星号（三个字符 `\`、`*` 前的反斜杠） | `'\\\*'` | 规范示例：三个反斜杠同时转义反斜杠与星号 |

实战防错简化建议（避免在长 Windows 路径里手算 3 个还是 4 个反斜杠）：

1. **Windows 路径一律用 YAML 单引号 `'...'`**，不用双引号 `"..."`。在 YAML 双引号里 `"C:\Users\admin"` 的 `\U` 会触发 YAML 非法转义报错，`\t` 会被 YAML 吃成 Tab 制表符——这是第一大新手报错来源。
2. 匹配路径结尾尽量用 `endswith: '\cmd.exe'`（`endswith` 自动在值末尾补齐匹配锚点，自己不用在值尾写 `*`）；匹配路径目录包含用 `contains: '\Temp\'`（值尾是 `\` 后面没有 `*`，反斜杠按普通字符处理，不会触发 `\*` 转义歧义）。尽量避免手写以 `\*` 结尾的值。
3. 匹配 PowerShell 编码参数中的字面百分号 `%` 或特殊字符时，记得 `%var%` 不加 `expand` 就是字面量；正则 `|re` 里 `^`、`$`、`.` 和分组括号按 PCRE 子集语义走。

### 4. 完整可运行骨架示例（字段映射与元数据标注对照）

下面示例展示 `logsource`、`detection`（多个 selection + filter）、`fields`、`falsepositives`、`tags` 组合（字段是否在你的后端叫这些名字取决于对应 pipeline，离线未转换验证）：

```yaml
title: Sigma Field Mapping Skeleton Example
id: 3f2a91c4-8d6e-4b1a-9c2d-7e5f0a1b2c3d
name: sigma_field_mapping_skeleton_example
status: experimental
description: Selects lab-marked process creation for field mapping verification
author: '<AUTHOR>'
date: 2026-12-24
license: MIT
logsource:
    product: windows
    category: process_creation
    definition: 'Requires process creation events with Image and CommandLine populated'
detection:
    selection_main:
        Image|endswith:
            - '\powershell.exe'
            - '\pwsh.exe'
        CommandLine|contains: '<SYNTH_MARKER>'
    filter_benign_path:
        Image: 'C:\Program Files\TrustedAdminTool\admin.ps1'
    condition: selection_main and not filter_benign_path
fields:
    - Image
    - CommandLine
    - ParentImage
    - User
falsepositives:
    - Authorized lab scripts containing the same marker
level: medium
tags:
    - attack.execution
    - attack.t1059.001
```

说明：上面 `filter_benign_path` 用 `Image` 与 `selection_main` 的 `Image|endswith` 组合排除时，注意排除条件比包含条件更严格（只有 `Image` 精确等于那一条路径才排除），这是预期的「排除子集」语义；反过来的错误写法是在 `selection_main` 写 `Image|endswith` 而 `filter` 写 `CommandLine|contains` 且不预期被过滤的其他场景。`EventID` 未在 selection 里显式写是因为 `category: process_creation` 在后端 pipeline 会映射到对应进程创建数据源（若后端把 `process_creation` 映射到同时包含其他事件的通道而未自动加事件号过滤，建议显式补 `EventID: 1` 或 `4688`——取决于目标数据源，Sysmon 是 1、Security 是 4688，**不要在一个只映射到单一事件类型的源上盲写一个会冲突的 EventID**）。

## 失败或空结果判据

### 转换/校验失败（命令非零退出或抛异常）

| 报错现象或触发写法 | 根因 | 修正方法 |
| --- | --- | --- |
| YAML `ScannerError` / `could not find expected ':'` / `found unknown escape character` | Windows 路径或正则写在 YAML 双引号 `"..."` 内（如 `"C:\Users\..."` 的 `\U`、`\n`、`\d` 被 YAML 当转义序列）；或值里含 `: `（冒号空格）未加引号 | 改单引号 `'...'`；字符串内含冒号空格或开头特殊符号一律用引号包住整个字符串 |
| pySigma 报 `all` 修饰符不能用于单值（`SigmaAllModifier` 类型检查异常） | `Field\|all: 'onlyone'`（对标量加 `\|all`） | 改成列表 `Field\|all: ['onlyone']`——但这种单元素列表毫无必要，直接去掉 `\|all`；多条件需求拆成两个 selection 用 `and` 连接 |
| `Unknown modifier 'xxx'` | 修饰符拼写错误（如写成 `substring` 或 `suffix`），或正则子修饰符写成了 `\|re\|i`（部分版本只认点号子修饰符 `\|re.i`） | 用规范修饰符名（`endswith`、`contains`、`re.i`），本机用 `sigma convert` 实际验证一次 |
| `condition` 报未定义标识符 / `Pattern ... did not match` | `condition` 引用了拼错的 selection 名、模式 `1 of sel_*` 匹配不到任何选择段（如选择段叫 `sel1` 没有下划线，却写 `sel_*`） | 统一命名前缀与下划线风格（如 `selection_xxx`、`filter_xxx`），用本文静态 lint 脚本预检 |
| `Placeholder '%...%' could not be resolved` | 用了 `expand` 但转换时未提供对应 placeholder 列表（未指定 `-p` 自定义管道或未传 `--pipeline` 变量值） | 在自定义 Processing Pipeline 中通过 placeholder 转换提供值列表（环境相关值不要写死在通用规则里），或在测试时先去掉 `expand` 换成具体测试值 |
| `sigma: command not found` 或 `No matching plugin` / 找不到 target `xxx` | 未安装 `pysigma` 或未安装对应后端插件；把目标名写错（target 名由插件注册） | 先 `python3 -m pip show pysigma` 确认安装，用 `sigma plugin list` / `sigma plugin find <关键词>` 查官方插件名并安装（联网环境） |

### 转换成功（exit=0）但查询逻辑与预期不符（静默错误，最危险）

1. **转换出的查询里字段名还是 `Image`/`CommandLine`，你的 SIEM 里只有 `process.executable`/`process.command_line`**：没给正确的 `-p` 处理管道（或后端插件默认 pipeline 只映射了部分 logsource）。对照生成的查询语句逐字段核对目标索引 mapping，必要时编写自定义 Processing Pipeline 做 `field_name_mapping`。
2. **把字符串列表当成 AND 匹配了**：`Field: ['a', 'b']` 是 OR，不是 AND；只有 `Field|all: ['a', 'b']`（或拆两个不同字段名的 map 项，注意同名字段在 YAML 同一个 map 里写两次会被 YAML 解析器后者覆盖前者！）才是 AND。**同名字段在一个 map 里重复写两行是严重 YAML 陷阱**：`{CommandLine: a, CommandLine: b}` 解析后只剩 `b`，`a` 被静默丢弃——必须写成 `CommandLine|contains: [a, b]` 配 `|all` 或拆成两个 selection 用 `condition: sel1 and sel2`。
3. **`filter` 被当成正向选择条件**：`condition: filter_main` 而不是 `selection_main and not filter_main`，规则只匹配白名单里的正常行为。
4. **`1 of them` 把 `filter_` 包进去了**：条件写 `1 of them` 时 `filter_xxx` 没加下划线前缀，导致排除条件变成正向 OR 分支。用本文 lint 脚本或直接检查 `detection` 里每个非下划线开头块是否都是正向匹配块。
5. **全文关键词列表与字段 map 混用的性能与语义**：selection 里直接写 `- foo` 字符串列表生成的是全文关键词搜索（在很多后端是对整条 JSON 所有字段 OR 匹配，可能命中无关字段如错误消息正文），比指定 `CommandLine|contains` 噪声大得多。
6. **`EventID` 数值与后端字符串类型不匹配**：原始 Windows XML 里 EventID 是整数，但 ECS/部分索引把事件号存成 `keyword` 字符串 `'4688'`（如 `event.code`）。若管道没有处理类型转换，后端查询把 `4688` 按整型比较字符串字段，返回 0 条。解决：确认后端 pipeline 是否做了 `value` 类型映射（pySigma 管道支持类型转换转换值），或在离线目标索引实测一条 `event.code` 查询。
7. **`logsource` 拼错或后端不认识**：`category: process_creations`（多复数 s）或自定义 `service` 名未在 pipeline 注册时，pySigma 可能报 `Unsupported logsource` 错误（明确失败），或者在没有严格校验的管道下生成**不带数据源过滤的宽查询**——转换成功后一定检查生成的后端语句是否带了索引/通道/事件类型过滤。

## 对应事件与日志字段

Sigma 规则与日志源的「事件 ID / 字段」映射关系如下（占位符 `<EVENT_ID>`、`<LOG_PATH>`、`<RULE_PATH>`）：

| Sigma 概念 | 对应日志源字段（Windows / Linux / 网络 / 云） | 映射说明与占位符约定 |
| --- | --- | --- |
| `<EVENT_ID>`（规则中常写 `EventID`） | Windows XML `System/EventID`（整数，如 `4688`、`4624`）；Sysmon 通道 `<EventID>`（`1`/`3`/`11` 等）；System 服务事件 `7045` | Sigma 规则常写 `EventID: 4688`；不同后端映射为 `EventID`（整数）、`winlog.event_id`（整数）或 `event.code`（ECS 常为字符串）。写规则前先看对应 Sigma pipeline 的字段映射表；Sysmon 用 `category: process_creation` 映射到 Sysmon 时若管道不自动限制 ID，检查目标管道是否按类别绑定了固定事件号 |
| 日志通道/服务约束（替代纯事件号过滤） | Windows 通道 `<LOG_CHANNEL>`（`Security`、`Microsoft-Windows-PowerShell/Operational` 等）、Linux 日志源标识、Zeek `#path`、Suricata `event_type`、云 `eventSource` | 在 Sigma 里通过 `logsource.service`/`product`/`category` 表达，由后端 pipeline 转成索引过滤或字段过滤（如 Suricata 的 `event_type: alert`、CloudTrail 的 `eventSource`），不要在 `detection` 里乱猜 `Channel` 字段名而不确认后端有该映射字段 |
| 规则文件与离线测试日志占位 | `<RULE_PATH>` = 规则 `.yml` 路径（或含 correlation 的多文档文件）；`<LOG_PATH>` = 离线导出的测试日志（JSONL 或 XML/CSV 转换后的后端 JSON 文档） | 后端回放测试时，`EventData` 已被采集管道展平成顶层字段（例如 JSON 文档里叫 `CommandLine` 还是嵌套在 `winlog.event_data.CommandLine` 或 `event_data.CommandLine`）由采集 agent 决定——这正是 processing pipeline 负责解决的字段结构差异 |

库内参考示例：[为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)、[为 System 7045 写服务路径候选规则](../../Sigma规则/为%20System%207045%20写服务路径候选规则.md)；关联规则与编写模板见同目录 [Sigma 规则编写模板](Sigma模板.md)。

## 证据状态

文档核对：规则属性、合法 `status`/`level` 取值、`condition` 运算符（含 `them` 排除下划线前缀规则）、转义规则、全部 v2.1.0 修饰符与限制（含 `re` 正则子集、`time` 修饰符不处理时区警告、`expand` 语义）均逐条对照本库归档的 Sigma Specification v2.1.0 与 Modifiers Appendix v2.1.0 原文及 pySigma 归档源码拆解；CLI 命令与静态 lint 脚本按 pySigma 文档与 Python 标准库/PyYAML 接口整理，未在本机安装 pySigma 实际运行转换命令。

## 来源与许可

- 来源：Sigma Rules Specification v2.1.0（SigmaHQ），上游仓库 `https://github.com/SigmaHQ/sigma-specification`（规范站点 `https://sigmahq.io/sigma-specification/`）；固定提交 `ba9251aa834b11a70dbf80836b453dba99c5159e`；库内原文 [sigma-rules-specification.md](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-rules-specification.md)、[sigma-appendix-modifiers.md](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-appendix-modifiers.md)、[sigma-correlation-rules-specification.md](../Sigma与YARA规则拆解/上游原文/sigma-specification/sigma-correlation-rules-specification.md)；取得时间：上游归档见库内清单，本卡核对与写入日期 2026-12-24；许可：Public Domain（规范仓库标注，见库内 `上游原文/LICENSE` 与 README 清单）；适用条件：具体字段映射与 target 生成语句依所装 pySigma 版本与后端插件版本为准。
- 来源：pySigma 源码与 CLI 文档（SigmaHQ），`https://github.com/SigmaHQ/pySigma`，`https://github.com/SigmaHQ/pysigma-cli`；库内归档参考提交 `becabfe1816500ae67230c756578f86c995b6e0e`（`modifiers.py` 与 `pipeline.py` 已归档本库，见 [Sigma 修饰符与管道转换拆解](../Sigma与YARA规则拆解/拆解注释/Sigma修饰符与管道转换拆解.md)）；取得时间：核对日期 2026-12-24；许可：LGPL-2.1（pySigma 源码）；适用条件：CLI 子命令与参数名以本机 `sigma --help`、`sigma convert --help` 为准（不同 pySigma 版本对 `check`/`list` 子命令支持略有差异）。
- 库内参考：本库 [Sigma规则](../../Sigma规则/README.md) 目录下既有规则示例（项目自写片段，MIT，见各文件出处说明）。
- 本文结构说明、修饰符表、陷阱分析与静态自检脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
