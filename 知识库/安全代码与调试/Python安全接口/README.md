# Python 安全接口

[返回编程调试](../../编程调试/README.md)

本主题新增两篇接口手册、一篇模块安全注意事项索引和一篇 CPython 审计事件表；另存既有 `secrets` 章节的版本参考及许可页，不重复计入新增。五篇安全材料和许可全文在本主题 `本地阅读/站点文章/`，本机可从 `本地阅读/README.md` 进入。公开仓库当前只发布本导读。

## 按问题查文档

| 当前问题 | 官方正文 | 重点与条件 |
| --- | --- | --- |
| HTTPS 客户端怎样验证服务端身份 | [ssl](https://docs.python.org/3/library/ssl.html) | 先读 Context creation、Verifying certificates、Security considerations，再按需要查 TLS 1.3；证书链校验、主机名匹配和应用授权分别判断 |
| 文件摘要、消息摘要与口令派生接口怎么选 | [hashlib](https://docs.python.org/3/library/hashlib.html) | 按用途查构造器、文件处理与 Key derivation；算法可调用不等于适合该安全用途，`usedforsecurity` 也不提供额外安全保证 |
| 哪些标准库对不可信输入有专门要求 | [Security Considerations](https://docs.python.org/3/library/security_warnings.html) | 全页是索引，须继续查实际模块的安全章节；本批没有归档其全部外链 |
| CPython 会报告哪些运行时审计事件 | [Audit events table](https://docs.python.org/3/library/audit_events.html) | 按事件名查参数与对应 API；事件清单不是自动启用的日志系统，也不证明事件已在应用中落盘 |
| 安全随机数、令牌和比较接口在哪里查 | [secrets](https://docs.python.org/3/library/secrets.html) | 本批是 3.15 版本参考，不计新增；库内已有 [Python 3.11 同章](../../参考资料/引用原文/Python311安全随机与常量时间比较接口/可读原文.md) |

### TLS 上下文的默认值

`ssl.create_default_context()`、`SSLContext(PROTOCOL_TLS_CLIENT)` 与其他构造方式不能混用同一套默认值推论。客户端除了证书链验证，还需提供正确的目标主机名；使用私有 CA 时配置所需信任，不用关闭验证代替排错。具体协议、验证选项和弃用信息按文档中的版本注记阅读。

推荐上下文也有环境条件。例如上游说明在支持的环境中，`SSLKEYLOGFILE` 会使 `create_default_context()` 启用密钥日志；部署配置及调试产物的管理同样需要检查。本批没有连接服务端、检查本机信任库或生成密钥日志。

### 审计表与安全注意事项索引

审计事件表由 CPython 文档生成，不能直接推断其他解释器有相同事件和参数。设计检测时应再查事件触发位置、解释器版本、采集机制与实际覆盖；本批未收 `sys.html` 的审计钩子接口全文，也没有安装或测试钩子。

Security Considerations 保存了标准库安全提醒的入口，包括不可信输入处理及导入路径等条件。一个索引页不等于已经取得所有模块的安全教程；本批仍按索引单列。

## 版本与核验

六份实收 HTML 均标为 **Python 3.15.3 documentation**，页末标注更新于 **2026-12-20 10:53 UTC**。`/3/` 是可变地址，快照以页面版本、取得时间和原文 SHA-256 定位，没有固定 CPython 提交号。没有完成 3.11 与 3.15 的全部语义差异比较。

主会话从每份整页 HTML 重新选择唯一 `div.body[role=main]`，只读核验：

- 新增四页：53 个标题、1,424 个 HTML 段落按序保留，60 个代码块逐字一致；4 张表的 206 行、642 个单元格逐格一致。段落数包含表格单元格里的 `p`，不是 1,424 节教程。
- 加上版本参考和许可：93 个标题、1,557 个段落、97 个代码块、5 张表／218 行／702 个单元格。`ssl` 转换稿补一行空表头以满足 Markdown 格式，不计入上游数据。
- 12 项原文／阅读稿 SHA-256 与来源说明一致；唯一 PNG 的摘要及完整解码通过，尺寸 500×320、11,070 字节。该图保留 API 参数的树形关系，未以 OCR 文本代替原图。
- 初验 28 个载荷文件均实际被 Git 忽略，零跟踪；随后补入的本地阅读入口单独检查忽略与链接。原始 HTML 和图片未改写。

文档版本与本机解释器、链接的 OpenSSL 版本分别记录。本批未探测后两项，也没有运行上游的 TLS 连接、随机数生成、口令派生、验证或审计钩子示例；示例输出属于上游文档。

## 出处与许可

发布者：Python Software Foundation。正式取得时间：2026-12-20 14:58—15:05 UTC，逐页精确值、实际响应地址与 SHA-256 见本地来源说明；HTTP 日期不当作发布日期。

上述五个官方地址及 [History and License](https://docs.python.org/3.15/license.html) 的整页原件已保存。正文适用 PSF License Version 2；文档中的 examples、recipes 和其他代码另可按 0BSD 使用。许可页同时包含历史与第三方条款，保留原文，不以本库 MIT 替换。当前全文、转换稿和图片留在本地忽略目录；本导读为本库原创，采用 MIT。
