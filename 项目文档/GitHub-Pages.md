# GitHub Pages 版本浏览

公开页面地址：<https://ksworddev.github.io/CyberSecurityKnowledgeFramework/>

- 顶部只保留提交、目录、阅读、变更和 GitHub 入口；两个侧栏均可开关。窄屏默认收起侧栏，文档使用全宽阅读；窄对比区域按块上下展示前后版本，目录变更分布按需展开。
- 按 main 可达提交选择历史版本，所有正文读取都固定在完整 commit SHA。
- 提交对比以第一父提交为基准；根提交与空版本对比。分类分布和文件状态来自 Git，识别内容完全相同的路径移动；带内容修改的移动可能显示为删除、新增。
- Markdown 变更按段落对齐后渲染前后内容；源代码按文本行对齐，原图双栏预览。大文件或段落超限时显示完整对照，非文本文件保留路径与原文件入口。
- 页面仅展示远端版本，公开页面不打包知识库正文、原图或本地阅读目录；按需从 GitHub 对应提交读取。不执行收录的 HTML、源码或命令。Markdown 使用随附的 MIT 许可 marked 库，原始 HTML 中仅保留有限安全标签。
- GitHub Actions 构建目录树与变更的静态 JSON，仅作为发布派生数据，不是知识库的记录或索引。仓库原生文件仍是唯一来源，不提交生成数据。

## 启用
仓库管理员打开 Settings → Pages，选择 GitHub Actions 作为 Source。合并或推送 main 后自动部署，也可从 Actions 手动运行 Deploy versioned knowledge browser。
若暂不使用 Actions，可选 Deploy from a branch，选择 main /docs；该方式从公共 GitHub API 逐页读取历史，受未授权 API 频率和每次提交最多 3,000 个变更文件的返回限制。建议使用 Actions 静态历史索引。

本地预览：在提交这些文件后运行 `python 工具/build_pages.py --output /tmp/cskf-pages`，再运行 `python -m http.server 8080 --directory /tmp/cskf-pages` 后打开 http://localhost:8080 。正文仍需连接 GitHub，原来的本地 Python 阅读服务保持不变。
