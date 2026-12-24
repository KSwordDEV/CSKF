# OpenWrt 24.10 管理面与更新校验：UCI/rpcd/ubus/LuCI/sysupgrade 配置信任链与包签名

本页对应 R-DEEP-013「路由器/网关 / OpenWrt 管理面与更新校验」，整理 OpenWrt 24.10 分支中管理面（rpcd 配置、ubus 调用、LuCI 会话与 ACL、UCI 访问）与更新校验（配置备份清单、镜像签名校验、opkg 索引签名）的配置信任链。材料来自 `openwrt/openwrt` 与 `openwrt/luci` 的 `openwrt-24.10` 分支固定提交源码/配置的静态阅读，未构建、未启动、未刷写任何设备，未运行 rpcd、ubus、uci、opkg、usign、ucert 或 sysupgrade。

占位符：`<ROUTER_IP>`、`<ADMIN_USER>`、`<ADMIN_PASS>`、`<IMAGE_FILE>`、`<PACKAGE_FEED>`。示例地址仅使用 `192.0.2.0/24` 或 `127.0.0.1`。

## 一、管理面配置信任链

### 1. rpcd 默认配置与 ubus socket

[rpcd.config](上游原文/OpenWrt/package/system/rpcd/files/rpcd.config) 是 OpenWrt 24.10 分支中的 rpcd 默认配置（安装到 `/etc/config/rpcd`）：

- `config rpcd` 指定 `option socket /var/run/ubus/ubus.sock` 与 `option timeout 30`，决定 rpcd 暴露/连接的 ubus socket 路径与会话超时；
- `config login` 默认 `option username 'root'`、`option password '$p$root'`，并授予 `read '*'` 与 `write '*'`。其中 `$p$root` 是上游的占位形式，**不是可登录的真实口令**；生产部署需通过设备密码流程修改。该默认值意味着如果设备未完成初始化口令设置，管理面登录策略与 ACL 的基线需重点核对。

### 2. LuCI 会话与 ACL

[dispatcher.uc](上游原文/LuCI/modules/luci-base/ucode/dispatcher.uc) 是 LuCI 24.10 的请求分发与会话鉴权入口：

- `session_setup`（L492-508）调用 `ubus.call("session", "login", { username, password, ... })`；若返回 `ubus_rpc_session` 字符串，再调用 `ubus.call("session", "set", ...)` 写入会话属性，并输出 syslog：成功 `luci: accepted login on /<path> for <user> from <addr>`（L505），失败 `luci: failed login ...`（L511）。该日志是管理面登录审计的主要信号，但依赖 `syslog` 配置与日志留存。
- `session_retrieve`（L462-472）通过 `session.get`/`session.access` 取回会话与 ACL 列表；`check_authentication`/`is_authenticated`（L515-541）按方法的会话凭证判断登录状态；认证失败不会进入受保护视图。
- [luci-base.json](上游原文/LuCI/modules/luci-base/root/usr/share/rpcd/acl.d/luci-base.json) 定义 LuCI 基础 ACL：`file` 读操作包括列目录，`uci` 读范围为 `changes/get` 及 `system/luci`；`write` 包含 `file` 写 `/etc/luci-uploads/*`、删除，以及 `uci` 的 `add/apply/confirm/delete/order/rename/set`。这说明 LuCI 对 UCI 的写入并非任意文件改写，而是通过 `uci` ubus/rpcd 插件完成，受 ACL 文件约束。
- OpenWrt 24.10 分支的 rpcd 打包补丁中包含 `0011-file-re-authorize-ACL-against-resolved-path-to-close.patch`（`package/system/rpcd/patches/`，本批未归档补丁文件），说明 `file` 插件曾存在 ACL 按规范路径匹配后可经符号链接绕过的问题；本页按该上游事实提示：检测文件/配置访问时应同时关注解析后的真实路径与 ACL 授权路径是否一致（补丁细节写卡时核对）。

### 3. 配置备份与 sysupgrade

[sysupgrade](上游原文/OpenWrt/package/base-files/files/sbin/sysupgrade) 是 OpenWrt 的固件升级与配置备份入口：

- 配置备份清单：`list_static_conffiles`（L161 起）读取 `/etc/sysupgrade.conf` 与 `/lib/upgrade/keep.d/*`；`list_changed_conffiles`（L152 起）对比包内 conffiles 与 `/rom`；`build_list_of_backup_config_files`（L169 起）将静态清单与已变更配置合并；`-u` 跳过与 `/rom` 相同的文件，`-o` 保留包之外的全部已变更文件，`-n` 不保存配置（L44），`-c` 保留全部 `/etc/` 变更（L76 附近 help）。这些选项决定哪些配置被写入备份 tar.gz，也决定升级后旧配置是否会回灌。
- 镜像校验：调用 `/usr/libexec/validate_firmware_image "$IMAGE"` 并通过 `json_load`（L370）读取结果；`valid` 为 0 时，若未带 `-F/--force` 则直接 `Image check failed` 退出（L374-383），带 `--force` 仅打印警告并继续（L376-377）。脚本使用 `json_add_boolean force 1` 将强制标志传给后续 `ubus call system sysupgrade`（L417-425），实际刷写交由 `upgraded`/procd。
- 配置恢复：`-f <config>` 还会检查文件 magic 是否为 `.gz`（L386-391），并设置 `SAVE_CONFIG=1`；`-T/--test` 仅校验镜像与配置 tar.gz 而不刷写（L85-86、L397 退出）。
- 只读/测试入口：`sysupgrade -T <IMAGE_FILE>` 与 `sysupgrade -b -` 分别在 help 中声明仅验证/仅列出备份；本批未执行，仅作文档核对。

### 4. 镜像签名校验

[validate_firmware_image](上游原文/OpenWrt/package/base-files/files/usr/libexec/validate_firmware_image) 依次调用：

- `fwtool_check_signature "$1"`（L42），返回非零则 `notify_firmware_invalid` 将 `VALID=0`（L44）；
- `fwtool_check_image "$1"`（L46），设备匹配失败同样置 `VALID=0`（L48）；
- 平台钩子 `platform_check_image "$1"`（L56-59），失败置 `VALID=0`；镜像损坏时 `notify_firmware_broken` 还会置 `FORCEABLE=0`（L19-22）；
- 最终输出 JSON 对象，含 `tests` 下的 `fwtool_signature`、`fwtool_device_match`，以及 `valid`、`forceable`、`allow_backup`（L50-64）。注意 `sysupgrade` 当前只读取 `valid` 决定是否拒绝（除非 `--force`），`forceable` 字段在本分支脚本中未直接用于拦截。

[sign_images.sh](上游原文/OpenWrt/scripts/sign_images.sh) 展示构建期签名链：遍历 `*-sysupgrade.bin`，用 `fwtool -i /dev/null` 判断是否支持元数据；先用 `fwtool -t -s /dev/null` 清理旧 OTER 签名（`REMOVE_OTER_SIGNATURES=1`），然后 `usign -S -m "$image" -s "$BUILD_KEY" -x "$image.sig"` 生成签名、`ucert -A -c "$image.ucert" -x "$image.sig"` 合并证书、`fwtool -S "$image.ucert" "$image"` 写入镜像。`BUILD_KEY` 默认 `key-build`，仅构建主机持有私钥。

### 5. 包索引与包签名（opkg）

- [opkg-key](上游原文/OpenWrt/package/system/opkg/files/opkg-key)：`opkg-key add <file>` 用 `usign -F -p "$key"` 计算密钥指纹并复制到 `/etc/opkg/keys/<fingerprint>`；`remove` 按指纹删除；`verify <sigfile> <list>` 用 `usign -V -P "$OPKG_KEYS" -q -x "$sigfile" -m -` 校验包索引签名，失败返回非零。
- [opkg/Makefile](上游原文/OpenWrt/package/system/opkg/Makefile)：`PKG_LICENSE:=GPL-2.0`，安装 `opkg-key` 到 `/usr/sbin/`（L91）并准备 `/etc/opkg/keys/`；当启用 `CONFIG_SIGNATURE_CHECK` 时向 `/etc/opkg.conf` 追加 `option check_signature`（L87-88）。因此是否强制验签取决于镜像构建配置，不能默认假设所有 OpenWrt 设备都开启包签名检查。
- 归档说明：本目录未归档 `opkg` 独立源码、`fwtool` 源码与 `apk` 相关文件；`opkg.conf` 基础内容未归档，包签名校验路径的运行时行为需在授权环境核对。

### 配置信任链对照表

| 入口 | 读取对象 | 写入/执行能力 | 决定因素 | 观测点 |
| --- | --- | --- | --- | --- |
| LuCI ucode | HTTP 请求、会话 sid、UCI 配置 | 提交配置、调用 ubus | `dispatcher.uc` 会话检查与 ACL | 登录 syslog、UCI 变更、请求路径 |
| rpcd session/uci/file | `/etc/config/rpcd`、ACL JSON、shadow | 会话登录、UCI 读写、受控文件操作 | rpcd 插件与 `/usr/share/rpcd/acl.d/*.json` | ACL 变更、失败登录、文件真实路径 |
| ubus | Unix socket `/var/run/ubus/ubus.sock` | 本地对象方法调用（含 `system.sysupgrade`） | rpcd 配置的 socket 与对象权限 | socket 路径变更、异常调用参数 |
| sysupgrade | 镜像、备份配置清单 | 生成备份、校验镜像、触发刷写 | `/etc/sysupgrade.conf`、`keep.d`、`validate_firmware_image` | 备份文件内容、`--force`、JSON 校验结果 |
| opkg/签名 | 包索引、`/etc/opkg/keys` | 安装/升级包（启用验签时） | `check_signature`、usign 公钥指纹 | 密钥目录变更、验签失败、异常安装 |

## 二、检测观测与核对清单

- **进程与监听**：`rpcd`（`/sbin/rpcd`）、`uhttpd`/`ucode`（LuCI 入口）、`procd`/`upgraded`（sysupgrade 后端）、`opkg`/`usign`、`ucert`、`fwtool` 的出现与子进程关系。重点关注非维护时间窗的 `usign`/`opkg`/`sysupgrade` 调用，以及 `rpcd` 监听 socket 是否被改为非默认路径。
- **配置与文件变更**：`/etc/config/rpcd`（socket、timeout、默认 login 权限）、`/usr/share/rpcd/acl.d/*.json`（特别是 `luci-base.json` 与自定义 ACL 的 `uci`/`file` 权限）、`/etc/config/uci` 与 `/etc/config/network|firewall|system`、`/etc/sysupgrade.conf`、`/lib/upgrade/keep.d/*`、`/etc/opkg/keys/`、`/etc/opkg.conf`、`/tmp/sysupgrade.img` 与备份 tar.gz。文件完整性监控需关注真实解析路径（symlink 目标），不能只看字符串路径。
- **日志与事件字段**：syslog 中 `luci: accepted login`/`luci: failed login` 的用户名、来源地址、路径与时间；`rpcd`/`ubus` 调用错误与 ACL 拒绝（若开启日志）；`sysupgrade` 的标准错误输出（`Image check failed`、`Failed to check image`、`Invalid config file`、`Image check failed but --force given`）；`validate_firmware_image` 输出的 JSON（`fwtool_signature`、`fwtool_device_match`、`valid`、`forceable`、`allow_backup`）；包管理器的签名验证失败消息；固件/镜像文件的哈希与签名状态。
- **网络信号**：管理面 Web（80/443，HTTP/HTTPS 跳转与登录 POST）、SSH、ubus 为本地 Unix socket 通常不走网络（改动 socket 暴露到网络需重点核对）；NTP 时间跳变会影响证书/签名与 `Created` 时间判断；上传镜像/包时的大文件传输与结果页。
- **误报边界**：管理员通过 LuCI 修改网络/防火墙配置、合法 `opkg update`/安装升级、正常 `sysupgrade` 备份恢复、`-n`/`-f`/`-u`/`-k` 参数、固件构建机签名行为、`rpcd` 重启与 ACL 热加载都会产生配置写入、进程与日志变化。`luci-base.json` 的 `uci` 通配符范围较宽，需结合 ACL 其他条目与调用者身份判断，不能仅凭“uci 写入”判定异常。时间同步调整可能造成 `fwtool`/`usign` 或登录失败，不应直接等同于攻击。
- **核对清单**：1）确认 `<ROUTER_IP>` 属于授权资产；2）核对 `/etc/config/rpcd` 默认 login 是否仍为占位口令形式、权限是否被扩大；3）核对 `/usr/share/rpcd/acl.d/` 新增 ACL 与 `uci`/`file` 授权范围；4）核对镜像 `valid`/`fwtool_signature`/`fwtool_device_match` 与 `allow_backup` 结果，确认 `--force` 是否被使用；5）核对 `/etc/opkg/keys` 指纹集合与 `check_signature` 是否生效；6）核对真实路径与符号链接，检查 `/etc/luci-uploads` 与 `/tmp` 残留；7）ATT&CK ID 写卡时核对（本批未逐条核对 v20.2）。

## 三、缺口与适用条件

- 未归档 `rpcd`、`ubus`、`uci` 独立源码树与 `fwtool`/`opkg` 源码，ACL 内部实现、ubus `session.login` 校验细节与 `usign` 验签实现需后续补档核对；本批只基于 OpenWrt/LuCI 分支内文件。
- OpenWrt 24.10 分支同时存在 `opkg` 与 `apk` 打包目录；本页按任务要求归档 `opkg` 相关文件，未核对 `apk` 默认启用状态与签名策略，写卡时核对。
- 未运行 `sysupgrade`、`opkg`、`usign`、`rpcd` 或 LuCI，未验证 `validate_firmware_image` JSON 实际输出与 `fwtool` 返回码；本页所有字段和流程均为静态源码/配置阅读。
- 仅限自有或已获授权的路由器/网关与隔离测试环境；不得对第三方设备执行口令尝试、配置写入、未授权固件刷写或签名绕过。

## 四、来源与许可

- 来源项目：OpenWrt（<https://github.com/openwrt/openwrt>，分支 `openwrt-24.10`，提交 `7591ac628475a6e0cd37601a8b6d12d335ff6818`，2026-12-16）；LuCI（<https://github.com/openwrt/luci>，分支 `openwrt-24.10`，提交 `b8921ddb13b104fde317ae3c4bc5dd1bed2a9620`，2026-12-22）。
- 取得时间：2026-12-24；归档文件与 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 许可：OpenWrt 为 GPL-2.0-only（[COPYING](上游原文/OpenWrt/COPYING)），**独立归档，不并入自写 MIT 内容**；LuCI 为 Apache-2.0（[LICENSE](上游原文/LuCI/LICENSE)），**独立归档，不并入自写 MIT 内容**。
- 适用条件：仅限库内静态查阅与授权隔离环境核对；不得对第三方网关/路由器实施未授权访问或刷写。
- 证据状态：`静态摘录`（从固定分支源码与配置静态阅读，未构建、未运行、未实测）。

蓝队检测交付（B-DEEP-016）：[配置变更与进程检测映射.md](配置变更与进程检测映射.md)（配置变更、进程与签名绕过检测方向）、[只读检查卡.md](只读检查卡.md)（UCI/rpcd/ACL/opkg 只读核对命令与判据）。
