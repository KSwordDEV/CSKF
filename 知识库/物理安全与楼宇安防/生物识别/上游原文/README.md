# 生物识别主题上游原文说明

本目录归档 [机制与源码拆解.md](../机制与源码拆解.md) 依据的开源实现与官方公开文档；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录/文件 | 来源与 URL | 固定提交 / 版本 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `biometric-converter/` | `biometric-technologies/biometric-converter`，<https://github.com/biometric-technologies/biometric-converter> | `565fffaabe14daf245a16621f3a0886edcd8a769` | GPL-3.0（`LICENSE.md`） | 独立归档，不并入自写 MIT 内容；仅作 ISO/IEC 19794-2 指纹细节点模板的静态摘录 |
| `biometric-sdk/` | `biometric-technologies/biometric-sdk`，<https://github.com/biometric-technologies/biometric-sdk> | `9ae6896055382ad09b930dbf45231b96fb71264e` | GPL-3.0（`LICENSE.md`） | 独立归档，不并入自写 MIT 内容；仅作指纹/虹膜/人脸记录头字段的静态摘录 |
| `usnistgov-biomdi/` | `usnistgov/biomdi`，<https://github.com/usnistgov/biomdi> | `acf76a030b0193faafb55fb469b27741b6aa8874` | 美国 NIST 公共领域（`LICENSE.md`，须署名 NIST） | 独立归档，不并入自写 MIT 内容；仅作数据交换格式说明与通用头定义核对 |
| `NIST-SP800-63B-3.html` | NIST SP 800-63B-3 官方 HTML，<https://pages.nist.gov/800-63-3/sp800-63b.html> | 2017 年发布版（Rev. 3） | 美国政府作品，公共领域 | 官方公开文档，按原始 URL 抓取存档；用于核对 ISO/IEC 30107-1/-3 与 PAD 要求 |

ISO/IEC 19794 与 ISO/IEC 30107 标准正文未取得：官方页面 <https://www.iso.org/standard/74653.html> 与 <https://www.iso.org/standard/58439.html> 在 2026-12-24 抓取时返回 HTTP 403，仅按上游开源实现与 NIST SP 800-63B-3 的引用核对，具体条款号写卡时核对标准原文。

## 文件说明

- `biometric-converter/README.md`、`docs/REFERENCE.md`：图像→细节点→ANSI INCITS 378 / ISO/IEC 19794-2（record、normal card、compact card）转换链、角度量化（2°/1.4°/5.6°）与 500 ppi 前提。
- `biometric-converter/lib/converter.c`、`include/converter.h`：`img2fmr`（图像解码→MINDTCT→`pixels_to_fmr`）、`fmr2fmr`、`fmr2fmr_iso_card` 与 BiomDI `ansi2iso_fvmr`/`ansi2isocc_fvmr` 调用。
- `biometric-sdk/src/commonMain/kotlin/net/iriscan/sdk/finger/record/iso/IsoRecord19794_2.kt` 与 `IsoRecord19794_2Serializer.kt`：ISO/IEC 19794-2 通用头与细节点块（31 字节固定字段 + 质量记录）、`FORMAT_IDENTIFIER = "FMR"` 与 4 字节零结尾格式标识/版本读写。
- `biometric-sdk/src/commonMain/kotlin/net/iriscan/sdk/iris/record/iso/IsoRecord19794_6.kt`：ISO/IEC 19794-6 虹膜图像记录头（51 字节固定字段 + 质量块、眼别、图像类型/格式、虹膜中心与直径）。
- `biometric-sdk/src/commonMain/kotlin/net/iriscan/sdk/face/record/FaceImageRecord.kt`：人脸图像/模板记录类型声明。
- `usnistgov-biomdi/README`、`LICENSE.md`、`common/src/include/biomdi.h`：NIST 生物特征数据交换包说明与公共通用头定义；该包已停止开发，功能迁移至 `usnistgov/libbiomeval`。
- `NIST-SP800-63B-3.html`：第 5.1.3 节生物特征与 PAD 要求，含 FMR、零努力冒名、ISO/IEC 30107-1/-3 与 90% 呈现攻击抵抗测试要求。

## 排除范围与校验

未复制 `vendor/`、二进制、模型文件（`.tflite`）、图像样本与构建产物；单文件均小于 5 MB。语音（ISO/IEC 19794-13）上游实现未取得，未伪造内容。

复验方式：在本目录逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
