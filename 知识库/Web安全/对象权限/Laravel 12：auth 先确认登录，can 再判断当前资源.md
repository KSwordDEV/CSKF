# Laravel 12：auth 先确认登录，can 再判断当前资源

Laravel 12 的 web 路由需要分别声明登录要求和资源权限。下面使用默认 guard、Report 模型绑定和 `ReportPolicy::view`，让请求先通过认证，再判断当前记录能否读取。

```php
use Illuminate\Support\Facades\Route;
// routes/web.php；控制器 show 接收路由模型绑定的 Report $report。
Route::get('/reports/{report}', [ReportController::class, 'show'])
    // auth 使用默认 guard 确认登录；它不会判断该用户是否拥有 report。
    ->middleware('auth')
    // can 中间件调用已注册或已被发现的 ReportPolicy::view。
    // 参数 report 必须与路由占位名相同，传入已绑定的模型。
    ->can('view', 'report');
```

将 ReportController 替换为实际完整类名或补 use；必须先实现并注册/发现 ReportPolicy，业务规则由策略判断。Laravel 提供 auth 别名，路由仍需显式附加认证要求。未登录的浏览器请求默认跳转 login 命名路由；JSON 请求的认证失败由异常处理和内容协商决定。

出处：[Laravel 12 Authentication / Protecting Routes、Redirecting Unauthenticated Users](https://laravel.com/php/docs/12.x/authentication)、[Laravel 12 Authorization / Via Middleware](https://laravel.com/php/docs/12.x/authorization#via-middleware)。编写时已读取认证页面和授权原始 Markdown；原记录提到的授权文件校验值未随本页保存。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期请求先通过登录校验，再进入记录级策略；策略拒绝时通常返回 403，模型未找到时可能先返回 404。未执行路由。

## 本地参考原文

- [Laravel12身份认证：全文](../../参考资料/引用原文/Laravel12身份认证/可读原文.md)
- [Laravel请求授权：全文](../../参考资料/引用原文/Laravel请求授权/原文.md)
