# 拆解注释 04：JWT 提取、验签与 requirement 决策

本篇围绕 Envoy `v1.40.2` 的 JWT 认证过滤器（jwt_authn），覆盖过滤器入口与失败响应、配置解析与规则匹配、令牌提取位置、路由 matcher、Authenticator 的验证顺序与缓存、claim 转请求头、requirement 组合器（provider、requires_any、requires_all、allow_missing/allow_failed、extract_only）、JWKS/本地 JWT 缓存以及 JWT 解析、算法集合、audience 与签名校验，节选 28 处上游原文并逐段说明。所有行号均对应固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`（标签 `v1.40.2`，提交日期 2026-10-27）的 `envoy-v1.40.2/` 根相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Envoy，未运行任何 JWT 校验、代理或测试，结论未执行、未实测。

## 一、过滤器入口、规则解析与失败响应

### 1. `decodeHeaders`：清理头、CORS 预检与规则选择

原文件 `source/extensions/filters/http/jwt_authn/filter.cc` L52-110：
```cpp
Http::FilterHeadersStatus Filter::decodeHeaders(Http::RequestHeaderMap& headers, bool) {
  ENVOY_STREAM_LOG(debug, "Called Filter : {}", *decoder_callbacks_, __func__);

  state_ = Calling;
  stopped_ = false;

  // Sanitize before any bypass decision when the reloadable feature is enabled (default).
  // Payload and claim headers are reserved for values this filter writes after verification;
  // leaving client-supplied values in place on no-verifier paths (empty requires, per-route
  // disabled, CORS preflight) would forward spoofed identity upstream.
  config_->sanitizePayloadHeaders(headers);

  if (config_->bypassCorsPreflightRequest() && isCorsPreflightRequest(headers)) {
    // The CORS preflight doesn't include user credentials, bypass regardless of JWT requirements.
    // See http://www.w3.org/TR/cors/#cross-origin-request-with-preflight.
    ENVOY_STREAM_LOG(debug, "CORS preflight request bypassed regardless of JWT requirements",
                     *decoder_callbacks_);
    stats_.cors_preflight_bypassed_.inc();
    onComplete(Status::Ok);
    return Http::FilterHeadersStatus::Continue;
  }

  const Verifier* verifier = nullptr;
  const auto* per_route_config =
      Http::Utility::resolveMostSpecificPerFilterConfig<PerRouteFilterConfig>(decoder_callbacks_);
  if (per_route_config != nullptr) {
    std::string error_msg;
    std::tie(verifier, error_msg) = config_->findPerRouteVerifier(*per_route_config);
    if (!error_msg.empty()) {
      stats_.denied_.inc();
      state_ = Responded;
      decoder_callbacks_->sendLocalReply(
          Http::Code::Forbidden,
          config_.get()->stripFailureResponse()
              ? ""
              : absl::StrCat("Failed JWT authentication: ", error_msg),
          nullptr, std::nullopt, generateRcDetails(error_msg));
      return Http::FilterHeadersStatus::StopIteration;
    }
  } else {
    verifier = config_->findVerifier(headers, *decoder_callbacks_->streamInfo().filterState());
  }

  if (verifier == nullptr) {
    onComplete(Status::Ok);
  } else {
    original_uri_ = Http::Utility::buildOriginalUri(headers, MaximumUriLength);
    // Verify the JWT, onComplete() will be called when completed.
    context_ = Verifier::createContext(headers, decoder_callbacks_->activeSpan(), this);
    verifier->verify(context_);
  }

  if (state_ == Complete) {
    return Http::FilterHeadersStatus::Continue;
  }
  ENVOY_STREAM_LOG(debug, "Called Filter : {} Stop", *decoder_callbacks_, __func__);
  stopped_ = true;
  return Http::FilterHeadersStatus::StopIteration;
}
```

`decodeHeaders` 先调用 `sanitizePayloadHeaders` 清理请求头，即使在不需要验证的 bypass 路径也会移除保留的 payload/claim 头，防止客户端伪造。随后若开启 CORS 预检绕过且请求为带 Origin 与 Access-Control-Request-Method 的 OPTIONS，则记 `cors_preflight_bypassed` 并放行。接着解析 per-route 配置，错误时返回 403 并生成 `Failed JWT authentication:` body（可被 `strip_failure_response` 清空）；否则调用 `findVerifier`，无匹配或显式禁用时放行，有 verifier 时构造原始 URI 与上下文并启动 verify，未立即完成则停止迭代等待异步回调。

### 2. `onComplete`：401/403、WWW-Authenticate 与统计

原文件 `source/extensions/filters/http/jwt_authn/filter.cc` L119-155：
```cpp
void Filter::onComplete(const Status& status) {
  ENVOY_STREAM_LOG(debug, "Jwt authentication completed with: {}", *decoder_callbacks_,
                   JwtVerify::getStatusString(status));
  // This stream has been reset, abort the callback.
  if (state_ == Responded) {
    return;
  }
  if (Status::Ok != status) {
    stats_.denied_.inc();
    state_ = Responded;
    // verification failed
    Http::Code code =
        status == Status::JwtAudienceNotAllowed ? Http::Code::Forbidden : Http::Code::Unauthorized;
    // return failure reason as message body
    if (config_.get()->stripFailureResponse()) {
      decoder_callbacks_->sendLocalReply(code, "", nullptr, std::nullopt,
                                         generateRcDetails(JwtVerify::getStatusString(status)));
      return;
    }
    decoder_callbacks_->sendLocalReply(
        code, JwtVerify::getStatusString(status),
        [uri = this->original_uri_, status](Http::ResponseHeaderMap& headers) {
          std::string value = absl::StrCat("Bearer realm=\"", uri, "\"");
          if (status != Status::JwtMissed) {
            absl::StrAppend(&value, InvalidTokenErrorString);
          }
          headers.setCopy(Http::Headers::get().WWWAuthenticate, value);
        },
        std::nullopt, generateRcDetails(JwtVerify::getStatusString(status)));
    return;
  }
  stats_.allowed_.inc();
  state_ = Complete;
  if (stopped_) {
    decoder_callbacks_->continueDecoding();
  }
}
```

`onComplete` 收到已响应状态直接返回；非 OK 时增加 denied 计数，`JwtAudienceNotAllowed` 返回 403，其余验证失败返回 401；若配置 `strip_failure_response` 则清空响应体。响应体为状态字符串，响应头包含 `WWW-Authenticate: Bearer realm="<uri>"`，非 `JwtMissed` 时再追加 `error="invalid_token"`。OK 时增加 allowed 计数并继续解码。该函数决定 JWT 失败时客户端看到的 HTTP 状态、响应头与响应体。

### 3. `sanitizePayloadHeaders` 与 `findVerifier` 的查找顺序

原文件 `source/extensions/filters/http/jwt_authn/filter_config.h` L96-125：
```cpp
  void sanitizePayloadHeaders(Http::RequestHeaderMap& headers) const override {
    // Behavior change vs pre-filter-wide sanitization: guard so operators can
    // disable during rollout if a deployment relied on client-supplied payload
    // / claim headers on bypass paths.
    if (header_sanitizer_ != nullptr &&
        Runtime::runtimeFeatureEnabled(
            "envoy.reloadable_features.jwt_authn_sanitize_payload_headers_filter_wide")) {
      header_sanitizer_->sanitizeHeaders(headers);
    }
  }

  const Verifier* findVerifier(const Http::RequestHeaderMap& headers,
                               const StreamInfo::FilterState& filter_state) const override {
    for (const auto& [matcher, verifier] : rule_pairs_) {
      if (matcher->matches(headers)) {
        return verifier.get();
      }
    }
    if (!filter_state_name_.empty() && !filter_state_verifiers_.empty()) {
      if (auto state = filter_state.getDataReadOnly<Router::StringAccessor>(filter_state_name_);
          state != nullptr) {
        ENVOY_LOG(debug, "use filter state value {} to find verifier.", state->asString());
        const auto& it = filter_state_verifiers_.find(state->asString());
        if (it != filter_state_verifiers_.end()) {
          return it->second.get();
        }
      }
    }
    return nullptr;
  }
```

`sanitizePayloadHeaders` 在 `header_sanitizer_` 非空且 runtime 开关 `jwt_authn_sanitize_payload_headers_filter_wide` 开启时执行清理，且清理范围是过滤器级而非仅命中的 provider。`findVerifier` 按规则顺序检查每个 matcher，首个命中者返回对应 verifier（若该规则指向空 verifier 则等价于放行）；若没有规则命中，再到 FilterState 中按 `Router::StringAccessor` 查 `filter_state_verifiers_`；仍未命中返回空指针。

### 4. `FilterConfig` 构造：provider 校验、头清理器与规则表

原文件 `source/extensions/filters/http/jwt_authn/filter_config.cc` L16-124：
```cpp
FilterConfigImpl::FilterConfigImpl(
    envoy::extensions::filters::http::jwt_authn::v3::JwtAuthentication proto_config,
    const std::string& stats_prefix, Server::Configuration::ServerFactoryContext& context,
    Stats::Scope& scope, OptRef<Init::Manager> init_manager, absl::Status& creation_status)
    : proto_config_(std::move(proto_config)),
      stats_(generateStats(stats_prefix, proto_config_.stat_prefix(), scope)),
      cm_(context.clusterManager()), time_source_(context.mainThreadDispatcher().timeSource()) {

  ENVOY_LOG(debug, "Loaded JwtAuthConfig: {}", proto_config_.DebugString());

  // claim_name and claim_path are two ways of naming the same thing, so requiring exactly one
  // avoids having to define a precedence between them. PGV cannot express this constraint. This
  // check runs before JwksCache::create() so that the cache never resolves a claim path for an
  // entry which is about to be rejected.
  for (const auto& provider_pair : proto_config_.providers()) {
    for (const auto& claim_to_header : std::get<1>(provider_pair).claim_to_headers()) {
      if (claim_to_header.claim_name().empty() == claim_to_header.claim_path().empty()) {
        creation_status = absl::InvalidArgumentError(
            fmt::format("Provider '{}' has a claim_to_headers entry for header '{}' which does "
                        "not set exactly one of claim_name and claim_path",
                        std::get<0>(provider_pair), claim_to_header.header_name()));
        return;
      }
    }
  }

  auto jwks_cache_or =
      JwksCache::create(proto_config_, context, init_manager, Common::JwksFetcher::create, stats_);
  SET_AND_RETURN_IF_NOT_OK(jwks_cache_or.status(), creation_status);
  jwks_cache_ = std::move(jwks_cache_or.value());

  // Validate the provider URI, which the PGV annotations cannot express either: the PGV well-known
  // regex for URI is not implemented in C++, otherwise we could add a PGV rule instead of checking
  // the URI manually.
  JwtProviderList all_providers;
  all_providers.reserve(proto_config_.providers().size());
  for (const auto& provider_pair : proto_config_.providers()) {
    const auto& provider_value = provider_pair.second;
    all_providers.push_back(&provider_value);
    if (provider_value.has_remote_jwks()) {
      absl::string_view provider_uri = provider_value.remote_jwks().http_uri().uri();
      Http::Utility::Url url;
      if (!url.initialize(provider_uri, /*is_connect=*/false)) {
        creation_status = absl::InvalidArgumentError(fmt::format(
            "Provider '{}' has an invalid URI: '{}'", provider_pair.first, provider_uri));
        return;
      }
    }
  }
  // Union of every provider's forward_payload_header and claim_to_headers names. Built once so
  // Filter::decodeHeaders can sanitize before any verifier bypass path returns Continue.
  if (!all_providers.empty()) {
    header_sanitizer_ = Extractor::create(all_providers);
  }

  std::vector<std::string> names;
  for (const auto& it : proto_config_.requirement_map()) {
    names.push_back(it.first);
    auto verifier_or = Verifier::create(it.second, proto_config_.providers(), *this);
    SET_AND_RETURN_IF_NOT_OK(verifier_or.status(), creation_status);
    name_verifiers_.emplace(it.first, std::move(verifier_or.value()));
  }
  // sort is just for unit-test since protobuf map order is not deterministic.
  std::sort(names.begin(), names.end());
  all_requirement_names_ = absl::StrJoin(names, ",");

  for (const auto& rule : proto_config_.rules()) {
    switch (rule.requirement_type_case()) {
    case RequirementRule::RequirementTypeCase::kRequires: {
      auto matcher_or = Matcher::create(rule, context);
      SET_AND_RETURN_IF_NOT_OK(matcher_or.status(), creation_status);
      auto verifier_or = Verifier::create(rule.requires_(), proto_config_.providers(), *this);
      SET_AND_RETURN_IF_NOT_OK(verifier_or.status(), creation_status);
      rule_pairs_.emplace_back(std::move(matcher_or.value()), std::move(verifier_or.value()));
      break;
    }
    case RequirementRule::RequirementTypeCase::kRequirementName: {
      // Use requirement_name to lookup requirement_map.
      auto map_it = proto_config_.requirement_map().find(rule.requirement_name());
      if (map_it == proto_config_.requirement_map().end()) {
        creation_status = absl::InvalidArgumentError(
            fmt::format("Wrong requirement_name: {}. It should be one of [{}]",
                        rule.requirement_name(), all_requirement_names_));
        return;
      }
      auto matcher_or = Matcher::create(rule, context);
      SET_AND_RETURN_IF_NOT_OK(matcher_or.status(), creation_status);
      auto verifier_or = Verifier::create(map_it->second, proto_config_.providers(), *this);
      SET_AND_RETURN_IF_NOT_OK(verifier_or.status(), creation_status);
      rule_pairs_.emplace_back(std::move(matcher_or.value()), std::move(verifier_or.value()));
    } break;
    case RequirementRule::RequirementTypeCase::REQUIREMENT_TYPE_NOT_SET: {
      auto matcher_or = Matcher::create(rule, context);
      SET_AND_RETURN_IF_NOT_OK(matcher_or.status(), creation_status);
      rule_pairs_.emplace_back(std::move(matcher_or.value()), nullptr);
      break;
    }
    }
  }

  if (proto_config_.has_filter_state_rules()) {
    filter_state_name_ = proto_config_.filter_state_rules().name();
    for (const auto& it : proto_config_.filter_state_rules().requires_()) {
      auto verifier_or = Verifier::create(it.second, proto_config_.providers(), *this);
      SET_AND_RETURN_IF_NOT_OK(verifier_or.status(), creation_status);
      filter_state_verifiers_.emplace(it.first, std::move(verifier_or.value()));
    }
  }
}
```

构造过程校验每个 provider 的 `claim_to_headers` 恰设置 `claim_name` 或 `claim_path` 之一；创建 JWKS 缓存并校验 `remote_jwks` 的 URI；收集所有 provider 的 `forward_payload_header` 与 `claim_to_headers` 头名构造过滤器级 `header_sanitizer_`；把 `requirement_map` 构建为按名称索引的 verifier 并排序名称用于错误提示；按 `rules` 中 `requires` 或 `requirement_name` 构造规则并指向 verifier，未设置 requirement 类型的规则对应空 verifier（即放行）；最后把 `filter_state_rules` 按 FilterState 字符串映射到 verifier。

## 二、令牌提取与路由 matcher

### 5. `addProvider`：提取位置与待清理头登记

原文件 `source/extensions/filters/http/jwt_authn/extractor.cc` L216-240：
```cpp
void ExtractorImpl::addProvider(const JwtProvider& provider) {
  for (const auto& header : provider.from_headers()) {
    addHeaderConfig(provider.issuer(), LowerCaseString(header.name()), header.value_prefix());
  }
  for (const std::string& param : provider.from_params()) {
    addQueryParamConfig(provider.issuer(), param);
  }
  for (const std::string& cookie : provider.from_cookies()) {
    addCookieConfig(provider.issuer(), cookie);
  }
  // If not specified, use default locations.
  if (provider.from_headers().empty() && provider.from_params().empty() &&
      provider.from_cookies().empty()) {
    addHeaderConfig(provider.issuer(), Http::CustomHeaders::get().Authorization,
                    JwtConstValues::get().BearerPrefix);
    addQueryParamConfig(provider.issuer(), JwtConstValues::get().AccessTokenParam);
  }
  if (!provider.forward_payload_header().empty()) {
    headers_to_sanitize_.emplace_back(provider.forward_payload_header());
  }

  for (const auto& header_and_claim : provider.claim_to_headers()) {
    headers_to_sanitize_.emplace_back(header_and_claim.header_name());
  }
}
```

`addProvider` 遍历每个 provider 的 `from_headers`、`from_params` 与 `from_cookies` 配置；若三者都为空，则使用默认位置：`Authorization: Bearer ` 头与名为 `access_token` 的查询参数。它同时把 `forward_payload_header` 与 `claim_to_headers` 中的头名加入 `headers_to_sanitize_`，使提取器或过滤器在读取前能移除客户端伪造值。每个位置还会记录允许该位置的 issuer 检查器。

### 6. `extract`：按头、查询参数、Cookie 顺序提取令牌

原文件 `source/extensions/filters/http/jwt_authn/extractor.cc` L263-322：
```cpp
std::vector<JwtLocationConstPtr>
ExtractorImpl::extract(const Http::RequestHeaderMap& headers) const {
  std::vector<JwtLocationConstPtr> tokens;

  // Check header locations first
  for (const auto& location_it : header_locations_) {
    const auto& location_spec = location_it.second;
    ENVOY_LOG(debug, "extract {}", location_it.first);
    auto header_value = headers.get(location_spec->header_);
    if (!header_value.empty()) {
      for (size_t i = 0; i < header_value.size(); i++) {
        auto value_str = header_value[i]->value().getStringView();
        if (!location_spec->value_prefix_.empty()) {
          const auto pos = value_str.find(location_spec->value_prefix_);
          if (pos == absl::string_view::npos) {
            // value_prefix not found anywhere in value_str, so skip
            continue;
          }
          value_str = extractJWT(value_str, pos + location_spec->value_prefix_.length());
        }
        tokens.push_back(std::make_unique<const JwtHeaderLocation>(
            std::string(value_str), location_spec->issuer_checker_, location_spec->header_));
      }
    }
  }

  // Check query parameter locations only if query parameter locations specified and Path() is not
  // null
  if (!param_locations_.empty() && headers.Path() != nullptr) {
    const auto& params =
        Http::Utility::QueryParamsMulti::parseAndDecodeQueryString(headers.getPathValue());
    for (const auto& location_it : param_locations_) {
      const auto& param_key = location_it.first;
      const auto& location_spec = location_it.second;
      const auto& it = params.getFirstValue(param_key);
      if (it.has_value()) {
        tokens.push_back(std::make_unique<const JwtParamLocation>(
            it.value(), location_spec.issuer_checker_, param_key));
      }
    }
  }

  // Check cookie locations.
  if (!cookie_locations_.empty()) {
    const auto& cookies = Http::Utility::parseCookies(
        headers, [&](absl::string_view k) -> bool { return cookie_locations_.contains(k); });

    for (const auto& location_it : cookie_locations_) {
      const auto& cookie_key = location_it.first;
      const auto& location_spec = location_it.second;
      const auto& it = cookies.find(cookie_key);
      if (it != cookies.end()) {
        tokens.push_back(
            std::make_unique<const JwtCookieLocation>(it->second, location_spec.issuer_checker_));
      }
    }
  }

  return tokens;
}
```

`extract` 先遍历所有已登记的头提取位置：对每个同名头的值，若配置了 `value_prefix` 则从首次出现该前缀处调用 `extractJWT` 解析令牌；随后在 `:path` 非空时解析查询串并取目标参数的第一个值提取；最后解析 Cookie 并取出目标 cookie 值并提取。解析出的令牌会附带其来源位置，供后续 issuer 允许检查使用；全部匹配位置的令牌按顺序返回，而 Authenticator 实际从后往前消费。

### 7. `PrefixMatcher` 路径前缀匹配

原文件 `source/extensions/filters/http/jwt_authn/matcher.cc` L65-84：
```cpp
class PrefixMatcherImpl : public BaseMatcherImpl {
public:
  PrefixMatcherImpl(const RequirementRule& rule,
                    Server::Configuration::CommonFactoryContext& context)
      : BaseMatcherImpl(rule, context), prefix_(rule.match().prefix()),
        path_matcher_(Matchers::PathMatcher::createPrefix(prefix_, !case_sensitive_, context)) {}

  bool matches(const Http::RequestHeaderMap& headers) const override {
    if (BaseMatcherImpl::matchRoute(headers) && path_matcher_->match(headers.getPathValue())) {
      ENVOY_LOG(debug, "Prefix requirement '{}' matched.", prefix_);
      return true;
    }
    return false;
  }

private:
  // prefix string
  const std::string prefix_;
  const Matchers::PathMatcherConstSharedPtr path_matcher_;
};
```

`PrefixMatcher` 通过 `PathMatcher` 对请求路径做字符串前缀匹配，并把匹配结果作为该规则是否适用 JWT requirement 的依据。它直接基于 `headers->Path()`，不自动去掉查询串或片段；因此规则写 `/api` 时会匹配 `/api` 开头的所有路径，也会匹配 `/apix` 这类文本前缀，配置时需要额外分隔符或改用 `path_separated_prefix`。

### 8. `PathSeparatedPrefix` 路径段前缀匹配

原文件 `source/extensions/filters/http/jwt_authn/matcher.cc` L165-189：
```cpp
class PathSeparatedPrefixMatcherImpl : public BaseMatcherImpl {
public:
  PathSeparatedPrefixMatcherImpl(const RequirementRule& rule,
                                 Server::Configuration::CommonFactoryContext& context)
      : BaseMatcherImpl(rule, context), prefix_(rule.match().path_separated_prefix()),
        path_matcher_(Matchers::PathMatcher::createPrefix(prefix_, !case_sensitive_, context)) {}

  bool matches(const Http::RequestHeaderMap& headers) const override {
    if (!BaseMatcherImpl::matchRoute(headers)) {
      return false;
    }
    absl::string_view path = Http::PathUtil::removeQueryAndFragment(headers.getPathValue());
    if (path.size() >= prefix_.size() && path_matcher_->match(path) &&
        (path.size() == prefix_.size() || path[prefix_.size()] == '/')) {
      ENVOY_LOG(debug, "Path-separated prefix requirement '{}' matched.", prefix_);
      return true;
    }
    return false;
  }

private:
  // prefix string
  const std::string prefix_;
  const Matchers::PathMatcherConstSharedPtr path_matcher_;
};
```

`PathSeparatedPrefix` 先移除查询串与片段，再检查路径是否以配置前缀开头，并要求前缀之后的下一个字符是 `/` 或路径结束。这样 `/api` 只匹配 `/api` 与 `/api/...`，不会匹配 `/apix`。该 matcher 在 JWT requirement 规则中用于按路径段划定受保护前缀，理解边界对评估哪些路径会触发验签很关键。

### 9. `Matcher::create` 的路由匹配类型分派

原文件 `source/extensions/filters/http/jwt_authn/matcher.cc` L233-256：
```cpp
absl::StatusOr<MatcherConstPtr>
Matcher::create(const RequirementRule& rule, Server::Configuration::CommonFactoryContext& context) {
  switch (rule.match().path_specifier_case()) {
  case RouteMatch::PathSpecifierCase::kPrefix:
    return std::make_unique<PrefixMatcherImpl>(rule, context);
  case RouteMatch::PathSpecifierCase::kPath:
    return std::make_unique<PathMatcherImpl>(rule, context);
  case RouteMatch::PathSpecifierCase::kSafeRegex:
    return std::make_unique<RegexMatcherImpl>(rule, context);
  case RouteMatch::PathSpecifierCase::kConnectMatcher:
    return std::make_unique<ConnectMatcherImpl>(rule, context);
  case RouteMatch::PathSpecifierCase::kPathSeparatedPrefix:
    return std::make_unique<PathSeparatedPrefixMatcherImpl>(rule, context);
  case RouteMatch::PathSpecifierCase::kPathMatchPolicy: {
    absl::Status creation_status = absl::OkStatus();
    auto matcher = std::make_unique<PathMatchPolicyMatcherImpl>(rule, context, creation_status);
    RETURN_IF_NOT_OK_REF(creation_status);
    return matcher;
  }
  case RouteMatch::PathSpecifierCase::PATH_SPECIFIER_NOT_SET:
    break; // Fall through to PANIC.
  }
  PANIC_DUE_TO_CORRUPT_ENUM;
}
```

`Matcher::create` 根据 `PathMatcher` oneof 的选择创建 prefix、path（精确）、safe_regex、connect、path_separated_prefix 或 path_match_policy（URI 模板）匹配器；若未设置任何类型则触发 `PANIC`。这意味着规则只需声明其中一种匹配方式；不同匹配器对查询串、路径参数和编码斜杠的处理不同，可能让同一原始 URL 在不同 matcher 下命中或漏过规则。

## 三、Authenticator：验证顺序、claim 与状态汇总

### 10. `verify`：无令牌即 JwtMissed

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L149-171：
```cpp
void AuthenticatorImpl::verify(Http::RequestHeaderMap& headers, Tracing::Span& parent_span,
                               std::vector<JwtLocationConstPtr>&& tokens,
                               SetExtractedJwtDataCallback set_extracted_jwt_data_cb,
                               AuthenticatorCallback callback,
                               ClearRouteCacheCallback clear_route_cb) {
  ASSERT(!callback_);
  headers_ = &headers;
  parent_span_ = &parent_span;
  tokens_ = std::move(tokens);
  set_extracted_jwt_data_cb_ = std::move(set_extracted_jwt_data_cb);
  callback_ = std::move(callback);
  clear_route_cb_ = std::move(clear_route_cb);
  clear_route_cache_ = false;

  ENVOY_LOG(debug, "{}: JWT authentication starts (allow_failed={}), tokens size={}", name(),
            is_allow_failed_, tokens_.size());
  if (tokens_.empty()) {
    doneWithStatus(Status::JwtMissed);
    return;
  }

  startVerify();
}
```

`verify` 统计提取到的令牌数量：没有令牌时直接以 `JwtMissed` 完成，不启动异步过程；有令牌时调用 `startVerify`。这一步是区分“未携带 JWT”和“携带但验证失败”的起点，也是 `allow_missing` 能生效的前提。若同时存在多个位置的令牌，进入后续逐个从尾部消费的流程。

### 11. `startVerify`：逐 token 选择 provider、解析与时间/audience 校验

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L173-244：
```cpp
void AuthenticatorImpl::startVerify() {
  ASSERT(!tokens_.empty());
  ENVOY_LOG(debug, "{}: startVerify: tokens size {}", name(), tokens_.size());
  curr_token_ = std::move(tokens_.back());
  tokens_.pop_back();

  bool use_jwt_cache = false;
  Status status;
  if (provider_.has_value()) {
    jwks_data_ = jwks_cache_.findByProvider(*provider_);
    jwt_ = jwks_data_->getJwtCache().lookup(curr_token_->token());
    if (jwt_ != nullptr) {
      jwks_cache_.stats().jwt_cache_hit_.inc();
      use_jwt_cache = true;
    } else {
      jwks_cache_.stats().jwt_cache_miss_.inc();
    }
  }

  if (!use_jwt_cache) {
    ENVOY_LOG(debug, "{}: Parse Jwt {}", name(), curr_token_->token());
    owned_jwt_ = std::make_unique<JwtVerify::Jwt>();
    status = owned_jwt_->parseFromString(curr_token_->token());
    jwt_ = owned_jwt_.get();

    if (status != Status::Ok) {
      doneWithStatus(status);
      return;
    }
  }

  ENVOY_LOG(debug, "{}: Verifying JWT of issuer {}", name(), jwt_->iss_);
  // Check if `iss` is allowed.
  if (!curr_token_->isIssuerAllowed(jwt_->iss_)) {
    doneWithStatus(Status::JwtUnknownIssuer);
    return;
  }

  // Issuer is configured
  if (!provider_) {
    jwks_data_ = jwks_cache_.findByIssuer(jwt_->iss_);
  }
  // When `provider` is valid, findByProvider should never return nullptr.
  // Only when `allow_missing` or `allow_failed` is used, `provider` is invalid,
  // and this authenticator is checking tokens from all providers. In this case,
  // Jwt `iss` field is used to find the first provider with the issuer.
  // If not found, use the first provider without issuer specified.
  // If still no found, fail the request with UnknownIssuer error.
  if (!jwks_data_) {
    doneWithStatus(Status::JwtUnknownIssuer);
    return;
  }

  // Default is 60 seconds
  uint64_t clock_skew_seconds = JwtVerify::kClockSkewInSecond;
  if (jwks_data_->getJwtProvider().clock_skew_seconds() > 0) {
    clock_skew_seconds = jwks_data_->getJwtProvider().clock_skew_seconds();
  }
  const uint64_t unix_timestamp = DateUtil::nowToSeconds(timeSource());
  status = jwt_->verifyTimeConstraint(unix_timestamp, clock_skew_seconds);
  if (status != Status::Ok) {
    doneWithStatus(status);
    return;
  }

  // Check if audience is allowed
  const bool is_allowed = check_audience_ ? check_audience_->areAudiencesAllowed(jwt_->audiences_)
                                          : jwks_data_->areAudiencesAllowed(jwt_->audiences_);
  if (!is_allowed) {
    doneWithStatus(Status::JwtAudienceNotAllowed);
    return;
  }
```

`startVerify` 从 `tokens_.back()` 取出令牌（因此提取顺序中最后位置优先）；先查线程本地 JWT 缓存，命中则直接标记 `use_jwt_cache`，否则用 `Jwt::parseFromString` 解析 header/payload。随后要求该 token 来源位置允许其 issuer，否则 `JwtUnknownIssuer`；存在 provider 时按名查找并校验 issuer，无 provider 时根据 issuer 查 JWKS 数据，若未找到且存在空 issuer provider 可回退。之后按默认 60 秒或 provider 自定义时钟偏移做时间校验；audience 先由 requirement 的 `CheckAudience` 校验，再由 provider 配置的 audiences 校验，不匹配返回 `JwtAudienceNotAllowed`。

### 12. subject matcher、max_lifetime 与缓存命中路径

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L246-270：
```cpp
  const bool sub_allowed = jwks_data_->isSubjectAllowed(jwt_->sub_);

  if (!sub_allowed) {
    doneWithStatus(Status::JwtVerificationFail);
    return;
  }

  std::optional<absl::Time> exp;
  if (jwt_->exp_) {
    exp = absl::FromUnixSeconds(jwt_->exp_);
  }
  const bool exp_allowed = jwks_data_->isLifetimeAllowed(
      absl::FromChrono(timeSource().systemTime()), exp ? &exp.value() : nullptr);

  if (!exp_allowed) {
    doneWithStatus(Status::JwtVerificationFail);
    return;
  }

  if (use_jwt_cache) {
    handleGoodJwt(/*cache_hit=*/true);
    return;
  }

  auto jwks_obj = jwks_data_->getJwksObj();
```

解析与时间/audience 校验通过后，若 provider 配置了 `subjects` 则用字符串 matcher 校验 `sub`，不通过返回 `JwtVerificationFail`；随后调用 `isLifetimeAllowed` 检查 `max_lifetime` 或 `require_expiration` 约束，不通过同样返回 `JwtVerificationFail`。若 `use_jwt_cache` 为真，则不在此时重新验签，而是直接进入 `handleGoodJwt(true)`。因此缓存命中路径跳过签名验证，但仍依赖缓存查找时对有效期和先前已完成的声明检查。

### 13. 无有效 JWKS 时的远端拉取与无密钥失败

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L289-306：
```cpp
  if (jwks_data_->getJwtProvider().has_remote_jwks()) {
    if (!fetcher_) {
      fetcher_ = create_jwks_fetcher_cb_(cm_, jwks_data_->retryPolicy(),
                                         jwks_data_->getJwtProvider().remote_jwks());
    } else {
      // Cancel the previous fetch to reset if it is pending or not completed.
      // At most one outstanding request may be in-flight, and it is possible that
      // a new call is from the callback itself, which in-turn will reset the
      // fetcher afterwards.
      fetcher_->cancel();
    }
    fetcher_->fetch(*parent_span_, *this);
    return;
  }
  // No valid keys for this issuer. This may happen as a result of incorrect local
  // JWKS configuration.
  doneWithStatus(Status::JwksNoValidKeys);
}
```

这段位于缺少有效或未过期 JWKS 的分支末尾：若 provider 配置了 `remote_jwks`，Authenticator 会在复用或替换前一个 fetcher 后发起异步拉取，且同一时间最多一个 in-flight 请求，等待 JWKS 成功或失败回调；若没有远端配置且本地没有有效密钥，则以 `JwksNoValidKeys` 失败。节选避开上方注释中的开发提示行，保留了远端拉取与无密钥失败的实际分支。

### 14. `addJWTClaimToHeader`：claim 类型到请求头的转换

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L340-389：
```cpp
bool AuthenticatorImpl::addJWTClaimToHeader(absl::Span<const absl::string_view> claim_path,
                                            const std::string& header_name) {
  StructUtils payload_getter(jwt_->payload_pb_);
  const Protobuf::Value* claim_value;
  const auto status = payload_getter.GetValueByPath(claim_path, claim_value);

  std::string str_claim_value;
  if (status == StructUtils::OK) {
    switch (claim_value->kind_case()) {
    case Envoy::Protobuf::Value::kStringValue:
      str_claim_value = claim_value->string_value();
      break;
    case Envoy::Protobuf::Value::kNumberValue:
      str_claim_value = convertClaimDoubleToString(claim_value->number_value());
      break;
    case Envoy::Protobuf::Value::kBoolValue:
      str_claim_value = claim_value->bool_value() ? "true" : "false";
      break;
    case Envoy::Protobuf::Value::kStructValue:
      ABSL_FALLTHROUGH_INTENDED;
    case Envoy::Protobuf::Value::kListValue: {
      std::string output;
      auto status = claim_value->has_struct_value()
                        ? ProtobufUtil::MessageToJsonString(claim_value->struct_value(), &output)
                        : ProtobufUtil::MessageToJsonString(claim_value->list_value(), &output);
      if (status.ok()) {
        str_claim_value = Envoy::Base64::encode(output.data(), output.size());
      }
      break;
    }
    default:
      ENVOY_LOG(debug, "[jwt_auth] claim : {} is of an unknown type '{}'",
                absl::StrJoin(claim_path, "."), static_cast<int>(claim_value->kind_case()));
      break;
    }

    if (!str_claim_value.empty()) {
      headers_->addCopy(Http::LowerCaseString(header_name), str_claim_value);
      ENVOY_LOG(debug, "[jwt_auth] claim : {} with value : {} is added to the header : {}",
                absl::StrJoin(claim_path, "."), str_claim_value, header_name);
      return true;
    }
  } else {
    ENVOY_LOG(debug,
              "[jwt_auth] claim : {} could not be resolved in the payload (status {}); the "
              "header : {} is not added",
              absl::StrJoin(claim_path, "."), static_cast<int>(status), header_name);
  }
  return false;
}
```

`addJWTClaimToHeader` 按 `claim_path` 在 payload Struct 中查找值，支持字符串、数字（用 `convertClaimDoubleToString` 转换）、布尔、Struct 与 list（序列化为 JSON 后 Base64 编码）；缺失或空值不写入，写入使用 `addCopy`，失败时记录 debug 日志。该函数把已验证 JWT 的指定 claim 变成上游可见请求头，因此 claim 解析边界、类型转换和缺失取值会直接影响上游授权判断。

### 15. `handleGoodJwt` 尾部：移除令牌与写入缓存

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L418-436：
```cpp
    // Remove JWT from headers.
    curr_token_->removeJwt(*headers_);
  }

  if (set_extracted_jwt_data_cb_) {
    if (!provider.header_in_metadata().empty()) {
      set_extracted_jwt_data_cb_(provider.header_in_metadata(), jwt_->header_pb_);
    }
    if (!provider.payload_in_metadata().empty()) {
      setPayloadMetadata(jwt_->payload_pb_);
    }
  }
  if (provider_ && !cache_hit) {
    // move the ownership of "owned_jwt_" into the function.
    jwks_data_->getJwtCache().insert(curr_token_->token(), std::move(owned_jwt_));
  }
  doneWithStatus(Status::Ok);
}

```

这段在 `provider.forward()` 分支之后执行：按 provider 配置移除已消费的令牌位置，设置提取数据并写入 payload 动态元数据；若存在 provider 且本次不是缓存命中，则把解析后的 JWT 插入线程本地 `jwt_cache`。缓存插入使后续同令牌请求可跳过解析和验签，因此缓存配置、token 长度上限和有效期判断会直接影响后续请求的校验路径。

### 16. `doneWithStatus`：多 token 继续验证与失败状态元数据

原文件 `source/extensions/filters/http/jwt_authn/authenticator.cc` L459-514：
```cpp
void AuthenticatorImpl::doneWithStatus(const Status& status) {
  ENVOY_LOG(debug, "{}: JWT verification completed with: {}", name(),
            JwtVerify::getStatusString(status));

  if (Status::Ok != status) {
    // Forward the failed status to dynamic metadata
    ENVOY_LOG(debug, "status is: {}", JwtVerify::getStatusString(status));

    std::string failed_status_in_metadata;

    if (jwks_data_) {
      failed_status_in_metadata = jwks_data_->getJwtProvider().failed_status_in_metadata();
    } else if (jwks_cache_.getSingleProvider()) {
      failed_status_in_metadata =
          jwks_cache_.getSingleProvider()->getJwtProvider().failed_status_in_metadata();
    }

    if (!failed_status_in_metadata.empty()) {

      Protobuf::Struct failed_status;
      auto& failed_status_fields = *failed_status.mutable_fields();
      failed_status_fields["code"].set_number_value(enumToInt(status));
      failed_status_fields["message"].set_string_value(Envoy::JwtVerify::getStatusString(status));
      ENVOY_LOG(debug, "Code: {} Message: {}", enumToInt(status),
                Envoy::JwtVerify::getStatusString(status));
      set_extracted_jwt_data_cb_(failed_status_in_metadata, failed_status);
    }
  }

  // If a request has multiple tokens, all of them must be valid. Otherwise it may have
  // following security hole: a request has a good token and a bad one, it will pass
  // verification, forwarded to the backend, and the backend may mistakenly use the bad
  // token as the good one that passed the verification.

  // Unless allowing failed or missing, all tokens must be verified successfully.
  if ((Status::Ok != status && !is_allow_failed_ && !is_allow_missing_) || tokens_.empty()) {
    tokens_.clear();
    if (clear_route_cache_ && clear_route_cb_) {
      clear_route_cb_();
    }
    clear_route_cb_ = nullptr;

    if (is_allow_failed_) {
      callback_(Status::Ok);
    } else if (is_allow_missing_ && status == Status::JwtMissed) {
      callback_(Status::Ok);
    } else {
      callback_(status);
    }
    callback_ = nullptr;

    return;
  }

  startVerify();
}
```

`doneWithStatus` 在失败且配置 `failed_status_in_metadata` 时把状态码与消息写入动态元数据。若结果允许失败/缺失、或令牌列表已空，则清空令牌、按需清理路由缓存，并按 `allow_failed`、`allow_missing` 与 `JwtMissed` 决定是否把失败转为 OK，否则回调最终状态；若仍有待验证令牌则继续下一个。代码注释强调不能因为第一个坏 token 失败就放过后面的 token，多个位置提取的 JWT 都必须验证通过。

## 四、requirement 组合器与 extract-only 验证器

### 17. `ProviderVerifierImpl`：provider 提取、清理与验证

原文件 `source/extensions/filters/http/jwt_authn/verifier.cc` L112-144：
```cpp
class ProviderVerifierImpl : public BaseVerifierImpl {
public:
  ProviderVerifierImpl(const std::string& provider_name, const AuthFactory& factory,
                       const JwtProvider& provider, const BaseVerifierImpl* parent)
      : BaseVerifierImpl(parent), auth_factory_(factory), extractor_(Extractor::create(provider)),
        provider_name_(provider_name) {}

  void verify(ContextSharedPtr context) const override {
    auto& ctximpl = static_cast<ContextImpl&>(*context);
    auto auth = auth_factory_.create(getAudienceChecker(), provider_name_, false, false);
    extractor_->sanitizeHeaders(ctximpl.headers());
    auth->verify(
        ctximpl.headers(), ctximpl.parentSpan(), extractor_->extract(ctximpl.headers()),
        [&ctximpl](const std::string& name, const Protobuf::Struct& extracted_data) {
          ctximpl.addExtractedData(name, extracted_data);
        },
        [this, &ctximpl](const Status& status) { onComplete(status, ctximpl); },
        [&ctximpl]() { ctximpl.callback()->clearRouteCache(); });
    if (!ctximpl.getCompletionState(this).is_completed_) {
      ctximpl.storeAuth(std::move(auth));
    } else {
      auth->onDestroy();
    }
  }

protected:
  virtual const CheckAudience* getAudienceChecker() const { return nullptr; }

private:
  const AuthFactory& auth_factory_;
  const ExtractorConstPtr extractor_;
  const std::string provider_name_;
};
```

`ProviderVerifierImpl` 构造时按 provider 名创建 Authenticator（`allow_failed=false`、`allow_missing=false`）。每次 `verify` 都先对待验证头调用 `sanitizeHeaders`，再执行 `extract` 并把 `verify` 的回调接到 `onComplete`；若异步未完成则保存 Authenticator 到上下文状态防销毁，完成则直接释放。这里把头清理与提取绑定在每个 provider 验证动作上，避免客户端头绕过。

### 18. `AllowFailedVerifierImpl` 与 `AllowMissingVerifierImpl`

原文件 `source/extensions/filters/http/jwt_authn/verifier.cc` L161-223：
```cpp
// Allow missing or failed verifier
class AllowFailedVerifierImpl : public BaseVerifierImpl {
public:
  AllowFailedVerifierImpl(const AuthFactory& factory, const JwtProviderList& providers,
                          const BaseVerifierImpl* parent)
      : BaseVerifierImpl(parent), auth_factory_(factory), extractor_(Extractor::create(providers)) {
  }

  void verify(ContextSharedPtr context) const override {
    auto& ctximpl = static_cast<ContextImpl&>(*context);
    auto auth = auth_factory_.create(nullptr, std::nullopt, true, true);
    extractor_->sanitizeHeaders(ctximpl.headers());
    auth->verify(
        ctximpl.headers(), ctximpl.parentSpan(), extractor_->extract(ctximpl.headers()),
        [&ctximpl](const std::string& name, const Protobuf::Struct& extracted_data) {
          ctximpl.addExtractedData(name, extracted_data);
        },
        [this, &ctximpl](const Status& status) { onComplete(status, ctximpl); },
        [&ctximpl]() { ctximpl.callback()->clearRouteCache(); });
    if (!ctximpl.getCompletionState(this).is_completed_) {
      ctximpl.storeAuth(std::move(auth));
    } else {
      auth->onDestroy();
    }
  }

private:
  const AuthFactory& auth_factory_;
  const ExtractorConstPtr extractor_;
};

class AllowMissingVerifierImpl : public BaseVerifierImpl {
public:
  AllowMissingVerifierImpl(const AuthFactory& factory, const JwtProviderList& providers,
                           const BaseVerifierImpl* parent)
      : BaseVerifierImpl(parent), auth_factory_(factory), extractor_(Extractor::create(providers)) {
  }

  void verify(ContextSharedPtr context) const override {
    ENVOY_LOG(debug, "Called AllowMissingVerifierImpl.verify : {}", __func__);

    auto& ctximpl = static_cast<ContextImpl&>(*context);
    auto auth = auth_factory_.create(nullptr, std::nullopt, false /* allow failed */,
                                     true /* allow missing */);
    extractor_->sanitizeHeaders(ctximpl.headers());
    auth->verify(
        ctximpl.headers(), ctximpl.parentSpan(), extractor_->extract(ctximpl.headers()),
        [&ctximpl](const std::string& name, const Protobuf::Struct& extracted_data) {
          ctximpl.addExtractedData(name, extracted_data);
        },
        [this, &ctximpl](const Status& status) { onComplete(status, ctximpl); },
        [&ctximpl]() { ctximpl.callback()->clearRouteCache(); });
    if (!ctximpl.getCompletionState(this).is_completed_) {
      ctximpl.storeAuth(std::move(auth));
    } else {
      auth->onDestroy();
    }
  }

private:
  const AuthFactory& auth_factory_;
  const ExtractorConstPtr extractor_;
};
```

`AllowFailedVerifierImpl` 对应 `allow_missing_or_failed`：创建 `allow_failed=true`、`allow_missing=true` 的 Authenticator，且在没有指定 provider 时从全部 provider 提取令牌；当令牌缺失或验签等任意失败时它会自动转为 OK。`AllowMissingVerifierImpl` 对应 `allow_missing`：只允许 `JwtMissed` 转为 OK，其他失败仍拒绝。两者都先经过头清理和提取，但放行的失败类型严格不同。

### 19. `AnyVerifierImpl`：任一成功与状态聚合

原文件 `source/extensions/filters/http/jwt_authn/verifier.cc` L287-325：
```cpp
  void onComplete(const Status& status, ContextImpl& context) const override {
    auto& completion_state = context.getCompletionState(this);
    if (completion_state.is_completed_) {
      return;
    }

    // If any of children is OK, return OK
    if (Status::Ok == status) {
      completion_state.is_completed_ = true;
      completeWithStatus(status, context);
      return;
    }

    // Then wait for all children to be done.
    if (++completion_state.number_completed_children_ == verifiers_.size()) {
      // Aggregate all children status into a final status.
      // JwtMissed and JwtUnknownIssuer should be treated differently than other errors.
      // JwtMissed means not JWT for the required provider.
      // JwtUnknownIssuer means wrong issuer for the required provider.
      Status final_status = Status::JwtMissed;
      for (const auto& it : verifiers_) {
        // Prefer errors which are not JwtMissed nor JwtUnknownIssuer.
        // Prefer JwtUnknownIssuer between JwtMissed and JwtUnknownIssuer.
        Status child_status = context.getCompletionState(it.get()).status_;
        if ((child_status != Status::JwtMissed && child_status != Status::JwtUnknownIssuer) ||
            final_status == Status::JwtMissed) {
          final_status = child_status;
        }
      }

      if (is_allow_missing_or_failed_) {
        final_status = Status::Ok;
      } else if (is_allow_missing_ && final_status == Status::JwtMissed) {
        final_status = Status::Ok;
      }
      completion_state.is_completed_ = true;
      completeWithStatus(final_status, context);
    }
  }
```

`AnyVerifierImpl::onComplete` 在任一子 verifier 返回 OK 时立即置为完成并向上返回 OK；否则等待全部子项完成。聚合时优先保留既非 `JwtMissed` 也非 `JwtUnknownIssuer` 的具体错误，其次倾向 `JwtUnknownIssuer`；若配置了 `allow_missing_or_failed` 则无条件转 OK，若配置了 `allow_missing` 且聚合结果为 `JwtMissed` 才转 OK。该语义解释了 `requires_any` 下多个 provider 同时存在时出现特定错误码或放行的条件。

### 20. `AllVerifierImpl`：全部通过或首个失败

原文件 `source/extensions/filters/http/jwt_authn/verifier.cc` L333-359：
```cpp
class AllVerifierImpl : public BaseGroupVerifierImpl {
public:
  AllVerifierImpl(const JwtRequirementAndList& and_list, const AuthFactory& factory,
                  const Protobuf::Map<std::string, JwtProvider>& providers,
                  // const Extractor& extractor_for_allow_fail,
                  const BaseVerifierImpl* parent, absl::Status& creation_status)
      : BaseGroupVerifierImpl(parent) {
    for (const auto& it : and_list.requirements()) {
      verifiers_.emplace_back(innerCreate(it, providers, factory, this, creation_status));
      if (!creation_status.ok()) {
        return;
      }
    }
  }

  void onComplete(const Status& status, ContextImpl& context) const override {
    auto& completion_state = context.getCompletionState(this);
    if (completion_state.is_completed_) {
      return;
    }
    if (++completion_state.number_completed_children_ == verifiers_.size() ||
        Status::Ok != status) {
      completion_state.is_completed_ = true;
      completeWithStatus(status, context);
    }
  }
};
```

`AllVerifierImpl` 对应 `requires_all`：它按顺序启动子 verifier，任一子项返回非 OK 时立即以该状态完成，只有全部子项均 OK 才最终返回 OK。该组合器要求每条 requirement 都满足，因此常用于同时验证多个 issuer 或 provider 的场景；由于任一失败即停止后续子项，失败时最终状态取决于最先返回错误的子 verifier。

### 21. `ExtractOnlyWithoutValidationVerifierImpl`：只提取并写状态头

原文件 `source/extensions/filters/http/jwt_authn/verifier.cc` L384-443：
```cpp
class ExtractOnlyWithoutValidationVerifierImpl : public BaseVerifierImpl {
public:
  ExtractOnlyWithoutValidationVerifierImpl(
      const AuthFactory& factory, const JwtProviderList& providers,
      const envoy::extensions::filters::http::jwt_authn::v3::ExtractOnlyWithoutValidation&
          extract_config,
      const BaseVerifierImpl* parent)
      : BaseVerifierImpl(parent), auth_factory_(factory), extractor_(Extractor::create(providers)),
        verification_status_header_(
            Http::LowerCaseString(extract_config.verification_status_header().empty()
                                      ? std::string(kDefaultVerificationStatusHeader)
                                      : extract_config.verification_status_header())) {
    ENVOY_LOG(info,
              "JWT filter configured for claim extraction only. "
              "Header '{}' will be set to 'false' when JWT verification fails.",
              verification_status_header_.get());
  }

  void verify(ContextSharedPtr context) const override {
    ENVOY_LOG(debug, "Extracting JWT claims without signature validation");

    auto& ctximpl = static_cast<ContextImpl&>(*context);

    // Use allow_failed=false so the authenticator surfaces the original
    // verification status (e.g. JwtExpired) instead of collapsing it to Ok.
    // allow_missing=true keeps "no token" reported as Ok via the missing
    // path. The verifier itself collapses any remaining failure into Ok
    // below, since extract-only mode never fails the request.
    auto auth = auth_factory_.create(nullptr, std::nullopt,
                                     /*=allow failed*/ false,
                                     /*=allow missing*/ true);

    extractor_->sanitizeHeaders(ctximpl.headers());
    auth->verify(
        ctximpl.headers(), ctximpl.parentSpan(), extractor_->extract(ctximpl.headers()),
        [&ctximpl](const std::string& name, const Protobuf::Struct& extracted_data) {
          ctximpl.addExtractedData(name, extracted_data);
        },
        [this, &ctximpl](const Status& status) {
          ENVOY_LOG(debug, "JWT extraction completed with status: {}, treating as success",
                    static_cast<int>(status));
          // Status::Ok means verification succeeded; Status::JwtMissed means
          // no token was present (collapsed by allow_missing). Any other
          // status is a real verification failure — signal downstream that
          // the forwarded claims are unverified.
          if (status != Status::Ok && status != Status::JwtMissed &&
              Runtime::runtimeFeatureEnabled(
                  "envoy.reloadable_features.jwt_authn_add_verification_status_header")) {
            ctximpl.headers().setCopy(verification_status_header_, kVerificationStatusValue);
          }
          onComplete(Status::Ok, ctximpl);
        },
        [&ctximpl]() { ctximpl.callback()->clearRouteCache(); });

    if (!ctximpl.getCompletionState(this).is_completed_) {
      ctximpl.storeAuth(std::move(auth));
    } else {
      auth->onDestroy();
    }
  }
```

此验证器对应 `extract_only_without_validation`，默认验证状态头为 `x-jwt-signature-verified`，构造时打印 info 日志。它创建 `allow_failed=false`、`allow_missing=true` 的 Authenticator，先清理头再提取；回调中若结果既非 OK 也非 `JwtMissed`，且 runtime 开关 `jwt_authn_add_verification_status_header` 开启，则设置状态头为 `false`；无论提取结果如何都向上返回 OK。注释与文档强调它从不失败、未执行任何验签，头也可能被客户端伪造，必须由下游 RBAC 或 ext_authz 检查状态头。

### 22. `innerCreate`：requirement 类型分派

原文件 `source/extensions/filters/http/jwt_authn/verifier.cc` L451-498：
```cpp
VerifierConstPtr innerCreate(const JwtRequirement& requirement,
                             const Protobuf::Map<std::string, JwtProvider>& providers,
                             const AuthFactory& factory, const BaseVerifierImpl* parent,
                             absl::Status& creation_status) {
  std::string provider_name;
  std::vector<std::string> audiences;
  switch (requirement.requires_type_case()) {
  case JwtRequirement::RequiresTypeCase::kProviderName:
    provider_name = requirement.provider_name();
    break;
  case JwtRequirement::RequiresTypeCase::kProviderAndAudiences:
    for (const auto& it : requirement.provider_and_audiences().audiences()) {
      audiences.emplace_back(it);
    }
    provider_name = requirement.provider_and_audiences().provider_name();
    break;
  case JwtRequirement::RequiresTypeCase::kRequiresAny:
    return std::make_unique<AnyVerifierImpl>(requirement.requires_any(), factory, providers, parent,
                                             creation_status);
  case JwtRequirement::RequiresTypeCase::kRequiresAll:
    return std::make_unique<AllVerifierImpl>(requirement.requires_all(), factory, providers, parent,
                                             creation_status);
  case JwtRequirement::RequiresTypeCase::kAllowMissingOrFailed:
    return std::make_unique<AllowFailedVerifierImpl>(factory, getAllProvidersAsList(providers),
                                                     parent);
  case JwtRequirement::RequiresTypeCase::kAllowMissing:
    return std::make_unique<AllowMissingVerifierImpl>(factory, getAllProvidersAsList(providers),
                                                      parent);
  case JwtRequirement::RequiresTypeCase::kExtractOnlyWithoutValidation:
    return std::make_unique<ExtractOnlyWithoutValidationVerifierImpl>(
        factory, getAllProvidersAsList(providers), requirement.extract_only_without_validation(),
        parent);
  case JwtRequirement::RequiresTypeCase::REQUIRES_TYPE_NOT_SET:
    return std::make_unique<AllowAllVerifierImpl>(parent);
  }

  const auto& it = providers.find(provider_name);
  if (it == providers.end()) {
    creation_status = absl::InvalidArgumentError(
        fmt::format("Required provider ['{}'] is not configured.", provider_name));
    return nullptr;
  }
  if (audiences.empty()) {
    return std::make_unique<ProviderVerifierImpl>(provider_name, factory, it->second, parent);
  }
  return std::make_unique<ProviderAndAudienceVerifierImpl>(provider_name, factory, it->second,
                                                           parent, audiences);
}
```

`innerCreate` 按 `JwtRequirement` 的 oneof 创建具体验证器：provider 名不存在时报配置错误；`provider_and_audiences` 额外挂载 `CheckAudience`；`requires_any`、`requires_all` 递归构建组合器；`allow_missing_or_failed`、`allow_missing`、`extract_only_without_validation` 分别创建对应包装器；未设置任何类型时创建 `AllowAllVerifierImpl` 直接放行。这里完整呈现了配置字段到运行时决策树的映射。

## 五、JWKS 缓存、JWT 缓存与底层验签

### 23. JWKS 数据对象的 audiences、subject、生命周期与缓存

原文件 `source/extensions/filters/http/jwt_authn/jwks_cache.cc` L160-204：
```cpp
  bool areAudiencesAllowed(const std::vector<std::string>& jwt_audiences) const override {
    return audiences_->areAudiencesAllowed(jwt_audiences);
  }

  bool isSubjectAllowed(const absl::string_view jwt_subject) const override {
    if (!sub_matcher_.has_value()) {
      return true;
    }

    return sub_matcher_->match(jwt_subject);
  }

  bool isLifetimeAllowed(const absl::Time& now, const absl::Time* exp) const override {
    // This function takes the current time and calculates the remaining lifetime of the JWT.
    // Then it compares that with the max lifetime in the config. Using issue time or not before
    // claims would be better, but optional according to the spec.

    // Without a max lifetime, any exp is allowed.
    if (!max_exp_.has_value()) {
      return true;
    }

    // If there's no exp field and we have a max set, then this isn't allowed.
    if (exp == nullptr) {
      return false;
    }

    // Take the remaining credential lifetime and return if it's less
    // than the max.
    absl::Duration lifetime = *exp - now;
    return lifetime < *max_exp_;
  }

  const Jwks* getJwksObj() const override { return tls_->jwks_.get(); }

  bool isExpired() const override { return time_source_.monotonicTime() >= tls_->expire_; }

  const JwtVerify::Jwks* setRemoteJwks(JwksConstPtr&& jwks) override {
    // convert unique_ptr to shared_ptr
    JwksConstSharedPtr shared_jwks = std::move(jwks);
    tls_->jwks_ = shared_jwks;
    tls_->expire_ = time_source_.monotonicTime() +
                    JwksAsyncFetcher::getCacheDuration(jwt_provider_.remote_jwks());
    return shared_jwks.get();
  }
```

`JwksDataImpl` 提供 audience 与 subject 匹配器、`isLifetimeAllowed`、JWKS 取得与过期判断、`setRemoteJwks`。`isLifetimeAllowed` 在未设置 `max_exp` 时恒为 true；设置了最大生命周期但 JWT 没有 `exp` 时返回 false；有 `exp` 时要求剩余生命周期严格小于 `max_exp`。JWKS 对象以单调时钟判断是否过期，`setRemoteJwks` 同时更新 TLS 上下文中的 JWKS 与新的过期时间。

### 24. `JwksCacheImpl`：issuer/provider 查找与回退

原文件 `source/extensions/filters/http/jwt_authn/jwks_cache.cc` L252-296：
```cpp
class JwksCacheImpl : public JwksCache {
public:
  // Load the config from envoy config.
  JwksCacheImpl(const JwtAuthentication& config,
                Server::Configuration::ServerFactoryContext& context,
                OptRef<Init::Manager> init_manager, CreateJwksFetcherCb fetcher_fn,
                JwtAuthnFilterStats& stats, absl::Status& creation_status)
      : stats_(stats) {
    for (const auto& [name, provider] : config.providers()) {
      auto jwks_data = std::make_unique<JwksDataImpl>(provider, context, init_manager, fetcher_fn,
                                                      stats, creation_status);
      if (!creation_status.ok()) {
        return;
      }
      if (issuer_ptr_map_.find(provider.issuer()) == issuer_ptr_map_.end()) {
        issuer_ptr_map_.emplace(provider.issuer(), jwks_data.get());
      }
      jwks_data_map_.emplace(name, std::move(jwks_data));
    }
  }

  JwksData* getSingleProvider() override {
    if (jwks_data_map_.size() == 1) {
      return jwks_data_map_.begin()->second.get();
    }
    return nullptr;
  }

  JwksData* findByIssuer(const std::string& issuer) override {
    JwksData* data = findIssuerMap(issuer);
    if (!data && !issuer.empty()) {
      // The first empty issuer from JwtProvider can be used.
      return findIssuerMap(Envoy::EMPTY_STRING);
    }
    return data;
  }

  JwksData* findByProvider(const std::string& provider) override {
    const auto& it = jwks_data_map_.find(provider);
    if (it != jwks_data_map_.end()) {
      return it->second.get();
    }
    // Verifier::innerCreate function makes sure that all provider names are defined.
    PANIC("unexpected");
  }
```

构造时遍历 provider 映射建立按名与按 issuer 的索引；同名 issuer 只保留第一个 provider。`findByIssuer` 先精确查 issuer，查不到且请求 token 的 issuer 非空时回退到配置为空 issuer 的 provider；`findByProvider` 查不到则触发 `PANIC`。因此 issuer 为空的 provider 相当于兜底，多个 provider 共享同一 issuer 时后续定义不会覆盖首个，这些规则会影响哪套 JWKS 与 audience 配置被应用。

### 25. 线程本地 JWT 缓存

原文件 `source/extensions/filters/http/jwt_authn/jwt_cache.cc` L16-66：
```cpp
// The default number of entries in JWT cache is 100.
constexpr int kJwtCacheDefaultSize = 100;
// The maximum size of JWT to be cached.
constexpr int kMaxJwtSizeForCache = 4 * 1024; // 4KiB

class JwtCacheImpl : public JwtCache {
public:
  JwtCacheImpl(bool enable_cache, const JwtCacheConfig& config, TimeSource& time_source)
      : time_source_(time_source) {
    if (enable_cache) {
      // if cache_size is 0, it is not specified in the config, use default
      auto cache_size =
          config.jwt_cache_size() == 0 ? kJwtCacheDefaultSize : config.jwt_cache_size();
      jwt_lru_cache_ = std::make_unique<SimpleLRUCache<std::string, JwtVerify::Jwt>>(cache_size);
      max_jwt_size_for_cache_ =
          config.jwt_max_token_size() == 0 ? kMaxJwtSizeForCache : config.jwt_max_token_size();
    }
  }

  ~JwtCacheImpl() override {
    if (jwt_lru_cache_) {
      jwt_lru_cache_->clear();
    }
  }

  JwtVerify::Jwt* lookup(const std::string& token) override {
    if (!jwt_lru_cache_) {
      return nullptr;
    }
    SimpleLRUCache<std::string, JwtVerify::Jwt>::ScopedLookup lookup(jwt_lru_cache_.get(), token);
    if (lookup.found()) {
      JwtVerify::Jwt* const found_jwt = lookup.value();
      ASSERT(found_jwt != nullptr);
      if (found_jwt->verifyTimeConstraint(DateUtil::nowToSeconds(time_source_)) !=
          JwtVerify::Status::JwtExpired) {
        return found_jwt;
      } else {
        jwt_lru_cache_->remove(token);
      }
    }
    return nullptr;
  }

  void insert(const std::string& token, std::unique_ptr<JwtVerify::Jwt>&& jwt) override {
    if (!jwt_lru_cache_ || token.size() > std::numeric_limits<uint32_t>::max()) {
      return;
    }
    if (static_cast<uint32_t>(token.size()) <= max_jwt_size_for_cache_) {
      // pass the ownership of jwt to cache
      jwt_lru_cache_->insert(token, jwt.release(), 1);
    }
```

JWT 缓存默认容量 100、单令牌最大 4 KiB；启用缓存时 size 或 token size 配 0 会分别回退默认值。`lookup` 命中后调用 `verifyTimeConstraint(now)`，仅在结果不是 `JwtExpired` 时返回缓存项，若已过期则删除并返回空；它不重新检查 `NotYetValid`、audience、subject 或签名。`insert` 只在令牌长度不超过上限时写入 LRU 缓存，因此缓存键是 JWT 原串，长度超过上限的令牌每次都走完整验证。

### 26. JWT 支持算法集合

原文件 `source/common/jwt/jwt.cc` L22-29：
```cpp
bool isImplemented(absl::string_view alg) {
  static const absl::flat_hash_set<absl::string_view> implemented_algs = {
      {"ES256"}, {"ES384"}, {"ES512"}, {"HS256"}, {"HS384"}, {"HS512"}, {"RS256"},
      {"RS384"}, {"RS512"}, {"PS256"}, {"PS384"}, {"PS512"}, {"EdDSA"},
  };

  return implemented_algs.contains(alg);
}
```

该列表是解析 JWT header 时接受的全部 `alg` 值：ECDSA 的 ES256/384/512、HMAC 的 HS256/384/512、RSA PKCS#1 的 RS256/384/512、RSA-PSS 的 PS256/384/512 与 EdDSA。`Jwt::parseFromString` 会拒绝不在该集合中的算法字符串；验签阶段再按 `kty` 与 `alg` 前缀选择对应 OpenSSL 校验方式。`none` 不在支持集合中。

### 27. `CheckAudience` 与前缀/斜杠规范化

原文件 `source/common/jwt/check_audience.cc` L19-65：
```cpp
std::string sanitizeAudience(const std::string& aud) {
  if (aud.empty()) {
    return aud;
  }

  size_t beg_pos = 0;
  bool sanitized = false;
  // Point beg to first character after protocol scheme prefix in audience.
  if (absl::StartsWith(aud, HTTPSchemePrefix)) {
    beg_pos = HTTPSchemePrefix.size();
    sanitized = true;
  } else if (absl::StartsWith(aud, HTTPSSchemePrefix)) {
    beg_pos = HTTPSSchemePrefix.size();
    sanitized = true;
  }

  // Point end to trailing slash in aud.
  size_t end_pos = aud.length();
  if (aud[end_pos - 1] == '/') {
    --end_pos;
    sanitized = true;
  }
  if (sanitized) {
    return aud.substr(beg_pos, end_pos - beg_pos);
  }
  return aud;
}

} // namespace

CheckAudience::CheckAudience(const std::vector<std::string>& config_audiences) {
  for (const auto& aud : config_audiences) {
    config_audiences_.insert(sanitizeAudience(aud));
  }
}

bool CheckAudience::areAudiencesAllowed(const std::vector<std::string>& jwt_audiences) const {
  if (config_audiences_.empty()) {
    return true;
  }
  for (const auto& aud : jwt_audiences) {
    if (config_audiences_.find(sanitizeAudience(aud)) != config_audiences_.end()) {
      return true;
    }
  }
  return false;
}
```

`CheckAudience` 先把配置 audience 去掉 `http://` 或 `https://` 前缀以及末尾 `/`，再存入集合；`areAudiencesAllowed` 在配置为空时恒返回 true，否则要求 JWT 的 `aud` 列表中至少有一项经同样规范化后落在配置集合内。该宽松规范化意味着带协议或末尾斜杠的 audience 可能被视为一致，而 `aud` 的解析支持单个字符串或字符串数组。

### 28. `verifyJwtWithoutTimeChecking`：按 JWK 选算法并验签

原文件 `source/common/jwt/verify.cc` L192-274：
```cpp
Status verifyJwtWithoutTimeChecking(const Jwt& jwt, const Jwks& jwks) {
  // Verify signature
  std::string signed_data = jwt.header_str_base64url_ + '.' + jwt.payload_str_base64url_;
  bool kid_alg_matched = false;
  for (const auto& jwk : jwks.keys()) {
    // If kid is specified in JWT, JWK with the same kid is used for
    // verification.
    // If kid is not specified in JWT, try all JWK.
    if (!jwt.kid_.empty() && !jwk->kid_.empty() && jwk->kid_ != jwt.kid_) {
      continue;
    }

    // The same alg must be used.
    if (!jwk->alg_.empty() && jwk->alg_ != jwt.alg_) {
      continue;
    }
    kid_alg_matched = true;

    if (jwk->kty_ == "EC") {
      const EVP_MD* md;
      if (jwt.alg_ == "ES384") {
        md = EVP_sha384();
      } else if (jwt.alg_ == "ES512") {
        md = EVP_sha512();
      } else {
        // default to SHA256
        md = EVP_sha256();
      }

      if (verifySignatureEC(jwk->ec_key_.get(), md, jwt.signature_, signed_data)) {
        // Verification succeeded.
        return Status::Ok;
      }
    } else if (jwk->kty_ == "RSA") {
      const EVP_MD* md;
      if (jwt.alg_ == "RS384" || jwt.alg_ == "PS384") {
        md = EVP_sha384();
      } else if (jwt.alg_ == "RS512" || jwt.alg_ == "PS512") {
        md = EVP_sha512();
      } else {
        // default to SHA256
        md = EVP_sha256();
      }

      if (jwt.alg_.compare(0, 2, "RS") == 0) {
        if (verifySignatureRSA(jwk->rsa_.get(), md, jwt.signature_, signed_data)) {
          // Verification succeeded.
          return Status::Ok;
        }
      } else if (jwt.alg_.compare(0, 2, "PS") == 0) {
        if (verifySignatureRSAPSS(jwk->rsa_.get(), md, jwt.signature_, signed_data)) {
          // Verification succeeded.
          return Status::Ok;
        }
      }
    } else if (jwk->kty_ == "oct") {
      const EVP_MD* md;
      if (jwt.alg_ == "HS384") {
        md = EVP_sha384();
      } else if (jwt.alg_ == "HS512") {
        md = EVP_sha512();
      } else {
        // default to SHA256
        md = EVP_sha256();
      }

      if (verifySignatureOct(jwk->hmac_key_, md, jwt.signature_, signed_data)) {
        // Verification succeeded.
        return Status::Ok;
      }
    } else if (jwk->kty_ == "OKP" && jwk->crv_ == "Ed25519") {
      Status status = verifySignatureEd25519(jwk->okp_key_raw_, jwt.signature_, signed_data);
      // For verification failures keep going and try the rest of the keys in
      // the JWKS. Otherwise status is either OK or an error with the JWT and we
      // can return immediately.
      if (status == Status::Ok || status == Status::JwtEd25519SignatureWrongLength) {
        return status;
      }
    }
  }

  // Verification failed.
  return kid_alg_matched ? Status::JwtVerificationFail : Status::JwksKidAlgMismatch;
```

该函数以 `header.payload` 为签名数据遍历 JWKS 中的密钥：`kid` 双方均非空且不相等时跳过，`jwk.alg` 非空且与 JWT `alg` 不同时跳过。EC 密钥按曲线选择 ES384/SHA384 或 ES512/SHA512，其余 ES 用 SHA256，并拆分签名 r/s 校验；RSA 按 `alg` 前缀区分 PKCS#1 与 PSS；oct 用 HMAC 与常量时间比较；OKP/Ed25519 调用 Ed25519 校验。全部失败时根据是否曾有 kid/alg 匹配返回 `JwtVerificationFail` 或 `JwksKidAlgMismatch`；时间约束由外层 `verifyJwt` 先行检查。

## 静态观察与未执行声明

本篇全部节选、行号、默认值与分支说明均来自固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2` 的归档原文与官方文档静态阅读；所有调用顺序、拒绝结果与运行时交互均未在真实 Envoy 进程中复现。全部内容未安装、未编译、未启动、未执行 Envoy 或任何依赖，相关结论未执行、未实测；凡涉及运行态表现、插件扩展行为或与上游文档存在差异之处，均以归档源码文本为准并需在后续隔离环境中另行核验。
