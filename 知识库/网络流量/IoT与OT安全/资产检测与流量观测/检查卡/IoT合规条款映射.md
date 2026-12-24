# IoT 合规条款映射与设备侧审计检查卡

适用系统与版本：联网消费级 IoT/摄像头/NVR/网关设备与配套 App/云服务；ETSI EN 303 645 v2.1.1、IEC 62443-4-2:2019、NIST IR 8259A（2020-05）、中国《个人信息保护法》（2021-08-20 通过，2021-11-01 施行）；具体条款号以持有标准/法规原文为准 ｜ 权限与前提：仅授权自有设备与账户，设备只读核对（唯一标识、账号、服务端口、更新与日志配置、视频/个人数据配置）；不读取/导出真实视频内容或个人信息样本，不执行默认口令爆破、不修改设备配置 ｜ 完整命令：见「完整命令」，覆盖设备身份、口令与账号、暴露服务、更新与日志留存、视频配置只读核对 ｜ 预期输出或字段样例：`/etc/machine-id` 或设备序列号占位、`passwd -S` 账号状态、`ss -lntup` 监听清单、`journalctl --disk-usage`、`Storage=`/`MaxRetentionSec=` 配置、配置导出中的隐私/录像字段 ｜ 失败或空结果判据：命令缺失/权限不足/字段不存在按“无法核对”记录；不能凭未读到字段判定合规；配置导出失败或加密时需厂商文档与人工核查 ｜ 对应事件与日志字段：设备系统日志（`<LOG_PATH>`）、账号与登录日志、Web/ONVIF 管理访问日志、App/云侧账号与数据导出日志（`<CLOUD_AUDIT_LOG>`）、Windows 事件日志（4624/4625/4688/1102）与日志保留字段 ｜ 来源与许可：ETSI EN 303 645 v2.1.1、IEC 62443-4-2:2019、NISTIR 8259A、全国人大《个人信息保护法》公开文本、设备厂商公开安全文档；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用系统与版本

- 本卡把四类公开要求映射为设备身份、默认口令、软件更新、日志留存/删除与视频/个人数据五组审计项，适用于消费级 IoT、网络摄像头、NVR、智能网关及其 App/云侧。
- 标准/法规版本与主题：
  - ETSI EN 303 645 v2.1.1（2020-06）：消费级 IoT 网络安全基线，第 5 章条款主题包括禁止通用默认口令、漏洞报告管理、保持软件更新、安全存储敏感参数、安全通信、最小化暴露面、软件完整性、个人数据保护、抗断电、遥测数据最小化、用户数据删除、易安装维护、输入校验。
  - IEC 62443-4-2:2019：工控组件技术要求（CR 1.x 标识与认证、CR 2.x 使用控制、CR 3.x 系统完整性、CR 4.x 数据保密、CR 5.x 受限数据流、CR 6.x 事件及时响应、CR 7.x 资源可用性）；子条款号与适用安全等级写卡时按持有标准复核。
  - NISTIR 8259A（2020-05）：IoT 设备网络安全能力核心基线六项——设备身份（Device Identity）、设备配置（Device Configuration）、数据保护（Data Protection）、接口逻辑访问（Logical Access to Interfaces）、软件更新（Software Update）、网络安全状态感知（Cybersecurity State Awareness）。
  - 《中华人民共和国个人信息保护法》：公开文本；本卡关注第 17 条（告知）、第 19 条（最小必要与最短保存期限）、第 21 条（委托处理）、第 23 条（向第三方提供）、第 26 条（公共场所图像采集仅用于公共安全并设置显著提示）、第 28–29 条（敏感个人信息与单独同意，含生物识别、身份信息等）、第 47 条（删除）、第 51 条（安全措施）、第 55–56 条（个人信息保护影响评估），具体适用与条文以正式文本为准。
- 本卡只写核验与告警方向，不提供设备默认口令尝试、认证绕过、视频抓取或数据导出操作。与 [OTA 更新审计与合规基线](../../OTA与更新信任/检查卡/更新审计与合规基线.md) 分工：后者偏更新流程与法规/标准对照，本卡偏设备身份、口令、日志留存与视频/个人数据条款。

## 权限与前提

- 核对前先列出资产清单（设备型号、固件版本、管理地址 `<TARGET_IP>`、归属人、网络位置），仅对已授权设备执行只读检查。
- Linux 设备读取 `/etc/shadow` 需要 root；本卡只统计算法与状态，不输出口令哈希内容；Windows/设备 Web 管理面核对使用只读审计账号。
- 不导出真实录像、抓拍图片、人脸/车牌数据；需要核对字段时只记录字段名与配置值类别（例如“人形检测开关=已开启”），使用合成占位符 `<VIDEO_CHANNEL>`、`<STREAM_URL>`、`<TARGET_IP>`。
- 占位符：`<TARGET_IP>`、`<DEVICE_ID>`、`<USER>`、`<IFACE>`、`<CONFIG_JSON>`、`<LOG_PATH>`、`<CLOUD_AUDIT_LOG>`；示例地址只用回环与 RFC 5737 文档网段。

## 完整命令

```bash
# 1) 设备唯一身份与序列号线索（只读）
cat /etc/machine-id 2>/dev/null
cat /sys/class/net/<IFACE>/address 2>/dev/null
tr -d '\0' < /proc/device-tree/serial-number 2>/dev/null
ls -l /etc/ssl/certs 2>/dev/null | head

# 2) 账号与口令基线（仅统计算法/锁定状态，不打印口令哈希）
sudo awk -F: '{print $1, $2 ~ /^\$/ ? "hashed" : ($2 == "" ? "passwordless" : "other")}' /etc/shadow 2>/dev/null | head -40
sudo passwd -S <USER> 2>/dev/null
grep -E '^(PermitRootLogin|PasswordAuthentication|PermitEmptyPasswords)' /etc/ssh/sshd_config 2>/dev/null

# 3) 暴露服务与默认管理口（只读）
ss -lntup 2>/dev/null
netstat -lntup 2>/dev/null | head -40
iptables -S 2>/dev/null | head -50

# 4) 软件更新配置与计划任务
systemctl list-timers --all 2>/dev/null | grep -Ei 'update|upgrade|ota'
opkg list-installed 2>/dev/null | grep -Ei 'openssl|curl|busybox|dropbear'
ls -l /usr/bin/swupdate /usr/bin/rauc /etc/rauc/system.conf 2>/dev/null

# 5) 日志留存与时间同步
journalctl --disk-usage 2>/dev/null
grep -Ei '^(Storage|MaxRetentionSec|MaxFileSec|SystemMaxUse)=' /etc/systemd/journald.conf /etc/systemd/journald.conf.d/*.conf 2>/dev/null
timedatectl 2>/dev/null || date -u

# 6) 设备配置导出中的视频/个人数据与远程访问项（按现场导出的 JSON 字段调整；
#    不导出真实录像或个人信息内容）
jq -r 'paths(scalars) as $p | select(($p|join(".")) | test("privacy|mask|record|rtsp|onvif|ftp|cloud|p2p|user|debug";"i")) | "\($p|join("."))=<REDACTED>"' <CONFIG_JSON> 2>/dev/null | head -80
```

```powershell
# Windows 管理端/录像存储主机：日志保留与账号只读核对
wevtutil gl Security
Get-WinEvent -ListLog Security | Select-Object LogName,MaxSizeInBytes,RecordCount,IsEnabled
Get-LocalUser | Select-Object Name,Enabled,LastLogon
```

参数就地说明：`awk` 只判断 shadow 第二字段是否为哈希/空；`passwd -S` 输出账号是否锁定/口令状态；`ss -lntup` 列出监听端口与进程；`journalctl --disk-usage` 与 `journald.conf` 字段用于核对日志留存；`jq paths` 只列出匹配字段路径并显示 `<REDACTED>`，避免把实际个人数据写入检查记录；`wevtutil gl Security` 查看安全日志大小、保留策略与启用状态。

## 预期输出或字段样例

- 身份：`machine-id` 为 32 位十六进制（合成 `<MACHINE_ID>`）；`serial-number` 为设备序列号占位 `<DEVICE_ID>`；同一型号旧固件跨设备共享默认 `machine-id` 或默认证书属可重复身份问题。
- 账号：`root hashed`、`<USER> hashed`、`<USER2> passwordless`；`passwd -S` 输出 `P <USER> P <DATE> 0 99999 7 -1`（P=已设口令，L=锁定，NP=无口令）；SSH 配置 `PermitRootLogin no`、`PasswordAuthentication no`、`PermitEmptyPasswords no` 为较安全基线。
- 服务：监听清单中出现 `0.0.0.0:<PORT>`（Telnet 23、FTP 21、HTTP 80、RTSP 554、ONVIF 管理端口等）；仅回环 `127.0.0.1` 监听属正常本地服务。
- 日志：`journalctl --disk-usage` 显示当前占用；`Storage=persistent`、`MaxRetentionSec=30day`、`MaxFileSec=1week` 为留存配置样例；若 `Storage=volatile` 则重启丢失，需评估事件追溯能力。
- 配置导出字段样例：`privacy.mask.enabled=true`、`record.plan=<SCHEDULE>`、`rtsp.enabled=false`、`cloud.p2p.enabled=false`、`user.default_admin_changed=true`、`debug.telnet=false`；所有值以 `<REDACTED>` 或合成值记录。
- 日志保留/删除核对样例：用户注销后账号数据是否删除、恢复出厂后绑定关系与云侧数据是否解绑、录像/日志保留天数配置值（如 `<RETENTION_DAYS>`）。

## 失败或空结果判据

- `Permission denied` 读取 `/etc/shadow` 或 `/proc/device-tree`：当前权限不足或设备无该文件；记录“无法核对”，按授权流程由设备管理员在受控环境只读执行，不修改权限。
- `passwd: command not found`/`ss: command not found`：精简固件缺少工具；改用 BusyBox 对应命令（`/bin/busybox passwd -S`、`netstat`）或厂商配置导出，并记录工具缺口。
- 配置导出为空/加密/路径 404：设备未开启配置导出、接口路径不同或需要认证；不要据此写“无隐私配置”，记录证据缺口并查厂商文档。
- `journalctl`/`timedatectl` 缺失：设备未使用 systemd；改用 `/var/log` 与 `date`/NTP 配置（`/etc/ntp.conf`）核对。
- Windows `wevtutil` 返回日志未启用/大小上限很小：日志保留基线不满足；记录实际值与整改建议，不修改日志策略。
- 未发现默认口令迹象但无法证明设备唯一口令：审计项应记录“需在授权验证环境核对出厂口令策略与首次登录强制修改”，不以静态命令结果替代验证。

## 对应事件与日志字段

- 设备系统与服务日志：`<LOG_PATH>`，字段包括时间、主机/型号、账号、来源 IP、动作（登录、配置变更、升级、远程访问、视频流开启）、结果；日志是否持久化、是否产生审计事件取决于固件。
- 账号与访问日志：本地登录/SSH/Web 管理/ONVIF 访问日志；登录失败次数、锁定、默认账号使用；Windows 事件 `4624`/`4625`/`4648`/`4672`/`4688`/`4720`/`4722`/`4738`/`1102`，字段含 `SubjectUserName`、`TargetUserName`、`IpAddress`、`LogonType`、`ProcessCommandLine`、`EventID`。
- App/云侧：账号注册/登录、设备绑定/解绑、共享、远程访问开关、固件更新、数据导出/删除操作日志，位置 `<CLOUD_AUDIT_LOG>`；字段建议：`account_id`（占位 `<ACCOUNT_ID>`）、`device_id`、`action`、`result`、`source_ip`、`timestamp`。
- 日志保留与删除：日志存储位置/容量/滚动策略、云侧保留天数、注销/删除请求的处理结果；日志路径 `<LOG_FILE>`。
- 规则方向：默认账号/弱口令登录成功或暴力失败集中；管理面暴露在公网；固件长期未更新；远程访问（P2P/端口映射）从非授信网络开启；日志被清空/停用（`1102`、`Storage=volatile` 变更）；同一账号跨多个设备/地点异常登录。告警须关联资产清单与维护窗口，不把单次错误登录当作入侵。

## 合规条款映射与审计项

| 审计项 | ETSI EN 303 645 v2.1.1 | IEC 62443-4-2:2019 | NISTIR 8259A | 个保法关注条款 | 检查证据与判据 |
| --- | --- | --- | --- | --- | --- |
| 设备唯一身份 | 5.1 默认口令与身份相关条款（按标准原文核对） | CR 1.1/1.2 标识与认证 | Device Identity | 第 51 条安全措施 | `machine-id`/序列号唯一、无共享默认证书；出厂身份不可硬编码复用 |
| 默认口令与账号管理 | 5.1 禁止通用默认口令 | CR 1.3/1.7/1.11 账号、口令强度与失败处理 | Device Configuration / Logical Access to Interfaces | 第 51 条 | 无共享默认口令；首次登录强制修改；默认账号禁用/重命名；失败锁定；SSH 口令/root 限制 |
| 最小暴露面与接口访问 | 5.6 最小化暴露面 | CR 1.x/5.x 接口最小权限与网络分段 | Logical Access to Interfaces / Device Configuration | 第 51 条 | 无 Telnet/FTP/调试口暴露；管理口不直接暴露公网；多余服务关闭 |
| 软件更新与完整性 | 5.3 保持更新、5.7 软件完整性 | CR 3.3/3.4 安全功能验证与软件完整性 | Software Update | 第 51 条 | 更新源签名/HTTPS、自动更新窗口、组件清单/SBOM、证书有效期与轮换 |
| 敏感参数与通信安全 | 5.4/5.5 敏感安全参数与安全通信 | CR 4.1/4.3 数据保密与密码使用 | Data Protection | 第 51 条、第 29 条（敏感信息） | 私钥/口令不明文存储；TLS 1.2+；弱协议/默认证书禁用 |
| 日志留存与审计能力 | 5.9/5.10 抗断电与遥测 | CR 6.1/6.2 审计访问与持续监控 | Cybersecurity State Awareness | 第 51 条（安全措施） | 日志持久化、留存天数、时间同步、管理员操作可追溯；默认日志不记录视频内容 |
| 状态感知与告警 | 5.11 等与漏洞/更新相关条款（按标准原文核对） | CR 6.2 持续监控 / CR 7.x 可用性 | Cybersecurity State Awareness | 第 51 条 | 异常登录、配置变更、离线/升级失败告警可达；漏洞报告渠道明确 |
| 个人数据最小化与删除 | 5.10 遥测最小化、5.11 用户数据删除 | CR 4.1/4.2 信息保密与持久化 | Data Protection | 第 17/19/21/23/47 条 | 默认不采集非必要字段；留存期限明确；注销/恢复出厂可删除/解绑数据；委托/共享清单与同意记录 |
| 视频/图像采集告知与用途限定 | 5.8 个人数据安全 | CR 4.1 数据保密 | Data Protection | 第 26 条（公共场所图像采集仅用于公共安全并提示）、第 28–29 条（敏感个人信息与单独同意） | 现场提示标识、告知内容、采集目的限制、非公共安全用途禁用；人脸/车牌/人形检测等生物识别类功能需单独同意与影响评估 |
| 视频访问与存储控制 | 5.4/5.5/5.6 | CR 1.x/2.x/4.1 | Logical Access to Interfaces / Data Protection | 第 28–29/51/55–56 条 | 无匿名 RTSP/ONVIF 访问；强口令/多因素（如支持）；存储加密/访问最小化；远程访问受控；隐私遮蔽与声音采集配置 |
| 可变更性与留存记录 | 5.12 易安装维护、5.13 输入校验 | CR 3.5/3.7 输入校验/错误处理 | Device Configuration | 第 51 条 | 配置变更留痕、固件/配置备份、输入校验与越权不可绕过（授权测试核对） |

### 视频与个人数据专项审计项

- 告知与提示：公共场所安装摄像头用于公共安全时，应有醒目提示标识与告知说明；其他用途需取得同意（第 26 条）。核对物理标识与 App/说明文档是否一致。
- 收集目的与最小必要：核对录制分辨率、音频采集、人脸/人形/车牌识别、云存储/分享开关是否与必要目的匹配；关闭不必要功能，不以“默认全开”作为基线。
- 敏感个人信息：人脸、位置轨迹、身份证件、健康等按敏感个人信息处理，需单独同意、告知必要性与影响，并开展影响评估（第 28–29、55–56 条）；本卡只核对是否有相应流程与配置证据，不做法律合规结论。
- 访问与共享：核对 RTSP/ONVIF/Web 访问是否开启匿名、默认口令、弱口令、多用户共享、P2P 远程穿透；核对第三方共享/委托处理记录与删除入口。
- 存储与删除：核对本地/云侧留存天数、循环覆盖策略、账号注销与恢复出厂后的数据删除/解绑流程（第 19、47 条）；抽样以字段与配置为准，不导出真实录像。

## 误报与调优

- 实验室/开发样机可能故意开启 Telnet/调试口与自签证书；先核对资产用途、网络位置与阶段（研发/生产）。
- 设备无 `journalctl`/`ss`/`jq` 等工具不代表不合规，可能是精简固件；需改用厂商接口，记录工具缺口。
- 更新频率低不必然是缺陷：离线设备可能通过本地工程师定期更新；以签名验证、组件清单与漏洞通告为准，不只看时间间隔。
- 多设备同型号共享固件镜像正常，但设备身份、证书与口令不应共享；区分“共享镜像”与“共享身份/密钥”。
- 日志留存不足与设备存储限制相关；评估补偿措施（外部 syslog/云审计）后再定整改优先级。

## 来源与许可

- 来源 1：ETSI EN 303 645 v2.1.1（2020-06）《Cyber Security for Consumer Internet of Things: Baseline Requirements》，ETSI 公开标准目录与摘要（https://www.etsi.org/standards）；版本 v2.1.1；取得 2026-12-24；许可 ETSI 标准版权，仅引用条款主题与自写映射。
- 来源 2：IEC 62443-4-2:2019《Security for industrial automation and control systems — Part 4-2: Technical security requirements for IACS components》，IEC 公开目录与摘要（https://webstore.iec.ch/）；取得 2026-12-24；许可 IEC 标准版权，仅作条款主题对照。
- 来源 3：NIST IR 8259A《IoT Device Cybersecurity Capability Core Baseline》（NIST，2020-05，https://csrc.nist.gov/publications/detail/nistir/8259a/final）；取得 2026-12-24；许可 NIST 公共领域/美国联邦政府作品（按 NIST 页面声明）。
- 来源 4：《中华人民共和国个人信息保护法》公开文本（全国人大网 https://www.npc.gov.cn/ ，2021-08-20 通过，2021-11-01 施行）；取得 2026-12-24；适用中国境内个人信息处理活动，具体条文与执法口径以官方文本与最新解释为准。
- 来源 5：OpenWrt/BusyBox、systemd-journald、OpenSSH、Web 服务与 Windows 事件日志官方文档；字段名以现场系统版本核对。
- 自写正文：项目补写，MIT 许可；适用条件：仅用于授权设备与资产的只读合规核对与告警方向设计，不执行默认口令猜测、认证绕过、视频/个人数据导出或设备配置修改；标准条款号与法律适用以持有原文为准。
- 证据状态：文档核对（未在真实设备或靶场执行，未获取标准正文全文）。
