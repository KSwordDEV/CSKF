# GitHub Pages 版本浏览

公开页面：<https://ksworddev.github.io/CSKF/>

页面从 GitHub 对应提交按需读取知识库、学习任务与项目文档，只展示远端版本；不打包正文、原图或本地阅读目录，不执行收录的 HTML、源码或命令。导航与变更静态 JSON 仅作发布派生数据，不替代仓库原生文件。

## 启用

仓库管理员在 Settings → Pages 选择 GitHub Actions 作为 Source；合并或推送 main 后自动部署，也可在 Actions 手动运行。不启用 Actions 时可选 Deploy from a branch（main /docs），但按公共 GitHub API 逐页读取，受未授权频率与单次提交最多 3,000 变更文件限制。

本地预览：

```powershell
python 工具/build_pages.py --output /tmp/cskf-pages
python -m http.server 8080 --directory /tmp/cskf-pages
```

打开 http://localhost:8080。正文仍需连接 GitHub；本地 Python 阅读服务见 [查询指南](查询指南.md)。
