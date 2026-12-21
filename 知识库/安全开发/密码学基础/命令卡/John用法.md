# John the Ripper 用法（R-CRY-15）

- 适用系统与版本：Linux/macOS/Windows；实测 John the Ripper（jumbo 版，Kali Rolling 2026.3，WSL2）。
- 前提：只对自有或授权哈希运行；本机 CPU 可跑通。
- 占位符：`<HASHFILE>`、`<WORDLIST>`、`<ARCHIVE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw3.txt` 第 56–68 行；`raw4.txt` 第 2–22 行；`raw7.txt` 第 2–19 行）。

## 自动识别与字典破解

```bash
# 不指定 --format 时 john 自动识别常见格式；--wordlist 指定字典
john --wordlist=<WORDLIST> <HASHFILE>
# 显示已破解结果
john --show <HASHFILE>
```

实测：对 NT 哈希（`a4596a98eda080ebcb04e486adbf3d3c`）和 Raw-SHA256 哈希，用 `--format=NT` / `--format=Raw-SHA256` 遍历字典都破解出 `?:labpass`，并输出 `1 password hash cracked, 0 left`。

## 指定格式

```bash
# --format 显式指定；NT 模式需要 md4(utf-16le) 的 32 位十六进制哈希
john --format=NT --wordlist=<WORDLIST> nt.hash
# 列出 john 支持的格式（本机含 NT、Raw-SHA256、ZIP、7z、PDF、Office、Argon2 等）
john --list=formats
```

实测 `--list=formats` 输出包含 `netntlmv2, netntlm, NT, Raw-SHA256, ZIP, 7z, PDF, Office, Argon2` 等。

## 与 hashcat 的取舍

- `john` 默认纯 CPU，WSL/无 GPU 环境下能直接跑；`hashcat` 需要 OpenCL/CUDA（本机实测缺后端，见 [hashcat运行管理.md](hashcat运行管理.md)）。
- `john` 的 jumbo 版自带 `*2john` 系列工具（压缩包、PDF、Office 提取），可以管道直接喂给 john。
- `hashcat` 的规则/掩码表达与速度在 GPU 上占优；CPU 场景 John 更省事。

## 失败输出与下一分支

- `No password hashes loaded`：哈希格式不对或哈希值与 `--format` 不匹配。实测用 `john --format=ZIP zip.hash` 会报错，**去掉 `--format` 让 john 自行识别**才成功（`raw7.txt`）。
- `0 password hashes cracked, 1 left`：字典没有命中或哈希值算错（例如 NT 哈希位数不对）。
- `Warning: Only 2 candidates buffered, minimum 48 needed for performance.`：字典过小，只是性能提示，不影响正确性。

## 对应检测观测

- 离线破解无目标侧日志；关联观测是拿哈希的步骤（导出 `NTDS.dit`、读取 SAM/LSA、复制 `/etc/shadow`）。

## 来源与许可

- 命令来自 Kali Rolling 2026.3 的 John jumbo 实测；许可为 GPLv2 及 John jumbo 项目附加条款。
