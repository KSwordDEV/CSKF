# 用 jq 汇总小型 JSONL 访问日志的状态码

输入 access.jsonl 每行一个 JSON 对象，status 是数字、字符串或缺失值。仅处理可信、大小受控的小文件，-s 会把整个文件装入内存。

```bash
# Bash + jq 1.7；-s 收集成数组，-r 让 TSV 直接输出文本。
jq -sr '
  # 缺失/null 单列为 missing；200 与字符串 200 转为同一个字符串。
  map({status: (if .status == null then "missing" else (.status|tostring) end)})
  | group_by(.status)
  | map({status: .[0].status, count: length})
  # 分组后按计数降序展示；@tsv 负责转义字段中的制表符和换行。
  | sort_by(.count) | reverse
  | .[] | [.status, .count] | @tsv
' access.jsonl
```

非法 JSON 会让 jq 报错；本例保留错误以提示日志损坏。大文件应先按时间分片，或另用流式计数程序。

官方依据：[jq 1.7 — --slurp、group_by、sort_by、@tsv](https://jqlang.org/manual/v1.7/)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 jq 1.7 读取小型、大小受控的 access.jsonl，status 为标量或缺失。命令只读文件，但会将全部记录载入内存。

预期按计数降序输出状态码和条数，缺失值单列。本次未执行日志处理。

## 本地参考原文

- [jq第1.7版手册：全文](../../参考资料/引用原文/jq第1.7版手册/原文正文.md)
