# OpenSSL 对称加解密（R-CRY-02）

- 适用系统与版本：Linux/macOS/Windows；实测 OpenSSL 3.6.5（Kali Rolling 2026.3）。
- 前提：已安装 `openssl`；口令只在授权演练或自有数据上使用。
- 占位符：`<INFILE>`、`<OUTFILE>`、`<PASS>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw1.txt` 第 12–22 行）。

## 加密与解密

```bash
# -aes-256-cbc 选算法与模式；-pbkdf2 强制用 PBKDF2 派生密钥；-salt 写随机 8 字节盐（默认开）；-iter 100000 指定迭代次数
openssl enc -aes-256-cbc -pbkdf2 -salt -iter 100000 -pass pass:<PASS> -in <INFILE> -out <OUTFILE>
# 解密参数与加密一致，加 -d；-d 表示 decode/decrypt
openssl enc -d -aes-256-cbc -pbkdf2 -salt -iter 100000 -pass pass:<PASS> -in <OUTFILE> -out <INFILE>.dec
```

实测：加解密往返得到原文 `lab-secret`。

## Base64 文本形式

```bash
# -a 表示把密文做 base64，输出以 Salted__ 的 base64 头开头，适合贴进配置或聊天
openssl enc -aes-256-cbc -pbkdf2 -salt -iter 100000 -pass pass:<PASS> -in <INFILE> -a
```

实测输出以 `U2FsdGVkX1+…` 开头（`U2FsdGVkX1` 即 `Salted__` 的 base64 前缀）。

## 参数来源与默认值

```bash
# 查看 enc 的选项与实际默认迭代数，避免从旧笔记抄错默认值
openssl enc -help
```

实测 `-help` 显示 `-iter +int` 与 `-pbkdf2`，并写明 `Use -iter to change the iteration count from 10000`：未显式 `-iter` 时默认 10000，与本次显式 100000 不同。

## 失败输出与下一分支

- `bad decrypt` / `ossl_cipher_unpadblock:bad decrypt`：口令、`-iter` 或算法与加密时不一致，或密文被截断。注意在 shell 管道下该命令的退出码可能是 `0`，**不能只看 `echo $?`**，要检查输出文件和 stderr。
- 解密结果开头出现 `Salted__`：少传了 `-d`，或把密文当明文又解了一次。
- 旧脚本用 `-md md5` 或没写 `-pbkdf2`：OpenSSL 3 默认行为已与 1.1 不同（默认摘要变更），需要与加密端保持同一组参数。

## 对应检测观测

- 命令行出现 `openssl enc -d -pass pass:` 是脚本化解密敏感文件的强特征；可配合进程命令行审计与原文件访问时间。
- 非法填充错误会在进程 stderr 留下 `bad decrypt`，在 EDR 命令行日志中可检索。

## 来源与许可

- 命令来自 OpenSSL 3.6.5 实测；参数释义以 `openssl enc -help` 与 man 为准，许可为 Apache-2.0。
