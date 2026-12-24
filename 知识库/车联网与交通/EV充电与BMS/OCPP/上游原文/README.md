# 上游原文：ocpp-go（OCPP 1.6J / 2.0.1 协议实现）

## 来源与固定版本

| 项目 | 内容 |
| --- | --- |
| 来源仓库 | https://github.com/lorenzodonini/ocpp-go |
| 固定版本 | tag `v0.19.0` |
| 固定 commit | `a1eec917af884db0585752f909a61893aa667480`（2025-02-02T16:16:07+01:00） |
| 取得时间 | 2026-12-24 |
| 取得方式 | PowerShell `git clone --branch v0.19.0 --depth 1` 到 `work/20261223-orchestrator/tmp/b32/ocpp-go`，选取文件复制到本目录 |
| 许可 | MIT（保留原始 `ocpp-go-v0.19.0/LICENSE`） |
| 归档性质 | 独立归档，供引用核对；本主题自写内容采用 MIT，上游许可为 MIT，版权声明随 `LICENSE` 保留 |

## 文件清单与用途

| 相对路径 | 上游位置 | 说明 |
| --- | --- | --- |
| `ocpp-go-v0.19.0/ws/websocket.go` | 仓库同路径 | WebSocket 服务端/客户端、TLS 配置（`NewTLSServer` 的 `ClientAuth`、`ServeTLS`）、子协议协商、请求路由与桩 ID 提取 |
| `ocpp-go-v0.19.0/ocppj/ocppj.go` | 仓库同路径 | OCPP-J 端点：JSON-RPC 四元素数组封包、CALL / CALL_RESULT / CALL_ERROR 处理、超时与待处理请求表 |
| `ocpp-go-v0.19.0/ocpp1.6/core/authorize.go` | 仓库同路径 | OCPP 1.6 `Authorize` 请求/响应结构与 `IdTagInfo` |
| `ocpp-go-v0.19.0/ocpp1.6/core/start_transaction.go` | 仓库同路径 | OCPP 1.6 `StartTransaction` 请求/响应、`StartTransactionConfirmation` 的 `IdTagInfo`/`TransactionId` |
| `ocpp-go-v0.19.0/ocpp1.6/core/remote_start_transaction.go` | 仓库同路径 | OCPP 1.6 `RemoteStartTransaction` / `RemoteStopTransaction` 请求响应结构 |
| `ocpp-go-v0.19.0/ocpp2.0.1/iso15118/install_certificate.go` | 仓库同路径 | OCPP 2.0.1 安全扩展 `InstallCertificate` 请求（`certificateType`、`certificate`）与响应（`status`、`statusInfo`） |
| `ocpp-go-v0.19.0/LICENSE` | 仓库同路径 | MIT 许可原文 |

## 选取与排除范围

- 仅选取与 OCPP 1.6J/2.0.1 报文格式、安全配置（Security Profile 1/2 的 TLS 与 BasicAuth 入口）及证书轮换字段直接相关的 6 个源文件与 LICENSE。
- 排除 vendor 目录、消息示例/测试数据、生成的文档与图片、体积大于 5 MB 的文件。
- 未归档 `ocpp1.6/types/security_extension.go` 等类型定义文件；主文档中引用的 `types.StatusInfo` 属于上游 `ocpp1.6/types` 包，仅作文字说明，不提供本地文件链接。
- `ws/websocket.go` 中出现的 `SecurityProfile` 枚举值与配置校验属于 1.6/2.0.1 公共传输层，正文按文件内实际常量和函数名引用。

## 校验方式

本目录 `SHA256SUMS.txt` 记录已复制文件的 SHA-256（格式 `<hash>  <相对路径>`），取得日期 2026-12-24。复核可在 Windows PowerShell 中执行：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $hash, $rel = $_ -split '  ', 2
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $rel).Hash.ToLower()
    if ($actual -ne $hash) { Write-Warning "Mismatch: $rel" }
}
```

## 适用条件

- 文本摘录仅用于解释 OCPP 报文结构与检测字段，不构成对任何真实充电运营平台的测试授权。
- 版本差异：OCPP 1.6J 与 2.0.1 的动作名、字段名与安全配置语义不同；本目录文件不能混用到其他版本。
- 已知缺口：标准原文（OCPP 1.6 Edition 2 / 2.0.1 规范 PDF）未归档；开源参考实现只覆盖协议编解码与部分安全入口，不代表完整合规实现。
