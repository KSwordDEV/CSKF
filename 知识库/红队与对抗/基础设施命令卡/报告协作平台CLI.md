# 报告协作平台 CLI 与工作区操作（R-KALI-275）

服务：报告协作平台服务启动、工作区与报告导入操作（Faraday、Dradis CE；cherrytree/keepnote/magictree 仅 GUI 边界） ｜ 端口：Faraday 5985/tcp、Dradis CE 容器内 80/tcp（映射 `<HOST_PORT>`） ｜ 动作：在隔离环境启动自托管报告服务，创建工作区、导入工具报告并核对 API/结果 ｜ 工具：`faraday-manage`、`faraday-server`、`faraday-cli`、`curl`、`docker` ｜ 适用系统与版本：Linux；Faraday Community（`faraday-manage initdb`/`faraday-server`）、faraday-cli（pip 安装，含 `auth`/`workspace`/`tool report`）、Dradis CE Docker 镜像 `dradis/dradis-ce:latest` ｜ 前提：仅自有或书面授权环境与隔离网络；平台页面、工作区与导入报告可能含客户数据和凭据，限制访问、使用占位符口令并事后清理；不把真实报告上传到未授权第三方或公网服务 ｜ 占位符：`<FARADAY_HOST>`、`<USER>`、`<PASS>`、`<API_TOKEN>`、`<WORKSPACE>`、`<REPORT_FILE>`、`<HOST_PORT>` ｜ 证据状态：文档核对

## Faraday 服务启动与工作区

`faraday-manage initdb`
条件：首次在自有主机或隔离环境初始化 Faraday 社区版数据库时使用；仅作用于本机数据库，不访问外部目标。
作用：初始化 Faraday 数据库并输出初始管理员信息（以实际版本输出为准）；执行前确认数据库配置指向隔离实例，不要在已有生产库上重复初始化。
`faraday-server`
条件：需要在隔离环境前台启动 Faraday Web/API 服务（默认 `http://localhost:5985`）时使用；确认监听接口与防火墙只允许受控来源访问。
作用：启动 Faraday 服务，Web 与 API 共用 5985 端口；`Ctrl-C` 停止，也可由 systemd/Docker 托管。启动后用浏览器访问 `http://localhost:5985` 并使用管理员账号登录。
`faraday-cli auth`
条件：将本地 faraday-cli 连接到自托管 Faraday 服务并保存登录会话时使用；仅用隔离环境的测试账号与口令。
作用：交互式配置服务 URL、用户名与密码并保存会话；`faraday-cli auth list` 查看会话、`faraday-cli auth use` 切换（编号取自列表）、`faraday-cli status` 查看当前会话与服务器状态。
`faraday-cli workspace create <WORKSPACE>`
条件：为本次授权测试创建独立工作区时使用；默认创建后自动设为当前活动工作区，可用 `-d` 不自动选中。
作用：创建名为 `<WORKSPACE>` 的工作区；`faraday-cli workspace select <WORKSPACE>` 切换活动工作区，`faraday-cli workspace list` 查看主机、服务、漏洞统计与读写状态。

## 报告导入与工作区 API

`faraday-cli tool report -w <WORKSPACE> <REPORT_FILE>`
条件：已有授权测试生成的工具报告（如 Faraday 插件支持的 nmap/Burp XML 等）需导入指定工作区时使用；先确认报告不含无关客户数据与真实凭据。
作用：`tool report` 调用 Faraday 插件解析报告并导入 `-w` 指定工作区（省略 `-w` 时使用当前活动工作区）；`faraday-cli tool run` 可先运行受支持工具再导入其结果。
`curl -sS -u <USER>:<PASS> "http://<FARADAY_HOST>:5985/_api/v3/token"`
条件：需要在脚本中获取 Faraday API 令牌而不使用 faraday-cli 会话时使用；仅对隔离/自托管实例执行，凭据用占位符或环境变量传入。
作用：从 Faraday 服务获取当前用户令牌（OpenAPI 中 `/_api/v3/token`，全局 security 为 basicAuth）；返回值格式以本机版本/OpenAPI 为准，将令牌存入环境变量 `<API_TOKEN>`，不写入命令历史或仓库。
`curl -sS -H "Authorization: Token <API_TOKEN>" "http://<FARADAY_HOST>:5985/_api/v3/ws"`
条件：需要脚本化查看 Faraday 工作区列表时使用；只读请求，先确认目标为隔离实例且令牌有效。
作用：列出工作区（OpenAPI 中 `GET /_api/v3/ws`）；工作区创建、报告上传等接口为 `POST /_api/v3/ws`、`/_api/v3/ws/<WORKSPACE>/upload_report` 等，具体认证头与字段以本机 `/v3/swagger` 或官方 API 文档核对，版本不同可能要求 Basic/Token/JWT。

## Dradis CE 服务与 GUI/CLI 边界

`docker image pull dradis/dradis-ce:latest`
条件：在隔离主机准备 Dradis Community Edition 容器镜像时使用；确认镜像来源可信且主机网络/磁盘可用。
作用：拉取 Dradis CE 官方镜像；Dradis CE 为 Rails 架构的 Web 报告协作平台，需通过后续容器命令启动。
`docker run -it -p <HOST_PORT>:80 dradis/dradis-ce`
条件：在隔离主机临时启动 Dradis CE 进行授权报告协作测试时使用；`<HOST_PORT>` 映射到容器 80 端口，确认仅受控来源可访问。
作用：Dradis README 给出的启动方式；浏览器访问 `http://localhost:<HOST_PORT>` 使用 Web UI 处理项目、节点、证据与报告导入导出；CE 官方 README 没有独立报告导入导出子命令，本卡不编造 `dradis` CLI 参数。

## GUI 工具边界（cherrytree / keepnote / magictree）

- cherrytree、keepnote、magictree 是桌面 GUI 笔记或测试管理工具，官方文档以图形界面操作与文件导入导出为主；本卡不编造 CLI 命令。若要脚本化，先核对具体版本是否提供 CLI、插件或可解析文件格式，并在隔离环境处理导出文件。
- Dradis CE 的报告导入/导出通过 Web UI 或其官方 API/插件完成；其 README 只提供 Docker/源码启动入口，未列出独立 CLI 导入导出命令。

## 预期输出与失败分支

- `faraday-manage initdb` 依赖可用的 PostgreSQL 配置；数据库不可达、权限不足或已初始化时可能失败或提示已存在，先核对配置与备份，不要覆盖已有数据。初始管理员账号（README 示例用户名为 `faraday`，密码以安装输出为准）应立即改密。
- `faraday-server` 端口 5985 被占用、数据库未初始化或配置错误时启动失败；服务应只绑定受控接口，避免把管理面暴露到公网或不可信网段。
- `faraday-cli auth` 在 URL/凭据错误、TLS 证书异常或被拒绝时失败；会话文件中含登录令牌，按凭据保护；`workspace create` 遇同名工作区失败，`tool report` 遇未支持格式、报告损坏或工作区不存在时失败，先核对 `faraday-cli --help` 与已安装版本。
- Faraday API 令牌获取或 `/_api/v3/ws` 请求可能因认证方式（Basic/Token/JWT）、API 前缀或版本差异返回 401/403/404；以本机 `/v3/swagger` 或官方 API 文档为准，不要暴力尝试端点。未经授权不要对第三方 Faraday 实例发请求。
- `docker pull`/`docker run` 在镜像拉取受限、端口已占用或 Docker daemon 不可用时失败；容器启动后应按隔离规范配置网络与访问控制，测试结束停止并删除容器/临时数据。
- 导入的报告或工作区数据可能包含真实漏洞、客户信息与凭据；报告内容与导出文件按敏感数据脱敏、限制访问并清理，不提交到仓库或公开渠道。

## 判读要点

- Faraday 社区版由 `faraday-manage initdb`、`faraday-server`、Web UI 与 `faraday-cli`/API 组成；`faraday-cli` 是官方终端客户端，支持会话、工作区、主机/漏洞查询与工具报告导入，优先用 CLI 完成日常操作，脚本化 API 时再核对 OpenAPI 的认证与路径。
- Dradis CE 为 Web 报告协作平台，README 给出 Docker 启动方式 `dradis/dradis-ce`（容器 80 映射到宿主 3000 示例）；报告导入/导出在 Web UI 或官方 API/插件中完成，未发现独立 CLI 导入导出命令，因此本卡只记录已核对的服务启动命令。
- cherrytree/keepnote/magictree 为 GUI 工具，CLI 参数需按具体版本与官方文档确认；不能把 GUI 操作写成可复制的命令卡。
- 本卡涉及的是报告管理与工作区服务，不包含对目标扫描或漏洞利用操作；服务仅用于自有/授权测试数据，工作区、报告、令牌与容器数据均应最小化保存并在结束后清理。

## 对应检测观测

- 服务与端点审计：隔离主机上的 Faraday/Dradis 进程、Docker 容器与镜像、5985/80/映射端口监听、数据库连接、管理员登录与 API 访问日志；确认服务未暴露到非授权网络，`faraday-cli` 会话文件与 API 令牌按凭据保护。
- 数据审计：导入报告的工作区、主机/漏洞记录、导出文件与模板操作留痕；记录导入文件哈希、来源与操作者，报告导出和删除按流程审批；大批量导入或异常导出应结合授权窗口核查。
- 误报与边界：合法的报告协作平台本身是正常工作负载，不能仅凭服务运行或 API 调用判为攻击；需结合资产归属、授权记录、访问来源与数据敏感级别判断。离线导入报告不向目标发包。
- 清理与恢复：测试结束停止 `faraday-server`/容器、删除测试工作区与临时数据库/报告；保留必要的操作审计与证据哈希，避免客户数据残留。

## 相关

- [ROE核对.md](ROE核对.md)、[行动日志.md](行动日志.md)、[报告与复测.md](报告与复测.md)。
- [基础设施命令卡索引](README.md)、[红队与对抗总览](../README.md)。
- 命令卡格式与边界见 [数据契约](../../../项目文档/数据契约.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：Faraday README 与仓库（infobyte/faraday），<https://github.com/infobyte/faraday>；OpenAPI 文件 `faraday/openapi/faraday_swagger.json`；GPL-3.0；取得 2026-12-26；仅核对服务启动、端口与 API 路径，未复制代码。
- 来源：faraday-cli 文档与 README（infobyte/faraday-cli），<https://docs.faraday-cli.faradaysec.com/>、<https://github.com/infobyte/faraday-cli>；GPL-3.0；取得 2026-12-26；仅核对 `auth`/`workspace`/`tool report` 等用法，未复制代码。
- 来源：Dradis Framework Community Edition README（dradis/dradis-ce），<https://github.com/dradis/dradis-ce>；GPL-2.0；取得 2026-12-26；仅核对 Docker 启动方式与功能边界，未复制代码。
- 证据状态：文档核对；未在隔离环境启动 Faraday/Dradis 服务，未验证 GUI 工具或导入真实报告。
