# iOS IPA 解包与静态检查（R-MOB-12）

- 服务：iOS 应用包（IPA）与授权测试设备信息 ｜ 端口：无（本地解包；设备文件通过 usbmuxd/命令工具访问） ｜ 动作：查看已连接设备与应用列表、解包 IPA、解析 Info.plist、检查 Mach-O 文件/字符串、查看签名与描述文件 ｜ 工具：idevice_id、ideviceinfo、ideviceinstaller、unzip、find、python3 plistlib、file、strings、codesign、security ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）本地解包；Python 3 标准库；macOS 主机用于 codesign/security；本机缺少 idevice*、codesign、security、ldid，plutil 本地解析失败 ｜ 前提：仅分析自有或书面授权测试用 IPA；设备命令仅针对授权测试设备；不绕过 App Store 许可或 DRM；证书与描述文件信息可能含团队标识，需按授权范围保存 ｜ 占位符：`<IPA_FILE>`、`<OUTPUT_DIR>`、`<INFO_PLIST>`、`<APP_BINARY>`、`<APP_DIR>` ｜ 证据状态：靶场实测

## 设备侧信息（需 libimobiledevice 与授权设备）

`idevice_id -l`
条件：已安装 libimobiledevice；授权测试设备通过 USB 连接并已信任主机。
作用：列出已连接 iOS 设备标识，确认设备可达；本机未安装该工具。

`ideviceinfo -k ProductVersion`
条件：设备已连接且 usbmuxd 正常工作；仅查询授权测试设备。
作用：读取设备 iOS 版本，用于判断 IPA 兼容性与动态分析前提。

`ideviceinstaller -l`
条件：需安装 ideviceinstaller 且测试设备已授权；仅列出测试设备应用。
作用：列出设备已安装应用及 bundle id，定位待分析测试应用。

`ideviceinstaller -i <IPA_FILE>`
条件：`<IPA_FILE>` 为授权测试 IPA 且签名可在测试设备安装；仅安装到授权测试设备。
作用：把测试 IPA 安装到设备，供授权动态分析使用。

## IPA 解包与静态文件检查

`unzip -l <IPA_FILE>`
条件：`<IPA_FILE>` 存在且可读；仅分析授权测试 IPA。
作用：列出 IPA 压缩包内容，确认 `Payload/`、`Info.plist`、签名目录和 Mach-O 主程序位置。

`unzip -q -o <IPA_FILE> -d <OUTPUT_DIR>`
条件：输出目录可写；仅解包授权测试 IPA 且不覆盖重要文件。
作用：把 IPA 解包到隔离目录，便于离线字符串、配置与资源检查。

`find <OUTPUT_DIR>/Payload -maxdepth 3 -type f`
条件：已完成 IPA 解包；`Payload` 目录存在。
作用：列出应用包内文件，定位 Info.plist、主二进制、框架、PlugIns 与嵌入描述文件。

`python3 -c "import plistlib,json,sys; print(json.dumps(plistlib.load(open(sys.argv[1], 'rb')), indent=2, default=str))" <INFO_PLIST>`
条件：`<INFO_PLIST>` 为解包出的 XML 或 binary plist；Python 3 可用。
作用：把 Info.plist 转为缩进 JSON，检查 Bundle ID、URL scheme、ATS、权限与白名单；本机已用合成 IPA 验证。

`plutil -p <INFO_PLIST>`
条件：macOS 主机或带完整 plist 支持的 plutil 路径；本机 WSL GNUstep plutil 无法解析 XML/binary plist。
作用：在 macOS 上快速打印 plist 内容，作为 Python 解析的对照。

`file <APP_BINARY>`
条件：已从 `Payload/` 定位主二进制；`<APP_BINARY>` 可读。
作用：确认 Mach-O 架构（如 arm64）与文件类型，判断是否需要多架构检查或裁剪。

`strings -a <APP_BINARY> | grep -Ei "https?://|api|token|secret" | head -n 40`
条件：已定位授权测试应用的 Mach-O 主程序；仅用于授权测试样本，输出可能含接口地址或标识，需脱敏。
作用：提取主程序中可疑 URL、API 与关键字，辅助静态梳理网络面。

## 签名、权限与描述文件

`codesign -d --entitlements :- <APP_BINARY>`
条件：macOS 主机已安装 Xcode Command Line Tools；仅查看授权测试应用签名权限。
作用：导出 Mach-O 的 entitlements，核对是否包含调试、钥匙串组或应用间共享能力；本机 WSL 未安装 codesign。

`security cms -D -i <APP_DIR>/embedded.mobileprovision`
条件：macOS 主机；`embedded.mobileprovision` 位于已解包的应用包内。
作用：解析嵌入的 provisioning profile，查看团队标识、应用标识、有效期与设备列表；仅按授权范围保存。

## 预期输出与失败分支

正常输出：`unzip -l` 列出 `Payload/` 下应用文件；`unzip` 后在 `<OUTPUT_DIR>` 得到可读目录；`find` 返回 Info.plist 与主二进制路径；Python plistlib 输出格式化的 Info.plist JSON；`file` 识别 Mach-O；`strings` 输出匹配 URL/关键字；macOS 上 `codesign` 与 `security` 输出签名 entitlements 与描述文件 plist。本机已用合成 IPA 验证 `unzip`、`find`、Python plistlib 与目录结构；设备侧工具和签名工具未在本机安装。

失败分支：本机缺少 idevice_id/ideviceinfo/ideviceinstaller 时返回 `command not found`；设备未连接或未信任时 `idevice_id -l` 为空；IPA 签名不匹配、设备未授权或证书失效时安装失败；IPA 非 zip 或被加密/损坏时 `unzip -l` 报错；Info.plist 缺失或格式异常时 plistlib 抛出解析错误；WSL 下 `plutil` 报 plist 解析失败，应改用 Python plistlib；`codesign`、`security`、`ldid` 缺失时只能在 macOS 或授权签名环境中执行；`ideviceinstaller` 名称与可用性随发行版变化。

## 对应检测观测

主机侧可观测到 unzip、python plistlib、strings、file 以及 macOS codesign/security 进程；设备侧可观测到 USB 调试/信任连接、应用安装与 usbmuxd 通信。企业 MDM/EDR 可审计测试设备安装来源、签名主体变化与调试相关工具；IPA 解包文件可能含应用内嵌接口地址与凭据，仅在隔离目录保存并在交付前脱敏。

## 来源与许可

本机在 Kali GNU/Linux（WSL2）用合成 IPA 验证 `unzip -l`、`unzip -q -o -d`、`find` 与 Python `plistlib` 解析；校验 `plutil` 在本机的解析失败分支。`idevice_id`、`ideviceinfo`、`ideviceinstaller` 参数依据 libimobiledevice 官方文档核对，`codesign`、`security cms`、`plutil` 依据 macOS 与 Xcode 命令行工具文档核对。libimobiledevice 为 LGPL-2.1，Python 标准库为 PSF License，Apple 相关工具受 macOS/Xcode 许可约束。仅用于授权测试 IPA。

相关入口：[移动端命令卡](./README.md)、[iOS 动态分析](./iOS动态分析.md)、[objection](./objection.md)、[iOS](../../iOS/README.md)、[移动抓包](./移动抓包.md)、[数据契约](../../../../项目文档/数据契约.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
