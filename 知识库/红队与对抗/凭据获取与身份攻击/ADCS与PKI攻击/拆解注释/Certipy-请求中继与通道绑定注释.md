# Certipy 请求协议、HTTP 中继与通道绑定注释

对应文件：[certipy/lib/req.py](../上游原文/Certipy/certipy/lib/req.py)、[certipy/commands/relay.py](../上游原文/Certipy/certipy/commands/relay.py)、[certipy/lib/channel_binding.py](../上游原文/Certipy/certipy/lib/channel_binding.py)。固定提交 `3ae34426c58d266a1979ff9607514c3d7fe1aa21`，MIT。只抽取注册与中继接口的结构和关键行，不复制实现全文，也不运行这些工具。

## 1. 请求协议的三套实现

`req.py` 同时实现 MS-ICPR RPC、DCOM 和 Web Enrollment。共同的数据结构是 `CertServerRequest`（[req.py:103-168](../上游原文/Certipy/certipy/lib/req.py#L103-L168)）和 `RequestInterface` 抽象（[req.py:222-271](../上游原文/Certipy/certipy/lib/req.py#L222-L271)）；其下是 `DCOMRequestInterface`、`RPCRequestInterface`、`WebRequestInterface`（[req.py:789-1250](../上游原文/Certipy/certipy/lib/req.py#L789-L1250)）。`Request` 类在文件后部统一调用不同接口（[req.py:1251](../上游原文/Certipy/certipy/lib/req.py#L1251)）。

三个连接元数据值得在审计时对上号：

- 接口 UUID `MSRPC_UUID_ICPR` 对应 `91ae6020-9e3c-11cf-8d7c-00aa00c091be` v0.0（[req.py:75](../上游原文/Certipy/certipy/lib/req.py#L75)）；
- 状态处理里 `DISPOSITION_SUCCESS = 3`（[req.py:82](../上游原文/Certipy/certipy/lib/req.py#L82)），成功分支出现在结果分派函数（[req.py:287](../上游原文/Certipy/certipy/lib/req.py#L287)、[req.py:330](../上游原文/Certipy/certipy/lib/req.py#L330)）；
- 请求分派和处理函数：`handle_rpc_retrieve_response()`（[req.py:273](../上游原文/Certipy/certipy/lib/req.py#L273)）、`handle_rpc_request_response()`（[req.py:311](../上游原文/Certipy/certipy/lib/req.py#L311)）、`handle_request_response()`（[req.py:357](../上游原文/Certipy/certipy/lib/req.py#L357)）、`handle_retrieve()`（[req.py:415](../上游原文/Certipy/certipy/lib/req.py#L415)）。

这些函数名显示了协议分叉：请求方可能从 RPC 或 DCOM 的响应结构中取状态，也可能解析 Web 页面。CA 侧日志与网络侧特征也因此不同。

## 2. Web Enrollment 请求与证书下载

`web_request()`（[req.py:507-622](../上游原文/Certipy/certipy/lib/req.py#L507-L622)）和 `web_retrieve()`（[req.py:623-685](../上游原文/Certipy/certipy/lib/req.py#L623-L685)）实现了 Web 路径。与 Certify 的 `SubmitRequest()` 一样，Web Enrollment 的状态是人类可读 HTML，工具需要用正则/字符串匹判断签发、待定、拒绝或错误；不能认为请求返回 200 就等于签发成功。

两个 HTTP 端点需要区分：

- POST `/certsrv/certfnsh.asp`：提交请求并等待 CA 处理；
- GET `/certsrv/certnew.cer?ReqID=...`：按请求号下载证书。
- 模板列举页面 `/certsrv/certrqxt.asp` 在 relay 的 HTTP 客户端中使用（见下）。

Web 路径的核心安全假设是：请求者以 Web 登录状态（通常是 Windows 集成认证）到达 IIS，而 IIS 把该状态传给 CA Enrollment 接口。若认证可以中继且站点没有 EPA/channel binding，攻击者不需要知道密码即可让一个浏览器或服务替自己完成证书请求。

## 3. relay 的 HTTP 客户端：枚举、申请、取回

`ADCSHTTPRelayServer`、`ADCSRPCRelayServer`、`ADCSHTTPAttackClient` 和 `ADCSRPCAttackClient`（[relay.py:68](../上游原文/Certipy/certipy/commands/relay.py#L68)、[relay.py:307](../上游原文/Certipy/certipy/commands/relay.py#L307)、[relay.py:396](../上游原文/Certipy/certipy/commands/relay.py#L396)、[relay.py:606](../上游原文/Certipy/certipy/commands/relay.py#L606)）分别处理 HTTP 与 RPC 中继。这里只拆 HTTP 攻击客户端：

### 3.1 运行分流

`_run()` 先按 `attacked_targets` 去重，再根据 `enum_templates` 走枚举，或按是否存在 `request_id` 走取回/申请（[relay.py:430-455](../上游原文/Certipy/certipy/commands/relay.py#L430-L455)）。这说明工具本身也把“枚举模板”“检索已有请求”“新提交请求”分成不同动作，日志上会对应不同的 `/certsrv` 页面请求。

### 3.2 模板枚举

`_enumerate_templates()`（[relay.py:456-492](../上游原文/Certipy/certipy/commands/relay.py#L456-L492)）GET `/certsrv/certrqxt.asp`，用 BeautifulSoup 查找 `select` 的 `name="lbCertTemplate"`、`id="lbCertTemplateID"`，遍历 `option` 并用 `value.split(";")[1]` 取模板名。页面结构变化、选项值不含分号或内容被脚本生成时，会静默漏掉模板；这不是 LDAP 枚举的替代，只是在“已成功中继认证的 Web 会话”里确认哪个模板可选。

### 3.3 申请与默认模板

`_request_certificate()`（[relay.py:517-595](../上游原文/Certipy/certipy/commands/relay.py#L517-L595)）：

1. 若本地 NTLM 响应没有用户名且未显式给 subject，会因无法构造 CSR 退出（[relay.py:521-531](../上游原文/Certipy/certipy/commands/relay.py#L521-L531)）；
2. 未显式指定模板时，用户名的最后一个字符为 `$` 则选 `Machine`，否则选 `User`（[relay.py:533-536](../上游原文/Certipy/certipy/commands/relay.py#L533-L536)）。机器账号名通常以 `$` 结尾，故这是基于账户类型的默认猜测，不是模板枚举结果；被重命名或目标模板不存在都会失败；
3. 调 `create_csr()`，可设置 `alt_dns`、`alt_upn`、`alt_sid`、`subject`、密钥长度、`application_policies`、`smime`（[relay.py:538-548](../上游原文/Certipy/certipy/commands/relay.py#L538-L548)）；这些替代名只有目标模板允许请求者提供主体时才可能被 CA 采纳；
4. 可选密钥归档：以 `archive_key` 读取 CAX 证书，调 `create_key_archival()` 转换 CSR，再编码为 PKCS7（[relay.py:550-562](../上游原文/Certipy/certipy/commands/relay.py#L550-L562)）；
5. 调 `create_csr_attributes()` 生成模板与替代名属性（[relay.py:566-572](../上游原文/Certipy/certipy/commands/relay.py#L566-L572)），经 `web_request()` 提交，再处理响应（[relay.py:574-593](../上游原文/Certipy/certipy/commands/relay.py#L574-L593)）。

`_retrieve_certificate()`（[relay.py:494-515](../上游原文/Certipy/certipy/commands/relay.py#L494-L515)）走 `web_retrieve()` + `handle_retrieve()`，用于取回之前请求的证书。这里体现的是 Web Enrollment 与 RPC 的差异：Web 端必须序列化请求号并依赖页面；RPC 则直接接收接口响应。

## 4. TCP/TLS channel binding 数据构造

`channel_binding.py` 实现 RFC 5929 `tls-server-end-point` 类型，给 NTLM/Kerberos 的认证绑定提供数据。关键片段（[channel_binding.py:15-60](../上游原文/Certipy/certipy/lib/channel_binding.py#L15-L60)、[channel_binding.py:84-128](../上游原文/Certipy/certipy/lib/channel_binding.py#L84-L128)）：

- `_rfc5929_cert_hash()` 根据证书签名算法选择哈希：MD5 或 SHA1 签名升级为 SHA256；其他算法使用对应签名哈希；RSA-PSS 情况下回退 SHA256。若算法未知则明确报错，而不是猜长度。
- `get_channel_binding_data()` 构造 `b"tls-server-end-point:" + cert_hash`，编码为应用程序数据；随后加长度前缀（little-endian）、8 字节全零的 initiator 地址与 8 字节全零的 acceptor 地址，再对完整输入计算 MD5。
- `get_channel_binding_data_from_response()` 从 httpx 的 SSL 对象取服务端证书 DER（[channel_binding.py:129](../上游原文/Certipy/certipy/lib/channel_binding.py#L129)），`from_ssl_socket` 为原始 ssLSocket 提供入口（[channel_binding.py:172](../上游原文/Certipy/certipy/lib/channel_binding.py#L172)）。

只看端口返回 200/401 无法区分 EPA 是否开启：同一 HTTPS 服务可能允许匿名访问 `/certsrv/`，返回 401 也可能只是服务存在。因此需要真实验证“带 binding 的认证是否成功、无 binding 是否被拒”，这正是 `find.py:check_channel_binding()` 的测试逻辑。网络检测上则可寻找认证协商中的 NTLM 标志与 TLS 服务器证书是否绑定，但 decrypted HTTP 请求需要终端或代理解密，不能仅靠明文抓包看到。

## 5. 失败与观测对应关系

| 失败位置 | 预期现象 | 检测侧线索 |
| --- | --- | --- |
| `_enumerate_templates` 页面结构变更 | 模板列表为空，不提交请求 | `/certsrv/certrqxt.asp` 200 后无后续动作 |
| 默认模板名错误 | 提交失败、访问拒绝或待定 | 4886/4888、Web 错误页、IIS 状态 |
| CSR 名称扩展不被允许 | 签发失败或签发为请求者自身身份 | CA 拒绝原因或证书 SAN 与请求者不一致 |
| 无 EPA/强制绑定失败 | 认证未到 200，仍为 401 | 4624 失败、IIS 401、NTLM 协商后无成功会话 |
| 待审批 CA | 返回 Pending，需管理端操作 | 4886 后无 4887，直到审批 |
| RPC 与 Web 路径混用 | 日志端点与服务协议不匹配 | MS-ICPR 网络流 vs IIS `/certsrv` 日志 |

## 来源与许可

ly4k/Certipy，MIT，提交 `3ae34426c58d266a1979ff9607514c3d7fe1aa21`，取得日期 2026-12-20。原文与 LICENSE 保存在 [上游原文/Certipy](../上游原文/Certipy/README.md)。
