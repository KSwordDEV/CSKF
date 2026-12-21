# 拆解注释：JA3 与 JA4 指纹的构造（ja3.py ↔ ja4.cc）

- 原文件 A：`上游原文/ja3/python/ja3.py`（Python），行范围 11–226（重点 80–226），全文 235 行。
- 原文件 B：`上游原文/ja4/zeek/src/ja4.cc`（C++ Zeek 插件），行范围 21–242。
- 原文件 C：`上游原文/ja4/technical_details/JA4.md`（规范），行范围 22–220。
- 许可：ja3 仓库 `ja3/LICENSE.txt` 为 BSD-3-Clause（Copyright 2017 Salesforce.com, Inc.）；ja4 仓库中 **JA4 本体**（`ja4.cc`、`JA4.md`、`LICENSE-JA4`）为 BSD-3-Clause，JA4+ 家族（JA4S/JA4H/JA4X/JA4SSH…）为 FoxIO License 1.1——本目录只归档了 JA4 本体，未复制 JA4+ 源码。
- 说明：仅静态阅读；未运行。

---

## 第一部分：JA3（`ja3/python/ja3.py`）

### 1. 输入与入口

- `process_pcap(pcap, any_port=False)`（`139 行`起）：遍历包，`171 行`只接受 443 端口（除非 `any_port`），`178 行`要求 `tls_handshake[0] == 22`（TLS Handshake 记录），`199 行`要求 `client_hello[0] == 1`（只取 ClientHello）。
- 所以 **JA3 只描述 TLS 客户端**（服务端用 JA3S，见 `ja3/python/ja3s.py`），且默认限定 443 端口——非标端口上的 TLS 需要显式开 `any_port`。

### 2. 两个“去噪”工具

**(a) GREASE 表（`22-25 行`）**：16 个保留值 `0x0a0a, 0x1a1a, …, 0xfafa`。GREASE 是客户端用来探测中间盒兼容性的“随机无意义”值，每次连接随机挑一个。JA3 必须在所有位置把它剥掉，否则同一个客户端每次的指纹都不同。

**(b) 分段函数 `convert_to_ja3_segment(data, element_width)`（`80-101 行`）**：

```python
for i in range(0, len(data), element_width):
    element = ntoh(data[i: i + element_width])
    if element not in GREASE_TABLE:
        int_vals.append(element)
return "-".join(str(x) for x in int_vals)
```

- 每 `element_width` 字节取一个整数（`ntoh` 按宽度决定 1/2/4 字节），过滤 GREASE，用 `-` 连接成十进制串。
- 91–94 行的 `len(data) % element_width` 校验是防御性的，确保数组边界对齐。

### 3. 扩展提取 `process_extensions`（`104-136 行`）

- 若 ClientHello 没有 `extensions` 属性，直接返回 `["", "", ""]`（`111-113 行`）——这样 `",".join` 时逗号仍然保留（于是 JA3 里会看到 `,,` 两个空段，而不是少两个字段）。
- 对每个扩展 `(ext_val, ext_data)`：
  - `ext_val` 不在 GREASE 里就加入扩展列表（`118-120 行`）。
  - `0x0a`（supported_groups / elliptic_curves）：`parse_variable_array(ext_data, 2)` 后按 16 位宽度分段 → 第二段 `EllipticCurve`（`121-124 行`）。
  - `0x0b`（ec_point_formats）：按 8 位宽度分段 → 第三段 `EllipticCurvePointFormat`（`125-128 行`）。
- 返回 `[扩展串, elliptic_curve, point_format]`（`132-136 行`）。

### 4. 五段拼接与哈希

`process_pcap` 内 `211-218 行` 取 `version`（TLS 版本，__16 位整数__）、`cipher_suites`（16 位宽度分段）、上面返回的三个串，拼成：

```
ja3_string = "SSLVersion,Cipher,SSLExtension,EllipticCurve,EllipticCurvePointFormat"
ja3_digest = md5(ja3_string)         # 226 行
```

- 字段顺序来自 `ja3/README.md`：`SSLVersion,Cipher,SSLExtension,EllipticCurve,EllipticCurvePointFormat`。
- 示例（README 的客户端示例）：`769,47-53-5-10-49161-49162-49171-49172-50-56-19-4,0-10-11,23-24-25,0`。
- `README.md` 中的已知恶意样本指纹：Tor `e7d705a3286e19ea42f587b344ee6865`、Trickbot `6734f37431670b3ab4292b8f60f29984`（对应 JA3S `623de93db17d313345d7ea481e7443cf`）、Emotet `4d7a28d6f2263ed61de88ca66eb011e3`（对应 JA3S `80b3a14bccc8598a1f3bbe83e71f735f`）。
- 注意：`Cipher` 段在 JA3 里是**十进制、原序**，不打乱；这是 JA3 与 JA4 的最大差别，也是 JA3 可以被“随手改扩展顺序”轻易打散的原因。

---

## 第二部分：JA4（`ja4/zeek/src/ja4.cc` + `technical_details/JA4.md`）

### 5. A 段：`make_a`（`ja4.cc:31-86`）

A 段格式在 `JA4.md:24-36` 描述为 `(q|d|t)(版本2字符)(d|i)(cipher数2位)(ext数2位)(ALPN首末2字符)`。逐子段：

| 子段 | 来源 | 代码行 |
| --- | --- | --- |
| 协议前缀 | UDP 且 conn_service 含 `QUIC` → `q`，否则 `t` | `ja4.cc:34-40` |
| 版本（2 字符） | 查 `TLS_VERSION_MAPPER`（0x0304→`13`、0x0303→`12`、0x0302→`11`、0x0301→`10`、0x0300→`s3`、0x0002→`s2`、0xfeff→`d1`、0xfefd→`d2`、0xfefc→`d3`，未知→`00`，见 `JA4.md:58-70`） | `ja4.cc:43-48` |
| SNI 标志 | 有 SNI → `d`，无 → `i` | `ja4.cc:51-54` |
| cipher 数（2 位） | `min(count, 99)`，`setw(2)` `setfill('0')` | `ja4.cc:56-63` |
| 扩展数（2 位） | 同上，含 SNI 与 ALPN | `ja4.cc:65-72` |
| ALPN 首末 | 取 `alpns[0]` 的首字符与末字符 | `ja4.cc:76-81` |
| 拼接 | `proto + version + sni + cs + ec + alpn` | `ja4.cc:84` |

**注意：**本 commit 的 `ja4.cc:34-40` **没有独立处理 DTLS 的 `d` 分支**——尽管 `JA4.md:44-54` 写了 `d`。在这份源码里，所有非 QUIC 的握手（含 DTLS）都会落成 `t`。这点在 [../机制与源码拆解.md](../机制与源码拆解.md) 第 10 节已标注为版本口径问题。

ALPN 规则（`JA4.md:86-104`）的两个边角：
- 无 ALPN 时输出 `00`；
- 单字符 ALPN（如 `h2` 之外的单字母）取两次同字符；
- 非字母数字字节用其 hex 的首末字符表示（`0xAB` → `ab`；`0xAB,0xCD` → `ad`）。

### 6. B 段：排序后的 cipher 哈希

- `ja4.cc:190` 取 `cipher_suites` 原序；`212-214 行` 用 `b_hash(order_vector_of_count_cpp(ja4_b))`。
- `order_vector_of_count_cpp` 做的是**按数值升序排序**；`b_hash`（`21-25 行`）是 `sha256_or_null__12_cpp(vector_of_count_to_str_cpp(input))`——即“排序后转成以 `,` 连接的 4 位小写 hex 串，取 SHA-256 的前 12 个 hex 字符”。
- 规则细节（`JA4.md:78,106-122`）：计数时包含 SCSV（`0x00FF`/`0x5600`）与 `0xFE00-0xFEFF`；计数超过 99 输出 `99`；若无 cipher 则 B 段为 `000000000000`。
- 示例：输入 `1301,1302,1303,c013,c014,c02b,c02c,c02f,c030,cca8,cca9,009c,009d,002f,0035`，排序后 `002f,0035,009c,009d,1301,…,cca9`，sha256 前 12 → `8daaf6152771`（`JA4.md:112-122`）。
- 注意 `order_vector_of_count_cpp` 在 B 段是排序的，所以在 `JA4_r`（原始串）里看到的是排序后的 cipher；`JA4_o` 才是原序 cipher 的哈希（`ja4.cc:232-233` 用 `b_hash(ja4_b)`，没有排序）。

### 7. C 段：扩展 + signature_algorithms 的哈希

`ja4.cc:193-209`：

```cpp
for (int i = 0; i < extension_codes.size(); i++) {
    code = extension_codes[i];
    if (code == SSLExtension::SSL_EXTENSION_SERVER_NAME ||
        code == SSLExtension::SSL_EXTENSION_APPLICATION_LAYER_PROTOCOL_NEGOTIATION) continue;
    extensions.push_back(code);
}
std::string ja4_c = ... order_vector_of_count_cpp(extensions) ...;
if (signature_algos.size() > 0) { ja4_c += delimiter_val; ja4_c += ... signature_algos ...; }
```

- 过滤掉 `0x0000`（SNI）与 `0x0010`（ALPN），因为这两个已经体现在 A 段里了。
- 扩展按数值排序；若有 `signature_algorithms` 则按**原序**附在 `_` 之后。
- 然后 `c_hash`（`27-29 行`）对整串做 SHA-256、取前 12 字符。
- 无 signature_algorithms 时**不加下划线**（`JA4.md:173` 的例子 `0005,…,ff01` → `6d807ffa2a79`）；无扩展则 C 段 `000000000000`。
- `JA4.md:133-166` 的示例：扩展经排序 + 签名算法 → 全哈希 `e5627efa2ab19723084c1033a96c694a45826ab5a460d2d3fd5ffcfe97161c95` → 前 12 位 `e5627efa2ab1`。

### 8. 四个输出变体

| 输出 | 构成 | 代码行 |
| --- | --- | --- |
| `ja4` | `a + "_" + b_hash(sorted ciphers) + "_" + c_hash(sorted ext + sig_algos)` | `ja4.cc:212-216` |
| `ja4_r` | `a + "_" + sorted cipher 原串 + "_" + ja4_c 原文` | `ja4.cc:219-221` |
| `ja4_o` | `a + "_" + b_hash(原序 ciphers) + "_" + c_hash(原序 ext + sig_algos)` | `ja4.cc:226-234` |
| `ja4_ro` | `a + "_" + 原序 cipher 串 + "_" + 原序 ext + sig_algos` | `ja4.cc:237-238` |

- `JA4.md:197-220` 的 `-r`/`-o` 原始输出模式给出同样四个变体；`-o` 时主字段改名为 `ja4_o`。
- 例：`JA4_r` 示例见 `JA4.md:205`；`JA4_ro` 含 `0000/0010` 且保持原序（`213 行`）；`JA4_o = t13d1516h2_acb858a92679_18f69afefd3d`（`219 行`）。

### 9. 与检测的对接

- Zeek 插件输出落点（`ja4/zeek/README.md`）：JA4/JA4S → `ssl.log`，JA4H → `http.log`，JA4SSH → `ja4ssh.log`，JA4N → `ntp.log`/`conn.log`，JA4X → `x509.log`，JA4L/JA4LS/JA4T/JA4TS → `conn.log`，JA4D/JA4D6 → `ja4d.log`。
- **JA4H**（HTTP 客户端指纹，`JA4H.md:7-10`）：2 位 header 数（不计 Cookie/Referer），>99 输出 99。
- 检测字段与规则方向见 [../检测映射.md](../检测映射.md)；字段在 Zeek/Suricata 的落地方式见 [../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md) 与 [../../../../检测响应/Suricata流量检测/README.md](../../../../检测响应/Suricata流量检测/README.md)。

### 10. 可引用的检查点

| 检查点 | 行号 |
| --- | --- |
| JA3 GREASE 表 | `ja3/python/ja3.py:22-25` |
| JA3 分段与过滤 | `ja3/python/ja3.py:80-101` |
| JA3 扩展两段 | `ja3/python/ja3.py:104-136` |
| JA3 五段拼接与 md5 | `ja3/python/ja3.py:211-226` |
| JA4 A 段 | `ja4/zeek/src/ja4.cc:31-86` |
| JA4 B 段哈希 | `ja4/zeek/src/ja4.cc:21-25,190,212-214` |
| JA4 C 段过滤与拼接 | `ja4/zeek/src/ja4.cc:193-209` |
| JA4 四变体 | `ja4/zeek/src/ja4.cc:216-240` |
| JA4 版本映射与细节 | `ja4/technical_details/JA4.md:58-177` |
