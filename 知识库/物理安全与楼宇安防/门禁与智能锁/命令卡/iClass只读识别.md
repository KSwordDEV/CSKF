# iClass 只读识别（R-DEEP-141）

- 服务：13.56 MHz iClass / Picopass 与 Seos 卡片只读识别 ｜ 端口：无 IP 端口（Proxmark3 USB 串口 `-p <PM3_PORT>`） ｜ 动作：核对 `hf iclass`/`hf seos` 命令树、读取卡片/读卡器信息线索、查看已记录通信列表；不执行写入、模拟、密钥恢复 ｜ 工具：`proxmark3`（Proxmark3 Iceman 客户端） ｜ 适用系统与版本：Linux/macOS/Windows + Proxmark3 Iceman 客户端与硬件；本卡依据固定提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23` 的源码静态核对，本机无设备 ｜ 前提：仅对自有或书面授权的 iClass/Seos 卡片或读卡器读取；不得克隆、写入、模拟或用于未授权门禁；操作前确认门禁控制器不受影响 ｜ 占位符：`<PM3_PORT>`、`<DUMP_FILE>`、`<OID>` ｜ 证据状态：文档核对

## 命令树与只读识别

`proxmark3 --help`
条件：首次使用或更换客户端后，需要确认 `-p`、`-c`、`-t` 等启动参数与离线模式提示时使用。
作用：输出客户端全局选项；版本差异会影响子命令参数名。
`proxmark3 -p <PM3_PORT> -t`
条件：需要列出当前客户端支持的所有命令树、确认是否存在某个 `hf iclass`/`hf seos` 子命令时使用。
作用：打印命令树；离线也可执行，不证明硬件已连接。

`proxmark3 -p <PM3_PORT> -c "hf iclass help"`
条件：首次使用或更换客户端版本后，需要确认当前版本 `hf iclass` 子命令与参数（尤其避免误触写/模拟类子命令）时使用。
作用：输出 `hf iclass` 子命令列表；离线模式也能读取帮助文本，不能证明硬件已连接。
`proxmark3 -p <PM3_PORT> -c "hf iclass info"`
条件：已连接 HF 天线并放置授权 iClass 卡片，需要查看 CSN/头部识别信息时使用。
作用：读取卡片基础信息；本卡不验证硬件响应，实际输出字段与版本相关。
`proxmark3 -p <PM3_PORT> -c "hf iclass reader"`
条件：需要以读卡器侧方式发起只读识别、观察卡片是否响应时使用。
作用：输出读卡识别结果；只读操作不改变卡片内容，但不要对非授权或未知归属卡片执行。
`proxmark3 -p <PM3_PORT> -c "hf iclass list"`
条件：已有最近会话的通信记录，需要查看已捕获的收发帧/参数线索时使用。
作用：列出最近捕获的通信列表；不主动发起写操作，是否含敏感 CSN/CC 数据按门禁凭据保护。
`proxmark3 -p <PM3_PORT> -c "hf iclass view"`
条件：已有之前导出的 dump 文件并需要离线查看其内容时使用；文件参数与交互方式先以 `hf iclass help` 为准。
作用：交互查看导出文件；占位符 `<DUMP_FILE>` 的实际文件路径/参数需按当前版本帮助核对，不要提交真实 dump 到仓库。

## Seos 只读识别入口

`proxmark3 -p <PM3_PORT> -c "hf seos info"`
条件：已确认卡片为 Seos 或需要核对 Seos 识别信息，且只做只读读取时使用。
作用：输出 Seos 卡片识别线索；不改变卡片内容，keyset 与密钥参数不在卡上读取。
`proxmark3 -p <PM3_PORT> -c "hf seos gdf"`
条件：需要查看 Seos 全局数据文件/应用标识线索且不发起写入时使用。
作用：读取全局数据文件信息；参数与输出以当前客户端 `hf seos help` 核对。
`proxmark3 -p <PM3_PORT> -c "hf seos pacs"`
条件：需要查看 Seos PACS 数据（门禁凭据相关字段）时使用；输出按敏感门禁凭据处理。
作用：读取 PACS 数据线索；不写入卡片，不记录可复用的真实凭据到仓库。
`proxmark3 -p <PM3_PORT> -c "hf seos adf -o <OID>"`
条件：已从 `hf seos gdf`/帮助确认应用 OID、客户端已加载授权 keyset（`--privacy-key`/`--auth-key` 槽位按需指定），且只需要选择并读取应用信息时使用。
作用：按 OID 选择 ADF 读取；默认 privacy/auth 槽位为 0，未加载有效 keyset 时认证失败属预期，不得据此反复尝试猜测密钥。
`proxmark3 -p <PM3_PORT> -c "hf seos list"`
条件：已有最近会话的 Seos 通信记录，需要查看已捕获列表时使用。
作用：列出捕获记录；不主动写入，日志按授权要求清理。
- 禁止的 Seos 子命令：`write`、`sim`、`managekeys`、`sam` 等（源码位于 `client/src/cmdhfseos.c` 与 `armsrc/seos.c`），会写入卡片或密钥，不在本卡范围。

## 允许与禁止的子命令边界

- 允许：`help`、`info`、`reader`、`list`、`view` 等纯识别/查看类入口，以及离线帮助核对。
- 禁止（超出只读测试范围）：`wrbl`、`esetblk`、`eload`、`restore`、`creditepurse`、`sim`、`tagsim`、`loclass`、`tear`、`blacktears` 等写入、模拟或密钥恢复类子命令；其源码位于 `client/src/cmdhficlass.c`，会在设备或卡片上产生持久状态变化。
- Seos 识别仅走 `hf seos` 的只读识别/帮助入口；密钥派生与 keyset 配置不在本卡范围，见 [拆解注释/01-iClass与Seos.md](../拆解注释/01-iClass与Seos.md)。

## 预期输出与失败分支

正常只读识别应输出命令帮助或卡片识别字段；本机无 Proxmark3 硬件，离线执行会报告 `OFFLINE mode`/无法连接设备，属于预期失败分支。

- `OFFLINE mode`/`Sending bytes to proxmark failed - offline`：未连接 Proxmark3 或 `<PM3_PORT>` 错误；检查端口与客户端/固件版本，不要据此推断卡片无响应。
- `No card found`/无应答：卡片未进入场区、天线未接或调谐不良、卡片非 13.56 MHz/iClass、位置角度不对；先核对天线与卡片归属，再重试只读识别。
- `hf iclass help` 缺少预期子命令：客户端版本与本文固定提交不同；以本机帮助为准并记录版本，不要猜测参数。
- 识别结果出现格式解析差异/多候选：可能是卡片为 Legacy/Standard 变体或非 iClass 兼容卡；记录原始输出并按授权流程核对，不要改用写/模拟子命令验证。
- 门禁读卡器异常或合法卡被拒：立即停止测试，断开 Proxmark3，保留原始输出与时间窗，通知授权方；按读卡器备份恢复原始配置（读卡格式、密钥集、站点 FC/CSN 配置），断电重启并用授权原卡复核。**读卡器恢复使用授权方备份流程，不执行配置卡写操作或主密钥重置**；卡片若被误写或状态异常，保持原样不要尝试写入修复。
- 清理：删除本地临时导出/日志中不必要的 CSN/CC/MAC 数据；确认测试后卡片仍可被原门禁系统正常识别。

- 只读测试后核对卡片是否仍可被原门禁系统识别；若发现读卡失败或配置漂移，按上节恢复流程处理，不改写卡片。
- 记录客户端版本、固定提交与执行时间窗；输出中出现的 CSN、CC、MAC、PACS 数据、密钥集索引只保留必要脱敏样本，测试后清理临时文件。
- 若同一张卡同时支持 iClass 与 Seos，先分别用 `hf 14a info` 确认协议响应，再选择对应只读子命令；不要把 `hf iclass` 命令用于 Seos 卡片，以免产生非预期写/模拟请求。

## 对应检测观测

- 门禁/读卡器日志：同一 CSN 短时间多次读取、认证/权限失败、卡片被多个读卡器重复识别、读卡器重启或离线；核对授权测试时间窗与人员记录。
- 主机审计：`proxmark3` 进程、USB 串口设备热插拔、`hf iclass` 命令历史、导出文件创建；EDR/`auditd` 可关联时间线。
- 物理现场：Proxmark3/天线、人员与卡片交接记录；测试前后核对卡片与读卡器状态。
- 数据保护：CSN、CC、MAC、dump 文件与 Seos keyset 属于门禁凭据，按敏感数据加密保存并脱敏报告。
- ATT&CK 技术 ID：写卡时核对；本文不猜测编号。

## 来源与许可

- 上游：Proxmark3 Iceman，<https://github.com/RfidResearchGroup/proxmark3>，提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`，取得 2026-12-24；GPL-3.0（`LICENSE.txt`），**独立归档，不并入自写 MIT 内容**；归档与校验见 [上游原文/README.md](../上游原文/README.md)、[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 拆解与 hashcat 格式说明见 [拆解注释/01-iClass与Seos.md](../拆解注释/01-iClass与Seos.md)。
- 许可：本卡文字与组织采用 MIT；工具按其上游许可。仅用于授权自有卡片的只读识别与防御评估；证据状态：文档核对。
