# 楼宇自控

本目录收录楼宇自控与现场总线的报文结构、寻址与命令帧机制拆解（KNX、LonWorks/DALI、BACnet），全部基于固定提交开源解析器/协议栈的静态摘录或来源报告；只用于授权仿真台与自有隔离设备核对，不连接生产楼宇总线、不执行写入。

<!-- kb-navigation:start -->

- [机制与源码拆解-KNX.md](机制与源码拆解-KNX.md)（R-DEEP-150：KNXnet/IP 3671、KNX IP Secure 与 Device Authentication Code）
- [机制与源码拆解-LonWorks与DALI.md](机制与源码拆解-LonWorks与DALI.md)（R-DEEP-151：LonTalk/UMIP、Neuron ID 与 DALI/DALI-2 寻址）
- [机制与源码拆解-BACnet.md](机制与源码拆解-BACnet.md)（R-DEEP-152：BVLC/NPDU/APDU、Who-Is/ReadProperty/COV/WriteProperty 与 BACnet/SC）
- [拆解注释/README.md](拆解注释/README.md)（R-DEEP-153：门禁控制器与 HVAC/BA 映射）
- [上游原文/README.md](上游原文/README.md)（R-DEEP-150/151/152 上游清单与校验）
- [../命令卡/BACnet只读发现.md](../命令卡/BACnet只读发现.md)（R-DEEP-152 只读命令卡）

<!-- kb-navigation:end -->

## 检测映射

- [检测映射/BAS检测映射.md](检测映射/BAS检测映射.md)：BACnet/IP 非白名单 WriteProperty、设备通信控制与异常广播 Who-Is 检测映射（B-DEEP-102，`文档核对`）。
