# gobuster（R-WEB-09）

- 适用系统与版本：实测 Kali Rolling 2026.3 自带 gobuster；`dir`/`vhost`/`dns` 模式存在，`gobuster version` 返回 `No help topic`（该版本无 version 子命令）。
- 前提：目标 HTTP 可访问；字典 `<WORDLIST>`。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<WORDLIST>`、`<DOMAIN>`。
- 证据状态：靶场实测（`raw/run2.txt` 的 `gobuster_dir` 段）。

## dir 模式

```bash
# dir 指定目录枚举；-u 目标地址；-w 字典；-t 5 并发；-q 静默横幅只留结果
gobuster dir -u http://<TARGET_IP>:<TARGET_PORT> -w <WORDLIST> -t 5 -q
```

实测输出：

```text
admin                (Status: 401) [Size: 13]
login                (Status: 200) [Size: 81]
upload               (Status: 405) [Size: 153]
cors                 (Status: 200) [Size: 8]
redirect             (Status: 302) [Size: 189] [--> /]
.env                 (Status: 200) [Size: 40]
backup.zip           (Status: 200) [Size: 20]
search               (Status: 200) [Size: 35]
api/user/1           (Status: 200) [Size: 54]
headers              (Status: 200) [Size: 11]
debug/exec           (Status: 200) [Size: 123]
```

判读：`upload` 返回 405 不是「不存在」——GET 不允许但路径存在，POST 才可用；`redirect` 302 显示跳转目标 `--> /`；`admin` 401 表示路径存在但需认证。`[Size: ...]` 是响应体字节数，用来识别统一错误页。

## 扩展名与排除码

```bash
# -x 追加后缀；-b 排除的状态码；-o 结果写文件；--no-progress 关闭进度条
gobuster dir -u http://<TARGET_IP>:<TARGET_PORT> -w <WORDLIST> -x php,html,txt -b 404 -t 5 --no-progress -o <OUTFILE>
```

## vhost 模式

```bash
# vhost 枚举虚拟主机：-u 指向 IP，Host 头用 FUZZ 替换；--domain 拼域名后缀
gobuster vhost -u http://<TARGET_IP>:<TARGET_PORT> -w <WORDLIST> --domain <DOMAIN> -t 5
```

## 失败输出与下一分支

- `Error: the server returns a status code that matches the provided options for non existing urls`：服务端对不存在路径返回 200，加 `-b 200` 或用随机路径校准。
- 任意子命令报 `No help topic for 'version'`：该版本不支持 `version` 子命令，版本以 `gobuster --help` 或包管理器为准。
- `[Error] Unable to connect to the target: ...`：目标端口不可达。

## 对应检测观测

- 与 ffuf 相同：短时间大量不存在路径请求；`<WORDLIST>` 中原词按字典顺序出现在访问日志中。

## 来源与许可

- gobuster 官方 `--help` 与实测；gobuster 为 Apache-2.0 许可。
