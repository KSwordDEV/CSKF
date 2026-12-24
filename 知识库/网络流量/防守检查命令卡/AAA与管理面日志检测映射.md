# AAA 与管理面日志检测映射（B-DEEP-081）

面向网络设备 Syslog 设施/级别基线、TACACS+ 命令计费（command accounting）、RADIUS Accounting-Request 字段核对、配置变更与命令执行告警规则方向及合规留存映射。细化 [网络设备检查卡](网络设备.md)（B-CHK-32）与边界审计项。本卡命令只读取日志文件、监听套接字与设备运行状态，不修改 `syslog`、`aaa accounting` 或 RADIUS 服务器配置。

适用系统与版本：Syslog（RFC 3164 传统格式与 RFC 5424 格式）、tac_plus F4.0.4.28（库内手册核对）及兼容 TACACS+ 实现、FreeRADIUS 3.2.x（库内 `raddb` 核对）及 Cisco IOS/IOS-XE、Cisco IOS-XR、Junos、华为 VRP 等网络设备；日志分析端为 Linux（bash、`awk`、`grep`、`journalctl`）或 Windows 采集转发端 ｜ 权限与前提：读取本地 syslog/tac_plus 计费/FreeRADIUS `radacct` 目录需对应文件读权限（常为 root 或 `adm`/`systemd-journal` 组）；设备侧查看日志与运行配置需只读账号（Junos `read-only` 类、Cisco 只读 privilege/TACACS 授权角色）；需事先开启设备 `logging host`、TACACS+ `accounting` 与 `commands` 计费、RADIUS `accounting` 外发，否则无数据可查 ｜ 完整命令：见 `## 完整命令`（Linux 日志与端口核对、Python 解析 tac_plus/RADIUS detail、设备只读 CLI） ｜ 预期输出或字段样例：syslog `<PRI>`（如 `<134>`=facility 16 local4 + severity 6 info）、tac_plus 计费行含 `task_id=`/`cmd=`/`service=shell`/`priv-lvl=` 或 `priv_lvl`、FreeRADIUS detail 块含 `Acct-Status-Type = Start`/`Stop`/`Interim-Update`、`Acct-Session-Id`、`Calling-Station-Id`、`User-Name`、设备日志 `%SYS-5-CONFIG_I`、`UI_COMMIT` 等 ｜ 失败或空结果判据：无权限报 `Permission denied`；UDP 514 无监听说明接收端未配置或未运行；命令计费无 `cmd=` 记录常因设备未配 `aaa accounting commands` 或 TACACS+ 服务端未启用 accounting；RADIUS 无 Stop 记录不表示会话仍在（可能丢包/源端口 NAT 超时）；设备无 `%SYS-5-CONFIG_I` 需先确认 `logging buffered`/`logging host` 与等级阈值 ｜ 对应事件与日志字段：见 `## 对应事件与日志字段`（PRI 解码、TACACS+ 计费键值对、RADIUS 属性编号、厂商 syslog mnemonic、日志路径 `<LOG_PATH>`、`<EVENT_ID>`） ｜ 来源与许可：RFC 5424、RFC 8907、RFC 2865、RFC 2866、tac_plus `tac_plus.conf.5.in`（本地固定提交，MIT）、FreeRADIUS 3.2 `raddb`（本地固定提交，GPLv2 独立归档）、Cisco/Juniper/Huawei 官方日志文档、GB/T 22239-2019 与《网络安全法》第二十一条；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用系统与版本

- **Syslog 格式**：RFC 3164（BSD syslog，如 `<134>Dec 24 03:04:05 <HOSTNAME> ...`）无显式 `MSGID` 与结构化数据，设备主机名与 RFC 3339 高精度时间戳在 RFC 5424（`<PRI>1 <TIMESTAMP> <HOSTNAME> <APP-NAME> <PROCID> <MSGID>`）中才标准固定。部分厂商输出非标准日期（如 Cisco `*Dec 24 03:04:05.123:` 星号表示时钟未同步，`Mar 1 00:00:12` 表示刚启动无时钟），解析前先做格式适配。
- **TACACS+**：TCP/49，报文主体经共享密钥混淆（RFC 8907），依赖链路安全时应配合 IPsec/MACsec 或限制管理网可达性；tac_plus 本地手册说明计费记录写入文件、`syslog`（**priority info**）或两者同时。`accounting syslog` 走 info 优先级意味着设备/转发器若只转发 warning 以上等级，会漏掉 tac_plus 计费日志。
- **RADIUS**：认证 UDP/1812、计费 UDP/1813（旧设备使用 1645/1646，核对端口映射）；计费报文不含口令字段（`User-Password` 仅出现在 Access-Request），但包含 `Acct-Input-Octets` 等计数器与接入会话元数据。RADIUS Accounting 对命令行审计的支持取决于厂商是否通过 VSA（如 Cisco `cisco-avpair` 的 `cmd=...`）扩展——标准 RADIUS 计费属性本身没有通用 `cmd` 属性。
- **版本差异**：Cisco `%SYS-5-CONFIG_I`、`%PARSER-5-CFGLOG_LOGGEDCMD`（archive 配置变更日志）在不同 IOS/IOS-XE 版本字段文本有差异；Junos 常用 `UI_COMMIT` 等消息标签；华为/VRP 命令审计与配置变更日志关键字按具体型号手册核对，本卡不强行写死未核对 mnemonic。

## 权限与前提

- 只读边界：不在网络设备执行 `configure terminal`、`clear logging`、`copy running-config startup-config`、`undebug` 或修改 `logging` 级别；不在服务器上重载 `tac_plus`/`freeradius` 配置。`radiusd -C` 只做配置语法检查（不启动监听、不写库），但部分部署下会读取证书权限，需具备对应读权限。
- 占位符：`<LOG_PATH>`、`<TAC_ACCT_PATH>`、`<RADIUS_DETAIL_DIR>`、`<TARGET_IP>`、`<DEVICE_IP>`、`<HOSTNAME>`、`<USER>`、`<MGT_SOURCE_IP>`、`<START_TIME>`、`<END_TIME>`、`<LOG_SSH_HOST>`。示例 IP 仅用私网或文档网段（`192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`）。
- 采集前提：TACACS+ 命令计费在设备侧常见对应 `aaa accounting commands <LEVEL> start-stop group tacacs+`（level 0–15；`exec` 记录会话起止，`system` 记录系统级事件）；若只配了 `exec` 计费，会出现“有登录起止但没有任何 `cmd=` 记录”的现象，这是配置范围问题而非用户没敲命令。

## 完整命令

### 1. Linux：Syslog / tac_plus 计费文件读取与 PRI 解码（只读）

```bash
# 1.1 确认本机接收端口监听情况（TACACS+ TCP/49、RADIUS UDP/1812/1813、Syslog UDP/514 或 TCP/514/6514）
ss -tulnp 2>/dev/null | grep -E ':(514|6514|49|1812|1813|1645|1646)\b'

# 1.2 统计指定时间窗内各 facility/severity 分布（以 RFC 3164/5424 行首 <PRI> 为例，Python 离线解析不依赖文件行序）
python3 - <<'EOF'
import re, collections
pri_names = {
    0: 'kern', 1: 'user', 2: 'mail', 3: 'daemon', 4: 'auth(sec)', 5: 'syslog', 6: 'lpr',
    7: 'news', 8: 'uucp', 9: 'clock', 10: 'authpriv(sec)', 16: 'local0', 17: 'local1',
    18: 'local2', 19: 'local3', 20: 'local4', 21: 'local5', 22: 'local6', 23: 'local7'
}
sev_names = {0: 'emerg', 1: 'alert', 2: 'crit', 3: 'err', 4: 'warning', 5: 'notice', 6: 'info', 7: 'debug'}
counts = collections.Counter()
with open('<LOG_PATH>', encoding='utf-8', errors='replace') as f:
    for line in f:
        m = re.match(r'^<(\d{1,3})>', line)
        if not m:
            counts['no_pri_header'] += 1   # 统计无 PRI 头的行，用于发现解析器转发改写格式
            continue
        pri = int(m.group(1))
        fac, sev = pri // 8, pri % 8     # RFC 5424：PRI = Facility*8 + Severity；注意 Facility 11–15 为非标准保留
        counts[f"{pri_names.get(fac, 'fac'+str(fac))}.{sev_names.get(sev, sev)}"] += 1
for k, v in sorted(counts.items()):
    print(f"{k}\t{v}")
EOF

# 1.3 检索设备配置变更与高权限命令相关 syslog（Cisco 常见 mnemonic 示例；按设备版本增删）
grep -E '%SYS-5-CONFIG_I|%PARSER-5-CFGLOG|%SYS-5-LOGIN|UI_COMMIT' '<LOG_PATH>' 2>/dev/null | tail -100
```

### 2. Linux：tac_plus 命令计费解析（按键值对提取，避免硬编码列号）

tac_plus 计费文件由 `<时间> <user> <host> <port> <rem_ip> ...` 固定前缀与后续 `key=value` 属性对构成，不同编译/版本的前缀分隔与属性名（如 `priv-lvl` 或 `priv_lvl`）有差异；用键值对提取比按空格取固定列稳健。同时核对库内手册提醒的 NFS 文件锁风险：计费文件应写本地文件系统而非 NFS。

```bash
# 2.1 查看 tac_plus 配置中计费落点（accounting file / accounting syslog）
grep -nE '^\s*accounting\s+(file|syslog)' /usr/local/etc/tac_plus.cfg /etc/tac_plus.conf 2>/dev/null

# 2.2 从 tac_plus 计费文件提取命令行与操作者（<TAC_ACCT_PATH> 换成实际计费文件）
python3 - <<'EOF'
import re
with open('<TAC_ACCT_PATH>', encoding='utf-8', errors='replace') as f:
    for line in f:
        if 'cmd=' not in line and 'task_id=' not in line:
            continue
        # 提取 key=value；兼容双引号包裹的空格值与裸值
        kv = dict((k, v[1:-1] if v.startswith('"') else v)
                  for k, v in re.findall(r'([\w-]+)=("(?:[^"\\]|\\.)*"|\S+)', line))
        cmd = kv.get('cmd', '')
        # 只展示非普通查看命令或全部命令前 120 条供人工基线核对
        print('\t'.join([
            kv.get('user', '<USER?>'), kv.get('rem_ip', kv.get('client', '')),
            kv.get('cmd', ''), kv.get('priv-lvl', kv.get('priv_lvl', '')),
            kv.get('task_id', ''), kv.get('status', kv.get('reply', ''))
        ]))
EOF
```

参数说明：`task_id` 用于把同一次命令的 start/stop 记录配对（若 start/stop 分开写）；`status`/`reply` 键名以实际文件为准，权限拒绝类记录需结合授权（authorization）日志中的 `FAIL`/`deny` 关键字搜索。

### 3. Linux：FreeRADIUS 计费 detail 文件解析与服务端配置核对（只读）

FreeRADIUS 启用 `detail` 模块后，计费记录按 `<RADIUS_DETAIL_DIR>/<NAS_IP>/detail-YYYY-MM-DD` 落盘，每个属性一行（形如 `\tAcct-Status-Type = Start`），块之间用横线分隔。读取已落盘的 detail 文件不会干扰正在运行的 RADIUS 服务。

```bash
# 3.1 配置语法检查（只读检查；不写数据库，不监听端口）
sudo radiusd -C 2>&1 | tail -40 || sudo freeradius -C 2>&1 | tail -40

# 3.2 查看 detail 模块是否启用及日志目录（本地默认模板见 freeradius/raddb/sites-available/default）
grep -nE '^\s*detail\b|^\s*accounting\s*\{|^\s*logdir\s*=' /etc/freeradius/3.0/radiusd.conf /etc/raddb/radiusd.conf 2>/dev/null | head -40

# 3.3 解析指定 NAS 的 detail 文件，输出会话起止与关键计费属性
python3 - <<'EOF'
import glob, re
# glob 展开某 NAS 的 detail 文件；多 NAS 时用 */detail-* 代替（注意目录通配范围）
files = sorted(glob.glob('<RADIUS_DETAIL_DIR>/*/detail-*'))
blocks, cur = [], {}
for path in files[-3:]:
    for raw in open(path, encoding='utf-8', errors='replace'):
        line = raw.strip()
        if set(line) == {'-'} or not line:
            if cur:
                blocks.append(cur); cur = {}
            continue
        if ' = ' in line:
            k, v = line.split(' = ', 1)
            v = v.strip('"')
            # 同名属性多次出现（如 Cisco-AVPair cmd 多次）时合并为列表字符串
            if k in cur:
                cur[k] = str(cur[k]) + ' | ' + v
            else:
                cur[k] = v
if cur:
    blocks.append(cur)
for b in blocks[-50:]:
    if b.get('Acct-Status-Type') in ('Start', 'Stop', 'Interim-Update') or 'cmd=' in str(b):
        print(b.get('Acct-Status-Type'), b.get('User-Name'), b.get('NAS-IP-Address', b.get('NAS-Identifier')),
              b.get('Calling-Station-Id'), b.get('Acct-Session-Id'), b.get('Acct-Session-Time', ''),
              b.get('Acct-Terminate-Cause', ''), [x for x in str(b.get('Cisco-AVPair', '')).split(' | ') if 'cmd' in x])
EOF
```

### 4. 网络设备侧只读命令（在设备 CLI 执行）

```cisco
! Cisco IOS / IOS-XE 只读检查
show running-config | include logging|aaa new-model|aaa accounting|tacacs|radius
show logging | include %SYS-5-CONFIG_I|%PARSER-5-CFGLOG|%TACACS|%RADIUS
show logging buffer | tail -200
show archive log config all        ! 需启用 archive log config；显示最近配置命令与修改者，只读展示
show users                         ! 查看当前登录会话、vty 编号与来源 IP（判断 <MGT_SOURCE_IP> 是否为运维终端/堡垒机）
```

```text
# Junos 只读检查（在 CLI 执行）
show system accounting              # 查看交互式会话命令记录（受 system accounting 配置开关与 TACACS/RADIUS 外发配置影响）
show configuration system accounting | display set
show log messages | match "UI_COMMIT|UI_CFG|LOGIN FAILED" | last 100
show configuration system syslog | display set
```

## 预期输出或字段样例

以下为合成样例，非真实生产日志：

1. **Syslog PRI 解码输出**：`<134>` 解码为 `local4.info`（facility 16 × 8 + severity 6 = 134）；`<165>` 解码为 `local5.notice`（20 × 8 + 5 = 165）；`<45>` 为 `auth(sec).notice`（5 × 8 + 5 = 45）。`no_pri_header` 计数持续增大说明中继代理转发了剥掉头部的纯文本。
2. **tac_plus 计费解析行**（合成）：`netops01  198.51.100.23  192.0.2.10  interface GigabitEthernet0/1 description uplink  88213  `（字段依次为 `user`、`rem_ip`、解析出的 `cmd`、`priv-lvl` 占位、`task_id`；不同 tac_plus 版本字段名 `rem_ip` 可能印在位置列中而非键值对，因此脚本同时兼容回退）。完整原始行示例形态：`<time_prefix> netops01 rtr1.example 2 198.51.100.23 ... task_id=88213 service=shell cmd="show running-config"`。
3. **FreeRADIUS detail 块（合成）**：
   ```text
   Acct-Status-Type = Interim-Update
   Session-Timeout = 3600
   Acct-Authentic = RADIUS
   User-Name = "netops01"
   NAS-Port-Type = Virtual
   Calling-Station-Id = "198.51.100.23"
   Called-Station-Id = "192.0.2.10"
   NAS-Port = 22
   NAS-Port-Id = "tty22"
   Acct-Session-Id = "8100004f"
   Acct-Input-Octets = 0
   Acct-Output-Octets = 1842
   NAS-Identifier = "rtr1.example"
   NAS-IP-Address = 192.0.2.10
   Acct-Session-Time = 120
   Cisco-AVPair = "cmd=show running-config"
   ```
   注意：标准 RADIUS 计费属性不含命令，上例中的 `Cisco-AVPair = "cmd=..."` 属于厂商扩展且只有设备配置了命令计费外发 RADIUS（部分平台用 RADIUS accounting 承载 exec/shell 命令、或仅 TACACS+ 支持命令计费）时才出现；Cisco 官方默认命令计费主要依赖 TACACS+，RADIUS 命令计费支持度需逐平台核对。
4. **设备 Syslog 样例（合成）**：
   - `<134>1 2026-12-24T03:15:09Z rtr1 SYS - - - %SYS-5-CONFIG_I: Configured from console by netops01 on vty0 (198.51.100.23)`
   - Junos 消息形态（合成）：`<HOSTNAME> mgd[<PID>]: UI_COMMIT: User '<USER>' requested 'commit' operation (comment: <COMMENT>)`

## 失败或空结果判据

| 现象 | 可能原因与排查顺序 | 不能得出的结论 |
| --- | --- | --- |
| 解析输出 `no_pri_header` 占比高 | 日志经过文件落盘中继（如 rsyslog 模板 `RSYSLOG_FileFormat` vs `TraditionalFileFormat`）、设备发到非标准采集器被重写头部 | 不能认为 PRI 均为 0；改按进程标签或 SIEM 已解析的 `facility`/`severity` 字段判断 |
| 有 SSH 登录日志、无 `cmd=` 命令计费 | ① 设备未配 `aaa accounting commands`（或仅配 `exec`）；② 只走本地登录 fallback 绕过 TACACS+（如 RADIUS/TACACS 服务器不可达触发本地账号登录）；③ tac_plus `accounting` 未配或指向 syslog 被 info 级别过滤；④ 用户在交互式编辑器/子 shell/脚本内执行，命令字符串未作为 `cmd` 提交 | 不能断言“用户未执行命令”；需补查设备 `%PARSER-5-CFGLOG`、本地配置哈希变化或终端侧审计 |
| tac_plus 文件存在但近期无新行 | 设备改用 `accounting syslog` 而未写文件；设备 source interface 变更导致 tac_plus ACL 拒绝；NFS 挂载下 `fcntl` 锁阻塞（手册明确提示 NFS 锁不可靠） | 不等于无运维操作，交叉核对设备 `show archive log config` |
| RADIUS 只有 `Start` 无 `Stop` | Accounting-Request 通过 UDP 发送（RFC 2866 规定重传与无响应处理），网络丢包、NAS 重启、计费服务端 `detail` 模块未写 SQL/文件、Accounting-On/Off 未发 | 不能判断会话仍在线；需结合 `Acct-Session-Time` 与下次 `Interim-Update` 超时判断 |
| RADIUS 出现 `Acct-Status-Type = Accounting-Off/On`（7/8） | NAS 设备重启或计费模块重启：设备应向 RADIUS 服务发送 Accounting-Off 并在启动后发 Accounting-On | 属状态通知而非用户会话计费；出现频繁 On/Off 需排查设备重启或 RADIUS 客户端配置变更 |
| 设备查不到 `%SYS-5-CONFIG_I` | `logging` 历史缓冲太小被覆盖、设备只把 notice 级别以上写 buffer 而配置了不同 `logging buffered` 级别、`no logging console`/`clear logging`（`clear logging` 本身应产生一条清除日志 `%SYS-4-SYS_CLEARLOG` 类提示， mnemonic 按平台核对） | 缓冲日志为空不代表长期无配置变更，必须查外发 SIEM 或配置哈希基线 |

## 对应事件与日志字段

### 1. Syslog severity / facility 基线映射

RFC 5424 §6.2 定义 `PRI = Facility × 8 + Severity`；Facility 0–23（11–15 为保留/非标准分配）、Severity 0–7（数值越小越严重）。

| Severity | 名称 | 网络管理面含义与典型场景 | 默认采集建议 |
| --- | --- | --- | --- |
| 0–2 | emerg / alert / crit | 设备宕机、硬件失效、内核崩溃、关键资源耗尽 | 必须外发并告警（P1/P2） |
| 3 | err | 协议错误、认证后端连接失败、配置解析失败、磁盘写入失败 | 必须外发；与源地址/账号聚合 |
| 4 | warning | 邻接关系异常告警、登录失败、环境告警（部分厂商把 LOGIN_FAILED 放在 warning） | 必须外发；认证失败按时间窗计数 |
| 5 | notice | **配置变更 `%SYS-5-CONFIG_I`、用户登录登出、接口状态变化** | 必须外发（很多安全审计关键事件是 notice，仅采 warning 以上会漏） |
| 6 | info | tac_plus 服务端 `accounting syslog` 记录、常规进程信息、部分接口事件 | 管理面审计必须外发或单独采集；高噪子模块按来源过滤 |
| 7 | debug | 协议调试（如 BGP/AAA debug） | 常态不采（量大且部分 debug 输出含报文敏感信息），仅在授权排障窗口临时开启 |

常见管理面 Facility 用途（非强制标准，以设备配置 `logging facility` 为准）：`kern(0)` 设备内核/转发异常、`daemon(3)` 路由守护进程（如 BIRD/FRR/BGP）、`auth(4)` 与 `authpriv(10)` 认证授权登录事件、`local0–local7(16–23)` 厂商自定义——Cisco 默认 syslog facility 为 `local7`，TACACS+/AAA 与接口日志常被配置到 `local4`/`local5`，因此**不要把 local4/local5 当普通信息而过滤掉**。

### 2. TACACS+ 命令计费与 RADIUS 计费字段对照

| 审计维度 | TACACS+（tac_plus 计费记录 / 设备侧审计） | RADIUS Accounting-Request（RFC 2866） |
| --- | --- | --- |
| 计费类型标志 | tac_plus 记录 flag 段：`start` / `stop` / `more`（事件或更新） | `Acct-Status-Type`（属性 40）：`1=Start`、`2=Stop`、`3=Interim-Update`、`7=Accounting-On`、`8=Accounting-Off` |
| 命令字段 | `cmd`（具体命令行字符串；`service=shell` 时有效）、`cmd-arg`（参数计数相关） | 无标准属性；若设备支持命令计费扩展，常以 VSA（如 `Cisco-AVPair` 内 `cmd=`，Vendor-Specific 属性 26，Vendor ID 9）出现，按平台核对 |
| 权限级别 | `priv-lvl`（0–15，取决于编码与厂商约定；库内 `tac_plus.conf.5.in` 列出 `priv_lvl` 类属性语义，字段拼写按实际落盘文本核对） | 无标准字段；部分厂商用私有 VSA（如 Cisco 私有属性 221 或 Filter-Id）表示 privilege，以设备字典核对 |
| 用户与来源 | `user`（登录账号）、`rem_ip`（运维终端真实源 IP，区别于 NAS 的 IP）、NAS 侧 `host`/`port` | `User-Name`(1)、`Calling-Station-Id`(31，终端/源标识)、`Called-Station-Id`(30，NAS 侧标识)、`NAS-IP-Address`(4)、`NAS-Identifier`(32)、`NAS-Port`(5)/`NAS-Port-Id`(87) |
| 会话追踪 | `task_id`（同一次命令/会话任务标识，用于 start/stop 配对）、`service`（`shell` 等）、`protocol` | `Acct-Session-Id`(44，计费会话唯一标识，必须保留全字符串防碰撞)、`Acct-Multi-Session-Id`(50，多链路会话关联) |
| 时间与用量 | 时间戳列、`elapsed_time`（连接或任务耗时秒数，stop 记录） | `Event-Timestamp`（属性 55，Event 时间戳，RADIUS 计费中可选）、`Acct-Delay-Time`(41，计费报文在网络中延迟秒数，>0 提示重传)、`Acct-Session-Time`(46，在线秒数)、`Acct-Input-Octets`(42)/`Acct-Output-Octets`(43)（注意计数器回绕或 Stop 时最终值累加语义） |
| 终止/异常原因 | 授权失败/命令拒绝在 TACACS+ Authorize 响应（PASS/ADD/FAIL）而非计费记录中，需合并采集授权日志 | `Acct-Terminate-Cause`(49)（如 `User-Request`、`Session-Timeout`、`Idle-Timeout`、`NAS-Request`、`Admin-Reset` 等数值枚举）；`Acct-Authentic`(45)：`1=RADIUS`、`2=Local`（出现 `Local` 说明走了本地后备认证） |

### 3. 配置变更事件与厂商日志标签映射

日志路径占位：`<SYSLOG_PATH>`（集中 syslog 归档，如 `/var/log/remote/<HOSTNAME>/<DATE>/syslog.log`）、`<TAC_ACCT_PATH>`、`<RADIUS_DETAIL_DIR>`、`<SIEM_INDEX>`；事件标识占位 `<EVENT_ID>`（网络 syslog 没有 Windows 数字事件 ID，`<EVENT_ID>` 在此映射到厂商 mnemonic 或消息标签）。

| 动作/事件 | Cisco IOS / IOS-XE | Junos | 华为/H3C（按型号核对） | 核心字段提取方向 |
| --- | --- | --- | --- | --- |
| 配置进入/提交变更 | `%SYS-5-CONFIG_I`（用户、来源 IP、console/vty 通道）；`%PARSER-5-CFGLOG_LOGGEDCMD`（archive 日志记录具体配置命令，需 `archive log config` + `logging enable`） | `UI_COMMIT`（执行 commit 的用户；评论 comment 可选）；命令记录 `show system accounting` / `UI` 日志（消息标签随版本核对） | 配置变更通知与命令审计日志（模块关键字常为 `SHELL`/`CONFIG`/`INFO`， mnemonic 写卡时核对） | `user`、`src_ip`（`198.51.100.x` 是否为批准堡垒机/跳板机）、`device_ip`、`raw_message`、命令文本 `cmd` |
| 命令执行与拒绝 | tac_plus 计费 `cmd=`、授权响应 `status=FAIL`（deny）、`%PARSER-3-BADENVVAR` 不相关（不用）；命令语法拒绝本地日志不完整 | `UI_COMMAND` 类命令审计记录（具体标签按版本核对）；TACACS 拒绝记录 | 命令审计日志中的 `command`、`result`（permit/deny） | `cmd`（关注 `reload`、`write`、`copy`、`erase`、`username`、`crypto`、`access-list`、`snmp-server community` 等高危配置词） |
| 登录失败 / 爆破 | `%SEC_LOGIN-5-LOGIN_FAILED`、`%AAA-3-AUTHENTICATION_FAILURE`（ mnemonic 随版本核对） | `SSHD_LOGIN_FAILED`（来源 IP）、`UI_LOGIN` 失败记录 | 登录失败告警日志（关键字 `login fail`/`authentication failed`，按设备模板核对） | `user`、`src_ip`、失败次数、时间窗 |
| 外部认证/计费不可达 | `%AAA-3-ACCT_LOW_MEM` 无关；关注 `TACACS-3-SERVER_DOWN` 或 `RADIUS` 超时/不可达告警（mnemonic 按版本核对） | `TACPLUS`/`RADIUS` 服务器不可达消息（`MSGD`/`AUTHD` 模块） | AAA 服务器不可达/切换日志 | 服务器不可达期间出现本地账号登录（`Acct-Authentic=Local`）是高价值组合信号 |

### 4. 告警规则与 KQL/SPL 查询方向（合成判据，未在靶场执行）

规则说明：以下 Sigma 示例针对解析后的网络 syslog 字段。不同采集管道把日志正文映射为 `message`、`Message` 或 `raw_message`，把来源设备 IP 映射为 `src_ip`/`DeviceIP`/`host_ip`；落地前需按目标 SIEM 管道字段重命名。`logsource` 中的 `product: network` 为示意分组标签，转换器需按现场映射。

规则 1：非批准来源或非授权账号触发网络设备配置变更（Syslog 文本匹配 `%SYS-5-CONFIG_I` 与 `UI_COMMIT`）

```yaml
title: Network Device Configuration Change from Unexpected Source or Account
id: 7c6d1e40-91f8-4b2d-a301-8e5c0d92c801
status: experimental
description: Detects device configuration changes logged via syslog where the user or source IP is outside approved admin baselines; requires pipeline to extract user and client IP or parse raw_message.
logsource:
    category: application   # 部署时改为现场网络设备 syslog 采集源映射（如 product: cisco / syslog）
detection:
    sel_cfg_msg:
        message|contains:
            - '%SYS-5-CONFIG_I'
            - 'UI_COMMIT'
            - '%PARSER-5-CFGLOG_LOGGEDCMD'
    filter_expected_user:
        user:
            - '<ADMIN_USER_1>'   # 替换为批准的运维账号列表，或使用变更窗口内账号清单
    filter_expected_src:
        client_ip:              # 若管道未提取该字段，改用 CIDR 列表 + 外部富化表
            - '<BASTION_IP>'
            - '<ADMIN_SUBNET_IP>'
    condition: sel_cfg_msg and not (filter_expected_user or filter_expected_src)
falsepositives:
    - 计划内自动化配置工具（Ansible/NETCONF 控制器）使用的专用服务账号未被列入白名单
    - OOB 带外管理通道（console server）发起的紧急救援配置，来源字段显示 console 或 ttyS0
    - 堡垒机高可用切换导致运维人员实际来源 IP 变为另一台代理出口 IP
level: medium
tags:
    - attack.defense_evasion   # 映射 ATT&CK T1562 Impair Defenses 方向（具体子技术写规则评审时核对）
    - attack.persistence
```

注：上面 `filter_expected_src` 中的占位地址需要在部署前替换为真实网段 IP（Sigma CIDR 匹配语法为 `|cidr` 修饰符，如 `client_ip|cidr`），如果只用原文匹配不拆字段，可改为在 KQL 中写正则，见下方 KQL 查询。

KQL（适用于把正文放在 `Message`、时间放在 `TimeGenerated`、设备 IP 放在 `DeviceIp` 的表，字段名按现场表结构替换）：

```kusto
let ApprovedUsers = dynamic(["<ADMIN_USER_1>", "<ADMIN_USER_2>"]);   // 合成占位：替换为批准账号
let ApprovedSrc   = dynamic(["192.0.2.10", "192.0.2.11"]);           // 文档网段合成示例：替换为堡垒机/跳板机 IP
Syslog
| where TimeGenerated between (datetime(<START_TIME>) .. datetime(<END_TIME>))
| where Message has_any ("%SYS-5-CONFIG_I", "%PARSER-5-CFGLOG_LOGGEDCMD", "UI_COMMIT")
| extend src_ip = extract(@'\((\d+\.\d+\.\d+\.\d+)\)', 1, Message)   // 提取括号内源 IP（按目标平台日志格式核对）
| extend extracted_user = extract(@'by ([^\s]+)', 1, Message)
| where isnotempty(src_ip)
   and (src_ip !in (ApprovedSrc)
        or isnotempty(extracted_user) and extracted_user !in (ApprovedUsers)
        or TimeGenerated between (todatetime('2026-12-25T00:00:00Z') .. todatetime('2026-12-26T00:00:00Z')))  // 示例：特定非维护时间窗，现场改为动态窗口或排除变更日历
| project TimeGenerated, Computer, src_ip, extracted_user, Message
```

SPL（Splunk 方向）：统计 5 分钟内同一用户在不同设备执行高权限配置命令及变更模式词（`user`/`community`/`access-list`/`crypto`/`snmp-server`/`no service`）：

```splunk
index=<SYSLOG_INDEX> sourcetype=<SYSLOG_SOURCETYPE> ("cmd=" OR "%PARSER-5-CFGLOG" OR "UI_COMMIT")
| rex field=_raw "cmd=\"?(?<cmd_raw>[^\"\r\n]+?)(?:\"|$)"   // tac_plus 计费与正文混合时从 _raw 兜底提取 cmd
| eval cmd = coalesce(cmd, cmd_raw)
| where match(cmd, "(?i)(^|\s)(username|enable password|snmp-server community|crypto|access-list|ip route|router bgp|reload|write|copy|erase|no )")
| stats count dc(device_ip) AS distinct_devices values(device_ip) AS devices values(cmd) AS cmds by user, _time span=5m
| where count >= 10 OR distinct_devices >= 5
```

### 5. 合规留存映射（方向性核对，非法律意见）

| 合规依据 | 与网络管理面日志相关的要点 | 本卡落地对应 |
| --- | --- | --- |
| 《中华人民共和国网络安全法》第二十一条 | 采取监测、记录网络运行状态、网络安全事件的技术措施，并按照规定留存相关的网络日志不少于六个月（具体适用条款与修订文本按官方公布版本核对） | TACACS+ 命令计费、登录日志、设备配置变更与 syslog 归档集中外发至不可篡改/受限删除存储，热冷分层保留周期覆盖不少于六个月；定期抽样回读校验完整性与时间连续性 |
| GB/T 22239-2019《信息安全技术 网络安全等级保护基本要求》安全审计控制项（三级常见对应 8.1.4.3 等条款，具体编号按标准原文核对） | 审计覆盖到每个用户，对重要的用户行为和重要安全事件进行审计；审计记录包括事件的日期和时间、用户、事件类型、事件是否成功及其他相关信息；对审计记录进行保护并定期备份；避免受到未预期的删除、修改或覆盖 | ① 统一 NAT 前源地址或 `user` + `task_id` 关联自然人账号，避免共享账号无个人映射；② 设备、AAA 服务器、NTP 时钟同步（见 [NTP 与 PTP 时间基线检测](NTP与PTP时间基线检测.md)），统一记录 UTC 与原始时区；③ SIEM/WORM 或对象锁防止管理员本地 `clear logging` 销毁痕迹；④ 记录审计通道中断（设备到 syslog 服务器不可达）作为独立告警 |
| 网络设备管理基线（CIS Benchmarks 等社区基线方向） | 限制管理协议与来源、启用 AAA、开启命令审计与配置变更日志 | 基线检查命令见 [网络设备](网络设备.md) 与 [边界设备与虚拟化管理面](边界设备与虚拟化管理面.md)；基线版本与 CIS 许可条款需按获取渠道核对 |

## 来源与许可

- 来源：tac_plus（shrubbery-networks/tac_plus 或 facebook/tac_plus，按库内归档为准）`tac_plus.conf.5.in` 与 `config.c`，库内链接 [tac_plus.conf.5.in](../网络基础设施攻击面/管理面与AAA/上游原文/tac_plus/tac_plus.conf.5.in)、[config.c](../网络基础设施攻击面/管理面与AAA/上游原文/tac_plus/config.c)、[LICENSE](../网络基础设施攻击面/管理面与AAA/上游原文/tac_plus/LICENSE)；tac_plus 许可为 MIT（见库内 LICENSE 原文）；原文注明 `accounting syslog` 走 `priority info`、`accounting file` 使用 `fcntl` 锁且建议本地文件系统而非 NFS。版本与提交见库内 [管理面与 AAA 上游原文清单](../网络基础设施攻击面/管理面与AAA/上游原文/README.md)。
- 来源：FreeRADIUS 3.2.9 默认配置目录摘录，库内 [sites-available/default](../网络基础设施攻击面/管理面与AAA/上游原文/freeradius/raddb/sites-available/default)（`accounting {}` 与 `detail` 模块说明）与 [radiusd.conf.in](../网络基础设施攻击面/管理面与AAA/上游原文/freeradius/raddb/radiusd.conf.in)（`logdir` 与日志配置）；许可 GPLv2（[LICENSE](../网络基础设施攻击面/管理面与AAA/上游原文/freeradius/LICENSE)），独立引用不并入自写 MIT 文案。
- 来源：IETF RFC 5424（The Syslog Protocol，https://www.rfc-editor.org/rfc/rfc5424.html ，§6.2.1 Facility 与 §6.2.2 Severity）、RFC 8907（The Terminal Access Controller Access-Control System Plus (TACACS+) Protocol，https://www.rfc-editor.org/rfc/rfc8907.html ，命令计费 `cmd` 与 `service` 参数）、RFC 2865（RADIUS）、RFC 2866（RADIUS Accounting，https://www.rfc-editor.org/rfc/rfc2866.html ，§5 计费属性表）、RFC 2869（RADIUS Extensions）。版本：RFC 正式版；许可：IETF 文档版权条款；取得时间：2026-12-24。
- 来源：Cisco IOS/IOS-XE System Messages Guide、Security Configuration Guide（AAA Accounting / Archive Log Config），https://www.cisco.com/ ；Juniper Junos System Log Explorer（`UI_COMMIT` 等消息），https://www.juniper.net/documentation/us/en/software/junos/ ；华为/H3C 设备日志参考手册。厂商文档版权归原厂商所有，命令与消息名仅作事实引用。取得时间：2026-12-24。
- 来源：GB/T 22239-2019《信息安全技术 网络安全等级保护基本要求》（标准版权归国家标准出版发行机构，内容以官方公开文本为准）、《网络安全法》（官方公布法律文本）。取得时间：2026-12-24。相邻机制阅读见 [TACACS 与 RADIUS 机制及配置拆解](../网络基础设施攻击面/管理面与AAA/TACACS与RADIUS机制及配置拆解.md)。
- 本卡正文、脚本与规则模板为项目原创补写，许可 MIT。示例地址与账号均为占位符或合成值。
- 适用条件：仅对已授权网络设备、日志服务器与 SIEM 索引执行只读检索；正则匹配和解析字段需在目标环境小样本验证后再上告警。

## 证据状态

证据状态：文档核对（syslog PRI、tac_plus 手册、FreeRADIUS `raddb` 属性块与 RFC 属性编号已静态对照；未在本机或靶场运行解析脚本、未执行 Sigma/KQL/SPL 查询或触发配置变更告警）。
