# IaC 配置与安全扫描（R-CLD2-10）

- 服务：本地 IaC 目录（Terraform、Kubernetes 清单、容器配置） ｜ 端口：无（工具联网更新规则/策略时使用 443/tcp） ｜ 动作：使用 tfsec、Checkov、Trivy config、Terrascan 扫描公开存储、通配权限、网络开放与容器配置问题 ｜ 工具：`tfsec`、`checkov`、`trivy`、`terrascan` ｜ 适用系统与版本：tfsec v1.28.14；Checkov 3.4.15；Trivy dev；Terrascan v1.19.9 ｜ 前提：本地可读待扫描目录；规则/策略离线可用或允许访问更新源；扫描只做静态分析，不执行 IaC 代码 ｜ 占位符：`<IAC_DIR>`、`<IMAGE_TAR>`、`<POLICY_PATH>`、`<OUTPUT_JSON>` ｜ 证据状态：靶场实测

## tfsec 与 Checkov

`tfsec <IAC_DIR> --no-color --soft-fail`
条件：需要快速扫描 Terraform 目录，并在发现项存在时仍返回 0 以便流水线继续时使用；`--soft-fail` 会把失败降为软失败。
作用：`tfsec` 读取 Terraform 配置并输出严重级别、规则编号、文件与行号；本地样例返回 critical 1、high 9、medium 2、low 2。
`tfsec <IAC_DIR> --no-color --soft-fail --format json`
条件：需要把扫描结果保存为 JSON 供后续解析或留档时使用；本地未单独验证 JSON 输出格式，使用前可先小目录运行。
作用：指定 JSON 报告格式，可重定向到受控文件。
`checkov -d <IAC_DIR> --framework terraform --compact --skip-download`
条件：需要按 Checkov Terraform 策略检查公开桶、通配 IAM 与安全组规则时使用；`--skip-download` 避免运行时重新下载策略。
作用：`-d` 指定目录，`--framework terraform` 限定框架，`--compact` 简洁输出，`--skip-download` 使用本地内置策略；本地验证报告 CKV_AWS_20、CKV_AWS_62、CKV_AWS_63 等。
`checkov -d <IAC_DIR> --framework terraform --compact --skip-download --output json`
条件：需要保存 Checkov 结果为 JSON 时使用。
作用：把检查结果输出为 JSON 报告，便于与修复记录关联。

## Trivy config 与 Terrascan

`trivy config --skip-check-update <IAC_DIR>`
条件：需要在离线或避免更新检查库时扫描 Terraform/Kubernetes 等配置时使用；本地验证对样例 Terraform 目录可输出 AWS 规则结果。
作用：`config` 模式分析 IaC 配置，`--skip-check-update` 跳过在线检查更新；本地样例报告 AWS-0124、AWS-0132 等配置问题。
`trivy config --skip-check-update --format json --output <OUTPUT_JSON> <IAC_DIR>`
条件：需要把 Trivy 配置扫描结果保存为 JSON 文件时使用。
作用：将配置扫描结果以 JSON 写入 `<OUTPUT_JSON>`，不在标准输出混入大量文本。
`terrascan scan -d <IAC_DIR> -t terraform -p <POLICY_PATH>`
条件：已有本地 Terrascan 策略目录、且无法或不应联网下载策略时使用；本地 `terrascan init` 因访问 `github.com/tenable/terrascan.git` 超时失败。
作用：`-d` 指定目录，`-t` 指定 IaC 类型，`-p/--policy-path` 指向本地策略目录执行静态扫描。
`terrascan scan -d <IAC_DIR> -t terraform`
条件：联网环境已初始化策略缓存、需要按默认策略扫描 Terraform 时使用；首次使用需能下载策略。
作用：使用默认策略扫描配置；本地未完成策略初始化，因此该分支按文档核对。

## 扫描结果筛选

`tfsec <IAC_DIR> --no-color --soft-fail | grep -E 'CRITICAL|HIGH|MEDIUM|LOW'`
条件：需要快速提取按严重级别汇总的发现项时使用；不同版本的汇总行格式可能不同。
作用：从 tfsec 输出中筛选严重级别行，便于定位高危配置。
`checkov -d <IAC_DIR> --framework terraform --compact --skip-download | grep -E 'CKV_|Failed checks|Passed checks'`
条件：需要提取 Checkov 检查编号与通过/失败统计时使用。
作用：筛选 Checkov 规则编号与汇总行；发现项需结合资源路径确认是否真实暴露。

## 预期输出与失败分支

- `tfsec` 本地样例返回 `critical 1, high 9, medium 2, low 2`，共 14 个问题；带 `--soft-fail` 退出码为 0，去掉后存在发现项时退出码非 0。无发现项时输出 `No problems detected!`。
- `checkov` 本地样例输出 `Failed checks` 与 `CKV_AWS_20`（S3 公共读）、`CKV_AWS_62`/`CKV_AWS_63`（IAM 通配权限）等；未安装或缺少内置策略时提示策略下载/目录错误。
- `trivy config` 本地样例成功输出规则编号与配置位置；`trivy image` 首次运行需要漏洞 DB，离线时可能报 `--skip-db-update cannot be specified on the first run` 或 DB 下载超时，本卡不涵盖镜像漏洞扫描。
- `terrascan init` 本地失败信息为 `failed to download policies ... github.com/tenable/terrascan.git ... i/o timeout`；未提供 `-p` 时扫描可能无法启动。
- 路径错误、文件不可读或策略目录为空会返回参数/扫描错误；`checkov` 的 `-q` 不是有效参数，使用 `--compact` 控制输出。

## 对应检测观测

- IaC 扫描器本身运行在本地或 CI，目标侧主要观测后续由问题配置部署出的云资源，例如公开 S3 桶、0.0.0.0/0 安全组、通配 IAM 与公开镜像；参见 [OpenTofu 状态与计划执行检测映射](../../../IaC与配置生命周期/OpenTofu状态与计划执行/检测映射.md)。
- 云资源配置变化与被扫描发现的公开读/权限授予，可在 CloudTrail、Cloud Audit Logs 与 Azure Activity Log 中复核，见 [云审计日志.md](../云审计日志.md) 与 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 流水线中扫描器输出可能包含内部路径、资源名或凭据，需检查 CI 日志脱敏与制品访问权限。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 tfsec v1.28.14、Checkov 3.4.15、Trivy 与 Terrascan v1.19.9 的帮助输出及隔离样例实测整理；未在本地完成的 Terrascan 默认策略下载与 Terraform JSON 输出分支按工具文档核对；各工具上游许可分别为 MIT/Apache-2.0（以仓库为准）。
