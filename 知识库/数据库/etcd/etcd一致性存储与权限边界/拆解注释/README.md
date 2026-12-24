# 拆解注释索引：etcd 一致性存储与权限边界

本目录包含五篇逐段拆解注释，对 `etcd-io/etcd` 标签 `v3.7.5`（annotated tag 对象 `798f159bbf658bf556149e6c34105e59568f369a`，解引用提交 `fa584c3d18508839a18415675572391aeacd0646`，提交日期 2026-12-16）的威胁模型与协议契约、鉴权与令牌、gRPC 服务与事务成员、MVCC 与 WAL 一致性、服务入口与 TLS 客户端做原文节选和导读。五篇共 117 处节选，覆盖 39 个归档文件，全部节选由构建脚本从 `上游原文/etcd-v3.7.5/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 etcd、etcdctl、etcdutl、gRPC 工具链或任何依赖，未运行任何服务、测试或探测，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | ---: | ---: | --- |
| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | ---: | ---: | --- |
| [01-协议契约与威胁模型注释.md](01-协议契约与威胁模型注释.md) | 21 | 7 | `LICENSE` L1-L202（节选 1-14、189-202）<br>`README.md` L81-L106（节选 81-106）<br>`THREAT_MODEL.md` L1-L39（节选 1-39）<br>`api/authpb/auth.proto` L1-L36（节选 1-36）<br>`api/etcdserverpb/raft_internal.proto` L10-L85（节选 10-18、20-70、75-85）<br>`api/etcdserverpb/rpc.proto` L14-L1457（节选 14-90、92-161、163-203、279-415、417-432、434-518、602-644、663-687、771-867、1181-1209、1218-1267、1442-1457）<br>`api/mvccpb/kv.proto` L1-L43（节选 1-43） |
| [02-鉴权与令牌校验注释.md](02-鉴权与令牌校验注释.md) | 26 | 8 | `server/auth/jwt.go` L29-L176（节选 29-91、93-125、127-176）<br>`server/auth/options.go` L30-L117（节选 30-94、96-117）<br>`server/auth/range_perm_cache.go` L24-L204（节选 24-71、73-129、162-204）<br>`server/auth/simple_token.go` L17-L246（节选 17-39、42-99、202-246）<br>`server/auth/store.go` L43-L1197（节选 43-77、266-299、301-321、333-394、606-654、808-857、901-935、1013-1054、1086-1157、1159-1197）<br>`server/etcdserver/api/v3rpc/auth.go` L171-L205（节选 171-205）<br>`server/etcdserver/apply/auth.go` L43-L275（节选 43-75、124-189、244-275）<br>`server/etcdserver/server_access_control.go` L19-L65（节选 19-65） |
| [03-gRPC服务与事务成员注释.md](03-gRPC服务与事务成员注释.md) | 23 | 8 | `server/etcdserver/api/membership/cluster.go` L306-L894（节选 306-389、589-624、626-713、875-894）<br>`server/etcdserver/api/v3rpc/interceptor.go` L37-L354（节选 37-77、91-182、216-254、315-354）<br>`server/etcdserver/api/v3rpc/key.go` L31-L315（节选 31-60、153-231、236-315）<br>`server/etcdserver/api/v3rpc/lease.go` L62-L158（节选 62-158）<br>`server/etcdserver/api/v3rpc/watch.go` L42-L635（节选 42-88、163-210、249-330、459-508、577-635）<br>`server/etcdserver/apply/uber_applier.go` L61-L212（节选 61-128、130-212）<br>`server/etcdserver/txn/txn.go` L32-L336（节选 32-79、135-199、294-336）<br>`server/etcdserver/version/version.go` L38-L81（节选 38-81） |
| [04-MVCC存储与WAL一致性注释.md](04-MVCC存储与WAL一致性注释.md) | 24 | 8 | `server/etcdserver/api/rafthttp/http.go` L38-L402（节选 38-66、103-147、208-306、360-402）<br>`server/etcdserver/api/snap/snapshotter.go` L40-L257（节选 40-70、72-109、160-200、202-257）<br>`server/storage/mvcc/key_index.go` L128-L284（节选 128-210、212-284）<br>`server/storage/mvcc/kvstore.go` L53-L502（节选 53-116、207-242、438-502）<br>`server/storage/mvcc/kvstore_compaction.go` L28-L100（节选 28-100）<br>`server/storage/mvcc/kvstore_txn.go` L31-L291（节选 31-152、174-291）<br>`server/storage/wal/decoder.go` L34-L203（节选 34-87、88-155、170-203）<br>`server/storage/wal/wal.go` L38-L1061（节选 38-66、472-596、704-780、785-868、1039-1061） |
| [05-服务入口TLS与客户端注释.md](05-服务入口TLS与客户端注释.md) | 23 | 8 | `client/pkg/transport/limit_listen.go` L26-L84（节选 26-84）<br>`client/pkg/transport/listener.go` L44-L638（节选 44-101、140-211、393-496、554-638）<br>`client/v3/op.go` L19-L477（节选 19-84、402-477）<br>`etcdctl/ctlv3/command/auth_command.go` L28-L127（节选 28-127）<br>`server/embed/config.go` L57-L1074（节选 57-111、504-601、685-720、942-1074）<br>`server/embed/etcd.go` L55-L747（节选 55-109、531-591、645-747）<br>`server/embed/serve.go` L119-L490（节选 119-184、226-299、301-327、431-490）<br>`tests/integration/v3_auth_test.go` L36-L670（节选 36-74、409-425、427-486、622-670） |
| 合计 | 117 | 39 | 五篇合计覆盖 39 个不同归档文件 |

上表的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件若在不同篇目重复出现按篇目分别统计，合计行的 39 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/etcd-v3.7.5/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-协议契约与威胁模型注释.md) | 第 1、2、3、4 章 | `THREAT_MODEL.md` 的四层信任边界与网络/端口声明；`LICENSE` 的 Apache-2.0 文本与版权行；`README.md` 的默认端口 2379/2380；`auth.proto` 的用户/角色/权限结构；`kv.proto` 的 KeyValue/Event；`raft_internal.proto` 的内部请求头、操作编号与内部认证字段；`rpc.proto` 的服务面、HTTP 网关路径、Range/Compare/Txn/Watch/Status/Auth 请求响应与 3.7 新增的 RangeStreamResponse |
| [02](02-鉴权与令牌校验注释.md) | 第 4、5、13 章 | `server/auth/store.go` 的错误集合、AuthEnable/AuthDisable、Authenticate/CheckPassword、UserRevokeRole、RoleGrantPermission、四类权限入口、AuthInfoFromTLS 的网关 CN 防护、令牌提供者分派与 WithRoot；`jwt.go` 的签名算法校验与 claims 解析；`simple_token.go` 的 16 字符前缀、TTL 清理与按索引等待；`options.go` 的默认 TTL 与密钥类型；`range_perm_cache.go` 的区间树、点/区间匹配与边界规则；`apply/auth.go` 的请求头身份与 Txn 权限递归；`v3rpc/auth.go` 的 AuthAdmin/requireAuthInfo；`server_access_control.go` 的 CORS 与 Host 白名单默认值 |
| [03](03-gRPC服务与事务成员注释.md) | 第 3、5、6、7 章 | `interceptor.go` 的能力门、learner 限制、客户端 API 版本指标、请求统计脱敏与 monitorLeader 连续 3 次无 leader 取消存量流；`key.go` 的 Range/Put/Delete/Txn 校验与区间冲突检测；`watch.go` 的进度间隔下限、Watch 流双向循环、权限取消原因映射、pending 缓冲、sendFragments 分片；`lease.go` 的 keepalive 头部先填与 TTL=0 语义；`uber_applier.go` 的 Apply 层级与 dispatch 分派；`txn.go` 的 Txn 模式选择、executeTxn 与 compareKV；`cluster.go` 的成员变更校验、版本写入与 quorum 就绪判断、learner 上限；`version.go` 的降级校验与取消 |
| [04](04-MVCC存储与WAL一致性注释.md) | 第 8、9、10、11 章 | `kvstore.go` 的 store 结构、currentRev=1/compactMainRev=-1、updateCompactRev、checkPrevCompactionCompleted 与 restoreIntoIndex；`kvstore_txn.go` 的 Read 模式、rangeKeys 修订边界、Write/End 锁顺序与 put 单修订号写入及租约挂接；`kvstore_compaction.go` 的分批删除与 finished scheduled compaction；`key_index.go` 的 tombstone/get/since/compact/keep；`wal.go` 的记录类型、ReadAll、Verify、cut 与 SaveSnapshot；`decoder.go` 的帧解析、上限检查与 isTornEntry；`snapshotter.go` 的文件名、CRC 封装、Read 校验与目录清理；`rafthttp/http.go` 的 pipeline/snapshot/stream 处理与 64KB/64MB 限制 |
| [05](05-服务入口TLS与客户端注释.md) | 第 12、13、14 章 | `embed/etcd.go` 的 150 fd 预留、Etcd 结构、peer/client 监听器构造与 fd 上限、pprof/trace 注册；`embed/config.go` 的默认阈值、NewConfig、TLS/CORS/Host 标志与 Validate 检查；`embed/serve.go` 的明文/安全服务路径、CRL 注入、HTTP/2 上限、gRPC/HTTP 分流与 accessController；`client/pkg/transport/listener.go` 的监听器包装顺序、TLSInfo 字段、baseConfig 校验、ServerConfig/ClientConfig 与 EmptyCN；`limit_listen.go` 的信号量限流；`client/v3/op.go` 的 Op 字段、前缀/范围/FromKey 构造；`etcdctl` 的 auth 子命令与 root 自动修复；`v3_auth_test.go` 的空用户拒答、嵌套 Txn 越权、未授权 watch 与 watchID 0 用例 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口；五篇注释分别覆盖主文第 3 至 14 章的核心源码与协议；[检测映射.md](../检测映射.md) 的 C1～C9 把注释中的配置默认值、鉴权分支、请求校验、MVCC 压缩、WAL/快照、成员变更与 TLS 入口转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选原文，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文逐行抽取，未改动缩进、空行或字符；因此如果要在本地复核，建议直接对 `上游原文/etcd-v3.7.5/` 对应文件取相同闭区间比较，不要用编辑器格式化后的文本比较。注释中的行号、常量值与分支描述都来自这一固定提交；阅读 [上游原文/README.md](../上游原文/README.md) 时可对照分组与体量说明，判断某个源文件是否完整归档。

归档边界与禁用语汇需要特别留意：五篇注释共节选 39 个归档文件（各篇分别为 21、26、23、24、23 处，覆盖 7、8、8、8、8 个文件），其余归档文件只在主文、检测映射或上游说明中按路径与行号引用。归档 90 个文件中有 20 个文件共 46 行含上游自带的禁用字面量（全部出现在上游注释或说明文本中），五篇节选区间与讲解均已避开对应行，归档原文保持原样；完整逐文件行号见 [上游原文/README.md](../上游原文/README.md) 的禁用行登记表。归档中无末尾换行文件 0 个；未选入归档的路径中包含以禁用标记词命名的文件，本专题未写出其路径字面量。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、9,854 字节，自身 SHA-256 为 `bf1ec71346579b76c7d6d0d83d57d4f8bb0c4d4f2571e752513f6773664ef2b8`，首行为 `c984f85f84f554e9d1bc558769c2f415334d74cd33a8bae5909e21f46d8396f4  etcd-v3.7.5/Documentation/postmortems/v3.5-data-inconsistency.md`，末行为 `ecfd7c2139b9fcd066d8081624ec1d4ec9a52dfc6f8f60b062d89696ba38d485  etcd-v3.7.5/tools/etcd-dump-logs/main.go`；在 `上游原文/` 目录下用 `sha256sum -c SHA256SUMS.txt` 或等价工具校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/etcd-v3.7.5/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 UTF-8 无 BOM、LF 换行、无 CR，构建脚本只按同一行区间抽取。
3. 核对节选数量与索引：五篇导语分别声明 21、26、23、24、23 处，应能在各篇中数出对应数量的“原文件”标记行，并与本页表格的节选数列一致；合计应为 117 处、去重覆盖 39 个归档文件。
4. 核对禁用字面量：节选区间的每一行都不含上游禁用词，讲解与自写文档中该词出现次数为 0；归档原文中的命中行只在 [上游原文/README.md](../上游原文/README.md) 以行号登记，不抄录原词。
5. 核对静态边界：五篇注释与索引只做文本抽取和静态描述，未编译、未启动、未执行任何 etcd 组件或测试；生成与校验脚本保存在仓库外的工作区（`b13_etcd_*` 前缀），不在知识库正文中建立链接。

<!-- kb-navigation:start -->

- [01-协议契约与威胁模型注释.md](01-协议契约与威胁模型注释.md)
- [02-鉴权与令牌校验注释.md](02-鉴权与令牌校验注释.md)
- [03-gRPC服务与事务成员注释.md](03-gRPC服务与事务成员注释.md)
- [04-MVCC存储与WAL一致性注释.md](04-MVCC存储与WAL一致性注释.md)
- [05-服务入口TLS与客户端注释.md](05-服务入口TLS与客户端注释.md)

<!-- kb-navigation:end -->
