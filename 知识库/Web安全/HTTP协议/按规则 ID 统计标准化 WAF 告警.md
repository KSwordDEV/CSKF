# 按规则 ID 统计标准化 WAF 告警

在 Bash 中使用 `jq` 和 coreutils 汇总标准化 JSONL 告警。具体 WAF 的原始日志要先映射成示例中的字段；这里不负责从请求内容识别 SQL 注入。

```bash
# 输入要求：waf.jsonl 每行是一条完整 JSON，category 为字符串，rule_id 为规则标识。
# jq 只选已经由 WAF 标为 sqli 的记录；此步骤负责汇总，不自行识别 SQL 语法。
# -r 输出原始字段文本，避免规则 ID 外带 JSON 引号。
jq -r 'select(.category == "sqli") | .rule_id' waf.jsonl |
  # sort 将相同 ID 排到一起，uniq -c 才能把非相邻的同类记录一起计数。
  sort | uniq -c
```

输出为规则命中数和对应 ID。统计受日志采样及重复记录影响；攻击影响需要结合请求和应用结果判断。此命令只读输入文件。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

本记录未执行外部日志命令，输出格式为预期结果。
