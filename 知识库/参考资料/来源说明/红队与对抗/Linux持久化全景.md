# 来源说明：Linux 持久化全景（systemd、cron、PAM、SSH、内核模块与启动链）

本页登记专题 [Linux持久化全景](../../../红队与对抗/持久化与启动链/Linux持久化全景/README.md) 使用的公开来源、许可依据、选取与排除范围以及校验方式。归档取得日期统一为 **2026-12-21**。专题全程只做静态阅读，没有在 Linux 主机上编译、启用单元、安装定时任务、加载内核模块、修改 PAM/SSH 配置或运行任何命令。

## 1. 已归档来源

| 发布者/项目 | 仓库与固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- |
| systemd | <https://github.com/systemd/systemd>，提交 `d478e6a6fdb87a18ae4c4a0587a31e5d863e2417`（取得时 `git ls-remote` 的 `HEAD` 指向此提交） | LGPL-2.1-or-later，部分文件 GPL-2.0-or-later；保留 `LICENSE.LGPL2.1` 与 `LICENSE.GPL2` | `man/` 下 14 份手册 XML：`systemd.unit.xml`、`systemd.service.xml`、`systemd.timer.xml`、`systemd.socket.xml`、`systemd.path.xml`、`systemd.exec.xml`、`systemd.generator.xml`、`systemd.environment-generator.xml`、`systemd-xdg-autostart-generator.xml`、`modules-load.d.xml`、`udev.xml` 及两份许可，共 16 个文件 |
| OpenSSH（openssh-portable） | <https://github.com/openssh/openssh-portable>，提交 `158f72ee64318c506e71bd262144bd3b2c2c6e46`（取时 `HEAD` 一致） | OpenSSH 许可（BSD 风格），`LICENCE` | `sshd_config.5`、`sshd.8`、`LICENCE`，共 3 个文件 |
| Linux-PAM | <https://github.com/linux-pam/linux-pam>，提交 `5179235cc97652c68022931125382cad82d4e41e`（提交时间 2026-12-09 09:39:44 +0100，`pam_timestamp: make the path more unambiguous`） | Linux-PAM 许可（BSD 风格），`COPYING` 与 `Copyright` | `doc/man/pam.conf.5.xml`、`modules/pam_exec/pam_exec.8.xml`、`COPYING`、`Copyright`，共 4 个文件 |
| kmod | <https://github.com/kmod-project/kmod>，提交 `dfdaf669bf2c432527911341db17dac68c9c2dca`（提交时间 2026-12-17 09:29:01 -06:00） | LGPL-2.1（`COPYING`） | `man/modprobe.d.5.scd`、`man/depmod.d.5.scd`、`COPYING`，共 3 个文件 |

归档位置：`知识库/红队与对抗/持久化与启动链/Linux持久化全景/上游原文/`，逐来源的选取和排除说明见 [上游原文/README.md](../../../红队与对抗/持久化与启动链/Linux持久化全景/上游原文/README.md)。

### 选取与排除

- **选取原则**：只保留支撑机制与行号核对的最小手册文件集合，优先明确开源许可的来源；保留原文件内容，不改写上游正文。
- **systemd**：保留 man 手册 XML 与两份许可；排除 C 源码、其余手册、测试、构建脚本与 `.git`。手册中 xi:include 引用的 `version-info.xml` 等未一并保存，不影响正文。`systemd.exec.xml` 358,304 字节，为最大单文件，低于 5 MB。
- **OpenSSH**：只保留 `sshd` 服务端配置手册与服务端手册；排除客户端手册、源码与回归测试。
- **Linux-PAM**：只保留 PAM 配置文件格式手册与 `pam_exec` 模块手册；排除其余模块与源码。**提交号说明**：本专题早期记录的提交 `984b064fe2a23733733262f88d2e1b2a1a501662` 在 GitHub 上无法获取（`raw.githubusercontent.com` 返回 404，`git cat-file` 报 `upload-pack: not our ref`），视为**未记录、不可考**，不作核验依据，未编造；归档的 4 个文件已与 `5179235cc...` 逐一比对一致。
- **kmod**：只保留 `modprobe.d` 与 `depmod.d` 两份手册及许可；排除 libkmod 与工具源码。
- **未归档但登记规范名称的机制**：cron/cron.d/anacrontab/at、`/etc/init.d` 与 `/etc/rc.local`、`/etc/profile.d` 与用户 shell rc、`/etc/ld.so.preload` 与 `ld.so.conf`、XDG autostart 规范（`~/.config/autostart` 条目格式）等。这些在本目录没有对应归档原文，专题正文与 [检测映射.md](../../../红队与对抗/持久化与启动链/Linux持久化全景/检测映射.md) 中均明确标为“规范常识”或“预期推理”，不假装有原文行号；也没有复制其上游正文。

## 2. 仅登记、未复制正文的来源

| 发布者 | URL | 页面/版本信息 | 未归档理由 |
| --- | --- | --- | --- |
| MITRE ATT&CK T1543.002（Systemd Service） | <https://attack.mitre.org/techniques/T1543/002/> | 取得时在线页面；具体版本号未记录 | 页面版权归 The MITRE Corporation，未检得开放复制许可；只登记与转述 |
| MITRE ATT&CK T1053（Scheduled Task/Job，含 T1053.003 cron） | <https://attack.mitre.org/techniques/T1053/>、<https://attack.mitre.org/techniques/T1053/003/> | 同上 | 同上 |
| MITRE ATT&CK T1556（Modify Authentication Process） | <https://attack.mitre.org/techniques/T1556/> | 同上 | 同上 |
| MITRE ATT&CK T1098.004（SSH Authorized Keys） | <https://attack.mitre.org/techniques/T1098/004/> | 同上 | 同上 |
| MITRE ATT&CK T1547.006（Kernel Modules and Extensions） | <https://attack.mitre.org/techniques/T1547/006/> | 同上 | 同上 |
| MITRE ATT&CK T1574.006（Dynamic Linker Hijacking） | <https://attack.mitre.org/techniques/T1574/006/> | 同上 | 同上 |
| MITRE ATT&CK T1037.004（RC Scripts） | <https://attack.mitre.org/techniques/T1037/004/> | 同上 | 同上 |
| MITRE ATT&CK T1546.004（Unix Shell Configuration Modification） | <https://attack.mitre.org/techniques/T1546/004/> | 同上 | 同上 |
| XDG Desktop Application Autostart Specification | <https://specifications.freedesktop.org/autostart-spec/autostart-spec-latest.html> | 取得时在线页面；未固定版本 | 只登记规范名称与条约；未复制正文，专题正文中对 `.desktop` 字段只作转述且标注规范常识 |
| Linux man-pages：crontab(5)、cron(8)、anacrontab(5)、at(1)、ld.so(8)、bash(1) 等 | <https://man7.org/linux/man-pages/> | 未归档具体版本 | 未归档原文；专题仅按规范常识转述，不给行号 |

以上页面与规范仅作中文转述或名称登记，未复制正文；涉及的事实均在 [机制与源码拆解.md](../../../红队与对抗/持久化与启动链/Linux持久化全景/机制与源码拆解.md) 与 [检测映射.md](../../../红队与对抗/持久化与启动链/Linux持久化全景/检测映射.md) 中标注“规范常识”或“预期推理”。

## 3. 校验清单与核验

- 校验清单：[上游原文/SHA256SUMS.txt](../../../红队与对抗/持久化与启动链/Linux持久化全景/上游原文/SHA256SUMS.txt)，共 **23** 条，格式为 `sha256sum` 默认的“哈希 + 两空格 + `./相对路径`”。
- 核验方式：在上游原文目录执行 `sha256sum -c SHA256SUMS.txt`；本专题归档时用 Python `hashlib` 逐文件计算并复验，23 条全部一致（`bad=0`）。
- 清单覆盖保存的全部上游文件，包括 4 份许可文本；不包含 `上游原文/README.md`、`SHA256SUMS.txt` 自身。
- 归档文件合计 **1,099,545 字节**（不含 README 与清单），最大单文件 `systemd/man/systemd.exec.xml` 为 358,304 字节；没有二进制、构建产物、`.git` 或超过 5 MB 的单文件。
- 固定提交均通过对应 GitHub 仓库的 `git ls-remote` 的 `HEAD` 指向核对（kmod、openssh、systemd、linux-pam 的当前 `HEAD` 与上述提交一致）；linux-pam 归档文件另以 `5179235cc...` 复验一致。

## 4. 使用边界

- 本库保存的手册原文用于静态解释 2026-12 快照的文档语义；不同发行版打包的 systemd/OpenSSH/PAM/kmod 版本可能更早，行号、选项集合与默认值可能不同，引用前请核对目标系统版本。
- 未归档原文的机制（cron、anacron、at、init/rc.local、shell rc、`ld.so.preload`、XDG autostart 规范本身）只在专题中作为规范常识出现，不是本库核验过的原文结论；cron/anacron 的行为差异与实现细节以目标系统手册为准。
- 检测规则方向、auditd 示例与隔离验证设计均为预期推理，本机没有 Linux 实测；验证设计见 [检测映射.md](../../../红队与对抗/持久化与启动链/Linux持久化全景/检测映射.md) 第 3、4、6 节。
- 专题内容用于防御侧机制理解与观测设计，不含可直接执行的持久化命令或脚本。

取得日期：2026-12-21。
