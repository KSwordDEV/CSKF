# FHE 参数与密钥基线检查卡

适用系统与版本：CKKS/BFV/BGV 同态加密方案；固定版本示例 Microsoft SEAL `4.1.2`、OpenFHE `1.1.4`（OpenFHE 1.x，具体 API 与版本号按部署锁定清单核对）；参数安全口径参考 Homomorphic Encryption Standard（2021）与 LWE 安全估计 ｜ 权限与前提：只读核对 FHE 配置/上下文参数、密钥生成与分发配置、评估密钥清单及密钥保管审计日志；不生成/导出私钥、不执行解密、不修改参数 ｜ 完整命令：见 `## 完整命令`（`grep` 配置拆解、`jq` 审计日志、离线 Python 参数/密文膨胀估算与安全级别初筛） ｜ 预期输出或字段样例：方案、环维数 N、模数链位数、明文模数、深度、缩放因子、安全级别、评估密钥类型/数量、密文大小与膨胀倍数；合成 JSON 样例 ｜ 失败或空结果判据：参数缺字段可能是自动推导（如 OpenFHE `SetRingDimension(0)` 由库按安全级别选择），需查运行日志/序列化上下文；安全级别标注 `HEStd_128_classic` 不等于实际满足 128 位（需按 N/Q/噪声与标准表复核）；密文膨胀远超预期可能来自深度/模数链配置；密钥保管日志缺字段可能是审计未开而非无密钥操作 ｜ 对应事件与日志字段：`<FHE_AUDIT_JSONL>`（`time`、`operator`、`key_id`、`scheme`、`ring_dim`、`coeff_mod_bits`、`plain_mod_bits`、`security_level`、`depth`、`scaling_mod_size`、`eval_key_types`、`galois_key_count`、`operation`、`result`）；密钥存储/KMS 访问日志 `<LOG_PATH>`；计算任务日志 `job_id`/`ciphertext_bytes`/`level`/`noise_budget` ｜ 来源与许可：Microsoft SEAL 官方文档与源码（MIT）、OpenFHE 官方文档与源码（BSD-2-Clause）、Homomorphic Encryption Standard（公开文档）、HE 方案论文（BFV/BGV/CKKS）；自写脚本 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应防守条目 `B-DEEP-131`，与 [TEE 远程证明与审计](TEE远程证明与审计.md) 互补：TEE 保护使用中的明文计算，FHE 允许在密文上直接计算。卡内整理 CKKS/BFV/BGV 方案与固定版本参数、密文膨胀公式、密钥保管观测与基线检查；参数字段与 API 以锁定版本官方文档/头文件核对（写卡时核对），未运行 SEAL/OpenFHE。

## 适用系统与版本

- **方案对比**：

| 方案 | 明文与运算 | 典型用途 | 参数要点 | 噪声/深度特点 |
| --- | --- | --- | --- | --- |
| BFV | 整数模 `t` 的加乘（批处理槽位编码） | 整数统计、计数、有限域运算 | 环维数 `N`、密文模数链 `Q`、明文模数 `t`（常选满足 `t ≡ 1 mod 2N` 的素数以支持批处理） | 噪声增长随乘法与深度，需足够模数链（leveled）或重线性化后控制噪声 |
| BGV | 整数模 `t`（可配合模切换） | 整数/位运算、需要模切换降低噪声 | `N`、`Q` 链、`t`、模切换策略 | 通过 modulus switching 降噪声，适合多层整数电路 |
| CKKS | 近似实数/复数（定点/浮点语义） | 机器学习推理、统计聚合等近似计算 | `N`、`Q` 链、缩放因子 `Δ`（`scaling_mod_size`，常为 40–60 位）、初始模数 `first_mod_size` | 每次乘法消耗一层模数（level）；近似结果需控制误差；深度决定模数链长度与密文大小 |

- **安全参数口径**：
  - RLWE/LWE 安全性取决于 `(N, log2 Q, 噪声分布 σ/宽度)` 与攻击模型；**不能只看 N**。Homomorphic Encryption Standard（2021）给出 128 位经典安全（`128-bit classic`）下常见 `N`/最大 `log2 Q` 近似对应（以标准文档与 Lattice Estimator 核算为准）：`N=1024 → 约 27 bit`、`N=2048 → 约 54 bit`、`N=4096 → 约 109 bit`、`N=8192 → 约 218 bit`、`N=16384 → 约 438 bit`、`N=32768 → 约 881 bit`；量子安全或不同噪声分布下对应值更低，需用当前标准/估计工具重新评估。
  - 常见库默认：SEAL `sec_level_type::tc128`（128-bit 经典）；OpenFHE `HEStd_128_classic` / `HEStd_128_quantum` / `HEStd_256_classic`（具体枚举名按版本核对）。设置安全等级后，库会拒绝超出该等级的最大模数组合或自动选择参数；但序列化/手工配置的上下文仍需自查。
  - 深度与模数链：CKKS 每个乘法层消耗一个素数模数（约 `scaling_mod_size` 位），初始模数 `first_mod_size` 通常略大于 scaling 位；总 `log2 Q` 约等于各模数位宽之和。深度越大，`Q` 越大、密文越大、安全等级要求越高。
- **密文膨胀与大小估算**：
  - 一个 BFV/BGV/CKKS 密文在当前层通常含 2 个环元素（多项式），每个系数在 `[0, q_l)` 占 `log2(q_l)` 位，因此密文大小近似 `2 × N × ceil(log2(q_l)/8)` 字节（另有少量元数据/头）；BGV 模切换后层数降低，`q_l` 随层减小。
  - 明文大小：BFV/BGV 批处理 `N` 个槽（或 `N/2` 视编码）每槽 `log2(t)` 位；CKKS 通常 `N/2` 个复数槽，每槽约 2×64 位（具体编码与精度设置有关）。
  - 膨胀倍数 = 密文字节 / 对应明文字节；单个标量加密时膨胀可达数千至数万倍。评估密钥（relinearization key、Galois/rotation keys）往往比单个密文大数倍到数十倍，需纳入存储与传输预算。
- **密钥体系与保管**：
  - 密钥类型：`secret_key`（解密，最敏感）、`public_key`（加密）、`relinearization_key`/`relin_keys`（重线性化，降低乘法后密文维度）、`galois_keys`/`rotation_keys`（旋转/槽置换，用于 SIMD 批处理与矩阵运算）、必要时 `switching_keys`。
  - 评估密钥本质上是公开参数，但仍需**完整性与真实性**保护（被替换可导致计算结果被篡改或泄露信息）；私钥必须与计算环境隔离（HSM/离线密钥机/受控密钥服务），计算节点通常只需要公钥与评估密钥。
  - 密钥生命周期：FHE 私钥轮换通常需要重新加密数据或使用密钥转换/代理重加密机制，不能像对称密钥那样在线无缝轮换；需记录密钥生成、分发、备份、销毁、算法升级（如从 `tc128` 迁移到更高安全等级）和旧密文处置策略。日志应记录密钥标识与操作，不记录密钥材料或明文。

## 权限与前提

- 只读检查：FHE 应用配置/上下文参数导出、序列化上下文字段统计、密钥管理台账与审计日志 `<FHE_AUDIT_JSONL>`；不读取密钥二进制/私钥文件内容，不调用解密接口。
- 不生成密钥、不执行同态运算基准或密文导出；如需验证脚本，使用合成 JSON 与占位参数。
- 占位符：`<FHE_CONFIG>`、`<FHE_AUDIT_JSONL>`、`<OUTPUT_JSON>`、`<KEY_ID>`、`<SCHEME>`、`<LOG_PATH>`、`<EVENT_ID>`、`<HOSTNAME>`、`<USER>`、`<KEY_STORE>`、`<RING_DIM>`、`<COEFF_MOD_BITS>`。

## 完整命令

1. 从配置/源码导出中静态拆解 FHE 参数（只读 `grep`，按实际配置文件名替换）：

```bash
# 关键参数行：方案、环维数、模数链、明文模数、深度、缩放因子、安全等级、密钥类型
grep -n -iE 'scheme|poly_modulus_degree|ring_dimension|setRingDimension|coeff_modulus|coeff_mod_bits|plain_modulus|plaintext_modulus|multiplicative_depth|SetMultiplicativeDepth|scaling_mod_size|scalingModSize|first_mod_size|security_level|sec_level|HEStd_|tc128|relinearization|galois|rotation' <FHE_CONFIG> | head -n 120

# 排查是否有明文私钥/种子被写入配置或日志（只输出匹配行号与键名，不输出值）
grep -n -iE 'secret_key|secretkey|private_key|seed|sk\s*[:=]' <FHE_CONFIG> | sed -E 's/[:=].*/: <REDACTED>/' | head -n 40
```

2. SEAL 4.1.2 与 OpenFHE 1.1.4 参数配置片段（用于与部署代码比对；具体命名空间/API 以对应版本文档核对）：

```cpp
// SEAL 4.1.2：CKKS 参数示例（仅参数基线示意，不在本卡编译运行）
// N=8192、模数链位宽 [60, 40, 40, 60] 共 200 bit（128-bit 经典安全表上限约 218 bit）
seal::EncryptionParameters parms(seal::scheme_type::ckks);
const size_t N = 8192;
parms.set_poly_modulus_degree(N);
parms.set_coeff_modulus(seal::CoeffModulus::Create(N, {60, 40, 40, 60}));
auto context = seal::SEALContext::Create(parms, true, seal::sec_level_type::tc128);
// BFV 示例：coeff_modulus 可用 CoeffModulus::BFVDefault(N) 并设置 plain_modulus（如 65537）
// seal::EncryptionParameters bfv(seal::scheme_type::bfv);
// bfv.set_poly_modulus_degree(8192);
// bfv.set_coeff_modulus(seal::CoeffModulus::BFVDefault(8192));
// bfv.set_plain_modulus(65537);
```

```cpp
// OpenFHE 1.1.4：CKKS 参数示例（字段名按版本头文件核对；SetRingDimension(0) 表示按安全级别自动选）
CCParams<CryptoContextCKKSRNS> params;
params.SetMultiplicativeDepth(3);
params.SetScalingModSize(50);
params.SetFirstModSize(60);
params.SetSecurityLevel(HEStd_128_classic);
params.SetRingDimension(0);
// 由参数创建上下文后，导出实际 ring dimension / 模数链位数 / 评估密钥类型用于审计
```

```python
# 估算脚本内置的典型参数（供人工对照，不是库运行时输出）
# N, scaling_bits, levels, first_mod_bits -> 总 log2Q 近似 = first_mod_bits + scaling_bits * levels
# 例：N=8192, first=60, scaling=50, depth=3 -> log2Q≈210 bit；按上表 N=8192 上限约 218 bit
```

参数就地说明：SEAL 的 `SEALContext::Create(parms, true, sec_level)` 第二参数启用模数切换/自动验证，安全等级不足时会返回无效上下文（`parameter_error`）；CKKS 的模数链位宽需满足 NTT 友好素数要求；OpenFHE 的 `SetRingDimension(0)` 依赖所选 `SetSecurityLevel` 自动推导，**审计时应从实际上下文或序列化头读取最终 N 与模数位宽**，不能只看配置里未写 N 就视为未设置。

3. 离线参数安全与密文膨胀检查脚本。保存为 `<FHE_PARAM_CHECK>`，命令 `python <FHE_PARAM_CHECK> <FHE_CONFIG_JSON> <OUTPUT_JSON>`（输入为从应用配置/上下文导出的 JSON，例如 `scheme/ring_dim/coeff_mod_bits/multiplicative_depth/scaling_mod_size/first_mod_size/security_level/eval_key_types`）：

```bash
python3 - <FHE_CONFIG_JSON> <OUTPUT_JSON> <<'PY'
# fhe_param_check.py：初筛 FHE 参数安全界、深度与模数链一致性、密文膨胀与密钥清单
import json, math, sys

# 128-bit 经典安全下 N 与最大 log2(Q) 的近似上界（HE Standard 2021 口径，写卡时按现行标准/估计工具复核）
MAX_Q_BITS_128_CLASSIC = {
    1024: 27, 2048: 54, 4096: 109, 8192: 218,
    16384: 438, 32768: 881,
}

def parse_bits(v):
    # 支持整数总位数或位数列表 [60, 40, 40, 60]
    if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
        return int(sum(v)), [int(x) for x in v]
    if isinstance(v, (int, float)):
        return int(v), None
    return None, None

def estimate_ciphertext_bytes(ring_dim, q_bits, components=2):
    # 每个环元素 N 个系数，每个系数按当前层模数 q_l 的位宽占用；不同层 q_l 不同，
    # 这里用总 q_bits 近似最高层（最坏情况），给出量级而非精确序列化大小。
    return components * ring_dim * math.ceil(q_bits / 8)

def main(cfg_path, out_path):
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    # 允许单个对象或对象列表（多套参数）
    entries = cfg if isinstance(cfg, list) else [cfg]
    findings, params_out = [], []
    for i, e in enumerate(entries):
        name = str(e.get("name", e.get("context_id", f"ctx_{i}")))
        scheme = str(e.get("scheme", "")).upper()
        n = e.get("ring_dim") or e.get("poly_modulus_degree") or e.get("N")
        q_bits, mod_list = parse_bits(e.get("coeff_mod_bits", e.get("coeff_modulus_bits")))
        depth = e.get("multiplicative_depth", e.get("depth"))
        scaling = e.get("scaling_mod_size", e.get("scaling_bits"))
        first = e.get("first_mod_size", e.get("first_mod_bits"))
        sec = str(e.get("security_level", "")).lower()
        eval_keys = e.get("eval_key_types", [])
        galois_count = e.get("galois_key_count")
        # 若提供模数位宽列表，一致性检查：CKKS 期望首模 >= scaling 位，且层数与模数个数相关
        consistency = []
        if mod_list:
            if first is None:
                first = mod_list[0]
            if scaling is None and len(mod_list) > 1:
                scaling = max(mod_list[1:])
            if first is not None and scaling is not None and first < scaling:
                consistency.append("first_mod_bits_lt_scaling_bits")
            if depth is not None and len(mod_list) < int(depth) + 1:
                consistency.append("modulus_chain_shorter_than_depth_plus_one")
            q_bits = sum(mod_list)
        # 安全初筛：仅当声明使用 128 位经典安全且有标准 N 映射时给出上界比较
        max_q = MAX_Q_BITS_128_CLASSIC.get(int(n)) if isinstance(n, (int, float)) else None
        if q_bits is not None and max_q is not None and "128" in sec and "classic" in sec:
            if q_bits > max_q:
                findings.append({"context": name,
                                 "issue": "log2Q_exceeds_128_classic_table_upper_bound",
                                 "log2q_bits": q_bits, "max_bits": max_q})
        if n and q_bits:
            ct_bytes = estimate_ciphertext_bytes(int(n), q_bits)
            # 参考明文：BFV/BGV 批处理按每槽 log2(t) 位；CKKS 粗略按 N/2 槽 64bit 实数
            if scheme == "CKKS":
                pt_bytes = int(n) // 2 * 8
            else:
                t_bits = int(e.get("plain_mod_bits", e.get("plain_modulus_bits", 0)) or 0)
                pt_bytes = max(1, int(n) * max(1, t_bits) // 8) if t_bits else max(1, int(n) * 4)
            ratio = round(ct_bytes / pt_bytes, 2)
        else:
            ct_bytes, pt_bytes, ratio = None, None, None
        if isinstance(eval_keys, list):
            missing_eval = []
            if scheme == "CKKS" and depth and int(depth) > 0 and "relin" not in [k.lower() for k in eval_keys]:
                missing_eval.append("relin_key_recommended_for_multiplication")
            if galois_count is None:
                missing_eval.append("galois_key_count_not_recorded")
        else:
            missing_eval = ["eval_key_types_not_list"]
        if str(e.get("secret_key_in_compute_env", "")).lower() in ("true", "yes", "1"):
            findings.append({"context": name, "issue": "secret_key_present_in_compute_environment"})
        params_out.append({
            "context": name, "scheme": scheme, "ring_dim": n, "log2q_bits": q_bits,
            "modulus_bits_list": mod_list, "plain_mod_bits": e.get("plain_mod_bits", e.get("plain_modulus_bits")),
            "multiplicative_depth": depth, "scaling_mod_size": scaling, "first_mod_size": first,
            "security_level": sec, "eval_key_types": eval_keys, "galois_key_count": galois_count,
            "estimated_ciphertext_bytes": ct_bytes, "estimated_plaintext_bytes": pt_bytes,
            "estimated_expansion_ratio": ratio, "consistency": consistency, "eval_key_notes": missing_eval,
        })
    result = {"contexts": params_out, "findings": findings,
              "note": "safety bounds are approximate; verify with HE Standard and lattice estimator"}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python fhe_param_check.py <FHE_CONFIG_JSON> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2])
PY
```

参数就地说明：安全表只覆盖经典 128 位近似上界且假设标准噪声分布（如三元/离散高斯），不同方案（BGV/BFV/CKKS）、噪声宽度、是否使用 bootstrapping 与服务端安全假设都会影响实际安全余量，脚本结果是「需要复核」而非安全证明；`estimated_ciphertext_bytes` 只按最高层 2 个环元素估算，序列化头、NTT 表示与评估密钥大小需另计。

4. 密钥保管与审计日志只读核对（`jq`）：

```bash
# 最近操作：密钥生成/导出/轮换/销毁与操作者（关注 secret_key 导出与评估密钥指向异常存储）
jq -c 'select(.operation | test("generate|export|rotate|destroy|import|backup";"i")) |
       {time, operator, key_id, operation, key_store, result, error_code}' <FHE_AUDIT_JSONL> | tail -n 100

# 计算环境出现私钥加载或密钥材料路径的线索（只检查字段与事件名，不读取密钥文件）
jq -r 'select(.operation == "load_secret_key" or .key_type == "secret_key") |
       [.time, .operator, .host, .key_id, .operation, .result] | @tsv' <FHE_AUDIT_JSONL> | head -n 50

# 评估密钥分发/轮换记录是否与任务上下文一致
jq -r 'select(.operation == "distribute_eval_key") |
       [.time, .key_id, .scheme, .ring_dim, .eval_key_types, .target_host, .result] | @tsv' <FHE_AUDIT_JSONL> | head -n 50
```

## 预期输出或字段样例

参数导出 JSON（占位与合成）：

```json
{
  "name": "<CONTEXT_ID>",
  "scheme": "CKKS",
  "ring_dim": 8192,
  "coeff_mod_bits": [60, 50, 50, 50, 60],
  "first_mod_size": 60,
  "scaling_mod_size": 50,
  "multiplicative_depth": 3,
  "security_level": "HEStd_128_classic",
  "eval_key_types": ["relin", "galois"],
  "galois_key_count": 4,
  "secret_key_in_compute_env": false
}
```

离线脚本合成输出：

```json
{
  "contexts": [
    {
      "context": "<CONTEXT_ID>",
      "scheme": "CKKS",
      "ring_dim": 8192,
      "log2q_bits": 270,
      "modulus_bits_list": [60, 50, 50, 50, 60],
      "plain_mod_bits": null,
      "multiplicative_depth": 3,
      "scaling_mod_size": 50,
      "first_mod_size": 60,
      "security_level": "HEStd_128_classic",
      "eval_key_types": ["relin", "galois"],
      "galois_key_count": 4,
      "estimated_ciphertext_bytes": 276480,
      "estimated_plaintext_bytes": 32768,
      "estimated_expansion_ratio": 8.44,
      "consistency": [],
      "eval_key_notes": []
    }
  ],
  "findings": [
    {
      "context": "<CONTEXT_ID>",
      "issue": "log2Q_exceeds_128_classic_table_upper_bound",
      "log2q_bits": 270,
      "max_bits": 218
    }
  ],
  "note": "safety bounds are approximate; verify with HE Standard and lattice estimator"
}
```

判读：该合成例 `270 > 218` 表示按标准 128 位经典近似表 `N=8192` 的总模数位宽超出上界，需降低深度/模数位宽或提升环维数（如 N=16384 上限约 438 bit），也可改用 256 位安全等级或重新评估；`estimated_expansion_ratio` 是「密文/批处理明文」近似，若实际业务只加密单个标量则膨胀倍数远大于此值。

## 失败或空结果判据

- **配置缺少 `ring_dim`/`coeff_mod_bits`**：可能是 `SetRingDimension(0)` 自动选择、序列化上下文未导出、或使用框架默认参数；应从运行上下文/序列化头读取实际值补录，不能按缺省值判定安全。
- **`log2Q_exceeds_...` 告警**：脚本对比的是近似上界，若部署使用更高安全等级、不同噪声分布或不同方案（例如 BFV 与 CKKS 的模数约束不同），需按 Homomorphic Encryption Standard 现行表与 Lattice Estimator 复核；库自动校验（如 SEAL 的 `SEALContext` 返回无效）则说明参数组合被库拒绝，应优先以库为准。
- **`consistency` 非空**：`first_mod_bits_lt_scaling_bits` 会导致 CKKS 初始精度不足或运算失败；`modulus_chain_shorter_than_depth_plus_one` 通常意味着深度配置超过模数链可支持层数，实际运行会解密失败/噪声耗尽；检查是否漏计 bootsrapping 或层级预留。
- **`secret_key_in_compute_environment`**：仅依据导出字段判断，若为 `true` 表明计算节点环境变量/配置存在私钥；应核实私钥是否仅为离线生成/测试占位，确认后隔离并轮换相关密钥（注意 FHE 密钥轮换需要重加密或密钥转换，先设计数据迁移）。
- **空审计日志**：`<FHE_AUDIT_JSONL>` 为空可能未开审计、日志未采集或密钥不经过登记服务（离线手工管理）；检查密钥台账与文件权限，空结果不代表无密钥操作。
- **密钥库不可用/权限不足**：读取密钥台账与审计可能需只读权限；若返回 `403`/`AccessDenied`，写「未核实」，不要改用导出私钥的方式验证。
- **版本差异**：SEAL 4.1.2 与 OpenFHE 1.1.4 的 API/默认参数/安全等级枚举不同；OpenFHE 可能按提供者默认安全等级自动选 N，SEAL 的 `CoeffModulus::Create` 需传 NTT 友好素数位宽列表；升级版本后应重新导出上下文并复跑本卡脚本。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| 参数/上下文配置 `<FHE_CONFIG>` / `<FHE_CONFIG_JSON>` | `scheme`、`ring_dim`/`poly_modulus_degree`、`coeff_mod_bits`、`plain_mod_bits`、`multiplicative_depth`、`scaling_mod_size`、`first_mod_size`、`security_level`、`eval_key_types`、`galois_key_count` | 证明参数满足安全等级与业务深度，估算密文膨胀与存储预算 | 不写私钥/种子；自动推导参数应记录实际生效值 |
| 密钥操作审计 `<FHE_AUDIT_JSONL>` / `<LOG_PATH>` | `time`、`operator`、`key_id`、`key_type`、`operation`（`generate`/`distribute_eval_key`/`export`/`backup`/`rotate`/`destroy`/`load_secret_key`）、`key_store`、`target_host`、`scheme`、`ring_dim`、`result`、`error_code` | 追踪密钥全生命周期与异常导出/加载 | 不记录密钥材料、种子或明文；重点监控 `secret_key` 导出、非预期主机加载评估密钥、密钥备份未加密 |
| 计算任务日志 `<LOG_PATH>` | `job_id`、`context_id`/`key_id`、`input_ciphertext_bytes`、`output_ciphertext_bytes`、`level`/`remaining_depth`、`noise_budget`（若库暴露）、`round`、`result`、`elapsed_ms`、`comm_bytes` | 观测密文膨胀、层数与噪声预算耗尽、异常任务 | 噪声预算/中间密文大小可暴露参数配置；日志不落明文本与解密结果 |
| 密钥库/KMS/HSM `<EVENT_ID>` | 访问/解密/导出密钥操作、主体、来源 IP、结果；云 KMS `Decrypt`、`GenerateDataKey`、`PutKeyPolicy`、`ScheduleKeyDeletion`（若使用 KMS 包装密钥存储） | 核对私钥保管与访问权限最小化 | 若 KMS 只包装存储密钥文件，需同时核对文件 ACL 与运行账号隔离；云事件字段写卡时按云文档核对 |
| 构建/镜像/配置审计 | 依赖版本（SEAL/OpenFHE）、构建哈希、参数模板变更 | 核对固定版本与参数漂移 | 版本升级与参数模板变更应走变更流程并复跑参数检查 |

检测规则方向（静态摘录级，未实测）：(1) `secret_key` 被 `export`/`load_secret_key` 到非白名单主机或非维护窗口，或计算节点配置中出现私钥字段；(2) `security_level` 被降级（128→无/64）或 `log2Q` 超出标准表上界且无风险评估记录；(3) 密文大小/膨胀或通信量突增（可能深度/模数配置漂移或拒绝服务）；(4) 评估密钥被分发到未授权参与方或 Galois 密钥数量/旋转参数变更。误报主要来自合法容量扩容、参数升级演练与测试环境。

## 来源与许可

- Microsoft SEAL：官方文档与源码 <https://github.com/microsoft/SEAL>、<https://learn.microsoft.com/azure/architecture/...>（以 SEAL 官方文档页为准；版本 `4.1.2`，MIT License；参数/API 摘录为示意，未复制源码）。
- OpenFHE：官方文档 <https://openfhe.org/>、仓库 <https://github.com/openfheorg/openfhe-development>（版本示例 `1.1.4`，BSD-2-Clause License；API/枚举名以对应版本头文件与文档核对）。
- Homomorphic Encryption Standard：Homomorphic Encryption Standardization 公开文档（2021，<https://homomorphicencryption.org/>；安全表与假设以现行标准文档与 Lattice Estimator <https://github.com/malb/lattice-estimator> 核对）。
- 方案论文：BFV（Brakerski–Fan–Vercauteren）、BGV（Brakerski–Gentry–Vaikuntanathan）、CKKS（Cheon–Kim–Kim–Song）公开论文（作为机制背景引用，未复制原文）。
- 库内关联：[TEE 远程证明与审计](TEE远程证明与审计.md)、[MPC 与 PSI 机制](MPC与PSI机制.md)、[令牌化与 FPE 机制](../脱敏与隐私增强/令牌化与FPE机制.md)。
- 版本与取得时间：2026-12-24；未在真实 SEAL/OpenFHE 环境编译或运行，未导出真实参数/密钥日志；安全表数值为近似记忆口径，写卡时按标准原文核对。
- 许可：本卡自写正文、参数模板与 Python 脚本采用 MIT；SEAL（MIT）、OpenFHE（BSD-2-Clause）与标准文档遵守各自许可。适用条件：授权范围内 FHE 参数与密钥保管自查、容量预算与检测映射，不构成密码学安全性证明或合规结论。
- 证据状态：静态摘录
