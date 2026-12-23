# macOS Keychain 与凭据条目检查（R-MAC-03）

- 服务：macOS Keychain 钥匙串与本地凭据元数据 ｜ 端口：本地 Keychain 服务，无网络端口 ｜ 动作：列出钥匙串、查看默认钥匙串与策略、检索通用密码与互联网密码条目、查看证书与钥匙串信息 ｜ 工具：security ｜ 适用系统与版本：macOS 12–15 自带 security 命令行工具 ｜ 前提：已登录的授权 macOS 用户会话；钥匙串已解锁，部分条目会触发用户授权提示；仅查询自有或书面授权的测试账户与测试条目 ｜ 占位符：`<SERVICE_NAME>`、`<ACCOUNT>`、`<KEYCHAIN_FILE>`、`<CERT_COMMON_NAME>` ｜ 证据状态：文档核对

## 钥匙串列表与策略

`security list-keychains`
条件：macOS 终端会话；只读列出当前搜索列表中的钥匙串。
作用：确认用户搜索列表中包含的钥匙串文件与顺序，为后续定位登录钥匙串或自定义钥匙串做准备。

`security default-keychain`
条件：macOS 终端会话；只读查看默认钥匙串。
作用：确认默认钥匙串路径，判断应用和命令行工具默认写入或查询的位置。

`security list-keychains -d user`
条件：macOS 终端会话；只读查看用户域钥匙串。
作用：限定用户域查看钥匙串列表，区分系统域与用户域配置。

## 条目与证书检索

`security find-generic-password -s <SERVICE_NAME> -a <ACCOUNT>`
条件：`<SERVICE_NAME>` 与 `<ACCOUNT>` 为授权测试条目的服务名和账户名；只查元数据，不添加 `-w` 或 `-g` 以免在终端输出明文密码。
作用：检索通用密码条目的属性、创建修改时间与访问控制信息，核对应用是否存储了预期之外的服务凭据。

`security find-internet-password -s <SERVICE_NAME> -a <ACCOUNT>`
条件：`<SERVICE_NAME>` 与 `<ACCOUNT>` 为互联网密码条目的服务器名和账户名；只查元数据，不打印明文密码。
作用：查看互联网密码条目的属性、协议、端口和访问控制，用于定位测试账户的网页或服务认证记录。

`security find-certificate -a -c <CERT_COMMON_NAME> -Z <KEYCHAIN_FILE>`
条件：`<CERT_COMMON_NAME>` 为测试证书的通用名，`<KEYCHAIN_FILE>` 为授权钥匙串路径；只读查看。
作用：列出匹配的证书及其 SHA-256 指纹，核对受信任证书或测试证书是否被安装意外证书。

`security dump-keychain <KEYCHAIN_FILE>`
条件：`<KEYCHAIN_FILE>` 为授权检查的钥匙串文件；可能需要用户解锁或点击允许；不要在生产主机导出明文秘密。
作用：查看钥匙串条目属性、类、标签和访问控制；用于盘点条目类型与异常项，而非提取凭据。

`security show-keychain-info <KEYCHAIN_FILE>`
条件：`<KEYCHAIN_FILE>` 为授权检查的钥匙串文件；只读查看设置。
作用：查看钥匙串锁定状态与超时等策略，评估离开终端后凭据的可用性。

`security delete-generic-password -s <SERVICE_NAME> -a <ACCOUNT>`
条件：仅在隔离测试设备上执行，且 `<SERVICE_NAME>` 与 `<ACCOUNT>` 确认指向本次测试创建的条目；删除前记录原条目元数据，不要删除系统、用户或业务凭据。
作用：清理测试过程中写入的通用密码条目，恢复测试前钥匙串状态并核对删除结果。

## 预期输出与失败分支

正常输出：`security list-keychains` 列出多个引号包围的钥匙串路径；`security default-keychain` 返回默认钥匙串路径；`find-generic-password` 与 `find-internet-password` 输出 `keychain:`、`version:`、`class:`、`attributes:`、`service:`、`account:`、`access:` 等属性；`find-certificate` 输出证书名称、哈希和条目信息；`show-keychain-info` 显示锁定超时或锁定状态。

失败分支：条目不存在时返回 `security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain.`；钥匙串被锁或在无图形会话中返回 `User interaction is not allowed.`；访问条目时用户拒绝授权或取消弹窗会返回授权失败；`dump-keychain` 可能需要不断确认访问，不能用于无提示批量导出；iCloud 钥匙串与平台密钥链条目通常不由本地 `security` 命令行直接暴露，可能需要 iCloud 认证与设备解锁，无法通过本卡视为已获取。不要在排查中执行会输出明文密码的 `-w` 或 `-g` 选项，也不要把输出中的账户、服务或令牌写入仓库。

## 对应检测观测

主机可观测到 `security` 命令执行、`securityd` 钥匙串访问、用户授权弹窗与拒绝记录；macOS 统一日志可关注 `securityd`、`authd` 与钥匙串相关事件。大量枚举、频繁访问不同服务或短时间内多次授权失败可作为异常行为线索。Keychain 中的服务名、账户名和证书标识属于敏感资产信息，报告应脱敏；测试后应仅删除本机测试创建的条目并核对清理结果。

## 来源与许可

Apple 官方 `security(1)` man page 与 Keychain 服务文档；命令选项依据 macOS 系统工具公开资料核对。本机未运行 macOS，证据状态为文档核对；Apple、macOS、Keychain 为 Apple Inc. 的商标。仅用于自有或授权设备的凭据存储盘点和授权功能测试。

相关入口：[macOS 命令卡](./README.md)、[macOS 目录说明](../../README.md)、[TCC 隐私授权](./TCC.md)、[macOS 持久化](../../../../检测响应/持久化与启动链/macOS持久化/README.md)、[RED-HANDOFF](../../../../../RED-HANDOFF.md)、[数据契约](../../../../../项目文档/数据契约.md)。
