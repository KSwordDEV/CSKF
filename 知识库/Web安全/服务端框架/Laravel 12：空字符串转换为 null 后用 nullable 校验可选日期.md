# Laravel 12：空字符串转换为 null 后用 nullable 校验可选日期

在 Laravel 12 控制器中注入 Request，并保留默认全局 `TrimStrings` 与 `ConvertEmptyStringsToNull` 中间件。空白日期会先归一为 null，再由 `nullable` 允许通过；非空日期继续接受 `date` 校验。

```php
// 放入控制器方法；$request 为 Illuminate\Http\Request。
$validated = $request->validate([
    // required 拒绝缺失或空值；string 和 max 分别约束类型及字符串长度。
    'title' => ['required', 'string', 'max:120'],
    // 默认 TrimStrings + ConvertEmptyStringsToNull 会把空白输入归一为 null。
    // nullable 允许 null，非 null 值继续按 date 规则校验。
    'publish_at' => ['nullable', 'date'],
]);
// 后续业务只消费经过声明规则筛选的字段；本卡不把整个请求用于批量赋值。
```

nullable 处理值为 null；字段是否必须出现由 required、present 等规则另定。普通表单验证失败通常重定向并闪存错误，期望 JSON 的请求会收到 422 JSON，客户端应显式协商响应格式。

出处：[Laravel 12 Validation / A Note on Optional Fields、XHR Requests](https://laravel.com/php/docs/12.x/validation)。原 docs/12.x 地址本次重定向至该官方路径。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

成功时只得到已验证字段，无效非空日期预期验证失败，失败响应由框架异常处理流程和内容协商决定。未运行 PHP。

## 本地参考原文

- [Laravel12输入验证：全文](../../参考资料/引用原文/Laravel12输入验证/可读原文.md)
