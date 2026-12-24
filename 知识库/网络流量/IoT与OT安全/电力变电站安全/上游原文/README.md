# 上游原文清单：IEC 61850 电力变电站报文栈

取得时间：2026-12-24。所有文件按固定 tag 浅克隆后原样复制，未改写、未编译、未运行；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。排除 vendor、二进制与 >5 MB 文件。IEC 61850 Ed.2/2.1 标准正文为 IEC 付费标准，未取得、未归档；本目录仅保存开源实现 libIEC61850 的原文与许可，标准条款对照以公开实现与文档核对为限。

## libIEC61850

- 来源 URL：<https://github.com/mz-automation/libiec61850>（发布页 <https://libiec61850.com/>）
- 固定 tag / 提交：`v1.6.3` / `852d5ec6b7b434e9c7ddd1869a1959482cbe41a8`（`git clone --depth 1 --branch v1.6.3`）
- 许可：GNU General Public License v3（见 `libiec61850-v1.6.3/COPYING`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态摘录 61850-8-1 MMS/COTP 栈、GOOSE 与 9-2 SV 组帧及控制块字段，不编译、不运行发布/订阅程序、不在过程层网络抓包或注入；现场装置支持的服务、端口与 APPID 以 PIXIT/ICD 为准

| 文件（相对本目录） | 用途 |
| --- | --- |
| `libiec61850-v1.6.3/COPYING` | GNU GPL v3 许可全文 |
| `libiec61850-v1.6.3/config/stack_config.h` | MMS/COTP 服务与 TLS 开关、GOOSE/SV 默认 APPID/优先级/VLAN、重传节律与控制块可写位 |
| `libiec61850-v1.6.3/src/mms/iso_cotp/cotp.c` | RFC 1006 TPKT 头与 COTP TPDU 封装、分片上限 |
| `libiec61850-v1.6.3/src/mms/inc/mms_client_connection.h` | MMS 客户端连接、GetNameList/Read/Write/文件服务 API 声明 |
| `libiec61850-v1.6.3/src/goose/goose_publisher.c` | `GoosePublisher` 结构字段（goCBRef、confRev、stNum、sqNum、timeAllowedToLive、simulation）与 `prepareGooseBuffer()` 组帧 |
| `libiec61850-v1.6.3/src/goose/iec61850_goose.asn` | `IECGoosePdu` ASN.1 字段定义 |
| `libiec61850-v1.6.3/src/sampled_values/sv_publisher.c` | 9-2 SV 默认 APPID 0x4000、EtherType 0x88BA、ASDU（svID、smpCnt、confRev）封装 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
