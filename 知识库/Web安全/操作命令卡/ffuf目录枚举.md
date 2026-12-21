# ffuf 目录枚举（R-WEB-07）

- 适用系统与版本：实测 ffuf 2.3.0（Kali Rolling 2026.3）。
- 前提：目标 HTTP 可访问；准备 `<WORDLIST>`（SecLists 或自建字典）。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<WORDLIST>`。
- 证据状态：靶场实测（`raw/ffuf.txt`；靶场字典 18 项）。

## 基本枚举

```bash
# -u 中 FUZZ 是替换位置；-w 字典文件；-noninteractive 避免等待交互；</dev/null 切断 stdin；-s 静默进度
ffuf -u http://<TARGET_IP>:<TARGET_PORT>/FUZZ -w <WORDLIST> -noninteractive -s </dev/null
```

实测输出（靶场）：

```text
redirect
headers
.env
backup.zip
upload
cors
login
admin
api/user/1
debug/exec
search
```

与 `gobuster` 相比，`ffuf -s` 默认只输出路径，不带状态码；要筛选状态码需加 `-mc`。

## 按状态码过滤并保留完整输出

```bash
# -mc 只展示列出的状态码；-t 5 控制并发；-o 写 JSON 结果便于留档；-of json 指定格式
ffuf -u http://<TARGET_IP>:<TARGET_PORT>/FUZZ -w <WORDLIST> -mc 200,301,302,401,403,500 -t 5 -noninteractive -of json -o <OUTFILE> </dev/null
```

## 失败输出与下一分支

- 全部结果长度相同（如 404 页 207 字节）：先用 `-fs` 过滤该长度再扫，否则结果无法区分。
- 命令无输出且不退出：漏了 `-noninteractive` 或 stdin 未关闭，工具在等键盘输入。
- 连接报错 `dial tcp ... connect: connection refused`：目标端口关闭，回到端口探测。
- 命中 `admin` 401、`debug/exec` 200：分别转 [HTTP方法枚举.md](HTTP方法枚举.md) 与 [命令注入.md](命令注入.md)。

## 对应检测观测

- 访问日志中短时间内同一路径前缀大量 404；URI 中 `FUZZ` 被替换成的无效路径序列。
- 检测规则方向见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- ffuf 2.3.0 实测；ffuf 为 MIT 许可。
