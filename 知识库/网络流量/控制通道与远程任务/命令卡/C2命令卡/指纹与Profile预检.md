# 指纹与 Profile 预检（R-C2-23）

- 服务：C2 Profile、TLS 与 HTTP 预检 ｜ 端口：`<TLS_PORT>`、`<HTTP_PORT>`、`<PROXY_PORT>` ｜ 动作：采集 JARM、TLS 证书/SNI、JA3S/JA4 与响应头，判断 CDN/代理边界，计算 sleep/jitter 分布并形成演练前 preflight 核对结果 ｜ 工具：`jarm.py`、`openssl`、`curl`、`tcpdump`、`tshark`、`awk`、`nginx`；JA4S/JA4X 用 JA4+ 工具/规范文档对照 ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），OpenSSL、curl、tcpdump 4.99.6、TShark 4.6.9、nginx 1.30.4、Salesforce JARM 脚本（jarm.py Version 1.0 本地副本） ｜ 前提：仅对自建隔离环境和明确授权目标探测；JARM 会主动发送多组 TLS 探测，可能触发 WAF/IDS 告警；私钥与真实证书不得提交仓库；日志和指纹样本需脱敏 ｜ 占位符：`<TARGET_IP>`、`<HOST>`、`<TLS_PORT>`、`<HTTP_PORT>`、`<SERVER_NAME>`、`<PCAP_FILE>`、`<PCAP_OUT>`、`<CERT_FILE>`、`<KEY_FILE>`、`<CA_FILE>`、`<JARM_SCRIPT>`、`<URL>` ｜ 证据状态：靶场实测

## 演练前 Preflight 核对

`curl -sk -o /dev/null -w 'code=%{http_code} remote=%{remote_ip} tls_verify=%{ssl_verify_result}\n' --resolve <HOST>:<TLS_PORT>:<TARGET_IP> https://<HOST>:<TLS_PORT>/`
条件：仅在本地隔离自签 TLS 服务上使用 `-k`；对授权目标应改用系统 CA 或 `--cacert <CA_FILE>` 并读取 `ssl_verify_result`，不要忽略证书校验结果。
作用：输出 HTTP 状态码、实际连接地址和 TLS 证书校验结果；隔离自签服务返回 `code=200` 且 `tls_verify` 为非零（证书不受信任），用于开始 Profile 预检前确认端点可达与证书状态。
`curl -skI --resolve <HOST>:<TLS_PORT>:<TARGET_IP> https://<HOST>:<TLS_PORT>/ | grep -Ei '^(HTTP/|server|via|x-cache|cf-ray|x-served-by|x-amz-cf-id)'`
条件：只在授权目标或自建隔离服务上查看响应头；`--resolve` 用于把测试域名绑定到指定测试地址，生产目标不要绕过正常 DNS 解析。
作用：查看 HTTP 状态与服务端/CDN 常见响应头；隔离 nginx 仅返回 `Server: nginx/1.30.4`，未出现 CDN 头不代表一定直连源站，只能作为边界判断线索。
`openssl s_client -connect <TARGET_IP>:<TLS_PORT> -servername <SERVER_NAME> </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates -fingerprint -sha256`
条件：TLS 服务支持 SNI 且允许未认证连接时使用；仅对授权目标执行，输出中的证书主题、签发者和到期时间只用于核对服务身份与过期状态。
作用：通过 SNI 建立 TLS 握手并直接解析服务端证书，输出 subject、issuer、notBefore/notAfter 与 SHA-256 指纹；隔离自签服务 subject 与 issuer 相同，且证书在 24 小时内到期。
`tshark -r <PCAP_FILE> -Y 'tls.handshake.type == 1' -T fields -e frame.time_relative -e ip.dst -e tcp.dstport -e tls.handshake.extensions_server_name -e tls.handshake.ja3 -e tls.handshake.ja4`
条件：pcap 含完整 TLS ClientHello 且客户端发送 SNI 时使用；客户端直接连接 IP 或未设置 SNI 时该字段为空，需要检查是否为预期配置。
作用：同时提取 ClientHello 的时间、目的地址、SNI、JA3 与 JA4；隔离抓包中带测试域名的请求可看到 SNI 与 `t13d...` 形式的 JA4，便于与 JARM/服务端配置交叉核对。

## JARM 主动指纹

`python3 <JARM_SCRIPT> -h`
条件：运行 JARM 前确认脚本版本与参数名时使用；不同上游版本参数可能变化，本机副本输出 `-p/--port`、`-i/--input`、`-o`、`-j` 等选项。
作用：列出 JARM 探测参数与输入格式，避免把目标地址、端口或批量文件参数传错；脚本默认端口为 443，本演练使用 `-p` 指定隔离 TLS 端口。
`tcpdump -i lo -U -w <PCAP_OUT> 'tcp port <TLS_PORT>'`
条件：在隔离回环抓包并需要复核 JARM 探测过程时使用；需要 root 或 `CAP_NET_RAW`，另开终端或在后台执行，只抓本地实验端口。
作用：保存 JARM 主动探测产生的 TLS 握手 pcap，供后续核对 ServerHello、SNI 与 JA3S 输出。
`python3 <JARM_SCRIPT> <TARGET_IP> -p <TLS_PORT>`
条件：仅对自建隔离服务和明确授权目标使用；JARM 会发送多组不同 TLS 配置探测，可能触发日志、告警或限速，不能对未授权资产扫描。
作用：对指定地址和端口执行 JARM 主动指纹，输出目标域名/地址与一行 `JARM:` 哈希；本机隔离服务连续两次执行得到相同 JARM 值，说明同一 TLS 配置下结果可复现。
`tshark -r <PCAP_FILE> -Y 'tls.handshake.type == 2' -T fields -e frame.time_relative -e ip.src -e tls.handshake.version -e tls.handshake.ciphersuite -e tls.handshake.ja3s`
条件：pcap 包含 ServerHello 时使用；TLS 1.3 下部分字段值呈十六进制（如版本 `0x0303`、套件 `0x1302`），应以抓包版本与字段定义解释。
作用：从 JARM 抓包中读取服务端版本、加密套件和 JA3S，用于确认探测命中预期的 TLS 服务及算法组合。

## JA4S/JA4X 与证书元数据

`tshark -G fields | grep -Ei 'ja3|ja4'`
条件：在采用 TShark 取指纹前核对本机解析器能力时使用；输出取决于安装版本，升级或更换解析器后应重新确认字段名。
作用：列出可用的 JA3/JA4 字段；TShark 4.6.9 可见 `tls.handshake.ja3`、`tls.handshake.ja3s`、`tls.handshake.ja4`、`tls.handshake.ja4_r`，未提供 `tls.handshake.ja4s` 或 `tls.handshake.ja4x` 原生字段。
`tshark -r <PCAP_FILE> -Y 'tls.handshake.type == 11' -T fields -e frame.number -e x509sat.uTF8String -e x509ce.dNSName`
条件：pcap 中包含 Certificate 握手消息且证书字段可被解析时使用；不同 TLS 版本、截断握手或加密证书场景可能无输出。
作用：提取证书消息中的 UTF8 字符串与 DNS SAN（如测试 CN/SAN），作为证书预检和 JA4X 组件核对的原始材料；JA4X 的标准化指纹仍需 JA4+ 实现计算。
`tshark -r <PCAP_FILE> -Y 'tls.handshake.type == 1' -T fields -e frame.time_relative -e ip.src -e tls.handshake.ja3_full -e tls.handshake.ja4_r`
条件：需要查看 JA3 原始拼接串或 JA4 原始特征串以便与 Profile/客户端配置比对时使用；原始串较长，只适合离线核对。
作用：输出可复核的原始 TLS 特征串；本卡实测以 JA3/JA4/SHA-256 结果为主，JA4S/JA4X 因本机 TShark 无对应输出字段，按 FoxIO JA4+ 工具文档核对，不计作本地实测结果。

## CDN 与代理边界判断

`curl -skI --resolve <HOST>:<TLS_PORT>:<TARGET_IP> https://<HOST>:<TLS_PORT>/ | grep -Ei '^(server|via|x-cache|cf-ray|x-served-by|x-amz-cf-id|x-forwarded-for)'`
条件：只在授权目标或本地隔离服务使用；响应头可以被 CDN/反向代理改写或删除，缺少某个头不能单独证明直连源站。
作用：查找常见 CDN、代理和缓存头；隔离 nginx 输出仅含 `Server: nginx/1.30.4`，应按同样方法记录真实目标的响应头差异，并结合 DNS CNAME、ASN 与证书链核对。
`curl -sk --resolve <HOST>:<TLS_PORT>:<TARGET_IP> -o /dev/null -w 'code=%{http_code} remote=%{remote_ip} http=%{http_version} tls_verify=%{ssl_verify_result}\n' https://<HOST>:<TLS_PORT>/`
条件：需要把 HTTP 版本、远端地址和证书校验状态作为 preflight 基线时使用；自签环境可用 `-k`，生产目标改用 `--cacert <CA_FILE>`。
作用：把一次预检结果压缩为可记录字段，避免只看 HTTP 200 而忽略连接目标、协议版本和证书校验状态；隔离自签 TLS 服务可得到 200 与非零校验结果。

## sleep/jitter 分布统计

`tshark -r <PCAP_FILE> -Y 'http.request' -T fields -e frame.time_epoch`
条件：pcap 为明文 HTTP 或已授权解密的 HTTPS 流量，且请求来自同一客户端到同一目标时使用；多主机、多连接并发会导致时间差混在一起。
作用：按时间顺序输出 HTTP 请求的 Unix 时间戳，作为计算 beacon 间隔和 jitter 的输入；没有 HTTP 请求时输出为空。
`tshark -r <PCAP_FILE> -Y 'http.request' -T fields -e frame.time_epoch | awk 'NR==1{p=$1; next} {d=$1-p; if(n==0||d<min)min=d; if(n==0||d>max)max=d; sum+=d; n++; p=$1} END{if(n>0) printf "n=%d mean=%.4f min=%.4f max=%.4f\n",n,sum/n,min,max}'`
条件：需要快速比较 Profile 声明的 sleep/jitter 与抓包间隔时使用；样本量很小时 min/max 受单次调度延迟影响，应结合更多周期和主动/被动观测。
作用：计算相邻请求间隔的数量、均值和最小/最大值；隔离靶场 7 次交替 0.25/0.30 秒睡眠产生 6 个间隔，均值约 0.277 秒、范围约 0.251 到 0.302 秒，可用于核对固定 sleep 与 jitter 配置。
`tshark -r <PCAP_FILE> -Y 'http.request' -T fields -e frame.time_epoch | awk 'NR>1{printf "%.3f\n", $1-prev}{prev=$1}'`
条件：需要逐条查看异常间隔、抖动模式或突发请求时使用；输出顺序为抓包中请求的先后顺序，不代表主机侧任务执行顺序。
作用：打印每个相邻请求的秒级差值；固定 sleep 的 Profile 差值应接近配置值，加入 jitter 后会出现一组分布，单次异常值应结合丢包、重试和客户端调度解释。

## 预检核对要点

- Profile 预检包括：目标域名/TLS 端口可达性、证书与 SNI 是否匹配、JARM 与 JA4/JA3S 是否稳定、HTTP 响应头是否出现 CDN/代理特征、Profile 的 User-Agent/URI/请求头是否与实测流量一致，以及 sleep/jitter 分布是否落在预期范围。
- 先检查授权范围、时间窗和停止条件，再执行主动 JARM 探测；JARM 属于多轮主动连接，不能作为低噪声的单次查询。若目标配置变更或存在负载均衡，应为不同后端分别记录 JARM 和证书差异。
- 结果必须保留时间、目标、端口、工具版本和原始 pcap/日志摘要；单次相似指纹、单个自签证书或一条固定间隔请求都不足以证明 C2，需与主机侧痕迹、授权资产清单和检测日志交叉验证。

## 预期输出与失败分支

- `curl` 预检正常时输出 `code=200`、远端地址和 `tls_verify`；自签证书的校验结果非零，使用 `--cacert` 且链正确时应为 0。连接拒绝、DNS 失败、超时或证书校验错误会在 stderr 报错并返回非零；`grep` 未匹配响应头时也返回非零，应单独查看原始响应头。
- `openssl s_client` 正常时输出 subject/issuer/notBefore/notAfter/SHA-256 指纹；服务端未监听、端口错误或 SNI 不被接受时会握手失败。自签证书 subject 与 issuer 相同并不等于异常，但到期时间、主机名/SAN 不匹配和证书链不完整需要记录到 preflight 报告。
- `python3 <JARM_SCRIPT> -h` 应输出端口、输入文件、输出与代理等参数；`JARM:` 行应形如 62 位十六进制字符串。目标不可达、防火墙丢包或 TLS 版本不被服务端接受时结果可能为空、报错或超时；同一服务多次执行应可复现，负载均衡或多后端环境下可能出现多个不同 JARM。
- `tshark` ClientHello 未带 SNI 时 `tls.handshake.extensions_server_name` 为空；截断 pcap 可能缺 ServerHello/JA3S。TShark 4.6.9 的字段列表中无 `ja4s`/`ja4x`，因此 JA4S/JA4X 需改用 JA4+ 解析器核对，本卡不把其输出当作本机实测结论。
- sleep/jitter 统计需要至少数个完整周期；`awk` 在只有 0 或 1 个请求时没有间隔输出。多个并发连接、重试、代理缓存命中或抓包起点不完整都会使分布偏移；JARM/CDN 线索也可能来自正常反向代理、WAF、云负载均衡或健康检查，需以授权清单和交叉证据判定。

## 对应检测观测

- 网络侧可观察同一来源在短时间内向同一 TLS 端口发起多组不同 ClientHello/握手（JARM 主动探测）、异常 SNI 与证书不匹配、固定间隔 HTTP 请求、低多样性 URI/UA，以及响应头与实际 TLS 栈不一致；对应规则与字段见 [指纹与观测](指纹与观测.md)、[C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 与 [Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md)。
- 主机侧和基础设施侧观察演练前后新增的测试证书、临时私钥、脚本与抓包文件，记录证书主题/指纹和清理结果；云与 CDN 侧关注 WAF/速率限制/探测告警和证书变更。误报来源包括健康检查、监控探针、负载均衡主动探测、软件更新与正常多后端证书轮换，不能仅凭单个 JARM 或 sleep 分布定性。

## 来源与许可

- 本卡为原创，采用 MIT 许可。JARM 主动扫描、TLS 抓包、SNI/JA3/JA4/证书字段提取、curl 预检与 sleep/jitter 统计在 Kali GNU/Linux Rolling（WSL2）本地授权隔离环境中执行；JA4S/JA4X 仅按 FoxIO JA4+ 文档核对，未在本机安装其解析器，不计为实测结果。
- 工具来源与许可：Salesforce JARM 脚本 Version 1.0 为 BSD-3-Clause 许可；TShark/Wireshark 为 GPL 系列，tcpdump 为 BSD 风格许可，OpenSSL 为 Apache-2.0 许可，nginx 为 BSD-2-Clause，curl 为 curl 许可，GNU awk 为 GPL；JA4+ 相关规范与实现受 FoxIO License 1.1 及专利声明约束，使用前遵守上游条款。相关观测流程见 [指纹与观测](指纹与观测.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
