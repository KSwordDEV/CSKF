# Electron：IPC sender、contextBridge 与回调事件隔离

本条登记 Electron contributors / OpenJS Foundation 的文档候选，入口为 https://www.electronjs.org/docs/latest/tutorial/security 。拟选 docs/tutorial/security.md 的 IPC sender、桥接 API 小节，以及 docs/tutorial/context-isolation.md 的 Security considerations。本批只保存独立编写的短卡和事实出处，未收录上游全文。

Electron 仓库的 MIT 许可涵盖软件和 associated documentation files，复制或实质改编须保留版权及许可。许可地址为 https://raw.githubusercontent.com/electron/electron/main/LICENSE 。后续归档应先固定 docs/ 下对应文件的版本；不收应用安装包、完整 Electron 运行时、账户信息，也不将授权扩展到第三方商标、截图、图片或外链。

