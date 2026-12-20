# Redis：命令/键 ACL、权限 dry run 与监听配置

本条登记 Redis Ltd. 的安全文档，入口为 https://redis.io/docs/latest/operate/oss_and_stack/management/security/ 。本批只保留出处和独立编写的命令，未制作整页镜像，也不收云控制台、账户页面或无关的密码存储实现内容。

参考范围为 security/ 中的 Network security、Protected mode，security/acl/ 中的用户规则、reset、命令及键模式，以及 /docs/latest/commands/acl-dryrun/ 的接口信息。

文档使用混合许可，登记名为 LicenseRef-Redis-Docs-Mixed。核查的 LICENSE 首段说明网站和文档适用 CC BY-NC-SA 4.0，部分历史内容另可用 CC BY-SA 4.0；具体页面是否属于历史例外尚未固定到提交，不能把全部 latest 页面当作同一宽松许可。全文归档前须核定页面版本及非商业、相同方式共享条件，许可文件为 https://raw.githubusercontent.com/redis/docs/main/LICENSE 。

