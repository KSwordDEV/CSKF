# Installing osquery on Linux

A 'universal' Linux package can be created for each package distribution system. These packages contain the osquery daemon, shell, example configuration and startup scripts. Note that the `/etc/init.d/osqueryd` script does not automatically start the daemon until a configuration file is created (see "Running osquery," below).

Each osquery tag (stable release) is published to **yum** and **apt** repositories for our supported operating systems: [https://osquery.io/downloads](https://osquery.io/downloads/).

The default packages create the following structure:

```sh
/etc/init.d/osqueryd
/etc/osquery/
/etc/sysconfig/osqueryd
/opt/osquery/bin/osqueryctl
/opt/osquery/bin/osqueryd
/usr/local/bin/osqueryi -> /opt/osquery/bin/osqueryd
/usr/local/bin/osqueryctl -> /opt/osquery/bin/osqueryctl
/usr/lib/systemd/system/osqueryd.service
/opt/osquery/share/osquery/certs/certs.pem
/opt/osquery/share/osquery/lenses/{*}.aug
/opt/osquery/share/osquery/packs/{*}.conf
/opt/osquery/share/osquery/osquery.example.conf
/var/log/osquery/
/var/osquery/
```

## Installing osquery

To install osquery, follow the instructions on the [Downloads](https://osquery.io/downloads/official) page according to your distro.

> NOTICE: Linux systems running `journald` will collect logging data originating from the kernel audit subsystem (something that osquery enables) from several sources, including audit records. To avoid performance problems on busy boxes (specially when osquery event tables are enabled), it is recommended to mask audit logs from entering the journal with the following command `systemctl mask --now systemd-journald-audit.socket`.

## Running osquery

To start a standalone osquery use: `osqueryi`. This does not need an osquery server or service. All the table implementations are included!

After exploring the rest of the documentation you should understand the basics of configuration and logging. These and most other concepts apply to `osqueryd`, the daemon, too. To start the daemon:

```sh
sudo cp /opt/osquery/share/osquery/osquery.example.conf /etc/osquery/osquery.conf
# sudo service osqueryd start
sudo systemctl start osqueryd
```

> NOTICE: The interactive shell and daemon do NOT communicate!

---

## 本库出处与阅读条件

- 上游发布者：osquery contributors；原始路径：`docs/wiki/installation/install-linux.md`。
- 固定原文：<https://raw.githubusercontent.com/osquery/osquery/50647bd7dff6b369ec25d649a8b6664122739df7/docs/wiki/installation/install-linux.md>；提交 `50647bd7dff6b369ec25d649a8b6664122739df7`；取得日期：2026-12-20。
- [逐字节原件](../../上游原文/docs/wiki/installation/install-linux.md)；SHA-256：`53039556d937645ddb7cb36ffa8f21eec54d9a6478dab2ad20232b608ef047f7`。
- 许可：Apache-2.0 OR GPL-2.0-only，本库选择 Apache-2.0；[许可依据](../../来源与许可.md)。
- 本页为链接转换稿：选集内文档与已有完整章改为库内相对链接；未收的同仓库相对链接改为固定提交地址；代码围栏保持原样。原文与本段补写分开。
- 阅读条件：辨认安装包内的服务、示例配置和查询包位置，再检查配置与服务启动的关系。 未执行其中命令、查询、编译或网络服务配置。
