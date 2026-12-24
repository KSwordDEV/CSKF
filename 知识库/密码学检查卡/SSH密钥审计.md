# SSH 主机与用户密钥审计（B-CRY-05）

适用系统与版本：OpenSSH 8.x–10.x（Linux/BSD 服务端与客户端；Windows OpenSSH Server 9.x+）｜ 权限与前提：读取 `/etc/ssh/ssh_host_*.pub` 公钥与 `sshd -T` 需普通用户或 root；读取其他用户 `~/.ssh/authorized_keys`、私钥权限与影子口令状态需 root / sudo 或管理员 ｜ 完整命令：`ssh-keygen -l -f <HOST_KEY_PUB>`；`sshd -T` 查看生效配置；`stat` 检查 `.ssh` 与 `authorized_keys` 权限；检查 `PermitRootLogin` / `PasswordAuthentication` / `PubkeyAuthentication` ｜ 预期输出或字段样例：`256 SHA256:<HASH> root@<HOSTNAME> (ED25519)`、文件权限 `0600`/`0700`、`permitrootlogin without-password`（新版显示 `prohibit-password`）等 ｜ 失败或空结果判据：`sshd -T` 报权限或参数错误（用 `-C` 指定连接上下文）、私钥缺失、弱算法未禁用、私钥权限过宽 ｜ 对应事件与日志字段：Linux `sshd` 日志（`auth.log` / `secure`）`Accepted publickey ... SHA256:<FINGERPRINT>` / `Accepted password`；Linux auditd `USER_LOGIN`（事件类型名）；Windows OpenSSH Operational 日志（提供程序 `OpenSSH`，事件 ID 写卡时核对）与 Windows 安全事件 ID 4624（登录类型 3 / 10）｜ 来源与许可：OpenSSH 手册与发行说明（BSD 类许可证）、Microsoft OpenSSH 文档（CC BY 4.0）、Linux man-pages（GPL/多种声明）｜ 证据状态：文档核对

攻击/工具侧 SSH 命令对照见 [SSH密钥](../安全开发/密码学基础/命令卡/SSH密钥.md)。

## 适用系统与版本

- Linux OpenSSH（Ubuntu/Debian 配置路径 `/etc/ssh/sshd_config` 与 `/etc/ssh/sshd_config.d/*.conf`；RHEL/CentOS/Rocky 路径相同，`Include` 顺序影响覆盖结果）。
- Windows OpenSSH Server（配置 `C:\ProgramData\ssh\sshd_config`，主机密钥 `C:\ProgramData\ssh\ssh_host_*`，管理员公钥授权文件 `C:\ProgramData\ssh\administrators_authorized_keys`）。

## 权限与前提

- `sshd -T` 解析完整配置（含 `Include` 子配置）在非 root 下一般可运行，但如果某个 `Include` 或私钥文件路径无读权限可能报错或漏掉权限告警；用 `sudo sshd -T` 结果最准确。
- 检查用户级 `authorized_keys` 时必须遍历所有本地用户家目录（包括非 `/home` 下的服务账户或 `/etc/passwd` 中自定义家目录），而不是只 `ls /home/*`。
- 本卡全部命令只读；审计私钥时**绝不打印私钥文件正文**，只列出路径、权限、属主与公钥指纹。

## 完整命令

### 1. 主机密钥算法、指纹与有效 sshd 配置（Linux）

```bash
# 1.1 查看系统所有公钥主机密钥的类型、位数与 SHA256 指纹（-l 显示指纹，-f 指定公钥文件）
for k in /etc/ssh/ssh_host_*_key.pub; do
    [ -r "$k" ] && ssh-keygen -l -f "$k"
done

# 只列公钥类型与私钥权限，不 cat 私钥内容
ls -l /etc/ssh/ssh_host_* 2>/dev/null

# 1.2 读取 sshd 最终生效配置（-T 按解析规则打印有效配置，解决 sshd_config.d Include 顺序覆盖问题）
sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication|pubkeyauthentication|permitemptypasswords|kbdinteractiveauthentication|challengeresponseauthentication|usedns|allowusers|allowgroups|denyusers|maxauthtries|loglevel|hostkey|kexalgorithms|hostkeyalgorithms|ciphers|macs) '

# 若 sshd -T 提示无法判断来源地址等连接上下文（新版 OpenSSH 对 Match Address 需要连接信息）：
sudo sshd -T -C user=<USER>,host=<DOMAIN>,addr=<TARGET_IP> | grep -E '^(permitrootlogin|passwordauthentication|hostkeyalgorithms) '
```

判读要点：
- 主机密钥优先 `ED25519`；RSA 主机密钥建议 ≥3072 位；若仍存在 `ssh_host_dsa_key` 或 RSA 1024 位密钥文件且被 `sshd -T` 的 `hostkey` 引用 → 弱主机密钥风险。
- 关注 `kexalgorithms` / `hostkeyalgorithms` 中是否仍显式启用 `diffie-hellman-group1-sha1`、`diffie-hellman-group14-sha1`、`ssh-dss` 等已淘汰项；OpenSSH 新版本默认已禁用，配置中显式写 `+` 追加会重新启用。
- `permitrootlogin` 应为 `no`（或限定场景的 `prohibit-password` 仅限密钥且受监控）；`passwordauthentication` 若为 `yes` 需与“口令失效/禁用”策略一并评估（下节第 3 部分）。

### 2. `authorized_keys` 权限、来源与限制选项审计（Linux）

```bash
# 遍历所有本地可登录或普通用户的家目录，检查 .ssh 与 authorized_keys 权限
# 注意：authorized_keys 属主应为该用户或 root，权限不超过 0600（组/其他不可写，OpenSSH StrictModes 会拒绝组可写文件）
awk -F: '$3 >= 1000 || $1 == "root" { print $1 ":" $6 ":" $7 }' /etc/passwd | while IFS=: read -r user home shell; do
    [ -d "$home/.ssh" ] || continue
    echo "=== 用户 $user ($home) ==="
    stat -c '%a %U:%G %n' "$home" "$home/.ssh" 2>/dev/null
    for f in "$home/.ssh/authorized_keys" "$home/.ssh/authorized_keys2"; do
        if [ -f "$f" ]; then
            stat -c '%a %U:%G %n 行数:' "$f"; wc -l < "$f"
            # 统计每个公钥来源（仅打印注释/来源列与限制选项，不输出完整密钥 base64 内容）
            awk 'NF>=2 && $1 !~ /^#/ {
                if ($1 == "from=" || $1 ~ /^options/ || $1 ~ /^(command|restrict|no-pty|no-agent-forwarding|from=|permitopen=|principals=|expiry-time=)/) {
                    print "第" NR "行 带限制选项"
                } else {
                    print "第" NR "行 无限制选项: 算法="$1" 注释="$NF
                }
            }' "$f"
            # 更可靠地检查每行第一个字段是否为选项（OpenSSH 选项以逗号分隔且不以 ssh- / ecdsa- / sk- 开头）：
            awk 'NF>=2 && $1 !~ /^#/ {
                if ($1 !~ /^(ssh-|ecdsa-|sk-)/) {
                    print "第" NR "行 [限制选项]: " $1
                } else {
                    print "第" NR "行 [裸公钥] 算法=" $1 " 注释=" $NF
                }
            }' "$f" | head -n 50
        fi
    done
done

# 用 ssh-keygen 提取每个 authorized_keys 公钥指纹，与已知资产指纹比对来源（只输出算法与指纹）
while read -r line; do
    echo "$line" | ssh-keygen -lf - 2>/dev/null
done < /path/to/authorized_keys
```

说明：`authorized_keys` 行格式为 `[options] keytype base64-key [comment]`。若 `$1` 不以 `ssh-`、`ecdsa-`、`sk-`（FIDO 安全密钥）开头，则 `$1` 是 options（如 `from="192.0.2.*",no-pty,command="/usr/local/bin/backup.sh"`）。
- 安全审查重点：`from=` 来源 IP 限制、强制命令 `command=`、`restrict`（隐含禁用 pty、agent/X11 转发等）、`no-port-forwarding` / `permitopen="host:port"` 是否存在；裸公钥（无任何选项）多见于交互式运维，但高权限服务账户需评估是否收敛。

### 3. 口令认证与口令失效（锁定）状态检查（Linux）

```bash
# 检查 shadow 口令状态（passwd -S 输出第二字段：L 锁定 / NP 无口令 / P 有可用口令）
# 批量检查可交互登录 shell（如 /bin/bash）但 shadow 有可用口令的账户
awk -F: '$7 ~ /(bash|sh|zsh)$/ { print $1 }' /etc/passwd | while read -r u; do
    status=$(sudo passwd -S "$u" 2>/dev/null | awk '{print $2}')
    echo "$u password_status=$status"
done

# 检查 PAM 中 sshd 是否允许空口令或绕过认证（仅 grep 配置行）
grep -vE '^\s*#|^\s*$' /etc/pam.d/sshd
```

判读：SSH `PasswordAuthentication yes` 配合 `PermitEmptyPasswords no` 时，shadow 为 `L`（锁定）或 `NP`（无口令）的账户通常无法直接用口令登录（`NP` 空口令在 `PermitEmptyPasswords no` 下被拒）；但若账户仅禁用口令而保留 `authorized_keys`，密钥登录仍可用——这正是“口令失效”核查要点：禁用口令不等于禁用 SSH 登录，需同时确认 `pubkeyauthentication` 与 `authorized_keys` 归属。

### 4. Windows OpenSSH 主机与用户密钥检查（PowerShell）

```powershell
# 主机密钥文件列表与公钥指纹（Windows OpenSSH 安装路径 C:\ProgramData\ssh）
Get-ChildItem 'C:\ProgramData\ssh\ssh_host_*.pub' | ForEach-Object {
    Write-Host "== $($_.Name) =="
    & ssh-keygen.exe -l -f $_.FullName
}

# sshd_config 生效项（Windows OpenSSH 支持 sshd.exe -T）
& 'C:\Windows\System32\OpenSSH\sshd.exe' -T | Select-String -Pattern '^(permitrootlogin|passwordauthentication|pubkeyauthentication|authorizedkeysfile|hostkey) '

# 检查 administrators_authorized_keys 与普通用户 authorized_keys 的 ACL（Windows OpenSSH 要求 ACL 仅允许 SYSTEM 和 Administrators，否则 sshd 拒绝读取）
$paths = @('C:\ProgramData\ssh\administrators_authorized_keys') +
         (Get-ChildItem C:\Users -Directory -ErrorAction SilentlyContinue | ForEach-Object { Join-Path $_.FullName '.ssh\authorized_keys' })
foreach ($p in $paths) {
    if (Test-Path $p) {
        Write-Host "== ACL: $p =="
        (Get-Acl $p).Access | Select-Object IdentityReference, FileSystemRights, AccessControlType
        & icacls.exe $p
    }
}
```

## 预期输出或字段样例

1. `ssh-keygen -l -f` 输出（合成指纹）：

   ```text
   256 SHA256:AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abc (ED25519)
   3072 SHA256:ZyxWvu9876543210zyxwvuABCDEF1234567890abcd root@<HOSTNAME> (RSA)
   ```

   若输出为 `1024 SHA256:... (RSA)` 或 `(DSA)`（256 位 DSA）→ 弱主机密钥需迁移。

2. `sshd -T` 过滤输出（合成）：

   ```text
   permitrootlogin no
   passwordauthentication no
   pubkeyauthentication yes
   permitemptypasswords no
   loglevel VERBOSE
   hostkey /etc/ssh/ssh_host_ed25519_key
   hostkey /etc/ssh/ssh_host_rsa_key
   ```

3. 权限样例：`.ssh` 为 `700`、`.ssh` 目录属主为 `<USER>`；`authorized_keys` 为 `600`；若 `authorized_keys` 显示 `666` 或 `620`（组可写）且 sshd 开启默认 `StrictModes yes` → sshd 会忽略该文件并拒绝公钥认证（这是“密钥明明配置了却登录不上”的常见原因）。

4. `passwd -S` 输出样例：`alice P 2026-09-01 0 99999 7 -1`（第二列 `P` 表示有可用口令哈希，未禁用口令）。

## 失败或空结果判据

- **`sshd -T` 报 `Missing privilege separation directory` 或 `sshd re-exec requires execution with an absolute path`**：部分 Linux 环境（尤其容器或手工编译 OpenSSH）需用绝对路径调用 `/usr/sbin/sshd -T`；容器内未运行 sshd 时 `pgrep sshd` 为空，需直接检查配置文件 `/etc/ssh/sshd_config` 与 `sshd_config.d/*`。
- **找不到主机公钥 `.pub`**：私钥存在但 `.pub` 文件被清理时，可用 `ssh-keygen -y -f /etc/ssh/ssh_host_ed25519_key > <TMP_PUB>` 临时提取公钥后再算指纹（`ssh-keygen -l -f` 也可直接读取部分未加密私钥，但权限需 0600）；测试后删除临时公钥文件。
- **`authorized_keys` 遍历时无结果**：检查是否有用户自定义了 `AuthorizedKeysFile` 路径（`sshd -T | grep authorizedkeysfile` 可确认非默认路径，例如 `/etc/ssh/authorized_keys/%u`）。
- **权限过严导致误判为“密钥未生效”**：OpenSSH `StrictModes yes` 要求家目录、`.ssh` 目录、`authorized_keys` 不能被组或其他用户写；若发现 `authorized_keys` 权限过宽，sshd 日志会记录 `Authentication refused: bad ownership or modes for directory`（`loglevel VERBOSE` 或错误日志可见）。
- **无 root 权限读 `~/.ssh/`**：普通用户审计其他家目录得到 `Permission denied` → 用配置管理或集中审计 Agent 提权读取元数据（仅指纹与权限位），不要尝试绕过权限。
- **客户端安全密钥（FIDO/U2F `sk-ecdsa-sha2-nistp256@openssh.com`）**：注释或来源需要单独标记为硬件绑定密钥，强度高于普通文件私钥，不应误列入“文件明文私钥”清理项。

## 对应事件与日志字段

- Linux OpenSSH 登录日志：`<LOG_PATH>`（Debian/Ubuntu `/var/log/auth.log`，RHEL/Rocky `/var/log/secure`，或 `journalctl -u ssh` / `journalctl -u sshd`）。
  - 关键日志样例：`Accepted publickey for <USER> from <TARGET_IP> port <PORT> ssh2: ED25519 SHA256:<FINGERPRINT>`（启用默认日志级别即输出指纹；`loglevel VERBOSE` 还记录密钥位数与连接参数）。
  - 口令登录特征：`Accepted password for <USER> from <TARGET_IP> port <PORT> ssh2`；若已要求禁用口令却仍出现 `Accepted password` → 审计规则应立即告警。
  - 认证失败特征：`Failed password for ...`、`Invalid user ... from <TARGET_IP>`、`Authentication refused: bad ownership or modes`。
- Linux auditd：`type=USER_LOGIN`（记录 `acct`、`terminal`、`addr`、`hostname`、`res` 成功/失败）以及 sshd 可执行文件对 `authorized_keys` 的读取审计（需自定义 `-w` 规则时写卡时核对 syscall 事件，如 `openat`）。
- Windows OpenSSH：事件查看器 `应用程序和服务日志 → OpenSSH → Operational`（提供程序 `OpenSSH`，具体事件 ID 写卡时核对）；Windows 安全日志事件 ID `4624`（账户登录成功，字段 `LogonType`：网络登录 `3`、远程交互式登录 `10`；OpenSSH 在 Windows 上通常记为 `LogonType=3` 或 `5`，以实测审计策略为准）、`4625`（登录失败，字段 `FailureReason`、`LogonType`、`SourceNetworkAddress`）。
- 统一占位符：`<HOSTNAME>`、`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<PORT>`、`<FINGERPRINT>`、`<TMP_PUB>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 来源与许可

- OpenBSD / OpenSSH 官方手册：`sshd(8)`、`sshd_config(5)`、`ssh-keygen(1)`（OpenSSH Project），https://man.openbsd.org/sshd.8 、https://man.openbsd.org/sshd_config.5 、https://man.openbsd.org/ssh-keygen.1 ；版本：OpenSSH 9.x/10.x 手册，取得时间 2026-12-24；许可：BSD 2-Clause / BSD 类许可证（OpenSSH 代码许可证声明）；适用条件：`sshd -T` 在 OpenSSH 7.x+ 通用，`-C` 连接参数用于 `Match` 块上下文。
- Linux man-pages：`passwd(1)`、`stat(1)`（Michael Kerrisk 等，Linux man-pages 项目），https://man7.org/linux/man-pages/ ；版本：2026-12-24 在线手册；许可：按各手册页声明（多为 GPL-2.0+ 或 BSD）；适用条件：Linux 发行版。
- Microsoft Learn — OpenSSH Server Configuration for Windows Server and Windows（Microsoft），https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_server_configuration ；版本：Windows Server 2019+/Windows 10+ 文档，取得时间 2026-12-24；许可：CC BY 4.0；适用条件：`administrators_authorized_keys` 特殊路径与 ACL 规则仅适用于 Windows OpenSSH Server 默认 `Match Group administrators` 块。

## 证据状态

证据状态：文档核对

本卡命令与选项依据 OpenSSH 手册与 Microsoft OpenSSH 文档编写，未在真实 SSH 服务器上执行；示例指纹与权限输出均为合成示意。
