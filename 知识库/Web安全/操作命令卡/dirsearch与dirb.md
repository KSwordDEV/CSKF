# dirsearch 与 dirb（R-WEB-11）

- 适用系统与版本：实测 dirsearch 0.4.4（Kali Rolling 2026.3）；dirb 未在本批实测。
- 前提：目标 HTTP 可访问；字典 `<WORDLIST>`。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<WORDLIST>`。
- 证据状态：dirsearch 为靶场实测（`raw/run3.txt`）；dirb 部分为文档核对。

## dirsearch

```bash
# -u 目标；-w 自定义字典（省略则用内置字典）；-t 5 线程；--no-color 去 ANSI；-q 只输出命中结果
dirsearch -u http://<TARGET_IP>:<TARGET_PORT> -w <WORDLIST> -t 5 --no-color -q
```

实测输出：

```text
[09:57:25] 401 -    13B - http://127.0.0.1:8080/admin
[09:57:25] 405 -   153B - http://127.0.0.1:8080/upload
[09:57:25] 200 -    81B - http://127.0.0.1:8080/login
[09:57:25] 200 -    35B - http://127.0.0.1:8080/search
[09:57:25] 200 -    40B - http://127.0.0.1:8080/.env
[09:57:25] 302 -   189B - http://127.0.0.1:8080/redirect  ->  /
[09:57:25] 200 -     8B - http://127.0.0.1:8080/cors
[09:57:25] 200 -    54B - http://127.0.0.1:8080/api/user/1
[09:57:25] 200 -    20B - http://127.0.0.1:8080/backup.zip
[09:57:25] 200 -    11B - http://127.0.0.1:8080/headers
[09:57:25] 200 -   123B - http://127.0.0.1:8080/debug/exec
```

判读要点：dirsearch 默认会按响应体大小排除「所有请求同一大小」的误报；`/redirect` 的 `-> /` 表示 302 目标。结果按发现顺序输出，没有排序，需按状态码分类整理。

## dirb（文档核对，未在靶场运行）

```bash
# dirb 的写法：-o 保存输出；-S 静默不显示 404；-r 不递归
dirb http://<TARGET_IP>:<TARGET_PORT>/ <WORDLIST> -S -r -o <OUTFILE>
```

`dirb` 使用内置字典 `/usr/share/dirb/wordlists/`，参数与 dirsearch 不同：`-X` 追加扩展名，`-a` 指定 User-Agent。具体参数以 `dirb -h` 为准。

## 失败输出与下一分支

- 结果为空但目标有响应：确认服务端是否对 404 返回 200。
- 报 `connect ECONNREFUSED`：端口不可达或服务已停止。
- 命中 405/401 的路径要分别验证：405 可能只是方法限制，401 需认证。

## 对应检测观测

- 与 ffuf/gobuster 相同：短时间高频 404/401；可对照 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md) 中的 http 规则。

## 来源与许可

- dirsearch 0.4.4 实测；dirsearch 为 MIT 许可；dirb 为 GPL 许可。
