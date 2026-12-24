# 密码学攻击与 CTF：上游原文清单

本目录归档 CTF Wiki 中文版密码学章节中与五类经典攻击直接相关的 6 个 Markdown 源文件与许可证：Padding Oracle、CBC 字节反转、填充方案差异、RSA 模数相关攻击（含共模与非互素）、哈希长度扩展、伪随机数生成器分类与问题。

## 来源、固定版本与许可

| 项 | 内容 |
| --- | --- |
| 来源项目 | `ctf-wiki/ctf-wiki` |
| 来源 URL | `https://github.com/ctf-wiki/ctf-wiki` |
| 固定提交 | commit `197f49fafc7fc5b22b332f1bd1ce8e2dd27d4027`（2026-12-07T18:42:20+11:00，默认分支浅克隆获取） |
| 取得时间 | 2026-12-24 |
| 许可 | CC BY-NC-SA 4.0（Attribution-NonCommercial-ShareAlike 4.0 International），见 [LICENSE](ctf-wiki/LICENSE) |
| 归档方式 | 保留上游相对路径复制，未修改正文与换行；逐文件哈希见 [SHA256SUMS.txt](SHA256SUMS.txt) |

CTF Wiki 为 **CC BY-NC-SA 4.0（非 MIT、含非商业与相同方式共享条款）**，**独立归档，不并入自写 MIT 内容**。主文档只做短句摘录、行号定位与独立中文机制说明；引用与再分发须遵守署名、非商业与相同方式共享条件。

## 文件说明

| 库内文件 | 上游路径 | 内容要点 |
| --- | --- | --- |
| [padding-oracle-attack.md](ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md) | `docs/zh/docs/crypto/blockcipher/mode/padding-oracle-attack.md` | 攻击前提（PKCS5 Padding、CBC、可拦截密文、可获得 padding 是否正确反馈，第 5–18 行）、逐字节恢复中间值原理（第 20–51 行）、HITCON Secret Server 变形案例（第 55–129 行） |
| [cbc.md](ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/cbc.md) | `docs/zh/docs/crypto/blockcipher/mode/cbc.md` | CBC 加解密流程与 IV 要求（第 1–48 行）；字节反转攻击（修改 `C_n` 使下一明文块变为目标值，第 52–70 行）；Padding Oracle 小节（第 165 行起） |
| [padding.md](ctf-wiki/docs/zh/docs/crypto/blockcipher/mode/padding.md) | `docs/zh/docs/crypto/blockcipher/mode/padding.md` | 填充不正确会抛异常这一侧信道来源（第 7 行）；PKCS5、`0x80` 补零、末字节记长度、零填充、空格填充等方案（第 9–66 行）；填充处理不当的 CTF 案例（第 68 行起） |
| [rsa_module_attack.md](ctf-wiki/docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md) | `docs/zh/docs/crypto/asymmetric/rsa/rsa_module_attack.md` | 暴力分解、`|p-q|` 大小关系、`p±1` 光滑、模不互素（第 487 行起）、共模攻击条件与扩展欧几里得推导（第 542–565 行） |
| [attack.md](ctf-wiki/docs/zh/docs/crypto/hash/attack.md) | `docs/zh/docs/crypto/hash/attack.md` | 哈希长度扩展攻击前提与原理（第 18–56 行）：`H(key ∥ message)` 构造、Merkle–Damgård 填充与链接变量续算；后接算法设计有误案例 |
| [intro.md](ctf-wiki/docs/zh/docs/crypto/streamcipher/prng/intro.md) | `docs/zh/docs/crypto/streamcipher/prng/intro.md` | PRNG 种子决定序列、随机性/不可预测性/不可重现性三类对照（第 5–25 行）、周期与 LCG/Mersenne Twister/xorshift/LFSR 等分类（第 27–46 行） |

## 排除范围与核验

- 未复制图片、其他语言版本、古典密码、椭圆曲线、格攻击与 RSA 侧信道等相邻章节，只取主文档直接引用的 6 个文件。
- 未运行任何 CTF 题目脚本；代码与公式仅作静态摘录核对。

证据状态：`静态摘录`。
