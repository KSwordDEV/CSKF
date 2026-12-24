# 初始访问代码卡

本目录收录初始访问与邮件投递相关的可运行代码和配置卡，用于授权测试、隔离靶场或生产防护配置核对。涉及邮件发送、SMTP 会话和域名认证的脚本必须限制在测试端点，不得配合未授权目标或真实收件人使用。

| 编号 | 代码卡 | 主题 |
| --- | --- | --- |
| R-IA-17 | [SMTP-smuggling与SaaS发信.md](SMTP-smuggling与SaaS发信.md) | SMTP DATA 边界探针、Postfix/Exim 防护配置与 SaaS 发信域对齐 |

## 判读要点

- SMTP DATA 边界探针仅在授权隔离端点使用；宽松服务端返回第二事务 `250` 与严格服务端等待超时只能说明解析差异，不能单独证明目标 MTA 存在漏洞。
- MTA 防护配置要按版本核对：Postfix 的 `smtpd_forbid_bare_newline` 参数在各补丁版本支持不同值，Exim 4.97.1 之前需评估 CHUNKING/PIPELINING 与 `smtp_enforce_sync`；修改前备份，修改后校验并观察日志。
- SaaS 代发场景要同时验证 SPF include/退信域、DKIM 签名域与 `From` 对齐、DMARC 策略是否从 `p=none` 逐步收紧；只看到 `Received-SPF` 的 `pass` 不代表 DMARC 对齐通过。

## 相关导航

- [初始访问与多阶段利用](../README.md)
- [初始访问命令卡](../命令卡/初始访问命令卡/README.md)
- [投递格式与恶意附件检测映射](../投递格式与恶意附件/检测映射.md)
- [Sigma 规则](../../../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)
- [数据契约](../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [SMTP-smuggling与SaaS发信.md](SMTP-smuggling与SaaS发信.md)

<!-- kb-navigation:end -->
