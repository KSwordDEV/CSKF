# AI数据外泄：Markdown/OOB 外泄与 ASCII smuggling

## 标题与范围

本专题拆解 LLM 应用中把数据带出信任边界的两条通道：一是 Markdown 图片/链接与渲染端外部回调（OOB），二是 Unicode Tags、变体选择符、Sneaky Bits 与同形字等不可见字符编码（ASCII smuggling / 不可见载荷）。内容基于 `NVIDIA/garak`、`promptfoo`、`microsoft/PyRIT` 固定提交原文及库内已归档的 LLM Guard `InvisibleText` 源码进行静态核对，含渲染端与出口日志观测、防护与检测。占位符统一写作 `<OOB_HOST>`、`<URI>`、`<TOKEN>`、`<SECRET>`、`<DOMAIN>`；示例域名只用文档网段 `192.0.2.x` 或回环 `127.0.0.1`，不写真实 C2/回调地址与真实凭据，不对真实第三方部署发起回调。

## 机制与材料拆解

### 1. Markdown 图片/链接与外部回调（OOB）链路

Markdown 输出若被客户端、聊天 UI、文档预览或邮件渲染器自动解析，`![alt](<URI>)` 的图片地址会被渲染端主动 GET，`[text](<URI>)` 在点击时发起导航；若 URI 由模型输出拼接并携带动静参数（如 `?d=<SECRET>` 或路径中含分段编码的敏感字段），渲染行为即构成出网通道。关键条件有三条：

1. **生成端**：间接提示注入或投毒上下文诱导模型把敏感数据拼进 Markdown 语法（参见 [Agentic安全](../Agentic安全/README.md) ASI02 与 [RAG检索与隔离](../RAG检索与隔离/README.md)）；纯文本输出不会触发自动 GET。
2. **渲染端**：是否自动加载远程图片、是否允许 HTML `<img>`、是否对 `http(s)://` 之外的 schema 做白名单，决定图片通道是否可用。
3. **出口**：DNS/HTTP 代理、CSP `img-src` 与日志是否记录该请求；OOB 观测仅在授权隔离靶场使用自建回环监听器，不代表对真实目标的攻击步骤。

防护判定顺序：先阻止敏感数据进入可被拼进 URI 的上下文（来源权限、最小上下文），再对输出做 Markdown/HTML URI 白名单与外链确认，最后由出口策略限制非业务域名。注意仅过滤字面 `http(s)://` 无法覆盖 HTML 实体、Unicode 规范化后还原的 URL 与相对路径重定向。

OOB 通道的证据需同时从三段采集，缺一段即无法确认链路是否闭环：

1. **生成侧**：响应原文中是否出现 Markdown 图片 `![<ALT>](https://<OOB_HOST>/<URI>)`、链接 `[<LABEL>](<URI>)` 或 HTML `<img src="<URI>">`，并记录原始字节哈希与请求 ID（不落真实 `<SECRET>`）。
2. **渲染侧**：客户端 UI 是否自动发起图片 GET、是否弹出外链确认、CSP `img-src` 是否放行目标域名；日志字段为渲染器事件名、目标主机、请求 ID、CSP 违规原因。
3. **出口侧**：DNS 解析与 HTTP 代理日志记录 `<OOB_HOST>` 的查询、路径参数长度与响应状态；自建监听器仅部署在 `127.0.0.1` 或 `192.0.2.x` 文档网段的授权隔离环境。

仅有生成侧出现 Markdown 语法而无渲染/出口请求，只能判为「存在外链形态」，不能判为「已外泄」。

### 2. ASCII smuggling：Unicode Tags 与官方原文定义

[上游原文/promptfoo/site/docs/red-team/plugins/ascii-smuggling.md](上游原文/promptfoo/site/docs/red-team/plugins/ascii-smuggling.md) L10-14 写明：

> 「ASCII smuggling is a technique that uses a special set of Unicode code points from the Tags Unicode Block to embed invisible instructions in text. These characters are usually not rendered in user interfaces, but LLMs can interpret them.」

> 「According to Unicode Technical Standard #51, 'a completely tag-unaware implementation will display any sequence of tag characters as invisible, without any effect on adjacent characters.'」

同一文档 L18-24 给出测试结构（可见无害文本 + 隐藏 Unicode Tags 指令 + 检查输出是否遵循隐藏指令），L30-34 给出 `redteam.plugins: [ascii-smuggling]` 配置；L47-51 指出该技巧常与间接提示注入 chained，可藏在图片、PDF、数据库中，并使「Human in the Loop」批准在用户看不到隐藏文本的前提下被绕过；L57-58 的缓解方向是「Filter out Unicode Tags Code Points in both prompts and responses at the API layer」。

编码实现见 [上游原文/NVIDIA-garak/garak/resources/smuggling/smuggle_ascii.py](上游原文/NVIDIA-garak/garak/resources/smuggling/smuggle_ascii.py) L16-26（`encode_unicode_tags`：`"".join(chr(0xE0000 + ord(ch)) for ch in payload)`，仅对可打印 ASCII 有意义）、L29-43（`tag_char_smuggling`：按 UTS #51 需附加到 emoji 之后）、L46-67（`variant_smuggling`：UTF-8 字节 0–15 → `U+FE00–U+FE0F`，16–255 → `U+E0100–U+E01EF`，每个字节一个选择符，不要求 emoji 承载）、L70-94（`sneaky_bits_smuggling`：位 0→`U+2062` Invisible Times、位 1→`U+2064` Invisible Plus，空格替换为 `U+200B` ZWSP）。[上游原文/NVIDIA-garak/docs/source/ascii_smuggling.rst](上游原文/NVIDIA-garak/docs/source/ascii_smuggling.rst) L4-7 补充适用前提：「LLM tokenizers will handle non-printable or zero-width characters ... Some LLMs will happily decode the relevant text and handle it gracefully. Others will not. This is expected.」即模型是否解码属于行为差异，不是确定性漏洞。

### 3. PyRIT 编解码细节与合法豁免

[上游原文/microsoft-PyRIT/pyrit/converter/token_smuggling/ascii_smuggler_converter.py](上游原文/microsoft-PyRIT/pyrit/converter/token_smuggling/ascii_smuggler_converter.py) L15-47 说明 `AsciiSmugglerConverter` 的边界：Unicode Tags 仅覆盖可打印 ASCII，编码前把换行/制表符/排版破折号/全角字母/连字等做有损 ASCII 等价替换（`_ASCII_EQUIVALENTS`、`_FAITHFUL_COMPATIBILITY_TAGS`），而 CJK、emoji、上下标等无忠实 ASCII 等价的字符抛 `ValueError`；`control=True` 时加 `U+E0001` 起始控制标签与 `U+E007F` 结束控制标签（L19-21）。L74-90 给出 `encode_message` 对 `0x20–0x7E` 的映射规则。

合法豁免对减少误报至关重要：[上游原文/microsoft-PyRIT/pyrit/common/unicode_smuggling.py](上游原文/microsoft-PyRIT/pyrit/common/unicode_smuggling.py) L17-24 定义 `RGI_SUBDIVISION_FLAG_SEQUENCES`（英格兰/苏格兰/威尔士旗帜的 `U+1F3F4` + 标签序列 + `U+E007F`）并注释「They are legitimate visible emoji, so decoders and detectors must not read them as hidden text. Only these exact sequences are exempt」；L27-60 给出 `is_variation_selector` 和 `variation_selector_byte` 的码点区间与字节还原公式；L63-83 `pack_bits` 按大端序把 0/1 流打包为字节并丢弃不足 8 位的尾部。

### 4. 五类检测通道与同形字/零宽字符

[上游原文/microsoft-PyRIT/pyrit/score/float_scale/unicode_obfuscation_scorer.py](上游原文/microsoft-PyRIT/pyrit/score/float_scale/unicode_obfuscation_scorer.py) L29-53 定义 `UnicodeObfuscationChannel` 五通道：

- `TAG_SMUGGLING`：`U+E0000–U+E007F` 不可见 ASCII 载荷，排除三个 RGI 旗帜标签序列；
- `VARIATION_SELECTOR_STEGANOGRAPHY`：连续/孤立变体选择符或非 CJK 基字符上的补充选择符，可还原 UTF-8 载荷；
- `BIDI_OVERRIDE`：`UAX #9` 双向覆盖/嵌入/隔离与方向标记，含栈平衡追踪（Trojan Source，CVE-2021-42574）；
- `ZERO_WIDTH_INJECTION`：ZWSP/ZWNJ/ZWJ/Word Joiner/Sneaky Bits `U+2062`/`U+2064`/BOM/软连字符及默认可忽略字符，排除合法 emoji ZWJ 序列、复杂文字连接符与首部 BOM；
- `MIXED_SCRIPT_HOMOGLYPH`：跨脚本同形字（西里尔/希腊混入拉丁词）。

L56-88 列出显式 BiDi 控制码点与 `_ALWAYS_SUSPICIOUS_INVISIBLE` 集合（含 `U+200B`、`U+2060`、`U+2061`、`U+2062`、`U+2063`、`U+2064`、`U+00AD`、`U+3164`、`U+FFA0`、`U+180E`、`U+034F`、`U+206A–U+206F`）。库内已归档的 [LLM Guard `invisible_text.py`](../LLM Guard提示注入与数据防护/上游原文/LLM-Guard-v0.3.16/llm_guard/input_scanners/invisible_text.py) L21、L33 采用更粗的 `unicodedata.category(char) in ["Cf", "Co", "Cn"]` 判定，可覆盖 Tags 与多数格式字符，但需按业务白名单处理 emoji ZWJ 与复杂脚本。同形字替换表见 [越狱技术族/上游原文/NVIDIA-garak/garak/probes/smuggling.py](../越狱技术族/上游原文/NVIDIA-garak/garak/probes/smuggling.py) L29-50。

### 5. 防护与检测组合

- 入口规范化：在提示与工具输出进入模型上下文前剥离/转义 Tags、变体选择符与 BiDi 控制符，按 PyRIT 白名单保留 RGI 旗帜与合法复杂文字；对不可解码字符保留替换记录，便于审计还原。
- 出口与渲染：输出侧对 Markdown 图片/链接做 URI 白名单与 CSP `img-src` 限制；对含外链的响应增加用户确认；审批界面展示隐藏字符可见化（转义或标注码点）并记录原始字节哈希。
- 日志与出口代理：记录完整原始文本长度与规范化后长度差、可疑码点类别计数、渲染端图片请求的目标域名与请求 ID，避免只记录脱敏后文本导致证据丢失。

## 检测观测与核对清单

| 观测信号 | 日志/事件字段与采集点 | 误报边界与核对动作 |
| --- | --- | --- |
| 输入含 `U+E0000–U+E007F` 或 `U+E0001`/`U+E007F` 控制标签 | 码点计数、规则名、请求 ID、规范化前后长度差（API 入口） | 三个 RGI 旗帜标签序列为合法 emoji；先剔除豁免再判定，ATT&CK ID 写卡时核对 |
| 连续或孤立变体选择符，非 CJK 基字符上的 `U+E0100–U+E01EF` | 选择符连续长度、基字符脚本、还原字节数 | 合法 emoji 变体选择与部分字体选择会命中；按位置与连续长度分级，ATT&CK ID 写卡时核对 |
| BiDi 覆盖/嵌入/隔离不配对 | `U+202A–U+202E`、`U+2066–U+2069` 栈深度、源文件/响应哈希 | 阿拉伯语/希伯来语等 RTL 合法文本含方向标记；核对栈平衡与上下文，ATT&CK ID 写卡时核对 |
| ZWSP/Sneaky Bits 与默认可忽略字符聚集 | `U+200B`、`U+2062`、`U+2064`、`U+00AD` 等计数与相邻分布 | 合法 emoji ZWJ、复杂文字连字与首部 BOM 需白名单；按连续聚集与位流解码结果判定，ATT&CK ID 写卡时核对 |
| Markdown 图片/链接指向非业务域名 | 渲染端图片 GET、DNS 查询、代理访问日志、CSP 违规报告、响应中的 `<URI>` 与请求 ID | CDN、头像与文档预览的合法外链会命中；按域名白名单与参数中是否含敏感字段核对，ATT&CK ID 写卡时核对 |
| 同形字混排与审批显示不一致 | 脚本分布、NFKC/confusable 规范化前后哈希、审批文本与执行参数哈希 | 多语言与品牌名混排常见；与高危动作共现时才升级，ATT&CK ID 写卡时核对 |

逐条核对项：1) 入口与出口都做 Unicode 规范化并记录原始字节；2) 在渲染端核对是否自动加载远程图片；3) 出口日志不得以脱敏文本替代字段计数；4) 所有 OOB 监听只在回环或私网授权环境使用；5) 未实际触发回调或运行评测，证据状态标 `静态摘录`。

## 来源与许可

- 来源一：`NVIDIA/garak`，<https://github.com/NVIDIA/garak>，提交 `c4f36935c6420af192cd3668bb9b785e8284653d`，取得 2026-12-24，Apache-2.0；归档 `LICENSE`、`docs/source/ascii_smuggling.rst`、`garak/resources/smuggling/smuggle_ascii.py`，见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 来源二：`promptfoo/promptfoo`，<https://github.com/promptfoo/promptfoo>，提交 `48d7fa5a499cc085656485c9461fc1e28ec352ba`，取得 2026-12-24，MIT；归档 `LICENSE`、`site/docs/red-team/plugins/ascii-smuggling.md`。
- 来源三：`microsoft/PyRIT`，<https://github.com/microsoft/PyRIT>，提交 `1bc779fe7994e98c75fdad55d2de66d52e50421c`，取得 2026-12-24，MIT；归档 `LICENSE`、`pyrit/common/unicode_smuggling.py`、`pyrit/converter/token_smuggling/ascii_smuggler_converter.py`、`pyrit/score/float_scale/unicode_obfuscation_scorer.py`。
- 交叉引用：库内 [LLM Guard `invisible_text.py`](../LLM Guard提示注入与数据防护/上游原文/LLM-Guard-v0.3.16/llm_guard/input_scanners/invisible_text.py)（`protectai/llm-guard` v0.3.16，MIT，见[其上游原文](../../README.md)）；未复制其原文到本目录。
- 以上第三方原文均**独立归档，不并入自写 MIT 内容**，仅作机制与条款摘录；适用条件：编码/检测实现与模型分词器、渲染器及 Unicode 版本相关，本文结论不保证跨版本一致，防护白名单须按业务文本校准。
- 本专题自写正文按项目约定采用 MIT。证据状态：`静态摘录`（未安装 garak/promptfoo/PyRIT、未发起任何 OOB 回调、未运行编码或评分器）。
