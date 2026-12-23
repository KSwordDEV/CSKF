# RFID 高频（13.56 MHz）读取与分析（R-RF-11）

- 服务：13.56 MHz RFID/NFC 标签识别与内存查看（ISO 14443-A / MIFARE Classic 等） ｜ 端口：无 IP 端口（Proxmark3 USB 串口 `-p <PM3_PORT>`） ｜ 动作：离线核对 Proxmark3 命令树、现场读卡识别、UID/内存块枚举与只读查看 ｜ 工具：`proxmark3`（Proxmark3 Iceman 分支客户端，命令树以本机版本为准） ｜ 适用系统与版本：Linux/macOS/Windows + Proxmark3 客户端与硬件；本机仅安装客户端且无设备，离线命令树与 `OFFLINE mode` 行为已核对 ｜ 前提：仅对自有或书面授权的标签/门禁卡做只读测试；不得克隆、写入或破解未授权卡片；现场读取前确认设备不连接门禁控制器或业务系统 ｜ 占位符：`<PM3_PORT>` ｜ 证据状态：文档核对

## 客户端与命令树核对

`proxmark3 --help`
条件：首次使用或更换客户端版本后，需要确认 `-p`、`-c`、`-t`、`--fulltext` 等启动参数时使用。
作用：输出 Proxmark3 客户端选项与离线模式提示；不同 Iceman 版本的子命令参数可能变化。
`proxmark3 -p <PM3_PORT> -t`
条件：需要列出当前客户端支持的所有顶层命令与子命令时使用。
作用：打印命令树（`hf`/`lf`/`data` 等）；离线也可执行，不访问硬件。
`proxmark3 -p <PM3_PORT> --fulltext`
条件：需要用完整文本列出所有命令/子命令名而非精简概览时使用。
作用：输出完整命令列表；用于核对当前版本是否存在某个 `hf`/`lf` 子命令。
`proxmark3 -p <PM3_PORT> -c "hf help"`
条件：需要查看 HF 命令组的简短帮助与子命令签名时使用。
作用：输出 HF 子命令；离线时可能同时报告无法连接设备，但帮助文本仍可读。

## 高频标签识别

`proxmark3 -p <PM3_PORT> -c "hf search"`
条件：已连接 Proxmark3 天线并放置授权标签，需要识别 13.56 MHz 标签类型与 UID 时使用。
作用：依次测试常见 HF 协议；本机无设备离线执行时输出 `[...] OFFLINE mode...`、`Sending bytes to proxmark failed - offline` 与 `No known/supported 13.56 MHz tags found`。
`proxmark3 -p <PM3_PORT> -c "hf tune"`
条件：读卡前需要评估天线电压/谐振状态或调整标签距离时使用。
作用：输出调谐读数；读数明显偏低或波动时先检查天线连接、卡片位置和环境金属干扰。
`proxmark3 -p <PM3_PORT> -c "hf 14a info"`
条件：`hf search` 已识别为 ISO 14443-A 标签，需要读取 UID、ATQA/SAK 与协议信息时使用。
作用：输出 14A 卡的主要识别字段；可据此判断标签是否可能为 MIFARE Classic/DesFire/NTAG，但具体型号仍需结合内存命令核对。
`proxmark3 -p <PM3_PORT> -c "hf 14a list"`
条件：需要查看最近一次 14A 通信记录（帧方向、数据与 CRC/应答）时使用。
作用：以列表显示收发帧；用于排查卡片是否响应请求与命令是否超时。
`proxmark3 -p <PM3_PORT> -c "hf 14a reader"`
条件：仅需要发起最小 14A 请求并读取 UID/ATQA/SAK，不做深层枚举时使用。
作用：发送读取命令并输出卡片应答；比完整 search 更简单，仍应确认目标标签归属。
`proxmark3 -p <PM3_PORT> -c "hf 14a ndefread"`
条件：已识别为 14A NDEF 标签并需要读取公开 NDEF 内容时使用。
作用：输出 NDEF 记录；部分标签需要先完成认证/读取能力，失败时核对能力容器与访问权限。

## MIFARE Classic 只读查看

`proxmark3 -p <PM3_PORT> -c "hf mf info"`
条件：已确认标签为 MIFARE Classic 或兼容类型，需要查看 UID、卡片类型、扇区数与密钥/ACL 信息时使用。
作用：输出 MIFARE Classic 概要；只读识别不会修改卡片，但卡片可能要求先认证某扇区。
`proxmark3 -p <PM3_PORT> -c "hf mf chk --1k"`
条件：仅对自有标签并已获准测试默认/常见密钥时使用。
作用：对 1K 标签执行默认密钥检查；会产生大量读请求，测试应限时并在隔离环境进行。
`proxmark3 -p <PM3_PORT> -c "hf mf dump"`
条件：已获准读取并需要在本地保存标签内存副本时使用。
作用：按要求读取/导出扇区块数据；输出文件含受保护数据，应按敏感凭据保存。
`proxmark3 -p <PM3_PORT> -c "hf mf hardnested"`
条件：仅在对自有标签进行授权安全评估、需要核对嵌套认证强度时使用。
作用：进入 hardnested 攻击子流程；离线/无硬件无法执行，且不能用于未授权卡片。
`proxmark3 -p <PM3_PORT> -c "hf mf view"`
条件：已有此前导出的 mfd/dump 文件，需要离线查看扇区与权限位时使用。
作用：交互查看内存；若使用文件参数，以当前版本 `hf mf view` 帮助为准。
`proxmark3 -p <PM3_PORT> -c "hf mf help"`
条件：需要确认当前版本 `chk`/`dump`/`rdbl`/`view` 的确切 block、key 与文件参数时使用。
作用：输出 MIFARE Classic 子命令帮助；执行块级命令前应先核对参数，避免误写。

## 预期输出与失败分支

13.56 MHz 只是频段，包含 ISO 14443-A/B、ISO 15693、MIFARE Classic/DesFire、NTAG 等多种协议；`hf 14a info` 的 SAK/ATQA 可以辅助判断，但不能仅凭 SAK 确定存储结构与安全能力。MIFARE Classic 的每个扇区有独立 Key A/Key B 与访问位，`Key A` 在部分配置下不可读、`Key B` 可用于读/写/认证，读取能力取决于授权测试的已知密钥与标签配置；不要为了“完整导出”而反复尝试可能锁定卡片或影响门禁的写/认证操作。NTAG/NDEF 标签可能有静态锁位或一次性可编程（OTP）区域，写入后不可逆。Proxmark3 客户端版本与硬件固件必须匹配，离线模式只验证客户端命令树，不能证明硬件支持某个协议。

- `OFFLINE mode`/`Sending bytes to proxmark failed - offline`：未连接 Proxmark3、`<PM3_PORT>` 错误、固件未刷或串口权限不足；检查端口与 `dmesg`，离线命令树可继续用于核对但不代表读卡成功。
- `No known/supported 13.56 MHz tags found`：无标签、标签距离/角度不对、天线未接、卡片非 13.56 MHz 或为不支持协议；先 `hf tune` 与移动卡片，不要直接执行攻击命令。
- `hf 14a info` 超时/无应答：卡片未处于场区、为 B 型或不同协议、天线调谐差或卡片休眠；用 `hf search` 先确认协议，休眠卡按授权文档处理。
- MIFARE 认证失败/密钥拒绝：所用密钥不对、Key A 不可读或卡片访问位限制；只读评估应记录为受保护状态，不要盲目尝试写操作。
- `hf mf dump` 失败：存在未解出的扇区/密钥、卡片被锁或数据不完整；检查输出中的错误扇区，不要把部分 dump 当作完整镜像。
- `hf mf view` 无法打开文件：路径/文件名或参数格式不对、dump 格式不受支持；用 `hf mf help` 核对参数。
- 读卡后门禁或标签异常：立即停止并保留现场状态，联系授权方核对；不要继续尝试写入或克隆。

## 对应检测观测

- 门禁/读卡器日志：一张卡在短时间被多个协议探测、认证失败次数异常或读卡器记录到重复 UID 轮询；只读测试也应在授权窗口内记录。
- 现场物理审计：Proxmark3 设备、天线、笔记本电脑与授权人员记录；测试前后核对标签与门禁状态。
- 端点与 USB：主机上 `proxmark3` 进程、串口设备插拔与导出文件（dump/view 文件）创建；EDR/auditd 可关联时间线。
- 射频侧：临近读卡器或频谱工具可能观察到 13.56 MHz 载波/调制变化，但无专用设备时不要用主机日志声称已捕获 RF 帧。
- 数据保护：UID、扇区数据、门禁密钥与 NDEF 内容属于敏感信息；报告只保留必要脱敏字段。

## 来源与许可

- 本机工具核对：`proxmark3 --help`、`proxmark3 -t` 命令树、`proxmark3 -c "hf search"` 离线输出（Proxmark3 Iceman 客户端，本机无硬件，2026-12-23）；`hf 14a`/`hf mf` 子命令来自本机命令树输出。
- 来源文档：Proxmark3 Iceman 上游文档、NXP MIFARE Classic/ISO 14443-A 公开资料。
- 许可：Proxmark3 客户端按其上游许可（GPL/相关开源许可）；本卡文字与组织采用 MIT。仅用于授权标签与隔离测试。
