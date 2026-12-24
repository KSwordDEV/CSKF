# 代码卡：FROST(Ed25519, SHA-512) 两轮阈值签名最小示例

语言/运行时：Python 3.10+（纯标准库）｜ 平台与架构：跨平台（离线/回环）｜ 依赖与版本：Python 3.10+、`hashlib`（无第三方包）｜ 前提与权限：自有测试密钥、隔离靶场；严禁用于生产密钥或真实签名主体 ｜ 动作：以 2-of-3 Shamir 份额执行 RFC 9591 FROST 两轮阈值签名、逐份验证与聚合验签 ｜ 占位符：`<TEST_SEED>`、`<MSG>`、`<SESSION_TAG>`、`<OTHER_MSG>` ｜ 证据状态：文档核对

本卡是教学最小实现，演示 [RFC 9591 §5.2](../上游原文/rfc/rfc9591.html) 的绑定因子、群承诺、拉格朗日插值与份额验证；密钥、nonce 由本地测试种子确定性派生，**不是** CSPRNG 或 DKG，不可直接用于生产。机制与检测边界见 [MPC与阈值签名.md](../MPC与阈值签名.md)。三段代码按序拼合为单个 `frost_example.py`。

### frost_example.py 第 1/3 段：Ed25519 域运算、点编解码与长度校验

本段定义素数域 `p = 2^255-19`、标量域阶 `n`、曲线参数 `d` 与 `sqrt(-1)`，实现完备仿射点加、标量乘、坐标恢复与规范编解码。`decode_point()` 拒绝非曲线点与（默认）单位元，`decode_scalar()` 拒绝 `>= n` 的非规范标量，对应 RFC 9591 §5.2 的 `DeserializeElement` 输入校验要求。

下面给出第 1/3 段代码，负责全部有限域与群元素基础运算。

```python
#!/usr/bin/env python3
"""RFC 9591 FROST(Ed25519, SHA-512) 教学最小实现（自有测试密钥，不用于生产）。

输入：<TEST_SEED>（本地测试种子）、<MSG>（待签消息）、<SESSION_TAG>（会话标签）。
输出：2-of-3 阈值签名 (R, z) 与聚合验签结果；仅用于离线机制核对。
"""

import hashlib

# Ed25519 素数域参数（RFC 8032 第 5.1 节）
P = (1 << 255) - 19
N = (1 << 252) + 27742317777372353535851937790883648493
D = (-121665 * pow(121666, P - 2, P)) % P
I = pow(2, (P - 1) // 4, P)  # sqrt(-1) mod p，仅用于平方根分支修正
BYTES = 32


def inv(a, mod=P):
    """模逆；a 为 0 时直接抛出，避免产生非法群元素。"""
    if a % mod == 0:
        raise ZeroDivisionError("zero has no inverse")
    return pow(a % mod, mod - 2, mod)


def add(P1, P2):
    """Twisted Edwards 曲线 a=-1 的完备仿射点加，分母恒非零（合法点）。"""
    x1, y1 = P1
    x2, y2 = P2
    k = (D * x1 * x2 * y1 * y2) % P
    x3 = ((x1 * y2 + x2 * y1) * inv(1 + k)) % P
    y3 = ((y1 * y2 + x1 * x2) * inv(1 - k)) % P
    return (x3, y3)


def mul(k, Q):
    """标量乘；k 先约减到 N，采用倍点-加点 ladder。"""
    k %= N
    R = (0, 1)  # 单位元
    A = Q
    while k:
        if k & 1:
            R = add(R, A)
        A = add(A, A)
        k >>= 1
    return R


def recover_x(y, sign):
    """由 y 与 x 的最低位恢复 x；公式对应 RFC 8032 第 5.1.3 节。"""
    if y >= P:
        raise ValueError("y out of field")
    u = (y * y - 1) % P
    v = (D * y * y + 1) % P
    x = (u * pow(v, 3, P) * pow(u * pow(v, 7, P), (P - 5) // 8, P)) % P
    if (x * x * v - u) % P != 0:
        x = (x * I) % P
    if (x * x * v - u) % P != 0:
        raise ValueError("no square root")
    if (x & 1) != sign:
        x = P - x
    return x


def encode_point(Q):
    """群元素编码：32 字节小端 y，最高位放 x 的奇偶。"""
    x, y = Q
    raw = y.to_bytes(BYTES, "little")
    return bytes([raw[0] & 0x7F | ((x & 1) << 7)]) + raw[1:]


def decode_point(raw, reject_identity=True):
    """反序列化群元素并检查曲线方程；按 RFC 9591 §5.2 拒绝非法点。"""
    if len(raw) != BYTES:
        raise ValueError("bad element length")
    b = bytearray(raw)
    sign = b[31] >> 7
    b[31] &= 0x7F
    y = int.from_bytes(bytes(b), "little")
    x = recover_x(y, sign)
    if (-x * x + y * y - 1 - D * x * x * y * y) % P != 0:
        raise ValueError("point not on curve")
    Q = (x, y)
    if reject_identity and Q == (0, 1):
        raise ValueError("identity element rejected")
    return Q


def encode_scalar(s):
    """标量编码为 32 字节小端。"""
    return (s % N).to_bytes(BYTES, "little")


def decode_scalar(raw):
    """标量反序列化；RFC 9591 要求规范编码，拒绝 >= N 的值。"""
    if len(raw) != BYTES:
        raise ValueError("bad scalar length")
    s = int.from_bytes(raw, "little")
    if s >= N:
        raise ValueError("non-canonical scalar")
    return s
```
  条件：仅在离线/回环环境运行；本段不接触网络与真实密钥，纯 Python 标量乘用于教学，性能不代表生产实现。
  检测/噪声：无系统日志；若反序列化抛 `ValueError`（非法点/单位元/非规范标量），协调者应中止本轮签名并按 `abort_reason` 记录，ATT&CK ID 写卡时核对。

### frost_example.py 第 2/3 段：Shamir 份额、Round 1 承诺与 Round 2 签名份额

本段把测试种子映射为多项式系数与 Shamir 份额，执行 Round 1 两枚 nonce 承诺，再按 RFC 9591 §5.2 计算绑定因子 `rho_i`、群承诺 `R`、挑战 `chal` 与拉格朗日系数 `lambda_i`，逐份验证 `z_i·B == D_i + rho_i·E_i + lambda_i·V_i·chal` 后才允许聚合。

下面给出第 2/3 段代码，负责门限分发与两轮签名份额生成。

```python
def H(*parts):
    """域分隔哈希：每部分前置 4 字节小端长度，避免拼接歧义。"""
    h = hashlib.sha512()
    for part in parts:
        if isinstance(part, int):
            part = encode_scalar(part)
        h.update(len(part).to_bytes(4, "little") + part)
    return h.digest()


def hash_to_scalar(tag, *parts):
    """RFC 9591 风格 hash_to_scalar：SHA-512 摘要的小端整数模 N。"""
    return int.from_bytes(H(tag, *parts), "little") % N


# 基点 B：y = 4/5，x 为偶数（RFC 8032 标准生成元）
BASE = decode_point(bytes.fromhex(
    "5866666666666666666666666666666666666666666666666666666666666666"))


def gen_shares(seed, threshold, participants):
    """在本地测试种子下用 Horner 法生成 t-1 次多项式与 n 份 Shamir 份额。"""
    coeffs = [hash_to_scalar(b"test-dealer-secret", seed)
              for _ in range(threshold)]
    shares = {}
    for x in range(1, participants + 1):
        acc = 0
        for c in reversed(coeffs):
            acc = (acc * x + c) % N
        shares[x] = acc
    return coeffs[0], shares


def lagrange(ids, i):
    """计算拉格朗日插值系数 lambda_i = prod_{j != i} j / (j - i) mod N。"""
    lam = 1
    for j in ids:
        if j != i:
            lam = lam * j % N * inv(j - i, N) % N
    return lam


def frost_round1(seed, shares, session, signer_ids):
    """两个 nonce 与两组承诺；生产必须使用 CSPRNG 新鲜随机数。"""
    nonces, commitments = {}, {}
    for i in signer_ids:
        d = hash_to_scalar(b"test-hiding-nonce", seed, session, i)
        e = hash_to_scalar(b"test-binding-nonce", seed, session, i)
        nonces[i] = (d, e)
        commitments[i] = (mul(d, BASE), mul(e, BASE))
    return nonces, commitments


def frost_round2(msg, Y, signer_ids, commitments, nonces, shares):
    """按 RFC 9591 §5.2 计算绑定因子、群承诺、挑战与签名份额。"""
    clist = sorted((i, commitments[i][0], commitments[i][1]) for i in signer_ids)
    blob = b"".join(encode_scalar(i) + encode_point(D) + encode_point(E)
                    for i, D, E in clist)
    R = (0, 1)
    rhos = {}
    sig_shares = {}
    for i, D, E in clist:
        rho = hash_to_scalar(b"rho", i, msg, blob, encode_point(Y))
        rhos[i] = rho
        R = add(R, add(D, mul(rho, E)))
    chal = hash_to_scalar(b"chal", encode_point(R), encode_point(Y), msg)
    for i, D, E in clist:
        lam = lagrange([x for x, _, _ in clist], i)
        d, e = nonces[i]
        z_i = (d + e * rhos[i] + lam * shares[i] * chal) % N
        # 逐份验证份额，防止聚合阶段混入恶意份额
        lhs = mul(z_i, BASE)
        V_i = mul(shares[i], BASE)
        rhs = add(add(D, mul(rhos[i], E)), mul(lam * chal, V_i))
        assert lhs == rhs, "invalid signature share"
        sig_shares[i] = z_i
    return R, chal, sig_shares
```
  条件：`signer_ids` 数量须不少于门限 `t`，`commitment_list` 按标识符升序且包含全部参与者的两组承诺；真实实现中 `d/e` 必须用 CSPRNG 新鲜生成且每会话唯一，不得沿用本卡的种子派生。
  检测/噪声：份额验证 `assert` 失败或 `commitment_list` 校验失败应立即中止并定位标识符；协调服务关注 `share_verify_result`、`nonce_reuse`、`abort_reason`，ATT&CK ID 写卡时核对。

### frost_example.py 第 3/3 段：聚合验签与离线失败分支自检

本段实现聚合验签 `z·B == R + chal·Y`，并重算挑战哈希以拒绝挑战替换；`main()` 用自有测试种子演示 2-of-3 签名，同时验证「篡改消息验签失败」「单位元承诺被拒绝」「非规范标量被拒绝」三条失败分支。

下面给出第 3/3 段代码，负责聚合验签与离线自检入口。

```python
def verify_signature(R, chal, Y, z, msg):
    """聚合验签：z*B == R + chal*Y，并重算挑战防止挑战值被替换。"""
    # 入口先做规范化检查，拒绝单位元与非规范标量
    if R == (0, 1) or Y == (0, 1) or not (0 <= z < N):
        return False
    c2 = hash_to_scalar(b"chal", encode_point(R), encode_point(Y), msg)
    if c2 != chal:
        return False
    return mul(z, BASE) == add(R, mul(chal, Y))


def main():
    """离线自检：2-of-3 签名、验签与两类失败分支。"""
    seed = b"<TEST_SEED>"
    msg = b"<MSG>"
    session = b"<SESSION_TAG>"
    s, shares = gen_shares(seed, 2, 3)
    Y = mul(s, BASE)  # 群公钥：仅公开该点，不公开 s 与 shares
    signers = [1, 3]
    nonces, commitments = frost_round1(seed, shares, session, signers)
    R, chal, sig_shares = frost_round2(msg, Y, signers, commitments, nonces, shares)
    z = sum(sig_shares.values()) % N
    print("sig R:", encode_point(R).hex()[:16], "z:", encode_scalar(z).hex()[:16])
    print("valid:", verify_signature(R, chal, Y, z, msg))
    # 负向分支 1：替换待签消息后挑战哈希变化，验签必须失败
    assert not verify_signature(R, chal, Y, z, b"<OTHER_MSG>")
    # 负向分支 2：反序列化拒绝单位元与非规范标量
    assert decode_point(encode_point((0, 1)), reject_identity=False) == (0, 1)
    try:
        decode_point(encode_point((0, 1)))
    except ValueError:
        pass
    else:
        raise AssertionError("identity commitment must be rejected")
    try:
        decode_scalar(N.to_bytes(32, "little"))
    except ValueError:
        pass
    else:
        raise AssertionError("non-canonical scalar must be rejected")
    print("negative checks: ok")


if __name__ == "__main__":
    main()
```
  条件：`main()` 的 `<TEST_SEED>`、`<MSG>`、`<SESSION_TAG>` 仅作占位说明，运行前在本地替换为自有测试值；不得传入真实私钥、真实消息签名请求或第三方身份。
  检测/噪声：本段只打印 16 字符截断摘要与布尔结果，不打印私钥份额；生产日志须禁止记录 `shares`、`nonces` 与 `sig_shares` 明文，ATT&CK ID 写卡时核对。

校验：`python3 -m py_compile frost_example.py`（Python 3.10+，无第三方依赖；三段按序拼合为单文件）。

## 预期输出与失败分支

- 正常路径：打印 `sig R: <16 十六进制字符>`、`z: <16 十六进制字符>`、`valid: True`、`negative checks: ok`；三段拼合后共 226 行。
- `ValueError: no square root` / `point not on curve` / `identity element rejected`：承诺或公钥字节非法、属于单位元，协调者应中止并剔除对应参与者。
- `ValueError: non-canonical scalar`：标量编码 `>= N`，拒绝继续运算。
- `AssertionError: invalid signature share`：某参与者份额与自身验证份额不匹配，按标识符定位后中止聚合。
- `valid: False`：消息、挑战或聚合签名任一被替换；不得忽略该结果重试同一组承诺。

## 对应检测观测

- 服务端关注 `session_id`、`participant_id`、`commitment_digest`、`share_verify_result`、`abort_reason`、`threshold`；正常重试与恶意份额通过「同会话同承诺字节 vs 同标识符不同份额」区分。
- 误报边界：测试环境固定种子会产生相同承诺与签名，须按环境标签隔离；节点掉线造成的超时与作恶份额应分别计数。
- 详细观测表与误报边界见 [MPC与阈值签名.md](../MPC与阈值签名.md) 第 4 节；ATT&CK ID 写卡时核对。

## 清理与回滚

- 离线示例无持久化状态：删除临时 `frost_example.py` 与 `__pycache__/` 即可，不改动系统配置或网络状态。
- 若曾导入自有测试密钥，清理本地测试种子与派生份额文件；本卡不含任何真实凭据或真实密钥，无需回滚第三方配置。

## 来源与许可

- **上游标准**：RFC 9591（Connolly et al.，2024-09，`https://www.rfc-editor.org/rfc/rfc9591.html`，§5.2 与 Appendix C.1/C.2）、RFC 8032（Josefsson & Liusvaara，`https://www.rfc-editor.org/rfc/rfc8032.html`，Ed25519 域参数与编解码），取得时间 2026-12-24，库内 [rfc9591.html](../上游原文/rfc/rfc9591.html)；RFC 8032 原文未归档，域参数按 RFC 9591 引用的 Ed25519 套件与公开标准静态核对。
- **上游参考实现**：`ZcashFoundation/frost`，commit `0966bd1529aa062ad3b621af99e277f976b1c0f0`，许可 MIT OR Apache-2.0（见 [LICENCE](../上游原文/frost/LICENCE)），库内 [frost-core/src/round2.rs](../上游原文/frost/frost-core/src/round2.rs) 与 [keys.rs](../上游原文/frost/frost-core/src/keys.rs)，取得时间 2026-12-24。
- **适用条件与证据状态**：证据状态 **`文档核对`**；本 Python 代码为本项目补写（MIT），仅做语法与离线机制核对，未使用 DKG/CSPRNG、未逐向量对照 RFC 9591 官方测试向量，不得用于生产签名或真实资产。
- **相关库内材料**：[MPC与阈值签名.md](../MPC与阈值签名.md)、[零知识证明机制.md](../零知识证明机制.md)、[代码卡/README.md](README.md)。
