# 只读视图与受管状态目录

```ini
[Service]
# 预先存在的专用用户；避免服务以 root 依赖 DAC 特权。
User=demo
# 在服务的挂载视图里把大部分文件系统设为只读；API 文件系统另有控制，不能据此声称 /proc /sys /dev 全部只读。
ProtectSystem=strict
# 由 systemd 创建 /var/lib/demo 并分配给服务；此受管路径自动从 ProtectSystem 的只读限制中排除。
StateDirectory=demo
# 八进制 0750：owner 可读写遍历，group 可读遍历，other 无权限；应用仍可自行改其文件权限。
StateDirectoryMode=0750
# 隐藏 /home、/root、/run/user；应用配置与证书须移到其可访问的位置。
ProtectHome=yes
# /tmp 与 /var/tmp 使用服务私有视图；通过这些路径与别的服务交换文件会失效。
PrivateTmp=yes
NoNewPrivileges=yes
```

应用必须自行把持久状态写到 /var/lib/demo，这些设置不会自动重定向写入路径。StateDirectory 中的数据在服务停止后仍会保留；首次激活前还要检查已有目录，因为 systemd 可能调整其所有权。

只读文件系统视图不能阻止服务通过可访问的 AF_UNIX 套接字请求其他进程写盘，IPC 权限仍需单独检查。示例没有设置 PrivateNetwork，联网功能保留。回退时只撤销本次 drop-in，不删除状态数据。

来源：[systemd.exec — ProtectSystem=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#ProtectSystem=)、[RuntimeDirectory=/StateDirectory=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#RuntimeDirectory=)、[ProtectHome=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#ProtectHome=)、[PrivateTmp=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#PrivateTmp=)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

适用于 systemd >=235、可用的 Linux 挂载命名空间，以及 Ubuntu 24.04 / Debian 12 的系统服务管理器。配置前须有专用 demo 用户、已有服务和该服务的可写路径清单。

配置生效后会限制文件写入和家目录访问，并创建或调整 /var/lib/demo。预期服务的大部分文件系统视图只读，/var/lib/demo 和私有临时目录可写；仍须做应用回归验证。本次未应用配置或实测。

## 本地参考原文

- [systemd服务执行环境：全文](../../参考资料/引用原文/systemd服务执行环境/原文正文.md)
