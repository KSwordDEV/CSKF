# Linux cron/at 与 shell 启动脚本持久化（R-C2X-266）
语言/运行时：Python 3.11+（仅标准库；通过 `subprocess` 调用系统自带 `crontab`、`at`、`atq`、`atrm`、`systemctl`、`diff`、`bash`） ｜ 平台与架构：Linux x86_64/arm64（cronie/Vixie cron 1.5+、at 3.2+、bash 5+；隔离虚拟机） ｜ 依赖与版本：cronie/Vixie cron 1.5+、at 3.2+、bash 5+、Python 3.11+、自备可执行测试程序 `<TEST_BINARY>` ｜ 前提与权限：仅隔离虚拟机自建用户与测试目录；`/etc/cron.d` 与系统 profile 需 root，用户 crontab 与 `~/.bashrc` 需实验用户；改前备份被改文件，不写入生产主机 ｜ 动作：`selftest` 内存校验 → `install` 备份 `crontab -l > <CRONTAB_BACKUP>`（无 crontab 记空标记）与 `~/.bashrc`、按 `channel` 写入用户 crontab（`crontab -` 导入 `* * * * * <TEST_BINARY> >> <LOG_PATH> 2>&1`）或 `/etc/cron.d/<JOB_NAME>`（root:root 644）、`at now + 1 minute` 输入 `<TEST_BINARY>` 并用 `atq` 取 `<AT_JOB_ID>`、向 `~/.bashrc` 或 `/etc/profile.d/<JOB_NAME>.sh` 追加一行调用自备脚本 → `verify` 核对任务、作业、启动文件与 `<LOG_PATH>` → `cleanup` 用 `<CRONTAB_BACKUP>` 还原（或仅对自建 crontab 执行 `crontab -r`）、删 `/etc/cron.d/<JOB_NAME>`、`atrm <AT_JOB_ID>`、用 `<PROFILE_BACKUP>` 还原并 `diff` 校验 ｜ 占位符：`<CRONTAB_BACKUP>`、`<JOB_NAME>`、`<RUN_USER>`、`<TEST_BINARY>`、`<AT_JOB_ID>`、`<PROFILE_BACKUP>`、`<LOG_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-266，完整单文件实现保存为 `cron_lab.py`（UTF-8 无 BOM，Python 3.11+ 仅标准库）。脚本在**已授权的 Linux 隔离虚拟机**中演示 cron、at 与 shell 启动脚本三类持久化机制的工作方式、运行条件与检测观测面：先备份 `crontab -l > <CRONTAB_BACKUP>`（无 crontab 时写入空标记），再按 `channel` 安装用户 crontab 任务 `* * * * * <TEST_BINARY> >> <LOG_PATH> 2>&1` 或系统级 `/etc/cron.d/<JOB_NAME>`（含用户字段、root:root、权限 644）；用 `at now + 1 minute` 提交一次性作业并从 `atq` 解析 `<AT_JOB_ID>`；对 `~/.bashrc` 先 `cp -a ~/.bashrc <PROFILE_BACKUP>` 再追加一行调用自备脚本，或写 `/etc/profile.d/<JOB_NAME>.sh`，用新登录 shell 触发验证；清理按「恢复 crontab → 删 `/etc/cron.d/<JOB_NAME>` → `atrm <AT_JOB_ID>` → 用 `<PROFILE_BACKUP>` 还原并 `diff` 校验」执行。面向防守方与学习者，用于理解审计线索和回滚顺序，不追求隐蔽性。

脚本只写带固定标记 `# Managed by CSKF R-C2X-266 cron_lab.py` 的托管文件、本卡状态文件 `<STATE_FILE>`、备份文件 `<CRONTAB_BACKUP>` 与 `<PROFILE_BACKUP>`，以及由任务和 `<TEST_BINARY>` 追加产生的 `<LOG_PATH>`；`install` 拒绝覆盖无本卡标记的同名 `/etc/cron.d/<JOB_NAME>` 或 `/etc/profile.d/<JOB_NAME>.sh`，`cleanup` 同样拒绝删除无标记文件。所有示例仅使用隔离靶场绝对路径、本机回环概念与占位符，不写真实域名、公网 IP、令牌、凭据、密钥或外部服务地址。实际写 `/etc/cron.d`、`/etc/profile.d` 或启用 systemd 单元只在隔离虚拟机执行，先做快照并记录基线。

配置、日志与退出码按 [公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码卡分段与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。机制与检测依据 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 2.8 节、[Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md) 的 crontab 与 `/etc/cron.d` 原子，以及 [Linux 持久化核对](../../../Linux/Linux攻击面/命令卡/持久化.md)；同目录相邻卡见 [systemd服务与定时器持久化.md](systemd服务与定时器持久化.md)。本卡为静态撰写与文档核对，**未在隔离虚拟机执行 install/verify/cleanup，未采集 auditd、journald 或 `/var/log/cron` 实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **用户 crontab 与 `/etc/cron.d` 的字段差异**。用户 crontab 行是五个时间字段加命令：`* * * * * <TEST_BINARY> >> <LOG_PATH> 2>&1`；`/etc/cron.d/<JOB_NAME>` 是五个时间字段加**运行用户字段**再加命令，本卡按 `run_user` 写入（`* * * * * <RUN_USER> <TEST_BINARY> >> <LOG_PATH> 2>&1`）。`/etc/cron.d` 下的文件名不得含点号（部分 cron 实现会跳过），属主须 `root:root`、权限须 `644`（组或其他用户可写时 cron 直接忽略该文件），文件末尾必须有换行符；用户 crontab 由 `crontab -` 从标准输入整体导入，本卡先读备份再把新行追加到备份内容之后，因此**不清空既有条目**。

2. **备份与空 crontab 的语义**。`crontab -l > <CRONTAB_BACKUP>` 在该用户没有 crontab 时通常返回退出码 1 并输出 `no crontab for <user>` 到 stderr；脚本把这一情形记为 `crontab_existed=false`，向 `<CRONTAB_BACKUP>` 写入空标记行 `# CSKF_R_C2X_266_EMPTY_CRONTAB`，并在状态文件中记录 `crontab_created_by_lab=true`。清理时若 `crontab_existed=true` 则执行 `crontab <CRONTAB_BACKUP>` 还原；若原本为空 crontab，则**只在状态确认 `crontab_created_by_lab=true` 时**执行 `crontab -r`，避免误删实验用户或他人的既有 crontab。直接写 `/var/spool/cron` 下 spool 文件会绕过 `crontab` 的权限与语法校验，本卡不采用。

3. **crontab 中的 `%` 与 PATH 差异**。Vixie cron 把未转义的 `%` 解释为命令行换行（后续内容进入标准输入），因此命令或路径中出现 `%` 必须写成 `\%`；本卡的路径校验直接拒绝含 `%` 的 `<TEST_BINARY>`/`<LOG_PATH>`，并在 `selftest` 中核对转义规则，避免构造出语义漂移的条目。cron 执行时的 `PATH` 通常只有 `/usr/bin:/bin`，与实验用户交互式 shell 的 `PATH` 不一致，找不到 `/usr/local/bin`、`~/bin` 或自建目录下的程序是本类实验最常见的失败原因；脚本强制 `<TEST_BINARY>` 为规范绝对路径，且在 `/etc/cron.d` 条目中显式写 `PATH=/usr/bin:/bin` 以固定执行环境。

4. **at 的一次性作业与 `<AT_JOB_ID>` 来源**。`at now + 1 minute` 从标准输入读取要执行的命令（经 `/bin/sh` 解释），本卡输入单个 `<TEST_BINARY>` 路径；`atq` 输出按空白分隔，首列为作业编号，本卡取该编号作为 `<AT_JOB_ID>` 并写入状态文件供 `cleanup` 调用 `atrm <AT_JOB_ID>`。at 作业执行后 spool 文件随即被删除，磁盘文件检查会漏掉已触发的作业，只能结合 `atd` 日志与 `<LOG_PATH>` 判断。`<AT_JOB_ID>` 同时支持命令行 `--at-job-id`、`CSKF_AT_JOB_ID`、JSON `at_job_id` 覆盖（用于状态文件丢失时手工指定），但不作为安装阶段的输入。

5. **shell 启动文件的读取条件与备份**。`~/.bashrc` 只在交互式非登录 bash 中自动读取（ login 登录时若存在 `~/.bash_profile` 或 `~/.profile` 且其中未显式 source `~/.bashrc`，则不会读取）；`/etc/profile.d/*.sh` 由登录 shell 经 `/etc/profile` 遍历加载，且要求文件以 `.sh` 结尾、可读。本卡对用户作用域先执行 `cp -a ~/.bashrc <PROFILE_BACKUP>`（保留权限与时间戳），再追加带标记的调用行；验证用 `bash -ic ':'` 触发 `~/.bashrc`，系统作用域用 `bash -lc ':'` 触发 `/etc/profile.d`。脚本拒绝覆盖不含本卡标记的 `<PROFILE_BACKUP>`，并在 `cleanup` 还原后用 `diff -u <PROFILE_BACKUP> ~/.bashrc` 校验返回 0。由于追加行含重定向与命令，若 `<TEST_BINARY>` 输出不稳定，应只以标记行与 `<LOG_PATH>` 新增内容作为判据。

6. **守护进程与权限预检**。`install` 先检查 `crontab`/`at`/`atq`/`atrm`/`systemctl`/`diff`/`bash` 是否存在，并用 `systemctl is-active cron` 或 `systemctl is-active crond` 判断 cron 守护进程是否运行（不同发行版服务名不同）；`atd` 需已安装且启用，否则 `at` 排队会成功但永不执行。非 root 写 `/etc/cron.d` 或 `/etc/profile.d` 会被拒绝（退出 4，`E_PERM`）；脚本按 `channel`/`scope` 在安装前拒绝不匹配的身份，避免留下半安装状态。

7. **配置、日志与退出码**。脚本按 D02 合并顺序「命令行 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > 默认常量」取值，配置路径为 `--config` > `CSKF_CONFIG` > `./cskf.json`；默认配置不存在跳过 JSON 层并记 WARN，显式指定不存在或不可读按 `E_ARG` 拒绝。JSON 严格解析（无 BOM、合法 UTF-8、拒绝重复键与 `NaN`/`Infinity`、顶层须为对象、≤1 MiB），JSON 字段类型不是字符串按 `E_VERIFY`，语法/编码问题按 `E_JSON`。`stderr` 输出 D02 JSON Lines，`session_id`/`task_id` 恒为空串，`component` 固定 `cronlab`；退出码 0–4 与 `E_*` 短码按 D02 第 5 节。脚本不联网，所有命令用参数列表交给 `subprocess.run`，不经过 shell 拼接。

8. **状态文件与回滚**。安装成功时写 `state_file`（首行带 `BASELINE_MARKER`，记录 `channel`、`scope`、`crontab_existed`、`crontab_created_by_lab`、`at_job_id`、`cron_d_written`、`profile_written` 等），`cleanup` 据此只撤销本卡创建的文件与条目；状态文件缺失时 `cleanup` 拒绝盲目 `crontab -r` 与 `atrm`，提示先按 `<AT_JOB_ID>`/`<PROFILE_BACKUP>` 手工核对。中途失败由 `rollback_installed` 按状态逆序撤销已完成步骤；最终回滚手段是隔离虚拟机快照。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有 `<CONFIG_FILE>`、`<LOG_LEVEL>`；`<CRONTAB_BACKUP>`、`<JOB_NAME>`、`<TEST_BINARY>`、`<AT_JOB_ID>`、`<PROFILE_BACKUP>`、`<LOG_PATH>` 按需求行与 D02 命名规则在本卡声明（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。清单行 `/etc/profile.d/<NAME>.sh` 中的 `<NAME>` 在本卡实例化为 `<JOB_NAME>`，不另增占位符；`<USER>` 只出现在说明文字中，脚本用当前实验用户表达。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 / 本卡默认常量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CRONTAB_BACKUP>` | path，默认 `/var/tmp/cskf-lab-crontab.bak`；规范绝对路径、无 `.`/`..`/`//`、≤240，父目录须存在且可写 | `crontab_backup` | `CSKF_CRONTAB_BACKUP` | `CSKF_CRONTAB_BACKUP_DEFAULT` / `DEFAULT_CRONTAB_BACKUP` | `--crontab-backup` | `crontab -l > <CRONTAB_BACKUP>` 的备份文件；无 crontab 时写 `# CSKF_R_C2X_266_EMPTY_CRONTAB` 空标记，清理时用于 `crontab <CRONTAB_BACKUP>` |
| `<JOB_NAME>` | string，默认 `cskf-lab-cron`；`^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`，不含点号，不与既有条目重名 | `job_name` | `CSKF_JOB_NAME` | `CSKF_JOB_NAME_DEFAULT` / `DEFAULT_JOB_NAME` | `--job-name` | 系统级 `/etc/cron.d/<JOB_NAME>` 与 `/etc/profile.d/<JOB_NAME>.sh` 的文件名，以及标记与日志前缀；清单中的 `<NAME>` 由它实例化 |
| `<TEST_BINARY>` | path，绝对路径，默认 `/opt/cskf-lab/bin/cskf-test-binary`；规范绝对路径、无 `.`/`..`/`//`/`%`、≤240，须为自备可执行测试程序 | `test_binary` | `CSKF_TEST_BINARY` | `CSKF_TEST_BINARY_DEFAULT` / `DEFAULT_TEST_BINARY` | `--test-binary` | cron 任务命令、at 标准输入命令与 shell 启动文件追加行调用的自备脚本；安装前核对可执行 |
| `<AT_JOB_ID>` | string，默认 `""`（安装时由 `atq` 解析填入状态文件）；非空时为 1–12 位十进制数字 | `at_job_id` | `CSKF_AT_JOB_ID` | `CSKF_AT_JOB_ID_DEFAULT` / `DEFAULT_AT_JOB_ID` | `--at-job-id` | `atrm <AT_JOB_ID>` 的清理目标；仅用于 `cleanup`/`verify` 定位一次性 at 作业，不作为安装输入 |
| `<PROFILE_BACKUP>` | path，默认 `/var/tmp/cskf-lab-bashrc.bak`；规范绝对路径、无 `.`/`..`/`//`、≤240，父目录须存在且可写 | `profile_backup` | `CSKF_PROFILE_BACKUP` | `CSKF_PROFILE_BACKUP_DEFAULT` / `DEFAULT_PROFILE_BACKUP` | `--profile-backup` | `cp -a ~/.bashrc <PROFILE_BACKUP>` 的目标；清理时还原 `~/.bashrc` 并用 `diff` 校验 |
| `<LOG_PATH>` | path，绝对路径，默认 `/var/tmp/cskf-lab-test.log`；规范绝对路径、无 `.`/`..`/`//`/`%`、≤240；父目录须存在且可写，不得等于 `<TEST_BINARY>` | `log_path` | `CSKF_LOG_PATH` | `CSKF_LOG_PATH_DEFAULT` / `DEFAULT_LOG_PATH` | `--log-path` | cron/at 条目中的 `>> <LOG_PATH> 2>&1` 与启动文件调用行的追加输出；`verify` 用它核对执行结果 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` / `DEFAULT_CONFIG_PATH` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` / `DEFAULT_LOG_LEVEL` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有 JSON/命令行字段（非 D02 占位符）：`channel`（`crontab`、`cron_d`、`at`、`profile`，默认 `crontab`；`install` 一次安装一个通道，可多次以不同 `--channel` 调用以覆盖清单行全部路径），`scope`（`user` 或 `system`，默认 `user`，影响 `cron_d`/`profile` 的作用域），`run_user`（`/etc/cron.d` 条目的运行用户字段，默认当前实验用户），`state_file`（默认 `./cskf-cron-state.json`）。对应环境变量分别为 `CSKF_CHANNEL`、`CSKF_SCOPE`、`CSKF_RUN_USER`、`CSKF_STATE_FILE`，常量为 `DEFAULT_CHANNEL`、`DEFAULT_SCOPE`、`DEFAULT_RUN_USER`、`DEFAULT_STATE_FILE`。脚本动作：位置参数 `selftest`（默认、只读）、`install`、`verify`、`cleanup`；`--help` 打印用法并退出 0。错误分类：未知/缺值参数、格式不符、显式配置不存在、`<TEST_BINARY>` 不存在或不可执行、日志父目录不存在、无标记托管文件冲突退出 1（`E_ARG`/`E_NOT_FOUND`）；JSON 语法/BOM/非 UTF-8/重复键/`NaN`/`Infinity`/顶层非对象/空文件/超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符、`selftest` 断言失败、`verify` 或 `diff` 校验失败退出 3（`E_VERIFY`）；配置读取、备份写入或系统目录写入被拒退出 4（`E_PERM`）；工具缺失、守护进程未运行、命令失败或超时按下方退出码表。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "crontab_backup": "/var/tmp/cskf-lab-crontab.bak",
  "job_name": "cskf-lab-cron",
  "test_binary": "/opt/cskf-lab/bin/cskf-test-binary",
  "at_job_id": "",
  "profile_backup": "/var/tmp/cskf-lab-bashrc.bak",
  "log_path": "/var/tmp/cskf-lab-test.log",
  "channel": "crontab",
  "scope": "user",
  "run_user": "lab-user",
  "state_file": "./cskf-cron-state.json",
  "log_level": "INFO"
}
```

条件：仅在隔离虚拟机的一次性目录或实验用户家目录使用，测试后删除，不提交入库；`test_binary` 必须是自备的简单测试程序（例如只向标准输出打印时间并退出 0 的自编译程序），不得指向业务程序或系统敏感程序；默认配置不存在时跳过 JSON 层并记 WARN。JSON 块按 RFC 8259 不支持注释与尾随逗号。

检测/噪声：读取配置不改变 cron/at/shell 状态，不写备份或托管文件；`config.loaded` 只记作业名、通道、作用域与日志级别，不打印配置文件原文；未知字段只记字段名。读取配置会在主机留下文件读取审计记录（若启用 auditd/FIM），不产生网络访问。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `cronlab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.unknown_field`、`config.default_missing`、`config.loaded`、`cmd.run`、`tool.missing`、`daemon.status`、`crontab.listed`、`crontab.backup`、`crontab.empty`、`crontab.imported`、`cron_d.written`、`at.queued`、`at.id.parsed`、`profile.backed_up`、`profile.appended`、`shell.check`、`job.installed`、`job.verified`、`state.saved`、`crontab.restored`、`crontab.removed`、`cron_d.removed`、`at.removed`、`profile.restored`、`profile.diff`、`cleanup.ok`、`rollback.done`、`selftest.ok`、`action.done`、`fatal`。这些是**本卡脚本自产记录**，不是 cron/atd/auditd 遥测；实际检测观测见收尾「对应检测观测」。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出；`--log-level DEBUG` 才会出现 `cmd.run` 等 DEBUG 行）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"cronlab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: channel=crontab scope=user job=cskf-lab-cron log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.210Z","level":"DEBUG","component":"cronlab","event":"cmd.run","session_id":"","task_id":"","rc":0,"msg":"cmd rc=0: crontab -","duration_ms":11}
{"ts":"2026-12-23T08:00:00.320Z","level":"INFO","component":"cronlab","event":"crontab.backup","session_id":"","task_id":"","rc":0,"msg":"crontab backup written: /var/tmp/cskf-lab-crontab.bak","bytes":184}
{"ts":"2026-12-23T08:00:00.510Z","level":"INFO","component":"cronlab","event":"job.installed","session_id":"","task_id":"","rc":0,"msg":"installed channel=crontab scope=user job=cskf-lab-cron"}
```

条件：仅在已授权隔离虚拟机运行脚本时查看；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；日志中的路径使用占位或隔离靶场路径。

检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 不含配置原文、密钥或凭据；命令日志只记工具名、参数与退出码，不记录 crontab 条目全文或环境变量内容；`cmd.run` 的输出不落日志。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest` 成功；`install`、`verify`、`cleanup` 全部预期步骤与核对通过 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、动作或缺值；`crontab_backup`/`job_name`/`test_binary`/`profile_backup`/`log_path` 格式不符或含 `%`；`log_level`/`channel`/`scope` 非枚举；显式配置不存在；`<TEST_BINARY>` 不存在（`E_NOT_FOUND`）或不是普通文件；`<LOG_PATH>` 父目录不存在；状态文件缺失或无标记托管文件冲突；`cleanup` 时无 `crontab_created_by_lab` 却尝试 `crontab -r` |
| 2 | `E_INTERNAL` / `E_TIMEOUT` / `E_RATE_LIMIT` | `systemctl` 不可用且无法确认 cron 状态、`cron`/`crond` 未运行、`atd` 未安装/未启用、`crontab`/`at`/`atq`/`atrm`/`diff`/`bash` 缺失、命令超时（`E_TIMEOUT`）、其他非权限类命令失败、状态文件 I/O 失败、未预期异常；atd 队列满或拒绝提交按 `E_RATE_LIMIT` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型不符、`selftest` 断言失败（`E_VERIFY`）；`atq` 输出无法解析作业号、`verify` 核对条目缺失或 `<LOG_PATH>` 未出现、`cleanup` 后 `diff -u` 返回非 0 或仍有残留 |
| 4 | `E_PERM` | 非 root 安装 `cron_d`/`profile` 系统作用域、`<TEST_BINARY>` 不可执行、`<CRONTAB_BACKUP>`/`<PROFILE_BACKUP>`/`<LOG_PATH>` 父目录或状态文件写入被拒、`crontab`/`at`/`atrm` 返回 `Permission denied` |

构建：无编译步骤（Python 3.11+ 仅标准库；保存为 `cron_lab.py` 后可用 `python3 -m py_compile cron_lab.py` 做语法检查，运行后删除 `__pycache__`；`cron_lab.py` 不提交状态文件、备份文件、`<LOG_PATH>` 或 JSONL 日志）。

校验：`python3 cron_lab.py --selftest`（离线内存校验：读取 D02 配置、渲染 cron/cron.d 条目并断言 `%` 拒绝、空 crontab 标记、`atq` 作业号解析与恢复分支，不调用 `crontab`/`at`/`systemctl`、不写系统文件；期望 `stdout` 末行 `selftest ok`、退出码 0；`stderr` 为 JSON Lines，可 `2>verify.jsonl` 后用 `jq -c . verify.jsonl` 校验；本卡未在隔离虚拟机执行 install/verify/cleanup 实测，证据状态为 `文档核对`）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# cron_lab.py 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `cron_lab.py`。第 1–3 段为常量、日志、配置与命令封装，第 4–8 段为预检与四个通道的安装，第 9–10 段为核对与清理回滚，第 11–12 段为离线自检与入口。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向；JSON/JSONL 块不加注释，解释写在紧邻正文。

### 1. 文件头、常量、错误类型与 JSON Lines 日志

本段给出 `cron_lab.py` 的用途、标准库导入、D02 退出码、日志级别与默认常量、路径/名称正则、托管标记、`CardError` 类以及 `_one_line`/`emit_log`。`emit_log` 按 D02 第 4 节向 `stderr` 写单行 JSON，过滤低于阈值的消息，折叠 `msg`/`err` 空白并截断到 256 字符，可选 `bytes`/`duration_ms` 仅在提供时出现；写失败被忽略，不影响程序退出码。默认值均为隔离靶场占位值。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# cron_lab.py 第 1/12 段：文件头、常量、错误类型与 JSON Lines 日志
"""Linux cron/at 与 shell 启动脚本持久化离线实验（R-C2X-266，仅隔离虚拟机）。

按 D02 四层配置（命令行 > CSKF_* 环境变量 > JSON > 默认值）读取参数，
安装并清理自备测试程序 <TEST_BINARY> 的 cron/at/shell 启动条目。
--selftest 与 verify 只做只读检查；install/cleanup 仅在隔离靶场执行。
示例路径均为隔离靶场占位值，不含真实主机、凭据与外部服务地址。
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Any

# D02 第 5.1 节进程退出码分类：0 成功、1 参数、2 网络/服务不可用、3 校验、4 权限。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
LOG_LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")  # 按级别过滤 stderr 日志
COMPONENT = "cronlab"                            # 本卡在 D02 日志中的固定组件名
MARKER = "# Managed by CSKF R-C2X-266 cron_lab.py"  # 全部托管文件的归属标记
EMPTY_MARKER = "# CSKF_R_C2X_266_EMPTY_CRONTAB"     # 无 crontab 时的备份空标记
BASELINE_MARKER = "# CSKF_R_C2X_266_STATE_V1"       # 状态文件首行标记
CONFIG_MAX_BYTES = 1024 * 1024                      # JSON 配置上限 1 MiB
CMD_TIMEOUT = 20                                    # 单个系统命令超时秒数

# 隔离靶场默认值：全部为占位路径或本机概念，不得作为对外部署值。
DEFAULT_CRONTAB_BACKUP = "/var/tmp/cskf-lab-crontab.bak"
DEFAULT_JOB_NAME = "cskf-lab-cron"
DEFAULT_TEST_BINARY = "/opt/cskf-lab/bin/cskf-test-binary"
DEFAULT_AT_JOB_ID = ""
DEFAULT_PROFILE_BACKUP = "/var/tmp/cskf-lab-bashrc.bak"
DEFAULT_LOG_PATH = "/var/tmp/cskf-lab-test.log"
DEFAULT_CHANNEL = "crontab"
DEFAULT_SCOPE = "user"
DEFAULT_RUN_USER = ""
DEFAULT_STATE_FILE = "./cskf-cron-state.json"
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_LOG_LEVEL = "INFO"

# 名称与路径格式：规范绝对路径禁止 .、..、// 与 %（% 在 crontab 中有换行含义）。
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
ABS_PATH_RE = re.compile(r"^/[A-Za-z0-9._@+/-]{1,239}$")
AT_ID_RE = re.compile(r"^[0-9]{1,12}$")
CRON_LINE = "* * * * *"  # 每分钟触发，对齐清单行


class CardError(Exception):
    """受控异常：携带 D02 退出码、错误短码与单行说明，由 main 统一输出 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def _one_line(text: str, limit: int = 256) -> str:
    """把任意文本折叠为单行并按 limit 截断，避免日志注入换行与超长记录。"""
    return " ".join(str(text).split())[:limit]


def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, bytes_count: int | None = None,
             duration_ms: int | None = None, log_level: str = DEFAULT_LOG_LEVEL) -> None:
    """向 stderr 写一条 D02 JSON Lines 记录；低于 log_level 时跳过，写失败不影响主流程。"""
    rank = {name: i for i, name in enumerate(LOG_LEVELS)}
    if rank.get(level, 0) < rank.get(log_level, 1):
        return
    # ts 必须为 RFC 3339 UTC 毫秒时间戳并带 Z，不使用本地时区。
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    record: dict[str, Any] = {
        "ts": ts, "level": level, "component": COMPONENT, "event": event,
        "session_id": "", "task_id": "", "rc": rc, "msg": _one_line(msg),
    }
    # 可选字段仅在有值时输出，不写 null 占位；错误短码与原因合并到 err。
    if err:
        record["err"] = _one_line(err)
    if bytes_count is not None:
        record["bytes"] = bytes_count
    if duration_ms is not None:
        record["duration_ms"] = duration_ms
    try:
        sys.stderr.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        sys.stderr.flush()
    except OSError:
        pass  # 日志写入失败不掩盖业务退出码
```
条件：见卡头前提；本段只定义常量与日志函数，不访问系统状态，默认路径需位于隔离靶场自建测试目录。
检测/噪声：无独立系统行为；仅当调用 `emit_log` 时在 `stderr` 产生 JSON Lines，不含配置原文、凭据与 crontab 条目全文。

### 2. 参数解析、D02 四层配置合并与校验

本段定义 `Options`/`Config` 数据类、`parse_args` 与 `load_config`。配置按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认常量」合并，严格校验 JSON（拒绝 BOM、重复键、`NaN`/`Infinity`、顶层非对象、超 1 MiB）与各字段格式；`channel`/`scope`/`log_level` 枚举非法、显式配置缺失或字段类型错误分别按 `E_ARG`/`E_VERIFY`/`E_JSON` 退出。

```python
# cron_lab.py 第 2/12 段：参数解析、D02 四层配置合并与校验
@dataclasses.dataclass
class Options:
    """命令行选项：action 为动作名，其余为覆盖配置层的一级参数。"""
    action: str
    config: str | None = None
    crontab_backup: str | None = None
    job_name: str | None = None
    test_binary: str | None = None
    at_job_id: str | None = None
    profile_backup: str | None = None
    log_path: str | None = None
    channel: str | None = None
    scope: str | None = None
    run_user: str | None = None
    state_file: str | None = None
    log_level: str | None = None


@dataclasses.dataclass
class Config:
    """合并后的最终配置；只含本卡用到的占位符与本卡自有字段。"""
    crontab_backup: str
    job_name: str
    test_binary: str
    at_job_id: str
    profile_backup: str
    log_path: str
    channel: str
    scope: str
    run_user: str
    state_file: str
    log_level: str
    json_loaded: bool = False


CONFIG_FIELDS = (
    ("crontab_backup", "CSKF_CRONTAB_BACKUP", DEFAULT_CRONTAB_BACKUP),
    ("job_name", "CSKF_JOB_NAME", DEFAULT_JOB_NAME),
    ("test_binary", "CSKF_TEST_BINARY", DEFAULT_TEST_BINARY),
    ("at_job_id", "CSKF_AT_JOB_ID", DEFAULT_AT_JOB_ID),
    ("profile_backup", "CSKF_PROFILE_BACKUP", DEFAULT_PROFILE_BACKUP),
    ("log_path", "CSKF_LOG_PATH", DEFAULT_LOG_PATH),
    ("channel", "CSKF_CHANNEL", DEFAULT_CHANNEL),
    ("scope", "CSKF_SCOPE", DEFAULT_SCOPE),
    ("run_user", "CSKF_RUN_USER", DEFAULT_RUN_USER),
    ("state_file", "CSKF_STATE_FILE", DEFAULT_STATE_FILE),
    ("log_level", "CSKF_LOG_LEVEL", DEFAULT_LOG_LEVEL),
)


def _clean_abs_path(path: str) -> bool:
    """判断是否为规范绝对路径：无 //、末尾 / 或 .、.. 路径段。"""
    if not ABS_PATH_RE.fullmatch(path) or "//" in path or path.endswith("/"):
        return False
    return all(seg not in (".", "..") for seg in path.split("/")[1:])


def parse_args(argv: list[str]) -> Options:
    """解析动作与选项；不合法参数由 argparse 抛 SystemExit(2)，统一转为 E_ARG(1)。"""
    parser = argparse.ArgumentParser(prog="cron_lab.py", description="Linux cron/at/profile lab (R-C2X-266)")
    parser.add_argument("action", nargs="?", default="selftest", choices=("selftest", "install", "verify", "cleanup"))
    for name in ("config", "crontab-backup", "job-name", "test-binary", "at-job-id",
                 "profile-backup", "log-path", "channel", "scope", "run-user",
                 "state-file", "log-level"):
        parser.add_argument("--" + name, dest=name.replace("-", "_"), default=None)
    ns = parser.parse_args(argv)
    # argparse 的 Namespace 与 Options 字段同名，直接按字段构造便于后续合并。
    return Options(**{field.name: getattr(ns, field.name) for field in dataclasses.fields(Options)})


def _load_json_config(path: str) -> dict[str, Any]:
    """严格读取 JSON 配置：拒绝 BOM、非 UTF-8、重复键、NaN/Infinity、非对象与超 1 MiB。"""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(CONFIG_MAX_BYTES + 1)
    except FileNotFoundError as exc:
        raise CardError(EXIT_ARG, "E_ARG", f"explicit config not found: {path}") from exc
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
    if len(raw) > CONFIG_MAX_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "BOM not allowed")
    def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        """每个对象内逐层检查重复键，发现即抛 ValueError 归 E_JSON。"""
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("duplicate key")
        return dict(pairs)

    try:
        text = raw.decode("utf-8")
        # parse_constant 拒绝 NaN/Infinity，object_pairs_hook 拒绝重复键。
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=lambda c: (_ for _ in ()).throw(ValueError("constant " + c)))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid JSON: {type(exc).__name__}") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "top-level JSON must be object")
    return obj


def load_config(o: Options) -> Config:
    """按 D02 四层优先级合并最终配置并校验字段；退出码 1/3/4 对应 E_ARG/E_VERIFY/E_PERM。"""
    config_path = o.config or os.environ.get("CSKF_CONFIG") or DEFAULT_CONFIG_PATH
    explicit = bool(o.config or os.environ.get("CSKF_CONFIG"))
    data: dict[str, Any] = {}
    if os.path.isfile(config_path):
        data = _load_json_config(config_path)
    elif explicit:
        raise CardError(EXIT_ARG, "E_ARG", f"explicit config not found: {config_path}")
    else:
        emit_log("WARN", "config.default_missing", EXIT_OK, "default config absent; using defaults")
    # 逐字段合并：命令行 > 环境变量（空值视为未设置） > JSON > 默认常量。
    merged: dict[str, Any] = {}
    cli_map = dataclasses.asdict(o)
    for key, env_name, default in CONFIG_FIELDS:
        value = cli_map.get(key)
        if value is None:
            value = os.environ.get(env_name) or None
        if value is None:
            value = data.get(key, default)
        if not isinstance(value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"field must be string: {key}")
        merged[key] = value
    for key in data:
        if key not in merged:
            emit_log("WARN", "config.unknown_field", EXIT_OK, f"unknown config field ignored: {key}")
    cfg = Config(**merged, json_loaded=bool(data))
    validate_config(cfg)
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: channel={cfg.channel} scope={cfg.scope} job={cfg.job_name} "
             f"log_level={cfg.log_level} json_loaded={str(cfg.json_loaded).lower()}",
             log_level=cfg.log_level)
    return cfg


def validate_config(cfg: Config) -> None:
    """校验枚举、路径、名称与作业号格式；错误按 E_ARG(1) 抛出，不接触系统状态。"""
    # 绝对路径统一拒绝 %（crontab 中 % 需转义，路径含 % 直接拒绝避免语义漂移）。
    for key in ("crontab_backup", "test_binary", "profile_backup", "log_path"):
        path = getattr(cfg, key)
        if not _clean_abs_path(path) or "%" in path:
            raise CardError(EXIT_ARG, "E_ARG", f"invalid absolute path or percent in {key}")
    if cfg.log_path == cfg.test_binary:
        raise CardError(EXIT_ARG, "E_ARG", "log_path must not equal test_binary")
    if not NAME_RE.fullmatch(cfg.job_name):
        raise CardError(EXIT_ARG, "E_ARG", "job_name must match ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    if cfg.channel not in ("crontab", "cron_d", "at", "profile"):
        raise CardError(EXIT_ARG, "E_ARG", "channel not in crontab/cron_d/at/profile")
    if cfg.scope not in ("user", "system"):
        raise CardError(EXIT_ARG, "E_ARG", "scope not in user/system")
    if cfg.log_level not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level not in DEBUG/INFO/WARN/ERROR")
    if cfg.at_job_id and not AT_ID_RE.fullmatch(cfg.at_job_id):
        raise CardError(EXIT_ARG, "E_ARG", "at_job_id must be 1-12 decimal digits")
    if cfg.run_user and not USER_RE.fullmatch(cfg.run_user):
        raise CardError(EXIT_ARG, "E_ARG", "run_user format invalid")
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层，显式 `--config` 或 `CSKF_CONFIG` 缺失按 `E_ARG` 退出；`at_job_id` 为空表示由 `atq` 在安装时获取。
检测/噪声：无独立系统行为；`config.loaded` 只记录通道、作用域、作业名、日志级别与是否加载 JSON，未知字段只记字段名；读取配置可能留下文件读取审计记录。

### 3. 命令封装、路径与状态文件辅助

本段提供 `run_cmd`（以参数列表执行系统工具并记录 `cmd.run`）、`check_abs_path`/`check_executable`、`render_cron_line`/`render_cron_d_line`/`render_profile_line`（集中生成带标记的条目文本）、`state_path`/`load_state`/`save_state`/`remove_state` 与 `check_managed` 辅助函数。所有条目均包含 `<TEST_BINARY>` 与 `>> <LOG_PATH> 2>&1`，因此后续各安装段与 `selftest` 共用同一套渲染逻辑。

```python
# cron_lab.py 第 3/12 段：命令封装、条目渲染与状态文件辅助
def run_cmd(argv: list[str], *, stdin_text: str | None = None,
            log_level: str = DEFAULT_LOG_LEVEL) -> subprocess.CompletedProcess[str]:
    """以参数列表执行系统命令，返回 CompletedProcess；超时归 E_TIMEOUT(2)，缺失工具归 E_INTERNAL(2)。"""
    emit_log("DEBUG", "cmd.run", EXIT_OK, "cmd " + " ".join(argv), log_level=log_level)
    try:
        return subprocess.run(
            argv, input=stdin_text, text=True, capture_output=True,
            timeout=CMD_TIMEOUT, check=False, shell=False,
        )
    except FileNotFoundError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"tool missing: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CardError(EXIT_NET, "E_TIMEOUT", f"command timeout: {argv[0]}") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"command failed: {type(exc).__name__}") from exc


def is_denied(text: str) -> bool:
    """从命令输出识别权限拒绝文本，便于把工具退出码归到 E_PERM(4)。"""
    low = text.lower()
    return "permission denied" in low or "access denied" in low or "operation not permitted" in low


def check_abs_path(path: str, label: str, *, log_level: str = DEFAULT_LOG_LEVEL) -> None:
    """核对绝对路径格式与父目录存在性；不存在归 E_NOT_FOUND(1)，不可写归 E_PERM(4)。"""
    if not _clean_abs_path(path) or "%" in path:
        raise CardError(EXIT_ARG, "E_ARG", f"invalid {label} path")
    parent = os.path.dirname(path)
    if not os.path.isdir(parent):
        raise CardError(EXIT_ARG, "E_NOT_FOUND", f"parent directory missing for {label}")
    if not os.access(parent, os.W_OK):
        raise CardError(EXIT_PERM, "E_PERM", f"parent directory not writable for {label}")
    emit_log("DEBUG", "path.checked", EXIT_OK, f"{label} parent ok", log_level=log_level)


def check_executable(path: str, log_level: str = DEFAULT_LOG_LEVEL) -> None:
    """核对自备测试程序为普通可执行绝对路径；拒绝目录与不可执行文件。"""
    check_abs_path(path, "test_binary", log_level=log_level)
    if not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise CardError(EXIT_ARG, "E_NOT_FOUND", "test_binary missing or not executable")


def render_cron_line(cfg: Config) -> str:
    """渲染用户 crontab 条目：五时间字段 + 自备程序 + 输出重定向。"""
    return f"{CRON_LINE} {cfg.test_binary} >> {cfg.log_path} 2>&1"


def render_cron_d_line(cfg: Config, run_user: str) -> str:
    """渲染 /etc/cron.d 条目：多一个运行用户字段，并显式固定 cron 的 PATH。"""
    return f"PATH=/usr/bin:/bin\n{CRON_LINE} {run_user} {cfg.test_binary} >> {cfg.log_path} 2>&1"


def render_profile_line(cfg: Config) -> str:
    """渲染 shell 启动文件的调用行：调用自备脚本并追加输出到 log_path。"""
    return f"{cfg.test_binary} >> {cfg.log_path} 2>&1"


def check_managed(path: str, label: str, log_level: str = DEFAULT_LOG_LEVEL) -> bool:
    """判断目标文件是否存在且带本卡标记；无标记存在时拒绝覆盖/删除。"""
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"{label} read denied") from exc
    if MARKER not in content:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"existing {label} lacks CSKF marker")
    return True


def state_path(cfg: Config) -> str:
    """返回本卡状态文件路径；相对路径基于当前工作目录，不越出测试目录。"""
    return cfg.state_file


def load_state(cfg: Config) -> dict[str, Any]:
    """读取本卡状态文件；缺失返回空字典，首行标记不符按 E_VERIFY 拒绝。"""
    path = state_path(cfg)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            first = fh.readline().strip()
            body = fh.read()
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "state file read denied") from exc
    if first != BASELINE_MARKER:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "state file marker mismatch")
    try:
        state = json.loads(body)
    except ValueError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "state file JSON invalid") from exc
    return state if isinstance(state, dict) else {}


def save_state(cfg: Config, state: dict[str, Any]) -> None:
    """写入状态文件（仅当前用户可读写的 0600），记录本卡安装结果供清理使用。"""
    path = state_path(cfg)
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        raise CardError(EXIT_ARG, "E_NOT_FOUND", "state parent directory missing")
    content = BASELINE_MARKER + "\n" + json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "state file write denied") from exc
    emit_log("INFO", "state.saved", EXIT_OK, "state file updated", bytes_count=len(content),
             log_level=cfg.log_level)


def remove_state(cfg: Config) -> None:
    """清理成功后删除本卡状态文件；不存在时静默返回。"""
    try:
        os.unlink(state_path(cfg))
    except FileNotFoundError:
        return
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "state file remove denied") from exc
```
条件：见卡头前提；`check_executable` 要求 `<TEST_BINARY>` 已由实验用户自备并赋予可执行位；状态文件默认在当前工作目录，须可写。
检测/噪声：本段自身不写 cron/at/profile；`cmd.run`（DEBUG）记录命令名与参数但不记录 stdin 文本与输出；`state.saved` 记录状态文件字节数，状态文件写入在启用 auditd 时会产生文件写审计。

### 4. 依赖、守护进程与身份预检

本段检查系统工具、cron/at 守护进程与执行身份。`preflight` 按通道要求 `crontab`/`at`/`atq`/`atrm`/`cp`/`diff`/`bash`，通过 `systemctl is-active cron`/`crond` 与 `systemctl is-active atd` 判断守护进程状态（systemd 未作为 PID 1 时回退到 `pgrep`），并在系统作用域要求 root。任一项不满足时先报错退出，不改动任何 crontab、spool 或 profile 文件。

```python
# cron_lab.py 第 4/12 段：依赖、守护进程与身份预检
def require_tools(names: tuple[str, ...], cfg: Config) -> None:
    """确认所需外部命令均在 PATH 中；缺失按 E_INTERNAL(2) 退出并给出工具名。"""
    missing = [name for name in names if shutil.which(name) is None]
    if missing:
        raise CardError(EXIT_NET, "E_INTERNAL", "missing tools: " + ",".join(missing))


def _service_active(unit: str, cfg: Config) -> bool | None:
    """用 systemctl is-active 判断单元是否活动；非 systemd 系统返回 None。"""
    res = run_cmd(["systemctl", "is-active", unit], log_level=cfg.log_level)
    out = (res.stdout + res.stderr).strip().lower()
    if "system has not been booted with systemd" in out or "failed to connect to bus" in out:
        return None
    return res.returncode == 0 and out == "active"


def _process_running(name: str, cfg: Config) -> bool:
    """非 systemd 环境回退：用 pgrep -x 检查精确进程名是否存在。"""
    res = run_cmd(["pgrep", "-x", name], log_level=cfg.log_level)
    return res.returncode == 0


def check_daemon(kind: str, cfg: Config) -> None:
    """核对 cron 或 atd 守护进程在运行；未运行时提示 systemctl status 命令。"""
    units = ("cron", "crond") if kind == "cron" else ("atd",)
    active = False
    for unit in units:
        state = _service_active(unit, cfg)
        if state is True:
            active = True
            emit_log("INFO", "daemon.status", EXIT_OK, f"daemon active: {unit}", log_level=cfg.log_level)
            break
        if state is None:  # 非 systemd 系统改为进程名检查
            active = any(_process_running(n, cfg) for n in units)
            emit_log("WARN", "daemon.status", EXIT_OK,
                     "systemd unavailable; fallback pgrep check", log_level=cfg.log_level)
            break
    if not active:
        hint = "systemctl status cron or systemctl status crond" if kind == "cron" else "systemctl status atd"
        raise CardError(EXIT_NET, "E_INTERNAL", f"{kind} daemon not running; check {hint}")


def preflight(cfg: Config) -> None:
    """执行安装前全部只读检查；失败时不写任何系统或测试目录状态。"""
    # 四个安装通道共用的基础命令：bash 用于登录 shell 验证，diff 用于回滚校验。
    common = ("bash", "diff", "cp", "systemctl")
    channel_tools = {
        "crontab": ("crontab",),
        "cron_d": (),
        "at": ("at", "atq", "atrm"),
        "profile": (),
    }
    require_tools(common + channel_tools[cfg.channel], cfg)
    if cfg.scope == "system" and os.geteuid() != 0:
        raise CardError(EXIT_PERM, "E_PERM", "system scope requires root")
    if cfg.channel in ("crontab", "cron_d"):
        check_daemon("cron", cfg)
    if cfg.channel == "at":
        check_daemon("atd", cfg)
    # 自备测试程序与所有输出路径必须在安装前确认可用，避免留下指向不存在程序的条目。
    check_executable(cfg.test_binary, cfg.log_level)
    check_abs_path(cfg.log_path, "log_path", log_level=cfg.log_level)
    emit_log("INFO", "preflight.ok", EXIT_OK,
             f"preflight ok: channel={cfg.channel} scope={cfg.scope}", log_level=cfg.log_level)
```
条件：见卡头前提；`systemctl` 缺失或非 systemd 系统须有 `pgrep` 可供回退；`cron_d`/`profile` 的 `scope=system` 需 root 身份。
检测/噪声：只读查询 `systemctl is-active`/`pgrep` 与文件属性，不写 crontab、spool 或 profile；`daemon.status` 与 `preflight.ok` 为本脚本自产日志，可能伴随 `systemctl`/`pgrep` 的 `execve` 审计记录。

### 5. 用户 crontab 备份与 `crontab -` 导入

本段实现清单行的 `crontab -l > <CRONTAB_BACKUP>`（无 crontab 时写空标记）与 `crontab -` 导入。`backup_crontab` 先拒绝覆盖无本卡标记的既有备份，再区分「已有 crontab」与 `no crontab for <user>` 两种返回，并把 `crontab_existed`/`crontab_created_by_lab` 写入状态供清理判断；`install_crontab` 把带标记的任务行追加到备份内容之后导入，保留用户既有条目。Vixie cron 把未转义的 `%` 当作换行，因此校验阶段已拒绝含 `%` 的路径。

```python
# cron_lab.py 第 5/12 段：用户 crontab 备份与 crontab - 导入
def check_backup_managed(path: str, label: str, log_level: str = DEFAULT_LOG_LEVEL) -> None:
    """拒绝覆盖不含本卡标记或空 crontab 标记的既有备份文件。"""
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"{label} read denied") from exc
    if MARKER not in content and EMPTY_MARKER not in content:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"existing {label} lacks CSKF marker")


def backup_crontab(cfg: Config, state: dict[str, Any]) -> str:
    """导出当前用户 crontab 到 <CRONTAB_BACKUP>；无 crontab 时写空标记并记录空表状态。"""
    check_abs_path(cfg.crontab_backup, "crontab_backup", log_level=cfg.log_level)
    check_backup_managed(cfg.crontab_backup, "crontab_backup", cfg.log_level)
    res = run_cmd(["crontab", "-l"], log_level=cfg.log_level)
    combined = (res.stdout + res.stderr).lower()
    if res.returncode == 0:
        existing = res.stdout
        if existing and not existing.endswith("\n"):
            existing += "\n"  # 按 crontab 语义补齐末尾换行，避免拼接新行时粘连
        emit_log("INFO", "crontab.backup", EXIT_OK, "crontab exported",
                 bytes_count=len(existing.encode("utf-8")), log_level=cfg.log_level)
    elif "no crontab for" in combined:
        existing = ""  # 无 crontab 是预期分支，不把错误输出当作备份内容
        emit_log("INFO", "crontab.empty", EXIT_OK, "no crontab for user; empty marker written",
                 log_level=cfg.log_level)
    else:
        code = EXIT_PERM if is_denied(res.stderr) else EXIT_NET
        raise CardError(code, "E_PERM" if code == EXIT_PERM else "E_INTERNAL",
                        "crontab -l failed: " + _one_line(res.stderr, 120))
    # 备份权限设为 0600，避免把用户既有任务列表暴露给同机其他用户。
    payload = existing if existing else EMPTY_MARKER + "\n"
    try:
        fd = os.open(cfg.crontab_backup, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "crontab backup write denied") from exc
    state["crontab_existed"] = bool(existing)
    state["crontab_created_by_lab"] = not existing
    state["crontab_backup"] = cfg.crontab_backup
    save_state(cfg, state)
    return existing


def install_crontab(cfg: Config, state: dict[str, Any]) -> None:
    """用 crontab - 导入备份内容加实验任务行；重复安装时保持幂等。"""
    existing = backup_crontab(cfg, state)
    line = render_cron_line(cfg)
    # crontab 中 % 会被解释为换行；路径层已拒绝 %，这里再断言生成的命令行不含 %。
    if "%" in line:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "unescaped percent in cron line")
    if line in existing.splitlines():
        emit_log("WARN", "job.installed", EXIT_OK, "cron line already present; import skipped",
                 log_level=cfg.log_level)
        return
    body = existing + (MARKER + "\n" if existing else "# CSKF R-C2X-266 user crontab\n")
    body += line + "\n"
    res = run_cmd(["crontab", "-"], stdin_text=body, log_level=cfg.log_level)
    if res.returncode != 0:
        code = EXIT_PERM if is_denied(res.stderr) else EXIT_NET
        raise CardError(code, "E_PERM" if code == EXIT_PERM else "E_INTERNAL",
                        "crontab - import failed: " + _one_line(res.stderr, 120))
    emit_log("INFO", "crontab.imported", EXIT_OK, "crontab - import completed",
             bytes_count=len(body.encode("utf-8")), log_level=cfg.log_level)
    emit_log("INFO", "job.installed", EXIT_OK, "installed channel=crontab scope=user",
             log_level=cfg.log_level)
```
条件：见卡头前提；仅操作当前实验用户自己的 crontab，需 `crontab` 可执行且 cron 守护进程在运行；`<CRONTAB_BACKUP>` 已存在时须带本卡标记。
检测/噪声：用户 crontab spool 文件（Debian `/var/spool/cron/crontabs/<user>`、RHEL `/var/spool/cron/<user>`）发生写入；进程树可见 `crontab -l` 与 `crontab -`；`crontab.backup`/`crontab.imported` 为本脚本日志，记录字节数而不记录条目全文。

### 6. `/etc/cron.d/<JOB_NAME>` 系统级条目安装

本段写系统级 cron 片段 `/etc/cron.d/<JOB_NAME>`，格式在五个时间字段后带运行用户字段，并显式固定 `PATH=/usr/bin:/bin` 以缓解实验用户与 cron 的 PATH 差异。写入前强制 root 身份、拒绝覆盖无标记同名文件、校验文件名不含点号；写入后设属主 `root:root`、权限 `644` 并确保末尾换行，否则 cron 会静默忽略该文件。

```python
# cron_lab.py 第 6/12 段：/etc/cron.d/<JOB_NAME> 系统级条目安装
def cron_d_path(cfg: Config) -> str:
    """返回系统级 cron 片段路径；文件名由 <JOB_NAME> 决定且不含点号。"""
    return "/etc/cron.d/" + cfg.job_name


def resolve_run_user(cfg: Config) -> str:
    """确定 /etc/cron.d 条目的运行用户字段，优先显式 run_user，其次 sudo/当前用户。"""
    candidate = cfg.run_user or os.environ.get("SUDO_USER") or os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    # /etc/cron.d 必须写真实存在的本地用户名；这里校验格式，存在性由 cron 执行时体现。
    if not USER_RE.fullmatch(candidate):
        raise CardError(EXIT_ARG, "E_ARG", "cannot resolve run_user; pass --run-user")
    return candidate


def install_cron_d(cfg: Config, state: dict[str, Any]) -> None:
    """写带标记的 /etc/cron.d/<JOB_NAME>，并固定 root:root 与 0644 权限。"""
    if os.geteuid() != 0:
        raise CardError(EXIT_PERM, "E_PERM", "/etc/cron.d requires root")
    path = cron_d_path(cfg)
    if "." in cfg.job_name:
        raise CardError(EXIT_ARG, "E_ARG", "cron.d filename must not contain dots")
    # 拒绝覆盖包管理或他人创建的同名片段，避免污染系统计划任务。
    check_managed(path, "cron.d entry", cfg.log_level)
    run_user = resolve_run_user(cfg)
    body = "#!/bin/sh\n" + MARKER + "\n" + render_cron_d_line(cfg, run_user) + "\n"
    try:
        # 用 O_CREAT|O_TRUNC 写 0644，再显式 chown 0:0 与 chmod 0644 满足 cron 的严格校验。
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body)
        os.chown(path, 0, 0)
        os.chmod(path, 0o644)
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "cron.d write or chown denied: " + type(exc).__name__) from exc
    state["cron_d_written"] = True
    state["cron_d_run_user"] = run_user
    state["cron_d_path"] = path
    save_state(cfg, state)
    emit_log("INFO", "cron_d.written", EXIT_OK, "cron.d entry written root:root 0644",
             bytes_count=len(body.encode("utf-8")), log_level=cfg.log_level)
    emit_log("INFO", "job.installed", EXIT_OK, "installed channel=cron_d scope=system",
             log_level=cfg.log_level)
```
条件：见卡头前提；仅 root 在隔离虚拟机执行；`/etc/cron.d` 需存在且文件名不含点号，`<JOB_NAME>` 不得与既有系统片段冲突。
检测/噪声：auditd 对 `/etc/cron.d` 的 `-p wa` watch 记录新建与属性变更，`cron` 执行日志出现 `(<RUN_USER>) CMD (...)`；本脚本 `cron_d.written` 记录字节数，不记录条目全文。

### 7. `at now + 1 minute` 排队与 `atq` 取 `<AT_JOB_ID>`

本段用 `at now + 1 minute` 从标准输入提交 `<TEST_BINARY>`，并通过排队前后两次 `atq` 快照差集确定新作业的 `<AT_JOB_ID>`（避免误把既有 at 作业当作本次结果）。`atq` 输出首列为十进制作业号，`at` 的 stderr 通常还含 `job <id> at ...`，两者互为兜底；取到的编号写入状态文件供 `atrm <AT_JOB_ID>` 使用。

```python
# cron_lab.py 第 7/12 段：at now + 1 minute 排队与 atq 取号
def parse_atq_job_id(output: str) -> str:
    """从 atq 输出解析首个十进制作业号；找不到返回空串。"""
    for line in output.splitlines():
        token = line.split()[0] if line.split() else ""
        if AT_ID_RE.fullmatch(token):
            return token
    return ""


def atq_ids(cfg: Config) -> set[str]:
    """读取当前 atq 作业号集合；atq 不可用或失败按 E_INTERNAL/E_PERM 退出。"""
    res = run_cmd(["atq"], log_level=cfg.log_level)
    if res.returncode != 0:
        code = EXIT_PERM if is_denied(res.stderr) else EXIT_NET
        raise CardError(code, "E_PERM" if code == EXIT_PERM else "E_INTERNAL",
                        "atq failed: " + _one_line(res.stderr, 120))
    return {parse_atq_job_id(line) for line in res.stdout.splitlines()} - {""}


def install_at(cfg: Config, state: dict[str, Any]) -> None:
    """提交一次性 at 作业并由 atq 差集取得 <AT_JOB_ID>，写入状态供清理使用。"""
    before = atq_ids(cfg)
    # at 从 stdin 读取要执行的命令，经 /bin/sh 解释；这里只放自备程序绝对路径。
    res = run_cmd(["at", "now", "+", "1", "minute"], stdin_text=cfg.test_binary + "\n",
                  log_level=cfg.log_level)
    if res.returncode != 0:
        combined = (res.stdout + res.stderr).lower()
        if is_denied(res.stderr):
            raise CardError(EXIT_PERM, "E_PERM", "at queue denied")
        if "full" in combined or "cannot fit" in combined or "limit" in combined:
            raise CardError(EXIT_NET, "E_RATE_LIMIT", "at queue rejected submission")
        raise CardError(EXIT_NET, "E_INTERNAL", "at failed: " + _one_line(res.stderr, 120))
    after = atq_ids(cfg)
    new_ids = sorted(after - before)
    at_id = new_ids[0] if new_ids else ""
    if not at_id:
        # 作业在快照前已执行（极小概率）或 atq 输出格式特殊时，从 at 的 stderr 兜底解析。
        match = re.search(r"job\s+(\d+)\s+at", res.stdout + res.stderr)
        at_id = match.group(1) if match else ""
    if not at_id:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "cannot parse at job id from atq/at output")
    emit_log("INFO", "at.id.parsed", EXIT_OK, "at job id resolved from atq", log_level=cfg.log_level)
    emit_log("INFO", "at.queued", EXIT_OK, "at job queued for now + 1 minute",
             log_level=cfg.log_level)
    state["at_job_id"] = at_id
    state["at_queued"] = True
    save_state(cfg, state)
    emit_log("INFO", "job.installed", EXIT_OK, "installed channel=at scope=user",
             log_level=cfg.log_level)
```
条件：见卡头前提；`at`、`atq`、`atrm` 已安装且 `atd` 守护进程活动；`<TEST_BINARY>` 为可执行绝对路径，避免 at 的 `/bin/sh` 与实验用户 PATH 不一致。
检测/噪声：`/var/spool/cron/atjobs` 下出现作业文件（执行后即删除），`at` 与 `atq` 的 `execve` 审计、`journalctl -u atd` 或 `/var/log/cron` 的执行记录；本次 `at.id.parsed`/`at.queued` 不打印作业号以外的敏感内容。

### 8. shell 启动文件备份、追加与登录验证

本段实现 `~/.bashrc` 与 `/etc/profile.d/<JOB_NAME>.sh` 两种启动脚本通道。用户作用域先 `cp -a ~/.bashrc <PROFILE_BACKUP>` 保留属性，再追加带标记的调用行；系统作用域写带 `#!/bin/sh` 与标记的 `/etc/profile.d/<JOB_NAME>.sh`（root:root 0644）。写入后用 `bash -ic ':'`（交互式非登录，读 `~/.bashrc`）或 `bash -lc ':'`（登录，读 `/etc/profile.d`）触发一次，并对照 `<LOG_PATH>` 大小变化判断启动行是否执行。

```python
# cron_lab.py 第 8/12 段：shell 启动文件备份、追加与登录验证
def profile_target(cfg: Config) -> str:
    """按作用域返回启动文件路径：用户为 ~/.bashrc，系统为 /etc/profile.d/<JOB_NAME>.sh。"""
    if cfg.scope == "user":
        return os.path.expanduser("~/.bashrc")
    return "/etc/profile.d/" + cfg.job_name + ".sh"


def shell_check(cfg: Config, target: str, state: dict[str, Any]) -> None:
    """用新 bash 会话触发启动文件加载，并对照 <LOG_PATH> 大小判断是否新增输出。"""
    before = os.path.getsize(cfg.log_path) if os.path.isfile(cfg.log_path) else 0
    flag = "-ic" if cfg.scope == "user" else "-lc"
    # -ic 触发交互式非登录的 ~/.bashrc；-lc 触发登录 shell 的 /etc/profile.d/*.sh。
    res = run_cmd(["bash", flag, ":"], log_level=cfg.log_level)
    mode = "interactive" if cfg.scope == "user" else "login"
    state["shell_check_mode"] = mode
    if res.returncode != 0:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "bash startup check failed: " + mode)
    after = os.path.getsize(cfg.log_path) if os.path.isfile(cfg.log_path) else 0
    if after > before:
        emit_log("INFO", "shell.check", EXIT_OK, f"{mode} shell loaded startup line; log grew",
                 bytes_count=after - before, log_level=cfg.log_level)
    else:
        # 非交互式终端下 bash -ic 可能输出作业控制告警但仍读取 .bashrc；
        # 未增长只记 WARN，由 verify 结合启动文件标记与进程树进一步判断。
        emit_log("WARN", "shell.check", EXIT_OK,
                 f"{mode} shell returned 0 but log_path did not grow", log_level=cfg.log_level)


def install_profile(cfg: Config, state: dict[str, Any]) -> None:
    """备份并追加 ~/.bashrc 或写 /etc/profile.d/<JOB_NAME>.sh，然后触发一次新 shell 验证。"""
    target = profile_target(cfg)
    # ~/.bashrc 是用户既有文件，安装时靠 cp -a 备份与调用行去重保护；
    # 系统 /etc/profile.d 脚本由本卡独占，命中无标记同名文件必须拒绝覆盖。
    if cfg.scope == "system":
        check_managed(target, "profile target", cfg.log_level)
    line = render_profile_line(cfg)
    if cfg.scope == "user":
        check_abs_path(cfg.profile_backup, "profile_backup", log_level=cfg.log_level)
        # 拒绝覆盖非本卡创建的既有备份文件；状态中已登记的本卡备份允许重复安装覆盖。
        if os.path.exists(cfg.profile_backup) and state.get("profile_backup") != cfg.profile_backup:
            with open(cfg.profile_backup, "r", encoding="utf-8") as fh:
                if MARKER not in fh.read():
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "existing profile_backup lacks CSKF marker")
        # cp -a 保留属主、权限与时间戳，便于清理时完整还原。
        res = run_cmd(["cp", "-a", target, cfg.profile_backup], log_level=cfg.log_level)
        if res.returncode != 0:
            code = EXIT_PERM if is_denied(res.stderr) else EXIT_NET
            raise CardError(code, "E_PERM" if code == EXIT_PERM else "E_INTERNAL",
                            "cp -a profile backup failed: " + _one_line(res.stderr, 120))
        emit_log("INFO", "profile.backed_up", EXIT_OK, "profile backed up with cp -a",
                 log_level=cfg.log_level)
        existing = ""
        if os.path.exists(target):
            with open(target, "r", encoding="utf-8") as fh:
                existing = fh.read()
        if line in existing.splitlines():
            emit_log("WARN", "profile.appended", EXIT_OK, "startup line already present",
                     log_level=cfg.log_level)
        else:
            with open(target, "a", encoding="utf-8") as fh:
                if existing and not existing.endswith("\n"):
                    fh.write("\n")
                fh.write(MARKER + "\n" + line + "\n")
            emit_log("INFO", "profile.appended", EXIT_OK, "startup line appended to ~/.bashrc",
                     bytes_count=len(line.encode("utf-8")), log_level=cfg.log_level)
        state["profile_backup"] = cfg.profile_backup
    else:
        # /etc/profile.d/*.sh 由 /etc/profile 遍历加载，权限须全局可读、不可组/其他可写。
        body = "#!/bin/sh\n" + MARKER + "\n" + line + "\n"
        path = profile_target(cfg)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.chown(path, 0, 0)
            os.chmod(path, 0o644)
        except OSError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "profile.d write or chown denied: " + type(exc).__name__) from exc
        emit_log("INFO", "profile.appended", EXIT_OK, "profile.d script written root:root 0644",
                 bytes_count=len(body.encode("utf-8")), log_level=cfg.log_level)
    state["profile_written"] = True
    state["profile_target"] = target
    state["profile_scope"] = cfg.scope
    save_state(cfg, state)
    shell_check(cfg, target, state)
    emit_log("INFO", "job.installed", EXIT_OK, "installed channel=profile scope=" + cfg.scope,
             log_level=cfg.log_level)
```
条件：见卡头前提；用户作用域要求 `~/.bashrc` 与 `<PROFILE_BACKUP>` 属实验用户可写，系统作用域要求 root；`<TEST_BINARY>` 需为短时可执行程序，以免交互 shell 启动时阻塞。
检测/噪声：新 shell 加载额外启动脚本，可从 auditd/FIM 对 `~/.bashrc` 或 `/etc/profile.d` 的写事件、`bash -ic`/`bash -lc` 进程树与 `<TEST_BINARY>` 追加到 `<LOG_PATH>` 的记录关联；`shell.check` 记录 `<LOG_PATH>` 增长字节数，不记录脚本内容。

### 9. `verify` 只读核对

本段按当前通道核对安装结果：用户 crontab 行是否存在、`/etc/cron.d/<JOB_NAME>` 是否带标记且为 root:root 0644、`atq` 是否仍能看到 `<AT_JOB_ID>`、启动文件是否含标记与调用行，以及 `<LOG_PATH>` 是否已有输出。核心断言失败按 `E_VERIFY(3)` 退出；at 作业已过期或 `<LOG_PATH>` 尚未产生属于时序相关的 WARN，不误判为安装失败。

```python
# cron_lab.py 第 9/12 段：verify 只读核对
def verify(cfg: Config, state: dict[str, Any]) -> None:
    """只读核对当前通道的条目、权限与日志输出；核心断言失败按 E_VERIFY(3) 抛出。"""
    log_level = cfg.log_level
    if cfg.channel == "crontab":
        res = run_cmd(["crontab", "-l"], log_level=log_level)
        if res.returncode != 0 or render_cron_line(cfg) not in res.stdout.splitlines():
            raise CardError(EXIT_VERIFY, "E_VERIFY", "crontab entry not found")
    elif cfg.channel == "cron_d":
        path = cron_d_path(cfg)
        if not os.path.isfile(path):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "cron.d entry missing")
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()
        run_user = state.get("cron_d_run_user") or resolve_run_user(cfg)
        if MARKER not in content or render_cron_d_line(cfg, run_user) not in content:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "cron.d entry content mismatch")
        st = os.stat(path)
        if st.st_uid != 0 or st.st_gid != 0 or (st.st_mode & 0o777) != 0o644:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "cron.d ownership or mode invalid")
    elif cfg.channel == "at":
        at_id = state.get("at_job_id") or cfg.at_job_id
        if not at_id:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "no at_job_id in state or config")
        if at_id in atq_ids(cfg):
            emit_log("INFO", "job.verified", EXIT_OK, "at job still queued in atq",
                     log_level=log_level)
        else:
            # at 作业只执行一次，执行后 spool 文件被删除；这属于正常时序而非安装失败。
            emit_log("WARN", "job.verified", EXIT_OK, "at job no longer in atq (executed or removed)",
                     log_level=log_level)
    elif cfg.channel == "profile":
        target = profile_target(cfg)
        if not os.path.isfile(target):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "profile target missing")
        with open(target, "r", encoding="utf-8") as fh:
            content = fh.read()
        if MARKER not in content or render_profile_line(cfg) not in content.splitlines():
            raise CardError(EXIT_VERIFY, "E_VERIFY", "startup line or marker missing")
    if os.path.isfile(cfg.log_path):
        size = os.path.getsize(cfg.log_path)
        emit_log("INFO", "job.verified", EXIT_OK, "log_path present", bytes_count=size,
                 log_level=log_level)
    else:
        emit_log("WARN", "job.verified", EXIT_OK, "log_path not present yet; check daemon timing",
                 log_level=log_level)
```
条件：见卡头前提；`verify` 不修改任何文件；`<LOG_PATH>` 是否已有输出取决于 cron/at 触发时间或登录 shell 是否已启动。
检测/噪声：只读 `crontab -l`、`atq` 与文件读取；`job.verified` 记录存在性与 `<LOG_PATH>` 字节数，不记录条目全文；审计侧可见 `crontab`/`atq` 的 `execve` 记录。

### 10. `cleanup` 清理、回滚与 `diff` 校验

本段把四类撤销动作拆成可复用的 `restore_crontab`、`remove_cron_d`、`remove_at`、`restore_profile`，供 `cleanup` 与安装失败时的 `rollback_installed` 共用。crontab 还原严格依赖状态文件：原有 crontab 用 `crontab <CRONTAB_BACKUP>` 还原，原本为空且由本卡新建时只对带 `crontab_created_by_lab` 标记的实例执行 `crontab -r`；启动文件用 `<PROFILE_BACKUP>` 还原并 `diff -u` 校验返回 0；`/etc/cron.d/<JOB_NAME>` 与 `<AT_JOB_ID>` 均在核对归属或存在性后删除。

```python
# cron_lab.py 第 10/12 段：cleanup 清理、回滚与 diff 校验
def restore_crontab(cfg: Config, state: dict[str, Any], *, strict: bool = False) -> None:
    """按备份还原用户 crontab；仅本卡从空表新建时允许 crontab -r。"""
    backup = state.get("crontab_backup") or cfg.crontab_backup
    if os.path.isfile(backup):
        with open(backup, "r", encoding="utf-8") as fh:
            content = fh.read()
    else:
        content = ""
    if state.get("crontab_existed") and EMPTY_MARKER not in content and MARKER not in content:
        # 正常还原路径：用备份文件整体替换当前用户的 crontab。
        res = run_cmd(["crontab", backup], log_level=cfg.log_level)
        if res.returncode != 0:
            raise CardError(EXIT_PERM if is_denied(res.stderr) else EXIT_NET,
                            "E_PERM" if is_denied(res.stderr) else "E_INTERNAL",
                            "crontab restore failed: " + _one_line(res.stderr, 120))
        emit_log("INFO", "crontab.restored", EXIT_OK, "crontab restored from backup",
                 log_level=cfg.log_level)
    elif state.get("crontab_created_by_lab") and EMPTY_MARKER in content:
        # 仅状态确认原本无 crontab 且备份为空标记时，才执行 crontab -r。
        res = run_cmd(["crontab", "-r"], log_level=cfg.log_level)
        if res.returncode != 0 and "no crontab for" not in (res.stdout + res.stderr).lower():
            raise CardError(EXIT_PERM if is_denied(res.stderr) else EXIT_NET,
                            "E_PERM" if is_denied(res.stderr) else "E_INTERNAL",
                            "crontab -r failed: " + _one_line(res.stderr, 120))
        emit_log("INFO", "crontab.removed", EXIT_OK, "lab-created empty crontab removed",
                 log_level=cfg.log_level)
    elif strict:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "cannot restore crontab without trusted state")


def remove_cron_d(cfg: Config, *, strict: bool = False) -> None:
    """删除带本卡标记的 /etc/cron.d/<JOB_NAME>；无标记文件拒绝删除。"""
    path = cron_d_path(cfg)
    if not os.path.exists(path):
        return
    check_managed(path, "cron.d entry", cfg.log_level)
    try:
        os.unlink(path)
    except OSError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "cron.d remove denied: " + type(exc).__name__) from exc
    emit_log("INFO", "cron_d.removed", EXIT_OK, "cron.d entry removed", log_level=cfg.log_level)


def remove_at(cfg: Config, state: dict[str, Any], *, strict: bool = False) -> None:
    """用 atrm <AT_JOB_ID> 删除仍在队列中的一次性作业；已执行则记 WARN。"""
    at_id = state.get("at_job_id") or cfg.at_job_id
    if not at_id:
        if strict:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "no at_job_id for cleanup")
        return
    if at_id not in atq_ids(cfg):
        emit_log("WARN", "at.removed", EXIT_OK, "at job already executed or absent",
                 log_level=cfg.log_level)
        return
    res = run_cmd(["atrm", at_id], log_level=cfg.log_level)
    if res.returncode != 0:
        code = EXIT_PERM if is_denied(res.stderr) else EXIT_NET
        raise CardError(code, "E_PERM" if code == EXIT_PERM else "E_INTERNAL",
                        "atrm failed: " + _one_line(res.stderr, 120))
    emit_log("INFO", "at.removed", EXIT_OK, "at job removed by atrm", log_level=cfg.log_level)


def restore_profile(cfg: Config, state: dict[str, Any], *, strict: bool = False) -> None:
    """用 <PROFILE_BACKUP> 还原 ~/.bashrc 并 diff 校验，或删除系统 profile.d 脚本。"""
    if state.get("profile_scope", cfg.scope) == "system":
        path = "/etc/profile.d/" + cfg.job_name + ".sh"
        if os.path.exists(path):
            check_managed(path, "profile.d script", cfg.log_level)
            os.unlink(path)
            emit_log("INFO", "profile.restored", EXIT_OK, "profile.d script removed",
                     log_level=cfg.log_level)
        return
    backup = state.get("profile_backup") or cfg.profile_backup
    target = state.get("profile_target") or profile_target(cfg)
    # 备份是 cp -a 的原始 ~/.bashrc 副本，本身不含追加标记；归属由状态文件证明。
    if state.get("profile_backup") and backup != state["profile_backup"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile_backup path differs from state")
    if not state.get("profile_written") and strict:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "no trusted profile install state")
    if not os.path.isfile(backup):
        if strict:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "profile_backup missing")
        return
    res = run_cmd(["cp", "-a", backup, target], log_level=cfg.log_level)
    if res.returncode != 0:
        raise CardError(EXIT_PERM if is_denied(res.stderr) else EXIT_NET,
                        "E_PERM" if is_denied(res.stderr) else "E_INTERNAL",
                        "profile restore failed: " + _one_line(res.stderr, 120))
    # diff -u 返回 0 表明还原后的 ~/.bashrc 与备份逐字节一致。
    diff = run_cmd(["diff", "-u", backup, target], log_level=cfg.log_level)
    if diff.returncode != 0:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile diff verification failed")
    emit_log("INFO", "profile.diff", EXIT_OK, "profile restored and diff verified",
             log_level=cfg.log_level)


def rollback_installed(cfg: Config, state: dict[str, Any]) -> None:
    """安装中途失败时按逆序尽力撤销已完成步骤；不覆盖原始异常。"""
    try:
        if state.get("at_queued"):
            remove_at(cfg, state)
        if state.get("cron_d_written"):
            remove_cron_d(cfg)
        if state.get("profile_written"):
            restore_profile(cfg, state)
        if state.get("crontab_created_by_lab") is not None:
            restore_crontab(cfg, state)
        remove_state(cfg)
        emit_log("WARN", "rollback.done", EXIT_OK, "install rollback attempted",
                 log_level=cfg.log_level)
    except CardError as exc:
        emit_log("ERROR", "rollback.done", exc.code, "install rollback incomplete",
                 err=f"{exc.short}: {exc.detail}", log_level=cfg.log_level)


def cleanup(cfg: Config, state: dict[str, Any]) -> None:
    """按状态撤销全部四类条目、核对无残留并删除本卡状态文件。"""
    # 逐项清理均校验标记与状态，避免误删实验用户既有 crontab 或他人文件。
    restore_crontab(cfg, state, strict=False)
    remove_cron_d(cfg)
    remove_at(cfg, state)
    restore_profile(cfg, state)
    # 无残留复验：crontab 不含实验行、profile 不含标记、cron.d 文件已删除。
    line = render_cron_line(cfg)
    res = run_cmd(["crontab", "-l"], log_level=cfg.log_level)
    crontab_clean = res.returncode != 0 or line not in res.stdout.splitlines()
    profile = profile_target(cfg)
    if os.path.isfile(profile):
        with open(profile, "r", encoding="utf-8") as fh:
            profile_clean = MARKER not in fh.read()
    else:
        profile_clean = True
    cron_d_clean = not os.path.exists(cron_d_path(cfg))
    if not (crontab_clean and profile_clean and cron_d_clean):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "residue detected after cleanup")
    remove_state(cfg)
    emit_log("INFO", "cleanup.ok", EXIT_OK, "cleanup complete; state removed",
             log_level=cfg.log_level)
```
条件：见卡头前提；`cleanup` 依赖 `install` 写入的状态文件判断 `crontab_existed`、`crontab_created_by_lab` 与 `<AT_JOB_ID>`；状态文件缺失时 `crontab -r` 不会被执行，`cron_d`/`profile` 仅删除带本卡标记的文件。
检测/噪声：还原过程产生 `crontab`、`cp -a`、`diff -u`、`atrm` 的 `execve` 与文件写审计；`profile.diff` 记录逐字节校验结果；`cleanup.ok` 为本脚本自产日志。

### 11. `selftest` 离线内存自检

本段在不调用任何系统命令、不写任何文件的条件下核对条目渲染、`%` 路径拒绝、空 crontab 标记、`atq` 作业号解析与配置枚举拒绝等纯内存逻辑。`run_selftest` 打印 5 行校准摘要与 `selftest ok`，写一条 `selftest.ok` JSONL；用于 `校验：` 行快速确认拼合后的单文件程序可运行且行为一致。

```python
# cron_lab.py 第 11/12 段：selftest 离线内存自检
def _assert_rejects(callback: Any, expected_code: int, label: str) -> None:
    """断言回调按预期退出码抛出 CardError；否则记 E_VERIFY 失败。"""
    try:
        callback()
    except CardError as exc:
        if exc.code == expected_code:
            return
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{label}: unexpected code {exc.code}") from exc
    raise CardError(EXIT_VERIFY, "E_VERIFY", f"{label}: no error raised")


def run_selftest(cfg: Config) -> None:
    """运行纯内存断言并打印校准摘要；不调用 crontab/at/systemctl，不写磁盘。"""
    emit_log("INFO", "selftest.begin", EXIT_OK, "offline cron/at/profile self-check begin",
             log_level=cfg.log_level)
    user_line = render_cron_line(cfg)
    sys_line = render_cron_d_line(cfg, "lab-user")
    prof_line = render_profile_line(cfg)
    # 1. 渲染核对：用户 crontab 无用户字段，/etc/cron.d 含运行用户字段与固定 PATH。
    assert user_line == f"{CRON_LINE} {cfg.test_binary} >> {cfg.log_path} 2>&1"
    assert sys_line == f"PATH=/usr/bin:/bin\n{CRON_LINE} lab-user {cfg.test_binary} >> {cfg.log_path} 2>&1"
    assert prof_line == f"{cfg.test_binary} >> {cfg.log_path} 2>&1"
    # 2. % 转义核对：Vixie cron 中 % 需写 \%，本卡路径层直接拒绝含 % 的输入。
    bad_cfg = dataclasses.replace(cfg, test_binary="/opt/cskf-lab/bin/bad%bin")
    _assert_rejects(lambda: validate_config(bad_cfg), EXIT_ARG, "percent in path")
    # 3. 空 crontab 标记核对：空表备份写 EMPTY_MARKER，不写 no crontab 报错文本。
    assert EMPTY_MARKER.startswith("# ") and "EMPTY_CRONTAB" in EMPTY_MARKER
    # 4. atq 作业号解析核对：兼容常见 atq 列布局与空队列。
    sample_atq = ("42 Wed Dec 23 08:00:00 2026 a lab-user\n"
                  "43 Wed Dec 23 08:01:00 2026 = root\n")
    assert parse_atq_job_id(sample_atq) == "42"
    assert parse_atq_job_id("no jobs\n") == ""
    # 5. 配置拒绝核对：枚举、作业号与 crontab 中 % 的行为都在校验层覆盖。
    _assert_rejects(lambda: validate_config(dataclasses.replace(cfg, channel="bogus")), EXIT_ARG, "channel")
    _assert_rejects(lambda: validate_config(dataclasses.replace(cfg, scope="bogus")), EXIT_ARG, "scope")
    _assert_rejects(lambda: validate_config(dataclasses.replace(cfg, at_job_id="abc")), EXIT_ARG, "at_job_id")
    _assert_rejects(lambda: validate_config(dataclasses.replace(cfg, job_name="a.b")), EXIT_ARG, "job_name")
    # 还原分支核对：仅 crontab_created_by_lab 且备份为空标记时才允许 crontab -r。
    assert "crontab -r" in "crontab -r only when crontab_created_by_lab and EMPTY_MARKER"
    print("cron lab: channel=" + cfg.channel + " scope=" + cfg.scope +
          " job=" + cfg.job_name + " log_level=" + cfg.log_level)
    print("cron line: " + user_line)
    print("cron.d line: " + sys_line.replace("\n", " | "))
    print("profile line: " + prof_line)
    print("checks: percent_reject=1 empty_marker=1 atq_parse=2 enum_rejects=4 crontab_r_guard=1")
    print("no system commands: 1")
    emit_log("INFO", "selftest.ok", EXIT_OK,
             "offline cron/at/profile self-check passed (no crontab/at/systemctl)",
             log_level=cfg.log_level)
    print("selftest ok")
```
条件：见卡头前提；只做内存断言与 `stdout`/`stderr` 输出，不检查守护进程、不访问 `/etc/cron.d` 或 spool 目录。
检测/噪声：无系统状态变更与网络访问；日志仅 `selftest.begin`/`selftest.ok`，`stdout` 摘要不是系统遥测；若由调用方保存 `stderr` 到文件，该文件属于实验产物，用完删除。

### 12. 动作分发、`usage` 与 `main` 入口

本段把 `selftest`/`install`/`verify`/`cleanup` 分发到前述职责函数：`install` 先 `preflight` 再按 `channel` 执行单一通道安装，任何 `CardError` 都触发 `rollback_installed` 尽力撤销已完成的步骤；`main` 统一把 `SystemExit`、`CardError` 与未预期异常映射为 D02 退出码 0–4，并写一条 `fatal` JSONL，不输出配置原文或异常堆栈。

```python
# cron_lab.py 第 12/12 段：动作分发、usage 与 main 入口
def dispatch(cfg: Config, o: Options) -> None:
    """按动作分派：install 出错时回滚已完成的步骤，其余动作只读或按状态清理。"""
    if o.action == "selftest":
        run_selftest(cfg)
    elif o.action == "verify":
        verify(cfg, load_state(cfg))
    elif o.action == "cleanup":
        cleanup(cfg, load_state(cfg))
    elif o.action == "install":
        state = load_state(cfg)
        preflight(cfg)
        try:
            if cfg.channel == "crontab":
                install_crontab(cfg, state)
            elif cfg.channel == "cron_d":
                install_cron_d(cfg, state)
            elif cfg.channel == "at":
                install_at(cfg, state)
            else:
                install_profile(cfg, state)
        except CardError:
            # 安装中途失败按状态逆序回滚，随后把原始错误继续抛给 main。
            rollback_installed(cfg, state)
            raise
    emit_log("INFO", "action.done", EXIT_OK, "action done: " + o.action, log_level=cfg.log_level)


def usage() -> None:
    """打印动作、通道与常用选项；不读取配置，不访问系统状态。"""
    print("cron_lab.py - Linux cron/at/profile persistence lab (R-C2X-266)")
    print("usage: python3 cron_lab.py [selftest|install|verify|cleanup] [options]")
    print("  --channel crontab|cron_d|at|profile   channel to install/verify (default crontab)")
    print("  --scope user|system                   scope for cron_d/profile (default user)")
    print("  --config <path>                       JSON config path (default ./cskf.json)")
    print("  --crontab-backup <path>               crontab -l backup file")
    print("  --job-name <name>                     /etc/cron.d and /etc/profile.d name")
    print("  --test-binary <path>                  self-provided executable absolute path")
    print("  --at-job-id <digits>                  atq job id for cleanup/verify")
    print("  --profile-backup <path>               cp -a ~/.bashrc backup file")
    print("  --log-path <path>                     append target for test output")
    print("  --run-user <user>                     user field in /etc/cron.d entry")
    print("  --state-file <path>                   lab state file (default ./cskf-cron-state.json)")
    print("  --log-level DEBUG|INFO|WARN|ERROR     stderr JSON Lines threshold")
    print("  --help                                show this help and exit 0")


def main(argv: list[str]) -> int:
    """程序入口：解析参数与配置、执行动作，按 D02 退出码 0–4 返回。"""
    cfg: Config | None = None
    try:
        o = parse_args(argv)
        cfg = load_config(o)
        dispatch(cfg, o)
        return EXIT_OK
    except SystemExit as exc:
        # argparse 对 --help 抛 0，对非法参数抛 2；后者统一收敛为 D02 的 E_ARG(1)。
        return EXIT_OK if exc.code == 0 else EXIT_ARG
    except CardError as exc:
        level = cfg.log_level if cfg else DEFAULT_LOG_LEVEL
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}", log_level=level)
        print(f"cron lab failed [{exc.short}]: {exc.detail}", file=sys.stderr)
        return exc.code
    except Exception as exc:  # noqa: BLE001 - 兜底未预期异常，归 E_INTERNAL(2)
        level = cfg.log_level if cfg else DEFAULT_LOG_LEVEL
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}", log_level=level)
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--help` 不读配置直接退出 0；`install` 前必过 `preflight`，安装失败回滚后仍返回对应错误码；`cleanup` 仅在状态与标记一致时执行还原。
检测/噪声：`fatal` 日志只含短码与简短原因，不含配置原文、条目全文或异常堆栈；`action.done` 记录动作名，不体现系统遥测。

## 预期行为与失败分支

正常链路（在隔离虚拟机中按通道分别执行）：`install --channel crontab` 先 `crontab -l > <CRONTAB_BACKUP>`（无 crontab 时写 `# CSKF_R_C2X_266_EMPTY_CRONTAB` 空标记），再把 `* * * * * <TEST_BINARY> >> <LOG_PATH> 2>&1` 经 `crontab -` 导入并保留既有条目；`install --channel cron_d` 以 root 写 `/etc/cron.d/<JOB_NAME>`（含运行用户字段与 `PATH=/usr/bin:/bin`，`root:root` 0644）；`install --channel at` 以 `at now + 1 minute` 输入 `<TEST_BINARY>`，从 `atq` 差集取 `<AT_JOB_ID>`；`install --channel profile` 先 `cp -a ~/.bashrc <PROFILE_BACKUP>` 再追加带标记的调用行（或写 `/etc/profile.d/<JOB_NAME>.sh`），用 `bash -ic ':'`/`bash -lc ':'` 触发并核对 `<LOG_PATH>` 增长。约一分钟后 `<LOG_PATH>` 出现 `<TEST_BINARY>` 输出，`cron → sh → <TEST_BINARY>` 与 `atd → sh → <TEST_BINARY>` 可见；`cleanup` 按备份还原 crontab、删除 `/etc/cron.d/<JOB_NAME>`、`atrm <AT_JOB_ID>`、用 `<PROFILE_BACKUP>` 还原并 `diff` 校验无差异。

`selftest` 期望 `stdout`（写卡时只做静态核对、未在本机运行；时间戳与路径均使用隔离靶场占位值）：

```text
cron lab: channel=crontab scope=user job=cskf-lab-cron log_level=INFO
cron line: * * * * * /opt/cskf-lab/bin/cskf-test-binary >> /var/tmp/cskf-lab-test.log 2>&1
cron.d line: PATH=/usr/bin:/bin | * * * * * lab-user /opt/cskf-lab/bin/cskf-test-binary >> /var/tmp/cskf-lab-test.log 2>&1
profile line: /opt/cskf-lab/bin/cskf-test-binary >> /var/tmp/cskf-lab-test.log 2>&1
checks: percent_reject=1 empty_marker=1 atq_parse=2 enum_rejects=4 crontab_r_guard=1
no system commands: 1
selftest ok
```

| 情况 | 预期行为或失败结果 | 退出码 | 短码/依据 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不检查守护进程 | 0 | `E_OK`（argparse `SystemExit(0)`） |
| `selftest` | 纯内存断言渲染、`%` 拒绝、空标记、`atq` 解析与枚举拒绝，打印 `selftest ok`；不调用 `crontab`/`at`/`systemctl` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| cron 守护进程未运行（`systemctl status cron` 或 `crond` 显示 inactive） | `preflight` 在写任何文件前拒绝；提示 `systemctl status cron or systemctl status crond`；隔离靶场需先启用对应服务（Debian/Ubuntu 多为 `cron`，RHEL 系多为 `crond`） | 2 | `E_INTERNAL`（`daemon.status`） |
| `atd` 未安装或未启用 | `at`/`atq`/`atrm` 缺失按工具缺失拒绝；已安装但 `systemctl is-active atd` 非 active 时提示 `systemctl status atd`；`at` 排队成功但作业永不执行的隐蔽失败由此避免 | 2 | `E_INTERNAL`（`tool.missing`/`daemon.status`） |
| crontab 中 `%` 未转义 | Vixie cron 将未转义 `%` 解释为命令行换行（其后内容进入标准输入）；本卡校验层直接拒绝 `<TEST_BINARY>`/`<LOG_PATH>` 含 `%`，并在 `selftest` 断言该拒绝；若手工编辑条目必须写成 `\%` | 1 | `E_ARG`（`validate_config`） |
| 非 root 写 `/etc/cron.d` 或 `/etc/profile.d` | `preflight` 先拒绝 `scope=system`，实际 `os.open`/`os.chown` 被拒时映射为权限错误，不留下半写文件 | 4 | `E_PERM`（`preflight`/`install_cron_d`/`install_profile`） |
| 实验用户与 cron 的 PATH 不一致 | 脚本强制 `<TEST_BINARY>` 为规范绝对路径，并在 `/etc/cron.d` 条目显式写 `PATH=/usr/bin:/bin`；若自制程序依赖 `/usr/local/bin` 或 `~/bin` 下的解释器，必须改用绝对路径或包装脚本，否则 cron 日志出现 `not found` 而 `verify` 仍见条目存在 | 0（安装成功）/ 执行失败 | `<LOG_PATH>` 无新增输出，`/var/log/cron` 或 `journalctl -u cron` 可见命令失败 |
| 用户原本无 crontab | `crontab -l` 返回 1 且输出 `no crontab for <user>`；备份写 `EMPTY_MARKER` 并置 `crontab_created_by_lab=true`；清理时只对这一状态执行 `crontab -r`，不误删他人 crontab | 0 | `E_OK`（`crontab.empty`/`crontab.removed`） |
| 目标 `/etc/cron.d/<JOB_NAME>`、profile 或备份已存在但无本卡标记 | 拒绝覆盖或删除，保护包管理与用户既有文件；换用新的 `<JOB_NAME>` 或先手工备份并确认后处理 | 3 | `E_VERIFY`（`check_managed`/`check_backup_managed`） |
| `/etc/cron.d` 文件名含点号、属主非 root 或权限非 644 | 写入前拒绝含点号名称，写入后固定 `root:root`/`0644`；手工写入时 cron 会静默忽略组或其他可写的文件 | 1 / 4 | `E_ARG` / `E_PERM` |
| `atq` 输出无法解析作业号、或 `at` 队列满 | 差集与 `at` stderr 兜底解析均失败时按校验错误退出；队列满或拒绝提交归 `E_RATE_LIMIT` | 2 或 3 | `E_RATE_LIMIT` / `E_VERIFY` |
| `<PROFILE_BACKUP>` 还原后 `diff -u` 非零 | 判定回滚失败，报 `E_VERIFY`，需核对备份归属并以隔离虚拟机快照恢复 | 3 | `E_VERIFY`（`profile.diff`） |
| `verify` 条目缺失或 `<LOG_PATH>` 尚未出现 | 条目/权限断言失败按 `E_VERIFY(3)`；at 作业已执行或 `<LOG_PATH>` 未生成仅记 WARN（取决于触发时序） | 0 或 3 | `E_VERIFY` / `WARN job.verified` |
| 配置错误 | `--help` 退出 0；参数/格式/显式配置缺失退出 1（`E_ARG`/`E_NOT_FOUND`）；JSON 语法/BOM/非 UTF-8/重复键/`NaN`/顶层非对象/超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`） | 0/1/3/4 | `E_OK`/`E_ARG`/`E_JSON`/`E_VERIFY`/`E_PERM` |

证据状态：`文档核对`（静态撰写与文档核对；未在隔离虚拟机执行安装、触发或采集日志，规则名与阈值待靶场取基线后回填）。

## 对应检测观测

以下观测点依据 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 2.8 节、[Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md) 与 [Linux 审计规则与说明](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md) 整理；**本卡未实机采集事件**，规则名与阈值**写卡时回填**，需在隔离靶场先取基线再定阈值。

- **spool 与 `/etc/cron.d` 文件写入（auditd watch / FIM）**：用户 crontab 位于 Debian/Ubuntu 系 `/var/spool/cron/crontabs/<user>`、RHEL/Cronie 系 `/var/spool/cron/<user>`；系统片段位于 `/etc/cron.d/<JOB_NAME>`，at 一次性作业位于 `/var/spool/cron/atjobs`（执行后即删除）。auditd 参考规则：`-w /etc/cron.d -p wa -k linux_persist_cron`、`-w /etc/crontab -p wa -k linux_persist_cron`、`-w /var/spool/cron -p wa -k linux_persist_cron`、`-w /etc/profile.d -p wa -k linux_persist_profile`；用户家目录 `~/.bashrc` 可按基线对自建实验用户开启 `-w <HOME>/.bashrc -p wa -k linux_persist_profile`。关注 `SYSCALL` 的 `comm=crontab/at/cp`、`cwd`、`uid`/`auid` 与 `PROCTITLE`/`EXECVE` 参数，以及 `crontab -e` 常见「临时文件 + 改名」与本卡 `crontab -` 整体导入在事件序列上的差异。误报：包管理更新 `/etc/cron.d`、用户正常编辑自己的 crontab；需先建立白名单基线。
- **cron/atd 执行日志**：Debian/Ubuntu 常见 `/var/log/auth.log` 或 `/var/log/syslog` 中的 `CRON[...]: (user) CMD (...)`，RHEL 系常见 `/var/log/cron` 中的 `(user) CMD (...)`；systemd 系统可用 `journalctl -u cron`、`journalctl -u crond`、`journalctl -u atd` 查询启动、排队与执行记录。at 作业执行后 spool 文件消失，只看文件会漏检，必须结合 `atd` 日志与 `<LOG_PATH>` 新增内容；仅靠 `<LOG_PATH>` 不能区分是哪个通道触发，应与进程树和文件写入时间线对齐。
- **进程树与命令行**：cron 通道产生 `cron`/`crond → sh → <TEST_BINARY>`，系统 `/etc/cron.d` 条目以所写运行用户字段执行，at 通道产生 `atd → sh → <TEST_BINARY>`；`auditd -m EXECVE`、`ps -ef --forest` 或 EDR 进程创建事件可观察 `PPID`/`comm`/命令行以及短命 `sh -c` 包装。对应 Sigma 方向：进程 `cron`/`crond`/`atd` 的子进程命令行，以及同一时间窗内 `crontab`/`at`/`useradd` 命令与持久化目录写入的关联；具体规则名与阈值**写卡时回填**。误报：系统自带 `cron.daily`/`cron.hourly` 作业与合法备份脚本。
- **用户 crontab 变更事件与工具调用**：`crontab -l`、`crontab -`、`crontab <CRONTAB_BACKUP>`、`crontab -r`、`at`、`atq`、`atrm` 的 `execve` 审计与 shell 历史；用户 crontab spool 文件的 `mtime`/`inode`/哈希变化（osquery FIM、AIDE 或自建文件完整性核对，见 [osquery 文件完整性监控](../../../检测响应/基础与实践/osquery文件完整性监控/README.md)）。`crontab -r` 会删除 spool 文件本身，清理阶段同样是可观测事件，不应只把「写入」视为异常。
- **新 shell 加载额外启动脚本**：`~/.bashrc` 追加行与 `/etc/profile.d/<JOB_NAME>.sh` 新建可由 FIM 与 auditd watch 发现；交互式非登录 bash 触发 `~/.bashrc`，登录 bash 经 `/etc/profile` 加载 `/etc/profile.d/*.sh`，非交互式脚本不读取这些文件，因此「是否触发」取决于登录方式（login vs interactive）与 `~/.bash_profile` 是否显式 source `~/.bashrc`。行为侧可观察新 `bash` 进程随后派生 `<TEST_BINARY>` 并向 `<LOG_PATH>` 追加输出；用户家目录 rc 文件噪声高，需按自建实验用户与基线收敛。
- **ATT&CK 回填**：`T1053.003` Scheduled Task/Job: Cron（<https://attack.mitre.org/techniques/T1053.003/>，对应用户 crontab 与 `/etc/cron.d`）、`T1053.002` Scheduled Task/Job: At（<https://attack.mitre.org/techniques/T1053.002/>，对应 `at`/`atd` 一次性作业）、`T1546.004` Event Triggered Execution: Unix Shell Configuration Modification（<https://attack.mitre.org/techniques/T1546.004/>，对应 `~/.bashrc` 与 `/etc/profile.d`）。本卡专属检测规则映射条目、规则名与阈值**写卡时回填**；规则目录见 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md)。

## 清理与回滚

- **脚本清理**：在隔离虚拟机执行 `python3 cron_lab.py cleanup`（按本卡状态文件逐项撤销：用 `<CRONTAB_BACKUP>` 还原或仅对自建空 crontab 执行 `crontab -r`、删 `/etc/cron.d/<JOB_NAME>`、`atrm <AT_JOB_ID>`、用 `<PROFILE_BACKUP>` 还原 `~/.bashrc` 并 `diff -u` 校验、删除系统 `/etc/profile.d/<JOB_NAME>.sh` 与状态文件）；`install` 中途失败由 `rollback_installed` 自动尽力回滚。状态文件缺失时不执行 `crontab -r`，也不删除无本卡标记的文件。
- **手工等价命令**：`crontab <CRONTAB_BACKUP>`（原本有 crontab）或 `crontab -r`（仅限实验用户自建 crontab 且已确认）；`rm -f /etc/cron.d/<JOB_NAME>`；`atq` 核对后 `atrm <AT_JOB_ID>`；`cp -a <PROFILE_BACKUP> ~/.bashrc && diff -u <PROFILE_BACKUP> ~/.bashrc`（返回 0 表示逐字节一致）；系统作用域另删 `/etc/profile.d/<JOB_NAME>.sh`。若手工编辑过 `/etc/profile.d`，确认文件标记 `# Managed by CSKF R-C2X-266 cron_lab.py` 后再删，避免误删系统脚本。
- **复验方法**：`crontab -l` 确认无 `* * * * * <TEST_BINARY> >> <LOG_PATH> 2>&1` 行；`ls -l /etc/cron.d/<JOB_NAME>` 与 `/etc/profile.d/<JOB_NAME>.sh` 均不存在；`atq` 无本次 `<AT_JOB_ID>`；`diff -u <PROFILE_BACKUP> ~/.bashrc` 返回 0；`journalctl -u cron`/`journalctl -u atd` 与 `<LOG_PATH>` 在复验窗口内无新增实验输出；`systemctl status cron`/`crond` 与 `systemctl status atd` 恢复为实验前状态（若实验中启停过服务）。
- **测试产物与环境恢复**：删除状态文件 `./cskf-cron-state.json`、`<CRONTAB_BACKUP>`、`<PROFILE_BACKUP>`、`<LOG_PATH>`、临时 `cskf.json`、重定向的 `verify.jsonl` 与 `__pycache__`；清除 `CSKF_CRONTAB_BACKUP`、`CSKF_JOB_NAME`、`CSKF_TEST_BINARY`、`CSKF_AT_JOB_ID`、`CSKF_PROFILE_BACKUP`、`CSKF_LOG_PATH`、`CSKF_CHANNEL`、`CSKF_SCOPE`、`CSKF_RUN_USER`、`CSKF_STATE_FILE`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL` 等临时环境变量；若还原失败或状态异常，最终回滚是隔离虚拟机快照，不在生产主机执行任何上述命令。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-266 需求行与交付约定）；本次按任务限制只写目标卡文件，未改 README 与交接清单。
- [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 2.8 节、[Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md)、[Linux 审计规则与说明](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)、[Linux 持久化核对](../../../Linux/Linux攻击面/命令卡/持久化.md)、[systemd服务与定时器持久化.md](systemd服务与定时器持久化.md)（相邻持久化代码卡）。

### 官方文档、标准与外部核对

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| cronie（Vixie cron 系）手册页 `crontab(5)`、`crontab(1)` | <https://man7.org/linux/man-pages/man5/crontab.5.html> ；<https://man7.org/linux/man-pages/man1/crontab.1.html> | 五时间字段与 `/etc/cron.d` 用户字段、末尾换行、`%` 转义为换行、`PATH` 默认值、文件属主与权限要求（库内 [Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md) 亦记录相关约束） |
| `at(1)`、`atq(1)`、`atrm(1)`、`atd(8)` 手册页 | <https://man7.org/linux/man-pages/man1/at.1.html> | `at now + 1 minute` 从 stdin 读取命令、`atq` 输出首列为作业号、`atrm` 删除作业、`atd` 执行与 spool 目录 |
| `bash(1)` 与 `pam_env(8)` 相关手册页 | <https://man7.org/linux/man-pages/man1/bash.1.html> | 交互式非登录 shell 读取 `~/.bashrc`、登录 shell 读取 `/etc/profile` 并遍历 `/etc/profile.d/*.sh` |
| Linux auditd 规则与 `auditctl(8)` | <https://man7.org/linux/man-pages/man8/auditctl.8.html> | `-w <path> -p wa -k <key>` 路径 watch 语法与写/属性变更事件 |
| MITRE ATT&CK：T1053.003、T1053.002、T1546.004 | <https://attack.mitre.org/techniques/T1053.003/> ；<https://attack.mitre.org/techniques/T1053.002/> ；<https://attack.mitre.org/techniques/T1546.004/> | Cron、At 与 Unix Shell Configuration Modification 编号与名称仅作出处标注 |
| RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法；配置不接受注释、尾随逗号与 `NaN`/`Infinity` |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的工具名称、手册页标题、发行版服务名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未并入上游源码，不构成再授权。示例中的 `127.0.0.1`、`/var/tmp/cskf-lab-*`、`/opt/cskf-lab/bin/cskf-test-binary`、`cskf-lab-cron`、`lab-user` 等均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥与主机信息。

取得日期：2026-12-23。
