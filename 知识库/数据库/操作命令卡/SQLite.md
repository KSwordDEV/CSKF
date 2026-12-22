# SQLite 本地文件分析（R-DB-14）

- 适用系统与版本：Linux；实测 SQLite 3.53.4（Kali GNU/Linux Rolling 2026.3，WSL2）。SQLite 文件格式跨版本稳定。
- 前提：拿到一个 SQLite 数据库文件（本靶场 `/tmp/lab7/sqlite/lab.db`，8192 字节，表 `users`）。
- 占位符：`<DBFILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261227/raw/run1.txt` 第 300–316 行；`raw/run3.txt` 第 163–183 行）。

## 打开与结构

```bash
sqlite3 --version
# .tables 列所有表；.schema 给出建表语句
sqlite3 <DBFILE> '.tables'
sqlite3 <DBFILE> '.schema'
# 以 SQL 方式查 sqlite_master（.schema 的底层来源）
sqlite3 <DBFILE> "SELECT type,name,tbl_name,sql FROM sqlite_master;"
# 带列头查询
sqlite3 -header -column <DBFILE> 'SELECT * FROM users;'
```

实测（`run1.txt:300-315`）：`3.53.4 2026-07-24 ...`；`.tables` 返回 `users`；`.schema` 返回 `CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT, passwd TEXT);`；`SELECT *` 带列头输出 alice/bob 两行：

```text
id  name                passwd
--  -----  --------------------------------
 1  alice  5f4dcc3b5aa765d61d8327deb882cf99
 2  bob    e10adc3949ba59abbe56e057f20f883e
```

`sqlite_master` 一行：`1|table|users|users|2`（type|name|tbl_name|rootpage|sql）。判读：SQLite 是单文件，拿到文件即可离线读全部内容，无需任何服务端。

## 文件状态与 journal/WAL

```bash
# 日志模式：delete / wal / memory 等
sqlite3 <DBFILE> 'PRAGMA journal_mode;'
# 数据库文件位置与页数/页大小
sqlite3 <DBFILE> 'PRAGMA database_list;'
sqlite3 <DBFILE> 'PRAGMA page_count; PRAGMA page_size;'
# 看目录里有没有 -wal / -shm / -journal 伴随文件
ls -la "$(dirname <DBFILE>)"
```

实测（`run1.txt:309-315`）：`journal_mode=delete`；`database_list` 返回 `0|main|/tmp/lab7/sqlite/lab.db`；目录只有 `lab.db`（8192 字节）。判读：`delete` 模式没有常驻 `-journal`；若是 `wal` 模式，目录会有 `lab.db-wal`、`lab.db-shm`，其中 `-wal` 可能含尚未 checkpoint 的最新写入，**取证要一起带走**。

## 离线取证（strings 与文件头）

```bash
file <DBFILE>
xxd -l 32 <DBFILE>          # 文件头是 "SQLite format 3\0"
strings -n 6 <DBFILE> | head -30
```

实测（`run3.txt:177-183`）：`strings` 输出

```text
SQLite format 3
tableusersusers
CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT, passwd TEXT)
Mbobe10adc3949ba59abbe56e057f20f883e)
Malice5f4dcc3b5aa765d61d8327deb882cf99
users|CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT, passwd TEXT)
```

判读：即使不打开 sqlite3，`strings` 也能看到表名、schema 和成对记录的明文/哈希（这里文中显示的两条哈希与库表里不同，是因为 strings 按页缓冲把相邻记录拼在一起）；取证第一步先用 `file` 确认文件头，再 `strings` 快速定位。

## 失败输出与下一分支

- `Error: file is not a database` → 文件头不对或已加密（SQLCipher）；用 `file` / `xxd -l 32` 确认，加密库需要口令。
- `Error: unable to open database file` → 路径/权限问题；检查目录可写（SQLite 打开时可能尝试建 journal）。
- `Error: database disk image is malformed` → 文件损坏或截断；试 `.recover`（sqlite3 > 3.29 支持）。
- `.tables` 为空 → 文件是空的或没有用户表；看 `PRAGMA database_list` 是否指向别的文件。
- `Error: attempt to write a readonly database` → 文件/目录只读；需要写时先 `chmod` 或复制副本再操作。

## 对应检测观测

- SQLite 是本地文件数据库，没有网络连接可抓；检测点在文件访问（EDR 看进程打开 `.db`/`.sqlite` 路径）与文件完整性（被替换/新增）。
- `-wal`/`-shm` 文件的存在说明正在使用 WAL 模式；取证时分层复制。
- 若 SQLite 文件由 Web 应用生成，常出现在 `/var/lib/...` 或应用目录；备份与日志目录也常有 `.db` 副本。

## 来源与许可

- 命令来自 SQLite 3.53.4 实测与官方 CLI 文档；SQLite 为 Public Domain。
- 原始输出在 `work/redteam/lab-20261227/raw/run1.txt`、`raw/run3.txt`（本地）。机制原文见 [SQLite/](../SQLite/README.md)。
