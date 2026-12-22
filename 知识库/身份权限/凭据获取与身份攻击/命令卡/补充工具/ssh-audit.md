# ssh-audit 与 SSH 服务审计（R-TOOL-14）

- 适用系统与版本：Linux；实测 ssh-audit 3.9.0（pip `--user` 安装到 `~/.local/bin/ssh-audit`）、OpenSSH 10.6p1。
- 前提：目标 SSH 端口可达；**OpenSSH 10.x 的 PerSourcePenalties 会在重复探测后临时惩罚来源 IP**。
- 占位符：`<HOST>`、`<PORT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run8.txt`、`run8b.txt`、`run8d.txt`）。

## 审计与 JSON

```bash
# 基本审计：打印 banner、KEX/key/exchange/enc/mac 的能力与告警、指纹、建议
ssh-audit -p <PORT> <HOST>
# JSON 输出必须用 -j（--json 不识别）；输出含 banner/kex/enc/mac/cves/recommendations
ssh-audit -j -p <PORT> <HOST>
# 查询某个算法/密钥类型的风险等级（逗号分隔）
ssh-audit --lookup ssh-rsa,3des-cbc
```

实测（`run8.txt` 1–130 行）：banner `SSH-2.0-OpenSSH_10.6p1 Debian-1`，compatibility `OpenSSH 9.9+, Dropbear 2020.79+`；kex 含 `mlkem768x25519-sha256`（`[info] default key exchange since OpenSSH 10.0` 后量子）、`curve25519-sha256` `[warn does not provide protection against post-quantum attacks]`、`ecdh-sha2-nistp256/384/521` `[fail] using elliptic curves that are suspected as being backdoored by the U.S. National Security Agency`；host key `ssh-ed25519`、`rsa-sha2-512/256 (3072-bit)`；mac 有 `hmac-sha1 [fail] using broken SHA-1 hash algorithm`、`umac-64-etm`/`umac-64` `[warn small 64-bit tag size]`；指纹 `ssh-ed25519 SHA256:ZyUbPteDlhKgfFR102PGhJUWNS++vR62HchhPFY2Cfw`、`ssh-rsa SHA256:oAFiBJ0qt8TmTGLsmb6KsLHf2kHv80JAtObHhoxJo+I`；recommendations 列出 `-ecdh-sha2-nistp256/384/521`、`-hmac-sha1` 等。`--lookup ssh-rsa,3des-cbc` 分别给出 `[fail] broken SHA-1`、`[fail] broken & deprecated 3DES cipher`（`run8b.txt` 38–47 行）。

## PerSourcePenalties 现象与正确读法

对同一 sshd 连续跑 ssh-audit：第一次正常，之后每次 `(gen) header: Not allowed at this time` + `[exception] did not receive banner: Connection reset by peer`，`-j` 只得到 237 字节空 JSON（`run8d.txt` 1–16 行、`run8b.txt` 11–31 行）。原因是 sshd -T 的默认惩罚参数（`run8b.txt` 1–9 行）：

```text
PerSourcePenalties crash:90.000000 authfail:5.000000 noauth:1.000000 invaliduser:5.000000
  grace-exceeded:10.000000 refuseconnection:10.000000 max:600.000000 min:15.000000
  max-sources4:65536 max-sources6:65536 overflow:permissive overflow6:permissive
```

读法：ssh-audit 会多次重连触发 `noauth:1` 等惩罚，重启 sshd（`systemctl restart ssh`）或等待惩罚窗口（min 15 秒）后重试；生产审计不要连续轰炸同一主机。

## 失败输出与下一分支

- `did not receive banner: Connection reset by peer` → 被 sshd 惩罚或限速，等窗口或在授权环境重启服务后重测。
- `(gen) header: HTTP/1.1 400 Bad request syntax` → 端口跑的不是 SSH（`run8.txt` 132–137 行对 Flask 端口的结果），先对端口做服务识别。
- `ssh-audit -1`/`--json` 报 unrecognized arguments → 本版本选项是 `-j`；无 `-1`。
- 私钥缺 `.pub` 时 `ssh-keygen -l -f ...` 报 `No such file`（`run8.txt` 138–141 行），指纹直接从 ssh-audit 的 fingerprints 段读取。

## 对应检测观测

- 短时间同一来源多次 SSH 握手/立即断开；服务端 `sshd -T` 的惩罚配置与日志可印证。

## 来源与许可

- ssh-audit 3.9.0（jtesta），MIT；OpenSSH 10.6p1，BSD；原始输出 `work/redteam/lab-20261230/raw/run8*.txt`。
