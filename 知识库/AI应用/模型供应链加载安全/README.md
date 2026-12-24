# 模型供应链加载安全（R-AUDIT-53）

范围：模型权重与 pickle/序列化格式在加载期的代码执行风险、加载器与反序列化前提、签名与哈希校验、PyTorch 版本差异与检测观测。本文面向自有模型仓库与隔离授权环境，不写针对真实第三方模型托管平台或生产部署的投毒、分发步骤。

证据状态：**静态摘录**。本文逐行核对 PyTorch v2.6.0 上游源码与许可，未在本机构造恶意权重、未执行反序列化利用代码，未运行任何检测引擎或统计真实误报率。

## 1. 机制与材料拆解

### 1.1 加载入口与版本差异：`torch.load` 的 `weights_only` 默认值

上游文件：[torch/serialization.py](上游原文/PyTorch-v2.6.0/torch/serialization.py)（PyTorch v2.6.0，commit `1eba9b3aa3c43f86f4a2c807ac8e12c4a7767340`）。

- 版本变更条款：`UNSAFE_MESSAGE`（第 88–93 行）原文摘录：`"In PyTorch 2.6, we changed the default value of the `weights_only` argument in `torch.load` from `False` to `True`. Re-running `torch.load` with `weights_only` set to `False` will likely succeed, but it can result in arbitrary code execution. Do it only if you got the file from a trusted source."` 这是 2.5.x → 2.6.0 的核心行为差异，旧检查点因含非张量对象而失败时，不能靠盲目传 `weights_only=False` 绕过。
- 默认值推断：`_default_to_weights_only(pickle_module)`（第 101–103 行）仅返回 `pickle_module is None and not is_fbcode`；`load()`（第 1219、1375–1378 行）在 `weights_only is None` 时调用它。也就是说，显式传自定义 `pickle_module` 会改变默认安全级别。
- 环境变量覆盖：`load()` 第 1380–1405 行读取 `TORCH_FORCE_WEIGHTS_ONLY_LOAD` 与 `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD`（真值集合 `["1", "y", "yes", "true"]`）；两者同时设置抛 `RuntimeError`。前者强制 `True`；后者只在调用点**未显式**传 `weights_only` 时把值改为 `False` 并发出 `UserWarning`，原文：`"since the `weights_only` argument was not explicitly passed to `torch.load`, forcing weights_only=False."` 该环境变量是灰度排查与攻击面回退点。
- 参数互斥与分支：`load()` 第 1407–1414 行规定 `weights_only=True` 时禁止指定 `pickle_module`，否则 `RuntimeError`；`weights_only=False` 且未指定 `pickle_module` 时回落到标准库 `pickle`。第 1433–1446 行显示 TorchScript zip 归档会分派到 `torch.jit.load`，且与 `weights_only=True` 互斥；第 1460–1497 行显示 zip 归档与新格式之外的 legacy 格式在 `weights_only=True` 下都切到 `_weights_only_unpickler`。

### 1.2 白名单反序列化：`_weights_only_unpickler` 的拦截边界

上游文件：[torch/_weights_only_unpickler.py](上游原文/PyTorch-v2.6.0/torch/_weights_only_unpickler.py)（同版本同 commit）。

- 硬阻断模块：`_blocklisted_modules`（第 77–84 行）列出 `sys`、`os`、`posix`、`nt`，注释原文：`"# modules in this list are never allowed, even if the user attempts to allowlist functions/classes from them"`。
- `Unpickler.load()`（第 301–366 行）逐字节读操作码，遇 `GLOBAL`（第 325 行）时调 `_read_global_instruction` 取 `module.name`，依次比对阻断表、内置 `_get_allowed_globals()` 与用户 `_get_user_allowed_globals()`；第 361–366 行摘录：`"Unsupported global: GLOBAL {full_path} was not an allowed global by default. Please use `torch.serialization.add_safe_globals([{name}])` or the `torch.serialization.safe_globals([{name}])` context manager to allowlist this global if you trust this class/function."`
- 白名单扩容与预检：`serialization.py` 第 266–377 行的 `clear_safe_globals`、`add_safe_globals`、`safe_globals` 上下文与 `get_unsafe_globals_in_checkpoint` 均委托该模块（第 89–119、129、173、236 行 `get_globals_in_pkl`）。`get_unsafe_globals_in_checkpoint` 可在加载前列出检查点里的 `GLOBAL`，用于离线审查白名单缺口。
- 残余前提：`weights_only=True` 约束的是 `GLOBAL` 与重建路径，不是内容签名；把不可信类加入 `safe_globals`、以 `weights_only=False` 加载、自定义 `pickle_module` 或用 `dill`/`cloudpickle` 序列化的检查点，都把执行权交回反序列化过程。因此加载器配置与来源校验必须同时成立。

### 1.3 签名、哈希与格式降风险

- 加载前校验：对 `<MODEL_FILE>` 在只读副本上核对发行方提供的 SHA-256 与分离签名（如 GPG/Sigstore 签名与证书身份），校验失败即停止，不进入 Python 进程；哈希校验只证明字节一致，不证明发布者可信，签名身份要与预期发布者绑定。
- 格式选择：优先只含张量数据的无代码权重格式（如 safetensors），减少 pickle `GLOBAL`/`REDUCE` 语义面；仍需核对张量名、形状、dtype 与总量上限，防止异常内存分配。
- 运行前提：加载器在独立低权限服务账号、无生产凭据与受限出网环境中执行；`<MODEL_CACHE_DIR>` 与 `<MODEL_DIR>` 设为只读挂载，禁止运行期回写后再次加载。校验与配置是防御前提，不替代第 2 节的观测。

### 1.4 调用路径与失败分支对照

| 调用方式与前提 | `weights_only` 实际值 | 序列化后端 | 结果与安全含义 |
| --- | --- | --- | --- |
| PyTorch 2.5.x，`torch.load(<MODEL_FILE>)`，未传 `weights_only` | `False`（见 `UNSAFE_MESSAGE` 对 2.6 变更的记述） | 标准 `pickle` | 检查点中的任意 `GLOBAL`/`REDUCE` 按普通 pickle 语义执行 |
| PyTorch 2.6.0，`torch.load(<MODEL_FILE>)`，未传 `pickle_module` | `True`（`_default_to_weights_only`） | `_weights_only_unpickler` | 仅允许内置白名单与用户显式放行对象；非白名单 `GLOBAL` 抛 `UnpicklingError` |
| 显式 `weights_only=False` 或 `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1` 且调用点未显式传参 | `False` | `pickle` 或指定 `pickle_module` | 返回 `UserWarning`；攻击面等同普通 pickle，须以可信来源为前提 |
| `TORCH_FORCE_WEIGHTS_ONLY_LOAD=1`（即使调用点写了 `False`） | `True` | `_weights_only_unpickler` | 可在灰度期统一收紧默认策略；与上一个环境变量同时设置抛 `RuntimeError` |
| `weights_only=True` 且传入自定义 `pickle_module`，或传入 TorchScript zip | 无有效加载路径 | 无 | 分别触发第 1407–1411 与 1440–1444 行的 `RuntimeError`，须改用受控转换流程 |

失败分支处置顺序：出现 `Weights only load failed` 时，先核对权重来源与哈希/签名，再用 `get_unsafe_globals_in_checkpoint(<MODEL_FILE>)` 列出非白名单 `GLOBAL`；若仅含自有类，按最小范围使用 `safe_globals` 上下文临时放行并在退出时自动撤销（第 111–119 行 `__enter__`/`__exit__` 分别调用 `_add_safe_globals` 与 `_remove_safe_globals`）；仅在确认可信且完成隔离评审后才考虑 `weights_only=False`，不把关闭保护作为默认修复手段。

### 1.5 加载前静态核对示例（只读，不执行权重）

```bash
# 用途：只读取 <MODEL_FILE> 中的 pickle GLOBAL 列表与哈希，不执行反序列化的对象构造。
# 前提：固定 PyTorch 2.6.0 环境；<MODEL_FILE> 为只读副本，非生产路径。
sha256sum <MODEL_FILE>
python -c 'import sys, torch.serialization as s; print(s.get_unsafe_globals_in_checkpoint(sys.argv[1]))' <MODEL_FILE>
```

条件：仅在隔离只读副本上执行，输出中的 `GLOBAL` 逐项与白名单和发布者清单核对；命令不连接外部地址、不加载模型参数到显存。
检测/噪声：输出为空表示默认白名单未见缺口；出现 `sys.*`/`os.*`/`posix.*`/`nt.*` 会被 `_blocklisted_modules` 拒绝，出现其他自定义类需人工批准，不能自动加入全局 `add_safe_globals`。

## 2. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 模型缓存目录出现新权重或序列化文件 | 文件完整性监控对 `<MODEL_DIR>`、`<MODEL_CACHE_DIR>` 的 `path`、`old_hash`、`new_hash`、`user`；Sysmon EID 11 `TargetFilename`、`ProcessGuid` | 正常模型训练、缓存冷启动、依赖包安装都会写入同类文件；须与发布清单和签名校验结果关联 | 写卡时核对 |
| 加载器以 `weights_only=False` 或强制环境变量运行 | 进程命令行（Sysmon EID 1 `CommandLine`、`Image`、`ParentProcessGuid`）出现 `weights_only=False`、`TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD`；应用日志出现对应 `UserWarning` | 旧版检查点迁移与内部可信模型调试同样会显式关闭；按进程白名单与资产分组降噪 | 写卡时核对 |
| 反序列化白名单被异常扩容 | 应用启动脚本或审计记录中出现 `add_safe_globals`、`safe_globals`、`pickle_module`；`get_unsafe_globals_in_checkpoint` 输出非预期 `GLOBAL` | 合法自定义类检查点需要有限白名单；须核对类名与发布者 | 写卡时核对 |
| 加载期异常执行或出网 | `pickle.UnpicklingError` / `Weights only load failed` 异常栈（拦截信号）；Sysmon EID 3 `DestinationIp`、`DestinationPort`、`Image`，EID 10 对 `<TOKEN_FILE>` 的读取 | 异常栈是**拦截**而非成功执行证据；模型下载器、许可证联网校验、遥测上报会产生相似进程外连 | 写卡时核对 |

核对清单（仅隔离靶场逐项确认，不写实测结论）：

- [ ] 固定上游版本并记录 commit；核对 `torch.load` 默认 `weights_only` 行为与环境变量覆盖方向。
- [ ] 对测试权重记录 `<MODEL_FILE>` 的 SHA-256 与签名身份；确认校验在加载前、只读副本上完成。
- [ ] 用 `get_unsafe_globals_in_checkpoint` 离线列出 `GLOBAL`，逐项确认是否存在 `sys`/`os`/`posix`/`nt` 或未授权类。
- [ ] 记录加载进程账号、命令行参数、允许出网范围与缓存目录权限；确认无生产凭据暴露给加载进程。
- [ ] 核对上表字段在本机Sysmon/文件审计配置中是否真实落盘；ATT&CK ID 写卡时核对，不凭猜测回填。

### 2.1 误报治理与证据边界

- 拦截日志与成功利用不能互换：`pickle.UnpicklingError: Weights only load failed` 说明 `_weights_only_unpickler` 已拒绝非白名单 `GLOBAL`，应记为「拦截」；只有同时观察到异常进程创建、异常子进程或计划外出网，才进入事件调查流程。
- 正常 MLOps 管线频繁拉取与校验模型，文件落盘、HTTP 下载、缓存写入均属高频行为；先用发布者签名、固定摘要和资产清单做白名单，再看进程树与出网目标。
- 本文未记录本机载荷执行输出、误报率或命中次数；任何回填为 `靶场实测` 的结论须另附隔离靶场原始日志与脱敏副本，见 [数据契约](../../../项目文档/数据契约.md)。

## 3. 来源与许可

- 上游项目：PyTorch，tag `v2.6.0`，固定 commit `1eba9b3aa3c43f86f4a2c807ac8e12c4a7767340`，来源 `https://github.com/pytorch/pytorch`；取得时间 2026-12-24；许可 BSD-3-Clause 类（多权利人条款，见归档 `LICENSE`），**独立归档，不并入自写 MIT 内容**。
- 库内归档：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[LICENSE](上游原文/PyTorch-v2.6.0/LICENSE)、[torch/serialization.py](上游原文/PyTorch-v2.6.0/torch/serialization.py)、[torch/_weights_only_unpickler.py](上游原文/PyTorch-v2.6.0/torch/_weights_only_unpickler.py)。
- 本文为项目原创补写，采用 MIT 许可；适用条件：只用于自有或授权隔离环境中的模型加载审查，不对真实第三方部署执行投毒或加载攻击。证据状态：**静态摘录**（基于上述固定版本源码逐点摘录与机制推导）。
