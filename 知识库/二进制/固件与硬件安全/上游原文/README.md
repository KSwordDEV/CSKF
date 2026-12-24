# 上游原文归档说明：嵌入式 Linux 配置与根文件系统

本目录保存主文档 [嵌入式Linux配置与根文件系统.md](../嵌入式Linux配置与根文件系统.md) 引用与拆解的 OpenWrt 24.10、fstools、procd、UCI 与 Buildroot 2025.02 上游源码、配置、脚本与许可原件。所有上游文件按原字节复制，未翻译或加内联注释；中文拆解与代码卡位于主文档。

- 取得时间：统一为 **2026-12-24**。证据状态：`静态摘录`（静态读取上游文件与配置；未编译镜像、未烧录设备、未在 QEMU 或实体路由器运行）。
- 许可边界：本目录含 GPL-2.0-only、GPL-2.0-or-later（Buildroot 默认 GPL-2.0+）、LGPL-2.1 与 ISC 等多种许可证，**全部上游原文独立归档，不并入自写 MIT 内容**。主文档的补写说明与自写核对脚本按本库 MIT 发布。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag / 分支与 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `OpenWrt/` | openwrt/openwrt，<https://github.com/openwrt/openwrt> | tag `v24.10.0`，commit `1fad1b4965dc6f4e5f4ba7b9605987f443a4c276`（annotated tag 对象 `2a8e54eb38252d4bdf41fbd6d2844457a2653f4e`） | `COPYING` 声明 `SPDX-License-Identifier: GPL-2.0-only` 并指向 `LICENSES/GPL-2.0`；两文件均随附；各脚本头部版权行原样保留 | 6 |
| `fstools/` | openwrt/fstools，<https://github.com/openwrt/fstools> | 分支 `master` 固定 commit `b5f65a44b78bb0e7af8819d0f1ebacb2137fce3c`（浅克隆时 `HEAD`） | 仓库根无独立 LICENSE/COPYING 文件；所存 C 文件头首段声明 GNU LGPL version 2.1（`mount_root.c` 等个别保修条款段写为 "GNU General Public License"，已如实指出）；`LICENSE-LGPL-2.1` 说明见下 | 3 |
| `procd/` | openwrt/procd（官方 GitHub 镜像），<https://github.com/openwrt/procd> | 分支 `master` 固定 commit `e9c33ebee813ec41021537ec912969db541d8665`（浅克隆时 `HEAD`） | `COPYING` 汇总四种许可并附 LGPL-2.1、GPL-2.0、BSD-3-Clause 全文：多数源码为 LGPL-2.1，`rcS.c` 为 ISC（全文在 `rcS.c` 文件头）；OpenWrt 发行整体按 GPL-2.0-only 打包（`COPYING` 原文说明） | 4 |
| `uci/` | openwrt/uci，<https://github.com/openwrt/uci> | 分支 `master` 固定 commit `74f6277aabffc943d026f406df57c22595134c42`（浅克隆时 `HEAD`） | 所存文件（`libuci.c`、`file.c`、`delta.c`、`uci.h`）文件头声明 LGPL-2.1（`cli.c` 为 GPL-2.0，未选取；仓库根无独立 LICENSE/COPYING）；`LICENSE-LGPL-2.1` 说明见下 | 4 |
| `Buildroot/` | buildroot/buildroot，<https://github.com/buildroot/buildroot> | tag `2025.02`，commit `aa2d7ca53f704af901f6c33c13e4bb1591886700`（annotated tag 对象 `af45ad225ba581e2aa348646f0e3879df229881d`） | `COPYING`：除个别文件自带声明外为 GPL-2.0-or-later（附 GPL-2.0 全文），包补丁跟随被补丁软件许可 | 5 |

**关于 `LICENSE-LGPL-2.1` 的来源说明**：`uci` 与 `fstools` 上游仓库根目录均未提供独立的 LICENSE/COPYING 文件，许可依据在源文件头部注释中。本目录两个子目录下的 `LICENSE-LGPL-2.1` 是从同组织 `procd` 仓库 `COPYING` 中逐字截取的 GNU Lesser General Public License Version 2.1 全文（未改写任何字符，已用程序验证与 `procd/COPYING` 对应片段一致），并非伪称从 uci/fstools 根目录取出的文件；曾尝试从 <https://www.gnu.org/licenses/old-licenses/lgpl-2.1.txt> 在线抓取官方文本，因本机 TLS 连接 EOF 未取得，故改用库内已克隆的 procd 许可全文副本。源文件头部原始许可注释未改动，冲突或理解分歧以各文件头与上游仓库为准。

克隆方式说明：OpenWrt、Buildroot 用 `git clone --branch <tag> --depth 1 --filter=blob:none --sparse` 加 `--no-cone` 稀疏清单；uci 因 `tests/fuzz/corpus/` 下文件名含冒号（Windows NTFS 非法路径字符）导致完整 checkout 报错，其根目录 C 源文件与头文件已在报错前落盘且经 `git show HEAD:<path>` 核对与提交一致；procd、fstools 与 uci 均为完整浅克隆到 `tmp` 临时目录后挑选文件复制（不复制 `.git` 与 tests 语料）。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键函数/行 | 对应主文档小节 |
| --- | --- | --- | --- |
| `OpenWrt/package/base-files/files/etc/preinit` | `package/base-files/files/etc/preinit` | preinit 入口脚本（L5 `[ -z "$PREINIT" ] && exec /sbin/init` 防递归；L13–17 初始化 `preinit_essential`/`preinit_main`/`failsafe`/`initramfs`/`preinit_mount_root` 钩子；L19–21 source `/lib/preinit/*`；L29 执行 `preinit_main`） | 2.1 |
| `OpenWrt/package/base-files/files/lib/preinit/80_mount_root` | 同左 | `compose_rootfs_mount_options`（L23–34，解析内核 cmdline `rootfs_mount_options.` 前缀）；`do_mount_root`（L36–52，调用 `mount_root start`、运行 `preinit_mount_root` 钩子、`/sysupgrade.tgz`/`/tmp/sysupgrade.tar` 配置恢复与 `missing_lines` 补齐 `passwd`/`group`/`shadow`） | 2.1、2.4 |
| `OpenWrt/package/base-files/files/lib/preinit/40_run_failsafe_hook` | 同左 | `run_failsafe_hook`（L4–14，`pi_preinit_no_failsafe` 跳过；`FAILSAFE=true` 时锁 `/tmp/.failsafe`、运行 `failsafe` 钩子并循环等待 `/tmp/sysupgrade`） | 2.4 |
| `OpenWrt/package/base-files/files/lib/functions.sh` | `package/base-files/files/lib/functions.sh` | Shell 侧 UCI 配置读取接口 `config_load`/`config_get`/`config_set` 等（L84–194）与包 postinst 文件清单逻辑（L355–385：同时识别 `/lib/apk/packages/<pkg>.list` 与 `/usr/lib/opkg/info/<pkg>.postinst-pkg`；L374–380 执行 `/etc/uci-defaults/` 脚本后 `rm -f` 删除并 `uci commit`） | 2.3、3.2 |
| `OpenWrt/package/base-files/files/bin/config_generate` | 同左 | 首次启动按 `/etc/board.json` 生成 UCI 网络默认配置（L3–8 已存在非空 `network`/`system` 则直接退出；L13–17 `uci -q batch` 创建桥接） | 2.3 |
| `OpenWrt/package/base-files/files/etc/uci-defaults/50-root-passwd` | 同左 | 从 `/etc/board.json` 的 `credentials` 对象读取 `root_password_hash` 或 `root_password_plain`，改写 `/etc/shadow` 或调用 `passwd root`（明文示例字段名，不在本库写入真实密码） | 2.4 |
| `OpenWrt/COPYING`、`OpenWrt/LICENSES/GPL-2.0` | 同左 | OpenWrt 根许可指针文件与 GPL-2.0 全文 | 来源与许可 |
| `fstools/mount_root.c` | `mount_root.c` | `start`（L34–101：优先 extroot，未找到 `rootfs_data` 时 `MS_NOATIME\|MS_REMOUNT` 重挂 `/dev/root`；`FS_NONE`/`FS_DEADCODE` 回退 `ramoverlay` tmpfs；`FS_EXT4`/`FS_F2FS`/`FS_JFFS2`/`FS_UBIFS` 调 `mount_overlay`）、`done`（L116–144，`jffs2_switch` 或 `fs_state_set("/overlay", FS_STATE_READY)`）、`main`（L146–157，`start`/`ram`/`stop`/`done` 子命令） | 2.1 |
| `fstools/libfstools/overlay.c` | `libfstools/overlay.c` | `mount_overlay`（L440–491，挂载 overlay 分区到 `/tmp/overlay`、`FS_STATE_PENDING` 清理、移动挂载与 `fopivot("/overlay", "/rom")`，失败回退 `ramoverlay`）；`fopivot` 实际在 `mount.c`；`overlay_mount_fs`（L368–398，`MS_NOATIME`/`MS_RELATIME` 与 F2FS 压缩重试）、`switch2jffs`（L176–235） | 2.1 |
| `fstools/libfstools/mount.c` | `libfstools/mount.c` | `fopivot`（L114–161：构造 `lowerdir=/,upperdir=<rw>/upper,workdir=<rw>/work` 并以 `MS_NOATIME` 挂载 `overlay` 到 `/mnt` 后 `pivot`；注释说明 overlayfs v23+ 要求 upper 与 work 同文件系统且非同一子树）、`ramoverlay`（L167–173：挂载 tmpfs 作可写上层）、`mount_move`/`pivot`（L36–87，`pivot_root` 后迁移 `/dev`/`/tmp`/`/sys`/`/overlay`） | 2.1 |
| `procd/procd.c` | `procd.c` | `main`（L93–143：`-I` 指定 init.d 路径 `-R` 指定 rc.d 路径，`ulog_open` 日志初始化，`setsid`、`uloop_init`，PID 1 走 `procd_state_next()` 否则连 ubus，进入 `uloop_run`） | 2.2 |
| `procd/state.c` | `state.c` | `state_enter`（L128–209）：`STATE_EARLY`（日志 `- early -`，watchdog、hotplug、coldplug）、`STATE_UBUS`（`- ubus -`，启动 `/sbin/ubusd`，有 `ubus` 用户则降权否则告警 `running as root!`）、`STATE_INIT`（`- init -`，`procd_inittab_run("respawn"/"askconsole"/"askfirst"/"sysinit")` 后切 syslog）、`STATE_RUNNING`（`- init complete -`）、`STATE_SHUTDOWN`/`STATE_HALT`（`kill(-1, SIGTERM)`/`SIGKILL`）；`procd_state_next`（L211–216） | 2.2 |
| `procd/inittab.c` | `inittab.c` | `respawn`（L165–170）、`runrc`（L177–187，校验 `rcS <S\|K> <param>` 参数格式，调 `rcS()` 跑运行级脚本，空队列立即回调 `rcdone` -> `procd_state_next`） | 2.2 |
| `procd/rcS.c` | `rcS.c` | `init_d_path = "/etc/init.d"`、`rc_d_path = "/etc/rc.d"`（L36–37）；`q_initd_run`（L72–110，`fork` 后 stdin 重定向 `/dev/null`、stdout/stderr 合并进 pipe，`execlp(s->file, s->file, s->param, NULL)` 失败 `exit(1)`）；`add_initd`（L141–172，stop/shutdown 超时 15000/10000 ms）；`_rc`（L174–198，`glob` 匹配）；`rcS`（L200–207，`max_running_tasks = 1` 串行）；`rc_init`（L219–223，单服务 runqueue `max_running_tasks = 8`） | 2.2 |
| `procd/COPYING` | `COPYING` | procd 多许可组合说明与 LGPL-2.1、GPL-2.0、BSD-3-Clause 全文（亦为本目录 `uci`/`fstools` LGPL 文本的提取来源） | 来源与许可 |
| `uci/libuci.c` | `libuci.c` | `uci_alloc_context`（L48–70：`flags = UCI_FLAG_STRICT \| UCI_FLAG_SAVED_DELTA`，设置 `confdir`/`conf2dir`/`savedir` 并把 `savedir` 加入 delta 搜索路径）、`uci_errstr` 错误字符串表（L29–38） | 2.3 |
| `uci/uci.h` | `uci.h` | `UCI_CONFDIR "/etc/config"` 与 `UCI_SAVEDIR "/tmp/.uci"` 宏定义（L39–40） | 2.3 |
| `uci/file.c` | `file.c` | `uci_config_path`（L722–734，`uci_validate_package` 校验包名后拼 `<confdir>/<name>`）与 `uci_file_commit`（L736–830：写锁原配置、delta 重放合并、`mkstemp` 生成 `.<name>.uci-XXXXXX` 临时文件、`flock(LOCK_EX)`、`uci_export`、`fflush`+`fsync`、最后 `realpath`+`chmod`+`rename` 原子替换） | 2.3 |
| `uci/delta.c` | `delta.c` | `uci_delta_save`（L69–97：增量元组以 `prefix<section>.<option>='value'` 文本写出并转义单引号）、`uci_set_savedir`（L99–125）、`uci_save`（L464–497：非 `/etc/config` 内配置或无 delta 时行为差异，`savedir` 目录创建与 `<savedir>/<package>` 增量文件路径） | 2.3 |
| `Buildroot/fs/squashfs/squashfs.mk` | `fs/squashfs/squashfs.mk` | `ROOTFS_SQUASHFS_ARGS`（L9–17：`-noappend`、块大小 `-b`、默认 4K 对齐填充 `-nopad` 关闭逻辑）；压缩算法分支（L19–33：lz4/lzo/lzma/xz/zstd/不压缩，默认 gzip）；`ROOTFS_SQUASHFS_CMD`（L35–37：`mksquashfs $(TARGET_DIR) $@ $(ROOTFS_SQUASHFS_ARGS)`） | 2.1 |
| `Buildroot/fs/squashfs/Config.in` | `fs/squashfs/Config.in` | `BR2_TARGET_ROOTFS_SQUASHFS`（L1–6）与块大小默认 `128K`（L8–15、L32–33）、填充默认开（L58–63）、压缩算法默认 `BR2_TARGET_ROOTFS_SQUASHFS4_GZIP`（L65–75） | 2.1 |
| `Buildroot/fs/common.mk` | `fs/common.mk` | 根文件系统通用装配框架：权限/设备表合并（L80–90）、`fakeroot` 脚本生成与执行（L164–195）与包递归依赖（L215） | 2.1 |
| `Buildroot/package/initscripts/init.d/rcS` | `package/initscripts/init.d/rcS` | SysV init 启动循环（L7–25：遍历 `/etc/init.d/S??*`、跳过悬空符号链接、`.sh` 以 `source` 子 shell 执行，其余 `$i start` fork 执行） | 2.2 |
| `Buildroot/package/skeleton-init-sysv/skeleton/etc/fstab` | `package/skeleton-init-sysv/skeleton/etc/fstab` | 骨架 `/etc/fstab`（L1–8：其中 `/dev/root / ext2 rw,noauto` 为模板默认项，与 SquashFS 只读目标根的差异在正文说明；`/tmp`/`/run` 为 tmpfs） | 2.1 |
| `Buildroot/COPYING` | `COPYING` | Buildroot 许可说明与 GPL-2.0 全文 | 来源与许可 |

## 排除范围与校验

- 未复制 OpenWrt 内核补丁、`target/linux` 全量设备树与配置、feeds 第三方包源码、Buildroot 包源码与 patch 目录、测试二进制或下载压缩包；`fs/common.mk` 中 squashfs 生成入口由 `squashfs.mk` 完整给出，`fs/common.mk` 用于核对权限/fakeroot 装配上下文。
- 代码卡与命令中提到的包数据库路径（`/usr/lib/opkg/status`、`/usr/lib/opkg/info/*.list`、`/lib/apk/db/installed`、`/lib/apk/packages/*.list`）来自嵌入式 Linux 发行惯例及 `OpenWrt/.../functions.sh` 的兼容路径；具体目标固件启用 opkg 还是 apk 需以现场 `/etc/openwrt_release` 与数据库目录实际存在性核对。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与所有许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
