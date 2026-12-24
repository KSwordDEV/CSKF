# 上游原文说明：YARA-Rules 规则示例（覆盖映射与跨主题引用）

- 来源：<https://github.com/Yara-Rules/rules>，固定提交 `0f93570194a80d2f2032869055808b0ddcdfb360`，取得时间 2026-12-24（`git clone --depth 1`）。
- 许可：**GNU General Public License v2 (GPL-2.0)**（全文见 [LICENSE](LICENSE)，两个 `.yar` 文件头部也带有 GPLv2 声明注释）。**非 MIT 许可：独立归档，不并入自写 MIT 内容**；不得将这些规则并入 MIT 自写规则集。

## 文件说明

- `capabilities/capabilities.yar`：上游同名文件，含 `inject_thread`、`screenshot`、`network_smtp_raw` 等基于 API/字符串组合的 YARA 规则；注意文件内 `create_process` 与 `persistence` 两条规则因上游 Issue #101「High FP rate」被整段注释停用——本库保留这一误报边界原文证据。
- `maldocs/Maldoc_DDE.yar`：`Contains_DDE_Protocol` 规则，展示 `meta`（`author`、`description`、`reference`、`date`、`filetype`）、OLE2 文件头字节序列 `$doc` 与 `($doc at 0) and 2 of (...)` 条件结构；同样不带 ATT&CK ID 字段，说明 YARA 映射需要靠 `meta.reference`/标签或人工对照补齐。
