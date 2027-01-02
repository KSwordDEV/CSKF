# 移动端命令卡

本目录收录 Android 与 iOS 应用的静态分析、设备调试、运行时插桩、存储检查与抓包定位命令卡。R-MOB-03/04/05/06/07/14/16 在 Kali GNU/Linux Rolling（WSL2）隔离环境用自建授权 APK 样本验证，证据状态为 `靶场实测`；新增卡按实际验证范围标注证据，其中 R-MOB-12/15 为 `靶场实测`（仅本地合成 IPA、mitmdump/tshark/openssl 等已验证范围），R-MOB-01/02/09/10/11/13 为 `文档核对`。依赖真机、代理拦截或 Frida/objection 的分支已在卡内明确标为文档核对，未实际执行。

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-MOB-01 | [ADB 基础与设备连接](./ADB基础.md) | adb 版本、设备授权、无线调试配对/连接、logcat/bugreport、pull/push |
| R-MOB-02 | [应用包信息与安装](./应用包管理.md) | pm/dumpsys/cmd package/am 查看包、版本、入口及安装/卸载测试 |
| R-MOB-03 | [APK 解包与清单分析](./APK分析.md) | file/unzip/aapt/apktool/jadx 读取包信息、权限、组件与入口 |
| R-MOB-04 | [反编译与字符串提取](./反编译与字符串.md) | jadx、smali、dex 字符串与 dex2jar 搜索敏感常量；补写 `--deobf`/JOBF 映射与 `--show-bad-code` 边界（补写部分文档核对） |
| R-MOB-05 | [APK 签名与重打包](./APK签名.md) | keytool/apksigner/jarsigner/zipalign，v1/v2/v3、篡改与重签 |
| R-MOB-06 | [组件导出与权限清单检查](./组件与权限.md) | 权限、导出组件、备份与明文流量、网络安全配置 |
| R-MOB-07 | [证书固定检查](./证书固定.md) | network_security_config、信任锚、PIN 常量与动态验证说明 |
| R-MOB-09 | [objection 运行时插桩](./objection.md) | Frida 会话、Activity/Keystore、SSL Pinning/root 检测绕过测试、Keychain/SQLite |
| R-MOB-10 | [本地存储与数据库检查](./本地存储.md) | run-as/su 导出 SharedPreferences、SQLite 查询与日志残留 |
| R-MOB-11 | [模拟器与代理配置](./模拟器与代理.md) | 隔离 AVD、adb reverse、全局代理与临时 CA 系统信任部署 |
| R-MOB-12 | [iOS IPA 解包与静态检查](./iOS分析.md) | 设备信息、IPA 解包、Info.plist、Mach-O/字符串、签名与描述文件 |
| R-MOB-13 | [iOS 动态分析条件与连接](./iOS动态分析.md) | SSH/scp、Frida 进程与脚本、应用数据库与 Keychain 副本 |
| R-MOB-14 | [WebView 与深链接检查](./WebView与深链接.md) | intent-filter 深链接、导出 Activity、WebView 配置与 JS 桥 |
| R-MOB-15 | [移动抓包与 SSL Pinning 定位](./移动抓包.md) | mitmproxy/mitmdump、代理与 tcpdump、tshark 离线分析、静态 pinning 线索 |
| R-MOB-16 | [应用更新与分发校验](./更新与分发.md) | versionCode、包名、签名证书连续性、哈希与对齐校验 |
| R-KALI-232 | [Bootloader 与 fastboot](./Bootloader与fastboot.md) | 设备/变量只读核对、解锁状态与 OEM 差异、boot/recovery 刷写与临时启动 |
| R-KALI-229 | [Android 组件与 Provider](./Android组件与Provider利用.md) | drozer：包/Activity/Service/Receiver/Provider 枚举、URI 查找、Provider 查询与 adb 广播 |
| R-KALI-240 | [iOS Mach-O 静态分析](./iOS%20Mach-O静态分析.md) | lipo/otool/nm/codesign/class-dump：架构、头、依赖、符号、加密与签名 |

判读要点：

- R-MOB-08（运行时动态分析：Frida 脚本注入、进程与 hook、常见 API 监控）在 [移动端代码卡](../代码卡/Frida使用.md)，不在本命令卡目录。
- 证据状态以每张卡头为准：帮助、源码与官方文档核对不能当作真实设备执行成功；本地合成 IPA、mitmdump/tshark/openssl 验证只覆盖对应分支。
- `exported="true"`、`allowBackup`、`usesCleartextTraffic` 等属性只是风险线索，需要结合组件权限、intent 校验、签名保护与授权设备测试判断可利用性。
- `apksigner verify` 的 v1/v2/v3 结果受清单 minSdk 与 `--min-sdk-version` 影响；`jarsigner -verify` 只代表 JAR/v1 签名部分，不能替代 apksigner。
- 反编译结果可能受混淆、加固、多 dex、原生 so 或动态加载影响；搜索到的密钥、令牌、包名、证书指纹和域名在报告中必须脱敏。
- 深链接启动、代理抓包、证书固定绕过、Frida/objection、root/越狱设备与真机安装均需独立授权测试设备和测试账号；模拟器系统 CA、全局代理与反向端口测试后要清理并回滚快照。
- 移动应用本地存储、Keychain、流文件与抓包可能含令牌和个人信息，应隔离保存、限制访问并在交付前脱敏。
- 所有样本、签名密钥、口令与解包产物应放在隔离工作目录，不写入仓库、日志或公开报告。
- fastboot 的 `getvar`/`oem` 变量由厂商定义，`flashing unlock`/`oem unlock` 会清数据并可能失去保修；刷写 boot/recovery 前必须核对型号、分区、slot、镜像哈希与恢复步骤，只在授权测试机执行。
- drozer Agent 与 `adb forward` 只连接授权测试设备；组件/Provider 导出不等于可利用，查询可能读取真实用户数据，广播可能触发应用行为，必须在测试包/测试数据上执行并清理输出。
- iOS Mach-O 静态分析需要 macOS Xcode CLT；`cryptid 1` 的 FairPlay 加密样本、Swift-only/arm64e 可能无法完整解析，`class-dump` 只覆盖 ObjC，签名无效时应回到原始 `.app` 核对而不能为重签而改样本。

相关入口：[移动端代码卡](../代码卡/README.md)、[安卓安全](../../安卓/README.md)、[安卓组件安全](../../安卓/组件安全/README.md)、[安卓权限模型](../../安卓/权限模型/README.md)、[安卓网络通信](../../安卓/网络通信/README.md)、[安卓逆向分析](../../安卓/逆向分析/README.md)、[安卓工具与调试](../../安卓/工具与调试/README.md)、[iOS](../../iOS/README.md)、[移动安全](../../README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)、[数据契约](../../../../项目文档/数据契约.md)。

<!-- kb-navigation:start -->

- [ADB基础.md](ADB基础.md)
- [Bootloader与fastboot.md](Bootloader与fastboot.md)
- [Android组件与Provider利用.md](Android组件与Provider利用.md)
- [APK分析.md](APK分析.md)
- [APK签名.md](APK签名.md)
- [WebView与深链接.md](WebView与深链接.md)
- [iOS分析.md](iOS分析.md)
- [iOS Mach-O静态分析.md](iOS%20Mach-O静态分析.md)
- [iOS动态分析.md](iOS动态分析.md)
- [objection.md](objection.md)
- [反编译与字符串.md](反编译与字符串.md)
- [应用包管理.md](应用包管理.md)
- [更新与分发.md](更新与分发.md)
- [本地存储.md](本地存储.md)
- [模拟器与代理.md](模拟器与代理.md)
- [移动抓包.md](移动抓包.md)
- [组件与权限.md](组件与权限.md)
- [证书固定.md](证书固定.md)

<!-- kb-navigation:end -->
