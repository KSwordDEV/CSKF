# 拆解注释 01：请求进入 HCM、HeaderMap 与路径/Host 规范化

本篇围绕 Envoy `v1.40.2` 的 HTTP Connection Manager（HCM）请求入口、HeaderMap 存储结构、通用头与 Host 校验、HTTP/1 与 HTTP/2 请求校验、通用头校验器（UHV）与路径规范化、路径工具函数，节选 28 处上游原文并逐段说明。所有行号均对应固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`（标签 `v1.40.2`，提交日期 2026-10-27）的 `envoy-v1.40.2/` 根相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Envoy，未运行任何请求、代理或测试，结论未执行、未实测。

## 一、HCM 路径、校验默认值与 UHV 配置

### 1. HCM 路径规范化、转义斜杠与校验配置构造

原文件 `source/extensions/filters/network/http_connection_manager/config.cc` L143-176：
```cpp
#ifdef ENVOY_ENABLE_UHV
  if (!Runtime::runtimeFeatureEnabled(
          "envoy.reloadable_features.enable_universal_header_validator")) {
    // This will cause codecs to use legacy header validation and path normalization
    return nullptr;
  }
  ::envoy::config::core::v3::TypedExtensionConfig legacy_header_validator_config;
  if (!config.has_typed_header_validation_config()) {
    // If header validator is not configured ensure that the defaults match Envoy's original
    // behavior.
    ::envoy::extensions::http::header_validators::envoy_default::v3::HeaderValidatorConfig
        uhv_config;
    // By default legacy config had path normalization and merge slashes disabled.
    uhv_config.mutable_uri_path_normalization_options()->set_skip_path_normalization(
        !config.has_normalize_path() || !config.normalize_path().value());
    uhv_config.mutable_uri_path_normalization_options()->set_skip_merging_slashes(
        !config.merge_slashes());
    uhv_config.mutable_uri_path_normalization_options()->set_path_with_escaped_slashes_action(
        static_cast<
            ::envoy::extensions::http::header_validators::envoy_default::v3::HeaderValidatorConfig::
                UriPathNormalizationOptions::PathWithEscapedSlashesAction>(
            getPathWithEscapedSlashesAction(config, context)));
    uhv_config.mutable_http1_protocol_options()->set_allow_chunked_length(
        config.http_protocol_options().allow_chunked_length());
    uhv_config.set_headers_with_underscores_action(
        static_cast<::envoy::extensions::http::header_validators::envoy_default::v3::
                        HeaderValidatorConfig::HeadersWithUnderscoresAction>(
            config.common_http_protocol_options().headers_with_underscores_action()));
    uhv_config.set_strip_fragment_from_path(!Runtime::runtimeFeatureEnabled(
        "envoy.reloadable_features.http_reject_path_with_fragment"));
    legacy_header_validator_config.set_name("default_envoy_uhv_from_legacy_settings");
    std::ignore = legacy_header_validator_config.mutable_typed_config()->PackFrom(uhv_config);
  }

```

这段 `#ifdef ENVOY_ENABLE_UHV` 分支决定 HCM 如何把旧版路径与头校验字段映射到 UHV。关闭 `enable_universal_header_validator` 时返回空指针，继续走 legacy 校验与路径规范化；开启但未显式配置 `typed_header_validation_config` 时，按 legacy 的 `normalize_path`、`merge_slashes`、`path_with_escaped_slashes_action`、`allow_chunked_length`、`underscores_in_headers`、`strip_fragment_from_path` 等字段构造默认 UHV 配置。该文件顶部还定义了 `path_with_escaped_slashes_action` 的 runtime 覆盖，以及默认内部地址配置 `DefaultInternalAddressConfig`。阅读时需要区分编译开关 `ENVOY_ENABLE_UHV`、runtime 开关 `envoy.reloadable_features.enable_universal_header_validator`（固定版本默认关闭）和显式 `typed_header_validation_config` 三条路径。

### 2. HCM 的 `normalize_path` 配置

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L947-957：
```protobuf
  // Should paths be normalized according to RFC 3986 before any processing of
  // requests by HTTP filters or routing? This affects the upstream ``:path`` header
  // as well. For paths that fail this check, Envoy will respond with 400 to
  // paths that are malformed. This defaults to false currently but will default
  // true in the future. When not specified, this value may be overridden by the
  // runtime variable
  // :ref:`http_connection_manager.normalize_path<config_http_conn_man_runtime_normalize_path>`.
  // See `Normalization and Comparison <https://tools.ietf.org/html/rfc3986#section-6>`_
  // for details of normalization.
  // Note that Envoy does not perform
  // `case normalization <https://tools.ietf.org/html/rfc3986#section-6.2.2.1>`_
```

这段 proto 注释定义 `normalize_path` 位于 `common_http_protocol_options` 还是 HCM 顶层时的不同语义：放在 `common_http_protocol_options` 只作用于出站请求，放在 HCM 顶层作用于下游请求。注释同时说明其与 UHV 的路径规范化、转义斜杠编码、点段合并及 `merge_slashes` 的相互作用。该字段默认关闭；启用后可能把路径中的反斜杠转为正斜杠、解码转义斜杠、合并双斜杠并折叠点段，与路径授权规则直接相关。

### 3. HCM 的 `merge_slashes` 配置

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L963-967：
```protobuf
  // Determines if adjacent slashes in the path are merged into one before any processing of
  // requests by HTTP filters or routing. This affects the upstream ``:path`` header as well. Without
  // setting this option, incoming requests with path ``//dir///file`` will not match against route
  // with ``prefix`` match set to ``/dir``. Defaults to ``false``. Note that slash merging is not part of
  // `HTTP spec <https://tools.ietf.org/html/rfc3986>`_ and is provided for convenience.
```

`merge_slashes` 控制是否把路径中连续的正斜杠合并为单个斜杠，默认关闭。它与 `normalize_path` 相互独立：只有 `merge_slashes` 打开时，`/a//b` 这类路径才会被折叠；在 legacy 路径下，这会影响后续基于路径的路由、RBAC `url_path` 与外部授权看到的 `:path`，因此上游文档要求将路径规范化与路由/授权策略一起评估。

### 4. HCM 的转义斜杠处理动作

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L973-977：
```protobuf
  // Action to take when request URL path contains escaped slash sequences (%2F, %2f, %5C and %5c).
  // The default value can be overridden by the :ref:`http_connection_manager.path_with_escaped_slashes_action<config_http_conn_man_runtime_path_with_escaped_slashes_action>`
  // runtime variable.
  // The :ref:`http_connection_manager.path_with_escaped_slashes_action_sampling<config_http_conn_man_runtime_path_with_escaped_slashes_action_enabled>` runtime
  // variable can be used to apply the action to a portion of all requests.
```

`path_with_escaped_slashes_action` 决定路径中出现 `%2F`、`%2f`、`%5C`、`%5c` 时的处理方式，取值为保留原样、拒绝请求、转义后转发或转义后重定向。它在 legacy 路径下由 HCM 的 `maybeNormalizePath` 调用的路径工具读取，在 UHV 路径下则由 `EnvoyDefaultHeaderValidator` 的路径规范化流程读取；不同动作会让同一原始 URI 到达过滤器链时呈现不同形态。

### 5. HCM 的 `typed_header_validation_config`

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L1073-1095：
```protobuf
  // Configuration options for Header Validation (UHV).
  // UHV is an extensible mechanism for checking validity of HTTP requests as well as providing
  // normalization for request attributes, such as URI path.
  // If the typed_header_validation_config is present it overrides the following options:
  // ``normalize_path``, ``merge_slashes``, ``path_with_escaped_slashes_action``
  // ``http_protocol_options.allow_chunked_length``, ``common_http_protocol_options.headers_with_underscores_action``.
  //
  // The default UHV checks the following:
  //
  // #. HTTP/1 header map validity according to `RFC 7230 section 3.2<https://datatracker.ietf.org/doc/html/rfc7230#section-3.2>`_
  // #. Syntax of HTTP/1 request target URI and response status
  // #. HTTP/2 header map validity according to `RFC 7540 section 8.1.2<https://datatracker.ietf.org/doc/html/rfc7540#section-8.1.2`_
  // #. Syntax of HTTP/2 pseudo headers
  // #. HTTP/3 header map validity according to `RFC 9114 section 4.3 <https://www.rfc-editor.org/rfc/rfc9114.html>`_
  // #. Syntax of HTTP/3 pseudo headers
  // #. Syntax of ``Content-Length`` and ``Transfer-Encoding``
  // #. Validation of HTTP/1 requests with both ``Content-Length`` and ``Transfer-Encoding`` headers
  // #. Normalization of the URI path according to `Normalization and Comparison <https://datatracker.ietf.org/doc/html/rfc3986#section-6>`_
  //    without `case normalization <https://datatracker.ietf.org/doc/html/rfc3986#section-6.2.2.1>`_
  //
  // [#not-implemented-hide:]
  // [#extension-category: envoy.http.header_validators]
  config.core.v3.TypedExtensionConfig typed_header_validation_config = 50;
```

`typed_header_validation_config` 是 HCM 接入 UHV 的类型化扩展配置入口，扩展名对应 `envoy.extensions.http.header_validators.envoy_default`。配置它之前需要启用 UHV；未配置时，前面的 legacy 字段会按 `config.cc` 中的映射转成 UHV 配置。该字段把校验器从按协议分散的 legacy 检查，转成对请求头集合、`Host`、`:path`、fragment、转义斜杠和点段进行统一建模的链路。

### 6. 默认头校验器：下划线头动作

原文件 `api/envoy/extensions/http/header_validators/envoy_default/v3/header_validator.proto` L36-60：
```protobuf
message HeaderValidatorConfig {
  // Action to take when Envoy receives client request with header names containing underscore
  // characters.
  //
  // Underscore character is allowed in header names by RFC-7230, and this behavior is implemented
  // as a security measure due to systems that treat ``_`` and ``-`` as interchangeable. Envoy by
  // default allows client request headers with underscore characters.
  //
  // This setting provides control over how to handle such headers for security and compatibility reasons.
  enum HeadersWithUnderscoresAction {
    // Allow headers with underscores. This is the default behavior.
    ALLOW = 0;

    // Reject client request. HTTP/1 requests are rejected with the 400 status. HTTP/2 requests
    // end with the stream reset. The
    // :ref:`httpN.requests_rejected_with_underscores_in_headers <config_http_conn_man_stats_per_codec>` counter
    // is incremented for each rejected request.
    REJECT_REQUEST = 1;

    // Drop the client header with name containing underscores. The header is dropped before the filter chain is
    // invoked and as such filters will not see dropped headers. The
    // :ref:`httpN.dropped_headers_with_underscores <config_http_conn_man_stats_per_codec>` is incremented for
    // each dropped header.
    DROP_HEADER = 2;
  }
```

此段枚举 `headers_with_underscores_action` 的三种取值。`ALLOW` 为默认值，允许名称带下划线的客户端请求头；`REJECT_REQUEST` 在 HTTP/1 返回 400、在 HTTP/2 重置流，并累加拒绝计数；`DROP_HEADER` 在进入过滤器链前丢弃该头，累加丢弃计数。该检查只针对客户端请求头，不影响 Envoy 后续过滤器新增的头，也不作用于上游响应。

### 7. 默认头校验器：转义斜杠动作

原文件 `api/envoy/extensions/http/header_validators/envoy_default/v3/header_validator.proto` L68-115：
```protobuf
    // Determines the action for requests that contain ``%2F``, ``%2f``, ``%5C`` or ``%5c`` sequences in the URI path.
    // This operation occurs before URL normalization and the merge slashes transformations if they were enabled.
    //
    // Escaped slash sequences in URLs can be used for path confusion attacks, so proper handling
    // is important for security.
    enum PathWithEscapedSlashesAction {
      // Default behavior specific to implementation (i.e. Envoy) of this configuration option.
      // Envoy, by default, takes the ``KEEP_UNCHANGED`` action.
      //
      // .. note::
      //
      //   The implementation may change the default behavior at-will.
      //
      IMPLEMENTATION_SPECIFIC_DEFAULT = 0;

      // Keep escaped slashes unchanged in the URI path.
      // This preserves the original request path without any modifications to escaped sequences.
      KEEP_UNCHANGED = 1;

      // Reject client request with the 400 status. gRPC requests will be rejected with the ``INTERNAL`` (13) error code.
      // The :ref:`httpN.downstream_rq_failed_path_normalization <config_http_conn_man_stats_per_codec>` counter is incremented for each rejected request.
      //
      // This is the safest option when security is a primary concern, as it prevents any potential
      // path confusion attacks by rejecting requests with escaped slashes entirely.
      REJECT_REQUEST = 2;

      // Unescape ``%2F`` and ``%5C`` sequences and redirect the request to the new path if these sequences were present.
      // The redirect occurs after path normalization and merge slashes transformations if they were configured.
      //
      // .. note::
      //
      //   gRPC requests will be rejected with the ``INTERNAL`` (13) error code.
      //   This option minimizes possibility of path confusion exploits by forcing request with unescaped slashes to
      //   traverse all parties: downstream client, intermediate proxies, Envoy and upstream server.
      //
      // The :ref:`httpN.downstream_rq_redirected_with_normalized_path <config_http_conn_man_stats_per_codec>` counter is incremented for each
      // redirected request.
      UNESCAPE_AND_REDIRECT = 3;

      // Unescape ``%2F`` and ``%5C`` sequences.
      //
      // .. attention::
      //
      //   This option should not be enabled if intermediaries perform path based access control as
      //   it may lead to path confusion vulnerabilities.
      //
      UNESCAPE_AND_FORWARD = 4;
    }
```

此段定义 UHV 默认校验器对路径中转义斜杠（`%2F`、`%2f`、`%5C`、`%5c`）的四个取值。默认 `KEEP_UNCHANGED` 保留编码形态交给后续过滤器；`REJECT_REQUEST` 直接拒绝请求；`UNESCAPE_AND_REDIRECT` 解码斜杠并返回 307 重定向；`UNESCAPE_AND_FORWARD` 解码后转发。动作的选择会改变请求是否到达过滤器、是否发生二次请求，以及过滤器和上游看到的路径字节。

### 8. 默认头校验器：跳过规范化与合并斜杠

原文件 `api/envoy/extensions/http/header_validators/envoy_default/v3/header_validator.proto` L117-162：
```protobuf
    // Should paths be normalized according to RFC 3986?
    //
    // This operation overwrites the original request URI path and the new path is used for processing of
    // the request by HTTP filters and proxied to the upstream service.
    // Envoy will respond with 400 to requests with malformed paths that fail path normalization.
    // The default behavior is to normalize the path.
    //
    // This value may be overridden by the runtime variable
    // :ref:`http_connection_manager.normalize_path<config_http_conn_man_runtime_normalize_path>`.
    // See `Normalization and Comparison <https://datatracker.ietf.org/doc/html/rfc3986#section-6>`_
    // for details of normalization.
    //
    // .. note::
    //
    //   Envoy does not perform
    //   `case normalization <https://datatracker.ietf.org/doc/html/rfc3986#section-6.2.2.1>`_.
    //   URI path normalization can be applied to a portion of requests by setting the
    //   ``envoy_default_header_validator.path_normalization`` runtime value.
    //
    bool skip_path_normalization = 1;

    // Determines if adjacent slashes in the path are merged into one.
    //
    // This operation overwrites the original request URI path and the new path is used for processing of
    // the request by HTTP filters and proxied to the upstream service.
    // Setting this option to ``true`` will cause incoming requests with path ``//dir///file`` to not match against
    // route with ``prefix`` match set to ``/dir``. Defaults to ``false``.
    //
    // .. note::
    //
    //   Slash merging is not part of the
    //   `HTTP spec <https://datatracker.ietf.org/doc/html/rfc3986>`_ and is provided for convenience.
    //   Merging of slashes in URI path can be applied to a portion of requests by setting the
    //   ``envoy_default_header_validator.merge_slashes`` runtime value.
    //
    bool skip_merging_slashes = 2;

    // The action to take when request URL path contains escaped slash sequences (``%2F``, ``%2f``, ``%5C`` and ``%5c``).
    //
    // This operation may overwrite the original request URI path and the new path is used for processing of
    // the request by HTTP filters and proxied to the upstream service.
    //
    // The handling of escaped slashes is important for security as these sequences can be used
    // in path confusion attacks to bypass access controls.
    PathWithEscapedSlashesAction path_with_escaped_slashes_action = 3
        [(validate.rules).enum = {defined_only: true}];
```

在 UHV 默认校验器中，`skip_path_normalization` 与 `skip_merging_slashes` 都默认关闭，即默认会规范化路径并合并斜杠，这与 legacy 路径下 `normalize_path` 默认关闭不同。只有显式把 `skip_path_normalization` 设为 true 才会绕过 `normalizePathUri`；合并斜杠受 `skip_merging_slashes` 单独控制。此段还保留同义的路径转义斜杠动作配置，便于从旧字段迁移。

## 二、请求进入 HCM 的校验与 Host/路径检查

### 9. Host 必需、请求头合法性与基础路径检查

原文件 `source/common/http/conn_manager_impl.cc` L1650-1676：
```cpp
  if (!request_headers_->Host()) {
    // Require host header. For HTTP/1.1 Host has already been translated to :authority.
    sendLocalReply(Code::BadRequest, "", nullptr, std::nullopt,
                   StreamInfo::ResponseCodeDetails::get().MissingHost);
    return;
  }

  // Apply header sanity checks.
  OptRef<const absl::string_view> error = HeaderUtility::requestHeadersValid(*request_headers_);
  if (error != std::nullopt) {
    sendLocalReply(Code::BadRequest, "", nullptr, std::nullopt, *error);
    if (!response_encoder_->streamErrorOnInvalidHttpMessage()) {
      connection_manager_.handleCodecError(*error);
    }
    return;
  }

  // Check for the existence of the :path header for non-CONNECT requests, or present-but-empty
  // :path header for CONNECT requests. We expect the codec to have broken the path into pieces if
  // applicable. NOTE: Currently the HTTP/1.1 codec only does this when the allow_absolute_url flag
  // is enabled on the HCM.
  if ((!HeaderUtility::isConnect(*request_headers_) || request_headers_->Path()) &&
      request_headers_->getPathValue().empty()) {
    sendLocalReply(Code::NotFound, "", nullptr, std::nullopt,
                   StreamInfo::ResponseCodeDetails::get().MissingPath);
    return;
  }
```

这段位于 `decodeHeaders` 进入过滤器链之前的入口校验。普通请求缺少 `Host`（或 HTTP/2 `:authority`）会以 400 `MissingHost` 拒绝；`HeaderUtility::requestHeadersValid` 还会拒绝 authority 非法、method token 非法或 scheme 含逗号的请求。随后非 CONNECT 请求若路径为空，会返回 404 `MissingPath`，而不是交给后续路由。这里决定了一个请求能否带着基本合法的方法、Host 与路径进入过滤器管理器。

### 10. CONNECT-UDP 改写、绝对路径要求与 QUERY 方法检查

原文件 `source/common/http/conn_manager_impl.cc` L1678-1704：
```cpp
  // Rewrite the host of CONNECT-UDP requests.
  if (HeaderUtility::isConnectUdpRequest(*request_headers_) &&
      !HeaderUtility::rewriteAuthorityForConnectUdp(*request_headers_)) {
    sendLocalReply(Code::NotFound, "The path is incorrect for CONNECT-UDP", nullptr, std::nullopt,
                   StreamInfo::ResponseCodeDetails::get().InvalidPath);
    return;
  }

  // Currently we only support relative paths at the application layer.
  if (!request_headers_->getPathValue().empty() && request_headers_->getPathValue()[0] != '/') {
    connection_manager_.stats_.named_.downstream_rq_non_relative_path_.inc();
    sendLocalReply(Code::NotFound, "", nullptr, std::nullopt,
                   StreamInfo::ResponseCodeDetails::get().AbsolutePath);
    return;
  }

  // RFC 10008 Section 2: "Servers MUST fail the request if the Content-Type request field is
  // missing or is inconsistent with the request content." Only the missing case is enforced here;
  // whether the media type is consistent with, supported by, or processable for the request
  // content is a decision only the origin server can make. An empty field value is as absent as a
  // missing one. Section 2.1 calls for "a 4xx status code such as 400".
  if (HeaderUtility::isQuery(*request_headers_) &&
      request_headers_->getContentTypeValue().empty()) {
    sendLocalReply(Code::BadRequest, "", nullptr, std::nullopt,
                   StreamInfo::ResponseCodeDetails::get().QueryMissingContentType);
    return;
  }
```

这段包含三种入口分支：CONNECT-UDP 请求会调用 `rewriteAuthorityForConnectUdp` 处理 authority；除 OPTIONS 与 CONNECT 等特例外，路径必须以 `/` 开头，否则以 400 `AbsolutePath` 拒绝；使用 `QUERY` 方法但缺少 `Content-Type` 时也返回 400。这些检查在 legacy 或 UHV 路径规范化之前执行，保证后续规范化与路由只处理已满足基本形状的请求。

### 11. legacy 路径与 Host 规范化入口

原文件 `source/common/http/conn_manager_impl.cc` L1706-1735：
```cpp
#ifndef ENVOY_ENABLE_UHV
  // In UHV mode path normalization is done in the UHV
  // Path sanitization should happen before any path access other than the above sanity check.
  const auto action =
      ConnectionManagerUtility::maybeNormalizePath(*request_headers_, *connection_manager_.config_);
  // gRPC requests are rejected if Envoy is configured to redirect post-normalization. This is
  // because gRPC clients do not support redirect.
  if (action == ConnectionManagerUtility::NormalizePathAction::Reject ||
      (action == ConnectionManagerUtility::NormalizePathAction::Redirect &&
       Grpc::Common::hasGrpcContentType(*request_headers_))) {
    connection_manager_.stats_.named_.downstream_rq_failed_path_normalization_.inc();
    sendLocalReply(Code::BadRequest, "", nullptr, std::nullopt,
                   StreamInfo::ResponseCodeDetails::get().PathNormalizationFailed);
    return;
  } else if (action == ConnectionManagerUtility::NormalizePathAction::Redirect) {
    connection_manager_.stats_.named_.downstream_rq_redirected_with_normalized_path_.inc();
    sendLocalReply(
        Code::TemporaryRedirect, "",
        [new_path = request_headers_->Path()->value().getStringView()](
            Http::ResponseHeaderMap& response_headers) -> void {
          response_headers.addReferenceKey(Http::Headers::get().Location, new_path);
        },
        std::nullopt, StreamInfo::ResponseCodeDetails::get().PathNormalizationFailed);
    return;
  }

  ASSERT(action == ConnectionManagerUtility::NormalizePathAction::Continue);
#endif
  auto optional_port = ConnectionManagerUtility::maybeNormalizeHost(
      *request_headers_, *connection_manager_.config_, localPort());
```

在没有启用 UHV 编译路径时，这段调用 `maybeNormalizePath` 与 `maybeNormalizeHost`。路径规范化返回 `Reject` 时以 400 回复，返回 `Redirect` 时以 307 重定向，但 gRPC 请求会被改为 400；Host 规范化则处理尾部点以及 Host 头中的端口。该分支只在 `#ifndef ENVOY_ENABLE_UHV` 生效；启用 UHV 后，这些动作前移到请求头校验器，而不是在这里重复执行。

## 三、HeaderMap 结构与通用头工具

### 12. HeaderMap 的索引顺序与内存设计

原文件 `source/common/http/header_map_impl.h` L47-54：
```cpp
/**
 * Implementation of Http::HeaderMap. This is heavily optimized for performance. Roughly, when
 * headers are added to the map by string, we do a trie lookup to see if it's one of the O(1)
 * headers. If it is, we store a reference to it that can be accessed later directly via direct
 * method access. Most high performance paths use O(1) direct method access. In general, we try to
 * copy as little as possible and allocate as little as possible in any of the paths.
 */
class HeaderMapImpl : NonCopyable {
```

类注释概括了 HeaderMap 的两层存储策略：少量常用头通过内联槽位存放，查找与修改为常数时间；更多头使用链表节点并懒构建查找映射；伪头始终维护在链表前端。设计目标是在保留头顺序与重复语义的前提下减少拷贝和分配。理解这一结构有助于分析同名头合并、伪头顺序检查以及头数量上限触发点。

### 13. HeaderList 的链表与懒构建哈希索引

原文件 `source/common/http/header_map_impl.h` L207-229：
```cpp
  class HeaderList : NonCopyable {
  public:
    using HeaderNodeVector = absl::InlinedVector<HeaderNode, 1>;
    using HeaderLazyMap = absl::flat_hash_map<absl::string_view, HeaderNodeVector>;

    HeaderList() : pseudo_headers_end_(headers_.end()) {}

    template <class Key> bool isPseudoHeader(const Key& key) {
      return !key.getStringView().empty() && key.getStringView()[0] == ':';
    }

    template <class Key, class... Value> HeaderNode insert(Key&& key, Value&&... value) {
      const bool is_pseudo_header = isPseudoHeader(key);
      HeaderNode i = headers_.emplace(is_pseudo_header ? pseudo_headers_end_ : headers_.end(),
                                      std::forward<Key>(key), std::forward<Value>(value)...);
      if (!lazy_map_.empty()) {
        lazy_map_[i->key().getStringView()].push_back(i);
      }
      if (!is_pseudo_header && pseudo_headers_end_ == headers_.end()) {
        pseudo_headers_end_ = i;
      }
      return i;
    }
```

`HeaderList` 用 `HeaderNode` 链表维持插入顺序，并通过 `maybeMakeMap()` 在头数量达到阈值后延迟构建 `flat_hash_map<string_view, HeaderNodeVector>` 索引。插入伪头时会保持在链表最前并合并不允许重复的伪头；普通头可保留多个同名节点。该结构解释了为什么迭代顺序与原始头顺序相关，而按名称查找在懒构建索引后转为哈希查找。

### 14. 按名称插入头与重复头分隔符

原文件 `source/common/http/header_map_impl.cc` L234-253：
```cpp
void HeaderMapImpl::insertByKey(HeaderString&& key, HeaderString&& value) {
  auto lookup = staticLookup(key.getStringView());
  if (lookup.has_value()) {
    key.clear();
    if (*lookup.value().entry_ == nullptr) {
      maybeCreateInline(lookup.value().entry_, *lookup.value().key_, std::move(value));
    } else {
      const auto delimiter = delimiterByHeader(*lookup.value().key_);
      const uint64_t added_size =
          appendToHeader((*lookup.value().entry_)->value(), value.getStringView(), delimiter);
      addSize(added_size);
      value.clear();
    }
  } else {
    addSize(key.size() + value.size());
    HeaderNode i = headers_.insert(std::move(key), std::move(value));
    i->entry_ = i;
  }
}

```

`HeaderMapImpl::insertByKey` 先尝试静态内联头或链表索引查找。头已存在时，按 `delimiterByHeader` 选择分隔符合并值：默认逗号，`Cookie` 使用分号加空格；头不存在时再插入 `HeaderList`。这意味着同名的多值请求头在 HeaderMap 中未必保持为多个独立节点，直接决定 XFF 解析、JWT 多令牌提取、`getAllOfHeaderAsString` 合并与 ext_authz 复制头时的可见形态。

### 15. 头名称合法性检查

原文件 `source/common/http/header_utility.cc` L146-157：
```cpp
bool HeaderUtility::headerNameIsValid(absl::string_view header_key) {
  if (!header_key.empty() && header_key[0] == ':') {
    header_key.remove_prefix(1);
    if (header_key.empty()) {
      return false;
    }
  }
  // For all other header use HTTP/1 semantics. The only difference from HTTP/2 is that
  // uppercase characters are allowed. This allows HTTP filters to add header with mixed
  // case names. The HTTP/1 codec will send as is, as uppercase characters are allowed.
  // However the HTTP/2 codec will NOT convert these to lowercase when serializing the
  // header map, thus producing an invalid request.
```

`headerNameIsValid` 允许以冒号开头的伪头，也允许普通头中使用大写字母；它检查的是非法字符（含控制字符与分隔符）而不是 RFC 推荐的小写形式。HTTP/1 头会被规范化成小写，HTTP/2 之下游则受协议要求约束。该函数不包含下划线策略判断，下划线动作由后面的 `checkHeaderNameForUnderscores` 单独处理。

### 16. 请求头集合级有效性检查

原文件 `source/common/http/header_utility.cc` L454-470：
```cpp
OptRef<const absl::string_view>
HeaderUtility::requestHeadersValid(const RequestHeaderMap& headers) {
  // Make sure the host is valid.
  if (headers.Host() && !HeaderUtility::authorityIsValid(headers.Host()->value().getStringView())) {
    return SharedResponseCodeDetails::get().InvalidAuthority;
  }
  if (headers.Method()) {
    absl::string_view method = headers.Method()->value().getStringView();
    if (method.empty() || std::any_of(method.begin(), method.end(), isInvalidToken)) {
      return SharedResponseCodeDetails::get().InvalidMethod;
    }
  }
  if (headers.Scheme() && absl::StrContains(headers.Scheme()->value().getStringView(), ",")) {
    return SharedResponseCodeDetails::get().InvalidScheme;
  }
  return std::nullopt;
}
```

`requestHeadersValid` 对请求做集合级检查：要求存在合法 Host 或 authority；method 必须是合法 token；scheme 若非空不能包含逗号。它补足单头字符检查之外的语义约束，尤其防止通过重复 `:scheme` 合并出含逗号值，或借助非法 authority 影响后续路由与转发。

### 17. 逐头检查名称与值并生成拒绝细节

原文件 `source/common/http/header_utility.cc` L534-568：
```cpp
Http::Status HeaderUtility::checkValidRequestHeaders(const Http::RequestHeaderMap& headers) {
  if (disable_request_header_validation_for_tests_.load(std::memory_order_relaxed)) {
    return Http::okStatus();
  }

  const HeaderEntry* invalid_entry = nullptr;
  bool invalid_key = false;
  headers.iterate([&invalid_entry, &invalid_key](const HeaderEntry& header) -> HeaderMap::Iterate {
    if (!HeaderUtility::headerNameIsValid(header.key().getStringView())) {
      invalid_entry = &header;
      invalid_key = true;
      return HeaderMap::Iterate::Break;
    }

    if (!HeaderUtility::headerValueIsValid(header.value().getStringView())) {
      invalid_entry = &header;
      invalid_key = false;
      return HeaderMap::Iterate::Break;
    }

    return HeaderMap::Iterate::Continue;
  });

  if (invalid_entry) {
    // The header key may contain non-printable characters. Escape the key so that the error
    // details can be safely presented.
    const absl::string_view key = invalid_entry->key().getStringView();
    uint64_t extra_length = JsonEscaper::extraSpace(key);
    const std::string escaped_key = JsonEscaper::escapeString(key, extra_length);

    return absl::InvalidArgumentError(
        absl::StrCat("invalid header ", invalid_key ? "name: " : "value for: ", escaped_key));
  }
  return Http::okStatus();
}
```

`checkValidRequestHeaders` 遍历所有请求头，对名称和值分别调用合法性检查。名称非法时返回 `invalid header name` 前缀的错误；值非法时返回包含头名的 `invalid header value for:` 信息，头名经 `JsonEscaper` 转义以避免日志注入。该函数产生的错误细节会成为 HCM 拒绝请求及响应码细节的一部分，是观测非法头输入的直接依据。

### 18. 可移除/可修改头判定与下划线头动作

原文件 `source/common/http/header_utility.cc` L579-607：
```cpp
bool HeaderUtility::isRemovableHeader(absl::string_view header) {
  return (header.empty() || header[0] != ':') &&
         !absl::EqualsIgnoreCase(header, Headers::get().HostLegacy.get());
}

bool HeaderUtility::isModifiableHeader(absl::string_view header) {
  return (header.empty() || header[0] != ':') &&
         !absl::EqualsIgnoreCase(header, Headers::get().HostLegacy.get());
}

HeaderUtility::HeaderValidationResult HeaderUtility::checkHeaderNameForUnderscores(
    absl::string_view header_name,
    envoy::config::core::v3::HttpProtocolOptions::HeadersWithUnderscoresAction
        headers_with_underscores_action,
    HeaderValidatorStats& stats) {
  if (headers_with_underscores_action == envoy::config::core::v3::HttpProtocolOptions::ALLOW ||
      !HeaderUtility::headerNameContainsUnderscore(header_name)) {
    return HeaderValidationResult::ACCEPT;
  }
  if (headers_with_underscores_action ==
      envoy::config::core::v3::HttpProtocolOptions::DROP_HEADER) {
    ENVOY_LOG_MISC(debug, "Dropping header with invalid characters in its name: {}", header_name);
    stats.incDroppedHeadersWithUnderscores();
    return HeaderValidationResult::DROP;
  }
  ENVOY_LOG_MISC(debug, "Rejecting request due to header name with underscores: {}", header_name);
  stats.incRequestsRejectedWithUnderscoresInHeaders();
  return HeaderUtility::HeaderValidationResult::REJECT;
}
```

`isRemovableHeader` 与 `isModifiableHeader` 禁止移除或修改伪头以及 `Host`，这被 ext_authz 等过滤器用于约束外部授权服务对请求头的变更权限。随后 `checkHeaderNameForUnderscores` 实现 `ALLOW`、`DROP_HEADER` 与 `REJECT_REQUEST` 三种动作：丢弃时记录日志和计数，拒绝时累加计数；`ACCEPT` 表示无需处理。

## 四、HTTP/1 与 HTTP/2 请求头校验器

### 19. HTTP/1 请求行与必需头的前半校验

原文件 `source/extensions/http/header_validators/envoy_default/http1_header_validator.cc` L150-191：
```cpp
ValidationResult Http1HeaderValidator::validateRequestHeaders(const RequestHeaderMap& header_map) {
  absl::string_view path = header_map.getPathValue();
  absl::string_view host = header_map.getHostValue();
  // Step 1: verify that required pseudo headers are present. HTTP/1.1 requests requires the
  // :method header based on RFC 9112
  // https://www.rfc-editor.org/rfc/rfc9112.html#section-3:
  //
  // request-line   = method SP request-target SP HTTP-version CRLF
  //
  // The request-target will be stored in :path except for CONNECT requests which store the
  // request-target in :authority. So we only check that :method is set initially.
  if (header_map.getMethodValue().empty()) {
    return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidMethod};
  }

  // HTTP/1.1 also requires the Host header,
  // https://www.rfc-editor.org/rfc/rfc9112.html#section-3.2:
  //
  // A client MUST send a Host header field in all HTTP/1.1 request messages.
  // ...
  // A client MUST send a Host header field in an HTTP/1.1 request even if the
  // request-target is in the absolute-form
  // ...
  // If the authority component is missing or undefined for the target URI, then a
  // client MUST send a Host header field with an empty field-value.
  if (host.empty()) {
    return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidHost};
  }

  // Verify that the path and Host/:authority header matches based on the method.
  // From RFC 9112, https://www.rfc-editor.org/rfc/rfc9112.html#section-3.2.2:
  //
  // When a proxy receives a request with an absolute-form of request-target, the
  // proxy MUST ignore the received Host header field (if any) and instead replace
  // it with the host information of the request-target. A proxy that forwards
  // such a request MUST generate a new Host field-value based on the received
  // request-target rather than forward the received Host field-value.
  // ...
  // If the target URI includes an authority component, then a client MUST send a
  // field-value for Host that is identical to that authority component,
  // excluding any userinfo subcomponent and its "@" delimiter (Section 2.7.1).
  //
```

这段处理 HTTP/1 请求的起始行与必需头：method 与 Host 必须存在；OPTIONS 的路径可以是 `*`；CONNECT 请求有独立的 host、路径与长度限制。校验器先收集错误细节并转成 `RequestHeaderMapValidationFailures`，后续由 HCM 统一映射为 400 或 HTTP/2 流重置。这里还体现出 HTTP/1 请求可能缺少 scheme，因此不能直接套用 HTTP/2 的四伪头模型。

### 20. HTTP/1 请求头逐项校验与允许分块长度

原文件 `source/extensions/http/header_validators/envoy_default/http1_header_validator.cc` L195-311：
```cpp
  auto is_connect_method = ::Envoy::Http::HeaderUtility::isConnect(header_map);
  auto is_options_method = header_map.getMethodValue() == header_values_.MethodValues.Options;

  if (!is_connect_method && path.empty()) {
    // The :path is required for non-CONNECT requests.
    return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
  }

  auto path_is_asterisk = path == "*";

  // HTTP/1.1 allows for a path of "*" when for OPTIONS requests, based on RFC
  // 9112, https://www.rfc-editor.org/rfc/rfc9112.html#section-3.2.4:
  //
  // The asterisk-form of request-target is only used for a server-wide OPTIONS
  // request
  // ...
  // asterisk-form  = "*"
  if (!is_options_method && path_is_asterisk) {
    return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
  }

  // Step 2: Validate Transfer-Encoding and Content-Length headers.
  if (header_map.TransferEncoding()) {
    // CONNECT methods must not contain any content so reject the request if Transfer-Encoding or
    // Content-Length is provided, per RFC 9110,
    // https://www.rfc-editor.org/rfc/rfc9110.html#section-9.3.6:
    //
    // A CONNECT request message does not have content. The interpretation of data sent after the
    // header section of the CONNECT request message is specific to the version of HTTP in use.
    if (is_connect_method) {
      return {ValidationResult::Action::Reject,
              Http1ResponseCodeDetail::get().TransferEncodingNotAllowed};
    }

    ValidationResult result = validateContentLengthAndTransferEncoding(header_map);
    if (!result.ok()) {
      return result;
    }
  }

  if (header_map.ContentLength() && header_map.getContentLengthValue() != "0" &&
      is_connect_method) {
    // A content length in a CONNECT request is malformed
    return {ValidationResult::Action::Reject,
            Http1ResponseCodeDetail::get().ContentLengthNotAllowed};
  }

  // Step 3: Normalize and validate :path header
  if (is_connect_method) {
    // The :authority must be authority-form for CONNECT method requests. From RFC
    // 9112: https://www.rfc-editor.org/rfc/rfc9112.html#section-3.2.3:
    //
    // The "authority-form" of request-target is only used for CONNECT requests (Section 9.3.6 of
    // [HTTP]). It consists of only the uri-host and port number of the tunnel destination,
    // separated by a colon (":").
    //
    //    authority-form = uri-host ":" port
    //
    // When making a CONNECT request to establish a tunnel through one or more proxies, a client
    // MUST send only the host and port of the tunnel destination as the request-target. The client
    // obtains the host and port from the target URI's authority component, except that it sends
    // the scheme's default port if the target URI elides the port. For example, a CONNECT request
    // to "http://www.example.com" looks like the following:
    //
    //    CONNECT www.example.com:80 HTTP/1.1
    //    Host: www.example.com
    //
    // Also from RFC 9110, the CONNECT request-target must have a valid port number,
    // https://www.rfc-editor.org/rfc/rfc9110.html#section-9.3.6:
    //
    // A server MUST reject a CONNECT request that targets an empty or invalid port number,
    // typically by responding with a 400 (Bad Request) status code
    //
    // This is a lazy check to see that the port delimiter exists because the actual host and
    // port value will be validated later on. For a host in reg-name form the delimiter existence
    // check is sufficient. For IPv6, we need to verify that the port delimiter occurs *after* the
    // IPv6 address (following a "]" character).
    std::size_t port_delim = host.rfind(':');
    if (port_delim == absl::string_view::npos || port_delim == 0) {
      // The uri-host is missing the port
      return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidHost};
    }

    if (host.at(0) == '[' && host.at(port_delim - 1) != ']') {
      // This is an IPv6 address and we would expect to see the closing "]" bracket just prior to
      // the port delimiter.
      return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidHost};
    }

    if (!path.empty()) {
      // CONNECT requests must not have a :path specified
      return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
    }
  }

  // Step 4: Verify each request header
  std::string reject_details;
  header_map.iterate([this, &reject_details](const ::Envoy::Http::HeaderEntry& header_entry)
                         -> ::Envoy::Http::HeaderMap::Iterate {
    const auto& header_name = header_entry.key();
    const auto& header_value = header_entry.value();

    auto entry_result = validateRequestHeaderEntry(header_name, header_value);
    if (!entry_result.ok()) {
      reject_details = static_cast<std::string>(entry_result.details());
    }

    return reject_details.empty() ? ::Envoy::Http::HeaderMap::Iterate::Continue
                                  : ::Envoy::Http::HeaderMap::Iterate::Break;
  });

  if (!reject_details.empty()) {
    return {ValidationResult::Action::Reject, reject_details};
  }

  return ValidationResult::success();
}
```

后半段对其他请求头逐一调用 `validateGenericHeaderName`、`validateGenericHeaderValue`、`validateHostHeader`、`validatePathHeaderCharacters` 等检查；对 CONNECT 请求还额外限制不能同时出现 `Transfer-Encoding` 与非零 `Content-Length`，Host 必须是 `host:port` 形态且路径为空。遇到不合法项会记录失败原因并返回失败集合，未设置 `allow_chunked_length` 时 `Content-Length` 与分块编码的并存也会被约束。

### 21. HTTP/2 伪头集合与 CONNECT 形态检查

原文件 `source/extensions/http/header_validators/envoy_default/http2_header_validator.cc` L161-242：
```cpp
ValidationResult
Http2HeaderValidator::validateRequestHeaders(const ::Envoy::Http::RequestHeaderMap& header_map) {
  static const absl::node_hash_set<absl::string_view> kAllowedPseudoHeadersForConnect = {
      ":method", ":authority"};

  static const absl::node_hash_set<absl::string_view> kAllowedPseudoHeadersForExtendedConnect = {
      ":method", ":scheme", ":authority", ":path", ":protocol"};

  static const absl::node_hash_set<absl::string_view> kAllowedPseudoHeaders = {
      ":method", ":scheme", ":authority", ":path"};

  absl::string_view path = header_map.getPathValue();

  // Step 1: verify that required pseudo headers are present.
  //
  // The method pseudo header is always mandatory.
  if (header_map.getMethodValue().empty()) {
    stats_.incMessagingError();
    return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidMethod};
  }

  // The CONNECT method with the ":protocol" header is called the extended CONNECT and covered in
  // https://datatracker.ietf.org/doc/html/rfc8441#section-4
  // For the purposes of header validation the extended CONNECT is treated as generic (non CONNECT)
  // HTTP/2 requests.
  const bool is_standard_connect_request = HeaderUtility::isStandardConnectRequest(header_map);
  const bool is_extended_connect_request = HeaderUtility::isExtendedH2ConnectRequest(header_map);
  auto is_options_request = header_map.getMethodValue() == header_values_.MethodValues.Options;
  bool path_is_empty = path.empty();
  bool path_is_asterisk = path == "*";
  bool path_is_absolute = !path_is_empty && path.at(0) == '/';

  if (!is_standard_connect_request && (header_map.getSchemeValue().empty() || path_is_empty)) {
    // If this is not a connect request, then we also need the scheme and path pseudo headers.
    // This is based on RFC 9113, https://www.rfc-editor.org/rfc/rfc9113#section-8.3.1:
    //
    // All HTTP/2 requests MUST include exactly one valid value for the ":method", ":scheme", and
    // ":path" pseudo-header fields, unless they are CONNECT requests (Section 8.5). An HTTP
    // request that omits mandatory pseudo-header fields is malformed (Section 8.1.1).
    auto details = path_is_empty ? UhvResponseCodeDetail::get().InvalidUrl
                                 : UhvResponseCodeDetail::get().InvalidScheme;
    return {ValidationResult::Action::Reject, details};
  } else if (is_standard_connect_request) {
    // If this is a CONNECT request, :path and :scheme must be empty and :authority must be
    // provided. This is based on RFC 9113,
    // https://www.rfc-editor.org/rfc/rfc9113#section-8.5:
    //
    //  * The ":method" pseudo-header field is set to CONNECT.
    //  * The ":scheme" and ":path" pseudo-header fields MUST be omitted.
    //  * The ":authority" pseudo-header field contains the host and port to connect to (equivalent
    //    to the authority-form of the request-target of CONNECT requests; see Section 3.2.3 of
    //    [HTTP/1.1]).
    absl::string_view details;
    if (!path_is_empty) {
      details = UhvResponseCodeDetail::get().InvalidUrl;
    } else if (!header_map.getSchemeValue().empty()) {
      details = UhvResponseCodeDetail::get().InvalidScheme;
    } else if (header_map.getHostValue().empty()) {
      details = UhvResponseCodeDetail::get().InvalidHost;
    }

    if (!details.empty()) {
      return {ValidationResult::Action::Reject, details};
    }
  }

  // Step 2: Validate and normalize the :path pseudo header
  if (!path_is_absolute && !is_standard_connect_request &&
      (!is_options_request || !path_is_asterisk)) {
    // The :path must be in absolute-form or, for an OPTIONS request, in asterisk-form. This is
    // based on RFC 9113, https://www.rfc-editor.org/rfc/rfc9113#section-8.3.1:
    //
    // This pseudo-header field MUST NOT be empty for "http" or "https" URIs; "http" or "https"
    // URIs that do not contain a path component MUST include a value of '/'. The exceptions to
    // this rule are:
    //
    // * an OPTIONS request for an "http" or "https" URI that does not include a path component;
    //   these MUST include a ":path" pseudo-header field with a value of '*' (see Section 7.1 of
    //   [HTTP]).
    // * CONNECT requests (Section 8.5), where the ":path" pseudo-header field is omitted.
    return {ValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
  }
```

这段校验 HTTP/2 请求的伪头组合：普通请求需要 `:method`、`:scheme`、`:authority` 与 `:path`；标准 CONNECT 只允许 `:method` 与 `:authority`，且 scheme 与 path 必须为空；扩展 CONNECT 则允许携带 `:protocol`、`:scheme` 与 `:path`。校验器同时检查伪头顺序与重复，并拒绝无法识别的伪头。伪头集合的组合差异直接影响过滤器看到的请求属性与路由匹配。

### 22. HTTP/2 普通请求路径与 authority 约束

原文件 `source/extensions/http/header_validators/envoy_default/http2_header_validator.cc` L255-291：
```cpp
  header_map.iterate(
      [this, &reject_details, &allowed_headers](
          const ::Envoy::Http::HeaderEntry& header_entry) -> ::Envoy::Http::HeaderMap::Iterate {
        const auto& header_name = header_entry.key();
        const auto& header_value = header_entry.value();
        const auto& string_header_name = header_name.getStringView();
        bool is_pseudo_header =
            string_header_name.empty() ? false : string_header_name.at(0) == ':';

        if (is_pseudo_header && !allowed_headers.contains(string_header_name)) {
          // Reject unrecognized or unallowed pseudo header name, from RFC 9113,
          // https://www.rfc-editor.org/rfc/rfc9113#section-8.3:
          //
          // Pseudo-header fields are only valid in the context in which they are defined.
          // Pseudo-header fields defined for requests MUST NOT appear in responses; pseudo-header
          // fields defined for responses MUST NOT appear in requests. Pseudo-header fields MUST
          // NOT appear in a trailer section. Endpoints MUST treat a request or response that
          // contains undefined or invalid pseudo-header fields as malformed (Section 8.1.1).
          reject_details = UhvResponseCodeDetail::get().InvalidPseudoHeader;
        } else {
          auto entry_result = validateRequestHeaderEntry(header_name, header_value);
          if (!entry_result.ok()) {
            reject_details = static_cast<std::string>(entry_result.details());
          }
        }

        return reject_details.empty() ? ::Envoy::Http::HeaderMap::Iterate::Continue
                                      : ::Envoy::Http::HeaderMap::Iterate::Break;
      });

  if (!reject_details.empty()) {
    stats_.incMessagingError();
    return {ValidationResult::Action::Reject, reject_details};
  }

  return ValidationResult::success();
}
```

普通 HTTP/2 请求必须具备非空 scheme 与非空 path，path 需为绝对形式或 OPTIONS 的 `*`；标准 CONNECT 的 authority 必须存在，集合同样要符合前述限制。任何不合法的伪头名称或取值都会生成失败项，最终让 HCM 返回 400 或重置 HTTP/2 流。该段说明即便请求没有 HTTP/1 请求行，`:method`、`:path` 与 `:authority` 仍会被严格约束。

## 五、通用头校验器、Host 校验与路径规范化

### 23. 通用头名称校验与下划线动作

原文件 `source/extensions/http/header_validators/envoy_default/header_validator.cc` L174-223：
```cpp
HeaderValidator::validateGenericHeaderName(const HeaderString& name) {
  // Verify that the header name is valid. This also honors the underscore in
  // header configuration setting.
  //
  // From RFC 9110, https://www.rfc-editor.org/rfc/rfc9110.html#section-5.1:
  //
  // header-field   = field-name ":" OWS field-value OWS
  // field-name     = token
  // token          = 1*tchar
  //
  // tchar          = "!" / "#" / "$" / "%" / "&" / "'" / "*"
  //                / "+" / "-" / "." / "^" / "_" / "`" / "|" / "~"
  //                / DIGIT / ALPHA
  //                ; any VCHAR, except delimiters
  const auto& key_string_view = name.getStringView();
  // This header name is initially invalid if the name is empty.
  if (key_string_view.empty()) {
    return {HeaderEntryValidationResult::Action::Reject,
            UhvResponseCodeDetail::get().EmptyHeaderName};
  }

  const bool reject_header_names_with_underscores =
      config_.headers_with_underscores_action() == HeaderValidatorConfig::REJECT_REQUEST;
  bool is_valid = true;
  bool reject_due_to_underscore = false;
  char c = '\0';

  for (auto iter = key_string_view.begin();
       iter != key_string_view.end() && is_valid && !reject_due_to_underscore; ++iter) {
    c = *iter;
    if (c != '_') {
      is_valid &= ::Envoy::Http::CharTables::kGenericHeaderName.hasChar(c);
    } else {
      reject_due_to_underscore = reject_header_names_with_underscores;
    }
  }

  if (!is_valid) {
    return {HeaderEntryValidationResult::Action::Reject,
            UhvResponseCodeDetail::get().InvalidNameCharacters};
  }

  if (reject_due_to_underscore) {
    stats_.incRequestsRejectedWithUnderscoresInHeaders();
    return {HeaderEntryValidationResult::Action::Reject,
            UhvResponseCodeDetail::get().InvalidUnderscore};
  }

  return HeaderEntryValidationResult::success();
}
```

`validateGenericHeaderName` 拒绝空名称，检查合法字符集，并在 `REJECT_REQUEST` 模式下对含下划线的头累加拒绝计数并返回失败；此外还会处理保留的前缀或特殊名称规则。与 `HeaderUtility` 的基础字符检查相比，这里直接承载 HCM 的头下划线策略，从而让同一个请求在 legacy 与 UHV 路径下可能得到不同处理时机。

### 24. Host 头字符与端口校验

原文件 `source/extensions/http/header_validators/envoy_default/header_validator.cc` L271-325：
```cpp
HeaderValidator::validateHostHeader(const HeaderString& value) {
  // From RFC 9110, https://www.rfc-editor.org/rfc/rfc9110.html#section-7.2,
  // and RFC 3986, https://datatracker.ietf.org/doc/html/rfc3986#section-3.2.2:
  //
  // Host       = uri-host [ ":" port ]
  // uri-host   = IP-literal / IPv4address / reg-name
  const auto host = value.getStringView();
  if (host.empty()) {
    return {HeaderValueValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidHost};
  }

  // Check if the host/:authority contains the deprecated userinfo component. This is based on RFC
  // 9110, https://www.rfc-editor.org/rfc/rfc9110.html#section-4.2.4:
  //
  // Before making use of an "http" or "https" URI reference received from an untrusted source, a
  // recipient SHOULD parse for userinfo and treat its presence as an error; it is likely being
  // used to obscure the authority for the sake of phishing attacks.
  auto user_info_delimiter = host.find('@');
  if (user_info_delimiter != absl::string_view::npos) {
    // :authority cannot contain user info, reject the header
    return {HeaderValueValidationResult::Action::Reject,
            UhvResponseCodeDetail::get().InvalidHostDeprecatedUserInfo};
  }

  // Determine if the host is in IPv4, reg-name, or IPv6 form.
  auto result = host.at(0) == '[' ? validateHostHeaderIPv6(host) : validateHostHeaderRegName(host);
  if (!result.ok()) {
    return {HeaderValueValidationResult::Action::Reject, result.details()};
  }

  const auto port_string = result.portAndDelimiter();
  if (!port_string.empty()) {
    // Validate the port, which will be in the form of ":<uint16_t>"
    bool is_valid = true;
    if (port_string.at(0) != ':') {
      // The port must begin with ":"
      is_valid = false;
    } else {
      // parse the port number
      std::uint16_t port_int{};
      auto result = fromChars(port_string.substr(1), port_int);
      if (result.ec != std::errc() || result.ptr != (port_string.data() + port_string.size()) ||
          port_int == 0) {
        is_valid = false;
      }
    }

    if (!is_valid) {
      return {HeaderValueValidationResult::Action::Reject,
              UhvResponseCodeDetail::get().InvalidHost};
    }
  }

  return HeaderValueValidationResult::success();
}
```

`validateHostHeader` 依次检查空 Host、已废弃的 `userinfo@host` 形态（含 `@` 会以 `InvalidHostDeprecatedUserInfo` 拒绝）、IPv6 字面量与注册名、以及端口格式。端口必须以冒号分隔且为 1 到 65535，不允许端口 0 或非数字。Host 是否合法影响虚拟主机路由、`strip_trailing_host_dot`、`strip_host_port` 与上游 Host 重写，故该检查位于路由之前。

### 25. 路径与查询字符集、fragment 处理

原文件 `source/extensions/http/header_validators/envoy_default/header_validator.cc` L416-477：
```cpp
HeaderValidator::validatePathHeaderCharacters(const HeaderString& value) {
  return validatePathHeaderCharacterSet(value, kPathHeaderCharTable,
                                        ::Envoy::Http::CharTables::kUriQueryAndFragment);
}

HeaderValidator::HeaderValueValidationResult HeaderValidator::validatePathHeaderCharacterSet(
    const HeaderString& value, const ::Envoy::Http::CharTable& allowed_path_characters,
    const ::Envoy::Http::CharTable& allowed_query_fragment_characters) {
  static const HeaderValueValidationResult bad_path_result{
      HeaderValueValidationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
  const auto& path = value.getStringView();
  if (path.empty()) {
    return bad_path_result;
  }

  auto iter = path.begin();
  auto end = path.end();

  // Validate the path component of the URI
  for (; iter != end; ++iter) {
    if (*iter == '?' || *iter == '#') {
      // This is the start of the query or fragment portion of the path which uses a different
      // character table.
      break;
    }

    if (!allowed_path_characters.hasChar(*iter)) {
      return bad_path_result;
    }
  }

  if (iter != end && *iter == '?') {
    // Validate the query component of the URI
    ++iter;
    for (; iter != end; ++iter) {
      if (*iter == '#') {
        break;
      }

      if (!allowed_query_fragment_characters.hasChar(*iter)) {
        return bad_path_result;
      }
    }
  }

  if (iter != end) {
    ASSERT(*iter == '#');
    if (!config_.strip_fragment_from_path()) {
      return {HeaderValueValidationResult::Action::Reject,
              UhvResponseCodeDetail::get().FragmentInUrlPath};
    }
    // Validate the fragment component of the URI
    ++iter;
    for (; iter != end; ++iter) {
      if (!allowed_query_fragment_characters.hasChar(*iter)) {
        return bad_path_result;
      }
    }
  }

  return HeaderValueValidationResult::success();
}
```

这段对 `:path` 做字符级校验：路径为空直接失败；按 `?` 拆成路径与查询，分别套用允许字符集；遇到 `#` 时若 `strip_fragment_from_path` 为 false 则以 `FragmentInUrlPath` 拒绝，设为 true 则校验 fragment 字符集后允许后续剥离。该分支解释了为什么携带 fragment 的 URI 在默认 UHV 配置下会在进入过滤器链前被拒绝。

### 26. 路径规范化前的 OPTIONS、CONNECT 与绝对路径判断

原文件 `source/extensions/http/header_validators/envoy_default/path_normalizer.cc` L163-177：
```cpp
PathNormalizer::PathNormalizationResult
PathNormalizer::normalizePathUri(RequestHeaderMap& header_map) const {
  // Parse and normalize the :path header and update it in the map. From RFC 9112,
  // https://www.rfc-editor.org/rfc/rfc9112.html#section-3.2:
  //
  // request-target = origin-form
  //                / absolute-form
  //                / authority-form
  //                / asterisk-form
  //
  // origin-form    = absolute-path [ "?" query ]
  // absolute-form  = absolute-URI
  // authority-form = uri-host ":" port
  // asterisk-form  = "*"
  //
```

`normalizePathUri` 在前半段处理几个直接返回的特殊形态：OPTIONS 的 `*` 直接成功；标准 CONNECT 的空路径直接成功、非空则拒绝；其他请求若路径不以 `/` 开头也会被拒绝。只有通过这里的形状判断，路径才会继续拆分成路径部分与查询部分并进入解码、合并斜杠和折叠点段的各阶段。

### 27. 路径分段规范化、转义斜杠与重定向结果

原文件 `source/extensions/http/header_validators/envoy_default/path_normalizer.cc` L179-277：
```cpp
  const auto original_path = header_map.getPathValue();
  if (original_path == "*" &&
      header_map.getMethodValue() == ::Envoy::Http::Headers::get().MethodValues.Options) {
    // asterisk-form, only valid for OPTIONS request
    return PathNormalizationResult::success();
  }

  if (HeaderUtility::isStandardConnectRequest(header_map)) {
    // The :path can only be empty for standard CONNECT methods, where the request-target is in
    // authority-form for HTTP/1 requests, or :path is empty for HTTP/2 requests.
    if (original_path.empty()) {
      return PathNormalizationResult::success();
    }
    return {PathNormalizationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
  }

  if (original_path.empty() || original_path.at(0) != '/') {
    return {PathNormalizationResult::Action::Reject, UhvResponseCodeDetail::get().InvalidUrl};
  }

  // Split the path and the query parameters / fragment component.
  auto [path_view, query] = splitPathAndQueryParams(original_path);
  // Make a copy of the original path and then create a readonly string_view to it. The string_view
  // is used for optimized sub-strings and the path is modified in place.
  std::string path{path_view.data(), path_view.length()};

  // Start normalizing the path.
  bool redirect = false;

  // Path normalization is based on RFC 3986:
  // https://datatracker.ietf.org/doc/html/rfc3986#section-3.3
  //
  // SPELLCHECKER(off)
  // path          = path-abempty    ; begins with "/" or is empty
  //               / path-absolute   ; begins with "/" but not "//"
  //               / path-noscheme   ; begins with a non-colon segment
  //               / path-rootless   ; begins with a segment
  //               / path-empty      ; zero characters
  //
  // path-abempty  = *( "/" segment )
  // path-absolute = "/" [ segment-nz *( "/" segment ) ]
  // path-noscheme = segment-nz-nc *( "/" segment )
  // path-rootless = segment-nz *( "/" segment )
  // path-empty    = 0<pchar>
  // segment       = *pchar
  // segment-nz    = 1*pchar
  // segment-nz-nc = 1*( unreserved / pct-encoded / sub-delims / "@" )
  //               ; non-zero-length segment without any colon ":"
  //
  // pchar         = unreserved / pct-encoded / sub-delims / ":" / "@"
  // SPELLCHECKER(on)
  {
    // pass 1: normalize and decode percent-encoded octets
    const auto result = decodePass(path);
    if (result.action() == PathNormalizationResult::Action::Reject) {
      return result;
    }

    redirect |= result.action() == PathNormalizationResult::Action::Redirect;
  }

  // The `envoy.uhv.allow_non_compliant_characters_in_path` flag allows the \ (back slash)
  // character, which legacy path normalization was changing to / (forward slash).
  if (config_overrides_.allow_non_compliant_characters_in_path_) {
    translateBackToForwardSlashes(path);
  }

  if (!config_.uri_path_normalization_options().skip_merging_slashes()) {
    // pass 2: merge duplicate slashes (if configured to do so)
    const auto result = mergeSlashesPass(path);
    if (result.action() == PathNormalizationResult::Action::Reject) {
      return result;
    }

    redirect |= result.action() == PathNormalizationResult::Action::Redirect;
  }

  {
    // pass 3: collapse dot and dot-dot segments
    const auto result = collapseDotSegmentsPass(path);
    if (result.action() == PathNormalizationResult::Action::Reject) {
      return result;
    }

    redirect |= result.action() == PathNormalizationResult::Action::Redirect;
  }

  absl::string_view normalized_path{path};
  // Update the :path header. We need to honor the normalized path and the original query/fragment
  // components.
  header_map.setPath(absl::StrCat(normalized_path, query));

  if (redirect) {
    return {PathNormalizationResult::Action::Redirect,
            ::Envoy::Http::PathNormalizerResponseCodeDetail::get().RedirectNormalized};
  }

  return PathNormalizationResult::success();
}
```

这段按顺序执行路径解码、`translateBackToForwardSlashes`（仅在配置允许非合规字符时把反斜杠转为正斜杠）、可选 `mergeSlashesPass` 与 `collapseDotSegmentsPass`，最后把规范化结果连同原始查询写回 `:path`。遇到转义斜杠动作 `UNESCAPE_AND_REDIRECT` 时会返回重定向结果，HCM 随后发送 307（gRPC 改为 400）；解码时还会处理 `%00` 与百分号编码合法性。

### 28. legacy 路径工具 `canonicalPath`

原文件 `source/common/http/path_utility.cc` L33-61：
```cpp
bool PathUtil::canonicalPath(RequestHeaderMap& headers) {
  ASSERT(headers.Path());
  if (Runtime::runtimeFeatureEnabled(
          "envoy.reloadable_features.strip_dotdot_segments_with_parameters")) {
    stripParametersFromDotSegments(headers);
  }
  const auto original_path = headers.getPathValue();
  // canonicalPath is supposed to apply on path component in URL instead of :path header
  const auto query_pos = original_path.find('?');
  auto normalized_path_opt = canonicalizePath(
      query_pos == original_path.npos
          ? original_path
          : absl::string_view(original_path.data(), query_pos) // '?' is not included
  );

  if (!normalized_path_opt.has_value()) {
    return false;
  }
  auto& normalized_path = normalized_path_opt.value();
  const absl::string_view query_suffix =
      query_pos == original_path.npos
          ? absl::string_view{}
          : absl::string_view{original_path.data() + query_pos, original_path.size() - query_pos};
  if (!query_suffix.empty()) {
    normalized_path.insert(normalized_path.end(), query_suffix.begin(), query_suffix.end());
  }
  headers.setPath(normalized_path);
  return true;
}
```

`PathUtil::canonicalPath` 负责 legacy 路径规范化：先按 runtime 开关决定是否从 `..;`、`.;` 这类带参数的点段中剥离参数，再只对 `?` 之前的路径做清理，保留查询后缀；遇到不合法转义或无法处理的形式会返回 false。该函数与 `mergeSlashes`、`unescapeSlashes`、`removePathParameters` 等工具共同构成 legacy `maybeNormalizePath` 的底层语义，也影响 RBAC 对 `url_path` 的匹配。

## 静态观察与未执行声明

本篇全部节选、行号、默认值与分支说明均来自固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2` 的归档原文与官方文档静态阅读；所有调用顺序、拒绝结果与运行时交互均未在真实 Envoy 进程中复现。全部内容未安装、未编译、未启动、未执行 Envoy 或任何依赖，相关结论未执行、未实测；凡涉及运行态表现、插件扩展行为或与上游文档存在差异之处，均以归档源码文本为准并需在后续隔离环境中另行核验。
