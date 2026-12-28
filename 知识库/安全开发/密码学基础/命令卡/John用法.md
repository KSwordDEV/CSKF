# John the Ripper 用法（R-CRY-15，含 R-KALI-070 补写）

- 服务：离线口令破解（John the Ripper） ｜ 端口：— ｜ 动作：自动识别或指定格式、字典与规则破解、增量/单模式、恢复会话与独立 pot 结果查看 ｜ 工具：`john`、`unshadow` ｜ 适用系统与版本：John the Ripper jumbo 1.9.x（Linux/macOS/Windows；规则/增量选项按 jumbo 文档与 `john.conf` 核对） ｜ 前提：只对自有或授权哈希运行；纯 CPU 环境可跑通；`--single` 需要用户名/GECOS 字段，增量与规则名称需存在于所用 `john.conf` ｜ 占位符：`<HASHFILE>`、`<WORDLIST>`、`<POT>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-070 补写）

## 自动识别与字典破解

`john --wordlist=<WORDLIST> <HASHFILE>`
条件：未指定格式、希望 john 自动识别常见哈希格式时使用。
作用：`--wordlist` 指定字典，`<HASHFILE>` 为待破解哈希文件；识别成功后加载哈希并跑字典。
`john --show <HASHFILE>`
条件：破解结束后查看已恢复的口令。
作用：`--show` 列出已破解条目与口令，未破解的不显示。

## 指定格式

`john --format=NT --wordlist=<WORDLIST> nt.hash`
条件：明确知道哈希类型为 NTLM（NT 哈希）时使用；输入须是 32 位十六进制的 `md4(utf-16le(口令))`。
作用：`--format=NT` 强制指定格式，避免自动识别偏差；`--wordlist` 指定字典。
`john --list=formats`
条件：不确定本机 john 支持哪些格式时查询。
作用：`--list=formats` 列出编译支持的哈希格式名称（常见有 NT、Raw-SHA256、ZIP、7z、PDF、Office、Argon2 等）。

## 规则、增量、单模式与恢复（R-KALI-070 补写）

以下命令按 John jumbo `doc/OPTIONS`、`doc/EXAMPLES` 与 `run/john.conf` 核对，未在本机重新执行（文档核对）；只对自有或授权哈希运行，失败分支中的模式与段名以本机 `john.conf`/`john --list=formats` 为准。

`john --wordlist=<WORDLIST> --rules=Jumbo <HASHFILE>`
条件：字典直跑未命中、需要更强的词形变化规则时使用；先确认本机 `john.conf` 存在 `[List.Rules:Jumbo]` 段，`--rules` 不带名字时只使用默认 `Wordlist` 规则段。
作用：`--rules=Jumbo` 使用命名规则段 `Jumbo` 对字典词逐条变形，候选数量与耗时明显高于普通字典；`--wordlist` 提供基础词表，`<HASHFILE>` 为待破解哈希；`--rules=Jumbo` 是更宽规则集，是否包含全部规则以 `john.conf` 中段定义为准。
`john --incremental=ASCII <HASHFILE>`
条件：需要用增量字符集暴力模式时使用；先确认 `john.conf` 中存在 `[Incremental:ASCII]` 等实际模式段（jumbo 常见还有 `Digits`、`Lower`、`Alnum`、`Alnumspace` 等）；增量模式通常没有自然结束，需用 `--max-length=N`、`--max-run-time=N` 或限定字符集控制范围。
作用：`--incremental=MODE` 选择 `[Incremental:MODE]` 段的字符集与长度参数；不写 MODE 时 jumbo 对多数哈希使用 `ASCII`（LM 使用 `LM_ASCII`）；候选 `--incremental=All` 在缺少 `[Incremental:All]` 段的当前配置中会报 `No charset defined for mode: all`，应改为本机存在的模式名（如 `ASCII`、`Digits`）或核对 `john.conf`。
`john --single <HASHFILE>`
条件：哈希文件带用户名与其他账户字段（如 `unshadow /etc/passwd /etc/shadow > <HASHFILE>` 的输出）时使用；对没有用户名的裸哈希，single 模式可用的猜测很少。
作用：`--single` 进入 single crack 模式，按 `[List.Rules:Single]` 从登录名、GECOS 等字段派生候选；`--single=Single_2` 可改用其他规则段；`unshadow` 先合并 passwd/shadow 提供账户字段；未指定模式时 john 默认按 single → wordlist+rules → incremental 的顺序尝试。
`john --restore`
条件：上一次破解被 `q`/Ctrl-C 中断或崩溃后需要继续时使用；默认读取 `$JOHN/john.rec`，命名会话则以 `--session=名称` 启动、用 `--restore=名称` 恢复。
作用：`--restore` 读取 `.rec` 状态并从保存位置继续；`--restore=NAME` 恢复命名会话；`--status=NAME` 查看运行/中断会话进度；恢复前确认没有同名会话在运行，不要手工编辑或删除仍需要的 `.rec` 文件。
`john --pot=<POT> --show <HASHFILE>`
条件：需要使用独立 pot 文件查询已破解结果或隔离不同任务时使用；`<POT>` 所在目录须可写/可读。
作用：`--pot=NAME` 覆盖默认 pot 文件（默认 `john.pot`），既可用于破解写入也可用于 `--show` 读取；`--show` 读取 pot 并列出已恢复口令，`--show=left` 列出未破解哈希；若破解时用了自定义 pot，查询时仍须带同一个 `--pot=<POT>`，否则默认 pot 可能显示不到结果。

## 与 hashcat 的取舍

- `john` 默认纯 CPU，无 GPU、无 OpenCL 的环境能直接跑；`hashcat` 需要 OpenCL/CUDA 后端（见 [hashcat运行管理.md](hashcat运行管理.md)）。
- `john` 的 jumbo 版自带 `*2john` 系列工具（压缩包、PDF、Office 提取），输出可直接喂给 john。
- `hashcat` 的规则/掩码表达与 GPU 速度占优；CPU 场景 john 更省事。

## 预期输出与失败分支

- 命中后 `--show` 输出 `标识:口令` 形式的已破解条目，破解阶段收尾统计可见 `... password hash cracked, ... left`。
- `No password hashes loaded`：哈希格式不对或哈希值与 `--format` 不匹配。对 ZIP 哈希用 `--format=ZIP` 会报此错，去掉 `--format` 让 john 自行识别即可。
- `0 password hashes cracked, 1 left`：字典没有命中或哈希值算错（例如 NT 哈希位数不对、未按 `md4(utf-16le)` 生成）；检查字典规模、规则集与 `--format`。
- `No charset defined for mode: all`：`--incremental=All` 等模式在当前 `john.conf` 没有对应 `[Incremental:...]` 段；改用本机存在的 `ASCII`、`Digits`、`Lower`、`Alnum` 等模式，或先查看配置中的 `[Incremental:...]` 段名（jumbo 默认模式通常为 `ASCII`）。
- `--rules=Jumbo` 报规则段不存在或没有候选：核对 `john.conf` 的 `[List.Rules:Jumbo]`、`[List.Rules:Wordlist]`、`[List.Rules:Single]` 等段名；不带名字的 `--rules` 只启用默认 `Wordlist` 段，不等同于全部规则。
- `--single` 对裸哈希几乎没有命中：single 模式依赖用户名/GECOS 等字段；先用 `unshadow` 合并出带账户字段的哈希文件；`--restore` 找不到会话则确认是否中断保存过 `john.rec` 或使用了正确的 `--session`/`--restore=名称`。
- `--pot=<POT> --show <HASHFILE>` 无输出：确认 `<POT>` 路径存在且可读、破解与 `--show` 使用同一个 `--pot`；`--show` 只读取结果不会重新破解，路径写错会新建空 pot 或看不到结果。
- `Warning: Only N candidates buffered, minimum 48 needed for performance.`：字典过小，只是性能提示，不影响正确性。
- `--incremental` 长时间高 CPU 运行：默认没有自然结束，按授权窗口设置 `--max-run-time`/`--max-length` 或小的字符集，并按 [对应检测观测] 记录资源占用。

## 对应检测观测

- 离线破解无目标侧日志；关联观测是拿哈希的步骤（导出 `NTDS.dit`、读取 SAM/LSA、复制 `/etc/shadow`）。
- 规则/增量模式会显著提高 CPU 占用与运行时间；默认 `~/.john/john.pot`、`john.rec` 或自定义 `<POT>` 会保存已恢复口令与进度，属于敏感产物，按证据保护并在清理时一并处理。

## 来源与许可

- 命令依据 John the Ripper jumbo 既有实测；参数以 `john --help`、`john --list=formats` 与 jumbo 文档为准；John 采用 GPLv2 及 jumbo 项目附加条款，项目补写部分按 MIT。
- 来源：John the Ripper jumbo `doc/OPTIONS`，<https://raw.githubusercontent.com/openwall/john/bleeding-jumbo/doc/OPTIONS>；`doc/EXAMPLES`，<https://raw.githubusercontent.com/openwall/john/bleeding-jumbo/doc/EXAMPLES>；`run/john.conf` 配置段（`List.Rules`/`Incremental`），<https://raw.githubusercontent.com/openwall/john/bleeding-jumbo/run/john.conf>；Openwall John 文档，<https://openwall.com/john/doc/OPTIONS.shtml>；取得 2026-12-28；R-KALI-070 补写命令为文档核对，仅核对参数与行为，未复制源码；许可按上游 John/jumbo。
