# Redis 7+：用 ACL DRYRUN 检查命令和键范围

示例适用于 Redis 7.0+，在交互式 redis-cli 中执行，管理员须有 ACL DRYRUN 权限。已有用户 cache_reader 的规则须仅允许 GET 和 cache:*，没有额外的 selector 或授权。

```text
# 三条均为交互式 redis-cli 输入；被检查的 GET/SET 不会真正执行。
# 命令与键范围都允许时，预期返回 OK，不会返回键值。
ACL DRYRUN cache_reader GET cache:demo
# 命令不在允许集合内：预期返回无命令权限的诊断字符串。
ACL DRYRUN cache_reader SET cache:demo sample
# 即使命令是 GET，键也必须命中用户模式；本条应报告键权限不足。
ACL DRYRUN cache_reader GET private:demo
```

DRYRUN 只模拟权限决策，不执行目标数据命令，也不验证账号实际认证、网络可达性、键值是否存在、脚本内部行为或后续配置持久化。可先保持用户 off 来检查规则；返回 OK 不代表实际登录路径可用。拒绝诊断文本可能随版本变化，断言不应依赖完整报错字符串。

出处：[Redis ACL DRYRUN](https://redis.io/docs/latest/commands/acl-dryrun/)，Available since 7.0.0、Return information。本地编写检查配方，三条命令均未运行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：第一条返回 OK，后两条返回权限拒绝诊断，不读取或修改示例键。本次三条命令均未运行，未实测。

## 本地参考原文

- Redis访问控制规则预演：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Redis访问控制规则预演/原文.html`；许可未核实，未公开分发。
