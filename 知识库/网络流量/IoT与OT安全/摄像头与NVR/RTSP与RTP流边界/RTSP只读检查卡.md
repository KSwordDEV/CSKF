# RTSP 与 RTP 只读检查卡

适用系统与版本：RFC 2326（§10/§11）、RTP（RFC 3550）；工具 `tcpdump` 4.99+、`tshark` 4.x、可选 `ffprobe`（FFmpeg 6.x/7.x，仅在授权隔离靶场只读拉流）；摄像头/NVR RTSP 554/tcp 与动态 RTP UDP 端口 ｜ 权限与前提：被动抓包需 `CAP_NET_RAW`/`CAP_NET_ADMIN` 或管理员权限；`ffprobe` 仅对自有隔离测试设备与一次性只读凭证执行，不写设备配置、不保存音视频帧；不尝试默认口令、不对生产网段主动发包 ｜ 完整命令：`tcpdump`、`tshark -r`、`ffprobe -show_entries`（见下文）｜ 预期输出或字段样例：`rtsp.method`、`rtsp.status`、`rtsp.user_agent`、`rtsp.session`、`rtsp.transport`、`sdp`、`rtp.ssrc`、`rtp.p_type`、`avg_bit_rate` ｜ 失败或空结果判据：RTSPS/TLS 下无明文 RTSP 字段；抓包接口或端口错误返回空；`ffprobe` 报 `401 Unauthorized`/`Connection refused` 需核对授权与端口，不等于设备异常；空结果不能推断无流访问 ｜ 对应事件与日志字段：`<EVENT_ID>`=`DESCRIBE`/`SETUP`/`PLAY`/`TEARDOWN`/`GET_PARAMETER`/`SET_PARAMETER`/`ANNOUNCE`/`RECORD`；字段 `Status-Code`、`CSeq`、`Session`、`Transport`、`User-Agent`、`Content-Type`、`RTP-Info`、`ssrc`、`pt`、`bit_rate`；`<LOG_PATH>`、`<PCAP_PATH>`、`<EVENT_ID>`（写卡时核对）｜ 来源与许可：RFC 2326/RFC 3550、tcpdump/Wireshark 与 FFmpeg 手册，取得时间 2026-12-24；IETF Trust BCP 78、BSD-3-Clause/GPL/LGPL 按工具许可，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-014`；字段判据与规则方向见 [RTSP检测映射.md](RTSP检测映射.md)。

## 适用系统与版本

- 本卡以被动离线解析为主，避免向摄像头/NVR 发送认证或控制命令；`ffprobe` 一行只在自有隔离测试设备需要核对码率与媒体描述时使用。
- RFC 2326 的 `DESCRIBE`/`SETUP`/`PLAY` 交互与 SDP 描述对应 `tshark` 的 `rtsp`、`sdp`、`rtp` 协议树；字段名随 Wireshark 版本略有差异，写卡时以 `tshark -G fields | grep rtsp` 核对。
- 示例地址仅使用 `192.0.2.0/24`、`198.51.100.0/24` 与 `127.0.0.1`。

## 权限与前提

- 占位符：`<IFACE>`、`<PCAP_PATH>`、`<LOG_PATH>`、`<DEVICE_IP>`、`<RTSP_PORT>`、`<STREAM_PATH>`、`<USER>`、`<PASS>`、`<EVENT_ID>`。
- 只读边界：不执行 `RECORD`/`ANNOUNCE`，不修改设备配置，不导出视频帧；`<USER>`/`<PASS>` 仅作占位，禁止在正式文档中写真实口令，实际使用时从受控环境注入。
- 原始 pcap 与日志含设备 IP 与媒体元数据，保存在 `<LOG_PATH>` 或 `work/`，不提交正式知识库。

## 完整命令

```bash
# 0) 工具与接口核对（只读）
tcpdump --version 2>&1 | head -2
tshark --version | head -2
ip link show

# 1) 授权隔离网段被动抓包：RTSP 554/tcp 与 RTP 常见 UDP 端口范围（按现场调整）
sudo tcpdump -nn -i <IFACE> -s 0 -w <PCAP_PATH> \
  '(tcp port <RTSP_PORT>) or (udp portrange 40000-50000)' -c 1000

# 2) 离线提取 RTSP 方法、状态码、User-Agent、Session 与传输参数
tshark -r <PCAP_PATH> -Y 'rtsp' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst \
  -e rtsp.method -e rtsp.status -e rtsp.cseq -e rtsp.user_agent \
  -e rtsp.session -e rtsp.transport -e rtsp.content_type > <LOG_PATH>

# 3) 离线提取 SDP 媒体行与带宽字段（仅元数据，不还原视频）
tshark -r <PCAP_PATH> -Y 'sdp' \
  -T fields -e frame.time_epoch -e ip.src -e sdp.media -e sdp.media_attr_rtpmap -e sdp.bandwidth > <LOG_PATH>

# 4) 离线聚合 RTP 会话统计（ssrc、payload type、包数与码率方向）
tshark -r <PCAP_PATH> -q -z rtp,streams > <LOG_PATH>
```

参数就地说明：`-s 0` 抓完整帧供离线字段解析，正式输出只取元数据列；`-Y 'rtsp'`/`'sdp'` 为显示过滤器；`-q -z rtp,streams` 输出 RTP 流汇总（含 SSRC、PT、包数、带宽估计），具体列随 Wireshark 版本核对。

```bash
# 5) 仅在自有隔离测试设备：只读核对媒体描述与码率（不保存媒体流）
ffprobe -v error -rtsp_transport tcp -show_entries \
  'format=format_name,bit_rate:stream=index,codec_name,width,height,r_frame_rate,bit_rate' \
  -of default=noprint_wrappers=1 \
  'rtsp://<USER>:<PASS>@<DEVICE_IP>:<RTSP_PORT>/<STREAM_PATH>'
```

参数就地说明：`-rtsp_transport tcp` 减少 UDP 端口协商不确定性；`-show_entries` 只输出容器与流元数据；命令会向授权测试设备发起一次只读 `DESCRIBE`/`SETUP` 协商，不保存音视频内容；凭据由受控环境提供，不写入脚本或文档。

## 预期输出或字段样例

`tshark` RTSP 合成输出（制表符分隔）：

```text
1766553600  192.0.2.45  198.51.100.10  DESCRIBE  <NULL>  1  <CLIENT_UA>  <NULL>  <NULL>  application/sdp
1766553600  198.51.100.10  192.0.2.45  <NULL>  200  1  <NULL>  <NULL>  <NULL>  application/sdp
1766553601  192.0.2.45  198.51.100.10  SETUP  <NULL>  2  <CLIENT_UA>  <SESSION_ID>  RTP/AVP;unicast;client_port=<P>-<P1>  <NULL>
1766553601  192.0.2.45  198.51.100.10  PLAY  <NULL>  3  <CLIENT_UA>  <SESSION_ID>  <NULL>  <NULL>
```

`sdp` 合成样例：`sdp.media=video <RTP_PORT> RTP/AVP 96`、`sdp.media_attr_rtpmap=a=rtpmap:96 H264/90000`、`sdp.bandwidth=b=AS:<BITRATE_KBPS>`。`-z rtp,streams` 合成样例：`192.0.2.45:<P> -> 198.51.100.10:<RTP_PORT> SSRC=0x<SSRC> PT=96 packets=<COUNT> avg_bitrate=<BITRATE_KBPS>`。

## 失败或空结果判据

- `tcpdump` 报 `Permission denied`：缺抓包权限，改用授权抓包账户；不绕过权限控制。
- `tshark -Y 'rtsp'` 无输出：端口非 554/tcp、流量为 RTSPS/TLS 或采集窗口未覆盖拉流；先用 `tcpdump -nn -i <IFACE> 'tcp port <RTSP_PORT>' -c 20` 确认是否有 TLS/明文字节。
- `tshark -Y 'sdp'` 无输出：DESCRIBE 未完成或响应为 401/404；查 RTSP `Status-Code`。
- `-z rtp,streams` 无结果：RTP 不在所抓 UDP 端口范围，或采用 RTP over TCP interleaved（此时需对流二进制做 RTP 解析，且不能误把控制字节计入码率）。
- `ffprobe` 报 `401 Unauthorized` / `Invalid data found`：凭据或路径错误、Digest 算法不兼容或设备只支持 RTSPS；先核对授权与 `rtsp_transport`，空结果不等于设备异常。
- `ffprobe` 报 `Connection refused`：端口未监听或防火墙拒绝；按资产台账核对，不转为端口爆破。
- 码率异常：多路流/其他 UDP 协议混入会造成高估，先按 SSRC 与五元组分组。RFC 2326 未定义 RTSPS/TLS 明文可见性，现场实现写卡时核对。

## 对应事件与日志字段

字段与 `<EVENT_ID>` 占位见 [RTSP检测映射.md](RTSP检测映射.md)；本卡采集 `rtsp.method`/`rtsp.status`/`rtsp.user_agent`/`rtsp.session`/`rtsp.transport`、`sdp.media`/`sdp.bandwidth`、`rtp.ssrc`/`rtp.p_type`/`bit_rate`。原始结果写 `<LOG_PATH>` 或 `<PCAP_PATH>`，正式文档只保留合成样例。

## 来源与许可

- 来源：RFC 2326《Real Time Streaming Protocol (RTSP)》（IETF，1998-04，§10/§11，<https://www.rfc-editor.org/rfc/rfc2326.txt>）；RFC 3550《RTP》（IETF，2003-07，<https://www.rfc-editor.org/rfc/rfc3550.txt>）；tcpdump 手册（<https://www.tcpdump.org/manpages/tcpdump.1.html>，BSD 3-Clause）；Wireshark `tshark` 手册（<https://www.wireshark.org/docs/man-pages/tshark.html>，GPL-2.0）；FFmpeg `ffprobe` 手册（<https://ffmpeg.org/ffprobe.html>，LGPL/GPL 按构建）。取得时间：2026-12-24。
- 许可：RFC 受 IETF Trust BCP 78 约束；各工具按各自许可独立使用，不并入自写 MIT 内容；本卡项目补写部分 MIT。
- 适用条件：仅用于自有或已授权隔离网段的被动只读核对；`ffprobe` 仅用于自有测试设备元数据读取；不对第三方摄像头/NVR 发送 RTSP 请求、不尝试默认口令、不保存视频画面；上游源码与字段列写卡时核对。
- 证据状态：文档核对。未抓包、未运行 `tshark`/`ffprobe` 或规则验证，样例均为合成值。

## 证据状态

证据状态：文档核对。只读命令依据 RFC 2326/RFC 3550 与 tcpdump/tshark/ffprobe 手册；未抓包、未运行命令或规则验证，样例均为合成值。
