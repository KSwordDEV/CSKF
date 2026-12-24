# 上游原文说明：Asterisk 20.9.3 PJSIP/WebRTC 配置样本

本目录归档 `代码卡/Asterisk_PJSIP与WebRTC媒体配置.md` 引用的 Asterisk 20.9.3 原生配置样本与命令行源码，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源：Asterisk 20.9.3

- 仓库：`https://github.com/asterisk/asterisk.git`（官方 GitHub 镜像）
- 固定标签：`20.9.3`，提交 `c5e30b7e157b67ec6dba64d3b1a3a3cac907e524`（2024-09-05，`git clone --depth 1 --branch 20.9.3 --single-branch`）
- 取得方式：浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU General Public License v2（含 Asterisk 模块链接例外说明），原文见 [asterisk-20.9.3/LICENSE](asterisk-20.9.3/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；GPL 原文保留，引用与再分发须遵守 GPL-2.0 及 Asterisk 例外条款

| 文件 | 内容 |
| --- | --- |
| [asterisk-20.9.3/configs/samples/pjsip.conf.sample](asterisk-20.9.3/configs/samples/pjsip.conf.sample) | PJSIP 配置样本：transport（udp/tcp/tls/ws/wss/flow）、endpoint/auth/aor、`webrtc=yes` 及 DTLS/ICE/AVPF/SRTP 字段说明 |
| [asterisk-20.9.3/configs/samples/extensions.conf.sample](asterisk-20.9.3/configs/samples/extensions.conf.sample) | 拨号计划样本：context 与 `exten =>`/`same =>` 语法、`Dial(PJSIP/...)` 用法 |
| [asterisk-20.9.3/configs/samples/rtp.conf.sample](asterisk-20.9.3/configs/samples/rtp.conf.sample) | RTP 全局配置：`rtpstart`/`rtpend`、`strictrtp`、`srtpreplayprotection`、`icesupport`、`stunaddr` |
| [asterisk-20.9.3/main/asterisk.c](asterisk-20.9.3/main/asterisk.c) | CLI 用法与选项解析：`-C <configfile>` 指定配置、`-t` 实际为录音缓存选项而非配置校验（见 `show_usage` 与 `getopt` 分支） |
| [asterisk-20.9.3/LICENSE](asterisk-20.9.3/LICENSE) | GPL-2.0 与 Asterisk 链接例外说明 |

## 说明

- 本卡以 Asterisk 20.9.3（20 LTS 线）样本核对字段；Asterisk 18 LTS 的同名 `pjsip.conf` 字段在卡内按 20.9.3 样本注释说明，未单独归档 18 源码。
- 样本中的默认示例值（如 `6001`、`secret`、`192.0.2.1`）仅作上游示例；卡片中以尖括号占位符替代，不用于真实部署。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
