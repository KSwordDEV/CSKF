# 04 结构化脱敏与镜像脱敏：列级策略、OCR 与框选映射

本注释对应主文第 12～13 章，覆盖 `presidio-structured` 的 `StructuredEngine`、`PandasAnalysisBuilder`/`JsonAnalysisBuilder` 的列级实体判定策略、`DataProcessorBase` 与 `PandasDataProcessor`/`JsonDataProcessor` 的原地脱敏，以及 `presidio-image-redactor` 的 `ImageAnalyzerEngine`（预处理、OCR 阈值、框选映射、缩放）、`ImageRedactorEngine` 涂黑、`BboxProcessor` 匹配与 OCR 适配。

所有节选均为固定提交 `211afc337241aee8bf495f282e83ef639a5d015f` 的逐行原文，行号相对 `上游原文/Presidio-2.2.366/`。DICOM 两个引擎文件与 `DocumentIntelligenceOCR` 未归档，本文仅在末尾登记；本文为静态阅读，未运行 pandas、OCR、图像处理或任何服务。

## 1. `StructuredEngine`：默认处理器与默认运算符补全

节选 `structured_engine.py:13:68`：

```python
DEFAULT = "replace"


class StructuredEngine:
    """Class to implement methods for anonymizing tabular data."""

    def __init__(self, data_processor: Optional[DataProcessorBase] = None) -> None:
        """
        Initialize the class with a data processor.

        :param data_processor: Instance of DataProcessorBase.
        """
        if data_processor is None:
            self.data_processor = PandasDataProcessor()
        else:
            self.data_processor = data_processor

        self.logger = logging.getLogger("presidio-structured")

    def anonymize(
        self,
        data: Union[Dict, DataFrame],
        structured_analysis: StructuredAnalysis,
        operators: Union[Dict[str, OperatorConfig], None] = None,
    ) -> Union[Dict, DataFrame]:
        """
        Anonymize the given data using the given configuration.

        :param data: input data as dictionary or pandas DataFrame.
        :param structured_analysis: structured analysis configuration.
        :param operators: a dictionary of operator configurations, optional.
        :return: Anonymized dictionary or DataFrame.
        """
        self.logger.debug("Starting anonymization")
        operators = self.__check_or_add_default_operator(operators)

        return self.data_processor.operate(data, structured_analysis, operators)

    def __check_or_add_default_operator(
        self, operators: Union[Dict[str, OperatorConfig], None]
    ) -> Dict[str, OperatorConfig]:
        """
        Check if the provided operators dictionary has a default operator. If not, add a default operator.

        :param operators: dictionary of operator configurations.
        :return: operators dictionary with the default operator added \
            if it was not initially present.
        """  # noqa: E501
        default_operator = OperatorConfig(DEFAULT)
        if not operators:
            self.logger.debug("No operators provided, using default operator")
            return {"DEFAULT": default_operator}
        if not operators.get("DEFAULT"):
            self.logger.debug("No default operator provided, using default operator")
            operators["DEFAULT"] = default_operator
        return operators
```

- `DEFAULT = "replace"`；构造器未指定 `data_processor` 时使用 `PandasDataProcessor()`（L25-28）。
- `anonymize(data, analysis, operators=None)` 先 `__check_or_add_default_operator` 保证映射中存在 `DEFAULT` 运算符（缺省 `replace`），再委托 `data_processor.operate(data, analysis, operators)`。
- 该引擎不直接做识别，只按 `StructuredAnalysis.entity_mapping` 把“字段路径 → 实体类型”交给数据处理器；识别完全由分析构建器完成。

## 2. JSON 分析构建器与未调用的低分过滤

节选 `analysis_builder.py:66:119`：

```python
    def _remove_low_scores(
        self,
        key_recognizer_result_map: Dict[str, RecognizerResult],
        score_threshold: Optional[float] = None,
    ) -> Dict[str, RecognizerResult]:
        """
        Remove results for which the confidence is lower than the threshold.

        :param results: Dict of column names to RecognizerResult
        :param score_threshold: float value for minimum possible confidence
        :return: List[RecognizerResult]
        """
        if score_threshold is None:
            score_threshold = self.analyzer.default_score_threshold

        new_key_recognizer_result_map = {}
        for column, result in key_recognizer_result_map.items():
            if result.score >= score_threshold:
                new_key_recognizer_result_map[column] = result

        return new_key_recognizer_result_map


class JsonAnalysisBuilder(AnalysisBuilder):
    """Concrete configuration generator for JSON data."""

    def generate_analysis(
        self,
        data: Dict,
        language: str = "en",
    ) -> StructuredAnalysis:
        """
        Generate a configuration from the given JSON data.

        :param data: The input JSON data.
        :return: The generated configuration.
        """
        logger.debug("Starting JSON BatchAnalyzer analysis")
        analyzer_results = self.batch_analyzer.analyze_dict(
            input_dict=data,
            language=language,
            n_process=self.n_process,
            batch_size=self.batch_size
        )

        key_recognizer_result_map = self._generate_analysis_from_results_json(
            analyzer_results
        )

        key_entity_map = {
            key: result.entity_type for key, result in key_recognizer_result_map.items()
        }

        return StructuredAnalysis(entity_mapping=key_entity_map)
```

- `_remove_low_scores` 按阈值过滤列表，但在本文件后续代码中没有调用点（静态观察），属于遗留或未接线的辅助方法。
- `JsonAnalysisBuilder.generate_analysis` 构造 `BatchAnalyzerEngine` 并调用 `analyze_dict(data, language=..., score_threshold=...)`；返回的每个 `DictAnalyzerResult` 进入 `_generate_analysis_from_results_json`。
- 最终生成 `StructuredAnalysis(entity_mapping=...)`；`AnalysisBuilder` 基类同时提供 `engine` 与 `batch_analyzer` 字段（L25-49）。

## 3. JSON 分析映射：每个键只取第一条结果

节选 `analysis_builder.py:121:156`：

```python
    def _generate_analysis_from_results_json(
        self, analyzer_results: Iterator[DictAnalyzerResult], prefix: str = ""
    ) -> Dict[str, RecognizerResult]:
        """
        Generate a configuration from the given analyzer results. Always uses the first recognizer result if there are more than one.

        :param analyzer_results: The analyzer results.
        :param prefix: The prefix for the configuration keys.
        :return: The generated configuration.
        """  # noqa: E501
        key_recognizer_result_map = {}

        if not isinstance(analyzer_results, Iterable):
            logger.debug(
                "No analyzer results found, returning empty StructuredAnalysis"
            )
            return key_recognizer_result_map

        for result in analyzer_results:
            current_key = prefix + result.key

            if isinstance(result.value, dict) and isinstance(
                result.recognizer_results, Iterator
            ):
                nested_mappings = self._generate_analysis_from_results_json(
                    result.recognizer_results, prefix=current_key + "."
                )
                key_recognizer_result_map.update(nested_mappings)
            first_recognizer_result = next(iter(result.recognizer_results), None)
            if isinstance(first_recognizer_result, RecognizerResult):
                logger.debug(
                    f"Found result with entity {first_recognizer_result.entity_type} \
                        in {current_key}"
                )
                key_recognizer_result_map[current_key] = first_recognizer_result
        return key_recognizer_result_map
```

- `_generate_analysis_from_results_json` 递归处理嵌套字典结果：若 `value` 为字典，则用 `f"{key}.{sub_key}"` 生成嵌套路径前缀；否则把当前键加入 `entity_map`。
- 对每个键的识别结果列表，通过 `next(iter(results))` 取第一条结果的 `entity_type`；没有结果时记为 `NON_PII`（常量 `NON_PII_ENTITY_TYPE = "NON_PII"`，L17）。
- 因为只取第一条结果，同一字段若被多个识别器命中，映射到哪个实体依赖识别器遍历顺序与分数，而非显式优先级（静态观察）。

## 4. `PandasAnalysisBuilder.generate_analysis`：采样与列级路径

节选 `analysis_builder.py:165:211`：

```python
class PandasAnalysisBuilder(TabularAnalysisBuilder):
    """Concrete configuration generator for tabular data."""

    entity_selection_strategies = {"highest_confidence", "mixed", "most_common"}

    def generate_analysis(
        self,
        df: DataFrame,
        n: Optional[int] = None,
        language: str = "en",
        selection_strategy: str = "most_common",
        mixed_strategy_threshold: float = 0.5,
    ) -> StructuredAnalysis:
        """
        Generate a configuration from the given tabular data.

        :param df: The input tabular data (dataframe).
        :param n: The number of samples to be taken from the dataframe.
        :param language: The language to be used for analysis.
        :param selection_strategy: A string that specifies the entity selection strategy
        ('highest_confidence', 'mixed', or default to most common).
        :param mixed_strategy_threshold: A float value for the threshold to be used in
        the entity selection mixed strategy.
        :return: A StructuredAnalysis object containing the analysis results.
        """
        if not n:
            n = len(df)
        elif n > len(df):
            logger.debug(
                f"Number of samples ({n}) is larger than the number of rows \
                    ({len(df)}), using all rows"
            )
            n = len(df)

        df = df.sample(n, random_state=123)

        key_recognizer_result_map = self._generate_key_rec_results_map(
            df, language, selection_strategy, mixed_strategy_threshold
        )

        key_entity_map = {
            key: result.entity_type
            for key, result in key_recognizer_result_map.items()
            if result.entity_type != NON_PII_ENTITY_TYPE
        }

        return StructuredAnalysis(entity_mapping=key_entity_map)
```

- 类属性定义三种选择策略 `{"highest_confidence", "mixed", "most_common"}`；`generate_analysis(df, n=None, language="en", selection_strategy="most_common", score_threshold=0, mixed_strategy_threshold=0.65)` 风格入口。
- L199 在 `n` 未指定时使用 `df.sample(n, random_state=123)` 抽取样本；固定随机种子使结果可复现，但只对抽样行做分析，未抽中的列值不参与实体判定。
- 逐个`(key, results)` 调用 `_generate_key_rec_results_map` 把单元格结果按列聚合成候选实体列表，再交给 `_find_entity_based_on_strategy`；`NON_PII` 不进入最终映射（L205-209）。

## 5. 策略分发与 `mixed` 的阈值判定

节选 `analysis_builder.py:265:301`：

```python
    def _find_entity_based_on_strategy(
        self,
        analyzer_results: List[List[RecognizerResult]],
        selection_strategy: str,
        mixed_strategy_threshold: float,
    ) -> RecognizerResult:
        """
        Determine the most suitable entity based on the specified selection strategy.

        :param analyzer_results: A nested list of RecognizerResult objects from the
        analysis results.
        :param selection_strategy: A string that specifies the entity selection strategy
        ('highest_confidence', 'mixed', or default to most common).
        :return: A RecognizerResult object representing the selected entity based on the
        given strategy.
        """
        if selection_strategy not in self.entity_selection_strategies:
            raise ValueError(
                f"Unsupported entity selection strategy: {selection_strategy}."
            )

        if not any(analyzer_results):
            return RecognizerResult(
                entity_type=NON_PII_ENTITY_TYPE, start=0, end=1, score=1.0
            )

        flat_results = self._flatten_results(analyzer_results)

        # Select the entity based on the desired strategy
        if selection_strategy == "highest_confidence":
            return self._select_highest_confidence_entity(flat_results)
        elif selection_strategy == "mixed":
            return self._select_mixed_strategy_entity(
                flat_results, mixed_strategy_threshold
            )

        return self._select_most_common_entity(flat_results)
```

- `_find_entity_based_on_strategy` 校验策略名，非法值抛 `ValueError`；当列内没有任何识别结果时返回实体类型为 `NON_PII`、分数 1.0 的 `RecognizerResult`。
- 有结果时先 `_flatten_results` 展平，再按策略分发：`highest_confidence` 走 `_select_highest_confidence_entity`，`mixed` 走 `_select_mixed_strategy_entity`，其余走 `_select_most_common_entity`。
- 混合策略的阈值校验与分支选择在 `_select_mixed_strategy_entity` 内（见下一节选）。

## 6. 最常出现、最高置信度与混合策略选择

节选 `analysis_builder.py:303:386`：

```python
    def _select_most_common_entity(self, flat_results):
        """
        Select the most common entity from the flattened analysis results.

        :param flat_results: A list of tuples containing index and RecognizerResult
        objects from the flattened analysis results.
        :return: A RecognizerResult object for the most commonly found entity type.
        """
        # Count occurrences of each entity type
        type_counter = Counter(res.entity_type for _, res in flat_results)
        most_common_type, most_common_count = type_counter.most_common(1)[0]

        # Calculate the score as the proportion of occurrences
        score = most_common_count / len(flat_results)

        return RecognizerResult(
            entity_type=most_common_type, start=0, end=1, score=score
        )

    def _select_highest_confidence_entity(self, flat_results):
        """
        Select the entity with the highest confidence score.

        :param flat_results: A list of tuples containing index and RecognizerResult
        objects from the flattened analysis results.
        :return: A RecognizerResult object for the entity with the highest confidence
        score.
        """
        score_aggregator = self._aggregate_scores(flat_results)

        # Find the highest score across all entities
        highest_score = max(
            max(scores) for scores in score_aggregator.values() if scores
        )

        # Find the entities with the highest score and count their occurrences
        entities_highest_score = {
            entity: scores.count(highest_score)
            for entity, scores in score_aggregator.items()
            if highest_score in scores
        }

        # Find the entity(ies) with the most number of high scores
        max_occurrences = max(entities_highest_score.values())
        highest_confidence_entities = [
            entity
            for entity, count in entities_highest_score.items()
            if count == max_occurrences
        ]

        return RecognizerResult(
            entity_type=highest_confidence_entities[0],
            start=0,
            end=1,
            score=highest_score,
        )

    def _select_mixed_strategy_entity(self, flat_results, mixed_strategy_threshold):
        """
        Select an entity using a mixed strategy.

        Chooses an entity based on the highest confidence score if it is above the
        threshold. Otherwise, it defaults to the most common entity.

        :param flat_results: A list of tuples containing index and RecognizerResult
        objects from the flattened analysis results.
        :return: A RecognizerResult object selected based on the mixed strategy.
        """
        # Check if mixed strategy threshold is within the valid range
        if not 0 <= mixed_strategy_threshold <= 1:
            raise ValueError(
                f"Invalid mixed strategy threshold: {mixed_strategy_threshold}."
            )

        score_aggregator = self._aggregate_scores(flat_results)

        # Check if the highest score is greater than threshold and select accordingly
        highest_score = max(
            max(scores) for scores in score_aggregator.values() if scores
        )
        if highest_score > mixed_strategy_threshold:
            return self._select_highest_confidence_entity(flat_results)
        else:
            return self._select_most_common_entity(flat_results)
```

- `_select_most_common_entity` 用 `Counter` 统计实体类型出现次数，取出现最多者，返回分数 `most_common_count / len(flat_results)`（出现比例）；并列时依赖 `Counter.most_common` 的稳定顺序。
- `_select_highest_confidence_entity` 先按实体类型聚合分数列表，求全局最高分，统计各实体取得该最高分的次数，取次数最多者作为结果实体（分数为 `highest_score`）；并列时取聚合字典中先出现者。
- `_select_mixed_strategy_entity` 要求 `mixed_strategy_threshold` 位于 0 到 1 之间，否则抛 `ValueError`；当最高分严格大于阈值时回退到 `highest_confidence`，否则回退到 `most_common`。
- 三个策略都以“整个列”为粒度给出单一实体类型，因此一列混有多种 PII 时会被压成一种（列级脱敏的结构性限制）；返回的实体类型写入 `entity_mapping`，分数本身不参与脱敏。

## 7. 分数聚合与扁平化

节选 `analysis_builder.py:388:418`：

```python
    @staticmethod
    def _aggregate_scores(flat_results):
        """
        Aggregate the scores for each entity type from the flattened analysis results.

        :param flat_results: A list of tuples containing index and RecognizerResult
        objects from the flattened analysis results.
        :return: A dictionary with entity types as keys and lists of scores as values.
        """
        score_aggregator = {}
        for _, res in flat_results:
            if res.entity_type not in score_aggregator:
                score_aggregator[res.entity_type] = []
            score_aggregator[res.entity_type].append(res.score)
        return score_aggregator

    @staticmethod
    def _flatten_results(analyzer_results):
        """
        Flattens a nested lists of RecognizerResult objects into a list of tuples.

        :param analyzer_results: A nested list of RecognizerResult objects from
        the analysis results.
        :return: A flattened list of tuples containing index and RecognizerResult
        objects.
        """
        return [
            (cell_idx, res)
            for cell_idx, cell_results in enumerate(analyzer_results)
            for res in cell_results
        ]
```

- `_aggregate_scores` 把扁平结果按实体类型分组，返回“实体类型 → 分数列表”的字典；它不做求均值或求和，仅收集各实体类型对应的分数序列。
- `_flatten_results` 将嵌套的结果列表展平为 `(cell_idx, RecognizerResult)` 元组列表，供计数、聚合与混合策略使用；两者配合使 `PandasAnalysisBuilder` 的列级判定只依赖已识别出的实体列表，不需要再次调用识别器。
- 由于分数聚后只决定实体类型与用于 `mixed` 的阈值比较，脱敏阶段并不消费这些分数。

## 8. `DataProcessorBase` 与运算符映射（缺少 validate）

节选 `data_processors.py:19:87`：

```python
    def operate(
        self,
        data: Any,
        structured_analysis: StructuredAnalysis,
        operators: Dict[str, OperatorConfig],
    ) -> Any:
        """
        Perform operations over the text using the operators, as per the structured analysis.

        :param data: Data to be operated on.
        :param structured_analysis: Analysis schema as per the structured data.
        :param operators: Dictionary containing operator configuration objects.
        :return: Data after being operated upon.
        """  # noqa: E501
        key_to_operator_mapping = self._generate_operator_mapping(
            structured_analysis, operators
        )
        return self._process(data, key_to_operator_mapping)

    @abstractmethod
    def _process(
        self,
        data: Union[Dict, DataFrame],
        key_to_operator_mapping: Dict[str, Callable],
    ) -> Union[Dict, DataFrame]:
        """
        Abstract method for subclasses to provide operation implementation.

        :param data: Data to be operated on.
        :param key_to_operator_mapping: Mapping of keys to operators.
        :return: Operated data.
        """
        pass

    @staticmethod
    def _create_operator_callable(operator, params):
        def operator_callable(text):
            return operator.operate(params=params, text=text)

        return operator_callable

    def _generate_operator_mapping(
        self, config, operators: Dict[str, OperatorConfig]
    ) -> Dict[str, Callable]:
        """
        Generate a mapping of keys to operator callables.

        :param config: Configuration object containing mapping of entity types to keys.
        :param operators: Dictionary containing operator configuration objects.
        :return: Dictionary mapping keys to operator callables.
        """
        key_to_operator_mapping = {}

        operators_factory = OperatorsFactory()
        for key, entity in config.entity_mapping.items():
            self.logger.debug(f"Creating operator for key {key} and entity {entity}")
            operator_config = operators.get(entity, operators.get("DEFAULT", None))
            if operator_config is None:
                raise ValueError(f"Operator for entity {entity} not found")
            # NOTE: hardcoded OperatorType.Anonymize, as this is the only one supported.
            operator = operators_factory.create_operator_class(
                operator_config.operator_name, OperatorType.Anonymize
            )
            operator_callable = self._create_operator_callable(
                operator, operator_config.params
            )
            key_to_operator_mapping[key] = operator_callable

        return key_to_operator_mapping
```

- `operate` 先调用 `_generate_operator_mapping(analysis.entity_mapping, operators)`，再交给子类 `_process`。
- `_generate_operator_mapping` 对每个实体类型取 `operators.get(entity_type, operators.get(DEFAULT))`；若两者都没有则抛 `ValueError`；生成的映射值为带 `OperatorConfig` 与调用函数的对象。
- L78-81 硬编码 `OperatorType.Anonymize` 调用工厂创建运算符；随后**直接调用 `operator.operate` 而不调用 `operator.validate`**（静态观察）。因此 `mask` 的字符长度、`hash` 的盐长度等校验在结构化路径被绕过，仅靠运算符内部运行期容错。
- 运算符的 `params` 在构造映射时被逐项复制并注入 `entity_type`，与 `EngineBase.__operate_on_text` 的参数装配类似，但少了校验步骤。

## 9. `PandasDataProcessor`：逐单元格原地修改

节选 `data_processors.py:107:128`：

```python
    def _process(
        self, data: DataFrame, key_to_operator_mapping: Dict[str, Callable]
    ) -> DataFrame:
        """
        Operates on the given pandas DataFrame based on the provided operators.

        :param data: DataFrame to be operated on.
        :param key_to_operator_mapping: Mapping of keys to operator callables.
        :return: DataFrame after the operation.
        """

        if not isinstance(data, DataFrame):
            raise ValueError("Data must be a pandas DataFrame")

        for key, operator_callable in key_to_operator_mapping.items():
            self.logger.debug(f"Operating on column {key}")
            for index, text_to_operate_on in data[key].items():
                operated_text = self._operate_on_text(
                    text_to_operate_on, operator_callable
                )
                data.at[index, key] = operated_text
        return data
```

- `_process` 先检查输入是 `pandas.DataFrame`，否则抛 `ValueError`；随后对 `entity_mapping` 中的每个列名与每一行取值调用脱敏函数。
- L120-124 通过 `data.at[index, key] = operated_text` 直接修改传入的 DataFrame（原地修改），并返回同一个 `data` 对象；调用方若需保留原始数据必须自行 `copy()`。
- 未在 `entity_mapping` 中的列保持原样；空值/非字符串单元格的行为取决于 `_create_operator_callable` 中的包装处理。

## 10. `JsonDataProcessor`：嵌套路径与列表递归

节选 `data_processors.py:131:221`：

```python
class JsonDataProcessor(DataProcessorBase):
    """JSON Data Processor, Supports arbitrary nesting of dictionaries and lists."""

    @staticmethod
    def _get_nested_value(data: Union[Dict, List, None], path: List[str]) -> Any:
        """
        Recursively retrieves the value from nested data using a given path.

        :param data: Nested data (list or dictionary).
        :param path: List of keys/indexes representing the path.
        :return: Retrieved value.
        """
        for i, key in enumerate(path):
            if isinstance(data, list):
                if key.isdigit():
                    data = data[int(key)]
                else:
                    return [
                        JsonDataProcessor._get_nested_value(item, path[i:])
                        for item in data
                    ]
            elif isinstance(data, dict):
                data = data.get(key)
            else:
                return data
        return data

    @staticmethod
    def _set_nested_value(data: Union[Dict, List], path: List[str], value: Any) -> None:
        """
        Recursively sets a value in nested data using a given path.

        :param data: Nested data (JSON-like).
        :param path: List of keys/indexes representing the path.
        :param value: Value to be set.
        """
        for i, key in enumerate(path):
            if isinstance(data, list):
                if i + 1 < len(path) and path[i + 1].isdigit():
                    idx = int(path[i + 1])
                    while len(data) <= idx:
                        data.append({})
                    data = data[idx]
                    continue
                else:
                    for item in data:
                        JsonDataProcessor._set_nested_value(item, path[i:], value)
                    return
            elif isinstance(data, dict):
                if i == len(path) - 1:
                    data[key] = value
                else:
                    data = data.setdefault(key, {})

    def _process(
        self,
        data: Union[Dict, List],
        key_to_operator_mapping: Dict[str, Callable],
    ) -> Union[Dict, List]:
        """
        Operates on the given JSON-like data based on the provided configuration.

        :param data: JSON-like data to be operated on.
        :param key_to_operator_mapping: maps keys to Callable operators.
        :return: JSON-like data after the operation.
        """

        if not isinstance(data, (dict, list)):
            raise ValueError("Data must be a JSON-like object")

        for key, operator_callable in key_to_operator_mapping.items():
            self.logger.debug(f"Operating on key {key}")
            keys = key.split(".")
            if isinstance(data, list):
                for item in data:
                    self._process(item, key_to_operator_mapping)
            else:
                text_to_operate_on = self._get_nested_value(data, keys)
                if text_to_operate_on:
                    if isinstance(text_to_operate_on, list):
                        for text in text_to_operate_on:
                            operated_text = self._operate_on_text(
                                text, operator_callable
                            )
                            self._set_nested_value(data, keys, operated_text)
                    else:
                        operated_text = self._operate_on_text(
                            text_to_operate_on, operator_callable
                        )
                        self._set_nested_value(data, keys, operated_text)
        return data
```

- `JsonDataProcessor` 支持以 `.` 分隔的嵌套键路径；`_get_nested_value` 按路径逐层取值，`_set_nested_value` 按路径逐层回写。
- 路径段支持列表索引与遍历：遇到列表时可对指定下标或全部元素递归处理；`_process` 对列表节点递归调用自身，对字典节点按 `entity_mapping` 处理。
- 由于字典/列表对象被原地修改并返回，和 pandas 处理器一样具有副作用；路径写法错误时可能在运行期抛 `KeyError`/`IndexError`/`TypeError`，没有统一的前置校验。

## 11. `ImageAnalyzerEngine` 初始化与分析主流程

节选 `image_analyzer_engine.py:25:84`：

```python
    def __init__(
        self,
        analyzer_engine: Optional[AnalyzerEngine] = None,
        ocr: Optional[OCR] = None,
        image_preprocessor: Optional[ImagePreprocessor] = None,
    ):
        if not analyzer_engine:
            analyzer_engine = AnalyzerEngine()
        self.analyzer_engine = analyzer_engine

        if not ocr:
            ocr = TesseractOCR()
        self.ocr = ocr

        if not image_preprocessor:
            image_preprocessor = ImagePreprocessor()
        self.image_preprocessor = image_preprocessor

    def analyze(
        self, image: object, ocr_kwargs: Optional[dict] = None, **text_analyzer_kwargs
    ) -> List[ImageRecognizerResult]:
        """Analyse method to analyse the given image.

        :param image: PIL Image/numpy array or file path(str) to be processed.
        :param ocr_kwargs: Additional params for OCR methods.
        :param text_analyzer_kwargs: Additional values for the analyze method
        in AnalyzerEngine.

        :return: List of the extract entities with image bounding boxes.
        """
        # Perform OCR
        perform_ocr_kwargs, ocr_threshold = self._parse_ocr_kwargs(ocr_kwargs)
        image, preprocessing_metadata = self.image_preprocessor.preprocess_image(image)
        ocr_result = self.ocr.perform_ocr(image, **perform_ocr_kwargs)
        ocr_result = self.remove_space_boxes(ocr_result)

        if preprocessing_metadata and ("scale_factor" in preprocessing_metadata):
            ocr_result = self._scale_bbox_results(
                ocr_result, preprocessing_metadata["scale_factor"]
            )

        # Apply OCR confidence threshold if it is passed in
        if ocr_threshold:
            ocr_result = self.threshold_ocr_result(ocr_result, ocr_threshold)

        # Analyze text
        text = self.ocr.get_text_from_ocr_dict(ocr_result)

        # Difines English as default language, if not specified
        if "language" not in text_analyzer_kwargs:
            text_analyzer_kwargs["language"] = "en"
        analyzer_result = self.analyzer_engine.analyze(
            text=text, **text_analyzer_kwargs
        )
        allow_list = self._check_for_allow_list(text_analyzer_kwargs)
        bboxes = self.map_analyzer_results_to_bounding_boxes(
            analyzer_result, ocr_result, text, allow_list
        )

        return bboxes
```

- 构造器默认使用 `AnalyzerEngine()`、`TesseractOCR()` 与 `ImagePreprocessor()`；允许注入自定义 OCR、预处理与分析引擎。
- `analyze` 先解析 OCR 参数（`_parse_ocr_kwargs` 提取 `ocr_threshold` 等），调用 `preprocess_image` 与 `ocr.perform_ocr`，再执行 `remove_space_boxes`。
- 若预处理返回 `scale_factor`，对 OCR 框坐标调用 `_scale_bbox_results` 还原到原始图像坐标；`ocr_threshold` 非空时调用 `threshold_ocr_result` 过滤低置信词。
- 用 `get_text_from_ocr_dict` 拼接 OCR 文本，默认语言 `"en"`，调用 `analyzer_engine.analyze(text=..., **kwargs)`；可选 allow list 过滤后由 `map_analyzer_results_to_bounding_boxes` 把文本实体映射回 OCR 框并返回框列表。

## 12. OCR 置信度阈值与空格框过滤

节选 `image_analyzer_engine.py:86:130`：

```python
    @staticmethod
    def threshold_ocr_result(ocr_result: dict, ocr_threshold: float) -> dict:
        """Filter out OCR results below confidence threshold.

        :param ocr_result: OCR results (raw).
        :param ocr_threshold: Threshold value between -1 and 100.

        :return: OCR results with low confidence items removed.
        """
        if ocr_threshold < -1 or ocr_threshold > 100:
            raise ValueError("ocr_threshold must be between -1 and 100")

        # Get indices of items above threshold
        idx = list()
        for i, val in enumerate(ocr_result["conf"]):
            if float(val) >= ocr_threshold:
                idx.append(i)

        # Only retain high confidence items
        filtered_ocr_result = {}
        for key in list(ocr_result.keys()):
            filtered_ocr_result[key] = [ocr_result[key][i] for i in idx]

        return filtered_ocr_result

    @staticmethod
    def remove_space_boxes(ocr_result: dict) -> dict:
        """Remove OCR bboxes that are for spaces.

        :param ocr_result: OCR results (raw or thresholded).
        :return: OCR results with empty words removed.
        """
        # Get indices of items with no text
        idx = list()
        for i, text in enumerate(ocr_result["text"]):
            is_not_space = text.isspace() is False
            if text != "" and is_not_space:
                idx.append(i)

        # Only retain items with text
        filtered_ocr_result = {}
        for key in list(ocr_result.keys()):
            filtered_ocr_result[key] = [ocr_result[key][i] for i in idx]

        return filtered_ocr_result
```

- `threshold_ocr_result` 校验 `ocr_threshold` 必须位于 -1 到 100 之间，否则抛 `ValueError`；保留 `float(val) >= ocr_threshold` 的词。
- `remove_space_boxes` 丢弃纯空白文本的 OCR 框（如仅含空格），避免空白区域被当作可匹配词。
- 默认不启用 `ocr_threshold` 时所有 OCR 词保留；阈值过高会造成漏识别，过低会引入噪声词与更多误报框（静态观察）。

## 13. 实体到框的映射：位置重叠、子串匹配与跨词补框

节选 `image_analyzer_engine.py:132:223`：

```python
    @staticmethod
    def map_analyzer_results_to_bounding_boxes(
        text_analyzer_results: List[RecognizerResult],
        ocr_result: dict,
        text: str,
        allow_list: List[str],
    ) -> List[ImageRecognizerResult]:
        """Map extracted PII entities to image bounding boxes.

        Matching is based on the position of the recognized entity from analyzer
        and word (in ocr dict) in the text.

        :param text_analyzer_results: PII entities recognized by presidio analyzer
        :param ocr_result: dict results with words and bboxes from OCR
        :param text: text the results are based on
        :param allow_list: List of words to not redact

        return: list of extracted entities with image bounding boxes
        """
        if (not ocr_result) or (not text_analyzer_results):
            return []

        bboxes = []
        proc_indexes = 0
        indexes = len(text_analyzer_results)

        pos = 0
        iter_ocr = enumerate(ocr_result["text"])
        for index, word in iter_ocr:
            if not word:
                pos += 1
            else:
                for element in text_analyzer_results:
                    text_element = text[element.start : element.end]
                    # check position and text of ocr word matches recognized entity
                    if (
                        max(pos, element.start) < min(element.end, pos + len(word))
                    ) and ((text_element in word) or (word in text_element)):
                        yes_make_bbox_for_word = (
                            (word is not None)
                            and (word != "")
                            and (word.isspace() is False)
                            and (word not in allow_list)
                        )
                        # Do not add bbox for standalone spaces / empty strings
                        if yes_make_bbox_for_word:
                            bboxes.append(
                                ImageRecognizerResult(
                                    element.entity_type,
                                    element.start,
                                    element.end,
                                    element.score,
                                    ocr_result["left"][index],
                                    ocr_result["top"][index],
                                    ocr_result["width"][index],
                                    ocr_result["height"][index],
                                )
                            )

                            # add bounding boxes for all words in ocr dict
                            # contained within the text of recognized entity
                            # based on relative position in the full text
                            while pos + len(word) < element.end:
                                prev_word = word
                                index, word = next(iter_ocr)
                                yes_make_bbox_for_word = (
                                    (word is not None)
                                    and (word != "")
                                    and (word.isspace() is False)
                                    and (word not in allow_list)
                                )
                                if yes_make_bbox_for_word:
                                    bboxes.append(
                                        ImageRecognizerResult(
                                            element.entity_type,
                                            element.start,
                                            element.end,
                                            element.score,
                                            ocr_result["left"][index],
                                            ocr_result["top"][index],
                                            ocr_result["width"][index],
                                            ocr_result["height"][index],
                                        )
                                    )
                                pos += len(prev_word) + 1
                            proc_indexes += 1

                if proc_indexes == indexes:
                    break
                pos += len(word) + 1

        return bboxes
```

- `map_analyzer_results_to_bounding_boxes` 输入 OCR 文本与词框，以及分析结果；使用字符位置定位 `text` 中实体对应到哪些 OCR 词。
- L160-170 判断词框与实体位置重叠且 `(text_element in word) or (word in text_element)` 才建立映射；这使部分词内命中的实体也能关联到词框。
- allow list 命中的词被跳过；当实体跨越多个 OCR 词时，L194-216 通过 while 循环继续向后补框，直到覆盖实体结束位置。
- L219-220 若一轮遍历处理的下标集合与上一轮相同则提前 `break`，避免死循环；该逻辑对 OCR 丢弃或错位导致的缺词可能返回不完整框集。

## 14. 坐标缩放、去内边距与 OCR 参数解析

节选 `image_analyzer_engine.py:225:297`：

```python
    @staticmethod
    def _scale_bbox_results(
        ocr_result: Dict[str, List[Union[int, str]]], scale_factor: float
    ) -> Dict[str, float]:
        """Scale down the bounding box results based on a scale percentage.

        :param ocr_result: OCR results (raw).
        :param scale_percent: Scale percentage for resizing the bounding box.

        :return: OCR results (scaled).
        """
        scaled_results = deepcopy(ocr_result)
        coordinate_keys = ["left", "top"]
        dimension_keys = ["width", "height"]

        for coord_key in coordinate_keys:
            scaled_results[coord_key] = [
                int(np.ceil((x) / (scale_factor))) for x in scaled_results[coord_key]
            ]

        for dim_key in dimension_keys:
            scaled_results[dim_key] = [
                max(1, int(np.ceil(x / (scale_factor))))
                for x in scaled_results[dim_key]
            ]
        return scaled_results

    @staticmethod
    def _remove_bbox_padding(
        analyzer_bboxes: List[Dict[str, Union[str, float, int]]],
        padding_width: int,
    ) -> List[Dict[str, int]]:
        """Remove added padding in bounding box coordinates.

        :param analyzer_bboxes: The bounding boxes from analyzer results.
        :param padding_width: Pixel width used for padding (0 if no padding).

        :return: Bounding box information per word.
        """

        unpadded_results = deepcopy(analyzer_bboxes)
        if padding_width < 0:
            raise ValueError("Padding width must be a non-negative integer.")

        coordinate_keys = ["left", "top"]
        for coord_key in coordinate_keys:
            unpadded_results[coord_key] = [
                max(0, x - padding_width) for x in unpadded_results[coord_key]
            ]

        return unpadded_results

    @staticmethod
    def _parse_ocr_kwargs(ocr_kwargs: dict) -> Tuple[dict, float]:
        """Parse the OCR-related kwargs.

        :param ocr_kwargs: Parameters for OCR operations.

        :return: Params for ocr.perform_ocr and ocr_threshold
        """
        ocr_threshold = None
        if ocr_kwargs is not None:
            if "ocr_threshold" in ocr_kwargs:
                ocr_threshold = ocr_kwargs["ocr_threshold"]
                ocr_kwargs = {
                    key: value
                    for key, value in ocr_kwargs.items()
                    if key != "ocr_threshold"
                }
        else:
            ocr_kwargs = {}

        return ocr_kwargs, ocr_threshold
```

- `_scale_bbox_results` 用向上取整除法按 `scale_factor` 还原坐标，并保证 `width`/`height` 至少为 1。
- `_remove_bbox_padding` 按传入像素值收缩框边界；`_parse_ocr_kwargs` 从 `kwargs` 中拆分出 `ocr_threshold` 与传给 OCR 后端的其余参数。
- `_check_for_allow_list` 在分析结果合并前按 allow list 过滤 OCR 结果；这些辅助方法共同决定最终返回框的几何与数量。

## 15. `ImageRedactorEngine`：复制图像并绘制涂黑矩形

节选 `image_redactor_engine.py:28:81`：

```python
    def redact_and_return_bbox(
        self,
        image: Image.Image,
        fill: Union[int, Tuple[int, int, int]] = (0, 0, 0),
        ocr_kwargs: Optional[dict] = None,
        ad_hoc_recognizers: Optional[List[PatternRecognizer]] = None,
        **text_analyzer_kwargs,
    ) -> Tuple[Image.Image, List[ImageRecognizerResult]]:
        """Redact method to redact the given image and return the bboxes.

        Please notice, this method duplicates the image, creates a new instance and
        manipulate it.
        :param image: PIL Image to be processed.
        :param fill: colour to fill the shape - int (0-255) for
        grayscale or Tuple(R, G, B) for RGB.
        :param ocr_kwargs: Additional params for OCR methods.
        :param ad_hoc_recognizers: List of PatternRecognizer objects to use
        for ad-hoc recognizer.
        :param text_analyzer_kwargs: Additional values for the analyze method
        in AnalyzerEngine.

        :return: the redacted image and the list of bboxes
        """

        image = ImageChops.duplicate(image)

        # Check the ad-hoc recognizers list
        self._check_ad_hoc_recognizer_list(ad_hoc_recognizers)

        # Detect PII
        if ad_hoc_recognizers is None:
            bboxes = self.image_analyzer_engine.analyze(
                image,
                ocr_kwargs=ocr_kwargs,
                **text_analyzer_kwargs,
            )
        else:
            bboxes = self.image_analyzer_engine.analyze(
                image,
                ocr_kwargs=ocr_kwargs,
                ad_hoc_recognizers=ad_hoc_recognizers,
                **text_analyzer_kwargs,
            )

        draw = ImageDraw.Draw(image)

        for box in bboxes:
            x0 = box.left
            y0 = box.top
            x1 = x0 + box.width
            y1 = y0 + box.height
            draw.rectangle([x0, y0, x1, y1], fill=fill)

        return image, bboxes
```

- `redact_and_return_bbox` 先用 `ImageChops.duplicate(image)` 复制输入图像，避免修改原始对象；校验 ad hoc recognizer 列表后调用 `image_analyzer_engine.analyze(...)` 得到框列表。
- 对每个框调用 `ImageDraw.Draw(image).rectangle([x0, y0, x1, y1], fill=fill)` 以实心矩形覆盖；`fill` 默认 `(0, 0, 0)`（黑色），可传颜色或 `"contrast"` 风格由上层解析。
- 返回涂黑后的图像与框列表；该实现只覆盖像素区域，不擦除 PNG 元数据/EXIF 或其它 OCR 外文本（静态观察）。

## 16. `BboxProcessor.match_with_source`：四坐标容差匹配

节选 `bbox.py:140:190`：

```python
    @staticmethod
    def match_with_source(
        all_pos: List[Dict[str, Union[str, int, float]]],
        pii_source_dict: List[Dict[str, Union[str, int, float]]],
        detected_pii: Dict[str, Union[str, float, int]],
        tolerance: int = 50,
    ) -> Tuple[List[Dict[str, Union[str, int, float]]], bool]:
        """Match returned redacted PII bbox data with some source of truth for PII.

        :param all_pos: Dictionary storing all positives.
        :param pii_source_dict: List of PII labels for this instance.
        :param detected_pii: Detected PII (single entity from analyzer_results).
        :param tolerance: Tolerance for exact coordinates and size data.
        :return: List of all positive with PII mapped back as possible
        and whether a match was found.
        """
        all_pos_match = all_pos.copy()

        # Get info from detected PII (positive)
        results_left = detected_pii["left"]
        results_top = detected_pii["top"]
        results_width = detected_pii["width"]
        results_height = detected_pii["height"]
        try:
            results_score = detected_pii["score"]
        except KeyError:
            # Handle matching when no score available
            results_score = 0
        match_found = False

        # See what in the ground truth this positive matches
        for label in pii_source_dict:
            source_left = label["left"]
            source_top = label["top"]
            source_width = label["width"]
            source_height = label["height"]

            match_left = abs(source_left - results_left) <= tolerance
            match_top = abs(source_top - results_top) <= tolerance
            match_width = abs(source_width - results_width) <= tolerance
            match_height = abs(source_height - results_height) <= tolerance
            matching = [match_left, match_top, match_width, match_height]

            if False not in matching:
                # If match is found, carry over ground truth info
                positive = label
                positive["score"] = results_score
                all_pos_match.append(positive)
                match_found = True

        return all_pos_match, match_found
```

- `match_with_source` 按 `tolerance=50` 对源框与分析框的 left/top/width/height 做容差匹配（L177-183），命中则建立对应关系。
- 该方法用于把识别结果框映射回源 OCR/文档框，容差越大越容易把相邻框误配到同一目标；匹配结果直接影响后续涂黑坐标。
- 未匹配的框在调用方如何处置取决于上层逻辑（`get_bboxes_from_analyzer_results` 等），未归档的 DICOM 引擎会复用同类过程。

## 17. OCR 抽象与文本拼接

节选 `ocr.py:4:30`：

```python
class OCR(ABC):
    """OCR class that performs OCR on a given image."""

    @abstractmethod
    def perform_ocr(self, image: object, **kwargs) -> dict:
        """Perform OCR on a given image.

        :param image: PIL Image/numpy array or file path(str) to be processed
        :param kwargs: Additional values for perform OCR method

        :return: results dictionary containing bboxes and text for each detected word
        """
        pass

    @staticmethod
    def get_text_from_ocr_dict(ocr_result: dict, separator: str = " ") -> str:
        """Combine the text from the OCR dict to full text.

        :param ocr_result: dictionary containing the ocr results per word
        :param separator: separator to use when joining the words

        return: str containing the full extracted text as string
        """
        if not ocr_result:
            return ""
        else:
            return separator.join(ocr_result["text"])
```

- `OCR` 是抽象基类，只要求实现 `perform_ocr(image, **kwargs)`；具体返回字典格式由 `get_text_from_ocr_dict` 约定。
- `get_text_from_ocr_dict` 在结果为空时返回空字符串，否则取 `ocr_result["text"]` 并用 `separator`（默认空格）拼接为整段文本；文本与 OCR 框的字符偏移映射依赖该拼接顺序。
- 由于拼接时插入分隔符，`AnalyzerEngine` 返回的字符位置需要由 `map_analyzer_results_to_bounding_boxes` 对照 OCR 词表重新对齐，分词错误或分隔符差异可能导致框映射偏移（静态观察）。

## 18. Tesseract OCR 包装

节选 `tesseract_ocr.py:6:18`：

```python
class TesseractOCR(OCR):
    """OCR class that performs OCR on a given image."""

    def perform_ocr(self, image: object, **kwargs) -> dict:
        """Perform OCR on a given image.

        :param image: PIL Image/numpy array or file path(str) to be processed
        :param kwargs: Additional values for OCR image_to_data

        :return: results dictionary containing bboxes and text for each detected word
        """
        output_type = pytesseract.Output.DICT
        return pytesseract.image_to_data(image, output_type=output_type, **kwargs)
```

- `TesseractOCR.perform_ocr` 直接调用 `pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, **kwargs)`，把全部参数透传给 pytesseract。
- 返回的是 pytesseract 的字典输出（含 `text`、`left`、`top`、`width`、`height`、`conf` 等键）；若系统未安装 Tesseract 或语言包缺失，调用会在运行期抛错，本包装没有捕获。
- `pytesseract` 通过子进程调用外部 `tesseract` 可执行文件，OCR 结果受版式、语言包与图像质量影响，属于静态阅读无法覆盖的运行时变量。

## 19. 图像预处理：对比度增强流水线

节选 `image_processing_engine.py:274:354`：

```python
class ContrastSegmentedImageEnhancer(ImagePreprocessor):
    """Class containing all logic to perform contrastive segmentation.

    Contrastive segmentation is a preprocessing step that aims to enhance the
    text in an image by increasing the contrast between the text and the
    background. The parameters used to run the preprocessing are selected based
    on the contrast level of the image.
    """

    def __init__(
        self,
        bilateral_filter: Optional[BilateralFilter] = None,
        adaptive_threshold: Optional[SegmentedAdaptiveThreshold] = None,
        image_rescaling: Optional[ImageRescaling] = None,
        low_contrast_threshold: int = 40,
    ) -> None:
        """Initialize the class.

        :param bilateral_filter: Optional BilateralFilter instance.
        :param adaptive_threshold: Optional AdaptiveThreshold instance.
        :param image_rescaling: Optional ImageRescaling instance.
        :param low_contrast_threshold: Threshold for low contrast images.
        """

        super().__init__(use_greyscale=True)
        if not bilateral_filter:
            self.bilateral_filter = BilateralFilter()
        else:
            self.bilateral_filter = bilateral_filter

        if not adaptive_threshold:
            self.adaptive_threshold = SegmentedAdaptiveThreshold()
        else:
            self.adaptive_threshold = adaptive_threshold

        if not image_rescaling:
            self.image_rescaling = ImageRescaling()
        else:
            self.image_rescaling = image_rescaling

        self.low_contrast_threshold = low_contrast_threshold

    def preprocess_image(self, image: Image.Image) -> Tuple[Image.Image, dict]:
        """Preprocess the image to be analyzed.

        :param image: Loaded PIL image.

        :return: The processed image and metadata (background color, scale percentage,
             contrast level, and C value).
        """
        image = self.convert_image_to_array(image)

        # Apply bilateral filtering
        filtered_image, _ = self.bilateral_filter.preprocess_image(image)

        # Convert to grayscale
        pil_filtered_image = Image.fromarray(np.uint8(filtered_image))
        pil_grayscale_image = pil_filtered_image.convert("L")
        grayscale_image = np.asarray(pil_grayscale_image)

        # Improve contrast
        adjusted_image, _, adjusted_contrast = self._improve_contrast(grayscale_image)

        # Adaptive Thresholding
        adaptive_threshold_image, _ = self.adaptive_threshold.preprocess_image(
            adjusted_image
        )
        # Increase contrast
        _, threshold_image = cv2.threshold(
            np.asarray(adaptive_threshold_image),
            0,
            255,
            cv2.THRESH_BINARY | cv2.THRESH_OTSU,
        )

        # Rescale image
        rescaled_image, scale_metadata = self.image_rescaling.preprocess_image(
            threshold_image
        )

        return rescaled_image, scale_metadata
```

- `ContrastSegmentedImageEnhancer.preprocess_image` 把图像转数组后依次执行：双边滤波 → 灰度化 → `_improve_contrast` → `SegmentedAdaptiveThreshold` 自适应阈值 → Otsu 二值化 → `ImageRescaling` 缩放。
- `_improve_contrast` 在初始对比度不超过 `low_contrast_threshold`（默认 40）时以 `alpha=1.5` 拉伸并平移均值；否则保持原图。
- 预处理返回的 `scale_factor` 元数据会传回 `ImageAnalyzerEngine.analyze` 用于缩放 OCR 框；`ImageRescaling` 按图像大小与阈值（1,048,576 与 4,000,000）选择放大 2 倍、缩小一半或不变。该类默认只在显式注入时启用，因为 `ImageAnalyzerEngine` 默认使用无操作的 `ImagePreprocessor`。
