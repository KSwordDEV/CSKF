# mTLS 网关强制客户端证书配置（nginx 与 Envoy，R-DEEP-122）

语言/运行时：nginx.conf 与 Envoy YAML（`DownstreamTlsContext`） ｜ 平台与架构：Linux x86_64（仅隔离靶场/自有域名） ｜ 依赖与版本：nginx `release-1.27.5`（`ngx_http_ssl_module`）、Envoy `v1.34.0`（`envoy.extensions.transport_sockets.tls.v3`）、OpenSSL 3.x（`nginx -t`、`envoy --mode validate`） ｜ 前提与权限：自有测试 CA 与 `<DOMAIN>`/`<CLIENT_DOMAIN>` 证书；网关配置编辑与 reload 权限；不使用真实第三方部署 ｜ 动作：在网关 443 端口启用 `ssl_verify_client on` / `require_client_certificate`，把客户端证书 SAN 映射到可审计身份头并拒绝匿名请求 ｜ 占位符：`<DOMAIN>`、`<CLIENT_DOMAIN>`、`<TLS_CERT>`、`<TLS_KEY>`、`<CLIENT_CA>`、`<CLIENT_URI_SAN>`、`<UPSTREAM_HOST>`、`<UPSTREAM_PORT>`、`<NGINX_CONF>`、`<ENVOY_CONF>` ｜ 证据状态：文档核对

机制依据见 [机制与源码拆解.md](../机制与源码拆解.md)：nginx 枚举与约束见 [ngx_http_ssl_module.c](../上游原文/nginx-1.27.5/src/http/modules/ngx_http_ssl_module.c) 第 76–82、162–188、799–839 行；Envoy 强制开关见 [server_context_config_impl.cc](../上游原文/envoy-1.34.0/source/common/tls/server_context_config_impl.cc) 第 125–126 行，SAN 匹配入口见 [connection_info_impl_base.cc](../上游原文/envoy-1.34.0/source/common/tls/connection_info_impl_base.cc) 第 211–233 行。

### 1. 文件名 第 1/2 段：nginx 强制 mTLS 与身份头注入

`mtls.conf` 第一段是完整可校验的 nginx `server` 配置片段。只有 `ssl_client_verify == SUCCESS` 才允许进入受保护 `location`；身份头来自已校验证书的 `$ssl_client_s_dn` 与 `$ssl_client_serial`，并清除客户端自行伪造的同名头。

```nginx
# mtls.conf 第 1/2 段：nginx 强制双向认证与证书身份字段注入
# log_format 属于 http 上下文，须放在 server 块之外
log_format mtls '$remote_addr $ssl_client_verify "$ssl_client_s_dn" '
                '$ssl_client_serial $status $request';

server {
    listen 443 ssl;
    server_name <DOMAIN>;

    # 服务端证书与私钥：仅用于自有域名 <DOMAIN> 的隔离靶场
    ssl_certificate     <TLS_CERT>;
    ssl_certificate_key <TLS_KEY>;

    # 客户端信任锚：ssl_client_certificate 会把 CA 名称列表随 CertificateRequest 发出
    # 对应 ngx_http_ssl_module.c 第 176–181、811–817 行
    ssl_client_certificate <CLIENT_CA>;
    ssl_verify_client on;
    ssl_verify_depth 2;

    # 仅 TLS 1.2/1.3；不使用可选验证或 optional_no_ca
    ssl_protocols TLSv1.2 TLSv1.3;

    # 先清空客户端带来的身份头，防止伪造
    proxy_set_header X-Client-Verify "";
    proxy_set_header X-Client-DN "";
    proxy_set_header X-Client-Serial "";

    # 证书校验失败时 nginx 在握手或本阶段直接拒绝，不进入业务 location
    location / {
        # $ssl_client_verify 取值为 SUCCESS / FAILED / NONE / SUCCESS:optional
        if ($ssl_client_verify != SUCCESS) {
            return 403;
        }

        # 仅在 SUCCESS 后转发已验证字段；$ssl_client_s_dn 为 RFC 2253 主题串
        proxy_set_header X-Client-Verify $ssl_client_verify;
        proxy_set_header X-Client-DN     $ssl_client_s_dn;
        proxy_set_header X-Client-Serial $ssl_client_serial;
        proxy_set_header Host            $host;
        proxy_set_header X-Real-IP       $remote_addr;

        proxy_pass https://<UPSTREAM_HOST>:<UPSTREAM_PORT>;
        proxy_ssl_verify on;
        proxy_ssl_trusted_certificate <CLIENT_CA>;
        proxy_ssl_server_name on;
    }

    # 访问日志记录验证结果与主题；不记录私钥、Cookie 或 Authorization
    access_log /var/log/nginx/<DOMAIN>-mtls.log mtls;
}
```
条件：仅在授权隔离靶场或自有域名使用；`ssl_verify_client on` 要求客户端提供由 `<CLIENT_CA>` 签发且未过期的证书；`if` 内只用 `return`，符合 nginx 官方对 `location` 内 `if` 的限制。
检测/噪声：nginx 错误日志记录 `client certificate ... verify error`；访问日志 `$ssl_client_verify` 与 `$ssl_client_s_dn` 可关联拒绝事件；匿名探测产生握手失败/403，需与业务 403 区分。

### 2. 文件名 第 2/2 段：Envoy 强制 mTLS 与 URI SAN 匹配

`envoy-mtls.yaml` 为 Envoy listener 片段。`require_client_certificate: true` 与 `validation_context.trusted_ca` 共同强制客户端证书链校验；`match_typed_subject_alt_names` 以 URI SAN 精确匹配 `<CLIENT_URI_SAN>`，对应 [connection_info_impl_base.cc](../上游原文/envoy-1.34.0/source/common/tls/connection_info_impl_base.cc) 第 211–233 行的 `peerCertificateSanMatches` 能力。

```yaml
# envoy-mtls.yaml 第 2/2 段：Envoy 强制 mTLS 与 SAN 身份约束
static_resources:
  listeners:
    - name: mtls_listener
      address:
        socket_address:
          address: 127.0.0.1
          port_value: 8443
      filter_chains:
        - filters:
            - name: envoy.filters.network.http_connection_manager
              typed_config:
                "@type": type.googleapis.com/envoy.extensions.filters.network.http_connection_manager.v3.HttpConnectionManager
                stat_prefix: mtls_ingress
                route_config:
                  name: local_route
                  virtual_hosts:
                    - name: mtls_vhost
                      domains: ["<DOMAIN>"]
                      routes:
                        - match: { prefix: "/" }
                          route:
                            cluster: mtls_upstream
                http_filters:
                  - name: envoy.filters.http.router
                    typed_config:
                      "@type": type.googleapis.com/envoy.extensions.filters.http.router.v3.Router
          transport_socket:
            name: envoy.transport_sockets.tls
            typed_config:
              "@type": type.googleapis.com/envoy.extensions.transport_sockets.tls.v3.DownstreamTlsContext
              # 对应 server_context_config_impl.cc 第 125–126 行，默认 false
              require_client_certificate: true
              common_tls_context:
                tls_certificates:
                  - certificate_chain: { filename: "<TLS_CERT>" }
                    private_key: { filename: "<TLS_KEY>" }
                validation_context:
                  # 本地信任锚：仅签发测试客户端证书的 CA
                  trusted_ca: { filename: "<CLIENT_CA>" }
                  # 按 URI SAN 精确约束可接入的客户端身份（如 spiffe://<DOMAIN>/<CLIENT_DOMAIN>）
                  match_typed_subject_alt_names:
                    - san_type: URI
                      matcher:
                        exact: "<CLIENT_URI_SAN>"
  clusters:
    - name: mtls_upstream
      connect_timeout: 5s
      type: STATIC
      load_assignment:
        cluster_name: mtls_upstream
        endpoints:
          - lb_endpoints:
              - endpoint:
                  address:
                    socket_address:
                      address: <UPSTREAM_HOST>
                      port_value: <UPSTREAM_PORT>
```
条件：`match_typed_subject_alt_names` 为下发过滤器链前的客户端证书校验条件，证书必须含匹配的 URI SAN；`<CLIENT_URI_SAN>` 使用回环/测试命名空间，不含真实主体标识。
检测/噪声：Envoy `ssl.handshake` 与 `ssl.fail_verify_*` 统计、访问日志中 `X-Forwarded-Client-Cert` 的 URI SAN 字段；若匿名连接被拒，统计 `ssl.fail_verify_no_cert`，与链校验失败 `ssl.fail_verify_error` 分开看。

校验：`nginx -t -c <NGINX_CONF>`；`envoy --mode validate -c <ENVOY_CONF>`

## 预期输出与失败分支

- nginx 配置校验输出 `syntax is ok` 与 `test is successful`；缺少 `<CLIENT_CA>` 时输出 `no ssl_client_certificate or ssl_trusted_certificate for ssl_verify_client`（[ngx_http_ssl_module.c](../上游原文/nginx-1.27.5/src/http/modules/ngx_http_ssl_module.c) 第 805–808 行）。
- 客户端无证书时 nginx `$ssl_client_verify=NONE`、Envoy 统计 `ssl.fail_verify_no_cert`；证书链不受信任时 nginx `FAILED`、Envoy `ssl.fail_verify_error`。
- Envoy 若证书缺少 URI SAN 或 SAN 不匹配，`match_typed_subject_alt_names` 拒绝握手；先核对证书 SAN 与 `<CLIENT_URI_SAN>` 是否完全一致，再检查信任锚。

## 对应检测观测

| 信号 | 字段/位置 | 误报边界 |
| --- | --- | --- |
| 匿名访问受保护路径 | nginx `$ssl_client_verify=NONE`；Envoy `ssl.fail_verify_no_cert` | 健康检查探针可能无客户端证书，应单独白名单 |
| 证书链验证失败 | nginx `$ssl_client_verify=FAILED` 与错误日志；Envoy `ssl.fail_verify_error` | CA 轮换窗口内新旧锚并存会产生短暂失败 |
| 身份映射不一致 | nginx `$ssl_client_s_dn`/`$ssl_client_serial`；Envoy `uriSanPeerCertificate` 与 RBAC 决策日志 | 仅按 CN 匹配存在同名歧义；优先 SAN 精确匹配 |

ATT&CK ID：写卡时核对。本卡为基础配置基线，具体凭证滥用场景再回填编号。

## 清理与回滚

- 恢复 nginx/Envoy 配置备份并 reload；撤销不再使用的测试客户端证书，更新 `<CLIENT_CA>` 吊销列表。
- 清理访问日志中的实验主题串，不提交私钥、证书或日志入库。

## 来源与许可

- 来源与固定版本：RFC 8446；[rustls/rustls](https://github.com/rustls/rustls) `v/0.23.49`（`b2228364e2f5165f81be82d9d1e8f871a22cf190`）；[nginx/nginx](https://github.com/nginx/nginx) `release-1.27.5`（`6ac8b69f06bc10d5503f636da888fa70095b151c`）；[envoyproxy/envoy](https://github.com/envoyproxy/envoy) `v1.34.0`（`d7809ba2b07fd869d49bfb122b27f6a7977b4d94`）。
- 取得时间：2026-12-24；SHA-256 见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)，说明见 [上游原文/README.md](../上游原文/README.md)。
- 许可：RFC 按 IETF Trust BCP 78；rustls 为 Apache-2.0 OR ISC OR MIT，nginx 为 BSD-2-Clause，Envoy 为 Apache-2.0；非 MIT 上游独立归档，不并入自写 MIT 内容。
- 适用条件：未启动 nginx/Envoy，未运行 `nginx -t` 或 `envoy --mode validate`，未签发客户端证书或发起握手。证据状态：**文档核对**。本卡为项目补写，许可 MIT。
