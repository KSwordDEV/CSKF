# 上游原文：vanetza 与 ieee1609dot2js（V2X 消息与 IEEE 1609.2 签名）

## 来源与固定版本

### vanetza

| 项目 | 内容 |
| --- | --- |
| 来源仓库 | https://github.com/riebl/vanetza |
| 固定版本 | tag `v26.09` |
| 固定 commit | `a7cacc1879f3e2124dfb8ef2d83886b1e82d3b36`（2026-09-07T14:04:26+02:00） |
| 取得时间 | 2026-12-24 |
| 取得方式 | PowerShell `git clone --branch v26.09 --depth 1` 到 `work/20261223-orchestrator/tmp/b32/vanetza`，选取文件复制到本目录 |
| 许可 | LGPL-3.0-or-later（仓库根 `LICENSE.md` 同时包含 LGPLv3 与 GPLv3 文本，归档原文保留） |
| 归档性质 | 独立归档，不并入自写 MIT 内容 |

### ieee1609dot2js

| 项目 | 内容 |
| --- | --- |
| 来源仓库 | https://github.com/fillabs/ieee1609dot2js |
| 固定版本 | 默认分支快照（无 tag 选取） |
| 固定 commit | `d0833326dabcc8c66865088aaf45db720882c077`（2023-04-24） |
| 取得时间 | 2026-12-24 |
| 取得方式 | PowerShell `git clone --depth 1` 到 `work/20261223-orchestrator/tmp/b32/ieee1609dot2js`，选取文件复制到本目录 |
| 许可 | MIT（保留原始 `ieee1609dot2js-d083332/LICENSE`） |
| 归档性质 | 独立归档，MIT 许可原文保留 |

## 文件清单与用途

| 相对路径 | 上游位置 | 说明 |
| --- | --- | --- |
| `vanetza-v26.09/vanetza/security/v2/secured_message.hpp` | 仓库同路径 | 1609.2 v2 `SecuredMessage` 结构：header_fields、payload、trailer_fields、签名转换辅助 |
| `vanetza-v26.09/vanetza/security/v2/sign_service.cpp` | 仓库同路径 | 签名服务（`StraightSignService::sign` 等）与签名输入构造 |
| `vanetza-v26.09/vanetza/security/v2/verification.cpp` | 仓库同路径 | 接收侧验证：生成时间/位置检查、证书时间与区域检查入口 |
| `vanetza-v26.09/vanetza/security/v3/certificate_validator.cpp` | 仓库同路径 | 1609.2 v3 证书验证器：`DefaultCertificateValidator::valid_for_signing`、`Verdict` 枚举、链深与吊销检查、信任锚处理 |
| `vanetza-v26.09/vanetza/asn1/cam.hpp` | 仓库同路径 | CAM（信标）ASN.1 类型声明/包含入口 |
| `vanetza-v26.09/vanetza/asn1/denm.hpp` | 仓库同路径 | DENM（事件通知）ASN.1 类型声明/包含入口 |
| `vanetza-v26.09/LICENSE.md` | 仓库同路径 | LGPLv3 与 GPLv3 全文（项目许可说明） |
| `ieee1609dot2js-d083332/Ieee1609Dot2js.mjs` | 仓库同路径 | ES 模块实现：OER 解码 `SignedData`、`verify`（tbsHash、signer、ECDSA WebCrypto）、`Ieee1609Dot2Data.verify`、哈希算法与公钥类型映射 |
| `ieee1609dot2js-d083332/Ieee1609Dot2js.js` | 仓库同路径 | CommonJS 入口文件（简短转发） |
| `ieee1609dot2js-d083332/LICENSE` | 仓库同路径 | MIT 许可原文 |

## 选取与排除范围

- 选取 v2 消息/签名/验证、v3 证书校验器、CAM/DENM ASN.1 入口共 6 个 vanetza 文件与许可；选取 JS 实现主模块、入口与许可共 3 个 ieee1609dot2js 文件。
- 排除 Eigen/Boost 等外部依赖、生成的 ASN.1 C 源码、测试向量、构建脚本、文档与证书样例；ASN.1 原始规范文件（ETSI TS 103 097、TS 103 248、EN 302 637-2/-3 等）未归档，正文中以“规范名+版本”文字引用。
- vanetza 的 LGPLv3 许可要求分发修改版时遵守其条款；本目录只做原文归档且未修改上游文件；Link 到其他项目时须评估 LGPL 兼容性。
- 3GPP TS 23.285 / 23.287（PC5 直连架构）与 ISO 21217 原文未归档，仅作规范名文字引用。

## 校验方式

`SHA256SUMS.txt` 记录本目录已复制文件的 SHA-256（格式 `<hash>  <相对路径>`），取得日期 2026-12-24：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $hash, $rel = $_ -split '  ', 2
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $rel).Hash.ToLower()
    if ($actual -ne $hash) { Write-Warning "Mismatch: $rel" }
}
```

## 适用条件

- 仅用于理解 V2X 消息封装、签名验证顺序与失败判定字段，不用于生成真实道路环境的伪造广播或干扰他人通信。
- 版本差异：vanetza `v26.09` 同时包含 1609.2 v2 与 v3 代码路径；两者字段结构不同，引用时以具体文件为准。
