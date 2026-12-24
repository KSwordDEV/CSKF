# YARA 规则结构与编写

适用系统与版本：YARA 4.6.0 及兼容 4.x（`yara`/`yarac`；YARA-X 语法差异另核） ｜ 权限与前提：对 `<RULE_PATH>` 与 `<SCAN_PATH>` 有只读权限；隔离环境中使用合成测试文件，扫描进程内存需目标进程读权限 ｜ 完整命令：`yarac --fail-on-warnings <RULE_PATH> <COMPILED_PATH>`、`yara -r -s -a <TIMEOUT_SEC> <RULE_PATH> <SCAN_PATH>` ｜ 预期输出或字段样例：命中时输出 `<RULE_NAME> <SCAN_PATH>`，`-s` 附字符串偏移与匹配文本 ｜ 失败或空结果判据：无输出且退出码 0 表示未命中；编译报错、`scanning timed out`、`too many matches` 需按报错调优 ｜ 对应事件与日志字段：YARA 本身不产生 Windows/Linux 事件日志；规则命中记录与 Suricata/Sigma 告警通过 `<LOG_PATH>` 的 `rule_name`、`file_path`、`match_offset` 关联 ｜ 来源与许可：YARA v4.6.0 官方文档（BSD-3-Clause）与库内机制拆解，2026-12-24，详见文末 ｜ 证据状态：文档核对

## 完整命令

编译期先做语法与警告校验，再用合成样本验证命中与不命中。以下命令均在隔离目录执行，`<RULE_PATH>` 为规则文件，`<SCAN_PATH>` 为单个文件或目录，`<COMPILED_PATH>` 为编译后规则产物。

```bash
# 1) 编译规则；--fail-on-warnings 把警告升级为错误，避免带慢匹配警告上线
yarac --fail-on-warnings <RULE_PATH> <COMPILED_PATH>

# 2) 递归扫描目录，打印命中的字符串与偏移；-a 设置单文件扫描超时秒数
yara -r -s -a <TIMEOUT_SEC> <RULE_PATH> <SCAN_PATH>

# 3) 使用预编译规则、-p 多线程、-t 只跑指定标签的规则
yara -C -r -p <THREAD_COUNT> -t <TAG> <COMPILED_PATH> <SCAN_PATH>
```

参数说明：`-r` 递归目录；`-s` 输出命中字符串及偏移；`-a <TIMEOUT_SEC>` 超时秒数（注意 `-t` 是标签过滤，不是超时）；`-C` 加载编译后的 arena 文件；`-p <THREAD_COUNT>` 目录扫描线程数；`-t <TAG>` 按 `tags:` 过滤规则；`--fail-on-warnings` 见 YARA 4.6.0 `docs/commandline.rst`。其余参数查 `yara --help` 与上游手册。

规则模板（示例仅检测合成标记，不含真实恶意特征）：

```yara
import "pe"

rule SYNTH_Lab_Marker_Example : lab test
{
    meta:
        description = "合成测试标记：验证字符串、条件与 PE 模块组合"
        author = "<AUTHOR>"
        date = "2026-12-24"
        reference = "项目补写，MIT"

    strings:
        $a = "<SYNTH_MARKER_ASCII>" ascii fullword
        $b = "<SYNTH_MARKER_WIDE>" wide nocase
        $c = /<SYNTH_PREFIX>[0-9]{4}<SYNTH_SUFFIX>/
        $h = { 4D 5A 90 00 03 00 00 00 }

    condition:
        uint16(0) == 0x5A4D and
        filesize < 2MB and
        ($a or $b or $c) and
        ($h at 0 or not pe.is_pe)
}
```

字符串与条件要点：
- `ascii`（默认）、`wide`、`nocase`、`fullword`、`xor`、`base64`、`private` 按匹配对象选取；`wide`、`nocase`、`xor` 会扩展编译期原子数量，增加编译与扫描成本。
- `condition` 支持布尔运算、`#a > 2`（匹配次数）、`@a[0]`（首处偏移）、`!a`（字符串长度）、`for any i in (1..pe.number_of_sections) : (...)` 等；模块需先 `import`，如 `pe`、`elf`、`dotnet`、`math`、`hash`、`string`。
- `global` 规则对整个命名空间所有规则生效，`private` 结果不单独输出，仅作其他规则的前置条件；`tags:` 用于按场景筛选。

## 预期输出或字段样例

编译成功无输出、`$? = 0`；命中时：

```text
SYNTH_Lab_Marker_Example <SCAN_PATH>
0x<OFFSET>:$a: <SYNTH_MARKER_ASCII>
```

合成负例（不含标记且不是 PE）扫描输出为空、退出码 0。YARA 的退出码反映扫描错误而非是否命中，命中判断以标准输出为准；`-C` 加载不兼容的编译产物会输出 `rules were compiled with a different version of YARA`。

## 失败或空结果判据

- 编译报 `error: syntax error` 或 `unknown identifier`：核对 `import`、字符串修饰符组合（如 `xor` 与 `base64` 互斥）与 YARA 版本；`--fail-on-warnings` 下慢匹配警告会直接失败，需先改写条件或显式接受警告。
- 扫描输出为空：先确认正例合成文件确实包含规则字符串，再核对 `filesize`、`uint16(0)`、`pe.*` 等前置条件是否把样本排除；空结果不等于规则失效。
- `scanning timed out` / `too many matches`：存在高成本正则、宽泛 `nocase`/`xor` 或过大文件；增加 `-a` 前先收窄原子与条件。
- `could not open file`：检查路径、权限及目录递归选项；内存/进程扫描报 `can not attach to process` 时核对操作系统权限与隔离授权。

## 对应事件与日志字段

YARA 引擎本身不写入 Windows 安全日志或 Linux auditd 事件；它由 EDR/扫描服务调用时，命中结果通常落在服务自身日志或告警平台。可检索字段：`rule_name`、`namespace`、`tags`、`file_path`、`file_size`、`sha256`、`string_identifier`、`match_offset`、`scan_duration_ms`、`timeout`。日志路径以 `<LOG_PATH>` 表示；与主机事件关联时按时间戳与 `ProcessId`/`Image`/`TargetFilename` 对齐（Sysmon 1/11/13、Windows 4688，字段以实际采集配置为准）。

## 性能与误报控制

- 编译期以 4 字节原子建立 Aho-Corasick 自动机，原子质量过低或字符串少于 4 字节会触发慢匹配警告；优先选高熵、位置稳定的字面量，用 `fast_pattern` 思路（在 YARA 中体现为选择最具区分度的字符串参与条件）减少回退验证。
- 用 `filesize < <LIMIT>`、文件头魔数、`pe.is_pe` / `pe.number_of_sections` 等廉价条件前置，避免对每个文件执行昂贵正则或模块解析。
- 通用字符串（URL 片段、常见 API 名、单个导入函数）单独作命中条件误报高；用 `2 of ($a*)` 加上下文条件收敛，并把白名单路径与签名发布者写入平台侧抑制，而不是放宽规则本身。
- 上线前用正常系统文件集（安装包、办公文档、构建产物）跑负例集统计误报率，记录规则版本、扫描集规模与命中数。

## 来源与许可

- 来源：YARA 官方文档 `Writing YARA rules`、`Command line`、`Modules`（VirusTotal / YARA 项目，<https://yara.readthedocs.io/>），版本 v4.6.0（固定提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`），取得时间 2026-12-24，许可 BSD-3-Clause（上游 `COPYING`）。
- 库内机制原文与注释：[YARA 引擎与规则匹配机制](../YARA引擎与规则匹配机制/README.md)、[Sigma 与 YARA 规则拆解](../Sigma与YARA规则拆解/README.md)、[YARA 文件规则](../../YARA文件规则/README.md)。
- 适用条件：示例参数以 YARA 4.6.0 CLI 为准，YARA-X 与旧版 3.x 的选项及模块行为需按对应版本手册复核；本文补写部分许可 MIT，仅用于授权隔离环境中的规则编写与测试。
