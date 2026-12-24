# 应用安全标准目录与命令卡映射：WSTG、ASVS 5.0、API Top10 2023、LLM Top10 2025、MASVS 8 组（R-FRM-05）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-FRM-05` 行，补「WSTG 12 类、ASVS 5.0 17 章、API Top10 2023、LLM Top10 2025、MASVS 8 组的索引与到本库命令卡的映射」。五项标准分别覆盖 Web 应用测试过程（WSTG）、Web 应用与服务的验证要求（ASVS）、API 风险排序（API Top10）、大模型应用风险（LLM Top10）与移动应用核验控制（MASVS）。本文给出逐章/逐类/逐组索引及本库已有命令卡落点，不重复抄录标准正文，也不写真实目标、凭据或 C2 地址；示例占位符统一为 `<TARGET_IP>`、`<DOMAIN>`、`<URI>`、`<USER>`，示例网段仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`。证据状态：**静态摘录**（五份 OWASP 固定版本源文件逐条核对）。

## 2. 机制与材料拆解

### 2.1 WSTG 12 类（OWASP Web Security Testing Guide v4.2）

上游 [WSTG/document/README.md](上游原文/WSTG/document/README.md) 与 [4-Web_Application_Security_Testing/README.md](上游原文/WSTG/document/4-Web_Application_Security_Testing/README.md) 定义第 4 章 12 个测试类别（4.1–4.12），许可见 [WSTG/LICENSE](上游原文/WSTG/LICENSE)（CC BY-SA 4.0）。

| 类别 | 名称 | 本库命令卡/正文落点 |
| --- | --- | --- |
| WSTG-INFO（4.1） | Information Gathering | [手工指纹.md](../../../Web安全/操作命令卡/手工指纹.md)、[敏感文件发现.md](../../../Web安全/操作命令卡/敏感文件发现.md)、[中间件版本线索.md](../../../Web安全/操作命令卡/中间件版本线索.md) |
| WSTG-CONF（4.2） | Configuration and Deployment Management Testing | [管理后台线索.md](../../../Web安全/操作命令卡/Web命令卡/管理后台线索.md)、[主机与转发头.md](../../../Web安全/操作命令卡/Web命令卡/主机与转发头.md)、[源站暴露与WAF绕过观测.md](../../../Web安全/防守检查命令卡/源站暴露与WAF绕过观测.md) |
| WSTG-IDNT（4.3） | Identity Management Testing | [登录与恢复](../../../Web安全/登录与恢复/README.md)、[登录口测试.md](../../../Web安全/操作命令卡/登录口测试.md) |
| WSTG-ATHN（4.4） | Authentication Testing | [登录口测试.md](../../../Web安全/操作命令卡/登录口测试.md)、[curl认证与Cookie.md](../../../Web安全/操作命令卡/curl认证与Cookie.md)、[JWT测试.md](../../../Web安全/操作命令卡/Web命令卡/JWT测试.md) |
| WSTG-ATHZ（4.5） | Authorization Testing | [对象权限](../../../Web安全/对象权限/README.md)、[路径规范化.md](../../../Web安全/操作命令卡/Web命令卡/路径规范化.md) |
| WSTG-SESS（4.6） | Session Management Testing | [Cookie与会话](../../../Web安全/Cookie与会话/README.md)、[curl认证与Cookie.md](../../../Web安全/操作命令卡/curl认证与Cookie.md) |
| WSTG-INPV（4.7） | Input Validation Testing | [XSS探测.md](../../../Web安全/操作命令卡/Web命令卡/XSS探测.md)、[SQL注入与参数绑定](../../../Web安全/SQL注入与参数绑定/README.md)、[SSTI探测.md](../../../Web安全/操作命令卡/Web命令卡/SSTI探测.md)、[XXE探测.md](../../../Web安全/操作命令卡/Web命令卡/XXE探测.md) |
| WSTG-ERRH（4.8） | Testing for Error Handling | [错误处理](../../../Web安全/机制与测试教程/README.md)（按目录核对）、[敏感文件发现.md](../../../Web安全/操作命令卡/敏感文件发现.md) |
| WSTG-CRYP（4.9） | Testing for Weak Cryptography | [TLS与证书](../../../Web安全/TLS与证书/README.md)、[curl代理与TLS.md](../../../Web安全/操作命令卡/Web命令卡/curl代理与TLS.md) |
| WSTG-BUSL（4.10） | Business Logic Testing | [业务逻辑](../../../Web安全/业务逻辑/README.md)、[业务逻辑与支付幂等.md](../../../Web安全/防守检查命令卡/业务逻辑与支付幂等.md) |
| WSTG-CLNT（4.11） | Client-Side Testing | [XSS上下文.md](../../../Web安全/操作命令卡/Web命令卡/XSS上下文.md)、[浏览器边界](../../../Web安全/浏览器边界/README.md) |
| WSTG-APIT（4.12） | API Testing | [API端点发现.md](../../../Web安全/操作命令卡/Web命令卡/API端点发现.md)、[GraphQL探测.md](../../../Web安全/操作命令卡/Web命令卡/GraphQL探测.md)、[WebSocket测试.md](../../../Web安全/操作命令卡/Web命令卡/WebSocket测试.md) |

### 2.2 ASVS 5.0（17 章，v5.0.0 / May 2025）

上游 [0x01-Frontispiece.md](上游原文/ASVS/5.0/en/0x01-Frontispiece.md) 原文：「Version 5.0.0, May 2025」；[0x03-What-is-the-ASVS.md](上游原文/ASVS/5.0/en/0x03-What-is-the-ASVS.md) 原文：「The Application Security Verification Standard (ASVS) defines security requirements for web applications and services」，并指出「ASVS does not prescribe development lifecycle activities or dictate how the application should be built via a CI/CD pipeline; instead, it specifies the security outcomes that must be achieved within the product itself.」许可见 [LICENSE.md](上游原文/ASVS/LICENSE.md)（CC BY-SA 4.0）。

V1–V17 章节及本库落点：

| 章 | 原文文件 / 标题 | 本库落点 |
| --- | --- | --- |
| V1 | `0x10-V1-Encoding-and-Sanitization.md` Encoding and Sanitization | [输入处理](../../../Web安全/输入处理/README.md)、[XSS与输出编码](../../../Web安全/XSS与输出编码/README.md) |
| V2 | `0x11-V2-Validation-and-Business-Logic.md` Validation and Business Logic | [业务逻辑](../../../Web安全/业务逻辑/README.md)、[参数枚举.md](../../../Web安全/操作命令卡/Web命令卡/参数枚举.md) |
| V3 | `0x12-V3-Web-Frontend-Security.md` Web Frontend Security | [浏览器边界](../../../Web安全/浏览器边界/README.md)、[DOM数据流与输出上下文](../../../Web安全/DOM数据流与输出上下文/README.md) |
| V4 | `0x13-V4-API-and-Web-Service.md` API and Web Service | [REST接口](../../../Web安全/REST接口/README.md)、[API端点发现.md](../../../Web安全/操作命令卡/Web命令卡/API端点发现.md) |
| V5 | `0x14-V5-File-Handling.md` File Handling | [文件上传.md](../../../Web安全/操作命令卡/文件上传.md)、[文件包含.md](../../../Web安全/操作命令卡/Web命令卡/文件包含.md) |
| V6 | `0x15-V6-Authentication.md` Authentication | [登录口测试.md](../../../Web安全/操作命令卡/登录口测试.md)、[多因素认证](../../../Web安全/多因素认证/README.md) |
| V7 | `0x16-V7-Session-Management.md` Session Management | [Cookie与会话](../../../Web安全/Cookie与会话/README.md) |
| V8 | `0x17-V8-Authorization.md` Authorization | [对象权限](../../../Web安全/对象权限/README.md)、[多租户隔离](../../../Web安全/多租户隔离/README.md) |
| V9 | `0x18-V9-Self-contained-Tokens.md` Self-contained Tokens | [JWT安全集成](../../../Web安全/JWT安全集成/README.md)、[JWT测试.md](../../../Web安全/操作命令卡/Web命令卡/JWT测试.md) |
| V10 | `0x19-V10-OAuth-and-OIDC.md` OAuth and OIDC | [OAuth与OIDC](../../../Web安全/OAuth与OIDC/README.md)、[OAuth与OIDC检查.md](../../../Web安全/操作命令卡/Web命令卡/OAuth与OIDC检查.md) |
| V11 | `0x20-V11-Cryptography.md` Cryptography | [密码学基础](../../../安全开发/密码学基础/README.md) |
| V12 | `0x21-V12-Secure-Communication.md` Secure Communication | [TLS与证书](../../../Web安全/TLS与证书/README.md)、[HSTS/响应头](../../../Web安全/安全响应头/README.md) |
| V13 | `0x22-V13-Configuration.md` Configuration | [安全响应头](../../../Web安全/安全响应头/README.md)、[WAF与CRS](../../../Web安全/WAF与CRS/README.md) |
| V14 | `0x23-V14-Data-Protection.md` Data Protection | [数据库](../../../数据库/README.md)、[源站暴露与WAF绕过观测.md](../../../Web安全/防守检查命令卡/源站暴露与WAF绕过观测.md) |
| V15 | `0x24-V15-Secure-Coding-and-Architecture.md` Secure Coding and Architecture | [安全开发/应用安全工程](../../../安全开发/应用安全工程/README.md) |
| V16 | `0x25-V16-Security-Logging-and-Error-Handling.md` Security Logging and Error Handling | [日志与追踪](../../../Web安全/日志与追踪/README.md) |
| V17 | `0x26-V17-WebRTC.md` WebRTC | 库内 WebRTC 专项卡待补；可先按 [WebSocket测试.md](../../../Web安全/操作命令卡/Web命令卡/WebSocket测试.md) 核对实时通信边界 |

### 2.3 API Security Top 10 2023（API1:2023–API10:2023）

上游 [editions/2023/en/0x11-t10.md](上游原文/API-Security/editions/2023/en/0x11-t10.md) 列全 10 项，[0x10-api-security-risks.md](上游原文/API-Security/editions/2023/en/0x10-api-security-risks.md) 说明评分采用 OWASP Risk Rating Methodology 且「Since this edition is not data-driven, prevalence results from a consensus among the team members.」许可见 [LICENSE](上游原文/API-Security/LICENSE)（CC BY-SA 4.0）。

| 风险 | 标题 | 本库命令卡/正文落点 |
| --- | --- | --- |
| API1:2023 | Broken Object Level Authorization | [对象权限](../../../Web安全/对象权限/README.md)、[参数枚举.md](../../../Web安全/操作命令卡/Web命令卡/参数枚举.md) |
| API2:2023 | Broken Authentication | [JWT测试.md](../../../Web安全/操作命令卡/Web命令卡/JWT测试.md)、[登录口测试.md](../../../Web安全/操作命令卡/登录口测试.md) |
| API3:2023 | Broken Object Property Level Authorization | [对象权限](../../../Web安全/对象权限/README.md)、[参数枚举.md](../../../Web安全/操作命令卡/Web命令卡/参数枚举.md) |
| API4:2023 | Unrestricted Resource Consumption | [限流与资源配额](../../../Web安全/限流与资源配额/README.md)、[GraphQL探测.md](../../../Web安全/操作命令卡/Web命令卡/GraphQL探测.md) |
| API5:2023 | Broken Function Level Authorization | [对象权限](../../../Web安全/对象权限/README.md)、[HTTP方法枚举.md](../../../Web安全/操作命令卡/HTTP方法枚举.md) |
| API6:2023 | Unrestricted Access to Sensitive Business Flows | [业务逻辑](../../../Web安全/业务逻辑/README.md)、[限流验证码OTP绕过检测.md](../../../Web安全/防守检查命令卡/限流验证码OTP绕过检测.md) |
| API7:2023 | Server Side Request Forgery | [SSRF探测.md](../../../Web安全/操作命令卡/Web命令卡/SSRF探测.md)、[SSRF与出口控制](../../../Web安全/SSRF与出口控制/README.md) |
| API8:2023 | Security Misconfiguration | [中间件版本线索.md](../../../Web安全/操作命令卡/中间件版本线索.md)、[API端点发现.md](../../../Web安全/操作命令卡/Web命令卡/API端点发现.md) |
| API9:2023 | Improper Inventory Management | [API端点发现.md](../../../Web安全/操作命令卡/Web命令卡/API端点发现.md)、[手工指纹.md](../../../Web安全/操作命令卡/手工指纹.md) |
| API10:2023 | Unsafe Consumption of APIs | [SSRF探测.md](../../../Web安全/操作命令卡/Web命令卡/SSRF探测.md)、[供应链](../../../供应链/README.md) |

### 2.4 LLM Top 10 2025（LLM01:2025–LLM10:2025）

上游 [2_0_vulns/](上游原文/LLM-Top10/2_0_vulns/) 保留 2025 版 10 项条目；[LLM01_PromptInjection.md](上游原文/LLM-Top10/2_0_vulns/LLM01_PromptInjection.md) 原文：「A Prompt Injection Vulnerability occurs when user prompts alter the LLM's behavior or output in unintended ways.」许可见 [LICENSE.md](上游原文/LLM-Top10/LICENSE.md)（CC BY-SA 4.0）。注意该仓库 [index.md](上游原文/LLM-Top10/index.md) 已标注为历史归档，当前活跃版本为 2026 年 OWASP GenAI LLM Top 10；本文按 `R-FRM-05` 要求索引 2025 版。

| 风险 | 标题 | 本库命令卡/正文落点 |
| --- | --- | --- |
| LLM01:2025 | Prompt Injection | [提示注入测试.md](../../../AI应用/操作命令卡/提示注入测试.md)、[数据流检查.md](../../../AI应用/操作命令卡/数据流检查.md) |
| LLM02:2025 | Sensitive Information Disclosure | [输出验证.md](../../../AI应用/操作命令卡/输出验证.md)、[RAG隔离检查.md](../../../AI应用/操作命令卡/RAG隔离检查.md) |
| LLM03:2025 | Supply Chain | [模型API测试.md](../../../AI应用/操作命令卡/模型API测试.md)、[供应链](../../../供应链/README.md) |
| LLM04:2025 | Data and Model Poisoning | [向量库检查.md](../../../AI应用/操作命令卡/向量库检查.md)、[模型隐私与窃取](../../../AI应用/模型隐私与窃取/README.md) |
| LLM05:2025 | Improper Output Handling | [输出验证.md](../../../AI应用/操作命令卡/输出验证.md)、[XSS与输出编码](../../../Web安全/XSS与输出编码/README.md) |
| LLM06:2025 | Excessive Agency | [工具调用日志.md](../../../AI应用/操作命令卡/工具调用日志.md)、[MCP审计.md](../../../AI应用/操作命令卡/MCP审计.md) |
| LLM07:2025 | System Prompt Leakage | [提示注入测试.md](../../../AI应用/操作命令卡/提示注入测试.md)、[输出验证.md](../../../AI应用/操作命令卡/输出验证.md) |
| LLM08:2025 | Vector and Embedding Weaknesses | [向量库检查.md](../../../AI应用/操作命令卡/向量库检查.md)、[RAG隔离检查.md](../../../AI应用/操作命令卡/RAG隔离检查.md) |
| LLM09:2025 | Misinformation | [输出验证.md](../../../AI应用/操作命令卡/输出验证.md)、[AI攻击检测.md](../../../AI应用/检查卡/AI攻击检测.md) |
| LLM10:2025 | Unbounded Consumption | [模型API测试.md](../../../AI应用/操作命令卡/模型API测试.md)、[限流与资源配额](../../../Web安全/限流与资源配额/README.md) |

### 2.5 MASVS 8 组（v2.1.0）

上游 `controls/` 与 `Document/`（[05-MASVS-STORAGE.md](上游原文/MASVS/Document/05-MASVS-STORAGE.md) 等）对应 8 组，许可见 [License.md](上游原文/MASVS/License.md)（CC BY-SA 4.0）。原文定位：「Mobile applications handle a wide variety of sensitive data ... that often need to be stored locally.」

| 组 | 原文目录 | 本库命令卡/正文落点 |
| --- | --- | --- |
| MASVS-STORAGE | `Document/05-MASVS-STORAGE.md` | [本地存储.md](../../../移动安全/操作命令卡/移动命令卡/本地存储.md) |
| MASVS-CRYPTO | `Document/06-MASVS-CRYPTO.md` | [证书固定.md](../../../移动安全/操作命令卡/移动命令卡/证书固定.md)、[密码学基础](../../../安全开发/密码学基础/README.md) |
| MASVS-AUTH | `Document/07-MASVS-AUTH.md`、`controls/MASVS-AUTH-1.md` | [移动抓包.md](../../../移动安全/操作命令卡/移动命令卡/移动抓包.md)、[APK分析.md](../../../移动安全/操作命令卡/移动命令卡/APK分析.md) |
| MASVS-NETWORK | `Document/08-MASVS-NETWORK.md` | [移动抓包.md](../../../移动安全/操作命令卡/移动命令卡/移动抓包.md)、[证书固定.md](../../../移动安全/操作命令卡/移动命令卡/证书固定.md) |
| MASVS-PLATFORM | `Document/09-MASVS-PLATFORM.md` | [组件与权限.md](../../../移动安全/操作命令卡/移动命令卡/组件与权限.md)、[WebView与深链接.md](../../../移动安全/操作命令卡/移动命令卡/WebView与深链接.md) |
| MASVS-CODE | `Document/10-MASVS-CODE.md` | [反编译与字符串.md](../../../移动安全/操作命令卡/移动命令卡/反编译与字符串.md)、[更新与分发.md](../../../移动安全/操作命令卡/移动命令卡/更新与分发.md) |
| MASVS-RESILIENCE | `Document/11-MASVS-RESILIENCE.md` | [objection.md](../../../移动安全/操作命令卡/移动命令卡/objection.md)、[iOS动态分析.md](../../../移动安全/操作命令卡/移动命令卡/iOS动态分析.md) |
| MASVS-PRIVACY | `Document/12-MASVS-PRIVACY.md` | [本地存储.md](../../../移动安全/操作命令卡/移动命令卡/本地存储.md)、[组件与权限.md](../../../移动安全/操作命令卡/移动命令卡/组件与权限.md) |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 标准版本混淆 | 上游 commit/tag、WSTG v4.2 / ASVS 5.0.0 / API 2023 / LLM 2025 / MASVS 2.1.0 标注 | LLM Top10 已迁至 2026 版、ASVS 5.0 较 4.0 章节重排；写卡前先核对所用版本，不以旧编号冒充新编号 |
| 目录与 API 覆盖 | API 网关请求日志（`<URI>`、方法、状态码、对象 ID）、开放 API 清单、废弃版本存活记录 | 合法批量作业与爬虫会产生同类枚举序列；按调用方身份、速率与对象访问基线去噪 |
| 授权与对象级越权 | 认证与授权决策日志、租户/用户 ID 关联、响应差异 | 单纯 403/404 差异不能证明越权；须在授权范围内用不同权限账号对照，且不得读取真实他人数据 |
| 输入与输出处理 | WAF/应用日志、模板渲染与编码位置、CSP 与响应头、SSRF 出口代理日志 | 防护层（WAF/代理）与代码层控制须分别核对；ASVS §Scope 允许将特定 WAF 控制计入应用，但 DNS/备份等外部过程不计入 |
| LLM 工具调用与数据面 | 提示与工具调用审计日志、RAG 检索命中、向量库访问、输出校验与配额记录 | 模型拒答不等于风险消失；提示注入测试须用隔离数据与占位符，防止真实敏感信息进入上下文 |
| 移动端本地与传输 | 应用沙箱文件、Keystore/Keychain 使用、证书固定与代理抓包结果、权限清单 | 越狱/模拟器环境会改变证书校验与存储行为；核对真机与模拟器差异，避免把环境特性当成应用缺陷 |
| ATT&CK 映射 | 仅按已验证的利用后动作映射 | 五项应用安全标准均非 ATT&CK 技术清单；具体战术/技术 ID **写卡时核对** 对应 ATT&CK 版本 |

## 4. 来源与许可

- **证据状态**：`静态摘录`（五项 OWASP 固定版本源文件逐章/逐项核对）。取得时间均为 2026-12-24。
- **WSTG**：`OWASP/wstg` 标签 `v4.2` / 提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`，<https://github.com/OWASP/wstg>，许可 CC BY-SA 4.0（[LICENSE](上游原文/WSTG/LICENSE)），**独立归档，不并入自写 MIT 内容**。
- **ASVS**：`OWASP/ASVS` 标签 `v5.0.0_release` / 提交 `5cf9b032440be53ce345ab3c130fda46ba1ce7a2`，<https://github.com/OWASP/ASVS>，许可 CC BY-SA 4.0（[LICENSE.md](上游原文/ASVS/LICENSE.md)），**独立归档，不并入自写 MIT 内容**。
- **API Security Top 10 2023**：`OWASP/API-Security` 提交 `33cea37b2ffde3e2e62f6b5d79a029a22a846633`（无 tag），<https://github.com/OWASP/API-Security>，许可 CC BY-SA 4.0（[LICENSE](上游原文/API-Security/LICENSE)），**独立归档，不并入自写 MIT 内容**。
- **LLM Top 10 2025**：`OWASP/www-project-top-10-for-large-language-model-applications` 提交 `99f4395589bdbd120ae961f9cd179e79d7f9b27f`（无 tag，当前为历史归档），<https://github.com/OWASP/www-project-top-10-for-large-language-model-applications>，许可 CC BY-SA 4.0（[LICENSE.md](上游原文/LLM-Top10/LICENSE.md)），**独立归档，不并入自写 MIT 内容**。
- **MASVS**：`OWASP/masvs` 标签 `v2.1.0` / 提交 `8e133d09f4140518ed04cc254b18be9ff4990ffc`，<https://github.com/OWASP/masvs>，许可 CC BY-SA 4.0（[License.md](上游原文/MASVS/License.md)），**独立归档，不并入自写 MIT 内容**。
- **本项目补写**：五项标准的索引表与到本库命令卡的映射为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于离线检索与授权测试选卡；WSTG/ASVS/API/LLM/MASVS 均为 CC BY-SA 4.0，摘录与再分发须保留署名与相同方式共享要求；上游校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相关入口：[红队与对抗](../../../README.md)、[模型映射.md](../模型对照/模型映射.md)、[能力体系/README.md](../能力体系/README.md)、[Web安全/操作命令卡/README.md](../../../Web安全/操作命令卡/README.md)。
