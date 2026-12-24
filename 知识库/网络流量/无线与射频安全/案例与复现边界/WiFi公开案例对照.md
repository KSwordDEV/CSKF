# Wi-Fi 公开案例与复现边界对照（R-DEEP-037）

## 范围与使用方法

本文把公开 WPA2、WPA3 与 WPS 安全分析报告中的经典案例按**受影响版本口径、攻击前提、实际影响、授权边界与恢复办法**整理成离线可核对的参考，并汇总 [WPA离线测试](../命令卡/无线命令卡/WPA离线测试.md)（R-RF-04）与 [WPS测试](../命令卡/无线命令卡/WPS测试.md)（R-RF-05）的常见失败分支。证据状态为 `来源报告`：来源为原始研究者的公开报告页与官方工具仓库源码；本批只浅克隆源码并归档静态文件，**未运行任何攻击脚本、未接入无线 PHY、未产生真实凭据或目标地址**。所有示例标识均用 `<...>` 占位符；复现测试只允许在自有设备、屏蔽箱/法拉第笼或物理隔离的授权靶场内进行。

## 案例总览对照表

| 案例（来源报告） | 受影响对象与版本口径 | 必要前提 | 影响（能做什么/不能做什么） | 关键缓解与恢复办法 |
| --- | --- | --- | --- | --- |
| KRACK（WPA2 密钥重装） | WPA2（802.11i）四次握手/组密钥/快速漫游握手中的密钥安装与重放处理缺陷；影响大量 2017 年前未修补的客户端与部分 AP 实现，具体已修复版本以各厂商安全公告为准 | 攻击者在无线覆盖范围内，能截获、阻断与重放四次握手消息并促使客户端重试握手；针对客户端的变体要求被测客户端未打补丁 | 重装密钥导致 nonce/keystream 重用，引起帧重放与特定条件下数据解密风险；**不会直接还原 Wi-Fi PSK/口令本身** | 安装厂商 WPA2 补丁（客户端与 AP 都核）；KRACK 本身通常不要求因攻击而更换 Wi-Fi 密码，若同一口令另有泄露再换；停掉靶场测试 AP |
| Dragonblood（WPA3 SAE/Dragonfly 侧信道、降级与 DoS） | 2019 披露时的早期 WPA3 SAE 实现与配置（部分 AP 固件、hostap/wpa_supplicant 版本及弱曲线组配置）；后续 hostap 已有防御演进，旧脚本对新固件可能失效 | SAE 侧信道需大量交互测量且依赖具体实现时延/缓存差异（多针对低熵口令）；无效曲线攻击针对特定 EAP-pwd/曲线处理；DoS 只需无线范围内发 SAE Commit | 弱口令场景增加离线口令猜测成功率、特定配置降级到 WPA2、SAE CPU/队列资源耗尽造成 DoS；**不是通用秒破任意强 WPA3 口令** | 升级 AP/hostap 固件、启用哈希到曲线（H2E）与抗侧信道实现、禁用弱 MODP 组、SAE 防拥堵令牌（anti-clogging）与速率限制；WPA3-Only 消除过渡降级（视兼容需求） |
| WPS 在线 PIN 暴力与 Pixie Dust（离线 PIN 恢复） | 开启 WPS PIN 且未锁定的 AP；Pixie Dust 还要求固件使用已知弱随机数生成器（`pixiewps` 模式表覆盖若干芯片 SDK 实现） | WPS 开启、WPS PIN 模式可用、未触发锁定（在线测试）；Pixie Dust 需抓到 M1/M2/M3 若干字段或获得离线参数 | 还原 8 位 WPS PIN 后可经 WPS 流程换取 Wi-Fi PSK——**即使 WPA 口令本身很强也会失守**；Pixie Dust 离线阶段不发包 | 关闭 WPS（尤其关闭 WPS PIN）或升级固件；测试后解锁 WPS 锁定/重启靶机；若怀疑 PIN/PSK 泄露则更换 Wi-Fi PSK |
| PMKID/四次握手离线口令核对（hashcat mode 22000 生态） | WPA2-PSK 个人预共享密钥网络（部分 AP 支持/响应 PMKID）；WPA3-Only SAE 不走此离线哈希模式 | 抓到 PMKID 或完整 EAPOL 握手；离线口令恢复只取决于字典是否覆盖真实 PSK 与计算资源 | 纯离线字典/规则猜解 PSK，离线阶段不接触无线网络；**不命中不等于 AP 安全配置合格** | 使用高熵随机 PSK 或迁移 WPA3-SAE/企业 EAP；怀疑 PSK 泄露时更换 PSK；清理哈希文件、pcap 与 potfile |

## 逐案拆解与上游材料引用

### 1. KRACK（Key Reinstallation AttaCKs，2017 公开披露）

- **来源与版本**：
  - 官方研究报告页 <https://www.krackattacks.com/>（2026-12-24 核对；仓库 `https://github.com/vanhoefm/krackattacks`，固定提交 `e3745400ba9ead2dec7e1393e0e521cf14c18d55` 中的 `index.html`，作者 Mathy Vanhoef）。该网页未声明再分发开源许可，按本库规则不全文复制 HTML，仅在正文引用摘要级结论。
  - 官方测试脚本仓库 <https://github.com/vanhoefm/krackattacks-scripts>，固定提交 `2dc8012adc18ee1c567b428e095837d0bc0793fd`，BSD 2-Clause（见 [README.upstream](上游原文/krackattacks-scripts/README.upstream) 与 [COPYING](上游原文/krackattacks-scripts/COPYING)）。
- **上游脚本机制拆解**（只静态引用，不给出可直接对第三方使用的执行链）：
  - [krack-test-client.py](上游原文/krackattacks-scripts/krack-test-client.py) 顶部注释写明 `Tests for key reinstallation vulnerabilities in Wi-Fi clients`（针对 Wi-Fi 客户端测试）。参数表在 L618–620：`--replay-broadcast`、`--group`、`--tptk`、`--tptk-rand`、`--gtkinit`、`--debug`；接口解析函数 `argv_get_interface` 在 L573。脚本用 Scapy 与自带 `libwifi` 组帧，并通过 `wpaspy` 控制 `wpa_supplicant` 控制接口。
  - 关键副作用在 L465–478 一带：脚本会 `subprocess.Popen([... os.path.join(self.script_path, "../hostapd/hostapd"), os.path.join(self.script_path, "hostapd.conf")] + sys.argv[1:])` 自动拉起自带 `hostapd`；若本机未编译 `../hostapd/hostapd`，L476 报错 `"hostapd executable not found. Did you compile hostapd? Use --help param for more info."`（脚本 `--help` 路径 L620 末尾执行 `quit(1)`，帮助退出码也是非零，别把退出码 1 当脚本崩溃）。
  - [krack-ft-test.py](上游原文/krackattacks-scripts/krack-ft-test.py) 测 802.11r（FT）密钥管理握手中的密钥重装（如 AKM `FT/PSK`、`FT/SAE` 场景），L111 `self.wpasupp = subprocess.Popen(sys.argv[1:])` 直接把剩余命令行参数交给被测 `wpa_supplicant`，参数 `-i` 与 `--help` 判断在 L135–153。802.11r AKM 号在 RSN IE 中对应 `wlan.rsn.akms.type` 的 `3`/`4`/`9` 等 FT 值（值表核对见 [WPA3与PMF能力识别](../命令卡/无线命令卡/WPA3与PMF能力识别.md)）。
- **版本与影响边界**：KRACK 是协议层面的「密钥已生成但安装状态可被重复触发」问题，不是密码学上破解 AES 或猜中 WPA 口令。受影响平台修复状态按各厂商公告核对（例如 Android 补丁级别、Windows 累积安全更新、Linux 发行版 `wpa_supplicant` 修订号）——现场核对**具体补丁版本时写卡时核对**，不要用 2017 年最初列表当永久结论；已修复客户端即使连到未打补丁 AP 的四次握手一般也拒重装（具体双向补丁矩阵以厂商说明为准）。密码套件越老（如 TKIP）或特定实现行为越会放大解密风险，CCMP/GCMP 下主要表现为重放与协议完整性影响。
- **授权与复现边界**：测试脚本默认拉起 hostapd 并注入 802.11 帧，**在未隔离环境直接运行可能在本机广播同名/测试 AP 并与正常 WLAN 抢信道**。只允许在屏蔽箱内用独立测试网卡、独立测试 SSID（占位符 `<SSID>`）与自备测试客户端运行；先核对 `hostapd.conf` 的 `interface` 与 `ssid` 字段全部指向测试接口和测试 SSID，再考虑运行。
- **恢复办法**：测试结束立即用正常停止方式结束测试脚本及其拉起的 hostapd/supplicant 子进程（先确认没有残留测试 SSID Beacon，可用离线/被动 `airodump` 或 `iw dev` 核对）；恢复接口托管模式与 NetworkManager 托管（若测试脚本改过 network manager 状态或固件 MAC）；检查被测客户端网络连接恢复。长期修复是安装厂商补丁；KRACK 本身不泄露 PSK 明文，因此补丁修复后**不需要把更换 Wi-Fi 密码当作唯一恢复手段**（除非另有凭据泄露证据）。

### 2. Dragonblood（WPA3 SAE 侧信道、曲线组与 DoS，2019 公开披露及后续补充）

- **来源与版本**：
  - Dragonblood 官方研究页 <https://wpa3.mathyvanhoef.com/>（2026-12-24 核对；仓库 `https://github.com/vanhoefm/dragonblood`，提交 `fb7a2394afae8db6f69a27cc92fc8b9a63e332e2` 的 `index.html`；许可未单独声明再分发授权，不全文归档 HTML）。
  - 测试工具仓库 <https://github.com/vanhoefm/dragondrain-and-time>，固定提交 `82616a731032b0abca69acebfeda4574960bd5f4`，GPL-2.0-or-later（[LICENSE](上游原文/dragondrain-and-time/LICENSE)，另附 [LICENSE.OpenSSL](上游原文/dragondrain-and-time/LICENSE.OpenSSL)），库内文件 [dragondrain.c](上游原文/dragondrain-and-time/dragondrain.c) 与 [dragontime.c](上游原文/dragondrain-and-time/dragontime.c)。
- **上游代码拆解与「旧脚本对新固件可能失效」的直接证据**：
  - 研究页 Q&A 把工具线分为：`Dragonslayer`（对 EAP-pwd 客户端/服务端做无效曲线攻击）、`Dragondrain`（测试 AP 对 SAE 握手的 DoS 脆弱度）、`Dragontime`（针对 MODP group 22/23/24 支持的实验性 SAE 计时攻击）、`Dragonforce`（把计时或缓存攻击恢复的信息做口令分区验证），并提到 FreeRADIUS 针对 invalid curve 与反射攻击写过专门补丁（研究页列出其仓库提交 `a99746c93b8b3ae3be367af0e46f0d6a9626f566`）。这提示：不同子项针对的对象不同，有的是 EAP-pwd/Enterprise 曲线问题，有的是 WPA3-Personal SAE 随机数/口令派生问题，不能混为一谈。
  - `dragondrain.c` 文件头 TODO 注释明确暴露后续版本演进与防御差异：作者列有 `Implement the different strategies on whether a new element/scalar is generated or not. This can then be used to carry out simplified clogging attacks from extremely low-resource devices` 与 `Add option to switch between groups to bypass new hostap defense`——说明工具针对早期 SAE 元素/标量生成行为编写，**hostap 后续防御（如每次独立元素派生、H2E 或组协商策略变化）会直接改变脚本效果**，复现失败优先核对固件/驱动补丁，不要误判成脚本语法或网卡问题。
  - `dragondrain` 用法函数 `usage`（`dragondrain.c` L676–703）给出参数：`-d iface`、`-a bssid`、`-c chan`（必选定位参数），`-g group`（曲线组 `19` 或 `21`）、`-r rate`（每秒伪造握手速率）、`-n num`（伪造 MAC 数量，默认 `256`）、`-i num`（起始注入 Commit 数）、`-p num`（每次 burst 的 Commit 数，默认 `1`）、`-b bitrate`、`-m`（伪造 Commit 后跟畸形 Commit）、`-M`（利用 hostapd 排队行为）、`-f`（不先扫描 AP）。这些选项说明其作用是**向 SAE 认证处理路径灌入大量伪造 Commit/不同源 MAC 或异常报文**，测试 AP CPU 与认证队列承载。
  - `dragontime` 用法函数 `usage`（`dragontime.c` L869–890）给出 `-d <iface>`、`-c <chan>`、`-a bssid`、`-o file`（测量数据输出文件）、`-g group`（19/21）、`-i <inter>`（两次注入间隔毫秒）、`-t <timeout>`（Commit 重传超时毫秒）——它通过测量 AP 对不同候选 Commit 的响应时间差采集计时样本（`-o` 写文件），样本量与信道噪声直接决定信噪比，普通办公无线环境下噪声远大于微弱时延差，极难稳定复现侧信道假设。
- **版本、前提与影响归纳**：
  - 侧信道类：前提包括目标使用未修补 PWE 派生实现、可反复做 SAE Commit 交互并精确测量时延或缓存侧信道、且口令熵较低（容易落在候选分区字典内）；影响是对低熵 WPA3 口令增加离线候选筛除风险，强随机口令成本仍很高。
  - 无效曲线/反射类：前提是特定实现未校验曲线点合法性或对应 EAP-pwd/组处理分支；影响为密钥派生异常或认证绕过辅助条件，依赖具体库版本（写卡核对具体 CVE/补丁号，本文不凭记忆填 CVE 编号）。
  - 过渡降级类：若 AP 处于 WPA2/WPA3 混合过渡模式（Beacon AKM 同时含 PSK 与 SAE，`key-mgmt` 配置为 `"wpa-psk"`），中间人可尝试引导支持 SAE 的客户端回落 WPA2-PSK 以使用既有离线攻击面；`WPA3-Only`（`key-mgmt = sae` 或 `wpa-eap-suite-b-192`）+ PMF 强制消除这条回落路径，代价是老 WPA2 客户端无法接入。
  - SAE 协议机制与状态机（Commit/Confirm、PWE/H2E）在本库已有专文：[802.11ax/be 与 WPA3-SAE](../机制长文/80211ax_be与WPA3_SAE.md) 与 [RFC 7664](../机制长文/上游原文/RFC/rfc7664.txt)（Dragonfly 交换原文，IETF Trust 许可）；AP 侧 SAE 实现见 [hostap `sae.c`](../机制长文/上游原文/hostap_2_11/src/common/sae.c)（hostap 2.11，BSD 许可）。
- **授权与复现边界**：`dragondrain`/`dragontime` 需要 monitor/注入无线网卡并向指定 `<BSSID>` 发送大量伪造 SAE Commit，会消耗目标 AP CPU、挤占合法用户 SAE 认证并触发 AP 防拥堵/限流与 WIDS 告警。只在屏蔽环境对**自有测试 AP**在书面时间窗内验证；严禁在共享办公网络、公共热点或第三方场馆运行，严禁把 `-r` 速率或伪造 MAC 数用于压测非自有设备。
- **恢复办法**：目标 AP 侧 DoS 缓解与回滚是立即停发测试帧、断开测试网卡，让 anti-clogging 令牌窗口与认证队列自然排空；若 AP 管理面仍卡死或 CPU 持续满载，在授权靶场重启 AP 并导出其崩溃/性能日志。永久缓解：升级 AP 固件/hostap 至含 SAE 侧信道与抗洪泛修复的版本，启用 SAE H2E（客户端/驱动支持时 `wlan.rsnx.sae_hash_to_element` 能力位配合核对，见 R-DEEP-034）与防拥堵令牌（`wlan.ext_tag.sae.anti_clogging_token`），禁用弱 MODP 组，配置 WIDS 对高频 Commit 的限速告警。口令本身若因弱口令被证实已恢复，应更换为强口令。

### 3. WPS 在线 PIN 暴力与 Pixie Dust 离线 PIN 恢复

- **来源与版本**：`pixiewps` <https://github.com/wiire-a/pixiewps>，固定提交 `30c22cf59e09c732682a733227a652cc9fe0685f`，GPL-3.0（[LICENSE.md](上游原文/pixiewps/LICENSE.md)），库内文件 [pixiewps.c](上游原文/pixiewps/pixiewps.c) 与 [pixiewps.h](上游原文/pixiewps/pixiewps.h)；在线工具侧 `wash`/`reaver` 1.6.6 与 `bully` 1.4 的本机帮助核对见 [WPS测试](../命令卡/无线命令卡/WPS测试.md)（R-RF-05）。
- **上游源码机制拆解**：
  - 输入参数在 [pixiewps.h](上游原文/pixiewps/pixiewps.h) `v_usage`（L181 起）写明：`-e, --pke`（`Enrollee's DH public key, found in M1`）、`-r, --pkr`（`found in M2`）、`-s, --e-hash1` 与 `-z, --e-hash2`（来自 M3，`E-Hash1`/`E-Hash2` 分别是 PIN 前半与后半的散列证明）；L204–208 说明 `-a --authkey` 也可通过同时提供 `-n`（`--e-nonce`，M1）、`-m`（`--r-nonce`，M2）与 `-b`（`--e-bssid`）计算会话密钥，从而免去手工指定 AuthKey。L210 给出组合示例结构（本库只作字段说明，不在正文复制真实十六进制值）。
  - 弱随机源模式表 `p_mode_name`（`pixiewps.h` L69）列出 `RT/MT/CL`、`eCos simple`、`RTL819x`、`eCos simplest`、`eCos Knuth`（数组长度 `MODE_LEN = 5` 含 `NONE`，L29）——说明 Pixie Dust 成立的前提是设备 WPS 随机源属于可被预测/重放的已知弱 PRNG 模式，不是所有 AP 都能用；源码中也保留了 `--mode N[,... N]` 等模式选择参数（`pixiewps.c` L505–604 参数处理段，自动模式 `mode_auto` 在 L478 初始化）。`-S`（`--dh-small`）参数在 `v_usage` L224–228 被上游标为 `(deprecated)` 并提示与 Reaver 配合有兼容问题，新测试不建议依赖。
  - 退出码定义在 `pixiewps.h` L34–38：`PIN_FOUND = 0`（找到候选 PIN）、`PIN_ERROR = 1`（未找到/参数不足）、`ARG_ERROR = 3`（参数错误）。因此**离线计算无网络副作用**：`pixiewps` 是对给定十六进制参数做本地数学枚举/比对，输出 `PIN_FOUND` 只证明这组参数可恢复出 PIN，不等于目标网络当前还能在线用它登录（AP 可能已改 PIN 或升级固件）。
- **影响与版本边界**：WPS PIN 为 8 位十进制（含 1 位校验位），协议把 PIN 拆成两段分别用 `E-Hash1`/`E-Hash2` 验证，把猜测空间从完整空间显著压低；一旦攻击者拿到正确 PIN，可在后续 WPS 协议中取得 AP 下发的网络凭据（PSK），因此**强随机 WPA2 口令不能弥补 WPS PIN 弱点**。对已修补固件或正确拒绝小 DH 公钥/随机源不可预测的 AP，`reaver -K` / `pixiewps` 会失败（R-RF-05 也明确指出 Pixie-Dust 失败不等于在线 PIN 一定不可猜）。
- **授权与复现边界**：离线核对 `pixiewps -e <PKE_HEX> -r <PKR_HEX> -s <EHASH1_HEX> -z <EHASH2_HEX> -a <AUTHKEY_HEX>`（参数为占位符）只在本机 CPU 计算、不接触无线接口，仅限对自有靶场抓包导出的 WPS 字段验证；在线 `reaver`/`bully` 枚举会触发 AP `WPS locked`、干扰合法 WPS 配对并触发 WIDS（R-RF-05 警告：未经授权不要绕过锁定 `-L`/`-l`）。
- **恢复办法**：在 AP 管理界面关闭 WPS PIN（或整体关闭 WPS）并保存生效，升级固件；若测试导致 WPS 状态被锁，按设备文档在管理页解除锁定或在授权窗口内重启靶机 AP（锁定计时器常随重启或锁定期满清除，具体行为因厂商而异）；测试会话文件（`bully -w` 会话目录、`reaver` 会话文件）可能含恢复的 PIN/PSK，确认测试记录后立即删除；若 PIN/PSK 被未授权方获取过，必须更换 Wi-Fi PSK。

### 4. PMKID 无客户端采集与 WPA2-PSK 离线字典核对

- **来源与版本**：hashcat 官方论坛公告 `New attack on WPA/WPA2 using PMKID`（作者 atom，2018-08 发布，<https://hashcat.net/forum/thread-7717.html>，2026-12-24 `Invoke-WebRequest` 核对标题与摘要；网页未声明再分发许可，不全文归档 HTML，按 `来源报告` 归纳）。工具链 `hcxdumptool`/`hcxpcapngtool`/`hashcat`（`7.1.2`）的本机帮助与哈希格式核对见 [WPA离线测试](../命令卡/无线命令卡/WPA离线测试.md)（R-RF-04，本卡引用其版本与失败分支）。
- **机制与边界**：PMKID 是 PMK 缓存标识，出现在 802.11 关联阶段的 RSN 元素中（tshark 字段 `wlan.rsn.ie.pmkid`）。该公告说明在支持 PMKID 的 WPA2-PSK AP 上，攻击侧不需要等真实客户端在线完成四次握手（故常被称作「无客户端」或 clientless 采集路径）就可能从单轮交互拿到可离线校验的材料；但并非所有 AP 固件都支持或开启 PMKID 缓存响应，因此「无客户端可采」**不是对所有 AP 成立的保证**。拿到 PMKID 或四次握手（hashcat 22000 格式）后，后续是离线哈希计算，与无线空口完全断开；`hashcat -m 22000` 只覆盖 WPA/WPA2 PSK 派生模型，不适用于 WPA3-Only SAE 的 PMK 派生（见 R-RF-04 预期输出说明）。PMF 不改变 PSK 口令强度本身，它保护管理帧而非阻止离线字典核对。
- **授权与恢复**：仅对书面授权的自有 AP 做采集，离线字典用自建或明确授权的词表，不把真实口令、哈希、PMKID、ESSID 写进仓库；结束后清理 `<HASH_FILE>`、`<ESSID_FILE>`、抓包文件和 hashcat 默认 potfile。恢复/加固靠提高 PSK 熵或迁移 WPA3/企业认证；若已确认 PSK 泄露则更换 PSK 并同步合法终端。

## 汇总 R-RF-04 / R-RF-05 失败分支对照

下表汇总两张原卡的失败文本与第一诊断动作（把「工具没跑通」与「目标防护有效」严格分开）：

| 来源卡 | 原卡失败现象/报错（原文核对） | 优先排查的技术原因 | 下一步只读/离线核对动作 | 对应的案例或机制解释 |
| --- | --- | --- | --- | --- |
| R-RF-04 | `hcxpcapngtool` 输出 `0 hashes` / 哈希文件 0 行 | 抓包无完整 EAPOL 握手或无 PMKID；BSSID/信道抓错；AP 为 WPA3-Only SAE；PMF/企业 EAP；抓包被其它工具抢占接口 | `tshark -r <CAPTURE_FILE> -Y "eapol" -c 10`；`tshark -r <CAPTURE_FILE> -q -z io,phs`；按 [R-DEEP-034](../命令卡/无线命令卡/WPA3与PMF能力识别.md) 查 Beacon AKM 是否含 SAE（`8`/`9`/`24`） | WPA3-Only SAE 不产生 WPA2 22000 模型哈希，这是配置结果而非口令强弱的直接证明 |
| R-RF-04 | hcxdumptool 报接口被占用、`interface is in monitor mode` / `interface is in use`，或输出文件已存在不写 | 与 `airmon-ng`/其它抓包工具共用同一接口；接口状态不符；`<CAPTURE_FILE>` 已存在不覆盖 | `iw dev` 查接口类型与冲突进程；换不存在的新输出路径 | hcxdumptool 会改 MAC/信道并发帧，不是纯被动工具（R-RF-04 原卡警告） |
| R-RF-04 | `hashcat` 报 OpenCL/CUDA 或 `No devices found` | 容器/WSL/虚拟机无 GPU 直通或 OpenCL 运行时未装 | 查 `hashcat -I`（现场环境核对）或只记录后端缺失；离线哈希计算与无线网卡无关 | 纯离线计算分支，不产生射频告警 |
| R-RF-04 | `hashcat` 显示 `Exhausted` / `--show` 无恢复结果 | 字典与规则未覆盖该 PSK，或哈希对应错误 ESSID（SSID 盐不同） | 核对 `hcxpcapngtool -E` 导出的 ESSID 是否对应目标 SSID；停止无边界扩字典 | `Exhausted` 不能推出「口令一定强」，也不能反推其它漏洞不存在 |
| R-RF-05 | `wash` 显示 `WPS Locked` 为 `Yes` 或只有隐藏/空 ESSID、无 WPS 列 | WPS 已被锁/限速；目标根本没开 WPS；信道不匹配或抓包不含 WPS IE | `wash -f <CAPTURE_FILE> -a` 离线复核 WPS IE；核对 `<CHANNEL>` 与 AP 管理页 WPS 开关 | WPS 默认关闭或已锁定是常见有效防护；锁定不等于 PIN 安全强度 |
| R-RF-05 | `WPS locked`、`WPS transaction failed`、大量 `NACK` | AP 触发 PIN 失败锁定或动态限速策略 | **立即停止**在线尝试；记录起止时间，等待锁定窗口或按设备文档在自有 AP 管理页解锁 | 任何 `-L`/`-l` 忽略锁定绕过都会放大 AP 负载与封禁风险 |
| R-RF-05 | `Receive timeout` / `No response` | 信道错误、信号太弱、monitor 接口失效、AP 忽略非预期 WPS 状态机报文 | `iw dev` 查接口状态；用被动抓包核对 Probe/关联帧是否到达目标 BSSID | 超时不能判为「WPS 防暴力成功」，可能是观测链路根本没通 |
| R-RF-05 | `[-] WPS pin not found`（`reaver -K` / Pixie-Dust 路径失败） | 固件弱 PRNG 模式不在已知模式表内、已修补、时序不匹配或缺 AuthKey 所需参数 | 换 `bully` 对照需另获授权；若转 `pixiewps` 离线核对，检查是否备齐 `v_usage` 所需参数与格式 | 如 `pixiewps` `PIN_ERROR 1` 所表达：本模式未恢复 PIN，不等于在线 PIN 不可猜（原卡已强调） |
| R-RF-05 | `No such device` / `Interface not found`；或 `bully` `<SESSION_DIR>` 权限/目录错误 | 网卡未创建 monitor 接口、被拔出、驱动掉线；临时目录权限不足 | `iw dev` 与 `ip link` 查接口；检查目录写权限与磁盘空间，清理遗留接口 | 本机基础设施失败，与目标 AP 安全性无关 |
| R-RF-05 / 关联 | 测试后客户端掉线、AP 短时无响应或 CPU 升高 | 在线 PIN 重试挤占关联/WPS 队列；若跑过 SAE Commit 测试，可能还伴随 SAE 队列拥塞 | 立即终止测试进程、恢复接口；在隔离靶场确认 AP 恢复后再核对 AP 日志 | 对照 Dragonblood SAE DoS 前提，别把测试副作用误判成外部入侵或目标固有脆弱性 |

## 检测观测与核对清单

### 信号、日志与事件字段

- **KRACK / 密钥重装类**：
  - 帧信号：短时间窗内同一客户端与 AP 之间重复出现 EAPOL 四次握手 Message 1 / Message 3（`eapol` 协议，`wlan.rsn.ie.data_type` 等字段在 `packet-ieee80211.c` 注册；重传帧需结合重试位与帧序号区分普通无线重传，单看「重复 Message 3」有误报空间）；解除认证/重关联伴随出现。
  - 日志侧：客户端 `wpa_supplicant` 频繁密钥安装/重关联日志，AP/控制器握手超时与重传计数异常。正常信号抖动也会导致握手重传，必须看「消息重放且序号/密钥安装次数不匹配」的深层序列，单纯握手次数高误报高。
- **Dragonblood / SAE 压力与侧信道尝试**：
  - 帧字段：SAE 认证帧（`wlan.fc.type_subtype == 0x000b && wlan.fixed.auth.alg == 3`）Commit 帧速率、`sae_message_type == 1` 频次、单源 MAC 与多源 MAC（`-n` 伪造地址特征）分布、`wlan.ext_tag.sae.anti_clogging_token` 出现比例、`wlan.fixed.status_code` 非成功计数；侧信道脚本源 MAC 多样性（`dragondrain.c` 默认 `-n` 为 `256`）是高区分度特征。
  - AP 日志：hostapd/AP 的 SAE commit 失败、anti-clogging token 发放、CPU 使用率高与认证队列溢出。误报边界：高密度公共场所大量真实用户同时开机接入也会形成 SAE 突发并触发 anti-clogging 令牌，需结合单源重复、非法状态码比例与认证成功率综合判断。
- **WPS PIN / Pixie Dust 尝试**：
  - 帧与日志：连续 WPS EAP 消息（M1–M8）交互、NACK 密集出现（对应 R-RF-05 `WPS transaction failed`/NACK）、`WPSBRUTE` 类告警（Kismet `phy_80211.cc` L428 注册的 WPS 暴力告警 `WPSBRUTE` 描述原文 `"Excessive WPS events may indicate a malformed client, or an attack on the WPS system by a tool such as Reaver"`；WPS 异常分片探测与 BCM SDK 特征见同文件后续 WPS 告警，属于特定实现指纹，不应套所有 WPS 设备）。
  - 误报边界：用户误按 WPS 按钮或邻居不小心在电视上多次尝试 WPS 配对也会产生 WPS 交换；只有高频、多 PIN 快速轮换与锁定事件才指向暴力测试。`wash` 的离线 `-f` 文件分析完全无网络痕迹。
- **PMKID / 离线 PSK 核对**：
  - 在线可见信号只有采集阶段：异常关联请求中的 PMKID 请求、无后续正常数据通信的短促关联、或伴随解除认证的重握手（WPA3 SAE 采集则见上）。一旦进入离线 `hashcat` 阶段，无线侧**没有任何信号**，只能靠端点侧进程审计（`hashcat`、`hcxpcapngtool` 命令行、哈希文件创建）或服务器/堡垒机审计发现——防御重点在源头口令强度（让离线字典跑不出来）与端点审计，而不是指望无线 IPS 拦截离线破解。

### 核对清单与 ATT&CK 对应

- 核对清单：
  1. 核对补丁基线：客户端 `wpa_supplicant`/OS 补丁日期与版本（KRACK、Dragonblood 修复需查具体厂商公告版本号，写卡时核对具体包版本）；AP 固件版本与更新日志存档。
  2. 配置基线只读核对：Beacon AKM 列表（`wlan.rsn.akms.type`）、MFPC/MFPR、WPS IE 的 `WPS Locked` 与 WPS 开关、WPA3-Only 是否关闭过渡 AKM；命令见 [R-DEEP-034](../命令卡/无线命令卡/WPA3与PMF能力识别.md) 与 [R-RF-05](../命令卡/无线命令卡/WPS测试.md)。
  3. 靶场隔离：核对测试 SSID/BSSID 只匹配自有测试资产，脚本自带 `hostapd.conf` 的接口与信道固定；确认不在生产 SSID 上使用默认/广播测试配置。
  4. 敏感产物清点：列出测试产生的 `<CAPTURE_FILE>`、`<HASH_FILE>`、WPS 会话文件、`pixiewps` 输出与 hashcat potfile；测试记录只留结论与脱敏计数，凭据/PIN/PSK 原件在核对后销毁。
  5. 恢复确认：停止全部测试进程（含子进程 `hostapd`/`wpa_supplicant`），确认测试 SSID 不再广播（被动观测复核）、无线接口恢复托管、AP 的 WPS 锁定/SAE 限流状态恢复、客户端正常重连合法 SSID。
- ATT&CK 对应（仅写有把握方向，其余留核对）：
  - PMKID/四次握手后的离线口令哈希破解方向：`T1110`（Brute Force）及子技术 `T1110.002`（Password Cracking）。
  - Evil Twin / KRACK 利用中间人位置或诱导客户端关联的中间人方向：`T1557`（Adversary-in-the-Middle，具体子技术按证据写规则时核对）。
  - WPS PIN 在线猜测方向：可归 `T1110`（Brute Force）父技术，是否细分到密码猜测子技术**写卡时核对**（WPS PIN 不是普通登录口令）。
  - KRACK 密钥重装本身、SAE 侧信道计时攻击、Dragonblood SAE DoS 与降级攻击的具体 ATT&CK 技术/子技术 ID：**写卡时核对**（参考同库 ATT&CK 固定版本数据核对后再回填，不在本文猜编号）。被动分析与离线参数核对本身不产生攻击映射。

## 来源与许可

- 证据状态：`来源报告`（公开研究报告网页、官方论坛公告与开源测试脚本仓库交叉核对；本批未运行攻击脚本、未做无线复现，非靶场实测；引用的 R-RF-04/05 失败文本为原卡 `文档核对` 结果的汇总引用）。
- 源码与工具仓库（取得时间均为 2026-12-24，原样复制归档于本目录 `上游原文/`，均**独立归档，不并入自写 MIT 内容**；SHA-256 与文件清单见 [上游原文 README](上游原文/README.md) 和 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)）：
  - krackattacks-scripts：<https://github.com/vanhoefm/krackattacks-scripts>，提交 `2dc8012adc18ee1c567b428e095837d0bc0793fd`，BSD 2-Clause（内嵌 hostap 部分另见 `COPYING`）。
  - pixiewps：<https://github.com/wiire-a/pixiewps>，提交 `30c22cf59e09c732682a733227a652cc9fe0685f`，GPL-3.0。
  - dragondrain-and-time：<https://github.com/vanhoefm/dragondrain-and-time>，提交 `82616a731032b0abca69acebfeda4574960bd5f4`，GPL-2.0-or-later（附 `LICENSE.OpenSSL` 说明）。
- 公开报告网页（2026-12-24 核对，未声明再分发许可故不全文归档，仅作来源与摘要引用）：
  - Mathy Vanhoef 等，KRACK 官方研究页 <https://www.krackattacks.com/>，对应仓库 <https://github.com/vanhoefm/krackattacks> 提交 `e3745400ba9ead2dec7e1393e0e521cf14c18d55`；版权归作者与 Krack 项目方。
  - Mathy Vanhoef、Eyal Ronen 等，Dragonblood 官方研究页 <https://wpa3.mathyvanhoef.com/>，对应仓库 <https://github.com/vanhoefm/dragonblood> 提交 `fb7a2394afae8db6f69a27cc92fc8b9a63e332e2`；版权归作者与项目方。
  - atom（hashcat 项目），`New attack on WPA/WPA2 using PMKID`（2018-08），hashcat 官方论坛 <https://hashcat.net/forum/thread-7717.html>；版权归 hashcat 项目与原帖作者。
- 其它库内引用：RFC 7664（Dragonfly/SAE 基础，IETF Trust 许可，[rfc7664.txt](../机制长文/上游原文/RFC/rfc7664.txt)）与 hostap 2.11 `sae.c`（BSD 许可，[sae.c](../机制长文/上游原文/hostap_2_11/src/common/sae.c)）。适用条件：仅限书面授权的自有设备与隔离靶场防御验证；禁止对第三方网络执行在线 PIN、SAE 洪泛、密钥重放注入或中间人拦截。本文补写文字与组织采用 MIT，上游源码各自适用上述许可。
