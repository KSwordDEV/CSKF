# Web 操作命令卡

本目录把 [RED-HANDOFF](../../../RED-HANDOFF.md) 第三、四批的 Web 命令卡任务（R-WEB-*）落成可复制语句，按「请求 → 响应判断 → 失败分支 → 证据保存」组织。每张卡引用 `知识库/Web安全/` 下的机制正文，命令里的占位符统一为 `<TARGET_IP>`、`<TARGET_PORT>`、`<USER>`、`<PASS>`、`<URL>`、`<WORDLIST>`、`<COOKIE>`，不写真实目标或真实凭据。

## 证据状态与靶场说明

- 本目录原有命令卡均为 `靶场实测`（后补且卡头标注 `文档核对` 的卡片未在本靶场运行，以各卡证据状态为准）：在 Kali GNU/Linux Rolling 2026.3（WSL2，python3 3.14.8、Flask 3.1.3）的本地授权靶场上运行并保存原始输出。靶场只监听 `127.0.0.1:8080`，代码在仓库忽略目录 `work/redteam/lab-20261221/`，不提交。原始输出保存在同一目录的 `raw/run1.txt`–`raw/run7.txt`。
- 靶场路由与服务设计：`/`（带 `Server: nginx/1.24.0` 伪造头与 `X-Powered-By: Flask`、`X-Lab-Version: 1.2`）、`/admin`（Basic，`admin:lab-pass`，失败 401）、`/login`（表单或 JSON 登录）、`/upload`（multipart 上传）、`/search?q=`（SQLite 字符串拼接 LIKE，可 UNION）、`/api/user/<id>`、`/cors`（回显 Origin 且 `Access-Control-Allow-Credentials: true`）、`/redirect?url=`（302）、`/.env`、`/backup.zip`、`/debug/exec?cmd=`（`/bin/sh -c`）、`/headers`（`X-Cache: HIT`、`Cache-Control: public, max-age=60`）。
- 实测工具版本：curl 8.22.0、nmap 7.991、ffuf 2.3.0、gobuster（`dir` 子命令可用，无 `version` 子命令）、dirsearch 0.4.4、whatweb 0.6.4、nikto 2.6.1、nuclei v3.11.1、sqlmap 1.10.10#stable、hydra 9.7、openssl 3.6.5。
- 靶场命令与通用目标命令的唯一差别是主机和端口：把 `127.0.0.1:8080` 换成 `<TARGET_IP>:<TARGET_PORT>` 即可；预期输出里的主机名、长度、时间戳会随目标变化。

## 实测得到的判读要点

- `nmap -sV` 与 `whatweb` 都把靶场识别成 `nginx 1.24.0`，因为靶场写了伪造的 `Server` 头，实际响应是 Werkzeug/Flask。两个工具并列出现的响应头（`Server: Werkzeug/...` 与 `Server: nginx/...`）本身是伪造指纹的线索：真实 nginx 反向代理不会把两个 `Server` 头原样交给客户端，而会覆盖或追加一个。版本结论要回到原始响应头核对，再查 [中间件版本线索](中间件版本线索.md)。
- `nuclei` 对 `/.env` 同时命中 `codeigniter-env`、`laravel-env`、`generic-env`，三个模板都是「路径存在且内容像 env」，不等于目标使用 CodeIgniter 或 Laravel。`nginx-eol` 与 `tech-detect:nginx` 同样被伪造头带偏。
- `sqlmap` 在 SQLite 上枚举库名会提示 `on SQLite it is not possible to enumerate databases (use only '--tables')`；直接 `--tables` 与 `--dump -T users` 可用。报错页回显 `SQL error: unrecognized token: "'"` 是字符串拼接的确认信号。
- `ffuf` 与 `nikto` 在非交互环境需要 `-noninteractive`/`</dev/null`，否则会等待输入而挂起；`hydra` 会把 401 当作 HTTP 认证并报 `received HTTP error code 401`，但最后的 `valid pair found` 仍然有效，该提示不等于失败。
- `hydra` 的参数顺序有要求：主机要写在 `http-post-form` 模块参数之前（`hydra ... 127.0.0.1 -s 8080 http-post-form '...'`），把完整 URL 写进模块参数会报 `Unknown service`。

## 命令卡索引

| 编号 | 命令卡 | 内容 |
| --- | --- | --- |
| R-WEB-01 | [curl基础.md](curl基础.md) | GET/HEAD、响应头与状态码、超时、`-sS` |
| R-WEB-02 | [curl认证与Cookie.md](curl认证与Cookie.md) | Basic 认证成功/失败、Cookie 保存与复用 |
| R-WEB-03 | [curl数据提交.md](curl数据提交.md) | 表单、JSON、multipart 上传 |
| R-WEB-07 | [ffuf目录枚举.md](ffuf目录枚举.md) | 目录枚举、状态码过滤、非交互运行 |
| R-WEB-09 | [gobuster.md](gobuster.md) | `dir`/`vhost` 枚举；`dns -do`、`fuzz` 的 FUZZ 与 `-b`、`s3`/`gcs` 桶枚举及 `-d`/`-x` 勘误 | 靶场实测；扩展模式为文档核对 |
| R-WEB-11 | [dirsearch与dirb.md](dirsearch与dirb.md) | `dirsearch` 字典枚举与默认响应过滤 |
| R-WEB-13 | [whatweb.md](whatweb.md) | 默认指纹、`-a` 级别、JSON 输出；`-v` 详细匹配、`-i` 批量、`--log-brief` 与 `-a` 取值勘误 | 靶场实测；详细/批量参数为文档核对 |
| R-WEB-14 | [手工指纹.md](手工指纹.md) | 响应头与 HTML 特征核对 |
| R-WEB-16 | [nuclei基础.md](nuclei基础.md) | 基础扫描、模板误报、版本判读 |
| R-WEB-18 | [nikto.md](nikto.md) | `-h`/`-maxtime` 基本扫描、`-port`/`-ssl`、`-Tuning` 类别与 `x` 反转、`-C`/`-output` 参数勘误 | 靶场实测；端口/TLS/Tuning 为文档核对 |
| R-WEB-23 | [HTTP方法枚举.md](HTTP方法枚举.md) | OPTIONS、TRACE、PUT 响应差异 |
| R-WEB-24 | [敏感文件发现.md](敏感文件发现.md) | `.env`、`backup.zip`、路径规范化 |
| R-WEB-25 | [sqlmap基础.md](sqlmap基础.md) | 注入点检测、报错信号、DBMS 指纹 |
| R-WEB-27 | [sqlmap枚举.md](sqlmap枚举.md) | `--tables`、`--dump`、SQLite 限制 |
| R-WEB-34 | [命令注入.md](命令注入.md) | 分隔符回显、`id` 验证 |
| R-WEB-38 | [文件上传.md](文件上传.md) | multipart 上传、返回 JSON 判读 |
| R-WEB-50 | [缓存测试.md](缓存测试.md) | `X-Cache`/`Cache-Control` 识别 |
| R-WEB-51 | [CORS测试.md](CORS测试.md) | Origin 回显与凭据允许组合 |
| R-WEB-53 | [开放重定向.md](开放重定向.md) | 302 Location 与跳转链判断 |
| R-WEB-57 | [登录口测试.md](登录口测试.md) | hydra `http-post-form`、失败字符串、401 提示 |
| R-WEB-62 | [实测清单.md](实测清单.md) | 本批实测命令与未实测项清单 |
| R-ENT-11 | [场景入口/Web利用链.md](场景入口/Web利用链.md) | 从指纹到漏洞类型分支的入口页 |
| R-KALI-081 | [HTTP认证口令测试.md](HTTP认证口令测试.md) | Basic/Digest/NTLM 头认证与 GET 表单、curl 基线、hydra `http-get`/`http-get-form` |

## 链接与来源

- 上级：[Web安全](../README.md)
- 相关机制：[CORS与跨域消息](../CORS与跨域消息/README.md)、[Host与重定向](../Host与重定向/README.md)、[SQL注入与参数绑定](../SQL注入与参数绑定/README.md)、[源码与配置泄露](../源码与配置泄露/README.md)、[文件上传](../文件上传/README.md)、[命令执行边界](../命令执行边界/README.md)
- 检测观测：[Suricata流量检测](../../检测响应/Suricata流量检测/README.md)、[威胁狩猎](../../检测响应/威胁狩猎/README.md)、[事件响应](../../检测响应/事件响应/README.md)
- 靶场源码：`work/redteam/lab-20261221/app.py`（本地，`work/` 被 `.gitignore` 忽略）

<!-- kb-navigation:start -->

- [Web命令卡/](Web命令卡/README.md)
- [场景入口/](场景入口/README.md)
- [CORS测试.md](CORS测试.md)
- [HTTP方法枚举.md](HTTP方法枚举.md)
- [HTTP认证口令测试.md](HTTP认证口令测试.md)
- [curl基础.md](curl基础.md)
- [curl数据提交.md](curl数据提交.md)
- [curl认证与Cookie.md](curl认证与Cookie.md)
- [dirsearch与dirb.md](dirsearch与dirb.md)
- [ffuf目录枚举.md](ffuf目录枚举.md)
- [gobuster.md](gobuster.md)
- [nikto.md](nikto.md)
- [nuclei基础.md](nuclei基础.md)
- [sqlmap基础.md](sqlmap基础.md)
- [sqlmap枚举.md](sqlmap枚举.md)
- [whatweb.md](whatweb.md)
- [中间件版本线索.md](中间件版本线索.md)
- [命令注入.md](命令注入.md)
- [实测清单.md](实测清单.md)
- [开放重定向.md](开放重定向.md)
- [手工指纹.md](手工指纹.md)
- [敏感文件发现.md](敏感文件发现.md)
- [文件上传.md](文件上传.md)
- [登录口测试.md](登录口测试.md)
- [缓存测试.md](缓存测试.md)

<!-- kb-navigation:end -->
