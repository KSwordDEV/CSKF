将下面的页面保存为离线实验文件，用支持 DOM 的现代浏览器观察 URL hash 到 `innerHTML` 的数据流。输入使用代码中给出的编码标记；畸形百分号会让 `decodeURIComponent` 抛错。

```html
<!-- 保存为本地 toy 页面；只操作此页面 DOM，不读 Cookie、不向外发送数据。 -->
<div id="preview"></div>
<script>
// 实验输入：将地址片段设为 encodeURIComponent('<img src=x onerror="console.log(731)">') 的结果。
const value = decodeURIComponent(location.hash.slice(1));
// 故意脆弱：将输入解释为 HTML；图片加载失败时，事件属性可能执行。
document.getElementById('preview').innerHTML = value;
// 控制台出现 731 才说明此实验输入发生了脚本执行；看到 img 标签仅说明 HTML 被解析。
console.log('preview inserted');
</script>
```

实验要求没有阻断内联事件的 CSP，浏览器扩展或策略也可能改变现象。代码会更改实验页面 DOM 并输出控制台标记，相对路径 `x` 在本地页面中解析；不读取 Cookie 或向外发送数据。

代码根据课程 DOM-based cross-site scripting 的机制另写：https://portswigger.net/web-security/cross-site-scripting#dom-based-cross-site-scripting 。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

符合实验前提时，预期控制台出现 731。本批没有打开浏览器或执行页面。

相关阅读：

- [DOM XSS 修复：纯文本预览使用 textContent](DOM%20XSS%20修复：纯文本预览使用%20textContent.md)

## 本地参考原文

- PortSwigger跨站脚本：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PortSwigger跨站脚本/原文.html`；许可未核实，未公开分发。
