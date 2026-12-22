# ligolo-ng 隧道代理（R-TOOL-07）

- 适用系统与版本：Linux；实测 ligolo-ng 0.9.2-0kali1（Kali Rolling 2026.3，WSL2，root）。
- 前提：创建 TUN 接口需要 root（或 CAP_NET_ADMIN）；`ligolo-proxy` 是交互式 CLI，**必须保持 stdin 打开**，否则立即退出（`run12.txt` 1–4 行）。
- 占位符：`<PROXY_HOST>`、`<PROXY_PORT>`、`<API_PORT>`、`<AGENT_ID>`、`<CIDR>`、`<IFNAME>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run11.txt`–`run16.txt`）。

## 启动 proxy 与 agent

```bash
# proxy：-laddr 监听 agent 连接；-api-laddr 是本地 Web/API 端口；-selfcert 自签证书；-nobanner 安静输出
(while true; do sleep 5; done) | ligolo-proxy -laddr 0.0.0.0:<PROXY_PORT> \
  -api-laddr 127.0.0.1:<API_PORT> -selfcert -nobanner
# agent：-retry 断线重连；-ignore-cert 跳过自签校验；-connect 指向 proxy
ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -ignore-cert -retry </dev/null &
```

实测（`run13.txt` 1–20 行）：proxy 日志 `Agent joined. id=00155d8d5d2b name=root@WangWeiCM-Workspace remote="127.0.0.1:45388"`；agent 输出 `Connection established addr="127.0.0.1:11601"`。

## 交互命令序列

```text
help
session
1
session_list
ifcreate --name <IFNAME>
route_add --name <IFNAME> --route <CIDR>
tunnel_start --tun <IFNAME>
```

实测（`run16.txt` 9–37 行）：`session` 列出 `1 │ root@WangWeiCM-Workspace - 127.0.0.1:42470 - 00155d8d5d2b │ │ Online`；`ifcreate --name ligolo` → `Interface created!`；`route_add --name ligolo --route 10.0.0.0/24` → `Route created.`；`tunnel_start --tun ligolo` → `Starting tunnel to ... (00155d8d5d2b)`。执行后 `ip -br addr show ligolo` 显示 `ligolo DOWN fe80::.../64`、`ip route` 显示 `10.0.0.0/24 dev ligolo linkdown`（`run16.txt` 38–43 行）。

## 失败输出与下一分支

- 还没 agent 加入就喂命令：`error: no sessions available` / `error: please, select an agent using the session command`（`run14.txt`）。先 `session_list` 等 `Online` 再操作，或在脚本里 `sleep` 等 agent 连接。
- proxy 进程立刻退出：stdin 被关闭（`</dev/null` 或管道结束，`run12.txt` 1–4 行 `proxy_alive=no`）。用长驻管道或交互终端。
- 需要 root：`sudo` 运行 proxy；非 root 时 `ip tuntap add` 报 `ioctl(TUNSETIFF): Operation not permitted`。

## 对应检测观测

- 进程命令行 `ligolo-proxy`/`ligolo-agent`、自签 TLS 的 11601 长连接、TUN 接口出现是主机侧线索。

## 来源与许可

- ligolo-ng 0.9.2-0kali1（nicocha30），AGPL-3.0；原始输出 `work/redteam/lab-20261230/raw/run11.txt`–`run16.txt`。
