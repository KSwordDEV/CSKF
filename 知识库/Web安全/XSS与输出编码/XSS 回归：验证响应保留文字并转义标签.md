# XSS 回归：验证响应保留文字并转义标签

使用 Python 3.11+ 和 Flask 3.1.x，配套模块保存在同目录 [toy_xss_fixed.py](toy_xss_fixed.py)，机制见 [HTML 文本节点转义示例](XSS%20修复：在%20HTML%20文本节点前转义.md)。导入时 `__main__` 分支不执行，测试客户端只在进程内调用视图，不监听端口。两个输入分别是脚本标记字符串和带 `&` 的普通文本。

```python
from toy_xss_fixed import app
with app.test_client() as client:
    # query_string 负责 URL 编码；传入原始字符串，避免测试本身重复编码。
    r = client.get("/", query_string={"q": "<script>document.title='toy-xss'</script>"})
    text = r.get_data(as_text=True)
    assert r.status_code == 200
    assert r.mimetype == "text/html"
    assert "<script>" not in text  # 响应里应消失可解析的脚本起始标签。
    assert "&lt;script&gt;" in text  # 输入仍存在，只转换了输出表示。
    normal = client.get("/", query_string={"q": "A&B"}).get_data(as_text=True)
    assert "<p>A&amp;B</p>" in normal
    print("HTML response checks passed")
```

预期响应状态、MIME 和转义断言全部通过。这组检查只观察服务端响应；浏览器执行、DOM 后续改写和 CSP 行为要另做浏览器实验。模板或输出上下文变化时，同步调整断言。

机制来源：[Flask 测试客户端](https://flask.palletsprojects.com/en/3.1.x/testing/#sending-requests-with-the-test-client)、[MarkupSafe escape](https://markupsafe.palletsprojects.com/en/stable/escaping/#markupsafe.escape)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

配套模块与正文代码相同；未执行本页测试，也未验证示例在浏览器中的行为。

## 本地参考原文

- [Flask31测试客户端：全文](../../参考资料/引用原文/Flask31测试客户端/原文.rst)
- [MarkupSafe转义接口：全文](../../参考资料/引用原文/MarkupSafe转义接口/原文.html)
