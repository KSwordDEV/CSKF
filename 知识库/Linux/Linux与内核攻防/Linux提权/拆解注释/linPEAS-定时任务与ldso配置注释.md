# linPEAS：定时任务、systemd 与 ld.so/PATH 配置注释

本文只做静态注释，绑定 `上游原文/peass/linPEAS/builder/linpeas_parts/` 下脚本的实际行号。代码块是上游原文节选（标题标出源行范围），保留的语句与变量名未改动，`...` 表示删去的中间行；代码块外的段落是补写说明。完整原文以各链接文件为准。PEASS-ng 为 GPL-3.0，提交与取得日期见文末。未运行 linPEAS，也未执行 crontab、systemctl 等命令（下文中被引用到的命令仅说明脚本会读什么）。

这四块对应"配置面"提权：谁以 root 身份周期性地执行什么（cron、systemd、at），以及 root 进程加载代码时从哪里找（ld.so 配置、PATH）。共同结构是：先列出配置原文，再对"可被非 root 写入的路径"染色。

## 1. cron：先全量列出，再按特征做被动探测

原文 `4_procs_crons_timers_srvcs_sockets/7_Cron_jobs.sh`，`7_Cron_jobs.sh:655-666`：

```bash
  print_2title "Check for vulnerable cron jobs" "T1053.003"
  ...
  print_3title "Cron jobs list" "T1053.003"
  command -v crontab 2>/dev/null || echo_not_found "crontab"
  crontab -l 2>/dev/null | tr -d "\r" | sed -${E} "s,$Wfolders,${SED_RED_YELLOW},g" | ...
  command -v incrontab 2>/dev/null || echo_not_found "incrontab"
  incrontab -l 2>/dev/null
  ls -alR /etc/cron* /var/spool/cron/crontabs /var/spool/anacron 2>/dev/null | ...
  cat /etc/cron* /etc/at* /etc/anacrontab /var/spool/cron/crontabs/* /etc/incron.d/* /var/spool/incron/* 2>/dev/null | tr -d "\r" | grep -v "^#" | sed -${E} "s,$Wfolders,${SED_RED_YELLOW},g" | ...
  grep -Hn '^PATH=' /etc/crontab /etc/cron.d/* 2>/dev/null | ...
  grep -RInE 'pg_basebackup|run-parts|crontab-ui' /etc/crontab /etc/cron.d /etc/anacrontab /var/spool/cron/crontabs /etc/incron.d /var/spool/incron 2>/dev/null | ...
```

注释：

- 665 行专门找 `/etc/crontab` 与 `/etc/cron.d/*` 里的 `PATH=` 行并把 `Wfolders`（可写目录列表正则）染色：cron 里的 PATH 若含可写目录，则 cron 任务里以相对命令名调用的程序（如 `tar`、`run-parts` 内的脚本）会被 PATH 中先出现的那一个替换。
- 666 行列出三个特定关键字：`pg_basebackup`（PostgreSQL 备份：若 cron 以 root 跑且输出目录可写，可配合写入/覆盖）、`run-parts`（默认执行目录内所有文件，目录可写即命令注入）、`crontab-ui`（Web 前端管理 cron 的程序，配置/认证面）。它们被作为"已知易错形态"的采样，而不是穷举。
- 663-664 行的 `ls -alR` 与 `cat` 都是只读：分别给权限位与内容。664 行 `tr -d "\r"` 去掉 CR，防止隐藏的 `\r` 影响行尾解析（686-691 行又专门找含 `\r` 的 cron 文件）。
- 检测提示：脚本读的是 `/etc/cron*` 等路径当前内容；攻击者若在两次枚举之间新增条目，需要在文件完整性/auditd 里发现。

## 2. cron 的被动探针：只读配置、不运行任务

原文 `7_Cron_jobs.sh:667-678`：

```bash
  print_3title "Root cron literal log inputs (passive review)" "T1053.003"
  cron_log_input_probe /etc/crontab /etc/cron.d/* /var/spool/cron/crontabs/root /var/spool/cron/root
  cron_replaceable_script_probe /etc/crontab /etc/cron.d/* /var/spool/cron/crontabs/root /var/spool/cron/root
  cron_ansible_glob_probe /etc/crontab /etc/cron.d/* /var/spool/cron/crontabs/root /var/spool/cron/root
  echo "Only readable root entries were inspected; private crontabs and other schedules may be invisible."
  print_3title "GNU tar cron wildcard inputs (passive review)" "T1053.003"
  cron_tar_wildcard_probe /etc/crontab /etc/cron.d/* /var/spool/cron/crontabs/* /var/spool/cron/*
  ...
  print_3title "Root cron process arguments (passive review)" "T1053.003"
  cron_process_args_probe /etc/crontab /etc/cron.d/* /var/spool/cron/crontabs/root /var/spool/cron/root
  ...
  cron_chkrootkit_static_probe
```

注释：

- 五个探针各有指向：`log_input_probe` 找 root cron 里以明文文件名作为日志输入的命令（可借此对其日志文件做软链/内容注入）；`replaceable_script_probe` 找 cron 调用的脚本本身可写；`ansible_glob_probe` 找 root cron 中用通配符（如 `*.yml`）指向可写目录的 ansible 调用（新增一个文件即被 root 执行）；`tar_wildcard_probe` 找 `tar *` 这类通配解包（`--checkpoint-action` 或 `-I` 选项注入）；`process_args_probe` 找 cron 命令行里参数指向可写文件的进程。命名里的 `probe` 都只是"读配置文本"的匹配，不触发任务。
- 三个 `echo` 明确声明漏报范围：`Only readable root entries were inspected; private crontabs and other schedules may be invisible.`（671、674、677 行）——非 root 看不到的 root 私有 crontab 无法检查。
- 这些探针函数定义在 `variables/` 或其它 parts 文件里（`7_Cron_jobs.sh` 的第 9 行 `Functions Used` 注明了依赖），本文不展开其内部。

## 3. chkrootkit slapper 的静态匹配

原文 `7_Cron_jobs.sh:16-48`（节选）：

```bash
# Inspect only conventional installed script paths for the old slapper loop
# assignment defect. Never run the script or inspect its temporary-file inputs.
cron_chkrootkit_static_probe() (
  ...
    chkrootkit_size=$(dd if="$chkrootkit_file" bs=65537 count=1 2>/dev/null | wc -c | tr -d '[:space:]') || continue
    ...
    chkrootkit_match=$(dd if="$chkrootkit_file" bs=65536 count=1 2>/dev/null | LC_ALL=C awk '
      NR > 256 { exit }
      /^[[:space:]]*slapper[[:space:]]*\([[:space:]]*\)[[:space:]]*\{/ {
        inside = 1; start = NR; files = loop = guard_line = 0; next
      }
      ...
        if ($0 ~ /^[[:space:]]*SLAPPER_FILES=/ && $0 ~ /tmp\//) files = 1
        if ($0 ~ /^[[:space:]]*for[[:space:]]+i[[:space:]]+in[[:space:]]+\$\{SLAPPER_FILES\};[[:space:]]*do/) loop = 1
        if (loop && $0 ~ /^[[:space:]]*if[[:space:]]+\[[[:space:]]+-f[[:space:]]+\$\{i\}[[:space:]]+\][[:space:]]*;?[[:space:]]*then/) guard_line = NR
        if (files && loop && guard_line && NR - guard_line <= 3 &&
            $0 ~ /^[[:space:]]*file_port=\$file_port[[:space:]]+\$i[[:space:]]*(#.*)?$/) {
          print "yes"; exit
        }
    ...
    printf 'Checker script review candidate: %s has an unquoted slapper-loop assignment; verify root scheduling, writable executable temporary path, mount policy and installed patch state.\n' "$chkrootkit_file"
```

注释：

- 背景：chkrootkit 的 `slapper()` 函数用 `for i in ${SLAPPER_FILES}; do ... file_port=$file_port $i` 这种未加引号的赋值拼接方式，在 `/tmp` 中构造一个名为 `file_port=...` 的路径时，会把命令当作赋值/参数注入（历史 CVE，属"以 root 运行脚本读取可写临时目录"型）。这是"root cron 调用的脚本本身有引用缺陷"的典型例子。
- 静态匹配的做法：用 `dd` 只读前 64 KiB（`bs=65537 count=1` 读 65537 字节以判断是否超限、`bs=65536 count=1` 取内容），`awk` 在第 256 行内找 `slapper()` 函数体，依次确认 `SLAPPER_FILES` 含 `tmp/`、`for i in ${SLAPPER_FILES}; do`、三行内 `if [ -f ${i} ]`、以及 `file_port=$file_port $i` 这一行，四者齐备才打印 yes。这是一种"结构签名"式检测，不是哈希匹配。
- 46 行的输出要求核实四件事：root 是否调度它、可写且可执行的临时路径是否存在、挂载策略、安装了哪个补丁版本——说明"源码缺陷"不等于"主机可利用"。

## 4. systemd：EnvironmentFile 与 systemd PATH

原文 `4_procs_crons_timers_srvcs_sockets/11_Systemd.sh`，`11_Systemd.sh:306-323`：

```bash
        if [ "$env_file_findings" ]; then
            print_2title "Readable systemd EnvironmentFile credential-like keys (possible exposure)" "T1552.001"
            printf '%s\n' "$env_file_findings"
            ...
        systemd_wenv_findings=$(
            printf '%s\n' "$running_services" | systemd_envfile_active_units | while IFS= read -r service; do
                systemd_wenv_findings_for_unit "$service"
            done | sort -u
        )
        if [ "$systemd_wenv_findings" ]; then
            print_2title "Writable EnvironmentFile in active root systemd service (environment injection candidate)" "T1543.002"
            ...
            printf '%s\n' "$systemd_wenv_findings" | sed -${E} "s,.*,${SED_RED_YELLOW},"
            printf '%s\n' 'The service manager reads these files before execution; review effective unit overrides, UnsetEnvironment, executable type, and restart conditions.'
```

注释：

- 只检查正在运行的 root 服务的 unit（`systemd_envfile_active_units` 过滤），对每个 unit 找 `EnvironmentFile=` 指向的文件：一是可读且内含凭据类键名（T1552.001，只打印键名、不打印值——296-297 行注释说明这一点）；二是文件可写（T1543.002）。可写意味着改一行环境变量即可影响服务的执行环境（如 `LD_PRELOAD`、`PATH`），下次启动/重启时生效。
- 321 行的提示层层收窄：服务管理器在 exec 前读这些文件；仍需看实际生效的 unit 覆盖（drop-in）、`UnsetEnvironment`、可执行类型与重启条件。与 `functions/checkSystemdWritableDropins.sh` 互补：那边查 unit 与 drop-in 目录本身可写（`checkSystemdWritableDropins.sh:31-38` 的 `Writable systemd system unit directory`）。
- 检测对应：unit 文件与 `EnvironmentFile` 的文件完整性、`systemctl daemon-reload`/服务重启事件。

原文 `11_Systemd.sh:326-335`（节选）：

```bash
    print_2title "Systemd PATH" "T1543.002"
    if check_systemctl; then
        systemctl show-environment 2>/dev/null | 
        grep "PATH" | 
        while read -r path_line; do
            echo "$path_line" | sed -${E} "s,$Wfolders\|\./\|\.:\|:\.,${SED_RED_YELLOW},g"
            if echo "$path_line" | grep -qE "$Wfolders"; then
                WRITABLESYSTEMDPATH="$path_line"
```

注释：

- systemd 管理器自己的环境（`systemctl show-environment`）里的 PATH 会被它启动的服务继承（除非 unit 覆盖）。若其中含全局可写目录，则可被服务的 root 进程以相对路径调用时命中。正则 `$Wfolders\|\./\|\.:\|:\.` 同时匹配 `.`（当前目录）这类不安全项。
- 18-19 行元数据把 Mitre 标为 `T1543.002,T1552.001,T1068`；模块还有 158 行 `Systemd Information`、172 行 `systemctl list-units --type=service --state=running` 的服务清单。与 cron 探针一样，systemd 的检查也只有当前运行单元可见。

## 5. ld.so 配置：`/etc/ld.so.conf`、include 与 `/etc/ld.so.preload`

原文 `8_interesting_perms_files/6_Misconfigured_ldso.sh`，`6_Misconfigured_ldso.sh:18-46`（节选）：

```bash
  print_2title "Checking misconfigurations of ld.so" "T1574.006"
  if [ -f "/etc/ld.so.conf" ] && [ -w "/etc/ld.so.conf" ]; then 
    echo "You have write privileges over /etc/ld.so.conf" | sed -${E} "s,.*,${SED_RED_YELLOW},"; 
  ...
  cat /etc/ld.so.conf 2>/dev/null | while IFS= read -r l; do
    l=$(echo "$l" | sed 's/#.*$//' | xargs 2>/dev/null)
    [ -z "$l" ] && continue
    if echo "$l" | grep -qE '^include[[:space:]]+'; then
      ini_path=$(echo "$l" | cut -d " " -f 2)
      fpath=$(dirname "$ini_path")
      if [ -d "$fpath" ] && [ -w "$fpath" ]; then
        echo "You have write privileges over $fpath" | sed -${E} "s,.*,${SED_RED_YELLOW},";
      ...
      ldso_writable_files=$(find "$fpath" -type f '(' '(' -user "$USER" ')' -or '(' -perm -o=w ')' -or '(' -perm -g=w -and '(' $wgroups ')' ')' ')' 2>/dev/null) || :
```

注释：

- 背景：动态链接器按 `ld.so.conf` 列出的目录（以及 `include` 引入的配置文件）搜索共享库；若这些目录或配置文件可被非 root 写入，就能放入一个与某 root 进程所需库同名的 `.so`，在其下次启动时被加载。这是 ATT&CK T1574.006（Dynamic Linker Hijacking）。
- 32 行先去掉 `#` 注释与首尾空白（`xargs` 起 trim 作用，但引号与反斜杠会影响它——这是已知的粗糙处）。
- 35-37 行解析 `include /etc/ld.so.conf.d/*.conf` 的路径并取 `dirname`。46 行用 `find` 找该目录下"属主为当前用户、或其他人可写（`-perm -o=w`）、或属组可写且组属于 `$wgroups`"的文件。它检查的是文件三级写权限的并集——任意一类都意味着可改写配置。
- 该节只做了"读与列"，没有改 `/etc/ld.so.cache` 之类的动作。

原文 `6_Misconfigured_ldso.sh:83-91`：

```bash
  if [ -f "/etc/ld.so.preload" ] && [ -w "/etc/ld.so.preload" ]; then 
    echo "You have write privileges over /etc/ld.so.preload" | sed -${E} "s,.*,${SED_RED_YELLOW},"; 
  ...
  cat /etc/ld.so.preload 2>/dev/null | sed -${E} "s,$Wfolders,${SED_RED_YELLOW},g"
  cat /etc/ld.so.preload 2>/dev/null | while read l; do
    if [ -f "$l" ] && [ -w "$l" ]; then echo "You have write privileges over $l" | sed -${E} "s,.*,${SED_RED_YELLOW},"; fi
  done
```

注释：

- `/etc/ld.so.preload` 是动态链接器的"无条件预加载列表"：列在其中的库会被**几乎每个**新启动的可执行文件（含 setuid 程序，除非被 secure-execution 规则排除）加载。文件本身可写，或其中列出的库路径可写，都是极强的提权点。89-91 行对每个列出的路径再判一次 `-w`。
- 检测上：`/etc/ld.so.preload` 的创建/修改是经典 rootkit 特征（文件完整性）；`ld.so.conf.d` 下新增文件、`.cache` 更新（`ldconfig` 执行）也是可观测事件。

## 6. PATH 与可写目录染色

原文 `1_system_information/4_Path.sh`，`4_Path.sh:20-38`：

```bash
#       - Symbolic link attacks
#       - PATH manipulation
#       - Sudo PATH abuse
...
# Mitre: T1574.007
...
print_2title "PATH" "T1574.007"
if ! [ "$IAMROOT" ]; then
    echo "$OLDPATH" 2>/dev/null | sed -${E} "s,$Wfolders|\./|\.:|:\.,${SED_RED_YELLOW},g"
fi
```

注释：

- `$OLDPATH` 是脚本启动时保存的原始 PATH（避免脚本自身对 PATH 的改动影响判定）。仅当非 root 时才输出染色结果；已在 root 下不再提示（37 行）。
- 正则的四个分支：`$Wfolders`（全局可写目录）、`./`、`. :` 与 `:.`（PATH 中含当前目录或空条目）。后三者对应 T1574.007（Path Interception by PATH Environment Variable）：`.` 在 PATH 中意味着执行相对名时先看当前目录。
- 与 `11_Systemd.sh:332` 的 systemd PATH 正则一致，形成"用户 shell / cron / systemd"三层 PATH 的同一判据。sudo 一侧的 PATH 继承由 sudoers 的 `secure_path` 与 `env_keep` 决定，见 [linPEAS-sudo配置与版本检查注释.md](linPEAS-sudo配置与版本检查注释.md) 第 5 节。

## 7. 与检测的对应

| 机制 | linPEAS 读出 | 检测侧对应事件 |
| --- | --- | --- |
| cron 配置被改写 | 663-664、686-691 的清单与 CR 检查 | `/etc/cron*`、`/var/spool/cron` 文件完整性；cron 服务重启 |
| cron 调用的脚本/目录可写 | 668-678 的被动探针、655-691 的列表 | 被调用脚本的 mtime/哈希变化；随后 root 的 execve |
| systemd unit / EnvironmentFile 可写 | 306-323、`checkSystemdWritableDropins.sh:31-38` | unit 目录与 `EnvironmentFile` 完整性；`systemctl daemon-reload` |
| ld.so 配置/库路径可写 | 20-25、39-46、83-91 | `/etc/ld.so.preload` 创建/修改；`ldconfig` 执行；`inotify` 可监听该文件 |
| PATH 含可写目录或 `.` | 34-38 与 329-332 | setuid/sudo 进程的 execve 解析到非系统路径（auditd `PATH` 记录 + `exe` 不在 `/usr`、`/bin`） |

- 这些检测点与主机文件完整性基线是同一组对象：cron 文件、unit 文件、`ld.so.preload`、`ld.so.conf.d`、以及 `PATH` 中每个目录的权限。linPEAS 只给"当前快照"，基线行动能给出"相对上次的变化"。
- 漏报共性：非 root 下不可读的 root crontab、私有 unit、以及 `SEARCH_IN_FOLDER` 模式下跳过的整段（654 行 `if ! [ "$SEARCH_IN_FOLDER" ]`）都不在输出里。

## 文末出处

- PEASS-ng（linPEAS）：<https://github.com/peass-ng/PEASS-ng>，提交 `4de11b0bfd5fb1d58834172aa95afd2843d3b286`，GPL-3.0，取得日期 2026-12-20。路径相对 `上游原文/peass/linPEAS/builder/linpeas_parts/`。
- 本库补写文字按项目约定采用 MIT。来源与许可边界见 [来源说明](../../../../参考资料/来源说明/红队与对抗/Linux提权.md)。
