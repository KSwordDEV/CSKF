# SSH 密钥操作（R-CRY-09）

- 服务：OpenSSH 客户端密钥与证书 ｜ 端口：<PORT>（非默认端口用于 known_hosts 条目） ｜ 动作：生成/转换 SSH 密钥、改口令、管理 known_hosts 条目与签发用户证书 ｜ 工具：`ssh-keygen` ｜ 适用系统与版本：OpenSSH 9.x–10.x（Linux/macOS/Windows） ｜ 前提：只在自有目录生成密钥；`~/.ssh` 保持 700，私钥保持 600 ｜ 占位符：`<KEY>`、`<PUBKEY>`、`<COMMENT>`、`<OLD_PASS>`、`<NEW_PASS>`、`<PASS>`、`<CA_KEY>`、`<KEY_ID>`、`<USER>`、`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 生成密钥与查看指纹

`ssh-keygen -t ed25519 -C "<COMMENT>" -f <KEY>`
条件：需要新建用户密钥对时使用。
作用：`-t` 指定密钥类型，`-C` 添加注释（一般是 `user@host`）便于区分，`-f` 指定私钥输出路径（同时生成 `<KEY>.pub`）。

`ssh-keygen -lf <KEY>.pub`
条件：查看公钥指纹，用于核对或登记。
作用：`-l` 显示指纹，`-f` 指定公钥文件；默认 SHA256 指纹，格式为 `<位数> SHA256:<指纹> <COMMENT> (ED25519)`。

`ssh-keygen -lf <KEY>.pub -E md5`
条件：对接旧系统或工单要求 MD5 指纹时使用。
作用：`-E md5` 切换指纹摘要算法，输出 `MD5:xx:xx:...` 形式。

## 改口令与导出公钥

`ssh-keygen -p -f <KEY> -P <OLD_PASS> -N <NEW_PASS>`
条件：需要修改私钥口令时使用；`-N ''` 表示去掉口令，不建议。
作用：`-p` 改口令，`-P` 提供旧口令，`-N` 设置新口令，`-f` 指定私钥。

`ssh-keygen -y -P <PASS> -f <KEY>`
条件：私钥带口令、需要重新导出对应公钥时使用。
作用：`-y` 从私钥推导公钥，`-P` 提供私钥口令。

## 格式转换的限制

`ssh-keygen -e -m PKCS8 -f <PUBKEY>`
条件：需要把 OpenSSH 公钥转成 RFC 4716/PKCS8 形式供旧系统读取时使用。
作用：`-e` 导出为其他格式，`-m PKCS8` 指定目标格式；对 ed25519 公钥不支持，会报 `do_convert_to_pkcs8: unsupported key type ED25519`。

## known_hosts 查询与删除

`ssh-keygen -F '[<TARGET_IP>]:<PORT>'`
条件：需要确认目标主机记录是否已在 known_hosts 中时使用。
作用：`-F` 按主机名查找 known_hosts 记录；非默认端口要用方括号包住 `主机:端口`。

`ssh-keygen -R '[<TARGET_IP>]:<PORT>'`
条件：目标主机密钥已变化或需要清理旧记录时使用；执行前确认对方主机可信。
作用：`-R` 删除该主机条目，旧文件保留为 `.old`。

## 签发 SSH 用户证书

`ssh-keygen -t ed25519 -f <CA_KEY> -C "ssh-ca"`
条件：需要生成仅用于签发 SSH 用户证书的 CA 密钥时使用。
作用：`-t ed25519` 指定算法，`-f` 指定 CA 私钥路径，`-C` 写注释。

`ssh-keygen -s <CA_KEY> -I "<KEY_ID>" -n <USER> -V -5m:+1h <KEY>.pub`
条件：已有 CA 私钥和用户公钥，需要签发带有效期与主体的 SSH 用户证书时使用。
作用：`-s` 指定 CA 私钥，`-I` 是 Key ID，`-n` 指定允许的登录名（principals），`-V` 指定有效期区间（如开始前 5 分钟到 1 小时后），输出 `<KEY>-cert.pub`。

`ssh-keygen -L -f <KEY>-cert.pub`
条件：查看已签发证书的类型、主体、有效期与签名 CA。
作用：`-L` 打印证书内容而不读取私钥。

## 预期输出与失败分支

- 指纹输出：`<位数> SHA256:<指纹> <COMMENT> (ED25519)`；`-E md5` 时为 `<位数> MD5:xx:... (ED25519)`。
- 改口令成功：`Your identification has been saved with the new passphrase.`
- 查找到记录：`# Host [<TARGET_IP>]:<PORT> found: line N` 与公钥行；删除成功输出 `known_hosts updated.`。
- `-L` 输出 `Type: ssh-ed25519-cert-v01@openssh.com user certificate`、`Public key:`、`Signing CA:`、`Key ID:`、`Valid:`、`Principals:` 字段。
- `Permissions 0644 for '~/.ssh/id_ed25519' are too open`：私钥权限太宽，执行 `chmod 600 <KEY>`。
- `do_convert_to_pkcs8: unsupported key type ED25519`：ed25519 不能转 PKCS8，换 RSA/ECDSA 或改走证书方式。
- `Load key "...": incorrect passphrase supplied`：口令输错，或私钥与口令不配套。
- SSH 连接报 `Host key verification failed`：known_hosts 里该主机记录与当前不一致，核对指纹后再 `-R` 更新，不要直接跳过校验。

## 对应检测观测

- `ssh-keygen -s` 在终端签名新证书通常需审批；短时间内用同一 CA 签发多个主体证书是异常信号。
- `authorized_keys` 中出现 `cert-authority` 行与陌生 CA 公钥，是高权限后门特征。

## 来源与许可

- 命令依据 OpenSSH 实测；参数以 `ssh-keygen(1)` 与 man 为准；OpenSSH 为 BSD 风格许可，项目补写部分按 MIT。
