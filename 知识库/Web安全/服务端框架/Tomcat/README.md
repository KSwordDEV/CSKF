# Tomcat manager 角色配置、默认口令与 AJP 暴露面核对（R-AUDIT-18）

## 1. 标题与范围

本文补 RED-HANDOFF 的 R-AUDIT-18 行：manager 应用与角色配置、AJP 端口暴露面、默认口令与加固核对。Ghostcat 原理与修复见 [04-Vulhub多阶段环境前提利用链与修复](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md)，本文不重复其漏洞链。证据状态为 `静态摘录`：全部配置结论取自 [上游原文](上游原文/README.md) 的 apache/tomcat 固定提交 `392b9ed335f013f131e1c16c00db011725cb7534`（`main` 分支开发树，`build.properties.default` 标记 `version.major=12`），未启动 Tomcat、未验证弱口令登录、未扫描 AJP 端口。校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

适用范围：自有或已授权 Tomcat 实例的基线核对与加固。占位符 `<TOMCAT_BASE>`、`<MANAGER_USER>`、`<MANAGER_PASS>`、`<ORIGIN_IP>`、`<AJP_PORT>`；示例地址仅 `127.0.0.1`、`::1`、`10.0.0.0/8`、`192.0.2.10`；不写真实口令、真实目标与可直接利用的攻击步骤。

## 2. 机制与材料拆解

### 2.1 manager 角色与访问约束

上游 [conf/tomcat-users.xml](上游原文/apache-tomcat/conf/tomcat-users.xml) 的注释明确说明默认状态与内置角色：

> "By default, no user is included in the `manager-gui` role required to operate the `/manager/html` web application. If you wish to use this app, you must define such a user - the username and password are arbitrary."

同文件列出四个内置角色：`manager-gui`（HTML GUI 与状态页）、`manager-script`（HTTP API 与状态页）、`manager-jmx`（JMX 代理与状态页）、`manager-status`（仅状态页）。示例条目 `<user username="admin" password="<must-be-changed>" roles="manager-gui"/>` 与 `<user username="robot" password="<must-be-changed>" roles="manager-script"/>` **整体被 XML 注释包裹**，且口令为 `<must-be-changed>` 占位符。

因此"默认口令"需区分两种事实：Tomcat 上游本身**没有启用状态的默认管理员账号**；实际环境中出现弱口令，来自运维手工取消注释后未修改占位值、发行版/镜像预置账号、或与旧版本/第三方打包配置混用。核对口令时应查 `<TOMCAT_BASE>/conf/tomcat-users.xml` 及外部 `UserDatabase` Realm 的实际生效账号，而非假定存在固定默认口令。

上游 [webapps/manager/WEB-INF/web.xml](上游原文/apache-tomcat/webapps/manager/WEB-INF/web.xml) 把 URL 与角色绑定：

- `/html/*` → `manager-gui`；`/text/*` → `manager-script`；`/jmxproxy/*` → `manager-jmx`；`/status/*` → 四个角色任一。
- `<login-config>` 指定 `<auth-method>BASIC</auth-method>`、`<realm-name>Tomcat Manager Application</realm-name>`：HTTP Basic 认证以 Base64 传输用户名与口令，未启用 TLS 时凭据在链路上明文可解码，且浏览器/客户端会缓存凭据。
- `/text/*` 与 `/jmxproxy/*` 面向自动化调用，比 `/html/*` 更隐蔽；核对加固时不能只检查 `/manager/html`。

上游 [webapps/manager/META-INF/context.xml](上游原文/apache-tomcat/webapps/manager/META-INF/context.xml) 给出默认网络限制：

```xml
<Valve className="org.apache.catalina.valves.RemoteCIDRValve"
       allow="127.0.0.0/8,::1/128" />
```

同文件 `CookieProcessor` 使用 `Rfc6265CookieProcessor` 且 `sameSiteCookies="strict"`。这说明该提交中 manager 默认只接受回环地址；若现场修改了 `allow`（例如放开到 `0.0.0.0/0` 或整个内网段），同时存在弱口令或 Basic 无 TLS，风险才从"本机管理面"升级为"远程可触达管理面"。

### 2.2 AJP 端口暴露面

上游 [conf/server.xml](上游原文/apache-tomcat/conf/server.xml) 的 AJP 段整体被注释，并默认绑定回环：

```xml
<!-- Define an AJP 1.3 Connector on port 8009 -->
<!--
<Connector protocol="AJP/1.3"
           address="::1"
           port="8009"
           redirectPort="8443" />
-->
```

核对要点：

1. 监听是否存在：`server.xml` 是否取消注释 `<Connector protocol="AJP/1.3">`；进程监听端口是否出现 `<AJP_PORT>`（默认示例 8009）且绑定 `0.0.0.0`/`::` 而非 `127.0.0.1`/`::1`。
2. 协议与认证：AJP 是与反向代理（httpd `mod_jk`/`mod_proxy_ajp`）通信的二进制协议；若无需代理必须删除或注释该 Connector；若必须保留，应绑定回环/私网地址，并按现场版本核对 `secret`/`secretRequired` 与 `allowedRequestAttributesPattern` 等属性（这些属性名称与默认值须按现场版本核对，本文不写死）。
3. 边界区分：AJP 暴露面与 manager 认证是**两个独立条件**。Manager 弱口令导致的是管理应用未授权/低口令访问；AJP 暴露导致的是反向代理协议层面的请求属性信任问题（Ghostcat 原理见上链文档）。两者可独立存在，也可在同一实例叠加。

### 2.3 默认口令与加固核对路径

按配置生效顺序逐项核对：

1. 账号来源：`<TOMCAT_BASE>/conf/tomcat-users.xml` 是否仍含注释示例被取消注释、是否仍为 `<must-be-changed>`、是否存在共享账号或弱口令；若使用 JDBC/LDAP Realm，转查对应外部账号库。
2. 角色最小化：按 `web.xml` 的角色映射只授予必需角色；`manager-script`/`manager-jmx` 不应与 `manager-gui` 混授给同一账号。
3. 网络与传输：`RemoteCIDRValve` 的 `allow` 是否仅限回环或运维跳板；`/manager/*` 是否只在 TLS 后可达（Basic 认证需要）；AJP Connector 是否注释或绑定 `::1`/`127.0.0.1`。
4. 应用面收敛：无管理需求时移除 `manager` 与 `host-manager` Web 应用；保留时纳入变更单与定期口令轮换。
5. 版本基线：核对运行版本与已知漏洞公告，升级小版本前先在当前版本核对 `server.xml` 与 `context.xml` 的实际属性名。

## 3. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| Tomcat 访问日志（`localhost_access_log.*`） | `remote_addr`、`method`、`uri`、`status`、`bytes`；`/manager/html`、`/manager/text/*`、`/manager/jmxproxy/*` 的 401→200 转换与高频 401 | 合法运维部署与监控探针会访问 `/manager/status/*`；CI 发布可能调用 `/manager/text/*`，须按跳板地址白名单区分 | 写卡时核对 |
| XML 配置基线 | `tomcat-users.xml` 的 `user`/`roles`；`context.xml` 的 `RemoteCIDRValve allow`；`server.xml` 的 `Connector protocol="AJP/1.3"`、`address`、`port` | 示例段被注释时不应计为生效配置；须解析 XML 注释后判断 | 写卡时核对 |
| 监听与防火墙 | `ss -lntp`/`netstat` 中的 `<AJP_PORT>` 绑定地址；防火墙入站规则与边缘 IP 白名单 | 容器端口映射与宿主机监听可能不一致；需同时核对容器内外视角 | 写卡时核对 |
| 协议与 TLS 日志 | 反向代理访问日志与 TLS 终止日志；`http.authorization` 是否存在（应脱敏，禁止落盘口令） | 代理健康检查与上游重启会造成短时 401/502 突增 | 写卡时核对 |
| 主机遥测 | Sysmon EID 3（NetworkConnect）指向 `<AJP_PORT>`；EID 1（ProcessCreate）中 java 进程派生 shell | 合法应用进程执行脚本与运维跳板登录同样产生进程树 | 写卡时核对 |

核对清单（逐项确认后再写检测规则或加固卡）：

1. [ ] 确认 `<TOMCAT_BASE>/conf/tomcat-users.xml` 中无启用态 `<must-be-changed>` 与共享弱口令，角色按最小权限分配。
2. [ ] 确认 `manager` 的 `RemoteCIDRValve allow` 仅限回环/授权跳板；`/manager/*` 经 TLS 访问，Basic 凭据不入日志。
3. [ ] 确认 `server.xml` 中 AJP Connector 已注释或绑定回环；核对 `secret`/`secretRequired` 等属性的现场版本语义。
4. [ ] 确认无管理需求时 `manager` 应用已移除；有需求时访问日志已开启并集中采集，401 暴增与 401→200 转换有告警。
5. [ ] Ghostcat 相关协议细节与修复版本引用 [04-Vulhub多阶段环境前提利用链与修复](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md)，不在此重复复现步骤；ATT&CK ID 未核对前写「写卡时核对」。

## 4. 来源与许可

- 来源：Apache Tomcat，[conf/server.xml](上游原文/apache-tomcat/conf/server.xml)、[conf/tomcat-users.xml](上游原文/apache-tomcat/conf/tomcat-users.xml)、[webapps/manager/META-INF/context.xml](上游原文/apache-tomcat/webapps/manager/META-INF/context.xml)、[webapps/manager/WEB-INF/web.xml](上游原文/apache-tomcat/webapps/manager/WEB-INF/web.xml)；原始地址 https://github.com/apache/tomcat；固定提交 `392b9ed335f013f131e1c16c00db011725cb7534`；取得时间 2026-12-24；许可 Apache License 2.0（[LICENSE](上游原文/apache-tomcat/LICENSE)）。
- 库内相关：[04-Vulhub多阶段环境前提利用链与修复](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md)（Ghostcat 原理与修复已覆盖）；[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 证据状态：`静态摘录`。未启动 Tomcat、未尝试登录、未探测 AJP 端口、未采集审计日志；现场版本属性名与监听状态须按实际部署核对。
- 适用条件：仅用于自有或授权 Tomcat 实例的基线核对与加固；上游 `main` 分支开发树配置与具体发行版本存在差异，生产操作以现场版本文档为准。本文为项目原创补写，采用 MIT 许可（[本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)）；第三方原文遵守 Apache-2.0 与署名要求。
