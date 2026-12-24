# 传输层密码配置审计（B-CRY-01）

适用系统与版本：testssl.sh 3.2rc5+ / 3.0.x 稳定分支、sslyze 6.x、OpenSSL 3.x（客户端探测兼容 1.1.1）；目标为启用 TLS 的 Linux/Windows/网络设备服务（HTTPS、STARTTLS 等）｜ 权限与前提：只读扫描端口，不需要目标主机登录权限；需在隔离授权范围内对 `<TARGET_IP>` / `<DOMAIN>` 的 `<PORT>` 发起 TLS 握手 ｜ 完整命令：`./testssl.sh --protocols --cipher-per-proto --server-defaults <TARGET_IP>:<PORT>` 或 `sslyze --regular <DOMAIN>:<PORT>` ｜ 预期输出或字段样例：列出 TLS1.2/TLS1.3 支持情况、`offered`/`not offered` 套件、`Grade` 与弱协议 `NOT ok` 标记 ｜ 失败或空结果判据：连接超时、证书不可见、仅支持老协议导致 OpenSSL 3 客户端握手失败或 TLS 1.0/1.1 未列出 ｜ 对应事件与日志字段：Windows Schannel 日志提供程序（事件 ID 写卡时核对）、Linux syslog/journald `nginx`/`httpd` SSL 错误、WAF/负载均衡 TLS 握手日志字段 `ssl_protocol`、`ssl_cipher` ｜ 来源与许可：testssl.sh（GPLv2）、sslyze（Apache-2.0）、OpenSSL（Apache-2.0）、Mozilla SSL Configuration Generator（MPL-2.0）｜ 证据状态：文档核对

机制与既有命令对照见 [TLS与证书](../Web安全/TLS与证书/README.md)、[TLS配置检查](../安全开发/密码学基础/命令卡/TLS配置检查.md) 与 [TLS连接验证](../安全开发/密码学基础/命令卡/TLS连接验证.md)。

## 适用系统与版本

- testssl.sh：Bash 脚本（Linux/macOS/Git Bash 或 Docker 镜像 `drwetter/testssl.sh`），自带 OpenSSL 1.0.2/1.1.1/3.x 兼容二进制，适合探测遗留协议。
- sslyze：Python 3.10+ 工具（pip 包 `sslyze` 或官方发布包），内置 OpenSSL 绑定，适合批量输出 JSON 供 CI/审计汇总。
- 目标侧基线建议：优先 TLS 1.3；TLS 1.2 仅保留 AEAD 套件（AES-GCM、CHACHA20-POLY1305）与前向保密 ECDHE；禁用 SSLv2、SSLv3、TLS 1.0、TLS 1.1、3DES、RC4、NULL、EXPORT、anon（匿名 DH）、aNULL/eNULL、DES-CBC3-SHA 与 RSA 密钥交换（无 PFS 的静态 RSA 传输）。内网遗留系统确需保留旧协议时应登记例外与隔离措施。

## 权限与前提

- 网络可达 `<TARGET_IP>:<PORT>`；若目标按 SNI（Server Name Indication）区分证书或虚拟主机，必须提供 `<DOMAIN>` 作为 SNI/Host 名，否则可能拿到默认站点证书或握手拒绝。
- 生产扫描并发不宜过高，testssl 使用 `--parallel` 时注意对目标负载的影响；默认不加 `--fast` 以保留协议枚举完整度。
- 结果落盘到 `work/` 或本地临时路径（如 `<OUT_DIR>`），不在正式卡内记录真实业务域名敏感数据（示例统一用文档网段与占位符）。

## 完整命令

### 1. testssl.sh 扫描协议、套件与默认配置

```bash
# testssl.sh 路径示例 <TESTSSL_DIR>/testssl.sh；--protocols 枚举 SSL/TLS 版本；
# --cipher-per-proto 按协议版本列出可用密码套件；--server-defaults 列出服务器默认选择的套件、ALPN 与证书偏好
# <TARGET_IP> 或 <DOMAIN> 替换为目标地址；HTTPS 默认 443，自定义端口写作 <DOMAIN>:<PORT>
./testssl.sh --protocols --cipher-per-proto --server-defaults <DOMAIN>:<PORT>

# 需要证书链与过期/吊销信息一并输出时，追加 --certinfo 或单独跑完整默认扫描
./testssl.sh --protocols --server-defaults --certinfo <DOMAIN>:<PORT>

# 输出机器可读 JSON（-j 输出单行 JSON 记录到当前目录或 -oJ <OUT_DIR> 指定目录）
./testssl.sh --protocols --cipher-per-proto -oJ <OUT_DIR> <DOMAIN>:<PORT>

# 邮件 STARTTLS（SMTP/IMAP/POP3）场景加 -t smtp / -t imap / -t pop3，例如：
./testssl.sh -t smtp --protocols --server-defaults <DOMAIN>:587
```

参数就地说明：
- `--protocols`（短参 `-P`）：检查 SSLv2 到 TLS 1.3 各版本是否被服务器接受。
- `--cipher-per-proto`：按协议版本枚举服务器接受的密码套件（仅探测协议时不跑该参数可省时间）。
- `--server-defaults`：报告服务器优选顺序、默认证书、支持的 ALPN 协议。
- `-t <PROTO>`：指定非 HTTPS 协议先发送 STARTTLS 升级命令再握手。
- `-oJ <OUT_DIR>`：将结果以 JSON 格式写入指定目录（目录需预先存在）。

### 2. sslyze 常规扫描与 JSON 导出

```bash
# --regular 为组合扫描项（协议、弱套件、压缩、Heartbleed、证书信息等）；--json_out 导出 JSON 报告
sslyze --regular --json_out <OUT_DIR>/sslyze_<DOMAIN>.json <DOMAIN>:<PORT>

# 仅核查特定协议与弱套件类别（参数以 sslyze --help 实际列出的子项为准，常见子项如下）
sslyze --tlsv1 --tlsv1_1 --tlsv1_2 --tlsv1_3 --reneg --compression <DOMAIN>:<PORT>
```

若 sslyze 版本参数名有调整，运行 `sslyze --help` 确认（sslyze 6.x 将协议子参数改为 `--tlsv1` 或 `--tlsv1_0` 的情况需以该版本帮助输出为准）。

### 3. OpenSSL 单协议与套件手工复核

```bash
# 逐个协议版本手工确认握手是否成功；-brief 仅输出握手摘要、协议与协商套件
# -servername 传 SNI；2>/dev/null 忽略诊断噪声，只看握手结果；rc=$? 非 0 即握手失败
echo | openssl s_client -connect <DOMAIN>:<PORT> -servername <DOMAIN> -tls1_2 -brief 2>/dev/null
echo "exit=$?"

echo | openssl s_client -connect <DOMAIN>:<PORT> -servername <DOMAIN> -tls1_1 -brief 2>&1 | head -n 8

# 指定单个弱套件验证是否被接受（例如 ECDHE-RSA-AES128-SHA 或 3DES 名称，按目标栈套件命名）：
echo | openssl s_client -connect <DOMAIN>:<PORT> -servername <DOMAIN> -tls1_2 -cipher 'ECDHE-RSA-AES128-SHA' -brief 2>&1 | head -n 10
```

说明：OpenSSL 3.x 默认安全级别（SECLEVEL=1 或发行版 SECLEVEL=2）会拒绝 SHA-1 签名或 RSA 1024 密钥，若需确认服务器是否仅支持这类弱参数，可临时在 `-cipher` 字符串后加 `:@SECLEVEL=0`（仅用于审计探测，不代表允许该配置）。

### 4. 本机服务端配置静态读取（在服务器本机只读执行）

```bash
# Nginx：打印合并后的完整有效配置，筛出 SSL 协议与套件指令
nginx -T 2>/dev/null | grep -nE 'listen .*ssl|ssl_protocols|ssl_ciphers|ssl_prefer_server_ciphers|ssl_certificate\b'

# Apache httpd：转储虚拟主机配置
apachectl -S 2>&1 | head -n 30
grep -rnE 'SSLProtocol|SSLCipherSuite|SSLHonorCipherOrder' /etc/apache2 /etc/httpd 2>/dev/null
```

PowerShell（Windows IIS / Schannel 套件与协议策略查看，只读）：

```powershell
# 查看 Schannel 启用的协议与密码套件注册表项（缺省键值通常代表跟随系统默认）
Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Control\SecurityProviders\SCHANNEL\Protocols' -ErrorAction SilentlyContinue |
    ForEach-Object { $p = $_.PSChildName; Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue |
        Select-Object @{n='Protocol';e={$p}}, Enabled, DisabledByDefault }
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecurityProviders\SCHANNEL\Ciphers\*' -ErrorAction SilentlyContinue |
    Select-Object PSChildName, Enabled
# 注意：修改 Schannel 注册表后需重启服务器生效；本卡只读不改
```

## 预期输出或字段样例

testssl.sh 片段（合成示意）：

```text
 Service detected:       HTTP
 Testing protocols via sockets EXCEPT additional default cipher checks via s_client

 SSLv2      not offered (OK)
 SSLv3      not offered (OK)
 TLS 1      not offered (OK)  -- low
 TLS 1.1    offered (deprecated)
 TLS 1.2    offered (OK)
 TLS 1.3    offered (OK): final
```

判读要点：
- 出现 `TLS 1.0` / `TLS 1.1` 为 `offered` → 不符合现代基线，标记需迁移。
- `3DES`、`RC4`、`NULL`、`EXP`、`anon` 套件出现在列表中 → 弱套件风险，记录对应套件名。
- OpenSSL `-brief` 成功输出示例（合成）：`Protocol version: TLSv1.3` / `Ciphersuite: TLS_AES_256_GCM_SHA384`；失败输出示例：`SSL handshake has read 0 bytes and written ... error:0A0000BF:SSL routines::no protocols available` 或 `alert protocol version`。
- sslyze JSON 字段路径示例：`server_scan_results` 数组中每项含 `server_info`（`hostname`、`ip_address`）与 `scan_result`（如 `tls_1_0_cipher_suites` / `cipher_suite_preference` 结果，具体字段名随 sslyze 主版本变化，写解析器时先用 `jq 'keys'` 核对）。

## 失败或空结果判据

- **连接超时 / Connection refused**：目标端口未开放、中间防火墙丢弃或仅允许特定来源网段；先用 `Test-NetConnection -ComputerName <DOMAIN> -Port <PORT>`（Windows）或 `nc -vz <TARGET_IP> <PORT>` 验证端口可达性，勿将网络不可达误判为“协议已禁用（安全）”。
- **no protocols available / cipher mismatch**：本机 OpenSSL 安全策略或禁用旧协议编译选项导致无法测试 TLS 1.0/1.1；改用 testssl.sh 自带 OpenSSL 二进制或旧环境探针确认，报告中注明“客户端不支持”与“服务器不支持”的区别。
- **证书名称不匹配但端口是 IP**：SNI 未传 `<DOMAIN>` 导致拿到默认 vhost 证书，协议扫描结果也可能对应错误的虚拟主机；所有探测统一带 `-servername <DOMAIN>`。
- **负载均衡/CDN 终结 TLS**：扫描边缘节点得到的是 CDN 配置而非源站配置；源站 TLS 策略需登录源站读取服务配置或从内部网段探测 `<TARGET_IP>`。
- **退出码判据**：`openssl s_client` 成功退出码为 `0`；testssl 本身有明确退出码语义（如存在特定问题级别返回非 0，详见 `testssl.sh --help`），脚本化集成时以 `--jsonfile-pretty` 中的 `severity` 字段为准（`OK`、`LOW`、`MEDIUM`、`HIGH`、`CRITICAL`）。

## 对应事件与日志字段

- Windows Schannel：事件查看器路径 `事件查看器 → Windows 日志 → 系统`（提供程序 `Schannel`）；事件 ID 与告警码（如 `fatal alert protocol_version` / `handshake failure` 对应的 Schannel 事件 ID）写卡时核对目标 Windows Server 版本与 Schannel 配置；`openssl s_client -msg -state` 输出中可见 TLS Alert 名称（如 `protocol version`、`handshake failure`、`insufficient security`）。
- Nginx 访问/错误日志：`<LOG_PATH>`（如 `/var/log/nginx/access.log`）中 `log_format` 自定义变量 `$ssl_protocol`（如 `TLSv1.2`）、`$ssl_cipher`（如 `ECDHE-RSA-AES256-GCM-SHA384`）、`$ssl_server_name`（SNI）。可通过在 Nginx `log_format` 加 `$ssl_protocol $ssl_cipher` 后统计旧协议占比，评估下线 TLS 1.1 的影响。
- HAProxy / 负载均衡日志字段：`ssl_version`（如 `TLSv1.3`）、`ssl_cipher`、`sni`；WAF 侧日志字段 `clientTLSVersion` / `clientCipher`（云 WAF 命名各异，写卡时核对）。
- 占位符统一：`<TARGET_IP>`、`<DOMAIN>`、`<PORT>`、`<OUT_DIR>`、`<LOG_PATH>`、`<TESTSSL_DIR>`。

## 来源与许可

- testssl.sh 项目与文档（Dirk Wetter 及贡献者），https://github.com/drwetter/testssl.sh ；版本：3.2 系列文档（本地离线库若有快照以快照 tag 为准），取得时间 2026-12-24；许可：GNU General Public License v2.0（GPL-2.0）；适用条件：Bash 与随附 OpenSSL 二进制环境，完整参数以 `./testssl.sh --help` 为准。
- SSLyze 文档与源码（Alban Diquet / nabla-c0d3 及贡献者），https://github.com/nabla-c0d3/sslyze ；版本：6.x 文档，取得时间 2026-12-24；许可：Apache License 2.0；适用条件：Python 运行环境或官方独立可执行包。
- OpenSSL s_client 文档（OpenSSL Project），https://docs.openssl.org/3.0/man1/openssl-s_client/ ；版本：OpenSSL 3.x 文档，取得时间 2026-12-24；许可：Apache License 2.0；适用条件：OpenSSL 3.x/1.1.1 命令行参数。
- Mozilla Server Side TLS / SSL Configuration Generator（Mozilla），https://ssl-config.mozilla.org/ ；版本：2026-12-24 在线基线说明；许可：MPL-2.0；适用条件：按服务类型（Nginx/Apache/IIS）及兼容性档位（Modern/Intermediate/Old）选取基线。

## 证据状态

证据状态：文档核对

本卡命令与参数依据上述工具官方帮助与文档整理，未对真实生产服务器执行扫描；示例输出为合成示意，非实测结果。
