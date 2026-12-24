# 云身份与 OAuth 滥用

本专题围绕云身份与 OAuth 的授权、令牌和实例元数据机制做静态拆解：Microsoft Entra ID 的委派权限/应用权限、用户同意与管理员同意、同意钓鱼（consent phishing）及条件访问对设备码流程的跟踪；OAuth 2.0 设备授权流程（RFC 8628）与 OAuth 安全最佳实践（RFC 9700）；MSAL Python 与 ROADtools/roadlib 的设备码客户端实现；AWS IAM 角色、信任策略、`iam:PassRole` 与 CloudTrail 记录边界；AWS IMDS/实例角色凭据链与 Azure 托管标识/IMDS。内容只做机理与防御分析，不执行上游脚本、不登录云平台、不发起设备码授权或令牌交换。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：OAuth 参与者与令牌模型；Entra 权限、同意、设备码、安全默认与条件访问；MSAL/ROADtools 设备码实现差异；AWS 角色、信任策略、PassRole 与日志盲区；AWS/Azure IMDS 与凭据链；概念性攻击链、失败现象、版本差异与出处 |
| [拆解注释/01-RFC8628设备授权流程逐节对照.md](拆解注释/01-RFC8628设备授权流程逐节对照.md) | RFC 8628 逐节行号对照：设备授权请求/响应、`verification_uri`、轮询、`slow_down`、`access_denied`、`expired_token`、安全考虑 |
| [拆解注释/02-Microsoft-MSAL设备码流程函数注释.md](拆解注释/02-Microsoft-MSAL设备码流程函数注释.md) | MSAL Python `oauth2cli/oauth2.py` 的 `OBTAIN_TOKEN_BY_DEVICE_CODE`、轮询循环、错误分支与 `application.py` 的设备码调用链，按源码行号注释 |
| [拆解注释/03-ROADtools-Entra设备码实现对照.md](拆解注释/03-ROADtools-Entra设备码实现对照.md) | ROADtools `roadlib/roadtools/roadlib/auth.py` 中 Entra v1/v2 设备码函数逐段对照：请求字段、轮询间隔、终止条件与错误处理差异 |
| [拆解注释/04-AWS角色信任与PassRole要点.md](拆解注释/04-AWS角色信任与PassRole要点.md) | AWS IAM 文档快照的行号对照：角色信任策略、跨账号/身份提供方信任、`iam:PassRole`、EC2 实例配置文件、CloudTrail 与根用户边界 |
| [检测映射.md](检测映射.md) | 观测层（Entra 登录/审计、Windows Sysmon/ETW/AMSI、Linux auditd/eBPF、CloudTrail、网络日志）、Sigma/YARA/Suricata 草案方向、覆盖条件与盲区、隔离验证设计；区分来源报告/预期推理/本机实测 |
| [上游原文/README.md](上游原文/README.md) | 归档来源、仓库/URL、固定提交、许可、选取与排除范围、校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 43 个上游文件的 SHA-256，可在 `上游原文/` 下执行 `sha256sum -c` 核对 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 节，建立 OAuth 参与者/令牌模型，以及 Entra 委派权限、应用权限、同意记录、设备码端点和条件访问跟踪的关系；
2. 读第 4 节与 [01](拆解注释/01-RFC8628设备授权流程逐节对照.md)、[02](拆解注释/02-Microsoft-MSAL设备码流程函数注释.md)、[03](拆解注释/03-ROADtools-Entra设备码实现对照.md)，对比协议要求、MSAL 客户端状态机与 ROADtools 的 Entra 特定实现，留意轮询间隔、`slow_down` 与错误处理差异；
3. 读第 5～6 节与 [04](拆解注释/04-AWS角色信任与PassRole要点.md)，把角色信任策略、`iam:PassRole` 与 AWS IMDS/实例角色、Azure 托管标识的凭据链连起来；
4. 读第 7 节与 [检测映射.md](检测映射.md)，按“来源报告/预期推理/本机实测”标签判断每条观测结论的证据级别，并把检测规则草案视为待隔离验证设计；
5. 需要核对原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；许可、未复制来源与差异记录见 [来源说明](../../../参考资料/来源说明/红队与对抗/云身份与OAuth滥用.md)。

## 证据状态

- 全部内容为公开文档、公开源码的静态阅读与文本分析；未登录 Microsoft Entra/AWS 管理控制台，未调用 Graph、STS、IMDS 或 Entra token 端点，未发起设备码流程、同意授权、令牌交换、AssumeRole 或任何攻击/测试命令。
- 未安装、导入或运行 MSAL Python、ROADtools/roadlib、botocore，也未执行任何 Sigma/YARA/Suricata 规则；没有编译、没有本机实测。
- 检测映射中的系统事件字段、默认值和覆盖条件来自公开文档与源码推理；规则片段是草案（Sigma `status: experimental`/占位 `sid:0` 等），上线前需在目标租户、主机代理和日志管道中验证。
- AWS IAM 文档取自 `awsdocs/iam-user-guide` 归档前提交 `e2b8637a825b9f292bb04af61277d067dfcc5676`；仓库 README 明示内容已归档且可能过时，不能替代当前 AWS 文档。Entra 文档与 MSAL/ROADtools/botocore 为 2026-12-20 快照；云服务控制台字段与默认行为可能晚于快照变化。
- 版本差异见主文第 7.3 节：botocore 快照为 1.45.5，roadlib 为 1.7.0，MSAL Python 快照包含 1.40.0 发布相关改动；这些版本号仅标识归档源码，不是云服务版本承诺。

## 来源与许可摘要

- 已归档并保留许可文件：MicrosoftDocs/entra-docs（随附 `LICENSE` 与 `LICENSE-CODE` 正文均为 MIT；README 法律声明写文档 CC BY 4.0、代码 MIT，差异照实记录）、AzureAD/microsoft-authentication-library-for-python（MIT）、dirkjanm/ROADtools（MIT）、boto/botocore（Apache-2.0）、awsdocs/iam-user-guide（修改版 MIT，仓库已归档）、mitre-attack/attack-stix-data（MITRE ATT&CK 使用条款，仅 6 个技术对象的派生抽取件）。
- 标准原文：RFC 8628 与 RFC 9700 来自 RFC Editor，保留原文版权声明；适用 IETF Trust/BCP 78，代码组件分别为 Simplified BSD/Revised BSD。
- 全部归档文件与 RFC 的取得日期为 2026-12-20；固定提交、逐项选取范围和 SHA-256 见 [上游原文/README.md](上游原文/README.md)。

## 相邻目录

- 上级与同域目录：[容器与云原生](../)（上级目录）；[持久化与后门](../持久化与后门/README.md)
- 身份与远程访问：[凭据获取与身份攻击](../../../身份权限/凭据获取与身份攻击/README.md)、[控制通道与远程任务](../../../网络流量/控制通道与远程任务/README.md)
- 检测与终端机制：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)、[终端检测机制官方文档](../../../检测响应/终端检测机制官方文档/README.md)
- 检测响应：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)
- 参考：[来源说明](../../../参考资料/来源说明/红队与对抗/云身份与OAuth滥用.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
