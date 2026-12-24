# 上游原文说明：OpenWrt 24.10 管理面与更新校验

本目录为 R-DEEP-013「路由器与网关 / OpenWrt 管理面与更新校验」的静态归档，保存 OpenWrt 24.10 分支中的 sysupgrade、镜像校验、rpcd 默认配置、opkg 签名相关文件与镜像签名脚本，以及 LuCI 24.10 分支的会话鉴权与 ACL 定义。全部内容仅做静态阅读与 SHA-256 校验；未构建或启动 OpenWrt、rpcd、LuCI、opkg/usign，未刷写设备，未执行任何 sysupgrade、UCI 或 ubus 调用。

取得日期：2026-12-24。证据状态：`静态摘录`。

## 上游项目与固定版本

### OpenWrt

- 仓库：<https://github.com/openwrt/openwrt>
- 分支与提交：`openwrt-24.10`，提交 `7591ac628475a6e0cd37601a8b6d12d335ff6818`；提交时间：`2026-12-16T12:37:13+01:00`
- 许可：`COPYING` 声明 `SPDX-License-Identifier: GPL-2.0-only`。**独立归档，不并入自写 MIT 内容**。
- 归档文件（6 个源/配置文件 + `COPYING`）：
  - `OpenWrt/COPYING`
  - `package/base-files/files/sbin/sysupgrade`：配置备份清单构建（L152-234）、镜像校验入口（L370-383，调用 `validate_firmware_image`，`--force` 分支）、备份归档与通过 `ubus call system sysupgrade` 交给 `upgraded`（L396-425）
  - `package/base-files/files/usr/libexec/validate_firmware_image`：`fwtool_check_signature`（L42-44）、`fwtool_check_image`（L46-48）、`platform_check_image`（L56-60），输出 `valid`/`forceable`/`allow_backup` JSON 字段（L50-64）
  - `package/system/rpcd/files/rpcd.config`：rpcd 默认配置，ubus socket `/var/run/ubus/ubus.sock`、会话超时 30、默认 login `username 'root'`、`password '$p$root'`（占位符形式，非真实口令）、`read '*'`/`write '*'`
  - `package/system/opkg/files/opkg-key`：`opkg-key add|remove|verify`，用 `usign -V -P "$OPKG_KEYS"` 校验包索引签名，密钥以 `usign -F` 指纹命名存入 `/etc/opkg/keys`
  - `package/system/opkg/Makefile`：`PKG_LICENSE:=GPL-2.0`，安装 `opkg-key` 到 `/usr/sbin/`；启用 `CONFIG_SIGNATURE_CHECK` 时向 `/etc/opkg.conf` 追加 `option check_signature`（L87-88）
  - `scripts/sign_images.sh`：构建期镜像签名脚本，使用 `usign -S` 生成签名、`ucert -A` 合并证书、`fwtool -S` 写入镜像；先清理旧签名的 OTER 记录
- 说明：rpcd、ubus、uci 的完整源码由 OpenWrt 构建时从各自的 `PROJECT_GIT` 仓库拉取（本目录只归档 OpenWrt 分支内的打包配置与补丁上下文，未归档 `rpcd`/`ubus`/`uci` 独立源码树）；因此 ACL、ubus 对象与 UCI 行为的结论限定为 OpenWrt 24.10 分支内可见配置与 LuCI 调用侧证据。

### LuCI

- 仓库：<https://github.com/openwrt/luci>
- 分支与提交：`openwrt-24.10`，提交 `b8921ddb13b104fde317ae3c4bc5dd1bed2a9620`；提交时间：`2026-12-22T16:10:56+02:00`
- 许可：Apache License 2.0（根目录 `LICENSE`）。**独立归档，不并入自写 MIT 内容**。
- 归档文件（2 个源/配置文件 + `LICENSE`）：
  - `LuCI/LICENSE`
  - `modules/luci-base/ucode/dispatcher.uc`：LuCI 会话与鉴权入口；`session_setup`（L492 起）调用 `ubus.call("session", "login", ...)` 并以 `session` 的 `get`/`access` 检索会话（L462-472）；成功/失败分别写 syslog `luci: accepted login` / `luci: failed login`（L505-511）；`is_authenticated`/`check_authentication` 处理多认证方式（L515-541）
  - `modules/luci-base/root/usr/share/rpcd/acl.d/luci-base.json`：LuCI 基础 ACL，声明 `file`、`uci` 读写范围：`uci` 读 `changes/get` 及 `system/luci`，写 `add/apply/confirm/delete/order/rename/set`；文件读写限制 `/etc/luci-uploads/*` 与基础读取

## 文件与校验

全部归档文件见 `SHA256SUMS.txt`，共 10 个文件，格式为 64 位小写 SHA-256、两个空格、相对本目录路径（UTF-8，LF 换行）。在本目录可用 PowerShell 复核：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  $actual = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower()
  "{0}  {1}" -f ($(if ($hash -eq $actual) { 'OK  ' } else { 'FAIL' })), $path
}
```

## 适用条件与缺口

- 仅用于自有或已获授权的 OpenWrt 路由器/隔离测试环境；不得对第三方网关执行口令尝试、配置修改、未授权固件刷写或签名绕过。
- `rpcd.config` 中 `password '$p$root'` 是上游默认占位的形式，不是可登录的真实口令；主文档不给出任何真实凭据。
- 未归档 `rpcd`/`ubus`/`uci` 独立仓库与 `fwtool` 源码，ACL 插件内部判定、ubus 会话实现与 `usign` 验签路径只能在后续补档后进一步核对；未执行 sysupgrade/opkg/usign 实测。
- OpenWrt 24.10 分支同时可见 `opkg` 与 `apk` 打包目录；本目录按任务“包签名校验”要求归档 `opkg` 相关文件，`apk` 签名的实际启用状态与镜像分支默认值需在写卡时核对。
