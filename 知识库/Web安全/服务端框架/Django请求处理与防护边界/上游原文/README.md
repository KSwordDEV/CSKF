# 上游原文说明：Django 6.1.4
本目录保存从 `django/django` 固定版本选取的 90 个上游文件，供[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)与[拆解注释](../拆解注释/README.md)做行号核对。全部内容为静态阅读、本地字节哈希与文本统计，未安装 Django 或任何依赖，未启动或执行应用、管理命令、服务器、数据库、模板引擎、测试或网络探测，结论未执行、未实测。
## 固定版本与许可
- 上游仓库：<https://github.com/django/django>
- 标签：`6.1.4`（annotated tag，`git cat-file -t refs/tags/6.1.4` 返回 `tag`）
- 标签对象：`cc7cc954e46a7cd5db2af78f23444fe512325d9d`
- 标签者：`Jacob Walls <jacobtylerwalls@gmail.com>`
- 标签时间：时间戳 `1796211278 -0500`（`2026-12-02T11:34:38+00:00`，作者本地时区显示 `2026-12-02 06:34:38 -0500`）
- 标签消息：`Tag 6.1.4`，附 PGP 签名
- 标签签名状态：签名未验证（本地无公钥）。`git verify-tag 6.1.4` 退出码 1，GPG 输出 `Can't check signature: No public key`，使用 RSA 密钥 `53D46942E006A2A3EEDC8BC8131403F4D16D8DC7`，issuer 为 `jacobtylerwalls@gmail.com`
- 解引用提交：`839abf0081a919cce3b73c11830df1a3482f2443`
- 提交树：`0166d67dd910a6123fa097b7aea5ccf866882ecb`；父提交：`e0e7876984f1b0b63700e2743d6f2a3edf01e0c6`
- 提交作者与作者时间：`Jacob Walls <jacobtylerwalls@gmail.com>`，`1796211105 -0500`（`2026-12-02T11:31:45+00:00`）
- 提交者与提交时间：`Jacob Walls <jacobtylerwalls@gmail.com>`，`1796211105 -0500`（`2026-12-02T11:31:45+00:00`）
- 提交主题：`[6.1.x] Bumped version for 6.1.4 release.`
- 取得与归档日期：2026-12-23
- 版本声明：`django/__init__.py` L1-24 定义 `VERSION = (6, 1, 4, "final", 0)` 与 `__version__ = get_version(VERSION)`；`pyproject.toml` L1-69 声明 `name = "Django"`、动态版本、`requires-python = ">= 3.12"`、`license = "BSD-3-Clause"` 与 `license-files = ["LICENSE", "LICENSE.python", "AUTHORS"]`；`docs/releases/6.1.4.txt` L5 标注发布日期为 `December 2, 2026`
- 许可：`LICENSE`（27 行、1,552 字节）为 Django Software Foundation 的 BSD 三条款文本；`LICENSE.python`（288 行、14,256 字节）说明 Django 本身按 BSD 三条款发布，并包含 Python 标准库代码的 Python Software Foundation 许可文本；`AUTHORS`（1,167 行、45,823 字节）为贡献者名单

固定提交下仓库对象树共 7,089 个树条目，全部为 blob 文件、0 个非 blob 条目、0 个 gitlink；mode 统计为 `100644` 7,074 个、`100755` 11 个、`120000` 4 个，唯一 blob 对象 6,304 个，全部条目字节数合计 46,932,591。全树中 1,089 个文件含 CR，636 个空文件，0 个大小不小于 5 MB，2,119 个原始字节没有末尾换行（其中非空文件 1,483 个），1,377 个不是合法 UTF-8，符号链接 4 个（均位于 `docs/_theme/djangodocs-epub/static/`，指向 PNG 资源）。按“无 CR、非空、小于 5,000,000 字节、合法 UTF-8、非符号链接”筛选，合规候选为 5,070 个；按顶层目录计，全树 `django/` 3,689、`tests/` 2,578、`docs/` 748、`.github/` 25、根目录 21、`scripts/` 13、`js_tests/` 12、`extras/` 2、`.tx/` 1，合规候选对应为 `django/` 2,309、`tests/` 1,979、`docs/` 710、`.github/` 25、根目录 21、`js_tests/` 12、`scripts/` 11、`extras/` 2、`.tx/` 1。
本目录归档其中 90 个文件，共 1,378,747 字节、37,187 行，单文件最大为 `django/db/models/sql/query.py`（123,915 字节、2,897 行）；其余 6,999 个路径仅登记未复制，范围见下一节。90 个归档文件全部为合法 UTF-8、LF 换行、无 CR、非空、小于 5 MB；没有末尾换行的文件为 0 个，禁用语汇分布见后文。
## 选取与排除
选取原则是保留“请求入口与请求对象 → URL 解析 → 核心处理器与异常映射 → 响应与安全响应头 → CSRF → 会话与签名 → 模板转义 → 上传与存储 → ORM Lookup 与 SQL 编译 → 认证与密码哈希 → 系统检查与部署配置 → 官方文档与代表性测试”这条主干上可直接引用的文件，优先保留 6.1.4 安全修复能够与归档源码互证的模块。具体为：根目录、许可与项目元数据 6 个（`LICENSE`、`LICENSE.python`、`AUTHORS`、`README.rst`、`pyproject.toml`、`tox.ini`）；HTTP 请求、响应与 multipart 解析 5 个（`django/http/__init__.py`、`cookie.py`、`multipartparser.py`、`request.py`、`response.py`）；核心请求处理器、签名与校验器 7 个（`django/__init__.py`、`core/handlers/base.py`、`wsgi.py`、`asgi.py`、`exception.py`、`core/signing.py`、`core/validators.py`）；URL 路由与解析器 4 个（`django/urls/base.py`、`conf.py`、`converters.py`、`resolvers.py`）；中间件与防护响应头 6 个（`django/middleware/csrf.py`、`common.py`、`security.py`、`csp.py`、`clickjacking.py`、`cache.py`）；会话后端与中间件 7 个；模板自动转义与安全过滤器 10 个；ORM 查询构造、Lookup 与 SQL 编译 4 个；通用工具 7 个；文件上传、存储与全局配置 8 个；认证、密码哈希与登录中间件 6 个；系统检查 3 个；官方文档 9 个（`docs/topics/security.txt`、`topics/http/sessions.txt`、`file-uploads.txt`、`middleware.txt`、`urls.txt`、`topics/templates.txt`、`ref/csrf.txt`、`howto/deployment/checklist.txt`、`releases/6.1.4.txt`）；代表性测试文本 8 个（`tests/handlers/tests.py`、`csrf_tests/tests.py`、`sessions_tests/tests.py`、`signing/tests.py`、`template_tests/syntax_tests/test_autoescape.py`、`queries/test_sqlcompiler.py`、`files/tests.py`、`auth_tests/test_hashers.py`）。
未归档的 6,999 个路径按顶层分布为：`django/` 3,622 个、`tests/` 2,570 个、`docs/` 739 个、`.github/` 25 个、根目录 15 个、`scripts/` 13 个、`js_tests/` 12 个、`extras/` 2 个、`.tx/` 1 个。其中 `django/` 的二级分布为 `contrib/` 2795 个, `conf/` 383 个, `db/` 119 个, `forms/` 105 个, `core/` 96 个, `utils/` 38 个, `views/` 29 个, `template/` 20 个, `tasks/` 9 个, `test/` 8 个, `templatetags/` 5 个, `middleware/` 4 个, `apps/` 3 个, `dispatch/` 3 个, `urls/` 3 个, `(django root)/` 2 个；`tests/` 的主要二级分布为 `tests/migrations/` 249 个, `tests/template_tests/` 206 个, `tests/gis_tests/` 137 个, `tests/i18n/` 123 个, `tests/forms_tests/` 106 个, `tests/staticfiles_tests/` 82 个, `tests/auth_tests/` 68 个, `tests/db_functions/` 68 个, `tests/utils_tests/` 67 个, `tests/view_tests/` 66 个, `tests/admin_scripts/` 59 个, `tests/check_framework/` 55 个, `tests/backends/` 44 个, `tests/urlpatterns_reverse/` 38 个, `tests/generic_views/` 36 个, `tests/admin_views/` 33 个, `tests/fixtures_regress/` 33 个, `tests/fixtures/` 31 个, `tests/model_fields/` 29 个, `tests/postgres_tests/` 29 个, `tests/template_backends/` 29 个, `tests/user_commands/` 28 个, `tests/templates/` 27 个, `tests/test_runner_apps/` 19 个, `tests/apps/` 17 个, `tests/composite_pk/` 16 个, `tests/test_utils/` 15 个, `tests/contenttypes_tests/` 14 个, `tests/flatpages_tests/` 14 个, `tests/mail/` 14 个, `tests/serializers/` 14 个, `tests/urlpatterns/` 13 个, `tests/messages_tests/` 12 个, `tests/servers/` 12 个, `tests/admin_docs/` 11 个, `tests/foreign_object/` 11 个, `tests/migrations2/` 11 个, `tests/queries/` 11 个, `tests/sitemaps_tests/` 11 个, `tests/test_client_regress/` 11 个, `tests/decorators/` 10 个, `tests/deprecation/` 9 个, `tests/syndication_tests/` 9 个, `tests/validation/` 9 个, `tests/app_loading/` 8 个, `tests/async/` 8 个, `tests/context_processors/` 8 个, `tests/middleware/` 8 个, `tests/model_options/` 8 个, `tests/multiple_database/` 8 个, `tests/sphinx/` 8 个, `tests/test_client/` 8 个, `tests/test_runner/` 8 个, `tests/cache/` 7 个, `tests/dbshell/` 7 个, `tests/file_storage/` 7 个, `tests/invalid_models_tests/` 7 个, `tests/model_forms/` 7 个, `tests/proxy_model_inheritance/` 7 个, `tests/shortcuts/` 7 个, `tests/admin_changelist/` 6 个, `tests/admin_inlines/` 6 个, `tests/admin_utils/` 6 个, `tests/admin_widgets/` 6 个, `tests/file_uploads/` 6 个, `tests/files/` 6 个, `tests/handlers/` 6 个, `tests/logging_tests/` 6 个, `tests/lookup/` 6 个, `tests/migration_test_data_persistence/` 6 个, `tests/proxy_models/` 6 个, `tests/tasks/` 6 个, `tests/template_loader/` 6 个, `tests/timezones/` 6 个, `tests/bash_completion/` 5 个, `tests/fixtures_model_package/` 5 个, `tests/generic_inline_admin/` 5 个, `tests/m2m_through_regress/` 5 个, `tests/middleware_exceptions/` 5 个, `tests/migrate_signals/` 5 个, `tests/model_package/` 5 个, `tests/model_regress/` 5 个, `tests/modeladmin/` 5 个, `tests/prefetch_related/` 5 个, `tests/resolve_url/` 5 个, `tests/schema/` 5 个, `tests/sites_framework/` 5 个, `tests/admin_autodiscover/` 4 个, `tests/admin_custom_urls/` 4 个, `tests/admin_default_site/` 4 个, `tests/aggregation/` 4 个, `tests/asgi/` 4 个, `tests/builtin_server/` 4 个, `tests/conditional_processing/` 4 个, `tests/csrf_tests/` 4 个, `tests/custom_pk/` 4 个, `tests/empty/` 4 个, `tests/expressions/` 4 个, `tests/generic_relations/` 4 个, `tests/humanize_tests/` 4 个, `tests/model_formsets/` 4 个, `tests/model_inheritance/` 4 个, `tests/model_meta/` 4 个, `tests/order_with_respect_to/` 4 个, `tests/pagination/` 4 个, `tests/project_template/` 4 个, `tests/requests_tests/` 4 个, `tests/requirements/` 4 个, `tests/responses/` 4 个, `tests/wsgi/` 4 个, `tests/admin_checks/` 3 个, `tests/admin_filters/` 3 个, `tests/admin_ordering/` 3 个, `tests/admin_registration/` 3 个, `tests/aggregation_regress/` 3 个, `tests/annotations/` 3 个, `tests/basic/` 3 个, `tests/bulk_create/` 3 个, `tests/constraints/` 3 个, `tests/custom_columns/` 3 个, `tests/custom_lookups/` 3 个, `tests/custom_managers/` 3 个, `tests/custom_methods/` 3 个, `tests/custom_migration_operations/` 3 个, `tests/datatypes/` 3 个, `tests/dates/` 3 个, `tests/datetimes/` 3 个, `tests/defer/` 3 个, `tests/defer_regress/` 3 个, `tests/delete/` 3 个, `tests/delete_regress/` 3 个, `tests/distinct_on_fields/` 3 个, `tests/empty_models/` 3 个, `tests/expressions_case/` 3 个, `tests/expressions_window/` 3 个, `tests/extra_regress/` 3 个, `tests/field_defaults/` 3 个, `tests/field_subclassing/` 3 个, `tests/filtered_relation/` 3 个, `tests/force_insert_update/` 3 个, `tests/from_db_value/` 3 个, `tests/generic_relations_regress/` 3 个, `tests/get_earliest_or_latest/` 3 个, `tests/get_object_or_404/` 3 个, `tests/get_or_create/` 3 个, `tests/httpwrappers/` 3 个, `tests/indexes/` 3 个, `tests/inline_formsets/` 3 个, `tests/inspectdb/` 3 个, `tests/introspection/` 3 个, `tests/known_related_objects/` 3 个, `tests/m2m_and_m2o/` 3 个, `tests/m2m_intermediary/` 3 个, `tests/m2m_multiple/` 3 个, `tests/m2m_recursive/` 3 个, `tests/m2m_regress/` 3 个, `tests/m2m_signals/` 3 个, `tests/m2m_through/` 3 个, `tests/m2o_recursive/` 3 个, `tests/managers_regress/` 3 个, `tests/many_to_many/` 3 个, `tests/many_to_one/` 3 个, `tests/many_to_one_null/` 3 个, `tests/max_lengths/` 3 个, `tests/model_formsets_regress/` 3 个, `tests/model_indexes/` 3 个, `tests/model_inheritance_regress/` 3 个, `tests/mutually_referential/` 3 个, `tests/nested_foreign_keys/` 3 个, `tests/null_fk/` 3 个, `tests/null_fk_ordering/` 3 个, `tests/null_queries/` 3 个, `tests/one_to_one/` 3 个, `tests/or_lookups/` 3 个, `tests/ordering/` 3 个, `tests/properties/` 3 个, `tests/queryset_pickle/` 3 个, `tests/raw_query/` 3 个, `tests/redirects_tests/` 3 个, `tests/reserved_names/` 3 个, `tests/reverse_lookup/` 3 个, `tests/save_delete_hooks/` 3 个, `tests/select_for_update/` 3 个, `tests/select_related/` 3 个, `tests/select_related_onetoone/` 3 个, `tests/select_related_regress/` 3 个, `tests/sessions_tests/` 3 个, `tests/shell/` 3 个, `tests/signals/` 3 个, `tests/str/` 3 个, `tests/string_lookup/` 3 个, `tests/swappable_models/` 3 个, `tests/transaction_hooks/` 3 个, `tests/transactions/` 3 个, `tests/unmanaged_models/` 3 个, `tests/update/` 3 个, `tests/update_only_fields/` 3 个, `tests/xor_lookups/` 3 个, `tests/absolute_url_overrides/` 2 个, `tests/base/` 2 个, `tests/db_typecasts/` 2 个, `tests/db_utils/` 2 个, `tests/dispatch/` 2 个, `tests/field_deconstruction/` 2 个, `tests/model_enums/` 2 个, `tests/model_utils/` 2 个, `tests/no_models/` 2 个, `tests/settings_tests/` 2 个, `tests/signed_cookies_tests/` 2 个, `tests/sites_tests/` 2 个, `tests/test_exceptions/` 2 个, `tests/validators/` 2 个, `tests/version/` 2 个, `tests/import_error_package/` 1 个, `tests/signing/` 1 个，`tests/` 根目录 6 个；`docs/` 的主要二级分布为 `docs/releases/` 400 个, `docs/ref/` 125 个, `docs/topics/` 66 个, `docs/howto/` 39 个, `docs/_theme/` 29 个, `docs/intro/` 29 个, `docs/internals/` 25 个, `docs/faq/` 9 个, `docs/misc/` 4 个, `docs/_ext/` 2 个, `docs/man/` 1 个，`docs/` 根目录与其它位置 10 个。未归档内容包括 `django/contrib/admin`、`django/contrib/gis`、`django/forms`、`django/db/backends`、`django/db/models/sql/datastructures.py`、`constants.py`、`subqueries.py`、`django/utils/cache.py`、`django/utils/_os.py`、`django/core/exceptions.py`、`django/http/querydict.py`、`django/template/context.py`、`django/templatetags/csrf.py`、`django/views/debug.py`、`django/core/files/utils.py` 等模块；未复制整仓、未检出历史与其它分支。
未归档内容不影响本专题对请求入口、URL 路由、核心处理器、异常映射、CSRF、签名与会话、模板转义、multipart 与文件存储、ORM Lookup 与 SQL 编译主路径、认证与密码哈希、系统检查与官方文档的文本核对；但 GIS `RasterField`、admin changelist、`OGRGeometry.wkb` 等 6.1.4 发布说明涉及的实现无法从本归档逐行复核，只能按发布说明登记；数据库后端与缓存键函数未归档，因此 SQL 参数绑定与缓存键细节只能按已归档调用点描述。
## 分组体量
| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与项目元数据 | 6 | 68274 | 1722 |
| HTTP 请求、响应与 multipart 解析 | 5 | 87174 | 2486 |
| 核心请求处理器、签名与校验器 | 7 | 75579 | 2154 |
| URL 路由与解析器 | 4 | 43031 | 1214 |
| 中间件与防护响应头 | 6 | 42749 | 1062 |
| 会话后端与中间件 | 7 | 45273 | 1330 |
| 模板自动转义与安全过滤器 | 10 | 147681 | 4423 |
| ORM 查询构造、Lookup 与 SQL 编译 | 4 | 262573 | 6365 |
| 通用工具：密码学、CSP、编码、HTTP、日志与文本 | 7 | 60459 | 1864 |
| 文件上传、存储与全局配置 | 8 | 75706 | 2213 |
| 认证、密码哈希与登录中间件 | 6 | 77625 | 2186 |
| 系统检查：安全、CSRF 与会话配置 | 3 | 16208 | 525 |
| 官方文档：安全、会话、上传、模板、CSRF 与部署 | 9 | 175530 | 4501 |
| 代表性测试文本 | 8 | 200885 | 5142 |
| 合计 | 90 | 1378747 | 37187 |

十四组共 90 个文件、1,378,747 字节、37,187 行；单文件最大 `django/db/models/sql/query.py`（123,915 字节、2,897 行）。按大类归并：根目录、许可与项目元数据 6 个 / 68274 字节 / 1722 行；`django/` 框架源码 67 个 / 934058 字节 / 25822 行；官方文档 9 个 / 175530 字节 / 4501 行；代表性测试 8 个 / 200885 字节 / 5142 行。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。
## 校验文件说明
`SHA256SUMS.txt` 位于本目录，共 90 行、9670 字节，自身 SHA-256 为 `78a297752e79b431c17d3ce7f7e48b3432409065608fe3399d32213f0cd02daa`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `django-6.1.4/<path>`；首行为 `8049e980e3677ab344cf53afc0bffd168cbf42cbbdec498d466a086197890159  django-6.1.4/AUTHORS`，末行为 `98a6eb37de4bc172b41a0566fa4ae945acc3c7f92a2c3507eabae2a81752fc62  django-6.1.4/tox.ini`，按路径码点使用 Python `sorted` 排序。清单不包含本说明文件与自身，哈希按归档原始字节计算。校验时可在 `上游原文/` 目录用 `sha256sum -c SHA256SUMS.txt` 或等价的 Python `hashlib`/PowerShell `Get-FileHash` 逐行比对，应全部一致；`SHA256SUMS.txt` 自身哈希单独计算。清单只证明归档字节完整性，不证明上游语义、运行结果或安全修复效果；本专题未运行 Django 或任何测试。
## 标记词与禁用语汇说明
归档文件中有 3 个文件、共 3 行含上游自带的标记词，属于本专题自写文档的禁用语汇；按本专题约定以类别码登记，不在正文写出原词：`django/http/multipartparser.py` 第 416 行（M2）；`django/core/handlers/asgi.py` 第 166 行（M2）；`django/db/models/sql/query.py` 第 2756 行（M1）。其余 87 个归档文件为 0 行，合计 3 个文件 3 处。类别码说明：M1 为待办类标记，M2 为修正类标记，M3 为待定缩写类标记，M4 为中文补充提示类标记，M5 为 HTML 注释起始定界符，M6 为两个连续 at 符号，M7 为节选标记前缀。五篇注释的节选区间与自写文档正文均已避开这些行，归档原文保持原样，未改动任何字符。若后续手工摘录这些文件，需要继续避开对应行。
无末尾换行 0 个文件，0 个文件列入无末尾换行清单；本目录 90 个归档文件全部以 LF 结尾，无 CR、无空文件、全部合法 UTF-8、全部小于 5,000,000 字节。因此不存在为无末尾换行文件单独点名的条目，归档哈希与逐行节选均按原始字节与 `splitlines()` 行号处理。
## 取得方式与静态边界
取得方式为在本地保留 `sub_django` 只读 Git 对象库，验证标签 `6.1.4` 的类型、标签对象、标签者、标签时间、标签消息与 PGP 签名状态，确认解引用提交为 `839abf0081a919cce3b73c11830df1a3482f2443` 后，用 `git ls-tree -r -l -z` 扫描全树，并用 `git cat-file --batch` 按 `HEAD:<路径>` 读取原始 blob 字节。逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核，再用 `hashlib.sha256` 计算并写入清单；未从工作区复制文件，避免换行转换。除只读 Git 对象访问、Python 文本统计、哈希计算与本地校验外，本专题没有安装 Django 或依赖、没有调用 `pip`、没有编译或启动应用、没有运行 `manage.py`、测试、数据库、缓存、模板渲染、HTTP 服务器或网络探测，也没有访问 GitHub 页面、issue/PR、CVE 外部公告或其它外部链接。所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与其它标签做 diff。
## 完整文件清单
下面按 14 个分组列出全部 90 个归档文件的相对路径（相对 `django-6.1.4/`）、字节数与行数；行数按 `splitlines()` 口径统计。全部文件以 LF 结尾，含 CR 0 个、空文件 0 个、无末尾换行 0 个。

### 1. 根目录、许可与项目元数据（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 1552 | 27 |
| `LICENSE.python` | 14256 | 288 |
| `AUTHORS` | 45823 | 1167 |
| `README.rst` | 2017 | 52 |
| `pyproject.toml` | 2217 | 69 |
| `tox.ini` | 2409 | 119 |

### 2. HTTP 请求、响应与 multipart 解析（5 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/http/__init__.py` | 1200 | 52 |
| `django/http/cookie.py` | 679 | 23 |
| `django/http/multipartparser.py` | 28325 | 761 |
| `django/http/request.py` | 30450 | 877 |
| `django/http/response.py` | 26520 | 773 |

### 3. 核心请求处理器、签名与校验器（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/__init__.py` | 799 | 24 |
| `django/core/handlers/base.py` | 14840 | 375 |
| `django/core/handlers/wsgi.py` | 7314 | 207 |
| `django/core/handlers/asgi.py` | 13839 | 367 |
| `django/core/handlers/exception.py` | 5980 | 187 |
| `django/core/signing.py` | 10341 | 317 |
| `django/core/validators.py` | 22466 | 677 |

### 4. URL 路由与解析器（4 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/urls/base.py` | 6191 | 208 |
| `django/urls/conf.py` | 3426 | 96 |
| `django/urls/converters.py` | 1358 | 68 |
| `django/urls/resolvers.py` | 32056 | 842 |

### 5. 中间件与防护响应头（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/middleware/csrf.py` | 19521 | 484 |
| `django/middleware/common.py` | 8164 | 193 |
| `django/middleware/security.py` | 2599 | 66 |
| `django/middleware/csp.py` | 1279 | 33 |
| `django/middleware/clickjacking.py` | 1724 | 48 |
| `django/middleware/cache.py` | 9462 | 238 |

### 6. 会话后端与中间件（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/contrib/sessions/backends/base.py` | 17040 | 528 |
| `django/contrib/sessions/backends/cache.py` | 4674 | 145 |
| `django/contrib/sessions/backends/db.py` | 6907 | 198 |
| `django/contrib/sessions/backends/file.py` | 8188 | 226 |
| `django/contrib/sessions/backends/signed_cookies.py` | 3218 | 103 |
| `django/contrib/sessions/base_session.py` | 1491 | 48 |
| `django/contrib/sessions/middleware.py` | 3755 | 82 |

### 7. 模板自动转义与安全过滤器（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/template/base.py` | 44642 | 1223 |
| `django/template/defaultfilters.py` | 28417 | 997 |
| `django/template/engine.py` | 8401 | 234 |
| `django/template/backends/django.py` | 5963 | 182 |
| `django/template/backends/jinja2.py` | 4036 | 125 |
| `django/template/library.py` | 17247 | 501 |
| `django/template/loader_tags.py` | 13526 | 370 |
| `django/templatetags/static.py` | 4730 | 179 |
| `django/utils/html.py` | 18541 | 534 |
| `django/utils/safestring.py` | 2178 | 78 |

### 8. ORM 查询构造、Lookup 与 SQL 编译（4 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/db/models/lookups.py` | 28879 | 833 |
| `django/db/models/sql/compiler.py` | 97462 | 2290 |
| `django/db/models/sql/query.py` | 123915 | 2897 |
| `django/db/models/sql/where.py` | 12317 | 345 |

### 9. 通用工具：密码学、CSP、编码、HTTP、日志与文本（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/utils/crypto.py` | 3355 | 92 |
| `django/utils/csp.py` | 3971 | 128 |
| `django/utils/encoding.py` | 8792 | 262 |
| `django/utils/http.py` | 14678 | 418 |
| `django/utils/log.py` | 10260 | 323 |
| `django/utils/text.py` | 15707 | 518 |
| `django/utils/version.py` | 3696 | 123 |

### 10. 文件上传、存储与全局配置（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/core/files/base.py` | 4976 | 161 |
| `django/core/files/images.py` | 2643 | 89 |
| `django/core/files/uploadedfile.py` | 4263 | 155 |
| `django/core/files/uploadhandler.py` | 7813 | 268 |
| `django/core/files/storage/base.py` | 8297 | 206 |
| `django/core/files/storage/filesystem.py` | 8510 | 224 |
| `django/conf/__init__.py` | 15489 | 418 |
| `django/conf/global_settings.py` | 23715 | 692 |

### 11. 认证、密码哈希与登录中间件（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/contrib/auth/__init__.py` | 14695 | 408 |
| `django/contrib/auth/backends.py` | 12899 | 347 |
| `django/contrib/auth/base_user.py` | 4893 | 164 |
| `django/contrib/auth/hashers.py` | 23677 | 695 |
| `django/contrib/auth/middleware.py` | 11826 | 292 |
| `django/contrib/auth/password_validation.py` | 9635 | 280 |

### 12. 系统检查：安全、CSRF 与会话配置（3 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `django/core/checks/security/base.py` | 11550 | 362 |
| `django/core/checks/security/csrf.py` | 2089 | 65 |
| `django/core/checks/security/sessions.py` | 2569 | 98 |

### 13. 官方文档：安全、会话、上传、模板、CSRF 与部署（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `docs/topics/security.txt` | 19830 | 435 |
| `docs/topics/http/sessions.txt` | 35273 | 945 |
| `docs/topics/http/file-uploads.txt` | 13636 | 360 |
| `docs/topics/http/middleware.txt` | 19535 | 455 |
| `docs/topics/http/urls.txt` | 33353 | 911 |
| `docs/topics/templates.txt` | 25549 | 706 |
| `docs/ref/csrf.txt` | 10300 | 243 |
| `docs/howto/deployment/checklist.txt` | 10078 | 281 |
| `docs/releases/6.1.4.txt` | 7976 | 165 |

### 14. 代表性测试文本（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `tests/handlers/tests.py` | 15982 | 387 |
| `tests/csrf_tests/tests.py` | 58764 | 1493 |
| `tests/sessions_tests/tests.py` | 54332 | 1414 |
| `tests/signing/tests.py` | 9402 | 251 |
| `tests/template_tests/syntax_tests/test_autoescape.py` | 6535 | 174 |
| `tests/queries/test_sqlcompiler.py` | 2261 | 58 |
| `tests/files/tests.py` | 19882 | 535 |
| `tests/auth_tests/test_hashers.py` | 33727 | 830 |

## 复验方法
1. 核对归档字节：读取 `上游原文/SHA256SUMS.txt`（90 行、9670 字节，自身 SHA-256 `78a297752e79b431c17d3ce7f7e48b3432409065608fe3399d32213f0cd02daa`），按每行路径相对 `上游原文/` 解析并用 SHA-256 复算 90 个归档文件，应全部一致，0 个不匹配；同时确认清单首行与末行分别为上文所列内容，且不包含 `上游原文/README.md` 与清单自身。
2. 核对归档文件数与属性：`上游原文/django-6.1.4/` 下应恰好有 90 个文件，全部为合法 UTF-8、无 CR、非空、小于 5,000,000 字节、非符号链接、以 LF 结尾；无末尾换行文件为 0 个；单文件最大为 `django/db/models/sql/query.py`（123,915 字节、2,897 行）。
3. 核对分组与清单：上表 14 组合计应为 90 个文件、1,378,747 字节、37,187 行；逐组文件数、字节与行数应与表一致；将表中路径集合与 `上游原文/django-6.1.4/` 实际文件集合比较应完全相同。
4. 核对禁用语汇：归档中应只有 `django/http/multipartparser.py` L416、`django/core/handlers/asgi.py` L166、`django/db/models/sql/query.py` L2756 三处含禁用语汇；五篇注释节选区间与自写文档不得出现这些字面量，也不得在自写文档中写出禁用语汇原词；若后续摘录需继续避开对应行。
5. 核对版本与许可：`django/__init__.py` L1-24 的 `VERSION` 应为 `(6, 1, 4, "final", 0)`；`pyproject.toml` 声明 `requires-python = ">= 3.12"`、`license = "BSD-3-Clause"` 与 `license-files = ["LICENSE", "LICENSE.python", "AUTHORS"]`；`LICENSE` 为 27 行 / 1,552 字节的 BSD 三条款文本，`LICENSE.python` 为 288 行 / 14,256 字节的许可文本；`docs/releases/6.1.4.txt` L5 为 `December 2, 2026`。
6. 核对范围边界：本目录仅保存上述 90 个归档文件、`SHA256SUMS.txt` 与本说明文件，不含 Django 可执行环境、依赖、测试运行器或检测规则；所有核对均为人读文本、哈希与本地脚本校验，未安装 Django、未启动或执行任何应用、测试或网络探测，未执行、未实测。

<!-- kb-navigation:start -->

- [django-6.1.4/](django-6.1.4/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
