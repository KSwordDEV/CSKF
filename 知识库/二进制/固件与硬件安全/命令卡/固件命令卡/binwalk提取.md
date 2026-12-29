# 固件提取与识别命令卡（R-HW-01）

- 服务：本地固件镜像识别与提取 ｜ 端口：不适用（纯本地静态处理，不联网） ｜ 动作：扫描签名、递归自动解包、熵与机器码特征分析、按正则过滤结果、原始字节匹配与自定义切片规则提取 ｜ 工具：`binwalk`、`file`、`strings`、`find` ｜ 适用系统与版本：Linux x86-64；binwalk v2.4.3（原 R-HW-01 实测，补写核对 Kali 源包 `2.4.3+dfsg1-3`；`+dfsg1` 仅排除测试固件输入不含 magic/extract.conf）；配套 unsquashfs、jefferson 等提取工具 ｜ 前提：仅处理授权获取的固件样本；在隔离工作目录写入提取产物，不执行提取出的程序；**以 root 运行 `-e`/`--dd` 解包需显式配 `--run-as`（`-0`）否则被源码拒绝（退出码 3）**；`-f` 是写日志文件不是包含过滤 ｜ 占位符：`<FIRMWARE>`、`<OUT_DIR>`、`<EXTRACTED_IMAGE>`、`<SQUASHFS>`、`<INCLUDE_REGEX>`、`<EXCLUDE_REGEX>` ｜ 证据状态：文档核对（R-KALI-244 补写；原 R-HW-01 段落保留原靶场实测）

## 识别与扫描

`file <FIRMWARE>`
条件：需要先用系统文件类型库判断外层容器格式，或在提取前后确认结构时使用。
作用：打印容器/文件类型；本机实测带自定义头的复合镜像会被识别为 `data`，不能据此判断内部没有文件系统，需要继续用签名扫描确认。
`strings -a -n 8 <FIRMWARE> | head -50`
条件：需要在整镜像或提取片段中快速查看版本串、分区名、配置键和可读路径线索时使用。
作用：从可打印字符串中提取候选线索；本机实测可看到镜像头中的版本提示和已嵌入 SquashFS 中的部分配置文本。输出可能含敏感信息，只记录路径与脱敏结论。
`binwalk <FIRMWARE>`
条件：需要按文件签名定位嵌入式 SquashFS、JFFS2、UBI、ZIP 等镜像偏移时使用。
作用：打印十进制/十六进制偏移和描述；本机实测复合镜像在头部 64 字节处识别到 SquashFS，并在其后识别到 JFFS2，说明单一 `file` 结果不足。
`file <EXTRACTED_IMAGE>`
条件：已从大镜像按偏移切出候选片段，需要二次确认片段类型时使用。
作用：辅助确认提取切片；本机实测 SquashFS 片段显示版本、压缩方式与 inode 数，JFFS2 片段显示 `Linux jffs2 filesystem data`。

## 自动提取与整理

`binwalk -e -C <OUT_DIR> <FIRMWARE>`
条件：已确认存在可提取的嵌入镜像，且工作目录允许写入时使用；仅对授权样本运行。
作用：按签名自动提取到独立输出目录；本机实测生成按偏移命名的 `.squashfs`、`.jffs2` 文件以及 `squashfs-root` 目录；JFFS2 的自动解包依赖 jefferson，失败时可能留下空目录。
`find <OUT_DIR> -maxdepth 4 -type f | sort`
条件：提取完成后需要核对实际产出的镜像切片和文件列表时使用。
作用：列出输出目录内文件，便于确认是否只得到切片而没有解出文件系统；本机实测可同时看到 SquashFS 根目录中的配置、证书和脚本以及按偏移切出的镜像。
`binwalk -e -C <OUT_DIR> <SQUASHFS>`
条件：已经从复合镜像切出独立 SquashFS，或直接拿到 SquashFS 文件，只需解包该文件系统时使用。
作用：仅提取单一 SquashFS 到指定输出目录；本机实测可得到 `squashfs-root` 目录。输出目录应预先清空或使用新目录，避免同名提取目录互相覆盖。

## 预期输出与失败分支

- `binwalk` 只识别签名，不保证切片数据完整或文件系统可挂载；必须检查提取文件的大小、hash 和文件列表，再决定是否深入分析。`file <FIRMWARE>` 返回 `data` 时不能停止分析，应查看 `binwalk` 偏移并用 `file <EXTRACTED_IMAGE>` 复核。
- binwalk v2.4.3 中直接执行 `binwalk --version` 会把 `--version` 当输入文件并报 `General Error: Cannot open file --version`；查看版本应使用 `binwalk -h`（帮助开头显示版本）。
- 自动提取依赖外部工具：SquashFS 依赖 `unsquashfs`，JFFS2 依赖 `jefferson`；本机实测 jefferson 对自建 JFFS2 报 `Unhandled exception during jefferson Invalid attribute: hdr_crc_match`，此时输出目录中的 `jffs2-root` 可能为空，应改用兼容的 jefferson/其他 JFFS2 工具或在隔离环境手动处理，不能把空目录当作没有文件。
- 对提取出的脚本、ELF 或配置只做静态检查；不要直接在主机上执行。提取目录可能包含私钥、口令和云凭据，按最小权限保存并在完成后清理。

## 对应检测观测

- binwalk、unsquashfs、jefferson 会读取固件文件并创建输出目录；文件系统审计中可见工具进程、源文件读取和大量新文件写入。若提取目录位于共享位置，可能暴露其中的凭据或密钥。
- 识别阶段不产生网络连接；若后续在沙箱中运行提取出的程序，应单独观察其网络与进程行为，并与静态提取过程区分。

## 递归、熵、过滤与自定义切片补写（R-KALI-244）

`binwalk -M -e -C <OUT_DIR> <FIRMWARE>`
条件：多层嵌套压缩包或文件系统需要自动解包并递归扫描已解出的子文件时使用（这是清单候选原样命令）；`<OUT_DIR>` 建议用全新空目录（源码 `os.path.realpath` 后不存在才 `os.makedirs`，已有目录不会替你清空），不要额外加短选项 `-1`（`--preserve-symlinks`）——它的官方说明明确标注 dangerous，会保留指向解包目录之外的符号链接。
作用：`-M`（`--matryoshka`）把递归深度参数 `matryoshka` 设为 **8**，并把全局 `config.verbose` 置为 True（自动打开详细输出），但 `-M` 选项的 kwargs 里**没有 `enabled: True`**——单独写 `-M` 不会启用 Extractor，必须搭配 `-e`（`--extract`，设置 `load_default_rules=True` 与 `enabled=True`）才真正自动解包。递归扫描时 `add_pending` 跳过符号链接和非普通文件（块/字符设备忽略并打 warning），按产物路径相对输出根目录的路径段数是否不超过 `matryoshka` 值决定是否继续递归（源码 322–325 行）；`-d N`（`--depth`）可改深度上限——源码按模块固定 `CLI` 列表顺序处理参数而非命令行出现顺序（`module.py` 936 行起循环），`-M` 排在 `-d` 前且优先级同为 0，所以 **`-d` 总覆盖 `-M` 的值而与写在前后无关**，写 `-d 0` 时 `matryoshka` 为 0（falsy）直接关闭递归。**root 防护**：`extractor.py` 152–153 行规定提取器 `enabled` 时若以 uid=0 运行且未指定 `runas_user`（`-0`/`--run-as`），直接抛 `ModuleException`（提示用 `--run-as=用户名` 运行第三方工具），`__main__.py` 捕获后 `sys.exit(3)`——所以 sudo 跑带 `-e` 命令不加 `--run-as` 会退出码 3 拒绝执行解包器。
`binwalk -A <FIRMWARE>`
条件：怀疑固件里含有未被打包成已知文件系统的裸机代码/驱动片段，需要按常见处理器指令特征库查找候选代码偏移时使用（候选原命令）。
作用：`-A`（`--opcodes`）在 binwalk 2.4.3 源码里**不是调用 capstone 反汇编**（调用 capstone 的是另一个独立模块 `disasm.py` 的 `-Y`/`--disasm`，本卡不展开）；它设置 `search_for_opcodes=True` 后让 Signature 模块改用 `magic/binarch` 指令特征文件替换普通 `magic` 系统签名（`signature.py` 75–85 行）。因此在默认逻辑下 **`-A` 只加载指令特征库、不加载普通系统 magic 表**——如果想同时看到 SquashFS/JFFS2 等常规签名，需再加 `-B`（`--signature`，源码 `explicit_signature_scan` 分支会让系统 magic 一并加载）。指令特征匹配只是字节签名相似度提示，误报远多于文件系统头签名，候选偏移仍需用反汇编工具人工确认。
`binwalk -E <FIRMWARE>`
条件：需要计算文件熵值、寻找压缩流/加密块的高熵区段或熵突降边界偏移时使用（候选原命令）；只想看文本结果、不画图时推荐另加 `-N`。
作用：`-E`（`--entropy`）启用 Entropy 主模块，源码用 `math`/`zlib` 计算熵（`numpy`、`numba` 在源码里均为 try/except 可选加速导入，缺 numpy 不会直接阻断熵计算）。默认 `do_plot=True` 尝试画熵分布图，但源码 `entropy.py` 139–151 行对 `matplotlib` 导入失败做了兜底——只打 warning `Failed to import matplotlib module, visual entropy graphing will be disabled` 并关闭画图继续跑，不因此中止。常用配套参数：`-N`（`--nplot`）不生成图，`-J`（`--save`）把熵图保存为 PNG，`-F`（`--fast`）用 zlib 做更快但较粗粒度的熵估算（`use_zlib=True`），`-H`/`-L` 分别调整熵上升/下降触发阈值（float 参数）。注意启用 `-E` 主模块后 `modules.execute()` 会返回非空已执行模块列表，`__main__.py` 中“未显式启用任何主模块才回退做默认签名扫描”的分支不会触发——**`-E` 本身不等于带默认签名扫描**，要同看文件签名可显式加 `-B`。
`binwalk -B -y <INCLUDE_REGEX> -x <EXCLUDE_REGEX> <FIRMWARE>`
条件：需要从扫描结果中只保留某些特征描述的规则、或排除误报签名类别时使用；`<INCLUDE_REGEX>` 与 `<EXCLUDE_REGEX>` 是**命令行直接传入的正则表达式字符串，不是文件路径**。本单元用于替代清单中把 `-f` 当包含文件、`-x` 当排除文件的候选错误写法。
作用：**候选里的 `-f` 是 `--log`（结果日志输出文件参数，`type=argparse.FileType`），不是包含过滤**——写 `-f` 后跟上某个文件名，binwalk 会把它作为结果日志文件打开写入（有可能覆盖原内容），不会按文件内容过滤任何规则；真正过滤**扫描规则描述**的是 `-y`/`--include` 与 `-x`/`--exclude`（`signature.py` 42–53 行）。源码 `core/magic.py` 将二者各自 `re.compile` 成 Python 正则，在**转为小写后的签名格式/标题描述文本**上做 `.search()`（`magic.py` 460–476 行），所以**正则本身请写小写**（拿大写字母去匹配已小写的文本会漏命中），并按需用引号包住特殊字符。两个参数在 argparse 中都是 `type=list` 对应 `action='append'` 列表参数，多条过滤条件靠重复写多个 `-x` 或多个 `-y` 追加，而不是逗号分隔一条参数。过滤发生在**签名规则加载阶段**（不匹配的规则不进 `self.signatures`），因此被 `-y` 筛掉的规则连扫描都不跑、在递归提取中也同样被排除（`extractor.callback` 第 250–252 行检查 `r.display` 决定是否提取，源码注释明确被 `-y`/`-x` 排除的结果 `r.display` 为 False）。若同一规则同时匹配 `-y` 与 `-x`，逻辑先确认 include 命中，再检查 exclude 命中即排除（exclude 可否决 include）。本单元显式带 `-B` 是为确保签名模块开启并加载系统 magic（`-y`/`-x` 自身 kwargs 不含 `enabled`）。
`binwalk -R '\x68\x73\x71\x73' <FIRMWARE>`
条件：已知魔数字节序列但默认签名表漏检（如改了头的固件变体）时，按指定原始字节序列搜索全部偏移位置时使用；示例中 `'\x68\x73\x71\x73'` 是 `hsqs` 四个字节（SquashFS 小端魔数）的十六进制转义写法，实际使用时替换为要搜的字节序列，并用单引号包住防止 shell 吃掉反斜杠。
作用：`-R`（`--raw`）是 `type=list`（argparse `append` 列表，可多次写 `-R` 指定多组序列）字符串参数。源码 `signature.py` 93–98 行把每个参数拼成 binwalk 内置纯 Python magic 语法行（第 0 偏移、类型 string、后接参数串和 Raw signature 描述）交给 `self.magic.parse()`：字符串值随后用 `unicode_escape` 解码（`magic.py` 173 行），所以 `\xNN` 形式的十六进制字节转义可被还原成对应字节值；由于 magic 行按空白分列解析，字节序列本身不要写未转义空格（解析器把转义空格 `\ ` 替换为 `\x20` 处理，详见 `magic.py` 68–74 行）。**同样会替换默认签名库**：源码第 83 行条件是 `not magic_files and not raw_bytes` 才加载系统默认 magic——只要给了 `raw_bytes`（或 `-A`）就不加载系统默认 magic，因此这条命令输出只出现 `Raw signature (...)` 命中而不会并列常规文件类型描述（除非加 `-B`）。又因为内部匹配走 `re.finditer`（`magic.py` 835 行注释说明重叠命中处理），自重叠字节串相邻重叠出现的位置可能只报首个。若期望后面自动按 `-e` 规则解包这些 Raw signature 命中，默认 `extract.conf` 规则匹配的是默认签名描述文本，不会匹配 `Raw signature (...)` 描述，需配下面的自定义规则或先切出片段。
`binwalk --dd='squashfs:sqfs' -z -C <OUT_DIR> <FIRMWARE>`
条件：需要自定义规则按签名描述匹配提取片段并赋指定扩展名，且**只切字节、不运行第三方解包命令**时使用；用 `'squashfs:sqfs'` 替代清单里会被静默丢弃的 `'.*'`（此处示例提取 squashfs 描述匹配的原始片段后缀命名为 sqfs，不自动解包）。
作用：`--dd`（短选项为大写 `-D`，**不是小写 `-d` 递归深度**）参数格式为 `正则:扩展名[:命令[:返回码[:是否递归]]]`，`RULE_DELIM` 是英文冒号，`_parse_rule` 用 `split(':', 4)` 最多切成 5 段（返回码段可逗号分隔多个整数，末段写 `true`/`false`）。**清单候选 `--dd='.*'` 为什么不出产物**：`'.*'` 不含冒号只有 1 个元素，`create_rule` 里紧接着取 `values[1]`（扩展名）触发 `IndexError`，但源码 406–407 行用 `except Exception: pass` 把解析异常**静默吞掉**（`match` 保持 False），规则根本不会加入提取规则列表——程序不弹参数错误也不按预期切片。另外第 1 段的正则匹配的是**签名描述文本（转小写后 `.search()`，见 `match` 761–777 行）而不是直接在固件裸字节上跑正则搜索**——正则应写小写并与 binwalk 能识别的描述对应；它只在已有扫描结果（或手工签名匹配）的描述上决定套哪条切片/解包规则，且 `-D`/`--dd` 本身带 `enabled: True` 但不带 `load_default_rules`——不加 `-e` 时只用手工规则，加 `-e` 才同时加载 `extract.conf` 默认规则。本例 `-z`（`--carve`）设 `run_extractors=False`：`extract` 代码 686–690 行在 `run_extractors` 为 False 时**跳过执行 `rule['cmd']` 外部命令**并直接视为成功，因此即使默认或手工规则带解包命令也只产出切出来的原始文件，适合安全粗切。切片文件名默认取十六进制偏移加扩展名（`_dd` 中 `"%X"` 格式加 `-C` 目录下组织），`-j`/`--size` 与 `-n`/`--count` 可限制单文件最大切片字节数和提取总数；规则第 3 段若写外部命令且不加 `-z`，会通过子进程真实执行（把不可信规则文件里的命令跑在主机上），切勿在规则里粘贴来源不明的命令段。

## 递归与自定义参数补写失败分支（R-KALI-244）

- **版本与退出码统一说明（与原卡实测一致并补源码依据）**：binwalk 2.4.3 不使用标准 argparse 顶层解析器，而是 `Modules.argv`（`module.py` 897–943 行）用 `ArgumentParser(add_help=False)` 解析所有已知选项后，把 `parse_known_args` 剩下的 `unknown` 全部当成目标输入文件（`BlockFile` 参数取 `unknown` 列表）——所以 `binwalk --version` 不在任何模块选项表里，落进 `unknown` 被当文件名去打开，才会出现原卡实测的 `General Error: Cannot open file ...` 报错（查看版本走 `binwalk -h` 帮助头部，`-h`/`--help` 主动 `sys.exit(0)`）。**退出码源码对照**（`__main__.py`）：无参数打印帮助退出码 **1**；默认签名回退不可用时退出码 **2**；抛 `ModuleException`（选项值转换失败如 `-d abc` 报 `Invalid usage: ...`、root 未指定 `--run-as` 跑提取、必需依赖模块加载失败）退出码 **3**。而**文件打不开只调 `self.error(...)` 写 stderr 后跳过该文件**（`general.py` 220–221 行与 `module.py` 504–525 行均不 `sys.exit`），`__main__.py` 的 `except IOError: pass` 也会吞掉部分 IO 异常——这些场景进程完全可能以退出码 **0** 结束。因此自动化脚本必须把 rc 与 stderr 是否出现 `Error`/`Exception`、产物目录是否有预期文件三者一起核对。
- **命令行未知选项与文件顺序混杂陷阱**：由于所有不认识的参数都会进 `unknown` 当作目标文件名（不止 `--version`，任何拼错的 `--mattryoshka` 或多余短选项值也一样），多写一个拼错的选项会立刻变成“多出一个打不开的文件”，在 stderr 打 `General Error` 却仍可能继续扫其余正确文件并退出码 0。检查命令时先用 `-h` 对照选项全称/大小写（本模块大小写敏感：`-M` 递归 vs `-m` 自定义 magic 文件，`-D`/`--dd` 手工切片规则 vs `-d` 递归深度，`-B` 常规签名 vs `-b` 关闭智能关键词，`-r` 解包后删除切片文件 vs `-R` 原始字节搜索——**写 `-r` 会把切出的临时文件在解包执行后删掉**，只想保留切片排查不要加 `-r`）。
- **外部解包器与沙箱边界**：`-e` 自动解包会调用 `extract.conf` 中配置的第三方程序（`unsquashfs`、`jefferson`、`7z`、`tar` 等，系统未装对应工具或版本不兼容时返回 `ExtractNotAvail` 并留下只有原始切片的目录），所有外部命令都运行在解析出的不可信固件数据之上。推荐隔离 VM 中以**非 root 普通用户**运行；必须 root 启动时才配 `-0`/`--run-as` 指定专用低权限用户让子进程降权执行（非 root 身份给 `-0` 指定其他用户会在源码 165–166 行报权限不足 `ModuleException`）。严禁加 `-1` 保留外部符号链接或加 `-r` 顺手清理后才发现提取结果异常；解压出来的 ELF/脚本/配置只读检查，绝不直接执行。
- **过滤参数优先级与大小写细节**：`Modules.argv` 里多选项写同一 kwarg 时按各 `Option` 的 `priority`（默认均为 0）和 `module.CLI` 固定列表顺序决定最后生效值——`-M` 与 `-d` 同写时无论 argv 谁先谁后都是 `-d` 生效；同样依赖模块默认 `enabled` 由第一个非 False 的 `kwargs` 赋值规则触发。`-y`/`-x` 是规则描述级正则过滤（小写文本匹配），`-a`/`--finclude` 与 `-p`/`--fexclude` 是输入文件名正则过滤（`general.py` 178–181 行对 `fp.name` 做 `.search()`，多用于 `-M` 递归时只挑特定扩展名子文件扫描），`-f`/`--log` 是输出日志文件路径（配 `-c`/`--csv` 可写 CSV 日志）——任务过滤需求先分清作用于“结果规则”“输入文件名”还是“日志落盘”，再选对应短选项，不要跨组混写。

## 来源与许可

- 项目自行补写，MIT 许可；命令与输出依据 binwalk v2.4.3、GNU fileutils、binutils strings 在隔离合成固件样本上的实测整理。
- binwalk、unsquashfs、jefferson 按各自上游/发行版许可使用（以实际 LICENSE 为准）；样本仅限授权获取或自建。
- R-KALI-244 补写来源（取得 2026-12-30，静态核对未解包固件）：Kali 源包 `binwalk` `2.4.3+dfsg1-3`（<https://http.kali.org/kali/pool/main/b/binwalk/>，`binwalk_2.4.3+dfsg1.orig.tar.xz` SHA-256 `13dce1ca1d8bb2873b29b2e01ca51cb5bd59e0a5ddcc52da57d3753adfed3942` 与 `binwalk_2.4.3+dfsg1-3.debian.tar.xz` SHA-256 `17a9f758b7944995a0ccd1a6382c16880bceb61c2a60a6ed6809c35b9baf5fff` 均重算与 `.dsc` 一致）中 `src/binwalk/__main__.py`（默认签名回退、`ModuleException` 退出码 3、`IOError`/Ctrl+C 捕获）、`src/binwalk/core/module.py`（`Option`/`convert`、固定 CLI 顺序与优先级、argparse `parse_known_args` 把 `unknown` 交目标文件、`error` 只写 stderr 不退出）、`src/binwalk/modules/general.py`（`-f` 为 `argparse.FileType` `--log`、`-a`/`-p` 文件名正则过滤、`sys.exit(0)` 帮助、打不开文件跳过）、`signature.py`（`-B`/`-R`/`-A`、`-y`/`-x` 列表参数、`binarch`/系统 magic 切换）、`entropy.py`（`-E`/`-N`/`-F`/`-J` 参数与 matplotlib 缺失回退）、`extractor.py`（`-e`/`-M`/`-d`/`-C`/`-0`/`-1`/`-r`/`-z`/`-D` 参数、root `ModuleException` 拒绝执行、`add_rule`/`create_rule` 静默吞 IndexError、`match` 小写描述正则匹配、`extract` 的 `run_extractors` 分支与深度段数判断）、`core/magic.py`（纯 Python magic、`unicode_escape` 解码、`re.compile` 过滤正则对小写文本匹配、`re.finditer`）、`config/extract.conf` 与 `magic/` 目录随包保留；`debian/copyright`（`Files-Excluded` 仅测试固件，主体 Expat/MIT 许可，上游 <https://github.com/OSPG/binwalk>，部分 magic 文件例外见 copyright）与 `debian/patches/prevent-path-traversal-in-wince.patch`（仅修 wince 插件路径穿越，不影响上述通用参数）。补写文字 MIT。
