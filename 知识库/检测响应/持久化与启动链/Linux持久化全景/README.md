# Linux 持久化全景：systemd、cron、PAM、SSH、内核模块与启动链

本专题把 Linux 上常被笼统叫作“开机自启”或“后门留驻”的机制按“配置从哪里进入、由谁在什么时机读取、以什么身份执行、留下什么痕迹”分开梳理：systemd 单元（service/timer/socket/path）、生成器与环境生成器、XDG autostart、`modules-load.d` 与 udev 规则、`modprobe.d`/`depmod.d`、PAM 配置与 `pam_exec`、OpenSSH 的授权面（`authorized_keys` 选项、`AuthorizedKeysCommand`、`ForceCommand`、`~/.ssh/rc`），以及本专题未归档手册原文、只在正文标注为规范常识的 cron/anacron/at、init 与 rc.local、`/etc/profile.d` 与用户 shell rc、`/etc/ld.so.preload`。

内容以静态阅读 4 个开源项目的公开手册原文（systemd、kmod、linux-pam、openssh）为主，未在 Linux 主机上编译源码、启用单元、安装定时任务、加载内核模块或修改 PAM/SSH 配置。中文拆解与注释为本库补写，原件在 [`上游原文/`](上游原文/README.md)。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（约 8,600 汉字）：时间轴总览；systemd unit 加载路径与 `[Install]`、service/timer/socket/path、exec 执行面、生成器与 XDG autostart、modules-load/udev、modprobe.d/depmod.d；cron/anacron、init/rc.local、shell rc、PAM、SSH、`ld.so.preload`、内核模块；失败条件表、日志可见性表、版本边界与“引用原文件与行号对照表” |
| [拆解注释/01-systemd-unit加载路径与Install段.md](拆解注释/01-systemd-unit加载路径与Install段.md) | `systemd.unit.xml` 172–200、364–380、395–436、456–480、2394–2464 逐段注释：`Alias=`、`.wants/` 目录、`SYSTEMD_UNIT_PATH`、系统/用户加载路径表、`[Install]` 的 `WantedBy=`/`RequiredBy=`/`Also=` |
| [拆解注释/02-systemd-service-timer与exec执行面.md](拆解注释/02-systemd-service-timer与exec执行面.md) | `systemd.service.xml`（`Type=`、`ExecStart*=`、`Restart=`）、`systemd.timer.xml`（`OnCalendar=`、`AccuracySec=`、`Persistent=`、`Unit=`）、`systemd.exec.xml`（`User=`、`NoNewPrivileges=`、`ProtectSystem=`、`EnvironmentFile=`、`SyslogIdentifier=`）、`systemd.socket.xml`、`systemd.path.xml` 关键段落 |
| [拆解注释/03-generators环境生成器与XDG自启动.md](拆解注释/03-generators环境生成器与XDG自启动.md) | `systemd.generator.xml`、`systemd.environment-generator.xml`、`systemd-xdg-autostart-generator.xml`、`modules-load.d.xml`、`udev.xml` 的外部命令执行点、`kmod/man/modprobe.d.5.scd` 与 `depmod.d.5.scd` |
| [拆解注释/04-PAM配置路径与pam_exec-SSH授权面.md](拆解注释/04-PAM配置路径与pam_exec-SSH授权面.md) | `pam.conf.5.xml` 的配置目录与覆盖关系、`pam_exec.8.xml` 的选项/环境/返回码、`sshd_config.5` 与 `sshd.8` 的 `AuthorizedKeysCommand`、`AuthorizedKeysFile`、`Include`/`Match`、`ForceCommand`、`PermitUserRC`、`authorized_keys` 行内选项、`TrustedUserCAKeys` |
| [拆解注释/05-kmod-modprobe.d配置目录与钩子.md](拆解注释/05-kmod-modprobe.d配置目录与钩子.md) | `modprobe.d.5.scd` 全文分段注释：五个配置目录与同名覆盖/字典序合并、`alias`、`blacklist` 的误解、`install`/`remove` 任意命令钩子、`mask`、`options`、`softdep`/`weakdep`，以及清点清单与未归档缺口 |
| [检测映射.md](检测映射.md) | 观测面选择（auditd、journal、syslog/auth.log、文件完整性、eBPF 等）与逐机制映射表；Sigma/Suricata/auditd/YARA 规则方向；盲区清单；隔离验证设计（仅设计，未执行） |
| [上游原文/README.md](上游原文/README.md) | 4 个仓库的地址、固定提交、许可依据、选取与排除范围、文件清单（行数/字节） |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 23 个归档文件的 SHA-256 清单（`<sha256>  ./<相对路径>`），可在 `上游原文/` 下 `sha256sum -c` 或用 Python `hashlib` 复验 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1 节的时间轴表，建立“开机 → PID 1 → 生成器 → 单元加载 → 登录 → 会话”各机制的大致落点；
2. 读主文第 2 节与 [拆解注释/01](拆解注释/01-systemd-unit加载路径与Install段.md)、[拆解注释/02](拆解注释/02-systemd-service-timer与exec执行面.md)，把“文件放在哪 → 谁先读 → 怎么被拉起 → 以谁身份跑”串起来；生成器、XDG autostart 与模块加载对照 [拆解注释/03](拆解注释/03-generators环境生成器与XDG自启动.md)；
3. 读主文第 3–5 节（cron/anacron、init/rc.local、shell rc）与 [拆解注释/05](拆解注释/05-kmod-modprobe.d配置目录与钩子.md)（内核模块用户态钩子），注意这些节里哪些有归档原文、哪些只标为规范常识；
4. 读主文第 6–8 节与 [拆解注释/04](拆解注释/04-PAM配置路径与pam_exec-SSH授权面.md)（PAM 与 SSH 授权面）；
5. 最后读 [检测映射.md](检测映射.md)，按“来源报告 / 预期推理 / 本机实测（空）”三档判断每条线索的证据强度；需要复核原文查 [上游原文](上游原文/README.md)，来源与许可查 [来源说明](../../../参考资料/来源说明/红队与对抗/Linux持久化全景.md)。

## 证据状态

- **静态阅读手册原文**：systemd 14 份手册 XML、kmod 2 份 `.scd`、linux-pam 2 份 XML、openssh 2 份手册均已保存到库内并生成 SHA-256（23 个文件全部与固定提交一致，见 [上游原文/README.md](上游原文/README.md)）；行号引用按固定提交的文件行号。
- **未在主机上运行**：没有执行 `systemctl`、`modprobe`、`pam_exec`、`sshd -T`、auditd、eBPF 或任何 Atomic 用例，也没有采集任何主机日志。
- **规范常识与归档原文分开**：cron、anacron、at、init/rc.local、`/etc/profile.d` 与 shell rc、`/etc/ld.so.preload`、XDG autostart 规范本身等在本目录没有归档手册原文，正文与检测映射中标为“规范常识”或“预期推理”；其余结论尽量给出原文件路径与行号。
- **版本边界**：4 个仓库为 2026-12 中下旬的 `HEAD` 快照（见 [上游原文/README.md](上游原文/README.md) 各仓库说明），不同发行版打包的系统版本可能更旧，行号与选项集合也可能不同；未归档的机制不因本专题缺原文而不存在。
- **linux-pam 早期提交号不可考**：早期记录的 `984b064f…` 无法在 GitHub 获取，现行归档以 `5179235cc97652c68022931125382cad82d4e41e` 核验，详见 [上游原文/README.md](上游原文/README.md) 第 3 节。

## 来源与许可摘要

- 归档并复制原文：**systemd**（[LICENSE.LGPL2.1](上游原文/systemd/LICENSE.LGPL2.1) LGPL-2.1、[LICENSE.GPL2](上游原文/systemd/LICENSE.GPL2) GPL-2.0）、**kmod**（[COPYING](上游原文/kmod/COPYING) LGPL-2.1）、**linux-pam**（[COPYING](上游原文/linux-pam/COPYING)、[Copyright](上游原文/linux-pam/Copyright)，BSD 风格）、**openssh-portable**（[LICENCE](上游原文/openssh/LICENCE)，BSD 风格）。
- 仅登记规范名称、不复制原文：cron/anacron/at、init/rc.local、`/etc/profile.d` 与用户 shell rc、`/etc/ld.so.preload`、XDG autostart 规范——只在正文与 [来源说明](../../../参考资料/来源说明/红队与对抗/Linux持久化全景.md) 中登记，未归档上游正文。
- 取得日期均为 2026-12-21；固定提交、许可依据、选取与排除范围见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 上游原文与中文拆解分开：`上游原文/` 只放原件（含 LICENSE），中文注释与拆解均在本专题其余文件中。

## 使用边界

- 本专题用于防御侧机制理解与观测设计，不提供可直接运行的持久化命令或脚本；拆解注释只引用手册原文行号并附中文说明。
- 检测映射中的规则方向、auditd 示例与验证设计均未在主机上验证，落地前需按目标发行版与版本核对字段、路径与工具行为。
- 涉及权限的文件（`/etc/pam.d`、`/etc/ssh`、`/etc/systemd/system`、`/etc/modprobe.d` 等）的修改属管理员范畴；本专题未改动任何系统配置。

## 相邻目录

- 上级：[持久化与启动链](../README.md)
- 同层：[macOS 持久化](../macOS持久化/README.md)、[Linux cron 与 systemd 服务（Atomic 用例对照）](../Linux-cron与systemd服务-T1053.003-T1543.002.md)、[Windows 启动链全景目录](../Windows启动链全景/)
- 本库相关：[终端检测机制深挖](../../终端检测机制深挖/README.md)、[用户态钩子与解除](../../终端检测机制深挖/用户态钩子与解除/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[osquery 主机查询](../../../检测响应/osquery主机查询/README.md)、[主机观测](../../../检测响应/主机观测/README.md)、[运行时检测](../../../检测响应/运行时检测/README.md)、[审计日志](../../../检测响应/审计日志/README.md)、[威胁狩猎](../../../检测响应/威胁狩猎/README.md)、[Wazuh 检测工程](../../../检测响应/Wazuh检测工程/README.md)、[Linux 审计日志](../../../Linux/审计日志/README.md)、[Linux 审计规则与说明（Neo23x0）](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)、[systemd 服务](../../../Linux/systemd服务/README.md)
- 来源说明：[Linux持久化全景](../../../参考资料/来源说明/红队与对抗/Linux持久化全景.md)

## 出处

- systemd 手册：<https://github.com/systemd/systemd>，提交 `d478e6a6fdb87a18ae4c4a0587a31e5d863e2417`，LGPL-2.1-or-later（部分 GPL-2.0-or-later），取得日期 2026-12-21。
- kmod 手册：<https://github.com/kmod-project/kmod>，提交 `dfdaf669bf2c432527911341db17dac68c9c2dca`，LGPL-2.1，取得日期 2026-12-21。
- Linux-PAM 手册：<https://github.com/linux-pam/linux-pam>，提交 `5179235cc97652c68022931125382cad82d4e41e`，Linux-PAM 许可（BSD 风格），取得日期 2026-12-21。
- OpenSSH 手册：<https://github.com/openssh/openssh-portable>，提交 `158f72ee64318c506e71bd262144bd3b2c2c6e46`，OpenSSH 许可（BSD 风格），取得日期 2026-12-21。
- 全部原件的逐文件 SHA-256 与行字节数见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与 [上游原文/README.md](上游原文/README.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
