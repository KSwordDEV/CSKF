# HTTP 消息定界与请求走私：来源说明

本说明对应专题 [HTTP 消息定界与请求走私](../../../Web安全/漏洞机制与输入边界/HTTP消息定界与请求走私/README.md)，归档与整理日期为 **2026-12-22**。本专题只保存公开的 IETF RFC 文本与两个开源 HTTP/1.1 解析器的固定提交文件，以及本库补写的中文拆解、检测映射与本地对照实验摘要；未保存任何真实流量、Cookie、令牌、代理配置或站点数据。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定版本 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | ---: |
| IETF / RFC Editor | `https://www.rfc-editor.org/rfc/rfc9112.txt` | RFC 9112（2022-06） | IETF Trust 文档条款（RFC 内版权声明） | 1 |
| Node.js | <https://github.com/nodejs/llhttp> | `485eb19ecd469c37e40e3d5ae444415c7c4b2eae`（2026-12-21T09:03:27Z） | MIT（随附 `LICENSE`） | 8 |
| python-hyper | <https://github.com/python-hyper/h11> | `db194cfc436a6f803cc5f0640029f5453d025f0e`（2026-12-16T07:38:18Z） | MIT（随附 `LICENSE.txt`） | 14 |

合计 23 个文件、339,466 字节；逐文件 SHA-256 见 [SHA256SUMS.txt](../../../Web安全/漏洞机制与输入边界/HTTP消息定界与请求走私/上游原文/SHA256SUMS.txt)，逐文件字节与角色见 [上游原文清单](../../../Web安全/漏洞机制与输入边界/HTTP消息定界与请求走私/上游原文/README.md)。许可原文随上游一并保存：RFC 文本内保留 IETF Trust 版权声明段；llhttp 保留 `LICENSE`（MIT，Copyright (c) 2018 Fedor Indutny），h11 保留 `LICENSE.txt`（MIT，Copyright (c) 2016 Nathaniel J. Smith）。

## 2. 取得方式与校验

- RFC 9112 从 `rfc-editor.org` 对应 `.txt` 路径直接下载，未改写、未转换行尾；版本由 RFC 编号与发布日期固定，不存在 Git 提交。
- llhttp 与 h11 用 `git fetch --depth 1 origin <固定提交>` 取得对应提交，再复制选定文件；每个文件用 `git hash-object` 与 `git rev-parse <提交>:<路径>` 比对，23 个文件全部一致。
- 复制后重新计算 SHA-256，写入 `SHA256SUMS.txt`；未使用 GitHub REST contents API，也未对上游文件做编码转换或注释。
- 归档范围：llhttp 的许可、README、`package.json`、`http.ts`、`constants.ts`、`api.c`、`api.h`、`http.c`；h11 的许可、README、`setup.py` 与 `h11/` 下的 `__init__.py`、`_abnf.py`、`_connection.py`、`_events.py`、`_headers.py`、`_readers.py`、`_receivebuffer.py`、`_state.py`、`_util.py`、`_version.py`、`_writers.py`。未收测试、生成文件、示例、fuzz 语料与文档源文件。

## 3. 加工说明与证据状态

- **原文**：原样保存，不改写、不重排、不加注释；RFC 为 RFC Editor 正式文本，llhttp/h11 文件为上游原始字节。
- **自写内容**：专题 `README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 下索引与 4 篇拆解（llhttp 头部与定界、llhttp 执行与 EOF、h11 读取定界、h11 帧选择与连接复用），以及本地实验脚本与结果摘要。文中代码引用与行号均对应归档文件，未修改上游代码。
- **证据状态**：
  - **静态核对**：RFC 9112 条款、llhttp 与 h11 的头部处理、body 定界、EOF 与 keep-alive 路径。
  - **本地解析器对照**：2026-12-22 在 WSL Ubuntu 24.04.4（内核 `6.18.58.1-microsoft-standard-WSL2`）上，用 Node.js 18.19.1（内置 llhttp 6.1.0）与 Python 3.12.3 + h11 `0.16.0+dev`（归档提交源码）在 `127.0.0.1:18080` 运行九组原始请求，比较状态码与事件序列；原始输出保存在本地 `work/http-framing/lab-20261222/raw/`，未提交。
  - **未做**：未部署真实反向代理、CDN、WAF、负载均衡或应用服务器组合；未对任何外部目标发送请求；未运行 Suricata/Zeek 规则命中测试；未验证 HTTP/2 降级、obs-fold、chunk 扩展、trailer、TLS 终结与缓存键。相关描述只按规范和源码做静态说明，不标作实测结论。

## 4. 已知缺口与未覆盖范围

- 未归档 RFC 9110（HTTP 语义）、RFC 9113（HTTP/2）与 RFC 9114（HTTP/3）；HTTP/2 降级与 H2.CL/H2.TE 只在正文中作为范围说明，未做实验。
- 未归档 nginx、Apache HTTP Server、HAProxy、Envoy、Go `net/http`、Undertow、Tomcat 等实现的源码，也未比较它们的解析差异；本专题只对照 llhttp 与 h11 两个实现。
- 未覆盖 obs-fold、chunk 扩展、chunk trailer、超长 chunk-size、重复 `Host`、多值 `Connection`、`Upgrade`/`CONNECT` 隧道等边界；这些是后续实验项。
- 未测试 WAF、CDN、连接池、HTTP/2 网关、TLS 终结器对头部的规范化与重写；真实链路的行为可能与本地解析器对照不同。
- Node.js 18.19.1 自带 llhttp 6.1.0，归档的 llhttp HEAD 为 2026-12-21 提交；源码注释以归档 HEAD 为准，行为矩阵只代表 Node 18 的 6.1.0。两者在 CL+TE、重复 CL 的拒绝方向上一致，但错误码与边界条件可能随版本变化。
- 未运行模糊测试、差分测试或大规模语料；九组用例是定向构造，不构成覆盖率证明。

## 5. 许可与再分发

- RFC 9112 文本按 RFC 内 IETF Trust 文档条款使用；再分发时保留版权声明与 RFC 编号。
- llhttp 与 h11 均为 MIT；再分发时保留各自 `LICENSE`/`LICENSE.txt` 与版权声明。
- 本专题中文说明、源码注释、检测映射与实验脚本为本站补写，按项目原创内容许可（MIT）使用；引用上游代码的片段保持原许可，不改变其条款。
- 未保存或再分发任何真实凭据、访问令牌、个人数据或生产日志；本地实验只使用虚构主机名 `lab`、路径与占位值。
