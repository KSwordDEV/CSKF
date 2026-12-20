# OpenDirectory 本地节点、记录与 XPC 事务注释

对象：归档 [`上游原文/opendirectory/Core/CFODNode.c`](../上游原文/opendirectory/Core/CFODNode.c)、[`CFODRecord.c`](../上游原文/opendirectory/Core/CFODRecord.c)、[`CFODSession.c`](../上游原文/opendirectory/Core/CFODSession.c)、[`transaction.c`](../上游原文/opendirectory/Core/transaction.c)、[`Framework/ODNode.m`](../上游原文/opendirectory/Framework/ODNode.m)、[`Framework/ODRecord.m`](../上游原文/opendirectory/Framework/ODRecord.m)。源仓库固定提交 `ced844f36c8a1c5b548cf4047f5620c34fa507da`；文件版权行为 2009–2011 年。许可 APSL 2.0，全文见 [APPLE_LICENSE](../上游原文/opendirectory/APPLE_LICENSE)。以下为静态阅读，未编译未运行；不可把 2011 年 DirectoryService 时代接口当成当前 macOS 全部实现。

## 1. 先分清层：公共 API、框架与守护进程

```text
Objective-C ODNode / ODRecord（Framework/）
  → C 函数 ODNodeCreateRecord / ODRecordSetValue 等（Core/CFOD*.c）
      → transaction_simple：构造函数名+参数请求
          → transaction_send：plist 二进制化 → odxpc_send_message_with_reply
              → opendirectoryd（不在归档内）及后端插件
  ← 回复 plist / error code / complete ← _handle_reply
```

归档只含客户端库和本地 `dslocal` 节点支持部分；`/var/db/dslocal/nodes/Default` 的磁盘存储后端、哈希算法、SIP 保护、现代 opendirectoryd 的权限校验都不在本次快照源码内。因此本页能证明的是“调用如何被序列化并发送、客户端如何缓存/恢复”，不能直接证明某 macOS 版本在磁盘上的全部记录结构或认证数据库是否与路径/用户字段联动。

## 2. `_ODSessionInit`（CFODSession.c:234–334 行）与本地路径判断

- 246 行：`options` 非空才处理。
- 250–284 行：若传 `kODSessionLocalPath`，先复制成 path（257 行排除 `Default` 字符串本身），补尾部 `/`；若以 `/dslocal/nodes/` 结尾，追加 `Default/`（265–267 行）。然后 `lstat` 请求路径与 `/var/db/dslocal/nodes/Default` 的 inode、设备、generation（272–274 行）。**相同则不把 local path 放进发给 opendirectoryd 的参数**（`n` 不增加）；不同或 stat 失败才加入（275–284 行）。
- 287–321 行：没有 LocalPath 时才处理 `kODSessionProxyAddress/Port/Username/Password`；`proxyargs != 3` 报 `Invalid proxy arguments.`。注意统计里地址加上用户名和口令共三个变量（296、307、313 行），不是把端口算入。
- 323–330 行：只有 `n > 0 && local == false` 才把 `session->_info` 经 `transaction_simple(..., "ODSessionCreate", 1, ...)` 发给守护进程，成功时把回复 UUID 存入 `session->_uuid`。`local=true` 或没有有效选项时不创建远程会话。

**安全含义**：本地路径比较的是实际 `stat`（dev/inode/gen），不是简单字符串相等。这意味着攻击者即便把 plist/配置里的“本地节点名”等同，也不能绕过本地默认节点判断；同名不同路径还会被显式发送给 opendirectoryd 校验。检测上，“读写 dslocal”的 API 路径和“连到远程 LDAP/代理”的会话参数可以区分，但仅看节点名字符串（如 `/Local/Default`、`/BSD/local`）不足以判断请求是否真的落在了本地数据库。

### 2.1 本地名称判定（CFODSession.c:399–408 行）

`ODSessionNodeNameIsLocal` 只做两个判断：精确等于 `/BSD/local`，或以 `/Local/` 开头。它完全不看 session 参数。也就是说，这是一个名称辅助函数，不是权限或后端一致性校验；若要在检测中把“请求目标是本地节点”做成可靠标签，仍应结合实际打开的是哪个会话/路径和 opendirectoryd 的解析结果。

## 3. 事务处理模型（transaction.c）

### 3.1 `transaction_create` 与引用计数（81–125 行）

`transaction_create` 保存 queue、session、node、retained request、上下文和回调；`transaction_retain` 用原子加计数并检查“resurrected”（103–105 行）；`transaction_release` 归零时释放 queue、request、事务（109–125 行）。`transaction_cancel` 仅以原子 OR 设置 `canceled` 位（128–131 行），并不撤回已经发出的 XPC 消息。

### 3.2 `_attempt_recovery`（53–76 行）：节点失效后的自动重试

关键分支：

- 错误 `kODErrorNodeInvalid` 且请求函数名不是 `ODNodeRelease` 时，调用 `_ODNodeRecover(transaction->node)`；成功则恢复 `result=true`。
- 其他错误码（SessionInvalid、QueryInvalid、ContextInvalid 及其他）直接返回 false，不重试。
- `ODNodeRelease` 例外是为了避免节点已经要释放时又把它恢复起来。

`_ODNodeRecover`（CFODNode.c:486–505 行）从节点缓存字典中移除该 key，置 `node->_cached=false`，再通过 `node_cache_get_and_retain` 重建节点句柄。

`_handle_reply`（134–142 行）在恢复成功时再次 `transaction_send` 重发，**不调用应用回调**；否则才把 reply 交给 `target_callback`。影响：

1. 同一个写记录请求可能因节点失效被静默重发；检测上不能把重复 XPC 记录写入都当成攻击者重复操作，也不能认为第一次失败请求“没执行”——可能存在部分应用到后端但返回 NodeInvalid 的情况，需看后端事务语义。
2. 恢复中的递归由 `__sync_add_and_fetch` 引用计数、请求的 `funcname` 与错误类型控制；本页只做静态说明，并未实际触发恢复路径。

### 3.3 `transaction_send`（145–177 行）：线格式

- 150–151 行：取出 session UUID 与 node UUID。
- 153 行：以 `CFPropertyListCreateData` 把请求字典序列化为 **binary plist v1.0**。
- 157 行：调用 `odxpc_send_message_with_reply(0, session_uuid, node_uuid, data, transaction->target_queue, callback)`；`session_uuid` 是 NULL 时正常（事务可能在 session 建立前），节点 similarly 由 `ODNodeCreateWithName` 时传 NULL。
- 159 行：仅当 `!transaction->canceled` 时处理回复。
- 167–176 行：plist 创建失败时异步回调 `kODErrorRecordParameterError`，不是直接崩溃或同步返回。

**日志/取证落点**：真正被发送的是带函数名与参数数组的二进制 plist，附带 session/node UUID。这比读取 API 调用的明文参数更间接；如果只记录网络/XPC 元数据，能确定“某进程何时发出某 UUID 的 OD 事务”，不一定能还原完整属性内容。查询 opendirectoryd 后端的记录变更或账号数据库，应与客户端发送的 `ODRecordSetValue`/`ODNodeCreateRecord` 请求按 session UUID、时间、PID 关联。

### 3.4 `transaction_simple`（203–247 行）同步桥接

`schema_construct_requestv` 组成请求后，每次创建一个私有串行 dispatch queue（219–221 行）和信号量（224 行），`transaction_create` + `transaction_send`，主线程在 `dispatch_semaphore_wait(..., DISPATCH_TIME_FOREVER)` 上等待 `_simple_callback` 置位（229 行）；之后 cancel + release（232–233 行）。**若 opendirectoryd 无回复、XPC 回调没有 complete，调用线程可一直阻塞**；这是 API 的同步语义。检测/演练不应把调用挂起简单归因于权限失败，需看是否存在超时、服务重启与 node 失效恢复。

`transaction_simple_response`（254–271 行）：`code != 0` 时通过 `error_index` 取回复里的错误项并 `_ODErrorSet`；`code == 0` 才执行 handler。**成功回复里的错误信息索引按各 API 自定义**，例如 `ODNodeCreateWithName` 的 `error_index=1`（CFODNode.c:437 行），`ODNodeCustomCall` 的 `error_index=1` 且数据在索引 0（CFODNode.c:1149–1151 行）。这说明同一种事务通道因函数不同而有不同返回布局。

## 4. 节点层：创建记录、查询、自定义调用（CFODNode.c）

### 4.1 `ODNodeCreateRecord`（969–1067 行）按序拆解

1. **971–980 行**：清空 error，依次非空校验 node、recordType、recordName。缺失返回 NULL 并设置参数错误。
2. **981–985 行**：纯 Objective-C 节点走 `createRecordWithRecordType:name:attributes:error:` 再 `CFRetain` 返回；否则 C 实现继续（意味着 ObjC 桥接路径可在权限/行为层与 C 路径不同，需按对象类型分别观测）。
3. **994–1000 行**：属性字典每个 value 必须为 CFArray（`_ValidateRecordAttributes`，887–893 行），否则 `kODErrorRecordAttributeUnknownType`，错误文本 `Attribute dictionary values must all be arrays.`。这解释了 API 上传单值而非数组的常见参数错误。
4. **1002–1006 行**：复制属性字典，去掉 `RecordType` 与 `MetaNodeLocation`。节点/记录实际类型和元数据位置不由请求方在本调用中覆盖。
5. **1008–1013 行**：把口令属性（`kODAttributeTypePassword`）从属性字典取出并单独保留；创建流程之后特殊处理。
6. **1016 行**：`transaction_simple(..., "ODNodeCreateRecord", 3, recordType, recordName, attributes)`。
7. **1017–1038 行**：成功回调取回复索引 1 的 `gotattrs`。若其中没有 GUID，置 `need_guid=true`；构造属性名集合 `attrset`（有原 attributes 则逐个加入键，否则加入 RecordName/RecordType），再 `_RecordCreate(node, attrset, gotattrs)` 生成客户端记录对象。注意源码注释 1027 行“backend might actually have more attributes, so don't assume it is all”：只缓存回复中的属性，未取的不代表不存在。
8. **1040–1053 行**：若后端没给 GUID，生成 UUID，转大写字符串，调用 `ODRecordSetValue(newrec, GUID, ...)`。这是第二次写入；若检测规则只看原始 CreateRecord XPC，会漏掉 GUID 补齐写入。
9. **1055–1061 行**：`_SetRecordPassword` 失败则 `ODRecordDelete(newrec, ...)` 回滚并释放记录。见 4.2 的特殊行为。
10. **1063–1066 行**：释放临时对象并返回新记录。返回非空不代表密码与 GUID 之外的后续属性都已按目标系统生效；客户端缓存仅基于后端回复。

### 4.2 口令补充与回滚的细节（887–960 行）

- `_generatePassword`（897–931 行）长度 15，先选一个可打印标点（905–909 行），循环中用 `arc4random()` 的位决定是否插入该标点；其余字符过滤为可打印字母数字（911–926 行）。这是给没有口令的 Users/Computers 新记录自动生成随机口令。本页不复制生成值。
- `_SetRecordPassword`（934–960 行）：若传入口令数组至少有 1 项，先尝试 `ODRecordSetValue(..., kODAttributeTypePassword, ...)`；失败再取首项，若并非掩码（八个星号）则 `ODRecordChangePassword(record, NULL, newpass, error)`；两者都失败报错，随后 CreateRecord 会删除新记录。若没有传口令且记录类型是 Users 或 Computers，则生成随机口令并 `ODRecordChangePassword(record, NULL, newpass, NULL)`，后者的错误在这里**不回传**（953 行）。
- 安全与检测影响：**创建 Users/Computers 记录在 API 层可能隐含一次或多次口令变更请求**，且 SetValue 与 ChangePassword 哪个生效依前端/后端能力而变。只匹配创建请求的函数名，会漏掉 Password 属性更新/ChangePassword；把 8 星号掩码当真实口令还会误判。口令值不应写入规则日志或归档，规则只看函数名、record type、name、敏感属性存在性与结果码。

### 4.3 `ODNodeCopyRecord`（1081–1125 行）与 `ODNodeCustomCall`（1128–1155 行）

- `ODNodeCopyRecord` 不直接发 CopyRecord RPC，而是构造一次 OD 查询：1105 行 `ODQueryCreateWithNode(node, recordType, RecordName, kODMatchEqualTo, recordName, attributes, 1, ...)`；1108 行 `ODQueryCopyResults(query, false, ...)` 同步取结果；仅 `CFArrayGetCount(results) == 1` 才保留第一条（1110–1112 行）。0 条或多条都返回 NULL；多条不合并。
- `ODNodeCustomCall` 把 `customCode` 转成 CFNumber，经 `ODNodeCustomCall` 发 `customCode` 与 `sendData` 两个参数（1145–1146 行）。它是一条“自定义函数”通道，具体语义由 opendirectoryd 插件决定；仅凭函数名无法断言其执行了什么。日志中看到此调用应记录 customCode 与调用进程，而不能把它简单等同普通记录读写。

## 5. 记录层：本地缓存与写操作（CFODRecord.c）

### 5.1 `_attribute_is_immutable`（514–523 行）

仅有 `MetaNodeLocation` 被判为不可变。`ODRecordSetValue`（548–549 行）、`ODRecordAddValue`（619–620 行）、`ODRecordRemoveValue`（675–676 行）对不可变属性的处理都是**直接 `success=true` 并跳过事务**，即客户端静默忽略修改，不报错。因此不能以“API 返回成功”证明 MetaNodeLocation 改变；相应属性修改检测也别把成功码当作改到了后端。

### 5.2 `ODRecordSetValue`（527–598 行）

- 530–538 行：record、attribute、value 均为非空；540 行 ObjC 对象走 `setValue:forAttribute:error:`。
- 551–557 行：数组值做 mutable containers 深拷贝；非数组包成长度 1 的数组再深拷贝。空数组 `is_delete=true`（559 行），是删除属性的 API 表达。
- 561 行：`transaction_simple(..., "ODRecordSetValue", 5, record->_type, record->_name, record->_metaname, attribute, value_array)`。进程/线程调用一次可能发一个事务，但每个属性是独立事务；批量写多属性不是原子批。
- 563–566 行：删除未知属性收到 `kODErrorRecordAttributeUnknownType` 被改为 0（视为成功）；删除不存在的属性在客户端也显示成功。
- 571–591 行：成功回调在 record->_attrq 串行队列内，更新 `record->_attributes`；删除则移除键，设置则保存深拷贝后的数组。若属性是 RecordName，调 `__update_name` 并 `issue_update=true`，之后 `_RecordUpdate(record, NULL, true, NULL)` 重新抓记录。这一连带读取会再产生查询事务，检测写记录时看到额外读取不能直接说明有第二个写者。

### 5.3 `ODRecordAddValue`（600–654 行）

与 SetValue 类似，但发送 `ODRecordAddValue`（622 行），成功回调后把值深拷贝追加到本地缓存数组，而不是整体替换（630–644 行）。如果 attribute 为 RecordName，更新 name（646–648 行）但本函数没有像 SetValue 那样调用 `_RecordUpdate`。`ODRecordRemoveValue`（656 行起）对应发送 RemoveValue、成功拿数组副本移除首个等值元素（687–699 行），同样对 RecordName 调 `__update_name`。

### 5.4 `ODRecordCopyValues`（476–507 行）

`_RecordUpdate(record, attrs, false, callback)` 刷新给定属性，再从结果数组 `values` 做 `CFArrayCreateCopy` 返回（497–503 行）。它返回的是**复制给调用方的数组**，不是直接返回内部可写缓存；客户端缓存由事务回调更新。错误回调里写 `// TODO: set error?`（498 行）说明该路径局部错误处理不完整。

## 6. 与 macOS 持久化机制的关系及边界

OpenDirectory 本身不是 launchd 这样的“启动器”，但在 macOS 持久化研究中是**账号与身份记录层**：

1. **本机账号与用户主目录**：`/Local/Default` 的 Users 记录可影响系统识别可登录用户、UID、home 等字段；创建/修改此类记录的本地节点 API 是本页所列 `ODNodeCreateRecord`/`ODRecordSetValue` 的适用范围之一。实际后端是否允许创建、需要哪些权限/认证、如何刷新 launchd 用户域，取决于 opendirectoryd 权限与系统版本，本快照不提供完整证明。
2. **密码与鉴权**：`kODAttributeTypePassword` 的单独处理、`ODRecordChangePassword` 自动调用、8 星号掩码分支会改变账号凭据状态；凭据字段属于高敏数据，规则不得记录原值。
3. **隐藏/伪装记录的可见性**：客户端只保存“后端实际返回的属性”（1027 行注释），本地缓存和列表可能看不到全部字段。仅依据某个 API 返回的详情或一个客户端缓存断言“账号不存在/字段为空”不可靠；应以权限更高的目录读取/系统账号数据库与审计事件为准。
4. **持久化的跨层证据**：若先生成/修改 Users 记录再配置该用户的 LaunchAgent，单看每个层面都可能是正常管理；需把 OD 写事件（session UUID、record type/name、属性名、结果）、用户会话初始化、plist 写入、launchctl/SMAppService 注册与进程启动串成时间线。
5. **不可外推的现代机制**：macOS 的现代 opendirectoryd XPC 模块、SIP 对 `/var/db/dslocal` 的保护、TCC/授权数据库、`dscl` 客户端行为和 Directory Utility 可能已改动；本页只对固定归档源码作静态注释，不能直接拿 2011 年实现证明现代系统“某命令必然成功/失败”。

## 7. 逐函数速查表

| 文件与行 | 函数 | 关键事实 |
|---|---|---|
| CFODSession.c:234–334 | `_ODSessionInit` | 本地路径 dev/inode/gen 相同则忽略 LocalPath；无 LocalPath 才走代理三参数判断；满足条件才 `ODSessionCreate`。 |
| CFODSession.c:399–408 | `ODSessionNodeNameIsLocal` | 仅 `/BSD/local` 或 `/Local/` 前缀；名称辅助，不是权限。 |
| transaction.c:53–76 | `_attempt_recovery` | 仅 NodeInvalid 且非 Release 时重试，Session/Query/Context 无效不重试。 |
| transaction.c:145–177 | `transaction_send` | binary plist + session/node UUID 经 odxpc 发送；canceled 不回调但仍可能已发送。 |
| transaction.c:203–247 | `transaction_simple` | 同步等待信号量；无回复可阻塞；请求构造失败返回参数错误。 |
| CFODNode.c:486–505 | `_ODNodeRecover` | 清 node 缓存并重建。 |
| CFODNode.c:670–692 | `ODNodeCopyDetails` | `ODNodeCopyDetails` 请求，回复索引 0 保留为详情。 |
| CFODNode.c:695–717 | `ODNodeCopySupportedRecordTypes` | 请求无参数，返回支持记录类型数组。 |
| CFODNode.c:720–748 | `ODNodeCopySupportedAttributes` | TODO 表明忽略 recordType 的方式需留意；空属性返回空数组。 |
| CFODNode.c:969–1067 | `ODNodeCreateRecord` | 属性必须全数组；排除 RT/MetaNodeLocation；口令拆出；无 GUID 补写；口令失败删记录。 |
| CFODNode.c:1081–1125 | `ODNodeCopyRecord` | 单次查询、同步、只接受恰好 1 条。 |
| CFODNode.c:1128–1155 | `ODNodeCustomCall` | 自定义代码通道，语义由后端。 |
| CFODRecord.c:476–507 | `ODRecordCopyValues` | 强制刷新属性后复制返回。 |
| CFODRecord.c:514–523 | `_attribute_is_immutable` | 仅 MetaNodeLocation；修改被静默忽略。 |
| CFODRecord.c:527–598 | `ODRecordSetValue` | 非数组包成 1 元数组；空数组删除；未知属性删除视成功；改 RecordName 触发刷新。 |
| CFODRecord.c:600–654 | `ODRecordAddValue` | 追加值并更新缓存；改 RecordName 只更新本地 name。 |
| CFODRecord.c:656–712 附近 | `ODRecordRemoveValue` | 删除首个等值元素后更新缓存。 |

## 8. 出处与许可

- 来源：Apple `opendirectory`，<https://github.com/apple-oss-distributions/opendirectory>，提交 `ced844f36c8a1c5b548cf4047f5620c34fa507da`，取得 2026-12-20；文件头 APSL 2.0，全文 [APPLE_LICENSE](../上游原文/opendirectory/APPLE_LICENSE)。
- 中文注释为本库补写，引用短代码与行号来自上述归档；未修改上游源码。仅静态阅读，未编译运行；不将 2011 年快照外推为任意 macOS 版本的完整实现。
