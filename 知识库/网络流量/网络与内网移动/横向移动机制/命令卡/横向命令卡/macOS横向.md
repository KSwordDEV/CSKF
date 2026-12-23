# macOS 横向与 Keychain/MDM（R-LAT-25）

- 服务：macOS Keychain、MDM/配置描述文件、SSH、SMB 与目录绑定 ｜ 端口：22/tcp、445/tcp、443/tcp ｜ 动作：核对系统与 Keychain 项、查询 MDM/描述文件、验证 SSH/SMB 与目录绑定、评估跨平台会话复用 ｜ 工具：`security`、`profiles`、`dsconfigad`、`ssh`、`smbutil`、`sw_vers` ｜ 适用系统与版本：macOS 13–15（Ventura/Sonoma/Sequoia）与内置 OpenSSH；具体选项以目标系统 man 页面为准 ｜ 前提：仅限明确授权的 macOS 设备与自有测试账号；已获准访问 Keychain、MDM 与共享资源；查询与导出一律最小化并脱敏 ｜ 占位符：`<MAC_HOST>`、`<SSH_USER>`、`<SSH_KEY>`、`<SERVICE_NAME>`、`<ACCOUNT>`、`<KEYCHAIN_FILE>` ｜ 证据状态：文档核对

## 远端与本地查询

`ssh -i <SSH_KEY> <SSH_USER>@<MAC_HOST> "sw_vers"`
条件：已获授权通过 SSH 访问 macOS 设备，且测试账号允许远程登录时使用。
作用：远程执行 `sw_vers` 核对 macOS 产品版本、构建版本与平台信息；SSH 被禁用或密钥不匹配时会返回连接/认证错误。

`security list-keychains`
条件：在已授权的 macOS 本机会话中，需要列出当前用户搜索的 Keychain 文件时使用。
作用：列出 Keychain 搜索列表；不同用户与登录上下文可能返回不同列表，不能把空列表当作设备没有凭据。

`security find-generic-password -s <SERVICE_NAME> -a <ACCOUNT> -g`
条件：仅限授权测试 Keychain 项与测试账号，且已确认读取该条目符合授权范围时使用。
作用：`-s` 指定服务名，`-a` 指定账号，`-g` 显示password属性；若 Keychain 要求用户确认或条目不存在，会提示拒绝/查找失败，不应绕过系统授权。

`security find-internet-password -s <SERVICE_NAME> -a <ACCOUNT> -g`
条件：仅限授权测试的 Internet password条目，且需要核对服务、协议与账号配置时使用。
作用：按服务与账号查询 Internet password条目并显示属性；导出结果必须脱敏，不保存明文password。

`security dump-keychain <KEYCHAIN_FILE>`
条件：仅在授权设备上核对指定 Keychain 的元数据与条目结构时使用；避免在共享终端输出完整秘密。
作用：读取 `<KEYCHAIN_FILE>` 的条目元数据；访问受保护项会触发系统授权提示，无法读取时应记录权限边界。

`profiles list`
条件：在授权 macOS 设备上查看已安装配置描述文件与 MDM 状态时使用。
作用：列出已安装描述文件的标识、名称和安装状态；`sudo profiles show -type enrollment` 可进一步查看 MDM 注册信息，需要管理员授权。

`sudo profiles show -type enrollment`
条件：已取得授权管理员权限，并明确需要核对 MDM 注册/监督状态时使用。
作用：显示 MDM 注册类型与配置来源；需要 sudo 或管理员授权，拒绝授权时不得绕过。

`dsconfigad -show`
条件：仅限授权 macOS 设备且需要核对 Active Directory 绑定与域配置时使用。
作用：显示当前 AD 绑定域、计算机账户与认证配置；设备未绑定 AD 时返回未绑定提示。

`smbutil view //<SSH_USER>@<MAC_HOST>`
条件：已获授权且目标 macOS 启用 SMB 文件共享、需要只读查看共享列表时使用。
作用：以授权账号查看 `<MAC_HOST>` 的 SMB 共享；共享关闭、凭据错误或 SMB 策略限制时会失败，禁止枚举未授权共享。

判读：macOS 持久化与启动链背景见 [macOS 持久化](../../../../../检测响应/持久化与启动链/macOS持久化/README.md)；跨平台域身份与凭据背景见 [域信任](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/域信任.md)。Keychain 查询、MDM 配置描述文件、SSH/SMB 与 AD 绑定都受 TCC、Full Disk Access、SIP、钥匙串访问控制与 MDM 策略限制；本文未在真实 macOS 设备上执行，命令行为以目标版本 `man security`、`man profiles`、`man dsconfigad`、`man smbutil` 与 `man ssh` 为准。

## 预期输出与失败分支

- `security` 返回 `The specified item could not be found in the keychain`（常见退出码 44）或 `User canceled the operation`：条目不存在、服务/账号不匹配或用户拒绝授权；不要反复弹窗。
- `security dump-keychain` 提示输入用户password或拒绝访问：Keychain 访问控制/TCC 生效，属于系统保护边界。
- `profiles` 返回权限不足、`sudo` 要求password或服务不可用：当前用户无管理员权限或 MDM 服务不可用；记录环境限制。
- `dsconfigad -show` 返回未绑定目录或配置读取失败：设备未加入 AD 或当前上下文无权限；不要将本地账号当作域账号。
- `smbutil view` 返回认证失败、`Server is not reachable` 或共享为空：SMB 未启用、账号无权限、网络或端口 445 被过滤。
- 在非 macOS 主机执行上述命令会得到 `command not found`；应把环境差异写入失败分支，不把 Linux/WSL 结果当作 macOS 结论。

## 对应检测观测

- macOS 统一日志：`securityd`/Keychain 访问提示、`profiles`/MDM 配置变更、`opendirectoryd` 目录绑定与认证、sshd 登录与失败事件；`log show --last 1h --predicate 'subsystem == "com.apple.securityd"'` 可作为只读排查示例。
- MDM 与配置：设备管理服务器上的注册、描述文件下发/移除、监督状态变化、设备合规失败与远程擦除/锁定记录。
- 网络：SSH 22、SMB 445、MDM 443 的连接来源、异常时段与失败认证；结合 [横向检测映射](../../检测映射.md) 与 [Suricata 流量检测](../../../../../检测响应/Suricata流量检测/README.md)。
- 端点与身份：Keychain 导出/访问异常、`security`/`profiles` 进程链、跨平台账号在 macOS 上的认证与文件访问；结合 [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)。

## 来源与许可

- 本机环境为 Windows/WSL，无 macOS 主机，未执行 `security`、`profiles`、`dsconfigad`、`smbutil` 或 macOS 版 `ssh`；命令语法按 Apple 官方 `security(1)`、`profiles(1)`、`dsconfigad(8)`、`smbutil(1)` 与 OpenSSH `ssh(1)` 文档核对。
- macOS 持久化与 TCC/MDM 背景参考本库 macOS 持久化章节及 Apple Platform Security 文档；相关 Apple 系统组件与 OpenSSH 按各自许可/条款使用。
