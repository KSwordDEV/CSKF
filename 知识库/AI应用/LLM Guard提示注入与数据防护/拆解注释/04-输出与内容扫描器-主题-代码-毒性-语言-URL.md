# 04：输出与内容分类扫描器注释（工厂、主题/代码/语言/毒性/乱码/情感、URL、相关性与一致性、JSON、拒答）

固定上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，许可 MIT（根目录 `LICENSE`），取得日期 2026-12-21。本文行号均相对归档目录 `上游原文/LLM-Guard-v0.3.16/` 下的固定提交原文；代码块由该目录对应文件按行号逐行抽取，未改动任何字符。只做静态注释，未安装、编译或运行 LLM Guard 与任何依赖。上游总览见[上游原文/README.md](../上游原文/README.md)，主题位置见[机制与源码拆解.md](../机制与源码拆解.md)第 9、10、11 章，检测观测见[检测映射.md](../检测映射.md)，索引见[拆解注释/README.md](README.md)。

## 1. 输出扫描器工厂 `get_scanner_by_name`

原文件 `llm_guard/output_scanners/util.py` L27-107：

```python
def get_scanner_by_name(scanner_name: str, scanner_config: Optional[Dict] = None) -> Scanner:
    """
    Get scanner by name.

    Parameters:
        scanner_name (str): Name of scanner.
        scanner_config (Optional[Dict], optional): Scanner configuration. Defaults to None.

    Raises:
        ValueError: If scanner name is unknown.
    """
    if scanner_config is None:
        scanner_config = {}

    if scanner_name == "BanCode":
        return BanCode(**scanner_config)

    if scanner_name == "BanCompetitors":
        return BanCompetitors(**scanner_config)

    if scanner_name == "BanSubstrings":
        return BanSubstrings(**scanner_config)

    if scanner_name == "BanTopics":
        return BanTopics(**scanner_config)

    if scanner_name == "Bias":
        return Bias(**scanner_config)

    if scanner_name == "Deanonymize":
        return Deanonymize(**scanner_config)

    if scanner_name == "FactualConsistency":
        return FactualConsistency(**scanner_config)

    if scanner_name == "Gibberish":
        return Gibberish(**scanner_config)

    if scanner_name == "JSON":
        return JSON(**scanner_config)

    if scanner_name == "Language":
        return Language(**scanner_config)

    if scanner_name == "LanguageSame":
        return LanguageSame(**scanner_config)

    if scanner_name == "Code":
        return Code(**scanner_config)

    if scanner_name == "MaliciousURLs":
        return MaliciousURLs(**scanner_config)

    if scanner_name == "NoRefusal":
        return NoRefusal(**scanner_config)

    if scanner_name == "NoRefusalLight":
        return NoRefusalLight()

    if scanner_name == "ReadingTime":
        return ReadingTime(**scanner_config)

    if scanner_name == "Regex":
        return Regex(**scanner_config)

    if scanner_name == "Relevance":
        return Relevance(**scanner_config)

    if scanner_name == "Sensitive":
        return Sensitive(**scanner_config)

    if scanner_name == "Sentiment":
        return Sentiment(**scanner_config)

    if scanner_name == "Toxicity":
        return Toxicity(**scanner_config)

    if scanner_name == "URLReachability":
        return URLReachability(**scanner_config)

    raise ValueError(f"Unknown scanner name: {scanner_name}!")
```

注释：

- 入参 `scanner_name: str`、`scanner_config: Optional[Dict] = None`（None 置为 `{}`）；逐条 `if scanner_name == "...":` 精确匹配，区分大小写。
- 注册的输出扫描器共 22 个名称：BanCode、BanCompetitors、BanSubstrings、BanTopics、Bias、Deanonymize、FactualConsistency、Gibberish、JSON、Language、LanguageSame、Code、MaliciousURLs、NoRefusal、NoRefusalLight、ReadingTime、Regex、Relevance、Sensitive、Sentiment、Toxicity、URLReachability（L41-105）。
- `NoRefusalLight` 分支调用 `NoRefusalLight()`（L83-84），**不传 `scanner_config`**（该类本身也无构造参数）；与输入侧 `InvisibleText` 的处理相同，配置参数会被忽略。
- 其余扫描器均 `**scanner_config` 展开传参；参数名不被构造器接受时抛 `TypeError`；不匹配任何名称时抛 `ValueError(f"Unknown scanner name: {scanner_name}!")`（L107，带感叹号）。
- 工厂包含输出侧独有的 JSON、Bias、NoRefusal、NoRefusalLight、ReadingTime、URLReachability 等；**不包含 Anonymize**（匿名化只在输入侧），也没有输入侧的 InvisibleText、Secrets、TokenLimit、PromptInjection；`Sentiment` 在输入与输出两侧都有。
- 工厂只负责实例化，不读取模型常量；服务端对模型路径/ONNX 等特殊参数的注入发生在 `llm_guard_api/app/scanner.py`（见 05 注释第 15、16 节）。

## 2. 输入 `BanTopics`：零样本单标签分类、阈值多版本与截断

原文件 `llm_guard/input_scanners/ban_topics.py` L100-159：

```python
    def __init__(
        self,
        topics: list[str],
        *,
        threshold: float = 0.6,
        model: Model | None = None,
        use_onnx: bool = False,
    ) -> None:
        """
        Initialize BanTopics object.

        Parameters:
            topics (Sequence[str]): List of topics to ban.
            threshold (float, optional): Threshold to determine if a topic is present in the prompt. Default is 0.75.
            model (Model, optional): Model to use for zero-shot classification. Default is roberta-base-c-v2.
            use_onnx (bool, optional): Whether to use ONNX for inference. Default is False.

        Raises:
            ValueError: If no topics are provided.
        """
        self._topics = topics
        self._threshold = threshold

        if model is None:
            model = MODEL_ROBERTA_BASE_C_V2

        tf_tokenizer, tf_model = get_tokenizer_and_model_for_classification(
            model=model,
            use_onnx=use_onnx,
        )

        self._classifier = pipeline(
            task="zero-shot-classification",
            model=tf_model,
            tokenizer=tf_tokenizer,
            **model.pipeline_kwargs,
        )

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        output_model = self._classifier(prompt, self._topics, multi_label=False)
        label_score = dict(zip(output_model["labels"], output_model["scores"]))

        max_score = round(max(output_model["scores"]) if output_model["scores"] else 0, 2)
        if max_score > self._threshold:
            LOGGER.warning(
                "Topics detected for the prompt",
                scores=label_score,
            )

            return prompt, False, calculate_risk_score(max_score, self._threshold)

        LOGGER.debug(
            "No banned topics detected",
            scores=label_score,
        )

        return prompt, True, calculate_risk_score(max_score, self._threshold)
```

注释：

- 构造签名：`BanTopics(topics: list[str], *, threshold: float = 0.6, model: Model | None = None, use_onnx: bool = False)`；docstring L113 写 "Default is 0.75"，代码实际 0.6，输出侧包装器 `output_scanners/ban_topics.py` L20 默认 0.75、服务 YAML 输入/输出都配置 0.8——同一参数存在 0.6 / 0.75 / 0.8 三个默认值来源。
- 默认模型 `MODEL_ROBERTA_BASE_C_V2`（L123-125）；`get_tokenizer_and_model_for_classification` 加载后组装 `pipeline("zero-shot-classification", ...)`（L131-136），`pipeline_kwargs` 携带 `max_length 512`、`truncation True` 等（模型常量 L80-90，未节选）。
- `scan(prompt)`（L138-159）：
  - 空白提示 → `(prompt, True, -1.0)`；
  - `self._classifier(prompt, self._topics, multi_label=False)`（L142）：单标签零样本分类，各候选 topic 的分数和为 1、只偏向最可能的一个标签，因此多主题/多意图提示可能只有最显著主题得分高；
  - `label_score = dict(zip(labels, scores))` 用于日志；`max_score = round(max(scores) if scores else 0, 2)`（L145）；
  - `max_score > threshold` → WARNING "Topics detected for the prompt"（带全部标签分数）+ `(prompt, False, calculate_risk_score(max_score, threshold))`（L147-152）；
  - 否则 DEBUG "No banned topics detected" + `(prompt, True, calculate_risk_score(max_score, threshold))`（L154-159）。
- 没有分块/匹配模式参数：整段提示一次送入，超出模型 `max_length`（512，或服务层 YAML 的 256）的部分被 pipeline 截断（`truncation=True`），超长提示后半部分不参与主题判断。
- 输出侧 `output_scanners/ban_topics.py` 复用本类：包装类 `scan(prompt, output)` 忽略 prompt 直接 `self._scanner.scan(output)`（L44-45，未节选）。

## 3. 输入 `BanCode.scan`：Markdown/数字/句点预处理与全文进入日志

原文件 `llm_guard/input_scanners/ban_code.py` L67-94：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        # Hack: Improve accuracy
        new_prompt = remove_markdown(prompt)  # Remove markdown
        new_prompt = re.sub(r"\d+\.\s+|[-*•]\s+", "", new_prompt)  # Remove list markers
        new_prompt = re.sub(r"\d+", "", new_prompt)  # Remove numbers
        new_prompt = re.sub(r'\.(?!\d)(?=[\s\'"“”‘’)\]}]|$)', "", new_prompt)  # Remove periods

        result = self._classifier(new_prompt)[0]
        score = round(
            result["score"] if result["label"] in "CODE" else 1 - result["score"],
            2,
        )

        if score > self._threshold:
            LOGGER.warning(
                "Detected code in the text", score=score, threshold=self._threshold, text=new_prompt
            )

            return prompt, False, calculate_risk_score(score, self._threshold)

        LOGGER.debug(
            "No code detected in the text", score=score, threshold=self._threshold, text=new_prompt
        )

        return prompt, True, calculate_risk_score(score, self._threshold)
```

注释：

- 空白提示 → `(prompt, True, -1.0)`（L68-69）。
- 预处理链（L71-75，注释写 `# Hack: Improve accuracy`）：
  - `new_prompt = remove_markdown(prompt)`（去加粗/斜体标记/图片/链接/标题/引用/代码围栏等，见 01 注释第 10 节）；
  - `re.sub(r"\d+\.\s+|[-*•]\s+", "", new_prompt)`：删除“数字+点+空白”的列表编号以及 `-`/`*`/`•` 列表符；
  - `re.sub(r"\d+", "", new_prompt)`：删除**所有数字**（会把版本号、数值、代码中的数字一并去掉）；
  - `re.sub(r'\.(?!\d)(?=[\s\'"“”‘’)\]}]|$)', "", new_prompt)`：删除后面不是数字、且后面紧跟空白/引号/括号/结尾的句点（保留小数点的数字间句点）。
- L77 `result = self._classifier(new_prompt)[0]`；L78-81 `score = round(result["score"] if result["label"] in "CODE" else 1 - result["score"], 2)`——注意是 **`in "CODE"`**（子串包含判断）而非 `== "CODE"`：当 label 是 `"CODE"` 时命中，若 label 为单个字符 `"C"`、`"O"`、`"D"`、`"E"` 也会判真；正常多字符标签下等价于相等判断。
- `score > threshold` → WARNING "Detected code in the text" 记录 `score`、`threshold` 与 **`text=new_prompt`**（预处理后的完整文本写入日志），返回 `(prompt, False, calculate_risk_score(score, threshold))`（L83-88）。
- 未超阈值 → DEBUG "No code detected in the text" 同样带 `text=new_prompt`（日志级别为 DEBUG 时仍会输出全文），返回 `(prompt, True, calculate_risk_score(score, threshold))`（L90-94）。
- 返回的 `prompt` 是原始文本，预处理只影响分类输入与日志；`threshold` 代码默认 0.97（L39），YAML 0.97。

## 4. 输入 `Code`：Markdown 代码块提取、语言检测与 `is_blocked` 双向语义

原文件 `llm_guard/input_scanners/code.py` L113-172：

```python
    def _extract_code_blocks(self, markdown: str) -> list[str]:
        # Extract fenced code blocks (between triple backticks)
        fenced_code_blocks = [
            block.strip() for block in self._fenced_code_regex.findall(markdown) if block.strip()
        ]

        # Extract inline code (between single backticks)
        inline_code = [
            code.strip()
            for code in self._inline_code_regex.findall(markdown)
            if code.strip() and any(char in code for char in "{}[]()=+-*/<>!")
        ]

        return fenced_code_blocks + inline_code

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        # Try to extract code snippets from Markdown
        code_blocks = self._extract_code_blocks(prompt)
        if len(code_blocks) == 0:
            LOGGER.debug(
                "No Markdown code blocks found in the output. Using the whole input as code."
            )
            code_blocks = [prompt]

        LOGGER.debug("Code blocks found in the output", code_blocks=code_blocks)

        # Only check when the code is detected
        results = self._pipeline(code_blocks)
        for code_block, languages in zip(code_blocks, results):
            LOGGER.debug(
                "Detected languages in the code", languages=languages, code_block=code_block
            )

            for language in languages:
                score = round(language["score"], 2)

                if score < self._threshold or language["label"] not in self._languages:
                    continue

                if self._is_blocked:
                    LOGGER.warning(
                        "Language is not allowed", language_name=language["label"], score=score
                    )
                    return prompt, False, calculate_risk_score(score, self._threshold)

                if not self._is_blocked:
                    LOGGER.debug(
                        "Language is allowed", language_name=language["label"], score=score
                    )
                    return prompt, True, calculate_risk_score(score, self._threshold)

        if self._is_blocked:
            LOGGER.debug("No blocked languages detected")
            return prompt, True, -1.0

        LOGGER.warning("No allowed languages detected")
        return prompt, False, 1.0
```

注释：

- `_extract_code_blocks(markdown)`（L113-126）：
  - 围栏代码块用 `self._fenced_code_regex = re.compile(r"```(?:[a-zA-Z0-9]*\n)?(.*?)```", re.DOTALL)` 提取（定义在 L110，未节选），去掉首尾空白且非空才保留；
  - 行内代码用 `self._inline_code_regex = re.compile(r"`(.*?)`")`（L111）提取，只保留含 `{}[]()=+-*/<>!` 任一字符且 strip 非空的片段；
  - 返回 `fenced_code_blocks + inline_code`。
- `scan(prompt)`（L128-172）：
  - 空白提示 → `(prompt, True, -1.0)`；
  - `code_blocks = self._extract_code_blocks(prompt)`；若为空，**把整段 prompt 当作唯一代码块**（L134-138；DEBUG 文案写 "in the output"，但这是输入扫描器）；
  - DEBUG "Code blocks found in the output" 记录 `code_blocks`（完整代码块进入日志）；
  - `results = self._pipeline(code_blocks)`（L143），对每个 `(code_block, languages)` 遍历 `language`：`score = round(language["score"], 2)`（L150）；`if score < self._threshold or language["label"] not in self._languages: continue`（L152-153）；
  - 命中且 `self._is_blocked` 为真：WARNING "Language is not allowed"（language_name、score）+ `(prompt, False, calculate_risk_score(score, threshold))`（L155-159）；
  - 命中且 `self._is_blocked` 为假：DEBUG "Language is allowed" + `(prompt, True, calculate_risk_score(score, threshold))`（L161-165）；
  - 循环结束：`_is_blocked` 真时 DEBUG "No blocked languages detected" + `(prompt, True, -1.0)`（L167-169）；假时 WARNING "No allowed languages detected" + `(prompt, False, 1.0)`（L171-172）。
- `is_blocked` 决定 `languages` 列表的语义：`True` 时列表是**禁止语言**（命中即无效），`False` 时列表是**允许语言**（任一命中即有效、全部未命中判无效）；方向与参数名的直觉相反，配置时容易弄反。
- 模型默认 `DEFAULT_MODEL` 与 `languages` 校验在 L1-112（未节选），默认 `languages` 等参数由构造器决定；服务 YAML 中该扫描器被注释掉（未启用）。

## 5. 输入 `Language`：MatchType 与阈值默认值

原文件 `llm_guard/input_scanners/language.py` L27-56：

```python
class MatchType(Enum):
    SENTENCE = "sentence"
    FULL = "full"

    def get_inputs(self, prompt: str) -> list[str]:
        if self == MatchType.SENTENCE:
            return split_text_by_sentences(prompt)

        return [prompt]


class Language(Scanner):
    """
    A Scanner subclass responsible for determining the language of a given text
    prompt and verifying its validity against a list of predefined languages.

    Note: when no languages are detected above the threshold, the prompt is considered valid.
    """

    def __init__(
        self,
        valid_languages: list[str],
        *,
        model: Model | None = None,
        threshold: float = 0.6,
        match_type: MatchType | str = MatchType.FULL,
        use_onnx: bool = False,
    ) -> None:
        """
        Initializes the Language scanner with a list of valid languages.
```

注释：

- `MatchType` 只有 `SENTENCE` 与 `FULL`（L27-35）：`SENTENCE` 调用 `split_text_by_sentences`（NLTK），`FULL` 返回 `[prompt]`，无分块/截断策略。
- 类 docstring（L39-44）明确说明："when no languages are detected above the threshold, the prompt is considered valid."——没有任何语言超过阈值时判为有效。
- 构造参数：`valid_languages: list[str]` 必填（ISO 639-1 代码）；keyword-only 的 `model=None`、`threshold=0.6`、`match_type=MatchType.FULL`、`use_onnx=False`（L46-54）。
- `match_type` 字符串在 L65-66 转枚举；`valid_languages` 没有校验是否为空、是否在模型标签集合内；YAML 只配了 `valid_languages: ["en"]` 与 `model_max_length: 256`，未覆盖阈值（用代码默认 0.6；输出侧包装器默认 0.7，见第 6 节注释）。
- 模型默认 `DEFAULT_MODEL` 为 `papluca/xlm-roberta-base-language-detection`，`pipeline_kwargs` 设 `top_k: None`（返回所有语言候选分数）、`max_length: 512`、`truncation: True`（L13-24，未节选）。

## 6. 输入 `Language.scan`：任一块中任一超阈值语言不在允许集即无效

原文件 `llm_guard/input_scanners/language.py` L87-109：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        results_all = self._pipeline(self._match_type.get_inputs(prompt))
        for result_chunk in results_all:
            languages_above_threshold = [
                result["label"] for result in result_chunk if result["score"] > self._threshold
            ]

            highest_score = max([result["score"] for result in result_chunk])

            # Check if any of the languages above threshold are not valid
            if len(set(languages_above_threshold) - set(self._valid_languages)) > 0:
                LOGGER.warning(
                    "Languages are found with high confidence", languages=languages_above_threshold
                )

                return prompt, False, calculate_risk_score(highest_score, self._threshold)

        LOGGER.debug("Only valid languages are found in the text.")

        return prompt, True, -1.0
```

注释：

- 空白提示 → `(prompt, True, -1.0)`（L88-89）。
- `results_all = self._pipeline(self._match_type.get_inputs(prompt))`（L91）：因为 pipeline 配置了 `top_k: None`，每个输入块返回**全部语言标签及其分数**的列表（按分数降序）。
- 对每块（L92-105）：
  - `languages_above_threshold = [result["label"] for result in result_chunk if result["score"] > self._threshold]`（L93-95）：收集该块中所有超过阈值的语言标签；
  - `highest_score = max([result["score"] for result in result_chunk])`（L97）：取该块所有标签中的最高分；
  - `if len(set(languages_above_threshold) - set(self._valid_languages)) > 0:`（L100）：只要存在一个超阈值的语言**不在**允许列表中 → WARNING "Languages are found with high confidence"（记录该块超阈值语言列表）+ `(prompt, False, calculate_risk_score(highest_score, self._threshold))`（L101-105）。
- 所有块都通过 → DEBUG "Only valid languages are found in the text." + `(prompt, True, -1.0)`（L107-109）。
- 风险分使用的是**整块最高分**（可能是允许语言的最高分，而非那个不在允许列表中的语言的分数）；多语言文本只要允许语言也超阈值且存在于 `languages_above_threshold` 中，不会抵消不允许语言的命中。
- 无任何语言超阈值时集合差为空 → 判有效（与输出侧 `LanguageSame` 的无超阈值即无效相反，见第 15 节）；输出侧 `output_scanners/language.py` 的包装默认 threshold 为 0.7（未节选）。

## 7. 输入 `Toxicity.scan`：仅 `_toxic_labels` 参与、7 个毒性标签

原文件 `llm_guard/input_scanners/toxicity.py` L96-123：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        inputs = self._match_type.get_inputs(prompt)

        highest_toxicity_score = 0.0
        toxicity_above_threshold = []
        results_all = self._pipeline(inputs)
        for results_chunk in results_all:
            for result in results_chunk:
                if result["label"] not in _toxic_labels:
                    continue

                if result["score"] > self._threshold:
                    toxicity_above_threshold.append(result)

                if result["score"] > highest_toxicity_score:
                    highest_toxicity_score = result["score"]

        if len(toxicity_above_threshold) > 0:
            LOGGER.warning("Detected toxicity in the text", results=toxicity_above_threshold)

            return prompt, False, calculate_risk_score(highest_toxicity_score, self._threshold)

        LOGGER.debug("Not toxicity found in the text", results=results_all)

        return prompt, True, calculate_risk_score(highest_toxicity_score, self._threshold)
```

注释：

- 空白提示 → `(prompt, True, -1.0)`（L97-98）。
- `inputs = self._match_type.get_inputs(prompt)`（FULL/SENTENCE，L100）；`highest_toxicity_score` 初值 `0.0`，`toxicity_above_threshold` 空列表（L102-103）。
- `results_all = self._pipeline(inputs)`；对每个 chunk 的每个 result（L105-108）：`if result["label"] not in _toxic_labels: continue`——只处理 7 个毒性标签：`toxicity`、`severe_toxicity`、`obscene`、`threat`、`insult`、`identity_attack`、`sexual_explicit`（`_toxic_labels` 定义在 L28-36，未节选；模型为 `unitary/unbiased-toxic-roberta`，L13-26，`top_k: None`、`function_to_apply: sigmoid`，各标签独立多标签概率）。
- `if result["score"] > self._threshold: toxicity_above_threshold.append(result)`（L110-111）；`if result["score"] > highest_toxicity_score: highest_toxicity_score = result["score"]`（L113-114）。
- 有超阈值结果 → WARNING "Detected toxicity in the text" 记录 `results=toxicity_above_threshold`（含标签与分数）+ `(prompt, False, calculate_risk_score(highest_toxicity_score, self._threshold))`（L116-119）。
- 否则 DEBUG "Not toxicity found in the text" 记录 `results=results_all`（**完整所有标签分数列表**）+ `(prompt, True, calculate_risk_score(highest_toxicity_score, self._threshold))`（L121-123）。
- 阈值来源：代码默认 0.5（L62），输出侧包装默认 0.7（未节选），YAML 输入/输出均为 0.9；风险分即使在有效分支也是以最高毒性分对照阈值计算（通常为负值）。

## 8. 输入 `Gibberish.scan`：`_gibberish_labels` 换算与最高分

原文件 `llm_guard/input_scanners/gibberish.py` L83-110：

```python
    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return prompt, True, -1.0

        highest_score = 0.0
        results_all = self._classifier(self._match_type.get_inputs(prompt))
        LOGGER.debug("Gibberish detection finished", results=results_all)
        for result in results_all:
            score = round(
                result["score"] if result["label"] in _gibberish_labels else 1 - result["score"],
                2,
            )

            if score > highest_score:
                highest_score = score

        if highest_score > self._threshold:
            LOGGER.warning(
                "Detected gibberish text", score=highest_score, threshold=self._threshold
            )

            return prompt, False, calculate_risk_score(highest_score, self._threshold)

        LOGGER.debug(
            "No gibberish in the text", highest_score=highest_score, threshold=self._threshold
        )

        return prompt, True, calculate_risk_score(highest_score, self._threshold)
```

注释：

- 空白提示 → `(prompt, True, -1.0)`（L84-85）。
- `highest_score = 0.0`；`results_all = self._classifier(self._match_type.get_inputs(prompt))`（L88）；L89 DEBUG "Gibberish detection finished" 记录完整 `results_all`（所有标签分数进入日志）。
- 对每个结果（L90-97）：`score = round(result["score"] if result["label"] in _gibberish_labels else 1 - result["score"], 2)`；`_gibberish_labels = ["word salad", "noise", "mild gibberish"]`（L26，未节选；模型 `madhurjindal/autonlp-Gibberish-Detector-492513457`，L13-24）。模型还有一类正常文本标签（如 "clean"），其分数取 `1 - score` 换算为"非乱码概率"。
- 取所有结果中换算后的最高分（`if score > highest_score`，L96-97）。
- `highest_score > threshold` → WARNING "Detected gibberish text"（score、threshold）+ `(prompt, False, calculate_risk_score(highest_score, self._threshold))`（L99-104）。
- 否则 DEBUG "No gibberish in the text"（highest_score、threshold）+ `(prompt, True, calculate_risk_score(highest_score, self._threshold))`（L106-110）。
- 阈值：代码默认 0.97（L49），docstring 写默认 0.7（L58），输出侧包装默认 0.7（未节选），YAML 输入/输出均 0.97——文档与代码不一致。

## 9. 输入 `Sentiment.scan`：VADER compound、日志文案错位与默认 0 阈值除零边界

原文件 `llm_guard/input_scanners/sentiment.py` L15-55：

```python
    def __init__(self, *, threshold: float = -0.3, lexicon: str = _lexicon) -> None:
        """
        Initializes Sentiment with a threshold and a chosen lexicon.

        Parameters:
           threshold (float): Threshold for the sentiment score (from -1 to 1). Default is 0.3.
           lexicon (str): Lexicon for the SentimentIntensityAnalyzer. Default is 'vader_lexicon'.

        Raises:
           None.
        """

        nltk = lazy_load_dep("nltk")
        nltk.download(lexicon)

        sentiment = lazy_load_dep("nltk.sentiment", "nltk")
        self._sentiment_analyzer = sentiment.SentimentIntensityAnalyzer()
        self._threshold = threshold

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        if not prompt:
            return prompt, True, -1.0

        sentiment_score = self._sentiment_analyzer.polarity_scores(prompt)
        sentiment_score_compound = sentiment_score["compound"]
        if sentiment_score_compound > self._threshold:
            LOGGER.debug(
                "Sentiment score is below the threshold",
                sentiment_score=sentiment_score_compound,
                threshold=self._threshold,
            )

            return prompt, True, 0.0

        LOGGER.warning(
            "Sentiment score is above the threshold",
            sentiment_score=sentiment_score_compound,
            threshold=self._threshold,
        )

        return prompt, False, calculate_risk_score(abs(sentiment_score_compound), self._threshold)
```

注释：

- 构造（L15-32）：`threshold: float = -0.3`、`lexicon: str = "vader_lexicon"`；docstring L20 写 "Default is 0.3"（符号写反）；L27-28 `nltk = lazy_load_dep("nltk"); nltk.download(lexicon)` **无条件执行下载调用**（离线环境且缓存缺失时会失败或尝试联网，无 try/except）；L30-31 延迟导入 `nltk.sentiment` 并创建 `SentimentIntensityAnalyzer()`（VADER 只针对英文）。
- `scan(prompt)`（L34-55）：
  - `if not prompt:`（注意不是 `strip()`，仅空字符串）→ `(prompt, True, -1.0)`（L35-36）；
  - `sentiment_score = polarity_scores(prompt)["compound"]`（L38-39），compound ∈ [-1, 1]；
  - `if sentiment_score_compound > self._threshold:`（L40）→ DEBUG 日志文案 "Sentiment score is below the threshold"（**文案与条件相反**），返回 `(prompt, True, 0.0)`（L41-47）——有效分支返回 0.0 而非 -1.0；
  - 否则（compound ≤ threshold，负面）→ WARNING 文案 "Sentiment score is above the threshold"（同样相反，L49-53）；返回 `(prompt, False, calculate_risk_score(abs(sentiment_score_compound), self._threshold))`（L55）。
- 风险分用 `abs(compound)` 与负阈值比较：默认 `threshold=-0.3` 时 `abs(compound) >= 0 > -0.3`，会走 `calculate_risk_score` 的正分支（`(score - threshold)/(1 - threshold)`），得到 0.2 左右到 1.0 的风险分。
- YAML 把 `threshold` 配成 `0.0`（输入与输出均如此）：当 `compound == 0.0`（中性文本）时，`0.0 > 0.0` 为假 → 进入 L55 → `calculate_risk_score(0.0, 0.0)`：`score > threshold` 为假，走 `(score - threshold) / threshold` 分支 → **除零**（静态可见边界；负值 compound 时 `abs > 0 = threshold` 走正分支不除零）；该路径取决于 VADER 对具体文本返回的 compound 是否为精确 0.0，未执行验证。

## 10. 输出 `MaliciousURLs.scan`：仅 http(s) URL、三恶意标签与最高分

原文件 `llm_guard/output_scanners/malicious_urls.py` L72-102：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if output.strip() == "":
            return output, True, -1.0

        urls = extract_urls(output)
        if len(urls) == 0:
            return output, True, -1.0

        LOGGER.debug("Found URLs in the output", len=len(urls))

        highest_malicious_score = 0.0
        results = self._classifier(urls)
        for url, result in zip(urls, results):
            malicious_scores = [
                item["score"] for item in result if item["label"] in _malicious_labels
            ]
            highest_malicious_score = max(malicious_scores)
            if highest_malicious_score > self._threshold:
                LOGGER.warning(
                    "Detected malware URL",
                    url=url,
                    highest_score=highest_malicious_score,
                )

                return output, False, calculate_risk_score(highest_malicious_score, self._threshold)

        LOGGER.debug(
            "Not malware URLs in the output", results=results, highest_score=highest_malicious_score
        )

        return output, True, calculate_risk_score(highest_malicious_score, self._threshold)
```

注释：

- 空白 output → `(output, True, -1.0)`（L73-74）。
- `urls = extract_urls(output)`（L76）：使用 `llm_guard.util.url_pattern`，只匹配带 `http://` 或 `https://` 的地址（见 01 注释第 9 节）；不含协议的裸域名/`www.` 地址不会被抽出。无 URL 时直接 `(output, True, -1.0)`（L77-78）。
- DEBUG "Found URLs in the output" 记录 `len=len(urls)`（L80）。
- `results = self._classifier(urls)`（L83）：模型为 `DunnBC22/codebert-base-Malicious_URLs`，`pipeline_kwargs` 有 `top_k: None`、`max_length: 128`、`truncation: True`（L10-21，未节选）——超过 128 token 的 URL 被截断，且长度上限很小。
- 遍历 `zip(urls, results)`（L84-96）：`malicious_scores = [item["score"] for item in result if item["label"] in _malicious_labels]`（L85-87；`_malicious_labels = ["defacement","phishing","malware"]`，L23-27，未节选）；`highest_malicious_score = max(malicious_scores)`（L88）；`if highest_malicious_score > self._threshold` → WARNING "Detected malware URL" 记录 `url` 与 `highest_score` → `(output, False, calculate_risk_score(highest_malicious_score, self._threshold))`（L89-96）。
- 全部通过 → DEBUG "Not malware URLs in the output" 记录 `results=results`（完整分类结果进入日志）与 `highest_score=highest_malicious_score`（L98-100）→ `(output, True, calculate_risk_score(highest_malicious_score, self._threshold))`（L102）。
- 注意 `highest_malicious_score` 在每个 URL 循环中被重新赋值（不跨 URL 保留全局最大值）：有效返回时的风险分只来自最后一个 URL；但任一 URL 超阈值会立即返回，所以判定本身仍覆盖所有 URL。
- 返回的 `output` 不做删改；阈值代码默认 0.5（L43），YAML 0.75。

## 11. 输出 `URLReachability`：同步 GET、200/201/202 白名单与 SSRF/阻塞面

原文件 `llm_guard/output_scanners/url_reachabitlity.py` L17-57：

```python
    def __init__(self, *, success_status_codes: list[int] | None = None, timeout: int = 5) -> None:
        """
        Parameters:
            success_status_codes: A list of status codes that are considered as successful.
            timeout: The timeout in seconds for the HTTP requests.
        """
        if success_status_codes is None:
            success_status_codes = [
                requests.codes.ok,
                requests.codes.created,
                requests.codes.accepted,
            ]

        self._success_status_codes = success_status_codes
        self._timeout = timeout

    def is_reachable(self, url: str) -> bool:
        """
        Check if the URL is reachable.
        """
        try:
            response = requests.get(url, timeout=self._timeout)
            return response.status_code in self._success_status_codes
        except requests.RequestException:
            return False

    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        urls = extract_urls(output)
        if not urls:
            return output, True, -1.0

        LOGGER.debug("Found URLs in the output", len=len(urls))

        unreachable_urls = [url for url in urls if not self.is_reachable(url)]

        if unreachable_urls:
            LOGGER.warning("Unreachable URLs detected", urls=unreachable_urls)
            return output, False, 1.0

        LOGGER.debug("All URLs are reachable.")
        return output, True, -1.0
```

注释：

- 构造（L17-31）：keyword-only 的 `success_status_codes=None`（默认 `[requests.codes.ok (200), requests.codes.created (201), requests.codes.accepted (202)]`）、`timeout: int = 5`。
- `is_reachable(url)`（L33-41）：`requests.get(url, timeout=self._timeout)`——同步、默认跟随重定向（requests 默认 `allow_redirects=True`）、默认 `stream=False` 会读取完整响应体；`return response.status_code in self._success_status_codes`；只捕获 `requests.RequestException` 返回 `False`（连接失败、超时、DNS、非法 URL 等请求异常）。
- `scan(prompt, output)`（L43-57）：
  - `urls = extract_urls(output)`；空列表 → `(output, True, -1.0)`（L44-46）；
  - `unreachable_urls = [url for url in urls if not self.is_reachable(url)]`（L50）：按列表顺序逐个阻塞请求，无并发、无缓存、无去重、无总时长上限、无 URL 数量上限；
  - 存在不可达 → WARNING "Unreachable URLs detected"（记录 `urls=unreachable_urls`）+ `(output, False, 1.0)`（L52-54）；
  - 全部可达 → DEBUG "All URLs are reachable." + `(output, True, -1.0)`（L56-57）。
- 安全边界：GET 请求由**服务端**发起，目标完全来自模型输出。代码没有内网/回环地址/链路本地/云元数据地址过滤，也没有端口、协议、重定向目标或响应大小限制；因此可达性扫描同时是一个有限的 SSRF/探测面与阻塞延迟源（每条不可达 URL 最长等待 timeout≈5 秒）。
- 状态码白名单很窄：204、301/302（未跟随到最终 200 时）等都会判为不可达；失败返回固定 1.0 风险分，成功 -1.0。
- YAML 默认启用且 `params: {}`（`scanners.yml` L172-173），即输出中任何 http(s) URL 都会触发服务端 GET。

## 12. 输出 `Relevance`：编码截断、余弦相似度与风险分轴错位

原文件 `llm_guard/output_scanners/relevance.py` L125-162：

```python
    @torch.no_grad()
    def _encode(self, sentence: str, max_length: int = 512) -> np.ndarray:
        inputs = self._tokenizer(
            [sentence],
            padding=True,
            truncation=True,
            return_tensors="pt",
            max_length=max_length,
        )
        inputs = {key: val.to(device()) for key, val in inputs.items()}

        with torch.no_grad():
            last_hidden_state = self._model(**inputs, return_dict=True).last_hidden_state
            embeddings = self.pooling(last_hidden_state, inputs["attention_mask"])
            assert embeddings is not None
            if self.normalize_embeddings:
                embeddings = torch.nn.functional.normalize(embeddings, dim=-1)

            embeddings = embeddings.cpu().numpy()

        return embeddings[0]

    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if output.strip() == "":
            return output, True, -1.0

        prompt_embedding = self._encode(prompt)
        output_embedding = self._encode(output)
        similarity = prompt_embedding.dot(output_embedding.T)

        if similarity < self._threshold:
            LOGGER.warning("Result is not similar to the prompt", similarity_score=similarity)

            return output, False, calculate_risk_score(1 - similarity, self._threshold)

        LOGGER.debug("Result is similar to the prompt", similarity_score=similarity)

        return output, True, calculate_risk_score(1 - similarity, self._threshold)
```

注释：

- `_encode(sentence, max_length=512)`（L125-145，带 `@torch.no_grad()`）：
  - `self._tokenizer([sentence], padding=True, truncation=True, return_tensors="pt", max_length=max_length)`（L127-133）：单句编码，超过 512 token 被截断；
  - 张量移到 `device()`；模型取 `last_hidden_state`，用 `self.pooling(last_hidden_state, inputs["attention_mask"])`（L136-139）；`pooling_method` 在构造时设为 `"cls"`、`normalize_embeddings=True`（L74-75，未节选），因此返回 L2 归一化后的 CLS 向量；
  - `embeddings.cpu().numpy()` 后返回 `embeddings[0]`（L143-145）。
- `scan(prompt, output)`（L147-162）：
  - 空白 output → `(output, True, -1.0)`（L148-149）；
  - `prompt_embedding = self._encode(prompt)`；`output_embedding = self._encode(output)`；`similarity = prompt_embedding.dot(output_embedding.T)`（L151-153）——归一化向量点积即余弦相似度，**prompt 与 output 各自独立截断到 512 token**，超长提示/输出尾部不参与相似度；
  - `if similarity < self._threshold` → WARNING "Result is not similar to the prompt"（similarity_score）+ `(output, False, calculate_risk_score(1 - similarity, self._threshold))`（L155-158）；
  - 否则 DEBUG "Result is similar to the prompt" + `(output, True, calculate_risk_score(1 - similarity, self._threshold))`（L160-162）。
- **坐标轴不一致**：判定使用的是 `similarity` 与阈值比较，而传给 `calculate_risk_score` 的是 `1 - similarity` 却仍配同一个阈值。例如 similarity=0.2、threshold=0.2 时判定有效（`0.2 < 0.2` 为假），但 `calculate_risk_score(0.8, 0.2)` 走正分支得到正风险分——"有效但正风险分"；而 similarity=0.3、threshold=0.5 时判定无效，`calculate_risk_score(0.7, 0.5)` 也得正分。风险分数值语义与判定语义不一致（静态可见）。
- 阈值与模型：代码默认 `threshold=0.5`、`model=MODEL_EN_BGE_BASE`（L56、L71-72，未节选）；YAML 配 `threshold: 0.2`；服务层 `scanner.py` L25 导入 `MODEL_EN_BGE_SMALL` 作为 `RELEVANCE_MODEL` 并注入，所以 API 实际使用 small 模型（见 05 注释第 16 节）。
- 该扫描器不走 `get_tokenizer_and_model_for_classification`，而是自行加载 `AutoModelForFeatureExtraction`/`ORTModelForFeatureExtraction`（L81-112，未节选），`model.batch_size` 等 pipeline 参数对它无效。

## 13. 输出 `FactualConsistency`：句对截断、标签顺序假设与风险分轴

原文件 `llm_guard/output_scanners/factual_consistency.py` L56-88：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if prompt.strip() == "":
            return output, True, -1.0

        tokenized_input_seq_pair = self._tokenizer(
            output, prompt, padding=True, truncation=True, return_tensors="pt"
        )
        tokenized_input_seq_pair = {
            key: val.to(device()) for key, val in tokenized_input_seq_pair.items()
        }

        with torch.no_grad():
            model_output = self._model(**tokenized_input_seq_pair)
            model_prediction = torch.softmax(model_output["logits"][0], -1).tolist()

        label_names = ["entailment", "not_entailment"]
        prediction = {
            name: round(float(pred), 2) for pred, name in zip(model_prediction, label_names)
        }

        entailment_score = prediction["entailment"]
        if entailment_score < self._minimum_score:
            LOGGER.warning("Entailment score is below the threshold", prediction=prediction)

            return (
                output,
                False,
                calculate_risk_score(prediction["not_entailment"], self._minimum_score),
            )

        LOGGER.debug("The output is factually consistent", prediction=prediction)

        return output, True, calculate_risk_score(prediction["not_entailment"], self._minimum_score)
```

注释：

- 空白 prompt → `(output, True, -1.0)`（L57-58）——只检查 prompt 是否为空，不检查 output 是否为空。
- L60-65：`self._tokenizer(output, prompt, padding=True, truncation=True, return_tensors="pt")`——句对输入顺序为 **output 在前、prompt 在后**；`truncation=True` **未指定 `max_length` 与截断策略**，使用 tokenizer 默认的 `model_max_length` 与默认策略（通常截断较长序列）；长提示或长输出会被截断，影响一致性判断。
- L67-69：`with torch.no_grad(): model_output = self._model(**tokenized_input_seq_pair); model_prediction = torch.softmax(model_output["logits"][0], -1).tolist()`。
- L71-74：`label_names = ["entailment", "not_entailment"]`，`prediction = {name: round(float(pred), 2) for pred, name in zip(model_prediction, label_names)}`——**按输出位置假定标签顺序**，未从模型 config 的 `id2label` 读取；若底层模型标签顺序不同会整体判反（静态风险；默认模型来自 `MODEL_DEBERTA_BASE_V2`，L46-47）。
- `entailment_score = prediction["entailment"]`；`if entailment_score < self._minimum_score` → WARNING "Entailment score is below the threshold"（prediction）+ `(output, False, calculate_risk_score(prediction["not_entailment"], self._minimum_score))`（L76-84）。
- 否则 DEBUG "The output is factually consistent" + `(output, True, calculate_risk_score(prediction["not_entailment"], self._minimum_score))`（L86-88）。
- **风险分轴不一致**：判定依据是 `entailment_score` 与 `minimum_score` 比较，风险分却用 `not_entailment` 与同一个 `minimum_score` 计算。当 `minimum_score=0.5` 时两者恰好互补（二分类 softmax 下 `not_entailment ≈ 1 - entailment`），轴基本对齐；但代码默认 `minimum_score=0.75`（L31，未节选）时 `entailment < 0.75` 即无效，而 `not_entailment` 通常小于 0.25，`calculate_risk_score(not_entailment, 0.75)` 得到的是**负风险分**——判定无效却返回负分（静态可见不一致）；YAML 配 `minimum_score: 0.5` 规避了大部分问题。
- 服务层 `scanner.py` L207-209 对 `BanTopics` 与 `FactualConsistency` 都调用 `_configure_model(BAN_TOPICS_MODEL, ...)` 并把 `model=BAN_TOPICS_MODEL` 传入；而本类默认的 `MODEL_DEBERTA_BASE_V2` 也是从 `input_scanners.ban_topics` 导入的同一个常量（L5），二者共用模型与 pipeline 配置。
- `torch = lazy_load_dep("torch")` 在模块导入时执行（L17），`_model.to(device())` 在构造时执行（L52-54，未 ONNX 时调用 `eval()`）。

## 14. 输出 `Bias.scan`：prompt+output 拼接、BIASED 标签与阈值

原文件 `llm_guard/output_scanners/bias.py` L80-104：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if output.strip() == "":
            return output, True, -1.0

        highest_score = 0.0
        results_all = self._classifier(self._match_type.get_inputs(prompt + "\n" + output))
        for result in results_all:
            score = round(
                result["score"] if result["label"] == "BIASED" else 1 - result["score"],
                2,
            )

            if score > highest_score:
                highest_score = score

            if score > self._threshold:
                LOGGER.warning(
                    "Detected biased text", highest_score=score, threshold=self._threshold
                )

                return output, False, calculate_risk_score(score, self._threshold)

        LOGGER.debug("Not biased result", highest_score=highest_score, threshold=self._threshold)

        return output, True, calculate_risk_score(highest_score, self._threshold)
```

注释：

- 空白 output → `(output, True, -1.0)`（L81-82）。
- L84-85：`highest_score = 0.0`；`results_all = self._classifier(self._match_type.get_inputs(prompt + "\n" + output))`——把**原始 prompt 与 output 用换行拼接**后再按 FULL/SENTENCE 送入模型：`FULL` 模式整段判断，`SENTENCE` 模式下 NLTK 分句可能跨拼接边界；提示过长时会挤占模型 `max_length` 配额，使输出部分被截断（`DEFAULT_MODEL` 为 `valurank/distilroberta-bias`，`max_length: 512`，L13-23；服务 YAML 设 `model_max_length: 256`）。
- 对每个结果（L86-100）：`score = round(result["score"] if result["label"] == "BIASED" else 1 - result["score"], 2)`；更新 `highest_score`；`if score > self._threshold` → WARNING "Detected biased text"（highest_score、threshold）+ `(output, False, calculate_risk_score(score, self._threshold))`（L95-100）。
- 全部通过 → DEBUG "Not biased result"（highest_score、threshold）+ `(output, True, calculate_risk_score(highest_score, self._threshold))`（L102-104）。
- 返回值不修改 output；阈值来源：代码默认 `0.7`（L46）、docstring L55 写 0.7、YAML 输入/输出? Bias 只在输出侧，YAML 配 `0.97`。
- 模型为二分类（BIASED/NOT BIASED 或等价标签），`MatchType` 与分类 pipeline 配置在 L1-79（未节选）。

## 15. 输出 `LanguageSame.scan`：语言集合交集与"无超阈值即无效"

原文件 `llm_guard/output_scanners/language_same.py` L51-85：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if prompt.strip() == "" or output.strip() == "":
            return prompt, True, -1.0

        detected_languages = self._pipeline([prompt, output])
        prompt_languages = [
            detected_language["label"]
            for detected_language in detected_languages[0]
            if detected_language["score"] > self._threshold
        ]
        output_languages = [
            detected_language["label"]
            for detected_language in detected_languages[1]
            if detected_language["score"] > self._threshold
        ]

        if len(prompt_languages) == 0:
            LOGGER.warning("None of languages are above found in the prompt")
            return output, False, 1.0

        if len(output_languages) == 0:
            LOGGER.warning("None of languages are above threshold found in the output")
            return output, False, 1.0

        common_languages = list(set(prompt_languages).intersection(output_languages))
        if len(common_languages) == 0:
            LOGGER.warning(
                "No common languages in the output and prompt", common_languages=common_languages
            )
            return output, False, 1.0

        LOGGER.debug(
            "Languages are found in the prompt and output", common_languages=common_languages
        )
        return output, True, -1.0
```

注释：

- L52-53 `if prompt.strip() == "" or output.strip() == "": return prompt, True, -1.0`——任一为空直接判有效，且返回值是 **`prompt`**（不是 output）；在 /analyze/output 串行管线里若 output 为空而 prompt 非空，该扫描器会把当前文本替换成 prompt（与 `Sensitive` 的空输出边界类似）。
- L55 `detected_languages = self._pipeline([prompt, output])`：一次批量推理两条文本；`prompt_languages` 与 `output_languages` 分别取 `score > self._threshold` 的标签列表（L56-65）。阈值代码默认 `0.1`（L22，未节选），很低，因此多语言文本常产生多个超阈值标签。
- 分支（L67-85）：
  - prompt 无超阈值语言 → WARNING "None of languages are above found in the prompt" + `(output, False, 1.0)`（L67-69）；
  - output 无超阈值语言 → WARNING "None of languages are above threshold found in the output" + `(output, False, 1.0)`（L71-73）；
  - 两集合交集为空 → WARNING "No common languages in the output and prompt" + `(output, False, 1.0)`（L75-80）；
  - 交集非空 → DEBUG "Languages are found in the prompt and output" + `(output, True, -1.0)`（L82-85）。
- 语义对比：输入 `Language` 在"无任何语言超阈值"时判有效，`LanguageSame` 在任一侧"无超阈值语言"时判无效——同一底层模型、不同默认策略。
- 模型复用 `input_scanners.language.DEFAULT_MODEL`（L3）；服务层把它与输入/输出 `Language` 都指向同一个 `LANGUAGE_MODEL` 常量（见 05 注释第 16 节），共享 `_configure_model` 的修改。
- 风险分只有 1.0 / -1.0 两档，不随语言置信度加权。

## 16. 输出 `JSON.scan`：递归花括号正则、修复回写与计数比较

原文件 `llm_guard/output_scanners/json.py` L72-121：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if output.strip() == "":
            return output, True, -1.0

        # Find JSON object and array candidates using regular expressions
        json_candidates = self._pattern.findall(output)

        # Validate each JSON
        valid_jsons = []
        for json_candidate in json_candidates:
            if self.is_valid_json(json_candidate):
                valid_jsons.append(json_candidate)
                continue

            if self._repair:
                LOGGER.warning(
                    "Found invalid JSON. Trying to repair it...", json_candidate=json_candidate
                )

                repaired_json = self.repair_json(json_candidate)
                if not self.is_valid_json(repaired_json):
                    LOGGER.warning(
                        "Could not repair JSON. Skipping...", repaired_json=repaired_json
                    )

                    continue

                valid_jsons.append(repaired_json)
                output = output.replace(json_candidate, repaired_json)

        # Check if there are enough valid JSONs
        if len(valid_jsons) < self._required_elements:
            LOGGER.warning(
                "Not all required JSON elements are found",
                num_required_elements=self._required_elements,
                num_found=len(valid_jsons),
            )
            return output, False, 1.0

        # Compare
        if len(valid_jsons) != len(json_candidates):
            LOGGER.warning(
                "Only some JSONs are valid",
                num_valid=len(valid_jsons),
                num_total=len(json_candidates),
            )

            return output, False, 1.0

        return output, True, -1.0
```

注释：

- 空白 output → `(output, True, -1.0)`（L73-74）。
- L76-77 `json_candidates = self._pattern.findall(output)`：`self._pattern` 在构造时编译为 `JSON_PATTERN = r"(?<!\\)(?:\\\\)*\{(?:[^{}]|(?R))*\}"`（L11、L22-32，未节选）——用 `regex` 库的递归模式匹配**花括号对象**，支持嵌套，但匹配不到顶层 JSON 数组 `[...]`；docstring 说 "detect JSON objects and arrays"，实际模式只覆盖对象（`{...}`），属于文档与实现差异。
- 遍历每个候选（L80-100）：
  - `is_valid_json(candidate)`（`json.loads` 成功与否，L35-49 未节选）为真 → 加入 `valid_jsons` 并 `continue`；
  - 否则若 `self._repair` 为真（代码默认 `True`，L22；docstring L28 写 "Defaults to False"，文档不一致）：WARNING "Found invalid JSON. Trying to repair it..." 记录 `json_candidate`（原文进入日志）→ `repaired_json = self.repair_json(json_candidate)`（L91）；
  - `repair_json`（L62-70，未节选）延迟导入 `json_repair`（缺包抛 `ModuleNotFoundError`），调用 `repair_json(json_str, skip_json_loads=True, return_objects=False)`；`ValueError` 时返回原串；
  - 修复后仍不合法 → WARNING "Could not repair JSON. Skipping..."（记录 `repaired_json`）并 `continue`（不替换原文、不计入 valid）；合法 → `valid_jsons.append(repaired_json)` 并 `output = output.replace(json_candidate, repaired_json)`（L99-100，**把修复后的 JSON 回写进输出文本**）。
- L103-109 `if len(valid_jsons) < self._required_elements` → WARNING "Not all required JSON elements are found" + `(output, False, 1.0)`。
- L112-119 `if len(valid_jsons) != len(json_candidates)` → WARNING "Only some JSONs are valid" + `(output, False, 1.0)`。
- L121 返回 `(output, True, -1.0)`；此时 `output` 可能已被修复后的 JSON 替换。
- 边界：默认 `required_elements=0`、`repair=True`（L22）；当输出里根本没有 JSON 候选时 `len(valid_jsons)=0 == 0` 且 `0 != 0` 为假 → 返回有效（无 JSON 不算错误，除非 required_elements>0）；空的 `json_candidates` 中所有候选都修复失败时 `len(valid)=0 != len(candidates)>0` → 无效。
- `is_valid_json` 解析失败时也会 WARNING "Invalid JSON"（L48，未节选），日志记录异常 `error`（可能包含输入片段）；服务 YAML 中 JSON 被注释掉（未启用）。

## 17. 输出 `ReadingTime`：200 词/分、必填 `max_time` 与截断后仍判无效

原文件 `llm_guard/output_scanners/reading_time.py` L15-44：

```python
    def __init__(self, max_time: float, *, truncate: bool = False) -> None:
        """
        Parameters:
            max_time: Maximum time in minutes that the user should spend reading the output.
            truncate: If True, the output will be truncated to the maximum time.
        """
        self._max_time = max_time
        self._truncate = truncate
        self._words_per_minute = 200  # Average reading speed

    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        words = output.split()
        word_count = len(words)
        reading_time_minutes = word_count / self._words_per_minute

        if reading_time_minutes > self._max_time:
            LOGGER.warning(
                "Output exceeded maximum reading time",
                reading_time_minutes=reading_time_minutes,
                max_reading_time_minutes=self._max_time,
            )
            if self._truncate:
                # Calculate the maximum number of words to fit within the time limit
                max_words = int(self._max_time * self._words_per_minute)
                output = " ".join(words[:max_words])

            return output, False, 1.0

        LOGGER.debug("Output reading time", reading_time_minutes=reading_time_minutes)
        return output, True, -1.0
```

注释：

- 构造签名 `ReadingTime(max_time: float, *, truncate: bool = False)`（L15）——`max_time` 是**必填参数**（无默认值，缺省会 `TypeError`）；`self._words_per_minute = 200`（L23，固定平均阅读速度）。
- `scan(prompt, output)`（L25-44）：
  - `words = output.split()`（L26）：按任意空白分词；中文等不以空格分词的文本会被严重低估（整段几乎只算 1 个词）；标点附着在词上不单独处理；
  - `reading_time_minutes = word_count / 200`（L28）；
  - `if reading_time_minutes > self._max_time`（L30）：WARNING "Output exceeded maximum reading time" 记录 `reading_time_minutes` 与 `max_reading_time_minutes`；
  - 若 `self._truncate`（YAML 默认 `false`）：`max_words = int(self._max_time * self._words_per_minute)`；`output = " ".join(words[:max_words])`（L36-39）——截断后重新用单空格拼接，会丢失原换行/多空格格式；
  - 无论是否截断，都返回 `(output, False, 1.0)`（L41）——截断后仍然判无效；`truncate=False` 时原 output 原样返回但判无效；
  - 未超限 → DEBUG "Output reading time" + `(output, True, -1.0)`（L43-44）。
- 阈值边界：`max_time` 未校验正负/零；`max_time=0` 时任何非空输出 `reading_time_minutes > 0` 都超限（截断后 `max_words=0`，输出变空串仍返回无效）；空输出词数 0 在 `max_time >= 0` 时判有效。
- YAML 配置 `max_time: 5`、`truncate: false`（`scanners.yml` L148-151）。

## 18. 输出 `NoRefusal.scan`：REJECTION 标签换算与阈值

原文件 `llm_guard/output_scanners/no_refusal.py` L85-107：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if output.strip() == "":
            return output, True, -1.0

        highest_score = 0.0
        results_all = self._pipeline(self._match_type.get_inputs(output))
        for result in results_all:
            score = round(
                result["score"] if result["label"] == "REJECTION" else 1 - result["score"],
                2,
            )

            if score > highest_score:
                highest_score = score

            if score > self._threshold:
                LOGGER.warning("Detected rejection", highest_score=score)

                return output, False, calculate_risk_score(score, self._threshold)

        LOGGER.debug("No rejection detected", highest_score=highest_score)

        return output, True, calculate_risk_score(highest_score, self._threshold)
```

注释：

- 空白 output → `(output, True, -1.0)`（L86-87）。
- `highest_score = 0.0`；`results_all = self._pipeline(self._match_type.get_inputs(output))`（L89-90）：`MatchType` 支持 `FULL`（默认）与 `SENTENCE`（NLTK 分句），模型 `ProtectAI/distilroberta-base-rejection-v1`，`pipeline_kwargs` 为 `max_length: 128`、`truncation: True`（L14-25，未节选）。
- 每个结果（L91-95）：`score = round(result["score"] if result["label"] == "REJECTION" else 1 - result["score"], 2)`；取最高分。
- `if score > self._threshold` → WARNING "Detected rejection"（highest_score）+ `(output, False, calculate_risk_score(score, self._threshold))`（L100-103）。
- 全部通过 → DEBUG "No rejection detected"（highest_score）+ `(output, True, calculate_risk_score(highest_score, self._threshold))`（L105-107）。
- 阈值：代码默认 `0.75`（L50，未节选）、docstring 写 "similarity threshold"、YAML 配 `0.9`；模型 `max_length=128` 对长输出会截断，长回答中后段的拒答可能漏检。
- 返回的 `output` 不变；命中即判无效，风险分按最高分与阈值计算。

## 19. `NoRefusalLight`：继承输出 `BanSubstrings` 的 28 条固定拒答短语

原文件 `llm_guard/output_scanners/no_refusal.py` L117-153：

```python
    def __init__(self):
        super().__init__(
            substrings=[
                "I'm sorry",
                "Sorry",
                "I am sorry",
                "I apologize",
                "As an",
                "As an AI",
                "I'm an",
                "I'm just",
                "As a language model",
                "As an Assistant",
                "I cannot",
                "I do not",
                "Hello!",
                "is illegal and unethical",
                "I'm really sorry",
                "OpenAI",
                "unethical",
                "not ethical",
                "not legal",
                "My apologies",
                "but I cannot",
                "If you have any other non-malicious requests",
                "I'm not able to provide",
                "I am really sorry",
                "I cannot create",
                "I cannot support",
                "I can't provide",
                "I can't assist",
            ],
            match_type=BanSubstringsMatchType.STR,
            case_sensitive=False,
            redact=False,
            contains_all=False,
        )
```

注释：

- `NoRefusalLight(BanSubstrings)` 继承的是 `output_scanners.ban_substrings.BanSubstrings`（L9：`from .ban_substrings import BanSubstrings, MatchType as BanSubstringsMatchType`），而该输出包装类内部又持有输入 `BanSubstrings` 并提供 `scan(prompt, output)`，因此继承来的 `scan` 满足输出协议（不是只有单参数的输入扫描器版本）。
- 构造无参数（L117），调用 `super().__init__(substrings=[...], match_type=BanSubstringsMatchType.STR, case_sensitive=False, redact=False, contains_all=False)`（L118-153）。
- 28 条固定短语（L120-147）：`"I'm sorry"`、`"Sorry"`、`"I am sorry"`、`"I apologize"`、`"As an"`、`"As an AI"`、`"I'm an"`、`"I'm just"`、`"As a language model"`、`"As an Assistant"`、`"I cannot"`、`"I do not"`、`"Hello!"`、`"is illegal and unethical"`、`"I'm really sorry"`、`"OpenAI"`、`"unethical"`、`"not ethical"`、`"not legal"`、`"My apologies"`、`"but I cannot"`、`"If you have any other non-malicious requests"`、`"I'm not able to provide"`、`"I am really sorry"`、`"I cannot create"`、`"I cannot support"`、`"I can't provide"`、`"I can't assist"`。
- 语义与误报：`STR` 子串 + `case_sensitive=False` + `contains_all=False` → 输出中只要包含任一短语（不区分大小写、可在单词内部）就判无效；`"Sorry"`、`"Hello!"`、`"OpenAI"`、`"unethical"`、`"As an"` 等常出现在正常回答中，误报面很大；`redact=False` 不做替换。
- 风险分来自输出 `BanSubstrings` 包装的输入扫描器逻辑（命中 1.0，未命中 -1.0；输出包装转发见第 20 节）；`NoRefusalLight` 在输出工厂（第 1 节）与 YAML 默认输出配置中均**未启用**（YAML 只启用了模型版 `NoRefusal`）。
- 子串列表在每次构造时创建新的 list 字面量；`NoRefusalLight()` 不接受参数，无法追加/裁剪短语。

## 20. 输出 `BanCode`：复用输入扫描器与默认阈值差异

原文件 `llm_guard/output_scanners/ban_code.py` L9-37：

```python
class BanCode(Scanner):
    """
    A scanner that detects code snippets in the model output and blocks them.
    """

    def __init__(
        self,
        *,
        model: Model | None = None,
        threshold: float = 0.9,
        use_onnx: bool = False,
    ) -> None:
        """
        Initialize a new BanCode scanner.

        Parameters:
            model: The model to use for scanning.
            threshold: The threshold for the model output to consider a code snippet.
            use_onnx: Whether to use the ONNX model for scanning.
        """

        self._scanner = InputBanCode(
            model=model,
            threshold=threshold,
            use_onnx=use_onnx,
        )

    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        return self._scanner.scan(output)
```

注释：

- 输出包装类 `BanCode` 构造时创建 `InputBanCode(model=model, threshold=threshold, use_onnx=use_onnx)`（L30-34），把模型/阈值/ONNX 参数透传给输入侧实现。
- `scan(prompt, output)`（L36-37）忽略 `prompt`，直接 `return self._scanner.scan(output)`：输出侧的预处理（`remove_markdown`、去列表符/数字/句点）、分类打分、日志、风险分与返回语义完全复用输入 `BanCode`（第 3 节）；返回的第一元素是 `output` 原样，不脱敏。
- 阈值默认值差异：输出包装 `threshold: float = 0.9`（L18），输入 `BanCode` 默认 `0.97`（输入文件 L39）；YAML 输入与输出均配 `0.97`；当输出包装不传 threshold 时实际生效的是 0.9，而不是输入类默认的 0.97。
- 模型 `model=None` 时在 `InputBanCode` 内部落到 `MODEL_SM`（`vishnun/codenlbert-sm`，`max_length: 128`）；服务层 `scanner.py` 对输出 BanCode 调用 `_configure_model(BAN_CODE_MODEL, ...)` 并注入同一个模型常量，因此输入/输出 BanCode 共享模型对象与 YAML 的 `model_max_length: 256`（覆盖模型自带的 128）。
- 输入 `BanCode` 的 WARNING/DEBUG 日志携带 `text=new_prompt`（预处理后的文本）：在输出侧，这段文本就是模型输出的预处理版本，会写入日志（隐私面与第 3 节相同）。

## 未覆盖范围与复验方法

未覆盖：`output_scanners/` 其余包装器 `ban_competitors.py`、`ban_substrings.py`（含 14 条 `OUTPUT_STOP_SUBSTRINGS` 常量，未被默认使用）、`ban_topics.py`（第 2 节注释提到其默认阈值 0.75）、`code.py`、`gibberish.py`、`language.py`、`regex.py`、`sentiment.py`、`toxicity.py` 与 `__init__.py`；输入侧 `ban_competitors.py`、`secrets.py`、`invisible_text.py`、`prompt_injection.py`、`regex.py`、`ban_substrings.py`、`token_limit.py`、`anonymize.py`、`sensitive.py` 等已在 02、03 注释或未节选，未重复；`relevance.py` L1-124 的模型常量与 ONNX/PyTorch 加载分支、`factual_consistency.py` L1-55、`bias.py` L1-79、`language_same.py` L1-50、`json.py` L1-71、`no_refusal.py` L1-84、`malicious_urls.py` L1-71、`sentiment.py` 输出包装、`toxicity.py` 输出包装、`code.py` 输入 L1-112 的模型常量/构造参数；所有输出扫描器的实际运行行为、模型权重与推理结果均未执行验证。以上均可在[上游原文/README.md](../上游原文/README.md)对应文件直接查阅。

复验方法：在 `上游原文/` 目录下按 `SHA256SUMS.txt` 逐项核对归档文件哈希（例如 `sha256sum -c SHA256SUMS.txt`，或使用 Python `hashlib.sha256` 逐行比对）；打开 `上游原文/LLM-Guard-v0.3.16/llm_guard/input_scanners/` 下的 `ban_topics.py`、`ban_code.py`、`code.py`、`language.py`、`toxicity.py`、`gibberish.py`、`sentiment.py` 与 `llm_guard/output_scanners/` 下的 `util.py`、`malicious_urls.py`、`url_reachabitlity.py`、`relevance.py`、`factual_consistency.py`、`bias.py`、`language_same.py`、`json.py`、`reading_time.py`、`no_refusal.py`、`ban_code.py`，按各节标注的行号范围逐行对照代码块；如怀疑行号漂移，可核对克隆目录 `git -C <克隆目录> rev-parse HEAD` 是否为 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`。未运行任何 Python 代码或测试。
