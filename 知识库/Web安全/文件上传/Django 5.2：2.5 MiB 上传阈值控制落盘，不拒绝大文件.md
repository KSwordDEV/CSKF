# Django 5.2：2.5 MiB 上传阈值控制落盘，不拒绝大文件

Django 5.2 使用默认内存与临时文件上传处理器时，以下两个 `settings.py` 配置虽然数值相同，控制的阶段不同。它们没有设置入口请求总量限额。

```python
# settings.py；两个默认值都是 2621440 字节，即 2.5 MiB，作用不同。
# 文件超过此阈值由默认上传处理器转存临时文件；它没有定义最大可上传文件。
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
# 访问 request.body 或 request.POST 时检查；计算不计文件上传数据。
# 这项设置不能用作整个 multipart 请求的 2.5 MiB 总额限制。
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
```

要限制进入应用的总请求大小，在实际反向代理或服务器层设置并核对限额；业务文件限额另行检查。读取已接收的文件后再判断大小，会晚于网络接收和临时文件写入。自定义 upload handler 会改变默认处理流程。

出处：[FILE_UPLOAD_MAX_MEMORY_SIZE](https://docs.djangoproject.com/en/5.2/ref/settings/#file-upload-max-memory-size)、[DATA_UPLOAD_MAX_MEMORY_SIZE](https://docs.djangoproject.com/en/5.2/ref/settings/#data-upload-max-memory-size)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

超过阈值的上传可能写入临时目录，不能据此预期超过 2.5 MiB 的文件会被拒绝。未执行上传。

## 本地参考原文

- [Django设置参考：全文](../../参考资料/引用原文/Django设置参考/原文.txt)
