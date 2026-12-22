# 代理环境与 proxychains 链检查（R-NET-02）

- 服务：SOCKS/HTTP 代理链
- 端口：代理监听端口（如 `<PROXY_PORT>`）
- 动作：检查环境中的代理变量、proxychains 配置并验证链式转发
- 工具：`env`、`proxychains4`、`curl`、`printf`
- 适用系统与版本：proxychains-ng 4.x；靶场实测 4.17
- 前提：本机可运行 proxychains4；代理服务已启动并授权使用
- 占位符：`<PROXY_HOST>`、`<PROXY_PORT>`、`<TARGET_IP>`、`<PORT>`、`<PC_CONF>`
- 证据状态：靶场实测

## 代理变量与配置文件

```bash
env | grep -i _proxy
```
条件：检查当前会话是否设置 HTTP_PROXY/HTTPS_PROXY/ALL_PROXY 等变量时使用。
作用：env 输出全部环境变量，grep -i 忽略大小写过滤 `_proxy` 子串。

```bash
grep -v '^#' /etc/proxychains4.conf
```
条件：查看系统默认 proxychains 配置（链模式与 [ProxyList]）时使用。
作用：-v 过滤掉注释行，只保留有效配置。

```bash
printf 'strict_chain\nproxy_dns\n[ProxyList]\nsocks5 <PROXY_HOST> <PROXY_PORT>\n' > <PC_CONF>
```
条件：需要为本次任务准备独立代理链配置、不修改系统默认配置时使用。
作用：printf 写入链模式 strict_chain、proxy_dns（让 DNS 也走代理）与 socks5 代理列表到 <PC_CONF>。

## 链式转发验证

```bash
proxychains4 -f <PC_CONF> curl -s http://<TARGET_IP>:<PORT>/
```
条件：通过指定代理链访问目标时使用；目标可达且代理支持 CONNECT 时成功。
作用：-f 指定 proxychains 配置文件，后面的 `curl -s` 作为被代理命令执行。

```bash
proxychains4 -f <PC_CONF> curl -s http://<TARGET_IP>:1/
```
条件：用于观察代理无法连接目标端口时的错误回显时使用。
作用：目标改为不可达端口，观察代理链失败输出。

## 预期输出与失败分支

- 正常链：`[proxychains] config file found: ...`、`preloading ...libproxychains.so.4`、`[proxychains] Strict chain ... <PROXY_HOST>:<PROXY_PORT> ... <TARGET_IP>:<PORT> ... OK`，随后输出目标响应，`rc=0`。
- 目标不可达：`Strict chain ... <TARGET_IP>:1 <--socket error or timeout!`，curl `rc=7`。
- 代理未监听：连接代理被拒或 timeout；检查 `ss -ltnp` 与代理进程。
- 配置文件语法错误：`proxychains: can't read configuration file` 或 chain 模式警告；检查 `[ProxyList]` 与代理类型（socks4/socks5/http）。

## 对应检测观测

- 代理端日志中的 CONNECT 目标与失败原因、代理链跳转次数。
- 经代理的横向访问与会话，见 [C2 流量与协议特征检测映射](../../控制通道与远程任务/C2流量与协议特征/检测映射.md)。
- 代理流量与 DNS 泄漏检测，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 proxychains-ng 4.17 靶场实测及 `man proxychains4.conf`。
