# SM2/SM3/SM4 示例（GmSSL 3.1.1，R-DEEP-127）

语言/运行时：C17 ｜ 平台与架构：Linux/Windows/macOS x64（仅隔离测试目录） ｜ 依赖与版本：GmSSL 3.1.1（`gmssl` 头文件与静态/动态库，`cmake` 构建）、C 标准库 ｜ 前提与权限：已安装或本地构建 GmSSL 3.1.1，测试目录可写；不接入生产 HSM、不使用真实业务密钥 ｜ 动作：本地生成 SM2 测试密钥，计算 `SM3(Z||ID||M)` 并签名/验签与短消息加密/解密，验证 SM3("abc") 测试向量与 SM4-CBC 加解密回环 ｜ 占位符：`<GMSSL_PREFIX>`、`<TEST_BIN>`、`<SM2_KEY_PEM>` ｜ 证据状态：文档核对

构建：`cc -std=c17 -Wall -Wextra -I<GMSSL_PREFIX>/include -L<GMSSL_PREFIX>/lib -o <TEST_BIN> sm2sm4_demo.c -lgmssl`（GmSSL 3.1.1 静态库名为 `libgmssl.a`，链接顺序以本机构建产物为准）

机制与材料拆解：本卡按 [机制与源码拆解.md](../机制与源码拆解.md) 第 2 节组织。`sm2_compute_z` 见 [sm2_lib.c](../上游原文/GmSSL/src/sm2_lib.c) L296-332：它按 `ENTL||ID||a||b||Gx||Gy||Px||Py` 计算 `Z`，当 `id` 等于 `SM2_DEFAULT_ID`（`"1234567812345678"`，[sm2.h](../上游原文/GmSSL/include/gmssl/sm2.h) L315）时使用预拼接 `zin`，否则写入 `idlen` 比特长度与用户 `id`；调用方必须在签名/验签两端使用同一 ID。`sm2_sign`/`sm2_verify`（[sm2_lib.c](../上游原文/GmSSL/src/sm2_lib.c) L221-294）只接收 32 字节 `dgst` 并在内部做 DER 编码/解码，因此本卡先算 `H(Z||M)` 再调用它们；`sm2_do_sign` 内含随机 `k` 与重试条件（L26-99），测试时每次签名结果不同是正常的。SM3 初始向量、压缩与填充见 [sm3.c](../上游原文/GmSSL/src/sm3.c) L299-377，本卡用公开向量 `SM3("abc") = 66c7f0f4...` 验证。SM4 的 128 位密钥/分组与 32 轮见 [sm4.h](../上游原文/GmSSL/include/gmssl/sm4.h) L45-72，单块实现见 [sm4_enc.c](../上游原文/GmSSL/src/sm4_enc.c) L45-61；CBC 加密用 `sm4_set_encrypt_key`，解密用 `sm4_set_decrypt_key`，加解密密钥表方向不同，不能复用同一个 `SM4_KEY` 做解密。短消息加密受 `SM2_MAX_PLAINTEXT_SIZE=255` 与 `SM2_MAX_CIPHERTEXT_SIZE=366` 限制（[sm2.h](../上游原文/GmSSL/include/gmssl/sm2.h) L346-359），只用于演示密钥封装/短数据，不用于大文件直接加密。

与 OpenSSL 3.x 的对应（文档核对）：OpenSSL 提供 `openssl dgst -sm3`、`openssl genpkey -algorithm SM2`、SM4 cipher provider；本卡不依赖 OpenSSL，若改用 OpenSSL，需先 `openssl list -providers`/`list -digest-algorithms` 确认 provider 已加载，并注意 OpenSSL 的 SM2 签名接口同样要求 `SM3(Z||ID||M)` 摘要与一致的默认 ID。hashcat 31100（原始 SM3）与 35100（`$sm3$` 5000 轮加盐）只用于识别/评估口令哈希格式，与本卡的签名/加密流程无关。

段 1 包含公共头文件依赖、SM3 向量校验、SM2 摘要拼接、签名/验签失败分支与短消息加解密回环。

### 1. sm2sm4_demo.c 第 1/2 段：SM3 摘要与 SM2 签名/加密

`sm2_digest` 用 `sm2_compute_z` 与默认 ID 生成 `Z`，再对 `Z||msg` 做 SM3；`demo_sm2` 在验签后篡改摘要首字节确认必须验签失败，并对短消息做 SM2 加密/解密回环。

```c
/* sm2sm4_demo.c：GmSSL 3.1.1 最小示例（隔离测试用） */
#include <gmssl/sm2.h>
#include <gmssl/sm3.h>
#include <gmssl/sm4.h>
#include <gmssl/mem.h>
#include <stdio.h>
#include <string.h>

static int sm2_digest(const SM2_KEY *key, const uint8_t *msg, size_t len, uint8_t out[32])
{
	uint8_t z[32];
	SM3_CTX ctx;

	if (sm2_compute_z(z, &key->public_key, SM2_DEFAULT_ID, SM2_DEFAULT_ID_LENGTH) != 1)
		return -1;
	sm3_init(&ctx);
	sm3_update(&ctx, z, sizeof(z));
	sm3_update(&ctx, msg, len);
	sm3_finish(&ctx, out);
	gmssl_secure_clear(z, sizeof(z));
	gmssl_secure_clear(&ctx, sizeof(ctx));
	return 1;
}

static int demo_sm3(void)
{
	static const uint8_t want[32] = {
		0x66,0xc7,0xf0,0xf4,0x62,0xee,0xed,0xd9,
		0xd1,0xf2,0xd4,0x6b,0xdc,0x10,0xe4,0xe2,
		0x41,0x67,0xc4,0x87,0x5c,0xf2,0xf7,0xa2,
		0x29,0x7d,0xa0,0x2b,0x8f,0x4b,0xa8,0xe0
	};
	const uint8_t msg[] = "abc";
	uint8_t dgst[SM3_DIGEST_SIZE];

	sm3_digest(msg, sizeof(msg) - 1, dgst);
	if (memcmp(dgst, want, sizeof(want)) != 0) {
		fprintf(stderr, "[FAIL] SM3(\"abc\") vector mismatch\n");
		return -1;
	}
	printf("[OK] SM3(\"abc\") matches GB/T 32905 vector\n");
	return 1;
}

static int demo_sm2(void)
{
	SM2_KEY key;
	const uint8_t msg[] = "cskf-lab sm2 message";
	uint8_t dgst[32];
	uint8_t sig[SM2_MAX_SIGNATURE_SIZE];
	uint8_t ct[SM2_MAX_CIPHERTEXT_SIZE];
	uint8_t pt[SM2_MAX_CIPHERTEXT_SIZE];
	size_t siglen = sizeof(sig);
	size_t ctlen = sizeof(ct);
	size_t ptlen = sizeof(pt);

	if (sm2_key_generate(&key) != 1) {
		fprintf(stderr, "[FAIL] sm2_key_generate\n");
		return -1;
	}
	if (sm2_digest(&key, msg, sizeof(msg) - 1, dgst) != 1 ||
	    sm2_sign(&key, dgst, sig, &siglen) != 1 ||
	    sm2_verify(&key, dgst, sig, siglen) != 1) {
		fprintf(stderr, "[FAIL] SM2 sign/verify\n");
		gmssl_secure_clear(&key, sizeof(key));
		return -1;
	}
	dgst[0] ^= 0x01; /* 篡改摘要：验签必须失败 */
	if (sm2_verify(&key, dgst, sig, siglen) == 1) {
		fprintf(stderr, "[FAIL] SM2 verify accepted tampered digest\n");
		gmssl_secure_clear(&key, sizeof(key));
		return -1;
	}
	dgst[0] ^= 0x01; /* 恢复摘要，测试短消息加解密 */
	if (sm2_encrypt(&key, msg, sizeof(msg) - 1, ct, &ctlen) != 1 ||
	    sm2_decrypt(&key, ct, ctlen, pt, &ptlen) != 1 ||
	    ptlen != sizeof(msg) - 1 || memcmp(pt, msg, ptlen) != 0) {
		fprintf(stderr, "[FAIL] SM2 encrypt/decrypt\n");
		gmssl_secure_clear(&key, sizeof(key));
		return -1;
	}
	printf("[OK] SM2 sign/verify(tamper reject)/encrypt/decrypt\n");
	gmssl_secure_clear(&key, sizeof(key));
	return 1;
}
```
条件：`<GMSSL_PREFIX>` 必须指向 GmSSL 3.1.1 的安装前缀；测试在临时目录运行，`SM2_KEY` 仅存在于进程内存且退出前 `gmssl_secure_clear` 清除；加密消息长度不得超过 `SM2_MAX_PLAINTEXT_SIZE-1`（本卡为 21 字节）；不把生成的私钥写入公共文件。
检测/噪声：成功输出 `[OK] SM3...`、`[OK] SM2...` 和 `[OK] SM4...`，退出码 0；任一 `[FAIL] ...` 打印到 stderr 并返回 1；签名随机化导致每次输出签名不同，不能用签名比对做回环断言；无网络访问，主机日志只出现进程启动、库加载与内存分配。

段 2 完成 SM4-CBC 加解密回环，并串起三个演示入口；SM4 密钥与解密密钥表在结束后清零。

### 2. sm2sm4_demo.c 第 2/2 段：SM4-CBC 回环与入口

`demo_sm4` 使用固定测试密钥/IV 对 21 字节明文做带填充 CBC 加密与解密，并比较明文；`main` 依次运行三个演示并返回最终状态。

```c
static int demo_sm4(void)
{
	static const uint8_t key_bytes[16] = {
		0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,
		0x08,0x09,0x0a,0x0b,0x0c,0x0d,0x0e,0x0f
	};
	static const uint8_t iv[16] = {
		0x10,0x11,0x12,0x13,0x14,0x15,0x16,0x17,
		0x18,0x19,0x1a,0x1b,0x1c,0x1d,0x1e,0x1f
	};
	const uint8_t msg[] = "cskf-lab sm4 cbc payload";
	SM4_KEY enc_key;
	SM4_KEY dec_key;
	uint8_t ct[64];
	uint8_t pt[64];
	size_t ctlen = sizeof(ct);
	size_t ptlen = sizeof(pt);

	sm4_set_encrypt_key(&enc_key, key_bytes);
	if (sm4_cbc_padding_encrypt(&enc_key, iv, msg, sizeof(msg) - 1, ct, &ctlen) != 1) {
		fprintf(stderr, "[FAIL] SM4-CBC encrypt\n");
		gmssl_secure_clear(&enc_key, sizeof(enc_key));
		return -1;
	}
	sm4_set_decrypt_key(&dec_key, key_bytes);
	if (sm4_cbc_padding_decrypt(&dec_key, iv, ct, ctlen, pt, &ptlen) != 1) {
		fprintf(stderr, "[FAIL] SM4-CBC decrypt\n");
		gmssl_secure_clear(&enc_key, sizeof(enc_key));
		gmssl_secure_clear(&dec_key, sizeof(dec_key));
		return -1;
	}
	if (ptlen != sizeof(msg) - 1 || memcmp(pt, msg, ptlen) != 0) {
		fprintf(stderr, "[FAIL] SM4-CBC plaintext mismatch\n");
		gmssl_secure_clear(&enc_key, sizeof(enc_key));
		gmssl_secure_clear(&dec_key, sizeof(dec_key));
		return -1;
	}
	printf("[OK] SM4-CBC encrypt/decrypt\n");
	gmssl_secure_clear(&enc_key, sizeof(enc_key));
	gmssl_secure_clear(&dec_key, sizeof(dec_key));
	return 1;
}

int main(void)
{
	if (demo_sm3() != 1 || demo_sm2() != 1 || demo_sm4() != 1) {
		fprintf(stderr, "[FAIL] SM2/SM3/SM4 demo failed\n");
		return 1;
	}
	printf("[OK] all GmSSL 3.1.1 demos passed\n");
	return 0;
}
```
条件：SM4 测试密钥/IV 为公开固定值，仅用于验证实现回环，禁止用于生产；CBC 加密必须使用随机 IV 并校验填充，`sm4_cbc_padding_*` 的输入输出缓冲需预留至少一个分组的填充空间；若换成 CTR/GCM，必须保证 nonce/计数器不重用。
检测/噪声：正常输出 `[OK] SM4-CBC encrypt/decrypt` 与 `[OK] all GmSSL 3.1.1 demos passed`，退出码 0；修改 `ct`/`pt` 调用参数或链接错误 GmSSL 版本会出现 `[FAIL]`、链接/符号错误或填充失败；无网络与外部文件访问。

## 预期输出与失败分支

- 成功：`<TEST_BIN>` 返回 0，stdout 依次出现 `[OK] SM3("abc") matches GB/T 32905 vector`、`[OK] SM2 sign/verify(tamper reject)/encrypt/decrypt`、`[OK] SM4-CBC encrypt/decrypt`、`[OK] all GmSSL 3.1.1 demos passed`。
- 失败：GmSSL 头文件/库版本不匹配、未链接 `libgmssl`、`sm2_key_generate` 随机源失败、SM3 向量不符、SM2 验签接受篡改摘要、SM2 加解密不一致、SM4 填充/明文不匹配时返回 1 并写 stderr；GmSSL 内部错误由 `error_print()` 输出到 stderr，不包含私钥明文。
- 边界：本示例不使用 `SM2_SIGN_CTX` 流式接口，消息较大时应改用流式签名/摘要；SM2 解密明文长度受 255 字节限制，生产数据应先做混合加密（如 [HPKE与信封加密](../../密钥封装与托管/代码卡/HPKE与信封加密.md)）。

## 对应检测观测

- 主机侧：编译与执行产生的进程（`cc`/`cmake`/`<TEST_BIN>`）、加载 `libgmssl`、临时目录写入与 test 进程退出；如导入生产环境发现 `gmssl`/`openssl` 等命令行或测试二进制异常出现在业务主机，应核对包来源与调用者。Sysmon EID 1/7/11 或 Linux `execve`/`openat` 可记录进程与文件活动，但看不到算法内部。
- 网络/协议侧：本卡无网络交互；若把同样的 GmSSL API 用于 GM/T 0024 TLCP/IKE 或 RFC 8998 套件，应核对 TLS 证书 OID、协商套件、双证书与握手失败日志（见 [机制与源码拆解.md](../机制与源码拆解.md) 第 5 节）。
- 误报边界：开发机上的 GmSSL 编译测试、固件 SM3 完整性校验、合规密码机压测都会产生大量相关进程与 SM3 计算；hashcat `-m 31100`/`35100` 只在隔离评估环境使用，出现 `$sm3$` 口令格式时按口令存储事件而非签名事件处理。ATT&CK 参考：`T1553.002`（伪造 SM2 代码签名时核对）、`T1552.004`（私钥文件暴露时核对）、`T1110.002`（离线破解场景核对）。
- 核对清单：① 是否使用 `sm2_compute_z` 与两端一致的用户 ID；② `sm2_sign`/`sm2_verify` 是否接收正确 `H(Z||M)`；③ 签名失败/篡改分支是否做过反向断言；④ SM4 是否用加密/解密两套密钥表且 IV 随机唯一；⑤ `gmssl_secure_clear` 是否覆盖私钥与临时缓冲；⑥ 是否避免把测试密钥、测试输出或真实证书写入公共路径。

## 清理与回滚

1. 删除测试目录中的 `<TEST_BIN>`、目标文件、临时构建目录与任何导出的签名/密文；`sm2_key_generate` 只生成进程内密钥，不落盘。
2. 若曾用真实密钥替换测试数组或运行于共享主机，立即作废/轮换相关 SM2 密钥与 SM4 数据密钥，核查主机日志与备份；不要尝试清理日志掩盖行为。
3. 本卡不修改系统配置、不安装包、不启动服务；回滚仅需删除测试产物并确认没有残留进程。

## 来源与许可

来源：GmSSL `v3.1.1`（提交 `d655c06b3a6b0fe8cff900f293bf0e5aac6eb0a2`，Apache-2.0），库内文件与 SHA-256 见 [上游原文/README.md](../上游原文/README.md)；GM/T 0001–0004、GB/T 32905/32907/32918 系列标准编号与 SM3 测试向量按公开标准资料核对（标准正文未归档）；OpenSSL 3.x 国密接口与 hashcat 31100/35100 依据官方文档及归档模式文件核对。取得时间 2026-12-24。本卡自写代码与说明采用 MIT；上游 GmSSL 源码为非 MIT 许可，独立归档，不并入自写 MIT 内容。适用条件：仅用于授权开发、离线核对与隔离测试环境，不用于伪造证书、绕过密码设备或攻击真实第三方系统。证据状态：文档核对（未在本机编译运行 GmSSL 示例）。
