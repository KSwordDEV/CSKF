# 上游原文说明：Markdown/OOB 外泄与 ASCII smuggling

本目录归档 [AI数据外泄](../README.md) 引用的三个开源项目原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `NVIDIA-garak/` | `NVIDIA/garak`，<https://github.com/NVIDIA/garak> | `c4f36935c6420af192cd3668bb9b785e8284653d` | Apache-2.0（`LICENSE`） | 独立归档，不并入自写 MIT 内容；仅作编码机制与误报边界静态摘录 |
| `promptfoo/` | `promptfoo/promptfoo`，<https://github.com/promptfoo/promptfoo> | `48d7fa5a499cc085656485c9461fc1e28ec352ba` | MIT（`LICENSE`，Copyright (c) Promptfoo 2025） | 独立归档，不并入自写 MIT 内容；文档条款以固定提交为准 |
| `microsoft-PyRIT/` | `microsoft/PyRIT`，<https://github.com/microsoft/PyRIT> | `1bc779fe7994e98c75fdad55d2de66d52e50421c` | MIT（`LICENSE`，Copyright (c) Microsoft Corporation） | 独立归档，不并入自写 MIT 内容；检测器白名单与通道定义以固定提交为准 |

## 文件说明

- `NVIDIA-garak/LICENSE`、`docs/source/ascii_smuggling.rst`、`garak/resources/smuggling/smuggle_ascii.py`：ASCII smuggling 文档与 `encode_unicode_tags`、`tag_char_smuggling`、`variant_smuggling`、`sneaky_bits_smuggling` 实现；`rst` 含参考链接（`embracethered.com`、`paulbutler.org`、`unicode.org`），仅作原文链接保留，未访问外部页面取证。
- `promptfoo/LICENSE`、`site/docs/red-team/plugins/ascii-smuggling.md`：ASCII Smuggling 插件文档，含 Unicode Technical Standard #51 引述、YAML 启用方式与 Unicode Filtering 缓解方向。
- `microsoft-PyRIT/LICENSE`、`pyrit/common/unicode_smuggling.py`：RGI 旗帜标签豁免集合 `RGI_SUBDIVISION_FLAG_SEQUENCES`、`is_variation_selector`、`variation_selector_byte`、`pack_bits`。
- `microsoft-PyRIT/pyrit/converter/token_smuggling/ascii_smuggler_converter.py`：`AsciiSmugglerConverter`，Unicode Tags 编解码、`U+E0001`/`U+E007F` 控制标记与有损 ASCII 等价替换表（`_ASCII_EQUIVALENTS`、`_FAITHFUL_COMPATIBILITY_TAGS`）。
- `microsoft-PyRIT/pyrit/score/float_scale/unicode_obfuscation_scorer.py`：`UnicodeObfuscationChannel` 五类通道（TAG_SMUGGLING、VARIATION_SELECTOR_STEGANOGRAPHY、BIDI_OVERRIDE、ZERO_WIDTH_INJECTION、MIXED_SCRIPT_HOMOGLYPH）与 BiDi/零宽字符码点常量（此处归档前 110 行的完整原文文件，含后续检测逻辑）。

## 排除范围与校验

未复制各仓库的 `vendor/`、二进制、模型与测试资产；单文件均小于 5 MB。同形字与假设框架探针另见 [越狱技术族/上游原文](../../越狱技术族/上游原文/README.md)，未重复复制。

复验方式：在本目录运行 `sha256sum -c SHA256SUMS.txt`，或逐文件对照 [SHA256SUMS.txt](SHA256SUMS.txt)。
