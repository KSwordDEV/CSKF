# sqlmap 文件读取与命令能力核查（R-WEB-28）

- 服务：HTTP/Web 应用 ｜ 端口：`<PORT>` ｜ 动作：核查数据库账户权限、文件读写与操作系统命令能力 ｜ 工具：`sqlmap` ｜ 适用系统与版本：sqlmap 1.10.10#stable（Linux） ｜ 前提：获得授权；已确认 SQL 注入；数据库账户与扩展/服务配置允许相应能力 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<LOCAL_FILE>`、`<REMOTE_PATH>` ｜ 证据状态：靶场实测

## 权限确认与本地分支

`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --level=1 --risk=1 --is-dba`
条件：需要先确认当前数据库账户是否具备 DBA 级权限时使用。
作用：`--is-dba` 输出当前用户是否为 DBA；不同后端含义不同，SQLite 上提示当前用户拥有全部权限，但不等同于能读取文件或执行系统命令。
`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --level=1 --risk=1 --file-read=/etc/hostname`
条件：数据库账户具备文件读取能力、目标后端支持文件函数且已获得授权时使用。
作用：尝试读取指定文件；在 SQLite 且缺少 `fileio` 扩展 `readfile` 时会直接报能力不可用，不能据此判断其他后端也不可读。

## 文件写入与系统命令能力

`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --level=1 --risk=1 --file-write=<LOCAL_FILE> --file-dest=<REMOTE_PATH>`
条件：已验证可写目标路径且数据库账户、目录权限、后端文件函数或扩展满足条件时使用。
作用：将本地文件写入目标路径；在 SQLite 缺少 `fileio` 扩展 `writefile` 时报告不可写，实际测试不应把命令发出后的失败输出当作“已写入”。
`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --level=1 --risk=1 --os-cmd=id`
条件：仅在明确授权且后端具备操作系统命令执行条件（如 MSSQL `xp_cmdshell`、MySQL UDF 等）时使用。
作用：尝试执行单条系统命令；SQLite 后端会提示无法执行命令，应先根据 DBMS 与权限条件筛选后端，再决定是否继续。
`sqlmap -u "http://<TARGET_IP>:<PORT>/sqli?id=1" --batch --level=1 --risk=1 --os-shell`
条件：已确认命令执行能力并获得交互式授权的受控场景使用；不要对生产目标无范围尝试。
作用：获取交互式命令会话；会话、输出与退出命令都要保存到测试记录，并优先使用单条 `--os-cmd` 降低噪声。

## 预期输出与失败分支

- `--is-dba` 在本地 SQLite 靶场输出 `current user is DBA: True`，并伴随 SQLite 当前用户拥有全部权限的提示；这只说明数据库层账户权限，不等于文件系统或命令执行已可用。
- `--file-read` 在缺少 `fileio` 的 SQLite 靶场出现 `on SQLite it is not possible to read files without the 'fileio' extension function 'readfile' being available`；`--file-write` 对应 `writefile` 缺失；`--os-cmd` 出现 `on SQLite it is not possible to execute commands`。
- MySQL 的 `--file-read`/`--file-write` 依赖 `FILE` 权限、`secure_file_priv` 与路径权限；MSSQL 的 `--os-shell` 依赖 `xp_cmdshell` 或等价扩展；PostgreSQL 的命令能力与数据库角色、扩展和后端版本相关，均需单独核实。
- 常见失败原因包括 DBMS 不匹配、目标权限不足、文件路径不存在、扩展未启用、网络文件路径不可达和命令被安全软件拦截；失败分支没有能力证据时不要升级为已利用结论。

## 对应检测观测

- 目标 Web 日志会出现针对 `--is-dba`、`--file-read`、`--file-write`、`--os-cmd` 的探测请求与重复注入载荷；数据库审计或错误日志会记录函数调用、权限错误、文件函数失败和命令执行错误。
- 文件读取可能表现为响应中的文件内容或时间差/布尔差异；文件写入可能留下目标路径文件与时间戳；命令执行会在系统进程日志、EDR 和父子进程链中留下子进程。
- 操作系统的文件审计、容器运行时日志和数据库扩展加载记录可作为交叉证据；不要用未验证的本地 SQLite 能力结论推断其他数据库后端。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 sqlmap 1.10.10#stable 的 SQLite 注入端点实测权限检查、文件读取、文件写入和命令执行失败分支，参数以 `sqlmap -hh` 为准；sqlmap 为 GPLv2 许可（以项目仓库为准）。
