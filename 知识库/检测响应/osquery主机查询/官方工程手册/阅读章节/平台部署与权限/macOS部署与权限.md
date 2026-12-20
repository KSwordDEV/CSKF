# Installing on macOS

Continuous Integration currently tests macOS builds of osquery against macOS 14 and macOS 15 for both x86_64 and arm64 architectures (see the `build_macos` section of the [hosted runners CI configuration](https://github.com/osquery/osquery/blob/50647bd7dff6b369ec25d649a8b6664122739df7/.github/workflows/hosted_runners.yml)). All core functionality of osquery should work on macOS 10.15 or newer, although some tables may read data present only on certain versions of macOS, as Apple adds new data sources or deprecates others. Versions of macOS 10.14 and older are no longer supported.

## Platform support status

osquery support can vary depending on operating system version, architecture, and available project or community testing. In general, platform support may be described using these categories:

| Status | Meaning |
| --- | --- |
| CI tested | The platform is tested by the project’s continuous integration workflows. |
| Community tested | The platform is not regularly tested in CI, but users or contributors have reported successful use. |
| May work, not officially supported | The platform may still build or run, but it is not actively tested or guaranteed. |
| Unsupported | The platform is not expected to work or is no longer supported. |

## Package Installation

If you plan to manage an enterprise osquery deployment, the easiest installation method is a macOS package installer. You will have to manage and deploy updates.

Each osquery tag (release) builds a macOS package: [osquery.io/downloads](https://osquery.io/downloads/). There are no package or library dependencies.

The default package creates the following structure:

```sh
/private/var/osquery/io.osquery.agent.plist
/private/var/osquery/osquery.example.conf
/private/var/log/osquery/
/private/var/osquery/lenses/{*}.aug
/private/var/osquery/packs/{*}.conf
/opt/osquery/lib/osquery.app
/usr/local/bin/osqueryi -> /opt/osquery/lib/osquery.app/Contents/MacOS/osqueryd
/usr/local/bin/osqueryctl -> /opt/osquery/lib/osquery.app/Contents/Resources/osqueryctl
```

**Note:** With the release of osquery 5.x, osquery is now installed as an app bundle at `/opt/osquery/lib/osquery.app`. The new location for `osqueryd` and `osqueryctl` is inside the app bundle at `/opt/osquery/lib/osquery.app/Contents/MacOS/osqueryd` and `/opt/osquery/lib/osquery.app/Contents/Resources/osqueryctl` respectively. Symlinks to `osqueryi` and `osqueryctl` are provided in `/usr/local/bin` for convenience.

This package does **not** install a LaunchDaemon to start `osqueryd`. You may use the `osqueryctl start` script to copy the sample launch daemon job plist and associated configuration into place.

### Note on upgrading from osquery 4.x to 5.x

When upgrading from older versions to newer, osquery itself does not provide a mechanism to stop the service of older version, upgrade osquery, and then restart the service.

### Post installation steps

These steps only apply if this is the first time you have ever installed and run `osqueryd` on this Mac.

After completing the package installation run the following commands. If you are using the Chef recipe to install osquery, then these steps are not necessary: the [recipe](../../../../基础与实践/osquery计划查询与查询包/原文.md#chef-macos) has this covered.

```sh
# You can use the helper script:
sudo osqueryctl start

# Or, install the example config and launch daemon yourself:
sudo cp /var/osquery/osquery.example.conf /var/osquery/osquery.conf
sudo cp /var/osquery/io.osquery.agent.plist /Library/LaunchDaemons
sudo launchctl load /Library/LaunchDaemons/io.osquery.agent.plist
```

### Removing osquery

To remove osquery from a macOS system, run the following commands:

```sh
# Unload and remove io.osquery.agent.plist launchdaemon
sudo launchctl unload /Library/LaunchDaemons/io.osquery.agent.plist
sudo rm /Library/LaunchDaemons/io.osquery.agent.plist

# Remove files/directories created by osquery installer pkg
sudo rm -rf /private/var/log/osquery
sudo rm -rf /private/var/osquery
sudo rm /usr/local/bin/osquery*
sudo rm -rf /opt/osquery

sudo pkgutil --forget io.osquery.agent
```

## Running osquery

To start a standalone osquery use: `osqueryi`. This does not need a server or service. All the table implementations are included!

After exploring the rest of the documentation you should understand the basics of configuration and logging. These and most other concepts apply to `osqueryd`, the daemon.

> NOTICE: The interactive shell and daemon do **not** communicate!

---

## 本库出处与阅读条件

- 上游发布者：osquery contributors；原始路径：`docs/wiki/installation/install-macos.md`。
- 固定原文：<https://raw.githubusercontent.com/osquery/osquery/50647bd7dff6b369ec25d649a8b6664122739df7/docs/wiki/installation/install-macos.md>；提交 `50647bd7dff6b369ec25d649a8b6664122739df7`；取得日期：2026-12-20。
- [逐字节原件](../../上游原文/docs/wiki/installation/install-macos.md)；SHA-256：`7bec1844a16e6bc1470d9d4341db1122ebe2f2e7f3295da76ab7e8eb057cdbf7`。
- 许可：Apache-2.0 OR GPL-2.0-only，本库选择 Apache-2.0；[许可依据](../../来源与许可.md)。
- 本页为链接转换稿：选集内文档与已有完整章改为库内相对链接；未收的同仓库相对链接改为固定提交地址；代码围栏保持原样。原文与本段补写分开。
- 阅读条件：核对平台支持、4.x 到 5.x 的升级差异、Full Disk Access、安装路径及启动项。 未执行其中命令、查询、编译或网络服务配置。
