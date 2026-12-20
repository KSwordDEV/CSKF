# 严格读取 bodyfile 3.X 的十一列记录

输入为 TSK 3.0+ 的一行 bodyfile 字符串。列顺序：MD5、name、inode、mode_as_string、UID、GID、size、atime、mtime、ctime、crtime；时间为 Unix 秒。本函数只处理已传入字符串，不访问镜像或本机路径。

```python
def parse_bodyfile3(line):
    # 只移除行结束符，保留文件名中合法的前后空格；注释要求 # 位于首字符。
    text = line.rstrip("\r\n")
    if not text or text.startswith("#"):
        return None
    fields = text.split("|")
    # 本解析器严格要求 11 列；TSK 2.X 有不同列数和顺序，应单独选择解析器。
    if len(fields) != 11:
        raise ValueError(f"bodyfile3 needs 11 fields, got {len(fields)}")
    # inode 可能带文件系统相关表示，保留为字符串，不强制转换成十进制。
    names = ("md5", "name", "inode", "mode", "uid", "gid", "size",
             "atime", "mtime", "ctime", "crtime")
    row = dict(zip(names, fields))
    # 这里选择整数秒的严格子集；空时间与小数秒会报错，交由外层隔离原行。
    for key in ("atime", "mtime", "ctime", "crtime"):
        row[key] = int(row[key])
    return row
```

人工正例：`0|/lab/a.txt|42|r/rrw-r--r--|1000|1000|3|10|20|30|0`，预期 name 为 `/lab/a.txt`、mtime 为 20。反例：缺少最后一列、混入额外 `|`、2.X 格式，均应抛出 ValueError。bodyfile 缺少可靠的字段转义标准；文件名含 `|` 时应隔离原行并回到原始采集信息，不用截取前十一列“修复”。本函数允许四个时间都为零，但后续时间线不会从该行生成事件。

## 出处与证据状态
- https://wiki.sleuthkit.org/Body-file — 3.X output fields；UNIX time；# comments；2.X output fields

解析函数及中文注释为本项目编写，尚未在本机执行验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

函数使用 Python 3，输入须是 bodyfile 3.X 的十一列记录；这里仅接受整数秒。函数只解析传入字符串，不读取文件。

预期有效十一列记录返回结构化字典；列数或时间不符时显式报错，外层需保留原行待查。

## 本地参考原文

- SleuthKit文件时间线格式：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/SleuthKit文件时间线格式/原文.html`；许可未核实，未公开分发。
