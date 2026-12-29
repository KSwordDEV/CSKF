# SMB 服务口令与匿名/空口令测试（R-KALI-077）

- 服务：SMB/CIFS 文件共享（非域侧本地账户、匿名/空口令会话） ｜ 端口：445/tcp（SMB 直连，自定义 `<PORT>`；NetBIOS 139/tcp 仅旧式回退） ｜ 动作：对授权 SMB 服务做本地账户口令字典、空口令与匿名会话检测，核对 SMBv1/v2/3、签名与认证方言边界 ｜ 工具：`hydra`、`medusa`、`ncrack`、`patator` ｜ 适用系统与版本：Linux（Kali Rolling 包入口；hydra 9.9（含 smb/smb2）、medusa 2.3、ncrack 0.7、patator 1.1.0；按上游源码、官方文档与 Kali 包核对；patator 的 `smb_login` 依赖 `impacket`） ｜ 前提：目标已授权并限定时间窗；本卡仅做非域侧/本地账户与匿名/空口令测试，域账户枚举/喷洒归 K09（见 [Kerbrute.md](Kerbrute.md)），不要用默认双查或域参数误触域控；先核对 SMB 协议版本、签名/加密要求、账户锁定与连接限制；小字典、低并发；匿名/guest/空口令命中属于配置发现，按敏感材料保护 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASSWORDS>`、`<WORKGROUP>`、`<OUT>` ｜ 证据状态：文档核对

## hydra（smb / smb2）

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 1 -f -V -o <OUT> -m "local ntlmv2" smb://<TARGET_IP>`
条件：授权 SMB 服务支持 SMBv1 且不强制签名、需测本地账户口令时使用；`-m "local ntlmv2"` 将范围限定 LOCAL 并使用 NTLMv2（默认同时测试 local 与 domain，可能触达域控；默认认证方言 NTLM 也常被现代 Windows 拒绝）；hydra 会自动把 smb 任务降为 1；目标不支持 SMBv1 或要求签名时探测阶段直接报错。
作用：`-l`/`-P` 用户与字典、`-s` 端口（默认 445）、`-t 1`、`-f` 首个命中即停、`-V` 显示尝试、`-o <OUT>` 保存结果；`smb://` 选 raw SMB 模块（SMBv1），`-m` 支持 `local`/`domain`/`other_domain:值`、`ntlmv2`/`ntlm`/`lmv2`/`lm`、`hash`/`machine`；命中按 hydra 标准 found 行输出。
`hydra -l <USER> -e n -s <PORT> -t 1 -f -V -o <OUT> -m "local ntlmv2" smb://<TARGET_IP>`
条件：只需检查单个授权本地/guest 类账户是否允许空口令时使用；`-e n` 额外尝试空口令，无需 `-P`；不要把 `-e n` 与整张用户表或 `-e nsr` 组合，以免额外锁定；SMBv1/签名前提同上。
作用：`-e n` 为每个登录名追加空口令候选；空口令有效时按命中输出（即使 GPO 禁止空口令网络登录，源码对对应状态仍会报 `Valid password, GPO Disabling Remote Connections Using NULL Passwords`）；匿名会话成功会打印 `Invalid account (Anonymous success)` 并跳过、不进入命中文件，需从 stdout/终端单独记录（源码经 `hydra_report(stdout, ...)` 输出）。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 1 -f -V -o <OUT> -m "workgroup:{<WORKGROUP>}" smb2://<TARGET_IP>`
条件：授权 SMB 目标禁用 SMBv1 或需要 SMBv2/3 时使用；hydra 9.9 需编译 libsmbclient（Kali 包依赖 libsmbclient0；缺少时报 `Compiled without LIBSMBCLIENT support, module not available!`）；该模块是高层次 libsmbclient 封装，通过尝试打开 IPC$ 判定，准确度低于 `smb` 模块，可能误报或漏报；`-m "workgroup:{<WORKGROUP>}"` 设置工作组（默认 WORKGROUP，括号不能省），不适用于域喷洒（归 K09）。
作用：`smb2://` 通过 libsmbclient 协商 SMBv1/v2/v3（受系统 `smb.conf` 的 min/max protocol 影响）；`-m` 还支持 `netbios:{...}` 与 `nthash:true|false`；`-s` 端口默认 445，`-t 1` 低并发，`-f`/`-V`/`-o <OUT>` 同前；命中按 hydra 输出，需与目标日志/单组凭据交叉核对后下结论。

## medusa（smbnt）

`medusa -h <TARGET_IP> -n <PORT> -u <USER> -P <PASSWORDS> -M smbnt -m GROUP:LOCAL -m MODE:SMB2 -m AUTH:LMv2 -t 2 -O <OUT>`
条件：授权 SMB 本地账户口令字典测试；`GROUP:LOCAL` 限定本地账户（默认即 LOCAL；`GROUP:DOMAIN`/`GROUP:BOTH` 会触达域认证，属 K09）；`MODE:SMB2` 强制 SMBv2（旧目标可用 `MODE:AUTO`/`MODE:NETBIOS`；默认 AUTO 在 445 上先试 SMBv1 再试 SMBv2，445 不通才回退 NetBIOS 139）；`AUTH:LMv2` 为模块默认可用的认证级别（medusa 2.3 的 `AUTH:NTLMv2` 在源码中直接禁用并报错，不能用于本卡命令；目标拒绝 LMv2 时改用上方 hydra `ntlmv2` 或 patator 并核对日志）；`-n <PORT>` 默认 445，显式指定可避免回退 139；`-t 2` 低并发。
作用：`-h`/`-n`/`-u`/`-P`/`-M smbnt`/`-m`/`-t 2`/`-O <OUT>` 追加日志；模块在 Session Setup AndX 后对 ADMIN$ 发起 Tree Connect 判断权限，命中输出 `ACCOUNT FOUND: [smbnt] ... [SUCCESS (ADMIN$ - Access Allowed|Access Denied|Share Unavailable)]`；另有 `-m PASS:HASH`（NTLM 哈希）与 `-m PASS:MACHINE`（机器名作口令），不属于普通口令字典。
`medusa -h <TARGET_IP> -n <PORT> -u <USER> -e n -M smbnt -m GROUP:LOCAL -m MODE:SMB2 -m AUTH:LMv2 -t 2 -O <OUT>`
条件：单个授权本地/guest 类账户的空口令测试；`-e n` 额外尝试空口令，无需 `-P`；`<USER>` 填授权测试账户；其他参数与边界同上；匿名空用户名会话不是本模块的专门入口，优先用 patator 的匿名模式或单独核对。
作用：`-e n` 在正常口令之外追加空口令；命中输出 `ACCOUNT FOUND: [smbnt] ... Password:  [SUCCESS ...]`（口令字段为空）；若服务端禁用空口令或账户被锁定则按失败处理，并检查服务端日志。

## ncrack（smb / smb2）

`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv -oN <OUT> smb://<TARGET_IP>:<PORT>`
条件：授权 SMBv1/raw TCP 目标、本地账户小字典测试；ncrack 0.7 服务表含 `smb 445/tcp`、`smb2 445/tcp`（man 注明 SMB 模块走 raw TCP、NetBIOS 尚未支持），端口直接写在 URL（如 `smb://<TARGET_IP>:445`）；候选行的 `-p 445` 不是端口参数，`-p` 是服务列表（如 `smb`/`smb2`），不要照抄；`--connection-limit 1` 低并发。
作用：`smb://` 选择 raw SMBv1 模块；`--user` 逗号分隔用户名列表（单用户即一个用户名）、`-P` 口令字典、`--connection-limit 1` 总并发上限、`-vv` 详细日志、`-oN <OUT>` 保存普通文本结果（没有 `-o`/`-M`；XML 用 `-oX`）；以 `NT_STATUS_SUCCESS` 判命中并输出 `Discovered credentials ...`；匿名/guest 登录也可能返回成功，需按上下文作为配置发现而非普通口令命中记录。
`ncrack --user <USER> -P <PASSWORDS> --connection-limit 1 -vv -oN <OUT> smb2://<TARGET_IP>:<PORT>`
条件：授权 SMB2 目标、SMBv1 已禁用时使用；ncrack 0.7 服务表含 `smb2 445/tcp`；模块源码只协商 SMB 2.1（Dialect 0x0202），不覆盖 SMB3-only、强制签名或加密的目标；NTLMSSP 上下文域为空，按本地/空域账户测试，域认证归 K09；保持 `--connection-limit 1`。
作用：`smb2://` 选择 SMB2 模块，流程为 SMB2 NEGOTIATE 与 SESSION_SETUP；`NT_STATUS_SUCCESS` 判命中、`NT_STATUS_LOGON_FAILURE` 判失败；`--user`/`-P`、`--connection-limit 1`、`-vv`、`-oN <OUT>` 同前；目标仅支持 SMB3/签名加密而握手失败时不要继续扩字典，改用匹配目标的工具核对。

## patator（smb_login）

`patator smb_login host=<TARGET_IP> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1 -x ignore:fgrep='unknown user name or bad password'`
条件：授权 SMB 本地账户测试，patator 1.1.0 的 `smb_login` 依赖 `impacket`；模块默认端口 139，SMB 直连必须显式 `port=445`（或 `<PORT>`）；`user` 单用户 + 字典、`domain` 默认空（不传 domain）；协议协商与 SMB2/3 支持取决于 impacket 版本与目标，先用单组错误凭据核对失败消息（常见 `unknown user name or bad password`）再启用过滤；`--threads=1` 低并发。
作用：`host`/`port`/`user`/`password` 为模块参数，`password=FILE0 0=<PASSWORDS>` 读取字典、`--threads=1` 单线程；底层用 impacket `SMBConnection`，成功返回 code `0` 与 `域\主机 (OS)`，失败返回十六进制 NT 错误码与文本消息；`-x ignore:fgrep=...` 过滤失败行；模块还支持 `domain=` 与 `password_hash=`（Windows/域/哈希认证不在本卡非域口令范围）。
`patator smb_login host=<TARGET_IP> port=<PORT> --threads=1`
条件：需要验证匿名/空用户名空口令会话是否被接受时使用（仅授权非域目标）；不提供 `user` 参数时，源码在 `user is None` 分支执行 `fp.login('', '')`，所有参数均为静态值，patator 只执行一次；若服务端把匿名映射为 guest，也可能返回成功，应按“匿名/guest 会话暴露”而非弱口令记录；先核对目标匿名/guest 策略。
作用：`host`/`port` 为静态模块参数，`--threads=1`；成功返回 code `0` 与 `域\主机 (OS)`，失败返回错误码/NT 错误消息；无 payload 集合时 patator 以单个静态组合执行一次（源码 `total_size=1`）；检查结果与目标审计日志、SMB 配置交叉确认。

## 预期输出与失败分支

- 命中与匿名区分：hydra/medusa/patator 的 code `0`/`ACCOUNT FOUND` 可能来自空口令、匿名或 guest 映射；SMB 匿名会话（空用户名/空口令）与“某账户空口令”是不同问题，需分别记录。Hydra `smb` 对匿名连接打印 `Invalid account (Anonymous success)` 并跳过（不写入 `-o`）；Patator 匿名命令 code `0` 只说明会话成功；Ncrack 以 `NT_STATUS_SUCCESS` 判成功，也可能包含匿名/guest。
- Hydra `smb` 边界：仅支持 SMBv1，且不支持要求签名的目标；探测失败会报 `target smb://<TARGET_IP>:<PORT>/ does not support SMBv1`、`requires signing which we do not support`、`could not connect`/`no reply`；默认账号范围为 `BOTH`，非域测试必须用 `-m "local"` 或 `-m "local ntlmv2"`；登录名含 `\` 或 `/` 会警告用 `-m` 传域；`smb` 会自动把并发降到 1。Hydra `smb2` 缺 libsmbclient 会报 `Compiled without LIBSMBCLIENT support, module not available!`，`-m` 缺 `}` 报 `missing closing brace`，且高层次 IPC$ 探测存在误报/漏报，不能只凭单次 found 采信。
- Medusa `smbnt` 边界：`GROUP:DOMAIN`/`BOTH` 可能经主机向域控认证，非域测试保持 `GROUP:LOCAL`；`MODE:SMB2` 强制 SMBv2（源码调用 `SMB2NegProt`，模块说明为 `SMBv2-only`），`MODE:AUTO` 会依次尝试 SMBv1/SMBv2 并在 445 失败时回退 139；`PASS:HASH`/`PASS:MACHINE` 不是普通口令；`ACCOUNT FOUND ... (ADMIN$ - Access Denied)` 表示口令有效但非管理员，`Share Unavailable` 表示无法判断权限，不能都写成管理员命中。medusa 2.3 的 `AUTH:NTLMv2` 已禁用，实际会报 `NTLMv2 support currently disabled...`，本卡命令改用默认/显式 `AUTH:LMv2`；目标拒绝 LMv2 时换 hydra `ntlmv2` 或 patator 并核对目标日志。
- Ncrack 边界：`-p` 是服务列表不是端口，端口用 `smb://<TARGET_IP>:<PORT>`/`smb2://<TARGET_IP>:<PORT>`；`-oN`/`-oX`/`-oA` 是输出选项，没有 `-o` 或 `-M`；`smb` 仅 raw SMBv1、NetBIOS 未支持；`smb2` 仅协商 SMB 2.1，SMB3-only/签名/加密目标可能失败；恢复文件 `~/.ncrack/restore.*` 与 `-oN` 文件含目标/凭据。
- Patator 边界：默认端口 139，SMB 必须写 `port=445`；`smb_login` 依赖 `impacket`，缺失时 `patator --help`/运行会报缺少模块；`user=None` 静态匿名命令只执行一次，不产生字典循环；`-x ignore:fgrep=...` 必须匹配实际失败消息；impacket 对 SMBv2/3/签名/加密的支持随版本和目标变化；`password_hash`/`domain` 属于域/哈希场景（K09）。
- 协议与防护：SMBv1 已在新系统禁用，NTLMv1/LMv2 常被拒绝，SMB 签名/加密要求会让旧模块握手失败；guest/匿名访问常被策略禁用；空口令还受 Windows GPO 限制。协议/策略不匹配时按失败处理，不要据此判断口令强；账户锁定、连接限制和失败日志要求先以单组错误凭据确认基线，再小字典低并发。域用户枚举/喷洒见 [Kerbrute.md](Kerbrute.md)。
- 输出与凭据：`-o <OUT>`、`-O <OUT>`、`-oN <OUT>`、`-V` 终端输出、patator 日志、`~/.ncrack/restore.*` 与 shell 历史含真实账户/口令或目标列表，只在受控目录保存并结束后清理。

## 对应检测观测

- Windows/域侧认证事件：Security 4625（网络登录失败，登录类型 3）、4776（NTLM 凭据验证失败，若涉及域控）、4624（成功网络登录）、4740（账户锁定）；SMB 服务端审计/Operational 日志中的匿名/guest 登录、会话建立与 ADMIN$ 树连接（medusa 会尝试 ADMIN$）。
- 网络与时序：单一来源 IP 对 445/tcp 的重复 SMB NEGOTIATE/SESSION_SETUP，伴随失败认证/锁定事件；旧式客户端可能触发 SMBv1/NTLMv1 协商失败或签名/加密握手错误；配置了回退时可见 139/tcp NetBIOS 尝试；大量失败节奏与字典测试窗口对应。
- 端点与产物：测试机出现 `hydra`、`medusa`、`ncrack`、`patator` 进程及连接/CPU 峰值；输出文件、日志、ncrack 恢复文件与终端记录含真实 SMB 凭据，属于敏感产物。工具细节见 [hydra.md](hydra.md)、[medusa.md](medusa.md)、[ncrack.md](ncrack.md)、[patator与crowbar.md](patator与crowbar.md)。

## 来源与许可

- 本卡为文档核对：按上游源码、官方手册与 Kali 工具页核对命令、默认值与边界；未对真实 SMB 服务执行口令或匿名/空口令测试。项目自行补写，教程文字 MIT 许可。
- 来源：hydra v9.9 `hydra-smb.c`、`hydra-smb2.c`、`hydra.c`（SMBv1/smb2 模块、LOCAL/NTLMv2 选项、探测与默认端口），<https://github.com/vanhauser-thc/thc-hydra/tree/v9.9>；Kali hydra 包信息（9.9-1，依赖 libsmbclient0），<https://pkg.kali.org/pkg/hydra>、<https://www.kali.org/tools/hydra/>；medusa 2.3 `src/modsrc/smbnt.c`（GROUP/LOCAL、MODE:SMB2、AUTH、NTLMv2 禁用、ADMIN$ 判读与端口回退），<https://github.com/jmk-foofus/medusa/blob/2.3/src/modsrc/smbnt.c>；Kali medusa 工具页，<https://www.kali.org/tools/medusa/>；Ncrack 0.7 `modules/ncrack_smb.cc`、`modules/ncrack_smb2.cc`、`ncrack-services` 与 Ncrack Reference Guide（SMB/SMB2、`smb`/`smb2` 服务、raw TCP、无 NetBIOS），<https://github.com/nmap/ncrack/tree/0.7>、<https://nmap.org/ncrack/man.html>；patator 1.1.0 `src/patator/patator.py`（`SMB_login` 的默认端口、匿名 `user is None` 分支、impacket 依赖与输出字段），<https://github.com/lanjelot/patator/blob/master/src/patator/patator.py>；取得 2026-12-28；仅核对参数与行为，未复制源码；许可按上游仓库：hydra AGPL-3.0、medusa GPL-2.0、Ncrack 属 Nmap 项目（许可见 <https://nmap.org/book/man-legal.html>）、patator GPL-2.0。
