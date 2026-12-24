# 上游原文：iso15118（ISO 15118-2/-20 协议栈参考实现）

## 来源与固定版本

| 项目 | 内容 |
| --- | --- |
| 来源仓库 | https://github.com/ecog-io/iso15118 |
| 固定版本 | tag `0.9.0` |
| 固定 commit | `018745e49aeff21c447b49744ce417b4c3a8e02b`（2022-08-26） |
| 取得时间 | 2026-12-24 |
| 取得方式 | PowerShell `git clone --branch 0.9.0 --depth 1` 到 `work/20261223-orchestrator/tmp/b32/iso15118`，选取文件复制到本目录 |
| 许可 | Apache-2.0（保留原始 `iso15118-0.9.0/LICENSE`） |
| 归档性质 | 独立归档，不并入自写 MIT 内容；自写文档仅作机制引用与摘录，未复制上游代码逻辑到自写代码 |

## 文件清单与用途

| 相对路径 | 上游位置 | 说明 |
| --- | --- | --- |
| `iso15118-0.9.0/iso15118/shared/messages/sdp.py` | 仓库同路径 | SECC 发现协议（SDP）：UDP 15118、payload 类型 `0x9000`/`0x9001`、安全/传输位、请求与响应长度 |
| `iso15118-0.9.0/iso15118/shared/messages/v2gtp.py` | 仓库同路径 | V2GTP 8 字节头、协议版本与反码、负载类型枚举、消息解析与封装 |
| `iso15118-0.9.0/iso15118/shared/security.py` | 仓库同路径 | TLS 上下文（单向/双向证书）、证书链校验 `verify_certs`、XMLDSig 签名/验签、私钥加解密、Plug & Charge 证书结构辅助 |
| `iso15118-0.9.0/iso15118/shared/messages/iso15118_2/body.py` | 仓库同路径 | ISO 15118-2 消息体：`PaymentDetailsReq/Res`、`AuthorizationReq/Res`、`CertificateInstallationReq/Res`、`CertificateUpdateReq/Res` 等字段 |
| `iso15118-0.9.0/iso15118/shared/comm_session.py` | 仓库同路径 | 通信会话状态机、SDP/TLS 建立、V2G 消息收发、超时与重连 |
| `iso15118-0.9.0/iso15118/secc/comm_session_handler.py` | 仓库同路径 | SECC 侧新会话处理、SDP 响应选择、TLS 上下文装配与初始事件 |
| `iso15118-0.9.0/LICENSE` | 仓库同路径 | Apache-2.0 许可原文（含 NOTICE 要求） |

## 选取与排除范围

- 选取 SDP、V2GTP、TLS/证书/签名、ISO 15118-2 关键消息体、会话状态机与 SECC 会话入口 6 个源文件。
- 排除 `iso15118/shared/messages/iso15118_20` 下全部 0.9.0 版本的 -20 消息实现（本仓库 0.9.0 对 -20 支持有限，正文会明确区分）、`EXIcodec/EXICodec.jar`（第三方二进制，超过 5 MB 且不适合作为文本归档）、测试用例、证书/密钥样例、图示与文档。
- `pyslac`（HomePlug Green PHY SLAC 实现，仓库 https://github.com/ecog-io/pyslac，tag `v0.4.0`，commit `308fe0626c0fee35c16ed6f348eb36ef77fab7e5`，取得日期 2026-12-24）尝试克隆后未见 `LICENSE`/`COPYING` 文件，故未归档其源码，仅在主文档缺口部分说明，不提供本地链接。
- ISO 15118-2/-3/-20 标准原文（ISO/IEC 版权）未归档。

## 校验方式

`SHA256SUMS.txt` 记录已复制文件的 SHA-256（格式 `<hash>  <相对路径>`），取得日期 2026-12-24。复核命令同其他批次：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $hash, $rel = $_ -split '  ', 2
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $rel).Hash.ToLower()
    if ($actual -ne $hash) { Write-Warning "Mismatch: $rel" }
}
```

## 适用条件

- Apache-2.0 要求保留版权与许可声明；本目录仅作原文归档，不修改上游文件。
- 0.9.0 是 2022 年快照，未覆盖 ISO 15118-20 全部特性（如 TLS 1.3 细节、完整 ScheduleExchange 等），引用时须以文件实际内容为准。
- 摘要摘录仅用于协议机制与检测观测说明，不构成对真实充电桩/车辆进行互操作测试或攻击的授权。
