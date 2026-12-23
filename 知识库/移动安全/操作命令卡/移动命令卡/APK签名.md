# APK 签名、校验与重打包（R-MOB-05）

- 服务：Android APK 签名完整性与重打包 ｜ 端口：无 ｜ 动作：生成测试密钥、签名、校验 v1/v2/v3、验证篡改与重打包流程 ｜ 工具：keytool、apksigner、jarsigner、zipalign、apktool、zip ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；apksigner（Android build-tools 35.0.2 jar）、Android Build-Tools 29.0.3、apktool 2.7.0、OpenJDK ｜ 前提：仅使用自建测试密钥和授权 APK；签名密钥与口令保存在隔离测试环境；重打包样本不得用于未授权分发 ｜ 占位符：`<APK_FILE>`、`<UNSIGNED_APK>`、`<SIGNED_APK>`、`<TAMPERED_APK>`、`<KEYSTORE>`、`<KEY_ALIAS>`、`<KEYSTORE_PASS>`、`<KEY_PASS>`、`<DECODED_DIR>`、`<REBUILT_APK>`、`<ALIGNED_APK>`、`<REBUILT_SIGNED_APK>`、`<WORK_DIR>` ｜ 证据状态：靶场实测

## 生成测试密钥并签名

`keytool -genkeypair -keystore <KEYSTORE> -storetype PKCS12 -alias <KEY_ALIAS> -keyalg RSA -keysize 2048 -validity 365 -storepass <KEYSTORE_PASS> -keypass <KEY_PASS> -dname "CN=Test App,O=Local"`
条件：仅在隔离目录生成临时测试密钥；不要使用生产签名密钥做实验，不要提交密钥库。
作用：创建自签 RSA 证书和私钥，供本地签名与证书指纹比对。

`apksigner sign --ks <KEYSTORE> --ks-pass pass:<KEYSTORE_PASS> --key-pass pass:<KEY_PASS> --out <SIGNED_APK> <UNSIGNED_APK>`
条件：签名方案由 APK 清单 minSdk 和 apksigner 默认值决定；使用自建测试密钥。
作用：对未签名 APK 生成 v1/v2/v3 签名，写出新的签名包。

## 查询签名方案与证书

`apksigner verify --verbose --print-certs <SIGNED_APK>`
条件：目标 APK 已签名且可读。
作用：报告 v1/v2/v3 方案启用情况、签名者 DN、SHA-256 证书指纹与密钥算法。

`apksigner verify --min-sdk-version 18 --verbose <SIGNED_APK>`
条件：需要检查旧系统兼容的 v1（JAR）签名时；仅调整验证视角。
作用：以较低 minSdk 视角显示 v1 签名结果，避免默认 minSdk 24 时只关注 v2/v3。

`jarsigner -verify -certs <SIGNED_APK>`
条件：只核验 JAR/v1 签名相关部分。
作用：输出 `jar verified.`；自签证书、无时间戳或打包工具差异会附带警告，不能替代 apksigner 的 v2/v3 检查。

`zipalign -c -v 4 <SIGNED_APK>`
条件：检查最终发布或重打包签名后的 APK。
作用：确认 ZIP 条目 4 字节对齐，成功时输出 `Verification successful`。

## 篡改与未签名对照

`cp <SIGNED_APK> <TAMPERED_APK>`
条件：仅在隔离目录复制授权测试包。
作用：保留原始签名包，建立篡改测试副本。

`cd <WORK_DIR> && printf 'tamper\n' > tamper.txt && zip -q <TAMPERED_APK> tamper.txt`
条件：`<TAMPERED_APK>` 为可写副本；禁止对真实发布包执行。
作用：向已签名 APK 追加条目，破坏签名摘要与 APK Signing Block 一致性。

`apksigner verify --verbose <TAMPERED_APK>`
条件：对篡改副本执行验证，预期返回非零退出码。
作用：显示 `DOES NOT VERIFY` 与签名剥离/摘要错误，确认完整性校验生效。

`apksigner verify --verbose <UNSIGNED_APK>`
条件：对照未签名 APK，预期返回非零退出码。
作用：显示 `DOES NOT VERIFY` 与缺失 `META-INF/MANIFEST.MF` 类错误，确认未签名状态。

## 重打包与重签名

`apktool b <DECODED_DIR> -o <REBUILT_APK>`
条件：已用 apktool 解码并在隔离环境修改；本机 apktool 可能提示 prebuilt aapt 无法提取并回退系统 aapt，但可完成构建。
作用：把 smali 与资源重新打包成未签名 APK。

`zipalign -f 4 <REBUILT_APK> <ALIGNED_APK>`
条件：构建产物存在且输出路径可写。
作用：在签名前对齐 APK 条目，避免安装时对齐校验失败。

`apksigner sign --ks <KEYSTORE> --ks-pass pass:<KEYSTORE_PASS> --key-pass pass:<KEY_PASS> --out <REBUILT_SIGNED_APK> <ALIGNED_APK>`
条件：使用自建测试密钥；重打包包仅用于授权测试。
作用：对重打包 APK 重新签名，生成可被 apksigner 验证的新包。

## 预期输出与失败分支

正常输出应包含：`apksigner verify --verbose` 输出 `Verifies`、v1/v2/v3 各方案布尔值、`Number of signers: 1`、证书 DN 与 SHA-256 摘要；默认 minSdk 24 的已签名包可见 v2/v3 为 true，指定 `--min-sdk-version 18` 时可看到 v1 签名结果；篡改副本和未签名包返回非零并显示 `DOES NOT VERIFY`；`jarsigner -verify` 显示 `jar verified.`（可能带自签与时间戳警告）；zipalign 对最终包输出 `Verification successful`；重打包经 zipalign 与 apksigner 后再次通过验证。

失败分支：密钥库路径、别名或口令错误会直接失败；APK 修改后未重新签名或未 zipalign 会导致验证/安装失败；签名方案缺失时 v1 可能报 false，需结合清单 minSdk 与 `--min-sdk-version` 判读；jarsigner 只反映 JAR 签名，不应据此判断 v2/v3 是否完整；apktool 资源编译错误需检查资源与框架；本卡未执行真机安装，也未验证 v3 密钥轮换/证明链，相关场景以设备测试为准。

## 对应检测观测

构建与发布流水线可观测到 keytool/apksigner/jarsigner/zipalign/apktool 进程；分发平台可核对证书 SHA-256、签名方案与包哈希；设备安装阶段会校验签名连续性并拒绝证书不一致或被篡改的包。测试密钥与真实签名密钥不得混用或写入日志。

## 来源与许可

本卡命令在 Kali GNU/Linux Rolling（WSL2）隔离环境，用自建测试密钥与自建授权 APK 执行验证；证书指纹等夹具值未写入卡片。工具来源：Android apksigner/apksig（Apache-2.0）、Android Build-Tools（Apache-2.0）、apktool（Apache-2.0）、zipalign（Apache-2.0）、OpenJDK keytool/jarsigner（GPL-2.0 with Classpath Exception）、Info-ZIP zip（Info-ZIP 许可）。仅用于授权安全评估、自有应用测试与合规验证。

相关入口：[移动端命令卡](./README.md)、[APK 解包与清单分析](./APK分析.md)、[组件与权限](./组件与权限.md)、[更新与分发](./更新与分发.md)、[安卓工具与调试](../../安卓/工具与调试/README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
