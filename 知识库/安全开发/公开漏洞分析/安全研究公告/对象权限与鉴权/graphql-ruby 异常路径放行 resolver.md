# graphql-ruby 异常路径放行 resolver

公告：GHSL-2026-152_graphql-ruby；上游未分配 CVE。

Execution::Next 的 resolver 捕获 UnauthorizedError 后将 is_authed 设为 true，继续调用 resolve；旧 Interpreter 路径不受同一逻辑影响。

## 版本与证据

- 受影响/测试版本：>=2.5.23,<=2.6.5；测试 2.6.5 并在 2.6.1 重现。
- 修复：2.6.6。
- 条件和缺口：公告含完整 Ruby 对照 PoC 与作者输出；这里没有运行。源码引用 8b9f621 是短提交，完整固定提交待补。
- PoC 状态：复现步骤/请求。GHSL 含完整 Ruby 脚本、Ruby 3.3 环境说明及新旧执行路径输出；clone 指令默认分支可变，须另按测试版固定。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [对象归属查询示例](../../../../Web%E5%AE%89%E5%85%A8/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90/IDOR%20%E4%BF%AE%E5%A4%8D%EF%BC%9A%E5%9C%A8%E5%AF%B9%E8%B1%A1%E6%9F%A5%E8%AF%A2%E4%B8%AD%E5%90%8C%E6%97%B6%E7%BA%A6%E6%9D%9F%E9%A1%B9%E7%9B%AE%20ID%20%E4%B8%8E%E5%BD%93%E5%89%8D%E6%89%80%E6%9C%89%E8%80%85.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2026-152_graphql-ruby/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`fb7a9c804b48583039dab4e9ecff74976e68f064efb1b508c7221159245c1493`。

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/rmosolgo/graphql-ruby/releases/tag/v2.6.6>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
