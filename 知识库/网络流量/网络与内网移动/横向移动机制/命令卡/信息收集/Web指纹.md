# Web 指纹与目录（R-REC-04）

- 适用系统与版本：实测 curl 8.22.0、whatweb 0.6.4、ffuf 2.3.0、gobuster、dirsearch 0.44（Kali Rolling 2026.3）。
- 前提：HTTP 服务可达且在授权范围内。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<WORDLIST>`。
- 证据状态：靶场实测（`raw/run1.txt`、`raw/run2.txt`、`raw/run3.txt`、`raw/ffuf.txt`；卡原件在 `知识库/Web安全/操作命令卡/`）。

## 响应头指纹

```bash
# 只看头；-D - 输出响应头，-o /dev/null 丢弃正文
curl -sS -D - -o /dev/null --max-time 10 -H 'Accept-Encoding: identity' http://<TARGET_IP>:<TARGET_PORT>/
```

实测头中含 `Server: Werkzeug/3.1.9 Python/3.14.8` 与伪造的 `Server: nginx/1.24.0`、`X-Powered-By: Flask`、`X-Lab-Version: 1.2`；识别到重复头即为指纹伪造线索。完整步骤见 [手工指纹.md](../../../../../Web安全/操作命令卡/手工指纹.md) 与 [中间件版本线索.md](../../../../../Web安全/操作命令卡/中间件版本线索.md)。

## 自动指纹

```bash
# -a 1 使用最少的探针；--log-json 保存结果
whatweb -a 1 --log-json=- http://<TARGET_IP>:<TARGET_PORT>/ 2>/dev/null
```

实测识别出 `Werkzeug/3.1.9 Python/3.14.8`、`nginx/1.24.0`、`MetaGenerator[LabCMS 1.2]`、`X-Powered-By[Flask]`；输出中的服务器版本受伪造头影响，须回到原始响应头核对。

## 目录枚举

```bash
# 先保存 404 基准长度；ffuf 非交互需 -noninteractive 并关闭 stdin；-s 静默只打印命中
ffuf -u http://<TARGET_IP>:<TARGET_PORT>/FUZZ -w <WORDLIST> -noninteractive -s </dev/null
gobuster dir -u http://<TARGET_IP>:<TARGET_PORT> -w <WORDLIST> -t 5 -q
dirsearch -u http://<TARGET_IP>:<TARGET_PORT> -w <WORDLIST> -q
```

实测命中：`admin`(401)、`login`(200)、`upload`(405)、`search`(200)、`.env`(200)、`backup.zip`(200)、`api/user/1`(200)、`headers`(200)、`cors`(200)、`redirect`(302)、`debug/exec`(200)。

判读：

- 401/405/302 也是「路径存在」的证据，不能只保留 200。
- 用相同 404 长度（207 字节）过滤误报；软 404 站点需改用内容长度/词数校准。
- WAF 会返回统一 403 页；此时降低速率并用单请求确认。

## 失败输出与下一分支

- 枚举全部超时：检查目标是否限速，降低并发（`-t 1`）或换单线程 `curl` 验证。
- 命中大量相同长度条目：软 404，记录基线长度并按长度过滤。
- 目录命中出现登录/上传/注入入口：转 [Web利用链](../../../../../Web安全/操作命令卡/场景入口/Web利用链.md)。

## 对应检测观测

- 固定路径序列与高频 404/401 访问；工具默认 User-Agent（`ffuf`、`Wfuzz`、`gobuster`、`dirsearch`）。

## 来源与许可

- curl/whatweb/ffuf/gobuster/dirsearch 实测；工具许可按各自上游仓库。
