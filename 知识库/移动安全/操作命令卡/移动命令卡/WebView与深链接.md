# WebView 与深链接入口检查（R-MOB-14）

- 服务：Android WebView 与深链接静态审计 ｜ 端口：无 ｜ 动作：提取 intent-filter 深链接、导出 Activity、WebView 配置与 JS 桥调用 ｜ 工具：apktool、jadx、aapt、grep、adb ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；apktool 2.7.0、jadx 1.5.6、aapt 0.2-debian、Android Build-Tools 29.0.3、adb（无连接设备） ｜ 前提：仅分析自有或书面授权的 APK；adb 启动和动态测试只能在授权测试设备进行；本机无设备，深链接启动命令为文档核对 ｜ 占位符：`<APK_FILE>`、`<DECODED_DIR>`、`<JADX_OUT>`、`<PACKAGE_PATH>`、`<ACTIVITY_NAME>`、`<DEEPLINK_SCHEME>`、`<DEEPLINK_HOST>`、`<DEEPLINK_PATH>`、`<DEEPLINK>`、`<BRIDGE_NAME>` ｜ 证据状态：靶场实测

## 清单中的深链接与导出组件

`apktool d -f -o <DECODED_DIR> <APK_FILE>`
条件：输出目录可写；仅处理授权样本。
作用：解码清单和资源为可读 XML，并导出 smali。

`aapt dump xmltree <APK_FILE> AndroidManifest.xml | grep -E 'VIEW|BROWSABLE|scheme|host|pathPrefix|autoVerify|exported' | head -n 30`
条件：aapt 可解析 APK 内的二进制清单。
作用：查找 VIEW/BROWSABLE intent-filter、scheme/host/pathPrefix、autoVerify 与导出属性。

`grep -nE 'VIEW|BROWSABLE|scheme|host|pathPrefix|autoVerify|exported|intent-filter' <DECODED_DIR>/AndroidManifest.xml | head -n 30`
条件：apktool 已生成可读 AndroidManifest.xml。
作用：以可读文本交叉确认深链接声明及其所在组件。

## WebView 配置与调用

`jadx -d <JADX_OUT> --no-res <APK_FILE>`
条件：输出路径使用绝对路径；jadx 包装脚本会切换工作目录。
作用：将 dex 反编译为 Java 源码，查看 WebView 初始化与深链接处理。

`grep -RInE 'WebView|setJavaScriptEnabled|addJavascriptInterface|WebViewClient|shouldOverrideUrlLoading|setAllowFileAccess|setDomStorageEnabled|loadUrl|handleDeepLink' <DECODED_DIR>/smali <JADX_OUT>/sources | head -n 40`
条件：已完成 apktool 解包和 jadx 反编译。
作用：同时搜索 smali 与 Java 源码中的 WebView 危险配置、JS 桥和深链接处理调用。

`grep -nE 'WebView|setJavaScriptEnabled|addJavascriptInterface|handleDeepLink|setAllowFileAccess|shouldOverrideUrlLoading' <JADX_OUT>/sources/<PACKAGE_PATH>/<ACTIVITY_NAME>.java | head -n 30`
条件：已知入口 Activity 的源码路径。
作用：聚焦入口 Activity，核对 JS 桥名称、深链接回调和 WebView 安全开关。

## 设备连接与启动验证

`adb devices`
条件：adb 已安装；只列出已连接设备，不会修改设备状态。
作用：确认是否有可用测试设备；本机输出仅表头、无已授权设备。

`adb shell am start -W -a android.intent.action.VIEW -d "<DEEPLINK>"`
条件：已连接经授权的测试设备且目标包已安装；本机无设备，此命令为文档核对，未执行。
作用：在授权测试设备上触发深链接，观察目标 Activity 与参数处理行为。

## 预期输出与失败分支

正常输出应包含：xmltree 显示导出 Activity、`ACTION_VIEW`、`BROWSABLE`、`scheme=<DEEPLINK_SCHEME>`、`host=<DEEPLINK_HOST>`、`pathPrefix=<DEEPLINK_PATH>` 以及 `exported=true`；反编译源码或 smali 中出现 `WebView`、`setJavaScriptEnabled(true)`、`addJavascriptInterface(..., "<BRIDGE_NAME>")`、`handleDeepLink("<DEEPLINK>")` 等调用；`adb devices` 输出表头并列出（或不列出）设备；文档核对命令预期打开目标 Activity 并返回启动耗时。

失败分支：应用未声明深链接或仅声明普通 LAUNCHER 时 grep 无命中（返回 1）；组件 `exported=false` 或受自定义权限保护时不能直接外部调起；`autoVerify` 仅影响 App Links 验证，需域名 `assetlinks.json` 配合；WebView 设置可能被混淆或经原生库实现；`adb devices` 无设备时不能执行启动验证；第三方应用未授权不得安装、调起或注入。

## 对应检测观测

设备侧可观测到深链接 `am start` 调用、目标 Activity 启动与 WebView 加载日志；网络侧可观察 WebView 访问地址与 JS 桥触发的网络行为；静态审计只提供线索，不包含真实包名、深链接值或设备标识。

## 来源与许可

本卡命令在 Kali GNU/Linux Rolling（WSL2）隔离环境，用自建授权 APK 样本执行静态验证；深链接启动命令因本机无设备标为文档核对、未执行。工具来源：apktool（Apache-2.0）、jadx（Apache-2.0）、Android Build-Tools aapt（Apache-2.0）、Android adb（Apache-2.0）、GNU grep（GPL）。参考 Android WebView 安全与 App Links 官方文档；仅用于授权安全评估与自有应用测试。

相关入口：[移动端命令卡](./README.md)、[安卓组件安全](../../安卓/组件安全/README.md)、[安卓网络通信](../../安卓/网络通信/README.md)、[证书固定](./证书固定.md)、[安卓工具与调试](../../安卓/工具与调试/README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
