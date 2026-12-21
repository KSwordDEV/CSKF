# Winbindex（CSKF 部署）

本目录是 Winbindex 的独立网页部署，不是嵌入或重定向到原站。通过 CSKF 的现有 GitHub Pages 构建流程发布到 `/CSKF/winbindex/`。

- 原项目：[m417z/winbindex](https://github.com/m417z/winbindex)
- 上游前端版本：[0eedc329aa7a4733930da031f231a0fe98004877](https://github.com/m417z/winbindex/tree/0eedc329aa7a4733930da031f231a0fe98004877)
- 许可：[GPL-3.0](LICENSE)，上游源码及第三方依赖完整来源见固定提交；保留上游依赖内的声明。
- 本目录保留页面所需的静态 JS/CSS、图标与资源；不复制上游 CNAME、构建工作流或大型数据/历史分支。
- x64：`https://raw.githubusercontent.com/m417z/winbindex/gh-pages/data`，浏览器按文件名读取实时上游索引。
- ARM64/Insider：使用上游前端原有的公开数据 URL（`https://m417z.com/winbindex-data-arm64` 和 `https://m417z.com/winbindex-data-insider`）。
- 文件下载仍通过 Microsoft 公共符号服务器；CSKF 不托管 Windows 二进制或上游索引的完整离线副本。

CSKF 的改动：更改默认数据路径，明确 JSON 响应类型，编码文件名路径，增加加载失败提示、返回知识库入口和部署说明，移除 Google Analytics。原项目与本部署没有官方关联。

本目录的 Winbindex 派生代码继续使用 GPL-3.0；CSKF 其余原创内容保留各自许可。
