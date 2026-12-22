# DNSSEC 链与信任锚验证（R-NET-03）

- 服务：DNS 服务器（DNSSEC）
- 端口：53/udp、53/tcp（或自定义 `<PORT>`）
- 动作：为测试区签名/导出 DS，并用 delv 验证信任锚链与失败分支
- 工具：`dnssec-keygen`、`dnssec-signzone`、`dnssec-dsfromkey`、`delv`
- 适用系统与版本：BIND 9.20.x；靶场实测 9.20.31
- 前提：在自有/授权 DNS 区上进行签名与验证；不要修改他人区照
- 占位符：`<ZONE>`、`<ZONE_FILE>`、`<SIGNED_ZONE_FILE>`、`<KEY_FILE>`、`<TRUST_ANCHOR_FILE>`、`<BAD_ANCHOR_FILE>`、`<DNS_SERVER>`、`<PORT>`、`<DOMAIN>`
- 证据状态：靶场实测

## 签名与 DS

```bash
dnssec-keygen -a ECDSAP256SHA256 -n ZONE <ZONE>
```
条件：为自有测试区生成 ZSK 时使用；需要同时生成 KSK 时加 `-f KSK`。
作用：-a 指定 ECDSAP256SHA256 算法，-n ZONE 生成区域签名密钥，末尾为区名。

```bash
dnssec-signzone -S -o <ZONE> -f <SIGNED_ZONE_FILE> <ZONE_FILE>
```
条件：已有区域文件与密钥、需要生成带 RRSIG/NSEC 的签名区域时使用。
作用：-S 自动查找同区密钥，-o 指定区 origin，-f 指定签名后输出文件。

```bash
dnssec-dsfromkey <KEY_FILE>
```
条件：需要把 KSK 转成 DS 记录、提交给上级或写入信任锚时使用。
作用：dnssec-dsfromkey 从指定密钥文件计算 DS（摘要与密钥标签）。

## 验证与失败分支

```bash
delv @<DNS_SERVER> -p <PORT> -a <TRUST_ANCHOR_FILE> +root=<ZONE> www.<DOMAIN> A
```
条件：已配置信任锚文件，验证响应是否通过 DNSSEC 校验时使用。
作用：-a 指定信任锚文件，+root 指定信任锚对应的根区，其余为服务器、端口、查询名与类型。

```bash
delv @<DNS_SERVER> -p <PORT> www.<DOMAIN> A
```
条件：未配置信任锚时，用于确认 delv 的默认失败状态。
作用：不传 -a，delv 尝试默认信任锚加载。

```bash
delv @<DNS_SERVER> -p <PORT> -a <BAD_ANCHOR_FILE> +root=<ZONE> www.<DOMAIN> A
```
条件：需要验证信任锚不匹配时的链断裂告警时使用。
作用：-a 指向错误/旧信任锚文件，观察校验失败。

## 预期输出与失败分支

- 签名成功：`dnssec-signzone` 输出算法、KSK/ZSK 计数与输出文件；DS 输出形如 `<区> IN DS <keytag> 13 2 <摘要>`。
- 验证成功：`; fully validated`，随后是 `A` 记录与 `RRSIG` 行。
- 未加载信任锚：`delv: No trusted keys were loaded`。
- 信任锚错误：`;; validating <区>/DNSKEY: no valid signature found (DS)`、`;; broken trust chain resolving '<域名>/A/IN'`、`;; resolution failed: broken trust chain`。
- 区域未签名：`;; no valid RRSIG resolving ...`；服务器不支持 DNSSEC：`SERVFAIL`/`FORMERR`。

## 对应检测观测

- DNS 服务器日志中的 `dnssec` 校验失败、AXFR 与动态更新异常。
- 网络 IDS 的 DNSSEC 畸形/签名错误与版本指纹，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- DNS 机制与信任链说明见 [DNS 解析](../../DNS解析/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 BIND 9.20.31 工具集靶场实测及 `man dnssec-signzone`、`man delv`。
