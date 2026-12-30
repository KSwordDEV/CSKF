# NFC 与 MIFARE Classic 只读测试（R-RF-13，含 R-KALI-096 补写）

- 服务：NFC 标签/读卡器接口识别、PN532/libnfc 入口、MIFARE Classic 读取与只读测试 ｜ 端口：无 IP 端口（USB NFC 读卡器或 PN532 经 USB/UART/I2C/SPI，libnfc/nfcpy） ｜ 动作：列出 NFC 前端与标签、`nfc-scan-device`/`nfc-poll` 识别、`nfc-mfclassic r`/`R` 读卡、`mfoc` 默认/已知密钥读取、`mfcuk` 只读测试与结果完整性核对 ｜ 工具：`libnfc` 1.8.0（`nfc-scan-device`/`nfc-list`/`nfc-mfclassic` 来自 `libnfc-bin` 1.8.0-5，`nfc-poll` 来自 `libnfc-examples` 1.8.0-5）、`mfoc` 0.10.7、`mfcuk` 0.3.8、`nfcpy`（Python） ｜ 适用系统与版本：Linux + libnfc 1.8.0-5（Kali/Debian）+ PN532 或 PC/SC 读卡器；本机已解包核对 `mfoc`/`mfcuk` 帮助，libnfc CLI、`nfc-poll` 与 nfcpy 未安装（文档/源码核对） ｜ 前提：仅对自有/书面授权 NFC 标签与可牺牲测试卡；`nfc-mfclassic` 1.8.0 在判为 4K 卡时会执行 `is_directwrite()` 写回 block 0 原值探测，禁止任何写入或门禁生产卡不要使用；`R` 解锁读仅限特殊 Chinese clone MIFARE 1K 且发送解锁命令并暴露 Key A/B；`w`/`W`/`f` 写/格式化不在本卡范围；读卡器驱动与固件兼容；mfoc/mfcuk 只做只读测试，禁止写回、克隆或改动扇区尾块/保护位；NTAG 的锁位与 OTP 写入不可逆 ｜ 占位符：`<KEY_HEX>`、`<OUTPUT_MFD>`、`<KEY_FILE>`、`<TAG_UID>`、`<SECTOR>`、`<OUTPUT_DUMP>`、`<LOG_FILE>`、`<PROBES>` ｜ 证据状态：文档核对（含 R-KALI-096 补写）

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

## libnfc/PN532 与 nfc-mfclassic 读取（R-KALI-096 补写）

Debian/Kali 1.8.0-5 把 `nfc-scan-device`/`nfc-list`/`nfc-mfclassic` 放在 `libnfc-bin`，把 `nfc-poll` 放在 `libnfc-examples`。上游 libnfc 1.8.0 的 `nfc-mfclassic` 虽用于读取，但在识别为 4K 卡（`uiBlocks == 0xff`）时会调用 `is_directwrite()`，尝试写回 block 0 原值作 DirectWrite 探测；对门禁生产卡、禁止任何写入的标签或无法确认卡型的场景不要使用，改用 `mfoc`/`nfc-list`。`w`/`W`/`f` 写/解锁写/格式化不在本卡只读流程内；`R` 解锁读仅用于授权自有的特殊 Chinese clone MIFARE 1K 测试卡，会发送解锁序列并绕过认证读取 Key A/B。Flipper Zero 不是 Kali/libnfc 默认 PN532 读卡器，不纳入本卡命令。

`nfc-scan-device`
条件：已安装 `libnfc-bin`，需要核对 libnfc 识别到的 PN532/读卡器名称与 connstring 时使用；`-i` 启用 intrusive scan，会探测额外端口并可能干扰其他设备，仅在授权测试机使用。
作用：输出 `NFC device(s) found:` 计数及每个设备的名称与 connstring（如 `pn532_uart:/dev/ttyUSB0:115200`、`pn532_i2c:/dev/i2c-1`、`pn532_spi:/dev/spidev0.0:1000000`）；无设备时输出 `No NFC device found.` 并退出 1。PN532 参数写入 `/etc/nfc/libnfc.conf` 的 `device.name`/`device.connstring` 或 `/etc/nfc/devices.d/*.conf` 的 `name`/`connstring`；UART 默认 115200 波特，SPI 默认 1 MHz，I2C 地址 0x24。
`LIBNFC_LOG_LEVEL=3 nfc-list -v`
条件：PN532/读卡器未被识别，需要查看 libnfc 驱动扫描与通信调试输出时使用；`LIBNFC_LOG_LEVEL` 取 0–3（3 为 debug），输出含设备路径与 UID，按主机日志保护。
作用：按 libnfc 1.8.0 README 的调试示例设置日志等级后运行 `nfc-list -v`，显示驱动探测与协议细节；不写标签但仍会轮询场区，仅限授权范围。
`nfc-poll`
条件：已安装 `libnfc-examples` 并连接兼容读卡器，需要一次性轮询场区目标类型与 UID（不读 MIFARE 内存）时使用；按 ISO14443A/B、FeliCa 212/424、Jewel、ISO14443B iCLASS 在约 36 秒内轮询（20 轮×6 调制×2×150 ms），发现标签后等待其移出场区。
作用：输出程序/libnfc 版本、`NFC reader: ... opened` 与轮询时长；发现目标时输出 UID/ATQA/SAK 等信息并显示 `Waiting for card removing...`，移出后输出 `done.`；未发现输出 `No target found.` 且退出 0；无法打开设备输出 `Unable to open NFC device.` 并退出 1；仅识别目标，不认证也不读取扇区。
`nfc-poll -v`
条件：需要查看 `nfc-poll` 的详细目标信息（如 SAK 解码、技术参数）时使用；其余条件同 `nfc-poll`。
作用：启用 verbose 输出更详细的目标描述；只接受无参数或 `-v`，其他参数打印 usage 并退出 1。
`nfc-mfclassic r a u <OUTPUT_MFD>`
条件：仅对授权自有、允许该工具探测行为的 MIFARE Classic 测试卡（非门禁生产卡）使用；按内置 9 组常见密钥列表尝试读取整卡到 MFD；小写 `a` 用 Key A 且遇错停止；4K 卡会触发 DirectWrite block 0 写回探测，禁止写入时不要使用。
作用：输出 `NFC reader: ... opened`、`Found MIFARE Classic card:`、`RATS support:`、`Guessing size: seems to be a ...-byte card`、`Reading out ... blocks |...|` 与 `Done, X of Y blocks read.`；成功时写 `<OUTPUT_MFD>` 并显示 `Writing data to file: ...`/`Done.`；`Error: authentication failed for block ...` 表示内置密钥不足；libnfc 1.8.0 在 `read_card` 失败时主流程仍可能以 0 退出且不写 dump，不能只看退出码。
`nfc-mfclassic r a u <OUTPUT_MFD> <KEY_FILE>`
条件：已从授权流程获得与目标 UID 匹配的 MFD 密钥文件（如 `mfoc` 导出），需要按文件内各扇区 Key A 读取时使用；`<KEY_FILE>` 前 4 字节 UID 必须与目标前 4 字节一致，否则 `Aborting!`；仅在授权且 UID 已变更的测试卡上可追加 `f` 强制使用密钥文件。
作用：先校验密钥文件 UID，再从密钥文件各扇区尾块取 Key A 认证并读取；输出 `Done, X of Y blocks read.` 与写入 MFD 结果；文件缺失或长度不足报 `Could not open keys file:`/`Could not read keys file:`；密钥与输出按凭据保护。
`nfc-mfclassic r a U<TAG_UID> <OUTPUT_MFD>`
条件：场区有多张卡，需用 4 字节 UID 指定唯一测试卡时使用；`<TAG_UID>` 为 8 位十六进制（如 `U01ab23cd`）；需要密钥文件时把 `<KEY_FILE>` 放在输出文件之后；其他前提同 `r`。
作用：输出 `Attempting to use specific UID: ...` 并只选择匹配 UID 的测试卡；`U` 后长度不是 9 时输出 `Error, illegal tag specification, use U01ab23cd for example.` 并打印 Usage 退出 1；无匹配卡时输出 `Error: no tag was found` 并退出 1。
`nfc-mfclassic R a u <OUTPUT_MFD>`
条件：仅限书面授权、确认为支持解锁读的特殊 Chinese clone MIFARE 1K 测试卡（非普通 MIFARE/生产卡），需要发送解锁序列并在不认证情况下读取整卡与 Key A/B 时使用；会改变 magic 卡解锁状态并产生高敏感明文密钥 dump；本卡不提供 `w`/`W`/`f`。
作用：调用 `unlock_card()` 解锁后逐块读取，显示 `Card unlocked`（若支持）、`Reading out ...`、`Done, X of Y blocks read.` 并写 `<OUTPUT_MFD>`；输出含明文 Key A/B，按最高敏感凭据保护；直接写 magic 卡显示 `Note: This card does not require an unlocked read (R)` 并回退普通读取；不兼容卡显示 `Warning: Unlock command [1/2]...`/`[2/2]...` 并读取失败，1.8.0 仍可能以 0 退出。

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

NFC 是接口/协议族的统称，不等于 MIFARE Classic：ISO 14443-A/B、FeliCa、ISO 15693、NTAG/DesFire 等都可经 NFC 读卡器接触，但 mfoc/mfcuk/nfc-mfclassic 针对 MIFARE Classic，不适用于 NDEF/NTAG/DesFire 的常规读取；`nfc-poll` 只识别目标类型与 UID，不读内存。MIFARE Classic 每个扇区有独立 Key A/Key B 与访问位；`mfoc` 只读导出依赖至少一个已知密钥或默认密钥，解不出所有扇区时输出不完整；`mfcuk` 通过大量认证交互尝试恢复密钥，可能触发卡片/读卡器超时、响应变慢或门禁侧异常，必须限时并保持标签在场区稳定。`nfc-mfclassic r` 只用密钥文件或内置 9 组常见密钥逐扇区认证，不是 `mfoc` 式密钥恢复；小写 `a`/`b` 遇错停止，大写 `A`/`B` 容忍错误继续并可能写出不完整 MFD，要按 `Done, X of Y blocks read.` 核对。上游 1.8.0 在判为 4K 卡时还会执行 `is_directwrite()` block 0 写回探测（`Attempt to write Block 0 ...`），即使命令语义是读取也会发写命令；禁止任何写入时不要使用 `nfc-mfclassic`。NTAG 的静态锁位（static lock bytes）、OTP 与配置页通常不可逆，任何写操作都不应在只读测试中执行。输出 `.mfd`/dump/密钥文件含 UID、扇区内容与密钥，属于门禁凭据级别数据。

- `No NFC device found`/`No NFC device found.`/`Unable to open NFC device.`/`Error opening NFC reader`：读卡器未连接、驱动/udev 权限不足、libnfc 配置未指定设备或接口不被 libnfc 支持；先运行 `nfc-scan-device`，检查 `/etc/nfc/libnfc.conf` 或 `/etc/nfc/devices.d/*.conf` 的 `device.connstring`（PN532 UART 默认 115200、SPI 默认 1 MHz、I2C 地址 0x24）及 `LIBNFC_LOG_LEVEL=3 nfc-list -v`，再看 USB/串口日志。
- `nfc-poll` 输出 `No target found.`：约 36 秒轮询未发现目标（退出码仍为 0）；把授权标签放入场区并确认调制类型，不要把无输出或退出 0 当作已读到标签。发现标签后停在 `Waiting for card removing...` 属正常设计，移出标签、必要时 Ctrl-C 结束。
- `Warning: tag is probably not a MFC!`/`Error, illegal tag specification, use U01ab23cd for example.`：前者标签可能不是 MIFARE Classic（改用 `nfc-list`/`nfc-poll` 识别，勿强行 `nfc-mfclassic`）；后者 `U` 后不是 8 位 UID 或位置参数写错。`nfc-mfclassic` 必需位置依次为动作（`r|R`）、密钥类型（`a|b`）、UID 选择（`u` 或 `U` 加 8 位 UID）、输出 MFD 路径，之后才是可选密钥文件与 `f`；漏写 `u`/`U` 加 UID 会发生参数左移，把输出/密钥路径当 UID 或 dump 路径，运行前逐项核对。
- `Expected MIFARE Classic card with UID starting as:`/`Got card with UID starting as:`/`Aborting!`：密钥文件前 4 字节 UID 与目标不符；使用匹配密钥文件，或仅在授权且 UID 已变更的测试卡上追加 `f`；`Could not open keys file:`/`Could not read keys file:`/`Could not open dump file:` 多为路径、权限或 1K/4K MFD 长度不匹配。
- `Error: authentication failed for block ...`/`failed to read trailer block ...`/`Error: unable to read block ...`/`tag was removed`：内置 9 组密钥不足、密钥文件不含该扇区密钥、卡片不兼容、访问位拒绝或标签移出；小写 `a`/`b` 遇错返回失败，大写 `A`/`B` 继续并可能生成不完整 MFD。libnfc 1.8.0 中 `read_card` 失败后主流程仍可能 `exit(EXIT_SUCCESS)` 且不写 dump，必须核对 `Done, X of Y blocks read.`（X<Y 即不完整）与输出文件，不能只看退出码。
- `Checking if Badge is DirectWrite...`/`Attempt to write Block 0 ...`/`Card is DirectWrite`：libnfc 1.8.0 对判为 4K 的卡执行 DirectWrite 探测并写回 block 0 原值，即使命令是 `r`/`R`；只对授权可牺牲测试卡使用，门禁卡或禁止写入时立即停止。上游 master 已移除该探测分支，升级版本时重新核对源码与发行版补丁。
- `Warning: Unlock command [1/2]...`/`[2/2]...`/`Note: This card does not require an unlocked read (R)`：`R` 解锁读在普通卡或非兼容卡上失败，或在直接写 magic 卡上回退普通读；`R` 仅限授权自有 Chinese clone MIFARE 1K 测试卡，输出含明文 Key A/B，普通生产卡不要使用，也不要改用本卡未提供的 `W`/`w`/`f`。
- `mfoc` 卡在认证/立即退出：卡片非 MIFARE Classic、不在场区、默认密钥不匹配或读卡器不支持所需帧；先确认标签类型，不要盲目增加探针数。
- 输出不完整/部分扇区为空：未解出对应密钥或扇区受保护；保留原始错误列表，不能把部分导出视为完整 dump。
- `mfcuk` 长时间无结果或超时：目标扇区密钥类型/索引错误、卡片响应差或测试参数不匹配；停止并核对 `-R <SECTOR>:A|B`，避免持续密集认证。
- `Input/output error`/`Communication timeout`：读卡器 USB 断开、卡片移出场区或驱动异常；重新连接后再从只读识别开始。
- `import nfc` 失败：nfcpy 未安装或 Python 环境不对；使用发行版包或独立 venv 安装，不要从不受信任位置加载库。
- 任何写命令或写保护位操作被触发：立即停止并核对标签是否仍可正常被授权读卡器识别；不要尝试“恢复写入”，保护位/OTP 可能不可逆。

## 对应检测观测

- 门禁/读卡器：短时间大量认证尝试、同一 UID 的重复读取、读取中断或门禁控制器告警；mfcuk 的密集交互在授权测试中也应形成基线偏差；`nfc-mfclassic R` 会发送解锁序列并读取明文 Key A/B，`is_directwrite` 探测可能出现写 block 0 命令（4K 卡）或 `Card unlocked`，均应结合授权测试卡日志核对。
- 物理现场：读卡器、USB/UART/I2C/SPI PN532 前端、标签与授权人员记录；测试前后核对门禁、magic 卡解锁状态与标签状态。
- 主机审计：`nfc-list`/`nfc-scan-device`/`nfc-poll`/`nfc-mfclassic`/`mfoc`/`mfcuk` 进程、USB/UART/I2C/SPI 设备访问、`.mfd`/dump/密钥/日志文件创建；`nfc-poll` 的约 36 秒轮询与 `nfc-mfclassic` 写回探测时间窗可由 EDR/auditd 关联。
- 凭据保护：输出 MFD、`nfc-mfclassic R` 导出的 Key A/B、密钥文件含扇区密钥与个人标识；测试后按授权方要求加密保存或删除。
- 射频侧：13.56 MHz 载波/调制可能被邻近设备感知，但无专用嗅探器时不要由主机日志推断射频层细节。

## 来源与许可

- 本机工具核对：`mfoc -h`（0.10.7）、`mfcuk -h`（0.3.8）帮助与参数（2026-12-23，从发行版包解出本地核对；本机无 NFC 硬件）；`nfc-list`/`nfc-mfclassic`/`nfc-scan-device`/`nfc-poll`/`nfcpy` 未安装，按上游文档/源码记录。
- 来源文档：mfoc/mfcuk 上游帮助与文档、libnfc/nfcpy 文档、NXP MIFARE Classic 公开数据手册说明（sector trailer/访问位）。
- 来源（R-KALI-096 补写）：libnfc 1.8.0 源码/手册：`utils/nfc-mfclassic.c`、`utils/nfc-mfclassic.1`、`examples/nfc-poll.c`、`examples/nfc-poll.1`、`utils/nfc-scan-device.c`、`utils/nfc-scan-device.1`、`libnfc/conf.c`、`libnfc/drivers/pn532_uart.c`/`pn532_i2c.c`/`pn532_spi.c`、`libnfc.conf.sample`、`README.md`；Debian/Kali `libnfc 1.8.0-5` 打包（`libnfc-bin` 含 `nfc-scan-device`/`nfc-list`/`nfc-mfclassic`，`libnfc-examples` 含 `nfc-poll`；Debian 补丁未修改 `nfc-mfclassic.c`）；Kali `libnfc` 工具页与 `libnfc-bin` 包信息（1.8.0-5），<https://github.com/nfc-tools/libnfc/tree/libnfc-1.8.0>、<https://github.com/nfc-tools/libnfc/blob/libnfc-1.8.0/utils/nfc-mfclassic.c>、<https://www.kali.org/tools/libnfc/>、<https://pkg.kali.org/pkg/libnfc-bin>；取得 2026-12-29；文档/源码核对，未执行 NFC 读卡/写卡。
- 许可：libnfc 库为 LGPL-3.0（Debian copyright）；`utils/*` 与 `examples/*` 工具源码为 BSD-2-Clause，libnfc 手册页（`nfc-mfclassic.1`/`nfc-poll.1` 等）按其上游 GPL/LGPL 声明保留；mfoc/mfcuk 为 GPL 系列开源许可；nfcpy 为 ISC/BSD 类；本卡文字与组织采用 MIT。仅用于授权标签与隔离测试。
