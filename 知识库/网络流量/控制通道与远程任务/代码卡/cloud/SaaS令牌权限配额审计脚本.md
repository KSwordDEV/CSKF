# SaaS 通道令牌最小权限、配额与审计检查脚本（R-C2X-128）
语言/运行时：Python 3.11+（仅标准库脚本 audit_saas.py，UTF-8 无 BOM 单文件） ｜ 平台与架构：Linux、Windows、macOS（x86_64/arm64 跨平台；CI、pre-commit 与测试账号离线巡检） ｜ 依赖与版本：Python 3.11+ 标准库（argparse、json、math、os、re、sys、pathlib、datetime、typing），无第三方包；可选 jq 1.7+ 校验示例 JSON ｜ 前提与权限：仅已授权隔离靶场或自有配置仓库；<MANIFEST> 与 <POLICY> 为自有 JSON 配置且 token 只写环境变量名；普通用户读权限，输出目录可写（POSIX 报告建议 0600）；离线运行，不访问网络，不读取也不打印 token 值 ｜ 动作：argparse 读 <MANIFEST> 与 <POLICY> → 凭据键/带凭据 URL 检查 → scopes 子集与危险 scope 检查 → 配额与最小间隔检查 → TTL/轮换/专用账号检查 → audit_log/retention/alert_on 检查 → token_env 格式与环境变量存在性检查 → 输出 JSON findings（severity、check、channel、fix）并按 high/medium 退出 2、全通过或仅 low 退出 0、参数/输入错误退出 1 ｜ 占位符：<MANIFEST>、<POLICY>、<REPORT_PATH>、<SAFETY_FACTOR>、<MAX_ROTATE_DAYS>、<CONFIG_FILE>、<LOG_LEVEL> ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-128，面向防守方、SOC/平台安全工程师与隔离靶场学习者，给出一份完整可运行的单文件 Python 3.11 脚本 `audit_saas.py`（保存时编码为 UTF-8 无 BOM）。它的用途是在 CI 门禁、pre-commit 钩子和测试账号定期巡检中，对「使用 SaaS API 作为任务/消息通道的客户端配置」做**离线静态体检**：在配置进入执行环境之前，发现明文凭据落盘、过宽权限、超额速率、长期不轮换令牌、共用个人账号、审计盲区与缺失告警。它本身不连接任何 SaaS 平台、不验证令牌真伪、也不修改远端权限，所有判定只基于两份自有 JSON 文件（清单 `<MANIFEST>` 与策略 `<POLICY>`）和当前进程环境变量的**键名是否存在**。

在云与 SaaS 通道中，合法令牌若同时具备通配权限、长期 `offline_access` 刷新能力、共享人工账号身份与关闭审计的通道，一旦被从配置文件、CI 日志或工作目录窃取，攻击者就能直接以「有效云账号」身份调用 API。本卡从防守侧把这类风险拆成可机器判定的静态门禁项，与库内 [Slack频道轮询与回复](Slack频道轮询与回复.md)、[GitHub议题Gist与Actions轮询](GitHub议题Gist与Actions轮询.md)、[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md) 等 SaaS 通道卡配合使用：那些卡说明客户端如何在运行期消费令牌与 scope，本卡说明上线前如何用策略约束令牌的权限、速率、寿命和审计条件。

边界与安全约束：

- **只离线、不联网、不改远端。** 源码不导入 `socket`、`urllib`、`http.client`、`requests` 或任何 SDK，不建立套接字、不发起 DNS/HTTP/TLS 请求，也不吊销或轮换远端令牌。报告中给出的 `fix` 字段是供人阅读的中文修复指引，由操作者在授权后台或配置仓库中手工执行。
- **不读取、不打印 token 值。** 脚本只用 `token_env_name in os.environ` 判断环境变量键是否存在，从不调用 `os.environ[token_env]` 或 `os.environ.get(token_env)` 读取令牌内容；日志与报告只输出环境变量**名字**。manifest 中一旦出现疑似明文凭据的键、URL `user:pass@`、查询串令牌参数或 `Bearer <值>` 字面量，报告只记录字段路径（如 `channels[0].endpoint`），绝不回显原始字符串。
- **输入与策略是自有配置。** `<MANIFEST>` 描述待上线的通道清单（`channels` 数组），`<POLICY>` 描述组织允许的最小 scope 白名单、平台配额、最大 TTL 与危险 scope 例外白名单。示例只使用逻辑通道名、`lab.test` 保留域语义和占位环境变量名，不含真实域名、公网 IP、账号 ID、令牌或密钥。
- **证据状态为 `文档核对`。** 本卡依据 RFC 9700（BCP 240，库内已归档文本）第 2.3、4.14 节、OAuth/HTTP 标准条款、Python 3.11 标准库行为与 R-C2X-D02 公共约定静态编写核对；编写过程**未执行** `py_compile`、未运行 `audit_saas.py`、未在 CI/pre-commit 实际接入、未连接任何 SaaS 平台，因此不标 `靶场实测`。下方 `校验：` 给出读者在隔离环境应执行的离线验证步骤与预期退出码。

配置注入、JSON Lines 日志字段与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../../项目文档/写作规范.md)。退出码方面按 R-C2X-128 清单行约定覆盖 D02 默认值（见下文第 2 条），本卡不修改 D02 公共文件。机制背景可对照 [云身份与OAuth滥用检测映射](../../../../云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [文件与历史记录凭据搜索-T1552](../../../../身份权限/凭据获取与身份攻击/文件与历史记录凭据搜索-T1552.md)。

### 调用链关键约定与易错点

1. **`argparse` 默认退出码是 2，必须改写为 1。** 标准库 `argparse.ArgumentParser.error()` 默认调用 `self.exit(2, ...)`。本卡清单行把「退出 2」保留给「存在 high/medium findings」，把「参数错误」规定为退出 1。如果直接使用默认 `ArgumentParser`，一个拼错的 `--manfiest` 或漏值的 `--policy` 会返回 2，CI 会把它误当成「审计出高危问题」或按普通失败重试。本卡用子类 `ExitOneParser` 重写 `error()` 抛出 `AuditError`，由 `main()` 统一返回 1；只有显式 `--help` 仍按 `argparse` 原逻辑退出 0。
2. **退出码只用 0、1、2，覆盖 D02 第 5.1 节默认分类。** D02 默认把 2 定义为网络错误、3 为校验失败、4 为权限不足；R-C2X-128 清单行明确要求「存在 high/medium 退出码 2，通过退出 0，参数错误退出 1」，且脚本离线不访问网络。因此本卡只返回 `0`（通过，或只有 `low` 提示项）、`2`（存在 `high` 或 `medium` finding）、`1`（命令行参数、占位符阈值、输入文件不存在/不可读/超限、JSON 语法/BOM/重复键/顶层非对象、策略文件结构非法、报告文件写入失败等「未能完成审计」的错误）。`stderr` 日志的 `err` 字段仍保留 `E_ARG`、`E_JSON`、`E_NOT_FOUND`、`E_PERM`、`E_VERIFY` 等 D02 短码说明具体原因，`rc` 字段与进程退出码一致（0/1/2）。
3. **「输入文件坏了」退出 1，「配置不合规」进 findings 退出 2。** 区分这两类边界是门禁脚本可运维的关键：文件本身不是合法 JSON（含 BOM、重复键、`NaN`、顶层不是对象、超 1 MiB），或 `policy.json` 缺少合法的 `quota_per_min`/`max_ttl_days`/`channels` 结构，属于**无法依据策略做判断**的参数/输入错误，抛 `AuditError` 退出 1；而 manifest 某条通道写错了 `scopes`、`retention_days` 或 `dedicated_account`，属于**审计结论本身**，逐条记为 finding 并继续检查其余通道，最后按是否有 high/medium 决定退出 2 还是 0。唯一例外是 `manifest.channels` 顶层字段缺失、非数组或为空数组，这表示清单结构无法解析为通道列表，按 `E_VERIFY` 退出 1。
4. **四层合并顺序与 `<MANIFEST>`/`<POLICY>` 必填。** 对 5 个本卡占位符与 `<LOG_LEVEL>` 统一按「命令行参数 > `CSKF_*` 环境变量 > `<CONFIG_FILE>` JSON 字段 > 代码内默认值」合并。`manifest`（`--manifest` / `CSKF_MANIFEST` / `manifest`）与 `policy`（`--policy` / `CSKF_POLICY` / `policy`）没有代码默认值，三层都没给则退出 1；`report_path`（`--report` / `CSKF_REPORT_PATH` / `report_path`）默认空串表示只写 stdout；`safety_factor` 默认 `0.8` 且只允许 `(0, 1]`；`max_rotate_days` 默认 `30` 且只允许整数 `1..3650`。`<CONFIG_FILE>` 路径按 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析：默认 `./cskf.json` 不存在时跳过文件层，显式指定 `--config` 或设置 `CSKF_CONFIG` 后文件不存在则退出 1。
5. **`token_env` 只能是环境变量名；凭据扫描正则不能误伤 `token_env`。** 环境变量名须匹配 `^[A-Za-z_][A-Za-z0-9_]{0,127}$`（字母或下划线开头，后跟字母、数字、下划线，上限 128 字符），直接填令牌值、带空格、`$TOKEN` 或 `${TOKEN}` 都会被判 `high`（`token_env_invalid`）。敏感键正则 `SENSITIVE_KEY_RE` 写成 `r"(^|_)(token|secret|password|api_key)$"` 并按大小写不敏感匹配，能抓住 `token`、`access_token`、`client_secret`、`db_password`、`api_key`，但**不会**匹配合法字段 `token_env`（因为 `token` 后还有 `_env`，不满足末尾 `$`）。如果把正则写成 `re.search(r"token|secret|password", key, re.I)`，每个正常条目都会被误报明文凭据——这是实现此类扫描器最常见的自伤 bug。
6. **URL 与字面量凭据识别只报路径不报值。** 脚本递归遍历每个条目的嵌套 dict/list（深度上限 32 层，超限按输入异常退出 1）：对字符串值依次匹配带 userinfo 的 URL（`scheme://user:pass@host` 或 `scheme://token@host`）、URL 查询串敏感参数（`?token=`、`&access_token=`、`&password=`、`&api_key=` 等）和 `Bearer <长串>` 字面量。命中时 `fix` 文本只写「字段路径 + 清理动作」，不把含凭据的 URL 或令牌片段复制进报告、`fix` 或日志；这样即使报告被提交到工单系统也不会二次扩散凭据（T1552.001 防线）。若怀疑令牌已经写入过 manifest，修复指引必须包含**吊销并轮换令牌**，仅仅从文件里删掉字符串不能消除已泄漏凭据的风险。
7. **缺环境变量只报缺失，且只查键不读值。** `name in os.environ` 只检查环境块里有没有这个键，即使该环境变量被设成空字符串也算「已设置」，脚本全程不会接触变量内容。是否把缺失当成阻断项由 `policy.require_token_env_present`（布尔值，默认 `false`）决定：`false` 时缺环境变量记 `low`（`token_env_missing`），适合尚未注入密钥的 pre-commit/PR 静态检查，不阻断退出 0；`true` 时记 `medium`，适合部署前或定期巡检（要求 CI 密钥库已把测试令牌注入运行环境），会因 high/medium 规则退出 2。策略字段类型写错（如写成字符串 `"true"`）在 `validate_policy` 阶段直接退出 1。
8. **`policy[channel]` 与 `policy.quota_per_min` 的落盘结构。** 清单行写作 `policy[channel].allowed_scopes` 与 `policy.quota_per_min`。为避免通道名和全局键（`quota_per_min`、`max_ttl_days` 等）在同一个对象里命名冲突，落盘 JSON 把通道表放在 `policy.channels` 对象下：代码中的 `policy["channels"][channel]` 即清单行的 `policy[channel]`。全局 `quota_per_min`（正数，必填）与 `max_ttl_days`（正整数，必填）作为默认上限，通道对象内同名可选字段可覆盖全局值（例如 `slack_poll` 单独给更小配额）。`manifest` 引用了 `policy.channels` 未登记的通道时，记一条 `high`（`channel_not_in_policy`），只对该条目做凭据泄漏扫描，跳过依赖策略数值的检查。
9. **危险 scope 判定与「策略显式放行」是精确字面量白名单。** 危险 scope 三类：① 含 `*` 的通配 scope（如 `*`、`*:*`、`repo*`）；② `admin` 本体或以 `admin:`、`admin_` 开头、以 `:admin` 结尾的管理面 scope；③ `offline_access`（OAuth 中长期获取 refresh token 的授权范围，对应 RFC 9700 第 4.14 节的刷新令牌保护议题）。「显式放行」由 `policy.allow_dangerous_scopes`（全局数组）与 `policy.channels[ch].allow_dangerous_scopes`（通道数组）的并集决定，匹配方式是**精确字符串相等**：写 `["offline_access"]` 只放行 `offline_access`；写 `["*"]` 只放行字面量 `*` 这一个 scope，**不是** glob 通配放行一切。此外，`scopes ⊆ allowed_scopes` 子集检查**独立生效**——即使策略把 `offline_access` 加进了 `allow_dangerous_scopes`，它也仍须列在 `allowed_scopes` 里，否则照样报 `scope_not_allowed`（high）。这样把「危险但经审批存在」和「超出最小权限清单」两件事分开审计。
10. **`min_interval_sec >= ceil(60 / max_requests_per_min)` 的整数秒语义。** 代码按清单公式计算 `math.ceil(60.0 / rpm)`。注意 `ceil` 会把不足 1 秒的间隔向上取整成整数秒：例如 `rpm=120` 时 `60/120=0.5`，`ceil(0.5)=1`，所以 `min_interval_sec` 配 `0.5` 或 `0.9` 都会被判 `min_interval_too_small`（medium），配 `1` 才通过。这是按清单原文实现的结果；若某平台天然要求亚秒级均匀限速（如 3 req/s 间隔 0.333 s），应理解为清单的保守秒级门槛，通过调整 `rpm` 或修改策略实现口径来满足。同时 `rpm <= quota_per_min * safety_factor` 中的 `safety_factor` 是安全余量系数（如 `0.8` 表示最多用平台标称配额的 80%，预留 20% 给重试、429 退避和管理操作）。`max_requests_per_min` 与 `min_interval_sec` 都拒绝 JSON 布尔值（Python 中 `isinstance(True, int)` 为真，必须先排除 `bool`）、零、负数与非有限值。
11. **日期格式严格 `YYYY-MM-DD`，`dedicated_account` 用 `is True`。** Python 3.11 起 `date.fromisoformat()` 同时接受紧凑格式 `YYYYMMDD` 和扩展格式 `YYYY-MM-DD`，因此代码先用 `DATE_RE`（`^\d{4}-\d{2}-\d{2}$`）卡住格式再调 `fromisoformat`，拒绝 `20261220` 和不存在的日期（如 `2026-02-30`）。距今基准固定为当前 UTC 日期 `datetime.now(timezone.utc).date()`（不受宿主机本地时区午夜偏移影响）：`age = (today - rotated).days`，`age < 0`（未来日期）记 `medium` `last_rotated_future`，`age > max_rotate_days` 记 `medium` `token_rotation_overdue`。`token_ttl_days > max_ttl_days` 记 `high` `token_ttl_exceeded`，非正整数记 `medium` `token_ttl_invalid`。`dedicated_account` 必须满足 `entry.get("dedicated_account") is True`：用 `is True` 而不是 `== True`，是为了挡住 JSON 里的整数 `1`（Python 中 `1 == True` 为真）和字符串 `"true"`。
12. **审计三件套与 30 天未用 scope 的可选辅助。** `audit_log` 允许非空字符串（审计流/日志组逻辑名）或非空对象（如描述投递目标的小配置），空串、纯空格、`null`、空对象或缺失均判 `high` `audit_log_missing`；`retention_days` 须为整数（非布尔）且 `>= 30`，小于 30 天记 `medium` `audit_retention_short`（不足 30 天难以覆盖一次月度轮换周期和滞后告警回溯）；`alert_on` 必须是字符串或整数元素组成的数组，比较前统一 `str(x).strip()` 归一（兼容 `401` 和 `"401"` 两种写法），差集检查必须覆盖 `{"401", "403", "429", "new_ip"}`，缺项记 `medium` `alert_rules_missing` 并在 `fix` 里列出缺失项名（状态码不是秘密，可安全列出）。可选字段 `scope_idle_days`（`{"scope名": 未使用天数}`）供外部巡检把 SaaS 侧导出的「近 30 天权限使用情况」喂给脚本：已授予 scope 中未使用天数 `>= 30` 的记 `low` `scope_unused_30d`，字段缺失时不报。
13. **findings 严格四字段，报告文件权限与覆盖行为。** 报告 JSON 顶层含 `generated_at`、`status`（`pass`/`fail`）、`summary`（`entries`、`findings`、`high`、`medium`、`low`）和 `findings` 数组；数组中每个对象**严格只有** `severity`、`check`、`channel`、`fix` 四个键，方便 jq/SIEM 做固定 schema 解析。报告统一以 `indent=2` 多行可读 JSON 写到 stdout（指定 `<REPORT_PATH>` 时同时落盘）；`stderr` 日志则为单行 JSONL。指定 `<REPORT_PATH>` 时用 `os.open(..., O_WRONLY|O_CREAT|O_TRUNC, 0o600)` 创建并以 `os.chmod(0o600)` 收紧已有文件权限（POSIX）；若目标文件事先已存在且权限宽松，`O_TRUNC` 不清权限，所以显式 `chmod` 不可省略。父目录必须已存在（不自动创建陌生目录），写失败退出 1；Windows 下 `0600` 不适用，只继承目录 ACL，脚本记一条 `report.perm` WARN 日志提醒核对 NTFS 权限。

## 配置、占位符与日志

下表只列本卡用到的占位符。`<CONFIG_FILE>` 与 `<LOG_LEVEL>` 取自 D02 第 2.4 节；其余 5 个由 R-C2X-128 清单行指定，在 D02 第 2 节固定表中尚未单列，按 D02 第 2.1 节四层规则在本卡声明（D02/D18 总表登记由维护者合并，本卡只写目标文件、不改公共表）。所有默认值只用于隔离靶场或本机离线检查，不是生产部署值。

| 占位符 | 类型与默认值 | JSON 字段（`<CONFIG_FILE>` 内） | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<MANIFEST>`（本卡声明） | path，无默认（必填），≤1 MiB | `manifest` | `CSKF_MANIFEST` | `--manifest` | 待审通道清单 JSON；UTF-8 无 BOM、无重复键、顶层对象且含非空 `channels` 数组；token 只能写环境变量名 |
| `<POLICY>`（本卡声明） | path，无默认（必填），≤1 MiB | `policy` | `CSKF_POLICY` | `--policy` | 最小权限与配额策略 JSON；含全局 `quota_per_min`、`max_ttl_days` 与 `channels.<name>.allowed_scopes` 等 |
| `<REPORT_PATH>`（本卡声明） | path，默认 `""`（不写文件，只输出 stdout） | `report_path` | `CSKF_REPORT_PATH` | `--report` | 可选 JSON 报告输出路径；父目录须已存在；POSIX 权限 `0600`；覆盖已有文件并收紧权限 |
| `<SAFETY_FACTOR>`（本卡声明） | float，默认 `0.8`；范围 `(0, 1]` | `safety_factor` | `CSKF_SAFETY_FACTOR` | `--safety-factor` | 配额安全余量系数：`max_requests_per_min <= quota_per_min * safety_factor`；越界或非有限数退出 1 |
| `<MAX_ROTATE_DAYS>`（本卡声明） | int，默认 `30`；范围 `1..3650` | `max_rotate_days` | `CSKF_MAX_ROTATE_DAYS` | `--max-rotate-days` | `last_rotated` 距当前 UTC 日期的最大允许天数；非整数或越界退出 1 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选四层合并中间层；默认文件不存在跳过，显式指定不存在退出 1；同一套严格 JSON 校验 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 控制 `stderr` JSONL 日志最低输出级别；非法枚举退出 1（`E_ARG`） |

本卡自有说明（不是新增占位符）：

- `<MANIFEST>` 与 `<POLICY>` 都是顶层 JSON 对象。`<POLICY>` 全局必填 `quota_per_min`（正整数/浮点）与 `max_ttl_days`（正整数），必填 `channels`（非空对象，键匹配 `^[A-Za-z0-9_.-]{1,64}$`，每个值含非空 `allowed_scopes` 字符串数组）；可选全局 `allow_dangerous_scopes`（字符串数组，默认 `[]`）与 `require_token_env_present`（布尔，默认 `false`）。通道对象可选 `quota_per_min`、`max_ttl_days`、`allow_dangerous_scopes` 覆盖或补充全局值。
- `<MANIFEST>` 含非空 `channels` 数组，每项是对象，核心字段为 `channel`、`token_env`、`scopes`、`max_requests_per_min`、`min_interval_sec`、`token_ttl_days`、`last_rotated`、`dedicated_account`、`audit_log`、`retention_days`、`alert_on`；可选 `endpoint`/`notes` 等普通说明字段（同样接受凭据扫描）与可选 `scope_idle_days` 对象。条目里允许出现其它非凭据业务字段，但禁止出现任何疑似明文凭据键或带凭据 URL。
- 占位符对应的源码里不写 `"<MANIFEST>"` 字面量常量；源码内默认值为普通空串、数值或 `"INFO"`，尖括号占位写法只出现在本说明、表格、卡头与命令行示例中。`CSKF_*` 变量只存非秘密配置值，令牌值不应通过任何 `CSKF_*` 变量传给审计脚本。

隔离靶场 `<POLICY>` 示例（保存为 `policy.json`；合法 JSON，无注释、无尾随逗号）：

```json
{
  "quota_per_min": 60,
  "max_ttl_days": 30,
  "allow_dangerous_scopes": [],
  "require_token_env_present": false,
  "channels": {
    "github_issues": {
      "allowed_scopes": ["issues:read", "issues:write", "contents:read"],
      "quota_per_min": 60,
      "max_ttl_days": 30,
      "allow_dangerous_scopes": []
    },
    "slack_poll": {
      "allowed_scopes": ["channels:history", "channels:read", "chat:write"],
      "quota_per_min": 30,
      "max_ttl_days": 14
    }
  }
}
```
条件：仅在隔离靶场或自有测试配置仓库使用；`allowed_scopes` 中的 `issues:*`、`channels:*`、`chat:write` 为说明最小权限语义的示例 scope 名，按实际测试应用后台授予的同名最小权限核对；可用 `jq -e . policy.json >/dev/null`（jq 1.7+）检查语法。
检测/噪声：离线静态文件，被读取时不产生网络流量或 SaaS 侧审计事件；`policy.json` 不含凭据，`allow_dangerous_scopes` 留空表示不放行任何通配、`admin` 或 `offline_access`。

隔离靶场 `<MANIFEST>` 示例（保存为 `manifest.json`；在 2026-12-23 前后 30 天内运行可通过全部 high/medium 项）：

```json
{
  "channels": [
    {
      "channel": "github_issues",
      "token_env": "LAB_GH_TOKEN",
      "endpoint": "http://127.0.0.1:8080/api/mock/github",
      "scopes": ["issues:read", "issues:write"],
      "scope_idle_days": {"issues:read": 5, "issues:write": 12},
      "max_requests_per_min": 30,
      "min_interval_sec": 2,
      "token_ttl_days": 14,
      "last_rotated": "2026-12-20",
      "dedicated_account": true,
      "audit_log": "lab-audit-github-stream",
      "retention_days": 90,
      "alert_on": ["401", "403", "429", "new_ip"]
    },
    {
      "channel": "slack_poll",
      "token_env": "LAB_SLACK_TOKEN",
      "scopes": ["channels:history", "chat:write"],
      "max_requests_per_min": 20,
      "min_interval_sec": 3,
      "token_ttl_days": 7,
      "last_rotated": "2026-12-21",
      "dedicated_account": true,
      "audit_log": {"stream": "lab-slack-audit", "sink": "local-file"},
      "retention_days": 30,
      "alert_on": [401, 403, "429", "new_ip"]
    }
  ]
}
```
条件：示例 `endpoint` 指向本机回环 `127.0.0.1` 仅为说明「非凭据 URL 不误报」，脚本不会连接它；`token_env` 只写环境变量名 `LAB_GH_TOKEN`/`LAB_SLACK_TOKEN`，示例故意不设置这两个环境变量，在 `require_token_env_present=false` 下只会各报 1 条 `low`（`token_env_missing`）并退出 0；日期字段随时间推移会超过默认 30 天轮换窗口，过期后复跑需把 `last_rotated` 改为当前 UTC 日期 30 天内的日期。
检测/噪声：读取本地清单只产生普通文件读操作（若开启 Windows 安全日志 SACL 4663 或 Linux auditd 文件读监控可见 `audit_saas.py` 进程访问）；`endpoint` 不会被请求，若观察到指向该地址的 HTTP 连接说明运行的不是本脚本。

可选 `<CONFIG_FILE>`（`./cskf.json`）示例，用于 pre-commit 或 CI 固定路径而不每次重复传参（命令行 `--manifest`/`--policy` 仍可覆盖它）：

```json
{
  "manifest": "./manifest.json",
  "policy": "./policy.json",
  "report_path": "./audit-report.json",
  "safety_factor": 0.8,
  "max_rotate_days": 30,
  "log_level": "INFO"
}
```
条件：放在当前工作目录或经 `--config` 显式指定；其中 `report_path` 一旦非空就会触发报告文件写入，POSIX 下权限 0600；不要把含真实令牌的环境变量值写进 `cskf.json`（脚本也不读任何 `token` 字段）。
检测/噪声：`./cskf.json` 是隐式读取的默认配置文件——若目录中存在他人遗留的 `cskf.json`，会静默并入路径参数；因此在 CI 中建议显式传 `--manifest` 与 `--policy` 或显式 `--config`，并在日志 `config.loaded` 中核对最终生效的阈值。

报告（stdout 与可选 `<REPORT_PATH>` 内容相同）示例：假设把上面 `manifest.json` 中 `slack_poll` 的 `scopes` 加上 `"admin"` 与 `"chat:write.public"`，并把 `alert_on` 删掉 `"429"`，则退出码为 2，输出结构如下（数值与时间戳为说明性虚构值）：

```json
{
  "generated_at": "2026-12-23T08:00:00.456Z",
  "status": "fail",
  "summary": {
    "entries": 2,
    "findings": 4,
    "high": 2,
    "medium": 1,
    "low": 1
  },
  "findings": [
    {
      "severity": "high",
      "check": "scope_not_allowed",
      "channel": "slack_poll",
      "fix": "scopes 超出策略 allowed_scopes 白名单（未授权: admin, chat:write.public）；移除这些 scope 或经审批修改 policy.channels.slack_poll.allowed_scopes"
    },
    {
      "severity": "high",
      "check": "dangerous_scope",
      "channel": "slack_poll",
      "fix": "含未显式放行的危险 scope（通配/admin/offline_access）: admin；改为最小业务 scope，确需保留须同时在 allowed_scopes 与 allow_dangerous_scopes 登记精确字面量"
    },
    {
      "severity": "medium",
      "check": "alert_rules_missing",
      "channel": "slack_poll",
      "fix": "alert_on 缺少必需告警项: 429；补齐 401、403、429、new_ip 四类告警订阅与通知目标"
    },
    {
      "severity": "low",
      "check": "token_env_missing",
      "channel": "github_issues",
      "fix": "环境变量 LAB_GH_TOKEN 未在当前进程环境中设置（未读取其值）；请经 CI 密钥库或会话环境注入，切勿写回 manifest"
    }
  ]
}
```
条件：`findings` 内每条对象严格只有 `severity`、`check`、`channel`、`fix` 四个键；`summary.findings` 等于数组长度，`high`/`medium`/`low` 之和等于 `findings`；`status` 仅在 `high==0` 且 `medium==0` 时为 `pass`（即使存在 `low` 也是 `pass` 并退出 0）。程序实际即以 `indent=2` 输出上述多行 JSON 结构。
检测/噪声：报告文件权限在 POSIX 下固定收紧为 `0600`（`os.open` 模式 `0o600` + 已存在文件 `os.chmod`）；`fix` 文本只包含 scope 名、环境变量名与字段路径，不含 URL 凭据或令牌值；把报告归档到 CI 构件库前仍应遵守构件库本身的访问控制。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM 的 JSON Lines（每行一个完整对象，行尾 `\n`），不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `saasaudit`）、`event`、`session_id`（恒 `""`）、`task_id`（恒 `""`）、`rc`（0/1/2，与进程退出码一致）、`msg`（单行 ≤256 字符），可选 `err`（D02 短码加简短原因）。事件名：`config.loaded`（合并后参数与阈值）、`audit.begin`（开始审计）、`audit.done`（汇总计数与最终退出码）、`report.written`（报告文件写入成功）、`report.perm`（权限收紧失败或非 POSIX 提醒）、`fatal`（退出 1 的参数/文件/策略错误）。以下片段为示意时间戳与虚构数据，不是实测输出：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"saasaudit","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: safety_factor=0.8 max_rotate_days=30 report=1 log_level=INFO"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"saasaudit","event":"audit.begin","session_id":"","task_id":"","rc":0,"msg":"offline audit started"}
{"ts":"2026-12-23T08:00:00.220Z","level":"INFO","component":"saasaudit","event":"report.written","session_id":"","task_id":"","rc":0,"msg":"report written (mode 0600 target)"}
{"ts":"2026-12-23T08:00:00.230Z","level":"WARN","component":"saasaudit","event":"audit.done","session_id":"","task_id":"","rc":2,"msg":"audit done: entries=2 high=2 medium=1 low=1","err":"E_VERIFY: high/medium findings present"}
{"ts":"2026-12-23T08:05:00.010Z","level":"ERROR","component":"saasaudit","event":"fatal","session_id":"","task_id":"","rc":1,"msg":"manifest JSON 非法、含重复键、非有限数或嵌套过深","err":"E_JSON: audit aborted"}
```
条件：`stderr` 由调用方重定向到仅当前用户可读写的位置或直接接入 CI 日志收集器；每行可用 `jq -c .` 逐行校验；退出 1 的 `fatal` 后不会再输出 stdout 报告。
检测/噪声：这些日志是审计脚本自产记录，不是 SaaS 平台审计日志，二者不能互相替代；`msg` 只含计数、阈值和固定错误说明，不含令牌值、环境变量内容或带凭据 URL；`log_level` 只回显合并后生效的非敏感日志级别名。

| 退出码 | 短码（`stderr` 的 `err` 前缀 / 内部标记） | 触发场景（本卡实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；审计完成且无 `high`/`medium` findings（`findings` 为空或仅有 `low` 提示项，如默认 `require_token_env_present=false` 下的 `token_env_missing`、30 天未用 scope 提示） |
| 1 | `E_ARG`、`E_JSON`、`E_NOT_FOUND`、`E_PERM`、`E_VERIFY` | 未知命令行参数、参数缺值；`--manifest`/`--policy`（含 env/config 层）缺失或非字符串；`safety_factor` 非数、非有限或不在 `(0,1]`，`max_rotate_days` 非整数或不在 `1..3650`，`log_level` 非枚举；显式配置文件或 `<MANIFEST>`/`<POLICY>` 不存在、超 1 MiB、读取失败或权限被拒（对应 `E_NOT_FOUND`/`E_PERM`/`E_ARG`，进程统一退出 1）；JSON 语法错、UTF-8 BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象（`E_JSON`）；`policy` 结构/数值/白名单字段非法或 `manifest.channels` 缺失/非数组/为空（`E_VERIFY`）；`manifest` 嵌套超 32 层（`E_VERIFY`）；`<REPORT_PATH>` 父目录不存在或报告写入失败（`E_ARG`/`E_PERM`） |
| 2 | `E_VERIFY`（`audit.done` 的 `err` 字段） | 审计流程完整跑完，且 findings 中存在至少一条 `high` 或 `medium`：如 `scope_not_allowed`、`dangerous_scope`、`quota_exceeded`、`token_ttl_exceeded`、`not_dedicated_account`、`audit_log_missing`、`token_env_invalid`、`channel_not_in_policy`（high），或 `min_interval_too_small`、`token_rotation_overdue`、`last_rotated_*`、`alert_rules_missing`、`audit_retention_*` 等（medium） |

构建：`python -m py_compile audit_saas.py`（Python 3.11+，仅标准库；在隔离临时目录执行语法编译检查，会在同目录生成 `__pycache__/audit_saas.cpython-311.pyc`，检查完须删除、不提交）

校验：`python audit_saas.py --manifest <MANIFEST> --policy <POLICY>`（可选追加 `--report <REPORT_PATH>`；离线运行并核对退出码：全通过或仅 low 为 0，存在 high/medium finding 为 2，参数/文件/JSON/策略结构错误为 1；`<MANIFEST>` 内 `last_rotated` 须与运行 UTC 日期相距不超过 `<MAX_ROTATE_DAYS>`；本卡编写时按 `文档核对` 静态撰写，未实际执行上述命令）

## 代码单元

下面把 `audit_saas.py` 按职责切成 9 段，每段一个 `###` 小节，依次为解析、代码块与 `条件：`/`检测/噪声：` 两行。所有代码块首行 `# audit_saas.py 第 n/9 段：...` 是段标注注释；将 9 个代码块按顺序拼接并去掉这 9 行段标注注释，即得到完整的 `audit_saas.py`（UTF-8 无 BOM），可直接交给上方 `构建：` 与 `校验：` 命令处理。各段边界均落在函数或常量块边界，没有任何函数被拆到两个代码块中。

### 1. 模块头、标准库导入、常量与基础谓词

本段声明脚本的运行约束（离线、不读 token 值、退出码 0/1/2），导入全部标准库模块，集中定义文件大小上限、正则表达式、危险告警必需集合、日志级别映射、默认参数与 `AuditError` 异常类型。`AuditError` 携带 D02 短码与说明文本，所有「退出 1」错误统一经它抛出，由最后的 `main()` 收口。两个基础谓词 `is_number` 与 `is_pos_int` 放在首段，避免后续各段重复处理 Python 布尔值是 `int` 子类的问题。

下面代码块给出 `audit_saas.py` 第 1/9 段，定义常量、异常与数值谓词：
```python
# audit_saas.py 第 1/9 段：模块头、标准库导入、常量与基础谓词
#!/usr/bin/env python3
"""SaaS 通道令牌最小权限、配额与审计检查脚本（R-C2X-128，离线防守门禁）。

用途：在 CI、pre-commit 或测试账号巡检中离线核对通道配置清单（manifest）是否符合
      最小权限、速率配额、令牌寿命与轮换、专用账号和审计告警策略（policy）。
输入：--manifest / CSKF_MANIFEST 与 --policy / CSKF_POLICY（或可选 JSON 配置层）；
      安全余量系数 safety_factor 与最大轮换天数 max_rotate_days 可覆盖。
输出：stdout 输出 JSON 报告（findings 每项含 severity、check、channel、fix）；
      stderr 输出 D02 JSON Lines 日志；可选 --report 写 0600 报告文件。
边界：仅 Python 3.11+ 标准库；不访问网络、不连接 SaaS；只用 `in os.environ` 判断
      环境变量键是否存在，从不读取或打印 token 值。
退出码（按 R-C2X-128 清单行约定，覆盖 D02 默认分类）：0 通过或仅 low；2 存在 high/medium；1 参数/文件/JSON 错误。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

# 退出码常量：严格只用 0/1/2，避免与 argparse 默认退出 2 或 D02 的 3/4 混淆。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_FINDINGS = 2

# 输入 JSON 单文件上限 1 MiB：防止把超大转储或凭据库误当配置读入内存。
MAX_JSON_BYTES = 1048576
# JSON 嵌套遍历深度上限：防御病态深嵌套触发 Python RecursionError。
MAX_DEPTH = 32

# token_env 只允许 POSIX 风格环境变量名：字母或下划线开头，最长 128 字符。
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
# 通道标识限制为简短字母数字与 . _ -，便于报告与 SIEM 分组聚合。
CHANNEL_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
# 敏感键名匹配末尾是 token/secret/password/api_key 的字段，如 access_token、client_secret；
# 故意用末尾 $ 锚定，避免把合法字段 token_env 误判为内嵌明文凭据。
SENSITIVE_KEY_RE = re.compile(r"(^|_)(token|secret|password|api_key)$", re.IGNORECASE)
# URL userinfo：scheme://user:pass@ 或 scheme://token@ 形式；命中即报，不打印原 URL。
USERINFO_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s/@]+@")
# URL 查询串中的令牌/口令参数名（大小写不敏感），如 ?access_token=... 或 &api_key=...。
QUERY_SECRET_RE = re.compile(
    r"[?&](token|access_token|refresh_token|api_key|apikey|secret|client_secret|password)=",
    re.IGNORECASE,
)
# 文本中误粘贴的 Authorization Bearer 头字面量（后接 12 位以上令牌形状字符）。
BEARER_LITERAL_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE)
# 严格 YYYY-MM-DD 日期：先卡格式，避免 Python 3.11 date.fromisoformat 接受 YYYYMMDD 紧凑串。
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# 每个通道 alert_on 必须覆盖的四类告警；用字符串集合归一，兼容 JSON 里的 "401" 与 401。
REQUIRED_ALERTS = frozenset({"401", "403", "429", "new_ip"})
# 日志级别到数值阈值的映射，与 D02 第 4.1 节 level 枚举一致。
LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}
# 非必填运行参数的代码内默认值；report_path 为空表示只输出 stdout，不写文件。
DEFAULT_SAFETY_FACTOR = 0.8
DEFAULT_MAX_ROTATE_DAYS = 30
DEFAULT_LOG_LEVEL = "INFO"

# 模块级日志阈值，merge_options 完成后按最终 log_level 更新；默认 INFO 保证早期日志可见。
_log_threshold = LOG_LEVELS[DEFAULT_LOG_LEVEL]


class AuditError(Exception):
    """参数、文件、JSON 或策略结构错误（对应进程退出码 1）。

    short_code 只取 D02 已有短码（E_ARG/E_JSON/E_NOT_FOUND/E_PERM/E_VERIFY），
    写入 stderr 日志的 err 字段前缀；detail 只写固定说明，不嵌入凭据值或原始 URL。
    """

    def __init__(self, short_code: str, detail: str):
        # 调用 Exception 基类初始化，便于 traceback 调试；detail 由受控代码路径提供。
        super().__init__(detail)
        self.short_code = short_code
        self.detail = detail


def is_number(value: Any) -> bool:
    """判断是否为有限 int/float 且不是布尔值；NaN/Inf 与 True/False 返回 False。"""
    # bool 是 int 子类，必须先排除；math.isfinite 同时挡住溢出到 inf 的浮点字面量。
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def is_pos_int(value: Any) -> bool:
    """判断是否为正整数且不是布尔值；用于 token_ttl_days、max_ttl_days 等整数字段。"""
    # 只接受严格 int（排除 14.0 与 True），并要求大于 0。
    return isinstance(value, int) and not isinstance(value, bool) and value > 0
```
条件：见卡头前提；运行环境须为 Python 3.11 或更新版本（使用了 `X | None` 类型联合与 3.11 `date.fromisoformat` 行为假设）；文件以 UTF-8 无 BOM 保存。
检测/噪声：纯常量与类型定义，导入时不执行文件读取、网络或环境变量修改；`import` 本身只产生 Python 进程加载标准库模块的行为。

### 2. JSON Lines 日志与严格 JSON 文件读取

本段实现 UTC 毫秒时间戳 `utc_now_iso`、D02 格式日志 `emit_log` 与严格 JSON 加载器 `load_json_file`。日志直接调用 `json.dumps` 序列化字典，避免手工拼接字符串因引号或反斜杠破坏单行结构，并限制 `msg`/`err` 长度。`load_json_file` 在解析前后依次拦截文件不存在、权限错误、超 1 MiB、UTF-8 BOM、非 UTF-8 编码、重复键、`NaN`/`Infinity` 常量与顶层非对象，所有失败转成 `AuditError`（退出 1）。

下面代码块给出 `audit_saas.py` 第 2/9 段，实现日志输出与安全读文件：
```python
# audit_saas.py 第 2/9 段：JSON Lines 日志与严格 JSON 文件读取

def utc_now_iso() -> str:
    """返回当前 UTC 时间的 RFC 3339 毫秒时间戳（带 Z 后缀）；供日志与报告时间字段使用。"""
    # 显式使用 timezone.utc，再替换 +00:00 为 Z，避免本地时区进入审计时间字段。
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def emit_log(level: str, event: str, rc: int, msg: str, err: str = "") -> None:
    """向 stderr 写一行 D02 JSON Lines；低于全局级别阈值时丢弃，写失败不影响退出码。

    输入：level 取 DEBUG/INFO/WARN/ERROR；rc 限 0..4；msg 单行文本（自动去换行并截 256 字符）；
          err 可选，格式建议为「E_XXX: 原因」。
    失败分支：stderr 管道被关闭或磁盘满抛 OSError 时静默忽略，绝不因日志失败改变审计结论。
    """
    # 低于阈值直接返回；未知级别（不应发生）按 INFO 权重处理以免崩溃。
    if LOG_LEVELS.get(level, 20) < _log_threshold:
        return
    # 按 D02 4.1 字段顺序构造字典；session_id/task_id 在本离线脚本中无会话上下文，恒空串。
    record: dict[str, Any] = {
        "ts": utc_now_iso(),
        "level": level,
        "component": "saasaudit",
        "event": event,
        "session_id": "",
        "task_id": "",
        "rc": max(0, min(4, int(rc))),
        "msg": msg.replace("\r", " ").replace("\n", " ")[:256],
    }
    # 仅在调用方提供非空 err 时写入可选字段，不写 null 占位。
    if err:
        record["err"] = err.replace("\r", " ").replace("\n", " ")[:256]
    try:
        sys.stderr.write(json.dumps(record, ensure_ascii=False) + "\n")
        sys.stderr.flush()
    except OSError:
        # 日志管道断开（如 CI 收集器提前关闭）时继续执行主流程。
        pass


def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads 的 object_pairs_hook：构造对象时拒绝重复键，返回普通字典。

    失败分支：发现同名键第二次出现立即抛 ValueError，由 load_json_file 归 E_JSON（退出 1）。
    """
    obj: dict[str, Any] = {}
    for key, value in pairs:
        # 重复键会让后值静默覆盖前值（例如 scope 或 audit_log 被覆盖），审计场景必须拒绝。
        if key in obj:
            raise ValueError("duplicate key in JSON object")
        obj[key] = value
    return obj


def _reject_const(token: str) -> Any:
    """json.loads 的 parse_constant 钩子：拒绝 NaN/Infinity/-Infinity，抛 ValueError。"""
    # JSON 标准（RFC 8259）不含非有限浮点字面量，且 NaN 参与配额比较会产生意外结果。
    raise ValueError(f"non-standard JSON constant: {token}")


def load_json_file(path_str: str, label: str, must_exist: bool = True) -> dict[str, Any]:
    """读取并严格校验一个 JSON 对象文件。

    输入：path_str 文件路径；label 用于错误说明的固定来源名（如 "manifest"）；must_exist 为
          False 时文件不存在返回空字典（用于默认 ./cskf.json 缺省跳过）。
    返回：解析后的 dict；所有文件/编码/语法/结构错误抛 AuditError（调用方退出 1）。
    注意：报错 detail 不回显文件内容或 JSON 解析器原文片段，只给固定中文原因。
    """
    p = Path(path_str)
    # 先区分不存在与目录路径；is_file() 对符号链接指向普通文件返回 True。
    if not p.exists():
        if not must_exist:
            return {}
        raise AuditError("E_NOT_FOUND", f"{label} 文件不存在")
    if not p.is_file():
        raise AuditError("E_ARG", f"{label} 路径不是普通文件")

    try:
        # stat 后仍限制实际读取字节数：防止检查后文件被替换为超大文件的 TOCTOU 窗口。
        if p.stat().st_size > MAX_JSON_BYTES:
            raise AuditError("E_ARG", f"{label} 超过 1 MiB 大小上限")
        raw = p.read_bytes()
    except AuditError:
        raise
    except PermissionError as exc:
        raise AuditError("E_PERM", f"{label} 读取权限不足") from exc
    except OSError as exc:
        raise AuditError("E_ARG", f"{label} 读取失败") from exc

    # 额外复核真实读入字节长度，避免 stat 与实际大小不一致。
    if len(raw) > MAX_JSON_BYTES:
        raise AuditError("E_ARG", f"{label} 超过 1 MiB 大小上限")
    # Python 的 utf-8 解码不会自动剥离 BOM，显式拒绝以免把 BOM 带进配置或审计基线。
    if raw.startswith(b"\xef\xbb\xbf"):
        raise AuditError("E_JSON", f"{label} 含 UTF-8 BOM，要求 UTF-8 无 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AuditError("E_JSON", f"{label} 不是合法 UTF-8 编码") from exc

    try:
        data = json.loads(text, object_pairs_hook=_no_dup_pairs, parse_constant=_reject_const)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise AuditError("E_JSON", f"{label} JSON 非法、含重复键、非有限数或嵌套过深") from exc
    if not isinstance(data, dict):
        raise AuditError("E_JSON", f"{label} 顶层必须是 JSON 对象（不能是数组或标量）")
    return data
```
条件：见卡头前提；读取目标须为普通文件且大小 ≤1 MiB；`emit_log` 依赖当前进程 `stderr` 文件描述符可写（不可写时自动降级为不写日志）。
检测/噪声：本段只读本地文件并在 `stderr` 产生 JSONL 输出；主机侧可观测为 Python 进程打开/读取配置文件的文件 IO（如开启 SACL 的 Windows 事件 4663 或 Linux auditd `openat`），无网络行为。

### 3. 命令行解析（退出码 1 语义）与四层配置合并

本段定义 `ExitOneParser` 把 `argparse` 默认退出 2 改写为抛出 `AuditError`，用 `parse_args` 声明本卡全部命令行选项（全部默认 `None` 以区分「未传」与「显式传值」），再由 `merge_options` 按「命令行 > `CSKF_*` 环境变量 > `<CONFIG_FILE>` JSON > 代码默认值」合并 5 个本卡占位符与 `<LOG_LEVEL>`，并校验类型和取值范围。所有非法参数、越界阈值与配置文件错误统一转为退出 1。

下面代码块给出 `audit_saas.py` 第 3/9 段，实现参数解析与配置合并：
```python
# audit_saas.py 第 3/9 段：命令行解析（退出码 1 语义）与四层配置合并

class ExitOneParser(argparse.ArgumentParser):
    """重写 error() 使参数语法错误抛 AuditError（进程退出 1），而不是 argparse 默认退出 2。"""

    def error(self, message: str) -> None:
        # 清单行规定退出 2 表示存在 high/medium findings，参数错误必须退出 1。
        # argparse 的 message 可能回显未识别参数文本，截断到 160 字符并去换行。
        clean = message.replace("\r", " ").replace("\n", " ")[:160]
        raise AuditError("E_ARG", f"命令行参数错误: {clean}")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """解析命令行参数；成功返回 Namespace，--help 由 argparse 自行退出 0，错误抛 AuditError。

    输入：argv 为不含程序名的参数列表（测试时可传入列表，正常运行传 sys.argv[1:]）。
    所有业务参数不设 type=float/int，留给 merge_options 统一做范围校验与友好报错。
    """
    parser = ExitOneParser(
        prog="audit_saas.py",
        description="离线检查 SaaS 通道令牌最小权限、配额、轮换与审计配置（不联网、不读 token 值）",
    )
    parser.add_argument("--manifest", default=None, help="通道清单 manifest JSON 路径")
    parser.add_argument("--policy", default=None, help="最小权限与配额策略 policy JSON 路径")
    parser.add_argument("--report", dest="report_path", default=None, help="可选报告输出路径（0600）")
    parser.add_argument("--safety-factor", dest="safety_factor", default=None, help="配额安全余量系数 (0,1]")
    parser.add_argument("--max-rotate-days", dest="max_rotate_days", default=None, help="最大轮换天数 1..3650")
    parser.add_argument("--config", default=None, help="可选 cskf.json 配置路径（默认 ./cskf.json）")
    parser.add_argument("--log-level", dest="log_level", default=None, help="DEBUG/INFO/WARN/ERROR")
    return parser.parse_args(argv)


def _merge_value(cli_value: Any, env_name: str, cfg: dict[str, Any], key: str, default: Any) -> Any:
    """按 CLI > 环境变量（非空串）> JSON 字段（非 None）> 默认值取第一个已设置的值。"""
    # CLI 显式传入即最高优先级，即使是 0 或空串也交由后续范围/非空校验裁决。
    if cli_value is not None:
        return cli_value
    # 只读取本卡声明的非秘密 CSKF_* 配置变量；绝不通过 token_env 名去读令牌环境变量。
    env_value = os.environ.get(env_name)
    if env_value is not None and env_value != "":
        return env_value
    # JSON 字段值为 None 视为未提供，避免 null 覆盖更底层默认值。
    if key in cfg and cfg[key] is not None:
        return cfg[key]
    return default


def _to_float(value: Any, label: str) -> float:
    """把 CLI/环境变量字符串或 JSON 数值转为有限 float；失败抛 AuditError（E_ARG）。"""
    # 先拒绝布尔值，再按字符串或数值分别转换，防止 float(True)=1.0 蒙混过关。
    if isinstance(value, bool):
        raise AuditError("E_ARG", f"{label} 不能是布尔值")
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError as exc:
            raise AuditError("E_ARG", f"{label} 不是合法浮点数") from exc
    elif isinstance(value, (int, float)):
        number = float(value)
    else:
        raise AuditError("E_ARG", f"{label} 类型不是数值")
    if not math.isfinite(number):
        raise AuditError("E_ARG", f"{label} 不能是 NaN 或无穷大")
    return number


def _to_int(value: Any, label: str) -> int:
    """把十进制整数字符串或 JSON 整数转为 int；拒绝浮点与布尔，失败抛 AuditError。"""
    if isinstance(value, bool):
        raise AuditError("E_ARG", f"{label} 不能是布尔值")
    if isinstance(value, int):
        return value
    # 字符串只接受可选正负号加十进制数字，拒绝 "30.0"、"1e2" 与十六进制串。
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        return int(value.strip(), 10)
    raise AuditError("E_ARG", f"{label} 不是十进制整数")


def merge_options(args: argparse.Namespace) -> dict[str, Any]:
    """合并命令行、环境变量、配置文件与默认值，返回校验后的运行参数 dict。

    返回键：manifest、policy、report_path、safety_factor、max_rotate_days、log_level；
    同时更新全局日志阈值 _log_threshold。任何缺项或越界抛 AuditError（进程退出 1）。
    """
    global _log_threshold
    # 配置入口路径：--config > CSKF_CONFIG > ./cskf.json；显式指定文件不存在必须报错。
    cfg_env = os.environ.get("CSKF_CONFIG")
    cfg_path = args.config if args.config is not None else (cfg_env if cfg_env else "./cskf.json")
    explicit_cfg = bool(args.config is not None or (cfg_env is not None and cfg_env != ""))
    cfg = load_json_file(cfg_path, "配置文件", must_exist=explicit_cfg)

    # 清单与策略路径没有代码默认值，必须由命令行、环境变量或 JSON 层提供。
    manifest_path = _merge_value(args.manifest, "CSKF_MANIFEST", cfg, "manifest", "")
    policy_path = _merge_value(args.policy, "CSKF_POLICY", cfg, "policy", "")
    if not isinstance(manifest_path, str) or not manifest_path.strip():
        raise AuditError("E_ARG", "缺少 manifest 路径：请传 --manifest 或 CSKF_MANIFEST")
    if not isinstance(policy_path, str) or not policy_path.strip():
        raise AuditError("E_ARG", "缺少 policy 路径：请传 --policy 或 CSKF_POLICY")

    # 报告路径默认空串表示只写 stdout；若提供则必须是字符串路径。
    report_path = _merge_value(args.report_path, "CSKF_REPORT_PATH", cfg, "report_path", "")
    if not isinstance(report_path, str):
        raise AuditError("E_ARG", "report_path 必须是字符串路径或空串")

    # 安全余量系数只允许 (0,1]，最大轮换天数只允许 1..3650 的整数。
    factor_raw = _merge_value(args.safety_factor, "CSKF_SAFETY_FACTOR", cfg, "safety_factor", DEFAULT_SAFETY_FACTOR)
    safety_factor = _to_float(factor_raw, "safety_factor")
    if not (0.0 < safety_factor <= 1.0):
        raise AuditError("E_ARG", "safety_factor 必须在 (0, 1] 区间内")

    days_raw = _merge_value(
        args.max_rotate_days, "CSKF_MAX_ROTATE_DAYS", cfg, "max_rotate_days", DEFAULT_MAX_ROTATE_DAYS
    )
    max_rotate_days = _to_int(days_raw, "max_rotate_days")
    if not (1 <= max_rotate_days <= 3650):
        raise AuditError("E_ARG", "max_rotate_days 必须在 1..3650 之间")

    # 日志级别严格按 D02 枚举（大写），非法枚举属于参数错误退出 1。
    log_level = _merge_value(args.log_level, "CSKF_LOG_LEVEL", cfg, "log_level", DEFAULT_LOG_LEVEL)
    if not isinstance(log_level, str) or log_level not in LOG_LEVELS:
        raise AuditError("E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR 之一")
    _log_threshold = LOG_LEVELS[log_level]

    return {
        "manifest": manifest_path,
        "policy": policy_path,
        "report_path": report_path,
        "safety_factor": safety_factor,
        "max_rotate_days": max_rotate_days,
        "log_level": log_level,
    }
```
条件：见卡头前提；`CSKF_*` 环境变量只放非秘密路径与阈值；JSON 层的 `manifest`、`policy`、`report_path` 对应 `<MANIFEST>`、`<POLICY>`、`<REPORT_PATH>`。
检测/噪声：合并阶段读取 `CSKF_CONFIG`/`CSKF_MANIFEST` 等配置环境变量（不读取任何 token 环境变量），并可能读取可选 `./cskf.json`；不写文件、不联网。

### 4. 策略文件结构校验与 finding 辅助函数

本段先用 `validate_policy` 把 `<POLICY>` 的结构做硬校验：全局配额/TTL 合法、`channels` 非空且每个通道有非空 `allowed_scopes`、可选白名单与布尔开关类型正确；策略本身不可信或不完整时直接抛 `AuditError` 退出 1，绝不带着残缺策略误判「全通过」。`channel_policy` 负责把全局阈值与通道覆盖项合并成单通道有效策略。`add_finding` 统一构造严格四字段的 finding 对象并截断长度，`brief_list` 把多个 scope 名压缩成简短可读列表供 `fix` 使用。

下面代码块给出 `audit_saas.py` 第 4/9 段，实现策略校验与报告辅助函数：
```python
# audit_saas.py 第 4/9 段：策略文件结构校验与 finding 辅助函数

def _valid_str_list(value: Any, allow_empty: bool) -> bool:
    """判断 value 是否为非空字符串组成的数组；allow_empty=True 时允许空数组。"""
    if not isinstance(value, list) or (not allow_empty and not value):
        return False
    # 每个元素必须是非空且非纯空白的字符串（如 scope 名或精确例外项）。
    return all(isinstance(item, str) and bool(item.strip()) for item in value)


def validate_policy(policy: dict[str, Any]) -> None:
    """校验 policy JSON 的全局与通道字段类型、取值范围和必填项。

    输入：已经通过 load_json_file 的 policy 顶层字典。
    输出：合法时无返回值（None）；任何结构或字段非法抛 AuditError（短码 E_VERIFY，进程退出 1）。
    设计理由：策略是审计的「尺子」，尺子本身刻度错误时应终止运行而不是产出失真 findings。
    """
    # 全局默认配额与最大 TTL 是必填回退值：通道未覆盖时必须依赖它们。
    quota = policy.get("quota_per_min")
    if not is_number(quota) or quota <= 0:
        raise AuditError("E_VERIFY", "policy.quota_per_min 必须是大于 0 的数值")
    if not is_pos_int(policy.get("max_ttl_days")):
        raise AuditError("E_VERIFY", "policy.max_ttl_days 必须是正整数")

    # 全局危险 scope 例外白名单与「缺环境变量是否阻断」开关的可选类型校验。
    global_exceptions = policy.get("allow_dangerous_scopes", [])
    if not _valid_str_list(global_exceptions, allow_empty=True):
        raise AuditError("E_VERIFY", "policy.allow_dangerous_scopes 必须是字符串数组")
    if not isinstance(policy.get("require_token_env_present", False), bool):
        raise AuditError("E_VERIFY", "policy.require_token_env_present 必须是布尔值（true/false）")

    # channels 必须是非空对象，键为合法通道名，值为含 allowed_scopes 的策略对象。
    channels = policy.get("channels")
    if not isinstance(channels, dict) or not channels:
        raise AuditError("E_VERIFY", "policy.channels 必须是非空 JSON 对象")

    for name, ch in channels.items():
        if not isinstance(name, str) or not CHANNEL_RE.fullmatch(name):
            raise AuditError("E_VERIFY", "policy.channels 存在非法通道名（限 1-64 位字母数字._-）")
        if not isinstance(ch, dict) or not _valid_str_list(ch.get("allowed_scopes"), allow_empty=False):
            raise AuditError("E_VERIFY", f"policy.channels[{name}].allowed_scopes 必须是非空字符串数组")
        # 通道级可选覆盖字段若出现，必须满足与全局字段相同的数值约束。
        if "quota_per_min" in ch and (not is_number(ch["quota_per_min"]) or ch["quota_per_min"] <= 0):
            raise AuditError("E_VERIFY", f"policy.channels[{name}].quota_per_min 必须是正数")
        if "max_ttl_days" in ch and not is_pos_int(ch["max_ttl_days"]):
            raise AuditError("E_VERIFY", f"policy.channels[{name}].max_ttl_days 必须是正整数")
        if "allow_dangerous_scopes" in ch and not _valid_str_list(ch["allow_dangerous_scopes"], True):
            raise AuditError("E_VERIFY", f"policy.channels[{name}].allow_dangerous_scopes 必须是字符串数组")


def channel_policy(policy: dict[str, Any], channel: str) -> dict[str, Any] | None:
    """取出单个通道的有效策略（合并通道覆盖与全局默认），通道未登记返回 None。

    返回字典含：allowed_scopes（list）、allowed_exceptions（危险 scope 精确放行集合，set）、
    quota_per_min（数值）、max_ttl_days（整数）。调用方已保证 policy 通过 validate_policy。
    """
    ch = policy["channels"].get(channel)
    if not isinstance(ch, dict):
        return None
    # 全局与通道 allow_dangerous_scopes 取并集；精确字面量匹配，不做 glob 通配展开。
    global_ex = set(policy.get("allow_dangerous_scopes", []))
    local_ex = set(ch.get("allow_dangerous_scopes", []))
    return {
        "allowed_scopes": list(ch["allowed_scopes"]),
        "allowed_exceptions": global_ex | local_ex,
        "quota_per_min": ch.get("quota_per_min", policy["quota_per_min"]),
        "max_ttl_days": ch.get("max_ttl_days", policy["max_ttl_days"]),
    }


def add_finding(findings: list[dict[str, str]], severity: str, check: str, channel: str, fix: str) -> None:
    """追加一条严格四键的 finding：severity、check、channel、fix。

    输入：findings 累积列表；severity 取 high/medium/low；check 为固定下划线检查名；
          channel 为通道名；fix 为面向运维的中文修复建议（去换行、截断到 320 字符）。
    """
    clean_fix = fix.replace("\r", " ").replace("\n", " ")[:320]
    clean_channel = str(channel).replace("\r", " ").replace("\n", " ")[:64]
    findings.append({
        "severity": severity,
        "check": check,
        "channel": clean_channel,
        "fix": clean_fix,
    })


def brief_list(items: list[str] | set[str], limit: int = 6) -> str:
    """把一组 scope 或告警名排序去重后拼成短文本，最多列前 limit 个再标注总数，防 fix 过长。"""
    uniq = sorted({str(x) for x in items})
    if not uniq:
        return ""
    # 每项自身也截断，避免单个超长字符串撑大 finding。
    head = ", ".join(item[:60] for item in uniq[:limit])
    return head if len(uniq) <= limit else f"{head}（共 {len(uniq)} 项）"
```
条件：见卡头前提；`validate_policy` 须在遍历 manifest 通道前调用一次；`channel_policy` 依赖 `policy["channels"]` 已通过结构校验。
检测/噪声：纯内存计算，无文件、环境变量或网络访问；`fix` 文本只引用策略或清单中的 scope 名称与字段名，不包含令牌或凭据内容。

### 5. 凭据泄漏面扫描（禁止内嵌 token/secret/password 与带凭据 URL）

本段实现 `check_credential_hygiene`：先递归遍历条目所有层级字段（含嵌套 dict/list），用末尾锚定的 `SENSITIVE_KEY_RE` 查找明文 `token`、`secret`、`password` 类字段；再对每个字符串值检查 URL userinfo、查询串敏感参数和 `Bearer` 字面量。所有 finding 的 `fix` 只写**字段路径**和处置建议，绝不复制原值，防止审计报告本身变成新的凭据泄漏源。

下面代码块给出 `audit_saas.py` 第 5/9 段，实现凭据泄漏面扫描：
```python
# audit_saas.py 第 5/9 段：凭据泄漏面扫描（禁止内嵌 token/secret/password 与带凭据 URL）

def iter_fields(node: Any, prefix: str, depth: int = 0):
    """递归产出子树中每个字段的 (path, key, value) 三元组。

    输入：node 为任意 JSON 值；prefix 为父路径（如 channels[0]）；depth 当前递归深度。
    返回：生成器；dict 项产出字段路径与键名，list 项键名为空串（避免把数组下标当字段名）。
    失败分支：嵌套深度超过 MAX_DEPTH(32) 抛 AuditError（E_VERIFY，进程退出 1），防栈耗尽。
    """
    if depth > MAX_DEPTH:
        raise AuditError("E_VERIFY", "manifest 嵌套深度超过 32 层上限")

    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            yield (path, str(key), value)
            # 只对容器类型继续下钻，减少标量叶子的无意义递归帧。
            if isinstance(value, (dict, list)):
                yield from iter_fields(value, path, depth + 1)
    elif isinstance(node, list):
        for idx, value in enumerate(node):
            path = f"{prefix}[{idx}]"
            yield (path, "", value)
            if isinstance(value, (dict, list)):
                yield from iter_fields(value, path, depth + 1)


def check_credential_hygiene(
    entry: dict[str, Any],
    channel: str,
    base_path: str,
    findings: list[dict[str, str]],
) -> None:
    """检查单条通道配置是否直接写入凭据值或带凭据 URL。

    输入：entry 通道配置对象；channel 报告用通道标签；base_path 如 channels[0]；findings 输出列表。
    判定规则：
      1) 字段名（token_env 除外）匹配末尾 token/secret/password/api_key → high plaintext_secret_field；
      2) 字符串含 scheme://user:pass@ URL userinfo → high credential_url_userinfo；
      3) 字符串含 ?token=/&password= 等查询参数 → high credential_url_query；
      4) 字符串含 Bearer <12位以上令牌字符> → high credential_bearer_literal。
    隐私约束：fix 只引用字段路径与类别，绝不把 value 原文拼进 finding 或日志。
    """
    # 同一字段最多命中一种凭据模式（键名检查优先于字符串值检查），保证结果可读。
    for path, key, value in iter_fields(entry, base_path):
        # 第 1 步：检查键名是否暗示直接存了凭据值；token_env 是合法字段名，显式跳过。
        if key and key != "token_env" and SENSITIVE_KEY_RE.search(key):
            add_finding(
                findings, "high", "plaintext_secret_field", channel,
                f"字段 {path} 疑似直接存放 token/secret/password；删除该字段，改为在 token_env 写环境变量名，"
                "并立即吊销轮换已写入过文件的凭据",
            )
            # 键名已判违规的字符串字段不再重复报值模式，容器字段仍继续遍历子键。
            continue

        # 非字符串（数字、布尔、None）不含 URL 或令牌文本，跳过字符串检查。
        if not isinstance(value, str):
            continue

        # 第 2 步：URL userinfo（https://user:pass@host 或 https://token@host），优先于查询串判断。
        if USERINFO_URL_RE.search(value):
            add_finding(
                findings, "high", "credential_url_userinfo", channel,
                f"字段 {path} 的 URL 含 user:pass@ 凭据段；移除 userinfo 改用鉴权请求头与环境变量注入，"
                "若已入库请轮换凭据并清理版本历史",
            )
        # 第 3 步：查询串里带 token/password/api_key 参数（令牌会进代理日志与 Referer）。
        elif QUERY_SECRET_RE.search(value):
            add_finding(
                findings, "high", "credential_url_query", channel,
                f"字段 {path} 的 URL 查询串含 token/password/api_key 参数；改放到 Authorization 请求头或"
                "环境变量中，禁止把令牌拼进 URL",
            )
        # 第 4 步：误粘贴的 Bearer 头原文，提示轮换而不是只删文本。
        elif BEARER_LITERAL_RE.search(value):
            add_finding(
                findings, "high", "credential_bearer_literal", channel,
                f"字段 {path} 含疑似 Bearer 令牌字面量；吊销该令牌、清除字段值并改用 token_env 引用环境变量",
            )
```
条件：见卡头前提；`base_path` 由调用方传入 `channels[<index>]` 形式的逻辑路径；本函数只检查传入的条目，不修改 `entry` 内容。
检测/噪声：无独立系统行为，随主流程读取 manifest 在内存中触发；命中凭据时报告里只出现字段路径（如 `channels[0].endpoint`），即使报告落盘或上传 CI 也不会带出凭据原文。

### 6. scope 最小权限、危险 scope 与可选 30 天未用 scope 检查

本段实现 `danger_kind` 与 `check_scopes`。`danger_kind` 把含 `*` 的通配 scope、`admin` 管理类 scope 和 `offline_access` 离线刷新 scope 归成三类危险模式；`check_scopes` 依次检查 `scopes` 字段类型、非空、`allowed_scopes` 子集关系、未放行的危险 scope，以及低优先级的重复项提示。可选 `scope_idle_days` 把外部导出的权限使用时长纳入静态辅助，已授予但 ≥30 天未使用的 scope 记 `low` 提示回收。

下面代码块给出 `audit_saas.py` 第 6/9 段，实现 scope 维度检查：
```python
# audit_saas.py 第 6/9 段：scope 最小权限、危险 scope 与可选 30 天未用 scope 检查

def danger_kind(scope: str) -> str | None:
    """识别危险 scope 类别；返回中文类别名，非危险 scope 返回 None。

    规则：任何含 * 的 scope 视为通配权限；admin 本体、admin:/admin_ 前缀或 :admin 后缀
    视为管理面权限；offline_access 视为可长期换取刷新令牌的离线授权范围。
    """
    if "*" in scope:
        return "通配符(*) scope"
    low = scope.lower()
    if low == "admin" or low.startswith("admin:") or low.startswith("admin_") or low.endswith(":admin"):
        return "admin 管理面 scope"
    if low == "offline_access":
        return "offline_access 离线刷新 scope"
    return None


def check_scopes(
    entry: dict[str, Any],
    ch_pol: dict[str, Any],
    channel: str,
    findings: list[dict[str, str]],
) -> None:
    """检查单条目的 scopes 是否收敛在策略白名单内且不含未放行危险 scope。

    输入：entry 通道配置；ch_pol 为 channel_policy 返回的有效策略（非 None）；channel 通道名；
          findings 累积输出列表。无返回值（纯向 findings 追加记录）。
    规则优先级：字段类型/空数组（medium）→ 子集越界（high）与危险 scope（high）→ 重复项（low）→
    可选 scope_idle_days 中已授予 scope ≥30 天未使用（low）。策略显式放行不豁免子集检查。
    """
    scopes = entry.get("scopes")
    # scopes 必须是字符串数组且每项非空白；类型错误直接返回，避免后续 set() 抛 TypeError。
    if not _valid_str_list(scopes, allow_empty=True):
        add_finding(findings, "medium", "scopes_invalid", channel,
                    "scopes 必须是字符串数组（元素为非空 scope 名）；按最小业务需要填写")
        return
    if not scopes:
        add_finding(findings, "medium", "scopes_empty", channel,
                    "scopes 为空数组，无法判断最小权限意图；显式列出所需最小业务 scope")
        return

    # 子集检查：manifest 声明的每个 scope 都必须出现在 policy 的 allowed_scopes 中。
    allowed_set = set(ch_pol["allowed_scopes"])
    extra = sorted(set(scopes) - allowed_set)
    if extra:
        add_finding(findings, "high", "scope_not_allowed", channel,
                    f"scopes 超出策略 allowed_scopes 白名单（未授权: {brief_list(extra)}）；"
                    "移除多余 scope 或经审批修改 policy.channels 对应 allowed_scopes")

    # 危险 scope 检查：命中的 scope 只有精确字面量出现在 allowed_exceptions 并集中才放行。
    exceptions = ch_pol["allowed_exceptions"]
    danger_hits = sorted({s for s in scopes if danger_kind(s) is not None and s not in exceptions})
    if danger_hits:
        reasons = sorted({r for r in (danger_kind(s) for s in danger_hits) if r is not None})
        add_finding(
            findings, "high", "dangerous_scope", channel,
            f"含未显式放行的危险 scope（{'、'.join(reasons)}）: {brief_list(danger_hits)}；"
            "改为最小业务 scope，确需保留须同时在 allowed_scopes 与 allow_dangerous_scopes 登记精确字面量",
        )

    # 重复 scope 不改变权限并集，但说明清单可能由拼接生成，给 low 提示以便清理。
    if len(set(scopes)) != len(scopes):
        add_finding(findings, "low", "scopes_duplicate", channel, "scopes 存在重复项；去重后保持与最小权限集一致")

    # 可选字段 scope_idle_days：由外部权限使用巡检生成，本脚本不访问 SaaS 获取使用记录。
    if "scope_idle_days" in entry:
        idle_map = entry["scope_idle_days"]
        valid_idle = isinstance(idle_map, dict) and all(
            isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in idle_map.values()
        )
        if not valid_idle:
            add_finding(findings, "low", "scope_idle_days_invalid", channel,
                        "scope_idle_days 若提供，必须是 scope 名到非负整数天数的映射")
        else:
            # 只统计本次 scopes 中已授予的权限，忽略 scope_idle_days 里未授予的历史键。
            idle_scopes = [s for s in sorted(set(scopes)) if idle_map.get(s, 0) >= 30]
            if idle_scopes:
                add_finding(findings, "low", "scope_unused_30d", channel,
                            f"以下已授予 scope 报告 ≥30 天未使用: {brief_list(idle_scopes)}；"
                            "核对 SaaS 侧最近使用记录后回收未用 scope 并重新签发最小权限令牌")
```
条件：见卡头前提；调用方须保证 `ch_pol` 非 None（`audit_manifest` 已过滤未登记通道）；`scope_idle_days` 数值需由外部可信的 SaaS 权限使用审计数据导出，本脚本自身无法离线验证其真实性。
检测/噪声：纯内存集合运算，无文件或网络行为；finding 中只出现 scope 名称，scope 名属于权限描述而非秘密，可用于告警工单聚合统计。

### 7. 配额与最小间隔检查、令牌寿命与轮换检查

本段包含 `check_quota`、`parse_iso_date` 和 `check_lifecycle`。`check_quota` 检查 `max_requests_per_min <= quota_per_min * safety_factor` 以及 `min_interval_sec >= math.ceil(60.0 / max_requests_per_min)`；`parse_iso_date` 与 `check_lifecycle` 检查 `token_ttl_days <= policy.max_ttl_days`、`last_rotated` 距今不超过 `<MAX_ROTATE_DAYS>` 且无未来日期，以及 `dedicated_account is True`。

下面代码块给出 `audit_saas.py` 第 7/9 段，实现配额、TTL、轮换与专用账号检查：
```python
# audit_saas.py 第 7/9 段：配额与最小间隔检查、令牌寿命与轮换检查

def check_quota(
    entry: dict[str, Any],
    ch_pol: dict[str, Any],
    safety_factor: float,
    channel: str,
    findings: list[dict[str, str]],
) -> None:
    """检查请求频率上限与安全配额、最小发送间隔是否匹配。

    输入：entry 通道配置；ch_pol 有效策略（提供 quota_per_min）；safety_factor 已验证在 (0,1]；
          channel 通道名；findings 输出列表。
    判定：rpm 非正有限数记 medium max_rpm_invalid；rpm 超 quota*safety_factor 记 high quota_exceeded；
          min_interval_sec 非非负数记 medium min_interval_invalid，低于 ceil(60/rpm) 记 medium
          min_interval_too_small。注意 ceil 使 rpm>60 时最小间隔仍为 1 秒（整数秒门槛）。
    """
    rpm = entry.get("max_requests_per_min")
    # is_number 已排除布尔值、NaN 与无穷大，再排除 0 和负数；非法时无法算间隔上限，直接返回。
    if not is_number(rpm) or rpm <= 0:
        add_finding(findings, "medium", "max_rpm_invalid", channel,
                    "max_requests_per_min 必须是大于 0 的有限数值（整数或浮点）")
        return

    # 配额安全上限 = 平台标称配额（通道覆盖优先）× 安全余量系数。
    quota = ch_pol["quota_per_min"]
    ceiling = quota * safety_factor
    if rpm > ceiling:
        add_finding(
            findings, "high", "quota_exceeded", channel,
            f"max_requests_per_min={rpm:g} 超过配额安全上限 {ceiling:.2f}"
            f"（quota_per_min={quota:g} × 安全系数 {safety_factor:g}）；下调声明频率或申请正式配额",
        )

    # 最小间隔按清单公式 ceil(60/rpm) 上取整到整数秒，用浮点比较支持配置侧写整数或小数秒。
    interval = entry.get("min_interval_sec")
    min_interval = math.ceil(60.0 / rpm)
    if not is_number(interval) or interval < 0:
        add_finding(findings, "medium", "min_interval_invalid", channel,
                    f"min_interval_sec 必须是非负数值，且不小于 {min_interval} 秒（ceil(60/rpm)）")
    elif interval < min_interval:
        add_finding(
            findings, "medium", "min_interval_too_small", channel,
            f"min_interval_sec={interval:g} 小于最小间隔 {min_interval} 秒（ceil(60/{rpm:g})）；"
            "增大轮询或发送间隔，确保 429 退避前也不会超速",
        )


def parse_iso_date(value: Any) -> date | None:
    """严格解析 YYYY-MM-DD 日期；格式或日期值非法返回 None（不抛异常，交由上层转 finding）。"""
    # 先正则拒绝 YYYYMMDD、单数字月日或前后空格，再用标准库校验 2 月天数与闰年等历法规则。
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def check_lifecycle(
    entry: dict[str, Any],
    ch_pol: dict[str, Any],
    max_rotate_days: int,
    today: date,
    channel: str,
    findings: list[dict[str, str]],
) -> None:
    """检查 token_ttl_days、last_rotated 轮换窗口与 dedicated_account 专用账号标记。

    输入：today 为当前 UTC 日期（由调用方注入，便于测试固定基准日）；max_rotate_days 对应
          <MAX_ROTATE_DAYS>。无返回值，向 findings 追加 medium/high finding。
    判定：TTL 非正整数 medium token_ttl_invalid、超 max_ttl_days 为 high token_ttl_exceeded；
          last_rotated 格式非法 medium last_rotated_invalid、晚于今天 medium last_rotated_future、
          超期未轮换 medium token_rotation_overdue；dedicated_account 非布尔 true 为 high。
    """
    ttl = entry.get("token_ttl_days")
    max_ttl = ch_pol["max_ttl_days"]
    if not is_pos_int(ttl):
        add_finding(findings, "medium", "token_ttl_invalid", channel,
                    "token_ttl_days 必须是正整数（天数）；长期有效的 0 或无限期令牌不合规")
    elif ttl > max_ttl:
        add_finding(findings, "high", "token_ttl_exceeded", channel,
                    f"token_ttl_days={ttl} 超过策略 max_ttl_days={max_ttl} 天上限；缩短令牌有效期并配置到期重签")

    # last_rotated 距今按 UTC 日期差计算；未来日期与超期都属配置异常但级别与修复动作不同。
    rotated = parse_iso_date(entry.get("last_rotated"))
    if rotated is None:
        add_finding(findings, "medium", "last_rotated_invalid", channel,
                    "last_rotated 必须是合法的 YYYY-MM-DD 日期（例如 2026-12-20）")
    else:
        age_days = (today - rotated).days
        if age_days < 0:
            add_finding(findings, "medium", "last_rotated_future", channel,
                        f"last_rotated 比当前 UTC 日期晚 {-age_days} 天；核对填写笔误或主机时钟是否偏移")
        elif age_days > max_rotate_days:
            add_finding(findings, "medium", "token_rotation_overdue", channel,
                        f"令牌已 {age_days} 天未轮换，超过 {max_rotate_days} 天基线；在 SaaS 侧轮换测试令牌并更新 last_rotated")

    # 必须用 is True 严格判断布尔真：JSON 整数 1 或字符串 "true" 都不能冒充专用账号确认。
    if entry.get("dedicated_account") is not True:
        add_finding(findings, "high", "not_dedicated_account", channel,
                    "dedicated_account 必须为布尔 true；改用隔离测试租户中的专用服务账号或专用机器人账号，勿用个人共用账号")
```
条件：见卡头前提；`today` 统一取 `datetime.now(timezone.utc).date()`；`safety_factor` 与 `max_rotate_days` 已由 `merge_options` 保证范围合法。
检测/噪声：纯数值与日期计算，无网络或远端修改；`fix` 文本只含频率、天数和 scope 配置数值，可在 CI 日志安全展示。

### 8. 审计日志、保留期、告警覆盖、环境变量存在性与条目汇总

本段实现 `check_audit_and_env` 与 `audit_manifest`。前者核对 `audit_log` 非空、`retention_days >= 30`、`alert_on` 覆盖 `401/403/429/new_ip` 以及 `token_env` 命名格式和环境变量键存在性；后者校验 `manifest.channels` 顶层结构并逐条调度凭据扫描和四类策略检查。环境变量检查只用 `token_env in os.environ` 判断键是否存在，全程不读取值。

下面代码块给出 `audit_saas.py` 第 8/9 段，实现审计配置检查与清单汇总调度：
```python
# audit_saas.py 第 8/9 段：审计日志、保留期、告警覆盖、环境变量存在性与条目汇总

def check_audit_and_env(
    entry: dict[str, Any],
    require_env_present: bool,
    channel: str,
    findings: list[dict[str, str]],
) -> None:
    """检查审计日志接入、保留期、告警规则集合与 token_env 格式/存在性。

    输入：entry 通道配置；require_env_present 为 policy 布尔开关；channel 报告用通道标签。
    判定：audit_log 空为 high audit_log_missing；retention_days 类型错 medium
          audit_retention_invalid、<30 天 medium audit_retention_short；alert_on 类型错 medium
          alert_on_invalid、缺项 medium alert_rules_missing；token_env 格式错 high
          token_env_invalid；环境变量缺失按开关记 medium 或 low token_env_missing。
    安全约束：仅用 `tenv in os.environ` 查键是否存在，绝不读取或打印环境变量对应的 token 值。
    """
    # audit_log 允许非空字符串（逻辑审计流名）或非空 dict（审计投递配置对象），两者都不算空。
    audit_log = entry.get("audit_log")
    log_nonempty = (isinstance(audit_log, str) and bool(audit_log.strip())) or (
        isinstance(audit_log, dict) and len(audit_log) > 0
    )
    if not log_nonempty:
        add_finding(findings, "high", "audit_log_missing", channel,
                    "audit_log 为空或未填；为该通道接入平台审计流/日志组并确认事件实际投递，禁止无审计运行")

    # retention_days 必须是整数且非 bool，并达到 30 天基线（覆盖月度轮换与滞后追溯窗口）。
    retention = entry.get("retention_days")
    if not isinstance(retention, int) or isinstance(retention, bool):
        add_finding(findings, "medium", "audit_retention_invalid", channel,
                    "retention_days 必须是整数天数，且不少于 30 天")
    elif retention < 30:
        add_finding(findings, "medium", "audit_retention_short", channel,
                    f"审计日志保留期 retention_days={retention} 天低于 30 天基线；延长保留或转储到长期归档桶")

    # alert_on 接受字符串或整数元素（如 401 与 "401" 等价），统一转字符串后比对必需集合。
    alert_on = entry.get("alert_on")
    if not isinstance(alert_on, list) or not all(
        isinstance(item, (str, int)) and not isinstance(item, bool) for item in alert_on
    ):
        add_finding(findings, "medium", "alert_on_invalid", channel,
                    'alert_on 必须是告警项数组，至少包含 "401"、"403"、"429"、"new_ip"')
    else:
        have = {str(item).strip() for item in alert_on}
        missing = sorted(REQUIRED_ALERTS - have)
        if missing:
            add_finding(findings, "medium", "alert_rules_missing", channel,
                        f"alert_on 缺少必需告警项: {brief_list(missing, 4)}；补齐鉴权失败 401、权限拒绝 403、"
                        "限流 429 与新来源 IP（new_ip）告警订阅")

    # token_env 先卡环境变量名正则，再查键是否存在；格式非法时绝不拿原串去环境字典里查。
    token_env = entry.get("token_env")
    if not isinstance(token_env, str) or not ENV_NAME_RE.fullmatch(token_env):
        add_finding(findings, "high", "token_env_invalid", channel,
                    "token_env 只能是环境变量名（字母/下划线开头，后跟字母数字下划线，如 LAB_GH_TOKEN）；"
                    "严禁直接填写令牌值")
    elif token_env not in os.environ:
        # 只报变量名与缺失事实；按策略开关决定是阻断（medium）还是 pre-commit 友好提示（low）。
        severity = "medium" if require_env_present else "low"
        add_finding(findings, severity, "token_env_missing", channel,
                    f"环境变量 {token_env} 未在当前进程环境中设置（未读取其值）；"
                    "请经 CI 密钥库或会话环境注入，切勿写回 manifest")


def audit_manifest(
    manifest: dict[str, Any],
    policy: dict[str, Any],
    safety_factor: float,
    max_rotate_days: int,
    today: date,
    findings: list[dict[str, str]],
) -> int:
    """遍历 manifest.channels 逐条执行审计，返回清单条目总数。

    顶层 channels 缺失、非数组或为空数组抛 AuditError（E_VERIFY，退出 1）；
    单条条目字段不合规则记为 finding，保证其余通道仍能完成体检并一次性汇总报告。
    """
    entries = manifest.get("channels")
    if not isinstance(entries, list) or not entries:
        raise AuditError("E_VERIFY", "manifest.channels 必须是非空数组")

    # 从策略读取布尔开关；validate_policy 已保证它是 bool。
    require_env = policy.get("require_token_env_present", False)
    for idx, entry in enumerate(entries):
        # 非对象条目无法按键名检查，记 high entry_invalid 后继续下一条。
        if not isinstance(entry, dict):
            add_finding(findings, "high", "entry_invalid", f"channels[{idx}]",
                        "manifest.channels 中的每个条目必须是 JSON 对象")
            continue

        # channel 名合法才作为报告聚合键；不合法时用逻辑下标 channels[i] 代替并记 medium。
        raw_channel = entry.get("channel")
        valid_name = isinstance(raw_channel, str) and bool(CHANNEL_RE.fullmatch(raw_channel))
        ch_label = raw_channel if valid_name else f"channels[{idx}]"
        if not valid_name:
            add_finding(findings, "medium", "channel_name_invalid", ch_label,
                        "channel 缺失或格式非法；应为 1-64 位字母、数字、.、_、- 组成的通道标识")

        # 凭据泄漏扫描对每条对象都执行，即使通道未在策略登记也不放过明文 token。
        base_path = f"channels[{idx}]"
        check_credential_hygiene(entry, ch_label, base_path, findings)

        # 策略相关检查依赖 policy.channels 中存在该通道；未登记通道记 high 后跳过阈值项。
        ch_pol = channel_policy(policy, ch_label) if valid_name else None
        if ch_pol is None:
            if valid_name:
                add_finding(findings, "high", "channel_not_in_policy", ch_label,
                            "该通道未在 policy.channels 登记最小权限与配额策略；先补策略白名单或改用已审批通道")
            continue

        # 四项独立维度依次追加结果：权限范围、速率配额、生命周期与专用账号、审计与环境变量。
        check_scopes(entry, ch_pol, ch_label, findings)
        check_quota(entry, ch_pol, safety_factor, ch_label, findings)
        check_lifecycle(entry, ch_pol, max_rotate_days, today, ch_label, findings)
        check_audit_and_env(entry, require_env, ch_label, findings)

    return len(entries)
```
条件：见卡头前提；`policy` 须已通过 `validate_policy`；`audit_manifest` 仅读 `os.environ` 做键存在判断，输出 findings 不含任何环境变量值。
检测/噪声：本段是进程内检查编排；产生的可观测行为仅为 Python 进程运行与最后的 stdout/stderr 输出，不对被审计的 SaaS 通道发起任何请求。

### 9. 0600 报告写出、主流程编排与程序入口

本段是最后一段：`write_report_file` 用 `os.open(..., 0o600)` 写入报告并在 POSIX 下显式 `chmod 0600`；`run` 串联参数合并、日志事件、读取 manifest/policy、策略校验、审计、写报告与 stdout JSON 输出，并据 high/medium 计数决定退出 2 或 0；`main` 捕获 `AuditError` 与其他未预期异常统一记 `fatal` 并退出 1。把本段接在第 8 段之后（去掉 9 行 `# audit_saas.py 第 n/9 段...` 标注）即为完整可运行文件。

下面代码块给出 `audit_saas.py` 第 9/9 段，实现报告写出与主入口：
```python
# audit_saas.py 第 9/9 段：0600 报告写出、主流程编排与程序入口

def write_report_file(path_str: str, report: dict[str, Any]) -> None:
    """把报告 JSON 写入指定路径并尽量保证仅当前用户可读写（POSIX 0600）。

    输入：path_str 目标报告路径（父目录必须已存在）；report 已组装的报告字典。
    失败分支：父目录不存在、打开/写入权限被拒或刷盘失败抛 AuditError（进程退出 1）；
              文件写入成功后 chmod 0600 失败仅记 report.perm WARN 日志，由调用方复核权限。
    """
    p = Path(path_str)
    # 不自动创建父目录，避免把报告写到拼错路径的新建目录里；Path("out.json").parent 为 "." 可通过。
    if not p.parent.is_dir():
        raise AuditError("E_ARG", "报告文件的父目录不存在（请预先创建受控目录）")
    payload = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    # os.open 的 mode=0o600 只在文件新建时生效；已存在文件保留原权限，故后面还要显式 chmod。
    try:
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    except PermissionError as exc:
        raise AuditError("E_PERM", "报告文件创建或写入权限被拒") from exc
    except OSError as exc:
        raise AuditError("E_ARG", "报告文件打开失败") from exc

    # with 管理文件对象确保关闭 fd；写后 flush + fsync 降低断电或崩溃导致的半截 JSON 报告概率。
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        raise AuditError("E_ARG", "报告文件写入或刷盘失败") from exc

    # POSIX 平台显式收紧既有文件权限到 0600；非 POSIX（如 Windows）提示核对目录 ACL。
    if os.name == "posix":
        try:
            os.chmod(str(p), 0o600)
        except OSError:
            emit_log("WARN", "report.perm", 1, "报告权限收紧 0600 失败，请人工核对文件权限",
                     err="E_PERM: chmod 0600 failed")
    else:
        emit_log("WARN", "report.perm", 0, "non-POSIX platform: verify report ACL allows only current user")

    emit_log("INFO", "report.written", 0, "report written (mode 0600 target)")


def run(argv: list[str] | None) -> int:
    """执行完整审计流程并返回进程退出码（0 通过/仅 low，2 有 high/medium，1 输入或输出错误）。

    输入：argv 为命令行参数列表；正常由 main 传 sys.argv[1:]。
    异常：参数、文件、JSON 或策略结构错误抛 AuditError 给 main 统一处理；报告写失败同样抛 AuditError。
    """
    # 先合并配置；若用户给了 --help，parse_args 内部直接 SystemExit(0) 退出且不进入后续 IO。
    opts = merge_options(parse_args(argv))
    emit_log("INFO", "config.loaded", 0,
             f"config loaded: safety_factor={opts['safety_factor']:g} "
             f"max_rotate_days={opts['max_rotate_days']} report={1 if opts['report_path'] else 0} "
             f"log_level={opts['log_level']}")
    emit_log("INFO", "audit.begin", 0, "offline audit started")

    # 读取并严格解析两份输入；任何文件或 JSON 问题抛 AuditError，不会进入部分审计后误报 pass。
    manifest = load_json_file(opts["manifest"], "manifest")
    policy = load_json_file(opts["policy"], "policy")
    validate_policy(policy)

    # 当前 UTC 日期作为轮换计算基准；findings 收集所有通道的全部发现项。
    today = datetime.now(timezone.utc).date()
    findings: list[dict[str, str]] = []
    entry_count = audit_manifest(
        manifest, policy, opts["safety_factor"], opts["max_rotate_days"], today, findings
    )

    # 统计各等级数量：只有 high 或 medium 非零才阻断（退出 2），low 不影响通过结论。
    high_n = sum(1 for f in findings if f["severity"] == "high")
    med_n = sum(1 for f in findings if f["severity"] == "medium")
    low_n = sum(1 for f in findings if f["severity"] == "low")
    blocked = (high_n + med_n) > 0
    code = EXIT_FINDINGS if blocked else EXIT_OK

    # 组装报告信封；findings 数组内每项已由 add_finding 固定为四键结构。
    report = {
        "generated_at": utc_now_iso(),
        "status": "fail" if blocked else "pass",
        "summary": {
            "entries": entry_count,
            "findings": len(findings),
            "high": high_n,
            "medium": med_n,
            "low": low_n,
        },
        "findings": findings,
    }
    # 指定了报告文件时先落盘再向 stdout 输出；落盘失败抛 AuditError 退出 1，不输出误导性成功状态。
    if opts["report_path"]:
        write_report_file(opts["report_path"], report)

    # audit.done 的 rc 与进程退出码一致；存在阻断项时用 WARN 级别并带 E_VERIFY 原因短码。
    emit_log("WARN" if blocked else "INFO", "audit.done", code,
             f"audit done: entries={entry_count} high={high_n} medium={med_n} low={low_n}",
             err="E_VERIFY: high/medium findings present" if blocked else "")

    # stdout 输出完整 JSON 报告供 CI 解析或重定向归档；ensure_ascii=False 保留中文 fix 可读性。
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()
    return code


def main() -> int:
    """进程入口：调用 run 并把受控错误与未预期异常统一映射为退出码 1，不泄漏敏感异常原文。

    返回值：run 的 0/1/2；AuditError 返回 1；其他 Exception 返回 1 并只记录异常类名。
    --help 抛出的 SystemExit(0) 属于 BaseException，不被 except Exception 拦截，原样退出 0。
    """
    try:
        return run(sys.argv[1:])
    except AuditError as exc:
        # 受控错误的 detail 全部由本脚本固定文案生成，不含凭据值或原始 URL，可安全写日志。
        emit_log("ERROR", "fatal", EXIT_ARG, exc.detail, err=f"{exc.short_code}: audit aborted")
        return EXIT_ARG
    except Exception as exc:
        # 兜底未预期异常：只记录异常类型名（如 MemoryError、RecursionError），不回显 exc 原文。
        emit_log("ERROR", "fatal", EXIT_ARG, f"unexpected internal error ({type(exc).__name__})",
                 err="E_INTERNAL: unexpected failure")
        return EXIT_ARG


# 直接以脚本方式运行时进入 main；作为模块被导入时不执行（便于单元测试导入纯函数）。
if __name__ == "__main__":
    sys.exit(main())
```
条件：见卡头前提；`write_report_file` 在 POSIX 下通过 `os.open` 与 `os.chmod` 保证 0600，在 Windows 下依赖目录 NTFS 继承 ACL 并输出 WARN 提醒；报告先写文件成功后才输出 stdout 并返回 2 或 0。
检测/噪声：可观测行为为 stdout 输出 JSON 报告、stderr JSONL 日志、可选报告文件创建/覆盖（Windows 可见 Sysmon 11 `FileCreate` 或文件审计事件，Linux 可见文件写入与 `fsync`），以及 Python 进程退出码 0/1/2；无网络访问。

## 预期行为与失败分支

在隔离虚拟机或本机一次性临时目录中的离线验证步骤（只用回环与本机文件，不访问任何 SaaS）：

1. 新建临时目录（如 `audit-lab`），把上方第 1/9 至第 9/9 段按顺序拼合（去掉 9 行段标注首行注释）保存为 UTF-8 无 BOM 的 `audit_saas.py`；把前面配置小节的 `policy.json` 与 `manifest.json` 原样保存到同目录。
2. 语法检查：执行 `python -m py_compile audit_saas.py`，正常无输出、退出码 0，并生成 `__pycache__/audit_saas.cpython-311.pyc`（或对应次版本号的 `.pyc`）。
3. 默认策略运行：执行 `python audit_saas.py --manifest ./manifest.json --policy ./policy.json`。因示例策略 `require_token_env_present=false` 且当前未设 `LAB_GH_TOKEN`/`LAB_SLACK_TOKEN`，预期退出码 **0**，stdout 报告中 `status` 为 `"pass"`，`summary` 为 `high=0, medium=0, low=2`（两条 `token_env_missing`，只含环境变量名）；`last_rotated` 若距运行 UTC 日期已超过 30 天，则先看到 `token_rotation_overdue`（medium）并退出 2，属预期日期漂移。
4. 环境变量存在性验证：在当前会话临时给两个环境变量赋任意非秘密占位字符串（例如 bash 执行 `export LAB_GH_TOKEN="lab-placeholder" LAB_SLACK_TOKEN="lab-placeholder"`，PowerShell 执行 `$env:LAB_GH_TOKEN="lab-placeholder"; $env:LAB_SLACK_TOKEN="lab-placeholder"`），再次运行第 3 步命令，预期两条 `token_env_missing` 消失、退出码仍为 0。脚本只检查键存在，不校验字符串内容是不是真令牌。
5. 阻断分支验证：在副本清单中给某条 `scopes` 加入 `"admin"` 或把 `min_interval_sec` 改成 `0`，重跑命令，预期退出码 **2**，stdout 含 `severity: "high"`（`dangerous_scope`）或 `"medium"`（`min_interval_too_small`）的 finding 且 `status: "fail"`。若指定 `--report ./report.json`，POSIX 下用 `ls -l ./report.json`（或 `stat -c '%a' ./report.json`）确认权限为 `-rw-------`（`600`）。
6. 参数错误分支验证：执行 `python audit_saas.py --manifest ./manifest.json --unknown-flag` 或缺省 `--policy`，预期退出码 **1**（不是 2），stdout 无报告，`stderr` 最后一行为 `event: "fatal"`、`rc: 1` 的 JSONL 日志。

| 场景 | 程序行为 | 退出码 | `check` / 短码 / 关键日志 |
| --- | --- | --- | --- |
| `--help` | 打印 `argparse` 帮助文本到 stdout，不读任何配置文件 | 0 | `E_OK`（`SystemExit(0)`，无 `audit.begin`） |
| 全部通过、findings 为空 | stdout 输出 `status: "pass"`，`summary.findings=0`；指定报告文件时先落盘 | 0 | `E_OK`（`audit.done` `rc=0`） |
| 仅有 `low` findings | stdout `status: "pass"`；`low` 项照常写入 `findings`（如未设环境变量、30 天未用 scope） | 0 | `E_OK`（`audit.done` `rc=0`） |
| 存在任一 `high` 或 `medium` | stdout 与报告文件含全部 findings，`status: "fail"`；`stderr` 末尾 `audit.done` 为 WARN | 2 | `E_VERIFY: high/medium findings present`（`audit.done` `rc=2`） |
| 未知参数、`--manifest` 后缺值等 CLI 语法错 | `ExitOneParser.error` 抛 `AuditError`；`stderr` 记 `fatal`，stdout 为空 | 1 | `E_ARG`（不是 `argparse` 默认的 2） |
| 三层均未提供 `manifest` 或 `policy` 路径 | 合并阶段即拒绝，不读 manifest/policy | 1 | `E_ARG`（`fatal`） |
| `safety_factor` 为 `0`、负数、`>1`、`"abc"`、`"nan"` 或布尔值 | 合并校验拒绝 | 1 | `E_ARG`（`fatal`） |
| `max_rotate_days` 为 `0`、负数、`>3650`、`"1.5"` 或布尔值 | 合并校验拒绝 | 1 | `E_ARG`（`fatal`） |
| `log_level` 非大写枚举 | 合并校验拒绝 | 1 | `E_ARG`（`fatal`） |
| 默认 `./cskf.json` 不存在 | 跳过配置 JSON 层，继续用 CLI 与环境变量 | 正常继续 | 无错误日志（`config.loaded` 记录生效阈值） |
| 显式 `--config` 或 `CSKF_CONFIG` 指定的文件不存在/是目录 | 拒绝继续合并 | 1 | `E_NOT_FOUND`（不存在）或 `E_ARG`（非普通文件），进程退出 1 |
| `<MANIFEST>` 或 `<POLICY>` 不存在、是目录、超 1 MiB | `load_json_file` 抛 `AuditError` | 1 | `E_NOT_FOUND` / `E_ARG`（`fatal`） |
| `<MANIFEST>`、`<POLICY>` 或配置文件无读权限（拒绝访问） | `read_bytes` 触发 `PermissionError`，转为 `AuditError` | 1 | `E_PERM` 短码（注意进程退出码仍为 1，不用 D02 的 4） |
| JSON 语法错、含 UTF-8 BOM、非 UTF-8 编码、重复键、`NaN`/`Infinity`、顶层是数组或标量 | `load_json_file` 严格校验拒绝；报告 `err` 只写固定原因，不回显原文片段 | 1 | `E_JSON`（`fatal`） |
| `policy` 缺 `quota_per_min`/`max_ttl_days`/`channels`、数值非正、`allowed_scopes` 为空数组或元素非字符串、可选白名单/布尔开关类型错 | `validate_policy` 拒绝；宁可不运行也不拿错误尺子放行 | 1 | `E_VERIFY`（`fatal`） |
| `manifest.channels` 缺失、不是数组或为空数组 | `audit_manifest` 在循环前抛 `AuditError` | 1 | `E_VERIFY`（`fatal`） |
| manifest 条目嵌套超过 32 层 | 凭据扫描 `iter_fields` 抛 `AuditError`（在写报告前终止） | 1 | `E_VERIFY`（`fatal`） |
| 条目本身不是 JSON 对象（如字符串或数字） | 不抛异常，记 1 条 `entry_invalid`（high），继续审后续条目 | 2（有 high） | `entry_invalid`（high） |
| `<REPORT_PATH>` 父目录不存在、路径非法或磁盘/权限写入失败 | `write_report_file` 抛 `AuditError`；因落盘在 stdout 输出之前，stdout 不输出本次完整报告 | 1 | `E_ARG` / `E_PERM`（`fatal`） |
| 报告已写入但 POSIX `chmod 0600` 失败 | 报告文件保留在磁盘，额外输出一条 `report.perm` WARN，仍按 findings 返回 0 或 2 | 0 或 2 | `report.perm`（`err` 为 `E_PERM: chmod 0600 failed`） |
| 非 POSIX 平台（Windows）写报告 | 文件正常写入并输出 WARN `report.perm` 提醒核对 NTFS ACL；按 findings 返回退出码 | 0 或 2 | `report.perm`（INFO/WARN 流程，rc=0） |

本卡 `check` 字段全集与默认严重级别对照表（方便 jq 按 `check` 统计或接入工单路由）：

| `check` | 默认 severity | 触发条件（对应清单行约束） |
| --- | --- | --- |
| `plaintext_secret_field` | high | 字段名（非 `token_env`）匹配末尾 `token`/`secret`/`password`/`api_key` |
| `credential_url_userinfo` | high | 字符串含 `scheme://user:pass@` 或 `scheme://token@` userinfo |
| `credential_url_query` | high | 字符串 URL 查询串含 `token`/`password`/`api_key`/`secret` 等参数名 |
| `credential_bearer_literal` | high | 字符串含 `Bearer ` 后接 12 位以上令牌形状字符 |
| `token_env_invalid` | high | `token_env` 非 `^[A-Za-z_][A-Za-z0-9_]{0,127}$` 形式（如直接写了令牌值） |
| `token_env_missing` | low 或 medium | 环境变量键未在当前 `os.environ` 中出现（只查键不读值）；由 `require_token_env_present` 决定级别 |
| `scopes_invalid` / `scopes_empty` | medium | `scopes` 非字符串数组/含空白项，或为空数组 |
| `scope_not_allowed` | high | `scopes` 不是 `policy.channels[channel].allowed_scopes` 的子集 |
| `dangerous_scope` | high | 含通配（`*`）、`admin` 或 `offline_access` 且未在 `allow_dangerous_scopes` 精确字面量白名单放行 |
| `scopes_duplicate` | low | `scopes` 内有重复字符串 |
| `scope_unused_30d` | low | 提供可选 `scope_idle_days` 时，已授予 scope 的未使用天数 ≥30 |
| `max_rpm_invalid` | medium | `max_requests_per_min` 非正数、布尔、NaN 或无穷大 |
| `quota_exceeded` | high | `max_requests_per_min > quota_per_min * safety_factor` |
| `min_interval_invalid` | medium | `min_interval_sec` 非数值、布尔或负数 |
| `min_interval_too_small` | medium | `min_interval_sec < ceil(60 / max_requests_per_min)` |
| `token_ttl_invalid` | medium | `token_ttl_days` 非正整数（排除布尔） |
| `token_ttl_exceeded` | high | `token_ttl_days > max_ttl_days`（通道覆盖优先） |
| `last_rotated_invalid` | medium | `last_rotated` 非严格 `YYYY-MM-DD` 或历法日期不存在 |
| `last_rotated_future` | medium | `last_rotated` 晚于当前 UTC 日期 |
| `token_rotation_overdue` | medium | 距今 `(today - last_rotated).days > max_rotate_days` |
| `not_dedicated_account` | high | `dedicated_account` 不是布尔 `true`（`false`、缺失、`1`、`"true"` 均命中） |
| `audit_log_missing` | high | `audit_log` 为空串、空白串、空对象、`null` 或缺失 |
| `audit_retention_invalid` / `audit_retention_short` | medium | `retention_days` 非整数（含布尔），或整数小于 30 天 |
| `alert_on_invalid` / `alert_rules_missing` | medium | `alert_on` 不是字符串/整数数组，或缺少 `401`、`403`、`429`、`new_ip` 之一 |
| `channel_name_invalid` / `channel_not_in_policy` | medium / high | `channel` 标识格式非法；或通道未在 `policy.channels` 登记 |

用 `jq`（1.7+）核对报告结构与按严重度筛出阻断项的示例（只处理本地产出的报告文件）：

- `jq -e '.summary.findings == (.findings | length) and .summary.high + .summary.medium + .summary.low == .summary.findings' ./report.json`：核对计数字段自洽，返回 `true`、退出码 0。
- `jq '[.findings[] | select(.severity == "high" or .severity == "medium") | {check, channel, fix}]' ./report.json`：只提取阻断 CI 的项目摘要（输出不含任何凭据值）。

接入 CI / pre-commit 时的返回码处理约定：直接以本脚本退出码作为门禁结论——`0` 放行合并或继续巡检，`2` 阻断合并/发布并把 stdout 的 `findings` 作为评审意见展示，`1` 视为流水线配置或输入文件损坏（应当告警给平台维护者修流水线，而不是让开发者去改业务 scope）。若 pre-commit 框架把「任何非零退出」都显示为 hook 失败，需要告知贡献者查看 stdout JSON 里的 `severity` 与 `fix`：退出 2 表示配置需整改，退出 1 表示 YAML/JSON 路径或策略文件本身坏了。在 Linux/macOS 上也可在 hook 包装脚本中把 `rc=1` 转成单独的「基础设施错误」通知。

## 对应检测观测

本卡自身是**配置侧预防控制**（ preventive / pre-deployment check ），产生的 findings 回答的是「这个通道被批准的配置是否容易滥用或缺乏可审计性」，而不是「攻击已经发生」。防守落地时需要把两层证据分开关联：① 本脚本产出的 JSON 报告与退出码（配置门禁层）；② SaaS 平台审计日志、身份提供方登录日志、API 网关/反向代理访问日志与主机进程遥测（运行期观测层）。只接入第①层会在令牌已泄漏、攻击者根本不按你的 manifest 配置发包时漏报；只接入第②层则难以及时发现过度授权与长期未轮换的隐患。

配置检查结果接入审计的方法：把报告文件（POSIX 0600）写入受控目录并由 SIEM 文件采集器以 JSON 模式读取，或在 CI 中把 stdout 报告归档到带访问控制的安全构件库并设置 `check` + `channel` + `severity` 为索引字段；SIEM 告警映射建议为「CI 巡检批次退出码 2 且新增 `high` finding」通知平台安全负责人，而不是每次重复出现已知存量 low 就报警。具体规则名与阈值按本库约定**写卡时回填**（本卡未在 SIEM 中实测）。

下表逐项对应交接清单的七类检测观测（阈值均为调参方向，未实测，上线前需在隔离靶场采集基线后回填）：

| 观测项 | 脚本侧静态信号 | 平台 / 代理 / 主机侧观测点与字段 | 误报与漏报条件 |
| --- | --- | --- | --- |
| 宽权限或 30 天未用 scope | `scope_not_allowed`（high）、`dangerous_scope`（high，通配/`admin`/`offline_access`）、`scope_unused_30d`（low，依赖可选 `scope_idle_days`） | Entra 同意/服务主体权限授予审计（库内 `permissions-consent-overview.md` 与检测映射第 2.1、3 节：关注高风险 delegated/app-only 权限、`offline_access`、新装应用同意）；CloudTrail `eventName` 如 IAM 权限策略变更、`userIdentity`、授予的 `scope`/策略文档；GitHub 审计日志中的 PAT 权限范围与授权变更；API 网关/代理日志中「只读 scope 令牌实际调用了写/删除管理端点」的 method+path 组合。30 天未用 scope 需以平台侧「令牌/应用最近权限调用记录」或审计日志中 `scope` 维度按 30 天窗口聚合核对（部分 SaaS 只记录到应用级而非 scope 级调用，存在粒度盲区） | 刚授权的测试应用尚未跑全部业务流程会呈现「部分 scope 近 30 天未用」；新功能上线导致 `allowed_scopes` 未同步更新会误报 `scope_not_allowed`。攻击者若只用已授予的单个高权限 scope（如整个仓库写权限中的单一权限）而不超 `allowed_scopes`，静态子集检查不会命中，须结合运行时「该 scope 从未在基线出现却突然调用」行为分析 |
| 401/403 激增 | `alert_on` 缺少 `"401"`/`"403"` 报 `alert_rules_missing`（medium）；`token_ttl_exceeded` 或轮换过期令牌可能在续期前出现 401 | SaaS API 访问日志、反向代理或 API 网关日志中 HTTP 状态码 `401`（未认证/令牌失效，RFC 9110 §15.5.2）与 `403`（已认证但权限不足/被拒，RFC 9110 §15.5.4）计数；Entra 登录日志 `resultType != 0`（失败结果码）按 `appId`、`ipAddress`、`correlationId` 聚合；CloudTrail 中 `errorCode`（如 `AccessDenied`、`InvalidClientTokenId` 类鉴权错误）按 `sourceIPAddress` 与 `userIdentity` 聚合。同一 `token_env` 对应身份或同一来源 IP 在 5–15 分钟窗口内 401/403 较基线突增是候选规则方向 | 正常令牌到期或刚轮换后旧客户端重试会产生短暂 401 脉冲；客户端重试风暴（无退避固定重试）与扫描探测都会触发。攻击者窃取到**权限刚好匹配**的有效令牌做正常读取时可长期 200，完全不产生 401/403，因此不能只靠 401/403 发现令牌滥用 |
| 429 频发 | `quota_exceeded`（high）、`min_interval_too_small`（medium）在上线前预测 429 风险；`alert_on` 缺 `"429"` 报 `alert_rules_missing` | API 网关/代理与 SaaS 响应日志的 HTTP `429`（Too Many Requests，RFC 6585 §4）及响应头 `Retry-After`；CloudTrail/平台限流指标；客户端侧单位时间请求数 vs `quota_per_min`、429 占比按时间序列突增。客户端无视 `Retry-After` 固定高频重试（例如 429 后 <1 秒立即同请求重发）是强行为特征 | 平台全局容量保护或相邻租户共享配额会导致同出口 IP 的其他无辜用户一起收 429；CI 多 job 并发跑同一测试应用也会短时推高 429。有些 SaaS 返回 `200` + 业务错误体表示限流（如某些聊天/协作 API 的 `ratelimited` 业务码），只看 HTTP 状态码会漏，需要同时解析响应体错误字段（参见本目录 [Slack频道轮询与回复](Slack频道轮询与回复.md) 第 6–7 条） |
| 令牌超期未轮换 | `token_rotation_overdue`（medium，`last_rotated` 距今超 `<MAX_ROTATE_DAYS>`）、`token_ttl_exceeded`（high）、`token_ttl_invalid`（medium）、`last_rotated_invalid`/`last_rotated_future`（medium） | CloudTrail 中 IAM Access Key 生命周期事件（`CreateAccessKey`、删除/更新密钥相关 `eventName`）与 `GetAccessKeyLastUsed` 等查询结果中的最近使用时间/密钥年龄；Entra 应用或服务主体凭据（密码/密钥凭据）添加、过期时间与凭据变更审计；SaaS 后台显示的 Token 创建时间、`last_used_at` 或 PAT 过期日期。审计侧规则可按「凭据创建/上次轮换时间距今天数 > 策略上限且无在途轮换工单」周期性比对 | manifest 里的 `last_rotated` 是**自报字段**：若有人手工改了文件却没在 SaaS 后台真轮换，静态检查会被骗过。因此运行期巡检应以 SaaS 侧真实凭据创建/轮换时间为准回写清单，本脚本只负责校验回写后的格式与窗口。服务账号长期常驻工作负载轮换期间若双令牌并存过渡，新旧并存窗口内可能出现短暂日期不一致 |
| 令牌来源新 IP/ASN | `alert_on` 缺 `"new_ip"` 报 `alert_rules_missing`（medium）；本脚本离线不采集当前 IP | CloudTrail 事件字段 `sourceIPAddress`、`userAgent`；Entra 登录日志 `ipAddress`、`userAgent`、条件访问/位置信息；自建 API 反向代理/Zeek `conn.log` 的目的外联源或入站源 IP（视观测点在出口还是入口而定）与 ASN 归属库。以 `token`/`appId`/`principal` 维度维护近 30 天已见 IP/ASN 基线，首次出现新 `/32`、新 ASN 或住宅/代理 ASN 时触发 `new_ip` 告警 | 家庭宽带动态拨号、移动热点、企业 NAT 出口池轮换、云 NAT 网关多 EIP 与 VPN 切换都会产生「新 IP/新 ASN」误报；云厂商 NAT 网关共享 EIP 使 ASN 长期不变但 IP 段变化。攻击者若从与受害者企业相同的代理出口或已被信任的办公网内跳板发起调用，`new_ip` 不会触发，需叠加 UA、TLS 指纹、请求时间分布与设备/会话上下文判断 |
| 非专用账号 | `not_dedicated_account`（high，`dedicated_account` 非 `is True`） | 身份审计日志中同一账号同时出现交互式人工登录（浏览器 SSO、MFA 交互事件）与该账号名下机器令牌/API 密钥高频非交互调用；CloudTrail `userIdentity.type`（如 IAMUser 与 AssumedRole 混用模式）、Entra 登录日志的登录流/客户端类型与令牌颁发类型混杂。非专用账号的 API 调用权限边界跟随个人权限变化（员工转岗/升职后令牌权限被动扩大） | 明确归属个人的开发者个人调试令牌也可能有交互登录记录；专用服务账号在极少数运维应急时被人工登录排障，会产生一次人工登录噪声。判定应以「账号生命周期是否归个人所有、是否多人共享凭据、权限是否随个人变动」为主，审计事件关联为辅 |
| 无审计日志的通道 | `audit_log_missing`（high）、`audit_retention_short`（medium，<30 天）、`audit_retention_invalid`（medium）、`alert_rules_missing`/`alert_on_invalid`（medium） | 平台审计流开关与投递状态监控（如 CloudTrail trail 是否 logging、是否启用所需数据事件；Entra 诊断设置是否把 Sign-in/Audit logs 发到 Log Analytics/Event Hub；SaaS 企业版审计日志导出是否连续心跳）。CloudTrail 管理事件默认覆盖控制面，但 S3 对象级数据事件、部分队列/数据面调用默认不记（参见 R-C2X-120 行说明与 `logging-using-cloudtrail.md`），只看管理事件会漏对象读写 | 「`audit_log` 字段填了名字」不等于日志真的在流动：字段非空只解决配置声明问题，SIEM 侧仍需按数据源做「日志心跳中断 > N 分钟」的活跃性监控。低成本/免费档 SaaS 套餐可能根本不提供完整 API 审计日志，属于平台能力限制，需在网络出口代理侧补 HTTP 元数据日志（注意脱敏 `Authorization` 头） |

本脚本运行自身的可观测行为（供靶场教学区分「审计工具行为」与「被审计通道行为」）：

- **零网络外联基线。** 脚本没有任何 socket/HTTP/DNS 代码路径。在 Windows 靶场可用 Sysmon 3（`NetworkConnect`，字段 `Image`、`DestinationIp`、`DestinationPort`）或 Zeek `conn.log` 验证运行 `python audit_saas.py ...` 期间该进程没有任何外联连接；若同名命令行进程出现出站连接，应怀疑运行的不是本卡文件或执行环境被植入代理包装。
- **进程与命令行观测。** Windows Sysmon 1（`ProcessCreate`）与安全日志 4688（启用命令行记录时）可见 `python.exe`/`python3` 启动及命令行参数 `--manifest`/`--policy`/`--report`（这些参数只含本地路径，不含令牌值）；父进程在 pre-commit 场景通常是 `git`/`python`（pre-commit 框架）或 shell，在 CI 场景是 CI runner 进程。Linux 可用 auditd `execve`（`SYSCALL` 类型）记录 `python3` 调用参数与退出码（`EXIT` 记录中的退出状态 0/1/2）。
- **文件与报告权限观测。** `py_compile` 会写入 `__pycache__` 目录（Sysmon 11 `FileCreate` 可见 `.pyc` 创建）；带 `--report` 运行会创建/截断报告文件并 `fsync`。若开启目录 SACL，Windows 安全日志 4663（文件访问）或 Sysmon 10/11 周边事件（Sysmon 11 记录创建/覆盖写）可核对报告文件权限是否被非预期进程修改；Linux 可用 `stat -c '%a' <REPORT_PATH>` 复核为 `600`。`audit_saas.py` 读取 manifest/policy 时不会修改原文件（核对文件哈希或 mtime 不变即可验证只读性）。

ATT&CK 规则覆盖回填：

- **T1078.004 — Valid Accounts: Cloud Accounts（有效账户：云账户）**：攻击者获取并滥用云平台或 SaaS 的令牌/密钥后以合法云身份调用服务。本卡静态侧对应收窄可滥用的权限面与寿命面（`scope_not_allowed`、`dangerous_scope`、`token_ttl_exceeded`、`not_dedicated_account`、`token_rotation_overdue`），运行期侧对应「新 IP/ASN 使用令牌」「401/403 与 429 组合异常」「超出授权范围/API 模式的访问」。库内参考：[云身份与OAuth滥用检测映射](../../../../云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md)（第 1–3、6 节含 Entra 与 CloudTrail 观测字段、`offline_access` 与高权限同意告警方向及覆盖盲区）、[ATT&CK STIX 子集](../../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/enterprise-techniques-subset.json)（含 `T1078.004` 对象）与库内 [AtomicRedTeam T1078.004 原文](../../../../身份权限/凭据获取与身份攻击/AtomicRedTeam/atomics/T1078.004/T1078.004.md)（原子测试说明，仅静态阅读未执行）。官方条目：<https://attack.mitre.org/techniques/T1078/004/>。本卡专属 Sigma/平台规则名与阈值**写卡时回填**。
- **T1552.001 — Unsecured Credentials: Credentials In Files（不安全凭据：文件中的凭据）**：攻击者在磁盘配置、脚本、环境文件与历史记录中搜索明文凭据。本卡是面向该风险的**源头收敛**：`plaintext_secret_field`、`credential_url_userinfo`、`credential_url_query`、`credential_bearer_literal` 四条 high 规则阻止令牌被写进通道清单、仓库与 CI 配置，配合 0600 报告权限避免在报告侧二次落盘敏感数据。运行期检测侧应对异常进程批量执行含 `token`、`password`、`secret` 关键词的文件搜索（如 `grep -r`、`findstr /s`、`find` 匹配配置/`.env` 文件）及非授权进程读取凭据目录的行为做监控——库内已有对应注释与原文：[文件与历史记录凭据搜索-T1552](../../../../身份权限/凭据获取与身份攻击/文件与历史记录凭据搜索-T1552.md)、[AtomicRedTeam T1552.001 原文](../../../../身份权限/凭据获取与身份攻击/AtomicRedTeam/atomics/T1552.001/T1552.001.md)（含递归 grep、`findstr`、查找 `.env` 等原子示例，本卡未执行），官方条目：<https://attack.mitre.org/techniques/T1552/001/>。需要强调：本脚本**不能**阻止攻击者去读取系统其他路径的 `.env` 或进程环境变量，也不提供对主机凭据搜索命令的阻断；T1552.001 主机侧 Sigma 规则与阈值**写卡时回填**（可参考库内现有 Sigma 规则库与上述原子原文中的命令行关键词设计，先在隔离靶场验证误报）。

覆盖边界小结（避免把代码卡能力夸大成万能防护）：

- 静态检查无法核实 `scopes` 是否在 SaaS 后台**真实授予**——manifest 写了最小 scope，后台实际授了管理员权限时，本脚本查不出来；必须由 SaaS 侧应用/令牌元数据导出工具定期把真实 scope 同步进 manifest 或做双边 diff（该同步工具不在本卡范围，需按各平台授权 API 单独实现）。
- `last_rotated`、`scope_idle_days`、`dedicated_account` 都是声明或导入字段；信任链依赖维护 manifest 的流程可信（代码评审、分支保护、不可篡改的巡检数据源）。攻击者若已能任意改 manifest 和策略文件，应先审计 `<POLICY>` 仓库写权限与 CI 审批流。
- 脚本不解析加密或混淆后的凭据存储（如 base64 编码后的 JSON 字符串字段里藏了令牌），只对明文字段、URL 与常见 Bearer 字面量做确定性匹配；这层边界是为了避免误报正常编码数据。检测编码混淆凭据需结合熵分析与高置信令牌前缀规则，并承担误报评估成本。

## 清理与回滚

本卡脚本对系统与远端均无持久副作用：不创建服务、计划任务、注册表项或 cron，不修改远端 scope、不轮换也不吊销 SaaS 令牌，不修改 `manifest.json` 或 `policy.json` 原文件，也不修改环境变量。需要清理的只有本地测试产物与测试 shell 会话中的环境变量。

- **删除本地产物（在隔离临时目录内执行，只删测试文件名，不使用宽泛递归删除）**：
  - bash：`rm -f ./audit-report.json ./__pycache__/audit_saas.cpython-*.pyc` 后用 `rmdir ./__pycache__ 2>/dev/null || true` 删除已清空的缓存目录；临时测试副本 `manifest.json`、`policy.json`、`cskf.json` 与 `audit_saas.py` 按是否需要保留复测决定删除（`rm -f ./manifest.json ./policy.json ./cskf.json`），测试结束建议删除整个一次性临时目录内容后回到上级目录用 `rmdir` 移除空目录。
  - PowerShell：`Remove-Item -Force -ErrorAction SilentlyContinue .\audit-report.json, .\__pycache__\audit_saas.cpython-*.pyc`；`__pycache__` 为空后用 `Remove-Item .\__pycache__ -ErrorAction SilentlyContinue` 移除；临时 `manifest.json`、`policy.json`、`cskf.json` 同法处理。
- **清理会话环境变量**（只清除本次测试 shell 设置的项，不影响其他终端）：
  - bash：`unset CSKF_MANIFEST CSKF_POLICY CSKF_REPORT_PATH CSKF_SAFETY_FACTOR CSKF_MAX_ROTATE_DAYS CSKF_CONFIG CSKF_LOG_LEVEL LAB_GH_TOKEN LAB_SLACK_TOKEN`
  - PowerShell：`Remove-Item Env:CSKF_MANIFEST, Env:CSKF_POLICY, Env:CSKF_REPORT_PATH, Env:CSKF_SAFETY_FACTOR, Env:CSKF_MAX_ROTATE_DAYS, Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL, Env:LAB_GH_TOKEN, Env:LAB_SLACK_TOKEN -ErrorAction SilentlyContinue`
  - 若曾把真实测试令牌写进过命令行环境变量赋值语句，shell 历史文件（如 `~/.bash_history` 或 PowerShell 历史文件）可能留有记录，应清理对应历史行并轮换该测试令牌；本卡流程只要求设置环境变量占位名或一次性非秘密占位字符串，不要往命令行粘贴真实令牌。
- **远端测试环境回滚（仅当测试过程中人工在隔离 SaaS 租户/测试仓库改过配置时）**：若为了构造对照样本在测试后台添加过 `admin` 等宽 scope、开启过测试应用授权或生成过测试 PAT/密钥，完成后在测试租户/测试仓库后台撤销临时提权、恢复最小 scope、吊销临时测试令牌，并删除测试专用 webhook/审计转发目标。这些改动不是本脚本发起的，脚本自身不需要也不执行远端回滚。隔离虚拟机可直接恢复快照以一次性还原系统状态。
- **复验方法**：确认临时目录中不再残留 `.json` 报告与 `__pycache__`（bash `ls -la`；PowerShell `Get-ChildItem -Force`）；`stat -c '%a' <REPORT_PATH>` 在删除前应显示 `600`（若测试保留了报告）；新开的干净 shell 中执行 `env | grep -E 'CSKF_|LAB_'`（或 PowerShell `Get-ChildItem Env: | Where-Object Name -Match 'CSKF_|LAB_'`）确认无本次遗留环境变量；在仓库根目录执行 `git status --short` 确认除本卡 Markdown 文件外无其他未预期改动或二进制、日志残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（「代码卡」卡头 7 字段、`###` 分段与收尾四节格式、写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（直接文风与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：第 2.1、2.4 节占位符四层注入与 `<CONFIG_FILE>`/`<LOG_LEVEL>`、第 4 节 JSON Lines 日志字段、第 5.2 节 `E_*` 短码取值、第 7.1 节分段与注释细则、第 8 节 Python 3.11+ 基线；本卡按 R-C2X-128 清单行覆盖退出码语义，未修改该公共文件）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-128 行调用链、占位符与检测观测要求）。
- [云身份与 OAuth 滥用：检测映射](../../../../云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md)、[机制与源码拆解](../../../../云与容器/容器与云原生/云身份与OAuth滥用/机制与源码拆解.md)、[来源说明：云身份与 OAuth 滥用](../../../../参考资料/来源说明/红队与对抗/云身份与OAuth滥用.md)：Entra ID 登录/同意日志、CloudTrail `sourceIPAddress`/`userIdentity`/`eventName`、Sigma 规则方向中 `offline_access` 与高权限授权的观测条件与误报边界。
- 库内归档上游原文（取得日期 2026-12-20）：[RFC 9700 rfc9700.txt](../../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/RFC9700/rfc9700.txt)（第 2.3 节 *Access Token Privilege Restriction*：访问令牌权限应限制到所需最小集；第 4.14 节 *Refresh Token Protection*：刷新令牌保护与轮换，对应 `offline_access` 长期刷新能力的风险背景）、[Entra 权限与同意概述](../../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/entra-docs/docs/identity-platform/permissions-consent-overview.md)（scope、delegated/application 权限与同意模型）、[MITRE ATT&CK STIX 派生抽取件](../../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/attack-stix-data/enterprise-techniques-subset.json)（含 `T1078.004` 对象，固定提交 `a8db2f52eb933c9c99060c123e088b3326d3a607`）、[CloudTrail 日志记录 IAM 文档](../../../../云与容器/容器与云原生/云身份与OAuth滥用/上游原文/aws-iam-docs/doc_source/logging-using-cloudtrail.md)（CloudTrail 管理事件记录范围与边界）。
- [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（通道侧审计记录面、隔离与停止条件；与 C2/任务通道审计关联）、[文件与历史记录凭据搜索-T1552](../../../../身份权限/凭据获取与身份攻击/文件与历史记录凭据搜索-T1552.md)（T1552.001 在文件中搜索凭据的原子注释与检测背景）、[AtomicRedTeam T1552.001](../../../../身份权限/凭据获取与身份攻击/AtomicRedTeam/atomics/T1552.001/T1552.001.md) 与 [AtomicRedTeam T1078.004](../../../../身份权限/凭据获取与身份攻击/AtomicRedTeam/atomics/T1078.004/T1078.004.md)（仅静态阅读的原子测试原文，未执行）。
- 同目录对照卡：[Slack频道轮询与回复](Slack频道轮询与回复.md)（R-C2X-117，429 业务码与 `Retry-After` 分支、最小 scope 约定）、[GitHub议题Gist与Actions轮询](GitHub议题Gist与Actions轮询.md)（R-C2X-116，fine-grained PAT 最小权限与 403/429 退避）、[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md)（R-C2X-115，Entra 应用权限与最小资源范围约束）。

### 官方标准与文档出处（编写日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本与核对内容 | 许可 / 核对说明 |
| --- | --- | --- | --- | --- |
| RFC 9700: Best Current Practice for OAuth 2.0 Security | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc9700> | BCP 240，2025-01；核对库内归档文本第 2.3 节（访问令牌权限最小化）与第 4.14 节（刷新令牌保护、轮换） | IETF Trust 文档条款（BCP 78），代码组件 Revised BSD License（据库内来源说明）；库内取得 2026-12-20 |
| RFC 6749: The OAuth 2.0 Authorization Framework（§3.3 Access Token Scope、§10 安全考虑） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc6749> | 2012-10；scope 参数授权范围语义按标准条款引用 | IETF Trust 条款；本次未联网重新抓取全文，作为基础协议出处标注 |
| RFC 6750: The OAuth 2.0 Authorization Framework: Bearer Token Usage（§2 令牌传输方式、§5 安全考虑） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc6750> | 2012-10；Bearer 令牌优先经 `Authorization` 头传输、避免在 URI/查询串携带导致日志与 Referer 泄漏的口径 | IETF Trust 条款；本次未联网重新抓取全文，作为标准出处标注 |
| RFC 9110: HTTP Semantics（§15.5.2 401 Unauthorized、§15.5.4 403 Forbidden） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc9110> | STD 97，2022-06；401 与 403 状态码语义 | IETF Trust 条款；D02 已核对 HTTP 语义标准，本次按标准节号引用 |
| RFC 6585: Additional HTTP Status Codes（§4 429 Too Many Requests） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc6585> | 2012-04；429 状态码与限流语义（含 `Retry-After` 建议） | IETF Trust 条款；D02 已引用该节，本次按标准节号引用 |
| Python 3.11 标准库文档（argparse、json、math、os、datetime、pathlib） | Python Software Foundation | <https://docs.python.org/3.11/library/index.html> | Python 3.11 分支；`ArgumentParser.error` 默认退出 2、`json.loads` 的 `object_pairs_hook`/`parse_constant`、Python 3.11 `date.fromisoformat` 支持紧凑格式、`os.open` 权限模式与 `os.environ` 映射语义 | PSF License；按 Python 3.11 标准库公开行为口径编写核对，本次未运行解释器实测 |
| MITRE ATT&CK：T1078.004 Cloud Accounts；T1552.001 Credentials In Files | The MITRE Corporation | <https://attack.mitre.org/techniques/T1078/004/> ；<https://attack.mitre.org/techniques/T1552/001/> | 编号与名称用于规则覆盖回填；`T1078.004` 另由库内 STIX 子集核对，`T1552.001` 由库内 AtomicRedTeam 原文与中文注释交叉核对 | MITRE ATT&CK Terms of Use / CC BY-SA 4.0 条款（编号与名称仅作标注，具体以官方站点条款为准）；本次未联网抓取页面版本号 |

### 许可

本卡文字与所附 `audit_saas.py` 源码均为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 RFC 编号与节号、OAuth 与 HTTP 状态码名称、Python 库与函数名、MITRE ATT&CK 技术编号与名称归各自发布方所有，仅作出处标注与机制对照；未复制第三方脚本代码。示例中的通道名（`github_issues`、`slack_poll`）、环境变量名（`LAB_GH_TOKEN`、`LAB_SLACK_TOKEN`）、逻辑审计流名、`127.0.0.1` 回环地址与日期时间均为隔离靶场示意值，不包含真实 C2 地址、真实域名、令牌、口令、密钥或主机信息。

证据状态：文档核对（静态撰写并对照库内归档 RFC 9700/Entra/STIX 文本、D02 约定与 Python 3.11 标准库行为核对；未执行 `py_compile` 或脚本、未运行 pre-commit/CI、未采集实机或平台日志，不标 `靶场实测`）。
取得日期：2026-12-23。


