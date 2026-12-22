# 拆解注释 03：ext_authz 检查请求、响应与失败策略

本篇围绕 Envoy `v1.40.2` 的外部授权过滤器 ext_authz，覆盖配置项与 proto 语义、过滤器配置构造、检查请求的发起与缓冲、OK/Denied/Error 三类结果的响应变更与失败策略、gRPC 与 HTTP 两种授权服务适配器，以及 CheckRequest 的字段构造，节选 28 处上游原文并逐段说明。所有行号均对应固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`（标签 `v1.40.2`，提交日期 2026-10-27）的 `envoy-v1.40.2/` 根相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Envoy，未运行任何授权请求、代理或测试，结论未执行、未实测。

## 一、ext_authz 配置与外部授权 API

### 1. ext_authz 核心开关、失败策略与变更校验

原文件 `api/envoy/extensions/filters/http/ext_authz/v3/ext_authz.proto` L55-143：
```protobuf

  // Changes the filter's behavior on errors:
  //
  // * When set to ``true``, the filter will ``accept`` the client request even if communication with
  //   the authorization service has failed, or if the authorization service has returned an HTTP 5xx
  //   error.
  //
  // * When set to ``false``, the filter will ``reject`` client requests and return ``Forbidden``
  //   if communication with the authorization service has failed, or if the authorization service
  //   has returned an HTTP 5xx error.
  //
  // Errors can always be tracked in the :ref:`stats <config_http_filters_ext_authz_stats>`.
  //
  // Defaults to ``false``.
  bool failure_mode_allow = 2;

  // When ``failure_mode_allow`` and ``failure_mode_allow_header_add`` are both set to ``true``,
  // ``x-envoy-auth-failure-mode-allowed: true`` will be added to request headers if the communication
  // with the authorization service has failed, or if the authorization service has returned a
  // HTTP 5xx error.
  bool failure_mode_allow_header_add = 19;

  // Enables the filter to buffer the client request body and send it within the authorization request.
  // The ``x-envoy-auth-partial-body: false|true`` metadata header will be added to the authorization
  // request indicating whether the body data is partial.
  BufferSettings with_request_body = 5;

  // Clears the route cache in order to allow the external authorization service to correctly affect
  // routing decisions. The filter clears all cached routes when all of the following holds:
  //
  // * This field is set to ``true``.
  // * The status returned from the authorization service is an HTTP 200 or gRPC 0.
  // * At least one ``authorization response header`` is added to the client request, or is used to
  //   alter another client request header.
  //
  // Defaults to ``false``.
  //
  // .. attention::
  //
  //   Enabling this option can cause Envoy to recompute route matching after earlier HTTP filters
  //   have already processed the request. This can be security-sensitive when route-dependent
  //   authorization filters, such as the RBAC filter, run before ext_authz.
  //
  //   Operators should avoid enabling this option for authorization services that are not fully
  //   trusted to influence routing. When possible, filters that mutate route-matching inputs and
  //   clear the route cache should run before route-dependent authorization filters. Operators can
  //   also use decoder_header_mutation_rules to restrict sensitive request header mutations.
  bool clear_route_cache = 6;

  // A list of the request header names the routes match on. When this list is not empty and
  // ``clear_route_cache`` is ``true``, an ``OK`` response clears the route cache only when it sets,
  // appends, or removes one of these headers, or mutates a query parameter, rather than on any request
  // mutation. This avoids re-resolving the route when the response only touches headers that no route
  // matches on.
  //
  // If not specified, the route cache is cleared whenever an ``OK`` response sets, appends, or removes
  // any request header, or mutates a query parameter.
  //
  // .. attention::
  //
  //   List every request header the routes match on. A route that matches on a header omitted here is
  //   not re-resolved when the authorization service mutates that header, which can route the request
  //   as if the mutation had not happened.
  repeated string clear_route_cache_headers = 34 [(validate.rules).repeated = {
    items {string {min_len: 1 well_known_regex: HTTP_HEADER_NAME strict: false}}
  }];

  // Sets the HTTP status that is returned to the client when the authorization server returns an error
  // or cannot be reached.
  //
  // The default status is ``HTTP 403 Forbidden``.
  type.v3.HttpStatus status_on_error = 7;

  // When set to ``true``, the filter will check the :ref:`ext_authz response
  // <envoy_v3_api_msg_service.auth.v3.CheckResponse>` for invalid header and
  // query parameter mutations. If the response is invalid, the filter will send a local reply
  // to the downstream request with status ``HTTP 500 Internal Server Error``.
  //
  // .. note::
  //   Both ``headers_to_remove`` and ``query_parameters_to_remove`` are validated, but invalid elements in
  //   those fields should not affect any headers and thus will not cause the filter to send a local reply.
  //
  // When set to ``false``, any invalid mutations will be visible to the rest of Envoy and may cause
  // unexpected behavior.
  //
  // If you are using ext_authz with an untrusted ext_authz server, you should set this to ``true``.
  //
  // Defaults to ``false``.
  bool validate_mutations = 24;
```

此段列出过滤器总开关与基础行为配置：`failure_mode_allow`（默认 false，即授权服务不可用时默认拒绝）、`failure_mode_allow_header_add`（默认 false）、`shadow_mode`（默认 false，仅观测不拒绝）、`clear_route_cache` 与白名单 `clear_route_cache_headers`、`status_on_error`（默认 403）、`validate_mutations`（默认 false）。注释特别提示：若最后一个过滤器之后没有对可变 header 做转义或白名单，`clear_route_cache` 可能让后续过滤器基于被授权的旧路由执行；不受信任的外部授权服务应开启 `validate_mutations`。

### 2. 观测、影子模式、错误响应上限与客户端 span 配置

原文件 `api/envoy/extensions/filters/http/ext_authz/v3/ext_authz.proto` L360-424：
```protobuf
  //   Stats are ONLY added to filter state if a check request is actually made to an ext_authz service.
  //
  // If this is ``false`` the filter will not emit stats, but filter_metadata will still be respected if
  // it has a value.
  //
  // Field ``latency_us`` is exposed for CEL and logging when using gRPC or HTTP service.
  // Fields ``bytesSent`` and ``bytesReceived`` are exposed for CEL and logging only when using gRPC service.
  bool emit_filter_state_stats = 29;

  // Sets the maximum size (in bytes) of the response body that the filter will send downstream
  // when a request is denied by the external authorization service.
  //
  // If the authorization server returns a response body larger than this configured limit,
  // the body will be truncated to ``max_denied_response_body_bytes`` before being sent to the
  // downstream client.
  //
  // If this field is not set or is set to 0, no truncation will occur, and the entire
  // denied response body will be forwarded.
  uint32 max_denied_response_body_bytes = 30;

  // When set to ``true``, the filter will enforce the response header map's count and size limits
  // by sending a local reply when those limits are violated.
  //
  // When set to ``false``, the filter will ignore the response header map's limits and add / set
  // all response headers as specified by the external authorization service.
  //
  // Recommendation: enable if the external authorization service is not trusted. Otherwise, leave
  // it ``false``.
  //
  // Defaults to ``false``.
  bool enforce_response_header_limits = 31;

  // When set to ``true``, the filter operates in shadow mode. In shadow mode the
  // filter still calls the external authorization service and processes the response,
  // but never terminates the request. Instead of sending a local reply on a denied or
  // error response, the filter writes the authorization decision (engine result, status
  // code, response headers) into the request's
  // :ref:`FilterState <arch_overview_data_sharing_between_filters>` as a
  // :ref:`ShadowDecision
  // <envoy_v3_api_msg_extensions.filters.http.ext_authz.v3.ShadowDecision>` object so
  // that subsequent filters can read and optionally enforce it.
  //
  // The FilterState key is the filter's configured ``name`` in the filter chain with a
  // ``.shadow`` suffix (``envoy.filters.http.ext_authz.shadow`` by default). Multiple ext_authz
  // filters in the same chain must already have distinct names and therefore write to distinct
  // keys automatically.
  //
  // The auth server's denied-response body is intentionally **not** carried on the
  // ShadowDecision: bodies can be arbitrarily large and no downstream consumer in the
  // shadow-comparison flow needs them. A consumer that wants to reproduce the auth
  // server's full denied response must read it from its own source of truth rather
  // than replaying it from FilterState.
  //
  // Header and query-parameter mutations from an OK response are still applied to the
  // request as usual.
  //
  // Defaults to ``false``.
  bool shadow_mode = 32;

  // Whether to emit client-side spans for external authorization requests (e.g. gRPC or HTTP calls).
  // When set to false, client-side egress spans will not be emitted/exported to trace collectors,
  // but trace context (e.g. ``traceparent``) will still be propagated to the authorization server.
  //
  // If unset, defaults to ``true``.
  google.protobuf.BoolValue emit_client_span = 33;
```

此段定义 `emit_filter_state_stats`、`max_denied_response_body_bytes`（0 表示不截断）、`enforce_response_header_limits`（默认 false）、`shadow_mode` 的 FilterState 键 `<filterConfigName>.shadow` 以及不携带 body 的限制，还有 `emit_client_span`（默认 true）。影子模式把授权结果写入 FilterState 供日志或后续过滤器观测，但不会阻断请求；响应头上限开关则决定授权服务返回大量头时是否截断并计数。

### 3. 请求体缓冲配置

原文件 `api/envoy/extensions/filters/http/ext_authz/v3/ext_authz.proto` L458-492：
```protobuf
// Configuration for buffering the request data.
message BufferSettings {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.config.filter.http.ext_authz.v2.BufferSettings";

  // Sets the maximum size of a message body that the filter will hold in memory. Envoy will return
  // ``HTTP 413`` and will *not* initiate the authorization process when the buffer reaches the size
  // set in this field.
  //
  // .. note::
  //   This setting will have precedence over :ref:`failure_mode_allow
  //   <envoy_v3_api_field_extensions.filters.http.ext_authz.v3.ExtAuthz.failure_mode_allow>`.
  uint32 max_request_bytes = 1 [(validate.rules).uint32 = {gt: 0}];

  // When this field is ``true``, Envoy will buffer the message until ``max_request_bytes`` is reached.
  // The authorization request will be dispatched and no 413 HTTP error will be returned by the
  // filter.
  //
  // Defaults to ``false``.
  bool allow_partial_message = 2;

  // If ``true``, the body sent to the external authorization service is set as raw bytes and populates
  // :ref:`raw_body<envoy_v3_api_field_service.auth.v3.AttributeContext.HttpRequest.raw_body>`
  // in the HTTP request attribute context. Otherwise, :ref:`body
  // <envoy_v3_api_field_service.auth.v3.AttributeContext.HttpRequest.body>` will be populated
  // with a UTF-8 string request body.
  //
  // This field only affects configurations using a :ref:`grpc_service
  // <envoy_v3_api_field_extensions.filters.http.ext_authz.v3.ExtAuthz.grpc_service>`. In configurations that use
  // an :ref:`http_service <envoy_v3_api_field_extensions.filters.http.ext_authz.v3.ExtAuthz.http_service>`, this
  // has no effect.
  //
  // Defaults to ``false``.
  bool pack_as_bytes = 3;
}
```

`BufferSettings` 定义 `max_request_bytes`、`allow_partial_message`（默认 false）与 `pack_as_bytes`（默认 false，仅 gRPC 服务生效）。当请求体超过 `max_request_bytes` 且不允许部分消息时，过滤器返回 413，该限制优先于 `failure_mode_allow`；允许部分消息时只发送截断后的消息并设置 `x-envoy-auth-partial-body`。`pack_as_bytes` 为 true 时请求体以原始字节放入 `raw_body`，否则按 UTF-8 处理并可能做替换。

### 4. HTTP 授权服务响应允许的头与元数据提取

原文件 `api/envoy/extensions/filters/http/ext_authz/v3/ext_authz.proto` L588-630：
```protobuf
message AuthorizationResponse {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.config.filter.http.ext_authz.v2.AuthorizationResponse";

  // When this list is set, authorization
  // response headers that have a correspondent match will be added to the original client request.
  //
  // .. note::
  //   Existing headers will be overridden.
  type.matcher.v3.ListStringMatcher allowed_upstream_headers = 1;

  // When this list is set, authorization
  // response headers that have a correspondent match will be added to the original client request.
  //
  // .. note::
  //   Existing headers will be appended.
  type.matcher.v3.ListStringMatcher allowed_upstream_headers_to_append = 3;

  // When this list is set, authorization
  // response headers that have a correspondent match will be added to the client's response.
  // When a header is included in this list, ``Path``, ``Status``, ``Content-Length``, ``WWW-Authenticate`` and
  // ``Location`` are automatically added.
  //
  // .. note::
  //   When this list is *not* set, all the authorization response headers, except
  //   ``Authority (Host)``, will be in the response to the client.
  type.matcher.v3.ListStringMatcher allowed_client_headers = 2;

  // When this list is set, authorization
  // response headers that have a correspondent match will be added to the client's response when
  // the authorization response itself is successful, i.e. not failed or denied. When this list is
  // *not* set, no additional headers will be added to the client's response on success.
  type.matcher.v3.ListStringMatcher allowed_client_headers_on_success = 4;

  // When this list is set, authorization
  // response headers that have a correspondent match will be emitted as dynamic metadata to be consumed
  // by the next filter. This metadata lives in a namespace specified by the canonical name of extension filter
  // that requires it:
  //
  // - :ref:`envoy.filters.http.ext_authz <config_http_filters_ext_authz_dynamic_metadata>` for HTTP filter.
  // - :ref:`envoy.filters.network.ext_authz <config_network_filters_ext_authz_dynamic_metadata>` for network filter.
  type.matcher.v3.ListStringMatcher dynamic_metadata_from_headers = 5;
}
```

此段说明 HTTP 授权响应的匹配器：`allowed_upstream_headers` 指定放行时回写到上游请求的头，`allowed_upstream_headers_to_append` 追加同名头；`allowed_client_headers` 控制拒绝响应中回写给客户端的头，列表非空时自动加入 Path、Status、Content-Length、WWW-Authenticate 与 Location，列表为空时除 Host 外全部允许；成功时可用 `allowed_client_headers_on_success` 单独控制，`dynamic_metadata_from_headers` 从响应头提取动态元数据。

### 5. 外部授权 API：`DeniedHttpResponse`

原文件 `api/envoy/service/auth/v3/external_auth.proto` L43-62：
```protobuf
// HTTP attributes for a denied response.
message DeniedHttpResponse {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.service.auth.v2.DeniedHttpResponse";

  // This field allows the authorization service to send an HTTP response status code to the
  // downstream client. If not set, Envoy sends ``403 Forbidden`` HTTP status code by default.
  type.v3.HttpStatus status = 1;

  // This field allows the authorization service to send HTTP response headers
  // to the downstream client. Note that the :ref:`append field in HeaderValueOption <envoy_v3_api_field_config.core.v3.HeaderValueOption.append>` defaults to
  // false when used in this message.
  // The :ref:`keep_empty_value field in HeaderValueOption <envoy_v3_api_field_config.core.v3.HeaderValueOption.keep_empty_value>`
  // is not supported.
  repeated config.core.v3.HeaderValueOption headers = 2;

  // This field allows the authorization service to send a response body data
  // to the downstream client.
  string body = 3;
}
```

`DeniedHttpResponse` 描述拒绝时返回给客户端的响应：`status` 默认 403，`headers` 为回写到客户端的头（`append` 默认 false，为 true 时追加而非覆盖），`body` 为响应体。该结构同时被 CheckResponse 的 `denied_response` 与 `error_response` 复用，区别在于前者是明确的授权拒绝，后者表示授权服务自身错误路径。

### 6. 外部授权 API：`OkHttpResponse` 的请求与响应变更

原文件 `api/envoy/service/auth/v3/external_auth.proto` L64-120：
```protobuf
// HTTP attributes for an OK response.
// [#next-free-field: 9]
message OkHttpResponse {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.service.auth.v2.OkHttpResponse";

  // HTTP entity headers in addition to the original request headers. This allows the authorization
  // service to append, to add or to override headers from the original request before
  // dispatching it to the upstream. Note that the :ref:`append field in HeaderValueOption <envoy_v3_api_field_config.core.v3.HeaderValueOption.append>` defaults to
  // false when used in this message. By setting the ``append`` field to ``true``,
  // the filter will append the correspondent header value to the matched request header.
  // By leaving ``append`` as false, the filter will either add a new header, or override an existing
  // one if there is a match.
  // The :ref:`keep_empty_value field in HeaderValueOption <envoy_v3_api_field_config.core.v3.HeaderValueOption.keep_empty_value>`
  // is not supported.
  repeated config.core.v3.HeaderValueOption headers = 2;

  // HTTP entity headers to remove from the original request before dispatching
  // it to the upstream. This allows the authorization service to act on auth
  // related headers (like ``Authorization``), process them, and consume them.
  // Under this model, the upstream will either receive the request (if it's
  // authorized) or not receive it (if it's not), but will not see headers
  // containing authorization credentials.
  //
  // Pseudo headers (such as ``:authority``, ``:method``, ``:path`` etc), as well as
  // the header ``Host``, may not be removed as that would make the request
  // malformed. If mentioned in ``headers_to_remove`` these special headers will
  // be ignored.
  //
  // When using the HTTP service this must instead be set by the HTTP
  // authorization service as a comma separated list like so:
  // ``x-envoy-auth-headers-to-remove: one-auth-header, another-auth-header``.
  repeated string headers_to_remove = 5;

  // This field has been deprecated in favor of :ref:`CheckResponse.dynamic_metadata
  // <envoy_v3_api_field_service.auth.v3.CheckResponse.dynamic_metadata>`. Until it is removed,
  // setting this field overrides :ref:`CheckResponse.dynamic_metadata
  // <envoy_v3_api_field_service.auth.v3.CheckResponse.dynamic_metadata>`.
  google.protobuf.Struct dynamic_metadata = 3
      [deprecated = true, (envoy.annotations.deprecated_at_minor_version) = "3.0"];

  // This field allows the authorization service to send HTTP response headers
  // to the downstream client on success. Note that the :ref:`append field in HeaderValueOption <envoy_v3_api_field_config.core.v3.HeaderValueOption.append>`
  // defaults to false when used in this message.
  // The :ref:`keep_empty_value field in HeaderValueOption <envoy_v3_api_field_config.core.v3.HeaderValueOption.keep_empty_value>`
  // is not supported.
  repeated config.core.v3.HeaderValueOption response_headers_to_add = 6;

  // This field allows the authorization service to set (and overwrite) query
  // string parameters on the original request before it is sent upstream.
  repeated config.core.v3.QueryParameter query_parameters_to_set = 7;

  // This field allows the authorization service to specify which query parameters
  // should be removed from the original request before it is sent upstream. Each
  // element in this list is a case-sensitive query parameter name to be removed.
  repeated string query_parameters_to_remove = 8;
}
```

`OkHttpResponse` 描述放行时对请求和响应的变更：`headers` 可改请求头，`headers_to_remove` 不允许伪头与 Host；`response_headers_to_add` 用 `append`、`append_action` 描述向客户端响应添加头的四种动作；`query_parameters_to_set` 与 `query_parameters_to_remove` 改写查询参数，移除按大小写敏感匹配；内层 `dynamic_metadata` 若存在会覆盖 CheckResponse 外层的元数据。

### 7. 外部授权 API：`CheckResponse` 的三种结果

原文件 `api/envoy/service/auth/v3/external_auth.proto` L122-163：
```protobuf
// Intended for gRPC and Network Authorization servers ``only``.
// [#next-free-field: 6]
message CheckResponse {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.service.auth.v2.CheckResponse";

  // Status ``OK`` allows the request. Any other status indicates the request should be denied, and
  // for HTTP filter, if not overridden by :ref:`denied HTTP response status <envoy_v3_api_field_service.auth.v3.DeniedHttpResponse.status>`
  // Envoy sends ``403 Forbidden`` HTTP status code by default.
  google.rpc.Status status = 1;

  // An message that contains HTTP response attributes. This message is
  // used when the authorization service needs to send custom responses to the
  // downstream client or, to modify/add request headers being dispatched to the upstream.
  oneof http_response {
    // Supplies http attributes for a denied response.
    DeniedHttpResponse denied_response = 2;

    // Supplies http attributes for an ok response.
    OkHttpResponse ok_response = 3;

    // Supplies http attributes for an error response. This is used when the authorization
    // service encounters an internal error and wants to return custom headers and body to the
    // downstream client. When ``error_response`` is set, the ext_authz filter increments the
    // ``ext_authz_error`` stat and respects the :ref:`failure_mode_allow
    // <envoy_v3_api_field_extensions.filters.http.ext_authz.v3.ExtAuthz.failure_mode_allow>`
    // configuration. The HTTP status code, headers, and body are taken from the
    // :ref:`DeniedHttpResponse <envoy_v3_api_msg_service.auth.v3.DeniedHttpResponse>` message.
    // If the status field is not set, Envoy sends the status code configured via
    // :ref:`status_on_error <envoy_v3_api_field_extensions.filters.http.ext_authz.v3.ExtAuthz.status_on_error>`,
    // which defaults to ``403 Forbidden``.
    DeniedHttpResponse error_response = 5;
  }

  // Optional response metadata that will be emitted as dynamic metadata to be consumed by the next
  // filter. This metadata lives in a namespace specified by the canonical name of extension filter
  // that requires it:
  //
  // - :ref:`envoy.filters.http.ext_authz <config_http_filters_ext_authz_dynamic_metadata>` for HTTP filter.
  // - :ref:`envoy.filters.network.ext_authz <config_network_filters_ext_authz_dynamic_metadata>` for network filter.
  google.protobuf.Struct dynamic_metadata = 4;
}
```

`CheckResponse` 的 `status` 为 OK 表示放行，否则表示拒绝，默认 HTTP 状态为 403；`oneof` 在 `denied_response`、`ok_response` 与 `error_response` 中选择。`error_response` 使用与 DeniedHttpResponse 相同的结构，其 `status` 未设置时采用过滤器 `status_on_error`（默认 403），并走 `ext_authz_error` 统计且受 `failure_mode_allow` 控制。外层还携带 `dynamic_metadata`。

## 二、过滤器配置构造、路由缓存与检查请求入口

### 8. 何时清除路由缓存

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L53-86：
```cpp
bool shouldClearRouteCache(const absl::flat_hash_set<std::string>& clear_headers,
                           const Filters::Common::ExtAuthz::Response& response) {
  if (!response.query_parameters_to_set.empty() || !response.query_parameters_to_remove.empty()) {
    return true;
  }
  const bool has_header_mutation = !response.headers_to_set.empty() ||
                                   !response.headers_to_append.empty() ||
                                   !response.headers_to_remove.empty();
  if (!has_header_mutation) {
    return false;
  }
  if (clear_headers.empty()) {
    return true;
  }
  const auto matches = [&clear_headers](absl::string_view name) {
    return clear_headers.contains(absl::AsciiStrToLower(name));
  };
  for (const auto& header : response.headers_to_set) {
    if (matches(header.first)) {
      return true;
    }
  }
  for (const auto& header : response.headers_to_append) {
    if (matches(header.first)) {
      return true;
    }
  }
  for (const auto& name : response.headers_to_remove) {
    if (matches(name)) {
      return true;
    }
  }
  return false;
}
```

`shouldClearRouteCache` 决定授权成功后是否触发 `clearRouteCache`：查询参数被设置或删除时恒清除；头发生变更时，若未配置 `clear_route_cache_headers` 或变更涉及白名单中的头则清除，而 `headers_to_add` 不参与。由于路由缓存可能让后续过滤器继续使用授权前选中的路由，该辅助函数与 `clear_route_cache` 配置共同形成“外部授权变更输入后是否重新选路”的边界。

### 9. `FilterConfig` 构造与默认值

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L174-280：
```cpp
FilterConfig::FilterConfig(const envoy::extensions::filters::http::ext_authz::v3::ExtAuthz& config,
                           Stats::Scope& scope, const std::string& stats_prefix,
                           Server::Configuration::ServerFactoryContext& factory_context,
                           absl::Status& creation_status)
    : allow_partial_message_(config.with_request_body().allow_partial_message()),
      failure_mode_allow_(config.failure_mode_allow()),
      failure_mode_allow_header_add_(config.failure_mode_allow_header_add()),
      shadow_mode_(config.shadow_mode()), clear_route_cache_(config.clear_route_cache()),
      clear_route_cache_headers_(lowerCasedHeaderSet(config.clear_route_cache_headers())),
      max_request_bytes_(config.with_request_body().max_request_bytes()),
      max_denied_response_body_bytes_(config.max_denied_response_body_bytes()),

      // `pack_as_bytes_` should be true when configured with the HTTP service because there is no
      // difference to where the body is written in http requests, and a value of false here will
      // cause non UTF-8 body content to be changed when it doesn't need to.
      pack_as_bytes_(config.has_http_service() || config.with_request_body().pack_as_bytes()),

      encode_raw_headers_(config.encode_raw_headers()),

      status_on_error_(toErrorCode(config.status_on_error().code())),
      validate_mutations_(config.validate_mutations()), scope_(scope),
      decoder_header_mutation_checker_(
          config.has_decoder_header_mutation_rules()
              ? std::optional<Filters::Common::MutationRules::Checker>(
                    Filters::Common::MutationRules::Checker(config.decoder_header_mutation_rules(),
                                                            factory_context.regexEngine()))
              : std::nullopt),
      enable_dynamic_metadata_ingestion_(
          PROTOBUF_GET_WRAPPED_OR_DEFAULT(config, enable_dynamic_metadata_ingestion, true)),
      runtime_(factory_context.runtime()), http_context_(factory_context.httpContext()),
      filter_metadata_(config.has_filter_metadata() ? std::optional(config.filter_metadata())
                                                    : std::nullopt),
      emit_filter_state_stats_(config.emit_filter_state_stats()),
      enforce_response_header_limits_(config.enforce_response_header_limits()),
      filter_enabled_(config.has_filter_enabled()
                          ? std::optional<Runtime::FractionalPercent>(
                                Runtime::FractionalPercent(config.filter_enabled(), runtime_))
                          : std::nullopt),
      filter_enabled_metadata_(
          config.has_filter_enabled_metadata()
              ? std::optional<Matchers::MetadataMatcher>(
                    Matchers::MetadataMatcher(config.filter_enabled_metadata(), factory_context))
              : std::nullopt),
      deny_at_disable_(config.has_deny_at_disable()
                           ? std::optional<Runtime::FeatureFlag>(
                                 Runtime::FeatureFlag(config.deny_at_disable(), runtime_))
                           : std::nullopt),
      pool_(scope_.symbolTable()),
      metadata_context_namespaces_(config.metadata_context_namespaces().begin(),
                                   config.metadata_context_namespaces().end()),
      typed_metadata_context_namespaces_(config.typed_metadata_context_namespaces().begin(),
                                         config.typed_metadata_context_namespaces().end()),
      route_metadata_context_namespaces_(config.route_metadata_context_namespaces().begin(),
                                         config.route_metadata_context_namespaces().end()),
      route_typed_metadata_context_namespaces_(
          config.route_typed_metadata_context_namespaces().begin(),
          config.route_typed_metadata_context_namespaces().end()),
      include_peer_certificate_(config.include_peer_certificate()),
      include_tls_session_(config.include_tls_session()),
      charge_cluster_response_stats_(
          PROTOBUF_GET_WRAPPED_OR_DEFAULT(config, charge_cluster_response_stats, true)),
      emit_client_span_(PROTOBUF_GET_WRAPPED_OR_DEFAULT(config, emit_client_span, true)),
      stats_(generateStats(stats_prefix, config.stat_prefix(), scope)),
      ext_authz_ok_(pool_.add(createPoolStatName(config.stat_prefix(), "ok"))),
      ext_authz_denied_(pool_.add(createPoolStatName(config.stat_prefix(), "denied"))),
      ext_authz_error_(pool_.add(createPoolStatName(config.stat_prefix(), "error"))),
      ext_authz_invalid_(pool_.add(createPoolStatName(config.stat_prefix(), "invalid"))),
      ext_authz_failure_mode_allowed_(
          pool_.add(createPoolStatName(config.stat_prefix(), "failure_mode_allowed"))) {
  auto bootstrap = factory_context.bootstrap();
  auto labels_key_it =
      bootstrap.node().metadata().fields().find(config.bootstrap_metadata_labels_key());
  if (labels_key_it != bootstrap.node().metadata().fields().end()) {
    for (const auto& labels_it : labels_key_it->second.struct_value().fields()) {
      destination_labels_[labels_it.first] = labels_it.second.string_value();
    }
  }

  if (config.has_allowed_headers() &&
      config.http_service().authorization_request().has_allowed_headers()) {
    creation_status =
        absl::InvalidArgumentError("Invalid duplicate configuration for allowed_headers.");
    return;
  }

  // An unset request_headers_matchers_ means that all client request headers are allowed through
  // to the authz server; this is to preserve backwards compatibility when introducing
  // allowlisting of request headers for gRPC authz servers. Pre-existing support is for
  // HTTP authz servers only and defaults to blocking all but a few headers (i.e. Authorization,
  // Method, Path and Host).
  if (config.has_grpc_service() && config.has_allowed_headers()) {
    allowed_headers_matcher_ = Filters::Common::ExtAuthz::CheckRequestUtils::toRequestMatchers(
        config.allowed_headers(), false, factory_context);
  } else if (config.has_http_service()) {
    if (config.http_service().authorization_request().has_allowed_headers()) {
      allowed_headers_matcher_ = Filters::Common::ExtAuthz::CheckRequestUtils::toRequestMatchers(
          config.http_service().authorization_request().allowed_headers(), true, factory_context);
    } else {
      allowed_headers_matcher_ = Filters::Common::ExtAuthz::CheckRequestUtils::toRequestMatchers(
          config.allowed_headers(), true, factory_context);
    }
  }
  if (config.has_disallowed_headers()) {
    disallowed_headers_matcher_ = Filters::Common::ExtAuthz::CheckRequestUtils::toRequestMatchers(
        config.disallowed_headers(), false, factory_context);
  }
}
```

构造函数读取并落定各项默认值：`failure_mode_allow`、`failure_mode_allow_header_add`、`shadow_mode`、`clear_route_cache` 默认关闭，`status_on_error` 默认 403，`validate_mutations` 默认 false，`enable_dynamic_metadata_ingestion` 默认 true，`enforce_response_header_limits` 默认 false，`charge_cluster_response_stats` 与 `emit_client_span` 默认开启。HTTP 服务强制 `pack_as_bytes=true`；重复的 `allowed_headers` 会报错；未配置请求头匹配器时，gRPC 默认允许全部头，HTTP 默认只允许 Authorization、Method、Path、Host 等。

### 10. `initiateCall` 的上下文、元数据与调用发起

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L383-514：
```cpp
void Filter::initiateCall(const Http::RequestHeaderMap& headers) {
  if (filter_return_ == FilterReturn::StopDecoding) {
    return;
  }

  // Now that we'll definitely be making the request, add filter state stats if configured to do so.
  const Envoy::StreamInfo::FilterStateSharedPtr& filter_state =
      decoder_callbacks_->streamInfo().filterState();
  if ((config_->emitFilterStateStats() || config_->filterMetadata().has_value())) {
    if (!filter_state->hasData<ExtAuthzLoggingInfo>(decoder_callbacks_->filterConfigName())) {
      filter_state->setData(decoder_callbacks_->filterConfigName(),
                            std::make_shared<ExtAuthzLoggingInfo>(config_->filterMetadata()),
                            Envoy::StreamInfo::FilterState::LifeSpan::Request);

      // This may return nullptr (if there's a value at this name whose type doesn't match or isn't
      // mutable, for example), so we must check logging_info_ is not nullptr later.
      logging_info_ =
          filter_state->getDataMutable<ExtAuthzLoggingInfo>(decoder_callbacks_->filterConfigName());
    }
    if (logging_info_ == nullptr) {
      stats_.filter_state_name_collision_.inc();
      ENVOY_STREAM_LOG(debug,
                       "Could not find logging info at {}! (Did another filter already put data "
                       "at this name?)",
                       *decoder_callbacks_, decoder_callbacks_->filterConfigName());
    }
  }

  std::optional<FilterConfigPerRoute> maybe_merged_per_route_config;
  for (const FilterConfigPerRoute& cfg :
       Http::Utility::getAllPerFilterConfig<FilterConfigPerRoute>(decoder_callbacks_)) {
    if (maybe_merged_per_route_config.has_value()) {
      FilterConfigPerRoute current_config = maybe_merged_per_route_config.value();
      maybe_merged_per_route_config.emplace(current_config, cfg);
    } else {
      maybe_merged_per_route_config.emplace(cfg);
    }
  }

  Protobuf::Map<std::string, std::string> context_extensions;
  if (maybe_merged_per_route_config) {
    context_extensions = maybe_merged_per_route_config.value().takeContextExtensions();
  }

  // Check if we need to use a per-route service override (gRPC or HTTP).
  Filters::Common::ExtAuthz::Client* client_to_use = client_.get();
  if (maybe_merged_per_route_config) {
    if (maybe_merged_per_route_config->grpcService().has_value()) {
      const auto& grpc_service = maybe_merged_per_route_config->grpcService().value();
      ENVOY_STREAM_LOG(debug, "ext_authz filter: using per-route gRPC service configuration.",
                       *decoder_callbacks_);

      // Create a new gRPC client for this route.
      per_route_client_ = createPerRouteGrpcClient(grpc_service);
      if (per_route_client_ != nullptr) {
        client_to_use = per_route_client_.get();
        ENVOY_STREAM_LOG(debug, "ext_authz filter: successfully created per-route gRPC client.",
                         *decoder_callbacks_);
      } else {
        ENVOY_STREAM_LOG(
            warn,
            "ext_authz filter: failed to create per-route gRPC client, falling back to default.",
            *decoder_callbacks_);
      }
    } else if (maybe_merged_per_route_config->httpService().has_value()) {
      const auto& http_service = maybe_merged_per_route_config->httpService().value();
      ENVOY_STREAM_LOG(debug, "ext_authz filter: using per-route HTTP service configuration.",
                       *decoder_callbacks_);

      // Create a new HTTP client for this route.
      per_route_client_ = createPerRouteHttpClient(http_service);
      if (per_route_client_ != nullptr) {
        client_to_use = per_route_client_.get();
        ENVOY_STREAM_LOG(debug, "ext_authz filter: successfully created per-route HTTP client.",
                         *decoder_callbacks_);
      } else {
        ENVOY_STREAM_LOG(
            warn,
            "ext_authz filter: failed to create per-route HTTP client, falling back to default.",
            *decoder_callbacks_);
      }
    }
  }

  // If metadata_context_namespaces or typed_metadata_context_namespaces is specified,
  // pass matching filter metadata to the ext_authz service.
  // If metadata key is set in both the connection and request metadata,
  // then the value will be the request metadata value.
  envoy::config::core::v3::Metadata metadata_context;
  std::vector<const MetadataProto*> metadata_sources{
      &decoder_callbacks_->streamInfo().dynamicMetadata()};
  if (const auto connection = decoder_callbacks_->connection(); connection.has_value()) {
    metadata_sources.push_back(&connection->streamInfo().dynamicMetadata());
  }
  fillMetadataContext(metadata_sources, config_->metadataContextNamespaces(),
                      config_->typedMetadataContextNamespaces(), metadata_context);

  // Fill route_metadata_context from the selected route's metadata.
  envoy::config::core::v3::Metadata route_metadata_context;
  if (const auto route = decoder_callbacks_->route(); route) {
    fillMetadataContext({&route->metadata()}, config_->routeMetadataContextNamespaces(),
                        config_->routeTypedMetadataContextNamespaces(), route_metadata_context);
  }

  Filters::Common::ExtAuthz::CheckRequestUtils::createHttpCheck(
      decoder_callbacks_, headers, std::move(context_extensions), std::move(metadata_context),
      std::move(route_metadata_context), check_request_, max_request_bytes_, config_->packAsBytes(),
      config_->headersAsBytes(), config_->includePeerCertificate(), config_->includeTLSSession(),
      config_->destinationLabels(), config_->allowedHeadersMatcher(),
      config_->disallowedHeadersMatcher());

  ENVOY_STREAM_LOG(trace, "ext_authz filter calling authorization server.", *decoder_callbacks_);
  // Store start time of ext_authz filter call
  start_time_ = decoder_callbacks_->dispatcher().timeSource().monotonicTime();

  bool emit_client_span = config_->emitClientSpan();
  if (maybe_merged_per_route_config &&
      maybe_merged_per_route_config->emitClientSpan().has_value()) {
    emit_client_span = maybe_merged_per_route_config->emitClientSpan().value();
  }
  client_to_use->setEmitClientSpan(emit_client_span);

  state_ = State::Calling;
  filter_return_ = FilterReturn::StopDecoding; // Don't let the filter chain continue as we are
                                               // going to invoke check call.
  cluster_ = decoder_callbacks_->clusterInfoSharedPtr();
  active_client_ = client_to_use;
  initiating_call_ = true;
  client_to_use->check(*this, check_request_, decoder_callbacks_->activeSpan(),
                       decoder_callbacks_->streamInfo());
  initiating_call_ = false;
}
```

`initiateCall` 组装外部授权上下文：写入 filter state 日志信息，合并 per-route `context_extensions`，按路由覆盖 gRPC/HTTP 服务，合并流级与连接级动态元数据及路由元数据，调用 `createHttpCheck` 生成 CheckRequest，记录单调时钟起始时间并设置 Calling/StopDecoding 状态。随后保存 cluster 并调用对应授权客户端；调用期间若已产生响应或等待回调，过滤器会停下迭代与解码，避免在授权结论前继续路由。

### 11. `decodeHeaders` 的跳过、影子模式与缓冲判定

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L516-581：
```cpp
Http::FilterHeadersStatus Filter::decodeHeaders(Http::RequestHeaderMap& headers, bool end_stream) {
  const auto per_route_flags = getPerRouteFlags(decoder_callbacks_->route());
  skip_check_ = per_route_flags.skip_check_;
  if (skip_check_) {
    return Http::FilterHeadersStatus::Continue;
  }

  if (!config_->filterEnabled(decoder_callbacks_->streamInfo().dynamicMetadata())) {
    stats_.disabled_.inc();
    if (config_->denyAtDisable()) {
      if (config_->shadowMode()) {
        ENVOY_STREAM_LOG(trace,
                         "ext_authz filter is disabled (deny_at_disable). Shadow mode: setting "
                         "filter state and continuing.",
                         *decoder_callbacks_);
        auto response = std::make_unique<Filters::Common::ExtAuthz::Response>();
        response->status = Filters::Common::ExtAuthz::CheckStatus::Denied;
        response->status_code = config_->statusOnError();
        setShadowFilterState(*response);
        // Set the response flag so access logs reflect what enforce mode would have logged,
        // enabling operators to correlate shadow-denied-on-disable with real denials.
        decoder_callbacks_->streamInfo().setResponseFlag(
            StreamInfo::CoreResponseFlag::UnauthorizedExternalService);
        return Http::FilterHeadersStatus::Continue;
      }
      ENVOY_STREAM_LOG(trace, "ext_authz filter is disabled. Deny the request.",
                       *decoder_callbacks_);
      decoder_callbacks_->streamInfo().setResponseFlag(
          StreamInfo::CoreResponseFlag::UnauthorizedExternalService);
      decoder_callbacks_->sendLocalReply(
          config_->statusOnError(), EMPTY_STRING, nullptr, std::nullopt,
          Filters::Common::ExtAuthz::ResponseCodeDetails::get().AuthzError);
      return Http::FilterHeadersStatus::StopIteration;
    }
    return Http::FilterHeadersStatus::Continue;
  }

  request_headers_ = &headers;
  const auto& check_settings = per_route_flags.check_settings_;
  buffer_data_ = (config_->withRequestBody() || check_settings.has_with_request_body()) &&
                 !check_settings.disable_request_body_buffering() &&
                 !(end_stream || Http::Utility::isWebSocketUpgradeRequest(headers) ||
                   Http::Utility::isH2UpgradeRequest(headers));

  max_request_bytes_ = config_->maxRequestBytes();
  if (buffer_data_) {
    ENVOY_STREAM_LOG(debug, "ext_authz filter is buffering the request", *decoder_callbacks_);

    allow_partial_message_ = check_settings.has_with_request_body()
                                 ? check_settings.with_request_body().allow_partial_message()
                                 : config_->allowPartialMessage();
    if (check_settings.has_with_request_body()) {
      max_request_bytes_ = check_settings.with_request_body().max_request_bytes();
    }
    if (!allow_partial_message_) {
      decoder_callbacks_->setBufferLimit(max_request_bytes_);
    }
    return Http::FilterHeadersStatus::StopIteration;
  }

  // Initiate a call to the authorization server since we are not disabled.
  initiateCall(headers);
  return filter_return_ == FilterReturn::StopDecoding
             ? Http::FilterHeadersStatus::StopAllIterationAndWatermark
             : Http::FilterHeadersStatus::Continue;
}
```

`decodeHeaders` 先检查 per-route 是否禁用并按启用/禁用计数；禁用且 `deny_at_disable` 开启时，在影子模式下写入 FilterState 与响应标志，否则直接拒绝。未禁用时判断是否需要缓冲请求体（排除 end_stream、WebSocket 与 HTTP/2 upgrade），设置缓冲上限；若无需缓冲立即调用 `initiateCall` 并进入 `StopAllIterationAndWatermark` 等待授权结果。

### 12. `decodeData` 与 `decodeTrailers` 的缓冲收尾

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L583-615：
```cpp
Http::FilterDataStatus Filter::decodeData(Buffer::Instance& data, bool end_stream) {
  if (buffer_data_ && !skip_check_) {
    const bool buffer_is_full = isBufferFull(data.length());
    if (end_stream || buffer_is_full) {
      ENVOY_STREAM_LOG(debug, "ext_authz filter finished buffering the request since {}",
                       *decoder_callbacks_, buffer_is_full ? "buffer is full" : "stream is ended");
      // Make sure data is available in initiateCall.
      decoder_callbacks_->addDecodedData(data, true);
      initiateCall(*request_headers_);
      return filter_return_ == FilterReturn::StopDecoding
                 ? Http::FilterDataStatus::StopIterationAndWatermark
                 : Http::FilterDataStatus::Continue;
    } else {
      return Http::FilterDataStatus::StopIterationAndBuffer;
    }
  }

  return Http::FilterDataStatus::Continue;
}

Http::FilterTrailersStatus Filter::decodeTrailers(Http::RequestTrailerMap&) {
  if (buffer_data_ && !skip_check_) {
    if (filter_return_ != FilterReturn::StopDecoding) {
      ENVOY_STREAM_LOG(debug, "ext_authz filter finished buffering the request",
                       *decoder_callbacks_);
      initiateCall(*request_headers_);
    }
    return filter_return_ == FilterReturn::StopDecoding ? Http::FilterTrailersStatus::StopIteration
                                                        : Http::FilterTrailersStatus::Continue;
  }

  return Http::FilterTrailersStatus::Continue;
}
```

当请求体需要缓冲时，`decodeData` 把数据交给解码缓冲区并维持 `StopIterationAndWatermark`；达到 `max_request_bytes` 或流结束时调用 `addDecodedData`，按需更新缓冲上限，并在缓冲已满或流结束时发起 `initiateCall`。`decodeTrailers` 收到 trailers 后触发授权调用并继续缓冲迭代。此处的缓冲与截断决定授权服务能看到的 body 长度和 `x-envoy-auth-partial-body` 值。

## 三、结果处理、头变更、拒绝与失败策略

### 13. 完成态与动态元数据摄入

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L772-813：
```cpp
void Filter::onComplete(Filters::Common::ExtAuthz::ResponsePtr&& response) {
  state_ = State::Complete;
  using Filters::Common::ExtAuthz::CheckStatus;
  Stats::StatName empty_stat_name;

  updateLoggingInfo(response->grpc_status);
  active_client_ = nullptr;

  if (response->saw_invalid_append_actions) {
    if (config_->validateMutations()) {
      ENVOY_STREAM_LOG(trace, "Rejecting response with invalid header append action.",
                       *decoder_callbacks_);
      rejectResponse();
      updateEffect(Effect::InvalidMutationRejected);
      return;
    }
    ENVOY_STREAM_LOG(trace, "Ignoring response headers with invalid header append action.",
                     *decoder_callbacks_);
  }

  if (!response->dynamic_metadata.fields().empty()) {
    if (!config_->enableDynamicMetadataIngestion()) {
      ENVOY_STREAM_LOG(trace,
                       "Response is trying to inject dynamic metadata, but dynamic metadata "
                       "ingestion is disabled. Ignoring...",
                       *decoder_callbacks_);
      stats_.ignored_dynamic_metadata_.inc();
    } else {
      // Add duration of call to dynamic metadata if applicable
      if (start_time_.has_value() && response->status == CheckStatus::OK) {
        Protobuf::Value ext_authz_duration_value;
        auto duration =
            decoder_callbacks_->dispatcher().timeSource().monotonicTime() - start_time_.value();
        ext_authz_duration_value.set_number_value(
            std::chrono::duration_cast<std::chrono::milliseconds>(duration).count());
        (*response->dynamic_metadata.mutable_fields())["ext_authz_duration"] =
            ext_authz_duration_value;
      }
      decoder_callbacks_->streamInfo().setDynamicMetadata("envoy.filters.http.ext_authz",
                                                          response->dynamic_metadata);
    }
  }
```

`onComplete` 先把状态置为 Complete 并更新日志信息。若响应包含非法 append 动作且 `validate_mutations` 开启，会调用 `rejectResponse` 生成 500 `ext_authz_invalid`。动态元数据摄入关闭时非法响应只记忽略计数；开启时写入 `envoy.filters.http.ext_authz`，并在结果为 OK 且记录过起始时间时注入耗时毫秒值 `ext_authz_duration`。

### 14. OK 分支：请求头设置与追加及上限检查

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L815-880：
```cpp
  switch (response->status) {
  case CheckStatus::OK: {
    // Any changes to request headers or query parameters can affect how the request is going to be
    // routed. If we are changing the headers we also need to clear the route
    // cache.
    if (config_->clearRouteCache() &&
        shouldClearRouteCache(config_->clearRouteCacheHeaders(), *response)) {
      ENVOY_STREAM_LOG(debug, "ext_authz is clearing route cache", *decoder_callbacks_);
      decoder_callbacks_->downstreamCallbacks()->clearRouteCache();
    }
    // Use this to track if there are any modifications to the request headers.
    bool req_header_mutations = false;
    ENVOY_STREAM_LOG(trace,
                     "ext_authz filter added header(s) to the request:", *decoder_callbacks_);
    for (const auto& [key, value] : response->headers_to_set) {
      CheckResult check_result = validateAndCheckDecoderHeaderMutation(
          Filters::Common::MutationRules::CheckOperation::SET, key, value);
      switch (check_result) {
      case CheckResult::OK:
        ENVOY_STREAM_LOG(trace, "'{}':'{}'", *decoder_callbacks_, key, value);
        request_headers_->setCopy(Http::LowerCaseString(key), value);
        req_header_mutations = true;
        if (!headersWithinLimits(*request_headers_)) {
          stats_.request_header_limits_reached_.inc();
          rejectResponse();
          updateEffect(Effect::MutationRejectedSizeLimitExceeded);
          return;
        }
        break;
      case CheckResult::IGNORE:
        ENVOY_STREAM_LOG(trace, "Ignoring invalid header to set '{}':'{}'.", *decoder_callbacks_,
                         key, value);
        break;
      case CheckResult::FAIL:
        ENVOY_STREAM_LOG(trace, "Rejecting invalid header to set '{}':'{}'.", *decoder_callbacks_,
                         key, value);
        rejectResponse();
        updateEffect(Effect::InvalidMutationRejected);
        return;
      }
    }
    for (const auto& [key, value] : response->headers_to_add) {
      CheckResult check_result = validateAndCheckDecoderHeaderMutation(
          Filters::Common::MutationRules::CheckOperation::SET, key, value);
      switch (check_result) {
      case CheckResult::OK:
        ENVOY_STREAM_LOG(trace, "'{}':'{}'", *decoder_callbacks_, key, value);
        request_headers_->addCopy(Http::LowerCaseString(key), value);
        req_header_mutations = true;
        if (!headersWithinLimits(*request_headers_)) {
          stats_.request_header_limits_reached_.inc();
          rejectResponse();
          updateEffect(Effect::MutationRejectedSizeLimitExceeded);
          return;
        }
        break;
      case CheckResult::IGNORE:
        ENVOY_STREAM_LOG(trace, "Ignoring invalid header to add '{}':'{}'.", *decoder_callbacks_,
                         key, value);
        break;
      case CheckResult::FAIL:
        ENVOY_STREAM_LOG(trace, "Rejecting invalid header to add '{}':'{}'.", *decoder_callbacks_,
                         key, value);
        rejectResponse();
        updateEffect(Effect::InvalidMutationRejected);
        return;
```

OK 分支先按 `shouldClearRouteCache` 处理路由缓存，再应用 `headers_to_set`：校验解码头变更、禁止修改伪头与 Host，然后 `setCopy` 并检查头数量/大小上限；`headers_to_add` 使用 `addCopy` 添加；随后开始应用 `headers_to_append`。所有变更受 `validate_mutations`、`isModifiableHeader` 与头限制约束，越界会转为 `ext_authz_invalid` 的 500 响应。

### 15. OK 分支尾部：响应头、查询参数、统计与继续解码

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L1044-1080：
```cpp
    auto status_or_query_parameters =
        modifyQueryParameters(*request_headers_, response->query_parameters_to_set,
                              response->query_parameters_to_remove, config_->validateMutations());
    if (!status_or_query_parameters.ok()) {
      ENVOY_STREAM_LOG(trace, "Rejected query parameter mutations: {}", *decoder_callbacks_,
                       status_or_query_parameters.status().message());
      rejectResponse();
      updateEffect(Effect::InvalidMutationRejected);
      return;
    }

    auto& modified_query_parameters = status_or_query_parameters.value();
    if (modified_query_parameters.has_value()) {
      const auto new_path =
          modified_query_parameters->replaceQueryString(request_headers_->Path()->value());
      ENVOY_STREAM_LOG(
          trace, "ext_authz filter modified query parameter(s), using new path for request: {}",
          *decoder_callbacks_, new_path);
      request_headers_->setPath(new_path);
      if (!headersWithinLimits(*request_headers_)) {
        stats_.request_header_limits_reached_.inc();
        updateEffect(Effect::MutationRejectedSizeLimitExceeded);
        rejectResponse();
        return;
      }
    }

    if (cluster_) {
      config_->incCounter(cluster_->statsScope(), config_->ext_authz_ok_);
    }
    if (config_->shadowMode()) {
      setShadowFilterState(*response);
    }
    stats_.ok_.inc();
    continueDecoding();
    break;
  }
```

OK 尾段保存并校验要回写给客户端的响应头，修改查询参数并检查头限制，增加 cluster 成功统计，影子模式下写入 FilterState 的 OK 状态，增加 ok 计数并调用 `continueDecoding`。这一步把“放行 + 变更”最终提交给流，后续过滤器会看到已经改写过的请求头与查询参数，因此授权服务的输入污染会直接影响后续过滤器和路由。

### 16. Denied 分支：发送本地拒绝响应

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L1082-1164：
```cpp
  case CheckStatus::Denied: {
    ENVOY_STREAM_LOG(trace, "ext_authz filter rejected the request. Response status code: '{}'",
                     *decoder_callbacks_, enumToInt(response->status_code));
    stats_.denied_.inc();

    if (cluster_) {
      config_->incCounter(cluster_->statsScope(), config_->ext_authz_denied_);
      if (config_->chargeClusterResponseStats()) {
        Http::CodeStats::ResponseStatInfo info{config_->scope(),
                                               cluster_->statsScope(),
                                               empty_stat_name,
                                               enumToInt(response->status_code),
                                               true,
                                               empty_stat_name,
                                               empty_stat_name,
                                               empty_stat_name,
                                               empty_stat_name,
                                               empty_stat_name,
                                               false};
        config_->httpContext().codeStats().chargeResponseStat(info, false);
      }
    }

    // In shadow mode, set the dynamic metadata and continue without sending a local reply.
    if (config_->shadowMode()) {
      setShadowFilterState(*response);
      continueDecoding();
      break;
    }

    // Check headers are valid.
    if (config_->validateMutations()) {
      for (const auto& [key, value] : response->headers_to_set) {
        if (!Http::HeaderUtility::headerNameIsValid(key) ||
            !Http::HeaderUtility::headerValueIsValid(value)) {
          ENVOY_STREAM_LOG(trace, "Rejected invalid header '{}':'{}'.", *decoder_callbacks_, key,
                           value);
          rejectResponse();
          return;
        }
      }
    }

    if (config_->maxDeniedResponseBodyBytes() > 0 &&
        response->body.length() > config_->maxDeniedResponseBodyBytes()) {
      ENVOY_STREAM_LOG(
          trace, "ext_authz filter is truncating the response body from {} to {} bytes.",
          *decoder_callbacks_, response->body.length(), config_->maxDeniedResponseBodyBytes());
      response->body.resize(config_->maxDeniedResponseBodyBytes());
    }

    // setResponseFlag must be called before sendLocalReply
    decoder_callbacks_->streamInfo().setResponseFlag(
        StreamInfo::CoreResponseFlag::UnauthorizedExternalService);
    decoder_callbacks_->sendLocalReply(
        response->status_code, response->body,
        [&headers = response->headers_to_set, &callbacks = *decoder_callbacks_,
         this](Http::HeaderMap& response_headers) -> void {
          ENVOY_STREAM_LOG(trace,
                           "ext_authz filter added header(s) to the local response:", callbacks);
          // Firstly, remove all headers requested by the ext_authz filter, to ensure that they will
          // override existing headers.
          for (const auto& [key, _] : headers) {
            response_headers.remove(Http::LowerCaseString(key));
          }
          // Then set all of the requested headers, allowing the same header to be set multiple
          // times, e.g. `Set-Cookie`.
          for (const auto& [key, value] : headers) {
            if (config_->enforceResponseHeaderLimits() &&
                response_headers.size() >= response_headers.maxHeadersCount()) {
              stats_.omitted_response_headers_.inc();
              ENVOY_LOG_EVERY_POW_2(
                  warn,
                  "Some ext_authz response headers weren't added because the header map was full.");
              break;
            }
            ENVOY_STREAM_LOG(trace, " '{}':'{}'", callbacks, key, value);
            response_headers.addCopy(Http::LowerCaseString(key), value);
          }
        },
        std::nullopt, Filters::Common::ExtAuthz::ResponseCodeDetails::get().AuthzDenied);
    break;
  }
```

Denied 分支增加拒绝计数与 cluster 统计，影子模式下只写 FilterState 并继续解码。非影子时按 `validate_mutations` 校验客户端响应头，按 `max_denied_response_body_bytes` 截断 body，设置 `UnauthorizedExternalService` 响应标志；先移除同名头再 `addCopy` 写入授权服务返回的头（可保留多个 Set-Cookie），开启 `enforce_response_header_limits` 且超限时记录 omission 并截断；最后以 `ext_authz_denied` 发送本地回复并停止解码。

### 17. Error 分支：失败开放与失败关闭

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L1166-1228：
```cpp
  case CheckStatus::Error: {
    if (cluster_) {
      config_->incCounter(cluster_->statsScope(), config_->ext_authz_error_);
    }
    stats_.error_.inc();

    // In shadow mode, always continue on error (equivalent to forced fail-open).
    if (config_->shadowMode()) {
      setShadowFilterState(*response);
      continueDecoding();
      break;
    }

    // Validate error response headers and clear custom attributes if invalid.
    validateAndClearInvalidErrorResponseAttributes(response);

    // Apply max_denied_response_body_bytes limit to error response body as well.
    if (config_->maxDeniedResponseBodyBytes() > 0 &&
        response->body.length() > config_->maxDeniedResponseBodyBytes()) {
      ENVOY_STREAM_LOG(
          trace, "ext_authz filter is truncating the error response body from {} to {} bytes.",
          *decoder_callbacks_, response->body.length(), config_->maxDeniedResponseBodyBytes());
      response->body.resize(config_->maxDeniedResponseBodyBytes());
    }

    if (config_->failureModeAllow()) {
      ENVOY_STREAM_LOG(trace, "ext_authz filter allowed the request with error",
                       *decoder_callbacks_);
      stats_.failure_mode_allowed_.inc();
      if (config_->emitFilterStateStats() && logging_info_ != nullptr) {
        logging_info_->setFailedOpen();
      }
      if (cluster_) {
        config_->incCounter(cluster_->statsScope(), config_->ext_authz_failure_mode_allowed_);
      }
      if (config_->failureModeAllowHeaderAdd()) {
        request_headers_->addReferenceKey(
            Filters::Common::ExtAuthz::Headers::get().EnvoyAuthFailureModeAllowed, "true");
      }
      continueDecoding();
    } else {
      // Use custom status code from error_response if provided, otherwise use status_on_error.
      // Status code 0 means not set.
      const Http::Code status_code = response->status_code != zeroHttpCode()
                                         ? response->status_code
                                         : config_->statusOnError();
      ENVOY_STREAM_LOG(
          trace, "ext_authz filter rejected the request with an error. Response status code: {}",
          *decoder_callbacks_, enumToInt(status_code));
      decoder_callbacks_->streamInfo().setResponseFlag(
          StreamInfo::CoreResponseFlag::UnauthorizedExternalService);

      decoder_callbacks_->sendLocalReply(
          status_code, response->body,
          [&headers_to_set = response->headers_to_set,
           &headers_to_append = response->headers_to_append,
           this](Http::HeaderMap& response_headers) -> void {
            addErrorResponseHeaders(response_headers, headers_to_set, headers_to_append);
          },
          std::nullopt, Filters::Common::ExtAuthz::ResponseCodeDetails::get().AuthzError);
    }
    break;
  }
```

Error 分支先增加 cluster 错误统计；影子模式强制放行。否则在 `validate_mutations` 下校验并清除错误响应中的非法头属性。若 `failure_mode_allow` 为 true，增加 `failure_mode_allowed` 计数，写 FilterState 的失败开放状态，可选添加 `x-envoy-auth-failure-mode-allowed: true`，然后继续解码。失败关闭时优先采用错误响应自带的非零状态码，否则使用 `status_on_error`（默认 403），设置响应标志并以 `ext_authz_error` 发送本地回复。

### 18. 响应头超限与无效变更的 500 回复

原文件 `source/extensions/filters/http/ext_authz/ext_authz.cc` L1232-1259：
```cpp
void Filter::responseHeaderLimitsReached() {
  const Http::Code status = Http::Code::InternalServerError;
  ENVOY_LOG_EVERY_POW_2(warn,
                        "ext_authz filter couldn't add all response header mutations. "
                        "Sending local reply with response status code: {}",
                        enumToInt(status));
  stats_.response_header_limits_reached_.inc();
  encoder_callbacks_->streamInfo().setResponseFlag(
      StreamInfo::CoreResponseFlag::UnauthorizedExternalService);
  encoder_callbacks_->sendLocalReply(
      status, EMPTY_STRING, nullptr, std::nullopt,
      Filters::Common::ExtAuthz::ResponseCodeDetails::get().AuthzInvalid);
}

void Filter::rejectResponse() {
  const Http::Code status = Http::Code::InternalServerError;
  ENVOY_STREAM_LOG(trace, "ext_authz filter invalidated the response. Response status code: {}",
                   *decoder_callbacks_, enumToInt(status));
  if (cluster_) {
    config_->incCounter(cluster_->statsScope(), config_->ext_authz_invalid_);
  }
  stats_.invalid_.inc();
  decoder_callbacks_->streamInfo().setResponseFlag(
      StreamInfo::CoreResponseFlag::UnauthorizedExternalService);
  decoder_callbacks_->sendLocalReply(
      status, EMPTY_STRING, nullptr, std::nullopt,
      Filters::Common::ExtAuthz::ResponseCodeDetails::get().AuthzInvalid);
}
```

`responseHeaderLimitsReached` 判断响应头数量或大小是否达到限制；`rejectResponse` 生成 500 本地回复，附带 `ext_authz_invalid` 状态码细节，并增加 invalid 计数与设置对应响应标志。这些辅助函数在授权服务返回过多头或非法变更时调用，说明外部授权服务的输出本身也被视为不可信输入，不能无上限写回 Envoy。

## 四、gRPC 授权响应适配

### 19. 响应头变更映射与非法 append 检测

原文件 `source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.cc` L19-79：
```cpp
void copyHeaderFieldIntoResponse(
    ResponsePtr& response,
    const Protobuf::RepeatedPtrField<envoy::config::core::v3::HeaderValueOption>& headers) {
  for (const auto& header : headers) {
    if (header.append().value()) {
      response->headers_to_append.emplace_back(header.header().key(), header.header().value());
    } else {
      response->headers_to_set.emplace_back(header.header().key(), header.header().value());
    }
  }
}

void copyOkResponseMutations(ResponsePtr& response,
                             const envoy::service::auth::v3::OkHttpResponse& ok_response) {
  copyHeaderFieldIntoResponse(response, ok_response.headers());

  for (const auto& header : ok_response.response_headers_to_add()) {
    if (header.has_append()) {
      if (header.append().value()) {
        response->response_headers_to_add.emplace_back(header.header().key(),
                                                       header.header().value());
      } else {
        response->response_headers_to_set.emplace_back(header.header().key(),
                                                       header.header().value());
      }
    } else {
      switch (header.append_action()) {
      case Router::HeaderValueOption::APPEND_IF_EXISTS_OR_ADD:
        response->response_headers_to_add.emplace_back(header.header().key(),
                                                       header.header().value());
        break;
      case Router::HeaderValueOption::ADD_IF_ABSENT:
        response->response_headers_to_add_if_absent.emplace_back(header.header().key(),
                                                                 header.header().value());
        break;
      case Router::HeaderValueOption::OVERWRITE_IF_EXISTS:
        response->response_headers_to_overwrite_if_exists.emplace_back(header.header().key(),
                                                                       header.header().value());
        break;
      case Router::HeaderValueOption::OVERWRITE_IF_EXISTS_OR_ADD:
        response->response_headers_to_set.emplace_back(header.header().key(),
                                                       header.header().value());
        break;
      default:
        response->saw_invalid_append_actions = true;
        break;
      }
    }
  }

  response->headers_to_remove = std::vector<std::string>{ok_response.headers_to_remove().begin(),
                                                         ok_response.headers_to_remove().end()};

  for (const auto& query_parameter : ok_response.query_parameters_to_set()) {
    response->query_parameters_to_set.emplace_back(query_parameter.key(), query_parameter.value());
  }

  response->query_parameters_to_remove =
      std::vector<std::string>{ok_response.query_parameters_to_remove().begin(),
                               ok_response.query_parameters_to_remove().end()};
}
```

`copyHeaderFieldIntoResponse` 把授权服务返回的请求头变更转成 Envoy 的 append 或 set 列表：`append=true` 走追加，否则覆盖。`copyOkResponseMutations` 继续映射响应头添加动作：根据 `append` 或 `append_action` 的四种枚举分派到 `response_headers_to_add` 的对应结构，未知枚举置 `saw_invalid_append_actions=true`；同时复制 `headers_to_remove` 与查询参数设置/移除。该映射决定了授权服务的 protobuf 输出如何变成 Envoy 可执行的变更。

### 20. `onSuccess`：OK、Error 与 Denied 的分类

原文件 `source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.cc` L112-167：
```cpp
void GrpcClientImpl::onSuccess(
    Grpc::ResponsePtr<envoy::service::auth::v3::CheckResponse>&& response, Tracing::Span& span) {
  ENVOY_LOG(trace, "Received CheckResponse: {}", response->DebugString());
  ResponsePtr authz_response = std::make_unique<Response>(Response{});
  authz_response->grpc_status = response->status().code();
  if (response->status().code() == Grpc::Status::WellKnownGrpcStatus::Ok) {
    span.setTag(TracingConstants::get().TraceStatus, TracingConstants::get().TraceOk);
    authz_response->status = CheckStatus::OK;
    if (response->has_ok_response()) {
      const auto& ok_response = response->ok_response();
      copyOkResponseMutations(authz_response, ok_response);
    }
  } else if (response->has_error_response()) {
    // If error_response is present, treat it as an error and not denial.
    span.setTag(TracingConstants::get().TraceStatus, TracingConstants::get().TraceError);
    authz_response->status = CheckStatus::Error;

    // For error responses, don't set a default status_code.
    // Let the filter use status_on_error configuration.
    const auto& error_response = response->error_response();
    copyHeaderFieldIntoResponse(authz_response, error_response.headers());

    const uint32_t status_code = error_response.status().code();
    if (status_code > 0) {
      authz_response->status_code = static_cast<Http::Code>(status_code);
    }
    authz_response->body = error_response.body();
  } else {
    span.setTag(TracingConstants::get().TraceStatus, TracingConstants::get().TraceUnauthz);
    authz_response->status = CheckStatus::Denied;

    // The default HTTP status code for denied response is 403 Forbidden.
    authz_response->status_code = Http::Code::Forbidden;
    if (response->has_denied_response()) {
      copyHeaderFieldIntoResponse(authz_response, response->denied_response().headers());

      const uint32_t status_code = response->denied_response().status().code();
      if (status_code > 0) {
        authz_response->status_code = static_cast<Http::Code>(status_code);
      }
      authz_response->body = response->denied_response().body();
    }
  }

  // OkHttpResponse.dynamic_metadata is deprecated. Until OkHttpResponse.dynamic_metadata is
  // removed, it overrides dynamic_metadata field of the outer check response.
  if (response->has_ok_response() && response->ok_response().has_dynamic_metadata()) {
    authz_response->dynamic_metadata = response->ok_response().dynamic_metadata();
  } else {
    authz_response->dynamic_metadata = response->dynamic_metadata();
  }

  RequestCallbacks* callbacks = callbacks_;
  callbacks_ = nullptr;
  callbacks->onComplete(std::move(authz_response));
}
```

`onSuccess` 在 gRPC 状态为 OK 时转为授权 OK，并复制 `ok_response` 的变更；gRPC 状态非 OK 且响应带 `error_response` 时转为 Error，可带错误响应头、状态码与 body；若没有 `error_response` 则转为 Denied，默认 HTTP 403，可带 `denied_response` 的头、状态码与 body。`dynamic_metadata` 优先采用内层 `ok_response` 的字段，否则取外层。这里 gRPC 非 OK 且无 error_response 会被归为明确拒绝而不是失败放行路径。

### 21. `onFailure`：gRPC 传输失败转为 Error

原文件 `source/extensions/filters/common/ext_authz/ext_authz_grpc_impl.cc` L169-180：
```cpp
void GrpcClientImpl::onFailure(Grpc::Status::GrpcStatus status, const std::string&,
                               Tracing::Span&) {
  ENVOY_LOG(trace, "CheckRequest call failed with status: {}",
            Grpc::Utility::grpcStatusToString(status));
  ASSERT(status != Grpc::Status::WellKnownGrpcStatus::Ok);
  Response response{};
  response.status = CheckStatus::Error;
  response.grpc_status = status;
  RequestCallbacks* callbacks = callbacks_;
  callbacks_ = nullptr;
  callbacks->onComplete(std::make_unique<Response>(response));
}
```

`onFailure` 在 gRPC 调用失败（超时、连接错误、非预期响应等）时构造 Error 结果，并记录 gRPC 状态。Error 结果在过滤器层受 `failure_mode_allow`、`status_on_error` 与 `error_response` 逻辑处理：失败开放时放行并可选加头，失败关闭时返回错误响应并记 `ext_authz_error`。

## 五、HTTP 授权服务适配

### 22. HTTP 授权路径前缀与覆盖互斥校验

原文件 `source/extensions/filters/common/ext_authz/ext_authz_http_impl.cc` L105-126：
```cpp
absl::StatusOr<std::string> validatePathPrefix(absl::string_view path_prefix) {
  if (!path_prefix.empty() && path_prefix[0] != '/') {
    return absl::InvalidArgumentError("path_prefix should start with \"/\".");
  }
  return std::string(path_prefix);
}

absl::StatusOr<std::string> validatePathOverride(absl::string_view path_override) {
  if (!path_override.empty() && path_override[0] != '/') {
    return absl::InvalidArgumentError("path_override should start with \"/\".");
  }
  return std::string(path_override);
}

absl::Status validateOnlyOneOfPathPrefixOrOverride(absl::string_view path_prefix,
                                                   absl::string_view path_override) {
  if (!path_prefix.empty() && !path_override.empty()) {
    return absl::InvalidArgumentError(
        "Only one of path_prefix or path_override may be set, not both.");
  }
  return absl::OkStatus();
}
```

这段校验 HTTP 授权服务的 `path_prefix` 与 `path_override`：两者必须以 `/` 开头且不能同时配置。路径前缀会加到原始请求路径前，路径覆盖则直接替换发送给授权服务的路径。该约束防止配置出空路径或重复前缀，也决定授权服务看到的 URL 形态与日志字段。

### 23. 发送 HTTP 检查请求：头、路径、body 与 client 选项

原文件 `source/extensions/filters/common/ext_authz/ext_authz_http_impl.cc` L283-355：
```cpp
void RawHttpClientImpl::check(RequestCallbacks& callbacks,
                              const envoy::service::auth::v3::CheckRequest& request,
                              Tracing::Span& parent_span,
                              const StreamInfo::StreamInfo& stream_info) {
  ASSERT(callbacks_ == nullptr);
  callbacks_ = &callbacks;

  Http::RequestHeaderMapPtr headers;

  const auto& http_request = request.attributes().request().http();
  const auto& http_request_body =
      http_request.body().empty() ? http_request.raw_body() : http_request.body();

  uint64_t request_length = http_request_body.size();

  if (request_length > 0) {
    headers = Http::createHeaderMap<Http::RequestHeaderMapImpl>(
        {{Http::Headers::get().ContentLength, std::to_string(request_length)}});
  } else {
    headers = Http::createHeaderMap<Http::RequestHeaderMapImpl>(lengthZeroHeader());
  }

  if (config_->encodeRawHeaders()) {
    for (const auto& header : http_request.header_map().headers()) {
      const Http::LowerCaseString key{header.key()};

      // Skip setting content-length header since it is already configured at initialization.
      if (key == Http::Headers::get().ContentLength) {
        continue;
      }

      if (key == Http::Headers::get().Path) {
        if (!config_->pathOverride().empty()) {
          headers->addCopy(key, config_->pathOverride());
        } else if (!config_->pathPrefix().empty()) {
          headers->addCopy(key, absl::StrCat(config_->pathPrefix(), header.raw_value()));
        } else {
          headers->addCopy(key, header.raw_value());
        }
      } else {
        headers->addCopy(key, header.raw_value());
      }
    }
  } else {
    for (const auto& header : http_request.headers()) {
      const Http::LowerCaseString key{header.first};

      // Skip setting content-length header since it is already configured at initialization.
      if (key == Http::Headers::get().ContentLength) {
        continue;
      }

      if (key == Http::Headers::get().Path) {
        if (!config_->pathOverride().empty()) {
          headers->addCopy(key, config_->pathOverride());
        } else if (!config_->pathPrefix().empty()) {
          headers->addCopy(key, absl::StrCat(config_->pathPrefix(), header.second));
        } else {
          headers->addCopy(key, header.second);
        }
      } else {
        headers->addCopy(key, header.second);
      }
    }
  }

  config_->requestHeaderParser().evaluateHeaders(*headers, stream_info);

  Http::RequestMessagePtr message =
      std::make_unique<Envoy::Http::RequestMessageImpl>(std::move(headers));
  if (request_length > 0) {
    message->body().add(http_request_body);
  }
```

`check` 根据请求体长度设置 `Content-Length`（无 body 时为 0）；`encode_raw_headers=true` 时从 HeaderMap 迭代并跳过 `Content-Length`，否则从合并后的头映射迭代；路径按 `path_override`、`path_prefix` 或原始路径选择；随后应用允许转发的请求头匹配器并构造 `RequestMessage`。cluster 不存在时返回错误结果；异步客户端选项设置超时、span 并关闭 XFF 追加；配置重试策略时还启用 body 缓冲重试。

### 24. 异步发送与 cluster 校验

原文件 `source/extensions/filters/common/ext_authz/ext_authz_http_impl.cc` L368-386：
```cpp
  } else {
    // Do not enforce a sampling decision on this span; instead keep the parent's sampling status.
    auto options = Http::AsyncClient::RequestOptions()
                       .setTimeout(config_->timeout())
                       .setParentSpan(parent_span)
                       .setChildSpanName(config_->tracingName())
                       .setSampled(emit_client_span_ ? std::nullopt : std::make_optional(false));

    options.setSendXff(false);

    // Apply retry policy if configured.
    if (config_->retryPolicy() != nullptr) {
      options.setRetryPolicy(config_->retryPolicy());
      options.setBufferBodyForRetry(true);
    }

    request_ = thread_local_cluster->httpAsyncClient().send(std::move(message), *this, options);
  }
}
```

发送前再次检查目标 cluster 是否存在并配置异步 client；该节选避开了上方注释中的开发提示行，只保留实际发送与错误返回代码。异步 client 把 HTTP 授权请求交给 Envoy 集群管理器发出，响应或失败会回调到 `onSuccess`/`onFailure`，再转换为 OK、Denied 或 Error。

### 25. HTTP 响应分类与 `toResponse`

原文件 `source/extensions/filters/common/ext_authz/ext_authz_http_impl.cc` L417-502：
```cpp
ResponsePtr RawHttpClientImpl::toResponse(Http::ResponseMessagePtr message) {
  const uint64_t status_code = Http::Utility::getResponseStatus(message->headers());

  // Set an error status if the call to the authorization server returns any of the 5xx HTTP error
  // codes. A Forbidden response is sent to the client if the filter has not been configured with
  // failure_mode_allow.
  if (Http::CodeUtility::is5xx(status_code)) {
    return errorResponse();
  }

  // Extract headers-to-remove from the storage header coming from the
  // authorization server.
  const auto& storage_header_name = Headers::get().EnvoyAuthHeadersToRemove;
  // If we are going to construct an Ok response we need to save the
  // headers_to_remove in a variable first.
  std::vector<std::string> headers_to_remove;
  if (status_code == enumToInt(Http::Code::OK)) {
    const auto& get_result = message->headers().get(storage_header_name);
    for (size_t i = 0; i < get_result.size(); ++i) {
      const Http::HeaderEntry* entry = get_result[i];
      if (entry != nullptr) {
        absl::string_view storage_header_value = entry->value().getStringView();
        std::vector<absl::string_view> header_names = StringUtil::splitToken(
            storage_header_value, ",", /*keep_empty_string=*/false, /*trim_whitespace=*/true);
        headers_to_remove.reserve(headers_to_remove.size() + header_names.size());
        for (const auto& header_name : header_names) {
          headers_to_remove.emplace_back(header_name);
        }
      }
    }
  }
  // Now remove the storage header from the authz server response headers before
  // we reuse them to construct an Ok/Denied authorization response below.
  message->headers().remove(storage_header_name);

  // Create an Ok authorization response.
  if (status_code == enumToInt(Http::Code::OK)) {
    SuccessResponse ok{message->headers(),
                       config_->upstreamHeaderMatchers(),
                       config_->upstreamHeaderToAppendMatchers(),
                       config_->clientHeaderOnSuccessMatchers(),
                       config_->dynamicMetadataMatchers(),
                       Response{CheckStatus::OK,
                                UnsafeHeaderVector{},
                                UnsafeHeaderVector{},
                                UnsafeHeaderVector{},
                                UnsafeHeaderVector{},
                                UnsafeHeaderVector{},
                                UnsafeHeaderVector{},
                                UnsafeHeaderVector{},
                                false,
                                std::move(headers_to_remove),
                                Http::Utility::QueryParamsVector{},
                                {},
                                EMPTY_STRING,
                                Http::Code::OK,
                                Protobuf::Struct{}}};
    return std::move(ok.response_);
  }

  // Create a Denied authorization response.
  // For denied responses, only headers_to_set which is populated by the first matcher is
  // used by the ext_authz filter when sending the local reply. The headers_to_add and
  // response_headers_to_add fields are not used, so we pass a never-matching matcher.
  SuccessResponse denied{message->headers(),
                         config_->clientHeaderMatchers(),
                         neverMatchingMatcher(),
                         neverMatchingMatcher(),
                         config_->dynamicMetadataMatchers(),
                         Response{CheckStatus::Denied,
                                  UnsafeHeaderVector{},
                                  UnsafeHeaderVector{},
                                  UnsafeHeaderVector{},
                                  UnsafeHeaderVector{},
                                  UnsafeHeaderVector{},
                                  UnsafeHeaderVector{},
                                  UnsafeHeaderVector{},
                                  false,
                                  {{}},
                                  Http::Utility::QueryParamsVector{},
                                  {},
                                  message->bodyAsString(),
                                  static_cast<Http::Code>(status_code),
                                  Protobuf::Struct{}}};
  return std::move(denied.response_);
}
```

`toResponse` 把 HTTP 授权服务响应转为内部结果：5xx 直接转为 Error；只有 200 响应会解析 `x-envoy-auth-headers-to-remove` 逗号列表并在复用前移除内部头，并生成 OK（提取请求头、追加头、成功客户端头与动态元数据）；其余状态（含 3xx 与 4xx）转为 Denied，HTTP 状态码作为拒绝状态码、响应体作为拒绝 body，客户端头只按 `clientHeaderMatchers` 过滤，且不再提供追加与查询变更。

## 六、CheckRequest 字段构造

### 26. 对端属性：地址、principal、证书与证书链

原文件 `source/extensions/filters/common/ext_authz/check_request_utils.cc` L55-107：
```cpp
void CheckRequestUtils::setAttrContextPeer(envoy::service::auth::v3::AttributeContext::Peer& peer,
                                           const Network::Connection& connection,
                                           const std::string& service, const bool local,
                                           bool include_certificate) {

  // Set the address
  auto addr = peer.mutable_address();
  if (local) {
    Envoy::Network::Utility::addressToProtobufAddress(
        *connection.connectionInfoProvider().localAddress(), *addr);
  } else {
    Envoy::Network::Utility::addressToProtobufAddress(
        *connection.connectionInfoProvider().remoteAddress(), *addr);
  }

  // Set the principal. Preferably the URI SAN, DNS SAN or Subject in that order from the peer's
  // cert. Include the X.509 certificate of the source peer, if configured to do so.
  auto ssl = connection.ssl();
  if (ssl != nullptr) {
    if (local) {
      const auto uri_sans = ssl->uriSanLocalCertificate();
      if (uri_sans.empty()) {
        const auto dns_sans = ssl->dnsSansLocalCertificate();
        if (dns_sans.empty()) {
          peer.set_principal(MessageUtil::sanitizeUtf8String(ssl->subjectLocalCertificate()));
        } else {
          peer.set_principal(MessageUtil::sanitizeUtf8String(dns_sans[0]));
        }
      } else {
        peer.set_principal(MessageUtil::sanitizeUtf8String(uri_sans[0]));
      }
    } else {
      const auto uri_sans = ssl->uriSanPeerCertificate();
      if (uri_sans.empty()) {
        const auto dns_sans = ssl->dnsSansPeerCertificate();
        if (dns_sans.empty()) {
          peer.set_principal(MessageUtil::sanitizeUtf8String(ssl->subjectPeerCertificate()));
        } else {
          peer.set_principal(MessageUtil::sanitizeUtf8String(dns_sans[0]));
        }
      } else {
        peer.set_principal(MessageUtil::sanitizeUtf8String(uri_sans[0]));
      }
      if (include_certificate) {
        peer.set_certificate(ssl->urlEncodedPemEncodedPeerCertificate());
      }
    }
  }

  if (!service.empty()) {
    peer.set_service(MessageUtil::sanitizeUtf8String(service));
  }
}
```

`setAttrContextPeer` 填充 `AttributeContext.Peer`：根据本地或远端地址设置 IP/端口；principal 依次优先取 URI SAN、DNS SAN、Subject；包含证书时写入 URL 编码的 PEM 证书；service 经过 UTF-8 清理，并可包含证书链。外部授权服务因此能看到连接层身份材料，而不只是 HTTP 头。

### 27. HTTP 请求字段、头过滤与 body 处理

原文件 `source/extensions/filters/common/ext_authz/check_request_utils.cc` L127-210：
```cpp
void CheckRequestUtils::setHttpRequest(
    envoy::service::auth::v3::AttributeContext::HttpRequest& httpreq, uint64_t stream_id,
    const StreamInfo::StreamInfo& stream_info, const Buffer::Instance* decoding_buffer,
    const Envoy::Http::RequestHeaderMap& headers, uint64_t max_request_bytes, bool pack_as_bytes,
    bool encode_raw_headers, const MatcherSharedPtr& allowed_headers_matcher,
    const MatcherSharedPtr& disallowed_headers_matcher) {
  httpreq.set_id(std::to_string(stream_id));
  httpreq.set_method(getHeaderStr(headers.Method()));
  httpreq.set_path(getHeaderStr(headers.Path()));
  httpreq.set_host(getHeaderStr(headers.Host()));
  httpreq.set_scheme(getHeaderStr(headers.Scheme()));
  httpreq.set_size(stream_info.bytesReceived());

  if (stream_info.protocol()) {
    httpreq.set_protocol(Envoy::Http::Utility::getProtocolString(stream_info.protocol().value()));
  }

  // Fill in the headers.
  auto* mutable_headers = !encode_raw_headers ? httpreq.mutable_headers() : nullptr;
  // Calling mutable_header_map() creates the field in the request; only do so when necessary.
  auto* mutable_header_map = encode_raw_headers ? httpreq.mutable_header_map() : nullptr;

  headers.iterate([encode_raw_headers, allowed_headers_matcher, disallowed_headers_matcher,
                   mutable_headers, mutable_header_map](const Envoy::Http::HeaderEntry& e) {
    // Skip any client EnvoyAuthPartialBody header, which could interfere with internal use.
    if (e.key().getStringView() == Headers::get().EnvoyAuthPartialBody.get()) {
      return Envoy::Http::HeaderMap::Iterate::Continue;
    }

    const std::string key(e.key().getStringView());
    if (disallowed_headers_matcher != nullptr && disallowed_headers_matcher->matches(key)) {
      return Envoy::Http::HeaderMap::Iterate::Continue;
    }

    if (allowed_headers_matcher != nullptr && !allowed_headers_matcher->matches(key)) {
      return Envoy::Http::HeaderMap::Iterate::Continue;
    }

    if (encode_raw_headers) {
      headerMapAddHeader(*mutable_header_map, key, std::string(e.value().getStringView()));
    } else {
      const std::string sanitized_value =
          MessageUtil::sanitizeUtf8String(e.value().getStringView());

      if (mutable_headers->find(key) == mutable_headers->end()) {
        (*mutable_headers)[key] = sanitized_value;
      } else {
        // Merge duplicate headers.
        (*mutable_headers)[key].append(",").append(sanitized_value);
      }
    }
    return Envoy::Http::HeaderMap::Iterate::Continue;
  });

  // Set request body.
  if (max_request_bytes > 0 && decoding_buffer != nullptr) {
    const uint64_t length = std::min(decoding_buffer->length(), max_request_bytes);
    std::string data(length, 0);
    decoding_buffer->copyOut(0, length, &data[0]);

    // This pack_as_bytes flag allows us to switch the content type (bytes or string) of "body" to
    // be sent to the external authorization server without doing string encoding check (in this
    // case UTF-8 check).
    if (pack_as_bytes) {
      httpreq.set_raw_body(std::move(data));
    } else {
      httpreq.set_body(MessageUtil::sanitizeUtf8String(data));
    }

    // Add in a header to detect when a partial body is used.
    std::string partial_body_value;
    if (length != decoding_buffer->length()) {
      partial_body_value = "true";
    } else {
      partial_body_value = "false";
    }
    if (encode_raw_headers) {
      headerMapAddHeader(*mutable_header_map, Headers::get().EnvoyAuthPartialBody.get(),
                         partial_body_value);
    } else {
      (*mutable_headers)[Headers::get().EnvoyAuthPartialBody.get()] = std::move(partial_body_value);
    }
  }
}
```

`setHttpRequest` 填充 id、method、path、host、scheme、size 与 protocol；过滤客户端自带的 `x-envoy-auth-partial-body` 标志；头先按 disallowed matcher 排除，再按 allowed matcher 允许；启用 `encode_raw_headers` 时把原始头放入 `header_map` 保留原值，否则逐头做 UTF-8 清理并对重复键用逗号合并。body 长度取实际长度与 `max_request_bytes` 的较小值，`pack_as_bytes` 时放 `raw_body`，否则清理后放 `body`，并附加 `x-envoy-auth-partial-body` 标记。

### 28. `createHttpCheck` 的整体装配

原文件 `source/extensions/filters/common/ext_authz/check_request_utils.cc` L237-278：
```cpp
void CheckRequestUtils::createHttpCheck(
    const Envoy::Http::StreamDecoderFilterCallbacks* callbacks,
    const Envoy::Http::RequestHeaderMap& headers,
    Protobuf::Map<std::string, std::string>&& context_extensions,
    envoy::config::core::v3::Metadata&& metadata_context,
    envoy::config::core::v3::Metadata&& route_metadata_context,
    envoy::service::auth::v3::CheckRequest& request, uint64_t max_request_bytes, bool pack_as_bytes,
    bool encode_raw_headers, bool include_peer_certificate, bool include_tls_session,
    const Protobuf::Map<std::string, std::string>& destination_labels,
    const MatcherSharedPtr& allowed_headers_matcher,
    const MatcherSharedPtr& disallowed_headers_matcher) {

  auto attrs = request.mutable_attributes();
  const std::string service = getHeaderStr(headers.EnvoyDownstreamServiceCluster());

  // *cb->connection(), callbacks->streamInfo() and callbacks->decodingBuffer() are not qualified as
  // const.
  auto* cb = const_cast<Envoy::Http::StreamDecoderFilterCallbacks*>(callbacks);

  // The downstream connection is absent in some contexts, for example when the filter runs in an
  // upstream filter chain driven by the async client. The peer and TLS session attributes are
  // derived from the connection, so they are left unset without one.
  const auto connection = cb->connection();
  if (connection.has_value()) {
    setAttrContextPeer(*attrs->mutable_source(), *connection, service, false,
                       include_peer_certificate);
    setAttrContextPeer(*attrs->mutable_destination(), *connection, EMPTY_STRING, true,
                       include_peer_certificate);
  }
  setAttrContextRequest(*attrs->mutable_request(), cb->streamId(), cb->streamInfo(),
                        cb->decodingBuffer(), headers, max_request_bytes, pack_as_bytes,
                        encode_raw_headers, allowed_headers_matcher, disallowed_headers_matcher);

  if (include_tls_session && connection.has_value()) {
    setTLSSession(*attrs->mutable_tls_session(), *connection);
  }
  (*attrs->mutable_destination()->mutable_labels()) = destination_labels;
  // Fill in the context extensions and metadata context.
  (*attrs->mutable_context_extensions()) = std::move(context_extensions);
  (*attrs->mutable_metadata_context()) = std::move(metadata_context);
  (*attrs->mutable_route_metadata_context()) = std::move(route_metadata_context);
}
```

`createHttpCheck` 把 source/destination peer（没有连接信息时留空）、destination service（取 `x-envoy-downstream-service-cluster`）、HTTP 请求、TLS session、destination labels、context extensions 与动态/路由元数据合成完整的 `CheckRequest`。它连接了 HCM 写入的 `x-envoy-*` 上下文与外部授权服务看到的属性，因此前置头清洗和内部头信任边界会直接反映在发给授权服务的字段里。

## 静态观察与未执行声明

本篇全部节选、行号、默认值与分支说明均来自固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2` 的归档原文与官方文档静态阅读；所有调用顺序、拒绝结果与运行时交互均未在真实 Envoy 进程中复现。全部内容未安装、未编译、未启动、未执行 Envoy 或任何依赖，相关结论未执行、未实测；凡涉及运行态表现、插件扩展行为或与上游文档存在差异之处，均以归档源码文本为准并需在后续隔离环境中另行核验。
