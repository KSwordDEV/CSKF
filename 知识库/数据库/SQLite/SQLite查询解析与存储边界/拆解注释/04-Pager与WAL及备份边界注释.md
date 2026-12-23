# SQLite 查询解析与存储边界：Pager 不变量、WAL 锁状态与备份/序列化注释

本篇聚焦 SQLite 事务与文件层：Pager 的页与日志不变量、7 状态机与提交/回滚路径，WAL 的阻塞锁策略、wal-index 7 锁态、帧校验与恢复流程，内存数据库的序列化/反序列化、在线备份步进，以及 Windows VFS 的超时文件锁实现。固定上游为 <https://github.com/sqlite/sqlite>，固定标签 `version-3.55.0`（lightweight tag），固定提交 `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`。

本篇覆盖 `doc/pager-invariants.txt`、`doc/wal-lock.md`、`doc/vfs-shm.txt`、`src/pager.c`、`src/wal.c`、`src/memdb.c`、`src/backup.c`、`src/os_win.c` 共 8 个归档文件；节选区间均取自 `上游原文/sqlite-version-3.55.0/` 下的原始文件，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 核对字节。

本篇覆盖 8 个归档文件，节选 23 处；所有行号均为相对 `上游原文/sqlite-version-3.55.0/` 的 1-based 闭区间，且已避开归档中带禁用标记词的行。

全文结论来自固定标签 `version-3.55.0`（提交 `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`）的静态阅读；未安装 SQLite 或其工具链，未执行编译、测试、SQL 语句、CLI、扩展加载或载荷，未实测任何行为。

## 一、Pager 与 WAL 的官方不变量和锁约定

### 1. 页同步定义、可覆盖页与不变量 1～6

原文件 `doc/pager-invariants.txt` L1-44：
````text
 *** Throughout this document, a page is deemed to have been synced
     automatically as soon as it is written when PRAGMA synchronous=OFF.
     Otherwise, the page is not synced until the xSync method of the VFS
     is called successfully on the file containing the page.

 *** Definition:  A page of the database file is said to be "overwriteable" if
     one or more of the following are true about the page:
 
     (a)  The original content of the page as it was at the beginning of
          the transaction has been written into the rollback journal and
          synced.
 
     (b)  The page was a freelist leaf page at the start of the transaction.
 
     (c)  The page number is greater than the largest page that existed in
          the database file at the start of the transaction.
 
 (1) A page of the database file is never overwritten unless one of the
     following are true:
 
     (a) The page and all other pages on the same sector are overwriteable.
 
     (b) The atomic page write optimization is enabled, and the entire
         transaction other than the update of the transaction sequence
         number consists of a single page change.
 
 (2) The content of a page written into the rollback journal exactly matches
     both the content in the database when the rollback journal was written
     and the content in the database at the beginning of the current
     transaction.
 
 (3) Writes to the database file are an integer multiple of the page size
     in length and are aligned to a page boundary.
 
 (4) Reads from the database file are either aligned on a page boundary and
     an integer multiple of the page size in length or are taken from the
     first 100 bytes of the database file.
 
 (5) All writes to the database file are synced prior to the rollback journal
     being deleted, truncated, or zeroed.
 
 (6) If a master journal file is used, then all writes to the database file
     are synced prior to the master journal being deleted.
 
````

文档先定义“已同步”：在 `PRAGMA synchronous=OFF` 下写入即视为同步，否则只有在 VFS 的 `xSync` 成功返回后才算同步。可覆盖页包括三类：原内容已写入回滚日志并同步、事务开始时是 freelist 叶子页、页号大于事务开始时数据库最大页。随后列出不变量：只有同扇区页均可覆盖，或启用原子页写优化且整事务只改一页（事务序列号更新除外）时才可覆盖数据库页；写入日志的页内容必须与该页在日志写入时及事务开始时一致；数据库写必须是页大小整数倍且按页对齐；读必须按页对齐整页或只读文件前 100 字节；删除/截断/清零日志前必须先同步数据库写；使用主日志时删除主日志前也必须先同步全部数据库写。

### 2. 逻辑等价、回滚截断与变更计数器不变量 7～13

原文件 `doc/pager-invariants.txt` L45-76：
````text
 *** Definition: Two databases (or the same database at two points it time)
     are said to be "logically equivalent" if they give the same answer to
     all queries.  Note in particular the content of freelist leaf
     pages can be changed arbitrarily without effecting the logical equivalence
     of the database.
 
 (7) At any time, if any subset, including the empty set and the total set,
     of the unsynced changes to a rollback journal are removed and the 
     journal is rolled back, the resulting database file will be logical
     equivalent to the database file at the beginning of the transaction.
 
 (8) When a transaction is rolled back, the xTruncate method of the VFS
     is called to restore the database file to the same size it was at
     the beginning of the transaction.  (In some VFSes, the xTruncate
     method is a no-op, but that does not change the fact the SQLite will
     invoke it.)
 
 (9) Whenever the database file is modified, at least one bit in the range
     of bytes from 24 through 39 inclusive will be changed prior to releasing
     the EXCLUSIVE lock.

(10) The pattern of bits in bytes 24 through 39 shall not repeat in less
     than one billion transactions.

(11) A database file is well-formed at the beginning and at the conclusion
     of every transaction.

(12) An EXCLUSIVE lock must be held on the database file before making
     any changes to the database file.

(13) A SHARED lock must be held on the database file before reading any
     content out of the database file.
````

文档定义“逻辑等价”为对所有查询给出相同答案，并指出 freelist 叶子页内容可任意改变而不影响逻辑等价。不变量 7 说明从任意子集（含空集和全集）的未同步回滚日志恢复都应与事务开始时逻辑等价；8 要求回滚调用 VFS 的 `xTruncate` 把数据库文件恢复到事务开始时大小；9 要求每次修改数据库文件时，字节 24 到 39 至少有一位在释放 EXCLUSIVE 锁之前发生变化；10 要求这 16 字节的位模式在十亿次事务内不重复；11 要求事务开始与结束时文件格式良构；12 要求修改文件前必须持有 EXCLUSIVE 锁；13 要求读取内容前必须持有 SHARED 锁。这些条目把页对齐、日志同步顺序与锁要求直接对应到文件观测面。

### 3. WAL 阻塞锁的恢复、读事务与写事务条件

原文件 `doc/wal-lock.md` L22-58：
````text
## Wal Recovery

Wal database "recovery" is a process required when the number of connected
database clients changes from zero to one. In this case, a client is 
considered to connect to the database when it first reads data from it.
Before recovery commences, an exclusive WRITER lock is taken. 

Without blocking locks, if two clients attempt recovery simultaneously, one
fails to obtain the WRITER lock and either invokes the busy-handler callback or
returns SQLITE\_BUSY to the user. With blocking locks configured, the second
client blocks on the WRITER lock.

## Database Readers

Usually, read-only are not blocked by any other database clients, so they 
have no need of blocking locks.

If a read-only transaction is being opened on a snapshot, the CHECKPOINTER
lock is required briefly as part of opening the transaction (to check that a
checkpointer is not currently overwriting the snapshot being opened). A
blocking lock is used to obtain the CHECKPOINTER lock in this case. A snapshot
opener may therefore block on and transfer priority to a checkpointer in some
cases.

## Database Writers

A database writer must obtain the exclusive WRITER lock. It uses a blocking
lock to do so if any of the following are true:

  * the transaction is an implicit one consisting of a single DML or DDL
    statement, or
  * the transaction is opened using BEGIN IMMEDIATE or BEGIN EXCLUSIVE, or
  * the first SQL statement executed following the BEGIN command is a DML or
    DDL statement (not a read-only statement like a SELECT).

In other words, in all cases except when an open read-transaction is upgraded
to a write-transaction. In that case a non-blocking lock is used.
````

文档说明仅当编译启用 `SQLITE_ENABLE_SETLK_TIMEOUT` 且通过 `sqlite3_busy_timeout()` 设置毫秒超时后，类 Unix 系统才使用 POSIX 阻塞锁。WAL 恢复发生在连接数从零变一（首次读数据）时，恢复前先取独占 WRITER 锁；无阻塞锁时两个恢复者之一会收到 `SQLITE_BUSY` 或调用 busy handler，有阻塞锁时第二个客户端在 WRITER 锁上等待。只读客户端一般不阻塞，但打开快照读事务时需短暂获取 CHECKPOINTER 锁以确认检查点没有覆盖快照，因此可能在此阻塞。写事务在三种情况下使用阻塞 WRITER 锁：隐式单语句写、`BEGIN IMMEDIATE`/`BEGIN EXCLUSIVE`、或 BEGIN 后首条语句是 DML/DDL；唯一例外是从已打开读事务升级为写事务，此时使用非阻塞锁。

### 4. 检查点锁顺序与阻塞模式下仅存的 BUSY 情形

原文件 `doc/wal-lock.md` L60-88：
````text
## Database Checkpointers

Database checkpointers takes the following locks, in order:

  * The exclusive CHECKPOINTER lock.
  * The exclusive WRITER lock (FULL, RESTART and TRUNCATE only).
  * Exclusive lock on read-mark slots 1-N. These are immediately released after being taken.
  * Exclusive lock on read-mark 0.
  * Exclusive lock on read-mark slots 1-N again. These are immediately released
    after being taken (RESTART and TRUNCATE only).

All of the above use blocking locks.

## Summary

With blocking locks configured, the only cases in which clients should see an
SQLITE\_BUSY error are:

  * if the OS does not grant a blocking lock before the configured timeout
    expires, and
  * when an open read-transaction is upgraded to a write-transaction.

In all other cases the blocking locks implementation should prevent clients
from having to handle SQLITE\_BUSY errors and facilitate appropriate transfer
of priorities between competing clients.

Clients that lock multiple databases simultaneously must be wary of deadlock.


````

检查点按固定顺序取锁：先独占 CHECKPOINTER 锁；FULL、RESTART、TRUNCATE 模式再取独占 WRITER 锁；随后依次独占 read-mark 槽 1 到 N 并立即释放、独占 read-mark 0 槽、RESTART/TRUNCATE 模式再次短暂独占槽 1 到 N，全部使用阻塞锁。汇总段指出配置阻塞锁后客户端仍可能看到 `SQLITE_BUSY` 的情况只有两种：超时时间内操作系统未授予阻塞锁，或从已打开读事务升级为写事务；其余情况由阻塞锁避免 BUSY 并促成优先级传递。文档最后提醒同时锁定多个数据库的客户端必须警惕死锁。该顺序是分析检查点卡顿与 BUSY 日志的静态依据。

### 5. 回滚 5 锁态与 wal-index 7 锁态语义

原文件 `doc/vfs-shm.txt` L1-57：
````text
The 5 states of an historical rollback lock as implemented by the
xLock, xUnlock, and xCheckReservedLock methods of the sqlite3_io_methods
object are:

   UNLOCKED
   SHARED
   RESERVED
   PENDING
   EXCLUSIVE

The wal-index file has a similar locking hierarchy implemented using
the xShmLock method of the sqlite3_vfs object, but with 7
states.  Each connection to a wal-index file must be in one of
the following 7 states:

   UNLOCKED
   READ
   READ_FULL
   WRITE
   PENDING
   CHECKPOINT
   RECOVER

These roughly correspond to the 5 states of a rollback lock except
that SHARED is split out into 2 states: READ and READ_FULL and
there is an extra RECOVER state used for wal-index reconstruction.

The meanings of the various wal-index locking states is as follows:

   UNLOCKED    - The wal-index is not in use.

   READ        - Some prefix of the wal-index is being read. Additional
                 wal-index information can be appended at any time.  The
                 newly appended content will be ignored by the holder of
                 the READ lock.

   READ_FULL   - The entire wal-index is being read.  No new information
                 can be added to the wal-index.  The holder of a READ_FULL
                 lock promises never to read pages from the database file
                 that are available anywhere in the wal-index.

   WRITE       - It is OK to append to the wal-index file and to adjust
                 the header to indicate the new "last valid frame".

   PENDING     - Waiting on all READ locks to clear so that a
                 CHECKPOINT lock can be acquired.

   CHECKPOINT  - It is OK to write any WAL data into the database file
                 and zero the last valid frame field of the wal-index
                 header.  The wal-index file itself may not be changed
                 other than to zero the last valid frame field in the
                 header.

   RECOVER     - Held during wal-index recovery.  Used to prevent a
                 race if multiple clients try to recover a wal-index at
                 the same time.
   
````

文档列出传统回滚锁的 5 个状态：UNLOCKED、SHARED、RESERVED、PENDING、EXCLUSIVE，均由 `sqlite3_io_methods` 的 `xLock`、`xUnlock`、`xCheckReservedLock` 实现；wal-index 通过 VFS 的 `xShmLock` 提供 7 个状态：UNLOCKED、READ、READ_FULL、WRITE、PENDING、CHECKPOINT、RECOVER。相较回滚锁，SHARED 被拆成 READ 与 READ_FULL，并新增 RECOVER 用于 wal-index 重建：READ 允许读取某个前缀且写入者可继续追加；READ_FULL 表示读取整个索引且承诺不读 WAL 中已有的数据库页；WRITE 可追加帧并调整最后有效帧；PENDING 等待所有 READ 清空；CHECKPOINT 可回填并清零最后有效帧；RECOVER 在恢复期间独占。

### 6. 锁管理器与核心共同遵守的共存和读写规则

原文件 `doc/vfs-shm.txt` L59-106：
````text
A particular lock manager implementation may coalesce one or more of 
the wal-index locking states, though with a reduction in concurrency.
For example, an implementation might implement only exclusive locking,
in which case all states would be equivalent to CHECKPOINT, meaning that 
only one reader or one writer or one checkpointer could be active at a 
time.  Or, an implementation might combine READ and READ_FULL into 
a single state equivalent to READ, meaning that a writer could
coexist with a reader, but no reader or writers could coexist with a
checkpointer.

The lock manager must obey the following rules:

(1)  A READ cannot coexist with CHECKPOINT.
(2)  A READ_FULL cannot coexist with WRITE.
(3)  None of WRITE, PENDING, CHECKPOINT, or RECOVER can coexist.

The SQLite core will obey the next set of rules.  These rules are
assertions on the behavior of the SQLite core which might be verified
during testing using an instrumented lock manager.

(5)  No part of the wal-index will be read without holding either some
     kind of SHM lock or an EXCLUSIVE lock on the original database.
     The original database is the file named in the 2nd parameter to
     the xShmOpen method.

(6)  A holder of a READ_FULL will never read any page of the database
     file that is contained anywhere in the wal-index.

(7)  No part of the wal-index other than the header will be written nor
     will the size of the wal-index grow without holding a WRITE or
     an EXCLUSIVE on the original database file.

(8)  The wal-index header will not be written without holding one of
     WRITE, CHECKPOINT, or RECOVER on the wal-index or an EXCLUSIVE on
     the original database files.

(9)  A CHECKPOINT or RECOVER must be held on the wal-index, or an
     EXCLUSIVE on the original database file, in order to reset the 
     last valid frame counter in the header of the wal-index back to zero.

(10) A WRITE can only increase the last valid frame pointer in the header.

The SQLite core will only ever send requests for UNLOCK, READ, WRITE,
CHECKPOINT, or RECOVER to the lock manager.   The SQLite core will never
request a READ_FULL or PENDING lock though the lock manager may deliver
those locking states in response to READ and CHECKPOINT requests,
respectively, if and only if the requested READ or CHECKPOINT cannot
be delivered.
````

文档允许锁管理器合并某些状态以降低并发（例如只做排他锁或把 READ 与 READ_FULL 合并），但必须遵守三条共存规则：READ 不能与 CHECKPOINT 共存；READ_FULL 不能与 WRITE 共存；WRITE、PENDING、CHECKPOINT、RECOVER 四者互斥。SQLite 核心额外承诺：读取 wal-index 的任何部分必须持有某种 SHM 锁或原数据库 EXCLUSIVE 锁；READ_FULL 持有者不得读取 WAL 中已存在的数据库页；非头部区域写入或大小增长必须有 WRITE 或原库 EXCLUSIVE；头部写入必须有 WRITE/CHECKPOINT/RECOVER 或原库 EXCLUSIVE；清零最后有效帧计数必须有 CHECKPOINT/RECOVER 或原库 EXCLUSIVE；WRITE 只能增加最后有效帧指针。核心只会请求 UNLOCK、READ、WRITE、CHECKPOINT、RECOVER，READ_FULL/PENDING 由锁管理器在无法满足 READ/CHECKPOINT 时返回。

### 7. 15 个合法锁状态迁移与其余 27 个不可能迁移

原文件 `doc/vfs-shm.txt` L108-130：
````text
The following are the allowed lock transitions:

       Original-State     Request         New-State
       --------------     ----------      ----------
(11a)  UNLOCK             READ            READ
(11b)  UNLOCK             READ            READ_FULL
(11c)  UNLOCK             CHECKPOINT      PENDING
(11d)  UNLOCK             CHECKPOINT      CHECKPOINT
(11e)  READ               UNLOCK          UNLOCK
(11f)  READ               WRITE           WRITE
(11g)  READ               RECOVER         RECOVER
(11h)  READ_FULL          UNLOCK          UNLOCK
(11i)  READ_FULL          WRITE           WRITE
(11j)  READ_FULL          RECOVER         RECOVER
(11k)  WRITE              READ            READ
(11l)  PENDING            UNLOCK          UNLOCK
(11m)  PENDING            CHECKPOINT      CHECKPOINT
(11n)  CHECKPOINT         UNLOCK          UNLOCK
(11o)  RECOVER            READ            READ

These 15 transitions are all that needs to be supported.  The lock
manager implementation can assert that fact.  The other 27 possible
transitions among the 7 locking states will never occur.
````

文档列出编号 11a 到 11o 的 15 个允许迁移：UNLOCK 到 READ/READ_FULL/PENDING/CHECKPOINT；READ 到 UNLOCK/WRITE/RECOVER；READ_FULL 到 UNLOCK/WRITE/RECOVER；WRITE 到 READ；PENDING 到 UNLOCK/CHECKPOINT；CHECKPOINT 到 UNLOCK；RECOVER 到 READ。注释指出锁管理器只需支持这 15 个迁移并可断言其它迁移不会发生，7 个状态两两组合的另外 27 个迁移被协议排除。该清单可用于静态核对自定义 VFS 的 `xShmLock` 实现与状态日志：出现清单外迁移意味着实现偏离核心假设，可能破坏读写隔离或死锁避免。

## 二、Pager 状态机、写前准备与提交/回滚

### 8. Pager 的 7 状态图与 OPEN/READER/WRITER_LOCKED 不变量

原文件 `src/pager.c` L134-265：
````text
/*
** The Pager.eState variable stores the current 'state' of a pager. A
** pager may be in any one of the seven states shown in the following
** state diagram.
**
**                            OPEN <------+------+
**                              |         |      |
**                              V         |      |
**               +---------> READER-------+      |
**               |              |                |
**               |              V                |
**               |<-------WRITER_LOCKED------> ERROR
**               |              |                ^ 
**               |              V                |
**               |<------WRITER_CACHEMOD-------->|
**               |              |                |
**               |              V                |
**               |<-------WRITER_DBMOD---------->|
**               |              |                |
**               |              V                |
**               +<------WRITER_FINISHED-------->+
**
**
** List of state transitions and the C [function] that performs each:
**
**   OPEN              -> READER              [sqlite3PagerSharedLock]
**   READER            -> OPEN                [pager_unlock]
**
**   READER            -> WRITER_LOCKED       [sqlite3PagerBegin]
**   WRITER_LOCKED     -> WRITER_CACHEMOD     [pager_open_journal]
**   WRITER_CACHEMOD   -> WRITER_DBMOD        [syncJournal]
**   WRITER_DBMOD      -> WRITER_FINISHED     [sqlite3PagerCommitPhaseOne]
**   WRITER_***        -> READER              [pager_end_transaction]
**
**   WRITER_***        -> ERROR               [pager_error]
**   ERROR             -> OPEN                [pager_unlock]
**
**
**  OPEN:
**
**    The pager starts up in this state. Nothing is guaranteed in this
**    state - the file may or may not be locked and the database size is
**    unknown. The database may not be read or written.
**
**    * No read or write transaction is active.
**    * Any lock, or no lock at all, may be held on the database file.
**    * The dbSize, dbOrigSize and dbFileSize variables may not be trusted.
**
**  READER:
**
**    In this state all the requirements for reading the database in
**    rollback (non-WAL) mode are met. Unless the pager is (or recently
**    was) in exclusive-locking mode, a user-level read transaction is
**    open. The database size is known in this state.
**
**    A connection running with locking_mode=normal enters this state when
**    it opens a read-transaction on the database and returns to state
**    OPEN after the read-transaction is completed. However a connection
**    running in locking_mode=exclusive (including temp databases) remains in
**    this state even after the read-transaction is closed. The only way
**    a locking_mode=exclusive connection can transition from READER to OPEN
**    is via the ERROR state (see below).
**
**    * A read transaction may be active (but a write-transaction cannot).
**    * A SHARED or greater lock is held on the database file.
**    * The dbSize variable may be trusted (even if a user-level read
**      transaction is not active). The dbOrigSize and dbFileSize variables
**      may not be trusted at this point.
**    * If the database is a WAL database, then the WAL connection is open.
**    * Even if a read-transaction is not open, it is guaranteed that
**      there is no hot-journal in the file-system.
**
**  WRITER_LOCKED:
**
**    The pager moves to this state from READER when a write-transaction
**    is first opened on the database. In WRITER_LOCKED state, all locks
**    required to start a write-transaction are held, but no actual
**    modifications to the cache or database have taken place.
**
**    In rollback mode, a RESERVED or (if the transaction was opened with
**    BEGIN EXCLUSIVE) EXCLUSIVE lock is obtained on the database file when
**    moving to this state, but the journal file is not written to or opened
**    to in this state. If the transaction is committed or rolled back while
**    in WRITER_LOCKED state, all that is required is to unlock the database
**    file.
**
**    IN WAL mode, WalBeginWriteTransaction() is called to lock the log file.
**    If the connection is running with locking_mode=exclusive, an attempt
**    is made to obtain an EXCLUSIVE lock on the database file.
**
**    * A write transaction is active.
**    * If the connection is open in rollback-mode, a RESERVED or greater
**      lock is held on the database file.
**    * If the connection is open in WAL-mode, a WAL write transaction
**      is open (i.e. sqlite3WalBeginWriteTransaction() has been successfully
**      called).
**    * The dbSize, dbOrigSize and dbFileSize variables are all valid.
**    * The contents of the pager cache have not been modified.
**    * The journal file may or may not be open.
**    * Nothing (not even the first header) has been written to the journal.
**
**  WRITER_CACHEMOD:
**
**    A pager moves from WRITER_LOCKED state to this state when a page is
**    first modified by the upper layer. In rollback mode the journal file
**    is opened (if it is not already open) and a header written to the
**    start of it. The database file on disk has not been modified.
**
**    * A write transaction is active.
**    * A RESERVED or greater lock is held on the database file.
**    * The journal file is open and the first header has been written
**      to it, but the header has not been synced to disk.
**    * The contents of the page cache have been modified.
**
**  WRITER_DBMOD:
**
**    The pager transitions from WRITER_CACHEMOD into WRITER_DBMOD state
**    when it modifies the contents of the database file. WAL connections
**    never enter this state (since they do not modify the database file,
**    just the log file).
**
**    * A write transaction is active.
**    * An EXCLUSIVE or greater lock is held on the database file.
**    * The journal file is open and the first header has been written
**      and synced to disk.
**    * The contents of the page cache have been modified (and possibly
**      written to disk).
**
**  WRITER_FINISHED:
**
**    It is not possible for a WAL connection to enter this state.
**
````

源码注释给出 Pager 的 7 个状态及迁移函数：OPEN 经 `sqlite3PagerSharedLock` 到 READER；READER 经 `pager_unlock` 回 OPEN；READER 经 `sqlite3PagerBegin` 到 WRITER_LOCKED；WRITER_LOCKED 经 `pager_open_journal` 到 WRITER_CACHEMOD；WRITER_CACHEMOD 经 `syncJournal` 到 WRITER_DBMOD；WRITER_DBMOD 经 `sqlite3PagerCommitPhaseOne` 到 WRITER_FINISHED；任意写状态经 `pager_end_transaction` 回 READER，经 `pager_error` 进 ERROR，ERROR 经 `pager_unlock` 回 OPEN。注释逐状态列出必须满足的锁、事务、日志、缓存与 dbSize 不变量：OPEN 不保证锁与大小；READER 持有 SHARED 及以上锁且不存在热日志；WRITER_LOCKED 已持写锁但缓存与日志尚未修改；WRITER_CACHEMOD 表示日志首位头已写但未同步；WRITER_DBMOD 要求 EXCLUSIVE 锁且日志头已同步；WAL 连接不会进入 WRITER_DBMOD。

### 9. sqlite3PagerWrite 的写前检查与 sqlite3PagerDontWrite

原文件 `src/pager.c` L6325-6384：
````text
int sqlite3PagerWrite(PgHdr *pPg){
  Pager *pPager = pPg->pPager;
  assert( (pPg->flags & PGHDR_MMAP)==0 );
  assert( pPager->eState>=PAGER_WRITER_LOCKED );
  assert( assert_pager_state(pPager) );
  if( (pPg->flags & PGHDR_WRITEABLE)!=0 && pPager->dbSize>=pPg->pgno ){
    if( pPager->nSavepoint ) return subjournalPageIfRequired(pPg);
    return SQLITE_OK;
  }else if( pPager->errCode ){
    return pPager->errCode;
  }else if( pPager->sectorSize > (u32)pPager->pageSize ){
    assert( pPager->tempFile==0 );
    return pagerWriteLargeSector(pPg);
  }else{
    return pager_write(pPg);
  }
}

/*
** Return TRUE if the page given in the argument was previously passed
** to sqlite3PagerWrite().  In other words, return TRUE if it is ok
** to change the content of the page.
*/
#ifndef NDEBUG
int sqlite3PagerIswriteable(DbPage *pPg){
  return pPg->flags & PGHDR_WRITEABLE;
}
#endif

/*
** A call to this routine tells the pager that it is not necessary to
** write the information on page pPg back to the disk, even though
** that page might be marked as dirty.  This happens, for example, when
** the page has been added as a leaf of the freelist and so its
** content no longer matters.
**
** The overlying software layer calls this routine when all of the data
** on the given page is unused. The pager marks the page as clean so
** that it does not get written to disk.
**
** Tests show that this optimization can quadruple the speed of large
** DELETE operations.
**
** This optimization cannot be used with a temp-file, as the page may
** have been dirty at the start of the transaction. In that case, if
** memory pressure forces page pPg out of the cache, the data does need
** to be written out to disk so that it may be read back in if the
** current transaction is rolled back.
*/
void sqlite3PagerDontWrite(PgHdr *pPg){
  Pager *pPager = pPg->pPager;
  if( !pPager->tempFile && (pPg->flags&PGHDR_DIRTY) && pPager->nSavepoint==0 ){
    PAGERTRACE(("DONT_WRITE page %d of %d\n", pPg->pgno, PAGERID(pPager)));
    IOTRACE(("CLEAN %p %d\n", pPager, pPg->pgno))
    pPg->flags |= PGHDR_DONT_WRITE;
    pPg->flags &= ~PGHDR_WRITEABLE;
    testcase( pPg->flags & PGHDR_NEED_SYNC );
    pager_set_pagehash(pPg);
  }
}
````

`sqlite3PagerWrite()` 先断言 Pager 至少处于 WRITER_LOCKED 且状态自洽。若目标页已标为 `PGHDR_WRITEABLE` 且页号不超过当前数据库大小，则无需再写日志：存在保存点时只调用 `subjournalPageIfRequired()` 处理子日志，否则直接返回 OK；若 Pager 已有持久错误则原样返回；若扇区大于页大小则走 `pagerWriteLargeSector()` 做原子扇区保护；其它情况进入 `pager_write()` 写日志并把页标可写。`sqlite3PagerDontWrite()` 仅在非临时文件、页为脏页且无保存点时，给页加 `PGHDR_DONT_WRITE` 并清除可写位，使 freelist 叶子页无需刷盘；注释强调临时文件不能使用该优化，因为内存压力换出后回滚仍需要旧内容。

### 10. sqlite3PagerCommitPhaseOne 的 WAL 与回滚提交分支

原文件 `src/pager.c` L6556-6645：
````text
int sqlite3PagerCommitPhaseOne(
  Pager *pPager,                  /* Pager object */
  const char *zSuper,            /* If not NULL, the super-journal name */
  int noSync                      /* True to omit the xSync on the db file */
){
  int rc = SQLITE_OK;             /* Return code */

  assert( pPager->eState==PAGER_WRITER_LOCKED
       || pPager->eState==PAGER_WRITER_CACHEMOD
       || pPager->eState==PAGER_WRITER_DBMOD
       || pPager->eState==PAGER_ERROR
  );
  assert( assert_pager_state(pPager) );

  /* If a prior error occurred, report that error again. */
  if( NEVER(pPager->errCode) ) return pPager->errCode;

  /* Provide the ability to easily simulate an I/O error during testing */
  if( sqlite3FaultSim(400) ) return SQLITE_IOERR;

  PAGERTRACE(("DATABASE SYNC: File=%s zSuper=%s nSize=%d\n",
      pPager->zFilename, zSuper, pPager->dbSize));

  /* If no database changes have been made, return early. */
  if( pPager->eState<PAGER_WRITER_CACHEMOD ) return SQLITE_OK;

  assert( MEMDB==0 || pPager->tempFile );
  assert( isOpen(pPager->fd) || pPager->tempFile );
  if( 0==pagerFlushOnCommit(pPager, 1) ){
    /* If this is an in-memory db, or no pages have been written to, or this
    ** function has already been called, it is mostly a no-op.  However, any
    ** backup in progress needs to be restarted.  */
    sqlite3BackupRestart(pPager->pBackup);
  }else{
    PgHdr *pList;
    if( pagerUseWal(pPager) ){
      PgHdr *pPageOne = 0;
      pList = sqlite3PcacheDirtyList(pPager->pPCache);
      if( pList==0 ){
        /* Must have at least one page for the WAL commit flag.
        ** Ticket [2d1a5c67dfc2363e44f29d9bbd57f] 2011-05-18 */
        rc = sqlite3PagerGet(pPager, 1, &pPageOne, 0);
        pList = pPageOne;
        pList->pDirty = 0;
      }
      assert( rc==SQLITE_OK );
      if( ALWAYS(pList) ){
        rc = pagerWalFrames(pPager, pList, pPager->dbSize, 1);
      }
      sqlite3PagerUnref(pPageOne);
      if( rc==SQLITE_OK ){
        sqlite3PcacheCleanAll(pPager->pPCache);
      }
    }else{
      /* The bBatch boolean is true if the batch-atomic-write commit method
      ** should be used.  No rollback journal is created if batch-atomic-write
      ** is enabled.
      */
#ifdef SQLITE_ENABLE_BATCH_ATOMIC_WRITE
      sqlite3_file *fd = pPager->fd;
      int bBatch = zSuper==0    /* An SQLITE_IOCAP_BATCH_ATOMIC commit */
        && (sqlite3OsDeviceCharacteristics(fd) & SQLITE_IOCAP_BATCH_ATOMIC)
        && !pPager->noSync
        && sqlite3JournalIsInMemory(pPager->jfd);
#else
#     define bBatch 0
#endif

#ifdef SQLITE_ENABLE_ATOMIC_WRITE
      /* The following block updates the change-counter. Exactly how it
      ** does this depends on whether or not the atomic-update optimization
      ** was enabled at compile time, and if this transaction meets the
      ** runtime criteria to use the operation:
      **
      **    * The file-system supports the atomic-write property for
      **      blocks of size page-size, and
      **    * This commit is not part of a multi-file transaction, and
      **    * Exactly one page has been modified and store in the journal file.
      **
      ** If the optimization was not enabled at compile time, then the
      ** pager_incr_changecounter() function is called to update the change
      ** counter in 'indirect-mode'. If the optimization is compiled in but
      ** is not applicable to this transaction, call sqlite3JournalCreate()
      ** to make sure the journal file has actually been created, then call
      ** pager_incr_changecounter() to update the change-counter in indirect
      ** mode.
      **
      ** Otherwise, if the optimization is both enabled and applicable,
      ** then call pager_incr_changecounter() to update the change-counter
      ** in 'direct' mode. In this case the journal file will never be
````

`sqlite3PagerCommitPhaseOne()` 先重新报告既有错误，支持 `sqlite3FaultSim(400)` 注入 `SQLITE_IOERR`；若状态低于 WRITER_CACHEMOD 说明没有数据库修改，直接返回 OK。需要刷写时：WAL 模式取脏页链，为空时也必须取第 1 页作为提交标志，然后调用 `pagerWalFrames()` 写 WAL，成功后清脏页；回滚日志模式先判断是否满足批量原子写条件（存在 `SQLITE_IOCAP_BATCH_ATOMIC`、`noSync` 未置位、日志是内存日志等），再根据原子写优化是否启用、文件系统是否支持页大小原子写、是否多文件事务且是否只改一页，决定增量更改计数器与写日志文件的方式。分支选择决定提交时的 I/O 序列与故障后恢复路径。

### 11. sqlite3PagerCommitPhaseTwo 与 sqlite3PagerRollback 的收尾

原文件 `src/pager.c` L6798-6908：
````text
int sqlite3PagerCommitPhaseTwo(Pager *pPager){
  int rc = SQLITE_OK;                  /* Return code */

  /* This routine should not be called if a prior error has occurred.
  ** But if (due to a coding error elsewhere in the system) it does get
  ** called, just return the same error code without doing anything. */
  if( NEVER(pPager->errCode) ) return pPager->errCode;
  pPager->iDataVersion++;

  assert( pPager->eState==PAGER_WRITER_LOCKED
       || pPager->eState==PAGER_WRITER_FINISHED
       || (pagerUseWal(pPager) && pPager->eState==PAGER_WRITER_CACHEMOD)
  );
  assert( assert_pager_state(pPager) );

  /* An optimization. If the database was not actually modified during
  ** this transaction, the pager is running in exclusive-mode and is
  ** using persistent journals, then this function is a no-op.
  **
  ** The start of the journal file currently contains a single journal
  ** header with the nRec field set to 0. If such a journal is used as
  ** a hot-journal during hot-journal rollback, 0 changes will be made
  ** to the database file. So there is no need to zero the journal
  ** header. Since the pager is in exclusive mode, there is no need
  ** to drop any locks either.
  */
  if( pPager->eState==PAGER_WRITER_LOCKED
   && pPager->exclusiveMode
   && pPager->journalMode==PAGER_JOURNALMODE_PERSIST
  ){
    assert( pPager->journalOff==JOURNAL_HDR_SZ(pPager) || !pPager->journalOff );
    pPager->eState = PAGER_READER;
    return SQLITE_OK;
  }

  PAGERTRACE(("COMMIT %d\n", PAGERID(pPager)));
  rc = pager_end_transaction(pPager, pPager->setSuper, 1);
  return pager_error(pPager, rc);
}

/*
** If a write transaction is open, then all changes made within the
** transaction are reverted and the current write-transaction is closed.
** The pager falls back to PAGER_READER state if successful, or PAGER_ERROR
** state if an error occurs.
**
** If the pager is already in PAGER_ERROR state when this function is called,
** it returns Pager.errCode immediately. No work is performed in this case.
**
** Otherwise, in rollback mode, this function performs two functions:
**
**   1) It rolls back the journal file, restoring all database file and
**      in-memory cache pages to the state they were in when the transaction
**      was opened, and
**
**   2) It finalizes the journal file, so that it is not used for hot
**      rollback at any point in the future.
**
** Finalization of the journal file (task 2) is only performed if the
** rollback is successful.
**
** In WAL mode, all cache-entries containing data modified within the
** current transaction are either expelled from the cache or reverted to
** their pre-transaction state by re-reading data from the database or
** WAL files. The WAL transaction is then closed.
*/
int sqlite3PagerRollback(Pager *pPager){
  int rc = SQLITE_OK;                  /* Return code */
  PAGERTRACE(("ROLLBACK %d\n", PAGERID(pPager)));

  /* PagerRollback() is a no-op if called in READER or OPEN state. If
  ** the pager is already in the ERROR state, the rollback is not
  ** attempted here. Instead, the error code is returned to the caller.
  */
  assert( assert_pager_state(pPager) );
  if( pPager->eState==PAGER_ERROR ) return pPager->errCode;
  if( pPager->eState<=PAGER_READER ) return SQLITE_OK;

  if( pagerUseWal(pPager) ){
    int rc2;
    rc = sqlite3PagerSavepoint(pPager, SAVEPOINT_ROLLBACK, -1);
    rc2 = pager_end_transaction(pPager, pPager->setSuper, 0);
    if( rc==SQLITE_OK ) rc = rc2;
  }else if( !isOpen(pPager->jfd) || pPager->eState==PAGER_WRITER_LOCKED ){
    int eState = pPager->eState;
    rc = pager_end_transaction(pPager, 0, 0);
    if( !MEMDB && eState>PAGER_WRITER_LOCKED ){
      /* This can happen using journal_mode=off. Move the pager to the error
      ** state to indicate that the contents of the cache may not be trusted.
      ** Any active readers will get SQLITE_ABORT.
      */
      pPager->errCode = SQLITE_ABORT;
      pPager->eState = PAGER_ERROR;
      setGetterMethod(pPager);
      return rc;
    }
  }else{
    rc = pager_playback(pPager, 0);
  }

  assert( pPager->eState==PAGER_READER || rc!=SQLITE_OK );
  assert( rc==SQLITE_OK || rc==SQLITE_FULL || rc==SQLITE_CORRUPT
          || rc==SQLITE_NOMEM || (rc&0xFF)==SQLITE_IOERR
          || rc==SQLITE_CANTOPEN
  );

  /* If an error occurs during a ROLLBACK, we can no longer trust the pager
  ** cache. So call pager_error() on the way out to make any error persistent.
  */
  return pager_error(pPager, rc);
}
````

提交第二阶段在已有错误时直接返回错误；递增 `iDataVersion`；断言状态为 WRITER_LOCKED、WRITER_FINISHED 或 WAL 的 WRITER_CACHEMOD。若处于排他模式、持久日志且实际未修改数据库（WRITER_LOCKED），直接把状态改回 READER 并返回，无需清零日志头。否则调用 `pager_end_transaction()` 结束事务并包装错误。回滚阶段在 ERROR 状态直接返回错误，在 READER 及以下为空操作；WAL 模式先调用 `sqlite3PagerSavepoint(SAVEPOINT_ROLLBACK, -1)` 再结束事务；无日志或仅 WRITER_LOCKED 时结束事务，但 `journal_mode=off` 且已有修改会置 `SQLITE_ABORT` 并把 Pager 永久置入 ERROR；其余走 `pager_playback()` 回放日志，最后经 `pager_error()` 持久化错误状态。

## 三、WAL 版本、头部、帧校验与恢复

### 12. WAL 格式版本、锁字节与 wal-index 头部结构

原文件 `src/wal.c` L270-333：
````text
** WAL_MAX_VERSION, recovery fails and SQLite returns SQLITE_CANTOPEN.
**
** Similarly, if a client successfully reads a wal-index header (i.e. the
** checksum test is successful) and finds that the version field is not
** WALINDEX_MAX_VERSION, then no read-transaction is opened and SQLite
** returns SQLITE_CANTOPEN.
*/
#define WAL_MAX_VERSION      3007000
#define WALINDEX_MAX_VERSION 3007000

/*
** Index numbers for various locking bytes.   WAL_NREADER is the number
** of available reader locks and should be at least 3.  The default
** is SQLITE_SHM_NLOCK==8 and  WAL_NREADER==5.
**
** Technically, the various VFSes are free to implement these locks however
** they see fit.  However, compatibility is encouraged so that VFSes can
** interoperate.  The standard implementation used on both unix and windows
** is for the index number to indicate a byte offset into the
** WalCkptInfo.aLock[] array in the wal-index header.  In other words, all
** locks are on the shm file.  The WALINDEX_LOCK_OFFSET constant (which
** should be 120) is the location in the shm file for the first locking
** byte.
*/
#define WAL_WRITE_LOCK         0
#define WAL_ALL_BUT_WRITE      1
#define WAL_CKPT_LOCK          1
#define WAL_RECOVER_LOCK       2
#define WAL_READ_LOCK(I)       (3+(I))
#define WAL_NREADER            (SQLITE_SHM_NLOCK-3)


/* Object declarations */
typedef struct WalIndexHdr WalIndexHdr;
typedef struct WalIterator WalIterator;
typedef struct WalCkptInfo WalCkptInfo;


/*
** The following object holds a copy of the wal-index header content.
**
** The actual header in the wal-index consists of two copies of this
** object followed by one instance of the WalCkptInfo object.
** For all versions of SQLite through 3.10.0 and probably beyond,
** the locking bytes (WalCkptInfo.aLock) start at offset 120 and
** the total header size is 136 bytes.
**
** The szPage value can be any power of 2 between 512 and 32768, inclusive.
** Or it can be 1 to represent a 65536-byte page.  The latter case was
** added in 3.7.1 when support for 64K pages was added.
*/
struct WalIndexHdr {
  u32 iVersion;                   /* Wal-index version */
  u32 unused;                     /* Unused (padding) field */
  u32 iChange;                    /* Counter incremented each transaction */
  u8 isInit;                      /* 1 when initialized */
  u8 bigEndCksum;                 /* True if checksums in WAL are big-endian */
  u16 szPage;                     /* Database page size in bytes. 1==64K */
  u32 mxFrame;                    /* Index of last valid frame in the WAL */
  u32 nPage;                      /* Size of database in pages */
  u32 aFrameCksum[2];             /* Checksum of last frame in log */
  u32 aSalt[2];                   /* Two salt values copied from WAL header */
  u32 aCksum[2];                  /* Checksum over all prior fields */
};
````

注释说明 WAL 恢复时若版本不等于 `WAL_MAX_VERSION`（3007000）则返回 `SQLITE_CANTOPEN`；读到的 wal-index 头若版本不等于 `WALINDEX_MAX_VERSION`（同为 3007000）也不得开启读事务。锁字节布局为 `WAL_WRITE_LOCK=0`、`WAL_ALL_BUT_WRITE=1` 与 `WAL_CKPT_LOCK=1`、`WAL_RECOVER_LOCK=2`、`WAL_READ_LOCK(I)=3+I`，读锁数 `WAL_NREADER=SQLITE_SHM_NLOCK-3`，默认共享内存锁 8 字节时读锁为 5。wal-index 头由两份 `WalIndexHdr` 副本加一份 `WalCkptInfo` 组成，锁字节从偏移 120 开始，总头 136 字节。`WalIndexHdr` 含版本、change 计数、初始化标志、校验和端序标志、页大小编码（1 表示 64K）、`mxFrame`、`nPage`、上一帧校验和、salt 与头部校验和。

### 13. nBackfill、aReadMark 与检查点/读者协作规则

原文件 `src/wal.c` L335-382：
````text
/*
** A copy of the following object occurs in the wal-index immediately
** following the second copy of the WalIndexHdr.  This object stores
** information used by checkpoint.
**
** nBackfill is the number of frames in the WAL that have been written
** back into the database. (We call the act of moving content from WAL to
** database "backfilling".)  The nBackfill number is never greater than
** WalIndexHdr.mxFrame.  nBackfill can only be increased by threads
** holding the WAL_CKPT_LOCK lock (which includes a recovery thread).
** However, a WAL_WRITE_LOCK thread can move the value of nBackfill from
** mxFrame back to zero when the WAL is reset.
**
** nBackfillAttempted is the largest value of nBackfill that a checkpoint
** has attempted to achieve.  Normally nBackfill==nBackfillAtempted, however
** the nBackfillAttempted is set before any backfilling is done and the
** nBackfill is only set after all backfilling completes.  So if a checkpoint
** crashes, nBackfillAttempted might be larger than nBackfill.  The
** WalIndexHdr.mxFrame must never be less than nBackfillAttempted.
**
** The aLock[] field is a set of bytes used for locking.  These bytes should
** never be read or written.
**
** There is one entry in aReadMark[] for each reader lock.  If a reader
** holds read-lock K, then the value in aReadMark[K] is no greater than
** the mxFrame for that reader.  The value READMARK_NOT_USED (0xffffffff)
** for any aReadMark[] means that entry is unused.  aReadMark[0] is
** a special case; its value is never used and it exists as a place-holder
** to avoid having to offset aReadMark[] indexes by one.  Readers holding
** WAL_READ_LOCK(0) always ignore the entire WAL and read all content
** directly from the database.
**
** The value of aReadMark[K] may only be changed by a thread that
** is holding an exclusive lock on WAL_READ_LOCK(K).  Thus, the value of
** aReadMark[K] cannot changed while there is a reader is using that mark
** since the reader will be holding a shared lock on WAL_READ_LOCK(K).
**
** The checkpointer may only transfer frames from WAL to database where
** the frame numbers are less than or equal to every aReadMark[] that is
** in use (that is, every aReadMark[j] for which there is a corresponding
** WAL_READ_LOCK(j)).  New readers (usually) pick the aReadMark[] with the
** largest value and will increase an unused aReadMark[] to mxFrame if there
** is not already an aReadMark[] equal to mxFrame.  The exception to the
** previous sentence is when nBackfill equals mxFrame (meaning that everything
** in the WAL has been backfilled into the database) then new readers
** will choose aReadMark[0] which has value 0 and hence such reader will
** get all their all content directly from the database file and ignore
** the WAL.
````

注释定义 `nBackfill` 为已回填到数据库的 WAL 帧数，永不超过 `mxFrame`，只能被持有 `WAL_CKPT_LOCK` 的线程增加，但持有 `WAL_WRITE_LOCK` 的线程在重置 WAL 时可把它从 `mxFrame` 归零；`nBackfillAttempted` 在回填开始前设置，崩溃时可能大于 `nBackfill`，且 `mxFrame` 不得小于它。`aLock[]` 是锁字节不应被当数据读写；`aReadMark[K]` 对应读锁 K 的最大帧号，`READMARK_NOT_USED` 表示未使用，`aReadMark[0]` 固定为 0 占位且持有 READ_LOCK(0) 的读者完全忽略 WAL、直接读数据库。读者独占修改自己的 mark，检查点只能回填不大于所有在用 mark 的帧；新读者通常选择最大 mark 或把未用 mark 提升到 `mxFrame`，当 `nBackfill==mxFrame` 时新读者选 mark 0 直接读库。

### 14. WAL 帧头与日志头常量、魔数端序标志

原文件 `src/wal.c` L468-491：
````text
/* A block of WALINDEX_LOCK_RESERVED bytes beginning at
** WALINDEX_LOCK_OFFSET is reserved for locks. Since some systems
** only support mandatory file-locks, we do not read or write data
** from the region of the file on which locks are applied.
*/
#define WALINDEX_LOCK_OFFSET (sizeof(WalIndexHdr)*2+offsetof(WalCkptInfo,aLock))
#define WALINDEX_HDR_SIZE    (sizeof(WalIndexHdr)*2+sizeof(WalCkptInfo))

/* Size of header before each frame in wal */
#define WAL_FRAME_HDRSIZE 24

/* Size of write ahead log header, including checksum. */
#define WAL_HDRSIZE 32

/* WAL magic value. Either this value, or the same value with the least
** significant bit also set (WAL_MAGIC | 0x00000001) is stored in 32-bit
** big-endian format in the first 4 bytes of a WAL file.
**
** If the LSB is set, then the checksums for each frame within the WAL
** file are calculated by treating all data as an array of 32-bit
** big-endian words. Otherwise, they are calculated by interpreting
** all data as 32-bit little-endian words.
*/
#define WAL_MAGIC 0x377f0682
````

`WALINDEX_LOCK_OFFSET` 由两份 `WalIndexHdr` 加 `WalCkptInfo` 内 `aLock` 偏移计算，`WALINDEX_HDR_SIZE` 为头部总长；注释说明锁区因部分系统只支持强制锁而不读出也不写入。`WAL_FRAME_HDRSIZE` 为 24 字节，`WAL_HDRSIZE` 为 32 字节；`WAL_MAGIC` 为 0x377f0682，以 32 位大端写入 WAL 前四字节，若最低位另置 1（`WAL_MAGIC|1`）表示每帧校验和按 32 位大端字计算，否则按小端字计算。偏移与端序标志是手工解析 WAL 头、帧链与校验和时的最基础常量；版本号和 salt 校验都建立在这些偏移之上。

### 15. walDecodeFrame 的 salt、页号、校验和验证

原文件 `src/wal.c` L1032-1085：
````text
static int walDecodeFrame(
  Wal *pWal,                      /* The write-ahead log */
  u32 *piPage,                    /* OUT: Database page number for frame */
  u32 *pnTruncate,                /* OUT: New db size (or 0 if not commit) */
  u8 *aData,                      /* Pointer to page data (for checksum) */
  u8 *aFrame                      /* Frame data */
){
  int nativeCksum;                /* True for native byte-order checksums */
  u32 *aCksum = pWal->hdr.aFrameCksum;
  u32 pgno;                       /* Page number of the frame */
  assert( WAL_FRAME_HDRSIZE==24 );

  /* A frame is only valid if the salt values in the frame-header
  ** match the salt values in the wal-header.
  */
  if( memcmp(&pWal->hdr.aSalt, &aFrame[8], 8)!=0 ){
    return 0;
  }

  /* A frame is only valid if the page number is greater than zero.
  */
  pgno = sqlite3Get4byte(&aFrame[0]);
  if( pgno==0 ){
    return 0;
  }

  /* Need a valid page size
  */
  if( !pWal->szPage ){
    return 0;
  }

  /* A frame is only valid if a checksum of the WAL header,
  ** all prior frames, the first 16 bytes of this frame-header,
  ** and the frame-data matches the checksum in the last 8
  ** bytes of this frame-header.
  */
  nativeCksum = (pWal->hdr.bigEndCksum==SQLITE_BIGENDIAN);
  walChecksumBytes(nativeCksum, aFrame, 8, aCksum, aCksum);
  walChecksumBytes(nativeCksum, aData, pWal->szPage, aCksum, aCksum);
  if( aCksum[0]!=sqlite3Get4byte(&aFrame[16])
   || aCksum[1]!=sqlite3Get4byte(&aFrame[20])
  ){
    /* Checksum failed. */
    return 0;
  }

  /* If we reach this point, the frame is valid.  Return the page number
  ** and the new database size.
  */
  *piPage = pgno;
  *pnTruncate = sqlite3Get4byte(&aFrame[4]);
  return 1;
}
````

`walDecodeFrame()` 依次做三类有效性检查：帧头偏移 8 的 8 字节 salt 必须与 WAL 头的 salt 相同；帧头前 4 字节页号必须大于 0；`pWal->szPage` 必须已确定。随后按 `bigEndCksum==SQLITE_BIGENDIAN` 判断是否使用本机端序的校验函数，把前 8 字节帧头（页号与提交大小字段）和整页数据依次喂给链式 `walChecksumBytes()`，再与帧头偏移 16 和 20 处的两个校验和比较，任一不符即返回 0 表示该帧无效。全部通过才输出页号与 `nTruncate`（非零表示提交帧）并返回 1。恢复循环遇到首帧无效即停止，这相当于 WAL 尾部截断边界。

### 16. walIndexRecover 的头部解析：魔数、页大小、校验和与版本

原文件 `src/wal.c` L1422-1512：
````text
static int walIndexRecover(Wal *pWal){
  int rc;                         /* Return Code */
  i64 nSize;                      /* Size of log file */
  u32 aFrameCksum[2] = {0, 0};
  int iLock;                      /* Lock offset to lock for checkpoint */

  /* Obtain an exclusive lock on all byte in the locking range not already
  ** locked by the caller. The caller is guaranteed to have locked the
  ** WAL_WRITE_LOCK byte, and may have also locked the WAL_CKPT_LOCK byte.
  ** If successful, the same bytes that are locked here are unlocked before
  ** this function returns.
  */
  assert( pWal->ckptLock==1 || pWal->ckptLock==0 );
  assert( WAL_ALL_BUT_WRITE==WAL_WRITE_LOCK+1 );
  assert( WAL_CKPT_LOCK==WAL_ALL_BUT_WRITE );
  assert( pWal->writeLock );
  iLock = WAL_ALL_BUT_WRITE + pWal->ckptLock;
  rc = walLockExclusive(pWal, iLock, WAL_READ_LOCK(0)-iLock);
  if( rc ){
    return rc;
  }

  WALTRACE(("WAL%p: recovery begin...\n", pWal));

  memset(&pWal->hdr, 0, sizeof(WalIndexHdr));

  rc = sqlite3OsFileSize(pWal->pWalFd, &nSize);
  if( rc!=SQLITE_OK ){
    goto recovery_error;
  }

  if( nSize>WAL_HDRSIZE ){
    u8 aBuf[WAL_HDRSIZE];         /* Buffer to load WAL header into */
    u32 *aPrivate = 0;            /* Heap copy of *-shm hash being populated */
    u8 *aFrame = 0;               /* Malloc'd buffer to load entire frame */
    int szFrame;                  /* Number of bytes in buffer aFrame[] */
    u8 *aData;                    /* Pointer to data part of aFrame buffer */
    int szPage;                   /* Page size according to the log */
    u32 magic;                    /* Magic value read from WAL header */
    u32 version;                  /* Magic value read from WAL header */
    int isValid;                  /* True if this frame is valid */
    u32 iPg;                      /* Current 32KB wal-index page */
    u32 iLastFrame;               /* Last frame in wal, based on nSize alone */

    /* Read in the WAL header. */
    rc = sqlite3OsRead(pWal->pWalFd, aBuf, WAL_HDRSIZE, 0);
    if( rc!=SQLITE_OK ){
      goto recovery_error;
    }

    /* If the database page size is not a power of two, or is greater than
    ** SQLITE_MAX_PAGE_SIZE, conclude that the WAL file contains no valid
    ** data. Similarly, if the 'magic' value is invalid, ignore the whole
    ** WAL file.
    */
    magic = sqlite3Get4byte(&aBuf[0]);
    szPage = sqlite3Get4byte(&aBuf[8]);
    if( (magic&0xFFFFFFFE)!=WAL_MAGIC
     || szPage&(szPage-1)
     || szPage>SQLITE_MAX_PAGE_SIZE
     || szPage<512
    ){
      goto finished;
    }
    pWal->hdr.bigEndCksum = (u8)(magic&0x00000001);
    pWal->szPage = szPage;
    pWal->nCkpt = sqlite3Get4byte(&aBuf[12]);
    memcpy(&pWal->hdr.aSalt, &aBuf[16], 8);

    /* Verify that the WAL header checksum is correct */
    walChecksumBytes(pWal->hdr.bigEndCksum==SQLITE_BIGENDIAN,
        aBuf, WAL_HDRSIZE-2*4, 0, pWal->hdr.aFrameCksum
    );
    if( pWal->hdr.aFrameCksum[0]!=sqlite3Get4byte(&aBuf[24])
     || pWal->hdr.aFrameCksum[1]!=sqlite3Get4byte(&aBuf[28])
    ){
      goto finished;
    }

    /* If the WAL contains no committed frames, the frame checksum chain
    ** starts from the checksum of the WAL header. */
    aFrameCksum[0] = pWal->hdr.aFrameCksum[0];
    aFrameCksum[1] = pWal->hdr.aFrameCksum[1];

    /* Verify that the version number on the WAL format is one that
    ** are able to understand */
    version = sqlite3Get4byte(&aBuf[4]);
    if( version!=WAL_MAX_VERSION ){
      rc = SQLITE_CANTOPEN_BKPT;
      goto finished;
    }
````

`walIndexRecover()` 假定调用者已持 `WAL_WRITE_LOCK`，再独占锁定其余锁字节直到 `WAL_READ_LOCK(0)` 之前；随后清空内存头并读取 WAL 文件大小，只有大于 32 字节才解析。读入 32 字节头后检查：`magic&0xFFFFFFFE == WAL_MAGIC`；页大小是 2 的幂、在 512 到 `SQLITE_MAX_PAGE_SIZE` 之间，否则跳 `finished` 忽略整个 WAL 内容（不视为致命错误）；记录端序标志、页大小、检查点序列与 salt；对头部前 24 字节计算校验和并与偏移 24/28 的两字比较，不符也跳 `finished`；接着把该头部校验和作为帧校验链初值；WAL 格式版本必须等于 3007000，否则设置 `SQLITE_CANTOPEN` 并退出恢复；最后分配一帧缓冲。

### 17. 恢复帧循环：逐帧追加与提交帧更新 mxFrame/nPage

原文件 `src/wal.c` L1545-1598：
````text
        /* Read and decode the next log frame. */
        rc = sqlite3OsRead(pWal->pWalFd, aFrame, szFrame, iOffset);
        if( rc!=SQLITE_OK ) break;
        isValid = walDecodeFrame(pWal, &pgno, &nTruncate, aData, aFrame);
        if( !isValid ) break;
        rc = walIndexAppend(pWal, iFrame, pgno);
        if( NEVER(rc!=SQLITE_OK) ) break;

        /* If nTruncate is non-zero, this is a commit record. */
        if( nTruncate ){
          pWal->hdr.mxFrame = iFrame;
          pWal->hdr.nPage = nTruncate;
          pWal->hdr.szPage = (u16)((szPage&0xff00) | (szPage>>16));
          testcase( szPage<=32768 );
          testcase( szPage>=65536 );
          aFrameCksum[0] = pWal->hdr.aFrameCksum[0];
          aFrameCksum[1] = pWal->hdr.aFrameCksum[1];
        }
      }
      pWal->apWiData[iPg] = aShare;
      SEH_SET_ON_ERROR(0,0);
      nHdr = (iPg==0 ? WALINDEX_HDR_SIZE : 0);
      nHdr32 = nHdr / sizeof(u32);
#ifndef SQLITE_SAFER_WALINDEX_RECOVERY
      /* Memcpy() should work fine here, on all reasonable implementations.
      ** Technically, memcpy() might change the destination to some
      ** intermediate value before setting to the final value, and that might
      ** cause a concurrent reader to malfunction.  Memcpy() is allowed to
      ** do that, according to the spec, but no memcpy() implementation that
      ** we know of actually does that, which is why we say that memcpy()
      ** is safe for this.  Memcpy() is certainly a lot faster.
      */
      memcpy(&aShare[nHdr32], &aPrivate[nHdr32], WALINDEX_PGSZ-nHdr);
#else
      /* In the event that some platform is found for which memcpy()
      ** changes the destination to some intermediate value before
      ** setting the final value, this alternative copy routine is
      ** provided.
      */
      {
        int i;
        for(i=nHdr32; i<WALINDEX_PGSZ/sizeof(u32); i++){
          if( aShare[i]!=aPrivate[i] ){
            /* Atomic memory operations are not required here because if
            ** the value needs to be changed, that means it is not being
            ** accessed concurrently. */
            aShare[i] = aPrivate[i];
          }
        }
      }
#endif
      SEH_INJECT_FAULT;
      if( iFrame<=iLast ) break;
    }
````

循环按帧偏移读入整帧，调用 `walDecodeFrame()` 解码；无效帧立即 break，因此后续帧不被信任。有效帧则调用 `walIndexAppend()` 把页号写入 wal-index；若 `nTruncate` 非零说明这是提交帧，就更新 `pWal->hdr.mxFrame` 为当前帧号、`nPage` 为提交的数据库页数，并把页大小编码进 `szPage` 字段（高位与右移 16 位组合，兼容 64K 记法），同时把当前帧校验和保存为头部的 `aFrameCksum`。达到文件末尾后把私有哈希页复制到共享内存（未定义 `SQLITE_SAFER_WALINDEX_RECOVERY` 时用 `memcpy`，否则逐字复制以规避并发可见中间值），并注入测试故障。未提交的尾部帧不会推进 `mxFrame`。

### 18. 恢复完成：写回头部、重置检查点信息与恢复事件日志

原文件 `src/wal.c` L1604-1645：
````text
finished:
  if( rc==SQLITE_OK ){
    volatile WalCkptInfo *pInfo;
    int i;
    pWal->hdr.aFrameCksum[0] = aFrameCksum[0];
    pWal->hdr.aFrameCksum[1] = aFrameCksum[1];
    walIndexWriteHdr(pWal);

    /* Reset the checkpoint-header. This is safe because this thread is
    ** currently holding locks that exclude all other writers and
    ** checkpointers. Then set the values of read-mark slots 1 through N.
    */
    pInfo = walCkptInfo(pWal);
    pInfo->nBackfill = 0;
    pInfo->nBackfillAttempted = pWal->hdr.mxFrame;
    pInfo->aReadMark[0] = 0;
    for(i=1; i<WAL_NREADER; i++){
      rc = walLockExclusive(pWal, WAL_READ_LOCK(i), 1);
      if( rc==SQLITE_OK ){
        if( i==1 && pWal->hdr.mxFrame ){
          pInfo->aReadMark[i] = pWal->hdr.mxFrame;
        }else{
          pInfo->aReadMark[i] = READMARK_NOT_USED;
        }
        SEH_INJECT_FAULT;
        walUnlockExclusive(pWal, WAL_READ_LOCK(i), 1);
      }else if( rc!=SQLITE_BUSY ){
        goto recovery_error;
      }
    }

    /* If more than one frame was recovered from the log file, report an
    ** event via sqlite3_log(). This is to help with identifying performance
    ** problems caused by applications routinely shutting down without
    ** checkpointing the log file.
    */
    if( pWal->hdr.nPage ){
      sqlite3_log(SQLITE_NOTICE_RECOVER_WAL,
          "recovered %d frames from WAL file %s",
          pWal->hdr.mxFrame, pWal->zWalName
      );
    }
````

恢复成功走到 `finished` 后，把最终帧校验和写入内存头并调用 `walIndexWriteHdr()`；随后取得 `WalCkptInfo`，把 `nBackfill` 清零、`nBackfillAttempted` 设为 `mxFrame`、`aReadMark[0]` 置 0。对读锁槽 1 到 `WAL_NREADER-1` 逐个尝试独占锁：槽 1 在存在已提交帧时把 mark 设为 `mxFrame`，其余槽设为 `READMARK_NOT_USED`，随后立即解锁；若锁返回非 BUSY 错误则进入恢复错误路径。若恢复出 `nPage` 非零，通过 `sqlite3_log()` 以 `SQLITE_NOTICE_RECOVER_WAL` 记录事件文本 `recovered %d frames from WAL file %s`，这是识别“应用未做检查点即关闭”导致恢复开销的直接日志点。

## 四、序列化、在线备份与平台超时锁

### 19. sqlite3_serialize 对内存库与文件库的导出路径

原文件 `src/memdb.c` L751-842：
````text
unsigned char *sqlite3_serialize(
  sqlite3 *db,              /* The database connection */
  const char *zSchema,      /* Which database within the connection */
  sqlite3_int64 *piSize,    /* Write size here, if not NULL */
  unsigned int mFlags       /* Maybe SQLITE_SERIALIZE_NOCOPY */
){
  MemFile *p;
  int iDb;
  Btree *pBt;
  sqlite3_int64 sz;
  int szPage = 0;
  sqlite3_stmt *pStmt = 0;
  unsigned char *pOut = 0;
  char *zSql;
  int rc;

#ifdef SQLITE_ENABLE_API_ARMOR
  if( !sqlite3SafetyCheckOk(db) ){
    (void)SQLITE_MISUSE_BKPT;
    return 0;
  }
#endif
  sqlite3_mutex_enter(db->mutex);

  if( zSchema==0 ) zSchema = db->aDb[0].zDbSName;
  p = memdbFromDbSchema(db, zSchema);
  iDb = sqlite3FindDbName(db, zSchema);
  if( piSize ) *piSize = -1;
  if( iDb<0 ) goto serialize_out;
  if( p ){
    MemStore *pStore = p->pStore;
    assert( pStore->pMutex==0 );
    if( piSize ) *piSize = pStore->sz;
    if( mFlags & SQLITE_SERIALIZE_NOCOPY ){
      pOut = pStore->aData;
    }else{
      pOut = sqlite3_malloc64( pStore->sz );
      if( pOut ) memcpy(pOut, pStore->aData, pStore->sz);
    }
    goto serialize_out;
  }
  pBt = db->aDb[iDb].pBt;
  if( pBt==0 ) goto serialize_out;
  szPage = sqlite3BtreeGetPageSize(pBt);
  zSql = sqlite3_mprintf("PRAGMA \"%w\".page_count", zSchema);
  rc = zSql ? sqlite3_prepare_v2(db, zSql, -1, &pStmt, 0) : SQLITE_NOMEM;
  sqlite3_free(zSql);
  if( rc ) goto serialize_out;
  rc = sqlite3_step(pStmt);
  if( rc==SQLITE_ROW ){
    sz = sqlite3_column_int64(pStmt, 0)*szPage;
    if( sz==0 ){
      sqlite3_reset(pStmt);
      sqlite3_exec(db, "BEGIN IMMEDIATE; COMMIT;", 0, 0, 0);
      rc = sqlite3_step(pStmt);
      if( rc==SQLITE_ROW ){
        sz = sqlite3_column_int64(pStmt, 0)*szPage;
      }
    }
    if( piSize ) *piSize = sz;
    if( mFlags & SQLITE_SERIALIZE_NOCOPY ){
      pOut = 0;
    }else{
      pOut = sqlite3_malloc64( sz );
      if( pOut ){
        int nPage = sqlite3_column_int(pStmt, 0);
        Pager *pPager = sqlite3BtreePager(pBt);
        int pgno;
        for(pgno=1; pgno<=nPage; pgno++){
          DbPage *pPage = 0;
          unsigned char *pTo = pOut + szPage*(sqlite3_int64)(pgno-1);
          rc = sqlite3PagerGet(pPager, pgno, (DbPage**)&pPage, 0);
          if( rc==SQLITE_OK ){
            memcpy(pTo, sqlite3PagerGetData(pPage), szPage);
          }else if( pgno==PENDING_BYTE/szPage+1 ){
            memset(pTo, 0, szPage);
          }else{
            sqlite3_free(pOut);
            pOut = 0;
            nPage = 0;            
          }
          sqlite3PagerUnref(pPage);       
        }
      }
    }
  }
  sqlite3_finalize(pStmt);

 serialize_out:
  sqlite3_mutex_leave(db->mutex);
  return pOut;
}
````

`sqlite3_serialize()` 在 API 装甲开启时先做连接安全检查，获取互斥后确定 schema（缺省 main），并把 `*piSize` 初始化为 -1。若是 memdb，直接取 `MemStore`：大小写入 `piSize`，带 `SQLITE_SERIALIZE_NOCOPY` 时返回内部缓冲指针，否则分配并复制。若是普通库：通过 `PRAGMA schema.page_count` 查询页数乘页大小；当页数为 0 时执行 `BEGIN IMMEDIATE; COMMIT;` 强制建立第 1 页后再查；`NOCOPY` 对普通库返回空指针；否则逐页调用 `sqlite3PagerGet()` 复制到连续缓冲，遇到锁字节所在页读取失败时以全零页填充，其它失败则释放缓冲并返回空。函数在退出前释放互斥并返回缓冲。

### 20. sqlite3_deserialize 的 API 装甲、ATTACH 重开与标志接管

原文件 `src/memdb.c` L844-916：
````text
/* Convert zSchema to a MemDB and initialize its content.
*/
int sqlite3_deserialize(
  sqlite3 *db,            /* The database connection */
  const char *zSchema,    /* Which DB to reopen with the deserialization */
  unsigned char *pData,   /* The serialized database content */
  sqlite3_int64 szDb,     /* Number bytes in the deserialization */
  sqlite3_int64 szBuf,    /* Total size of buffer pData[] */
  unsigned mFlags         /* Zero or more SQLITE_DESERIALIZE_* flags */
){
  MemFile *p;
  char *zSql;
  sqlite3_stmt *pStmt = 0;
  int rc;
  int iDb;

#ifdef SQLITE_ENABLE_API_ARMOR
  if( !sqlite3SafetyCheckOk(db) ){
    return SQLITE_MISUSE_BKPT;
  }
  if( szDb<0 ) return SQLITE_MISUSE_BKPT;
  if( szBuf<0 ) return SQLITE_MISUSE_BKPT;
  if( szBuf<szDb ) return SQLITE_MISUSE_BKPT;
#endif

  sqlite3_mutex_enter(db->mutex);
  if( zSchema==0 ) zSchema = db->aDb[0].zDbSName;
  iDb = sqlite3FindDbName(db, zSchema);
  testcase( iDb==1 );
  if( iDb<2 && iDb!=0 ){
    rc = SQLITE_ERROR;
    goto end_deserialize;
  }
  zSql = sqlite3_mprintf("ATTACH x AS %Q", zSchema);
  if( zSql==0 ){
    rc = SQLITE_NOMEM;
  }else{
    rc = sqlite3_prepare_v2(db, zSql, -1, &pStmt, 0);
    sqlite3_free(zSql);
  }
  if( rc ) goto end_deserialize;
  db->init.iDb = (u8)iDb;
  db->init.reopenMemdb = 1;
  sqlite3_step(pStmt);
  db->init.reopenMemdb = 0;
  rc = sqlite3_finalize(pStmt);
  if( rc!=SQLITE_OK ){
    goto end_deserialize;
  }
  p = memdbFromDbSchema(db, zSchema);
  if( p==0 ){
    rc = SQLITE_ERROR;
  }else{
    MemStore *pStore = p->pStore;
    pStore->aData = pData;
    pData = 0;
    pStore->sz = szDb;
    pStore->szAlloc = szBuf;
    pStore->szMax = szBuf;
    if( pStore->szMax<sqlite3GlobalConfig.mxMemdbSize ){
      pStore->szMax = sqlite3GlobalConfig.mxMemdbSize;
    }
    pStore->mFlags = mFlags;
    rc = SQLITE_OK;
  }

end_deserialize:
  if( pData && (mFlags & SQLITE_DESERIALIZE_FREEONCLOSE)!=0 ){
    sqlite3_free(pData);
  }
  sqlite3_mutex_leave(db->mutex);
  return rc;
}
````

`sqlite3_deserialize()` 在开启 API 装甲时检查连接有效、`szDb` 与 `szBuf` 非负且 `szBuf>=szDb`，否则返回 `SQLITE_MISUSE`。它取 schema 后拒绝索引为 1 的 TEMP 库，只允许 main 或已附加库；随后用 `ATTACH x AS schema` 并设置 `db->init.reopenMemdb=1` 触发以 memdb 方式重新打开目标 schema。成功后把 `MemStore` 的 `aData` 直接指向调用者缓冲，清零局部 `pData` 所有权，写入 `szDb`、`szAlloc=szBuf`、`szMax=szBuf`（若小于全局 `mxMemdbSize` 则提升到该值）以及 `mFlags`。失败路径若缓冲带 `SQLITE_DESERIALIZE_FREEONCLOSE` 则释放；调用者可用 `RESIZEABLE` 与 `READONLY` 标志控制后续内存库行为。

### 21. sqlite3_backup_step 的锁顺序、页大小与逐页复制

原文件 `src/backup.c` L327-430：
````text
int sqlite3_backup_step(sqlite3_backup *p, int nPage){
  int rc;
  int destMode = 0;   /* Destination journal mode */
  int pgszSrc = 0;    /* Source page size */
  int pgszDest = 0;   /* Destination page size */

#ifdef SQLITE_ENABLE_API_ARMOR
  if( p==0 ) return SQLITE_MISUSE_BKPT;
#endif
  sqlite3_mutex_enter(p->pSrcDb->mutex);
  sqlite3BtreeEnter(p->pSrc);
  if( p->pDestDb ){
    sqlite3_mutex_enter(p->pDestDb->mutex);
  }

  rc = p->rc;
  if( !isFatalError(rc) ){
    Pager * const pSrcPager = sqlite3BtreePager(p->pSrc);     /* Source pager */
    Btree * pDest = 0;                                        /* Dest btree */
    Pager * pDestPager = 0;                                   /* Dest pager */
    int ii;                            /* Iterator variable */
    int nSrcPage = -1;                 /* Size of source db in pages */
    int bCloseTrans = 0;               /* True if src db requires unlocking */

    /* If the source pager is currently in a write-transaction, return
    ** SQLITE_BUSY immediately.
    */
    if( p->pDestDb && p->pSrc->pBt->inTransaction==TRANS_WRITE ){
      rc = SQLITE_BUSY;
    }else{
      rc = SQLITE_OK;
    }


    /* If there is no open read-transaction on the source database, open
    ** one now. If a transaction is opened here, then it will be closed
    ** before this function exits.
    */
    if( rc==SQLITE_OK && SQLITE_TXN_NONE==sqlite3BtreeTxnState(p->pSrc) ){
      rc = sqlite3BtreeBeginTrans(p->pSrc, 0, 0);
      bCloseTrans = 1;
    }

    /* Locate the destination btree and pager. */
    if( (pDest = p->pDest)==0 ){
      pDest = findBtree(p->pDestDb, p->pDestDb, p->zDestDb);
    }
    if( pDest==0 ){
      rc = SQLITE_ERROR;
    }else{
      pDestPager = sqlite3BtreePager(pDest);
    }

    /* If the destination database has not yet been locked (i.e. if this
    ** is the first call to backup_step() for the current backup operation),
    ** try to set its page size to the same as the source database. This
    ** is especially important on ZipVFS systems, as in that case it is
    ** not possible to create a database file that uses one page size by
    ** writing to it with another.  */
    if( p->bDestLocked==0 && rc==SQLITE_OK 
     && setDestPgsz(pDest, p->pSrc)==SQLITE_NOMEM
    ){
      rc = SQLITE_NOMEM;
    }

    /* Lock the destination database, if it is not locked already. */
    if( SQLITE_OK==rc && p->bDestLocked==0
     && SQLITE_OK==(rc = sqlite3BtreeBeginTrans(pDest, 2,
                                                (int*)&p->iDestSchema)) 
    ){
      p->bDestLocked = 1;
      p->pDest = pDest;
    }

    /* Do not allow backup if the destination database is in WAL mode
    ** and the page sizes are different between source and destination */
    if( rc==SQLITE_OK ){
      pgszSrc = sqlite3BtreeGetPageSize(p->pSrc);
      pgszDest = sqlite3BtreeGetPageSize(p->pDest);
      destMode = sqlite3PagerGetJournalMode(sqlite3BtreePager(p->pDest));
      if( (destMode==PAGER_JOURNALMODE_WAL || sqlite3PagerIsMemdb(pDestPager))
        && pgszSrc!=pgszDest 
      ){
        rc = SQLITE_READONLY;
      }
    }
  
    /* Now that there is a read-lock on the source database, query the
    ** source pager for the number of pages in the database.
    */
    nSrcPage = (int)sqlite3BtreeLastPage(p->pSrc);
    assert( nSrcPage>=0 );
    for(ii=0; (nPage<0 || ii<nPage) && p->iNext<=(Pgno)nSrcPage && !rc; ii++){
      const Pgno iSrcPg = p->iNext;                 /* Source page number */
      if( iSrcPg!=PENDING_BYTE_PAGE(p->pSrc->pBt) ){
        DbPage *pSrcPg;                             /* Source page object */
        rc = sqlite3PagerGet(pSrcPager, iSrcPg, &pSrcPg,PAGER_GET_READONLY);
        if( rc==SQLITE_OK ){
          rc = backupOnePage(p, iSrcPg, sqlite3PagerGetData(pSrcPg), 0);
          sqlite3PagerUnref(pSrcPg);
        }
      }
      p->iNext++;
    }
````

`sqlite3_backup_step()` 先按源库、源 B-tree、目标库连接顺序加锁。若源库正处于写事务且存在目标连接，立即返回 `SQLITE_BUSY`；源库无事务时打开读事务并在退出前关闭。随后定位目标 b-tree，首次调用时尝试把目标页大小设为源库页大小，并以写事务方式锁定目标（`sqlite3BtreeBeginTrans(pDest, 2)`），记录目标 schema 版本。若目标处于 WAL 模式或是 memdb 且源/目标页大小不同，返回 `SQLITE_READONLY`。之后取源库总页数，按步数上限循环读取源页并调用 `backupOnePage()`，跳过 `PENDING_BYTE_PAGE` 锁字节页；完成后更新 `nPagecount`、`nRemaining`，超过末页时置 `SQLITE_DONE` 并把备份对象挂到目标连接。

### 22. 备份完成时的目标模式版本更新与截断起点

原文件 `src/backup.c` L431-475：
````text
    if( rc==SQLITE_OK ){
      p->nPagecount = nSrcPage;
      p->nRemaining = nSrcPage+1-p->iNext;
      if( p->iNext>(Pgno)nSrcPage ){
        rc = SQLITE_DONE;
      }else if( !p->isAttached ){
        attachBackupObject(p);
      }
    }
  
    /* Update the schema version field in the destination database. This
    ** is to make sure that the schema-version really does change in
    ** the case where the source and destination databases have the
    ** same schema version.
    */
    if( rc==SQLITE_DONE ){
      if( nSrcPage==0 ){
        rc = sqlite3BtreeNewDb(p->pDest);
        nSrcPage = 1;
      }
      if( rc==SQLITE_OK || rc==SQLITE_DONE ){
        rc = sqlite3BtreeUpdateMeta(p->pDest,1,p->iDestSchema+1);
      }
      if( rc==SQLITE_OK ){
        if( p->pDestDb ){
          sqlite3ResetAllSchemasOfConnection(p->pDestDb);
        }
        if( destMode==PAGER_JOURNALMODE_WAL ){
          rc = sqlite3BtreeSetVersion(p->pDest, 2);
        }
      }
      if( rc==SQLITE_OK ){
        int nDestTruncate;
        /* Set nDestTruncate to the final number of pages in the destination
        ** database. The complication here is that the destination page
        ** size may be different to the source page size. 
        **
        ** If the source page size is smaller than the destination page size, 
        ** round up. In this case the call to sqlite3OsTruncate() below will
        ** fix the size of the file. However it is important to call
        ** sqlite3PagerTruncateImage() here so that any pages in the 
        ** destination file that lie beyond the nDestTruncate page mark are
        ** journalled by PagerCommitPhaseOne() before they are destroyed
        ** by the file truncation.
        */
````

备份达到 `SQLITE_DONE` 后，即使源与目标 schema 版本偶然相同，也会把目标元数据第 1 项写成原目标 schema 版本加一，强制模式版本变化；若源库为空则先调用 `sqlite3BtreeNewDb()` 并把源页数视为 1。随后重置目标连接的 schema，若目标是 WAL 模式则调用 `sqlite3BtreeSetVersion(pDest, 2)`。其后开始计算最终目标页数 `nDestTruncate`，注释特别指出源/目标页大小不同时向上取整，且必须在截断前调用 `sqlite3PagerTruncateImage()`，让位于新页数之后的页面在销毁前被日志记录。该段把备份的完成条件、模式刷新与文件截断副作用连在一起。

### 23. winHandleLockTimeout：LockFileEx 超时与 BUSY 映射

原文件 `src/os_win.c` L1600-1690：
````text
static BOOL winLockFile(
  LPHANDLE phFile,
  DWORD flags,
  DWORD offsetLow,
  DWORD offsetHigh,
  DWORD numBytesLow,
  DWORD numBytesHigh
){
  OVERLAPPED ovlp;
  memset(&ovlp, 0, sizeof(OVERLAPPED));
  ovlp.Offset = offsetLow;
  ovlp.OffsetHigh = offsetHigh;
  return osLockFileEx(*phFile, flags, 0, numBytesLow, numBytesHigh, &ovlp);
}

#ifndef SQLITE_OMIT_WAL
/*
** Lock a region of nByte bytes starting at offset offset of file hFile.
** Take an EXCLUSIVE lock if parameter bExclusive is true, or a SHARED lock
** otherwise. If nMs is greater than zero and the lock cannot be obtained
** immediately, block for that many ms before giving up.
**
** This function returns SQLITE_OK if the lock is obtained successfully. If
** some other process holds the lock, SQLITE_BUSY is returned if nMs==0, or
** SQLITE_BUSY_TIMEOUT otherwise. Or, if an error occurs, SQLITE_IOERR.
*/
static int winHandleLockTimeout(
  HANDLE hFile,
  DWORD offset,
  DWORD nByte,
  int bExcl,
  DWORD nMs
){
  DWORD flags = LOCKFILE_FAIL_IMMEDIATELY | (bExcl?LOCKFILE_EXCLUSIVE_LOCK:0);
  int rc = SQLITE_OK;
  BOOL ret;
  OVERLAPPED ovlp;
  memset(&ovlp, 0, sizeof(OVERLAPPED));
  ovlp.Offset = offset;

#if defined(SQLITE_ENABLE_SETLK_TIMEOUT)
  if( nMs!=0 ){
    flags &= ~LOCKFILE_FAIL_IMMEDIATELY;
  }
  ovlp.hEvent = osCreateEvent(NULL, TRUE, FALSE, NULL);
  if( ovlp.hEvent==NULL ){
    return SQLITE_IOERR_LOCK;
  }
#endif
  ret = osLockFileEx(hFile, flags, 0, nByte, 0, &ovlp);
#if defined(SQLITE_ENABLE_SETLK_TIMEOUT)
  /* If SQLITE_ENABLE_SETLK_TIMEOUT is defined, then the file-handle was
  ** opened with FILE_FLAG_OVERHEAD specified. In this case, the call to
  ** LockFileEx() may fail because the request is still pending. This can
  ** happen even if LOCKFILE_FAIL_IMMEDIATELY was specified.  
  **
  ** If nMs is 0, then LOCKFILE_FAIL_IMMEDIATELY was set in the flags 
  ** passed to LockFileEx(). In this case, if the operation is pending,
  ** block indefinitely until it is finished.
  **
  ** Otherwise, wait for up to nMs ms for the operation to finish. nMs
  ** may be set to INFINITE.
  */
  if( !ret && GetLastError()==ERROR_IO_PENDING ){
    DWORD nDelay = (nMs==0 ? INFINITE : nMs);
    DWORD res = osWaitForSingleObject(ovlp.hEvent, nDelay);
    if( res==WAIT_OBJECT_0 ){
      ret = TRUE;
    }else if( res==WAIT_TIMEOUT ){
#if SQLITE_ENABLE_SETLK_TIMEOUT==1
      rc = SQLITE_BUSY_TIMEOUT;
#else
      rc = SQLITE_BUSY;
#endif
    }else{
      /* Some other error has occurred */
      rc = SQLITE_IOERR_LOCK;
    }

    /* If it is still pending, cancel the LockFileEx() call. */
    osCancelIo(hFile);
  }

  osCloseHandle(ovlp.hEvent);
#endif /* defined(SQLITE_ENABLE_SETLK_TIMEOUT) */

  if( rc==SQLITE_OK && !ret ){
    rc = SQLITE_BUSY;
  }
  return rc;
}
````

`winLockFile()` 用 `OVERLAPPED` 指定 64 位偏移并调用动态加载的 `osLockFileEx()`。`winHandleLockTimeout()` 默认以 `LOCKFILE_FAIL_IMMEDIATELY` 以及可选 `LOCKFILE_EXCLUSIVE_LOCK` 调 `LockFileEx()`；在启用 `SQLITE_ENABLE_SETLK_TIMEOUT` 且超时非零时清除“立即失败”位并创建事件对象，若调用因 `ERROR_IO_PENDING` 未完成，则按 `nMs`（0 表示 `INFINITE`）等待事件：获得到对象视为成功；超时在 `SQLITE_ENABLE_SETLK_TIMEOUT==1` 下返回 `SQLITE_BUSY_TIMEOUT`，否则返回 `SQLITE_BUSY`；其它等待错误返回 `SQLITE_IOERR_LOCK`。之后调用 `osCancelIo()` 取消挂起请求并关闭事件；最终仍未获得锁则返回 `SQLITE_BUSY`。这是 Windows 上忙等与超时错误码差异的静态来源。
