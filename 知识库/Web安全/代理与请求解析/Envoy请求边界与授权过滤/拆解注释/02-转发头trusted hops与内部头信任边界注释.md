# 拆解注释 02：转发头、trusted hops 与内部头信任边界

本篇围绕 Envoy `v1.40.2` 的 `use_remote_address`、`xff_num_trusted_hops`、原始 IP 检测扩展、内部地址判定的默认空实现、`mutateRequestHeaders`、`x-forwarded-*` 与 `x-envoy-*` 内部头的写入和清洗、XFF 解析、`Connection` 头清洗以及官方文档中的转发头说明，节选 28 处上游原文并逐段说明。所有行号均对应固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2`（标签 `v1.40.2`，提交日期 2026-10-27）的 `envoy-v1.40.2/` 根相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Envoy，未运行任何请求、代理或测试，结论未执行、未实测。

## 一、内部地址配置与远端地址/信任跳数配置

### 1. 默认内部地址配置恒返回 false

原文件 `source/common/http/conn_manager_config.h` L183-198：
```cpp
/**
 * Configuration for what addresses should be considered internal beyond the defaults.
 */
class InternalAddressConfig {
public:
  virtual ~InternalAddressConfig() = default;
  virtual bool isInternalAddress(const Network::Address::Instance& address) const PURE;
};

/**
 * Determines if an address is internal based on whether it is an RFC1918 ip address.
 */
class DefaultInternalAddressConfig : public Http::InternalAddressConfig {
public:
  bool isInternalAddress(const Network::Address::Instance&) const override { return false; }
};
```

`DefaultInternalAddressConfig::isInternalAddress` 对任何地址都返回 `false`；尽管类注释仍提及 RFC1918 与 RFC4193 等私有网段，实际默认实现并不把任何地址视为内部地址。该实现与 HCM proto 中 `internal_address_config` 的警告一致：自 1.33.0 起，未显式配置时不存在默认可信的内部 IP 段。这一默认值直接影响 `x-envoy-internal` 的设置与 `edge_request` 判定。

### 2. `use_remote_address` 与 `xff_num_trusted_hops`

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L754-769：
```protobuf
  // If set to true, the connection manager will use the real remote address
  // of the client connection when determining internal versus external origin and manipulating
  // various headers. If set to false or absent, the connection manager will use the
  // :ref:`config_http_conn_man_headers_x-forwarded-for` HTTP header. See the documentation for
  // :ref:`config_http_conn_man_headers_x-forwarded-for`,
  // :ref:`config_http_conn_man_headers_x-envoy-internal`, and
  // :ref:`config_http_conn_man_headers_x-envoy-external-address` for more information.
  google.protobuf.BoolValue use_remote_address = 14
      [(udpa.annotations.security).configure_for_untrusted_downstream = true];

  // The number of additional ingress proxy hops from the right side of the
  // :ref:`config_http_conn_man_headers_x-forwarded-for` HTTP header to trust when
  // determining the origin client's IP address. The default is zero if this option
  // is not specified. See the documentation for
  // :ref:`config_http_conn_man_headers_x-forwarded-for` for more information.
  uint32 xff_num_trusted_hops = 19;
```

`use_remote_address` 默认 `false`，此时 Envoy 以透明模式处理转发头，不能假设它一定会改写客户端传入的 `x-forwarded-for`；设为 `true` 后，Envoy 使用连接远端地址参与原始地址判定并追加 XFF。`xff_num_trusted_hops` 默认 0，用于从 XFF 右侧跳过指定数量的可信跳；非 0 时只取跳过后的最后一个地址作为最终远端地址，相关示例和边界见后面的 `headers.rst` 节选。

### 3. `original_ip_detection_extensions` 与互斥约束

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L771-787：
```protobuf
  // Configuration for original IP detection extensions.
  //
  // When these extensions are configured, Envoy will invoke them with the incoming request headers and
  // details about the downstream connection, including the directly connected address. Each extension uses
  // this information to determine the effective remote IP address for the request. If an extension cannot
  // identify the original IP address and isn't set to reject the request, Envoy will sequentially attempt
  // the remaining extensions until one successfully determines the IP or explicitly rejects the request.
  // If all extensions fail without rejection, Envoy defaults to using the directly connected remote address.
  //
  // .. warning::
  //    These extensions cannot be configured simultaneously with :ref:`use_remote_address
  //    <envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.use_remote_address>`
  //    or :ref:`xff_num_trusted_hops
  //    <envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.xff_num_trusted_hops>`.
  //
  // [#extension-category: envoy.http.original_ip_detection]
  repeated config.core.v3.TypedExtensionConfig original_ip_detection_extensions = 46;
```

该扩展用于自定义原始客户端 IP 检测逻辑，且不能与 `use_remote_address` 或 `xff_num_trusted_hops` 同时配置。扩展的检测结果可以决定最终远端地址，也可以通过回调拒绝请求；若扩展未给出结果，仍会走连接地址兜底。它在 `mutateRequestHeaders` 中先于 XFF 追加与方案判断执行，因此改变的是后续内部/外部判定和 `x-forwarded-*` 的输入。

### 4. `internal_address_config` 的默认边界警告

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L798-830：
```protobuf
  // Configures what network addresses are considered internal for stats and header sanitation
  // purposes. If unspecified, only RFC1918 IP addresses will be considered internal.
  // See the documentation for :ref:`config_http_conn_man_headers_x-envoy-internal` for more
  // information about internal/external addresses.
  //
  // .. warning::
  //     As of Envoy 1.33.0 no IP addresses will be considered trusted. If you have tooling such as probes
  //     on your private network which need to be treated as trusted (e.g. changing arbitrary x-envoy headers)
  //     you will have to manually include those addresses or CIDR ranges like:
  //
  // .. validated-code-block:: yaml
  //   :type-name: envoy.extensions.filters.network.http_connection_manager.v3.InternalAddressConfig
  //
  //   cidr_ranges:
  //       address_prefix: 10.0.0.0
  //       prefix_len: 8
  //   cidr_ranges:
  //       address_prefix: 192.168.0.0
  //       prefix_len: 16
  //   cidr_ranges:
  //       address_prefix: 172.16.0.0
  //       prefix_len: 12
  //   cidr_ranges:
  //       address_prefix: 127.0.0.1
  //       prefix_len: 32
  //   cidr_ranges:
  //       address_prefix: fd00::
  //       prefix_len: 8
  //   cidr_ranges:
  //       address_prefix: ::1
  //       prefix_len: 128
  //
  InternalAddressConfig internal_address_config = 25;
```

这段注释先叙述历史上把 RFC1918 等网段视为内部地址的背景，随后以警告明确说明自 1.33.0 起不再存在默认的内部地址；只有显式配置 `internal_address_config` 中的 CIDR 或设为 `false` 等，才按配置判定。对应源码 `DefaultInternalAddressConfig` 恒返回 `false`。阅读文档时不能只摘取前半段的 RFC1918 描述，否则会误以为默认把私网来源视为内部请求。

### 5. `skip_xff_append` 配置

原文件 `api/envoy/extensions/filters/network/http_connection_manager/v3/http_connection_manager.proto` L832-840：
```protobuf
  // If set, Envoy will not append the remote address to the
  // :ref:`config_http_conn_man_headers_x-forwarded-for` HTTP header. This may be used in
  // conjunction with HTTP filters that explicitly manipulate XFF after the HTTP connection manager
  // has mutated the request headers. While :ref:`use_remote_address
  // <envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.use_remote_address>`
  // will also suppress XFF addition, it has consequences for logging and other
  // Envoy uses of the remote address, so ``skip_xff_append`` should be used
  // when only an elision of XFF addition is intended.
  bool skip_xff_append = 21;
```

`skip_xff_append` 让 Envoy 在使用远端地址或原始 IP 检测扩展时跳过向请求头追加 `x-forwarded-for`。它只影响追加动作，不改变 `use_remote_address` 对内部/外部判定和 `x-forwarded-for` 信任计算的影响。对于依赖 XFF 日志、审计或上游限流的链路，开启该选项会改变请求到达上游时 XFF 的最右项含义。

## 二、`mutateRequestHeaders` 的转发头与内部头处理

### 6. XFF 追加的地址选择

原文件 `source/common/http/conn_manager_utility.cc` L111-119：
```cpp
void ConnectionManagerUtility::appendXff(RequestHeaderMap& request_headers,
                                         Network::Connection& connection,
                                         ConnectionManagerConfig& config) {
  if (Network::Utility::isLoopbackAddress(*connection.connectionInfoProvider().remoteAddress())) {
    Utility::appendXff(request_headers, config.localAddress());
  } else {
    Utility::appendXff(request_headers, *connection.connectionInfoProvider().remoteAddress());
  }
}
```

`appendXff` 在追加 XFF 时，若连接远端地址是回环地址则使用配置的本地地址，否则使用连接远端地址。这样做的原因是同机前置代理场景下回环地址对下游缺乏区分度，Envoy 用监听本地地址提供更有意义的来源信息。这里选择出的地址会作为 XFF 最右侧新项追加，并成为后续 trusted hops 解析的起点。

### 7. 早期头清洗与 hop-by-hop 头处理

原文件 `source/common/http/conn_manager_utility.cc` L121-155：
```cpp
ConnectionManagerUtility::MutateRequestHeadersResult ConnectionManagerUtility::mutateRequestHeaders(
    RequestHeaderMap& request_headers, Network::Connection& connection,
    ConnectionManagerConfig& config, const Router::Config& route_config,
    const LocalInfo::LocalInfo& local_info, const StreamInfo::StreamInfo& stream_info) {

  for (const auto& extension : config.earlyHeaderMutationExtensions()) {
    if (!extension->mutate(request_headers, stream_info)) {
      break;
    }
  }

  // If this is a Upgrade request, do not remove the Connection and Upgrade headers,
  // as we forward them verbatim to the upstream hosts.
  if (!Utility::isUpgrade(request_headers)) {
    request_headers.removeConnection();
    request_headers.removeUpgrade();

    sanitizeTEHeader(request_headers);
  }

  // Clean proxy headers.
  request_headers.removeEnvoyInternalRequest();
  request_headers.removeKeepAlive();
  request_headers.removeProxyConnection();
  request_headers.removeTransferEncoding();

  // Sanitize referer field if exists.
  auto result = request_headers.get(Http::CustomHeaders::get().Referer);
  if (!result.empty()) {
    if (result.size() > 1 || !Utility::isValidRefererValue(result[0]->value().getStringView())) {
      // A request header shouldn't have multiple referer field.
      request_headers.remove(Http::CustomHeaders::get().Referer);
    }
  }

```

`mutateRequestHeaders` 开头先执行早期头变异；对非 Upgrade 请求移除 `Connection`、`Upgrade`，并调用 `sanitizeConnectionHeader` 清洗 `Connection` 提名头与 `TE`；同时移除客户端可能伪造的 `x-envoy-internal`、`Keep-Alive`、`Proxy-Connection`、`Transfer-Encoding` 等内部或逐跳头。`referer` 若出现多个值或值不合法则被删除。这个阶段保证在后续信任判断之前清理掉客户端自带的内部标记。

### 8. `use_remote_address=true` 的最终远端地址与转发头更新

原文件 `source/common/http/conn_manager_utility.cc` L156-195：
```cpp
  // If we are "using remote address" this means that we create/append to XFF with our immediate
  // peer. Cases where we don't "use remote address" include trusted double proxy where we expect
  // our peer to have already properly set XFF, etc.
  Network::Address::InstanceConstSharedPtr final_remote_address;
  bool allow_trusted_address_checks = false;
  const uint32_t xff_num_trusted_hops = config.xffNumTrustedHops();

  if (config.useRemoteAddress()) {
    allow_trusted_address_checks = request_headers.ForwardedFor() == nullptr;
    // If there are any trusted proxies in front of this Envoy instance (as indicated by
    // the xff_num_trusted_hops configuration option), get the trusted client address
    // from the XFF before we append to XFF.
    if (xff_num_trusted_hops > 0) {
      final_remote_address =
          Utility::getLastAddressFromXFF(request_headers, xff_num_trusted_hops - 1).address_;
    }
    // If there aren't any trusted proxies in front of this Envoy instance, or there
    // are but they didn't populate XFF properly, the trusted client address is the
    // source address of the immediate downstream's connection to us.
    if (final_remote_address == nullptr) {
      final_remote_address = connection.connectionInfoProvider().remoteAddress();
    }
    if (!config.skipXffAppend()) {
      appendXff(request_headers, connection, config);
    }
    // If the prior hop is not a trusted proxy, overwrite any
    // x-forwarded-proto/x-forwarded-port value it set as untrusted. Alternately if no
    // x-forwarded-proto/x-forwarded-port header exists, add one if configured.
    if (xff_num_trusted_hops == 0 || request_headers.ForwardedProto() == nullptr) {
      request_headers.setReferenceForwardedProto(
          getSchemeFromProxyProtocolOrConnection(connection, config));
    }
    if (config.appendXForwardedPort() &&
        (xff_num_trusted_hops == 0 || request_headers.ForwardedPort() == nullptr)) {
      const Envoy::Network::Address::Ip* ip =
          connection.streamInfo().downstreamAddressProvider().localAddress()->ip();
      if (ip) {
        request_headers.setForwardedPort(ip->port());
      }
    }
```

启用 `use_remote_address` 时，只有请求原本没有 XFF 才允许把 XFF 作为可信地址检查依据；配置了 `xff_num_trusted_hops` 时调用 `getLastAddressFromXFF` 跳过指定跳数取得 `final_remote_address`。随后按需追加 XFF，只在可信跳数为 0 或没有 XFP 时覆盖 `x-forwarded-proto`，开启 `append_x_forwarded_port` 时也按条件覆盖 `x-forwarded-port`。客户端传入的 XFF 只有在满足这些条件时才被 Envoy 当作可信输入。

### 9. `use_remote_address=false` 的透明模式与原始 IP 检测扩展

原文件 `source/common/http/conn_manager_utility.cc` L196-238：
```cpp
  } else {
    // If we are not using remote address, attempt to pull a valid IPv4 or IPv6 address out of XFF
    // or through an extension. An extension might be needed when XFF doesn't work (e.g. an
    // irregular network).
    //
    // If we find one, it will be used as the downstream address for logging. It may or may not be
    // used for determining internal/external status (see below).
    OriginalIPDetectionParams params = {request_headers,
                                        connection.connectionInfoProvider().remoteAddress()};
    for (const auto& detection_extension : config.originalIpDetectionExtensions()) {
      const auto result = detection_extension->detect(params);

      if (result.reject_options.has_value()) {
        return {nullptr, result.reject_options};
      }
      if (!result.skip_xff_append) {
        appendXff(request_headers, connection, config);
      }

      if (result.detected_remote_address) {
        final_remote_address = result.detected_remote_address;
        allow_trusted_address_checks = result.allow_trusted_address_checks;
        break;
      }
    }
  }

  // If the x-forwarded-proto header is not set, set it here, since Envoy uses it for determining
  // scheme and communicating it upstream.
  if (!request_headers.ForwardedProto()) {
    request_headers.setReferenceForwardedProto(
        getSchemeFromProxyProtocolOrConnection(connection, config));
  }

  // Usually, the x-forwarded-port header comes with x-forwarded-proto header. If the
  // x-forwarded-proto header is not set, set it here if append-x-forwarded-port is configured.
  if (config.appendXForwardedPort() && !request_headers.ForwardedPort()) {
    const Envoy::Network::Address::Ip* ip =
        connection.streamInfo().downstreamAddressProvider().localAddress()->ip();
    if (ip) {
      request_headers.setForwardedPort(ip->port());
    }
  }
```

未启用 `use_remote_address` 时，请求头原样保留 XFF；若配置了原始 IP 检测扩展，则调用扩展取得地址，扩展可以要求拒绝请求并影响 `allow_trusted_address_checks`，也可决定是否跳过 XFF 追加。未配置扩展时走默认透明逻辑：设置或保留 XFP/端口转发头，但不会把连接远端地址强塞进 XFF。此分支体现了透明模式与远端地址模式在信任边界上的根本差异。

### 10. scheme 推导、内部请求判定与 edge request

原文件 `source/common/http/conn_manager_utility.cc` L240-283：
```cpp
  if (config.schemeToSet().has_value()) {
    request_headers.setScheme(config.schemeToSet().value());
    request_headers.setForwardedProto(config.schemeToSet().value());
  }

  // If :scheme is not set, sets :scheme based on X-Forwarded-Proto if a valid scheme,
  // else encryption level.
  // X-Forwarded-Proto and :scheme may still differ if different values are sent from downstream.
  if (!request_headers.Scheme()) {
    request_headers.setScheme(
        getScheme(request_headers.getForwardedProtoValue(), connection.ssl() != nullptr));
  }
  request_headers.setScheme(absl::AsciiStrToLower(request_headers.getSchemeValue()));

  // At this point we can determine whether this is an internal or external request. The
  // determination of internal status uses the following:
  // 1) After remote address/XFF appending, the XFF header must contain a *single* address.
  // 2) The single address must be an internal address.
  // 3) If configured to not use remote address, but no XFF header is available, even if the real
  //    remote is internal, the request is considered external.
  // HUGE WARNING: The way we do this is not optimal but is how it worked "from the beginning" so
  //               we can't change it at this point. In the future we will likely need to add
  //               additional inference modes and make this mode legacy.
  const bool internal_request =
      allow_trusted_address_checks && final_remote_address != nullptr &&
      config.internalAddressConfig().isInternalAddress(*final_remote_address);

  // After determining internal request status, if there is no final remote address, due to no XFF,
  // busted XFF, etc., use the direct connection remote address for logging.
  if (final_remote_address == nullptr) {
    final_remote_address = connection.connectionInfoProvider().remoteAddress();
  }

  // Edge request is the request from external clients to front Envoy.
  // Request from front Envoy to the internal service will be treated as not edge request.
  const bool edge_request = !internal_request && config.useRemoteAddress();

  // If internal request, set header and do other internal only modifications.
  if (internal_request) {
    request_headers.setReferenceEnvoyInternalRequest(
        Headers::get().EnvoyInternalRequestValues.True);
  } else {
    cleanInternalHeaders(request_headers, edge_request, route_config.internalOnlyHeaders());
  }
```

这段先按显式配置或 XFP/TLS 推导并转小写 `:scheme`，再用 `allow_trusted_address_checks`、最终远端地址是否非空以及 `internalAddressConfig().isInternalAddress` 判定 `internal_request`。随后 `edge_request = !internal_request && useRemoteAddress`。内部请求写入 `x-envoy-internal: true`；非内部请求调用 `cleanInternalHeaders` 清除既有内部头，而不是写入 `x-envoy-internal: false`。没有可用最终地址时，日志使用的远端地址回退到连接地址。

### 11. User-Agent 与下游服务集群标记

原文件 `source/common/http/conn_manager_utility.cc` L285-293：
```cpp
  if (config.userAgent()) {
    request_headers.setEnvoyDownstreamServiceCluster(config.userAgent().value());
    const HeaderEntry* user_agent_header = request_headers.UserAgent();
    if (!user_agent_header || user_agent_header->value().empty()) {
      // Following setReference() is safe because user agent is constant for the life of the
      // listener.
      request_headers.setReferenceUserAgent(config.userAgent().value());
    }

```

配置了 `user_agent` 时，Envoy 把该值写入 `x-envoy-downstream-service-cluster`，并在请求缺少 User-Agent 或其为空时用引用方式补上 User-Agent。这个头属于内部元数据，外部请求经 `cleanInternalHeaders` 会先清除客户端自带值，避免客户端伪造下游服务集群标签；ext_authz 的 CheckRequest 中也会把该头作为下游服务标识来源之一。

### 12. 下游节点、Via、edge 外部地址与请求 ID

原文件 `source/common/http/conn_manager_utility.cc` L295-327：
```cpp
    if (!local_info.nodeName().empty()) {
      // Following setReference() is safe because local info is constant for the life of the server.
      request_headers.setReferenceEnvoyDownstreamServiceNode(local_info.nodeName());
    }
  }

  if (!config.via().empty()) {
    Utility::appendVia(request_headers, config.via());
  }

  // If we are an external request, AND we are "using remote address" (see above), we set
  // x-envoy-external-address since this is our first ingress point into the trusted network.
  if (edge_request && final_remote_address->type() == Network::Address::Type::Ip) {
    request_headers.setEnvoyExternalAddress(final_remote_address->ip()->addressAsString());
  }

  // Generate x-request-id for all edge requests, or if there is none.
  if (config.generateRequestId()) {
    config.requestIDExtension()->set(request_headers, edge_request,
                                     config.preserveExternalRequestId());
  }

  if (connection.connecting() && request_headers.get(Headers::get().EarlyData).empty()) {
    // Add an Early-Data header to indicate that this is a 0-RTT request according to
    // https://datatracker.ietf.org/doc/html/rfc8470#section-5.1.
    HeaderString value;
    value.setCopy("1");
    request_headers.addViaMove(HeaderString(Headers::get().EarlyData), std::move(value));
  }
  mutateXfccRequestHeader(request_headers, stream_info, connection, config);

  return {final_remote_address, std::nullopt};
}
```

这段在配置了本地节点名时写入 `x-envoy-downstream-service-node`，按配置追加 `Via` 头；在 edge 请求且最终远端地址是 IP 时设置 `x-envoy-external-address` 保存外部客户端地址，并按 `generate_request_id` 配置生成请求 ID。连接处于 connecting 状态且尚无 Early-Data 头时写入 `Early-Data: 1`，随后调用 `mutateXfccRequestHeader` 处理 XFCC。这些头多数属于内部或链路元数据，供 Envoy 自身和可信上游观测使用，而不是供客户端任意设置。

### 13. `TE` 头清洗只允许 trailers

原文件 `source/common/http/conn_manager_utility.cc` L329-349：
```cpp
void ConnectionManagerUtility::sanitizeTEHeader(RequestHeaderMap& request_headers) {
  absl::string_view te_header = request_headers.getTEValue();
  if (te_header.empty()) {
    return;
  }

  // If the TE header contains the "trailers" value, set the TE header to "trailers" only.
  std::vector<absl::string_view> te_values = absl::StrSplit(te_header, ',');
  for (const absl::string_view& te_value : te_values) {
    bool is_trailers =
        absl::StripAsciiWhitespace(te_value) == Http::Headers::get().TEValues.Trailers;

    if (is_trailers) {
      request_headers.setTE(Http::Headers::get().TEValues.Trailers);
      return;
    }
  }

  // If the TE header does not contain the "trailers" value, remove the TE header.
  request_headers.removeTE();
}
```

`sanitizeTEHeader` 解析客户端 `TE` 头：若值等于或包含 `trailers` 则保留，否则整头删除；若存在其他编码值则重新把 `TE` 设置为 `trailers`。该处理与 `Connection` 提名头清洗配合，避免客户端通过 `TE` 或逐跳头影响上游连接行为。在 HTTP/2 或 HTTP/3 请求进入 Envoy 时，该清洗同样发生在过滤器链与转发之前。

## 三、内部头清洗的分层边界

### 14. edge 请求剥离的头

原文件 `source/common/http/conn_manager_utility.cc` L351-360：
```cpp
void ConnectionManagerUtility::cleanInternalHeaders(
    RequestHeaderMap& request_headers, bool edge_request,
    const std::vector<Http::LowerCaseString>& internal_only_headers) {
  if (edge_request) {
    // Headers to be stripped from edge requests, i.e. to sanitize so
    // clients can't inject values.
    request_headers.removeEnvoyDecoratorOperation();
    request_headers.removeEnvoyDownstreamServiceCluster();
    request_headers.removeEnvoyDownstreamServiceNode();

```

`cleanInternalHeaders` 在 edge 请求下先移除 `x-envoy-decorator-operation`、`x-envoy-downstream-service-cluster` 与 `x-envoy-downstream-service-node`。这些头原本由前置 Envoy 或可信下游写入，代表调用方身份或装饰信息；直接来自外部客户端时必须在入口剥离，否则会污染日志、路由装饰或外部授权看到的属性。

### 15. `x-envoy-original-path` 与 `x-envoy-original-host` 的剥离

原文件 `source/common/http/conn_manager_utility.cc` L362-367：
```cpp
    // these headers are hop by hop headers and should not be sent to upstream.
    request_headers.removeEnvoyOriginalPath();
    request_headers.removeEnvoyOriginalHost();
  }

  // Headers to be stripped from edge *and* intermediate-hop external requests.
```

edge 请求还会移除 `x-envoy-original-path` 与 `x-envoy-original-host`。这两类头最初用于在 Envoy 改写路径或 Host 前保留旧值，属于内部逐跳上下文；若不剥离，外部客户端可以伪造“原始路径/主机”误导审计或上游逻辑。该节选从移除语句开始，避开了上方源码注释中的开发提示行。

### 16. edge 与中间跳外部请求都剥离的内部头

原文件 `source/common/http/conn_manager_utility.cc` L369-392：
```cpp
  // the block above.
  request_headers.removeEnvoyRetriableStatusCodes();
  request_headers.removeEnvoyRetriableHeaderNames();
  request_headers.removeEnvoyRetryOn();
  request_headers.removeEnvoyRetryGrpcOn();
  request_headers.removeEnvoyMaxRetries();
  request_headers.removeEnvoyUpstreamAltStatName();
  request_headers.removeEnvoyUpstreamRequestTimeoutMs();
  request_headers.removeEnvoyUpstreamRequestPerTryTimeoutMs();
  request_headers.removeEnvoyUpstreamRequestTimeoutAltResponse();
  request_headers.removeEnvoyExpectedRequestTimeoutMs();
  request_headers.removeEnvoyForceTrace();
  request_headers.removeEnvoyIpTags();
  request_headers.removeEnvoyOriginalUrl();
  request_headers.removeEnvoyHedgeOnPerTryTimeout();
  if (Runtime::runtimeFeatureEnabled(
          "envoy.reloadable_features.sanitize_upstream_stream_duration_header")) {
    request_headers.removeEnvoyUpstreamStreamDurationMs();
  }

  for (const LowerCaseString& header : internal_only_headers) {
    request_headers.remove(header);
  }
}
```

这一段对 edge 与中间跳外部请求统一清除重试相关头（`x-envoy-retry-on`、`x-envoy-max-retries` 等）、超时相关头、`x-envoy-force-trace`、`x-envoy-ip-tags`、`x-envoy-original-url`、`x-envoy-hedge-on-per-try-timeout`，以及在 runtime 开关开启时清除 `x-envoy-upstream-stream-duration-ms`。最后还移除路由配置列出的 `internalOnlyHeaders`。这些清理动作确保外部跳无法通过自带 `x-envoy-*` 控制重试、追踪或上游行为。

## 四、响应头变异与通用头工具

### 17. 响应头逐跳处理、请求 ID 与 Via

原文件 `source/common/http/conn_manager_utility.cc` L705-757：
```cpp
void ConnectionManagerUtility::mutateResponseHeaders(ResponseHeaderMap& response_headers,
                                                     const RequestHeaderMap* request_headers,
                                                     ConnectionManagerConfig& config,
                                                     const std::string& via,
                                                     const StreamInfo::StreamInfo& stream_info,
                                                     absl::string_view proxy_name,
                                                     bool clear_hop_by_hop) {
  if (request_headers != nullptr && Utility::isUpgrade(*request_headers) &&
      Utility::isUpgrade(response_headers)) {
    // As in mutateRequestHeaders, Upgrade responses have special handling.
    //
    // Unlike mutateRequestHeaders there is no explicit protocol check. If Envoy is proxying an
    // upgrade response it has already passed the protocol checks.
    const bool no_body =
        (!response_headers.TransferEncoding() && !response_headers.ContentLength());

    const bool is_1xx = CodeUtility::is1xx(Utility::getResponseStatus(response_headers));

    // We are explicitly forbidden from setting content-length for 1xx responses
    // (RFC7230, Section 3.3.2). We ignore 204 because this is an upgrade.
    if (no_body && !is_1xx) {
      response_headers.setContentLength(uint64_t(0));
    }
  } else {
    // Only clear these hop by hop headers for non-upgrade connections.
    if (clear_hop_by_hop) {
      response_headers.removeConnection();
      response_headers.removeUpgrade();
    }
  }
  if (clear_hop_by_hop) {
    response_headers.removeTransferEncoding();
    // Only preserve Keep-Alive for HTTP/1.x downstream connections when the feature is enabled.
    // Keep-Alive is an HTTP/1.1 hop-by-hop header with no meaning in HTTP/2 or HTTP/3.
    const auto protocol = stream_info.protocol();
    if (!Runtime::runtimeFeatureEnabled(
            "envoy.reloadable_features.preserve_downstream_keepalive") ||
        !protocol.has_value() || *protocol >= Protocol::Http2) {
      response_headers.removeKeepAlive();
    }
    response_headers.removeProxyConnection();
  }

  if (request_headers != nullptr &&
      (config.alwaysSetRequestIdInResponse() || request_headers->EnvoyForceTrace())) {
    config.requestIDExtension()->setInResponse(response_headers, *request_headers);
  }
  if (!via.empty()) {
    Utility::appendVia(response_headers, via);
  }

  setProxyStatusHeader(response_headers, config, stream_info, proxy_name);
}
```

`mutateResponseHeaders` 对 Upgrade 响应保留特殊处理：若既无 `Transfer-Encoding` 也无 `Content-Length` 且不是 1xx，会补 `Content-Length: 0`；非 Upgrade 响应在要求时移除 `Connection` 与 `Upgrade`。随后移除 `Transfer-Encoding`、按 runtime 与协议版本决定是否保留 `Keep-Alive`、移除 `Proxy-Connection`；再按配置写入请求 ID、追加 `Via` 并设置 `Proxy-Status`。该函数决定客户端最终看到的响应头集合。

### 18. 通用 XFF 追加函数

原文件 `source/common/http/utility.cc` L431-438：
```cpp
void Utility::appendXff(RequestHeaderMap& headers,
                        const Network::Address::Instance& remote_address) {
  if (remote_address.type() != Network::Address::Type::Ip) {
    return;
  }

  headers.appendForwardedFor(remote_address.ip()->addressAsString(), ",");
}
```

`Utility::appendXff` 仅对 IP 类型的下游地址执行追加，把地址格式化为字符串后用逗号追加到 `x-forwarded-for`。它不处理非 IP 地址，也不负责判断地址是否可信；是否调用它、调用前如何计算最终远端地址由 `ConnectionManagerUtility::mutateRequestHeaders` 决定。这一点对理解 XFF 哪些情况下会被修改很关键。

### 19. Host 改写的伴随头：原始 Host 与 `x-forwarded-host`

原文件 `source/common/http/utility.cc` L447-467：
```cpp
void Utility::updateAuthority(RequestHeaderMap& headers, absl::string_view hostname,
                              bool append_xfh, bool keep_old) {
  if (const absl::string_view host = headers.getHostValue(); !host.empty()) {
    // Insert the x-envoy-original-host header if required.
    if (keep_old) {
      headers.setEnvoyOriginalHost(host);
    }

    // Append the x-forwarded-host header if required. Only append to x-forwarded-host
    // if the value was not the last value appended.
    if (append_xfh) {
      const absl::InlinedVector<absl::string_view, 4> xfh_split =
          absl::StrSplit(headers.getForwardedHostValue(), ',', absl::SkipWhitespace());
      if (xfh_split.empty() || xfh_split.back() != host) {
        headers.appendForwardedHost(host, ",");
      }
    }
  }

  headers.setHost(hostname);
}
```

`Utility::updateAuthority` 在改写 Host/`:authority` 前，可按策略把旧值保存到 `x-envoy-original-host`，并把旧 Host 追加到 `x-forwarded-host`（避免与最后一项重复），最后设置新的 Host。该辅助函数常被 Host 改写或路由相关逻辑调用，因此 `x-forwarded-host` 的最后一项通常代表改写前的 Host，`x-envoy-original-host` 则保留最原始值。

### 20. 基于可信 CIDR 的 XFF 地址提取

原文件 `source/common/http/utility.cc` L844-887：
```cpp
Utility::GetLastAddressFromXffInfo Utility::getLastNonTrustedAddressFromXFF(
    const Http::RequestHeaderMap& request_headers,
    absl::Span<const Network::Address::CidrRange> trusted_cidrs) {
  const auto xff_header = request_headers.getForwardedForValue();
  static constexpr size_t MAX_ALLOWED_XFF_ENTRIES = 20;

  absl::InlinedVector<absl::string_view, 3> xff_entries = absl::StrSplit(xff_header, ',');
  // If there are more than 20 entries in the XFF header, refuse to parse.
  // There are very few valid use cases for this many entries and parsing too many has
  // a performance impact.
  if (xff_entries.size() > MAX_ALLOWED_XFF_ENTRIES) {
    ENVOY_LOG_MISC(trace, "Too many entries in x-forwarded-for header");
    return {nullptr, false};
  }

  Network::Address::InstanceConstSharedPtr last_valid_addr;

  for (auto it = xff_entries.rbegin(); it != xff_entries.rend(); it++) {
    const absl::string_view entry = StringUtil::trim(*it);
    auto addr = Network::Utility::parseInternetAddressNoThrow(std::string(entry));
    if (addr == nullptr) {
      return {nullptr, false};
    }
    last_valid_addr = addr;

    bool remote_address_is_trusted_proxy = false;
    for (const auto& cidr : trusted_cidrs) {
      if (cidr.isInRange(*addr.get())) {
        remote_address_is_trusted_proxy = true;
        break;
      }
    }

    if (remote_address_is_trusted_proxy) {
      continue;
    }

    // If we reach here we found a non-trusted address
    return {addr, xff_entries.size() == 1};
  }
  // If we reach this point all addresses in XFF were considered trusted, so return
  // first IP in XFF (the last in the reverse-evaluated chain).
  return {last_valid_addr, xff_entries.size() == 1};
}
```

`getLastNonTrustedAddressFromXFF` 把 XFF 拆成最多 20 项；超过上限或解析失败返回空结果。它从右向左跳过属于可信 CIDR 的地址，遇到第一个非可信地址即返回；若全部都在可信集合内则返回最左项。返回值的第二个布尔量表示该地址是否为 XFF 中唯一一项。这个函数是原始 IP 检测或可信代理场景中判断客户端地址的核心，超过 20 项的 XFF 不会被当作可信输入。

### 21. 按跳数跳过 XFF 项的解析

原文件 `source/common/http/utility.cc` L889-920：
```cpp
Utility::GetLastAddressFromXffInfo
Utility::getLastAddressFromXFF(const Http::RequestHeaderMap& request_headers,
                               uint32_t num_to_skip) {
  const auto xff_header = request_headers.ForwardedFor();
  if (xff_header == nullptr) {
    return {nullptr, false};
  }

  absl::string_view xff_string(xff_header->value().getStringView());
  static constexpr absl::string_view separator(",");
  // Ignore the last num_to_skip addresses at the end of XFF.
  for (uint32_t i = 0; i < num_to_skip; i++) {
    const absl::string_view::size_type last_comma = xff_string.rfind(separator);
    if (last_comma == absl::string_view::npos) {
      return {nullptr, false};
    }
    xff_string = xff_string.substr(0, last_comma);
  }
  // The text after the last remaining comma, or the entirety of the string if there
  // is no comma, is the requested IP address.
  const absl::string_view::size_type last_comma = xff_string.rfind(separator);
  if (last_comma != absl::string_view::npos && last_comma + separator.size() < xff_string.size()) {
    xff_string = xff_string.substr(last_comma + separator.size());
  }

  // Ignore the whitespace, since they are allowed in HTTP lists (see RFC7239#section-7.1).
  xff_string = StringUtil::ltrim(xff_string);
  xff_string = StringUtil::rtrim(xff_string);

  // This technically requires a copy because inet_pton takes a null terminated string. In
  // practice, we are working with a view at the end of the owning string, and could pass the
  // raw pointer.
```

`getLastAddressFromXFF` 从右向左按 `num_to_skip` 跳过指定数量的 XFF 项，取剩余部分的最后一项作为地址。注意这里的跳数语义是“跳过最右侧若干代理地址”；当 `num_to_skip` 为 0 且请求没有逗号时，函数仍返回该项的解析结果并标记为唯一地址。解析失败或所有项都被跳过时返回空结果。

### 22. XFF 单项边界与失败返回

原文件 `source/common/http/utility.cc` L922-928：
```cpp
  Network::Address::InstanceConstSharedPtr address =
      Network::Utility::parseInternetAddressNoThrow(std::string(xff_string));
  if (address != nullptr) {
    return {address, last_comma == absl::string_view::npos && num_to_skip == 0};
  }
  return {nullptr, false};
}
```

这一小段是 `getLastAddressFromXFF` 的收尾：未取到任何可解析地址时，返回空字符串与 `false`，调用方据此决定 `final_remote_address` 为空，进而影响内部请求判定与日志回退。它明确了“XFF 存在但格式无效”时不会臆造一个地址，也不会把连接远端地址误当作 XFF 可信结果。

### 23. `Connection` 提名头与 `TE` 清洗

原文件 `source/common/http/utility.cc` L930-975：
```cpp
bool Utility::sanitizeConnectionHeader(Http::RequestHeaderMap& headers) {
  static constexpr size_t MAX_ALLOWED_NOMINATED_HEADERS = 10;
  static constexpr size_t MAX_ALLOWED_TE_VALUE_SIZE = 256;

  // Remove any headers nominated by the Connection header. The TE header
  // is sanitized and removed only if it's empty after removing unsupported values
  // See https://github.com/envoyproxy/envoy/issues/8623
  const auto& cv = Http::Headers::get().ConnectionValues;
  const auto& connection_header_value = headers.Connection()->value();

  StringUtil::CaseUnorderedSet headers_to_remove{};
  std::vector<absl::string_view> connection_header_tokens =
      StringUtil::splitToken(connection_header_value.getStringView(), ",", false);

  // If we have 10 or more nominated headers, fail this request
  if (connection_header_tokens.size() >= MAX_ALLOWED_NOMINATED_HEADERS) {
    ENVOY_LOG_MISC(trace, "Too many nominated headers in request");
    return false;
  }

  // Split the connection header and evaluate each nominated header
  for (const auto& token : connection_header_tokens) {

    const auto token_sv = StringUtil::trim(token);

    // Build the LowerCaseString for header lookup
    const LowerCaseString lcs_header_to_remove{std::string(token_sv)};

    // If the Connection token value is not a nominated header, ignore it here since
    // the connection header is removed elsewhere when the H1 request is upgraded to H2
    if ((lcs_header_to_remove.get() == cv.Close) ||
        (lcs_header_to_remove.get() == cv.Http2Settings) ||
        (lcs_header_to_remove.get() == cv.KeepAlive) ||
        (lcs_header_to_remove.get() == cv.Upgrade)) {
      continue;
    }

    // By default we will remove any nominated headers
    bool keep_header = false;

    // Determine whether the nominated header contains invalid values
    HeaderMap::GetResult nominated_header;

    if (lcs_header_to_remove == Http::Headers::get().Connection) {
      // Remove the connection header from the nominated tokens if it's self nominated
      // The connection header itself is *not removed*
```

`sanitizeConnectionHeader` 解析 HTTP/1 `Connection` 头中的提名 token。提名头数量达到 10 个即视为异常并返回失败；若提名 `x-forwarded-for`、`x-forwarded-host`、`x-forwarded-proto` 或伪头则直接拒绝。对于 `TE`，值长度达到 256 也拒绝；只有 `trailers` 被保留，其他编码值会被改写。合法的其他提名头会从请求中移除，从而阻断通过逐跳头注入转发头或内部头的路径。

### 24. `Connection` 头清洗的收尾处理

原文件 `source/common/http/utility.cc` L976-992：
```cpp
      ENVOY_LOG_MISC(trace, "Skipping self nominated header [{}]", token_sv);
      keep_header = true;
      headers_to_remove.emplace(token_sv);

    } else if ((lcs_header_to_remove == Http::Headers::get().ForwardedFor) ||
               (lcs_header_to_remove == Http::Headers::get().ForwardedHost) ||
               (lcs_header_to_remove == Http::Headers::get().ForwardedProto) ||
               !token_sv.find(':')) {

      // An attacker could nominate an X-Forwarded* header, and its removal may mask
      // the origin of the incoming request and potentially alter its handling.
      // Additionally, pseudo headers should never be nominated. In both cases, we
      // should fail the request.
      // See: https://nathandavison.com/blog/abusing-http-hop-by-hop-request-headers

      ENVOY_LOG_MISC(trace, "Invalid nomination of {} header", token_sv);
      return false;
```

这段处理 `Connection` 自身被提名的情形：遇到自身提名时记录 trace 日志、跳过自身提名并仍将其同名 token 放入待移除集合，且注释明确 `Connection` 头自身不会被移除。若提名了 `x-forwarded-for`、`x-forwarded-host`、`x-forwarded-proto`，或 token 不含冒号而形似伪头，则记录日志并直接返回 false。`mutateRequestHeaders` 会在早期清洗阶段依据该返回值决定是否继续；返回 false 时请求会被拒绝，从而避免通过逐跳提名影响转发头或伪头。

## 五、官方转发头文档与源码行为对照

### 25. `x-forwarded-for` 文档与 trusted hops 取值规则

原文件 `docs/root/configuration/http/http_conn_man/headers.rst` L284-342：
```rst
.. attention::

  In general, ``use_remote_address`` should be set to true when Envoy is deployed as an edge
  node (aka a front proxy), whereas it may need to be set to false when Envoy is used as
  an internal service node in a mesh deployment.

.. _config_http_conn_man_headers_x-forwarded-for_trusted_client_address:

The value of ``use_remote_address`` controls how Envoy determines the *trusted client address*.
Given an HTTP request that has traveled through a series of zero or more proxies to reach
Envoy, the trusted client address is the earliest source IP address that is known to be
accurate. The source IP address of the immediate downstream node's connection to Envoy is
trusted. XFF *sometimes* can be trusted. Malicious clients can forge XFF, but the last
address in XFF can be trusted if it was put there by a trusted proxy.

Alternatively, Envoy supports
:ref:`extensions <envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.original_ip_detection_extensions>`
for determining the *trusted client address* or original IP address.

.. note::

 The use of such extensions cannot be mixed with ``use_remote_address`` nor ``xff_num_trusted_hops``.

Envoy's default rules for determining the trusted client address (*before* appending anything
to XFF) are:

* If ``use_remote_address`` is false and an XFF containing at least one IP address is
  present in the request, the trusted client address is the *last* (rightmost) IP address in XFF.
* Otherwise, the trusted client address is the source IP address of the immediate downstream
  node's connection to Envoy.

In an environment where there are one or more trusted proxies in front of an edge
Envoy instance, the ``xff_num_trusted_hops`` configuration option can be used to trust
additional addresses from XFF:

* If ``use_remote_address`` is false and ``xff_num_trusted_hops`` is set to a value *N* that is
  greater than zero, the trusted client address is the (N+1)th address from the right end of
  XFF. (If the XFF contains fewer than N+1 addresses, Envoy falls back to using the immediate
  downstream connection's source address as trusted client address.)
* If ``use_remote_address`` is true and ``xff_num_trusted_hops`` is set to a value *N* that is
  greater than zero, the trusted client address is the Nth address from the right end of XFF. (If
  the XFF contains fewer than N addresses, Envoy falls back to using the immediate downstream
  connection's source address as trusted client address.)

.. note::

 If the trusted client address should be determined from a list of known CIDRs, use the
 :ref:`xff <envoy_v3_api_msg_extensions.http.original_ip_detection.xff.v3.XffConfig>` original IP
 detection option instead.

* If the remote address is contained by an entry in ``xff_trusted_cidrs``, and the *last*
  (rightmost) entry is also contained by an entry in ``xff_trusted_cidrs``, the trusted client
  address is *second-last* IP address in XFF.
* If all entries in XFF are contained by an entry in ``xff_trusted_cidrs``, the trusted client
  address is the *first* (leftmost) IP address in XFF.

Envoy uses the trusted client address contents to determine whether a request originated
externally or internally. This influences whether the
:ref:`config_http_conn_man_headers_x-envoy-internal` header is set.
```

文档说明 Envoy 在 `use_remote_address=true` 时如何管理 XFF，以及 `xff_num_trusted_hops` 为 N 时从 XFF 右侧取第 N 个还是第 N+1 个地址作为可信客户端地址。该说明解释了为什么上游可能看到多条 XFF，以及不同跳数设置如何改变“原始客户端”。文档中的一般规则需要与 `conn_manager_utility.cc` 中 `getLastAddressFromXFF` 的实际偏移实现和 `allow_trusted_address_checks` 条件对照阅读。

### 26. 文档中的内部来源说明与现状差异

原文件 `docs/root/configuration/http/http_conn_man/headers.rst` L466-483：
```rst
.. _config_http_conn_man_headers_x-forwarded-for_internal_origin:

2. XFF is what Envoy uses to determine whether a request is internal origin or external origin.
   If ``use_remote_address`` is set to true, the request is internal if and only if the
   request contains no XFF and the immediate downstream node's connection to Envoy has
   an internal (RFC1918 or RFC4193) source address. If ``use_remote_address`` is false, the
   request is internal if and only if XFF contains a single RFC1918 or RFC4193 address.

   * **NOTE**: If an internal service proxies an external request to another internal service, and
     includes the original XFF header, Envoy will append to it on egress if
     :ref:`use_remote_address <envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.use_remote_address>` is set. This will cause
     the other side to think the request is external. Generally, this is what is intended if XFF is
     being forwarded. If it is not intended, do not forward XFF, and forward
     :ref:`config_http_conn_man_headers_x-envoy-internal` instead.
   * **NOTE**: If an internal service call is forwarded to another internal service (preserving XFF),
     Envoy will not consider it internal. This is a known "bug" due to the simplification of how
     XFF is parsed to determine if a request is internal. In this scenario, do not forward XFF and
     allow Envoy to generate a new one with a single internal origin IP.
```

文档此段仍以 RFC1918/RFC4193 等私有或链路本地地址叙述内部来源，并说明 `x-envoy-internal` 的用途。但固定版本源码的默认实现 `DefaultInternalAddressConfig::isInternalAddress` 恒为 `false`，且 proto 警告自 1.33.0 起不存在默认可信内部 IP；因此按文档假定私网来源会自动成为 internal 会与源码不一致，必须以显式 `internal_address_config` 配置为准。

### 27. 文档中的 `x-forwarded-proto` 与端口规则

原文件 `docs/root/configuration/http/http_conn_man/headers.rst` L504-538：
```rst
.. _config_http_conn_man_headers_x-forwarded-port:

x-forwarded-port
----------------

Usually, the ``x-forwarded-port`` header comes with the ``x-forwarded-proto`` header for service to
know the originating destination port of the connection, which is the listener port in Envoy's side.

Envoy will append the ``x-forwarded-port`` header if :ref:`append_x_forwarded_port
<envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.append_x_forwarded_port>`
is set to true and the header has not been set.

Downstream ``x-forwarded-port`` headers will only be trusted if ``xff_num_trusted_hops`` is non-zero.
If ``xff_num_trusted_hops`` is zero, downstream ``x-forwarded-port`` headers will be overwritten.

.. _config_http_conn_man_headers_x-forwarded-proto:

x-forwarded-proto
-----------------

It is a common case where a service wants to know what the originating protocol (HTTP or HTTPS) was
of the connection terminated by front/edge Envoy. ``x-forwarded-proto`` contains this information. It
will be set to either ``http`` or ``https``.

Downstream ``x-forwarded-proto`` headers will only be trusted if ``xff_num_trusted_hops`` is non-zero.
If ``xff_num_trusted_hops`` is zero, downstream ``x-forwarded-proto`` headers and ``:scheme`` headers
will be set to http or https based on if the downstream connection is TLS or not.

If the scheme is changed via the :ref:`scheme_header_transformation
<envoy_v3_api_field_extensions.filters.network.http_connection_manager.v3.HttpConnectionManager.scheme_header_transformation>`
configuration option, ``x-forwarded-proto`` will be updated as well.

The ``x-forwarded-proto`` header will be used by Envoy over ``:scheme`` where the underlying
encryption is wanted, for example clearing default ports based on ``x-forwarded-proto``. See
:ref:`why_is_envoy_using_xfp_or_scheme` for more details.
```

这段分别说明 `x-forwarded-port` 与 `x-forwarded-proto` 的产生条件：Envoy 可根据监听端口、TLS 与已有头决定覆盖或追加；启用 `use_remote_address` 时与透明模式的覆盖规则不同，`xff_num_trusted_hops` 和 `append_x_forwarded_port` 会影响是否保留客户端自带值。在审计端口与协议推导时，应结合源码中的条件分支，而不是只看头是否存在。

### 28. 文档示例中 `x-envoy-internal` 的表述差异

原文件 `docs/root/configuration/http/http_conn_man/headers.rst` L402-428：
```rst
Example 5: Envoy as an internal proxy, receiving a request from an internal client
    Settings:
      | use_remote_address = false
      | xff_num_trusted_hops = 0

    Request details:
      | Downstream IP address = 10.20.30.40 (address of the internal client)
      | XFF is not present

    Result:
      | Trusted client address = 10.20.30.40
      | X-Envoy-External-Address remains unset
      | X-Envoy-Internal is set to "false"

Example 6: The internal Envoy from Example 5, receiving a request proxied by another Envoy
    Settings:
      | use_remote_address = false
      | xff_num_trusted_hops = 0

    Request details:
      | Downstream IP address = 10.20.30.50 (address of the Envoy instance proxying to this one)
      | XFF = "10.20.30.40"

    Result:
      | Trusted client address = 10.20.30.40
      | X-Envoy-External-Address remains unset
      | X-Envoy-Internal is set to "true"
```

该示例描述非内部来源请求时 `x-envoy-internal` 被设为 `false`。但固定版本源码在非内部请求分支调用 `cleanInternalHeaders`，先由早期清洗删除 `x-envoy-internal`，之后只在内部请求时写入 `true`，不存在写入 `false` 的代码路径。因此请求到达过滤器与上游时该头应视为“不存在”而非值为 `false`；本专题以源码为准并保留文档差异说明。

## 静态观察与未执行声明

本篇全部节选、行号、默认值与分支说明均来自固定提交 `b2d89e0ae53916f28770771fbdd49c5c99c5c5a2` 的归档原文与官方文档静态阅读；所有调用顺序、拒绝结果与运行时交互均未在真实 Envoy 进程中复现。全部内容未安装、未编译、未启动、未执行 Envoy 或任何依赖，相关结论未执行、未实测；凡涉及运行态表现、插件扩展行为或与上游文档存在差异之处，均以归档源码文本为准并需在后续隔离环境中另行核验。
