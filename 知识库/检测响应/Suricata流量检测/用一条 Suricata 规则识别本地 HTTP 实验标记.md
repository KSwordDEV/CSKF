# 用一条 Suricata 规则识别本地 HTTP 实验标记

此规则用于 Suricata 7.0.11，输入为已有本地 Sandbox pcap。要求 HTTP 解析正常、TCP 流已建立，且 $HOME_NET 包含实验服务器地址。这里保存规则文本，尚未读取 pcap 或启动引擎。

```suricata
# HOME_NET 是被观测的实验服务；to_server 只看请求方向。
# http.method 与 http.uri 是各自的 sticky buffer；切换后 content 作用于新缓冲区。
# bsize 无比较符时要求缓冲区字节数相等；GET 为 3 字节，实验 URI 为 13 字节。
# 内容长度与缓冲区长度相同，实现完整值匹配，避免子串路径产生额外命中。
# 1000001 为本地示例 SID，合入现有规则集前检查本地唯一性。
alert http any any -> $HOME_NET any (msg:"KB local HTTP marker"; flow:established,to_server; http.method; content:"GET"; bsize:3; http.uri; content:"/kb-lab-check"; bsize:13; sid:1000001; rev:1;)
```

http.uri 匹配规范化 URI；带查询串的 /kb-lab-check?x=1 不满足完整值匹配。HTTPS 密文中的 URI 无法由此规则读取。该动作是 alert，若以后加载会产生告警，不丢弃流量。

官方依据：[Suricata 7.0.11 HTTP Keywords](https://docs.suricata.io/en/suricata-7.0.11/rules/http-keywords.html)、[Payload Keywords — bsize](https://docs.suricata.io/en/suricata-7.0.11/rules/payload-keywords.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

输入须是本地实验 pcap 中已建立连接的明文 HTTP 请求，HOME_NET 配置正确、HTTP 协议解析可用，SID 在本地唯一。规则仅作为本地 Sandbox 材料保存。

加载规则并重放符合条件的实验流量时，预期 GET /kb-lab-check 产生 SID 1000001 告警。本次未加载、执行或验证规则。

## 本地参考原文

- Suricata7011HTTP规则关键字：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Suricata7011HTTP规则关键字/原文.html`；许可未核实，未公开分发。
- Suricata载荷规则关键字：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Suricata载荷规则关键字/原文.html`；许可未核实，未公开分发。
