# 拆解注释：`ntlm.py` 的消息流、NTLMv2 响应与会话密钥

对应原文：[上游原文/impacket/impacket/ntlm.py](../上游原文/impacket/impacket/ntlm.py)。上游为 Fortra Impacket，固定提交 `0b1d15555abfcc71c9990b84e7a50d5008488107`，随附修改版 Apache 许可（[LICENSE](../上游原文/impacket/LICENSE)）。以下只引用必要片段，中文注释与原文分列；未编译或执行本文件，行号以该固定提交的副本为准。

## 1. 入口显式选择 NTLMv1 或 NTLMv2（L40–L49）

```python
40 def computeResponse(flags, serverChallenge, clientChallenge, serverName, domain, user, password, lmhash='', nthash='',
41                     use_ntlmv2=USE_NTLMv2, channel_binding_value=b'', service='cifs', include_mic=False):
42     if use_ntlmv2:
43         return computeResponseNTLMv2(...)
47     else:
48         return computeResponseNTLMv1(...)
```

（代码块为节选，省略部分参数未改动逻辑；原文见 [ntlm.py:40–49](../上游原文/impacket/impacket/ntlm.py#L40-L49)。）

- L40–L41：入口参数把 `channel_binding_value`、`service`、`include_mic` 显式透传给 NTLMv2 计算，这说明通道绑定与 MIC 不是在 Type3 外层临时拼的，而是参与 `TargetInfo`/`temp` 的构造。
- L42–L49：`use_ntlmv2` 是 Python 层开关，不读写 Type1 协商标志；`USE_NTLMv2=True` 定义在文件开头。因此抓包时不能用一个名为“NTLMv2”的标志判断版本，必须看 Type3 的 NTLM 响应长度/格式或计算路径。

## 2. Type1：协商标志怎样被置位（L597–L627）

```python
597 def getNTLMSSPType1(workstation='', domain='', signingRequired=False, use_ntlmv2=USE_NTLMv2, version=None):
609     auth = NTLMAuthNegotiate()
610     auth['flags']=0
611     if signingRequired:
612        auth['flags'] = NTLMSSP_NEGOTIATE_KEY_EXCH | NTLMSSP_NEGOTIATE_SIGN | NTLMSSP_NEGOTIATE_ALWAYS_SIGN | \
613                        NTLMSSP_NEGOTIATE_SEAL
614     if use_ntlmv2:
615        auth['flags'] |= NTLMSSP_NEGOTIATE_TARGET_INFO
616     auth['flags'] |= NTLMSSP_NEGOTIATE_NTLM | NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY | NTLMSSP_NEGOTIATE_UNICODE | \
617                      NTLMSSP_REQUEST_TARGET |  NTLMSSP_NEGOTIATE_128 | NTLMSSP_NEGOTIATE_56
619     if version is not None:
620         auth['flags'] |= NTLMSSP_NEGOTIATE_VERSION
621         auth['os_version'] = version
625     auth.setWorkstation(workstation)
```

（原文见 [ntlm.py:597–627](../上游原文/impacket/impacket/ntlm.py#L597-L627)；本地副本的注释强调不把 workstation/domain 写进 Type1 字段，只保存名称供 Type3 使用。）

- L611–L613：只有调用方传 `signingRequired=True` 才请求 `KEY_EXCH|SIGN|ALWAYS_SIGN|SEAL`。Impacket 的 LDAP SASL 路径把 `self.__signing` 传进来（见 [ldap.py:600](../上游原文/impacket/impacket/ldap/ldap.py#L600)），而 Sicily 路径调用 `getNTLMSSPType1('', domain)` 不请求签名（[ldap.py:564](../上游原文/impacket/impacket/ldap/ldap.py#L564)）。
- L614–L615：`use_ntlmv2` 只会打开 `TARGET_INFO`，不改变响应算法本身；若服务端不回 `TargetInfo`，Type3 中就没有 AV_PAIR 可复制，通道绑定/目标名也无处安放。
- L616–L617：ESS/UNICODE/128/56 等是硬编码基线；这解释了 Impacket 生成的 Type1 在默认情况下已经带了 ESS，而分析者应区分“客户端请求 ESS”和“服务端在 Type2 接受 ESS”。
- L619–L621：`version` 非空时置 `VERSION` 并在 Type1 写 OS 版本；在 LDAP SASL 路径中版本为 Windows 10 19041，Sicily 路径没有设置，因而 Type3 的 MIC/Version 布局也不同。

## 3. Type3：响应标志的回填、客户端挑战与密钥交换（L629–L738）

```python
629 def getNTLMSSPType3(type1, type2, user, password, domain, lmhash = '', nthash = '', use_ntlmv2 = USE_NTLMv2,
630                     channel_binding_value = b'', service='cifs', version=None, include_mic=False):
648     ntlmChallenge = NTLMAuthChallenge(type2)
651     responseFlags = type1['flags']
655     ntlmChallengeResponse = NTLMAuthChallengeResponse(user, password, ntlmChallenge['challenge'])
657     clientChallenge = b("".join([random.choice(string.digits+string.ascii_letters) for _ in range(8)]))
659     serverName = ntlmChallenge['TargetInfoFields']
661     ntResponse, lmResponse, sessionBaseKey = computeResponse(ntlmChallenge['flags'], ntlmChallenge['challenge'],
662                                                              clientChallenge, serverName, domain, user, password,
663                                                              lmhash, nthash, use_ntlmv2,
664                                                              channel_binding_value=channel_binding_value, service=service,
665                                                              include_mic=include_mic)
668     if (ntlmChallenge['flags'] & NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY) == 0:
670         responseFlags &= 0xffffffff ^ NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY
...
680     if (ntlmChallenge['flags'] & NTLMSSP_NEGOTIATE_SIGN) == 0:
682         responseFlags &= 0xffffffff ^ NTLMSSP_NEGOTIATE_SIGN
687     keyExchangeKey = KXKEY(ntlmChallenge['flags'], sessionBaseKey, lmResponse, ntlmChallenge['challenge'], password,
688                            lmhash, nthash, use_ntlmv2)
691     if user == '' and password == '' and lmhash == '' and nthash == '':
692       keyExchangeKey = b'\x00'*16
695     if ntlmChallenge['flags'] & NTLMSSP_NEGOTIATE_KEY_EXCH:
697        exportedSessionKey = b("".join([random.choice(string.digits+string.ascii_letters) for _ in range(16)]))
718        encryptedRandomSessionKey = generateEncryptedSessionKey(keyExchangeKey, exportedSessionKey)
722        exportedSessionKey        = keyExchangeKey
724     ntlmChallengeResponse['flags'] = responseFlags
734     ntlmChallengeResponse['ntlm'] = ntResponse
736         ntlmChallengeResponse['session_key'] = encryptedRandomSessionKey
```

（节选，完整见 [ntlm.py:629–738](../上游原文/impacket/impacket/ntlm.py#L629-L738)。）

- L648–L659：服务端挑战、`TargetInfoFields` 从 Type2 原样进入计算；`clientChallenge` 是 8 位字母数字，使用 `random.choice`。注释要点：这不是安全随机数，仅说明上游实现；不应把它当成 Windows 客户端的性质。
- L661–L665：`channel_binding_value` 作为参数进入 `computeResponseNTLMv2`，后者才放入 `AV_CHANNEL_BINDINGS`；`include_mic=True` 仅在 `AV_FLAGS` 置位，实际 Type3 的 `MIC` 字段由更高层（如 LDAP SASL 的 L631–L632）写入。
- L668–L685：`responseFlags` 从 Type1 出发，逐个与 Type2 的协商结果相与再清位。服务端不支持 ESS/KEY_EXCH/SIGN 等时，Type3 相应标志会被移除；这与中继器在转发前自行翻转 Type1/Type3 标志（ldaprelayclient.py L113–L122、L172–L194）是两种不同层面的改写。前者是正常客户端遵从协商，后者是攻击工具为穿过目标策略而篡改，并伴随破坏签名的风险。
- L687–L692：`KXKEY` 在 NTLMv2 下等于 `sessionBaseKey`；匿名（空用户、空口令、空哈希）被特殊处理成 16 字节全零密钥。读协议实现时须单独看匿名分支，否则会以为任意会话密钥都来自响应。
- L695–L722：`KEY_EXCH` 分支生成 16 字节导出会话密钥并用 RC4 加密（`generateEncryptedSessionKey` 见 L893–L898）；非 `KEY_EXCH` 分支直接把 `keyExchangeKey` 当导出密钥。中继器看到的只是 Type3 中的加密会话密钥或两者派生值，没有 `ResponseKeyNT` 就不能重建 `exportedSessionKey`，这构成后续签名/封装的屏障。

## 4. NTLMv2 响应与 TargetInfo（L928–L991）

```python
928 def NTOWFv2( user, password, domain, hash = ''):
929     if hash != '':
930        theHash = hash
932     else:
932        theHash = compute_nthash(password)
933     return hmac_md5(theHash, user.upper().encode('utf-16le') + domain.encode('utf-16le'))
939 def computeResponseNTLMv2(flags, serverChallenge, clientChallenge, serverName, domain, user, password, lmhash='',
940                           nthash='', use_ntlmv2=USE_NTLMv2, channel_binding_value=b'', service='cifs',
941                           include_mic=False):
944     responseKeyNT = NTOWFv2(user, password, domain, nthash)
945     av_pairs = AV_PAIRS(serverName)
951         av_pairs[NTLMSSP_AV_TARGET_NAME] = f"{service}/".encode('utf-16le') + av_pairs[NTLMSSP_AV_DNS_HOSTNAME][1]
952         if av_pairs[NTLMSSP_AV_TIME] is not None:
953            aTime = av_pairs[NTLMSSP_AV_TIME][1]
954         else:
955            aTime = struct.pack('<q', (116444736000000000 + calendar.timegm(time.gmtime()) * 10000000) )
956            av_pairs[NTLMSSP_AV_TIME] = aTime
961     if len(channel_binding_value) > 0:
962         av_pairs[NTLMSSP_AV_CHANNEL_BINDINGS] = channel_binding_value
964     if include_mic:
967         av_pairs[NTLMSSP_AV_FLAGS] = struct.pack('<L', av_flags_value | MSV_AV_FLAGS_MIC_PRESENT)
971     temp = responseServerVersion # RespType 1 byte
972     temp += hiResponseServerVersion # HiRespType 1 byte
973     temp += b'\x00' * 2 # Reserved1 2 bytes
974     temp += b'\x00' * 4 # Reserved2 4 bytes
975     temp += aTime # TimeStamp 8 bytes
976     temp += clientChallenge # ChallengeFromClient 8 bytes
977     temp += b'\x00' * 4 # Reserved 4 bytes
978     temp += av_pairs.getData() # AvPairs variable
980     ntProofStr = hmac_md5(responseKeyNT, serverChallenge + temp)
982     ntChallengeResponse = ntProofStr + temp
983     lmChallengeResponse = hmac_md5(responseKeyNT, serverChallenge + clientChallenge) + clientChallenge
984     sessionBaseKey = hmac_md5(responseKeyNT, ntProofStr)
986     if user == '' and password == '':
988         ntChallengeResponse = ''
989         lmChallengeResponse = ''
991     return ntChallengeResponse, lmChallengeResponse, sessionBaseKey
```

（节选，见 [ntlm.py:928–991](../上游原文/impacket/impacket/ntlm.py#L928-L991)。）

- L928–L933：`NTOWFv2` 用 NT 哈希作为 HMAC 密钥，消息为“大写用户名 UTF-16LE + 域 UTF-16LE”，这正是 NTLMv2 离线猜解能够照口令验证的根源：知道候选口令即可重算 `ResponseKeyNT`，再检查 `NTProofStr`。
- L945–L956：AV_PAIR 先复制服务端 TargetInfo，再附加 `service/主机名` 的目标名（SPN target name validation，注释警告缺失会 access denied）以及时间戳。时间戳缺失时会用本机时钟写 FILETIME；伪造时间字段可能在服务端验证中产生差异，但本文未做实验。
- L961–L962：`channel_binding_value` 非空才写入 AV_CHANNEL_BINDINGS；空时不覆盖服务端原值（若服务端 TargetInfo 已带该字段，则保留原样）。这一细节对理解 LDAP 中继中“原样转发 Type3”是否携带空/旧 CBT 很重要。
- L964–L967：`include_mic` 只设置 `AV_FLAGS` 的 MIC_PRESENT 位，不生成 MIC 字节。若直接把这里的结果拿去做协议认证而没有在 Type3 中真正填 MIC，服务端按标志位会期望 MIC 存在而校验失败；LDAP SASL 路径在更高层补上 MIC。
- L971–L984：`temp` 的固定布局和三条 HMAC 公式一一对应：NT 响应 = proof + blob；LM 响应在 NTLMv2 下不是 LM 哈希的 DES，而是 HMAC(key, challenge||clientChallenge)||clientChallenge；`sessionBaseKey` 只依赖 proof。理解这一点可以避免把 Responder 输出的 NTLMv2 字段误认成可直接当会话密钥的哈希。

## 5. 会话密钥、MAC 与目标名相关的实现边界（L817–L920）

```python
817 def MAC(flags, handle, signingKey, seqNum, message):
821     if flags & NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY:
822         if flags & NTLMSSP_NEGOTIATE_KEY_EXCH:
823             messageSignature['Version'] = 1
825             struct.unpack('<q', handle(hmac_md5(signingKey, struct.pack('<i', seqNum) + message)[:8]))[0]
826             messageSignature['SeqNum'] = seqNum
827             seqNum += 1
829         else:
830             messageSignature['Checksum'] = struct.unpack('<q',hmac_md5(signingKey, struct.pack('<i',seqNum)+message)[:8])[0]
833     else:
835         messageSignature['Checksum'] = struct.pack('<I',binascii.crc32(message) & 0xFFFFFFFF)
853 def SIGNKEY(flags, randomSessionKey, mode = 'Client'):
854     if flags & NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY:
856             md5.update(randomSessionKey + b"session key to client-to-server signing key magic constant\x00")
867 def SEALKEY(flags, randomSessionKey, mode = 'Client'):
868     if flags & NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY:
869         if flags & NTLMSSP_NEGOTIATE_128:
870             sealKey = randomSessionKey
871         elif flags & NTLMSSP_NEGOTIATE_56:
872             sealKey = randomSessionKey[:7]
873         else:
874             sealKey = randomSessionKey[:5]
878         md5.update(sealKey + b'session key to client-to-server sealing key magic constant\x00')
900 def KXKEY(flags, sessionBaseKey, lmChallengeResponse, serverChallenge, password, lmhash, nthash, use_ntlmv2 = USE_NTLMv2):
901     if use_ntlmv2:
902         return sessionBaseKey
904     if flags & NTLMSSP_NEGOTIATE_EXTENDED_SESSIONSECURITY:
905         if flags & NTLMSSP_NEGOTIATE_NTLM:
906            keyExchangeKey = hmac_md5(sessionBaseKey, serverChallenge + lmChallengeResponse[:8])
909     elif flags & NTLMSSP_NEGOTIATE_NTLM:
916           keyExchangeKey = sessionBaseKey
920     return keyExchangeKey
```

（节选，见 [ntlm.py:817–920](../上游原文/impacket/impacket/ntlm.py#L817-L920)。）

- L817–L843：ESS 下 MAC 是带序列号的 HMAC-MD5 前 8 字节；L822–L832 两种分支都带 `seqNum`，只是句柄/加密包装不同。非 ESS 路径（L833–L841）退回 CRC32 与旧式密钥，说明关闭 ESS 后不仅握手弱，消息完整性也不是现代 HMAC。
- L853–L890：签名/封装密钥都从 `randomSessionKey` 及方向魔法常量派生，且封装密钥按 128/56/40 位截断后再 MD5。没有导出会话密钥就不能伪造后续 MAC，这是“签名的协议不能靠单纯搬运 Type3 继续操作”的代码依据。
- L900–L920：`KXKEY` 仅在 NTLMv2 直接返回 `sessionBaseKey`；NTLMv1+ESS 是 `HMAC(sessionBaseKey, serverChallenge||lmChallengeResponse[:8])`；旧分支还包括 LM_KEY 与 non-NT session key 分支。读中继日志时要先确定 NTLM 版本与标志，不能把不同版本的 `keyExchangeKey` 混用。
- 未覆盖/需慎读之处：文件里还有 NTLMv1 的 DES 细节（L743–811）与匿名分支 L986–L989；本注释未重写全部函数，阅读时以原文为准。以上分析不声称已在 Windows 上验证随机源、时间戳或 SPN 校验行为。
