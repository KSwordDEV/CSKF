# 按 EVE event_type 筛选告警并保留规则定位字段

```bash
# 输入是未加 syslog/CEE 前缀的 EVE JSONL，不能直接用于含前缀的文本。
# 先以 event_type 确认事件类型，再读取该类型的 alert 子对象。
# signature_id/rev/gid 用于定位产生事件的规则版本；severity 为规则优先级。
# 不输出 payload、packet 或 HTTP URL，减少此次导出的敏感信息。
jq -c 'select(.event_type == "alert") |
  {timestamp, event_type,
   signature_id: .alert.signature_id, rev: .alert.rev, gid: .alert.gid,
   severity: .alert.severity, action: .alert.action}' eve.json
```

EVE 还可能包含 flow、http、dns、stats 等类型，不能对整份文件假定 `.alert` 总存在。severity 数字与组织分级需单独映射；action=allowed/dropped 需结合 IDS/IPS 模式、规则行为与实际数据路径解释，单条告警不能证明业务受损。日志能包含什么取决于传感器采集点、规则集与已启用的 EVE 类型；无 alert 不能证明无异常。

出处：[Suricata 8.0.2 EVE JSON Format](https://docs.suricata.io/en/suricata-8.0.2/output/eve/eve-json-format.html)，Common Section / Event type: Alert；[EVE Output](https://docs.suricata.io/en/suricata-8.0.2/output/eve/eve-json-output.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 jq，字段依据 Suricata 8.0.2 EVE JSONL。输入为已有 eve.json，每行须是一个纯 JSON 对象。命令只读日志，不启动传感器或加载规则。

预期仅输出告警事件及规则版本、动作等必要字段。本次未执行；这些字段也不能证明真实利用或阻断成功。

## 本地参考原文

- Suricata802EVE日志格式：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Suricata802EVE日志格式/原文.html`；许可未核实，未公开分发。
- Suricata的EVE输出配置：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Suricata的EVE输出配置/原文.html`；许可未核实，未公开分发。
