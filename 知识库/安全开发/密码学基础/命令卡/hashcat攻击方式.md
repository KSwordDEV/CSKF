# hashcat 攻击方式（R-CRY-13）

- 服务：离线哈希破解（hashcat 攻击模式） ｜ 端口：— ｜ 动作：字典/规则、掩码、组合与混合攻击，查看结果 ｜ 工具：`hashcat` ｜ 适用系统与版本：hashcat 7.x（Linux/Windows/macOS，需 OpenCL/CUDA 后端） ｜ 前提：已获授权哈希与合法字典；本机已装好 OpenCL/CUDA 计算后端 ｜ 占位符：`<HASHFILE>`、`<WORDLIST>`、`<RULE_FILE>`、`<OUT>` ｜ 证据状态：文档核对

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

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --outfile <OUT>`
条件：需要把破解结果另存文件时使用。
作用：`--outfile` 指定结果输出文件。

## 攻击方式选择

- 已知口令习惯（年份、公司名、常见口令）→ 字典 + 规则。
- 已知长度与字符集 → 掩码；未知长度用 `-i` 增量。
- 两个词拼接 → 组合；词 + 数字后缀 → 混合（`-a 6`）。
- 没有线索时先跑小字典，再扩规则；盲目 8 位全字符集代价高。

## 预期输出与失败分支

- `hashcat --help` 的示例行给出各攻击方式语法，例如 `Wordlist + Rules | MD5 | hashcat -a 0 -m 0 example0.hash example.dict -r rules/best64.rule`、`Brute-Force | MD5 | hashcat -a 3 -m 0 example0.hash ?a?a?a?a?a?a`。
- 运行时状态行给出 `Status`（`Running`/`Exhausted` 等）；命中后 `--show` 输出 `<哈希>:<口令>`。
- `Exhausted`：字典/掩码跑完未命中；换字典或放宽掩码。
- `No OpenCL, HIP or CUDA compatible platform found`：本机后端缺失，装 OpenCL 运行库或改用 john（见 [John用法.md](John用法.md)、[hashcat运行管理.md](hashcat运行管理.md)）。
- `Token length exception`：哈希长度与该模式期望不符。
- `--increment` 不生效：掩码中需包含可变长度的占位，且用 `-i` 正确配 `--increment-min/max`。

## 对应检测观测

- 离线行为不触达目标；重点是获取哈希的来源动作与样本授权范围。

## 来源与许可

- 语法核对依据 hashcat 7.x `--help` 与官方 wiki，破解执行说明为文档核对；hashcat 采用 MIT 许可。
