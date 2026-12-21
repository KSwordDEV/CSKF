# hashcat 攻击方式（R-CRY-13）

- 适用系统与版本：Linux/Windows/macOS；hashcat v7.1.2（Kali Rolling 2026.3）。本机实测无 OpenCL/CUDA，只能查看帮助与示例，**以下攻击命令为文档核对**。
- 前提：已获得授权哈希与合法字典；先装好计算后端（见 [hashcat运行管理.md](hashcat运行管理.md)）。
- 占位符：`<HASHFILE>`、`<WORDLIST>`、`<RULE_FILE>`、`<MASK>`。
- 证据状态：攻击方式语法与 `--example-hashes` 输出为靶场实测（`work/redteam/lab-20261223/raw9.txt` 第 4–6 行）；具体跑破解为文档核对（`raw3.txt` 第 37–55 行提示 `No OpenCL`）。

## 字典与规则

```bash
# -a 0 字典攻击；-m 指定模式；-r 加载规则文件（如 best64.rule）
hashcat -a 0 -m 0 <HASHFILE> <WORDLIST>
hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> -r <RULE_FILE>
# 规则生成是确定性变换（追加年份、首字母大写、leet 替换等），可在 CPU 字典阶段先跑 john --rules
```

实测 `hashcat --help` 给出的示例行：`Wordlist + Rules | MD5 | hashcat -a 0 -m 0 example0.hash example.dict -r rules/best64.rule`。

## 掩码与组合

```bash
# -a 3 掩码攻击；?l 小写、?u 大写、?d 数字、?s 符号、?a 全部；-i 开启增量长度
hashcat -a 3 -m 0 <HASHFILE> '?l?l?l?l?l?l'
hashcat -a 3 -m 0 <HASHFILE> '?u?l?l?l?l?d?d' -i
# -a 1 组合攻击：把两个字典拼在一起
hashcat -a 1 -m 0 <HASHFILE> <WORDLIST> <WORDLIST>
# -a 6/-a 7 混合：字典 + 掩码 或 掩码 + 字典
hashcat -a 6 -m 0 <HASHFILE> <WORDLIST> '?d?d?d?d'
```

实测 `--help` 示例：`Brute-Force | MD5 | hashcat -a 3 -m 0 example0.hash ?a?a?a?a?a?a`；`Combinator | MD5 | hashcat -a 1 -m 0 example0.hash example.dict example.dict`。

## 查看结果与恢复

```bash
# --show 打印已破解的哈希与口令；配合 -m 指定模式
hashcat -m 0 --show <HASHFILE>
# --potfile-path 指定 potfile，避免污染默认 ~/.hashcat/hashcat.potfile
hashcat -m 0 --potfile-path lab.potfile --show <HASHFILE>
# --outfile 把结果另存
hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --outfile cracked.txt
```

## 攻击方式选择

- 已知口令习惯（年份、公司名、常见口令）→ 字典 + 规则。
- 已知长度与字符集 → 掩码；未知长度用 `-i` 增量。
- 两个词拼接 → 组合；词 + 数字后缀 → 混合（`-a 6`）。
- 没有线索时先跑小字典，再扩规则；盲目 8 位全字符集代价高。

## 失败输出与下一分支

- `Exhausted`：字典/掩码跑完未命中；换字典或放宽掩码。
- `No OpenCL, HIP or CUDA compatible platform found`：本机后端缺失，装 OpenCL 或改用 john。
- `--increment` 不生效：掩码中需包含可变长度的占位，且用 `-i` 正确配 `--increment-min/max`。

## 对应检测观测

- 离线行为不触达目标；重点是获取哈希的来源动作与样本授权范围。

## 来源与许可

- 语法来自 hashcat v7.1.2 `--help` 实测；破解执行说明依官方 wiki，文档核对。MIT 许可。
