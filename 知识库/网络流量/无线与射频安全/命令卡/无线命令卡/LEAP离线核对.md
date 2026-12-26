# LEAP 挑战响应离线口令核对（R-KALI-104）

服务：Cisco LEAP / MS-CHAPv2 认证（EAP-LEAP 与 PPTP PPP CHAP 抓包） ｜ 端口：无固定 IP 端口（离线读取 802.11 monitor/radiotap libpcap，不发包） ｜ 动作：从授权抓包提取挑战/响应，或从已知挑战/响应离线核对弱口令 ｜ 工具：`genkeys`、`asleap`、`capinfos`、`tshark` ｜ 适用系统与版本：Linux（Kali asleap 2.5 / genkeys 2.5）；输入为 libpcap 802.11/radiotap 等受支持链路类型 ｜ 前提：仅授权自有无线网络、隔离靶场或已获书面授权的抓包；仅离线计算，不发送帧、不主动去认证；抓包、哈希库与恢复口令按敏感数据最小化保存 ｜ 占位符：`<WORDLIST>`、`<HASH_DB>`、`<INDEX_FILE>`、`<CAPTURE_FILE>`、`<CHALLENGE_HEX>`、`<RESPONSE_HEX>` ｜ 证据状态：文档核对

## 抓包核对与预计算

`capinfos <CAPTURE_FILE>`
条件：运行 asleap 前确认抓包为 libpcap 且封装类型受支持时使用；asleap 支持 IEEE 802.11、radiotap、TZSP 与 Prism 头，不支持普通以太网帧。
作用：输出文件封装（Encapsulation）与包数，先判断是否为 802.11 monitor/radiotap 抓包，避免到 asleap 才报不支持的 DLT 类型。
`tshark -r <CAPTURE_FILE> -Y 'eap' -c 20`
条件：需要确认抓包是否含有 EAP 认证帧并查看 LEAP 认证阶段时使用。
作用：`-Y eap` 只显示 EAP 帧，`-c 20` 限制输出前 20 帧；LEAP 的 EAP Type 为 17（`0x11`），可在帧详情中核对。
`genkeys -r <WORDLIST> -f <HASH_DB> -n <INDEX_FILE>`
条件：已有授权字典（每行一个口令）并准备 asleap 的 NT 哈希库与索引时使用；只读字典、写输出文件，不访问网络。
作用：`-r` 输入口令字典，`-f` 输出“口令+NT 哈希”数据文件，`-n` 输出按哈希末两字节分组的索引文件；生成过程会在当前目录使用并删除 `genk-bucket-*.tmp` 临时分桶文件。

## 抓包提取与离线核对

`asleap -r <CAPTURE_FILE> -f <HASH_DB> -n <INDEX_FILE>`
条件：已有受支持的授权抓包，需离线提取 LEAP/PPTP 挑战响应并查表时使用；可加 `-v` 增加输出信息。
作用：`-r` 读取 libpcap，`-f` 指定 genkeys 生成的哈希库，`-n` 指定索引文件；asleap 从 EAP-LEAP 或 PPP CHAP 帧提取用户名、8 字节挑战与 24 字节响应，算出 NT 哈希末两字节后查表并比对响应。
`asleap -r <CAPTURE_FILE> -f <HASH_DB> -n <INDEX_FILE> -s`
条件：抓包只有挑战与响应、缺少匹配的 EAP-Success 帧，或工具提示 EAP Identifier 不一致并建议使用 `-s` 时使用；仅在已授权抓包上使用。
作用：`-s` 跳过“认证已成功”的 EAP-Success 校验，挑战响应恢复与哈希查表流程不变。
`asleap -C <CHALLENGE_HEX> -R <RESPONSE_HEX> -W <WORDLIST>`
条件：已从授权抓包或隔离测试环境获得 8 字节挑战与 24 字节响应，准备直接用 ASCII 字典核对时使用。
作用：`-C` 与 `-R` 接收冒号分隔的十六进制字节（分别 8 字节与 24 字节），`-W` 启用 ASCII 字典模式，逐条计算 NT 哈希并与挑战响应比对，无需先用 genkeys 生成哈希库。
`asleap -C <CHALLENGE_HEX> -R <RESPONSE_HEX> -f <HASH_DB> -n <INDEX_FILE>`
条件：已有预计算哈希库且希望直接查表，而非逐条跑 ASCII 字典时使用；`-C`/`-R` 同样分别为 8 字节与 24 字节冒号分隔十六进制。
作用：`-C`/`-R` 输入挑战与响应，`-f`/`-n` 查表匹配；源码中 `-W` 优先于 `-f`/`-n`，两种模式不要同时指定。

## 预期输出与失败分支

- `genkeys` 正常输出 `Generating hashes for passwords ...`、`N hashes written ...`、`Done.` 并生成 `<HASH_DB>` 与 `<INDEX_FILE>`，退出码 0；缺少 `-r`/`-f`/`-n` 时提示 `Must supply -r -f and -n` 并以非 0 退出；字典或输出路径不可写时报 `fopen` 错误。中断生成可能遗留 `genk-bucket-*.tmp`，核对后清理。
- `asleap` 成功提取并匹配时打印 `Captured LEAP exchange information:`、`username:`、`challenge:`、`response:`、`hash bytes:`、`NT hash:` 与 `password:`，退出码 0；16 进制长度分别为挑战 16、响应 48、hash bytes 4、NT hash 32。
- 字典未覆盖或未匹配：打印 `Could not find a matching NT hash.`、`Try expanding your password list.` 并以非 0 退出；无法从挑战响应恢复 NT 哈希末两字节时提示 `Could not recover last 2 bytes of hash`。
- 抓包到 EOF 未找到完整 LEAP/PPTP 交换、抓包文件不存在或无法打开、链路类型不受支持（`Unsupported pcap datalink type:`）时退出非 0；先用 `capinfos` 与 `tshark` 核对封装与 EAP 帧。
- `-C` 输入必须为 8 字节冒号分隔（23 个字符）、`-R` 必须为 24 字节冒号分隔（71 个字符）；长度不符时提示 `Incorrect challenge input length specified.` 或 `Incorrect response input length specified.` 并退出 1。
- `-W` 指向的字典不存在或不可读时 `fopen` 报错；`-f` 指向的文件不存在时提示 `Could not stat the dictionary file.`。恢复出的口令只写入受控结果，不写入仓库、工单或公开报告。

## 判读要点

- LEAP 使用改造的 MS-CHAPv2：AP 下发 8 字节挑战，客户端用 NT 哈希派生的 DES 材料生成 24 字节响应；asleap 通过穷举 2^16 种末段 DES 密钥恢复 NT 哈希末两字节，再查表或跑字典比对响应。无盐的 NT 哈希使离线字典核对成为可能，这不是无线网络可达性或配置扫描。
- `-f`/`-n` 是 genkeys 生成的哈希库与索引，`-W` 是 ASCII 字典模式；对同一批抓包重复测试时优先预计算哈希库；源码判定 `-W` 非空时走字典模式，会忽略 `-f`/`-n` 查表。
- 本卡只覆盖离线 pcap 与 `-C`/`-R` 手动输入，不涉及伪造 AP、去认证或发送任何无线帧；如需主动测试必须另行获得授权并使用独立场景卡。
- Airopeek `.apc` 等格式先转换为 libpcap；普通以太网抓包不受支持，需要提供 802.11 monitor/radiotap 抓包。
- 恢复口令、用户名、挑战响应与抓包属于敏感数据；仅保留必要证据，报告中脱敏，不提交真实凭据。

## 对应检测观测

- 无线控制器/AP/RADIUS：关注 EAP Type 17（LEAP）认证尝试；已迁移到 PEAP/TTLS/EAP-TLS 的网络出现 LEAP 认证、重复失败或同一账号异常成功应核查。LEAP 已被 Cisco 视为弱认证方式。
- WIDS/WIPS 与流量分析：被动检测 802.11 管理帧/数据帧中的 EAP-LEAP 挑战响应交换、异常客户端去认证或 Rogue AP（后者来自其他主动工具，不属于本卡）；用 `tshark -Y 'eap'` 核对 EAP Type 与认证顺序。
- 端点审计：`genkeys`/`asleap` 进程与命令行、对 `<CAPTURE_FILE>`/`<HASH_DB>`/`<INDEX_FILE>`/`<WORDLIST>` 的读取、`genk-bucket-*.tmp` 临时文件创建与清理；EDR 可关联离线核对起止时间。
- 数据保护与验证：抓包、哈希库、索引、字典与恢复口令应限制访问并在完成后清理；核对抓包时间窗、BSSID/账号与授权记录一致，避免把合法授权测试误判为攻击。

## 相关

- [WPA离线测试.md](WPA离线测试.md)、[检测观测.md](检测观测.md)、[无线网卡与监听.md](无线网卡与监听.md)。
- [无线命令卡索引](README.md)、[无线与射频安全总览](../../README.md)。
- 命令卡格式与边界见 [数据契约](../../../../../项目文档/数据契约.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：asleap README 与 `asleap.c`、`genkeys.c`（joswr1ght/asleap），<https://github.com/joswr1ght/asleap>，固定提交 `d3f4ff4941625169e0b2b2dfd434c8c90f5d56b5`；取得 2026-12-26；许可 GPL-2.0（仅核对参数、输出与源码行为，未复制代码）。
- 来源：asleap 工具页（Kali Linux），<https://www.kali.org/tools/asleap/>；版本 asleap 2.5 / genkeys 2.5 `-h` 输出与示例；取得 2026-12-26；仅核对参数说明与输出格式。
- 来源：asleap 维护分支（OscarAkaElvis/asleap），<https://github.com/OscarAkaElvis/asleap>；提交 `aa434293b6108bce5bf6bb29629ad0be6dc881ec`；取得 2026-12-26；仅登记来源，未复制代码。
- 证据状态：文档核对；未对真实无线网络抓包，也未在本机运行 `genkeys`/`asleap`/`tshark` 实测。
