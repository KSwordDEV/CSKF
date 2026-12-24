# 嵌入式 Linux 只读根与 UCI 配置核对检查卡（OpenWrt 24.10 / Buildroot 2025.02）

适用系统与版本：OpenWrt `24.10`（`v24.10.0`，opkg 包管理 + procd + UCI）与 Buildroot `2025.02`（BusyBox SysV init `rcS` 或自选 init 系统）固件运行环境（实体设备 SSH 只读会话或 QEMU 启动的隔离固件实例），离线分析机为 Linux/macOS/WSL ｜ 权限与前提：目标系统授权 SSH 只读账号或本地串口 shell（读取挂载表、`/usr/lib/opkg` 与 `/etc/config` 元数据）；**禁止**执行 `mount -o remount`、`uci commit`/`set`、`opkg install/remove`、写 `/etc/uci-defaults/` 或重启服务 ｜ 完整命令：见 `## 完整命令`（本机 SSH 远程只读采集脚本、overlay upperdir 文件清单核对、opkg `md5sums` 过滤 conffiles 校验、UCI delta `uci changes` 与脱敏导出核对、Buildroot SysV init 只读核对） ｜ 预期输出或字段样例：根与 `/overlay` 挂载类型及 `ro`/`rw` 标志、upperdir 可写文件清单、`uci changes` 行数、非 conffiles 哈希不匹配文件列表与 rc 汇总 ｜ 失败或空结果判据：`opkg` 不存在（Buildroot 或 OpenWrt apk 变体）、`md5sums` 目录为空（固件构建裁掉了包数据库）、`/overlay` 未挂载（只读根为直接 SquashFS 无 overlay）时脚本返回空或 `not_present` 状态，不能误判为「无篡改」 ｜ 对应事件与日志字段：远程 syslog（`<LOG_PATH>` 占位）中 `syslog`/`procd`/`ubus`/sshd 字段；OpenWrt 常见 `logread` 文本行；无固定 `<EVENT_ID>`（非 Windows 事件源），进程执行审计需目标内核/auditd 或主机构建机审计支持 ｜ 来源与许可：OpenWrt `v24.10.0`（GPL-2.0）、Buildroot `2025.02`（GPL-2.0+ 等混合许可，见各包）本地归档源码与官方文档；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-002`。目标路径 `嵌入式Linux配置与根文件系统.md` 已由并行红队条目 `R-DEEP-003` 写入机制拆解与 Shell 代码卡（位于上级目录），本卡按「不改其他已有卡」原则落在同级 `检查卡/` 子目录，定位为**现场只读核查命令卡 + 蓝队判据与规则方向**，机制细节直接链原正文：

- 机制与源码拆解（含 SquashFS/overlayfs、preinit/procd、UCI 与 R-DEEP-003 的 Shell 代码卡）：[嵌入式Linux配置与根文件系统.md](../嵌入式Linux配置与根文件系统.md)
- 归档上游源码与哈希：[上游原文/README.md](../上游原文/README.md)、[SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)
- 互补固件命令卡：[固件命令卡 README](../命令卡/固件命令卡/README.md)、[文件系统解包](../命令卡/固件命令卡/文件系统解包.md)、[固件仿真](../命令卡/固件命令卡/固件仿真.md)、[签名与更新](../命令卡/固件命令卡/签名与更新.md)、[固件成分清单](../../../固件检查卡/成分清单.md)

## 适用系统与版本

- **OpenWrt 24.10 特有边界**：
  - 根文件系统通常是 SquashFS（只读）叠加 overlayfs（JFFS2 或 ext4/f2fs 可写层）；`/etc` 下的「可写」往往来自 upperdir，即使 `/proc/mounts` 显示 `rootfs` 为 `ro`，叠加后的 `/` 仍可能是 `rw`。判「只读根基线」要同时看挂载源与 mount flags（`ro`/`rw`）以及 overlay `upperdir` 路径。
  - 启动顺序：preinit 阶段 source `/lib/preinit/*`（如 `80_mount_root` 挂载根并支持 `rootfs_mount_options.` 内核参数注入挂载选项），之后 procd 接管启动 `/etc/init.d/` 脚本与 `/etc/uci-defaults/` 一次性脚本。向 overlay upper 写入 `/lib/preinit/` 新脚本或 `/etc/init.d/` 启用项（`/etc/rc.d/S*` 软链接）属于持久化敏感面。
  - 包数据库：OpenWrt 24.10 默认使用 `opkg`（状态在 `/usr/lib/opkg/status`，包文件清单与哈希在 `/usr/lib/opkg/info/<pkg>.list` 和 `<pkg>.md5sums`，受保护配置文件列表在 `<pkg>.conffiles`）。注意主线快照后续版本转向 `apk`；若 `/etc/opkg` 不存在且存在 `/lib/apk` 或 `apk` 二进制，按 apk 数据库调整（本卡不把 `apk` 命令写死进主流程，先探测 `command -v opkg`）。
  - UCI 配置：已提交配置存 `/etc/config/<package>`，未提交修改先落 `/tmp/.uci/` delta 文件（`uci changes` 显示内存/tmpfs 中未 commit 的差异）。因此「重启后恢复基线」只能说明 delta 在 tmpfs 被清掉，不能证明 `/etc/config` 未被改。
- **Buildroot 2025.02 特有边界**：
  - Buildroot 默认**没有运行时包管理器与 opkg 式包数据库**；运行时完整性核对应以构建阶段导出的 rootfs 清单（构建机 `output/target` 或根文件系统 tar 包文件清单/哈希）对比设备端文件哈希，而不是去找 `dpkg`/`rpm`/`opkg`。
  - 若选 SquashFS 且未配 overlay（或配 tmpfs 可写 `/tmp`、`/run`），重启后 `/etc` 修改丢失——除非被改到了持久块分区挂载点（如 `/data` 自定义挂载）或启动参数被改。SysV init 路径为 `/etc/init.d/rcS` 执行 `/etc/init.d/S??*` 脚本；需同时检查 `/etc/init.d/` 非 `S` 前缀的可疑新脚本（可能被 `rcS` 调用链或其他脚本 source）。

## 权限与前提

- 在 SSH 采集端执行以下命令（`ssh -o BatchMode=yes -o StrictHostKeyChecking=yes <USER>@<TARGET_IP> ...`），其中 `<USER>` 为已授权只读账号（嵌入式固件若只有 `root` shell，只在授权隔离靶场/自有设备上按最小命令白名单执行；每次执行记录命令原文到本地审计记录）。
- 不在目标机写入临时脚本或日志：通过 `ssh ... 'sh -s' < <LOCAL_COLLECT_SCRIPT>` 把本地脚本经标准输入传给远端 `sh` 执行，所有输出重定向到**分析主机本地** `<EVID_DIR>` 文件，避免污染设备 overlay upperdir！
- 隐私与凭据保护：UCI 配置可能含 Wi-Fi PSK、PPPoE 密码、API 密钥；导出的配置在输出前用 `sed` 对 `password`/`key`/`psk`/`secret` 选项值打码，且分析主机输出目录权限设为 `chmod 700 <EVID_DIR>`（仅本机文件 ACL 修改，不改远端设备）。
- 占位符：`<TARGET_IP>`、`<USER>`、`<EVID_DIR>`（本机证据目录）、`<LOCAL_COLLECT_SCRIPT>`（本地采集脚本路径）、`<ROOTFS_TAR>`（Buildroot 构建输出的 rootfs tar 文件）、`<MANIFEST_JSON>`（本地构建基线清单）、`<HOSTNAME>`、`<LOG_PATH>`。

## 完整命令

1. 先写本地采集脚本 `<LOCAL_COLLECT_SCRIPT>`（在目标设备远端 `sh` 下只读执行；全部结果打印到 stdout 由本机 SSH 客户端落盘）：

```sh
#!/bin/sh
# remote_ro_collect.sh：远端只读采集；不写任何远端文件、不改挂载与配置
export LC_ALL=C
echo "=== OS_RELEASE ==="
cat /etc/os-release 2>/dev/null
echo "=== UNAME ==="
uname -a
echo "=== MOUNTINFO_ROOT_AND_OVERLAY ==="
awk '$5 == "/" || $5 == "/overlay" || $5 ~ /upper/ || / - overlay / || /squashfs/ {print}' /proc/self/mountinfo 2>/dev/null
echo "=== CMDLINE ==="
cat /proc/cmdline 2>/dev/null
echo "=== PKG_TOOL ==="
if command -v opkg >/dev/null 2>&1; then
    echo "pkg_mgr=opkg"
elif command -v apk >/dev/null 2>&1; then
    echo "pkg_mgr=apk"
else
    echo "pkg_mgr=none"
fi

echo "=== UCI_UNCOMMITTED_CHANGES ==="
if command -v uci >/dev/null 2>&1; then
    uci changes 2>&1 | sed -E 's/(password|key|psk|secret)([^=]*=).*/\1\2<REDACTED>/I'
    echo "uci_changes_lines=$(uci changes 2>/dev/null | wc -l | tr -d ' ')"
else
    echo "uci=absent"
fi

echo "=== PREINIT_AND_INITD_LISTING ==="
# 列权限/属主/大小/链接目标；BusyBox ls 通用支持这些选项，避免依赖 GNU find -printf
ls -la /lib/preinit /etc/init.d /etc/rc.d /etc/uci-defaults 2>/dev/null
ls -la /etc/uci-defaults 2>/dev/null | grep -v '^total' | grep -v '^d' | head -n 20

echo "=== RC_SYMLINKS ==="
# 列出 S 开头启动链接指向；Broken 链接或指向 /tmp、/overlay 非预期路径需核查
for d in /etc/rc.d/S*; do
    [ -e "$d" ] || [ -L "$d" ] || continue
    printf '%s -> %s\n' "$d" "$(readlink "$d" 2>/dev/null)"
done

echo "=== OPKG_NON_CONFFILE_MISMATCH ==="
if [ -d /usr/lib/opkg/info ]; then
    # 遍历 md5sums；conffiles 内的配置允许管理员合法修改，先从核对清单剔除避免误报
    for m in /usr/lib/opkg/info/*.md5sums; do
        [ -f "$m" ] || continue
        pkg=$(basename "$m" .md5sums)
        while IFS= read -r line; do
            fpath=$(printf '%s\n' "$line" | sed 's/^[0-9a-fA-F]*  *//')
            if [ -f "/usr/lib/opkg/info/$pkg.conffiles" ] && grep -Fxq "$fpath" "/usr/lib/opkg/info/$pkg.conffiles" 2>/dev/null; then
                continue
            fi
            if ! md5sum "$fpath" 2>/dev/null | awk -v exp="$(printf '%s\n' "$line" | awk '{print $1}')" 'BEGIN{ok=0} {if ($1==exp) ok=1} END{exit !ok}'; then
                echo "MD5_DIFF pkg=$pkg file=$fpath"
            fi
        done < "$m"
    done
    echo "opkg_status_size=$(wc -c < /usr/lib/opkg/status 2>/dev/null | tr -d ' ')"
else
    echo "opkg_info_dir=absent"
fi

echo "=== SYSLOG_SNAPSHOT ==="
logread 2>/dev/null | tail -n 100
echo "=== DONE ==="
```

2. 在分析主机执行 SSH 只读采集与本地落盘（输出文件放在分析机 `<EVID_DIR>`；注意脚本内用到了 `grep`/`awk` 等本机统计，不修改远端）：

```bash
# 1) 本机准备仅所有者可读写的证据目录
mkdir -p <EVID_DIR> && chmod 700 <EVID_DIR>

# 2) 通过 ssh 'sh -s' 把脚本内容经 stdin 送入远端 sh；远端不会生成脚本文件
# -o BatchMode=yes 禁止交互输入密码挂起；ConnectTimeout=10 限制连接等待秒数
ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=yes \
    <USER>@<TARGET_IP> 'sh -s' < <LOCAL_COLLECT_SCRIPT> \
    > <EVID_DIR>/collect_<HOSTNAME>.txt 2> <EVID_DIR>/ssh_err_<HOSTNAME>.log
echo "ssh_collect_rc=$?"

# 3) 本机提取挂载 ro/rw 标志与关键摘要（grep 只读分析刚落盘的文本）
grep -A 5 '=== MOUNTINFO_ROOT_AND_OVERLAY ===' <EVID_DIR>/collect_<HOSTNAME>.txt
grep -E '^(pkg_mgr|uci_changes_lines=|MD5_DIFF)' <EVID_DIR>/collect_<HOSTNAME>.txt | head -n 60

# 4) 对落盘证据文件做 SHA-256 固化证据哈希（分析机本地操作）
sha256sum <EVID_DIR>/collect_<HOSTNAME>.txt > <EVID_DIR>/collect_<HOSTNAME>.sha256
```

参数就地说明：`awk '$5 == "/" ...'` 中 mountinfo 第 5 字段是挂载点路径（mountpoint），` - overlay ` 段前的分隔符 `-` 用于分隔挂载信息与文件系统类型；`md5sum` 校验循环中 `awk` 比较期望 MD5 与实算 MD5，文件读不到（`md5sum` 失败）也会打印 `MD5_DIFF`（文件缺失同样应报告）；`StrictHostKeyChecking=yes` 拒绝主机密钥不匹配防中间人，首次连接需先通过可信带外渠道登记指纹到 `known_hosts`。

3. Buildroot 固件离线对比（在放有构建输出的工作站或离线分析机执行，不需要 SSH 连设备）：

```bash
# 1) 查看构建输出根文件系统 tar 内的文件列表（tar -t 只读列出，不解包到设备目录）
# <ROOTFS_TAR> 指构建产物 rootfs.tar（或按 Buildroot 配置命名的 .tar.gz，gzip 压缩用 tar -tzf）
tar -tvf <ROOTFS_TAR> 2>/dev/null | awk '{print $1, $3, $4, $6}' | sort > <EVID_DIR>/rootfs_tar_manifest.txt
head -n 20 <EVID_DIR>/rootfs_tar_manifest.txt

# 2) 核对构建目录版本文件（Buildroot 在 target 根写入 /etc/os-release 的 BUILD_ID 等字段）
grep -E '^(NAME|VERSION|ID|BUILD_ID)=' <BUILDROOT_TARGET_DIR>/etc/os-release 2>/dev/null
```

占位符 `<BUILDROOT_TARGET_DIR>` 为本机 Buildroot 构建输出 `output/target` 目录路径；若只有压缩 tar 包，把第 2 步改成离线解到临时只读目录再 grep，或直接对设备读到的 `/etc/os-release` `BUILD_ID` 与构建 `.config` 中 `BR2_VERSION` 做比对。

## 预期输出或字段样例

`collect_<HOSTNAME>.txt` 合成样例片段（路径与包名均为合成演示）：

```text
=== MOUNTINFO_ROOT_AND_OVERLAY ===
28 1 0:20 / / rw,relatime - overlay overlay rw,lowerdir=/,upperdir=/overlay/upper,workdir=/overlay/work
35 28 31:0 / / ro,noatime - squashfs /dev/mtdblock5 ro,noatime
...
=== PKG_TOOL ===
pkg_mgr=opkg
=== UCI_UNCOMMITTED_CHANGES ===
system.ntp.server='pool.example.invalid'
uci_changes_lines=1
=== RC_SYMLINKS ===
/etc/rc.d/S19dnsmasq -> ../init.d/dnsmasq
/etc/rc.d/S99ztunnel -> ../init.d/ztunnel
=== OPKG_NON_CONFFILE_MISMATCH ===
MD5_DIFF pkg=base-files file=/bin/busybox
opkg_status_size=48210
```

判读样例：

- 挂载行中第一个 `rw,relatime - overlay overlay` 表示 `/` 是可写 overlay 合并视图；这不等于「违反只读根」，而是 OpenWrt 默认设计——**必须**结合 `<BASELINE>` 看 upperdir 里多出了哪些非预期文件。若基线声称「全只读无持久化」，出现 `rw` overlay 即配置偏离。
- `S99ztunnel` 启动链接指向非基线脚本名（示例）且对应 `/etc/init.d/ztunnel` 存在于 overlay 而包数据库 `pkg` 列表无记录，属于高价值持久化线索（合法第三方软件包也可能不在原厂 opkg 基线中，先核对包安装记录）。
- `MD5_DIFF pkg=base-files file=/bin/busybox`：非 conffiles 的二进制与 opkg 安装时 md5 不一致——可能是官方在线升级了 busybox 但本地 md5sums 库来自旧镜像（OpenWrt opkg 数据库与固件内文件版本不匹配）、本地软件包修补，或二进制被替换。下一步核对 `opkg list-installed busybox` 版本与固件版本是否一致。

## 失败或空结果判据

- **SSH 连接失败或退出码非 0**：`ssh_collect_rc` 非 0 时采集文件可能只有错误信息（`ssh_err_<HOSTNAME>.log` 有 `Permission denied (publickey)`、`Connection timed out`、`Host key verification failed`）。这是采集通道失败，绝不能把空结果写成「UCI 无变更 / 包完整」。下一步：核对密钥/账号授权、`known_hosts` 指纹或是否只允许串口本地访问。
- **BusyBox 工具参数不兼容**：精简固件 `find` 不支持 `-printf`（本卡主脚本特意使用 `ls -la` 与 `readlink` 规避）；`grep -E`/`sed -E` 在 OpenWrt BusyBox 默认配置支持，但裁剪掉的 Buildroot 配置若关闭 `FEATURE_SED_EXTENDED_REGEXP` 会报 `sed: invalid option -- 'E'`——采集脚本中 `sed` 报错会输出到 stderr，本机查看 `<EVID_DIR>/ssh_err_*.log` 并把命令换成 `sed -r`（GNU 风格）或 Python 离线脱敏。
- **`opkg_info_dir=absent` 或无 MD5_DIFF 输出**：原因可能是 (a) Buildroot 无 opkg；(b) OpenWrt 新构建裁掉了 `/usr/lib/opkg/info`（镜像 squashfs 构建时常去掉包元数据以省空间）；(c) 全部匹配（好结果）。区分方法：先看 `=== PKG_TOOL ===` 输出 `pkg_mgr=opkg` 但 `opkg_info_dir=absent`，说明「装了 opkg 工具却丢了包数据库」，应列为**审计可见性缺口**，不能把「0 条 MD5_DIFF」算作完整性通过。
- **`uci_changes_lines` 为 0**：只代表当前 `/tmp/.uci/` 没有未提交 delta；已 `uci commit` 写入 `/etc/config/` 的篡改不会出现在 `uci changes`！必须与构建基线导出的 `/etc/config` 脱敏哈希或字段清单做对比（可在采集脚本追加对非敏感 UCI 包的规范化输出哈希）。
- **`MD5_DIFF` 集中在 `/etc/` 但声称已排除 conffiles**：有些第三方包或手工修改配置未登记在 `<pkg>.conffiles`，或升级脚本生成的 `/etc/config/*` 属于 OpenWrt 默认配置模板而非包内 conffile——用「基线清单中登记的允许配置变更路径」二次过滤，避免把正常配置漂移全判成入侵。
- **QEMU 仿真与实体 flash 差异**：QEMU `-drive` 用临时快照（`-snapshot`）时每次重启 overlay upperdir 都回退到初始状态，持久化测试在仿真里看似「重启消失」，不是设备真实行为；核对 QEMU 命令行是否带 `-snapshot` 或 `cache=unsafe` 临时盘。

## 对应事件与日志字段

OpenWrt/Buildroot 默认**没有 Windows 事件 ID**；通过 `logread`、远程 syslog 或 journald 汇总时按日志源/标识字段区分。`auditd` 在默认 OpenWrt 固件中通常未启用，不要默认假定有 auditd `SYSCALL` 记录；如有自编译启用 auditd 的内核，字段参考 Linux 通用 auditd（`type=SYSCALL`/`EXECVE`、`syscall`、`exe`、`key`、`auid`）。

| 数据源与路径占位 `<LOG_PATH>` | 事件/标识（`<EVENT_ID>` 若写入 SIEM 为自定义值，写卡时核对） | 关键字段 | 判读用途 |
| --- | --- | --- | --- |
| OpenWrt 远端 syslog / `logread` | `syslog_identifier=procd`（procd 守护进程日志）或 `procd` 相关行 | 时间戳、`host`、进程标识、`message`（实例名 service/instance、启动/停止/退出码/重启间隔描述文本——具体模板字符串按本地 `上游原文/` 下 procd 源码核对） | 同一服务名短时间反复重启/崩溃循环、非基线服务被 procd 拉起 |
| OpenWrt syslog / ubus 记录 | `ubusd` 或配置服务调用日志（是否开启按配置） | `client`/`session`（若记录）、对象名（`uci`/`network`/`file` 等）、方法名（如 `set`/`commit`/`call`——以实际开启的 ubus 审计日志为准） | 管理面远程改 UCI 配置的审计来源；默认 OpenWrt 未全开全量 ubus 写审计，主要靠 rpcd/uci 变更记录补充（参考 `OpenWrt管理面与更新校验` 专题） |
| SSH / Dropbear 认证日志 `<LOG_PATH>` | Dropbear（OpenWrt 默认 SSH 服务）或 OpenSSH | 来源 `<TARGET_IP>`/客户端 IP、用户名 `<USER>`、认证方式（pubkey/password）、结果、断开原因 | 非管理时段登录后直接出现 UCI delta 或服务重启的时间线关联；Dropbear 日志格式见官方文档/源码 |
| 本机采集脚本结构化摘要 `<EVID_DIR>/collect_<HOSTNAME>.txt` | 本卡自定义字段（非 syslog 原生） | `pkg_mgr`、`uci_changes_lines`、`MD5_DIFF`（`pkg`、`file`）、`overlay_rw`、`rc_symlink_target`、`BUILD_ID` | 可直接转成 SIEM 字段或定时基线 diff 的输入 |

规则方向（伪查询 / SIEM 规则草案，未执行规则引擎验证；适用于定时采集上述只读快照写入 SIEM 的场景）：

- **规则 R1（overlay 非基线持久化变更）**：连续两次采集间隔内，`upperdir` 清单中 `/etc/init.d/`、`/etc/rc.d/S*` 或 `/lib/preinit/` 下的文件/链接集合发生变化，且 `change_ticket_id` 字段为空（未关联发布/运维工单）。判据：`set(current) - set(baseline_prev)` 非空。误报：固件 `sysupgrade` 升级后 overlay 保留配置迁移——关联 `sysupgrade` 升级窗口与镜像 `BUILD_ID` 变化豁免。
- **规则 R2（运行中未提交 UCI 敏感改动超时未落盘/未回滚）**：`uci_changes_lines > 0` 持续超过两个采集周期（例如 10 分钟，按采集周期设定），且 diff 涉及 `firewall`、`network`、`dropbear`（或 sshd）管理访问控制段。误报：运维人员手工 `uci set` 调试中忘记 commit；用「维护时段 + 登录会话存在」标签降级，仍保留审计记录。
- **规则 R3（非 conffile 可执行文件 MD5 偏离基线）**：同一 `BUILD_ID` 下 `MD5_DIFF` 命中 `/bin/`、`/sbin/`、`/usr/bin/`、`/usr/libexec/` 文件，且连续两次采集均存在。误报：现场手工热补丁、官方 opkg 在线升级了单个包但固件仍报旧 `BUILD_ID`——把「包版本变化记录」作为辅助证据，与包管理器安装日志交叉核对。
- **规则 R4（启动后 uci-defaults 未清理堆积）**：正常 OpenWrt 启动执行完成后 `/etc/uci-defaults/` 中脚本通常被删除（执行失败或退出码非 0 的脚本会保留以便下次启动重试）。若基线启动完成后该目录非空文件数持续 > 基线值，提示一次性初始化脚本反复执行失败或被放入恶意自启脚本。误报：厂商自定义保留在 `/etc/uci-defaults/` 不删除的设计（看脚本内容/源码钩子，列厂商白名单）。

## 来源与许可

- OpenWrt `v24.10.0` 源码（本地归档于 `上游原文/OpenWrt/`；上游项目 <https://github.com/openwrt/openwrt>，主体 GPL-2.0，具体文件含各自版权声明）：含 `package/base-files/files/etc/preinit`、`lib/preinit/80_mount_root` 等归档文件（完整清单见 [上游原文/README.md](../上游原文/README.md) 与 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)）；OpenWrt 官方文档（UCI、procd init scripts、opkg 包管理，<https://openwrt.org/docs/guide-user/base-system/uci> 与 <https://openwrt.org/docs/techref/initscripts>、<https://openwrt.org/docs/guide-user/additional-software/opkg>，OpenWrt 文档多按 CC BY-SA 2.0 或页面标注许可，按页面说明引用）。
- Buildroot `2025.02` 源码（本地归档于 `上游原文/Buildroot/`，如 `fs/squashfs/squashfs.mk`、`package/skeleton-init-sysv/skeleton/etc/fstab`；上游项目 <https://gitlab.com/buildroot.org/buildroot/>，Buildroot 主体 GPL-2.0+ 且各软件包/文档另有许可，见上游 `COPYING`）；Buildroot 官方手册（root filesystem overlays、squashfs 配置与包元数据，<https://buildroot.org/downloads/manual/manual.html>）。
- 工具手册：BusyBox 官方文档（`mountinfo` 依赖内核接口，BusyBox `ash`/`ls`/`md5sum` 参数按目标版本 <https://busybox.net/downloads/BusyBox.html>）；Linux 内核 `proc_pid_mountinfo` man 手册（<https://www.man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html>，man-pages 项目许可）；OpenSSH 手册 `ssh(1)`（<https://man.openbsd.org/ssh.1>，OpenSSH 许可）。
- 库内材料：[R-DEEP-003 嵌入式 Linux 正文](../嵌入式Linux配置与根文件系统.md)、[文件系统解包](../命令卡/固件命令卡/文件系统解包.md)、[固件成分清单](../../../固件检查卡/成分清单.md)；`OpenWrt管理面与更新校验` 专题位于 `知识库/网络流量/IoT与OT安全/路由器与网关/OpenWrt管理面与更新校验/`（目录存在时见其 README，本卡不复制正文）。
- 版本与取得时间：2026-12-24；对应 OpenWrt `v24.10.0` 与 Buildroot `2025.02` 源码静态核对，命令未在真实路由器或 QEMU 固件实例本机执行（未实测 `ssh` 采集与 opkg 循环）。
- 许可：本卡自写正文、脚本与规则草案采用 MIT；OpenWrt/Buildroot/工具文档等第三方材料沿用各自原许可，上游源码独立归档。适用条件：仅限自有或书面授权设备在隔离或受控只读窗口执行核查，严禁在生产批量执行未经小批灰度的脚本。
- 证据状态：文档核对
