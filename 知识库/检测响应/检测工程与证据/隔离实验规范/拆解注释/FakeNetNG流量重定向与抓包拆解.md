# FLARE FakeNet-NG 流量重定向与抓包机制拆解

对应归档原文：
- [`../上游原文/flare-fakenet-ng/default.ini`](../上游原文/flare-fakenet-ng/default.ini)（361 行，提交 `7c8e006198b9df6e7b511140288fc5113c25d729`）
- [`../上游原文/flare-fakenet-ng/windows.py`](../上游原文/flare-fakenet-ng/windows.py)（338 行，同提交）

在完全断网的隔离实验环境中，许多样本或测试脚本一旦 DNS 解析失败就会直接退出，无法触发后续行为与主机遥测。Mandiant 开源的 `FLARE FakeNet-NG` 通过拦截外发流量并将其重定向至本地/同网段模拟监听器，同时自动落盘完整 PCAP，是隔离环境 Sinkhole 的核心参考实现。

## 1. `default.ini` 核心隔离与取证参数

- **L4 `[FakeNet]` 与 L8 `DivertTraffic: Yes`**：总开关，决定是否启用底层流量重定向引擎；若设为 `No`，FakeNet-NG 仅作为被动监听器运行，无法截获硬编码 IP 或非默认端口的外联。
- **L13 `[Diverter]` 与 L25–L27 `NetworkMode`**：
  - **L27 `NetworkMode: SingleHost`（Windows 默认）**：在被测 Windows 主机本机通过 WinDivert 驱动拦截出站流量并回环给本机 FakeNet 监听器，适合单机快速静态/动态分析，但缺点是分析工具与样本同处同一 OS 内核空间（样本可检测或终止 FakeNet 进程）。
  - **L25 `# NetworkMode: MultiHost`（Linux 网关模式）**：将独立的隔离网关虚拟机作为默认网关与 DNS 服务器，利用 `iptables`/`NFQUEUE` 拦截整段隔离网段的流量；对被测 Windows 主机完全透明，抗对抗检测能力显著强于 `SingleHost`。
- **L75 `DumpPackets: Yes` 与 L76 `DumpPacketsFilePrefix: packets`**：自动将截获并重定向的流量保存为标准 `.pcap` 文件，直接满足 H5 证据包对原始网络取证文件的要求，且可直接导入 Wireshark、Suricata 或 Zeek 进行离线规则验证（参见 [H3 网络检测与协议日志](../../网络检测与协议日志/README.md)）。

## 2. `windows.py`：基于 WinDivert 的 Windows 流量劫持实现

- **L3 注释与 L88 `class Diverter(DiverterBase, WinUtilMixin)`**：Windows 侧重定向器继承通用基类，底层依赖内核态网络包拦截驱动 **WinDivert**（L122 / L128 初始化过滤规则与驱动句柄）。
- **L166 与 L173 `def divert_thread(self):`**：启动独立工作线程循环从 WinDivert 句柄读取匹配过滤条件的出站/入站数据包。
- **L182 `pkt = WindowsPacketCtx('divert_thread', wdpkt)`**：将原始 WinDivert 数据包封装为上下文对象，动态修改目标 IP/端口、重新计算 IP/TCP/UDP 校验和后再重新注入协议栈，使目标进程以为自己成功连上了真实的远端服务器。
- **工程注意**：在 `SingleHost` 模式下，WinDivert 驱动本身会在 Windows 系统日志与 Sysmon Event ID 6（`DriverLoad`）中留下加载记录，因此在整理实验主机遥测证据时，必须将 `WinDivert` 驱动加载与 `fakenet.exe` 进程明确标注为**实验基础设施噪声**，避免误判为样本行为。
