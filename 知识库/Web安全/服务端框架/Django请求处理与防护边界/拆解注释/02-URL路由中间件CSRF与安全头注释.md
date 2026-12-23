# 拆解注释 02：URL 路由、通用中间件、CSRF 与安全响应头

本篇围绕 Django 标签 `6.1.4`（annotated tag 对象 `cc7cc954e46a7cd5db2af78f23444fe512325d9d`，解引用提交 `839abf0081a919cce3b73c11830df1a3482f2443`）的 URL 路由解析、通用中间件、CSRF 防护、缓存中间件与安全响应头，节选 24 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/django-6.1.4/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行，无 CR。全部内容为静态阅读，未安装、未执行、未实测 Django、浏览器、代理、缓存或任何依赖与服务，结论仅来自固定提交的源码文本与本地哈希核对。

## 一、URL 路由解析与路径规范化

### 1. 五种内置路径转换器

原文件 `django/urls/converters.py` L5-49：
````python
class IntConverter:
    regex = "[0-9]+"

    def to_python(self, value):
        return int(value)

    def to_url(self, value):
        return str(value)


class StringConverter:
    regex = "[^/]+"

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


class UUIDConverter:
    regex = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

    def to_python(self, value):
        return uuid.UUID(value)

    def to_url(self, value):
        return str(value)


class SlugConverter(StringConverter):
    regex = "[-a-zA-Z0-9_]+"


class PathConverter(StringConverter):
    regex = ".+"


DEFAULT_CONVERTERS = {
    "int": IntConverter(),
    "path": PathConverter(),
    "slug": SlugConverter(),
    "str": StringConverter(),
    "uuid": UUIDConverter(),
}
````

`IntConverter` 用 `[0-9]+` 匹配非负十进制数字并转成 `int`；`StringConverter` 用 `[^/]+` 匹配单个路径段；`UUIDConverter` 限定为小写十六进制 UUID 形式并用 `uuid.UUID()` 转换；`SlugConverter` 只接受字母、数字、连字符与下划线；`PathConverter` 用 `.+` 吃掉剩余路径。`DEFAULT_CONVERTERS` 把五个名称映射到实例，供 `_route_to_regex()` 解析 `<converter:name>` 时查找；转换器正则决定进入视图前允许出现哪些字符，`to_python()` 抛 `ValueError` 时该路由视为不匹配。

### 2. `RegexPattern.match()` 的匹配与捕获

原文件 `django/urls/resolvers.py` L192-216：
````python
class RegexPattern(CheckURLMixin):
    regex = LocaleRegexDescriptor()

    def __init__(self, regex, name=None, is_endpoint=False):
        self._regex = regex
        self._regex_dict = {}
        self._is_endpoint = is_endpoint
        self.name = name
        self.converters = {}

    def match(self, path):
        match = (
            self.regex.fullmatch(path)
            if self._is_endpoint and self.regex.pattern.endswith("$")
            else self.regex.search(path)
        )
        if match:
            # If there are any named groups, use those as kwargs, ignoring
            # non-named groups. Otherwise, pass all non-named arguments as
            # positional arguments.
            kwargs = match.groupdict()
            args = () if kwargs else match.groups()
            kwargs = {k: v for k, v in kwargs.items() if v is not None}
            return path[match.end() :], args, kwargs
        return None
````

`RegexPattern.match()` 在端点和正则表达式以 `$` 结尾时使用 `fullmatch()`，否则使用 `search()`。匹配成功后取 `match.groupdict()` 作为命名组参数；若没有命名组，则把全部位置组作为 `args`，并剔除值为 `None` 的命名捕获。最终返回剩余路径 `path[match.end():]`、位置参数与关键字参数，未匹配时返回 `None`。

### 3. `_route_to_regex()` 把 `path()` 路由编译成正则

原文件 `django/urls/resolvers.py` L250-290：
````python
def _route_to_regex(route, is_endpoint):
    """
    Convert a path pattern into a regular expression. Return the regular
    expression and a dictionary mapping the capture names to the converters.
    For example, 'foo/<int:pk>' returns '^foo\\/(?P<pk>[0-9]+)'
    and {'pk': <django.urls.converters.IntConverter>}.
    """
    parts = ["^"]
    all_converters = get_converters()
    converters = {}
    previous_end = 0
    for match_ in _PATH_PARAMETER_COMPONENT_RE.finditer(route):
        if not whitespace_set.isdisjoint(match_[0]):
            raise ImproperlyConfigured(
                f"URL route {route!r} cannot contain whitespace in angle brackets <…>."
            )
        # Default to make converter "str" if unspecified (parameter always
        # matches something).
        raw_converter, parameter = match_.groups(default="str")
        if not parameter.isidentifier():
            raise ImproperlyConfigured(
                f"URL route {route!r} uses parameter name {parameter!r} which "
                "isn't a valid Python identifier."
            )
        try:
            converter = all_converters[raw_converter]
        except KeyError as e:
            raise ImproperlyConfigured(
                f"URL route {route!r} uses invalid converter {raw_converter!r}."
            ) from e
        converters[parameter] = converter

        start, end = match_.span()
        parts.append(re.escape(route[previous_end:start]))
        previous_end = end
        parts.append(f"(?P<{parameter}>{converter.regex})")

    parts.append(re.escape(route[previous_end:]))
    if is_endpoint:
        parts.append(r"\Z")
    return "".join(parts), converters
````

`_route_to_regex()` 扫描路由里的参数占位符：尖括号内出现空白、参数名不是合法 Python 标识符、转换器名称未注册都会抛出 `ImproperlyConfigured`。静态片段用 `re.escape()` 转义，参数部分拼成 `(?P<参数>转换器正则)`，端点路由追加 `\Z` 锚点，最终同时返回正则字符串与参数到转换器实例的映射。

### 4. `RoutePattern.match()` 与转换器反序列化

原文件 `django/urls/resolvers.py` L314-346：
````python
class RoutePattern(CheckURLMixin):
    regex = LocaleRegexRouteDescriptor()

    def __init__(self, route, name=None, is_endpoint=False):
        self._route = route
        self._regex, self.converters = _route_to_regex(str(route), is_endpoint)
        self._regex_dict = {}
        self._is_endpoint = is_endpoint
        self.name = name

    def match(self, path):
        # Only use regex overhead if there are converters.
        if self.converters:
            if match := self.regex.search(path):
                # RoutePattern doesn't allow non-named groups so args are
                # ignored.
                kwargs = match.groupdict()
                for key, value in kwargs.items():
                    converter = self.converters[key]
                    try:
                        kwargs[key] = converter.to_python(value)
                    except ValueError:
                        return None
                return path[match.end() :], (), kwargs
        # If this is an endpoint, the path should be exactly the same as the
        # route.
        elif self._is_endpoint:
            if self._route == path:
                return "", (), {}
        # If this isn't an endpoint, the path should start with the route.
        elif path.startswith(route := str(self._route)):
            return path.removeprefix(route), (), {}
        return None
````

`RoutePattern.match()` 在存在转换器时用编译后的正则 `search()`，对每个命名捕获调用对应转换器的 `to_python()`，任一转换抛 `ValueError` 即返回 `None` 视为不匹配；成功时返回剩余路径与参数。没有转换器时，端点模式要求路由与路径完全相等并返回空剩余路径，非端点模式只要求路径以路由字符串开头，返回去掉前缀后的剩余路径。

### 5. `URLPattern` 的检查与 `resolve()`

原文件 `django/urls/resolvers.py` L422-485：
````python
class URLPattern:
    def __init__(self, pattern, callback, default_args=None, name=None):
        self.pattern = pattern
        self.callback = callback  # the view
        self.default_args = default_args or {}
        self.name = name

    def __repr__(self):
        return "<%s %s>" % (self.__class__.__name__, self.pattern.describe())

    def check(self):
        warnings = self._check_pattern_name()
        warnings.extend(self.pattern.check())
        warnings.extend(self._check_callback())
        return warnings

    def _check_pattern_name(self):
        """
        Check that the pattern name does not contain a colon.
        """
        if self.pattern.name is not None and ":" in self.pattern.name:
            warning = Warning(
                "Your URL pattern {} has a name including a ':'. Remove the colon, to "
                "avoid ambiguous namespace references.".format(self.pattern.describe()),
                id="urls.W003",
            )
            return [warning]
        else:
            return []

    def _check_callback(self):
        from django.views import View

        view = self.callback
        if inspect.isclass(view) and issubclass(view, View):
            return [
                Error(
                    "Your URL pattern %s has an invalid view, pass %s.as_view() "
                    "instead of %s."
                    % (
                        self.pattern.describe(),
                        view.__name__,
                        view.__name__,
                    ),
                    id="urls.E009",
                )
            ]
        return []

    def resolve(self, path):
        match = self.pattern.match(path)
        if match:
            new_path, args, captured_kwargs = match
            # Pass any default args as **kwargs.
            kwargs = {**captured_kwargs, **self.default_args}
            return ResolverMatch(
                self.callback,
                args,
                kwargs,
                self.pattern.name,
                route=str(self.pattern),
                captured_kwargs=captured_kwargs,
                extra_kwargs=self.default_args,
            )
````

`URLPattern` 保存模式、视图回调、默认参数与名称。检查方法会提示模式名中含冒号的 `urls.W003` 警告，以及直接把 `View` 类而非 `as_view()` 结果作为回调的 `urls.E009` 错误。`resolve()` 调用 `self.pattern.match(path)`，成功后把捕获参数与 `default_args` 合并为 `kwargs`，构造带回调、位置参数、路由文本、捕获参数与额外参数的 `ResolverMatch`。

### 6. `URLResolver.resolve()` 的递归匹配与尝试链

原文件 `django/urls/resolvers.py` L670-717：
````python
    def resolve(self, path):
        path = str(path)  # path may be a reverse_lazy object
        tried = []
        match = self.pattern.match(path)
        if match:
            new_path, args, kwargs = match
            for pattern in self.url_patterns:
                try:
                    sub_match = pattern.resolve(new_path)
                except Resolver404 as e:
                    self._extend_tried(tried, pattern, e.args[0].get("tried"))
                else:
                    if sub_match:
                        # Merge captured arguments in match with submatch
                        sub_match_dict = {**kwargs, **self.default_kwargs}
                        # Update the sub_match_dict with the kwargs from the
                        # sub_match.
                        sub_match_dict.update(sub_match.kwargs)
                        # If there are *any* named groups, ignore all non-named
                        # groups. Otherwise, pass all non-named arguments as
                        # positional arguments.
                        sub_match_args = sub_match.args
                        if not sub_match_dict:
                            sub_match_args = args + sub_match.args
                        current_route = (
                            ""
                            if isinstance(pattern, URLPattern)
                            else str(pattern.pattern)
                        )
                        self._extend_tried(tried, pattern, sub_match.tried)
                        return ResolverMatch(
                            sub_match.func,
                            sub_match_args,
                            sub_match_dict,
                            sub_match.url_name,
                            [self.app_name, *sub_match.app_names],
                            [self.namespace, *sub_match.namespaces],
                            self._join_route(current_route, sub_match.route),
                            tried,
                            captured_kwargs=sub_match.captured_kwargs,
                            extra_kwargs={
                                **self.default_kwargs,
                                **sub_match.extra_kwargs,
                            },
                        )
                    tried.append([pattern])
            raise Resolver404({"tried": tried, "path": new_path})
        raise Resolver404({"path": path})
````

`URLResolver.resolve()` 先用自身模式匹配路径前缀，得到剩余路径、位置参数与关键字参数，再按 `url_patterns` 的顺序逐个调用子项的 `resolve()`。子项抛 `Resolver404` 时把其 `tried` 合并进当前尝试链；命中后合并捕获参数、默认参数与子匹配参数，按是否存在命名参数决定是否拼接位置参数，并合并命名空间、应用名与路由文本。所有子项都失败时抛出携带 `tried` 与剩余路径的 `Resolver404`，自身模式不匹配时抛出只带原始路径的 `Resolver404`。

### 7. `resolve()` 的当前 URLconf 入口

原文件 `django/urls/base.py` L22-25：
````python
def resolve(path, urlconf=None):
    if urlconf is None:
        urlconf = get_urlconf()
    return get_resolver(urlconf).resolve(path)
````

`django.urls.base.resolve()` 是路由解析的公共入口：未显式传入 `urlconf` 时读取 `get_urlconf()`，再通过 `get_resolver(urlconf).resolve(path)` 交给解析器。该函数本身不捕获异常，`Resolver404` 会继续上抛给调用方或请求处理器，由异常层转换为 404 或重新抛出。

## 二、通用中间件、重定向与缓存

### 8. `CommonMiddleware.process_request()` 的 UA 拦截与 `PREPEND_WWW`

原文件 `django/middleware/common.py` L34-60：
````python
    def process_request(self, request):
        """
        Check for denied User-Agents and rewrite the URL based on
        settings.APPEND_SLASH and settings.PREPEND_WWW
        """

        # Check for denied User-Agents
        user_agent = request.META.get("HTTP_USER_AGENT")
        if user_agent is not None:
            for user_agent_regex in settings.DISALLOWED_USER_AGENTS:
                if user_agent_regex.search(user_agent):
                    raise PermissionDenied("Forbidden user agent")

        # Check for a redirect based on settings.PREPEND_WWW
        host = request.get_host()

        if settings.PREPEND_WWW and host and not host.startswith("www."):
            # Check if we also need to append a slash so we can do it all
            # with a single redirect. (This check may be somewhat expensive,
            # so we only do it if we already know we're sending a redirect,
            # or in process_response if we get a 404.)
            if self.should_redirect_with_slash(request):
                path = self.get_full_path_with_slash(request)
            else:
                path = request.get_full_path()

            return self.response_redirect_class(f"{request.scheme}://www.{host}{path}")
````

`process_request()` 先读取 `HTTP_USER_AGENT`，对 `DISALLOWED_USER_AGENTS` 中任意正则的命中抛 `PermissionDenied("Forbidden user agent")`。随后调用 `request.get_host()` 触发 `ALLOWED_HOSTS` 校验；若开启 `PREPEND_WWW` 且主机不以 `www.` 开头，则按是否需要补斜杠构造路径，再返回指向 `www.` 主机的重定向响应。

### 9. `APPEND_SLASH` 判定与斜杠补全

原文件 `django/middleware/common.py` L62-98：
````python
    def should_redirect_with_slash(self, request):
        """
        Return True if settings.APPEND_SLASH is True and appending a slash to
        the request path turns an invalid path into a valid one.
        """
        if settings.APPEND_SLASH and not request.path_info.endswith("/"):
            urlconf = getattr(request, "urlconf", None)
            if not is_valid_path(request.path_info, urlconf):
                match = is_valid_path("%s/" % request.path_info, urlconf)
                if match:
                    view = match.func
                    return getattr(view, "should_append_slash", True)
        return False

    def get_full_path_with_slash(self, request):
        """
        Return the full path of the request with a trailing slash appended.

        Raise a RuntimeError if settings.DEBUG is True and request.method is
        DELETE, POST, PUT, or PATCH.
        """
        new_path = request.get_full_path(force_append_slash=True)
        # Prevent construction of scheme relative urls.
        new_path = escape_leading_slashes(new_path)
        if settings.DEBUG and request.method in ("DELETE", "POST", "PUT", "PATCH"):
            raise RuntimeError(
                "You called this URL via %(method)s, but the URL doesn't end "
                "in a slash and you have APPEND_SLASH set. Django can't "
                "redirect to the slash URL while maintaining %(method)s data. "
                "Change your form to point to %(url)s (note the trailing "
                "slash), or set APPEND_SLASH=False in your Django settings."
                % {
                    "method": request.method,
                    "url": request.get_host() + new_path,
                }
            )
        return new_path
````

`should_redirect_with_slash()` 只在开启 `APPEND_SLASH`、路径不以 `/` 结尾、原路径无效、追加 `/` 后有效且视图未把 `should_append_slash` 设为假时返回真。`get_full_path_with_slash()` 通过 `force_append_slash=True` 取得补斜杠后的完整路径，先用 `escape_leading_slashes()` 消除 `//` 开头的协议相对跳转风险；若 `DEBUG=True` 且方法为 `DELETE`、`POST`、`PUT`、`PATCH`，则抛 `RuntimeError` 提醒补斜杠重定向会丢请求体。

### 10. 404 转永久重定向与 `Content-Length` 补齐

原文件 `django/middleware/common.py` L100-117：
````python
    def process_response(self, request, response):
        """
        When the status code of the response is 404, it may redirect to a path
        with an appended slash if should_redirect_with_slash() returns True.
        """
        # If the given URL is "Not Found", then check if we should redirect to
        # a path with a slash appended.
        if response.status_code == 404 and self.should_redirect_with_slash(request):
            response = self.response_redirect_class(
                self.get_full_path_with_slash(request)
            )

        # Add the Content-Length header to non-streaming responses if not
        # already set.
        if not response.streaming and not response.has_header("Content-Length"):
            response.headers["Content-Length"] = str(len(response.content))

        return response
````

`process_response()` 在状态码为 404 且 `should_redirect_with_slash()` 为真时，构造指向补斜杠路径的重定向响应替换原响应。随后对非流式且尚无 `Content-Length` 头的响应，把 `len(response.content)` 写入该响应头；流式响应不补长度，因为它可能在响应开始后才持续产生内容。

### 11. `escape_leading_slashes()` 防协议相对跳转

原文件 `django/utils/http.py` L339-347：
````python
def escape_leading_slashes(url):
    """
    If redirecting to an absolute path (two leading slashes), a slash must be
    escaped to prevent browsers from handling the path as schemaless and
    redirecting to another host.
    """
    if url.startswith("//"):
        url = "/%2F{}".format(url.removeprefix("//"))
    return url
````

`escape_leading_slashes()` 只处理以 `//` 开头的 URL：去掉开头两个斜杠后改写为 `/%2F` 前缀。浏览器会把以 `//` 开头的 `Location` 解释为不含 scheme 的跨主机地址，该函数把第二个斜杠编码掉，使跳转仍落在当前站点的绝对路径下；其他普通路径原样返回。

### 12. `UpdateCacheMiddleware.process_response()` 的缓存判据

原文件 `django/middleware/cache.py` L88-144：
````python
    def process_response(self, request, response):
        """Set the cache, if needed."""
        if not self._should_update_cache(request, response):
            # We don't need to update the cache, just return.
            return response

        if response.streaming or response.status_code not in (200, 304):
            return response

        # Don't cache responses that set a user-specific (and maybe security
        # sensitive) cookie while varying on Cookie.
        if response.cookies and has_vary_header(response, "Cookie"):
            return response

        # Don't cache responses when the Cache-Control header is set to
        # private, no-cache, or no-store. Qualified forms like
        # `private="Set-Cookie"` reduce to their directive name and match too.
        cache_control_parts = set(
            split_directive_names(response.get("Cache-Control", ""))
        )
        if cache_control_parts.intersection({"private", "no-cache", "no-store"}):
            return response

        # Don't cache responses when the Vary header contains '*'.
        if has_vary_header(response, "*"):
            return response

        # Page timeout takes precedence over the "max-age" and the default
        # cache timeout.
        timeout = self.page_timeout
        if timeout is None:
            # The timeout from the "max-age" section of the "Cache-Control"
            # header takes precedence over the default cache timeout.
            timeout = get_max_age(response)
            if timeout is None:
                timeout = self.cache_timeout
            elif timeout == 0:
                # max-age was set to 0, don't cache.
                return response
        patch_response_headers(response, timeout)
        # Make the response vary on Authorization if the request bears that
        # header, unless allowed by "public" per RFC 9111, Section 3.5. No
        # exceptions are made for "s-maxage" and "must-revalidate" since these
        # are not currently implemented by Django.
        if request.headers.get("Authorization") and "public" not in cache_control_parts:
            patch_vary_headers(response, ("Authorization",))
        if timeout and response.status_code == 200:
            cache_key = learn_cache_key(
                request, response, timeout, self.key_prefix, cache=self.cache
            )
            if hasattr(response, "render") and callable(response.render):
                response.add_post_render_callback(
                    lambda r: self.cache.set(cache_key, r, timeout)
                )
            else:
                self.cache.set(cache_key, response, timeout)
        return response
````

`process_response()` 先检查 `_should_update_cache()`，仅处理非流式且状态码为 200 或 304 的响应。响应带 Cookie 且 `Vary` 含 `Cookie` 时跳过；`Cache-Control` 指令名含 `private`、`no-cache` 或 `no-store` 时跳过；`Vary` 为 `*` 时跳过。超时优先级为 `page_timeout`、`max-age`、`cache_timeout`，`max-age` 为 0 不缓存；带 `Authorization` 且未声明 `public` 时追加 `Vary: Authorization`，最后对 200 响应按缓存键写入，可延迟渲染的响应则在渲染回调中写入。

### 13. `FetchFromCacheMiddleware.process_request()` 读取缓存

原文件 `django/middleware/cache.py` L165-203：
````python
    def process_request(self, request):
        """
        Check whether the page is already cached and return the cached
        version if available.
        """
        if request.method not in ("GET", "HEAD"):
            request._cache_update_cache = False
            return None  # Don't bother checking the cache.

        # try and get the cached GET response
        cache_key = get_cache_key(request, self.key_prefix, "GET", cache=self.cache)
        if cache_key is None:
            request._cache_update_cache = True
            return None  # No cache information available, need to rebuild.
        response = self.cache.get(cache_key)
        # if it wasn't found and we are looking for a HEAD, try looking just
        # for that
        if response is None and request.method == "HEAD":
            cache_key = get_cache_key(
                request, self.key_prefix, "HEAD", cache=self.cache
            )
            response = self.cache.get(cache_key)

        if response is None:
            request._cache_update_cache = True
            return None  # No cache information available, need to rebuild.

        # Derive the age estimation of the cached response.
        if (max_age_seconds := get_max_age(response)) is not None and (
            expires_timestamp := parse_http_date_safe(response["Expires"])
        ) is not None:
            now_timestamp = int(time.time())
            remaining_seconds = expires_timestamp - now_timestamp
            # Use Age: 0 if local clock got turned back.
            response["Age"] = max(0, max_age_seconds - remaining_seconds)

        # hit, return cached response
        request._cache_update_cache = False
        return response
````

`process_request()` 只处理 `GET` 与 `HEAD`，其他方法把 `_cache_update_cache` 置假并返回 `None`。它先按 GET 查缓存键，键不存在时标记需要重建；`HEAD` 未命中时再按 HEAD 查一次。命中后依据 `max-age` 与 `Expires` 计算 `Age`（时钟回拨时钳制为 0），把 `_cache_update_cache` 置假并直接返回缓存响应，使后续处理器跳过视图。

## 三、CSRF 令牌、来源检查与视图入口

### 14. CSRF 常量与令牌掩码算法

原文件 `django/middleware/csrf.py` L44-81：
````python
CSRF_SECRET_LENGTH = 32
CSRF_TOKEN_LENGTH = 2 * CSRF_SECRET_LENGTH
CSRF_ALLOWED_CHARS = string.ascii_letters + string.digits
CSRF_SESSION_KEY = "_csrftoken"


def _get_failure_view():
    """Return the view to be used for CSRF rejections."""
    return get_callable(settings.CSRF_FAILURE_VIEW)


def _get_new_csrf_string():
    return get_random_string(CSRF_SECRET_LENGTH, allowed_chars=CSRF_ALLOWED_CHARS)


def _mask_cipher_secret(secret):
    """
    Given a secret (assumed to be a string of CSRF_ALLOWED_CHARS), generate a
    token by adding a mask and applying it to the secret.
    """
    mask = _get_new_csrf_string()
    chars = CSRF_ALLOWED_CHARS
    pairs = zip((chars.index(x) for x in secret), (chars.index(x) for x in mask))
    cipher = "".join(chars[(x + y) % len(chars)] for x, y in pairs)
    return mask + cipher


def _unmask_cipher_token(token):
    """
    Given a token (assumed to be a string of CSRF_ALLOWED_CHARS, of length
    CSRF_TOKEN_LENGTH, and that its first half is a mask), use it to decrypt
    the second half to produce the original secret.
    """
    mask = token[:CSRF_SECRET_LENGTH]
    token = token[CSRF_SECRET_LENGTH:]
    chars = CSRF_ALLOWED_CHARS
    pairs = zip((chars.index(x) for x in token), (chars.index(x) for x in mask))
    return "".join(chars[x - y] for x, y in pairs)  # Note negative values are ok
````

模块定义 secret 长度 32、掩码令牌长度 64、允许字符为 ASCII 字母与数字、会话键 `_csrftoken`，并由 `_get_failure_view()` 延迟加载 `CSRF_FAILURE_VIEW`。`_mask_cipher_secret()` 生成同长度随机掩码，把 secret 与掩码逐字符映射到字符表下标后相加取模，输出“掩码 + 密文”；`_unmask_cipher_token()` 取前 32 字符为掩码、后 32 字符为密文做下标相减还原 secret。这样每次输出的表单令牌不同，而比较时还原为同一个 secret。

### 15. 令牌格式校验与常量时间比较

原文件 `django/middleware/csrf.py` L130-157：
````python
def _check_token_format(token):
    """
    Raise an InvalidTokenFormat error if the token has an invalid length or
    characters that aren't allowed. The token argument can be a CSRF cookie
    secret or non-cookie CSRF token, and either masked or unmasked.
    """
    if len(token) not in (CSRF_TOKEN_LENGTH, CSRF_SECRET_LENGTH):
        raise InvalidTokenFormat(REASON_INCORRECT_LENGTH)
    # Make sure all characters are in CSRF_ALLOWED_CHARS.
    if invalid_token_chars_re.search(token):
        raise InvalidTokenFormat(REASON_INVALID_CHARACTERS)


def _does_token_match(request_csrf_token, csrf_secret):
    """
    Return whether the given CSRF token matches the given CSRF secret, after
    unmasking the token if necessary.

    This function assumes that the request_csrf_token argument has been
    validated to have the correct length (CSRF_SECRET_LENGTH or
    CSRF_TOKEN_LENGTH characters) and allowed characters, and that if it has
    length CSRF_TOKEN_LENGTH, it is a masked secret.
    """
    # Only unmask tokens that are exactly CSRF_TOKEN_LENGTH characters long.
    if len(request_csrf_token) == CSRF_TOKEN_LENGTH:
        request_csrf_token = _unmask_cipher_token(request_csrf_token)
    assert len(request_csrf_token) == CSRF_SECRET_LENGTH
    return constant_time_compare(request_csrf_token, csrf_secret)
````

`_check_token_format()` 要求 token 长度为 32 或 64，否则抛带 `REASON_INCORRECT_LENGTH` 的 `InvalidTokenFormat`；再用禁用字符正则检查，命中则抛 `REASON_INVALID_CHARACTERS`。`_does_token_match()` 在输入长度为 64 时先解掩码，断言归一化为 32 后调用 `constant_time_compare()` 与服务器保存的 secret 比较，避免按字节短路比较泄露匹配前缀。

### 16. `_reject()` 的失败响应与日志

原文件 `django/middleware/csrf.py` L209-219：
````python
    def _reject(self, request, reason):
        response = _get_failure_view()(request, reason=reason)
        log_response(
            "Forbidden (%s): %s",
            reason,
            request.path,
            response=response,
            request=request,
            logger=logger,
        )
        return response
````

`_reject()` 调用 `_get_failure_view()(request, reason=reason)` 生成拒绝响应，随后通过 `log_response()` 把 `Forbidden (<reason>): <path>` 写到 CSRF 模块专属 logger，级别由状态码决定（403 为 warning），并返回该响应。日志只包含拒绝原因与路径，不打印请求携带的令牌值或 secret。

### 17. `_get_secret()` 与 Cookie/会话下发

原文件 `django/middleware/csrf.py` L221-269：
````python
    def _get_secret(self, request):
        """
        Return the CSRF secret originally associated with the request, or None
        if it didn't have one.

        If the CSRF_USE_SESSIONS setting is false, raises InvalidTokenFormat if
        the request's secret has invalid characters or an invalid length.
        """
        if settings.CSRF_USE_SESSIONS:
            try:
                csrf_secret = request.session.get(CSRF_SESSION_KEY)
            except AttributeError:
                raise ImproperlyConfigured(
                    "CSRF_USE_SESSIONS is enabled, but request.session is not "
                    "set. SessionMiddleware must appear before CsrfViewMiddleware "
                    "in MIDDLEWARE."
                )
        else:
            try:
                csrf_secret = request.COOKIES[settings.CSRF_COOKIE_NAME]
            except KeyError:
                csrf_secret = None
            else:
                # This can raise InvalidTokenFormat.
                _check_token_format(csrf_secret)
        if csrf_secret is None:
            return None
        # Django versions before 4.0 masked the secret before storing.
        if len(csrf_secret) == CSRF_TOKEN_LENGTH:
            csrf_secret = _unmask_cipher_token(csrf_secret)
        return csrf_secret

    def _set_csrf_cookie(self, request, response):
        if settings.CSRF_USE_SESSIONS:
            if request.session.get(CSRF_SESSION_KEY) != request.META["CSRF_COOKIE"]:
                request.session[CSRF_SESSION_KEY] = request.META["CSRF_COOKIE"]
        else:
            response.set_cookie(
                settings.CSRF_COOKIE_NAME,
                request.META["CSRF_COOKIE"],
                max_age=settings.CSRF_COOKIE_AGE,
                domain=settings.CSRF_COOKIE_DOMAIN,
                path=settings.CSRF_COOKIE_PATH,
                secure=settings.CSRF_COOKIE_SECURE,
                httponly=settings.CSRF_COOKIE_HTTPONLY,
                samesite=settings.CSRF_COOKIE_SAMESITE,
            )
            # Set the Vary header since content varies with the CSRF cookie.
            patch_vary_headers(response, ("Cookie",))
````

`_get_secret()` 在 `CSRF_USE_SESSIONS=True` 时从 `request.session[CSRF_SESSION_KEY]` 读取，缺少 session 属性则抛 `ImproperlyConfigured` 提示中间件顺序；否则从 Cookie 读取并校验格式。为空返回 `None`；为兼容旧版，长度 64 的旧 Cookie 会被解掩码。`_set_csrf_cookie()` 在会话模式比较后写入 session，在 Cookie 模式按 `CSRF_COOKIE_*` 设置 `max_age`、`domain`、`path`、`secure`、`httponly`、`samesite`，并追加 `Vary: Cookie`。

### 18. `_origin_verified()` 与 `_check_referer()`

原文件 `django/middleware/csrf.py` L271-340：
````python
    def _origin_verified(self, request):
        request_origin = request.META["HTTP_ORIGIN"]
        try:
            good_host = request.get_host()
        except DisallowedHost:
            pass
        else:
            good_origin = "%s://%s" % (
                "https" if request.is_secure() else "http",
                good_host,
            )
            if request_origin == good_origin:
                return True
        if request_origin in self.allowed_origins_exact:
            return True
        try:
            parsed_origin = urlsplit(request_origin)
        except ValueError:
            return False
        parsed_origin_scheme = parsed_origin.scheme
        parsed_origin_netloc = parsed_origin.netloc
        return any(
            is_same_domain(parsed_origin_netloc, host)
            for host in self.allowed_origin_subdomains.get(parsed_origin_scheme, ())
        )

    def _check_referer(self, request):
        referer = request.META.get("HTTP_REFERER")
        if referer is None:
            raise RejectRequest(REASON_NO_REFERER)

        try:
            referer = urlsplit(referer)
        except ValueError:
            raise RejectRequest(REASON_MALFORMED_REFERER)

        # Make sure we have a valid URL for Referer.
        if "" in (referer.scheme, referer.netloc):
            raise RejectRequest(REASON_MALFORMED_REFERER)

        # Ensure that our Referer is also secure.
        if referer.scheme != "https":
            raise RejectRequest(REASON_INSECURE_REFERER)

        if any(
            is_same_domain(referer.netloc, host)
            for host in self.csrf_trusted_origins_hosts
        ):
            return
        # Allow matching the configured cookie domain.
        good_referer = (
            settings.SESSION_COOKIE_DOMAIN
            if settings.CSRF_USE_SESSIONS
            else settings.CSRF_COOKIE_DOMAIN
        )
        if good_referer is None:
            # If no cookie domain is configured, allow matching the current
            # host:port exactly if it's permitted by ALLOWED_HOSTS.
            try:
                # request.get_host() includes the port.
                good_referer = request.get_host()
            except DisallowedHost:
                raise RejectRequest(REASON_BAD_REFERER % referer.geturl())
        else:
            server_port = request.get_port()
            if server_port not in ("443", "80"):
                good_referer = "%s:%s" % (good_referer, server_port)

        if not is_same_domain(referer.netloc, good_referer):
            raise RejectRequest(REASON_BAD_REFERER % referer.geturl())
````

`_origin_verified()` 把 `Origin` 与当前主机加请求 scheme 拼出的来源比较，命中精确允许列表则通过，否则按 scheme 使用 `is_same_domain()` 匹配信任子域。`_check_referer()` 要求 Referer 存在、可解析、含 scheme 与 netloc 且 scheme 必须为 `https`；先检查 `CSRF_TRUSTED_ORIGINS`，再与配置的 Cookie 域（按非默认端口补端口）或 `request.get_host()` 比较，不匹配或取主机失败都以对应原因抛 `RejectRequest`。

### 19. `_check_token()` 的令牌来源与匹配

原文件 `django/middleware/csrf.py` L349-399：
````python
    def _check_token(self, request):
        # Access csrf_secret via self._get_secret() as rotate_token() may have
        # been called by an authentication middleware during the
        # process_request() phase.
        try:
            csrf_secret = self._get_secret(request)
        except InvalidTokenFormat as exc:
            raise RejectRequest(f"CSRF cookie {exc.reason}.")

        if csrf_secret is None:
            # No CSRF cookie. For POST requests, we insist on a CSRF cookie,
            # and in this way we can avoid all CSRF attacks, including login
            # CSRF.
            raise RejectRequest(REASON_NO_CSRF_COOKIE)

        # Check non-cookie token for match.
        request_csrf_token = ""
        if request.method == "POST":
            try:
                request_csrf_token = request.POST.get("csrfmiddlewaretoken", "")
            except UnreadablePostError:
                # Handle a broken connection before we've completed reading the
                # POST data. process_view shouldn't raise any exceptions, so
                # we'll ignore and serve the user a 403 (assuming they're still
                # listening, which they probably aren't because of the error).
                pass

        if request_csrf_token == "":
            # Fall back to X-CSRFToken, to make things easier for AJAX, and
            # possible for PUT/DELETE.
            try:
                # This can have length CSRF_SECRET_LENGTH or CSRF_TOKEN_LENGTH,
                # depending on whether the client obtained the token from
                # the DOM or the cookie (and if the cookie, whether the cookie
                # was masked or unmasked).
                request_csrf_token = request.META[settings.CSRF_HEADER_NAME]
            except KeyError:
                raise RejectRequest(REASON_CSRF_TOKEN_MISSING)
            token_source = settings.CSRF_HEADER_NAME
        else:
            token_source = "POST"

        try:
            _check_token_format(request_csrf_token)
        except InvalidTokenFormat as exc:
            reason = self._bad_token_message(exc.reason, token_source)
            raise RejectRequest(reason)

        if not _does_token_match(request_csrf_token, csrf_secret):
            reason = self._bad_token_message("incorrect", token_source)
            raise RejectRequest(reason)
````

`_check_token()` 先再次读取 secret，缺失或格式错误立即抛 `RejectRequest`。随后在 POST 表单中取 `csrfmiddlewaretoken`，读取出错时忽略并继续；若为空则回退到 `settings.CSRF_HEADER_NAME` 指示的请求头，并记录来源用于错误消息。令牌先经 `_check_token_format()` 校验，再经 `_does_token_match()` 与 secret 比较，格式不符、缺失或不匹配分别产生可区分的拒绝原因。

### 20. `process_view()` 的放行与拒绝流程

原文件 `django/middleware/csrf.py` L414-470：
````python
    def process_view(self, request, callback, callback_args, callback_kwargs):
        if getattr(request, "csrf_processing_done", False):
            return None

        # Wait until request.META["CSRF_COOKIE"] has been manipulated before
        # bailing out, so that get_token still works
        if getattr(callback, "csrf_exempt", False):
            return None

        # Assume that anything not defined as 'safe' by RFC 9110 needs
        # protection
        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
            return self._accept(request)

        if getattr(request, "_dont_enforce_csrf_checks", False):
            # Mechanism to turn off CSRF checks for test suite. It comes after
            # the creation of CSRF cookies, so that everything else continues
            # to work exactly the same (e.g. cookies are sent, etc.), but
            # before any branches that call the _reject method.
            return self._accept(request)

        # Reject the request if the Origin header doesn't match an allowed
        # value.
        if "HTTP_ORIGIN" in request.META:
            if not self._origin_verified(request):
                return self._reject(
                    request, REASON_BAD_ORIGIN % request.META["HTTP_ORIGIN"]
                )
        elif request.is_secure():
            # If the Origin header wasn't provided, reject HTTPS requests if
            # the Referer header doesn't match an allowed value.
            #
            # Suppose user visits http://example.com/
            # An active network attacker (man-in-the-middle, MITM) sends a
            # POST form that targets https://example.com/detonate-bomb/ and
            # submits it via JavaScript.
            #
            # The attacker will need to provide a CSRF cookie and token, but
            # that's no problem for a MITM and the session-independent secret
            # we're using. So the MITM can circumvent the CSRF protection. This
            # is true for any HTTP connection, but anyone using HTTPS expects
            # better! For this reason, for https://example.com/ we need
            # additional protection that treats http://example.com/ as
            # completely untrusted. Under HTTPS, Barth et al. found that the
            # Referer header is missing for same-domain requests in only about
            # 0.2% of cases or less, so we can use strict Referer checking.
            try:
                self._check_referer(request)
            except RejectRequest as exc:
                return self._reject(request, exc.reason)

        try:
            self._check_token(request)
        except RejectRequest as exc:
            return self._reject(request, exc.reason)

        return self._accept(request)
````

`process_view()` 在 `csrf_processing_done` 已置位或视图带 `csrf_exempt` 时直接放行；安全方法 `GET`、`HEAD`、`OPTIONS`、`TRACE` 以及测试路径的 `_dont_enforce_csrf_checks` 也返回 `_accept()`。其余请求若带 `Origin` 就校验来源，否则在 HTTPS 下严格校验 Referer；通过后调用 `_check_token()`，任何 `RejectRequest` 都交给 `_reject()` 生成 403，成功则调用 `_accept()`。

## 四、安全响应头、点击劫持与 CSP

### 21. `SecurityMiddleware` 的跳转与安全头

原文件 `django/middleware/security.py` L8-66：
````python
class SecurityMiddleware(MiddlewareMixin):
    def __init__(self, get_response):
        super().__init__(get_response)
        self.sts_seconds = settings.SECURE_HSTS_SECONDS
        self.sts_include_subdomains = settings.SECURE_HSTS_INCLUDE_SUBDOMAINS
        self.sts_preload = settings.SECURE_HSTS_PRELOAD
        self.content_type_nosniff = settings.SECURE_CONTENT_TYPE_NOSNIFF
        self.redirect = settings.SECURE_SSL_REDIRECT
        self.redirect_host = settings.SECURE_SSL_HOST
        self.redirect_exempt = [re.compile(r) for r in settings.SECURE_REDIRECT_EXEMPT]
        self.referrer_policy = settings.SECURE_REFERRER_POLICY
        self.cross_origin_opener_policy = settings.SECURE_CROSS_ORIGIN_OPENER_POLICY

    def process_request(self, request):
        path = request.path.lstrip("/")
        if (
            self.redirect
            and not request.is_secure()
            and not any(pattern.search(path) for pattern in self.redirect_exempt)
        ):
            host = self.redirect_host or request.get_host()
            return HttpResponsePermanentRedirect(
                "https://%s%s" % (host, request.get_full_path())
            )

    def process_response(self, request, response):
        if (
            self.sts_seconds
            and request.is_secure()
            and "Strict-Transport-Security" not in response
        ):
            sts_header = "max-age=%s" % self.sts_seconds
            if self.sts_include_subdomains:
                sts_header += "; includeSubDomains"
            if self.sts_preload:
                sts_header += "; preload"
            response.headers["Strict-Transport-Security"] = sts_header

        if self.content_type_nosniff:
            response.headers.setdefault("X-Content-Type-Options", "nosniff")

        if self.referrer_policy:
            # Support a comma-separated string or iterable of values to allow
            # fallback.
            response.headers.setdefault(
                "Referrer-Policy",
                ",".join(
                    [v.strip() for v in self.referrer_policy.split(",")]
                    if isinstance(self.referrer_policy, str)
                    else self.referrer_policy
                ),
            )

        if self.cross_origin_opener_policy:
            response.setdefault(
                "Cross-Origin-Opener-Policy",
                self.cross_origin_opener_policy,
            )
        return response
````

构造时缓存 HSTS、nosniff、SSL 跳转、Referrer-Policy 与 COOP 等配置。`process_request()` 在开启 `SECURE_SSL_REDIRECT`、请求非安全且路径不匹配豁免正则时，重定向到 `https://` 主机。`process_response()` 仅在安全请求、`SECURE_HSTS_SECONDS` 非零且响应尚无 HSTS 头时写入 HSTS，并按选项附加 `includeSubDomains`/`preload`；nosniff、Referrer-Policy 与 COOP 都使用 `setdefault` 或等价判断，不覆盖视图已设置的值。

### 22. `XFrameOptionsMiddleware` 的响应头设置

原文件 `django/middleware/clickjacking.py` L12-48：
````python
class XFrameOptionsMiddleware(MiddlewareMixin):
    """
    Set the X-Frame-Options HTTP header in HTTP responses.

    Do not set the header if it's already set or if the response contains
    a xframe_options_exempt value set to True.

    By default, set the X-Frame-Options header to 'DENY', meaning the response
    cannot be displayed in a frame, regardless of the site attempting to do so.
    To enable the response to be loaded on a frame within the same site, set
    X_FRAME_OPTIONS in your project's Django settings to 'SAMEORIGIN'.
    """

    def process_response(self, request, response):
        # Don't set it if it's already in the response
        if response.get("X-Frame-Options") is not None:
            return response

        # Don't set it if they used @xframe_options_exempt
        if getattr(response, "xframe_options_exempt", False):
            return response

        response.headers["X-Frame-Options"] = self.get_xframe_options_value(
            request,
            response,
        )
        return response

    def get_xframe_options_value(self, request, response):
        """
        Get the value to set for the X_FRAME_OPTIONS header. Use the value from
        the X_FRAME_OPTIONS setting, or 'DENY' if not set.

        This method can be overridden if needed, allowing it to vary based on
        the request or response.
        """
        return getattr(settings, "X_FRAME_OPTIONS", "DENY").upper()
````

`process_response()` 若发现响应已有 `X-Frame-Options`，或响应带有 `xframe_options_exempt=True` 标记，就原样返回。否则调用 `get_xframe_options_value()` 取得设置值并写入响应头；默认值为 `X_FRAME_OPTIONS` 配置项，配置缺失时回退 `DENY`，最终统一转成大写。子类可覆盖取值方法以按请求或响应动态决定。

### 23. `ContentSecurityPolicyMiddleware` 的 nonce 与响应头

原文件 `django/middleware/csp.py` L10-33：
````python
class ContentSecurityPolicyMiddleware(MiddlewareMixin):
    def process_request(self, request):
        request._csp_nonce = LazyNonce()

    def process_response(self, request, response):
        nonce = get_nonce(request)

        sentinel = object()
        if (csp_config := getattr(response, "_csp_config", sentinel)) is sentinel:
            csp_config = settings.SECURE_CSP
        if (csp_ro_config := getattr(response, "_csp_ro_config", sentinel)) is sentinel:
            csp_ro_config = settings.SECURE_CSP_REPORT_ONLY

        for header, config in [
            (CSP.HEADER_ENFORCE, csp_config),
            (CSP.HEADER_REPORT_ONLY, csp_ro_config),
        ]:
            # If headers are already set on the response, don't overwrite them.
            # This allows for views to set their own CSP headers as needed.
            # An empty config means CSP headers are not added to the response.
            if config and header not in response:
                response.headers[str(header)] = build_policy(config, nonce)

        return response
````

`process_request()` 为每个请求挂上 `LazyNonce()` 延迟对象，供模板或视图按需取得 nonce。`process_response()` 先取 nonce，再读取响应上可能覆盖的 `_csp_config`/`_csp_ro_config`，否则使用 `SECURE_CSP` 与 `SECURE_CSP_REPORT_ONLY`。对强制与仅报告两个响应头，只有配置非空且响应尚未设置该头时，才调用 `build_policy(config, nonce)` 写入，避免覆盖视图自定义策略。

### 24. `generate_nonce()` 与 `build_policy()`

原文件 `django/utils/csp.py` L93-128：
````python
def generate_nonce():
    return secrets.token_urlsafe(16)


def build_policy(config, nonce=None):
    policy = []

    for directive, values in config.items():
        if values in (None, False):
            continue

        if values is True:
            rendered_value = ""
        else:
            if isinstance(values, set):
                # Sort values for consistency, preventing cache invalidation
                # between requests and ensuring reliable browser caching.
                values = sorted(values)
            elif not isinstance(values, list | tuple):
                values = [values]

            # Replace the nonce sentinel with the actual nonce values, if the
            # sentinel is found and a nonce is provided. Otherwise, remove it.
            if (has_sentinel := CSP.NONCE in values) and nonce:
                values = [f"'nonce-{nonce}'" if v == CSP.NONCE else v for v in values]
            elif has_sentinel:
                values = [v for v in values if v != CSP.NONCE]

            if not values:
                continue

            rendered_value = " ".join(values)

        policy.append(f"{directive} {rendered_value}".rstrip())

    return "; ".join(policy)
````

`generate_nonce()` 使用 `secrets.token_urlsafe(16)` 生成随机 nonce。`build_policy()` 遍历指令配置：`None` 或 `False` 跳过，`True` 渲染为只有指令名；集合先排序以保持响应稳定，其他标量包成列表。若值中含 nonce 占位符且提供了 nonce，就替换为 `'nonce-<值>'`，未提供则移除占位符；值为空时跳过该指令，最后用空格连接值、用分号连接各指令。
