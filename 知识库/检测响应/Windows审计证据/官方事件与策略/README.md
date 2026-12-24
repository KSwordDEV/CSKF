# Windows 官方审计事件与策略

本主题实收 Microsoft Learn 完整页面 22 篇：16 篇事件字段章、1 篇命令行审计配置工程章、5 篇审计子类别策略参考。策略参考保留完整正文、建议表和事件清单，单列为参考，不把短清单算教程。另复用已有 4688 完整原文，不重复计入本批。

原文 HTML、静态 Markdown、原图、实体解码代码块和逐篇来源说明均在本地。全文再分发许可尚未核定，下面用路径标明位置，不链接被忽略的载荷。获取时没有执行文章中的命令、脚本或 XML，也没有读取终端事件日志。

## 先核对采集前提

1. 读 `本地阅读/站点文章/Audit Process Creation-304fdd131bdf/正文.md`，核对进程创建的成功审计、事件量和主机角色建议。
2. 读 `本地阅读/站点文章/命令行进程审核-8f02a349ccd3/正文.md`，区分“审核进程创建”与“在进程创建事件中加入命令行”。该章还解释基本策略覆盖高级子类别设置、4719 和命令行参数中的敏感信息。正文包含来源作者的事件生成实验及文件操作示例，仅作为原始材料保存，本机没有运行。
3. 读所需事件字段章的 Required Server Roles、Minimum OS Version、Event Versions 和 Security Monitoring Recommendations。旧版文档的最低系统版本不代表该系统当前仍受支持。

已存在的 [4688 字段读取短例](../../../Windows/基础与实践/按%20XML%20字段名读取%20Windows%204688%20进程事件.md) 保留原状。其英文完整官方原文已在 `知识库/参考资料/引用原文/本地阅读/Windows进程创建审计事件/原文.html`，本主题不另存副本。

## 事件字段章

下列目录均位于 `本地阅读/站点文章/`，打开目录内 `正文.md`。`原始响应.html` 是 HTTP 原件，可能带网站脚本，只作原件保留，不直接作为阅读页打开。

| 事件 | 查阅问题 | 目录 |
| --- | --- | --- |
| 4624 | 登录类型、目标账户、来源地址与 Logon ID | `4624(S) An account was successfully logged on-88c0ed555825` |
| 4625 | 登录失败的 Status、SubStatus、来源与失败原因 | `4625(F) An account failed to log on-7534a0002b8b` |
| 4648 | 显式凭据使用时的主体、目标账户与进程信息 | `4648(S) A logon was attempted using explicit credentials-3219e9385296` |
| 4672 | 新登录分配的特殊权限与主体关联 | `4672(S) Special privileges assigned to new logon-ca56af2eb643` |
| 4697 | 服务安装的路径、类型、启动方式与账户 | `4697(S) A service was installed in the system-5566faa5adcc` |
| 4698 | 新建任务、TaskContent 与版本增补的客户端进程字段 | `4698(S) A scheduled task was created-bde1ef8ce203` |
| 4702 | 任务更新、更新后的任务 XML 与主体 | `4702(S) A scheduled task was updated-093550c6f755` |
| 4719 | 审计子类别、策略变更内容与执行主体 | `4719(S) System audit policy was changed-167200a95ca2` |
| 4720 | 新建账户的主体与目标账户属性 | `4720(S) A user account was created-b072aedf465b` |
| 4726 | 删除账户的主体、目标 SID 与 Logon ID | `4726(S) A user account was deleted-67c2270ec877` |
| 4732 | 本地安全组新增成员的成员 SID、组与操作者 | `4732(S) A member was added to a security-enabled local group-f01842789cdf` |
| 4740 | 账户锁定与 Caller Computer Name | `4740(S) A user account was locked out-a60185402543` |
| 4768 | 域控制器签发 TGT 的状态、客户端和版本差异 | `4768(S, F) A Kerberos authentication ticket (TGT) was requested-f447c941d4b6` |
| 4769 | 域控制器服务票据请求的服务、状态与更新字段 | `4769(S, F) A Kerberos service ticket was requested-9b0757f87e27` |
| 4776 | 凭据验证的认证包、工作站、账户和错误码 | `4776(S, F) The computer attempted to validate the credentials for an account-9f9221246bf6` |
| 1102 | Security 日志被清除后的主体证据及调查建议 | `1102(S) The audit log was cleared-47cba3e2c82a` |

1102 只收事件 XML、字段解释、适用版本和检测建议，未收日志清除命令或实现。

## 策略与配置页面

| 类型 | 页面 | 目录 |
| --- | --- | --- |
| 配置工程章 | 命令行进程审核；双策略前提、覆盖冲突、敏感参数和来源实验 | `命令行进程审核-8f02a349ccd3` |
| 子类别策略参考 | Audit Process Creation | `Audit Process Creation-304fdd131bdf` |
| 子类别策略参考 | Audit Logon | `Audit Logon-cea534d61e28` |
| 子类别策略参考 | Audit Audit Policy Change | `Audit Audit Policy Change-58b1cd4c264c` |
| 子类别策略参考 | Audit Security System Extension | `Audit Security System Extension-674154bef0b8` |
| 子类别策略参考 | Audit Other Object Access Events | `Audit Other Object Access Events-9ad5deb49085` |

## 读版本与证据

- 16 篇事件和 5 篇子类别参考的中文 URL 实际返回英文归档正文；保留取得版本，没有把英文重收为第二篇。命令行配置章为中文。
- 4768、4769 页面包含 2025 年 1 月更新后的新增 XML 及旧版 XML。页面的旧 `Event Versions` 段与新样例并非处处同步，判断解析字段时同时核对顶部更新说明和具体 `<Version>`，不要只读旧段落。
- 4698、4702 页面说明 Windows 10 1903 起新增字段；不要假定旧系统必有客户端进程信息。
- 每篇 `来源说明.md` 记请求 URL、实际归档 URL、HTTP 信息、取得时间、原始与转换稿 SHA-256，以及页面实际给出的 `ms.date`、`updated_at`、`gitcommit`。页面时间、HTTP 时间和本机取得时间分别记录。
- 每篇 `代码块核验.md` 比较上游 HTML `pre` 的实体解码文本与静态稿围栏。保留事件查看器式前导 `-`、空行和尾空格，另存 `.txt`；不把这些显示文本擅自修成可导入 XML。
- 本批共 21 个上游代码块，逐块比较一致。正文明确图片 31 次引用，全部取得，按相同字节合并为 27 张原图；缺图为 0，不包括未跟随的外链与附件。截图展示官方事件或配置界面，不是本机观测证据。
- 正文中的已收页面链接改为本地互链，其他文档链接还原为上游绝对地址；没有因此继续抓取外链。
- 初次核验漏检了 4768 转换稿的结构损失：后 4 张表被压成连续文本，3 个锚点缺失，影响 7 次引用。现已仅据本地 HTML 恢复这 4 张表、标题、列表和锚点；该页 7 张表含表头行数为 13、24、59、8、11、7、24。原始 HTML、图片、代码块与其余 21 页未改。旧“错误 0”输出只作历史，不再作为结构完整结论；修复验收另存本路工作目录的 `repair-validation.md`。
- 公共校验 CLI 对跨文章复用图片有格式限制，仍会报 4 项路径错误；独立核验已确认目标、图源和字节正确。这次不复制重复图，也不改公共工具以消除该格式报错。

许可依据与未取得项见 [来源与许可](来源与许可.md)。本主题原创导读采用 MIT；该声明不覆盖 Microsoft 文档与截图。

<!-- kb-navigation:start -->

- [来源与许可.md](来源与许可.md)

<!-- kb-navigation:end -->
