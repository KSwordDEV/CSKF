# XSS 本地演示：把查询值直接拼入 HTML 正文

使用 Python 3.11+、Flask 3.1.x，将代码保存为 `toy_xss.py`。服务只绑定 `127.0.0.1:5000`，不保存持久数据。用浏览器访问固定实验地址会发起一次页面请求：`http://127.0.0.1:5000/?q=%3Cscript%3Edocument.title%3D%27toy-xss%27%3C%2Fscript%3E`。

```python
from flask import Flask, Response, request
app = Flask(__name__)
@app.get("/")
def index():
    # Flask 已将查询参数 URL 解码；这里的 q 因而可能包含真实的 HTML 标签。
    q = request.args.get("q", "hello")
    # 故意保留的 toy 缺陷：q 与页面标记一起组成响应，浏览器会解析其中的标签。
    body = "<!doctype html><title>toy</title><p>" + q + "</p>"
    return Response(body, content_type="text/html; charset=utf-8")
if __name__ == "__main__":
    # 关闭调试器与自动重载，避免额外暴露或重复启动；仅监听本机。
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
```

浏览器允许内联脚本时，预期固定输入把当前实验页面标题改为 `toy-xss`。示例未设置 CSP；修复见[在 HTML 文本节点前转义](XSS%20修复：在%20HTML%20文本节点前转义.md)。

机制来源：[Flask：跨站脚本与输出转义](https://flask.palletsprojects.com/en/3.1.x/web-security/#cross-site-scripting-xss)、[Flask 开发服务器绑定选项](https://flask.palletsprojects.com/en/3.1.x/api/#flask.Flask.run)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

按 Ctrl+C 停止本地 HTTP 服务。本次未启动服务或访问页面。

## 本地参考原文

- [Flask接口参考：全文](../../参考资料/引用原文/Flask接口参考/原文正文.md)
- [Flask的Web安全：全文](../../参考资料/引用原文/Flask的Web安全/原文.rst)
