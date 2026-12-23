# 移动端命令卡

本目录收录 Android 应用静态分析与分发校验命令卡，覆盖 APK 解包、反编译与字符串、签名与重打包、组件权限、证书固定、WebView/深链接以及更新分发。所有命令均在 Kali GNU/Linux Rolling（WSL2）隔离环境用自建授权 APK 样本验证，证据状态为 `靶场实测`；依赖真机、代理拦截或 Frida/objection 的分支已在卡内明确标为文档核对，未实际执行。

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-MOB-03 | [APK 解包与清单分析](./APK分析.md) | file/unzip/aapt/apktool/jadx 读取包信息、权限、组件与入口 |
| R-MOB-04 | [反编译与字符串提取](./反编译与字符串.md) | jadx、smali、dex 字符串与 dex2jar 搜索敏感常量 |
| R-MOB-05 | [APK 签名与重打包](./APK签名.md) | keytool/apksigner/jarsigner/zipalign，v1/v2/v3、篡改与重签 |
| R-MOB-06 | [组件导出与权限清单检查](./组件与权限.md) | 权限、导出组件、备份与明文流量、网络安全配置 |
| R-MOB-07 | [证书固定检查](./证书固定.md) | network_security_config、信任锚、PIN 常量与动态验证说明 |
| R-MOB-14 | [WebView 与深链接检查](./WebView与深链接.md) | intent-filter 深链接、导出 Activity、WebView 配置与 JS 桥 |
| R-MOB-16 | [应用更新与分发校验](./更新与分发.md) | versionCode、包名、签名证书连续性、哈希与对齐校验 |

判读要点：

- `exported="true"`、`allowBackup`、`usesCleartextTraffic` 等属性只是风险线索，需要结合组件权限、intent 校验、签名保护与授权设备测试判断可利用性。
- `apksigner verify` 的 v1/v2/v3 结果受清单 minSdk 与 `--min-sdk-version` 影响；`jarsigner -verify` 只代表 JAR/v1 签名部分，不能替代 apksigner。
- 反编译结果可能受混淆、加固、多 dex、原生 so 或动态加载影响；搜索到的密钥、令牌、包名、证书指纹和域名在报告中必须脱敏。
- 深链接启动、代理抓包、证书固定绕过与真机安装均需独立授权测试设备和测试账号；本目录静态验证不包含这些动态操作。
- 所有样本、签名密钥、口令与解包产物应放在隔离工作目录，不写入仓库、日志或公开报告。

相关入口：[安卓安全](../../安卓/README.md)、[安卓组件安全](../../安卓/组件安全/README.md)、[安卓权限模型](../../安卓/权限模型/README.md)、[安卓网络通信](../../安卓/网络通信/README.md)、[安卓逆向分析](../../安卓/逆向分析/README.md)、[安卓工具与调试](../../安卓/工具与调试/README.md)、[移动安全](../../README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)、[数据契约](../../../../项目文档/数据契约.md)。
