# 证件主题上游原文说明

本目录归档 [R-DEEP-144 机制与源码摘录](ICAO9303-Part11/README.md) 所依据的开源上游原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `ICAO9303-Part11/` | `smartcard-go/icao9303`，<https://github.com/smartcard-go/icao9303> | `1dadf77e9f17224abfad7e54cae02a22174c0bd4` | MIT（`ICAO9303-Part11/LICENSE`） | 独立归档，不并入自写 MIT 内容；仅作 ICAO 9303 Part 11 机制与数据结构的静态摘录 |

## 文件说明

- `ICAO9303-Part11/icao9303.go`：AID `A0000002471001`、EF/DG 文件标识符常量、`Card.Authenticate` 协议协商、`Card.readRawOn` 分块读取与 `READ BINARY (0xB1)` 偏移处理。
- `ICAO9303-Part11/bac.go`：`performBAC` 与 `buildBACMutualAuth`，对应 ICAO Doc 9303 Part 11 §4.3 的 3DES-CBC + Retail MAC 双向认证与会话密钥派生。
- `ICAO9303-Part11/pace.go`：`PasswordRef`、`ParseCardAccess`、`bestPACE`、`performPACE`、`paceAuthToken`，对应 §4.4 与 §4.4.4 的 PACE-ECDH-GM 四步握手。
- `ICAO9303-Part11/sm.go`：`smSession.Transmit`/`wrap`/`unwrap`，对应 §9.8.6 与 §9.8.6.1 的 Secure Messaging 封装与 fail-closed MAC 校验。
- `ICAO9303-Part11/lds.go`：`ParseCOM`、`ParseDG1`、`ParseDG2`、`extractFaceFromBDB`、`ParseDG11`、`ParseDG12`，BER-TLV 标签到 DG 编号映射及 ISO/IEC 19794-5 人脸 BDB 解析。
- `ICAO9303-Part11/sod.go`：`ParseSOD`、`SOD.Verify`、`LoadCSCA`，对应 §5.2 Passive Authentication 的 CMS 签名、DG 摘要比对与 CSCA/DSC 信任链装载。

## 排除范围与校验

未复制外部依赖实现（`internal/proto/`、`emrtdtest/`、`cmd/icao9303/`）、测试向量与构建脚本；单文件均小于 5 MB。该实现不包含 EAC（芯片认证与终端认证），EAC 相关条款不在本目录静态摘录范围内。

复验方式：在本目录运行 `Get-FileHash -Algorithm SHA256` 逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
