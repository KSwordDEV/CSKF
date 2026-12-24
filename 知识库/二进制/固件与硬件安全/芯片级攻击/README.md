# 芯片级攻击

本目录收录 chip-off/PCB 逆向、功耗侧信道与故障注入的机理、判据和防护设计。全部内容仅用于自有或已获书面授权的隔离靶场与一次性测试板。

| 编号 | 文档 | 主题与证据状态 |
| --- | --- | --- |
| R-DEEP-071 | [chip-off与PCB逆向.md](chip-off与PCB逆向.md) | BGA 拆焊、X-ray/显微检查、飞线与板载总线抓取的流程、前提、损坏风险与复现边界（`来源报告`） |
| R-DEEP-073 | [故障注入与防护.md](故障注入与防护.md) | ChipWhisperer Husky 时钟/电压毛刺、EMFI 机理、成功判据分组与双轨校验/冗余计算/重试计数防护（`静态摘录`） |
| R-DEEP-072 | [代码卡/DPA-CPA与ChipWhisperer.md](代码卡/DPA-CPA与ChipWhisperer.md) | DPA/CPA/TVLA 原理、AES-128 汉明重量模型、迹对齐与固定/随机明文对照代码卡（`文档核对`） |

上游原文见 [上游原文/README.md](上游原文/README.md)（flashrom、sigrok-cli 0.7.2、ChipWhisperer 5.7.0，独立归档，不并入自写 MIT 内容）。相关命令卡见 [Flash提取.md](../命令卡/固件命令卡/Flash提取.md)、[板级总线与电平判读.md](../命令卡/固件命令卡/板级总线与电平判读.md)；调试认证见 [JTAG-SWD机制与配置.md](../调试与电路/JTAG-SWD机制与配置.md)。
