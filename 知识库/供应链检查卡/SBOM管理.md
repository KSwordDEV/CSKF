# SBOM 与漏洞管理检查（B-SUP-05）

核对制品 SBOM 的生成覆盖、格式与字段完整性、与构件 digest 的绑定、两次构建间组件变化、基于 SBOM 的漏洞扫描结果以及例外/处置记录。只读取与分析 SBOM、扫描结果与例外清单，不修改构建流程、不上传证明、不安装依赖。

适用系统与版本：Syft 1.x（CycloneDX JSON/SPDX JSON）、Trivy 0.50+、Grype 0.80+、`jq` 1.6+、Python 3.11+（`tomllib`/标准库）、cosign 2.x/3.x（SBOM 证明验证） ｜ 权限与前提：可读取授权制品/镜像 SBOM 文件、SBOM 证明公钥与扫描结果、例外记录；镜像扫描需能只读拉取目标 digest；漏洞库更新仅在授权网络进行 ｜ 完整命令：`syft`、`jq`、`trivy sbom`、`grype sbom:`、`comm`、`python3`（CSV 例外检查）、`cosign verify-attestation --type cyclonedx` ｜ 预期输出或字段样例：`bomFormat=CycloneDX`、`specVersion`、`metadata.component`、`components[].purl`、`spdxVersion`、`packages[].externalRefs`、`comm` 新增/移除组件、`VulnerabilityID/Severity/FixedVersion`、例外行缺失/过期输出 ｜ 失败或空结果判据：SBOM 为空或组件数为 0、格式/schema 不符、SBOM 未绑定制品 digest、扫描数据库过旧/离线失败、例外记录缺负责人/依据/到期日、SBOM 未签名或证明无法验证 ｜ 对应事件与日志字段：CI SBOM 任务日志（工具版本、制品 digest、组件数、退出码）、SBOM 证明验证/仓库访问日志、漏洞扫描结果 `Target/PkgName/InstalledVersion/VulnerabilityID/severity/fix`、Dependabot/告警系统与例外台账审计 ｜ 来源与许可：NTIA/CISA SBOM 最小要素、CycloneDX 与 SPDX 规范、Syft/Trivy/Grype/OpenSSF/OSV 文档、GitHub Dependabot 告警 API 文档（2026-12-24 文档核对）＋项目补写 MIT ｜ 证据状态：文档核对

相关卡：[SBOM 生成](../供应链/操作命令卡/SBOM生成.md)、[漏洞扫描](../供应链/操作命令卡/漏洞扫描.md)、[软件物料清单](../供应链/软件物料清单/README.md)、[比较两次构建 SBOM 的组件版本变化](../供应链/软件物料清单/比较两次构建%20SBOM%20的组件版本变化.md)、[从 CycloneDX 1.6 JSON 提取嵌套组件清单](../供应链/软件物料清单/从%20CycloneDX%201.6%20JSON%20提取嵌套组件清单.md)、[制品与构建来源核对](构建来源.md)。

## 适用系统与版本

- SBOM 标准：CycloneDX 1.4/1.5/1.6 JSON 与 SPDX 2.3 JSON 是常见交换格式；CycloneDX 用 `components`（可嵌套 `components`）表示组件，SPDX 用 `packages`；不同下游扫描器对嵌套组件、许可证、哈希字段的支持不同，交付前按消费方要求选版本。
- Syft 1.x 的 `-o` 格式名（`cyclonedx-json`、`spdx-json`、`json`）与输出结构随版本变化；Trivy 的 `sbom` 子命令支持 CycloneDX/SPDX 输入但字段映射会丢失部分元数据，结论以实际扫描输出与 `--version` 为准；Grype 的 `sbom:<FILE>` 语法与 `-o json` 输出字段（`matches[].artifact`/`vulnerability`）随版本变化。
- 漏洞数据库离线/在线更新、许可证扫描、VEX 支持随工具版本差异较大；本卡不依赖某个扫描器的在线服务可用性，无法更新数据库时记录数据库版本日期与覆盖缺口。
- SBOM 证明类型：cosign 的 `--type cyclonedx`、`--type spdx` 或自定义 attestation 对应不同 predicate；验证通过只说明“该 SBOM 被某身份签名”，不证明 SBOM 内容完整。

## 权限与前提

- 占位符：`<IMAGE>`、`<REGISTRY>`、`<DIGEST>`、`<ARTIFACT_FILE>`、`<SOURCE_DIR>`、`<SBOM_CDX>`、`<SBOM_SPDX>`、`<SBOM_CDX_NEW>`、`<SBOM_CDX_OLD>`、`<COMPONENTS_OLD>`、`<COMPONENTS_NEW>`、`<TRIVY_JSON>`、`<GRYPE_JSON>`、`<EXCEPTIONS_CSV>`、`<COSIGN_PUBKEY>`、`<VEX_FILE>`、`<LOG_PATH>`、`<EVENT_ID>`。
- 扫描只针对授权镜像/制品/目录；`syft <REGISTRY>/<IMAGE>@sha256:<DIGEST>` 需要只读拉取权限；若环境不能访问 registry，先用已授权的方式导出 `docker save` 制品的 tar 到隔离目录，再用 `syft docker-archive:<TAR>`。
- 不把扫描结果、SBOM 或例外台账中的内部主机名、私有仓库地址、未公开漏洞状态写入公开文档；证据保存在受控工作目录。

## 完整命令

生成与校验 SBOM（输入优先用 digest 固定）：

```bash
# 工具版本留档
syft version
trivy --version
grype version

# 为镜像/源码/制品生成 SBOM（每条选择一种输入与输出）
syft <REGISTRY>/<IMAGE>@sha256:<DIGEST> -o cyclonedx-json=<SBOM_CDX>
syft dir:<SOURCE_DIR> -o spdx-json=<SBOM_SPDX>
syft <ARTIFACT_FILE> -o cyclonedx-json=<SBOM_CDX>
# 无 registry 访问时对已导出的 tar 扫描
syft docker-archive:<IMAGE_TAR> -o cyclonedx-json=<SBOM_CDX>

# CycloneDX 结构与最小字段校验（空 components 直接失败）
jq -e '.bomFormat == "CycloneDX" and (.specVersion | test("^1\\.[4-6]$")) and (.components | length > 0)' <SBOM_CDX>
jq -r '[.metadata.timestamp, .metadata.component.name, .metadata.component.version, (.metadata.component.hashes[0].content // ""), (.components | length)] | @tsv' <SBOM_CDX>
jq -r '.components[] | select((.name == null) or (.version == null) or (.purl == null)) | [.name, .version, .purl] | @tsv' <SBOM_CDX> | head -n 40

# SPDX 关键字段
jq -r '[.spdxVersion, .creationInfo.created, .documentNamespace, (.packages | length)] | @tsv' <SBOM_SPDX>
jq -r '.packages[] | [.name, (.versionInfo // ""), ((.externalRefs // [])[]? | select(.referenceType == "purl") | .referenceLocator) // ""] | @tsv' <SBOM_SPDX> | head -n 40
```

组件提取与两次构建差异（嵌套组件递归提取的细节见已有清单卡）：

```bash
# 统一为 name@version 排序清单（嵌套 components 也纳入）
jq -r '.. | objects | select((.type == "library") and (.name != null)) | "\(.name)@\(.version // "unknown")"' <SBOM_CDX_OLD> | sort -u > <COMPONENTS_OLD>
jq -r '.. | objects | select((.type == "library") and (.name != null)) | "\(.name)@\(.version // "unknown")"' <SBOM_CDX_NEW> | sort -u > <COMPONENTS_NEW>

# 新增 / 移除 / 版本变化（两侧非空才有效）
wc -l <COMPONENTS_OLD> <COMPONENTS_NEW>
comm -13 <COMPONENTS_OLD> <COMPONENTS_NEW> > <ADDED_COMPONENTS>
comm -23 <COMPONENTS_OLD> <COMPONENTS_NEW> > <REMOVED_COMPONENTS>
cat <ADDED_COMPONENTS> <REMOVED_COMPONENTS>
```

SBOM 驱动的漏洞扫描与最小化结果汇总：

```bash
# 从 SBOM 扫描高危漏洞（JSON 留档；在线更新数据库仅在授权网络）
trivy sbom --severity HIGH,CRITICAL --format json <SBOM_CDX> > <TRIVY_JSON>
grype sbom:<SBOM_CDX> -o json > <GRYPE_JSON>

# 人读摘要
trivy sbom --severity HIGH,CRITICAL <SBOM_CDX>
grype sbom:<SBOM_CDX> --only-fixed

# Trivy JSON 最小化摘要：目标、包、版本、漏洞 ID、严重度、修复版本
jq -r '.Results[]? | .Target as $t | (.Vulnerabilities // [])[]? | [$t, .PkgName, .InstalledVersion, .VulnerabilityID, .Severity, (.FixedVersion // "")] | @tsv' <TRIVY_JSON> | sort -u | head -n 80

# Grype JSON 最小化摘要
jq -r '(.matches // [])[] | [.artifact.name, .artifact.version, .vulnerability.id, .vulnerability.severity, ((.vulnerability.fix.versions // []) | join(","))] | @tsv' <GRYPE_JSON> | sort -u | head -n 80

# 若使用 VEX 降级/豁免，记录 VEX 文档同日期的解析结果（工具支持与参数以 --help 为准）
trivy sbom --vex <VEX_FILE> --severity HIGH,CRITICAL <SBOM_CDX> 2>&1 | head -n 80
```

例外记录完整性与 SBOM 证明核对：

```bash
# 例外/处置记录：CSV 列头应为 component,version,vulnerability,status,justification,owner,expires,evidence
python3 - <<'PY'
import csv, datetime
today = datetime.date.today().isoformat()
cols = ('component', 'version', 'vulnerability', 'status', 'justification', 'owner', 'expires', 'evidence')
with open('<EXCEPTIONS_CSV>', encoding='utf-8', newline='') as f:
    for i, row in enumerate(csv.DictReader(f), start=2):
        missing = [c for c in cols if not (row.get(c) or '').strip()]
        expired = bool(row.get('expires')) and row['expires'] < today
        if missing or expired:
            print(f'line={i} vuln={row.get("vulnerability")} package={row.get("component")} missing={missing} expired={expired}')
PY

# SBOM 若以证明形式发布：验证签名身份后再读取内容（类型名按 cosign 版本核对）
cosign verify-attestation --type cyclonedx --key <COSIGN_PUBKEY> <REGISTRY>/<IMAGE>@sha256:<DIGEST>

# 本地文件哈希留档，避免后续内容被替换
sha256sum <SBOM_CDX> <SBOM_SPDX> <TRIVY_JSON> <GRYPE_JSON>
```

`jq -e` 失败即命令返回非零，适合做门禁；CycloneDX 顶层 `components` 不计嵌套组件时，用递归 `..` 提取并人工去重；Trivy 的 `Vulnerabilities` 为空数组可能是无已知漏洞、数据库过旧或语言包未识别，必须结合扫描日志/库版本判断；Grype 的 `fix.versions` 为空表示暂无修复版本，不等于“已修复”；例外脚本只检查必填列与到期，审批准确性仍需人工核对。

## 预期输出或字段样例

```json
// CycloneDX 1.6（节选，合成）
{
  "bomFormat": "CycloneDX",
  "specVersion": "1.6",
  "metadata": {
    "timestamp": "<TIMESTAMP>",
    "component": {"type": "container", "name": "<IMAGE>", "version": "<VERSION>",
      "hashes": [{"alg": "SHA-256", "content": "<DIGEST>"}]}
  },
  "components": [
    {"type": "library", "name": "<LIB_A>", "version": "<VERSION>",
     "purl": "pkg:pypi/<LIB_A>@<VERSION>",
     "licenses": [{"license": {"id": "MIT"}}],
     "hashes": [{"alg": "SHA-256", "content": "<HASH>"}]}
  ]
}
```

```text
# SPDX 2.3（节选，合成）
SPDX-2.3	<TIMESTAMP>	https://spdx.org/spdxdocs/<DOC_ID>	<N>
<PKG_A>	<VERSION>	pkg:pypi/<PKG_A>@<VERSION>

# 组件差异
<NEW_PACKAGE>@<VERSION>        # comm -13 新增
<REMOVED_PACKAGE>@<VERSION>    # comm -23 移除

# Trivy 摘要
<IMAGE> (debian 12.x)	<PKG_NAME>	<VERSION>	CVE-<YEAR>-<NNNN>	HIGH	<FIXED_VERSION>

# 例外检查输出（合成）
line=5 vuln=CVE-<YEAR>-<NNNN> package=<PKG_NAME> missing=['owner', 'evidence'] expired=False
line=9 vuln=CVE-<YEAR>-<MMMM> package=<PKG_B> missing=[] expired=True
```

判读基线：每个发布制品/镜像应在构建时生成 SBOM，并与制品 digest 或提交明确绑定（`metadata.component.hashes`、证明 subject digest、构建运行号）；SBOM 至少覆盖直接与传递依赖，字段含名称、版本、唯一标识（purl/cpe）、许可证与哈希（可得时），组件数量与包管理器/镜像实际清单交叉核对；SBOM 应随制品归档并通过签名证明保护，验证身份与制品发布身份一致（见 [构建来源](构建来源.md)）；两次构建的组件差异应可解释，新增组件回查 lockfile/依赖来源，移除安全组件需确认非误删。漏洞管理方面：只把可修复且受影响的 Critical/High 列为限期修复对象，结合可达性/暴露面与修复版本；每条例外/延期须有组件、版本、漏洞 ID、理由（如 VEX `not_affected` 及理由、不可达、缓解控制）、负责人、到期日与证据链接，到期自动失效并复评；扫描器数据库需记录更新版本/时间，离线环境接受数据库日期但不得把过旧库结果当最新状态；修复验证应重新生成 SBOM 并复扫，不能手改 SBOM 逃避结果。风险信号：SBOM 缺失/空、组件版本与制品不一致、SBOM 未签名、长时间逾期例外、无修复版本的漏洞无缓解控制、扫描器错误被当“无漏洞”。

## 失败或空结果判据

- `syft` 报错 `no such image`/拉取失败：镜像未授权、digest 写错或网络不通；使用导出的 tar 或授权拉取后重试，不改为扫描 `:latest` 标签代替；记录 digest 与失败原因。
- `jq -e` 校验失败：`bomFormat`/`specVersion` 不符或 `components` 为空；检查是否生成了 SPDX 文件、Syft 输出格式名是否写错、扫描对象是否无包管理元数据（如 scratch/distroless 镜像仍应有二进制/OS 包或需说明覆盖缺口）。
- `components` 为空/极少：扫描方式不覆盖语言包（需对应生态支持/cataloger）、镜像为静态二进制或目录选错；用 `syft <TARGET> -o json | jq '.artifacts|length'` 对照，并用其他工具/包清单交叉验证，空 SBOM 不得作为合规交付。
- `comm` 输出为空：两份清单相同，或文件为空/未排序（`comm` 要求排序）；先 `wc -l` 与 `head` 检查输入，确认两次构建均成功生成 SBOM 后再解释为空。
- `trivy sbom` 报数据库/下载错误：离线环境未预置 DB、仓库网络受限或权限失败；记录错误与尝试时间，改用已有本地 DB 缓存（记录日期）或其他已授权扫描器；不得将失败输出当成“0 漏洞”。
- 扫描结果出现大量 `UNKNOWN`/空 `FixedVersion`：漏洞库覆盖/语言解析限制或无修复版本；按包、来源和库版本复核，并记录为待评估风险；`--only-fixed` 视图会隐藏无修复项，必须同时保留全量 JSON。
- Trivy 与 Grype 结果有明显差异：数据库来源、严重度映射、匹配范围（OS vs 语言包）不同；按漏洞 ID+包去重合并，记录两工具版本与数据库时间，不挑选对结论有利的一份。
- `trivy sbom --vex` 参数不支持/报错：VEX 支持随 Trivy 版本与 VEX 来源（本地/仓库）变化；按 `--help` 与官方文档调整，无法解析时在报告中保留原漏洞状态并说明 VEX 未应用。
- 例外 CSV 脚本报错（文件不存在、缺列）：模板不完整或路径错误；按组织流程补齐列与审批证据后再运行；脚本输出不是完整合规证明，仍需人工抽取审批人与到期记录。
- `cosign verify-attestation` 无匹配证明/身份错误：SBOM 未作为证明发布、类型名/公钥不对或签名者身份不符；核对 `cosign tree`、发布流程与公钥来源，本地文件哈希只能证明当前副本一致，不能证明来源。

## 对应事件与日志字段

- CI SBOM/扫描任务日志 `<LOG_PATH>`：字段 `job`、`step`、`timestamp`、`tool`、`tool_version`、`artifact_digest`、`component_count`、`db_version`/`db_updated_at`、`exit_code`；异常信号：SBOM 步骤被跳过/失败后仍发布、组件数骤降、扫描数据库长期未更新、门禁退出码被 `|| true` 吞掉、SBOM 与制品 digest 不对应。
- SBOM 与证明存储/仓库访问日志：`timestamp`、`actor`、`action`（push/pull/attach attestation）、`repo`、`artifact_digest`、`signature_verified`、`subject`、`issuer`；用于确认证明由发布流水线身份附加且之后未被替换；无数字事件 ID，`<EVENT_ID>` 不适用，写卡时核对平台字段。
- 漏洞与告警系统：Trivy/Grype JSON 字段 `Target`、`PkgName`、`InstalledVersion`、`VulnerabilityID`、`Severity`、`FixedVersion`、`Status`、`Title`；GitHub Dependabot alerts API 字段 `number`、`state`、`dependency.package.name`、`dependency.package.ecosystem`、`dependency.manifest_path`、`security_advisory.ghsa_id`、`security_advisory.cve_id`、`security_advisory.severity`、`fixed_at`、`dismissed_at`、`dismissed_reason`、`created_at`（`gh api repos/<OWNER>/<REPO>/dependabot/alerts --paginate`）；例外台账审计字段：修改人、时间、字段变更（到期日/理由/状态）、审批记录。
- 主机/准入侧：镜像部署时的 SBOM/证明校验日志（`softwarebillofmaterials`/attestation verification 字段 `image`、`digest`、`sbom_verified`、`policy_result`，具体字段按准入控制器文档核对）；发现部署 digest 无对应 SBOM 或验证结果为失败时告警；`<LOG_PATH>` 占位，写卡时核对。

## 来源与许可

来源：项目补写，基于 NTIA "Minimum Elements for a Software Bill of Materials" 与 CISA SBOM 指南、CycloneDX 规范与 SPDX 2.3 规范、Syft 文档（输出格式与 cataloger）、Trivy 文档（`sbom` 子命令、VEX 支持）、Grype 文档、GitHub Dependabot alerts API 文档、OpenSSF/OSV 文档；工具版本以目标环境为准（Syft 1.x、Trivy 0.50+、Grype 0.80+、cosign 2.x/3.x）；取得时间 2026-12-24；许可：项目原创补写 MIT，工具与上游文档按原许可；适用条件：仅在授权制品、隔离分析目录与受控扫描数据库下检查，未验证具体镜像生态、私有 registry 的 SBOM 存储方式与组织漏洞 SLA/VEX 流程。

## 证据状态

证据状态：文档核对
