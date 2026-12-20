# postgresql.log

> **note**
> versionadded: 7.1

## Overview

Zeek contains a basic spicy-based [PostgreSQL protocol](https://www.postgresql.org/docs/current/protocol.html) analyzer.

## Example

An example of `postgresql.log`.

```console
$ zeek -C LogAscii::use_json=T -r psql-create-insert-select-delete-drop.pcap
$ jq < postgresql.log
{
  "ts": 1725368066.79174,
  "uid": "C68Wxi3EStaTmxaUVl",
  "id.orig_h": "127.0.0.1",
  "id.orig_p": 40190,
  "id.resp_h": "127.0.0.1",
  "id.resp_p": 5432,
  "user": "postgres",
  "database": "postgres",
  "application_name": "psql",
  "frontend": "simple_query",
  "frontend_arg": "CREATE TABLE IF NOT EXISTS t (i int, s varchar, t time);",
  "success": true,
  "rows": 0
}
{
  "ts": 1725368066.80694,
  "uid": "C68Wxi3EStaTmxaUVl",
  "id.orig_h": "127.0.0.1",
  "id.orig_p": 40190,
  "id.resp_h": "127.0.0.1",
  "id.resp_p": 5432,
  "user": "postgres",
  "database": "postgres",
  "application_name": "psql",
  "frontend": "simple_query",
  "frontend_arg": "INSERT INTO t VALUES (42, 'forty-two', now());",
  "success": true,
  "rows": 0
}
```

`PostgreSQL::Info` provides further details about the current output of the
`postgresql.log`.

## TLS

The PostgreSQL protocol provides a mechanism to upgrade client-server connections
to TLS. The analyzer detects this mechanism and hands off analysis to Zeek's
TLS analyzer. The `postgresql.log` and `conn.log` files will look
as follows:

```console
$ zeek -C LogAscii::use_json=T -r testing/btest/Traces/postgresql/psql-aws-ssl-preferred.pcap
$ jq < postgresql.log
{
  "ts": 1670520068.267888,
  "uid": "CAcbxM1ou0N1V2cGpe",
  "id.orig_h": "192.168.123.132",
  "id.orig_p": 39910,
  "id.resp_h": "52.200.36.167",
  "id.resp_p": 5432,
  "frontend": "ssl_request",
  "backend": "ssl_reply",
  "backend_arg": "S",
  "success": true
}

$ jq < conn.log
{
  "ts": 1670520068.15752,
  "uid": "CAcbxM1ou0N1V2cGpe",
  "id.orig_h": "192.168.123.132",
  "id.orig_p": 39910,
  "id.resp_h": "52.200.36.167",
  "id.resp_p": 5432,
  "proto": "tcp",
  "service": "postgresql,ssl",
  "duration": 0.931433916091919,
  "orig_bytes": 786,
  "resp_bytes": 4542,
  ...
}
```


---

## 来源与格式说明

- 标题：postgresql.log；发布者：The Zeek Project。
- 原文：[logs/postgresql.rst](../../上游原文/logs/postgresql.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/logs/postgresql.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`1caced248fa8afcef87cb384d9d95b3938212c704b286cf97b4a63b891feec39`。
