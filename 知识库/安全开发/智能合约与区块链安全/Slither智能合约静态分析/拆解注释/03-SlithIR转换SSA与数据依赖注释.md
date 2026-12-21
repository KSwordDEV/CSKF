# 注释 03：表达式降级、SlithIR 转换、SSA 构造与数据依赖

本注释静态阅读 Slither 0.11.6 从表达式树到 SlithIR、再到 SSA 与数据依赖的完整链路：`ExpressionToSlithIR` 如何把赋值、二元运算与调用降级为操作；`convert.py` 如何在基础 IR 上应用值/燃料整合、临时调用转真实调用、类型传播、未用操作删除、常量与 `delete` 转换等启发式；`ssa.py` 如何在支配边界放置 Phi、复制 IR 并为外部调用生成 `PhiCallback`；`data_dependency.py` 如何计算变量间依赖、传递闭包并暴露 `is_dependent` 与 `is_tainted` 查询接口。

固定上游：

- `crytic/slither`，标签 `0.11.6`，提交 `050cc0a094e77bfd58e8228ae3bb6aa15c65edb4`（提交信息 `Merge pull request #3062 from crytic/update-slither-0-11-6`，提交日期 2026-07-28），许可 GNU AGPL v3.0（仓库根 `LICENSE`，另附第三方组件许可文本），取得日期 2026-12-21。

原文件（路径相对归档根 `上游原文/Slither-0.11.6/`）：

- `slither/visitors/slithir/expression_to_slithir.py`（本页节选）
- `slither/slithir/convert.py`（本页节选）
- `slither/slithir/utils/ssa.py`（本页节选）
- `slither/analyses/data_dependency/data_dependency.py`（本页节选）

对应主文章节：第 6 章（SlithIR 操作、变量与表达式降级）、第 7 章（类型传播、调用解析与 IR 启发式）、第 8 章（SSA 转换与 Phi 函数）、第 9 章（数据依赖、污点与未保护函数）、第 10 章（重入检测族）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Slither-0.11.6/` 下的原文件行号，不是本页行号。上游个别行含遗留标记注释，本页节选范围已避开，相关位置仅以文字说明；需要完整上下文时请查阅归档原文。全部判断来自静态阅读，未安装、编译、导入或运行 Slither。

---

## 1. 表达式到 SlithIR 的降级

### 1.1 赋值运算的类型映射

原文件 `slither/visitors/slithir/expression_to_slithir.py` L140-169：

```python
def convert_assignment(
    left: LocalVariable | StateVariable | ReferenceVariable,
    right: LocalVariable | StateVariable | ReferenceVariable,
    t: AssignmentOperationType,
    return_type: Type,
) -> Binary | Assignment:
    if t == AssignmentOperationType.ASSIGN:
        return Assignment(left, right, return_type)
    if t == AssignmentOperationType.ASSIGN_OR:
        return Binary(left, left, right, BinaryType.OR)
    if t == AssignmentOperationType.ASSIGN_CARET:
        return Binary(left, left, right, BinaryType.CARET)
    if t == AssignmentOperationType.ASSIGN_AND:
        return Binary(left, left, right, BinaryType.AND)
    if t == AssignmentOperationType.ASSIGN_LEFT_SHIFT:
        return Binary(left, left, right, BinaryType.LEFT_SHIFT)
    if t == AssignmentOperationType.ASSIGN_RIGHT_SHIFT:
        return Binary(left, left, right, BinaryType.RIGHT_SHIFT)
    if t == AssignmentOperationType.ASSIGN_ADDITION:
        return Binary(left, left, right, BinaryType.ADDITION)
    if t == AssignmentOperationType.ASSIGN_SUBTRACTION:
        return Binary(left, left, right, BinaryType.SUBTRACTION)
    if t == AssignmentOperationType.ASSIGN_MULTIPLICATION:
        return Binary(left, left, right, BinaryType.MULTIPLICATION)
    if t == AssignmentOperationType.ASSIGN_DIVISION:
        return Binary(left, left, right, BinaryType.DIVISION)
    if t == AssignmentOperationType.ASSIGN_MODULO:
        return Binary(left, left, right, BinaryType.MODULO)

    raise SlithIRError("Missing type during assignment conversion")
```

要点：

1. `convert_assignment` 把 `AssignmentOperationType` 映射为 IR 操作：普通 `ASSIGN` 返回 `Assignment(left, right, return_type)`。
2. 复合赋值（`|=`、`^=`、`&=`、`<<=`、`>>=`、`+=`、`-=`、`*=`、`/=`、`%=`）一律降级为 `Binary(left, left, right, 对应 BinaryType)`，即左值同时作为两个操作数，不引入临时变量。
3. 未覆盖的赋值类型抛出 `SlithIRError("Missing type during assignment conversion")`；映射表是硬编码的并列 `if` 链，新增运算符必须在此补充。

### 1.2 访问者入口与 RETURN 节点补 Return 操作

原文件 `slither/visitors/slithir/expression_to_slithir.py` L172-188：

```python
class ExpressionToSlithIR(ExpressionVisitor):
    def __init__(self, expression: Expression, node: "Node") -> None:
        from slither.core.cfg.node import NodeType

        self._expression = expression
        self._node = node
        self._result: list[Operation] = []
        self._visit_expression(self.expression)
        if node.type == NodeType.RETURN:
            r = Return(get(self.expression))
            r.set_expression(expression)
            self._result.append(r)
        for ir in self._result:
            ir.set_node(node)

    def result(self) -> list[Operation]:
        return self._result
```

要点：

1. `ExpressionToSlithIR.__init__` 保存表达式与节点，把 `_result` 置空后立即执行 `_visit_expression(self.expression)`，访问过程通过 `set_val/get` 在表达式与生成值之间传递变量。
2. 若节点类型为 `NodeType.RETURN`，追加 `Return(get(self.expression))` 并记录对应表达式；非 RETURN 节点不追加。
3. 最后统一对所有结果操作调用 `ir.set_node(node)`，绑定所属节点；`result()` 只返回列表本身。
4. 注意 RETURN 的补 `Return` 与 `convert_expression` 里对 RETURN 的处理形成两处入口，而 `convert_expression` 只对 `OperationWithLValue` 的最后一个操作追加 `Return`（见 2.1），两条路径并不完全一致。

### 1.3 元组赋值与解包

原文件 `slither/visitors/slithir/expression_to_slithir.py` L190-232：

```python
    def _post_assignement_operation(self, expression: AssignmentOperation) -> None:
        left = get(expression.expression_left)
        right = get(expression.expression_right)
        operation: Operation
        if isinstance(left, list):  # tuple expression:
            if isinstance(right, list):  # unbox assignment
                assert len(left) == len(right)
                for idx, _ in enumerate(left):
                    if (
                        left[idx] is not None
                        and expression.type
                        and expression.expression_return_type
                    ):
                        operation = convert_assignment(
                            left[idx],
                            right[idx],
                            expression.type,
                            expression.expression_return_type,
                        )
                        operation.set_expression(expression)
                        self._result.append(operation)
                set_val(expression, None)
            else:
                assert isinstance(right, TupleVariable)
                for idx, _ in enumerate(left):
                    if left[idx] is not None:
                        index = idx
                        operation = Unpack(left[idx], right, index)
                        operation.set_expression(expression)
                        self._result.append(operation)
                set_val(expression, None)
        # Tuple with only one element. We need to convert the assignment to a Unpack
        # Ex:
        # (uint a,,) = g()
        elif (
            isinstance(left, LocalVariableInitFromTuple)
            and left.tuple_index is not None
            and isinstance(right, TupleVariable)
        ):
            operation = Unpack(left, right, left.tuple_index)
            operation.set_expression(expression)
            self._result.append(operation)
            set_val(expression, None)
```

要点：

1. `_post_assignement_operation`（函数名保留上游拼写）先取左右两侧的降级结果 `left`/`right`。
2. 若 `left` 是列表（元组表达式）：当 `right` 也是列表时视为解包赋值，断言两侧长度相等，对每对非 `None` 且类型齐全的元素调用 `convert_assignment` 生成操作并记录表达式；随后把整个表达式的值置为 `None`。
3. 若 `left` 是列表而 `right` 为 `TupleVariable`，对每个非 `None` 左值生成 `Unpack(left[idx], right, index)` 并记录，再把表达式值置空。
4. 单元素元组赋值（如 `(uint a,,) = g()`）但左值为带 `tuple_index` 的 `LocalVariableInitFromTuple` 且右值为 `TupleVariable` 时，生成带索引的 `Unpack`。
5. 本页节选止于元组分支，普通单值赋值的处理在未节选部分继续（推测走 `convert_assignment` 与 `set_val`）；`assert len(left) == len(right)` 使长度不匹配的元组赋值直接失败而非保守处理。

### 1.4 二元运算与有符号/无符号移位转换

原文件 `slither/visitors/slithir/expression_to_slithir.py` L287-322：

```python
    def _post_binary_operation(self, expression: BinaryOperation) -> None:
        left = get(expression.expression_left)
        right = get(expression.expression_right)
        val = TemporaryVariable(self._node)

        if expression.type in _signed_to_unsigned:
            new_left = TemporaryVariable(self._node)
            conv_left = TypeConversion(new_left, left, ElementaryType("int256"))
            new_left.set_type(ElementaryType("int256"))
            conv_left.set_expression(expression)
            self._result.append(conv_left)

            if expression.type != BinaryOperationType.RIGHT_SHIFT_ARITHMETIC:
                new_right = TemporaryVariable(self._node)
                conv_right = TypeConversion(new_right, right, ElementaryType("int256"))
                new_right.set_type(ElementaryType("int256"))
                conv_right.set_expression(expression)
                self._result.append(conv_right)
            else:
                new_right = right

            new_final = TemporaryVariable(self._node)
            operation = Binary(new_final, new_left, new_right, _signed_to_unsigned[expression.type])
            operation.set_expression(expression)
            self._result.append(operation)

            conv_final = TypeConversion(val, new_final, ElementaryType("uint256"))
            val.set_type(ElementaryType("uint256"))
            conv_final.set_expression(expression)
            self._result.append(conv_final)
        else:
            operation = Binary(val, left, right, _binary_to_binary[expression.type])
            operation.set_expression(expression)
            self._result.append(operation)

        set_val(expression, val)
```

要点：

1. `_post_binary_operation` 取左右操作数与一个新 `TemporaryVariable(node)` 作为结果变量。
2. 如果运算类型在 `_signed_to_unsigned` 映射中（对应 Solidity 的移位/算术运算在 EVM 层面按无符号处理），则先为左操作数生成到 `int256` 的 `TypeConversion`；右操作数除 `RIGHT_SHIFT_ARITHMETIC` 外同样转换，算术右移保持原右值。
3. 随后用临时变量 `new_final` 执行映射后的 `Binary`，再把结果转换为 `uint256` 写入目标临时变量 `val`；每条转换与二元操作都记录原表达式。
4. 其它运算直接生成 `Binary(val, left, right, _binary_to_binary[expression.type])`，最后 `set_val(expression, val)` 把结果绑定到表达式。
5. 该转换让移位类运算显式呈现符号转换，后续类型传播与常量折叠依赖这些中间临时变量。

### 1.5 调用表达式的 Argument 与内部调用

原文件 `slither/visitors/slithir/expression_to_slithir.py` L324-351：

```python
    def _post_call_expression(self, expression: CallExpression) -> None:
        assert isinstance(expression, CallExpression)

        expression_called = expression.called
        called = get(expression_called)

        args = [get(a) for a in expression.arguments if a]
        val: TupleVariable | TemporaryVariable
        var: Operation
        for arg in args:
            arg_ = Argument(arg)
            arg_.set_expression(expression)
            self._result.append(arg_)
        if isinstance(called, Function):
            # internal call

            # If tuple

            if expression.type_call.startswith("tuple(") and expression.type_call != "tuple()":
                val = TupleVariable(self._node)
            else:
                val = TemporaryVariable(self._node)
            internal_call = InternalCall(
                called, len(args), val, expression.type_call, names=expression.names
            )
            internal_call.set_expression(expression)
            self._result.append(internal_call)
            set_val(expression, val)
```

要点：

1. `_post_call_expression` 先降级被调用者 `called`，再把每个非空参数降级为实参值；随后为每个参数生成 `Argument(arg)` 操作并记录表达式，这些 `Argument` 操作在后续 `propagate_type_and_convert_call` 中按类型归入 gas/value/call data。
2. 若 `called` 是 `Function`，判定为内部调用：返回类型串以 `tuple(` 开头且非 `tuple()` 时结果用 `TupleVariable`，否则用 `TemporaryVariable`。
3. 构造 `InternalCall(called, len(args), val, expression.type_call, names=expression.names)` 并记录表达式，最后把结果绑定到表达式。
4. 非 `Function` 的被调用者（高级调用、低级调用、事件、结构体/合约创建等）在未节选的后续分支处理；命名参数 `names` 直接传入 `InternalCall`。

### 1.6 内建函数 caller/origin/selfbalance/callvalue 的建模

原文件 `slither/visitors/slithir/expression_to_slithir.py` L373-408：

```python
        elif called.name == "caller()":
            val = TemporaryVariable(self._node)
            var = Assignment(val, SolidityVariableComposed("msg.sender"), ElementaryType("uint256"))
            self._result.append(var)
            set_val(expression, val)
        elif called.name == "origin()":
            val = TemporaryVariable(self._node)
            var = Assignment(val, SolidityVariableComposed("tx.origin"), ElementaryType("uint256"))
            self._result.append(var)
            set_val(expression, val)
        elif called.name == "extcodesize(uint256)":
            val_ref = ReferenceVariable(self._node)
            var = Member(args[0], Constant("codesize"), val_ref)
            self._result.append(var)
            set_val(expression, val_ref)
        elif called.name == "selfbalance()":
            val = TemporaryVariable(self._node)
            var = TypeConversion(val, SolidityVariable("this"), ElementaryType("address"))
            val.set_type(ElementaryType("address"))
            self._result.append(var)

            val1 = ReferenceVariable(self._node)
            var1 = Member(val, Constant("balance"), val1)
            self._result.append(var1)
            set_val(expression, val1)
        elif called.name == "address()":
            val = TemporaryVariable(self._node)
            var = TypeConversion(val, SolidityVariable("this"), ElementaryType("address"))
            val.set_type(ElementaryType("address"))
            self._result.append(var)
            set_val(expression, val)
        elif called.name == "callvalue()":
            val = TemporaryVariable(self._node)
            var = Assignment(val, SolidityVariableComposed("msg.value"), ElementaryType("uint256"))
            self._result.append(var)
            set_val(expression, val)
```

要点：

1. `caller()` 生成临时变量，并赋值为复合变量 `msg.sender`（类型 `uint256`）；`origin()` 同理赋值为 `tx.origin`；`callvalue()` 赋值为 `msg.value`。这三个内建调用被归约为对特殊 Solidity 变量的赋值，便于污点分析追踪。
2. `extcodesize(uint256)` 生成引用变量并由 `Member(args[0], Constant("codesize"), val_ref)` 表示，结果绑定为引用变量。
3. `selfbalance()` 先构造 `TypeConversion(val, SolidityVariable("this"), address)`，再以 `Member(val, Constant("balance"), val1)` 取得余额引用。
4. `address()` 生成从 `this` 到 `address` 的类型转换；注意本段按 `called.name` 字符串精确匹配，名称不同（例如带参数签名的内建函数）的表示不在这些分支内。

## 2. 转换管线的启发式与调用降级

### 2.1 convert_expression 的入口特判与条件/返回补充

原文件 `slither/slithir/convert.py` L110-152：

```python
def convert_expression(expression: Expression, node: "Node") -> list[Operation]:
    # handle standlone expression
    # such as return true;
    from slither.core.cfg.node import NodeType

    if isinstance(expression, Literal) and node.type in [NodeType.IF, NodeType.IFLOOP]:
        cst = Constant(expression.value, expression.type)
        cond = Condition(cst)
        cond.set_expression(expression)
        cond.set_node(node)
        return [cond]
    if isinstance(expression, Identifier) and node.type in [
        NodeType.IF,
        NodeType.IFLOOP,
    ]:
        cond = Condition(expression.value)
        cond.set_expression(expression)
        cond.set_node(node)
        return [cond]

    visitor = ExpressionToSlithIR(expression, node)
    result = visitor.result()
    is_solidity = node.compilation_unit.is_solidity
    result = apply_ir_heuristics(result, node, is_solidity)

    if result:
        if node.type in [NodeType.IF, NodeType.IFLOOP]:
            prev = result[-1]
            assert isinstance(prev, (OperationWithLValue)) and prev.lvalue
            cond = Condition(prev.lvalue)
            cond.set_expression(expression)
            cond.set_node(node)
            result.append(cond)
        elif node.type == NodeType.RETURN:
            # May return None
            prev = result[-1]
            if isinstance(prev, (OperationWithLValue)):
                r = Return(prev.lvalue)
                r.set_expression(expression)
                r.set_node(node)
                result.append(r)

    return result
```

要点：

1. 对 `IF`/`IFLOOP` 节点，字面量表达式直接构造 `Constant` 与 `Condition` 返回单元素列表；`Identifier` 表达式直接以其值构造 `Condition`；这两条特判绕开访问者与启发式管线。
2. 其余表达式经 `ExpressionToSlithIR` 生成初步 IR 后，立即调用 `apply_ir_heuristics(result, node, is_solidity)`；`is_solidity` 来自节点所属编译单元。
3. 若启发式后结果非空：`IF`/`IFLOOP` 节点断言最后一个操作是带左值的 `OperationWithLValue`，取其 `lvalue` 追加 `Condition`。
4. `RETURN` 节点仅在最后一个操作是 `OperationWithLValue` 时以其 `lvalue` 追加 `Return`；注释写明返回值可能为空，因此不是所有 RETURN 都会补上。

### 2.2 临时调用降级、值/燃料参数归并、命名实参重排

原文件 `slither/slithir/convert.py` L477-549：

```python
def propagate_type_and_convert_call(result: list[Operation], node: "Node") -> list[Operation]:
    """
    Propagate the types variables and convert tmp call to real call operation
    """
    calls_value = {}
    calls_gas = {}

    call_data = []

    idx = 0
    # use of while len() as result can be modified during the iteration
    while idx < len(result):
        ins = result[idx]

        if isinstance(ins, TmpCall):
            # If the node.function is a FunctionTopLevel, then it does not have a contract
            contract = (
                node.function.contract if isinstance(node.function, FunctionContract) else None
            )
            new_ins = extract_tmp_call(ins, contract)
            if new_ins:
                new_ins.set_node(ins.node)
                ins = new_ins
                result[idx] = ins

        # If there's two consecutive type conversions, keep only the last
        # ARG_CALL x                             call_data = [x]
        # TMP_4 = CONVERT x to Fix               call_data = []
        # TMP_5 = CONVERT TMP_4 to uint192       call_data = [TMP_5]
        if isinstance(ins, TypeConversion) and ins.variable in call_data:
            call_data.remove(ins.variable)

        if isinstance(ins, Argument):
            # In case of duplicate arguments we overwrite the value
            # This can happen because of addr.call.value(1).value(2)
            if ins.get_type() in [ArgumentType.GAS]:
                calls_gas[ins.call_id] = ins.argument
            elif ins.get_type() in [ArgumentType.VALUE]:
                calls_value[ins.call_id] = ins.argument
            else:
                assert ins.get_type() == ArgumentType.CALL
                call_data.append(ins.argument)

        if isinstance(ins, (HighLevelCall, NewContract, InternalDynamicCall)):
            if ins.call_id in calls_value:
                ins.call_value = calls_value[ins.call_id]
            if ins.call_id in calls_gas and isinstance(ins, (HighLevelCall, InternalDynamicCall)):
                ins.call_gas = calls_gas[ins.call_id]

        if isinstance(ins, Call) and (ins.names is not None):
            assert isinstance(
                ins,
                (
                    NewStructure,
                    NewContract,
                    InternalCall,
                    LibraryCall,
                    HighLevelCall,
                    InternalDynamicCall,
                    EventCall,
                ),
            )
            decl_param_names = get_declared_param_names(ins)
            if decl_param_names is not None:
                call_data = reorder_arguments(call_data, ins.names, decl_param_names)

        if isinstance(ins, (Call, NewContract, NewStructure)):
            # We might have stored some arguments for libraries
            if ins.arguments:
                call_data = ins.arguments + call_data
            ins.arguments = call_data
            call_data = []

```

要点：

1. `propagate_type_and_convert_call` 用 `while idx < len(result)` 而非 `for`，因为处理过程中会修改列表；遇到 `TmpCall` 时根据 `node.function` 是否属于合约取 `contract`，再 `extract_tmp_call(ins, contract)` 转成真实调用并替换原位（`set_node` 保留节点）。
2. 连续类型转换消去：若某个 `TypeConversion` 的输入变量正是 `call_data` 最后一项，则移除该项；源码注释举例说明 `ARG_CALL x → CONVERT x → CONVERT` 的两级转换只保留最后一级。
3. `Argument` 按类型分流：`GAS` 记入 `calls_gas[call_id]`、`VALUE` 记入 `calls_value[call_id]`、`CALL` 追加到 `call_data`；注释指出 `addr.call.value(1).value(2)` 之类的重复参数会以最后一次覆盖。
4. 对 `HighLevelCall`/`NewContract`/`InternalDynamicCall` 把收集到的 `call_value` 赋给 `ins.call_value`；`call_gas` 仅对 `HighLevelCall` 与 `InternalDynamicCall` 赋值（`NewContract` 不设 gas）。
5. 对 `Call` 且 `names` 非 `None` 的操作，从 `get_declared_param_names(ins)` 取声明参数名后调用 `reorder_arguments(call_data, ins.names, decl_param_names)` 重排命名实参；随后对 `Call`/`NewContract`/`NewStructure`，把 `ins.arguments` 前置拼接到 `call_data` 并清空 `call_data`。库调用暂存的参数借此合并到最终调用。

### 2.3 左值类型推断、库调用与 using-for 解析

原文件 `slither/slithir/convert.py` L619-670：

```python
def propagate_types(ir: Operation, node: "Node"):
    # propagate the type
    node_function = node.function

    using_for: USING_FOR = {}
    if isinstance(node_function, FunctionContract):
        using_for = node_function.contract.using_for_complete
    elif isinstance(node_function, FunctionTopLevel):
        using_for = node_function.using_for_complete

    if isinstance(ir, OperationWithLValue) and ir.lvalue:
        # Force assignment in case of missing previous correct type
        if not ir.lvalue.type:
            if isinstance(ir, Assignment):
                ir.lvalue.set_type(ir.rvalue.type)
            elif isinstance(ir, Binary):
                if BinaryType.return_bool(ir.type):
                    ir.lvalue.set_type(ElementaryType("bool"))
                else:
                    ir.lvalue.set_type(ir.variable_left.type)
            elif isinstance(ir, Delete):
                # nothing to propagate
                pass
            elif isinstance(ir, LibraryCall):
                return convert_type_library_call(ir, ir.destination)
            elif isinstance(ir, HighLevelCall):
                t = ir.destination.type
                # Temporary operation (they are removed later)
                if t is None:
                    return None

                if isinstance(t, ElementaryType) and t.name == "address":
                    if can_be_solidity_func(ir):
                        return convert_to_solidity_func(ir)

                # convert library or top level function
                if _type_in_using_for(t, using_for) or "*" in using_for:
                    new_ir = convert_to_library_or_top_level(ir, node, using_for)
                    if new_ir:
                        return new_ir

                # convert library function when used with "this"
                if (
                    isinstance(t, ElementaryType)
                    and t.name == "address"
                    and ir.destination.name == "this"
                    and UserDefinedType(node_function.contract) in using_for
                ):
                    new_ir = convert_to_library_or_top_level(ir, node, using_for)
                    if new_ir:
                        return new_ir

```

要点：

1. `propagate_types` 先按节点所在函数类型取 `using_for_complete`：合约函数取 `node_function.contract.using_for_complete`，顶层函数取 `node_function.using_for_complete`；其它函数类型则保持空映射。
2. 只处理 `OperationWithLValue` 且 `lvalue` 存在且尚未有类型的情况：`Assignment` 用右值类型；`Binary` 在 `BinaryType.return_bool` 时置 `bool`，否则沿用左操作数类型；`Delete` 不传播。
3. `LibraryCall` 直接返回 `convert_type_library_call(ir, ir.destination)`；`HighLevelCall` 若目标类型为空返回 `None`，若目标为 `address` 且 `can_be_solidity_func(ir)` 则返回 `convert_to_solidity_func(ir)`。
4. 若目标类型出现在 `using_for` 中（或存在通配 `"*"`），调用 `convert_to_library_or_top_level(ir, node, using_for)`，成功则替换为新 IR；随后对 `this` 上以 `address` 接收但合约类型在 `using_for` 中的库调用再做一次同样的转换。
5. 本页节选止于 `HighLevelCall` 分支开头；其它操作（`InternalCall`、事件、低级调用等）的类型传播在未节选部分继续，本页不推断。

### 2.4 apply_ir_heuristics 的固定顺序

原文件 `slither/slithir/convert.py` L2059-2077：

```python
def apply_ir_heuristics(irs: list[Operation], node: "Node", is_solidity: bool) -> list[Operation]:
    """
    Apply a set of heuristic to improve slithIR
    """

    irs = integrate_value_gas(irs)

    irs = propagate_type_and_convert_call(irs, node)
    irs = remove_unused(irs)
    find_references_origin(irs)

    # These are heuristics that are only applied to Solidity
    if is_solidity:
        convert_constant_types(irs)
        convert_delete(irs)

    _find_source_mapping_references(irs)

    return irs
```

要点：

1. `apply_ir_heuristics` 的固定顺序：`integrate_value_gas` → `propagate_type_and_convert_call` → `remove_unused` → `find_references_origin`。
2. 仅在 `is_solidity` 为真时追加 `convert_constant_types` 与 `convert_delete`，即常量类型细化与 `delete` 转换是 Solidity 专属启发式；Vyper 不执行。
3. 最后调用 `_find_source_mapping_references` 并返回 IR 列表；该函数为副作用调用（返回值未使用）。
4. 顺序有依赖：先合值/燃料再降级临时调用，降级后才能删除未使用操作，引用来源查找与源映射引用回填放在最后。

## 3. SSA 构造与 Phi

### 3.1 入口 Phi：参数、返回值与跨函数使用的状态变量

原文件 `slither/slithir/utils/ssa.py` L110-154：

```python
def add_ssa_ir(
    function: FunctionContract | Modifier | FunctionTopLevel,
    all_state_variables_instances: dict[
        str, slither.slithir.variables.state_variable.StateIRVariable
    ],
) -> None:
    """
        Add SSA version of the IR
    Args:
        function
        all_state_variables_instances
    """

    if not function.is_implemented:
        return

    init_definition = {}
    for v in function.parameters:
        if v.name:
            init_definition[v.name] = (v, function.entry_point)
            function.entry_point.add_ssa_ir(Phi(LocalIRVariable(v), set()))

    for v in function.returns:
        if v.name:
            init_definition[v.name] = (v, function.entry_point)

    # We only add phi function for state variable at entry node if
    # The state variable is used
    # And if the state variables is written in another function (otherwise its stay at index 0)
    for _, variable_instance in all_state_variables_instances.items():
        if is_used_later(function.entry_point, variable_instance):
            # rvalues are fixed in solc_parsing.declaration.function
            function.entry_point.add_ssa_ir(Phi(StateIRVariable(variable_instance), set()))

    add_phi_origins(function.entry_point, init_definition, {})

    for node in function.nodes:
        for variable, nodes in node.phi_origins_local_variables.values():
            if len(nodes) < 2:
                continue
            if not is_used_later(node, variable):
                continue
            node.add_ssa_ir(Phi(LocalIRVariable(variable), nodes))
        for variable, nodes in node.phi_origins_state_variables.values():
            if len(nodes) < 2:
```

要点：

1. `add_ssa_ir` 对未实现的函数直接返回；对每个有名字的参数，把 `(参数, entry_point)` 记入 `init_definition` 并在入口节点追加 `Phi(LocalIRVariable(v), set())`；有名字的返回值仅记入初始定义，不追加 Phi。
2. 对 `all_state_variables_instances` 中每个状态变量实例，仅当 `is_used_later(function.entry_point, variable_instance)` 为真时在入口追加 `Phi(StateIRVariable(...), set())`；源码注释说明跨函数被写的状态变量才需要入口 Phi，否则保持在索引 0。
3. 入口 Phi 放置完后调用 `add_phi_origins(function.entry_point, init_definition, {})` 填充来源集合。
4. 接着遍历函数所有节点，对 `phi_origins_local_variables` 中来源节点数不少于 2 且 `is_used_later` 为真的局部变量追加 `Phi(LocalIRVariable(variable), nodes)`；状态变量按 `phi_origins_state_variables` 做同类处理（后续行在下一段节选之外）。
5. 这意味着 Phi 的放置由“来源节点数 ≥ 2”与“后续仍被使用”两个条件共同筛选。

### 3.2 沿支配树复制 IR、外部调用后递增状态变量索引并放置 PhiCallback

原文件 `slither/slithir/utils/ssa.py` L215-290：

```python
def generate_ssa_irs(
    node: Node,
    local_variables_instances: dict[str, LocalIRVariable],
    all_local_variables_instances: dict[str, LocalIRVariable],
    state_variables_instances: dict[str, StateIRVariable],
    all_state_variables_instances: dict[str, StateIRVariable],
    init_local_variables_instances: dict[str, LocalIRVariable],
    visited: list[Node],
) -> None:
    if node in visited:
        return

    if node.type in [NodeType.ENDIF, NodeType.ENDLOOP] and any(
        father not in visited for father in node.fathers
    ):
        return

    # visited is shared
    visited.append(node)

    for ir in node.irs_ssa:
        assert isinstance(ir, Phi)
        update_lvalue(
            ir,
            node,
            local_variables_instances,
            all_local_variables_instances,
            state_variables_instances,
            all_state_variables_instances,
        )

    # these variables are lived only during the liveness of the block
    # They dont need phi function
    temporary_variables_instances = {}
    reference_variables_instances = {}
    tuple_variables_instances = {}

    for ir in node.irs:
        new_ir = copy_ir(
            ir,
            local_variables_instances,
            state_variables_instances,
            temporary_variables_instances,
            reference_variables_instances,
            tuple_variables_instances,
            all_local_variables_instances,
        )

        new_ir.set_expression(ir.expression)
        new_ir.set_node(ir.node)

        update_lvalue(
            new_ir,
            node,
            local_variables_instances,
            all_local_variables_instances,
            state_variables_instances,
            all_state_variables_instances,
        )

        if new_ir:
            node.add_ssa_ir(new_ir)

            if isinstance(ir, (InternalCall, HighLevelCall, InternalDynamicCall, LowLevelCall)):
                if isinstance(ir, LibraryCall):
                    continue
                for variable in all_state_variables_instances.values():
                    if not is_used_later(node, variable):
                        continue
                    new_var = StateIRVariable(variable)
                    new_var.index = all_state_variables_instances[variable.canonical_name].index + 1
                    all_state_variables_instances[variable.canonical_name] = new_var
                    state_variables_instances[variable.canonical_name] = new_var
                    phi_ir = PhiCallback(new_var, {node}, new_ir, variable)
                    # rvalues are fixed in solc_parsing.declaration.function
                    node.add_ssa_ir(phi_ir)
```

要点：

1. `generate_ssa_irs` 用共享的 `visited` 列表做前向遍历，已访问节点直接返回；`ENDIF`/`ENDLOOP` 节点只要存在未访问的父节点就推迟处理，确保汇合点在其前驱处理后再进入。
2. 节点内先遍历已有 `irs_ssa`（断言全部为 `Phi`）并 `update_lvalue` 更新其左值实例。
3. 临时变量、引用变量与元组变量各自维护仅限基本块内生命周期的实例字典（注释说明它们不需要 Phi）；随后对节点原 `irs` 逐条 `copy_ir` 生成新 IR，继承表达式与节点，再 `update_lvalue`，最后追加到 `irs_ssa`。
4. 当原 IR 是 `InternalCall`/`HighLevelCall`/`InternalDynamicCall`/`LowLevelCall`（`LibraryCall` 除外）时：对每个后续仍被使用的状态变量实例，新建 `StateIRVariable` 并把索引设为当前索引 +1，替换 `all_state_variables_instances` 与当前 `state_variables_instances` 中的条目，并追加 `PhiCallback(new_var, {node}, new_ir, variable)` 到节点 SSA IR；即外部调用被视为可能修改任意后续使用的状态变量。
5. `copy_ir` 返回空时仍会执行 `update_lvalue`（调用在 `if new_ir:` 检查之前），是否会产生副作用取决于 `copy_ir` 实现，本页不推断。

### 3.3 存储引用的指向记录与沿支配边界递归

原文件 `slither/slithir/utils/ssa.py` L292-327：

```python
            if isinstance(new_ir, (Assignment, Binary)):
                if isinstance(new_ir.lvalue, LocalIRVariable):
                    if new_ir.lvalue.is_storage:
                        if isinstance(new_ir.rvalue, ReferenceVariable):
                            refers_to = new_ir.rvalue.points_to_origin
                            new_ir.lvalue.add_refers_to(refers_to)
                        # Discard Constant and TopLevelVariable
                        # This can happen on yul, like
                        # assembly { var.slot = some_value }
                        # Here we do not keep track of the references as we do not track
                        # such low level manipulation
                        # However we could extend our storage model to do so in the future
                        elif not isinstance(new_ir.rvalue, (Constant, TopLevelVariable)):
                            new_ir.lvalue.add_refers_to(new_ir.rvalue)

    for succ in node.dominator_successors:
        generate_ssa_irs(
            succ,
            dict(local_variables_instances),
            all_local_variables_instances,
            dict(state_variables_instances),
            all_state_variables_instances,
            init_local_variables_instances,
            visited,
        )

    for dominated in node.dominance_frontier:
        generate_ssa_irs(
            dominated,
            dict(local_variables_instances),
            all_local_variables_instances,
            dict(state_variables_instances),
            all_state_variables_instances,
            init_local_variables_instances,
            visited,
        )
```

要点：

1. 对 `Assignment`/`Binary` 且左值为 `LocalIRVariable` 且 `is_storage` 为真时：若右值也是 `ReferenceVariable`，把 `rvalue.points_to_origin` 记入左值的 `refers_to`；否则若右值不是 `Constant`/`TopLevelVariable`，把右值本身记入 `refers_to`。
2. 源码注释说明 Yul 内联汇编直接写槽位（`assembly { var.slot = some_value }`）这类低级操作不追踪引用，只对非 `Constant`/`TopLevelVariable` 的右值记录指向，注释也承认存储模型未来可扩展。
3. 之后沿 `node.dominator_successors` 递归，传入 `dict(local_variables_instances)` 与 `dict(state_variables_instances)` 的浅拷贝——每个支配子树获得独立的变量实例分支，而 `all_*` 与 `visited` 共享。
4. 再沿 `node.dominance_frontier` 递归，同样传浅拷贝；因为 `visited` 共享，同一节点只处理一次，先到先得，支配树路径优先于支配边界路径。

## 4. 数据依赖与污点

### 4.1 is_dependent 的上下文归一与两套字典

原文件 `slither/analyses/data_dependency/data_dependency.py` L55-89：

```python
def is_dependent(
    variable: SUPPORTED_TYPES,
    source: SUPPORTED_TYPES,
    context: Context_types_API,
    only_unprotected: bool = False,
) -> bool:
    """
    If Node is provided as context, the context will be the broader context, either the contract or the function,
    depending on if the node is in a top level function or not

    Args:
        variable (Variable)
        source (Variable)
        context (Contract|Function|Node).
        only_unprotected (bool): True only unprotected function are considered
    Returns:
        bool
    """
    assert isinstance(context, (Contract, Function, Node))
    if isinstance(context, Node):
        func = context.function
        context = func.contract if isinstance(func, FunctionContract) else func

    if isinstance(variable, Constant):
        return False
    if variable == source:
        return True
    context_dict = context.context

    if only_unprotected:
        return (
            variable in context_dict[KEY_NON_SSA_UNPROTECTED]
            and source in context_dict[KEY_NON_SSA_UNPROTECTED][variable]
        )
    return variable in context_dict[KEY_NON_SSA] and source in context_dict[KEY_NON_SSA][variable]
```

要点：

1. `is_dependent(variable, source, context, only_unprotected=False)` 接受 `Contract`/`Function`/`Node` 作为上下文；传 `Node` 时取 `context.function`，若为合约函数则上提到 `func.contract`，顶层函数则保持函数上下文。
2. `Constant` 恒返回 `False`；`variable == source` 恒返回 `True`（自依赖）。
3. `only_unprotected=True` 时查询 `KEY_NON_SSA_UNPROTECTED` 字典，否则查 `KEY_NON_SSA`；判定条件是 `variable` 为键且 `source` 在对应依赖集合中。
4. 函数/合约上下文的这两个字典由闭包转换得出（见 4.3、4.4），查询本身不做递归遍历。

### 4.2 GENERIC_TAINT 与 is_tainted

原文件 `slither/analyses/data_dependency/data_dependency.py` L127-166：

```python
GENERIC_TAINT = {
    SolidityVariableComposed("msg.sender"),
    SolidityVariableComposed("msg.value"),
    SolidityVariableComposed("msg.data"),
    SolidityVariableComposed("tx.origin"),
    SolidityVariableComposed("tx.gasprice"),
}


def is_tainted(
    variable: SUPPORTED_TYPES,
    context: Context_types_API,
    only_unprotected: bool = False,
    ignore_generic_taint: bool = False,
) -> bool:
    """
    If Node is provided as context, the context will be the broader context, either the contract or the function,
    depending on if the node is in a top level function or not

        Args:
        variable
        context (Contract|Function)
        only_unprotected (bool): True only unprotected function are considered
    Returns:
        bool
    """
    assert isinstance(context, (Contract, Function, Node))
    if isinstance(context, Node):
        func = context.function
        context = func.contract if isinstance(func, FunctionContract) else func
    assert isinstance(only_unprotected, bool)
    if isinstance(variable, Constant):
        return False
    compilation_unit = context.compilation_unit
    taints = compilation_unit.context[KEY_INPUT]
    if not ignore_generic_taint:
        taints |= GENERIC_TAINT
    return variable in taints or any(
        is_dependent(variable, t, context, only_unprotected) for t in taints
    )
```

要点：

1. `GENERIC_TAINT` 是五个复合 Solidity 变量的集合：`msg.sender`、`msg.value`、`msg.data`、`tx.origin`、`tx.gasprice`。
2. `is_tainted(variable, context, only_unprotected=False, ignore_generic_taint=False)` 对 `Node` 上下文同样上提到合约或函数；`Constant` 返回 `False`。
3. 污点源取自 `compilation_unit.context[KEY_INPUT]`（各 public/external 函数参数，见 4.3）；除非 `ignore_generic_taint` 为真，否则并入 `GENERIC_TAINT`。
4. 判定为 `variable in taints` 或对任一污点源 `t` 满足 `is_dependent(variable, t, context, only_unprotected)`；注意不带 `ignore_generic_taint` 时每次调用都把 `GENERIC_TAINT` 并回 `taints`，而 `taints` 就是上下文集合本身的引用，属于原地修改。
5. 因此 `is_tainted` 的“污点源”不仅是外部输入参数，还包括五个固定环境量；调用该接口一次后，`KEY_INPUT` 集合会永久包含这五个量。

### 4.3 编译单元、合约与函数级依赖计算入口

原文件 `slither/analyses/data_dependency/data_dependency.py` L345-374：

```python
def compute_dependency(compilation_unit: "SlitherCompilationUnit") -> None:
    compilation_unit.context[KEY_INPUT] = set()
    compilation_unit.context[KEY_INPUT_SSA] = set()

    for contract in compilation_unit.contracts:
        compute_dependency_contract(contract, compilation_unit)


def compute_dependency_contract(
    contract: Contract, compilation_unit: "SlitherCompilationUnit"
) -> None:
    if KEY_SSA in contract.context:
        return

    contract.context[KEY_SSA] = {}
    contract.context[KEY_SSA_UNPROTECTED] = {}

    for function in contract.functions + list(contract.modifiers):
        compute_dependency_function(function)

        propagate_function(contract, function, KEY_SSA, KEY_NON_SSA)
        propagate_function(contract, function, KEY_SSA_UNPROTECTED, KEY_NON_SSA_UNPROTECTED)

        if function.visibility in ["public", "external"]:
            [compilation_unit.context[KEY_INPUT].add(p) for p in function.parameters]
            [compilation_unit.context[KEY_INPUT_SSA].add(p) for p in function.parameters_ssa]

    propagate_contract(contract, KEY_SSA, KEY_NON_SSA)
    propagate_contract(contract, KEY_SSA_UNPROTECTED, KEY_NON_SSA_UNPROTECTED)

```

要点：

1. `compute_dependency` 重置 `KEY_INPUT` 与 `KEY_INPUT_SSA` 为空集合，然后遍历 `compilation_unit.contracts` 调用 `compute_dependency_contract`。
2. `compute_dependency_contract` 以 `KEY_SSA in contract.context` 作为已计算标记提前返回；否则创建 `KEY_SSA` 与 `KEY_SSA_UNPROTECTED` 两个空字典。
3. 对每个函数与修饰器（`contract.functions + list(contract.modifiers)`）：先 `compute_dependency_function(function)`，再把函数级映射经 `propagate_function` 传播到合约映射（普通与未保护两套各一次）。
4. 仅当函数可见性为 `public`/`external` 时，把其参数加入编译单元级 `KEY_INPUT`，把 `parameters_ssa` 加入 `KEY_INPUT_SSA`；因此 `internal`/`private` 函数参数不被视为外部污点源。
5. 最后把合约级映射再经 `propagate_contract` 传播（普通与未保护），供更高层查询使用。

### 4.4 工作队列与反向索引计算传递闭包

原文件 `slither/analyses/data_dependency/data_dependency.py` L389-427：

```python
def _compute_transitive_closure(deps: dict[object, set[object]]) -> None:
    """Compute transitive closure using worklist algorithm.

    Uses a reverse dependency index to efficiently propagate dependencies:
    when node N's dependencies change, only nodes that depend on N need updating.

    Args:
        deps: Dependency graph as adjacency dict, modified in place.
    """
    # Build reverse index: for each node, who depends on it?
    reverse_deps: dict[object, set[object]] = {}
    for key, items in deps.items():
        for item in items:
            if item not in reverse_deps:
                reverse_deps[item] = set()
            reverse_deps[item].add(key)

    worklist = set(deps.keys())
    while worklist:
        node = worklist.pop()
        node_deps = deps.get(node, set())
        for dependent in reverse_deps.get(node, set()):
            new_deps = node_deps - deps[dependent] - {dependent}
            if new_deps:
                deps[dependent] |= new_deps
                for new_dep in new_deps:
                    if new_dep not in reverse_deps:
                        reverse_deps[new_dep] = set()
                    reverse_deps[new_dep].add(dependent)
                worklist.add(dependent)


def transitive_close_dependencies(
    context: Context_types, context_key: str, context_key_non_ssa: str
) -> None:
    """Compute transitive closure of data dependencies."""
    deps = context.context[context_key]
    _compute_transitive_closure(deps)
    context.context[context_key_non_ssa] = convert_to_non_ssa(deps)
```

要点：

1. `_compute_transitive_closure` 先由依赖图建反向索引 `reverse_deps`：每个被依赖项映射到“依赖它的键集合”。
2. 工作队列初始化为全部键（`set(deps.keys())`）；每次弹出一个节点，对其每个依赖者 `dependent` 计算 `node_deps - deps[dependent] - {dependent}`：即只把新增依赖项合并过去，并去掉自身避免自环。
3. 若有新增，`deps[dependent] |= new_deps`，把每个新依赖项的 `reverse_deps` 反向边补上，并把 `dependent` 重新加入工作队列；原地修改字典并迭代至队列为空。
4. `transitive_close_dependencies` 对该上下文键计算闭包，然后 `convert_to_non_ssa(deps)` 写入对应的非 SSA 键；因为 `convert_to_non_ssa` 也会合并同名项，SSA 依赖会折算为源码变量级依赖。
5. 该算法对每个键的每一次新增依赖都会重新入队，最坏情况下多次重访，但避免了完整矩阵式迭代。

### 4.5 逐条 IR 生成依赖与未保护依赖

原文件 `slither/analyses/data_dependency/data_dependency.py` L434-477：

```python
def add_dependency(lvalue: Variable, function: Function, ir: Operation, is_protected: bool) -> None:
    if lvalue not in function.context[KEY_SSA]:
        function.context[KEY_SSA][lvalue] = set()
        if not is_protected:
            function.context[KEY_SSA_UNPROTECTED][lvalue] = set()
    read: list[LVALUE | SolidityVariableComposed] | list[SlithIRVariable]
    if isinstance(ir, Index):
        read = [ir.variable_left]
    elif isinstance(ir, InternalCall) and ir.function:
        read = ir.function.return_values_ssa
    else:
        read = ir.read
    for v in read:
        if not isinstance(v, Constant):
            function.context[KEY_SSA][lvalue].add(v)
    if not is_protected:
        for v in read:
            if not isinstance(v, Constant):
                function.context[KEY_SSA_UNPROTECTED][lvalue].add(v)


def compute_dependency_function(function: Function) -> None:
    if KEY_SSA in function.context:
        return

    function.context[KEY_SSA] = {}
    function.context[KEY_SSA_UNPROTECTED] = {}

    is_protected = function.is_protected()
    for node in function.nodes:
        for ir in node.irs_ssa:
            if isinstance(ir, OperationWithLValue) and ir.lvalue:
                if isinstance(ir.lvalue, LocalIRVariable) and ir.lvalue.is_storage:
                    continue
                if isinstance(ir.lvalue, ReferenceVariable):
                    lvalue = ir.lvalue.points_to
                    if lvalue:
                        add_dependency(lvalue, function, ir, is_protected)
                add_dependency(ir.lvalue, function, ir, is_protected)

    function.context[KEY_NON_SSA] = convert_to_non_ssa(function.context[KEY_SSA])
    function.context[KEY_NON_SSA_UNPROTECTED] = convert_to_non_ssa(
        function.context[KEY_SSA_UNPROTECTED]
    )
```

要点：

1. `add_dependency(lvalue, function, ir, is_protected)` 首次见到某个左值时在 `KEY_SSA` 建集合，未受保护时同时在 `KEY_SSA_UNPROTECTED` 建集合。
2. 读取集合按 IR 类型特殊化：`Index` 只取 `ir.variable_left`（基对象），`InternalCall` 且函数非空时取 `ir.function.return_values_ssa`（被调用函数的返回值），其余取 `ir.read`。
3. 对每个非 `Constant` 的读取变量加入依赖集合；未受保护时也同时写入未保护集合，说明未保护集合是普通集合的子集约束下的副本。
4. `compute_dependency_function` 以 `KEY_SSA in function.context` 作已计算标记；先取 `is_protected = function.is_protected()`，然后对每个节点的每条 `irs_ssa` 操作，若操作带左值：跳过 `is_storage` 的 `LocalIRVariable`，对 `ReferenceVariable` 先按其 `points_to`（非空时）以指向对象调用一次 `add_dependency`，再对 `ir.lvalue` 本身调用一次。
5. 最后把函数级 SSA 依赖经 `convert_to_non_ssa` 转成 `KEY_NON_SSA` 与 `KEY_NON_SSA_UNPROTECTED`；注意 `is_protected` 是按整个函数取一次，同一函数内所有左值共享同一保护状态。

## 5. 未覆盖范围与静态观察

- 未节选但相关：`ExpressionToSlithIR` 的其余分支（普通赋值、单值赋值、标识符、成员访问、索引访问、一元运算、条件表达式、结构体/合约创建、事件调用、低级调用、`TypeConversion` 等）；`convert.py` 的 `integrate_value_gas`、`extract_tmp_call`、`remove_unused`、`find_references_origin`、`convert_constant_types`、`convert_delete`、`_find_source_mapping_references` 等函数实现；`ssa.py` 的 `add_phi_origins`、`update_lvalue`、`copy_ir` 与 `generate_ssa_irs` 在函数级入口的调用方；`data_dependency.py` 的 `propagate_function`、`propagate_contract`、`convert_to_non_ssa` 与 `is_dependent_ssa` 等接口。
- 静态观察：`is_tainted` 在不忽略通用污点时会把 `GENERIC_TAINT` 原地并入编译单元 `KEY_INPUT`；`propagate_type_and_convert_call` 中 `call_gas` 对 `NewContract` 不赋值、重复 `value()` 后者覆盖前者；`RETURN` 补全在访问者构造与 `convert_expression` 两处逻辑不一致；SSA 对外部调用后所有后续仍使用的状态变量递增索引并放 `PhiCallback`；依赖计算对 `InternalCall` 使用被调函数返回值集合、对 `Index` 只取基对象；`is_protected` 以函数粒度决定未保护依赖集合。
- 未执行：未安装或运行 Slither 或 solc；未构造任何合约验证表达式降级、类型传播、SSA Phi 位置、依赖集合或污点判定结果；未测量工作队列闭包的性能。
