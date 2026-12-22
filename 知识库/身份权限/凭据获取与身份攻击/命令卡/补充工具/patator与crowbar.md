# patator 与 crowbar（R-TOOL-04）

- 服务：SSH / FTP / HTTP 表单认证与 SSH 公钥认证 ｜ 端口：`<PORT>`（按目标服务） ｜ 动作：用 patator 做字典口令测试，用 crowbar 测试 SSH 私钥，并处理 Python 3.14 forkserver 故障 ｜ 工具：`patator`、`crowbar`、`python3` ｜ 适用系统与版本：Linux；patator 1.1.x（Python 3.13+）、crowbar 0.4.x（Kali） ｜ 前提：目标授权；先确认服务端口与失败响应特征，合理设置线程数 ｜ 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<PASSWORDS>`、`<KEY>`、`<PATH>` ｜ 证据状态：靶场实测

## patator 基本用法

`patator ssh_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1 -x ignore:mesg='Authentication failed.'`
条件：对 SSH 做单线程口令字典测试、需过滤预期失败响应时使用。
作用：模块名即协议；`password=FILE0` 从字典文件逐行读口令，`0=<PASSWORDS>` 给变量 FILE0 赋值；`--threads=1` 单线程；`-x ignore:mesg='...'` 忽略含该失败消息的响应，只保留命中。命中行形如 `<序号> <耗时> <结果> | <口令> | <编号> | <banner>`，末尾统计 `Hits/Done/Skip/Fail/Size`。
`patator ftp_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS> --threads=1`
条件：FTP 字典测试时使用。
作用：输出含响应码与消息，`530 ... Authentication failed.` 为失败、`230 ... Login successful.` 为命中，按响应码筛选即可。
`patator http_fuzz url=http://<HOST>:<PORT><PATH> method=POST body="username=<USER>&password=FILE0" 0=<PASSWORDS> --threads=1`
条件：对 HTTP 登录表单做字典测试时使用；先确认失败与成功响应是否可按长度区分。
作用：`http_fuzz` 用 `url`、`method`、`body` 描述请求，`body` 中以 `FILE0` 引用字典值；输出状态码与 `size:clen`（正文长度与内容长度）。若失败页为 `200 180:8`、成功页为 `200 189:16`（或失败 `401 190:8`、成功 `200 189:16`），按长度列区分命中。

## Python 3.14 等环境的 forkserver 故障

`python3 -c "import multiprocessing; multiprocessing.set_start_method('fork', force=True); from patator.patator import cli; cli()" ssh_login host=<HOST> port=<PORT> user=<USER> password=FILE0 0=<PASSWORDS>`
条件：默认多进程启动方式为 `forkserver` 且 patator 子进程报 `FileNotFoundError` 时使用；否则直接 `patator <module> ...` 即可。
作用：先强制 `fork` 启动方式，再调用 patator 的 `cli()`，后面的参数与普通 patator 调用相同。默认方式报错时会出现 `File "/usr/lib/python3.14/multiprocessing/synchronize.py" ... FileNotFoundError: [Errno 2] No such file or directory` 并以 `... Hits/Done/Skip/Fail/Size: 0/0/0/0/1` 结束（`--threads=1` 同样失败），属子进程未启动而非口令错误。

## crowbar

`crowbar -b sshkey -s <HOST>/32 -p <PORT> -u <USER> -k <KEY>`
条件：用 SSH 私钥文件测试目标是否接受该公钥时使用；`-s` 必须是 CIDR 写法。
作用：`-b sshkey` 指定模式、`-s <HOST>/32` 指定单主机、`-p` 端口、`-u` 用户名、`-k` 待测私钥文件。命中输出 `SSH-SUCCESS: <HOST>:<PORT> - <USER>:<KEY>`，未命中输出 `No results found...`。`-s` 只写 IP 会报 `Invalid IP Address! Please use IP/CIDR notation ...`。

## 预期输出与失败分支

- patator 报 `FileNotFoundError: [Errno 2] No such file or directory` 且统计各列为 0：先用上面的 `fork` 包装命令；若环境不发作，直接 `patator` 即可。
- crowbar `-s` 写纯 IP 报错：改为 `<HOST>/32`（或对应 CIDR）；`-s` 不支持主机名。
- 失败响应未过滤干净：`Hits` 中出现大量失败项，调整 `-x ignore:mesg=` 或按输出列人工筛选。
- 目标端口不通：统计中 `Fail` 递增且无命中；先确认服务与端口。
- 多个 patator 任务并发可能争用资源，先单线程验证再调 `--threads`。

## 对应检测观测

- SSH 成功登录对应 sshd `Accepted password`/`Accepted publickey`；密钥爆破失败轨迹为 `Failed publickey`，口令爆破为 `Failed password`。
- patator 请求频率由 `--threads` 控制，默认较高，容易在 IDS 上形成爆破特征；同一源 IP 短时间大量认证失败。

## 来源与许可

- patator 1.1.x（lanjelot），GPL-2.0；crowbar 0.4.x，GPL-3.0；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
