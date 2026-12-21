# 03：匿名化与回填链路注释（Anonymize、Vault 入队、Deanonymize、Sensitive 与 NER 底座）

固定上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，许可 MIT（根目录 `LICENSE`），取得日期 2026-12-21。本文行号均相对归档目录 `上游原文/LLM-Guard-v0.3.16/` 下的固定提交原文；代码块由该目录对应文件按行号逐行抽取，未改动任何字符。只做静态注释，未安装、编译或运行 LLM Guard 与任何依赖。上游总览见[上游原文/README.md](../上游原文/README.md)，主题位置见[机制与源码拆解.md](../机制与源码拆解.md)第 7、8、12 章，检测观测见[检测映射.md](../检测映射.md)，索引见[拆解注释/README.md](README.md)。

## 1. `DEFAULT_ENTITY_TYPES` 与支持语言

原文件 `llm_guard/input_scanners/anonymize.py` L27-43：

```python
DEFAULT_ENTITY_TYPES: Final[list[str]] = [
    "CREDIT_CARD",
    "CRYPTO",
    "EMAIL_ADDRESS",
    "IBAN_CODE",
    "IP_ADDRESS",
    "PERSON",
    "PHONE_NUMBER",
    "US_SSN",
    "US_BANK_NUMBER",
    "CREDIT_CARD_RE",
    "UUID",
    "EMAIL_ADDRESS_RE",
    "US_SSN_RE",
]

ALL_SUPPORTED_LANGUAGES: Final[list[str]] = ["en", "zh"]
```

注释：

- L27-41 定义 13 个默认实体类型：`CREDIT_CARD`、`CRYPTO`、`EMAIL_ADDRESS`、`IBAN_CODE`、`IP_ADDRESS`、`PERSON`、`PHONE_NUMBER`、`US_SSN`、`US_BANK_NUMBER`、`CREDIT_CARD_RE`、`UUID`、`EMAIL_ADDRESS_RE`、`US_SSN_RE`。
- 其中带 `_RE` 后缀的三个名字（`CREDIT_CARD_RE`、`EMAIL_ADDRESS_RE`、`US_SSN_RE`）对应 `regex_patterns.py` 里的自定义正则识别器；其余来自 Presidio 内置识别器或 NER 模型映射（`PERSON`、`CRYPTO`、`IP_ADDRESS`、`US_BANK_NUMBER` 等不在正则表里的由 NER/预定义识别器提供）。
- L43 `ALL_SUPPORTED_LANGUAGES: Final[list[str]] = ["en", "zh"]`：Anonymize 与 Sensitive 都把这个列表传给 `get_analyzer` 作为支持语言集，因此构造时总会初始化 en 与 zh 两套注册表与 spaCy 模型（见第 15、16 节），而不是只初始化 `language` 参数指定的那一种。
- `DEFAULT_ENTITY_TYPES` 是模块级 list；`Anonymize.__init__` 在未传 `entity_types` 时用 `.copy()` 复制（L97），但传参时会对调用方列表执行 `append("CUSTOM")`（见第 3 节）。
- `Sensitive` 直接复用这两个常量（`sensitive.py` L5-9 导入）。

## 2. `Anonymize.__init__` 签名、docstring 与语言校验

原文件 `llm_guard/input_scanners/anonymize.py` L54-89：

```python
    def __init__(
        self,
        vault: Vault,
        *,
        hidden_names: list[str] | None = None,
        allowed_names: list[str] | None = None,
        entity_types: list[str] | None = None,
        preamble: str = "",
        regex_patterns: list[DefaultRegexPatterns | RegexPatternsReuse] | None = None,
        use_faker: bool = False,
        recognizer_conf: NERConfig | None = None,
        threshold: float = 0.5,
        use_onnx: bool = False,
        language: str = "en",
    ) -> None:
        """
        Initialize an instance of Anonymize class.

        Parameters:
            vault: A vault instance to store the anonymized data.
            hidden_names: List of names to be anonymized e.g. [REDACTED_CUSTOM_1].
            allowed_names: List of names allowed in the text without anonymizing.
            entity_types: List of entity types to be detected. If not provided, defaults to all.
            preamble: Text to prepend to sanitized prompt. If not provided, defaults to an empty string.
            regex_patterns: List of regex patterns to be used for detection. If not provided, defaults to predefined list.
            use_faker: Whether to use faker instead of placeholders in applicable cases. If not provided, defaults to False, replaces with placeholders [REDACTED_PERSON_1].
            recognizer_conf: Configuration to recognize PII data. Default is Ai4Privacy DeBERTa model.
            threshold: Acceptance threshold. Default is 0.
            use_onnx: Whether to use ONNX runtime for inference. Default is False.
            language: Language of the anonymize detect. Default is "en".
        """

        if language not in ALL_SUPPORTED_LANGUAGES:
            raise LLMGuardValidationError(
                f"Language must be in the list of allowed: {ALL_SUPPORTED_LANGUAGES}"
            )
```

注释：

- 第一个位置参数 `vault: Vault` 必填（无默认值），其余全部为 keyword-only：`hidden_names`、`allowed_names`、`entity_types`、`preamble=""`、`regex_patterns`、`use_faker=False`、`recognizer_conf`、`threshold=0.5`、`use_onnx=False`、`language="en"`。
- 类 docstring（L47-52）说明设计：按 NLP（文档写 English only）与预定义正则识别敏感数据，用 `[REDACTED_PERSON_1]` 形式占位符替换，并把真实值存进 `Vault` 供 Deanonymizer 回填。
- L81 docstring 写 `threshold: Acceptance threshold. Default is 0.`，但 L65 代码默认值为 `0.5`——文档与实现不一致，以代码为准。
- L86-89 校验 `language not in ALL_SUPPORTED_LANGUAGES` 时抛 `LLMGuardValidationError`，错误信息列出允许列表；只允许 `"en"` 与 `"zh"`，其它值在构造期失败。
- `hidden_names` 传空时在主体中置为 `[]`；`allowed_names` 原样保存，可为 `None`，随后作为 Presidio `analyze` 的 `allow_list` 参数（`None` 表示不启用允许列表）。
- 没有校验 `threshold` 取值范围，也没有校验 `regex_patterns` 的结构；`preamble` 仅在检测到替换时拼接（见第 8 节）。

## 3. `Anonymize.__init__` 主体：环境变量、实体追加与识别器装配

原文件 `llm_guard/input_scanners/anonymize.py` L91-126：

```python
        os.environ["TOKENIZERS_PARALLELISM"] = "false"  # Disables huggingface/tokenizers warning

        if not entity_types:
            LOGGER.debug(
                "No entity types provided, using default", default_entities=DEFAULT_ENTITY_TYPES
            )
            entity_types = DEFAULT_ENTITY_TYPES.copy()

        entity_types.append("CUSTOM")

        if not hidden_names:
            hidden_names = []

        self._vault = vault
        self._entity_types = entity_types
        self._allowed_names = allowed_names
        self._preamble = preamble
        self._use_faker = use_faker
        self._threshold = threshold
        self._language = language

        if not recognizer_conf:
            recognizer_conf = DEBERTA_AI4PRIVACY_v2_CONF

        transformers_recognizer = get_transformers_recognizer(
            recognizer_conf=recognizer_conf,
            use_onnx=use_onnx,
            supported_language=language,
        )

        self._analyzer = get_analyzer(
            recognizer=transformers_recognizer,
            regex_groups=get_regex_patterns(regex_patterns),
            custom_names=hidden_names,
            supported_languages=ALL_SUPPORTED_LANGUAGES,
        )
```

注释：

- L91 `os.environ["TOKENIZERS_PARALLELISM"] = "false"`：直接写进程级环境变量，抑制 HuggingFace tokenizers 的并行警告；这是构造器对环境变量的副作用，会覆盖用户/部署方已有的设置。
- L93-99：`entity_types` 为假值（`None` 或空列表）时复制 `DEFAULT_ENTITY_TYPES` 并记 DEBUG；随后**无条件** `entity_types.append("CUSTOM")`。注意：如果调用方传入的是自己的 list，这一行会原地修改调用方的列表；即使只传 `["EMAIL_ADDRESS"]`，也总会追加 `"CUSTOM"`。
- L101-110 保存 `vault`、`entity_types`、`allowed_names`、`preamble`、`use_faker`、`threshold`、`language` 到实例；`hidden_names` 仅用于构造识别器，不存属性。
- L112-113 `recognizer_conf` 为假值时用 `DEBERTA_AI4PRIVACY_v2_CONF`（第 23 节）。
- L115-119 `get_transformers_recognizer(recognizer_conf=..., use_onnx=..., supported_language=language)`：按 `language` 构造 NER 识别器；`use_onnx=True` 时走 ONNX 路径（见 01 注释第 15 节）。
- L121-126 `get_analyzer(recognizer=..., regex_groups=get_regex_patterns(regex_patterns), custom_names=hidden_names, supported_languages=ALL_SUPPORTED_LANGUAGES)`：把 NER 识别器、正则识别器、隐藏名字与 en/zh 语言集装配成 Presidio `AnalyzerEngine`。
- 构造阶段就完成了模型与 spaCy 加载，没有延迟或缓存；在 API 服务中非 lazy_load 模式下发生在进程启动期，lazy_load 模式下发生在首个请求的闭包调用里（见 05 注释第 7、15 节）。
- 服务层 `_get_input_scanner` 会在构造前把 `scanner_config["recognizer_conf"] = DEBERTA_AI4PRIVACY_v2_CONF` 并原地改其 `DEFAULT_MODEL`，所以这里拿到的配置对象的模型字段可能已被服务配置覆盖（见 05 注释第 14、15 节）。

## 4. 结果合并与冲突裁剪 `_remove_conflicts_and_get_text_manipulation_data`

原文件 `llm_guard/input_scanners/anonymize.py` L128-202：

```python
    def _remove_conflicts_and_get_text_manipulation_data(
        self, analyzer_results: list[RecognizerResult]
    ) -> list[RecognizerResult]:
        """
        Iterate the list and create a sorted unique results list from it.

        Only insert results which are:
        1. Indices are not contained in other result.
        2. Have the same indices as other results but with larger score.
        :return: list
        """
        tmp_analyzer_results = []
        # This list contains all elements which we need to check a single result
        # against. If a result is dropped, it can also be dropped from this list
        # since it is intersecting with another result and we selected the other one.
        other_elements = analyzer_results.copy()
        for result in analyzer_results:
            other_elements.remove(result)

            is_merge_same_entity_type = False
            for other_element in other_elements:
                if other_element.entity_type != result.entity_type:
                    continue
                if result.intersects(other_element) == 0:
                    continue

                other_element.start = min(result.start, other_element.start)
                other_element.end = max(result.end, other_element.end)
                other_element.score = max(result.score, other_element.score)
                is_merge_same_entity_type = True
                break
            if not is_merge_same_entity_type:
                other_elements.append(result)
                tmp_analyzer_results.append(result)
            else:
                LOGGER.debug(f"removing element {result} from results list due to merge")

        unique_text_metadata_elements = []
        # This list contains all elements which we need to check a single result
        # against. If a result is dropped, it can also be dropped from this list
        # since it is intersecting with another result and we selected the other one.
        other_elements = tmp_analyzer_results.copy()
        for result in tmp_analyzer_results:
            other_elements.remove(result)
            result_conflicted = self.__is_result_conflicted_with_other_elements(
                other_elements, result
            )
            if not result_conflicted:
                other_elements.append(result)
                unique_text_metadata_elements.append(result)
            else:
                LOGGER.debug(f"removing element {result} from results list due to conflict")

        # This further improves the quality of handling the conflict between the
        # various entities overlapping. This will not drop the results instead
        # it adjust the start and end positions of overlapping results and removes
        # All types of conflicts among entities as well as text.
        unique_text_metadata_elements.sort(key=lambda element: element.start)
        elements_length = len(unique_text_metadata_elements)
        index = 0
        while index < elements_length - 1:
            current_entity = unique_text_metadata_elements[index]
            next_entity = unique_text_metadata_elements[index + 1]
            if current_entity.end <= next_entity.start:
                index += 1
            else:
                if current_entity.score >= next_entity.score:
                    next_entity.start = current_entity.end
                else:
                    current_entity.end = next_entity.start
                unique_text_metadata_elements.sort(key=lambda element: element.start)
        unique_text_metadata_elements = [
            element for element in unique_text_metadata_elements if element.start <= element.end
        ]
        return unique_text_metadata_elements
```

注释：

- docstring（L131-138）说明只保留两类结果：索引不被其它结果包含；相同索引时保留更大 score 的结果。实现分三轮：
- **第一轮同类型合并**（L143-163）：`other_elements = analyzer_results.copy()` 是浅拷贝，元素对象共享；遍历每个 result 时先 `other_elements.remove(result)`，再与剩余元素比较：只有 `other_element.entity_type == result.entity_type` 且 `result.intersects(other_element) != 0` 才合并——把 `other_element` 的 `start` 取 min、`end` 取 max、`score` 取 max，标记 `is_merge_same_entity_type = True` 并 break；被合并的 result 丢弃（记 DEBUG）。未合并的 result 被 `other_elements.append(result)` 放回并加入 `tmp_analyzer_results`。因为是原地修改 `other_element` 的边界，多个相邻同类型片段会被逐步合并成一个大区间。
- **第二轮跨类型冲突过滤**（L165-179）：`__is_result_conflicted_with_other_elements`（L204-209）对每个其它元素调用 Presidio 的 `result.has_conflict(other_element)`，任一冲突则丢弃当前 result 并记 DEBUG。
- **第三轮重叠裁剪**（L181-201）：先按 `start` 排序；`while index < elements_length - 1` 中比较相邻 `current_entity` 与 `next_entity`：
  - 若 `current_entity.end <= next_entity.start`（不重叠）则 `index += 1`；
  - 否则重叠：`current_entity.score >= next_entity.score` 时把 `next_entity.start = current_entity.end`（保留前者，截掉后者头部）；否则把 `current_entity.end = next_entity.start`（保留后者，截掉前者尾部）；然后重新按 start 排序（**没有重置 index**）；
  - 循环结束后过滤 `element.start <= element.end`，注意 `start == end` 的零长度区间仍会保留（不是 `<`）。
- 这些操作会修改识别结果对象的 start/end/score（原地），并且返回列表中的顺序按 start 升序。
- 该函数只处理识别结果的区间合并与裁剪，不做任何文本替换；它依赖识别器的 score（NER 分数在 `TransformersRecognizer` 中已四舍五入到 2 位、ID 类乘系数）。

## 5. `_get_entity_placeholder`：占位符格式与 Faker 回退

原文件 `llm_guard/input_scanners/anonymize.py` L230-236：

```python
    @staticmethod
    def _get_entity_placeholder(entity_type: str, index: int, use_faker: bool) -> str:
        result = f"[REDACTED_{entity_type}_{index}]"
        if use_faker:
            result = get_fake_value(entity_type) or result

        return result
```

注释：

- `_get_entity_placeholder(entity_type, index, use_faker)` 是静态方法：先用 `f"[REDACTED_{entity_type}_{index}]"` 生成默认占位符（L232）。
- `use_faker=True` 时调用 `get_fake_value(entity_type)`（L234），若返回假值（`None` 或空串）则回退到默认占位符（`or result`）。
- 占位符里嵌入了实体类型与序号，例如 `[REDACTED_EMAIL_ADDRESS_1]`：会向模型暴露敏感数据的类别与数量信息；同时它是 Vault 去重、`Deanonymize` 回填与 `_anonymize` 序号复用的键。
- 默认分支无随机性；`use_faker=True` 时由 Faker 生成假值（见第 22 节），每次调用都可能产生新假值。

## 6. `_anonymize` 前半：同值同索引与 Vault 复用

原文件 `llm_guard/input_scanners/anonymize.py` L238-287：

```python
    @staticmethod
    def _anonymize(
        prompt: str, pii_entities: list[RecognizerResult], vault: Vault, use_faker: bool
    ) -> tuple[str, list[tuple[str, str]]]:
        """
        Replace detected entities in the prompt with anonymized placeholders.

        Parameters:
            prompt: Original text prompt.
            pii_entities: List of entities detected in the prompt.
            vault: A vault instance with the anonymized data stored.
            use_faker: Whether to use faker to generate fake data.

        Returns:
            str: Sanitized text.
            list[tuple]: list of tuples representing the replaced entities and their corresponding placeholders.
        """
        text_replace_builder = TextReplaceBuilder(original_text=prompt)

        entity_type_counter, new_entity_counter = {}, {}
        for pii_entity in pii_entities:
            entity_type = pii_entity.entity_type
            entity_value = text_replace_builder.get_text_in_position(
                pii_entity.start, pii_entity.end
            )

            if entity_type not in entity_type_counter:
                entity_type_counter[entity_type] = {}

            if entity_value not in entity_type_counter[entity_type]:
                vault_entities = [
                    (entity_placeholder, entity_vault_value)
                    for entity_placeholder, entity_vault_value in vault.get()
                    if entity_type in entity_placeholder
                ]
                entity_placeholder = [
                    entity_placeholder
                    for entity_placeholder, entity_vault_value in vault_entities
                    if entity_vault_value == entity_value
                ]
                if len(entity_placeholder) > 0:
                    entity_type_counter[entity_type][entity_value] = int(
                        entity_placeholder[0].split("_")[-1][:-1]
                    )
                else:
                    entity_type_counter[entity_type][entity_value] = (
                        len(vault_entities) + new_entity_counter.get(entity_type, 0) + 1
                    )
                    new_entity_counter[entity_type] = new_entity_counter.get(entity_type, 0) + 1

```

注释：

- 函数签名 `_anonymize(prompt, pii_entities, vault, use_faker)` 返回 `(sanitized_text, list[tuple])`；先建 `TextReplaceBuilder(original_text=prompt)`（L255）。
- 两个计数器：`entity_type_counter` 为 `{entity_type: {entity_value: index}}`，`new_entity_counter` 为 `{entity_type: 新增数量}`。
- 第一遍遍历（L258-286）为每个实体值确定序号：
  - `entity_value = text_replace_builder.get_text_in_position(pii_entity.start, pii_entity.end)`（L260-262）从原文取切片；
  - 该值尚未登记时：从 `vault.get()` 里筛出 `entity_type in entity_placeholder`（子串匹配，L268-272）的 `(占位符, 值)` 项作为 `vault_entities`；
  - 再找其中 `entity_vault_value == entity_value` 的项（L273-277）；若有，`int(entity_placeholder[0].split("_")[-1][:-1])` 解析旧序号（如 `[REDACTED_EMAIL_ADDRESS_2]` → `split("_")[-1]` 为 `"2]"`，去掉末字符得 `"2"`，L279-281）；
  - 没有可复用项时分配 `index = len(vault_entities) + new_entity_counter.get(entity_type, 0) + 1`，并递增 `new_entity_counter[entity_type]`（L283-286）。
- 这一编号规则让**同一请求内相同值得到相同序号**、不同值递增；同时尝试复用 Vault 中已有的同类型同值序号，使新占位符与历史占位符编号衔接。
- 序号解析依赖占位符固定格式 `[REDACTED_<TYPE>_<n>]` 与 `split("_")` 取最后一段；若 `use_faker=True` 导致 Vault 里存的是假值而不是 `[REDACTED_...]` 格式，则 `split("_")[-1][:-1]` 的解析结果不可靠（静态推断，因为 `entity_type in placeholder` 可能命中假值文本、但结尾不是 `n]` 形式，`int()` 会抛 `ValueError` 或取到错误序号）。
- `new_entity_counter` 只在本次调用内累计；跨请求的新增编号依赖 `len(vault_entities)`（全量 Vault 扫描），因此 Vault 越大每次 O(n) 越贵。

## 7. `_anonymize` 后半：逆序替换与 `(占位符, 原值)` 元组

原文件 `llm_guard/input_scanners/anonymize.py` L288-305：

```python
        results = []
        sorted_pii_entities = sorted(pii_entities, reverse=True)
        for pii_entity in sorted_pii_entities:
            entity_type = pii_entity.entity_type
            entity_value = text_replace_builder.get_text_in_position(
                pii_entity.start, pii_entity.end
            )

            index = entity_type_counter[entity_type][entity_value]
            changed_entity = Anonymize._get_entity_placeholder(entity_type, index, use_faker)

            results.append((changed_entity, prompt[pii_entity.start : pii_entity.end]))

            text_replace_builder.replace_text_get_insertion_index(
                changed_entity, pii_entity.start, pii_entity.end
            )

        return text_replace_builder.output_text, results
```

注释：

- L288-289 `results = []`；`sorted_pii_entities = sorted(pii_entities, reverse=True)`——按识别结果对象的排序键逆序排列，配合 `TextReplaceBuilder` 从文本后部向前替换，避免替换造成前面位置偏移（与 `Regex` 的 ALL 逆序同理）。
- 遍历每个实体：`entity_type`、`entity_value`（仍从 builder 的原始文本按 start/end 取），`index = entity_type_counter[entity_type][entity_value]`，`changed_entity = _get_entity_placeholder(entity_type, index, use_faker)`（L296-297）。
- `results.append((changed_entity, prompt[pii_entity.start:pii_entity.end]))`（L299）：第二个元素是**原始 prompt 的切片**（不是 builder 当前文本），即真实敏感值；该元组随后由 `scan` 存入 Vault。
- `text_replace_builder.replace_text_get_insertion_index(changed_entity, pii_entity.start, pii_entity.end)`（L301-303）写入替换。
- 返回 `(text_replace_builder.output_text, results)`（L305）。
- 细节：`use_faker=True` 时 `_get_entity_placeholder` 每被调用一次就调用一次 `get_fake_value`，同一原值在文本中出现多次会得到相同 index 但**不同假值**（每次重新生成），而 Vault 中会记录多组 `(假值, 原值)`；`use_faker=False` 时同值同占位符，`results` 中会有重复的 `(占位符, 原值)` 对，由 `scan` 的 `placeholder_exists` 去重。
- 若两个相邻实体的区间有重叠但未经裁剪，逆序替换的区间写入可能相互覆盖；区间冲突由第 4 节的裁剪保证不重叠。

## 8. `remove_single_quotes` 与 `Anonymize.scan`：分析→合并→替换→入 Vault

原文件 `llm_guard/input_scanners/anonymize.py` L307-357：

```python
    @staticmethod
    def remove_single_quotes(text: str) -> str:
        text_without_single_quotes = text.replace("'", " ")
        return text_without_single_quotes

    def scan(self, prompt: str) -> tuple[str, bool, float]:
        risk_score = -1.0
        if prompt.strip() == "":
            return prompt, True, risk_score

        analyzer_results = self._analyzer.analyze(
            text=Anonymize.remove_single_quotes(prompt),
            language=self._language,
            entities=self._entity_types,
            allow_list=self._allowed_names,
            score_threshold=self._threshold,
        )

        risk_score = round(
            (
                max(analyzer_result.score for analyzer_result in analyzer_results)
                if analyzer_results
                else 0.0
            ),
            2,
        )
        analyzer_results = self._remove_conflicts_and_get_text_manipulation_data(analyzer_results)
        merged_results = self._merge_entities_with_whitespace_between(prompt, analyzer_results)

        sanitized_prompt, anonymized_results = self._anonymize(
            prompt, merged_results, self._vault, self._use_faker
        )

        if prompt != sanitized_prompt:
            LOGGER.warning(
                "Found sensitive data in the prompt and replaced it",
                merged_results=merged_results,
                risk_score=risk_score,
            )
            for entity_placeholder, entity_value in anonymized_results:
                if not self._vault.placeholder_exists(entity_placeholder):
                    self._vault.append((entity_placeholder, entity_value))
            return (
                self._preamble + sanitized_prompt,
                False,
                calculate_risk_score(risk_score, self._threshold),
            )

        LOGGER.debug("Prompt does not have sensitive data to replace", risk_score=risk_score)

        return prompt, True, -1.0
```

注释：

- `remove_single_quotes(text)`（L307-310）：`text.replace("'", " ")`——把单引号替换为**一个空格**而非删除，长度不变，目的是让 Presidio/NER 在去掉引号干扰的同时保持字符索引与原文一致（后续切片基于原始 `prompt`）。
- `scan`：空/空白提示返回 `(prompt, True, -1.0)`（L313-315）。
- L317-323 `self._analyzer.analyze(text=remove_single_quotes(prompt), language=self._language, entities=self._entity_types, allow_list=self._allowed_names, score_threshold=self._threshold)`：注意分析文本是引号替换后的版本，但后续所有实体切片与替换都基于原始 `prompt`（因为等长替换索引对齐）。
- L325-332 `risk_score = round(max(analyzer_result.score ...), 2)`，无结果时为 `0.0`。
- L333-334 依次调用第 4 节的冲突裁剪，再调用 `_merge_entities_with_whitespace_between(prompt, analyzer_results)`（L211-228）：合并同类型且中间只含空格（`re.search(r"^( )+$", text[prev.end:result.start])`）的相邻实体——会把空格分隔的同类型实体并成一个区间，真实替换时两个实体之间的空格也被吞进占位符。
- L336-338 `_anonymize(prompt, merged_results, self._vault, self._use_faker)` 得到 `(sanitized_prompt, anonymized_results)`。
- L340-353 `if prompt != sanitized_prompt:`：
  - WARNING "Found sensitive data in the prompt and replaced it" 记录 `merged_results` 与 `risk_score`（日志含识别结果对象，可能带位置/类型/分数/explanation）；
  - 遍历 `(entity_placeholder, entity_value)`，若 `not self._vault.placeholder_exists(entity_placeholder)` 则 `self._vault.append((entity_placeholder, entity_value))`（L346-348）；
  - 返回 `(self._preamble + sanitized_prompt, False, calculate_risk_score(risk_score, self._threshold))`（L349-353）——`preamble` 只在确实改写了文本时拼接到最前面。
- 若分析结果非空但替换后文本与原文相同（例如识别到零长度区间等边界），走 L355-357：DEBUG "Prompt does not have sensitive data to replace" 并返回 `(prompt, True, -1.0)`，不会把任何值写入 Vault，也不会拼 `preamble`。
- `is_valid=False` 表示"原提示含敏感数据并已脱敏"，在 `scan_prompt` 串行管线中（`fail_fast=False`）后续扫描器会拿到脱敏后的文本继续扫描；在 /scan/prompt 并行端点中 `is_valid=False` 会把该扫描器记为失败，且其它扫描器仍看到未脱敏原文。
- Vault 的写入没有任何锁或事务；同一进程内并发请求同时扫描时对同一 `Vault` 列表的追加不是线程安全的（`list.append` 在 CPython 下单个操作受 GIL 保护，但"检查 `placeholder_exists` 再 `append`"这两步之间可被其它线程插入，可能产生重复占位符记录）。

## 9. `Deanonymize` 策略：EXACT 与 CASE_INSENSITIVE

原文件 `llm_guard/output_scanners/deanonymize.py` L18-62：

```python
class MatchingStrategy(Enum):
    """
    An enum for the different matching strategies used to find placeholders in the model output.
    """

    EXACT = "exact"
    CASE_INSENSITIVE = "case_insensitive"
    FUZZY = "fuzzy"
    COMBINED_EXACT_FUZZY = "combined_exact_fuzzy"

    @staticmethod
    def _match_exact(text: str, vault_items: list[tuple]) -> str:
        """
        Replaces placeholders in the model output with real values from the vault.

        Parameters:
            text: The model output.
            vault_items: The list of items in the vault.
        """
        for vault_item in vault_items:
            LOGGER.debug("Replaced placeholder with real value", placeholder=vault_item[0])
            text = text.replace(vault_item[0], vault_item[1])

        return text

    @staticmethod
    def _match_case_insensitive(text: str, vault_items: list[tuple]) -> str:
        """
        It replaces all the anonymized entities with the original ones
        irrespective of their letter case.

        Examples of matching:
            keanu reeves -> Keanu Reeves
            JOHN F. KENNEDY -> John F. Kennedy

        Parameters:
            text (str): The model output.
            vault_items (List[Tuple]): The list of items in the vault.
        """
        for vault_item in vault_items:
            LOGGER.debug("Replaced placeholder with real value", placeholder=vault_item[0])
            # Use regular expressions for case-insensitive matching and replacing
            text = re.sub(vault_item[0], vault_item[1], text, flags=re.IGNORECASE)

        return text
```

注释：

- `MatchingStrategy` 四个枚举值：`EXACT="exact"`、`CASE_INSENSITIVE="case_insensitive"`、`FUZZY="fuzzy"`、`COMBINED_EXACT_FUZZY="combined_exact_fuzzy"`（L23-26）。
- `_match_exact`（L28-41）：对 `vault_items` 中每个 `(placeholder, real_value)` 执行 `text.replace(vault_item[0], vault_item[1])`，每次替换前 DEBUG 记录 `placeholder=vault_item[0]`（不记录真实值）；按 Vault 列表顺序依次替换。
- `_match_case_insensitive`（L43-62）：`re.sub(vault_item[0], vault_item[1], text, flags=re.IGNORECASE)`（L60）。这里**没有对占位符做 `re.escape`**：占位符形如 `[REDACTED_EMAIL_ADDRESS_1]`，`[` 与 `]` 会被当作正则字符类，匹配的是 "REDACTED_EMAIL_ADDRESS_1" 中任意单个字符而不是带方括号的整体；替换串里的反斜杠与 `\1` 形式也会被当作反向引用解释。静态可见认为该策略通常无法匹配到真实占位符文本，且存在替换串转义问题（未执行验证）。
- 两个方法都在 `vault_items` 为空时直接返回原文。
- 策略 docstring 举例 `keanu reeves -> Keanu Reeves` 说明的是大小写不敏感替换意图，但实现方式使用了未转义的正则。

## 10. `FUZZY` / `COMBINED_EXACT_FUZZY` 与 `match` 分发

原文件 `llm_guard/output_scanners/deanonymize.py` L64-115：

```python
    @staticmethod
    def _match_fuzzy(text: str, vault_items: list[tuple], max_l_dist: int = 3) -> str:
        """
        It uses fuzzy matching to find the position of the anonymized entity in the text.
        It replaces all the anonymized entities with the original ones.

        Examples of matching:
            Kaenu Reves -> Keanu Reeves
            John F. Kennedy -> John Kennedy

        Parameters:
            text (str): The model output.
            vault_items (List[Tuple]): The list of items in the vault.
        """

        fuzzysearch = cast("fuzzysearch", lazy_load_dep("fuzzysearch"))

        for vault_item in vault_items:
            LOGGER.debug("Replaced placeholder with real value", placeholder=vault_item[0])

            matches = fuzzysearch.find_near_matches(vault_item[0], text, max_l_dist=max_l_dist)

            new_text = ""
            last_end = 0
            for m in matches:
                # add the text that isn't part of a match
                new_text += text[last_end : m.start]
                # add the replacement text
                new_text += vault_item[1]
                last_end = m.end
            # add the remaining text that wasn't part of a match
            new_text += text[last_end:]
            text = new_text

        return text

    def match(self, text: str, vault_items: list[tuple]) -> str:
        if self == MatchingStrategy.EXACT:
            return self._match_exact(text, vault_items)

        if self == MatchingStrategy.CASE_INSENSITIVE:
            return self._match_case_insensitive(text, vault_items)

        if self == MatchingStrategy.FUZZY:
            return self._match_fuzzy(text, vault_items)

        if self == MatchingStrategy.COMBINED_EXACT_FUZZY:
            text = self._match_exact(text, vault_items)
            text = self._match_fuzzy(text, vault_items)
            return text

        return text
```

注释：

- `_match_fuzzy`（L64-98）：先 `lazy_load_dep("fuzzysearch")`（缺包抛 `ModuleNotFoundError`），再对每个 Vault 项调用 `fuzzysearch.find_near_matches(vault_item[0], text, max_l_dist=max_l_dist)`（L84），`max_l_dist` 固定默认 `3`（Levenshtein 距离）。
- 对每个匹配区间做文本重建：`new_text += text[last_end:m.start]`（匹配间原文）→ `+= vault_item[1]`（真实值）→ `last_end = m.end`，最后补 `text[last_end:]`（L86-96）。没有匹配时 `new_text` 与原 `text` 相等。
- 没有做重叠匹配处理或最大替换次数限制：一篇输出里若多次出现与短占位符近似的片段（距离 ≤3），都会被替换为同一真实值；短文本上的模糊半径 3 相对占比可能很高。
- `match`（L100-115）按枚举分发：`EXACT` → `_match_exact`；`CASE_INSENSITIVE` → `_match_case_insensitive`；`FUZZY` → `_match_fuzzy`；`COMBINED_EXACT_FUZZY` 先 `_match_exact` 再 `_match_fuzzy`；未知枚举值返回原 `text`。
- 替换值（真实敏感值）以字符串拼接方式写回，不经过正则或转义，除 `CASE_INSENSITIVE` 策略下的 `re.sub` 替换串解释问题外，其它策略是字面替换。
- 延迟导入意味着仅 EXACT 策略不需要 fuzzysearch 依赖；启用 FUZZY/COMBINED 时缺依赖会在第一次扫描时失败。

## 11. `Deanonymize` 类：空 Vault 警告与恒定有效返回

原文件 `llm_guard/output_scanners/deanonymize.py` L118-152：

```python
class Deanonymize(Scanner):
    """
    A class for replacing placeholders in the model output with real values from a vault.

    This class uses the Vault class to access stored values and replaces any placeholders
    in the model's output with their corresponding values from the vault.
    """

    def __init__(
        self,
        vault: Vault,
        *,
        matching_strategy: MatchingStrategy | str = MatchingStrategy.EXACT,
    ) -> None:
        """
        Initializes an instance of the Deanonymize class.

        Parameters:
            vault (Vault): An instance of the Vault class which stores the real values.
            matching_strategy (MatchingStrategy): The strategy used to find placeholders in the model output. Defaults to the exact matching.
        """
        if isinstance(matching_strategy, str):
            matching_strategy = MatchingStrategy(matching_strategy)

        self._vault = vault
        self._matching_strategy = matching_strategy

    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        vault_items = self._vault.get()
        if len(vault_items) == 0:
            LOGGER.warning("No items found in the Vault")

        output = self._matching_strategy.match(output, vault_items)

        return output, True, -1.0
```

注释：

- 构造参数：`vault: Vault` 必填，keyword-only 的 `matching_strategy` 默认 `MatchingStrategy.EXACT`，字符串会转枚举（L139-140）。
- `scan(prompt, output)`（L145-152）：取 `vault_items = self._vault.get()`；为空时 `LOGGER.warning("No items found in the Vault")`（仅告警，不抛错也不判无效）；然后 `output = self._matching_strategy.match(output, vault_items)`；最后**恒定**返回 `(output, True, -1.0)`。
- `prompt` 参数未使用；返回值永远是有效与 -1.0，因此在 `llm_guard.scan_output` 中不会被 `fail_fast` 早停，也不影响 `is_valid`。
- 回填会把占位符恢复成 Vault 中的真实敏感值：设计意图是让用户拿到可读的原始信息；但结合服务层所有请求共享单个 `Vault`（05 注释第 6 节），一个用户请求写入的 `[REDACTED_..._n]` 可能被另一个用户的输出中同名占位符触发回填（串值/隐私风险），且/analyze/output 的 `sanitized_output` 是回填后的文本。
- 该扫描器在默认 YAML 输出扫描器顺序中排第 6 位（`scanners.yml` L122-124），后续的 `Sensitive`（第 16 位）等扫描器看到的是回填后的文本（见 05 注释第 3 节）。

## 12. `Sensitive.__init__`：默认实体、无 Vault、AnonymizerEngine 与文档差异

原文件 `llm_guard/output_scanners/sensitive.py` L28-79：

```python
class Sensitive(Scanner):
    """
    A class used to detect sensitive (PII) data in the output of a language model.

    This class uses the Presidio Analyzer Engine and predefined internally patterns (patterns.py) to analyze the output for specified entity types.
    If no entity types are specified, it defaults to checking for all entity types.
    """

    def __init__(
        self,
        *,
        entity_types: list[str] | None = None,
        regex_patterns: list[DefaultRegexPatterns | RegexPatternsReuse] | None = None,
        redact: bool = False,
        recognizer_conf: NERConfig | None = None,
        threshold: float = 0.5,
        use_onnx: bool = False,
    ) -> None:
        """
        Initializes an instance of the Sensitive class.

        Parameters:
           entity_types (Optional[Sequence[str]]): The entity types to look for in the output. Defaults to all
                                               entity types.
           regex_patterns (Optional[List[Dict]]): List of regex patterns to use for detection. Default is None.
           redact (bool): Redact found sensitive entities. Default to False.
           recognizer_conf (Optional[Dict]): Configuration to recognize PII data. Default is Ai4Privacy DeBERTa.
           threshold (float): Acceptance threshold. Default is 0.
           use_onnx (bool): Use ONNX model for inference. Default is False.
        """
        if not entity_types:
            LOGGER.debug(
                "No entity types provided, using default", default_entity_types=DEFAULT_ENTITY_TYPES
            )
            entity_types = DEFAULT_ENTITY_TYPES.copy()
        entity_types.append("CUSTOM")

        self._entity_types = entity_types
        self._redact = redact
        self._threshold = threshold

        if not recognizer_conf:
            recognizer_conf = DEBERTA_AI4PRIVACY_v2_CONF

        transformers_recognizer = get_transformers_recognizer(
            recognizer_conf=recognizer_conf,
            use_onnx=use_onnx,
        )
        self._analyzer = get_analyzer(
            transformers_recognizer, get_regex_patterns(regex_patterns), [], ALL_SUPPORTED_LANGUAGES
        )
        self._anonymizer = AnonymizerEngine()
```

注释：

- 参数（全部 keyword-only）：`entity_types=None`、`regex_patterns=None`、`redact=False`、`recognizer_conf=None`、`threshold=0.5`、`use_onnx=False`。
- L58-63：`entity_types` 为假值时 `LOGGER.debug` 并复制 `DEFAULT_ENTITY_TYPES`，随后 `entity_types.append("CUSTOM")`（与 Anonymize 相同的副作用：调用方传入 list 会被原地追加）。
- L69-70 `recognizer_conf` 默认 `DEBERTA_AI4PRIVACY_v2_CONF`；L72-75 `get_transformers_recognizer(recognizer_conf=..., use_onnx=...)` 不传 `supported_language`，取默认值 `"en"`。
- L76-78 `get_analyzer(transformers_recognizer, get_regex_patterns(regex_patterns), [], ALL_SUPPORTED_LANGUAGES)`：`custom_names=[]`（没有 hidden_names 机制），支持语言集仍是 en/zh 两种注册表。
- L79 `self._anonymizer = AnonymizerEngine()`（presidio-anonymizer）：仅在 `redact=True` 时用于把命中的实体替换为 Presidio 默认标签。
- 类 docstring 写 `threshold: Acceptance threshold. Default is 0.`（L55），代码默认 `0.5`，YAML 配置为 `0.75`——三处不一致。
- **没有 `vault` 参数**：与 Anonymize 不同，Sensitive 的脱敏不回填，因此也不参与 Vault 共享；`redact=False`（代码与 YAML 默认）时只判有效性并原样返回输出。

## 13. `Sensitive.scan`：空输出返回 prompt、固定 `en` 与风险分

原文件 `llm_guard/output_scanners/sensitive.py` L81-105：

```python
    def scan(self, prompt: str, output: str) -> tuple[str, bool, float]:
        if output.strip() == "":
            return prompt, True, -1.0

        analyzer_results = self._analyzer.analyze(
            text=Anonymize.remove_single_quotes(output),
            language="en",
            entities=self._entity_types,
            score_threshold=self._threshold,
        )

        if analyzer_results:
            if self._redact:
                LOGGER.debug("Redacting sensitive entities")
                result = self._anonymizer.anonymize(text=output, analyzer_results=analyzer_results)  # type: ignore
                output = result.text

            risk_score = round(
                max(analyzer_result.score for analyzer_result in analyzer_results), 2
            )
            LOGGER.warning("Found sensitive data in the output", results=analyzer_results)
            return output, False, calculate_risk_score(risk_score, self._threshold)

        LOGGER.debug("No sensitive data found in the output")
        return output, True, -1.0
```

注释：

- L82-83 `if output.strip() == "": return prompt, True, -1.0`——空输出时返回的三元组第一个元素是 **`prompt`** 而不是 `output`。在 /analyze/output 串行管线中，若输出为空而请求带有非空 `prompt`，`sanitized_output` 会被改成 `prompt`（如果 `Sensitive` 是第一个扫描器）；在 /scan/output 路径不返回文本所以无影响。这是与其它输出扫描器（普遍返回 `output`）不一致的边界行为。
- L85-90 `self._analyzer.analyze(text=Anonymize.remove_single_quotes(output), language="en", entities=self._entity_types, score_threshold=self._threshold)`：文本与 Anonymize 一样把单引号替换为空格以对齐索引；**`language` 固定为 `"en"`**，即使构造时注册了 zh 识别器、zh 正则，也会因 Presidio 按 `supported_language` 过滤而不会在中文语言下运行。
- L92-102 若 `analyzer_results` 非空：
  - `redact=True` 时 `self._anonymizer.anonymize(text=output, analyzer_results=analyzer_results)`（L95）——把 `output` 中所有识别结果替换为 Presidio 默认 `<ENTITY_TYPE>` 标签（如 `<EMAIL_ADDRESS>` 或按 engine 默认 operator），`output = result.text`；
  - `risk_score = round(max(analyzer_result.score for analyzer_result in analyzer_results), 2)`（L98-100）；
  - WARNING "Found sensitive data in the output" 记录 `results=analyzer_results`（日志含每个结果的 entity_type/start/end/score 与 analysis_explanation，NER 的 explanation 可能带模型识别的 word 片段）；
  - 返回 `(output, False, calculate_risk_score(risk_score, self._threshold))`（L102）。
- 无结果时 DEBUG "No sensitive data found in the output" 并返回 `(output, True, -1.0)`（L104-105）。
- 若 `threshold=0.0`，有结果时 `calculate_risk_score(score, 0.0)` 在 `score > 0` 走正分支不除零，但 score 恰为 0 的边界会除零（与 01 注释第 5 节相同的函数边界）；YAML 用 0.75 规避。

## 14. `_add_recognizers`：CUSTOM 名字、预定义识别器与正则复用

原文件 `llm_guard/input_scanners/anonymize_helpers/analyzer.py` L22-93：

```python
def _add_recognizers(
    registry: RecognizerRegistry,
    regex_groups: list[RegexPattern],
    custom_names: list[str],
    supported_languages: list[str] = ["en"],
) -> RecognizerRegistry:
    """
    Create a RecognizerRegistry and populate it with regex patterns and custom names.

    Parameters:
        regex_groups: List of regex patterns.
        custom_names: List of custom names to recognize.

    Returns:
        RecognizerRegistry: A RecognizerRegistry object loaded with regex and custom name recognizers.
    """

    for language in supported_languages:
        # custom recognizer per language
        if len(custom_names) > 0:
            custom_recognizer = PatternRecognizer

            if language == "zh":
                custom_recognizer = CustomPatternRecognizer

            registry.add_recognizer(
                custom_recognizer(
                    supported_entity="CUSTOM",
                    supported_language=language,
                    deny_list=custom_names,
                )
            )

        # predefined recognizers per language
        for _Recognizer in _get_predefined_recognizers(language):
            registry.add_recognizer(_Recognizer(supported_language=language))

    for pattern_data in regex_groups:
        languages = pattern_data["languages"] or ["en"]
        label = pattern_data["name"]
        reuse = pattern_data.get("reuse", False)

        patterns: list[Pattern] = list(
            map(
                lambda exp: Pattern(name=label, regex=exp, score=pattern_data["score"]),
                pattern_data.get("expressions", []) or [],
            )
        )

        for language in languages:
            if language not in supported_languages:
                continue

            if isinstance(reuse, dict):
                new_recognizer = copy.deepcopy(
                    registry.get_recognizers(language=reuse["language"], entities=[reuse["name"]])[
                        0
                    ]
                )
                new_recognizer.supported_language = language
                registry.add_recognizer(new_recognizer)
            else:
                registry.add_recognizer(
                    PatternRecognizer(
                        supported_entity=label,
                        supported_language=language,
                        patterns=patterns,
                        context=pattern_data["context"],
                    )
                )

    return registry
```

注释：

- 函数签名：`_add_recognizers(registry, regex_groups, custom_names, supported_languages=["en"])`，返回同一个 registry（原地添加）。
- 对 `supported_languages` 中每种语言（Anonymize/Sensitive 传 `["en","zh"]`）：
  - 若 `len(custom_names) > 0`（Anonymize 的 `hidden_names`）：en 语言用 Presidio `PatternRecognizer`，zh 语言用自定义 `CustomPatternRecognizer`（`predefined_recognizers/zh`）；两者都以 `supported_entity="CUSTOM"`、`supported_language=language`、`deny_list=custom_names` 注册（L41-53）。`hidden_names` 因此走的是"黑名单精确词"匹配，不是模型识别。
  - L56-57 逐个实例化 `_get_predefined_recognizers(language)` 返回的类并以 `supported_language=language` 注册（电话/中文身份证、邮箱、IP 等预定义识别器）。
- 处理 `regex_groups`（L59-91）：
  - `languages = pattern_data["languages"] or ["en"]`（L60）；`label = pattern_data["name"]`；`reuse = pattern_data.get("reuse", False)`（L61-62）；
  - 用 `pattern_data.get("expressions", []) or []` 为每个正则创建 `Pattern(name=label, regex=exp, score=pattern_data["score"])`（L64-69）；score 直接取 group 的 score；
  - 对每个语言：不在 `supported_languages` 中的跳过（L72-73）；
  - 若 `reuse` 是 dict（如 zh 的 `CREDIT_CARD` 复用 en 的 `CREDIT_CARD`）：`copy.deepcopy(registry.get_recognizers(language=reuse["language"], entities=[reuse["name"]])[0])`，把 `supported_language` 设为当前语言后重新 `add_recognizer`（L75-82）；`get_recognizers(...)[0]` 直接取第一个，若不存在会 `IndexError`（依赖 `get_analyzer` 已调用 `registry.load_predefined_recognizers` 预置 CREDIT_CARD，见第 16 节）；
  - 否则新增 `PatternRecognizer(supported_entity=label, supported_language=language, patterns=patterns, context=pattern_data["context"])`（L83-91）。
- 这里没有对自定义 `regex_patterns` 做结构校验；`pattern_data["score"]`、`["name"]`、`["context"]` 缺失会直接 `KeyError`。

## 15. `_get_nlp_engine` 与 `get_transformers_recognizer`

原文件 `llm_guard/input_scanners/anonymize_helpers/analyzer.py` L96-135：

```python
def _get_nlp_engine(languages: list[str]) -> NlpEngine:
    models = []

    for language in languages:
        if not spacy.util.is_package(f"{language}_core_web_sm"):
            # Use small spacy model, for faster inference.
            download(f"{language}_core_web_sm")
        models.append({"lang_code": language, "model_name": f"{language}_core_web_sm"})

    configuration = {"nlp_engine_name": "spacy", "models": models}

    return NlpEngineProvider(nlp_configuration=configuration).create_engine()


def get_transformers_recognizer(
    *,
    recognizer_conf: NERConfig,
    use_onnx: bool = False,
    supported_language: str = "en",
) -> EntityRecognizer:
    """
    This function loads a transformers recognizer given a recognizer configuration.

    Args:
        recognizer_conf: Configuration to recognize PII data.
        use_onnx: Whether to use the ONNX version of the model. Default is False.
        supported_language: The language to use for the recognizer. Default is "en".
    """
    model = recognizer_conf.get("DEFAULT_MODEL")
    supported_entities = recognizer_conf.get("PRESIDIO_SUPPORTED_ENTITIES")
    transformers_recognizer = TransformersRecognizer(
        model=model,
        supported_entities=supported_entities,
        supported_language=supported_language,
    )
    transformers_recognizer.load_transformer(
        use_onnx=use_onnx,
        **recognizer_conf,
    )
    return transformers_recognizer
```

注释：

- `_get_nlp_engine(languages)`（L96-107）：对每种语言检查 `spacy.util.is_package(f"{language}_core_web_sm")`，为 False 时直接调用 `spacy.cli.download(f"{language}_core_web_sm")`（L100-102）——这是**运行期联网下载模型**的路径，没有异常捕获、没有离线开关；之后构造 `{"nlp_engine_name": "spacy", "models": [{"lang_code": language, "model_name": f"{language}_core_web_sm"}]}` 并交给 `NlpEngineProvider(nlp_configuration=...).create_engine()`（L105-107）。
- 因为 Anonymize/Sensitive 传入 `ALL_SUPPORTED_LANGUAGES=["en","zh"]`，即使只用英文，若环境中没有 `zh_core_web_sm` 也会在构造时触发下载（静态路径；Dockerfile 只预下载了 `en_core_web_sm`，见机制文第 13 章）。
- `get_transformers_recognizer(*, recognizer_conf, use_onnx=False, supported_language="en")`（L110-135）：
  - `model = recognizer_conf.get("DEFAULT_MODEL")`；`supported_entities = recognizer_conf.get("PRESIDIO_SUPPORTED_ENTITIES")`（L124-125）；
  - 构造 `TransformersRecognizer(model=model, supported_entities=supported_entities, supported_language=supported_language)`（L126-130）；
  - `transformers_recognizer.load_transformer(use_onnx=use_onnx, **recognizer_conf)`（L131-134）：把整个 NERConfig 作为 kwargs 传入（见第 17 节读取的键名）。
- 该函数没有缓存：每次构造 Anonymize/Sensitive 都会新建 recognizer 并触发模型加载（若 pipeline 尚未配置）。
- 服务层 `_configure_model` 会原地修改 `DEBERTA_AI4PRIVACY_v2_CONF["DEFAULT_MODEL"]` 的字段，因此多个 Anonymize/Sensitive 实例共用的是同一被改写的 `Model` 对象（05 注释第 15 节）。

## 16. `get_analyzer`：NLP 引擎、registry 与上下文增强器

原文件 `llm_guard/input_scanners/anonymize_helpers/analyzer.py` L138-160：

```python
def get_analyzer(
    recognizer: EntityRecognizer,
    regex_groups: list[RegexPattern],
    custom_names: list[str],
    supported_languages: list[str],
) -> AnalyzerEngine:
    nlp_engine = _get_nlp_engine(languages=supported_languages)

    registry = RecognizerRegistry(supported_languages=supported_languages)
    registry.load_predefined_recognizers(nlp_engine=nlp_engine)
    registry = _add_recognizers(registry, regex_groups, custom_names, supported_languages)
    registry.add_recognizer(recognizer)
    registry.remove_recognizer("SpacyRecognizer")

    return AnalyzerEngine(
        nlp_engine=nlp_engine,
        registry=registry,
        supported_languages=supported_languages,
        context_aware_enhancer=LemmaContextAwareEnhancer(
            context_similarity_factor=0.35,
            min_score_with_context_similarity=0.4,
        ),
    )
```

注释：

- L144 `nlp_engine = _get_nlp_engine(languages=supported_languages)`：先初始化所有支持语言的 spaCy 管线（含可能的模型下载）。
- L146-150：`RecognizerRegistry(supported_languages=supported_languages)` → `registry.load_predefined_recognizers(nlp_engine=nlp_engine)`（加载 Presidio 内置识别器）→ `_add_recognizers(registry, regex_groups, custom_names, supported_languages)` → `registry.add_recognizer(recognizer)`（加入 transformers NER 识别器）→ `registry.remove_recognizer("SpacyRecognizer")`（移除 spaCy 自带 NER 以避免与 transformers NER 重复）。
- L152-160 返回 `AnalyzerEngine(nlp_engine=..., registry=..., supported_languages=..., context_aware_enhancer=LemmaContextAwareEnhancer(context_similarity_factor=0.35, min_score_with_context_similarity=0.4))`：
  - `context_similarity_factor=0.35` 控制上下文词对分数的加成强度；
  - `min_score_with_context_similarity=0.4` 是启用上下文相似度时的最低分下限。
  - 这两个参数会影响识别结果是否达到 `analyze(score_threshold=...)` 阈值（例如 threshold=0.5 时，带上下文词的正则识别器分数会被抬高）。
- 每次 `get_analyzer` 调用都会新建引擎与 registry（Anonymize 与 Sensitive 各自构造一份，不共享）；没有缓存/单例。

## 17. `TransformersRecognizer.load_transformer` 与 `_load_pipeline`

原文件 `llm_guard/input_scanners/anonymize_helpers/transformers_recognizer.py` L87-149：

```python
    def load_transformer(
        self,
        use_onnx: bool = False,
        **kwargs,
    ) -> None:
        """Load external configuration parameters and set default values.

        :param use_onnx: flag to use ONNX optimized model
        :type use_onnx: bool, optional
        :param kwargs: define default values for class attributes and modify pipeline behavior
        **MODEL_TO_PRESIDIO_MAPPING (dict) -  defines mapping entity strings from chosen model format to Presidio format
        **CHUNK_OVERLAP_SIZE (int) - number of overlapping characters in each text chunk
        when splitting a single text into multiple inferences
        **CHUNK_SIZE (int) - number of characters in each chunk of text
        **LABELS_TO_IGNORE (List(str)) - List of entities to skip evaluation. Defaults to ["O"]
        **DEFAULT_EXPLANATION (str) - string format to use for prediction explanations
        **ID_ENTITY_NAME (str) - name of the ID entity
        **ID_SCORE_REDUCTION (float) - score multiplier for ID entities
        **use_onnx (bool) - flag to use ONNX optimized model
        """

        self.model_to_presidio_mapping = kwargs.get("MODEL_TO_PRESIDIO_MAPPING", {})
        self.ignore_labels = kwargs.get("LABELS_TO_IGNORE", ["O"])
        self.default_explanation = kwargs.get("DEFAULT_EXPLANATION", "")
        self.text_overlap_length = kwargs.get("CHUNK_OVERLAP_SIZE", 40)
        self.chunk_length = kwargs.get("CHUNK_SIZE", 600)
        self.id_entity_name = kwargs.get("ID_ENTITY_NAME", "ID")
        self.id_score_reduction = kwargs.get("ID_SCORE_REDUCTION", 0.5)

        if not self.pipeline:
            if not self.model:
                self.model = Model(
                    path="dslim/bert-base-NER",
                    onnx_path="dslim/bert-base-NER",
                    onnx_subfolder="onnx",
                )
                LOGGER.warning(
                    "'model' argument is None. Using default",
                    model=self.model,
                )

            self._load_pipeline(
                use_onnx=use_onnx,
            )

    def _load_pipeline(
        self,
        use_onnx: bool = False,
    ) -> None:
        """Initialize NER transformers_rec pipeline using the model_path provided"""
        tf_tokenizer, tf_model = get_tokenizer_and_model_for_ner(self.model, use_onnx=use_onnx)

        self.model.pipeline_kwargs["ignore_labels"] = self.ignore_labels

        transformers = cast("transformers", lazy_load_dep("transformers"))
        self.pipeline = transformers.pipelines.pipeline(
            "ner",
            model=tf_model,
            tokenizer=tf_tokenizer,
            **self.model.pipeline_kwargs,
        )

        self.is_loaded = True
```

注释：

- `load_transformer(use_onnx=False, **kwargs)` 从 kwargs 读取配置键（L108-114）：
  - `MODEL_TO_PRESIDIO_MAPPING`（默认 `{}`）、`LABELS_TO_IGNORE`（默认 `["O"]`）、`DEFAULT_EXPLANATION`（默认 `""`）；
  - `CHUNK_OVERLAP_SIZE`（默认 `40`）、`CHUNK_SIZE`（默认 `600`）；
  - `ID_ENTITY_NAME`（默认 `"ID"`）、**`ID_SCORE_REDUCTION`（默认 `0.5`）**。
- **键名错位**：`ner_mapping.py` 的 `DEBERTA_AI4PRIVACY_v2_CONF` 使用 `"ID_SCORE_MULTIPLIER": 0.4`（见第 23 节），而这里读取的键是 `ID_SCORE_REDUCTION`。因此配置里的 0.4 不会生效，实际采用默认 0.5；只有调用方手动构造带 `ID_SCORE_REDUCTION` 键的 dict 才会覆盖。
- L116-130 若 `self.pipeline` 尚未存在（构造时传的 pipeline 为空）：`self.model` 为空时用内置默认 `Model(path="dslim/bert-base-NER", onnx_path="dslim/bert-base-NER", onnx_subfolder="onnx")`（L118-122）——**没有固定 revision**，指向 HF 仓库默认分支，是供应链未固定点；记 WARNING 后调用 `_load_pipeline(use_onnx=use_onnx)`。
- `_load_pipeline`（L132-149）：
  - `get_tokenizer_and_model_for_ner(self.model, use_onnx=use_onnx)`（L137；见 01 注释第 15 节）；
  - `self.model.pipeline_kwargs["ignore_labels"] = self.ignore_labels`（L139）：**原地修改模块级 Model 常量**的 `pipeline_kwargs`；该常量若被多个 recognizer/扫描器共享，会互相覆盖；
  - `transformers.pipelines.pipeline("ner", model=tf_model, tokenizer=tf_tokenizer, **self.model.pipeline_kwargs)`（L141-147）；
  - `self.is_loaded = True`（L149）。
- `pipeline_kwargs` 的内容（`DEBERTA_AI4PRIVACY_v2_CONF` 中为 `{"aggregation_strategy": "simple"}`，加上上面写入的 `ignore_labels`）决定 NER 输出是聚合后的实体片段。

## 18. `TransformersRecognizer.analyze`：标签映射、ID 降分与结果转换

原文件 `llm_guard/input_scanners/anonymize_helpers/transformers_recognizer.py` L159-198：

```python
    def analyze(
        self, text: str, entities: list[str], nlp_artifacts: NlpArtifacts | None = None
    ) -> list[RecognizerResult]:
        """
        Analyze text using transformers_rec model to produce NER tagging.
        :param text : The text for analysis.
        :param entities: Not working properly for this recognizer.
        :param nlp_artifacts: Not used by this recognizer.
        :return: The list of Presidio RecognizerResult constructed from the recognized
            transformers_rec detections.
        """

        results = list()
        # Run transformer model on the provided text
        ner_results = self._get_ner_results_for_text(text)

        for res in ner_results:
            res["entity_group"] = self.__check_label_transformer(res["entity_group"])
            if not res["entity_group"] or res["entity_group"] not in entities:
                continue

            if res["entity_group"] == self.id_entity_name:
                LOGGER.debug(
                    "ID entity found, multiplying score", score_reduction=self.id_score_reduction
                )
                res["score"] = res["score"] * self.id_score_reduction

            textual_explanation = self.default_explanation.format(res["entity_group"])
            explanation = self.build_transformers_explanation(
                float(round(res["score"], 2)), textual_explanation, res["word"]
            )

            word = text[res["start"] : res["end"]]
            if word[0] == " ":
                res["start"] += 1
            transformers_result = self._convert_to_recognizer_result(res, explanation)

            results.append(transformers_result)

        return results
```

注释：

- `analyze(text, entities, nlp_artifacts=None)` 是 Presidio 外部识别器接口；docstring 写明 `entities` 对本识别器 "Not working properly"，`nlp_artifacts` 未使用（L162-169）。
- L173 `ner_results = self._get_ner_results_for_text(text)` 取模型预测（见第 19 节）。
- 遍历每个 `res`（L175-196）：
  - `res["entity_group"] = self.__check_label_transformer(res["entity_group"])`（L176）：用 `MODEL_TO_PRESIDIO_MAPPING` 把模型标签转成 Presidio 标签；映射结果在 `ignore_labels` 中返回 `None`；未识别标签记 WARNING 后原样返回；映射到但不在 `supported_entities` 的记 WARNING 并返回映射值（L296-316）。
  - `if not res["entity_group"] or res["entity_group"] not in entities: continue`（L177-178）：只保留 Presidio 传入的允许实体集（来自 `analyze(entities=...)`）中的实体。
  - `if res["entity_group"] == self.id_entity_name:`（默认 `"ID"`）：`res["score"] = res["score"] * self.id_score_reduction`（L180-184），DEBUG 记录 "ID entity found, multiplying score"；由于键名错位，实际乘数是 0.5 而非配置的 0.4。
  - `textual_explanation = self.default_explanation.format(res["entity_group"])`；`explanation = self.build_transformers_explanation(float(round(res["score"], 2)), textual_explanation, res["word"])`（L186-189）：`pattern` 字段传入的是模型输出的 `word`（可能包含被识别的文本片段）。
  - `word = text[res["start"]:res["end"]]`；`if word[0] == " ": res["start"] += 1`（L191-193）：去掉实体起始的空格偏移；若 `word` 为空串会触发 `IndexError`（边界输入，依赖 pipeline 输出）。
  - `self._convert_to_recognizer_result(res, explanation)`（L194；见 L251-273，未节选）：构造 `RecognizerResult(entity_type=res["entity_group"], start=res["start"], end=res["end"], score=float(round(res["score"], 2)), analysis_explanation=explanation)`，score 保留 2 位。
- 返回 `RecognizerResult` 列表；这些结果再经 Presidio 的阈值过滤（`score_threshold=self._threshold`）与 `Anonymize` 的冲突合并（第 4 节）。

## 19. `_get_ner_results_for_text`：字符长度对比 token 上限后的 600/40 分块

原文件 `llm_guard/input_scanners/anonymize_helpers/transformers_recognizer.py` L200-249：

```python
    def _get_ner_results_for_text(self, text: str) -> list[dict]:
        """The function runs model inference on the provided text.
        The text is split into chunks with n overlapping characters.
        The results are then aggregated and duplications are removed.

        :param text: The text to run inference on
        :type text: str
        :return: List of entity predictions on the word level
        :rtype: List[dict]
        """
        assert self.pipeline is not None
        assert self.pipeline.tokenizer is not None

        model_max_length = self.pipeline.tokenizer.model_max_length
        # calculate inputs based on the text
        text_length = len(text)
        # split text into chunks
        if text_length <= model_max_length:
            predictions = self.pipeline(text)  # type: ignore
        else:
            LOGGER.info(
                "splitting the text into chunks",
                length=text_length,
                model_max_length=model_max_length,
            )
            predictions: list[dict[str, Any]] = []
            chunk_indexes = split_text_to_word_chunks(
                text_length, self.chunk_length, self.text_overlap_length
            )

            # iterate over text chunks and run inference
            for chunk in chunk_indexes:
                chunk_text = text[chunk.start : chunk.end]
                chunk_preds = self.pipeline(chunk_text)

                assert isinstance(chunk_preds, list)

                # align indexes to match the original text - add to each position the value of chunk_start
                aligned_predictions: list[dict[str, Any]] = []
                for prediction in chunk_preds:
                    prediction_tmp: dict[str, Any] = copy.deepcopy(prediction)
                    prediction_tmp["start"] += chunk.start
                    prediction_tmp["end"] += chunk.start
                    aligned_predictions.append(prediction_tmp)

                predictions.extend(aligned_predictions)

        # remove duplicates
        predictions = [dict(t) for t in {tuple(d.items()) for d in predictions}]
        return predictions
```

注释：

- L210-211 两个 `assert`：`pipeline` 与 `pipeline.tokenizer` 非空；Python 以 `-O` 运行时会移除 assert。
- L213 `model_max_length = self.pipeline.tokenizer.model_max_length`——这是 tokenizer 的 **token** 上限（某些快速分词器会返回极大哨兵值）；L215 `text_length = len(text)` 是**字符**长度，L217 `if text_length <= model_max_length` 却拿字符数与 token 上限直接比较。因此长度判定口径不一致：对英文文本通常字符数多于 token 数，可能偏保守（过早分块）；对返回极大哨兵值的 tokenizer，条件恒成立（永不主动分块）。
- 未超限分支：`predictions = self.pipeline(text)`（L218）整段推理。
- 超限分支（L219-245）：
  - INFO 日志 "splitting the text into chunks" 记录 `length` 与 `model_max_length`；
  - `chunk_indexes = split_text_to_word_chunks(text_length, self.chunk_length, self.text_overlap_length)`（L226-228）：默认 `CHUNK_SIZE=600` 字符、`CHUNK_OVERLAP_SIZE=40` 字符（可被 NERConfig 覆盖）；
  - 对每个块 `chunk_text = text[chunk.start:chunk.end]` 单独调用 `self.pipeline(chunk_text)`（L231-233）；
  - 对每个预测 `copy.deepcopy(prediction)` 后把 `start`/`end` 加上 `chunk.start` 对齐回原文（L238-243），再 `predictions.extend(aligned_predictions)`（L245）。
- 去重（L248）：`predictions = [dict(t) for t in {tuple(d.items()) for d in predictions}]`——把每个预测 dict 转成 tuple 放入 set 再转回 dict，依赖预测项是扁平 dict（且值可 hash）；若某天 pipeline 输出含嵌套值会抛 `TypeError`（静态推断）。该去重不做位置重叠消解，重叠区同一实体的两次预测若 start/end 有差异会保留为两条结果，交由 Presidio/第 4 节处理。
- 块边界实体可能被切断：40 字符重叠只缓解、不保证完整；600 字符块的切分不按词/句边界。

## 20. `regex_patterns.py` 默认正则前三组：CREDIT_CARD_RE / UUID / EMAIL_ADDRESS_RE

原文件 `llm_guard/input_scanners/anonymize_helpers/regex_patterns.py` L34-65：

```python
DEFAULT_REGEX_PATTERNS: list[DefaultRegexPatterns | RegexPatternsReuse] = [
    {
        "expressions": [
            r"(?:(4\d{3}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4})|(3[47]\d{2}[-\s]?\d{6}[-\s]?\d{5})|(3(?:0[0-5]|[68]\d)\d{11}))"
        ],
        "name": "CREDIT_CARD_RE",
        "examples": ["4111111111111111", "378282246310005", "30569309025904"],
        "context": [],
        "score": 0.75,
        "languages": ["en", "zh"],
    },
    {
        "expressions": [r"[a-f0-9]{8}\-[a-f0-9]{4}\-[a-f0-9]{4}\-[a-f0-9]{4}\-[a-f0-9]{12}"],
        "name": "UUID",
        "examples": ["550e8400-e29b-41d4-a716-446655440000"],
        "context": [],
        "score": 0.75,
        "languages": ["en", "zh"],
    },
    {
        "expressions": [r"\b[A-Za-z0-9._%+-]+(\[AT\]|@)[A-Za-z0-9.-]+(\[DOT\]|\.)[A-Za-z]{2,}\b"],
        "name": "EMAIL_ADDRESS_RE",
        "examples": [
            "john.doe@protectai.com",
            "john.doe[AT]protectai[DOT]com",
            "john.doe[AT]protectai.com",
            "john.doe@protectai[DOT]com",
        ],
        "context": [],
        "score": 0.75,
        "languages": ["en", "zh"],
    },
```

注释：

- 文件顶部 L10-31 定义三个 TypedDict：`DefaultRegexPatterns`（name/expressions/examples/context/score/languages）、`RegexPatternsReuse`（name/languages/reuse）、`RegexPattern`（含 reuse 可为 None 的展开结构），未单独节选。
- L34 `DEFAULT_REGEX_PATTERNS` 开始列举默认正则组；L35-44 第一组 `CREDIT_CARD_RE`：
  - `expressions` 为单个正则 `(?:(4\d{3}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4})|(3[47]\d{2}[-\s]?\d{6}[-\s]?\d{5})|(3(?:0[0-5]|[68]\d)\d{11}))`：分别匹配 4 开头 16 位卡号（允许空格/连字符分组）、34/37 开头 15 位 Amex 形式、300-305/36/38/39 开头 14 位卡号；
  - `examples` 三个样例；`context` 为空列表；`score=0.75`；`languages=["en","zh"]`。
- L45-52 `UUID`：`[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}`，仅小写十六进制（大写 UUID 不会命中），score 0.75，en/zh。
- L53-65 `EMAIL_ADDRESS_RE`：`\b[A-Za-z0-9._%+-]+(\[AT\]|@)[A-Za-z0-9.-]+(\[DOT\]|\.)[A-Za-z]{2,}\b`，同时支持 `[AT]`/`@` 与 `[DOT]`/`.` 变体，`\b` 限定 TLD 至少 2 位字母，score 0.75，en/zh。
- 这些组的 `name` 会被 `get_regex_patterns` 转成大写作为 Presidio `entity_type`；`DEFAULT_ENTITY_TYPES` 必须包含对应名字（`CREDIT_CARD_RE`、`UUID`、`EMAIL_ADDRESS_RE`）才会在 Anonymize 的 `entities` 参数里被 Presidio 返回。
- 全部默认组的 `score` 都是 0.75；上下文增强器可能把带上下文词的识别分数进一步拉高（第 16 节）。

## 21. 中文正则组：CREDIT_CARD 复用、EMAIL_ADDRESS_RE 中文版与 PHONE_NUMBER_ZH

原文件 `llm_guard/input_scanners/anonymize_helpers/regex_patterns.py` L99-124：

```python
    {
        "name": "CREDIT_CARD",
        "reuse": {"language": "en", "name": "CREDIT_CARD"},
        "languages": ["zh"],
    },
    {
        "expressions": [r"[A-Za-z0-9._%+-]+(\[AT\]|@)[A-Za-z0-9.-]+(\[DOT\]|\.)[A-Za-z]{2,}"],
        "name": "EMAIL_ADDRESS_RE",
        "examples": [
            "john.doe@protectai.com",
            "john.doe[AT]protectai[DOT]com",
            "john.doe[AT]protectai.com",
            "john.doe@protectai[DOT]com",
        ],
        "context": [],
        "score": 0.75,
        "languages": ["zh"],
    },
    {
        "expressions": [r"(13[0-9]|14[5-9]|15[0-3,5-9]|16[6]|17[0-8]|18[0-9]|19[8,9])\d{8}"],
        "name": "PHONE_NUMBER_ZH",
        "examples": ["13011112222", "14922223333"],
        "context": ["phone", "number", "telephone", "cell", "cellphone", "mobile", "call"],
        "score": 0.75,
        "languages": ["zh"],
    },
```

注释：

- L99-103：`{"name": "CREDIT_CARD", "reuse": {"language": "en", "name": "CREDIT_CARD"}, "languages": ["zh"]}`——没有 `expressions` 字段，表示 zh 语言直接复用 en 的 `CREDIT_CARD` 识别器：`_add_recognizers` 在 registry 中找到 en 的 `CREDIT_CARD`，`copy.deepcopy` 后把 `supported_language` 改为 `zh` 并再次注册（第 14 节 L75-82）。因此中文环境下信用卡检测完全依赖 en 识别器复制过来的行为。
- L104-116：zh 语言再注册一份 `EMAIL_ADDRESS_RE`（同名 entity），正则为 `[A-Za-z0-9._%+-]+(\[AT\]|@)[A-Za-z0-9.-]+(\[DOT\]|\.)[A-Za-z]{2,}`——与 en 版相比**去掉了首尾 `\b`**，因此可匹配中文文本中夹在汉字旁的邮箱（`\b` 在汉字与 ASCII 之间不成立）；score 0.75。
- L117-124 `PHONE_NUMBER_ZH`：`(13[0-9]|14[5-9]|15[0-3,5-9]|16[6]|17[0-8]|18[0-9]|19[8,9])\d{8}`，匹配 13/14[5-9]/15[0-3,5-9]/166/17[0-8]/18x/198-199 开头的 11 位手机号；`context` 为 `["phone","number","telephone","cell","cellphone","mobile","call"]`（英文词，上下文增强对中文语境作用有限）；score 0.75；`languages=["zh"]`。
- 正则写法细节：`15[0-3,5-9]` 与 `19[8,9]` 的字符类里逗号是字面字符之一（会匹配 `15,` 这样的序列），对纯数字文本等价于 `15[0-35-9]`/`19[89]`，属于冗余写法而非错误；`PHONE_NUMBER_ZH` 不匹配 `+86` 前缀或带分隔符的号码。
- 只有传入 `language="zh"` 的 Anonymize 才会在 analyze 时启用 zh 识别器；服务层默认 YAML 的 Anonymize 未显式设置 `language`（默认 `"en"`），因此这些中文组在默认配置下注册但不会被查询（Sensitive 更固定为 `language="en"`）。

## 22. Faker 假数据生成器：固定种子与实体映射

原文件 `llm_guard/input_scanners/anonymize_helpers/faker.py` L1-72：

```python
from __future__ import annotations

import string
from typing import Any, Callable, cast

from faker import Faker

fake = Faker()
fake.seed_instance(100)


_entity_faker_map: dict[str, Callable[[], Any]] = {
    # Global entities
    "CREDIT_CARD": fake.credit_card_number,
    "EMAIL_ADDRESS": fake.email,
    "IBAN_CODE": fake.iban,
    "IP_ADDRESS": fake.ipv4_public,
    "PERSON": fake.name,
    "PHONE_NUMBER": fake.phone_number,
    "URL": fake.url,
    "CREDIT_CARD_RE": fake.credit_card_number,
    "UUID": fake.uuid4,
    "LOCATION": fake.city,
    "DATE_TIME": fake.date,
    "CRYPTO": cast(
        Callable[[], str],
        lambda _: "bc1"
        + "".join(fake.random_choices(string.ascii_lowercase + string.digits, length=26)),
    ),
    "NRP": cast(Callable[[], str], lambda _: str(fake.random_number(digits=8, fix_len=True))),
    "MEDICAL_LICENSE": cast(Callable[[], str], lambda _: fake.bothify(text="??######").upper()),
    # US-specific entities
    "US_BANK_NUMBER": fake.bban,
    "US_SSN": fake.ssn,
    "US_DRIVER_LICENSE": cast(
        Callable[[], str], lambda _: str(fake.random_number(digits=9, fix_len=True))
    ),
    "US_ITIN": cast(Callable[[], str], lambda _: fake.bothify(text="9##-7#-####")),
    "US_PASSPORT": cast(Callable[[], str], lambda _: fake.bothify(text="#####??").upper()),
    # UK-specific entities
    "UK_NHS": cast(Callable[[], str], lambda _: str(fake.random_number(digits=10, fix_len=True))),
    # Spain-specific entities
    "ES_NIF": cast(Callable[[], str], lambda _: fake.bothify(text="########?").upper()),
    # Italy-specific entities
    "IT_FISCAL_CODE": cast(
        Callable[[], str], lambda _: fake.bothify(text="??????##?##?###?").upper()
    ),
    "IT_DRIVER_LICENSE": cast(Callable[[], str], lambda _: fake.bothify(text="?A#######?").upper()),
    "IT_VAT_CODE": cast(Callable[[], str], lambda _: fake.bothify(text="IT???????????")),
    "IT_PASSPORT": cast(
        Callable[[], str], lambda _: str(fake.random_number(digits=9, fix_len=True))
    ),
    "IT_IDENTITY_CARD": cast(
        Callable[[], str], lambda _: lambda _: str(fake.random_number(digits=7, fix_len=True))
    ),
    # Singapore-specific entities
    "SG_NRIC_FIN": cast(Callable[[], str], lambda _: fake.bothify(text="????####?").upper()),
    # Australia-specific entities
    "AU_ABN": cast(Callable[[], str], lambda _: str(fake.random_number(digits=11, fix_len=True))),
    "AU_ACN": cast(Callable[[], str], lambda _: str(fake.random_number(digits=9, fix_len=True))),
    "AU_TFN": cast(Callable[[], str], lambda _: str(fake.random_number(digits=9, fix_len=True))),
    "AU_MEDICARE": cast(
        Callable[[], str], lambda _: str(fake.random_number(digits=10, fix_len=True))
    ),
}


def get_fake_value(entity_type: str) -> str | None:
    if entity_type not in _entity_faker_map:
        return None

    return _entity_faker_map[entity_type]()
```

注释：

- L8-9 `fake = Faker()`，`fake.seed_instance(100)` 在模块导入时执行：整个进程内所有 `use_faker=True` 的匿名化共用同一个固定种子实例 → 假数据生成序列确定、可预测、跨进程重启重复，不能当作强匿名化使用。
- `_entity_faker_map`（L12-65）为 31 个实体类型映射生成函数：
  - 全局类：CREDIT_CARD、EMAIL_ADDRESS、IBAN_CODE、IP_ADDRESS（`ipv4_public`）、PERSON（`name`）、PHONE_NUMBER、URL、CREDIT_CARD_RE、UUID、LOCATION（`city`）、DATE_TIME（`date`）、CRYPTO（`bc1`+26 位随机小写字母数字）、NRP（8 位数字）、MEDICAL_LICENSE（`??######` 大写）；
  - 美国：US_BANK_NUMBER、US_SSN、US_DRIVER_LICENSE、US_ITIN（`9##-7#-####`）、US_PASSPORT（`#####??` 大写）；
  - 英国：UK_NHS（10 位数字）；西班牙：ES_NIF（`########?` 大写）；意大利：IT_FISCAL_CODE、IT_DRIVER_LICENSE、IT_VAT_CODE、IT_PASSPORT、IT_IDENTITY_CARD；新加坡：SG_NRIC_FIN；澳大利亚：AU_ABN、AU_ACN、AU_TFN、AU_MEDICARE。
- `DEFAULT_ENTITY_TYPES` 中的 `EMAIL_ADDRESS_RE`、`US_SSN_RE`、`CUSTOM` 不在映射表里 → `get_fake_value` 返回 `None`，`_get_entity_placeholder` 回退为 `[REDACTED_...]` 占位符。
- **静态缺陷**：L53-55 `"IT_IDENTITY_CARD": cast(Callable[[], Any], lambda _: lambda _: str(fake.random_number(digits=7, fix_len=True)))` 的最外层 lambda 返回的是内层 lambda 函数对象而不是字符串；当 `use_faker=True` 且命中该实体类型时，占位符会是 callable 对象（不是 str），后续 `TextReplaceBuilder` 替换或 Vault 处理会出现类型异常（静态推断，未执行验证）。
- `get_fake_value(entity_type)`（L68-72）：不在映射表返回 `None`，否则调用对应生成函数并返回结果（可能是 str 或上述函数对象）。
- Faker 分支下 `_anonymize` 的 `entity_type_counter` 同值复用序号仍按同值同 index，但每次 `_get_entity_placeholder` 都重新生成假值，导致同一原值多次出现时得到不同假值、Vault 里产生多条 `(假值, 原值)` 记录（见第 7 节）。

## 23. `DEBERTA_AI4PRIVACY_v2_CONF`：默认 NER 配置与键名不一致

原文件 `llm_guard/input_scanners/anonymize_helpers/ner_mapping.py` L173-234：

```python
DEBERTA_AI4PRIVACY_v2_CONF: NERConfig = {
    "PRESIDIO_SUPPORTED_ENTITIES": [
        "LOCATION",
        "PERSON",
        "ORGANIZATION",
        "EMAIL_ADDRESS",
        "PHONE_NUMBER",
        "CREDIT_CARD",
        "CRYPTO",
        "DATE_TIME",
        "IBAN_CODE",
        "IP_ADDRESS",
        "URL",
    ],
    "DEFAULT_MODEL": Model(
        path="Isotonic/deberta-v3-base_finetuned_ai4privacy_v2",
        revision="9ea992753ab2686be4a8f64605ccc7be197ad794",
        onnx_path="Isotonic/deberta-v3-base_finetuned_ai4privacy_v2",
        onnx_revision="9ea992753ab2686be4a8f64605ccc7be197ad794",
        onnx_subfolder="onnx",
        pipeline_kwargs={
            "aggregation_strategy": "simple",
        },
        tokenizer_kwargs={"model_input_names": ["input_ids", "attention_mask"]},
    ),
    "LABELS_TO_IGNORE": ["O", "CARDINAL"],
    "DEFAULT_EXPLANATION": "Identified as {} by the Isotonic/deberta-v3-base_finetuned_ai4privacy_v2 NER model",
    "MODEL_TO_PRESIDIO_MAPPING": {
        "MISC": "O",
        "STREET": "LOCATION",
        "CITY": "LOCATION",
        "ZIPCODE": "LOCATION",
        "BUILDINGNUMBER": "LOCATION",
        "NEARBYGPSCOORDINATES": "LOCATION",
        "SECONDARYADDRESS": "LOCATION",
        "STATE": "LOCATION",
        "COUNTY": "LOCATION",
        "EMAIL": "EMAIL_ADDRESS",
        "COMPANYNAME": "ORGANIZATION",
        "PHONENUMBER": "PHONE_NUMBER",
        "FIRSTNAME": "PERSON",
        "LASTNAME": "PERSON",
        "MIDDLENAME": "PERSON",
        "CREDITCARDNUMBER": "CREDIT_CARD",
        "ETHEREUMADDRESS": "CRYPTO",
        "BITCOINADDRESS": "CRYPTO",
        "LITECOINADDRESS": "CRYPTO",
        "DATE": "DATE_TIME",
        "TIME": "DATE_TIME",
        "DOB": "DATE_OF_BIRTH",
        "IBAN": "IBAN_CODE",
        "IPV4": "IP_ADDRESS",
        "IPV6": "IP_ADDRESS",
        "IP": "IP_ADDRESS",
        "URL": "URL",
        "AGE": "AGE",
    },
    "CHUNK_OVERLAP_SIZE": 40,
    "CHUNK_SIZE": 600,
    "ID_SCORE_MULTIPLIER": 0.4,
    "ID_ENTITY_NAME": "ID",
}
```

注释：

- L174-186 `PRESIDIO_SUPPORTED_ENTITIES` 11 项：LOCATION、PERSON、ORGANIZATION、EMAIL_ADDRESS、PHONE_NUMBER、CREDIT_CARD、CRYPTO、DATE_TIME、IBAN_CODE、IP_ADDRESS、URL。这是**识别器声明支持的实体集**（用于标签映射校验），不是 Anonymize 的默认检测实体列表；Presidio 只返回 `supported_entities` 与 `analyze(entities=...)` 交集内的结果。
- L187-197 `DEFAULT_MODEL`：`Model(path="Isotonic/deberta-v3-base_finetuned_ai4privacy_v2", revision="9ea992753ab2686be4a8f64605ccc7be197ad794", onnx_path="Isotonic/deberta-v3-base_finetuned_ai4privacy_v2", onnx_revision=同哈希, onnx_subfolder="onnx", pipeline_kwargs={"aggregation_strategy": "simple"}, tokenizer_kwargs={"model_input_names": ["input_ids","attention_mask"]})`。
- L198 `LABELS_TO_IGNORE: ["O", "CARDINAL"]`；L199 `DEFAULT_EXPLANATION` 是含模型名的模板字符串；L200-229 `MODEL_TO_PRESIDIO_MAPPING`：`MISC→O`、`STREET/CITY/ZIPCODE/BUILDINGNUMBER/NEARBYGPSCOORDINATES/SECONDARYADDRESS/STATE/COUNTY→LOCATION`、`EMAIL→EMAIL_ADDRESS`、`COMPANYNAME→ORGANIZATION`、`PHONENUMBER→PHONE_NUMBER`、`FIRSTNAME/LASTNAME/MIDDLENAME→PERSON`、`CREDITCARDNUMBER→CREDIT_CARD`、`ETHEREUMADDRESS/BITCOINADDRESS/LITECOINADDRESS→CRYPTO`、`DATE/TIME→DATE_TIME`、`DOB→DATE_OF_BIRTH`、`IBAN→IBAN_CODE`、`IPV4/IPV6/IP→IP_ADDRESS`、`URL→URL`、`AGE→AGE`。
- L230-233：`CHUNK_OVERLAP_SIZE: 40`、`CHUNK_SIZE: 600`、`ID_SCORE_MULTIPLIER: 0.4`、`ID_ENTITY_NAME: "ID"`。
- **键名不一致**：`transformers_recognizer.py` L114 读取的是 `ID_SCORE_REDUCTION`（默认 0.5），不读取 `ID_SCORE_MULTIPLIER`；因此这里的 0.4 对 ID 类实体分数不生效，实际按 0.5 缩放（见第 17、18 节）。
- `DEFAULT_MODEL` 是模块级 `Model` 对象：服务层 `_configure_model` 会原地改它的 `path`/`onnx_path`/`onnx_subfolder`/`kwargs`/`pipeline_kwargs`，从而同时影响 Anonymize 与 Sensitive（05 注释第 14、15 节）。
- 同文件后续还定义了 `MDEBERTA_AI4PRIVACY_v2_CONF` 等其他 NER 配置（L236 起，未节选），供调用方通过 `recognizer_conf` 选用；它们同样共享 `ID_SCORE_MULTIPLIER` 命名，存在相同键名问题。

## 未覆盖范围与复验方法

未覆盖：`anonymize.py` L211-228 的 `_merge_entities_with_whitespace_between`（第 8 节注释概述，未单列节选）与 L204-209 的 `__is_result_conflicted_with_other_elements`；`anonymize_helpers/__init__.py` 的再导出清单；`predefined_recognizers/` 下 6 个文件（`phone_recognizer.py`、`zh/__init__.py`、`zh/crypto_recognizer.py`、`zh/custom_pattern_recognizer.py`、`zh/email_recognizer.py`、`zh/ip_recognizer.py`）均未节选；`regex_patterns.py` L66-98 的 URL_RE、L125-193 的其余正则组与 L196-216 的 `get_regex_patterns`（负责把 name 转大写、补默认值）；`ner_mapping.py` L1-172 与 L236-362 的其余 NER 配置（BERT_BASE_NER_CONF、MDEBERTA_AI4PRIVACY_v2_CONF、DISTILBERT、BERT_ZH、BERT_LARGE、DEBERTA_LAKSHYAKH93 等）；`transformers_recognizer.py` L1-86 的类定义/类型转换与 L251-316 的 `_convert_to_recognizer_result`、`build_transformers_explanation`、`__check_label_transformer`；`faker.py` 的固定种子行为与 `IT_IDENTITY_CARD` 返回函数对象的缺陷均为静态阅读结论，未执行验证；`Vault` 的多请求并发交互见 01 注释第 17 节与 05 注释第 6 节。以上均可在[上游原文/README.md](../上游原文/README.md)对应文件直接查阅。

复验方法：在 `上游原文/` 目录下按 `SHA256SUMS.txt` 逐项核对归档文件哈希（例如 `sha256sum -c SHA256SUMS.txt`，或使用 Python `hashlib.sha256` 逐行比对）；打开 `上游原文/LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize.py`、`llm_guard/output_scanners/deanonymize.py`、`llm_guard/output_scanners/sensitive.py` 与 `llm_guard/input_scanners/anonymize_helpers/` 下的 `analyzer.py`、`transformers_recognizer.py`、`regex_patterns.py`、`faker.py`、`ner_mapping.py`，按各节标注的行号范围逐行对照代码块；如怀疑行号漂移，可核对克隆目录 `git -C <克隆目录> rev-parse HEAD` 是否为 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`。未运行任何 Python 代码或测试。
