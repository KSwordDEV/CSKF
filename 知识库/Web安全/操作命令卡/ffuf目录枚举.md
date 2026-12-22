# ffuf 目录枚举（R-WEB-07）

- 服务：HTTP Web 站点（路径与目录） ｜ 端口：HTTP `<PORT>` ｜ 动作：以 `FUZZ` 占位做目录/路径枚举，并按状态码筛选留档 ｜ 工具：`ffuf` ｜ 适用系统与版本：ffuf 2.x（核对 2.3.0，Kali Rolling 2026.3） ｜ 前提：目标 HTTP 可访问；准备 `<WORDLIST>`（SecLists 或自建字典） ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<WORDLIST>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## 基本枚举

`ffuf -u http://<TARGET_IP>:<PORT>/FUZZ -w <WORDLIST> -noninteractive -s </dev/null`
条件：需要快速列出目标存在的路径时使用。
作用：-u 中 `FUZZ` 是替换位置，-w 指定字典，-noninteractive 避免等待交互，`</dev/null` 切断 stdin，-s 静默进度只输出命中的路径文本。

与 `gobuster` 相比，`ffuf -s` 默认只输出路径，不带状态码；要按状态码筛选需加 `-mc`。

## 按状态码过滤并保留完整输出

`ffuf -u http://<TARGET_IP>:<PORT>/FUZZ -w <WORDLIST> -mc 200,301,302,401,403,500 -t 5 -noninteractive -of json -o <OUTFILE> </dev/null`
条件：需要只保留指定状态码并把结果写成结构化文件时使用。
作用：-mc 只展示列出的状态码，-t 5 控制并发，-of json 指定输出格式，-o 写入 `<OUTFILE>`。

## 预期输出与失败分支

- 全部结果长度相同（如统一 404 页）：先用 `-fs` 过滤该长度再扫，否则结果无法区分。
- 命令无输出且不退出：漏了 `-noninteractive` 或 stdin 未关闭，工具在等键盘输入。
- 连接报错 `dial tcp ... connect: connection refused`：目标端口关闭，回到端口探测。
- 命中 401/405 路径转 [HTTP方法枚举.md](HTTP方法枚举.md)；命中疑似命令执行路径转 [命令注入.md](命令注入.md)。

## 对应检测观测

- 访问日志中短时间内同一路径前缀大量 404；URI 中 `FUZZ` 被替换成的无效路径序列。
- 检测规则方向见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 ffuf 2.3.0（Kali Rolling 2026.3）与授权靶场核对；ffuf 为 MIT 许可。
