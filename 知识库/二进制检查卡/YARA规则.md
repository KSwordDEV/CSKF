# YARA 规则编写与测试

适用系统与版本：YARA 4.x（`yara`/`yarac`；YARA-X 语法差异另核）、Linux/Windows 分析机、Python 3.x ｜ 权限与前提：对 `<RULE_PATH>`、`<SCAN_PATH>`、`<TEST_SET_DIR>` 只读；使用合成测试文件与自制规则，不收录真实恶意样本或真实家族特征 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-BIN-12`；规则语法与模块细节见 [YARA规则结构](../检测响应/检测工程与证据/规则工程/YARA规则结构.md)，加壳规则示例见 [加壳识别](加壳识别.md)，脚本规则方向见 [脚本检测](脚本检测.md)。

## 适用系统与版本

- 家族规则：针对已确认的单一族/版本组合，要求多个高区分度字符串或字节模式同时命中，并限定 `filesize` 与格式头；用于高置信度告警，覆盖窄、维护成本高。
- 通用规则：针对加载器与行为结构（如 PE 节权限、导入组合、熵、脚本原语组合），覆盖面广但误报高；适合作为 `level: low/medium` 线索，需要白名单与二次判定。
- `<TEST_SET_DIR>` 建议分为 `positive/`（合成正例：含设计标记的测试文件）与 `negative/`（合成负例：正常系统工具/自有编译程序/合法压缩包），每类记录预期命中与预期不命中，逐版回归。

## 权限与前提

- `<RULE_PATH>` 为单条或一组规则文件；`<COMPILED_PATH>` 为 `yarac` 产物；`<SCAN_PATH>` 为待扫文件或目录；`<TIMEOUT_SEC>` 为单文件扫描超时秒数。
- 只使用合成标记与结构特征；不把真实恶意样本、真实家族专有字节串或第三方样本集写入正式卡。
- 上线前先 `yarac --fail-on-warnings` 校验，再用测试集计算命中/误报/超时，并做性能评估（大目录、高熵文件、宽 `wide`/`xor` 修饰会放大开销）。

## 完整命令

编译校验与扫描（YARA 4.x）：

```bash
# 1) 编译并把警告视为错误，避免慢匹配或空规则带病上线
yarac --fail-on-warnings '<RULE_PATH>' '<COMPILED_PATH>'

# 2) 对合成测试集递归扫描，-s 输出命中字符串与偏移，-a 设置单文件超时秒数
yara -r -s -a <TIMEOUT_SEC> '<RULE_PATH>' '<TEST_SET_DIR>'

# 3) 使用预编译规则与标签过滤，记录结果供回归比对
yara -C -r -p <THREAD_COUNT> -t <TAG> '<COMPILED_PATH>' '<TEST_SET_DIR>' > '<SCAN_RESULT_PATH>'
```

合成测试规则示例（`meta` 写清用途、作者、日期与许可；仅检测合成标记与结构特征）：

```yara
import "pe"

rule SYNTH_Lab_Family_Example : family test
{
    meta:
        description = "合成家族规则示例：多个合成标记共现 + PE 头与体积约束"
        author = "<AUTHOR>"
        date = "2026-12-24"
        reference = "项目补写，MIT；仅用于测试流程演示"

    strings:
        $m1 = "<SYNTH_FAMILY_MARKER_1>" ascii fullword
        $m2 = "<SYNTH_FAMILY_MARKER_2>" wide nocase
        $b1 = { 4D 5A 90 00 03 00 00 00 }

    condition:
        uint16(0) == 0x5A4D and
        filesize < 2MB and
        $b1 at 0 and
        all of ($m*)
}

rule SYNTH_Lab_Generic_Triage : generic triage
{
    meta:
        description = "合成通用规则示例：少量导入 + 可写可执行节，仅作低置信度线索"
        author = "<AUTHOR>"
        date = "2026-12-24"
        reference = "项目补写，MIT"

    condition:
        uint16(0) == 0x5A4D and
        filesize < 4MB and
        pe.number_of_imports < 10 and
        for any i in (0..pe.number_of_sections - 1) : (
            pe.sections[i].characteristics & pe.SECTION_MEM_WRITE != 0 and
            pe.sections[i].characteristics & pe.SECTION_MEM_EXECUTE != 0
        )
}
```

回归对照（把本次结果与基线清单比对，统计新增命中、漏报与误报）：

```bash
# 正例应命中、负例应为空；用 diff 对照上一版结果，新增命中逐条人工复核
grep -c 'SYNTH_Lab_Family_Example' '<SCAN_RESULT_PATH>' || true
diff -u '<BASELINE_RESULT_PATH>' '<SCAN_RESULT_PATH>' || true
```

## 预期输出或字段样例

```text
# yarac 成功：无输出，退出码 0；失败时给出行号与警告/错误文本

# yara -r -s 命中（合成值）
SYNTH_Lab_Family_Example <TEST_SET_DIR>/positive/<SYNTH_POSITIVE_FILE>
0x<OFFSET>:$m1: <SYNTH_FAMILY_MARKER_1>
0x<OFFSET>:$m2: <SYNTH_FAMILY_MARKER_2>
SYNTH_Lab_Generic_Triage <TEST_SET_DIR>/positive/<SYNTH_POSITIVE_FILE>

# 负例期望：无输出，退出码 0
```

判读基线：先用 `yarac --fail-on-warnings` 保证可编译、无慢匹配警告；正例全部命中对应规则、负例零命中；通用规则命中与家族规则命中分开记账，前者只作线索；每次规则变更后保留 `<SCAN_RESULT_PATH>` 与基线差异，记录误报样本来源与调优动作。

## 失败或空结果判据

- `yarac` 报 `syntax error` 或 `slow matching, considering slow pattern`：按行号修正语法或改用更具体的原子串；`--fail-on-warnings` 下警告也会使编译失败，不得跳过上线校验。
- 正例未命中：检查 `pe` 模块是否仅用于 PE 文件、`uint16(0) == 0x5A4D` 与测试文件实际格式是否一致、`filesize` 上限是否过低，以及 `wide`/`nocase`/`xor` 修饰是否改变匹配字节。
- 负例大面积命中通用规则：说明结构条件过宽；补充 `filesize` 范围、可信签名或导入白名单条件，或降级为 `triage` 标签并转入二次判定，不直接产生高危告警。
- `yara` 输出 `scanning timed out` 或 `too many matches`：用 `-a <TIMEOUT_SEC>` 收紧单文件超时，减少 `wide`/`xor`/`base64` 修饰与无界正则，先对目录做体积预筛。
- `yara: error: cannot open file`：核对 `<RULE_PATH>`、`<SCAN_PATH>` 与权限；路径含空格需加引号。
- 无输出且退出码 0：表示未命中，不等于文件安全；YARA 只做静态匹配，不覆盖加密、运行时解密与内存态载荷。

## 对应事件与日志字段

- YARA 本身不产生 Windows/Linux 事件日志；命中结果通常在扫描器输出或 `<LOG_PATH>` 中记录 `rule_name`、`file_path`、`match_offset`、`matched_string`、`scan_ts`、`sha256`。
- 与宿主事件关联时：Windows Security 4688（`NewProcessName`、`ProcessCommandLine`）、Sysmon 11/15（`TargetFilename`、`Hash`）与 Defender/Operational 1116/1117（`FileName`、`ThreatName`、`Action`）；`<EVENT_ID>` 按现场版本核对。
- 规则命中可以与 [样本信息](样本信息.md) 的 `<SYNTH_SHA256_64HEX>` 关联形成证据链，不替代签名、来源与行为判定。

## 来源与许可

来源：项目补写，对照 YARA 4.x 官方文档（`yara`/`yarac` 命令行、`pe` 模块、编写建议）与库内 [YARA规则结构](../检测响应/检测工程与证据/规则工程/YARA规则结构.md)；版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 YARA 文档按 BSD-3-Clause；适用条件：仅隔离环境使用合成测试集与自写规则，不收录真实恶意样本或真实家族特征，规则上线前需按现场文件基线回归误报与性能。

## 证据状态

证据状态：文档核对
