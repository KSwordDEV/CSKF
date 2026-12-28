# hashcat 设备与状态（R-CRY-14，含 R-KALI-069 补写）

- 服务：离线哈希破解（hashcat 运行管理） ｜ 端口：— ｜ 动作：查看设备与后端、指定设备与工作负载、命名会话与 JSON 状态、输出格式、恢复文件路径与进度/结果查看 ｜ 工具：`hashcat` ｜ 适用系统与版本：hashcat 7.x（Linux/Windows/macOS；7.x 帮助与 8.x 恢复行为边界已核对） ｜ 前提：只对自有或授权哈希运行；后端取决于本机 OpenCL/CUDA 驱动；会话恢复文件与输出文件路径须可读写 ｜ 占位符：`<HASHFILE>`、`<WORDLIST>`、`<NAME>`、`<OUTFILE>`、`<RESTORE_FILE>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-069 补写）

## 查看可用设备与后端

`hashcat -I`
条件：开始破解前确认本机可用的 OpenCL/CUDA 平台与设备时使用。
作用：`-I` 打印设备信息（平台、型号、内存、温度上限等）；无后端时给出平台缺失报错。
`hashcat -b`
条件：设备可用时评估各算法在本机的基准速度；无后端时该命令无法完成。
作用：`-b`（`--benchmark`）跑内置基准测试，列出模式与速度。
`apt-get install -y pocl-opencl-icd`
条件：Debian/Kali 或 WSL 环境缺 OpenCL 后端时可安装 CPU 版 OpenCL 运行时（pocl）作为后备；该安装步骤为文档核对，装完后重新执行 `hashcat -I` 确认设备出现。
作用：`apt-get install -y` 非交互安装 pocl，为 hashcat 提供 CPU 侧的 OpenCL 平台。

## 指定设备与工作模式

`hashcat -d 1 -w 2 -a 0 -m 0 <HASHFILE> <WORDLIST>`
条件：有多张设备或需要控制资源占用时使用。
作用：`-d 1` 指定设备编号，`-w 2` 指定工作负载档位（1 低、2 默认、3 高、4 极限，越高越占资源），`-a 0`/`-m 0` 为字典攻击与模式。
`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --status --status-timer 10`
条件：长任务需要定时输出进度时使用。
作用：`--status` 启用状态行，`--status-timer 10` 每 10 秒刷新一次。

## 命名会话、JSON 状态与输出/恢复（R-KALI-069 补写）

以下命令按 hashcat 帮助/文档与 Debian `hashcat(1)` 核对，未在本机重新执行（文档核对）；只对自有或授权哈希运行，会话恢复文件与输出文件按敏感材料管理。

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --session <NAME> -w 3 --status --status-json --status-timer 10 --outfile-format=1,3 -o <OUTFILE>`
条件：需要为长任务指定独立会话名、定时 JSON 状态输出并把命中结果写入 outfile 时使用；`-w 3` 属高工作负载，散热/温度不稳时改回 `-w 2`；`--status-json` 不能与 `--machine-readable` 同时使用。
作用：`--session <NAME>` 为此轮破解命名（默认会话名 `hashcat`），便于后续 `--restore` 与状态查看；`-w 3` 为工作负载档位；`--status` 启用状态更新，`--status-json` 将状态输出改为 JSON（含会话、目标、进度、速度、已恢复/剩余等字段），`--status-timer 10` 设置刷新间隔；`--outfile-format=1,3` 设置写入 outfile 的字段（`1`=hash[:salt]、`2`=plain、`3`=hex_plain、`4`=crack_pos），配合 `-o <OUTFILE>` 将已恢复条目写入 `<OUTFILE>`；不使用 `-o` 时不要依赖 outfile 文件。
`hashcat --session <NAME> --restore --restore-file-path <RESTORE_FILE>`
条件：中断/停止后需要用指定路径的恢复文件继续任务时使用；hashcat 7.x 的 `--restore` 直接继续运行，8.x 起先打印保存的恢复命令并停止，需按输出使用 `--restore-position`/`--restore-file-path` 执行；先以 `hashcat --version` 核对版本。
作用：`--session <NAME>` 指定会话名，`--restore` 触发恢复，`--restore-file-path <RESTORE_FILE>` 指向具体 `.restore` 文件而不是默认路径；恢复会话时只允许配合少量恢复选项（`--restore`、`--session`、`--restore-file-path`），不要混入新破解参数；不要把来源不可信的 `.restore` 当作可信输入直接执行（8.x 对恢复文件命令注入做了处理，旧版本仍需注意）。

## 恢复与保存

`hashcat --session audit --restore`
条件：恢复此前中断的会话时使用；恢复前确认旧会话未在运行。
作用：`--session` 指定会话名，`--restore` 从该会话恢复（7.x 直接恢复，8.x 先提示恢复命令）。
`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --runtime 300`
条件：需要限制本次运行时间时使用。
作用：`--runtime 300` 运行 300 秒后停止，可后续恢复。
`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --potfile-disable`
条件：测试时不希望写入 potfile 时使用。
作用：`--potfile-disable` 禁用 potfile 读写。

## 预期输出与失败分支

- 有设备时 `hashcat -I` 列出平台与设备编号、名称、内存、温度上限，`rc=0`。
- 无后端时输出 `clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR`、`ATTENTION! No OpenCL, HIP or CUDA compatible platform found.`、`You are probably missing the OpenCL, CUDA or HIP runtime installation.`；此时 `--identify` 与 `--example-hashes` 仍可用。
- `No OpenCL, HIP or CUDA compatible platform found`：后端缺失；装 `pocl-opencl-icd`、改用 `john`（CPU，见 [John用法.md](John用法.md)），或回到有 GPU 的主机跑。
- `Invalid --outfile-format value specified.`：格式值必须是 `1`/`2`/`3`/`4` 等合法字段并用逗号分隔（`1`=hash[:salt]、`2`=plain、`3`=hex_plain、`4`=crack_pos）；`--outfile-format > 1` 与 `--left` 同用会报不允许；不要忘了同时给 `-o <OUTFILE>`，否则不会生成输出文件。
- `The --status-json flag can not be used with --machine-readable.`：二者只能选一；`--status-json` 只改变状态输出格式，定时状态还需 `--status`（可配合 `--status-timer`）；若需所有输出 JSON 可了解 `--json`，不要把状态 JSON 与 outfile 格式混为一谈。
- `Invalid --session value - must not be empty.` 或 `must not contain invalid characters.`：会话名不能为空且不能含系统禁用字符（Linux 为 `/`，Windows 还含 `<>:"\|?*`）；用简短字母数字名称，避免与正在运行的会话同名；默认会话名为 `hashcat`。
- `Invalid --restore-file-path value - must not be empty.`：`--restore-file-path` 需要非空路径，且仅用于恢复流程；路径写错、权限不足或恢复文件损坏会恢复失败；8.x 的 `--restore` 只打印命令时按提示带上 `--restore-position` 与 `--restore-file-path` 再运行，不要假设旧版会直接继续。
- `No devices found/left`：驱动加载失败或权限不足，检查显卡驱动与 `/dev`。
- `Stopped`/`Session is locked`：`--restore` 前确认旧会话未在运行；`-w 3`/`-w 4` 下出现温度/降频时降低工作负载档位；`--hwmon-disable` 关闭温度监控（仅在确认散热时），不影响结论。

## 对应检测观测

- 长时间高 CPU/GPU 占用与持续大字典读取是主机侧可观测特征，可纳入终端资源异常监控。
- `--session <NAME>` 会生成会话恢复文件（`.restore`），`-o <OUTFILE>` 与 potfile 含已恢复哈希/明文，`--status-json` 含目标与进度信息；按敏感结果保护并在清理时处理，避免与证据原件混放。

## 来源与许可

- 无后端报错文本依据 hashcat 7.x 实测；其余参数以 `hashcat --help` 与官方 wiki 为准；hashcat 采用 MIT 许可，项目补写部分按 MIT。
- 来源：hashcat 官方帮助文档与选项表（`--status-json`、`--session`、`--restore-file-path`、`--outfile-format`、outfile formats 1–4），<https://github.com/hashcat/hashcat/blob/master/docs/hashcat-help.md>；hashcat wiki，<https://hashcat.net/wiki/doku.php?id=hashcat>；Debian `hashcat(1)` 手册，<https://manpages.debian.org/testing/hashcat/hashcat.1.en.html>；取得 2026-12-28；R-KALI-069 补写命令为文档核对，仅核对参数与行为，未复制源码；8.x 恢复行为差异按上游帮助/发布说明核对；许可按上游仓库。
