# SNMP Community 与 LDAP 绑定口令测试（R-KALI-079）

- 服务：SNMP（UDP 161）与 LDAP（389/tcp，LDAPv2/v3 简单绑定） ｜ 端口：UDP 161、TCP 389（自定义 `<PORT>`） ｜ 动作：对授权设备的 SNMP community 字符串与目录简单绑定做低并发字典验证，判定读写权限与版本边界 ｜ 工具：`hydra`、`medusa` ｜ 适用系统与版本：Linux（Kali Rolling 包入口；hydra 9.9、medusa 2.3；按 hydra v9.9 `hydra-snmp.c`/`hydra-ldap.c`/`hydra.c`、medusa 2.3 `snmp.c` 与官方文档核对） ｜ 前提：目标已授权并限定时间窗；SNMP 默认只做 READ GET，WRITE/SET 必须单独明确授权；LDAP 使用目录接受的绑定 DN 而非裸用户名，389 明文绑定只在授权网络或隔离环境进行；UDP 无握手，错误 community 与网络阻断同样表现为无响应；域用户枚举/低次数口令喷洒见 [Kerbrute.md](Kerbrute.md) 与 K09 边界 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<DN>`、`<USER>`、`<PASSWORDS>`、`<OUT>` ｜ 证据状态：文档核对

## SNMP community 测试

`hydra -P <PASSWORDS> -t 4 -f -o <OUT> snmp://<TARGET_IP>`
条件：授权设备使用 SNMPv1、需要核对 community 字符串读权限时使用；模块只用 `-p/-P`，不要同时加 `-l/-L` 或组合文件 `-C`；默认 READ 发 SNMP GET sysDescr，先用小字典并确认 UDP 161 可达。
作用：`-P` 把字典作为 community 候选、`-t 4` 低并发、`-f` 首个命中即停、`-o <OUT>` 保存命中；`snmp://` 默认端口 161；命中时 hydra 以 `[<PORT>][snmp] host: <TARGET_IP> ...` 形式输出对应 community 字符串。
`hydra -P <PASSWORDS> -t 4 -f -o <OUT> -m 2 snmp://<TARGET_IP>`
条件：目标使用 SNMPv2c community 时使用；`-m 2` 是版本 2（v2c）模块选项（等价 `-m 2:READ`），不要与 `-m WRITE` 混用；同样不要加 `-l/-L`。
作用：`-m 2` 将 SNMP 版本字段改为 v2c 并保持 READ GET sysDescr；其余参数同上。SNMPv3（`-m 3`）仍为 beta，限制见失败分支。
`medusa -h <TARGET_IP> -n <PORT> -u <USER> -P <PASSWORDS> -M snmp -m VERSION:2C -m TIMEOUT:2 -O <OUT>`
条件：授权设备需用 medusa 2.3 的 SNMP 模块核对 community 时使用；默认 VERSION 1、READ，`-m VERSION:2C` 切到 v2c；`-u` 仍需给一个占位值但模块不使用用户字段；`-m ACCESS:WRITE` 会发 SET 回写 sysLocation（模式虽写回原值也属于写操作），只有明确授权写测试时才能使用，默认 READ 不发 SET。
作用：`-h` 单目标、`-n` UDP 端口（默认 161）、`-P` community 字典、`-M snmp` 模块、`-m TIMEOUT:2` 等待 UDP 响应秒数、`-O <OUT>` 追加日志；模块批量发送 GET sysLocation 请求后在超时窗口内收集响应，命中时对应 community 出现在命中记录。

## LDAP 简单绑定测试

`hydra -l <DN> -P <PASSWORDS> -s <PORT> -t 4 -f -V -o <OUT> ldap3://<TARGET_IP>`
条件：授权目录允许 LDAPv3 简单绑定、需要核对单个绑定 DN 的口令强度时使用；`<DN>` 是目录接受的绑定 DN（不是裸用户名；如 AD 的完整 DN，具体写法按目录 schema 核对）；多 DN 用 `-L` 文件，或用 `-m <DN>` 固定单个 DN（`-l`/`-L`/`-m` 互斥）；389 明文简单绑定只在授权网络或隔离环境进行。
作用：`ldap3://` 选择 LDAPv3 简单绑定（默认端口 389），`-s <PORT>` 改端口、`-t 4` 低并发、`-f` 首个命中即停、`-V` 显示尝试、`-o <OUT>` 保存命中；hydra 将 `-l` 的值作为绑定的名称字段发送，密码来自 `-P`；命中以 `[ldap] host: <TARGET_IP> login: <DN> password: ...` 形式输出。
`hydra -l <DN> -P <PASSWORDS> -s <PORT> -t 4 -f -o <OUT> ldap2://<TARGET_IP>`
条件：目标仅支持 LDAPv2 简单绑定、需要兼容旧目录时使用；现代目录优先 `ldap3://`，版本不匹配会报 `Invalid protocol version, you tried ldap2, better try ldap3`（或反向提示）。
作用：`ldap2://` 选择 LDAPv2 简单绑定，默认端口 389；`-l` 仍为绑定 DN、`-P` 为口令字典，其余参数同上；`ldap://` 服务名本身会被 hydra 9.9 拒绝并要求改用 `ldap2`/`ldap3`。

## 预期输出与失败分支

- SNMP 命中输出：hydra 打印 `[<PORT>][snmp] host: ...` 及 community；medusa 在命中记录中把 community 放在口令字段。LDAP 命中输出：hydra 打印 `[ldap] host: ... login: <DN> password: ...`。未命中只说明字典未覆盖，不等于口令或 community 强度足够。
- SNMP UDP 特性：错误 community 通常无任何响应，与 UDP 161 不通、ACL 丢弃、超时太短无法区分；先确认目标服务正常响应，再调整 `TIMEOUT`/`SEND_DELAY` 和小字典。hydra 默认 GET `sysDescr`，medusa 固定 GET `sysLocation`；设备 view/ACL 不暴露对应 OID 时可能漏报。
- SNMP 写操作边界：hydra 9.9 的 `-m WRITE` 会发送 SET，把 `sysName`（1.3.6.1.2.1.1.5.0，设备名称）设为固定值 `Hydra`，会改变设备配置，禁止在普通 community 审计中使用；medusa 的 `-m ACCESS:WRITE` 会读取当前 `sysLocation`（1.3.6.1.2.1.1.6.0）再发 SET 写回同值，仍是写操作，仅在明确授权时使用。本卡命令默认均为 READ。
- SNMPv3 边界：hydra `-m 3` 仍提示 beta；同时给登录与口令时走 MD5/SHA 认证（AuthNoPriv），只给一端时按 NoAuthNoPriv 处理；帮助虽列 DES/AES，但 hydra 9.9 主程序会以 `The SNMPv3 module so far only support authentication (md5/sha), not yet encryption` 拒绝加密组合。medusa `snmp` 模块只覆盖 v1/v2c。
- LDAP 服务名与版本：候选 `ldap://<TARGET_IP>:389` 在 hydra 9.9 中会直接报 `Please select ldap2 or ldap3 for simple authentication or ldap3-crammd5 or ldap3-digestmd5` 并退出；改用 `ldap3://`（LDAPv3）或 `ldap2://`（LDAPv2）。`-l`/`-L` 与 `-m` 同时给出会报 `you may only use one of -l, -L or -m`。
- LDAP 绑定错误：报 `Invalid DN Syntax` 时 `<DN>` 语法或转义不对；报 `Confidentiality required, TLS has to be enabled` 或 `Can't use TLS` 时目录要求 TLS/StartTLS，需改用授权环境中的 LDAPS/StartTLS 入口，不要继续明文重试；报 `Protocol invalid`/`unknown LDAP response` 时核对端口、服务类型与 LDAP 版本；裸用户名通常不能直接作为简单绑定的 DN。
- LDAP 匿名与边界：简单绑定有匿名（无用户无口令）、未认证（仅用户）和用户/口令认证三种模式，匿名绑定成功不代表口令弱；测试前用错误口令确认服务端实际返回码 49/34/13 等；域内用户名枚举、Kerberos 预认证枚举与低次数域口令喷洒属 K09，见 [Kerbrute.md](Kerbrute.md)，不要用 LDAP 绑定测试替代域喷洒。
- 输出与凭据：`-o <OUT>`/`-O <OUT>` 结果、命令行、shell 历史与进程列表可能包含真实 community、绑定 DN、口令；只在受控目录保存并在结束后按敏感材料清理。

## 对应检测观测

- SNMP 侧：UDP 161 上高频 GET（hydra 查 `sysDescr`，medusa 查 `sysLocation`）及可能的 SET；错误 community 可能被静默丢弃，设备侧仅记录成功请求或启用 SNMP 认证失败日志/IDS 告警；WRITE 测试会产生 SET 事件与配置变化（hydra 写 `sysName`、medusa 回写 `sysLocation`）。
- LDAP 侧：389/tcp 重复 bind 请求与 resultCode 49（无效凭据）、34（无效 DN）、13（需保密/TLS）；目录审计日志与 AD 的 4625/4776 等认证失败记录可按来源 IP、DN、时间窗关联；绑定成功出现 0 结果码及后续查询行为。
- 端点与产物：测试机出现 `hydra`/`medusa` 进程、UDP 161 或 TCP 389 连接峰值；输出文件与日志保存 community/绑定口令，属于敏感产物。

## 来源与许可

- 本卡为文档核对：按上游源码、官方手册与 Kali 工具页核对命令、默认值与边界；未对真实 SNMP/LDAP 服务执行口令测试。项目自行补写，教程文字 MIT 许可。
- 来源：hydra v9.9 `hydra-snmp.c`（SNMP GET/SET 报文、版本/读写选项），<https://github.com/vanhauser-thc/thc-hydra/blob/v9.9/hydra-snmp.c>；hydra v9.9 `hydra-ldap.c`（LDAP 绑定流程、版本与错误分支），<https://github.com/vanhauser-thc/thc-hydra/blob/v9.9/hydra-ldap.c>；hydra v9.9 `hydra.c`（服务名、选项限制与 SNMPv3 加密拒绝逻辑），<https://github.com/vanhauser-thc/thc-hydra/blob/v9.9/hydra.c>；Kali `hydra` 包信息（9.9-1），<https://pkg.kali.org/pkg/hydra>；medusa 2.3 `src/modsrc/snmp.c` 与文档（VERSION/ACCESS/TIMEOUT、READ/WRITE 行为），<https://github.com/jmk-foofus/medusa/blob/master/src/modsrc/snmp.c>、<https://jmk-foofus.github.io/medusa/medusa-snmp.html>；Kali `medusa` 工具页，<https://www.kali.org/tools/medusa/>；取得 2026-12-28；仅核对参数与行为，未复制源码；许可按上游仓库：hydra AGPL-3.0、medusa GPL-2.0。
