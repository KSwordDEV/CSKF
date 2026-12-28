# hashcat 攻击方式（R-CRY-13，含 R-KALI-068 补写）

- 服务：离线哈希破解（hashcat 攻击模式） ｜ 端口：— ｜ 动作：字典/规则、掩码、组合与混合攻击、优化内核与输出/结果过滤 ｜ 工具：`hashcat` ｜ 适用系统与版本：hashcat 7.x（Linux/Windows/macOS，需 OpenCL/CUDA 后端） ｜ 前提：已获授权哈希与合法字典；本机已装好 OpenCL/CUDA 计算后端；`-O` 会限制口令最大长度 ｜ 占位符：`<HASHFILE>`、`<WORDLIST>`、`<RULE_FILE>`、`<OUT>` ｜ 证据状态：文档核对（含 R-KALI-068 补写）

## 字典与规则

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST>`
条件：已知口令习惯（常见口令、年份、组织名）时用字典攻击；本卡破解命令在无后端环境未实际执行。
作用：`-a 0` 字典攻击，`-m 0` 选择哈希模式（0=MD5），`<HASHFILE>` 为哈希文件，`<WORDLIST>` 为字典。

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> -r <RULE_FILE>`
条件：需要在字典词上叠加规则变换（追加年份、首字母大写、leet 替换等）时使用。
作用：`-r` 加载规则文件（如 `best64.rule`），对每个字典词按规则生成候选。

## 掩码与组合

`hashcat -a 3 -m 0 <HASHFILE> '?l?l?l?l?l?l'`
条件：已知字符集与长度或口令规律时用掩码攻击。
作用：`-a 3` 掩码攻击；`?l` 小写、`?u` 大写、`?d` 数字、`?s` 符号、`?a` 全部；单引号避免 shell 展开 `?`。

`hashcat -a 3 -m 0 <HASHFILE> '?u?l?l?l?l?d?d' -i`
条件：长度不确定、希望按长度递增尝试时使用。
作用：`-i` 开启增量长度模式，需用 `--increment-min/--increment-max` 限定范围。

`hashcat -a 1 -m 0 <HASHFILE> <WORDLIST> <WORDLIST>`
条件：疑似口令由两个词拼接时用组合攻击。
作用：`-a 1` 组合攻击，把两个字典的词两两拼接。

`hashcat -a 6 -m 0 <HASHFILE> <WORDLIST> '?d?d?d?d'`
条件：疑似「字典词 + 4 位数字后缀」时使用。
作用：`-a 6` 混合攻击（字典 + 掩码）；`-a 7` 则是掩码 + 字典。

## 查看结果与保存

`hashcat -m 0 --show <HASHFILE>`
条件：查看 potfile 中已破解的哈希与口令时使用。
作用：`--show` 打印已恢复的口令，`-m` 需与破解时一致。

`hashcat -m 0 --potfile-path test.potfile --show <HASHFILE>`
条件：使用独立 potfile、避免污染默认 `~/.hashcat/hashcat.potfile` 时使用。
作用：`--potfile-path` 指定 potfile 路径，读取都针对该文件。

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> -o <OUT>`
条件：需要把破解结果另存文件时使用。
作用：`-o`/`--outfile` 指定结果输出文件（等价长选项）。

## 混合攻击、优化与输出过滤（R-KALI-068 补写）

以下参数按 hashcat 官方帮助/文档与 Debian `hashcat(1)` 手册核对，未在本机重新执行（文档核对）；只对自有或授权哈希运行，命中结果与 outfile 可能含明文口令，按敏感材料保护。

`hashcat -a 7 -m 0 <HASHFILE> '?d?d' <WORDLIST>`
条件：疑似「2 位数字前缀 + 字典词」（掩码 + 字典）时使用；`-a 7` 的参数顺序是掩码在前、字典在后，与 `-a 6`（字典 + 掩码）相反。
作用：`-a 7` 为 Hybrid Mask + Wordlist，先用掩码 `'?d?d'` 再用 `<WORDLIST>` 拼接生成候选；`-m 0` 指定哈希模式；shell 中 `?` 需加引号防通配符展开。
`hashcat -a 3 -m 0 -1 '?l?d?u' <HASHFILE> '?1?1?1?1'`
条件：掩码需要混合自定义字符集时使用；`-1` 定义自定义字符集 `?1`，在掩码中用 `?1` 引用。
作用：`-1/--custom-charset1` 定义 `?1`（这里为小写、数字、大写字符集），掩码 `'?1?1?1?1'` 使用该字符集生成候选；`-2`–`-4` 可定义更多自定义集；只使用 `-1` 定义但掩码未写 `?1` 不会生效。
`hashcat -a 0 -m 0 -O <HASHFILE> <WORDLIST>`
条件：追求更高速度且已确认口令长度不超过所选模式的优化内核长度上限时使用；长口令可能被拒绝/跳过，不能覆盖长口令的测试不要加 `-O`。
作用：`-O/--optimized-kernel-enable` 启用优化内核以提高速度，代价是限制密码最大长度（不同哈希模式上限不同，以 `hashcat --help`/模式说明为准）；不改变哈希模式与字典内容。
`hashcat -a 0 -m 0 -p : <HASHFILE> <WORDLIST> -o <OUT>`
条件：哈希列表与输出文件使用特定分隔符时使用；默认分隔符为冒号 `:`，可显式写 `-p :` 或按数据换成其他单字符。
作用：`-p/--separator` 设置 hashlist 与 outfile 字段分隔符；分隔符须与哈希文件中的 `hash:salt` / `user:hash` 布局一致，否则会无法加载或解析错误；`-o <OUT>` 写出结果文件。
`hashcat -m 0 --show --username <HASHFILE>`
条件：哈希文件中每行带 `用户名:哈希` 前缀，需要从 potfile 查看已破解结果时使用。
作用：`--username` 让 hashcat 忽略哈希文件中的用户名前缀（推荐与 `--show`/`--left` 一起用）；`--show` 对比 potfile 显示已破解条目；查看未破解条目改用 `--left`。
`hashcat -m 0 --left <HASHFILE>`
条件：需要列出仍未破解的哈希条目时使用；`--left` 对比哈希列表与 potfile，输出未破解哈希。
作用：`--left` 显示未命中项（哈希列表与 potfile 对比）；hashcat **没有 `--right` 选项**；若要对左右字典应用单条规则，使用 `-j/--rule-left`（左字典单规则）与 `-k/--rule-right`（右字典单规则），例如：
`hashcat -a 1 -m 0 -j 'c' -k '$1' <HASHFILE> <WORDLIST> <WORDLIST>`
条件：组合攻击时需要给左、右两个字典各加一条简单规则（如左词首字母大写、右词追加 `1`）时使用。
作用：`-j 'c'` 对左字典每个词应用单规则，`-k '$1'` 对右字典每个词应用单规则；与 `-r <RULE_FILE>` 加载整份规则文件互补；结果同样可用 `-o <OUT>` 保存。

## 攻击方式选择

- 已知口令习惯（年份、公司名、常见口令）→ 字典 + 规则。
- 已知长度与字符集 → 掩码；未知长度用 `-i` 增量。
- 两个词拼接 → 组合；词 + 数字后缀 → 混合（`-a 6`）。
- 没有线索时先跑小字典，再扩规则；盲目 8 位全字符集代价高。

## 预期输出与失败分支

- `hashcat --help` 的示例行给出各攻击方式语法，例如 `Wordlist + Rules | MD5 | hashcat -a 0 -m 0 example0.hash example.dict -r rules/best64.rule`、`Brute-Force | MD5 | hashcat -a 3 -m 0 example0.hash ?a?a?a?a?a?a`。
- 运行时状态行给出 `Status`（`Running`/`Exhausted` 等）；命中后 `--show` 输出 `哈希:口令` 形式的条目。
- `Exhausted`：字典/掩码跑完未命中；换字典或放宽掩码。
- `No OpenCL, HIP or CUDA compatible platform found`：本机后端缺失，装 OpenCL 运行库或改用 john（见 [John用法.md](John用法.md)、[hashcat运行管理.md](hashcat运行管理.md)）。
- `Token length exception`：哈希长度与该模式期望不符。
- `--increment` 不生效：掩码中需包含可变长度的占位，且用 `-i` 正确配 `--increment-min/max`。
- `-a 7` 结果异常或未按预期拼接：`-a 7`（掩码 + 字典）的参数顺序应为 `<HASHFILE> '?d?d' <WORDLIST>`；`-a 6`（字典 + 掩码）则是 `<HASHFILE> <WORDLIST> '?d?d?d?d'`；两者顺序写反会生成不同候选或报错。
- `-1 '?l?d?u'` 不生效或报 `?1` 模板错误：`-1` 定义自定义字符集后，掩码中必须使用 `?1`（可定义 `-1`–`-4` 并在掩码中引用 `?1`–`?4`）；只定义未引用不会改变掩码，shell 中的 `?` 要加单引号。
- `-O` 后长口令未被尝试或候选被跳过：`-O/--optimized-kernel-enable` 启用优化内核会限制最大密码长度（各模式上限不同）；需覆盖长口令时去掉 `-O`，先核对模式支持的最大长度与字典词长。
- `-p` 分隔符错误导致 `No hashes loaded` 或字段解析错误：默认分隔符为 `:`；`-p` 接受单个字符并同时影响 hashlist 与 outfile，须与哈希文件中的 `hash:salt`/`user:hash` 布局一致；`-o <OUT>` 路径不可写会保存失败。
- `--username` 或 `--left`/`--show` 结果不符：`--show` 列已破解、`--left` 列未破解，`--username` 忽略 `用户名:` 前缀（推荐与两者一起用）；hashcat 没有 `--right` 选项，左右字典单规则使用 `-j/--rule-left` 与 `-k/--rule-right`；自定义 potfile 查询时同时带 `--potfile-path`。

## 对应检测观测

- 离线行为不触达目标；重点是获取哈希的来源动作与样本授权范围。`-o <OUT>` 与 potfile 含已恢复明文，`--show`/`--left` 只读取本地哈希列表与 potfile，不接触目标网络；`-O` 提升速度同时可能跳过超长候选，需在授权范围内记录参数。

## 来源与许可

- 语法核对依据 hashcat 7.x `--help` 与官方 wiki，破解执行说明为文档核对；hashcat 采用 MIT 许可。
- 来源：hashcat 官方帮助与选项表（`-a 7`、`-1/--custom-charset1`、`-O/--optimized-kernel-enable`、`-p/--separator`、`-j/--rule-left`、`-k/--rule-right`、`--left`、`--username`、`-o/--outfile`），<https://github.com/hashcat/hashcat/blob/master/docs/hashcat-help.md>；hashcat wiki，<https://hashcat.net/wiki/doku.php?id=hashcat>；Debian `hashcat(1)` 手册，<https://manpages.debian.org/testing/hashcat/hashcat.1.en.html>；取得 2026-12-28；R-KALI-068 补写命令为文档核对，仅核对参数与行为，未复制源码；许可按上游仓库。
