# Web 指纹与目录（R-REC-04）

- 服务：Web（HTTP 服务） ｜ 端口：80/443 等 HTTP 端口（自定义 `<PORT>`） ｜ 动作：响应头指纹、自动指纹与目录枚举 ｜ 工具：`curl`、`whatweb`、`ffuf`、`gobuster`、`dirsearch` ｜ 适用系统与版本：curl 8.x、whatweb 0.6.x、ffuf 2.3.x、gobuster、dirsearch 0.4.x（Kali Rolling 验证） ｜ 前提：HTTP 服务可达且在授权范围内 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<WORDLIST>` ｜ 证据状态：靶场实测

## 响应头指纹

`curl -sS -D - -o /dev/null --max-time 10 -H 'Accept-Encoding: identity' http://<TARGET_IP>:<PORT>/`
条件：只需要看响应头、不关心正文时使用。
作用：`-D -` 把响应头输出到 stdout，`-o /dev/null` 丢弃正文，`--max-time` 限制总时长，`-H 'Accept-Encoding: identity'` 避免压缩干扰；`-sS` 静默但保留错误。

判读：关注 `Server`、`X-Powered-By` 等字段；同一响应里出现重复或矛盾的 `Server` 头（如框架默认头与反向代理头并存）即为指纹伪造线索。完整步骤见 [手工指纹.md](../../../../../Web安全/操作命令卡/手工指纹.md) 与 [中间件版本线索.md](../../../../../Web安全/操作命令卡/中间件版本线索.md)。

## 自动指纹

`whatweb -a 1 --log-json=- http://<TARGET_IP>:<PORT>/ 2>/dev/null`
条件：需要工具自动识别 Web 框架、中间件与生成器时使用。
作用：`-a 1` 使用最少探针，`--log-json=-` 把 JSON 结果打到 stdout，`2>/dev/null` 丢弃错误输出。

判读：识别结果（如 `Werkzeug/... Python/...`、`nginx/...`、`MetaGenerator[...]`、`X-Powered-By[...]`）中的服务器版本受伪造头影响，须回到原始响应头核对。

## 目录枚举

`ffuf -u http://<TARGET_IP>:<PORT>/FUZZ -w <WORDLIST> -noninteractive -s </dev/null`
条件：非交互环境做路径/文件枚举时使用；先保存 404 基准长度。
作用：`FUZZ` 为被替换的位置，`-w` 指定字典，`-noninteractive` 关闭交互，`-s` 静默只打印命中，`</dev/null` 关闭 stdin。
`gobuster dir -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -t 5 -q`
条件：用另一工具交叉验证目录枚举结果时使用。
作用：`dir` 为目录模式，`-t 5` 并发，`-q` 安静输出。
`dirsearch -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -q`
条件：需要第三种工具交叉、按扩展名枚举时使用。
作用：`-u` 目标，`-w` 字典，`-q` 只输出结果。

判读：命中示例 `admin`(401)、`login`(200)、`upload`(405)、`.env`(200)、`backup.zip`(200)、`redirect`(302)、`debug/exec`(200)。401/405/302 也是「路径存在」的证据，不能只保留 200；用相同 404 长度（如基准长度 207 字节这类固定值）过滤误报，软 404 站点需改用内容长度/词数校准；WAF 会返回统一 403 页，此时降低速率并用单请求确认。

## 预期输出与失败分支

- 枚举全部超时：检查目标是否限速，降低并发（`-t 1`）或换单线程 `curl` 验证。
- 命中大量相同长度条目：软 404，记录基线长度并按长度过滤。
- 目录命中出现登录/上传/注入入口：转 [Web利用链](../../../../../Web安全/操作命令卡/场景入口/Web利用链.md)。

## 对应检测观测

- 固定路径序列与高频 404/401 访问；工具默认 User-Agent（`ffuf`、`Wfuzz`、`gobuster`、`dirsearch`）。

## 来源与许可

- curl/whatweb/ffuf/gobuster/dirsearch 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
