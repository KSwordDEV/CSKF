# Electron：IPC 订阅只把校验后的数值交给页面回调

使用具备 contextBridge 的受支持 Electron 版本，preload 须处于隔离环境，并设置 contextIsolation:true、nodeIntegration:false。主进程只向目标窗口发送 export:progress 数值，页面传入函数回调。以下是独立的 preload API 示例，应避免与其他初始化代码重复注册同名桥。

```javascript
const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('exportProgress', {
  subscribe: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('callback required');
    const listener = (_event, value) => {
      // _event 留在 preload；只把已验证的百分比交给 renderer。
      if (Number.isFinite(value) && value >= 0 && value <= 100) callback(value);
    };
    ipcRenderer.on('export:progress', listener);
    // 页面卸载组件时调用返回函数；保留同一个 listener 才能准确移除订阅。
    return () => ipcRenderer.removeListener('export:progress', listener);
  }
});
```

执行会注册固定事件的监听器。页面多次订阅会创建多个监听器，调用方应保存每次返回的取消函数，并在不再需要时清理。主进程仍须控制通知接收者，不能把 IPC 用作跨用户广播通道；此封装也没有限制页面订阅频率。

出处：[Electron Security / Do not expose Electron APIs to untrusted web content](https://www.electronjs.org/docs/latest/tutorial/security#20-do-not-expose-electron-apis-to-untrusted-web-content)。本地编写的包装及清理示例，未启动进程或发送消息。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

版本依据为 2026-12-20 读取的 latest 文档。

预期结果：页面回调只收到 0–100 的有限数值，事件对象留在 preload；调用返回的取消函数会移除本次注册的 listener。本次未启动 Electron 进程或发送消息，未实测。

## 本地参考原文

- [Electron安全指南：全文](../../参考资料/引用原文/Electron安全指南/原文正文.md)
