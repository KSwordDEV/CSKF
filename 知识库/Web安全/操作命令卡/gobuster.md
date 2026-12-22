# gobuster（R-WEB-09）

- 服务：HTTP Web 站点（目录与虚拟主机） ｜ 端口：HTTP `<PORT>` ｜ 动作：dir 目录与扩展名枚举、vhost 虚拟主机枚举 ｜ 工具：`gobuster` ｜ 适用系统与版本：gobuster（Kali Rolling 2026.3 自带，核对 `dir`/`vhost`/`dns` 模式存在，无 `version` 子命令，版本以 `gobuster --help` 为准） ｜ 前提：目标 HTTP 可访问；准备字典 `<WORDLIST>` ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<WORDLIST>`、`<DOMAIN>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## dir 模式

`gobuster dir -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -t 5 -q`
条件：需要枚举目录/文件路径并查看状态码与响应大小时使用。
作用：dir 子命令做目录枚举，-u 目标地址，-w 字典，-t 5 限制并发，-q 静默横幅只留结果。

命中行形如 `admin                (Status: 401) [Size: 13]`、`redirect             (Status: 302) [Size: 189] [--> /]`。

判读：`[Size: ...]` 是响应体字节数，用来识别统一错误页；405 不是「不存在」——GET 不允许但路径存在，换 POST 才可用；302 显示跳转目标 `--> /`；401 表示路径存在但需认证。

## 扩展名与排除码

`gobuster dir -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -x php,html,txt -b 404 -t 5 --no-progress -o <OUTFILE>`
条件：需要追加常见扩展名、排除指定状态码并保存结果时使用。
作用：-x 追加后缀，-b 排除的状态码，-t 5 限制并发，--no-progress 关闭进度条，-o 写结果文件。

## vhost 模式

`gobuster vhost -u http://<TARGET_IP>:<PORT> -w <WORDLIST> --domain <DOMAIN> -t 5`
条件：目标可能在同一 IP 下以 Host 头区分多个站点时使用。
作用：vhost 子命令枚举虚拟主机，-u 指向 IP，字典词替换 Host，--domain 拼域名后缀，-t 5 限制并发。

## 预期输出与失败分支

- `Error: the server returns a status code that matches the provided options for non existing urls`：服务端对不存在路径返回 200，加 `-b 200` 或用随机路径校准。
- 任意子命令报 `No help topic for 'version'`：该版本不支持 `version` 子命令，版本以 `gobuster --help` 或包管理器为准。
- `[Error] Unable to connect to the target: ...`：目标端口不可达。

## 对应检测观测

- 与 ffuf 相同：短时间大量不存在路径请求；`<WORDLIST>` 中原词按字典顺序出现在访问日志中。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 gobuster `--help` 与 Kali Rolling 2026.3 授权靶场核对；gobuster 为 Apache-2.0 许可。
