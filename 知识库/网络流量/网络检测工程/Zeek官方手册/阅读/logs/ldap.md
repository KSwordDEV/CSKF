# ldap.log and ldap_search.log

> **note**
> versionadded: 6.1

The Lightweight Directory Access Protocol (LDAP) is a
widely observed protocol commonly used for authenticating, directory lookups,
centralizing organisational information and accessing client information on
email servers. Accordingly, the protocol attracts significant attention from
those with adversarial intention.

## LDAP Protocol Overview

LDAP communicates using a client-server model. The LDAP server contains the
directory information and the LDAP client performs operations against this
information. This is a quick overview of how the protocol works:

Sessions: An LDAP session begins with a client connecting to an LDAP server,
optionally securing the connection with encryption, and then binding to the
server by providing credentials.

Queries: Clients search for entries in the LDAP directory using LDAP
queries, which consist of a base Distinguished Name (DN), a scope (such
as one level or the entire subtree), and a filter to match entries. Queries
are read only.

Operations: Clients with the correct privileges can perform a variety of
operations; in addition to search, they can add, delete or modify.

Data Format: LDAP data entries are formatted as records consisting of a
DN and a set of attributes. Each attribute has a name and one or more values.

The LDAP analyzer outputs two LDAP related logs. `ldap.log` contains
details about the LDAP session except those related to searches.
`ldap_search.log` contains information related to LDAP searches.

For details on every element of the `ldap.log` and `ldap_search.log`
refer to `LDAP::MessageInfo` and `LDAP::SearchInfo`, respectively.
Below is an inspection of the `ldap.log` and `ldap_search.log` in JSON format.

## `ldap.log`

An example of an `ldap.log`.

```console
zeek@zeek-6.1:~ zeek -C LogAscii::use_json=T LDAP::default_log_search_attributes=T -r ldap-simpleauth.pcap
zeek@zeek-6.1:~ jq . ldap.log
```

```
{
  "ts": 1463256456.051759,
  "uid": "ChD43F3guxAmJ5f2aj",
  "id.orig_h": "10.0.0.1",
  "id.orig_p": 25936,
  "id.resp_h": "10.0.0.2",
  "id.resp_p": 3268,
  "message_id": 3,
  "version": 3,
  "opcode": "bind simple",
  "result": "success",
  "object": "CN=xxxxxxxx,OU=Users,OU=Accounts,DC=xx,DC=xxx,DC=xxxxx,DC=net",
  "argument": "REDACTED"
}
```

## `ldap_search.log`

An example of an `ldap_search.log`. Note the default for
`LDAP::default_log_search_attributes` is F, excluding attributes
from the log.

```console
zeek@zeek-6.1:~ zeek -C LogAscii::use_json=T LDAP::default_log_search_attributes=T -r ldap-simpleauth.pcap
zeek@zeek-6.1:~ jq . ldap_search.log
```

```
{
  "ts": 1463256456.047579,
  "uid": "CAOF1l3FR8UzQ7mIb8",
  "id.orig_h": "10.0.0.1",
  "id.orig_p": 25936,
  "id.resp_h": "10.0.0.2",
  "id.resp_p": 3268,
  "message_id": 2,
  "scope": "tree",
  "deref_aliases": "always",
  "base_object": "DC=xx,DC=xxx,DC=xxxxx,DC=net",
  "result_count": 1,
  "result": "success",
  "filter": "(&(objectclass=*)(sAMAccountName=xxxxxxxx))",
  "attributes": [
    "sAMAccountName"
  ]
}
```

## StartTLS

> **note**
> versionadded: 7.0

Zeek's LDAP analyzer supports the
[extended StartTLS](https://datatracker.ietf.org/doc/html/rfc4511#section-4.14)
operation, handing off analysis to Zeek's TLS analyzer. The following shows an
example `ldap.log` entry for the StartTLS request.

```console
$ zeek -C LogAscii::use_json=T -r ldap-starttls.pcap
$ jq < ldap.log
{
  "ts": 1721218680.158341,
  "uid": "CW0qzo9A3QsrCWL4k",
  "id.orig_h": "127.0.0.1",
  "id.orig_p": 45936,
  "id.resp_h": "127.0.1.1",
  "id.resp_p": 389,
  "message_id": 1,
  "opcode": "extended",
  "result": "success",
  "object": "1.3.6.1.4.1.1466.20037 (StartTLS)"
}
```

The `conn.log`'s history field will contain `ssl` and `ldap` in
the `service` field.

## Conclusion

The Zeek LDAP logs provide additional insights that help improve observability
into this protocol.


---

## 来源与格式说明

- 标题：ldap.log and ldap_search.log；发布者：The Zeek Project。
- 原文：[logs/ldap.rst](../../上游原文/logs/ldap.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/logs/ldap.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`1c8b81cac581cf9ad8b675bfe20795d199a8820ddf39b7ef516e315234466d9c`。
