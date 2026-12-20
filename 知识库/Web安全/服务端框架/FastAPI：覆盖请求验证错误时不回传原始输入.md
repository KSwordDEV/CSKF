# FastAPI：覆盖请求验证错误时不回传原始输入

为实际 FastAPI 应用注册入站请求验证异常处理器，返回不含原始输入的通用 422 JSON。

```python
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
app = FastAPI()

@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # 只覆盖入站请求的验证错误；不要扩大到所有程序异常或响应模型错误。
    # 不序列化 exc.body / exc.errors()，避免把凭据等输入再送回响应或日志。
    return JSONResponse(status_code=422, content={'detail': 'Invalid request'})
```

FastAPI 已有默认请求验证处理器。替换成通用响应后，客户端会失去逐字段提示；仍需要提示时，只返回经过审核的字段。示例没有业务路由，应与实际应用初始化代码合并，避免创建第二个 app。

出处：[Handling Errors / Override request validation exceptions、Use the RequestValidationError body](https://fastapi.tiangolo.com/tutorial/handling-errors/)，2026-12-20 滚动文档。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

未执行接口请求，响应内容为预期行为。

## 本地参考原文

- [FastAPI错误处理：全文](../../参考资料/引用原文/FastAPI错误处理/原文正文.md)
