# Linux systemd 服务与定时器持久化（R-C2X-265）
语言/运行时：Python 3.11+（仅标准库；通过 `subprocess` 调用系统自带的 `systemctl`、`journalctl`、`systemd-analyze`、`loginctl`） ｜ 平台与架构：Linux x86_64/arm64（systemd 250+；Ubuntu 22.04、Debian 12、RHEL 9 等隔离虚拟机） ｜ 依赖与版本：systemd 250+（`systemctl`、`journalctl`、`systemd-analyze`、`loginctl`）、Python 3.11+、自备可执行测试程序 `<TEST_BINARY>` ｜ 前提与权限：仅自备测试程序与隔离虚拟机；系统级 `/etc/systemd/system/` 需 root，用户级 `~/.config/systemd/user/` 需实验用户及可用的用户 systemd 会话（未登录运行需 `loginctl enable-linger`）；改前记录现有 unit 基线 ｜ 动作：`selftest/render` 内存校验与渲染 → `install` 记录基线、写 `<UNIT_NAME>.service`（`Type=oneshot`、`ExecStart=<TEST_BINARY>`、`StandardOutput/StandardError=append:<LOG_PATH>`、`WantedBy=multi-user.target` 或 `default.target`）与 `<UNIT_NAME>.timer`（`OnBootSec=<BOOT_DELAY>`、`OnCalendar=<TIMER_SCHEDULE>`、`Unit=<UNIT_NAME>.service`、`WantedBy=timers.target`）→ `systemctl daemon-reload` → `systemctl enable --now <UNIT_NAME>.timer` → `systemctl list-timers --all` → `verify` 调 `is-enabled`/`is-active`/`journalctl -u <UNIT_NAME>.service` → `trigger` 手动启动服务并核对 `<LOG_PATH>` → `cleanup` 调 `disable --now`、按标记删单元、`daemon-reload`、`reset-failed` 并核对无残留 ｜ 占位符：`<UNIT_NAME>`、`<TEST_BINARY>`、`<TIMER_SCHEDULE>`、`<BOOT_DELAY>`、`<LOG_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-265，完整单文件实现保存为 `systemd_lab.py`（UTF-8 无 BOM，Python 3.11+ 仅标准库）。脚本在**已授权的隔离虚拟机**中演示 Linux systemd 服务与定时器持久化的工作方式：生成 `<UNIT_NAME>.service` 与 `<UNIT_NAME>.timer` 两个单元文件，记录现有单元基线，依次执行 `systemctl daemon-reload`、`systemctl enable --now <UNIT_NAME>.timer`、`systemctl list-timers --all`，用 `journalctl -u <UNIT_NAME>.service` 与 `<LOG_PATH>` 观察周期触发结果，最后按「`disable --now` → 删除带本卡标记的单元文件 → `daemon-reload` → `reset-failed` → 无残留核对」清理。目标是让防守方和学习者理解该机制的组成、运行条件与可观测点，并能在隔离靶场中安全复现和撤销。

脚本只写两份带固定首行标记 `# Managed by CSKF R-C2X-265 systemd_lab.py` 的单元文件、一份基线文件（默认 `./cskf-systemd-baseline.txt`）、用户作用域下可能创建 `~/.config/systemd/user/` 目录，以及服务运行后由 `StandardOutput/StandardError=append:` 创建的 `<LOG_PATH>`。`install` 拒绝覆盖同名但没有本卡标记的既有单元，也拒绝在未显式使用 `--scope system` 时以 root 写用户单元；`cleanup` 只删除带标记的单元文件与本卡基线。所有示例只用隔离靶场绝对路径、回环/本地概念与占位符，不写真实域名、公网 IP、令牌、凭据、密钥或外部服务地址。实际写入 `/etc/systemd/system/`、启用 systemd 单元只在隔离虚拟机执行，先做快照并记录基线。

配置、日志与退出码按 [公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码卡分段与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。机制与检测依据 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 2.1–2.3 节、[Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md) 的系统级/用户级原子，以及 [Linux 持久化核对](../../../Linux/Linux攻击面/命令卡/持久化.md)。本卡为静态撰写与文档核对，**未在隔离虚拟机执行 install/verify/trigger/cleanup，未编译 Python 缓存或采集 auditd/journald 实机日志**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **服务单元与定时器的分工**。`<UNIT_NAME>.service` 使用 `[Unit] Description=...`、`[Service] Type=oneshot`、`ExecStart=<TEST_BINARY>`、`StandardOutput=append:<LOG_PATH>`、`StandardError=append:<LOG_PATH>`，安装目标按作用域为
   `WantedBy=multi-user.target`（系统级 `/etc/systemd/system/`）或 `WantedBy=default.target`（用户级 `~/.config/systemd/user/`）。
   本卡 `install` 只 `enable --now` 定时器，服务由定时器经 `Unit=<UNIT_NAME>.service` 激活，因此不为服务额外建 `.wants` 链接；
   `cleanup` 仍同时 `disable --now` 定时器与服务。
   `<UNIT_NAME>.timer` 使用 `[Timer] OnBootSec=<BOOT_DELAY>`、`OnCalendar=<TIMER_SCHEDULE>`、`Unit=<UNIT_NAME>.service` 与 `[Install] WantedBy=timers.target`；
   `OnBootSec`（自本次启动起的单调时间）与 `OnCalendar`（墙钟表达式）同时给出时任一到期都会触发，`enable` 建立 `timers.target.wants/<UNIT_NAME>.timer` 符号链接。
   `Type=oneshot` 在进程退出后回到 `inactive`，这是正常结束；`is-active` 对服务显示 `inactive` 不能当作失败，应查 `journalctl -u <UNIT_NAME>.service` 与 `<LOG_PATH>`。定时器自身启用后应保持 `active`。

2. **系统级与用户级作用域**。系统级单元写 `/etc/systemd/system/`，`systemctl`/`journalctl` 不加 `--user`，修改需要 root；用户级单元写 `${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/`（默认即 `~/.config/systemd/user/`），必须由实验用户执行 `systemctl --user`，脚本拒绝 root 以用户作用域运行以免写进 root 自己的会话。用户管理器在没有登录会话时可能报 `Failed to connect to bus`：当前会话应保证 `XDG_RUNTIME_DIR=/run/user/$(id -u)` 与 `DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus` 合法（脚本只在子进程环境中缺省补齐，不改当前会话）；希望在未登录/重启后继续运行用户定时器，实验用户需另行执行清单中的 `loginctl enable-linger "$(id -un)"`（清单写作 `loginctl enable-linger <USER>`，本卡用当前实验用户表达而不写死用户名；脚本不自动改 linger，清理时只在自行开启后撤销并核对 `/var/lib/systemd/linger/<用户名>`）。`systemctl --user enable --now` 可能受 polkit 策略或发行版会话配置影响。

3. **单元名、文件名与归属标记**。`<UNIT_NAME>` 只允许 `^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$` 且不能以 `.service`/`.timer` 结尾，避免生成 `.service.service`；`install` 先查目标目录已有文件与 systemd 已注册同名单元：文件存在但没有本卡 `MARKER` 直接拒绝，带本卡标记的旧文件可重写并记 WARN；`cleanup` 删除前任一单元文件不含 `MARKER` 即拒绝（`E_VERIFY`），防止误删包管理或他人创建的单元。把用户单元放进系统目录、文件权限/属主不对或名字写错会产生“未找到单元”/`203/EXEC` 等现象。

4. **单元文件内容与路径约束**。`ExecStart=<TEST_BINARY>` 与 `StandardOutput/StandardError=append:<LOG_PATH>` 都要求规范化绝对路径（本卡只接受 `[A-Za-z0-9._@+/-]`、无 `.`/`..`/`//`、≤240 字符），因此不接受带空格、`%` 说明符或 shell 重定向的路径；需要参数时另建自备包装脚本并以它作为 `<TEST_BINARY>`，本卡为对齐清单只写可执行路径一个字段。`<LOG_PATH>` 的父目录必须预先存在且服务运行身份可写，否则 `append:` 打开失败会让服务启动失败；`<LOG_PATH>` 不得等于 `<TEST_BINARY>`，避免把输出追加到二进制本身。`<TIMER_SCHEDULE>` 在 `install` 时用 `systemd-analyze calendar` 复核（工具缺失时仅 WARN 并依赖正则校验）；`<BOOT_DELAY>` 只接受一个正数时间跨度（如 `30s`、`1min`、`5m`）。`StandardOutput=append:`/`StandardError=append:` 要求 systemd 240+，systemd 250+ 基线满足。

5. **配置、日志与退出码**。脚本按 D02 合并顺序「命令行 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > 默认常量」取值，配置路径为 `--config` > `CSKF_CONFIG` > `./cskf.json`；默认配置不存在跳过 JSON 层并记 WARN，显式指定不存在或不可读按 `E_ARG` 拒绝。JSON 严格解析（无 BOM、合法 UTF-8、拒绝重复键与 `NaN`/`Infinity`、顶层须为对象、≤1 MiB），JSON 字段不是字符串按 `E_VERIFY`，语法/编码问题按 `E_JSON`；`scope`、`baseline_file` 为本卡自有 JSON 字段（非 D02 占位符）。`stderr` 输出 D02 JSON Lines，`session_id`/`task_id` 恒为空串，`component` 固定 `systemdlab`；退出码 0–4 与 `E_*` 短码按 D02 第 5 节。脚本不联网，所有命令用参数列表交给 `subprocess.run`，不经过 shell 拼接。

6. **基线、清理与无残留**。`install` 在写入前把当前 `systemctl [--user] list-timers --all` 与 `list-unit-files --type=service,timer --no-legend` 输出保存到 `baseline_file`（首行带 `BASELINE_MARKER`；已存在且不是本卡基线则拒绝覆盖）；`cleanup` 在停用、删文件、重载、`reset-failed` 后核对 `list-timers` 无本卡定时器、`is-enabled` 不为 `enabled`、`is-active` 不为活动状态，并删除本卡基线文件。手工等价命令为 `systemctl [--user] disable --now <UNIT_NAME>.timer <UNIT_NAME>.service`、`rm` 两个单元文件、`systemctl [--user] daemon-reload`、`systemctl [--user] reset-failed <UNIT_NAME>.service <UNIT_NAME>.timer`。若中途失败，`rollback_installed` 会尽力停用、恢复旧文件或删除新文件、重载、`reset-failed` 并清理本卡基线；恢复失败或系统状态异常时的最终回滚是隔离虚拟机快照。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有 `<CONFIG_FILE>`、`<LOG_LEVEL>`；`<UNIT_NAME>`、`<TEST_BINARY>`、`<TIMER_SCHEDULE>`、`<BOOT_DELAY>`、`<LOG_PATH>` 按需求行与 D02 命名规则在本卡声明（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。`<USER>` 不在本卡占位符表内，需要 linger 的说明用当前实验用户 `"$(id -un)"` 表达；日志输出到 `stderr`，不额外使用 `<LOG_FILE>`。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 / 本卡默认常量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<UNIT_NAME>`（本卡新增） | string，默认 `cskf-lab-persist`；`^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`，不带 `.service`/`.timer` 后缀，不与既有单元重名 | `unit_name` | `CSKF_UNIT_NAME` | `CSKF_UNIT_NAME_DEFAULT` / `DEFAULT_UNIT_NAME` | `--unit-name` | 生成 `<UNIT_NAME>.service` 与 `<UNIT_NAME>.timer`，出现在标记、`Description`、`Unit=` 与状态查询中 |
| `<TEST_BINARY>` | path，绝对路径，默认 `/opt/cskf-lab/bin/cskf-test-binary`；规范绝对路径、无 `.`/`..`/`//`、≤240，须为自备可执行测试程序 | `test_binary` | `CSKF_TEST_BINARY` | `CSKF_TEST_BINARY_DEFAULT` / `DEFAULT_TEST_BINARY` | `--test-binary` | `ExecStart=<TEST_BINARY>`，`Type=oneshot`；安装预检存在且可执行，不带参数 |
| `<TIMER_SCHEDULE>` | string，默认 `*-*-* *:*:00`（每分钟第 0 秒）；`[A-Za-z0-9 :*.,/~+-]`、≤128；`install` 用 `systemd-analyze calendar` 复核 | `timer_schedule` | `CSKF_TIMER_SCHEDULE` | `CSKF_TIMER_SCHEDULE_DEFAULT` / `DEFAULT_TIMER_SCHEDULE` | `--timer-schedule` | `OnCalendar=<TIMER_SCHEDULE>`；每次匹配触发服务 |
| `<BOOT_DELAY>` | string，默认 `30s`；单个正数时间跨度 `^([0-9]+)(ns\|us\|ms\|sec\|min\|hr\|s\|m\|h\|d\|w)$` | `boot_delay` | `CSKF_BOOT_DELAY` | `CSKF_BOOT_DELAY_DEFAULT` / `DEFAULT_BOOT_DELAY` | `--boot-delay` | `OnBootSec=<BOOT_DELAY>`；从本次启动起的单调触发点 |
| `<LOG_PATH>` | path，绝对路径，默认 `/var/tmp/cskf-lab-test.log`；规范绝对路径、≤240；父目录须存在且可写，不得等于 `<TEST_BINARY>` | `log_path` | `CSKF_LOG_PATH` | `CSKF_LOG_PATH_DEFAULT` / `DEFAULT_LOG_PATH` | `--log-path` | `StandardOutput=append:<LOG_PATH>` 与 `StandardError=append:<LOG_PATH>` 的追加文件；`trigger` 核对存在，清理时删除 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` / `DEFAULT_CONFIG_PATH` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` / `DEFAULT_LOG_LEVEL` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有 JSON/命令行字段（非 D02 占位符）：`scope`（`system` 或 `user`，默认 `user`，命令行 `--scope`，环境变量 `CSKF_SCOPE`，常量 `DEFAULT_SCOPE`），决定单元目录、`systemctl`/`journalctl` 是否带 `--user` 与服务 `WantedBy=`；`baseline_file`（默认 `./cskf-systemd-baseline.txt`，命令行 `--baseline`，环境变量 `CSKF_BASELINE_FILE`，常量 `DEFAULT_BASELINE_FILE`），`install` 写入改前基线、`cleanup` 删除本卡基线。脚本动作：位置参数 `selftest`（默认、只读）、`render`（只读打印单元文本）、`install`、`verify`、`trigger`、`cleanup`；`--help` 打印用法并退出 0。错误分类：未知/缺值参数、格式不符、`log_level` 非枚举、显式配置不存在、单元名冲突或无标记单元文件存在、缺失 `TEST_BINARY`（`E_NOT_FOUND`）、日志父目录不存在或 `systemd-analyze calendar` 拒绝表达式退出 1（`E_ARG`）；JSON 语法/BOM/非 UTF-8/重复键/`NaN`/`Infinity`/顶层非对象/空文件/超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不是字符串退出 3（`E_VERIFY`）；配置读取权限被拒退出 4（`E_PERM`）；其他读取、工具、总线与状态失败按下方退出码表。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "unit_name": "cskf-lab-persist",
  "test_binary": "/opt/cskf-lab/bin/cskf-test-binary",
  "timer_schedule": "*-*-* *:*:00",
  "boot_delay": "30s",
  "log_path": "/var/tmp/cskf-lab-test.log",
  "scope": "user",
  "baseline_file": "./cskf-systemd-baseline.txt",
  "log_level": "INFO"
}
```

条件：仅在隔离虚拟机的一次性目录或实验用户家目录使用，测试后删除，不提交入库；`test_binary` 必须是自备的简单测试程序（例如只向标准输出打印时间并退出 0 的自编译程序），不得指向业务程序或系统敏感程序；`scope=user` 时由实验用户执行，`scope=system` 时需 root 且先做快照；默认配置不存在时跳过 JSON 层并记 WARN。JSON 块按 RFC 8259 不支持注释与尾随逗号。

检测/噪声：读取配置不改变 systemd 状态，不写单元文件；`config.loaded` 只记单元名、作用域、表达式、日志级别与是否加载了 JSON，不打印配置文件原文；未知字段只记字段名。读取配置会在主机留下文件读取审计记录（若启用 auditd/FIM），不产生网络访问。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `systemdlab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.unknown_field`、`config.default_missing`、`config.loaded`、`cmd.run`、`bus.checked`、`calendar.checked`、`tool.missing`、`binary.world_writable`、`unit.overwrite`、`install.preflight`、`baseline.saved`、`baseline.removed`、`baseline.remove_failed`、`unit.service.written`、`unit.timer.written`、`daemon.reload`、`timer.enabled`、`timer.listed`、`install.ok`、`install.rollback`、`unit.verified`、`timer.enabled.checked`、`timer.active`、`journal.checked`、`journal.unavailable`、`log_path.present`、`log_path.pending`、`service.triggered`、`log_path.checked`、`units.disable_warn`、`units.disabled`、`unit.removed`、`units.reset_failed_warn`、`units.reset_failed`、`cleanup.ok`、`selftest.ok`、`render.ok`、`action.done`、`fatal`。这些是**本卡脚本自产记录**，不是 systemd/journald 遥测；实际检测观测见收尾「对应检测观测」。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出；`--log-level DEBUG` 才会出现 `cmd.run`/`bus.checked` 等 DEBUG 行）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"systemdlab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: unit=cskf-lab-persist scope=user schedule=*-*-* *:*:00 boot=30s log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.210Z","level":"DEBUG","component":"systemdlab","event":"cmd.run","session_id":"","task_id":"","rc":0,"msg":"cmd rc=0: systemctl --user daemon-reload","duration_ms":12}
{"ts":"2026-12-23T08:00:00.320Z","level":"INFO","component":"systemdlab","event":"unit.service.written","session_id":"","task_id":"","rc":0,"msg":"unit file written: cskf-lab-persist.service","bytes":248}
{"ts":"2026-12-23T08:00:00.500Z","level":"INFO","component":"systemdlab","event":"timer.listed","session_id":"","task_id":"","rc":0,"msg":"list-timers: NEXT LEFT LAST PASSED UNIT ACTIVATES"}
{"ts":"2026-12-23T08:00:00.510Z","level":"INFO","component":"systemdlab","event":"install.ok","session_id":"","task_id":"","rc":0,"msg":"install complete: cskf-lab-persist.timer scope=user"}
```

条件：仅在已授权隔离虚拟机运行脚本时查看；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；日志中的路径使用占位或隔离靶场路径。

检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 不含配置原文、密钥或凭据；命令日志只记工具名、参数与退出码，不记录环境变量内容；`cmd.run` 的输出不落日志，`journal.checked` 只记行数。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest`/`render` 成功；`install`、`verify`、`trigger`、`cleanup` 全部预期步骤与核对通过 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、动作或缺值；`unit_name`/`timer_schedule`/`boot_delay`/`baseline_file` 格式不符；`test_binary`/`log_path` 非规范绝对路径或二者相同；`log_level` 非枚举；显式配置不存在；单元名已在别处注册或目标单元文件未带本卡标记；`TEST_BINARY` 不存在（`E_NOT_FOUND`）或不是普通文件；`LOG_PATH` 父目录不存在或为目录；`systemd-analyze calendar` 拒绝表达式；以 root 运行 `scope=user` |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `Failed to connect to bus`（无用户 systemd 会话）、`System has not been booted with systemd`、缺少 `systemctl`/`journalctl`/`systemd-analyze` 等工具、命令超时（`E_TIMEOUT`）、非权限类命令失败、配置/基线/单元文件 I/O 失败、未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型不符、`selftest` 断言失败（`E_VERIFY`）；`verify` 时单元文件缺失/无标记、定时器未 `enabled`/非 `active`、`list-timers` 不可见；`trigger` 时服务启动失败（`203/EXEC`、SELinux AVC、其他退出）、`<LOG_PATH>` 未创建；`cleanup` 时遇到无标记单元文件或仍有残留 |
| 4 | `E_PERM` | 系统级修改非 root；配置文件读取、基线/单元文件写入、`LOG_PATH` 父目录写、`TEST_BINARY` 不可执行、systemd 返回 `Access denied`/`Permission denied`、清理删除被拒时为 4（`E_PERM`） |

构建：无编译步骤（Python 3.11+ 仅标准库；保存为 `systemd_lab.py` 后可用 `python3 -m py_compile systemd_lab.py` 做语法检查，运行后删除 `__pycache__`；`systemd_lab.py` 不提交运行产生的单元文件、基线文件、`<LOG_PATH>` 或 JSONL 日志）。

校验：`python3 systemd_lab.py --selftest`（离线内存校验：读取 D02 配置、按当前 `<UNIT_NAME>`/`--scope` 渲染并断言 service/timer 关键行与标记，不调用 `systemctl`、不写系统文件；期望 `stdout` 末行 `selftest ok`、退出码 0；`stderr` 为 JSON Lines，可 `2>verify.jsonl` 后用 `jq -c . verify.jsonl` 校验；本卡未在隔离虚拟机执行 install/verify/trigger/cleanup 实测，证据状态为 `文档核对`）。

## 代码单元

源码按职责分为 10 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# systemd_lab.py 第 n/10 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `systemd_lab.py`。第 1 段为常量、错误类型与日志，第 2–5 段为命令行/配置/校验/渲染/命令封装，第 6–9 段为安装、校验、触发与清理动作，第 10 段为离线自检与入口。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向；JSON/JSONL 块不加注释，解释写在紧邻正文。

### 1. 文件头、常量、错误类型与 JSON Lines 日志

本段给出 `systemd_lab.py` 的用途、标准库导入、D02 退出码、日志级别与默认常量、字段/路径正则、`CardError` 类以及 `_one_line`/`emit_log`。`emit_log` 按 D02 第 4 节向 `stderr` 写单行 JSON，过滤低于阈值的消息，`msg`/`err` 折叠空白并截断到 256 字符，可选 `bytes`/`duration_ms` 仅在提供时出现；写失败被忽略，不影响程序退出码。默认值均为隔离靶场占位值。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# systemd_lab.py 第 1/10 段：文件头、常量、错误类型与 JSON Lines 日志
"""Linux systemd 服务与定时器持久化离线实验（R-C2X-265，仅隔离虚拟机）。

本脚本按 D02 四层配置（命令行 > CSKF_* 环境变量 > JSON > 默认值）读取参数，
渲染并管理自备测试单元 <UNIT_NAME>.service/.timer。仅用于已授权的隔离虚拟机与
自备测试程序；--selftest 和 render 只在内存中校验与渲染，不调用 systemctl、
不写单元文件。示例路径均为隔离靶场占位值。
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# D02 第 5.1 节退出码：0 成功、1 参数错误、2 内部/依赖错误、3 校验失败、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别与阈值；低于阈值的日志不写 stderr。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1}

# 组件短名固定，所有 JSON Lines 日志共用；session_id/task_id 恒为空串。
COMPONENT = "systemdlab"
# 单元文件归属标记：install 写入、cleanup 删除前必须命中，防止误删既有单元。
MARKER = "# Managed by CSKF R-C2X-265 systemd_lab.py"
# 基线文件首行标记：区分本卡生成的基线与用户原有文件。
BASELINE_MARKER = "# CSKF systemd lab baseline (R-C2X-265)"
# D02 配置上限与单字段最长字符数。
MAX_CONFIG_BYTES = 1048576
MAX_LOG_FIELD = 256

# 隔离靶场默认值：JSON 缺失时使用，与 D02 占位符表的默认值一致。
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_UNIT_NAME = "cskf-lab-persist"
DEFAULT_TEST_BINARY = "/opt/cskf-lab/bin/cskf-test-binary"
DEFAULT_TIMER_SCHEDULE = "*-*-* *:*:00"
DEFAULT_BOOT_DELAY = "30s"
DEFAULT_LOG_PATH = "/var/tmp/cskf-lab-test.log"
DEFAULT_SCOPE = "user"
DEFAULT_BASELINE_FILE = "./cskf-systemd-baseline.txt"
DEFAULT_LOG_LEVEL = "INFO"

# 本卡 JSON 已知字段：未知字段只记 WARN 字段名，不打印值。
KNOWN_FIELDS = {
    "unit_name", "test_binary", "timer_schedule", "boot_delay", "log_path",
    "scope", "baseline_file", "log_level",
}

# 字段格式：unit 名避免点号后缀混淆；路径限制为规范绝对路径；定时器表达式
# 禁止空白之外的 shell/换行字符，boot_delay 只接受一个正数时间跨度。
UNIT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
UNIT_SUFFIX_RE = re.compile(r"\.(service|timer)$", re.IGNORECASE)
ABS_PATH_RE = re.compile(r"^/[A-Za-z0-9._@+/-]{1,240}$")
BASELINE_PATH_RE = re.compile(r"^[A-Za-z0-9._@+/-]{1,260}$")
TIMER_SCHEDULE_RE = re.compile(r"^[A-Za-z0-9 :*.,/~+-]{1,128}$")
BOOT_DELAY_RE = re.compile(r"^([0-9]+)(ns|us|ms|sec|min|hr|s|m|h|d|w)$")

class CardError(Exception):
    """受控错误：携带 D02 退出码、E_* 短码与简短原因，供 main 统一输出 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail

def _one_line(text: str, limit: int = MAX_LOG_FIELD) -> str:
    """把任意文本折叠为单行并截断到 limit 字符，避免破坏 JSON Lines 行结构。"""
    # split() 同时处理空格、制表与换行，再用单空格拼回
    return " ".join(str(text).split())[:limit]

def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, bytes_count: int | None = None,
             duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败不改退出码。

    固定字段每行必出；可选字段仅在提供时输出，不写 null 占位。
    """
    # 阈值过滤：低于当前日志级别的消息直接丢弃，避免 DEBUG 细节淹没失败记录
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    record: dict[str, Any] = {
        "ts": ts,
        "level": level,
        "component": COMPONENT,
        "event": event,
        "session_id": "",
        "task_id": "",
        "rc": rc,
        "msg": _one_line(msg),
    }
    # 可选字段按需追加，err 同样折叠为单行并限长 256 字符
    if err is not None:
        record["err"] = _one_line(err)
    if bytes_count is not None:
        record["bytes"] = int(bytes_count)
    if duration_ms is not None:
        record["duration_ms"] = int(duration_ms)
    # 写 stderr；重定向/管道失败不影响调用方流程与退出码
    try:
        sys.stderr.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        sys.stderr.flush()
    except Exception:
        pass
```

条件：见卡头前提；本段另需 Python 3.11+ 标准库与可写 `stderr`（不支持时写失败被静默忽略）；默认值只用于隔离靶场占位，不写真实地址、凭据与主机信息。

检测/噪声：本段只有声明与日志写出，无系统调用；`emit_log` 产生 `stderr` JSON Lines（脚本自产记录，不是 systemd 遥测），不写配置原文、单元文件内容或环境变量值。

### 2. 命令行解析与严格 JSON 配置读取

本段实现 D02 第 3.2 节配置流程的前半：`CliOptions` 保存动作、配置路径与各字段的命令行覆盖；
`parse_args` 识别 `--help`、`--selftest`、`--config`、`--unit-name` 等参数并拒绝未知选项、动作或缺值；
`parse_json_object` 严格解析配置（拒绝 BOM、非 UTF-8、重复键、`NaN`/`Infinity`、空文件与顶层非对象）；
`read_config_bytes` 限制 1 MiB，显式配置不存在按 `E_ARG` 拒绝，默认配置缺失返回 `None` 跳过文件层。

```python
# systemd_lab.py 第 2/10 段：命令行解析与严格 JSON 配置读取
@dataclass
class CliOptions:
    """命令行解析结果：动作、是否帮助、配置路径及显式标记与各字段覆盖值。"""

    action: str = ""
    help: bool = False
    config_path: str = ""
    config_explicit: bool = False
    values: dict[str, str] = field(default_factory=dict)

ACTIONS = {"selftest", "render", "install", "verify", "trigger", "cleanup"}
CLI_VALUE_FLAGS = {
    "--unit-name": "unit_name",
    "--test-binary": "test_binary",
    "--timer-schedule": "timer_schedule",
    "--boot-delay": "boot_delay",
    "--log-path": "log_path",
    "--scope": "scope",
    "--baseline": "baseline_file",
    "--log-level": "log_level",
}

def parse_args(argv: list[str]) -> CliOptions:
    """扫描 argv：识别动作、--help/--selftest 与 D02 字段覆盖；非法输入抛 E_ARG。"""
    opts = CliOptions()
    index = 0
    while index < len(argv):
        arg = argv[index]
        # --help/-h 优先返回，不读取配置也不触发任何动作
        if arg in ("--help", "-h"):
            opts.help = True
            return opts
        # --selftest 等价于 selftest 动作；再给动作参数视为冲突
        if arg == "--selftest":
            if opts.action and opts.action != "selftest":
                raise CardError(EXIT_ARG, "E_ARG", "conflicting action and --selftest")
            opts.action = "selftest"
            index += 1
            continue
        # --config 取显式路径；空值或缺失按参数错误
        if arg == "--config":
            if index + 1 >= len(argv) or argv[index + 1] == "":
                raise CardError(EXIT_ARG, "E_ARG", "--config requires a non-empty path")
            opts.config_path = argv[index + 1]
            opts.config_explicit = True
            index += 2
            continue
        # 字段覆盖选项逐个写入 values，交由后续四层合并
        if arg in CLI_VALUE_FLAGS:
            if index + 1 >= len(argv) or argv[index + 1] == "":
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a non-empty value")
            opts.values[CLI_VALUE_FLAGS[arg]] = argv[index + 1]
            index += 2
            continue
        # 其余以 - 开头的参数不接受，避免拼写错误被静默忽略
        if arg.startswith("-"):
            raise CardError(EXIT_ARG, "E_ARG", f"unknown option: {arg}")
        # 位置参数只能是已知动作，且一次只能给一个
        if arg not in ACTIONS:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown action: {arg}")
        if opts.action and opts.action != arg:
            raise CardError(EXIT_ARG, "E_ARG", "multiple actions are not allowed")
        opts.action = arg
        index += 1
    # 未给动作时默认执行只读 selftest，避免误触发系统改动
    if not opts.action:
        opts.action = "selftest"
    return opts
```

条件：见卡头前提；本段只读取 `argv` 与 `--help` 输出，不访问磁盘、不调用 `systemctl`、不改变系统状态。

检测/噪声：无独立系统行为，随主流程（配置加载与动作分派）触发；无文件写入、无网络连接、无子进程。

```python
def usage() -> str:
    """返回本卡命令行用法与 D02 四层配置优先级说明。"""
    return (
        "systemd_lab.py (R-C2X-265, isolated lab VM only)\n"
        "usage: systemd_lab.py [OPTIONS] [ACTION]\n"
        "  ACTION: selftest (default) | render | install | verify | trigger | cleanup\n"
        "  --config <file>        JSON config (D02: CLI > env > JSON > defaults)\n"
        "  --unit-name <name>     unit name without .service/.timer suffix\n"
        "  --test-binary <path>   absolute path to self-built test program\n"
        "  --timer-schedule <s>   OnCalendar expression, e.g. '*-*-* *:*:00'\n"
        "  --boot-delay <span>    OnBootSec span, e.g. 30s or 1min\n"
        "  --log-path <path>      absolute output log path appended by service\n"
        "  --scope <system|user>  unit scope (default: user)\n"
        "  --baseline <file>      pre-change baseline file path\n"
        "  --log-level <LEVEL>    DEBUG|INFO|WARN|ERROR\n"
        "  --selftest             same as ACTION selftest (read-only)\n"
        "  --help                 print this message\n"
    )

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：同一 JSON 对象出现重复键时抛 ValueError 归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        # 重复键会让配置含义不明确，按 JSON 校验失败处理
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result

def _reject_json_constant(token: str) -> Any:
    """parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity 常量。"""
    raise ValueError(f"invalid JSON constant: {token}")

def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为严格 JSON 对象；语法/编码/结构问题按 E_JSON(3) 拒绝。"""
    # BOM 会让手写解析器与标准工具行为分叉，直接拒绝
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config file contains UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file is not valid UTF-8") from exc
    if not text.strip():
        raise CardError(EXIT_VERIFY, "E_JSON", "config file is empty")
    try:
        # 严格模式拒绝重复键与 NaN/Infinity，同时保留 JSON 语法错误
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON top-level value is not an object")
    return obj
```

条件：见卡头前提；本段只读 `argv`/配置文本与 `--help` 输出，不调用 `systemctl`、不修改文件系统；解析错误只含 JSON 异常类信息与键名。

检测/噪声：无独立系统行为，随主流程（配置加载与动作分派）触发；`--help`/`usage` 只写 `stdout`，不产生文件、进程或网络活动。

```python
def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置字节并限制 1 MiB；默认文件缺失返回 None，显式缺失按 E_ARG。"""
    try:
        # 多读 1 字节以区分「恰好 1 MiB」与「超过 1 MiB」
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found") from exc
        return None
    except IsADirectoryError as exc:
        # 路径指向目录：显式指定按参数错误，默认路径按缺失跳过文件层
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config path is a directory") from exc
        return None
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"config file read failed: {exc.__class__.__name__}") from exc
    if len(data) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file exceeds 1 MiB")
    return data
```

条件：见卡头前提；配置路径只读该文件的权限，默认 `./cskf.json` 缺失时返回 `None` 并由上层按默认值继续；不跟随符号链接做任何写入。

检测/噪声：读取配置文件会访问本地文件系统（若启用 auditd/FIM 可见文件读取记录）；不产生网络连接、单元文件或 systemd 子进程。

### 3. D02 四层配置合并与字段校验

本段实现 `Config` 与 `load_config`：按 `--config` > `CSKF_CONFIG` > 默认路径确定配置来源，
按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认常量」合并 8 个字段，JSON 字段必须是字符串。
`validate_config_values` 校验 `<UNIT_NAME>` 格式与后缀、`<TEST_BINARY>`/`<LOG_PATH>` 规范绝对路径且互不相同、
`<TIMER_SCHEDULE>` 字符集、`<BOOT_DELAY>` 正数时间跨度、`scope`、`baseline_file` 与 `log_level` 枚举，失败统一退出 1（`E_ARG`）；
最后设置日志阈值并记录未知字段、默认配置缺失与 `config.loaded` 摘要。

```python
# systemd_lab.py 第 3/10 段：D02 四层配置合并与字段校验
@dataclass
class Config:
    """校验后的运行配置：8 个配置字段与配置文件来源标记。"""

    unit_name: str
    test_binary: str
    timer_schedule: str
    boot_delay: str
    log_path: str
    scope: str
    baseline_file: str
    log_level: str
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False

def resolve_config_path(opts: CliOptions) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > 默认路径确定配置路径与是否显式指定。"""
    # 命令行路径优先且视为显式指定，缺失时不能静默回退
    if opts.config_explicit:
        return opts.config_path, True
    env_path = os.environ.get("CSKF_CONFIG", "")
    # 环境变量非空同样视为显式指定；空值与未设置等价
    if env_path:
        return env_path, True
    return DEFAULT_CONFIG_PATH, False

def env_lookup(field_name: str) -> str | None:
    """读取 CSKF_<字段名大写> 环境变量；空串视为未设置。"""
    value = os.environ.get("CSKF_" + field_name.upper())
    # 空串与缺失都返回 None，让 JSON/默认值继续生效
    return value if value not in (None, "") else None

def merge_field(field_name: str, cli_values: dict[str, str],
                json_obj: dict[str, Any], default: str) -> str:
    """按 D02 合并顺序取字段：命令行 > CSKF_* > JSON 字段 > 默认值。"""
    # 命令行值优先级最高，解析阶段已保证为非空字符串
    if field_name in cli_values:
        return cli_values[field_name]
    # 其次是非空环境变量
    env_value = env_lookup(field_name)
    if env_value is not None:
        return env_value
    # 再次是 JSON 字段，必须是字符串；类型不符归 E_VERIFY(3)
    if field_name in json_obj:
        json_value = json_obj[field_name]
        if not isinstance(json_value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"config field {field_name} must be a string")
        return json_value
    return default
```

条件：见卡头前提；本段只读取进程环境与内存中的 JSON 对象，不修改环境变量、不调用 `systemctl`、不写文件；`CSKF_*` 空值按未设置处理。

检测/噪声：无独立系统行为，随主流程（配置加载）触发；仅进程环境读取与内存字典合并，不产生文件、网络或进程事件。

```python
def _validate_absolute_path(field_name: str, value: str) -> None:
    """校验规范绝对路径：字符集、无 . / .. 组件、无 //、不以 / 结尾、≤240。"""
    # 字符集先排除空格、百分号说明符、引号与换行，避免单元文件字段注入
    if not ABS_PATH_RE.fullmatch(value) or "//" in value or value.endswith("/"):
        raise CardError(EXIT_ARG, "E_ARG",
                        f"{field_name} must be a normalized absolute path without spaces")
    # 逐段拒绝空段、. 与 ..，保证写入的路径与用户意图一致
    if any(part in ("", ".", "..") for part in value.split("/")[1:]):
        raise CardError(EXIT_ARG, "E_ARG",
                        f"{field_name} must not contain empty, . or .. path components")

def validate_config_values(values: dict[str, str]) -> None:
    """校验合并后的字段取值，失败统一抛 CardError(1, E_ARG)。"""
    unit = values["unit_name"]
    # 单元名限制字符集与长度，且不允许把 .service/.timer 后缀写进名字
    if not UNIT_NAME_RE.fullmatch(unit) or UNIT_SUFFIX_RE.search(unit):
        raise CardError(EXIT_ARG, "E_ARG",
                        "unit_name must match [A-Za-z0-9][A-Za-z0-9_.-]{0,63} "
                        "and must not end with .service or .timer")
    # ExecStart 与标准输出追加路径必须为规范绝对路径
    _validate_absolute_path("test_binary", values["test_binary"])
    _validate_absolute_path("log_path", values["log_path"])
    # 二者相同会在服务输出时污染二进制，直接拒绝
    if values["test_binary"] == values["log_path"]:
        raise CardError(EXIT_ARG, "E_ARG", "log_path must not equal test_binary")
    # OnCalendar 表达式限制字符集，避免换行与未预期控制字符
    schedule = values["timer_schedule"]
    if not TIMER_SCHEDULE_RE.fullmatch(schedule) or not schedule.strip():
        raise CardError(EXIT_ARG, "E_ARG",
                        "timer_schedule is empty or contains unsupported characters")
    # OnBootSec 只接受一个正数时间跨度（如 30s、1min、5m）
    delay_match = BOOT_DELAY_RE.fullmatch(values["boot_delay"])
    if not delay_match or int(delay_match.group(1)) <= 0:
        raise CardError(EXIT_ARG, "E_ARG",
                        "boot_delay must be a positive time span, e.g. 30s or 1min")
    # 作用域枚举：system 写 /etc/systemd/system，user 写 ~/.config/systemd/user
    if values["scope"] not in ("system", "user"):
        raise CardError(EXIT_ARG, "E_ARG", "scope must be system or user")
    # 基线文件路径允许相对路径，但拒绝 .. 与异常字符
    baseline = values["baseline_file"]
    if (not BASELINE_PATH_RE.fullmatch(baseline) or baseline.endswith("/")
            or "//" in baseline or any(part == ".." for part in baseline.split("/"))):
        raise CardError(EXIT_ARG, "E_ARG", "baseline_file format is invalid")
    if values["log_level"] not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
```

条件：见卡头前提；本段为纯内存字符串/正则校验，不访问文件系统或 systemd；任一字段不符即抛出 `E_ARG` 退出 1，不进入后续写入。

检测/噪声：无独立系统行为，随主流程（配置加载）触发；不产生文件、进程或网络事件。

```python
def load_config(opts: CliOptions) -> Config:
    """按 D02 读取并合并配置；设置日志阈值后记录未知字段、默认缺失与加载摘要。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    config_loaded = raw is not None
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    # 逐字段合并；merge_field 在 JSON 类型不符时归 E_VERIFY(3)
    merged = {
        "unit_name": merge_field("unit_name", opts.values, json_obj, DEFAULT_UNIT_NAME),
        "test_binary": merge_field("test_binary", opts.values, json_obj, DEFAULT_TEST_BINARY),
        "timer_schedule": merge_field("timer_schedule", opts.values, json_obj,
                                      DEFAULT_TIMER_SCHEDULE),
        "boot_delay": merge_field("boot_delay", opts.values, json_obj, DEFAULT_BOOT_DELAY),
        "log_path": merge_field("log_path", opts.values, json_obj, DEFAULT_LOG_PATH),
        "scope": merge_field("scope", opts.values, json_obj, DEFAULT_SCOPE),
        "baseline_file": merge_field("baseline_file", opts.values, json_obj,
                                     DEFAULT_BASELINE_FILE),
        "log_level": merge_field("log_level", opts.values, json_obj, DEFAULT_LOG_LEVEL),
    }
    validate_config_values(merged)
    # 校验通过后设置日志阈值，后续 WARN/INFO 才按配置过滤
    _LOG_STATE["threshold"] = LOG_LEVELS[merged["log_level"]]
    for key in sorted(json_obj):
        if key not in KNOWN_FIELDS:
            # 未知字段只记字段名，不打印字段值，避免误放敏感信息进日志
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key}")
    if not config_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK,
                 "default config missing; defaults used")
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: unit={merged['unit_name']} scope={merged['scope']} "
             f"schedule={merged['timer_schedule']} boot={merged['boot_delay']} "
             f"log_level={merged['log_level']} json_loaded={str(config_loaded).lower()}")
    return Config(
        unit_name=merged["unit_name"],
        test_binary=merged["test_binary"],
        timer_schedule=merged["timer_schedule"],
        boot_delay=merged["boot_delay"],
        log_path=merged["log_path"],
        scope=merged["scope"],
        baseline_file=merged["baseline_file"],
        log_level=merged["log_level"],
        config_path=path,
        config_loaded=config_loaded,
    )
```

条件：见卡头前提；本段在读取配置后完成校验与日志阈值设置，之后动作层才调用 `systemctl`；默认配置缺失时按默认常量继续并记 WARN。

检测/噪声：无独立系统行为，随主流程（各动作启动前）触发；仅进程内合并与 `stderr` 自产 JSON Lines，不产生文件修改、网络或 systemd 进程。

### 4. 作用域路径、归属标记与单元文件渲染

本段把配置映射到路径与单元文本：`unit_dir` 对系统级返回 `/etc/systemd/system`，
对用户级返回 `${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/`；
`unit_file_paths` 拼出 `<UNIT_NAME>.service` 与 `<UNIT_NAME>.timer`；`is_lab_unit_file`/`is_lab_baseline` 只读文件头部检查归属标记；
`render_service` 与 `render_timer` 按清单字段生成单元文件，服务 `WantedBy` 随作用域取 `multi-user.target` 或 `default.target`，
定时器固定 `WantedBy=timers.target`，并在首行写归属标记。

```python
# systemd_lab.py 第 4/10 段：作用域路径、归属标记与单元文件渲染
def unit_dir(scope: str) -> Path:
    """返回作用域对应的单元目录：系统级 /etc/systemd/system，用户级 XDG 配置目录。"""
    if scope == "system":
        return Path("/etc/systemd/system")
    # 用户级遵循 XDG_CONFIG_HOME，未设置时落在 ~/.config/systemd/user
    xdg_base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg_base and os.path.isabs(xdg_base):
        return Path(xdg_base) / "systemd" / "user"
    return Path.home() / ".config" / "systemd" / "user"

def unit_file_paths(unit_name: str, scope: str) -> tuple[Path, Path]:
    """返回 (service 路径, timer 路径)，只做路径拼接不创建目录。"""
    directory = unit_dir(scope)
    return directory / f"{unit_name}.service", directory / f"{unit_name}.timer"

def _read_head(path: Path, limit: int = 4096) -> str | None:
    """读取文件前 limit 字符，用于识别归属标记；任何 OSError 返回 None。"""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read(limit)
    except OSError:
        return None

def is_lab_unit_file(path: Path) -> bool:
    """判断单元文件前 5 行是否含本卡 MARKER，避免误改或误删既有单元。"""
    head = _read_head(path)
    if head is None:
        return False
    # 只看前 5 行，防止正文中偶然出现同样注释被误判为归属标记
    for line in head.splitlines()[:5]:
        if line.strip().startswith(MARKER):
            return True
    return False

def is_lab_baseline(path: Path) -> bool:
    """判断基线文件首行是否为 BASELINE_MARKER，保护用户已有的基线文件。"""
    head = _read_head(path)
    if head is None or not head.splitlines():
        return False
    return head.splitlines()[0].strip().startswith(BASELINE_MARKER)

def render_service(cfg: Config) -> str:
    """渲染 oneshot 服务单元：标记、Description、Type/ExecStart/日志追加与安装目标。"""
    # 系统级启用目标为 multi-user.target，用户级为 default.target
    wanted_by = "multi-user.target" if cfg.scope == "system" else "default.target"
    lines = [
        f"{MARKER} unit={cfg.unit_name}",
        "[Unit]",
        f"Description=CSKF lab systemd oneshot test ({cfg.unit_name})",
        "",
        "[Service]",
        "Type=oneshot",
        f"ExecStart={cfg.test_binary}",
        # append: 在服务启动时打开或创建 LOG_PATH，不截断已有内容
        f"StandardOutput=append:{cfg.log_path}",
        f"StandardError=append:{cfg.log_path}",
        "",
        "[Install]",
        f"WantedBy={wanted_by}",
    ]
    return "\n".join(lines) + "\n"

def render_timer(cfg: Config) -> str:
    """渲染定时器单元：OnBootSec/OnCalendar/Unit 与 timers.target 安装目标。"""
    lines = [
        f"{MARKER} unit={cfg.unit_name}",
        "[Unit]",
        f"Description=CSKF lab systemd timer test ({cfg.unit_name})",
        "",
        "[Timer]",
        # 两个触发条件并存：开机后单调延迟与墙钟日历表达式
        f"OnBootSec={cfg.boot_delay}",
        f"OnCalendar={cfg.timer_schedule}",
        f"Unit={cfg.unit_name}.service",
        "",
        "[Install]",
        "WantedBy=timers.target",
    ]
    return "\n".join(lines) + "\n"

def render_units(cfg: Config) -> tuple[str, str]:
    """返回 (service 文本, timer 文本)，供 install 写入与 selftest/render 使用。"""
    return render_service(cfg), render_timer(cfg)
```

条件：见卡头前提；本段只做路径拼接、读取文件头部与内存字符串渲染，不创建目录、不写文件、不调用 `systemctl`；用户级遵循 `XDG_CONFIG_HOME`，未设置时使用 `~/.config/systemd/user`。

检测/噪声：无独立系统行为，随主流程（install/render/selftest）触发；`is_lab_unit_file`/`is_lab_baseline` 只读文件头部，若启用审计/FIM 可能留下读取记录；`render_*` 纯内存，不产生单元文件或进程。

### 5. 作用域权限、子进程环境与 systemd 前置检查

本段封装动作层共用的系统交互：`require_scope` 对系统级要求 root、对用户级拒绝 root；
`require_tools` 检查 `systemctl`/`journalctl` 等工具是否存在；`systemctl_prefix`/`journalctl_prefix` 按作用域追加 `--user`；
`child_env` 只给用户级子进程补齐缺失的 `XDG_RUNTIME_DIR` 与 `DBUS_SESSION_BUS_ADDRESS`（不覆盖已有值、不改当前进程环境）；
`run_cmd` 用参数列表调用 `subprocess.run`，超时归 `E_TIMEOUT`，非零退出交 `_raise_cmd_error` 按 stderr 分类（`Failed to connect to bus`、未以 systemd 引导、权限/SELinux 拒绝）；
`check_bus` 用 `show-environment` 验证总线可达并在 `Failed to connect to bus` 时提示登录会话与 linger 的区别；`check_calendar` 用 `systemd-analyze calendar` 复核表达式，工具缺失只 WARN。

```python
# systemd_lab.py 第 5/10 段：作用域权限、子进程环境与 systemd 前置检查
def require_scope(cfg: Config) -> None:
    """系统级要求 root，用户级拒绝 root；不符时分别抛 E_PERM 与 E_ARG。"""
    # 系统级单元目录属于 root，非 root 写入必然失败，提前按权限错误退出
    if cfg.scope == "system" and os.geteuid() != 0:
        raise CardError(EXIT_PERM, "E_PERM", "scope=system requires root")
    # 用户级必须由实验用户执行，否则会写进 root 自己的 ~/.config/systemd/user
    if cfg.scope == "user" and os.geteuid() == 0:
        raise CardError(EXIT_ARG, "E_ARG", "scope=user must run as the lab user, not root")

def require_tools(names: list[str]) -> None:
    """确认所需 systemd 工具在 PATH 中，缺失时记录 tool.missing 并按 E_INTERNAL 退出。"""
    for name in names:
        if shutil.which(name) is None:
            emit_log("WARN", "tool.missing", EXIT_INTERNAL, f"required tool not found: {name}")
            raise CardError(EXIT_INTERNAL, "E_INTERNAL", f"required tool not found: {name}")

def systemctl_prefix(cfg: Config) -> list[str]:
    """返回 systemctl 参数前缀：用户级带 --user，系统级不带。"""
    return ["systemctl", "--user"] if cfg.scope == "user" else ["systemctl"]

def journalctl_prefix(cfg: Config) -> list[str]:
    """返回 journalctl 参数前缀，与 systemctl 的作用域保持一致。"""
    return ["journalctl", "--user"] if cfg.scope == "user" else ["journalctl"]

def child_env(cfg: Config) -> dict[str, str]:
    """为子进程准备环境；用户级缺省补齐运行目录与总线地址，不覆盖调用方已有值。"""
    env = os.environ.copy()
    if cfg.scope != "user":
        return env
    # 补缺不覆盖：只填空值，避免改动已登录会话显式设置的路径
    runtime = env.get("XDG_RUNTIME_DIR", "").strip()
    if not runtime:
        runtime = f"/run/user/{os.getuid()}"
        env["XDG_RUNTIME_DIR"] = runtime
    if not env.get("DBUS_SESSION_BUS_ADDRESS", "").strip():
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    return env

def _argv_text(argv: list[str]) -> str:
    """把参数列表拼成单行日志文本；只用于日志，绝不交给 shell 执行。"""
    return " ".join(argv)

def run_cmd(argv: list[str], cfg: Config, *, timeout: int = 30,
            check: bool = True) -> subprocess.CompletedProcess[str]:
    """执行命令并写 DEBUG cmd.run；超时归 E_TIMEOUT，非零退出交 _raise_cmd_error。"""
    started = time.monotonic()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                              env=child_env(cfg), check=False)
    except FileNotFoundError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", f"command not found: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CardError(EXIT_INTERNAL, "E_TIMEOUT",
                        f"command timed out after {timeout}s: {argv[0]}") from exc
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", f"command failed to start: {argv[0]}") from exc
    duration_ms = int((time.monotonic() - started) * 1000)
    emit_log("DEBUG", "cmd.run", 0 if proc.returncode == 0 else EXIT_INTERNAL,
             f"cmd rc={proc.returncode}: {_argv_text(argv)}", duration_ms=duration_ms)
    if check and proc.returncode != 0:
        _raise_cmd_error(argv, proc)
    return proc

def _raise_cmd_error(argv: list[str], proc: subprocess.CompletedProcess[str]) -> None:
    """按 stderr 分类命令失败：权限/SELinux、用户总线不可达、未用 systemd 引导、其他。"""
    stderr = (proc.stderr or "").strip()
    combined = f"{stderr} {proc.stdout or ''}"
    # 权限文本与 SELinux 拒绝都归退出 4；具体 AVC 细节留在 stderr，日志只记摘要
    if re.search(r"permission denied|access denied|operation not permitted", combined, re.I):
        raise CardError(EXIT_PERM, "E_PERM",
                        f"{argv[0]} permission denied: {_one_line(stderr, 160)}")
    # 用户总线不可达：常见于未登录会话或运行目录/总线变量缺失
    if "Failed to connect to bus" in combined:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"{argv[0]} cannot reach systemd bus; run in a login session for the "
                        "lab user and check XDG_RUNTIME_DIR/DBUS_SESSION_BUS_ADDRESS")
    if "System has not been booted with systemd" in combined:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", f"{argv[0]} requires systemd as PID 1")
    raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                    f"{argv[0]} failed rc={proc.returncode}: {_one_line(stderr, 160)}")

def check_bus(cfg: Config) -> None:
    """用 show-environment 验证当前作用域能连上 systemd 管理器，失败时给出排查方向。"""
    argv = systemctl_prefix(cfg) + ["show-environment"]
    proc = run_cmd(argv, cfg, timeout=15, check=False)
    if proc.returncode != 0:
        stderr = proc.stderr or ""
        # linger 只保证注销/重启后仍有用户管理器，不能凭空修复当前会话的总线连接
        if "Failed to connect to bus" in stderr:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                            "Failed to connect to bus: run inside a login session of the lab "
                            "user; enable-linger only keeps the user manager after logout/reboot")
        _raise_cmd_error(argv, proc)
    emit_log("DEBUG", "bus.checked", EXIT_OK, f"systemd bus reachable: scope={cfg.scope}")

def check_calendar(cfg: Config) -> None:
    """用 systemd-analyze calendar 复核 <TIMER_SCHEDULE>；工具缺失只 WARN 不阻断。"""
    if shutil.which("systemd-analyze") is None:
        emit_log("WARN", "tool.missing", EXIT_OK,
                 "systemd-analyze not found; calendar expression left to regex validation")
        return
    argv = ["systemd-analyze", "calendar", cfg.timer_schedule]
    proc = run_cmd(argv, cfg, timeout=15, check=False)
    if proc.returncode != 0:
        raise CardError(EXIT_ARG, "E_ARG",
                        "timer_schedule rejected by systemd-analyze calendar: "
                        f"{_one_line(proc.stderr or '', 120)}")
    # 输出含 Next elapse 等时间推算，只摘首行做摘要，避免多行撑宽日志
    first = _first_line(proc.stdout or "")
    emit_log("INFO", "calendar.checked", EXIT_OK,
             f"calendar ok: {cfg.timer_schedule} -> {_one_line(first, 120)}")
```

条件：见卡头前提；`systemctl --user` 需实验用户已有可用的用户 systemd 管理器（或 `loginctl enable-linger <USER>` 配合有效 `XDG_RUNTIME_DIR`/`DBUS_SESSION_BUS_ADDRESS`）；`systemctl` 系统级需 root；`run_cmd` 不带 shell、不联网；`systemd-analyze calendar` 缺失仅 WARN，安装预检会检查系统作用域与工具。

检测/噪声：`check_bus` 调 `systemctl show-environment` 只读管理器状态，会在进程审计中留下 `systemctl` 执行记录；`check_calendar` 调 `systemd-analyze` 为纯本地计算；`child_env` 只在子进程环境补变量，不写当前会话；`run_cmd` 的 `DEBUG cmd.run` 只记 argv 与耗时，不记环境变量内容。

### 6. 安装预检、基线采集与文件写入

本段把“改前检查与留证”落成函数：`check_test_binary` 检查 `<TEST_BINARY>` 存在、为普通文件、可执行，可执行但全局可写时记 `binary.world_writable` WARN；
`check_log_parent` 确认 `<LOG_PATH>` 不是目录且父目录存在可写；`registered_unit_names` 读 `list-unit-files --no-legend` 取得已注册单元，供重名检查；
`preflight` 串联权限、工具、总线、表达式、路径、已有无标记单元与基线文件归属，任何拒绝覆盖都在此抛出；
`collect_baseline` 采集 `list-timers --all` 与 `list-unit-files --type=service,timer --no-legend`，加首行 `BASELINE_MARKER` 与 UTC 时间戳；
`atomic_write_text` 通过同目录临时文件 `fsync` + `os.replace` 落盘并设权限；`save_baseline` 以 0600 写基线，拒绝覆盖非本卡基线。

```python
# systemd_lab.py 第 6/10 段：安装预检、基线采集与基线写入
def _first_line(text: str) -> str:
    """返回首个非空行并去掉首尾空白，用于从命令输出提取单行摘要。"""
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""

def check_test_binary(cfg: Config) -> None:
    """检查 <TEST_BINARY> 存在、是普通文件、可执行；全局可写只 WARN 不改权限。"""
    path = Path(cfg.test_binary)
    # 缺失与目录/设备等非普通文件分别归 E_NOT_FOUND 与 E_ARG
    if not path.exists():
        raise CardError(EXIT_ARG, "E_NOT_FOUND", f"test_binary not found: {cfg.test_binary}")
    if not path.is_file():
        raise CardError(EXIT_ARG, "E_ARG", f"test_binary is not a regular file: {cfg.test_binary}")
    if not os.access(path, os.X_OK):
        raise CardError(EXIT_PERM, "E_PERM", f"test_binary is not executable: {cfg.test_binary}")
    try:
        mode = path.stat().st_mode
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", "cannot stat test_binary") from exc
    # 全局可写二进制可被其他用户替换；靶场内提示风险，由实验者自行修正权限
    if mode & stat.S_IWOTH:
        emit_log("WARN", "binary.world_writable", EXIT_OK,
                 f"test_binary is world-writable: {cfg.test_binary}")

def check_log_parent(cfg: Config) -> None:
    """检查 <LOG_PATH> 不是目录且父目录存在、可写，避免 append: 导致服务启动失败。"""
    log_path = Path(cfg.log_path)
    if log_path.is_dir():
        raise CardError(EXIT_ARG, "E_ARG", f"log_path is a directory: {cfg.log_path}")
    parent = log_path.parent
    if not parent.is_dir():
        raise CardError(EXIT_ARG, "E_ARG", f"log_path parent directory missing: {parent}")
    # os.access 只做粗检；服务运行身份是否有权创建文件仍以 trigger 实际结果为准
    if not os.access(parent, os.W_OK | os.X_OK):
        raise CardError(EXIT_PERM, "E_PERM", f"log_path parent not writable: {parent}")

def registered_unit_names(cfg: Config) -> set[str]:
    """读取当前作用域已注册的 service/timer 单元名，防止与既有单元重名。"""
    argv = systemctl_prefix(cfg) + ["list-unit-files", "--type=service,timer", "--no-legend"]
    proc = run_cmd(argv, cfg, timeout=20, check=True)
    names: set[str] = set()
    for line in (proc.stdout or "").splitlines():
        columns = line.split()
        # 第一列为单元名；跳过空行与异常短行
        if columns:
            names.add(columns[0])
    return names

def preflight(cfg: Config) -> None:
    """install 前统一检查权限、工具、总线、表达式、路径、目标单元与基线文件。"""
    require_scope(cfg)
    require_tools(["systemctl", "journalctl"])
    check_bus(cfg)
    check_calendar(cfg)
    check_test_binary(cfg)
    check_log_parent(cfg)
    service_path, timer_path = unit_file_paths(cfg.unit_name, cfg.scope)
    for path in (service_path, timer_path):
        # 同名文件必须带本卡标记；非普通文件或无标记一律拒绝覆盖
        if path.exists():
            if not path.is_file():
                raise CardError(EXIT_ARG, "E_ARG", f"unit path is not a regular file: {path}")
            if not is_lab_unit_file(path):
                raise CardError(EXIT_ARG, "E_ARG",
                                f"refusing to overwrite unit without lab marker: {path}")
            emit_log("WARN", "unit.overwrite", EXIT_OK,
                     f"existing lab unit will be rewritten: {path}")
    registered = registered_unit_names(cfg)
    # 已注册但目标路径没有文件：可能是系统包或手工单元同名，直接拒绝
    for suffix, path in ((".service", service_path), (".timer", timer_path)):
        if cfg.unit_name + suffix in registered and not path.exists():
            raise CardError(EXIT_ARG, "E_ARG",
                            f"unit name already registered elsewhere: {cfg.unit_name + suffix}")
    baseline = Path(cfg.baseline_file)
    if baseline.exists() and not is_lab_baseline(baseline):
        raise CardError(EXIT_ARG, "E_ARG",
                        f"refusing to overwrite non-lab baseline file: {cfg.baseline_file}")
    emit_log("INFO", "install.preflight", EXIT_OK,
             f"preflight ok: unit={cfg.unit_name} scope={cfg.scope}")

def collect_baseline(cfg: Config) -> str:
    """采集改前状态文本：list-timers --all 与 list-unit-files(service,timer)。"""
    timers = run_cmd(systemctl_prefix(cfg) + ["list-timers", "--all"], cfg, timeout=20)
    files = run_cmd(systemctl_prefix(cfg) + ["list-unit-files", "--type=service,timer",
                                             "--no-legend"], cfg, timeout=20)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return "\n".join([
        BASELINE_MARKER,
        f"# captured_at={stamp} scope={cfg.scope} unit={cfg.unit_name}",
        "## list-timers --all",
        (timers.stdout or "").rstrip("\n"),
        "## list-unit-files --type=service,timer --no-legend",
        (files.stdout or "").rstrip("\n"),
        "",
    ])

def _unlink_quiet(path: Path) -> None:
    """尽力删除文件，忽略不存在与 OSError，用于临时文件与回滚清理。"""
    try:
        path.unlink()
    except OSError:
        pass

def atomic_write_text(path: Path, text: str, mode: int) -> None:
    """同目录临时文件写入并 fsync 后 os.replace；失败清理临时文件并按错误类型抛出。"""
    temp = path.with_name(f".{path.name}.cskf-tmp-{os.getpid()}")
    try:
        with open(temp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    except PermissionError as exc:
        _unlink_quiet(temp)
        raise CardError(EXIT_PERM, "E_PERM", f"write denied: {path}") from exc
    except OSError as exc:
        _unlink_quiet(temp)
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"write failed: {path}: {exc.__class__.__name__}") from exc

def save_baseline(cfg: Config) -> Path:
    """把改前基线写到 <BASELINE_FILE>（0600）；父目录缺失或非本卡基线时拒绝。"""
    path = Path(cfg.baseline_file)
    if not path.parent.is_dir():
        raise CardError(EXIT_ARG, "E_ARG", f"baseline parent directory missing: {path.parent}")
    if path.exists() and not is_lab_baseline(path):
        raise CardError(EXIT_ARG, "E_ARG", f"refusing to overwrite non-lab baseline: {path}")
    text = collect_baseline(cfg)
    atomic_write_text(path, text, 0o600)
    emit_log("INFO", "baseline.saved", EXIT_OK, f"baseline saved: {path}",
             bytes_count=len(text.encode("utf-8")))
    return path
```

条件：见卡头前提；`preflight` 需对应作用域权限与可达的 systemd 总线，`TEST_BINARY` 为自备程序；`baseline_file` 父目录须已存在，已有同名文件必须带 `BASELINE_MARKER`；基线捕获的 `list-timers`/`list-unit-files` 仅是改前状态文本，不自动还原 systemd 配置。

检测/噪声：`preflight` 调 `systemctl list-unit-files`、`show-environment`、`systemd-analyze` 与文件 `stat`/`access`；`save_baseline` 写入一份带标记的基线文件（若启用 auditd/FIM 可见写入），其中包含改前定时器与单元清单，应按靶场内部资料妥善保存并在清理时删除；不产生网络、不修改单元文件。

### 7. 单元文件快照、带标记写入与回滚

本段提供写入安全网：`snapshot_units` 记录两个目标单元文件当前字节（不存在记 `None`）；
`write_units` 先确保用户级目录存在（`mkdir(mode=0o700, exist_ok=True)`），按快照后原子写入 service 与 timer 并分别记 `unit.service.written`/`unit.timer.written`，任一写入失败调用 `restore_unit_snapshot` 恢复原状再抛出；
`restore_unit_snapshot` 有旧内容则原子写回，无旧内容则删除新文件；`disable_lab_units` 执行 `systemctl [--user] disable --now <UNIT_NAME>.timer <UNIT_NAME>.service`，默认对非零退出只记 `units.disable_warn`；
`rollback_installed` 在安装失败时尽力串起停用、恢复快照、`daemon-reload`、`reset-failed`、删除本卡基线，自身异常只记 ERROR 并提示恢复虚拟机快照。

```python
# systemd_lab.py 第 7/10 段：单元文件快照、带标记写入与回滚
def snapshot_units(cfg: Config) -> dict[Path, bytes | None]:
    """记录两个单元文件当前字节（不存在记 None），供写入失败或回滚时恢复。"""
    snapshot: dict[Path, bytes | None] = {}
    for path in unit_file_paths(cfg.unit_name, cfg.scope):
        if not path.exists():
            snapshot[path] = None
            continue
        try:
            snapshot[path] = path.read_bytes()
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", f"unit file read denied: {path}") from exc
        except OSError as exc:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                            f"unit file read failed: {path}") from exc
    return snapshot

def restore_unit_snapshot(snapshot: dict[Path, bytes | None]) -> bool:
    """按快照恢复单元文件：有旧字节则写回，无旧字节则删除；返回是否全部成功。"""
    all_ok = True
    for path, old in snapshot.items():
        try:
            if old is None:
                if path.exists():
                    path.unlink()
            else:
                # 旧文件由本卡上一轮写入，按 UTF-8 文本与 0644 权限恢复
                atomic_write_text(path, old.decode("utf-8"), 0o644)
        except (CardError, OSError, UnicodeDecodeError):
            all_ok = False
    return all_ok

def write_units(cfg: Config) -> list[Path]:
    """原子写两个带 MARKER 的单元文件；任一失败按快照恢复后重新抛出。"""
    service_text, timer_text = render_units(cfg)
    service_path, timer_path = unit_file_paths(cfg.unit_name, cfg.scope)
    directory = unit_dir(cfg.scope)
    # 用户级目录可能尚不存在：仅建最后一级并收紧权限；系统级目录必须事先存在
    try:
        directory.mkdir(mode=0o700, parents=False, exist_ok=True)
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"unit directory create denied: {directory}") from exc
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"unit directory create failed: {directory}") from exc
    snapshot = snapshot_units(cfg)
    try:
        atomic_write_text(service_path, service_text, 0o644)
        emit_log("INFO", "unit.service.written", EXIT_OK,
                 f"unit file written: {service_path.name}",
                 bytes_count=len(service_text.encode("utf-8")))
        atomic_write_text(timer_path, timer_text, 0o644)
        emit_log("INFO", "unit.timer.written", EXIT_OK,
                 f"unit file written: {timer_path.name}",
                 bytes_count=len(timer_text.encode("utf-8")))
    except CardError:
        restore_unit_snapshot(snapshot)
        raise
    return [service_path, timer_path]

def disable_lab_units(cfg: Config, *, check: bool = False) -> int:
    """停用并停止 timer 与 service；check=False 时非零退出只 WARN，用于清理与回滚。"""
    argv = systemctl_prefix(cfg) + ["disable", "--now",
                                    f"{cfg.unit_name}.timer", f"{cfg.unit_name}.service"]
    proc = run_cmd(argv, cfg, timeout=30, check=False)
    if proc.returncode != 0 and check:
        _raise_cmd_error(argv, proc)
    if proc.returncode != 0:
        emit_log("WARN", "units.disable_warn", EXIT_OK,
                 f"disable --now returned rc={proc.returncode}: "
                 f"{_one_line(proc.stderr or '', 120)}")
    else:
        emit_log("INFO", "units.disabled", EXIT_OK,
                 f"disabled and stopped: {cfg.unit_name}.timer/.service")
    return proc.returncode

def rollback_installed(cfg: Config, snapshot: dict[Path, bytes | None], rc: int) -> None:
    """安装中途失败的尽力回滚：停用、恢复快照、重载、reset-failed、删本卡基线。"""
    try:
        disable_lab_units(cfg, check=False)
        if not restore_unit_snapshot(snapshot):
            emit_log("ERROR", "install.rollback", rc,
                     "unit file restore incomplete; restore the VM snapshot")
        # 重载与 reset-failed 都是尽力而为，单独失败不跳出回滚
        run_cmd(systemctl_prefix(cfg) + ["daemon-reload"], cfg, timeout=20, check=False)
        run_cmd(systemctl_prefix(cfg) + ["reset-failed",
                                         f"{cfg.unit_name}.service", f"{cfg.unit_name}.timer"],
                cfg, timeout=20, check=False)
        baseline = Path(cfg.baseline_file)
        if baseline.exists() and is_lab_baseline(baseline):
            baseline.unlink()
            emit_log("INFO", "baseline.removed", EXIT_OK, f"baseline removed: {baseline}")
        emit_log("WARN", "install.rollback", rc,
                 "rollback attempted; verify no residue with systemctl list-timers --all")
    except Exception as exc:
        # 回滚自身失败不能覆盖原始错误，只记录类型并提示用快照兜底
        emit_log("ERROR", "install.rollback", rc,
                 f"rollback error: {exc.__class__.__name__}; restore the VM snapshot")
```

条件：见卡头前提；写入目标为 `<UNIT_NAME>.service`/`<UNIT_NAME>.timer`，系统级 `/etc/systemd/system` 需已存在且为 root，用户级目录可创建为 0700；`cleanup`/回滚调用 `disable --now` 容错执行；`rollback_installed` 只处理本卡创建的单元与基线，不负责删除 `<LOG_PATH>` 或撤销 linger。

检测/噪声：`write_units` 以新文件名临时文件 + `os.replace` 写入单元目录（临时文件短暂出现后消失），会触发单元目录审计/FIM 与 `systemctl` 重载日志；`disable --now` 会留下 `systemctl` 执行与 systemd 停用日志；回滚的 `daemon-reload`/`reset-failed` 同样可审计；无网络访问。

### 8. 定时器启用与 install 动作

本段实现清单中的安装链路：`list_timers_text` 调 `systemctl [--user] list-timers --all`，把首行摘要记入 `timer.listed`；
`timer_row_visible` 在输出中按空白切列查找 `<UNIT_NAME>.timer`，兼容表头换行导致的多行表头；
`enable_timer` 执行 `systemctl [--user] enable --now <UNIT_NAME>.timer`，由定时器建立 `timers.target.wants` 符号链接并立即启动，服务本身不单独 `enable`；
`install_action` 依次执行 `preflight` → 快照 → `save_baseline` → `write_units` → `daemon-reload` → `enable --now` → `list-timers --all` 核对，任何 `CardError` 或意外异常都先调用 `rollback_installed` 再重新抛出，全部成功时记 `install.ok`。

```python
# systemd_lab.py 第 8/10 段：定时器启用与 install 动作
def list_timers_text(cfg: Config) -> str:
    """执行 list-timers --all 并返回原始输出；首行摘要写入 timer.listed。"""
    argv = systemctl_prefix(cfg) + ["list-timers", "--all"]
    proc = run_cmd(argv, cfg, timeout=20)
    text = (proc.stdout or "").rstrip("\n")
    emit_log("INFO", "timer.listed", EXIT_OK,
             f"list-timers: {_one_line(_first_line(text) or 'empty', 160)}")
    return text

def timer_row_visible(text: str, unit_name: str) -> bool:
    """在 list-timers 输出中按列查找 <UNIT_NAME>.timer，兼容换行表头。"""
    target = unit_name + ".timer"
    for line in text.splitlines():
        # 单元名是独立一列，用 split() 避免子串误命中更长的单元名
        if target in line.split():
            return True
    return False

def enable_timer(cfg: Config) -> None:
    """执行 enable --now <UNIT_NAME>.timer；只启用定时器，服务由 Unit= 激活。"""
    argv = systemctl_prefix(cfg) + ["enable", "--now", f"{cfg.unit_name}.timer"]
    run_cmd(argv, cfg, timeout=30)
    emit_log("INFO", "timer.enabled", EXIT_OK,
             f"enabled and started: {cfg.unit_name}.timer")

def install_action(cfg: Config) -> None:
    """预检、留基线、写单元、重载、启用并核对 list-timers；失败回滚后重抛。"""
    preflight(cfg)
    snapshot = snapshot_units(cfg)
    save_baseline(cfg)
    try:
        write_units(cfg)
        run_cmd(systemctl_prefix(cfg) + ["daemon-reload"], cfg, timeout=30)
        emit_log("INFO", "daemon.reload", EXIT_OK, "daemon-reload complete")
        enable_timer(cfg)
        text = list_timers_text(cfg)
        if not timer_row_visible(text, cfg.unit_name):
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"{cfg.unit_name}.timer not visible in list-timers --all")
        emit_log("INFO", "install.ok", EXIT_OK,
                 f"install complete: {cfg.unit_name}.timer scope={cfg.scope}")
    except CardError as exc:
        rollback_installed(cfg, snapshot, exc.code)
        raise
    except Exception as exc:
        # 未预期异常同样回滚，再包装成 E_INTERNAL，避免留下半启用状态
        rollback_installed(cfg, snapshot, EXIT_INTERNAL)
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"unexpected install error: {exc.__class__.__name__}") from exc
```

条件：见卡头前提；`scope=system` 需 root，`scope=user` 需实验用户登录会话与可达总线；`install` 会真实写入单元目录、改动 systemd 状态并写基线，只在快照后的隔离虚拟机执行；`list-timers` 需定时器已 `enable --now`，若此时不可见按 `E_VERIFY` 回滚；本卡不自动开启 linger。

检测/噪声：`install_action` 会写入两个单元文件与 `timers.target.wants` 符号链接、写基线文件，并调用 `daemon-reload` 与 `enable --now`，在启用 auditd watch、FIM、systemd journal 与进程审计的主机上留下对应记录；`enable --now` 立即触发一次服务启动（可由 `journalctl -u <UNIT_NAME>.service` 看到）；本卡脚本的 JSONL 只是自产记录。

### 9. verify、trigger 与 cleanup 动作

本段实现运行期核对与撤销：`_state_of` 封装 `systemctl [--user] is-enabled|is-active <unit>`，返回退出码与首行状态；
`journal_verify` 调 `journalctl [--user] -u <UNIT_NAME>.service -n 20 -o short-iso`，只记行数与字节数，日志不可用时仅 WARN；
`verify_action` 要求两个单元文件带标记存在、定时器 `enabled` 且 `active`、`list-timers --all` 中可见，并提示 oneshot 服务退出后 `inactive` 属正常；
`trigger_action` 先记录 `<LOG_PATH>` 原大小，再 `systemctl [--user] start <UNIT_NAME>.service`，把 `203/EXEC` 归为 `E_VERIFY`、权限/SELinux 拒绝归为 `E_PERM`，启动后核对 `<LOG_PATH>` 存在；`verify_no_residue` 核对单元文件、enabled/active 状态与 `list-timers` 均无残留；`cleanup_action` 依次 `disable --now`、删带标记文件、`daemon-reload`、`reset-failed`、`verify_no_residue`，最后删除本卡基线并记 `cleanup.ok`。

```python
# systemd_lab.py 第 9/10 段：verify、trigger 与 cleanup 动作
def _state_of(cfg: Config, verb: str, unit: str) -> tuple[int, str]:
    """执行 systemctl is-<verb> 并返回 (退出码, 首行状态)，用于 enabled/active 核对。"""
    argv = systemctl_prefix(cfg) + [f"is-{verb}", unit]
    proc = run_cmd(argv, cfg, timeout=15, check=False)
    return proc.returncode, (_first_line(proc.stdout or "") or "unknown")

def journal_verify(cfg: Config) -> None:
    """读取 journalctl -u <UNIT_NAME>.service 最近 20 行；日志不可用只 WARN 不判失败。"""
    argv = journalctl_prefix(cfg) + ["-u", f"{cfg.unit_name}.service",
                                     "--no-pager", "-n", "20", "-o", "short-iso"]
    proc = run_cmd(argv, cfg, timeout=20, check=False)
    if proc.returncode != 0:
        # 用户级日志可能未持久化或无记录，只记摘要，不把 verify 判失败
        emit_log("WARN", "journal.unavailable", EXIT_OK,
                 f"journalctl rc={proc.returncode}: {_one_line(proc.stderr or '', 120)}")
        return
    text = proc.stdout or ""
    line_count = len([line for line in text.splitlines() if line.strip()])
    emit_log("INFO", "journal.checked", EXIT_OK,
             f"journal lines={line_count} for {cfg.unit_name}.service",
             bytes_count=len(text.encode("utf-8")))

def verify_action(cfg: Config) -> None:
    """核对单元文件带标记存在、timer enabled/active、list-timers 可见并读取 journal。"""
    require_scope(cfg)
    require_tools(["systemctl", "journalctl"])
    check_bus(cfg)
    service_path, timer_path = unit_file_paths(cfg.unit_name, cfg.scope)
    for path in (service_path, timer_path):
        if not path.is_file() or not is_lab_unit_file(path):
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"lab unit file missing or unmarked: {path}")
    rc, state = _state_of(cfg, "enabled", f"{cfg.unit_name}.timer")
    if rc != 0 or state not in ("enabled", "enabled-runtime"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"timer not enabled: state={state}")
    emit_log("INFO", "timer.enabled.checked", EXIT_OK,
             f"is-enabled: {cfg.unit_name}.timer={state}")
    rc, state = _state_of(cfg, "active", f"{cfg.unit_name}.timer")
    if rc != 0 or state != "active":
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"timer not active: state={state}")
    emit_log("INFO", "timer.active", EXIT_OK,
             f"is-active: {cfg.unit_name}.timer={state}")
    if not timer_row_visible(list_timers_text(cfg), cfg.unit_name):
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        f"{cfg.unit_name}.timer not visible in list-timers --all")
    journal_verify(cfg)
    # oneshot 服务退出后为 inactive 属正常；提示核查 journal 与 LOG_PATH 而不是判失败
    emit_log("INFO", "unit.verified", EXIT_OK,
             f"verify ok: unit={cfg.unit_name} scope={cfg.scope}; "
             "oneshot service inactive after exit is normal")

def trigger_action(cfg: Config) -> None:
    """手动启动 oneshot 服务并核对 <LOG_PATH>；区分 203/EXEC、SELinux/权限与日志缺失。"""
    require_scope(cfg)
    require_tools(["systemctl"])
    check_bus(cfg)
    log_path = Path(cfg.log_path)
    before = log_path.stat().st_size if log_path.is_file() else -1
    argv = systemctl_prefix(cfg) + ["start", f"{cfg.unit_name}.service"]
    proc = run_cmd(argv, cfg, timeout=30, check=False)
    if proc.returncode != 0:
        stderr = proc.stderr or ""
        # 203/EXEC 表示 exec 阶段失败：路径、执行位、noexec 挂载或 SELinux 标签需逐项核对
        if "203/EXEC" in stderr or "status=203" in stderr:
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            "service failed with 203/EXEC: check ExecStart path, execute bit, "
                            "noexec mount and SELinux label")
        if re.search(r"permission denied|access denied|avc:.*denied", stderr, re.I):
            raise CardError(EXIT_PERM, "E_PERM",
                            "service start denied by permission or SELinux policy")
        _raise_cmd_error(argv, proc)
    emit_log("INFO", "service.triggered", EXIT_OK,
             f"started: {cfg.unit_name}.service")
    # systemctl start 对 Type=oneshot 会等待进程退出，一般无需 sleep 即可看到追加结果
    if log_path.is_file():
        after = log_path.stat().st_size
        if before >= 0 and after == before:
            emit_log("WARN", "log_path.pending", EXIT_OK,
                     f"log_path exists but did not grow during trigger: {cfg.log_path}")
        else:
            emit_log("INFO", "log_path.present", EXIT_OK,
                     f"log_path present: {cfg.log_path}", bytes_count=after)
    else:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        f"log_path not created after service exit: {cfg.log_path}")
    emit_log("INFO", "log_path.checked", EXIT_OK, f"log check complete: {cfg.log_path}")

def verify_no_residue(cfg: Config) -> None:
    """清理后核对单元文件已删、timer 未 enabled/active、list-timers 无本卡条目。"""
    service_path, timer_path = unit_file_paths(cfg.unit_name, cfg.scope)
    for path in (service_path, timer_path):
        if path.exists():
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"unit file residue after cleanup: {path}")
    rc, state = _state_of(cfg, "enabled", f"{cfg.unit_name}.timer")
    if state in ("enabled", "enabled-runtime"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"timer still enabled after cleanup: {state}")
    rc, state = _state_of(cfg, "active", f"{cfg.unit_name}.timer")
    if rc == 0 and state in ("active", "activating", "reloading"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"timer still active after cleanup: {state}")
    rc, state = _state_of(cfg, "active", f"{cfg.unit_name}.service")
    if rc == 0 and state in ("active", "activating", "reloading"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"service still active after cleanup: {state}")
    if timer_row_visible(list_timers_text(cfg), cfg.unit_name):
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        f"{cfg.unit_name}.timer still listed after cleanup")

def cleanup_action(cfg: Config) -> None:
    """停用并删除带标记单元、重载、reset-failed、核对无残留并删除本卡基线。"""
    require_scope(cfg)
    require_tools(["systemctl"])
    check_bus(cfg)
    # 部分安装状态下服务可能从未加载，disable --now 的非零退出交给残留核对兜底
    disable_lab_units(cfg, check=False)
    service_path, timer_path = unit_file_paths(cfg.unit_name, cfg.scope)
    for path in (service_path, timer_path):
        if not path.exists():
            continue
        if not is_lab_unit_file(path):
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"refusing to remove unit without lab marker: {path}")
        try:
            path.unlink()
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", f"unit file remove denied: {path}") from exc
        except OSError as exc:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                            f"unit file remove failed: {path}") from exc
        emit_log("INFO", "unit.removed", EXIT_OK, f"unit file removed: {path.name}")
    run_cmd(systemctl_prefix(cfg) + ["daemon-reload"], cfg, timeout=30)
    emit_log("INFO", "daemon.reload", EXIT_OK, "daemon-reload complete")
    reset_argv = systemctl_prefix(cfg) + ["reset-failed",
                                          f"{cfg.unit_name}.service", f"{cfg.unit_name}.timer"]
    reset_proc = run_cmd(reset_argv, cfg, timeout=20, check=False)
    if reset_proc.returncode != 0:
        emit_log("WARN", "units.reset_failed_warn", EXIT_OK,
                 f"reset-failed returned rc={reset_proc.returncode}: "
                 f"{_one_line(reset_proc.stderr or '', 120)}")
    else:
        emit_log("INFO", "units.reset_failed", EXIT_OK,
                 f"reset-failed done: {cfg.unit_name}.service/.timer")
    verify_no_residue(cfg)
    baseline = Path(cfg.baseline_file)
    if baseline.exists():
        if not is_lab_baseline(baseline):
            # 非本卡基线不删除，留给实验者人工处理
            emit_log("WARN", "baseline.remove_failed", EXIT_OK,
                     f"baseline is not a lab baseline; left untouched: {baseline}")
        else:
            try:
                baseline.unlink()
                emit_log("INFO", "baseline.removed", EXIT_OK,
                         f"baseline removed: {baseline}")
            except OSError:
                emit_log("WARN", "baseline.remove_failed", EXIT_OK,
                         f"baseline remove failed: {baseline}")
    emit_log("INFO", "cleanup.ok", EXIT_OK,
             f"cleanup complete: unit={cfg.unit_name} scope={cfg.scope}")
```

条件：见卡头前提；`verify` 要求之前已 `install` 且定时器处于 `enabled`/`active`；`trigger` 要求单元已由 `install` 写入并加载，服务以当前配置的 `<TEST_BINARY>`/`<LOG_PATH>` 运行；`cleanup` 只删除带本卡标记的单元文件与本卡基线，不删除 `<LOG_PATH>`、不撤销 linger，也不删除用户级单元目录；残留核对以 `list-timers`、`is-enabled`、`is-active` 与文件存在性为准。

检测/噪声：`verify`/`trigger`/`cleanup` 会产生 `systemctl`/`journalctl` 进程执行记录（auditd 可审计）；`trigger` 留下一次服务启动、oneshot 退出与 `<LOG_PATH>` 追加；`cleanup` 留下 `disable --now`、文件删除、`daemon-reload`、`reset-failed` 与 systemd journal 中的停用/删除记录；脚本自身 JSONL 不属于系统遥测。

### 10. 离线自检与程序入口

本段收束程序：`_expect_card_error` 断言给定调用必须抛出指定退出码的 `CardError`，用于验证参数校验与严格 JSON 解析；
`selftest_action` 完全离线，断言 service 单元含标记、`Type=oneshot`、`ExecStart=<TEST_BINARY>`、`StandardOutput/StandardError=append:<LOG_PATH>` 与作用域对应的 `WantedBy`，timer 单元含标记、`OnBootSec=<BOOT_DELAY>`、`OnCalendar=<TIMER_SCHEDULE>`、`Unit=<UNIT_NAME>.service` 与 `WantedBy=timers.target`；
同时覆盖严格 JSON（重复键、BOM、`NaN`、顶层非对象）、`validate_config_values` 拒绝非法单元名、非法作用域与零延迟、`timer_row_visible` 按列匹配及 `_one_line` 折叠换行；全部通过后向 `stdout` 打印 `selftest ok` 并记 `selftest.ok`；
`main` 先处理 `--help`，再按四层规则加载配置并分派 `selftest`/`render`/`install`/`verify`/`trigger`/`cleanup`，`CardError` 统一转为 `fatal` 日志并返回其退出码，未预期异常只记类名并返回 2。

```python
# systemd_lab.py 第 10/10 段：离线自检与程序入口
def _expect_card_error(action: Any, expected_code: int) -> None:
    """断言 action() 抛出指定退出码的 CardError，否则抛出 AssertionError。"""
    try:
        action()
    except CardError as exc:
        if exc.code != expected_code:
            raise AssertionError(f"expected code {expected_code}, got {exc.code}") from exc
        return
    raise AssertionError(f"expected CardError code {expected_code} but call returned")

def selftest_action(cfg: Config) -> None:
    """离线内存自检：渲染断言、配置校验器、严格 JSON 解析与摘要函数。"""
    service_text, timer_text = render_units(cfg)
    wanted_by = "multi-user.target" if cfg.scope == "system" else "default.target"
    # 服务单元关键行逐项核对，确保与清单字段一致
    service_expected = [
        MARKER, "Type=oneshot", f"ExecStart={cfg.test_binary}",
        f"StandardOutput=append:{cfg.log_path}",
        f"StandardError=append:{cfg.log_path}", f"WantedBy={wanted_by}",
    ]
    for line in service_expected:
        if line not in service_text.splitlines():
            raise AssertionError(f"service unit missing expected line: {line}")
    # timer 单元关键行逐项核对，确保与清单字段一致
    timer_expected = [
        MARKER, f"OnBootSec={cfg.boot_delay}", f"OnCalendar={cfg.timer_schedule}",
        f"Unit={cfg.unit_name}.service", "WantedBy=timers.target",
    ]
    for line in timer_expected:
        if line not in timer_text.splitlines():
            raise AssertionError(f"timer unit missing expected line: {line}")
    # Description 行必须存在且带单元名，避免空描述
    if f"Description=CSKF lab systemd oneshot test ({cfg.unit_name})" not in service_text:
        raise AssertionError("service unit missing Description with unit name")
    if not service_text.endswith("\n") or not timer_text.endswith("\n"):
        raise AssertionError("rendered unit text must end with newline")
    # 严格 JSON：合法对象可解析，重复键/BOM/NaN/顶层数组都按 E_JSON 拒绝
    if parse_json_object(b'{"unit_name":"cskf-lab-persist"}') != {"unit_name": "cskf-lab-persist"}:
        raise AssertionError("valid JSON object did not round-trip")
    _expect_card_error(lambda: parse_json_object(b'{"a":1,"a":2}'), EXIT_VERIFY)
    _expect_card_error(lambda: parse_json_object(b"\xef\xbb\xbf{}"), EXIT_VERIFY)
    _expect_card_error(lambda: parse_json_object(b'{"a":NaN}'), EXIT_VERIFY)
    _expect_card_error(lambda: parse_json_object(b"[]"), EXIT_VERIFY)
    # 校验器：复制当前合法配置后逐项破坏，确认按 E_ARG 拒绝
    base = {
        "unit_name": cfg.unit_name, "test_binary": cfg.test_binary,
        "timer_schedule": cfg.timer_schedule, "boot_delay": cfg.boot_delay,
        "log_path": cfg.log_path, "scope": cfg.scope,
        "baseline_file": cfg.baseline_file, "log_level": cfg.log_level,
    }
    bad_name = dict(base)
    bad_name["unit_name"] = "bad name"
    _expect_card_error(lambda: validate_config_values(bad_name), EXIT_ARG)
    bad_scope = dict(base)
    bad_scope["scope"] = "global"
    _expect_card_error(lambda: validate_config_values(bad_scope), EXIT_ARG)
    bad_delay = dict(base)
    bad_delay["boot_delay"] = "0s"
    _expect_card_error(lambda: validate_config_values(bad_delay), EXIT_ARG)
    # 行匹配辅助与摘要折叠
    row = f"12:00:00 UTC 1min left - {cfg.unit_name}.timer {cfg.unit_name}.service"
    if not timer_row_visible(row, cfg.unit_name):
        raise AssertionError("timer_row_visible did not find timer row")
    if timer_row_visible(f"{cfg.unit_name}.timer.bak", cfg.unit_name):
        raise AssertionError("timer_row_visible matched a longer unit name")
    if _one_line(" a\n b\tc ") != "a b c":
        raise AssertionError("_one_line did not collapse whitespace")
    sys.stdout.write("selftest ok\n")
    emit_log("INFO", "selftest.ok", EXIT_OK,
             f"selftest ok: unit={cfg.unit_name} scope={cfg.scope}")

def main(argv: list[str]) -> int:
    """入口：解析参数、加载配置、分派动作；CardError 转 fatal 日志与退出码。"""
    try:
        opts = parse_args(argv)
        if opts.help:
            sys.stdout.write(usage())
            return EXIT_OK
        cfg = load_config(opts)
        if opts.action == "render":
            # render 只把两份单元文本写到 stdout，不写文件、不调用 systemctl
            service_text, timer_text = render_units(cfg)
            sys.stdout.write(service_text + "\n" + timer_text)
            emit_log("INFO", "render.ok", EXIT_OK,
                     f"rendered unit={cfg.unit_name} scope={cfg.scope}")
        elif opts.action == "selftest":
            selftest_action(cfg)
        elif opts.action == "install":
            install_action(cfg)
        elif opts.action == "verify":
            verify_action(cfg)
        elif opts.action == "trigger":
            trigger_action(cfg)
        elif opts.action == "cleanup":
            cleanup_action(cfg)
        else:
            # 解析阶段已限制动作集合，这里兜底防止后续新增动作漏接
            raise CardError(EXIT_ARG, "E_ARG", f"unknown action: {opts.action}")
        emit_log("INFO", "action.done", EXIT_OK,
                 f"action={opts.action} unit={cfg.unit_name} scope={cfg.scope}")
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, f"{exc.short}: {exc.detail}", err=exc.short)
        return exc.code
    except Exception as exc:
        # 未预期异常不向用户打印 traceback，只记异常类名
        emit_log("ERROR", "fatal", EXIT_INTERNAL,
                 f"E_INTERNAL: unexpected {exc.__class__.__name__}")
        return EXIT_INTERNAL

# 直接运行脚本时把命令行参数交给 main，退出码透传给 shell
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：见卡头前提；`selftest` 只读当前配置（默认 `./cskf.json` 缺失则用默认值）与内存对象，不调用 `systemctl`/`journalctl`/`systemd-analyze`/`loginctl`，不写文件；`main` 在动作执行前按 D02 加载配置，`--help` 不加载配置；未预期异常不打印 traceback。

检测/噪声：无独立系统行为，随主流程（配置加载与动作分派）触发；默认配置存在时留下一次配置文件读取记录（若启用审计/FIM）；`selftest` 只向 `stdout` 写 `selftest ok` 与向 `stderr` 写 JSONL，不产生网络、单元文件或 systemd 子进程。

## 预期行为与失败分支

| 场景 | 触发方式 | 预期行为与可观测结果 | 退出码 / 短码 |
| --- | --- | --- | --- |
| 成功安装（`scope=user` 或 `scope=system`） | 实验用户处于登录会话、`<TEST_BINARY>` 可执行、`<LOG_PATH>` 父目录可写，执行 `python3 systemd_lab.py install` | 预检通过并写基线；写入两份带标记单元；`daemon-reload`；`enable --now <UNIT_NAME>.timer` 建立 `timers.target.wants/<UNIT_NAME>.timer`；`list-timers --all` 可见本卡定时器；`verify` 通过 | 0（`E_OK`） |
| 成功校验与手动触发 | 已 `install` 且定时器处于启用状态 | `is-enabled` 为 `enabled`、`is-active` 定时器为 `active`；`journalctl -u <UNIT_NAME>.service` 有服务记录；`trigger` 后 `<LOG_PATH>` 存在或增长；oneshot 服务退出后 `inactive` 属正常 | 0（`E_OK`） |
| 无用户会话/总线不可达 | 未登录或会话环境残缺时执行 `systemctl --user` 动作 | `check_bus`/`run_cmd` 把 `Failed to connect to bus` 归为 `E_INTERNAL` 并提示在实验用户登录会话执行；`install` 在预检阶段失败，不写单元 | 2（`E_INTERNAL`） |
| 未开启 linger | 用户级安装后注销或重启 | 当前会话内定时器可用；注销/重启后用户管理器不常驻，定时器不会按计划触发；需实验者另行 `loginctl enable-linger <USER>`，脚本不自动修改 linger | —（非脚本错误） |
| 路径缺失/不可执行 `203/EXEC` | `<TEST_BINARY>` 被删、无执行位、解释器路径错误、位于 `noexec` 挂载或 SELinux 上下文拒绝时 `trigger` | `systemctl start` 返回非零且 stderr/journal 带 `203/EXEC`/`status=203`；`trigger_action` 按 `E_VERIFY` 失败；应在 `journalctl -u <UNIT_NAME>.service` 与 `ls -Z <TEST_BINARY>` 核查路径、权限、挂载与 SELinux 标签 | 3（`E_VERIFY`） |
| SELinux/权限拒绝 | 单元文件或目录标签不符、非 root 写系统级、删除/读取被拒 | 命令 stderr 含 `Permission denied`/`Access denied`/`AVC ... denied` 时按 `E_PERM` 退出；`cleanup` 删除被拒同样为 `E_PERM`；需检查 `ls -Z` 标签与属主并重新授权 | 4（`E_PERM`） |
| `<LOG_PATH>` 不可用 | 父目录不存在、为目录或不可写；服务退出后文件未创建 | 预检阶段父目录缺失按 `E_ARG`、不可写按 `E_PERM`；`trigger` 后未创建按 `E_VERIFY` 报错；文件已存在但未增长只记 `log_path.pending` WARN，提示检查测试程序输出 | 1 / 4 / 3 |
| 既有单元或重名冲突 | 目标目录已有无本卡标记的同名文件，或 systemd 已注册同名单元但目标路径无文件 | `install` 在预检拒绝覆盖，不写基线、不重载、不启用；本卡前一轮带标记文件可重写并记 `unit.overwrite` WARN | 1（`E_ARG`） |
| 配置/JSON 问题 | JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB；字段非字符串 | 不进入动作层，无系统改动；配置读取被拒为权限错误，显式配置缺失或字段非法为参数错误 | 3（`E_JSON`/`E_VERIFY`）、4（`E_PERM`）、1（`E_ARG`） |
| 清理后仍有残留 | 单元文件未删、定时器仍 `enabled`/`active`、`list-timers` 仍列出本卡条目 | `verify_no_residue` 按 `E_VERIFY` 失败；若目标单元无本卡标记则 `cleanup` 拒绝删除并退出 3 | 3（`E_VERIFY`） |
| 安装中途失败 | `daemon-reload`、`enable --now` 或 `list-timers` 核对失败 | 触发 `rollback_installed`：停用、恢复旧快照或删除新文件、重载、`reset-failed`、删除本卡基线并记 `install.rollback` WARN；原始退出码保留；回滚自身异常记 ERROR 并提示恢复虚拟机快照 | 原始退出码（1–4） |

补充说明：`Type=oneshot` 的 `<UNIT_NAME>.service` 退出后回到 `inactive` 是正常状态，`is-active` 对它显示 `inactive` 不能单独判为失败，应看 `journalctl -u <UNIT_NAME>.service` 与 `<LOG_PATH>`；定时器失效、未启用或未重载时 `verify` 报 `E_VERIFY`。脚本只在 `install`/`verify`/`trigger`/`cleanup` 访问 systemd，`selftest`/`render`/`--help` 只读或纯内存。

## 对应检测观测

本卡脚本自产的 JSON Lines 不是系统遥测；防守方在主机侧应关注以下独立来源（当前仅做文档核对，**本卡未在实机采集 auditd/journald 样本**）：

- **单元文件与目录写入**：auditd watch `/etc/systemd/system`、`/etc/systemd/user`、实验用户家目录下的 `.config/systemd/user`（按部署将 `$HOME` 展开为实际绝对路径写入规则文件），监控 `create`/`open`/`write`/`truncate`/`rename`/`unlink`/`renameat`；FIM/AIDE 亦会记录 `<UNIT_NAME>.service`/`.timer` 的新增与重写。
- **启用链接与 linger**：watch `/etc/systemd/system/timers.target.wants`、`~/.config/systemd/user/timers.target.wants`（`enable --now` 建立/删除符号链接）以及 `/var/lib/systemd/linger`（`loginctl enable-linger <USER>` 创建该用户的 linger 文件）。
- **进程与命令审计**：`execve` 记录 `systemctl`、`journalctl`、`loginctl`、`systemd-analyze` 的参数（如 `daemon-reload`、`enable --now <UNIT_NAME>.timer`、`disable --now`、`reset-failed`），`PPID/UID` 可关联到实验用户或 root 会话。
- **systemd/journald 日志**：`journalctl -u <UNIT_NAME>.service` 可见 `Starting`/`Started`、服务退出状态与 `Failed` 记录；`203/EXEC`、SELinux AVC 会在命令 stderr 与 journal 中出现；`journalctl -u <UNIT_NAME>.timer`、`systemctl list-timers` 的变化反映定时器启停；定时器的周期性触发表现为服务启动记录按 `<TIMER_SCHEDULE>` 重复出现（启动早期另有 `<BOOT_DELAY>` 后的首次触发）。
- **文件产物**：`<LOG_PATH>` 由 `StandardOutput=append:` 在服务启动时打开/创建并持续追加；改前基线文件 `./cskf-systemd-baseline.txt` 的写入与删除也会留下文件审计记录（仅脚本使用）。
- **ATT&CK 映射**：systemd 服务创建/修改对应 T1543.002（Create or Modify System Process: Systemd Service），systemd 定时器对应 T1053.006（Scheduled Task/Job: Systemd Timer）。仅用于防守关联，不据此推断真实攻击归属。

参考示例 auditd 规则骨架（隔离靶场文档核对用，未加载、未验证命中，规则文件位置与 `-k` 键名按部署调整）：

```conf
-w /etc/systemd/system -p wa -k cskf_systemd_system
-w /etc/systemd/system/timers.target.wants -p wa -k cskf_systemd_timer_link
-w /etc/systemd/user -p wa -k cskf_systemd_user
```

用户级 `~/.config/systemd/user` 与 `/var/lib/systemd/linger` 的 watch 需按实验用户实际家目录与发行版路径写入持久规则；`journalctl` 的日志是否保存在重启后取决于 volatile/persistent 配置。机制与检测细节见 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 2.1–2.3 节与 [Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md)；后者标注“未在 Linux 主机上执行采集、规则未生成未命中验证”，本卡沿用相同证据边界。

## 清理与回滚

1. **脚本清理**：在相同配置（相同 `<UNIT_NAME>`、`scope`、`baseline_file`）下执行 `python3 systemd_lab.py cleanup`（用户级用实验用户，系统级用 root）。它依次执行 `systemctl [--user] disable --now <UNIT_NAME>.timer <UNIT_NAME>.service` → 只删除带 `MARKER` 的两份单元文件 → `daemon-reload` → `reset-failed` → 核对单元文件、`is-enabled`、`is-active` 与 `list-timers --all` 无残留 → 删除本卡基线文件。脚本不删除 `<LOG_PATH>`、不撤销 linger，也不删除用户级单元目录。
2. **手工等价命令（用户级）**：

```bash
systemctl --user disable --now <UNIT_NAME>.timer <UNIT_NAME>.service
rm -f ~/.config/systemd/user/<UNIT_NAME>.service ~/.config/systemd/user/<UNIT_NAME>.timer
systemctl --user daemon-reload
systemctl --user reset-failed <UNIT_NAME>.service <UNIT_NAME>.timer
systemctl --user list-timers --all
systemctl --user is-enabled <UNIT_NAME>.timer; systemctl --user is-active <UNIT_NAME>.timer
```

3. **手工等价命令（系统级，仅在快照后的隔离虚拟机由 root 执行）**：

```bash
systemctl disable --now <UNIT_NAME>.timer <UNIT_NAME>.service
rm -f /etc/systemd/system/<UNIT_NAME>.service /etc/systemd/system/<UNIT_NAME>.timer
systemctl daemon-reload
systemctl reset-failed <UNIT_NAME>.service <UNIT_NAME>.timer
systemctl list-timers --all
```

4. **linger 撤销**：只有实验者曾自行执行 `loginctl enable-linger "$(id -un)"` 时才执行 `loginctl disable-linger "$(id -un)"`，随后核对 `/var/lib/systemd/linger` 下不再有该用户的 linger 文件；脚本从未修改 linger，清理也不应顺带关闭其他用户的 linger。
5. **日志与临时产物**：确认观测完毕后删除本次实验产生的 `<LOG_PATH>`（脚本 `cleanup` 不自动删）、`./cskf-systemd-baseline.txt`（若脚本未能删除）、`verify.jsonl`、临时 `cskf.json` 以及运行 Python 产生的 `__pycache__`；用户级目录若由本实验新建且已为空，可用 `rmdir ~/.config/systemd/user` 删除（非空时 `rmdir` 会拒绝，不强制递归删除）。
6. **回滚**：`install` 中途失败时 `rollback_installed` 已尽力停用、恢复旧快照或删新文件、重载、`reset-failed` 并删本卡基线；若日志出现 `rollback error`、`unit file restore incomplete` 或清理后仍有残留，直接关闭隔离虚拟机并恢复快照。恢复后可按基线文件内捕获的 `list-timers --all` 与 `list-unit-files --type=service,timer --no-legend` 输出逐项比对，确认回到改前状态。
7. **清理核对**：`systemctl [--user] list-timers --all` 不再列出 `<UNIT_NAME>.timer`；`is-enabled <UNIT_NAME>.timer` 不再返回 `enabled`/`enabled-runtime`；`is-active` 定时器与 oneshot 服务均不处于 `active`/`activating`/`reloading`；两个单元文件不存在；本卡基线文件不存在；重复执行 `cleanup` 仍返回 0 且无残留。

## 来源与许可

### 库内文件与上游参考

- [建设目标](../../../../项目文档/建设目标.md)、[数据契约](../../../../项目文档/数据契约.md)「代码卡」、[公共约定 D02](../../../../项目文档/代码卡组装/公共约定.md)、[写作规范](../../../../项目文档/写作规范.md)、[查询指南](../../../../项目文档/查询指南.md) 与 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 的 R-C2X-265 条目：卡头字段、占位符/日志/退出码。
<!-- 旧版草稿行（生成时混入乱码，仅保留为注释）：<|place_holder_mm_span_0442|> -->
- 服务与定时器字段：`WantedBy=` 随作用域取 `multi-user.target` 或 `default.target`，定时器为 `timers.target`；并记录改前基线、覆盖失败分支与清理无残留。
- [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 2.1–2.3 节：系统级单元、用户级单元、定时器/套接字/路径单元的检测观测与 auditd watch 方向。
- [Linux cron 与 systemd 服务注释](../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md)：系统级与用户级单元创建/清理原子、`loginctl enable-linger` 与 `/var/lib/systemd/linger/`。
- [Linux 持久化核对](../../../Linux/Linux攻击面/命令卡/持久化.md)：systemd 定时器的 `enable --now`、`list-timers --all`、`disable --now` 等核对命令。

### 官方文档与外部核对

- systemd 官方手册：[systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)、[systemd.timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html)、[systemctl](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html)、[journalctl](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html)、[loginctl](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html)、[systemd-analyze](https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html)：核对 `[Unit]`/`[Service]`/`[Install]` 字段、`Type=oneshot`、`ExecStart=`、`StandardOutput=`/`StandardError=append:`、`WantedBy=multi-user.target`/`default.target`/`timers.target`、`OnBootSec=`/`OnCalendar=`/`Unit=`、`enable --now`、`list-timers --all`、`reset-failed`、`enable-linger` 与 `systemd-analyze calendar` 的语义。
- MITRE ATT&CK：[T1543.002 Systemd Service](https://attack.mitre.org/techniques/T1543/002/)、[T1053.006 Systemd Timer](https://attack.mitre.org/techniques/T1053/006/)：核对技术编号与名称。
- 核对日期：2026-12-23。证据状态：`文档核对`（本卡未在隔离虚拟机执行 `install`/`verify`/`trigger`/`cleanup`，未编译 Python，未采集 auditd/journald 实机记录；卡片所引 JSONL 日志为虚构示意）。

### 许可

- 本卡原创文字与示例脚本按项目 MIT 许可发布；systemd 手册页与文档归 systemd 项目所有，按原许可引用其字段与语义；MITRE ATT&CK 技术编号与名称按其使用条款引用。未复制第三方长段落或整文件。
- 取得日期：2026-12-23。来源核对方式：库内相对链接 + 官方手册在线核对；运行时证据状态：`文档核对`。



