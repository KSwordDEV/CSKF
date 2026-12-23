# PLC/HMI/EWS 管理面核对（R-OT-08）

服务：PLC/HMI Web 管理面与 EWS ｜ 端口：80/tcp、443/tcp、22/tcp（按现场端口替换） ｜ 动作：核对 Web 管理面的标题、厂商标识、固件版本、登录表单与 TLS 状态，只做只读探测 ｜ 工具：`curl`、`nmap`、`openssl` ｜ 适用系统与版本：PLC 仿真 Web 管理面与 proxy 响应；curl 8.22.0、nmap 7.99、OpenSSL 3.5 LTS ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 管理面核对

`curl -s -i http://<TARGET_IP>:<PORT>/ | head -20`
条件：需要读取 Web 管理面响应头、标题与固件版本字符串时使用；仅 GET 根路径。
作用：-s 静默，-i 显示响应头与正文，管道 head 限制输出行数。
`curl -s http://<TARGET_IP>:<PORT>/ | grep -o '<title>[^<]*</title>'`
条件：需要单独提取页面标题以确认设备型号/界面归属时使用。
作用：curl 取正文，grep -o 只输出 <title> 标签内容。
`curl -s -X POST -d 'user=<USER>&pass=<PASS>' -i http://<TARGET_IP>:<PORT>/login | head -6`
条件：需要确认登录表单路径与错误凭据返回码（不做口令猜解）时使用；只尝试一次占位凭据。
作用：-X POST 与 -d 发送表单，-i 显示状态行与响应头，仅用于判断表单是否存在与错误格式。
`nmap -n -Pn -sV --version-light -p <PORT> --script http-title,http-headers <TARGET_IP>`
条件：需要结合服务指纹、HTTP 标题与响应头确认管理面端口与服务时使用。
作用：-sV 轻量版本探测，--script 调 http-title 与 http-headers，-n 禁用 DNS。
`openssl s_client -connect <TARGET_IP>:<PORT> -brief </dev/null`
条件：需要确认管理面端口是否为 TLS 及证书链主题时使用；明文 HTTP 会返回 wrong version number。
作用：-connect 指定目标，-brief 只打印连接与证书摘要，</dev/null 避免交互阻塞。
## 预期输出与失败分支

- 明文管理面返回 `HTTP/1.0 200 OK`、`Server: <产品>/<版本>` 与正文中的标题、固件版本串；不响应 HEAD 时显示 `501 Unsupported method`。
- `POST /login` 若服务不支持则返回 `501`；支持时返回 `200`/`302` 或错误提示，需按实际产品核对。
- `openssl s_client` 对明文端口报 `tls_validate_record_header:wrong version number`；对 TLS 端口输出版本、套件与证书主题。
- 端口关闭：`curl` 返回 `Connection refused` 或超时；`nmap` 报 `closed`/`filtered`。
- 不做默认口令猜解、固件上传、配置写入或重启操作。
## 判读要点

- 页面中的固件版本与设备型号可与 S7-info/ENIP/Vendor 属性交叉验证，确认是否为同一资产。
- 明文 HTTP 管理面、无认证页、暴露在工程网段的 EWS 属高风险面，但只做记录。
- namp `-sV` 对私有协议管理面可能识别为 unknown，但 service fingerprint 文本仍包含 Server 与标题。
## 对应检测观测

- 管理面访问日志（若设备支持）按来源 IP、路径与 User-Agent 核对。
- 网络层：HTTP 请求的 URI 与响应码见 [SuricataEVE](../../协议命令卡/SuricataEVE.md) 与 [HTTP协议](../../HTTP协议/README.md)。
- 异常来源扫描多个管理端口、非工作时间访问管理面可作为观测点。
## 相关

- [S7comm.md](S7comm.md)、[EtherNetIP.md](EtherNetIP.md)、[测绘与分区.md](测绘与分区.md)、[安全边界.md](安全边界.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 curl 8.22.0、nmap 7.991、OpenSSL 与本地 PLC Web 仿真靶场实测。
