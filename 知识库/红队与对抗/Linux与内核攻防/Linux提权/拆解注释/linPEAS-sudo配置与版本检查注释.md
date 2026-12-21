# linPEAS：sudo 配置、sudo 令牌与 pkexec/sudo 版本检查注释

本文只做静态注释，绑定 `上游原文/peass/linPEAS/builder/linpeas_parts/` 下脚本的实际行号。代码块是上游原文节选（标题标出源行范围），保留的语句与变量名未改动，`...` 表示删去的中间行；代码块外的段落是补写说明。完整原文以各链接文件为准。PEASS-ng 为 GPL-3.0，提交与取得日期见文末。未运行 linPEAS，也未执行 sudo、pkexec 等任何命令。

linPEAS 对 sudo 的处理分成四块：**版本**（`1_system_information/2_Sudo_version.sh`）、**策略**（`6_users_information/7_Sudo_l.sh`，3510 行，最大的单个 parts 文件）、**令牌缓存**（`6_users_information/8_Sudo_tokens.sh`）、**pkexec**（`6_users_information/10_Pkexec.sh`）。四块的共同设计原则是：先确认目标二进制可信（root 属主、setuid、路径各层权限正常），再读取输出；凡是"执行"都加超时且不传用户输入。

## 1. 只对 root 属主 setuid 的 sudo 查询版本

原文 `1_system_information/2_Sudo_version.sh`，`2_Sudo_version.sh:39-62`：

```bash
# Only execute a root-owned setuid sudo target. A user-controlled PATH entry may
# contain an arbitrary program named sudo, so do not run it just to get a version.
sudo_version_check() {
  sudo_candidate=$1
  [ -f "$sudo_candidate" ] && [ -x "$sudo_candidate" ] || return 0
  sudo_identity=$(stat -Lc '%d:%i:%u' "$sudo_candidate" 2>/dev/null) ||
    sudo_identity=$(stat -L -f '%d:%i:%u' "$sudo_candidate" 2>/dev/null) || return 0
  case "
$sudo_seen
" in *"
$sudo_identity
"*) return 0 ;; esac
  ...
  case "$sudo_identity" in
    *:0) [ -u "$sudo_candidate" ] || {
      printf '  %s: root-owned, but not setuid; version query skipped\n' "$sudo_candidate"
      return 0
    } ;;
    *) printf '  %s: not root-owned setuid; version query skipped\n' "$sudo_candidate"
       return 0 ;;
  esac
```

注释：

- 39-40 行的注释给出了动机：PATH 中用户可控的目录里可能放一个名为 `sudo` 的任意程序；如果直接 `sudo -V`，等于运行了攻击者程序。因此先用 `stat -Lc '%d:%i:%u'`（跟随符号链接，取设备号:inode:属主 uid）确认目标是 root 属主，再要求 `-u`（setuid 位）。
- 44-52 行按 `设备:inode:属主` 三元组去重，同一文件只查一次；用 inode 而不是路径，防止同一文件经不同路径被重复执行。
- `*:0)` 是"属主 uid 为 0"的模式匹配（`stat` 输出以冒号分隔，最后一段是 uid）。不满足就打印原因并 `return 0`，不执行。
- 检测上：这段逻辑恰好是"主机上应存在的 sudo 二进制的属性基线"——root 属主、setuid、路径各层非组/其他可写、单 inode。

## 2. 信任路径与带超时的版本字节

原文 `2_Sudo_version.sh:64-80`（节选）：

```bash
  if [ -z "$sudo_timeout" ]; then
    printf '  %s: root-owned setuid; version query skipped (timeout unavailable)\n' "$sudo_candidate"
    return 0
  fi
  sudo_trusted_candidate=$(lp_trusted_version_path "$sudo_candidate") || {
    printf '  %s: version query skipped (executable or ancestor permissions are untrusted)\n' "$sudo_candidate"
    return 0
  }
  sudo_line=$("$sudo_timeout" -k 1 2 "$sudo_trusted_candidate" -V 2>/dev/null | head -c 256)
  # awk selects the first record; a second head process is unnecessary.
  sudo_version=$(printf '%s\n' "$sudo_line" | awk 'NR == 1 && $1 == "Sudo" && $2 == "version" { print $3 }')
```

注释：

- 无 `timeout` 就跳过：防止 sudo 因配置/终端问题阻塞。`-k 1 2` 是 `timeout` 的 `--kill-after=1 2`：2 秒后发 TERM，1 秒后 KILL。
- `lp_trusted_version_path` 校验二进制本身与其所有祖先目录的权限"可信"（非组/其他可写，防止同目录替换或 LD_PRELOAD 类注入影响对版本号的读取）。这一步在检测视角上是"sudo 路径完整性"的检查。
- `-V` 输出第一行形如 `Sudo version 1.9.15p5`；74 行 `awk` 严格匹配 `$1 == "Sudo" && $2 == "version"` 才取 `$3`，避免版本号被输出里的其他文本污染；`head -c 256` 限制读取长度。这属于"解析前先约束输入"的防御式写法。

## 3. 版本区间到 CVE 候选

原文 `2_Sudo_version.sh:80-111`（节选）：

```bash
  sudo_parts=$(printf '%s\n' "$sudo_version" | sed -nE 's/^([0-9]+)\.([0-9]+)\.([0-9]+)(p([0-9]+))?$/\1 \2 \3 \5/p')
  ...
  sudo_major=$1 sudo_minor=$2 sudo_patch=$3 sudo_revision=${4:-0}
  sudo_host_candidate=0 sudo_chroot_candidate=0
  if [ "$sudo_major" -eq 1 ]; then
    if [ "$sudo_minor" -eq 8 ] && [ "$sudo_patch" -ge 8 ]; then
      sudo_host_candidate=1
    elif [ "$sudo_minor" -eq 9 ]; then
      if [ "$sudo_patch" -le 16 ] || { [ "$sudo_patch" -eq 17 ] && [ "$sudo_revision" -eq 0 ]; }; then
        sudo_host_candidate=1
      fi
      if { [ "$sudo_patch" -ge 14 ] && [ "$sudo_patch" -le 16 ]; } ||
         { [ "$sudo_patch" -eq 17 ] && [ "$sudo_revision" -eq 0 ]; }; then
        sudo_chroot_candidate=1
      fi
    fi
  fi
  if [ "$sudo_host_candidate" -eq 1 ]; then
    printf '    CVE-2025-32462 upstream candidate (1.8.8-1.9.17); requires a host-specific sudoers or LDAP rule.\n'
  fi
  if [ "$sudo_chroot_candidate" -eq 1 ]; then
    printf '    CVE-2025-32463 upstream candidate (1.9.14-1.9.17); chroot/NSS behavior is relevant.\n'
  fi
  ...
    printf '    Version alone cannot confirm exposure: vendors backport fixes; check the installed package advisory.\n'
```

注释：

- 80 行 `sed -nE` 的锚定表达式把 `1.9.17p2` 拆成 `1 9 17 2`，没有 `pN` 时第 4 组为空、`${4:-0}` 取 0。没有锚定的版本串（如 `1.9.17-1ubuntu3`）匹配失败，输出 `Upstream candidate range unknown` 并放弃（82 行）——不猜测。
- 90-100 行的区间：CVE-2025-32462 覆盖 1.8.8–1.9.17（含 p0 的 1.9.17），CVE-2025-32463 覆盖 1.9.14–1.9.17p0。两个区间不同，所以代码分别置 `sudo_host_candidate` / `sudo_chroot_candidate` 两个标志。
- 109 行是这一节最重要的限定："Version alone cannot confirm exposure: vendors backport fixes"——发行版常只回移植补丁而不升版本号，版本匹配只是上游口径的线索；要确认须看发行版公告/包版本（`dpkg -l sudo` / `rpm -q sudo`）。
- 23-37 行的 `sudo_mailer_candidate_check` 是另一条并行逻辑（1.9.4p1–1.9.17p2 且 mailer 路径存在可执行 → CVE-2026-35535 候选）；它与版本检查共用"只读、不执行探针"的策略。

## 4. `sudo -l` 的几种取法与缓存令牌

原文 `6_users_information/7_Sudo_l.sh`，`7_Sudo_l.sh:108-132`：

```bash
  if [ "$TIMEOUT" ]; then
    sudo_l_output=$(printf '\n' | "$TIMEOUT" 15 sudo -S -l 2>/dev/null)
  else
    sudo_l_output=$(sudo -n -l 2>/dev/null)
  fi
  sudo_l_colorize_output "$sudo_l_output"

  if [ "$PASSWORD" ]; then
    if [ "$TIMEOUT" ]; then
      sudo_l_password_output=$(printf "%s\n" "$PASSWORD" | "$TIMEOUT" 15 sudo -S -l 2>/dev/null)
    ...
  fi

  sudo_l_cached_output=$(sudo -n -l 2>/dev/null)
  if [ "$sudo_l_cached_output" ]; then
    sudo_l_colorize_output "$sudo_l_cached_output"
  else
    echo "No cached sudo token (sudo -n -l)"
  fi
```

注释：

- 三种取法：`printf '\n' | sudo -S -l`（`-S` 从 stdin 读密码，空行相当于试一次）、用户提供 `$PASSWORD` 时 `printf "%s\n" "$PASSWORD" | sudo -S -l`、以及 `sudo -n -l`（`-n` 非交互，仅当已有有效令牌时不提示密码）。前两者带 `timeout 15`。
- 124-129 行单独再跑一次 `sudo -n -l` 并区分输出：有输出说明本会话已有缓存令牌（无需再输密码）；无输出就明确写 `No cached sudo token`。这条信息对"能否利用 sudo 配置"是前置条件。
- 136-137 行把三份输出合并成一个字符串交给 `sudo_env_keep_script_candidates`，避免重复调用 `sudo -l`。
- 检测上：`sudo -l` 在 sudo 的日志（syslog/authpriv 的 `sudo:` 行）里通常只记命令与结果；频繁 `sudo -l` 是枚举阶段特征，但它本身不是攻击。

## 5. `env_keep` 与可写脚本的静态关联

原文 `7_Sudo_l.sh:32-69`（节选）：

```bash
# Correlate sudo-preserved variables with command words in fixed shell scripts.
# This reads only short, explicitly allowed scripts; it never invokes a rule.
sudo_env_keep_script_candidates() {
  [ -n "$1" ] || return 0
  case "$1" in *env_keep*) ;; *) return 0 ;; esac
  printf '%s\n' "$1" | awk '
    NR > 3000 || length($0) > 2048 { ambiguous = 1; exit }
    /![[:space:]]*\/[A-Za-z0-9_\/.+-]*\/(sh|bash|dash|ksh|zsh)([[:space:]]|$)/ {
      ambiguous = 1
      exit
    }
    match($0, /env_keep[[:space:]]*\+?=[[:space:]]*/) {
      line = substr($0, RSTART + RLENGTH)
      ...
      for (i = 1; i <= n; i++)
        if (words[i] ~ /^[A-Za-z_][A-Za-z0-9_]*$/ && !kept[words[i]] && kept_count < 16) {
          kept[words[i]] = 1
          kept_order[++kept_count] = words[i]
        }
    }
    /^[[:space:]]*\((ALL|root)([[:space:]:]|\))/ {
      ...
      if (n < 2 || words[1] !~ /^\/[A-Za-z0-9_\/.+-]*\/(sh|bash|dash|ksh|zsh)$/)
        next
      script = words[2]
      if (script ~ /^\/[A-Za-z0-9_\/.+-]+$/ && !seen[script] && script_count < 12) {
```

注释：

- 目的：若 sudoers 的 `env_keep` 保留了某些变量（如 `LD_PRELOAD`、`PYTHONPATH`、`PERL5LIB`、`PATH`），又授权用户以 root 运行一个固定 shell 脚本，而脚本里引用了这些变量指向的路径，则用户可借环境变量劫持脚本的行为。这段 awk 把"保留的变量名"（最多 16 个）与"`(ALL)`/`(root)` 下以 `sh|bash|dash|ksh|zsh /绝对路径.sh` 形式授权的脚本"（最多 12 个）关联起来输出。
- 防御式写法：33 行注释说"只读短小、明确允许的脚本，绝不调用规则"；38 行 `NR > 3000 || length($0) > 2048` 超出则 `ambiguous = 1` 退出；39-42 行看到 `! /…/(sh|bash|dash|ksh|zsh)`（否定规则）也放弃——因为被拒的规则会干扰推断。43 行匹配 `env_keep` 的 `=` 或 `+=`。
- 漏报：被截断（超过 3000 行/2048 字符）的 sudoers 输出直接不分析；变量名只认 `^[A-Za-z_][A-Za-z0-9_]*$`。

原文 `7_Sudo_l.sh:139-168`（节选）：

```bash
# Correlate only exact root-capable sudo shell-script grants with current-user
# write access. This does not search Home or execute the permitted script.
sudo_writable_script_candidates() {
  [ -z "$IAMROOT" ] || return 0
  ...
    /^[[:space:]]*\((root|ALL)([[:space:]]*:[^)]*)?\)[[:space:]]/ {
      ...
      n = split(line, entries, ",")
      if (n > 32) { incomplete = 1; exit }
      for (i = 1; i <= n; i++) {
        item = entries[i]
        ...
        while (item ~ /^(NOPASSWD|PASSWD|SETENV|NOSETENV|EXEC|NOEXEC):[[:space:]]*/)
          sub(/^[A-Z_]+:[[:space:]]*/, "", item)
        is_denied = (item ~ /^!/)
        if (is_denied) sub(/^![[:space:]]*/, "", item)
        if (is_denied && item == "ALL") { deny_all = 1; continue }
        path = item
        sub(/[[:space:]].*$/, "", path)
        if (path !~ /^\/([A-Za-z0-9_.+-]+\/)+[A-Za-z0-9_.+-]+\.sh$/) continue
        if (item != path && item != path " \"\"") continue
```

注释：

- 这条只处理"以 root 身份、无参数、可运行的 shell 脚本"这一种授权形态：匹配 `(root)`/`(ALL)` 行，按逗号拆项（`n > 32` 视为不完整），剥离 `NOPASSWD:`、`SETENV:` 等标签前缀，识别 `!` 否定项（`! ALL` 则整段放弃），只保留绝对路径的 `.sh` 文件（161 行正则），并且要求该条目没有追加参数（162 行 `item != path && item != path " \"\""` 就跳过）——因为带参数或通配的授权是另一种利用面，由 154 行之前/391 行等单独处理。
- 关联"当前用户可写"后才输出（172 行之后的循环，本文未摘录）；注释强调不搜索家目录、不执行。
- 检测上：这是"sudoers 授权了可写脚本"的静态判据，对应 `/etc/sudoers` 与其 include 目录的文件完整性；`!` 否定项的优先级解析（后匹配优先）是 sudoers 语义里的细节，脚本把它当作保守信号。

## 6. sudo 令牌缓存与 ptrace_scope

原文 `6_users_information/8_Sudo_tokens.sh`，`8_Sudo_tokens.sh:17-39`：

```bash
print_2title "Checking sudo tokens" "T1548.003"
print_info "https://book.hacktricks.wiki/en/linux-hardening/linux-basics/linux-privilege-escalation/index.html#reusing-sudo-tokens"
ptrace_scope="$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null)"
if [ "$ptrace_scope" ] && [ "$ptrace_scope" -eq 0 ]; then
  echo "ptrace protection is disabled (0), so sudo tokens could be abused" | sed "s,is disabled,${SED_RED},g";
  echo "Same-UID process input or memory may also expose vault passwords or reused credentials if the target is dumpable and other access controls permit tracing"
  if [ "$(command -v gdb 2>/dev/null || echo -n '')" ]; then
    echo "gdb was found in PATH" | sed -${E} "s,.*,${SED_RED},g";
  fi
  ...
  if [ -f "$HOME/.sudo_as_admin_successful" ]; then
    echo "Current user has .sudo_as_admin_successful file, so he can execute with sudo" | sed -${E} "s,.*,${SED_RED},";
  fi
  if ps -eo pid,command -u "$(id -u)" | grep -v "$PPID" | grep -v " " | grep -qE '(ash|ksh|csh|dash|bash|zsh|tcsh|sh)$'; then
    echo "Current user has other interactive shells running: " | sed -${E} "s,.*,${SED_RED},g";
```

注释：

- 17 行标题对应 ATT&CK T1548.003（Sudo and Sudo Caching）。19 行读 `/proc/sys/kernel/yama/ptrace_scope`：值为 0 表示同一 uid 的进程可以互相 ptrace（无需 CAP_SYS_PTRACE），因此可借助 `gdb`/`process_vm_readv` 读另一个 sudo 进程的内存，取出它在内存中缓存的 sudo 令牌（sudo 的 ticket 是进程间通过 Unix 域套接字传递的，旧版本将它存在进程内存里）。22 行同时补了一句"同一 UID 的进程内存还可能泄露 vault 密码或复用凭据"——这是把同一机制推广到其他凭据。
- 24-26 行检查 `gdb`；28-30 行检查 `CURRENT_USER_PIVOT_PID`（当前用户的某进程是另一个用户进程的父进程——通常是 `su` 之后遗留，可用于 ptrace 追溯）；32-34 行 `.sudo_as_admin_successful` 文件是 Debian/Ubuntu 在用户首次成功 sudo 后创建的标记，只能说明"该用户曾能用 sudo"，不能单独作为可利用证据；36-39 行列当前用户的其他交互 shell。
- `ptrace_scope` 非 0 时只打印 `ptrace protection is enabled`（42 行）——这是内核态防护的现成观测点。

原文 `8_Sudo_tokens.sh:46-50`：

```bash
if [ -d "/var/run/sudo/ts" ]; then
  echo "Sudo token directory perms:" | sed -${E} "s,.*,${SED_LIGHT_CYAN},g"
  ls -ld /var/run/sudo/ts 2>/dev/null
  if [ -w "/var/run/sudo/ts" ]; then
    echo "/var/run/sudo/ts is writable" | sed -${E} "s,.*,${SED_RED},g"
```

注释：

- `/var/run/sudo/ts`（某些配置在 `/run/sudo/ts`）存放按用户命名的 sudo 时间戳文件，决定"上次输密码多久内免密"。目录可写（`-w`）意味着可伪造或重置某用户的时间戳，从而在不输密码的情况下获得 sudo 授权——这是文件权限层面最直接的 sudo 缓存缺陷。
- 检测上：该目录应 root 属主、`0700` 或 `0750` 且非全局可写；权限变更对应 `chmod`/`chown` 审计。

## 7. pkexec 与 polkit

原文 `6_users_information/10_Pkexec.sh`，`10_Pkexec.sh:17-29`：

```bash
print_2title "Checking Pkexec and Polkit" "T1548.003,T1548.004,T1068"
...
# Check pkexec binary
pkexec_bin=$(command -v pkexec 2>/dev/null)
if [ -n "$pkexec_bin" ]; then
  echo "Pkexec binary found at: $pkexec_bin" | sed -${E} "s,.*,${SED_LIGHT_CYAN},g"
  if [ -u "$pkexec_bin" ]; then
    echo "Pkexec binary has SUID bit set!" | sed -${E} "s,.*,${SED_RED},g"
  fi
  ls -l "$pkexec_bin" 2>/dev/null
```

注释：

- 只检查 `pkexec` 是否有 SUID 位（`-u`），有则染红。pkexec 的 SUID 位是**正常安装的默认状态**（它需要 root 权限来以其他用户身份执行），并不代表漏洞；这一行是提示"pkexec 在这里，可进一步核对 polkit 版本是否受 PwnKit（CVE-2021-4034）影响"，而不是"可直接提权"。`ls -l`（29 行）把权限位与属主一并输出。
- 与版本类 CVE 的对照：linPEAS 对 pkexec 只做位检查，不做版本判定；对 sudo 则两者都做——这也是读工具输出时要区分的"提示信息 vs 风险候选"。

## 8. 与检测的对应

- sudo 的 `execve` 与策略读取在 `sudo` 自己的日志（`sudo: <user> : TTY=... ; PWD=... ; USER=root ; COMMAND=...`）中逐条记录；`sudo -l`、`sudo -V`、`sudo -n -l` 这类枚举命令会以同样的格式出现，可作为"枚举阶段"的低置信信号。`sudo -V` 之后若伴随 `sudo` 的重复调用，可与 2_Sudo_version.sh 的行为模式对照。
- `env_keep` 与可写脚本的判据落到检测上就是：`/etc/sudoers` 及其 `#includedir` 目录的文件完整性，以及"被授权脚本文件在调用前后被修改"（文件 mtime/哈希变化 + 随后的 sudo execve）。
- sudo 令牌攫取对应：`/proc/sys/kernel/yama/ptrace_scope=0`（sysctl 审计）、`gdb` 附加到其他进程（`ptrace` 系统调用审计，auditd 有 `-a always,exit -S ptrace`）、`/var/run/sudo/ts` 的权限变更。
- `pkexec` 的 SUID 位在 PwnKit 检测中还需结合版本：`pkexec --version` 或包版本；本脚本不做这一步，是已知覆盖缺口。

## 文末出处

- PEASS-ng（linPEAS）：<https://github.com/peass-ng/PEASS-ng>，提交 `4de11b0bfd5fb1d58834172aa95afd2843d3b286`，GPL-3.0，取得日期 2026-12-20。路径相对 `上游原文/peass/linPEAS/builder/linpeas_parts/`。
- 本库补写文字按项目约定采用 MIT。来源与许可边界见 [来源说明](../../../../参考资料/来源说明/红队与对抗/Linux提权.md)。
