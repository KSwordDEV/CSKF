# XSS 修复：在 HTML 文本节点前转义

使用 Python 3.11+、Flask 3.1.x 和 MarkupSafe 3.x，配套文件为 [toy_xss_fixed.py](toy_xss_fixed.py)。5000 端口若还运行旧实验，先停止旧进程。输入是原始查询值 `q`，输出位置固定在 `<p>` 的文本节点中。

```python
from flask import Flask, Response, request
from markupsafe import escape
app = Flask(__name__)
@app.get("/")
def index():
    raw = request.args.get("q", "hello")
    # escape 将 <、>、&、引号转换为 HTML 实体；在最后一次输出时处理原始值。
    safe_text = escape(raw)
    body = "<!doctype html><title>toy</title><p>" + str(safe_text) + "</p>"
    return Response(body, content_type="text/html; charset=utf-8")
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
```

预期[直接拼入 HTML 的演示](XSS%20本地演示：把查询值直接拼入%20HTML%20正文.md)中的固定输入显示为可见脚本文字，标题保持 `toy`。此编码只针对 HTML 文本节点；JavaScript 字符串、CSS、URL 目的地分别需要对应序列化或约束。避免重复转义，也不要把原始输入包进 `Markup`。回归见[验证响应保留文字并转义标签](XSS%20回归：验证响应保留文字并转义标签.md)。

机制来源：[MarkupSafe escape](https://markupsafe.palletsprojects.com/en/stable/escaping/#markupsafe.escape)、[Flask XSS 说明](https://flask.palletsprojects.com/en/3.1.x/web-security/#cross-site-scripting-xss)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

运行时监听 `127.0.0.1:5000`，按 Ctrl+C 停止。

## 本地参考原文

- [MarkupSafe转义接口：全文](../../参考资料/引用原文/MarkupSafe转义接口/原文.html)
- [Flask的Web安全：全文](../../参考资料/引用原文/Flask的Web安全/原文.rst)
