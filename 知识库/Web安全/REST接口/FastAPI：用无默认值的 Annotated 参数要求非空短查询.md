# FastAPI：用无默认值的 Annotated 参数要求非空短查询

以下写法使用 Python 3.10+，需安装 FastAPI 和匹配的 Pydantic 依赖。查询参数 `q` 没有默认值，并限制长度为 1 到 80。

```python
from typing import Annotated
from fastapi import FastAPI, Query
app = FastAPI()

@app.get('/search')
async def search(q: Annotated[str, Query(min_length=1, max_length=80)]):
    # q 无默认值：缺失会进入请求验证错误处理；类型写 str 本身不限制长度。
    # 长度按字符串计算；min_length=1 仍允许空白字符串，需按业务另外处理。
    return {'query': q}
```

把签名改成 `q: Annotated[str | None, Query(max_length=80)] = None` 会允许省略 q。80 是示例选择的业务上限，框架没有替接口决定该长度。参数通过验证后仍需独立执行授权。

出处：[Query Parameters and String Validations / Add more validations、Required parameters](https://fastapi.tiangolo.com/tutorial/query-params-str-validations/)。官方页面为滚动文档，2026-12-20 读取。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

版本核对地址：https://raw.githubusercontent.com/fastapi/fastapi/master/fastapi/__init__.py 。读取值为 0.168.3，只用于说明同期源码版本，不能据此把滚动网页视为固定发布版。

预期缺失、空串或超过 80 字符的 `q` 进入默认请求验证错误处理，通常返回 422。未运行服务。

## 本地参考原文

- [FastAPI查询参数验证：全文](../../参考资料/引用原文/FastAPI查询参数验证/原文.html)
