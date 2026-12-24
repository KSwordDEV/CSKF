# 上游原文说明

本目录只保存专题相关公开上游文件的原件与随附许可，不含中文注释或改写。共 4 个仓库、23 个文件（不含本说明和 `SHA256SUMS.txt`），合计 1,099,545 字节。固定提交与核验日期如下。**这些文件仅被静态阅读，没有编译、安装、加载内核模块、修改 PAM 配置或运行任何命令。**

## 1. systemd（systemd/systemd）

- 仓库：<https://github.com/systemd/systemd>
- 固定提交：`d478e6a6fdb87a18ae4c4a0587a31e5d863e2417`（取得时该仓库 `git ls-remote` 的 `HEAD` 指向此提交）
- 许可：systemd 项目整体为 LGPL-2.1-or-later（部分文件 GPL-2.0-or-later），本目录保留 [LICENSE.LGPL2.1](systemd/LICENSE.LGPL2.1)（GNU LGPL 2.1）与 [LICENSE.GPL2](systemd/LICENSE.GPL2)（GNU GPL 2）两份原文。
- 选取范围：`man/` 下 14 份手册 XML：`systemd.unit.xml`（加载路径、依赖、`[Install]`）、`systemd.service.xml`（`Type=`、`ExecStart*=`、`Restart=`）、`systemd.timer.xml`（`OnCalendar=`、`Persistent=`）、`systemd.socket.xml`、`systemd.path.xml`、`systemd.exec.xml`（`User=`、`EnvironmentFile=`、`SyslogIdentifier=` 等）、`systemd.generator.xml`、`systemd.environment-generator.xml`、`systemd-xdg-autostart-generator.xml`（XDG autostart）、`modules-load.d.xml`、`udev.xml`。
- 排除：其余手册、C 源码、测试、构建脚本、`.git`。`systemd.exec.xml` 358,304 字节，为本目录最大文件，低于 5 MB。
- 用途：核对 unit 搜索路径与优先级、生成器（generator）、服务/定时器/路径/套接字单元的执行与触发语义、`EnvironmentFile=` 解析规则、XDG autostart 的转换条件、`modules-load.d` 与 udev 规则的外部命令执行点。
- 说明：man XML 中引用的 `version-info.xml`、`standard-conf.xml` 等 xi:include 文件未一并保存，不影响正文阅读。

## 2. OpenSSH（openssh/openssh-portable）

- 仓库：<https://github.com/openssh/openssh-portable>
- 固定提交：`158f72ee64318c506e71bd262144bd3b2c2c6e46`（取得时 `git ls-remote` 的 `HEAD` 指向此提交）
- 许可：见 [LICENCE](openssh/LICENCE)（OpenSSH 许可声明，BSD 风格；文件开头概述“all components are under a BSD licence, or a licence more free than that”）。
- 选取范围：`sshd_config.5`（`AuthorizedKeysCommand`、`AuthorizedKeysFile`、`ForceCommand`、`Include`、`Match`、`PermitRootLogin`、`TrustedUserCAKeys` 等）、`sshd.8`（`AUTHORIZED_KEYS FILE FORMAT` 中的 `command=`、`environment=`、`from=`、`restrict`、`no-user-rc` 等选项，以及 `~/.ssh/rc` 的说明）、`LICENCE`。
- 排除：源码、其余手册（`ssh.1`、`sshd.8` 之外的客户端手册）、回归测试、`.git`。
- 用途：核对 `authorized_keys` 每键选项、`AuthorizedKeysCommand` 的属主/权限前提与 `AuthorizedKeysCommandUser` 缺省拒绝启动、`ForceCommand` 对 `~/.ssh/rc` 的覆盖关系、`Include`/`Match` 的条件式配置纳入方式。

## 3. Linux-PAM（linux-pam/linux-pam）

- 仓库：<https://github.com/linux-pam/linux-pam>
- 固定提交：`5179235cc97652c68022931125382cad82d4e41e`（提交时间 2026-12-09 09:39:44 +0100，信息 `pam_timestamp: make the path more unambiguous`；取得时 `git ls-remote` 的 `HEAD` 指向此提交）
- 核验备注：本专题早期记录的提交 `984b064fe2a23733733262f88d2e1b2a1a501662` 在 GitHub 上无法获取（`raw.githubusercontent.com` 返回 404，`git cat-file` 报 `upload-pack: not our ref`），**该提交号视为未记录、不可考，不作为核验依据**；本目录 4 个文件已与 `5179235cc...` 逐一比对为一致。
- 许可：见 [COPYING](linux-pam/COPYING) 与 [Copyright](linux-pam/Copyright)（两份同为 Linux-PAM 许可声明文本，BSD 风格）。
- 选取范围：`doc/man/pam.conf.5.xml`（`/etc/pam.d`、`/usr/lib/pam.d`、`%vendordir%/pam.d` 路径优先级）、`modules/pam_exec/pam_exec.8.xml`（`pam_exec.so` 选项、环境变量、返回码）。
- 排除：其余模块、源码、测试、翻译、`.git`。
- 用途：核对 PAM 配置目录的覆盖关系与 `pam_exec.so` 在 account/auth/password/session 四类模块中执行外部命令的参数与身份语义。

## 4. kmod（kmod-project/kmod）

- 仓库：<https://github.com/kmod-project/kmod>
- 固定提交：`dfdaf669bf2c432527911341db17dac68c9c2dca`（提交时间 2026-12-17 09:29:01 -06:00，信息 `shared: drop alias_normalize() in favor of underscores()`）
- 许可：见 [COPYING](kmod/COPYING)（GNU LGPL 2.1）。
- 选取范围：`man/modprobe.d.5.scd`（`alias`、`blacklist`、`install`、`remove`、`mask`、`options`）、`man/depmod.d.5.scd`（`search`、`override`、`external`、`exclude`）。
- 排除：其余手册、libkmod 与工具源码、测试、`.git`。
- 用途：核对 `modprobe.d` 中 `install`/`blacklist`/`mask` 的语义差异与 `depmod.d` 的模块搜索优先顺序。

## 文件清单（行数、字节）

| 文件 | 行数 | 字节 |
| --- | ---: | ---: |
| kmod/COPYING | 513 | 26,431 |
| kmod/man/depmod.d.5.scd | 98 | 3,806 |
| kmod/man/modprobe.d.5.scd | 182 | 8,306 |
| linux-pam/COPYING | 40 | 2,045 |
| linux-pam/Copyright | 40 | 2,045 |
| linux-pam/doc/man/pam.conf.5.xml | 86 | 2,932 |
| linux-pam/modules/pam_exec/pam_exec.8.xml | 317 | 8,991 |
| openssh/LICENCE | 412 | 21,140 |
| openssh/sshd.8 | 1,085 | 33,877 |
| openssh/sshd_config.5 | 2,432 | 71,306 |
| systemd/LICENSE.GPL2 | 339 | 17,977 |
| systemd/LICENSE.LGPL2.1 | 511 | 26,518 |
| systemd/man/modules-load.d.xml | 79 | 3,026 |
| systemd/man/systemd-xdg-autostart-generator.xml | 106 | 4,639 |
| systemd/man/systemd.environment-generator.xml | 135 | 6,100 |
| systemd/man/systemd.exec.xml | 5,495 | 358,304 |
| systemd/man/systemd.generator.xml | 417 | 23,345 |
| systemd/man/systemd.path.xml | 236 | 12,078 |
| systemd/man/systemd.service.xml | 2,016 | 123,896 |
| systemd/man/systemd.socket.xml | 1,085 | 62,520 |
| systemd/man/systemd.timer.xml | 465 | 27,394 |
| systemd/man/systemd.unit.xml | 2,899 | 168,091 |
| systemd/man/udev.xml | 1,803 | 84,778 |

## 校验方式

在上游原文目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

或在 Windows 下用 Python `hashlib` 对照 [SHA256SUMS.txt](SHA256SUMS.txt)（本专题归档时已用 Python 生成并复验，23 条全部一致）。

清单列出 23 个归档文件及其相对路径，格式为 `sha256  空格 空格 ./相对路径`；不包含 `README.md`、`SHA256SUMS.txt` 自身。取得日期统一为 2026-12-21。

## 未归档但登记的来源

Linux 手册页中提到的 run-parts、cron/anacron、`/etc/rc.local`、`/etc/profile.d`、`~/.config/autostart`、`/etc/ld.so.preload` 等机制不来自本目录的 4 个上游仓库：它们只在专题正文和 [Linux持久化全景 来源说明](../../../../参考资料/来源说明/红队与对抗/Linux持久化全景.md) 中登记规范名称与要点，未复制任何上游正文。

<!-- kb-navigation:start -->

- [linux-pam/](linux-pam/)
- [systemd/](systemd/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
