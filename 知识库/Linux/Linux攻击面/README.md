# Linux攻击面

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [Linux进程与权限传递](Linux进程与权限传递/README.md)：UID、GID、capability、sudo、polkit及服务管理器如何传递权限；配置继承与环境变量怎样影响行为？
- [内核利用与缓解](内核利用与缓解/README.md)：SMEP/SMAP、KASLR、KPTI、CFI、stack protector、slab 随机化、ret2dir、modprobe_path、userfaultfd、io_uring、nftables、netfilter 与内核漏洞。
- [命名空间、cgroup 与隔离](命名空间与cgroup隔离/README.md)：user/mount/pid/network 命名空间、cgroup v1/v2、rootless、seccomp、LSM、capability、设备节点、proc/sysfs 暴露面。
- [systemd、服务与定时任务](systemd与服务/README.md)：unit 文件、drop-in、timer、socket activation、generator、tmpfiles、sysusers、path、service 类型、环境变量与日志。
- [PAM、认证与授权](PAM与认证授权/README.md)：PAM 配置、模块、su/sudo、polkit、D-Bus 服务、SSH 认证、authorized_keys、SSH 代理、证书、Kerberos、LDAP/SSSD。
- [包管理与软件安装](包管理与供应链/README.md)：apt/dpkg、rpm/dnf、pacman、snap/flatpak、AppImage、仓库签名、安装后脚本、供应商仓库、自动更新、包缓存与日志。
- [Linux 网络与防火墙](Linux网络与防火墙/README.md)：netfilter/nftables、iptables、eBPF/XDP、tc、网络命名空间、veth、桥接、路由、DNS、DHCP、容器网络与日志。
- [引导、固件与 initramfs](引导与initramfs/README.md)：GRUB、systemd-boot、Secure Boot、initramfs、内核命令行、模块加载、TPM、测量启动、恢复与救援。
- [桌面与显示服务](桌面与显示服务/README.md)：X11、Wayland、Xauthority、D-Bus session、剪贴板、输入法、桌面环境、自动启动、屏幕锁定与本地 IPC。
- [容器运行时与内核接口](容器运行时与内核接口/README.md)：runc、containerd、CRI-O、Podman、namespace、cgroup、seccomp、AppArmor/SELinux、挂载、设备、/proc 与 /sys。

<!-- red-candidate-topics:end -->

<!-- kb-navigation:start -->

- [主机枚举/](主机枚举/README.md)
- [内核漏洞专题/](内核漏洞专题/README.md)
- [命令卡/](命令卡/README.md)

<!-- kb-navigation:end -->
