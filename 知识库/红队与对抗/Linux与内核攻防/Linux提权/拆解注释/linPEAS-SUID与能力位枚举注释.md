# linPEAS：SUID/SGID 与能力位枚举注释

本文只做静态注释，绑定 `上游原文/peass/linPEAS/builder/linpeas_parts/` 下脚本的实际行号。代码块是上游原文节选（标题标出源行范围），保留的语句与变量名未改动，`...` 表示删去的中间行；代码块外的段落是补写说明。完整原文以各链接文件为准。PEASS-ng 为 GPL-3.0 许可，提交与取得日期见文末。未运行 linPEAS 或其中任何命令。

三个脚本的共同点：以只读枚举为主，所有"候选"输出都只是提示，脚本自身不执行被发现的二进制（注释里多次写明 "never execute"）。颜色高亮只是把输出染红，判定逻辑在 `if`/`grep` 条件里。

## 1. SUID 枚举的两条主线

原文 `8_interesting_perms_files/1_SUID.sh`，`1_SUID.sh:25-39`：

```bash
# Compare only small, installed shell binaries; never execute a discovered SUID file.
suid_shell_refs=""
if command -v cmp >/dev/null 2>&1; then
  for suid_shell_name in sh dash bash zsh ksh; do
    for suid_shell_path in "${ROOT_FOLDER%/}/bin/$suid_shell_name" "${ROOT_FOLDER%/}/usr/bin/$suid_shell_name"; do
      ...
      suid_shell_size=$(stat -c '%s' "$suid_shell_path" 2>/dev/null || stat -f '%z' "$suid_shell_path" 2>/dev/null)
      ...
      [ "$suid_shell_size" -le 4194304 ] || continue
      suid_shell_refs="${suid_shell_refs}${suid_shell_size} ${suid_shell_path}
"
  ...
suids_files=$(find $ROOT_FOLDER -perm -4000 -type f ! -path "/dev/*" 2>/dev/null)
```

注释：

- 25 行注释定下基调：只比较已安装的小型 shell 二进制，不执行被发现的 SUID 文件。`ROOT_FOLDER` 可变，因此同一段代码既能枚举 `/` 也能枚举挂载进来的镜像根。
- 28-37 行先收集参考 shell 的 `大小 路径` 列表；33 行 `-le 4194304` 把参考文件限制在 4 MiB 以内，避免对巨大的二进制做 `cmp`。
- 39 行是全部 SUID 发现的入口：`-perm -4000` 表示"至少含 SUID 位"（八进制前导 `-` 是"全部这些位都置位"语义，区别于 `-perm 4000` 的精确匹配），`! -path "/dev/*"` 排除设备节点。检测上这条 `find` 是主机上最直接的 SUID 清单来源。

## 2. 与系统 shell 相同的 SUID 文件

原文 `1_SUID.sh:49-64`（节选）：

```bash
  if [ -n "$suid_shell_refs" ]; then
    suid_file_stat=$(stat -c '%u %s' "$sname" 2>/dev/null || stat -f '%u %z' "$sname" 2>/dev/null)
    case "$suid_file_stat" in
      '0 '*)
        suid_file_size=${suid_file_stat#0 }
        while read -r suid_shell_size suid_shell_path; do
          [ "$suid_file_size" = "$suid_shell_size" ] || continue
          if cmp -s "$sname" "$suid_shell_path" 2>/dev/null; then
            echo "Root-owned SUID file matches a system shell: $sname (matches $suid_shell_path; verify SUID policy and shell behavior)" ...
```

注释：

- 只有属主 uid 为 0 的 SUID 文件才进入比较（`'0 '*` 模式匹配 `stat` 输出的第一列）。然后先比大小、再 `cmp -s` 逐字节比较。
- 命中说明存在一个与 `/bin/sh`、`/bin/bash` 等完全一致的 SUID 副本——即"给 shell 套上 SUID 位"的典型提权点（配合 `bash -p`）；输出里 `verify SUID policy` 提示可能是发行版自带（如某些系统的 `su`/`mount` 并不相同），需要核对。漏报：被加了壳、改过版本号的 shell 不匹配。

## 3. 可变写的 SUID 文件与未知二进制

原文 `1_SUID.sh:110-113`：

```bash
  elif ! [ "$IAMROOT" ] && [ -O "$sname" ]; then
    echo "You own the SUID file: $sname" | sed -${E} "s,.*,${SED_RED},"
  elif ! [ "$IAMROOT" ] && [ -w "$sname" ]; then #If write permision, win found (no check exploits)
    echo "You can write SUID file: $sname" | sed -${E} "s,.*,${SED_RED_YELLOW},"
```

注释：

- 两个条件分别是"文件属主是当前用户"（`-O`）与"当前用户可写"（`-w`）；`! [ "$IAMROOT" ]` 排除已是 root 的情况。源码注释直白地写 "win found (no check exploits)"——不需要漏洞，直接替换二进制内容即可。
- 这两条是 SUID 枚举里信号最强、误报最低的判据；它们与文件完整性（新 SUID 文件、属主非 root）直接对应。

原文 `1_SUID.sh:154-158`、`1_SUID.sh:162-178`（节选）：

```bash
    if [ "$c" ]; then
      if echo "$sname" | grep -qE "$sidG1" || ... || echo "$sname" | grep -qE "$sidVB2"; then
        echo "$s" | sed -${E} "s,$sidG1,${SED_GREEN},..."
      else
        echo "$s (Unknown SUID binary!)" | sed -${E} "s,/.*,${SED_RED},"
...
          if [ "$STRINGS" ]; then
            $STRINGS "$sname" 2>/dev/null | sort | uniq | while read sline; do
              sline_first="$(echo "$sline" | cut -d ' ' -f1)"
              if echo "$sline_first" | grep -qEv "$cfuncs"; then
                if echo "$sline_first" | grep -q "/" && [ -f "$sline_first" ]; then #If a path
                  if [ -O "$sline_first" ] || [ -w "$sline_first" ]; then #And modifiable
                    printf ... "is using ... and you can modify it ..."
```

注释：

- `sidG1..sidG4`（见 `variables/sidG.sh:16-17`）是常见 SUID 程序的路径正则表，如 `/mount$|/su$|/pkexec` 等；匹配到就染绿（已知且通常不可利用），匹配不到则输出 `Unknown SUID binary!` 并进入深挖分支。`sidVB`/`sidVB2` 是"看起来可疑"的名字表，染黄。
- 162-178 行用 `strings` 找未知二进制引用的绝对路径：若该路径存在且属主/可写（167 行），说明可替换其依赖；若路径不存在但父目录可写（170 行），说明可以"抢先创建"该文件（二进制以 root 身份打开它时命中）；若只是一个命令名（173 行），说明可能通过 PATH 劫持。这三条就是 SUID 二进制依赖劫持的三种静态判据。
- 误报：`strings` 会把程序中无关的字符串也当成路径；**只**当对应文件/目录可写时才输出，降低了噪音但没有消除。

## 4. 依赖与 RPATH 的被动检查

原文 `1_SUID.sh:181-202`（节选）：

```bash
          if [ "$LDD" ]; then
            "$LDD" "$sname" | grep -E "$Wfolders" | sed -${E} "s,$Wfolders,${SED_RED_YELLOW},g"
          fi
          if [ "$READELF" ]; then
            "$READELF" -d "$sname" | grep PATH | sed -${E} "s,$Wfolders,${SED_RED_YELLOW},g"
          fi
          if [ "$TIMEOUT" ] && [ "$STRACE" ] && [ -x "$sname" ]; then
            ...
            export LD_LIBRARY_PATH=""
            timeout 2 "$STRACE" "$sname" 2>&1 | grep -i -E "open|access|no such file" | ...
            export LD_LIBRARY_PATH=$OLD_LD_LIBRARY_PATH
```

注释：

- `ldd` 列出动态依赖；凡是落在 `Wfolders`（可写目录正则）里的依赖都可被替换。注意 `ldd` 在部分实现里会执行目标程序的安全检查路径，脚本只在 `$LDD` 存在时调用。
- `readelf -d | grep PATH` 找 `RPATH`/`RUNPATH`：若 SUID 程序把可写目录写进搜索路径，动态链接器会从那里加载库。
- 191-202 行是三者中唯一会**执行**目标的检查：`strace` 短时运行 SUID 程序并用 `open|access|no such file` 过滤，找"尝试打开但不存在的库"。脚本先清空 `LD_LIBRARY_PATH`、加 `timeout 2`，并在 194 行的提示中说明其目的。检测提醒：运行未知 SUID 二进制本身就可能在系统上留痕（进程创建、文件打开），这是枚举工具自身产生的事件。

## 5. 特殊二进制：pinns 与 ndsudo

原文 `1_SUID.sh:66-86`（节选）：

```bash
  if [ "${sname##*/}" = "pinns" ] && [ "$(uname -s 2>/dev/null)" = "Linux" ]; then
    # The privileged CRI-O helper is a lead only; never invoke it to test.
    pinns_uid=$(stat -c '%u' "$sname" 2>/dev/null || stat -f '%u' "$sname" 2>/dev/null)
    if [ "$IAMROOT" ] || [ "$pinns_uid" != "0" ] || ! [ -u "$sname" ] || ! [ -x "$sname" ]; then
      ...
      pinns_nnp=$(awk '/^NoNewPrivs:/ {print $2; exit}' /proc/self/status 2>/dev/null)
      pinns_mount_options=$(findmnt -no OPTIONS -T "$sname" 2>/dev/null | head -n 1)
      if [ "$pinns_nnp" = "1" ]; then
        echo "  pinns: SUID transition blocked by NoNewPrivs for this process tree."
      elif echo ",$pinns_mount_options," | grep -q ',nosuid,'; then
        echo "  pinns: SUID transition blocked by nosuid mount options."
```

注释：

- pinns（CRI-O 的命名空间助手）是 CVE-2022-0811 的载体；注释 67 行写明"只是线索，绝不为测试而调用它"。
- 判定分四层：文件必须 root 属主（68 行 `stat -c '%u'`）、带 SUID 位（`-u`）、可执行（`-x`）；进程树不能有 `NoNewPrivs=1`（72 行读 `/proc/self/status`）；所在挂载不能有 `nosuid`（73 行 `findmnt -no OPTIONS -T`）。任一条件拦下就输出原因、不再提示候选。这四层恰好是"SUID 是否真正生效"的内核条件。
- 输出一律带 `review candidate` 且说明 `Installed helper build and vendor fixes unknown`——只做线索。89-100 行的 `ndsudo` 分支（netdata 助手）结构相同，并特意注明 `Keep this branch passive: even the generic non-FAST SUID probe must not run ndsudo`。

## 6. SGID 枚举

原文 `8_interesting_perms_files/2_SGID.sh`，`2_SGID.sh:19` 与 `2_SGID.sh:31-34`：

```bash
sgids_files=$(find $ROOT_FOLDER -perm -2000 -type f ! -path "/dev/*" 2>/dev/null)
...
  elif ! [ "$IAMROOT" ] && [ -O "$sname" ]; then
    echo "You own the SGID file: $sname" | sed -${E} "s,.*,${SED_RED},"
  elif ! [ "$IAMROOT" ] && [ -w "$sname" ]; then #If write permision, win found (no check exploits)
    echo "You can write SGID file: $sname" | sed -${E} "s,.*,${SED_RED_YELLOW},"
```

注释：

- 结构与 SUID 相同，只是权限位为 `-perm -2000`。SGID 提权通常用于读取组权限文件（如 `shadow`、`disk` 组）而不是直接拿到 root；`sidG`/`sidB` 之外的名字输出 `Unknown SGID binary`（46-48 行）。
- 75 行有 `ldd`、78 行 `readelf`、87 行 `strace`，与 SUID 的依赖检查对称。`-O`/`-w` 两条仍是最强信号。

## 7. 当前进程与全系统的能力位

原文 `8_interesting_perms_files/4_Capabilities.sh`，`4_Capabilities.sh:30-53`（节选）：

```bash
    print_cap_status() {
      cap_status_file="$1"
      cap_default_sep="$2"
      cat "$cap_status_file" | grep Cap | while read -r cap_line; do
        cap_name=$(echo "$cap_line" | awk '{print $1}')
        cap_value=$(echo "$cap_line" | awk '{print $2}')
        ...
        if [ "$cap_name" = "CapEff:" ]; then
          cap_sep="	 "
          cap_color="$SED_RED_YELLOW"
        fi
        if is_hex_cap_value "$cap_value"; then
          echo "$cap_name$cap_sep$(capsh --decode=0x"$cap_value" 2>/dev/null | sed -${E} "s,$capsB,${cap_color},")"
        else
          echo "$cap_name${cap_sep}[Invalid capability format]"
```

注释：

- 能力集在 `/proc/<pid>/status` 里是十六进制位图：`CapInh`（可继承）、`CapPrm`（允许）、`CapEff`（有效）、`CapBnd`（边界）、`CapAmb`（环境）。`capsh --decode=0x...` 把它翻译成能力名列表，`sed` 再按 `capsB` 正则染色。
- 45-51 行先校验格式：野值（如 `ffffffffffffffff`）`capsh` 会报错，注释（46-47 行）说明这是为防内存错误。48 行把 stderr 丢弃防错误传播。
- 55-59 行对 `$$`（当前 shell）与 `$PPID`（父进程）各调用一次，用来判断当前会话已经持有什么能力——这决定是否需要找提权路径。

原文 `4_Capabilities.sh:70-93`（节选）：

```bash
      proc_eff=$(awk '/^CapEff:/{print $2}' "$proc_status" 2>/dev/null)
      ...
      proc_amb=$(awk '/^CapAmb:/{print $2}' "$proc_status" 2>/dev/null)
      [ -z "$proc_eff" ] && continue
      if [ "$proc_eff" != "0000000000000000" ] || [ "$proc_amb" != "0000000000000000" ]; then
        echo "PID $proc_pid ($proc_name) user=$user_name"
        ...
      fi
    done | head -n 240
```

注释：

- 遍历 `/proc/[0-9]*/status`，只要 `CapEff` 或 `CapAmb` 非零就输出该进程的全部五个能力集。`head -n 240` 是行数上限，不是进程数上限；输出被截断时后面进程不可见（漏报点）。
- `CapAmb` 非零是容器/文件能力场景特有：环境能力在 exec 时可能被加入 permitted。把它与 `CapEff` 一道作为"非零"判据是较新的写法。
- 检测视角：这些输出依赖 `/proc` 可读；隐藏 PID 命名空间或受限 procfs 会让枚举不完整。

## 8. 文件能力与 `capsVB` 匹配表

原文 `4_Capabilities.sh:106-136`（节选）：

```bash
  echo "Files with capabilities (limited to 50):"
  ...
  getcap -r / 2>/dev/null | head -n 51 | while read cb; do
    cap_inventory_count=$((cap_inventory_count + 1))
    if [ "$cap_inventory_count" -gt 50 ]; then
      echo "Capability inventory is partial: more than 50 files have capabilities."
      break
    fi
    capsVB_vuln=""
    case "$cb" in
      */gdb\ *cap_sys_ptrace*)
        echo "$cb" | sed -${E} "s,.*,${SED_RED_YELLOW},"
        continue
        ;;
    esac
    for capVB in $capsVB; do
      capname="$(echo "$capVB" | cut -d ':' -f 1)"
      capbins="$(echo "$capVB" | cut -d ':' -f 2)"
      if [ "$(echo "$cb" | grep -Ei $capname)" ] && [ "$(echo "$cb" | grep -E $capbins)" ]; then
        echo "$cb" | sed -${E} "s,.*,${SED_RED_YELLOW},"
```

注释：

- `getcap -r /` 对每个带文件能力的文件输出 `路径 能力=+...`；`head -n 51` 与 111-114 行的上限说明（`Capability inventory is partial`）是一处显式漏报声明。
- 118-120 行给 `gdb` + `cap_sys_ptrace` 单独特判：gdb 可借此 ptrace 任意进程（读内存/改内存）。这比 `capsVB` 里的通用 `cap_sys_ptrace:python` 更精确（`gdb ` 带空格匹配的是参数，而非文件名）。
- 124-132 行按 `variables/capsVB.sh:16-27` 的 `能力名:程序名正则` 表匹配，例如 `cap_sys_admin:mount|python|perl|ruby|php|node|lua|bash`、`cap_dac_override:python|perl|ruby|php|node|lua|bash|vim|cp|dd`、`cap_setuid:peass{CAP_SETUID_HERE}`。命中即视为"该能力位+该程序"的组合可利用（GTFOBins 的 capabilities 上下文）。`grep` 不区分大小写且不锚定边界，因此名字里带子串的无关文件会误报。

## 9. 可写文件能力文件与 binfmt_misc 线索

原文 `4_Capabilities.sh:137-165`（节选）：

```bash
    cap_path=${cb%% *}
    cap_rights=${cb#* }
    cap_rights=${cap_rights#= }
    if [ "$binfmt_probe_count" -lt 8 ] && [ ! "$IAMROOT" ] && [ "$STRINGS" ] &&
       [ -f "$cap_path" ] && [ ! -L "$cap_path" ] &&
       [ -r "$cap_path" ] && [ -x "$cap_path" ] &&
       printf '%s\n' "$cap_rights" | grep -Eq '(^|[ ,])cap_dac_override(,cap_[a-z0-9_]+)*[+=][eip]*e[eip]*($|[[:space:]])'; then
      ...
            if LC_ALL=C "$STRINGS" -a "$cap_path" 2>/dev/null | grep -Fxq '/proc/sys/fs/binfmt_misc/register'; then
              printf '  binfmt_misc helper review candidate: %s (...)\n' "$cap_path"
    ...
    if ! [ "$IAMROOT" ] && [ -w "$(echo "$cb" | cut -d" " -f1)" ]; then
      echo "$cb is writable" | sed -${E} "s,.*,${SED_RED},"
```

注释：

- 139-141 行把 `getcap` 输出拆成 `路径` 与 `能力列表`：`${cb%% *}` 取空格前、`${cb#* }` 取空格后并去掉 `= `。
- 142-158 行是一个纯静态的启发：目标文件带 `cap_dac_override` 且**有效位**（正则中含 `e` 的 flag 段）、是普通文件非符号链接、可读可执行、且 `strings` 里出现字面量 `/proc/sys/fs/binfmt_misc/register`，则提为候选。原因：往 binfmt_misc/register 写一行即可注册一个解释器，若该解释器又带 `cap_dac_override`，就能绕过通常的"binfmt_misc 需 CAP_SYS_ADMIN 或可写挂载"的限制。153 行的括注逐项列出未验证的前提（`caller control, writable proc mount, kernel policy, interpreter access, and SUID transition unverified`），是"线索非结论"的写法。
- 159-161 行：文件能力文件本身可写（`-w`）→ 直接替换/改写能力位即可提权，是最强信号。
- 164-165 行调用 `checkSnapConfineCVE20268933` / `checkSnapConfineCVE20263888`，是 snap-confine 相关的能力上下文检查，函数定义在别的 parts 文件里，本文不展开。

## 10. 与检测的对应

- `find -perm -4000`/`-perm -2000` 与 `getcap -r /` 是主机基线应定期采集的三类对象（SUID、SGID、file capabilities）；基线对比能发现新增/改写，而 linPEAS 只报告当前快照。
- 高信号条件：SUID/SGID 文件可写或属主非 root；与系统 shell 逐字节相同的 SUID 文件；带 `cap_dac_override` 的 binfmt_misc 候选；gdb `cap_sys_ptrace`。这些在 auditd 中对应 `execve` 路径与 `chmod`/`setxattr` 的 `security.capability` 写入。
- 枚举工具自身的行为：SUID 分支会对未知二进制调用 `ldd`/`readelf`/`strace`，是"短时间内大量 execve + 打开 /proc/*/status"的模式，可见于进程审计。

## 文末出处

- PEASS-ng（linPEAS）：<https://github.com/peass-ng/PEASS-ng>，提交 `4de11b0bfd5fb1d58834172aa95afd2843d3b286`，GPL-3.0，取得日期 2026-12-20。路径相对 `上游原文/peass/linPEAS/builder/linpeas_parts/`。
- 本库补写文字按项目约定采用 MIT。来源与许可边界见 [来源说明](../../../../参考资料/来源说明/红队与对抗/Linux提权.md)。
