# OpenTelemetry采集安全

实收官方安全文档4页：3篇工程指导，另1篇安全总览。原始HTML、阅读稿、图片状态表和来源摘要位于本主题 `本地阅读/站点文章/`，14个代码块按原文顺序保留；4页正文明确img均为0，没有新增原图或已知img缺失。

## 按问题查阅

| 问题 | 本地文章标题 | 操作与判断前提 |
| --- | --- | --- |
| 日志采集器要防什么 | Security | 区分敏感数据泄露、数据被篡改与服务不可用，避免只查“日志是否收到” |
| 如何限制监听和配置权限 | Collector configuration best practices | 核对接收端与导出端的认证、绑定接口、实际启用组件及观察器需要的RBAC权限 |
| 如何部署和监测采集器 | Collector hosting best practices | 按日志所在位置授予最少卷权限；限制服务端组件入口，观测采集器自身CPU、内存、吞吐和资源耗尽 |
| 哪些数据不应该采集或导出 | Handling sensitive data | 先确定字段用途和保留期限，再考虑在源头删除、筛选整条记录或在采集器中处理字段；已有采集库也需纳入检查 |

总览中的SDK安全小节也随原页保留，不另计为新增章节。原文中属性处理器、过滤器、转换器及redaction处理器的适用范围不同；使用前核对所部署发行包是否包含该组件、配置语法与所处理信号是否匹配。定义组件不等于已在实际pipeline启用。

### 网络暴露须看实际配置

配置指导指出Collector从v0.110.0起默认主机为`localhost`，并给出v0.167.0镜像示例。这些是本次快照中的原文条件，不代表本机运行版本。容器内的`localhost`、Pod IP、宿主机端口和其他容器的可达地址不可混用。

原文Compose示例保留了`ports: ['4567:4317']`；它没有像同页Docker命令那样显式把宿主机发布地址限制为`127.0.0.1`。不要仅凭后文以`127.0.0.1:4567`为访问示例，就判断端口只在宿主机回环监听。应结合Docker实际配置、主机网络与访问控制核实；本库没有启动这些配置。上游原例不改，本段是本库补注。

### 阅读稿范围

独立离线检查4份原始HTML的唯一`div.td-content`，与阅读稿的规范化连续文字一致；14个原pre块与阅读稿代码内容和顺序一致。只去除Unicode兼容形式及空白差异后比较正文，不据此声称排版逐字节相同。页面反馈、最后修改时间及修改提交链接随快照保留，不计工程章节。站内其他章节和GitHub组件外链没有在本批展开，阅读稿中的站点根路径链接仍需联网或后续另行配齐。

归档检查核实8项原文/转换摘要一致，文章载荷16项实际被Git忽略。全文原件与带站点模板的HTML暂不公开；页脚明确有“Docs CC BY 4.0”及对应链接，本批已保留许可线索，页面模板、商标和外链材料的适用范围不扩大推定。

## 来源与快照

发布者：OpenTelemetry Authors。取得时间：2026-12-20 UTC。四页无统一发布版号，以原始响应摘要及页尾修改提交分别定位；没有部署Collector，也没有执行配置、Docker命令或数据处理实例。

| 文章 | 原始地址 | 页尾修改提交 |
| --- | --- | --- |
| Security | https://opentelemetry.io/docs/security/ | `d558317f9346023d49bf7fd1fecafef36601730c` |
| Collector configuration best practices | https://opentelemetry.io/docs/security/config-best-practices/ | `6a7f17450ce3edc2e4363013551ee93ba7934a5d` |
| Collector hosting best practices | https://opentelemetry.io/docs/security/hosting-best-practices/ | `d96ef10c0bf452f6e01b9d9b596355693638e0d9` |
| Handling sensitive data | https://opentelemetry.io/docs/security/handling-sensitive-data/ | `e6c1210967a2a21ea3cbe022eb791a3f948ce6d4` |

本文为本库原创导读，采用MIT；第三方原文及其许可分别保存。
