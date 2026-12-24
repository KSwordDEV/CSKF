# IaC 扫描结果复核

适用系统与版本：Checkov 3.x、Trivy 0.50+（`trivy config` 接替 tfsec 的主要能力）、tfsec 1.28.x（旧版，已并入 Trivy；命令以目标版本 `--help` 为准）；Terraform/OpenTofu 1.5+ 与 Terragrunt 目录；`jq` 1.6+ ｜ 权限与前提：对 IaC 仓库有只读权限，扫描在隔离/CI 只读节点执行；需本地规则库或已配置的离线策略缓存；只读扫描，不执行 `apply`、不改云资源、不自动应用修复、不上传代码或报告到第三方服务 ｜ 完整命令：见下节，覆盖工具版本与规则基线固定、Checkov/tfsec/Trivy 扫描与 JSON 摘要、误报/例外定位、修复前后复扫对比、CI 门禁与规则基线配置 ｜ 预期输出或字段样例：`failed_checks`/`results[]`/`Misconfigurations[]` 的规则 ID、资源地址、文件与行号、severity、退出码；例外登记表字段 ｜ 失败或空结果判据：`Checked: 0`/空 `results` 可能为路径/框架/格式错误而非无问题；`--soft-fail` 与过宽 `--skip-check` 会掩盖失败；规则库未更新导致漏报；权限/网络错误使扫描未执行 ｜ 对应事件与日志字段：CI 扫描日志 `<LOG_PATH>`（工具版本、命令、退出码、报告哈希）、Git 提交与 PR 记录、修复 apply 后的 CloudTrail 变更事件（`eventName`、`userIdentity.arn`、`requestParameters`、`eventID`）；数值 `<EVENT_ID>` 不适用 ｜ 来源与许可：Checkov 文档（bridgecrewio/checkov）、Trivy 文档（aquasecurity/trivy）、tfsec 文档/仓库（aquasecurity/tfsec）、Terraform/OpenTofu 文档；版本写卡时核对；取得 2026-12-24；库内自写 MIT；仅用于授权仓库只读扫描与复核 ｜ 证据状态：文档核对

## 适用系统与版本

- Checkov 3.x 支持 Terraform/Terragrunt/CloudFormation/Kubernetes/Helm 等框架；本卡聚焦 `--framework terraform`。Checkov 规则 ID（如 `CKV_AWS_18`、`CKV_AWS_19`）与检查定义随版本更新，跨版本比较前需固定版本。
- tfsec 已归档并入 Trivy；新环境优先用 `trivy config`，存量流水线若仍用 tfsec 需固定 1.28.x 并记录弃用状态。tfsec 的 `AVD-AWS-*` 规则 ID 与 Trivy 配置扫描输出存在映射关系，报告对比时不要混用两套 ID 而不做映射。
- 扫描结论依赖规则库与策略缓存版本；离线环境需预置 Checkov 规则集/Trivy 策略与漏洞库（仅配置扫描可 `--skip-db-update` 或离线 cache，实际参数以版本 `--help` 为准），并在 CI 日志记录版本与规则库时间。
- 修复验证在隔离分支/工作副本修改 IaC 并复扫；是否 `plan/apply` 由发布流程另行授权，本卡不执行云端变更。

## 权限与前提

- 本地/CI 只读权限即可读取 `<TF_DIR>`、模块缓存与锁文件；无需云写权限。扫描会读取变量文件与可能含敏感值的 `*.tfvars`/state 引用，报告文件可能包含资源属性/代码片段，按内部资料保护，不提交公开仓库或发送到外部服务。
- 禁止：`--soft-fail` 作为常规门禁（除非明确记录为观察模式）；全局跳过整类规则（如 `--skip-check '*'`、只保留 `PASSED`）；无理由 `--skip-path` 排除关键目录；自动 `terraform apply` 修复；把扫描报告/例外理由写入含真实密钥或内网地址的公开工单。
- 占位符：`<TF_DIR>`、`<CHECKOV_JSON>`、`<TFSEC_JSON>`、`<TRIVY_JSON>`、`<CHECKOV_BASELINE>`、`<IGNORE_FILE>`、`<RULE_ID>`、`<RESOURCE_ADDR>`、`<RULE_PATH>`、`<LOG_PATH>`、`<EVENT_ID>`、`<REPO_DIR>`、`<OWNER>`、`<TICKET>`、`<EXPIRY>`。
- 例外必须可审计：规则 ID + 资源地址 + 文件/行号 + 判定（真阳性/误报/接受风险）+ 理由与补偿控制 + 负责人 + 到期日 + 关联工单，逐条登记并在复扫时检查是否仍存在。

## 完整命令

```bash
# 0) 固定并记录工具/规则版本（CI 日志写入 <LOG_PATH>）
checkov --version 2>/dev/null; tfsec --version 2>/dev/null; trivy --version 2>/dev/null
git -C <REPO_DIR> rev-parse --short HEAD
jq --version

# 1) Checkov：Terraform 计划/目录扫描（输出 JSON；--exit-code 由 CI 门禁控制）
checkov -d <TF_DIR> --framework terraform --output json --output-file <CHECKOV_JSON> --compact 2>/dev/null || true
checkov -d <TF_DIR> --framework terraform --output json --output-file <CHECKOV_JSON> 2>/dev/null || true
# 仅指定检查/跳过示例（规则 ID 以目标版本 --list 核对；例外需登记）
checkov -d <TF_DIR> --framework terraform --check CKV_AWS_18,CKV_AWS_19 --output json --output-file <CHECKOV_JSON> 2>/dev/null || true
# 读取配置基线文件（.checkov.yaml 通常包含 framework/skip-check/skip-path/soft-fail 等键，按 --help 核对）
checkov -d <TF_DIR> --config-file <RULE_PATH> --output json --output-file <CHECKOV_JSON> 2>/dev/null || true
# 摘要：兼容单框架对象/多框架数组两种输出结构（字段随版本）
jq -r 'if type=="array" then .[] else . end | (.results.failed_checks // [])[] | [.check_id,.check_type,.resource,(.file_path//"-"),((.file_line_range//[])|map(tostring)|join("-")),(.severity//"-"),(.guideline//"-")] | @tsv' <CHECKOV_JSON> 2>/dev/null | head -100
jq -r 'if type=="array" then .[] else . end | "\((.results.failed_checks//[])|length)\tfailed"' <CHECKOV_JSON> 2>/dev/null

# 2) tfsec（旧版）：目录扫描与 JSON 摘要
tfsec <TF_DIR> --format json --out <TFSEC_JSON> 2>/dev/null || true
tfsec <TF_DIR> --format json --out <TFSEC_JSON> --minimum-severity HIGH 2>/dev/null || true
jq -r '.results[]? | [.rule_id,.long_id,.severity,.resource,(.location.filename//"-"),((.location.start_line//0)|tostring),.status] | @tsv' <TFSEC_JSON> 2>/dev/null | head -100
jq -r '.results[]? | .severity' <TFSEC_JSON> 2>/dev/null | sort | uniq -c
# tfsec 内联忽略/忽略文件需逐条带理由与期限；示例仅说明格式：
#   # tfsec:ignore:AVD-AWS-0086:exp:2026-06-30 例外工单 <TICKET>
#   tfsec <TF_DIR> --format json --out <TFSEC_JSON> --ignore-file <IGNORE_FILE> 2>/dev/null || true

# 3) Trivy config（推荐替代）：配置扫描与严重级别过滤
trivy config --format json --output <TRIVY_JSON> <TF_DIR> 2>/dev/null || true
trivy config --severity HIGH,CRITICAL --exit-code 1 --format json --output <TRIVY_JSON> <TF_DIR> 2>/dev/null || true
jq -r '.Results[]? | .Target as $t | (.Misconfigurations // [])[] | [$t,.ID,(.AVDID//"-"),.Severity,.Title,(.CauseMetadata.Resource//"-"),((.CauseMetadata.StartLine//0)|tostring),.Status] | @tsv' <TRIVY_JSON> 2>/dev/null | head -100

# 4) 例外/基线复核：被抑制项、规则覆盖与文件定位
jq -r 'if type=="array" then .[] else . end | (.results.skipped_checks // [])[]? | [.check_id,.resource,(.file_path//"-"),(.file_line_range//[]|map(tostring)|join("-"))] | @tsv' <CHECKOV_JSON> 2>/dev/null | head -60
grep -RnE 'tfsec:ignore|checkov:skip|trivy:ignore|#checkov:skip|nosemgrep' <TF_DIR> 2>/dev/null | head -80
grep -nE 'skip-check|skip-path|soft-fail|ignore|baseline' <RULE_PATH> 2>/dev/null | head -60
# 单条 finding 的代码上下文（用 file_path + 行号；不打印变量文件中的敏感值）
nl -ba <TF_DIR>/<RELATIVE_FILE> 2>/dev/null | sed -n '<START_LINE>,<END_LINE>p'

# 5) 修复验证：修改后在同一版本/规则库下复扫并比较规则计数
jq -r 'if type=="array" then .[] else . end | (.results.failed_checks // [])[] | [.check_id,.resource] | @tsv' <CHECKOV_JSON> 2>/dev/null | sort > <BEFORE_TSV>
# （在隔离工作副本完成修复并复核 plan 后重新生成 <CHECKOV_JSON>）
jq -r 'if type=="array" then .[] else . end | (.results.failed_checks // [])[] | [.check_id,.resource] | @tsv' <CHECKOV_JSON> 2>/dev/null | sort > <AFTER_TSV>
comm -23 <BEFORE_TSV> <AFTER_TSV> | head -40   # 已消除
comm -13 <BEFORE_TSV> <AFTER_TSV> | head -40   # 新增/残留
```

参数简述：`-d`/目录参数指定扫描根；`--framework terraform` 限定 IaC 类型；`--output json --output-file` 保存结构化结果；`--exit-code`（trivy）控制存在 finding 时退出码，CI 门禁中按严重级别启用；`--minimum-severity` 只显示阈值以上但不会修复；`--skip-check`/`--ignore-file`/内联注释用于登记后的例外，必须可追溯到工单与到期日。

## 预期输出或字段样例

- Checkov JSON finding（合成）：`{"check_id":"CKV_AWS_18","check_type":"terraform","resource":"aws_s3_bucket.logs","file_path":"/main.tf","file_line_range":[12,20],"severity":"MEDIUM","guideline":"https://docs.prismacloud.io/..."}`；摘要行 `CKV_AWS_18	terraform	aws_s3_bucket.logs	/main.tf	12-20	MEDIUM	-`。
- tfsec JSON finding（合成，AVD 编号随规则库核对）：`{"rule_id":"AVD-AWS-0086","long_id":"aws-s3-enable-bucket-logging","severity":"HIGH","resource":"aws_s3_bucket.logs","location":{"filename":"main.tf","start_line":12,"end_line":20},"status":"failed"}`。
- Trivy config finding（合成）：`{"ID":"AVD-AWS-0086","AVDID":"AVD-AWS-0086","Severity":"HIGH","Title":"S3 bucket should have access logging enabled","CauseMetadata":{"Resource":"aws_s3_bucket.logs","StartLine":12},"Status":"FAIL"}`；`Status` 字段与同目录结果结构按 Trivy 版本核对。
- 计数摘要（合成）：`3	failed` 或 `4 HIGH`；修复前后 `comm` 输出显示消除 2 条、新增 0 条即为可追溯的修复验证证据；若新增条目涉及其他资源/规则，需确认是修复引入还是扫描范围/版本变化。
- 例外登记表（建议模板，写入授权工单或内部文档，不在公开卡填真实值）：

| 规则 ID | 资源/文件行 | 判定 | 理由与补偿控制 | 负责人 | 工单 | 到期 | 复核结果 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `<RULE_ID>` | `<RESOURCE_ADDR>` `<RELATIVE_FILE>:<LINE>` | 真阳性/误报/接受风险 | 具体机制、现有控制、为何不修 | `<OWNER>` | `<TICKET>` | `<EXPIRY>` | 仍适用/已消除 |
| CKV_AWS_18 | aws_s3_bucket.logs main.tf:12 | 真阳性 | 日志桶暂未开启访问日志，已有 CloudTrail 覆盖，计划内修复 | `<OWNER>` | `<TICKET>` | `<EXPIRY>` | 待复扫 |

- 规则基线配置（`.checkov.yaml` 示例，占位值）：`framework: [terraform]`、`skip-check: [CKV_AWS_18]`、`skip-path: [test/fixtures]`、`soft-fail: false`（键名以当前 Checkov 文档/`--help` 为准）；基线必须放仓库内评审，不允许流水线临时参数覆盖且无记录。
- 判读：高风险规则（公共访问、未加密、通配 IAM、权限放开）优先复核真伪；同一资源上多个相关规则需合并判断；自动修复建议（Checkov `fixed_definition`/Trivy Resolution）须人工复核，不直接套用。误报常见于：变量/模块默认值无法静态求值、条件创建资源（`count`/`for_each`）、外部模块/远程 state 不可读、策略由运行时动态拼接、Trivy/Checkov 规则库更新导致的语义变化。

## 失败或空结果判据

- `checkov: command not found`/`tfsec: command not found`/`trivy: command not found`：工具未安装或 PATH 错误；核对 CI 镜像与版本固定，不把“未扫描”记为通过。
- Checkov 输出 `Checked: 0`/JSON 中 `failed_checks` 与 `passed_checks` 均为空：路径错误（`<TF_DIR>` 不含 `.tf`）、框架参数不匹配、输出结构为多框架数组而 `jq` 假设单对象、或报告写入失败；先检查原始 JSON 顶层结构与 `summary`。
- `--output-file` 未生成或为空：`--compact` 与 `--output-file`/日志参数组合不兼容或权限不足；查看 stderr，退出码非 0 时不得忽略（示例中的 `|| true` 仅用于保留输出，CI 门禁需另取真实退出码）。
- Trivy 报数据库/策略下载失败（离线环境）：需预置策略缓存或使用离线模式（参数按版本核对）；扫描未完成不能判定无配置风险。
- 扫描结果突然增多/减少：工具/规则库版本变化、模块缓存/变量文件缺失、`.checkov.yaml`/忽略文件改动；用 `checkov --version`、`trivy --version` 与 Git diff 对齐，固定版本后复核。
- `jq` 报 `Cannot iterate over null`：JSON 结构（单对象 vs 数组、字段名如 `failed_checks`/`results`/`Misconfigurations`）与表达式不匹配；先 `jq 'keys'`/`jq 'type'` 查看。
- 忽略项无输出：可能使用了 `--skip-check` 而非产生 `skipped_checks` 列表，或工具版本不输出 skipped 明细；直接检查配置/内联注释与报告 summary，不能假设例外已生效。
- 修复后 finding 未消失：修改未命中实际资源地址/模块实例、变量默认值未生效、规则针对其他资源（如独立 `aws_s3_bucket_logging` 资源）、或扫描缓存未刷新；用文件/行号重新定位并重新生成报告，不通过跳过规则关闭告警。
- 出现新 finding：修复引入新配置或扫描范围扩大；逐条分类真阳性/误报，登记后复扫，不直接回退或忽略。
- 本卡未实际运行扫描器；JSON 字段名、配置键与忽略语法随工具版本变化，以目标版本 `--help`/文档与实测输出为准。

## 对应事件与日志字段

- CI/扫描日志 `<LOG_PATH>`：执行时间、工具名与版本（`checkov --version`、`tfsec --version`、`trivy --version`）、规则库/策略缓存版本或时间、扫描目录、命令参数、退出码、报告文件哈希（`sha256sum <CHECKOV_JSON>`）、Git commit/PR/流水线 ID、执行者；失败时保存 stderr。数值 `<EVENT_ID>` 不适用于扫描器 JSON，报告唯一标识用工具输出的 check_id/rule_id + resource + file_path/line 组合，或以报告哈希关联。
- 修复变更证据：隔离分支提交 `git show --stat <COMMIT>` 与报告对比（`comm` 输出）；若后续经授权在云上执行 apply，对应 CloudTrail 变更事件包含 `eventName`（如 `PutBucketLogging`、`PutBucketEncryption`、`PutBucketVersioning`、`PutBucketPublicAccessBlock`、`UpdateAssumeRolePolicy`）、`eventSource`、`eventTime`、`userIdentity.arn`、`requestParameters`、`responseElements`、`sourceIPAddress`、`errorCode`、`eventID`（UUID，非数值 `<EVENT_ID>`），需与 Terraform 计划/运行日志时间线关联；GCP 对应 `storage.buckets.patch`/`setIamPolicy` 等 Cloud Audit `protoPayload.methodName`。
- 例外与基线审计字段：规则 ID（`CKV_*`/`AVD-*`/Trivy ID）、资源地址、文件与行号、severity、判定类别、补偿控制、负责人、到期日（`<EXPIRY>`）、工单号；每次复扫记录例外是否仍命中、是否到期，到期未续期应重新失败。
- 规则基线变更日志：`.checkov.yaml`、`.trivyignore`、tfsec ignore 文件、内联 `# checkov:skip` / `# tfsec:ignore` 的提交者与 PR 审核记录；规则库/策略缓存升级记录与升级前后 finding 差异。
- 盲区：扫描规则只覆盖已知静态模式，不能覆盖运行时配置漂移、动态生成的策略、外部模块内部实现与运行时权限；需结合 [IaC漂移与状态.md](IaC漂移与状态.md)、云上配置检查与日志审计交叉验证。

## 来源与许可

- 来源：Checkov 文档与仓库（https://www.checkov.io/、https://github.com/bridgecrewio/checkov）；Trivy 文档与仓库（https://trivy.dev/、https://github.com/aquasecurity/trivy）；tfsec 仓库与文档（https://github.com/aquasecurity/tfsec，已归档并并入 Trivy）；Terraform/OpenTofu 文档（https://developer.hashicorp.com/terraform/、https://opentofu.org/docs/）；AWS CloudTrail 事件参考。
- 版本：对照 Checkov 3.x、Trivy 0.50+、tfsec 1.28.x 文档与 `--help` 口径整理；具体 JSON 字段、规则 ID、忽略语法与配置键随版本变化，取得时间 2026-12-24，上线前需在目标 CI 版本复核。
- 许可：本卡为库内自写，采用 MIT；Checkov（Apache-2.0）、Trivy（Apache-2.0）、tfsec（MIT）、HashiCorp/OpenTofu 与 AWS 文档按各自许可；仅作事实核对，未复制原文。
- 适用条件：仅用于本人管理或已取得书面授权的 IaC 仓库只读扫描与复核；扫描报告可能含代码片段、资源名与变量引用，按内部资料保护；不执行云资源修改、不自动修复、不绕过评审把例外长期化。

## 证据状态

文档核对。本卡未在真实 IaC 仓库运行 Checkov/tfsec/Trivy，未采集真实扫描报告或 CI 日志；命令、字段与判读依据工具官方文档与 CLI 参考整理，上线前需在固定版本与规则库上复核 JSON 结构、忽略语法与门禁行为。
