# 拆解注释索引：pgx 协议与参数绑定边界

本目录包含五篇逐段拆解注释，对 pgx 标签 `v5.13.0`（轻量标签，无独立 tag 对象；提交 `1e38d71d74e94fd3b35cbe5b3415109a870d5b91`，提交日期 2026-11-11）的线协议、连接认证、参数绑定、批处理/COPY/连接池与 pgtype 编解码文本做原文节选和导读。五篇共 137 处节选，覆盖 53 个归档文件，全部节选由构建脚本从 `上游原文/pgx-v5.13.0/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读、未安装、未执行、未实测，未运行任何 Go 编译、连接、解码、清洗、COPY、连接池或测试。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-协议帧消息解码与传输追踪注释.md](01-协议帧消息解码与传输追踪注释.md) | 28 | 16 | `pgproto3/authentication_sasl.go` L25-L48（节选 25-48）<br>`pgproto3/backend.go` L118-L256（节选 118-167、169-256）<br>`pgproto3/bind.go` L28-L152（节选 28-110、112-152）<br>`pgproto3/cancel_request.go` L12-L53（节选 12-53）<br>`pgproto3/chunkreader.go` L43-L90（节选 43-90）<br>`pgproto3/command_complete.go` L17-L29（节选 17-29）<br>`pgproto3/data_row.go` L22-L83（节选 22-62、64-83）<br>`pgproto3/error_response.go` L37-L110（节选 37-110）<br>`pgproto3/frontend.go` L64-L455（节选 64-97、99-125、310-337、339-407、412-455）<br>`pgproto3/frontend_test.go` L35-L60（节选 35-60）<br>`pgproto3/fuzz_test.go` L104-L113（节选 104-113）<br>`pgproto3/pgproto3.go` L11-L120（节选 11-24、102-120）<br>`pgproto3/ready_for_query.go` L17-L30（节选 17-30）<br>`pgproto3/row_description.go` L58-L123（节选 58-100、102-123）<br>`pgproto3/startup_message.go` L31-L105（节选 31-70、72-105）<br>`pgproto3/trace.go` L104-L416（节选 104-127、161-186、400-416） |
| [02-连接建立认证与传输安全注释.md](02-连接建立认证与传输安全注释.md) | 28 | 9 | `pgconn/auth_policy_test.go` L70-L226（节选 70-113、182-226）<br>`pgconn/auth_scram.go` L37-L426（节选 37-118、187-231、263-323、352-364、395-426）<br>`pgconn/config.go` L45-L1229（节选 45-68、100-126、148-176、923-952、954-1043、1045-1099、1163-1178、1180-1229）<br>`pgconn/config_allowedkeys_test.go` L10-L63（节选 10-63）<br>`pgconn/errors.go` L130-L257（节选 130-162、243-257）<br>`pgconn/parse_url.go` L10-L65（节选 10-65）<br>`pgconn/pgconn.go` L326-L1234（节选 326-379、411-448、465-512、513-590、597-624、718-758、1158-1234）<br>`pgconn/pgconn_test.go` L158-L196（节选 158-196）<br>`pgconn/require_auth.go` L32-L146（节选 32-146） |
| [03-参数绑定SQL清洗与语句缓存注释.md](03-参数绑定SQL清洗与语句缓存注释.md) | 26 | 10 | `conn.go` L524-L1302（节选 652-709、524-587、810-833、589-636、1038-1060、1283-1302）<br>`extended_query_builder.go` L21-L146（节选 21-88、136-146）<br>`internal/sanitize/sanitize.go` L47-L523（节选 47-113、154-209、223-279、329-356、358-402、467-501、514-523）<br>`internal/sanitize/sanitize_fuzz_test.go` L42-L76（节选 42-76）<br>`internal/sanitize/sanitize_test.go` L113-L160（节选 113-160）<br>`internal/stmtcache/lru_cache.go` L54-L145（节选 54-79、81-122、134-145）<br>`internal/stmtcache/stmtcache.go` L11-L45（节选 11-45）<br>`named_args.go` L12-L282（节选 12-37、172-212、214-282）<br>`pgconn/pgconn_test.go` L1495-L1545（节选 1495-1545）<br>`values.go` L16-L25（节选 16-25） |
| [04-批处理Copy结果集与连接池生命周期注释.md](04-批处理Copy结果集与连接池生命周期注释.md) | 28 | 7 | `batch.go` L62-L646（节选 62-98、118-137、454-496、603-646）<br>`conn.go` L1062-L1249（节选 1062-1094、1181-1249）<br>`copy_from.go` L118-L255（节选 118-160、161-206、217-255）<br>`pgconn/pgconn.go` L1518-L2185（节选 2048-2086、2088-2122、2124-2185、1702-1760、1518-1579、1581-1646）<br>`pgxpool/pool.go` L18-L720（节选 18-26、158-200、275-281、386-478、490-554、556-596、598-625、627-720）<br>`pgxpool/pool_test.go` L1542-L1711（节选 1542-1587、1628-1711）<br>`rows.go` L257-L392（节选 257-312、314-362、376-392） |
| [05-pgtype编解码二进制读取与恶意输入注释.md](05-pgtype编解码二进制读取与恶意输入注释.md) | 27 | 14 | `internal/pgio/read.go` L14-L209（节选 14-28、150-209）<br>`pgtype/array_codec.go` L273-L358（节选 273-316、318-358）<br>`pgtype/array_malformed_test.go` L10-L22（节选 10-22）<br>`pgtype/bytea.go` L192-L237（节选 192-237）<br>`pgtype/convert.go` L7-L24（节选 7-24）<br>`pgtype/doc.go` L145-L153（节选 145-153）<br>`pgtype/fuzz_scan_test.go` L43-L95（节选 43-95）<br>`pgtype/numeric.go` L16-L831（节选 16-36、532-558、674-737、805-831）<br>`pgtype/numeric_malformed_test.go` L12-L58（节选 12-58）<br>`pgtype/pgtype.go` L155-L2032（节选 155-182、199-265、274-298、345-357、1086-1178、1219-1291、1314-1361、2004-2032）<br>`pgtype/pgtype_default.go` L49-L94（节选 49-94）<br>`pgtype/range_codec.go` L244-L324（节选 244-259、261-324）<br>`pgtype/raw_binary_read_test.go` L12-L62（节选 12-62）<br>`pgtype/uuid.go` L211-L247（节选 211-247） |
| 合计 | 137 | 53 | 五篇合计覆盖 53 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在该篇中涉及的最小起行到最大止行，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 53 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本页表格一致。所有行号均相对于归档根目录 `上游原文/pgx-v5.13.0/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| 01 | 第 3、4 章 | `pgproto3` 帧头与长度检查、`chunkReader` 分块读取、`Frontend`/`Backend` 消息分派、`StartupMessage` 的 NUL 注入拒绝、`CancelRequest`、`Bind`/`DataRow`/`RowDescription`/`ErrorResponse`/`CommandComplete`/`ReadyForQuery`/`AuthenticationSASL` 解码边界、trace 默认分支与 Bind 参数打印、分片接收与 `FuzzBind` 测试文本 |
| 02 | 第 4、5、6 章 | `connectOne` 握手与完成判定、`CancelRequest`、`Config` 的 TLS/认证策略字段、`ConnStringAllowedKeys`、`configTLS` 与 `sslmode`/`sslrootcert`、`sslcertmode` 与每连接 TLS 准备、`parse_url` 与 NUL 拒绝、`require_auth`、`ParseConfigError` 与 `redactPW`、SCRAM 交换/迭代上限/签名校验/证书哈希及策略测试 |
| 03 | 第 7、8、9 章 | 五种 `QueryExecMode`、`Exec`/`Query` 分派与参数个数校验、`ExtendedQueryBuilder` 参数格式回退、`convertSimpleArgument`、`SimpleProtocol` 的 `\n;` 拼接与运行前提、`internal/sanitize` 词法状态与引号/美元引号/嵌套注释、`stmtcache` 命名与 LRU 失效、`NamedArgs`/`StrictNamedArgs` 重写、65535 参数测试 |
| 04 | 第 9、10、11、12、15 章 | `pgconn.Batch` 消息序列与 `ExecBatch`、`MultiResultReader` 的 BindComplete 队列对齐、`CopyFrom` 并发读取与 `CopyDone`/`CopyFail`、`copyFrom` 的 PGCOPY 头与 65531 字节分块、高层 `Batch`/`pipelineBatchResults` 关闭契约与错误失效、`Rows.Scan`/`Values` 数量校验与 v5.13.0 修复、`pgxpool` 默认值/参数解析/健康检查/`Acquire` 与 Ping 测试 |
| 05 | 第 13、14 章 | `Map`/`Codec` 与 wrapper 顺序、类型注册与默认映射、`PlanScan`/`PlanEncode`、`driver.Valuer` 回退、typed nil 与 `NullAssignTo`、`bytea`/`numeric`/`array`/`range`/`UUID` 边界、`pgio.Reader` 粘滞错误与 `Count`/`Value`/`Finish`、裸 `binary` 读取守护测试与 fuzzy/malformed 测试文本 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码；[检测映射.md](../检测映射.md) 的 C1～C9 把注释中的错误文本、默认值、长度上限与接口契约转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，只去除行尾 `\r`，其余字符保持原样；因此本地复核时建议直接对 `上游原文/pgx-v5.13.0/` 对应文件取同一 1-based 闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、错误文本、常量值与分支描述都来自固定提交 `1e38d71d74e94fd3b35cbe5b3415109a870d5b91`；阅读 [上游原文/README.md](../上游原文/README.md) 时可对照分组与体量说明，判断某个源文件是否完整归档。归档未包含 `tx.go`、`tracer.go`、`pgxpool/conn.go` 与 `pgtype/zeronull/` 等路径，因此注释与主文只能依据已归档文件描述相关调用点接口，不把未归档文件的行为当作已核对事实。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、9,093 字节，自身 SHA-256 为 `3175df1794adf80308640de51ca604f9ea1d5585cc806d49d8a7875c10da54c4`，首行为 `ad2e971c82a6d7c5044bd03f3d3a7fbee38085a590ffbeb9dc817bdd5e63f418  pgx-v5.13.0/CHANGELOG.md`，末行为 `e12c2fa37a1a3db84d7038cf5002e433b192624ec5a839e1cae8f15efc0aca31  pgx-v5.13.0/values.go`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/pgx-v5.13.0/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 LF 换行，构建脚本只去除行尾 `\r`，若本地文件系统做了换行转换，应先统一换行再比较。
3. 核对节选数量与索引：五篇导语分别声明“节选 28 处”“节选 28 处”“节选 26 处”“节选 28 处”“节选 27 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计行 137 与去重文件数 53 亦应与实际统计一致。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读、未安装、未执行、未实测”声明。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `3175df17…` 与 9,093 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试代码载荷或数据库连接；五篇注释与主文、检测映射中的机制判断均为静态阅读、未安装、未执行、未实测，未运行任何 Go 编译、网络连接、SQL、COPY 或测试。

<!-- kb-navigation:start -->

- [01-协议帧消息解码与传输追踪注释.md](01-协议帧消息解码与传输追踪注释.md)
- [02-连接建立认证与传输安全注释.md](02-连接建立认证与传输安全注释.md)
- [03-参数绑定SQL清洗与语句缓存注释.md](03-参数绑定SQL清洗与语句缓存注释.md)
- [04-批处理Copy结果集与连接池生命周期注释.md](04-批处理Copy结果集与连接池生命周期注释.md)
- [05-pgtype编解码二进制读取与恶意输入注释.md](05-pgtype编解码二进制读取与恶意输入注释.md)

<!-- kb-navigation:end -->
