# SSH 密钥操作（R-CRY-09）

- 适用系统与版本：Linux/macOS/Windows OpenSSH；实测 OpenSSH（Kali Rolling 2026.3，WSL2）。
- 前提：只在自有目录生成密钥；`~/.ssh` 权限保持 700，私钥 600。
- 占位符：`<KEY>`、`<PUBKEY>`、`<COMMENT>`、`<CA_KEY>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw2.txt` 第 2–40 行）。

## 生成密钥与查看指纹

```bash
# -t 指定类型；-C 添加注释（一般是 user@host）方便区分
ssh-keygen -t ed25519 -C "<COMMENT>" -f <KEY>
# -lf 显示指纹；-E md5 旧系统或对接工单时兼容 MD5 指纹
ssh-keygen -lf <KEY>.pub
ssh-keygen -lf <KEY>.pub -E md5
```

实测：

```text
256 SHA256:voyVD8W/WG6RTrXiIKIBEDnEyEQdc/31e+UIFVSkbWM lab@test (ED25519)
256 MD5:8f:76:1d:cf:a6:3c:8c:ca:8e:f4:b4:5f:77:b9:33:28 lab@test (ED25519)
```

## 改口令与导出公钥

```bash
# -p 改私钥口令；-P 旧口令，-N 新口令（空字符串表示去掉口令，不建议）
ssh-keygen -p -f <KEY> -P <OLD_PASS> -N <NEW_PASS>
# -y 由私钥导出公钥；-P 提供私钥口令
ssh-keygen -y -P <PASS> -f <KEY>
```

实测：改口令后输出 `Your identification has been saved with the new passphrase.`。

## 格式转换的限制

```bash
# -e -m PKCS8 把 OpenSSH 公钥转成 RFC 4716/PKCS8 形式，供旧系统读取
ssh-keygen -e -m PKCS8 -f <PUBKEY>
```

实测对 ed25519 公钥报：`do_convert_to_pkcs8: unsupported key type ED25519`。需要 PKCS8 时优先用 RSA/ECDSA 类型，或改用 `openssl` 另行转换。

## known_hosts 查询与删除

```bash
# -F 按主机查 known_hosts 中保存的公钥；-R 删除该主机条目
ssh-keygen -F '[127.0.0.1]:2222'
ssh-keygen -R '[127.0.0.1]:2222'
```

实测：`-F` 输出 `# Host [127.0.0.1]:2222 found: line 1` 与公钥行；`-R` 输出 `known_hosts updated.`。

## 签发 SSH 用户证书

```bash
# 先生成 CA（只用来签证书），再用 CA 签用户公钥：-s 指 CA 私钥，-I 是 Key ID，-n 指定允许的登录名，-V 指定有效期区间
ssh-keygen -t ed25519 -f ca_ssh -C "lab-ca"
ssh-keygen -s ca_ssh -I "alice@lab" -n alice -V -5m:+1h <KEY>.pub
# 查看证书内容
ssh-keygen -L -f <KEY>-cert.pub
```

实测 `ssh-keygen -L` 输出：

```text
Type: ssh-ed25519-cert-v01@openssh.com user certificate
Public key: ED25519-CERT SHA256:voyVD8W/WG6RTrXiIKIBEDnEyEQdc/31e+UIFVSkbWM
Signing CA: ED25519 SHA256:Jdixlz09t7eo0b5ZXuqhtY4rXk7v1wz5ske3NhInWD4
Key ID: "alice@lab"
Valid: from 2026-12-21T11:37:16 to 2026-12-21T12:42:16
Principals: alice
```

## 失败输出与下一分支

- `Permissions 0644 for '~/.ssh/id_ed25519' are too open`：私钥权限太宽，`chmod 600 <KEY>`。
- `do_convert_to_pkcs8: unsupported key type ED25519`：换密钥类型或改走证书方式。
- `Load key "...": incorrect passphrase supplied`：口令输错，或私钥与口令不配套。
- SSH 连接报 `Host key verification failed`：known_hosts 里该主机记录与当前不一致，核对指纹后再 `-R` 更新，不要直接跳过校验。

## 对应检测观测

- `ssh-keygen -s` 在终端签名新证书通常需审批；短时间内用同一 CA 签发多个主体证书是异常信号。
- `authorized_keys` 中出现 `cert-authority` 行与陌生 CA 公钥，是高权限后门特征。

## 来源与许可

- 命令来自 OpenSSH（Kali Rolling 2026.3）实测；参数以 `ssh-keygen(1)` 与 man 为准，OpenSSH 为 BSD 风格许可。
