# Community ID 与 JA3 的 Zeek 扩展实现拆解

对应归档原文：
- [`../上游原文/zeek-community-id/main.zeek`](../上游原文/zeek-community-id/main.zeek)（25 行，提交 `3bcf3e4ce411a60f689a24607678bedba67a6654`）
- [`../上游原文/ja3/ja3.zeek`](../上游原文/ja3/ja3.zeek)（155 行，提交 `502cc6395811c54743b0561419d61900a6df3ff7`）

## 1. `zeek-community-id/main.zeek`：25 行实现跨传感器流关联

这份极简脚本展示了 Zeek 模块化扩展的标准范式：
- **配置导出**：定义 `seed = 0` 与 `do_base64 = T`（与 Corelight Community ID v1 规范默认值一致，确保与 Suricata `community-id: true` 输出完全同源）。
- **L18 `redef record Conn::Info += { community_id: string &optional &log; };`**：不修改 Zeek 内置 `conn_main.zeek` 的一行代码，直接向 `Conn::Info` 追加带 `&log` 属性的新列。
- **事件挂接**：在默认优先级的 `connection_state_remove` 中调用 Zeek 内置/插件提供的哈希函数计算 `c$conn$community_id`，恰好运行在 `conn_main.zeek` L329（`&priority=5`）之后、L334（`&priority=-5` 写日志）之前，保证落盘的 `conn.log` 自动携带该列。

## 2. `ja3/ja3.zeek`：TLS ClientHello 特征拼接与 MD5 指纹

- **L29 `redef record SSL::Info += { ja3: string &optional &log; };`**：以同样方式向 `ssl.log` 追加 `ja3` 字段（以及可选的原始字符串 `ja3_s` 等调试字段）。
- **扩展捕获事件链**：
  - **L63 `event ssl_extension(c: connection, is_orig: bool, code: count, val: string)`**：仅在 `is_orig`（客户端方向）时收集扩展编号，并过滤掉 RFC 8701 定义的 GREASE 占位值（防止浏览器随机 GREASE 破坏指纹一致性）。
  - **L82 `event ssl_extension_ec_point_formats`** 与 **L101 `event ssl_extension_elliptic_curves`**：分别捕获椭圆曲线点格式列表与支持的椭圆曲线组列表。
- **指纹汇总与哈希（L142）**：在 `ssl_client_hello` 汇总阶段按固定五段逗号格式 `Version,Ciphers,Extensions,EllipticCurves,ECPointFormats`（段内用 `-` 连接）拼装 `ja3_string`，并执行 **L142 `local tlsfp_1 = md5_hash(ja3_string);`** 写入 `c$ssl$ja3`。
- **工程注意**：面对现代浏览器随机化 TLS Extension 顺序的现状，单独将 `ja3` 作为阻断规则会产生高误报或高漏报，应将其与目标域名、证书签发特征及主机进程归属（Sysmon EID 3）联合研判。
