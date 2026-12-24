# CCTV与视频监控

本目录保存闭路电视与视频监控系统（IPC、NVR/VMS、RTSP/ONVIF 流媒体与录像存储）的防守侧检测映射，侧重异常拉流、摄像机外联与录像完整性，不涉及破解摄像机口令或干扰监控。

## 目录

- [机制与源码拆解-ONVIF与RTSP.md](机制与源码拆解-ONVIF与RTSP.md)：ONVIF Profile S/T 能力查询、流 URI、WS-Security UsernameToken 与 RTSP Basic/Digest 鉴权机制及 go2rtc 源码拆解（R-DEEP-154）。
- [命令卡/设备与NVR只读核对.md](命令卡/设备与NVR只读核对.md)：大华/海康摄像机与 NVR/P2P 版本差异、默认凭据与固件更新边界核对（只读命令卡，R-DEEP-155）。
- [检测映射/视频监控检测映射.md](检测映射/视频监控检测映射.md)：非白名单 RTSP DESCRIBE/PLAY 拉流、同客户端多路并发拉流、摄像机网段外发大流量与 NVR 录像磁盘/时钟只读核查。
- [检测映射/README.md](检测映射/README.md)：检测映射目录索引。

## 来源与许可

本页为项目自写说明，许可 MIT；取得时间 2026-12-24；证据状态：文档核对。
