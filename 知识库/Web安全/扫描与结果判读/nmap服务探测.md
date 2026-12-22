# nmap 服务与版本探测（R-SCN-04）

- 服务：TCP 服务与版本识别 ｜ 端口：`<PORT>`（已确认开放的端口） ｜ 动作：识别开放端口上的服务与版本，并控制探测强度与超时 ｜ 工具：`nmap`、`curl`、`nc` ｜ 适用系统与版本：nmap 7.9x（Kali Rolling，核对 7.991） ｜ 前提：先确认端口开放；探测会发送额外探针，需在授权范围内 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 标准服务识别

`nmap -sT -sV -p <PORT> <TARGET_IP>`
条件：已确认端口开放，需要识别服务名与版本时使用；-sT 连接扫描不需 root。
作用：-sV 做版本探测（发探针、读响应并匹配指纹），-p 只针对确认开放的端口以降低成本。

## 侦察强度与超时

`nmap -sT -sV --version-light -p <PORT> <TARGET_IP>`
条件：只想快速大致识别、减少探针数量时使用。
作用：--version-light 等价于 --version-intensity 2（默认 7，--version-all 为 9），减少探针数量与耗时。
`nmap -sT -sV --host-timeout 60s --max-retries 1 -p <PORT> <TARGET_IP>`
条件：目标响应慢或授权时间窗有限时使用。
作用：--host-timeout 60s 限制单主机总耗时，--max-retries 1 限制端口探针重传次数。
`nmap -sT -sV --version-all -p <PORT> <TARGET_IP>`
条件：轻量探测无法区分服务、且授权允许较强探测时使用。
作用：--version-all 等价于 --version-intensity 9，开启全部探针；更慢且更易触发告警，只在确有必要时用。

## OS 探测与端口过滤的边界

- `-O` 需要 root 且依赖至少一个开放端口与一个关闭端口作对比；只开放少量端口时 `-O` 结论不可靠。系统识别见 [nmap系统识别.md](nmap系统识别.md)（R-SCN-06）。

## 预期输出与失败分支

- 标准输出表头 `PORT STATE SERVICE VERSION`，如 `<PORT>/tcp open http nginx 1.x`；末尾 `Service detection performed. Please report any incorrect results at https://nmap.org/submit/ .` 与 `Nmap done: 1 IP address (1 host up) scanned in <耗时>`。
- 工具把 HTTP 类服务归为 `http`，`VERSION` 由响应文本解析，不一定等于真实版本：目标返回多个 `Server` 头时 nmap 可能采信伪造值。`-sV` 结果必须与 `curl -D -`、TLS 证书或其他工具交叉核对，详见 [中间件版本线索.md](../操作命令卡/中间件版本线索.md)。
- 单端口扫描也会等待探针超时，耗时明显高于纯端口扫描。
- `VERSION` 为空：服务不响应探针或为非 ASCII 协议，换 `-sV --version-intensity 9` 或手工 `nc`/`curl`。
- `ssl/http`：考虑对 HTTPS 用证书与 `openssl s_client` 复核（见 [TLS证书.md](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/TLS证书.md)）。
- 超时/`Host seems down`：检查网络可达并考虑 `-Pn`，避免盲目加大速率。
- `-O` 与 `-sV` 独立：只开放一个端口或缺少关闭端口时，`-O` 会出现 `Warning: OSScan results may be unreliable...`，此类结论不可靠。

## 对应检测观测

- 探针包含 nmap 的特征字符串（`GetRequest`、`HTTPOptions`、`Help` 等）和较短连接；服务访问日志可识别。
- NSE 脚本输出判读见 [nmap脚本.md](nmap脚本.md)（R-SCN-05）。

## 来源与许可

- nmap 7.9x 实测，nmap 为 NPSL；Kali Rolling 靶场核对版本 7.991；项目自行补写，MIT 许可。
