# 拆解注释 02：Chromium 密钥提供者与 `Encryptor` 封装

注释对象：`上游原文/chromium-os_crypt/`（Chromium `components/os_crypt` 与 `chrome/browser/os_crypt`），固定提交 `e90d7c0d8bdb18644ca2f503fc8f09901d54034d`，许可 BSD 3-Clause。目录与上游路径的对应关系见 [上游原文/README.md](../上游原文/README.md) 第 2 节。

这份注释按「谁持有密钥、密钥怎么解、密文怎么排、失败怎么分类」四步走，每一节先把原文片段摘出来（行号取自同一提交），再说明它决定了什么。

---

## 1. `KeyRing`：一套密钥表，按标签路由

定位：[async/common/encryptor.h:124](../上游原文/chromium-os_crypt/async/common/encryptor.h#L124)、[:179-210](../上游原文/chromium-os_crypt/async/common/encryptor.h#L179-L210)。

```cpp
using KeyRing = std::map</*tag=*/std::string, std::optional<Key>>;
```

- key 是 3 字节的 provider 标签（`v10`、`v20`、`v11`），value 是「可能有、也可能没有」的密钥。用 `std::optional` 而不是空指针，是为了区分「这个标签我认识但取不到键」与「这个标签我不认识」。
- 构造函数 `Encryptor(KeyRing keys, const std::string& provider_for_encryption)`（[:179](../上游原文/chromium-os_crypt/async/common/encryptor.h#L179)）把两件事分开：**解密时按密文自带标签查表，加密时只用指定的那一个 provider**（[:203-210](../上游原文/chromium-os_crypt/async/common/encryptor.h#L203-L210) 的注释即此意）。
- 安全含义：`Encryptor` 是可跨进程传递的对象（`async/README.md` 说明它可按需经 mojo 传给需要加解密的子进程）。**谁拿到 `Encryptor`，谁就能解它 KeyRing 里的全部标签**，因此进程边界在这一层不再提供密码学保护，只剩 Chromium 的进程模型在约束。

## 2. DPAPI provider：四步校验，一步都不能省

定位：[async/browser/dpapi_key_provider.cc:76-104](../上游原文/chromium-os_crypt/async/browser/dpapi_key_provider.cc#L76-L104)。

```cpp
if (!decoded) {
  return base::unexpected(KeyStatus::kKeyDecodeFailure);
}
if (decoded->size() < std::size(kDPAPIKeyPrefix)) {
  return base::unexpected(KeyStatus::kKeyTooShort);
}
if (!std::equal(decoded->begin(),
                decoded->begin() + std::size(kDPAPIKeyPrefix),
                kDPAPIKeyPrefix)) {
  return base::unexpected(KeyStatus::kInvalidKeyHeader);
}

auto decrypted_key = DecryptKeyWithDPAPI(encrypted_key_data);
if (!decrypted_key) {
  return base::unexpected(KeyStatus::kDPAPIDecryptFailure);
}
if (decrypted_key->size() != Encryptor::Key::kAES256GCMKeySize) {
  return base::unexpected(KeyStatus::kInvalidKeyLength);
}
return Encryptor::Key(*decrypted_key, mojom::Algorithm::kAES256GCM);
```

逐段说明：

- 第一步失败（`!decoded`）表示 `Local State` 里的字符串不是合法 Base64；第三步失败表示前缀不是 `DPAPI`（可能是别家浏览器、或已损坏）。这两种都属于「这份数据不该给我」。
- 第五步是唯一调用 DPAPI 的地方：`DecryptKeyWithDPAPI` 内部 `flags` 传 0、不传可选熵、不传描述（[:46-47](../上游原文/chromium-os_crypt/async/browser/dpapi_key_provider.cc#L46-L47)）。**没有熵**意味着任何拿到主密钥的上下文都能解；**没有描述**意味着 `CRYPTPROTECT_AUDIT` 不会触发（见 [机制与源码拆解.md](../机制与源码拆解.md) 第 6 节）。
- 第六步校验长度必须正好 32 字节：DPAPI 只负责保密，不保证语义长度，长度检查是 provider 自己的契约。
- 最终算法固定在 `kAES256GCM`，与旧版 `v10` 数据实际使用的 AES-256-GCM 一致；旧 CBC 数据由 `Encryptor` 的解密分支单独兼容（见第 7 节）。

## 3. 失败状态为什么必须细分

定位：同文件 [:118-139](../上游原文/chromium-os_crypt/async/browser/dpapi_key_provider.cc#L118-L139)。

六个 `KeyStatus` 里只有一个映射成「临时」：`kDPAPIDecryptFailure`。其余（`kKeyDecodeFailure`、`kKeyTooShort`、`kInvalidKeyHeader`、`kInvalidKeyLength`、`kEncryptionAvailableFailure`）都是「永久」。

这个划分不是风格问题：临时状态会被上层记住并**稍后重试**，永久状态会触发「换一把新密钥」的流程。如果把「主密钥暂时取不到」（用户尚未登录、组策略刚下发）误判为永久，Chromium 会生成新密钥并覆盖偏好，旧数据就此不可解。读这段代码时应当把它当成**数据可用性契约**，而不是错误处理细节。

## 4. 密钥本身在内存里也是密文

定位：[async/common/encryptor.cc:118-121](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L118-L121)（解密侧）、[:56-60](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L56-L60)（构造侧）。

```cpp
::CryptUnprotectMemory(std::data(decrypted_key),
                       std::size(decrypted_key),
                       CRYPTPROTECTMEMORY_SAME_PROCESS);
key = base::span<const uint8_t>(decrypted_key);
```

- 构造时若密钥未加密，立即用 `CryptProtectMemory(..., CRYPTPROTECTMEMORY_SAME_PROCESS)` 就地加密；使用时解开到一个栈上缓冲，用完 `SecureZeroMemory`。
- `SAME_PROCESS` 是这里的关键约束：同一进程内可解，跨进程（包括读别的进程内存）拿到的只是密文。因此「从内存镜像里捞 Chrome 密钥」的做法，其可行性与「是否在目标进程内执行」强相关，而不是「是否有内存镜像」。
- 这层保护与 DPAPI 主密钥无关：即使已经拿到 `Local State` 并解开，进程内存里仍然只有密文副本。

## 5. 加密：随机 nonce 前置，GCM 无附加数据

定位：[async/common/encryptor.cc:125-137](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L125-L137)。

```cpp
DCHECK_EQ(kNonceLength,
          crypto::aead::NonceSizeFor(crypto::aead::AES_256_GCM));

std::array<uint8_t, kNonceLength> nonce = {};
crypto::RandBytes(nonce);
std::vector<uint8_t> ciphertext =
    crypto::aead::Seal(crypto::aead::AES_256_GCM, key, plaintext, nonce,
                       /*associated_data=*/{});

// Nonce goes at the front of the ciphertext.
ciphertext.insert(ciphertext.begin(), nonce.cbegin(), nonce.cend());
```

- nonce 长度在编译期被断言与 AES-256-GCM 的要求一致（12 字节），并随机生成。随机 nonce 的碰撞概率随同一密钥下的加密次数增长，这是选随机而非计数器的代价，实践上由「每个 profile 一个 key + 计数规模有限」兜住。
- `associated_data` 传空：**密文不绑定任何上下文**。同一条 `encrypted_value` 搬到同一 profile 的另一行，只要能解就会照常解出。做「Cookie 搬运」分析时这是前提；做检测时它意味着「密文自身无法证明来源」。
- nonce 被插到密文最前面，所以外部看到的布局是「标签 + nonce + 密文 + GCM tag」。

## 6. 旧路径：AES-128-CBC 与固定 IV

定位：[async/common/encryptor.cc:138-142](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L138-L142)、[:39-42](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L39-L42)。

```cpp
case mojom::Algorithm::kAES128CBC: {
  std::vector<uint8_t> ciphertext = crypto::aes_cbc::Encrypt(
      key_, base::as_byte_span(kFixedIvForAes128Cbc), plaintext);
  return ciphertext;
}
```

- IV 是常量（16 个空格）。CBC 配固定 IV 会泄露「相同明文前缀产生相同密文前缀」，这是历史遗留格式，不是当前设计选择。
- 之所以还要支持：磁盘上存在大量 `v10` 时期的 CBC 数据，必须能读。

## 7. 解密：取 nonce，以及一次「空密钥」回退

定位：[async/common/encryptor.cc:170-191](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L170-L191)。

```cpp
// The nonce is at the start of the ciphertext and must be removed.
auto nonce = ciphertext.first(kNonceLength);
auto data = ciphertext.subspan(kNonceLength);

return crypto::aead::Open(crypto::aead::AES_256_GCM, key, data, nonce,
                          /*associated_data=*/{});
...
case mojom::Algorithm::kAES128CBC: {
  auto plaintext =
      crypto::aes_cbc::Decrypt(key_, kFixedIvForAes128Cbc, ciphertext);
  if (plaintext.has_value()) {
    return plaintext;
  }
  // Decryption failed - try the empty fallback key. See
  // https://crbug.com/40055416.
  // PBKDF2-HMAC-SHA1(1 iteration, key = "", salt = "saltysalt")
  constexpr auto kEmptyKey = std::to_array<uint8_t>(
      {0xd0, 0xd0, 0xec, 0x9c, 0x7d, 0x77, 0xd4, 0x3a, 0xc5, 0x41, 0x87,
       0xfa, 0x48, 0x18, 0xd1, 0x7f});
  return crypto::aes_cbc::Decrypt(kEmptyKey, kFixedIvForAes128Cbc,
                                  ciphertext);
}
```

- 前一分支是标准 AEAD 用法：nonce 与密文分离后交给 `Open`，认证失败即整体失败，不会返回部分明文。
- CBC 分支先正常解一次；失败才用**硬编码 16 字节**再解一次。那 16 字节就是「空口令 + `saltysalt`、1 轮 PBKDF2-HMAC-SHA1」的产物，注释里写明了来源与 bug 号。
- 后果：一批历史 CBC 数据在**没有真实密钥**时也能解。这不是漏洞报告，而是兼容性设计；但它确实让「解不开就是没密钥」这个直觉在旧数据上失效。做检测或取证时应先判断数据是 GCM 还是 CBC。

## 8. 标签轮询与三种结局

定位：[async/common/encryptor.cc:223-288](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L223-L288)。

`EncryptString` 在密文前插入加密所用 provider 的标签（[:238-239](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L238-L239)）；`DecryptData` 则：

1. 取前 3 字节作标签，在 `KeyRing` 里查（[:256-263](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L256-L263)）；
2. 查不到该标签、或标签存在但 key 为 `nullopt`，返回 `kTemporarilyUnavailable`（[:279-281](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L279-L281)）——即「等密钥就绪再试」；
3. 解密成功则返回明文；若该标签不是当前加密 provider，附带 `should_reencrypt` 标记（[:266-270](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L266-L270)），上层可顺手升级密文；
4. 解密失败返回永久错误（[:271-276](../上游原文/chromium-os_crypt/async/common/encryptor.cc#L271-L276)）。

这段逻辑解释了新老数据共存：同一个数据库里可以同时有 `v10` 与 `v20` 记录，逐条按标签解密，`v20` 密钥不可用时只是那几条暂时失败，不会让整个 profile 崩掉。

## 9. App-Bound 的存取：`APPB` 前缀与「永久失败就换钥」

定位：[chrome/app_bound_encryption_provider_win.cc:268-302](../上游原文/chromium-os_crypt/chrome/app_bound_encryption_provider_win.cc#L268-L302)（读）、[:304-315](../上游原文/chromium-os_crypt/chrome/app_bound_encryption_provider_win.cc#L304-L315)（写）、[:336-347](../上游原文/chromium-os_crypt/chrome/app_bound_encryption_provider_win.cc#L336-L347)（失败处理）。

- 读：Base64 解码后校验 4 字节前缀 `APPB`（[头文件 :46](../上游原文/chromium-os_crypt/chrome/app_bound_encryption_provider_win.h#L46)），要求剩余长度不小于 32 字节，然后交给提权服务的 COM 接口解。
- 写：把提权服务返回的密文前面加 `APPB` 再 Base64 写入 `os_crypt.app_bound_encrypted_key`（[头文件 :41](../上游原文/chromium-os_crypt/chrome/app_bound_encryption_provider_win.h#L41)）。
- 失败：若判定为**永久**失败，走 `GenerateAndPersistNewKeyInternal` 生成新密钥并覆盖偏好。也就是说一次误判会不可逆地丢弃旧密钥；这与第 3 节的状态划分是同一套契约的两面。
- 数据侧标签是 `v20`（[头文件 :50](../上游原文/chromium-os_crypt/chrome/app_bound_encryption_provider_win.h#L50)），与密钥侧的 `APPB` 不是一回事：前者标在每条 Cookie/密码密文前，后者标在 `Local State` 的密钥字符串前。混淆这两者会直接读错文件。

## 10. 小结：这张图里真正的边界在哪

- **文件边界**：`Local State` 里的密钥是密文，`logins`/`cookies` 里是二次密文。单拿文件，`v10` 需要 DPAPI 主密钥，`v20` 需要提权服务。
- **进程边界**：`Encryptor` 可跨进程传递，但内存中的 `Key` 是 `SAME_PROCESS` 加密的；跨进程不等于可解。
- **用户边界**：DPAPI 把 `v10` 密钥绑到用户；同机另一个用户解不开。
- **应用边界**：`v20` 把密钥绑到「被提权服务认可的调用者」，这是唯一一条不依赖用户凭据的边界。

以上均为对固定提交的静态阅读，未编译 Chromium，也未在任何主机上运行解密。

