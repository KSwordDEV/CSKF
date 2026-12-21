# nmap 服务与版本探测（R-SCN-04）

- 适用系统与版本：实测 nmap 7.991（Kali Rolling 2026.3）。
- 前提：先确认端口开放；探测会发送额外探针，需在授权范围内。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`。
- 证据状态：靶场实测（`raw/run1.txt` 的 `nmap_sv` 段）。

## 标准服务识别

```bash
# -sV 版本探测；-p 只对确认开放的端口发起，降低成本
nmap -sT -sV -p <TARGET_PORT> <TARGET_IP>
```

实测（`nmap -sT -sV -p 8080 127.0.0.1`）：

```text
PORT     STATE SERVICE VERSION
8080/tcp open  http    nginx 1.24.0

Service detection performed. ...
Nmap done: 1 IP address (1 host up) scanned in 6.49 seconds
```

判读要点：

- 工具把一切 HTTP 服务归为 `http`，`VERSION` 从响应文本解析。
- 本靶场返回两条 `Server` 头（`Werkzeug/3.1.9` 与伪造 `nginx/1.24.0`），nmap 采信 `nginx 1.24.0`。因此 `nmap -sV` 输出必须与 `curl -D -`、TLS 证书或其他工具交叉核对，详见 [中间件版本线索.md](../操作命令卡/中间件版本线索.md)。
- 耗时 6.49 秒主要是探针等待；扫描 1 个端口也需等待。

## 侦察强度与超时

```bash
# --version-intensity 0-9 控制探针数量（默认 7）；--version-light = 2；--version-all = 9
nmap -sT -sV --version-light -p <TARGET_PORT> <TARGET_IP>
# --host-timeout 限制主机总耗时；--max-retries 降低重传
nmap -sT -sV --host-timeout 60s --max-retries 1 -p <TARGET_PORT> <TARGET_IP>
```

`--version-all` 更慢且更易触发告警；只在确认服务类型有必要区分时使用。

## OS 探测与端口过滤的边界

`-O` 需要 root 且依赖开放+关闭端口各一个；本靶场只开放 8080，`-O` 结论不可靠，实测未做 `-O`。系统识别参考 RED-HANDOFF `R-SCN-06`。

## 失败输出与下一分支

- `VERSION` 为空：服务不响应探针或非 ASCII 协议，换 `-sV --version-intensity 9` 或手工 `nc`/`curl`。
- `ssl/http`：考虑对 HTTPS 用证书与 `openssl s_client` 复核（见 [TLS证书.md](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/TLS证书.md)）。
- 超时/`host down`：检查网络可达与 `-Pn`，避免盲目加大速率。

## 对应检测观测

- 探针包含 nmap 的特征字符串（`GetRequest`、`HTTPOptions`、`Help` 等）和较短连接；服务访问日志可识别。
- NSE 脚本输出判读见 RED-HANDOFF `R-SCN-05`。

## 来源与许可

- nmap 7.991 实测；nmap 为 NPSL。
