# OpenSSL 对称加解密（R-CRY-02）

- 服务：OpenSSL 对称加解密 ｜ 端口：— ｜ 动作：AES-256-CBC 文件加解密、Base64 文本输出与默认参数核对 ｜ 工具：`openssl` ｜ 适用系统与版本：OpenSSL 3.x（Linux/macOS/Windows） ｜ 前提：已安装 `openssl`；口令只在授权演练或自有数据上使用 ｜ 占位符：`<INFILE>`、`<OUTFILE>`、`<PASS>` ｜ 证据状态：靶场实测

## 加密与解密

`openssl enc -aes-256-cbc -pbkdf2 -salt -iter 100000 -pass pass:<PASS> -in <INFILE> -out <OUTFILE>`
条件：需要用口令对文件做对称加密时使用。
作用：`-aes-256-cbc` 选算法与模式，`-pbkdf2` 用 PBKDF2 派生密钥，`-salt` 写入随机 8 字节盐（默认开启），`-iter 100000` 指定迭代次数，`-pass pass:` 提供口令，`-in`/`-out` 指定输入输出。

`openssl enc -d -aes-256-cbc -pbkdf2 -salt -iter 100000 -pass pass:<PASS> -in <OUTFILE> -out <INFILE>.dec`
条件：解密时算法、KDF、迭代次数与口令必须与加密时一致。
作用：`-d` 表示解密，其余参数与加密对应，结果写入 `<INFILE>.dec`。

## Base64 文本形式

`openssl enc -aes-256-cbc -pbkdf2 -salt -iter 100000 -pass pass:<PASS> -in <INFILE> -a`
条件：需要把密文以 Base64 文本形式输出（贴配置或聊天）时使用。
作用：`-a` 让密文做 Base64 编码，输出以 `Salted__` 的 Base64 前缀 `U2FsdGVkX1` 开头；未给 `-out` 时输出到 stdout。

## 参数来源与默认值

`openssl enc -help`
条件：需要核对本机版本 enc 支持的选项与默认迭代次数时使用。
作用：打印 enc 的选项；输出中的 `-iter +int` 与 `-pbkdf2` 可确认支持 PBKDF2，并提示 `Use -iter to change the iteration count from 10000`（未显式 `-iter` 时默认 10000）。

## 预期输出与失败分支

- 加解密往返得到与输入一致的原文，`rc=0`。
- Base64 输出以 `U2FsdGVkX1` 开头（`Salted__` 的 Base64 编码前缀）。
- `bad decrypt` / `ossl_cipher_unpadblock:bad decrypt`：口令、`-iter` 或算法与加密时不一致，或密文被截断。该错误写在 stderr；在 shell 管道或子 shell 下退出码可能仍是 `0`，不能只看 `$?`，要检查输出文件与 stderr。
- 解密结果开头出现 `Salted__`：少传了 `-d`，或把密文当明文又解了一次。
- 旧脚本用 `-md md5` 或没写 `-pbkdf2`：OpenSSL 3 默认行为与 1.1 不同（默认摘要变更），需要与加密端保持同一组参数。

## 对应检测观测

- 命令行出现 `openssl enc -d -pass pass:` 是脚本化解密敏感文件的强特征；可配合进程命令行审计与原文件访问时间。
- 非法填充错误会在进程 stderr 留下 `bad decrypt`，在 EDR 命令行/进程日志中可检索。

## 来源与许可

- 命令依据 OpenSSL 3.x 实测；参数释义以 `openssl enc -help` 与 man 为准；OpenSSL 采用 Apache-2.0 许可，项目补写部分按 MIT。
