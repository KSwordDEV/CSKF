# HPKE 与信封加密（R-DEEP-126）

语言/运行时：Go 1.27（标准库 `crypto/hpke`，无需第三方模块） ｜ 平台与架构：Linux/Windows/macOS x64 或 arm64（仅本地文件与隔离靶场） ｜ 依赖与版本：Go 1.27.1（`crypto/hpke`、`crypto/ecdh`、`crypto/aes`、`crypto/cipher`）；对照 age `v1.2.1` 与 AWS KMS API ｜ 前提与权限：自有测试目录与测试密钥，命令仅读写本机文件；不访问真实 KMS、不作真实凭据分发 ｜ 动作：用 HPKE Base 模式封装 32 字节随机 DEK，再用 AES-256-GCM 加密正文并把 `enc`/`wrapped_key`/`nonce`/`ciphertext` 写入信封 JSON，解密时反向校验 ｜ 占位符：`<PRIV_KEY_FILE>`、`<PUB_KEY_FILE>`、`<IN_FILE>`、`<ENVELOPE_FILE>`、`<OUT_FILE>`、`<AAD>`、`<BIN>` ｜ 证据状态：文档核对

构建：`go build -o <BIN> hpke_envelope.go`（Go 1.27+；本机已做语法与回环冒烟校验，结果不替代授权环境验证）

机制与上游依据：RFC 9180 定义 HPKE 的 KEM、KDF、AEAD 组合与 `SetupBaseS`/`SetupBaseR`、`Seal`/`Open`、导出接口，归档见 [rfc9180.txt](上游原文/RFC9180/rfc9180.txt)；Go 标准库 `crypto/hpke` 按 RFC 9180 实现 `NewSender`/`NewRecipient`/`Seal`/`Open`，其文档在本机 `go doc crypto/hpke`。本卡把 HPKE 用作**密钥封装层**而非直接加密大文件：每条消息生成 32 字节随机 DEK，HPKE 的 `enc` 是临时公钥、`Seal` 输出是包裹后的 DEK，正文用同一 DEK 的 AES-256-GCM 加密；AAD 同时绑定两层，篡改任一字段都会在解封或 Open 阶段失败。信封 `suite` 固定为 `DHKEM_X25519_HKDF_SHA256_AES_256_GCM`，拒绝版本或套件不符的输入，避免算法降级。

与 `age v1.2.1` 的差异（静态摘录）：age 的文件密钥（file key）被每个收件人分别包装成 stanza，`age.go` L125/L208 提供 `Encrypt`/`Decrypt`，`primitives.go` L52-63 用 `fileKey` 派生 HMAC 密钥校验头部，L65-72 用 `fileKey + nonce` 派生流加密密钥；`scrypt.go` L64-99 对口令收件人生成 16 字节随机盐（L62）、以 `logN=18` 默认工作因子调用 scrypt，再用一次性 ChaCha20-Poly1305 包装 file key（L19-39 的 `aeadEncrypt` 固定零 nonce，前提是密钥只使用一次），L102-116 的 `WrapWithLabels` 给口令收件人加随机标签防止与其他收件人混用。本卡与 age 都采用“一条数据一把 DEK/文件密钥、封装层绑定元数据”的信封模型；区别是本卡使用 HPKE X25519 + AES-256-GCM、单收件人、无头部 HMAC，age v1.2.1 使用 X25519/scrypt stanza + ChaCha20-Poly1305 并支持多收件人。需要多收件人或门限恢复时，应把 DEK 分别用各收件人公钥（或 Shamir 份额）封装，而不是复用同一 `enc`。

AWS KMS 对照（文档核对，不随卡运行）：KMS 的 `Encrypt`/`Decrypt` 是托管的密钥封装服务，`Encrypt` 返回 `CiphertextBlob`，调用方应在请求中传 `EncryptionContext`（键值对映射为 AAD）并在 `Decrypt` 时提供相同上下文；`KeyId` 可用密钥 ARN/ID/别名，生产环境应限制 `kms:Encrypt`/`kms:Decrypt` 的 IAM 主体、用独立密钥与别名隔离环境、打开 CloudTrail 数据事件或用 KMS 密钥策略审计，并避免把 `CiphertextBlob` 与明文 DEK 写日志。age 1.2 的命令行示例（仅本地测试文件）：`age-keygen -o <PRIV_KEY_FILE>`、`age -r <AGE_PUBLIC_KEY> -o <OUT_FILE>.age <IN_FILE>`、`age -d -i <PRIV_KEY_FILE> <OUT_FILE>.age`；本卡不实现 age 兼容格式，二者只共享信封思路。

段 1 定义信封结构与 HPKE 封装流程；`newRecipientKey` 只在本机生成测试密钥，私钥以 0600 写入。

### 1. hpke_envelope.go 第 1/3 段：常量、信封结构与封包

`sealEnvelope` 先校验公钥长度，再调用 `hpke.NewSender` 得到 `enc` 与发送方上下文；随机 DEK 仅用于 AES-GCM 正文加密，返回前清零。

```go
package main

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdh"
	"crypto/hpke"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
)

const (
	envelopeVersion = 1
	envelopeSuite   = "DHKEM_X25519_HKDF_SHA256_AES_256_GCM"
	hpkeInfo        = "cskf-lab/hpke-envelope/v1"
	dekSize         = 32
	maxInputBytes   = 64 << 20 // 64 MiB：教学卡限制单次内存读取，生产应改流式加密
)

// envelope 是输出到磁盘的脱敏信封；字段均为 base64，不含明文与私钥。
type envelope struct {
	Version    int    `json:"version"`
	Suite      string `json:"suite"`
	Enc        string `json:"enc"`
	AAD        string `json:"aad"`
	WrappedKey string `json:"wrapped_key"`
	Nonce      string `json:"nonce"`
	Ciphertext string `json:"ciphertext"`
}

func b64(b []byte) string { return base64.StdEncoding.EncodeToString(b) }

func b64d(s string) ([]byte, error) { return base64.StdEncoding.DecodeString(s) }

// newRecipientKey 生成 X25519 收件人密钥；私钥仅写本地 0600 文件，绝不入日志。
func newRecipientKey() (privRaw, pubRaw []byte, err error) {
	priv, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		return nil, nil, fmt.Errorf("generate recipient key: %w", err)
	}
	return priv.Bytes(), priv.PublicKey().Bytes(), nil
}

// sealEnvelope 用 HPKE 封装随机 DEK，再用 DEK 对正文做 AES-256-GCM。
func sealEnvelope(pubRaw, aad, plaintext []byte) (*envelope, error) {
	if len(pubRaw) != 32 {
		return nil, errors.New("recipient public key must be 32 bytes")
	}
	pub, err := ecdh.X25519().NewPublicKey(pubRaw)
	if err != nil {
		return nil, fmt.Errorf("parse recipient public key: %w", err)
	}
	hpkePub, err := hpke.NewDHKEMPublicKey(pub)
	if err != nil {
		return nil, fmt.Errorf("wrap hpke public key: %w", err)
	}
	// HPKE 只加密 32 字节 DEK；info 在两端口令必须一致，防止降级调用。
	enc, sender, err := hpke.NewSender(hpkePub, hpke.HKDFSHA256(), hpke.AES256GCM(), []byte(hpkeInfo))
	if err != nil {
		return nil, fmt.Errorf("hpke sender: %w", err)
	}
	dek := make([]byte, dekSize)
	if _, err := rand.Read(dek); err != nil {
		return nil, fmt.Errorf("random dek: %w", err)
	}
	defer clear(dek) // 返回前清零栈上 DEK，减少内存残留
	wrappedKey, err := sender.Seal(aad, dek)
	if err != nil {
		return nil, fmt.Errorf("hpke seal dek: %w", err)
	}
	block, err := aes.NewCipher(dek)
	if err != nil {
		return nil, fmt.Errorf("aes cipher: %w", err)
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, fmt.Errorf("aes-gcm: %w", err)
	}
	nonce := make([]byte, gcm.NonceSize())
	if _, err := rand.Read(nonce); err != nil {
		return nil, fmt.Errorf("random nonce: %w", err)
	}
	ciphertext := gcm.Seal(nil, nonce, plaintext, aad) // AAD 绑定到信封明文上下文
	return &envelope{
		Version: envelopeVersion, Suite: envelopeSuite,
		Enc: b64(enc), AAD: b64(aad), WrappedKey: b64(wrappedKey),
		Nonce: b64(nonce), Ciphertext: b64(ciphertext),
	}, nil
}
```
条件：仅在本机回环与授权测试目录运行；`<PUB_KEY_FILE>` 必须来自可信测试收件人，AAD 两段必须一致；不得把生产私钥或真实 KMS 密文写入示例文件。
检测/噪声：成功封包产生 `<ENVELOPE_FILE>`（JSON，字段 `version`/`suite`/`enc`/`wrapped_key`/`nonce`/`ciphertext`），不产生网络日志；失败的 `parse recipient public key`/`hpke sender`/`random dek` 写 stderr 并以 1 退出。

段 2 是解封与输入上限函数；先校验套件与字段长度，再调用 `hpke.NewRecipient` 解出 DEK，最后用 AES-GCM 验证并返回明文。

### 2. hpke_envelope.go 第 2/3 段：解封与有界读取

`openEnvelope` 中任一 base64 解码、HPKE 解封、长度或 GCM 校验失败都直接返回错误，不返回部分明文；`readLimited` 用 `os.Stat` 限制 64 MiB。

```go
// openEnvelope 先由 HPKE 解出 DEK，再校验 AAD 与密文，任一失败都不返回明文。
func openEnvelope(privRaw []byte, env *envelope) ([]byte, error) {
	if env == nil || env.Version != envelopeVersion || env.Suite != envelopeSuite {
		return nil, errors.New("unsupported envelope version or suite")
	}
	if len(privRaw) != 32 {
		return nil, errors.New("recipient private key must be 32 bytes")
	}
	enc, err := b64d(env.Enc)
	if err != nil {
		return nil, fmt.Errorf("decode enc: %w", err)
	}
	aad, err := b64d(env.AAD)
	if err != nil {
		return nil, fmt.Errorf("decode aad: %w", err)
	}
	wrapped, err := b64d(env.WrappedKey)
	if err != nil {
		return nil, fmt.Errorf("decode wrapped key: %w", err)
	}
	nonce, err := b64d(env.Nonce)
	if err != nil {
		return nil, fmt.Errorf("decode nonce: %w", err)
	}
	ct, err := b64d(env.Ciphertext)
	if err != nil {
		return nil, fmt.Errorf("decode ciphertext: %w", err)
	}
	priv, err := ecdh.X25519().NewPrivateKey(privRaw)
	if err != nil {
		return nil, fmt.Errorf("parse recipient private key: %w", err)
	}
	hpkePriv, err := hpke.NewDHKEMPrivateKey(priv)
	if err != nil {
		return nil, fmt.Errorf("wrap hpke private key: %w", err)
	}
	recipient, err := hpke.NewRecipient(enc, hpkePriv, hpke.HKDFSHA256(), hpke.AES256GCM(), []byte(hpkeInfo))
	if err != nil {
		return nil, fmt.Errorf("hpke recipient: %w", err)
	}
	dek, err := recipient.Open(aad, wrapped)
	if err != nil {
		return nil, fmt.Errorf("hpke open dek: %w", err)
	}
	defer clear(dek)
	if len(dek) != dekSize {
		return nil, errors.New("unexpected dek length")
	}
	block, err := aes.NewCipher(dek)
	if err != nil {
		return nil, fmt.Errorf("aes cipher: %w", err)
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, fmt.Errorf("aes-gcm: %w", err)
	}
	if len(nonce) != gcm.NonceSize() {
		return nil, errors.New("unexpected nonce length")
	}
	plaintext, err := gcm.Open(nil, nonce, ct, aad)
	if err != nil {
		return nil, fmt.Errorf("aes-gcm open payload: %w", err)
	}
	return plaintext, nil
}

func readLimited(path string) ([]byte, error) {
	st, err := os.Stat(path)
	if err != nil {
		return nil, fmt.Errorf("stat %s: %w", path, err)
	}
	if st.Size() > maxInputBytes {
		return nil, fmt.Errorf("input exceeds %d bytes", maxInputBytes)
	}
	return os.ReadFile(path)
}

func usage() {
	fmt.Fprintln(os.Stderr, "usage: hpke_envelope <keygen|seal|open> [flags]")
}
```
条件：`<PRIV_KEY_FILE>` 必须与封包时公钥配对且权限为 0600；`<ENVELOPE_FILE>` 超过 64 MiB 或 `enc`/`aad`/`nonce` 非法时拒绝读取；不要对来自不明来源的密文解密后直接执行内容。
检测/噪声：成功解包写 `<OUT_FILE>`（0600）并以 0 退出；篡改 `enc`/`wrapped_key`/`nonce`/`ciphertext` 或换用错误私钥会分别出现 `hpke open dek`/`aes-gcm open payload` 错误；错误信息不包含密钥或明文。

段 3 是三个子命令与进程入口；只做本地文件读写，不发起网络请求。

### 3. hpke_envelope.go 第 3/3 段：keygen/seal/open 子命令

`runKeygen` 写私钥 0600、公钥 0644；`runSeal` 读取明文并输出 0600 信封 JSON；`runOpen` 解析 JSON 后调用 `openEnvelope`，失败以 1 退出。

```go
func runKeygen(args []string) error {
	fs := flag.NewFlagSet("keygen", flag.ContinueOnError)
	privPath := fs.String("priv", "", "recipient private key output path")
	pubPath := fs.String("pub", "", "recipient public key output path")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *privPath == "" || *pubPath == "" {
		return errors.New("keygen requires -priv and -pub")
	}
	priv, pub, err := newRecipientKey()
	if err != nil {
		return err
	}
	if err := os.WriteFile(*privPath, priv, 0600); err != nil {
		return err
	}
	if err := os.WriteFile(*pubPath, pub, 0644); err != nil {
		return err
	}
	clear(priv)
	return nil
}

func runSeal(args []string) error {
	fs := flag.NewFlagSet("seal", flag.ContinueOnError)
	pubPath := fs.String("pub", "", "recipient public key file")
	inPath := fs.String("in", "", "plaintext input file")
	outPath := fs.String("out", "", "envelope JSON output file")
	aad := fs.String("aad", "", "authenticated context string")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *pubPath == "" || *inPath == "" || *outPath == "" {
		return errors.New("seal requires -pub, -in and -out")
	}
	pub, err := os.ReadFile(*pubPath)
	if err != nil {
		return err
	}
	plaintext, err := readLimited(*inPath)
	if err != nil {
		return err
	}
	env, err := sealEnvelope(pub, []byte(*aad), plaintext)
	if err != nil {
		return err
	}
	raw, err := json.MarshalIndent(env, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(*outPath, raw, 0600)
}

func runOpen(args []string) error {
	fs := flag.NewFlagSet("open", flag.ContinueOnError)
	privPath := fs.String("priv", "", "recipient private key file")
	inPath := fs.String("in", "", "envelope JSON input file")
	outPath := fs.String("out", "", "plaintext output file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *privPath == "" || *inPath == "" || *outPath == "" {
		return errors.New("open requires -priv, -in and -out")
	}
	priv, err := os.ReadFile(*privPath)
	if err != nil {
		return err
	}
	defer clear(priv)
	raw, err := readLimited(*inPath)
	if err != nil {
		return err
	}
	var env envelope
	if err := json.Unmarshal(raw, &env); err != nil {
		return fmt.Errorf("decode envelope: %w", err)
	}
	plaintext, err := openEnvelope(priv, &env)
	if err != nil {
		return err
	}
	return os.WriteFile(*outPath, plaintext, 0600)
}

func main() {
	if len(os.Args) < 2 {
		usage()
		os.Exit(2)
	}
	var err error
	switch os.Args[1] {
	case "keygen":
		err = runKeygen(os.Args[2:])
	case "seal":
		err = runSeal(os.Args[2:])
	case "open":
		err = runOpen(os.Args[2:])
	default:
		usage()
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}
```
条件：只在本地测试目录运行；`-aad` 用固定的业务上下文（如 `<AAD>`），不要用会泄露敏感信息的字符串；`-priv`/`-out` 写入路径须为测试目录且不会被同步到公共位置。
检测/噪声：正常流程是 `keygen` 生成 `<PRIV_KEY_FILE>`/`<PUB_KEY_FILE>`，`seal` 生成 `<ENVELOPE_FILE>`，`open` 还原 `<IN_FILE>`；错误套件、截断 base64、错误 AAD、换钥都会返回 1 并打印 `error: ...`；无网络连接，因此主机日志仅见文件创建/读取与进程启动，不产生 TLS/HTTP 噪声。

## 预期输出与失败分支

- 成功：`<BIN> keygen -priv <PRIV_KEY_FILE> -pub <PUB_KEY_FILE>` 返回 0，私钥 32 字节、公钥 32 字节；`<BIN> seal -pub <PUB_KEY_FILE> -in <IN_FILE> -out <ENVELOPE_FILE> -aad <AAD>` 返回 0，信封 JSON 含 `suite=DHKEM_X25519_HKDF_SHA256_AES_256_GCM`；`<BIN> open -priv <PRIV_KEY_FILE> -in <ENVELOPE_FILE> -out <OUT_FILE>` 返回 0，`<OUT_FILE>` 与 `<IN_FILE>` 字节一致。
- 失败：未给子命令返回 2；缺少必填参数或输入超过 64 MiB 返回 1；`suite`/`version` 被改、`enc` 非法、换错私钥、改 `aad`/`nonce`/`ciphertext` 均在 HPKE 或 AES-GCM 验证处返回 1；错误信息只含上下文，不含密钥与明文。

## 对应检测观测

- 主机侧：Go 进程启动 (`Image`/`CommandLine` 含 `keygen`/`seal`/`open`)、测试目录文件写入/读取（Sysmon EID 11/1 或 Linux `openat`）、私钥文件权限是否为 `0600`、信封 JSON 是否被复制到公共目录或日志；注意 Go 工具自身无网络连接，若出现异常外联应另行调查。
- 文件/制品侧：检查信封 JSON 的 `suite` 是否为允许值、`enc`/`nonce`/`wrapped_key`/`ciphertext` 长度是否合理、是否包含明文或私钥字段；比对 `aad` 与业务上下文；对大批量同一公钥封包做速率基线。
- 云 KMS 对照侧（若改用 AWS KMS）：CloudTrail `eventName` 为 `Encrypt`/`Decrypt`、`requestParameters.keyId`、`requestParameters.encryptionContext`、`userIdentity`、`sourceIPAddress`、`errorCode`（`AccessDenied`/`KMSInvalidStateException`）；重点核对非预期主体、跨环境密钥别名、缺少 encryptionContext 或频繁 `Decrypt` 失败。ATT&CK 参考：`T1573.002`（Asymmetric Cryptography，HSM/KMS 密钥封装滥用时核对）、`T1552.004`（Private Keys，私钥落盘场景）；不把单一字段当恶意结论。
- 误报边界：本地开发与 CI 自动化测试会频繁生成临时密钥和信封；合法备份、密钥轮换与多环境 KMS 别名会产生 `Encrypt`/`Decrypt` 周期峰值；需按资产、目录与 IAM 主体白名单收敛。

## 清理与回滚

1. 停止运行后删除测试目录中的 `<PRIV_KEY_FILE>`、`<PUB_KEY_FILE>`、`<ENVELOPE_FILE>`、`<OUT_FILE>`、`<IN_FILE>` 与可执行文件 `<BIN>`；确认没有同步到版本库、聊天或日志。
2. 若私钥或明文曾落到非测试位置，视为已暴露：作废对应测试密钥、重新生成，不尝试用同一密钥继续加密；对真实 KMS 密钥则停用/轮换并核查 CloudTrail。
3. 本卡不修改系统配置、不安装模块、不写注册表/服务；直接删除生成文件即可回滚，无后台进程残留。

## 来源与许可

来源：Go 1.27.1 标准库 `crypto/hpke`（RFC 9180 Base 模式）与 RFC 9180（IRTF，2022-02，库内 [rfc9180.txt](上游原文/RFC9180/rfc9180.txt)）、RFC 7518（IETF，2015-05，库内 [rfc7518.txt](上游原文/RFC7518/rfc7518.txt)）、age `v1.2.1`（提交 `482cf6fc9babd3ab06f6606762aac10447222201`，BSD-3-Clause，库内 [上游原文/README.md](上游原文/README.md)）；AWS KMS `Encrypt`/`Decrypt` 与 `EncryptionContext` 依据公开 API 文档核对，未归档页面。取得时间 2026-12-24。本卡自写代码与说明采用 MIT；上游原文为独立归档，不并入自写 MIT 内容。适用条件：仅用于授权测试、自有数据与离线实验；不包含真实 KMS 密钥/凭据、不针对真实第三方系统，不提供托管密钥绕过手段。证据状态：文档核对（源码语法与本机回环冒烟仅作构建校验，不标靶场实测）。
