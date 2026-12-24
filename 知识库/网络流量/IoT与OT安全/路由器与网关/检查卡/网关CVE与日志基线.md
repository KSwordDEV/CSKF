# SOHO 路由器/网关版本—CVE—前提—补丁—日志字段矩阵与检查卡

适用系统与版本：SOHO 路由器/边缘网关（OpenWrt、厂商定制 Linux 固件、Windows 管理主机）；只读工具 `cat`/`uname`/`opkg`/`dpkg-query`/`rpm`/`ss`/`iptables`/`nft`/`sha256sum`、Windows PowerShell `Get-Package`/`Get-FileHash`/`Get-NetTCPConnection`、`jq` 1.6+ ｜ 权限与前提：自有或已授权网关的只读 shell/管理面导出；离线比对授权资产台账与公开公告清单；不做漏洞验证利用、不扫描第三方设备、不联网拉取厂商固件 ｜ 完整命令：见下文版本盘点、哈希留痕、暴露面核对与台账差集语句 ｜ 预期输出或字段样例：固件版本 `<FIRMWARE_VERSION>`、构建号 `<BUILD_ID>`、镜像哈希 `<SHA256>`、`model`、`vendor`、`cve_id`、`affected_range`、`prerequisite`、`fixed_version`、`log_source`、`log_field` ｜ 失败或空结果判据：`opkg`/`dpkg-query`/`rpm` 不在固件中时改用 `/etc/openwrt_release`/`uname -a`/管理面版本导出；公告清单过期或空表会导致零命中，不可判为「无漏洞」；缺少固件版本与构建号时匹配结果只能标「待核实」｜ 对应事件与日志字段：`<EVENT_ID>`=`login_success`/`login_failed`/`config_change`/`mgmt_http_request`/`soap_action`/`sysupgrade`/`wan_connection`/`dns_query`；字段 `ts`、`src_ip`、`dst_ip`、`method`、`uri`、`SOAPACTION`、`status_code`、`user`、`result`、`firmware_version`、`build_id`、`cve_id`、`fixed_version`、`log_source`；`<LOG_PATH>`、`<EVENT_ID>`（写卡时核对）｜ 来源与许可：NVD 公开漏洞数据库、厂商安全公告与 CISA 已知被利用漏洞目录口径，取得时间 2026-12-24；NVD 数据为美国政府公共领域作品，厂商公告按各自条款，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-018`，补 R-AUDIT-35 的消费设备侧；与 [网关映射与本地解析.md](../网关映射与本地解析.md)（B-DEEP-017）和 [OpenWrt管理面与更新校验/只读检查卡.md](../OpenWrt管理面与更新校验/只读检查卡.md)（B-DEEP-016）衔接。

## 适用系统与版本

- 本卡给出**版本—CVE—前提—补丁—日志字段矩阵模板与公开公告方向示例**，不保存利用步骤或 PoC。矩阵中的 CVE 编号仅用于说明公开公告口径，具体受影响型号、版本区间、认证前提与修复版本**必须以 NVD 与厂商公告原文逐项核对（写卡时核对）**，不得据本卡直接下「已修复/受影响」结论。
- SOHO 网关常见暴露面：WAN 侧管理 HTTP/HTTPS、SSH、UPnP IGD（1900/描述与控制 URL）、NAT-PMP/PCP（UDP 5351）、TR-069/厂商云代理、DNS/DHCP 服务（53/67/68）与固件更新通道。
- 蓝队判定顺序：先确认资产型号/固件版本/构建号与哈希 → 再按厂商公告与 NVD 匹配 CVE 与利用前提（是否需认证、是否仅 WAN 侧、是否需特定配置） → 再核对实际暴露面与日志字段是否可观测 → 最后形成补丁/缓解/监测项。

## 权限与前提

- 占位符：`<DEVICE_MODEL>`、`<FIRMWARE_VERSION>`、`<BUILD_ID>`、`<IMAGE_FILE>`、`<CONFIG_PATH>`、`<LOG_PATH>`、`<ADVISORY_CSV>`、`<INVENTORY_JSON>`、`<EVENT_ID>`、`<CVE_ID>`、`<ROUTER_IP>`。
- 只读边界：不执行漏洞验证、不尝试默认口令、不下载或刷写固件、不主动探测公网资产；离线公告清单由授权维护人员整理，示例行全部为合成或占位值。
- 示例地址仅用 `192.0.2.0/24` 与 `127.0.0.1`，不含真实设备序列号或凭据。

## 完整命令

```bash
# 0) 固件版本、组件与镜像哈希留痕（只读）
cat /etc/openwrt_release 2>/dev/null
uname -a
opkg list-installed 2>/dev/null | grep -iE 'upnp|dnsmasq|dropbear|uhttpd|openssl|mbedtls|busybox' > <LOG_PATH>
dpkg-query -W -f='${Package} ${Version}\n' 2>/dev/null | grep -iE 'dnsmasq|miniupnpd|openssl' >> <LOG_PATH>
rpm -qa 2>/dev/null | grep -iE 'dnsmasq|openssl|kernel' >> <LOG_PATH>
sha256sum <IMAGE_FILE> 2>/dev/null

# 1) 暴露面核对：监听地址与 NAT/过滤规则（只读）
ss -lntup 2>/dev/null || netstat -lntup 2>/dev/null
iptables -t nat -S 2>/dev/null | head -60
nft list ruleset 2>/dev/null | grep -iE 'dnat|masquerade|input|forward' | head -40
grep -nE 'option (enabled|enable|externalif|lanif|port|username|password)' /etc/config/upnp /etc/config/dropbear /etc/config/uhttpd 2>/dev/null

# 2) 日志基线抽样（只读；具体日志器与保留期按设备核对）
logread 2>/dev/null | grep -iE 'luci:|failed login|accepted login|sysupgrade|dnsmasq|upnp|kernel:' | tail -100 > <LOG_PATH>
```

参数就地说明：`opkg list-installed`/`dpkg-query`/`rpm -qa` 按固件包管理器择一使用，输出组件版本用于离线匹配；`ss -lntup` 区分 `0.0.0.0` 与管理网段监听；`iptables -t nat -S`/`nft list ruleset` 只读列规则，确认 WAN 侧映射与输入策略；不调用任何主动探测工具。

```bash
# 3) 离线台账与公开公告清单差集（示例：JSON 资产 × CSV 公告，均来自授权本地文件）
jq -r '[.model, .vendor, .firmware_version, .build_id, .firmware_sha256] | @tsv' <INVENTORY_JSON> > <LOG_PATH>.inventory
awk -F',' 'NR>1 && $1!="" {print $1"\t"$2"\t"$3"\t"$4"\t"$5"\t"$6}' <ADVISORY_CSV> > <LOG_PATH>.advisories
# 示例判据：按型号精确匹配并输出待人工核对的公告行（不自动判定可利用性）
while IFS=$'\t' read -r model vendor ver build hash; do
  awk -F'\t' -v m="$model" '$1==m {print m"\t"$2"\t"$3"\t"$4"\t"$5"\t"$6}' <LOG_PATH>.advisories
done < <LOG_PATH>.inventory | sort -u > <LOG_PATH>
```

参数就地说明：`jq -r` 与 `awk` 仅对本地授权台账和公告清单做字段归一；`sort -u` 去重；结果只是「待人工核对」清单，需按公告原文确认版本区间、前置条件与修复版本，不能自动等同于可利用。

```powershell
# 4) Windows NVR/网关管理主机只读版本与端口核对
Get-ComputerInfo | Select-Object CsManufacturer, CsModel, OsName, OsVersion
Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
  Where-Object { $_.DisplayName -match 'router|gateway|nvr|vpn|openssl' } |
  Select-Object DisplayName, DisplayVersion, Publisher
Get-NetTCPConnection -State Listen | Select-Object LocalAddress, LocalPort, OwningProcess
Get-FileHash -Algorithm SHA256 '<IMAGE_FILE>' | Select-Object Algorithm, Hash, Path
```

参数就地说明：`Get-ItemProperty` 读取卸载注册表键获取已安装软件版本，不调用 `Win32_Product`（该类会触发 MSI 修复写入）；`Get-NetTCPConnection -State Listen` 与 `Get-FileHash` 只读列监听与镜像哈希。

## 预期输出或字段样例

版本—CVE—前提—补丁—日志字段矩阵模板与公开公告方向示例（示例 CVE 编号仅作口径说明，版本区间与修复版本**写卡时核对**）：

| 厂商/系列（示例） | 受影响范围（写卡时核对） | 公告/CVE 方向 | 利用前提（核对项） | 补丁/缓解（核对项） | 对应日志字段 |
| --- | --- | --- | --- | --- | --- |
| `<VENDOR_A>` / `<MODEL_A>` | `<AFFECTED_RANGE>` | `<CVE_ID>`（公开公告索引，示例：MikroTik RouterOS Winbox 任意文件读取 CVE-2018-14847） | 是否仅 Winbox 服务可达、是否需认证、暴露接口 | 升级至公告修复版本；限制 Winbox 来源网段 | `src_ip`、`dst_port`、`user`、`action`、`result`、`firmware_version` |
| `<VENDOR_B>` / `<MODEL_B>` | `<AFFECTED_RANGE>` | `<CVE_ID>`（示例：TP-Link Archer AX21 命令注入 CVE-2023-1389） | 是否需 WAN/管理面 HTTP 可达、是否需特定路径与区域设置 | 升级厂商固件、关闭 WAN 侧管理 HTTP | `method`、`uri`、`status_code`、`src_ip`、`user_agent` |
| `<VENDOR_C>` / `<MODEL_C>` | `<AFFECTED_RANGE>` | `<CVE_ID>`（示例：Zyxel 防火墙/网关 `setWAN` 命令注入 CVE-2022-30525） | 是否需 HTTPS 管理面暴露到 WAN、是否需特定端点 | 升级 ZLD 修复版本、限制 WAN 管理访问 | `method`、`uri`、`SOAPACTION`、`status_code`、`src_ip` |
| `<VENDOR_X>` / `<MODEL_X>` | `<AFFECTED_RANGE>` | `<CVE_ID>`（占位行，由授权公告清单填入） | `<PREREQUISITE>`（认证/接口/配置开关） | `<FIXED_VERSION>` / 临时缓解 | `<LOG_SOURCE>`、`<LOG_FIELD>` |

资产台账合成行：`model=<DEVICE_MODEL>, vendor=<VENDOR>, firmware_version=<FIRMWARE_VERSION>, build_id=<BUILD_ID>, firmware_sha256=<SHA256>, mgmt_exposure=lan_only, upnp_enabled=false`。日志合成样例：`ts=2026-12-24T10:00:00Z, src_ip=192.0.2.45, method=POST, uri=/<PATH>, status_code=401, user=<USER>, result=denied, firmware_version=<FIRMWARE_VERSION>`。

## 失败或空结果判据

- `/etc/openwrt_release` 与包管理器均不可用：改用管理面只读导出的「系统信息/固件版本」；无法确认型号与构建号时矩阵匹配结果一律标「待核实」，不做补丁结论。
- 公告清单为空或过期：零命中仅表示本地清单未覆盖，不等于无漏洞；记录清单版本与取得日期并更新后再判。
- 公告影响版本区间与设备实际构建号口径不一致（厂商定制版本、区域分支）：以厂商公告与构建号说明为准，必要时联系厂商确认；不按版本号字符串大小自行推断。
- 日志为空：网关常默认不持久化 HTTP/WAN 侧详细访问日志，且 syslog 缓冲区有限；空日志不能推断「无探测」，需先配置集中日志或只读镜像端口采集（变更需走审批）。
- 只看 CVE 不看利用前提：同一 CVE 在「仅 LAN 管理面」与「WAN 管理面暴露」下风险等级完全不同；矩阵必须保留前提列。
- 补丁版本号与公告不一致：核对固件哈希、产物签名与厂商公告；避免刷入非官方镜像。ATT&CK ID 写卡时核对。

## 对应事件与日志字段

| 数据源 | `<EVENT_ID>` 与字段 | 蓝队用途与前提 |
| --- | --- | --- |
| 资产与固件台账 | `model`、`vendor`、`firmware_version`、`build_id`、`firmware_sha256`、`mgmt_exposure`、`upnp_enabled` | 版本—CVE 匹配输入；需定期盘点与哈希留痕 |
| 管理面日志 | `login_success`/`login_failed`：`ts`、`src_ip`、`user`、`result` | 识别管理口登录失败聚集与非预期来源；需开启管理面审计 |
| HTTP/SOAP 访问日志 | `mgmt_http_request`/`soap_action`：`method`、`uri`、`SOAPACTION`、`status_code`、`src_ip`、`user_agent` | 关联公告中涉及的端点与参数是否存在探测痕迹；审计日志需留存 |
| 系统与更新日志 | `sysupgrade`、`config_change`、`wan_connection`、`dns_query`：`firmware_version`、`result`、`config_file`、`src_ip`、`query_name` | 关联补丁部署、配置变更与异常重启；需 syslog 持久化 |

告警方向：台账命中高优先级公告且实际暴露面满足公告前提；固件版本/哈希与基线不符；非维护窗口 `sysupgrade` 或管理面配置变更；WAN 侧管理端点出现 401/404/400 聚集与异常 `SOAPACTION`。ATT&CK ID 写卡时核对。

## 来源与许可

- 来源 1：NVD（National Vulnerability Database，<https://nvd.nist.gov/>，美国政府公共领域数据）与 CISA Known Exploited Vulnerabilities Catalog（<https://www.cisa.gov/known-exploited-vulnerabilities-catalog>，公共领域）作为公告索引口径。
- 来源 2：厂商安全公告示例口径：MikroTik（<https://mikrotik.com/security>）、TP-Link（<https://www.tp-link.com/us/support/security-advisory/>）、Zyxel（<https://www.zyxel.com/global/en/support/security-advisories>）；具体 CVE 编号（CVE-2018-14847、CVE-2023-1389、CVE-2022-30525）仅作公开公告索引示例，受影响版本、认证前提与修复版本以公告原文与 NVD 记录为准。
- 来源 3：OpenWrt 24.10 与 BusyBox、Linux `ss`/`iptables`/`nft`/`jq`、Microsoft PowerShell 只读命令手册。取得时间：2026-12-24。
- 许可：NVD/CISA 数据为美国政府公共领域作品；厂商公告与各工具按各自许可独立适用，不并入自写 MIT 内容；本卡项目补写部分 MIT。
- 适用条件：仅用于自有或已授权 SOHO 网关的只读版本/暴露面盘点与离线公告对账；不执行漏洞利用、默认口令测试、公网扫描或未授权固件刷写；公告字段与版本范围写卡时核对。
- 证据状态：文档核对。未逐条读取上述公告原文、未建立公告 CSV、未在真实设备运行盘点命令或验证日志字段；矩阵示例行与输出均为合成/占位值，实际判定须现场核对。

## 证据状态

证据状态：文档核对。矩阵为离线公告对账模板与方向示例；未逐条核对公告原文、未建立公告清单、未运行盘点命令或验证日志字段，具体版本与前提写卡时核对。
