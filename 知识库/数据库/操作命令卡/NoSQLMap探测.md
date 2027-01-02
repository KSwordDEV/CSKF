# NoSQLMap 自动化探测与结果核对（R-KALI-165）

- 服务：NoSQL 数据库（MongoDB、CouchDB）与使用 NoSQL 的 Web 应用 ｜ 端口：MongoDB 27017/tcp 与旧版 Web 管理 28017/tcp、CouchDB 5984/tcp、Web 应用 `<PORT>` ｜ 动作：匿名访问发现、Web 注入测试、数据库枚举与克隆 ｜ 工具：NoSQLMap 0.7（Python 2.6/2.7） ｜ 适用系统与版本：Kali Rolling 当前无 `nosqlmap` 包（pkg.kali.org 返回 404）；上游 `codingo/NoSQLMap` master 提交 `5a6dc7a047`（2026-02-20），setup 版本 0.7 ｜ 前提：仅限书面授权与隔离靶场；需 Python 2.7 与旧版 `pymongo 2.7.2`、`httplib2 0.19.0`、`requests<2.28` 等依赖；克隆数据库需本地 MongoDB；Python 2 已停止维护，建议在一次性容器内运行 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<URI>`、`<PARAM_INDEX>`、`<INJECT_SIZE>`、`<INJECT_FORMAT>`、`<LOCAL_IP>`、`<LPORT>`、`<NOSQLMAP_DIR>` ｜ 证据状态：文档核对

## 可用性与固定版本

`command -v nosqlmap NoSQLMap`
条件：首次使用或换机时先确认工具是否存在；当前 Kali 不提供该包，命令无输出属预期。
作用：检查 PATH 中是否有小写 `nosqlmap` 或 setup 声明的 `NoSQLMap` 入口；两者都不存在时需按源码方式自取，不能按 `apt install nosqlmap` 假设可用。
`git clone https://github.com/codingo/NoSQLMap.git <NOSQLMAP_DIR>`
条件：在隔离靶场或一次性容器内获取源码时使用；克隆后不要直接在生产主机安装旧依赖。
作用：取得上游仓库；当前 master 为提交 `5a6dc7a047`（2026-02-20 合并），仓库自 2016 年 `0.5` 发布后未再发正式版，界面版本仍打印 `v0.7`。
`git -C <NOSQLMAP_DIR> checkout 5a6dc7a047`
条件：需要让命令、菜单与本文核对结果一致时使用。
作用：固定到本次核对提交，避免 master 后续变化导致参数或菜单不一致。
`python2 <NOSQLMAP_DIR>/nosqlmap.py --help`
条件：运行前核对 argparse 参数与本机依赖是否导入成功时使用。
作用：打印 `--attack`、`--platform`、`--victim`、`--dbPort`、`--myIP`、`--myPort`、`--webPort`、`--uri`、`--httpMethod`、`--https`、`--verb`、`--postData`、`--requestHeaders` 以及 `nsmweb` 模块参数；Python 3 会因 `print` 语句在导入阶段报 `SyntaxError`。
`python2 -c "import pymongo, httplib2, requests"`
条件：安装依赖后确认 Python 2 环境可导入核心库时使用。
作用：无输出即导入成功；`setup.py` 固定 `pymongo==2.7.2`、`httplib2==0.19.0`、`requests<2.28`，并列出 `CouchDB==1.0`、`ipcalc==1.1.3`、`pbkdf2==1.3` 与自引用 `NoSQLMap==0.7`，在 Python 3 或新 pip 下通常无法直接解析。

## 交互菜单

`python2 <NOSQLMAP_DIR>/nosqlmap.py`
条件：需要按向导逐步设置目标、URI 与注入参数时使用；需要可交互终端，非交互环境会在 `raw_input` 处读到 EOF。
作用：进入主菜单 `1-Set options`、`2-NoSQL DB Access Attacks`、`3-NoSQL Web App attacks`、`4-Scan for Anonymous MongoDB Access`、`5-Change Platform`、`x-Exit`；选项子菜单为 `1` 目标主机、`2` Web 端口（默认 80）、`3` App Path（自动补 `/`）、`4` HTTPS 开关、`5` 数据库端口（MongoDB 默认 27017、CouchDB 默认 5984）、`6` GET/POST、`7` 本地 Mongo/Shell IP、`8` shell 监听端口、`9` 详细输出、`0` 载入选项文件、`a` 载入 Burp 请求、`b` 保存选项、`h` 请求头、`x` 返回主菜单。
`python2 <NOSQLMAP_DIR>/nosqlmap.py --attack 3 --platform MongoDB`
条件：需要扫描一个网段或清单中的匿名 MongoDB 时使用；该模式仍会进入 `massScan` 的子菜单（子网、IP 文件、ping 开关），不是全自动。
作用：`--attack 3` 只选择扫描分支，`--platform` 决定 MongoDB/CouchDB；扫描结果会把命中主机写回 `victim`，但命令行模式不会把后续枚举流程自动跑完。

## CLI 模式

`python2 <NOSQLMAP_DIR>/nosqlmap.py --attack 2 --victim <TARGET_IP> --webPort <PORT> --uri "<URI>" --httpMethod GET --params <PARAM_INDEX> --injectSize <INJECT_SIZE> --injectFormat <INJECT_FORMAT> --doTimeAttack n`
条件：对授权 Web 应用的指定参数做 GET 注入测试时使用；URI 必须包含参数名，`<PARAM_INDEX>` 是逗号分隔参数列表中的序号。
作用：`--attack 2` 进入 `Web App Attacks (GET)`，`--params` 选择注入参数，`--injectSize` 指定 payload 长度，`--injectFormat` 取 `1` 字母数字、`2` 仅字母、`3` 仅数字、`4` 邮箱格式，`--doTimeAttack y/n` 控制是否做时间盲注测试；`--savePath` 可把结果写入文件，`--requestHeaders` 用逗号分隔的 `名,值` 列表补充请求头。
`python2 <NOSQLMAP_DIR>/nosqlmap.py --attack 1 --victim <TARGET_IP> --dbPort 27017 --myIP <LOCAL_IP> --myPort <LPORT>`
条件：直接对 MongoDB 管理端口做未授权/弱认证检查，并准备把数据库克隆到本地时使用；`<LOCAL_IP>` 必须是探测主机可达地址。
作用：`--attack 1` 进入 `DB Access attacks (MongoDB)`，先探测是否需要认证，再提供 `1` 版本与平台、`2` 数据库/集合/用户枚举、`3` GridFS 检查、`4` 克隆数据库、`5` Mongo <2.2.4 的 Metasploit 模块（源码调用 `msfcli`，现代 Metasploit 已不提供该命令）、`6` 返回；克隆依赖 `--myIP` 与本地 MongoDB，`--myPort` 是 shell 监听端口。
`docker build -t nosqlmap <NOSQLMAP_DIR>`
条件：不想在本机安装 Python 2 与旧依赖时使用；构建上下文必须是仓库根目录。
作用：按仓库 `Dockerfile` 构建隔离镜像；也可用仓库内的 `docker-compose run --remove-orphans nosqlmap ...` 复用同一组参数，容器内路径与本地 `<NOSQLMAP_DIR>` 不同。

## 预期输出与失败分支

- 数据库分支的典型输出：`Checking to see if credentials are needed...`、`Successful access with no credentials!` 或 `Login required!`；旧版 MongoDB 还会检查 `http://<TARGET_IP>:28017` 并在开放时打印 `MongoDB web management open at ... No authentication required!`、`REST interface enabled!` 与数据库列表。
- Web 分支的典型输出：`Web App Attacks (GET)`、`Checking to see if site at ... is up...`、`App is up! Got response length of ...`，随后按 `Test 1`… 打印注入类别；`No URI parameters provided for GET request...Check your options.` 表示 URI 未带参数。
- Python 3 直接运行会报 `SyntaxError: Missing parentheses in call to 'print'`；Python 2.7 缺少 `pymongo`/`httplib2` 时在导入阶段报 `ImportError`，应先按 `setup.py` 的固定版本建隔离环境。
- `--attack 2` 缺少 `--victim` 或 `--uri` 时没有参数校验，通常以 traceback 结束；`--attack 1` 缺少 `--myIP` 时克隆分支无法连接本地库。`--dbPort` 的 argparse 帮助写成 "Set shell listener port"，实际赋给数据库端口，按代码语义使用。
- `setup.py` 的 console 入口写成 `NoSQLMap = nosqlmap:main`，但 `main(args)` 需要一个参数，按源码调用链该入口会因缺少参数失败；应使用 `python2 nosqlmap.py`，不要依赖 `nosqlmap`/`NoSQLMap` 命令。
- Kali 当前没有 `nosqlmap` 包，PyPI 也没有同名发行版（`NoSQLMap`/`nosqlmap` 均 404），`apt install nosqlmap` 或 `pip install nosqlmap` 不能作为前提；NoSQLMap 只维护 MongoDB/CouchDB，Redis/Cassandra 仍在 README 的“计划支持”中。
- 菜单 `5` 调用 `msfcli exploit/linux/misc/mongod_native_helper`，该命令在现代 Metasploit 已被移除，通常失败；`0`/`a` 载入选项文件时格式不符会打印 I/O 错误并返回菜单。

## 对应检测观测

- Web 侧：NoSQLMap 用 `urllib2` 发请求，未设置自定义 User-Agent 时默认为 `Python-urllib/2.7`；同一 URI 参数在短时间内出现多组 `$ne`、`$gt`、`$where`、`$regex` 类 payload 与响应长度对比请求，可作为注入扫描特征；设置 `--requestHeaders` 后 UA 会被覆盖，需结合 URI 与参数变化判断。
- 数据库侧：对 27017/tcp 的连接与 `server_info`（`isMaster`/`buildInfo`）、`listDatabases`、`system.namespaces`/`system.users` 与 GridFS 等元数据查询；对 28017/tcp 的 HTTP 管理与 `/listDatabases?text=1` 请求；克隆分支会从目标读取集合并向 `<LOCAL_IP>` 的本地 MongoDB 写入。
- 主机侧：`python2 .../nosqlmap.py` 进程与参数、Python 2 解释器、Docker 容器创建；Linux auditd `execve`、Sysmon for Linux 或 EDR 可记录，克隆与导出会带来额外的磁盘与网络写入。
- ATT&CK：面向公网应用的注入利用对应 T1190（Exploit Public-Facing Application），NoSQL 服务与端口发现对应 T1046（Network Service Discovery）。检测规则与日志字段映射见 [网络检测与协议日志检测映射](../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)，MongoDB 连接与查询背景见 [MongoDB连接](MongoDB连接.md)，NoSQL 注入机制见 [NoSQL 查询](../../Web安全/NoSQL查询/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`，未安装或运行 NoSQLMap，未对任何 NoSQL 服务发起扫描或注入。
- NoSQLMap：`codingo/NoSQLMap`，master 提交 `5a6dc7a047`（2026-02-20），`setup.py` 版本 0.7、GPLv3，<https://github.com/codingo/NoSQLMap>；按 `README.md`、`nosqlmap.py`（主菜单、选项子菜单、argparse 参数）、`nsmweb.py`（`args()` 的注入参数与测试输出）、`nsmmongo.py`（认证探测、28017 管理面、枚举/克隆菜单）、`nsmscan.py`（扫描子菜单）、`setup.py`（依赖与 console 入口）核对；取得 2026-12-31 UTC。
- 可用性：Kali 包页 `pkg.kali.org/pkg/nosqlmap` 返回 404；PyPI `NoSQLMap` 与 `nosqlmap` 均返回 404（同日核对）；仓库最后一次正式 release 为 2016-01-11 的 `0.5`，代码内版本为 0.7。
- Python 2.7 已于 2020-01-01 停止支持；`pymongo 2.7.2`、`httplib2 0.19.0`、`requests<2.28` 均为旧版本约束，仅在一次性隔离环境使用。
- 适用条件：仅限授权的隔离靶场与自建 MongoDB/CouchDB；命令与菜单来自固定提交的源码与 README，未在 Kali 实机复跑。
