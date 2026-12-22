# 拆解注释 05：RBAC 过滤器与 matcher 决策

本篇围绕 Envoy `v1.40.2` 的 HTTP RBAC 过滤器与通用 RBAC 引擎，覆盖过滤器允许的匹配输入、配置构造与路由级覆盖、影子/强制引擎执行、规则引擎与 matcher 引擎的分派和 metadata/stats、`utility` 的统计与引擎工厂、权限与主体 matcher、RBAC API 语义、HTTP 匹配数据输入以及通用列表匹配器，节选 28 处上游原文并逐段说明。所有行号均对应固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`（标签 `v1.40.2`，提交日期 2026-10-27）的 `envoy-v1.40.2/` 根相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Envoy，未运行任何授权请求、代理或测试，结论未执行、未实测。

## 一、RBAC 过滤器：输入校验、路由覆盖与执行

### 1. HTTP RBAC 允许的匹配输入集合

原文件 `source/extensions/filters/http/rbac/rbac_filter.cc` L18-68：
```cpp
// Define the static allowed_inputs_set
const absl::flat_hash_set<std::string> ActionValidationVisitor::allowed_inputs_set_{
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::DestinationIPInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::DestinationPortInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::SourceIPInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::SourcePortInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::DirectSourceIPInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::ServerNameInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::NetworkNamespaceInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::type::matcher::v3::HttpRequestHeaderMatchInput::descriptor()->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::ssl::v3::UriSanInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::ssl::v3::DnsSanInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::ssl::v3::SubjectInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::DynamicMetadataInput::descriptor()
            ->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        xds::type::matcher::v3::HttpAttributesCelMatchInput::descriptor()->full_name())},
    {TypeUtil::descriptorFullNameToTypeUrl(
        envoy::extensions::matching::common_inputs::network::v3::FilterStateInput::descriptor()
            ->full_name())}};

absl::Status ActionValidationVisitor::performDataInputValidation(
    const Matcher::DataInputFactory<Http::HttpMatchingData>&, absl::string_view type_url) {
  if (allowed_inputs_set_.contains(type_url)) {
    return absl::OkStatus();
  }

  return absl::InvalidArgumentError(fmt::format("RBAC HTTP filter cannot match on '{}'", type_url));
}
```

`ActionValidationVisitor` 通过静态集合列出 HTTP RBAC 过滤器可接受的 matcher 输入类型：目的 IP/端口、源 IP/端口、直接源 IP、SNI、网络命名空间、请求头、URI/DNS SAN、Subject、动态元数据、CEL HTTP 属性与 FilterState。其它输入类型会在配置校验时触发 `InvalidArgument` 并报告 `RBAC HTTP filter cannot match on '<type>'`。这划定了 RBAC 能观察的请求属性边界，例如连接级属性可用但并非任意 matcher 扩展都允许。

### 2. RBAC 过滤器配置构造

原文件 `source/extensions/filters/http/rbac/rbac_filter.cc` L70-83：
```cpp
RoleBasedAccessControlFilterConfig::RoleBasedAccessControlFilterConfig(
    const envoy::extensions::filters::http::rbac::v3::RBAC& proto_config,
    const std::string& stats_prefix, Stats::Scope& scope,
    Server::Configuration::ServerFactoryContext& context,
    ProtobufMessage::ValidationVisitor& validation_visitor)
    : stats_(Filters::Common::RBAC::generateStats(stats_prefix, proto_config.rules_stat_prefix(),
                                                  proto_config.shadow_rules_stat_prefix(), scope)),
      rules_stat_prefix_(proto_config.rules_stat_prefix()),
      shadow_rules_stat_prefix_(proto_config.shadow_rules_stat_prefix()),
      per_rule_stats_(proto_config.track_per_rule_stats()),
      engine_(Filters::Common::RBAC::createEngine(proto_config, context, validation_visitor,
                                                  action_validation_visitor_)),
      shadow_engine_(Filters::Common::RBAC::createShadowEngine(
          proto_config, context, validation_visitor, action_validation_visitor_)) {}
```

过滤器构造时读取全局 `rules_stat_prefix`、`shadow_rules_stat_prefix`、是否开启 `track_per_rule_stats`，并通过 `createEngine` 与 `createShadowEngine` 分别建立强制引擎和影子引擎。影子引擎可以只记录匹配结果而不影响请求；强制引擎的缺失则意味着该过滤器在全局配置下不执行任何策略。这个构造函数把路由级与全局的权限模型绑定到各自统计前缀。

### 3. 路由级配置覆盖与单独统计开关

原文件 `source/extensions/filters/http/rbac/rbac_filter.cc` L108-132：
```cpp
const Filters::Common::RBAC::RoleBasedAccessControlEngine*
RoleBasedAccessControlFilterConfig::engine(
    const Http::StreamFilterCallbacks* callbacks,
    const Filters::Common::RBAC::EnforcementMode mode) const {
  const auto* route_local = Http::Utility::resolveMostSpecificPerFilterConfig<
      RoleBasedAccessControlRouteSpecificFilterConfig>(callbacks);

  if (route_local) {
    return route_local->engine(mode);
  }

  return engine(mode);
}

bool RoleBasedAccessControlFilterConfig::perRuleStatsEnabled(
    const Http::StreamFilterCallbacks* callbacks) const {
  const auto* route_local = Http::Utility::resolveMostSpecificPerFilterConfig<
      RoleBasedAccessControlRouteSpecificFilterConfig>(callbacks);

  if (route_local) {
    return route_local->perRuleStatsEnabled();
  }

  return per_rule_stats_;
}
```

`config()` 根据路由读取 per-route RBAC 配置：动态元数据键前缀可由路由级 `rulesStatPrefix` 或 `shadowRulesStatPrefix` 覆盖；per-route engine 可以覆盖全局 engine，per-route 的 `trackPerRuleStats` 也会影响统计。路由配置存在但 `rbac` 为空时表示在该路由禁用 RBAC。因而同一条路由上的策略、统计前缀和影子开关可能与本过滤器全局配置不同。

### 4. 影子引擎评估与结果元数据

原文件 `source/extensions/filters/http/rbac/rbac_filter.cc` L150-194：
```cpp
// Evaluates the shadow engine policy and updates metrics accordingly
bool RoleBasedAccessControlFilter::evaluateShadowEngine(const Http::RequestHeaderMap& headers,
                                                        Protobuf::Struct& metrics) const {
  const auto shadow_engine =
      config_->engine(callbacks_, Filters::Common::RBAC::EnforcementMode::Shadow);
  if (shadow_engine == nullptr) {
    return false;
  }

  auto& fields = *metrics.mutable_fields();
  std::string effective_policy_id;
  absl::string_view shadow_response_code =
      Filters::Common::RBAC::DynamicMetadataKeysSingleton::get().EngineResultAllowed;

  const bool per_rule_stats_enabled = config_->perRuleStatsEnabled(callbacks_);

  if (shadow_engine->handleAction(*callbacks_->connection(), headers, callbacks_->streamInfo(),
                                  &effective_policy_id)) {
    ENVOY_LOG(debug, "shadow allowed, matched policy {}",
              effective_policy_id.empty() ? "none" : effective_policy_id);
    config_->stats().shadow_allowed_.inc();
    if (!effective_policy_id.empty() && per_rule_stats_enabled) {
      config_->stats().incPolicyShadowAllowed(effective_policy_id);
    }
  } else {
    ENVOY_LOG(debug, "shadow denied, matched policy {}",
              effective_policy_id.empty() ? "none" : effective_policy_id);
    config_->stats().shadow_denied_.inc();
    if (!effective_policy_id.empty() && per_rule_stats_enabled) {
      config_->stats().incPolicyShadowDenied(effective_policy_id);
    }
    shadow_response_code =
        Filters::Common::RBAC::DynamicMetadataKeysSingleton::get().EngineResultDenied;
  }

  if (!effective_policy_id.empty()) {
    *fields[config_->shadowEffectivePolicyIdField(callbacks_)].mutable_string_value() =
        effective_policy_id;
  }

  *fields[config_->shadowEngineResultField(callbacks_)].mutable_string_value() =
      shadow_response_code;

  return true;
}
```

`evaluateShadowEngine` 仅在影子引擎非空时执行：调用 `handleAction` 后按允许/拒绝增加 `shadow_allowed` 或 `shadow_denied` 计数及 per-policy 影子计数，并把 `shadow_effective_policy_id`（仅非空时）和 `shadow_engine_result`（`allowed`/`denied`）写入动态元数据。影子评估的返回值供调用方决定是否写 filter 元数据，但不会改变请求放行状态；即使影子策略拒绝，请求仍会继续交给强制引擎。

### 5. 强制引擎评估与 403 响应

原文件 `source/extensions/filters/http/rbac/rbac_filter.cc` L196-245：
```cpp
// Evaluates the enforced engine policy and returns the appropriate filter status
Http::FilterHeadersStatus
RoleBasedAccessControlFilter::evaluateEnforcedEngine(const Http::RequestHeaderMap& headers,
                                                     Protobuf::Struct& metrics) const {
  const auto engine = config_->engine(callbacks_, Filters::Common::RBAC::EnforcementMode::Enforced);
  if (engine == nullptr) {
    return Http::FilterHeadersStatus::Continue;
  }

  auto& fields = *metrics.mutable_fields();
  std::string effective_policy_id;
  const bool per_rule_stats_enabled = config_->perRuleStatsEnabled(callbacks_);

  const bool allowed = engine->handleAction(*callbacks_->connection(), headers,
                                            callbacks_->streamInfo(), &effective_policy_id);

  absl::string_view log_policy_id = effective_policy_id;
  if (!effective_policy_id.empty()) {
    *fields[config_->enforcedEffectivePolicyIdField(callbacks_)].mutable_string_value() =
        effective_policy_id;
  } else {
    log_policy_id = "none";
  }

  if (allowed) {
    ENVOY_LOG(debug, "enforced allowed, matched policy {}", log_policy_id);
    config_->stats().allowed_.inc();
    if (!effective_policy_id.empty() && per_rule_stats_enabled) {
      config_->stats().incPolicyAllowed(effective_policy_id);
    }

    *fields[config_->enforcedEngineResultField(callbacks_)].mutable_string_value() =
        Filters::Common::RBAC::DynamicMetadataKeysSingleton::get().EngineResultAllowed;

    return Http::FilterHeadersStatus::Continue;
  }

  ENVOY_LOG(debug, "enforced denied, matched policy {}", log_policy_id);
  callbacks_->sendLocalReply(Http::Code::Forbidden, "RBAC: access denied", nullptr, std::nullopt,
                             Filters::Common::RBAC::responseDetail(log_policy_id));
  config_->stats().denied_.inc();
  if (!effective_policy_id.empty() && per_rule_stats_enabled) {
    config_->stats().incPolicyDenied(effective_policy_id);
  }

  *fields[config_->enforcedEngineResultField(callbacks_)].mutable_string_value() =
      Filters::Common::RBAC::DynamicMetadataKeysSingleton::get().EngineResultDenied;

  return Http::FilterHeadersStatus::StopIteration;
}
```

`evaluateEnforcedEngine` 在强制引擎为空时继续解码；引擎返回允许时写 `enforced_effective_policy_id` 与 `enforced_engine_result=allowed` 并继续。返回拒绝时以 403 回复 `RBAC: access denied`，响应码细节为 `rbac_access_denied_matched_policy[<policy_id>]`（无匹配策略时为 `none`），增加全局与 per-policy 拒绝计数，写 `enforced_engine_result=denied`，并执行 `StopIteration` 阻止后续过滤器。这是 RBAC 实际阻断请求的唯一出口。

### 6. `decodeHeaders`：先影子、后强制与动态元数据

原文件 `source/extensions/filters/http/rbac/rbac_filter.cc` L247-292：
```cpp
Http::FilterHeadersStatus
RoleBasedAccessControlFilter::decodeHeaders(Http::RequestHeaderMap& headers, bool) {
  ENVOY_LOG(
      debug,
      "checking request: requestedServerName: {}, sourceIP: {}, directRemoteIP: {}, remoteIP: {},"
      "localAddress: {}, ssl: {}, headers: {}, dynamicMetadata: {}",
      callbacks_->connection()->requestedServerName(),
      callbacks_->connection()->connectionInfoProvider().remoteAddress()->asString(),
      callbacks_->streamInfo().downstreamAddressProvider().directRemoteAddress()->asString(),
      callbacks_->streamInfo().downstreamAddressProvider().remoteAddress()->asString(),
      callbacks_->streamInfo().downstreamAddressProvider().localAddress()->asString(),
      callbacks_->connection()->ssl()
          ? "uriSanPeerCertificate: " +
                absl::StrJoin(callbacks_->connection()->ssl()->uriSanPeerCertificate(), ",") +
                ", dnsSanPeerCertificate: " +
                absl::StrJoin(callbacks_->connection()->ssl()->dnsSansPeerCertificate(), ",") +
                ", subjectPeerCertificate: " +
                callbacks_->connection()->ssl()->subjectPeerCertificate()
          : "none",
      headers, callbacks_->streamInfo().dynamicMetadata().DebugString());

  // Create metrics structure to hold results
  Protobuf::Struct metrics;

  // Evaluate shadow engine if it exists
  const bool shadow_engine_evaluated = evaluateShadowEngine(headers, metrics);

  // Evaluate enforced engine if it exists
  const Http::FilterHeadersStatus status = evaluateEnforcedEngine(headers, metrics);

  // Set dynamic metadata if either engine was evaluated
  const bool enforced_engine_evaluated =
      status == Http::FilterHeadersStatus::StopIteration ||
      config_->engine(callbacks_, Filters::Common::RBAC::EnforcementMode::Enforced) != nullptr;

  if (shadow_engine_evaluated || enforced_engine_evaluated) {
    callbacks_->streamInfo().setDynamicMetadata("envoy.filters.http.rbac", metrics);
  }

  if (status == Http::FilterHeadersStatus::StopIteration) {
    return status;
  }

  ENVOY_LOG(debug, "allowed by default or by policy");
  return Http::FilterHeadersStatus::Continue;
}
```

`decodeHeaders` 先打印 debug 日志，包含 requested server name、源 IP、直接远端 IP、本地地址、SSL SAN/subject、请求头与动态元数据；然后先执行影子引擎，再执行强制引擎。只要有任一引擎配置存在，就把结果写入 `envoy.filters.http.rbac` 动态元数据命名空间；强制引擎拒绝时停止迭代，否则继续。过滤器只实现请求头阶段，数据与 trailers 阶段沿用默认继续行为，因此 RBAC 决策不受后续请求体影响。

## 二、规则引擎与 matcher 引擎

### 7. 策略工厂与 `access_log_hint` 日志提示

原文件 `source/extensions/filters/common/rbac/engine_impl.cc` L14-41：
```cpp
Envoy::Matcher::ActionConstSharedPtr
ActionFactory::createAction(const Protobuf::Message& config, ActionContext& context,
                            ProtobufMessage::ValidationVisitor& validation_visitor) {
  const auto& action_config =
      MessageUtil::downcastAndValidate<const envoy::config::rbac::v3::Action&>(config,
                                                                               validation_visitor);
  const auto& name = action_config.name();
  const auto action = action_config.action();

  // If there is at least an action is LOG, we have to go through LOG procedure when handle action.
  if (action == envoy::config::rbac::v3::RBAC::LOG) {
    context.has_log_ = true;
  }

  return std::make_shared<Action>(name, action);
}

REGISTER_FACTORY(ActionFactory, Envoy::Matcher::ActionFactory<ActionContext>);

void generateLog(StreamInfo::StreamInfo& info, EnforcementMode mode, bool log) {
  // If not shadow enforcement, set shared log metadata.
  if (mode != EnforcementMode::Shadow) {
    Protobuf::Struct log_metadata;
    auto& log_fields = *log_metadata.mutable_fields();
    log_fields[DynamicMetadataKeysSingleton::get().AccessLogKey].set_bool_value(log);
    info.setDynamicMetadata(DynamicMetadataKeysSingleton::get().CommonNamespace, log_metadata);
  }
}
```

`ActionFactory::createAction` 从配置动作建立策略条目，记录名称与动作类型；只要任一策略使用 `LOG` 动作，就把上下文的 `has_log_` 置为 true。`generateLog` 在非影子模式下向 `envoy.common` 动态元数据命名空间写入 `access_log_hint` 布尔值，值来自策略是否匹配。该提示不直接阻断请求，而是让访问日志能区分命中 LOG 策略的请求。

### 8. 规则引擎构造与字典序策略表

原文件 `source/extensions/filters/common/rbac/engine_impl.cc` L43-67：
```cpp
RoleBasedAccessControlEngineImpl::RoleBasedAccessControlEngineImpl(
    const envoy::config::rbac::v3::RBAC& rules,
    ProtobufMessage::ValidationVisitor& validation_visitor,
    Server::Configuration::CommonFactoryContext& context, const EnforcementMode mode)
    : action_(rules.action()), mode_(mode) {
  // Create arena-based builder for backward compatibility if any policy has condition
  // but does NOT use cel_config in order to preserve the existing RBAC arena optimization.
  for (const auto& policy : rules.policies()) {
    if (policy.second.has_condition() && !policy.second.has_cel_config()) {
      builder_with_arena_ = std::make_unique<ExprBuilderWithArena>();
      builder_with_arena_->builder_ptr_ =
          Expr::createBuilder({}, &builder_with_arena_->constant_arena_);
      builder_with_arena_->builder_instance_ = std::make_shared<Expr::BuilderInstance>(
          std::move(builder_with_arena_->builder_ptr_), nullptr);
      break;
    }
  }

  for (const auto& policy : rules.policies()) {
    policies_.emplace(policy.first,
                      std::make_unique<PolicyMatcher>(
                          policy.second, validation_visitor, context,
                          builder_with_arena_ ? builder_with_arena_->builder_instance_ : nullptr));
  }
}
```

`RoleBasedAccessControlEngineImpl` 构造时检查是否存在带 condition 且未配置 CEL 配置的 policy，若存在则建立 arena 与表达式 builder；所有策略按名称放入 `std::map` 并构造 `PolicyMatcher`。策略名按字典序排序，这是后续“首个匹配策略生效”的遍历顺序。配置错误抛出 `EnvoyException`，避免带无效策略启动。

### 9. 规则引擎 `handleAction`：首个匹配策略

原文件 `source/extensions/filters/common/rbac/engine_impl.cc` L76-113：
```cpp
bool RoleBasedAccessControlEngineImpl::handleAction(const Network::Connection& connection,
                                                    const Envoy::Http::RequestHeaderMap& headers,
                                                    StreamInfo::StreamInfo& info,
                                                    std::string* effective_policy_id) const {
  bool matched = checkPolicyMatch(connection, info, headers, effective_policy_id);

  switch (action_) {
    PANIC_ON_PROTO_ENUM_SENTINEL_VALUES;
  case envoy::config::rbac::v3::RBAC::ALLOW:
    return matched;
  case envoy::config::rbac::v3::RBAC::DENY:
    return !matched;
  case envoy::config::rbac::v3::RBAC::LOG: {
    generateLog(info, mode_, matched);

    return true;
  }
  }
  PANIC_DUE_TO_CORRUPT_ENUM;
}

bool RoleBasedAccessControlEngineImpl::checkPolicyMatch(
    const Network::Connection& connection, const StreamInfo::StreamInfo& info,
    const Envoy::Http::RequestHeaderMap& headers, std::string* effective_policy_id) const {
  bool matched = false;

  for (const auto& policy : policies_) {
    if (policy.second->matches(connection, headers, info)) {
      matched = true;
      if (effective_policy_id != nullptr) {
        *effective_policy_id = policy.first;
      }
      break;
    }
  }

  return matched;
}
```

规则引擎的 `handleAction` 在没有请求头时使用空头集合；`checkPolicyMatch` 按 `std::map` 字典序遍历策略，第一个 `permissions AND principals`（及可选 condition）匹配的策略生效，并把策略名写入 `effective_policy_id`。随后按动作决定结果：`ALLOW` 允许，`DENY` 拒绝，`LOG` 先生成 `access_log_hint` 再返回允许。因此当多个策略同时匹配时，名字字典序靠前的策略决定结果。

### 10. matcher 引擎构造

原文件 `source/extensions/filters/common/rbac/engine_impl.cc` L115-130：
```cpp
RoleBasedAccessControlMatcherEngineImpl::RoleBasedAccessControlMatcherEngineImpl(
    const xds::type::matcher::v3::Matcher& matcher,
    Server::Configuration::ServerFactoryContext& factory_context,
    ActionValidationVisitor& validation_visitor, const EnforcementMode mode)
    : mode_(mode) {
  ActionContext context{false};
  Envoy::Matcher::MatchTreeFactory<Http::HttpMatchingData, ActionContext> factory(
      context, factory_context, validation_visitor);
  matcher_ = factory.create(matcher)();
  has_log_ = context.has_log_;

  if (!validation_visitor.errors().empty()) {
    throw EnvoyException(fmt::format("requirement violation while creating RBAC match tree: {}",
                                     validation_visitor.errors()[0]));
  }
}
```

matcher 引擎使用 `MatchTreeFactory` 将配置的 `matcher` 转为匹配树，并把 `ActionFactory` 传入 action 上下文、初始化 `has_log_`；验证器若收集到错误会以 `EnvoyException` 抛出。匹配树依赖 HTTP 匹配数据输入和通用匹配器，其策略选择不是按名称排序遍历，而是由匹配树结构与 `on_match` 动作决定。

### 11. matcher 引擎 `handleAction`：未匹配默认拒绝

原文件 `source/extensions/filters/common/rbac/engine_impl.cc` L139-171：
```cpp
bool RoleBasedAccessControlMatcherEngineImpl::handleAction(
    const Network::Connection&, const Envoy::Http::RequestHeaderMap& headers,
    StreamInfo::StreamInfo& info, std::string* effective_policy_id) const {
  Http::Matching::HttpMatchingDataImpl data(info);
  data.onRequestHeaders(headers);
  const ::Envoy::Matcher::ActionMatchResult result =
      Envoy::Matcher::evaluateMatch<Http::HttpMatchingData>(*matcher_, data);
  ASSERT(result.isComplete());
  if (result.isMatch()) {
    const auto& action = result.action()->getTyped<Action>();
    if (effective_policy_id != nullptr) {
      *effective_policy_id = action.name();
    }

    // If there is at least an LOG action in matchers, we have to turn on and off for shared log
    // metadata every time when there is a connection or request.
    const auto rbac_action = action.action();
    if (has_log_) {
      generateLog(info, mode_, rbac_action == envoy::config::rbac::v3::RBAC::LOG);
    }
    switch (rbac_action) {
      PANIC_ON_PROTO_ENUM_SENTINEL_VALUES;
    case envoy::config::rbac::v3::RBAC::ALLOW:
    case envoy::config::rbac::v3::RBAC::LOG:
      return true;
    case envoy::config::rbac::v3::RBAC::DENY:
      return false;
    }
  }

  // Default to DENY.
  return false;
}
```

matcher 引擎执行时构造 `HttpMatchingDataImpl` 并把请求头送入 `evaluateMatch`。若匹配到叶子动作，取动作配置里的 `action.name` 作为 `effective_policy_id`；存在 LOG 策略时设置日志提示。`ALLOW` 与 `LOG` 返回 true，`DENY` 返回 false；**没有匹配到任何 matcher 时默认返回 false（拒绝）**，且不设置 `effective_policy_id`。这与 RBAC 文档中 matcher 未命中默认拒绝的描述一致。

### 12. RBAC 动态元数据键名

原文件 `source/extensions/filters/common/rbac/engine_impl.h` L18-28：
```cpp
class DynamicMetadataKeys {
public:
  const std::string ShadowEffectivePolicyIdField{"shadow_effective_policy_id"};
  const std::string ShadowEngineResultField{"shadow_engine_result"};
  const std::string EnforcedEffectivePolicyIdField{"enforced_effective_policy_id"};
  const std::string EnforcedEngineResultField{"enforced_engine_result"};
  const std::string EngineResultAllowed{"allowed"};
  const std::string EngineResultDenied{"denied"};
  const std::string AccessLogKey{"access_log_hint"};
  const std::string CommonNamespace{"envoy.common"};
};
```

头文件集中定义 RBAC 写入 FilterState 或动态元数据的键名：`shadow_effective_policy_id`、`shadow_engine_result`、`enforced_effective_policy_id`、`enforced_engine_result`、`allowed`、`denied`、`access_log_hint`，以及 `envoy.common` 命名空间和 `envoy.filters.http.rbac`。观测侧可以按这些键与取值（`allowed`/`denied`）构造审计判据；键名本身属于内部约定，需与过滤器实际写入路径对照。

## 三、统计命名与引擎工厂

### 13. RBAC 统计宏与 per-policy 统计结构

原文件 `source/extensions/filters/common/rbac/utility.h` L18-61：
```cpp
#define ENFORCE_RBAC_FILTER_STATS(COUNTER)                                                         \
  COUNTER(allowed)                                                                                 \
  COUNTER(denied)

/**
 * All stats for the shadow rules in RBAC filter. @see stats_macros.h
 */
#define SHADOW_RBAC_FILTER_STATS(COUNTER)                                                          \
  COUNTER(shadow_allowed)                                                                          \
  COUNTER(shadow_denied)

/**
 * Wrapper struct for shadow rules in RBAC filter stats. @see stats_macros.h
 */
struct RoleBasedAccessControlFilterStats {
  ENFORCE_RBAC_FILTER_STATS(GENERATE_COUNTER_STRUCT)
  SHADOW_RBAC_FILTER_STATS(GENERATE_COUNTER_STRUCT)

  Stats::Scope& scope_;
  std::string per_policy_final_prefix_;
  std::string per_policy_final_shadow_prefix_;

  void incPolicyAllowed(absl::string_view name) {
    incCounter(per_policy_final_prefix_, name, ".allowed");
  }

  void incPolicyDenied(absl::string_view name) {
    incCounter(per_policy_final_prefix_, name, ".denied");
  }

  void incPolicyShadowAllowed(absl::string_view name) {
    incCounter(per_policy_final_shadow_prefix_, name, ".shadow_allowed");
  }

  void incPolicyShadowDenied(absl::string_view name) {
    incCounter(per_policy_final_shadow_prefix_, name, ".shadow_denied");
  }

  void incCounter(absl::string_view prefix, absl::string_view name, absl::string_view suffix) {
    Stats::StatNameDynamicPool pool(scope_.symbolTable());
    Stats::StatName metric_prefix = pool.add(prefix);
    Stats::StatName metric_name = pool.add(absl::StrCat(name, suffix));
    Stats::Utility::counterFromElements(scope_, {metric_prefix, metric_name}).inc();
  }
```

该段定义 `allowed`、`denied`、`shadow_allowed`、`shadow_denied` 计数宏及 `RBACStats` 结构；per-policy 统计前缀为 `policy.<name>.`，并分别记录允许、拒绝、影子允许与影子拒绝计数。`utility.cc` 中的 `generateStats` 还会拼出 `<prefix>.rbac.<rules_prefix>` 前缀。与 `rbac_filter.rst` 统计表中出现的 `logged`/`not_logged` 不同，源码结构集中统计四类结果，LOG 动作通过 `access_log_hint` 体现。

### 14. 强制引擎与影子引擎的配置优先级

原文件 `source/extensions/filters/common/rbac/utility.h` L69-107：
```cpp
template <class ConfigType>
std::unique_ptr<RoleBasedAccessControlEngine>
createEngine(const ConfigType& config, Server::Configuration::ServerFactoryContext& context,
             ProtobufMessage::ValidationVisitor& validation_visitor,
             ActionValidationVisitor& action_validation_visitor) {
  if (config.has_matcher()) {
    if (config.has_rules()) {
      ENVOY_LOG_MISC(warn, "RBAC rules are ignored when matcher is configured");
    }
    return std::make_unique<RoleBasedAccessControlMatcherEngineImpl>(
        config.matcher(), context, action_validation_visitor, EnforcementMode::Enforced);
  }
  if (config.has_rules()) {
    return std::make_unique<RoleBasedAccessControlEngineImpl>(config.rules(), validation_visitor,
                                                              context, EnforcementMode::Enforced);
  }

  return nullptr;
}

template <class ConfigType>
std::unique_ptr<RoleBasedAccessControlEngine>
createShadowEngine(const ConfigType& config, Server::Configuration::ServerFactoryContext& context,
                   ProtobufMessage::ValidationVisitor& validation_visitor,
                   ActionValidationVisitor& action_validation_visitor) {
  if (config.has_shadow_matcher()) {
    if (config.has_shadow_rules()) {
      ENVOY_LOG_MISC(warn, "RBAC shadow rules are ignored when shadow matcher is configured");
    }
    return std::make_unique<RoleBasedAccessControlMatcherEngineImpl>(
        config.shadow_matcher(), context, action_validation_visitor, EnforcementMode::Shadow);
  }
  if (config.has_shadow_rules()) {
    return std::make_unique<RoleBasedAccessControlEngineImpl>(
        config.shadow_rules(), validation_visitor, context, EnforcementMode::Shadow);
  }

  return nullptr;
}
```

`createEngine` 优先使用 `matcher`，若同时配置了 `rules` 会记录警告 `RBAC rules are ignored when matcher is configured`；有 matcher 时构造 matcher 引擎，有 rules 时构造规则引擎，两者都没有则返回空指针。`createShadowEngine` 同样优先 `shadow_matcher` 并警告忽略 `shadow_rules`；有对应配置才构造影子引擎。配置中 `rules`/`matcher` 缺省表示不执行，显式设为空配置则导致全部请求拒绝。

### 15. 拒绝响应细节中的策略名

原文件 `source/extensions/filters/common/rbac/utility.cc` L33-38：
```cpp
std::string responseDetail(absl::string_view policy_id) {
  // Replace whitespaces in policy_id with '_' to avoid breaking the access log (inconsistent number
  // of segments between log entries when the separator is whitespace).
  const std::string sanitized = StringUtil::replaceAllEmptySpace(policy_id);
  return fmt::format("rbac_access_denied_matched_policy[{}]", sanitized);
}
```

`responseDetail` 把策略 ID 中的空白替换为下划线，并拼接成 `rbac_access_denied_matched_policy[<id>]`；没有匹配策略时传入 `none`，得到 `rbac_access_denied_matched_policy[none]`。该字符串会进入 403 响应的 `response_code_details`，是区分“策略拒绝”和“matcher 默认拒绝/无匹配”的直接观测字段。

## 四、权限与主体 matcher

### 16. `Matcher::create(Permission)` 的权限类型分布

原文件 `source/extensions/filters/common/rbac/matchers.cc` L19-72：
```cpp
MatcherConstPtr Matcher::create(const envoy::config::rbac::v3::Permission& permission,
                                ProtobufMessage::ValidationVisitor& validation_visitor,
                                Server::Configuration::CommonFactoryContext& context) {
  switch (permission.rule_case()) {
  case envoy::config::rbac::v3::Permission::RuleCase::kAndRules:
    return std::make_unique<const AndMatcher>(permission.and_rules(), validation_visitor, context);
  case envoy::config::rbac::v3::Permission::RuleCase::kOrRules:
    return std::make_unique<const OrMatcher>(permission.or_rules(), validation_visitor, context);
  case envoy::config::rbac::v3::Permission::RuleCase::kHeader:
    return std::make_unique<const HeaderMatcher>(permission.header(), context);
  case envoy::config::rbac::v3::Permission::RuleCase::kDestinationIp: {
    auto matcher_result =
        IPMatcher::create(permission.destination_ip(), IPMatcher::Type::DownstreamLocal);
    THROW_IF_NOT_OK_REF(matcher_result.status());
    return std::move(matcher_result.value());
  }
  case envoy::config::rbac::v3::Permission::RuleCase::kDestinationPort:
    return std::make_unique<const PortMatcher>(permission.destination_port());
  case envoy::config::rbac::v3::Permission::RuleCase::kDestinationPortRange:
    return std::make_unique<const PortRangeMatcher>(permission.destination_port_range());
  case envoy::config::rbac::v3::Permission::RuleCase::kAny:
    return std::make_unique<const AlwaysMatcher>();
  case envoy::config::rbac::v3::Permission::RuleCase::kMetadata:
    return std::make_unique<const MetadataMatcher>(
        Matchers::MetadataMatcher(permission.metadata(), context),
        envoy::config::rbac::v3::MetadataSource::DYNAMIC);
  case envoy::config::rbac::v3::Permission::RuleCase::kSourcedMetadata:
    return std::make_unique<const MetadataMatcher>(
        Matchers::MetadataMatcher(permission.sourced_metadata().metadata_matcher(), context),
        permission.sourced_metadata().metadata_source());
  case envoy::config::rbac::v3::Permission::RuleCase::kNotRule:
    return std::make_unique<const NotMatcher>(permission.not_rule(), validation_visitor, context);
  case envoy::config::rbac::v3::Permission::RuleCase::kRequestedServerName:
    return std::make_unique<const RequestedServerNameMatcher>(permission.requested_server_name(),
                                                              context);
  case envoy::config::rbac::v3::Permission::RuleCase::kUrlPath:
    return std::make_unique<const PathMatcher>(permission.url_path(), context);
  case envoy::config::rbac::v3::Permission::RuleCase::kUriTemplate: {
    auto& factory =
        Config::Utility::getAndCheckFactory<Router::PathMatcherFactory>(permission.uri_template());
    ProtobufTypes::MessagePtr config = Envoy::Config::Utility::translateAnyToFactoryConfig(
        permission.uri_template().typed_config(), validation_visitor, factory);
    return std::make_unique<const UriTemplateMatcher>(factory.createPathMatcher(*config));
  }
  case envoy::config::rbac::v3::Permission::RuleCase::kMatcher: {
    auto& factory =
        Config::Utility::getAndCheckFactory<MatcherExtensionFactory>(permission.matcher());
    return factory.create(permission.matcher(), validation_visitor);
  }
  case envoy::config::rbac::v3::Permission::RuleCase::RULE_NOT_SET:
    break; // Fall through to PANIC.
  }
  PANIC_DUE_TO_CORRUPT_ENUM;
}
```

权限构造按 oneof 分派：`and_rules`/`or_rules` 组合，`header`、`destination_ip`、`destination_port`、`destination_port_range`、`any`、`metadata`（默认动态元数据）、`sourced_metadata`、`not_rule`、`requested_server_name`、`url_path`、`uri_template` 及 matcher 扩展。目的 IP 通过 IP matcher 匹配本地地址；不在支持列表中的类型会抛 `EnvoyException`。该列表说明权限侧主要观察请求目标、路径、SNI 与元数据。

### 17. `Matcher::create(Principal)` 的主体类型分布

原文件 `source/extensions/filters/common/rbac/matchers.cc` L74-126：
```cpp
MatcherConstPtr Matcher::create(const envoy::config::rbac::v3::Principal& principal,
                                Server::Configuration::CommonFactoryContext& context) {
  switch (principal.identifier_case()) {
  case envoy::config::rbac::v3::Principal::IdentifierCase::kAndIds:
    return std::make_unique<const AndMatcher>(principal.and_ids(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kOrIds:
    return std::make_unique<const OrMatcher>(principal.or_ids(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kAuthenticated:
    return std::make_unique<const AuthenticatedMatcher>(principal.authenticated(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kSourceIp: {
    auto matcher_result =
        IPMatcher::create(principal.source_ip(), IPMatcher::Type::ConnectionRemote);
    THROW_IF_NOT_OK_REF(matcher_result.status());
    return std::move(matcher_result.value());
  }
  case envoy::config::rbac::v3::Principal::IdentifierCase::kDirectRemoteIp: {
    auto matcher_result =
        IPMatcher::create(principal.direct_remote_ip(), IPMatcher::Type::DownstreamDirectRemote);
    THROW_IF_NOT_OK_REF(matcher_result.status());
    return std::move(matcher_result.value());
  }
  case envoy::config::rbac::v3::Principal::IdentifierCase::kRemoteIp: {
    auto matcher_result =
        IPMatcher::create(principal.remote_ip(), IPMatcher::Type::DownstreamRemote);
    THROW_IF_NOT_OK_REF(matcher_result.status());
    return std::move(matcher_result.value());
  }
  case envoy::config::rbac::v3::Principal::IdentifierCase::kHeader:
    return std::make_unique<const HeaderMatcher>(principal.header(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kAny:
    return std::make_unique<const AlwaysMatcher>();
  case envoy::config::rbac::v3::Principal::IdentifierCase::kMetadata:
    return std::make_unique<const MetadataMatcher>(
        Matchers::MetadataMatcher(principal.metadata(), context),
        envoy::config::rbac::v3::MetadataSource::DYNAMIC);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kSourcedMetadata:
    return std::make_unique<const MetadataMatcher>(
        Matchers::MetadataMatcher(principal.sourced_metadata().metadata_matcher(), context),
        principal.sourced_metadata().metadata_source());
  case envoy::config::rbac::v3::Principal::IdentifierCase::kNotId:
    return std::make_unique<const NotMatcher>(principal.not_id(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kUrlPath:
    return std::make_unique<const PathMatcher>(principal.url_path(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kFilterState:
    return std::make_unique<const FilterStateMatcher>(principal.filter_state(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::kCustom:
    return Config::Utility::getAndCheckFactory<PrincipalExtensionFactory>(principal.custom())
        .create(principal.custom(), context);
  case envoy::config::rbac::v3::Principal::IdentifierCase::IDENTIFIER_NOT_SET:
    break; // Fall through to PANIC.
  }
  PANIC_DUE_TO_CORRUPT_ENUM;
}
```

主体构造支持 `and_ids`/`or_ids`、`authenticated`、`source_ip`、`direct_remote_ip`、`remote_ip`、`header`、`any`、`metadata`、`sourced_metadata`、`not_id`、`url_path`、`filter_state` 与自定义主体扩展。其中 `source_ip` 映射连接远端地址，`direct_remote_ip` 映射直接远端地址，`remote_ip` 映射可能受 XFF/原始 IP 检测影响的远端地址；三者选择不同会改变 XFF 伪造场景下的主体匹配结果。

### 18. 头 matcher 与逐值匹配开关

原文件 `source/extensions/filters/common/rbac/matchers.cc` L192-205：
```cpp
HeaderMatcher::HeaderMatcher(const envoy::config::route::v3::HeaderMatcher& matcher,
                             Server::Configuration::CommonFactoryContext& context)
    : header_(Http::HeaderUtility::createHeaderData(matcher, context)),
      match_headers_individually_(Runtime::runtimeFeatureEnabled(
          "envoy.reloadable_features.rbac_match_headers_individually")) {}

bool HeaderMatcher::matches(const Network::Connection&,
                            const Envoy::Http::RequestHeaderMap& headers,
                            const StreamInfo::StreamInfo&) const {
  if (match_headers_individually_) {
    return header_->matchesHeadersIndividually(headers);
  }
  return header_->matchesHeaders(headers);
}
```

`HeaderMatcher::create` 把配置的头名与匹配器交给 `createHeaderData`；运行时若 `rbac_match_headers_individually` 开启（固定版本默认 true），调用 `matchesHeadersIndividually` 按每个头值分别匹配，否则调用 `matchesHeaders` 将同名头合并后匹配。该开关影响同名多值头（例如多个 Cookie 或自定义头）是否可被单个值匹配绕过或误伤。

### 19. IP matcher 的地址来源与 CIDR 查找

原文件 `source/extensions/filters/common/rbac/matchers.cc` L258-290：
```cpp
IPMatcher::IPMatcher(std::unique_ptr<Network::LcTrie::LcTrie<bool>> trie, Type type)
    : trie_(std::move(trie)), type_(type) {}

const Network::Address::InstanceConstSharedPtr&
IPMatcher::extractIpAddress(const Network::Connection& connection,
                            const StreamInfo::StreamInfo& info) const {
  switch (type_) {
  case ConnectionRemote:
    return connection.connectionInfoProvider().remoteAddress();
  case DownstreamLocal:
    return info.downstreamAddressProvider().localAddress();
  case DownstreamDirectRemote:
    return info.downstreamAddressProvider().directRemoteAddress();
  case DownstreamRemote:
    return info.downstreamAddressProvider().remoteAddress();
  }
  PANIC_DUE_TO_CORRUPT_ENUM;
}

bool IPMatcher::matches(const Network::Connection& connection, const Envoy::Http::RequestHeaderMap&,
                        const StreamInfo::StreamInfo& info) const {
  // Extract IP address using reference to avoid shared_ptr copies.
  const auto& address = extractIpAddress(connection, info);
  // Guard against non-IP addresses (e.g., pipe) or missing address.
  if (!address) {
    return false;
  }
  const auto* ip = address->ip();
  if (ip == nullptr) {
    return false;
  }
  return !trie_->getData(address).empty();
}
```

`IPMatcher::extractIpAddress` 根据地址来源选择 `connection.remoteAddress()`、`info.localAddress()`、`info.directRemoteAddress()` 或 `info.remoteAddress()`；地址为空或不是 IP 返回 false，否则用 CIDR trie 查数据判断是否匹配。`IPMatcher::create` 对空的 CIDR 列表抛 `InvalidArgument`，并用 LcTrie 存储网段。不同地址来源的区分是 RBAC 区分物理对端与受转发头影响的远端地址的基础。

### 20. 目的端口 matcher 与端口范围

原文件 `source/extensions/filters/common/rbac/matchers.cc` L292-325：
```cpp
bool PortMatcher::matches(const Network::Connection&, const Envoy::Http::RequestHeaderMap&,
                          const StreamInfo::StreamInfo& info) const {
  const Envoy::Network::Address::Ip* ip =
      info.downstreamAddressProvider().localAddress().get()->ip();
  return ip && ip->port() == port_;
}

PortRangeMatcher::PortRangeMatcher(const ::envoy::type::v3::Int32Range& range)
    : start_(range.start()), end_(range.end()) {
  auto start = range.start();
  auto end = range.end();
  if (start < 0 || start > 65536) {
    throw EnvoyException(fmt::format("range start {} is out of bounds", start));
  }
  if (end < 0 || end > 65536) {
    throw EnvoyException(fmt::format("range end {} is out of bounds", end));
  }
  if (start >= end) {
    throw EnvoyException(
        fmt::format("range start {} cannot be greater or equal than range end {}", start, end));
  }
}

bool PortRangeMatcher::matches(const Network::Connection&, const Envoy::Http::RequestHeaderMap&,
                               const StreamInfo::StreamInfo& info) const {
  const Envoy::Network::Address::Ip* ip =
      info.downstreamAddressProvider().localAddress().get()->ip();
  if (ip) {
    const auto port = ip->port();
    return start_ <= port && port < end_;
  } else {
    return false;
  }
}
```

端口 matcher 与端口范围 matcher 都从 `info.localAddress()` 取 IP 端口，而不是取请求里的 Host 或 `x-forwarded-port`；端口范围要求起止在合法范围内且左闭右开（`start_ <= port && port < end_`）。它们匹配的是 Envoy 监听本地地址的端口，因此在端口转发、监听复用或 Host 改写场景中，结果可能与客户端看到的端口不同。

### 21. `AuthenticatedMatcher`：mTLS 与 SAN/subject

原文件 `source/extensions/filters/common/rbac/matchers.cc` L327-354：
```cpp
bool AuthenticatedMatcher::matches(const Network::Connection& connection,
                                   const Envoy::Http::RequestHeaderMap&,
                                   const StreamInfo::StreamInfo&) const {
  const auto& ssl = connection.ssl();
  if (!ssl) { // connection was not authenticated
    return false;
  } else if (!matcher_.has_value()) { // matcher allows any subject
    return true;
  }

  // If set, The URI SAN  or DNS SAN in that order is used as Principal, otherwise the subject field
  // is used.
  if (!ssl->uriSanPeerCertificate().empty()) {
    for (const std::string& uri : ssl->uriSanPeerCertificate()) {
      if (matcher_.value().match(uri)) {
        return true;
      }
    }
  }
  if (!ssl->dnsSansPeerCertificate().empty()) {
    for (const std::string& dns : ssl->dnsSansPeerCertificate()) {
      if (matcher_.value().match(dns)) {
        return true;
      }
    }
  }
  return matcher_.value().match(ssl->subjectPeerCertificate());
}
```

`AuthenticatedMatcher` 在连接没有 SSL 时直接返回 false；若未配置具体 matcher，任意 mTLS 连接都视为已认证。配置了 matcher 时，先检查 URI SAN 任一匹配，再检查 DNS SAN 任一匹配，最后检查 subject 匹配。注意 TLS 上下文是否要求客户端证书取决于监听器配置；若未要求客户端证书或验证模式允许未验证证书，未认证的客户端也可能满足该 matcher，RBAC API 注释对此有说明。

### 22. 元数据、FilterState 与 PolicyMatcher 组合

原文件 `source/extensions/filters/common/rbac/matchers.cc` L356-382：
```cpp
bool MetadataMatcher::matches(const Network::Connection&, const Envoy::Http::RequestHeaderMap&,
                              const StreamInfo::StreamInfo& info) const {
  if (metadata_source_ == envoy::config::rbac::v3::MetadataSource::ROUTE) {
    // Return false if there's no route since we can't match its metadata
    const auto route = info.route();
    return route ? matcher_.match(route->metadata()) : false;
  }
  return matcher_.match(info.dynamicMetadata());
}

FilterStateMatcher::FilterStateMatcher(const envoy::type::matcher::v3::FilterStateMatcher& matcher,
                                       Server::Configuration::CommonFactoryContext& context)
    : matcher_(THROW_OR_RETURN_VALUE(Envoy::Matchers::FilterStateMatcher::create(matcher, context),
                                     Envoy::Matchers::FilterStateMatcherPtr)) {}

bool FilterStateMatcher::matches(const Network::Connection&, const Envoy::Http::RequestHeaderMap&,
                                 const StreamInfo::StreamInfo& info) const {
  return matcher_->match(info.filterState());
}

bool PolicyMatcher::matches(const Network::Connection& connection,
                            const Envoy::Http::RequestHeaderMap& headers,
                            const StreamInfo::StreamInfo& info) const {
  return permissions_.matches(connection, headers, info) &&
         principals_.matches(connection, headers, info) &&
         (expr_ ? expr_->matches(info, headers) : true);
}
```

`MetadataMatcher` 对 `ROUTE` 来源读取路由元数据（无路由则 false），否则读取动态元数据；`FilterStateMatcher` 按对象名与匹配器判断 FilterState；`PolicyMatcher` 要求权限与主体同时匹配，并在配置了 CEL 表达式时再经表达式上下文求值。这里显示动态元数据、FilterState 与 CEL 如何作为 RBAC 决策的附加条件，它们既可能来自 ext_authz/JWT 等过滤器，也可能被外部输入间接影响。

### 23. SNI、路径与 URI 模板匹配中的路径参数处理

原文件 `source/extensions/filters/common/rbac/matchers.cc` L384-426：
```cpp
bool RequestedServerNameMatcher::matches(const Network::Connection& connection,
                                         const Envoy::Http::RequestHeaderMap&,
                                         const StreamInfo::StreamInfo&) const {
  return match(connection.requestedServerName());
}

bool PathMatcher::matches(const Network::Connection&, const Envoy::Http::RequestHeaderMap& headers,
                          const StreamInfo::StreamInfo& info) const {
  if (headers.Path() == nullptr) {
    return false;
  }
  std::string path_without_parameters;
  absl::string_view path = headers.getPathValue();
  if (Runtime::runtimeFeatureEnabled(
          "envoy.reloadable_features.rbac_respect_ignore_path_parameters") &&
      info.route().has_value() &&
      info.route()->virtualHost().routeConfig().ignorePathParametersInPathMatching()) {
    std::optional<std::string> modified_path = Http::PathUtil::removePathParameters(path);
    if (modified_path.has_value()) {
      path_without_parameters = std::move(modified_path).value();
      path = path_without_parameters;
    }
  }
  return path_matcher_.match(path);
}

bool UriTemplateMatcher::matches(const Network::Connection&,
                                 const Envoy::Http::RequestHeaderMap& headers,
                                 const StreamInfo::StreamInfo& info) const {
  std::string path_without_parameters;
  absl::string_view path = headers.getPathValue();
  if (Runtime::runtimeFeatureEnabled(
          "envoy.reloadable_features.rbac_respect_ignore_path_parameters") &&
      info.route().has_value() &&
      info.route()->virtualHost().routeConfig().ignorePathParametersInPathMatching()) {
    std::optional<std::string> modified_path = Http::PathUtil::removePathParameters(path);
    if (modified_path.has_value()) {
      path_without_parameters = std::move(modified_path).value();
      path = path_without_parameters;
    }
  }
  return uri_template_matcher_->match(path);
}
```

`RequestedServerNameMatcher` 比较连接的 SNI；`PathMatcher` 与 `UriTemplateMatcher` 在路径为空时返回 false，并在运行时开关 `rbac_respect_ignore_path_parameters` 开启、路由存在且路由配置 `ignorePathParametersInPathMatching` 为 true 时，先调用 `PathUtil::removePathParameters` 去掉路径参数再匹配。该行为让同一路径在普通路由与忽略路径参数路由下进入 RBAC 的字符串不同，是路径参数绕过研判的关键。

## 五、RBAC API 语义与 matcher 基础

### 24. RBAC 过滤器 proto：rules、matcher、shadow 与每路由配置

原文件 `api/envoy/extensions/filters/http/rbac/v3/rbac.proto` L25-86：
```protobuf
message RBAC {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.config.filter.http.rbac.v2.RBAC";

  // The primary RBAC policy which will be applied globally, to all the incoming requests.
  //
  // * If absent, no RBAC enforcement occurs.
  // * If set but empty, all requests are denied.
  //
  // .. note::
  //
  //   When both ``rules`` and ``matcher`` are configured, ``rules`` will be ignored.
  //
  config.rbac.v3.RBAC rules = 1
      [(udpa.annotations.field_migrate).oneof_promotion = "rules_specifier"];

  // If specified, rules will emit stats with the given prefix.
  // This is useful for distinguishing metrics when multiple RBAC filters are configured.
  string rules_stat_prefix = 6;

  // Match tree for evaluating RBAC actions on incoming requests. Requests not matching any matcher will be denied.
  //
  // * If absent, no RBAC enforcement occurs.
  // * If set but empty, all requests are denied.
  //
  xds.type.matcher.v3.Matcher matcher = 4
      [(udpa.annotations.field_migrate).oneof_promotion = "rules_specifier"];

  // Shadow policy for testing RBAC rules without enforcing them. These rules generate stats and logs but do not deny
  // requests. If absent, no shadow RBAC policy will be applied.
  //
  // .. note::
  //
  //   When both ``shadow_rules`` and ``shadow_matcher`` are configured, ``shadow_rules`` will be ignored.
  //
  config.rbac.v3.RBAC shadow_rules = 2
      [(udpa.annotations.field_migrate).oneof_promotion = "shadow_rules_specifier"];

  // If absent, no shadow matcher will be applied.
  // Match tree for testing RBAC rules through stats and logs without enforcing them.
  // If absent, no shadow matching occurs.
  xds.type.matcher.v3.Matcher shadow_matcher = 5
      [(udpa.annotations.field_migrate).oneof_promotion = "shadow_rules_specifier"];

  // If specified, shadow rules will emit stats with the given prefix.
  // This is useful for distinguishing metrics when multiple RBAC filters use shadow rules.
  string shadow_rules_stat_prefix = 3;

  // If ``track_per_rule_stats`` is ``true``, counters will be published for each rule and shadow rule.
  bool track_per_rule_stats = 7;
}

message RBACPerRoute {
  option (udpa.annotations.versioning).previous_message_type =
      "envoy.config.filter.http.rbac.v2.RBACPerRoute";

  reserved 1;

  // Per-route specific RBAC configuration that overrides the global RBAC configuration.
  // If absent, RBAC policy will be disabled for this route.
  RBAC rbac = 2;
}
```

此段说明 `rules` 与 `shadow_rules` 不配置时不执行，配置空消息则全部拒绝；`matcher`/`shadow_matcher` 与规则同配时规则被忽略，matcher 未匹配任何分支时默认拒绝；影子规则只记录统计与日志不拒绝。还定义 `rules_stat_prefix`、`shadow_rules_stat_prefix`、`track_per_rule_stats`。`RBACPerRoute` 中若 `rbac` 为空则在该路由禁用 RBAC，非空则覆盖全局配置。

### 25. RBAC 动作、策略结构、权限与主体语义

原文件 `api/envoy/config/rbac/v3/rbac.proto` L89-210：
```protobuf
message RBAC {
  option (udpa.annotations.versioning).previous_message_type = "envoy.config.rbac.v2.RBAC";

  // Should we do safe-list or block-list style access control?
  enum Action {
    // The policies grant access to principals. The rest are denied. This is safe-list style
    // access control. This is the default type.
    ALLOW = 0;

    // The policies deny access to principals. The rest are allowed. This is block-list style
    // access control.
    DENY = 1;

    // The policies set the ``access_log_hint`` dynamic metadata key based on if requests match.
    // All requests are allowed.
    LOG = 2;
  }

  message AuditLoggingOptions {
    // Deny and allow here refer to RBAC decisions, not actions.
    enum AuditCondition {
      // Never audit.
      NONE = 0;

      // Audit when RBAC denies the request.
      ON_DENY = 1;

      // Audit when RBAC allows the request.
      ON_ALLOW = 2;

      // Audit whether RBAC allows or denies the request.
      ON_DENY_AND_ALLOW = 3;
    }

    // [#not-implemented-hide:]
    message AuditLoggerConfig {
      // Typed logger configuration.
      //
      // [#extension-category: envoy.rbac.audit_loggers]
      core.v3.TypedExtensionConfig audit_logger = 1;

      // If true, when the logger is not supported, the data plane will not NACK but simply ignore it.
      bool is_optional = 2;
    }

    // Condition for the audit logging to happen.
    // If this condition is met, all the audit loggers configured here will be invoked.
    //
    // [#not-implemented-hide:]
    AuditCondition audit_condition = 1 [(validate.rules).enum = {defined_only: true}];

    // Configurations for RBAC-based authorization audit loggers.
    //
    // [#not-implemented-hide:]
    repeated AuditLoggerConfig logger_configs = 2;
  }

  // The action to take if a policy matches. Every action either allows or denies a request,
  // and can also carry out action-specific operations.
  //
  // Actions:
  //
  //  * ``ALLOW``: Allows the request if and only if there is a policy that matches
  //    the request.
  //  * ``DENY``: Allows the request if and only if there are no policies that
  //    match the request.
  //  * ``LOG``: Allows all requests. If at least one policy matches, the dynamic
  //    metadata key ``access_log_hint`` is set to the value ``true`` under the shared
  //    key namespace ``envoy.common``. If no policies match, it is set to ``false``.
  //    Other actions do not modify this key.
  //
  Action action = 1 [(validate.rules).enum = {defined_only: true}];

  // Maps from policy name to policy. A match occurs when at least one policy matches the request.
  // The policies are evaluated in lexicographic order of the policy name.
  map<string, Policy> policies = 2;

  // Audit logging options that include the condition for audit logging to happen
  // and audit logger configurations.
  //
  // [#not-implemented-hide:]
  AuditLoggingOptions audit_logging_options = 3;
}

// Policy specifies a role and the principals that are assigned/denied the role.
// A policy matches if and only if at least one of its permissions match the
// action taking place AND at least one of its principals match the downstream
// AND the condition is true if specified.
// [#next-free-field: 6]
message Policy {
  option (udpa.annotations.versioning).previous_message_type = "envoy.config.rbac.v2.Policy";

  // Required. The set of permissions that define a role. Each permission is
  // matched with OR semantics. To match all actions for this policy, a single
  // Permission with the ``any`` field set to true should be used.
  repeated Permission permissions = 1 [(validate.rules).repeated = {min_items: 1}];

  // Required. The set of principals that are assigned/denied the role based on
  // “action”. Each principal is matched with OR semantics. To match all
  // downstreams for this policy, a single Principal with the ``any`` field set to
  // true should be used.
  repeated Principal principals = 2 [(validate.rules).repeated = {min_items: 1}];

  // An optional symbolic expression specifying an access control
  // :ref:`condition <arch_overview_condition>`. The condition is combined
  // with the permissions and the principals as a clause with AND semantics.
  // Only be used when checked_condition is not used.
  google.api.expr.v1alpha1.Expr condition = 3
      [(udpa.annotations.field_migrate).oneof_promotion = "expression_specifier"];

  // [#not-implemented-hide:]
  // An optional symbolic expression that has been successfully type checked.
  // Only be used when condition is not used.
  google.api.expr.v1alpha1.CheckedExpr checked_condition = 4
      [(udpa.annotations.field_migrate).oneof_promotion = "expression_specifier"];

  // CEL expression configuration that modifies the evaluation behavior of the ``condition`` field.
  // If specified, string conversion, concatenation, and manipulation functions may be enabled
  // for the CEL expression. See :ref:`CelExpressionConfig <envoy_v3_api_msg_config.core.v3.CelExpressionConfig>`
  // for more details.
  core.v3.CelExpressionConfig cel_config = 5;
}
```

这段定义动作默认 `ALLOW`、`DENY` 与 `LOG`（允许但记录日志提示），策略按名称字典序评估且首个匹配生效，至少一个策略匹配才视为 matched；`Policy` 由 permissions 的 OR 集合与 principals 的 OR 集合按 AND 组合，并可选附加 CEL condition。注释还说明 `authenticated` 在宽松 TLS 设置下可能接受未认证连接，`url_path` 不含查询串，以及 `remote_ip` 可能受 XFF 影响。

### 26. RBAC `Action` 消息与 LOG 语义

原文件 `api/envoy/config/rbac/v3/rbac.proto` L446-470：
```protobuf
// Action defines the result of allowance or denial when a request matches the matcher.
message Action {
  // The name indicates the policy name.
  string name = 1 [(validate.rules).string = {min_len: 1}];

  // The action to take if the matcher matches. Every action either allows or denies a request,
  // and can also carry out action-specific operations.
  //
  // **Actions:**
  //
  //  * ``ALLOW``: If the request gets matched on ALLOW, it is permitted.
  //  * ``DENY``: If the request gets matched on DENY, it is not permitted.
  //  * ``LOG``: If the request gets matched on LOG, it is permitted. Besides, the
  //    dynamic metadata key ``access_log_hint`` under the shared key namespace
  //    ``envoy.common`` will be set to the value ``true``.
  //  * If the request cannot get matched, it will fallback to ``DENY``.
  //
  // **Log behavior:**
  //
  //  If the RBAC matcher contains at least one LOG action, the dynamic
  //  metadata key ``access_log_hint`` will be set based on if the request
  //  get matched on the LOG action.
  //
  RBAC.Action action = 2;
}
```

`Action` 含 `name` 与动作类型：`ALLOW` 表示允许，`DENY` 表示拒绝，`LOG` 表示允许并在请求匹配该策略时设置 `access_log_hint`。没有策略匹配时默认为 DENY；配置中存在 LOG 动作时，每个请求都会结合是否命中 LOG 策略计算访问日志提示。该语义说明 LOG 既不是拒绝也不是单纯的观测旁路，需要与其他策略名顺序一起理解。

### 27. HTTP 匹配数据输入：同名头合并

原文件 `source/common/http/matching/inputs.h` L18-43：
```cpp
template <class HeaderType>
class HttpHeadersDataInputBase : public Matcher::DataInput<HttpMatchingData> {
public:
  explicit HttpHeadersDataInputBase(const std::string& name) : name_(name) {}

  virtual OptRef<const HeaderType> headerMap(const HttpMatchingData& data) const PURE;

  Matcher::DataInputGetResult get(const HttpMatchingData& data) const override {
    const OptRef<const HeaderType> maybe_headers = headerMap(data);

    if (!maybe_headers) {
      return Matcher::DataInputGetResult::NoData(Matcher::DataAvailability::NotAvailable);
    }

    auto header_string = HeaderUtility::getAllOfHeaderAsString(*maybe_headers, name_, ",");

    if (header_string.result()) {
      return Matcher::DataInputGetResult::CreateString(std::string(header_string.result().value()));
    }

    return Matcher::DataInputGetResult::NoData();
  }

private:
  const LowerCaseString name_;
};
```

`HttpHeadersDataInputBase` 从 HTTP 匹配数据取出请求头 map，再调用 `HeaderUtility::getAllOfHeaderAsString(*map, name_, ",")` 合并同名多值（以逗号连接）后交给 matcher。该实现与 RBAC 规则引擎的 `HeaderMatcher` 可能走逐值匹配的路径不同；使用 matcher API 编写头匹配时，同名多值的呈现形态取决于匹配数据输入层的合并逻辑。

### 28. 通用列表匹配器的短路与递归语义

原文件 `source/common/matcher/list_matcher.h` L10-52：
```cpp
/**
 * A match tree that iterates over a list of matchers to find the first one that matches. If one
 * does, the ActionMatchResult will be the one specified by the individual matcher.
 */
template <class DataType> class ListMatcher : public MatchTree<DataType> {
public:
  explicit ListMatcher(std::optional<OnMatch<DataType>> on_no_match) : on_no_match_(on_no_match) {}

  ActionMatchResult match(const DataType& matching_data,
                          SkippedMatchCb skipped_match_cb = nullptr) override {
    for (const auto& matcher : matchers_) {
      MatchResult result = matcher.first->match(matching_data);

      // One of the matchers don't have enough information, bail on evaluating the match.
      if (result == MatchResult::InsufficientData) {
        return ActionMatchResult::insufficientData();
      }
      if (result == MatchResult::NoMatch) {
        continue;
      }

      ActionMatchResult processed_result = MatchTree<DataType>::handleRecursionAndSkips(
          matcher.second, matching_data, skipped_match_cb);
      // Continue to next matcher if the result is a no-match or is skipped.
      if (processed_result.isNoMatch()) {
        continue;
      }
      return processed_result;
    }

    // Return on-no-match, after keep_matching and/or recursion handling.
    return MatchTree<DataType>::handleRecursionAndSkips(on_no_match_, matching_data,
                                                        skipped_match_cb);
  }

  void addMatcher(FieldMatcherPtr<DataType>&& matcher, OnMatch<DataType> action) {
    matchers_.emplace_back(std::move(matcher), std::move(action));
  }

private:
  std::optional<OnMatch<DataType>> on_no_match_;
  std::vector<std::pair<FieldMatcherPtr<DataType>, OnMatch<DataType>>> matchers_;
};
```

`ListMatcher` 顺序遍历子 matcher：任一子项返回 `InsufficientData` 时立即向上传播该状态；返回 `NoMatch` 则继续；返回 `Matched` 后调用 `handleRecursionAndSkips` 检查递归与跳过条件，若要求继续则看下一个子项，否则立即返回匹配结果；遍历结束返回配置的 `on_no_match`。该语义决定了 matcher 树在数据不完整或启用短路时如何得出最终结果。

## 静态观察与未执行声明

本篇全部节选、行号、默认值与分支说明均来自固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2` 的归档原文与官方文档静态阅读；所有调用顺序、拒绝结果与运行时交互均未在真实 Envoy 进程中复现。全部内容未安装、未编译、未启动、未执行 Envoy 或任何依赖，相关结论未执行、未实测；凡涉及运行态表现、插件扩展行为或与上游文档存在差异之处，均以归档源码文本为准并需在后续隔离环境中另行核验。
