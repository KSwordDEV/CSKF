# PE 加壳器骨架（R-C2X-182）

语言/运行时：C++17（MSVC x64，单文件生成器） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 x64 工具集）、`kernel32.lib`（随 CRT 默认链接）；输入样本须来自自编 hello.exe 且导入 `VirtualProtect` ｜ 前提与权限：仅对自备或隔离靶场样本（自编 hello.exe）操作，当前用户对输入/输出目录有读写权限；不处理第三方软件、签名程序或真实恶意样本 ｜ 动作：读取 `IMAGE_DOS_HEADER` → `IMAGE_NT_HEADERS64` → 校验节数量/节表空间/重定位/TLS/导入/OEP → 新增 `.pack` 节（`VirtualAddress` 按 `SectionAlignment` 对齐、`Characteristics = IMAGE_SCN_MEM_EXECUTE | IMAGE_SCN_MEM_READ`、`SizeOfRawData` 按 `FileAlignment` 对齐）→ 跳过导入目录所在节后对其余原节按节 XOR 加密写回 → 生成 x64 存根（保存寄存器 → 循环 `VirtualProtect(PAGE_READWRITE)` 解密 → `VirtualProtect(PAGE_EXECUTE_READ)` → 恢复寄存器 → `jmp <OEP>`）与元数据放入 `.pack` → 改写 `AddressOfEntryPoint`、`SizeOfImage`、`NumberOfSections` 并保留数据目录 ｜ 占位符：`<INPUT_PE>`、`<OUTPUT_PE>`、`<OEP_RVA>`、`<PACK_KEY>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 中的 R-C2X-182，给出完整可编译的 C++17 单文件程序 `PE加壳器骨架.cpp`（UTF-8 无 BOM）。程序在**生成侧**完成一个教学用 PE32+ 加壳器骨架：读取 `IMAGE_DOS_HEADER`、`IMAGE_NT_HEADERS64` 与节表，校验样本是否满足骨架前提（无重定位目录、无 TLS 目录、导入表含 `VirtualProtect`、节表仍有空间、OEP 落在原始节内），在全部原始节之后按 `SectionAlignment` 对齐新增 `.pack` 节，将除导入目录所在节以外的原节按节 XOR 加密写回文件，在 `.pack` 首部放入手写 x64 存根、在存根后放置元数据（节表、OEP RVA、IAT 槽 RVA、16 字节密钥），改写 `AddressOfEntryPoint` 指向 `.pack` 首、更新 `SizeOfImage` 与 `NumberOfSections`，原始 16 个数据目录项原样保留。

存根在加载到内存的映像中运行：先用 `pushfq` 与 15 个 `push` 保存寄存器（x64 没有 `pushad`，用逐寄存器 `push` 等效保存，需求行的 `pushad`/`push` 在这里落到 x64 写法），通过 RIP 相对 `lea` 定位元数据并算出映像基址，从样本 IAT 槽读取 `VirtualProtect`，对每个加密节先改为 `PAGE_READWRITE`、按 `key[i & 15]` 循环异或解密，再恢复为 `PAGE_EXECUTE_READ`，最后恢复寄存器并经栈槽 `push` + `ret` 跳到原始 `<OEP>`；任一 `VirtualProtect` 失败则 `jmp $` 死循环。`--selftest` 在内存中构造最小合成 PE32+ 走通解析、导入定位、存根构造、XOR 往返与 5 个负例，不读写样本文件。

本卡用于防守方学习与隔离靶场教学：观察加壳后的节结构、入口点位置、高熵可执行 `.pack` 节，以及运行时每个加密节「写解密 → 恢复 RX」的页保护翻转与从 `.pack` 跳回原节的行为。**边界**：只对自编 hello.exe 这类自备测试样本操作（编译时使用 `/DYNAMICBASE:NO /FIXED` 去掉重定位目录，且源码中引用一次 `VirtualProtect` 使其进入 IAT，无 TLS）；不处理第三方软件、合法签名程序、真实恶意样本，不联网、不持久化、不规避杀软、不注入其他进程。XOR 仅用于骨架演示与观察，不提供密码学保密性，不能当作生产加壳或免杀方案；输出 PE、临时配置与日志不提交入库。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与官方文档核对（PE/COFF 头字段、`IMAGE_SECTION_HEADER`、`VirtualProtect` 参数与页保护常量、x64 指令编码与 Win64 ABI 调用约定），**未编译、未运行、未打包样本、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **头解析与样本约束**。输入必须是 PE32+（`e_magic == IMAGE_DOS_SIGNATURE`、`Signature == IMAGE_NT_SIGNATURE`、`Machine == IMAGE_FILE_MACHINE_AMD64`、`OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC`），`FileAlignment` 为 0x200–0x10000 的 2 的幂且 `SectionAlignment >= FileAlignment`。`NumberOfSections` 新增后不得超过 96，因此原样本最多 95 节；新增节头写入 `sectionTableEnd`，必须同时满足 `sectionTableEnd + 40 <= SizeOfHeaders` 与 `<= 最小 PointerToRawData`，否则拒绝。`DataDirectory[1]` 导入目录必须非空；`DataDirectory[5]` 重定位与 `DataDirectory[9]` TLS 只要 `VirtualAddress` 非零就拒绝——重定位目录被加密后加载器无法修正固定地址，TLS 回调先于入口点执行，存根来不及解密，二者都会破坏样本。OEP 必须非零、落在某个原始节虚拟范围内，且小于新 `.pack` 的 `VirtualAddress`；否则生成侧拒绝，存根自身失败分支则 `jmp $` 死循环。

2. **`.pack` 节与元数据布局**。新节虚拟地址取所有原节 `align_up(VirtualAddress + max(VirtualSize, SizeOfRawData), SectionAlignment)` 的最大值再对齐；`SizeOfImage = align_up(packVa + packVSize, SectionAlignment)`；节的 `Characteristics` 仅设 `IMAGE_SCN_MEM_EXECUTE | IMAGE_SCN_MEM_READ`（0x60000000），`SizeOfRawData` 按 `FileAlignment` 对齐；16 个数据目录项保持原值不变。`.pack` 原始数据布局为「存根机器码（0 偏移）→ NOP 填充到 16 字节边界 → 48 字节元数据头 → 每加密节 8 字节条目」。元数据字段：`magic='PACK'`、`sectionCount`、`metaRva`、`stubRva`、`oepRva`、`iatRva`、两个保留 32 位字段、偏移 32 的 16 字节 XOR 密钥、偏移 48 起的 `rva(4)+size(4)` 条目数组。存根用 `lea r12, [rip+disp32]` 取元数据 VA（`disp32` 在生成侧由 `metaOffset - (leaDispPos + 4)` 回填），再以 `imageBase = metaVA - metaRva` 得到基址，因此对 ASLR 加载位置不敏感。

3. **哪些原节加密、为什么保留导入节**。加载器在调用入口点之前就要读取导入目录解析 IAT，而存根需要从 IAT 取出 `VirtualProtect`，所以承载导入目录的节（通常为 `.rdata`）必须保持明文；本骨架跳过该节并记 `section.plain`，其余 `SizeOfRawData != 0` 的原节逐节按 `data[i] ^= key[i & 15]` 写回。相比完整加壳器在 `.pack` 自建导入表，这是骨架简化：`.rdata` 中的字符串与 IAT 仍可静态看到，只有代码与数据节被加密，检测时应把「`.rdata` 明文」也作为识别该骨架的线索。若改用 AES-CTR，可在生成侧与存根内用同一 `nonce = 节 RVA`、计数器模式实现流加密，但存根在导入解析前无法依赖 CNG 库，本骨架选 XOR 便于用最短手写机器码完成观察。

4. **存根寄存器、栈与调用约定**。入口 `pushfq` + 15 个寄存器 `push` 共 16 次压栈（128 字节），随后 `sub rsp, 0x28` 提供 Win64 的 32 字节影子空间并保持调用前 `RSP % 16 == 0`；`[rsp+0x20]` 存放 `VirtualProtect` 的 `lpflOldProtect`，同时复用为最后的跳转目标暂存槽。循环状态放在 `r12`（元数据）、`r13`（映像基址）、`r14`（剩余节数）、`r15`（IAT VA）、`rbx`（`VirtualProtect` 地址）、`rbp`（条目指针）、`rdi`/`rsi`（当前节 VA/长度）等非易失寄存器，跨 `call rbx` 不被破坏。每个加密节调用两次 `VirtualProtect`：先 `PAGE_READWRITE(0x04)` 解密写入，再 `PAGE_EXECUTE_READ(0x20)` 恢复，对应运行时「RW → RX」翻转。全部完成后计算 `oepVa = imageBase + oepRva` 存入 `[rsp+0x20]`，`add rsp, 0x28`、逆序 `pop` 15 个寄存器与 `popfq` 使 `RSP` 回到入口值 `S`，目标位于 `S-136`，用 `push qword ptr [rsp-136]` + `ret` 跳转，让 `jmp <OEP>` 语义在保持入口栈对齐（`RSP % 16 == 8`）的前提下完成。

5. **占位符与密钥**。`<OEP_RVA>` 为空表示自动取样本 `AddressOfEntryPoint`，非空时必须是 `0x` 开头的 32 位十六进制且与样本头一致，用于防止打错样本。`<PACK_KEY>` 为 32 位十六进制（16 字节）密钥，只经 `CSKF_PACK_KEY` 环境变量或未入库 JSON 字段 `pack_key` 注入，不设命令行参数与编译宏，日志只记 `key_present`；密钥字节必须写入输出文件元数据供存根解密，所以输出 PE 本身可还原明文，不能视为安全保存密钥。`<INPUT_PE>` 与 `<OUTPUT_PE>` 不得指向同一路径（含大小写与斜杠归一后相同），输出父目录须已存在。

6. **失败分支对应**。原样本含重定位或 TLS 目录：生成侧 `parsePe` 直接抛 `E_VERIFY`，不写出输出文件；节数量超过 95 或新增节头无空间：抛 `E_VERIFY`；OEP 不在原始节内或落到 `.pack` 范围：生成侧抛 `E_VERIFY`，若被错误构造为自指入口则存根恢复后跳回自身会死循环，`VirtualProtect` 被拒或返回 0 时存根也进入 `jmp $` 死循环，二者都表现为进程一直占用 CPU，需在隔离靶场手动结束；样本不含 `VirtualProtect` 导入：抛 `E_VERIFY`；`<PACK_KEY>` 缺失或格式非法、`<OEP_RVA>` 格式非法或与样本不符：按配置错误或校验错误退出。

7. **检测观测入口**。文件侧看新增可执行高熵节 `.pack`、入口点等于最后一节 `VirtualAddress`、节名异常与原始数据尾部附加；运行侧看 `VirtualProtect` 对原节先 RW 后 RX 的连续翻转、`.pack` 内 `lea`/间接 `call` 与 `jmp` 回原节、成功后原节恢复可执行代码；Sysmon 1（进程创建）与 Sysmon 11（写出打包文件）是外部可见事件，页保护与跨节跳转需 ETW-TI/内核遥测或内存扫描补充，细节见文末「对应检测观测」。

## 配置、占位符与日志

只列本卡用到的占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` 取自 D02 第 2 节；`<INPUT_PE>`、`<OUTPUT_PE>`、`<OEP_RVA>`、`<PACK_KEY>` 按 D02 命名规则在卡内声明，跨卡复用前先登记 D02 第 2 节并同步 D18 术语表。`<PACK_KEY>` 按 `secret` 处理：不入命令行（进程列表可见）、不设编译宏、不入日志。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<INPUT_PE>`（本卡新增） | path，默认 `./samples/hello.exe`；≤260 字符，不含 `..` 段 | `input_pe` | `CSKF_INPUT_PE` | `CSKF_INPUT_PE_DEFAULT` | `--input-pe` | 自备待打包 PE32+ 样本；≤64 MiB，仅自编 hello.exe，不提交二进制 |
| `<OUTPUT_PE>`（本卡新增） | path，默认 `./out/hello.packed.exe`；≤260 字符，不含 `..` 段 | `output_pe` | `CSKF_OUTPUT_PE` | `CSKF_OUTPUT_PE_DEFAULT` | `--output-pe` | 输出加壳 PE；不得与 `<INPUT_PE>` 同路径；父目录须已存在，已存在文件会被覆盖 |
| `<OEP_RVA>`（本卡新增） | string，默认 `""`；空=自动取样本头，非空须为 `0x` 加 1–8 位十六进制且非零 | `oep_rva` | `CSKF_OEP_RVA` | `CSKF_OEP_RVA_DEFAULT` | `--oep-rva` | 期望的原始 `AddressOfEntryPoint`；非空时必须与样本头一致，仅用于校验与日志 |
| `<PACK_KEY>`（本卡新增，secret） | secret，无默认；32 位十六进制（16 字节），普通打包必填 | `pack_key`（示例留空） | `CSKF_PACK_KEY` | 禁止（不设） | 不提供 | 按节 XOR 的 16 字节密钥；写入输出元数据供存根使用，日志只记 `key_present` |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项（仅命令行）：`--selftest`（离线内存自检，不读配置/样本、不写文件）、`--help`。合并顺序为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 默认值；错误分类：未知参数或缺值、枚举非法、路径含 `..` 或超 260、`<INPUT_PE>` 与 `<OUTPUT_PE>` 相同、缺 `pack_key` 或其非 32 位十六进制、`oep_rva` 格式非法、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；JSON 已知字段类型不符、样本 PE 结构或约束不满足、`oep_rva` 与样本不符、`--selftest` 断言失败退出 3（`E_VERIFY`）；配置/输入读取或输出写入权限被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；`pack_key` 留空表示经 `CSKF_PACK_KEY` 注入，不提交真实密钥；`oep_rva` 留空表示自动读取样本头）：

```json
{
  "log_level": "INFO",
  "input_pe": "./samples/hello.exe",
  "output_pe": "./out/hello.packed.exe",
  "oep_rva": "",
  "pack_key": ""
}
```

条件：仅在隔离靶场临时目录使用，测试后删除配置、样本与输出，不提交入库；默认配置 `./cskf.json` 不存在时跳过 JSON 层并记 `config.default_missing`，显式 `--config`/`CSKF_CONFIG` 不存在退出 1；普通打包运行时须经 `CSKF_PACK_KEY`（或未入库 JSON）提供 32 位十六进制测试密钥；JSON 块按 RFC 8259 不支持注释与尾随逗号。`--selftest` 跳过配置加载，只读 `--log-level`/`CSKF_LOG_LEVEL`。
检测/噪声：读取配置不产生目标侧内存、网络或文件写入；`config.loaded` 只记输入/输出路径、OEP 模式、日志级别、是否加载 JSON 与 `key_present` 布尔值，不打印 `pack_key`、配置原文与绝对路径；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `pepack`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（写出文件字节数）。事件名：`config.default_missing`、`config.unknown_field`、`config.loaded`、`pe.headers`、`section.plain`、`pe.imports`、`oep.checked`、`pack.layout`、`stub.emit`、`sections.encrypted`、`pack.write`、`pack.ok`、`selftest.begin`、`selfcheck.ok`、`fatal`。

一条虚构的成功流程日志示例（时间戳、RVA 与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"pepack","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO json_loaded=true key_present=true oep=auto input=./samples/hello.exe output=./out/hello.packed.exe"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"pepack","event":"pe.headers","session_id":"","task_id":"","rc":0,"msg":"PE32+ parsed: sections=5 encryptable=3 oep=0x1400 image_size=0x22000 pack_va=0x22000"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"pepack","event":"section.plain","session_id":"","task_id":"","rc":0,"msg":"section kept plaintext (hosts import directory): .rdata"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"pepack","event":"pe.imports","session_id":"","task_id":"","rc":0,"msg":"VirtualProtect found: dll=KERNEL32.dll iat_rva=0x1f2a0 descriptors=1"}
{"ts":"2026-12-23T08:00:00.220Z","level":"INFO","component":"pepack","event":"pack.layout","session_id":"","task_id":"","rc":0,"msg":"pack section layout: va=0x22000 vsize=0x138 raw_size=0x200 raw_ptr=0x21600 meta_rva=0x220f0"}
{"ts":"2026-12-23T08:00:00.230Z","level":"INFO","component":"pepack","event":"stub.emit","session_id":"","task_id":"","rc":0,"msg":"stub and meta built: stub_bytes=235 meta_offset=240 entries=3"}
{"ts":"2026-12-23T08:00:00.240Z","level":"INFO","component":"pepack","event":"sections.encrypted","session_id":"","task_id":"","rc":0,"msg":"original sections XOR encrypted: count=3"}
{"ts":"2026-12-23T08:00:00.280Z","level":"INFO","component":"pepack","event":"pack.write","session_id":"","task_id":"","rc":0,"msg":"packed PE written: out_bytes=139776","bytes":139776}
{"ts":"2026-12-23T08:00:00.290Z","level":"INFO","component":"pepack","event":"pack.ok","session_id":"","task_id":"","rc":0,"msg":"pack finished: encrypted_sections=3 entry_rva=0x22000 oep_rva=0x1400"}
```

条件：仅在已授权隔离靶场运行并把 `stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；成功流程在 `INFO` 级别可见，`DEBUG` 本卡未新增隐藏事件。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、节数量、RVA、长度与结果，`err` 只含短码与简短原因，不含 `pack_key`、节明文/密文、绝对路径与真实配置值。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 正例与 5 个负例全部通过；正常打包写完全部节、存根与元数据后记 `pack.ok` |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、非法 `--log-level`；路径为空/含 `..`/超 260；输入输出同路径；缺 `pack_key` 或非 32 位十六进制；`oep_rva` 非 `0x` 十六进制或为零；显式配置不存在（`E_ARG`）；输入样本不存在（`E_NOT_FOUND`）；输出父目录不存在（`E_ARG`） |
| 2 | `E_INTERNAL` | 文件打开/读取/写入的其他 I/O 失败、文件大小查询失败、短读；未预期的 C++ 异常兜底 |
| 3 | `E_JSON` / `E_VERIFY` | 配置或 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 已知字段类型不符、环境变量字符串不合法（`E_VERIFY`）；PE 非 MZ/无签名/非 PE32+/非 x64/对齐非法/`NumberOfRvaAndSizes<16`/节数量超限/节头无空间/重定位或 TLS 目录存在/导入目录缺失/`VirtualProtect` 未导入/OEP 非法或落入 `.pack`/无可加密节/输出大小溢出/`oep_rva` 与样本不符/自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件、输入样本读取被拒；输出文件创建/写入被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS PE加壳器骨架.cpp`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `PE加壳器骨架.exe`，无额外库依赖，编译产物不提交）。

校验：`PE加壳器骨架.exe --selftest`（离线自检，不读配置和样本、不写文件、不执行输入；期望 `stdout` 末行 `self-check ok`、退出码 0；参数错误退出 1，自检断言失败退出 3，权限被拒退出 4，I/O 或未知异常退出 2；`stderr` 为 D02 JSON Lines，可 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `// PE加壳器骨架.cpp 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `PE加壳器骨架.cpp`。第 1–3 段为声明、日志/文件辅助与严格 JSON，第 4–5 段为命令行与四层配置，第 6–7 段为 PE 头解析与导入定位，第 8–9 段为 x64 存根发射、元数据与 XOR，第 10 段为 `.pack` 布局与写回，第 11–12 段为合成样本构造、离线自检与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写明用途、输入输出、失败走向与约束。

### 1. 文件头、常量、受控错误与通用辅助

本段给出 `PE加壳器骨架.cpp` 的编译前提、头文件、隔离靶场默认宏、PE/存根常量、`CardError` 受控异常与对齐、区间、十六进制、日志级别等基础辅助；全部实现放在匿名命名空间内，`main` 只负责统一日志与退出码。

```cpp
// PE加壳器骨架.cpp 第 1/12 段：文件头、常量、受控错误与通用辅助
// PE 加壳器骨架 —— R-C2X-182；仅用于自备隔离样本（自编 hello.exe）与防守教学。
// 用途：读取 PE32+ 样本头与节表，校验可用性后新增 .pack 节，加密原始节并写入 x64 存根；
//       输出仍是可加载 PE，用于观察加壳文件结构、入口点位置与运行时页保护翻转。
// 依赖：Windows SDK 10.0.22621、MSVC 19.3x x64、标准库；不需要外部加壳或加密库。
// 声明：不针对第三方软件或签名样本；不联网、不持久化；编译/运行产物与样本二进制不提交入库。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <algorithm>
#include <array>
#include <cctype>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <functional>
#include <initializer_list>
#include <string>
#include <utility>
#include <vector>
// 仅有占位符对应的隔离靶场默认值允许写成编译宏；<PACK_KEY> 为 secret，禁止宏默认值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_INPUT_PE_DEFAULT
#define CSKF_INPUT_PE_DEFAULT "./samples/hello.exe"
#endif
#ifndef CSKF_OUTPUT_PE_DEFAULT
#define CSKF_OUTPUT_PE_DEFAULT "./out/hello.packed.exe"
#endif
#ifndef CSKF_OEP_RVA_DEFAULT
#define CSKF_OEP_RVA_DEFAULT ""
#endif
namespace {
// 容量与格式常量：与 D02 路径/载荷基线和 PE 头字段限制保持一致。
constexpr size_t kMaxConfigBytes = 1048576;   // 配置 JSON 上限 1 MiB
constexpr size_t kMaxInputBytes = 67108864;   // 自备输入 PE 上限 64 MiB
constexpr size_t kPathMax = 260;              // D02 path 长度上限
constexpr uint32_t kMaxSections = 96;         // PE 节表上限；新增后仍不得超过
constexpr uint32_t kPackMagic = 0x4B434150u;  // .pack 元数据魔数 ASCII "PACK"
constexpr uint32_t kKeyLen = 16;              // 按节 XOR 密钥长度（字节）
constexpr uint32_t kSectionHeaderSize = 40;   // IMAGE_SECTION_HEADER 固定长度
constexpr uint32_t kMetaHeaderSize = 48;      // 元数据头：8 个 32 位字段 + 16 字节密钥
constexpr uint32_t kImportIndex = 1;          // IMAGE_DIRECTORY_ENTRY_IMPORT
constexpr uint32_t kRelocIndex = 5;           // IMAGE_DIRECTORY_ENTRY_BASERELOC
constexpr uint32_t kTlsIndex = 9;             // IMAGE_DIRECTORY_ENTRY_TLS
constexpr uint32_t kDirCount = 16;            // PE32+ 固定数据目录项数
constexpr uint32_t kPackCharact = IMAGE_SCN_MEM_EXECUTE | IMAGE_SCN_MEM_READ; // .pack 节属性
constexpr const char* kComponent = "pepack";  // 日志 component 固定短名
constexpr int kLogDebug = 0, kLogInfo = 1, kLogWarn = 2, kLogError = 3;

// CardError：受控异常；code 取 D02 退出码 0–4，shortCode 取 D02 错误短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};

// alignUp64：64 位对齐辅助；同时校验 alignment 为非零 2 的幂。
uint64_t alignUp64(uint64_t value, uint64_t alignment) {
    if (alignment == 0 || (alignment & (alignment - 1)) != 0)
        throw CardError(1, "E_ARG", "bad alignment");
    return (value + alignment - 1) & ~(alignment - 1);
}
// alignUp：向上取整到 2 的幂对齐；用 64 位中间值防止 value + alignment - 1 溢出回绕。
uint32_t alignUp(uint32_t value, uint32_t alignment) {
    if (alignment == 0) throw CardError(1, "E_ARG", "alignment is zero");
    uint64_t r = alignUp64(value, alignment);
    if (r > 0xFFFFFFFFull) throw CardError(3, "E_VERIFY", "alignment overflow");
    return static_cast<uint32_t>(r);
}
// isPow2：判断对齐值是否为非零 2 的幂（PE 要求 FileAlignment/SectionAlignment 满足）。
bool isPow2(uint32_t v) { return v != 0 && (v & (v - 1)) == 0; }
// contains：闭开区间 [start, start+size) 是否包含 value；size 为 0 时视为不包含。
bool contains(uint64_t start, uint64_t size, uint64_t value) {
    return size != 0 && value >= start && value < start + size;
}
// write32：小端写 4 字节到缓冲区指定偏移，供元数据补丁与合成样本构造使用。
void write32(std::vector<uint8_t>& buf, size_t off, uint32_t v) {
    if (off + 4 > buf.size()) throw CardError(3, "E_VERIFY", "write32 out of range");
    for (size_t i = 0; i < 4; ++i) buf[off + i] = static_cast<uint8_t>((v >> (i * 8)) & 0xFF);
}
// hex32/hex64：把 RVA、长度等格式化为小写 0x 前缀十六进制，用于日志与报错。
std::string hex32(uint32_t v) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%x", v);
    return b;
}
std::string hex64(uint64_t v) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v));
    return b;
}
// hexNibble：十六进制字符转 0–15；非法字符返回 -1，供密钥与 OEP 解析共用。
int hexNibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
// levelRank：日志级别名转内部等级；非法值返回 -1，由调用方按 E_ARG 处理。
int levelRank(const std::string& s) {
    if (s == "DEBUG") return kLogDebug;
    if (s == "INFO") return kLogInfo;
    if (s == "WARN") return kLogWarn;
    if (s == "ERROR") return kLogError;
    return -1;
}
// g_logLevel：全局日志过滤阈值，由配置/自检入口校验后设置；默认 INFO。
int g_logLevel = kLogInfo;
// g_logEnabled：自检或单元测试可关闭 stderr 输出；默认开启。
bool g_logEnabled = true;
```

条件：见卡头前提；本段只提供编译期常量与纯辅助函数，不读文件、不写日志、不构造 PE 或存根。
检测/噪声：无独立行为，随主流程（配置、打包与自检）触发；不产生系统遥测。

### 2. JSON Lines 日志、UTF-8 校验与文件读写辅助

本段实现 `stderr` JSON Lines 日志（固定字段与 `msg`/`err`/`bytes` 转义）、UTF-8 校验与 Win32 宽字符路径转换，以及整文件读取与写出；读取区分“不存在/权限被拒/超限”，写出区分“父目录不存在/权限被拒/其他 I/O 失败”，为后续配置加载与打包提供统一错误码。

```cpp
// PE加壳器骨架.cpp 第 2/12 段：JSON Lines 日志、UTF-8 校验与文件读写辅助

// jsonEscape：把字符串转成 JSON 字符串字面量内部内容，控制字符写成 \u00XX。
std::string jsonEscape(const std::string& in) {
    std::string out;
    out.reserve(in.size() + 8);
    for (unsigned char c : in) {
        switch (c) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            // 其余控制字符（< 0x20）按 JSON 规范转义，避免破坏行结构。
            if (c < 0x20) {
                char b[8];
                std::snprintf(b, sizeof(b), "\\u%04x", c);
                out += b;
            } else {
                out.push_back(static_cast<char>(c));
            }
        }
    }
    return out;
}
// utcNowMs：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（带 Z），不使用本地时区。
std::string utcNowMs() {
    auto now = std::chrono::system_clock::now();
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  now.time_since_epoch()) % 1000;
    std::time_t t = std::chrono::system_clock::to_time_t(now);
    std::tm gmt{};
    gmtime_s(&gmt, &t);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  gmt.tm_year + 1900, gmt.tm_mon + 1, gmt.tm_mday,
                  gmt.tm_hour, gmt.tm_min, gmt.tm_sec, static_cast<int>(ms.count()));
    return b;
}
// emitLog：写一条 D02 第 4 节 JSON Lines 到 stderr；低于 g_logLevel 的事件直接丢弃。
// 固定字段每行必出；err 与 bytes 为可选字段，未提供时省略，不写 null 占位。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1) {
    if (level < g_logLevel || !g_logEnabled) return;
    // 日志级别名使用 D02 枚举，不把内部整数等级写进输出。
    const char* lv = level == kLogDebug ? "DEBUG"
                   : level == kLogInfo  ? "INFO"
                   : level == kLogWarn  ? "WARN" : "ERROR";
    // msg 按 D02 限制截断到 256 字符，避免单行超长。
    std::string m = msg.size() > 256 ? msg.substr(0, 256) : msg;
    std::string line = "{\"ts\":\"" + utcNowMs() + "\",\"level\":\"" + lv +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(m) + "\"";
    // err 仅在调用方给出非空文本时追加，形如 "E_VERIFY: detail"。
    if (err && *err) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    // bytes 为可选数值字段，-1 表示本次事件不携带字节数。
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
}
// validUtf8：按 RFC 3629 校验 UTF-8 字节序列，拒绝过长编码、代理区与超范围码点。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // 单字节 ASCII 直接通过。
        if (c < 0x80) { ++i; continue; }
        size_t n = 0;          // 后续续字节个数
        uint32_t cp = 0;       // 累积码点
        if ((c & 0xE0) == 0xC0) { n = 1; cp = c & 0x1Fu; }
        else if ((c & 0xF0) == 0xE0) { n = 2; cp = c & 0x0Fu; }
        else if ((c & 0xF8) == 0xF0) { n = 3; cp = c & 0x07u; }
        else return false;     // 非法首字节（含 0x80–0xBF 孤立续字节）
        // 后续续字节必须存在，否则字符串在字符中间被截断。
        if (i + n >= s.size()) return false;
        for (size_t k = 1; k <= n; ++k) {
            unsigned char x = static_cast<unsigned char>(s[i + k]);
            // 续字节高位必须为 10xxxxxx。
            if ((x & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (x & 0x3Fu);
        }
        // 拒绝过长编码（非最短形式）、UTF-16 代理区与超过 U+10FFFF 的码点。
        if ((n == 2 && cp < 0x800) || (n == 3 && cp < 0x10000)) return false;
        if (cp >= 0xD800 && cp <= 0xDFFF) return false;
        if (cp > 0x10FFFF) return false;
        i += n + 1;
    }
    return true;
}
// utf8ToWide：UTF-8 转 UTF-16；失败抛 E_VERIFY，用于调用 Win32 宽字符文件 API。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "path is not valid UTF-8");
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &w[0], n);
    return w;
}
// pathExists：区分“不存在”与“存在但不可访问”；默认配置不存在时据此跳过 JSON 层。
// 返回值 false 表示属性查询出现非预期错误，由调用方按 E_INTERNAL 处理。
bool pathExists(const std::string& path, bool& exists) {
    std::wstring w = utf8ToWide(path);
    DWORD attr = GetFileAttributesW(w.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        // 文件或父路径不存在：明确告知调用方 exists=false。
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            exists = false;
            return true;
        }
        // 权限被拒时保留 exists=true，让后续 CreateFileW 返回 E_PERM 而不是误判为缺配置。
        if (e == ERROR_ACCESS_DENIED) {
            exists = true;
            return true;
        }
        return false;
    }
    exists = true;
    return true;
}
// readWholeFile：读取整个文件并限制最大字节数；missingIsArg 决定不存在报 E_ARG 还是 E_NOT_FOUND，
// tooBigIsJson 决定超限报 E_JSON(3) 还是 E_ARG(1)。权限被拒统一报 E_PERM(4)。
std::vector<uint8_t> readWholeFile(const std::string& path, size_t maxBytes,
                                   bool missingIsArg, bool tooBigIsJson) {
    std::wstring w = utf8ToWide(path);
    HANDLE h = CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 不存在按调用场景区分 E_ARG（显式配置）与 E_NOT_FOUND（输入样本）。
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, missingIsArg ? "E_ARG" : "E_NOT_FOUND",
                            "file not found: " + path);
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "read access denied: " + path);
        throw CardError(2, "E_INTERNAL", "open failed: " + path);
    }
    // 先用 GetFileSizeEx 检查上界，再一次性分配缓冲，避免超大输入耗尽内存。
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) {
        CloseHandle(h);
        throw CardError(2, "E_INTERNAL", "size query failed: " + path);
    }
    if (static_cast<uint64_t>(sz.QuadPart) > maxBytes) {
        CloseHandle(h);
        if (tooBigIsJson) throw CardError(3, "E_JSON", "config exceeds 1 MiB limit");
        throw CardError(1, "E_ARG", "file exceeds size limit: " + path);
    }
    std::vector<uint8_t> buf(static_cast<size_t>(sz.QuadPart));
    size_t done = 0;
    // 分块读取并累计，兼容大于 1 MiB 的大样本；短读由 done != buf.size() 检出。
    while (done < buf.size()) {
        DWORD chunk = static_cast<DWORD>(std::min<size_t>(buf.size() - done, 1u << 20));
        DWORD got = 0;
        if (!ReadFile(h, buf.data() + done, chunk, &got, nullptr)) {
            CloseHandle(h);
            throw CardError(2, "E_INTERNAL", "read failed: " + path);
        }
        if (got == 0) break;
        done += got;
    }
    CloseHandle(h);
    if (done != buf.size())
        throw CardError(2, "E_INTERNAL", "short read: " + path);
    return buf;
}
// writeWholeFile：用 CREATE_ALWAYS 写出完整缓冲区（已存在输出会被覆盖）。
// 父目录不存在报 E_ARG(1)，权限被拒报 E_PERM(4)，其他失败报 E_INTERNAL(2)。
void writeWholeFile(const std::string& path, const std::vector<uint8_t>& data) {
    std::wstring w = utf8ToWide(path);
    HANDLE h = CreateFileW(w.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "write access denied: " + path);
        if (e == ERROR_PATH_NOT_FOUND || e == ERROR_FILE_NOT_FOUND)
            throw CardError(1, "E_ARG", "output directory does not exist: " + path);
        throw CardError(2, "E_INTERNAL", "cannot create output: " + path);
    }
    size_t off = 0;
    // 分块写出，WriteFile 返回 wrote==0 会令循环不前进，因此检查 wrote 并累计。
    while (off < data.size()) {
        DWORD chunk = static_cast<DWORD>(std::min<size_t>(data.size() - off, 1u << 20));
        DWORD wrote = 0;
        if (!WriteFile(h, data.data() + off, chunk, &wrote, nullptr) || wrote == 0) {
            CloseHandle(h);
            throw CardError(2, "E_INTERNAL", "write failed: " + path);
        }
        off += wrote;
    }
    CloseHandle(h);
}
```

条件：见卡头前提；日志只写 `stderr`（不落盘）；文件读写在调用方给出合法路径后执行，配置读取上限 1 MiB、样本输入上限 64 MiB；输出父目录须已存在。
检测/噪声：日志为本程序自产记录，不是系统遥测；文件辅助不独立触发。`<OUTPUT_PE>` 写出时在启用 Sysmon 11（`FileCreate`）的主机上会留下文件创建事件，`<CONFIG_FILE>` 与 `<INPUT_PE>` 的打开可能被 EDR 文件审计记录，本段不产生进程创建或网络事件。

### 3. 最小严格 JSON 对象解析器

本段实现配置所需的严格 JSON 解析：顶层必须是对象，字段名与字符串值支持转义与代理对，未知字段的任意合法 JSON 值按 RFC 8259 递归跳过（深度上限 32），拒绝重复键、尾随内容、BOM 与非 UTF-8；已知字段若值不是字符串则保留标记，由配置层按 `E_VERIFY` 报出。

```cpp
// PE加壳器骨架.cpp 第 3/12 段：最小严格 JSON 对象解析器

// MiniJson：解析顶层 JSON 对象；每个字段记录 key、value 与是否为字符串。
// 语法问题统一抛 E_JSON(3)；已知字段类型问题由 config 层检查 isString 后抛 E_VERIFY。
struct MiniJson {
    struct Entry {
        std::string key;
        std::string value;
        bool isString;
    };
    std::vector<Entry> entries;
    const std::string* s = nullptr;
    size_t pos = 0;
    // fail：抛出 E_JSON，附带简短语法错误原因，供日志 err 字段使用。
    [[noreturn]] void fail(const char* why) const { throw CardError(3, "E_JSON", why); }
    // skipWs：跳过 RFC 8259 允许的 4 种空白字符。
    void skipWs() {
        while (pos < s->size() && ((*s)[pos] == ' ' || (*s)[pos] == '\t' ||
               (*s)[pos] == '\n' || (*s)[pos] == '\r')) ++pos;
    }
    // appendUtf8：把码点按 UTF-8 最短编码追加到 out，供 \uXXXX 转义使用。
    static void appendUtf8(std::string& out, uint32_t cp) {
        // 按码点范围确定字节数与首字节前缀，再从高位到低位写出续字节与首字节。
        uint32_t lead = cp <= 0x7F ? 0 : cp <= 0x7FF ? 0xC0 : cp <= 0xFFFF ? 0xE0 : 0xF0;
        int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (int i = n - 1; i > 0; --i) out.push_back(static_cast<char>(0x80 | ((cp >> (6 * i)) & 0x3F)));
        out.push_back(static_cast<char>(n == 1 ? cp : (lead | (cp >> (6 * (n - 1))))));
    }
    // readHex4：读取 \u 后的 4 位十六进制并返回码元；不足 4 位或非十六进制即失败。
    uint32_t readHex4() {
        if (pos + 4 > s->size()) fail("truncated \\u escape");
        uint32_t v = 0;
        for (int i = 0; i < 4; ++i) {
            int d = hexNibble((*s)[pos++]);
            if (d < 0) fail("bad \\u hex digit");
            v = (v << 4) | static_cast<uint32_t>(d);
        }
        return v;
    }
    // parseStr：解析一个 JSON 字符串值；拒绝裸控制字符与非法转义，支持代理对。
    std::string parseStr() {
        if (pos >= s->size() || (*s)[pos] != '"') fail("expected string");
        ++pos;
        std::string out;
        while (pos < s->size()) {
            unsigned char c = static_cast<unsigned char>((*s)[pos++]);
            if (c == '"') return out;
            // RFC 8259 禁止字符串内出现 U+0000–U+001F 裸控制字符。
            if (c < 0x20) fail("raw control character in string");
            if (c == '\\') {
                if (pos >= s->size()) fail("truncated escape");
                char e = (*s)[pos++];
                switch (e) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    uint32_t cp = readHex4();
                    // 高代理必须紧跟 \u 低代理，合并为补充平面码点。
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (pos + 2 > s->size() || (*s)[pos] != '\\' || (*s)[pos + 1] != 'u')
                            fail("lone high surrogate");
                        pos += 2;
                        uint32_t lo = readHex4();
                        if (lo < 0xDC00 || lo > 0xDFFF) fail("bad low surrogate");
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        fail("lone low surrogate");
                    }
                    appendUtf8(out, cp);
                    break;
                }
                default: fail("bad escape");
                }
            } else out.push_back(static_cast<char>(c));
        }
        fail("unterminated string");
    }
    // skipNumber：按 JSON 数字语法跳过；不用于本卡配置值（本卡字段全为字符串）。
    void skipNumber() {
        if (pos < s->size() && (*s)[pos] == '-') ++pos;
        if (pos >= s->size()) fail("bad number");
        // 整数部分：0 或非零开头的十进制数字（禁止前导零）。
        if ((*s)[pos] == '0') ++pos;
        else if ((*s)[pos] >= '1' && (*s)[pos] <= '9') {
            while (pos < s->size() && std::isdigit(static_cast<unsigned char>((*s)[pos]))) ++pos;
        } else fail("bad number");
        // 可选小数部分：小数点后至少一位数字。
        if (pos < s->size() && (*s)[pos] == '.') {
            ++pos; size_t d = pos;
            while (pos < s->size() && std::isdigit(static_cast<unsigned char>((*s)[pos]))) ++pos;
            if (d == pos) fail("bad fraction");
        }
        // 可选指数部分：e/E、可选正负号、至少一位数字。
        if (pos < s->size() && ((*s)[pos] == 'e' || (*s)[pos] == 'E')) {
            ++pos; if (pos < s->size() && ((*s)[pos] == '+' || (*s)[pos] == '-')) ++pos;
            size_t d = pos;
            while (pos < s->size() && std::isdigit(static_cast<unsigned char>((*s)[pos]))) ++pos;
            if (d == pos) fail("bad exponent");
        }
    }
    // skipValue：递归跳过未知字段的任意合法 JSON 值；depth 上限 32 防止恶意嵌套耗尽栈。
    void skipValue(int depth) {
        if (depth > 32) fail("nesting too deep");
        skipWs();
        if (pos >= s->size()) fail("unexpected end of JSON");
        char c = (*s)[pos];
        if (c == '"') {
            (void)parseStr();
            return;
        }
        if (c == '{') {
            ++pos;
            skipWs();
            if (pos < s->size() && (*s)[pos] == '}') { ++pos; return; }
            for (;;) {
                skipWs();
                (void)parseStr();
                skipWs();
                if (pos >= s->size() || (*s)[pos] != ':') fail("expected ':'");
                ++pos;
                skipValue(depth + 1);
                skipWs();
                if (pos < s->size() && (*s)[pos] == ',') { ++pos; continue; }
                if (pos < s->size() && (*s)[pos] == '}') { ++pos; return; }
                fail("expected ',' or '}'");
            }
        }
        if (c == '[') {
            ++pos;
            skipWs();
            if (pos < s->size() && (*s)[pos] == ']') { ++pos; return; }
            for (;;) {
                skipValue(depth + 1);
                skipWs();
                if (pos < s->size() && (*s)[pos] == ',') { ++pos; continue; }
                if (pos < s->size() && (*s)[pos] == ']') { ++pos; return; }
                fail("expected ',' or ']'");
            }
        }
        // 其余只可能是 true/false/null 或数字，逐字比较字面量或按数字语法跳过。
        if (c == 't') { if (s->compare(pos, 4, "true") != 0) fail("bad literal"); pos += 4; return; }
        if (c == 'f') { if (s->compare(pos, 5, "false") != 0) fail("bad literal"); pos += 5; return; }
        if (c == 'n') { if (s->compare(pos, 4, "null") != 0) fail("bad literal"); pos += 4; return; }
        skipNumber();
    }
    // parse：解析整个文本为顶层对象；拒绝空文本、尾随内容与重复键。
    void parse(const std::string& text) {
        s = &text;
        pos = 0;
        entries.clear();
        skipWs();
        if (pos >= s->size() || (*s)[pos] != '{') fail("top-level value must be a JSON object");
        ++pos;
        skipWs();
        // 空对象 {} 合法，但后续不得再有非空白内容。
        if (pos < s->size() && (*s)[pos] == '}') {
            ++pos;
            skipWs();
            if (pos != s->size()) fail("trailing content after object");
            return;
        }
        for (;;) {
            skipWs();
            std::string key = parseStr();
            skipWs();
            if (pos >= s->size() || (*s)[pos] != ':') fail("expected ':' after key");
            ++pos;
            skipWs();
            if (pos >= s->size()) fail("unexpected end after ':'");
            // 只解析字符串值内容，非字符串值跳过但保留键名与类型标记。
            if ((*s)[pos] == '"') {
                std::string val = parseStr();
                entries.push_back({key, val, true});
            } else {
                skipValue(0);
                entries.push_back({key, std::string(), false});
            }
            skipWs();
            if (pos < s->size() && (*s)[pos] == ',') { ++pos; continue; }
            if (pos < s->size() && (*s)[pos] == '}') { ++pos; break; }
            fail("expected ',' or '}'");
        }
        skipWs();
        if (pos != s->size()) fail("trailing content after object");
        // 重复键拒绝：配置小，直接双重循环比较，避免引入 map 排序与额外依赖。
        for (size_t i = 0; i < entries.size(); ++i) {
            for (size_t j = i + 1; j < entries.size(); ++j) {
                if (entries[i].key == entries[j].key) fail("duplicate key");
            }
        }
    }
};
```

条件：见卡头前提；只在配置层读取 `<CONFIG_FILE>` 后于内存中解析，输入受 1 MiB 上限与嵌套深度 32 限制；不访问网络、不写文件。
检测/噪声：无独立系统行为；解析失败只经 `main` 记一条 `fatal` JSONL 并返回退出码 3（`E_JSON`），不打印配置原文与字段值。

### 4. 命令行选项解析与 `--help`/`--selftest` 分流

本段定义 `CliOptions` 与 `parseArgs`：只接受本卡用到的非敏感选项，未知选项、缺值或位置参数按 `E_ARG` 退出；`--pack-key` 故意不提供命令行入口，避免密钥出现在进程命令行中。`--help` 与 `--selftest` 均为无值开关，由入口分流处理。

```cpp
// PE加壳器骨架.cpp 第 4/12 段：命令行选项解析

// CliOptions：命令行解析结果；has_* 标记字段是否由命令行显式给出，用于四层优先级合并。
// 注意：<PACK_KEY> 为 secret，不提供命令行选项，只能经 CSKF_PACK_KEY 或 JSON 注入。
struct CliOptions {
    bool help = false;                          // --help：只打印用法，不读配置
    bool selftest = false;                      // --selftest：只跑离线内存自检
    bool hasConfig = false;
    std::string configPath;                     // --config <path>（对应 <CONFIG_FILE>）
    bool hasLogLevel = false;
    std::string logLevel;                       // --log-level <level>（对应 <LOG_LEVEL>）
    bool hasInput = false;
    std::string inputPe;                        // --input-pe <path>（对应 <INPUT_PE>）
    bool hasOutput = false;
    std::string outputPe;                       // --output-pe <path>（对应 <OUTPUT_PE>）
    bool hasOep = false;
    std::string oepRva;                         // --oep-rva <0x...>（对应 <OEP_RVA>）
};

// needValue：读取当前选项后的参数值；缺失或为空值时按 E_ARG 退出，防止误吞下一个选项。
const char* needValue(int argc, char** argv, int& i, const char* name) {
    if (i + 1 >= argc)
        throw CardError(1, "E_ARG", std::string("missing value for ") + name);
    const char* v = argv[++i];
    // 空字符串通过命令行无法表达有效值，这里统一按缺值处理。
    if (v == nullptr || *v == '\0')
        throw CardError(1, "E_ARG", std::string("empty value for ") + name);
    return v;
}
// parseArgs：逐项解析 argv[1..]；重复出现的选项以后出现者为准，未知选项与位置参数一律 E_ARG。
CliOptions parseArgs(int argc, char** argv) {
    CliOptions o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i] == nullptr ? std::string() : std::string(argv[i]);
        // 无值开关：帮助与离线自检。
        if (a == "--help") {
            o.help = true;
        } else if (a == "--selftest") {
            o.selftest = true;
        } else if (a == "--config") {
            // 配置文件入口；显式指定但不存在将在 loadConfig 中报 E_ARG。
            o.hasConfig = true;
            o.configPath = needValue(argc, argv, i, "--config");
        } else if (a == "--log-level") {
            // 日志级别；枚举校验延后到配置合并后统一做，保证命令行优先。
            o.hasLogLevel = true;
            o.logLevel = needValue(argc, argv, i, "--log-level");
        } else if (a == "--input-pe") {
            // 待打包的自备样本路径。
            o.hasInput = true;
            o.inputPe = needValue(argc, argv, i, "--input-pe");
        } else if (a == "--output-pe") {
            // 输出加壳 PE 路径；不得与输入同路径，由配置层校验。
            o.hasOutput = true;
            o.outputPe = needValue(argc, argv, i, "--output-pe");
        } else if (a == "--oep-rva") {
            // 期望的原始入口点 RVA（十六进制字符串，空串不能用命令行表达）。
            o.hasOep = true;
            o.oepRva = needValue(argc, argv, i, "--oep-rva");
        } else {
            // 未知选项、位置参数或刻意拒绝的 --pack-key 都在这里失败。
            throw CardError(1, "E_ARG", "unknown argument: " + a);
        }
    }
    return o;
}
```

条件：见卡头前提；`--help` 与 `--selftest` 都不读样本与配置文件；`--oep-rva` 传空串不可行，自动模式请用 JSON 的 `"oep_rva": ""` 或环境变量留空。
检测/噪声：本段只解析进程参数，不读写文件、不联网；`--help` 仅向 `stdout` 打印用法（非系统遥测），参数错误由 `main` 在 `stderr` 记 `fatal` 并退出 1，进程命令行中的 `--input-pe`/`--output-pe` 可能出现在 Sysmon 1 或安全日志 4688 的 `CommandLine` 中。

### 5. 四层配置合并、路径/OEP/密钥校验与配置日志

本段实现 `PackConfig` 与 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认」合并 `log_level`、`input_pe`、`output_pe`、`oep_rva`，`pack_key` 只有环境变量与 JSON 两层；`--selftest` 不经过本段。校验失败按 D02 退出 1/3/4；成功后只记录字段开关与路径，不输出密钥。

```cpp
// PE加壳器骨架.cpp 第 5/12 段：四层配置合并、路径/OEP/密钥校验与配置日志

// PackConfig：合并并校验后的最终打包配置；key 为 16 字节节 XOR 密钥，不进入日志。
struct PackConfig {
    std::string logLevel;                       // DEBUG/INFO/WARN/ERROR
    std::string inputPe;                        // <INPUT_PE>
    std::string outputPe;                       // <OUTPUT_PE>
    std::string oepRva;                         // <OEP_RVA> 原始文本，空串表示自动
    std::array<uint8_t, kKeyLen> key{};         // <PACK_KEY> 解码后的 16 字节
    bool hasExpectedOep = false;                // 是否提供了非空 <OEP_RVA>
    uint32_t expectedOep = 0;                   // 期望的 AddressOfEntryPoint
    bool jsonLoaded = false;                    // 是否成功加载并解析了 JSON 配置
};

// hasDotDotSegment：判断路径是否含 ".." 段；D02 禁止路径用 ".." 越出工作目录。
bool hasDotDotSegment(const std::string& p) {
    size_t i = 0;
    while (i <= p.size()) {
        size_t j = i;
        // 同时把 '/' 与 '\\' 视为分隔符，覆盖 Windows 风格路径。
        while (j < p.size() && p[j] != '/' && p[j] != '\\') ++j;
        if (j - i == 2 && p[i] == '.' && p[i + 1] == '.') return true;
        if (j == p.size()) break;
        i = j + 1;
    }
    return false;
}
// validPath：按 D02 path 规则校验：非空、≤260、无 NUL、无 ".." 段。
bool validPath(const std::string& p) {
    if (p.empty() || p.size() > kPathMax) return false;
    if (p.find('\0') != std::string::npos) return false;
    return !hasDotDotSegment(p);
}
// foldPath：把路径反斜杠转正斜杠并转小写，用于判断输入输出是否指向同一文件。
std::string foldPath(const std::string& p) {
    std::string r;
    r.reserve(p.size());
    for (unsigned char c : p) {
        if (c == '\\') r.push_back('/');
        else r.push_back(static_cast<char>(std::tolower(c)));
    }
    return r;
}
// parseOepRva：空串返回 false 表示自动；否则必须为 0x 前缀的 1–8 位十六进制且非零。
// 格式错误抛 E_ARG(1)；返回值 true 时把解析结果写入 out。
bool parseOepRva(const std::string& s, uint32_t& out) {
    if (s.empty()) return false;
    if (s.size() < 3 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X'))
        throw CardError(1, "E_ARG", "oep_rva must be empty or 0x-prefixed hex");
    if (s.size() > 10)
        throw CardError(1, "E_ARG", "oep_rva exceeds 32 bits");
    uint64_t v = 0;
    for (size_t i = 2; i < s.size(); ++i) {
        int d = hexNibble(s[i]);
        if (d < 0) throw CardError(1, "E_ARG", "oep_rva has non-hex digit");
        v = (v << 4) | static_cast<uint64_t>(d);
        if (v > 0xFFFFFFFFull)
            throw CardError(1, "E_ARG", "oep_rva exceeds 32 bits");
    }
    if (v == 0) throw CardError(1, "E_ARG", "oep_rva must be non-zero");
    out = static_cast<uint32_t>(v);
    return true;
}
// parseKeyHex：把 32 位十六进制字符串解码为 16 字节密钥；长度或字符非法返回 false。
bool parseKeyHex(const std::string& s, std::array<uint8_t, kKeyLen>& key) {
    if (s.size() != kKeyLen * 2) return false;
    for (uint32_t i = 0; i < kKeyLen; ++i) {
        int hi = hexNibble(s[i * 2]);
        int lo = hexNibble(s[i * 2 + 1]);
        if (hi < 0 || lo < 0) return false;
        key[i] = static_cast<uint8_t>((hi << 4) | lo);
    }
    return true;
}
// envNonEmpty：读取环境变量；未设置或为空串时返回空字符串（空值视为未提供）。
std::string envNonEmpty(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
// loadConfig：解析配置入口、读取可选 JSON、按四层优先级合并并校验最终值。
// 失败分支：路径/枚举/密钥/OEP 格式问题 E_ARG(1)；JSON 语法或编码问题 E_JSON(3)；
//           已知字段类型不符 E_VERIFY(3)；配置读取权限被拒 E_PERM(4)。
PackConfig loadConfig(const CliOptions& o) {
    // 第一步：解析配置路径，命令行优先于 CSKF_CONFIG，再回退默认 ./cskf.json。
    std::string cfgPath;
    bool explicitCfg = false;
    if (o.hasConfig) {
        cfgPath = o.configPath;
        explicitCfg = true;
    } else {
        std::string ev = envNonEmpty("CSKF_CONFIG");
        if (!ev.empty()) {
            cfgPath = ev;
            explicitCfg = true;
        } else {
            cfgPath = CSKF_CONFIG_DEFAULT;
        }
    }
    if (!validPath(cfgPath)) throw CardError(1, "E_ARG", "invalid config path");
    // 先应用命令行/环境变量日志级别，确保 default_missing 等早期日志受阈值过滤。
    std::string earlyLvl = o.hasLogLevel ? o.logLevel : envNonEmpty("CSKF_LOG_LEVEL");
    if (!earlyLvl.empty()) {
        int lr0 = levelRank(earlyLvl);
        if (lr0 < 0) throw CardError(1, "E_ARG", "invalid log_level: " + earlyLvl);
        g_logLevel = lr0;
    }
    MiniJson json;
    bool jsonLoaded = false;
    std::vector<std::string> unknownKeys;
    bool exists = false;
    // pathExists 失败只可能是属性查询内部错误，按 E_INTERNAL 处理。
    if (!pathExists(cfgPath, exists))
        throw CardError(2, "E_INTERNAL", "config path query failed");
    if (!exists) {
        // 显式来源（--config/CSKF_CONFIG）缺失必须退出 1；默认路径缺失只记 WARN 并继续。
        if (explicitCfg)
            throw CardError(1, "E_ARG", "explicit config file not found: " + cfgPath);
        emitLog(kLogWarn, "config.default_missing", 0,
                "default config not found, continuing without JSON layer");
    } else {
        // 超 1 MiB 归 E_JSON；读取权限被拒由 readWholeFile 抛 E_PERM。
        std::vector<uint8_t> bytes = readWholeFile(cfgPath, kMaxConfigBytes, true, true);
        // 拒绝 UTF-8 BOM（EF BB BF）与非 UTF-8 字节，避免解析器接受歧义内容。
        if (bytes.size() >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF)
            throw CardError(3, "E_JSON", "config has UTF-8 BOM");
        std::string text(bytes.begin(), bytes.end());
        if (!validUtf8(text))
            throw CardError(3, "E_JSON", "config is not valid UTF-8");
        json.parse(text);
        jsonLoaded = true;
        // 已知字段先检查类型；未知字段只收集键名，等日志级别确定后再按阈值输出 WARN。
        static const char* known[] = {"log_level", "input_pe", "output_pe", "oep_rva", "pack_key"};
        for (const auto& e : json.entries) {
            bool isKnown = false;
            for (const char* k : known) {
                if (e.key == k) { isKnown = true; break; }
            }
            if (isKnown && !e.isString)
                throw CardError(3, "E_VERIFY", "config field must be a string: " + e.key);
            if (!isKnown) unknownKeys.push_back(e.key);
        }
    }
    // jsonValue：从已解析的 JSON 对象中取字符串字段；不存在返回 false。
    auto jsonValue = [&](const char* key, std::string& out) -> bool {
        if (!jsonLoaded) return false;
        for (const auto& e : json.entries) {
            if (e.key == key) { out = e.value; return true; }
        }
        return false;
    };
    // pick：按“命令行 > CSKF_* 环境变量（非空）> JSON > 默认”合并一个普通字段。
    auto pick = [&](bool hasCli, const std::string& cli, const char* envName,
                    const char* jsonKey, const std::string& defVal) -> std::string {
        if (hasCli) return cli;
        std::string ev = envNonEmpty(envName);
        if (!ev.empty()) return ev;
        std::string jv;
        if (jsonValue(jsonKey, jv)) return jv;
        return defVal;
    };
    PackConfig cfg;
    cfg.logLevel = pick(o.hasLogLevel, o.logLevel, "CSKF_LOG_LEVEL", "log_level",
                        CSKF_LOG_LEVEL_DEFAULT);
    cfg.inputPe = pick(o.hasInput, o.inputPe, "CSKF_INPUT_PE", "input_pe",
                       CSKF_INPUT_PE_DEFAULT);
    cfg.outputPe = pick(o.hasOutput, o.outputPe, "CSKF_OUTPUT_PE", "output_pe",
                        CSKF_OUTPUT_PE_DEFAULT);
    cfg.oepRva = pick(o.hasOep, o.oepRva, "CSKF_OEP_RVA", "oep_rva",
                      CSKF_OEP_RVA_DEFAULT);
    cfg.jsonLoaded = jsonLoaded;
    // 校验并应用日志级别；确定阈值后再输出未知字段 WARN，保证级别过滤生效。
    int lr = levelRank(cfg.logLevel);
    if (lr < 0) throw CardError(1, "E_ARG", "invalid log_level: " + cfg.logLevel);
    g_logLevel = lr;
    for (const auto& k : unknownKeys)
        emitLog(kLogWarn, "config.unknown_field", 0,
                "unknown config field ignored: " + k);
    // 路径校验：非空、长度、无 ".."；输入输出归一后不得相同，避免覆盖输入样本。
    if (!validPath(cfg.inputPe)) throw CardError(1, "E_ARG", "invalid input_pe path");
    if (!validPath(cfg.outputPe)) throw CardError(1, "E_ARG", "invalid output_pe path");
    if (foldPath(cfg.inputPe) == foldPath(cfg.outputPe))
        throw CardError(1, "E_ARG", "output_pe must differ from input_pe");
    // <OEP_RVA> 可选：空串=自动，非空必须先通过格式校验，稍后与样本头交叉核对。
    cfg.hasExpectedOep = parseOepRva(cfg.oepRva, cfg.expectedOep);
    // <PACK_KEY> 只经环境变量或 JSON 注入；普通打包缺失或格式非法按 E_ARG(1) 退出。
    std::string keyHex = envNonEmpty("CSKF_PACK_KEY");
    if (keyHex.empty()) jsonValue("pack_key", keyHex);
    if (keyHex.empty())
        throw CardError(1, "E_ARG", "missing pack_key (inject via CSKF_PACK_KEY or JSON)");
    if (!parseKeyHex(keyHex, cfg.key))
        throw CardError(1, "E_ARG", "pack_key must be 32 hex characters");
    // 记录合并结果：仅记 key_present 布尔值与字段开关，不打印密钥、配置原文与绝对路径。
    emitLog(kLogInfo, "config.loaded", 0,
            "config loaded: log_level=" + cfg.logLevel +
            " json_loaded=" + (jsonLoaded ? "true" : "false") +
            " key_present=true oep=" +
            (cfg.hasExpectedOep ? hex32(cfg.expectedOep) : std::string("auto")) +
            " input=" + cfg.inputPe + " output=" + cfg.outputPe);
    return cfg;
}
```

条件：见卡头前提；`<PACK_KEY>` 由隔离靶场环境变量 `CSKF_PACK_KEY` 或未入库 JSON 注入，源码与配置示例不含可用密钥；`<CONFIG_FILE>` 默认缺失时跳过 JSON 层并记 WARN，显式指定缺失退出 1。
检测/噪声：配置加载只读取可选 JSON 与查询环境变量，不写文件；`config.loaded` / `config.unknown_field` 为本程序自产 JSONL，只含级别、开关、OEP 模式与路径，不含密钥内容；未知字段仅记字段名。

### 6. PE32+ 头与节表解析、样本约束校验

本段定义 `SectionInfo`/`PeImage`、RVA 到文件偏移的原始数据映射与 `parsePe`：校验 DOS/NT 头、x64 与 PE32+ 魔数、对齐参数、节数量与节头空间，读取导入/重定位/TLS 数据目录并拒绝重定位与 TLS，校验 OEP 位于原始节且不落入新 `.pack` 范围，计算 `.pack` 的 `VirtualAddress` 并标记承载导入目录的明文节。

```cpp
// PE加壳器骨架.cpp 第 6/12 段：PE32+ 头与节表解析、样本约束校验

// SectionInfo：一个原始节的头副本、文件映射与虚拟范围，供校验、加密与元数据使用。
struct SectionInfo {
    IMAGE_SECTION_HEADER hdr{};   // 原始节头 40 字节副本（保留原字段，不改动原节）
    uint32_t index = 0;           // 节在节表中的序号（0 起始）
    std::string name;             // 取 Name[8] 中 NUL 前的可读名称，仅用于日志
    uint32_t rawOff = 0;          // PointerToRawData：文件中的原始数据偏移
    uint32_t rawSize = 0;         // SizeOfRawData：文件中的原始数据长度
    uint32_t va = 0;              // VirtualAddress：加载后的 RVA
    uint32_t vSize = 0;           // VirtualSize：加载后的有效虚拟长度
    bool hostsImport = false;     // 是否包含导入目录 RVA（该节必须保持明文）
    bool encrypted = false;       // 是否纳入按节 XOR 加密列表
};

// PeImage：解析后的 PE32+ 内存模型；file 为可修改字节副本，nt 为头结构副本。
struct PeImage {
    std::vector<uint8_t> file;    // 输入文件全部字节（打包时在其上原地修改并追加）
    uint32_t e_lfanew = 0;        // NT 头文件偏移
    IMAGE_NT_HEADERS64 nt{};      // DOS 头中 e_lfanew 指向的固定 NT 头副本
    std::vector<SectionInfo> sections;
    uint32_t fileAlign = 0;       // FileAlignment
    uint32_t sectAlign = 0;       // SectionAlignment
    uint32_t sectionTableOff = 0; // 节表起始文件偏移
    uint32_t sectionTableEnd = 0; // 现有节表结束偏移；新节头写在此处
    uint32_t firstRaw = 0;        // 最小 PointerToRawData（有原始数据的节）
    uint32_t importRva = 0;       // DataDirectory[IMPORT].VirtualAddress
    uint32_t importSize = 0;      // DataDirectory[IMPORT].Size
    uint32_t relocRva = 0;        // DataDirectory[BASERELOC].VirtualAddress
    uint32_t tlsRva = 0;          // DataDirectory[TLS].VirtualAddress
    uint32_t oepRva = 0;          // 原始 AddressOfEntryPoint
    uint32_t packVa = 0;          // 新 .pack 节的 VirtualAddress（已对齐）
};

// rvaToFile：把 RVA 映射到文件偏移，要求 [rva, rva+need) 完整落在某节原始数据内。
// 无法映射时抛 E_VERIFY(3)；need 必须大于 0（调用方至少读取 1 字节）。
uint32_t rvaToFile(const PeImage& pe, uint32_t rva, uint32_t need) {
    if (need == 0) throw CardError(1, "E_ARG", "rvaToFile need must be non-zero");
    for (const auto& s : pe.sections) {
        if (s.rawSize == 0) continue;
        uint64_t start = s.va;
        uint64_t end = start + s.rawSize;
        // 同时检查起点与终点，防止导入目录/字符串跨越节末尾读取到无关数据。
        if (rva >= start && static_cast<uint64_t>(rva) + need <= end)
            return static_cast<uint32_t>(s.rawOff + (rva - s.va));
    }
    throw CardError(3, "E_VERIFY", "RVA " + hex32(rva) + " not backed by raw section data");
}
// parsePe：解析并校验 PE32+ 样本；成功返回 PeImage，失败抛 E_VERIFY(3)。
// 约束：x64 PE32+；无重定位/TLS 目录；有导入目录；节数量新增后 ≤96；节头有空间；
//       OEP 位于原始节且不在新 .pack 范围；至少有 1 个可加密节。
PeImage parsePe(std::vector<uint8_t> bytes) {
    PeImage pe;
    pe.file = std::move(bytes);
    // 1) DOS 头：必须存在完整 64 字节头、MZ 魔数，e_lfanew 不得为负且指向完整 NT 头。
    if (pe.file.size() < sizeof(IMAGE_DOS_HEADER)) throw CardError(3, "E_VERIFY", "file too small for DOS header");
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, pe.file.data(), sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "DOS magic MZ missing");
    if (dos.e_lfanew < 0) throw CardError(3, "E_VERIFY", "negative e_lfanew");
    uint64_t ntOff = static_cast<uint64_t>(dos.e_lfanew);
    if (ntOff + sizeof(IMAGE_NT_HEADERS64) > pe.file.size())
        throw CardError(3, "E_VERIFY", "e_lfanew points past end of file");
    pe.e_lfanew = static_cast<uint32_t>(ntOff);
    DWORD sig = 0;
    std::memcpy(&sig, pe.file.data() + pe.e_lfanew, sizeof(sig));
    if (sig != IMAGE_NT_SIGNATURE) throw CardError(3, "E_VERIFY", "PE signature missing");
    // 复制固定 NT 头（Signature + FileHeader + 240 字节 OptionalHeader64）；
    // 若 SizeOfOptionalHeader 大于 240，其扩展字节保留在 file 缓冲中不被覆盖。
    std::memcpy(&pe.nt, pe.file.data() + pe.e_lfanew, sizeof(pe.nt));
    // 2) 架构与格式：只接受 x64 PE32+，拒绝 x86、ARM64 或 PE32。
    if (pe.nt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64)
        throw CardError(3, "E_VERIFY", "only x64 PE32+ samples are supported");
    if (pe.nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "not a PE32+ optional header");
    if (pe.nt.FileHeader.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64))
        throw CardError(3, "E_VERIFY", "optional header too small");
    pe.fileAlign = pe.nt.OptionalHeader.FileAlignment;
    pe.sectAlign = pe.nt.OptionalHeader.SectionAlignment;
    // 对齐参数必须是 2 的幂，FileAlignment 在 0x200–0x10000 且不大于 SectionAlignment。
    if (!isPow2(pe.fileAlign) || !isPow2(pe.sectAlign) ||
        pe.fileAlign < 0x200 || pe.fileAlign > 0x10000 || pe.sectAlign < pe.fileAlign)
        throw CardError(3, "E_VERIFY", "invalid section/file alignment");
    // 数据目录固定按 16 项处理；不足 16 项时拒绝，避免读取不存在的 DataDirectory 项。
    if (pe.nt.OptionalHeader.NumberOfRvaAndSizes < kDirCount)
        throw CardError(3, "E_VERIFY", "NumberOfRvaAndSizes < 16");
    // 3) 节数量与节表范围：新增 1 节后不得超过 96；原样本最多 95 节。
    uint32_t numSec = pe.nt.FileHeader.NumberOfSections;
    if (numSec == 0 || numSec + 1 > kMaxSections)
        throw CardError(3, "E_VERIFY",
                        "section count exceeds NumberOfSections limit (max 95 before packing)");
    uint64_t secTabOff64 = ntOff + 4 + 20 + pe.nt.FileHeader.SizeOfOptionalHeader;
    if (secTabOff64 + static_cast<uint64_t>(numSec) * kSectionHeaderSize > pe.file.size())
        throw CardError(3, "E_VERIFY", "section table out of file bounds");
    pe.sectionTableOff = static_cast<uint32_t>(secTabOff64);
    pe.sectionTableEnd = pe.sectionTableOff + numSec * kSectionHeaderSize;
    pe.sections.reserve(numSec);
    pe.firstRaw = 0xFFFFFFFFu;
    // 4) 逐节读取：复制 40 字节头并记录名称、文件范围与虚拟范围；校验原始数据不越界。
    for (uint32_t i = 0; i < numSec; ++i) {
        SectionInfo s;
        s.index = i;
        std::memcpy(&s.hdr, pe.file.data() + pe.sectionTableOff + i * kSectionHeaderSize,
                    kSectionHeaderSize);
        char name[9] = {};
        std::memcpy(name, s.hdr.Name, 8);
        s.name = name;
        s.rawOff = s.hdr.PointerToRawData;
        s.rawSize = s.hdr.SizeOfRawData;
        s.va = s.hdr.VirtualAddress;
        s.vSize = s.hdr.Misc.VirtualSize;
        // rawSize==0 的节（如 .bss）没有文件数据，跳过范围检查也不参与后续加密。
        if (s.rawSize != 0) {
            uint64_t end = static_cast<uint64_t>(s.rawOff) + s.rawSize;
            if (end > pe.file.size())
                throw CardError(3, "E_VERIFY", "section raw data out of file: " + s.name);
            if (s.rawOff < pe.firstRaw) pe.firstRaw = s.rawOff;
        }
        pe.sections.push_back(s);
    }
    if (pe.firstRaw == 0xFFFFFFFFu)
        throw CardError(3, "E_VERIFY", "no section has raw data");
    // 5) 新增节头空间：必须位于 SizeOfHeaders 内且不覆盖第一节原始数据。
    uint32_t sizeOfHeaders = pe.nt.OptionalHeader.SizeOfHeaders;
    if (sizeOfHeaders == 0 ||
        pe.sectionTableEnd + kSectionHeaderSize > sizeOfHeaders ||
        pe.sectionTableEnd + kSectionHeaderSize > pe.firstRaw)
        throw CardError(3, "E_VERIFY", "no room in PE headers for .pack section header");
    // 6) 数据目录：导入必须存在；重定位/TLS 存在时骨架会破坏加载流程，直接拒绝。
    const auto& dd = pe.nt.OptionalHeader.DataDirectory;
    pe.importRva = dd[kImportIndex].VirtualAddress;
    pe.importSize = dd[kImportIndex].Size;
    pe.relocRva = dd[kRelocIndex].VirtualAddress;
    pe.tlsRva = dd[kTlsIndex].VirtualAddress;
    if (pe.tlsRva != 0)
        throw CardError(3, "E_VERIFY",
                        "TLS directory present; TLS callbacks run before stub and would break");
    if (pe.relocRva != 0)
        throw CardError(3, "E_VERIFY",
                        "base relocation directory present; encrypted reloc data breaks loader");
    if (pe.importRva == 0 || pe.importSize < 20)
        throw CardError(3, "E_VERIFY", "import directory missing");
    // 7) OEP：必须非零且落在某个原始节的虚拟范围内（取 VirtualSize 与 SizeOfRawData 较大者）。
    pe.oepRva = pe.nt.OptionalHeader.AddressOfEntryPoint;
    if (pe.oepRva == 0) throw CardError(3, "E_VERIFY", "AddressOfEntryPoint is zero");
    bool oepInside = false;
    for (const auto& s : pe.sections) {
        uint64_t span = std::max<uint64_t>(s.vSize, s.rawSize);
        if (contains(s.va, span, pe.oepRva)) { oepInside = true; break; }
    }
    if (!oepInside) throw CardError(3, "E_VERIFY", "OEP is outside all original sections");
    // 8) 计算新节 VirtualAddress：所有原始节虚拟末尾按 SectionAlignment 对齐后的最大值。
    uint64_t maxEnd = 0;
    for (const auto& s : pe.sections) {
        uint64_t span = std::max<uint64_t>(s.vSize, s.rawSize);
        uint64_t end = alignUp64(static_cast<uint64_t>(s.va) + span, pe.sectAlign);
        if (end > maxEnd) maxEnd = end;
    }
    if (maxEnd > 0xFFFF0000ull)
        throw CardError(3, "E_VERIFY", "virtual layout exceeds 32-bit RVA range");
    pe.packVa = static_cast<uint32_t>(alignUp64(maxEnd, pe.sectAlign));
    // 若 OEP 意外落在 .pack 范围（不可能通过上面的原始节检查，但保留防御性校验）。
    if (pe.oepRva >= pe.packVa)
        throw CardError(3, "E_VERIFY", "OEP falls inside the new .pack section");
    // 9) 标记导入目录所在节：加载器在入口前解析导入表，该节必须保持明文。
    bool importHosted = false;
    for (auto& s : pe.sections) {
        uint64_t span = std::max<uint64_t>(s.vSize, s.rawSize);
        if (contains(s.va, span, pe.importRva)) {
            s.hostsImport = true;
            importHosted = true;
        }
    }
    if (!importHosted)
        throw CardError(3, "E_VERIFY", "import directory not contained in any section");
    // 10) 统计可加密节：有原始数据且不承载导入目录的节；一个都没有则拒绝。
    uint32_t encryptable = 0;
    for (auto& s : pe.sections) {
        s.encrypted = (s.rawSize != 0) && !s.hostsImport;
        if (s.encrypted) ++encryptable;
    }
    if (encryptable == 0)
        throw CardError(3, "E_VERIFY", "no original section eligible for encryption");
    // 日志只记节数量、可加密节数、OEP、原映像大小与新节 VA，不写样本字节。
    emitLog(kLogInfo, "pe.headers", 0,
            "PE32+ parsed: sections=" + std::to_string(pe.sections.size()) +
            " encryptable=" + std::to_string(encryptable) +
            " oep=" + hex32(pe.oepRva) +
            " image_size=" + hex32(pe.nt.OptionalHeader.SizeOfImage) +
            " pack_va=" + hex32(pe.packVa));
    for (const auto& s : pe.sections) {
        if (s.hostsImport)
            emitLog(kLogInfo, "section.plain", 0,
                    "section kept plaintext (hosts import directory): " + s.name);
    }
    return pe;
}
```

条件：见卡头前提；输入为自编 hello.exe，需以 `/DYNAMICBASE:NO /FIXED` 链接移除重定位目录且不含 TLS；`<OEP_RVA>` 与样本头的交叉核对在下一段 `packOnce` 中进行。
检测/噪声：本段只在内存中解析副本，不写文件、不执行样本；成功时自产 `pe.headers` 与 `section.plain` JSONL；失败分支只抛出受控异常，不修改输入文件。

### 7. 导入表扫描与 `VirtualProtect` IAT 槽定位

本段遍历 `IMAGE_IMPORT_DESCRIPTOR` 数组，优先用 `OriginalFirstThunk`（INT）枚举按名导入项，精确匹配 `VirtualProtect` 并返回 `FirstThunk`（IAT）对应槽的 RVA；存根运行时从该槽读取已由加载器解析的函数地址。找不到时按 `E_VERIFY(3)` 拒绝，避免生成一个必然在 `call rbx` 处崩溃的输出样本。

```cpp
// PE加壳器骨架.cpp 第 7/12 段：导入表扫描与 VirtualProtect IAT 槽定位

// readRvaCString：从 RVA 映射的原始节数据读取 NUL 结尾字符串，上限 maxLen 字节。
// 用于读取导入 DLL 名与 IMAGE_IMPORT_BY_NAME 中的函数名；未闭合或越界抛 E_VERIFY。
std::string readRvaCString(const PeImage& pe, uint32_t rva, size_t maxLen) {
    uint32_t off = rvaToFile(pe, rva, 1);
    std::string out;
    while (off < pe.file.size() && out.size() < maxLen) {
        char c = static_cast<char>(pe.file[off++]);
        if (c == '\0') return out;
        out.push_back(c);
    }
    throw CardError(3, "E_VERIFY", "unterminated string in import directory");
}
// findVirtualProtectIat：查找样本导入的 VirtualProtect，返回其 IAT 槽（FirstThunk 项）的 RVA。
// 说明：按名字匹配，不限制 DLL 名必须为 KERNEL32.dll（API 集可能转发到 KERNELBASE 等）；
//       只取槽 RVA，实际函数地址由 Windows 加载器在入口点执行前写入该槽。
// 失败分支：导入表结构损坏、超 4096 个描述符或找不到 VirtualProtect 均抛 E_VERIFY(3)。
uint32_t findVirtualProtectIat(const PeImage& pe) {
    uint32_t descRva = pe.importRva;
    uint32_t descCount = 0;
    // 导入描述符数组以全零项结束；限制 4096 项防止损坏样本导致无限扫描。
    for (uint32_t i = 0; i < 4096; ++i, descRva += 20) {
        uint32_t off = rvaToFile(pe, descRva, 20);
        IMAGE_IMPORT_DESCRIPTOR d{};
        std::memcpy(&d, pe.file.data() + off, sizeof(d));
        // 全零描述符结束整个导入表。
        if (d.OriginalFirstThunk == 0 && d.Name == 0 && d.FirstThunk == 0) break;
        // 有名字导入的 DLL 必须有 Name 与 FirstThunk，否则结构损坏。
        if (d.Name == 0 || d.FirstThunk == 0)
            throw CardError(3, "E_VERIFY", "malformed import descriptor");
        ++descCount;
        std::string dll = readRvaCString(pe, d.Name, 256);
        // 优先读 INT（OriginalFirstThunk）中的名称 RVA；为 0 时退回 FirstThunk。
        uint32_t thunkRva = d.OriginalFirstThunk ? d.OriginalFirstThunk : d.FirstThunk;
        for (uint32_t j = 0; j < 8192; ++j) {
            // 防止 RVA 加法溢出 32 位；正常样本 thunk 表远小于该上限。
            uint64_t rawThunk = static_cast<uint64_t>(thunkRva) + static_cast<uint64_t>(j) * 8;
            if (rawThunk + 8 > 0xFFFFFFFFull) break;
            uint32_t toff = rvaToFile(pe, static_cast<uint32_t>(rawThunk), 8);
            uint64_t thunk = 0;
            std::memcpy(&thunk, pe.file.data() + toff, 8);
            // 0 项结束当前 DLL 的 thunk 数组。
            if (thunk == 0) break;
            // 最高位为 1 表示按序号导入，没有函数名，跳过。
            if (thunk & (1ull << 63)) continue;
            // IMAGE_IMPORT_BY_NAME = WORD Hint 后紧跟 NUL 结尾函数名；跳过 2 字节 Hint。
            uint32_t nameRva = static_cast<uint32_t>(thunk & 0x7FFFFFFFull);
            std::string fn = readRvaCString(pe, nameRva + 2, 256);
            // 精确匹配导出名；命中后校验对应 IAT 槽在原始节数据中有映射。
            if (fn == "VirtualProtect") {
                uint64_t iat64 = static_cast<uint64_t>(d.FirstThunk) +
                                 static_cast<uint64_t>(j) * 8;
                if (iat64 > 0xFFFFFFFFull)
                    throw CardError(3, "E_VERIFY", "IAT RVA overflow");
                uint32_t iatRva = static_cast<uint32_t>(iat64);
                (void)rvaToFile(pe, iatRva, 8);
                emitLog(kLogInfo, "pe.imports", 0,
                        "VirtualProtect found: dll=" + dll + " iat_rva=" + hex32(iatRva) +
                        " descriptors=" + std::to_string(descCount));
                return iatRva;
            }
        }
    }
    throw CardError(3, "E_VERIFY",
                    "sample does not import VirtualProtect (required by stub)");
}
```

条件：见卡头前提；输入样本须在源码中引用一次 `VirtualProtect` 使其进入导入表，且承载导入表的节保持明文；仅在内存中扫描，不加载样本、不调用任何导入函数。
检测/噪声：无独立系统行为，随 `packOnce` 触发；成功时自产 `pe.imports` JSONL（含 DLL 名与 IAT RVA，来自自备样本）；不产生 API 调用遥测。

### 8. x64 存根机器码构造与相对位移回填

本段实现最小 x64 机器码发射器 `StubEmitter` 与 `buildStub`：按字节发出需求行要求的存根逻辑（`pushfq` 与 15 个寄存器保存 → `lea` 取元数据 → 逐节加载条目的 RVA/长度 → `VirtualProtect(PAGE_READWRITE)` → 按 16 字节密钥循环异或 → `VirtualProtect(PAGE_EXECUTE_READ)` → 计算 OEP VA → 恢复寄存器 → `push [rsp-136]` 与 `ret` 跳转）；失败分支 `jz` 全部跳到末尾 `jmp $` 死循环，所有 `rel32` 在函数内回填。

```cpp
// PE加壳器骨架.cpp 第 8/12 段：x64 存根机器码构造与相对位移回填

// StubEmitter：最小 x64 机器码发射器；只提供本卡存根所需的追加与 rel32 原地回填。
struct StubEmitter {
    std::vector<uint8_t> code;   // 顺序累积的机器码字节

    // u8：追加 1 字节。
    void u8(uint8_t v) { code.push_back(v); }

    // bytes：追加一组字节（指令编码常量），便于按指令逐行加注释。
    void bytes(std::initializer_list<uint8_t> v) {
        code.insert(code.end(), v.begin(), v.end());
    }

    // u32：追加 4 字节小端值（用于 32 位立即数）。
    void u32(uint32_t v) {
        for (int i = 0; i < 4; ++i) code.push_back(static_cast<uint8_t>(v >> (i * 8)));
    }

    // pos：当前代码长度，作为标签位置使用。
    size_t pos() const { return code.size(); }

    // reserveRel32：预留 4 字节 rel32 占位并返回占位起始偏移，稍后由 patchRel32 回填。
    size_t reserveRel32() {
        size_t at = code.size();
        u32(0);
        return at;
    }

    // patchRel32：把 [at, at+4) 改写为 target - (at+4) 的有符号 32 位小端值。
    // 调用方保证 target 为同一段代码内的标签位置；偏移在 ±2 GiB 内。
    void patchRel32(size_t at, size_t target) {
        int64_t rel = static_cast<int64_t>(target) - static_cast<int64_t>(at + 4);
        uint32_t v = static_cast<uint32_t>(static_cast<int32_t>(rel));
        for (size_t i = 0; i < 4; ++i) code[at + i] = static_cast<uint8_t>((v >> (i * 8)) & 0xFF);
    }
};

// buildStub：生成存根机器码；leaDispPos 返回 "lea r12,[rip+disp32]" 中 disp32 的偏移，
// 由 packOnce 在确定元数据偏移后回填（metaOffset - (leaDispPos + 4)）。
// 输入/输出：元数据布局见第 9 段：magic@0, count@4, metaRva@8, stubRva@12,
//           oepRva@16, iatRva@20, key[16]@32, entries@48（每条 rva(4)+size(4)）。
// 失败分支：不抛异常；运行时 VirtualProtect 返回 0 时跳到 fail 标签自旋（EB FE）。
std::vector<uint8_t> buildStub(size_t& leaDispPos) {
    StubEmitter e;
    // ---- 序言：保存标志与 15 个通用寄存器（x64 无 pushad，用逐寄存器 push 等效） ----
    e.u8(0x9C);                                         // pushfq
    e.bytes({0x50, 0x51, 0x52, 0x53, 0x55, 0x56, 0x57}); // push rax/rcx/rdx/rbx/rbp/rsi/rdi
    e.bytes({0x41, 0x50, 0x41, 0x51, 0x41, 0x52, 0x41, 0x53,
             0x41, 0x54, 0x41, 0x55, 0x41, 0x56, 0x41, 0x57}); // push r8..r15
    // 16 次 push 共 128 字节；再减 0x28：32 字节 Win64 影子空间 + 8 字节对齐，并留 [rsp+0x20]。
    e.bytes({0x48, 0x83, 0xEC, 0x28});                  // sub rsp, 0x28

    // ---- 定位元数据并计算映像基址：r12 = metaVA，r13 = metaVA - metaRva ----
    e.bytes({0x4C, 0x8D, 0x25});                        // lea r12, [rip + disp32]
    leaDispPos = e.reserveRel32();                      // disp32 占位，后续按 metaOffset 回填
    e.bytes({0x4D, 0x89, 0xE5});                        // mov r13, r12
    e.bytes({0x41, 0x8B, 0x44, 0x24, 0x08});            // mov eax, [r12+8]  metaRva（零扩展）
    e.bytes({0x49, 0x29, 0xC5});                        // sub r13, rax     r13 = imageBase
    e.bytes({0x45, 0x8B, 0x74, 0x24, 0x04});            // mov r14d, [r12+4] 剩余节数
    e.bytes({0x45, 0x8B, 0x7C, 0x24, 0x14});            // mov r15d, [r12+20] iatRva（零扩展）
    e.bytes({0x4D, 0x01, 0xEF});                        // add r15, r13     r15 = &IAT 槽
    e.bytes({0x49, 0x8B, 0x1F});                        // mov rbx, [r15]   rbx = VirtualProtect
    e.bytes({0x49, 0x8D, 0x6C, 0x24, 0x30});            // lea rbp, [r12+48] 条目数组指针

    // ---- 节循环：r14d==0 时跳到收尾；每轮取 rva/size 并做两次 VirtualProtect ----
    size_t loopTop = e.pos();                           // 标签 loop_top
    e.bytes({0x45, 0x85, 0xF6});                        // test r14d, r14d
    e.bytes({0x0F, 0x84});                              // jz done_loop (rel32)
    size_t jzDone = e.reserveRel32();
    e.bytes({0x8B, 0x7D, 0x00});                        // mov edi, [rbp]    节 RVA（零扩展）
    e.bytes({0x4C, 0x01, 0xEF});                        // add rdi, r13      rdi = 节内存 VA
    e.bytes({0x8B, 0x75, 0x04});                        // mov esi, [rbp+4]  解密长度
    // 第一次 VirtualProtect(rcx=VA, rdx=len, r8d=PAGE_READWRITE, r9=&old)。
    e.bytes({0x48, 0x89, 0xF9});                        // mov rcx, rdi
    e.bytes({0x48, 0x89, 0xF2});                        // mov rdx, rsi
    e.bytes({0x41, 0xB8, 0x04, 0x00, 0x00, 0x00});      // mov r8d, 4 (PAGE_READWRITE)
    e.bytes({0x4C, 0x8D, 0x4C, 0x24, 0x20});            // lea r9, [rsp+0x20]
    e.bytes({0xFF, 0xD3});                              // call rbx
    e.bytes({0x85, 0xC0});                              // test eax, eax
    e.bytes({0x0F, 0x84});                              // jz fail (rel32)
    size_t jzFail1 = e.reserveRel32();

    // ---- 解密循环：for (rax=0; rax<rsi; ++rax) byte[rdi+rax] ^= key[rax & 15] ----
    e.bytes({0x31, 0xC0});                              // xor eax, eax
    size_t decLoop = e.pos();                           // 标签 decrypt_loop
    e.bytes({0x48, 0x39, 0xF0});                        // cmp rax, rsi
    e.bytes({0x0F, 0x83});                              // jae decrypt_done (rel32)
    size_t jaeDecDone = e.reserveRel32();
    e.bytes({0x89, 0xC1});                              // mov ecx, eax
    e.bytes({0x83, 0xE1, 0x0F});                        // and ecx, 15
    e.bytes({0x41, 0x0F, 0xB6, 0x54, 0x0C, 0x20});      // movzx edx, byte [r12+rcx+0x20]
    e.bytes({0x30, 0x14, 0x07});                        // xor byte [rdi+rax], dl
    e.bytes({0x48, 0xFF, 0xC0});                        // inc rax
    e.bytes({0xE9});                                    // jmp decrypt_loop (rel32)
    size_t jmpDec = e.reserveRel32();

    // ---- 解密完成：第二次 VirtualProtect 恢复 PAGE_EXECUTE_READ(0x20) ----
    size_t decDone = e.pos();                           // 标签 decrypt_done
    e.bytes({0x48, 0x89, 0xF9});                        // mov rcx, rdi
    e.bytes({0x48, 0x89, 0xF2});                        // mov rdx, rsi
    e.bytes({0x41, 0xB8, 0x20, 0x00, 0x00, 0x00});      // mov r8d, 0x20 (PAGE_EXECUTE_READ)
    e.bytes({0x4C, 0x8D, 0x4C, 0x24, 0x20});            // lea r9, [rsp+0x20]
    e.bytes({0xFF, 0xD3});                              // call rbx
    e.bytes({0x85, 0xC0});                              // test eax, eax
    e.bytes({0x0F, 0x84});                              // jz fail (rel32)
    size_t jzFail2 = e.reserveRel32();
    // 节条目前进 8 字节，节数减一，回到循环顶部。
    e.bytes({0x48, 0x83, 0xC5, 0x08});                  // add rbp, 8
    e.bytes({0x49, 0xFF, 0xCE});                        // dec r14
    e.bytes({0xE9});                                    // jmp loop_top (rel32)
    size_t jmpLoop = e.reserveRel32();

    // ---- 收尾：计算 OEP VA，暂存到 [rsp+0x20]，恢复寄存器并跳转 ----
    size_t done = e.pos();                              // 标签 done_loop
    e.bytes({0x41, 0x8B, 0x44, 0x24, 0x10});            // mov eax, [r12+16] oepRva（零扩展）
    e.bytes({0x4C, 0x01, 0xE8});                        // add rax, r13      rax = OEP VA
    e.bytes({0x48, 0x89, 0x44, 0x24, 0x20});            // mov [rsp+0x20], rax
    e.bytes({0x48, 0x83, 0xC4, 0x28});                  // add rsp, 0x28     释放影子空间
    // 逆序 pop：r15..r8、rdi、rsi、rbp、rbx、rdx、rcx、rax，最后 popfq；rsp 回到入口值 S。
    e.bytes({0x41, 0x5F, 0x41, 0x5E, 0x41, 0x5D, 0x41, 0x5C,
             0x41, 0x5B, 0x41, 0x5A, 0x41, 0x59, 0x41, 0x58,
             0x5F, 0x5E, 0x5D, 0x5B, 0x5A, 0x59, 0x58, 0x9D});
    // 跳转目标此前存放在 rsp0+0x20 = S-136；push 回栈后用 ret 取出，使 rsp 最终仍为 S。
    e.bytes({0xFF, 0xB4, 0x24, 0x78, 0xFF, 0xFF, 0xFF}); // push qword ptr [rsp-136]
    e.u8(0xC3);                                         // ret -> OEP
    // 失败标签：jmp $ 自旋（EB FE），进程占用 CPU，需在隔离靶场手动终止。
    size_t fail = e.pos();                              // 标签 fail
    e.bytes({0xEB, 0xFE});                              // jmp fail
    // 回填所有 rel32 跳转：目标位置 - (占位位置 + 4)。
    e.patchRel32(jzDone, done);
    e.patchRel32(jzFail1, fail);
    e.patchRel32(jzFail2, fail);
    e.patchRel32(jaeDecDone, decDone);
    e.patchRel32(jmpDec, decLoop);
    e.patchRel32(jmpLoop, loopTop);
    return e.code;
}
```

条件：见卡头前提；存根在 x64 Windows 用户态运行，依赖样本 IAT 中已解析的 `VirtualProtect`；仅当生成侧通过 `<OEP_RVA>`/PE 校验并写出合法输出后才会被执行（本卡不运行样本）。
检测/噪声：本段只生成字节，无独立系统事件；生成的存根字节特征是检测侧可分析的静态对象（代码中无导入字符串、只从 IAT 取 `VirtualProtect`、含 `pushfq` 与 15 个 `push`、循环异或与 `jmp $` 自旋），运行时行为在「对应检测观测」中汇总。

### 9. 节 XOR 加解密与 `.pack` 元数据构造

本段实现按节 XOR 循环（生成侧加密文件原始数据、第 12 段自检做往返验证）与 `buildMeta` 元数据打包。XOR 使用与存根完全相同的密钥索引 `i & 15` 且每节从偏移 0 重新计数；元数据字段偏移与第 8 段存根的 `mov eax,[r12+8]`、`[r12+4]`、`[r12+16]`、`[r12+20]`、`[r12+rcx+0x20]`、`[r12+48+...]` 一一对应。

```cpp
// PE加壳器骨架.cpp 第 9/12 段：节 XOR 加解密与 .pack 元数据构造

// xorRange：对 data[off, off+len) 逐字节异或 key[i & 15]；XOR 自逆，加密与解密共用。
// 索引 i 从 0 开始按节各自计数，必须与存根解密循环一致；越界抛 E_VERIFY。
void xorRange(std::vector<uint8_t>& data, uint32_t off, uint32_t len,
              const std::array<uint8_t, kKeyLen>& key) {
    uint64_t end = static_cast<uint64_t>(off) + len;
    if (end > data.size())
        throw CardError(3, "E_VERIFY", "xorRange exceeds buffer bounds");
    // kKeyLen 为 16（2 的幂），用位与代替取模，生成侧与存根行为一致。
    for (uint32_t i = 0; i < len; ++i) {
        data[off + i] ^= key[i & (kKeyLen - 1)];
    }
}
// buildMeta：按存根约定的偏移生成元数据块（48 字节头 + 每加密节 8 字节条目）。
// 参数：metaRva=元数据自身 RVA，stubRva=.pack 起始 RVA（即入口），oepRva=原始入口，
//       iatRva=VirtualProtect 的 IAT 槽 RVA，key=16 字节 XOR 密钥，enc=按节序排列的加密节。
// 元数据不写节名，只写 rva 与 size；返回值可直接复制到 .pack 原始数据 metaOffset 处。
std::vector<uint8_t> buildMeta(uint32_t metaRva, uint32_t stubRva, uint32_t oepRva,
                               uint32_t iatRva, const std::array<uint8_t, kKeyLen>& key,
                               const std::vector<const SectionInfo*>& enc) {
    // 字段布局：0 magic / 4 sectionCount / 8 metaRva / 12 stubRva /
    //           16 oepRva / 20 iatRva / 24 reserved / 28 reserved / 32 key[16] / 48 entries。
    std::vector<uint8_t> meta(kMetaHeaderSize + enc.size() * 8, 0);
    // put32：小端写 32 位字段到元数据缓冲指定偏移。
    auto put32 = [&](size_t off, uint32_t v) {
        for (size_t i = 0; i < 4; ++i)
            meta[off + i] = static_cast<uint8_t>((v >> (i * 8)) & 0xFF);
    };
    // 头部标识与节数：存根只按 sectionCount 循环，不校验 magic（骨架保持最短指令）。
    put32(0, kPackMagic);
    put32(4, static_cast<uint32_t>(enc.size()));
    // 自身与入口 RVA：存根用 metaRva 算 imageBase，用 stubRva 仅作调试参照。
    put32(8, metaRva);
    put32(12, stubRva);
    // OEP 与 IAT 槽 RVA：存根据此算跳转目标并从 IAT 槽读取 VirtualProtect。
    put32(16, oepRva);
    put32(20, iatRva);
    // 两个 32 位保留字段保持 0，便于后续扩展版本/标志而不改动存根偏移。
    put32(24, 0);
    put32(28, 0);
    // 16 字节 XOR 密钥：必须写入输出文件供存根解密，因此输出 PE 本身可还原明文。
    std::memcpy(meta.data() + 32, key.data(), kKeyLen);
    // 节条目：每项 8 字节 = VirtualAddress(4) + SizeOfRawData(4)（小端）。
    for (size_t i = 0; i < enc.size(); ++i) {
        put32(kMetaHeaderSize + i * 8, enc[i]->va);
        put32(kMetaHeaderSize + i * 8 + 4, enc[i]->rawSize);
    }
    return meta;
}
```

条件：见卡头前提；元数据随输出文件写入隔离靶场目录，测试后与输出 PE 一并删除；密钥仅用于自备样本的演示加密。
检测/噪声：无独立系统行为；生成的元数据位于 `.pack` 高熵可执行节内，文件静态扫描可见 `"PACK"` 魔数、节表 `rva/size` 条目与 16 字节密钥（这是该骨架的启发式特征，不是系统遥测）。

### 10. `.pack` 节布局、原节加密、头字段改写与输出写回

本段 `packOnce` 串起完整生成流程：读取并解析样本 → 交叉核对 `<OEP_RVA>` → 定位 `VirtualProtect` IAT 槽 → 构造存根与元数据并回填 `lea` 偏移 → 在输出副本中加密原节原始数据 → 按 `FileAlignment` 追加 `.pack` 原始数据 → 新节头写入节表末尾 → 改写 `NumberOfSections`、`AddressOfEntryPoint`、`SizeOfImage`（数据目录保持不变）→ `CREATE_ALWAYS` 写出 `<OUTPUT_PE>`；失败时在写出前抛出，不留下半成品。

```cpp
// PE加壳器骨架.cpp 第 10/12 段：.pack 节布局、原节加密、头字段改写与输出写回

// PackResult：一次打包的结果摘要，供入口记录 pack.ok 日志。
struct PackResult {
    uint32_t encryptedSections = 0; // 被 XOR 加密的原节数量
    uint32_t packVa = 0;            // 新 .pack 节 RVA，即新的 AddressOfEntryPoint
    uint32_t oepRva = 0;            // 原始入口点 RVA（写入元数据供存根跳转）
    uint32_t iatRva = 0;            // VirtualProtect IAT 槽 RVA
    size_t outBytes = 0;            // 输出文件总字节数
};

// packOnce：按 PackConfig 完成一次自备 PE32+ 样本打包；返回打包摘要。
// 失败分支：缺文件 E_NOT_FOUND(1)；大小超限 E_ARG(1)；PE 约束/OEP 不符/无可加密节/溢出
//           E_VERIFY(3)；输出写权限被拒 E_PERM(4)；其他 I/O 失败 E_INTERNAL(2)。
PackResult packOnce(const PackConfig& cfg) {
    // 1) 读取输入样本并解析；readWholeFile 对不存在报 E_NOT_FOUND，超 64 MiB 报 E_ARG。
    std::vector<uint8_t> src = readWholeFile(cfg.inputPe, kMaxInputBytes, false, false);
    PeImage pe = parsePe(std::move(src));
    // 2) 可选 <OEP_RVA>：非空必须与样本头 AddressOfEntryPoint 完全一致，防止打错样本/目标。
    if (cfg.hasExpectedOep && pe.oepRva != cfg.expectedOep)
        throw CardError(3, "E_VERIFY",
                        "configured oep_rva " + hex32(cfg.expectedOep) +
                        " does not match input AddressOfEntryPoint " + hex32(pe.oepRva));
    if (cfg.hasExpectedOep)
        emitLog(kLogInfo, "oep.checked", 0,
                "oep_rva matched configured value: " + hex32(pe.oepRva));
    // 3) 找到样本导入的 VirtualProtect；存根运行时将直接 call [imageBase + iatRva]。
    uint32_t iatRva = findVirtualProtectIat(pe);
    // 4) 收集可加密节：parsePe 已排除承载导入目录的节与 rawSize==0 的节。
    std::vector<const SectionInfo*> enc;
    for (const auto& s : pe.sections) {
        if (s.encrypted) enc.push_back(&s);
    }
    if (enc.empty())
        throw CardError(3, "E_VERIFY", "no section can be encrypted");
    // 5) 构造存根机器码并确定 .pack 内布局：stub[0..stubSize) → NOP 到 16 字节 → meta。
    size_t leaDispPos = 0;
    std::vector<uint8_t> stub = buildStub(leaDispPos);
    uint32_t metaOff = alignUp(static_cast<uint32_t>(stub.size()), 16);
    uint64_t packVSize64 = static_cast<uint64_t>(metaOff) +
                           kMetaHeaderSize + static_cast<uint64_t>(enc.size()) * 8;
    if (packVSize64 > 0x7FFFFFFFull)
        throw CardError(3, "E_VERIFY", ".pack virtual size overflow");
    uint32_t packVSize = static_cast<uint32_t>(packVSize64);
    // SizeOfRawData 按 FileAlignment 对齐；存根与元数据之后补 0 到节原始大小。
    uint32_t packRawSize = alignUp(packVSize, pe.fileAlign);
    // 新节原始数据放在原文件末尾按 FileAlignment 对齐后的偏移处；总输出上限 128 MiB。
    uint64_t rawPtr64 = alignUp64(pe.file.size(), pe.fileAlign);
    if (rawPtr64 + packRawSize > 2ull * kMaxInputBytes)
        throw CardError(3, "E_VERIFY", "packed output exceeds 128 MiB limit");
    uint32_t packRawPtr = static_cast<uint32_t>(rawPtr64);
    // 更新后的 SizeOfImage = align_up(packVa + packVSize, SectionAlignment)，须落在 32 位 RVA 内。
    uint64_t newImageEnd = alignUp64(static_cast<uint64_t>(pe.packVa) + packVSize, pe.sectAlign);
    if (newImageEnd > 0xFFFFFFFFull)
        throw CardError(3, "E_VERIFY", "SizeOfImage overflow");
    uint32_t metaRva = pe.packVa + metaOff;
    // 6) 组装 .pack 原始内容：存根 + NOP 对齐填充 + 元数据（节条目按原节顺序）。
    std::vector<uint8_t> pack(static_cast<size_t>(packRawSize), 0);
    std::memcpy(pack.data(), stub.data(), stub.size());
    std::fill(pack.begin() + static_cast<std::ptrdiff_t>(stub.size()),
              pack.begin() + static_cast<std::ptrdiff_t>(metaOff), 0x90);
    std::vector<uint8_t> meta = buildMeta(metaRva, pe.packVa, pe.oepRva, iatRva,
                                          cfg.key, enc);
    std::memcpy(pack.data() + metaOff, meta.data(), meta.size());
    // 回填存根的 lea r12,[rip+disp32]：目标 meta 偏移相对 lea 下一条指令的差值。
    // packVa 同时出现在两条指令地址中相互抵消，故只需节内相对偏移。
    int64_t leaDisp = static_cast<int64_t>(metaOff) -
                      static_cast<int64_t>(leaDispPos + 4);
    if (leaDisp < -0x80000000ll || leaDisp > 0x7FFFFFFFll)
        throw CardError(3, "E_VERIFY", "lea displacement out of rel32 range");
    write32(pack, leaDispPos, static_cast<uint32_t>(static_cast<int32_t>(leaDisp)));
    // 记录布局：仅含 RVA/大小/偏移，不含密钥与样本字节。
    emitLog(kLogInfo, "pack.layout", 0,
            "pack section layout: va=" + hex32(pe.packVa) +
            " vsize=" + hex32(packVSize) + " raw_size=" + hex32(packRawSize) +
            " raw_ptr=" + hex32(packRawPtr) + " meta_rva=" + hex32(metaRva));
    emitLog(kLogInfo, "stub.emit", 0,
            "stub and meta built: stub_bytes=" + std::to_string(stub.size()) +
            " meta_offset=" + std::to_string(metaOff) +
            " entries=" + std::to_string(enc.size()));
    // 7) 在输出副本中加密原节原始数据：XOR 自逆，存根按元数据条目逐节解密回明文。
    std::vector<uint8_t> out = pe.file;
    for (const SectionInfo* s : enc)
        xorRange(out, s->rawOff, s->rawSize, cfg.key);
    emitLog(kLogInfo, "sections.encrypted", 0,
            "original sections XOR encrypted: count=" + std::to_string(enc.size()));
    // 8) 把原文件尾部补齐到新节原始偏移（FileAlignment 边界），再追加 .pack 原始数据。
    out.resize(static_cast<size_t>(packRawPtr), 0);
    out.insert(out.end(), pack.begin(), pack.end());
    // 9) 改写 NT 头：节数 +1、入口点指向 .pack 首、SizeOfImage 扩展到新节末尾。
    //    注意：不触碰 OptionalHeader.DataDirectory，16 个数据目录项原样保留。
    pe.nt.FileHeader.NumberOfSections = static_cast<WORD>(pe.sections.size() + 1);
    pe.nt.OptionalHeader.AddressOfEntryPoint = pe.packVa;
    pe.nt.OptionalHeader.SizeOfImage = static_cast<DWORD>(newImageEnd);
    std::memcpy(out.data() + pe.e_lfanew, &pe.nt, sizeof(pe.nt));
    // 10) 在原节表末尾写入新 IMAGE_SECTION_HEADER：名字 .pack、属性仅 EXECUTE|READ。
    IMAGE_SECTION_HEADER sh{};
    std::memcpy(sh.Name, ".pack", 5);
    sh.Misc.VirtualSize = packVSize;
    sh.VirtualAddress = pe.packVa;
    sh.SizeOfRawData = packRawSize;
    sh.PointerToRawData = packRawPtr;
    sh.PointerToRelocations = 0;
    sh.PointerToLinenumbers = 0;
    sh.NumberOfRelocations = 0;
    sh.NumberOfLinenumbers = 0;
    sh.Characteristics = kPackCharact;
    if (pe.sectionTableEnd + sizeof(sh) > out.size())
        throw CardError(3, "E_VERIFY", "section header write out of bounds");
    std::memcpy(out.data() + pe.sectionTableEnd, &sh, sizeof(sh));
    // 11) 写出输出 PE；失败时未创建或已截断由 writeWholeFile 抛受控错误，不记 pack.ok。
    writeWholeFile(cfg.outputPe, out);
    emitLog(kLogInfo, "pack.write", 0,
            "packed PE written: out_bytes=" + std::to_string(out.size()),
            nullptr, static_cast<long long>(out.size()));
    PackResult r;
    r.encryptedSections = static_cast<uint32_t>(enc.size());
    r.packVa = pe.packVa;
    r.oepRva = pe.oepRva;
    r.iatRva = iatRva;
    r.outBytes = out.size();
    return r;
}
```

条件：见卡头前提；仅在隔离靶场临时目录运行，`<INPUT_PE>` 为自编 hello.exe，`<PACK_KEY>` 为测试用 32 位十六进制，`<OUTPUT_PE>` 父目录已存在且不与输入相同；生成物测试后删除，不提交入库。
检测/噪声：写出 `<OUTPUT_PE>` 在启用 Sysmon 11 的主机上产生 `FileCreate` 事件（含输出文件名与哈希，若配置哈希）；本程序自身以 `PE加壳器骨架.exe` 运行时产生 Sysmon 1（`Image`/`CommandLine`，命令行可见 `--input-pe`/`--output-pe`，不含 `pack_key`）；不联网、不创建子进程、不执行生成的样本。

### 11. 合成 PE 构造与负例断言

本段在内存中构造最小 PE32+（`.text` + `.rdata`，导入 `KERNEL32!VirtualProtect`）并给出负例断言辅助 `expectVerify`，供第 12 段 `runSelftest` 验证 `parsePe` 的节数/可加密节/OEP/`.pack` VA 计算、`findVirtualProtectIat` 的 IAT 槽定位与 TLS、重定位、OEP 越界、节数量超限、导入缺失 5 个拒绝分支；构造只写内存，不落盘、不执行。

```cpp
// PE加壳器骨架.cpp 第 11/12 段：合成 PE 构造与负例断言

// makeSyntheticPe：构造 0x800 字节的最小 PE32+ 内存映像（仅用于自检，不写入磁盘）。
// 布局：DOS 头@0x0，NT 头@0x80，节表@0x188（2 节），.text VA=0x1000 OEP=0x1000，
//       .rdata VA=0x2000 承载导入目录（RVA 0x2000–0x20A0），导入 KERNEL32!VirtualProtect。
std::vector<uint8_t> makeSyntheticPe() {
    std::vector<uint8_t> f(0x800, 0);
    // 局部写 16/64 位辅助：write32 已在第 1 段提供，这里补 2 字节与 8 字节写入。
    auto p16 = [&](size_t off, uint16_t v) {
        f[off] = static_cast<uint8_t>(v & 0xFF);
        f[off + 1] = static_cast<uint8_t>((v >> 8) & 0xFF);
    };
    auto p64 = [&](size_t off, uint64_t v) {
        for (size_t i = 0; i < 8; ++i)
            f[off + i] = static_cast<uint8_t>((v >> (i * 8)) & 0xFF);
    };
    // DOS 头：MZ 魔数与 e_lfanew=0x80。
    p16(0, IMAGE_DOS_SIGNATURE);
    write32(f, 0x3C, 0x80);
    // NT 固定头：PE 签名、AMD64、2 节、可选头长度 240、EXECUTABLE_IMAGE|LARGE_ADDRESS_AWARE。
    const size_t nt = 0x80;
    std::memcpy(f.data() + nt, "PE\0\0", 4);
    p16(nt + 4, IMAGE_FILE_MACHINE_AMD64);
    p16(nt + 6, 2);
    p16(nt + 20, 240);
    p16(nt + 22, 0x22);
    // OptionalHeader64 固定字段：PE32+ 魔数、OEP=0x1000、ImageBase、对齐、映像/头大小。
    const size_t opt = nt + 24;
    p16(opt + 0, IMAGE_NT_OPTIONAL_HDR64_MAGIC);
    write32(f, opt + 4, 0x200);             // SizeOfCode
    write32(f, opt + 16, 0x1000);           // AddressOfEntryPoint
    p64(opt + 24, 0x140000000ull);          // ImageBase
    write32(f, opt + 32, 0x1000);           // SectionAlignment
    write32(f, opt + 36, 0x200);            // FileAlignment
    write32(f, opt + 56, 0x3000);           // SizeOfImage
    write32(f, opt + 60, 0x400);            // SizeOfHeaders
    p16(opt + 68, 3);                       // Subsystem: IMAGE_SUBSYSTEM_WINDOWS_CUI
    write32(f, opt + 108, 16);              // NumberOfRvaAndSizes
    // DataDirectory[IMPORT]=RVA 0x2000 / Size 40；重定位与 TLS 目录保持 0。
    write32(f, opt + 112 + 1 * 8, 0x2000);
    write32(f, opt + 112 + 1 * 8 + 4, 40);
    // 节表@nt+24+240=0x188：第 0 节 .text（RX，含 OEP），第 1 节 .rdata（R，含导入表）。
    const size_t sec = nt + 24 + 240;
    std::memcpy(f.data() + sec, ".text", 5);
    write32(f, sec + 8, 0x200);             // VirtualSize
    write32(f, sec + 12, 0x1000);           // VirtualAddress
    write32(f, sec + 16, 0x200);            // SizeOfRawData
    write32(f, sec + 20, 0x400);            // PointerToRawData
    write32(f, sec + 36, 0x60000020);       // CODE|EXECUTE|READ
    const size_t sec1 = sec + 40;
    std::memcpy(f.data() + sec1, ".rdata", 6);
    write32(f, sec1 + 8, 0x200);
    write32(f, sec1 + 12, 0x2000);
    write32(f, sec1 + 16, 0x200);
    write32(f, sec1 + 20, 0x600);
    write32(f, sec1 + 36, 0x40000040);      // INITIALIZED_DATA|READ
    // .rdata 文件偏移 0x600：1 个导入描述符 + INT + IAT + DLL 名 + Hint/函数名。
    const size_t imp = 0x600;
    write32(f, imp + 0, 0x2040);            // OriginalFirstThunk
    write32(f, imp + 12, 0x2080);           // Name -> "KERNEL32.dll"
    write32(f, imp + 16, 0x2060);           // FirstThunk (IAT)
    p64(0x640, 0x2090);                     // INT[0] -> IMAGE_IMPORT_BY_NAME
    p64(0x660, 0x2090);                     // IAT[0]（运行时会由加载器覆盖）
    std::memcpy(f.data() + 0x680, "KERNEL32.dll", 13);
    // IMAGE_IMPORT_BY_NAME：0x690 起 2 字节 Hint=0，0x692 起函数名（含结尾 NUL）。
    std::memcpy(f.data() + 0x692, "VirtualProtect", 15);
    return f;
}
// expectVerify：要求 parsePe 对给定合成样本抛 E_VERIFY(3)；接受或抛出其他错误都视为自检失败。
void expectVerify(const char* name, std::vector<uint8_t> bytes, int& negCount) {
    try {
        PeImage pe = parsePe(std::move(bytes));
        (void)pe;
    } catch (const CardError& e) {
        if (e.code == 3 && std::string(e.shortCode) == "E_VERIFY") {
            ++negCount;
            return;
        }
        throw CardError(3, "E_VERIFY",
                        std::string("selftest: unexpected error for ") + name + ": " + e.shortCode);
    }
    throw CardError(3, "E_VERIFY", std::string("selftest: negative case accepted: ") + name);
}
```

条件：见卡头前提；合成 PE 仅存在于内存，不写入磁盘、不执行；负例通过 `expectVerify` 要求 `parsePe` 抛 `E_VERIFY(3)`，接受或抛出其他错误码都会让自检失败。
检测/噪声：本段只构造内存字节并调用解析函数，无文件写入、无网络、无进程创建；解析成功时自产 `pe.headers`/`section.plain`/`pe.imports` 日志，负例在抛错前不产生系统遥测。

### 12. 离线自检、用法输出、`run` 分流与 `main` 入口

本段定义 `runSelftest`（组合密钥解析、合成 PE 布局、IAT 定位、存根编码、XOR 往返与 5 个负例，打印摘要并以 `self-check ok` 结束）、`printUsage`、`run` 的 `--help`/`--selftest`/普通打包分流，以及 `main` 的退出码映射；`--selftest` 不读配置与样本，未知异常兜底返回 2。

```cpp
// PE加壳器骨架.cpp 第 12/12 段：离线自检、用法输出、run 分流与 main 入口
// runSelftest：离线内存自检；不读配置/样本、不写文件、不执行任何 PE。
// 失败时抛 E_VERIFY(3)，成功打印摘要并以 "self-check ok" 结束。
void runSelftest() {
    emitLog(kLogInfo, "selftest.begin", 0, "offline packer self-check begin");
    // 1) 密钥解析正反例：使用明显的测试向量（00..ee..ff），不是可用密钥。
    std::array<uint8_t, kKeyLen> key{};
    if (!parseKeyHex("00112233445566778899aabbccddeeff", key))
        throw CardError(3, "E_VERIFY", "selftest: valid test key rejected");
    if (parseKeyHex("zz", key) ||
        parseKeyHex("00112233445566778899aabbccddeeff0", key))
        throw CardError(3, "E_VERIFY", "selftest: malformed key accepted");
    // 2) 合成 PE 解析与布局：2 节、可加密节为 .text 1 个、OEP=0x1000、.pack VA=0x3000。
    PeImage pe = parsePe(makeSyntheticPe());
    if (pe.sections.size() != 2 || pe.packVa != 0x3000 || pe.oepRva != 0x1000)
        throw CardError(3, "E_VERIFY", "selftest: synthetic PE layout mismatch");
    uint32_t encryptable = 0;
    for (const auto& s : pe.sections) {
        if (s.encrypted) ++encryptable;
    }
    if (encryptable != 1)
        throw CardError(3, "E_VERIFY", "selftest: encryptable section count mismatch");
    // 3) 导入定位：INT[0] 指向 VirtualProtect，返回的 IAT 槽 RVA 应为 FirstThunk=0x2060。
    uint32_t iat = findVirtualProtectIat(pe);
    if (iat != 0x2060)
        throw CardError(3, "E_VERIFY", "selftest: VirtualProtect IAT RVA mismatch");
    // 4) 存根编码：首个字节为 pushfq(0x9C)，随后是 push rax(0x50)/rcx(0x51)，
    //    末尾为失败分支 jmp $（EB FE），lea 的 disp32 偏移必须位于代码内。
    size_t leaPos = 0;
    std::vector<uint8_t> stub = buildStub(leaPos);
    if (stub.size() < 100 || stub[0] != 0x9C || stub[1] != 0x50 || stub[2] != 0x51 ||
        stub[stub.size() - 2] != 0xEB || stub.back() != 0xFE ||
        leaPos + 4 > stub.size())
        throw CardError(3, "E_VERIFY", "selftest: stub encoding check failed");
    // 5) XOR 往返：对 512 字节确定性测试序列加密再解密，必须恢复原文且中间确实改变。
    std::vector<uint8_t> buf(512);
    for (size_t i = 0; i < buf.size(); ++i)
        buf[i] = static_cast<uint8_t>((i * 7 + 3) & 0xFF);
    std::vector<uint8_t> original = buf;
    xorRange(buf, 0, static_cast<uint32_t>(buf.size()), key);
    bool changed = (buf != original);
    xorRange(buf, 0, static_cast<uint32_t>(buf.size()), key);
    if (!changed || buf != original)
        throw CardError(3, "E_VERIFY", "selftest: XOR roundtrip failed");
    // 6) 5 个负例：TLS 目录、重定位目录、OEP 越界、节数量 96、导入目录缺失。
    int neg = 0;
    const size_t optOff = 0x98;              // 合成样本 OptionalHeader 偏移 = 0x80+24
    const size_t ddOff = optOff + 112;       // DataDirectory[0] 偏移
    auto tls = makeSyntheticPe();
    write32(tls, ddOff + 9 * 8, 0x1000);     // TLS 目录非零
    expectVerify("tls", std::move(tls), neg);
    auto rel = makeSyntheticPe();
    write32(rel, ddOff + 5 * 8, 0x1000);     // 重定位目录非零
    expectVerify("reloc", std::move(rel), neg);
    auto oep = makeSyntheticPe();
    write32(oep, optOff + 16, 0x5000);       // OEP 落在所有原始节之外
    expectVerify("oep-outside", std::move(oep), neg);
    auto cnt = makeSyntheticPe();
    cnt[0x86] = 0x60;                        // NumberOfSections=96（0x80+6 处 WORD）
    cnt[0x87] = 0x00;
    expectVerify("section-limit", std::move(cnt), neg);
    auto imp = makeSyntheticPe();
    write32(imp, ddOff + 1 * 8, 0);          // 清空导入目录 RVA/Size
    write32(imp, ddOff + 1 * 8 + 4, 0);
    expectVerify("import-missing", std::move(imp), neg);
    if (neg != 5) throw CardError(3, "E_VERIFY", "selftest: negative case count mismatch");
    // 输出自检摘要；这些数字由代码路径与确定性输入计算，不是单机实测记录。
    std::printf("pe pack skeleton check: pack_va=0x%x oep=0x%x iat_rva=0x%x\n",
                pe.packVa, pe.oepRva, iat);
    std::printf("stub: bytes=%zu lea_disp_offset=%zu\n", stub.size(), leaPos);
    std::printf("xor roundtrip ok: bytes=%zu\n", buf.size());
    std::printf("negative cases passed: %d\n", neg);
    emitLog(kLogInfo, "selfcheck.ok", 0,
            "offline packer self-check passed (no file writes, no execution)");
    std::printf("self-check ok\n");
}
// printUsage：打印程序用途、选项、占位符注入方式与隔离边界；不读配置、不写文件。
void printUsage() {
    std::printf("PE加壳器骨架 (R-C2X-182) - self-made PE32+ lab packer skeleton\n");
    std::printf("usage: PE加壳器骨架.exe [--selftest] [options]\n");
    std::printf("  --selftest             run offline in-memory self-check and exit\n");
    std::printf("  --help                 show this help and exit 0\n");
    std::printf("  --config <path>        JSON config path (default ./cskf.json)\n");
    std::printf("  --log-level <level>    DEBUG/INFO/WARN/ERROR (default INFO)\n");
    std::printf("  --input-pe <path>      self-made PE32+ input (default ./samples/hello.exe)\n");
    std::printf("  --output-pe <path>     packed PE output (default ./out/hello.packed.exe)\n");
    std::printf("  --oep-rva <0x...>      optional expected entry RVA; empty means auto\n");
    std::printf("  env CSKF_PACK_KEY      32 hex chars pack key (never pass on command line)\n");
    std::printf("  scope: isolated lab and self-made hello.exe only; no network, no persistence\n");
}
// run：主流程分流；--help 直接返回 0，--selftest 不读配置/样本，普通打包走配置与 packOnce。
int run(int argc, char** argv) {
    CliOptions o = parseArgs(argc, argv);
    if (o.help) {
        printUsage();
        return 0;
    }
    // --selftest 不读取配置文件和样本、不要求 <PACK_KEY>；只解析日志级别并运行内存自检。
    if (o.selftest) {
        std::string lvl = o.hasLogLevel ? o.logLevel : envNonEmpty("CSKF_LOG_LEVEL");
        if (lvl.empty()) lvl = CSKF_LOG_LEVEL_DEFAULT;
        int lr = levelRank(lvl);
        if (lr < 0) throw CardError(1, "E_ARG", "invalid log_level: " + lvl);
        g_logLevel = lr;
        runSelftest();
        return 0;
    }
    // 普通打包：先合并校验配置，再执行一次 packOnce 并记录 pack.ok。
    PackConfig cfg = loadConfig(o);
    PackResult r = packOnce(cfg);
    emitLog(kLogInfo, "pack.ok", 0,
            "pack finished: encrypted_sections=" + std::to_string(r.encryptedSections) +
            " entry_rva=" + hex32(r.packVa) + " oep_rva=" + hex32(r.oepRva) +
            " out_bytes=" + std::to_string(r.outBytes));
    return 0;
}
}  // namespace

// main：程序入口；捕获 CardError 输出 D02 fatal JSONL 并返回其退出码 0–4，
// 标准异常与未知异常归 E_INTERNAL(2) 兜底；stderr 只写 JSON Lines，便于 jq 校验。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误：err 为 "E_XXX: 简短原因"，不写密钥、载荷与绝对路径。
        std::string err = std::string(e.shortCode) + ": " + e.detail;
        emitLog(kLogError, "fatal", e.code, "aborted", err.c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)，只记异常类型化后的简短文本。
        std::string err = std::string("E_INTERNAL: ") + e.what();
        emitLog(kLogError, "fatal", 2, "aborted: unexpected exception", err.c_str());
        return 2;
    } catch (...) {
        // 未知异常不泄漏内容，按 E_INTERNAL(2) 兜底返回。
        emitLog(kLogError, "fatal", 2, "aborted: unknown exception",
                "E_INTERNAL: unknown");
        return 2;
    }
}
```

条件：见卡头前提；`--selftest` 只在内存中构造合成 PE 并校验，断言失败抛 `E_VERIFY`、入口捕获后返回 3；`--help` 只打印用法并返回 0；普通打包失败由 `main` 统一写 `fatal` JSONL 并返回 1–4。
检测/噪声：`--selftest` 与 `--help` 不读写文件、不联网、不创建进程；普通打包写出 `<OUTPUT_PE>` 触发 Sysmon 11（若启用），程序自身启动触发 Sysmon 1；`fatal` 日志只含短码与简短原因，不含密钥与样本字节。

## 预期行为与失败分支

正常链路（自备样本，示例值仅示意）：`loadConfig` 合并配置并校验 `<INPUT_PE>`、`<OUTPUT_PE>`、`<OEP_RVA>`、`<PACK_KEY>`；`parsePe` 校验 x64 PE32+、无重定位/TLS、节数量 ≤95、节头有空间、导入目录存在、OEP 在原始节内且不落入新节；`findVirtualProtectIat` 找到 `VirtualProtect` 的 IAT 槽 RVA；`packOnce` 生成 235 字节 x64 存根（含 16 次压栈、逐节两次 `VirtualProtect`、XOR 解密循环、`(rsp-136)` 目标 `push`+`ret` 跳转），按 16 字节对齐放置 48 字节元数据头与每加密节 8 字节条目，在输出副本中 XOR 加密除导入节外的原节原始数据，把 `.pack` 原始数据放到原文件尾部 `FileAlignment` 对齐处，写入新节头（`Characteristics = 0x60000000`）并更新 `NumberOfSections`、`AddressOfEntryPoint`、`SizeOfImage`，16 个数据目录项保持原值，最终写出 `<OUTPUT_PE>` 并记 `pack.write`/`pack.ok`。运行输出时，加载器把 `.pack` 映射为可执行只读页并从 `.pack` 首进入存根；存根对每个加密节先从 RX/R 等保护改为 `PAGE_READWRITE`、解密后再改为 `PAGE_EXECUTE_READ`，恢复寄存器后跳到原始 OEP，样本按原有逻辑输出 `hello` 文本。

`--selftest` 期望 `stdout`（数值来自确定性合成 PE 与代码路径静态推导；写卡时未编译运行，实际以本地构建结果为准）：

```text
pe pack skeleton check: pack_va=0x3000 oep=0x1000 iat_rva=0x2060
stub: bytes=235 lea_disp_offset=31
xor roundtrip ok: bytes=512
negative cases passed: 5
self-check ok
```

| 情况 | 预期行为与失败结果 | 退出码 / 短码 |
| --- | --- | --- |
| `--help` | 打印用法与占位符注入说明，不读配置/样本 | 0 / `E_OK` |
| `--selftest` | 密钥、合成 PE 解析、IAT 定位、存根编码、XOR 往返与 5 个负例全部通过，`stdout` 末行 `self-check ok` | 0 / `E_OK` |
| 自编 hello.exe 正常打包 | 生成 `.pack`（EXECUTE\|READ）、加密除导入节外的原节、更新入口点/`SizeOfImage`/节数、保留数据目录并写出输出 | 0 / `E_OK`（`pe.headers`…`pack.ok`） |
| 原样本含重定位目录或 TLS 目录 | `parsePe` 在写出前拒绝，不生成输出文件；避免加载器重定位加密数据或 TLS 回调先于存根执行被破坏 | 3 / `E_VERIFY` |
| `NumberOfSections` 原值 ≥96，或新节头超出 `SizeOfHeaders`/覆盖第一节原始数据 | `parsePe` 拒绝，避免节表越界或破坏样本头/原始数据 | 3 / `E_VERIFY` |
| OEP 为 0、不在任何原始节范围内，或（防御性）落入 `.pack` | 生成侧拒绝；若被错误构造为自指入口，存根恢复后跳回自身会死循环 | 3 / `E_VERIFY`；运行时表现为持续占 CPU |
| 样本缺少导入目录、导入描述符损坏或不导入 `VirtualProtect` | `parsePe`/`findVirtualProtectIat` 拒绝，不生成必然崩溃的输出 | 3 / `E_VERIFY` |
| 所有有原始数据的原节都承载导入目录（无可加密节） | `parsePe` 拒绝 | 3 / `E_VERIFY` |
| 显式指定的 `<OEP_RVA>` 与样本 `AddressOfEntryPoint` 不一致 | `packOnce` 拒绝，防止打错样本或入口；格式非法在配置层拒绝 | 3 / `E_VERIFY`（不一致）；1 / `E_ARG`（格式） |
| `<PACK_KEY>` 缺失或不是 32 位十六进制；路径为空/含 `..`/超 260；输入输出同路径；`--log-level` 非枚举 | 配置层拒绝，不读取样本、不写输出 | 1 / `E_ARG` |
| `<CONFIG_FILE>` 显式指定但不存在 | 配置层拒绝；默认 `./cskf.json` 不存在则跳过 JSON 层并记 `config.default_missing` | 1 / `E_ARG`（显式） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB | 解析层拒绝；已知字段值非字符串 | 3 / `E_JSON`；3 / `E_VERIFY`（类型） |
| 输入样本不存在 | `readWholeFile` 报 `E_NOT_FOUND`；输出父目录不存在报 `E_ARG`；读取/写入权限被拒报 `E_PERM` | 1 / `E_NOT_FOUND`/`E_ARG`；4 / `E_PERM` |
| 运行时存根 `VirtualProtect` 返回 0（如 CFG/ACG 或保护策略阻止） | 存根 `jz` 跳到末尾 `jmp $`（`EB FE`）自旋，不继续解密与跳转；需在隔离靶场手动结束进程（本卡未实测） | 非程序退出码；按运行时行为记录 |
| 运行时加载器无法映射（输出损坏或约束被绕过） | 进程创建后快速失败，不进入存根；属于生成侧应拦截的场景 | 由加载器错误决定 |

## 对应检测观测

以下观测点来自 PE/COFF 规范、`VirtualProtect` 文档与库内检测资料；本卡**未编译、未打包样本、未运行输出 PE、未采集事件**，文件熵值、规则名与阈值需在隔离靶场取基线后回填。事件字段名以目标 Windows 版本 manifest 为准。

- **文件静态结构与入口点异常**。输出 PE 比输入增加一个节：节名 `.pack`（8 字节固定名），`Characteristics` 含 `IMAGE_SCN_MEM_EXECUTE`（0x20000000）与 `IMAGE_SCN_MEM_READ`（0x40000000），`SizeOfRawData` 为 `FileAlignment` 倍数，`VirtualAddress` 位于最后一节且等于更新后的 `AddressOfEntryPoint`；`NumberOfSections` 加 1；`SizeOfImage` 扩展到新节末尾；重定位与 TLS 数据目录为空（0），导入目录仍在原节（通常 `.rdata`，保持明文）。当前骨架的 `.pack` 原始数据由 235 字节存根 + 5 字节 NOP 对齐 + 48 字节元数据头 + 每加密节 8 字节条目构成，体积小、代码密度低，节熵通常明显低于随机载荷；**更稳定的高熵信号**来自被 XOR 加密的原 `.text`/`.data` 等节（原明文被替代为伪随机字节，字符串与指令统计消失）。若变体改用 AES-CTR，则 `.pack` 仍可保持小体积，熵判据同样应以被加密原节与节属性/入口点组合为准。解析器可用 `pefile`/YARA/自写解析器核对节表、入口点与数据目录；库内可参考 [分块解密加载.md](分块解密加载.md) 与 [UUID与地址编码加载.md](UUID与地址编码加载.md) 中的 PE 字段处理方式。
- **导入表与节数/尾部附加线索**。`Import Directory` 仍指向未加密节，故导入表本身可正常解析，`VirtualProtect` 出现在导入名中；`OriginalFirstThunk`/`FirstThunk` 槽 RVA 被写入 `.pack` 元数据（偏移 20）。`.pack` 尾部可见元数据魔数 `PACK`（小端 `50 41 43 4B`）、节数、原始 OEP RVA、IAT 槽 RVA 与 16 字节密钥，条目数组是成对的 `(rva, size)`；这些字节特征适合做 YARA 文件规则（写卡时回填），误报面主要是其他自研教学加壳器或嵌有 `PACK` 字样的二进制。节数量异常、节名非标准、入口点位于最后一节且该节属性仅 EXECUTE|READ 的组合，比单一字符串匹配更有区分度。
- **运行时页保护翻转**。存根对每个加密节连续调用两次 `VirtualProtect`：先 `PAGE_READWRITE`（0x04）解密写入，再 `PAGE_EXECUTE_READ`（0x20）恢复；目标地址是映像内原始节 VA（`imageBase + 节 RVA`），长度等于该节 `SizeOfRawData`，不是 `VirtualAlloc` 新建的 `MEM_PRIVATE` 区。Windows 下 Sysmon 没有通用「页保护修改」事件，需依赖 EDR 用户态 API 遥测（`VirtualProtect` 调用参数与调用栈位于 `.pack` 非典型代码区）、ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtProtectVirtualMemory`（字段含 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与调用栈，需 Anti-Malware PPL 权限，随 build 变化）或周期性 `VirtualQuery`/内存扫描采样观察「RX/R → RW → RX」翻转。解密完成后原节恢复可执行代码，`.pack` 仅剩存根与元数据，属于入口附近短暂窗口；内存扫描应与时间戳对齐，避免只看单次快照误判。
- **Sysmon 与主机事件**。`PE加壳器骨架.exe` 运行时在启用 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md) 的主机上产生 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（若开命令行审计）；写出 `<OUTPUT_PE>` 产生 Sysmon 11（`FileCreate`：`TargetFilename`、写入进程为 `PE加壳器骨架.exe`）。生成器本身不发起网络连接、不创建远程线程，不产生 Sysmon 8（`CreateRemoteThread`）或 10（`ProcessAccess`）。若在隔离靶场实际运行输出 PE，则出现第二次 Sysmon 1，`Image` 指向 `<OUTPUT_PE>`，父进程为启动壳；其加载的 DLL 与普通 hello.exe 相同，Sysmon 7（`ImageLoad`）不新增模块；页保护翻转不进入 Sysmon 默认事件。误报面：正常软件的自修改代码、JIT、热补丁、Runtime Packed 程序也会对映像页调用 `VirtualProtect`，需结合 `.pack` 文件特征、入口点位于最后一节与生成器进程链（`PE加壳器骨架.exe` → 输出文件）关联判断。
- **ATT&CK 回填**。`T1027.002`（Software Packing，<https://attack.mitre.org/techniques/T1027/002/>）对应用户态 PE 加壳与入口点重定向；`T1027.013`（Encrypted/Encoded File，<https://attack.mitre.org/techniques/T1027/013/>）对应原节 XOR 加密写回与运行期解密。库内相关材料见 [T1027-混淆与编码载荷测试注释](../../../../检测响应/免杀与终端规避/T1027-混淆与编码载荷测试注释.md)、[AtomicRedTeam T1027.002](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1027.002/T1027.002.md)、[AtomicRedTeam-免杀与内存来源说明](../../../../参考资料/来源说明/红队与对抗/AtomicRedTeam-免杀与内存.md)；本卡未入库专属 Sigma/YARA 规则，规则名、阈值与字段落点**写卡时回填**。

## 清理与回滚

- **生成物与临时文件**：删除隔离靶场临时目录中的 `<OUTPUT_PE>`、打包前备份（如有）、临时 `cskf.json`、重定向的 `stderr` 日志（如 `verify.jsonl`）以及 `cl` 产生的 `PE加壳器骨架.exe`、`.obj`、`.pdb`、`.ilk`；核对仓库中只保留本卡 Markdown，无二进制、样本、配置或日志残留。`<OUTPUT_PE>` 以 `CREATE_ALWAYS` 打开，若目标路径原有文件会被覆盖，运行前应写入全新临时子目录或先备份原文件。
- **输入样本保护**：生成器只读 `<INPUT_PE>` 并写入输出副本，不修改输入；运行后用哈希对比（如 `Get-FileHash -Algorithm SHA256` 或 `certutil -hashfile`）确认输入样本哈希与运行前一致，并确认输出文件只存在于隔离目录。
- **环境变量与会话**：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_INPUT_PE`、`CSKF_OUTPUT_PE`、`CSKF_OEP_RVA`、`CSKF_PACK_KEY`（PowerShell 执行 `Remove-Item Env:CSKF_*`；Bash 执行 `unset` 对应变量），复验 `Get-ChildItem Env:CSKF_*` 为空；测试密钥仅用于隔离样本，如曾用于其他位置应轮换或丢弃，不写入仓库、工单或聊天记录。
- **运行输出后的回滚**：若在隔离虚拟机运行了 `<OUTPUT_PE>`，确认其 `hello` 输出后结束进程；核对内存中是否还有残留（本骨架内存中就是解密后的原节，进程退出即释放），随后回滚虚拟机快照或删除输出文件与临时目录；若原本机有同名输出文件，从备份恢复并复验哈希。不要在宿主机上运行输出样本，也不要将输出 PE 提交到版本库或分享给他人。
- **采集与复验**：若为观察临时启用了 Sysmon 配置、ETW-TI 会话或文件审计，用运行前备份恢复配置并删除自建会话与 `.etl`/`.evtx` 副本；复验 `PE加壳器骨架.exe --selftest` 退出 0 且末行 `self-check ok`，确认无 `CSKF_*` 环境变量、无输出 PE 与日志残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-182 需求行：生成侧节加密存根与失败分支、占位符、检测观测）；[代码卡 README](../README.md)；同目录同类 PE 代码卡 [分块解密加载.md](分块解密加载.md)（R-C2X-185）与 [UUID与地址编码加载.md](UUID与地址编码加载.md)（R-C2X-184）。
- 检测与 ATT&CK 材料：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[T1027-混淆与编码载荷测试注释](../../../../检测响应/免杀与终端规避/T1027-混淆与编码载荷测试注释.md)、[AtomicRedTeam T1027.002.md](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1027.002/T1027.002.md)、[AtomicRedTeam-免杀与内存来源说明](../../../../参考资料/来源说明/红队与对抗/AtomicRedTeam-免杀与内存.md)。本次按“只写目标文件”的限制，未改 README 与交接清单，R-C2X-182 的交付状态由维护者合并时处理。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| PE Format（Microsoft Learn） | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | `IMAGE_DOS_HEADER`、`IMAGE_NT_HEADERS64`、`IMAGE_SECTION_HEADER`、`IMAGE_OPTIONAL_HEADER64`、数据目录索引（Import=1、Base Relocation=5、TLS=9）、`Characteristics` 与 `SectionAlignment`/`FileAlignment` 语义 |
| `VirtualProtect` function（Microsoft Learn） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | `flNewProtect` 取值 `PAGE_READWRITE`(0x04)、`PAGE_EXECUTE_READ`(0x20)，`lpflOldProtect` 非空，页保护按页生效；Win64 调用约定前 4 个参数在 `rcx/rdx/r8/r9`，32 字节影子空间 |
| Sysmon（Microsoft Sysinternals） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | Sysmon 事件 1（ProcessCreate）、11（FileCreate）用途与字段方向 |
| MITRE ATT&CK T1027.002 | <https://attack.mitre.org/techniques/T1027/002/> | Software Packing：打包/加壳改变文件形态以规避静态分析 |
| MITRE ATT&CK T1027.013 | <https://attack.mitre.org/techniques/T1027/013/> | Encrypted/Encoded File：文件或节内容加密编码，运行时解密 |
| MSVC 与 Windows SDK 版本说明 | <https://visualstudio.microsoft.com/vs/> ；<https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> | MSVC 19.3x（VS 2022 x64 工具集）与 Windows SDK 10.0.22621 基线 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 文档、Windows SDK 头文件名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；Microsoft Docs 内容按 CC BY 4.0、MITRE ATT&CK 按 CC BY-SA 4.0 标注出处，未复制其正文与代码。示例中的 `./samples/hello.exe`、`./out/hello.packed.exe`、`00112233445566778899aabbccddeeff`（仅自检测试向量）、伪日志中的 RVA/字节数均为隔离靶场占位或虚构值，不含真实域名、公网 IP、令牌、凭据与密钥。本卡只做静态撰写与 PE/VirtualProtect 官方文档核对，**未编译、未运行、未打包样本、未采集实机事件**，证据状态为 `文档核对`。

取得日期：2026-12-23。

