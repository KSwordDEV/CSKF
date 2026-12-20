# PostgreSQL权限工程

新增官方文档3篇。三个`current`页面取得时均明确标为PostgreSQL 19，不能把浮动URL当固定版本；库内已有PostgreSQL 18行安全材料，本批按实际大版本保留，不覆盖旧件。

## 按问题阅读

| 本地正文标题 | 解决的问题 | 要检查的条件 |
| --- | --- | --- |
| Privileges | 谁拥有对象、谁被授予哪些动作 | 所有者、PUBLIC、GRANT/REVOKE、授权选项及ACL显示；默认权限与显式空权限分别判断 |
| Row Security Policies | 已有表权限后，哪些行可见或可写 | USING与WITH CHECK、允许性与限制性策略、所有者与BYPASSRLS的适用范围 |
| The pg_hba.conf File | 连接会匹配哪条访问规则 | 类型、地址、数据库、用户及include顺序；首条匹配认证失败不会继续尝试后续记录 |

排查时先区分连接规则匹配、身份认证、对象授权与行级过滤发生在哪一层。配置文件的加载方式及变更生效条件还需结合实际平台核对。这里的SQL、配置和结果均为上游示例，没有连接数据库或执行验证。

## 归档状态

三份原始HTML、三份阅读稿及来源信息保存在本主题 `本地阅读/站点文章/`。19个原pre与19个Markdown围栏逐块文本、换行和顺序核对一致。对象权限页两张正文表分别含16、15行，未发现合并单元格；采集器的展平警告来自全页面导航表，正文两表另已核对。三篇明确img均为0，无新增原图或已知img缺失。

相邻文档和外链未递归保存，阅读稿中的相对站点链接尚未全部改写，不声称离线拥有整套PostgreSQL手册。原始HTML不直接在浏览器打开，避免加载其中的远端资源。

## 来源、版本与许可

发布者：The PostgreSQL Global Development Group。取得日期：2026-12-20 UTC；页面实际大版本19，补丁号和固定提交未提供，分别保留响应摘要定位快照。页面`article:published_time`为2026-11-19T14:06:20.852311，只作为元数据保存，不据此判断该版首次发布时间。

| 文档 | 原始与实际响应地址 | 原HTML SHA-256 |
| --- | --- | --- |
| Privileges | https://www.postgresql.org/docs/current/ddl-priv.html | `05dbc27e8be4629c88aa39fea5984755aae08b8f2e03ef551c0fe58ee4728f86` |
| Row Security Policies | https://www.postgresql.org/docs/current/ddl-rowsecurity.html | `897da1fc71bb2d6e8cae9ec0340bc6ec1f41efc9a0db1f9fa83113e7958e9002` |
| The pg_hba.conf File | https://www.postgresql.org/docs/current/auth-pg-hba-conf.html | `8d296254a9e4850592b587a5598bbed42995f91dfbbc1c537af82659ffeff5a0` |

文档采用PostgreSQL License；已有[官方许可依据](../../../参考资料/引用原文/许可依据/PostgreSQL文档许可/来源说明.md)明确包含documentation，再分发须保留许可、版权及免责。完整HTML本批仍留本地。本文为本库原创导读，采用MIT。
