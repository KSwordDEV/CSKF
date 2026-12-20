# Django 5.2：普通模板变量保留自动转义

在 Django 5.2 的 DjangoTemplates 引擎中，将普通字符串 `display_name` 放入 HTML 文本节点，并保留默认自动转义。

```django
{# display_name 来自用户输入；该位置是 HTML 文本节点。 #}
{# Django 模板默认开启 autoescape；此处不要添加把输入标为可信 HTML 的 safe。 #}
<p>{{ display_name }}</p>
```

输入含 `<b>` 时，渲染结果中的该标记会以转义文本展示。`safe` 和 `{% autoescape off %}` 会改变这一行为；检查继承模板和 include 的作用域。该片段仅覆盖 HTML 文本节点，不能直接充当 JavaScript、CSS 或 URL 值的上下文编码。

出处：[Django 5.2 模板语言 / Automatic HTML escaping](https://docs.djangoproject.com/en/5.2/ref/templates/language/#automatic-html-escaping)。注释示例依据官方行为编写。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

已标为 SafeString 的值不适用上述普通字符串的处理前提。未执行模板或浏览器测试，展示效果为预期行为。

## 本地参考原文

- [Django52模板自动转义：全文](../../参考资料/引用原文/Django52模板自动转义/原文.html)
