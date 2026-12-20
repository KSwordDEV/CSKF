# 把指定文件的四类时间转成带 UTC 标记的输出

输入为分析目录中的指定文件；osquery file 表提供 `mtime`、`atime`、`ctime`、`btime`。以下使用 SQLite 日期函数做显示，保留原始值供核对；未来只在获准实验文件上运行。

```sql
SELECT path, atime, mtime, ctime, btime,
       -- unixepoch 按秒解释数值；未添加 localtime，输出按 UTC 解释。
       datetime(atime, 'unixepoch') || 'Z' AS atime_utc,
       datetime(mtime, 'unixepoch') || 'Z' AS mtime_utc,
       datetime(ctime, 'unixepoch') || 'Z' AS status_change_utc,
       -- 某些平台无法提供 birth time；此演示把 0/NULL 视为未知，保留原始列。
       -- 负数 epoch 秒表示 1970 年前的时刻，仍交给日期函数转换。
       CASE WHEN btime IS NOT NULL AND btime <> 0 THEN datetime(btime, 'unixepoch') || 'Z'
            ELSE NULL END AS birth_utc
FROM file
WHERE path = '/case/evidence/lab.dat';
```

`ctime` 为状态变化时间，不能当作 POSIX 文件创建时间；`btime` 是否可用取决于平台与文件系统。负数 epoch 秒保留转换，例如 btime=-1 对应 1969-12-31 23:59:59 UTC。仅将 btime 的 0/NULL 视为未知；该约定会把真实 Unix 纪元时刻也显示为未知，需要处理该时刻的数据时调整约定。UTC 显示只统一表示方式，无法修正原主机时钟偏差。复制、解包、恢复和读取产生的元数据变化都需在证据链中说明；此查询本身不证明某个进程曾执行文件。

## 出处与证据状态
- https://github.com/osquery/osquery/blob/master/specs/utility/file.table — atime、mtime、ctime、btime 字段定义
- https://www.sqlite.org/lang_datefunc.html — unixepoch modifier；datetime；UTC 内部时间表示

示例及中文注释为本项目编写，尚未在本机执行 osquery 验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

查询使用 osquery 和 SQLite 的 datetime/CASE，输入为明确授权的单文件路径，时间数值按 epoch 秒解释。它只读取文件元数据，原件最好通过只读挂载隔离。

预期同时返回原始时间和 UTC 显示；btime 不可用时显示 NULL，ctime 保留状态变化时间的含义。

## 本地参考原文

- [osquery文件表定义：全文](../../参考资料/引用原文/osquery文件表定义/原文.txt)
- [SQLite日期时间函数：全文](../../参考资料/引用原文/SQLite日期时间函数/原文正文.md)
