# 上游原文说明：etcd 3.7.5

本目录保存从 `etcd-io/etcd` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 etcd、etcdctl、etcdutl、gRPC 工具链、protoc、Go 编译器或任何依赖，未运行任何服务、测试或探测，结论未执行、未实测。

## 固定版本与标签元数据

- 上游仓库：<https://github.com/etcd-io/etcd>
- 标签：`v3.7.5`（annotated tag，`git cat-file -t refs/tags/v3.7.5` 返回 `tag`）
- 标签对象：`798f159bbf658bf556149e6c34105e59568f369a`
- 标签者：`Ivan Valdes <iv@a.ki>`
- 标签时间：时间戳 `1797380899 -0800`（`2026-12-16T00:28:19+00:00`）
- 标签消息：`v3.7.5`，随后为 PGP 签名（签名未验证）
- 解引用提交：`fa584c3d18508839a18415675572391aeacd0646`
- 提交树：`ad7ce0e7b86d6609db078dfbad4f15b2b766c559`；父提交：`09b5ab94d9068e99c81b66b330108117129df152`
- 提交作者：`Ivan Valdes <ivan@vald.es>`；提交者：`Ivan Valdes <iv@a.ki>`
- 作者时间与提交时间均为 `1797380781 -0800`（`2026-12-16T00:26:21+00:00`）
- 提交主题：`version: bump up to 3.7.5`；提交正文：`Signed-off-by: Ivan Valdes <iv@a.ki>`，并附 PGP 签名（签名未验证）
- 同一提交上的其它标签：`api/v3.7.5`、`client/pkg/v3.7.5`、`client/v3.7.5`、`etcdctl/v3.7.5`、`etcdutl/v3.7.5`、`pkg/v3.7.5`、`server/v3.7.5`、`tests/v3.7.5` 共 8 个子模块标签，说明该提交同时是各 Go 子模块的发布点
- 取得与归档日期：2026-12-23
- 版本声明：已归档文件中没有版本常量文件；上游版本变量位于未归档的 `api/version/version.go`（本专题未归档该文件，只通过只读 git 对象查看过，不引用其行号）。归档内的直接版本迹象包括：`api/etcdserverpb/rpc.proto` L1444 的 `option (versionpb.etcd_version_msg) = "3.7";`（3.7 新增消息 RangeStreamResponse）；`server/storage/schema/schema.go` L99-102 的注释说明 3.7 运行只需要兼容 3.6、`storageVersion` 已存在；`server/etcdserver/api/v3rpc/maintenance.go` L266 把 `version.Version` 填入 StatusResponse；`server/embed/etcd.go` L323 的启动日志字段 `etcd-version` 与 `server/etcdserver/api/rafthttp/http.go` L367 的响应头 `X-Server-Version` 也引用 `version.Version`（版本值来自未归档包）
- 许可：`LICENSE` 为 Apache License 2.0 文本，共 202 行、11,347 字节；L1 为空行，L2 为 `Apache License`，L3 为 `Version 2.0, January 2004`，L190 为 `Copyright 2013 The etcd Authors`，L192-202 为标准尾声段；`README.md` L203-205 声明 etcd 采用 Apache 2.0 并指向 `LICENSE`（`README.md` 共 205 行、10,290 字节）。归档保留许可文件原始字节，不作法律解释

## 许可文件与原始字节

`LICENSE` 归档自固定提交 blob，未改动任何字节：202 行、11,347 字节，`splitlines()` 统计下首行是空行、末行为 `limitations under the License.`；文件为 LF 换行、无 CR、无 BOM、有末尾换行。`README.md` 包含运行示例、`etcd TCP ports` 一节（L102-104 再次说明 2379 为客户端请求端口、2380 为对等通信端口）与 L189-191 的漏洞披露入口（指向 `security/README.md`）。`security/README.md` 与 `security/security-release-process.md` 记录私密报告邮箱 `security@etcd.io`、披露流程与 1-21 天发布窗口等上游文本，均按原字节归档。

## 全树统计与合规候选

固定提交 `fa584c3d18508839a18415675572391aeacd0646` 的对象树共 1,496 个树条目，全部为 blob（`100644` 1,443 个、`100755` 42 个、`120000` 符号链接 11 个，无 gitlink）。按 `git ls-tree -r -z HEAD` 统计，blob 合计 15,035,354 字节、255,880 行（`splitlines()` 口径，含非 UTF-8 文件的可解码部分不计入行数时以扫描脚本为准）；全树中含 CR 文件 37 个、空文件 0 个、非 UTF-8 文件 31 个、无末尾换行文件 25 个、不小于 5 MB 文件 0 个、带 UTF-8 BOM 文件 0 个。按“mode 为 `100644`/`100755`、合法 UTF-8、无 CR、非空且小于 5,000,000 字节”筛选后的合规候选为 1,447 个；本目录归档其中 90 个，其余 1,357 个合规候选与全部异常文件/符号链接未归档。全树含 7 个禁用字面量的文件共 227 个、499 行（含未归档文件）。

按顶层目录统计（`(root)` 表示仓库根目录文件；`未归档候选` = 合规候选数减去该目录归档数）：

| 顶层目录 | 树条目 | blob 字节 | 合规候选 | 归档数 | 未归档候选 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `.devcontainer` | 1 | 924 | 1 | 0 | 1 |
| `.github` | 20 | 24070 | 20 | 0 | 20 |
| `api` | 33 | 663706 | 33 | 6 | 27 |
| `cache` | 23 | 148590 | 23 | 0 | 23 |
| `client` | 205 | 683246 | 194 | 7 | 187 |
| `contrib` | 39 | 128276 | 39 | 0 | 39 |
| `Documentation` | 32 | 3648564 | 28 | 1 | 27 |
| `etcdctl` | 49 | 296573 | 49 | 6 | 43 |
| `etcdutl` | 26 | 110751 | 26 | 1 | 25 |
| `hack` | 13 | 11605 | 13 | 0 | 13 |
| `logos` | 15 | 80264 | 0 | 0 | 0 |
| `pkg` | 109 | 2379834 | 100 | 1 | 99 |
| `scripts` | 36 | 147397 | 36 | 0 | 36 |
| `security` | 6 | 664595 | 4 | 2 | 2 |
| `server` | 405 | 2487434 | 404 | 57 | 347 |
| `tests` | 353 | 2853609 | 346 | 5 | 341 |
| `tools` | 106 | 551238 | 106 | 1 | 105 |
| `(root)` | 25 | 154678 | 25 | 3 | 22 |
| 合计 | 1496 | 15035354 | 1447 | 90 | 1357 |

## 选取原则与归档分组

选取原则是沿“威胁模型与许可 → 协议契约与生成代码 → 鉴权/RBAC/令牌 → gRPC 服务与请求校验 → apply/事务/成员/版本 → MVCC/索引/压缩 → WAL/快照/Raft 传输 → Lease/schema/配额 → 嵌入入口/TLS/连接限制 → 客户端与命令行入口 → 测试夹具/集成测试/工具”这条链路，保留主文、检测映射与五篇注释可以直接引用行号的文件，并确保 90 个文件不集中在单一目录。按顶层目录归并：仓库根目录 3 个（`LICENSE`、`README.md`、`THREAT_MODEL.md`）、`Documentation/postmortems/` 1 个、`security/` 2 个、`api/` 6 个、`server/` 57 个、`pkg/adt/` 1 个、`client/` 7 个（`client/pkg/transport/` 3 个、`client/pkg/tlsutil/` 3 个、`client/v3/` 1 个）、`etcdctl/` 6 个、`etcdutl/` 1 个、`tests/` 5 个（`tests/fixtures/` 3 个、`tests/integration/` 2 个）、`tools/etcd-dump-logs/` 1 个（其余 `Documentation/`、`contrib/`、`cache/`、`scripts/`、`hack/`、`.github/`、`.devcontainer/`、`logos/` 等目录未归档）。

十一个分组与体量如下（`合计` 行等于全部 90 个归档文件之和；逐文件明细见下一节）：

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与安全治理 | 6 | 45893 | 741 |
| API 契约与协议生成代码 | 6 | 149052 | 4066 |
| 鉴权、RBAC、Token 与 JWT | 9 | 72937 | 2808 |
| gRPC 服务与请求校验 | 8 | 67416 | 2281 |
| apply、事务、成员与版本 | 10 | 79182 | 2650 |
| MVCC、索引、压缩、watch 与 backend | 12 | 105324 | 4023 |
| WAL、快照与 Raft 传输 | 9 | 88797 | 3209 |
| Lease 与存储 schema | 6 | 44956 | 1547 |
| 服务端嵌入、入口、TLS 与连接限制 | 10 | 147597 | 4195 |
| 客户端、etcdctl 与 etcdutl 入口 | 8 | 63617 | 2074 |
| 测试夹具、集成测试与 WAL 工具 | 6 | 42958 | 1332 |
| 合计 | 90 | 907729 | 28926 |

归档全部 90 个文件合计 90 个、907,729 字节、28,926 行；单文件最大为 `api/etcdserverpb/rpc_grpc.pb.go`（88,333 字节、2,137 行）。90 个文件全部为合法 UTF-8、LF 换行、无 CR、非空、严格小于 5 MB、无 UTF-8 BOM、全部有末尾换行。

## 归档文件清单（按分组）

以下逐组列出全部 90 个归档文件相对 tagdir `etcd-v3.7.5` 的路径、字节数与行数（不含 tagdir 前缀）。行数按 Python `splitlines()` 统计，字节为原始 blob 字节数，文件内容未做任何换行或编码转换。

### 1. 根目录、许可与安全治理（6 个 / 45,893 字节 / 741 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `Documentation/postmortems/v3.5-data-inconsistency.md` | 12156 | 142 |
| `LICENSE` | 11347 | 202 |
| `README.md` | 10290 | 205 |
| `THREAT_MODEL.md` | 1726 | 39 |
| `security/README.md` | 2562 | 39 |
| `security/security-release-process.md` | 7812 | 114 |
| 小计 | 45893 | 741 |

### 2. API 契约与协议生成代码（6 个 / 149,052 字节 / 4,066 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `api/authpb/auth.proto` | 622 | 36 |
| `api/etcdserverpb/raft_internal.proto` | 3044 | 85 |
| `api/etcdserverpb/rpc.proto` | 46914 | 1457 |
| `api/etcdserverpb/rpc_grpc.pb.go` | 88333 | 2137 |
| `api/mvccpb/kv.pb.go` | 8692 | 308 |
| `api/mvccpb/kv.proto` | 1447 | 43 |
| 小计 | 149052 | 4066 |

### 3. 鉴权、RBAC、Token 与 JWT（9 个 / 72,937 字节 / 2,808 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `server/auth/jwt.go` | 4362 | 177 |
| `server/auth/options.go` | 5024 | 235 |
| `server/auth/range_perm_cache.go` | 6170 | 204 |
| `server/auth/simple_token.go` | 6358 | 258 |
| `server/auth/store.go` | 32130 | 1237 |
| `server/etcdserver/api/v3rpc/auth.go` | 5902 | 205 |
| `server/etcdserver/apply/auth.go` | 7659 | 275 |
| `server/etcdserver/server_access_control.go` | 1872 | 65 |
| `server/storage/schema/auth.go` | 3460 | 152 |
| 小计 | 72937 | 2808 |

### 4. gRPC 服务与请求校验（8 个 / 67,416 字节 / 2,281 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `server/etcdserver/api/v3rpc/interceptor.go` | 10445 | 354 |
| `server/etcdserver/api/v3rpc/key.go` | 8934 | 332 |
| `server/etcdserver/api/v3rpc/lease.go` | 4672 | 158 |
| `server/etcdserver/api/v3rpc/maintenance.go` | 11404 | 391 |
| `server/etcdserver/api/v3rpc/member.go` | 3894 | 126 |
| `server/etcdserver/api/v3rpc/quota.go` | 2585 | 95 |
| `server/etcdserver/api/v3rpc/util.go` | 6240 | 152 |
| `server/etcdserver/api/v3rpc/watch.go` | 19242 | 673 |
| 小计 | 67416 | 2281 |

### 5. apply、事务、成员与版本（10 个 / 79,182 字节 / 2,650 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `server/etcdserver/api/membership/cluster.go` | 24458 | 921 |
| `server/etcdserver/api/membership/store.go` | 1623 | 57 |
| `server/etcdserver/apply/backend.go` | 10509 | 313 |
| `server/etcdserver/apply/interface.go` | 5380 | 126 |
| `server/etcdserver/apply/uber_applier.go` | 7495 | 222 |
| `server/etcdserver/read/read.go` | 6879 | 258 |
| `server/etcdserver/txn/delete.go` | 2425 | 74 |
| `server/etcdserver/txn/range.go` | 6763 | 234 |
| `server/etcdserver/txn/txn.go` | 11206 | 364 |
| `server/etcdserver/version/version.go` | 2444 | 81 |
| 小计 | 79182 | 2650 |

### 6. MVCC、索引、压缩、watch 与 backend（12 个 / 105,324 字节 / 4,023 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `pkg/adt/interval_tree.go` | 21837 | 950 |
| `server/storage/backend.go` | 4177 | 114 |
| `server/storage/backend/batch_tx.go` | 10827 | 406 |
| `server/storage/backend/tx_buffer.go` | 6638 | 259 |
| `server/storage/mvcc/index.go` | 6838 | 266 |
| `server/storage/mvcc/key_index.go` | 10366 | 389 |
| `server/storage/mvcc/kvstore.go` | 15149 | 560 |
| `server/storage/mvcc/kvstore_compaction.go` | 3372 | 100 |
| `server/storage/mvcc/kvstore_txn.go` | 9518 | 348 |
| `server/storage/mvcc/revision.go` | 3483 | 126 |
| `server/storage/mvcc/watcher.go` | 6075 | 210 |
| `server/storage/mvcc/watcher_group.go` | 7044 | 295 |
| 小计 | 105324 | 4023 |

### 7. WAL、快照与 Raft 传输（9 个 / 88,797 字节 / 3,209 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `server/etcdserver/api/rafthttp/http.go` | 16557 | 543 |
| `server/etcdserver/api/rafthttp/stream.go` | 18086 | 718 |
| `server/etcdserver/api/snap/snapshotter.go` | 8669 | 286 |
| `server/storage/wal/decoder.go` | 6607 | 231 |
| `server/storage/wal/encoder.go` | 3407 | 140 |
| `server/storage/wal/repair.go` | 3323 | 116 |
| `server/storage/wal/wal.go` | 30019 | 1098 |
| `server/storage/wal/walpb/record.go` | 1690 | 57 |
| `server/storage/wal/walpb/record.proto` | 439 | 20 |
| 小计 | 88797 | 3209 |

### 8. Lease 与存储 schema（6 个 / 44,956 字节 / 1,547 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `server/lease/lease.go` | 3649 | 135 |
| `server/lease/lessor.go` | 23955 | 887 |
| `server/storage/quota.go` | 5062 | 178 |
| `server/storage/schema/bucket.go` | 3886 | 100 |
| `server/storage/schema/migration.go` | 3235 | 108 |
| `server/storage/schema/schema.go` | 5169 | 139 |
| 小计 | 44956 | 1547 |

### 9. 服务端嵌入、入口、TLS 与连接限制（10 个 / 147,597 字节 / 4,195 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `client/pkg/tlsutil/cipher_suites.go` | 1551 | 56 |
| `client/pkg/tlsutil/tlsutil.go` | 1713 | 73 |
| `client/pkg/tlsutil/versions.go` | 1272 | 47 |
| `client/pkg/transport/keepalive_listener.go` | 3589 | 118 |
| `client/pkg/transport/limit_listen.go` | 2201 | 84 |
| `client/pkg/transport/listener.go` | 19397 | 647 |
| `server/embed/config.go` | 64459 | 1402 |
| `server/embed/etcd.go` | 30492 | 948 |
| `server/embed/serve.go` | 15845 | 567 |
| `server/etcdmain/etcd.go` | 7078 | 253 |
| 小计 | 147597 | 4195 |

### 10. 客户端、etcdctl 与 etcdutl 入口（8 个 / 63,617 字节 / 2,074 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `client/v3/op.go` | 20196 | 644 |
| `etcdctl/ctlv3/command/auth_command.go` | 3402 | 127 |
| `etcdctl/ctlv3/command/get_command.go` | 7659 | 236 |
| `etcdctl/ctlv3/command/global.go` | 11219 | 405 |
| `etcdctl/ctlv3/command/snapshot_command.go` | 3184 | 98 |
| `etcdctl/ctlv3/command/watch_command.go` | 11135 | 366 |
| `etcdctl/main.go` | 752 | 24 |
| `etcdutl/etcdutl/snapshot_command.go` | 6070 | 174 |
| 小计 | 63617 | 2074 |

### 11. 测试夹具、集成测试与 WAL 工具（6 个 / 42,958 字节 / 1,332 行）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `tests/fixtures/ca.crt` | 1338 | 22 |
| `tests/fixtures/server.crt` | 1472 | 24 |
| `tests/fixtures/server.key.insecure` | 1679 | 27 |
| `tests/integration/v3_auth_test.go` | 19641 | 670 |
| `tests/integration/v3_tls_test.go` | 4310 | 147 |
| `tools/etcd-dump-logs/main.go` | 14518 | 442 |
| 小计 | 42958 | 1332 |


## 归档禁用字面量行登记

归档的 90 个文件中有 20 个文件、共 46 行含本专题自写文档的禁用字面量，全部是上游注释、说明或测试文本中出现的标记词；归档保留原始字节，五篇注释节选区间与全部自写文档均避开这些行，且自写文档中未写出原词。逐文件路径与全部行号如下（行号为相对 tagdir 的 1-based 行号）：

| 归档文件（相对 tagdir） | 命中行数 | 行号（1-based） |
| --- | ---: | --- |
| `api/etcdserverpb/rpc.proto` | 2 | 645、970 |
| `client/pkg/transport/listener.go` | 2 | 108、498 |
| `pkg/adt/interval_tree.go` | 2 | 52、240 |
| `server/auth/simple_token.go` | 1 | 40 |
| `server/auth/store.go` | 2 | 860、1066 |
| `server/embed/config.go` | 5 | 184、191、457、1285、1330 |
| `server/embed/serve.go` | 1 | 514 |
| `server/etcdserver/api/membership/cluster.go` | 1 | 762 |
| `server/etcdserver/api/rafthttp/http.go` | 2 | 148、307 |
| `server/etcdserver/api/snap/snapshotter.go` | 1 | 71 |
| `server/etcdserver/api/v3rpc/interceptor.go` | 1 | 255 |
| `server/etcdserver/api/v3rpc/key.go` | 1 | 318 |
| `server/etcdserver/api/v3rpc/watch.go` | 4 | 149、211、442、452 |
| `server/etcdserver/apply/backend.go` | 5 | 51、55、59、63、69 |
| `server/etcdserver/txn/txn.go` | 2 | 269、274 |
| `server/lease/lessor.go` | 3 | 144、259、290 |
| `server/storage/mvcc/kvstore.go` | 5 | 117、130、157、254、279 |
| `server/storage/quota.go` | 1 | 132 |
| `server/storage/schema/schema.go` | 1 | 98 |
| `server/storage/wal/wal.go` | 4 | 462、463、975、1012 |

上述 20 个文件中，`server/embed/config.go` 命中 5 行、`server/etcdserver/apply/backend.go` 命中 5 行、`server/storage/mvcc/kvstore.go` 命中 5 行、`server/etcdserver/api/v3rpc/watch.go` 命中 4 行、`server/storage/wal/wal.go` 命中 4 行，其余文件各命中 1 至 3 行。五篇注释的节选区间均按行号避开了这些位置；例如 `server/auth/store.go` 的节选区间为 L43-77、L266-299、L301-321、L333-394、L606-654、L808-857、L901-935、L1013-1054、L1086-1157、L1159-1197，均不包含 L860 与 L1066；`server/etcdserver/api/v3rpc/watch.go` 的节选区间为 L42-88、L163-210、L249-330、L459-508、L577-635，均不包含 L149、L211、L442、L452。`server/storage/wal/wal.go` 的节选止于 L596 与 L780 等区间边界，避开了 L462、L463、L975、L1012。

## 归档无末尾换行与编码说明

归档的 90 个文件全部以换行结尾，无末尾换行文件为 0 个；全部为 LF 换行、无 CR、无 BOM、非空且小于 5 MB。全树统计中的 25 个无末尾换行文件、31 个非 UTF-8 文件与 37 个含 CR 文件均不在归档集合内。未选入归档的异常文件按类别为：非 UTF-8 文件 31 个（图片、PDF、WAL 二进制、CRL 与损坏数据库测试夹具等），无末尾换行文件 25 个（`.devcontainer/devcontainer.json`、四个 `.drawio` 图、`api/membershippb/membership.proto`、`client/v3/` 若干 `example_*_test.go`、`client/v3/concurrency/example_*_test.go`、两个 `contrib/lock/*/.gitignore`、`contrib/mixin/jsonnetfile.json`、`scripts/README`、`scripts/verify_grpc_experimental.sh`、两个 `tests/robustness/**/.gitignore` 与 `tools/etcd-dump-db/README.md`），以及 11 个 `120000` 符号链接条目。仓库中不存在路径含禁用字面量的归档文件；路径中含禁用标记词的未选文件未复制，自写文档中也未写出其路径字面量。

未归档非 UTF-8 文件清单：

- `Documentation/etcd-internals/diagrams/consistent_read_workflow.png`
- `Documentation/etcd-internals/diagrams/etcd_internal_parts.png`
- `Documentation/etcd-internals/diagrams/write_workflow_follower.png`
- `Documentation/etcd-internals/diagrams/write_workflow_leader.png`
- `logos/etcd-glyph-color.png`
- `logos/etcd-horizontal-bw.png`
- `logos/etcd-horizontal-color.png`
- `logos/etcd-offset-bw.png`
- `logos/etcd-offset-color.png`
- `logos/etcd-stacked-bw.png`
- `logos/etcd-stacked-color.png`
- `logos/etcd-xkcd-2347.png`
- `pkg/adt/img/red-black-tree-01-insertion.png`
- `pkg/adt/img/red-black-tree-02-delete-514.png`
- `pkg/adt/img/red-black-tree-03-delete-11.png`
- `pkg/adt/img/red-black-tree-04-delete-11.png`
- `pkg/adt/img/red-black-tree-05-delete-11.png`
- `pkg/adt/img/red-black-tree-06-delete-11.png`
- `pkg/adt/img/red-black-tree-07-delete-11.png`
- `pkg/adt/img/red-black-tree-08-delete-11.png`
- `pkg/adt/img/red-black-tree-09-delete-11.png`
- `security/FUZZING_AUDIT_2022.PDF`
- `security/SECURITY_AUDIT.pdf`
- `server/storage/wal/testdata/TestNew.wal`
- `tests/fixtures/revoke.crl`
- `tests/integration/snapshot/testdata/corrupted_backup.db`
- `tests/robustness/readme-images/artifact_archive.png`
- `tests/robustness/readme-images/issue14370.png`
- `tests/robustness/readme-images/prow_job.png`
- `tests/robustness/readme-images/prow_job_artifacts_dir_page.png`
- `tests/robustness/readme-images/prow_job_artifacts_page.png`

未归档无末尾换行文件清单：

- `.devcontainer/devcontainer.json`
- `Documentation/etcd-internals/diagrams/consistent_read_workflow.drawio`
- `Documentation/etcd-internals/diagrams/etcd_internal_parts.drawio`
- `Documentation/etcd-internals/diagrams/write_workflow_follower.drawio`
- `Documentation/etcd-internals/diagrams/write_workflow_leader.drawio`
- `api/membershippb/membership.proto`
- `client/v3/concurrency/example_election_test.go`
- `client/v3/concurrency/example_mutex_test.go`
- `client/v3/concurrency/example_stm_test.go`
- `client/v3/example_auth_test.go`
- `client/v3/example_cluster_test.go`
- `client/v3/example_kv_test.go`
- `client/v3/example_lease_test.go`
- `client/v3/example_maintenance_test.go`
- `client/v3/example_metrics_test.go`
- `client/v3/example_test.go`
- `client/v3/example_watch_test.go`
- `contrib/lock/client/.gitignore`
- `contrib/lock/storage/.gitignore`
- `contrib/mixin/jsonnetfile.json`
- `scripts/README`
- `scripts/verify_grpc_experimental.sh`
- `tests/robustness/coverage/testdata/.gitignore`
- `tests/robustness/testdata/.gitignore`
- `tools/etcd-dump-db/README.md`

## 未选文件与排除范围

除上述异常文件外，其余未归档内容按顶层目录为：`server/` 348 个（其余 gRPC 服务实现、etcdserver 主循环、raft、auth 之外的管理实现、mvcc 其余实现、storage 其余实现、嵌入配置与测试等）；`tests/` 348 个（集成/单元/鲁棒性测试与语料）；`client/` 198 个（v3 客户端其余实现、concurrency、维护与测试等）；`Documentation/` 31 个（设计文档、图、贡献指南、demo 等）；`etcdctl/` 43 个（其余子命令）；`pkg/` 108 个（adt 测试、flags、netutil、traceutil、wait 等）；`tools/` 105 个；`etcdutl/` 25 个；`api/` 27 个；`security/` 4 个（两份 PDF 审计报告为非 UTF-8，另有测试/文档）；仓库根目录 22 个；`contrib/` 39 个、`cache/` 23 个、`scripts/` 36 个、`hack/` 13 个、`.github/` 20 个、`.devcontainer/` 1 个、`logos/` 15 个，均全部未归档。未归档总计 1,406 个树条目，与全树 1,496 个条目减去 90 个归档文件一致，具体范围以固定提交树为准。未归档内容不影响本专题对协议契约、鉴权主路径、gRPC 校验、apply/事务、MVCC/WAL/快照、成员变更、TLS 与客户端入口的文本核对；但未复制文件中的实现细节（例如完整的 KV 服务主循环、Raft 核心、认证 API 层的密码哈希转换、TLS 握手的运行时状态）只能按本目录已归档文件的调用点与注释推断，属于已知缺口。符号链接（`120000`）与二进制文件未归档；未进行构建、编译、执行或网络访问。

## SHA-256 清单说明

`SHA256SUMS.txt` 位于本目录，共 90 行、9,854 字节，自身 SHA-256 为 `bf1ec71346579b76c7d6d0d83d57d4f8bb0c4d4f2571e752513f6773664ef2b8`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `etcd-v3.7.5/LICENSE`；首行为 `c984f85f84f554e9d1bc558769c2f415334d74cd33a8bae5909e21f46d8396f4  etcd-v3.7.5/Documentation/postmortems/v3.5-data-inconsistency.md`，末行为 `ecfd7c2139b9fcd066d8081624ec1d4ec9a52dfc6f8f60b062d89696ba38d485  etcd-v3.7.5/tools/etcd-dump-logs/main.go`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译、未执行或启动任何归档文件。

## 取得方式与校验

取得方式为浅克隆 `etcd-io/etcd` 并核对 `refs/tags/v3.7.5` 为 annotated tag（`git cat-file -p refs/tags/v3.7.5` 得标签对象 `798f159bbf658bf556149e6c34105e59568f369a`、tagger `Ivan Valdes <iv@a.ki>`、标签时间戳 `1797380899 -0800` 即 `2026-12-16T00:28:19+00:00`、消息 `v3.7.5` 并附 PGP 签名但未验证），解引用提交为 `fa584c3d18508839a18415675572391aeacd0646`，提交树 `ad7ce0e7b86d6609db078dfbad4f15b2b766c559`，父提交 `09b5ab94d9068e99c81b66b330108117129df152`，作者 `Ivan Valdes <ivan@vald.es>`、提交者 `Ivan Valdes <iv@a.ki>`，作者与提交时间均为 `1797380781 -0800`（`2026-12-16T00:26:21+00:00`），主题 `version: bump up to 3.7.5`，正文 `Signed-off-by: Ivan Valdes <iv@a.ki>` 并附未验证的 PGP 签名。90 个归档文件全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件用 `sha1("blob " + 十进制字节数 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核一致；随后用 SHA-256 生成清单。90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8、全部有末尾换行；未补换行、未转码、未改任何字符。以上均为静态文本与哈希核对，本专题未安装、未编译、未运行任何组件，未验证上游 PGP 签名，所有机制结论未执行、未实测。

<!-- kb-navigation:start -->

- [etcd-v3.7.5/](etcd-v3.7.5/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
