# Plenti 本地编辑接口文件写入与删除

公告：GHSL-2024-297_GHSL-2024-298_plenti；CVE-2024-49380、CVE-2024-49381。

serve 的 postLocal 接口根据 JSON action 修改文件。只给绝对路径加点前缀不足以约束相对路径，也未覆盖删除目标的项目边界。

## 版本与证据

- 受影响/测试版本：测试 0.7.1；其余受影响边界未列明。
- 修复：0.7.2。
- 条件和缺口：修复提交 081edfd776bb6f50da302e55f9b1d44da29f69f1 明确约束到项目；原公告没有单独 PoC 请求，但给出两个完整问题的相关代码。
- PoC 状态：无独立 PoC。GHSL 给出两个问题的根因代码，没有完整独立触发请求。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [路径边界检查示例](../../../../Web%E5%AE%89%E5%85%A8/%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E5%8C%85%E5%90%AB/%E8%B7%AF%E5%BE%84%E4%BF%AE%E5%A4%8D%EF%BC%9A%E7%94%A8%E7%9C%9F%E5%AE%9E%E8%B7%AF%E5%BE%84%E4%B8%8E%E7%9B%AE%E5%BD%95%E7%9B%B8%E5%AF%B9%E5%85%B3%E7%B3%BB%E6%A3%80%E6%9F%A5%E4%B8%8B%E8%BD%BD%E8%BE%B9%E7%95%8C.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2024-297_GHSL-2024-298_plenti/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`5b7262d2e7619cda2f43c54ac230b8e3f69f09c453c7cddc05c728c62b7617b3`。
- <https://github.com/plentico/plenti/releases/tag/v0.7.2>
- <https://github.com/plentico/plenti/releases/tag/v0.7.1>
- <https://github.com/plentico/plenti/blob/01825e0dcd3505fac57adc2edf29f772d585c008/cmd/serve.go#L205>

已取得的维护者公告、修复或发行页面（上游地址）：


本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
