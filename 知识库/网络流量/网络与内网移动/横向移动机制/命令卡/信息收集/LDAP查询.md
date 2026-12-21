# LDAP 查询（R-REC-06 / R-IDN-01）

- 适用系统与版本：实测 ldapsearch/ldapwhoami（ldap-utils 2.6.14）、OpenLDAP slapd 实测绑定（Kali Rolling 2026.3，WSL2）。
- 前提：389/LDAPS 端口可达；匿名可读性取决于目录 ACL。本卡在本地授权靶场做，不对真实目录做。
- 占位符：`<LDAP_IP>`、`<BASE_DN>`、`<BIND_DN>`、`<PASSWORD>`、`<FILTER>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt`）。

靶场：slapd 监听 `127.0.0.1:389`，后缀 `dc=lab,dc=local`，管理员 `cn=admin,dc=lab,dc=local`，两人 `uid=alice` / `uid=bob` 位于 `ou=people,dc=lab,dc=local`，组 `cn=admins` 的 `member` 指向 alice。

## 关键参数

`ldapsearch` 的四个位置参数是查询形状：`-x` 简单认证，`-H` 服务器 URI，`-D` 绑定 DN，`-w` 密码（交互时用 `-W` 免去明文）；`-b` 是搜索起点 base，`-s` 是范围（`base`/`one`/`sub`），最后的过滤器和要取回的属性列表按位置排在末尾。

```bash
# 根 DSE：-b "" -s base 只读目录服务器本身的命名上下文与协议版本
ldapsearch -x -H ldap://<LDAP_IP>:389 -b "" -s base "(objectClass=*)" namingContexts supportedLDAPVersion
# 匿名查询：不提供 -D/-w，观察返回条数判断匿名是否可读
ldapsearch -x -H ldap://<LDAP_IP>:389 -b <BASE_DN> -s base "(objectClass=*)" namingContexts
ldapsearch -x -H ldap://<LDAP_IP>:389 -b <BASE_DN> "(uid=alice)" dn
```

实测判读（`run2.txt` 第 2–5、56–78 行）：

- 匿名 base 查询返回 `result: 0 Success` 与 `namingContexts: dc=lab,dc=local`、`supportedLDAPVersion: 3`。
- 匿名 subtree 查询也返回 `result: 0 Success`，但 `numEntries` 为空——结果码 0 只表示请求被处理，不代表有数据。要看返回的 `dn:` 条目数量。
- `-s one` 只返回直属子项：`dn: ou=people,dc=lab,dc=local`，不会递归进 `ou=people`。

## 认证绑定与过滤器

```bash
# 绑定管理员 DN 后按过滤器查人：-w 明文口令；交互式改为 -W 回车输入
ldapsearch -x -H ldap://<LDAP_IP>:389 -D "<BIND_DN>" -w <PASSWORD> -b <BASE_DN> -s sub "(uid=alice)" uid cn mail
# 列出全部用户：用 objectClass 过滤后只取 uid
ldapsearch -x -H ldap://<LDAP_IP>:389 -D "<BIND_DN>" -w <PASSWORD> -b ou=people,<BASE_DN> "(objectClass=inetOrgPerson)" uid mail
# 查组成员：过滤 cn=admins，取 member 属性
ldapsearch -x -H ldap://<LDAP_IP>:389 -D "<BIND_DN>" -w <PASSWORD> -b ou=people,<BASE_DN> "(cn=admins)" member
# 确认绑定身份
ldapwhoami -x -H ldap://<LDAP_IP>:389 -D "<BIND_DN>" -w <PASSWORD>
```

实测输出（`run2.txt` 第 7–53、74 行）：`uid: alice`、`cn: Alice Lab`、`mail:` 一行含 `@lab.invalid`；全量用户返回 alice 与 bob 两条；`(cn=admins)` 返回 `member: uid=alice,ou=people,dc=lab,dc=local`；`ldapwhoami` 输出 `dn:cn=admin,dc=lab,dc=local`。

绑定失败（`run2.txt` 第 54–55 行）在 grep 过滤后为空：错误写在 stderr，形如 `ldap_bind: Invalid credentials (49)`。样例核对时应看退出码或完整输出，不要把「过滤后为空」当成绑定成功。

## 失败输出与下一分支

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

- ldap-utils 2.6.14（ldapsearch/ldapwhoami）与 OpenLDAP slapd 实测；工具许可按各自上游仓库。
- 靶场脚本与输出在 `work/redteam/lab-20261222/`（本地，被 `.gitignore` 忽略）。
