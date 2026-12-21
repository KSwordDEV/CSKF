# 拆解注释：dnscat2 包格式与帧解析（Ruby 服务端 ↔ C 客户端）

- 原文件 A：`上游原文/dnscat2/server/controller/packet.rb`（Ruby，服务端），行范围 25–402（重点）；文件共 405 行。
- 原文件 B：`上游原文/dnscat2/client/controller/packet.c`（C，客户端），行范围 24–351。
- 规范：`上游原文/dnscat2/doc/protocol.md` 第 674–827 行。
- 上游与许可：iagox86/dnscat2，commit `42f8d783488836c0e24ff25571684170be0a0cc2`，BSD-3-Clause（`上游原文/dnscat2/LICENSE.md`）。
- 说明：仅静态阅读；未编译、未运行。

## 1. 固定帧头：5 字节，大端

服务端 `packet.rb:317-327`：

```ruby
def Packet.parse_header(data)
  at_least?(data, 5) || raise(DnscatException, "Packet is too short (header)")

  # (uint16_t) packet_id
  # (uint8_t)  message_type
  # (uint16_t) session_id
  packet_id, type, session_id = data.unpack("nCn")
  data = data[5..-1]
  return packet_id, type, session_id, data
end
```

- `unpack("nCn")`：`n` = 16 位大端无符号，`C` = 8 位无符号，`n` = 16 位大端。所以帧头依次是 2 字节 `packet_id`、1 字节 `type`、2 字节 `session_id`。
- `at_least?(data, 5)` 在解析前先做最小长度校验，避免越界。
- 服务端序列化 `packet.rb:393-402` 用同一格式：`[@packet_id, @type, @session_id].pack("nCn")`，若 `@body` 非空再拼 `@body.to_bytes()`。396 行注释说明 `@body` 为 nil 时只返回头，用于计算头长度（`header_size`，313–315 行）。

客户端 `packet.c:36-38` 是镜像：

```c
packet->packet_id    = buffer_read_next_int16(buffer);
packet->packet_type  = (packet_type_t) buffer_read_next_int8(buffer);
packet->session_id   = buffer_read_next_int16(buffer);
```

- `buffer` 在 27 行以 `buffer_create_with_data(BO_BIG_ENDIAN, data, length)` 创建，`BO_BIG_ENDIAN` 让 `buffer_read_next_int16` 按网络字节序读。
- 30–34 行先检查 `buffer_get_length(buffer) > MAX_PACKET_SIZE` 并 `LOG_FATAL`，与 Ruby 侧的最小长度校验呼应：两端各有一个“不可能的长度”闸门。
- 90–119 行的 `packet_peek_session_id` 只读前 5 字节（96 行 `if(length < 5)` 报错），用于在完整解析前先查会话归属；服务端 `packet.rb:329-333` 的 `peek_session_id` 相同思路。

## 2. 类型分派（Ruby 的 case）

`packet.rb:28-32` 定义五类消息（`MESSAGE_TYPE_SYN 0x00`、`MSG 0x01`、`FIN 0x02`、`PING 0xFF`、`ENC 0x03`），`341-365` 的 `Packet.parse` 做分派：

| type | 常量 | 解析器 | 说明 |
| --- | --- | --- | --- |
| `0x00` | SYN | `SynBody.parse`（59–84） | 建立会话 |
| `0x01` | MSG | `MsgBody.parse`（113–124），需要 options | 数据（用 options 决定是否加密） |
| `0x02` | FIN | `FinBody.parse`（158–171） | 关闭 |
| `0xFF` | PING | `PingBody.parse`（192–200） | 存活探测 |
| `0x03` | ENC | `EncBody.parse`（211–299） | 密钥交换/认证 |

C 客户端 `packet.c:40-83` 是 `switch(packet->packet_type)`，`default` 分支（80–82 行）直接 `LOG_FATAL` 未知类型。两端的类型集一致。

## 3. SYN：会话建立

服务端 `packet.rb:59-84`：

```ruby
def SynBody.parse(data)
  at_least?(data, 4) || raise(DnscatException, "Packet is too short (SYN)")
  seq, options, data = data.unpack("nna*")
  name = nil
  if((options & OPT_NAME) == OPT_NAME)
    ...
    name, data = data.unpack("Z*a*")
  else
    name = "[unnamed]"
  end
  if(data.length > 0)
    raise(DnscatException, "Extra data on the end of an SYN packet :: #{data.unpack("H*")}")
  end
  ...
end
```

- 前 4 字节是 `seq` 与 `options`（各 16 位大端）。
- `options & OPT_NAME`（`0x0001`，34 行）时用 `"Z*a*"` 读 null 结尾的会话名；否则用占位名 `[unnamed]`。
- 解析完 `data.length > 0` 就报“SYN 包尾部有多余数据”——SYN 是定长前缀结构，尾部不允许携带负载。
- `OPT_COMMAND 0x0020`（39 行）把会话标记为命令会话；`protocol.md:711-722` 还列了 `OPT_ENCRYPTED 0x40`（不在 Ruby 的常量里，由上层逻辑处理）。
- 客户端 `packet.c:42-47` 解析相同字段：`seq`、`options`，`OPT_NAME` 置位时 `buffer_alloc_next_ntstring` 读名字。
- 客户端的 SYN 构造在 `packet.c:121-132`，其中 `packet_id = rand() % 0xFFFF`（`protocol.md:727-731` 说 session_id 与初始序列号都应随机，以增加连接劫持难度）。

## 4. MSG / FIN / PING

- **MSG**（`packet.rb:113-124`）：`seq, ack, data = data.unpack("nna*")`（推测；其结构为 2+2 字节头 + 剩余数据），C 侧 `packet.c:49-53` 读 `seq`、`ack` 后 `buffer_read_remaining_bytes` 取全部剩余为 `data`。这两个 16 位字段是流控的序号与确认号（`protocol.md:253-294` 的 SEQ/ACK 节）。
- **FIN**（`packet.rb:158-171`）：只有一个 null 结尾的原因串；C 侧 `packet.c:55-57` `buffer_alloc_next_ntstring`。
- **PING**（`packet.rb:192-200`）：`packet_id` 原样回显（`protocol.md:817-827`）；C 侧 `packet.c:59-61` 读 `ping.data`。

## 5. ENC：密钥交换与认证

`packet.rb:211-299` 的 `EncBody`：

- `subtype`（uint16）、`flags`（uint16）之后：
  - `SUBTYPE_INIT = 0x0000`：读 64 字节公钥（`"a32a32"`，即 x、y 各 32 字节）；
  - `SUBTYPE_AUTH = 0x0001`：读 32 字节 `authenticator`。
- C 客户端 `packet.c:64-77`：`subtype`、`flags` 各读 int16，然后 `PACKET_ENC_SUBTYPE_INIT` 读 64 字节到 `public_key`，`PACKET_ENC_SUBTYPE_AUTH` 读 32 字节到 `authenticator`。
- 序列化在 `packet.c:320-342`：`subtype`、`flags` 之后按 subtype 写 64 或 32 字节；`subtype == -1`（未设置）或未知都会 `LOG_FATAL`。
- `protocol.md:806-811`：公钥是“BigInteger 转 hex、左补 0 到 32 字节”；Ruby 侧转换见 `server/controller/crypto_helper.rb:12-18`。

> 检测提示：ENC|INIT 的 body 固定 64 字节，ENC|AUTH 固定 32 字节；加上 5 字节头和 2+2 字节 subtype/flags，整个 ENC 包长度是 5+4+64=73 或 5+4+32=41。这些长度在 hex 编码后的查询名里分别是 146 和 82 个字符，是 DNS 隧道握手期可以枚举的长度档。

## 6. 两端的“对称性”与可观测痕迹

- 每一层字段、宽度、字节序两端完全一致，说明协议的设计目标是“同一个包结构在 DNS 载荷里原样传递”。因此**解析器可以只实现一份**，同时用于客户端和服务端。
- 明文帧头的三个字段（`packet_id`/`type`/`session_id`）决定了“加密只加密 body”（`protocol.md:327-335`）。这意味着即使不知道密钥，也能在 DNS 查询名里看出 `type`（第 5–6 个 hex 字符）和 `session_id`（第 7–10 个 hex 字符），从而区分 SYN/MSG/FIN/ENC 阶段。
- `packet.rb:388-390` 的 `to_s` 是调试输出（打印 `[0x%04x] session = %04x :: %s` 及 hex dump），不参与线上协议；看到它是源码调试路径而非网络特征。

## 7. 可引用的检查点

| 检查点 | 行号 |
| --- | --- |
| 帧头 5 字节 `nCn` | `packet.rb:317-327`；`packet.c:36-38` |
| 帧头序列化 | `packet.rb:393-402`；`packet.c:286-292` |
| 类型常量 | `packet.rb:28-39` |
| SYN 解析与尾部校验 | `packet.rb:59-84`；`packet.c:42-47` |
| ENC INIT/AUTH 长度 | `packet.rb:211-299`；`packet.c:64-77`；`protocol.md:781-795` |
| MAX_PACKET_SIZE 检查 | `packet.c:30-34` |
