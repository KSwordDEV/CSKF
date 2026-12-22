# socat 转发与中继（R-TOOL-06）

- 适用系统与版本：Linux；实测 socat 1.8.1.3（Kali Rolling 2026.3，WSL2）。
- 占位符：`<PORT>`、`<HOST>`、`<TARGET_PORT>`、`<CERT>`、`<KEY>`、`<FILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run6.txt` 11–17 行、`run6b.txt` 1–14 行）。

## TCP / UDP 转发

```bash
# TCP 端口转发：LISTEN 端 reuseaddr/fork 支持并发，后半是目标
socat TCP-LISTEN:<PORT>,reuseaddr,fork TCP:<HOST>:<TARGET_PORT> &
# UDP 转发：目标没监听时日志报 Connection refused
socat UDP-LISTEN:<PORT>,reuseaddr,fork UDP:<HOST>:<TARGET_PORT> &
```

实测：`run6.txt` 12 行 `socat_http=200`；`run6.txt` 14 行 UDP 目标 12345 无监听时 `E read(7, ...): Connection refused`。

## TLS 包装

```bash
# 服务端 TLS：证书/私钥用 cert= 与 key=；OPENSSL-LISTEN 默认校验证书，加 verify=0 才接受自签
socat OPENSSL-LISTEN:<PORT>,reuseaddr,fork,cert=<CERT>,key=<KEY>,verify=0 TCP:<HOST>:<TARGET_PORT> &
# 客户端：curl -k 测自签，或 --cacert 指定 CA
curl -sk -o /dev/null -w '%{http_code}\n' https://<HOST>:<PORT>/api
```

实测：不加 `verify=0` 时 socat 日志 `E SSL_accept(): error:0A0000C7:SSL routines::peer did not return a certificate`、curl 得 `000`（`run6.txt` 16–17 行）；加 `verify=0` 后 `socat_tls_http=200`，`--cacert` 因自签主机名不匹配得 `000`（`run6b.txt` 1–5 行）。

## 执行命令与写文件

```bash
# EXEC 带 pty：适合交互命令；不带 pty 时 stderr 另用 stderr 选项
socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:'/bin/sh',pty,stderr
socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:/bin/cat
# 读/写文件：OPEN 打开文件，creat/append 控制创建和追加
socat OPEN:<FILE>,creat,append -
```

实测（`run6b.txt` 6–14 行）：`id` 返回 `uid=1000(WangWei-CM) ...`；`/bin/cat` 回显 `socat_exec_echo`；写文件后内容为 `written_by_socat`。

## 失败输出与下一分支

- `E SSL_accept(): ... peer did not return a certificate` → 客户端未提供证书或服务端未 `verify=0`，补 `verify=0` 或给客户端证书。
- `E read(...): Connection refused`（UDP）→ 目标端口无监听，先确认目标服务。
- 进程结束用 `kill <pid>`；`&` 启动时记得 `echo $!` 记 PID。

## 对应检测观测

- 命令行含 `socat ... LISTEN`、`OPENSSL-LISTEN`、`EXEC` 等在进程审计中直接可见；TLS 包装会让抓包失去明文，需看证书主题与 SNI。

## 来源与许可

- socat 1.8.1.3（Gerhard Rieger），GPL-2.0；原始输出 `work/redteam/lab-20261230/raw/run6.txt`、`run6b.txt`。
