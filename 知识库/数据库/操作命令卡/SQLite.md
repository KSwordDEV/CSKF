# SQLite 本地文件分析（R-DB-14）

- 服务：SQLite（本地文件数据库） ｜ 端口：— ｜ 动作：离线打开、结构读取、journal/WAL 检查、strings 与文件头取证 ｜ 工具：`sqlite3`、`file`、`xxd`、`strings`、`ls` ｜ 适用系统与版本：SQLite 3.53.x（3.29+ 支持 `.recover`；文件格式跨版本稳定） ｜ 前提：已获得一个 SQLite 数据库文件 ｜ 占位符：`<DBFILE>` ｜ 证据状态：靶场实测

## 打开与结构

`sqlite3 --version`
条件：开始前确认本地 sqlite3 版本（`.recover` 需 3.29+）。
作用：打印版本与编译选项后退出。
`sqlite3 <DBFILE> '.tables'`
条件：拿到文件后先列出所有表。
作用：`.tables` 元命令列出库内表名。
`sqlite3 <DBFILE> '.schema'`
条件：需要建表语句时使用。
作用：`.schema` 输出全部 `CREATE` 语句（表、索引、触发器）。
`sqlite3 <DBFILE> "SELECT type,name,tbl_name,sql FROM sqlite_master;"`
条件：想用 SQL 方式查元数据（`.schema` 的底层来源）时使用。
作用：`sqlite_master` 每个对象一行，输出类型、名称、所属表与建表 SQL。
`sqlite3 -header -column <DBFILE> 'SELECT * FROM users;'`
条件：需要带列头、对齐输出查看数据时使用。
作用：`-header` 打印列名，`-column` 按列对齐，`SELECT *` 读取整表。

判读：SQLite 是单文件数据库，拿到文件即可离线读全部内容，无需服务端与口令。若表含 `passwd` 类列，常见为 32 位十六进制 MD5，可作为弱口令判断线索。

## 文件状态与 journal/WAL

`sqlite3 <DBFILE> 'PRAGMA journal_mode;'`
条件：需要确认日志模式（`delete`/`wal`/`memory` 等）时使用。
作用：返回当前 journal 模式。
`sqlite3 <DBFILE> 'PRAGMA database_list;'`
条件：需要确认实际打开的文件路径时使用。
作用：返回 `seq|name|file`，`main` 对应主数据库文件路径。
`sqlite3 <DBFILE> 'PRAGMA page_count; PRAGMA page_size;'`
条件：需要判断数据库页数与页大小（如是否为空库）时使用。
作用：两条 `PRAGMA` 顺序执行，分别返回页数与每页字节数。
`ls -la "$(dirname <DBFILE>)"`
条件：检查数据库同目录是否伴随 `-wal`/`-shm`/`-journal` 文件。
作用：`dirname` 取所在目录，`ls -la` 列出隐藏文件与大小。

判读：`delete` 模式没有常驻 `-journal`；`wal` 模式会在同目录产生 `<DBFILE>-wal` 与 `<DBFILE>-shm`，其中 `-wal` 可能含尚未 checkpoint 的最新写入，**取证要一起带走**。

## 离线取证（strings 与文件头）

`file <DBFILE>`
条件：不打开数据库，先确认文件真实类型时使用。
作用：按魔数识别文件类型，SQLite 3 显示 `SQLite format 3`。
`xxd -l 32 <DBFILE>`
条件：需要核对魔数时使用。
作用：`-l 32` 只看前 32 字节，文件头为 `SQLite format 3\0`。
`strings -n 6 <DBFILE> | head -30`
条件：想在不依赖 sqlite3 的情况下快速看到表名、schema 与记录残留时使用。
作用：`-n 6` 只输出长度不小于 6 的可打印串，`head -30` 截取前 30 行；可能看到 `SQLite format 3`、`table...`、`CREATE TABLE ...` 及记录中的明文或哈希片段。

判读：`strings` 按页读取，相邻记录的字符串可能被拼接在一起，因此片段顺序与真实行不一定一一对应；取证第一步先用 `file` 确认文件头，再用 `strings` 快速定位，最后用 `sqlite3` 核对。

## 预期输出与失败分支

- `Error: file is not a database` → 文件头不对或已加密（SQLCipher）；用 `file` / `xxd -l 32` 确认，加密库需要口令。
- `Error: unable to open database file` → 路径或权限问题；检查目录可写（SQLite 打开时可能尝试建 journal）。
- `Error: database disk image is malformed` → 文件损坏或截断；试 `.recover`（sqlite3 > 3.29 支持）。
- `.tables` 为空 → 文件是空库或没有用户表；看 `PRAGMA database_list` 是否指向了别的文件。
- `Error: attempt to write a readonly database` → 文件或目录只读；需要写时先 `chmod` 或复制副本再操作。

## 对应检测观测

- SQLite 是本地文件数据库，没有网络连接可抓；检测点在文件访问（EDR 看进程打开 `.db`/`.sqlite` 路径）与文件完整性（被替换或新增）。
- `-wal`/`-shm` 文件的存在说明正在使用 WAL 模式；取证时分层复制。
- 若 SQLite 文件由 Web 应用生成，常出现在 `/var/lib/...` 或应用目录；备份与日志目录也常有 `.db` 副本。

## 来源与许可

- 命令来自 SQLite 3.53.x 实测与官方 CLI 文档；SQLite 为 Public Domain。
- 机制原文见 [SQLite/](../SQLite/README.md)。
