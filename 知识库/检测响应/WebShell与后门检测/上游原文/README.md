# 上游原文清单（WebShell 客户端与查杀规则）

取得时间：2026-12-24。所有复制文件均为原文，未改写、未执行 WebShell 载荷或规则；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 1. AntSwordProject/antSword（蚁剑客户端）

- 来源 URL：https://github.com/AntSwordProject/antSword
- 固定提交：`4ab11f821d7e2545dfaa003f1c764087eb4086a1`（`git clone --depth 1`）
- 许可：MIT License（见 `AntSword/LICENSE`）
- 适用条件：仅静态摘录编码器、解码器与基础信息模板的生成形态，用于流量/文件特征核对；不生成、不投递、不运行 WebShell

| 文件 | 用途 |
| --- | --- |
| `AntSword/LICENSE` | MIT 许可全文 |
| `AntSword/source/core/base.js` | `Base` 类默认编码器与请求数据组织 |
| `AntSword/source/core/php/template/base.js` | PHP 基础信息与数据库探测模板 |
| `AntSword/source/core/php/encoder/base64.js` | PHP base64 编码器生成的 `@eval(@base64_decode($_POST[...]))` 形态 |
| `AntSword/source/core/php/decoder/default.js` | `asenc` 响应输出函数形态 |

## 2. yara-rules/rules（YARA 查杀规则集）

- 来源 URL：https://github.com/yara-rules/rules
- 固定提交：`0f93570194a80d2f2032869055808b0ddcdfb360`（`git clone --depth 1`）
- 许可：GNU GPL v2（见 `yara-rules/LICENSE` 及各规则文件头注释）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅作静态文件规则特征与误报边界核对；规则中的字面量仅用于说明查杀原理，不用于构造样本

| 文件 | 用途 |
| --- | --- |
| `yara-rules/LICENSE` | GPL-2.0 许可全文 |
| `yara-rules/webshells_index.yar` | 规则集索引与 include 关系 |
| `yara-rules/webshells/WShell_ChinaChopper.yar` | 菜刀 ASPX/PHP 字节序列规则 |
| `yara-rules/webshells/WShell_ASPXSpy.yar` | ASPXSpy 字符串规则 |
| `yara-rules/webshells/WShell_THOR_Webshells.yar` | THOR 提取的通用 WebShell 规则集（含 Weevely 等） |

## 3. 未归档的上游说明

- **菜刀（China Chopper）**：无公开开源客户端仓库；文件侧特征以 `yara-rules/webshells/WShell_ChinaChopper.yar` 的静态规则为核对依据，通信侧细节标「写卡时核对」。
- **冰蝎（Behinder）**：上游仓库 https://github.com/rebeyond/Behinder 仅含 `README.md`、`SECURITY.md`，无源码且未附 LICENSE（提交 `2e2817ae70462a02281c8d96d4cd44c19e5c55b0`）；仅记录出处，不复制内容。
- **哥斯拉（Godzilla）**：上游仓库 https://github.com/BeichenDream/Godzilla 仅含说明与配置/二进制目录，无源码且未附 LICENSE（提交 `a5558e6c37139ebb0b7b4491dc3ea7ce8d8f9e49`）；仅记录出处，不复制内容。
