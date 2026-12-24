# MongoDB 认证与网络检查

核对 MongoDB 的授权开关（`security.authorization` / `--auth` / `transitionToAuth`）、用户与角色分配（含 `root`/`userAdminAnyDatabase`/`__system` 等高危角色）、监听地址（`bindIp`/`bindIpAll`）、TLS 模式与证书、审计日志（`auditLog`，企业版功能）配置与审计记录。只读查询，不创建用户、不改配置。

适用系统与版本：MongoDB Community/Enterprise Server 6.0–8.0（`mongosh` 1.x/2.x；`net.tls.*` 配置名自 4.2 起替代旧 `net.ssl.*`；原生 `auditLog` 为企业版功能，社区版无内置审计日志） ｜ 权限与前提：网络可达或本机连接；读取用户与角色列表需 `userAdmin`/`userAdminAnyDatabase` 或相应管理角色（无认证实例可直接查） ｜ 完整命令：`mongosh` 执行 `serverCmdLineOpts`、`connectionStatus`、`getLog`（`startupWarnings`/`global`）、`system.users`/`system.roles` 查询、`getRole`，配合 `openssl s_client` 验证 TLS、`bsondump`/`jq` 读取审计文件、`ss -lntp` 查监听 ｜ 预期输出或字段样例：`authorization: enabled`、`bindIp` 不含非预期公网/全网绑定、`tls.mode` 为 `requireSSL`（按策略）、审计记录 `result: 0` 为成功、非 0 为失败 ｜ 失败或空结果判据：`--eval` 报 `MongoServerError: not authorized on admin to execute command`（code `13`）说明认证已开但当前账号权限不足；无认证可 `listDatabases` 且 `bindIp` 对外监听即为高危未授权暴露 ｜ 对应事件与日志字段：审计文件 `<AUDIT_LOG_PATH>` 中 `atype`（`authenticate`、`authCheck`、`createUser` 等）、`result`、`remote`、`users`、`roles`、`ts`；运行日志 `<MONGOD_LOG_PATH>` JSON 行字段 `t`、`s`、`c`（`ACCESS`/`NETWORK`）、`msg`、`attr`；Windows 应用日志来源 `MongoDB`（`<EVENT_ID>` 写卡时核对） ｜ 来源与许可：MongoDB 官方文档与 MongoDB Database Tools 文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- MongoDB 6.0–8.0。认证授权配置：`security.authorization: enabled`（配置文件中）或 `--auth`（命令行）；MongoDB 默认在未显式配置时**不启用**访问控制，且默认 `net.bindIp` 若为包安装默认配置常为 `127.0.0.1`，但源码默认或容器镜像/旧配置可能绑定 `0.0.0.0` 或配置 `net.bindIpAll: true`。
- `net.tls.mode` 取值：`disabled`、`allowSSL`、`preferSSL`、`requireSSL`（副本集成员间验证还有 `net.tls.clusterFile` / `net.tls.certificateSelector` 等，不在本卡展开）。旧版 4.0 及更早使用 `net.ssl.mode`，若目标仍是 EOL 旧版需同步核对 `net.ssl` 键。
- 审计日志：`auditLog` 仅 MongoDB Enterprise（含 Atlas）提供；Community Server 下即使配置文件写了 `auditLog.*` 也无法开启原生审计（启动报 `Audit log feature is not available` 或未识别选项）。`auditLog.format` 支持 `BSON`（默认）与 `JSON`（5.0+ 支持 JSON 审计输出，版本可用性以官方文档为准）。

## 权限与前提

- 只读原则：仅运行查询与连接握手，不执行 `db.createUser`、`db.grantRolesToUser`、`db.updateUser`、`setParameter` 或关闭/重启操作。主动的无认证连接测试会在服务端留下失败访问日志，仅限已获授权的目标与时间窗。
- 敏感输出控制：`db.serverCmdLineOpts()` 返回完整启动 `argv`，如果管理员用命令行直接传了 TLS 私钥口令（`net.tls.certificateKeyFilePassword`）或 LDAP 口令，回显会带出敏感值；记录前先过滤或只读取我们关心的键。
- 占位符：`<TARGET_IP>`（目标地址，示例 `192.0.2.30`）、`<MONGO_PORT>`（默认 `27017`）、`<USER>`（MongoDB 用户名占位符）、`<AUTH_DB>`（认证库，常为 `admin` 或业务库名）、`<MONGOD_CONF>`（默认 `/etc/mongod.conf`）、`<CA_CERT>`（信任的 CA PEM 路径占位符）、`<AUDIT_LOG_PATH>`（审计文件路径，如 `/var/log/mongodb/audit.log`）、`<MONGOD_LOG_PATH>`（运行日志路径，如 `/var/log/mongodb/mongod.log`）、`<ROLE>`（角色名占位符）。

## 完整命令

### 1. 外部匿名探测、TLS 握手与监听核对（bash）

```bash
# 1) 不带凭据测试是否允许匿名查看数据库列表（只读 listDatabases，连接超时 5 秒）。
mongosh --host <TARGET_IP> --port <MONGO_PORT> --quiet \
  --eval 'try { printjson(db.adminCommand({listDatabases: 1, nameOnly: true})); } catch (e) { print("ERR:", e.code, e.codeName, e.message); }' \
  --serverSelectionTimeoutMS 5000

# 2) 检查 TLS 握手与证书有效期/SAN：MongoDB 是原生直连 TLS（不要加 -starttls，-starttls postgres 只用于 PostgreSQL）。
openssl s_client -connect <TARGET_IP>:<MONGO_PORT> -CAfile <CA_CERT> -verify_hostname <HOSTNAME> -brief </dev/null

# 3) 核对端口实际绑定的网卡地址（本机执行）：确认是否监听 0.0.0.0 / *。
ss -lntp 2>/dev/null | grep -E ':(27017|<MONGO_PORT>)\b'
```

`openssl s_client -brief` 的 `<...>` 提示若版本不支持 `-verify_hostname`，改用 `openssl x509 -noout -subject -issuer -dates -ext subjectAltName` 配合 `-cert` 输出检查；直接执行 `openssl s_client -connect <TARGET_IP>:<MONGO_PORT> -CAfile <CA_CERT> </dev/null | openssl x509 -noout -subject -issuer -dates` 可分离证书解析。`Verify return code: 0 (ok)` 表示证书链校验通过，非 0 表示自签不受信、过期或主机名不匹配。

### 2. 服务端运行配置、当前认证身份与安全启动告警（mongosh）

```bash
# 使用 -u 指定用户但不写 -p，让 mongosh 交互式提示输入口令，避免口令进入 shell history 与进程 argv。
mongosh "mongodb://<TARGET_IP>:<MONGO_PORT>/<AUTH_DB>?tls=true&tlsCAFile=<CA_CERT>" \
  --username <USER> --authenticationDatabase <AUTH_DB> --quiet --eval '
const opts = db.serverCmdLineOpts();
const p = opts.parsed || {};
print("=== security / net / auditLog / systemLog parsed keys ===");
printjson({security: p.security, net: p.net, auditLog: p.auditLog, systemLog: p.systemLog});
print("=== argv flags related to auth/tls ===");
printjson((opts.argv || []).filter(a => /auth|tls|ssl|bind|port/i.test(a) && !/Password|password/i.test(a)));
print("=== current connection identity ===");
printjson(db.runCommand({connectionStatus: 1}));
print("=== startup security warnings ===");
printjson(db.adminCommand({getLog: "startupWarnings"}));
'
```

参数就地说明：`--authenticationDatabase` 指定用户凭据所在的认证库（MongoDB 用户隶属于创建它的库，认证时必须匹配该 `db`）；`serverCmdLineOpts().parsed` 是服务端把配置文件与命令行合并解析后的键值树，能绕过单纯读文本文件时看不到命令行覆盖值的盲点；`connectionStatus: 1` 返回 `authInfo.authenticatedUsers`（含 `user` 与 `db`）与 `authInfo.authenticatedUserRoles`；`getLog: "startupWarnings"` 需要 `clusterMonitor` 权限（`root`/`clusterAdmin` 默认具备），会返回服务端记录的「Access control is not enabled for the database」「`/sys/kernel/mm/transparent_hugepage`」等非安全与安全的启动告警。

### 3. 用户、角色与提权面核查（mongosh）

```bash
mongosh --host <TARGET_IP> --port <MONGO_PORT> -u <USER> --authenticationDatabase <AUTH_DB> --quiet --eval '
const admin = db.getSiblingDB("admin");
print("=== all users (projecting out credentials) ===");
// 所有库的用户集中存储在 admin.system.users；投影排除 credentials 字段，不导出口令散列。
printjson(admin.system.users.find({}, {user: 1, db: 1, roles: 1, _id: 0}).toArray());
print("=== custom roles and stored privileges ===");
printjson(admin.system.roles.find({}, {role: 1, db: 1, roles: 1, privileges: 1, _id: 0}).toArray());
print("=== specific role privileges via getRole (replace <ROLE> before running) ===");
printjson(admin.getRole("<ROLE>", {showPrivileges: true}));
'
```

参数与判读就地说明：用户文档的 `db` 字段是认证库，`roles` 数组中每个元素含 `role` 与 `db`（用户可能被授了其他数据库上的角色）；内置高危角色包括 `root`（几乎全权）、`userAdminAnyDatabase`（可给任何用户授权从而间接获得任意权限）、`dbOwner`（库级全权）、`dbAdminAnyDatabase`、`readWriteAnyDatabase`、`readAnyDatabase`、`clusterAdmin`（集群与运维管理）；`__system` 是 MongoDB 内部专用角色，任何人类或应用账号被赋予 `__system` 都是严重异常。自定义角色在 `privileges` 中出现 `resource: {anyResource: true}` 且 `actions` 含 `anyAction` 或大范围管理动作时等同于超级权限。

### 4. 配置文件文本与权限复核（Linux bash）

```bash
# 1) YAML 关键段文本核对（过滤注释行）。
grep -nE '^[[:space:]]*(security|authorization|transitionToAuth|net|bindIp|bindIpAll|port|tls|mode|CAFile|certificateKeyFile|allowConnectionsWithoutCertificates|auditLog|destination|format|path|filter|systemLog):' <MONGOD_CONF>

# 2) 配置文件权限：配置本身或密钥引用路径不应全局可写；如果文件里内嵌了 LDAP 口令等敏感项，应为 0640/0600。
sudo stat -c '%a %U:%G %n' <MONGOD_CONF>

# 3) 审计文件存在性、格式与最近修改时间（不直接 cat BSON 二进制）。
sudo ls -lh --time-style=long-iso <AUDIT_LOG_PATH>* 2>/dev/null
sudo stat -c '%a %U:%G %n' <AUDIT_LOG_PATH> 2>/dev/null

# 4) BSON 格式审计日志抽样（依赖独立包 mongodb-database-tools 的 bsondump 与 jq）：
#    过滤掉通常量很大的 authCheck，抽取最近读取流的前 50 条非 authCheck 事件字段。
sudo bsondump <AUDIT_LOG_PATH> 2>/dev/null | head -n 500 | \
  jq -c 'select(.atype != "authCheck") | {atype, ts, remote, result, users, roles}' | head -n 50

# 若 auditLog.format 为 JSON，直接用 jq 读取纯文本 JSON Lines：
# sudo tail -n 500 <AUDIT_LOG_PATH> | jq -c 'select(.atype != "authCheck") | {atype, ts, remote, result, users}'
```

### 5. Windows 本机服务与事件日志（可选）

```powershell
# 检查 mongod 服务运行状态与配置路径（从启动参数里能看到 --config 指定位置）。
Get-CimInstance Win32_Service -Filter "Name='MongoDB'" |
    Select-Object Name, State, StartMode, StartName, PathName
Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'MongoDB' } -MaxEvents 30 -ErrorAction SilentlyContinue |
    Select-Object TimeCreated, Id, LevelDisplayName, Message
```

## 预期输出或字段样例

`listDatabases` 未认证测试合成输出：

```text
# 已开启认证且拒绝匿名：
ERR: 13 Unauthorized not authorized on admin to execute command { listDatabases: 1.0, nameOnly: true, ... }

# 未开启访问控制（若同时 bindIp 非回环，即高危未授权暴露）：
{ databases: [ { name: "admin", sizeOnDisk: 40960, empty: false } ], ok: 1 }
```

`serverCmdLineOpts().parsed` 合成节选：

```javascript
{
  security: { authorization: "enabled", transitionToAuth: false },
  net: { bindIp: "127.0.0.1,<APP_SUBNET_IP>", port: 27017, tls: { mode: "requireSSL", CAFile: "<CA_CERT>", certificateKeyFile: "<TLS_KEY_FILE>" } }
}
```

审计记录（`bsondump` 输出 NDJSON）合成样例：

```json
{"atype":"authenticate","ts":{"$timestamp":".../..."},"remote":"<TARGET_IP>:<SRC_PORT>","result":18,"users":[{"user":"<USER>","db":"admin"}],"param":{"mechanism":"SCRAM-SHA-256","db":"admin"}}
{"atype":"authCheck","result":13,"remote":"<TARGET_IP>:<SRC_PORT>","users":[{"user":"<USER>","db":"<DB>"}],"param":{"command":"listCollections","ns":"<DB>.<COLL>"}}
{"atype":"grantRolesToUser","result":0,"remote":"<TARGET_IP>:<SRC_PORT>","users":[{"user":"<ADMIN_USER>","db":"admin"}],"param":{"user":"app_user","roles":[{"role":"readWriteAnyDatabase","db":"admin"}]}}
```

判读要点：`result` 为 `0` 表示动作成功，非 `0` 为失败；常见错误码 `18`（`AuthenticationFailed`，认证失败）、`13`（`Unauthorized`，已认证但无权限或匿名越权）是最关键的两个字段值。`atype` 常见值包括 `authenticate`、`authCheck`（每次命令鉴权检查，量最大）、`createUser`、`dropUser`、`updateUser`、`grantRolesToUser`、`revokeRolesFromUser`、`createRole`、`dropRole`、`grantPrivilegesToRole`、`dropDatabase`、`dropCollection`、`renameCollection`、`shard`（集群操作部分命令）等。运行日志 JSON（`<MONGOD_LOG_PATH>`）字段为 `t`（时间戳对象）、`s`（严重度，`I` 信息、`W` 警告、`E` 错误、`F` 致命、`D1`–`D5` 调试）、`c`（组件，如 `ACCESS`、`NETWORK`、`COMMAND`、`STORAGE`）、`ctx`（上下文，如 `conn123` 或线程名）、`msg`（消息文本）与 `attr`（结构化参数对象，如 `attr.remote` 为 `IP:端口`）。

## 失败或空结果判据

- `mongosh` 连接报 `MongoServerError: Authentication failed`（code `18`）→ 口令错误、认证库（`--authenticationDatabase`）写错或用户锁定；确认用户在哪个 `db` 下创建，认证库必须与用户 `db` 一致。不要反复重试触发账户锁定或告警。
- 报 `not authorized on admin to execute command`（code `13`）访问 `system.users` 或 `serverCmdLineOpts`/`getLog` → 认证已开启但当前用户权限不足，换有 `userAdmin`（针对 `system.users`）或 `clusterMonitor`（针对 `getLog`）的审计账号；`serverCmdLineOpts` 通常也需要 `clusterMonitor`/`root` 权限，未授权用户只凭 `connectionStatus` 只能看自己身份。
- 未认证执行 `listDatabases` 也返回 `not authorized` 并不能单独证明 `authorization` 已开启：若实例 `bindIp` 只绑 `127.0.0.1` 而外部连接被拒在网络层（`Connection refused`/超时），是网络层不可达而非认证生效；要在本机 `127.0.0.1` 上复测无认证 `connectionStatus` 并结合 `serverCmdLineOpts` 下结论。
- `parsed.auditLog` 为 `null` 或缺 `destination` → 未配置原生审计日志；若为 Community 版本，这是版本功能限制，需改用云审计（Atlas）、代理层审计或 OS 层审计作为补偿证据，不能把社区版无审计标为配置遗漏后简单开启。
- `bsondump` 报 `command not found` → 未安装 `mongodb-database-tools`；用 `stat` 确认文件大小非 0 后交具备工具的环境解析，不要凭 `strings` 粗略提取就当作完整审计证据（BSON 二进制用 `strings` 会丢字段类型边界）。
- `bsondump` 正常执行但过滤 `atype != "authCheck"` 后输出为空 → 可能是最近写入的 500 条全是常规命令鉴权（`authCheck` 量极大时这是常态），或审计过滤器（`auditLog.filter`）只记录了特定动作；先统计 `.atype` 分布（`jq -r .atype | sort | uniq -c`）再判断是否有数据被过滤规则漏采。
- `openssl s_client` 立即断开且无证书返回 → 若 `net.tls.mode` 为 `requireSSL` 且本测试连接未带 `-cert`/客户端证书而服务端开了 `tls-auth-clients`（对应 MongoDB 是客户端证书强制校验），或连接被非 TLS 中间件截断；检查服务端 `net.tls` 证书参数并在本机 `127.0.0.1` 上复测。

## 对应事件与日志字段

- 审计日志 `<AUDIT_LOG_PATH>`（文件名在 `auditLog.path` 配置）：BSON 或 JSON 格式，核心字段 `atype`（动作类型）、`ts`（时间戳）、`local`（服务端 `IP:端口`）、`remote`（客户端 `IP:端口`）、`users`（数组，`user`/`db`）、`roles`（数组）、`param`（动作参数，如 `command`、`ns`、`mechanism`）、`result`（整数状态码，`0` 成功）。若 `auditLog.filter` 只放行部分事件，未匹配事件根本不会写入该文件——报告中必须把 filter 内容列为「日志覆盖前提」。
- 服务端运行日志 `<MONGOD_LOG_PATH>`（由 `systemLog.path` 或 `--logpath` 指定）：默认 JSON Lines，按 `c == "ACCESS"` 筛选认证与授权错误，`msg` 常见形如 `"Authentication failed"`、`"Unauthorized"`、`"Command not permitted"`（具体 `msg` 措辞随版本微调），字段重点看 `attr.user`、`attr.db`、`attr.remote`、`attr.mechanism`、`attr.error` 与 `ctx`（同一 `ctx` 连接号可串起同一 TCP 连接的行为）；`c == "NETWORK"` 下 `Connection accepted` / `Connection ended` 类事件给出来源 `remote` 与连接数变化。
- 系统日志通道：若 `auditLog.destination: syslog` 或 `systemLog.destination` 未指向文件（或 Linux systemd 默认写 journald），用 `journalctl -u mongod --no-pager -n 200`（RHEL/官方包单元常为 `mongod`，部分自建脚本为 `mongodb`）查看，字段 `MESSAGE`、`_PID`、`_HOSTNAME`；Windows `Application` 日志 `ProviderName = 'MongoDB'`，`<EVENT_ID>` 写卡时按实例核对（统一占位 `<EVENT_ID>` 与 `<LOG_PATH>` 记录导出位置）。
- 与检测规则对接建议：异常登录聚合按 `remote`（或 `attr.remote`）与 `user`（`users[0].user` 或 `attr.user`）统计 `atype == "authenticate" and result != 0`；权限变更类监控 `atype` 为 `createUser`/`updateUser`/`grantRolesToUser`/`grantPrivilegesToRole`/`createRole` 且 `result == 0` 的记录，并重点标记 `param.roles` 中出现 `root`/`userAdminAnyDatabase`/`__system` 的行。详见 [数据库日志检测规则](数据库检测规则.md)。

## 来源与许可

- 来源：MongoDB, Inc. 官方文档：
  - 安全配置与启用访问控制（`security.authorization`、`transitionToAuth`）：<https://www.mongodb.com/docs/manual/administration/security-checklist/>、<https://www.mongodb.com/docs/manual/core/authorization/>、配置选项参考 <https://www.mongodb.com/docs/manual/reference/configuration-options/>。
  - TLS/SSL 配置（`net.tls.mode` 等）：<https://www.mongodb.com/docs/manual/core/security-transport-encryption/> 与 `openssl` 校验按 OpenSSL 手册。
  - 审计日志（企业版 `auditLog`、格式与事件 `atype`/`result`）：<https://www.mongodb.com/docs/manual/administration/auditing/> 与审计事件参考 <https://www.mongodb.com/docs/manual/reference/audit-event-types/>（部分子页面随版本调整，以官方审计文档入口为准）。
  - `bsondump` 工具说明：MongoDB Database Tools 官方文档 <https://www.mongodb.com/docs/database-tools/bsondump/>。
  - 版本：MongoDB Server 6.0–8.0 文档；取得时间：2026-12-24；许可：MongoDB 文档按 MongoDB 文档许可条款提供，仅作事实核对；适用条件：授权环境只读检查，主动连接测试须限定授权范围与时间窗。
- 项目补写部分（命令编排、字段投影脱敏、失败判据与事件归一化建议）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关阅读：[数据库总览](../数据库/README.md)、[MongoDB 目录](../数据库/MongoDB/README.md)、[数据库证书与加密](加密配置.md)、[数据库日志检测规则](数据库检测规则.md)。

## 证据状态

证据状态：文档核对。配置键、API 方法与审计字段按 MongoDB 官方文档核对；未在靶场实例运行 `mongosh` 或解析真实 BSON 审计文件，原生审计的 Community/Enterprise 版本边界已标明。
