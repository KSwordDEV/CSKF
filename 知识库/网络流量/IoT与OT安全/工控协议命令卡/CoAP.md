# CoAP 资源只读与写入探测（R-KALI-255）

服务：CoAP（RFC 7252，UDP 与 DTLS） ｜ 端口：5683/udp（`coap://`）、5684/udp（`coaps://`，DTLS） ｜ 动作：资源发现、只读获取与授权隔离环境下的写入/删除验证 ｜ 工具：`coap-client`、`tshark` ｜ 适用系统与版本：libcoap 4.3.5（`coap-client`）、Wireshark 4.x（`coap` 字段参考覆盖至 5.0.1） ｜ 前提：仅授权实验台或自有设备；默认只读，写入与删除只在可快照恢复的隔离环境执行，禁止对生产或未授权目标发包 ｜ 占位符：`<TARGET_IP>`、`<PATH>`、`<PAYLOAD_FILE>`、`<PCAP_FILE>`、`<IFACE>`、`<PSK_IDENTITY>`、`<PSK_HEX>` ｜ 证据状态：文档核对

## 资源发现与只读读取

`coap-client -m get -B 10 coap://<TARGET_IP>:5683/.well-known/core`
条件：确认目标 UDP 5683 可达并读取 CoRE Link Format 资源目录时使用；只读，不修改设备状态。
作用：`-m get` 发送 GET，`-B 10` 将等待时间限制为 10 秒，URI 指向 RFC 7252 定义的资源发现入口 `/.well-known/core`。
`coap-client -m get -b 64 -B 10 coap://<TARGET_IP>:5683/<PATH>`
条件：读取单个资源且响应可能超过单个 UDP 报文时使用；`<PATH>` 取自上一步资源目录或设备文档。
作用：`-b 64` 请求 64 字节块，并由 libcoap 按响应中的 Block2 选项自动续取后续块（可取 16/32/64/128/256/512/1024）；`-B 10` 限制等待秒数。
`coap-client -m get -u <PSK_IDENTITY> -k 0x<PSK_HEX> -B 10 coaps://<TARGET_IP>:5684/.well-known/core`
条件：仅授权实验台或自有设备已启用 DTLS PSK，且测试凭据由隔离环境提供时使用；需使用支持 PSK 的 libcoap 构建（如 `coap-client-openssl`、`coap-client-gnutls`）。
作用：`coaps://` 使用 DTLS（默认 5684/udp），`-u` 提供 PSK 身份，`-k` 提供 PSK；密钥以 `0x` 开头表示按十六进制字节解析。

## 写入与删除（仅授权隔离靶场）

`coap-client -m put -t text/plain -f <PAYLOAD_FILE> -B 10 coap://<TARGET_IP>:5683/<PATH>`
条件：仅在可快照恢复的授权实验台或自有设备验证替换资源表示时使用；先确认恢复办法与 `<PATH>` 语义。
作用：`-m put` 发送 PUT，`-t text/plain` 设置 Content-Format，`-f` 从文件读取负载，`-B 10` 限制等待秒数。
`coap-client -m post -t application/json -f <PAYLOAD_FILE> -B 10 coap://<TARGET_IP>:5683/<PATH>`
条件：仅在授权隔离环境验证资源更新、子资源创建或动作触发时使用；POST 语义由服务端决定，可能改变设备状态。
作用：`-m post` 发送 POST，`-t application/json` 指定 JSON 内容格式，`-f` 读取负载文件，`-B 10` 限制等待秒数。
`coap-client -m delete -B 10 coap://<TARGET_IP>:5683/<PATH>`
条件：仅在可恢复的授权实验台或自有设备验证资源删除时使用；删除操作可能不可逆。
作用：`-m delete` 发送 DELETE 请求删除目标资源，`-B 10` 限制等待秒数。

## 抓包与离线核对

`tshark -i <IFACE> -f 'udp port 5683 or udp port 5684' -s 0 -w <PCAP_FILE>`
条件：在授权镜像口或实验台接口被动抓包时使用；不发送任何 CoAP 请求。
作用：`-f` 以捕获过滤器只保留 5683/5684 的 UDP 流量，`-s 0` 不截断报文，`-w` 将原始报文写入 pcap 供离线解析。
`tshark -r <PCAP_FILE> -Y 'coap' -T fields -e frame.number -e ip.src -e ip.dst -e coap.type -e coap.code -e coap.opt.uri_path -e coap.opt.uri_query`
条件：已有离线 pcap 时，核对 CoAP 报文类型、请求方法码与 URI 路径时使用。
作用：`-Y` 只显示 `coap` 解析报文，`-T fields` 导出帧号、源/目的 IP、`coap.type`、`coap.code` 与 Uri-Path/Uri-Query 选项。
`tshark -r <PCAP_FILE> -Y 'coap.code >= 2 && coap.code <= 4' -T fields -e frame.number -e ip.src -e ip.dst -e coap.code -e coap.opt.uri_path -e coap.payload`
条件：需要在离线流量中筛出 POST（2）、PUT（3）、DELETE（4）写类请求时使用；结果为空表示未观察到写类请求方法码。
作用：按 `coap.code` 数值过滤写类请求，导出帧号、方向、方法码、Uri-Path 与 `coap.payload`。

## 预期输出与失败分支

- 资源发现成功返回 `2.05 Content`，负载为 CoRE Link Format，例如 `</sensors/temp>;rt="temperature";ct=0`，资源名与属性以实际设备为准；设备隐藏资源或未启用发现时返回空负载或 `4.04 Not Found`。
- GET 成功时打印资源表示并以退出码 0 结束；`<PATH>` 不存在返回 `4.04 Not Found`，方法不支持返回 `4.05 Method Not Allowed`；UDP 5683 被过滤或目标无响应时等待至 `-B` 秒结束并返回非 0（libcoap 文档约定 0 为成功、1 为失败）。
- 块传输中服务端不接受请求块大小可能返回 `4.02 Bad Option` 或改以更小的块大小响应；请求负载超出设备上限可能返回 `4.13 Request Entity Too Large`。
- DTLS PSK 身份或密钥错误、服务端未启用 DTLS、或客户端构建不含对应 (D)TLS 支持时无正常响应或握手失败，退出码非 0；`coap-client-notls` 不能访问 `coaps://`。
- `tshark` 对无匹配报文的 pcap 输出空结果并以退出码 0 结束；`-r` 文件不存在或损坏时报错并返回非 0。

## 判读要点

- CoAP 默认运行在 UDP/5683，DTLS 默认 5684/udp；明文 `coap://` 无内建认证与加密，访问控制依赖 DTLS、OSCORE 或网络分区，`/.well-known/core` 可读不代表允许写入。
- `PUT` 通常替换资源表示，`POST` 由服务端语义决定（创建、更新或触发动作），`DELETE` 删除资源；方法码与资源路径需结合设备文档和授权范围判断。
- 正常轮询一般访问固定资源路径且间隔稳定；短时间遍历多个路径、反复访问不存在路径或高频写请求，应结合授权变更窗口核对。
- libcoap 4.3.5 文档中 `-b` 为块大小、`-B` 为等待秒数；候选待办行里写作 `-B <BLOCK_SIZE>` 的参数已按官方手册更正为 `-b <BLOCK_SIZE>`。

## 对应检测观测

- 观测点与字段：UDP/5683 与 UDP/5684 的 `coap.type`、`coap.code`、`coap.opt.uri_path`、`coap.opt.uri_query`、`coap.opt.ctype`、`coap.payload`；字段定义见 Wireshark 显示过滤参考。
- 判据：正常资源发现后短时间内出现大量不同 `<PATH>` 的 GET、连续返回 `4.04 Not Found`，或向配置、执行器、OTA 等敏感资源发送 POST/PUT/DELETE，应结合授权时间窗与设备台账判断；单独出现 `/.well-known/core` 请求不足以认定扫描。
- 盲区与规避面：只抓 5683/5684 会漏掉非默认端口与 `coap+tcp`/`coaps+tcp` 流量；DTLS 与 OSCORE 加密后负载及部分选项在无密钥时不可见；6LoWPAN 压缩报文需先按链路层解压；设备本地无审计日志时，主机侧看不到 UDP 请求记录。
- 验证方法：用 `tshark -r <PCAP_FILE> -Y 'coap'` 建立正常轮询基线，再对照写类方法过滤结果与授权操作记录；规则与字段核对见 [OT检测.md](OT检测.md)、[tshark字段提取](../../协议命令卡/tshark字段提取.md)。

## 相关

- [Modbus.md](Modbus.md)、[OT检测.md](OT检测.md)、[安全边界.md](安全边界.md)。
- [协议命令卡索引](../../协议命令卡/README.md)、[tshark字段提取](../../协议命令卡/tshark字段提取.md)。
- [IoT协议模糊测试模型](../../../二进制/固件与硬件安全/代码卡/IoT协议模糊测试模型.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：`coap-client(5)`（libcoap 项目），<https://github.com/obgm/libcoap/blob/v4.3.5/man/coap-client.txt.in>；版本 v4.3.5；取得 2026-12-26；许可 BSD-2-Clause（见 <https://github.com/obgm/libcoap/blob/v4.3.5/LICENSE>）；仅核对参数与退出码，未复制原文。
- 来源：RFC 7252《Constrained Application Protocol (CoAP)》（IETF），<https://www.rfc-editor.org/rfc/rfc7252>；版本 2014-06；取得 2026-12-26；仅核对默认端口、资源发现与请求方法语义。
- 来源：Display Filter Reference: Constrained Application Protocol（Wireshark Foundation），<https://www.wireshark.org/docs/dfref/c/coap.html>；字段参考覆盖 1.6.0–5.0.1；取得 2026-12-26；仅登记字段名，未复制正文。
- 证据状态：文档核对；未在真实目标或本机执行 `coap-client` 与 `tshark` 实测。
