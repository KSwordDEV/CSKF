# 把一条 bodyfile 记录展开成带来源的 UTC 时间线

输入 `row` 是[十一列 bodyfile 解析函数](严格读取%20bodyfile%203.X%20的十一列记录.md) `parse_bodyfile3` 返回的字典，另传原始文件标识和从 1 开始的行号。输出为四类时间中的非零项，使用 UTC；只在内存中转换，不改动证据文件。

```python
from datetime import datetime, timezone

def timeline_events(row, source_key, line_number):
    if row is None:
        return []
    events = []
    # 保留 m/a/c/b 语义；ctime 是元数据变化，crtime 才是格式中的创建时间。
    for field in ("mtime", "atime", "ctime", "crtime"):
        seconds = row[field]
        # 本地约定：0 为未知/未提供；保留 row 原值供将来重新解释。
        if seconds == 0:
            continue
        utc = datetime.fromtimestamp(seconds, timezone.utc).isoformat()
        # 同一秒的多个时间属性保留多条，避免去重时丢掉事件类型。
        events.append({"time": utc, "epoch": seconds, "kind": field,
                       "path": row["name"], "inode": row["inode"],
                       "source": source_key, "line": line_number})
    return sorted(events, key=lambda event: (event["epoch"], event["kind"]))
```

对 mtime=20、atime=10、ctime=30、crtime=0 的人工记录，预期按 10、20、30 返回三条，省去未知 crtime。mtime=ctime=20 时仍保留两条不同 kind。时间超出平台可表示范围会抛异常，外层应记录 source/line 和原始值并隔离，不静默改成当前时间。零值也可能是真实纪元时刻，省略零值的策略要随证据约定记录。文件时间可被修改；多个来源在同一窗口内接近只能支持事件关联，不能单独建立因果。

## 出处与证据状态
- https://wiki.sleuthkit.org/Body-file — 3.X 的 atime/mtime/ctime/crtime；至少一个非零时间的 mactime 要求

转换函数及中文注释为本项目编写，尚未在本机执行验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

函数使用 Python 3，输入为 parse_bodyfile3 的结果、source_key 和从 1 开始的 line_number。转换只在内存中进行，且只排序一条记录的事件；合并多行后需另按 epoch 排序。

预期每个有效非零时间生成带 kind 和来源定位的事件；相同秒、不同类型的事件仍独立保留。

## 本地参考原文

- SleuthKit文件时间线格式：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/SleuthKit文件时间线格式/原文.html`；许可未核实，未公开分发。
