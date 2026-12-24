# Runner 与构建环境检查（B-SUP-06）

核对 GitHub Actions 自建 Runner 的注册与分组可见性、运行归属、主机服务账户权限、工作目录与凭据残留、缓存范围与污染面，以及工作流到 Runner 的调度隔离。只读查询 GitHub API、Runner 主机状态、日志与缓存列表，不注册/注销 Runner、不删除缓存、不修改主机权限或工作流。

适用系统与版本：GitHub.com / GitHub Enterprise Cloud（Actions self-hosted runners、runner groups、cache API）、Linux 主机（systemd、bash）、Windows 主机（PowerShell 5.1/7.x、Windows 服务）、`gh` 2.x ｜ 权限与前提：GitHub API 需仓库/组织 Runner 管理只读权限（`repo`/`admin:org` 等）与 `actions:read`；Runner 主机需授权运维只读会话（查看服务、进程、ACL；`sudo -l` 仅授权管理员）；不启动/重配 Runner、不清缓存 ｜ 完整命令：`gh api`（runners/runner-groups/runs/jobs/caches）、`gh cache list`、`gh run view --log`；Linux `systemctl`、`ps`、`id`、`sudo -n -l`、`ls`/`stat`/`find`、`crontab -l`、`journalctl`；Windows `Get-Service`、`Get-CimInstance Win32_Service`、`icacls`、`Get-LocalGroupMember`、`Get-ScheduledTask` ｜ 预期输出或字段样例：runner 列表 `id/name/os/status/busy/labels`、runner group `visibility/allows_public_repositories/selected_workflows`、job 的 `runner_name/runner_group_name/labels`、`id`/`groups`、`.credentials` 权限 `600`、`/var/run/docker.sock` 权限、缓存 `key/ref/size_in_bytes/created_at/last_accessed_at` ｜ 失败或空结果判据：API 403/404、`total_count=0` 需查组织级/runner group、Runner 服务账户带 `docker`/`sudo`/管理员组、`.credentials` 过宽权限、非 ephemeral 残留 `_work`、缓存键/路径含凭据或跨信任边界共享、日志缺失或已轮转 ｜ 对应事件与日志字段：GitHub 审计日志 `action/actor/repo/created_at/actor_ip`、run/job API `runner_name/runner_group_name/labels/head_sha/event`、workflow_job webhook、Runner `_diag/Runner_*.log`/`Worker_*.log`、主机 `journalctl`/Event Log、Sysmon/auditd、缓存命中日志 ｜ 来源与许可：GitHub Docs（Self-hosted runners、Runner groups、Actions cache、REST API、Audit log）、GitHub 安全加固指南、Microsoft PowerShell 文档、systemd/journalctl 手册、Sysinternals/auditd 文档（2026-12-24 文档核对）＋项目补写 MIT ｜ 证据状态：文档核对

相关卡：[Runner 检查](../供应链/操作命令卡/Runner检查.md)、[GitHub Actions 工作流](../供应链/GitHubActions工作流/README.md)、[仓库事件与工作流身份](../供应链/构建与发布信任链/仓库事件与工作流身份/README.md)、[工作流权限与事件审计](工作流审计.md)、[Windows 防守检查命令卡](../Windows/防守检查命令卡/README.md)、[Linux](../Linux/README.md)。

## 适用系统与版本

- GitHub Actions Runner 版本演进较快（`actions/runner` 2.x），配置参数如 `--ephemeral`、`--unattended`、`--labels`、`--runnergroup`、`--work`、`--disableupdate` 的含义以 Runner 发行说明与 `config.sh --help` 为准；GitHub 建议自建 Runner 使用自动更新，禁用更新需有明确补丁流程。
- GitHub API 字段随版本变化：仓库级 runner 列表返回 `runners[]`（`id`、`name`、`os`、`status`、`busy`、`labels`）；组织级列表额外含 `runner_group_id`/`runner_group_name`；runner group 对象含 `visibility`（`all`/`private`/`selected`）、`allows_public_repositories`、`restricted_to_workflows`、`selected_workflows` 等；`jobs` API 返回 `runner_name`、`runner_group_name`、`labels`；缓存 API 返回 `actions_caches[]`（`key`、`ref`、`size_in_bytes`、`created_at`、`last_accessed_at`、`version`）。以实际响应与 `gh api --help` 核对。
- Runner 主机支持 Linux/Windows/macOS；macOS Runner 与容器化 Runner（ARC）有额外能力限制，本卡命令以 Linux/Windows 主机为主，macOS 参考 [macOS 系统信息命令卡](../移动安全/macOS/命令卡/macOS命令卡/系统信息.md) 与 [macOS MDM 与配置代码卡](../移动安全/macOS/代码卡/MDM与配置.md)。
- 工作流使用 `container:`/`services:` 时，作业在容器内执行；Runner 主机本身的隔离（虚拟机、专用账号、无宿主敏感挂载）决定边界，不能仅凭 `container:` 判定隔离。

## 权限与前提

- 占位符：`<OWNER>`、`<REPO>`、`<ORG>`、`<RUN_ID>`、`<JOB_ID>`、`<RUNNER_NAME>`、`<RUNNER_USER>`、`<RUNNER_USER_HOME>`、`<RUNNER_DIR>`、`<CACHE_KEY>`、`<LOG_PATH>`、`<RUN_LOG_FILE>`、`<EVENT_ID>`、`<REPO_DIR>`。
- 只读检查：不改工作流、不修改 Runner 服务账户/组、不清缓存、不停止服务；`gh api` 使用只读 token，不在命令行留下明文令牌。
- 主机命令需在授权的 Runner 主机维护窗口/只读会话执行；不要读取 `.credentials` 内容（只需权限位与属主），不要把 `_diag` 原始日志中的令牌或路径信息带出受控环境；发现疑似凭据泄漏按 [密钥与凭据暴露检查](密钥暴露.md) 处理。

## 完整命令

GitHub Runner、分组、运行归属与缓存（只读 API）：

```bash
# 仓库与组织自建 Runner 清单
gh api repos/<OWNER>/<REPO>/actions/runners --paginate \
  --jq '.runners[] | [.id, .name, .os, .status, .busy, (.labels | map(.name) | join(","))] | @tsv'
gh api orgs/<ORG>/actions/runners --paginate \
  --jq '.runners[] | [.id, .name, .os, .status, .busy, .runner_group_id, (.labels | map(.name) | join(","))] | @tsv'

# Runner 分组可见性与工作流限制
gh api orgs/<ORG>/actions/runner-groups --paginate \
  --jq '.runner_groups[] | [.id, .name, .visibility, (.allows_public_repositories | tostring), (.restricted_to_workflows | tostring), (.selected_workflows | join(","))] | @tsv'

# 工作流如何使用自建 Runner、是否使用容器/服务与权限
grep -RnE 'runs-on:|container:|services:|permissions:|environment:|self-hosted|ubuntu-latest|windows-latest|macos-latest' <REPO_DIR>/.github/workflows

# 最近运行与每个 job 实际落到的 Runner/分组
gh api "repos/<OWNER>/<REPO>/actions/runs?per_page=50" \
  --jq '.workflow_runs[] | [.id, .name, .event, .head_sha, .run_attempt, .conclusion, .created_at] | @tsv'
gh api "repos/<OWNER>/<REPO>/actions/runs/<RUN_ID>/jobs" \
  --jq '.jobs[] | [.id, .name, .status, .conclusion, (.runner_name // ""), (.runner_group_name // ""), (.labels | join(","))] | @tsv'

# 缓存清单与范围（只读；关注过期/跨分支共享与敏感路径）
gh cache list -R <OWNER>/<REPO> --limit 100
gh api "repos/<OWNER>/<REPO>/actions/caches?per_page=100" \
  --jq '.actions_caches[] | [.key, .ref, .size_in_bytes, .created_at, .last_accessed_at, .version] | @tsv'
grep -RnE 'actions/cache|actions/cache/restore|actions/cache/save|key:.*(token|secret|credential|\.npmrc|\.ssh|\.aws|\.docker|\.kube)|path:.*(\.npmrc|\.ssh|\.aws|\.docker|\.kube|node_modules|vendor)' <REPO_DIR>/.github/workflows
```

Linux Runner 主机（授权只读会话）：

```bash
# 服务单元与进程
systemctl list-units 'actions.runner.*' --all --no-pager
journalctl -u 'actions.runner.*' --no-pager -n 100
ps -eo user,pid,ppid,lstart,args | grep -E 'Runner\.Listener|Runner\.Worker' | grep -v grep

# Runner 服务账户与高权限组成员关系
id <RUNNER_USER>
id -nG <RUNNER_USER>
sudo -n -l -U <RUNNER_USER> 2>&1 | sed -n '1,40p'
getent group docker sudo wheel adm 2>/dev/null

# Runner 配置目录与凭据文件权限（只看元数据，不读取内容）
ls -ld <RUNNER_DIR> <RUNNER_DIR>/_work <RUNNER_DIR>/_diag 2>/dev/null
ls -la <RUNNER_DIR>/.credentials <RUNNER_DIR>/.runner <RUNNER_DIR>/.path 2>/dev/null
stat -c '%a %U:%G %n' <RUNNER_DIR>/.credentials <RUNNER_DIR>/.runner 2>/dev/null

# 主机上的凭据残留与可写路径
ls -la /var/run/docker.sock /run/docker.sock 2>/dev/null
ls -la <RUNNER_USER_HOME>/.ssh <RUNNER_USER_HOME>/.docker <RUNNER_USER_HOME>/.npmrc <RUNNER_USER_HOME>/.netrc <RUNNER_USER_HOME>/.kube <RUNNER_USER_HOME>/.aws 2>/dev/null
crontab -l -u <RUNNER_USER> 2>/dev/null
find <RUNNER_DIR>/_work -maxdepth 2 -type d -printf '%m %u:%g %p\n' 2>/dev/null | head -n 40
find <RUNNER_DIR>/_work -maxdepth 3 -name '.git' -o -name '*.env' -o -name '.npmrc' -o -name '.netrc' 2>/dev/null | head -n 40
```

Windows Runner 主机（授权管理员只读会话）：

```powershell
# Runner 服务、启动账户与二进制路径
Get-Service -Name 'actions.runner.*' | Select-Object Name, Status, StartType
Get-CimInstance Win32_Service -Filter "Name LIKE 'actions.runner.%'" |
  Select-Object Name, State, StartName, StartMode, PathName | Format-List

# Runner 目录与凭据文件权限（不读文件内容）
icacls '<RUNNER_DIR>'
Get-ChildItem -Force '<RUNNER_DIR>' | Select-Object Name, Mode, Length, LastWriteTime
Get-ChildItem -Force '<RUNNER_DIR>\_work' | Select-Object Name, Mode, LastWriteTime

# 本地管理员组、计划任务与日志
Get-LocalGroupMember -Group 'Administrators' | Select-Object Name, ObjectClass, PrincipalSource
Get-ScheduledTask | Where-Object { $_.TaskName -match 'actions\.runner|Runner' } | Select-Object TaskName, State
Get-WinEvent -LogName Application -MaxEvents 50 |
  Where-Object { $_.ProviderName -match 'Runner|actions|GitHub' -or $_.Message -match 'Runner' } |
  Select-Object TimeCreated, ProviderName, Id, LevelDisplayName, Message

# 命名管道（Runner 与服务通信）与监听端口
[System.IO.Directory]::GetFiles('\\.\pipe\') | Where-Object { $_ -match 'runner|github|actions' }
Get-NetTCPConnection -State Listen | Select-Object LocalAddress, LocalPort, OwningProcess | Sort-Object LocalPort
```

Runner 诊断与工作流日志（Linux/Windows 通用路径）：

```bash
# Runner 诊断日志（只读，滚动查看最近条目）
ls -lt <RUNNER_DIR>/_diag/ | head
tail -n 100 <RUNNER_DIR>/_diag/Runner_*.log
tail -n 100 <RUNNER_DIR>/_diag/Worker_*.log

# 工作流运行日志（下载到受控本地文件，检索自建 Runner、缓存与敏感动作）
gh run view <RUN_ID> --repo <OWNER>/<REPO> --log > <RUN_LOG_FILE>
grep -nEi 'self-hosted|<RUNNER_NAME>|Cache (restored|saved)|cache key|Runner name|runner group|permission|token|secret|::add-mask::|sudo|docker' <RUN_LOG_FILE> | head -n 100
```

`systemctl list-units 'actions.runner.*'` 的通配符合依赖 systemd 版本，如无输出再用 `systemctl list-unit-files | grep actions.runner` 与 `ps` 交叉确认；`sudo -n -l -U <USER>` 需要当前用户有 sudoers 查询权限，失败不代表 Runner 用户无 sudo，改用配置管理/授权管理员核对；`find _work` 只做元数据与文件名侦察，不打开残留文件；Windows `Get-WinEvent` 的 Provider/Event ID 依 Runner 版本不同，示例过滤只作线索，写卡时核对具体事件编号与来源名。

## 预期输出或字段样例

```text
# runners（合成 TSV）
<RUNNER_ID>	<RUNNER_NAME>	Linux	offline	false	self-hosted,linux,<LABEL>
<RUNNER_ID_2>	<WIN_RUNNER>	Windows	online	true	self-hosted,windows,<LABEL>

# runner groups（合成）
<GROUP_ID>	Default	selected	false	true	<OWNER>/<REPO>/.github/workflows/<WORKFLOW>.yml

# jobs（合成）
<JOB_ID>	build	completed	success	<RUNNER_NAME>	Default	self-hosted,linux

# 主机账户/组（合成）
uid=1001(<RUNNER_USER>) gid=1001(<RUNNER_USER>) groups=1001(<RUNNER_USER>),999(docker)
srw-rw---- 1 root docker /var/run/docker.sock
-rw------- 1 <RUNNER_USER> <RUNNER_USER> <RUNNER_DIR>/.credentials

# 缓存（合成）
<CACHE_KEY>	refs/heads/<BRANCH>	<BYTES>	<CREATED_AT>	<ACCESSED_AT>	<CACHE_VERSION>

# 工作流日志（脱敏/合成）
Cache restored from key: <CACHE_KEY>
Cache saved with key: <CACHE_KEY>
```

判读基线：自建 Runner 不应服务公开仓库或允许不可信 fork PR 执行（`allows_public_repositories=false`；公共仓库/开放贡献仓库应使用 GitHub-hosted 或严格隔离的 ephemeral Runner，并对 PR 运行设审批），runner group 的 `visibility`/`selected_workflows` 应将迁移到自建 Runner 的工作流限制到批准集合；高权限环境（`environment:`）只在受保护分支/标签运行且需要审批。Runner 主机侧：服务账户应为专用低权限用户，不在 `sudo`/`wheel`/`adm`/`Administrators` 中，普通 job 不应直接访问宿主 Docker socket（`docker` 组等同主机 root 权限）；如确需 Docker，应使用隔离 VM/ephemeral Runner/rootless 或无特权容器并记录例外。`<RUNNER_DIR>/.credentials` 权限应仅服务账户可读（如 `600`/`400`），`_work` 不应保留凭证文件（`.npmrc`、`.netrc`、`.ssh`、`.aws`、`.kube`、`.env`）、上次 job 的源码/制品或写权限过宽目录；每次作业结束后清理工作区，优先使用 `--ephemeral`/JIT Runner，一个作业一个实例，主机定期重建；禁用自动更新（`--disableupdate`）需记录版本与补丁计划；Runner 主机 OS 补丁、防护与日志采集按主机基线（[Windows 防守检查命令卡](../Windows/防守检查命令卡/README.md)、[Linux](../Linux/README.md)）核对。工作流侧：`runs-on` 的标签不要与其他信任边界共用；`container:` 镜像应固定 digest（见 [构建来源](构建来源.md)）并限制挂载；`permissions` 最小化、不向不可信任务暴露 `secrets`，OIDC/云凭据只在受控环境；日志中 `::add-mask::` 只遮蔽精确值，Runner 环境变量/打印输出仍可能泄露。缓存侧：缓存键应绑定 lockfile 哈希/内容校验，缓存路径不得包含凭据或可执行脚本（如 `~/.npmrc`、被当作依赖的可写目录、`node_modules` 在跨信任边界共享时需防投毒）；PR 可恢复默认分支缓存，默认分支/高权限工作流恢复的缓存需确认不会被不可信 PR 写入或污染；缓存内容与范围（`ref`）异常的键要清理并轮换可能泄露的凭据。

## 失败或空结果判据

- `gh api .../runners` 返回 403/404：token 缺少 `repo`/`admin:org` 等权限，或 Actions/自建 Runner 未启用、仓库/组织名错误；403 记录权限缺口，404 核对 API 路径与计划，不当作“无 Runner”。
- `total_count` 为 0：仓库级无 Runner，但组织级或 runner group 可能有；改查 `orgs/<ORG>/actions/runners` 或保持 `--paginate` 查看完整输出；空结果不代表工作流不用自建 Runner。
- `runner-groups` 接口不可用/字段缺失：API 版本或计划差异；从 GitHub 设置页面/EMM 资产导出作为佐证，记录缺口；不要猜测可见性范围。
- `gh cache list` 为空或报错：窗口内无缓存、token 权限不足或仓库禁用缓存；用 API 返回状态与 `grep actions/cache` 交叉确认；空缓存列表不证明未使用缓存。
- `systemctl`/`Get-Service` 找不到 `actions.runner.*`：Runner 可能以不同服务名（自定义 `--name`）、容器/ARC、或交互进程运行；查 `ps`、容器运行时、`<RUNNER_DIR>/.service`/`svc.sh`，不要直接判无 Runner。
- `id <RUNNER_USER>` 含 `docker`/`sudo`：若确为授权例外需有文档与补丁/隔离措施；无例外则作为主机权限缺口；`sudo -n -l` 失败时不能推断无 sudo（见上节）。
- `.credentials` 权限过宽或内容被打印：权限过宽本身是发现项（同机其他用户可窃取 Runner 认证）；本卡只记录 `stat`/`ls` 元数据，若已读取内容立即按泄露流程处置，不写入报告。
- `_work` 中残留敏感文件/旧 job 目录：说明清理/隔离不足；只记录文件名与路径模式，不读取内容，也不要在原机执行残留脚本或凭据。
- `_diag` 日志缺失/已轮转或 `gh run view --log` 报日志不可用：Runner 清理策略/日志保留期/权限限制；改从日志流、SIEM 或下次检查时采集，记录时间窗与缺口，不能假定日志中无异常。
- 日志/缓存键未命中敏感词：可能使用编码、自定义变量名、分片或写在脚本文件中；结合缓存路径、Runner 权限与工作流审查，不把 grep 无命中当作安全。
- Windows 服务账户名为 `LocalSystem`/`Administrators`：高权限运行面；核对是否必须（如 Runner 需安装服务）以及主机是否专用隔离，记录降权建议，不在本卡修改。

## 对应事件与日志字段

- GitHub 审计日志 `<LOG_PATH>`/导出：字段 `action`、`actor`、`actor_ip`、`user_agent`、`repo`、`org`、`created_at`、`operation_type`；关注 Runner 注册/移除/改名、runner group 变更、仓库可见性与工作流权限变更相关动作（具体 `action` 名称随组织审计日志导出核对；无匹配时检查时间范围与权限）；异常信号为非管理员在非维护窗口注册 Runner、Runner 被移动到更宽可见性分组、公共仓库启用 Runner。
- 运行/任务 API 与 Webhook：`workflow_run` 字段 `event`、`head_sha`、`head_branch`、`run_attempt`、`actor.login`、`conclusion`、`run_started_at`；job 字段 `id`、`name`、`runner_name`、`runner_group_name`、`labels`、`started_at`、`completed_at`、`conclusion`；`workflow_job` webhook 字段 `action`（`queued`/`in_progress`/`completed`）、`workflow_job.id`、`workflow_job.runner_name`、`workflow_job.runner_group_name`、`workflow_job.labels`；缓存命中/保存无独立审计 API，以工作流日志中 `Cache restored from key: <KEY>`/`Cache saved with key: <KEY>` 为证据。
- Runner 主机日志 `<LOG_PATH>`：Linux `journalctl -u 'actions.runner.*'` 字段 `_SYSTEMD_UNIT`、`SYSLOG_IDENTIFIER`、`MESSAGE`、`_PID`；Runner 安装目录 `_diag/Runner_*.log`、`Worker_*.log` 字段 `timestamp`、`level`、`runner`、`job`、`message`（可能含 job 名称、命令摘要与脱敏值）；Windows `Application`/`System` 事件日志（Provider/Event ID 依 Runner 版本，写卡时核对）、服务控制管理器事件 7045/7040（如安装/修改服务）；主机 EDR：Sysmon 1（进程创建，`Image`/`CommandLine`/`User`）、3（网络连接，`DestinationHostname`/`DestinationPort`）、11（文件创建）、17/18（命名管道）；Linux auditd `execve`/`connect` 与文件审计；`<EVENT_ID>` 仅在确认系统事件号时使用。
- 缓存与依赖侧：缓存键/`ref`/大小/访问时间 API 字段；工作流日志中缓存恢复/保存与安装命令的 registry 请求；缓存投毒检测关注“高权限分支恢复由低信任分支/PR 写入的缓存键”、缓存路径覆盖依赖可执行文件、缓存中含凭据或私有源配置；发现后按事件流程清理并轮换，不在本卡执行删除。

## 来源与许可

来源：项目补写，基于 GitHub Docs（Adding self-hosted runners、Managing self-hosted runners、Managing access to self-hosted runners using groups、Actions cache/Dependency caching、`workflow_job` webhook、REST API Actions Runners/Runner groups/Caches、Security hardening for GitHub Actions）、GitHub 安全公告与最佳实践（自建 Runner 不用于公共仓库）、`actions/runner` 文档、Linux `systemd`/`journalctl`/`sudo` 手册页、Microsoft Learn（PowerShell `Get-Service`/`Get-CimInstance`/`Get-WinEvent`、Sysmon 文档）、auditd 文档；工具版本以目标环境为准（GitHub Actions Runner 2.x、gh 2.x）；取得时间 2026-12-24；许可：项目原创补写 MIT，工具与上游文档按原许可；适用条件：仅在授权的 GitHub 组织/仓库与自建 Runner 主机上只读检查，未验证 ARC/容器化 Runner、macOS Runner 与具体 EDR 采集配置。

## 证据状态

证据状态：文档核对
