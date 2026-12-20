在现代浏览器的普通 `div#preview` 中展示 URL hash 时，使用 `textContent` 替换预览内容。页面必须已有这个容器；下面同时处理百分号编码错误，并检查当前容器是否生成了 `img` 节点。

```javascript
// 浏览器片段：页面需有普通 div#preview；只接受纯文本预览需求。
const preview = document.getElementById('preview');
// 捕获错误的百分号编码，避免 malformed URI 让预览脚本中止。
let value;
try { value = decodeURIComponent(location.hash.slice(1)); }
catch { value = '[输入编码无效]'; }
// textContent 产生文本节点；输入中的标签和事件属性保留为可见文本。
preview.textContent = value;
// 测试标记应没有生成 img 节点；这条断言只覆盖当前预览容器。
console.assert(preview.querySelector('img') === null);
```

适用普通 HTML 文本容器；不要拿它向 script/style 填不可信代码。富文本需求另用维护中的 HTML 清理器。参考 OWASP Safe Sinks，代码另写：https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html#safe-sinks 。

完整机制说明可读本地[XSS 输出编码原文](XSS输出编码速查/原文.md)，其文末保留快照版本和许可。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

这段代码会替换预览框子节点，不请求网络。预期 `img` 标记作为文字显示，当前容器不会因该输入新增 `img` 元素；没有本机实测。

相关阅读：

- [DOM XSS：用控制台标记观察 innerHTML 的危险数据流](DOM%20XSS：用控制台标记观察%20innerHTML%20的危险数据流.md)

## 本地参考原文

- [OWASP跨站脚本防护：全文](../../参考资料/引用原文/OWASP跨站脚本防护/原文.html)
