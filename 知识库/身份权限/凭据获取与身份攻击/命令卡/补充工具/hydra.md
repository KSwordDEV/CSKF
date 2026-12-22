# hydra 多协议口令测试（R-TOOL-03）

- 服务：SSH / FTP / HTTP 登录表单等远程认证服务 ｜ 端口：ssh `<PORT>`、ftp `<PORT>`、http `<PORT>`（按目标服务） ｜ 动作：单用户多口令、多用户单口令、匿名 FTP 检测与 http-post-form 表单字典测试 ｜ 工具：`hydra` ｜ 适用系统与版本：Linux；hydra 9.x（Kali 包 9.7） ｜ 前提：目标已授权；注意账户锁定阈值与并发 `-t`；先确认服务端口和登录失败响应特征 ｜ 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<PASS>`、`<PATH>` ｜ 证据状态：靶场实测

## SSH / FTP

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 4 -f -I ssh://<HOST>`
条件：SSH 已知用户名、用口令字典测试时使用；`-t 4` 控制并发避免触发锁定。
作用：`-l` 单用户、`-P` 口令字典、`-s` 端口、`-t` 并发任务数、`-f` 首个命中即停、`-I` 忽略旧的 restore 文件；命中输出 `[<PORT>][ssh] host: <HOST> login: <USER> password: <PASS>`。
`hydra -L <USERS> -p <PASS> -s <PORT> -t 4 -f -I ssh://<HOST>`
条件：多用户名试同一口令（横向喷洒）时使用。
作用：`-L` 用户名字典、`-p` 单口令；每个账户只尝试一次，降低锁定风险。
`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 4 -f -I ftp://<HOST>`
条件：FTP 已知用户名、字典测试时使用。
作用：参数同 SSH，协议改为 `ftp://`；命中输出 `[<PORT>][ftp] host: <HOST> login: <USER> password: <PASS>`。
`hydra -l anonymous -e n -s <PORT> -t 1 -I ftp://<HOST>`
条件：检测 FTP 是否允许匿名或空口令登录时使用；`-t 1` 单任务。
作用：`-e n` 额外尝试空口令；匿名可登录时输出 `login: anonymous`（口令为空）。

## http-post-form 与 401 陷阱

`hydra -l <USER> -P <PASSWORDS> -s <PORT> -t 4 -f -I http-post-form "<PATH>:username=^USER^&password=^PASS^:F=INVALID"`
条件：对 HTTP 登录表单做字典测试时使用；`<PATH>` 为表单提交路径（如 `/login`），需先看失败页返回内容。
作用：`http-post-form` 三段以冒号分隔：表单路径、POST 体（`^USER^`/`^PASS^` 为 hydra 的替换关键字）、判据。`F=` 指定失败页特征串（登录失败时页面包含 `INVALID`），也可用 `S=` 指定成功页特征串。判据填错会把失败页误判为命中。

## 预期输出与失败分支

- 登录失败返回 HTTP 401 时：hydra 每次尝试报 `[ERROR] received HTTP error code 401. The target may be using HTTP auth, not a web form. Use module "http-get" instead, or set "1=".`，但仍可能给出命中并写出 `./hydra.restore`；先看接口失败状态码，401 改用 `http-get` 或按错误提示调整判据。
- 失败页返回 200：用页面内容做 `F=`/`S=` 判据（失败含 `INVALID`、成功含 `WELCOME` 等），不要只看状态码。
- 路径不存在或无命中：输出 `1 of 1 target completed, 0 valid password found`，不报错；核对 `<PATH>` 与方法（GET/POST）。
- `hydra -U ssh` 输出 `The Module ssh does not need or support optional parameters`：该模块无可选参数，直接写协议 URL 即可。
- 目标端口不通（如 SMB 无 445）：`[ERROR] could not connect to target smb://<HOST>:445/`，退出码仍可能为 0；先确认端口与服务。
- 连续失败可能触发账户锁定，先按锁定阈值估算字典规模与 `-t`。

## 对应检测观测

- 每次尝试对应一次认证请求；Web 访问日志可按时间窗、请求频率与 UA 聚类（hydra 默认 UA 可识别）。
- SSH/FTP 失败记录（sshd 认证失败日志、FTP 530）与成功记录；Windows 目标对应 4625，失败集中来自单一源 IP。
- 认证失败模式与 medusa 相同，区别在并发与目标端口。

## 来源与许可

- hydra 9.x（van Hauser/THC），AGPL-3.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含单机用户名、靶场输出记录。
