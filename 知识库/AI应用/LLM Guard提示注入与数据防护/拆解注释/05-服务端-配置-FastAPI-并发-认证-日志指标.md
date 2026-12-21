# 05：服务端注释（配置、FastAPI 端点、认证、并发、模型改写、指标与日志面）

固定上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，许可 MIT（根目录 `LICENSE`），取得日期 2026-12-21。本文行号均相对归档目录 `上游原文/LLM-Guard-v0.3.16/` 下的固定提交原文；代码块由该目录对应文件按行号逐行抽取，未改动任何字符。只做静态注释，未安装、编译或运行 LLM Guard、FastAPI 服务与任何依赖。上游总览见[上游原文/README.md](../上游原文/README.md)，主题位置见[机制与源码拆解.md](../机制与源码拆解.md)第 13、14 章，检测观测见[检测映射.md](../检测映射.md)，索引见[拆解注释/README.md](README.md)。

## 1. `config/scanners.yml` 全局配置段：环境变量默认值与默认鉴权空令牌

原文件 `llm_guard_api/config/scanners.yml` L1-24：

```yaml
app:
  name: ${APP_NAME:LLM Guard API}
  log_level: ${LOG_LEVEL:INFO}
  log_json: ${LOG_JSON:true}
  scan_fail_fast: ${SCAN_FAIL_FAST:false}
  scan_prompt_timeout: ${SCAN_PROMPT_TIMEOUT:30}
  scan_output_timeout: ${SCAN_OUTPUT_TIMEOUT:30}
  lazy_load: ${LAZY_LOAD:true}

rate_limit:
  enabled: ${RATE_LIMIT_ENABLED:false}
  limit: ${RATE_LIMIT_LIMIT:100/minute}

auth:
 type: http_bearer
 token: ${AUTH_TOKEN:}

tracing:
  exporter: ${TRACING_EXPORTER:console}
  endpoint: ${TRACING_OTEL_ENDPOINT:}  # Example: "<traces-endpoint>/v1/traces"

metrics:
  exporter: ${METRICS_TYPE:prometheus}
  endpoint: ${METRICS_ENDPOINT:}  # Example: "<metrics-endpoint>/v1/metrics"
```

注释：

- 所有 `${VAR:default}` 标量都由 `app/config.py` 的 YAML 隐式 `!envvar` 解析器替换（见第 4 节）：未设置环境变量时使用冒号后的默认值（默认值内不能再含冒号）。
- `app` 段：`name` 默认 `"LLM Guard API"`；`log_level` 默认 `INFO`；`log_json` 默认 `true`；`scan_fail_fast` 默认 `false`；`scan_prompt_timeout` 默认 `30`；`scan_output_timeout` 默认 `30`；`lazy_load` 默认 `true`。这些默认值会覆盖 `AppConfig` 的 Pydantic 默认（如 `log_json=False`、`lazy_load=False`、`scan_prompt_timeout=10`）。
- `rate_limit`：`enabled` 默认 `false`、`limit` 默认 `"100/minute"`；未启用时 SlowAPI 中间件不挂载，限流不生效（见第 8 节）。
- `auth`：`type: http_bearer`，`token: ${AUTH_TOKEN:}`——未设置 `AUTH_TOKEN` 时 token 解析为空字符串 `""`。由于 `auth` 段存在，`Config.auth` 会是 `AuthConfig` 实例而不是 `None`：`_check_auth_function` 会走真实校验分支；请求不带 `Authorization` 头时 `HTTPBearer` 返回 403，带任意 Bearer 值则与空串比较不相等返回 401——默认配置下四个 POST 端点都不可直接调用，除非设置 `AUTH_TOKEN` 或修改/删除 `auth` 段（静态推断，见第 6 节）。
- `tracing`：`exporter` 默认 `console`、`endpoint` 默认空串；`metrics`：`exporter` 默认 `prometheus`、`endpoint` 默认空串。`metrics.exporter == "prometheus"` 时 `app.py` 注册 `/metrics` 路由（第 12 节）。
- L26 注释 "Scanners are applied in the order they are listed here."：输入/输出扫描器的 YAML 列表顺序决定构造顺序与串行路径（/analyze/*）的执行顺序，也决定模型常量被 `_configure_model` 改写的先后（见第 15、16 节）；/scan/* 并行路径下该顺序不保证执行先后。

## 2. `config/scanners.yml` 输入扫描器列表：14 个启用项与参数差异

原文件 `llm_guard_api/config/scanners.yml` L27-92：

```yaml
input_scanners:
  - type: Anonymize
    params:
      use_faker: false
      threshold: 0.75
      # model_path: "./distilbert_finetuned_ai4privacy_v2"
  - type: BanCode
    params:
      threshold: 0.97
      model_max_length: 256
  - type: BanCompetitors
    params:
      competitors: ["facebook"]
      threshold: 0.75
  - type: BanSubstrings
    params:
      substrings: ["test"]
      match_type: "word"
      case_sensitive: false
      redact: false
      contains_all: false
  - type: BanTopics
    params:
      topics: ["violence"]
      threshold: 0.8
      model_max_length: 256
#  - type: Code
#    params:
#      languages: ["Python"]
#      is_blocked: true
  - type: Gibberish
    params:
      threshold: 0.97
      model_max_length: 256
  - type: InvisibleText
    params: { }
  - type: Language
    params:
      valid_languages: [ "en" ]
      model_max_length: 256
  - type: PromptInjection
    params:
      threshold: 0.92
      match_type: truncate_head_tail
      model_max_length: 256
  - type: Regex
    params:
      patterns: ["Bearer [A-Za-z0-9-._~+/]+"]
      is_blocked: true
      match_type: search
      redact: true
  - type: Secrets
    params:
      redact_mode: "all"
  - type: Sentiment
    params:
      threshold: 0.0
  - type: TokenLimit
    params:
      limit: 4096
      encoding_name: "cl100k_base"
  - type: Toxicity
    params:
      threshold: 0.9
      model_max_length: 256

```

注释：

- 启用的输入扫描器共 14 个，按列表顺序：Anonymize、BanCode、BanCompetitors、BanSubstrings、BanTopics、（Code 被注释掉）、Gibberish、InvisibleText、Language、PromptInjection、Regex、Secrets、Sentiment、TokenLimit、Toxicity。
- 参数与代码默认值的差异：
  - `Anonymize`：`use_faker: false`、`threshold: 0.75`（代码默认 0.5）；注释掉 `model_path` 示例（用于本地目录模型，见第 14 节）。
  - `BanCode`：`threshold: 0.97`、`model_max_length: 256`（模型 `MODEL_SM` 自带 128，会被覆盖为 256）。
  - `BanCompetitors`：`competitors: ["facebook"]`、`threshold: 0.75`；该扫描器不在 `_get_input_scanner` 的强制 ONNX 列表里，`use_onnx` 保持默认 `False`。
  - `BanSubstrings`：`substrings: ["test"]`、`match_type: "word"`、`case_sensitive: false`、`redact: false`、`contains_all: false`——用整词匹配 `"test"`；`"test"` 作为单词出现在正常提问中也会被判无效，是占位示例配置。
  - `BanTopics`：`topics: ["violence"]`、`threshold: 0.8`（代码 0.6、输出包装 0.75）、`model_max_length: 256`。
  - `Code`：整段被注释（`languages: ["Python"]`、`is_blocked: true` 示例），默认不启用。
  - `Gibberish`：`threshold: 0.97`、`model_max_length: 256`。
  - `InvisibleText`：`params: { }`（空字典；工厂对该扫描器不传参）。
  - `Language`：`valid_languages: ["en"]`、`model_max_length: 256`（未写 threshold，用代码默认 0.6）。
  - `PromptInjection`：`threshold: 0.92`、`match_type: truncate_head_tail`（按字符 126+3+126 截断，见 02 注释第 2 节）、`model_max_length: 256`（覆盖模型常量的 512）。
  - `Regex`：`patterns: ["Bearer [A-Za-z0-9-._~+/]+"]`、`is_blocked: true`、`match_type: search`、`redact: true`——只找首个 `Bearer <token>` 匹配并替换为 `[REDACTED]`，同时判无效；该正则不校验 token 合法性，仅按字符集匹配。
  - `Secrets`：`redact_mode: "all"`（命中替换为 `******`）。
  - `Sentiment`：`threshold: 0.0`——与 `Sentiment` 内部 `calculate_risk_score(abs(compound), 0.0)` 在 compound 恰为 0.0 时的除零边界相关（见 04 注释第 9 节）。
  - `TokenLimit`：`limit: 4096`、`encoding_name: "cl100k_base"`（代码默认一致）。
  - `Toxicity`：`threshold: 0.9`（代码 0.5、输出包装 0.7）、`model_max_length: 256`。
- `model_max_length` 并不是扫描器构造参数：`_get_input_scanner` 在调用 `_configure_model` 时把它 pop 出来写入对应模型常量的 `pipeline_kwargs["max_length"]`（第 14、15 节）；对不在模型映射里的扫描器写该键会被 `**scanner_config` 直接传给构造函数而触发 `TypeError`。
- `BanCompetitors`、`BanCode` 等的 `model_max_length`：`BanCompetitors` 也未在输入 ONNX 列表，但其模型常量会被 `_configure_model` 处理。

## 3. `config/scanners.yml` 输出扫描器列表：19 个启用项、顺序与默认差异

原文件 `llm_guard_api/config/scanners.yml` L94-173：

```yaml
output_scanners:
  - type: BanCode
    params:
      threshold: 0.97
      model_max_length: 256
  - type: BanCompetitors
    params:
      competitors: ["facebook"]
      threshold: 0.75
  - type: BanSubstrings
    params:
      substrings: ["test"]
      match_type: "word"
      case_sensitive: false
      redact: false
      contains_all: false
  - type: BanTopics
    params:
      topics: ["violence"]
      threshold: 0.8
  - type: Bias
    params:
      threshold: 0.97
      model_max_length: 256
#  - type: Code
#    params:
#      languages: ["Python"]
#      is_blocked: true
  - type: Deanonymize
    params:
      matching_strategy: "exact"
  - type: FactualConsistency
    params:
      minimum_score: 0.5
  - type: Gibberish
    params:
      threshold: 0.97
#  - type: JSON
#    params:
#      required_elements: 0
#      repair: true
  - type: Language
    params:
      valid_languages: [ "en" ]
      model_max_length: 256
  - type: LanguageSame
    params:
      model_max_length: 256
  - type: MaliciousURLs
    params:
      threshold: 0.75
  - type: NoRefusal
    params:
      threshold: 0.9
  - type: ReadingTime
    params:
      max_time: 5
      truncate: false
  - type: Regex
    params:
      patterns: ["Bearer [A-Za-z0-9-._~+/]+"]
      is_blocked: true
      match_type: search
      redact: true
  - type: Relevance
    params:
      threshold: 0.2
  - type: Sensitive
    params:
      redact: false
      threshold: 0.75
  - type: Sentiment
    params:
      threshold: 0.0
  - type: Toxicity
    params:
      threshold: 0.9
      model_max_length: 256
  - type: URLReachability
    params: {}
```

注释：

- 启用的输出扫描器共 19 个，按列表顺序：BanCode、BanCompetitors、BanSubstrings、BanTopics、Bias、（Code 注释掉）、Deanonymize、FactualConsistency、Gibberish、（JSON 注释掉）、Language、LanguageSame、MaliciousURLs、NoRefusal、ReadingTime、Regex、Relevance、Sensitive、Sentiment、Toxicity、URLReachability。
- 参数与代码默认值的差异：
  - `BanCode`：`threshold: 0.97`、`model_max_length: 256`（输出包装代码默认 0.9）。
  - `BanCompetitors`：`competitors: ["facebook"]`、`threshold: 0.75`；不在输出强制 ONNX 列表。
  - `BanSubstrings`：`substrings: ["test"]`、`word` 匹配、不区分大小写、不脱敏、`contains_all: false`。
  - `BanTopics`：`topics: ["violence"]`、`threshold: 0.8`。
  - `Bias`：`threshold: 0.97`、`model_max_length: 256`（代码默认 0.7）。
  - `Deanonymize`：`matching_strategy: "exact"`——位于第 6 位；/analyze/output 串行管线中，排在前 5 位的 BanCode/BanCompetitors/BanSubstrings/BanTopics/Bias 看到的是占位符文本（尚未回填），而排在其后的 FactualConsistency、MaliciousURLs、NoRefusal、ReadingTime、Regex、Relevance、Sensitive、Sentiment、Toxicity、URLReachability 看到的是**已回填真实敏感值**的输出；尤其是第 16 位的 `Sensitive` 会在回填后的文本上检测 PII（可能因此报无效）。
  - `FactualConsistency`：`minimum_score: 0.5`（代码默认 0.75，规避了 04 注释第 13 节所述的风险分轴问题大部分场景）。
  - `Gibberish`：`threshold: 0.97`（输出包装默认 0.7）。
  - `JSON`：整段注释（`required_elements: 0`、`repair: true` 示例），默认不启用。
  - `Language`：`valid_languages: ["en"]`、`model_max_length: 256`（输出包装 threshold 默认 0.7）。
  - `LanguageSame`：`model_max_length: 256`（threshold 默认 0.1）。
  - `MaliciousURLs`：`threshold: 0.75`（代码默认 0.5）。
  - `NoRefusal`：`threshold: 0.9`（代码默认 0.75）。
  - `ReadingTime`：`max_time: 5`、`truncate: false`。
  - `Regex`：与输入侧相同的 Bearer 正则（`search` + `redact` + `is_blocked`）。
  - `Relevance`：`threshold: 0.2`（代码默认 0.5；服务层注入 small 模型）。
  - `Sensitive`：`redact: false`、`threshold: 0.75`——命中时不改文本、只判无效并返回风险分。
  - `Sentiment`：`threshold: 0.0`（输出包装 `output_scanners/sentiment.py` L12 默认 -0.1；除零边界与 04 注释第 9 节同源）。
  - `Toxicity`：`threshold: 0.9`、`model_max_length: 256`。
  - `URLReachability`：`params: {}`——使用默认成功码 200/201/202 与 5 秒超时，输出中每个 http(s) URL 都会被服务端同步 GET。
- 输出侧 `model_max_length` 的处理与输入侧相同（`_configure_model` 就地修改共享模型常量）；输入与输出都启用了 BanCode、BanCompetitors、BanSubstrings、BanTopics、Language、Regex、Sentiment、Toxicity，它们共享对应的模块级模型常量，后构造的配置覆盖先构造的（第 15、16 节）。

## 4. `app/config.py`：Pydantic 配置模型、`!envvar` 替换与 `load_yaml` 的失败返回值

原文件 `llm_guard_api/app/config.py` L11-88：

```python
_var_matcher = re.compile(r"\${([^}^{]+)}")
_tag_matcher = re.compile(r"[^$]*\${([^}^{]+)}.*")


class RateLimitConfig(BaseModel):
    enabled: bool = Field(default=False)
    limit: str = Field(default="100/minute")


class AuthConfig(BaseModel):
    type: Literal["http_bearer", "http_basic"] = Field()
    token: Optional[str] = Field(default=None)
    username: Optional[str] = Field(default=None)
    password: Optional[str] = Field(default=None)


class TracingConfig(BaseModel):
    exporter: Literal["otel_http", "console"] = Field(default="console")
    endpoint: Optional[str] = Field(default=None)


class MetricsConfig(BaseModel):
    exporter: Literal["otel_http", "prometheus", "console"] = Field(default="console")
    endpoint: Optional[str] = Field(default=None)


class AppConfig(BaseModel):
    name: Optional[str] = Field(default="LLM Guard API")
    log_level: Optional[str] = Field(default="INFO")
    log_json: Optional[bool] = Field(default=False)
    scan_fail_fast: Optional[bool] = Field(default=False)
    scan_prompt_timeout: Optional[int] = Field(default=10)
    scan_output_timeout: Optional[int] = Field(default=30)
    lazy_load: Optional[bool] = Field(default=False)


class ScannerConfig(BaseModel):
    type: str
    params: Optional[Dict] = Field(default_factory=dict)


class Config(BaseModel):
    input_scanners: List[ScannerConfig] = Field()
    output_scanners: List[ScannerConfig] = Field()
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    auth: Optional[AuthConfig] = Field(default=None)
    app: AppConfig = Field(default_factory=AppConfig)
    tracing: Optional[TracingConfig] = Field(default=None)
    metrics: Optional[MetricsConfig] = Field(default=None)


def _path_constructor(_loader: Any, node: Any):
    def replace_fn(match):
        envparts = f"{match.group(1)}:".split(":")
        return os.environ.get(envparts[0], envparts[1])

    return _var_matcher.sub(replace_fn, node.value)


def load_yaml(filename: str) -> dict:
    yaml.add_implicit_resolver("!envvar", _tag_matcher, None, yaml.SafeLoader)
    yaml.add_constructor("!envvar", _path_constructor, yaml.SafeLoader)
    try:
        with open(filename, "r") as f:
            return yaml.safe_load(f.read())
    except (FileNotFoundError, PermissionError, yaml.YAMLError) as exc:
        LOGGER.error("Error loading YAML file", exception=exc)
        return dict()


def get_config(file_name: str) -> Optional[Config]:
    LOGGER.debug("Loading config file", file_name=file_name)

    conf = load_yaml(file_name)
    if conf == {}:
        return None

    return Config(**conf)
```

注释：

- 两个正则（L11-12）：`_var_matcher = re.compile(r"\${([^}^{]+)}")` 找 `${...}`；`_tag_matcher = re.compile(r"[^$]*\${([^}^{]+)}.*")` 用于 YAML 隐式标签解析。
- Pydantic 模型（L15-59）：
  - `RateLimitConfig`：`enabled=False`、`limit="100/minute"`；
  - `AuthConfig`：`type: Literal["http_bearer","http_basic"]` 必填；`token`、`username`、`password` 均为 `Optional[str]=None`；
  - `TracingConfig`：`exporter: Literal["otel_http","console"]="console"`、`endpoint=None`——注意 `otel.py` 的 `_configure_tracing` 里还有 `exporter == "xray"` 分支（读取 `AwsXRayPropagator` 等，`otel.py` L29-40），但此 Literal **不包含 `"xray"`**，配置写 `xray` 会在 Pydantic 校验阶段失败，该分支通过配置不可达；
  - `MetricsConfig`：`exporter: Literal["otel_http","prometheus","console"]="console"`、`endpoint=None`；
  - `AppConfig`：`name="LLM Guard API"`、`log_level="INFO"`、`log_json=False`、`scan_fail_fast=False`、`scan_prompt_timeout=10`、`scan_output_timeout=30`、`lazy_load=False`（这些都是 Pydantic 默认，YAML 的 `!envvar` 值会覆盖，见第 1 节）；
  - `ScannerConfig`：`type: str`、`params: Optional[Dict] = {}`；
  - `Config`：`input_scanners`、`output_scanners` 为必填 List（`Field()` 无默认值），`rate_limit` 默认工厂、`auth=None`、`app` 默认工厂、`tracing=None`、`metrics=None`。
- `_path_constructor`（L62-67）：`envparts = f"{match.group(1)}:".split(":")`；`os.environ.get(envparts[0], envparts[1])`——`match.group(1)` 是 `${...}` 花括号内的完整内容（如 `APP_NAME:LLM Guard API`）；末尾补冒号后 `split(":")` 取第 1 段作变量名、第 2 段作默认值。若默认值本身含冒号（如 `http://host:8080`、`2001:db8::1`），`envparts[1]` 只取到第一个冒号之前的部分，默认值会被**截断**（静态缺陷）；未设置的 `${VAR}`（无默认值）`envparts[1]` 为空串。
- `load_yaml(filename)`（L70-78）：注册 `!envvar` 隐式解析器与构造器到 `yaml.SafeLoader`（全局修改 SafeLoader 类），`open(filename, "r")` 未指定 encoding（使用平台默认编码），`yaml.safe_load` 读取；捕获 `FileNotFoundError`、`PermissionError`、`yaml.YAMLError`，记 `LOGGER.error("Error loading YAML file", exception=exc)` 并返回 `dict()`。
- `get_config(file_name)`（L81-88）：`conf = load_yaml(file_name)`；若 `conf == {}` 直接 `return None`；否则 `return Config(**conf)`（Pydantic 校验失败会抛 `ValidationError`，未捕获）。
- 值的类型：`_path_constructor` 始终返回字符串，因此 YAML 里的 `true`/`false`/`30` 都以字符串形式交给 Pydantic，由 Pydantic 的 lax 模式转换类型；若 Pydantic 拒绝会抛 `ValidationError`，进程启动失败。
- 默认 `TracingConfig`/`MetricsConfig` 的 exporter 默认值是 `"console"`，而 YAML 用 `${TRACING_EXPORTER:console}` / `${METRICS_TYPE:prometheus}` 覆盖。

## 5. `app/app.py` `create_app`：配置读取、单 Vault 与 FastAPI 装配

原文件 `llm_guard_api/app/app.py` L57-88：

```python
def create_app() -> FastAPI:
    config_file = os.getenv("CONFIG_FILE", "./config/scanners.yml")
    if not config_file:
        raise ValueError("Config file is required")

    config = get_config(config_file)
    log_level = config.app.log_level
    is_debug = log_level == "DEBUG"
    configure_logger(log_level, config.app.log_json)

    configure_otel(config.app.name, config.tracing, config.metrics)

    vault = Vault()
    input_scanners_func = _get_input_scanners_function(config, vault)
    output_scanners_func = _get_output_scanners_function(config, vault)

    if config.app.scan_fail_fast:
        LOGGER.debug("Scan fail_fast mode is enabled")

    app = FastAPI(
        title=config.app.name,
        description="API to run LLM Guard scanners.",
        debug=is_debug,
        version=__version__,
        openapi_url="/openapi.json" if is_debug else None,  # hide docs in production
    )

    register_routes(app, config, input_scanners_func, output_scanners_func)

    instrument_app(app)

    return app
```

注释：

- L58-60：`config_file = os.getenv("CONFIG_FILE", "./config/scanners.yml")`；若为空字符串则 `raise ValueError("Config file is required")`。
- L62-65：`config = get_config(config_file)`；紧接着 `log_level = config.app.log_level`——若配置文件不存在/无权限/YAML 语法错误，`load_yaml` 返回 `{}` → `get_config` 返回 `None` → 这里 `AttributeError: 'NoneType' object has no attribute 'app'`，启动失败且没有友好的配置错误提示（静态路径）。`is_debug = log_level == "DEBUG"` 为精确大写比较；`configure_logger(log_level, config.app.log_json)` 配置 structlog。
- L67 `configure_otel(config.app.name, config.tracing, config.metrics)`：`tracing`/`metrics` 在 Config 中可为 `None`（若 YAML 缺段），`otel.py` 的 `_configure_tracing`/`_configure_metrics` 对 `None` 已有 early return（L25-27、L50-52）。
- L69 `vault = Vault()`：每个 app 实例（每个进程）**只创建一个 Vault**，并同时传给输入扫描器工厂与输出扫描器工厂（L70-71）。`Anonymize` 与 `Deanonymize` 共享该对象（第 15、16 节）；`Vault` 是进程内列表（01 注释第 17 节），因此：(1) 所有用户请求共享同一 Vault，存在跨请求串值与占位符冲突风险；(2) `APP_WORKERS>1` 时各 worker 进程各有独立 Vault，请求 A 在 worker1 写入的占位符在 worker2 的 Deanonymize 中无法回填（静态推断）。
- L73-74 若 `scan_fail_fast` 为真只记一条 DEBUG 日志，无其它行为。
- L76-82 创建 `FastAPI(title=config.app.name, description="API to run LLM Guard scanners.", debug=is_debug, version=__version__, openapi_url="/openapi.json" if is_debug else None)`：非 DEBUG 时 `openapi_url=None` 隐藏 OpenAPI 与文档；DEBUG 时同时开启 `debug=True`（异常响应可能含堆栈细节）。
- L84 `register_routes(...)` 注册 CORS/限流/全部路由与异常处理器（第 8-12 节）；L86 `instrument_app(app)` 用 OpenTelemetry FastAPIInstrumentor 插桩，排除 `healthz,readyz,metrics`（`otel.py` L79-85）；L88 返回 app 对象。`entrypoint.sh` 以 `uvicorn app.app:create_app ...` 启动（第 18 节，未加 `--factory`），uvicorn 对该属性的具体处理属于运行时行为，本文未执行验证。

## 6. `app/app.py` 认证依赖：noop 分支、Bearer/Basic 与普通字符串比较

原文件 `llm_guard_api/app/app.py` L91-122：

```python
def _check_auth_function(auth_config: AuthConfig) -> callable:
    async def check_auth_noop() -> bool:
        return True

    if not auth_config:
        return check_auth_noop

    if auth_config.type == "http_bearer":
        credentials_type = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]
    elif auth_config.type == "http_basic":
        credentials_type = Annotated[HTTPBasicCredentials, Depends(HTTPBasic())]
    else:
        raise ValueError(f"Invalid auth type: {auth_config.type}")

    async def check_auth(credentials: credentials_type) -> bool:
        if auth_config.type == "http_bearer":
            if credentials.credentials != auth_config.token:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key"
                )
        elif auth_config.type == "http_basic":
            if (
                credentials.username != auth_config.username
                or credentials.password != auth_config.password
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Username or Password"
                )

        return True

    return check_auth
```

注释：

- `_check_auth_function(auth_config)`（L91-122）返回一个 FastAPI 依赖函数：
  - 先定义内部 `async def check_auth_noop() -> bool: return True`（L92-93）；
  - L95-96 `if not auth_config: return check_auth_noop`——仅当 `config.auth` 为 `None`（YAML 无 `auth` 段）时才放行；有 `auth` 段时 Pydantic 模型实例恒为真值，走真实校验。
  - `http_bearer` → `credentials_type = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]`（L98-99）：`HTTPBearer()` 默认 `auto_error=True`，缺 `Authorization` 头时由 FastAPI 直接返回 403；`http_basic` → `Depends(HTTPBasic())`（L100-101，缺头返回 401 并带 `WWW-Authenticate`）；其它类型抛 `ValueError`（Pydantic Literal 已限制为两种）。
  - 内部 `check_auth(credentials)`（L105-120）：
    - bearer：`if credentials.credentials != auth_config.token:` → 抛 401 `detail="Invalid API key"`（L106-110）；
    - basic：用户名或密码任一不等 → 抛 401 `detail="Invalid Username or Password"`（L111-118）；
    - 校验通过返回 `True`。
- 比较使用普通 `!=` 而非 `secrets.compare_digest`，存在理论上的时序侧信道；`auth_config.token`/`username`/`password` 若未配置为 `None`，任何非空凭证都不等于 `None`，等于永久拒绝（静态语义）。
- **默认配置影响**：`scanners.yml` 的 `auth` 段存在且 `token: ${AUTH_TOKEN:}` 默认空串（第 1 节），因此默认未设置 `AUTH_TOKEN` 时所有携带 `Authorization: Bearer <非空>` 的请求都因 `!= ""` 返回 401，不带头的请求返回 403；只有设置环境变量 `AUTH_TOKEN`（或删除 `auth` 段）后端点才可用（静态推断，未运行验证）。
- 四个 POST 端点（`/analyze/output`、`/scan/output`、`/analyze/prompt`、`/scan/prompt`）都以 `_: Annotated[bool, Depends(check_auth)]` 挂载该校验；`/`、`/healthz`、`/readyz`、`/metrics` 不挂载（第 8、12 节）。
- 返回的 `check_auth` 在 `register_routes` 内只创建一次，所有路由共享同一闭包。

## 7. `app/app.py` 惰性加载扫描器闭包：无锁的首次请求初始化

原文件 `llm_guard_api/app/app.py` L125-158：

```python
def _get_input_scanners_function(config: Config, vault: Vault) -> Callable:
    scanners = []
    if not config.app.lazy_load:
        LOGGER.debug("Loading input scanners")
        scanners = get_input_scanners(config.input_scanners, vault)

    def get_cached_scanners() -> List[InputScanner]:
        nonlocal scanners

        if not scanners and config.app.lazy_load:
            LOGGER.debug("Lazy loading input scanners")
            scanners = get_input_scanners(config.input_scanners, vault)

        return scanners

    return get_cached_scanners


def _get_output_scanners_function(config: Config, vault: Vault) -> Callable:
    scanners = []
    if not config.app.lazy_load:
        LOGGER.debug("Loading output scanners")
        scanners = get_output_scanners(config.output_scanners, vault)

    def get_cached_scanners() -> List[OutputScanner]:
        nonlocal scanners

        if not scanners and config.app.lazy_load:
            LOGGER.debug("Lazy loading output scanners")
            scanners = get_output_scanners(config.output_scanners, vault)

        return scanners

    return get_cached_scanners
```

注释：

- `_get_input_scanners_function(config, vault)`（L125-140）：
  - `scanners = []`；若 `not config.app.lazy_load`（YAML 默认 `true`，所以为假）启动期就调用 `get_input_scanners(config.input_scanners, vault)` 一次性构造并赋值；
  - 返回闭包 `get_cached_scanners()`：`nonlocal scanners`；`if not scanners and config.app.lazy_load:` 时调用 `get_input_scanners(...)` 并赋值；最后 `return scanners`。
- `_get_output_scanners_function(config, vault)`（L143-158）与输入侧完全对称。
- 这两个闭包被 `register_routes` 作为 `Depends(...)` 依赖使用，每个请求都会调用一次 `get_cached_scanners()`。
- **并发竞态**：闭包没有锁。`get_cached_scanners` 是同步可调用对象，FastAPI 会把同步依赖放到线程池执行，lazy_load 模式下首批多个并发请求可能同时通过 `if not scanners` 检查并各自构造一整套扫描器（重复加载模型、内存暴涨），最后完成的赋值覆盖前面的，先拿到旧列表的请求继续使用旧实例；这是未加锁的惰性初始化风险（静态阅读结论，未执行验证）。
- 若 `scanners_suppress` 过滤掉全部扫描器，请求内只是重新绑定局部列表，不会写回闭包的 `scanners`；Vault 始终是 `create_app` 里创建的那一个（第 5 节）。
- `config.app.lazy_load=False` 时构造发生在 `create_app()` 内（模块导入/应用启动阶段），模型加载失败会让启动直接失败；lazy_load 时失败延迟到首个请求。

## 8. `app/app.py` CORS、限流与基础路由

原文件 `llm_guard_api/app/app.py` L161-196：

```python
def register_routes(
    app: FastAPI,
    config: Config,
    input_scanners_func: Callable,
    output_scanners_func: Callable,
):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )

    limiter = Limiter(key_func=get_remote_address, default_limits=[config.rate_limit.limit])
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    if bool(config.rate_limit.enabled):
        app.add_middleware(SlowAPIMiddleware)

    check_auth = _check_auth_function(config.auth)

    @app.get("/", tags=["Main"])
    @limiter.exempt
    async def read_root():
        return {"name": "LLM Guard API"}

    @app.get("/healthz", tags=["Health"])
    @limiter.exempt
    async def read_healthcheck():
        return JSONResponse({"status": "alive"})

    @app.get("/readyz", tags=["Health"])
    @limiter.exempt
    async def read_liveliness():
        return JSONResponse({"status": "ready"})
```

注释：

- L167-173 `app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])`：允许任意来源、任意方法、允许 `Authorization`/`Content-Type` 头，且 `allow_credentials=True`。通配来源加凭证是过宽 CORS 配置（具体回显 Origin 的行为取决于 Starlette 实现，未执行验证）；结合默认无有效认证/空 token 的状态，浏览器端任意站点可尝试调用该 API。
- L175-179 限流：
  - `limiter = Limiter(key_func=get_remote_address, default_limits=[config.rate_limit.limit])`；`app.state.limiter = limiter`；注册 `RateLimitExceeded` 异常处理器（L176-177）；
  - `if bool(config.rate_limit.enabled): app.add_middleware(SlowAPIMiddleware)`（L178-179）——`rate_limit.enabled` 默认 `false`，中间件不挂载；即使挂载，`/`、`/healthz`、`/readyz`、`/metrics` 都有 `@limiter.exempt`（L184、L189、L194、L463）。
  - `key_func=get_remote_address` 读取的是请求的 client 地址；entrypoint 启动 `uvicorn --proxy-headers --forwarded-allow-ips="*"`（第 18 节），若部署在代理后面且未加限制，客户端可伪造 `X-Forwarded-For` 影响限流 key（静态推断）。
- L181 `check_auth = _check_auth_function(config.auth)` 在注册路由前构造一次（第 6 节）。
- L183-186 `GET /`：`@limiter.exempt`，返回硬编码 `{"name": "LLM Guard API"}`（不使用 `config.app.name`）。
- L188-191 `GET /healthz`：`@limiter.exempt`，返回 `JSONResponse({"status": "alive"})`——仅存活探针，不检查模型/配置。
- L193-196 `GET /readyz`：`@limiter.exempt`，返回 `JSONResponse({"status": "ready"})`——**固定返回 ready**，不检查扫描器是否已加载、Vault 是否可用或依赖是否正常；lazy_load 模式下即使扫描器尚未初始化甚至配置了会失败的模型，也返回 ready。
- 这三个基础路由都没有 `Depends(check_auth)`，可匿名访问；也没有额外的响应头/缓存控制。

## 9. `app/app.py` `/analyze/output`：串行管线入线程池、超时与指标计数

原文件 `llm_guard_api/app/app.py` L198-261：

```python
    @app.post(
        "/analyze/output",
        tags=["Analyze"],
        response_model=AnalyzeOutputResponse,
        status_code=status.HTTP_200_OK,
        description="Analyze an output and return the sanitized output and the results of the scanners",
    )
    async def submit_analyze_output(
        request: AnalyzeOutputRequest,
        _: Annotated[bool, Depends(check_auth)],
        output_scanners: List[OutputScanner] = Depends(output_scanners_func),
    ) -> AnalyzeOutputResponse:
        LOGGER.debug(
            "Received analyze output request",
            request_prompt=request.prompt,
            request_output=request.output,
        )

        if request.scanners_suppress is not None and len(request.scanners_suppress) > 0:
            LOGGER.debug("Suppressing scanners", scanners=request.scanners_suppress)
            output_scanners = [
                scanner
                for scanner in output_scanners
                if type(scanner).__name__ not in request.scanners_suppress
            ]

        with concurrent.futures.ThreadPoolExecutor() as executor:
            loop = asyncio.get_event_loop()
            try:
                start_time = time.time()
                sanitized_output, results_valid, results_score = await asyncio.wait_for(
                    loop.run_in_executor(
                        executor,
                        scan_output,
                        output_scanners,
                        request.prompt,
                        request.output,
                        config.app.scan_fail_fast,
                    ),
                    timeout=config.app.scan_output_timeout,
                )

                for scanner, valid in results_valid.items():
                    scanners_valid_counter.add(
                        1, {"source": "output", "valid": valid, "scanner": scanner}
                    )

                response = AnalyzeOutputResponse(
                    sanitized_output=sanitized_output,
                    is_valid=all(results_valid.values()),
                    scanners=results_score,
                )
                elapsed_time = time.time() - start_time
                LOGGER.debug(
                    "Sanitized response",
                    scores=results_score,
                    elapsed_time_seconds=round(elapsed_time, 6),
                )
            except asyncio.TimeoutError:
                raise HTTPException(
                    status_code=status.HTTP_408_REQUEST_TIMEOUT, detail="Request timeout."
                )

        return response
```

注释：

- 路由声明（L198-209）：`POST /analyze/output`，`response_model=AnalyzeOutputResponse`（`sanitized_output` + `is_valid` + `scanners`），200；请求模型 `AnalyzeOutputRequest`（`prompt`、`output`、`scanners_suppress=[]`，见 `schemas.py` L24-40）；认证依赖 `Depends(check_auth)`；扫描器依赖 `Depends(output_scanners_func)`（每次请求调用缓存的扫描器列表）。
- L210-214 DEBUG 日志 "Received analyze output request" 记录 `request_prompt=request.prompt` 与 `request_output=request.output`——**完整请求提示与输出**进入日志；YAML 默认 `log_level: INFO` 时不输出，但若把日志级别调为 DEBUG 或平台默认记录 DEBUG，会泄露全部内容（机制文第 14 章日志隐私面）。
- L216-222 若 `request.scanners_suppress` 非空：按 `type(scanner).__name__ not in request.scanners_suppress` 过滤扫描器列表——**调用方可任意指定要跳过的扫描器类名**，无需额外权限；`is_valid` 随后只基于剩余扫描器的结果计算（全部扫描器都被抑制时 `all({}.values())` 为 `True`，接口会返回有效）。
- L224-238 执行模型：
  - `with concurrent.futures.ThreadPoolExecutor() as executor:` 每个请求新建一个线程池；
  - `loop = asyncio.get_event_loop()`；
  - `asyncio.wait_for(loop.run_in_executor(executor, scan_output, output_scanners, request.prompt, request.output, config.app.scan_fail_fast), timeout=config.app.scan_output_timeout)`——调用的是顶层包 `llm_guard.scan_output`（串行管线，按列表顺序逐个执行并把上一个扫描器改写的输出传给下一个，见 01 注释第 2 节），整个串行管线在一个工作线程内运行；`timeout` 用 YAML 的 `scan_output_timeout`（默认 30 秒）。
  - 超时细节：`asyncio.wait_for` 超时抛 `asyncio.TimeoutError` 后，同步线程里的 `scan_output` 不会被中断；`with ThreadPoolExecutor() as executor` 退出上下文时 `ThreadPoolExecutor.__exit__` 调用 `shutdown(wait=True)`，会**等待该工作线程执行完毕**才真正离开 with 块并让异常处理返回 408（静态语义推断：超时后请求仍可能等待完整扫描时间）。
- L240-243 遍历 `results_valid.items()`：`scanners_valid_counter.add(1, {"source": "output", "valid": valid, "scanner": scanner})`——/analyze/* 的指标计数在路由层完成。
- L245-249 `response = AnalyzeOutputResponse(sanitized_output=sanitized_output, is_valid=all(results_valid.values()), scanners=results_score)`：`sanitized_output` 是串行管线各扫描器改写后的最终文本（默认配置下 Deanonymize 会把占位符回填为 Vault 中的真实值，TokenLimit 等也可能截断）；`results_valid` 为空时 `all({}.values()) == True`。
- L250-255 DEBUG "Sanitized response" 记录 `scores=results_score` 与 `elapsed_time_seconds=round(elapsed_time, 6)`（分数与耗时，不含文本）。
- L256-259 超时抛 `HTTPException(status_code=408, detail="Request timeout.")`，由第 12 节的 `StarletteHTTPException` 处理器包装成 `{"message": "Request timeout.", "details": null}`。
- 返回 `response`（L261）。

## 10. `app/app.py` `/scan/output`：并行 `asyncio.gather`、`InputIsInvalid` 收集与错误语义

原文件 `llm_guard_api/app/app.py` L263-331：

```python
    @app.post(
        "/scan/output",
        tags=["Analyze"],
        response_model=ScanOutputResponse,
        status_code=status.HTTP_200_OK,
        description="Scans an output running scanners in parallel without sanitizing the prompt",
    )
    async def submit_scan_output(
        request: ScanOutputRequest,
        _: Annotated[bool, Depends(check_auth)],
        output_scanners: List[OutputScanner] = Depends(output_scanners_func),
    ) -> ScanOutputResponse:
        LOGGER.debug(
            "Received scan output request",
            request_prompt=request.prompt,
            request_output=request.output,
        )

        if request.scanners_suppress is not None and len(request.scanners_suppress) > 0:
            LOGGER.debug("Suppressing scanners", scanners=request.scanners_suppress)
            output_scanners = [
                scanner
                for scanner in output_scanners
                if type(scanner).__name__ not in request.scanners_suppress
            ]

        result_is_valid = True
        results_score = {}

        start_time = time.time()
        try:
            tasks = [
                ascan_output(scanner, request.prompt, request.output) for scanner in output_scanners
            ]
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=not config.app.scan_fail_fast),
                config.app.scan_output_timeout,
            )

            for result in results:
                if isinstance(result, InputIsInvalid):
                    result_is_valid = False
                    results_score[result.scanner_name] = result.risk_score

                    continue

                scanner_name, risk_score = result
                results_score[scanner_name] = risk_score
        except InputIsInvalid as e:
            result_is_valid = False
            results_score[e.scanner_name] = e.risk_score
        except asyncio.TimeoutError:
            raise HTTPException(
                status_code=status.HTTP_408_REQUEST_TIMEOUT, detail="Request timeout."
            )

        response = ScanOutputResponse(
            is_valid=result_is_valid,
            scanners=results_score,
        )

        elapsed_time = time.time() - start_time
        LOGGER.debug(
            "Scan output response returned",
            scores=results_score,
            elapsed_time_seconds=round(elapsed_time, 6),
        )

        return response
```

注释：

- 路由声明（L263-274）：`POST /scan/output`，`response_model=ScanOutputResponse`（`is_valid` + `scanners`，**不返回净化后的输出**），描述写明 "running scanners in parallel without sanitizing the prompt"；请求模型 `ScanOutputRequest`；认证与输出扫描器依赖同前。
- L275-279 DEBUG 日志同样记录 `request_prompt` 与 `request_output` 全文。
- L281-287 `scanners_suppress` 同样的按类名过滤逻辑（可关闭任意输出扫描器）。
- 执行（L289-317）：
  - `result_is_valid = True`、`results_score = {}`；
  - `tasks = [ascan_output(scanner, request.prompt, request.output) for scanner in output_scanners]`（L294-296）：每个扫描器一个协程，`ascan_output` 通过 `asyncio.to_thread(scan_output, ...)` 在默认线程池执行同步 `scanner.scan`（第 17 节）；
  - `results = await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=not config.app.scan_fail_fast), config.app.scan_output_timeout)`（L297-300）：整体超时用 `scan_output_timeout`；`return_exceptions=not scan_fail_fast`——默认 `scan_fail_fast=False` 时 `return_exceptions=True`，各任务异常作为结果元素返回；`scan_fail_fast=True` 时 `return_exceptions=False`，首个异常立即传播。
  - 结果循环（L302-310）：
    - `if isinstance(result, InputIsInvalid):` → `result_is_valid = False`，`results_score[result.scanner_name] = result.risk_score`，continue；
    - 否则 `scanner_name, risk_score = result`，写入 `results_score[scanner_name] = risk_score`。
  - 异常分支（L311-317）：`except InputIsInvalid as e:`（`scan_fail_fast=True` 时传播出来的单个失败异常）→ 置无效并记录该扫描器分数；`except asyncio.TimeoutError:` → 408 `detail="Request timeout."`。
- **未处理其它异常**：默认 `scan_fail_fast=False` 时 `return_exceptions=True` 会把扫描器内部抛出的任意异常对象放进 `results`；循环只判断 `InputIsInvalid`，其它异常会走到 `scanner_name, risk_score = result` 尝试解包异常对象 → `TypeError: cannot unpack non-iterable ... object` → 未被捕获 → 500（静态缺陷，未执行验证）。`scan_fail_fast=True` 时非 `InputIsInvalid` 的异常同样不被捕获 → 500。
- **`scan_fail_fast=True` 时的结果不完整**：`gather(return_exceptions=False)` 在首个异常处向等待方抛出，其它已完成/未完成任务的结果被丢弃；`results_score` 只包含该失败扫描器的分数（以及之前可能写入的? 因为异常在 await 处抛出，循环未执行，只有 except 写入的一条），其余扫描器既未记录有效也未记录分数，`is_valid=False`。
- 无 `InputIsInvalid` 且无异常时 `result_is_valid=True`，`results_score` 含所有扫描器返回的 `(type(scanner).__name__, risk_score)`；扫描器内部 `scan_output`（第 17 节）只在 `is_valid=True` 时返回元组、`is_valid=False` 时抛 `InputIsInvalid`，所以一份分数字典中不会同时看到"有效扫描器"与"失败扫描器"的 `is_valid` 标记——失败只通过 `result_is_valid` 总体体现。
- L319-331 构造 `ScanOutputResponse(is_valid=result_is_valid, scanners=results_score)`；DEBUG "Scan output response returned" 记录 `scores` 与耗时；返回 response。
- 该端点丢弃所有扫描器改写的输出（`Deanonymize` 的回填、`JSON` 的修复、`ReadingTime` 的截断等都不体现在响应中），也不返回 `sanitized_output`；`scanners_valid_counter` 在 `scanner.py` 的 `scan_output` 中逐扫描器自增（第 17 节），路由层不重复计数。

## 11. `app/app.py` `/scan/prompt`：与输出侧对称的并行输入路径

原文件 `llm_guard_api/app/app.py` L395-457：

```python
    @app.post(
        "/scan/prompt",
        tags=["Analyze"],
        response_model=ScanPromptResponse,
        status_code=status.HTTP_200_OK,
        description="Scans a prompt running scanners in parallel without sanitizing the prompt",
    )
    async def submit_scan_prompt(
        request: ScanPromptRequest,
        _: Annotated[bool, Depends(check_auth)],
        input_scanners: List[InputScanner] = Depends(input_scanners_func),
    ) -> ScanPromptResponse:
        LOGGER.debug("Received scan prompt request", request_prompt=request.prompt)

        if request.scanners_suppress is not None and len(request.scanners_suppress) > 0:
            LOGGER.debug("Suppressing scanners", scanners=request.scanners_suppress)
            input_scanners = [
                scanner
                for scanner in input_scanners
                if type(scanner).__name__ not in request.scanners_suppress
            ]

        result_is_valid = True
        results_score = {}

        start_time = time.time()
        try:
            tasks = [ascan_prompt(scanner, request.prompt) for scanner in input_scanners]
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=not config.app.scan_fail_fast),
                config.app.scan_prompt_timeout,
            )

            for result in results:
                if isinstance(result, InputIsInvalid):
                    result_is_valid = False
                    results_score[result.scanner_name] = result.risk_score

                    continue

                scanner_name, risk_score = result
                results_score[scanner_name] = risk_score
        except InputIsInvalid as e:
            result_is_valid = False
            results_score[e.scanner_name] = e.risk_score
        except asyncio.TimeoutError:
            raise HTTPException(
                status_code=status.HTTP_408_REQUEST_TIMEOUT, detail="Request timeout."
            )

        response = ScanPromptResponse(
            is_valid=result_is_valid,
            scanners=results_score,
        )

        elapsed_time = time.time() - start_time
        LOGGER.debug(
            "Scan prompt response returned",
            scores=results_score,
            elapsed_time_seconds=round(elapsed_time, 6),
        )

        return response
```

注释：

- 路由声明（L395-406）：`POST /scan/prompt`，`response_model=ScanPromptResponse`（`is_valid` + `scanners`），描述 "Scans a prompt running scanners in parallel without sanitizing the prompt"；请求模型 `ScanPromptRequest`（`prompt`、`scanners_suppress=[]`，`schemas.py` L6-13）；认证 `Depends(check_auth)`；输入扫描器依赖 `Depends(input_scanners_func)`。
- L407 DEBUG "Received scan prompt request" 记录 `request_prompt=request.prompt` 全文。
- L409-415 `scanners_suppress` 按类名过滤输入扫描器（可关闭任意检测）。
- L417-443 与 `/scan/output` 同构：
  - `tasks = [ascan_prompt(scanner, request.prompt) for scanner in input_scanners]`；每个 `ascan_prompt` 用 `asyncio.to_thread(scan_prompt, scanner, prompt)` 执行同步扫描；
  - `asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=not config.app.scan_fail_fast), config.app.scan_prompt_timeout)`——超时用 `scan_prompt_timeout`（YAML 默认 30 秒，Pydantic 默认 10 秒）；
  - `InputIsInvalid` 结果 → 无效并记录 `(scanner_name, risk_score)`；正常元组 → 记录分数；`except InputIsInvalid` 处理 `scan_fail_fast=True` 传播出的异常；`except asyncio.TimeoutError` → 408。
- 同 `/scan/output` 的缺陷：非 `InputIsInvalid` 的异常在 `scanner_name, risk_score = result` 解包时触发 `TypeError` → 500；`scan_fail_fast=True` 时 scores 可能只含首个失败扫描器；`is_valid` 仅在 `result_is_valid` 为真时为真（空扫描器列表时循环不执行，`result_is_valid` 保持 `True` → 返回有效）。
- 该端点不返回 `sanitized_prompt`：Anonymize 的脱敏、Regex 的 `[REDACTED]`、Secrets 的 `******`、TokenLimit 的首块等改写都不会被返回；并行执行意味着每个扫描器都独立看到**原始提示**（不经其他扫描器净化，与 `/analyze/prompt` 的串行传递语义不同）。
- L445-457 构造 `ScanPromptResponse(is_valid=result_is_valid, scanners=results_score)`；DEBUG "Scan prompt response returned" 记录 scores 与耗时；返回。
- 对照未节选的 `/analyze/prompt`（L333-393）：它把串行 `llm_guard.scan_prompt` 放进 `ThreadPoolExecutor` + `asyncio.wait_for(..., scan_prompt_timeout)`，返回 `AnalyzePromptResponse(sanitized_prompt, is_valid=all(results_valid.values()), scanners=results_score)`，并在路由层对 `results_valid` 逐项 `scanners_valid_counter.add(..., {"source": "input", ...})`；超时处理与该线程不中断/`shutdown(wait=True)` 的行为与 `/analyze/output` 相同。

## 12. `app/app.py` `/metrics`、shutdown 钩子与异常处理器

原文件 `llm_guard_api/app/app.py` L459-489：

```python
    if config.metrics and config.metrics.exporter == "prometheus":

        @app.get("/metrics", tags=["Metrics"])
        @limiter.exempt
        async def read_metrics():
            return Response(
                content=generate_latest(REGISTRY), headers={"Content-Type": CONTENT_TYPE_LATEST}
            )

    @app.on_event("shutdown")
    async def shutdown_event():
        LOGGER.info("Shutting down app...")

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request, exc):
        LOGGER.warning(
            "HTTP exception", exception_status_code=exc.status_code, exception_detail=exc.detail
        )

        return JSONResponse(
            {"message": str(exc.detail), "details": None}, status_code=exc.status_code
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request, exc):
        LOGGER.warning("Invalid request", exception=str(exc))

        response = {"message": "Validation failed", "details": exc.errors()}
        return JSONResponse(
            jsonable_encoder(response), status_code=status.HTTP_422_UNPROCESSABLE_ENTITY
        )
```

注释：

- L459-466 仅当 `config.metrics and config.metrics.exporter == "prometheus"` 时注册 `GET /metrics`：`Response(content=generate_latest(REGISTRY), headers={"Content-Type": CONTENT_TYPE_LATEST})`——输出 prometheus_client 默认 `REGISTRY` 的全部指标（含 `scanners.valid` 计数器与 OpenTelemetry/HTTP 相关指标）；`@limiter.exempt` 但**没有认证依赖**，任何能访问服务的人都能读取指标；YAML 默认 `metrics.exporter: prometheus`，所以默认开启。
- L468-470 `@app.on_event("shutdown")`（FastAPI 已弃用的 on_event 写法）只记 `LOGGER.info("Shutting down app...")`，没有关闭模型、连接或清理 Vault 的逻辑；`/metrics` 路由不存在时（exporter 非 prometheus）模块里 `generate_latest` 等仍是顶层导入。
- L472-480 `StarletteHTTPException` 处理器 `http_exception_handler(request, exc)`：`LOGGER.warning("HTTP exception", exception_status_code=exc.status_code, exception_detail=exc.detail)`；返回 `JSONResponse({"message": str(exc.detail), "details": None}, status_code=exc.status_code)`——覆盖 FastAPI 默认的 `{"detail": ...}` 响应结构，401/403/404/408 等都变成 `message`/`details` 两级。
- L482-489 `RequestValidationError` 处理器 `validation_exception_handler(request, exc)`：`LOGGER.warning("Invalid request", exception=str(exc))`——`str(exc)` 是 Pydantic 校验错误文本，通常包含出错字段的 `input` 值（即请求体中的用户输入片段），会写入 WARNING 日志；返回 `JSONResponse(jsonable_encoder({"message": "Validation failed", "details": exc.errors()}), status_code=422)`。
- 没有注册通用的 `Exception` 处理器：未捕获异常（例如第 10/11 节解包异常导致的 `TypeError`、扫描器内部错误、`config` 为 `None` 等）由 Starlette/uvicorn 默认处理返回 500，响应体格式与上面两种不一致（且 `is_debug=True` 时可能包含堆栈细节）。
- 没有自定义的中间件记录请求体/响应体到访问日志；结构化日志字段中与文本相关的敏感面主要来自第 9-11 节的 DEBUG 日志、`TokenLimit`/`BanCode` 的 WARNING/DEBUG 日志与 422 校验日志（机制文第 14 章汇总）。

## 13. `app/scanner.py`：`torch.set_num_threads(1)` 与 `scanners.valid` 计数器

原文件 `llm_guard_api/app/scanner.py` L31-40：

```python
torch.set_num_threads(1)

LOGGER = structlog.getLogger(__name__)

meter = metrics.get_meter_provider().get_meter(__name__)
scanners_valid_counter = meter.create_counter(
    name="scanners.valid",
    unit="1",
    description="measures the number of valid scanners",
)
```

注释：

- L31 `torch.set_num_threads(1)` 在模块导入时执行：把 PyTorch CPU 线程数设为 1，避免多个并发请求同时推理时的线程争抢；它是**进程级全局设置**，同进程内其它使用 torch 的代码也受影响；`torch` 在 L6 顶层导入，因此 `import app.scanner` 会强制加载 PyTorch（非 lazy）。
- L35 `meter = metrics.get_meter_provider().get_meter(__name__)`；L36-40 `scanners_valid_counter = meter.create_counter(name="scanners.valid", unit="1", description="measures the number of valid scanners")`：OpenTelemetry Counter，名为 `scanners.valid`。
- 计数器属性在两个地方自增：`app.py` 的 `/analyze/*` 路由层遍历 `results_valid` 自增（`source` 为 input/output、`valid` 为 bool、`scanner` 为类名）；`scanner.py` 的 `scan_prompt`/`scan_output`（供 `/scan/*` 使用）在每次扫描后自增（第 17 节）。两条端点族的埋点位置不同，但标签集合一致。
- 标签：`source`（input/output 两个值）、`valid`（布尔值）、`scanner`（扫描器类名，取自 YAML 的 `type` 对应类，取值集合有限）；指标不含提示/输出文本，也不记录风险分（分数只出现在响应的 `scanners` 字典与 DEBUG 日志中）。
- `meter` 在模块导入时获取，早于 `create_app()` 中 `configure_otel(...)`；OpenTelemetry API 的代理 provider 在 `set_meter_provider` 后会把指标转发到 SDK，未执行验证运行时导出效果。
- 模块顶层 L9-26 导入大量扫描器模块与模型常量（如 `PROMPT_INJECTION_MODEL`、`RELEVANCE_MODEL` 等），导入即触发这些模块的依赖导入。

## 14. `app/scanner.py` `_configure_model`：原地改写模块级模型常量与共享覆盖

原文件 `llm_guard_api/app/scanner.py` L80-104：

```python
def _configure_model(model: Model, scanner_config: Optional[Dict]):
    if scanner_config is None:
        scanner_config = {}

    if "model_path" in scanner_config and scanner_config["model_path"] is not None:
        model.path = scanner_config["model_path"]
        model.onnx_path = scanner_config["model_path"]
        model.onnx_subfolder = ""
        model.kwargs = {"local_files_only": True}
        scanner_config.pop("model_path")

    if "model_batch_size" in scanner_config:
        model.pipeline_kwargs["batch_size"] = scanner_config["model_batch_size"]
        scanner_config.pop("model_batch_size")

    if "model_max_length" in scanner_config and scanner_config["model_max_length"] > 0:
        model.pipeline_kwargs["max_length"] = scanner_config["model_max_length"]
        scanner_config.pop("model_max_length")

    if (
        "model_onnx_file_name" in scanner_config
        and scanner_config["model_onnx_file_name"] is not None
    ):
        model.onnx_filename = scanner_config["model_onnx_file_name"]
        scanner_config.pop("model_onnx_file_name")
```

注释：

- 函数签名 `_configure_model(model: Model, scanner_config: Optional[Dict])`：`scanner_config` 为 `None` 时置 `{}`（L81-82）；操作的是传入的 `Model` 对象本身（**原地修改**），不是拷贝。
- 四类配置键（每个键处理后都从 `scanner_config` 中 `pop` 掉，避免传给扫描器构造函数）：
  - `model_path` 非 `None`（L84-89）：`model.path = model_path`；`model.onnx_path = model_path`；`model.onnx_subfolder = ""`；`model.kwargs = {"local_files_only": True}`——强制从本地目录加载（不再联网），并把 ONNX 子目录清空（代码默认 `onnx_filename="model.onnx"`，即要求本地目录根下有 `model.onnx`）；注意它把 `model.kwargs` 整体替换为 `{"local_files_only": True}`，丢弃模型常量原有 kwargs（当前默认常量 kwargs 为空，影响有限）。
  - `model_batch_size`（L91-93）：写入 `model.pipeline_kwargs["batch_size"]`。
  - `model_max_length > 0`（L95-97）：写入 `model.pipeline_kwargs["max_length"]`，覆盖模型常量自带的 512/128 等值；YAML 中 `model_max_length: 256` 即生效于此。
  - `model_onnx_file_name` 非 `None`（L99-104）：写入 `model.onnx_filename`。
- **共享常量被顺序覆盖**：这些 `Model` 是模块级单例常量（如 `BAN_CODE_MODEL`、`BAN_TOPICS_MODEL`、`LANGUAGE_MODEL`、`TOXICITY_MODEL`、`GIBBERISH_MODEL`、`PROMPT_INJECTION_MODEL`、`RELEVANCE_MODEL`、`NO_REFUSAL_MODEL`、`MALICIOUS_URLS_MODEL`、`BIAS_MODEL`、`BAN_COMPETITORS_MODEL`、`CODE_MODEL` 以及 `DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"]`）。同一常量被多个扫描器共享时（例如 `LANGUAGE_MODEL` 被输入 Language、输出 Language、LanguageSame 三者使用；`BAN_CODE_MODEL` 被输入/输出 BanCode 使用；`BAN_TOPICS_MODEL` 被输入/输出 BanTopics 与输出 FactualConsistency 使用），各扫描器配置里的 `model_path`/`model_max_length`/`model_batch_size` 会依次作用在同一对象上，**最后构造者生效**，无法为同一模型的不同扫描器实例设置不同参数。
- 由于扫描器构造顺序由 YAML 列表与 lazy_load 时首个请求的依赖解析顺序决定，模型参数的最终值具有顺序依赖；如果 `model_path` 先被某个扫描器设置，后续同模型扫描器即使没写 `model_path` 也会继承被改成 `local_files_only=True` 的 `kwargs`。
- 没有校验 `model_path` 目录是否存在、没有校验 `model_max_length` 上限；`model_max_length <= 0` 时不覆盖（保留原值）。

## 15. `app/scanner.py` `_get_input_scanner`：Vault 注入、强制 ONNX 列表与模型映射

原文件 `llm_guard_api/app/scanner.py` L107-167：

```python
def _get_input_scanner(
    scanner_name: str,
    scanner_config: Optional[Dict],
    *,
    vault: Vault,
):
    if scanner_config is None:
        scanner_config = {}

    if scanner_name == "Anonymize":
        scanner_config["vault"] = vault

    if scanner_name in [
        "Anonymize",
        "BanCode",
        "BanTopics",
        "Code",
        "Gibberish",
        "Language",
        "PromptInjection",
        "Toxicity",
    ]:
        scanner_config["use_onnx"] = True

    if scanner_name == "Anonymize":
        _configure_model(DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"], scanner_config)
        scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF

    if scanner_name == "BanCode":
        _configure_model(BAN_CODE_MODEL, scanner_config)
        scanner_config["model"] = BAN_CODE_MODEL

    if scanner_name == "BanTopics":
        _configure_model(BAN_TOPICS_MODEL, scanner_config)
        scanner_config["model"] = BAN_TOPICS_MODEL

    if scanner_name == "BanCompetitors":
        _configure_model(BAN_COMPETITORS_MODEL, scanner_config)
        scanner_config["model"] = BAN_COMPETITORS_MODEL

    if scanner_name == "Code":
        _configure_model(CODE_MODEL, scanner_config)
        scanner_config["model"] = CODE_MODEL

    if scanner_name == "Gibberish":
        _configure_model(GIBBERISH_MODEL, scanner_config)
        scanner_config["model"] = GIBBERISH_MODEL

    if scanner_name == "Language":
        _configure_model(LANGUAGE_MODEL, scanner_config)
        scanner_config["model"] = LANGUAGE_MODEL

    if scanner_name == "PromptInjection":
        _configure_model(PROMPT_INJECTION_MODEL, scanner_config)
        scanner_config["model"] = PROMPT_INJECTION_MODEL

    if scanner_name == "Toxicity":
        _configure_model(TOXICITY_MODEL, scanner_config)
        scanner_config["model"] = TOXICITY_MODEL

    return input_scanners.get_scanner_by_name(scanner_name, scanner_config)
```

注释：

- `scanner_config` 为 `None` 时置 `{}`（L113-114）；以下修改都直接改传入的 params dict（来自 `ScannerConfig.params`，在 `_get_input_scanner` 调用前未复制）。
- `Anonymize`：`scanner_config["vault"] = vault`（L116-117）——注入 `create_app` 创建的共享 Vault（第 5 节）。
- 强制 ONNX 列表（L119-129）：`Anonymize`、`BanCode`、`BanTopics`、`Code`、`Gibberish`、`Language`、`PromptInjection`、`Toxicity` 共 8 个——无条件设 `scanner_config["use_onnx"] = True`（覆盖 YAML 中可能的 `use_onnx: false`）。`BanCompetitors` 不在列表内，保持默认 `False`。
- 模型配置分支（L131-165）：
  - `Anonymize`：`_configure_model(DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"], scanner_config)`，再 `scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF`——修改的是模块级 NER 配置里的共享 `Model` 对象，并把整个配置 dict 传给 Anonymize；
  - `BanCode` → `BAN_CODE_MODEL`；`BanTopics` → `BAN_TOPICS_MODEL`；`BanCompetitors` → `BAN_COMPETITORS_MODEL`；`Code` → `CODE_MODEL`；`Gibberish` → `GIBBERISH_MODEL`；`Language` → `LANGUAGE_MODEL`；`PromptInjection` → `PROMPT_INJECTION_MODEL`；`Toxicity` → `TOXICITY_MODEL`（每个分支都是先 `_configure_model` 再 `scanner_config["model"] = MODEL`）。
- 最后 `return input_scanners.get_scanner_by_name(scanner_name, scanner_config)`（L167）：未知名称由工厂抛 `ValueError`。
- 未进入模型映射的输入扫描器（BanSubstrings、InvisibleText、Regex、Secrets、Sentiment、TokenLimit）只把 params 直接交给工厂；若给它们配置 `model_max_length`、`model_batch_size` 等键，会被 `**scanner_config` 当作构造参数传入并触发 `TypeError`（YAML 默认未这样配置）。
- 与输出侧共享同一批模型常量（`BAN_CODE_MODEL`、`BAN_TOPICS_MODEL`、`LANGUAGE_MODEL`、`TOXICITY_MODEL`、`GIBBERISH_MODEL`、`CODE_MODEL` 等），且输入侧先加载（`create_app` 先调用输入工厂闭包再输出闭包；lazy_load 时先到先加载），输入侧对共享模型常量的配置会被之后输出侧同模型扫描器的配置覆盖或继承（第 14 节）。
- `DEBERTA_AI4PRIVACY_v2_CONF` 是 `Sensitive` 也会使用的同一个模块级 dict（输出侧 L243-245），因此输入 Anonymize 对它的 `_configure_model` 修改同样影响输出 Sensitive。

## 16. `app/scanner.py` `_get_output_scanner`：Vault 注入、ONNX 列表与共享模型复用

原文件 `llm_guard_api/app/scanner.py` L170-251：

```python
def _get_output_scanner(
    scanner_name: str,
    scanner_config: Optional[Dict],
    *,
    vault: Vault,
):
    if scanner_config is None:
        scanner_config = {}

    if scanner_name == "Deanonymize":
        scanner_config["vault"] = vault

    if scanner_name in [
        "BanCode",
        "BanTopics",
        "Bias",
        "Code",
        "Language",
        "LanguageSame",
        "MaliciousURLs",
        "NoRefusal",
        "FactualConsistency",
        "Gibberish",
        "Relevance",
        "Sensitive",
        "Toxicity",
    ]:
        scanner_config["use_onnx"] = True

    if scanner_name == "BanCode":
        _configure_model(BAN_CODE_MODEL, scanner_config)
        scanner_config["model"] = BAN_CODE_MODEL

    if scanner_name == "BanCompetitors":
        _configure_model(BAN_COMPETITORS_MODEL, scanner_config)
        scanner_config["model"] = BAN_COMPETITORS_MODEL

    if scanner_name == "BanTopics" or scanner_name == "FactualConsistency":
        _configure_model(BAN_TOPICS_MODEL, scanner_config)
        scanner_config["model"] = BAN_TOPICS_MODEL

    if scanner_name == "Bias":
        _configure_model(BIAS_MODEL, scanner_config)
        scanner_config["model"] = BIAS_MODEL

    if scanner_name == "Code":
        _configure_model(CODE_MODEL, scanner_config)
        scanner_config["model"] = CODE_MODEL

    if scanner_name == "Language":
        _configure_model(LANGUAGE_MODEL, scanner_config)
        scanner_config["model"] = LANGUAGE_MODEL

    if scanner_name == "LanguageSame":
        _configure_model(LANGUAGE_MODEL, scanner_config)
        scanner_config["model"] = LANGUAGE_MODEL

    if scanner_name == "MaliciousURLs":
        _configure_model(MALICIOUS_URLS_MODEL, scanner_config)
        scanner_config["model"] = MALICIOUS_URLS_MODEL

    if scanner_name == "NoRefusal":
        _configure_model(NO_REFUSAL_MODEL, scanner_config)
        scanner_config["model"] = NO_REFUSAL_MODEL

    if scanner_name == "Gibberish":
        _configure_model(GIBBERISH_MODEL, scanner_config)
        scanner_config["model"] = GIBBERISH_MODEL

    if scanner_name == "Relevance":
        _configure_model(RELEVANCE_MODEL, scanner_config)
        scanner_config["model"] = RELEVANCE_MODEL

    if scanner_name == "Sensitive":
        _configure_model(DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"], scanner_config)
        scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF

    if scanner_name == "Toxicity":
        _configure_model(TOXICITY_MODEL, scanner_config)
        scanner_config["model"] = TOXICITY_MODEL

    return output_scanners.get_scanner_by_name(scanner_name, scanner_config)
```

注释：

- `scanner_config` 为 `None` 时置 `{}`（L176-177）。
- `Deanonymize`：`scanner_config["vault"] = vault`（L179-180）——与输入 `Anonymize` 注入同一个 Vault 对象（第 5 节），这是回填链路能工作的前提，也是跨请求/跨 worker 共享风险的来源。
- 强制 ONNX 列表（L182-197）共 13 个：`BanCode`、`BanTopics`、`Bias`、`Code`、`Language`、`LanguageSame`、`MaliciousURLs`、`NoRefusal`、`FactualConsistency`、`Gibberish`、`Relevance`、`Sensitive`、`Toxicity`——统一设 `scanner_config["use_onnx"] = True`。不在列表中的输出扫描器：BanCompetitors、BanSubstrings、Deanonymize、JSON、ReadingTime、Regex、Sentiment、URLReachability、NoRefusalLight。
- 模型配置分支（L199-249）：
  - `BanCode` → `BAN_CODE_MODEL`；`BanCompetitors` → `BAN_COMPETITORS_MODEL`；**`BanTopics` 或 `FactualConsistency` 都 → `BAN_TOPICS_MODEL`**（L207-209）——`FactualConsistency` 复用 zero-shot 主题模型的常量，与它自己模块内默认的 `MODEL_DEBERTA_BASE_V2` 是同一对象（`factual_consistency.py` L5 引入了 `input_scanners.ban_topics.MODEL_DEBERTA_BASE_V2`）；
  - `Bias` → `BIAS_MODEL`；`Code` → `CODE_MODEL`；`Language` → `LANGUAGE_MODEL`；`LanguageSame` → `LANGUAGE_MODEL`（与 Language 共享）；`MaliciousURLs` → `MALICIOUS_URLS_MODEL`；`NoRefusal` → `NO_REFUSAL_MODEL`；`Gibberish` → `GIBBERISH_MODEL`；
  - `Relevance` → `RELEVANCE_MODEL`：模块顶部 L25 `from llm_guard.output_scanners.relevance import MODEL_EN_BGE_SMALL as RELEVANCE_MODEL`，因此 API 实际给 Relevance 注入 **BGE small**（覆盖类默认的 `MODEL_EN_BGE_BASE`）；
  - `Sensitive` → `_configure_model(DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"], scanner_config)` 且 `scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF`（与输入 Anonymize 共享同一 NER 配置 dict 与 `DEFAULT_MODEL` 对象）；
  - `Toxicity` → `TOXICITY_MODEL`。
- 其余输出扫描器没有模型分支：`BanSubstrings`、`JSON`、`ReadingTime`、`Regex`、`Sentiment`、`URLReachability`、`NoRefusalLight` 直接按 params 构造；`Sentiment` 内部使用 NLTK VADER，不需要模型常量。
- 返回 `output_scanners.get_scanner_by_name(scanner_name, scanner_config)`（L251）。
- 与输入侧同名的模型常量是同一个模块级对象：`BAN_CODE_MODEL`、`BAN_TOPICS_MODEL`、`LANGUAGE_MODEL`、`TOXICITY_MODEL`、`GIBBERISH_MODEL`、`CODE_MODEL`、`BAN_COMPETITORS_MODEL` 在输入与输出配置中都会被 `_configure_model` 改写，**后执行者覆盖前者**；YAML 中两侧都写了 `model_max_length: 256` 的那些扫描器恰好一致，但 `Code`（被注释未启用）与 `BanCompetitors`（无 `model_max_length`）等会继承/覆盖不同值。

## 17. `app/scanner.py` `InputIsInvalid` 与 `/scan/*` 的单扫描器执行函数

原文件 `llm_guard_api/app/scanner.py` L254-311：

```python
class InputIsInvalid(Exception):
    def __init__(self, scanner_name: str, input: str, risk_score: float):
        self.scanner_name = scanner_name
        self.input = input
        self.risk_score = risk_score

    def __str__(self):
        return f"Input is invalid based on {self.scanner_name}: {self.input} (risk score: {self.risk_score})"


def scan_prompt(scanner: InputScanner, prompt: str) -> (str, float):
    start_time_scanner = time.time()
    sanitized_prompt, is_valid, risk_score = scanner.scan(prompt)
    elapsed_time_scanner = time.time() - start_time_scanner

    scanner_name = type(scanner).__name__
    LOGGER.debug(
        "Input scanner completed",
        scanner=scanner_name,
        is_valid=is_valid,
        elapsed_time_seconds=round(elapsed_time_scanner, 2),
    )

    scanners_valid_counter.add(1, {"source": "input", "valid": is_valid, "scanner": scanner_name})

    if not is_valid:
        raise InputIsInvalid(scanner_name, prompt, risk_score)

    return type(scanner).__name__, risk_score


async def ascan_prompt(scanner: InputScanner, prompt: str) -> (str, float):
    return await asyncio.to_thread(scan_prompt, scanner, prompt)


def scan_output(scanner: OutputScanner, prompt: str, output: str) -> (str, float):
    start_time_scanner = time.time()
    sanitized_output, is_valid, risk_score = scanner.scan(prompt, output)
    elapsed_time_scanner = time.time() - start_time_scanner

    scanner_name = type(scanner).__name__
    LOGGER.debug(
        "Output scanner completed",
        scanner=scanner_name,
        is_valid=is_valid,
        elapsed_time_seconds=round(elapsed_time_scanner, 6),
    )

    scanners_valid_counter.add(1, {"source": "output", "valid": is_valid, "scanner": scanner_name})

    if not is_valid:
        raise InputIsInvalid(scanner_name, output, risk_score)

    return type(scanner).__name__, risk_score


async def ascan_output(scanner: OutputScanner, prompt: str, output: str) -> (str, float):
    return await asyncio.to_thread(scan_output, scanner, prompt, output)
```

注释：

- `InputIsInvalid(Exception)`（L254-261）：字段 `scanner_name`、`input`、`risk_score`；`__str__` 返回 `f"Input is invalid based on {self.scanner_name}: {self.input} (risk score: {self.risk_score})"`——**`__str__` 会把被扫描的全文 `input`（提示或输出）拼进异常文本**；若该异常对象被日志格式化、打印或成为未处理异常的 traceback，会泄露完整内容。`app.py` 的 except 分支只读取属性而不打印异常对象本身（第 10、11 节），所以正常路径不会记录 `input`，但任何使用 `str(exc)` 的调试/日志路径都会。
- `scan_prompt(scanner, prompt)`（L264-282，模块内函数，与 `llm_guard.scan_prompt` 同名但不同实现）：
  - 计时 → `sanitized_prompt, is_valid, risk_score = scanner.scan(prompt)`；
  - DEBUG "Input scanner completed" 记录 `scanner=type(scanner).__name__`、`is_valid`、`elapsed_time_seconds=round(..., 2)`；
  - `scanners_valid_counter.add(1, {"source": "input", "valid": is_valid, "scanner": scanner_name})`（L277）；
  - `if not is_valid: raise InputIsInvalid(scanner_name, prompt, risk_score)`（L279-280）——**任一扫描器判无效就抛异常**，正是 `app.py` `/scan/prompt` 里 `gather(return_exceptions=True)` 收集的 `InputIsInvalid` 来源；
  - 有效时返回 `(type(scanner).__name__, risk_score)`（L282）。
- `ascan_prompt(scanner, prompt)`（L285-286）：`return await asyncio.to_thread(scan_prompt, scanner, prompt)`——把同步 CPU/IO 扫描放进默认线程池执行，避免阻塞事件循环；默认线程池大小受 `asyncio` 默认执行器限制，没有为扫描器设置独立并发上限。
- `scan_output(scanner, prompt, output)`（L289-307）：`sanitized_output, is_valid, risk_score = scanner.scan(prompt, output)`；DEBUG "Output scanner completed"（elapsed round 6，与输入侧 round 2 不一致的小细节）；计数器 `source="output"`；`if not is_valid: raise InputIsInvalid(scanner_name, output, risk_score)`（L304-305，`input` 字段是**输出文本**）；有效时返回 `(type(scanner).__name__, risk_score)`。
- `ascan_output(scanner, prompt, output)`（L310-311）：`await asyncio.to_thread(scan_output, scanner, prompt, output)`。
- 两个函数对 `sanitized_*` 变量都不使用（只返回名字与分数），所以 `/scan/*` 端点中扫描器的文本改写全部被丢弃；每个扫描器都在**原始 input** 上独立运行（不串行传递净化结果）。
- 计数器双路径：`/analyze/*` 在 `app.py` 路由层遍历 `results_valid` 计数；`/scan/*` 在 `scan_prompt`/`scan_output` 中按每次扫描计数——若扫描器因 `scan_fail_fast=True` 被取消/未执行完成，`/analyze/*` 不会为未执行扫描器计数，而 `/scan/*` 只为实际跑完 `scanner.scan` 的扫描器计数。

## 18. `entrypoint.sh`：uvicorn 单进程默认、信任所有代理头与 `CONFIG_FILE` 传递

原文件 `llm_guard_api/entrypoint.sh` L1-7：

```bash
#!/bin/bash

APP_WORKERS=${APP_WORKERS:-1}
CONFIG_FILE=${CONFIG_FILE:-./config/scanners.yml}

# Uvicorn with workers
uvicorn app.app:create_app --host=0.0.0.0 --port=8000 --workers="$APP_WORKERS" --forwarded-allow-ips="*" --proxy-headers --timeout-keep-alive="2"
```

注释：

- L1 `#!/bin/bash`；L3 `APP_WORKERS=${APP_WORKERS:-1}`——默认单 worker；L4 `CONFIG_FILE=${CONFIG_FILE:-./config/scanners.yml}`——默认相对当前工作目录的 `./config/scanners.yml`。
- 环境变量传递细节（bash 语义）：若 `CONFIG_FILE` 是从容器环境传入的，它仍是已导出变量；若未传入、由 L4 赋默认值，则该 shell 变量**没有 export**，uvicorn 子进程通过 `os.getenv("CONFIG_FILE", "./config/scanners.yml")` 读到的是应用内的同名默认路径（恰好一致）；`APP_WORKERS` 只在 L7 作为命令行参数展开，不依赖导出。
- L7 启动命令：`uvicorn app.app:create_app --host=0.0.0.0 --port=8000 --workers="$APP_WORKERS" --forwarded-allow-ips="*" --proxy-headers --timeout-keep-alive="2"`。
  - `--host=0.0.0.0`：监听所有网卡；
  - `--workers="$APP_WORKERS"`：多 worker 时每个进程独立执行 `create_app()` → 每个进程各自加载全部模型（内存占用随 worker 数倍增）并各自创建独立的 `Vault()`（第 5 节）→ `/analyze/prompt` 写入的占位符在后续 `/analyze/output` 落到其他 worker 时无法回填（`Deanonymize` 的 Vault 为空，只记 WARNING 并原样返回）；同时每个 worker 独立计数器/指标需按进程聚合；
  - `--forwarded-allow-ips="*"` 与 `--proxy-headers`：信任来自任意 IP 的 `X-Forwarded-For`/`X-Forwarded-Proto`/`X-Forwarded-Host` 等代理头并据此改写客户端地址与协议；若服务直接暴露或前置代理未做头清洗，客户端可伪造来源 IP，影响第 8 节的 `get_remote_address` 限流 key，也影响依赖客户端地址的访问控制；`--proxy-headers` 只在 `--forwarded-allow-ips` 允许的来源上生效，此处允许所有来源；
  - `--timeout-keep-alive="2"`：keep-alive 连接保持 2 秒；
  - 未设置 `--limit-max-requests`/`--graceful-timeout` 等；未显式加 `--factory`，uvicorn 对 `app.app:create_app` 这一函数属性的调用/包装方式属于 uvicorn 运行时行为，本文未执行验证。
- `Dockerfile`（未节选）：基于 `python:3.12-slim`、以非 root 用户运行、`pip install ".[cpu]"`、预下载 `en_core_web_sm`（未下载 `zh_core_web_sm`，与 03 注释第 15 节 Anonymize 的 `ALL_SUPPORTED_LANGUAGES` 触发下载相关）、`EXPOSE 8000`、无 `HEALTHCHECK` 指令（机制文第 13 章）。
- `docker-compose.yml`（未节选）默认单实例环境变量透传方式见归档原文。

## 未覆盖范围与复验方法

未覆盖：`app/app.py` L333-393 的 `/analyze/prompt` 端点（第 11 节注释对照说明，未单独节选）；`app/util.py` 的 `configure_logger` 与资源利用率函数；`app/otel.py` L1-64 的追踪/指标配置细节（仅在注释中提到 `xray` 分支与 `None` 早退、`instrument_app` 排除路径）；`llm_guard_api/Dockerfile`、`docker-compose.yml`、`pyproject.toml`、`README.md`、`app/version.py`；`app/schemas.py` 只作为依赖模型引用（`schemas.py` L1-40 未节选，字段见第 9、11 节注释）；`docs/api/overview.md` 中 `CACHE_MAX_SIZE/CACHE_TTL/APP_PORT` 等无代码实现的配置项只在机制文说明；所有端点、认证、限流、超时的实际运行行为未执行验证，均属静态阅读结论。以上均可在[上游原文/README.md](../上游原文/README.md)对应文件直接查阅。

复验方法：在 `上游原文/` 目录下按 `SHA256SUMS.txt` 逐项核对归档文件哈希（例如 `sha256sum -c SHA256SUMS.txt`，或使用 Python `hashlib.sha256` 逐行比对）；打开 `上游原文/LLM-Guard-v0.3.16/llm_guard_api/config/scanners.yml`、`llm_guard_api/app/app.py`、`llm_guard_api/app/config.py`、`llm_guard_api/app/scanner.py`、`llm_guard_api/entrypoint.sh`，按各节标注的行号范围逐行对照代码块；如怀疑行号漂移，可核对克隆目录 `git -C <克隆目录> rev-parse HEAD` 是否为 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`。未运行任何 Python 代码、FastAPI 服务或测试。
