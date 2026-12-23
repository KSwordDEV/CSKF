# 本地解析器对照实验

本目录包含三组可复现实验，用于比较 Node.js/llhttp 与 h11 对同一组 HTTP/1.1 原始请求的定界行为。全部脚本只监听 `127.0.0.1:18080`，不访问外部网络，不读取真实凭据或站点数据。

## 环境

- Linux 或 WSL2；本次测试环境为 WSL Ubuntu 24.04.4，内核 `6.18.58.1-microsoft-standard-WSL2`。
- Python 3.10+（本次 3.12.3）；h11 从 [上游原文](../上游原文/h11/h11/_connection.py) 源码直接加载，不需要安装。
- Node.js 18+（本次 18.19.1，内置 llhttp 6.1.0）。

## 脚本

| 脚本 | 作用 | 是否监听端口 |
| --- | --- | --- |
| `node_server.js` | 最小 Node HTTP 服务器，把解析到的请求和 `clientError` 写入 JSONL | 是，`127.0.0.1:18080` |
| `node_matrix.py` | 启动/停止 Node 服务器，发送九组原始请求，打印状态码与日志 | 由脚本启动 |
| `h11_matrix.py` | 用归档 h11 源码逐事件解析同一组请求 | 否 |
| `framing_compare.py` | 比较“按 CL 的简化前端”和“按 TE 的 h11 后端”对同一字节流的切分 | 否 |

## 运行

在本目录执行：

```bash
mkdir -p raw
python3 node_matrix.py > raw/node_run1.txt 2>&1
python3 h11_matrix.py > raw/h11_run1.txt 2>&1
python3 framing_compare.py > raw/framing_run1.txt 2>&1
```

`node_matrix.py` 会在结束时终止 Node 服务器；`raw/` 与 `node_requests.jsonl` 已被 `.gitignore` 忽略，不提交。

## 预期要点

- 正常 `Content-Length` 请求：Node 返回 200；h11 输出 `Request`、`Data`、`EndOfMessage`。
- CL+TE 同现：Node 返回 400（`HPE_UNEXPECTED_CONTENT_LENGTH`）；h11 按 TE 读取空 chunked body，不报错。
- 重复 `Content-Length`：Node 返回 400；h11 接受相同值并读取第一个长度。
- `Transfer-Encoding: xchunked`、冒号前空格、`chunked, gzip`：两者都拒绝，但错误类型/状态不同。
- `Content-Length: 0` 后接第二条请求：Node 解析为两条请求；h11 在 `PAUSED` 后把剩余字节留在 `trailing_data`。
- `framing_compare.py` 应输出：前端按 CL 看到一条 `POST /upload`，body 含 `0\r\n\r\nGET /admin...`，`remainder` 为空；后端按 TE 看到 `POST /upload` 与 `GET /admin` 两条请求；追加 victim 后后端看到三条请求。

## 证据边界

- 实验只验证解析器行为，不验证某个代理、CDN、WAF 或应用服务器的生产行为。
- Node 18.19.1 自带 llhttp 6.1.0，归档的 llhttp HEAD 更新；错误码可能随版本变化，先核对 `process.versions.llhttp`。
- h11 是协议库，不是完整服务器；连接关闭与复用由使用它的框架决定。
- 未覆盖 HTTP/2、obs-fold、chunk 扩展、trailer、TLS 终结与缓存键。

返回 [专题首页](../README.md)。
