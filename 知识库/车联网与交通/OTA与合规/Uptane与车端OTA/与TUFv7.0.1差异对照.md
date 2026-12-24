# Uptane 2.1.0 与 python-tuf v7.0.1 差异对照（R-DEEP-087）

## 1. 标题与范围

对照车规标准 Uptane 2.1.0 与通用 TUF 参考实现 python-tuf `v7.0.1`（提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`）：指出哪些语义可直接复用、哪些车端专属要求必须由实现者补齐，避免把通用 TUF 客户端当作已符合 Uptane 的实现。Uptane 条款拆解见 [机制与源码拆解.md](机制与源码拆解.md)，上游原文与校验见 [上游原文/README.md](上游原文/README.md)。

- 证据状态：**静态摘录**。只读标准文本与参考实现源码，未部署仓库、未运行 `Updater`、未生成签名密钥或车辆清单。
- 安全边界：仅用于离线差异核对与隔离实验台设计，不对接生产 OTA 服务。

## 2. 差异总表

| 维度 | Uptane 2.1.0 标准 | python-tuf v7.0.1 实现 | 结论与写卡注意 |
| --- | --- | --- | --- |
| 仓库拓扑 | 强制 Director + Image 双仓库：Director 在线生成元数据、查询私有库存；Image 人工低频更新并按委托链授权（[uptane-standard.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md) 417–439 行） | 单仓库模型，顶层角色固定为 `TOP_LEVEL_ROLE_NAMES = {_ROOT, _TIMESTAMP, _SNAPSHOT, _TARGETS}`（[_payload.py](上游原文/python-tuf-v7.0.1/tuf/api/_payload.py) 第 44 行） | 需由车端集成方实现双仓库与仓库映射元数据（标准 §5.2.6 第 376 行），不能直接复用单一 `Updater` 实例 |
| 委托 | Image 仓库可有委托并按优先级排序；Director 明确不允许委托（[uptane-standard.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md) 335–337、743 行） | 支持普通委托与 succinct hash bin 委托，先序深度优先遍历并受 `max_delegations`（默认 32）约束（[updater.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/updater.py) 507–575 行） | 通用委托遍历能力只能用于 Image 仓库；Director 路径必须禁止委托，否则破坏 §5.4.4.6 第 743 行 |
| 验证层级 | Primary 必须完整验证，Secondary 若不能完整验证则至少部分验证（[uptane-standard.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md) 482、651、655–694 行） | 单一 `TrustedMetadataSet` 严格按 root → timestamp → snapshot → targets → 委托 targets 顺序加载（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 94–529 行） | 部分验证 Secondary 按标准 §5.4.4.1 只校验时间 + Director Targets，且构建期须预置 Director Root/Targets（第 491 行）；python-tuf 无此裁剪模式 |
| 双仓库一致性 | 完整验证须比对 Director 与 Image 同名镜像的 `length`/`hashes`、SHALL-match 自定义字段与 `release counter` 单调性（[uptane-standard.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md) 687–693 行） | `update_delegated_targets()` 仅按单个委托者的快照条目与签名加载目标元数据，无跨仓库元数据比对（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 396–452 行） | 该检查是 Uptane 抵御 Director 密钥泄露的关键，必须在车端集成层新增，不能指望上游自动完成 |
| 车端自定义字段 | `release counter`（第 321 行）、`hardware identifier`（第 322 行）、Director 必填 ECU 标识符（第 331 行）、加密镜像信息（第 324–327 行） | `TargetFile.custom` 仅返回 `custom` 字典，不做解释或校验（[_payload.py](上游原文/python-tuf-v7.0.1/tuf/api/_payload.py) 1575–1581 行）；`MetaFile` 的 `length`/`hashes` 可选（第 799–921 行），`TargetFile` 两者必填且强制校验（第 1539–1689 行） | python-tuf 的通用长度/哈希校验可直接用于镜像二进制；`release counter`、`hardware identifier`、ECU 标识符语义须由车端代码解释并强制 |
| 车辆清单与防重放 | Primary 汇车辆版本清单；Director 核对库存 ECU、Primary/Secondary 签名与 `nonce`/`counter` 未复用（[uptane-standard.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md) 445–452、510–533 行） | 无车辆清单、库存数据库或 `nonce`/`counter` 防重放概念；`Updater.refresh()` 仅刷新元数据（[updater.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/updater.py) 150–177 行） | 清单生成、ECU 身份密钥与 Director 库存核对须在车端与服务端单独实现 |
| 时间与冻结判据 | 安全时间源（2.1.0 已移除强制内置 Time Server，见 [best-practices.md](上游原文/uptane-docs-2.1.0/versioned_docs/version-2.1.0/deployment/best-practices.md) 85–123 行）；`expires` 早于安全时间即报 freeze attack（标准第 708、718、730、742 行） | `TrustedMetadataSet` 构造时固定 `reference_time = datetime.now(timezone.utc)`（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 119 行），`Signed.is_expired()` 判 `reference_time >= expires`（[_payload.py](上游原文/python-tuf-v7.0.1/tuf/api/_payload.py) 251–264 行） | 参考实现的时钟来自宿主系统，不验证外部安全时间源或 attested time；车端需接入可证明的安全时间并在验证前传入统一参考时间 |
| 根轮换与版本判据 | 新根须由旧根与新根阈值共同签名、版本恰为 N+1；Timestamp 版本不下降、Snapshot 条目不删不降（标准第 704–709、717、727–729 行） | `update_root()` 用旧根 `verify_delegate` + 新根自验并要求 `version == old + 1`（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 178–214 行）；`update_timestamp()` 版本相等抛 `EqualVersionNumberError`（第 216–280 行）；`update_snapshot()` 检查旧条目不删不降（第 288–379 行） | 核心密码学与回滚语义一致，可复用；但标准对 Timestamp 相等版本未要求报错（只要求「小于等于」，第 717 行），python-tuf 更严格，写检测规则时不可混用两份口径 |
| 中间元数据与恢复 | 更新失败不应使 ECU 不可恢复（标准第 653 行）；Timestamp/Snapshot 密钥轮换时删除旧元数据以恢复快进攻击（第 709 行） | 允许过期 Root/Timestamp/Snapshot 作为中间态推进下一次回滚比较，在最终检查时阻断后续加载（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 84、199–206、274–278、365–379 行） | 恢复性设计方向一致；快进恢复在 python-tuf 侧由调用方删除本地缓存实现，车端需显式落地 |
| 慢速检索与下载监控 | 所有 ECU 须监控元数据/镜像下载速度，低于阈值时通过车辆版本清单向 Director 告警（标准第 478 行） | `Urllib3Fetcher` 有 `socket_timeout = 30` 与分块读取，超时映射为 `SlowRetrievalError`；无「按速率阈值向服务端告警」的清单通道 | 超时不等于速率告警；车端需补充速率统计与清单上报 |
| 规范版本 | Uptane 2.1.0 基于 TUF 1.0.x 关键语义并按车端威胁模型扩展 | `SPECIFICATION_VERSION = ["1", "0", "31"]`（[_payload.py](上游原文/python-tuf-v7.0.1/tuf/api/_payload.py) 第 43 行） | 版本声明属 TUF 1.0.31 系列，可作为实现参考基线；具体 Uptane 扩展不在该规范版本号内 |

### 2.1 关键函数与条款路径对照

| 功能点 | Uptane 2.1.0 条款 | python-tuf v7.0.1 函数与行号 | 差异要点 |
| --- | --- | --- | --- |
| 根轮换 | §5.4.4.3 第 700–709 行：`VERSION_NUMBER.FILENAME.EXT`、旧根+新根双阈值、快进恢复 | `TrustedMetadataSet.update_root()`（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 178–214 行）、`Updater._load_root()`（[updater.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/updater.py) 381–425 行） | 语义可复用；`_load_root()` 把 HTTP 403 与 404 均视为「无更多根」的停止信号，写检测口径时须标注 |
| 时间戳与冻结 | §5.4.4.4 第 711–718 行：版本不下降、`expires` 晚于安全时间 | `update_timestamp()`（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 216–280 行）、`_check_final_timestamp()`（第 282 行） | python-tuf 对相等版本抛 `EqualVersionNumberError`，比标准「小于等于」更严格 |
| 快照与 mix-and-match | §5.4.4.5 第 720–730 行：哈希/版本与 Timestamp 一致、旧 Targets 条目不删不降 | `update_snapshot()`（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 288–379 行） | 核心防回滚一致；过期或版本错配的快照先加入集合作中间态再阻断目标元数据 |
| 目标元数据 | §5.4.4.6 第 732–745 行：版本等于快照声明、Director 不得有委托、ECU 标识符唯一 | `update_delegated_targets()`（[trusted_metadata_set.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py) 396–452 行） | 参考实现无 ECU 标识符、Director 禁止委托或车辆存在性检查 |
| 镜像下载与校验 | §5.2.3.1、§5.4.4.2 第 690 行：`length`/哈希与自定义字段 | `Updater.download_target()`（[updater.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/updater.py) 247–307 行）、`TargetFile.verify_length_and_hashes()`（[_payload.py](上游原文/python-tuf-v7.0.1/tuf/api/_payload.py) 1667–1678 行） | 二进制长度/哈希可复用；`TargetFile.custom` 不解释 `release counter` 与 `hardware identifier` |
| 委托解析 | §5.4.4.7 第 747–758 行：按 Image 仓库委托优先级递归、终止委托语义 | `_preorder_depth_first_walk()`（[updater.py](上游原文/python-tuf-v7.0.1/tuf/ngclient/updater.py) 507–575 行） | 可用于 Image 仓库；Director 路径必须禁用委托 |

### 2.2 错误语义与检测口径差异

| 情形 | Uptane 2.1.0 语义 | python-tuf v7.0.1 行为 | 检测写卡注意 |
| --- | --- | --- | --- |
| Timestamp 版本相等 | §5.4.4.4 第 717 行要求previous ≤ new，相等不构成回滚 | `update_timestamp()` 抛 `EqualVersionNumberError`，`Updater._load_timestamp()` 吞掉并直接返回 | 不可把 `EqualVersionNumberError` 写成 Uptane 回滚攻击告警 |
| 过期中间元数据 | §5.4.4 第 653 行要求失败后仍可再次更新 | Root/Timestamp/Snapshot 允许先加入集合作中间态，最终检查时阻断后续加载 | 记录「中间态加载」与「最终拒绝」两个阶段，不直接等同于已安装 |
| 快进攻击恢复 | §5.4.4.3 第 709 行要求 Timestamp/Snapshot 密钥轮换时删除旧元数据 | 删除本地缓存由调用方负责，`_load_root()` 在 403/404 时停止轮换循环 | 车端需显式实现旧缓存清理并留审计记录 |
| 慢速检索 | §5.4 第 478 行要求低于速率阈值时经车辆清单告警 | `Urllib3Fetcher` 超时映射为 `SlowRetrievalError`，无速率阈值清单通道 | 超时与速率告警是两个不同原因域，不可互相替代 |

### 2.3 检测日志字段与口径对照

| 观测对象 | python-tuf v7.0.1 可直接观测的字段/异常 | Uptane 2.1.0 需额外设计的字段/告警 | 混用风险 |
| --- | --- | --- | --- |
| 根轮换 | `update_root()` 的版本递增与旧根+新根验签结果、`_load_root()` 的 403/404 停止点 | Director 与 Image 各自根链及仓库映射元数据（§5.2.6 第 376 行） | 只观测单一 `Updater` 的根轮换会漏掉另一仓库的密钥轮换 |
| 元数据过期 | `reference_time >= expires`、`TUFExpiredError` 类异常 | 外部安全时间源取值与证明方式、`expires <=` 安全时间的 freeze attack 判据（第 708、718、730、742 行） | 宿主系统时钟漂移会把合法更新误报为冻结攻击 |
| 版本单调性 | `EqualVersionNumberError`、`update_snapshot()` 旧条目不删不降 | `release counter` 单调性与 SHALL-match 自定义字段（第 321、687–693 行） | 不能把 `EqualVersionNumberError` 当作 Uptane 版本回滚 |
| 目标与镜像 | `TargetFile.length`/`hashes` 校验失败、`download_target()` 错误 | `hardware identifier`、Director 必填 ECU 标识符与双仓库同名镜像一致性 | 二进制哈希通过不代表目标适配本车或来自合法 Director |
| 车辆状态 | 无对应概念 | 车辆版本清单、`nonce`/`counter` 防重放、慢速检索速率告警（第 445–452、478 行） | 缺少清单通道时无法区分合法离线复报与清单重放 |

## 3. 复用边界与核对顺序

1. **可直接复用的部分**：根的双阈值逐版本轮换、角色验签阈值、版本单调性、过期检查、一致快照 `{version}.{role}.json` 与 `{hash}.{name}` 目标路径、下载长度上限与落盘前长度/哈希校验。
2. **必须新增的车端部分**：Director/Image 双仓库与仓库映射元数据、Primary 完整验证中的双仓库 Targets 比对、`release counter` 与 `hardware identifier` 校验、车辆版本清单、`nonce`/`counter` 防重放、ECU 身份密钥、安全时间源与慢速检索告警。
3. **不可混用的口径**：python-tuf 对 Timestamp 相等版本抛 `EqualVersionNumberError` 而标准只要求不下降；`TargetFile.custom` 在参考实现中不解释语义；部分验证 Secondary 不加载 Snapshot/Image 元数据，因此不能用完整验证的日志序列判断其是否合规。
4. **写卡核对项**：`release counter` 与 `hardware identifier` 在自定义元数据中的确切键名由实现/部署约定决定，标准仅规定语义与 SHALL-match 要求；具体 ECU 错误码数值与日志字段由车端实现定义。

- 占位符与示例约束：仅使用 `<ECU_ID>`、`<VIN>`、`<REPO_URL>`、`<RELEASE_COUNTER>`、`<TIME_SOURCE>`；地址用回环或 `192.0.2.0/24` 文档网段，不写真实车辆标识、签名密钥或 OTA 端点。
- ATT&CK ID：写卡时核对（本页只做标准与实现差异对照，不强行映射 technique ID）。

### 3.1 车端集成核对清单（未执行）

1. 核对仓库映射元数据（标准 §5.2.6 第 376 行）是否明确 Director 与 Image 两个仓库的可信角色与路径。
2. 核对 Primary 的完整验证是否在加载 Director Targets 后继续检查 Image 仓库并完成 §5.4.4.2 第 10–12 步比对。
3. 核对部分验证 Secondary 是否仅预置 Director Root/Targets 且不在日志中误报「缺少 Snapshot」。
4. 核对 `release counter` 与 `hardware identifier` 的自定义字段键名、SHALL-match 区段与单调性判定是否与发布端一致。
5. 核对车辆版本清单中 Primary/Secondary 签名、ECU 标识符唯一性与 `nonce`/`counter` 防重放是否由 Director 实际执行。
6. 核对安全时间源（NTPv4+NTS 或 Roughtime 等可证明来源）与下载速率告警是否独立于宿主系统时钟与超时设置。
7. 核对 Timestamp 相等版本处理：若车端沿用 python-tuf 的 `EqualVersionNumberError`，检测规则不得把它当作 Uptane 标准规定的回滚攻击。

## 4. 来源与许可

- 来源 1：uptane/uptane.github.io（<https://github.com/uptane/uptane.github.io>），[上游原文/uptane-docs-2.1.0/](上游原文/uptane-docs-2.1.0/)；版本 2.1.0 / `bcdb93c6237d28b0a0a6fc96b3a464af78ea598d`；取得 2026-12-24；许可 Apache-2.0 与 MIT（`LICENSE`、`LICENSE-MIT`）。**独立归档，不并入自写 MIT 内容**。
- 来源 2：theupdateframework/python-tuf（<https://github.com/theupdateframework/python-tuf>），[上游原文/python-tuf-v7.0.1/](上游原文/python-tuf-v7.0.1/)；版本 `v7.0.1` / `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`；取得 2026-12-24；许可 Apache-2.0 / MIT（`LICENSE`、`LICENSE-MIT`）。**独立归档，不并入自写 MIT 内容**。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态对照标准条款与参考实现源码，不安装、不运行、不接真实车辆或 OTA 服务。
- 证据状态：静态摘录。
