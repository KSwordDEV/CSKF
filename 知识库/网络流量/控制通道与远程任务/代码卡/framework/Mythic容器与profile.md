# Mythic payload type 与 C2 profile 容器配置（R-C2X-93）
语言/运行时：配置格式为 Dockerfile、Docker Compose v2（YAML）、JSON（`rabbitmq_config.json`、profile 参数 JSON / `config.json`、`cskf.json`），附 Python 3.11+ 标准库静态核对与渲染脚本；容器运行时为 Mythic 3.4.x 的 Python/Go 扩展容器 ｜ 平台与架构：Linux x86_64 宿主机上的本地隔离 Docker 网络（Mythic 后端、PostgreSQL、RabbitMQ 与自建 payload type / C2 profile 容器） ｜ 依赖与版本：Mythic 3.4.x（库内 `VERSION` 为 `3.4.36`，固定提交 `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`）、Docker Engine 24+ 与 Docker Compose v2.20+、Python 3.11+（辅助脚本仅标准库）、jq 1.7+ ｜ 前提与权限：仅本地隔离 docker 网络（`internal: true` 或仅 `127.0.0.1` 端口映射），使用自建镜像、自签测试证书与测试配置；当前用户具备 Docker 运行权限；不连接公网 C2 或真实目标 ｜ 动作：核对 payload type 容器 `Dockerfile`/`docker-compose.yml`/`rabbitmq_config.json`/`payload_type/payload.py`（名称、`SupportedOS`、`Wrapper`、`SupportedC2`、`C2ParameterDeviations` 与 builder）和 C2 profile 容器 `Dockerfile`/`docker-compose.yml`/`c2_code/`（对外 HTTP 与 `PushC2` gRPC 客户端字段）及 profile 参数 JSON 九键，并用 `C2profile` 结构字段核对运行状态；脚本只做静态解析与本地文件渲染，不启动容器、不导入或执行被检代码 ｜ 占位符：`<MYTHIC_HOST>`、`<RABBITMQ_PASSWORD>`、`<C2_PORT>`、`<CALLBACK_HOST>`，辅助脚本另用 D02 `<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的需求行 R-C2X-93，面向防守方与学习者说明 Mythic 3.4.x 中两类扩展容器的配置组成、运行边界、参数流向与检测观测：一类是 **payload type 容器**（声明 agent 能力、支持的操作系统、包裹关系、支持的 C2 列表与构建参数，接收构建消息产出 payload），另一类是 **C2 profile 容器**（声明通道参数、运行对外监听服务，并通过 RabbitMQ 或 `PushC2` gRPC 流把 agent 消息送入 Mythic 后端）。机制背景对照库内 [机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 4.3 节（第 219–225 行，容器化构建与构建步骤表）和第 5.3 节（第 257–261 行，C2 profile 容器与参数偏离）。

上游固定提交为 Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（`VERSION` 为 `3.4.36`，BSD-3-Clause），库内归档了数据库结构体、`pushC2GRPC.proto`、`constants.go`、RabbitMQ 构建/消息处理代码与 Webhook 控制器，但**未归档**具体 payload type 容器（如 `apollo`/`poseidon` 的 `payload.py`）、具体 C2 profile 容器（如公开仓库 `MythicC2Profiles/http` 的 `Dockerfile`、`docker-compose.yml`、`c2_code/` 与 `config.json`）以及 Mythic 顶层 `docker-compose.yml`（见 [来源说明：开源 C2 框架架构](../../../../参考资料/来源说明/红队与对抗/开源C2框架架构.md) 第 47–49 行已知缺口）。因此本卡采取两条证据线分开写：

- **源码可证实部分**：Go 结构体字段与 `db` tag、`pushC2GRPC.proto` 包名/方法/字段编号与类型、RabbitMQ exchange 与 routing key、构建前 OPSEC/Config 检查与 `Running`/`IsP2P` 分支、`aes256_hmac` 与 `none` 加解密分派、Base64 解码与回调创建落库链路，均给出库内行号。
- **容器仓库侧约定部分**：`rabbitmq_config.json` 六键、Python `PayloadType` 子类的 snake_case 属性、C2 profile `config.json` 与九项 HTTP 参数键名，按清单行与 Mythic 3.x 容器接口惯例整理，**具体键名、`get_uri`/`post_uri` 是否带前导斜杠、头字段是合并的 `headers` 还是拆分的 `get_headers`/`post_headers`、`default_value` 字段拼写，必须以实际选用的公开 profile/payload 仓库固定 commit 中的 `config.json` 参数定义复核**。本卡核对脚本对公开 profile 键名差异提供显式放宽开关，而不把未归档仓库的细节写成已实测事实。

所有示例只使用本机回环地址 `127.0.0.1`、Docker 内部服务名、`.test` 保留域名、自建测试端口 `8443` 与占位符；不写真实域名、公网 IP、真实口令、令牌或外部服务地址。脚本产出的 `payload.py` 构建方法只抛 `NotImplementedError`，C2 profile 的 `c2_code` 示例只是绑定回环的静态 HTTP 应答桩加纯内存字段构造函数：**不生成真实植入体、不执行命令、不连接真实 C2、不调用 `docker` 或 `docker compose`**。如需把渲染结果接入真实 Mythic 隔离部署，仍须在断网靶机内手工核对上游接口并自行承担容器运行后果。配置注入、JSON Lines 日志与退出码遵循 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），格式遵循 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，注释遵循 [写作规范](../../../../../项目文档/写作规范.md)。本卡仅做静态阅读与文档核对，**未构建镜像、未启动 Mythic、未运行脚本、未采集抓包或数据库实测记录**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **两类容器的职责与三条内部/外部边界**。payload type 容器只负责「按构建参数产出文件并回报构建状态」，不直接对外监听 agent 流量；C2 profile 容器负责「对外提供 agent 传输端点（HTTP 或其他协议）+ 把收到的 agent 字节流转交 Mythic」。三条边界必须分开观测：① 被控测试机/agent ↔ C2 profile 容器监听器（`<CALLBACK_HOST>:<C2_PORT>`，URI/头/TLS 形态由 profile 决定）；② C2 profile 容器 ↔ Mythic 后端内部通道（RabbitMQ AMQP，或 `PushC2` gRPC 双向流）；③ Mythic 后端 ↔ RabbitMQ/PostgreSQL（构建请求 `<container>_payload_build`、OPSEC/Config RPC、构建结果 `pt_build_response` 与任务状态落库）。防守方如果把 `pushC2` gRPC 流量当成被控机出站流量，会找错观测主机——`pushC2` 只存在于 profile 容器与 Mythic 后端之间（[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 261 行）。

2. **payload type 容器目录与 `Dockerfile`**。最小组成是 `Dockerfile`、`docker-compose.yml`、`rabbitmq_config.json` 与 `payload_type/payload.py`（以及命令模块、`build` 辅助脚本等）。`Dockerfile` 指定基础镜像与 `ENTRYPOINT`：Mythic Python 容器常见入口是运行容器主程序（由它初始化 RabbitMQ 消费者并同步 `PayloadType` 定义），本卡静态教学模板的 `ENTRYPOINT` 只运行本地说明脚本，**不要把教学桩的 `ENTRYPOINT` 原样当成可上线 agent 构建器的入口**。核对要点：基础镜像锁定非 `latest` 标签（离线靶场提前导入镜像并核对摘要）；禁止 `ADD http(s)://...` 在线拉取；建议非 root `USER` 与只读卷挂载；口令文件（`rabbitmq_config.json`）不要在构建期 `COPY` 进镜像层，而应在运行时只读挂载。

3. **`docker-compose.yml` 的 `mythic_payloadtype_container` 服务、网络与卷**。清单要求核对的 Compose 服务键为 `mythic_payloadtype_container`（上游安装器实际生成的服务键可能按插件命名，如与目录/插件同名，阅读第三方插件 Compose 时以实际服务键与 `build`/`container_name` 对照，本卡模板与严格检查默认使用该键）。服务需挂到 Mythic 所在网络才能解析 RabbitMQ 与后端地址：上游共享网络通常由 Mythic 主 Compose 创建，插件侧用 `external: true` 引用；纯离线靶场更推荐专用 `internal: true` 桥接网络，并在同一网络内放置自建 RabbitMQ/后端测试容器，避免插件容器触达宿主机外网。端口映射的坑：Compose 写 `"8443:8443"` 会绑定 `0.0.0.0`（所有网卡），写 `"127.0.0.1:8443:8443"` 才只绑定回环；而挂在 `internal: true` 网络上的服务若跨网段转发受限，最稳妥的外部测试客户端接入方式是**把测试客户端也作为容器接入同一隔离网络**。卷挂载严禁把 `/var/run/docker.sock` 挂进非必要容器（等价于给出宿主机 root 级 Docker 控制面），也不挂来源含 `..` 的越界路径；构建源码卷建议 `:ro`。

4. **`rabbitmq_config.json` 六个键与 AMQP 失败面**。六个键为 `username`、`password`、`virtual_host`、`host`、`port`、`gateway`：`host`/`port` 指向 RabbitMQ 服务（AMQP 默认 5672），`username`/`password` 是 RabbitMQ 用户凭据（与数据库用户或操作员账号不是同一套，容器侧以 RabbitMQ 授权为准），`virtual_host` 是 AMQP vhost（必须精确匹配已授权 vhost，区分大小写），`gateway` 在容器配置中作为网关/宿主侧地址字段传递，其具体消费逻辑在未归档容器 SDK 配置加载器中，使用时应按该容器固定 commit 的读取代码核对类型与默认值。常见失败：认证错误导致 AMQP `ACCESS_REFUSED`（连接阶段拒绝登录）；`virtual_host` 不存在或无权限导致 channel/connection 异常；`host` 写 `127.0.0.1` 在容器内会解析为**容器自身**而非宿主机——容器内访问宿主机 RabbitMQ 应使用 compose 服务名或 `host.docker.internal`（仅限靶场配置）。`password` 只通过 `CSKF_RABBITMQ_PASSWORD` 环境变量或本地 0600 文件注入，日志永不打印其值。

5. **`PayloadType` Python 属性名与 Go/DB 字段名不是同一层**。清单写作 `SupportedOS`、`Wrapper`、`SupportedC2`、`C2ParameterDeviations`，对应到 [Payloadtype.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/Payloadtype.go) 的 Go 结构体是 `SupportedOs`（第 15 行，`db:"supported_os"`，`MythicJSONArray`）、`Wrapper`（第 14 行）、`SupportedC2`（第 34 行，`db:"supported_c2"`）与 `C2ParameterDeviations`（第 33 行，`db:"c2_parameter_deviations"`，`MythicJSONText`）；而在 Mythic Python SDK 的 `PayloadType` 子类（`payload_type/payload.py`）里通常写作 **snake_case**：`name`、`supported_os`（值常为字符串列表或 `SupportedOS.Windows` 等常量）、`wrapper`、`c2_profiles`（同步为 `SupportedC2`；部分版本/文档称 `supported_c2`）与 `c2_parameter_deviations`。此外还有 `MythicEncrypts`（Python `mythic_encrypts`，Go 第 11 行）、`FileExtension`、`MessageFormat`、`AgentType`、`SemVer`、`SupportsMultipleC2InBuild`（第 31 行）等 DB 字段。本卡 AST 检查器同时识别 snake_case 与清单 PascalCase 别名，但输出统一规范名并注明差异。

6. **构建时的服务端硬校验比类属性更早生效**。`RegisterNewPayload`（[send_pt_payload_build.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/send_pt_payload_build.go) 第 17 行）先查 `payloadtype` 表的 `name`、`wrapper`、`supported_os` 等（第 21–24 行），随后做三项硬检查：非 `Wrapper` 且 `payloadDefinition.C2Profiles == nil` 直接报 `Missing C2 profile information`（第 40–44 行）；`Wrapper` 为真但 `WrappedPayloadUUID == ""` 报 `Missing wrapped_payload UUID`（第 45–49 行），并查被包裹 payload 是否存在（第 50–56 行）；`SelectedOS` 不在 `SupportedOs.StructStringValue()` 内报 `Selected OS not supported by payload type`（第 58–63 行）。因此 `Wrapper=true` 的 payload type 可以不直接列出 `SupportedC2`（C2 配置可继承自被包裹 payload），而普通 agent 必须声明支持的 C2。`C2ParameterDeviations` 用来声明「本 payload 对某 C2 profile 默认参数的偏离」，其键应当是 `SupportedC2` 中已有的 profile 名——把偏离写到未声明支持的 C2 名下会导致运行时查不到该参数实例；参数实例与 crypto 标记保存在 `c2profileparameters` / `c2profileparametersinstance` 表（[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 858–859 行 SQL 可见 `crypto_type=true` 关联查询）。

7. **builder 配置与构建步骤表是异步流水线**。`payload_type/payload.py` 的 builder 体现为类上的 `async def build(...)`（或同步 `build`）方法配合 `build_parameters` 定义（如输出文件名、编译选项等参数元数据）；payload 构建不是同步 HTTP 返回，而是 `SendPayloadBuildMessage`（[send_pt_payload_build.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/send_pt_payload_build.go) 第 263 行）先调 `registerPayloadBuildSteps`（第 232–260 行）从模板表 `payload_build_step` 复制 `payload_id IS NULL` 的步骤并按 `step_number` 排序插入该 payload 的步骤实例，再对每个 C2 做 `SendC2RPCOpsecCheck`（第 278 行）与 `SendC2RPCConfigCheck`（第 291 行），随后非 P2P profile 若 `c2profile.Running` 为假会尝试 `autoStartC2Profile`（第 303–319 行）。两处网络/RPC 错误的 `//checksPassed = false` 被注释掉（第 282、295 行），所以**检查 RPC 超时/网络错误本身不一定阻断构建，只有响应返回 `Success=false` 才置 `checksPassed=false`**（第 285、298、322–339 行中止并写 `BuildMessage`/`BuildStderr`）。通过检查后才向 `MYTHIC_EXCHANGE`（`"mythic_exchange"`）与 `GetPtBuildRoutingKey(PayloadType)` 发送消息（第 341–347 行），路由键后缀为 `PT_BUILD_ROUTING_KEY = "payload_build"`（[constants.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/constants.go) 第 95 行；注释给出的形态为 `<containerName>_payload_build`，如 `apfell_payload_build`，第 90 行）。结果由 `recv_pt_payload_build_response.go` 回收并写 `payload` 表的 `BuildPhase`/`BuildMessage`/`BuildStderr`/`BuildStdout`（[Payload.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/Payload.go) 第 22–26 行）。

8. **C2 profile 容器组成与对外形态不固定**。C2 profile 容器同样包含 `Dockerfile`、`docker-compose.yml`，业务代码放在 `c2_code/`（清单按该目录核对；实际公开 profile 仓库有时用 `c2_code/` 下分语言/模块子目录），参数声明放在 profile 的 `config.json`（容器同步给 Mythic 的参数 schema），运行期参数实例则是键值 JSON/字典。`c2_code/` 内有两类代码路径：对外 HTTP/自定义监听服务（接收 agent 请求、按 profile 参数取 URI/头/Body 中的数据并回包）与把消息交给 Mythic 后端的客户端。框架本身**不固定对外 HTTP 头或 URI**（[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 261 行与 [检测映射](../../开源C2框架架构/检测映射.md) 第 55、88 行）：同一个 Mythic 后端挂上不同 profile 容器，外部流量可以是完全不同的 URI、UA、头组合与编码；若使用翻译容器，还会经 `TranslationContainer` gRPC（[translationContainerGRPC.proto](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/grpc/services/translationContainerGRPC.proto) 第 6–11 行 `TranslateFromCustomToMythicFormat`、`TranslateFromMythicToCustomFormat`、`GenerateEncryptionKeys`）转换自定义格式。

9. **profile 九项参数的含义与核对边界**。清单给出的九键为 `callback_host`、`callback_port`、`callback_interval`、`callback_jitter`、`callback_encryption_type`、`get_uri`、`post_uri`、`user_agent`、`headers`。典型语义：`callback_host` 是 agent 回连基址（不少公开 HTTP profile 的默认值含 scheme，如 `https://...`，也有实现只放主机名，须看该参数 `description`/`default_value`）；`callback_port` 是回连端口；`callback_interval`（秒）与 `callback_jitter`（百分比）控制心跳间隔与抖动；`callback_encryption_type` 常见取值为 `aes256_hmac`、`none`（或空串）——`IterateAndAct` 对 `"aes256_hmac"` 走 `EncryptAES256HMAC` 等分支（[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 163 行），对 `""` fallthrough 到 `"none"` 原样返回（第 176–179 行），未知值报错（第 180–183 行）；`get_uri`/`post_uri` 分别为 GET 取任务与 POST 回结果的路径（公开 profile 有的写成 `index` 不带斜杠、由代码拼 `/`，本卡检查器两种都接受）；`user_agent` 与 `headers` 控制请求头（注意部分 profile 拆成 `get_headers`/`post_headers` 或把 payload 放在参数/cookie 里的附加键，所以必须拿所参照公开 profile 仓库的 `config.json` 核对实际参数名集合）。`callback_encryption_type` 参数定义通常带 crypto 标记；若 payload 未关联任何 `crypto_type=true` 的参数实例，`LookupEncryptionData` 会把 `CryptoType` 回退为 `"none"`（[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 858–884 行），所以「配了加密 profile」不等于运行时一定加密。

10. **`PushC2` gRPC 契约、消息字段与互斥规则**。[pushC2GRPC.proto](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/grpc/services/pushC2GRPC.proto) 声明 `syntax = "proto3"`、`package pushC2Services`（第 1、3 行）与 `option go_package = "github.com/its-a-feature/Mythic/grpc/services"`（第 2 行）。`service PushC2`（第 6–10 行）有两个双向流方法：`StartPushC2Streaming` 与 `StartPushC2StreamingOneToMany`（第 8–9 行），输入流 `PushC2MessageFromAgent`，输出流 `PushC2MessageFromMythic`。HTTP/2 线上 `:path` 用的是 **proto package** 而非 Go 包名，即 `POST /pushC2Services.PushC2/StartPushC2Streaming` 与 `/pushC2Services.PushC2/StartPushC2StreamingOneToMany`，`content-type: application/grpc`，TLS 时 ALPN 为 `h2`。

    `PushC2MessageFromAgent`（第 19–27 行）七字段：`C2ProfileName=1`（必填，注释第 14 行；profile 容器填自己的 profile 名，服务端在第 59 行把它写入回调创建消息）、`RemoteIP=2`（对端 IP，回调 `ExternalIP` 为空时服务端用它回填，[util_agent_message_actions_checkin.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message_actions_checkin.go) 第 71–72 行）、`Message=3`（`bytes`，profile 已解码后的字节，注释第 16 行）、`OuterUUID=4`（用于服务端定位 payload/callback/staging 的外部 UUID，[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 274 行起查找缓存 UUID）、`Base64Message=5`（agent 原始 base64 文本字节，与 `Message` **互斥**，注释第 17 行；服务端先按 StdEncoding 再按 URLEncoding 解码，[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 598–612 行，两者都失败则报 `Failed to base64 decode message` 并返回错误）、`TrackingID=6`（profile 自定义关联串，响应原样带回，[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 579 行）、`AgentDisconnected=7`（通知断连）。`PushC2MessageFromMythic`（第 31–36 行）四字段：`Success=1`、`Error=2`、`Message=3`（要回给 agent 的响应字节）、`TrackingID=4`。高并发流上**必须用 `TrackingID` 配对请求与响应**，并同时尊重 `Success/Error`，只看 `Message` 非空会把错误帧或乱序响应错配给请求。

11. **不走 `PushC2` 时的 RabbitMQ 消息路径同样存在**。`PushC2` 主要服务流式/推送型 profile（含 WebSocket 类或支持热投递的 profile）；普通轮询 HTTP profile 常通过 RabbitMQ 把 agent 消息发给 Mythic。库内 [constants.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/constants.go) 给出 AMQP 骨架：exchange 常量 `MYTHIC_EXCHANGE = "mythic_exchange"` 与 `MYTHIC_TOPIC_EXCHANGE = "mythic_topic_exchange"`（第 6–7 行），RPC 超时 `RPC_TIMEOUT = 10s`（第 12 行），容器状态检查间隔 `CHECK_CONTAINER_STATUS_DELAY = 10s`（第 9 行）。同步路由键 `pt_sync` / `c2_sync`（第 21、49 行）把 payload type / C2 profile 元数据注册入库；定向到指定容器的非 RPC 路由键前缀为 `<containerName>_`（第 87–90、120–121 行注释），如 `<payload>_payload_build`（第 95 行）、`<c2>_c2_rpc_opsec_check`、`<c2>_c2_rpc_config_check`、`<c2>_c2_rpc_start_server`、`<c2>_c2_rpc_stop_server`、`<c2>_c2_rpc_get_ioc`（第 124–140 行），容器回包走 `pt_build_response`（第 25 行）与 `c2_rpc_resync` 等；Mythic 侧 RPC 队列含 `mythic_rpc_callback_create`（第 192 行）、`mythic_rpc_handle_agent_message_json`（第 248 行）与 `mythic_rpc_c2_update_status`（第 244 行）。本卡脚本扫描 `c2_code/` 时同时识别 gRPC PushC2 标记与 RabbitMQ 消息标记，对纯 PushC2 卡场景默认要求 PushC2 字段齐全，对只走 RabbitMQ 的真实 profile 可用 `--allow-non-push` 只核对消息入口并如实报告未出现的 PushC2 字段。

12. **`C2profile` 七个状态核对字段与 `Running`/`ContainerRunning` 区别**。[C2profile.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/C2profile.go) 第 7–20 行中本卡核对七字段：`Name`（第 9 行，`db:"name"`）、`Running`（第 12 行）、`ContainerRunning`（第 13 行）、`Author`（第 14 行）、`IsP2p`（第 15 行）、`IsServerRouted`（第 16 行）、`SemVer`（第 18 行），另辅助参考 `Deleted`（第 17 行）。两个布尔值含义不同：`ContainerRunning` 表示 Docker 容器进程存活（由周期状态检查维护，参考 10 秒间隔常量），`Running` 表示 profile 的监听/服务逻辑已被启动（例如 `SendPayloadBuildMessage` 第 309–313 行只查 `SELECT running FROM c2profile WHERE id=$1`，为假时触发 `autoStartC2Profile`；启停路由为 `c2_rpc_start_server`/`c2_rpc_stop_server`，状态回写 `mythic_rpc_c2_update_status`）。因此会出现「容器活着但 `Running=false`」（服务未启动或被停）与「`ContainerRunning=false` 时新任务报 `Error: Container Down`」（`TASK_STATUS_CONTAINER_DOWN`，[constants.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/constants.go) 第 13 行）两种不同故障。`IsP2p` 还会改变构建步骤数（3 步变 2 步，跳过第 3 步 Start，`send_pt_payload_build.go` 第 272–275、303 行）并参与 P2P 路由（`util_agent_message.go:779` 写 `newCache.IsP2P`，`util_create_task.go:124` 用 `callbackGraph.GetBFSPath` 查找委托投递路径）；`IsServerRouted` 标记服务端路由型 profile，具体监听器落点须连同该 profile 仓库说明核对。推送任务下发时，`submittedTasksForAgents.addTask` 在 `PushC2Server.CheckClientConnected(task.CallbackID)` 满足时直接经 `sendMessageToDirectPushC2` 下发（[util_create_task.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_create_task.go) 第 103–109 行），否则查找 PushC2 一跳/委托路径并在 `GetChannelTimeout()` 内投递带 `TrackingID` 的 `PushC2MessageFromMythic`（第 124–156 行）。

13. **回调与参数落库、加密分派产生的审计点**。agent 首次 `checkin` 时，`handleAgentMessageCheckin`（[util_agent_message_actions_checkin.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message_actions_checkin.go) 第 33 行）把 `UUIDInfo.C2ProfileName` 写入回调创建消息（第 59 行），在 `RemoteIP` 非空时补齐 `ExternalIP`（第 71–73 行），调用 `MythicRPCCallbackCreate`（第 75 行），成功响应回传 `{"id": CallbackUUID, "status": "success"}`（第 81–83 行），并回填缓存中的 `CallbackID`/`DisplayID`/`CryptoType`（第 85–87 行）。[Callback.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/Callback.go) 可见回调表字段 `agent_callback_id`、`init_callback`、`last_checkin`、`external_ip`（第 12–19 行）、`crypto_type`、`dec_key`、`enc_key`（第 33–35 行）与 `sleep_info`（第 40 行）。注意回调参数键名（profile 的 `callback_*` 实例）主要进入 payload 构建参数表与 `callback` 关联参数实例，而不是全部平铺成 `callback` 表的列；防守方核对「参数是否生效」应同时查 profile 参数实例表（或 Mythic GraphQL/UI 参数页）与 `callback.sleep_info`、`callback.crypto_type`、`callback.last_checkin` 的实际观测值。开启 `DebugAgentMessage` 时服务端还会向操作频道发送原始 base64 消息与解析后 JSON（`util_agent_message.go:584-595, 559-568`）——靶场开启该调试开关会扩大明文凭据/密钥落日志面，实验后应关闭。

## 配置、占位符与日志

本卡用到的 D02 固定占位符只有 `<CONFIG_FILE>`、`<LOG_LEVEL>`、`<C2_PORT>` 三项；清单指定的 `<MYTHIC_HOST>`、`<RABBITMQ_PASSWORD>`、`<CALLBACK_HOST>` 尚未列入 D02 第 2 节固定表，按「只写本目标文件」约束作为卡片专有项在本表声明（命名、环境变量与宏推导规则沿用 D02，合并时可由维护者登记到 D02 表）。四层合并顺序统一为：命令行 > `CSKF_<字段大写>` 环境变量 > JSON 字段 > 程序编译默认值 `DEFAULT_CFG`。`<RABBITMQ_PASSWORD>` 为 secret：JSON 示例不写真实口令，运行时优先用 `CSKF_RABBITMQ_PASSWORD` 注入，禁止写入日志。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`（D02 2.4） | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 辅助脚本 JSON 配置入口；UTF-8 无 BOM、无重复键、≤1 MiB、顶层对象；显式指定不存在退 1（`E_ARG`） |
| `<LOG_LEVEL>` | enum，默认 `INFO`（D02 2.4） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR` 过滤阈值 |
| `<C2_PORT>` | uint16，D02 默认 `8443`（D02 2.2） | `c2_port` | `CSKF_C2_PORT` | `--c2-port` | profile 回连/监听端口 `callback_port` 与 compose 回环发布端口；1–65535，非特权环境建议 ≥1024 |
| `<MYTHIC_HOST>`（清单专有） | host，默认 `127.0.0.1` | `mythic_host` | `CSKF_MYTHIC_HOST` | `--mythic-host` | Mythic 后端主机标识（用于核对/说明内部 gRPC 目标）；仅允许回环/私网 IP、无点 Docker 服务名或 `.test` 域名 |
| `<RABBITMQ_PASSWORD>`（清单专有） | secret，默认空串（必须注入） | `rabbitmq_password`（可省略或 `""`） | `CSKF_RABBITMQ_PASSWORD` | `--rabbitmq-password`（不建议，进程列表可见） | 写入渲染出的 `rabbitmq_config.json` 并设 0600；日志只记 `password_set` 布尔值，不记原文或长度以外的信息（本卡连长度也不记） |
| `<CALLBACK_HOST>`（清单专有） | string（host 或 `http(s)://host`），默认 `http://127.0.0.1` | `callback_host` | `CSKF_CALLBACK_HOST` | `--callback-host` | 生成 `callback_host` 参数；禁 userinfo/query/fragment，主机部分遵守私网/回环/`.test` 约束；是否自带 scheme 以 profile `config.json` 为准 |

脚本其余普通 JSON 配置键（非 D02 占位符，环境变量均为 `CSKF_` + 键名大写）：`callback_interval`（默认 `60` 秒）、`callback_jitter`（默认 `20`%）、`callback_encryption_type`（默认 `aes256_hmac`，允许 `aes256_hmac`/`none`/`""`）、`get_uri`（默认 `/lab/get`）、`post_uri`（默认 `/lab/post`）、`user_agent`（默认 `CSKF-Lab-Profile/1.0`）、`headers`（JSON 对象，默认 `{"Accept": "application/json"}`）、`rabbitmq_host`（默认 `"rabbitmq"`，Docker 服务名）、`rabbitmq_port`（默认 `5672`）、`rabbitmq_vhost`（默认 `"/mythic"`）、`rabbitmq_username`（默认 `"mythic_lab"`）、`rabbitmq_gateway`（默认 `"127.0.0.1"`）、`payload_name`（默认 `"cskf_lab_agent"`）、`c2_profile_name`（默认 `"http"`）、`is_p2p`（默认 `false`）、`is_server_routed`（默认 `false`）。卡片专有命令行开关 `--allow-non-push`、`--allow-profile-key-diff` 只放宽对应静态检查项并在报告中留下计数，不放宽网络隔离约束。

隔离靶场 `cskf.json` 示例（合法 JSON、无注释、不含口令原文）：

```json
{
  "log_level": "INFO",
  "mythic_host": "127.0.0.1",
  "c2_port": 8443,
  "callback_host": "http://127.0.0.1",
  "callback_interval": 60,
  "callback_jitter": 20,
  "callback_encryption_type": "aes256_hmac",
  "get_uri": "/lab/get",
  "post_uri": "/lab/post",
  "user_agent": "CSKF-Lab-Profile/1.0",
  "headers": {"Accept": "application/json"},
  "rabbitmq_host": "rabbitmq",
  "rabbitmq_port": 5672,
  "rabbitmq_vhost": "/mythic",
  "rabbitmq_username": "mythic_lab",
  "rabbitmq_gateway": "127.0.0.1",
  "payload_name": "cskf_lab_agent",
  "c2_profile_name": "http",
  "is_p2p": false,
  "is_server_routed": false
}
```
条件：仅在隔离靶场临时目录使用；`rabbitmq_password` 故意省略，由当前 shell 的 `CSKF_RABBITMQ_PASSWORD` 临时注入；显式 `--config`/`CSKF_CONFIG` 指定但文件不存在退 1（`E_ARG`），默认 `./cskf.json` 不存在跳过文件层，BOM/非 UTF-8/重复键/语法错误/顶层非对象退 3（`E_JSON`）。
检测/噪声：只读本地配置文件，不产生网络连接或容器动作；`config.loaded` 只记日志级别与布尔标记，不输出口令、`headers` 值或文件绝对路径。

渲染或核对时看到的 `rabbitmq_config.json` 模板形态如下（`password` 在落盘的运行时文件中为注入后的测试口令；这里展示空口令模板，严格运行时核对会对空口令写 `WARN` 提示注入，但不把口令值写日志）：

```json
{
  "username": "mythic_lab",
  "password": "",
  "virtual_host": "/mythic",
  "host": "rabbitmq",
  "port": 5672,
  "gateway": "127.0.0.1"
}
```
条件：文件权限应为 POSIX `0600` 或等价仅当前用户可读，且通过只读卷挂载而非 `COPY` 烘焙进镜像；`virtual_host` 必须与 RabbitMQ 中已创建的 vhost 精确一致（默认 `/` 也是合法 AMQP vhost 名，示例的 `/mythic` 须先在靶场 RabbitMQ 创建并授权，否则 AMQP 握手后被拒）。
检测/噪声：容器读取该文件本身无网络流量；随后 AMQP 连接会在 RabbitMQ 日志留下连接建立或 `ACCESS_REFUSED`/`authentication failure` 记录，RabbitMQ 管理插件/连接枚举可见连接来源容器 IP、用户名与 vhost（不含口令）。

profile 参数实例 JSON（`parameters.instance.json`）对应清单九键，其值在构建消息 `C2Profiles[].Parameters` 与 RPC `Parameters` 中传递（如 `send_pt_payload_build.go:280, 293`）：

```json
{
  "callback_host": "http://127.0.0.1",
  "callback_port": 8443,
  "callback_interval": 60,
  "callback_jitter": 20,
  "callback_encryption_type": "aes256_hmac",
  "get_uri": "/lab/get",
  "post_uri": "/lab/post",
  "user_agent": "CSKF-Lab-Profile/1.0",
  "headers": {"Accept": "application/json"}
}
```
条件：这是实例取值形态；若核对的是 profile 仓库根目录的 `config.json`（参数 schema），顶层应含 `parameters` 列表，每项含 `name` 与默认值/类型等元数据，两者不要混为同一文件。公开 profile 若把 `headers` 拆成 `get_headers`/`post_headers`，需以该仓库 `config.json` 为准并加 `--allow-profile-key-diff`。
检测/噪声：参数 JSON 是服务端/构建期配置，不会直接原样出现在被控机网络流量里；网络侧只能看到它决定的目的地址/端口、URI、UA 与请求头，参数值在数据库参数实例表和 Mythic 构建日志中有迹可循（注意日志与 `BuildMessage` 可能记录 C2 参数回显）。

辅助脚本向 `stderr` 输出 D02 第 4 节 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `mythiccfg`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`。事件名：`config.loaded`、`selftest.begin`、`selftest.ok`、`dockerfile.checked`、`compose.checked`、`rabbitmq.checked`、`payload_type.checked`、`c2_profile.checked`、`push_proto.checked`、`render.ok`、`fatal`。一条虚构成功流程示例（时间戳与计数为示意，非实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"mythiccfg","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO port=8443"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"mythiccfg","event":"compose.checked","session_id":"","task_id":"","rc":0,"msg":"compose checked: services=1 external_networks=0 loopback_ports=0"}
{"ts":"2026-12-22T08:00:00.138Z","level":"INFO","component":"mythiccfg","event":"rabbitmq.checked","session_id":"","task_id":"","rc":0,"msg":"rabbitmq config checked: port=5672 password_set=1 extra_keys=0"}
{"ts":"2026-12-22T08:00:00.151Z","level":"INFO","component":"mythiccfg","event":"push_proto.checked","session_id":"","task_id":"","rc":0,"msg":"pushC2 proto checked: methods=2 from_agent_fields=7"}
```
条件：仅在授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，实验后删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 逐行校验。
检测/噪声：这些 JSONL 是核对脚本自产日志，**不是 Mythic 服务端日志、容器日志或 EDR 遥测**；真实防守观测应来自 Docker 事件/容器日志、RabbitMQ 管理审计、Mythic 后端日志、PostgreSQL 表查询与网络侧 Zeek/Suricata 记录（见「对应检测观测」）。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部通过；`--check-*`/`--params-json` 校验通过或 `--render-dir` 渲染成功 |
| 1 | `E_ARG` | 未知参数或缺值；`log_level` 非枚举；合并配置的端口/interval/jitter 越界；`callback_host`/`mythic_host` 非回环、私网或 `.test`；`--render-dir` 目标非空且未给 `--force`、目标为根目录或当前工作目录，或 `rabbitmq_password` 为空；未给任何动作参数 |
| 2 | `E_INTERNAL` | 读取目录/文件的非权限系统级 `OSError`、渲染写盘的非权限 `OSError` 或未预期异常（本脚本不主动建网，不产生 `E_NET`/`E_TIMEOUT`） |
| 3 | `E_JSON` / `E_VERIFY` | 文件含 BOM、非 UTF-8、超 1 MiB、JSON 语法错误、重复键或顶层非对象（`E_JSON`）；合并配置字段类型不符（`E_VERIFY`）；以及被检文件内容违反本卡契约：缺六键/类型错/端口越界、九参数缺失或类型错、`crypto` 取值非法、Dockerfile 缺 `FROM`/非 `latest` 锁定/缺 `ENTRYPOINT`/远程 `ADD`、Compose 服务缺失/`privileged`/`network_mode: host`/非回环端口发布/`docker.sock` 挂载/越界卷、YAML 子集不支持锚点或块标量、`payload.py` 语法错或属性/builder/偏离表不匹配、`config.json` 未覆盖九参数（未加放宽开关）、`c2_code` 语法错或缺必需监听/PushC2 字段、proto 服务/流签名/字段 tag 不符（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置/被检文件被拒，或向 `--render-dir` 写文件被拒（`PermissionError`） |

构建：`python -m py_compile mythic_container_check.py`（Python 3.11+，仅标准库；生成的 `__pycache__/` 属临时编译产物，用完删除，不提交入库）。

校验：`python mythic_container_check.py --selftest`（离线内存与临时目录自检，退出 0 输出 `selftest passed ...`；渲染落盘后可再执行 `python mythic_container_check.py --check-payload ./out/payload --check-profile ./out/profile --check-proto` 与 `jq -e . ./out/profile/parameters.instance.json`，全程不启动 Docker、不访问网络；若环境装有 Docker Compose v2.20+，还可在渲染目录内用 `docker compose config -q` 仅做 Compose 语法解析而不启动容器）。

## 代码单元

单文件脚本保存为 `mythic_container_check.py`（UTF-8 无 BOM、LF 换行），按职责分为 14 段。下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行「第 n/14 段」标注注释）即为完整可编译、可自检的单文件 Python 程序。脚本只做静态词法/AST/JSON/YAML 子集解析与模板渲染：解析 `payload.py` 用 `ast.parse` + 受限常量求值，**绝不 `import`、`exec` 或 `eval` 被检文件**，也不触发 `mythic_container` SDK 副作用。

### 1. 文件头、常量、默认配置与受控错误类型

本段给出 `mythic_container_check.py` 的导入、D02 退出码常量、清单要求的六键 RabbitMQ 字段、九键 profile 参数、`PushC2` 两套消息字段编号表、`C2profile` 七状态字段以及 `DEFAULT_CFG` 靶场默认值。`CardError` 统一携带 D02 退出码（0–4）与短码（`E_*`），由第 14 段 `main` 统一转成一条 `fatal` JSONL 日志；所有默认值只指向回环或 Docker 内部别名。

```python
# mythic_container_check.py 第 1/14 段：文件头、常量、默认配置与受控错误类型
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mythic payload type / C2 profile 容器配置静态核对与隔离模板渲染（R-C2X-93）。

输入：cskf.json（D02 四层配置）及被检容器目录下的 Dockerfile、docker-compose.yml、
      rabbitmq_config.json、payload_type/payload.py、config.json、c2_code/、pushC2GRPC.proto。
输出：stdout 上的纯计数/布尔摘要 JSON；stderr 上 D02 第 4 节 JSON Lines 日志。
安全边界：只读解析或写入显式指定的临时目录；不 import/exec 被检 Python，不执行 docker，
          不连接 RabbitMQ/Mythic/公网；口令与请求头值永不写入日志。
"""
import argparse
import ast
import copy
import ipaddress
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# D02 第 5.1 节：0 成功、1 参数错误、2 内部/网络错误、3 校验/JSON 失败、4 权限不足。
EXIT_OK, EXIT_ARG, EXIT_INTERNAL, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
COMPONENT = "mythiccfg"             # D02 第 4.1 节组件短名，同卡固定。
MAX_FILE_BYTES = 1048576            # 单文件 1 MiB 上限，防止误读大二进制或镜像层。
LOG_LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")
LOG_RANK = {name: idx for idx, name in enumerate(LOG_LEVELS)}
g_log_level = LOG_RANK["INFO"]      # 由 validate_config 在合并配置后覆盖。

RMQ_KEYS = ("username", "password", "virtual_host", "host", "port", "gateway")
PROFILE_PARAM_KEYS = (
    "callback_host", "callback_port", "callback_interval", "callback_jitter",
    "callback_encryption_type", "get_uri", "post_uri", "user_agent", "headers",
)
ALLOWED_CRYPTO = ("aes256_hmac", "none", "")  # "" 与 "none" 等价（util_agent_message.go:176-179）。
# PayloadType Python 属性别名：兼容 snake_case SDK 写法与清单/Go 风格 PascalCase。
PAYLOAD_ATTR_ALIASES = {
    "supported_os": ("supported_os", "SupportedOS"),
    "wrapper": ("wrapper", "Wrapper"),
    "supported_c2": ("c2_profiles", "supported_c2", "SupportedC2"),
    "c2_parameter_deviations": ("c2_parameter_deviations", "C2ParameterDeviations"),
}
# pushC2GRPC.proto 固定字段号：序号错一位都会导致 proto3 线上 wire 解码错位。
PUSH_FROM_AGENT = {
    "C2ProfileName": 1, "RemoteIP": 2, "Message": 3, "OuterUUID": 4,
    "Base64Message": 5, "TrackingID": 6, "AgentDisconnected": 7,
}
PUSH_FROM_MYTHIC = {"Success": 1, "Error": 2, "Message": 3, "TrackingID": 4}
C2_STATUS_FIELDS = ("Name", "Running", "ContainerRunning", "Author", "IsP2p", "IsServerRouted", "SemVer")

HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
URI_RE = re.compile(r"^/?[A-Za-z0-9._~/-]{1,256}$")

# 隔离靶场默认配置：仅回环/内部别名与测试字符串；口令默认留空，须由环境变量注入。
DEFAULT_CFG = {
    "log_level": "INFO", "mythic_host": "127.0.0.1", "c2_port": 8443, "rabbitmq_password": "",
    "callback_host": "http://127.0.0.1", "callback_interval": 60, "callback_jitter": 20,
    "callback_encryption_type": "aes256_hmac", "get_uri": "/lab/get", "post_uri": "/lab/post",
    "user_agent": "CSKF-Lab-Profile/1.0", "headers": {"Accept": "application/json"},
    "rabbitmq_host": "rabbitmq", "rabbitmq_port": 5672, "rabbitmq_vhost": "/mythic",
    "rabbitmq_username": "mythic_lab", "rabbitmq_gateway": "127.0.0.1",
    "payload_name": "cskf_lab_agent", "c2_profile_name": "http",
    "is_p2p": False, "is_server_routed": False,
}


class CardError(Exception):
    """受控异常：code 为 D02 退出码 0–4，short 为 D02 短码，detail 只写非敏感原因。"""

    def __init__(self, code, short, detail):
        super().__init__(detail)
        self.code, self.short, self.detail = code, short, detail


class HelpRequested(Exception):
    """内部控制流：--help 交由 main 打印 USAGE 后按 E_OK(0) 退出。"""
```
条件：见卡头前提；Python 3.11+ 标准库即可运行，不依赖 PyYAML、`mythic_container`、grpcio 或 Docker SDK。
检测/噪声：仅模块导入与内存常量初始化，不读写文件、不建网络连接；无任何外部可观测噪声。

### 2. D02 日志与命令行参数解析

本段实现 `utc_now`（UTC 毫秒时间戳）、`emit_log`（向 `stderr` 写单行 JSON，按级别过滤且不输出任何敏感值）以及基于 `argparse` 的参数解析。`ArgParser.error` 覆盖默认退出码 2，统一改为 D02 的 `E_ARG(1)`；`parse_args` 只解析参数，不读写文件。

```python
# mythic_container_check.py 第 2/14 段：D02 日志与命令行参数解析
def utc_now():
    """返回 D02 第 4.1 节要求的 RFC 3339 UTC 毫秒时间戳（形如 2026-12-22T08:00:00.123Z）。"""
    now = datetime.now(timezone.utc)
    # strftime 只到秒，毫秒部分由 microsecond // 1000 补齐并强制带 Z。
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def emit_log(level, event, rc, msg, err=""):
    """输出一条 D02 JSON Lines 到 stderr；低于阈值不写，控制字符压成空格并截断到 256 字符。"""
    if LOG_RANK.get(level, 99) < g_log_level:
        return
    # 固定八字段严格按 D02 4.1；session_id/task_id 在配置核对脚本中无会话上下文故恒空串。
    record = {
        "ts": utc_now(), "level": level, "component": COMPONENT, "event": event,
        "session_id": "", "task_id": "", "rc": rc,
        "msg": str(msg).replace("\n", " ").replace("\r", " ")[:256],
    }
    # 仅在有错误说明时附加 err；调用方保证 err 不含口令、头值或载荷原文。
    if err:
        record["err"] = str(err).replace("\n", " ")[:256]
    print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)


class ArgParser(argparse.ArgumentParser):
    """把 argparse 的语法错误从默认 SystemExit(2) 转为 D02 E_ARG(1)。"""

    def error(self, message):
        raise CardError(EXIT_ARG, "E_ARG", "bad command line: " + str(message)[:120])


def parse_args(argv):
    """解析命令行参数并返回字典；--help 抛 HelpRequested，未知名参数由 ArgParser 抛 E_ARG。"""
    parser = ArgParser(add_help=False, prog="mythic_container_check.py")
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--render-dir", metavar="DIR")
    parser.add_argument("--force", action="store_true", help="允许覆盖渲染清单内同名文件（不删其他文件）")
    parser.add_argument("--check-payload", metavar="DIR")
    parser.add_argument("--check-profile", metavar="DIR")
    parser.add_argument("--check-proto", metavar="FILE", nargs="?", const="")
    parser.add_argument("--params-json", metavar="FILE")
    parser.add_argument("--manifest-json", metavar="FILE")
    parser.add_argument("--allow-non-push", action="store_true")
    parser.add_argument("--allow-profile-key-diff", action="store_true")
    parser.add_argument("--config", metavar="FILE")
    # 对应 DEFAULT_CFG 中开放给命令行覆盖的键：目标键名保持与 JSON 字段一致。
    for opt, dest in (("--log-level", "log_level"), ("--mythic-host", "mythic_host"),
                      ("--c2-port", "c2_port"), ("--callback-host", "callback_host"),
                      ("--rabbitmq-password", "rabbitmq_password")):
        parser.add_argument(opt, dest=dest)
    ns = parser.parse_args(argv)
    if ns.help:
        raise HelpRequested()
    return vars(ns)
```
条件：见卡头前提；`--check-proto` 不带文件路径时使用脚本内嵌的库内 `pushC2GRPC.proto` 契约文本，`--check-proto FILE` 则读取指定文件。
检测/噪声：只处理 `sys.argv` 字符串；`--rabbitmq-password` 虽支持但易暴露在进程列表中，正常核对请用 `CSKF_RABBITMQ_PASSWORD` 环境变量，日志不会回显它。

### 3. 安全读文件、严格 JSON 与四层配置合并

本段实现 `read_text`（大小/BOM/UTF-8/权限分类）、`strict_json`（拒绝重复键与非对象顶层）、回环/私网主机与 `callback_host` 格式校验，以及按 D02 顺序合并「命令行 > 环境变量 > JSON > `DEFAULT_CFG`」的 `load_config` 与 `validate_config`。区分错误码：合并配置的越界/格式非法归 `E_ARG(1)`，字段类型解析错误归 `E_VERIFY(3)`；第 4 段被检文件内部语义错误统一归 `E_VERIFY(3)`。

```python
# mythic_container_check.py 第 3/14 段：安全读文件、严格 JSON 与四层配置合并
def read_text(path_str):
    """以只读方式读取 ≤1 MiB、UTF-8 无 BOM 文本；不存在归 E_ARG(1)，权限拒绝归 E_PERM(4)，编码错归 E_JSON(3)。"""
    path = Path(path_str)
    if not path.is_file():
        raise CardError(EXIT_ARG, "E_ARG", "required input file not found")
    try:
        raw = path.read_bytes()
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "input file read denied")
    except OSError:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", "input file read failed")
    if len(raw) > MAX_FILE_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "input file exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "UTF-8 BOM not allowed")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CardError(EXIT_VERIFY, "E_JSON", "input is not valid UTF-8")


def strict_json(text):
    """解析 JSON 并拒绝重复键与非 dict 顶层；失败抛 E_JSON(3)，不返回部分结果。"""
    def no_dup(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate key")
            obj[key] = value
        return obj
    try:
        data = json.loads(text, object_pairs_hook=no_dup)
    except (ValueError, RecursionError):
        raise CardError(EXIT_VERIFY, "E_JSON", "invalid JSON syntax or duplicate key")
    if not isinstance(data, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON top level must be object")
    return data


def is_int(value):
    """严格判定整数：Python bool 是 int 子类，必须显式排除以免 true 被当成 1。"""
    return isinstance(value, int) and not isinstance(value, bool)


def validate_host_value(value, code):
    """核对主机字符串为回环/私网 IP、无点 Docker 服务名或 .test 域名；不符抛 code（E_ARG 或 E_VERIFY）。"""
    if not isinstance(value, str) or not HOST_RE.match(value) or ".." in value:
        raise CardError(code, "E_ARG" if code == EXIT_ARG else "E_VERIFY", "host format invalid")
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        # 非 IP 字面量时禁止真实域名：只允许 Docker 网络内部服务名（无点）或 RFC 2606 .test。
        if "." in value and not value.endswith(".test"):
            raise CardError(code, "E_ARG" if code == EXIT_ARG else "E_VERIFY", "non-lab domain refused")
    else:
        if not (ip.is_loopback or ip.is_private):
            raise CardError(code, "E_ARG" if code == EXIT_ARG else "E_VERIFY", "public IP refused")
    return value


def validate_callback_host(value, code):
    """校验 callback_host 为可选 http(s):// 加安全主机（可带端口与末尾 /），返回原值；禁止 userinfo/query。"""
    if not isinstance(value, str) or not value or len(value) > 512:
        raise CardError(code, "E_VERIFY", "callback_host must be non-empty string")
    rest = value
    if rest.startswith("http://"):
        rest = rest[7:]
    elif rest.startswith("https://"):
        rest = rest[8:]
    # 禁嵌入 user:pass@ 凭据、查询串与片段；只允许末尾一个 / 或空路径。
    rest = rest[:-1] if rest.endswith("/") else rest
    if not rest or any(ch in rest for ch in ("@", "?", "#", "/")):
        raise CardError(code, "E_VERIFY", "callback_host has userinfo/query/path")
    host, sep, port = rest.partition(":")
    validate_host_value(host, code)
    if sep:
        if not port.isdigit() or not 1 <= int(port) <= 65535:
            raise CardError(code, "E_VERIFY", "callback_host port out of range")
    return value


def load_config(cli):
    """合并四层配置并返回校验后的字典；文件层只取 DEFAULT_CFG 已知键，未知 JSON 键忽略。"""
    cfg = copy.deepcopy(DEFAULT_CFG)
    cfg_path_str = cli.get("config") or os.environ.get("CSKF_CONFIG") or ""
    explicit = bool(cli.get("config") or os.environ.get("CSKF_CONFIG"))
    path = Path(cfg_path_str or "./cskf.json")
    if path.is_file():
        data = strict_json(read_text(str(path)))
        for key in cfg:
            if key in data:
                cfg[key] = data[key]
    elif explicit:
        raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found")
    # 环境变量层：空串视为未设置（与 D02 3.2 一致），口令空串同样保留默认空值。
    for key in cfg:
        val = os.environ.get("CSKF_" + key.upper())
        if val is not None and val != "":
            cfg[key] = val
    # 命令行层：仅覆盖 DEFAULT_CFG 内同名字段，未传（None）不覆盖。
    for key, val in cli.items():
        if key in cfg and val is not None:
            cfg[key] = val
    # 文本层数字/布尔/headers 类型归一化：解析失败归 E_VERIFY(3) 而非静默回退默认。
    int_keys = ("c2_port", "callback_interval", "callback_jitter", "rabbitmq_port")
    for key in int_keys:
        if isinstance(cfg[key], str):
            try:
                cfg[key] = int(cfg[key], 10)
            except ValueError:
                raise CardError(EXIT_VERIFY, "E_VERIFY", key + " must be decimal int")
    for key in ("is_p2p", "is_server_routed"):
        if isinstance(cfg[key], str):
            if cfg[key].lower() not in ("true", "false"):
                raise CardError(EXIT_VERIFY, "E_VERIFY", key + " must be true/false")
            cfg[key] = cfg[key].lower() == "true"
    if isinstance(cfg["headers"], str):
        cfg["headers"] = strict_json(cfg["headers"])
    validate_config(cfg)
    return cfg


def validate_config(cfg):
    """校验合并后的运行配置并更新全局日志阈值；类型错抛 E_VERIFY(3)，越界/非法取值抛 E_ARG(1)。"""
    global g_log_level
    if not isinstance(cfg["log_level"], str) or cfg["log_level"] not in LOG_RANK:
        raise CardError(EXIT_ARG, "E_ARG", "invalid log_level")
    g_log_level = LOG_RANK[cfg["log_level"]]
    for key in ("c2_port", "callback_interval", "callback_jitter", "rabbitmq_port"):
        if not is_int(cfg[key]):
            raise CardError(EXIT_VERIFY, "E_VERIFY", key + " must be int")
    if not 1 <= cfg["c2_port"] <= 65535 or not 1 <= cfg["rabbitmq_port"] <= 65535:
        raise CardError(EXIT_ARG, "E_ARG", "port out of 1..65535")
    if not 1 <= cfg["callback_interval"] <= 86400 or not 0 <= cfg["callback_jitter"] <= 90:
        raise CardError(EXIT_ARG, "E_ARG", "callback_interval or jitter out of range")
    if cfg["callback_encryption_type"] not in ALLOWED_CRYPTO:
        raise CardError(EXIT_ARG, "E_ARG", "callback_encryption_type not allowed")
    validate_host_value(cfg["mythic_host"], EXIT_ARG)
    try:
        validate_callback_host(cfg["callback_host"], EXIT_ARG)
    except CardError as exc:
        raise CardError(EXIT_ARG, "E_ARG", exc.detail)
    for key in ("get_uri", "post_uri"):
        if not isinstance(cfg[key], str) or not URI_RE.match(cfg[key]) or ".." in cfg[key].split("/"):
            raise CardError(EXIT_ARG, "E_ARG", key + " invalid URI path")
    ua = cfg["user_agent"]
    if not isinstance(ua, str) or not ua or len(ua) > 256 or "\r" in ua or "\n" in ua:
        raise CardError(EXIT_ARG, "E_ARG", "invalid user_agent")
    if not isinstance(cfg["headers"], dict) or any(
        not isinstance(k, str) or not isinstance(v, str) or "\n" in k or "\n" in v or "\r" in k or "\r" in v
        for k, v in cfg["headers"].items()
    ):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "headers must be string-to-string object")
    for key in ("rabbitmq_vhost", "rabbitmq_username", "rabbitmq_gateway"):
        if not isinstance(cfg[key], str) or not cfg[key] or len(cfg[key]) > 128:
            raise CardError(EXIT_ARG, "E_ARG", key + " invalid")
    for key in ("rabbitmq_username", "rabbitmq_gateway"):
        if "\x00" in cfg[key]:
            raise CardError(EXIT_ARG, "E_ARG", key + " contains NUL")
    validate_host_value(cfg["rabbitmq_host"], EXIT_ARG)
    for key in ("payload_name", "c2_profile_name"):
        if not isinstance(cfg[key], str) or not NAME_RE.match(cfg[key]):
            raise CardError(EXIT_ARG, "E_ARG", key + " invalid name")
    if not isinstance(cfg["is_p2p"], bool) or not isinstance(cfg["is_server_routed"], bool):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "is_p2p/is_server_routed must be bool")
```
条件：见卡头前提；`rabbitmq_vhost` 只校验为非空无控制字符字符串（AMQP vhost 可以是 `/` 或命名 vhost），是否存在由 RabbitMQ 运行时判定。
检测/噪声：配置层只读 `./cskf.json` 或指定文件并访问本进程环境变量；`config.loaded` 不打印 `headers` 值与口令。

### 4. RabbitMQ 六键与 profile 参数/manifest JSON 校验

本段校验三类 JSON 对象：`rabbitmq_config.json`（六键齐全、类型正确，空口令记 `WARN` 而不打印值）、profile 参数实例对象（清单九键齐全、端口/间隔/抖动/加密枚举/URI/头类型合法）与 profile `config.json` 参数清单（`parameters` 数组每项含 `name`，严格模式下九键全部有定义）。返回给日志与 stdout 的摘要只含计数和布尔标记。

```python
# mythic_container_check.py 第 4/14 段：RabbitMQ 六键与 profile 参数/manifest JSON 校验
def validate_rabbitmq_config(obj):
    """核对 rabbitmq_config.json 六键；口令值绝不进返回值/日志，空口令发 WARN 提示运行时注入。"""
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "rabbitmq_config must be object")
    missing = [k for k in RMQ_KEYS if k not in obj]
    if missing:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "rabbitmq_config missing keys: " + ",".join(missing))
    for key in ("username", "password", "virtual_host", "host", "gateway"):
        if not isinstance(obj[key], str) or "\x00" in obj[key]:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "rabbitmq_config string type invalid: " + key)
    if not is_int(obj["port"]) or not 1 <= obj["port"] <= 65535:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "rabbitmq_config port invalid")
    if not obj["username"] or not obj["virtual_host"] or not obj["host"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "rabbitmq username/vhost/host empty")
    extra = len([k for k in obj if k not in RMQ_KEYS])
    if not obj["password"]:
        # rc=0 表示结构校验通过但运行前提未齐；msg 只写 password_set=0，不泄露口令。
        emit_log("WARN", "rabbitmq.checked", 0, "rabbitmq config password empty; inject before runtime")
    return {"port": obj["port"], "password_set": bool(obj["password"]),
            "gateway_set": bool(obj["gateway"]), "extra_keys": extra}


def validate_profile_params(obj):
    """核对 profile 九参数实例对象；键或取值非法抛 E_VERIFY(3)，成功返回无敏感值的摘要字典。"""
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile params must be object")
    missing = [k for k in PROFILE_PARAM_KEYS if k not in obj]
    if missing:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile params missing: " + ",".join(missing))
    try:
        validate_callback_host(obj["callback_host"], EXIT_VERIFY)
    except CardError:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile callback_host invalid or non-lab")
    for key, lo, hi in (("callback_port", 1, 65535), ("callback_interval", 1, 86400), ("callback_jitter", 0, 90)):
        if not is_int(obj[key]) or not lo <= obj[key] <= hi:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "profile numeric param invalid: " + key)
    if obj["callback_encryption_type"] not in ALLOWED_CRYPTO:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "callback_encryption_type must be aes256_hmac/none")
    for key in ("get_uri", "post_uri"):
        v = obj[key]
        if not isinstance(v, str) or not URI_RE.match(v) or ".." in v.split("/"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "profile URI param invalid: " + key)
    ua = obj["user_agent"]
    if not isinstance(ua, str) or not ua or len(ua) > 256 or "\n" in ua or "\r" in ua:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile user_agent invalid")
    headers = obj["headers"]
    if not isinstance(headers, dict) or any(
        not isinstance(k, str) or not k or not isinstance(v, str) or "\n" in v or "\r" in v
        for k, v in headers.items()
    ):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile headers must be str->str map")
    # 返回摘要刻意只给 headers 数量，不给键名或值：自定义头值可能携带凭据或令牌。
    return {"callback_port": obj["callback_port"], "interval": obj["callback_interval"],
            "jitter": obj["callback_jitter"], "crypto": obj["callback_encryption_type"] or "none",
            "header_count": len(headers)}


def validate_profile_manifest(obj, require_nine=True):
    """核对 C2 profile config.json 的 parameters 列表；require_nine=False 时允许公开仓库自定义键名差异。"""
    if not isinstance(obj, dict) or not isinstance(obj.get("parameters"), list) or not obj["parameters"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "profile manifest requires non-empty parameters list")
    names = []
    for item in obj["parameters"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "manifest parameter item missing name")
        names.append(item["name"])
    if len(names) != len(set(names)):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "manifest parameter names duplicated")
    missing = [k for k in PROFILE_PARAM_KEYS if k not in names]
    if require_nine and missing:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        "manifest lacks standard keys (use --allow-profile-key-diff after repo check): " + ",".join(missing))
    # 若 profile 顶层声明了 is_p2p / is_server_routed，必须为布尔类型以便同步 C2profile 字段。
    for flag in ("is_p2p", "is_server_routed"):
        if flag in obj and not isinstance(obj[flag], bool):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "manifest flag must be bool: " + flag)
    return {"manifest_name": str(obj.get("name", "")), "parameter_count": len(names), "missing_standard": len(missing)}
```
条件：仅在本地读取 JSON 文件后调用；`--allow-profile-key-diff` 只用于已对照目标公开 profile 仓库 `config.json` 确认参数名不同的场景，使用时会以 `missing_standard` 计数留在摘要中。
检测/噪声：纯内存 JSON 校验；口令值、头值均不出现在摘要中，空口令只触发一条不含口令的 WARN `rabbitmq.checked`。

### 5. Dockerfile 逻辑行解析与基础镜像/入口核对

本段把 Dockerfile 的续行（`\`）合并为逻辑指令、跳过注释与空行，并核对首条非 `ARG` 指令为 `FROM`、基础镜像非 `latest`（含未写 tag 的隐式 `latest`）、存在非空 `ENTRYPOINT`、禁止远程 URL `ADD`。`USER` 为 root 或缺省只记入摘要（`root_user=True`）并在正文中说明，不一刀切判死，以兼容部分教学镜像但提示最小权限差异。

```python
# mythic_container_check.py 第 5/14 段：Dockerfile 逻辑行解析与基础镜像/入口核对
def parse_dockerfile(text):
    """把 Dockerfile 文本解析为 [(INSTRUCTION, value)] 列表；合并反斜杠续行并跳过注释与空行。"""
    logical, buf = [], ""
    for raw in text.splitlines():
        line = raw.strip()
        # 空行与 # 开头的注释/解析器指令（如 # syntax=...）不参与指令拼接。
        if not line or line.startswith("#"):
            continue
        # 续行去掉末尾 \ 后并入缓冲，用空格连接保持参数分隔。
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        logical.append(buf + line)
        buf = ""
    if buf.strip():
        logical.append(buf.strip())
    out = []
    for item in logical:
        parts = item.split(None, 1)
        out.append((parts[0].upper(), parts[1].strip() if len(parts) > 1 else ""))
    return out


def check_dockerfile(text):
    """核对 Dockerfile 的 FROM/ENTRYPOINT/离线约束；失败抛 E_VERIFY(3)，成功返回非敏感摘要。"""
    instrs = parse_dockerfile(text)
    if not instrs:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "empty Dockerfile")
    non_arg = [(op, val) for op, val in instrs if op != "ARG"]
    if not non_arg or non_arg[0][0] != "FROM":
        raise CardError(EXIT_VERIFY, "E_VERIFY", "first non-ARG instruction must be FROM")
    froms = [val for op, val in instrs if op == "FROM"]
    first_tokens = froms[0].split()
    # 去掉 --platform=... 等 FROM 标志后取镜像引用；忽略末尾 AS <stage> 别名。
    while first_tokens and first_tokens[0].startswith("--"):
        first_tokens.pop(0)
    if not first_tokens:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "FROM image missing")
    image = first_tokens[0]
    last_seg = image.rsplit("/", 1)[-1]
    tag = last_seg.split(":", 1)[1] if ":" in last_seg else ""
    if not tag or tag == "latest":
        raise CardError(EXIT_VERIFY, "E_VERIFY", "base image must pin non-latest tag")
    entry_form, root_user, expose_count = None, False, 0
    for op, val in instrs:
        if op == "ADD" and ("http://" in val or "https://" in val):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "remote URL ADD breaks offline reproducibility")
        if op == "ENTRYPOINT":
            # JSON exec 形式优先；shell 字符串形式保留但标记 entry_form=shell。
            if val.startswith("["):
                try:
                    arr = json.loads(val)
                except ValueError:
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "ENTRYPOINT JSON array invalid")
                if not isinstance(arr, list) or not arr or not all(isinstance(x, str) for x in arr):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "ENTRYPOINT array must contain strings")
                entry_form = "exec"
            elif val:
                entry_form = "shell"
            else:
                raise CardError(EXIT_VERIFY, "E_VERIFY", "ENTRYPOINT empty")
        elif op == "USER":
            root_user = val in ("0", "root", "0:0", "root:root")
        elif op == "EXPOSE":
            expose_count += len(val.split())
    if entry_form is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "Dockerfile lacks ENTRYPOINT")
    return {"base": image, "stages": len(froms), "entrypoint_form": entry_form,
            "root_user": root_user, "expose_count": expose_count}
```
条件：输入为 UTF-8 无 BOM 文本；`EXPOSE` 只是镜像元数据声明，真正对外可达性由 Compose `ports` 与网络决定。
检测/噪声：纯文本解析，不执行镜像构建、不访问镜像仓库；`dockerfile.checked` 只记基础镜像名与入口形态标记，不打印 ENTRYPOINT 参数原文。

### 6. Compose YAML 子集词法与递归解析

由于脚本限定只用 Python 标准库（不依赖 PyYAML），本段实现覆盖 Compose 常见写法的 YAML 子集：缩进映射、`- ` 序列、单/双引号标量、流式列表 `[a, b]`、整数与布尔。明确拒绝 Tab 缩进、锚点 `&`/别名 `*`、合并键 `<<`、自定义标签 `!` 与 `|`/`>` 块标量——遇到这些写法报 `E_VERIFY(3)`，而不是静默猜错结构。带引号的端口串如 `"127.0.0.1:8443:8443"` 不会被误判成映射项。

```python
# mythic_container_check.py 第 6/14 段：Compose YAML 子集词法与递归解析
def strip_yaml_comment(raw):
    """去掉 YAML 行内注释（未处于引号内且 # 前有空白的位置）；保留引号内的 # 字符。"""
    quote = None
    for i, ch in enumerate(raw):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" and i > 0 and raw[i - 1] in (" ", "\t"):
            return raw[:i]
    return raw


def yaml_tokens(text):
    """把 YAML 文本切为 (行号, 空格缩进, 去注释内容)；拒绝 BOM、Tab 缩进与超长行。"""
    if text.startswith("\ufeff"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "YAML BOM not supported")
    tokens = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        lead = raw[:len(raw) - len(raw.lstrip(" \t"))]
        if "\t" in lead:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"tab indentation at YAML line {lineno}")
        body = strip_yaml_comment(raw).strip()
        if not body or body in ("---", "..."):
            continue
        if len(raw) > 4096 or body.startswith("%"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"unsupported YAML directive/line {lineno}")
        indent = len(raw) - len(raw.lstrip(" "))
        tokens.append((lineno, indent, body))
    return tokens


def split_flow_items(inner):
    """按不在引号内的逗号切分 [a, b] 内容；引号未闭合抛 ValueError 由调用方转 E_VERIFY。"""
    items, buf, quote = [], "", None
    for ch in inner:
        if quote:
            buf += ch
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf += ch
        elif ch == ",":
            items.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if quote:
        raise ValueError("unclosed quote in flow list")
    if buf.strip():
        items.append(buf.strip())
    return items


def parse_yaml_scalar(raw, lineno):
    """解析单行 YAML 标量；遇到锚点、别名、标签、合并键等超出子集特性直接报 E_VERIFY。"""
    s = raw.strip()
    if s in ("", "null", "Null", "NULL", "~"):
        return None
    if s.startswith("[") or s.startswith("{"):
        if s.startswith("{") or not s.endswith("]"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"flow mapping or unclosed list at line {lineno}")
        try:
            parts = split_flow_items(s[1:-1]) if s[1:-1].strip() else []
        except ValueError:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"bad flow list at line {lineno}")
        return [parse_yaml_scalar(p, lineno) for p in parts]
    if s.startswith('"') and s.endswith('"') and len(s) >= 2:
        try:
            return json.loads(s)
        except ValueError:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"bad double-quoted scalar line {lineno}")
    if s.startswith("'") and s.endswith("'") and len(s) >= 2:
        return s[1:-1].replace("''", "'")
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s, 10)
    if s.startswith(("&", "*", "!")) or s.startswith("%"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"anchor/alias/tag not supported at line {lineno}")
    return s


def yaml_mapping(tokens, idx, indent):
    """解析缩进恰为 indent 的映射块；返回 (dict, 下一个 token 下标)，重复键报 E_VERIFY。"""
    node = {}
    while idx < len(tokens):
        lineno, cur, text = tokens[idx]
        if cur < indent or (cur == indent and text.startswith("- ")):
            break
        if cur > indent:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"unexpected indent at YAML line {lineno}")
        m = re.match(r"^([^:\s][^:]*):(?:\s+(.*))?$", text)
        if not m:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"invalid YAML mapping line {lineno}")
        key = m.group(1).strip().strip("'\"")
        val = (m.group(2) or "").strip()
        if key == "<<" or key in node:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"merge key or duplicate key at line {lineno}")
        if val in ("|", ">", "|-", "|+", ">-", ">+"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"block scalar not supported at line {lineno}")
        idx += 1
        if val == "":
            if idx < len(tokens) and tokens[idx][1] > indent:
                child, idx = yaml_block(tokens, idx, tokens[idx][1])
                node[key] = child
            else:
                node[key] = None
        else:
            node[key] = parse_yaml_scalar(val, lineno)
    return node, idx


def yaml_sequence(tokens, idx, indent):
    """解析 '- ' 序列；支持标量项与 '- key: val' 内联首键加后续同缩进键的字典项。"""
    items = []
    while idx < len(tokens):
        lineno, cur, text = tokens[idx]
        if cur < indent or (cur == indent and not text.startswith("- ")):
            break
        if cur > indent:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"unexpected sequence indent line {lineno}")
        rest, item_indent = text[2:].strip(), indent + 2
        # 仅未加引号且形如 key: value 的项按字典处理，避免把 "127.0.0.1:80:80" 误判成键值对。
        if re.match(r"^[A-Za-z0-9_.-]+:(?:\s+.*)?$", rest):
            tokens[idx] = (lineno, item_indent, rest)
            child, idx = yaml_mapping(tokens, idx, item_indent)
            items.append(child)
        else:
            items.append(parse_yaml_scalar(rest, lineno))
            idx += 1
    return items, idx


def yaml_block(tokens, idx, indent):
    """按当前 token 是否以 '- ' 开头分派序列或映射解析。"""
    return yaml_sequence(tokens, idx, indent) if tokens[idx][2].startswith("- ") else yaml_mapping(tokens, idx, indent)


def parse_yaml_subset(text):
    """解析 YAML 子集顶层并确认全部 token 已消费；非空尾行或空文档均报 E_VERIFY。"""
    tokens = yaml_tokens(text)
    if not tokens:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "empty YAML document")
    node, idx = yaml_block(tokens, 0, tokens[0][1])
    if idx != len(tokens):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"unparsed YAML trailing line {tokens[idx][0]}")
    return node
```
条件：输入须为 UTF-8 无 BOM 文本；本解析器是核对辅助用的**显式子集**，不等于完整 Compose Spec YAML 解析器（Compose 官方支持锚点、扩展字段与多文件 merge，那些文件应先人工简化或用官方 `docker compose config` 展开后再核对）。
检测/噪声：纯内存递归解析，限制输入文件 ≤1 MiB；嵌套异常导致的 `RecursionError` 在 `main` 兜底归类，不写文件、不发网络包。

### 7. Compose 服务、端口、卷与网络边界核对

本段在 `parse_yaml_subset` 之上核对清单要求的 Compose 结构：payload type 卡要求存在 `mythic_payloadtype_container` 服务，C2 profile 卡要求存在 `mythic_c2profile_container`（或配置中的 `c2_profile_name`）服务；随后对**全部**服务统一检查：不得 `privileged: true`、不得 `network_mode: host`、端口映射若带宿主机端口必须显式绑 `127.0.0.1`（省略 IP 的 `"8443:8443"` 会绑 `0.0.0.0`，判为失败）、卷不得挂 `docker.sock` 或含 `..`、本卡靶场收紧规则要求卷源用相对路径（`./...`）或命名卷而非宿主机绝对路径。`external: true` 网络记录计数并发 WARN，提醒它绕出了纯 `internal` 隔离边界。

```python
# mythic_container_check.py 第 7/14 段：Compose 服务、端口、卷与网络边界核对
def check_compose(text, kind, cfg):
    """核对 docker-compose.yml 的服务存在性与隔离约束；kind 取 'payload' 或 'c2'，违规抛 E_VERIFY。"""
    doc = parse_yaml_subset(text)
    if not isinstance(doc, dict) or not isinstance(doc.get("services"), dict) or not doc["services"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "compose requires non-empty services mapping")
    services = doc["services"]
    if kind == "payload":
        required = ("mythic_payloadtype_container",)
    elif kind == "c2":
        required = ("mythic_c2profile_container", cfg["c2_profile_name"])
    else:
        raise CardError(EXIT_ARG, "E_ARG", "invalid compose kind")
    target = next((name for name in required if name in services), None)
    if target is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "expected compose service missing for kind " + kind)
    top_networks = doc.get("networks") or {}
    if not isinstance(top_networks, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "compose networks must be mapping")
    external_nets, internal_nets, loopback_ports = 0, 0, 0
    for nname, nspec in top_networks.items():
        nspec = nspec or {}
        if not isinstance(nspec, dict):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "network spec must be mapping: " + str(nname))
        if nspec.get("external") is True or isinstance(nspec.get("external"), dict):
            external_nets += 1
        elif nspec.get("internal") is True:
            internal_nets += 1
    for sname, spec in services.items():
        if not isinstance(spec, dict):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "service spec must be mapping")
        # build 与 image 至少给一项，保证可定位自建镜像来源。
        if not spec.get("build") and not spec.get("image"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "service lacks build/image: " + str(sname))
        if spec.get("privileged") is True or spec.get("network_mode") == "host":
            raise CardError(EXIT_VERIFY, "E_VERIFY", "privileged or host network_mode refused: " + str(sname))
        ports = spec.get("ports") or []
        if not isinstance(ports, list):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "service ports must be list")
        for item in ports:
            entry = str(item).split("/", 1)[0]
            parts = entry.split(":")
            if len(parts) == 1:
                continue  # 仅写容器端口（如 "8443"）不发布到宿主机，外部不可经宿主机直连。
            if len(parts) == 2:
                raise CardError(EXIT_VERIFY, "E_VERIFY", "port publish without 127.0.0.1 binds 0.0.0.0")
            if len(parts) != 3 or parts[0] != "127.0.0.1":
                raise CardError(EXIT_VERIFY, "E_VERIFY", "only 127.0.0.1:<host>:<container> port publish allowed")
            hp, cp = parts[1], parts[2]
            if not (hp.isdigit() and cp.isdigit()) or not (1 <= int(hp) <= 65535 and 1 <= int(cp) <= 65535):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "published port number out of range")
            loopback_ports += 1
        volumes = spec.get("volumes") or []
        if not isinstance(volumes, list):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "service volumes must be list")
        for item in volumes:
            # 支持短语法 "src:dst[:mode]"；长语法 dict 项含 source/target 时只核 source 安全性。
            src = str(item.get("source", "")) if isinstance(item, dict) else str(item).split(":", 1)[0]
            if src.endswith("docker.sock"):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "docker.sock mount gives host daemon control")
            if ".." in src.split("/") or (src.startswith("/") and src != "/"):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "volume source must be relative ./ or named volume")
        nets = spec.get("networks")
        if nets is not None:
            names = list(nets.keys()) if isinstance(nets, dict) else nets if isinstance(nets, list) else None
            if names is None or any(n not in top_networks for n in names):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "service references undeclared top-level network")
    if external_nets:
        emit_log("WARN", "compose.checked", 0, f"external docker networks in compose: {external_nets}")
    return {"kind": kind, "services": len(services), "target_service": target,
            "external_networks": external_nets, "internal_networks": internal_nets,
            "loopback_ports": loopback_ports, "legacy_version_key": "version" in doc}
```
条件：`kind` 由调用方指定；本卡隔离模板用相对路径卷与 `127.0.0.1` 端口映射，公开上游 Compose 常含宿主机绝对路径卷或 `external` 网络，检查这些差异时按提示区分「上游共享部署形态」与「本卡收紧靶场规则」，不要为了过检查而直接删掉上游必需的网络配置。
检测/噪声：只解析 YAML 文本，不调用 Docker daemon；摘要记录服务数、`external_networks` 数与回环发布端口数，`external_networks>0` 会多一条 WARN `compose.checked`。

### 8. `payload_type/payload.py` 的 AST 静态属性与 builder 核对

本段只通过 `ast.parse` 读取 `PayloadType` 子类的类体赋值与方法定义，用受限 `eval_const` 求值字面量与 `SupportedOS.X` 常量，绝不导入 `mythic_container` 或执行被检文件。核对 `name`、`supported_os`、`wrapper`、`supported_c2`（兼容 Python `c2_profiles`）、`c2_parameter_deviations`（键必须是已声明 C2 的子集）与 builder（`build` 方法或非空 `build_parameters` 列表），并复刻 `send_pt_payload_build.go:40-49` 的非 wrapper 必须带 C2、wrapper 用被包裹 payload 的规则。

```python
# mythic_container_check.py 第 8/14 段：payload_type/payload.py 的 AST 静态属性与 builder 核对
def eval_const(node):
    """只读求值 AST 字面量与 SupportedOS.<名> 常量；遇到函数调用/变量引用抛 ValueError 表示非静态常量。"""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "SupportedOS":
        # mythic_container 的 SupportedOS.Windows 等常量最终就是对应平台字符串。
        return node.attr
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [eval_const(elt) for elt in node.elts]
    if isinstance(node, ast.Dict):
        out = {}
        for k, v in zip(node.keys, node.values):
            key = eval_const(k)
            if not isinstance(key, str):
                raise ValueError("dict key must be literal string")
            out[key] = eval_const(v)
        return out
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)) and isinstance(node.operand, ast.Constant):
        return -node.operand.value if isinstance(node.op, ast.USub) else +node.operand.value
    raise ValueError("non-literal expression")


def check_payload_py(text):
    """静态核对 payload.py 的 PayloadType 子类属性与构建入口；语法或规则错误抛 E_VERIFY(3)。"""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"payload.py syntax error at line {exc.lineno}")
    cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and any(
        (isinstance(b, ast.Name) and b.id == "PayloadType") or
        (isinstance(b, ast.Attribute) and b.attr == "PayloadType") for b in n.bases
    )), None)
    if cls is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload.py has no class deriving PayloadType")
    raw, lit, nonliteral = {}, {}, []
    for stmt in cls.body:
        target, val_node = None, None
        # 同时支持 name = "x" 与带类型注解的 name: str = "x"；多目标赋值不作属性推断。
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            target, val_node = stmt.targets[0].id, stmt.value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            target, val_node = stmt.target.id, stmt.value
        if target:
            raw[target] = val_node
            try:
                lit[target] = eval_const(val_node)
            except (ValueError, TypeError):
                nonliteral.append(target)
    # 按别名表取首个出现的字面量值；区分“显式写了非字面量表达式”与“完全未声明”。
    def pick(key, default=None):
        for alias in PAYLOAD_ATTR_ALIASES[key]:
            if alias in lit:
                return lit[alias]
        return default
    name = lit.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "PayloadType.name missing or invalid literal")
    os_list = pick("supported_os")
    if not isinstance(os_list, list) or not os_list or not all(isinstance(x, str) and x for x in os_list):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "supported_os must be non-empty literal string list")
    wrapper = pick("wrapper", False)
    if not isinstance(wrapper, bool):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "wrapper must be literal bool")
    c2_list = pick("supported_c2", [])
    if not isinstance(c2_list, list) or not all(isinstance(x, str) and x for x in c2_list):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "supported C2 list (c2_profiles/SupportedC2) must be str list")
    # 与 send_pt_payload_build.go:40-44 对齐：非 wrapper 若不提供 C2 列表，运行时会拒绝构建。
    if not wrapper and not c2_list:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "non-wrapper payload type must declare supported C2")
    dev = pick("c2_parameter_deviations", {})
    if not isinstance(dev, dict) or not all(isinstance(k, str) and isinstance(v, dict) for k, v in dev.items()):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "c2_parameter_deviations must be dict of dict")
    bad_dev = sorted(set(dev) - set(c2_list))
    if bad_dev:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "deviation keys not in supported C2: " + ",".join(bad_dev))
    # builder 认定：类内定义 build 方法，或 build_parameters 为非空列表（兼容 BuildParameter(...) 调用项）。
    has_method = any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "build" for n in cls.body)
    bp_node = raw.get("build_parameters")
    has_params = isinstance(bp_node, (ast.List, ast.Tuple)) and len(bp_node.elts) > 0
    if not has_method and not has_params:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload type lacks build method and build_parameters")
    builder = "build_method+parameters" if (has_method and has_params) else ("build_method" if has_method else "build_parameters")
    return {"name": name, "supported_os": os_list, "wrapper": wrapper, "supported_c2": c2_list,
            "deviation_keys": sorted(dev.keys()), "builder": builder, "nonliteral_count": len(nonliteral)}
```
条件：输入 `payload.py` 必须是语法合法的 Python 3 文本；若真实容器把 `name` 或 `supported_os` 写成运行时函数调用结果，`eval_const` 会把它计入 `nonliteral_count` 并因缺失静态字面量报 `E_VERIFY`——这类文件需人工阅读确认而非强行改成字面量。
检测/噪声：只读 AST 文本，不触发模块顶层代码、不生成 `.pyc`、不加载 `mythic_container`；`payload_type.checked` 日志只记名称、支持 C2 名与偏离键名。

### 9. `c2_code/` 静态扫描与 `C2profile` 运行状态判定

本段对 `c2_code/` 下的 `.py`（AST 提取标识符/关键字参数/字符串常量，并查语法错误）与 `.go`（标识符正则）做静态标记扫描，核对对外监听服务标记、`PushC2` 双向流客户端标记及 `C2ProfileName`/`RemoteIP`/`Message`/`Base64Message`/`TrackingID`（附 `OuterUUID`/`AgentDisconnected`）字段出现情况。`interpret_c2_status` 则用 `C2profile` 的 `Running`、`ContainerRunning`、`IsP2p`、`Deleted` 等字段给出状态分类，解释「容器活着但 profile 服务未启动」与「容器已停」的差别。

```python
# mythic_container_check.py 第 9/14 段：c2_code/ 静态扫描与 C2profile 运行状态判定
PUSH_CHECK_FIELDS = ("C2ProfileName", "RemoteIP", "Message", "Base64Message",
                     "TrackingID", "OuterUUID", "AgentDisconnected")


def check_c2_code(c2_dir, is_p2p=False, require_push=True):
    """静态扫描 c2_code 目录：核对监听标记与 PushC2/RabbitMQ 上行路径；缺失必需项抛 E_VERIFY。"""
    root = Path(c2_dir)
    if not root.is_dir():
        raise CardError(EXIT_ARG, "E_ARG", "c2_code directory not found")
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix in (".py", ".go")
             and "__pycache__" not in p.parts]
    if not files or len(files) > 200:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "c2_code must contain 1..200 .py/.go files")
    tokens, py_files, go_files = set(), 0, 0
    for path in files:
        text = read_text(str(path))
        if path.suffix == ".py":
            try:
                tree = ast.parse(text)
            except SyntaxError as exc:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"c2_code Python syntax error line {exc.lineno}")
            py_files += 1
            # 同时收集 Name/Attribute/keyword 参数名与字符串常量，覆盖 proto kwargs 与 dict 构造两种写法。
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    tokens.add(node.id)
                elif isinstance(node, ast.Attribute):
                    tokens.add(node.attr)
                elif isinstance(node, ast.keyword) and node.arg:
                    tokens.add(node.arg)
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    tokens.add(node.value)
        else:
            go_files += 1
            tokens.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))
    listener_markers = {"HTTPServer", "ThreadingHTTPServer", "aiohttp", "Flask", "FastAPI",
                        "uvicorn", "ListenAndServe", "listen", "Listen", "serve", "Serve"}
    listener_found = bool(tokens & listener_markers)
    push_found = any("StartPushC2Streaming" in t for t in tokens)
    rmq_found = bool({"basic_publish", "aio_pika", "pika", "amqp"} & tokens) or any(
        t.startswith("mythic_rpc_") for t in tokens)
    fields = {name: name in tokens for name in PUSH_CHECK_FIELDS}
    # 非 P2P 的对外 C2 profile 通常应有监听代码；P2P profile 走内网委托链路可放宽监听要求。
    if not is_p2p and not listener_found:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "non-P2P c2_code lacks external listener markers")
    if require_push:
        if not push_found:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "c2_code lacks StartPushC2Streaming client marker")
        missing_core = [k for k in ("C2ProfileName", "RemoteIP", "Message", "Base64Message", "TrackingID") if not fields[k]]
        if missing_core:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "PushC2 fields missing: " + ",".join(missing_core))
    elif not push_found and not rmq_found:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "c2_code has neither PushC2 nor RabbitMQ message markers")
    return {"py_files": py_files, "go_files": go_files, "listener_found": listener_found,
            "push_client_found": push_found, "rabbitmq_marker_found": rmq_found,
            "transport": "push_grpc" if push_found else "rabbitmq", "fields": fields}


def interpret_c2_status(record):
    """按 C2profile 结构字段判定运行状态；输入同时兼容 Go 字段名与 db 下划线列名，返回无敏感值状态字典。"""
    if not isinstance(record, dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "c2 status record must be object")
    def get(go_key, db_key, default=None):
        if go_key in record:
            return record[go_key]
        return record.get(db_key, default)
    name = get("Name", "name", "")
    running, container_up = bool(get("Running", "running", False)), bool(get("ContainerRunning", "container_running", False))
    is_p2p, deleted = bool(get("IsP2p", "is_p2p", False)), bool(get("Deleted", "deleted", False))
    # 判定顺序：已软删优先；容器停次之；容器与运行标志双真才算 running；P2P 容器可不要求 Running 监听。
    if deleted:
        state = "deleted"
    elif not container_up:
        state = "container_down"  # 对应 TASK_STATUS_CONTAINER_DOWN = "Error: Container Down"
    elif running:
        state = "running"
    elif is_p2p:
        state = "container_up_p2p_running_flag_false"
    else:
        state = "container_up_server_stopped"
    return {"name": str(name), "running": running, "container_running": container_up,
            "is_p2p": is_p2p, "is_server_routed": bool(get("IsServerRouted", "is_server_routed", False)),
            "semver": str(get("SemVer", "semver", "")), "author_present": bool(get("Author", "author", "")),
            "state": state}
```
条件：`check_c2_code` 默认按清单的 `PushC2` 教学场景（`require_push=True`）严格核对五字段；检查纯 RabbitMQ 消息投递的真实 HTTP profile 时传 `require_push=False`（CLI `--allow-non-push`），摘要仍会如实列出哪些 PushC2 字段不存在，不会伪造成已使用 PushC2。
检测/噪声：仅读取本地源码文件；日志只记录文件数与 `fields` 布尔表，不打印源码行、请求头、令牌或监听器绑定参数。

### 10. `pushC2GRPC.proto` 契约解析、字段编号核对与 gRPC 路径推导

本段内嵌按库内 [pushC2GRPC.proto](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/grpc/services/pushC2GRPC.proto) 整理的参考契约文本，并用花括号配对提取 `service` 与 `message` 块（避免 RPC 末尾 `{}` 截断服务块）。核对 `package pushC2Services`、两个双向流方法的请求/响应类型、`PushC2MessageFromAgent` 七字段与 `PushC2MessageFromMythic` 四字段的**类型和编号**，并推导线上 HTTP/2 `:path`。

```python
# mythic_container_check.py 第 10/14 段：pushC2GRPC.proto 契约解析、字段编号核对与 gRPC 路径推导
# 按库内 pushC2GRPC.proto（提交 94fc3df4…，BSD-3-Clause）去除注释整理，字段名、类型、编号一致。
REFERENCE_PUSH_PROTO = '''syntax = "proto3";
option go_package = "github.com/its-a-feature/Mythic/grpc/services";
package pushC2Services;
service PushC2 {
  rpc StartPushC2Streaming (stream PushC2MessageFromAgent) returns (stream PushC2MessageFromMythic) {}
  rpc StartPushC2StreamingOneToMany (stream PushC2MessageFromAgent) returns (stream PushC2MessageFromMythic) {}
}
message PushC2MessageFromAgent {
  string C2ProfileName = 1;
  string RemoteIP = 2;
  bytes Message = 3;
  string OuterUUID = 4;
  bytes Base64Message = 5;
  string TrackingID = 6;
  bool AgentDisconnected = 7;
}
message PushC2MessageFromMythic {
  bool Success = 1;
  string Error = 2;
  bytes Message = 3;
  string TrackingID = 4;
}
'''


def find_braced_blocks(text, keyword):
    """提取形如 keyword Name { ... } 的块并做花括号配对；返回 [(名称, 块体文本)]，未闭合块忽略。"""
    out = []
    for m in re.finditer(r"\b" + re.escape(keyword) + r"\s+([A-Za-z0-9_]+)\s*\{", text):
        depth, start, pos = 1, m.end(), m.end()
        while pos < len(text) and depth:
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
            pos += 1
        if depth == 0:
            out.append((m.group(1), text[start:pos - 1]))
    return out


def parse_proto_contract(text):
    """解析 proto3 文本中的 package、service RPC 流签名与 message 标量/bytes 字段编号。"""
    # 先去块注释 /* */，再去行注释 //，避免注释里的示例花括号干扰配对。
    clean = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    clean = "\n".join(line.split("//", 1)[0] for line in clean.splitlines())
    pm = re.search(r"\bpackage\s+([A-Za-z0-9_.]+)\s*;", clean)
    services = {}
    for sname, body in find_braced_blocks(clean, "service"):
        rpcs = {}
        pattern = r"\brpc\s+([A-Za-z0-9_]+)\s*\(\s*(stream\s+)?([A-Za-z0-9_.]+)\s*\)\s*returns\s*\(\s*(stream\s+)?([A-Za-z0-9_.]+)\s*\)"
        for rm in re.finditer(pattern, body):
            rpcs[rm.group(1)] = {"in_stream": bool(rm.group(2)), "in_type": rm.group(3),
                                  "out_stream": bool(rm.group(4)), "out_type": rm.group(5)}
        services[sname] = rpcs
    messages = {}
    field_re = r"\b(string|bytes|bool|int32|int64|uint32|uint64)\s+([A-Za-z0-9_]+)\s*=\s*(\d+)\s*(?:\[[^\]]*\])?;"
    for mname, body in find_braced_blocks(clean, "message"):
        messages[mname] = {fm.group(2): (fm.group(1), int(fm.group(3))) for fm in re.finditer(field_re, body)}
    return pm.group(1) if pm else "", services, messages


def check_push_proto(text):
    """核对 pushC2 proto 的包名、两个双向流方法与消息字段 tag/type；不符抛 E_VERIFY(3)。"""
    pkg, services, messages = parse_proto_contract(text)
    if pkg != "pushC2Services":
        raise CardError(EXIT_VERIFY, "E_VERIFY", "pushC2 proto package must be pushC2Services")
    rpcs = services.get("PushC2")
    if not rpcs:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "PushC2 service missing")
    paths = []
    for method in ("StartPushC2Streaming", "StartPushC2StreamingOneToMany"):
        spec = rpcs.get(method)
        if not spec or not (spec["in_stream"] and spec["out_stream"]) or spec["in_type"] != "PushC2MessageFromAgent" or spec["out_type"] != "PushC2MessageFromMythic":
            raise CardError(EXIT_VERIFY, "E_VERIFY", "PushC2 rpc signature mismatch: " + method)
        # gRPC HTTP/2 :path = / + proto package + . + service + / + method。
        paths.append("/" + pkg + ".PushC2/" + method)
    expected_types = {
        "C2ProfileName": "string", "RemoteIP": "string", "Message": "bytes", "OuterUUID": "string",
        "Base64Message": "bytes", "TrackingID": "string", "AgentDisconnected": "bool",
    }
    agent_fields = messages.get("PushC2MessageFromAgent")
    mythic_fields = messages.get("PushC2MessageFromMythic")
    if not agent_fields or not mythic_fields:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "PushC2 message definition missing")
    for name, tag in PUSH_FROM_AGENT.items():
        if agent_fields.get(name) != (expected_types[name], tag):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"PushC2MessageFromAgent field {name} must be tag {tag}")
    m_types = {"Success": ("bool", 1), "Error": ("string", 2), "Message": ("bytes", 3), "TrackingID": ("string", 4)}
    for name, want in m_types.items():
        if mythic_fields.get(name) != want:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"PushC2MessageFromMythic field {name} mismatch")
    # proto3 同一 message 内字段号必须唯一；重复编号会导致 protoc 直接报错或线上解码歧义。
    for label, msg in (("from_agent", agent_fields), ("from_mythic", mythic_fields)):
        tags = [v[1] for v in msg.values()]
        if len(tags) != len(set(tags)):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "duplicate proto field tag in " + label)
    extra = sorted(set(agent_fields) - set(PUSH_FROM_AGENT))
    return {"package": pkg, "service": "PushC2", "methods": len(paths), "grpc_paths": paths,
            "from_agent_fields": len(agent_fields), "from_mythic_fields": len(mythic_fields),
            "extra_agent_fields": extra}
```
条件：解析器只支持本卡 proto 用到的标量/`bytes` 字段与双向流 `rpc` 声明；若未来上游 proto 改用 `map`、嵌套 `message` 内字段或自定义 option 多行写法，正则解析的字段计数可能漏算非目标字段，但目标五字段与 tag 的精确比对仍然生效。
检测/噪声：纯文本解析；`push_proto.checked` 与 stdout 只列标准 gRPC 方法路径（这是公开 proto 接口名，不含 payload 内容）。

### 11. 渲染器（一）：RabbitMQ 与 payload type 容器配置文件

本段把合并后的 `cfg` 渲染为 payload type 容器的 `Dockerfile`、`docker-compose.yml`、`rabbitmq_config.json` 与 `payload_type/payload.py` 文本。`rabbitmq_config.json` 通过 `json.dumps` 生成以保证合法 JSON，口令只来自已注入的 `cfg["rabbitmq_password"]`；`payload.py` 中的 builder 方法只抛 `NotImplementedError`，仅用于演示属性声明与 AST 核对通过。

```python
# mythic_container_check.py 第 11/14 段：渲染器（一）RabbitMQ 与 payload type 容器配置文件
def render_rabbitmq_json(cfg):
    """生成 rabbitmq_config.json 文本；口令为空时拒绝渲染（E_ARG），提示经 CSKF_RABBITMQ_PASSWORD 注入。"""
    if not isinstance(cfg["rabbitmq_password"], str) or not cfg["rabbitmq_password"]:
        raise CardError(EXIT_ARG, "E_ARG", "render needs CSKF_RABBITMQ_PASSWORD non-empty")
    obj = {
        "username": cfg["rabbitmq_username"], "password": cfg["rabbitmq_password"],
        "virtual_host": cfg["rabbitmq_vhost"], "host": cfg["rabbitmq_host"],
        "port": cfg["rabbitmq_port"], "gateway": cfg["rabbitmq_gateway"],
    }
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def render_payload_dockerfile():
    """返回 payload type 教学 Dockerfile：非 latest 基础镜像、非 root USER、exec 形式 ENTRYPOINT。"""
    return (
        "# syntax=docker/dockerfile:1\n"
        "FROM python:3.11-slim\n"
        "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1\n"
        "WORKDIR /opt/payload\n"
        "COPY payload_type/ /opt/payload/payload_type/\n"
        "USER 10001:10001\n"
        'ENTRYPOINT ["python", "/opt/payload/payload_type/payload.py"]\n'
    )


def render_payload_compose():
    """返回 payload type Compose：服务键 mythic_payloadtype_container、internal 网络与只读相对卷。"""
    return (
        "networks:\n"
        "  lab_internal:\n"
        "    name: cskf-mythic-lab-net\n"
        "    internal: true\n"
        "services:\n"
        "  mythic_payloadtype_container:\n"
        "    build:\n"
        "      context: .\n"
        "      dockerfile: Dockerfile\n"
        "    image: cskf-lab-payloadtype:0.1\n"
        "    container_name: cskf-lab-mythic-payloadtype\n"
        '    restart: "no"\n'
        "    read_only: true\n"
        "    tmpfs:\n"
        "      - /tmp:rw,size=16m\n"
        "    networks:\n"
        "      - lab_internal\n"
        "    volumes:\n"
        "      - ./payload_type:/opt/payload/payload_type:ro\n"
        "      - ./rabbitmq_config.json:/run/mythic/rabbitmq_config.json:ro\n"
    )


def render_payload_py(cfg):
    """生成仅含元数据声明的教学 payload.py；用 repr 安全生成 Python 字面量，避免引号转义错误。"""
    c2_list_repr = repr([cfg["c2_profile_name"]])
    dev_repr = repr({cfg["c2_profile_name"]: {"get_uri": cfg["get_uri"]}})
    return (
        '"""CSKF 隔离靶场静态教学模板：仅演示 PayloadType 属性与 builder 声明，不产出真实载荷。"""\n'
        "try:\n"
        "    from mythic_container.PayloadBuilder import PayloadType\n"
        "except ImportError:\n"
        "    # 离线静态教学环境无 mythic_container SDK 时用空基类，使文件仍可被 ast.parse 与本地解释。\n"
        "    class PayloadType:\n"
        "        pass\n\n\n"
        "class CskfLabPayload(PayloadType):\n"
        f"    name = {cfg['payload_name']!r}\n"
        '    file_extension = "bin"\n'
        '    author = "CSKF Lab"\n'
        '    version = "0.1.0"\n'
        '    supported_os = ["Linux"]\n'
        "    wrapper = False\n"
        f"    c2_profiles = {c2_list_repr}\n"
        f"    c2_parameter_deviations = {dev_repr}\n"
        '    build_parameters = [{"name": "output_name", "default_value": "cskf-lab-agent", "parameter_type": "String"}]\n\n'
        "    async def build(self):\n"
        '        """教学桩构建入口：有意不生成 payload，只抛出 NotImplementedError 供静态核对边界识别。"""\n'
        '        raise NotImplementedError("static lab template; no payload binary is generated")\n\n\n'
        'if __name__ == "__main__":\n'
        '    print("cskf-lab static payload template (no build executed)")\n'
    )
```
条件：渲染出的 `rabbitmq_config.json` 含运行时口令，属于临时敏感配置文件（落盘设为 0600）；`docker-compose.yml` 未发布宿主机端口，外部容器无法从宿主机端口直接访问 payload builder，符合 payload 容器只经 RabbitMQ 收任务的定位。
检测/噪声：只生成字符串，尚不写磁盘；其中 `c2_parameter_deviations` 演示把该 payload 的 `get_uri` 默认值覆盖为 profile 参数对应值，真实覆盖是否允许由 C2 profile 的参数定义与构建配置检查决定。

### 12. 渲染器（二）：C2 profile 容器模板、组合与防越界落盘

本段生成 C2 profile 容器的 `Dockerfile`、Compose（服务 `mythic_c2profile_container`，仅 `127.0.0.1` 端口发布）、`config.json` 参数清单、`parameters.instance.json` 九键实例与 `c2_code/lab_profile_stub.py` 回环静态教学桩，并由 `write_bundle` 安全写入目标目录。`write_bundle` 拒绝根目录/当前工作目录作为输出根、拒绝路径含 `..` 越界，未给 `--force` 时拒绝非空目录；`--force` 也只覆盖清单内文件，**不删除目录内其他文件**。

```python
# mythic_container_check.py 第 12/14 段：渲染器（二）C2 profile 容器模板、组合与防越界落盘
def render_profile_dockerfile():
    """返回 C2 profile 教学 Dockerfile：非 latest 基础镜像、非 root USER、只复制 c2_code。"""
    return (
        "# syntax=docker/dockerfile:1\n"
        "FROM python:3.11-slim\n"
        "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1\n"
        "WORKDIR /opt/c2\n"
        "COPY c2_code/ /opt/c2/c2_code/\n"
        "USER 10001:10001\n"
        'ENTRYPOINT ["python", "/opt/c2/c2_code/lab_profile_stub.py"]\n'
    )


def render_profile_compose(cfg):
    """返回 C2 profile Compose：发布端口显式绑定 127.0.0.1，只读挂载 c2_code/参数/口令文件。"""
    return (
        "networks:\n"
        "  lab_internal:\n"
        "    name: cskf-mythic-lab-net\n"
        "    internal: true\n"
        "services:\n"
        "  mythic_c2profile_container:\n"
        "    build:\n"
        "      context: .\n"
        "      dockerfile: Dockerfile\n"
        "    image: cskf-lab-c2profile:0.1\n"
        "    container_name: cskf-lab-mythic-c2profile\n"
        '    restart: "no"\n'
        "    read_only: true\n"
        "    tmpfs:\n"
        "      - /tmp:rw,size=16m\n"
        "    ports:\n"
        f'      - "127.0.0.1:{cfg["c2_port"]}:{cfg["c2_port"]}"\n'
        "    networks:\n"
        "      - lab_internal\n"
        "    volumes:\n"
        "      - ./c2_code:/opt/c2/c2_code:ro\n"
        "      - ./config.json:/run/mythic/profile_config.json:ro\n"
        "      - ./rabbitmq_config.json:/run/mythic/rabbitmq_config.json:ro\n"
    )


def render_profile_manifest(cfg):
    """生成 C2 profile config.json 文本：声明九项参数元数据与 is_p2p/is_server_routed 标记。"""
    specs = [
        ("callback_host", cfg["callback_host"], "String"), ("callback_port", cfg["c2_port"], "Number"),
        ("callback_interval", cfg["callback_interval"], "Number"), ("callback_jitter", cfg["callback_jitter"], "Number"),
        ("callback_encryption_type", cfg["callback_encryption_type"], "Choice"),
        ("get_uri", cfg["get_uri"], "String"), ("post_uri", cfg["post_uri"], "String"),
        ("user_agent", cfg["user_agent"], "String"), ("headers", cfg["headers"], "Dictionary"),
    ]
    params = []
    for name, default, ptype in specs:
        item = {"name": name, "description": "CSKF lab parameter " + name,
                "default_value": default, "parameter_type": ptype, "required": True}
        if name == "callback_encryption_type":
            # crypto_type=True 对应服务端按 crypto 参数查找/生成密钥的路径（util_agent_message.go:858）。
            item["crypto_type"] = True
            item["choices"] = ["aes256_hmac", "none"]
        params.append(item)
    doc = {"name": cfg["c2_profile_name"], "version": "0.1.0", "author": "CSKF Lab",
           "description": "CSKF offline teaching profile manifest (static check only)",
           "is_p2p": cfg["is_p2p"], "is_server_routed": cfg["is_server_routed"], "parameters": params}
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def render_profile_instance_json(cfg):
    """生成九键参数实例 JSON：callback_port 取自 cfg.c2_port，其余键取自同名配置项。"""
    obj = {k: (cfg["c2_port"] if k == "callback_port" else cfg[k]) for k in PROFILE_PARAM_KEYS}
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def render_profile_stub(port):
    """返回回环静态 HTTP 桩文本；输入 port 为监听端口，桩不发起任何 gRPC/外部网络连接。"""
    return (
        '"""C2 profile 教学桩：只在回环应答固定 JSON，不连接 Mythic，不执行命令。"""\n'
        "import json\n"
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n\n"
        '# 真实容器用 pushC2GRPC_pb2_grpc 客户端打开 /pushC2Services.PushC2/StartPushC2Streaming 双向流。\n'
        'PUSH_STREAM_METHOD = "StartPushC2Streaming"\n\n\n'
        "def build_push_from_agent(profile_name, remote_ip, base64_message, tracking_id):\n"
        '    """纯内存构造 PushC2MessageFromAgent 等价字典；线上 Message 与 Base64Message 只填其一。"""\n'
        "    return {\n"
        '        "C2ProfileName": profile_name, "RemoteIP": remote_ip,\n'
        '        "Message": b"", "Base64Message": base64_message,\n'
        '        "OuterUUID": "", "TrackingID": tracking_id, "AgentDisconnected": False,\n'
        "    }\n\n\n"
        "class LabHandler(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        '        body = json.dumps({"status": "cskf-lab-ok"}).encode("utf-8")\n'
        "        self.send_response(200)\n"
        '        self.send_header("Content-Type", "application/json")\n'
        '        self.send_header("Content-Length", str(len(body)))\n'
        "        self.end_headers()\n"
        "        self.wfile.write(body)\n\n"
        "    def log_message(self, fmt, *args):\n"
        "        return\n\n\n"
        'if __name__ == "__main__":\n'
        "    HTTPServer((\"127.0.0.1\", __PORT__), LabHandler).serve_forever()\n"
    ).replace("__PORT__", str(port))


def render_bundle(cfg):
    """汇总两类容器与参考 proto 的全部渲染文件，返回 {相对POSIX路径: 文本} 字典。"""
    stub = render_profile_stub(cfg["c2_port"])
    return {
        "payload/Dockerfile": render_payload_dockerfile(),
        "payload/docker-compose.yml": render_payload_compose(),
        "payload/rabbitmq_config.json": render_rabbitmq_json(cfg),
        "payload/payload_type/payload.py": render_payload_py(cfg),
        "profile/Dockerfile": render_profile_dockerfile(),
        "profile/docker-compose.yml": render_profile_compose(cfg),
        "profile/rabbitmq_config.json": render_rabbitmq_json(cfg),
        "profile/config.json": render_profile_manifest(cfg),
        "profile/parameters.instance.json": render_profile_instance_json(cfg),
        "profile/c2_code/lab_profile_stub.py": stub,
        "pushC2GRPC.proto": REFERENCE_PUSH_PROTO,
    }


def write_bundle(files, root_str, force=False):
    """把渲染文件安全写入 root；返回 (文件数, 字节数)，路径越界/目录冲突抛 E_ARG，权限错误抛 E_PERM。"""
    root = Path(root_str).resolve()
    if root == Path(root.anchor) or root == Path.cwd().resolve():
        raise CardError(EXIT_ARG, "E_ARG", "refuse filesystem root or cwd as render dir")
    if root.exists():
        if not root.is_dir():
            raise CardError(EXIT_ARG, "E_ARG", "render target is not a directory")
        if any(root.iterdir()) and not force:
            raise CardError(EXIT_ARG, "E_ARG", "render dir not empty (use --force to overwrite listed files)")
    total_bytes = 0
    for rel, content in files.items():
        parts = Path(rel).parts
        if Path(rel).is_absolute() or ".." in parts:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "bundle relative path escapes root")
        dest = (root / rel).resolve()
        if os.path.commonpath([str(root), str(dest)]) != str(root):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "resolved bundle path escapes root")
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            raw = content.encode("utf-8")
            dest.write_bytes(raw)
            # 口令文件收紧为仅属主可读写；Windows 上 chmod 语义有限，失败不阻断但依赖 NTFS ACL。
            if dest.name == "rabbitmq_config.json" and os.name == "posix":
                dest.chmod(0o600)
        except PermissionError:
            raise CardError(EXIT_PERM, "E_PERM", "render output write denied")
        except OSError:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL", "render output write failed")
        total_bytes += len(raw)
    return len(files), total_bytes
```
条件：`render_profile_stub` 只绑定 `127.0.0.1` 的固定端口并应答固定 JSON，注释中的 `StartPushC2Streaming` 方法名与字段字典仅用于静态结构核对；`--render-dir` 在真实 Linux Docker 靶场运行前还需自行替换 stub 的 `ENTRYPOINT` 为所参照容器 SDK 启动入口，并把内部网络与 RabbitMQ 实例连通。
检测/噪声：唯一写磁盘的函数是 `write_bundle`，它只写调用方指定目录下的固定 11 个相对文件，不删除已有其他文件；若传 `--force` 重跑，注意旧口令文件会被新文件覆盖。

### 13. 安全落盘自检（`--selftest`）

`run_selftest` 在 `tempfile.TemporaryDirectory` 自动清理的临时目录里渲染并落盘一套完整配置，随后运行 22 项正反向断言（含字段缺失、偏离表越界、非回环端口发布、`docker.sock` 挂载、proto 字段号篡改、YAML 锚点拒绝与四种 `C2profile` 状态组合）。全部通过输出 `selftest passed 22/22` 并返回 0；任何一项失败抛 `E_VERIFY(3)`。自检不启动 Docker、不导入被检代码、不访问网络。

```python
# mythic_container_check.py 第 13/14 段：--selftest 离线自检
def expect_code(fn, code):
    """断言 fn() 抛出指定退出码的 CardError；未抛或退出码不同返回 False。"""
    try:
        fn()
    except CardError as exc:
        return exc.code == code
    return False


def drop_key(obj, key):
    """返回浅拷贝并删除指定键的字典，供自检构造缺键输入而不改原模板字典。"""
    out = dict(obj)
    out.pop(key, None)
    return out


def run_selftest(cfg):
    """执行 22 项纯离线自检；输入 cfg 不使用其中的口令（改用内存测试口令），返回退出码 0 或抛 E_VERIFY。"""
    emit_log("INFO", "selftest.begin", 0, "selftest started")
    tcfg = copy.deepcopy(DEFAULT_CFG)
    # 测试口令只存活于内存与自动删除的临时目录，不写入仓库文件。
    tcfg["rabbitmq_password"] = "cskf-selftest-rmq-only"
    tcfg["callback_host"] = "http://127.0.0.1"
    with tempfile.TemporaryDirectory(prefix="cskf-mythic-selftest-") as tmp:
        base = Path(tmp)
        files = render_bundle(tcfg)
        write_bundle(files, str(base / "lab"), False)
        pdir, cdir = base / "lab" / "payload", base / "lab" / "profile"
        rmq_obj = strict_json(read_text(str(pdir / "rabbitmq_config.json")))
        params_obj = strict_json(read_text(str(cdir / "parameters.instance.json")))
        manifest_obj = strict_json(read_text(str(cdir / "config.json")))
        bad_dev_code = (
            "class X(PayloadType):\n"
            '    name = "x"\n    supported_os = ["Linux"]\n    wrapper = False\n'
            '    c2_profiles = ["http"]\n    c2_parameter_deviations = {"dns": {}}\n'
            "    def build(self):\n        pass\n"
        )
        empty_c2 = base / "empty_c2"
        empty_c2.mkdir()
        checks = [
            ("default cfg valid", lambda: validate_config(copy.deepcopy(DEFAULT_CFG)) is None),
            ("duplicate json key rejected", lambda: expect_code(lambda: strict_json('{"a":1,"a":2}'), EXIT_VERIFY)),
            ("rabbitmq six keys pass", lambda: validate_rabbitmq_config(rmq_obj)["password_set"] is True),
            ("rabbitmq missing port rejected", lambda: expect_code(
                lambda: validate_rabbitmq_config(drop_key(rmq_obj, "port")), EXIT_VERIFY)),
            ("payload dockerfile passes", lambda: check_dockerfile(read_text(str(pdir / "Dockerfile")))["root_user"] is False),
            ("missing entrypoint rejected", lambda: expect_code(lambda: check_dockerfile(
                read_text(str(pdir / "Dockerfile")).split("ENTRYPOINT")[0]), EXIT_VERIFY)),
            ("payload compose isolated", lambda: check_compose(read_text(str(pdir / "docker-compose.yml")), "payload", tcfg)["external_networks"] == 0),
            ("wildcard port publish rejected", lambda: expect_code(lambda: check_compose(
                read_text(str(cdir / "docker-compose.yml")).replace("127.0.0.1:", "0.0.0.0:"), "c2", tcfg), EXIT_VERIFY)),
            ("docker.sock mount rejected", lambda: expect_code(lambda: check_compose(
                'services:\n  mythic_payloadtype_container:\n    image: "a:1"\n    volumes:\n      - "/var/run/docker.sock:/var/run/docker.sock"\n', "payload", tcfg), EXIT_VERIFY)),
            ("payload.py AST passes", lambda: check_payload_py(read_text(str(pdir / "payload_type" / "payload.py")))["wrapper"] is False),
            ("deviation outside C2 rejected", lambda: expect_code(lambda: check_payload_py(bad_dev_code), EXIT_VERIFY)),
            ("profile params nine keys pass", lambda: validate_profile_params(params_obj)["header_count"] == 1),
            ("bad crypto enum rejected", lambda: expect_code(lambda: validate_profile_params(
                dict(params_obj, callback_encryption_type="rc4")), EXIT_VERIFY)),
            ("manifest covers nine keys", lambda: validate_profile_manifest(manifest_obj)["parameter_count"] == 9),
            ("manifest missing header key rejected", lambda: expect_code(lambda: validate_profile_manifest(
                dict(manifest_obj, parameters=[p for p in manifest_obj["parameters"] if p["name"] != "headers"])), EXIT_VERIFY)),
            ("c2_code push fields pass", lambda: all(check_c2_code(cdir / "c2_code")["fields"].values())),
            ("empty c2_code rejected", lambda: expect_code(lambda: check_c2_code(empty_c2), EXIT_VERIFY)),
            ("reference proto passes", lambda: check_push_proto(REFERENCE_PUSH_PROTO)["methods"] == 2),
            ("wrong proto tag rejected", lambda: expect_code(lambda: check_push_proto(
                REFERENCE_PUSH_PROTO.replace("string TrackingID = 6;", "string TrackingID = 60;")), EXIT_VERIFY)),
            ("c2 status matrix states", lambda: [
                interpret_c2_status(r)["state"] for r in (
                    {"ContainerRunning": True, "Running": True},
                    {"ContainerRunning": True, "Running": False},
                    {"ContainerRunning": False, "Running": False},
                    {"ContainerRunning": False, "Running": True, "Deleted": True},
                )] == ["running", "container_up_server_stopped", "container_down", "deleted"]),
            ("non-empty render dir refused", lambda: expect_code(
                lambda: write_bundle(files, str(base / "lab"), False), EXIT_ARG)),
            ("yaml anchor rejected", lambda: expect_code(lambda: parse_yaml_subset(
                "services:\n  x: &base\n    image: \"a:1\"\n"), EXIT_VERIFY)),
        ]
        for name, fn in checks:
            ok = False
            try:
                ok = bool(fn())
            except CardError:
                ok = False
            if not ok:
                raise CardError(EXIT_VERIFY, "E_VERIFY", "selftest failed: " + name)
    emit_log("INFO", "selftest.ok", 0, f"selftest passed {len(checks)}/{len(checks)}")
    print(f"selftest passed {len(checks)}/{len(checks)}")
    return EXIT_OK
```
条件：自检在临时目录写入一次完整渲染文件并自动清理整个临时目录；若中途异常中断，`TemporaryDirectory` 上下文仍会尝试清理，若因权限残留需手动删除系统临时目录下的 `cskf-mythic-selftest-*` 目录。自检 22 项不依赖 `cfg["rabbitmq_password"]` 是否已设置，因此未注入口令也可直接 `--selftest`。
检测/噪声：成功输出 `selftest.begin`、`selftest.ok` 与 stdout 的计数行；失败只输出一条 `fatal`（由 `main` 记录），`err` 只含失败的检查项名称，不打印口令或 JSON 内容。

### 14. 目录核对编排、`main` 分发与异常兜底

本段把各检查器编排为 `--check-payload`、`--check-profile`、`--params-json`（可配 `--manifest-json`）、`--check-proto` 与 `--render-dir` 五条路径，结果汇总为不含口令和请求头值的 JSON 打到 `stdout`，日志写 `stderr`。`main` 统一处理 `HelpRequested`、`CardError`、`PermissionError`、`RecursionError` 与未预期异常，全部映射到 D02 退出码 0–4；至此按第 1–14 段顺序拼接即为完整的 `mythic_container_check.py`。

```python
# mythic_container_check.py 第 14/14 段：目录核对编排、main 分发与异常兜底
USAGE = """mythic_container_check.py — Mythic 容器与 profile 配置静态核对（R-C2X-93）
用法（动作参数可组合）：
  python mythic_container_check.py --selftest
  python mythic_container_check.py --render-dir DIR [--force]   （需 CSKF_RABBITMQ_PASSWORD）
  python mythic_container_check.py --check-payload DIR [--check-profile DIR] [--check-proto [FILE]]
  python mythic_container_check.py --params-json FILE [--manifest-json FILE]
选项：--config FILE --log-level LEVEL --mythic-host HOST --c2-port PORT --callback-host URL
      --allow-non-push --allow-profile-key-diff -h/--help
边界：只读静态核对或写指定临时目录；不启动 Docker、不执行被检 Python、不联网。
"""


def run_checks(cli, cfg):
    """按命令行开关执行渲染/核对并返回 D02 退出码；任一子项失败抛 CardError 由 main 收口。"""
    report, did = {}, False
    if cli["render_dir"]:
        count, nbytes = write_bundle(render_bundle(cfg), cli["render_dir"], cli["force"])
        report["render"] = {"files": count, "bytes": nbytes}
        emit_log("INFO", "render.ok", 0, f"rendered bundle: files={count} bytes={nbytes}")
        did = True
    if cli["check_payload"]:
        d = Path(cli["check_payload"])
        df = check_dockerfile(read_text(str(d / "Dockerfile")))
        emit_log("INFO", "dockerfile.checked", 0, f"payload dockerfile ok: base={df['base']}")
        cp = check_compose(read_text(str(d / "docker-compose.yml")), "payload", cfg)
        emit_log("INFO", "compose.checked", 0, f"payload compose ok: services={cp['services']} external_networks={cp['external_networks']}")
        rmq = validate_rabbitmq_config(strict_json(read_text(str(d / "rabbitmq_config.json"))))
        emit_log("INFO", "rabbitmq.checked", 0, f"payload rabbitmq checked: port={rmq['port']} password_set={int(rmq['password_set'])}")
        pt = check_payload_py(read_text(str(d / "payload_type" / "payload.py")))
        emit_log("INFO", "payload_type.checked", 0, f"payload type checked: name={pt['name']} c2_count={len(pt['supported_c2'])}")
        report["payload"] = {"dockerfile": df, "compose": cp, "rabbitmq": rmq, "payload_type": pt}
        did = True
    if cli["check_profile"]:
        d = Path(cli["check_profile"])
        df = check_dockerfile(read_text(str(d / "Dockerfile")))
        emit_log("INFO", "dockerfile.checked", 0, f"c2 dockerfile ok: base={df['base']}")
        cp = check_compose(read_text(str(d / "docker-compose.yml")), "c2", cfg)
        emit_log("INFO", "compose.checked", 0, f"c2 compose ok: services={cp['services']} loopback_ports={cp['loopback_ports']}")
        rmq = validate_rabbitmq_config(strict_json(read_text(str(d / "rabbitmq_config.json"))))
        manifest = validate_profile_manifest(strict_json(read_text(str(d / "config.json"))),
                                             require_nine=not cli["allow_profile_key_diff"])
        code_sum = check_c2_code(d / "c2_code", is_p2p=cfg["is_p2p"], require_push=not cli["allow_non_push"])
        entry = {"dockerfile": df, "compose": cp, "rabbitmq": rmq, "manifest": manifest, "c2_code": code_sum}
        inst_path = d / "parameters.instance.json"
        if inst_path.is_file():
            entry["params_instance"] = validate_profile_params(strict_json(read_text(str(inst_path))))
        emit_log("INFO", "c2_profile.checked", 0, f"c2 profile checked: params={manifest['parameter_count']} transport={code_sum['transport']}")
        report["profile"] = entry
        did = True
    if cli["params_json"] or cli["manifest_json"]:
        extra = {}
        if cli["params_json"]:
            extra["params"] = validate_profile_params(strict_json(read_text(cli["params_json"])))
        if cli["manifest_json"]:
            extra["manifest"] = validate_profile_manifest(strict_json(read_text(cli["manifest_json"])),
                                                          require_nine=not cli["allow_profile_key_diff"])
        emit_log("INFO", "c2_profile.checked", 0, "standalone parameter JSON checked")
        report["params_files"] = extra
        did = True
    if cli["check_proto"] is not None:
        proto_text = REFERENCE_PUSH_PROTO if cli["check_proto"] == "" else read_text(cli["check_proto"])
        proto = check_push_proto(proto_text)
        emit_log("INFO", "push_proto.checked", 0, f"pushC2 proto checked: methods={proto['methods']} from_agent_fields={proto['from_agent_fields']}")
        report["proto"] = proto
        did = True
    if not did:
        print(USAGE)
        return EXIT_ARG
    # stdout 汇总只含上文各检查器返回的无口令/无头值字典。
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return EXIT_OK


def main(argv):
    """程序入口：四层合并配置、记录 config.loaded、分发动作并统一映射 D02 退出码与 fatal 日志。"""
    try:
        cli = parse_args(argv)
        cfg = load_config(cli)
        emit_log("INFO", "config.loaded", 0, f"config loaded: log_level={cfg['log_level']} port={cfg['c2_port']}")
        return run_selftest(cfg) if cli["selftest"] else run_checks(cli, cfg)
    except HelpRequested:
        print(USAGE)
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted", exc.short + ": " + exc.detail)
        return exc.code
    except PermissionError:
        emit_log("ERROR", "fatal", EXIT_PERM, "aborted", "E_PERM: file access denied")
        return EXIT_PERM
    except RecursionError:
        emit_log("ERROR", "fatal", EXIT_VERIFY, "aborted", "E_VERIFY: nesting depth exceeded")
        return EXIT_VERIFY
    except Exception as exc:
        # 只记录异常类名而不记录 str(exc)，避免异常文本意外带出文件内容或配置值。
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted", "E_INTERNAL: " + type(exc).__name__)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：`--selftest` 与其他动作同时给出时优先只执行自检并直接返回；`--check-payload` 期望目录下直接含 `Dockerfile`、`docker-compose.yml`、`rabbitmq_config.json`、`payload_type/payload.py`（对应渲染输出的 `payload/` 子目录），`--check-profile` 对应 `profile/` 子目录。
检测/噪声：汇总输出不含 `rabbitmq_password` 值与 `headers` 内容；`fatal` 日志的 `rc` 与进程实际退出码一致（0–4），可用 `python mythic_container_check.py ... ; echo $?` 核对。

## 预期行为与失败分支

**静态核对与渲染链路的正常表现**：

1. `python mythic_container_check.py --selftest` 读取默认/合并配置后创建临时目录，渲染两类容器配置、参数 JSON、`payload.py` 静态桩、`c2_code` 回环教学桩与参考 proto，跑完 22 项正反断言后清理临时目录，stdout 输出 `selftest passed 22/22`，退出码 0。
2. 在当前 shell 设置 `CSKF_RABBITMQ_PASSWORD`（例如靶场临时口令）后执行 `--render-dir ./out`：stdout 输出 `render` 文件数与字节数 JSON，磁盘生成 `./out/payload/`（含 `payload_type/payload.py`）与 `./out/profile/`（含 `config.json`、`parameters.instance.json`、`c2_code/lab_profile_stub.py`）及 `pushC2GRPC.proto`；两份 `rabbitmq_config.json` 在 POSIX 下权限为 `0600`。
3. 再执行 `--check-payload ./out/payload --check-profile ./out/profile --check-proto`（不带路径使用内嵌 proto）：四个目录/契约校验全部通过，stdout 汇总 JSON 含 `payload_type.supported_c2`、compose `external_networks=0`、profile `transport="push_grpc"` 与 gRPC 方法路径，退出码 0。全程不需要 Docker daemon 在运行，也不产生网络流量。

**失败分支与运行期对照**（静态脚本退出码按第 3 段/前表规则；靶场容器侧现象为源码推导，未实测）：

| 场景 | 静态脚本表现 / 容器运行时机制 | 退出码或状态 | 短码 / 关键观测 |
| --- | --- | --- | --- |
| `--help` | 打印 USAGE，不读配置、不建目录 | 0 | `E_OK`，无业务事件 |
| 未给任何动作参数 | 加载配置并记 `config.loaded` 后打印 USAGE，不写文件 | 1 | `E_ARG`，stdout 为 USAGE 而非 JSON |
| 显式 `--config` 文件不存在 | 文件层即拒绝；默认 `./cskf.json` 不存在则跳过文件层 | 1 | `E_ARG`（`fatal`） |
| JSON 含 BOM、非 UTF-8、重复键、语法错、顶层非对象或超 1 MiB | `strict_json`/`read_text` 拒绝，不进入字段合并 | 3 | `E_JSON` |
| 合并配置端口越界、`log_level`/`crypto`/`URI` 非法、`callback_host` 指向公网或非 `.test` 域名 | `validate_config` 拒绝（非 IP 主机名只允许无点 Docker 服务名或 `.test`） | 1 | `E_ARG`；若字段类型不符（如端口写字符串 `abc`）为 3 `E_VERIFY` |
| `--render-dir` 目标非空且未给 `--force`、目标为根目录或当前工作目录、`rabbitmq_password` 未注入 | `write_bundle`/`render_rabbitmq_json` 拒绝；`--force` 只覆盖清单内同名文件、不删目录内其他文件 | 1 | `E_ARG` |
| 读/写文件权限被拒（POSIX 权限位或 ACL） | 读配置/被检文件或写渲染文件时捕获 `PermissionError` | 4 | `E_PERM` |
| `Dockerfile` 首条非 `ARG` 非 `FROM`、镜像 tag 为 `latest` 或未写 tag、`ENTRYPOINT` 缺失或 JSON 数组非法、`ADD` 远程 URL | `check_dockerfile` 拒绝；合法但 `USER` 为 root 时仅 `root_user=true` 记录 | 3 | `E_VERIFY`（`dockerfile.checked` 未发出，直接 `fatal`） |
| Compose 缺 `mythic_payloadtype_container`（payload）或期望 C2 服务键、`privileged: true`、`network_mode: host`、端口发布省略 IP（绑 `0.0.0.0`）或绑非 `127.0.0.1`、挂 `docker.sock`、宿主机绝对路径卷或 `..`、引用未声明的 `networks` | `check_compose` 逐项拒绝；YAML 含锚点/别名/`<<`/Tab 缩进/块标量由子集解析器拒绝并提示改用官方 `docker compose config` 展开 | 3 | `E_VERIFY` |
| Compose 引用 `external: true` 网络 | 校验通过，但多写一条 WARN `compose.checked`，摘要 `external_networks` 计数非零 | 0（有 WARN） | 表示该容器将接入外部共享 Docker 网络，不完全受 `internal` 隔离约束 |
| `rabbitmq_config.json` 缺六键之一、`port` 非整数或越界、`username`/`virtual_host` 为空 | `validate_rabbitmq_config` 拒绝；`password` 为空串时只写 WARN 仍返回 0 | 3（空口令为 0） | `E_VERIFY` 或 WARN `rabbitmq.checked` |
| 容器运行时 `rabbitmq_config.json` 的 `host` 填 `127.0.0.1` | 容器内回环指向容器自身而非宿主机：连接被拒、反复重连（参考 `RETRY_CONNECT_DELAY = 5s`，[constants.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/constants.go) 第 8 行），RabbitMQ 侧看不到来自该容器的正常 AMQP 会话 | 容器不 ready；`ContainerRunning` 可能仍为 true | RabbitMQ 连接日志缺失或本机回环连接拒绝日志 |
| 容器运行时 AMQP 用户名/口令错误或 vhost 不存在/未授权 | RabbitMQ 在认证或 vhost 授权阶段拒绝，容器同步失败、`pt_sync`/`c2_sync` 无法完成，DB 中 `payloadtype`/`c2profile` 记录缺失或状态不更新 | AMQP 关闭连接 | RabbitMQ `ACCESS_REFUSED` / authentication failure 日志；`payloadtype.container_running` 与 `c2profile.container_running` 核对 |
| `payload.py` 非 wrapper 但 `c2_profiles` 为空、或 `Wrapper=true` 但请求未带 `WrappedPayloadUUID`、或所选 OS 不在 `SupportedOs` | 本卡 AST 检查器对「非 wrapper 空 C2」提前报 3；容器运行时由 `RegisterNewPayload` 硬拒绝并返回对应错误文本（`Missing C2 profile information`、`Missing wrapped_payload UUID`、`Selected OS not supported by payload type`，[send_pt_payload_build.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/send_pt_payload_build.go) 第 40–63 行） | 3（静态）；运行时 payload 创建失败 | 后端日志 `Failed to build new payload`；`payload` 记录或 webhook 错误响应 |
| C2 参数偏离键不在 `SupportedC2`/`c2_profiles` 内 | 静态脚本立即拒绝；运行时若绕过检查写入偏离表，构建与参数实例查询无法按该 profile 找到对应实例 | 3 | `E_VERIFY`（`deviation keys not in supported C2`） |
| 构建前 C2 OPSEC / Config 检查返回 `Success=false` | 后端置 `checksPassed=false`，记录 `[-] !!! C2 OPSEC check failed !!!` 或 `C2 Configuration check failed`，发操作消息 `C2 Profile aborted build process...` 并写 `payload.build_message` 后 return，不发送 `<name>_payload_build` | payload `BuildPhase`/错误记录更新 | `SendAllOperationsMessage`、DB `payload.build_message`/`build_stderr`、`TriggerPayloadBuildFinish`（`ActionSuccess=false`，`send_pt_payload_build.go:322-338`） |
| 构建前 C2 OPSEC / Config RPC **网络错误/超时** | 因 `//checksPassed = false` 被注释（`send_pt_payload_build.go:282, 295`），只把错误字符串拼入 `buildOutput` 而可能继续下发构建；最终成败取决于后续构建容器是否可达 | 取决于后续步骤 | 同一 `BuildMessage` 中既有 RPC 错误文本又有后续 `Sending Build command`，防守方不能只搜 `checksPassed` |
| `C2profile.ContainerRunning=false`（容器退出/被杀） | 新任务或同步提示 `Error: Container Down`（`TASK_STATUS_CONTAINER_DOWN`，`constants.go:13`）；本卡状态判定返回 `container_down` | `ContainerRunning=false` | `docker inspect` 退出码/OOMKilled、Docker `die` 事件、Mythic 容器状态 10 秒轮询差异 |
| `C2profile.ContainerRunning=true` 但 `Running=false`（非 P2P） | 监听器未启动或被停止，外部 agent 请求连接被拒或路由 404；构建 payload 时若非 P2P 会触发 `autoStartC2Profile` 尝试拉起 | 本卡状态判定 `container_up_server_stopped` | `c2_rpc_start_server`/`mythic_rpc_c2_update_status` 路由活动，启动失败写 `BuildMessage`（`send_pt_payload_build.go:312-318`） |
| `PushC2` 消息 `Message` 与 `Base64Message` 处理混淆、`Base64Message` 非标准/URL-safe Base64 | 线上二者互斥（proto 注释第 17 行）；服务端 `recursiveProcessAgentMessage` 先按 StdEncoding 再按 URLEncoding 解码，均失败则记录错误并返回 `instanceResponse.Err`（[util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) 第 598–612 行） | 单条消息处理失败，不必然断整条 gRPC 流 | `Failed to base64 decode message` 错误日志与操作频道 `agent_message_base64` 消息（含失败消息原文——注意脱敏） |
| `callback_encryption_type` 为 `"none"`/`""` 或缺 crypto 参数实例，但客户端按 `aes256_hmac` 发密文 | `IterateAndAct` 对 `""`/`"none"` 直接返回明文（`util_agent_message.go:176-179`）；若解密侧不匹配或密文无法解出预期 JSON UUID，进入失败分支；反之未声明 crypto 实例时缓存回退 `CryptoType="none"`（第 861、884 行） | 解密/解析失败 | `Unknown action for IterateAndAct` 或后续 UUID/JSON 解析错误日志 |
| `PushC2` 上行消息 `TrackingID` 未回传或冲突、profile 容器处理超时 | `PushC2MessageFromMythic.TrackingID`（字段 4）无法与原请求配对；委托下发路径在 `GetChannelTimeout()` 到期时记录 `timeout trying to send to responseChannel`（[util_create_task.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_create_task.go) 第 150–156 行） | 流超时/错配 | 后端 `Sent message to PushC2 Channel` 或 `timeout trying to send to responseChannel` 日志 |
| `IsP2p=true` 的 profile 被误当成普通外网 HTTP profile 期待外部 HTTP 监听 | `SendPayloadBuildMessage` 跳过第 3 步 Start（`totalSteps=2` 且 `if !c2.IsP2P` 不执行 `autoStartC2Profile`，第 272–275、303 行）；流量经父 callback 委托投递而非公网监听 | 正常 P2P 设计，不是故障 | `C2profile.IsP2p`/`is_server_routed` 字段、callback 边与 `GetBFSPath` 委托路径 |

## 对应检测观测

本卡检测观测回填 ATT&CK **T1071.001**（Application Layer Protocol: Web Protocols，命令与控制战术，<https://attack.mitre.org/techniques/T1071/001/>），并链接库内以下检测映射：

- [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 9–10 行：把明文 HTTP 载荷投递与 C2、加密 HTTPS/TLS C2 信标直接映射到 `T1071.001`（后者并列 `T1573`），给出 Suricata `eve.json`、Zeek `http.log`/`ssl.log`/`conn.log` 与 Sysmon EID 11/3 的对应字段。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 1 节（第 11–20 行观测层次表）与第 2.2、2.3 节（第 41–70 行）：HTTP profile 的 URI/Referer/Header 组合/响应头/请求响应长度/心跳节律/Host 与 SNI/UA 观测点，以及 JA3/JA4/JA4H 与误报说明。
- [开源 C2 框架架构检测映射](../../开源C2框架架构/检测映射.md) 第 1 节（第 14–17 行 Mythic 数据库、事件频道、网络与终端四层）、第 2.4 节（第 41–47 行任务状态机）、第 2.5 节（第 53–57 行抓包结构与空轮询差异）、第 3.1–3.3 节（第 73、80、88 行 YARA/Sigma/Suricata 方向）与第 4 节盲区表（第 94–99 行）。

具体 Suricata/Sigma/Zeek 成品规则名、阈值与精确窗口在库内尚无本卡专属实测条目，按 D02 约定标注为**写卡时回填（需隔离靶场实测后回填）**，不编造规则编号。以下字段与日志源按层级整理：

- **容器与宿主机边界（定位「扩展面在哪台机器上」）**：Mythic 扩展容器运行在部署 Mythic 的 Linux 服务端/宿主机或专用构建宿主机上，而不是被控终端上。可观测数据包括 Docker daemon 日志与 `container create/start/die/destroy/update` 事件（`docker events --filter type=container`）、`docker inspect` 中的 `HostConfig.Privileged`、`NetworkMode`、`Binds`（是否挂 `docker.sock`）、`PortBindings`（是 `127.0.0.1` 还是 `0.0.0.0`）、镜像构建上下文与 `docker history` 层记录（检查是否把 `rabbitmq_config.json` 口令烘进镜像层）。Linux 宿主机进程创建用 `auditd`（`execve`）或 eBPF 进程遥测采集 `docker compose build`/`docker build`、构建器内编译器进程链；[开源 C2 框架架构检测映射](../../开源C2框架架构/检测映射.md) 第 80 行也指出 `rabbitmq`/`postgres` 容器与构建容器启动是服务端侧线索而非被控机线索。若在 Windows 宿主机用 Docker Desktop 运行，`Sysmon EID 1/3`（进程创建与网络连接）只覆盖 Windows 侧 Docker 客户端/后端进程，容器内 Linux 进程仍需容器运行时或宿主机 Linux 遥测。对应规则名与阈值**写卡时回填**。
- **容器间 `PushC2` gRPC 流（内部边界，绝不应暴露到被控机或公网）**：profile 容器作为 gRPC 客户端向 Mythic 后端发起长连接双向流，HTTP/2 请求头含 `:method: POST`、`:path: /pushC2Services.PushC2/StartPushC2Streaming` 或 `/pushC2Services.PushC2/StartPushC2StreamingOneToMany`、`content-type: application/grpc`（`application/grpc+proto` 也可能出现）、`te: trailers`；若启用 TLS 则 ALPN 含 `h2`。采集点：内部 Docker 桥接接口上的 Zeek（`http2` 支持取决于版本，可用 PCAP + Wireshark/ tshark `http2` 字段或宿主机 `conntrack`/流量探针）、容器出口流量策略日志、eBPF socket 遥测与 `docker inspect` 拓扑。判据：流持续时间长、双向 DATA 帧、响应以 gRPC trailers 结束（`grpc-status` 非 0 如 `14 UNAVAILABLE`、`4 DEADLINE_EXCEEDED` 指示断流或超时）；异常强信号是 `/pushC2Services.PushC2/` 路径出现在**外部非容器网段来源**或公网接口上。注意：① `pushC2GRPC.proto` 中的方法名字符串只存在于容器/Mythic 后端二进制或 Python 包内，不在被控 agent 上（[检测映射](../../开源C2框架架构/检测映射.md) 第 73 行），因此不能靠在被控机扫 `StartPushC2Streaming` 找 agent；② `Message`/`Base64Message` 是 protobuf `bytes` 字段，TLS 加密后抓包不可见内容，只能看帧长/时序；③ `TrackingID` 关联依赖应用日志或解密后的服务侧遥测。对应规则名与阈值**写卡时回填**。
- **RabbitMQ 事件与路由键审计**：AMQP（默认 TCP 5672）与 RabbitMQ 管理插件（如启用，仅绑回环/管理网）提供两类观测：流量侧看内部桥接上长连接 AMQP 会话与心跳帧；服务端侧看 RabbitMQ 连接/频道日志（`connection.open` 认证失败 `ACCESS_REFUSED`、vhost 访问拒绝）、管理 API `/api/connections`、`/api/channels` 的连接用户名、`vhost`、来源 IP 与状态，以及队列/路由拓扑。关键 routing key 与来源常量见 [constants.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/constants.go)：`mythic_exchange`/`mythic_topic_exchange`（第 6–7 行）、`pt_sync`/`c2_sync`（第 21、49 行，容器上线同步元数据）、`<name>_payload_build`（第 90、95 行注释前缀规则，构建下发）与 `pt_build_response`（第 25 行，构建回包）、`<c2>_c2_rpc_opsec_check`/`_config_check`/`_start_server`/`_stop_server`/`_get_ioc`（第 121–140 行）、`mythic_rpc_callback_create`（第 192 行）、`mythic_rpc_handle_agent_message_json`（第 248 行，非 PushC2 的 agent 消息投递入口）、`mythic_rpc_c2_update_status`（第 244 行）。防守关联：先出现 `<c2>_c2_rpc_opsec_check` → `_config_check`（非 P2P 且未运行时还有 `_start_server`）→ `<payload>_payload_build` → `pt_build_response` 的短时序列，是 Mythic payload 构建的标准内部链路特征；若队列积压或 RPC 超过 `RPC_TIMEOUT = 10s`（第 12 行）仍无回包，重点核对 `ContainerRunning` 与实际容器网络解析。对应规则名与阈值**写卡时回填**。
- **回调参数落库与 `C2profile`/`Payloadtype` 状态核对**：有 PostgreSQL 只读权限时可直接做审计查询（只读 SELECT，不改库）：
  - `c2profile` 表：核对 `name`、`running`、`container_running`、`author`、`is_p2p`、`is_server_routed`、`semver`、`deleted`（对应 `C2profile.go:9–18`）。例如运行态不一致可用 `SELECT name, running, container_running, is_p2p, is_server_routed FROM c2profile WHERE deleted = false;` 找出 `container_running=true AND running=false` 的非 P2P profile，或 `running=true AND container_running=false` 的异常残留标志。
  - `payloadtype` 表：核对 `name`、`wrapper`、`supported_os`、`supported_c2`、`c2_parameter_deviations`、`mythic_encrypts`、`semver`、`container_running`（`Payloadtype.go:11–15, 16, 30, 33–34`），检查 `wrapper` 与预期构建方式是否一致、`c2_parameter_deviations` 是否包含未在 `supported_c2` 内的键。
  - 参数实例与 crypto：`c2profileparameters` / `c2profileparametersinstance` 中 `crypto_type=true` 的参数值决定会话加密（`util_agent_message.go:858-884`）；核对 `callback` 表的 `agent_callback_id`、`init_callback`、`last_checkin`、`ip`、`external_ip`、`crypto_type`、`sleep_info`、`active`（`Callback.go:12-19, 25, 33, 40`），其中 `sleep_info` 与 `last_checkin` 间隔反映**实际生效**的 `callback_interval`/`callback_jitter`（而不只是 profile 默认值），`external_ip` 来自 `PushC2` 的 `RemoteIP` 或直连对端地址（`util_agent_message_actions_checkin.go:71-73`）。
  - 构建与任务状态机：`payload` 表的 `build_phase`、`build_message`、`build_stdout`、`build_stderr`、`payload_type_semver`（`Payload.go:22–26, 37`）与 `payload_build_step` 模板/实例表（`send_pt_payload_build.go:232-260`）记录每步构建输出；`task` 表存在 `opsec_pre`/`submitted`/`processing`/`completed`/`error` 状态迁移，以及 OPSEC 拦截字段（`opsec_pre_blocked`/`opsec_post_blocked`，[开源 C2 框架架构检测映射](../../开源C2框架架构/检测映射.md) 第 43–47 行）——拦截记录早于实际执行，代表「下发意图被自查拦下」，价值很高。进程内 `EventingChannel` 事件（如 `TriggerPayloadBuildStart`、`TriggerPayloadBuildFinish`、`TriggerTaskCreate`、`TriggerTaskStart`）也可由服务端日志/事件导出观测（`send_pt_payload_build.go:328-337`）。若临时开启 `DebugAgentMessage`，操作频道会收到原始 base64 与解析后 JSON（`util_agent_message.go:559-595`），审计价值高但含敏感内容，须按高敏日志保管并事后关闭。
- **对外 HTTP(S) 流量形态与 ATT&CK T1071.001（被控机与网络边界的主战场）**：外部流量完全取决于 C2 profile 容器实现与所选参数，Mythic 框架**没有固定 URI 或固定请求头**（[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 261 行；[开源 C2 框架架构检测映射](../../开源C2框架架构/检测映射.md) 第 88 行明确「不建议基于框架名写 Suricata 规则，应按具体 C2 profile 写」）。应按目标 profile 的九键/实际参数展开观测：
  - **端点与节律**：目的主机/端口由 `callback_host`+`callback_port`（经重定向器时为重定向器地址）决定；GET 路径与 POST 路径分别对应 `get_uri`、`post_uri`；时间间隔围绕 `callback_interval` 叠加 `callback_jitter` 抖动（具体抖动上下限算法由 profile 容器/agent 代码决定，抓包统计间隔均值与方差并与参数值对照，不套死对称公式）。`callback` 表 `sleep_info`/`last_checkin` 可与 Zeek `conn.log`/`http.log` 的时间间隔交叉验证。
  - **头、编码与加密分层**：`user_agent` 与 `headers` 决定可见 UA 与自定义头（若 `headers` 值含 `Authorization`/`Cookie` 令牌，日志与抓包归档须按 D02 4.3 脱敏）；`callback_encryption_type` 为 `aes256_hmac` 时 Mythic 层先做 AES-256-HMAC 加密再编码（`util_agent_message.go:163`），未启用 TLS 时 Web 日志看到的可能只是高熵 base64 串与高熵响应体；为 `none`/`""` 时 `IterateAndAct` 原样返回明文 JSON（第 176–179 行，[检测映射](../../开源C2框架架构/检测映射.md) 第 96 行亦指出 Mythic 可不加密），明文 JSON 中的 `action`（如 `checkin`/`get_tasking`/`post_response`）与 UUID 字段在 HTTP body/参数位置直接可见。外层若走 HTTPS/TLS，则还需 TLS 终止或端点遥测才能看到 URI/头，网络侧退化为 SNI（若未开 ECH）、自签测试 CA/证书字段、JA3/JA4 握手特征与包长/周期（[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 57–70 行）。
  - **空轮询与尺寸节律**：库内 [检测映射](../../开源C2框架架构/检测映射.md) 第 57 行指出 Mythic `get_tasking` 无任务时返回空 `tasks` 数组（对比 Empire 空任务不回包、Havoc 返回显式 `NOJOB`），加上长周期近似固定节律与少量小包往返，是识别 HTTP 轮询型 profile 的行为信号，优于匹配单一 URI。若 agent 使用自定义二进制格式并由翻译容器转换（`translationContainerGRPC.proto:9-11`），被控机侧报文结构更无固定形态，需先确认 `TranslationContainerName` 与翻译规则。
  - **关联落盘与进程侧证据**：若部署/测试链涉及被控测试机下载或执行测试 payload，Windows 测试机侧用 Sysmon EID 11（`FileCreate`）看落盘文件、EID 3（`NetworkConnect`）看发起回连的进程与目的 `<C2_PORT>`、EID 22（`DnsQuery`）看域名解析（纯 `127.0.0.1` IP 直连时无 DNS 查询；出现外部 DNS 说明越出了靶场配置），并用 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 9–10 行的 Suricata `http.uri`/`http.user_agent`/`tls.sni`/`tls.cert_subject` 与 Zeek `http.log`/`ssl.log`/`conn.log` 串起完整证据链。若流量经重定向器或反向代理转发到 profile 容器，`RemoteIP`/`X-Forwarded-For` 信任设置会影响落库 IP 的真实性——需核对 profile 容器是否正确处理转发头，避免把代理 IP 当真实对端 IP。
  - **P2P / 服务端路由 profile 的差异**：`IsP2p=true` 的链路不产生从被控子节点直达公网 profile 监听器的 HTTP 轮询，子节点流量封装在父 agent 的 `delegates` 消息里经父通道进出（`util_create_task.go:124` 的 `callbackGraph.GetBFSPath` 委托路径与 `util_agent_message.go:477-485` 的 callback graph 更新），网络侧只能看到父节点的外联流量；防守方应结合 `callback` 图/边关系、profile 的 `IsP2p`/`IsServerRouted` 标志与内部 RPC 日志识别这种「外网连接很少但任务仍在流动」的形态。ATT&CK 主回填 **T1071.001**（Web 协议承载的应用层 C2，尤其 HTTP/HTTPS profile 与网页形态参数）；若使用非 Web 自定义协议或原始 TCP/UDP 传输，应按实际 profile 另核对 ATT&CK `T1095`（Non-Application Layer Protocol）或 `T1071` 其他子技术，不强行套 `T1071.001`。本卡专属规则名、阈值与误报面验证**写卡时回填**。

## 清理与回滚

以下命令面向 Linux 隔离靶机管理员，按实际操作过的范围选用；**不要在生产或多人共用 Mythic 实例上直接运行带 `down -v`、`volume rm` 或删库 SQL 的命令**。

- **关闭本次渲染/临时实验容器（只限专用 Compose 项目）**：如果管理员在渲染目录实际执行过 `docker compose up`，在对应渲染子目录内以专用项目名执行 `docker compose -p cskf-mythic-lab down`（去掉 `-v`，避免误删卷）；再运行 `docker ps -a --filter name=cskf-lab` 与 `docker network ls` 确认容器 `cskf-lab-mythic-payloadtype`、`cskf-lab-mythic-c2profile` 和自建测试网络已移除。**严禁**对挂载了 Mythic 共享 PostgreSQL/RabbitMQ 数据卷的 Compose 项目执行 `docker compose down -v` 或 `docker volume prune`；如确需删除某个自建卷，先用 `docker volume ls` 与 `docker volume inspect <卷名>` 核对挂载来源只限临时测试卷。
- **清理含口令的临时文件与脚本编译产物**：删除 `--render-dir` 生成的整个临时目录（特别是两份 `rabbitmq_config.json`，其中存有注入的 `password`）、临时 `cskf.json`、重定向的 `stderr` JSONL 日志文件、`--params-json`/`--manifest-json` 测试副本，以及运行 `python -m py_compile` 产生的 `__pycache__/` 和 `.pyc`（例如在渲染临时目录执行 `rm -rf ./__pycache__` 前用 `pwd` 核对当前路径）。`write_bundle` 本身从不删除目录内其他文件，所以即使忘了删临时目录外的手改文件，也不会被脚本自动清除。普通删除对写时复制文件系统不等于安全擦除，实验口令在结束后仍应作废轮换。
- **恢复已接入真实隔离 Mythic 的配置（若做过集成测试）**：先在 Mythic UI/API 中通过支持的启停接口停止测试 C2 profile（对应内部 `c2_rpc_stop_server`），确认 `c2profile.running` 变为 `false` 后再停止/移除对应容器；在 Mythic 容器管理页卸载或移除测试 payload type / C2 profile 安装（让其清理对应容器与元数据），不要绕过应用直接对共享库执行 `DELETE FROM payloadtype/c2profile`（会产生外键孤儿引用如 `payload.payload_type_id`、`task` 外键）。若是专用一次性靶机，最干净的回滚方式是关机恢复到实验前虚拟机快照，一次性还原 PostgreSQL、RabbitMQ vhost/用户权限与容器层状态。
- **吊销测试 RabbitMQ 凭据与清理 vhost（仅限本次专门创建的测试用户/vhost）**：先备份列表 `rabbitmqctl list_users`、`rabbitmqctl list_vhosts` 并确认无其他服务共用，再删除本次创建的测试用户与专用测试 vhost（例如仅当 `mythic_lab` 与 `/mythic` 是本次实验专门创建、无其他使用者时执行 `rabbitmqctl delete_user mythic_lab` 和 `rabbitmqctl delete_vhost /mythic`）；若复用了现有用户则改用 `rabbitmqctl change_password <用户> <新口令>` 轮换并同步更新 Mythic 主配置，避免直接删用户导致后端断连。复验：再次运行 `rabbitmqctl list_users`/`list_vhosts`，确认目标条目已消失且无其他容器尝试重连。
- **核对端口、网络与进程回滚**：在靶机执行 `ss -ltnp`（或 `netstat -ltnp`）确认 `<C2_PORT>`（如 `8443`）不再有任何回环或全网卡监听；若曾手工添加防火墙放行规则、临时路由或 `socat`/`nginx` 端口转发，按实验前备份逐条删除并复验规则表与实验前一致。
- **清理环境变量与采集副本**：在当前 shell 执行 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_C2_PORT CSKF_MYTHIC_HOST CSKF_RABBITMQ_PASSWORD CSKF_CALLBACK_HOST CSKF_HEADERS`（PowerShell 靶场用 `Remove-Item Env:CSKF_*`）；若手工生成过自签测试 CA/服务端证书与私钥，删除测试私钥目录并清除靶机临时信任库中导入的自签测试 CA；若曾开启 Mythic `DebugAgentMessage` 或临时调试日志，恢复原配置值并清理含 base64 消息/密钥输出的服务端日志与抓包文件（PCAP、`work/` 暂存目录），复验 `env | grep '^CSKF_'` 无输出（`grep` 退出 1 即无匹配）。保留正式交付物仅限本 Markdown 卡文件。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：卡头七字段、代码单元分段与注释、占位符四层注入、JSON Lines 字段、退出码 0–4 与短码。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-93 需求行（调用链、前提与占位符、检测观测）。本次按任务限制只写目标卡文件，未运行 git、未修改清单与 README。
- [开源 C2 框架架构：机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md)：第 4.3 节（第 219–225 行，payload 构建异步流水线、构建步骤表、OPSEC/Config 检查与回调创建两条路径）与第 5.3 节（第 257–261 行，C2 profile 容器、`C2profile`/`Payloadtype` 字段、`PushC2` 方法与消息、框架不固定头/URI 的判据）。
- [开源 C2 框架架构：检测映射](../../开源C2框架架构/检测映射.md)：第 1 节（第 14–17 行）、第 2.4 节（第 41–47 行）、第 2.5 节（第 53–57 行）、第 3.1–3.3 节（第 73、80、88 行）与第 4 节（第 94–99 行）。
- [拆解注释：Profile 与模块机制](../../开源C2框架架构/拆解注释/Profile与模块机制.md)：第 4 节（第 65–71 行，`C2profile` 元数据、`SupportedC2`/`C2ParameterDeviations`、`PushC2MessageFromAgent` 字段与 `OuterUUID` 作用、翻译容器作用）。
- [上游原文 README](../../开源C2框架架构/上游原文/README.md) 与 [来源说明：开源 C2 框架架构](../../../../参考资料/来源说明/红队与对抗/开源C2框架架构.md)：固定提交、取得日期 2026-12-20、许可、SHA-256 清单校验情况，以及未归档 C2 profile/payload 容器实现的范围声明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（第 9–10 行 T1071.001 映射）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Suricata 流量检测 README](../../../../检测响应/Suricata流量检测/README.md)：检测观测字段、隔离与停止条件对照。
- 相邻代码卡参考格式：[Ability与payload配置.md](../profile/Ability与payload配置.md)（R-C2X-89 配置卡结构、卡片专有占位符声明方式）与 [C2Profile配置块.md](../sliver/C2Profile配置块.md)（R-C2X-78 配置卡校验与状态回退写法）。

### 上游归档源码与配置（静态阅读，固定提交 `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`，`VERSION` 3.4.36，取得日期 2026-12-20）

以下路径均位于 `知识库/网络流量/控制通道与远程任务/开源C2框架架构/上游原文/Mythic/`，与 [SHA256SUMS.txt](../../开源C2框架架构/上游原文/SHA256SUMS.txt) 登记值对应：

| 库内相对路径 | 核对内容与行号 | 登记 SHA-256（前 16 位） | 许可与版权 |
| --- | --- | --- | --- |
| [VERSION](../../开源C2框架架构/上游原文/Mythic/VERSION) | 内容 `3.4.36`（第 1 行） | `18254dbdd90508…` | BSD-3-Clause，Copyright (c) 2018 Cody Thomas |
| [C2profile.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/C2profile.go) | 第 7–20 行：`Name`(9)、`Running`(12)、`ContainerRunning`(13)、`Author`(14)、`IsP2p`(15)、`IsServerRouted`(16)、`Deleted`(17)、`SemVer`(18) | `e5015f148e74c67…` | 同上 |
| [Payloadtype.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/Payloadtype.go) | 第 8–38 行：`Name`(10)、`MythicEncrypts`(11)、`FileExtension`(13)、`Wrapper`(14)、`SupportedOs`(15)、`ContainerRunning`(16)、`MessageFormat`(25)、`SemVer`(30)、`SupportsMultipleC2InBuild`(31)、`C2ParameterDeviations`(33)、`SupportedC2`(34)、`SupportedWrapping`(36) | `a558140b122804f…` | 同上 |
| [Payload.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/Payload.go) | 第 22–26、37 行：`BuildContainer`/`BuildPhase`/`BuildMessage`/`BuildStderr`/`BuildStdout` 与 `PayloadTypeSemver` | 以库内 SHA256SUMS.txt 为准 | 同上 |
| [Callback.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/database/structs/Callback.go) | 第 12–19、25、33–35、40 行：`AgentCallbackID`/`InitCallback`/`LastCheckin`/`ExternalIp`、`Active`、`CryptoType`/`DecKey`/`EncKey`、`SleepInfo` | 以库内 SHA256SUMS.txt 为准 | 同上 |
| [pushC2GRPC.proto](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/grpc/services/pushC2GRPC.proto) | 第 1–3 行（syntax/go_package/package `pushC2Services`）、第 6–10 行（`PushC2` 两个双向流 RPC）、第 14–18 行注释（`C2ProfileName` 必填、`Message`/`Base64Message` 互斥等）、第 19–27 行（`PushC2MessageFromAgent` 1–7 号字段）、第 31–36 行（`PushC2MessageFromMythic` 1–4 号字段） | `3252e4e5329db6f…` | 同上；第 10 段 `REFERENCE_PUSH_PROTO` 为其去注释等价整理并保留来源归属 |
| [translationContainerGRPC.proto](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/grpc/services/translationContainerGRPC.proto) | 第 6–11 行：`TranslationContainer` 三个流式方法与方向 | 以库内 SHA256SUMS.txt 为准 | 同上 |
| [constants.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/constants.go) | 第 6–13 行（exchange、`RETRY_CONNECT_DELAY` 5s、`CHECK_CONTAINER_STATUS_DELAY` 10s、`RPC_TIMEOUT` 10s、`TASK_STATUS_CONTAINER_DOWN`）、第 21–54 行（`pt_sync`/`pt_build_response`/`c2_sync` 等）、第 87–115 行（`<containerName>_` 前缀注释与 `payload_build` 等）、第 120–159 行（`<c2>_` 前缀注释、`c2_rpc_*` 与翻译 RPC 路由键）、第 192、244、248 行（回调创建、C2 状态更新、agent 消息 RPC 路由键） | `8ffe75c6f34051b…` | 同上 |
| [send_pt_payload_build.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/send_pt_payload_build.go) | 第 17、21–24、40–63、72–74 行（`RegisterNewPayload` 查库、Wrapper/C2/UUID/OS 硬校验、UUID 生成）；第 232–260 行（`registerPayloadBuildSteps`）；第 263–374 行（`SendPayloadBuildMessage` 的 OPSEC/Config 检查、第 282/295 行注释掉的 `checksPassed=false`、非 P2P `Running` 检查与 `autoStartC2Profile`、发送构建消息与 `BuildMessage` 落库） | 以库内 SHA256SUMS.txt 为准 | 同上 |
| [util_agent_message.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message.go) | 第 163–186 行（`aes256_hmac` 与 `""`/`"none"` 分派）、第 559–595 行（`DebugAgentMessage` 日志）、第 597–619 行（Base64 Std/URL 解码与失败）、第 779 行（`IsP2P` 缓存）、第 858–884 行（`crypto_type=true` SQL 与 `CryptoType="none"` 回退） | 以库内 SHA256SUMS.txt 为准 | 同上 |
| [util_agent_message_actions_checkin.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_agent_message_actions_checkin.go) | 第 33、59–75、81–88 行：`handleAgentMessageCheckin`、`C2ProfileName` 赋值、`ExternalIP` 回填、`MythicRPCCallbackCreate` 与 `id`/`status` 响应 | 以库内 SHA256SUMS.txt 为准 | 同上 |
| [util_create_task.go](../../开源C2框架架构/上游原文/Mythic/mythic-docker/src/rabbitmq/util_create_task.go) | 第 103–109 行（`CheckClientConnected` 与 `sendMessageToDirectPushC2`）、第 124–156 行（`callbackGraph.GetBFSPath`、`GetPushC2ClientInfo`、带 `TrackingID` 的 `PushC2MessageFromMythic` 投递与 `GetChannelTimeout`） | 以库内 SHA256SUMS.txt 为准 | 同上 |

### 未在库内归档的公开参考（核对方式与限制）

| 参考对象 | 地址 | 用途与本次核对状态 | 许可 |
| --- | --- | --- | --- |
| Mythic 主仓库（its-a-feature/Mythic） | <https://github.com/its-a-feature/Mythic> | 固定提交 `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（`VERSION` 3.4.36，提交日期 2026-11-20）；本次以库内归档文件核对，未联网拉取 | BSD-3-Clause |
| 公开 HTTP C2 profile 参考仓库（MythicC2Profiles/http） | <https://github.com/MythicC2Profiles/http> | 用于读者按清单核对 `config.json` 中 `callback_host`/`callback_port`/`get_uri`/`post_uri`/`headers` 等键名与 `c2_code/` 实现。**本专题未归档该仓库，写卡时未在线固定其 commit**，因此卡内把九键与 `headers` 是否拆写列为「以所参照公开仓库固定 commit 核对」项；复制其源码前须阅读该仓库 `LICENSE` | 以该仓库固定 commit 的 LICENSE 为准（不在此预断） |
| Docker Compose Specification | <https://docs.docker.com/reference/compose-file/> | Compose v2 服务、端口绑定默认 `0.0.0.0`、`networks.internal` 与卷短语法参考；具体行为以本地 Docker Compose v2.20+ `docker compose config` 为准 | 官方文档条款以官网为准 |
| gRPC over HTTP/2 协议说明（grpc/grpc PROTOCOL-HTTP2.md） | <https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md> | `POST /<package>.<Service>/<Method>`、`content-type: application/grpc`、5 字节 Length-Prefixed-Message 与 trailers 背景；配合库内 `pushC2GRPC.proto` 核对 | 见 grpc 仓库许可（Apache-2.0） |
| MITRE ATT&CK：T1071.001 Application Layer Protocol: Web Protocols | <https://attack.mitre.org/techniques/T1071/001/> | ATT&CK 编号与名称回填（库内相关页面与检测映射见上） | CC BY-SA 4.0（编号与名称仅作标注引用） |

### 许可

本卡说明文字、表格与所附 Python 3.11 辅助脚本 `mythic_container_check.py`（含卡内新生成的隔离教学模板）均为项目原创内容，采用 MIT 许可。第 10 段 `REFERENCE_PUSH_PROTO` 与文中引用的 Mythic 字段、路由键及代码行为说明来自 its-a-feature/Mythic 固定提交，原项目采用 BSD-3-Clause（`Copyright (c) 2018, Cody Thomas`），再分发或衍生使用须保留版权与许可声明；本卡未复制任何未归档的第三方 payload type 或 C2 profile 容器实现代码。MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有（CC BY-SA 4.0 标注引用），Docker、gRPC、RabbitMQ、Python 与 Mythic 名称归各自权利人所有。卡内所有地址（`127.0.0.1`、`rabbitmq` 服务名）、域名后缀（`.test`）、口令示例说明、URI 与 `cskf-lab-*` 名称均为虚构隔离靶场值，不含真实 C2 地址、真实口令、令牌、密钥或真实载荷。

编写与静态核对日期：2026-12-23；库内 Mythic 上游源码归档取得日期：2026-12-20。





