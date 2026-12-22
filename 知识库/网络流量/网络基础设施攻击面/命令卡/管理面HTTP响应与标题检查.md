# 管理面 HTTP 响应与标题检查（R-NET-01）

- 服务：设备 Web 管理面（HTTP/HTTPS）
- 端口：80/443/tcp 或设备自定义端口
- 动作：读取响应头、页面标题与服务识别结果
- 工具：`curl`、`nmap`
- 适用系统与版本：curl 8.x、Nmap 7.9x；靶场实测 curl 8.22.0、nmap 7.991
- 前提：目标 Web 管理端口可达；仅做只读请求
- 占位符：`<TARGET_IP>`、`<PORT>`
- 证据状态：靶场实测

## 响应头与页面线索

```bash
curl -sI http://<TARGET_IP>:<PORT>/
```
条件：只需要查看状态码、Server、Content-Type 等响应头时使用。
作用：-s 静默，-I 发送 HEAD 请求只取响应头。

```bash
curl -s http://<TARGET_IP>:<PORT>/ | head -c 220
```
条件：需要确认页面是否为登录页/默认页时使用。
作用：-s 静默，`| head -c 220` 只取正文前 220 字节。

```bash
curl -s http://<TARGET_IP>:<PORT>/ | grep -o '<title>[^<]*</title>'
```
条件：快速提取页面标题时使用。
作用：-o 只输出匹配片段，正则在 `<title>` 与 `</title>` 之间取值。

```bash
nmap -sT -sV -Pn -p <PORT> <TARGET_IP>
```
条件：需要结合 banner/探测脚本确认 HTTP 服务与版本时使用。
作用：-sT TCP 连接扫描，-sV 版本探测，-Pn 跳过主机发现，-p 指定端口。

## 预期输出与失败分支

- 响应头：`HTTP/1.1 200 OK`、`Server: ...`（可能多行/重复）、`Content-Type: text/html`。
- 标题：`<title>...Admin...</title>` 等；登录页常见 `<form action="/login">`。
- 版本识别：`<PORT>/tcp open http <服务与版本>`；指纹可能与实际设备不符，需人工复核。
- 连接失败：`curl: (7) Failed to connect to <TARGET_IP> port <PORT>` 或 `Connection refused`。
- 需要认证：返回 401/403 或跳转登录页；HTTPS 自签证书用 `curl -k` 仅用于验证，注意风险。
- nmap 未关闭连接的服务异常：`Service detection performed` 后无版本；改用 curl 直接判断。

## 对应检测观测

- Web 管理面的访问日志、异常 User-Agent 与登录/标题探测请求。
- 设备管理面暴露与默认页访问，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 认证尝试与跨网段访问，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 curl 8.22.0 与 Nmap 7.991 靶场实测及 `man curl`、`man nmap`。
