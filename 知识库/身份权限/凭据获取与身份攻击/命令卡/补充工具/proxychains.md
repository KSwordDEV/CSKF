# proxychains-ng 代理链（R-TOOL-09）

- 服务：proxychains-ng 代理链（SOCKS/HTTP 代理） ｜ 端口：本地代理入口 `<PORT>`（如 `ssh -D` 或 chisel 的 `socks`）、目标 `<TARGET_PORT>` ｜ 动作：编写代理链配置，经代理链执行命令并核验链路 ｜ 工具：`proxychains4`、`curl` ｜ 适用系统与版本：Linux；proxychains-ng 4.17（Kali） ｜ 前提：已有一条可用的 SOCKS/HTTP 代理（`ssh -D`、chisel `socks`、gost）；默认读取 `/etc/proxychains4.conf`，末行常为 `socks4 127.0.0.1 9050`，需替换 ｜ 占位符：`<PORT>`、`<HOST>`、`<TARGET_PORT>`、`<CMD>` ｜ 证据状态：靶场实测

## 配置文件

配置文件关键项：`strict_chain` 表示按 `[ProxyList]` 顺序串行使用代理；`proxy_dns` 把域名解析交给代理侧进行；`[ProxyList]` 下写 `socks5 127.0.0.1 <PORT>`，指向本地 SOCKS 监听（如 `ssh -D <PORT>` 或 chisel 的 `<PORT>:socks`）。注释以 `#` 开头。

## 使用

`proxychains4 -f proxychains.conf curl -s -o /dev/null -w '%{http_code}\n' http://<HOST>:<TARGET_PORT>/api`
条件：显式指定配置文件、经代理链访问目标服务时使用；`<CMD>` 为任意待执行命令，这里以 curl 核验。
作用：`-f` 指定自定义配置而非 `/etc/proxychains4.conf`；后面是完整命令。verbose 日志可见 `DLL init: proxychains-ng 4.17`、`|S-chain|-<>-127.0.0.1:<PORT>-<>-...-<><>OK` 与 `Strict chain ... OK`，curl 返回 `200` 即链路生效。
`proxychains4 -q -f proxychains.conf <CMD>`
条件：需要安静模式（不打印代理链日志）执行命令时使用。
作用：`-q` 关闭 verbose 输出；`-h` 会被当成要执行的程序而不是帮助参数，帮助用 `proxychains4 --help` 或 man。

## 预期输出与失败分支

- `can't load process '-h'`：把 `-h` 换成了待执行命令的位置，改为 `--help` 查帮助。
- 代理端口不通：链会启动但连接超时/被拒；先用 `nc -vz 127.0.0.1 <PORT>` 确认本地 SOCKS 还在监听。
- 链已 OK 但目标不可达：确认 `[ProxyList]` 的协议类型（socks4/socks5/http）与 `<HOST>:<TARGET_PORT>`，以及代理端是否允许该目标。
- 需要多跳：把多个 `socks5 <主机> <端口>` 按顺序加入 `[ProxyList]`，保持 `strict_chain`；改为 `dynamic_chain` 会跳过不可用代理。
- 被代理程序自带网络栈或设置 `NO_PROXY` 时可能绕过代理，使用 `curl -v` 或被抓包验证实际出口。

## 对应检测观测

- 代理后所有连接都来自代理进程（ssh/chisel/gost），目标侧看到的源 IP 是代理出口地址。
- 本地 verbose 日志中的 `S-chain` 行可作为使用记录；代理进程出现到目标的持久连接与异常端口访问。

## 来源与许可

- proxychains-ng 4.17（rofl0r），GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留配置要点、命令与判读，不含靶场输出记录。
