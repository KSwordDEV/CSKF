# AWS IAM 权限图与配置审计（R-KALI-214）

- 服务：AWS IAM 权限图构建、提权路径分析与账号配置审计 ｜ 端口：不适用（HTTPS 443 访问 AWS API，报告写本地文件） ｜ 动作：采集 IAM/账号元数据、构建本地权限图、查询主体可达动作与提权预设、生成配置审计报告 ｜ 工具：PMapper 1.1.5、CloudMapper 2.10.0、ScoutSuite 5.12.0 ｜ 适用系统与版本：Linux/macOS Python 3 环境；三工具按固定 tag 与源码核对，未在本机安装运行 ｜ 前提：仅对书面授权的 AWS 测试账号采集；采集身份只读并启用 MFA；权限图与报告含账号 ID、ARN、策略和资源名，目录隔离、脱敏并在测试后清理 ｜ 占位符：`<PROFILE>`、`<ACCOUNT_ID>`、`<ACTION>`、`<RESOURCE_ARN>`、`<PRINCIPAL>`、`<CONFIG>`、`<ACCOUNT_NAME>`、`<REPORT_DIR>` ｜ 证据状态：文档核对

## 权限图构建与查询（PMapper）

`pmapper --profile <PROFILE> graph create`
条件：已准备授权测试账号的只读/MFA 配置，并需要采集当前 IAM 状态构建本地图时使用；会调用 IAM/STS 等读接口。
作用：拉取账号的 IAM 用户、角色、组、策略与信任关系并写入本地图（Linux 默认 `~/.local/share/principalmapper/<ACCOUNT_ID>/`），输出 `Graph Data for Account`；`--ignore-orgs` 跳过 Organizations/SCP 检查；图数据含完整策略，按敏感材料保护。

`pmapper graph list`
条件：需要确认本机已存有哪些账号的图、或离线查询前核对 `<ACCOUNT_ID>` 时使用。
作用：只读列出本地已保存图的账号 ID，不访问 AWS；图目录与账号 ID 同样属于敏感信息。

`pmapper --account <ACCOUNT_ID> query "who can do <ACTION> with <RESOURCE_ARN>"`
条件：已存在该账号的本地图，需要离线判断哪些主体能对指定资源执行动作时使用；`--with-resource-policy` 会额外联网读取资源策略。
作用：用本地授权模拟回答 `who can do ...`，`-s` 跳过 admin 级主体、`-u` 同时输出无权限主体；结果依赖图的新旧与采集到的策略，不能替代真实调用验证。

`pmapper --account <ACCOUNT_ID> query "preset privesc <PRINCIPAL>"`
条件：已存在本地图，需要按已知提权模式筛查单个主体或全部主体时使用；`<PRINCIPAL>` 可用 ARN 或 `*`。
作用：运行 privesc 预设，检查该主体是否存在已知的权限提升路径；预设结果是基于本地图的静态推断，仍需人工确认策略条件与资源边界。

`pmapper --account <ACCOUNT_ID> analysis --output-type json`
条件：需要对整张图生成风险清单并交给其他工具处理时使用；离线运行。
作用：输出提权、错误 admin 等风险发现（text/json），JSON 含账号 ID、主体与建议；发现是配置层推断，需与 CloudTrail 和实际权限复核。

## 账号采集与报告（CloudMapper / ScoutSuite）

`python cloudmapper.py collect --account <ACCOUNT_NAME> --profile <PROFILE>`
条件：授权测试账号、只读采集权限、已启用 MFA 的配置文件；采集 IAM 数据不能用无 MFA 的会话凭据。
作用：调用 AWS API 采集账号元数据到 `account-data/<ACCOUNT_NAME>/`；`<ACCOUNT_NAME>` 只是本地目录标签，不校验与 STS 身份一致，运行前先用 `aws sts get-caller-identity` 核对；`--clean` 会先删该目录旧数据。

`python cloudmapper.py report --config <CONFIG> --accounts <ACCOUNT_NAME>`
条件：`<CONFIG>` 已按 `config.json.demo` 配置账号名与账号 ID，且该账号已 collect 时使用；2.10.0 的 report 用复数 `--accounts`。
作用：读取本地采集数据生成 `web/account-data/report.html`，含资源摘要与审计发现；README 的 `--account` 示例与 2.10.0 源码不一致，按版本用 `--accounts`；报告含账号与资源清单。

`scout aws --profile <PROFILE> --report-dir <REPORT_DIR> --no-browser`
条件：授权测试账号的只读配置，且已按 ScoutSuite 文档安装 `scout` 入口时使用；`aws` 是 provider 子命令，不是 `--target aws`。
作用：采集 AWS 配置并生成 HTML/JSON 报告到 `<REPORT_DIR>`；`--no-browser` 适合无图形环境，`--max-rate` 可限速；报告含跨服务发现与资源名，需隔离和脱敏。

## 预期输出与失败分支

- 无凭据或 SSO 过期：三工具都会在 STS 阶段失败；先刷新 `<PROFILE>`，不要把访问密钥写进命令或文件。
- 权限不足：采集会跳过不可读服务，空报告或缺服务不等于无风险；对照工具日志与 CloudTrail `AccessDenied` 记录覆盖缺口。
- CloudMapper collect 报 MFA/IAM 错误：`iam.get_user` 检查失败通常是无 MFA 或会话凭据；改用带 MFA 的 profile/角色，不要关闭 MFA。
- CloudMapper report 报 `unrecognized arguments: --account` 或缺少 `--accounts`：2.10.0 使用复数 `--accounts`；旧教程和 README 示例的 `--account` 不适用。
- CloudMapper 账号目录混用：`--account` 只是本地标签，未校验 STS 账号；写错会把不同账号数据混在一起，先 `aws sts get-caller-identity` 并清理错误目录。
- PMapper 图过期或账号不存在：IAM 变更后需重新 `graph create`；`--account` 必须与 `graph list` 中的 ID 一致，否则查询失败或命中旧图。
- ScoutSuite `--target` 或 `scout.py` 不存在：v5.12.0 用 `scout aws`；旧文档写法需按版本改写，装包后用 `scout --help` 核对。
- API 限流：大账号会触发 Throttling；用 ScoutSuite `--max-rate`、CloudMapper `--max-attempts` 保守重试，不要并发压满。
- 数据泄露：图、`account-data/`、`web/account-data/report.html`、`<REPORT_DIR>` 均含账号 ID、ARN、策略与资源名；限制目录权限、脱敏、测试后删除，不提交仓库。

## 对应检测观测

- CloudTrail：`iam:Get*`/`List*`、`sts:GetCallerIdentity`、`organizations:Describe*`、`ec2:Describe*`、`s3:GetBucket*` 等只读枚举；`--with-resource-policy` 还会读 S3/IAM/SNS/SQS/KMS 资源策略；按调用身份、源 IP、User-Agent 与时间窗关联。
- 异常：短时间跨大量服务/区域的只读调用、长期未使用的角色突然枚举、从非惯常位置调用；结合 GuardDuty 与 IAM Access Analyzer 判读。
- ATT&CK：T1526 Cloud Service Discovery、T1087.004 Cloud Account、T1078.004 Valid Accounts: Cloud Accounts。
- 本机：`account-data/`、`web/account-data/`、PMapper 数据目录与 `<REPORT_DIR>` 的创建/读取；配置里的 profile 与临时凭据不要落盘到共享目录。

## 来源与许可

- PMapper 1.1.5（tag `v1.1.5`，提交 `d5136ff120`，AGPL-3.0）：README、`principalmapper/__main__.py`、`graphing/graph_cli.py`、`querying/query_cli.py`、`querying/query_actions.py`、`analysis/cli.py`、`util/storage.py`。
- CloudMapper 2.10.0（tag `2.10.0`，提交 `04bd2bfba9`，BSD-3-Clause）：README、`cloudmapper.py`、`commands/collect.py`、`commands/report.py`、`shared/common.py`。
- ScoutSuite 5.12.0（tag `v5.12.0`，提交 `6b8debb1c4`，GPL-2.0）：README、`ScoutSuite/core/cli_parser.py`、`setup.py`。
- 仅引用命令语法与行为，未复制工具源码；AGPL/GPL 工具作为独立程序调用。取得 2027-01-02 UTC；仅限书面授权的测试账号。
