# NFC 与 MIFARE Classic 只读测试（R-RF-13）

- 服务：NFC 标签/读卡器接口识别、MIFARE Classic 只读内存测试 ｜ 端口：无 IP 端口（USB NFC 读卡器经 libnfc/nfcpy） ｜ 动作：列出 NFC 前端、运行 mfoc 默认/已知密钥读取、mfcuk 只读测试与结果完整性核对 ｜ 工具：`mfoc` 0.10.7、`mfcuk` 0.3.8、`nfc-list`（libnfc）、`nfcpy`（Python） ｜ 适用系统与版本：Linux + libnfc 兼容 PC/SC 或 USB 读卡器；本机已解包核对 `mfoc`/`mfcuk` 帮助，nfcpy 与 libnfc CLI 未安装（文档核对） ｜ 前提：仅对自有/书面授权 NFC 标签；读卡器驱动与固件兼容；mfoc/mfcuk 只做只读测试，禁止写回、克隆或改动扇区尾块/保护位；NTAG 的锁位与 OTP 写入不可逆 ｜ 占位符：`<KEY_HEX>`、`<OUTPUT_MFD>`、`<SECTOR>`、`<OUTPUT_DUMP>`、`<LOG_FILE>`、`<PROBES>` ｜ 证据状态：文档核对

## 前端与接口识别

`nfc-list -v`
条件：已安装 libnfc 工具并连接兼容 NFC 读卡器，需要确认库识别到的设备与标签 ATR/UID 时使用。
作用：列出 NFC 前端与场区标签；本机未安装 `nfc-list`，实际可用性依发行版 libnfc-tools 包。
`python3 -c "import nfc; clf=nfc.ContactlessFrontend('usb'); print(clf.device)"`
条件：已安装 nfcpy 且需要确认 Python 能打开 USB NFC 前端时使用。
作用：打印 nfcpy 识别的设备信息；导入失败表示未安装或当前环境无 USB 访问权限。
`mfoc -h`
条件：需要核对该版本支持的密钥文件、探针数与输出参数时使用。
作用：输出 mfoc 帮助（`-k`、`-f`、`-P`、`-T`、`-O`、`-D` 等）；参数位率/默认密钥行为以本机帮助为准。
`mfcuk -h`
条件：需要核对 mfcuk 的 `-C`、`-R`、`-o`、`-p` 等选项时使用。
作用：输出 mfcuk 帮助；确认目标扇区、日志与输出参数后再执行测试。

## MIFARE Classic 只读测试

`mfoc -O <OUTPUT_MFD>`
条件：读卡器已连接、卡片放在场区且仅做默认密钥只读测试时使用。
作用：以默认密钥尝试导出 MIFARE Classic 内存到 `<OUTPUT_MFD>`；若部分扇区未解出，输出可能不完整，不应作为完整镜像。
`mfoc -k <KEY_HEX> -O <OUTPUT_MFD>`
条件：已获授权并知道某个扇区测试密钥（十六进制）时使用。
作用：从指定密钥出发执行只读认证与导出；密钥与输出文件属于敏感数据，勿写入仓库或日志。
`mfoc -P <PROBES> -O <OUTPUT_MFD>`
条件：需要调整每个扇区的探测/尝试次数以改善读取稳定性时使用。
作用：增加或减少探测次数；更高的探针数会增加读卡时间与卡片交互次数，应限时并观察卡片状态。
`mfcuk -C -R <SECTOR>:A -o <OUTPUT_DUMP> -v`
条件：仅对自有标签、需要按指定扇区与密钥类型（A/B）执行只读测试时使用。
作用：以 `-C` 模式针对 `<SECTOR>` 的 A 密钥运行 mfcuk 并把结果写入 `<OUTPUT_DUMP>`；会产生密集认证请求，必须限制目标与时长。
`mfcuk -C -R <SECTOR>:A -o <OUTPUT_DUMP> -p <LOG_FILE> -v`
条件：需要保留 mfcuk 运行日志用于复现实验或判定失败分支时使用。
作用：将详细输出写入 `<LOG_FILE>`；日志可能包含 UID/密钥片段，按敏感文件管理。
`mfcuk -C -R <SECTOR>:B -o <OUTPUT_DUMP> -v`
条件：已确认目标扇区使用 B 密钥且授权测试该密钥类型时使用。
作用：针对 `<SECTOR>` 的 B 密钥运行只读测试；MIFARE Classic 的 Key B 可能同时承担认证/写权限，测试前核对卡片访问位。

## 预期输出与失败分支

NFC 是接口/协议族的统称，不等于 MIFARE Classic：ISO 14443-A/B、FeliCa、ISO 15693、NTAG/DesFire 等都可经 NFC 读卡器接触，但 mfoc/mfcuk 针对 MIFARE Classic 的 Crypto1 认证，不适用于 NDEF/NTAG/DesFire 的常规读取。MIFARE Classic 每个扇区有独立 Key A/Key B 与访问位；`mfoc` 只读导出依赖至少一个已知密钥或默认密钥，解不出所有扇区时输出不完整；`mfcuk` 通过大量认证交互尝试恢复密钥，可能触发卡片/读卡器超时、响应变慢或门禁侧异常，必须限时并保持标签在场区稳定。NTAG 的静态锁位（static lock bytes）、OTP 与配置页通常不可逆，任何写操作都不应在只读测试中执行。输出 `.mfd`/dump 含 UID、扇区内容与密钥，属于门禁凭据级别数据。

- `No NFC device found`：读卡器未连接、驱动/udev 权限不足、libnfc 配置未指定设备或接口不被 libnfc 支持；检查 `nfc-list` 与 USB 日志。
- `mfoc` 卡在认证/立即退出：卡片非 MIFARE Classic、不在场区、默认密钥不匹配或读卡器不支持所需帧；先确认标签类型，不要盲目增加探针数。
- 输出不完整/部分扇区为空：未解出对应密钥或扇区受保护；保留原始错误列表，不能把部分导出视为完整 dump。
- `mfcuk` 长时间无结果或超时：目标扇区密钥类型/索引错误、卡片响应差或测试参数不匹配；停止并核对 `-R <SECTOR>:A|B`，避免持续密集认证。
- `Input/output error`/`Communication timeout`：读卡器 USB 断开、卡片移出场区或驱动异常；重新连接后再从只读识别开始。
- `import nfc` 失败：nfcpy 未安装或 Python 环境不对；使用发行版包或独立 venv 安装，不要从不受信任位置加载库。
- 任何写命令或写保护位操作被触发：立即停止并核对标签是否仍可正常被授权读卡器识别；不要尝试“恢复写入”，保护位/OTP 可能不可逆。

## 对应检测观测

- 门禁/读卡器：短时间大量认证尝试、同一 UID 的重复读取、读取中断或门禁控制器告警；mfcuk 的密集交互在授权测试中也应形成基线偏差。
- 物理现场：读卡器、USB NFC 前端、标签与授权人员记录；测试前后核对门禁与标签状态。
- 主机审计：`mfoc`/`mfcuk`/`nfc-list` 进程、USB 设备热插拔、`.mfd`/dump/日志文件创建；EDR/auditd 记录时间线。
- 凭据保护：输出文件含扇区密钥与个人标识；测试后按授权方要求加密保存或删除。
- 射频侧：13.56 MHz 载波/调制可能被邻近设备感知，但无专用嗅探器时不要由主机日志推断射频层细节。

## 来源与许可

- 本机工具核对：`mfoc -h`（0.10.7）、`mfcuk -h`（0.3.8）帮助与参数（2026-12-23，从发行版包解出本地核对；本机无 NFC 硬件）；`nfc-list`/`nfcpy` 未安装，按上游文档记录。
- 来源文档：mfoc/mfcuk 上游帮助与文档、libnfc/nfcpy 文档、NXP MIFARE Classic 公开数据手册说明（sector trailer/访问位）。
- 许可：mfoc/mfcuk 为 GPL 系列开源许可；libnfc 为 LGPL；nfcpy 为 ISC/BSD 类；本卡文字与组织采用 MIT。仅用于授权标签与隔离测试。
