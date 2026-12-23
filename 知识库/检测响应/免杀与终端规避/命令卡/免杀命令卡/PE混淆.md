# PE 混淆与加壳（R-EVA-13）

- 服务：PE 样本加壳、节区与导入表修改、时间戳和版本资源改写 ｜ 端口：不适用（本地文件处理） ｜ 动作：对自有或系统文件的副本执行 UPX 加壳与解包、LIEF 节区/导入表调整、pefile 时间戳改写、rcedit 版本资源改写，并核对节表、导入表、版本信息和执行结果 ｜ 工具：UPX 4.2.4（WSL upx-ucl）、pefile 2024.8.26、LIEF 0.17.6、rcedit 2.0.0、GNU Binutils objdump 2.46.1、Python 3.12 ｜ 适用系统与版本：Windows 10 Pro 19045（PowerShell 5.1）与 WSL Kali；样本为自有测试 PE 或系统文件副本 ｜ 前提：只在隔离目录处理副本；不修改原系统文件；加壳、改节和改元数据会改变哈希、破坏签名并可能触发检测；测试结束清理副本和临时工具 ｜ 占位符：`<SAMPLE_EXE>`、`<OUT_EXE>`、`<PACKED_EXE>`、`<UNPACKED_EXE>`、`<UPX>`、`<RCEDIT>`、`<TIMESTAMP>`、`<DLL_NAME>`、`<FUNC_NAME>`、`<SECTION_NAME>`、`<SECTION_SIZE>`、`<VERSION>`、`<VALUE>` ｜ 证据状态：靶场实测

## UPX 加壳与解包

`& '<UPX>' -q -o '<PACKED_EXE>' '<SAMPLE_EXE>'; & '<UPX>' -l '<PACKED_EXE>'; & '<UPX>' -t '<PACKED_EXE>'`
条件：需要在隔离副本上验证 UPX 加壳后的体积、节表和压缩完整性时使用；`<UPX>` 为可处理 Windows PE 的 UPX 二进制，`<PACKED_EXE>` 不得覆盖原文件。
作用：本机小样本从 17,408 字节压缩到 9,728 字节（55.88%），识别为 `win64/pe`，节表出现 `UPX0`/`UPX1`，`-t` 返回 `testing ... [OK]`；压缩副本可运行，但不同样本的压缩率和节名不同。

`& '<UPX>' -q -d -o '<UNPACKED_EXE>' '<PACKED_EXE>'; & '<UNPACKED_EXE>'; (Get-FileHash '<SAMPLE_EXE>' -Algorithm SHA256).Hash; (Get-FileHash '<UNPACKED_EXE>' -Algorithm SHA256).Hash`
条件：需要验证解包可执行性并比较解包文件与原始样本时使用；只操作隔离副本。
作用：本机解包返回 `Unpacked 1 file`，解包副本可运行；解包前后 SHA-256 与原始样本不完全相同，不能假定解包文件等于原始文件，应分别记录哈希和节表。

## 节区、导入表与元数据改写

`python -c "import pefile,sys; p=pefile.PE(sys.argv[1]); p.FILE_HEADER.TimeDateStamp=int(sys.argv[2],0); p.write(sys.argv[3]); p.close()" '<SAMPLE_EXE>' <TIMESTAMP> '<OUT_EXE>'`
条件：需要改写 PE 编译时间戳时使用；`<TIMESTAMP>` 为 `pefile` 可解析的十六进制或十进制 Unix 时间，Python 环境需安装 `pefile`。
作用：本机将副本时间戳改写为指定值，重新解析返回新时间戳且副本可运行；时间戳只影响 PE 头元数据，不能据此证明样本新旧或来源。

`python -c "import lief,sys; b=lief.PE.parse(sys.argv[1]); i=b.add_import(sys.argv[2]); e=lief.PE.ImportEntry(); e.name=sys.argv[3]; i.add_entry(e); c=lief.PE.Builder.config_t(); c.imports=True; c.resources=True; x=lief.PE.Builder(b,c); x.build(); x.write(sys.argv[4])" '<SAMPLE_EXE>' '<DLL_NAME>' '<FUNC_NAME>' '<OUT_EXE>'`
条件：需要向 PE 导入表追加一个真实存在的 DLL 导出函数时使用；只加在隔离副本，`<DLL_NAME>` 和 `<FUNC_NAME>` 必须与目标系统实际库匹配。
作用：本机追加一条系统 DLL 导入后用 `objdump -p` 能看到新增的 `DLL Name` 行，副本仍可运行；直接调用 `write` 可能不重建导入表，需使用 `lief.PE.Builder`，且导入不存在会导致加载失败。

`python -c "import lief,os,sys; b=lief.PE.parse(sys.argv[1]); s=lief.PE.Section(); s.name=sys.argv[2]; s.content=list(os.urandom(int(sys.argv[3]))); s.characteristics=int(lief.PE.Section.CHARACTERISTICS.CNT_INITIALIZED_DATA|lief.PE.Section.CHARACTERISTICS.MEM_READ); b.add_section(s); b.write(sys.argv[4])" '<SAMPLE_EXE>' '<SECTION_NAME>' <SECTION_SIZE> '<OUT_EXE>'`
条件：需要向 PE 追加高熵数据节区以观察节表和大小时使用；节名最多 8 字节，`<SECTION_SIZE>` 按实际样本调整。
作用：本机追加随机内容节区后 `pefile` 看到新节区熵约 7.8，副本仍可运行；新增节区、异常节名和高熵会进入加壳/混淆类静态规则视野，但并非所有高熵节区都代表恶意。

`& '<RCEDIT>' '<OUT_EXE>' --set-file-version <VERSION> --set-product-version <VERSION> --set-version-string CompanyName '<VALUE>'; & '<RCEDIT>' '<OUT_EXE>' --get-version-string CompanyName; (Get-Item '<OUT_EXE>').VersionInfo | Select-Object FileVersion,ProductVersion,CompanyName`
条件：需要修改带版本资源 PE 的固定版本号和版本字符串时使用；`<OUT_EXE>` 为副本，`rcedit` 为本地 Windows 工具；该版本没有 `--get-file-version` 参数，读取固定版本应使用 PowerShell `VersionInfo`。
作用：本机改写副本的 FileVersion、ProductVersion 和 CompanyName 后，`VersionInfo` 与 `--get-version-string CompanyName` 均返回新值，副本可运行；改写版本资源会改变哈希和签名状态，不能证明发布者身份。

## 预期输出与失败分支

- 本机实测覆盖：UPX 4.2.4 加壳、列表、测试和解包；pefile 时间戳改写；LIEF 添加导入与高熵节区；rcedit 版本资源改写及回读；各副本可执行性检查。
- 常见失败包括：`upx` 版本不支持目标 PE、样本已加壳或正在运行；LIEF 只调用 `write` 未重建导入表；DLL 或函数名不存在导致加载失败；修改节区破坏重定位、校验和或 PE 结构；文件被杀毒软件锁定或隔离；`rcedit` 参数名或位数不匹配。
- 先保存原始哈希、签名状态和副本；每次修改只做一个变量并立即验证可执行性、节表、导入表和版本信息。不要对系统原件或生产程序执行加壳和改写。

## 对应检测观测

- UPX 常见 `UPX0`/`UPX1` 节名、压缩 stub 和高熵节区；LIEF/rcedit 改写后出现异常节名、导入表新增库、编译时间与文件时间不一致、版本信息与签名者不一致。
- 检测侧可结合文件写入（Sysmon 11）、进程创建（Sysmon 1）、PE 静态规则、签名校验和文件哈希变化；修改后的样本若被 Defender/EDR 拦截，应保留拦截事件、文件哈希与父进程命令行。
- 版本资源和时间戳都不是可信来源；告警解释应回到原始文件、签发链、落地路径和执行上下文。

## 来源与许可

- 项目自行补写，MIT 许可；在 Windows 10 Pro 19045 与 WSL Kali 隔离目录使用 UPX 4.2.4、pefile 2024.8.26、LIEF 0.17.6、rcedit 2.0.0 和 GNU Binutils 2.46.1 完成本地验证。
- 工具与格式说明参考 UPX、pefile、LIEF 和 rcedit 公开文档；第三方工具遵循各自许可，本卡不分发工具二进制或样本。
- 相关命令卡：[基线采集.md](基线采集.md)、[静态扫描.md](静态扫描.md)、[签名滥用.md](签名滥用.md)、[README.md](README.md)。
