# 拆解注释：Responder 的 NTLM 捕获、挑战下发与降级分支

对应原文：[上游原文/responder](../上游原文/responder) 下的 `servers/SMB.py`、`servers/HTTP.py`、`servers/LDAP.py`、`settings.py`。上游 lgandx/Responder 固定提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`，GPL-3.0，见 [LICENSE](../上游原文/responder/LICENSE)。本文件只摘录和解释代码，不分发整份上游文件，未运行 Responder，也未用它捕获任何凭据；如转载/再分发该工具代码须遵守 GPL-3.0。

## 1. `servers/SMB.py`：按 NTLM 响应长度区分 v1/v2（L89–L137）

```python
89  def ParseSMBHash(data,client, Challenge):  #Parse SMB NTLMSSP v1/v2
90      SSPIStart  = data.find(b'NTLMSSP')
91      SSPIString = data[SSPIStart:]
92      LMhashLen    = struct.unpack('<H',data[SSPIStart+14:SSPIStart+16])[0]
93      LMhashOffset = struct.unpack('<H',data[SSPIStart+16:SSPIStart+18])[0]
94      LMHash       = SSPIString[LMhashOffset:LMhashOffset+LMhashLen]
96      NthashLen    = struct.unpack('<H',data[SSPIStart+20:SSPIStart+22])[0]
97      NthashOffset = struct.unpack('<H',data[SSPIStart+24:SSPIStart+26])[0]
99      if NthashLen == 24:
100         SMBHash = SSPIString[NthashOffset:NthashOffset+NthashLen]
102         DomainLen    = struct.unpack('<H',SSPIString[30:32])[0]
103         DomainOffset = struct.unpack('<H',SSPIString[32:34])[0]
108         WriteHash = '%s::%s:%s:%s:%s' % (Username, Domain, LMHash, SMBHash, codecs.encode(Challenge,'hex').decode('latin-1'))
110         SaveToDb({'module': 'SMB', 'type': 'NTLMv1-SSP', ...})
119  if NthashLen > 60:
120      SMBHash = SSPIString[NthashOffset:NthashOffset+NthashLen]
128      WriteHash = '%s::%s:%s:%s:%s' % (Username, Domain, ... SMBHash[:32], SMBHash[32:])
130      SaveToDb({'module': 'SMB', 'type': 'NTLMv2-SSP', ...})
```

（节选，见 [servers/SMB.py:89–137](../上游原文/responder/servers/SMB.py#L89-L137)；`SaveToDb` 的完整字典包含 user/hash/fullhash 等字段。）

- L90–L97 从数据包内 `NTLMSSP` 位置定位 Type3，再按 Type3 固定头字段读取长度/偏移：LM 响应长度取 `SSPIStart+14`（最大长度字段）、偏移取 `+16`；NTLM 响应长度取 `+20`（实际长度）、偏移取 `+24`。这些偏移是实现了 [MS-NLMP] Type3 固定头后的实际取值，偏移字段是 4 字节而代码只解前 2 字节；在常见小包内偏移小于 64 KiB 才能工作，超大/畸形包会截断或解析错误。
- L99–L117：`NthashLen == 24` 被归类 `NTLMv1-SSP`；此时 NTLM 响应是 24 字节的 DES 结果，LM 响应可能同时保存。写入 John 格式 `user::domain:LM:NTLM:challenge`，challenge 来自服务端下发的 8 字节。**24 字节长度本身不等于弱 NTLMv1**：在 NTLMv2 路径下如果 `NthashLen` 恰为 24（例如部分畸形/匿名/错误包）就不会进入 `>60` 分支；判断算法要看协商版本和响应结构，而不能只沿用这里的长度分桶。
- L119–L137：`NthashLen > 60` 归为 NTLMv2，John 格式分两段为 `NTLM[:32]`（NTProofStr）与余下 blob；源码没有解析 blob 内 AV_PAIR 来验证时间戳/目标名。保存的 `fullhash` 是离线猜解用的 challenge-response 材料，不是可重放的会话 token，也不是 Windows 导出的 LM/NT 哈希。
- L110/L130 的 `SaveToDb` 是 Responder 本地记录逻辑；本文档未复制数据库、日志或任何实测捕获；注释不包含具体用户名/口令。

## 2. `servers/SMB.py`：挑战下发与 SMB1/SMB2 应答（L230–L251、L265–L304）

```python
230  ## Session Setup 2 answer SMBv2.
231  if data[16:18] == b"\x01\x00" and data[4:5] == b"\xfe":
233      t = SMB2Session1Data(NTLMSSPNtServerChallenge=NetworkRecvBufferPython2or3(Challenge))
240  if data[16:18] == b'\x01\x00' and ...:
241      ParseSMBHash(data, self.client_address[0], Challenge)
242      if settings.Config.ErrorCode:
243          ntstatus="\x6d\x00\x00\xc0"
245          ntstatus="\x22\x00\x00\xc0"
246      head = SMB2Header(..., NTStatus=ntstatus, ...)
265  if data[8:10] == b"\x73\x00" and data[4:5] == b"\xff":  # Session Setup AndX Request smbv1
269      Header = SMBHeader(cmd="\x73", ..., errorcode="\x16\x00\x00\xc0", ...)
271          Body = SMBSession1Data(NTLMSSPNtServerChallenge=NetworkRecvBufferPython2or3(Challenge))
295      ParseSMBHash(data,self.client_address[0], Challenge)
297      if settings.Config.CaptureMultipleCredentials and self.ntry == 0:
299          ... errorcode="\x72\x00\x00\xc0" ...
```

（节选，见 [servers/SMB.py:230–L251](../上游原文/responder/servers/SMB.py#L230-L251)、[L265–L304](../上游原文/responder/servers/SMB.py#L265-L304)。）

- L231–L238：SMB2 `Session Setup` 第一轮，Responder 回 `STATUS_MORE_PROCESSING_REQUIRED`（`0x000000c0` 的字节形式 `\x16\x00\x00\xc0`）并带 8 字节 challenge，等待客户端发 Type3。L233 的 `SMB2Session1Data` 把 challenge 塞进 NTLM Type2 响应；这是“假冒服务端挑战”的由来——攻击者选择 challenge，不必转发到真实目标。
- L240–L251：SMB2 收到后续认证消息时先 `ParseSMBHash` 保存材料，再按 `settings.Config.ErrorCode` 选 `STATUS_LOGON_FAILURE`（0xc000006d）或 `STATUS_ACCESS_DENIED`（0xc0000022）作为应答状态。状态码由 Responder 配置决定，故意不授予真实会话，使捕获流程结束且不产生可用的认证上下文；这也解释了受害者端看到的失败症状（凭据错误/访问拒绝）。
- L265–L304：SMB1 Session Setup 同样先回 challenge（`STATUS_MORE_PROCESSING_REQUIRED`），再解析 Type3。`Is_Anonymous` 为真时直接返回拒绝；`CaptureMultipleCredentials` 且为首个尝试时，返回 `STATUS_ACCOUNT_DISABLED`（0xc0000072，头注释说用于强制再次尝试以获得多个响应）；是否成功走后续分支本文未抄录。
- L233/271 的 `Challenge` 在调用前由 [servers/SMB.py:198](../上游原文/responder/servers/SMB.py#L198) 之类代码 `RandomChallenge()` 得到；具体随机源和长度不在本注释范围。中继/捕获场景里 challenge 是攻击端可控的，这一事实与 NTLMv1 的 DES 响应可离线穷举直接相关。

## 3. `servers/HTTP.py`：从 Authorization 头提取 NTLM/Negotiate 与 Basic（L151–L269）

```python
151  def PacketSequence(data, client, Challenge):
152      NTLM_Auth = re.findall(r'(?<=Authorization: NTLM )[^\r]*', data)
153      NTLM_Auth2 = re.findall(r'(?<=Authorization: Negotiate )[^\r]*', data)
154      Basic_Auth = re.findall(r'(?<=Authorization: Basic )[^\r]*', data)
169      if NTLM_Auth:
170          Packet_NTLM = b64decode(''.join(NTLM_Auth))[8:9]
171          if Packet_NTLM == b'\x01':
176              Buffer = NTLM_Challenge(ServerChallenge=NetworkRecvBufferPython2or3(Challenge))
179              Buffer_Ans = IIS_NTLM_Challenge_Ans(Payload = b64encode(...))
181              return Buffer_Ans
183          if Packet_NTLM == b'\x03':
184              NTLM_Auth = b64decode(''.join(NTLM_Auth))
189              ParseHTTPHash(NTLM_Auth, Challenge, client, module)
196              Buffer = IIS_Auth_Granted(Payload=settings.Config.HtmlToInject)
198              return Buffer
200  elif NTLM_Auth2:
201      Packet_NTLM = b64decode(''.join(NTLM_Auth2))[8:9]
209      Buffer_Ans = IIS_NTLM_Challenge_Ans(WWWAuth = "WWW-Authenticate: Negotiate ", ...)
230  elif Basic_Auth:
231      ClearText_Auth = b64decode(''.join(Basic_Auth))
237      SaveToDb({'module': 'HTTP', 'type': 'Basic', 'client': client, 'user': ..., 'cleartext': ...})
251      Buffer = IIS_Auth_Granted(Payload=settings.Config.HtmlToInject)
```

（节选，见 [servers/HTTP.py:151–L269](../上游原文/responder/servers/HTTP.py#L151-L269)。）

- L152–L154：用正则原样匹配 `Authorization: NTLM `、`Authorization: Negotiate `、`Authorization: Basic `，没有做 header 名大小写归一化/多行折叠解析；客户端用 `authorization:` 小写、多个空格或非标准换行就会漏检。这是实现层盲区，不是协议要求。
- L170、L201：NTLM/Negotiate 的 base64 载荷直接解出，并用第 8 个字节判断消息类型（Type1=1、Type3=3），与 NTLMSSP 签名 8 字节后的 `MessageType` 字段一致。只看到 Type1 时 Responder 发 401 + 自己生成的 challenge；收到 Type3 就解析响应，不验证它。L200–L228 的 Negotiate 分支把 `WWW-Authenticate` 头换成 `Negotiate`，其余流程与 NTLM 基本对称。
- L184–L189 的 `ParseHTTPHash`（L31–L77）把 Type3 视为从字节 0 开始的 NTLMSSP（HTTP 的 base64 token 本身不含 SASL/GSS 包装），按 LM/NTLM 长度分桶：`NthashLen == 24` 报 NTLMv1，`NthashLen > 24` 报 NTLMv2 并把前 32 hex 当 proof；**它不复用 SMB 的 `>60` 阈值**，说明同一 Responder 不同模块的判定并不统一。`ParseHTTPHash` 对 NTLMv2 读用户名/域/主机名，John 格式为 `user::domain:challenge:proof:blob`（L68）。
- L191–L198：若未启用 WPAD 自定义文件，Responder 对 Type3 回应 `IIS_Auth_Granted`，使浏览器认为认证成功并可能进入后续流程；L230–L243 对 Basic 直接解码 `user:pass` 并存入 `cleartext` 字段。这里“成功”是攻击端伪造的 HTTP 响应，不代表 Windows/目标服务器验证通过。
- `module` 在 WebDAV 请求时被标成 `WebDAV`（L185–L188、L215–L218）；对 HTTP 捕获材料而言，这只是请求路径/头的归类，不改变 NTLM 解析算法。

## 4. `servers/LDAP.py`：检测 SASL 机制并强制回退 NTLM（L550–L569、L571–L612、L736–L773）

```python
550  def DetectSASLMechanism(data):
553      if b'NTLMSSP' in data:
554          return 'NTLM'
555      elif b'DIGEST-MD5' in data or b'digest-uri=' in data:
557      elif b'PLAIN' in data:
559      elif b'GSSAPI' in data or b'GSS-SPNEGO' in data:
561          if b'NTLMSSP' in data:
562              return 'GSSAPI-NTLM'
564          if b'KRB5' in data or b'\x6e\x82' in data:  # Kerberos AP-REQ
565              return 'GSSAPI-KERBEROS'
571  def BuildAuthMethodNotSupportedResponse(MessageID):
572      """Build LDAP BindResponse with authMethodNotSupported (7) result code"""
573      # This forces the client to fall back to NTLM instead of Kerberos
585      result_code = b'\x0a\x01\x07'  # ENUMERATED, length 1, value 7
591      diag_msg = b'Authentication method not supported. Please use NTLM.'
614  def ParseNTLM(data, client, Challenge):
636      if re.search(b'(NTLMSSP\x00\x01\x00\x00\x00)', data):
640          NTLMChall = LDAPNTLMChallenge(..., NTLMSSPNtServerChallenge=NetworkRecvBufferPython2or3(Challenge))
642          return NTLMChall
644      elif re.search(b'(NTLMSSP\x00\x03\x00\x00\x00)', data):
648          ParseLDAPHash(data, client, Challenge)
650          return 'CLOSE_CONNECTION'
736  # SASL bind (0xA3)
737  if AuthHeaderType == b'\xA3':
739      mechanism = DetectSASLMechanism(data)
740      if mechanism == 'NTLM' or mechanism == 'GSSAPI-NTLM':
741          Buffer = ParseNTLM(data, client, Challenge)
742          return Buffer
743      elif mechanism == 'GSSAPI-KERBEROS' or mechanism == 'GSSAPI':
744          # Client is trying Kerberos - reject it to force NTLM fallback
765          Buffer = BuildAuthMethodNotSupportedResponse(MessageIDBytes)
766          return Buffer
767      elif mechanism == 'DIGEST-MD5':
768          ParseDIGESTMD5(data, client, Challenge)
769      elif mechanism == 'PLAIN':
770          ParsePLAINSASL(data, client)
```

（节选，见 [servers/LDAP.py:550–L650](../上游原文/responder/servers/LDAP.py#L550-L650)、[L736–L773](../上游原文/responder/servers/LDAP.py#L736-L773)；`ParseNTLM` 的 `data` 参数前部还包含 LDAP 包装层。）

- L550–L569：机制识别是对原始字节做子串搜索，`GSS-SPNEGO` 里含 `NTLMSSP` 时会被标为 `GSSAPI-NTLM`，含 `KRB5` 或 Kerberos AP-REQ 标签 `0x6e 0x82` 的被标为 `GSSAPI-KERBEROS`；识别失败返回 `None`。它不解析 ASN.1 的机制 OID，误报/漏报来自任意字段中出现的字节串，代码在 L567 还用裸 `except` 吞异常。
- L571–L612：`BuildAuthMethodNotSupportedResponse` 构造 `BindResponse`，`resultCode=7`（authMethodNotSupported），诊断文本 `Authentication method not supported. Please use NTLM.`。L573 注释直接写明目的：**强制客户端从 Kerberos 回退到 NTLM**。这是 Responder 自造的降级响应，不是 Active Directory 的默认行为，也不代表真实服务器拒绝 Kerberos 的策略。
- L739–L770：SASL Bind 中若机制含 NTLM 就进入 `ParseNTLM`；若为 `GSSAPI-KERBEROS` 或未细分的 `GSSAPI`，走上面的 resultCode 7 回退；DIGEST-MD5/PLAIN 分别交给对应解析器。L644–L650：识别到 NTLM Type3 就 `ParseLDAPHash` 保存并返回 `CLOSE_CONNECTION`，不继续建立会话。
- `ParseNTLM` L636/L644 用正则找 NTLMSSP Type1/Type3；`ParseLDAPHash` L372–L454 与 SMB 类似，用 NTLM 响应长度 `==24` 判 NTLMv1、`>60` 判 NTLMv2，但 LDAP 版本从 `SSPIStart+...` 定位，支持 UTF-16LE 域/用户名，并多了 Hostname 字段；模块/类型分别记为 `LDAP` 与 `NTLMv1-SSP`/`NTLMv2-SSP`。
- 防御含义：如果客户端已经强制“SASL 仅 Kerberos / 禁止 NTLM”，Responder 这种 resultCode 7 并不会使真实 AD 改判；但在客户端允许协商降级时，收到伪造的机制不支持应答就可能尝试 NTLM。这一点与 Microsoft 文档“禁用 NTLM、首选 Kerberos”的防御方向一致，应在策略层落实而不是依赖客户端提示。

## 5. `settings.py`：挑战配置与安全含义（L343–L360）

```python
343  # Set up Challenge
344  self.NumChal = config.get('Responder Core', 'Challenge')
345  if self.NumChal.lower() == 'random':
348  if len(self.NumChal) != 16 and self.NumChal != "random":
349      print(utils.color("[!] The challenge must be exactly 16 chars long. ...", 1))
352  self.Challenge = b''
353  if self.NumChal.lower() == 'random':
354      pass
355  else:
360      self.Challenge = bytes.fromhex(self.NumChal)
```

（节选，见 [settings.py:343–L360](../上游原文/responder/settings.py#L343-L360)。）

- 配置若为 `random`，此处留空，随后服务器处理流程用 `RandomChallenge()` 生成每次挑战；若为固定 16 个十六进制字符，则解析成 8 字节 `self.Challenge` 并在整个运行期复用。README 里的默认值可能不同，但以本固定提交的代码路径为准：`random` 不在初始化时预生成 challenge。
- 固定 challenge 的意义：对 NTLMv1，DES 响应可用 challenge 作为输入做离线预计算/彩虹表；如果攻击者每次都换随机 challenge，预计算就要按 challenge 重做。对 NTLMv2，响应由 HMAC 以 `ResponseKeyNT` 为密钥计算，并包含客户端 challenge 与时间戳 blob，固定 challenge 本身不会使 NTLMv2 退化为可直接重放。不能把“抓到 NTLMv2 响应”说成“等同于拿到 NT 哈希”。
- 本固定提交的 Responder README/配置未必和主干稳定版一样；本文只对上述行号负责，未把 README 的功能宣传当作实测行为。

## 6. 静态读法的边界

- Responder 的每个服务都是**冒充服务端**主动要 challenge、解析 Type3 后拒绝或伪造成功响应；Impacket `ntlmrelayx` 则把 Type1/Type3 转发给真实目标。前者得到离线响应材料，后者争取真实会话，不能混为一谈。
- 代码里没有任何操作系统签名/EPA 校验逻辑；它就 NTLM 本身协商结果做解析。因此检测 Responder 捕获需要看网络侧的“非常规服务端 challenge”、认证失败分布与凭据材料性质，而不能期待它像 DC 一样执行 LDAP signing/CBT。