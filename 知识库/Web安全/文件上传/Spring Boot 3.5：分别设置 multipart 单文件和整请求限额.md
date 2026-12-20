# Spring Boot 3.5：分别设置 multipart 单文件和整请求限额

在 Spring Boot 3.5 自动配置的 Servlet multipart 应用中，将下面的配置放入 `application.properties`。它分别约束 `multipart/form-data` 的单文件和整请求大小，入口代理的限制还需另外核对。

```properties
# application.properties；适用于自动配置的 Servlet multipart 解析。
# 默认 max-file-size=1MB；本例业务允许每个文件最多 2MB。
spring.servlet.multipart.max-file-size=2MB
# 默认 max-request-size=10MB；本例设置整份 multipart 请求最多 3MB。
# 表单字段及 multipart 边界也占请求大小，不能只相加文件字节数。
spring.servlet.multipart.max-request-size=3MB
# 默认 0：超过阈值即采用磁盘存储；它不负责拒绝过大文件。
spring.servlet.multipart.file-size-threshold=0
```

Spring 的 DataSize 使用二进制容量单位，此处 1MB 为 1,048,576 字节。网关或容器可能在解析前按更小限制拒绝请求；最终响应状态还受异常映射影响，未必是 413。此设置不覆盖 JSON 请求体或 WebFlux。

出处：[Spring Boot 3.5 MultipartProperties Javadoc](https://docs.spring.io/spring-boot/3.5/api/java/org/springframework/boot/autoconfigure/web/servlet/MultipartProperties.html)，类说明列出默认单文件 1MB、请求 10MB、落盘阈值 0。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期 multipart 解析采用单文件 2MB、整请求 3MB 的上限，并按默认阈值使用临时磁盘。未执行上传或容器测试。

## 本地参考原文

- [SpringBoot35上传配置接口：全文](../../参考资料/引用原文/SpringBoot35上传配置接口/原文.html)
