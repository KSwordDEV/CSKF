# 注释 02：Solidity 解析、核心对象模型与 CFG 节点

本注释静态阅读 Slither 0.11.6 从 solc AST 到核心对象模型与 CFG 节点的构造过程：`SlitherCompilationUnitSolc` 如何接收顶层项、解析基础合约与合约成员、解析调用表达式，如何解析继承（含 import 重命名）、分三阶段补全合约内容并进入分析；`Contract` 与 `Function` 如何暴露摘要、ERC 判定、可重入/可转币、访问保护与读写集合；CFG `Node` 如何保存 IR、表达 SlithIR 生成、展开内部调用并回写 SSA 读写结果，以及图连接辅助函数。

固定上游：

- `crytic/slither`，标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`（提交信息 `Merge pull request #3062 from crytic/update-slither-0-11-6`，提交日期 2026-07-28），许可 GNU AGPL v3.0（仓库根 `LICENSE`，另附第三方组件许可文本），取得日期 2026-12-21。

原文件（路径相对归档根 `上游原文/Slither-0.11.6/`）：

- `slither/solc_parsing/slither_compilation_unit_solc.py`（本页节选）
- `slither/solc_parsing/declarations/contract.py`（本页节选）
- `slither/solc_parsing/expressions/expression_parsing.py`（本页节选）
- `slither/core/declarations/contract.py`（本页节选）
- `slither/core/declarations/function.py`（本页节选）
- `slither/core/cfg/node.py`（本页节选）

对应主文章节：第 4 章（Solidity AST 到核心对象模型）、第 5 章（CFG 构建、节点与函数分析）、第 6 章（SlithIR 操作、变量与表达式降级）、第 9 章（数据依赖、污点与未保护函数）、第 10 章（重入检测族）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Slither-0.11.6/` 下的原文件行号，不是本页行号。上游个别行含遗留标记注释，本页节选范围已避开，相关位置仅以文字说明；需要完整上下文时请查阅归档原文。全部判断来自静态阅读，未安装、编译、导入或运行 Slither。

---

## 1. 编译单元与合约级解析

### 1.1 顶层项的入口与合约对象创建

原文件 `slither/solc_parsing/slither_compilation_unit_solc.py` L218-266：

```python
    def parse_top_level_items(self, data_loaded: dict, filename: str) -> None:
        if not data_loaded or data_loaded is None:
            logger.error(
                "crytic-compile returned an empty AST. "
                "If you are trying to analyze a contract from etherscan or similar make sure it has source code available."
            )
            return

        exported_symbols = {}
        if "nodeType" in data_loaded:
            self._is_compact_ast = True
            exported_symbols = data_loaded.get("exportedSymbols", {})
        else:
            attributes = data_loaded.get("attributes", {})
            exported_symbols = attributes.get("exportedSymbols", {})

        if "sourcePaths" in data_loaded:
            for sourcePath in data_loaded["sourcePaths"]:
                if os.path.isfile(sourcePath):
                    self._compilation_unit.core.add_source_code(sourcePath)

        if data_loaded[self.get_key()] == "root":
            logger.error("solc <0.4 is not supported")
            return
        if data_loaded[self.get_key()] == "SourceUnit":
            self._parse_source_unit(data_loaded, filename)
        else:
            logger.error("solc version is not supported")
            return

        if self.get_children() not in data_loaded:
            return

        scope = self.compilation_unit.get_scope(filename)
        # Exported symbols includes a reference ID to all top-level definitions the file exports,
        # including def's brought in by imports (even transitively) and def's local to the file.
        for refId in exported_symbols.values():
            scope.exported_symbols |= set(refId)

        for top_level_data in data_loaded[self.get_children()]:
            if top_level_data[self.get_key()] == "ContractDefinition":
                contract = Contract(self._compilation_unit, scope)
                contract_parser = ContractSolc(self, contract, top_level_data)
                scope.contracts[contract.name] = contract
                if "src" in top_level_data:
                    contract.set_offset(top_level_data["src"], self._compilation_unit)

                self._underlying_contract_to_parser[contract] = contract_parser

```

要点：

1. `parse_top_level_items` 在 AST 为空时输出错误（提示 etherscan 等来源需要源码可用）并返回。
2. 若顶层字典含 `nodeType` 则判定为 compact AST 并从顶层取 `exportedSymbols`；否则判定为 legacy AST 并从 `attributes` 取，兼容两代 solc AST 结构。
3. `sourcePaths` 中存在的文件会交给 `core.add_source_code` 补录源码文本；若 `get_key()` 取出的节点类型为 `root` 则提示不支持 solc <0.4，类型非 `SourceUnit` 则提示版本不支持并返回。
4. 通过 `_parse_source_unit(data_loaded, filename)` 处理 `SourceUnit`；随后若存在子节点列表，取得该文件的 `FileScope`，把 `exportedSymbols` 中每个引用 ID 集合合并进 `scope.exported_symbols`（含 import 传递来的符号）。
5. 对每个 `ContractDefinition` 子节点创建核心 `Contract` 与 `ContractSolc` 解析器，登记到 `scope.contracts[contract.name]` 与 `_underlying_contract_to_parser`；有 `src` 时立即设置源码偏移。

### 1.2 基础合约列表与构造函数调用的区分

原文件 `slither/solc_parsing/declarations/contract.py` L204-228：

```python
    def _parse_base_contract_info(self) -> None:
        # Parse base contracts (immediate, non-linearized)
        if self.is_compact_ast:
            # Parse base contracts + constructors in compact-ast
            if "baseContracts" in self._data:
                for base_contract in self._data["baseContracts"]:
                    if base_contract["nodeType"] != "InheritanceSpecifier":
                        continue
                    if (
                        "baseName" not in base_contract
                        or "referencedDeclaration" not in base_contract["baseName"]
                    ):
                        continue

                    # Obtain our contract reference and add it to our base contract list
                    referencedDeclaration = base_contract["baseName"]["referencedDeclaration"]
                    self.baseContracts.append(
                        (referencedDeclaration, base_contract["baseName"]["src"])
                    )

                    # If we have defined arguments in our arguments object, this is a constructor invocation.
                    # (note: 'arguments' can be [], which is not the same as None. [] implies a constructor was
                    #  called with no arguments, while None implies no constructor was called).
                    if "arguments" in base_contract and base_contract["arguments"] is not None:
                        self.baseConstructorContractsCalled.append(referencedDeclaration)
```

要点：

1. `_parse_base_contract_info` 只处理直接（未线性化的）基础合约，按 compact AST 分支读取 `baseContracts`。
2. 每一项必须是 `nodeType == "InheritanceSpecifier"` 且 `baseName` 中含 `referencedDeclaration` 才被记录，否则跳过。
3. `baseContracts` 保存 `(引用声明 ID, baseName 的 src)` 二元组；`src` 用于后续给目标合约添加引用来源（见 2.2）。
4. 只有当 `arguments` 键存在且值非 `None` 时才把该引用 ID 加入 `baseConstructorContractsCalled`：源码注释特别强调 `[]` 与 `None` 的区别——`[]` 表示显式写了无参构造调用，`None` 表示未调用。

### 1.3 合约成员分类与延迟解析队列

原文件 `slither/solc_parsing/declarations/contract.py` L267-295：

```python
    def _parse_contract_items(self) -> None:
        if self.get_children() not in self._data:  # empty contract
            return
        for item in self._data[self.get_children()]:
            if item[self.get_key()] == "FunctionDefinition":
                self._functionsNotParsed.append(item)
            elif item[self.get_key()] == "EventDefinition":
                self._eventsNotParsed.append(item)
            elif item[self.get_key()] == "InheritanceSpecifier":
                # we dont need to parse it as it is redundant
                # with self.linearizedBaseContracts
                continue
            elif item[self.get_key()] == "VariableDeclaration":
                self._variablesNotParsed.append(item)
            elif item[self.get_key()] == "EnumDefinition":
                self._enumsNotParsed.append(item)
            elif item[self.get_key()] == "ModifierDefinition":
                self._modifiersNotParsed.append(item)
            elif item[self.get_key()] == "StructDefinition":
                self._structuresNotParsed.append(item)
            elif item[self.get_key()] == "UsingForDirective":
                self._usingForNotParsed.append(item)
            elif item[self.get_key()] == "ErrorDefinition":
                self._customErrorsNotParsed.append(item)
            elif item[self.get_key()] == "UserDefinedValueTypeDefinition":
                self._parse_type_alias(item)
            else:
                raise ParsingError("Unknown contract item: " + item[self.get_key()])
        return
```

要点：

1. `_parse_contract_items` 遍历合约子项并按节点类型入队：`FunctionDefinition`、`EventDefinition`、`VariableDeclaration`、`EnumDefinition`、`ModifierDefinition`、`StructDefinition`、`UsingForDirective`、`ErrorDefinition` 分别进入各自 `*NotParsed` 列表，等待后续分阶段解析。
2. `InheritanceSpecifier` 被直接跳过，注释说明它已由 `linearizedBaseContracts` 表达，重复解析无意义。
3. `UserDefinedValueTypeDefinition` 立即调用 `_parse_type_alias(item)`，不进入队列。
4. 未识别的节点类型直接抛出 `ParsingError("Unknown contract item: ...")`，属于严格失败而非忽略——新版本 solc 引入新节点类型时必须同步更新此处。

### 1.4 调用表达式与函数调用选项

原文件 `slither/solc_parsing/expressions/expression_parsing.py` L107-192：

```python
def parse_call(
    expression: dict, caller_context: Union["FunctionSolc", "ContractSolc", "TopLevelVariableSolc"]
) -> (
    slither.core.expressions.call_expression.CallExpression
    | slither.core.expressions.type_conversion.TypeConversion
):
    src = expression["src"]
    if caller_context.is_compact_ast:
        attributes = expression
        type_conversion = expression["kind"] == "typeConversion"
        type_return = attributes["typeDescriptions"]["typeString"]

    else:
        attributes = expression["attributes"]
        type_conversion = attributes["type_conversion"]
        type_return = attributes["type"]

    if type_conversion:
        type_call = parse_type(UnknownType(type_return), caller_context)
        if caller_context.is_compact_ast:
            assert len(expression["arguments"]) == 1
            expression_to_parse = expression["arguments"][0]
        else:
            children = expression["children"]
            assert len(children) == 2
            type_info = children[0]
            expression_to_parse = children[1]
            assert type_info["name"] in [
                "ElementaryTypenameExpression",
                "ElementaryTypeNameExpression",
                "Identifier",
                "TupleExpression",
                "IndexAccess",
                "MemberAccess",
            ]

        expression = parse_expression(expression_to_parse, caller_context)
        t = TypeConversion(expression, type_call)
        t.set_offset(src, caller_context.compilation_unit)
        if isinstance(type_call, UserDefinedType):
            type_call.type.references.append(t.source_mapping)
        return t

    call_gas = None
    call_value = None
    call_salt = None
    if caller_context.is_compact_ast:
        called = parse_expression(expression["expression"], caller_context)
        # If the next expression is a FunctionCallOptions
        # We can here the gas/value information
        # This is only available if the syntax is {gas: , value: }
        # For the .gas().value(), the member are considered as function call
        # And converted later to the correct info (convert.py)
        if expression["expression"][caller_context.get_key()] == "FunctionCallOptions":
            call_with_options = expression["expression"]
            for idx, name in enumerate(call_with_options.get("names", [])):
                option = parse_expression(call_with_options["options"][idx], caller_context)
                if name == "value":
                    call_value = option
                if name == "gas":
                    call_gas = option
                if name == "salt":
                    call_salt = option
        arguments = []
        if expression["arguments"]:
            arguments = [parse_expression(a, caller_context) for a in expression["arguments"]]
    else:
        children = expression["children"]
        called = parse_expression(children[0], caller_context)
        arguments = [parse_expression(a, caller_context) for a in children[1::]]

    if isinstance(called, SuperIdentifier):
        sp = SuperCallExpression(called, arguments, type_return)
        sp.set_offset(expression["src"], caller_context.compilation_unit)
        return sp
    names = expression["names"] if "names" in expression and len(expression["names"]) > 0 else None
    call_expression = CallExpression(called, arguments, type_return, names=names)
    call_expression.set_offset(src, caller_context.compilation_unit)

    # Only available if the syntax {gas:, value:} was used
    call_expression.call_gas = call_gas
    call_expression.call_value = call_value
    call_expression.call_salt = call_salt
    return call_expression


```

要点：

1. `parse_call` 按 compact/legacy AST 分别取 `kind == "typeConversion"` 或 `type_conversion` 判断是否为类型转换；类型转换分支解析目标类型与唯一参数表达式，构造 `TypeConversion` 并设置偏移；若目标为用户定义类型，还会把该转换的 `source_mapping` 追加到类型的 `references`。
2. 普通调用分支在 compact AST 下解析 `expression`，若其节点类型为 `FunctionCallOptions`，则遍历 `names` 与 `options`，把 `value`、`gas`、`salt` 三项分别解析为 `call_value`、`call_gas`、`call_salt`；注释指出 `.gas().value()` 链式写法此时仍是成员访问调用，后续在 `convert.py` 再转换。
3. legacy AST 直接从 `children[0]` 取被调用者、其余作为参数；compact AST 从 `arguments` 逐个解析。
4. 被调用者为 `SuperIdentifier` 时返回 `SuperCallExpression`；否则构造 `CallExpression(called, arguments, type_return, names=names)`，并把前面解析的 gas/value/salt 三个可选字段挂到表达式上。
5. `names` 只取非空列表，否则为 `None`；这说明命名参数调用在对象模型中被记录，供后续解析参数顺序使用。

## 2. 继承解析与合约内容的阶段化分析

### 2.1 import 重命名与 remapping 解析

原文件 `slither/solc_parsing/slither_compilation_unit_solc.py` L455-489：

```python
    def parse_contracts(self) -> None:
        if not self._underlying_contract_to_parser:
            logger.info(
                f"No contracts were found in {self._compilation_unit.core.filename}, check the correct compilation"
            )
        if self._parsed:
            raise Exception("Contract analysis can be run only once!")

        def resolve_remapping_and_renaming(contract_parser: ContractSolc, want: str) -> Contract:
            contract_name = contract_parser.remapping[want]
            target = None
            # For contracts that are imported and aliased e.g. 'import {A as B} from "./C.sol"',
            # we look through the imports's (`Import`) renaming to find the original contract name
            # and then look up the original contract in the import path's scope (`FileScope`).
            for import_ in contract_parser.underlying_contract.file_scope.imports:
                if contract_name in import_.renaming:
                    target = self.compilation_unit.get_scope(
                        import_.filename
                    ).get_contract_from_name(import_.renaming[contract_name])

            # Fallback to the current file scope if the contract is not found in the import path's scope.
            # It is assumed that it isn't possible to defined a contract with the same name as "aliased" names.
            if target is None:
                target = contract_parser.underlying_contract.file_scope.get_contract_from_name(
                    contract_name
                )

            if target == contract_parser.underlying_contract:
                raise InheritanceResolutionError(
                    "Could not resolve contract inheritance. This is likely caused by an import renaming that collides with existing names (see https://github.com/crytic/slither/issues/1758)."
                    f"\n Try changing `contract {target}` ({target.source_mapping}) to a unique name as a workaround."
                    "\n Please share the source code that caused this error here: https://github.com/crytic/slither/issues/"
                )
            assert target, f"Contract {contract_name} not found"
            return target
```

要点：

1. `parse_contracts` 在没有找到任何合约时记录提示；若 `_parsed` 已为真则抛异常，保证解析只能运行一次。
2. 内部函数 `resolve_remapping_and_renaming` 先通过当前解析器的 `remapping[want]` 得到合约名；再遍历该合约所在 `FileScope.imports`，若名字出现在某个 `import_.renaming` 中，就去被导入文件的作用域按重命名后的原名查找目标合约。
3. 若 import 路径中未找到，回退到当前文件的 `FileScope.get_contract_from_name(contract_name)`。
4. 若解析结果等于当前合约自身，抛出 `InheritanceResolutionError`，提示可能是 import 重命名冲突（附 issue 链接），并建议改名规避；最后 `assert target`。

### 2.2 线性化祖先、直接父合约与构造调用的回填

原文件 `slither/solc_parsing/slither_compilation_unit_solc.py` L491-550：

```python
        # Update of the inheritance
        for contract_parser in self._underlying_contract_to_parser.values():
            ancestors = []
            fathers = []
            father_constructors = []
            missing_inheritance = None

            # Resolve linearized base contracts.
            # Remove the first elem in linearizedBaseContracts as it is the contract itself.
            for i in contract_parser.linearized_base_contracts[1:]:
                if i in contract_parser.remapping:
                    target = resolve_remapping_and_renaming(contract_parser, i)
                    ancestors.append(target)
                elif i in self._contracts_by_id:
                    ancestors.append(self._contracts_by_id[i])
                else:
                    missing_inheritance = i

            # Resolve immediate base contracts and attach references.
            for i, src in contract_parser.baseContracts:
                if i in contract_parser.remapping:
                    target = resolve_remapping_and_renaming(contract_parser, i)
                    fathers.append(target)
                    target.add_reference_from_raw_source(src, self.compilation_unit)
                elif i in self._contracts_by_id:
                    target = self._contracts_by_id[i]
                    fathers.append(target)
                    target.add_reference_from_raw_source(src, self.compilation_unit)
                else:
                    missing_inheritance = i

            # Resolve immediate base constructor calls.
            for i in contract_parser.baseConstructorContractsCalled:
                if i in contract_parser.remapping:
                    target = resolve_remapping_and_renaming(contract_parser, i)
                    father_constructors.append(target)
                elif i in self._contracts_by_id:
                    father_constructors.append(self._contracts_by_id[i])
                else:
                    missing_inheritance = i

            contract_parser.underlying_contract.set_inheritance(
                ancestors, fathers, father_constructors
            )

            if missing_inheritance:
                self._compilation_unit.contracts_with_missing_inheritance.add(
                    contract_parser.underlying_contract
                )
                txt = f"Missing inheritance {contract_parser.underlying_contract} ({contract_parser.compilation_unit.crytic_compile_compilation_unit.unique_id})\n"
                txt += f"Missing inheritance ID: {missing_inheritance}\n"
                if contract_parser.underlying_contract.inheritance:
                    txt += "Inheritance found:\n"
                    for contract_inherited in contract_parser.underlying_contract.inheritance:
                        txt += f"\t - {contract_inherited} (ID {contract_inherited.id})\n"
                contract_parser.log_incorrect_parsing(txt)

                contract_parser.set_is_analyzed(True)
                contract_parser.delete_content()

```

要点：

1. 对每个合约解析器，先清空 `ancestors/fathers/father_constructors` 并设 `missing_inheritance = None`。
2. 祖先取 `linearized_base_contracts[1:]`（去掉首项即合约自身），逐项按 remapping 或 `_contracts_by_id` 解析为 `Contract`；找不到时只记录最后一个缺失 ID，不立即中止。
3. 直接父合约来自 `baseContracts` 的 `(id, src)` 列表：解析目标后同时调用 `target.add_reference_from_raw_source(src, ...)`，把继承声明处的源码位置记为目标合约的被引用点。
4. 构造调用来自 `baseConstructorContractsCalled`，同样按 remapping 或 ID 映射解析。
5. 三项解析结果交给 `underlying_contract.set_inheritance(ancestors, fathers, father_constructors)`；若存在缺失继承，把合约标记进 `contracts_with_missing_inheritance`，拼出缺失 ID 与已找到的继承链日志，并跳过后续分析（`set_is_analyzed(True)` 与 `delete_content()`）。

### 2.3 枚举预解析与三阶段内容分析

原文件 `slither/solc_parsing/slither_compilation_unit_solc.py` L551-582：

```python
        contracts_to_be_analyzed = list(self._underlying_contract_to_parser.values())

        # Any contract can refer another contract enum without need for inheritance
        self._analyze_all_enums(contracts_to_be_analyzed)

        [c.set_is_analyzed(False) for c in self._underlying_contract_to_parser.values()]

        libraries = [
            c for c in contracts_to_be_analyzed if c.underlying_contract.contract_kind == "library"
        ]
        contracts_to_be_analyzed = [
            c for c in contracts_to_be_analyzed if c.underlying_contract.contract_kind != "library"
        ]

        # We first parse the struct/variables/functions/contract
        self._analyze_first_part(contracts_to_be_analyzed, libraries)

        [c.set_is_analyzed(False) for c in self._underlying_contract_to_parser.values()]

        # We analyze the struct and parse and analyze the events
        # A contract can refer in the variables a struct or a event from any contract
        # (without inheritance link)
        self._analyze_second_part(contracts_to_be_analyzed, libraries)
        [c.set_is_analyzed(False) for c in self._underlying_contract_to_parser.values()]

        # Then we analyse state variables, functions and modifiers
        self._analyze_third_part(contracts_to_be_analyzed, libraries)
        [c.set_is_analyzed(False) for c in self._underlying_contract_to_parser.values()]

        self._analyze_using_for(contracts_to_be_analyzed, libraries)

        self._parsed = True
```

要点：

1. 先把所有合约解析器重置 `is_analyzed=False`，然后调用 `_analyze_all_enums`，因为任意合约可以在不继承的情况下引用别的合约枚举。
2. 把 `library` 合约从待分析列表中拆出，作为 `libraries` 单独传给后续各阶段；注释只说明库被分离，未解释原因。
3. `_analyze_first_part` 处理结构体/状态变量/函数/合约（源码注释表述），再重置标志；`_analyze_second_part` 处理结构体解析与事件（因为变量可引用无继承关系的结构体或事件），再重置；`_analyze_third_part` 处理状态变量、函数与修饰器，再重置。
4. 最后 `_analyze_using_for` 处理 `using ... for ...` 指令，随后把 `_parsed` 置真。每次重置标志说明各阶段均以自己的遍历顺序处理全部合约，阶段间共享已解析对象。

### 2.4 分析阶段的顺序与计时

原文件 `slither/solc_parsing/slither_compilation_unit_solc.py` L584-602：

```python
    def analyze_contracts(self) -> None:
        from slither.utils.timing import PhaseTimer

        if not self._parsed:
            raise SlitherException("Parse the contract before running analyses")

        timer = PhaseTimer.get()

        with timer.phase("convert_to_slithir"):
            self._convert_to_slithir()

        if not self._compilation_unit.core.skip_data_dependency:
            with timer.phase("compute_dependency"):
                compute_dependency(self._compilation_unit)

        with timer.phase("compute_storage_layout"):
            self._compilation_unit.compute_storage_layout()

        self._analyzed = True
```

要点：

1. `analyze_contracts` 要求先完成 `parse_contracts`，否则抛出 `SlitherException`。
2. 阶段顺序固定为：`_convert_to_slithir` →（`skip_data_dependency` 未开启时）`compute_dependency` → `compute_storage_layout`；三个阶段各包在 `PhaseTimer` 的同名计时区间内。
3. 完成标志 `_analyzed` 只在本函数末尾设置；`skip_data_dependency` 属于核心配置，允许跳过数据依赖以节省时间，但存储布局始终计算。

### 2.5 函数/修饰器与顶层函数的 SlithIR 生成及收尾

原文件 `slither/solc_parsing/slither_compilation_unit_solc.py` L810-868：

```python
    def _convert_to_slithir(self) -> None:
        for contract in self._compilation_unit.contracts:
            contract.add_constructor_variables()

            for func in contract.functions + contract.modifiers:
                try:
                    func.generate_slithir_and_analyze()

                except AttributeError as e:
                    # This can happens for example if there is a call to an interface
                    # And the interface is redefined due to contract's name reuse
                    # But the available version misses some functions
                    self._underlying_contract_to_parser[contract].log_incorrect_parsing(
                        f"Impossible to generate IR for {contract.name}.{func.name} ({func.source_mapping}):\n {e}"
                    )
                except Exception as e:
                    func_expressions = "\n".join([f"\t{ex}" for ex in func.expressions])
                    logger.error(
                        f"\nFailed to generate IR for {contract.name}.{func.name}. Please open an issue https://github.com/crytic/slither/issues.\n{contract.name}.{func.name} ({func.source_mapping}):\n "
                        f"{func_expressions}"
                    )
                    raise e
            try:
                contract.convert_expression_to_slithir_ssa()
            except Exception as e:
                logger.error(
                    f"\nFailed to convert IR to SSA for {contract.name} contract. Please open an issue https://github.com/crytic/slither/issues.\n "
                )
                raise e

        for func in self._compilation_unit.functions_top_level:
            try:
                func.generate_slithir_and_analyze()
            except AttributeError as e:
                logger.error(
                    f"Impossible to generate IR for top level function {func.name} ({func.source_mapping}):\n {e}"
                )
            except Exception as e:
                func_expressions = "\n".join([f"\t{ex}" for ex in func.expressions])
                logger.error(
                    f"\nFailed to generate IR for top level function {func.name}. Please open an issue https://github.com/crytic/slither/issues.\n{func.name} ({func.source_mapping}):\n "
                    f"{func_expressions}"
                )
                raise e

            try:
                func.generate_slithir_ssa({})
            except Exception as e:
                func_expressions = "\n".join([f"\t{ex}" for ex in func.expressions])
                logger.error(
                    f"\nFailed to convert IR to SSA for top level function {func.name}. Please open an issue https://github.com/crytic/slither/issues.\n{func.name} ({func.source_mapping}):\n "
                    f"{func_expressions}"
                )
                raise e

        self._compilation_unit.propagate_function_calls()
        for contract in self._compilation_unit.contracts:
            contract.fix_phi()
            contract.update_read_write_using_ssa()
```

要点：

1. 遍历每个合约：先 `add_constructor_variables()`（把构造函数参数转为状态变量访问形式），再对 `contract.functions + contract.modifiers` 逐个调用 `generate_slithir_and_analyze()`。
2. 单个函数生成时捕获 `AttributeError`：注释说明这常见于接口被同名合约重复定义、可用版本缺少部分函数的情况，此时只记录到 `log_incorrect_parsing` 而不抛错；其它异常会打印函数表达式并重新抛出。
3. 每个合约在函数循环结束后调用 `convert_expression_to_slithir_ssa()`，异常时记录并抛出。
4. 随后单独处理 `functions_top_level`（Solidity 自由函数）：每个函数先 `generate_slithir_and_analyze()`，再 `generate_slithir_ssa({})`；两者的 `AttributeError`/其它异常分别记录。
5. 收尾三步：`compilation_unit.propagate_function_calls()`（把函数调用关系传播到调用者），然后每个合约执行 `fix_phi()` 与 `update_read_write_using_ssa()`——前者修正 SSA Phi 关系，后者把 SSA 级读写并回非 SSA 读写集合。

## 3. 核心合约与函数对象

### 3.1 合约摘要、是否仅签名与 ERC 列表

原文件 `slither/core/declarations/contract.py` L1106-1161：

```python
    def get_summary(
        self, include_shadowed: bool = True
    ) -> tuple[str, list[str], list[str], list, list]:
        """Return the function summary

        :param include_shadowed: boolean to indicate if shadowed functions should be included (default True)
        Returns:
            (str, list, list, list, list): (name, inheritance, variables, fuction summaries, modifier summaries)
        """
        func_summaries = [
            f.get_summary() for f in self.functions if (not f.is_shadowed or include_shadowed)
        ]
        modif_summaries = [
            f.get_summary() for f in self.modifiers if (not f.is_shadowed or include_shadowed)
        ]
        return (
            self.name,
            [str(x) for x in self.inheritance],
            [str(x) for x in self.variables],
            func_summaries,
            modif_summaries,
        )

    def is_signature_only(self) -> bool:
        """Detect if the contract has only abstract functions

        Returns:
            bool: true if the function are abstract functions
        """
        return all((not f.is_implemented) for f in self.functions)

    # endregion
    ###################################################################################
    ###################################################################################
    # region ERC conformance
    ###################################################################################
    ###################################################################################

    def ercs(self) -> list[str]:
        """
        Return the ERC implemented
        :return: list of string
        """
        all_erc = [
            ("ERC20", self.is_erc20),
            ("ERC165", self.is_erc165),
            ("ERC1820", self.is_erc1820),
            ("ERC223", self.is_erc223),
            ("ERC721", self.is_erc721),
            ("ERC777", self.is_erc777),
            ("ERC2612", self.is_erc2612),
            ("ERC1363", self.is_erc1363),
            ("ERC4626", self.is_erc4626),
        ]

        return [erc for erc, is_erc in all_erc if is_erc()]
```

要点：

1. `get_summary(include_shadowed=True)` 返回 `(name, inheritance, variables, function summaries, modifier summaries)` 五元组；函数与修饰器摘要默认包含被遮蔽项，`include_shadowed=False` 时用 `not f.is_shadowed` 过滤。
2. `is_signature_only()` 定义为“所有函数都未实现”（对 `self.functions` 的 `is_implemented` 取全称），空函数列表时 `all` 为真。
3. `ercs()` 用固定列表把九个布尔方法（ERC20、ERC165、ERC1820、ERC223、ERC721、ERC777、ERC2612、ERC1363、ERC4626）映射为名称，逐个调用后返回成立的名称列表。
4. 这些判定都是实例方法而非缓存属性，每次调用都会重新计算；对大型项目而言多次调用会有重复开销。

### 3.2 ERC20 判定按函数签名集合

原文件 `slither/core/declarations/contract.py` L1163-1176：

```python
    def is_erc20(self) -> bool:
        """
            Check if the contract is an erc20 token

            Note: it does not check for correct return values
        :return: Returns a true if the contract is an erc20
        """
        full_names = self.functions_signatures
        return all(s in full_names for s in ERC20_signatures)

    def is_erc165(self) -> bool:
        """
            Check if the contract is an erc165 token

```

要点：

1. `is_erc20()` 取 `self.functions_signatures` 全集，判定 `ERC20_signatures` 中每个签名都出现（`all(s in full_names ...)`）；文档字符串明确说明只检查签名存在而不检查返回值与行为是否正确。
2. 同段开始 `is_erc165()` 的定义，其判定从未节选部分继续；可见 ERC 判定均建立在函数签名字符串集合上，而不是 ABI 或事件。
3. 这种实现意味着函数名称/参数类型完全一致即视为实现，多余函数不扣分，接口缺失函数即返回假。

### 3.3 函数是否可重入与是否可转出 ETH（函数级）

原文件 `slither/core/declarations/function.py` L305-340：

```python
    def can_reenter(self, callstack: list[Union["Function", "Variable"]] | None = None) -> bool:
        """
        Check if the function can re-enter
        Follow internal calls.
        Do not consider CREATE as potential re-enter, but check if the
        destination's constructor can contain a call (recurs. follow nested CREATE)
        For Solidity > 0.5, filter access to public variables and constant/pure/view
        For call to this. check if the destination can re-enter
        Do not consider Send/Transfer as there is not enough gas
        :param callstack: used internally to check for recursion
        :return bool:
        """
        from slither.slithir.operations import Call

        if self._can_reenter is None:
            self._can_reenter = False
            for ir in self.all_slithir_operations():
                if isinstance(ir, Call) and ir.can_reenter(callstack):
                    self._can_reenter = True
                    return True
        return self._can_reenter

    def can_send_eth(self) -> bool:
        """
        Check if the function or any internal (not external) functions called by it can send eth
        :return bool:
        """
        from slither.slithir.operations import Call

        if self._can_send_eth is None:
            self._can_send_eth = False
            for ir in self.all_slithir_operations():
                if isinstance(ir, Call) and ir.can_send_eth():
                    self._can_send_eth = True
                    return True
        return self._can_send_eth
```

要点：

1. `can_reenter(callstack=None)` 文档说明：沿内部调用跟随；不把 `CREATE` 当作可重入点但递归检查目标构造器的调用；对 Solidity > 0.5 过滤公有变量访问与 `constant/pure/view` 函数；对 `this.` 调用检查目标是否可重入；不把 `Send/Transfer` 视为可重入（gas 不足）。
2. 实现上缓存 `_can_reenter`，遍历 `all_slithir_operations()`，遇到任一 `isinstance(ir, Call)` 且 `ir.can_reenter(callstack)` 为真即置真并返回；否则缓存假。
3. `can_send_eth()` 同样缓存 `_can_send_eth`，对 `all_slithir_operations()` 中 `Call` 且 `ir.can_send_eth()` 为真即返回真；文档说明会考虑函数或其调用的内部函数。
4. 两个方法的结果是“是否存在任一可重入/可转币的调用操作”，不做顺序或条件约束；具体判断委托给 `Call` 操作类的同名方法。

### 3.4 访问保护判定（is_protected 前半）

原文件 `slither/core/declarations/function.py` L1524-1552：

```python
    def is_protected(self) -> bool:
        """
            Determine if the function is protected using a check on msg.sender

            Consider onlyOwner as a safe modifier.
            If the owner functionality is incorrectly implemented, this will lead to incorrectly
            classify the function as protected

            Otherwise only detects if msg.sender is directly used in a condition
            For example, it wont work for:
                address a = msg.sender
                require(a == owner)
        Returns
            (bool)
        """

        if self._is_protected is None:
            if self.is_constructor:
                self._is_protected = True
                return True
            if "onlyOwner" in [m.name for m in self.modifiers]:
                self._is_protected = True
                return True
            conditional_vars = self.all_conditional_solidity_variables_read(include_loop=False)
            args_vars = self.all_solidity_variables_used_as_args()
            self._is_protected = (
                SolidityVariableComposed("msg.sender") in conditional_vars + args_vars
            )
        return self._is_protected
```

要点：

1. 文档字符串说明：把 `onlyOwner` 修饰器视为安全但可能把实现错误的 owner 检查误判为受保护；此外只检测 `msg.sender` 是否直接出现在条件中，并给出反例 `address a = msg.sender; require(a == owner)` 这种经局部变量别名的写法不会被识别。
2. 缓存 `_is_protected` 的判定顺序：构造函数直接视为受保护；修饰器名含 `onlyOwner` 直接受保护。
3. 否则收集 `all_conditional_solidity_variables_read(include_loop=False)`（条件中读取的 Solidity 变量，不含循环条件）与 `all_solidity_variables_used_as_args()`（作为参数传入的 Solidity 变量），判断复合变量 `msg.sender` 是否出现在二者合并列表中。
4. `include_loop=False` 意味着仅以循环条件读取 `msg.sender` 不会被视为访问保护；判定只识别内建的 `msg.sender`，不追踪 `tx.origin` 或自定义错误。

### 3.5 函数是否为“可重入目标”的前半

原文件 `slither/core/declarations/function.py` L1554-1562：

```python
    @property
    def is_reentrant(self) -> bool:
        """
        Determine if the function can be re-entered
        """
        reentrancy_modifier = "nonReentrant"

        if self.function_language == FunctionLanguage.Vyper:
            reentrancy_modifier = "nonreentrant(lock)"
```

要点：

1. `is_reentrant` 属性根据语言选择重入锁修饰器名称：Solidity 用 `nonReentrant`，Vyper 用 `nonreentrant(lock)`。
2. 本段在选出名称后结束；L1563 至 L1566 的闭合判断（检查当前函数自身修饰器是否含该名称并返回假）不在节选范围内，其中一行是上游遗留标记注释，本页按约定不复制该行。

### 3.6 可重入目标判定的后半：入口点与修饰器

原文件 `slither/core/declarations/function.py` L1567-1579：

```python

        if self.visibility in ["public", "external"]:
            return True

        # If it's an internal function, check if all its entry points have the nonReentrant modifier
        all_entry_points = [
            f for f in self.all_reachable_from_functions if f.visibility in ["public", "external"]
        ]
        if not all_entry_points:
            return True
        return not all(
            reentrancy_modifier in [m.name for m in f.modifiers] for f in all_entry_points
        )
```

要点：

1. 承接 3.5 的选择结果：若本函数自身含对应重入修饰器则视为不可重入（该判断位于未节选的 L1565-1566），否则继续。
2. `public` 或 `external` 可见性直接返回真（即可被外部重入），这意味着只读外部函数也被视为可重入目标，除非加了重入修饰器。
3. 对内部函数：收集从它可达（`all_reachable_from_functions`）且可见性为 `public`/`external` 的入口点；若没有任何入口点返回真（内部函数不可直接到达，保守视为可重入）。
4. 当全部入口点都带重入修饰器时返回假，否则返回真；这是“所有到达路径都被锁保护”的全称判断，单个入口缺少修饰器即判定可重入。

### 3.7 函数的读写集合汇总与去重

原文件 `slither/core/declarations/function.py` L1588-1635：

```python
    def _analyze_read_write(self) -> None:
        """Compute variables read/written/..."""
        write_var = [x.variables_written_as_expression for x in self.nodes]
        write_var = [x for x in write_var if x]
        write_var = [item for sublist in write_var for item in sublist]
        write_var = list(set(write_var))
        # Remove duplicate if they share the same string representation
        write_var = [
            next(obj)
            for i, obj in groupby(sorted(write_var, key=lambda x: str(x)), lambda x: str(x))
        ]
        self._expression_vars_written = write_var

        write_var = [x.variables_written for x in self.nodes]
        write_var = [x for x in write_var if x]
        write_var = [item for sublist in write_var for item in sublist]
        write_var = list(set(write_var))
        # Remove duplicate if they share the same string representation
        write_var = [
            next(obj)
            for i, obj in groupby(sorted(write_var, key=lambda x: str(x)), lambda x: str(x))
        ]
        self._vars_written = write_var

        read_var = [x.variables_read_as_expression for x in self.nodes]
        read_var = [x for x in read_var if x]
        read_var = [item for sublist in read_var for item in sublist]
        # Remove duplicate if they share the same string representation
        read_var = [
            next(obj)
            for i, obj in groupby(sorted(read_var, key=lambda x: str(x)), lambda x: str(x))
        ]
        self._expression_vars_read = read_var

        read_var = [x.variables_read for x in self.nodes]
        read_var = [x for x in read_var if x]
        read_var = [item for sublist in read_var for item in sublist]
        # Remove duplicate if they share the same string representation
        read_var = [
            next(obj)
            for i, obj in groupby(sorted(read_var, key=lambda x: str(x)), lambda x: str(x))
        ]
        self._vars_read = read_var

        self._state_vars_written = [
            x for x in self.variables_written if isinstance(x, StateVariable)
        ]
        self._state_vars_read = [x for x in self.variables_read if isinstance(x, StateVariable)]
```

要点：

1. `_analyze_read_write` 从每个节点的 `variables_written_as_expression` 汇总写入变量，过滤空值后展平；随后按 `str(x)` 排序并用 `groupby` 只保留每个字符串表示的第一个对象，写入 `_expression_vars_written`。
2. `variables_written`（非表达式级）走同样的集合化、按字符串去重流程，得到 `_vars_written`；读取侧以完全相同的方式生成 `_expression_vars_read` 与 `_vars_read`（读取侧未先转 `set`，仅按字符串去重）。
3. 最后从 `variables_written`/`variables_read` 过滤出 `StateVariable` 实例，得到 `_state_vars_written` 与 `_state_vars_read`。
4. 按字符串表示去重可能把同名但不同实例的对象合并为同一个；这在存在局部变量遮蔽或 SSA 版本时是否影响准确性，需结合后续 SSA 回写逻辑理解，本页不推断其正确性。

### 3.8 函数的调用集合汇总

原文件 `slither/core/declarations/function.py` L1646-1681：

```python
    def _analyze_calls(self) -> None:
        calls = [x.calls_as_expression for x in self.nodes]
        calls = [x for x in calls if x]
        calls = [item for sublist in calls for item in sublist]
        self._expression_calls = list(set(calls))

        internal_calls = [x.internal_calls for x in self.nodes]
        internal_calls = [x for x in internal_calls if x]
        internal_calls = [item for sublist in internal_calls for item in sublist]
        self._internal_calls = list(set(internal_calls))

        self._solidity_calls = [
            ir for ir in internal_calls if isinstance(ir.function, SolidityFunction)
        ]

        low_level_calls = [x.low_level_calls for x in self.nodes]
        low_level_calls = [x for x in low_level_calls if x]
        low_level_calls = [item for sublist in low_level_calls for item in sublist]
        self._low_level_calls = list(set(low_level_calls))

        high_level_calls = [x.high_level_calls for x in self.nodes]
        high_level_calls = [x for x in high_level_calls if x]
        high_level_calls = [item for sublist in high_level_calls for item in sublist]
        self._high_level_calls = list(set(high_level_calls))

        library_calls = [x.library_calls for x in self.nodes]
        library_calls = [x for x in library_calls if x]
        library_calls = [item for sublist in library_calls for item in sublist]
        self._library_calls = list(set(library_calls))

        external_calls_as_expressions = [x.external_calls_as_expressions for x in self.nodes]
        external_calls_as_expressions = [x for x in external_calls_as_expressions if x]
        external_calls_as_expressions = [
            item for sublist in external_calls_as_expressions for item in sublist
        ]
        self._external_calls_as_expressions = list(set(external_calls_as_expressions))
```

要点：

1. `_analyze_calls` 从节点汇总表达式级调用 `calls_as_expression`、内部调用 `internal_calls`、低级调用 `low_level_calls`、高级调用 `high_level_calls`、库调用 `library_calls` 与表达式级外部调用 `external_calls_as_expressions`，每类均过滤空值、展平并 `list(set(...))` 去重。
2. `_solidity_calls` 不单独从节点取，而是从展平后的 `internal_calls` 中筛出 `ir.function` 为 `SolidityFunction` 的项，即内建 Solidity 函数调用。
3. 这些集合都保存在函数对象上，供检测器与数据依赖查询使用；本页未展示 `external_calls` 对象级集合的生成（若存在，位于未节选部分）。

### 3.9 SlithIR 生成入口与 SSA 回写入口

原文件 `slither/core/declarations/function.py` L1866-1880：

```python
    def generate_slithir_and_analyze(self) -> None:
        for node in self.nodes:
            node.slithir_generation()

        self._analyze_read_write()
        self._analyze_calls()

    @abstractmethod
    def generate_slithir_ssa(self, all_ssa_state_variables_instances):
        pass

    def update_read_write_using_ssa(self) -> None:
        for node in self.nodes:
            node.update_read_write_using_ssa()
        self._analyze_read_write()
```

要点：

1. `generate_slithir_and_analyze` 对每个节点调用 `node.slithir_generation()`，随后执行 `_analyze_read_write()` 与 `_analyze_calls()`，不在此处生成 SSA。
2. `generate_slithir_ssa` 是抽象方法，由 Solidity/Vyper 函数子类实现；参数 `all_ssa_state_variables_instances` 用于跨函数共享状态变量实例表。
3. `update_read_write_using_ssa` 对每个节点调用 `node.update_read_write_using_ssa()` 后重新执行 `_analyze_read_write()`，把 SSA 读写合并回函数级非 SSA 集合。

## 4. CFG 节点与图操作

### 4.1 节点级可重入与可转币

原文件 `slither/core/cfg/node.py` L433-469：

```python
    def can_reenter(self, callstack: list[Function | Variable] | None = None) -> bool:
        """
        Check if the node can re-enter
        Do not consider CREATE as potential re-enter, but check if the
        destination's constructor can contain a call (recurs. follow nested CREATE)
        For Solidity > 0.5, filter access to public variables and constant/pure/view
        For call to this. check if the destination can re-enter
        Do not consider Send/Transfer as there is not enough gas
        :param callstack: used internally to check for recursion
        :return bool:
        """

        from slither.slithir.operations import Call

        if self._can_reenter is None:
            self._can_reenter = False
            for ir in self.irs:
                if isinstance(ir, Call) and ir.can_reenter(callstack):
                    self._can_reenter = True
                    return True
        return self._can_reenter

    def can_send_eth(self) -> bool:
        """
        Check if the node can send eth
        :return bool:
        """

        from slither.slithir.operations import Call

        if self._can_send_eth is None:
            self._can_send_eth = False
            for ir in self.all_slithir_operations():
                if isinstance(ir, Call) and ir.can_send_eth():
                    self._can_send_eth = True
                    return True
        return self._can_send_eth
```

要点：

1. 节点级 `can_reenter` 与函数级的文档与语义一致，但只遍历本节点自己的 `self.irs`（不含内部调用展开）；遇到 `Call` 且 `ir.can_reenter(callstack)` 即缓存真。
2. 节点级 `can_send_eth` 则遍历 `self.all_slithir_operations()`（含内部调用展开，见 4.2），这与 `can_reenter` 只遍历 `irs` 不对称。
3. 两者都使用 `None`/布尔缓存，节点 IR 后续被修改时缓存不会自动失效；调用顺序若早于修改需要调用方注意。

### 4.2 IR 存储、SSA IR 追加、SlithIR 生成与内部调用展开

原文件 `slither/core/cfg/node.py` L673-715：

```python
    def irs(self) -> list[Operation]:
        """Returns the slithIR representation

        return
            list(slithIR.Operation)
        """
        return self._irs

    @property
    def irs_ssa(self) -> list[Operation]:
        """Returns the slithIR representation with SSA

        return
            list(slithIR.Operation)
        """
        return self._irs_ssa

    @irs_ssa.setter
    def irs_ssa(self, irs: list[Operation]) -> None:
        self._irs_ssa = irs

    def add_ssa_ir(self, ir: Operation) -> None:
        """
        Use to place phi operation
        """
        ir.set_node(self)  # type: ignore
        self._irs_ssa.append(ir)

    def slithir_generation(self) -> None:
        if self.expression:
            expression = self.expression
            self._irs = convert_expression(expression, self)  # type:ignore

        self._find_read_write_call()

    def all_slithir_operations(self) -> list[Operation]:
        if self._all_slithir_operations is None:
            irs = list(self.irs)
            for ir in self.irs:
                if isinstance(ir, InternalCall):
                    irs += ir.function.all_slithir_operations()
            self._all_slithir_operations = irs
        return self._all_slithir_operations
```

要点：

1. `irs` 与 `irs_ssa` 为只读属性（后者带 setter），分别返回 `_irs` 与 `_irs_ssa`；`add_ssa_ir` 把传入操作绑定到本节点后追加到 `_irs_ssa`，文档说明用于放置 Phi 操作。
2. `slithir_generation` 在节点有表达式时调用 `convert_expression(expression, self)` 生成 `_irs`，然后调用 `_find_read_write_call()` 汇总读写与调用信息。
3. `all_slithir_operations` 先复制 `self.irs`，再对每个 `InternalCall` 追加 `ir.function.all_slithir_operations()`，结果缓存在 `_all_slithir_operations`；递归展开使跨函数调用链上的操作在调用者视角可见。
4. 结果包含重复项（不适用去重），且缓存意味着内部调用被后续修改或解析更新时不会反映到已缓存列表。

### 4.3 用 SSA IR 回写节点读写集合并转换为非 SSA

原文件 `slither/core/cfg/node.py` L1025-1053：

```python
    def update_read_write_using_ssa(self) -> None:
        for ir in self.irs_ssa:
            if isinstance(ir, PhiCallback):
                continue

            self._update_read_using_ssa(ir)
            self._update_write_using_ssa(ir)

        self._ssa_vars_read = list(set(self._ssa_vars_read))
        self._ssa_state_vars_read = [v for v in self._ssa_vars_read if isinstance(v, StateVariable)]
        self._ssa_local_vars_read = [v for v in self._ssa_vars_read if isinstance(v, LocalVariable)]
        self._ssa_vars_written = list(set(self._ssa_vars_written))
        self._ssa_state_vars_written = [
            v for v in self._ssa_vars_written if v and isinstance(v, StateIRVariable)
        ]
        self._ssa_local_vars_written = [
            v for v in self._ssa_vars_written if v and isinstance(v, LocalIRVariable)
        ]

        vars_read = [self._convert_ssa(x) for x in self._ssa_vars_read]
        vars_written = [self._convert_ssa(x) for x in self._ssa_vars_written]

        self._vars_read += [v_ for v_ in vars_read if v_ and v_ not in self._vars_read]
        self._state_vars_read = [v for v in self._vars_read if isinstance(v, StateVariable)]
        self._local_vars_read = [v for v in self._vars_read if isinstance(v, LocalVariable)]

        self._vars_written += [v_ for v_ in vars_written if v_ and v_ not in self._vars_written]
        self._state_vars_written = [v for v in self._vars_written if isinstance(v, StateVariable)]
        self._local_vars_written = [v for v in self._vars_written if isinstance(v, LocalVariable)]
```

要点：

1. `update_read_write_using_ssa` 遍历 `irs_ssa`，跳过 `PhiCallback`，对其余 IR 分别调用 `_update_read_using_ssa(ir)` 与 `_update_write_using_ssa(ir)`。
2. 随后对读取集合去重并按类型拆成 `StateVariable` 与 `LocalVariable`；写入侧对 `None` 做了过滤，并按 `StateIRVariable` 与 `LocalIRVariable` 拆分。
3. 再用 `_convert_ssa` 把 SSA 变量映射回原变量并追加到 `_vars_read`/`_vars_written`（避免重复），重新计算对应的 state/local 读写列表。
4. 这意味着后继检测器看到的是“表达式原 IR 的读写 + SSA IR 折算后的读写”的并集；`PhiCallback` 被跳过说明其回调不直接贡献读写集合。

### 4.4 图连接、插入与可达集合

原文件 `slither/core/cfg/node.py` L1080-1111：

```python
def link_nodes(node1: Node, node2: Node) -> None:
    node1.add_son(node2)
    node2.add_father(node1)


def insert_node(origin: Node, node_inserted: Node) -> None:
    sons = origin.sons
    link_nodes(origin, node_inserted)
    for son in sons:
        son.remove_father(origin)
        origin.remove_son(son)

        link_nodes(node_inserted, son)


def recheable(node: Node) -> set[Node]:
    """
    Return the set of nodes reachable from the node
    :param node:
    :return: set(Node)
    """
    nodes = node.sons
    visited = set()
    while nodes:
        next_node = nodes[0]
        nodes = nodes[1:]
        if next_node not in visited:
            visited.add(next_node)
            for son in next_node.sons:
                if son not in visited:
                    nodes.append(son)
    return visited
```

要点：

1. `link_nodes(node1, node2)` 同时添加 `node1` 的子节点与 `node2` 的父节点，保持双向一致。
2. `insert_node(origin, node_inserted)` 先取 `origin` 原有 sons，连接 `origin → node_inserted`，再对每个原 son 移除其与 origin 的父子关系并改为 `node_inserted → son`；因此原有出边被整体改道到新节点。
3. `recheable(node)`（函数名拼写为 `recheable`）从 `node.sons` 出发做广度优先遍历，用 `visited` 去重并返回可达节点集合，**不包含**起点 `node` 自身。
4. 该辅助函数只看 `sons` 向下的可达性，不提供反向可达或带路径条件的遍历；具体检测器的路径分析需自行实现。

## 5. 未覆盖范围与静态观察

- 未节选但相关：`SlitherCompilationUnitSolc._parse_source_unit`、`_analyze_all_enums`、`_analyze_first_part`/`_analyze_second_part`/`_analyze_third_part` 的内部实现、`remapping` 与 `linearized_base_contracts` 的填充、legacy AST 的合约解析分支；`ContractSolc` 对函数/状态变量/修饰器的具体解析；`expression_parsing.py` 的 `parse_expression` 主体与 `find_variable.py`；`Contract` 的继承/引用/`is_shadowed` 等属性；`Function` 的 `all_solidity_variables_used_as_args`、`all_conditional_solidity_variables_read`、`all_reachable_from_functions` 以及构造函数/修饰器/Solidity 子类的 SSA 实现；`Node` 的 `_find_read_write_call`、`_convert_ssa`、支配边界/环检测等图算法。
- 静态观察：`is_protected` 对 `onlyOwner` 按修饰器名称直接信任、对经局部变量别名的 `msg.sender` 检查不敏感、循环条件不计入（`include_loop=False`）；`is_reentrant` 对内部函数要求全部可达入口都带重入修饰器；节点级 `can_reenter` 只看本地 `irs` 而 `can_send_eth` 看展开后的全部操作；`all_slithir_operations` 缓存与 `can_reenter`/`can_send_eth` 缓存在 IR 变更后不自动失效；`recheable` 不含起点。
- 未执行：未安装或运行 Slither、solc、Vyper；未用真实合约验证解析、继承解析、重命名冲突报错、阶段顺序、ERC 判定、访问保护或重入判定结果；未测量大型项目的性能与缓存行为。
