# 上游原文清单：Uptane 2.1.0 与 python-tuf v7.0.1

取得时间：2026-12-24。文件从库内已归档的固定提交原文原样复制（来源仓库与提交见下），未改写、未编译、未运行；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。本目录只归档用于车端 OTA 机制与差异对照的原文，不并入自写 MIT 内容。

## 1. Uptane 2.1.0 标准与部署最佳实践

- 来源 URL：<https://github.com/uptane/uptane.github.io>（在线阅读 <https://uptane.github.io/docs/2.1.0/standard/uptane-standard>）
- 固定提交：`bcdb93c6237d28b0a0a6fc96b3a464af78ea598d`（`git clone --depth 1`，取 `versioned_docs/version-2.1.0/` 定版文档）
- 许可：Apache License 2.0（`LICENSE`）与 MIT License（`LICENSE-MIT`）；原文独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 Director/Image 仓库、Primary/Secondary ECU、完整/部分验证、回滚与冻结攻击条款；不部署仓库、不接真实车辆

| 文件（相对本目录） | 用途 |
| --- | --- |
| `uptane-docs-2.1.0/versioned_docs/version-2.1.0/standard/uptane-standard.md` | Uptane Standard 2.1.0 全文，重点 §5.2.3.1.1 自定义元数据（313–333 行）、§5.3.1–5.3.2 仓库（417–456 行）、§5.4 车内实现（474–494 行）、§5.4.4 验证流程（649–758 行） |
| `uptane-docs-2.1.0/versioned_docs/version-2.1.0/deployment/best-practices.md` | 2.1.0 部署最佳实践，重点外部安全时间源与完整/部分验证取舍 |
| `uptane-docs-2.1.0/LICENSE`、`LICENSE-MIT` | Apache-2.0 与 MIT 许可全文 |

## 2. python-tuf v7.0.1（差异对照源码）

- 来源 URL：<https://github.com/theupdateframework/python-tuf>
- 固定 tag / 提交：`v7.0.1` / `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`
- 许可：Apache License 2.0（`LICENSE`）与 MIT License（`LICENSE-MIT`）；原文独立归档，不并入自写 MIT 内容
- 适用条件：仅静态对照通用 TUF 客户端的加载顺序、版本回滚与过期检查，不安装、不运行

| 文件（相对本目录） | 用途 |
| --- | --- |
| `python-tuf-v7.0.1/tuf/ngclient/_internal/trusted_metadata_set.py` | `TrustedMetadataSet` 加载顺序、中间元数据、逐角色版本与回滚校验 |
| `python-tuf-v7.0.1/tuf/ngclient/updater.py` | `Updater.refresh()`、`_load_root()`/`_load_timestamp()`、`download_target()` 一致快照与缓存流程 |
| `python-tuf-v7.0.1/tuf/api/_payload.py` | 元数据模型字段、`MetaFile`/`TargetFile` 长度哈希与自定义字段语义 |
| `python-tuf-v7.0.1/LICENSE`、`LICENSE-MIT` | Apache-2.0 与 MIT 许可全文 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单，本说明文件亦不计入上游原件。
