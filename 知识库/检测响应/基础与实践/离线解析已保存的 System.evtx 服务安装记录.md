# 离线解析已保存的 System.evtx 服务安装记录

输入是用户已保存的 `/case/evidence/System.evtx` 副本，必须先确认只读保全和采集来源。使用 Velociraptor VQL `parse_evtx`；不要换成持续监听的 `watch_evtx`，也不要改成读取本机 Windows 日志目录。

```vql
-- filename 是显式文件列表；accessor=file 访问案件目录中的文件副本。
-- workers=1 便于控制资源；仍需给大型或损坏证据单独设置外层资源上限。
SELECT System.TimeCreated.SystemTime AS Timestamp,
       System.Computer AS Computer,
       System.Channel AS Channel,
       System.EventRecordID AS RecordID,
       System.EventID.Value AS EventID,
       EventData.ServiceName AS ServiceName,
       EventData.ImagePath AS ImagePath,
       EventData AS RawEventData
FROM parse_evtx(filename=['/case/evidence/System.evtx'], accessor='file', workers=1)
-- VQL 解析结果的 EventID 是嵌套对象；使用 .Value 取数值。
WHERE System.EventID.Value = 7045
```

观察到 7045 表示日志记录服务安装；事件中 `ImagePath` 的出现不能证明该二进制已运行。保留 Channel、Computer、源证据路径及 RecordID 以回查原记录；同名日志重建或清空后记录号可能重新开始，RecordID 不是全局唯一 ID。缺少消息数据库时仍可检查结构化字段，渲染的自然语言 Message 可为空。损坏日志、截断、日志轮转或采集不全会造成缺失；空结果不能排除活动。

## 出处与证据状态
- https://docs.velociraptor.app/vql_reference/parsers/parse_evtx/ — filename/accessor/workers；System.EventID.Value；EventData 字段结构

查询及中文注释为本项目编写，尚未在本机执行 Velociraptor 验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Velociraptor 0.77.x VQL，需要 FILESYSTEM_READ 权限。输入为已保存的 System.evtx 副本，查询只解析指定副本，不连接端点或实时订阅。

预期输出已保存日志中 7045 的时间、主机、记录号和服务字段；这些记录不证明服务已成功启动。

## 本地参考原文

- Velociraptor解析Windows事件日志：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Velociraptor解析Windows事件日志/原文.html`；许可未核实，未公开分发。
