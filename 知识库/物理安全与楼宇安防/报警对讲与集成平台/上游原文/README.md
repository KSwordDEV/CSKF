# 上游原文说明（R-DEEP-156 报警对讲与集成平台机制拆解）

本目录保存入侵报警（Envisalink TPI / CID / DSC 本地帧）与 SIP 对讲（注册、INVITE/SDP/PRACK、DTMF）机制拆解引用的上游源码与 SIP 标准全文。所有原件保持原始字节不变，SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。MIT 以外的材料（BSD-3-Clause、Internet Society 版权 RFC）独立归档，不并入自写 MIT 内容。

## 来源、固定版本与许可

- **pyenvisalink**（MIT，[LICENSE.txt](pyenvisalink/LICENSE.txt)）：
  - 仓库：<https://github.com/ufodone/pyenvisalink>
  - 固定 commit：`e0f10cf2d7eafb56d620904a280af3d93e559c8b`
  - 取得时间：2026-12-24
  - 归档文件（位于 `pyenvisalink/` 子目录，文件名保持包内原名）：
    - [pyenvisalink/honeywell_client.py](pyenvisalink/honeywell_client.py)：`handle_realtime_cid_event` 解析 CID 限定符/事件码/分区/防区或用户。
    - [pyenvisalink/honeywell_envisalinkdefs.py](pyenvisalink/honeywell_envisalinkdefs.py)：`evl_CID_Qualifiers`、`evl_ArmDisarm_CIDs`、`evl_CID_Events` 码表。
    - [pyenvisalink/dsc_envisalinkdefs.py](pyenvisalink/dsc_envisalinkdefs.py)：DSC TPI `evl_Commands`、`evl_ArmModes`、`evl_ResponseTypes`（如 601/602/700/750/655）。
    - [pyenvisalink/dsc_client.py](pyenvisalink/dsc_client.py)：TPI 校验和与组帧、`handle_partition_state_change`、`handle_zone_bypass_update` 位域解析。
    - [pyenvisalink/envisalink_base_client.py](pyenvisalink/envisalink_base_client.py)：TCP 长连接、按 LF（字节 `0x0A`）读行（单次读取 5 秒超时）、按 CRLF 结尾写帧与日志脱敏 `scrub_sensitive_data`。
- **baresip**（BSD-3-Clause，[LICENSE](baresip/LICENSE)，独立归档，不并入自写 MIT 内容）：
  - 仓库：<https://github.com/baresip/baresip>
  - 固定 commit：`f2845b1c8cc999616385110c8274383e79e5993f`
  - 取得时间：2026-12-24
  - 归档文件：[src/reg.c](baresip/src/reg.c)（`reg_register` 与 `rwait` 随机注册间隔）、[src/call.c](baresip/src/call.c)（`call_connect`、`call_answer` PRACK 门控、`call_send_digit` 与 `send_dtmf_info`）、[src/account.c](baresip/src/account.c)（`dtmfmode_decode` 账号 DTMF 模式配置解析）。
- **IETF RFC 3261**（Internet Society (2002) All Rights Reserved，见 [IETF/LICENSE-NOTICE.txt](IETF/LICENSE-NOTICE.txt)，独立归档，不并入自写 MIT 内容）：
  - 来源：<https://www.rfc-editor.org/rfc/rfc3261.txt>（2002-06，标准固定编号无源码 commit）
  - 取得时间：2026-12-24
  - 归档文件：[IETF/rfc3261.txt](IETF/rfc3261.txt)：SIP 注册（§10）、INVITE/SDP（§13）与 401/407 认证（§22、§20.27、§20.44）条款核对。勘误：RFC 3261 §20.2 实为 `Accept-Encoding`；`100rel` 令牌仅在 RFC 3261 示例（L2649、L9845）出现，PRACK 方法与 100rel 扩展由 RFC 3262 定义（RFC 3262 正文未归档，相关条款写卡时核对）。
