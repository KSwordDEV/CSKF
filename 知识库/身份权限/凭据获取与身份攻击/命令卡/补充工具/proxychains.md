# proxychains-ng 代理链（R-TOOL-09）

- 适用系统与版本：Linux；实测 proxychains-ng 4.17（Kali Rolling 2026.3，WSL2）。
- 前提：已有一条可用的 SOCKS/HTTP 代理（如 `ssh -D`、chisel `socks`、gost）；默认读取 `/etc/proxychains4.conf`，末行常是 `socks4 127.0.0.1 9050`，需替换。
- 占位符：`<PORT>`、`<HOST>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run6.txt` 30–41 行）。

## 配置文件

```ini
# proxychains.conf：strict_chain 按顺序串行；proxy_dns 把域名解析交给代理/过滤；
# 以 socks5 指向本地 SOCKS 监听（ssh -D <PORT> 或 chisel ...:socks）
strict_chain
proxy_dns
[ProxyList]
socks5 127.0.0.1 <PORT>
```

## 使用

```bash
# -f 显式指定配置文件，后接要执行的完整命令
proxychains4 -f proxychains.conf curl -s -o /dev/null -w '%{http_code}\n' http://<HOST>:<TARGET_PORT>/api
# -q 安静模式；注意 -h 会被当成要执行的程序，不是帮助参数
proxychains4 -q -f proxychains.conf <command>
```

实测（`run6.txt` 34–41 行）：`proxychains_http=200`；verbose 输出 `DLL init: proxychains-ng 4.17`、`|S-chain|-<>-127.0.0.1:<PORT>-<>-127.0.0.1:<TARGET_PORT>-<><>OK`、`[proxychains] Strict chain  ...  127.0.0.1:<PORT>  ...  127.0.0.1:<TARGET_PORT>  ...  OK`。

## 失败输出与下一分支

- `can't load process '-h'`（`run6.txt` 3 行附近）：把 `-h` 换成命令，帮助看 `proxychains4 --help` 或 man。
- 代理端口不通：链能启动但连接超时/拒绝，先用 `nc -vz 127.0.0.1 <PORT>` 确认本地 SOCKS 还在。
- 需要多跳（链式代理）：把多个 `socks5 host port` 按顺序加进 `[ProxyList]`，保持 `strict_chain`。

## 对应检测观测

- 代理后所有连接都来自代理进程（ssh/chisel），目标侧只能看到代理的源 IP 与端口；本地日志里的 `S-chain` 行可作为使用记录。

## 来源与许可

- proxychains-ng 4.17（rofl0r），GPL-2.0；原始输出 `work/redteam/lab-20261230/raw/run6.txt`。
