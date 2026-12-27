# patator 与 crowbar（R-TOOL-04，含 R-KALI-064 补写）

- 服务：SSH / FTP / HTTP / RDP / SMB / MySQL 认证测试与 SSH 公钥认证 ｜ 端口：`<PORT>`（按目标服务） ｜ 动作：用 patator 做单/多字典口令测试与多模块探测，用 crowbar 测试 SSH 私钥与 RDP 口令，并处理 Python 3.14 forkserver 故障 ｜ 工具：`patator`、`crowbar`、`python3` ｜ 适用系统与版本：Linux；patator 1.1.0/1.1.x（Python 3.13+）、crowbar 0.4.x（Kali） ｜ 前提：目标授权；先确认服务端口与失败响应特征，合理设置线程数；rdp_login 依赖 xfreerdp，smb_login 依赖 impacket，mysql_login 依赖 mysqlclient ｜ 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<KEY>`、`<PATH>`、`<COOKIE>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-064 补写）

## patator 基本用法

`patator ssh_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1 -x ignore:mesg='Authentication failed.'`
条件：对 SSH 做单线程口令字典测试、需过滤预期失败响应时使用。
作用：模块名即协议；`password=FILE0` 从字典文件逐行读口令，`0=<PASSWORDS>` 给变量 FILE0 赋值；`--threads=1` 单线程；`-x ignore:mesg='...'` 忽略含该失败消息的响应，只保留命中。命中行含序号、耗时、结果、候选口令、编号与响应消息（banner）字段，末尾统计 `Hits/Done/Skip/Fail/Size`。
`patator ssh_login host=<HOST> port=<PORT> user=FILE1 1=<USERS> password=FILE0 0=<PASSWORDS> --threads=1 -x ignore:mesg='Authentication failed.'`
条件：需要同时用用户名字典和口令字典组合测试时使用；先核对 `<USERS>` 与 `<PASSWORDS>` 规模，避免笛卡尔积爆炸。
作用：`user=FILE1 1=<USERS>` 与 `password=FILE0 0=<PASSWORDS>` 分别绑定两个文件；`FILE0`/`FILE1` 的编号与 `0=`/`1=` 一一对应，默认按多组字典的笛卡尔积迭代，可用 `--groups` 改为同时迭代（pitchfork）；`--rate-limit` 可限速，`-t/--threads` 控制并发。
`patator ftp_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1`
条件：FTP 字典测试时使用。
作用：输出含响应码与消息，`530 ... Authentication failed.` 为失败、`230 ... Login successful.` 为命中，按响应码筛选即可。
`patator http_fuzz url=http://<HOST>:<PORT><PATH> method=POST body="username=<USER>&password=FILE0" 0=<PASSWORDS> --threads=1`
条件：对 HTTP 登录表单做字典测试时使用；先确认失败与成功响应是否可按长度区分。
作用：`http_fuzz` 用 `url`、`method`、`body` 描述请求，`body` 中以 `FILE0` 引用字典值；输出状态码与 `size:clen`（正文长度与内容长度）。若失败页为 `200 180:8`、成功页为 `200 189:16`（或失败 `401 190:8`、成功 `200 189:16`），按长度列区分命中。
`patator http_fuzz url=http://<HOST>:<PORT><PATH> method=POST header='Cookie: <COOKIE>' body="username=<USER>&password=FILE0" 0=<PASSWORDS> --threads=1 -x ignore:code=401`
条件：需要携带自定义请求头或会话 Cookie 测试受保护登录接口时使用；仅在授权测试账号与受控会话下进行，`<COOKIE>` 用测试会话值。
作用：`header='Name: value'` 添加自定义 HTTP 头，多条头可用换行分隔或用 `header=@` 后接头文件路径；`-x ignore:code=401` 忽略状态码 401 的失败响应，若失败页返回 200 则改用 `-x ignore:fgrep='错误提示'`；使用 `accept_cookie=1` 时不要再通过 `header` 传 Cookie，以免产生重复 Cookie 头。
`patator smb_login host=<HOST> port=445 user=FILE1 1=<USERS> password=FILE0 0=<PASSWORDS> --threads=1 -x ignore:fgrep='unknown user name or bad password'`
条件：对授权 SMB 服务做非域侧口令测试时使用；`smb_login` 依赖 impacket，默认端口为 139，走 445 时应显式写 `port=445`。
作用：`smb_login` 读取用户名/口令字典并尝试 SMB 登录，失败典型消息含 `unknown user name or bad password`（按目标实际返回调整过滤串）；`domain=` 可指定测试域，`password_hash` 可测 LM/NT 哈希。
`patator rdp_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1`
条件：对授权 RDP（NLA）做小规模口令验证时使用；`rdp_login` 依赖 xfreerdp，线程开大易触发账户锁定或连接限速，先单线程小字典。
作用：通过 xfreerdp 以 `/sec:nla`、`+auth-only` 做认证探测；默认端口 3389，输出含 xfreerdp 退出码与 `err:`/`exit:` 消息，成功判据需按本机 xfreerdp 版本实际输出核对；建议配合 `--rate-limit` 限制尝试频率。
`patator mysql_login host=<HOST> port=<PORT> user=FILE1 1=<USERS> password=FILE0 0=<PASSWORDS> --threads=1 -x ignore:fgrep='Access denied for user'`
条件：对授权 MySQL 服务做口令测试时使用；`mysql_login` 依赖 mysqlclient，默认端口 3306，`port=<PORT>` 按实际实例填写。
作用：`mysql_login` 连接并尝试认证，失败消息通常含 `Access denied for user`；成功时输出服务端版本信息；仅测试授权测试账号，避免触发生产锁定策略。

## Python 3.14 等环境的 forkserver 故障

`python3 -c "import multiprocessing; multiprocessing.set_start_method('fork', force=True); from patator.patator import cli; cli()" ssh_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS>`
条件：默认多进程启动方式为 `forkserver` 且 patator 子进程报 `FileNotFoundError` 时使用；否则直接运行对应模块（如 `patator ssh_login ...`）即可。
作用：先强制 `fork` 启动方式，再调用 patator 的 `cli()`，后面的参数与普通 patator 调用相同。默认方式报错时会出现 `File "/usr/lib/python3.14/multiprocessing/synchronize.py" ... FileNotFoundError: [Errno 2] No such file or directory` 并以 `... Hits/Done/Skip/Fail/Size: 0/0/0/0/1` 结束（`--threads=1` 同样失败），属子进程未启动而非口令错误。

## crowbar

`crowbar -b sshkey -s <HOST>/32 -p <PORT> -u <USER> -k <KEY>`
条件：用 SSH 私钥文件测试目标是否接受该公钥时使用；`-s` 必须是 CIDR 写法。
作用：`-b sshkey` 指定模式、`-s <HOST>/32` 指定单主机、`-p` 端口、`-u` 用户名、`-k` 待测私钥文件。命中输出 `SSH-SUCCESS: <HOST>:<PORT> - <USER>:<KEY>`，未命中输出 `No results found...`。`-s` 只写 IP 会报 `Invalid IP Address! Please use IP/CIDR notation ...`。
`crowbar -b rdp -s <HOST>/32 -p <PORT> -u <USER> -C <PASSWORDS>`
条件：对授权 RDP 目标用单用户名和口令字典测试时使用；`-b rdp` 支持 NLA，依赖 xfreerdp/freerdp2-x11；先确认测试账号不会被锁定。
作用：`-b rdp` 指定 RDP 模式、`-s <HOST>/32` 指定目标、`-p` 指定端口（默认 3389）、`-u` 单用户名、`-C` 口令字典；`-c` 可改用单个口令，`-n` 线程数、`-t` 超时、`-o` 保存成功结果（默认 `crowbar.out`）、`-l` 指定日志（默认 `crowbar.log`）。
`crowbar -b rdp -s <HOST>/32 -p <PORT> -U <USERS> -C <PASSWORDS>`
条件：需要使用用户名列表与口令列表组合测试同一授权 RDP 目标时使用；先将列表裁剪到小规模，避免大量认证失败触发告警或锁号。
作用：`-U` 指定用户名列表、`-C` 指定口令列表，组合结果写入默认 `crowbar.out` 或 `-o` 指定文件；`-d` 可先用 nmap 发现目标端口；测试结束检查输出与日志并清理本地结果文件。
判读：crowbar 支持的爆破模式为 `openvpn`、`rdp`、`sshkey`、`vnckey`；**没有 `-b ftp`**，FTP 口令测试改用 patator `ftp_login` 或 hydra/medusa 的 ftp 模块。

## 预期输出与失败分支

- patator 报 `FileNotFoundError: [Errno 2] No such file or directory` 且统计各列为 0：先用上面的 `fork` 包装命令；若环境不发作，直接 `patator` 即可。
- patator 报 `ERROR: ... is required to run ...` → 按提示安装依赖（如 `impacket`、`mysqlclient`、`xfreerdp`）；缺少外部客户端时 `http_fuzz`/`rdp_login`/`smb_login`/`mysql_login` 无法运行。
- patator 多字典测试量过大或超出授权时间窗 → 默认 `FILE0`×`FILE1` 为笛卡尔积，先用小字典试跑并用 `--groups` 改为同时迭代，或降低 `-t/--threads`、增加 `--rate-limit`；`-x ignore:code=401` 只在失败响应稳定为 401 时有效，登录失败返回 200 时改用 `ignore:fgrep`/`ignore:mesg`。
- crowbar `-s` 写纯 IP 报错：改为 `<HOST>/32`（或对应 CIDR）；`-s` 不支持主机名。`-b ftp` 报未知模式 → crowbar 0.4 不支持 FTP，改用 patator `ftp_login`。
- crowbar RDP 失败或一直无结果 → 检查 xfreerdp/freerdp2-x11 是否安装、端口是否为 3389/自定义端口、用户名/口令参数是否用对（`-u`/`-U` 与 `-c`/`-C`）；默认输出 `crowbar.out`、日志 `crowbar.log` 会写当前目录，注意清理。
- 失败响应未过滤干净：`Hits` 中出现大量失败项，调整 `-x ignore:mesg=` 或按输出列人工筛选；目标端口不通时统计中 `Fail` 递增且无命中，先确认服务与端口。
- 多个 patator 任务并发可能争用资源，先单线程验证再调 `--threads`。

## 对应检测观测

- SSH 成功登录对应 sshd `Accepted password`/`Accepted publickey`；密钥爆破失败轨迹为 `Failed publickey`，口令爆破为 `Failed password`。
- patator 请求频率由 `--threads` 控制，默认较高，容易在 IDS 上形成爆破特征；同一源 IP 短时间大量认证失败。
- RDP/SMB/MySQL 模块测试会在目标认证日志留下失败记录（RDP 登录事件、SMB 认证失败、MySQL `Access denied`）；`crowbar -b rdp` 在本地生成 `crowbar.out`/`crowbar.log`，包含命中目标与测试账号，按敏感结果保护。
- `http_fuzz` 携带自定义头/Cookie 时会在授权 Web 日志留下对应来源 IP、User-Agent 与状态码序列；Cookie 只使用隔离测试会话并脱敏保存。

## 来源与许可

- patator 1.1.x（lanjelot），GPL-2.0；crowbar 0.4.x（galkan），GPL-3.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
- 来源：patator README 与 `src/patator/patator.py` 源码（lanjelot/patator，1.1.0），<https://github.com/lanjelot/patator>、<https://raw.githubusercontent.com/lanjelot/patator/master/src/patator/patator.py>；crowbar README（galkan/crowbar），<https://github.com/galkan/crowbar>、<https://raw.githubusercontent.com/galkan/crowbar/master/README.md>；取得 2026-12-27；R-KALI-064 补写命令为文档核对，仅核对参数与行为，未复制源码；许可按上游仓库。
