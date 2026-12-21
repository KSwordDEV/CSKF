# Sigma 修饰符与管道转换源码拆解

对应归档原文：
- [`../上游原文/pySigma/modifiers.py`](../上游原文/pySigma/modifiers.py)（727 行，提交 `becabfe1816500ae67230c756578f86c995b6e0e`）
- [`../上游原文/pySigma/pipeline.py`](../上游原文/pySigma/pipeline.py)（1,108 行，同提交）

## 1. `modifiers.py`：修饰符抽象基类与值转换链

### 1.1 基类分层（L59–L170）
- **L59 `class SigmaModifier(ABC, Generic[T, R])`**：所有修饰符的抽象基类，通过泛型参数声明输入类型 `T` 与输出类型 `R`。每个修饰符在应用前都会经过类型检查（`type_check`），确保修饰符链的合法组合（例如 `|re` 之后不能再接仅接受 `SigmaString` 的子串修饰符）。
- **L154 `class SigmaValueModifier(SigmaModifier[T, R])`**：针对单个检测值生效的基类；当检测项为值列表时，框架自动对列表中每个元素逐一调用该修饰符。
- **L162 `class SigmaListModifier(SigmaModifier[T, R])`**：直接对整个值列表生效的基类，典型代表是 `SigmaAllModifier`，它改变的是列表内元素之间的逻辑连接关系而非单个字符串内容。

### 1.2 典型修饰符实现锚点
- **L229 `class SigmaContainsModifier`**：在 `SigmaString` 前后附加通配符（若首尾尚未存在通配符），同时保留对已有转义字符的正确处理，避免把字面量 `\*` 误判为通配符。
- **L331 `class SigmaBase64OffsetModifier(SigmaValueModifier[SigmaString, SigmaExpansion])`**：将目标字符串分别以 0、1、2 字节前缀偏移编码为 Base64，裁剪掉因前导/尾随不确定字节而失真的首尾字符，返回一个 `SigmaExpansion`（展开为 OR 匹配组）。这解决了攻击者把命令拼接在任意前缀后再整体 Base64 编码时的对齐偏移问题。
- **L430 `class SigmaWindowsDashModifier(SigmaValueModifier[SigmaString, SigmaExpansion])`**：针对 Windows 命令行参数前缀（如 `-enc`、`/enc`），自动展开为包含 ASCII 连字符、斜杠及 Unicode 短横线字符的 `SigmaExpansion`，避免规则作者手工穷举每一种参数写法。
- **L473 `class SigmaRegularExpressionModifier`**：将字符串转换为 `SigmaRegularExpression`，后续后端生成器会据此调用目标 SIEM 的正则语法而非通配符语法。
- **L520 `class SigmaCIDRModifier`**：将 IP 网段字符串转换为 `SigmaCIDRExpression`，交由后端生成网段函数或前缀展开。
- **L532 `class SigmaAllModifier(SigmaListModifier[Any, Any])`**：将 `SigmaDetectionItem` 的内部连接逻辑从默认 OR 切换为 AND；若规则作者在单个标量值上误用 `|all`，解析阶段会抛出异常以符合 Sigma 规范。
- **L589 `class SigmaFieldReferenceModifier`**：将右侧字符串标记为同一事件中的另一字段引用（`SigmaFieldReference`），用于检测“源字段等于/包含目标字段”这类跨字段关系。
- **L612 `class SigmaExpandModifier`**：将包含 `%placeholder%` 的 `SigmaString` 转换为待管道填充的占位符对象，本身不写死具体值，把环境相关的域控列表、白名单路径解耦到 `ProcessingPipeline`。

## 2. `pipeline.py`：规则到后端查询的编排引擎

### 2.1 `ProcessingItemBase`（L65）与 `ProcessingItem`（L432）
- **`ProcessingItemBase`（L65）**：封装条件判断骨架，支持规则级条件（`rule_conditions`，如 `LogsourceCondition(product="windows", category="process_creation")`）、检测项级条件（`detection_item_conditions`）与字段名条件（`field_name_conditions`），并支持逻辑组合（`AND`/`OR`）。
- **`ProcessingItem`（L432）**：持有单个 `Transformation` 实例与上述条件集合。当管道遍历规则时，先检查条件是否全部匹配，匹配后即执行转换（如把通用字段 `Image` 映射为 `process.executable`，或把 `TargetObject` 映射为 `registry.path`），并记录 `applied` 状态供调试追踪。

### 2.2 `QueryPostprocessingItem`（L681）与 `ProcessingPipeline`（L731）
- **`QueryPostprocessingItem`（L681）**：作用于后端已经生成的目标查询字符串阶段，常用于给查询统一包裹索引名、时间范围过滤或聚合输出语句。
- **`ProcessingPipeline`（L731）**：维护有序的 `items`（规则转换项）、`postprocessing_items`（查询后处理项）、`vars`（管道变量）与 `priority`（多管道合并优先级）。多个管道可以通过 `+` 运算符按优先级组合——例如“ECS 字段映射管道 + 企业内部白名单占位符管道 + Elasticsearch 后端管道”——实现规则库与企业环境配置的彻底解耦。
