# 反向代理钓鱼与 AiTM

本专题拆解 Evilginx 3.0 类反向代理钓鱼框架（phishlet 配置、请求/响应代理链、会话状态、Cookie 与令牌复制、双因素绕过链）并映射到防御侧可观测点。内容为静态阅读公开源码与检测规则，未编译、未运行 Evilginx，未搭建代理或发起任何钓鱼流量。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：AiTM 与 T1557/T1539 的关系、`main.go` 装配、phishlet 模型与校验、会话容器、`OnRequest`/`OnResponse` 全程、双因素绕过链时序、机制边界、检测要点 |
| [拆解注释/01-phishlet-加载与令牌定义注释.md](拆解注释/01-phishlet-加载与令牌定义注释.md) | `phishlets/example.yaml` 逐行注释；`core/phishlet.go` 中 `Phishlet` 结构、proxy_hosts、sub_filters、auth_tokens、credentials、`LoadFromFile`、`getAuthToken`、`GetScriptInject` 的行号对照 |
| [拆解注释/02-http_proxy-请求链注释.md](拆解注释/02-http_proxy-请求链注释.md) | `main.go` 启动与 `core/http_proxy.go` 中 `OnRequest`：身份判定、`/s/` 端点、会话建立、lure、redirector、头改写、POST 凭据提取、auth_urls |
| [拆解注释/03-http_proxy-响应链与会话注释.md](拆解注释/03-http_proxy-响应链与会话注释.md) | `OnResponse`：会话 Cookie、安全头剥离、Cookie 复制、body/http 令牌、完成判定、正文改写、注入脚本、重定向；全部辅助函数；`core/session.go` 逐段注释 |
| [检测映射.md](检测映射.md) | 分层观测点、源码事实到信号的对照、来源报告（Sentinel 规则）、Sigma/Suricata/YARA 方向、覆盖条件与盲区、隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 三个上游来源的固定提交、许可、选取与排除范围、ATT&CK 摘录方法、校验 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 17 个上游文件的 SHA-256，可用 `sha256sum -c` 核对 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～4 节，建立“代理终止 TLS → 按 phishlet 转发 → 用正则和令牌表识别登录现场”的总体模型；
2. 读第 5～6 节并对照 [02](拆解注释/02-http_proxy-请求链注释.md)、[03](拆解注释/03-http_proxy-响应链与会话注释.md) 注释，沿 `OnRequest`/`OnResponse` 逐段核对源码；需要看配置结构时查 [01](拆解注释/01-phishlet-加载与令牌定义注释.md)；
3. 读第 7 节理解口令、Cookie、body/http 令牌的抓取顺序与“完成”判定，以及不同 MFA 类型在机制上的差异；
4. 读 [检测映射.md](检测映射.md)，按观测面（终端/网络出口/身份/邮件）选择信号；规则为方向草稿，落地前需验证。

## 证据状态

- 全部内容为静态源码阅读、文档分析与 SHA-256 校验；未编译或运行 Evilginx，未执行任何 Sentinel 查询或检测规则。
- 源码行号以归档提交为准（evilginx2 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`）；其他版本行号可能不同。
- [检测映射.md](检测映射.md) 中“来源报告”与“预期/方向”已分开标注，本机无实测。

## 来源与许可

- 归档并复制选定文件：kgretzky/evilginx2（BSD-3 风格许可）、mitre-attack/attack-stix-data（MITRE ATT&CK 使用许可）、Azure/Azure-Sentinel（MIT License）。上游 `LICENSE` 均随文件保留。
- 取得日期 2026-12-20，提交号见 [上游原文/README.md](上游原文/README.md)。
- 原文未改动；原创文章采用 MIT。

## 相邻目录

- 上级：[初始访问与多阶段利用](../README.md)
- 参考交付格式：[直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)
- 来源说明：[反向代理钓鱼与AiTM](../../../../参考资料/来源说明/红队与对抗/反向代理钓鱼与AiTM.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
