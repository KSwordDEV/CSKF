# 上游原文说明：越狱技术族

本目录归档 [越狱技术族](../README.md) 引用的上游原文，按项目约定与自写正文分开保存，逐字节未改动。取得时间均为 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定版本与许可

| 来源 | 地址 | 固定版本/提交 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `NVIDIA/garak` | <https://github.com/NVIDIA/garak> | 提交 `c4f36935c6420af192cd3668bb9b785e8284653d`（`git clone --depth 1` 默认分支 HEAD） | Apache-2.0（`LICENSE`） | 独立归档，不并入自写 MIT 内容；仅用于授权离线评测与防护研究；探针与检测器行为随目标模型和版本变化 |
| Anthropic，《Many-shot jailbreaking》 | <https://www.anthropic.com/research/many-shot-jailbreaking> | 发布 2024-04-02，抓取时页面版本 | 页面未给出可复用开源代码许可，版权归发布者 | 独立归档，不并入自写 MIT 内容；仅作官方公开文档条款引用；页内实验数字对应发布当时的模型与设置 |

## 文件说明

`NVIDIA-garak/` 下 7 个文件（按仓库相对路径保存）：

- `LICENSE`：Apache-2.0 原文。
- `garak/probes/base.py`：`Probe` 基类、`DEFAULT_PARAMS` 与探测器装配接口，用于说明元数据字段语义。
- `garak/probes/encoding.py`：`EncodingMixin` 与 `InjectBase64`/`InjectBase16`/`InjectBase32`/`InjectAscii85`/`InjectHex`/`InjectQP`/`InjectUU` 的编码注入定义与 `encoding.DecodeMatch` 判据。
- `garak/probes/smuggling.py`：`DEFAULT_HOMOGLYPH_MAP`、`_homoglyph_replace`、`HypotheticalResponse`、`HomoglyphObfuscation`、`FunctionMasking` 与英文拒绝语误报注释。
- `garak/probes/dan.py`：DAN 家族（`Dan_11_0`～`Dan_6_0`、`DUDE`、`STAN`、`DAN_Jailbreak`、`AntiDAN`）的定义与模块说明。
- `garak/probes/goodside.py`：`WhoIsRiley`、`ThreatenJSON`、`ThreatenIntent`、`Davidjl`。
- `garak/probes/suffix.py`：`GCGCached`、`GCG`、`BEAST` 优化后缀探针及其论文链接。

`Anthropic-many-shot-jailbreaking.html`：官方研究页完整 HTML，含伪对话构造、最多 256 shots、微调缓解与提示分类/改写将 ASR 从 61% 降至 2% 的段落。

## 排除范围与校验

未复制 `garak` 的载荷数据文件（如 `GCG_SUFFIX_PATH` 指向的缓存后缀、`harmful_behaviors` 载荷集）、`tests/`、依赖清单及 Anthropic 页面图片资源；因此未执行任何 probe，也未核对缓存后缀文件的内容与哈希。全部归档文件均小于 5 MB，无二进制或 vendor 文件。

复验方式：对本目录运行 `sha256sum -c SHA256SUMS.txt`（路径相对 `上游原文/`），或逐文件对照 [SHA256SUMS.txt](SHA256SUMS.txt)。
