# UEFI/BIOS 固件检查（R-HW-08）

- 服务：本地 UEFI/BIOS 固件镜像结构解析与平台安全配置检查 ｜ 端口：不适用 ｜ 动作：解析固件卷与模块、导出内容、解码 UEFI 结构并检查 BIOS/SPI 写保护模块 ｜ 工具：uefi-firmware-parser 1.17、UEFITool/UEFIExtract/UEFIFind、CHIPSEC 1.13.16 ｜ 适用系统与版本：Linux x86-64；uefi-firmware-parser 1.17 与 CHIPSEC 1.13.16 本机实测；UEFITool 命令行工具与 CHIPSEC 平台模块检查按文档核对 ｜ 前提：仅分析授权固件或自有设备；CHIPSEC 硬件配置检查需在受支持平台并具备相应权限的环境运行；不写回或刷写固件 ｜ 占位符：`<ROM_FILE>`、`<ROM_COPY>`、`<OUT_DIR>`、`<PATTERN>`、`<PLATFORM>` ｜ 证据状态：靶场实测

## 固件卷与模块解析

`uefi-firmware-parser -p -b <ROM_FILE>`
条件：需要对 UEFI/BIOS 镜像做只读解析、查看固件卷、PEI 模块与文件系统结构时使用；`-b` 允许在非零偏移处搜索固件卷。
作用：本机对 OVMF 镜像输出 `Found volume magic at 0x0`、`Firmware Volume: FFS2` 及其大小、`Firmware Volume Blocks`、PEI 核心、PE32 段、用户界面名称段和版本段，可快速判断固件卷是否完整。
`uefi-firmware-parser -e -o <OUT_DIR> <ROM_FILE>`
条件：需要把解析出的卷和文件内容保存到独立目录，进一步检查模块、配置区或提取字符串时使用；`<OUT_DIR>` 应为空的分析目录。
作用：本机在 `<OUT_DIR>` 下写出 `filesystem.ffs`、`.fv`、`.ui`、`.version`、`file.obj` 和 `object-0.raw` 等文件，并在标准输出打印 `Wrote:` 路径；只加 `-o` 而不加 `-e` 不会导出文件。
`UEFIExtract <ROM_FILE> report`
条件：已安装 UEFITool 命令行组件且只需要生成结构报告时使用；本机未安装该工具，此命令按 UEFITool 上游文档记录。
作用：在镜像旁生成 `.report.txt`、`.guids.csv` 等报告文件，便于先查看固件卷、驱动和 NVRAM 结构而不大量导出。
`UEFIExtract <ROM_FILE> all`
条件：需要把固件卷中所有可识别条目完整导出到 `.dump` 目录时使用；本机未安装，按文档核对。
作用：生成结构化 dump 目录与报告；导出内容可能含密钥、证书与厂商配置，应放在隔离目录并按敏感材料处理。
`UEFIFind <ROM_FILE> all list <PATTERN>`
条件：需要在已导出的 UEFI 镜像中按签名、GUID 或内容模式定位模块时使用；本机未安装，`<PATTERN>` 按工具支持的匹配规则填写。
作用：打印匹配到的条目路径；结果用于后续模块分析，不修改镜像。

## CHIPSEC 解码与安全检查

`mkdir -p <OUT_DIR> && cp <ROM_FILE> <ROM_COPY>`
条件：准备运行 `chipsec_util uefi decode` 前必须先把镜像复制到独立目录时使用；`chipsec_util` 会在输入文件同目录生成报告和目录，不能直接把原始样本放进公共目录。
作用：创建隔离输出目录并复制镜像；后续只在副本上操作，避免污染原始文件所在目录。
`chipsec_util -n -nb uefi decode <ROM_COPY>`
条件：需要解析固件中的 EFI 卷并生成结构化列表与 JSON 时使用；`-n` 表示不加载内核驱动，适合离线分析副本；需要配合隔离的 `<ROM_COPY>`。
作用：本机解析 EFI 卷并在 `<ROM_COPY>` 同目录生成 `.UEFI.lst`、`.UEFI.json` 与 `.dir/nvram_.nvram.lst`；启动时可能出现 `tpm_cmd` 导入警告，但 `uefi decode` 子命令仍可完成。输出目录会在镜像旁创建，因此必须使用副本。
`chipsec_main -n -m common.bios_wp`
条件：在受支持的授权硬件或隔离测试平台上检查 BIOS 写保护状态时使用；普通容器或无对应平台配置的环境会跳过或报不适用，不能据此判定安全；多个模块需要逐条运行，不能把 `common.bios_wp,common.spi_lock` 拼接成一个 `-m` 参数，本机会报 `Invalid module path`。
作用：检查 BIOS 写保护相关配置项；本机在未识别平台上输出 `Required Controls are not defined for platform. Skipping module.` 并标记 `NOT APPLICABLE`。
`chipsec_main -n -m common.spi_lock`
条件：在受支持平台上检查 SPI 控制器 Flash 写保护锁（FLOCKDN）等配置时使用；需要真实平台信息和相应权限，容器环境只能验证命令与跳过分支。
作用：检查 SPI 锁状态；本机在未识别平台上同样输出 `FlashLockDown control not define for platform. Skipping module.` 和 `NOT APPLICABLE`。
`chipsec_main -n -m common.secureboot.variables`
条件：在支持 UEFI 变量读取的环境中核对 Secure Boot 相关变量时使用；本机容器环境没有平台 Helper，会报 `NoneHelper is not implemented`。
作用：读取并检查 Secure Boot 变量（如 PK、KEK、db、dbx 等）；实际硬件环境需按 CHIPSEC 文档提供驱动与权限，不得在未授权设备上执行。
## 预期输出与失败分支

- 本机实测覆盖：`uefi-firmware-parser` 对 OVMF 镜像的卷/模块解析与 `-e -o` 导出；`chipsec_util -n -nb uefi decode` 生成 `.UEFI.lst`/`.UEFI.json`/NVRAM 列表；`chipsec_main` 的 `common.bios_wp`、`common.spi_lock`、`common.secureboot.variables` 在未识别平台下的跳过或 Helper 缺失分支。
- `uefi-firmware-parser` 找不到卷时输出会很少或无卷信息；先确认文件确实是 UEFI/BIOS 镜像，尝试 `-b` 或 `--superbrute`，并核对镜像是否被压缩或加密。
- `chipsec_util` 在输入镜像同目录生成 HTML/JSON 和 `.dir` 目录；如果没有先复制镜像，会把分析产物写到原始样本旁边。部分环境有可忽略的 `tpm_cmd` 导入警告，但若命令未产出 `.UEFI.lst`/`.UEFI.json` 或直接异常退出，应检查 Python 依赖与权限。
- `chipsec_main` 没有实时硬件访问能力时会 `NOT APPLICABLE`、`Skipping module` 或报 `Cannot find chipsec.ko module`；在没有驱动的容器中不应把这些输出当成“平台已加固”或“存在漏洞”的结论。真实平台检查应在获授权的测试机、按平台正确配置驱动和用户态组件后执行。
- UEFITool/UEFIExtract/UEFIFind 未在本机安装，相关命令仅文档核对；如果二进制不存在，应通过发行版包或上游发布渠道获取并核对版本与许可。任何模块导出、NVRAM 和证书内容都按敏感材料处理，不执行固件内的代码。

## 对应检测观测

- 授权分析主机上可观测到固件镜像读取、`uefi-firmware-parser`/`chipsec_util`/`chipsec_main`/`UEFIExtract` 进程执行，以及 `.UEFI.lst`、`.UEFI.json`、`.dump`、`filesystem.ffs` 等文件的批量写入；记录样本哈希、命令和输出目录即可追溯。
- 如果 CHIPSEC 在真实硬件上加载内核驱动或访问 SPI 控制器，可能触发驱动加载、设备访问与管理员审计记录；只在授权的测试或维护窗口执行，并事先确认不会触发厂商安全告警。
- 离线解析本身不应发起外部网络连接；若样本或脚本主动联网，应视为可疑行为并隔离分析环境。

## 来源与许可

- 项目自行补写，MIT 许可；本机在 Kali GNU/Linux Rolling（WSL2）隔离环境中用 `uefi-firmware-parser 1.17`、`CHIPSEC 1.13.16` 对公开 OVMF 固件与报告副本完成解析和离线解码验证；CHIPSEC 硬件模块检查仅在未识别平台上验证了跳过/缺失分支。
- `uefi-firmware-parser`、`UEFITool`/`UEFIExtract`/`UEFIFind`、`CHIPSEC` 按各自上游许可发布；UEFITool 命令语法参考上游仓库 `LongSoft/UEFITool` 文档，CHIPSEC 模块名称与参数参考其上游文档。
- 卡片不包含真实固件镜像、真实设备标识、真实凭据或私有路径；命令只做只读解析和离线核对。
