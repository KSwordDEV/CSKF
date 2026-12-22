# LDAP 查询（R-REC-06 / R-IDN-01）

- 服务：LDAP 目录（OpenLDAP 及 AD 兼容目录） ｜ 端口：389/tcp（LDAPS 636/tcp） ｜ 动作：查询根 DSE、匿名可读性、绑定查询条目与组成员 ｜ 工具：`ldapsearch`、`ldapwhoami`（ldap-utils） ｜ 适用系统与版本：ldap-utils 2.6.x、OpenLDAP slapd 2.6.x（Kali Rolling 验证） ｜ 前提：389/LDAPS 端口可达；匿名可读性取决于目录 ACL；仅在授权目录上做 ｜ 占位符：`<TARGET_IP>`、`<BASE_DN>`、`<BIND_DN>`、`<PASS>`、`<USER>`、`<GROUP>`、`<FILTER>` ｜ 证据状态：靶场实测

## 关键参数

`ldapsearch` 的四个位置参数是查询形状：`-x` 简单认证，`-H` 服务器 URI，`-D` 绑定 DN，`-w` 口令（交互时用 `-W` 免去明文）；`-b` 是搜索起点 base，`-s` 是范围（`base`/`one`/`sub`），最后的过滤器和要取回的属性列表按位置排在末尾。示例里的 `(uid=<USER>)`、`(cn=<GROUP>)`、`(objectClass=*)` 都可替换为任意 `<FILTER>`。

`ldapsearch -x -H ldap://<TARGET_IP>:389 -b "" -s base "(objectClass=*)" namingContexts supportedLDAPVersion`
条件：目录允许匿名读取根 DSE 时使用，确认命名上下文与协议版本。
作用：`-x` 简单认证（不带 `-D/-w` 即匿名），`-H` 服务器 URI，`-b ""` 根为空，`-s base` 只读根对象，末尾为过滤器与要取回的属性。
`ldapsearch -x -H ldap://<TARGET_IP>:389 -b <BASE_DN> -s base "(objectClass=*)" namingContexts`
条件：不提供 `-D/-w` 观察匿名是否可读、取回该后缀的命名上下文时使用。
作用：`-b <BASE_DN>` 指定搜索起点，`-s base` 只看起点对象本身。
`ldapsearch -x -H ldap://<TARGET_IP>:389 -b <BASE_DN> "(uid=<USER>)" dn`
条件：匿名子树查询，验证某用户条目是否存在时使用。
作用：省略 `-s` 时默认 `sub` 范围，过滤器 `(uid=<USER>)` 只返回匹配条目的 `dn`。

判读：匿名 base 查询返回 `result: 0 Success` 与 `namingContexts: <BASE_DN>`、`supportedLDAPVersion: 3`；匿名 subtree 查询也可能返回 `result: 0 Success` 但没有任何 `dn:` 条目——结果码 0 只表示请求被处理，不代表有数据，要看返回的条目数量；`-s one` 只返回直属子项（如 `dn: ou=people,<BASE_DN>`），不递归进下一层。

## 认证绑定与过滤器

`ldapsearch -x -H ldap://<TARGET_IP>:389 -D "<BIND_DN>" -w <PASS> -b <BASE_DN> -s sub "(uid=<USER>)" uid cn mail`
条件：拿到绑定 DN 与口令（授权账户）后按过滤器查人时使用；`-w` 明文口令，交互式改 `-W` 回车输入。
作用：`-D` 绑定 DN、`-w` 口令、`-b` 搜索起点、`-s sub` 全子树，末尾 `uid cn mail` 限定返回属性。
`ldapsearch -x -H ldap://<TARGET_IP>:389 -D "<BIND_DN>" -w <PASS> -b ou=people,<BASE_DN> "(objectClass=inetOrgPerson)" uid mail`
条件：列出人员分支下全部用户条目时使用。
作用：用 `objectClass=inetOrgPerson` 过滤人员对象，只取 `uid` 与 `mail`。
`ldapsearch -x -H ldap://<TARGET_IP>:389 -D "<BIND_DN>" -w <PASS> -b ou=people,<BASE_DN> "(cn=<GROUP>)" member`
条件：需要查组成员关系时使用。
作用：过滤 `(cn=<GROUP>)` 并只取 `member` 属性，得到组成员的 DN 或用户名。
`ldapwhoami -x -H ldap://<TARGET_IP>:389 -D "<BIND_DN>" -w <PASS>`
条件：确认当前绑定身份是否有效时使用。
作用：绑定成功输出 `dn:<BIND_DN>`；失败时错误写在 stderr。

判读：人员条目返回 `uid:`、`cn:`、`mail:` 等属性；`(cn=<GROUP>)` 返回 `member: uid=<USER>,ou=people,<BASE_DN>` 形式的成员列表；`ldapwhoami` 输出 `dn:<BIND_DN>`。绑定失败形如 `ldap_bind: Invalid credentials (49)`，样例核对要看退出码或完整输出，不要把 grep 后为空当成绑定成功。

## 预期输出与失败分支

- `Invalid credentials (49)`：口令错误或 DN 写错，先核对 DN 的逗号顺序和 OU 名。
- `Insufficient access (50)` / 匿名结果 0 条：换已知账户绑定后再查。
- `referral` 或 `Referral`：目录指向其他分区，记录引用地址后单独查询。
- 读到 `userPassword` 字段（本卡未请求）时应保存哈希，并对照 [口令攻击与凭据复用](../../../../../身份权限/凭据获取与身份攻击/README.md) 中的哈希识别方法；不要把它当明文。
- 发现 `_ldap._tcp` SRV 记录：转 [DNS 与子域](DNS与子域.md) 定位域控。

## 对应检测观测

- 单来源短时间内大量 `(objectClass=*)` 或宽过滤器 subtree 查询，尤其是匿名绑定。
- 绑定失败（49）突发后成功——口令猜测特征。
- 一次请求读取 `userPassword`、`memberOf`、`msDS-*` 等敏感属性；LDAP 日志默认不记录过滤器，需要审计层开启。

## 来源与许可

- ldap-utils 2.6.x（ldapsearch/ldapwhoami）与 OpenLDAP slapd 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
