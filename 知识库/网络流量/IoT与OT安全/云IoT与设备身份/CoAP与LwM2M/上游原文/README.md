# 上游原文说明：CoAP / DTLS 与 LwM2M 1.1

本目录为 R-DEEP-009「云 IoT 与设备身份 / CoAP 与 LwM2M」的静态归档，保存 RFC 7252 第 9 节、OMA LwM2M 1.1.1 Core 规范以及 Eclipse Californium 3.12.1、Eclipse Wakaama 的少量相关源码，供主文档引用文件路径、函数与条款。全部内容仅做静态阅读与 SHA-256 校验，未编译、未启动、未执行任何 CoAP/DTLS 客户端或服务端，也未与任何设备通信。

取得日期：2026-12-24。证据状态：`静态摘录`。

## 上游项目与固定版本

### Eclipse Californium

- 仓库：<https://github.com/eclipse-californium/californium>
- 标签：`3.12.1`；提交：`953406f3fcf2d1180dff32dfd724a0a0e3b6bcb2`；提交时间：`2024-07-09T06:10:59Z`
- 版本声明：`pom.xml` 中 `<version>3.12.1</version>`
- 许可：根目录 `LICENSE` 声明 Eclipse Distribution License 1.0 或 Eclipse Public License 2.0 双许可（EDL-1.0 OR EPL-2.0）。**独立归档，不并入自写 MIT 内容**。
- 归档文件（4 个源文件 + `LICENSE`）：
  - `LICENSE`
  - `scandium-core/src/main/java/org/eclipse/californium/scandium/DTLSConnector.java`：DTLS 记录处理、握手状态与告警发送入口
  - `scandium-core/src/main/java/org/eclipse/californium/scandium/config/DtlsConfig.java`：DTLS 配置定义、密码套件与证书类型默认值
  - `californium-core/src/main/java/org/eclipse/californium/core/coap/CoAP.java`：CoAP 版本、默认端口 5683/5684、URI scheme 与选项常量
  - `californium-core/src/main/java/org/eclipse/californium/core/coap/Message.java`：CoAP 消息类型、token 与选项承载

### Eclipse Wakaama

- 仓库：<https://github.com/eclipse-wakaama/wakaama>
- 固定提交：`94ff56f77a2d24a5890e0e703809a47633aa7d4b`（标签 `snapshot/2026-05-26`）；提交时间：`2026-05-18T15:21:08+02:00`
- 许可：`LICENSE.EPL-2`（EPL-2.0）与 `LICENSE.BSD-3-Clause`（BSD-3-Clause）双许可，另有 `NOTICE.md`。**独立归档，不并入自写 MIT 内容**。
- 归档文件（4 个源文件 + 两份许可 + NOTICE）：
  - `LICENSE.EPL-2`、`LICENSE.BSD-3-Clause`、`NOTICE.md`
  - `include/liblwm2m.h`：LwM2M 安全模式枚举与引导接口声明（L273-276 为 Security Mode 0～3）
  - `core/bootstrap.c`：客户端发起引导（`prv_requestBootstrap`、`bootstrap_start`、`bootstrap_handleCommand`、`bootstrap_handleFinish`）
  - `core/registration.c`：注册状态机与注册失败后回退引导（`prv_handleRegistrationSequenceFailure` 等）
  - `examples/client/common/object_security.c`：示例 Security Object，说明仅实现了 NoSec 演示对象

### 标准文档

- `文档/rfc7252.txt`：RFC 7252 *The Constrained Application Protocol (CoAP)*，2014-06，来源 <https://www.rfc-editor.org/rfc/rfc7252.txt>。许可：IETF Trust 文档条款（RFC 文本第 63-75 行版权声明，受 BCP 78 与 IETF Trust Legal Provisions 约束）。**独立归档，不并入自写 MIT 内容**。第 9 节为“Securing CoAP”，9.1 为 DTLS-Secured CoAP。
- `文档/LwM2M_Core_V1_1_1.html`：OMA-TS-LightweightM2M_Core-V1_1_1-20190617-A，来源 <https://www.openmobilealliance.org/release/LightweightM2M/V1_1_1-20190617-A/HTML-Version/OMA-TS-LightweightM2M_Core-V1_1_1-20190617-A.html>。许可：Open Mobile Alliance 文档使用条款（HTML 开头声明受 <https://www.omaspecworks.org/about/policies-and-terms-of-use/> 约束，Copyright 2019 Open Mobile Alliance；允许保留版权声明的前提下复制/分发，不得修改）。**独立归档，不并入自写 MIT 内容**。第 6.1 节为 Bootstrap Interface，6.1.5 为 Bootstrap Security，附录 E.1 定义 Security Object 的 Security Mode 0～4。

## 文件与校验

全部归档文件见 `SHA256SUMS.txt`，共 14 个文件，格式为 64 位小写 SHA-256、两个空格、相对本目录路径（UTF-8，LF 换行）。可用 PowerShell 在本目录逐行比对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  $actual = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower()
  "{0}  {1}" -f ($(if ($hash -eq $actual) { 'OK  ' } else { 'FAIL' })), $path
}
```

## 适用条件与缺口

- 仅适用于隔离实验网段或本机回环（`127.0.0.1`、`192.0.2.0/24` 等文档示例地址）的只读观察与源码核对；不得对真实第三方设备或网络发起扫描、探测或写操作。
- Wakaama 仓库默认分支在归档时对应的快照标签为 `snapshot/2026-05-26`，与 LwM2M 1.0/1.1 对象定义的对应关系只按本目录源码文本核对；示例 `object_security.c` 只实现 NoSec，不覆盖 PSK/RPK/Certificate 的完整连接回调。
- LwM2M 1.1.1 Core 规范的第 7 章标题为“Identifiers and Resources”，安全模式枚举位于附录 E.1 Security Object；本批按任务表述将其对应到“§6 引导与 §7 安全模式”并在主文档中注明章节实际位置。
- 未取得 OMA LwM2M Transport 规范 PDF/HTML，传输绑定细节以 RFC 7252 与 Core 规范为准；DTLS 握手未运行验证，Californium 的运行时密码套件集合依赖本机 JCE，未在本机核实。
