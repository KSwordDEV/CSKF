# John the Ripper 用法（R-CRY-15）

- 服务：离线口令破解（John the Ripper） ｜ 端口：— ｜ 动作：自动识别或指定格式、字典破解与结果查看 ｜ 工具：`john` ｜ 适用系统与版本：John the Ripper jumbo 1.9.x（Linux/macOS/Windows） ｜ 前提：只对自有或授权哈希运行；纯 CPU 环境可跑通 ｜ 占位符：`<HASHFILE>`、`<WORDLIST>` ｜ 证据状态：靶场实测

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

## 与 hashcat 的取舍

- `john` 默认纯 CPU，无 GPU、无 OpenCL 的环境能直接跑；`hashcat` 需要 OpenCL/CUDA 后端（见 [hashcat运行管理.md](hashcat运行管理.md)）。
- `john` 的 jumbo 版自带 `*2john` 系列工具（压缩包、PDF、Office 提取），输出可直接喂给 john。
- `hashcat` 的规则/掩码表达与 GPU 速度占优；CPU 场景 john 更省事。

## 预期输出与失败分支

- 命中后 `--show` 输出 `<标识>:<口令>`，破解阶段收尾统计可见 `... password hash cracked, ... left`。
- `No password hashes loaded`：哈希格式不对或哈希值与 `--format` 不匹配。对 ZIP 哈希用 `--format=ZIP` 会报此错，去掉 `--format` 让 john 自行识别即可。
- `0 password hashes cracked, 1 left`：字典没有命中或哈希值算错（例如 NT 哈希位数不对、未按 `md4(utf-16le)` 生成）。
- `Warning: Only N candidates buffered, minimum 48 needed for performance.`：字典过小，只是性能提示，不影响正确性。

## 对应检测观测

- 离线破解无目标侧日志；关联观测是拿哈希的步骤（导出 `NTDS.dit`、读取 SAM/LSA、复制 `/etc/shadow`）。

## 来源与许可

- 命令依据 John the Ripper jumbo 实测；参数以 `john --help`、`john --list=formats` 为准；John 采用 GPLv2 及 jumbo 项目附加条款，项目补写部分按 MIT。
