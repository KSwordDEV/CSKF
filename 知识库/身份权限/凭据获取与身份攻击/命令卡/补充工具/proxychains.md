# proxychains-ng 代理链（R-TOOL-09）

- 服务：proxychains-ng 代理链（SOCKS4/SOCKS5/HTTP CONNECT 代理） ｜ 端口：本地代理入口 `<PORT>`（如 `ssh -D` 或 chisel 的 `socks`）、目标 `<TARGET_PORT>` ｜ 动作：编写多协议代理链配置（HTTP/socks4/socks5、strict/dynamic/random/round_robin 链），经代理链执行命令并核验链路、排查不可代理流量与文件权限 ｜ 工具：`proxychains4`、`curl`、`nmap`（以 `proxychains4` 包装启动） ｜ 适用系统与版本：Linux；proxychains-ng（原 R-TOOL-09 实测 4.17；补写核对 Kali 源包 `4.17-4` 与当前 rolling 包 `4.18-1`/上游 `4.18` 源码，`main.c` 与 CLI 解析在两版一致） ｜ 前提：已有可用 SOCKS/HTTP 代理（`ssh -D`、chisel `socks`、gost）；无 `-f` 时默认搜索 `./proxychains.conf`、`$HOME/.proxychains/proxychains.conf`、`/etc/proxychains.conf` 再回落 `/etc/proxychains4.conf`；配置中密码为明文凭据注意文件权限 ｜ 占位符：`<PORT>`、`<HOST>`、`<TARGET_PORT>`、`<CMD>`、`<CONF>`、`<PROXY_HOST>`、`<TARGET_IP>` ｜ 证据状态：文档核对（R-KALI-142 补写；原 R-TOOL-09 段落保留原靶场实测）

## 配置文件

配置文件关键项：`strict_chain` 表示按 `[ProxyList]` 顺序串行使用代理；`proxy_dns` 把域名解析交给代理侧进行；`[ProxyList]` 下写 `socks5 127.0.0.1 <PORT>`，指向本地 SOCKS 监听（如 `ssh -D <PORT>` 或 chisel 的 `<PORT>:socks`）。注释以 `#` 开头。

## 使用

`proxychains4 -f proxychains.conf curl -s -o /dev/null -w '%{http_code}\n' http://<HOST>:<TARGET_PORT>/api`
条件：显式指定配置文件、经代理链访问目标服务时使用；`<CMD>` 为任意待执行命令，这里以 curl 核验。
作用：`-f` 指定自定义配置而非 `/etc/proxychains4.conf`；后面是完整命令。verbose 日志可见 `DLL init: proxychains-ng 4.17`、`|S-chain|-<>-127.0.0.1:<PORT>-<>-...-<><>OK` 与 `Strict chain ... OK`，curl 返回 `200` 即链路生效。
`proxychains4 -q -f proxychains.conf <CMD>`
条件：需要安静模式（不打印代理链日志）执行命令时使用。
作用：`-q` 关闭 verbose 输出；`-h` 会被当成要执行的程序而不是帮助参数，帮助用 `proxychains4 --help` 或 man。

## 预期输出与失败分支

- `can't load process '-h'`：把 `-h` 换成了待执行命令的位置，改为 `--help` 查帮助。
- 代理端口不通：链会启动但连接超时/被拒；先用 `nc -vz 127.0.0.1 <PORT>` 确认本地 SOCKS 还在监听。
- 链已 OK 但目标不可达：确认 `[ProxyList]` 的协议类型（socks4/socks5/http）与 `<HOST>:<TARGET_PORT>`，以及代理端是否允许该目标。
- 需要多跳：把多个 `socks5 <主机> <端口>` 按顺序加入 `[ProxyList]`，保持 `strict_chain`；改为 `dynamic_chain` 会跳过不可用代理。
- 被代理程序自带网络栈或设置 `NO_PROXY` 时可能绕过代理，使用 `curl -v` 或被抓包验证实际出口。

## 对应检测观测

- 代理后所有连接都来自代理进程（ssh/chisel/gost），目标侧看到的源 IP 是代理出口地址。
- 本地 verbose 日志中的 `S-chain` 行可作为使用记录；代理进程出现到目标的持久连接与异常端口访问。

## 多协议链配置与命令行参数补写（R-KALI-142）
`proxychains4 --help`
条件：核对本机安装的 proxychains-ng 命令行选项时离线查看帮助（不执行任何网络请求或代理连接）；该调用不写任何输出文件，也不连接任何目标（在 `main` 的代理预加载与 `execvp` 之前直接返回）。
作用：源码 `src/main.c` 第 77–78 行有明确判断 `if(argc == 2 && !strcmp(argv[1], "--help")) return usage(argv);`——**只有恰好传一个参数 `--help` 时才进入 usage 帮助**，打印两行说明后 `return EXIT_FAILURE`（**退出码为 1** 而不是 0，脚本若把 rc 0 当预期会误判报错）。帮助输出原文只有 `-q`（quiet）与 `-f`（手动指定配置文件）两个选项以及示例 `proxychains telnet somehost.com`（帮助文本写 `proxychains` 而 Kali 二进制实际名是 `proxychains4`）。如果把 `-h` 当参数传入则根本不匹配 `--help` 判断，会走到后面的 `execvp` 把 `-h` 当成要执行的程序名，打印 `proxychains: can't load process '-h'`（原卡已记录该实测现象）。
`proxychains4 -q -f <CONF> <CMD>`
条件：已写好自定义配置 `<CONF>` 并希望在不打印代理链日志的情况下经代理链运行任意命令 `<CMD>` 时使用；命令与参数直接写在 `<CONF>` 之后，不需要额外引号把整条命令包成一个参数（参数有通配符时按 shell 惯例处理）。
作用：`main.c` 里手写的命令行标志循环常量 `MAX_COMMANDLINE_FLAGS` 为 **2**，只按位置检查前 **2 个以 `-` 开头的 token**：若第 1 个 token 第 2 个字符是 `q` 则设 `quiet=1`、前进 1 位；若是 `f` 则读取紧随其后的下一个 token 作配置文件路径、前进 2 位（缺路径值直接返回 usage 退出码 1）。所以 `-q -f <CONF>`（先 `-q` 后 `-f`）是刚好用满这两个槽位的合法组合；反序写 `-f <CONF> -q <CMD>` 也合法（第 2 次循环消费 `-q`）。**超过前两个位置的标志不再解析**：例如 `-q -f <CONF> -s <CMD>` 多写未知 `-s` 会让 `-s` 被当作要执行的目标程序名交给 `execvp`，报 `can't load process '-s'`；同理 `-f` 写在第 3 位会被当目标程序执行失败。**严格未知选项报错机制不存在**——代码没有 `default:` 拒绝未知 `-x`，只要前 2 个 `-` 开头 token 不匹配 q/f 就退出循环直接进 `execvp`（写 `-N` 会直接尝试执行一个叫 `-N` 的程序报 `can't load process '-N'` 退出码 1）。
`proxychains4 -N -f <CONF> <CMD>`
条件：核对清单候选中的 `-N` 参数边界时使用（**明确结论：`-N` 在 proxychains-ng 4.17 与 4.18 源码中都不是合法选项**）；仅作参数行为核验演示，不作为正常工作流使用。
作用：前面源码循环里只判断 `argv[start_argv][1] == 'q'` 与 `== 'f'` 两个分支，**没有 `N` 分支、也没有实现什么“禁用代理/禁用 DNS”的 -N 开关**（任务行已注明 `-N` 需以 `--help` 核对，核对结果就是不支持）。具体会发生什么要看位置：① 若像候选这样写 `proxychains4 -N -f <CONF> <CMD>`，第 1 次循环看到 `-N` 不匹配 q/f 因无 break 条件（`if ... else break` 对 `-` 开头但不匹配时**不 break**）仍走到 `i=1` 的第 2 次循环把 `-f <CONF>` 消费掉，然后 `execvp(argv[start_argv], ...)` 把字符串 `-N` 当可执行程序去 PATH 里找，失败打印 `proxychains: can't load process '-N'.` 并退出码 **1**；② 若写在更后面如 `-f <CONF> -N <CMD>`，因 `-N` 不在前 2 个标志位，`execvp` 同样把 `-N` 当程序名失败；③ 只有在目标程序自己支持 `-N` 时把 `-N` **放到 `<CMD>` 之后**（如 `proxychains4 -f <CONF> <CMD> ...`）才会传给子程序自身解释，与 proxychains4 无关。真实可用的包装器选项只有 `-q` 和 `-f`（外加唯一位置参数 `--help`）。
`printf '%s\n' 'dynamic_chain' 'chain_len = 2' 'proxy_dns' '[ProxyList]' 'http <PROXY_HOST> <PORT>' 'socks4 127.0.0.1 <PORT>' > <CONF>`
条件：需要生成一份“HTTP 代理打头 + 本地 socks4 作后备”的 dynamic_chain 自定义配置 `<CONF>`（后面再按环境替换/补充第二跳为真实代理 IP 而非环回 `<PORT>`）时使用；这只是把配置文本写进文件的本地操作，不会连接任何代理。
作用：`<CONF>` 内示例按源码规则排列：链全局选项 `dynamic_chain`、`chain_len = 2`（`chain_len=` 必须带等号，且只对 random/round_robin 生效，dynamic 下不决定跳数）、`proxy_dns` 写在前面，`[ProxyList]` 必须放在文件末尾——源码 `libproxychains.c` 327 行注释 `proxylist has to come last`，一旦进入 `[ProxyList]` 后所有非空非 `#` 开头注释行都按代理条目解析。四种全局模式互斥覆盖（后写的覆盖先写的，源码初始默认 `ct = DYNAMIC_TYPE`，包自带 `/etc/proxychains4.conf` 模板里启用的是 `strict_chain`）：`strict_chain` 严格顺序全跳失败即报错（`error_strict`）；`dynamic_chain` 在节点连接失败时标状态重选存活节点建链（`goto again` 重组子链，不是“只走一跳”，存活不够时报 `!!!need more proxies!!!` 返回 ETIMEDOUT）；`random_chain` 与 `round_robin_chain` 要求 `calc_alive` 存活数 ≥ `chain_len`（写 `chain_len 2` 缺等号直接报错退出码 1；`chain_len = 0` 被 `len ? len : 1` 折成 1）。注释只支持整行 `#`（以首个非空白字符判断），不支持行尾内联 `#` 注释。
`proxychains4 -q -f <CONF> nmap -sT -Pn -p <TARGET_PORT> <TARGET_IP>`
条件：需要通过配置 `<CONF>` 中的代理链对单个授权目标 TCP 端口做连接扫描（强制 TCP Connect 扫描、跳过主机 ICMP 发现），并把代理链内部日志关掉避免污染输出时使用；授权网段先小范围慢速测试。
作用：proxychains-ng 是通过 `LD_PRELOAD` 预加载共享库 hook 标准 libc 的 **`connect()` 等函数**（`libproxychains.c` 的 `setup_hooks` 挂接 `connect`、`sendto`、`gethostbyname`、`getaddrinfo`、`getnameinfo`、`close` 等符号）来重定向 TCP 连接的——它**只能代理标准 libc TCP 流连接**（README 原文 `You can use it with most TCP client applications ... as long as they use standard libc functionality. pcap based scanning does not work.`）。因此 nmap 默认 SYN 半开扫描 `-sS` 靠原始包/PCAP 不走普通 TCP `connect`（且非 root 下 nmap 自动退回 connect，混用易出奇怪结果），必须显式 `-sT`（TCP connect 扫描）并加 `-Pn`（跳过 ping 发现，避免 ICMP 不被代理而直接判主机 down）；目标尽量给纯数字 IP `<TARGET_IP>`（避免 nmap 走非标准 `AI_NUMERICHOST` 接口探测路径）。**UDP 不能被代理**：虽然源码 hook 了 `sendto` 符号，但函数体（890–902 行）只是把 `MSG_FASTOPEN` 特殊标志转成普通 connect 后原样调用真实的 `true_sendto`——**普通 UDP `sendto` 流量原样直连、不走代理链！** 因此不要用 `proxychains4` 扫描 UDP 端口（`nmap -sU`）或期待 DNS UDP 53 自动走代理，否则既漏代理也测不准结果。

## 混合协议链、HTTP 认证与退出判读补写（R-KALI-142）
- **配置 `[ProxyList]` 行格式（源码精确解析规则）**：`type host port [user pass]` 或 `socks5://[user:pass@]host:port` URL 形式均可（`sscanf(buff, "%s %s %d %s %s", type, host, &port_n, ...)` 少于 3 段时才回退走 `proxy_from_string` 解析 `socks5://`/`socks4://`/`http://` URL）。支持类型字符串为 **`http`、`socks4`、`socks5`、`raw`**（`raw` 为不做协议转换直接原样转发给代理的原始模式，不做代理协商），**没有 `http-connect` 字符串别名**（HTTP 类型底层发的就是 HTTP `CONNECT host:port HTTP/1.0`）。多协议混合在 README 和 man 里明确支持（示例链 `socks5 -> http -> socks4 -> http` 可混用）。
- **代理服务器地址必须写 IP 字面量（强约束！）**：`[ProxyList]` 每行的 `host` 字段做 `inet_pton(AF_INET/AF_INET6)` 检查，**原则上必须是纯数字 IPv4/IPv6 地址**（IPv6 用冒号检测设置 `is_v6`）。代码里唯一的例外是：`strict_chain` 链模式下、**排在第 2 个及以后（`count > 0`）** 的非首跳代理、并且开启了 `proxy_dns`（远程 DNS 解析器 `proxychains_resolver >= DNSLF_RDNS_START`），这时允许把该跳写域名主机名并由代理侧远程解析为虚拟 IP；**第一跳代理（`count == 0`）写域名在任何模式下都会被拒**（`first proxy` 必须本地能直连所以要求数值 IP），不满足例外时报代理地址无效或非数字 IP 的英文错误信息并附带三条件判断状态（是否 strict、是否非首跳、proxy_dns 是否开启），随后 `exit(1)`。因此本地代理写 `127.0.0.1`，远端代理尽量写它的数字 IP。
- **HTTP 代理认证的真实代码行为（源码与用户传闻出入核对）**：`proxy_from_string` 上方注释写的是 `user:pass authentication is currently not implemented for http proxies`，但同文件 `libproxychains.c` 解析 `user`/`pass` 后，实际发包函数 `core.c` 的 `tunnel_to`（237–251 行）对 `http` 类型在 `ulen > 0` 时确实做了 base64 编码并发送 请求头 `Proxy-Authorization: Basic`（后跟 base64 编码的用户名密码串）（且 `proxychains4.1` Debian man 页也写 `http - "basic"`）——**HTTP Basic 认证代码实际已实现**，注释是陈旧描述（按空格分隔的五个字段 `type`、`host`、`port`、`user`、`pass` 顺序写时，user/pass 是第 4、5 个空白分隔字段）。限制：用户名和密码均不应超过 **255 字节**（`4.17-4` 补丁 `0003-fix-potential-buffer-overflow` 或上游 `4.18` 已把长度检查统一收紧到所有类型 `ul > 255 || pl > 255`），用户名含 `:` 或 `@` 在 URL 形式下切分不对（用空格形式更稳）。配置文件明文存密码，`<CONF>` 应设 `chmod 600` 限制仅属主可读，避免经 `LD_PRELOAD` 子进程环境变量泄露（`main.c` 只把文件路径放进 `PROXYCHAINS_CONF_FILE` 环境变量，密码在子进程里仍能从该路径文件读到——所以子进程若有不受信插件同样能读该文件）。
- **DNS、配置查找优先级与版本/平台边界**：代理包装器 `main` 先把 `-f` 路径或默认路径经 `setenv` 写进 `PROXYCHAINS_CONF_FILE` 环境变量（`main.c` 中 `path = get_config_path(path, ...)` 优先级为：`-f` 路径 > 已有环境变量 `PROXYCHAINS_CONF_FILE` > 当前目录 `./proxychains.conf` > `$HOME/.proxychains/proxychains.conf` > `/etc/proxychains.conf` > Debian/Kali 补丁追加的 `/etc/proxychains4.conf`——注意 `README.Debian` 明确说明为了与旧版 proxychains3 共存，包安装的是 `/etc/proxychains4.conf` 且优先级**低于** `/etc/proxychains.conf`，若机器上残留旧 `/etc/proxychains.conf` 会优先命中它！源码里 `SYSCONFDIR` 为 `/etc`，fallback 宏补丁定义见 `common.h`/`0002` 补丁）。找不到任何配置时 `perror("couldnt find configuration file")` 退出码 **1**；配置文件权限不可读时 `perror("couldnt read configuration file")` 退出码 **1**（`exit(1)`）。开启 `proxy_dns`（默认配置模板已开启）时 `getaddrinfo`/`gethostbyname` 由本地库拦截并把域名映射到保留网段虚拟 IP（默认首字节 `remote_dns_subnet` 为 **224** 即 `224.x.x.x` 段，用于让代理解析域名）——`nmap` 遇此虚拟网段可能尝试探测网络接口失败（上游 README `Known Problems` 明确记录此现象并建议“disable proxy_dns, use a numeric ip, or use nmap's native support for SOCKS proxies”三选一）；`proxy_dns_old` 则更慢且不支持 `.onion`，与 `proxy_dns` 不要混开。绕过代理直连本地网段请用配置项 `localnet`（如 `localnet 127.0.0.0/255.0.0.0`；模板注释明确 `localnet` 仅对纯数字 IP 或 `/etc/hosts` 命中、或禁用了 `proxy_dns` 的场景稳定生效），**proxychains-ng 不读取 `NO_PROXY`/`no_proxy` 环境变量**（源码里无此变量处理逻辑，原卡把 `NO_PROXY` 当绕过原因是不准确的——更准确的绕过原因是程序自身走 `connect` 之外的机制、直接指定了不经过 hook 的原生 syscall/raw socket、或用静态编译二进制使 `LD_PRELOAD` 完全失效）。
- **退出码与 LD_PRELOAD 边界**：`main` 包装器用 `execvp` 把子进程替换掉（成功后原 PID 直接变成目标程序），所以**子程序的退出码原封不动就是外层看到的退出码**——网络失败时 libproxychains 的 `connect` hook 返回 -1 并设 `errno = ECONNREFUSED`（即使底层失败原因是链不可用的 `ETIMEDOUT` 也统一改写成 `ECONNREFUSED` 供应用感知，源码 764–765 行明确 `if(ret != SUCCESS) errno = ECONNREFUSED`）——所以应用看到 `Connection refused` 既可能是目标真拒绝，也可能是代理链跳失败/超时，判错要结合是否带 `-q`、是否开了 verbose 日志里的 `S-chain`、`timeout` 或 socket error/timeout 提示行看。包装器自身启动失败（缺参数、配置文件找不到、找不到 `libproxychains.so.4` 共享库、或 `execvp` 找不到子程序如 `can't load process`）才返回 `EXIT_FAILURE`（**1**）。另外 4.18 源码新增支持首跳 `unix:/绝对路径.sock` 类型的 Unix 域套接字入口（`4.17` 不支持；且 `unix:` 首跳不能与 `random_chain`/`round_robin_chain` 混用，后写的位置有限制），补写核对时区分了 4.17 与 Kali rolling 现行 `4.18-1` 包版本差异，参数解析 `main.c` 在两版完全一致。`LD_PRELOAD` 对静态链接二进制、`setuid`/`setgid` 提权程序（动态加载器安全清理环境变量）以及自己起独立进程/netns 的程序无效；多跳链扫描 nmap 时不宜直接对生产网段跑高并发扫描（经多层 TCP 中转延迟放大，`-sT -Pn` 配合 `-T2` 低速率与明确目标范围更稳）。


## 来源与许可

- proxychains-ng 4.17（rofl0r），GPL-2.0；项目自行补写，MIT 许可。
- 卡片只保留配置要点、命令与判读，不含靶场输出记录。
- R-KALI-142 补写来源（取得 2026-12-30，静态核对未建代理链）：Kali 源包 `proxychains-ng` `4.17-4` 与 `4.18-1`（<https://http.kali.org/kali/pool/main/p/proxychains-ng/>，`.dsc` 核对上游 `proxychains-ng_4.17.orig.tar.gz` SHA-256 `1a2dc68fcbcb2546a07a915343c1ffc75845f5d9cc3ea5eb3bf0b62a66c0196f`、`proxychains-ng_4.17-4.debian.tar.xz` SHA-256 `73e4d1e30f1665aaff9f38492dd4e0490f9a57ba3484ecff040f1a8a613dd9a2`、`proxychains-ng_4.18.orig.tar.gz` SHA-256 `afadf510b6d49bd3d434aadec50bfb957961f307ab86642482073fc6e6fad509`、`proxychains-ng_4.18-1.debian.tar.xz` SHA-256 `4955e399ab3569300ab8caf209ec9d9a6890d04330d7aa6c77a01ce0a33c21f7` 全部重算一致；部分 tar 经 `deb.debian.org/debian/pool/main/p/proxychains-ng/` 下载，哈希与 Kali `.dsc` 一致）中的 `src/main.c`、`src/libproxychains.c`、`src/core.c`、`src/common.c`、`src/common.h` 与 `src/proxychains.conf`；Kali/Debian 打包 `debian/rules`、`debian/patches/0002-Install-conffile-as-proxychains4.conf.patch`、`0003-fix-potential-buffer-overflow-in-config-file-parsing.patch`、`debian/README.Debian`、`debian/proxychains4.1` 与上游 `README`。许可 GPL-2.0，上游 <https://github.com/rofl0r/proxychains-ng>；补写文字 MIT。
