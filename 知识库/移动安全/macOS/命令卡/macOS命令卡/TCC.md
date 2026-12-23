# macOS TCC 隐私授权数据库（R-MAC-02）

- 服务：macOS TCC 隐私授权与权限记录 ｜ 端口：本地 SQLite 文件，无网络端口 ｜ 动作：定位 TCC 数据库、查看表结构、按应用查询授权记录、核对应用标识并重置授权测试 ｜ 工具：ls、sqlite3、tccutil、codesign ｜ 适用系统与版本：macOS 12–15；TCC 数据库结构随系统版本变化，旧版可能使用不同列名 ｜ 前提：仅审计自有或书面授权设备；读取 TCC.db 需要终端等宿主进程具备完全磁盘访问权限（FDA）；系统级数据库还受 SIP 保护 ｜ 占位符：`<TCC_DB>`、`<APP_BUNDLE_ID>`、`<TCC_SERVICE>`、`<APP_PATH>` ｜ 证据状态：文档核对

## 数据库定位与只读查看

`ls -l <TCC_DB>`
条件：`<TCC_DB>` 替换为用户目录或系统级 TCC 数据库路径；终端已获完全磁盘访问权限；只读查看文件权限与时间。
作用：确认 TCC 数据库是否存在、归属与修改时间；`Operation not permitted` 或权限错误通常说明未获得 FDA 或受 SIP 保护，不代表文件不存在。

`sqlite3 <TCC_DB> ".schema access"`
条件：sqlite3 可执行且宿主进程具备读取权限；仅查看表结构，不写入数据库。
作用：确认当前 macOS 版本的 `access` 表列名；不同版本可能使用 `auth_value` 或 `allowed` 等不同字段，先看结构再查询。

`sqlite3 <TCC_DB> "SELECT service, client, auth_value, last_modified FROM access WHERE client = '<APP_BUNDLE_ID>' ORDER BY last_modified DESC;"`
条件：已通过上一命令确认列名；`<APP_BUNDLE_ID>` 为目标应用 bundle identifier；只读查询本人或授权测试应用的记录。
作用：按应用查看服务授权值与最近修改时间，辅助核对屏幕录制、辅助功能、完全磁盘访问等权限是否被异常授予。

`codesign -dv --verbose=4 <APP_PATH>`
条件：`<APP_PATH>` 为已安装的授权测试应用路径；只读签名信息。
作用：读取应用的 `Identifier`、TeamIdentifier 与签名信息，确认 TCC 记录中的 `client` 与 bundle identifier 对应。

## 授权状态修改与回滚

`tccutil reset <TCC_SERVICE> <APP_BUNDLE_ID>`
条件：仅在隔离的授权测试设备上执行；`<TCC_SERVICE>` 为数据库中或 Apple 文档定义的服务名，`<APP_BUNDLE_ID>` 为目标测试应用；会移除该应用的授权决定并触发下一次权限弹窗。
作用：清理测试应用的单个隐私服务授权，验证应用重新申请权限时的行为；不用于生产设备，执行前记录原状态以便复核。

`tccutil reset All <APP_BUNDLE_ID>`
条件：仅在隔离测试设备且已获书面授权时执行；会重置指定应用的所有 TCC 服务决定；不要省略 bundle identifier 在生产主机上执行。
作用：恢复测试应用的初始授权状态，避免测试残留权限影响后续复现；执行后核对系统隐私设置并记录变更。

## 预期输出与失败分支

正常输出：`ls -l` 显示 TCC.db 的权限、所有者与大小；`.schema access` 输出 `CREATE TABLE access (...)`，包含 `service`、`client`、`auth_value`、`last_modified` 等字段；查询返回服务名、bundle identifier、授权值（如 0、2、3）与时间戳；`codesign` 输出应用标识符与签名链；`tccutil reset` 输出重置成功信息。

失败分支：未授予终端完全磁盘访问时，`sqlite3` 可能返回 `Error: unable to open database file`、`Operation not permitted` 或授权错误；数据库被系统锁定或 WAL 模式下可能返回 `database is locked` / `attempt to write a readonly database`；旧版 macOS 查询 `auth_value` 可能报 `no such column: auth_value`，应先用 `.schema access` 核对并改用实际列名；`tccutil` 服务名错误或无权限时返回 `tccutil: Failed to reset...` 或 `Invalid service name`；应用未申请过权限时查询结果为空。读取 TCC.db 失败不应尝试绕过 SIP 或 TCC。

## 对应检测观测

macOS 统一日志中可搜索 `tccd`、`com.apple.TCC` 相关记录，重点关注应用首次申请权限、修改授权值、被拒绝的 TCC.db 访问与 `tccutil reset` 调用；终端获得完全磁盘访问、`sqlite3` 读取 TCC.db、`codesign` 查询与隐私设置变更可作为主机审计事件。EDR 或 MDM 可对未知应用申请屏幕录制、辅助功能、完全磁盘访问等敏感权限发出告警。TCC 数据库包含应用标识和用户授权历史，导出与分析过程应脱敏并限制访问。

## 来源与许可

Apple Platform Security 文档“Privacy controls and entitlements”与 TCC 相关说明；macOS 系统 `tccutil(1)`、`sqlite3(1)`、`codesign(1)` 帮助；数据库路径与字段按 macOS 公开资料核对。本机未运行 macOS，证据状态为文档核对；Apple、macOS 为 Apple Inc. 的商标。仅用于授权设备的隐私权限盘点与配置核验。

相关入口：[macOS 命令卡](./README.md)、[macOS 目录说明](../../README.md)、[系统与安全基线](./系统信息.md)、[macOS 持久化](../../../../检测响应/持久化与启动链/macOS持久化/README.md)、[RED-HANDOFF](../../../../../RED-HANDOFF.md)、[数据契约](../../../../../项目文档/数据契约.md)。
