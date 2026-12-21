# 拆解注释 03：Linux keyring 与 encrypted 键类型

注释对象：`上游原文/linux-keys/`（Linux 内核文档与 `security/keys` 子系统源码），固定提交 `1e61db4fe7c354e8414e0ea90424301678ab0d41`，许可 GPL-2.0 WITH Linux-syscall-note。上游路径对应见 [上游原文/README.md](../上游原文/README.md) 第 2 节。

选这三处的原因：`core.rst` 定义语义，`keyctl.c` 定义入口，`encrypted-keys/encrypted.c` 定义「密钥的密钥」从哪来——正是与 Windows DPAPI 保护链可以直接对照的三层。

---

## 1. 权限掩码：四组主体 × 六位权限

定位：[linux-keys/Documentation/security/keys/core.rst:204-206](../上游原文/linux-keys/Documentation/security/keys/core.rst#L204-L206)。

```text
Keys have an owner user ID, a group access ID, and a permissions mask. The mask
has up to eight bits each for possessor, user, group and other access. Only
six of each set of eight bits are defined. These permissions granted are:
```

- 主体有四类：**possessor**（持有该 key 的进程）、**user**（owner UID）、**group**、**other**。这和文件权限的 user/group/other 三元组不同，多出一个 possessor——因为 key 的核心概念是「进程有没有拿到这个 key」，而不是「这个 key 属于谁」。
- 每组 8 位里只有 6 位有定义（view / read / write / search / link / setattr），剩下 2 位保留。读内核结构体时会看到 `KEY_POS_*`、`KEY_USR_*`、`KEY_GRP_*`、`KEY_OTH_*` 四套宏，就是这四组。
- 对分析的意义：**「这个进程能不能读这个 key」由持有关系决定，不只是 UID**。同一用户的不同进程，若未继承同一个 keyring，看到的是不同的 key 集合。

## 2. 三类对象：keyring 无载荷，user 可读写，logon 只给内核看

定位：[core.rst:118-138](../上游原文/linux-keys/Documentation/security/keys/core.rst#L118-L138)。

```text
Keyrings are special keys that contain a list of other keys. Keyring
lists can be modified using various system calls. Keyrings should not
be given a payload when created.

(+) "user"

A key of this type has a description and a payload that are arbitrary
blobs of data. These can be created, updated and read by userspace,
and aren't intended for use by kernel services.

(+) "logon"

Like a "user" key, a "logon" key has a payload that is an arbitrary
blob of data. It is intended as a place to store secrets which are
accessible to the kernel but not to userspace programs.

The description can be arbitrary, but must be prefixed with a non-zero
length string that describes the key "subclass". The subclass is
separated from the rest of the description by a ':'. "logon" keys can
be created and updated from userspace, but the payload is only
readable from kernel space.
```

- 这段是整份文档里最该记住的一段：**`logon` 类型的 payload「只能从内核空间读」**。用户态调用 `KEYCTL_READ` 会被拒（返回 `EACCES`），但 `KEYCTL_UPDATE` 可以写。
- 直接后果：像 Kerberos ticket 缓存这类内容可以放在 `logon` 键里，用户态程序无法直接 dump；要拿到内容只能走内核接口或读内核内存。这条设计边界，是「Linux 端凭据读取」与「Windows 端读 LSASS」在方法上的分水岭。
- `logon` 的 description 必须以 `subclass:` 形式开头（如 `krb5_ccache:...`），这是命名约定，也是枚举时区分用途的第一层线索。
- `user` 类型相反：用户态可读。因此把秘密放进 `user` 键等于没有额外保护——只有 keyring 的访问控制，没有内容保护。

## 3. 每个进程订阅三层 keyring

定位：[core.rst:140-172](../上游原文/linux-keys/Documentation/security/keys/core.rst#L140-L172)。

要点（原文分节描述，此处按语义归纳，行号区间如上）：

- **thread keyring**：线程私有，需要显式请求（`KEYCTL_GET_KEYRING_ID` 带 create 标志）才存在；
- **process keyring**：与进程的 `struct cred` 绑定，`fork` 后子进程继承同一份 cred，因此共享；
- **session keyring**：最外层，登录会话一级，典型的「同一登录会话内所有进程共享」；没有显式设置时由内核提供一个匿名的 session keyring。

此外还有一个 **user keyring**（按 UID 索引、跨会话共享），由 `KEYCTL_GET_KEYRING_ID` 的 `KEY_SPEC_USER_KEYRING` 取得。它不在这三层订阅链里，但同样参与搜索。

对分析的意义：**「凭据在哪个 keyring」决定了「谁能看见」**。session keyring 里的东西，同一会话的任何进程都能搜到；thread keyring 里的东西，换了线程就搜不到。做静态推断时必须先确定目标进程的 keyring 层级，而不是笼统说「Linux 内核里有凭据」。

## 4. 入口只有一个：`keyctl(2)`

定位：[linux-keys/security/keys/keyctl.c:1884-1895](../上游原文/linux-keys/security/keys/keyctl.c#L1884-L1895)。

```c
SYSCALL_DEFINE5(keyctl, int, option, unsigned long, arg2, unsigned long, arg3,
		unsigned long, arg4, unsigned long, arg5)
{
	switch (option) {
	case KEYCTL_GET_KEYRING_ID:
		return keyctl_get_keyring_ID((key_serial_t) arg2,
					     (int) arg3);

	case KEYCTL_JOIN_SESSION_KEYRING:
		return keyctl_join_session_keyring((const char __user *) arg2);

	case KEYCTL_UPDATE:
```

- 所有操作都走这一个 5 参数系统调用，`option` 是命令号，其余四个参数按命令各自解释（有的当指针、有的当整数）。这是 Linux 系统调用里典型的「多路复用」风格。
- 对观测的意义：**一个系统调用号、一个 `option` 字段，就能覆盖全部 key 操作**。auditd 只需一条针对 `keyctl` 的规则即可看到创建、更新、读取、join 等全部动作，而不必分别埋点——这是它在可观测性上比 Windows DPAPI（分散在 `CryptProtectData`/`CryptUnprotectData`/RPC/注册表）更干净的地方。
- `KEYCTL_JOIN_SESSION_KEYRING` 的 `arg2` 是**用户态指针**（`const char __user *`），直接传名字。名字相同即加入同一个 session keyring——这就是「同一会话共享」的实现方式，也是滥用面：知道名字就能 join。

## 5. join 的落点：换掉 cred 上的 session keyring

定位：[linux-keys/security/keys/process_keys.c:899](../上游原文/linux-keys/security/keys/process_keys.c#L899)（`join_session_keyring`）→ [:327](../上游原文/linux-keys/security/keys/process_keys.c#L327)（`install_session_keyring_to_cred`）。

调用链（静态阅读）：

1. `keyctl_join_session_keyring(name)` 按名字查已有 keyring，没有就新建（此时该 keyring 只有创建者持有）；
2. 拿到 keyring 后调用 `install_session_keyring_to_cred(new_session_keyring, cred)`，把 `cred->session_keyring` 换成新的，并把该 keyring 加入进程的持有集合；
3. 由于 `struct cred` 是「写时复制」的，这一步只影响当前进程（及其后 fork 的子进程），不影响兄弟进程。

- 关键点：**join 是「绑定」而不是「拷贝」**。join 之后，原 keyring 里的 key 不会搬过来；能搜到的是新 keyring 的订阅链。做「为什么另一个终端里看不到这个 key」的排查时，答案通常在这里。

## 6. 搜索：显式栈 + 深度上限

定位：[linux-keys/security/keys/keyring.c:675](../上游原文/linux-keys/security/keys/keyring.c#L675)、[:678-682](../上游原文/linux-keys/security/keys/keyring.c#L678-L682)。

```c
static bool search_nested_keyrings(struct key *keyring,
				   struct keyring_search_context *ctx)
{
	struct {
		struct key *keyring;
		int slot;
	} stack[KEYRING_SEARCH_MAX_DEPTH];
```

- 搜索用显式栈（`stack[KEYRING_SEARCH_MAX_DEPTH]`）而不是递归，避免深嵌套把内核栈打爆；深度上限同时起到「防环」作用——keyring 之间可以互相 link，形成环，栈深限制让搜索一定终止。
- 语义上，搜索是「在 keyring 的订阅树里找匹配 type + description 的 key」，命中后还要检查调用者对该 key 是否有 **search** 权限。因此「key 存在」与「能搜到」是两件事。
- 对分析的意义：枚举凭据不能只 `KEYCTL_READ` 一个已知 serial，必须先用 `KEYCTL_SEARCH`（或 `keyctl show` 这类走 `/proc/keys` 的路径）遍历订阅树。漏掉某层 keyring 就会漏掉整棵子树。

## 7. `keyring_read`：只给 serial，不给内容

定位：[linux-keys/security/keys/keyring.c:493](../上游原文/linux-keys/security/keys/keyring.c#L493)（`keyring_read`）。

- 对 keyring 执行 `KEYCTL_READ`，返回的是**成员 key 的 serial 数组**（`key_serial_t` 列表），不是任何 payload。要拿内容必须再对每个 serial 单独 `KEYCTL_READ`。
- 这就是为什么枚举是两步：先列 keyring 成员，再逐个读。第二步在 `logon` 类型上会失败（见第 2 节），于是「列得出来、读不出来」是常态。

## 8. encrypted 键：`trusted:` 与 `user:` 两条主密钥来源

定位：[linux-keys/security/keys/encrypted-keys/encrypted.c:392-404](../上游原文/linux-keys/security/keys/encrypted-keys/encrypted.c#L392-L404)。

```c
	if (strncmp(epayload->master_desc, KEY_TRUSTED_PREFIX,
		    KEY_TRUSTED_PREFIX_LEN) == 0) {
		...
		master_key = request_trusted_key(epayload->master_desc +
						 KEY_TRUSTED_PREFIX_LEN,
						 &master_keylen, &master_key);
```

（同函数内 `else if` 分支：`KEY_USER_PREFIX` → `request_user_key`。）

- `encrypted` 类型的 payload 是一个 datablob，形如 `encrypted <cipher> <keysize> <ivsize> <master-key-name>`；解析在 [:160-230](../上游原文/linux-keys/security/keys/encrypted-keys/encrypted.c#L160-L230)。
- `<master-key-name>` 的前缀决定主密钥从哪来：
  - `trusted:` → 由 TPM 保护的 `trusted` 键（`request_trusted_key`），主密钥**不落在普通内存/磁盘上**；
  - `user:` → 由用户态提供的 `user` 键（`request_user_key`，[:304](../上游原文/linux-keys/security/keys/encrypted-keys/encrypted.c#L304)），主密钥由调用者保管，强度等于调用者的实现。
- 数据加密算法在 [:41](../上游原文/linux-keys/security/keys/encrypted-keys/encrypted.c#L41) 注册为 `cbc(aes)`，即 AES-CBC + 随机 IV（IV 随 datablob 一起存）。
- 结构上这**正是 DPAPI 的同构物**：一个「主密钥」保护「数据密钥」，主密钥再交给一个更高层（TPM / 用户口令）保护。区别在信任根：DPAPI 的根是用户登录凭据派生的 prekey，`trusted:` 的根是 TPM 的 SRK。

## 9. 三种「密钥的密钥」对照

| 维度 | Windows DPAPI 用户主密钥 | Chromium `v10` | Linux `encrypted` + `trusted:` |
| --- | --- | --- | --- |
| 保护根 | 用户口令 → SHA1 → HMAC-SHA1(SID) → PBKDF2 → 解 RSA 私钥 | 主密钥解密后的 AES-256 密钥 | TPM SRK |
| 中间层 | RSA-2048（用户主密钥文件内的私钥） | 无 | 无 |
| 数据层 | 3DES / AES-256-CBC+HMAC | GCM（`v10`）/ GCM（`v20`，密钥由提权服务给） | AES-CBC |
| 绑定对象 | 用户 + 机器 | 文件（`Local State`）+ 用户 | 机器（TPM） |
| 跨用户可否解 | 否 | 否 | 取决于 key 的持有关系 |
| 用户态可否直接读密文内容 | 可以（拿到密文，但需主密钥） | 可以（拿到密文，但需主密钥） | 拿到密文即可，主密钥不出 TPM |

这张表想说的是：**「拿到密文」和「拿到明文」在所有平台上都是两件事**，差别只在最后一步的钥匙放在哪。

## 10. 静态阅读说明与未覆盖部分

- 以上全部基于固定提交的文档与源码文本，未编译内核、未加载任何模块、未在主机上执行 `keyctl`、`add_key`、`request_key` 或任何解密操作。
- 未覆盖：`big_key`、`asymmetric`、`trusted` 键自身的 TPM 交互细节（`trusted.c` 未归档），以及 `request_key` 的 upcall 机制（涉及 `/sbin/request-key`，属于用户态协作，本专题不展开）。
- `keyctl.c` 中其余命令分支（`KEYCTL_READ`、`KEYCTL_SEARCH`、`KEYCTL_LINK` 等）只按 `switch` 结构与文档语义描述，未逐条抄录行号，避免给出未经核对的定位。

