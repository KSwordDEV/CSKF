# 楼宇自控检测映射

本目录保存楼宇自控与 BAS/BA 协议（BACnet/IP 等）的防守侧网络检测映射，仅做流量被动观测与只读核对，不向楼宇控制器下发写命令。

- [BAS检测映射.md](BAS检测映射.md)：BACnet/IP 非白名单控制源 WriteProperty/DeviceCommunicationControl/ReinitializeDevice、异常广播 Who-Is 扫描与控制网段外联的 Suricata 规则与离线脚本。

## 来源与许可

本页为项目自写说明，许可 MIT；取得时间 2026-12-24；证据状态：文档核对。
