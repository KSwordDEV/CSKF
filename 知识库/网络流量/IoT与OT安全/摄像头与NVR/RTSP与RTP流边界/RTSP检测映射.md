# RTSP 与 RTP 流边界检测映射（蓝队）

适用系统与版本：RFC 2326（Real Time Streaming Protocol，1998-04，§10 方法定义、§11 状态码）与 RTP（RFC 3550）；参考实现 Live555（`liveMedia` RTSPClient/RTSPServer）与 FFmpeg `libavformat/rtsp.c` / `ffprobe`；目标为摄像头/NVR 常见 RTSP 554/tcp 与 RTP 动态 UDP 端口 ｜ 权限与前提：仅在自有或授权隔离网段的被动抓包与日志只读核对；不发 `SETUP`/`PLAY`/`RECORD` 写动作、不尝试登录凭据、不解码或留存视频画面；加密（RTSPS/TLS）与 SRTP 场景下明文方法/SDP 不可见 ｜ 完整命令：见 [RTSP只读检查卡.md](RTSP只读检查卡.md) 的 `tshark`/`tcpdump` 只读语句 ｜ 预期输出或字段样例：RTSP `DESCRIBE`/`SETUP`/`PLAY`/`TEARDOWN`/`GET_PARAMETER`/`SET_PARAMETER`，`Status-Code` 200/401/404/454/461/551，`User-Agent`、`Session`、`Transport`、`Content-Type: application/sdp`、`RTP-Info`、`Range`；RTP `ssrc`、`payload_type`、`seq`、`timestamp`、`bit_rate` ｜ 失败或空结果判据：未采集 554/tcp 或 RTP UDP 端口时为空；RTSPS/TLS 下仅见握手与字节数；空结果不能推断「无视频流访问」｜ 对应事件与日志字段：`<EVENT_ID>`=`DESCRIBE`/`SETUP`/`PLAY`/`PAUSE`/`TEARDOWN`/`ANNOUNCE`/`RECORD`/`GET_PARAMETER`/`SET_PARAMETER`/`REDIRECT`；字段 `CSeq`、`Session`、`Transport`、`User-Agent`、`Authorization`、`WWW-Authenticate`、`Status-Code`、`Reason-Phrase`、`Content-Type`、`Content-Length`、`sdp_media`、`ssrc`、`pt`、`bit_rate`、`src_ip`、`dst_ip`；`<LOG_PATH>`、`<PCAP_PATH>`、`<EVENT_ID>`（写卡时核对）｜ 来源与许可：RFC 2326/RFC 3550（IETF Trust BCP 78）、Live555（LGPL）、FFmpeg（LGPL/GPL 按构建），取得时间 2026-12-24；项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-014`，全新专题，与 [ONVIF服务与鉴权/README.md](../ONVIF服务与鉴权/README.md) 互补：ONVIF 管设备发现与媒体配置，RTSP/RTP 管流建立与传输。只读命令见 [RTSP只读检查卡.md](RTSP只读检查卡.md)。上游 RFC 2326、Live555 与 FFmpeg 原文未在本目录归档，行号与实现细节写卡时核对。

## 适用系统与版本

- **RFC 2326 §10 方法**：`DESCRIBE` 取媒体描述（通常为 SDP）；`SETUP` 为单条媒体流建立传输并分配 `Session`；`PLAY` 启动流并携带 `Range`/`RTP-Info`；`PAUSE` 暂停；`TEARDOWN` 释放会话；`ANNOUNCE`/`RECORD` 为推送侧方法，摄像头通常只需 `SETUP`/`PLAY`，出现 `ANNOUNCE`/`RECORD` 需重点核对是否为异常推流；`GET_PARAMETER`/`SET_PARAMETER` 为参数读写，部分厂商用于保活或控制。
- **RFC 2326 §11 状态码**：`200 OK` 成功；`401 Unauthorized` 需 Basic/Digest 认证（挑战头 `WWW-Authenticate`，客户端回 `Authorization`）；`404 Not Found` 流路径不存在；`405 Method Not Allowed`、`454 Session Not Found`、`455 Method Not Valid in This State`、`461 Unsupported Transport`、`551 Option not supported` 对排查扫描、会话失效与传输 Negotiation 有区分价值。
- **Basic 与 Digest 认证**：Basic 将用户名与口令 Base64 编码置于 `Authorization` 头（非加密，等同明文暴露）；Digest 采用挑战-响应与 nonce（摘要算法与字段随实现变化，写卡时核对）。日志只保留认证方案（Basic/Digest）、结果码与是否存在头字段，禁止记录 `Authorization` 值或口令。
- **SDP 与 RTP**：DESCRIBE 响应中的 `m=video`/`m=audio`、`a=rtpmap`、`a=fmtp`、`b=` 带宽字段描述码流；SETUP 的 `Transport` 头决定 RTP over UDP（客户端/服务器端口对）或 interleaved TCP（`RTP/AVP/TCP`）；RTP 侧关注 `ssrc`、`payload type (pt)`、`seq`、`timestamp`、包长与计算码率。

## 权限与前提

- 占位符：`<IFACE>`、`<PCAP_PATH>`、`<LOG_PATH>`、`<DEVICE_IP>`、`<CLIENT_IP>`、`<RTSP_PORT>`、`<STREAM_PATH>`、`<EVENT_ID>`。
- 只读边界：被动抓包或读取设备/代理已有访问日志；不发送 RTSP 请求、不登录设备、不保存视频帧、不尝试默认口令。
- 示例地址仅用 `192.0.2.0/24` 与 `127.0.0.1`，示例会话号、SSRC 与码率均为合成值。

## 完整命令

映射字段对应的只读观测命令见 [RTSP只读检查卡.md](RTSP只读检查卡.md)「完整命令」。规则方向（设计字段表，非已部署规则）：

| 规则方向 | 数据源与匹配字段 | 判据 | 误报与调优 |
| --- | --- | --- | --- |
| RTSP 方法频次与状态异常 | RTSP 解析日志：`method`、`Status-Code`、`CSeq`、`src_ip`、`dst_ip`、`User-Agent` | 单来源短时间大量 `DESCRIBE`/`SETUP` 且伴随 401/404/454/461；`ANNOUNCE`/`RECORD` 出现在只应拉流的设备 | 客户端重连、NVR 定时取流、流路径变更；按设备台账与正常拉流白名单调优 |
| 认证方案与失败聚集 | `Authorization` 方案（Basic/Digest，仅记录方案名）、`WWW-Authenticate`、`Status-Code=401` | 明文 Basic 用于非隔离网络；401 突增且来源集中；同一 `src_ip` 轮换 `<STREAM_PATH>` | 固件仅支持 Basic、合法客户端密码过期；先核对设备能力再定基线 |
| 异常 User-Agent 与探测特征 | `User-Agent`、`Accept`、`CSeq` 起始值、请求间隔 | 非台账客户端标识、脚本化顺序枚举多个 `<STREAM_PATH>`；与 404/401 组合 | 新 NVR/VMS 上线、标准库默认 UA（Live555/FFmpeg 客户端）；按已登记 UA 白名单维护 |
| 会话滥用与传输切换 | `Session`、`Transport`、`RTP-Info`、`Range`、`Status-Code=454/455` | 大量 `SETUP` 未跟随 `PLAY`/`TEARDOWN`；同一 `Session` 出现在多个 `src_ip`；UDP↔TCP 频繁切换 | 网络抖动重连、NAT 超时重建、移动端切换网络；结合 `CSeq` 与五元组时间线 |
| RTP 码率与流异常 | RTP 会话聚合：`ssrc`、`pt`、`bit_rate`、`pkt_size`、`packet_count`、`seq` 缺口 | 码率显著高于历史基线且在非维护时段；大量不同 `ssrc` 短时间爆发；异常 payload type | 分辨率/帧率变更、昼夜码率自适应、多路预览上线；按设备型号与时段基线调优 |

## 预期输出或字段样例

RTSP 合成请求/响应片段（不含真实凭据与视频数据）：

```text
DESCRIBE rtsp://<DEVICE_IP>:<RTSP_PORT>/<STREAM_PATH> RTSP/1.0
CSeq: 1
Accept: application/sdp
User-Agent: <CLIENT_UA>

RTSP/1.0 200 OK
CSeq: 1
Content-Type: application/sdp
Content-Length: <LEN>

v=0
m=video <RTP_PORT> RTP/AVP 96
a=rtpmap:96 H264/90000
b=AS:<BITRATE_KBPS>
```

```text
SETUP rtsp://<DEVICE_IP>:<RTSP_PORT>/<STREAM_PATH>/trackID=1 RTSP/1.0
CSeq: 2
Transport: RTP/AVP;unicast;client_port=<CLIENT_PORT>-<CLIENT_PORT_1>
Authorization: Digest username="<USER>", ...

RTSP/1.0 200 OK
CSeq: 2
Transport: RTP/AVP;unicast;client_port=<CLIENT_PORT>-<CLIENT_PORT_1>;server_port=<SERVER_PORT>-<SERVER_PORT_1>
Session: <SESSION_ID>
```

RTP 会话聚合合成样例：`src=192.0.2.45, dst=198.51.100.10, ssrc=0x<SSRC>, pt=96, avg_bit_rate=<BITRATE_KBPS> kbps, packet_count=<COUNT>, seq_gaps=<GAPS>`。

## 失败或空结果判据

- `tshark` 无 RTSP 报文：端口不是 554/tcp、抓包接口错误、流量走 RTSPS/TLS（554 上为 TLS 握手）或采集窗未覆盖拉流；改用端口与接口核对，不能推断无流访问。
- 只有 `401 Unauthorized` 无 `DESCRIBE`/`PLAY` 成功：认证失败或未完成协商；记录 401 频次与来源，不记录 Basic 凭据内容。
- 只有 RTP UDP 包无 RTSP 请求：RTSP 控制通道在其他接口/网段或已加密，需补齐控制面采集再做会话关联。
- `Status-Code=461 Unsupported Transport`：客户端与设备传输方式不兼容，属协商失败而非权限绕过；461 连续出现可指向探测。
- RTP 码率计算异常偏高：可能把多路流或 UDP 其他协议计入同一会话；按 `ssrc` + 五元组分组后再比较，避免误报。
- 上游版本差异：RFC 2326 未涵盖 RTSPS（TLS）与 SRTP 部署形态，Live555/FFmpeg 各版本对 `GET_PARAMETER` 保活与 Digest 算法支持不同；写卡时按现场实现核对。ATT&CK ID 写卡时核对。

## 对应事件与日志字段

| 层次 | 字段 | 来源与前提 |
| --- | --- | --- |
| RTSP 请求/响应 | `method`、`Status-Code`、`Reason-Phrase`、`CSeq`、`Session`、`Transport`、`User-Agent`、`Authorization` 方案名、`WWW-Authenticate`、`Content-Type`、`Content-Length`、`Range`、`RTP-Info` | 被动抓包解析或设备/代理 RTSP 访问日志；禁止记录 `Authorization` 明文值 |
| SDP/媒体描述 | `m=`（媒体类型/端口/传输/PT）、`a=rtpmap`、`a=fmtp`、`b=`（带宽） | DESCRIBE 200 响应；TLS 加密时不可见 |
| RTP 传输 | `ssrc`、`pt`、`seq`、`timestamp`、`packet_size`、`packet_count`、`bit_rate`、`src_ip`、`dst_ip`、`src_port`、`dst_port` | 离线 pcap 聚合；仅元数据，不还原音视频内容 |
| 设备侧审计 | 登录/拉流记录中的 `user`、`src_ip`、`channel`、`start_time`、`end_time`、`result` | 依赖 NVR/摄像头是否开启审计日志与留存；字段名称依厂商核对 |

蓝队基线方向：RTSP 仅在内网受控网段开放、禁止 Basic 用于不可信网络、按设备台账登记允许拉流的客户端与时段、`ANNOUNCE`/`RECORD` 在无推流业务时默认告警、码率与 `ssrc` 会话数按设备型号建立基线。

## 来源与许可

- 来源 1：RFC 2326《Real Time Streaming Protocol (RTSP)》（IETF，1998-04，§10/§11），<https://www.rfc-editor.org/rfc/rfc2326.txt>；RFC 3550《RTP: A Transport Protocol for Real-Time Applications》（IETF，2003-07），<https://www.rfc-editor.org/rfc/rfc3550.txt>；许可 IETF Trust 文档条款（BCP 78）。
- 来源 2：Live555（<http://www.live555.com/>，`liveMedia` RTSPClient/RTSPServer，LGPL）；FFmpeg（<https://ffmpeg.org/>，`libavformat/rtsp.c`、`ffprobe`，LGPL/GPL 按构建）。本目录未归档上述上游原文，行号与版本细节写卡时核对。
- 取得时间：2026-12-24。许可：上述 RFC 与开源项目按各自许可使用，独立适用，不并入 MIT 内容；本检测映射为项目补写，MIT 许可。
- 适用条件：仅用于授权隔离网段的被动只读观测与检测字段设计；不主动探测第三方摄像头、不尝试默认口令、不解码或留存视频内容；RTSPS/SRTP 与厂商私有扩展需现场核对。
- 证据状态：文档核对。未采集真实 RTSP/RTP 流量、未运行 Live555/FFmpeg 服务或规则验证，样例均为合成值。

## 证据状态

证据状态：文档核对。依据 RFC 2326 §10/§11、RFC 3550 与 Live555/FFmpeg 公开口径设计检测映射；未采集真实流量、未运行服务或规则，样例均为合成值。
