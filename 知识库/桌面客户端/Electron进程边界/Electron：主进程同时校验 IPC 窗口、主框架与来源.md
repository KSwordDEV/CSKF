# Electron：主进程同时校验 IPC 窗口、主框架与来源

示例须使用仍受支持、具备 WebFrameMain.origin 和 event.senderFrame.origin 的 Electron 版本。mainWindow 是主进程持有、已创建且存活的可信 BrowserWindow，只加载应用管理的 HTTPS 页面。https://app.example.invalid 是需要替换的固定允许来源，不能从请求参数读取。

```javascript
const {ipcMain} = require('electron');
// 在主进程注册一次；mainWindow 由应用启动代码持有。
ipcMain.handle('preferences:read', (event) => {
  const frame = event.senderFrame;
  // sender 限定窗口，mainFrame 限定顶层；空/过期框架直接拒绝。
  if (!frame || event.sender !== mainWindow.webContents ||
      frame !== mainWindow.webContents.mainFrame ||
      frame.origin !== 'https://app.example.invalid') {
    throw new Error('untrusted IPC sender');
  }
  // 示例只返回预先挑选的数据，不把 Electron 对象或任意配置文件传给页面。
  return {theme: 'dark'};
});
```

执行会注册 preferences:read 处理器，实际调用只返回固定的偏好字段。origin 比解析 URL 字符串更能表达 about:blank/blob 等文档的来源；框架可能为 null，必须先检查。通过校验不代表页面没有 XSS，通道参数和后端操作仍须各自验证。示例不适用于 file:// 的空或不透明来源；兼容旧版时，应升级或采用经核对的等价来源机制，不能删掉来源校验。

出处：[Electron Security / Validate the sender of all IPC messages](https://www.electronjs.org/docs/latest/tutorial/security#17-validate-the-sender-of-all-ipc-messages)，2026-12-20 读取的 latest 文档。本地编写，未启动 Electron。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

版本依据为 2026-12-20 读取的 latest 文档，未锁定具体大版本。

预期结果：同时满足窗口、顶层框架和 origin 三项条件时返回 {theme:'dark'}；其余 IPC 请求使 invoke Promise 被拒绝。本次未启动 Electron 桌面进程，未实测。

## 本地参考原文

- [Electron安全指南：全文](../../参考资料/引用原文/Electron安全指南/原文正文.md)
