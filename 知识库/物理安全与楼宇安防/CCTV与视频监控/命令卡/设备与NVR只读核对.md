# 大华/海康设备与 NVR/P2P 只读核对命令卡（R-DEEP-155）

## 1. 标题与范围

本卡对应 `RED-HANDOFF.md` 的 R-DEEP-155，面向自有或已取得书面授权的大华（Dahua）与海康威视（Hikvision）网络摄像机（IPC）、球机与 NVR/XVR/DVR，提供「公开版本差异与通报核对 + 只读命令采集」一体的审计流程。覆盖三件事：固件版本与 Build Time 差异判定、默认凭据与口令/哈希泄露风险核对、固件更新通道与 P2P/云连接边界核对。机制原理（ONVIF `GetDeviceInformation`/`GetCapabilities`、WS-Security 与 RTSP 鉴权）见 [机制与源码拆解-ONVIF与RTSP.md](../机制与源码拆解-ONVIF与RTSP.md)，防守告警字段见 [视频监控检测映射.md](../检测映射/视频监控检测映射.md)。

**强制边界：**
- **仅限自有设备**：所有网络请求只发往自有或书面授权的隔离测试设备；不写、不尝试任何第三方设备，不运行漏洞利用或口令猜测脚本。本文不给出 CVE 的触发数据包或绕过步骤。
- **不连生产视频网**：测试前把待测 IPC/NVR 与测试终端接入独立隔离 VLAN 或离线单机实验台（示例网段 `192.168.50.0/24` 或文档网段 `192.0.2.0/24`），断开与生产录像网、办公网及互联网的直连路由；只允许经批准的 NTP/DNS 测试服务。
- **只读与恢复**：命令只调用读取类接口；**严禁**在测试或审计中调用 `setConfig`、用户新增/改密接口、固件升级接口或恢复出厂接口。测试前后各导出一次账户与网络设置基线快照，测试后按第 5 节逐项恢复账户与网络设置（含关闭临时防火墙放行规则、退出 Web 会话、清理临时路由）。

服务：大华/海康 IPC 与 NVR 管理面（ONVIF、Web CGI/ISAPI、HTTPS） ｜ 端口：`<HTTP_PORT>`（常见默认 80/tcp，以台账为准）、`<HTTPS_PORT>`（常见默认 443/tcp） ｜ 动作：只读采集型号、固件版本、Build Time、公证书指纹与账户清单线索，离线核对 NVD CPE 与通报版本 ｜ 工具：`curl.exe`、PowerShell（`SslStream`、`ConvertFrom-Json`、`Get-FileHash`）、`openssl s_client`、浏览器只读查看 ｜ 适用系统与版本：Dahua IPC/NVR/XVR（含 MultiLang 固件）与 Hikvision IPC/NVR（国内/海外版固件），具体型号后缀按厂商 Release Notes 核对 ｜ 前提：自有或书面授权、隔离实验 VLAN 与生产视频网断开、已留存测试前账户与网络配置基线、具备授权只读/管理员测试账户 ｜ 占位符：`<TARGET_IP>`、`<HTTP_PORT>`、`<HTTPS_PORT>`、`<USER>`、`<EVID_DIR>`、`<CA_CERT_FILE>`、`<NVD_JSON_FILE>`、`<FIRMWARE_FILE>` ｜ 证据状态：来源报告

前置 SOAP 请求体：把下面 XML 原样保存为 `<EVID_DIR>\get_devinfo.xml`（UTF-8，无 BOM 优先；`<tds:GetDeviceInformation/>` 为 ONVIF Core 标准只读方法，返回 `Manufacturer`、`Model`、`FirmwareVersion`、`SerialNumber`、`HardwareId`）：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="http://www.onvif.org/ver10/device/wsdl">
  <s:Body><tds:GetDeviceInformation/></s:Body>
</s:Envelope>
```

## 2. 机制与材料拆解（公开版本差异、默认凭据与更新边界）

### 2.1 通报原文与本地归档位置

本卡引用的 5 份官方通报 HTML 与 3 份 NVD 原始 JSON 已保存在本目录 `上游原文/`（SHA-256 与 URL 见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)）。通报 HTML 行号随网页模板变化，下文按通报内部小节名/表格列名定位。

| 本地原件 | 文档编号 / 发布与修订日期 | 本卡采用的关键原文摘录（按小节定位） |
| --- | --- | --- |
| [ICSA-17-124-01-hikvision.html](上游原文/ICSA-17-124-01-hikvision.html) | CISA ICSA-17-124-01（2017-05-04 修订），Hikvision Cameras | AFFECTED PRODUCTS：`DS-2CD2xx2F-I` 影响版本 `V5.2.0 build 140721 to V5.4.0 build 160530`；MITIGATION：「Hikvision has released updates to mitigate the improper authentication vulnerability ... **Hikvision has not mitigated the password in configuration file vulnerability**」；同节警告 “grey market” 设备「use unauthorized firmware」，升级可能「converting the camera’s interface back to its original state」且可能无法升级；并指出「models and firmware upgrade procedures may differ between regions」；VULNERABILITY OVERVIEW 记 CWE-260 `CVE-2017-7923`（配置文件口令）。 |
| [HSRC-201703-04-hikvision.html](上游原文/HSRC-201703-04-hikvision.html) | 海康威视 HSRC-201703-04，2017-03-10 初发、2017-03-12 更新 | Affected Software Versions and Fixes 表：CVE-2017-7921/7923 影响 `DS-2CD2xx2F-I` `V5.2.0 build 140721 to V5.4.0 build 160530`，Resolved Versions 为 `V5.4.41 build 170310 and later`；`DS-2CD2xx0` 影响至 `V5.4.4 build 161107`，修复 `V5.4.41 build 170309 and later`；Solution：「Update devices with the correct firmware.」 |
| [ICSA-17-124-02-dahua.html](上游原文/ICSA-17-124-02-dahua.html) | CISA ICSA-17-124-02（Dahua DVR/IP Cameras），引大华 DHCC-201703-01 | IMPACT：可获取口令哈希并用哈希绕过认证；VULNERABILITY OVERVIEW：CWE-836（Use of Password Hash Instead of Password for Authentication，`CVE-2017-7927`）与 CWE-260（`CVE-2017-7925`，CVSS v3 9.8）；MITIGATION：Dahua 已发布更新固件，NCCIC/ICS-CERT 首条建议原文「Change default passwords immediately.」，并要求隔离控制网、不暴露互联网；另说明厂商原始通报 11 款后经补充测试扩大受影响型号范围。 |
| [DHCC-SA-202603-001-dahua-nvr.html](上游原文/DHCC-SA-202603-001-dahua-nvr.html) | 大华 DHCC-SA-202603-001 V1.0（2026-03-18），`CVE-2025-31703` | 描述原文：拥有物理接触的第三方攻击者可通过串口进入受限 shell 并绕过其认证提权（CVSS:4.0 `AV:P` 物理向量，2.4 分）；Versions 列「Build time prior to 3rd March 2026 (not including 3rd March 2026)」，修复包名示例 `DH_NVR2X-4KS3_MultiLang_V4.005.0000000.6.R.260304.zip`，并说明「with a build time after 3rd March 2026 are not affected」（注：原文严格措辞为 after，不含 3 月 3 日当天的边界以厂商支持答复为准）；Note 给出查询路径：`Settings-System Information-Version Information`；Solution 分「Cloud Upgrade」（有云升级能力设备）与大华官网 Download Center / 当地技术支持两条通道。 |
| [DHCC-SA-202606-001-dahua-ca.html](上游原文/DHCC-SA-202606-001-dahua-ca.html) | 大华 DHCC-SA-202606-001 V1.0（2026-06-10），`CVE-2026-29114/29115/29116` | `CVE-2026-29114` 原文：攻击者可能获取设备的 CA 根证书，若该 CA 已被客户端信任，攻击者可签发受这些客户端信任的伪造证书并破坏证书信任链（客户端证书信任链风险）；`29114`/`29115`/`29116` 分别以 Build Time 2026-04-15、2026-03-26 为界，且 29115/29116 涉及型号含 IPC、SD、NVR、XVR、EVS、VTO、VTH 等；查询路径写明 `(setting-systeminfo-version)`；同样区分 Cloud Upgrade 与官网下载/技术支持升级。 |

### 2.2 公开版本差异：为什么不能只看一个「V 主版本号」

1. **主版本相同、Build 号与修复状态不同**：HSRC 表格中 `DS-2CD2xx0` 受影响上界为 `V5.4.4 build 161107`，修复版却是 `V5.4.41`（`build 170309`）——主版本数字 `5.4.4` 与 `5.4.41` 肉眼易混淆，必须连 `build` 六位数日期串一起比较；同为 `V5.4.41`，不同系列的 build 后缀（`170309` 与 `170310`）也不同。
2. **NVD CPE 区间边界字段混用，扁平解析会误判**：
   - [NVD-CVE-2021-36260.json](上游原文/NVD-CVE-2021-36260.json)（海康威视部分产品 Web 服务器命令注入，`published=2021-09-22`）：305 条 `*_firmware` `cpeMatch` 中 `versionEndExcluding` 非空者为 **0 条**；部分 NVR 型号写为闭区间上界 `versionEndIncluding`，如 `ds-7608ni-k1/8p/4g_firmware` 为 `versionStartIncluding=4.30.210`、`versionEndIncluding=4.31.000`，`ds-7104ni-q1_firmware` 为 `versionStartIncluding=4.30.300`、`versionEndIncluding=4.31.100`；而大量 IPC 固件条目版本字段为 `*`（ANY），只靠 CPE 型号清单或另附厂商列表判断。只按 `versionEndExcluding` 写核对脚本会漏掉全部闭区间型号。
   - [NVD-CVE-2021-33045.json](上游原文/NVD-CVE-2021-33045.json)（大华部分产品登录身份认证绕过，`published=2021-09-15`）：`configurations` 含 **19 个独立配置组**，每组内固件节点 `vulnerable=true`、硬件节点 `vulnerable=false`。如 `nvr-1xxx_firmware` 上界 `versionEndExcluding=4.001.0000005.1.r.210709`，而 `xvr-4x04_firmware` 同时存在版本字段为 `-`（CPE 2.3 的 N/A，不是通配符 `*`）与 `versionEndExcluding=4.001.0000001.1.r.210709` 的两个独立配置组。若把不同配置组的 CPE 扁平合并成「所有版本或并集」，会得出错误结论。
   - [NVD-CVE-2023-28811.json](上游原文/NVD-CVE-2023-28811.json)（海康威视 NVR/DVR 密码找回功能缓冲区溢出，`published=2023-11-23`，描述明确攻击者须在同一 LAN 发送特制数据包导致设备故障）：多款 `NVR-*` 与 `DS-*ni-q*` 型号 `versionEndExcluding` 为 `4.1.60`（不含 `4.1.60`），最后一条 `dvr_firmware` 也以 `4.1.60` 为界。因此「同一固件大版本 4.1.x 的 IPC 与 NVR」不能套用同一版本判据。
3. **地区版本、渠道固件与串口/物理面边界**：ICSA-17-124-01 明确指出授权渠道与海康国内型号固件升级流程不同、灰色渠道设备使用非官方固件且升级可能回退界面或无法升级；DHCC-SA-202603-001 是物理串口受限 shell 绕过（`AV:P`），网络可达性扫描或 HTTP 状态码都不能证明该问题已消除或存在。核对版本只能作为「是否落入公开受影响区间」的初筛，最终修复结论以厂商对应型号后缀的安全公告与 Release Notes 为准。

### 2.3 默认凭据与凭据等价物边界

- 出厂默认口令普遍存在且厂商要求首登立即更改：ICSA-17-124-02 原文「Change default passwords immediately」。现代固件常强制首登激活并设置强口令（具体激活策略随固件版本变化，写卡时核对），但 NVR 接入的 IPC 可能被批量下发统一口令，运维为兼容老设备也常保留弱口令或共享口令。
- **默认/弱口令不是唯一凭据风险**：CWE-260（配置文件或导出配置中含口令，`CVE-2017-7923`/`CVE-2017-7925`）与 CWE-836（直接把口令哈希当认证凭据，`CVE-2017-7927`）意味着「改过默认口令」也可能因配置导出文件或哈希泄露被绕过。因此本卡**不导出完整 `configManager.cgi` 配置备份文件**，不在审计终端保存或展示口令哈希，只在只读接口返回中核对账户名、角色与是否启用。
- 证书信任也是默认配置的一部分：DHCC-SA-202606-001 说明设备侧 CA 根证书一旦外泄且被客户端加入受信任根证书库，攻击者可签发伪造证书。**审计时绝不把设备根证书导入测试机或生产机的「受信任的根证书颁发机构」存储**，只在隔离进程内记录证书指纹与有效期。

### 2.4 P2P 云与固件更新边界（含未取得原文说明）

- **P2P/云私有协议原文未取得**：海康威视萤石云/ISUP、大华乐橙云/P2P 的内部私有穿透、注册与中继协议未公开完整官方规范文本，本批**上游原文未取得（厂商未公开完整私有协议规范）**。因此本文不编造 P2P 固定端口号、报文魔数或加密算法细节。
- **已核实的云相关公开事实**：大华两份 2026 通报的 Solution 明确列出 Cloud Upgrade 通道（有云升级能力的设备可经云升级获取修复版本，无云升级能力走官网下载中心或当地技术支持）；`CVE-2026-29114` 设备 CA 信任链问题会影响客户端对设备证书与 HTTPS 服务的信任判断。P2P 远程查看本身要求设备主动向外发起并保持出向连接（打洞失败走云端中继），这绕过了「入站 554/80 未映射公网就安全」的朴素假设——核对 P2P 是否开启应查设备本地页面/离线配置导出中的开关状态与绑定状态，并在出口防火墙/DNS 日志中观察设备 VLAN 的出向长连接目的地址（`<DOMAIN>`、目的 IP 与流量方向），而不是主动连接厂商 P2P 服务器探测设备。
- **固件更新信任边界**：升级不在本卡执行范围内。核对「固件是否可更新/已修复」时，必须同时核对：(a) 精确型号与硬件版本（含 `/4P`、`/8P`、`/16P`、地区后缀）；(b) 当前 Build Time 与固件包 `.R.YYMMDD` 标识（`.R.260304` 只是包名构建标识线索，不能替代页面 Build Time）；(c) 是否来自官方渠道（非灰色市场第三方固件）；(d) 升级包签名/哈希是否经厂商渠道核验（具体验签机制按型号官方说明写卡时核对）。历史上存在「升级后认证问题修复但配置文件口令问题未修复」（ICSA-17-124-01）的情况，不能把「升过固件」等同于「全部风险关闭」。

## 3. 只读核对命令（逐条独立执行，不并发压测）

执行约定：在测试终端 PowerShell 7 或 Windows PowerShell 5.1 中执行；`<EVID_DIR>` 为测试前创建的本地隔离目录（如 `C:\lab-audit-b45`，位于不接入生产网的测试机）；`curl.exe` 显式调用 Windows 自带 curl 而非 PowerShell 的 `Invoke-WebRequest` 别名；`--user <USER>` 不带 `:口令`，由 curl 交互式提示输入口令，避免口令进入命令行历史与进程列表。每条命令执行后记录 `$LASTEXITCODE`（curl 退出码）与 `-w` 输出的 HTTP 状态码。

`curl.exe --digest --user <USER> -sS -o <EVID_DIR>\onvif_devinfo.xml -w "%{http_code}" -H "Content-Type: application/soap+xml; charset=utf-8" --data-binary "@<EVID_DIR>\get_devinfo.xml" "http://<TARGET_IP>:<HTTP_PORT>/onvif/device_service"`
条件：设备已开启 ONVIF 且测试账户在 ONVIF 用户表或设备用户表中有效（部分固件 ONVIF 用户独立于 Web 用户）时使用；Digest 失败时服务端可能返回 401。
作用：POST 标准只读 `GetDeviceInformation` 到 `onvif/device_service`，获取型号与固件版本字符串，用于与通报版本比对；不修改任何配置。

`curl.exe --digest --user <USER> --cacert <CA_CERT_FILE> -sS -o <EVID_DIR>\onvif_https_devinfo.xml -w "%{http_code}" -H "Content-Type: application/soap+xml; charset=utf-8" --data-binary "@<EVID_DIR>\get_devinfo.xml" "https://<TARGET_IP>:<HTTPS_PORT>/onvif/device_service"`
条件：设备已配置受控 CA 签发的 HTTPS 证书、且 `<CA_CERT_FILE>` 为测试机构自建 CA 证书文件时使用。
作用：通过 HTTPS 只读查询设备信息并用指定 CA 验证服务端证书，避免明文口令摘要与固件信息在链路上被嗅探；不使用 `-k` 跳过校验作为常规结论。

`curl.exe --digest --user <USER> -sS -o <EVID_DIR>\isapi_deviceinfo.xml -w "%{http_code}" "http://<TARGET_IP>:<HTTP_PORT>/ISAPI/System/deviceInfo"`
条件：目标为海康威视 IPC/NVR 且固件支持 ISAPI（具体路径与权限以对应型号 ISAPI 手册核对）时使用。
作用：只读获取海康设备型号、`firmwareVersion`、`firmwareReleasedDate`、序列号与硬件版本，补充 ONVIF 不返回的 `firmwareReleasedDate` 字段。

`curl.exe --digest --user <USER> -sS -o <EVID_DIR>\isapi_users.xml -w "%{http_code}" "http://<TARGET_IP>:<HTTP_PORT>/ISAPI/Security/users"`
条件：仅由已授权管理员测试账户执行，且确认接口支持只读 GET（ISAPI 用户管理同路径也支持写操作，但本卡只发 GET）。
作用：只读列出本地账户条目用于与测试前基线比对是否有新增账户；输出 XML 可能含敏感字段，归档后不外发、不复制口令哈希，报告中只保留 `<USER>`、角色与启用状态。

`curl.exe --digest --user <USER> -sS -o <EVID_DIR>\dahua_sysinfo.txt -w "%{http_code}" "http://<TARGET_IP>:<HTTP_PORT>/cgi-bin/magicBox.cgi?action=getSystemInfo"`
条件：目标为大华 IPC/NVR 且固件开放 `magicBox.cgi` 只读查询（不同固件开放字段不同，写卡时核对）时使用。
作用：只读返回 `systemInfo` 键值对（常含设备型号、软件版本等字段），与大华 Web 页面 `Settings-System Information-Version Information` 的 Build Time 交叉核对。

`curl.exe --digest --user <USER> -sS -o <EVID_DIR>\dahua_devtype.txt -w "%{http_code}" "http://<TARGET_IP>:<HTTP_PORT>/cgi-bin/magicBox.cgi?action=getDeviceType"`
条件：需要单独核对大华精确设备型号字符串时使用；同样只发 GET。
作用：读取 `deviceType` 返回值以区分相近型号（如含 `/4P`、`/8P` 或地区后缀变体），防止拿错型号套用通报区间。

`$c = New-Object Net.Sockets.TcpClient("<TARGET_IP>", <HTTPS_PORT>); $s = New-Object Net.Security.SslStream($c.GetStream(), $false, { param($a,$b,$ch,$e) return $true }); try { $s.AuthenticateAsClient("<TARGET_IP>"); $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($s.RemoteCertificate); $cert | Select-Object Subject,Issuer,NotBefore,NotAfter,Thumbprint | Format-List } finally { $s.Dispose(); $c.Close() }`
条件：核对 HTTPS 证书是否为默认自签/共享证书、是否过期以及颁发者时在本机 PowerShell 执行。
作用：`SslStream` 校验回调只用于读取对端公证书而不抛链错误，脚本仅输出 `Subject/Issuer/NotBefore/NotAfter/Thumbprint`（证书指纹）供与基线比对，**不把证书安装到系统信任库**；若返回自签且多设备 `Thumbprint` 相同，记为证书唯一性缺口。

`$cve = Get-Content <NVD_JSON_FILE> -Raw | ConvertFrom-Json; foreach ($g in $cve.vulnerabilities[0].cve.configurations) { foreach ($n in $g.nodes) { $n.cpeMatch | Where-Object { $_.vulnerable -and $_.criteria -like '*firmware*' } | Select-Object @{n='Group';e={$g.nodes.Count}}, criteria, versionStartIncluding, versionStartExcluding, versionEndExcluding, versionEndIncluding, @{n='VersionField';e={$_.criteria.Split(':')[5]}} } } | Format-Table -AutoSize`
条件：离线核对本卡 `上游原文/` 下任意 NVD JSON（`<NVD_JSON_FILE>` 取本地文件路径）时使用，不访问外网 NVD API。
作用：按 `configurations` 分组输出 `vulnerable=true` 的固件 CPE 及四种起止边界字段与版本字段原值，避免漏掉 `versionEndIncluding` 闭区间或混淆 `-` 与 `*`。

`Get-FileHash -Algorithm SHA256 <FIRMWARE_FILE> | Format-List; [regex]::Matches((Split-Path <FIRMWARE_FILE> -Leaf), 'V\d+\.\d+\.\d+\.\d+\.R\.\d{6}') | ForEach-Object { $_.Value }`
条件：仅对已下载到隔离介质的厂商官方固件包做**离线**哈希与命名核对（不执行升级）时使用。
作用：计算固件包 SHA-256 供与厂商公布值核对，并从 `DH_..._V4.005.0000000.6.R.260304.zip` 类文件名提取 `V主版本.R.YYMMDD` 标识；识别到该标识仅作线索，不直接判定设备内运行固件版本。

P2P/云开关与出向连接核对（只读、离线或经管理网日志平台）：在隔离测试台上由管理员登录设备 Web 页面查看 P2P/云平台接入开关、绑定状态与 Cloud Upgrade 开关截图（截图隐去 SN 二维码与设备验证码，统一打码为 `<SERIAL_MASKED>`）；同时只读导出测试期间隔离出口防火墙与 DNS 解析日志，过滤源地址为 `<TARGET_IP>` 的出向会话。不直接运行厂商 P2P 客户端连接真实云服务。

## 4. 检测观测与核对清单

下表同时给出「审计动作本身会被设备/网络记录为什么」与「审计中应发现的风险信号」。本卡未在真实设备或隔离靶场运行上述命令，不声称实测命中；所有字段名按通用口径列出，厂商私有字段写卡时核对。

| 信号 | 日志/事件字段与观测位置 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 非白名单来源 IP 反复请求 ONVIF/CGI/ISAPI 或产生 401/403 | Web/ONVIF 访问日志（`client_ip`、`method`、`uri`、`status_code`、`user_agent`、`username`）、设备本地登录/操作日志（如大华/海康 `login_failed`、`logout`、IP 地址字段）；Zeek `http.log` `status_code`、`uri`、`host`、`id.orig_h` | 本卡只读审计、VMS/NVR 定时状态轮询、Zabbix/PRTG 等监控探针都会产生合法 GET/POST；须以「隔离测试 VLAN + 维护工单时间窗 + 源 IP 白名单」收敛，非白名单源才是重点 | T1078 |
| 账户列表出现测试前基线外的账户或角色提升 | 测试前后 `isapi_users.xml` / Web 账户页导出差异；设备审计日志 `add_user`、`modify_user`、`user_password_changed`（事件名按厂商写卡时核对） | NVR 接入新摄像机时自动同步 IPC 账户、厂商运维远程支持会新增临时账户；比对须扣除已批准工单账号 | T1078 |
| 设备或 NVR 向非批准外部地址发起 P2P/云长连接或云升级连接 | 出口防火墙会话日志（源 `<TARGET_IP>`、目的 IP、目的端口、连接时长、上下行字节数）、DNS 查询日志（`query_name`、解析结果 IP）、代理日志 | 已批准的 P2P 远程运维、NTP、云升级本身产生出向流量；海康/大华国内与海外云服务域名不同，须用现场批准的目的域白名单，不把所有外联一律判异常 | 写卡时核对 |
| 证书为默认自签、多设备相同指纹或设备 CA 根证书被导入客户端受信根库 | 本卡 `SslStream` 输出 `Subject`/`Issuer`/`Thumbprint`；Windows 证书存储只读枚举（核对是否出现设备品牌自签根证书）；NVD 日志/浏览器证书错误日志 | 实验室封闭环境内自签证书属常见现状；风险在于「共享私钥/CA 根被导入信任库」或跨不可信网段使用 HTTPS 而误信证书 | T1552.001 |
| 使用 HTTP 明文 Digest 拉取配置或下载含口令配置备份 | 抓包 HTTP `Authorization: Digest` 与响应状态、URL 是否指向配置导出类路径（审计仅记录路径存在性）；Web 访问日志大响应字节数 | 老固件只支持 HTTP Digest 属兼容性限制；本卡刻意不调用配置导出接口，若日志出现配置导出请求应先核对是否为运维合法备份工单 | T1552.001 |
| 固件版本落入受影响区间且暴露面超出预期 | 台账字段 `model`、`hardware_version`、`firmware_version`、`build_time` 与离线 NVD 比对输出；防火墙入站 NAT/端口映射表 | CPE 的 `-`/`*` 与多配置组并集容易误报受影响；厂商修复版 build 号跨系列不同，必须人工复核型号后缀与 Release Notes | 写卡时核对 |

核对清单：
- [ ] 设备为自有或书面授权；网线接入隔离 VLAN，确认无到生产视频网与互联网的默认路由。
- [ ] 已保存测试前账户清单（仅用户名/角色/启用状态）、HTTP/HTTPS/RTSP/ONVIF 端口与 P2P/云开关状态基线。
- [ ] 每条命令均为 GET 或只读 SOAP 方法（`GetDeviceInformation`），未发送 `setConfig`、用户写接口或固件升级请求。
- [ ] 未把 `<PASS>` 写在命令行参数中（用 `curl --user <USER>` 交互输入），未把口令、哈希、SN 二维码写入报告。
- [ ] 未将设备自签 CA/根证书导入系统或浏览器信任库；`<CA_CERT_FILE>` 用完按测试介质策略清理。
- [ ] 未仅凭 `versionEndExcluding` 或单一主版本号下结论；Build Time 已与 Web 页面 `setting-systeminfo-version` 交叉核对。

## 5. 测试后账户与网络设置恢复核对

本卡命令设计上不改配置，但浏览器登录、厂商工具连接或测试网络接入本身可能留下会话、DHCP/ARP 与临时防火墙状态。测试结束必须逐项核对并恢复（恢复操作本身属于网络/账户状态变更，由现场授权管理员在隔离环境执行）：

| 恢复项 | 测试前基线 | 测试后核对与恢复动作 | 验收判据 |
| --- | --- | --- | --- |
| 账户与口令 | 基线账户名列表、角色、启用状态 | 重新 GET `/ISAPI/Security/users` 或查看 Web 账户页与基线逐项比对；若审计中因验证流程临时改过口令（本卡不要求改密），由管理员通过官方 Web 界面改回原受控口令或按基线恢复 | 无新增/禁用账户、无角色变化；报告中无口令明文 |
| 活跃会话与临时令牌 | 测试前无测试终端会话 | 在 Web 界面点击正常注销退出所有测试会话；清理测试浏览器 Cookie 与保存的密码 | 设备在线会话列表不含测试终端 IP |
| 网络端口与服务开关 | HTTP/HTTPS/RTSP/ONVIF 端口与启用状态 | 在 Web `网络/端口/服务` 页只读核对端口值与开关与基线一致；若测试中为临时开启 ONVIF/HTTPS，由授权管理员改回基线状态 | 端口与开关逐项等于基线，无新增 UPnP 映射 |
| P2P/云与 NTP 设置 | P2P/云开关、绑定状态、NTP 服务器地址 | 核对 P2P 开关与云绑定状态未被客户端工具改变；NTP 服务器未被厂商工具改写 | 开关与服务器地址与基线一致 |
| 测试网络与防火墙临时规则 | 隔离 VLAN ACL、无临时端口映射 | 撤掉为测试临时加的交换机端口放行、测试终端静态路由或 NAT 映射；恢复测试交换机端口原 VLAN；断开测试设备与实验交换机的临时跳线 | 隔离设备恢复测试前存放/运行网络状态；出口防火墙无本卡遗留放行条目 |
| 证据与介质清理 | `<EVID_DIR>` 清单 | 核对导出的 XML/TXT 不含口令哈希或明文 SN 二维码；将需归档证据移入授权加密介质并登记，删除测试机非归档副本 | 交接记录写明保留文件清单、SHA-256 与删除确认 |

## 6. 预期输出与失败分支

- 正常只读成功：`curl.exe` 退出码 `0`，`-w` 输出 `200`；`onvif_devinfo.xml` 含 `Manufacturer`/`Model`/`FirmwareVersion`/`SerialNumber` 标签；`dahua_sysinfo.txt` 含 `key=value` 行（如型号/版本字段）。表示「读取成功」，**不代表漏洞不存在或固件已修复**。
- 鉴权或权限失败：HTTP `401`（Digest 用户名/口令错、ONVIF 独立用户表未建或账户无 ONVIF 权限）、`403`（已认证但角色不足，如非管理员读 `/ISAPI/Security/users`）；curl 退出码仍为 `0`（HTTP 层完成），脚本必须同时判断 HTTP 状态码，不能把 `curl rc=0` 当认证通过。结论记为「未核实（权限不足）」，不反复重试口令以免触发设备登录锁定。
- 网络与路径失败：`curl` 退出码 `7`（连接被拒/目标不可达）或 `28`（超时）；HTTP `404` 表示该固件未开放对应 CGI/ISAPI 路径或 ONVIF service URL 前缀不同（如厂商自定义路径，可用 ONVIF `GetCapabilities` 返回的 `XAddr` 路径核对，见 [ONVIF 机制文档](../机制与源码拆解-ONVIF与RTSP.md) 2.1 节）。处理：查台账端口与开关，不扫描 1–65535 端口。
- 离线 NVD 核对空结果：过滤后表格为空可能是 `criteria` 命名不含 `firmware` 或 `nodes` 嵌套 `children`（CPE 复杂嵌套组在本批 3 份 JSON 中未出现，换其他 CVE JSON 时需先检查 `$cve.vulnerabilities[0].cve.configurations` 结构），空结果不能判为「无受影响产品」。
- 停止条件：设备画面卡顿、录像写入异常、触发登录锁定或防拆告警、测试链路意外连通生产视频网时立即停止请求并恢复隔离连接。

## 7. 来源与许可

- **本地官方通报 HTML（独立归档，不并入自写 MIT 内容）**：
  - CISA ICSA-17-124-01（Hikvision Cameras，2017-05-04 修订），<https://www.cisa.gov/news-events/ics-advisories/icsa-17-124-01>，库内 [ICSA-17-124-01-hikvision.html](上游原文/ICSA-17-124-01-hikvision.html)；取得时间 2026-12-24；美国政府公开通报（页内第三方商标归原主），无源码 commit。
  - CISA ICSA-17-124-02（Dahua DVR/IP Cameras，引大华 DHCC-201703-01），<https://www.cisa.gov/news-events/ics-advisories/icsa-17-124-02>，库内 [ICSA-17-124-02-dahua.html](上游原文/ICSA-17-124-02-dahua.html)；取得 2026-12-24；许可同上。
  - Hikvision Security Response Center HSRC-201703-04（CVE-2017-7921/7923），页面 canonical <https://www.hikvision.com/en/support/cybersecurity/security-advisory/security-notification--privilege-escalating-vulnerability-in-cer/>，库内 [HSRC-201703-04-hikvision.html](上游原文/HSRC-201703-04-hikvision.html)；取得 2026-12-24；海康威视 All Rights Reserved，独立归档。
  - Dahua PSIRT DHCC-SA-202603-001 V1.0（`CVE-2025-31703`，2026-03-18），实际抓取 URL <https://www.dahuatech.com/about-dahua/trust-center/dahua-psirt/security-advisory-%E2%80%93-vulnerability-found-in-dahua-nvr-xvr-device>，库内 [DHCC-SA-202603-001-dahua-nvr.html](上游原文/DHCC-SA-202603-001-dahua-nvr.html)；取得 2026-12-24；大华股份 All Rights Reserved，独立归档。
  - Dahua PSIRT DHCC-SA-202606-001 V1.0（`CVE-2026-29114/29115/29116`，2026-06-10），实际抓取 URL 见 [上游原文/README.md](上游原文/README.md)，库内 [DHCC-SA-202606-001-dahua-ca.html](上游原文/DHCC-SA-202606-001-dahua-ca.html)；取得 2026-12-24；大华股份 All Rights Reserved，独立归档。
- **NVD 来源报告 JSON（来源报告，独立归档）**：NIST NVD CVE 2.0 API `<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2021-36260>`、`<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2021-33045>`、`<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2023-28811>`（见 [上游原文/README.md](上游原文/README.md)），库内 `NVD-CVE-2021-36260.json`、`NVD-CVE-2021-33045.json`、`NVD-CVE-2023-28811.json`；NVD JSON 内 `published` 分别为 2021-09-22、2021-09-15、2023-11-23，`lastModified` 均为 2026-06-17；取得时间 2026-12-24；NVD 数据使用说明见 [上游原文/LICENSE-NOTICE.txt](上游原文/LICENSE-NOTICE.txt)。无源码 commit。
- **上游完整性说明**：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（9 个文件哈希已核对一致）。P2P 私有协议规范与厂商完整 ISAPI/HTTP CGI 接口手册 PDF 本批未取得，相关参数已注明「写卡时核对」；命令语法按 curl 官方 `--digest`/`--user` 参数口径与 OS PowerShell 文档核对（curl MIT 许可，PowerShell 文档 CC BY 4.0），未归档其网页正文。
- **自写许可、适用条件与证据状态**：本文自写部分为项目补写，采用 MIT 许可；ONVIF SOAP 信封遵循 ONVIF 规范引用边界（ONVIF 文档版权与条款见 [ONVIF 机制文档](../机制与源码拆解-ONVIF与RTSP.md) 第 4 节）。仅适用于自有或书面授权设备在隔离环境（不连生产视频网）中的只读核对，测试后必须按第 5 节恢复账户与网络设置；不适用于对第三方设备的主动探测、口令尝试或漏洞验证。证据状态：`来源报告`（通报版本区间与事实摘自上述来源报告；命令行语法为静态核对，未在真实设备执行）。
