# 拆解注释：`ldap.py` 的通道绑定令牌、Sicily/SASL NTLM 与签名发送

对应原文：[上游原文/impacket/impacket/ldap/ldap.py](../上游原文/impacket/impacket/ldap/ldap.py)（Impacket 固定提交 `0b1d15555abfcc71c9990b84e7a50d5008488107`，修改版 Apache 许可，见 [LICENSE](../上游原文/impacket/LICENSE)）。本注释只做静态逐段解释，未执行库内代码；行号以库内副本为准。

## 1. `compute_channel_binding`：从服务端证书到 LDAP CBT（L278–L323）

```python
288  rfc5929_hashes_list = (hashes.MD5, hashes.SHA1)
290  der_cert = crypto.dump_certificate(crypto.FILETYPE_ASN1, self._socket.get_peer_certificate())
291  peer_certificate = x509.load_der_x509_certificate(der_cert, default_backend())
292  peer_certificate_hash_algorithm = peer_certificate.signature_hash_algorithm
296  if peer_certificate_hash_algorithm is None:
297      self._channel_binding_error = ( ... )
304  if isinstance(peer_certificate_hash_algorithm, rfc5929_hashes_list):
305      digest = hashes.Hash(hashes.SHA256(), default_backend())
307      digest = hashes.Hash(peer_certificate_hash_algorithm, default_backend())
308  digest.update(der_cert)
309  peer_cert_digest_bytes = digest.finalize()
312  initiator_address = b'\x00'*8
313  acceptor_address = b'\x00'*8
316  application_data_raw = b'tls-server-end-point:' + peer_cert_digest_bytes
317  len_application_data = len(application_data_raw).to_bytes(4, byteorder='little', signed = False)
320  channel_binding_struct += initiator_address
321  channel_binding_struct += acceptor_address
322  channel_binding_struct += application_data
323  self.channel_binding_value = md5(channel_binding_struct).digest()
```

（节选，原文见 [ldap.py:278–323](../上游原文/impacket/impacket/ldap/ldap.py#L278-L323)。）

- L290–L292：绑定值不是来自 TLS 会话密钥，而是来自**服务端证书的 DER 编码与签名哈希算法**。因此 TLS 终止在负载均衡后，只要两侧看到的是同一终端证书，客户端一侧也能按 RFC 5929 `tls-server-end-point` 计算同样的绑定值；这与 `tls-unique` 需要会话密钥不同。
- L296–L307：证书签名算法没有独立哈希（如 Ed25519 一类不适用情形）时记录错误，随后 `_get_channel_binding_value()`（L231–L238）会在需要绑定值时抛出 `LDAPSessionError`，而不是静默返回空。若证书签名哈希是 MD5 或 SHA1，按 RFC 5929 升级到 SHA-256；其他算法沿用证书签名哈希。
- L308–L323：先取 DER 的摘要，再拼 `SEC_CHANNEL_BINDINGS` 结构：8 字节零发起方地址、8 字节零接受方地址、4 字节小端应用数据长度、`tls-server-end-point:` 前缀加证书摘要；最后对整个结构做 MD5，得到 NTLM 的 AV_CHANNEL_BINDINGS 内容。注意两处不同的哈希用途：前者选摘要，后者固定 MD5 包装结构。
- 边界：`_get_channel_binding_value()` 在非 SSL 时返回 `b''`（L231–L233）。空值意味着 Type3 没有 CBT，在服务端要求 CBT 时会被拒绝；若走 PLAIN LDAP 却用 SASL NTLM 签名，仍会生成空的 CBT。本注释不推断 Windows 端是否对 SHA-256 包装以外的情况采取同样处理，原文以 RFC 5929 和第 305–307 行为为准。

## 2. Sicily 绑定路径（L564–L583）

```python
564  negotiate = getNTLMSSPType1('', domain)
565  bindRequest['authentication']['sicilyNegotiate'] = negotiate.getData()
566  response = self.sendReceive(bindRequest)[0]['protocolOp']
575  type2 = response['bindResponse']['matchedDN']
578  channel_binding_value = self._get_channel_binding_value()
581  type3, exportedSessionKey = getNTLMSSPType3(negotiate, bytes(type2), user, password, domain, lmhash, nthash, channel_binding_value=channel_binding_value)
582  bindRequest['authentication']['sicilyResponse'] = type3.getData()
```

（节选，见 [ldap.py:564–583](../上游原文/impacket/impacket/ldap/ldap.py#L564-L583)。）

- L564：Type1 没有传 `signingRequired`，也不传 `version`，所以这一路径不请求 LDAP 消息签名，也不会带 Version/MIC 字段；它只是把 NTLM 冲击-响应做成 Sicily 专用属性。L565 和 L582 分别用 `sicilyNegotiate`/`sicilyResponse`，与标准 SASL 的 `sasl` 认证选择不同。
- L575–L578：服务端挑战被 LDAP 响应放在 `matchedDN` 中，通道绑定值来自当前 TLS socket 的证书。由于 Type1 未请求签名，若此处 TLS 是 LDAPs，Type3 仍会带 AV_CHANNEL_BINDINGS（只要非空）；这是 Sicily 路径在启用 CBT 时能通过的必要条件之一。
- 读法：不能把 Sicily 路径当成 Impacket 的默认 LDAP 中继方式；类 `login()` 的 `authenticationChoice` 默认是 `'sasl'`（L518、L584），Sicily 只是另一条分支。

## 3. SASL GSS-SPNEGO 路径：Type1/Type3 标志、MIC 与 mechListMIC（L596–L641）

```python
597  self.version = VERSION()
598  self.version['ProductMajorVersion'], self.version['ProductMinorVersion'], self.version['ProductBuild'] = 10, 0, 19041
600  negotiate = getNTLMSSPType1('', domain, signingRequired=self.__signing, use_ntlmv2=True, version=self.version)
602  blob = SPNEGO_NegTokenInit()
603  blob['MechTypes'] = [TypesMech['NTLMSSP - Microsoft NTLM Security Support Provider']]
604  blob['MechToken'] = negotiate.getData()
606  bindRequest['authentication']['sasl']['mechanism'] = 'GSS-SPNEGO'
607  bindRequest['authentication']['sasl']['credentials'] = blob.getData()
617  serverSaslCreds = response['bindResponse']['serverSaslCreds']
618  spnegoTokenResp = SPNEGO_NegTokenResp(serverSaslCreds.asOctets())
619  if spnegoTokenResp.isNegoExSelected():
620      raise LDAPSessionError(errorString='NEGOEX / PKU2U authentication is not implemented yet')
622  type2 = spnegoTokenResp['ResponseToken']
625  channel_binding_value = self._get_channel_binding_value()
628  type3, exportedSessionKey = getNTLMSSPType3(negotiate, type2, user, password, domain, lmhash, nthash, service='ldap', version=self.version, use_ntlmv2=True, channel_binding_value=channel_binding_value)
631  newmic = hmac_md5(exportedSessionKey, negotiate.getData() + NTLMAuthChallenge(type2).getData() + type3.getData())
632  type3['MIC'] = newmic
634  blob = SPNEGO_NegTokenResp()
635  blob['ResponseToken'] = type3.getData()
636  if self.__signing:
637      self.__spnego_cipher_blob = SPNEGOCipher(flags=negotiate['flags'], randomSessionKey=exportedSessionKey)
638      blob['mechListMIC'] = self.__spnego_cipher_blob.sign(b'0\x0c\x06\n+\x06\x01\x04\x01\x827\x02\x02\n', 0, reset_cipher=True).getData()
639  bindRequest['authentication']['sasl']['mechanism'] = 'GSS-SPNEGO'
640  bindRequest['authentication']['sasl']['credentials'] = blob.getData()
```

（节选，见 [ldap.py:596–L641](../上游原文/impacket/impacket/ldap/ldap.py#L596-L641)。）

- L597–L600：SASL 路径显式设置 Windows 10 19041 的 Version 与 `self.__signing`。结合 [ntlm.py:612–621](../上游原文/impacket/impacket/ntlm.py#L612-L621)，`__signing=True` 会让 Type1 请求 KEY_EXCH/SIGN/ALWAYS_SIGN/SEAL，`version` 会设置 VERSION；这两点直接决定 Type3 留有 MIC 字段，也决定能否被要求“签名 LDAP 会话”的 DC 接受。
- L602–L607：Type1 被包进 `SPNEGO_NegTokenInit`（OID/机制列表 + MechToken），SASL 机制名为 `GSS-SPNEGO`。中继器参数里说“对 LDAP 目标强制签名”，来源就是这个请求标志组合，而不是 LDAP 的 simple bind。
- L617–L622：服务端返回的 `serverSaslCreds` 再解成 `SPNEGO_NegTokenResp`，取 `ResponseToken` 作为 Type2。若服务端选了 NEGOEX/PKU2U，客户端此处不支持并报错；中继工具的 `ldaprelayclient.py` 也会显式拒绝 NEGOEX 应答，见下一篇注释。
- L625–L628：`service='ldap'` 传给 NTLMv2 构造，于是 AV_TARGET_NAME 填 `ldap/<DNS_HOSTNAME>`，用于 SPN 目标名校验。目标若是 IP 或主机名与 AD 中的 SPN 不匹配，服务端可能返回 `STRONGER_AUTH_REQUIRED`/拒绝，不能一概归因于签名策略。
- L631–L632：MIC 用导出的会话密钥对 Type1、Type2、Type3 的拼接做 HMAC-MD5。此处先调用 `type3.getData()` 再把 MIC 写回字段；类型结构在 flags 含 VERSION 时保留 16 字节 MIC 字段（[ntlm.py:428–429、L479–L484](../上游原文/impacket/impacket/ntlm.py#L479-L484)），因此校验/构造时要按固定字段理解 MIC 的参与方式，而不是把 L632 的结果当成未参与序列化的外部值。
- L636–L638：若请求了签名，再用 `SPNEGOCipher` 对 SPNEGO 机制列表（固定 DER 字节）生成 `mechListMIC`；这对应中继器 `remove_mic` 要剥离的另一个 MIC。源码的 `self.__spnego_cipher_blob.sign(...)` 基于 `exportedSessionKey`，因此转发者没有口令/会话密钥时不能重新生成它，只能删或重写协商标志以绕开校验（下文 `ntlmrelayx` 注释解释具体手法）。
- 静态风险提示：L603 只列 NTLM 机制，服务端协商到 Kerberos 就不在客户端预期内；L618 的 SPNEGO 解析依赖上游编码假设。本文未验证畸形 SPNEGO 输入对解析器的行为。

## 4. 签名后的发送/接收路径（L901–L936、L682–L704）

```python
901  def send(self, request, controls=None):
908      data = encoder.encode(message)
910      if self.__binded and self.__signing:
911          data = self.encrypt(data)
912          self.sequenceNumber += 1
913      return self._socket.sendall(data)
915  def recv_raw(self):
925      if self.__binded and self.__signing:
926          message_length = struct.unpack('!I', data[:4])[0]
936          data = self.decrypt(data)
938      return data
687  elif self.__auth_type == "NTLM-sasl":
688      signature, data = self.__spnego_cipher_blob.encrypt(data)
689      data = signature.getData() + data
690      data = len(data).to_bytes(4, byteorder = 'big', signed = False) + data
```

（节选，见 [ldap.py:901–L936](../上游原文/impacket/impacket/ldap/ldap.py#L901-L936)、[L687–L690](../上游原文/impacket/impacket/ldap/ldap.py#L687-L690)。）

- `send()` 在 `__binded and __signing` 时把每个 LDAPMessage 交给 `encrypt()`，而 NTLM-sasl 分支用 `SPNEGOCipher.encrypt` 得到签名与密文，加 4 字节大端长度前缀。`recv_raw()` 逆序去掉长度前缀、校验/解密。因此签名是**每个 LDAP 消息**的完整性与序列号机制，不是只在 Bind 上检查一次。
- 序列号由 `self.sequenceNumber += 1` 维护（L912），重放、乱序或把一个连接的消息搬到另一个连接会在签名/序列号处失败。CBT 则绑定到 TLS 证书；签名绑定到 NTLM 会话密钥与序列号。两者检查对象不同：CBT 防跨 TLS 会话中继，签名防会话内消息被篡改/注入，不能互相替代。
- `__auth_type` 在 NTLM-sasl 分支被设置为 `NTLM-sasl`（L678），但 `encrypt()` 只在 `__binded and __signing` 时被调用；若连接协商了 NTLM 而未请求签名，后续明文 LDAP 仍可工作，源码也只会在启用时走签名分支。若服务端要求签名而客户端未请求，拒绝通常发生在 Bind 阶段，尚未走到 L682。
- 未覆盖：`GSS_Wrap_LDAP`/Kerberos 分支（L683–L686）不在本专题范围；TLS 套接字初始化的 `set_cipher_list('ALL:@SECLEVEL=0')` 允许旧算法，这是实验工具的兼容性选择，不应当作生产 TLS 配置参考。