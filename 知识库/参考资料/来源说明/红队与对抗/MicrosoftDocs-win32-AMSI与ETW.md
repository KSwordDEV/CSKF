# MicrosoftDocs/win32：AMSI 与 ETW 官方文档

- 上游：[MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32)
- 发布者：Microsoft（Windows 开发文档）
- 固定提交：`bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`
- 取得时间：2026-12-20
- 许可：CC BY 4.0；上游 `LICENSE` 保存在归档目录。署名 Microsoft，保留许可文本；标注改动（本库未改动原文，仅在导航页说明读取范围）。
- 取得方式：`git clone --depth 1 --filter=blob:none --sparse`，再 sparse-checkout 取 `desktop-src/AMSI` 与实际选定的 `desktop-src/ETW` 文档；没有携带上游 Git 历史。
- 选定范围：`desktop-src/AMSI/**`（Markdown、`toc.yml`、`images/*`）与 ETW 的 `about-event-tracing.md`、`event-tracing-sessions.md`、`configuring-and-starting-an-event-tracing-session.md`、`consuming-events.md`、`event-tracing-tools.md`、`event-tracing-samples.md`、`enumerating-providers.md`。
- 排除：其余 ETW 参考页、驱动开发章节、`index` 与仓库其他目录。
- 归档位置：[终端检测机制官方文档](../../../../知识库/红队与对抗/终端检测机制官方文档/README.md)。
- 校验：该目录下 `MicrosoftDocs-win32/SHA256SUMS.txt` 列出 26 个文件的 SHA-256。
- 状态：静态文档，原文未翻译、未改动；未在本机执行 AMSI 调用或 ETW 会话。
