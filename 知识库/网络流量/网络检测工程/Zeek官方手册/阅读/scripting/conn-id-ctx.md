# Use of `conn_id_ctx`

> **note**
> versionadded: 8.0

> **note**
> We’re still iterating on patterns for working with the new pluggable
> connection keys and `conn_id_ctx` instances.
> If you have feedback or run into limitations for your use-cases, please reach out!

In some deployments, Zeek receives traffic from different network
segments that share overlapping IP ranges.
Such settings usually provide some additional means of separating
the ranges, such as VLAN numbers.
For example, host 10.0.0.37 in VLAN 1 and host 10.0.0.37 in VLAN 2 may share
the same IP address, but represent different systems.
In Zeek's terminology, such IP addresses (or their connections) occur in different
*contexts*. In this case the context is the VLAN ID; in other settings,
the context could be, say, Virtual Network Identifiers (VNIs) as used with
UDP-based tunnels like VXLAN or Geneve.
From Zeek's perspective, the context can be any kind of value that
it can derive from packet data.

Since version 8.0, Zeek can extract these contexts through
`plugin-provided connection key implementations <connkey-plugin>`
and include them into its core connection tracking. Such plugins will normally also
`redefine <redef>` `conn_id_ctx` with additional
fields to expose this context to the Zeek scripting layer.
For example, loading [/scripts/policy/frameworks/conn_key/vlan_fivetuple.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/policy/frameworks/conn_key/vlan_fivetuple.zeek.rst)
adds `vlan` and `inner_vlan` fields to `conn_id_ctx`.

Script writers can use the `conn_id$ctx <conn_id$ctx>` field to
distinguish `addr` values observed in different contexts.
For example, to count the number of connections per originator address in
a context-aware manner, add the `conn_id_ctx` to the table index:

```zeek
global connection_counts: table[conn_id_ctx, addr] of count &default=0;

event new_connection(c: connection)
    {
    ++connection_counts[c$id$ctx, c$id$orig_h];
    }
```

If, for example, `ctx` is populated with fields for VLAN tags,
that table will create individual entries per `(VLAN, addr)` pair.
This will also work correctly if no context has been defined: `c$id$ctx` will
be an empty record with no fields.

Alternatively, users can define their own record type that includes both `conn_id_ctx` and `addr`,
and use instances of such records to index into tables:

conn_id_ctx_my_endpoint.zeek

[conn_id_ctx_my_endpoint.zeek](../../上游原文/scripting/conn_id_ctx_my_endpoint.zeek)

```zeek
type MyEndpoint: record {
	ctx: conn_id_ctx;
	a: addr;
};

global talks_with_service: table[MyEndpoint] of set[string] &default_insert=set();

event connection_state_remove(c: connection)
	{
	local endp = MyEndpoint($ctx=c$id$ctx, $a=c$id$orig_h);

	for ( s in c$service )
		add talks_with_service[endp][s];
	}

event zeek_done()
	{
	for ( e, es in talks_with_service )
		print e, join_string_set(es, ", ");
	}


```

This example tracks services that an originator IP address has been observed to interact with.
When loading the [/scripts/policy/frameworks/conn_key/vlan_fivetuple.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/policy/frameworks/conn_key/vlan_fivetuple.zeek.rst)
script, IP addresses in different VLANs are tracked separately:

```shell
$ zeek -r vlan-collisions.pcap frameworks/conn_key/vlan_fivetuple conn_id_ctx_my_endpoint.zeek
[ctx=[vlan=42, inner_vlan=<uninitialized>], a=141.142.228.5], HTTP
[ctx=[vlan=10, inner_vlan=20], a=141.142.228.5], HTTP
[ctx=[vlan=<uninitialized>, inner_vlan=<uninitialized>], a=141.142.228.5], HTTP
```

Note that while this script isn't VLAN-specific, it is VLAN-aware. When
using a different connection key plugin like the one discussed in the
`connection key tutorial <connkey-plugin>`, the result becomes the following,
discriminating entries in the `talks_with_service` table by the value of
`c$id$ctx$vxlan_vni`:

```shell
$ zeek -C -r vxlan-overlapping-http-get.pcap  ConnKey::factory=ConnKey::CONNKEY_VXLAN_VNI_FIVETUPLE conn_id_ctx_my_endpoint.zeek
[ctx=[vxlan_vni=<uninitialized>], a=141.142.228.5], HTTP
[ctx=[vxlan_vni=<uninitialized>], a=127.0.0.1], VXLAN
[ctx=[vxlan_vni=4711], a=141.142.228.5], HTTP
[ctx=[vxlan_vni=4242], a=141.142.228.5], HTTP
```

When using Zeek's default five-tuple connection key, the `conn_id_ctx`
record is empty and originator address 141.142.228.5 appears as a single entry
in the table instead:

```shell
$ zeek -C -r vxlan-overlapping-http-get.pcap conn_id_ctx_my_endpoint.zeek
[ctx=[], a=141.142.228.5], HTTP
[ctx=[], a=127.0.0.1], VXLAN
```


---

## 来源与格式说明

- 标题：Use of conn_id_ctx；发布者：The Zeek Project。
- 原文：[scripting/conn-id-ctx.rst](../../上游原文/scripting/conn-id-ctx.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripting/conn-id-ctx.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`db245ed76f1db0bd06c69365f37cd15d215aac30c010719ff5eeb5429778c6ec`。
