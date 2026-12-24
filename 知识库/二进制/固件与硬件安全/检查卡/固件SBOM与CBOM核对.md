# 固件 SBOM 与 CBOM 核对（B-DEEP-053）

适用系统与版本：隔离 Linux 固件分析环境（Debian 12/Ubuntu 22.04+ 或一次性容器），CycloneDX 1.6（含 `cryptoProperties` 加密材料字段）、SPDX 2.3（`packages[]`/`externalRefs[]`）、EMBA 2.x（库内归档 README 标注 v2.0.5，SBOM profile `default-sbom.emba`）、Syft 1.x、Grype 0.x / Trivy 0.50+、`jq` 1.6+、Python 3.11+ ｜ 权限与前提：仅对自有或书面授权固件镜像做静态离线分析，不执行解包出的 ELF/脚本、不连接自动更新漏洞库；EMBA 如启用仿真/动态分析须另获授权并在断网隔离环境进行；输出目录为本次任务专用 ｜ 完整命令：见下文 `jq` 结构校验、CycloneDX/SPDX 字段核对与离线 Python 版本/加密材料聚合脚本 ｜ 预期输出或字段样例：`bomFormat=CycloneDX`、`specVersion=1.6`、`metadata.component`、`components[].name/version/purl/cpe/cryptoProperties`、`spdxVersion=2.3`、`packages[].versionInfo/externalRefs[].referenceType`、EMBA 日志目录中的 `<CBOM_JSON>` 加密材料条目与漏洞匹配 `matches[].matchDetails` ｜ 失败或空结果判据：固件加密/私有打包导致解包为空时，SBOM/CBOM 为空属覆盖缺口而非「无组件/无加密材料」；EMBA 2.x CBOM 具体输出文件与字段随版本变化，**写卡时核对**；`components_without_purl_or_cpe` 偏高时漏洞匹配易漏报；`matches: []` 可能是离线库过期或 CPE 误配，不能直接判「无漏洞」 ｜ 对应事件与日志字段：CycloneDX 1.6/SPDX 2.3 组件与加密字段、EMBA 日志与报告目录、Syft/Grype/Trivy 版本与离线库时间、分析主机进程与文件审计；`<LOG_PATH>`、`<SBOM_JSON>`、`<SBOM_SPDX>`、`<CBOM_JSON>`、`<VULN_JSON>`、`<OUT>`、`<EVENT_ID>` ｜ 来源与许可：CycloneDX 1.6 / SPDX 2.3 规范、EMBA 2.0.5（GPL-3.0）、Syft/Grype（Apache-2.0）与库内 SBOM 核对卡（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-053`，落地 `B-HW-01`，复用现有 [固件成分与 SBOM 核对](../../../固件检查卡/成分清单.md)；本卡聚焦 CycloneDX 1.6/SPDX 2.3 字段核对、EMBA 2.x CBOM/加密材料输出核对与版本/漏洞匹配规则方向，不重复解包操作流程。

## 适用系统与版本

- SBOM 规范字段：
  - CycloneDX 1.6：`bomFormat`、`specVersion`、`serialNumber`、`metadata.timestamp`、`metadata.component`（`type`/`name`/`version`/`hashes`）、`components[].bom-ref`/`type`/`name`/`version`/`purl`/`cpe`/`hashes`/`licenses`/`cryptoProperties`（算法、密钥长度、证书/协议相关属性，具体子字段以 1.6 JSON Schema 与本机输出核对）、`dependencies`。
  - SPDX 2.3：`spdxVersion`、`creationInfo.created`、`packages[].name`/`versionInfo`/`checksums[].checksumValue`/`externalRefs[].referenceType`（`purl`/`cpe23Type`）/`referenceLocator`、`relationships`。
- EMBA 2.x：库内归档 [README.upstream.md](../固件分析/上游原文/emba/README.upstream.md) 标注 v2.0.5 并提供 `default-sbom.emba` SBOM profile；EMBA 生成 SBOM/CBOM 报告的具体文件名、模块开关与加密材料字段**写卡时按本机 EMBA 2.x 输出核对**，不臆测路径。
- 占位符：`<FIRMWARE_IMAGE>`、`<EXTRACTED_FS>`、`<SBOM_JSON>`、`<SBOM_SPDX>`、`<CBOM_JSON>`、`<VULN_JSON>`、`<EMBA_LOG_DIR>`、`<LOG_PATH>`、`<OUT>`、`<VULN_DB_DATE>`、`<EVENT_ID>`；示例值仅合成，不含真实密钥、证书或设备标识。

## 权限与前提

- 只读边界：本卡只核对已生成的 SBOM/CBOM JSON 与报告目录；不执行 `chroot`、不刷写、不运行固件二进制、不联网更新漏洞库。
- 离线漏洞库须记录构建日期 `<VULN_DB_DATE>`；陈旧库结果不得标为「最新状态」。
- EMBA 的 SBOM/CBOM 与漏洞报告可能含凭据线索、密钥材料路径与组件路径，按敏感材料管理并脱敏后再入库。

## 完整命令

```bash
# 0) 核对输出文件与工具版本留档（只读）
ls -la <EMBA_LOG_DIR> <OUT> 2>/dev/null
jq -r '.bomFormat, .specVersion, (.metadata.component.name // "<UNKNOWN>"), (.metadata.component.version // "<UNKNOWN>")' <SBOM_JSON>
jq -r '.spdxVersion, (.creationInfo.created // "<UNKNOWN>")' <SBOM_SPDX>
```

参数就地说明：`ls -la` 确认 EMBA 日志目录与输出文件是否存在（不猜测 CBOM 文件名）；`jq -r` 依次输出 CycloneDX 的格式与规范版本、顶层组件名/版本，以及 SPDX 版本与创建时间。

```bash
# 1) CycloneDX 1.6 组件、标识与加密材料字段核对
jq -e '.bomFormat == "CycloneDX" and .specVersion == "1.6" and (.components | length > 0)' <SBOM_JSON>
jq '[.components[] | select((.purl == null) and (.cpe == null)) | .name] | length as $m | "components_without_purl_or_cpe=\($m)"' -r <SBOM_JSON>
jq '[.components[] | select(.cryptoProperties != null) | {name, version, cryptoProperties}]' <SBOM_JSON> | head -n 60
jq -r '[.components[]? | [.name, (.version // ""), (.purl // ""), (.cpe // ""), ((.cryptoProperties // {}).algorithmType // "")] | @tsv]' <SBOM_JSON> | head -n 60
```

参数就地说明：`jq -e` 以退出码校验格式与规范版本（非零表示结构不符或组件为空）；`select((.purl == null) and (.cpe == null))` 统计缺唯一标识的组件数；`cryptoProperties` 在 CycloneDX 1.6 中承载加密材料属性，具体子字段按 Schema 与本机输出核对；若 EMBA CBOM 为独立文件 `<CBOM_JSON>`，对 `<CBOM_JSON>` 执行同样的 `jq` 校验。

```bash
# 2) SPDX 2.3 字段与漏洞匹配复核（离线库日期必须留档）
jq -e '.spdxVersion == "SPDX-2.3" and (.packages | length > 0)' <SBOM_SPDX>
jq -r '[.packages[]? | [.name, (.versionInfo // ""), ((.externalRefs // []) | map(select(.referenceType == "purl" or .referenceType == "cpe23Type") | .referenceLocator) | join(","))] | @tsv]' <SBOM_SPDX> | head -n 60
jq -r '(.matches // [])[] | [.vulnerability.id, .artifact.name, .artifact.version, (.vulnerability.severity // ""), ((.matchDetails // []) | map(.type) | join(","))] | @tsv' <VULN_JSON> | sort -u | head -n 80
```

参数就地说明：`jq -e` 校验 SPDX 版本与包数；`externalRefs[].referenceType` 筛 `purl`/`cpe23Type` 定位标识；`matches[].matchDetails[].type` 输出匹配器类型（如 `cpe-match`/`exact-direct-match`），用于区分精确匹配与 CPE 猜测，字段以本机 Grype/Trivy 输出为准。

```bash
# 3) 离线聚合：版本基线、加密材料与漏洞匹配摘要（合成 JSON 输入）
python3 - <SBOM_JSON> <VULN_JSON> <OUT> <<'PY'
import json, sys
from collections import Counter

sbom_path, vuln_path, out_path = sys.argv[1:4]
sbom = json.load(open(sbom_path, encoding='utf-8'))
vuln = json.load(open(vuln_path, encoding='utf-8'))
comps = sbom.get('components', [])
no_id = [c.get('name', '<UNKNOWN>') for c in comps if not c.get('purl') and not c.get('cpe')]
crypto = [c.get('name', '<UNKNOWN>') for c in comps if c.get('cryptoProperties')]
match_types = Counter()
for m in vuln.get('matches', []):
    for d in m.get('matchDetails', []):
        match_types[str(d.get('type', '<UNKNOWN>'))] += 1
names = Counter(c.get('name', '<UNKNOWN>') for c in comps)
dups = {k: v for k, v in names.items() if v > 1}
summary = {
    'specVersion': sbom.get('specVersion'),
    'component_count': len(comps),
    'components_without_purl_or_cpe': len(no_id),
    'crypto_component_count': len(crypto),
    'duplicate_component_names': dups,
    'vuln_match_count': len(vuln.get('matches', [])),
    'match_detail_types': dict(match_types),
}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(summary, out, ensure_ascii=False, indent=2)
print(json.dumps(summary, ensure_ascii=False))
PY
```

参数就地说明：脚本只读取已生成的 JSON 文件；`components_without_purl_or_cpe` 与 `crypto_component_count` 作为覆盖率指标而非合规结论；`duplicate_component_names` 用于发现同名不同版本组件（需按 `bom-ref`/路径区分）；`match_detail_types` 用于识别 CPE 猜测型匹配占比。

## 预期输出或字段样例

CycloneDX 1.6 合成节选（仅示意字段，非真实固件）：

```json
{
  "bomFormat": "CycloneDX",
  "specVersion": "1.6",
  "metadata": {"component": {"type": "firmware", "name": "<FIRMWARE_NAME>", "version": "<FW_VERSION>"}},
  "components": [
    {"type": "library", "name": "openssl", "version": "3.0.13", "purl": "pkg:generic/openssl@3.0.13", "cryptoProperties": {"assetType": "<ASSET_TYPE>"}},
    {"type": "library", "name": "busybox", "version": "1.36.1", "cpe": "cpe:2.3:a:busybox:busybox:1.36.1:*:*:*:*:*:*:*"}
  ]
}
```

SPDX 2.3 合成节选：

```json
{"spdxVersion": "SPDX-2.3", "packages": [{"name": "openssl", "versionInfo": "3.0.13", "externalRefs": [{"referenceType": "purl", "referenceLocator": "pkg:generic/openssl@3.0.13"}]}]}
```

聚合输出合成样例：

```json
{"specVersion": "1.6", "component_count": 87, "components_without_purl_or_cpe": 31, "crypto_component_count": 6, "duplicate_component_names": {}, "vuln_match_count": 4, "match_detail_types": {"cpe-match": 3, "exact-direct-match": 1}}
```

## 失败或空结果判据

- `jq -e` 非零退出：文件缺失、JSON 损坏、规范版本不符或 `components`/`packages` 为空；先看 stderr 与 `<EMBA_LOG_DIR>` 中的生成日志，不把空数组写成「固件无组件/无加密材料」。
- 固件加密或私有打包导致解包不完整：`components_count` 显著低于包管理清单记录数时，必须把未解出分区标为「覆盖缺口」，不能写「整固件 0 漏洞」。
- `cryptoProperties` 为 0：可能是 CBOM 模块未启用、EMBA 2.x 该版本未输出加密材料字段或输出在独立文件中；先核对 `<EMBA_LOG_DIR>` 与 EMBA 2.x 文档，不直接判定「无加密材料」。EMBA CBOM 输出文件名与字段**写卡时核对**。
- `components_without_purl_or_cpe` 偏高：C/C++ 静态库与厂商自研二进制常缺唯一标识，漏洞匹配易漏报；建立「厂商自研组件清单」并补充编译依赖版本。
- `matches: []`：核对 `<VULN_DB_DATE>` 与扫描器 stderr 日志；离线库过期、CPE/purl 未生成或发行版补丁回合未升版本号都会造成空结果或误报。
- `duplicate_component_names` 非空：同名不同路径/版本组件需按 `bom-ref` 或文件路径区分，避免把不同构建产物合并统计。

## 对应事件与日志字段

| 观测面 | 字段 | 核对用途 |
| --- | --- | --- |
| CycloneDX 1.6 | `bomFormat`、`specVersion`、`serialNumber`、`metadata.timestamp`、`metadata.component`、`components[].bom-ref`/`type`/`name`/`version`/`purl`/`cpe`/`hashes`/`licenses`/`cryptoProperties`、`dependencies` | 组件与加密材料字段完整性、唯一标识覆盖、依赖图与版本基线 |
| SPDX 2.3 | `spdxVersion`、`creationInfo.created`、`packages[].name`/`versionInfo`/`checksums[].checksumValue`/`externalRefs[].referenceType`/`referenceLocator`、`relationships` | 与 CycloneDX 交叉核对版本、校验和与 `purl`/`cpe23Type` 引用 |
| EMBA 2.x 输出 | `<EMBA_LOG_DIR>` 日志与报告目录、SBOM profile `default-sbom.emba`、CBOM/加密材料报告文件与字段（**写卡时核对**）、工具版本与扫描 profile | 核对 EMBA 是否覆盖目标分区、是否启用 SBOM/CBOM 输出，记录版本与完成状态 |
| 漏洞匹配 | `matches[].vulnerability.id`/`severity`/`fix.versions`、`matches[].artifact.name`/`version`、`matches[].matchDetails[].type`/`searchedBy`/`found`、`<VULN_DB_DATE>` | 区分精确匹配与 CPE 猜测，复核发行版 backport 与同名产品误配 |
| 分析主机审计 | Windows Sysmon `1`（`Image`/`CommandLine`/`Hashes`）、`11`（`TargetFilename`）；Linux auditd `EXECVE`/`SYSCALL`/`PATH`；工具运行日志 `<LOG_PATH>` 的 `tool_version`/`artifact_sha256`/`component_count`/`vuln_db_built_at`/`exit_code` | 分析侧取证留痕；事件号写卡时核对 |

## 规则方向与误报对照

- 规则方向：
  1. 字段完整性：`bomFormat`/`specVersion` 与组织要求不符、`components`/`packages` 为空或 `metadata.component` 缺失时判为 SBOM 无效。
  2. 覆盖与基线：包管理清单记录数、ELF 文件数与 SBOM `component_count` 数量级明显不一致；同名组件版本偏离批准基线或出现重复冲突版本。
  3. 加密材料核对：CBOM/加密组件清单中出现已禁用的算法/过短密钥长度或未知证书链；具体判定条件按组织密码策略与 CycloneDX 1.6 `cryptoProperties` 字段映射核对。
  4. 漏洞匹配复核：对 `matchDetails` 为 CPE 猜测型的命中优先人工核对 `vendor`/`product` 与发行版补丁回合；离线库日期超过策略窗口时标记结果过期。
- 误报与调优：
  - CPE 同名误配：开源项目短名撞名会把其他产品漏洞配入；核对 `matchDetails.searchedBy`/`found` 与 NVD CPE configurations 后记例外，不直接改 SBOM 掩盖。
  - 发行版 backport：Debian/OpenWrt 常把安全补丁回合到旧上游版本号，纯版本区间比较会误报；按发行版安全跟踪器或补丁特征复核。
  - 漏报：静态链接 Go/Rust、私有 SDK、`.ko` 内核模块与加密固件分区常无元数据，需在报告中显式列出覆盖缺口。
  - 本卡**未运行 EMBA/Syft/Grype/Trivy、未核对真实固件 SBOM/CBOM 输出**；上线前需在授权固件样本上验证字段路径并核对 ATT&CK technique ID（写卡时核对）。

## 来源与许可

- 来源：CycloneDX 1.6 JSON Schema（<https://cyclonedx.org/specification/overview/>，OWASP/ CycloneDX 许可条款）、SPDX 2.3 规范（<https://spdx.dev/specifications/>，Linux Foundation 条款）；EMBA v2.0.5（<https://github.com/e-m-b-a/emba>，GPL-3.0，库内 [README.upstream.md](../固件分析/上游原文/emba/README.upstream.md) 与 [LICENSE](../固件分析/上游原文/emba/LICENSE)，取得 2026-12-24）；Syft/Grype（Apache-2.0）与库内 [固件成分与 SBOM 核对](../../../固件检查卡/成分清单.md)（文档核对）。
- 许可：上游规范与源码按其各自许可独立归档，不并入自写内容；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于授权固件的离线静态成分/加密材料核对与合规自查，不构成产品合规认证；EMBA 2.x CBOM 具体输出路径与字段须按本机版本核对。

## 证据状态

证据状态：文档核对。字段口径对照 CycloneDX 1.6/SPDX 2.3 规范与库内 EMBA 2.0.5 README、既有 SBOM 核对卡整理；未运行 EMBA/Syft/Grype/Trivy，未核对真实固件 SBOM/CBOM 或真实 CVE 命中。
