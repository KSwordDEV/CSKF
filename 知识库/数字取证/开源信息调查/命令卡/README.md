# OSINT 命令卡

本目录按 RED-HANDOFF「OSINT 与公开信息收集」组织可复制命令，当前收录 R-OSINT-13。每张卡按“对象 → 读取/验证 → 清理或证据保存”组织，命令只使用占位符，不写真实主机、账号或凭据。

## 索引

| 编号 | 命令卡 | 内容 |
| --- | --- | --- |
| R-OSINT-13 | [元数据提取.md](元数据提取.md) | ExifTool 读取 Office/PDF/图片元数据、批量 CSV、Office XML、pdfinfo、图片 EXIF 与副本清理 |

## 证据状态与工具

- R-OSINT-13 为 `靶场实测`：Ubuntu 24.04.4 LTS（WSL2），ExifTool 13.70、pdfinfo 24.02.0、ImageMagick 6.9.12-98、UnZip 6.00。
- 样本为本地生成的虚构 DOCX/PDF/JPEG/PNG，作者、公司、时间均为占位值；原始输出与样本在本地工作区，不提交。
- ExifTool 读取 DOCX 的 XMP/XML 属性需要 Perl 的 `Archive::Zip`；缺失时只会显示 `FileType: ZIP` 和安装提示，卡片内给出 `unzip -p` 的回退方法。
- ExifTool 13.70 不支持写入 DOCX；清理 Office 文档需改用 `mat2` 或 Office 的文档检查功能，卡片内把该分支标为失败分支。

## 链接与来源

- 上级：[开源信息调查](../README.md)。
- 取证与宏检查：[文档检查](../../操作命令卡/文档检查.md)、[证据哈希](../../操作命令卡/证据哈希.md)。
- 待办入口：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)。
- 来源与许可：项目自行补写，MIT；工具许可以 ExifTool、poppler、ImageMagick、Info-ZIP 各自官方仓库为准。

<!-- kb-navigation:start -->

- [元数据提取.md](元数据提取.md)

<!-- kb-navigation:end -->
