# Electron：preload 只暴露一个固定 IPC 能力

使用仍受支持的 Electron 12+ 版本。BrowserWindow 须显式设置 contextIsolation: true、nodeIntegration: false，并使用隔离 preload。主进程须已注册 preferences:read 处理器并校验 sender。

```javascript
// preload.js：在隔离世界中使用 Electron API，不把原始模块放到页面。
const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('preferences', {
  // 页面只能触发这一条固定通道；方法不接收 channel 或任意配置键。
  // 不暴露 ipcRenderer、ipcRenderer.invoke 或通用 send(name, payload)。
  read: () => ipcRenderer.invoke('preferences:read')
});
```

执行会向页面注册只读的 preferences 能力；页面调用 window.preferences.read() 后触发固定 IPC，并得到 Promise。该接口不接受写文件、执行命令或选择 IPC 名称的参数。contextIsolation 自 Electron 12 默认启用，显式配置便于审查；contextBridge 不能替代主进程授权。新增功能应单独添加表达具体操作的方法和固定通道，不能改成接受任意通道的通用分发器。

出处：[Electron Context Isolation / Security considerations](https://www.electronjs.org/docs/latest/tutorial/context-isolation#security-considerations)；[Electron Security](https://www.electronjs.org/docs/latest/tutorial/security)。基于 API 语义本地编写，未加载 preload 或 renderer。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

版本依据为 2026-12-20 读取的 latest 文档。

预期结果：页面只获得 preferences.read 方法，不能通过该 API 选择任意 IPC 名称。本次未启动 Electron，也未加载 preload 或 renderer。

## 本地参考原文

- [Electron上下文隔离：全文](../../参考资料/引用原文/Electron上下文隔离/原文.html)
- [Electron安全指南：全文](../../参考资料/引用原文/Electron安全指南/原文正文.md)
