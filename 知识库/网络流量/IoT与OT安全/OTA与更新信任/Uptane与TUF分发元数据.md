# Uptane 2.1.0 与 TUF 1.0.35 分发元数据（R-DEEP-015）

## 1. 标题与范围

面向工业 OTA 与车联网分发侧，拆解 TUF 1.0.35 规范 §5（Detailed client workflow）与 §6（Repository operations）、Uptane Standard 2.1.0 的 Director/Image 双仓库、ECU 版本清单与可信时间源，并把条款转成可核对的元数据与检测字段。设备端更新包与槽回滚见 [设备端更新包与回滚/README.md](设备端更新包与回滚/README.md)；python-tuf v7.0.1 参考实现的源码拆解与检测映射已由 [TUF元数据验证与更新边界/机制与源码拆解.md](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/机制与源码拆解.md) 与同目录 `检测映射.md` 覆盖（固定提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`），本页只引用其结论，不重复复制源码。

- 上游原文与固定提交见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指 `上游原文/<项目>/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**。只读规范与标准定版文本，未部署 Director/Image 仓库、未生成签名密钥、未接真实 ECU 或工业设备。
- 安全边界：仅用于离线文档核对与隔离实验台设计；不对接真实生产 OTA 服务、不重放真实车辆清单、不伪造签名与时间戳。

## 2. 机制与材料拆解

### 2.1 TUF 1.0.35 §5：客户端流程与三类攻击判据

[tuf-spec.md](上游原文/tuf-spec-v1.0.35/tuf-spec.md) 第 1291–1296 行先给出恢复性要求：任一步失败（例如新元数据未签名）时客户端应仍可在未来再次更新，错误不应导致不可恢复状态。第 1298–1312 行 `Record fixed update start time` 与 `Load trusted root metadata` 规定把更新开始时点固定为 `fixed update start time`，使同一更新周期内起始时有效的 `expires` 不会因流程耗时而误判过期；初始 `root.json` 假定经带外可信渠道随包交付，其过期时间在下一步根更新中不计。

第 1384–1425 行 `Update the timestamp role` 给出可直接转成检测字段的三类判据：

- **任意软件攻击**（第 1392–1401 行）：新 `timestamp` 必须由可信根中 `<THRESHOLD>` 个不同 `<KEYID>` 签名；重复 `<KEYID>` 只能计一次；验签失败须丢弃、中止并报告签名失败。
- **回滚攻击**（第 1403–1418 行）：新 `timestamp` 版本必须大于可信 `timestamp` 版本（相等时同样丢弃并正常中止，不视为错误）；新 `timestamp` 声明的 `snapshot` 版本必须大于等于可信 `timestamp` 中的声明值，否则报告失败。
- **冻结攻击**（第 1420–1424 行）：新 `timestamp` 的 `expires` 必须晚于 `fixed update start time`，否则报告潜在 freeze attack。

第 1426–1554 行继续按 `snapshot role` 与 `targets role` 重复「签名阈值 → 版本单调性 → 过期时间 → 与上层元数据声明一致性」四步，形成自根向下的信任链；任何一步失败都中止本次更新周期，但按第 1293–1296 行要求不得破坏后续更新能力。

第 1314–1383 行 `Update the root role` 覆盖根轮换：根版本必须严格递增，新根须由旧根与新根阈值共同签名（与 §6 第 1590–1600 行呼应），这决定了「根版本跳变」与「中间根缺失」都是可观测异常。

### 2.2 TUF 1.0.35 §6：仓库操作与一致快照

[tuf-spec.md](上游原文/tuf-spec-v1.0.35/tuf-spec.md) 第 1582–1600 行 `Key management and migration` 要求除 `timestamp` 与 `mirrors` 外的角色私钥离线保存；替换根密钥时新旧根共同签署新版 `root.json` 并按版本号提供（如 `3.root.json`），客户端逐版本下载中间根。第 1622–1635 行 `Consistent snapshots` 说明易变仓库须把每次发布封装为一致快照，使客户端读取某快照时仓库可并行写入另一快照而不造成拒绝服务；第 1637–1688 行给出写入/读取规则与 `snapshot`、`timestamp` 更新顺序（第 1707–1732 行）。这与 python-tuf 专题中一致快照目标的 `{hash}.{name}` 前缀 URL 与版本化元数据请求可直接对应。

### 2.3 Uptane 2.1.0：Director/Image 双仓库与完整验证

[uptane-standard.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md) 第 417–429 行 §5.3.1 定义 Image repository：由人员与供应商较慢更新，写元数据与镜像需要授权，并须按 §5.2.3.2 委托链校验写权限。第 431–439 行 §5.3.2 定义 Director repository：由在线自动化进程按需生成签名元数据，查询私有库存数据库，并可按需加密镜像。

第 441–456 行 §5.3.2.1 给出 Director 的指挥流程（文中编号 1–7）：

1. 由 Primary 上传的 vehicle version manifest 识别车辆（第 445 行，也可辅以双向 TLS 客户端证书）。
2. 用车辆标识查询私有库存数据库（第 446 行）。
3. 校验清单准确性：库存 ECU 与清单一致、Primary 与每个 Secondary 的签名匹配各自 ECU 密钥、版本报告时间（第 447–451 行）。
4. 第 452 行检查每个 ECU 版本报告的 `nonce` 或 `counter` 未重复使用以防重放，重复则丢弃请求。
5. 解析镜像依赖与冲突，确定目标镜像集，按需加密并生成新的 Targets/Snapshot/Timestamp 元数据发给 Primary（第 453–456 行）。

车内侧第 552–564 行 §5.4.2.2–5.4.2.4 要求 Primary 从安全来源加载当前时间、对全部目标元数据做完整验证、下载并校验镜像哈希（Director Targets 元数据中声明的哈希；若同一镜像有多个哈希则全部校验）。第 482、491、651–670 行区分完整验证与部分验证：Primary 必须完整验证，Secondary 至少部分验证且须持有 Director 的 Root 与 Targets 元数据；完整验证的核心是第 670 行所述「Director 的 Targets 镜像元数据与 Image 仓库相同镜像的元数据一致」，第 687–694 行进一步要求比对 `length`、哈希、SHALL-match 自定义字段（如 hardware identifier、release counter）、release counter 单调性，任一步失败时 ECU 返回错误码，特定攻击类型应返回对应错误码（rollback、freeze、arbitrary software 等）。

### 2.4 时间服务器条款的版本边界

[best-practices.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/deployment/best-practices.md) 第 85–87 行说明时钟过快会把有效元数据判为过期、过慢则允许冻结或重放旧元数据；无安全时钟的 Primary 须经外部安全手段获取准确时间，Secondary 使用 Primary 的时间消息。第 89–95 行推荐 NTPv4（RFC 5905）+ NTS（RFC 8915）并遵循 BCP 223 / RFC 8633，要求丢弃 NTP mode 6/7 包；Roughtime 可用，民用 GPS 不应作为安全时间源。第 97–123 行给出时间源公钥在 Director Root/Targets 元数据中的条件性要求、Primary 验时后向 Secondary 分发 attested time、验时失败时不覆盖当前时间并跳转版本报告。

版本差异须注意：同文件第 869、889、923 行记录 Uptane 2.0.0 起已从标准正文移除对专门「Uptane Time Server」的强制引用，改为要求使用可靠安全时间源，时间服务器实现细节移至部署最佳实践；因此 2.1.0 文档核对时应写「外部安全时间源/时间服务器方案」，不能写成 2.1.0 仍强制内置 Uptane Time Server。

## 3. 检测观测与核对清单

| 层次 | 信号与字段 | 误报边界 |
| --- | --- | --- |
| TUF 元数据版本 | `root.json` 按 `{v}.root.json` 逐版本请求；`timestamp.json` 版本相等/下降；`snapshot.json` 声明版本低于可信值 | 相等版本属正常中止（不算攻击）；时钟回拨与缓存未刷新会产生同类版本序列 |
| TUF 签名与过期 | 未知或重复 `<KEYID>`、`<THRESHOLD>` 未满足、`expires <= fixed update start time`；`root` 新旧双签名缺失 | 上线前预发布密钥轮换演练、离线调试环境使用过期样本会误报 |
| TUF 一致快照与目标 | 版本化 `{version}.snapshot.json`/`{version}.{role}.json`；`{hash}.{name}` 目标前缀；`length`/`hashes` 不符 | 客户端实现差异（非一致快照仓库）不产生前缀路径；代理缓存可能重复请求 |
| Uptane Director/Image | 同一镜像在 Director 与 Image 的 `length`/哈希/自定义字段不一致；`release counter` 回退；`hardware identifier` 不匹配 | 部分验证 Secondary 无 Snapshot 元数据，无法做 mix-and-match 全链核对；加密镜像需先区分加密/明文哈希 |
| Uptane 清单与时间 | ECU 版本报告 `nonce`/`counter` 复用；Primary 与 Secondary 签名与库存 ECU 密钥不符；attested time 不前进或验时失败 | 车辆离线复报、工厂重新灌装 ECU 密钥需与库存变更单核对；GPS 不可信源按最佳实践排除 |
| 日志与异常映射 | python-tuf 侧 `UnsignedMetadataError`、`BadVersionNumberError`、`EqualVersionNumberError`、`ExpiredMetadataError`、`LengthOrHashMismatchError`（详见既有检测映射） | python-tuf 不输出结构化审计日志，异常是否被宿主记录由应用决定；本地缓存可被篡改，单看文件不足以证明更新成功 |

### 3.1 核对顺序与记录口径

1. 先比对元数据版本与过期时间，识别回调、版本相等与过期元数据。
2. 再验签名阈值、`<KEYID>` 唯一性与根轮换链，识别中间根缺失或双签名不完整。
3. 最后比对 Director/Image 的目标元数据、目标哈希与 `release counter`。
4. 把「签名失败」「版本单调性破坏」「回滚计数 / nonce 复用」「时间源验时失败」分别记录，不合并为单一告警。
- 占位符与示例约束：实验台元数据使用 `<REPO_URL>`、`<ECU_ID>`、`<VIN>`、`<TIME_SOURCE>` 等尖括号占位符，地址仅用回环或 `192.0.2.0/24` 文档网段；不写入真实车辆标识、真实密钥与真实 OTA 端点。
- 隔离核对输入：仅以离线生成的最小化元数据样本对照版本号、签名阈值、`expires` 与双仓库目标哈希，不连生产 OTA 服务；时间源条款按 2.1.0「外部安全时间源」口径核对。
- ATT&CK ID：写卡时核对（本页提供规范条款与字段口径，不强行映射 technique ID）。
- 版本核对项：TUF 规范以 `v1.0.35` 为准，Uptane 以 `2.1.0` 定版文档为准；不同实现若引用 TAP 或 Uptane 2.0.0 之前的时间服务器条款，须在写卡时重新核对。
- 检出与记录分离：元数据验证失败只代表更新决策被拒，不等于设备已被控制；需结合目标文件安装结果独立判断。

## 4. 来源与许可

- 来源 1：theupdateframework/specification（<https://github.com/theupdateframework/specification>），库内 [上游原文/tuf-spec-v1.0.35/](上游原文/tuf-spec-v1.0.35/)；版本 tag `v1.0.35`，提交 `7cccae7119441aa92ec4b65f2a17104ccc03ca88`；取得 2026-12-24；许可 Community Specification License 1.0（[LICENSE.md](上游原文/tuf-spec-v1.0.35/LICENSE.md)），引用须保留名称、版本与来源署名，独立归档不并入自写 MIT 内容。
- 来源 2：uptane/uptane.github.io（<https://github.com/uptane/uptane.github.io>，在线标准 <https://uptane.github.io/docs/2.1.0/standard/uptane-standard>），库内 [上游原文/uptane-docs-2.1.0/](上游原文/uptane-docs-2.1.0/)；版本 2.1.0，固定提交 `bcdb93c6237d28b0a0a6fc96b3a464af78ea598d`；取得 2026-12-24；许可 Apache License 2.0 与 MIT License（[LICENSE](上游原文/uptane-docs-2.1.0/LICENSE)、[LICENSE-MIT](上游原文/uptane-docs-2.1.0/LICENSE-MIT)）。
- 复用来源：python-tuf v7.0.1 专题 [TUF元数据验证与更新边界](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/README.md)，提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`，Apache-2.0 / MIT 双许可；仅链引用，不重复源码。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录规范条款用于工业 OTA 分发元数据机制与检测字段核对，不部署仓库、不生成签名密钥、不接真实车辆或设备。
- 证据状态：静态摘录。

## 5. 检查卡：分发元数据核验与检测规则方向

适用系统与版本：TUF 规范 v1.0.35、Uptane 2.1.0、python-tuf v7.0.1 兼容的 OTA 分发仓库与客户端；`jq` 1.6+、`openssl` 1.1/3.x ｜ 权限与前提：仅读取离线复制的元数据与签名样本，不连接生产 OTA 服务，不生成或导入真实签名密钥 ｜ 完整命令：见下方离线元数据版本、签名结构与目标哈希核对命令 ｜ 预期输出或字段样例：`timestamp`/`snapshot`/`targets` 的 `_type`、`version`、`expires`、`signatures[].keyid`；Director 与 Image 目标 `length`/`hashes`/`release counter` 一致性 ｜ 失败或空结果判据：元数据缺失或 JSON 解析失败不等于攻击；签名数低于 `<THRESHOLD>`、版本回退/相等、`expires` 早于固定更新起始时间、Director 与 Image 声明不一致需分级记录 ｜ 对应事件与日志字段：无统一标准审计事件，记录更新作业号、`<ECU_ID>`、元数据角色与版本、验签错误码、时间源状态，日志占位 `<OTA_LOG>`、`<META_DIR>` ｜ 来源与许可：见第 4 节上游规范与标准条目，自写补写 MIT ｜ 证据状态：文档核对

### 完整命令

以下命令只读取离线目录 `<META_DIR>` 中的元数据副本，输出用于人工核对与规则字段确认；密码学验签仍须由 `python-tuf` 或设备端验证器完成，`jq`/`openssl` 不替代完整客户端流程。

```bash
# 1) 元数据文件与 JSON 可读性（缺失或截断即视为样本不完整）
ls -l <META_DIR>/timestamp.json <META_DIR>/snapshot.json <META_DIR>/targets.json <META_DIR>/*.root.json
jq empty <META_DIR>/timestamp.json <META_DIR>/snapshot.json <META_DIR>/targets.json

# 2) 顶层类型、版本、过期时间与签名数量
jq -r '[.signed._type, .signed.version, .signed.expires, (.signatures | length)] | @tsv' \
  <META_DIR>/timestamp.json <META_DIR>/snapshot.json <META_DIR>/targets.json

# 3) 根角色阈值、keyids 与根版本链（字段名以 metadata 规范为准）
jq -r '.signed.roles | to_entries[] | [.key, .value.threshold, (.value.keyids | join(","))] | @tsv' <META_DIR>/1.root.json
ls <META_DIR>/*.root.json | sed 's#.*/##' | sort -V

# 4) timestamp 声明的 snapshot 版本，与 snapshot 自身版本对比
jq -r '.signed.meta["snapshot.json"].version // empty' <META_DIR>/timestamp.json
jq -r '.signed.version' <META_DIR>/snapshot.json

# 5) top-level targets 目标长度与哈希（Uptane 需再与 Director Targets 对照）
jq -r '.signed.targets | to_entries[] | [.key, .value.length, (.value.hashes.sha256 // "")] | @tsv' <META_DIR>/targets.json

# 6) 签名 keyid 去重检查（重复 keyid 只计一次，不得满足阈值）
jq -r '.signatures[].keyid' <META_DIR>/timestamp.json | sort | uniq -c
```

### 预期输出或字段样例

```text
timestamp	7	2027-01-01T00:00:00Z	2
snapshot	41	2027-01-01T00:00:00Z	2
targets	12	2027-01-01T00:00:00Z	2
root	3	2028-01-01T00:00:00Z	2
snapshot.json 40
41
```

- 正常序列：`root`、`timestamp`、`snapshot`、`targets` 版本自根向下逐级递增或相等（规范允许相等并正常中止）；`expires` 晚于本次固定更新起始时间；`signatures[].keyid` 去重后数量不小于对应角色阈值。
- Uptane 双仓库：同一镜像在 Director 与 Image 的 `length`、`hashes` 与 SHALL-match 字段一致，`release counter` 不下降，ECU 版本报告中的 `nonce`/`counter` 不复用。

### 失败或空结果判据

- `jq: error` 或 `No such file`：元数据副本缺失、路径错误或被截断；先补齐样本，不据此判定签名攻击。
- 签名 keyid 去重数低于 `<THRESHOLD>`，或出现不在可信根内的 keyid：按任意软件攻击方向记录，并与根轮换/密钥发布记录核对。
- 新 `timestamp` 版本等于或低于可信版本：相等属规范定义的中止，需结合时钟、缓存与回滚攻击区分；`snapshot` 声明版本低于可信 `timestamp` 声明值按回滚攻击记录。
- `expires` 早于固定更新起始时间：按冻结/时间源异常记录，先核对 NTP/NTS/时间服务器与本地时钟。
- Director 与 Image 目标哈希、长度或 `release counter` 不一致：记录混合搭配/降级信号，结合加密镜像与自定义字段差异排查。
- `ls` 为空或无输出：未取得离线元数据样本；本卡不据此给出结论。

### 对应事件与日志字段

- 分发侧：`<OTA_LOG>` 记录作业号、`<ECU_ID>`、目标版本、元数据角色与版本、`signature_ok`、`time_source_status`、`error_code`；设备端错误码对应 python-tuf 的 `UnsignedMetadataError`、`BadVersionNumberError`、`EqualVersionNumberError`、`ExpiredMetadataError`、`LengthOrHashMismatchError`（见既有检测映射）。
- 时间源侧：NTP/NTS 同步状态、时间跳变、验时失败；不记录真实 VIN/ECU 标识，仅用 `<ECU_ID>`、`<VIN>` 占位。
- 规则方向：对「签名阈值不满足」「版本下降」「过期早于更新起始时间」「双仓库哈希不一致」「nonce/counter 复用」分别建规则与告警级别，不合并成单一“OTA 失败”；把根轮换与预发布演练纳入白名单。
- 误报边界：离线调试样本过期、计划内密钥轮换、缓存未刷新、时钟回拨/时区配置错误、客户端非一致快照实现与加密镜像哈希差异需先排除。
