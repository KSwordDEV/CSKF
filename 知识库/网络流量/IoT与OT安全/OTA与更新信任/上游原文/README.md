# 上游原文清单：Uptane 与 TUF 分发元数据

取得时间：2026-12-24。所有文件按固定 tag 或固定提交浅克隆后原样复制，未改写、未编译、未运行；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。本目录只归档工业 OTA 分发元数据规范原文；python-tuf v7.0.1 源码已在既有 [TUF元数据验证与更新边界](../../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/README.md) 归档，本主题不重复复制。

## 1. TUF Specification

- 来源 URL：<https://github.com/theupdateframework/specification>
- 固定 tag / 提交：`v1.0.35` / `7cccae7119441aa92ec4b65f2a17104ccc03ca88`（`git clone --depth 1 --branch v1.0.35`）
- 许可：Community Specification License 1.0（见 `tuf-spec-v1.0.35/LICENSE.md`）；规范文本独立于自写 MIT 内容，引用须保留名称、版本与来源署名
- 适用条件：仅静态摘录 §5 客户端流程与 §6 仓库操作的条款；不部署仓库、不生成签名密钥、不执行客户端更新

| 文件（相对本目录） | 用途 |
| --- | --- |
| `tuf-spec-v1.0.35/tuf-spec.md` | TUF 1.0.35 规范全文，重点 §5 Detailed client workflow（1291–1576 行）与 §6 Repository operations（1577–1732 行） |
| `tuf-spec-v1.0.35/LICENSE.md` | Community Specification License 1.0 许可全文 |

## 2. Uptane 2.1.0 标准与部署最佳实践

- 来源 URL：<https://github.com/uptane/uptane.github.io>（在线阅读 <https://uptane.github.io/docs/2.1.0/standard/uptane-standard>）
- 固定提交：`bcdb93c6237d28b0a0a6fc96b3a464af78ea598d`（`git clone --depth 1`，取 `versioned_docs/version-2.1.0/` 中的 2.1.0 定版文档）
- 许可：Apache License 2.0（`LICENSE`）与 MIT License（`LICENSE-MIT`）；两者均为原文归档，不并入自写 MIT 内容的署名义务
- 适用条件：仅静态摘录 Director/Image 双仓库、ECU 版本清单、完整/部分验证与外部时间源条款；不部署仓库、不对接真实车辆或 ECU

| 文件（相对本目录） | 用途 |
| --- | --- |
| `uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md` | Uptane Standard 2.1.0 全文，重点 §5.3 仓库实现要求、§5.4 车内实现与 §5.4.4 验证流程 |
| `uptane-docs-2.1.0/versioned_docs/version-2.1.0/deployment/best-practices.md` | 2.1.0 部署最佳实践，重点 §3.1.1 外部安全时间源与时间服务器说明、§3.1.1.1–3.1.1.4 变更 |
| `uptane-docs-2.1.0/LICENSE` | Apache-2.0 许可全文 |
| `uptane-docs-2.1.0/LICENSE-MIT` | MIT 许可全文 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
