# quic.log

> **note**
> versionadded: 6.1

## Overview

The QUIC protocol integrates encryption, stream multiplexing and flow control at
the transport layer. QUIC uses TLS 1.3 by default. Zeek's QUIC analyzer
provides greater observability into the protocol's TLS handshake.

## Example

An example of a `quic.log`.

```console
zeek@zeek-6.1:~ zeek -C LogAscii::use_json=T -r chromium-115.0.5790.110-api-cirrus-com.pcap
zeek@zeek-6.1:~ jq . quic.log
```

```
{
  "ts": 1692198386.837988,
  "uid": "CA482y1XJVd3d0RYI7",
  "id.orig_h": "82.239.54.117",
  "id.orig_p": 53727,
  "id.resp_h": "110.213.53.115",
  "id.resp_p": 443,
  "version": "1",
  "client_initial_dcid": "95412c47018cdfe8",
  "server_scid": "d5412c47018cdfe8",
  "server_name": "api.cirrus-ci.com",
  "client_protocol": "h3",
  "history": "ISisH"
}
```

`QUIC::Info` provides further details on the current output of the
`quic.log`. Current fields include:

- **version**: A string interpretation of the QUIC version number, usually "1"
  or "quicv2".
- **client_initial_dcid**: When QUIC initiates a connection it uses Random
  Number Generators to create the first Destination Connection ID (DCID). This
  DCID is subsequently used for routing and packet protection by client and
  server.
- **server_scid**: A QUIC-supported server responds to a DCID by selecting a
  Source Connection ID (SCID). This usually occurs within the server’s first
  `INITIAL` packet. This is typically used by the client in subsequent
  packets, although the SCID can change to adapt to new network conditions.
- **client_protocol**: If the `ClientHello` packet is successfully extracted
  and contains the ALPN extension, the extension's first entry is placed in
  `client_protocol`.
- **history**: Provides a history of QUIC protocol activity in a connection,
  similar to the history fields in conn.log and ssh.log. See the
  `QUIC::Info` documentation for details. In the example above,
  the history outlines:
  
  - An initial packet from the client (I) - a new connection
  - An TLS `ClientHello` from the client (S) - the start of a
    TLS handshake
  - An initial packet from the server (i) - an acknowledgement
    from the server of the new connection
  - A TLS ServerHello response from the server (s) - the
    selection of a cipher suite from the options provided by the
    client
  - A handshake packet from the client (H)

## Conclusion

The QUIC analyzer provides some observability into QUIC network traffic,
particularly around connection establishment. Introduced in version 6.1, it's
one of Zeek's newer parsers, so feedback is particularly welcome.


---

## 来源与格式说明

- 标题：quic.log；发布者：The Zeek Project。
- 原文：[logs/quic.rst](../../上游原文/logs/quic.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/logs/quic.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`495df0500a48ff02c499d196c0addc897d7171a031027184af1299781d8f5bda`。
