# 02 分析管线：上下文增强、NLP 引擎与 NER 识别器

本注释对应主文第 6～8 章，覆盖 `AnalyzerEngine` 的构造与 `analyze` 主流程、分数阈值解析、allow list 移除、决策解释字段、`LemmaContextAwareEnhancer` 的上下文加分、`NlpEngineProvider` 与 spaCy/Transformers 引擎加载、NER 标签映射与分数缩放、Hugging Face NER 识别器的分块推理，以及 `BaseTextChunker`/`TokenizerBasedTextChunker` 和 `BatchAnalyzerEngine`。

所有节选均为固定提交 `211afc337241aee8bf495f282e83ef639a5d015f` 的逐行原文，行号相对 `上游原文/Presidio-2.2.366/`。本文为静态阅读，未加载模型、未执行分析或分块。

## 1. 正则超时环境变量

节选 `analyzer_engine.py:30:55`：

```python
logger = logging.getLogger("presidio-analyzer")

REGEX_TIMEOUT_SECONDS = int(os.environ.get("REGEX_TIMEOUT_SECONDS", 60))


class AnalyzerEngine:
    """
    Entry point for Presidio Analyzer.

    Orchestrating the detection of PII entities and all related logic.

    :param registry: instance of type RecognizerRegistry
    :param nlp_engine: instance of type NlpEngine
    (for example SpacyNlpEngine)
    :param app_tracer: instance of type AppTracer, used to trace the logic
    used during each request for interpretability reasons.
    :param log_decision_process: bool,
    defines whether the decision process within the analyzer should be logged or not.
    :param default_score_threshold: Minimum confidence value
    for detected entities to be returned
    :param supported_languages: List of possible languages this engine could be run on.
    Used for loading the right NLP models and recognizers for these languages.
    :param context_aware_enhancer: instance of type ContextAwareEnhancer for enhancing
    confidence score based on context words, (LemmaContextAwareEnhancer will be created
    by default if None passed)
    """
```

- `REGEX_TIMEOUT_SECONDS` 从环境变量读取（默认 60 秒），在模块导入时求值一次；之后进程内环境变量变化不会自动生效，除非重新导入模块。
- 该常量被 `PatternRecognizer` 与部分预定义识别器导入使用；将超时设得过大或过小分别影响慢正则的等待时间与漏检概率。

## 2. `AnalyzerEngine.__init__`：默认装配与语言一致性

节选 `analyzer_engine.py:57:132`：

```python
    def __init__(
        self,
        registry: RecognizerRegistry = None,
        nlp_engine: NlpEngine = None,
        app_tracer: AppTracer = None,
        log_decision_process: bool = False,
        default_score_threshold: float = 0,
        supported_languages: List[str] = None,
        context_aware_enhancer: Optional[ContextAwareEnhancer] = None,
    ):
        if not supported_languages:
            supported_languages = ["en"]

        if not nlp_engine:
            logger.info("nlp_engine not provided, creating default.")
            provider = NlpEngineProvider()
            nlp_engine = provider.create_engine()

        if not app_tracer:
            app_tracer = AppTracer()
        self.app_tracer = app_tracer

        self.supported_languages = supported_languages

        self.nlp_engine = nlp_engine
        if not self.nlp_engine.is_loaded():
            self.nlp_engine.load()

        if not registry:
            logger.info("registry not provided, creating default.")
            provider = RecognizerRegistryProvider(
                registry_configuration={"supported_languages": self.supported_languages}
            )
            registry = provider.create_recognizer_registry()
            registry.add_nlp_recognizer(nlp_engine=self.nlp_engine)
        else:
            if Counter(registry.supported_languages) != Counter(
                self.supported_languages
            ):
                raise ValueError(
                    f"Misconfigured engine, supported languages have to be consistent"
                    f"registry.supported_languages: {registry.supported_languages}, "
                    f"analyzer_engine.supported_languages: {self.supported_languages}"
                )

        # added to support the previous interface
        if not registry.recognizers:
            registry.load_predefined_recognizers(
                nlp_engine=self.nlp_engine, languages=self.supported_languages
            )
        registry.validate_nlp_engine_compatibility(self.nlp_engine)

        self.registry = registry

        self.log_decision_process = log_decision_process
        self.default_score_threshold = default_score_threshold

        if isinstance(self.nlp_engine, NoOpNlpEngine) and isinstance(
            context_aware_enhancer, LemmaContextAwareEnhancer
        ):
            warnings.warn(
                "LemmaContextAwareEnhancer cannot use context words from the analyzed "
                "text with NoOpNlpEngine because no tokens or lemmas are produced. "
                "Only context passed explicitly to analyze() can be used.",
                UserWarning,
                stacklevel=2,
            )

        if not context_aware_enhancer:
            logger.debug(
                "context aware enhancer not provided, creating default"
                + " lemma based enhancer."
            )
            context_aware_enhancer = LemmaContextAwareEnhancer()

        self.context_aware_enhancer = context_aware_enhancer
```

- 构造器默认 `supported_languages=["en"]`；未传 `nlp_engine` 时调用 `NlpEngineProvider().create_engine()` 创建默认引擎，并在 `nlp_engine.is_loaded()` 为假时调用 `load()`。
- 未传 `registry` 时创建 `RecognizerRegistryProvider(registry_configuration={"supported_languages": ...})`，创建后再次调用 `registry.add_nlp_recognizer(...)`；外部传入 registry 时校验语言集合与 `supported_languages` 一致，不一致抛 `ValueError`。
- L107 起调用 `validate_nlp_engine_compatibility`；L114-123 在 NoOp 引擎配 `LemmaContextAwareEnhancer` 时记录 WARNING（因为没有词元可供上下文比对）。
- 默认上下文增强器为 `LemmaContextAwareEnhancer()`（L125-130），其默认参数见第 7 段。

## 3. `analyze` 主体：NLP、遍历识别器与结果后处理

节选 `analyzer_engine.py:233:297`：

```python
        all_fields = not entities

        recognizers = self.registry.get_recognizers(
            language=language,
            entities=entities,
            all_fields=all_fields,
            ad_hoc_recognizers=ad_hoc_recognizers,
        )

        if all_fields:
            # Since all_fields=True, list all entities by iterating
            # over all recognizers
            entities = self.get_supported_entities(language=language)

        # run the nlp pipeline over the given text, store the results in
        # a NlpArtifacts instance
        if not nlp_artifacts:
            nlp_artifacts = self.nlp_engine.process_text(text, language)

        if self.log_decision_process:
            self.app_tracer.trace(
                correlation_id, "nlp artifacts:" + nlp_artifacts.to_json()
            )

        results = []
        for recognizer in recognizers:
            # Lazy loading of the relevant recognizers
            if not recognizer.is_loaded:
                recognizer.load()
                recognizer.is_loaded = True

            # analyze using the current recognizer and append the results
            current_results = recognizer.analyze(
                text=text, entities=entities, nlp_artifacts=nlp_artifacts
            )
            if current_results:
                # add recognizer name to recognition metadata inside results
                # if not exists
                self.__add_recognizer_id_if_not_exists(current_results, recognizer)
                results.extend(current_results)

        results = self._enhance_using_context(
            text, results, nlp_artifacts, recognizers, context
        )

        if self.log_decision_process:
            self.app_tracer.trace(
                correlation_id,
                json.dumps([str(result.to_dict()) for result in results]),
            )

        # Filter low-score results before deduplication so recognizer-specific
        # thresholds do not get lost when duplicate spans collapse.
        results = self.__remove_low_scores(results, score_threshold, recognizers)
        results = EntityRecognizer.remove_duplicates(results)

        if allow_list:
            results = self._remove_allow_list(
                results, allow_list, text, regex_flags, allow_list_match
            )

        if not return_decision_process:
            results = self.__remove_decision_process(results)

        return results
```

- 通过 `registry.get_recognizers(language=..., entities=..., all_fields=..., ad_hoc_recognizers=...)` 取得本次要运行的识别器；若 `all_fields=True` 则先用 `get_supported_entities` 取实体全集。
- 调用 `nlp_engine.process_text(text, language)` 生成 `NlpArtifacts`；决策追踪开启时把 NLP 产物序列化写入 `app_tracer.trace`。
- 遍历识别器时延迟加载：`if not recognizer.is_loaded: recognizer.load()`；调用 `recognizer.analyze` 后调用 `__add_recognizer_id_if_not_exists` 补齐元数据。
- L274-276 先对全部结果执行 `_enhance_using_context`；L284-287 在去重前按阈值移除低分结果，再调用 `remove_duplicates`；L289-292 移除 `allow_list` 命中项；L294-295 在 `return_decision_process` 为假时清除决策过程字段。

## 4. 上下文增强编排：识别器自身逻辑优先

节选 `analyzer_engine.py:299:358`：

```python
    def _enhance_using_context(
        self,
        text: str,
        raw_results: List[RecognizerResult],
        nlp_artifacts: NlpArtifacts,
        recognizers: List[EntityRecognizer],
        context: Optional[List[str]] = None,
    ) -> List[RecognizerResult]:
        """
        Enhance confidence score using context words.

        :param text: The actual text that was analyzed
        :param raw_results: Recognizer results which didn't take
                            context into consideration
        :param nlp_artifacts: The nlp artifacts contains elements
                              such as lemmatized tokens for better
                              accuracy of the context enhancement process
        :param recognizers: the list of recognizers
        :param context: list of context words
        """
        results = []

        for recognizer in recognizers:
            recognizer_results = [
                r
                for r in raw_results
                if r.recognition_metadata[RecognizerResult.RECOGNIZER_IDENTIFIER_KEY]
                == recognizer.id
            ]
            other_recognizer_results = [
                r
                for r in raw_results
                if r.recognition_metadata[RecognizerResult.RECOGNIZER_IDENTIFIER_KEY]
                != recognizer.id
            ]

            # enhance score using context in recognizer level if implemented
            recognizer_results = recognizer.enhance_using_context(
                text=text,
                # each recognizer will get access to all recognizer results
                # to allow related entities contex enhancement
                raw_recognizer_results=recognizer_results,
                other_raw_recognizer_results=other_recognizer_results,
                nlp_artifacts=nlp_artifacts,
                context=context,
            )

            results.extend(recognizer_results)

        # Update results in case surrounding words or external context are relevant to
        # the context words.
        results = self.context_aware_enhancer.enhance_using_context(
            text=text,
            raw_results=results,
            nlp_artifacts=nlp_artifacts,
            recognizers=recognizers,
            context=context,
        )

        return results
```

- `_enhance_using_context` 先把结果按识别器 `id` 分组；只有该识别器声明了 `context` 且自身实现 `enhance_using_context` 时才调用其增强逻辑。
- 随后把全部结果交给全局 `context_aware_enhancer.enhance_using_context`（L350-356）；每个结果上已带 `is_score_enhanced_by_context` 元数据时，增强器会跳过它，避免重复加分。
- 文本传给增强器前经过 `analyzer_engine` 的上下文参数 `context`（显式上下文词列表）；若识别器 id 不在映射中则跳过该结果。

## 5. 阈值解析与低分过滤

节选 `analyzer_engine.py:360:420`：

```python
    def __remove_low_scores(
        self,
        results: List[RecognizerResult],
        score_threshold: Optional[float] = None,
        recognizers: Optional[List[EntityRecognizer]] = None,
    ) -> List[RecognizerResult]:
        """
        Remove results for which the confidence is lower than the threshold.

        :param results: List of RecognizerResult
        :param score_threshold: float value for minimum possible confidence
        :param recognizers: recognizers selected for this request
        :return: List[RecognizerResult]
        """
        if score_threshold is None:
            recognizers_by_id: Dict[str, Dict[str, float]] = {
                recognizer.id: recognizer.score_thresholds
                for recognizer in recognizers or []
            }
            return [
                result
                for result in results
                if result.score
                >= self.__get_result_score_threshold(result, recognizers_by_id)
            ]

        new_results = [result for result in results if result.score >= score_threshold]
        return new_results

    def __get_result_score_threshold(
        self,
        result: RecognizerResult,
        recognizers_by_id: Dict[str, Dict[str, float]],
    ) -> float:
        """Resolve the threshold to apply for a single recognizer result."""
        metadata = result.recognition_metadata or {}
        recognizer_id = metadata.get(RecognizerResult.RECOGNIZER_IDENTIFIER_KEY)
        if recognizer_id is None:
            logger.debug(
                "Recognizer identifier is missing; using the engine default "
                "score threshold"
            )
            return self.default_score_threshold
        recognizer_thresholds = recognizers_by_id.get(recognizer_id)
        if recognizer_thresholds is None:
            logger.debug(
                "Recognizer identifier %s did not match a selected recognizer; "
                "using the engine default score threshold",
                recognizer_id,
            )
            return self.default_score_threshold

        entity_threshold = recognizer_thresholds.get(result.entity_type)
        if entity_threshold is not None:
            return entity_threshold

        recognizer_default_threshold = recognizer_thresholds.get("default")
        if recognizer_default_threshold is not None:
            return recognizer_default_threshold

        return self.default_score_threshold
```

- `__remove_low_scores` 对每条结果确定阈值：若调用方显式传入 `score_threshold` 且非 `None`，统一使用该阈值（保留 `result.score >= score_threshold`）；否则逐识别器按其 `score_thresholds` 解析。
- `__get_result_score_threshold` 的优先级为：识别器级 `score_thresholds[entity_type]` → `score_thresholds["default"]` → 引擎 `default_score_threshold`。
- 过滤发生在去重之前，因此一个被阈值过滤掉的高分候选不会参与同类型包含去重；该顺序对边界分数结果有实际影响（静态观察）。

## 6. allow list 移除：正则超时与匹配模式

节选 `analyzer_engine.py:422:477`：

```python
    @staticmethod
    def _remove_allow_list(
        results: List[RecognizerResult],
        allow_list: List[str],
        text: str,
        regex_flags: Optional[int],
        allow_list_match: str,
    ) -> List[RecognizerResult]:
        """
        Remove results which are part of the allow list.

        :param results: List of RecognizerResult
        :param allow_list: list of allowed terms
        :param text: the text to analyze
        :param regex_flags: regex flags to be used for when allow_list_match is "regex"
        :param allow_list_match: How the allow_list
        should be interpreted; either as "exact" or as "regex"
        :return: List[RecognizerResult]
        """
        new_results = []
        if allow_list_match == "regex":
            allow_list = [term for term in allow_list if term]
            if not allow_list:
                return list(results)
            pattern = "|".join(allow_list)
            re_compiled = re.compile(pattern, flags=regex_flags)

            for result in results:
                word = text[result.start : result.end]

                # if the word is not specified to be allowed, keep in the PII entities
                try:
                    if not re_compiled.search(word, timeout=REGEX_TIMEOUT_SECONDS):
                        new_results.append(result)
                except TimeoutError:
                    logger.warning(
                        "Allow list regex timed out after %s seconds"
                        " (word length: %d), keeping result.",
                        REGEX_TIMEOUT_SECONDS,
                        len(word),
                        exc_info=True,
                    )
                    new_results.append(result)
        elif allow_list_match == "exact":
            for result in results:
                word = text[result.start : result.end]

                # if the word is not specified to be allowed, keep in the PII entities
                if word not in allow_list:
                    new_results.append(result)
        else:
            raise ValueError(
                "allow_list_match must either be set to 'exact' or 'regex'."
            )

        return new_results
```

- `allow_list_match` 默认 `exact`；此时只有当结果文本不在 `allow_list` 中才保留（`word not in allow_list`）。
- `regex` 模式将 allow list 各词用 `|` 拼接为一个正则并编译，再对每个结果文本调用 `search(word, timeout=REGEX_TIMEOUT_SECONDS)`；超时被捕获并记录 WARNING，此时结果被保留（不会因超时被误删）。
- 其它取值抛 `ValueError`；`regex` 模式下的词条未做 `re.escape`，allow list 可被当作正则表达式使用（属于调用方输入，静态观察）。

## 7. 识别器标识补全与决策过程清理

节选 `analyzer_engine.py:479:516`：

```python
    @staticmethod
    def __add_recognizer_id_if_not_exists(
        results: List[RecognizerResult], recognizer: EntityRecognizer
    ) -> None:
        """Ensure recognition metadata with recognizer id existence.

        Ensure recognizer result list contains recognizer id inside recognition
        metadata dictionary, and if not create it. recognizer_id is needed
        for context aware enhancement.

        :param results: List of RecognizerResult
        :param recognizer: Entity recognizer
        """
        for result in results:
            if not result.recognition_metadata:
                result.recognition_metadata = dict()
            if (
                RecognizerResult.RECOGNIZER_IDENTIFIER_KEY
                not in result.recognition_metadata
            ):
                result.recognition_metadata[
                    RecognizerResult.RECOGNIZER_IDENTIFIER_KEY
                ] = recognizer.id
            if RecognizerResult.RECOGNIZER_NAME_KEY not in result.recognition_metadata:
                result.recognition_metadata[RecognizerResult.RECOGNIZER_NAME_KEY] = (
                    recognizer.name
                )

    @staticmethod
    def __remove_decision_process(
        results: List[RecognizerResult],
    ) -> List[RecognizerResult]:
        """Remove decision process / analysis explanation from response."""

        for result in results:
            result.analysis_explanation = None

        return results
```

- `__add_recognizer_id_if_not_exists` 在结果的 `recognition_metadata` 缺少识别器名或标识时补入 `recognizer.name` 与 `recognizer.id`；已有值不覆盖。
- `__remove_decision_process` 反向遍历结果并调用 `result.analysis_explanation = None`；该函数按 `return_decision_process` 开关执行，因此默认响应不携带解释对象。
- 两份元数据（识别器名/标识与决策解释）分别影响后续 `AnonymizerEngine` 的识别器归属判断与日志审计能力。

## 8. 上下文增强器默认参数

节选 `lemma_context_aware_enhancer.py:35:54`：

```python
    def __init__(
        self,
        context_similarity_factor: float = 0.35,
        min_score_with_context_similarity: float = 0.4,
        context_prefix_count: int = 5,
        context_suffix_count: int = 0,
        context_matching_mode: str = "substring",
    ):
        super().__init__(
            context_similarity_factor=context_similarity_factor,
            min_score_with_context_similarity=min_score_with_context_similarity,
            context_prefix_count=context_prefix_count,
            context_suffix_count=context_suffix_count,
        )
        if context_matching_mode not in ["whole_word", "substring"]:
            raise ValueError(
                f"context_matching_mode must be one of: 'whole_word', 'substring'. "
                f"Got: {context_matching_mode}"
            )
        self.context_matching_mode = context_matching_mode
```

- 默认参数：`context_similarity_factor = 0.35`、`min_score_with_context_similarity = 0.4`、`context_prefix_count = 5`、`context_suffix_count = 0`、`context_matching_mode = "substring"`。
- 构造器校验匹配模式只能是 `substring` 或 `whole_word`，否则 `ValueError`；`context_suffix_count` 默认 0 意味着默认只向前看 5 个词，不看后面。

## 9. 上下文增强主逻辑与加分公式

节选 `lemma_context_aware_enhancer.py:56:161`：

```python
    def enhance_using_context(
        self,
        text: str,
        raw_results: List[RecognizerResult],
        nlp_artifacts: NlpArtifacts,
        recognizers: List[EntityRecognizer],
        context: Optional[List[str]] = None,
    ) -> List[RecognizerResult]:
        """
        Update results in case the lemmas of surrounding words or input context
        words are identical to the context words.

        Using the surrounding words of the actual word matches, look
        for specific strings that if found contribute to the score
        of the result, improving the confidence that the match is
        indeed of that PII entity type

        :param text: The actual text that was analyzed
        :param raw_results: Recognizer results which didn't take
                            context into consideration
        :param nlp_artifacts: The nlp artifacts contains elements
                              such as lemmatized tokens for better
                              accuracy of the context enhancement process
        :param recognizers: the list of recognizers
        :param context: list of context words
        """  # noqa: D205,D400

        # create a deep copy of the results object, so we can manipulate it
        results = copy.deepcopy(raw_results)

        # create recognizer context dictionary
        recognizers_dict = {recognizer.id: recognizer for recognizer in recognizers}

        # Create empty list in None or lowercase all context words in the list
        if not context:
            context = []
        else:
            context = [word.lower() for word in context]

        # Sanity
        if nlp_artifacts is None:
            logger.warning("NLP artifacts were not provided")
            return results

        for result in results:
            recognizer = None
            # get recognizer matching the result, if found.
            if (
                result.recognition_metadata
                and RecognizerResult.RECOGNIZER_IDENTIFIER_KEY
                in result.recognition_metadata.keys()
            ):
                recognizer = recognizers_dict.get(
                    result.recognition_metadata[
                        RecognizerResult.RECOGNIZER_IDENTIFIER_KEY
                    ]
                )

            if not recognizer:
                logger.debug(
                    "Recognizer name not found as part of the "
                    "recognition_metadata dict in the RecognizerResult. "
                )
                continue

            # skip recognizer result if the recognizer doesn't support
            # context enhancement
            if not recognizer.context:
                logger.debug(
                    "recognizer '%s' does not support context enhancement",
                    recognizer.name,
                )
                continue

            # skip context enhancement if already boosted by recognizer level
            if result.recognition_metadata.get(
                RecognizerResult.IS_SCORE_ENHANCED_BY_CONTEXT_KEY
            ):
                logger.debug("result score already boosted, skipping")
                continue

            # extract lemmatized context from the surrounding of the match
            word = text[result.start : result.end]

            surrounding_words = self._extract_surrounding_words(
                nlp_artifacts=nlp_artifacts, word=word, start=result.start
            )

            # combine other sources of context with surrounding words
            surrounding_words.extend(context)

            supportive_context_word = self._find_supportive_word_in_context(
                surrounding_words, recognizer.context, self.context_matching_mode
            )
            if supportive_context_word != "":
                result.score += self.context_similarity_factor
                result.score = max(result.score, self.min_score_with_context_similarity)
                result.score = min(result.score, ContextAwareEnhancer.MAX_SCORE)

                # Update the explainability object with context information
                # helped to improve the score
                result.analysis_explanation.set_supportive_context_word(
                    supportive_context_word
                )
                result.analysis_explanation.set_improved_score(result.score)
        return results
```

- 先 `copy.deepcopy(raw_results)` 避免原地改动调用方结果；按 `recognizer_identifier` 建立识别器映射；无识别器、无 `context` 或已标记增强的结果被跳过。
- 对每条结果，根据起点在 `nlp_artifacts.tokens_indices` 中定位词元下标；提取实体周围词与显式 `context` 拼接为上下文文本。
- 命中的支持词会写入说明对象（`set_supportive_context_word`）；分数改写为 `min(MAX_SCORE, max(min_score_with_context_similarity, score + context_similarity_factor))`，并标记 `is_score_enhanced_by_context=True`；L145-161 同步更新 `analysis_explanation` 的改进后分数。

## 10. 支持词匹配：子串与整词

节选 `lemma_context_aware_enhancer.py:163:220`：

```python
    @staticmethod
    def _find_supportive_word_in_context(
        context_list: List[str],
        recognizer_context_list: List[str],
        matching_mode: str = "substring",
    ) -> str:
        """
        Find words in the text which are relevant for context evaluation.

        A word is considered a supportive context word based on the matching mode:
        - "substring" (default): Substring match
          (e.g., 'card' matches 'creditcard', 'lic' matches 'duplicate')
        - "whole_word": Exact whole-word match (case-insensitive)
          (e.g., 'lic' matches 'lic' but not 'duplicate')

        :param context_list words before and after the matched entity within
               a specified window size
        :param recognizer_context_list a list of words considered as
                context keywords manually specified by the recognizer's author
        :param matching_mode: Matching mode ('whole_word' or 'substring').
               Defaults to 'substring'.
        """
        word = ""
        # If the context list is empty, no need to continue
        if context_list is None or recognizer_context_list is None:
            return word

        for predefined_context_word in recognizer_context_list:
            result = False

            if matching_mode == "substring":
                # Substring match (case-insensitive) - default behavior
                # for backward compatibility
                result = next(
                    (
                        True
                        for keyword in context_list
                        if predefined_context_word.lower() in keyword.lower()
                    ),
                    False,
                )
            elif matching_mode == "whole_word":
                # Exact whole-word match (case-insensitive)
                result = next(
                    (
                        True
                        for keyword in context_list
                        if predefined_context_word.lower() == keyword.lower()
                    ),
                    False,
                )

            if result:
                logger.debug("Found context keyword '%s'", predefined_context_word)
                word = predefined_context_word
                break

        return word
```

- `substring` 模式下只要上下文词（转小写）出现在上下文文本中即视为支持词；`whole_word` 模式构造带 `\b` 边界的正则逐词匹配。
- 多词上下文条目与单词语境都走同一循环；L207-220 返回第一个命中的支持词与命中的上下文文本。
- 因为默认 `substring` 且只取前缀 5 个词，上下文加分容易被包含相同子串的无关词触发，也可能被放在实体之后的上下文词绕过。

## 11. 定位词元失败时的行为

节选 `lemma_context_aware_enhancer.py:277:348`：

```python
    @staticmethod
    def _find_index_of_match_token(
        word: str,
        start: int,
        tokens,
        tokens_indices: List[int],
    ) -> int:
        found = False
        # we use the known start index of the original word to find the actual
        # token at that index, we are not checking for equivalence since the
        # token might be just a substring of that word (e.g. for phone number
        # 555-124564 the first token might be just '555' or for a match like '
        # rocket' the actual token will just be 'rocket' hence the misalignment
        # of indices)
        # Note: we are iterating over the original tokens (not the lemmatized)
        i = -1
        for i, token in enumerate(tokens, 0):
            # Either we found a token with the exact location, or
            # we take a token which its characters indices covers
            # the index we are looking for.
            if (tokens_indices[i] == start) or (start < tokens_indices[i] + len(token)):
                # found the interesting token, the one that around it
                # we take n words, we save the matching lemma
                found = True
                break

        if not found:
            raise ValueError(
                "Did not find word '" + word + "' "
                "in the list of tokens although it "
                "is expected to be found"
            )
        return i

    @staticmethod
    def _add_n_words(
        index: int,
        n_words: int,
        lemmas: List[str],
        lemmatized_filtered_keywords: List[str],
        is_backward: bool,
    ) -> List[str]:
        """
        Prepare a string of context words.

        Return a list of words which surrounds a lemma at a given index.
        The words will be collected only if exist in the filtered array

        :param index: index of the lemma that its surrounding words we want
        :param n_words: number of words to take
        :param lemmas: array of lemmas
        :param lemmatized_filtered_keywords: the array of filtered
               lemmas from the original sentence,
        :param is_backward: if true take the preceeding words, if false,
                            take the successing words
        """
        i = index
        context_words = []
        # The entity itself is no interest to us...however we want to
        # consider it anyway for cases were it is attached with no spaces
        # to an interesting context word, so we allow it and add 1 to
        # the number of collected words

        # collect at most n words (in lower case)
        remaining = n_words + 1
        while 0 <= i < len(lemmas) and remaining > 0:
            lower_lemma = lemmas[i].lower()
            if lower_lemma in lemmatized_filtered_keywords:
                context_words.append(lower_lemma)
                remaining -= 1
            i = i - 1 if is_backward else i + 1
        return context_words
```

- `_find_index_of_match_token` 在词元索引中查找与实体起点对应的词元，找不到时抛 `ValueError`；调用方 `enhance_using_context` 并未捕获该异常（静态观察），因此实体边界与词元边界错位时可能使整次 `analyze` 抛错（例如部分正则命中落在词元内部）。
- `_add_n_words` 从匹配词元向前/向后收集最多 `n` 个词，使用 `nlp_artifacts.is_stopword` 与 `is_punct` 过滤（经引擎的停用词/标点判断），并把实体本身包含在返回文本中。
- 该函数同时处理方向与空词元列表，L345-348 以 `" ".join(...)` 返回拼接后的窗口文本。

## 12. NLP 引擎 Provider：默认引擎顺序与可用性过滤

节选 `nlp_engine_provider.py:45:93`：

```python
        if nlp_engines is None:
            nlp_engines = (
                SpacyNlpEngine,
                StanzaNlpEngine,
                TransformersNlpEngine,
                SlimSpacyNlpEngine,
                NoOpNlpEngine,
            )

        self.nlp_engines = {
            engine.engine_name: engine for engine in nlp_engines if engine.is_available
        }
        logger.debug(
            f"Loaded these available nlp engines: {list(self.nlp_engines.keys())}"
        )

        if conf_file and nlp_configuration:
            raise ValueError(
                "Either conf_file or nlp_configuration should be provided, not both."
            )

        if nlp_configuration:
            ConfigurationValidator.validate_nlp_configuration(nlp_configuration)
            self.nlp_configuration = nlp_configuration

        if conf_file or conf_file == "":
            if conf_file == "":
                raise ValueError("conf_file is empty")
            ConfigurationValidator.validate_file_path(conf_file)
            self.nlp_configuration = self._read_nlp_conf(conf_file)

        if conf_file is None and nlp_configuration is None:
            conf_file = self._get_full_conf_path()
            logger.debug(f"Reading default conf file from {conf_file}")
            self.nlp_configuration = self._read_nlp_conf(conf_file)
            ConfigurationValidator.validate_nlp_configuration(self.nlp_configuration)

    @staticmethod
    def _read_nlp_conf(conf_file: Union[Path, str]) -> Dict:
        """Read NLP configuration from a YAML file."""
        with open(conf_file) as file:
            return yaml.safe_load(file)

    @staticmethod
    def _get_full_conf_path(
        default_conf_file: Union[Path, str] = "default.yaml",
    ) -> Path:
        """Return a Path to the default conf file."""
        return Path(Path(__file__).parent, "../conf", default_conf_file)
```

- 默认引擎候选顺序为 `SpacyNlpEngine`、`StanzaNlpEngine`、`TransformersNlpEngine`、`SlimSpacyNlpEngine`、`NoOpNlpEngine`；通过各类的 `is_available()` 过滤掉依赖未安装的引擎。
- 构造器要求 `conf_file` 与 `nlp_configuration` 互斥（否则 `ValueError`），并拒绝空字符串 `conf_file`；显式 conf_file 先经 `validate_file_path` 再读取。
- 两者均未提供时使用 `_get_full_conf_path()` 指向的包内 `../conf/default.yaml` 并校验配置；`_read_nlp_conf` 直接 `open` + `yaml.safe_load`，没有捕获读取或解析异常，错误会直接向调用方抛出（静态观察）。

## 13. 引擎创建：按名称查找与模型参数装配

节选 `nlp_engine_provider.py:95:133`：

```python
    def create_engine(self) -> NlpEngine:
        """Create an NLP engine instance."""
        # Configuration is already validated by Pydantic in __init__
        nlp_engine_name = self.nlp_configuration["nlp_engine_name"]
        if nlp_engine_name not in self.nlp_engines:
            raise ValueError(
                f"NLP engine '{nlp_engine_name}' is not available. "
                "Make sure you have all required packages installed"
            )

        nlp_engine_class = self.nlp_engines[nlp_engine_name]
        nlp_models = self.nlp_configuration["models"]

        if nlp_engine_name == NoOpNlpEngine.engine_name:
            engine = nlp_engine_class(models=nlp_models)
        elif nlp_engine_name == SlimSpacyNlpEngine.engine_name:
            generic_tokenizer = self.nlp_configuration.get("generic_tokenizer")
            engine = nlp_engine_class(
                models=nlp_models, generic_tokenizer=generic_tokenizer
            )
        else:
            ner_model_configuration = self.nlp_configuration.get(
                "ner_model_configuration"
            )
            if ner_model_configuration:
                ner_model_configuration = NerModelConfiguration.from_dict(
                    ner_model_configuration
                )

            engine = nlp_engine_class(
                models=nlp_models, ner_model_configuration=ner_model_configuration
            )

        engine.load()
        logger.info(
            f"Created NLP engine: {engine.engine_name}. "
            f"Loaded models: {list(engine.nlp.keys())}"
        )
        return engine
```

- `create_engine` 从配置的 `nlp_engine_name` 查找对应引擎类；未知名称或该引擎 `is_available()` 为假均抛 `ValueError`（提示可选引擎列表）。
- `NoOpNlpEngine` 与 `SlimSpacyNlpEngine` 直接传入 `models`；其它引擎通过 `NerModelConfiguration.from_dict` 构造模型配置；`engine.load()` 在返回前同步调用。
- 创建成功后记录 INFO 日志 “Created NLP engine: ...”；该日志与模型加载日志是进程侧可观测信号。

## 14. spaCy 引擎加载：GPU、自动下载与参数校验

节选 `spacy_nlp_engine.py:54:91`：

```python
    def _enable_gpu(self) -> None:
        """Enable GPU support for spaCy/transformers if available."""
        device = device_detector.get_device()
        if device != "cpu":
            try:
                spacy.require_gpu()
            except Exception as e:
                logger.warning(
                    f"Failed to enable GPU ({device}), falling back to CPU: {e}"
                )

    def load(self) -> None:
        """Load the spaCy NLP model."""
        logger.debug(f"Loading SpaCy models: {self.models}")

        self._enable_gpu()

        self.nlp = {}
        for model in self.models:
            self._validate_model_params(model)
            self._download_spacy_model_if_needed(model["model_name"])
            self.nlp[model["lang_code"]] = spacy.load(model["model_name"])

    @staticmethod
    def _download_spacy_model_if_needed(model_name: str) -> None:
        if not (spacy.util.is_package(model_name) or Path(model_name).exists()):
            logger.warning(f"Model {model_name} is not installed. Downloading...")
            spacy.cli.download(model_name)
            logger.info(f"Finished downloading model {model_name}")

    @staticmethod
    def _validate_model_params(model: Dict) -> None:
        if "lang_code" not in model:
            raise ValueError("lang_code is missing from model configuration")
        if "model_name" not in model:
            raise ValueError("model_name is missing from model configuration")
        if not isinstance(model["model_name"], str):
            raise ValueError("model_name must be a string")
```

- `engine_name = "spacy"`，`is_available` 取决于 `spacy` 是否可导入。
- L54-63 的 `_enable_gpu` 通过 `device_detector.get_device()` 选择设备，失败时 WARNING 并回退 CPU。
- L65-75 的 `load` 先校验参数，再调用 `_download_spacy_model_if_needed`，最后 `spacy.load`；后者在模型既不可 `spacy.util.is_package` 也不存在于路径时，记录 WARNING 并调用 `spacy.cli.download(model_name)`，即运行期可能发起网络下载（静态观察，未执行）。
- 模型名由配置提供（默认 `en_core_web_lg`）；下载行为为供应链与离线部署的观测点。

## 15. spaCy 批处理：as_tuples 与逐批管道

节选 `spacy_nlp_engine.py:127:173`：

```python
    def process_batch(
        self,
        texts: Union[List[str], List[Tuple[str, object]]],
        language: str,
        batch_size: int = 1,
        n_process: int = 1,
        as_tuples: bool = False,
    ) -> Generator[
        Union[Tuple[Any, NlpArtifacts, Any], Tuple[Any, NlpArtifacts]], Any, None
    ]:
        """Execute the NLP pipeline on a batch of texts using spacy pipe.

        :param texts: A list of texts to process. if as_tuples is set to True,
            texts should be a list of tuples (text, context).
        :param language: The language of the texts.
        :param batch_size: Default batch size for pipe and evaluate.
        :param n_process: Number of processors to process texts.
        :param as_tuples: If set to True, inputs should be a sequence of
            (text, context) tuples. Output will then be a sequence of
            (doc, context) tuples. Defaults to False.

        :return: A generator of tuples (text, NlpArtifacts, context) or
            (text, NlpArtifacts) depending on the value of as_tuples.
        """

        if not self.nlp:
            raise ValueError("NLP engine is not loaded. Consider calling .load()")

        if as_tuples:
            if not all(isinstance(item, tuple) and len(item) == 2 for item in texts):
                raise ValueError(
                    "When 'as_tuples' is True, "
                    "'texts' must be a list of tuples (text, context)."
                )
            texts = ((str(text), context) for text, context in texts)
        else:
            texts = (str(text) for text in texts)
        batch_output = self.nlp[language].pipe(
            texts, as_tuples=as_tuples, batch_size=batch_size, n_process=n_process
        )
        for output in batch_output:
            if as_tuples:
                doc, context = output
                yield doc.text, self._doc_to_nlp_artifact(doc, language), context
            else:
                doc = output
                yield doc.text, self._doc_to_nlp_artifact(doc, language)
```

- `process_batch` 根据 `as_tuples` 组装 `(text, context)` 输入，交给 `self.nlp.pipe(..., batch_size=..., n_process=...)`；返回 `(text, NlpArtifacts)` 或带上下文的三元组。
- 当 `as_tuples=True` 但输入不是二元组、或 `as_tuples=False` 却传入元组时，分别抛 `ValueError`；这条约束与 `BatchAnalyzerEngine` 传参格式相互依赖。
- `n_process > 1` 会把工作分发到多个 spaCy 进程，放大内存占用；批大小与进程数由 `AnalyzerEngine` 服务层的环境变量控制（见 05 注释）。

## 16. 实体分数缩放与标签映射后处理

节选 `spacy_nlp_engine.py:230:290`：

```python
    def _get_scores_for_entities(self, doc: Doc) -> List[float]:
        """Extract scores for entities from the doc.

        Since spaCy does not provide confidence scores for entities by default,
        we use the default score from the ner model configuration.
        :param doc: SpaCy doc
        """

        entities = doc.ents
        scores = [self.ner_model_configuration.default_score] * len(entities)
        return scores

    def _get_updated_entities(
        self, entities: List[Span], scores: List[float]
    ) -> Tuple[List[Span], List[float]]:
        """
        Get an updated list of entities based on the ner model configuration.

        Remove entities that are in labels_to_ignore,
        update entity names based on model_to_presidio_entity_mapping

        :param entities: Entities that were extracted from a spaCy pipeline
        :param scores: Original confidence scores for the entities extracted
        :return: Tuple holding the entities and confidence scores
        """
        if len(entities) != len(scores):
            raise ValueError("Entities and scores must be the same length")

        new_entities = []
        new_scores = []

        mapping = self.ner_model_configuration.model_to_presidio_entity_mapping
        to_ignore = self.ner_model_configuration.labels_to_ignore
        for ent, score in zip(entities, scores):
            # Remove model labels in the ignore list
            if ent.label_ in to_ignore:
                continue

            # Update entity label based on mapping
            if ent.label_ in mapping:
                ent.label_ = mapping[ent.label_]
            else:
                logger.warning(
                    f"Entity {ent.label_} is not mapped to a Presidio entity, "
                    f"but keeping anyway. "
                    f"Add to `NerModelConfiguration.labels_to_ignore` to remove."
                )

            # Remove presidio entities in the ignore list
            if ent.label_ in to_ignore:
                continue

            new_entities.append(ent)

            # Update score if entity is in low score entity names
            if ent.label_ in self.ner_model_configuration.low_score_entity_names:
                score *= self.ner_model_configuration.low_confidence_score_multiplier

            new_scores.append(score)

        return new_entities, new_scores
```

- `_get_scores_for_entities` 默认对每个实体赋 `ner_model_configuration.default_score`（默认 0.85），不读取模型概率；因此 spaCy NER 结果分数是固定常量。
- `_get_updated_entities` 先过滤 `labels_to_ignore`；再按 `entity_mapping` 把模型标签映射为 Presidio 实体名，未映射标签记录 WARNING 并保留原名。
- L277-290 对 `low_score_entity_names` 命中的标签乘以 `low_confidence_score_multiplier`（默认 0.4），从而把某些 NER 标签（如默认配置中的 ORGANIZATION 等）自动降到低分，等待上下文加分或阈值过滤。

## 17. Transformers 引擎：spaCy + Hugging Face 管道

节选 `transformers_nlp_engine.py:57:96`：

```python
        if not models:
            models = [
                {
                    "lang_code": "en",
                    "model_name": {
                        "spacy": "en_core_web_sm",
                        "transformers": "obi/deid_roberta_i2b2",
                    },
                }
            ]
        super().__init__(models=models, ner_model_configuration=ner_model_configuration)
        self.entity_key = "bert-base-ner"

    def load(self) -> None:
        """Load the spaCy and transformers models."""

        logger.debug(f"Loading SpaCy and transformers models: {self.models}")

        super()._enable_gpu()

        self.nlp = {}

        for model in self.models:
            self._validate_model_params(model)
            spacy_model = model["model_name"]["spacy"]
            transformers_model = model["model_name"]["transformers"]
            self._download_spacy_model_if_needed(spacy_model)

            nlp = spacy.load(spacy_model, disable=["parser", "ner"])

            pipe_config = {
                "model": transformers_model,
                "stride": self.ner_model_configuration.stride,
                "alignment_mode": self.ner_model_configuration.alignment_mode,
                "aggregation_strategy": self.ner_model_configuration.aggregation_strategy,  # noqa: E501
                "spans_key": self.entity_key,
            }

            nlp.add_pipe(FACTORY_NAME, config=pipe_config)
            self.nlp[model["lang_code"]] = nlp
```

- `TransformersNlpEngine` 继承 `SpacyNlpEngine`，默认 `spacy_model = en_core_web_sm`、`model_name = obi/deid_roberta_i2b2`，`entity_key = "bert-base-ner"`。
- `load` 以 `spacy.load(spacy_model, disable=["parser", "ner"])` 加载基础语言模型，再 `nlp.add_pipe("presidio_hf_token_pipe", config={model, stride, alignment_mode, aggregation_strategy, spans_key})` 挂载自研的 Hugging Face token 管道。
- 注意 `disable=["ner"]` 会禁用 spaCy 自带 NER，因此结果只来自 Hugging Face 管道；L87-95 的配置键与 `NerModelConfiguration` 字段对应。

## 18. Transformers 引擎读取 spans 与分数

节选 `transformers_nlp_engine.py:113:133`：

```python
    def _get_entities(self, doc: Doc) -> List[Span]:
        """
        Extract entities out of a spaCy pipeline, depending on the type of pipeline.

        For the Hugging Face token pipe, this is doc.spans[key].
        :param doc: the output spaCy doc.
        :return: List of entities
        """

        return doc.spans[self.entity_key]

    def _get_scores_for_entities(self, doc: Doc) -> List[float]:
        """Extract scores for entities from the doc.

        While spaCy does not provide confidence scores,
        the Hugging Face token pipe adds confidence scores
        as SpanGroup attributes.
        :param doc: SpaCy doc
        """

        return [float(score) for score in doc.spans[self.entity_key].attrs["scores"]]
```

- `_get_entities` 从 `doc.spans[self.entity_key]` 取预测实体；`_get_scores_for_entities` 读取该 SpanGroup 的 `attrs["scores"]`。
- 当 spans 键不存在或分数数量与实体不一致时，静态代码路径会回退/抛错（具体取决于 `HuggingFaceTokenPipe` 是否写入 spans）；分数在 `HuggingFaceTokenPipe._add_predictions` 中由 pipeline 输出的 `score` 转 float 后逐个追加（见 01 与 `huggingface_token_pipe.py`）。
- 这与 spaCy 引擎的常量 0.85 不同：Transformers 引擎的每个实体分数来自模型输出。

## 19. `NerModelConfiguration` 默认值与模型标签映射

节选 `ner_model_configuration.py:8:76`：

```python
MODEL_TO_PRESIDIO_ENTITY_MAPPING = dict(
    PER="PERSON",
    PERSON="PERSON",
    LOC="LOCATION",
    LOCATION="LOCATION",
    GPE="LOCATION",
    ORG="ORGANIZATION",
    DATE="DATE_TIME",
    TIME="DATE_TIME",
    NORP="NRP",
    AGE="AGE",
    ID="ID",
    EMAIL="EMAIL",
    PATIENT="PERSON",
    STAFF="PERSON",
    HOSP="ORGANIZATION",
    PATORG="ORGANIZATION",
    PHONE="PHONE_NUMBER",
    HCW="PERSON",
    HOSPITAL="ORGANIZATION",
)

LOW_SCORE_ENTITY_NAMES = set()


class NerModelConfiguration(BaseModel):
    """NER model configuration using Pydantic validation.

    :param labels_to_ignore: List of labels to not return predictions for.
    :param aggregation_strategy:
    See https://huggingface.co/docs/transformers/main_classes/pipelines#transformers.TokenClassificationPipeline.aggregation_strategy
    :param stride:
    See https://huggingface.co/docs/transformers/main_classes/pipelines#transformers.TokenClassificationPipeline.stride
    :param alignment_mode: See https://spacy.io/api/doc#char_span
    :param default_score: Default confidence score if the model does not provide one.
    :param model_to_presidio_entity_mapping:
    Mapping between the NER model entities and Presidio entities.
    :param low_score_entity_names:
    Set of entity names that are likely to have low detection accuracy that should be adjusted.
    :param low_confidence_score_multiplier: A multiplier for the score given for low_score_entity_names.
    Multiplier to the score given for low_score_entity_names.
    """  # noqa: E501

    labels_to_ignore: Optional[Collection[str]] = Field(
        default_factory=list, description="List of labels to ignore"
    )
    aggregation_strategy: Optional[str] = Field(
        default="max", description="Token classification aggregation strategy"
    )
    stride: Optional[int] = Field(
        default=14, description="Stride for token classification"
    )
    alignment_mode: Optional[str] = Field(
        default="expand", description="Alignment mode for spaCy char spans"
    )
    default_score: Optional[float] = Field(
        default=0.85, ge=0.0, le=1.0, description="Default confidence score"
    )
    model_to_presidio_entity_mapping: Optional[Dict[str, str]] = Field(
        default_factory=lambda: MODEL_TO_PRESIDIO_ENTITY_MAPPING.copy(),
        description="Mapping between model entities and Presidio entities",
    )
    low_score_entity_names: Optional[Collection[str]] = Field(
        default_factory=lambda: LOW_SCORE_ENTITY_NAMES.copy(),
        description="Entity names with likely low detection accuracy",
    )
    low_confidence_score_multiplier: Optional[float] = Field(
        default=0.4, ge=0.0, description="Score multiplier for low confidence entities"
    )
```

- L8-28 的 `MODEL_TO_PRESIDIO_ENTITY_MAPPING` 汇总了 spaCy 与 Hugging Face 常见 NER 标签到 Presidio 实体的映射（例如 PER/PERSON → PERSON、GPE/LOC/LOCATION → LOCATION）。
- 默认字段包括：`labels_to_ignore=[]`、`aggregation_strategy="max"`、`stride=14`、`alignment_mode="expand"`、`default_score=0.85`、`default_entity_mapping`、`low_score_entity_names=set()`、`low_confidence_score_multiplier=0.4`。
- `labels_to_ignore`、`stride`、`alignment_mode`、`aggregation_strategy` 等参数直接影响模型输出如何被切分、对齐与过滤；模型配置可由 YAML 覆盖。

## 20. SpacyRecognizer 如何消费 NLP 产物

节选 `spacy_recognizer.py:98:133`：

```python
    def analyze(self, text: str, entities, nlp_artifacts=None):  # noqa: D102
        results = []
        if not nlp_artifacts:
            logger.warning("Skipping SpaCy, nlp artifacts not provided...")
            return results

        ner_entities = nlp_artifacts.entities
        ner_scores = nlp_artifacts.scores

        for ner_entity, ner_score in zip(ner_entities, ner_scores):
            if (
                ner_entity.label_ not in entities
                or ner_entity.label_ not in self.supported_entities
            ):
                logger.debug(
                    f"Skipping entity {ner_entity.label_} "
                    f"as it is not in the supported entities list"
                )
                continue

            textual_explanation = self.DEFAULT_EXPLANATION.format(ner_entity.label_)
            explanation = self.build_explanation(ner_score, textual_explanation)
            spacy_result = RecognizerResult(
                entity_type=ner_entity.label_,
                start=ner_entity.start_char,
                end=ner_entity.end_char,
                score=ner_score,
                analysis_explanation=explanation,
                recognition_metadata={
                    RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
                    RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                },
            )
            results.append(spacy_result)

        return results
```

- `analyze` 在没有 `nlp_artifacts` 时直接返回空列表；对 `nlp_artifacts.entities` 逐个检查标签是否在自身 `ENTITIES` 与请求的 `entities` 集合内。
- 命中时用 `nlp_artifacts.scores[index]` 作为分数（若 scores 缺失则默认 0.85），构造 `RecognizerResult` 并附带 `AnalysisExplanation`；`textual_explanation` 由 `build_spacy_explanation` 生成。
- 该类 `ner_strength = 0.85`（L41）与实际取分逻辑一致，用于在文档或默认配置中表达强度。

## 21. Hugging Face NER 识别器：标签映射与默认参数

节选 `huggingface_ner_recognizer.py:83:125`：

```python
    DEFAULT_LABEL_MAPPING = {
        # Standard NER labels (CoNLL format)
        "PER": "PERSON",
        "LOC": "LOCATION",
        "ORG": "ORGANIZATION",
        "MISC": "MISC",
        # Date/Time labels
        "DAT": "DATE_TIME",
        "DATE": "DATE_TIME",
        "TIME": "DATE_TIME",
        # Korean model labels (KoELECTRA, etc.)
        "PS": "PERSON",
        "LC": "LOCATION",
        "OG": "ORGANIZATION",
        "DT": "DATE_TIME",
        "TI": "DATE_TIME",
        # BERT-base-NER style labels (with B-/I- prefix stripped)
        "PERSON": "PERSON",
        "LOCATION": "LOCATION",
        "ORGANIZATION": "ORGANIZATION",
        "DATE_TIME": "DATE_TIME",
    }
    DEFAULT_HF_TASK = "token-classification"

    def __init__(
        self,
        supported_entities: Optional[List[str]] = None,
        name: str = "HuggingFaceNerRecognizer",
        supported_language: str = "en",
        version: str = "0.0.1",
        context: Optional[List[str]] = None,
        model_name: Optional[str] = None,
        label_mapping: Optional[Dict[str, str]] = None,
        threshold: float = 0.3,
        aggregation_strategy: str = "simple",
        chunk_overlap: int = 40,
        chunk_size: int = 400,
        device: Optional[Union[str, int]] = None,
        tokenizer_name: Optional[str] = None,
        text_chunker: Optional[BaseTextChunker] = None,
        label_prefixes: Optional[List[str]] = None,
        **kwargs,
    ):
```

- `DEFAULT_LABEL_MAPPING` 把 HF NER 的常见标签（PER、LOC、ORG、MISC 等）映射为 Presidio 实体名；`__init__` 默认 `threshold=0.3`、`aggregation_strategy="simple"`、`chunk_overlap=40`、`chunk_size=400`，任务类型为 `token-classification`。
- 支持 `model_name`、`tokenizer_name`、`device`、`text_chunker`、`label_mapping` 等覆盖；`chunk_size/chunk_overlap` 是字符级备用分块参数，当传入 tokenizer 分块器时由分块器接管。
- 该识别器在默认 `default_recognizers.yaml` 中 `enabled: false`（见 05 注释），需显式启用或通过配置实例化。

## 22. Hugging Face NER 识别器：依赖检查与模型加载

节选 `huggingface_ner_recognizer.py:254:308`：

```python
    def load(self) -> None:
        """Load the HuggingFace NER pipeline.

        This method handles:
        1. Hardware acceleration setup (CUDA validation and fallback)
        2. Lazy-loading of the heavyweight ML pipeline.

        :raises ValueError: If model_name is not set
        """
        if self.ner_pipeline is not None:
            return

        if not self.model_name:
            raise ValueError(
                "model_name must be set before calling load(). "
                "Pass it to __init__() or set it directly."
            )

        # Device validation and fallback
        device = self.device
        if device >= 0:
            if not torch.cuda.is_available():
                logger.warning("CUDA is not available. Falling back to CPU.")
                device = -1
            elif device >= torch.cuda.device_count():
                logger.warning(
                    "Device index %d out of range (count=%d). Falling back to CPU.",
                    device,
                    torch.cuda.device_count(),
                )
                device = -1

        logger.info(f"Loading HuggingFace model: {self.model_name}, device={device}")

        try:
            self.ner_pipeline = hf_pipeline(
                self.DEFAULT_HF_TASK,
                model=self.model_name,
                tokenizer=self.tokenizer_name,
                aggregation_strategy=self.aggregation_strategy,
                device=device,
            )
            logger.info(f"Successfully loaded {self.model_name}")
        except Exception:
            logger.exception(f"Failed to load model {self.model_name}")
            raise

        # Resolve deferred tokenizer chunker using the pipeline's tokenizer
        from presidio_analyzer.chunkers import TokenizerBasedTextChunker

        if (
            isinstance(self.text_chunker, TokenizerBasedTextChunker)
            and self.text_chunker.is_deferred
        ):
            self.text_chunker.resolve(self.ner_pipeline.tokenizer)
```

- L254-308 的 `load` 先解析设备：配置为 CUDA 但不可用或越界时记录 WARNING 并回退 CPU；随后通过 `hf_pipeline("token-classification", model=..., tokenizer=..., ...)` 加载 pipeline。
- 若 `text_chunker` 为延迟模式的 `TokenizerBasedTextChunker`，在加载模型后调用 `chunker.resolve(tokenizer)` 绑定实际 tokenizer（L301-308）。
- `__init__` 阶段缺少 `transformers`/`torch` 会抛 `ImportError`（L160-169）；未知 kwargs 仅记录 WARNING（L187-192）。模型权重来自 Hugging Face Hub（默认模型名见类定义），属外部供应链。

## 23. 分块推理与阈值过滤

节选 `huggingface_ner_recognizer.py:325:409`：

```python
    def _predict_chunk(self, chunk_text: str) -> List[RecognizerResult]:
        """Perform NER prediction on a single text chunk.

        This is a callback method used by the CharacterBasedTextChunker.

        :param chunk_text: The chunk of text to analyze.
        :return: List of RecognizerResult objects.
        """
        chunk_results = []
        # Run inference on the chunk
        try:
            preds = self.ner_pipeline(chunk_text)
        except Exception as e:
            logger.warning(f"NER prediction failed for chunk: {e}", exc_info=True)
            return []

        # Helper to process a single prediction dictionary
        def process_pred(pred: Dict[str, Any]) -> None:
            """Convert a single HuggingFace prediction dict to RecognizerResult."""
            raw_label = pred.get("entity_group") or pred.get("entity")
            if not raw_label:
                return

            model_label = self._normalize_label(raw_label)

            presidio_entity = self.label_mapping.get(model_label)
            if not presidio_entity:
                # If label is not mapped, use the model's label as is. This allows
                # discovering entities not explicitly defined in the mapping.
                presidio_entity = model_label

            raw_score = pred.get("score", 0.0)
            try:
                score = float(raw_score)
            except (TypeError, ValueError):
                logger.warning("Failed to convert score to float: %r", raw_score)
                return

            if score < self.threshold:
                return

            start = pred.get("start")
            end = pred.get("end")
            if start is None or end is None:
                return

            if raw_label == model_label:
                textual_explanation = (
                    f"Identified as {presidio_entity} by {self.model_name} "
                    f"(label: {raw_label})"
                )
            else:
                textual_explanation = (
                    f"Identified as {presidio_entity} by {self.model_name} "
                    f"(original label: {raw_label}, normalized: {model_label})"
                )

            explanation = AnalysisExplanation(
                recognizer=self.name,
                original_score=score,
                textual_explanation=textual_explanation,
            )

            chunk_results.append(
                RecognizerResult(
                    entity_type=presidio_entity,
                    start=start,
                    end=end,
                    score=score,
                    analysis_explanation=explanation,
                )
            )

        # Validate preds is a list before iterating
        if not isinstance(preds, list):
            logger.warning("Unexpected pipeline output type: %s", type(preds))
            return []

        for pred in preds:
            if isinstance(pred, dict):
                process_pred(pred)
            else:
                logger.warning("Unexpected prediction item type: %s", type(pred))

        return chunk_results
```

- `_predict_chunk` 调用 `self.pipeline(chunk)`，兼容结果键 `entity_group` 或 `entity`；经 `_normalize_label` 去除 `B-`/`I-`/`U-`/`L-` 前缀后按映射表改名，未映射标签保留原名。
- L391-394 对 `score < threshold` 的结果丢弃；pipeline 调用异常被捕获记录 WARNING 并返回空列表，因此单块推理失败不会中断整段文本的其他块。
- 分数来自模型输出而非固定常量，阈值默认 0.3 低于 `NerModelConfiguration.default_score` 的 0.85。

## 24. `analyze`：分块入口与请求实体过滤

节选 `huggingface_ner_recognizer.py:411:456`：

```python
    def analyze(
        self,
        text: str,
        entities: List[str],
        nlp_artifacts: Optional[NlpArtifacts] = None,
    ) -> List[RecognizerResult]:
        """Analyze text for NER entities using HuggingFace model.

        This method uses the CharacterBasedTextChunker to handle long texts
        and ignores nlp_artifacts (spaCy results) to bypass tokenizer alignment issues.

        :param text: The text to analyze
        :param entities: List of entity types to detect
        :param nlp_artifacts: Ignored (spaCy artifacts not used)
        :return: List of RecognizerResult with detected entities
        """
        if not text or not text.strip():
            return []

        # Defensive guard for entities input
        entities = entities or []

        if not self.ner_pipeline:
            self.load()

        # Use the standard predict_with_chunking method from BaseTextChunker
        # This handles chunking, processing, and duplicating/merging results
        results = self.text_chunker.predict_with_chunking(
            text=text,
            predict_func=self._predict_chunk,
        )

        # Filter policy:
        # 1. If an entity is requested, it is always kept.
        # 2. If it's a known 'supported' entity but NOT requested, it is filtered out.
        # 3. If it's an unmapped/unexpected entity, it is kept for Discovery.
        if entities:
            requested = set(entities)
            supported = set(self.supported_entities)
            results = [
                r
                for r in results
                if (r.entity_type in requested) or (r.entity_type not in supported)
            ]

        return results
```

- 空文本直接返回空列表；pipeline 尚未加载时先调用 `self.load()`（延迟加载）；再调用 `self.text_chunker.predict_with_chunking(text, self._predict_chunk)` 获取带全局偏移的预测。
- L428-441 处理 `entities` 参数：若映射后的实体在请求集合内则保留；对于“未映射实体”（即没有出现在映射表里、保留了原标签的结果）会无条件保留，属于静态观察到的过滤宽松点。
- 结果追加识别器名与标识元数据后返回，供 `AnalyzerEngine` 后续做阈值、上下文与去重处理。

## 25. 分块去重与边界修补

节选 `base_chunker.py:131:219`：

```python
    def deduplicate_overlapping_entities(
        self,
        predictions: List["RecognizerResult"],
        overlap_threshold: float = 0.5,
        at_chunk_edge: Optional[List[Tuple[bool, bool]]] = None,
    ) -> List["RecognizerResult"]:
        """Remove duplicate entities from overlapping chunks.

        The highest-scoring prediction is kept, unless it touches an inner
        chunk edge and its only duplicate contains it and extends past that
        edge without touching an edge on the same side. The overlap guarantees
        the neighbouring chunk saw that entity whole, so its prediction is
        kept instead of the possibly partial one.

        :param predictions: List of RecognizerResult objects
        :param overlap_threshold: Overlap ratio threshold to consider duplicates
            (default: 0.5)
        :param at_chunk_edge: Optional list, parallel to predictions, of
            (start_at_edge, end_at_edge) flags marking predictions that touch
            an inner chunk edge (default: none do)
        :return: Deduplicated list of RecognizerResult sorted by position
        """
        if not predictions:
            return predictions
        if at_chunk_edge is None:
            at_chunk_edge = [(False, False)] * len(predictions)

        def is_duplicate(pred: "RecognizerResult", kept: "RecognizerResult") -> bool:
            # Check if same entity type and overlapping positions
            if pred.entity_type != kept.entity_type:
                return False
            overlap_start = max(pred.start, kept.start)
            overlap_end = min(pred.end, kept.end)
            if overlap_start >= overlap_end:
                return False

            # Calculate overlap ratio
            overlap_len = overlap_end - overlap_start
            pred_len = pred.end - pred.start
            kept_len = kept.end - kept.start
            if pred_len <= 0 or kept_len <= 0:
                return False

            # Check if overlap exceeds threshold
            return overlap_len / min(pred_len, kept_len) > overlap_threshold

        def completes_cut(
            pred: "RecognizerResult",
            pred_edge: Tuple[bool, bool],
            kept: "RecognizerResult",
            kept_edge: Tuple[bool, bool],
        ) -> bool:
            # pred must contain kept and extend past a side where kept is cut
            if pred.start > kept.start or pred.end < kept.end:
                return False
            extends_start = (
                kept_edge[0] and not pred_edge[0] and pred.start < kept.start
            )
            extends_end = kept_edge[1] and not pred_edge[1] and pred.end > kept.end
            return extends_start or extends_end

        # Sort by score descending to keep highest scoring entities
        order = sorted(
            range(len(predictions)), key=lambda i: predictions[i].score, reverse=True
        )
        unique = []
        unique_at_edge = []

        for idx in order:
            pred = predictions[idx]
            duplicates = [
                i for i, kept in enumerate(unique) if is_duplicate(pred, kept)
            ]
            if not duplicates:
                unique.append(pred)
                unique_at_edge.append(at_chunk_edge[idx])
            elif len(duplicates) == 1 and completes_cut(
                pred,
                at_chunk_edge[idx],
                unique[duplicates[0]],
                unique_at_edge[duplicates[0]],
            ):
                # The kept result may be cut by a chunk edge, prefer the
                # prediction from the chunk that saw the entity whole
                unique[duplicates[0]] = pred
                unique_at_edge[duplicates[0]] = at_chunk_edge[idx]

        # Sort by position for consistent output
        return sorted(unique, key=lambda p: p.start)
```

- `deduplicate_overlapping_entities` 以 `overlap_threshold=0.5` 判断重复：仅比较同实体类型，交集长度除以较短结果长度大于阈值才算重复。
- L192-216 先按分数降序处理候选；若候选与已保留结果重复，且候选完整包含被切边界的已保留结果并延伸过该边界，则用候选替换已保留结果（优先保留“未被切边”的完整实体）。
- 该方法还结合 `_process_chunks_marking_edges` 为每个预测标记是否贴住内部块边界；最后由 L218-219 按起点排序返回。分块边界处的截断因此有专门修补，但未必覆盖所有跨块实体（静态观察）。

## 26. tokenizer 分块的滑动窗口

节选 `tokenizer_based_text_chunker.py:139:202`：

```python
    def chunk(self, text: str) -> List[TextChunk]:
        """Split text into token-aligned chunks with character offset tracking.

        :param text: The input text to chunk.
        :return: List of TextChunk objects with text and position information.
        :raises RuntimeError: If tokenizer has not been resolved yet.
        """
        if self.tokenizer is None:
            raise RuntimeError(
                "TokenizerBasedTextChunker has no tokenizer. "
                "Either pass one at init or call resolve(tokenizer) first."
            )
        if not text:
            return []

        encoding = self.tokenizer(
            text,
            return_offsets_mapping=True,
            add_special_tokens=False,
            truncation=False,
        )

        offsets = encoding.get("offset_mapping")
        if offsets is None:
            raise ValueError(
                "Tokenizer did not return offset_mapping. "
                "TokenizerBasedTextChunker requires a fast tokenizer "
                "(one that supports return_offsets_mapping)."
            )
        num_tokens = len(offsets)

        logger.debug(
            "Chunking text: length=%d chars, %d tokens, max_tokens=%d, overlap=%d",
            len(text),
            num_tokens,
            self.max_tokens,
            self.overlap_tokens,
        )

        if num_tokens <= self.max_tokens:
            return [TextChunk(text=text, start=0, end=len(text))]

        chunks = []
        step = self.max_tokens - self.overlap_tokens
        start_token = 0

        while start_token < num_tokens:
            end_token = min(start_token + self.max_tokens, num_tokens)

            char_start = offsets[start_token][0]
            char_end = offsets[end_token - 1][1]

            chunks.append(
                TextChunk(
                    text=text[char_start:char_end], start=char_start, end=char_end
                )
            )

            if end_token >= num_tokens:
                break
            start_token += step

        logger.debug("Created %d chunks from text", len(chunks))
        return chunks
```

- `chunk` 要求 tokenizer 已解析；使用 `return_offsets_mapping=True, add_special_tokens=False, truncation=False` 获取 token 偏移。
- 若 token 数不超过 `max_tokens`，返回覆盖整段文本的单个块；否则以 `step = max_tokens - overlap_tokens` 滑动窗口，将 token 范围换算为字符范围（起始字符取首 token 起点，结束字符取末 token 终点）。
- 默认 `max_tokens` 在初始化时由 tokenizer 的 `model_max_length` 扣除特殊 token 数量自动推导，并在 `overlap_tokens >= max_tokens` 时强制收敛；`max_tokens` 超过一百万时回退 512。

## 27. 批量分析：与 NLP 批处理联动

节选 `batch_analyzer_engine.py:26:66`：

```python
    def analyze_iterator(
        self,
        texts: Iterable[Union[str, bool, float, int]],
        language: str,
        batch_size: int = 1,
        n_process: int = 1,
        **kwargs,
    ) -> List[List[RecognizerResult]]:
        """
        Analyze an iterable of strings.

        :param texts: An list containing strings to be analyzed.
        :param language: Input language
        :param batch_size: Batch size to process in a single iteration
        :param n_process: Number of processors to use. Defaults to `1`
        :param kwargs: Additional parameters for the `AnalyzerEngine.analyze` method.
        (default value depends on the nlp engine implementation)
        """

        # validate types
        texts = self._validate_types(texts)

        # Process the texts as batch for improved performance
        nlp_artifacts_batch: Iterator[Tuple[str, NlpArtifacts]] = (
            self.analyzer_engine.nlp_engine.process_batch(
                texts=texts,
                language=language,
                batch_size=batch_size,
                n_process=n_process,
            )
        )

        list_results = []
        for text, nlp_artifacts in nlp_artifacts_batch:
            results = self.analyzer_engine.analyze(
                text=str(text), nlp_artifacts=nlp_artifacts, language=language, **kwargs
            )

            list_results.append(results)

        return list_results
```

- `analyze_iterator` 复用 `nlp_engine.process_batch(texts, language, batch_size, n_process, as_tuples=...)`，逐批产出 `(text, artifacts)`，再对每项调用 `self.engine.analyze(..., nlp_artifacts=artifacts)`，避免重复做 NLP 预处理。
- 当 `batch_size` 或 `n_process` 小于 1 时抛 `ValueError`；`n_process` 仅在底层引擎支持时生效（spaCy 的 `pipe`）。
- 该方法按输入顺序逐个产出结果，便于流式写入；具体异常会沿生成器传播到调用方。

## 28. 字典递归分析

节选 `batch_analyzer_engine.py:68:139`：

```python
    def analyze_dict(
        self,
        input_dict: Dict[str, Union[Any, Iterable[Any]]],
        language: str,
        keys_to_skip: Optional[List[str]] = None,
        batch_size: int = 1,
        n_process: int = 1,
        **kwargs,
    ) -> Iterator[DictAnalyzerResult]:
        """
        Analyze a dictionary of keys (strings) and values/iterable of values.

        Non-string values are returned as is.

        :param input_dict: The input dictionary for analysis
        :param language: Input language
        :param keys_to_skip: Keys to ignore during analysis
        :param batch_size: Batch size to process in a single iteration
        :param n_process: Number of processors to use. Defaults to `1`

        :param kwargs: Additional keyword arguments
        for the `AnalyzerEngine.analyze` method.
        Use this to pass arguments to the analyze method,
        such as `ad_hoc_recognizers`, `context`, `return_decision_process`.
        See `AnalyzerEngine.analyze` for the full list.
        """

        context = []
        if "context" in kwargs:
            context = kwargs["context"]
            del kwargs["context"]

        if not keys_to_skip:
            keys_to_skip = []

        for key, value in input_dict.items():
            if not value or key in keys_to_skip:
                yield DictAnalyzerResult(key=key, value=value, recognizer_results=[])
                continue  # skip this key as requested

            # Add the key as an additional context
            specific_context = context[:]
            specific_context.append(key)

            if type(value) in (str, int, bool, float):
                results: List[RecognizerResult] = self.analyzer_engine.analyze(
                    text=str(value), language=language, context=[key], **kwargs
                )
            elif isinstance(value, dict):
                new_keys_to_skip = self._get_nested_keys_to_skip(key, keys_to_skip)
                results = self.analyze_dict(
                    input_dict=value,
                    language=language,
                    context=specific_context,
                    keys_to_skip=new_keys_to_skip,
                    **kwargs,
                )
            elif isinstance(value, Iterable):
                # Recursively iterate nested dicts

                results: List[List[RecognizerResult]] = self.analyze_iterator(
                    texts=value,
                    language=language,
                    context=specific_context,
                    n_process=n_process,
                    batch_size=batch_size,
                    **kwargs,
                )
            else:
                raise ValueError(f"type {type(value)} is unsupported.")

            yield DictAnalyzerResult(key=key, value=value, recognizer_results=results)
```

- `analyze_dict` 对空值或被列入跳过键的键产出空列表；对 `str/int/bool/float` 直接调用 `analyze(text=str(value), context=[key])`，把字典键名作为显式上下文词传入。
- `dict` 递归分析；其它 `Iterable`（列表、元组等）调用 `analyze_iterator` 并带上上下文；非受支持类型抛 `ValueError`。`_validate_types` 只接受基本类型，避免把任意对象 `str()` 化引入意外。
- 该键名即上下文的策略是结构化脱敏（见 04 注释）之外的默认行为，可能让字段名直接触发上下文加分；同时原值与键名会进入日志（若开启决策追踪）。
