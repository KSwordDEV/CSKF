# YARA 原子提取、AC 自动机与 PE 模块源码拆解

对应归档原文：
- [`../上游原文/yara/atoms.c`](../上游原文/yara/atoms.c)（1,563 行，提交 `4d25502506a3681f85ca7f281324878654512484`）
- [`../上游原文/yara/ahocorasick.c`](../上游原文/yara/ahocorasick.c)（863 行，同提交）
- [`../上游原文/yara/pe.c`](../上游原文/yara/pe.c)（4,524 行，同提交）

## 1. `atoms.c`：为什么同样能匹配的规则速度相差百倍

### 1.1 启发式质量评分（L106–L202）
- **L106 `yr_atoms_heuristic_quality(YR_ATOMS_CONFIG* config, YR_ATOM* atom)`**：对长度 `<= YR_MAX_ATOM_LENGTH`（4 字节）的候选原子打分。
  - 算法统计原子内不同字节的种类，对 `0x00`、`0xFF`、`0x20` 等高频填充字节以及全小写字母/重复字节施加惩罚，鼓励选择字节多样性高、非零、非全 ASCII 空白的片段。
  - **L201 最终换算公式**：`return YR_MAX_ATOM_QUALITY - 22 * YR_MAX_ATOM_LENGTH + quality;`。当原子长度不足 4 字节时，由于每少一字节就少了对应正权重，总分显著下降，编译器据此优先挑选 4 字节高熵切片。
- **L254 `yr_atoms_table_quality`**：当用户提供基于样本语料统计的字节频率表时，用查表方式替代固定启发式，适合针对特定文件格式（如大量压缩包或固件镜像）优化扫描性能。
- **L310 `yr_atoms_min_quality`**：计算一条原子链表中的**最低分**。当规则使用 `nocase`、`wide` 或正则分支 `|` 时，会生成多个原子；只要其中一个原子质量极低，整组原子的质量就由该最低分决定。

### 1.2 字符串与正则原子提取入口（L888、L1315、L1404）
- **L1404 `yr_atoms_extract_from_string`**：对定长字面量字符串滑动窗口扫描，选出质量分最高的连续 4 字节原子作为 AC 入口；若带 `nocase`，则生成大小写组合的原子集合；若带 `wide`，则按 UTF-16LE（交错 `0x00`）生成原子，这也解释了为何纯 ASCII 的 `wide` 字符串天然原子质量略低于普通字符串。
- **L888 `_yr_atoms_extract_from_re` 与 L1315 `yr_atoms_extract_from_re`**：遍历正则表达式的 AST（串联、交替、重复、字符类），在安全不漏报的前提下抽取必经字面量切片。若正则写成 `/.*foo|a/`，因为右侧分支 `a` 只有 1 字节，整体原子质量会被拉至极低。

## 2. `ahocorasick.c`：多模式初筛自动机

- **L731 `yr_ac_automaton_create`**：在 `YR_ARENA` 内存池中创建自动机结构与根节点，确保编译产物可直接序列化为 `.yarc` 预编译规则文件。
- **L781 `yr_ac_add_string`**：将 `atoms.c` 提取出的所有原子插入自动机的状态转换树，并把对应的 `YR_STRING` 指针与偏移修正信息（`backtrack`）记录到匹配节点中。扫描命中原子后，引擎依据 `backtrack` 回退到字符串理论起始偏移再做完整字节校验。
- **L846 `yr_ac_compile` 与 L217 `_yr_ac_create_failure_links`**：通过 BFS 遍历状态树计算每个状态的失败指针（失配时无需回退输入流指针，直接跳转到最长真后缀状态），最后将转换表压缩为紧凑数组，支撑单次线性扫盘同时匹配数千条规则。

## 3. `pe.c`：结构化 PE 检测能力

- **L2749 `define_function(imphash)`**：遍历 PE 导入表（`IMAGE_IMPORT_DESCRIPTOR`），对每个导入 DLL 名去掉常见扩展名并转小写，序号导入映射为标准函数名，全部拼接后计算 MD5。攻击者仅重命名文件或修改非导入区字节时，`imphash` 往往保持不变；但改用动态 API 解析（`GetProcAddress`）或重新排序导入表即可改变 `imphash`。
- **L2974 `define_function(imports)`**：提供多态重载，支持精确匹配 `pe.imports("kernel32.dll", "VirtualAllocEx")` 或正则匹配，比在原始字节里搜 ASCII 字符串更能抵抗伪造字符串干扰。
- **L3485 `define_function(calculate_checksum)`**：按 PE 可选头标准算法重算文件校验和，可用于对比 `pe.checksum` 字段以识别被二次修补或篡改但未更新校验和的二进制文件。
- **L3558 `define_function(rva_to_offset)`**：依据节表（`VirtualAddress` / `PointerToRawData`）将虚拟地址映射到文件偏移，配合 `uint32(pe.rva_to_offset(...))` 可精准读取入口点或导出表内容。
- **L3578 `begin_declarations`**：集中声明 `pe` 模块向 YARA 规则暴露的全部字段（`machine`、`number_of_sections`、`timestamp`、`entry_point`、`sections[]`、`signatures[]`）与函数签名，是编写 PE 结构规则的权威索引。
