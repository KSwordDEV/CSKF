# OWASP 安全速查手册：应用安全工程选读

本组选入 95 篇英文完整速查手册，正文、代码块和图件保持上游字节。中文目录用于按问题选择全文，不替代教程。另有 19 个已选主题已存在库内，直接复用，不计新增。

先从设计与代码审查开始，再按授权、浏览器、输入、框架和部署展开。原文中的命令与代码均未在本机执行；涉及工具、框架和浏览器版本时以所选提交的条件为准，不把上游描述当作本机实测。

- [来源、逐篇校验与许可](来源与许可.md)
- [图件及其正文位置](图件说明.md)
- [SHA-256 清单](SHA256SUMS)

原文保留 `cheatsheets/` 与 `assets/` 布局，未改写正文链接。已选文档之间和相对图件链接可直接打开；指向未选、排除或既有资料的上游相对链接不另外造正文副本，可回本目录或下方复用链接查找。外部网站、外链参考文献、未选附件不随此组镜像。

## 设计与审查

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E8%AE%BE%E8%AE%A1%E4%B8%8E%E5%AE%A1%E6%9F%A5/README.md)

- [滥用场景](cheatsheets/Abuse_Case_Cheat_Sheet.md)
- [攻击面分析](cheatsheets/Attack_Surface_Analysis_Cheat_Sheet.md)
- [业务逻辑安全](cheatsheets/Business_Logic_Security_Cheat_Sheet.md)
- [遗留应用管理](cheatsheets/Legacy_Application_Management_Cheat_Sheet.md)
- [安全应用开发](cheatsheets/Secure_Application_Development_Cheat_Sheet.md)
- [安全代码审查](cheatsheets/Secure_Code_Review_Cheat_Sheet.md)
- [安全产品设计](cheatsheets/Secure_Product_Design_Cheat_Sheet.md)
- [安全术语](cheatsheets/Security_Terminology_Cheat_Sheet.md)
- [威胁建模](cheatsheets/Threat_Modeling_Cheat_Sheet.md)
- [用户隐私保护](cheatsheets/User_Privacy_Protection_Cheat_Sheet.md)
- [漏洞披露](cheatsheets/Vulnerability_Disclosure_Cheat_Sheet.md)

## 授权与租户

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E6%8E%88%E6%9D%83%E4%B8%8E%E7%A7%9F%E6%88%B7/README.md)

- [授权](cheatsheets/Authorization_Cheat_Sheet.md)
- [授权决策与输出处理](cheatsheets/Authorization_Decisions_And_Output_Handling_Cheat_Sheet.md)
- [授权模式](cheatsheets/Authorization_Patterns_Cheat_Sheet.md)
- [授权策略与数据分发](cheatsheets/Authorization_Policy_And_Data_Distribution_Cheat_Sheet.md)
- [授权回归测试](cheatsheets/Authorization_Regression_Testing_Cheat_Sheet.md)
- [授权测试自动化](cheatsheets/Authorization_Testing_Automation_Cheat_Sheet.md)
- [交易授权](cheatsheets/Transaction_Authorization_Cheat_Sheet.md)

## 浏览器与会话

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E6%B5%8F%E8%A7%88%E5%99%A8%E4%B8%8E%E4%BC%9A%E8%AF%9D/README.md)

- [浏览器扩展安全](cheatsheets/Browser_Extension_Vulnerabilities_Cheat_Sheet.md)
- [跨源资源共享](cheatsheets/CORS_Security_Cheat_Sheet.md)
- [内容安全策略](cheatsheets/Content_Security_Policy_Cheat_Sheet.md)
- [Cookie窃取缓解](cheatsheets/Cookie_Theft_Mitigation_Cheat_Sheet.md)
- [DOM覆盖防护](cheatsheets/DOM_Clobbering_Prevention_Cheat_Sheet.md)
- [HTML5安全](cheatsheets/HTML5_Security_Cheat_Sheet.md)
- [HTTP响应头](cheatsheets/HTTP_Headers_Cheat_Sheet.md)
- [HTTP严格传输安全](cheatsheets/HTTP_Strict_Transport_Security_Cheat_Sheet.md)
- [微前端安全](cheatsheets/Micro_Frontend_Security_Cheat_Sheet.md)
- [会话管理](cheatsheets/Session_Management_Cheat_Sheet.md)
- [第三方JavaScript管理](cheatsheets/Third_Party_Javascript_Management_Cheat_Sheet.md)
- [Web前端安全](cheatsheets/Web_Frontend_Security_Cheat_Sheet.md)
- [跨站信息泄漏防护](cheatsheets/XS_Leaks_Cheat_Sheet.md)

## 输入与服务端

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E8%BE%93%E5%85%A5%E4%B8%8E%E6%9C%8D%E5%8A%A1%E7%AB%AF/README.md)

- [Bean验证](cheatsheets/Bean_Validation_Cheat_Sheet.md)
- [数据库安全](cheatsheets/Database_Security_Cheat_Sheet.md)
- [拒绝服务防护](cheatsheets/Denial_of_Service_Cheat_Sheet.md)
- [反序列化](cheatsheets/Deserialization_Cheat_Sheet.md)
- [电子邮件验证](cheatsheets/Email_Validation_and_Verification_Cheat_Sheet.md)
- [HTTP请求走私防护](cheatsheets/HTTP_Request_Smuggling_Prevention_Cheat_Sheet.md)
- [注入防护](cheatsheets/Injection_Prevention_Cheat_Sheet.md)
- [LDAP注入防护](cheatsheets/LDAP_Injection_Prevention_Cheat_Sheet.md)
- [NoSQL安全](cheatsheets/NoSQL_Security_Cheat_Sheet.md)
- [路径遍历防护](cheatsheets/Path_Traversal_Prevention_Cheat_Sheet.md)
- [服务端文档与媒体渲染](cheatsheets/Server_Side_Document_and_Media_Rendering_Cheat_Sheet.md)
- [服务端模板注入防护](cheatsheets/Server_Side_Template_Injection_Prevention_Cheat_Sheet.md)
- [子域接管防护](cheatsheets/Subdomain_Takeover_Prevention_Cheat_Sheet.md)
- [重定向与转发验证](cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.md)
- [XML安全](cheatsheets/XML_Security_Cheat_Sheet.md)
- [XPath注入防护](cheatsheets/XPath_Injection_Prevention_Cheat_Sheet.md)

## 框架与语言

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E6%A1%86%E6%9E%B6%E4%B8%8E%E8%AF%AD%E8%A8%80/README.md)

- [C工具链加固](cheatsheets/C-Based_Toolchain_Hardening_Cheat_Sheet.md)
- [Django REST Framework安全](cheatsheets/Django_REST_Framework_Cheat_Sheet.md)
- [Django安全](cheatsheets/Django_Security_Cheat_Sheet.md)
- [.NET安全](cheatsheets/DotNet_Security_Cheat_Sheet.md)
- [FastAPI安全](cheatsheets/FastAPI_Security_Cheat_Sheet.md)
- [Java身份与授权服务](cheatsheets/JAAS_Cheat_Sheet.md)
- [JavaScript与TypeScript安全](cheatsheets/JavaScript_and_TypeScript_Security_Cheat_Sheet.md)
- [Java安全](cheatsheets/Java_Security_Cheat_Sheet.md)
- [Laravel安全](cheatsheets/Laravel_Cheat_Sheet.md)
- [Next.js安全](cheatsheets/Nextjs_Security_Cheat_Sheet.md)
- [Node.js安全](cheatsheets/Nodejs_Security_Cheat_Sheet.md)
- [PHP配置](cheatsheets/PHP_Configuration_Cheat_Sheet.md)
- [React安全](cheatsheets/React_Security_Cheat_Sheet.md)
- [Ruby on Rails安全](cheatsheets/Ruby_on_Rails_Cheat_Sheet.md)
- [Symfony安全](cheatsheets/Symfony_Cheat_Sheet.md)

## API与分布式

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/API%E4%B8%8E%E5%88%86%E5%B8%83%E5%BC%8F/README.md)

- [GraphQL安全](cheatsheets/GraphQL_Cheat_Sheet.md)
- [微服务安全](cheatsheets/Microservices_Security_Cheat_Sheet.md)
- [微服务安全架构文档](cheatsheets/Microservices_based_Security_Arch_Doc_Cheat_Sheet.md)
- [第三方支付网关集成](cheatsheets/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.md)
- [WebSocket安全](cheatsheets/WebSocket_Security_Cheat_Sheet.md)
- [Web服务安全](cheatsheets/Web_Service_Security_Cheat_Sheet.md)
- [Webhook安全](cheatsheets/Webhook_Security_Cheat_Sheet.md)
- [gRPC安全](cheatsheets/gRPC_Security_Cheat_Sheet.md)

## 供应链与容器

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E4%BE%9B%E5%BA%94%E9%93%BE%E4%B8%8E%E5%AE%B9%E5%99%A8/README.md)

- [CI/CD安全](cheatsheets/CI_CD_Security_Cheat_Sheet.md)
- [依赖图与SBOM](cheatsheets/Dependency_Graph_SBOM_Cheat_Sheet.md)
- [Docker安全](cheatsheets/Docker_Security_Cheat_Sheet.md)
- [GitHub Actions安全](cheatsheets/GitHub_Actions_Security_Cheat_Sheet.md)
- [基础设施即代码安全](cheatsheets/Infrastructure_as_Code_Security_Cheat_Sheet.md)
- [Kubernetes安全](cheatsheets/Kubernetes_Security_Cheat_Sheet.md)
- [npm安全](cheatsheets/NPM_Security_Cheat_Sheet.md)
- [网络分段](cheatsheets/Network_Segmentation_Cheat_Sheet.md)
- [Node.js容器安全](cheatsheets/NodeJS_Docker_Cheat_Sheet.md)
- [安全云架构](cheatsheets/Secure_Cloud_Architecture_Cheat_Sheet.md)
- [无服务器函数安全](cheatsheets/Serverless_FaaS_Security_Cheat_Sheet.md)
- [软件供应链安全](cheatsheets/Software_Supply_Chain_Security_Cheat_Sheet.md)
- [漏洞依赖管理](cheatsheets/Vulnerable_Dependency_Management_Cheat_Sheet.md)
- [零信任架构](cheatsheets/Zero_Trust_Architecture_Cheat_Sheet.md)

## AI应用安全

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/AI%E5%BA%94%E7%94%A8%E5%AE%89%E5%85%A8/README.md)

- [AI广告系统安全](cheatsheets/AI-Powered_Advertising_Systems_Security_Cheat_Sheet.md)
- [AI代理安全](cheatsheets/AI_Agent_Security_Cheat_Sheet.md)
- [AI代理支付反洗钱与制裁合规](cheatsheets/AML_Sanctions_AI_Agent_Payments_Cheat_Sheet.md)
- [MCP安全](cheatsheets/MCP_Security_Cheat_Sheet.md)
- [安全AI模型运维](cheatsheets/Secure_AI_Model_Ops_Cheat_Sheet.md)
- [AI辅助安全编码](cheatsheets/Secure_Coding_with_AI_Cheat_Sheet.md)
- [第三方代理执行证据核验](cheatsheets/Verifying_Third_Party_Agent_Execution_Evidence_Cheat_Sheet.md)

## 设备与反滥用

[本专题章节入口](%E4%B8%AD%E6%96%87%E5%AF%BC%E8%AF%BB/%E8%AE%BE%E5%A4%87%E4%B8%8E%E5%8F%8D%E6%BB%A5%E7%94%A8/README.md)

- [汽车安全](cheatsheets/Automotive_Security_Cheat_Sheet.md)
- [机器人管理与反自动化](cheatsheets/Bot_Management_and_Anti-Automation_Cheat_Sheet.md)
- [无人机安全](cheatsheets/Drone_Security_Cheat_Sheet.md)
- [移动应用安全](cheatsheets/Mobile_Application_Security_Cheat_Sheet.md)

## 已有正文复用

下列旧材料可能为网页转换稿或附出处的旧原文，不声称是本批固定提交的原始字节。本批没有复制或修改它们，公共目录迁移后的链接由主会话统一复核。

- [大模型提示注入防护](../../../%E5%8F%82%E8%80%83%E8%B5%84%E6%96%99/%E5%BC%95%E7%94%A8%E5%8E%9F%E6%96%87/OWASP%E5%A4%A7%E6%A8%A1%E5%9E%8B%E6%8F%90%E7%A4%BA%E6%B3%A8%E5%85%A5%E9%98%B2%E6%8A%A4/%E5%8F%AF%E8%AF%BB%E5%8E%9F%E6%96%87.md)（`LLM_Prompt_Injection_Prevention_Cheat_Sheet.md`）
- [RAG安全](../../../%E5%8F%82%E8%80%83%E8%B5%84%E6%96%99/%E5%BC%95%E7%94%A8%E5%8E%9F%E6%96%87/OWASP%E6%A3%80%E7%B4%A2%E5%A2%9E%E5%BC%BA%E7%94%9F%E6%88%90%E5%AE%89%E5%85%A8/%E5%8E%9F%E6%96%87%E6%AD%A3%E6%96%87.md)（`RAG_Security_Cheat_Sheet.md`）
- [多租户安全](../../../%E5%8F%82%E8%80%83%E8%B5%84%E6%96%99/%E5%BC%95%E7%94%A8%E5%8E%9F%E6%96%87/OWASP%E5%A4%9A%E7%A7%9F%E6%88%B7%E5%AE%89%E5%85%A8/%E5%8F%AF%E8%AF%BB%E5%8E%9F%E6%96%87.md)（`Multi_Tenant_Security_Cheat_Sheet.md`）
- [跨站请求伪造防护](../../../%E5%8F%82%E8%80%83%E8%B5%84%E6%96%99/%E5%BC%95%E7%94%A8%E5%8E%9F%E6%96%87/OWASP%E8%B7%A8%E7%AB%99%E8%AF%B7%E6%B1%82%E4%BC%AA%E9%80%A0%E9%98%B2%E6%8A%A4/%E5%8F%AF%E8%AF%BB%E5%8E%9F%E6%96%87.md)（`Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md`）
- [安全日志](../../../%E5%8F%82%E8%80%83%E8%B5%84%E6%96%99/%E5%BC%95%E7%94%A8%E5%8E%9F%E6%96%87/OWASP%E5%AE%89%E5%85%A8%E6%97%A5%E5%BF%97/%E5%8E%9F%E6%96%87%E6%AD%A3%E6%96%87.md)（`Logging_Cheat_Sheet.md`）
- [SQL注入防护](../../../Web%E5%AE%89%E5%85%A8/SQL%E6%B3%A8%E5%85%A5%E4%B8%8E%E5%8F%82%E6%95%B0%E7%BB%91%E5%AE%9A/SQL%E6%B3%A8%E5%85%A5%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`SQL_Injection_Prevention_Cheat_Sheet.md`）
- [查询参数化](../../../Web%E5%AE%89%E5%85%A8/SQL%E6%B3%A8%E5%85%A5%E4%B8%8E%E5%8F%82%E6%95%B0%E7%BB%91%E5%AE%9A/%E6%9F%A5%E8%AF%A2%E5%8F%82%E6%95%B0%E5%8C%96%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Query_Parameterization_Cheat_Sheet.md`）
- [输入验证](../../../Web%E5%AE%89%E5%85%A8/HTTP%E5%8D%8F%E8%AE%AE/%E8%BE%93%E5%85%A5%E9%AA%8C%E8%AF%81%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Input_Validation_Cheat_Sheet.md`）
- [命令注入防护](../../../Web%E5%AE%89%E5%85%A8/%E5%91%BD%E4%BB%A4%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/%E5%91%BD%E4%BB%A4%E6%B3%A8%E5%85%A5%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`OS_Command_Injection_Defense_Cheat_Sheet.md`）
- [文件上传](../../../Web%E5%AE%89%E5%85%A8/%E6%96%87%E4%BB%B6%E4%B8%8A%E4%BC%A0/%E6%96%87%E4%BB%B6%E4%B8%8A%E4%BC%A0%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`File_Upload_Cheat_Sheet.md`）
- [错误处理](../../../Web%E5%AE%89%E5%85%A8/HTTP%E5%8D%8F%E8%AE%AE/%E9%94%99%E8%AF%AF%E5%A4%84%E7%90%86%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Error_Handling_Cheat_Sheet.md`）
- [XML外部实体防护](../../../Web%E5%AE%89%E5%85%A8/XML%E4%B8%8EXXE%E9%98%B2%E6%8A%A4/XML%E5%A4%96%E9%83%A8%E5%AE%9E%E4%BD%93%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`XML_External_Entity_Prevention_Cheat_Sheet.md`）
- [服务端请求伪造防护](../../../Web%E5%AE%89%E5%85%A8/SSRF%E4%B8%8E%E5%87%BA%E5%8F%A3%E6%8E%A7%E5%88%B6/SSRF%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md`）
- [原型污染防护](../../../Web%E5%AE%89%E5%85%A8/%E5%8E%9F%E5%9E%8B%E6%B1%A1%E6%9F%93/%E5%8E%9F%E5%9E%8B%E6%B1%A1%E6%9F%93%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Prototype_Pollution_Prevention_Cheat_Sheet.md`）
- [对象权限防护](../../../Web%E5%AE%89%E5%85%A8/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90/%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet.md`）
- [批量赋值防护](../../../Web%E5%AE%89%E5%85%A8/REST%E6%8E%A5%E5%8F%A3/%E6%89%B9%E9%87%8F%E8%B5%8B%E5%80%BC%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Mass_Assignment_Cheat_Sheet.md`）
- [点击劫持防护](../../../Web%E5%AE%89%E5%85%A8/HTTP%E5%8D%8F%E8%AE%AE/%E7%82%B9%E5%87%BB%E5%8A%AB%E6%8C%81%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Clickjacking_Defense_Cheat_Sheet.md`）
- [跨站脚本与输出编码](../../../Web%E5%AE%89%E5%85%A8/XSS%E4%B8%8E%E8%BE%93%E5%87%BA%E7%BC%96%E7%A0%81/XSS%E8%BE%93%E5%87%BA%E7%BC%96%E7%A0%81%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`Cross_Site_Scripting_Prevention_Cheat_Sheet.md`）
- [DOM型XSS防护](../../../Web%E5%AE%89%E5%85%A8/XSS%E4%B8%8E%E8%BE%93%E5%87%BA%E7%BC%96%E7%A0%81/DOM%E5%9E%8BXSS%E9%98%B2%E6%8A%A4%E9%80%9F%E6%9F%A5/%E5%8E%9F%E6%96%87.md)（`DOM_based_XSS_Prevention_Cheat_Sheet.md`）

## 取得范围

先核对库内旧来源并列出路径，再按明确允许清单逐个下载。GitHub API 匿名额度不足，目录元数据改用同一固定提交的 GitHub 目录页；没有下载整仓、ZIP 或 Git 历史。

密码分析、击败密码保护、签名伪造及相关算法研究不在范围。路径阶段不选 Cryptographic、JWT、SAML、Password、TLS 算法专题及身份认证混合文档，不收载荷隐藏、EDR 规避和 XSS 过滤规避专题。已选正文经过两轮整篇排除筛查，发现越界混合内容时不保留片段。

REST Assessment、REST Security 与 Web Cache Security 三篇在正文筛查时整篇排除。Access Control 与 Injection Prevention in Java 两篇只有迁移提示，未计入完整教程。Logging Vocabulary 含署名 IBM 报告的插图，未单独确认该第三方图的再分发条件，本组不收该篇及该图；日志主题复用已有正文。

## 来源

- 作者／发布者：OWASP Cheat Sheet Series Team and contributors。
- 上游：https://github.com/OWASP/CheatSheetSeries/tree/53fd57a77a0a61e33fdffcb99268f639ee6aaa91/cheatsheets
- 固定提交：`53fd57a77a0a61e33fdffcb99268f639ee6aaa91`；取得：`2026-12-20T10:49:01+00:00`。
- 许可：[CC-BY-SA-4.0 原件](许可与署名/LICENSE.md)；[上游 README 与署名](许可与署名/README.md)；[上游初版贡献者署名原件](许可与署名/CONTRIBUTOR-V1.md)。原始正文和图件保持原样，本目录中文导读为本库新增，未代替上游署名。
- 适用条件：按每篇所列平台、版本、依赖和信任边界使用；引用外部作品不视为一并获得外部作品许可。

<!-- kb-navigation:start -->

- [assets/](assets/)
- [cheatsheets/](cheatsheets/)
- [许可与署名/](许可与署名/README.md)
- [图件说明.md](图件说明.md)
- [来源与许可.md](来源与许可.md)

<!-- kb-navigation:end -->
