# 解析已保存的 JSONL 并明确自定义字段边界

输入 `/case/evidence/services.jsonl` 每行一个 JSON 对象，字段恰为 Timestamp、Computer、Channel、RecordID、EventID、ServiceName、ImagePath。该文件是自定义投影，EventID 必须是数值；它与 `parse_evtx` 的 `System.EventID.Value` 结构不同。

```vql
-- parse_jsonl 逐行解析对象，不接受把整个 JSON 数组直接当成逐行事件。
SELECT Timestamp, Computer, Channel, RecordID, ServiceName, ImagePath
FROM parse_jsonl(filename='/case/evidence/services.jsonl', accessor='file')
-- 在扁平投影上按数值筛选；原始 EVTX JSON 须先改为嵌套字段路径。
WHERE EventID = 7045
```

最小人工输入（一个对象占一行，Windows 路径在 JSON 内写双反斜杠）：

```json
{"Timestamp":"2026-12-20T00:00:00Z","Computer":"LAB-A","Channel":"System","RecordID":7,"EventID":7045,"ServiceName":"LabSvc","ImagePath":"C:\\Lab\\worker.exe"}
```

预期显示一条服务记录。把 EventID 改成 7040 的反样本不应返回。每行损坏、BOM、缺失字段或把 EventID 保存为字符串，都应先核对解析器日志和输入类型；不同 VQL 版本可能做类型转换，不能把转换行为当成格式保证。此投影不保留全部事件结构；需要重新解析字段时回到已保存 EVTX，记录投影脚本版本。

## 出处与证据状态
- https://docs.velociraptor.app/vql_reference/parsers/parse_jsonl/ — filename 参数；line oriented JSON 插件

查询、人工输入及中文注释为本项目编写，尚未在本机执行 Velociraptor 验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Velociraptor 0.77.x VQL，输入须符合本文列出的自定义 JSONL 结构；这是自定义投影格式。查询只读指定 JSONL，不查询活动终端。

预期数值 EventID=7045 的人工投影返回一行；原始嵌套事件需使用对应字段路径。

## 本地参考原文

- [Velociraptor 逐行 JSON 解析的来源与本机阅读位置](../../参考资料/引用原文/Velociraptor逐行JSON解析/阅读入口.md)：上游文字稿和原始响应仅本机保留，公开入口不含全文。
