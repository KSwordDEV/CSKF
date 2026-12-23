# 拆解注释 04：模板自动转义、上传存储与 ORM 查询编译

本篇围绕 Django 标签 `6.1.4`（annotated tag 对象 `cc7cc954e46a7cd5db2af78f23444fe512325d9d`，解引用提交 `839abf0081a919cce3b73c11830df1a3482f2443`）的模板自动转义、安全字符串与 HTML 过滤器、multipart 解析、上传存储以及 ORM Lookup 与 SQL 编译，节选 25 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/django-6.1.4/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行，无 CR。全部内容为静态阅读，未安装、未执行、未实测 Django、数据库、模板引擎、存储或任何依赖与服务，结论仅来自固定提交的源码文本与本地哈希核对。

## 一、模板自动转义与安全过滤器

### 1. `Engine` 构造与默认自动转义

原文件 `django/template/engine.py` L20-63：
````python
    def __init__(
        self,
        dirs=None,
        app_dirs=False,
        context_processors=None,
        debug=False,
        loaders=None,
        string_if_invalid="",
        file_charset="utf-8",
        libraries=None,
        builtins=None,
        autoescape=True,
    ):
        if dirs is None:
            dirs = []
        if context_processors is None:
            context_processors = []
        if loaders is None:
            loaders = ["django.template.loaders.filesystem.Loader"]
            if app_dirs:
                loaders += ["django.template.loaders.app_directories.Loader"]
            loaders = [("django.template.loaders.cached.Loader", loaders)]
        else:
            if app_dirs:
                raise ImproperlyConfigured(
                    "app_dirs must not be set when loaders is defined."
                )
        if libraries is None:
            libraries = {}
        if builtins is None:
            builtins = []

        self.dirs = dirs
        self.app_dirs = app_dirs
        self.autoescape = autoescape
        self.context_processors = context_processors
        self.debug = debug
        self.loaders = loaders
        self.string_if_invalid = string_if_invalid
        self.file_charset = file_charset
        self.libraries = libraries
        self.template_libraries = self.get_template_libraries(libraries)
        self.builtins = self.default_builtins + builtins
        self.template_builtins = self.get_template_builtins(self.builtins)
````

`Engine.__init__()` 的 `autoescape` 参数默认值为 `True`，并直接保存到 `self.autoescape`，构成模板输出默认转义的开关。未提供 `loaders` 时默认使用文件系统加载器，必要时追加应用目录加载器，并统一包在缓存加载器中；同时显式定义 `loaders` 与 `app_dirs=True` 会抛 `ImproperlyConfigured`。构造函数还登记目录、上下文处理器、库与内置标签，为后续模板编译提供统一配置。

### 2. Django 模板后端的默认选项

原文件 `django/template/backends/django.py` L19-28：
````python
    def __init__(self, params):
        params = params.copy()
        options = params.pop("OPTIONS").copy()
        options.setdefault("autoescape", True)
        options.setdefault("debug", settings.DEBUG)
        options.setdefault("file_charset", "utf-8")
        libraries = options.get("libraries", {})
        options["libraries"] = self.get_templatetag_libraries(libraries)
        super().__init__(params)
        self.engine = Engine(self.dirs, self.app_dirs, **options)
````

`TemplateEngine.__init__()`（Django 后端）复制参数与 `OPTIONS`，用 `setdefault` 为 `autoescape`、`debug` 与 `file_charset` 填入默认值：自动转义默认开启，调试状态取 `settings.DEBUG`，文件字符集为 UTF-8。它还合并模板标签库配置，最后基类保存目录参数并实例化真正的 `Engine`，因此未显式关闭时不会失去自动转义。

### 3. `NodeList.render()` 的 `SafeString` 包装

原文件 `django/template/base.py` L1101-1107：
````python
class NodeList(list):
    # Set to True the first time a non-TextNode is inserted by
    # extend_nodelist().
    contains_nontext = False

    def render(self, context):
        return SafeString("".join([node.render_annotated(context) for node in self]))
````

`NodeList.render()` 依次调用每个节点的 `render_annotated(context)`，把输出拼接后整体包装为 `SafeString`。这意味着节点列表自身不再对拼接结果做二次转义，变量节点和过滤器必须在各自渲染阶段完成转义；`SafeString` 只表示“已按 HTML 规则处理”，并不证明输出内容本身安全。

### 4. `render_value_in_context()` 与变量节点转义

原文件 `django/template/base.py` L1139-1172：
````python
def render_value_in_context(value, context):
    """
    Convert any value to a string to become part of a rendered template. This
    means escaping, if required, and conversion to a string. If value is a
    string, it's expected to already be translated.
    """
    value = template_localtime(value, use_tz=context.use_tz)
    value = localize(value, use_l10n=context.use_l10n)
    if context.autoescape:
        if not issubclass(type(value), str):
            value = str(value)
        return conditional_escape(value)
    else:
        return str(value)


class VariableNode(Node):
    child_nodelists = ()

    def __init__(self, filter_expression):
        self.filter_expression = filter_expression

    def __repr__(self):
        return "<Variable Node: %s>" % self.filter_expression

    def render(self, context):
        try:
            output = self.filter_expression.resolve(context)
        except UnicodeDecodeError:
            # Unicode conversion can fail sometimes for reasons out of our
            # control (e.g. exception rendering). In that case, we fail
            # quietly.
            return ""
        return render_value_in_context(output, context)
````

`render_value_in_context()` 先对值做时区与本地化转换；若 `context.autoescape` 为真，则先把非字符串值转成字符串，再交给 `conditional_escape()`；关闭自动转义时直接返回 `str(value)`。`VariableNode.render()` 解析过滤器表达式，遇到 `UnicodeDecodeError` 时静默返回空串，否则调用 `render_value_in_context()`，因此变量是否转义取决于当前上下文是否启用自动转义以及值是否已带安全标记。

### 5. `truncatechars_html` 过滤器

原文件 `django/template/defaultfilters.py` L316-327：
````python
@register.filter(is_safe=True)
@stringfilter
def truncatechars_html(value, arg):
    """
    Truncate HTML after `arg` number of chars.
    Preserve newlines in the HTML.
    """
    try:
        length = int(arg)
    except ValueError:  # invalid literal for int()
        return value  # Fail silently.
    return Truncator(value).chars(length, html=True)
````

`truncatechars_html` 注册为安全过滤器并施加 `stringfilter`，先把参数转为整数，转换失败时原样返回输入值，随后调用 `Truncator(value).chars(length, html=True)`。模板中的 HTML 截断因此进入 `TruncateCharsHTMLParser`，其边界处理与 6.1.4 发布说明中的 CVE-2026-115868 修复对应。

### 6. 转义、换行、安全标记与去标签过滤器

原文件 `django/template/defaultfilters.py` L457-532：
````python
@register.filter("escape", is_safe=True)
@stringfilter
def escape_filter(value):
    """Mark the value as a string that should be auto-escaped."""
    return conditional_escape(value)


@register.filter(is_safe=True)
def escapeseq(value):
    """
    An "escape" filter for sequences. Mark each element in the sequence,
    individually, as a string that should be auto-escaped. Return a list with
    the results.
    """
    return [conditional_escape(obj) for obj in value]


@register.filter(is_safe=True)
@stringfilter
def force_escape(value):
    """
    Escape a string's HTML. Return a new string containing the escaped
    characters (as opposed to "escape", which marks the content for later
    possible escaping).
    """
    return escape(value)


@register.filter("linebreaks", is_safe=True, needs_autoescape=True)
@stringfilter
def linebreaks_filter(value, autoescape=True):
    """
    Replace line breaks in plain text with appropriate HTML; a single
    newline becomes an HTML line break (``<br>``) and a new line
    followed by a blank line becomes a paragraph break (``</p>``).
    """
    autoescape = autoescape and not isinstance(value, SafeData)
    return mark_safe(linebreaks(value, autoescape))


@register.filter(is_safe=True, needs_autoescape=True)
@stringfilter
def linebreaksbr(value, autoescape=True):
    """
    Convert all newlines in a piece of plain text to HTML line breaks
    (``<br>``).
    """
    autoescape = autoescape and not isinstance(value, SafeData)
    value = normalize_newlines(value)
    if autoescape:
        value = escape(value)
    return mark_safe(value.replace("\n", "<br>"))


@register.filter(is_safe=True)
@stringfilter
def safe(value):
    """Mark the value as a string that should not be auto-escaped."""
    return mark_safe(value)


@register.filter(is_safe=True)
def safeseq(value):
    """
    A "safe" filter for sequences. Mark each element in the sequence,
    individually, as safe, after converting them to strings. Return a list
    with the results.
    """
    return [mark_safe(obj) for obj in value]


@register.filter(is_safe=True)
@stringfilter
def striptags(value):
    """Strip all [X]HTML tags."""
    return strip_tags(value)
````

`escape_filter` 调用 `conditional_escape()`，`escapeseq` 对序列逐项调用同一函数，`force_escape` 无条件调用 `escape()`。`linebreaks_filter` 与 `linebreaksbr` 在自动转义开启且值不是 `SafeData` 时先转义再生成 HTML，返回 `mark_safe()` 结果。`safe` 与 `safeseq` 分别把单个值或序列元素标记为安全，`striptags` 调用 `strip_tags()`。这些过滤器决定了自动转义链路上的显式豁免点。

## 二、安全字符串、HTML 转义与文本截断

### 7. `escape()` 的无条件转义

原文件 `django/utils/html.py` L52-62：
````python
@keep_lazy(SafeString)
def escape(text):
    """
    Return the given text with ampersands, quotes and angle brackets encoded
    for use in HTML.

    Always escape input, even if it's already escaped and marked as such.
    This may result in double-escaping. If this is a concern, use
    conditional_escape() instead.
    """
    return SafeString(html.escape(str(text)))
````

`escape()` 用 `html.escape(str(text))` 处理输入并包装成 `SafeString`，函数带 `keep_lazy(SafeString)` 装饰。文档字符串强调它总是转义输入，即使对象已被标记为安全；因此可能产生双重转义。若希望保留已转义对象，应使用 `conditional_escape()`，两者在模板与过滤器链路中承担不同职责。

### 8. `escapejs()` 与 `json_script()` 的脚本上下文转义

原文件 `django/utils/html.py` L65-117：
````python
_js_escapes = {
    ord("\\"): "\\u005C",
    ord("'"): "\\u0027",
    ord('"'): "\\u0022",
    ord(">"): "\\u003E",
    ord("<"): "\\u003C",
    ord("&"): "\\u0026",
    ord("="): "\\u003D",
    ord("-"): "\\u002D",
    ord(";"): "\\u003B",
    ord("`"): "\\u0060",
    ord("\u2028"): "\\u2028",
    ord("\u2029"): "\\u2029",
}

# Escape every ASCII character with a value less than 32 (C0), 127(C0),
# or 128-159(C1).
_js_escapes.update(
    (ord("%c" % z), "\\u%04X" % z) for z in chain(range(32), range(0x7F, 0xA0))
)


@keep_lazy(SafeString)
def escapejs(value):
    """Hex encode characters for use in JavaScript strings."""
    return mark_safe(str(value).translate(_js_escapes))


_json_script_escapes = {
    ord(">"): "\\u003E",
    ord("<"): "\\u003C",
    ord("&"): "\\u0026",
}


def json_script(value, element_id=None, encoder=None):
    """
    Escape all the HTML/XML special characters with their unicode escapes, so
    value is safe to be output anywhere except for inside a tag attribute. Wrap
    the escaped JSON in a script tag.
    """
    from django.core.serializers.json import DjangoJSONEncoder

    json_str = json.dumps(value, cls=encoder or DjangoJSONEncoder).translate(
        _json_script_escapes
    )
    if element_id:
        template = '<script id="{}" type="application/json">{}</script>'
        args = (element_id, mark_safe(json_str))
    else:
        template = '<script type="application/json">{}</script>'
        args = (mark_safe(json_str),)
    return format_html(template, *args)
````

`escapejs()` 通过翻译表把反斜杠、引号、尖括号、与号、等号、连字符、分号、反引号以及 C0/C1 控制字符替换为 `\uXXXX` 形式，并把结果标记为安全。`json_script()` 用 JSON 序列化值，再把 `>`、`<`、`&` 转成 Unicode 转义，包进 `type="application/json"` 的 `<script>` 标签；`element_id` 经 `format_html()` 转义，JSON 内容标记为安全。文档指出这种输出不适用于标签属性内部。

### 9. `conditional_escape()` 与 `format_html()`

原文件 `django/utils/html.py` L120-145：
````python
def conditional_escape(text):
    """
    Similar to escape(), except that it doesn't operate on pre-escaped strings.

    This function relies on the __html__ convention used both by Django's
    SafeData class and by third-party libraries like markupsafe.
    """
    if isinstance(text, Promise):
        text = str(text)
    if hasattr(text, "__html__"):
        return text.__html__()
    else:
        return escape(text)


def format_html(format_string, *args, **kwargs):
    """
    Similar to str.format, but pass all arguments through conditional_escape(),
    and call mark_safe() on the result. This function should be used instead
    of str.format or % interpolation to build up small HTML fragments.
    """
    if not (args or kwargs):
        raise TypeError("args or kwargs must be provided.")
    args_safe = map(conditional_escape, args)
    kwargs_safe = {k: conditional_escape(v) for (k, v) in kwargs.items()}
    return mark_safe(format_string.format(*args_safe, **kwargs_safe))
````

`conditional_escape()` 先把 `Promise` 转成字符串，若对象提供 `__html__` 方法就调用其返回，否则调用 `escape()`；因此 `SafeString`、`SafeData` 与第三方带 `__html__` 的对象会被视为已转义。`format_html()` 要求至少提供一个位置或关键字参数，把所有参数经 `conditional_escape()` 后代入格式串，再把拼接结果标记为 `mark_safe()`。

### 10. `SafeData`、`SafeString` 与 `mark_safe()`

原文件 `django/utils/safestring.py` L13-78：
````python
class SafeData:
    __slots__ = ()

    def __html__(self):
        """
        Return the html representation of a string for interoperability.

        This allows other template engines to understand Django's SafeData.
        """
        return self


class SafeString(str, SafeData):
    """
    A str subclass that has been specifically marked as "safe" for HTML output
    purposes.
    """

    __slots__ = ()

    def __add__(self, rhs):
        """
        Concatenating a safe string with another safe bytestring or
        safe string is safe. Otherwise, the result is no longer safe.
        """
        if isinstance(rhs, str):
            t = super().__add__(rhs)
            if isinstance(rhs, SafeData):
                t = SafeString(t)
            return t

        # Give the rhs object a chance to handle the addition, for example if
        # the rhs object's class implements `__radd__`. More details:
        # https://docs.python.org/3/reference/datamodel.html#object.__radd__
        return NotImplemented

    def __str__(self):
        return self


SafeText = SafeString  # For backwards compatibility since Django 2.0.


def _safety_decorator(safety_marker, func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        return safety_marker(func(*args, **kwargs))

    return wrapper


@keep_lazy(SafeString)
def mark_safe(s):
    """
    Explicitly mark a string as safe for (HTML) output purposes. The returned
    object can be used everywhere a string is appropriate.

    If used on a method as a decorator, mark the returned data as safe.

    Can be called multiple times on a single string.
    """
    if hasattr(s, "__html__"):
        return s
    if callable(s):
        return _safety_decorator(mark_safe, s)
    return SafeString(s)
````

`SafeData.__html__()` 返回自身，为其他模板引擎提供统一协议；`SafeString` 继承 `str` 与 `SafeData`，其 `__add__` 只有在右操作数也是 `SafeData` 时才保持安全标记，与普通字符串相加会退回普通 `str`，`__str__` 返回自身。`mark_safe()` 对已实现 `__html__` 的对象原样返回，对可调用对象返回装饰后的新函数，否则构造 `SafeString`；它是显式关闭后续转义责任的入口。

### 11. `TruncateHTMLParser` 的标签栈与截断收尾

原文件 `django/utils/text.py` L99-155：
````python
class TruncateHTMLParser(HTMLParser):
    class TruncationCompleted(Exception):
        pass

    def __init__(self, *, length, replacement, convert_charrefs=True):
        super().__init__(convert_charrefs=convert_charrefs)
        self.tags = deque()
        self.output = []
        self.remaining = length
        self.replacement = replacement

    @cached_property
    def void_elements(self):
        from django.utils.html import VOID_ELEMENTS

        return VOID_ELEMENTS

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void_elements:
            self.handle_endtag(tag)

    def handle_starttag(self, tag, attrs):
        self.output.append(self.get_starttag_text())
        if tag not in self.void_elements:
            self.tags.appendleft(tag)

    def handle_endtag(self, tag):
        if tag not in self.void_elements:
            self.output.append(f"</{tag}>")
            # Remove from the stack only if the tag matches the most recently
            # opened tag (LIFO). This avoids O(n) linear scans for unmatched
            # end tags if `deque.remove()` would be called.
            if self.tags and self.tags[0] == tag:
                self.tags.popleft()

    def handle_data(self, data):
        data, output = self.process(data)
        data_len = len(data)
        if self.remaining < data_len:
            self.remaining = 0
            self.output.append(add_truncation_text(output, self.replacement))
            raise self.TruncationCompleted
        self.remaining -= data_len
        self.output.append(output)

    def feed(self, data):
        try:
            super().feed(data)
        except self.TruncationCompleted:
            self.output.extend([f"</{tag}>" for tag in self.tags])
            self.tags.clear()
            self.reset()
        else:
            # No data was handled.
            self.reset()

````

`TruncateHTMLParser` 用 `deque` 保存尚未闭合的非空元素标签，用 `remaining` 记录还可输出的数据字符数。开始标签按原始文本写入输出并入栈；结束标签写出闭合标签，只有栈顶同名时才弹出。`handle_data()` 调用子类 `process()`，当剩余字符数小于数据长度时补截断文本并抛内部 `TruncationCompleted`；否则扣减剩余字符并追加输出。`feed()` 捕获该异常后按标签栈补齐闭合标签、清空栈并重置解析器，保证截断结果仍是结构闭合的 HTML。

### 12. `TruncateCharsHTMLParser` 的等长边界分支

原文件 `django/utils/text.py` L157-175：
````python
class TruncateCharsHTMLParser(TruncateHTMLParser):
    def __init__(self, *, length, replacement, convert_charrefs=True):
        self.length = length
        self.processed_chars = 0
        super().__init__(
            length=calculate_truncate_chars_length(length, replacement),
            replacement=replacement,
            convert_charrefs=convert_charrefs,
        )

    def process(self, data):
        self.processed_chars += len(data)
        if (self.processed_chars == self.length) and (
            sum(len(p) for p in self.output) + len(data) == len(self.rawdata)
        ):
            self.output.append(escape(data))
            raise self.TruncationCompleted
        output = escape("".join(data[: self.remaining]))
        return data, output
````

`TruncateCharsHTMLParser` 记录请求长度与已处理字符数，初始化时用 `calculate_truncate_chars_length()` 把替换文本占用的字符从剩余额度中扣除。`process()` 在累计处理字符数恰好等于请求长度，且此前输出长度加当前数据长度等于完整原始输入长度时，把整个 `data` 转义后追加并立即抛 `TruncationCompleted`，不再追加省略号；其他情况则对最多 `remaining` 个字符转义后返回。该分支正是 6.1.4 发布说明中 `truncatechars_html` 修复相关的源码边界。

## 三、multipart 解析与文件上传存储

### 13. `MultiPartParser` 的 Content-Type、boundary 与长度检查

原文件 `django/http/multipartparser.py` L56-115：
````python
    boundary_re = _lazy_re_compile(r"[ -~]{0,200}[!-~]")

    def __init__(self, META, input_data, upload_handlers, encoding=None):
        """
        Initialize the MultiPartParser object.

        :META:
            The standard ``META`` dictionary in Django request objects.
        :input_data:
            The raw post data, as a file-like object.
        :upload_handlers:
            A list of UploadHandler instances that perform operations on the
            uploaded data.
        :encoding:
            The encoding with which to treat the incoming data.
        """
        # Content-Type should contain multipart and the boundary information.
        content_type = META.get("CONTENT_TYPE", "")
        if not content_type.startswith("multipart/"):
            raise MultiPartParserError("Invalid Content-Type: %s" % content_type)

        try:
            content_type.encode("ascii")
        except UnicodeEncodeError:
            raise MultiPartParserError(
                "Invalid non-ASCII Content-Type in multipart: %s"
                % force_str(content_type)
            )

        # Parse the header to get the boundary to split the parts.
        _, opts = parse_header_parameters(content_type)
        boundary = opts.get("boundary")
        if not boundary or not self.boundary_re.fullmatch(boundary):
            raise MultiPartParserError(
                "Invalid boundary in multipart: %s" % force_str(boundary)
            )

        # Content-Length should contain the length of the body we are about
        # to receive.
        try:
            content_length = int(META.get("CONTENT_LENGTH", 0))
        except (ValueError, TypeError):
            content_length = 0

        if content_length < 0:
            # This means we shouldn't continue...raise an error.
            raise MultiPartParserError("Invalid content length: %r" % content_length)

        self._boundary = boundary.encode("ascii")
        self._input_data = input_data

        # For compatibility with low-level network APIs (with 32-bit integers),
        # the chunk size should be < 2^31, but still divisible by 4.
        possible_sizes = [x.chunk_size for x in upload_handlers if x.chunk_size]
        self._chunk_size = min([2**31 - 4, *possible_sizes])

        self._meta = META
        self._encoding = encoding or settings.DEFAULT_CHARSET
        self._content_length = content_length
        self._upload_handlers = upload_handlers
````

解析器先用 `boundary_re` 限定 boundary 为可见 ASCII 字符且长度受限；构造时要求 `CONTENT_TYPE` 以 `multipart/` 开头、可编码为 ASCII，再经 `parse_header_parameters()` 取出 `boundary` 并用正则全匹配，缺失或非法都抛 `MultiPartParserError`。`CONTENT_LENGTH` 转换失败按 0 处理，负值直接拒绝；分块大小取各上传处理器 `chunk_size` 与 `2**31 - 4` 中的最小值，并保存默认字符集与上传处理器列表。

### 14. multipart 循环中的字段、文件与体积上限

原文件 `django/http/multipartparser.py` L188-266：
````python
            for item_type, meta_data, field_stream in Parser(stream, self._boundary):
                if old_field_name:
                    # We run this at the beginning of the next loop
                    # since we cannot be sure a file is complete until
                    # we hit the next boundary/part of the multipart content.
                    self.handle_file_complete(old_field_name, counters)
                    old_field_name = None
                    uploaded_file = True

                if (
                    item_type in FIELD_TYPES
                    and settings.DATA_UPLOAD_MAX_NUMBER_FIELDS is not None
                ):
                    # Avoid storing more than DATA_UPLOAD_MAX_NUMBER_FIELDS.
                    num_post_keys += 1
                    # 2 accounts for empty raw fields before and after the
                    # last boundary.
                    if settings.DATA_UPLOAD_MAX_NUMBER_FIELDS + 2 < num_post_keys:
                        raise TooManyFieldsSent(
                            "The number of GET/POST parameters exceeded "
                            "settings.DATA_UPLOAD_MAX_NUMBER_FIELDS."
                        )

                try:
                    disposition = meta_data["content-disposition"][1]
                    field_name = disposition["name"].strip()
                except (KeyError, IndexError, AttributeError):
                    continue

                transfer_encoding = meta_data.get("content-transfer-encoding")
                if transfer_encoding is not None:
                    transfer_encoding = transfer_encoding[0].strip()
                field_name = force_str(field_name, encoding, errors="replace")

                if item_type == FIELD:
                    # Avoid reading more than DATA_UPLOAD_MAX_MEMORY_SIZE.
                    if settings.DATA_UPLOAD_MAX_MEMORY_SIZE is not None:
                        read_size = (
                            settings.DATA_UPLOAD_MAX_MEMORY_SIZE - num_bytes_read
                        )

                    # This is a post field, we can just set it in the post
                    if transfer_encoding == "base64":
                        raw_data = field_stream.read(size=read_size)
                        num_bytes_read += len(raw_data)
                        try:
                            data = base64.b64decode(raw_data, validate=True)
                        except binascii.Error:
                            data = raw_data
                    else:
                        data = field_stream.read(size=read_size)
                        num_bytes_read += len(data)

                    # Add two here to make the check consistent with the
                    # x-www-form-urlencoded check that includes '&='.
                    num_bytes_read += len(field_name) + 2
                    if (
                        settings.DATA_UPLOAD_MAX_MEMORY_SIZE is not None
                        and num_bytes_read > settings.DATA_UPLOAD_MAX_MEMORY_SIZE
                    ):
                        raise RequestDataTooBig(
                            "Request body exceeded "
                            "settings.DATA_UPLOAD_MAX_MEMORY_SIZE."
                        )

                    self._post.appendlist(
                        field_name, force_str(data, encoding, errors="replace")
                    )
                elif item_type == FILE:
                    # Avoid storing more than DATA_UPLOAD_MAX_NUMBER_FILES.
                    num_files += 1
                    if (
                        settings.DATA_UPLOAD_MAX_NUMBER_FILES is not None
                        and num_files > settings.DATA_UPLOAD_MAX_NUMBER_FILES
                    ):
                        raise TooManyFilesSent(
                            "The number of files exceeded "
                            "settings.DATA_UPLOAD_MAX_NUMBER_FILES."
                        )
````

主循环遍历 `Parser(stream, boundary)` 产出的每个分段，遇到新分段时先结束上一个文件；字段类型受 `DATA_UPLOAD_MAX_NUMBER_FIELDS` 限制，超过阈值（额外留出首尾空字段的两项）抛 `TooManyFieldsSent`。字段名来自 `content-disposition`，字段读取按 `DATA_UPLOAD_MAX_MEMORY_SIZE` 减去已读字节计算剩余额度，`base64` 传输编码用严格模式解码，失败则保留原始字节；计入字段名与分隔符后超限抛 `RequestDataTooBig`。文件分段受 `DATA_UPLOAD_MAX_NUMBER_FILES` 限制，超限抛 `TooManyFilesSent`。

### 15. `sanitize_file_name()` 的清洗与其边界

原文件 `django/http/multipartparser.py` L389-410：
````python
    def sanitize_file_name(self, file_name):
        """
        Sanitize the filename of an upload.

        Remove all possible path separators, even though that might remove more
        than actually required by the target system. Filenames that could
        potentially cause problems (current/parent dir) are also discarded.

        It should be noted that this function could still return a "filepath"
        like "C:some_file.txt" which is handled later on by the storage layer.
        So while this function does sanitize filenames to some extent, the
        resulting filename should still be considered as untrusted user input.
        """
        file_name = html.unescape(file_name)
        file_name = file_name.rsplit("/")[-1]
        file_name = file_name.rsplit("\\")[-1]
        # Remove non-printable characters.
        file_name = "".join([char for char in file_name if char.isprintable()])

        if file_name in {"", ".", ".."}:
            return None
        return file_name
````

`sanitize_file_name()` 先做 HTML 反转义，然后按 `/` 与 `\` 分别取最后一段，去掉所有不可打印字符，最后把空串、`.` 与 `..` 视为无效返回 `None`。函数注释明确说明清洗结果仍可能包含类似 `C:some_file.txt` 的路径片段，必须继续视为不可信输入并由存储层处理；这说明文件名清洗本身不是最终安全边界。

### 16. `MemoryFileUploadHandler` 的实际长度判定

原文件 `django/core/files/uploadhandler.py` L199-223：
````python
    def handle_raw_input(
        self, input_data, META, content_length, boundary, encoding=None
    ):
        """
        Use the content_length to signal whether or not this handler should be
        used.
        """
        # If the post is too large, we cannot use the Memory handler.
        # Content-Length can be absent or understated (for example
        # `Transfer-Encoding: chunked` on ASGI), so for seekable streams (such
        # as SpooledTemporaryFile on ASGI), check the actual size.

        stream = getattr(input_data, "_stream", input_data)
        try:
            content_length = stream.seek(0, os.SEEK_END)
        except (UnsupportedOperation, AttributeError):
            # Cannot seek; fall back to the Content-Length parameter.
            # On WSGI the stream enforces this value so it is trustworthy.
            pass
        else:
            stream.seek(0)
        self.activated = (
            content_length is not None
            and content_length <= settings.FILE_UPLOAD_MAX_MEMORY_SIZE
        )
````

`handle_raw_input()` 先尝试从输入流取得底层对象并 `seek(0, SEEK_END)` 获得实际字节数，再复位到开头；若流不支持 seek 或没有该属性，才退回使用传入的 `Content-Length`，注释指出 WSGI 流会强制执行该长度。随后仅当长度非空且不超过 `FILE_UPLOAD_MAX_MEMORY_SIZE` 时把处理器标记为激活，否则交由后续处理器接收。

### 17. `UploadedFile._set_name()` 的文件名归一

原文件 `django/core/files/uploadedfile.py` L54-69：
````python
    def _set_name(self, name):
        # Sanitize the file name so that it can't be dangerous.
        if name is not None:
            # Just use the basename of the file -- anything else is dangerous.
            name = os.path.basename(name)

            # File names longer than 255 characters can cause problems on older
            # OSes.
            if len(name) > 255:
                name, ext = os.path.splitext(name)
                ext = ext[:255]
                name = name[: 255 - len(ext)] + ext

            name = validate_file_name(name)

        self._name = name
````

`_set_name()` 对非空文件名取 `os.path.basename()`，只保留最后一段以去掉目录部分；超过 255 个字符时保留扩展名，把扩展名截到最多 255 字符并按剩余额度截断主文件名，再用 `validate_file_name()` 做最终校验后赋给 `_name`。上传文件对象的 `name` 因此不是原始客户端字符串的直接透传。

### 18. `Storage.save()` 的三次名称校验

原文件 `django/core/files/storage/base.py` L24-52：
````python
    def save(self, name, content, max_length=None):
        """
        Save new content to the file specified by name. The content should be
        a proper File object or any Python file-like object, ready to be read
        from the beginning.
        """
        # Get the proper name for the file, as it will actually be saved.
        if name is None:
            name = content.name

        if not hasattr(content, "chunks"):
            content = File(content, name)

        # Ensure that the name is valid, before and after having the storage
        # system potentially modifying the name. This duplicates the check made
        # inside `get_available_name` but it's necessary for those cases where
        # `get_available_name` is overridden and validation is lost.
        validate_file_name(name, allow_relative_path=True)

        # Potentially find a different name depending on storage constraints.
        name = self.get_available_name(name, max_length=max_length)
        # Validate the (potentially) new name.
        validate_file_name(name, allow_relative_path=True)

        # The save operation should return the actual name of the file saved.
        name = self._save(name, content)
        # Ensure that the name returned from the storage system is still valid.
        validate_file_name(name, allow_relative_path=True)
        return name
````

`Storage.save()` 在名称为空时取 `content.name`，必要时把内容包装为 `File`。它特意在三个位置调用 `validate_file_name(name, allow_relative_path=True)`：`get_available_name()` 之前、之后以及 `_save()` 返回之后。注释说明中间和末尾的重复检查是为了防止子类重写 `get_available_name()` 或 `_save()` 时绕过校验，最终返回实际写入的名称。

### 19. `FileSystemStorage._save()` 的独占创建与写入

原文件 `django/core/files/storage/filesystem.py` L90-144：
````python
        while True:
            try:
                # This file has a file path that we can move.
                if hasattr(content, "temporary_file_path"):
                    file_move_safe(
                        content.temporary_file_path(),
                        full_path,
                        allow_overwrite=self._allow_overwrite,
                    )

                # This is a normal uploadedfile that we can stream.
                else:
                    # The combination of O_CREAT and O_EXCL makes os.open()
                    # raises an OSError if the file already exists before it's
                    # opened.
                    open_flags = (
                        os.O_WRONLY
                        | os.O_CREAT
                        | os.O_EXCL
                        | getattr(os, "O_BINARY", 0)
                    )
                    if self._allow_overwrite:
                        open_flags = open_flags & ~os.O_EXCL | os.O_TRUNC
                    fd = os.open(full_path, open_flags, 0o666)
                    _file = None
                    try:
                        locks.lock(fd, locks.LOCK_EX)
                        for chunk in content.chunks():
                            if _file is None:
                                mode = "wb" if isinstance(chunk, bytes) else "wt"
                                _file = os.fdopen(fd, mode)
                            _file.write(chunk)
                    finally:
                        locks.unlock(fd)
                        if _file is not None:
                            _file.close()
                        else:
                            os.close(fd)
            except FileExistsError:
                # A new name is needed if the file exists.
                name = self.get_available_name(name)
                full_path = self.path(name)
            else:
                # OK, the file save worked. Break out of the loop.
                break

        if self.file_permissions_mode is not None:
            os.chmod(full_path, self.file_permissions_mode)

        # Ensure the saved path is always relative to the storage root.
        name = os.path.relpath(full_path, self.location)
        # Ensure the moved file has the same gid as the storage root.
        self._ensure_location_group_id(full_path)
        # Store filenames with forward slashes, even on Windows.
        return str(name).replace("\\", "/")
````

保存循环中，若内容带 `temporary_file_path` 就调用 `file_move_safe()` 并按 `_allow_overwrite` 决定可否覆盖；普通上传流则组合 `O_WRONLY|O_CREAT|O_EXCL|O_BINARY` 标志调用 `os.open()`，开启覆盖时改为去掉 `O_EXCL` 加 `O_TRUNC`。写入过程持文件锁、逐块按字节或文本模式写出并在 `finally` 中解锁关闭；遇到 `FileExistsError` 就重新生成可用名称并重试。成功后按需 `chmod`、计算相对存储根目录的路径、同步为目录组，并把反斜杠统一改为 `/`。

## 四、ORM Lookup、列别名与 SQL 编译

### 20. `Lookup.batch_process_rhs()` 的参数编译

原文件 `django/db/models/lookups.py` L61-76：
````python
    def batch_process_rhs(self, compiler, connection, rhs=None):
        if rhs is None:
            rhs = self.rhs
        if self.bilateral_transforms:
            sqls, sqls_params = [], []
            for p in rhs:
                value = Value(p, output_field=self.lhs.output_field)
                value = self.apply_bilateral_transforms(value)
                value = value.resolve_expression(compiler.query)
                sql, sql_params = compiler.compile(value)
                sqls.append(sql)
                sqls_params.extend(sql_params)
        else:
            _, params = self.get_db_prep_lookup(rhs, connection)
            sqls, sqls_params = ["%s"] * len(params), params
        return sqls, sqls_params
````

`batch_process_rhs()` 在未传入 rhs 时使用 `self.rhs`。若存在 `bilateral_transforms`，逐个值构造 `Value`，应用双向转换、解析表达式并交给编译器生成 SQL 片段与参数；否则调用 `get_db_prep_lookup()` 预处理右值，并为每个参数生成一个 `%s` 占位符。该分支决定 `__in` 等 Lookup 最终如何同时产生占位符与绑定参数。

### 21. `In.as_sql()` 与参数列表拆分

原文件 `django/db/models/lookups.py` L551-581：
````python
    def as_sql(self, compiler, connection):
        max_in_list_size = connection.ops.max_in_list_size()
        if (
            self.rhs_is_direct_value()
            and max_in_list_size
            and len(self.rhs) > max_in_list_size
        ):
            return self.split_parameter_list_as_sql(compiler, connection)
        return super().as_sql(compiler, connection)

    def split_parameter_list_as_sql(self, compiler, connection):
        # This is a special case for databases which limit the number of
        # elements which can appear in an 'IN' clause.
        max_in_list_size = connection.ops.max_in_list_size()
        lhs, lhs_params = self.process_lhs(compiler, connection)
        rhs, rhs_params = self.batch_process_rhs(compiler, connection)
        in_clause_elements = ["("]
        params = []
        for offset in range(0, len(rhs_params), max_in_list_size):
            if offset > 0:
                in_clause_elements.append(" OR ")
            in_clause_elements.append("%s IN (" % lhs)
            params.extend(lhs_params)
            sqls = rhs[offset : offset + max_in_list_size]
            sqls_params = rhs_params[offset : offset + max_in_list_size]
            param_group = ", ".join(sqls)
            in_clause_elements.append(param_group)
            in_clause_elements.append(")")
            params.extend(sqls_params)
        in_clause_elements.append(")")
        return "".join(in_clause_elements), params
````

`In.as_sql()` 读取数据库后端的 `max_in_list_size()`；当右值是直接值、后端限制存在且列表长度超限时，调用 `split_parameter_list_as_sql()`。拆分实现先取得左侧 SQL 与右侧占位符、参数列表，再按最大长度切片，把多组 `IN (...)` 用 `OR` 组合并保留左右两侧的全部绑定参数，最终包上一层括号。所有值仍作为参数传递，不把右值拼入 SQL 文本。

### 22. `FORBIDDEN_ALIAS_PATTERN` 的当前与计划规则

原文件 `django/db/models/sql/query.py` L53-64：
````python
# RemovedInDjango2028Warning: When the deprecation ends, replace with:
# Quotation marks ('"`[]), whitespace characters, control characters,
# semicolons, percent signs, hashes, or inline SQL comments are
# forbidden in column aliases.
# FORBIDDEN_ALIAS_PATTERN = _lazy_re_compile(
#   r"['`\"\]\[;\s\x00-\x1F\x7F-\x9F]|%|#|--|/\*|\*/"
# )
# Quotation marks ('"`[]), whitespace characters, control characters,
# semicolons, hashes, or inline SQL comments are forbidden in column aliases.
FORBIDDEN_ALIAS_PATTERN = _lazy_re_compile(
    r"['`\"\]\[;\s\x00-\x1F\x7F-\x9F]|#|--|/\*|\*/"
)
````

当前 `FORBIDDEN_ALIAS_PATTERN` 禁止列别名中出现引号与方括号、空白、C0/C1 控制字符、分号、`#`、`--`、`/*` 与 `*/`；上方注释展示 2028 年弃用完成后将加入 `%` 的模式。也就是说本版本的常量本身尚未包含百分号，6.1.4 发布说明与 `check_alias()` 另行对含 `%` 的别名发出弃用警告。阅读时要把当前执行的正则与注释中的未来规则区分开。

### 23. `RawQuery` 的执行与参数适配

原文件 `django/db/models/sql/query.py` L155-225：
````python
class RawQuery:
    """A single raw SQL query."""

    def __init__(self, sql, using, params=()):
        self.params = params
        self.sql = sql
        self.using = using
        self.cursor = None

        # Mirror some properties of a normal query so that
        # the compiler can be used to process results.
        self.low_mark, self.high_mark = 0, None  # Used for offset/limit
        self.extra_select = {}
        self.annotation_select = {}

    def chain(self, using):
        return self.clone(using)

    def clone(self, using):
        return RawQuery(self.sql, using, params=self.params)

    def get_columns(self):
        if self.cursor is None:
            self._execute_query()
        converter = connections[self.using].introspection.identifier_converter
        return [converter(column_meta[0]) for column_meta in self.cursor.description]

    def __iter__(self):
        # Always execute a new query for a new iterator.
        # This could be optimized with a cache at the expense of RAM.
        self._execute_query()
        if not connections[self.using].features.can_use_chunked_reads:
            # If the database can't use chunked reads we need to make sure we
            # evaluate the entire query up front.
            result = list(self.cursor)
        else:
            result = self.cursor
        return iter(result)

    def __repr__(self):
        return "<%s: %s>" % (self.__class__.__name__, self)

    @property
    def params_type(self):
        if self.params is None:
            return None
        return dict if isinstance(self.params, Mapping) else tuple

    def __str__(self):
        if self.params_type is None:
            return self.sql
        return self.sql % self.params_type(self.params)

    def _execute_query(self):
        connection = connections[self.using]

        # Adapt parameters to the database, as much as possible considering
        # that the target type isn't known. See #17755.
        params_type = self.params_type
        adapter = connection.ops.adapt_unknown_value
        if params_type is tuple:
            params = tuple(adapter(val) for val in self.params)
        elif params_type is dict:
            params = {key: adapter(val) for key, val in self.params.items()}
        elif params_type is None:
            params = None
        else:
            raise RuntimeError("Unexpected params type: %s" % params_type)

        self.cursor = connection.cursor()
        self.cursor.execute(self.sql, params)
````

`RawQuery` 保存 SQL、数据库别名与参数，克隆时复制 SQL 与参数，`__iter__()` 每次执行新查询并按后端是否支持分块读取决定是否立即转成列表。`params_type` 按元组、字典或空值分类，`_execute_query()` 用后端的 `adapt_unknown_value()` 适配参数后创建游标，并调用 `self.cursor.execute(self.sql, params)` 绑定执行。`__str__()` 里的百分号插值只用于对象字符串表示，实际执行走参数绑定接口。

### 24. `WhereNode.as_sql()` 的布尔组合与空集传播

原文件 `django/db/models/sql/where.py` L116-188：
````python
    def as_sql(self, compiler, connection):
        """
        Return the SQL version of the where clause and the value to be
        substituted in. Return '', [] if this node matches everything,
        None, [] if this node is empty, and raise EmptyResultSet if this
        node can't match anything.
        """
        result = []
        result_params = []
        if self.connector == AND:
            full_needed, empty_needed = len(self.children), 1
        else:
            full_needed, empty_needed = 1, len(self.children)

        if self.connector == XOR and not connection.features.supports_logical_xor:
            # Convert if the database doesn't support XOR:
            #   a XOR b XOR c XOR ...
            # to:
            #   (a OR b OR c OR ...) AND MOD(a + b + c + ..., 2) == 1
            # The result of an n-ary XOR is true when an odd number of operands
            # are true.
            lhs = self.__class__(self.children, OR)
            rhs_sum = reduce(
                operator.add,
                (Case(When(c, then=1), default=0) for c in self.children),
            )
            if len(self.children) > 2:
                rhs_sum = Mod(rhs_sum, 2)
            rhs = Exact(1, rhs_sum)
            return self.__class__([lhs, rhs], AND, self.negated).as_sql(
                compiler, connection
            )

        for child in self.children:
            try:
                sql, params = compiler.compile(child)
            except EmptyResultSet:
                empty_needed -= 1
            except FullResultSet:
                full_needed -= 1
            else:
                if sql:
                    result.append(sql)
                    result_params.extend(params)
                else:
                    full_needed -= 1
            # Check if this node matches nothing or everything.
            # First check the amount of full nodes and empty nodes
            # to make this node empty/full.
            # Now, check if this node is full/empty using the
            # counts.
            if empty_needed == 0:
                if self.negated:
                    raise FullResultSet
                else:
                    raise EmptyResultSet
            if full_needed == 0:
                if self.negated:
                    raise EmptyResultSet
                else:
                    raise FullResultSet
        conn = " %s " % self.connector
        sql_string = conn.join(result)
        if not sql_string:
            raise FullResultSet
        if self.negated:
            # Some backends (Oracle at least) need parentheses around the inner
            # SQL in the negated case, even if the inner SQL contains just a
            # single expression.
            sql_string = "NOT (%s)" % sql_string
        elif len(result) > 1 or self.resolved:
            sql_string = "(%s)" % sql_string
        return sql_string, result_params
````

`WhereNode.as_sql()` 按连接符计算满足全部或任意节点的计数阈值；若数据库不支持逻辑异或，会把 XOR 改写为 `OR` 组合与求和取模的 `AND` 条件。遍历子节点并调用 `compiler.compile()` 时，捕获 `EmptyResultSet` 与 `FullResultSet` 调整对应计数，达到阈值就根据是否取反提前抛出完整或空结果异常。最后用连接符拼接子句，对取反结果包 `NOT (...)`，多个子句或已解析时包括号，返回 SQL 文本与按顺序累积的参数。

### 25. `SQLCompiler.execute_sql()` 的占位符执行

原文件 `django/db/models/sql/compiler.py` L1618-1690：
````python
    def execute_sql(
        self, result_type=MULTI, chunked_fetch=False, chunk_size=GET_ITERATOR_CHUNK_SIZE
    ):
        """
        Run the query against the database and return the result(s). The
        return value depends on the value of result_type.

        When result_type is:
        - MULTI: Retrieves all rows using fetchmany(). Wraps in an iterator for
           chunked reads when supported.
        - SINGLE: Retrieves a single row using fetchone().
        - ROW_COUNT: Retrieves the number of rows in the result.
        - CURSOR: Runs the query, and returns the cursor object. It is the
           caller's responsibility to close the cursor.
        """
        result_type = result_type or NO_RESULTS
        try:
            sql, params = self.as_sql()
            if not sql:
                raise EmptyResultSet
        except EmptyResultSet:
            if result_type == MULTI:
                return iter([])
            else:
                return
        if chunked_fetch:
            cursor = self.connection.chunked_cursor()
        else:
            cursor = self.connection.cursor()
        try:
            cursor.execute(sql, params)
        except Exception as e:
            # Might fail for server-side cursors (e.g. connection closed)
            try:
                cursor.close()
            except DatabaseError:
                raise e from None
            raise

        if result_type == ROW_COUNT:
            try:
                return cursor.rowcount
            finally:
                cursor.close()
        if result_type == CURSOR:
            # Give the caller the cursor to process and close.
            return cursor
        if result_type == SINGLE:
            try:
                val = cursor.fetchone()
                if val:
                    return val[0 : self.col_count]
                return val
            finally:
                # done with the cursor
                cursor.close()
        if result_type == NO_RESULTS:
            cursor.close()
            return

        result = cursor_iter(
            cursor,
            self.connection.features.empty_fetchmany_value,
            self.col_count if self.has_extra_select else None,
            chunk_size,
        )
        if not chunked_fetch or not self.connection.features.can_use_chunked_reads:
            # If we are using non-chunked reads, we return the same data
            # structure as normally, but ensure it is all read into memory
            # before going any further. Use chunked_fetch if requested,
            # unless the database doesn't support it.
            return list(result)
        return result
````

`execute_sql()` 先调用 `self.as_sql()` 取得 SQL 字符串与参数；若结果为空或抛 `EmptyResultSet`，按结果类型返回空迭代或空值。它按需选择分块游标或普通游标，并执行 `cursor.execute(sql, params)` 绑定参数；执行异常时若关闭游标又抛 `DatabaseError`，则用 `raise e from None` 保留原始异常并隐藏关闭失败。之后按 `ROW_COUNT`、`CURSOR`、`SINGLE`、`NO_RESULTS` 或 `MULTI` 分别返回行数、游标、单行、空值或迭代器，非分块读取时把结果完整转成列表。
