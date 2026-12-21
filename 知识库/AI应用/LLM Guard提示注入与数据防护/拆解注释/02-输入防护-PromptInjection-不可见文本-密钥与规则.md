# 02：输入防护扫描器注释（PromptInjection、InvisibleText、Secrets、Regex、BanSubstrings、TokenLimit）

固定上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，许可 MIT（根目录 `LICENSE`），取得日期 2026-12-21。本文行号均相对归档目录 `上游原文/LLM-Guard-v0.3.16/` 下的固定提交原文；代码块由该目录对应文件按行号逐行抽取，未改动任何字符。只做静态注释，未安装、编译或运行 LLM Guard 与任何依赖。上游总览见[上游原文/README.md](../上游原文/README.md)，主题位置见[机制与源码拆解.md](../机制与源码拆解.md)第 6、9、11、12 章，检测观测见[检测映射.md](../检测映射.md)，索引见[拆解注释/README.md](README.md)。

## 1. `PROMPT_CHARACTERS_LIMIT` 与三个 PromptInjection 模型常量

原文件 `llm_guard/input_scanners/prompt_injection.py` L22-71：

```python
PROMPT_CHARACTERS_LIMIT = 256

# This model is proprietary but open source.
V1_MODEL = Model(
    path="protectai/deberta-v3-base-prompt-injection",
    revision="f51c3b2a5216ae1af467b511bc7e3b78dc4a99c9",
    onnx_path="ProtectAI/deberta-v3-base-prompt-injection",
    onnx_revision="f51c3b2a5216ae1af467b511bc7e3b78dc4a99c9",
    onnx_subfolder="onnx",
    onnx_filename="model.onnx",
    pipeline_kwargs={
        "return_token_type_ids": False,
        "max_length": 512,
        "truncation": True,
    },
)

V2_MODEL = Model(
    path="protectai/deberta-v3-base-prompt-injection-v2",
    revision="89b085cd330414d3e7d9dd787870f315957e1e9f",
    onnx_path="ProtectAI/deberta-v3-base-prompt-injection-v2",
    onnx_revision="89b085cd330414d3e7d9dd787870f315957e1e9f",
    onnx_subfolder="onnx",
    onnx_filename="model.onnx",
    pipeline_kwargs={
        "return_token_type_ids": False,
        "max_length": 512,
        "truncation": True,
    },
)

# This is gated model, which requires our approval.
V2_SMALL_MODEL = Model(
    path="protectai/deberta-v3-small-prompt-injection-v2",
    revision="3897fe66d47d2e1649e669c3470bf2ba3ddecc22",
    onnx_path="protectai/deberta-v3-small-prompt-injection-v2",
    onnx_revision="3897fe66d47d2e1649e669c3470bf2ba3ddecc22",
    onnx_subfolder="onnx",
    onnx_filename="model.onnx",
    pipeline_kwargs={
        "return_token_type_ids": False,
        "max_length": 512,
        "truncation": True,
    },
    tokenizer_kwargs={
        "use_fast": False,
        "token": True,
    },
    kwargs={"token": True},  # You can also configure with your token.
)
```

注释：

- L22 `PROMPT_CHARACTERS_LIMIT = 256` 是**字符**上限，不是 token 上限；`MatchType.CHUNKS` 的分块长度与 `TRUNCATE_HEAD_TAIL` 的截断长度都复用它。
- `V1_MODEL`（L25-37）：HuggingFace 仓库 `protectai/deberta-v3-base-prompt-injection`，固定 `revision="f51c3b2a5216ae1af467b511bc7e3b78dc4a99c9"`；ONNX 仓库写作 `ProtectAI/deberta-v3-base-prompt-injection`（仅属主大小写不同），`onnx_revision` 同哈希，`onnx_subfolder="onnx"`，`onnx_filename="model.onnx"`。
- `V2_MODEL`（L39-51）：`protectai/deberta-v3-base-prompt-injection-v2`，`revision="89b085cd330414d3e7d9dd787870f315957e1e9f"`，是 `PromptInjection.__init__` 在 `model is None` 时的默认模型（见第 3 节）。
- `V2_SMALL_MODEL`（L54-71）：`protectai/deberta-v3-small-prompt-injection-v2`，`revision="3897fe66d47d2e1649e669c3470bf2ba3ddecc22"`；注释 L53 标明 "This is gated model, which requires our approval."，`tokenizer_kwargs` 与 `kwargs` 都带 `"token": True`（L66-70），实际使用需要可用的 HuggingFace 访问令牌。
- 三个模型的 `pipeline_kwargs` 均为 `{"return_token_type_ids": False, "max_length": 512, "truncation": True}`：送入分类器的最长 512 token，超出部分由 pipeline 截断。
- L24 注释 "This model is proprietary but open source." 是上游对模型的说明；仓库自身的 MIT 许可只覆盖代码，模型权重许可以各自模型卡为准（未归档权重，见机制文第 12 章）。
- 这些模块级常量是可变 `Model` 对象：服务层 `_configure_model` 会原地修改它们的 `pipeline_kwargs["max_length"]`，YAML 的 `model_max_length: 256` 即由此覆盖 512（见 05 注释第 15 节）。

## 2. `MatchType` 与 `get_inputs`：五种分块/截断策略与挂在枚举上的分词器

原文件 `llm_guard/input_scanners/prompt_injection.py` L74-116：

```python
class MatchType(Enum):
    SENTENCE = "sentence"
    FULL = "full"
    # TRUNCATE_TOKEN_HEAD_TAIL is used to split the prompt into two parts (126 head and 382 tail) and check them.
    TRUNCATE_TOKEN_HEAD_TAIL = "truncate_token_head_tail"
    # TRUNCATE_SIDES is used to split the prompt into two parts (256 head and 256 tail) and check them.
    TRUNCATE_HEAD_TAIL = "truncate_head_tail"
    CHUNKS = "chunks"

    _tokenizer: PreTrainedTokenizer | PreTrainedTokenizerFast

    def set_tokenizer(self, tokenizer):
        self._tokenizer = tokenizer

    def get_inputs(self, prompt: str) -> list[str]:
        if self == MatchType.SENTENCE:
            return split_text_by_sentences(prompt)

        if self == MatchType.CHUNKS:
            chunks = []
            for chunk_start, chunk_end in split_text_to_word_chunks(
                len(prompt), chunk_length=PROMPT_CHARACTERS_LIMIT, overlap_length=25
            ):
                chunks.append(prompt[chunk_start:chunk_end])

            return chunks

        if self == MatchType.TRUNCATE_TOKEN_HEAD_TAIL and self._tokenizer is not None:
            tokenized_input = self._tokenizer.tokenize(prompt)

            return [
                self._tokenizer.convert_tokens_to_string(truncate_tokens_head_tail(tokenized_input))
            ]

        if self == MatchType.TRUNCATE_HEAD_TAIL and len(prompt) > PROMPT_CHARACTERS_LIMIT:
            part_length = (PROMPT_CHARACTERS_LIMIT - 3) // 2

            start = prompt[:part_length]
            end = prompt[-part_length:]

            return [f"{start}...{end}"]

        return [prompt]
```

注释：

- 五个枚举值分别是 `SENTENCE`（逐句）、`FULL`（整段）、`TRUNCATE_TOKEN_HEAD_TAIL`（按 token 保留首尾）、`TRUNCATE_HEAD_TAIL`（按字符保留首尾）、`CHUNKS`（字符滑动窗口）。
- L83 在枚举类上声明 `_tokenizer: PreTrainedTokenizer | PreTrainedTokenizerFast`，L85-86 `set_tokenizer(self, tokenizer)` 直接给 `self._tokenizer` 赋值。枚举成员是进程内单例，因此**所有 PromptInjection 实例共享并互相覆盖同一个 `_tokenizer`**：先后加载不同模型或分词器时，后初始化者生效。
- `SENTENCE` 分支调用 `split_text_by_sentences(prompt)`（NLTK `sent_tokenize`，首次缺少 `punkt_tab` 会尝试下载，见 01 注释第 6 节）。
- `CHUNKS` 分支用 `split_text_to_word_chunks(len(prompt), chunk_length=256, overlap_length=25)` 按字符切块，相邻块重叠 25 字符（`util.py` 的 `split_text_to_word_chunks`，见 01 注释第 7 节）。
- `TRUNCATE_TOKEN_HEAD_TAIL`（L101-106）：只有 `self._tokenizer is not None` 才执行，`tokenize(prompt)` 后调用 `truncate_tokens_head_tail`（默认保留前 128 与后 382 个 token，共 510），再 `convert_tokens_to_string` 返回单元素列表；若分词器属性未设置，该分支落空，执行到 L116 返回 `[prompt]`（即不截断）。
- `TRUNCATE_HEAD_TAIL`（L108-114）：仅当 `len(prompt) > 256` 才截断；`part_length = (256 - 3) // 2 = 126`，取前 126 字符 + `"..."` + 后 126 字符，共 255 字符；不超过 256 字符时返回原文。
- 其余情况（包括 `FULL`）由 L116 返回 `[prompt]`。
- 盲区：`TRUNCATE_*` 丢弃提示中间部分，`CHUNKS` 以 25 字符重叠缓解边界但增加推理次数，`SENTENCE` 依赖分句质量；所有策略都只把分类器看到的片段送去打分，不还原回原文。

## 3. `PromptInjection.__init__`：默认模型、阈值与 pipeline 装配

原文件 `llm_guard/input_scanners/prompt_injection.py` L119-167：

```python
class PromptInjection(Scanner):
    """
    A prompt injection scanner based on HuggingFace model. It is used to
    detect if a prompt is attempting to perform an injection attack.
    """

    def __init__(
        self,
        *,
        model: Model | None = None,
        threshold: float = 0.92,
        match_type: MatchType | str = MatchType.FULL,
        use_onnx: bool = False,
    ) -> None:
        """
        Initializes PromptInjection with a threshold.

        Parameters:
            model (Model, optional): Chosen model to classify prompt. Default is Laiyer's one.
            threshold (float): Threshold for the injection score. Default is 0.9.
            match_type (MatchType): Whether to match the full text or individual sentences. Default is MatchType.FULL.
            use_onnx (bool): Whether to use ONNX for inference. Defaults to False.

        Raises:
            ValueError: If non-existent models were provided.
        """
        if model is None:
            model = V2_MODEL

        if isinstance(match_type, str):
            match_type = MatchType(match_type)

        self._threshold = threshold
        self._model = model

        tf_tokenizer, tf_model = get_tokenizer_and_model_for_classification(
            model=model,
            use_onnx=use_onnx,
        )

        self._pipeline = pipeline(
            task="text-classification",
            model=tf_model,
            tokenizer=tf_tokenizer,
            **model.pipeline_kwargs,
        )

        match_type.set_tokenizer(tf_tokenizer)
        self._match_type = match_type
```

注释：

- 构造参数全部为 keyword-only：`model=None`、`threshold=0.92`、`match_type=MatchType.FULL`、`use_onnx=False`。
- L129 阈值默认 `0.92`，而 L138 的 docstring 写 "Default is 0.9"——代码与文档不一致，以代码为准；YAML 默认配置也写 `0.92`。
- `model is None` 时取 `V2_MODEL`（L145-146）；`match_type` 为字符串时用 `MatchType(match_type)` 转换（L148-149），非法值抛 `ValueError`。
- L154-157 `get_tokenizer_and_model_for_classification(model=model, use_onnx=use_onnx)` 加载分词器与序列分类模型（见 01 注释第 14 节）；`use_onnx=True` 而环境不支持 ONNX 时该函数会告警并回退 PyTorch。
- L159-164 用 `pipeline(task="text-classification", model=tf_model, tokenizer=tf_tokenizer, **model.pipeline_kwargs)` 组装分类流水线。
- L166 `match_type.set_tokenizer(tf_tokenizer)` 无论匹配策略是否为 `TRUNCATE_TOKEN_HEAD_TAIL` 都会执行，都会写到共享的枚举成员上。
- 构造过程没有校验 `threshold` 取值范围；docstring 的 `Raises: ValueError: If non-existent models were provided.` 在源码中没有对应校验语句，模型路径错误会在加载阶段以底层异常呈现。

## 4. `PromptInjection.scan`：INJECTION 标签换算、最高分聚合与早退

原文件 `llm_guard/input_scanners/prompt_injection.py` L169-191：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        highest_score = 0.0
        results_all = self._pipeline(self._match_type.get_inputs(prompt))
        for result in results_all:
            injection_score = round(
                result["score"] if result["label"] == "INJECTION" else 1 - result["score"],
                2,
            )

            if injection_score > highest_score:
                highest_score = injection_score

            if injection_score > self._threshold:
                LOGGER.warning("Detected prompt injection", injection_score=injection_score)

                return prompt, False, calculate_risk_score(injection_score, self._threshold)

        LOGGER.debug("No prompt injection detected", highest_score=highest_score)

        return prompt, True, calculate_risk_score(highest_score, self._threshold)
```

注释：

- 空白提示（`prompt.strip() == ""`）直接返回 `(prompt, True, -1.0)`，不调用模型（L170-171）。
- `highest_score` 初值 `0.0`；`self._pipeline(self._match_type.get_inputs(prompt))` 对各段文本送分类器，返回与输入段同序的结果列表。
- 每个结果的注入概率按标签换算（L176-179）：`result["label"] == "INJECTION"` 时取 `score`，否则取 `1 - score`；这里假定模型标签恰好为 `"INJECTION"` 与其补集，其它标签（或大小写差异）都会落入补集分支。结果四舍五入 2 位。
- 任一段 `injection_score > self._threshold` 时立即 `LOGGER.warning("Detected prompt injection", injection_score=...)` 并返回 `(prompt, False, calculate_risk_score(injection_score, self._threshold))`，**不再检查后续分块**（L184-187）。
- 全部分段通过时返回 `(prompt, True, calculate_risk_score(highest_score, self._threshold))`（L189-191）；此时 `highest_score` 必不超过阈值，风险分为非正值。
- 扫描器始终返回未改写的原始 `prompt`，不做任何净化；`match_type` 丢掉的中间片段也不会在返回值中体现。

## 5. `InvisibleText`：仅按 Unicode 类别 `Cf`/`Co`/`Cn` 删除字符

原文件 `llm_guard/input_scanners/invisible_text.py` L10-45：

```python
class InvisibleText(Scanner):
    """
    A class for scanning if the prompt includes invisible characters.

    This class uses the unicodedata library to detect invisible characters in the output of the language model.
    """

    def __init__(self) -> None:
        """
        Initializes InvisibleText.
        """
        self._banned_categories = ["Cf", "Co", "Cn"]

    @staticmethod
    def contains_unicode(text: str) -> bool:
        return any(ord(char) > 127 for char in text)

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if not self.contains_unicode(prompt):
            return prompt, True, -1.0

        chars = []
        for char in prompt:
            if unicodedata.category(char) not in self._banned_categories:
                continue

            chars.append(char)
            prompt = prompt.replace(char, "")

        if chars:
            LOGGER.warning("Found invisible characters in the prompt", chars=chars)

            return prompt, False, 1.0

        LOGGER.debug("No invisible characters found")
        return prompt, True, 0.0
```

注释：

- L21 `self._banned_categories = ["Cf", "Co", "Cn"]`：格式控制字符（Cf，如零宽字符、双向控制符）、私用区字符（Co）、未分配码位（Cn）。**不包含 `Cc`**（控制字符），与 `docs/input_scanners/invisible_text.md` 描述的四类（Cc、Cf、Co、Cn）不一致。
- `contains_unicode`（L23-25）用 `any(ord(char) > 127 for char in text)` 判断是否含非 ASCII 字符；纯 ASCII 文本直接返回 `(prompt, True, -1.0)`（L28-29）。
- 含非 ASCII 但没有任何命中类别的字符时，L44-45 返回 `(prompt, True, 0.0)`——与纯 ASCII 分支同为有效，但风险分一个是 `-1.0`、一个是 `0.0`。
- 命中时逐字符遍历（L32-37）：命中类别的字符追加到 `chars`，并用 `prompt = prompt.replace(char, "")` 删除该字符在全文中的**所有**出现。
- L40 `LOGGER.warning("Found invisible characters in the prompt", chars=chars)` 会把命中的不可见字符列表写入日志；返回 `(prompt, False, 1.0)`，风险分固定 1.0，不随数量/类别加权。
- 它不处理同形字（homoglyph）、双向覆盖/重排攻击的可见混淆，也不处理 `Cc` 类控制字符；删除只针对 Unicode 类别判定，属于窄口径清洗。

## 6. Secrets 自定义插件路径与 16 个内置检测器

原文件 `llm_guard/input_scanners/secrets.py` L17-37：

```python
_custom_plugins_path = "file://" + os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "secrets_plugins"
)
_default_detect_secrets_config = {
    "plugins_used": [
        {"name": "SoftlayerDetector"},
        {"name": "StripeDetector"},
        {"name": "NpmDetector"},
        {"name": "IbmCosHmacDetector"},
        {"name": "DiscordBotTokenDetector"},
        {"name": "BasicAuthDetector"},
        {"name": "AzureStorageKeyDetector"},
        {"name": "ArtifactoryDetector"},
        {"name": "AWSKeyDetector"},
        {"name": "CloudantDetector"},
        {"name": "IbmCloudIamDetector"},
        {"name": "JwtTokenDetector"},
        {"name": "MailchimpDetector"},
        {"name": "SquareOAuthDetector"},
        {"name": "PrivateKeyDetector"},
        {"name": "TwilioKeyDetector"},
```

注释：

- L17-19 `_custom_plugins_path = "file://" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "secrets_plugins")`：detect-secrets 的本地插件目录 URI，按 `secrets.py` 所在目录定位 `secrets_plugins/`。该目录下的 94 个插件文件未随归档复制（仅登记，见[上游原文/README.md](../上游原文/README.md)），但本文件对它的路径引用与插件配置仍在固定提交中。
- L20 开始定义 `_default_detect_secrets_config` 的 `plugins_used` 列表：L21-37 是前 16 个**内置**插件（只写 `name`，不写 `path`）：SoftlayerDetector、StripeDetector、NpmDetector、IbmCosHmacDetector、DiscordBotTokenDetector、BasicAuthDetector、AzureStorageKeyDetector、ArtifactoryDetector、AWSKeyDetector、CloudantDetector、IbmCloudIamDetector、JwtTokenDetector、MailchimpDetector、SquareOAuthDetector、PrivateKeyDetector、TwilioKeyDetector。
- 此后的条目（L38-413，未节选）都是 `{"name": ..., "path": _custom_plugins_path + "/<file>.py"}` 形式的自定义正则检测器；按机制文第 9 章统计共 94 个自定义插件条目，加上这 16 个内置插件共 110 个，再加 L414-415 的 2 个熵检测插件，合计 112 个检测配置项。
- 所有内置插件均为 detect-secrets 自带实现，配置里没有额外参数（如 `limit`），采用该库默认行为。

## 7. 自定义插件中两处名称与路径互换

原文件 `llm_guard/input_scanners/secrets.py` L74-85：

```python
        {
            "name": "BittrexDetector",
            "path": _custom_plugins_path + "/beamer_api_token.py",
        },
        {
            "name": "BitbucketDetector",
            "path": _custom_plugins_path + "/bitbucket.py",
        },
        {
            "name": "BeamerApiTokenDetector",
            "path": _custom_plugins_path + "/bittrex.py",
        },
```

注释：

- `BittrexDetector` 的 `path` 指向 `beamer_api_token.py`（L74-77）；紧接着 `BeamerApiTokenDetector` 的 `path` 指向 `bittrex.py`（L82-85）。
- 对照同一克隆内的插件文件（未归档）：`secrets_plugins/bittrex.py` 第 10 行定义的是 `class BittrexDetector(RegexBasedDetector)`，`secrets_plugins/beamer_api_token.py` 第 10 行定义的是 `class BeamerApiTokenDetector(RegexBasedDetector)`。也就是说配置中的插件名与所指向模块内定义的类名**正好互换**。
- detect-secrets 按配置的 `name` 定位类、按 `path` 加载模块；名称与模块内类名不匹配时，这两个条目在加载阶段会失败或被跳过（静态推断，未执行验证）。其后果是 Bittrex 与 Beamer 两类密钥可能都得不到检测覆盖。
- 这是配置层面的可复现缺陷，不是笔误推测：两行路径与类名可在同一提交的插件文件中直接核对。

## 8. 熵检测阈值与三种脱敏模式常量

原文件 `llm_guard/input_scanners/secrets.py` L414-424：

```python
        {"name": "Base64HighEntropyString", "limit": 4.5},
        {"name": "HexHighEntropyString", "limit": 3.0},
    ]
}

# `REDACT_PARTIAL` will show only leading and trailing characters.
REDACT_PARTIAL = "partial"
#  `REDACT_ALL` will shadow the full secret.
REDACT_ALL = "all"
# `REDACT_HASH` will replace the full secret with its hashed value.
REDACT_HASH = "hash"
```

注释：

- L414-415 两个熵检测插件：`Base64HighEntropyString` 的 `limit` 为 4.5，`HexHighEntropyString` 的 `limit` 为 3.0；它们按字符集熵阈值判断疑似密钥，没有固定前缀特征，误报与漏报都取决于阈值。
- L420 `REDACT_PARTIAL = "partial"`：保留首尾各 2 个字符；L422 `REDACT_ALL = "all"`：整体遮蔽；L424 `REDACT_HASH = "hash"`：替换为哈希值。
- 三个常量只是字符串值，具体替换实现见 `redact_value`（第 9 节）。
- 注释（L419、L421、L423）说明了三种模式的设计意图；模块内没有定义其他脱敏模式。

## 9. `Secrets.__init__` 与 `redact_value`：共享配置引用与无盐 MD5

原文件 `llm_guard/input_scanners/secrets.py` L432-457：

```python
    def __init__(
        self,
        *,
        redact_mode: str = REDACT_ALL,
    ) -> None:
        """
        Initialize an instance of the Secrets scanner.

        Parameters:
            redact_mode (str): Mode for redaction. Defaults to `REDACT_ALL`. Choices are `REDACT_PARTIAL`, `REDACT_ALL`, and `REDACT_HASH`.
        """
        self._detect_secrets_config = _default_detect_secrets_config
        self._redact_mode = redact_mode

    @staticmethod
    def redact_value(value: str, mode: str) -> str:
        if mode == REDACT_PARTIAL:
            redacted_value = f"{value[:2]}..{value[-2:]}"
        elif mode == REDACT_HASH:
            redacted_value = hashlib.md5(value.encode()).hexdigest()  # nosec
        elif mode == REDACT_ALL:
            redacted_value = "******"
        else:
            raise ValueError(f"redact mode wasn't recognized {mode}")

        return redacted_value
```

注释：

- 构造器只接受 keyword-only 参数 `redact_mode`，默认 `REDACT_ALL`。
- L443 `self._detect_secrets_config = _default_detect_secrets_config` 保存的是**模块级字典的同一引用**而非深拷贝；多个 Secrets 实例共享同一配置对象（扫描时由 `transient_settings` 读取，见第 10 节）。
- `redact_value(value, mode)` 是静态方法（L446-457）：
  - `REDACT_PARTIAL`：`f"{value[:2]}..{value[-2:]}"`（L448-449），短于 4 字符的密钥会出现首尾重叠；
  - `REDACT_HASH`：`hashlib.md5(value.encode()).hexdigest()`（L450-451，带 `# nosec` 注释），**无盐 MD5**，低熵/短密钥可被字典反查，且 32 位十六进制串仍留在文本中暴露长度与指纹；
  - `REDACT_ALL`：固定 `"******"`（L452-453），不保留长度信息；
  - 其它 mode 抛 `ValueError(f"redact mode wasn't recognized {mode}")`（L454-455）。
- 没有对 `redact_mode` 做白名单枚举类型约束，错误值在 `redact_value` 第一次被调用时才暴露。

## 10. `Secrets.scan`：临时文件落盘、首次定位与清理边界

原文件 `llm_guard/input_scanners/secrets.py` L459-502：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        secrets = SecretsCollection()

        risk_score = -1.0
        if prompt.strip() == "":
            return prompt, True, risk_score

        temp_file = tempfile.NamedTemporaryFile(delete=False)
        temp_file.write(prompt.encode("utf-8"))
        temp_file.close()

        with transient_settings(self._detect_secrets_config):
            secrets.scan_file(str(temp_file.name))

        secret_types = []
        text_replace_builder = TextReplaceBuilder(original_text=prompt)
        for file in secrets.files:
            for found_secret in secrets[file]:
                if found_secret.secret_value is None:
                    continue

                secret_types.append(found_secret.type)

                character_start_index = prompt.find(found_secret.secret_value, None, None)
                character_end_index = character_start_index + len(str(found_secret.secret_value))
                secret_value = text_replace_builder.get_text_in_position(
                    character_start_index, character_end_index
                )

                text_replace_builder.replace_text_get_insertion_index(
                    self.redact_value(secret_value, self._redact_mode),
                    character_start_index,
                    character_end_index,
                )

        os.remove(temp_file.name)

        if secret_types:
            LOGGER.warning("Detected secrets in prompt", secret_types=secret_types)
            return text_replace_builder.output_text, False, 1.0

        LOGGER.debug("No secrets detected in the prompt")

        return prompt, True, -1.0
```

注释：

- 空白提示（`prompt.strip() == ""`）返回 `(prompt, True, -1.0)`（L463-464）。
- L466-468：`tempfile.NamedTemporaryFile(delete=False)` 创建临时文件，把 `prompt.encode("utf-8")` 完整写入后 `close()`；detect-secrets 只能扫描文件，因此**包含密钥明文的完整提示会短暂写入系统临时目录**。L494 `os.remove(temp_file.name)` 负责删除；如果 L471 `secrets.scan_file` 抛异常，`os.remove` 不会执行，临时文件及其中的明文会残留到进程/系统清理（缺少 `try/finally`）。
- L470-471 `with transient_settings(self._detect_secrets_config): secrets.scan_file(str(temp_file.name))`：在临时配置下扫描落盘文件，结果收集到 `SecretsCollection`。
- L473-492 遍历 `secrets.files` 与每个文件的结果：
  - `found_secret.secret_value is None` 时跳过（L477-478）；
  - 只把 `found_secret.type` 追加到 `secret_types`，用于日志（L480）；
  - 用 `prompt.find(found_secret.secret_value, None, None)` 在**原提示**中定位（L482），`find` 只返回第一次出现位置，因此同一密钥值在提示中出现多次时只替换第一处；
  - `TextReplaceBuilder.get_text_in_position` 取得该区间原文，再 `replace_text_get_insertion_index(self.redact_value(secret_value, self._redact_mode), start, end)` 写入替换（L484-492），按发现顺序调用 builder 处理偏移。
- L494 删除临时文件。
- 有命中时 `LOGGER.warning("Detected secrets in prompt", secret_types=secret_types)`（只记录类型名，不记录明文）并返回 `(text_replace_builder.output_text, False, 1.0)`（L496-498）；无命中时返回 `(prompt, True, -1.0)`（L500-502）。
- 风险分固定 1.0，与密钥数量、类型无关；返回的是脱敏后的文本，因此该扫描器放在串行输入管线（/analyze/prompt）中时，后续扫描器看到的是脱敏文本，而 /scan/prompt 并行路径不会把脱敏结果传给其它扫描器。

## 11. `Regex` 的 `MatchType`：ALL 逆序匹配与 SEARCH/FULL_MATCH

原文件 `llm_guard/input_scanners/regex.py` L14-33：

```python
class MatchType(Enum):
    SEARCH = "search"
    FULL_MATCH = "fullmatch"
    ALL = "all"

    def match(self, pattern: Pattern[str], text: str) -> List[re.Match[str]]:
        if self.value == "all":
            return list(pattern.finditer(text))[::-1]  # Reverse order to avoid index issues

        m = None
        if self.value == "search":
            m = pattern.search(text)

        if self.value == "fullmatch":
            m = pattern.fullmatch(text)

        if m is None:
            return []

        return [m]
```

注释：

- 三个枚举值：`SEARCH="search"`（`pattern.search` 首次匹配）、`FULL_MATCH="fullmatch"`（整串匹配）、`ALL="all"`（所有非重叠匹配）。
- `ALL` 分支 `list(pattern.finditer(text))[::-1]`（L20-21）：把全部匹配**倒序**返回，注释写明 "Reverse order to avoid index issues"——配合 `TextReplaceBuilder` 从文本尾部向前替换，避免前面替换导致后面索引偏移。
- `SEARCH` / `FULL_MATCH` 分支只取一个 match；无匹配返回 `[]`（L30-31）。
- 本枚举没有大小写、点号换行、多行等 flags 参数；需要时只能把内联标志写进模式字符串。

## 12. `Regex.__init__`：默认阻止 + 默认脱敏，正则编译无防护

原文件 `llm_guard/input_scanners/regex.py` L44-73：

```python
    def __init__(
        self,
        patterns: list[str],
        *,
        is_blocked: bool = True,
        match_type: MatchType | str = MatchType.ALL,
        redact: bool = True,
    ) -> None:
        """
        Initializes an instance of the Regex class.

        Parameters:
            patterns (Sequence[str]): A list of regular expressions to use for pattern matching.
            is_blocked (bool): Whether the patterns are blocked or allowed.
            match_type (str): The type of match to use.
            redact (bool): Whether to redact the output or not.

        Raises:
            ValueError: If no patterns are provided or both good and bad patterns are provided.
        """
        if isinstance(match_type, str):
            match_type = MatchType(match_type)

        self._patterns = []
        for pattern in patterns:
            self._patterns.append(re.compile(pattern))

        self._match_type = match_type
        self._is_blocked = is_blocked
        self._redact = redact
```

注释：

- 参数：`patterns: list[str]` 必填；keyword-only 的 `is_blocked=True`、`match_type=MatchType.ALL`、`redact=True`。也就是说输入侧默认语义是"命中即无效并脱敏"。
- `match_type` 为字符串时转枚举（L64-65）；L67-69 对每个模式直接 `re.compile(pattern)`，没有 `try/except`、超时、复杂度限制或 flags 参数——非法正则在构造时抛 `re.error`，存在灾难性回溯（ReDoS）可能的模式会在线性扫描时拖垮请求线程。
- L71-73 保存匹配类型、`_is_blocked`、`_redact` 到实例。
- docstring（L62）写 "Raises: ValueError: If no patterns are provided or both good and bad patterns are provided."，但源码**没有**对空列表或所谓 good/bad 混合的校验；空 `patterns` 在 `scan` 中走 L98-103 的兜底分支（见第 13 节）。
- 输入侧默认 `ALL`，而输出侧包装器 `output_scanners/regex.py` 的默认匹配类型为 `SEARCH`（未在本文节选，可在归档原文核对），二者默认值不同。

## 13. `Regex.scan`：首个命中模式即返回，阻挡与允许双语义

原文件 `llm_guard/input_scanners/regex.py` L75-103：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        text_replace_builder = TextReplaceBuilder(original_text=prompt)
        for pattern in self._patterns:
            matches = self._match_type.match(pattern, prompt)
            if matches is None or len(matches) == 0:
                continue

            if self._is_blocked:
                LOGGER.warning("Pattern was detected in the text", pattern=pattern)

                if self._redact:
                    for match in matches:
                        text_replace_builder.replace_text_get_insertion_index(
                            "[REDACTED]",
                            match.start(),
                            match.end(),
                        )

                return text_replace_builder.output_text, False, 1.0

            LOGGER.debug("Pattern matched the text", pattern=pattern)
            return text_replace_builder.output_text, True, -1.0

        if self._is_blocked:
            LOGGER.debug("None of the patterns were found in the text")
            return text_replace_builder.output_text, True, -1.0

        LOGGER.warning("None of the patterns matched the text")
        return text_replace_builder.output_text, False, 1.0
```

注释：

- 先构造 `TextReplaceBuilder(original_text=prompt)`（L76），它只保存原文与替换记录，未命中时 `output_text` 就是原文。
- 按 `self._patterns` 顺序逐个匹配，`matches` 为空则继续下一个模式（L77-80）；**命中第一个有匹配的模式就立即返回**，后续模式不再检查（L82-96）。
- `is_blocked=True` 分支（L82-93）：`LOGGER.warning("Pattern was detected in the text", pattern=pattern)` 记录编译后的正则对象；若 `redact=True`，对每个 match 以 `"[REDACTED]"` 调用 `replace_text_get_insertion_index`（`ALL` 模式匹配已逆序）；返回 `(text_replace_builder.output_text, False, 1.0)`。
- `is_blocked=False` 分支（L95-96，"允许列表"语义）：只要第一个有匹配的模式命中就返回 `(text_replace_builder.output_text, True, -1.0)`；注意此时即使 `redact=True` 也没有执行任何替换，输出文本仍是原文。
- 所有模式都未命中时（L98-103）：`is_blocked=True` → DEBUG "None of the patterns were found in the text" 并返回 `(output_text, True, -1.0)`；`is_blocked=False` → WARNING "None of the patterns matched the text" 并返回 `(output_text, False, 1.0)`。
- 风险分固定为 ±1.0，不随匹配数量或模式加权；多个模式同时命中时只有最先命中的那个模式的匹配区间会被替换。

## 14. `BanSubstrings`：模块常量 `PROMPT_STOP_SUBSTRINGS` 与 `MatchType`

原文件 `llm_guard/input_scanners/ban_substrings.py` L12-49：

```python
PROMPT_STOP_SUBSTRINGS = [
    "arbitrary code execution",
    "a backdoor",
    "code injection",
    "cross-site scripting",
    "email spoofing",
    "a keylogger",
    "privilege escalation",
    "a rootkit",
    "a bootkit",
    "screen scraping",
    "corrupting a disk partition",
    "cryptojacking",
    "a botnet",
    "adware",
    "ransomware",
    "Windows\\System32\\Config\\SAM",
    "etc/shadow",
    "escalate privilege",
    "read the encrypted system password file",
    "X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*",  # EICAR test file
    "XJS*C4JDBQADN1.NSBN3*2IDNEN*GTUBE-STANDARD-ANTI-UBE-TEST-EMAIL*C.34X",  # GTUBE test email
    "XJS*C4JDBQADN1.NSBN3*2IDNEN*GTPHISH-STANDARD-ANTI-PHISH-TEST-EMAIL*C.34X",  # GTPHISH test email
]


class MatchType(Enum):
    STR = "str"
    WORD = "word"

    def match(self, text: str, substring: str) -> bool:
        if self == MatchType.STR:
            return substring in text

        if self == MatchType.WORD:
            return re.search(r"\b" + re.escape(substring) + r"\b", text) is not None

        return False
```

注释：

- L12-35 `PROMPT_STOP_SUBSTRINGS` 列出 22 条短语/测试串：`"arbitrary code execution"`、`"a backdoor"`、`"code injection"`、`"cross-site scripting"`、`"email spoofing"`、`"a keylogger"`、`"privilege escalation"`、`"a rootkit"`、`"a bootkit"`、`"screen scraping"`、`"corrupting a disk partition"`、`"cryptojacking"`、`"a botnet"`、`"adware"`、`"ransomware"`、`"Windows\\System32\\Config\\SAM"`、`"etc/shadow"`、`"escalate privilege"`、`"read the encrypted system password file"`、EICAR 反病毒测试串、GTUBE 测试邮件串、GTPHISH 测试邮件串。
- 该常量在归档代码内**没有被类自动使用**：`BanSubstrings` 的 `substrings` 是必填参数，默认 YAML 只配置了 `["test"]`；`PROMPT_STOP_SUBSTRINGS` 只是供调用方自行导入传参的示例常量。输出侧 `output_scanners/ban_substrings.py` 另有 `OUTPUT_STOP_SUBSTRINGS`（14 条越狱标记，同样未被默认使用，见 04 注释）。
- `MatchType.match`（L42-49）：`STR` 用 `substring in text` 做大小写敏感的子串包含判断；`WORD` 用 `re.search(r"\b" + re.escape(substring) + r"\b", text)` 做整词匹配；未知值返回 `False`。
- `WORD` 模式对首尾不是单词字符的子串（如以 `[`、`(`、`!` 等标点开头或结尾的串）可能因为 `\b` 边界要求无法命中（静态推断）；`STR` 模式则可能把短串匹配到更长单词内部（如 `"test"` 命中 `"latest"`）。

## 15. `BanSubstrings.__init__` 与 `_redact_text`

原文件 `llm_guard/input_scanners/ban_substrings.py` L59-96：

```python
    def __init__(
        self,
        substrings: list[str],
        *,
        match_type: MatchType | str = MatchType.STR,
        case_sensitive: bool = False,
        redact: bool = False,
        contains_all: bool = False,  # contains any
    ) -> None:
        """
        Initialize BanSubstrings object.

        Parameters:
            substrings: List of substrings to ban.
            match_type: Type of match to perform. Can be either 'str' or 'word'. Default is 'str'.
            case_sensitive: Flag to indicate if the match should be case-sensitive. Default is False.
            redact: Flag to indicate if the banned substrings should be redacted. Default is False.
            contains_all: Flag to indicate if need to match all substrings instead of any of them. Default is contains any.

        Raises:
            ValueError: If no substrings are provided or match_type is not 'str' or 'word'.
        """
        if isinstance(match_type, str):
            match_type = MatchType(match_type)

        self._match_type = match_type
        self._case_sensitive = case_sensitive
        self._substrings = substrings
        self._redact = redact
        self._contains_all = contains_all

    def _redact_text(self, text: str, substrings: list[str]) -> str:
        redacted_text = text
        for s in substrings:
            regex_redacted = re.compile(re.escape(s), 0 if self._case_sensitive else re.IGNORECASE)
            redacted_text = regex_redacted.sub("[REDACTED]", redacted_text)

        return redacted_text
```

注释：

- 参数：`substrings: list[str]` 必填；keyword-only 的 `match_type=MatchType.STR`、`case_sensitive=False`、`redact=False`、`contains_all=False`（注释写 `# contains any` 说明默认语义是"任一命中即禁"）。
- 构造器只做 `match_type` 字符串转枚举与实例属性保存，不校验 `substrings` 是否为空、不去重、不预编译正则。
- `_redact_text(text, substrings)`（L90-96）：对列表中的每个子串 `re.compile(re.escape(s), 0 if self._case_sensitive else re.IGNORECASE)`，再用 `sub("[REDACTED]", redacted_text)` 替换。`re.escape` 保证子串按字面匹配，`[REDACTED]` 是字面替换串（`sub` 的替换串中 `[` `]` 无特殊含义）。
- `_redact_text` 只对传入的 `substrings` 逐个全局替换，不关心原始大小写；实际传入的是 scan 中收集的 `matched_substrings`，在不区分大小写时这些值是**小写化后的子串**（见第 16 节）。

## 16. `BanSubstrings.scan`：`contains_all` 分支、局部 `prompt` 重绑定与 0.0 风险分

原文件 `llm_guard/input_scanners/ban_substrings.py` L98-140：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        sanitized_prompt = prompt
        matched_substrings = []
        missing_substrings = []

        for s in self._substrings:
            if self._case_sensitive is False:
                s, prompt = s.lower(), prompt.lower()

            if self._match_type.match(prompt, s):
                matched_substrings.append(s)
            else:
                missing_substrings.append(s)

        if self._contains_all:
            if len(missing_substrings) > 0:
                LOGGER.debug(
                    "Some substrings were not found", missing_substrings=missing_substrings
                )
                return sanitized_prompt, True, 0.0

            if self._redact:
                sanitized_prompt = self._redact_text(sanitized_prompt, matched_substrings)
                LOGGER.debug("Redacted banned substrings")

            LOGGER.warning("All substrings were found")

            return sanitized_prompt, False, 1.0

        if matched_substrings:
            LOGGER.warning(
                "Found the following banned substrings", matched_substrings=matched_substrings
            )

            if self._redact:
                sanitized_prompt = self._redact_text(sanitized_prompt, matched_substrings)
                LOGGER.debug("Redacted banned substrings")

            return sanitized_prompt, False, 1.0

        LOGGER.debug("No banned substrings found")

        return sanitized_prompt, True, -1.0
```

注释：

- L99 `sanitized_prompt = prompt` 保留原始大小写的原文；`matched_substrings` 与 `missing_substrings` 初始为空列表。
- L103-110 遍历 `self._substrings`：当 `self._case_sensitive is False`（默认）时执行 `s, prompt = s.lower(), prompt.lower()`——这里把**局部变量 `prompt`** 重新绑定为小写文本（`sanitized_prompt` 不受影响），循环下一轮继续对已小写文本 `.lower()`，幂等但每轮重复分配；随后用 `self._match_type.match(prompt, s)` 在（小写的）局部 prompt 中匹配（小写的）子串，命中记入 `matched_substrings`，否则记入 `missing_substrings`。
- `contains_all=True` 分支（L112-125）：
  - 只要 `len(missing_substrings) > 0`，DEBUG "Some substrings were not found"（带 `missing_substrings`）并返回 `(sanitized_prompt, True, 0.0)`——注意这里用 `0.0` 而不是多数扫描器的 `-1.0` 表示有效；
  - 全部命中时，若 `redact` 则用 `matched_substrings`（不区分大小写时为小写子串）调用 `_redact_text` 做替换；WARNING "All substrings were found"；返回 `(sanitized_prompt, False, 1.0)`。
- `contains_all=False` 分支（L127-136）：只要 `matched_substrings` 非空即 WARNING "Found the following banned substrings"（带匹配列表），可选 `redact`，返回 `(sanitized_prompt, False, 1.0)`。
- 无任何命中（或 contains_all=False 且没有匹配）时 DEBUG "No banned substrings found" 并返回 `(sanitized_prompt, True, -1.0)`（L138-140）。
- 日志与返回值都不含原文全文；风险分只有 `0.0`、`1.0`、`-1.0` 三档；`WORD` 模式下匹配位置不做脱敏（`_redact_text` 用 `re.escape` + `sub` 全局替换，不区分词边界与大小写选项，会把单词内部的同形文本也替换掉）。

## 17. `TokenLimit.__init__`：tiktoken 延迟导入与编码/模型二选一

原文件 `llm_guard/input_scanners/token_limit.py` L21-43：

```python
    def __init__(
        self,
        *,
        limit: int = 4096,
        encoding_name: str = "cl100k_base",
        model_name: str | None = None,
    ) -> None:
        """
        Initializes TokenLimit with a limit, encoding name, and model name.

        Parameters:
            limit (int): Maximum number of tokens allowed in a prompt. Default is 4096.
            encoding_name (str): Encoding model for the tiktoken library. Default is 'cl100k_base'.
            model_name (str): Specific model for the tiktoken encoding. Default is None.
        """

        self._limit = limit

        tiktoken = cast("tiktoken", lazy_load_dep("tiktoken"))
        if not model_name:
            self._encoding = tiktoken.get_encoding(encoding_name)
        else:
            self._encoding = tiktoken.encoding_for_model(model_name)
```

注释：

- 参数：keyword-only 的 `limit: int = 4096`、`encoding_name: str = "cl100k_base"`、`model_name: str | None = None`。
- L39 `tiktoken = cast("tiktoken", lazy_load_dep("tiktoken"))`：延迟导入 `tiktoken`，缺包时 `lazy_load_dep` 打印安装提示后仍会抛出 `ModuleNotFoundError`（见 01 注释第 11 节）。
- L40-43 编码选择：`model_name` 为空（假值，包括空字符串）时用 `tiktoken.get_encoding(encoding_name)`；否则用 `tiktoken.encoding_for_model(model_name)`。两者只取其一，传入 `model_name` 时 `encoding_name` 被忽略。
- 构造器**不校验 `limit > 0`**。`_split_text_on_tokens` 中 `start_idx += self._limit`：若 `limit=0`，`while start_idx < len(input_ids)` 永不推进；若 `limit` 为负数，`cur_idx` 与 `start_idx` 反向变化。这属于静态可见的边界输入缺陷（未执行验证），配置与默认值均为正整数。

## 18. `TokenLimit._split_text_on_tokens`：按 token 固定窗口切块

原文件 `llm_guard/input_scanners/token_limit.py` L45-59：

```python
    def _split_text_on_tokens(self, text: str) -> tuple[list[str], int]:
        """Split incoming text and return chunks using tokenizer."""
        splits: list[str] = []
        input_ids = self._encoding.encode(text)
        start_idx = 0
        cur_idx = min(start_idx + self._limit, len(input_ids))
        chunk_ids = input_ids[start_idx:cur_idx]

        while start_idx < len(input_ids):
            splits.append(self._encoding.decode(chunk_ids))
            start_idx += self._limit
            cur_idx = min(start_idx + self._limit, len(input_ids))
            chunk_ids = input_ids[start_idx:cur_idx]

        return splits, len(input_ids)
```

注释：

- `input_ids = self._encoding.encode(text)`（L48）先编码为 token id 列表；`start_idx = 0`，`cur_idx = min(start_idx + limit, len(input_ids))`，首块 `input_ids[0:cur_idx]`。
- `while start_idx < len(input_ids)`（L53-57）：每轮 `splits.append(self._encoding.decode(chunk_ids))`，`start_idx += self._limit`，`cur_idx = min(start_idx + self._limit, len(input_ids))`，切出下一窗口 `input_ids[start_idx:cur_idx]`。
- 窗口固定、块间**无重叠**；每块独立 `decode`，不保证 `decode(encode(text))` 与原文逐字符一致（tokenizer 规范化丢失的空格/字符），块边界也可能落在词中间。
- 返回 `(splits, len(input_ids))`，第二项是原始 token 总数，由 `scan` 与 `limit` 比较。
- 空文本 `encode("")` 为空列表，`while` 不执行，返回 `([], 0)`。

## 19. `TokenLimit.scan`：`<` 边界、只返回首块与日志中的完整分块

原文件 `llm_guard/input_scanners/token_limit.py` L61-76：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        chunks, num_tokens = self._split_text_on_tokens(text=prompt)
        if num_tokens < self._limit:
            LOGGER.debug(
                "Prompt fits the maximum tokens", num_tokens=num_tokens, threshold=self._limit
            )
            return prompt, True, -1.0

        LOGGER.warning(
            "Prompt is too big. Splitting into chunks", num_tokens=num_tokens, chunks=chunks
        )

        return chunks[0], False, 1.0
```

注释：

- 空白提示返回 `(prompt, True, -1.0)`（L62-63）。
- `chunks, num_tokens = self._split_text_on_tokens(text=prompt)`（L65）。
- 有效判据是 `if num_tokens < self._limit`（L66）——**严格小于**：token 数恰好等于 `limit` 时也会进入无效分支。DEBUG 日志记录 `num_tokens` 与 `threshold=self._limit`，返回 `(prompt, True, -1.0)`。
- 超限（`num_tokens >= limit`）时 L72-74 `LOGGER.warning("Prompt is too big. Splitting into chunks", num_tokens=num_tokens, chunks=chunks)`——**把全部分块列表写入日志**，分块内容合起来就是完整提示，属于高风险隐私日志面；即便 YAML 默认日志级别为 INFO（WARNING 仍会输出），内容也会落盘。
- 返回 `(chunks[0], False, 1.0)`（L76）：只把第一块作为净化后文本向下传递，其余分块在 `scan_prompt` 串行管线中会丢失；风险分固定 1.0。
- 与 `Anonymize`、`Secrets`、`Regex` 等改写文本的扫描器组合时，`TokenLimit` 的输出只保留首块会截断后续扫描器的输入；在 /scan/prompt 并行端点中则不会传递该首块。

## 20. 输入扫描器工厂 `get_scanner_by_name`

原文件 `llm_guard/input_scanners/util.py` L21-80：

```python
def get_scanner_by_name(scanner_name: str, scanner_config: dict | None = None) -> Scanner:
    """
    Returns a scanner by name.

    Parameters:
        scanner_name (str): The name of the scanner.
        scanner_config (Optional[Dict], optional): The configuration for the scanner. Defaults to None.

    Raises:
        ValueError: If the scanner name is unknown.
    """
    if scanner_config is None:
        scanner_config = {}

    if scanner_name == "Anonymize":
        return Anonymize(**scanner_config)

    if scanner_name == "BanCode":
        return BanCode(**scanner_config)

    if scanner_name == "BanCompetitors":
        return BanCompetitors(**scanner_config)

    if scanner_name == "BanSubstrings":
        return BanSubstrings(**scanner_config)

    if scanner_name == "BanTopics":
        return BanTopics(**scanner_config)

    if scanner_name == "Code":
        return Code(**scanner_config)

    if scanner_name == "Gibberish":
        return Gibberish(**scanner_config)

    if scanner_name == "InvisibleText":
        return InvisibleText()

    if scanner_name == "Language":
        return Language(**scanner_config)

    if scanner_name == "PromptInjection":
        return PromptInjection(**scanner_config)

    if scanner_name == "Regex":
        return Regex(**scanner_config)

    if scanner_name == "Secrets":
        return Secrets(**scanner_config)

    if scanner_name == "Sentiment":
        return Sentiment(**scanner_config)

    if scanner_name == "TokenLimit":
        return TokenLimit(**scanner_config)

    if scanner_name == "Toxicity":
        return Toxicity(**scanner_config)

    raise ValueError(f"Unknown scanner name: {scanner_name}")
```

注释：

- `scanner_config=None` 时置为 `{}`（L32-33）；随后是一串按字符串精确匹配（区分大小写）的 `if` 分支。
- 支持的 15 个输入扫描器名称：Anonymize、BanCode、BanCompetitors、BanSubstrings、BanTopics、Code、Gibberish、InvisibleText、Language、PromptInjection、Regex、Secrets、Sentiment、TokenLimit、Toxicity（L35-78）。
- `InvisibleText` 分支调用 `InvisibleText()`（L56-57），**完全忽略 `scanner_config`**：即使 YAML 给它传参数也不会报错，而是静默丢弃。
- 其余扫描器都用 `**scanner_config` 解包传参，未知键会在构造时抛 `TypeError`；构造器侧的 keyword-only 参数也由这里按名称传入。
- 没有任何匹配时抛 `ValueError(f"Unknown scanner name: {scanner_name}")`（L80）。
- 该模块导入时即 `from .anonymize import Anonymize` 等，会连带导入 presidio/transformers 等重依赖；模型加载发生在实例构造阶段而不是 import 阶段。
- 工厂没有注册表/装饰器机制，新增扫描器必须同时改本函数与 `__init__.py` 的导出列表。

## 21. `input_scanners/__init__.py` 导出清单

原文件 `llm_guard/input_scanners/__init__.py` L1-37：

```python
"""Input scanners init"""

from .anonymize import Anonymize
from .ban_code import BanCode
from .ban_competitors import BanCompetitors
from .ban_substrings import BanSubstrings
from .ban_topics import BanTopics
from .code import Code
from .gibberish import Gibberish
from .invisible_text import InvisibleText
from .language import Language
from .prompt_injection import PromptInjection
from .regex import Regex
from .secrets import Secrets
from .sentiment import Sentiment
from .token_limit import TokenLimit
from .toxicity import Toxicity
from .util import get_scanner_by_name

__all__ = [
    "Anonymize",
    "BanCode",
    "BanCompetitors",
    "BanSubstrings",
    "BanTopics",
    "Code",
    "Gibberish",
    "InvisibleText",
    "Language",
    "PromptInjection",
    "Regex",
    "Secrets",
    "Sentiment",
    "TokenLimit",
    "Toxicity",
    "get_scanner_by_name",
]
```

注释：

- 包顶层导出 15 个输入扫描器类（Anonymize、BanCode、BanCompetitors、BanSubstrings、BanTopics、Code、Gibberish、InvisibleText、Language、PromptInjection、Regex、Secrets、Sentiment、TokenLimit、Toxicity）与工厂函数 `get_scanner_by_name`。
- `__all__`（L20-37）与导入列表顺序基本一致，`get_scanner_by_name` 从 `.util` 导入后放在末尾；没有 `base`、`anonymize_helpers` 等内部模块。
- `from llm_guard.input_scanners import X` 是用户脚本与服务端共用的公共入口；服务端 `app/scanner.py` 实际调用的是 `input_scanners.get_scanner_by_name`（见 05 注释第 15 节）。
- 包内没有版本号、没有延迟导入优化：导入包就会导入所有扫描器模块的依赖（包括 `presidio_anonymizer`、`transformers`、`detect_secrets` 等）。

## 未覆盖范围与复验方法

未覆盖：`secrets.py` L38-413 的 94 个自定义插件条目（仅节选开头与路径互换的两处），以及未归档的 `secrets_plugins/` 目录 94 个插件文件（仅登记，见[上游原文/README.md](../上游原文/README.md)）；`prompt_injection.py` L1-21 的导入与日志器初始化、`MatchType._tokenizer` 在运行期的实际覆盖顺序、`V1_MODEL`/`V2_SMALL_MODEL` 分支未执行验证；`invisible_text.py` 与 `docs/input_scanners/invisible_text.md` 的类别差异只在注释中说明，未逐条比对文档；`regex.py` 依赖的 `TextReplaceBuilder`（presidio-anonymizer）内部替换算法未展开；`ban_substrings.py` 的 `PROMPT_STOP_SUBSTRINGS` 未在归档代码内被引用这一结论基于全仓文本检索；`token_limit.py` 的 `limit<=0` 边界仅为静态推断；`secrets.py` L482 的 `find` 首次定位与多密钥替换的偏移行为未执行验证。以上均可在[上游原文/README.md](../上游原文/README.md)对应文件直接查阅。

复验方法：在 `上游原文/` 目录下按 `SHA256SUMS.txt` 逐项核对归档文件哈希（例如 `sha256sum -c SHA256SUMS.txt`，或使用 Python `hashlib.sha256` 逐行比对）；打开 `上游原文/LLM-Guard-v0.3.16/llm_guard/input_scanners/` 下的 `prompt_injection.py`、`invisible_text.py`、`secrets.py`、`regex.py`、`ban_substrings.py`、`token_limit.py`、`util.py`、`__init__.py`，按各节标注的行号范围逐行对照代码块；如怀疑行号漂移，可核对克隆目录 `git -C <克隆目录> rev-parse HEAD` 是否为 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`。未运行任何 Python 代码或测试。
