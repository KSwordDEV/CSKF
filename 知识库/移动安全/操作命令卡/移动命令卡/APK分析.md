# APK 解包与清单分析（R-MOB-03）

- 服务：Android APK 本地静态分析 ｜ 端口：无 ｜ 动作：确认容器格式、解包清单与资源、读取权限和组件、定位入口代码 ｜ 工具：file、unzip、aapt、apktool、jadx ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；apktool 2.7.0、jadx 1.5.6、aapt 0.2-debian、Android Build-Tools 29.0.3 ｜ 前提：仅分析自有或书面授权的 APK；样本隔离存放，不安装来源不明的应用；动态调试验证另需授权测试设备 ｜ 占位符：`<APK_FILE>`、`<DECODED_DIR>`、`<JADX_OUT>`、`<PACKAGE_PATH>`、`<ACTIVITY_NAME>` ｜ 证据状态：靶场实测

## 基础信息与解包

`file <APK_FILE>`
条件：样本位于隔离工作目录且可读。
作用：确认文件为 Android APK 容器，并查看是否携带 APK Signing Block。

`unzip -l <APK_FILE> | head -n 20`
条件：APK 为可读 ZIP 容器，unzip 已安装。
作用：查看顶层条目、资源与 dex 文件，判断是否分包或多 dex。

`aapt dump badging <APK_FILE> | head -n 20`
条件：aapt 可运行且能解析目标 APK。
作用：提取包名、versionCode/versionName、SDK 级别、权限与可启动 Activity。

`aapt dump permissions <APK_FILE>`
条件：aapt 可解析目标 APK 清单。
作用：单独列出清单声明的权限，便于与组件导出面合并判读。

`apktool d -f -o <DECODED_DIR> <APK_FILE>`
条件：输出目录可写；仅处理授权样本；apktool 本地版本可用。
作用：把二进制清单与资源解码为可读 XML，并导出 smali 目录。

`jadx -d <JADX_OUT> --no-res <APK_FILE>`
条件：jadx 包装脚本会切换工作目录，输出路径必须使用绝对路径。
作用：将 dex 反编译为 Java 源码，辅助定位入口 Activity 与关键调用。

## 入口与关键调用线索

`grep -RInE 'setJavaScriptEnabled|addJavascriptInterface|loadUrl|handleDeepLink' <JADX_OUT>/sources <DECODED_DIR>/smali | head -n 30`
条件：上一步已生成 Java 源码与 smali 目录。
作用：在源码和 smali 中搜索 WebView、JS 桥与深链接处理入口线索。

`grep -nE 'uses-permission|exported|permission|allowBackup|usesCleartextTraffic|networkSecurityConfig|<activity|<service|<receiver|<provider' <DECODED_DIR>/AndroidManifest.xml | head -n 40`
条件：apktool 已生成可读 AndroidManifest.xml。
作用：从解码清单快速摘出权限、导出组件、备份与明文流量等高风险属性。

## 预期输出与失败分支

正常输出应包含：`file` 报告 APK 容器与 AndroidManifest.xml；`aapt dump badging` 输出包名、版本号、SDK 级别、权限和可启动 Activity；`apktool d` 生成 `AndroidManifest.xml`、`res/` 与 `smali/`；`jadx` 在绝对路径下生成 `sources/<PACKAGE_PATH>/<ACTIVITY_NAME>.java`；grep 命中入口调用。

失败分支：样本损坏或加密时 `file`/`unzip` 报错；缺少 aapt 或 build-tools 不匹配时 `aapt dump` 失败；apktool 缺少预构建 aapt 会打印警告并回退系统 aapt，但通常仍能构建/解码；jadx 使用相对输出路径时可能把产物写到 jadx 安装目录；apktool 解码失败时改用 `-r` 跳过资源或先定位壳/加固方案。静态结果不能证明组件可被未授权访问，需结合权限、导出属性与终端测试。

## 对应检测观测

终端或主机侧可观测到 file/unzip/aapt/apktool/jadx 进程及临时解包目录；企业 EDR 可对下载 APK、解包行为与反编译工具链做审计。仓库侧不在卡片中记录真实样本哈希、包名或设备标识。

## 来源与许可

本卡命令在 Kali GNU/Linux Rolling（WSL2）隔离环境，用自建授权 APK 样本执行验证，输出经脱敏后整理。工具来源：Android Build-Tools（Apache-2.0）、apktool（Apache-2.0）、jadx（Apache-2.0）、unzip（Info-ZIP 许可）、file（BSD 风格）。仅用于授权安全评估与自有应用分析，不用于未授权逆向第三方应用。

相关入口：[移动端命令卡](./README.md)、[安卓逆向分析](../../安卓/逆向分析/README.md)、[安卓工具与调试](../../安卓/工具与调试/README.md)、[数据契约](../../../../项目文档/数据契约.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
