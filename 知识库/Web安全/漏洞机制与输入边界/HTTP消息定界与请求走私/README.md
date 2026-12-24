# HTTP 消息定界与请求走私

本专题拆解 HTTP/1.1 如何判断一条请求在哪里结束，以及前端代理、WAF、负载均衡与应用服务器对这一判断不一致时，如何形成请求走私。规范基线为 **RFC 9112**（HTTP/1.1），实现对照选取 Node.js 使用的 **llhttp** 与 Python 的 **h11** 两个固定提交，逐段核对 `Content-Length`、`Transfer-Encoding`、重复头、块编码与连接复用的处理差异，并给出可复现的本地解析器对照实验和检测映射。

重点不是记忆某一组走私载荷，而是回答三个问题：这条字节流由哪一层切分成几条消息；切分结果在转发链上是否保持一致；后一条消息继承了哪一份连接、认证与缓存上下文。

## 阅读导航

| 文档 | 内容重点 |
| --- | --- |
| [机制与源码拆解](机制与源码拆解.md) | RFC 9112 定界规则、llhttp 与 h11 的头部和 body 判定、CL.TE/TE.CL/TE.TE/CL.0 的形成条件、本地对照实验、修复与验证 |
| [拆解注释索引](拆解注释/README.md) | 四篇逐段中文源码拆解入口，均标注原文件、固定提交与行范围 |
| [llhttp 头部冲突与定界](拆解注释/llhttp-头部冲突与定界-http_ts与http_c拆解.md) | `Content-Length` 与 `Transfer-Encoding` 同现、重复 CL、TE 词法、headers complete 后的 body 分支 |
| [llhttp 执行与 EOF](拆解注释/llhttp-执行与EOF-api拆解.md) | `llhttp_execute`、`llhttp_finish`、EOF 状态与 keep-alive 判定 |
| [h11 读取定界](拆解注释/h11-读取定界-_readers拆解.md) | `ContentLengthReader`、`ChunkedReader`、`Http10Reader` 与 `READERS` 分派 |
| [h11 帧选择与连接复用](拆解注释/h11-帧选择与连接复用-_connection与_headers拆解.md) | `_body_framing` 的优先级、头部规范化、`start_next_cycle` 与接收缓冲 |
| [检测映射](检测映射.md) | 代理/WAF/IDS/Zeek/Suricata 的观测字段、判据、盲区与验证方法 |
| [本地对照实验](实验/README.md) | 三组复现脚本、环境、预期结果与证据边界 |
| [上游原文清单](上游原文/README.md) | RFC 9112、llhttp 与 h11 固定提交文件、许可与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt) |
| [来源说明](../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md) | 来源登记、许可边界、证据状态与已知缺口 |

## 证据状态

- **原文已存**：RFC 9112 正式文本，llhttp 提交 `485eb19ecd469c37e40e3d5ae444415c7c4b2eae`，h11 提交 `db194cfc436a6f803cc5f0640029f5453d025f0e`；逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **静态核对**：RFC 条款、两个实现的头部处理、body 定界、EOF 与连接复用路径均已对照归档源码；行号以归档文件为准。
- **本地解析器对照**：在 WSL Ubuntu 24.04.4（内核 6.18.58.1）、Node.js 18.19.1（llhttp 6.1.0）、Python 3.12.3、h11 0.16.0+dev 的 `127.0.0.1` 隔离环境中，对同一组原始请求逐条比较事件与状态码；实验脚本见 [实验](实验/README.md)，本次原始输出保存在本地 `work/http-framing/lab-20261222/raw/`，未提交。
- **未做**：未部署真实反向代理、CDN、WAF 或应用服务器组合，未对任何外部目标发送请求，未运行 IDS 规则命中测试，未验证 HTTP/2 降级、obs-fold、chunk 扩展与 trailer 的产品差异。这些内容只按规范和源码做静态说明，不标作实测结论。

## 关联库内目录

- [Web安全](../README.md)
- [代理与请求解析](../../代理与请求解析/README.md)
- [HTTP 协议](../../../网络流量/HTTP协议/README.md)
- [网络检测与协议日志](../../../检测响应/检测工程与证据/网络检测与协议日志/README.md)
- [Suricata 流量检测](../../../网络流量/Suricata流量检测/README.md)
- [Zeek 日志](../../../网络流量/Zeek日志/README.md)
- [Web 漏洞载荷与边界示例：Request Smuggling](../Web漏洞载荷与边界示例/Request%20Smuggling/README.md)

## 来源与许可

| 来源 | 版本 / 固定提交 | 许可 | 归档路径 |
| --- | --- | --- | --- |
| IETF / RFC Editor | RFC 9112（2022-06） | IETF Trust 文档条款（RFC 内版权声明） | `上游原文/RFC/rfc9112.txt` |
| Node.js llhttp | `485eb19ecd469c37e40e3d5ae444415c7c4b2eae`（2026-12-21） | MIT | `上游原文/llhttp/` |
| python-hyper/h11 | `db194cfc436a6f803cc5f0640029f5453d025f0e`（2026-12-16） | MIT | `上游原文/h11/` |

本专题中文说明、源码注释与实验脚本为本站补写，按项目原创内容许可（MIT）使用；上游文件保持原许可与原字节。出处、取得方式与未覆盖范围见 [来源说明](../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md)。
<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [实验/](实验/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
