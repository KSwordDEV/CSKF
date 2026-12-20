# Redis：先以禁用状态定义只读键前缀 ACL

示例适用于 Redis 6+ ACL，由有 ACL 管理权限的管理员在交互式 redis-cli 中输入，不能作为操作系统 Shell 命令执行。受控配置目标是 cache_reader；执行前，须确认没有业务正在使用该账号。

```text
# reset 清除已有命令/键/凭据等规则；off 明确保持账号不可登录。
# ~cache:* 只匹配键名前缀，+get 只授予单个读取命令，不授予整个命令类别。
ACL SETUSER cache_reader reset off ~cache:* +get
# 只核对该账号的配置，不输出所有用户的 ACL。
ACL GETUSER cache_reader
```

reset 会撤销已有用户的原权限和凭据，可能中断后续认证。凭据注入、账号启用和配置持久化由既有受控部署流程完成；不要添加 nopass，也不要把示例明文口令写入源码。ACL 前缀限制不能证明跨用户数据已合理分区，仍须审查键命名和实际读取路径。GETUSER 的返回结构须按部署版本复核。

出处：[Redis ACL / ACL rules、Create and edit user ACLs](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)。本地编写运维片段，未连接 Redis。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：SETUSER 返回 OK，GETUSER 显示用户为 off、仅有 GET 命令权限且键范围为 cache:*；账号此时不能登录，也不会写入业务键。本次未连接 Redis，未实测。

## 本地参考原文

- Redis访问控制列表：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Redis访问控制列表/原文.html`；许可未核实，未公开分发。
- Redis安全配置：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Redis安全配置/原文.html`；许可未核实，未公开分发。
