# 上游原文清单（IEC 61850 MMS / GOOSE / SV 变电站协议）

取得时间：2026-12-24。所有文件均为按固定 tag 复制的原文，未改写、未编译、未运行；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## libIEC61850

- 来源 URL：https://github.com/mz-automation/libiec61850
- 固定 tag / 提交：`v1.6.3` / `852d5ec6b7b434e9c7ddd1869a1959482cbe41a8`（`git clone --depth 1`，`git describe --tags --always` 输出 `v1.6.3`）
- 许可：GNU General Public License v3（见 `libiec61850/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 MMS 服务能力、GOOSE/SV 帧结构、ASN.1 字段与订阅有效性判据；不编译、不在过程层抓包或注入，不复制 vendor 与二进制；现场装置行为以 PIXIT/ICD 为准

| 文件（相对本目录） | 用途 |
| --- | --- |
| `libiec61850/COPYING` | GNU GPL v3 许可全文 |
| `libiec61850/config/stack_config.h` | MMS/COTP 服务与 TLS 开关、GOOSE 重传节律与默认 APPID/优先级/VLAN、控制块可写位 |
| `libiec61850/src/goose/goose_publisher.c` | `prepareGooseBuffer()`：802.1Q 标签、EtherType 0x88B8、APPID 与长度字段组帧 |
| `libiec61850/src/goose/goose_subscriber.c` | `GooseSubscriber_create()`、`GooseSubscriber_isValid()`：默认过滤与有效性判定 |
| `libiec61850/src/goose/iec61850_goose.asn` | `IECGoosePdu` 字段定义（gocbRef、timeAllowedtoLive、stNum、sqNum、simulation 等） |
| `libiec61850/src/sampled_values/sv_publisher.c` | 默认目的 MAC、EtherType 0x88BA、APPID 0x4000 与 ASDU（svID、smpCnt、confRev） |
| `libiec61850/src/sampled_values/sv_subscriber.c` | `SVReceiver_startThreadless()` 协议过滤、`parseSVMessage()` 与订阅结构 |
