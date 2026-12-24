# Web 检查卡

本目录收录 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)「六、Web 与 API 防守检查」的防守检查命令卡（`B-WEB-*`）。每张卡给出适用系统与版本、权限与前提、完整可复制命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、来源与许可、证据状态；占位符统一用 `<>`，不含真实主机、账户与凭据。机制解释链接 [Web安全](../Web安全/README.md) 与 [安全开发/应用安全工程](../安全开发/应用安全工程/README.md) 下对应章节，命令与红队 `R-WEB-*` 命令卡互为对照。

## 卡片列表

| 编号 | 检查卡 | 一句话用途 |
| --- | --- | --- |
| B-WEB-01 | [响应头.md](响应头.md) | 检查 HSTS/CSP/X-Content-Type-Options/Referrer-Policy/Permissions-Policy 与 HTTP 重定向 |
| B-WEB-02 | [Cookie与会话.md](Cookie与会话.md) | 检查 Secure/HttpOnly/SameSite/Path/Domain、会话与持久 Cookie 及登录轮换 |
| B-WEB-03 | [TLS部署.md](TLS部署.md) | 检查 TLS 协议版本、套件、证书链、SAN、过期时间与 HTTPS 重定向 |
| B-WEB-04 | [信息暴露.md](信息暴露.md) | 检查堆栈、调试页、默认错误页、服务器版本头与目录列表 |
| B-WEB-05 | [登录防护.md](登录防护.md) | 检查失败锁定、限速、验证码、MFA、默认账户与口令策略 |
| B-WEB-06 | [授权自测.md](授权自测.md) | 用多角色、多租户测试账号核对水平与垂直越权 |
| B-WEB-07 | [文件上传配置.md](文件上传配置.md) | 检查上传目录执行权限、类型校验、路径处理与对象存储暴露 |
| B-WEB-08 | [静态资源暴露.md](静态资源暴露.md) | 检查敏感文件、备份、`.git`、配置文件暴露与服务器路径规范 |
| B-WEB-09 | [CORS配置.md](CORS配置.md) | 检查允许源列表、凭据、预检缓存与网关覆盖 |
| B-WEB-10 | [CSP分析.md](CSP分析.md) | 解析 CSP 指令覆盖、unsafe-inline/eval、nonce/hash 与报告端点 |
| B-WEB-11 | [输入输出边界.md](输入输出边界.md) | 检查模板转义、参数化查询、输出上下文与 WAF/过滤规则对照 |
| B-WEB-12 | [API认证.md](API认证.md) | 检查 JWT 算法与过期、刷新令牌、Token 存储与 API 密钥作用域 |
| B-WEB-13 | [API暴露.md](API暴露.md) | 检查 Swagger/OpenAPI/GraphQL introspection、版本与调试接口暴露 |
| B-WEB-14 | [GraphQL配置.md](GraphQL配置.md) | 检查 introspection、查询深度/复杂度、别名与批量限制及授权覆盖 |
| B-WEB-15 | [代理网关配置.md](代理网关配置.md) | 检查 Host/转发头信任、XFF 解析、超时、请求体限制与路径规范化 |
| B-WEB-16 | [缓存CDN.md](缓存CDN.md) | 检查缓存键、私有响应缓存头、Vary、缓存欺骗与边缘规则 |
| B-WEB-17 | [中间件基线.md](中间件基线.md) | 检查 Nginx/Apache/IIS/Tomcat 版本、默认内容、管理入口与危险方法 |
| B-WEB-18 | [日志审计.md](日志审计.md) | 检查访问/错误/认证/WAF 日志字段、留存与时间同步 |
| B-WEB-19 | [WAF覆盖.md](WAF覆盖.md) | 检查规则集版本、观察/阻断模式、误报与关键攻击类型覆盖 |
| B-WEB-20 | [前端组件.md](前端组件.md) | 检查 JS 库版本、Source Map 暴露、第三方脚本与 SRI 完整性 |
| B-WEB-21 | [自动化扫描.md](自动化扫描.md) | 配置 ZAP baseline、认证上下文、排除路径与报告输出 |
| B-WEB-22 | [Web攻击规则.md](Web攻击规则.md) | 提供 SQLi/XSS/命令注入/路径穿越的 Sigma、Suricata、KQL 与 CRS/WAF 规则方向及判据 |
