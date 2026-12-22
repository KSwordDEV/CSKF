# netcat / ncat 传输与监听（R-TOOL-05）

- 适用系统与版本：Linux；实测 `/usr/bin/nc` → nc.traditional 1.10-50.1、ncat 7.991（Kali Rolling 2026.3，WSL2）。
- 占位符：`<PORT>`、`<HOST>`、`<FILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run6.txt` 1–10 行、`run6b.txt` 15–28 行）。

## 文件传输与监听

```bash
# nc.traditional 监听：-l 后必须跟 -p 端口（不是 -l 端口）
nc -l -p <PORT> > <RECV_FILE> &
# 发送端：-w 2 在收完/stdin 结束后 2 秒退出，否则连不上会一直挂住
nc -w 2 <HOST> <PORT> < <SEND_FILE>
```

实测（`run6.txt` 1–2 行）：发送 `hello via nc`，监听端收到同内容。

## 命令执行差异

```bash
# ncat 监听并在连接时执行命令（--exec 执行程序，-c 经 /bin/sh）
ncat -l <HOST> <PORT> --exec '/bin/echo hello'
# nc.traditional 没有 -e（run6.txt 4 行 grep -e 为空），等价的开关是 -c
nc -h 2>&1 | grep -E '^  -' | head -20
```

实测（`run6.txt` 4–5 行、`run6b.txt` 15–18 行、`run6b.txt` 19–28 行）：`ncat ... --exec` 返回 `ncat_exec_ok`；`ncat -h` 显示 `-c, --sh-exec`、`-e, --exec`、`--lua-exec`；nc.traditional 帮助里 `-c shell commands as '-e'; use /bin/sh to exec [dangerous!!]`。

## 端口判断

```bash
# 单端口连通性判断（-v 输出 Connected/refused 并给退出码）
ncat -vz <HOST> <PORT>
```

实测（`run6b.txt` 76–82 行）：开放端口 `Ncat: Connected to 127.0.0.1:2222.`；关闭端口 `Ncat: Connection refused.` rc=1。注意 `ncat -z` 一次只能给一个端口，多端口会报 `Ncat: Got more than one port specification: ... QUITTING.`（前批 `run6.txt` 56–58 行，详见 [协议命令卡/端口连通性.md](../../../../网络流量/协议命令卡/端口连通性.md)）。

## 失败输出与下一分支

- `nc: Address already in use` → 端口被占，换端口或先 `ss -lntp` 查占用。
- 监听端无输出 → 发送端没连上（无 `-w` 可能一直等）：用 `-w 2` 并加 `-v` 看报错。
- 需要 TLS/UDP 转发 → 用 [socat.md](socat.md)。

## 对应检测观测

- 非常规端口的长连接上传/下载（大字节量、单向）是常见外传特征；进程命令行 `nc -l -p` / `ncat --exec` 可直接被 EDR 记录。

## 来源与许可

- netcat-traditional 1.10-50.1（Debian 打包）、nmap ncat 7.991，均为 GPL-2.0；输出见 `work/redteam/lab-20261230/raw/run6.txt`、`run6b.txt`。
