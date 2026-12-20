# Atomic Red Team：持久化与凭据方向归档来源说明

本说明对应两个主题目录中保存的 Atomic Red Team 上游文件：[持久化与启动链](../../../红队与对抗/持久化与启动链/README.md) 与 [凭据获取与身份攻击](../../../红队与对抗/凭据获取与身份攻击/README.md)。

## 发布者与仓库

| 项目 | 内容 |
| --- | --- |
| 发布者 | Red Canary, Inc. |
| 仓库 | <https://github.com/redcanaryco/atomic-red-team> |
| 固定提交 | `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（取得时 `git ls-remote` 的 `HEAD` 与 `refs/heads/master`） |
| 取得日期 | 2026-12-20 |
| 项目主页 | <https://atomicredteam.io>、MITRE ATT&CK 映射的公开测试库 |
| 许可 | MIT，版权声明 `Copyright (c) 2018 Red Canary, Inc.` |

## 许可要点

上游仓库根目录 `LICENSE.txt` 为 MIT 许可全文，原样保存在两个主题的 `AtomicRedTeam/LICENSE.txt`。要点：

- 允许复制、修改、合并、发布、分发、再许可和/或销售软件副本，须在所有副本或实质部分中保留版权声明与许可声明。
- 软件按“现状”提供，不附带任何明示或默示担保；作者或版权持有人不对索赔或损害负责。
- Atomic Red Team 名称与标识属于 Red Canary；本库只在来源说明与文件路径中指名来源，未使用其标识。中文注释文档是本库补写内容，不是上游文档的翻译稿，按本库原创内容（MIT）发布，文末逐篇标注上游文件与提交。

## 取得方式

1. `git clone --filter=blob:none --no-checkout --depth 1 https://github.com/redcanaryco/atomic-red-team.git`，只取提交与树对象。
2. `git sparse-checkout` 采用 no-cone 模式，仅勾选 `/LICENSE.txt`、`/README.md` 与选定技术目录下的 `*.md`、`*.yaml`。
3. `git checkout master` 后核对 `git rev-parse HEAD` 为 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`。
4. 将 `LICENSE.txt`、`README.md` 与 `atomics/<技术>/<技术>.{md,yaml}` 按原相对路径复制到两个主题的 `AtomicRedTeam/` 目录，文件内容不改写。
5. 在主题目录根部生成 `SHA256SUMS.txt`（相对主题目录的路径 + SHA-256），持久化主题 34 条、凭据主题 30 条，覆盖 `AtomicRedTeam/` 下全部文件。

## 选定范围

持久化与启动链（16 个技术目录，32 个上游文件 + `LICENSE.txt`、`README.md`）：

- T1547.001 Registry Run Keys / Startup Folder、T1547.004 Winlogon Helper DLL、T1547.014 Active Setup
- T1053.005 Scheduled Task、T1053.003 Cron
- T1543.003 Windows Service、T1543.002 Systemd Service
- T1546.003 WMI Event Subscription、T1546.015 COM Hijacking
- T1136.001 本地账户、T1136.002 域账户、T1136.003 云账户
- T1098 Account Manipulation、T1098.001 追加云凭据、T1098.003 追加云角色、T1098.004 SSH 授权密钥

凭据获取与身份攻击（14 个技术目录，28 个上游文件 + `LICENSE.txt`、`README.md`）：

- T1003.001 LSASS Memory、T1003.002 SAM、T1003.003 NTDS、T1003.004 LSA Secrets
- T1552.001 Credentials In Files、T1552.003 Shell History、T1552.004 Private Keys
- T1555.003 Credentials from Web Browsers、T1555.005 Password Managers
- T1558.003 Kerberoasting、T1550.002 Pass the Hash
- T1110.001 Password Guessing、T1110.003 Password Spraying
- T1078.004 Cloud Accounts

## 排除范围

- 上游所有 `bin/`、`src/` 目录下的可执行文件、DLL、脚本、任务 XML、MOF、注册表模板、Terraform、测试数据库样本与口令表，一律未下载、未归档。注释文档在引用处逐一写明这些文件被哪个原子依赖。
- 其余技术的目录（如 T1547 的其他子技术、T1098.002、T1546 其他子技术、T1110.002/.004、T1552 其他子技术、T1555.001/.004/.006、T1558 其他子技术、T1003.005–.008）未在本批选定，仓库中也不存在对应文件。
- 上游仓库的 `.github/`、`atomic_red_team/`（Python 包）、`bin/`、`static/`、`CODE_OF_CONDUCT.md` 等与选定测试定义无关的内容未归档。
- 不保存任何运行产物：本批没有执行 YAML、脚本或载荷，也没有生成转储、哈希、票据、密钥或云凭据。

## 敏感内容检查

对 60 个上游 `.md`/`.yaml` 文件做文本扫描，未发现 `-----BEGIN ... PRIVATE KEY-----` 私钥块、`AKIA`/`ASIA` 形态的 AWS 访问密钥 ID、`ghp_` 前缀 GitHub 令牌、`xox*` Slack 令牌或 JWT 形态字符串。YAML 里的口令、用户名、邮箱、NTLM 哈希串均为上游声明的输入参数默认值（占位值）。上游 `T1552.004` 的 `optional_flags` 默认会把命中文件内容写入 `/tmp/creds.txt`，`T1110.001`/`T1110.003` 的 `src/` 是字典与脚本；这些只存在于上游文本定义中，归档没有对应产物，也没有执行。

## 未执行声明与使用边界

- 本库只做了下载、按路径复制、哈希校验、YAML 语法解析（js-yaml）与中文注释；没有运行任何 atomic 的 `command`、`cleanup_command`、`prereq_command`，没有下载 `dependencies` 指向的外部工具，也没有访问任何云控制台或域环境。
- 注释文档中的“预期观察”“检测线索”“适用与前提”是阅读 YAML 与公开文档后的推断，不是本机实验结果；上游 `supported_platforms` 只标操作系统大类，未限定版本，注释中涉及版本差异的表述已标注“未核实”。
- 这些 YAML 是攻击性测试定义，运行会修改系统配置、产生凭据材料或触发账户锁定。需要验证时按独立任务在隔离环境中授权进行，并按各篇注释的“清理与回滚”恢复。
- 如后续更新上游，同步核对 `SHA256SUMS.txt`、注释中的行号与提交号；上游文件更新后旧行号可能偏移。

## 校验方式

- 每个主题的 `SHA256SUMS.txt` 可用 `sha256sum -c` 或等价脚本核对，路径相对该主题目录。
- `python -B 工具/kb.py validate-layout` 检查单文件 5 MB 上限、本地 Markdown 相对链接与布局约定。
- 两个主题目录的 `AtomicRedTeam/` 由校验清单逐文件覆盖，在库内被视为上游原件；主题 `README.md` 与各篇注释是本库自写导航与说明，链接均指向库内相对路径。
