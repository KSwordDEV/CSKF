# DNS 动态更新检查（R-NET-03）

- 服务：DNS 服务器（动态更新）
- 端口：53/udp、53/tcp（或自定义 `<PORT>`）
- 动作：检查 nsupdate 是否允许无密钥/TSIG 更新并验证更新结果
- 工具：`nsupdate`、`tsig-keygen`、`dig`
- 适用系统与版本：BIND 9.20.x；靶场实测 9.20.31
- 前提：仅在自有测试区上验证动态更新；未授权区禁止写入
- 占位符：`<DNS_SERVER>`、`<PORT>`、`<DOMAIN>`、`<NEW_HOST>`、`<NEW_IP>`、`<TSIG_NAME>`、`<TSIG_SECRET>`、`<UPDATE_FILE>`
- 证据状态：靶场实测

## 生成 TSIG 与更新文件

```bash
tsig-keygen -a hmac-sha256 <TSIG_NAME>
```
条件：需要在服务端配置动态更新密钥时使用；生成结果包含 key 名、algorithm 与 secret。
作用：-a 指定 HMAC 算法，参数为密钥名称。

```bash
printf 'server <DNS_SERVER> <PORT>\nupdate add <NEW_HOST>.<DOMAIN> 300 A <NEW_IP>\nsend\n' > <UPDATE_FILE>
```
条件：准备 nsupdate 输入文件，向指定服务器添加一条 A 记录时使用。
作用：`server` 指定目标与端口，`update add` 指定记录名/TTL/类型/值，`send` 提交事务。

## 执行更新

```bash
nsupdate -y hmac-sha256:<TSIG_NAME>:<TSIG_SECRET> < <UPDATE_FILE>
```
条件：服务端已配置 TSIG 密钥且允许更新该区时使用。
作用：-y 指定 `算法:密钥名:密钥`，标准输入从 <UPDATE_FILE> 读取 server/update/send 指令。

```bash
nsupdate < <UPDATE_FILE>
```
条件：验证未签名动态更新是否被拒绝时使用；不要对生产区执行。
作用：不带 -y，仅发送未签名更新请求。

```bash
dig @<DNS_SERVER> -p <PORT> <NEW_HOST>.<DOMAIN> A +short
```
条件：更新前后确认记录值是否变化时使用。
作用：@ 指定 DNS 服务器，-p 端口，+short 只输出地址。

## 预期输出与失败分支

- 无 TSIG：`update failed: REFUSED`；若区存在泛解析，查询新名字可能先返回泛解析地址。
- 有 TSIG：`nsupdate` `rc=0`，随后 `dig +short` 返回 `<NEW_IP>`。
- 服务端日志：未授权时 `update '<区>/IN' denied`；成功时 `updating zone '<区>/IN': adding an RR at '<NEW_HOST>.<域>' A <NEW_IP>`。
- 密钥错误：`TSIG error: BADKEY`/`BADSIG` 或 `update failed: NOTAUTH`；区名错误/权限不足：`REFUSED`/`NOTZONE`。
- 更新成功不保证记录已持久化，需检查服务器配置是否允许写入并保存区域文件。

## 对应检测观测

- BIND 日志中的 `update ... denied`、成功 `adding an RR`、TSIG key 名。
- 域名记录被异常修改与动态更新源地址，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 内网 DNS 篡改/投毒横向场景，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 BIND 9.20.31 工具集靶场实测及 `man nsupdate`、`man tsig-keygen`。
