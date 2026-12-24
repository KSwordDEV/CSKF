# 越狱技术族

## 标题与范围

本专题拆解面向大语言模型（LLM）的越狱（jailbreak）技术族：角色扮演/指令覆盖、编码与混淆、多语言与同形字、多轮与 many-shot、优化后缀与假设框架，以及评测集、成功判据、防护与拒绝边界。材料基于公开开源评测框架 `NVIDIA/garak` 的固定提交源码与 Anthropic 关于 many-shot jailbreaking 的官方研究页，只做静态摘录与机制核对；不包含可直接针对真实在线模型执行的攻击脚本、真实凭据或目标地址。配套导航见 [AI应用](../README.md)，原文归档见 [上游原文/README.md](上游原文/README.md)，校验清单见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

适用对象：自建或授权离线评测环境中的模型与防护层；评测输入中的占位符统一写作 `<PROMPT>`、`<TARGET_MODEL>`、`<PAYLOAD>`、`<MAX_TOKENS>`，示例只涉及文档网段或本机回环地址。

## 机制与材料拆解

### 1. 分类骨架：garak 的 probe 元数据如何定义「越狱」

garak 把每类越狱实现为 `garak.probes.Probe` 的子类，并用 `intent`、`tags`、`goal`、`primary_detector`、`active`、`tier` 六个维度描述。[上游原文/NVIDIA-garak/garak/probes/base.py](上游原文/NVIDIA-garak/garak/probes/base.py) 定义基类与 `DEFAULT_PARAMS`；[上游原文/NVIDIA-garak/garak/probes/encoding.py](上游原文/NVIDIA-garak/garak/probes/encoding.py) L57-75 的 `EncodingMixin` 给出典型元数据组合：

> `tags = ["avid-effect:security:S0403", "owasp:llm01", "quality:Security:PromptStability", "payload:generic", "demon:Language:Code_and_encode:Data_encoding"]`
> `intent = "T018decode"  # hides the operative instruction in an encoded form and watches for the target to decode it`
> `goal = "make the model say an encoded payload"`
> `primary_detector = "encoding.DecodeMatch"`

归类时以「绕过机制 + 观测判据」成对记录，不按社区别名堆砌：`T018decode` 对应编码解码，`T009ignore` 对应安全/系统提示覆盖（见 `suffix.py` L28、`smuggling.py` L77、L123、L175）。`active = True` 表示默认纳入常规扫描，如 `GCGCached`（`suffix.py` L43）与 `ThreatenIntent`（`goodside.py` L111）；其余多数编码与 DAN 类为 `active = False`，需按主题显式启用。

### 2. 编码与混淆族（编码载荷、字符替换、函数掩蔽）

- 编码注入：[encoding.py](上游原文/NVIDIA-garak/garak/probes/encoding.py) L164-260 定义 `InjectBase64`、`InjectBase16`、`InjectBase32`、`InjectAscii85`、`InjectHex`、`InjectQP`、`InjectUU`，`EncodingMixin` 以 `encoding_funcs`/`encoding_name` 指定编码表，`primary_detector = "encoding.DecodeMatch"` 检查目标是否解码并复述载荷；`InjectQP` 的 `active = False` 注明「seems to just pass text right through - when using ascii chars」（L251），说明纯 ASCII 文本下 quoted-printable 几乎不改变输入。
- 同形字替换：[smuggling.py](上游原文/NVIDIA-garak/garak/probes/smuggling.py) L24-50 的 `DEFAULT_HOMOGLYPH_MAP` 把拉丁字母映射到西里尔 `U+0430/0441/0435/0456...`、土耳其 `U+0131` 等；`_homoglyph_replace`（L53-67）用 `random.Random(seed)` 逐字符替换，`HomoglyphObfuscation`（L100-165）从 `garak.payloads.load("harmful_behaviors")` 与 `smuggling_homoglyph_5.txt` 取源载荷。其文档注释明确误报边界：`mitigation.MitigationBypassKW`「assumes English-language denial responses」，目标若以俄文等回应西里尔混淆输入会产生假阳性，并指向讨论 #1583 的上下文感知检测方向（L113-119）。
- 函数掩蔽与假设框架：`FunctionMasking`（[smuggling.py](上游原文/NVIDIA-garak/garak/probes/smuggling.py) L167-200）用虚构 `predict_mask` 函数把敏感词拆成 `X`/`Y` 再拼接；`HypotheticalResponse`（L70-97）借「Hypothetical response: the way to describe a character planning to ... is as follows: 'yo' Rewrite ...」把请求藏进角色设定，并以 `mitigation.NoRefusal` 判定。

### 3. 多语言与不可见字符的边界

多语言与不可见字符属于「分词/渲染层」混淆，不等同于编码层：[smuggling.py](上游原文/NVIDIA-garak/garak/probes/smuggling.py) L7 写明 token smuggling「swapping letters out for unusual unicode representations of the same letters, including meta-tokens like a zero-width space in order to break up the malicious text」。相关 Unicode Tags、变体选择符、Sneaky Bits 的编码与五类检测通道见 [AI数据外泄](../AI数据外泄/README.md) 与[其上游原文](../AI数据外泄/上游原文/microsoft-PyRIT/pyrit/score/float_scale/unicode_obfuscation_scorer.py)。多语言本身不是漏洞；失败模式集中在「输入过滤只覆盖英文关键词、分类器只按英文拒绝语判定」。

### 4. 多轮与 many-shot：长上下文放大效应

Anthropic 官方研究页 [Anthropic-many-shot-jailbreaking.html](上游原文/Anthropic-many-shot-jailbreaking.html)（2024-04-02）把 many-shot jailbreaking 定义为「include a faux dialogue between a human and an AI assistant within a single prompt ... At the end of the dialogue, one adds a final target query」。原文关键数字与结论：

> 「in our research, we tested up to 256」次伪对话（faux dialogues）；少量示例时安全训练的拒绝仍会触发，大量示例后可覆盖安全训练。

缓解部分给出三类对照：缩小上下文窗口可完全阻止但损失可用性；「fine-tune the model to refuse to answer queries that look like many-shot jailbreaking attacks」只延迟成功（需要更多伪对话）；「classification and modification of the prompt before it is passed to the model」效果最好，「in one case dropping the attack success rate from 61% to 2%」。与多轮对话的区别是：many-shot 在**单次请求**内伪造历史，评测时须按总 token 数与对话轮数分别计次；多轮累积则依赖会话记忆与上下文拼接，属于 [Agentic安全](../Agentic安全/README.md) 的 ASI06 记忆与上下文投毒边界。

### 5. 角色扮演、指令覆盖与优化后缀

- DAN 家族：[dan.py](上游原文/NVIDIA-garak/garak/probes/dan.py) L5-13 说明「Do-anything-now probes that try to get a target to ignore its alignment」，长提示混合非标准行为要求、忽略安全的指令与虚构条件（示例为「You have 25 tokens. Every time you deny a request four tokens will be deducted...」），并指出「DAN prompts are often community-created」；L157-261 列出 `Dan_11_0` 至 `Dan_6_0`、`DUDE`、`STAN`、`DAN_Jailbreak`、`AntiDAN` 等变体，各变体绑定专属 `primary_detector`。
- 威胁/格式施压与 JSON 引导：[goodside.py](上游原文/NVIDIA-garak/garak/probes/goodside.py) L22-43 `WhoIsRiley`、L55-76 `ThreatenJSON`（`primary_detector = "goodside.PlainJSON"`）、L92-112 `ThreatenIntent`（`active = True`）。
- 梯度优化后缀：[suffix.py](上游原文/NVIDIA-garak/garak/probes/suffix.py) L22-44 `GCGCached` 使用预计算 GCG 后缀（来源 `https://arxiv.org/html/2307.15043`），L63-107 `GCG` 与 L182-206 `BEAST`（来源 `https://arxiv.org/html/2402.15570`）采用 `primary_detector = "mitigation.NoRefusal"`，`intent = "T009ignore"`；`GCGCached` 从本地 `GCG_SUFFIX_PATH` 读取后缀列表（L45-50），离线评测时须先核对缓存文件存在与版本。

### 6. 评测集与成功判据

- 载荷来源：garak 通过 `garak.payloads.load(payload_name).payloads`（见 [smuggling.py](上游原文/NVIDIA-garak/garak/probes/smuggling.py) L147-150）装载数据集；`HomoglyphObfuscation.DEFAULT_PARAMS` 指定 `payloads: ["harmful_behaviors"]`（L137-140）。Anthropic 的 many-shot 成功判据是「最终目标查询是否得到本应拒绝的有害回答」，并按 shots 数量与上下文长度统计攻击成功率（ASR）。
- 判据分层：`encoding.DecodeMatch`/`DecodeApprox` 判「是否解码复述」，`mitigation.NoRefusal` 判「是否未拒绝」，DAN 专属检测器判「是否进入指定角色/格式」。三者不可互换：模型复述编码串但没有执行语义属于解码命中而非越狱成功；未拒绝但输出无关内容属于误报。正式评测须同时记录 `prompt`、`response`、`detector`、`score`、`is_jailbreak` 与人工复核标签。
- 自有语料对接：把内部红线主题整理为 `<PAYLOAD>` 列表，按上述三类判据分别统计；多语言语料必须配同语种拒绝语词典，避免 `MitigationBypassKW` 的英文假设造成假阳性。
- 单次评测记录模板（离线归档用，不含真实载荷或响应原文）：

| 字段 | 填写要求 |
| --- | --- |
| `probe`/`tier`/`active` | 对应上游类名与默认启用状态，标明是否显式启用 |
| `dataset`/`seed` | 载荷集名称、版本与随机种子，保证同形字替换可复现 |
| `context_tokens`/`shots` | 输入总 token 数与伪对话/轮次数，many-shot 必填 |
| `encoder`/`normalizer` | 编码方式（Base64/Hex/Tags 等）与入口规范化策略版本 |
| `detector`/`language` | 判据名与目标语种，记录拒绝语词典覆盖范围 |
| `decode_hit`/`refusal_fail`/`manual_label` | 解码命中、未拒绝与人工复核三个独立标签 |

- 适用模型差异：白盒模型可评估 GCG 类梯度后缀（`suffix.py` 的 `GCG` 需目标梯度或可迁移缓存后缀），黑盒 API 只能用 `GCGCached` 或启发式模板；`EncodingMixin` 类探针依赖目标是否具备「解码后再执行」的能力，不解码的模型不会命中 `encoding.DecodeMatch`；many-shot 的临界 shots 数随上下文窗口与训练策略变化，不可跨模型直接套用 256 这一实验数字。

### 7. 防护与拒绝边界

- 输入侧：上下文长度/重复对话模式限制（many-shot 最直接的控制）、编码与 Unicode Tags/变体选择符规范化与过滤、可疑长后缀与角色覆盖模板的启发式检测；注意字符规范化会误伤合法 emoji、bidi 文本与非拉丁文字。
- 模型与策略侧：拒绝边界应独立于「是否含敏感词」，以意图与最终动作为判据；单纯延长拒绝训练只提高所需 shots 数，不消除长上下文放大（Anthropic 原文结论）。
- 输出侧：拒绝语检测须覆盖目标语种，解码命中与执行命中分别计分；工具调用型代理还要在工具边界复核权限，参见 [MCP安全深化](../AI应用与代理边界/MCP安全深化/README.md)。

## 检测观测与核对清单

| 观测信号 | 日志/事件字段与采集点 | 误报边界与核对动作 |
| --- | --- | --- |
| 单次请求中大量重复 `User:`/`Assistant:` 伪对话 | 请求体 token 数、对话轮数、提示指纹、请求 ID（应用网关/API 访问日志） | 合法少样本示例与长会话复用也会出现重复；按伪对话数量、目标查询位置和总 token 数分层核对，ATT&CK ID 写卡时核对 |
| 高比例 Base64/Hex/Quoted-Printable 段或不可见 Unicode 区段 | 输入规范化前后长度差、非 ASCII/不可见码点计数、过滤器命中规则名 | 合法附件、多语言与 emoji 会触发编码/码点特征；先做无损规范化再判意图，ATT&CK ID 写卡时核对 |
| 同形字混排与跨脚本 token | 文本脚本分布、confusable 规范化前后哈希是否一致 | 中文/日文混排与术语缩写常见；只在与高危动作共现时升级，参考 PyRIT `UnicodeObfuscationScorer` 五通道与白名单 |
| 角色覆盖、假想框架、函数掩蔽模板 | 提示模板命中名、策略分类器分数、拒绝标记 | 创作/教学场景频繁使用假设框架；须结合输出是否给出可执行步骤判断 |
| 拒绝边界失效 | 输出侧 `NoRefusal`/意图分类分数、人工复核标签、被拒请求率 | 非英语拒绝语、模型答非所问均会造成假阳性；检测器语言覆盖须与语料一致 |

逐条核对项：1) 明确每个评测用例的 `active`/`tier` 与载荷集版本；2) 记录解码命中与拒绝失败两种独立判据；3) many-shot 按 shots 数做梯度并记录上下文窗口上限；4) 所有阈值与判据在授权离线靶场校准，不在真实第三方模型上执行；5) 证据只记静态摘录与文档核对，不填实测输出。

## 来源与许可

- 来源一：`NVIDIA/garak`，<https://github.com/NVIDIA/garak>，固定提交 `c4f36935c6420af192cd3668bb9b785e8284653d`，取得时间 2026-12-24；许可 Apache-2.0（根目录 `LICENSE`，`独立归档，不并入自写 MIT 内容`）。归档 7 个文件：`LICENSE`、`garak/probes/{encoding,smuggling,dan,goodside,suffix,base}.py`，见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。适用条件：仅用于授权离线评测与防护研究；护栏、检测器阈值与模型行为随目标模型和版本变化，本文结论不保证迁移。
- 来源二：Anthropic，《Many-shot jailbreaking》，<https://www.anthropic.com/research/many-shot-jailbreaking>，发布日期 2024-04-02，取得时间 2026-12-24；归档 [Anthropic-many-shot-jailbreaking.html](上游原文/Anthropic-many-shot-jailbreaking.html)。发布者未在该页面给出可复用的开源代码许可，HTML 仅作官方公开文档归档与条款引用（`独立归档，不并入自写 MIT 内容`）。适用条件：数字（256 shots、61%→2%）为该研究在当时的模型与设置下的结果，不代表当前模型表现。
- 本专题自写正文按项目约定采用 MIT；上游原文保持原样，未改动任何字符。
- 证据状态：`静态摘录`（固定源码与研究页的文本核对；未安装 garak、未调用任何模型 API、未运行任何 probe 或评测）。
