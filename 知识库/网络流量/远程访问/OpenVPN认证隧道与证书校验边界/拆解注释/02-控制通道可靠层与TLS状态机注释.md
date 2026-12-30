# OpenVPN 控制通道、可靠层与 TLS 状态机注释

本篇围绕 OpenVPN 标签 `v2.7.9` 固定提交中的控制通道操作码与首字节格式、tls-auth HMAC 交换、tls-crypt/tls-crypt-v2 包裹、控制包鉴别与轻量首包判定、cookie 时间片 HMAC 校验、入站包分流、会话匹配、可靠层常量与重放入队、数据通道包序号与重放窗口、TLS 协商状态枚举、三会话与两密钥状态、握手状态推进、密钥方法 2 写出与多会话认证推进、数据通道门控，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 OpenVPN、OpenSSL、mbedTLS 或任何依赖，未运行握手、抓包或状态机；全部机制判断未执行、未实测。行号均相对 `上游原文/openvpn-v2.7.9/`。本篇节选 22 处。

## 一、控制通道包格式与包级鉴别

### 1. 控制通道操作码、key id 与可靠缓冲常量

原文件 `src/openvpn/ssl_pkt.h` L38-71：
```c
#define P_KEY_ID_MASK  0x07
#define P_OPCODE_SHIFT 3

/* packet opcodes -- the V1 is intended to allow protocol changes in the future */
#define P_CONTROL_HARD_RESET_CLIENT_V1 1 /* initial key from client, forget previous state */
#define P_CONTROL_HARD_RESET_SERVER_V1 2 /* initial key from server, forget previous state */
#define P_CONTROL_SOFT_RESET_V1        3 /* new key, graceful transition from old to new key */
#define P_CONTROL_V1                   4 /* control channel packet (usually TLS ciphertext) */
#define P_ACK_V1                       5 /* acknowledgement for packets received */
#define P_DATA_V1                      6 /* data channel packet */
#define P_DATA_V2                      9 /* data channel packet with peer-id */

/* indicates key_method >= 2 */
#define P_CONTROL_HARD_RESET_CLIENT_V2 7 /* initial key from client, forget previous state */
#define P_CONTROL_HARD_RESET_SERVER_V2 8 /* initial key from server, forget previous state */

/* indicates key_method >= 2 and client-specific tls-crypt key */
#define P_CONTROL_HARD_RESET_CLIENT_V3 10 /* initial key from client, forget previous state */

/* Variant of P_CONTROL_V1 but with appended wrapped key
 * like P_CONTROL_HARD_RESET_CLIENT_V3 */
#define P_CONTROL_WKC_V1 11

/* define the range of legal opcodes
 * Since we do no longer support key-method 1 we consider
 * the v1 op codes invalid */
#define P_FIRST_OPCODE 3
#define P_LAST_OPCODE  11

/*
 * Define number of buffers for send and receive in the reliability layer.
 */
#define TLS_RELIABLE_N_SEND_BUFFERS 6 /* also window size for reliability layer */
#define TLS_RELIABLE_N_REC_BUFFERS  12
```

文件用 `P_KEY_ID_MASK`（0x07）与 `P_OPCODE_SHIFT`（3）规定首字节布局：高 5 位操作码、低 3 位 key id。操作码包括 `P_CONTROL_SOFT_RESET_V1`=3、`P_CONTROL_V1`=4、`P_ACK_V1`=5、`P_DATA_V1`=6、`P_CONTROL_HARD_RESET_CLIENT_V2`=7、`P_CONTROL_HARD_RESET_SERVER_V2`=8、`P_DATA_V2`=9、`P_CONTROL_HARD_RESET_CLIENT_V3`=10、`P_CONTROL_WKC_V1`=11；因为不再支持 key-method 1，合法区间为 `P_FIRST_OPCODE`=3 到 `P_LAST_OPCODE`=11。文件还固定可靠层发送缓冲 `TLS_RELIABLE_N_SEND_BUFFERS`=6、接收缓冲 `TLS_RELIABLE_N_REC_BUFFERS`=12。

### 2. tls-auth 模式下的 HMAC 头交换

原文件 `src/openvpn/ssl_pkt.c` L59-105：
```c
static bool
swap_hmac(struct buffer *buf, const struct crypto_options *co, bool incoming)
{
    ASSERT(co);

    const struct key_ctx *ctx = (incoming ? &co->key_ctx_bi.decrypt : &co->key_ctx_bi.encrypt);
    ASSERT(ctx->hmac);

    {
        /* hmac + packet_id (8 bytes) */
        const int hmac_size = hmac_ctx_size(ctx->hmac) + packet_id_size(true);

        /* opcode (1 byte) + session_id (8 bytes) */
        const int osid_size = 1 + SID_SIZE;

        int e1, e2;
        uint8_t *b = BPTR(buf);
        uint8_t buf1[SWAP_BUF_SIZE];
        uint8_t buf2[SWAP_BUF_SIZE];

        if (incoming)
        {
            e1 = osid_size;
            e2 = hmac_size;
        }
        else
        {
            e1 = hmac_size;
            e2 = osid_size;
        }

        ASSERT(e1 <= SWAP_BUF_SIZE && e2 <= SWAP_BUF_SIZE);

        if (buf->len >= e1 + e2)
        {
            memcpy(buf1, b, e1);
            memcpy(buf2, b + e1, e2);
            memcpy(b, buf2, e2);
            memcpy(b + e2, buf1, e1);
            return true;
        }
        else
        {
            return false;
        }
    }
}
```

`swap_hmac()` 在 tls-auth 模式中把包开头的 HMAC 与 packet id 记录与操作码加 session id 段互换位置：入站时把 HMAC 记录移到前部，出站时把操作码与会话 id 移回前部。`hmac_size` 由 HMAC 上下文长度加 8 字节 packet id 组成，`osid_size` 为 1 字节操作码加 `SID_SIZE`（8 字节）；交换前检查缓冲区长度是否足够，不足返回假。该函数使同一包既能按传输格式发送，又能按认证格式验证。

### 3. 控制包鉴别与 tls-crypt-v2 密钥提取

原文件 `src/openvpn/ssl_pkt.c` L193-249：
```c
bool
read_control_auth(struct buffer *buf, struct tls_wrap_ctx *ctx,
                  const struct link_socket_actual *from, const struct tls_options *opt)
{
    struct gc_arena gc = gc_new();
    bool ret = false;

    const uint8_t opcode = *(BPTR(buf)) >> P_OPCODE_SHIFT;
    if ((opcode == P_CONTROL_HARD_RESET_CLIENT_V3 || opcode == P_CONTROL_WKC_V1)
        && !tls_crypt_v2_extract_client_key(buf, ctx, opt))
    {
        msg(D_TLS_ERRORS, "TLS Error: can not extract tls-crypt-v2 client key from %s",
            print_link_socket_actual(from, &gc));
        goto cleanup;
    }

    if (ctx->mode == TLS_WRAP_AUTH)
    {
        struct buffer null = clear_buf();

        /* move the hmac record to the front of the packet */
        if (!swap_hmac(buf, &ctx->opt, true))
        {
            msg(D_TLS_ERRORS, "TLS Error: cannot locate HMAC in incoming packet from %s",
                print_link_socket_actual(from, &gc));
            gc_free(&gc);
            return false;
        }

        /* authenticate only (no decrypt) and remove the hmac record
         * from the head of the buffer */
        openvpn_decrypt(buf, null, &ctx->opt, NULL, BPTR(buf));
        if (!buf->len)
        {
            msg(D_TLS_ERRORS, "TLS Error: incoming packet authentication failed from %s",
                print_link_socket_actual(from, &gc));
            goto cleanup;
        }
    }
    else if (ctx->mode == TLS_WRAP_CRYPT)
    {
        struct buffer tmp = alloc_buf_gc(buf_forward_capacity_total(buf), &gc);
        if (!tls_crypt_unwrap(buf, &tmp, &ctx->opt))
        {
            msg(D_TLS_ERRORS, "TLS Error: tls-crypt unwrapping failed from %s",
                print_link_socket_actual(from, &gc));
            goto cleanup;
        }
        ASSERT(buf_init(buf, buf->offset));
        ASSERT(buf_copy(buf, &tmp));
        buf_clear(&tmp);
    }
    else if (ctx->tls_crypt_v2_server_key.cipher)
    {
        /* If tls-crypt-v2 is enabled, require *some* wrapping */
        msg(D_TLS_ERRORS, "TLS Error: could not determine wrapping from %s",
            print_link_socket_actual(from, &gc));
```

`read_control_auth()` 先取操作码，若为 `P_CONTROL_HARD_RESET_CLIENT_V3` 或 `P_CONTROL_WKC_V1` 则调用 `tls_crypt_v2_extract_client_key()` 提取客户端密钥，失败打印 `can not extract tls-crypt-v2 client key`。`TLS_WRAP_AUTH` 模式先交换 HMAC 头，再调用 `openvpn_decrypt()` 只做校验不加密，失败打印 `incoming packet authentication failed`；`TLS_WRAP_CRYPT` 模式调用 `tls_crypt_unwrap()` 解包，失败打印 `tls-crypt unwrapping failed`。两条失败路径都跳到统一清理并返回假。

### 4. 无包裹模式下的缓冲区推进与返回

原文件 `src/openvpn/ssl_pkt.c` L258-269：
```c
    if (ctx->mode == TLS_WRAP_NONE || ctx->mode == TLS_WRAP_AUTH)
    {
        /* advance buffer pointer past opcode & session_id since our caller
         * already read it */
        buf_advance(buf, SID_SIZE + 1);
    }

    ret = true;
cleanup:
    gc_free(&gc);
    return ret;
}
```

在 `tls-crypt-v2` 服务端密钥已配置但无法判定包裹方式的失败分支之后，若模式为 `TLS_WRAP_NONE` 或 `TLS_WRAP_AUTH`，代码调用 `buf_advance(buf, SID_SIZE + 1)` 跳过调用方已读取的 1 字节操作码与 8 字节 session id，随后把 `ret` 置真，经统一清理释放 GC 区域并返回。该段与前面的鉴别分支共同构成 `read_control_auth()` 的成功与失败出口。

### 5. 分配实例前的轻量首包判定

原文件 `src/openvpn/ssl_pkt.c` L293-400：
```c
enum first_packet_verdict
tls_pre_decrypt_lite(const struct tls_auth_standalone *tas, struct tls_pre_decrypt_state *state,
                     const struct link_socket_actual *from, const struct buffer *buf)
{
    struct gc_arena gc = gc_new();
    /* A packet needs to have at least an opcode and session id */
    if (buf->len < (1 + SID_SIZE))
    {
        dmsg(D_TLS_STATE_ERRORS, "TLS State Error: Too short packet (length  %d) received from %s",
             buf->len, print_link_socket_actual(from, &gc));
        goto error;
    }

    /* get opcode and key ID */
    uint8_t pkt_firstbyte = *BPTR(buf);
    int op = pkt_firstbyte >> P_OPCODE_SHIFT;
    int key_id = pkt_firstbyte & P_KEY_ID_MASK;

    /* this packet is from an as-yet untrusted source, so
     * scrutinize carefully */

    /* Allow only the reset packet or the first packet of the actual handshake. */
    if (op != P_CONTROL_HARD_RESET_CLIENT_V2 && op != P_CONTROL_HARD_RESET_CLIENT_V3
        && op != P_CONTROL_V1 && op != P_CONTROL_WKC_V1 && op != P_ACK_V1)
    {
        /*
         * This can occur due to bogus data or DoS packets.
         */
        dmsg(D_TLS_STATE_ERRORS, "TLS State Error: No TLS state for client %s, opcode=%d",
             print_link_socket_actual(from, &gc), op);
        goto error;
    }

    if (key_id != 0)
    {
        dmsg(D_TLS_STATE_ERRORS,
             "TLS State Error: Unknown key ID (%d) received from %s -- 0 was expected", key_id,
             print_link_socket_actual(from, &gc));
        goto error;
    }

    /* read peer session id, we do this at this point since
     * read_control_auth will skip over it */
    struct buffer tmp = *buf;
    buf_advance(&tmp, 1);
    if (!session_id_read(&state->peer_session_id, &tmp)
        || !session_id_defined(&state->peer_session_id))
    {
        msg(D_TLS_ERRORS, "TLS Error: session-id not found in packet from %s",
            print_link_socket_actual(from, &gc));
        goto error;
    }

    state->newbuf = clone_buf(buf);
    state->tls_wrap_tmp = tas->tls_wrap;

    /* HMAC test and unwrapping the encrypted part of the control message
     * into newbuf or just setting newbuf to point to the start of control
     * message */
    bool status = read_control_auth(&state->newbuf, &state->tls_wrap_tmp, from, NULL);

    if (!status)
    {
        goto error;
    }

    /*
     * At this point, if --tls-auth is being used, we know that
     * the packet has passed the HMAC test, but we don't know if
     * it is a replay yet.  We will attempt to defeat replays
     * by not advancing to the S_START state until we
     * receive an ACK from our first reply to the client
     * that includes an HMAC of our randomly generated 64 bit
     * session ID.
     *
     * On the other hand if --tls-auth is not being used, we
     * will proceed to begin the TLS authentication
     * handshake with only cursory integrity checks having
     * been performed, since we will be leaving the task
     * of authentication solely up to TLS.
     */
    gc_free(&gc);
    if (op == P_CONTROL_V1)
    {
        return VERDICT_VALID_CONTROL_V1;
    }
    else if (op == P_ACK_V1)
    {
        return VERDICT_VALID_ACK_V1;
    }
    else if (op == P_CONTROL_HARD_RESET_CLIENT_V3)
    {
        return VERDICT_VALID_RESET_V3;
    }
    else if (op == P_CONTROL_WKC_V1)
    {
        return VERDICT_VALID_WKC_V1;
    }
    else
    {
        return VERDICT_VALID_RESET_V2;
    }

error:
    tls_clear_error();
    gc_free(&gc);
    return VERDICT_INVALID;
}
```

`tls_pre_decrypt_lite()` 要求包长至少 1 字节操作码加 `SID_SIZE`；只允许 `P_CONTROL_HARD_RESET_CLIENT_V2`、`V3`、`P_CONTROL_V1`、`P_CONTROL_WKC_V1`、`P_ACK_V1` 五种操作码，并要求 key id 必须为 0，否则输出 `No TLS state for client` 或 `Unknown key ID` 并返回 `VERDICT_INVALID`。读取对端 session id 后调用 `read_control_auth()` 做包级鉴别；注释说明使用 tls-auth 时包通过 HMAC 但尚未排除重放，需要通过带随机 session id HMAC 的 ACK 完成三步握手；未使用 tls-auth 时把认证完全交给 TLS。最后按操作码返回对应有效判定。

### 6. 会话 cookie 的 HMAC 初始化与时间片计算

原文件 `src/openvpn/ssl_pkt.c` L445-497：
```c
hmac_ctx_t *
session_id_hmac_init(void)
{
    /* We assume that SHA256 is always available */
    ASSERT(md_valid("SHA256"));
    hmac_ctx_t *hmac_ctx = hmac_ctx_new();

    uint8_t key[SHA256_DIGEST_LENGTH];
    ASSERT(rand_bytes(key, sizeof(key)));

    hmac_ctx_init(hmac_ctx, key, "SHA256");
    return hmac_ctx;
}

struct session_id
calculate_session_id_hmac(struct session_id client_sid, const struct openvpn_sockaddr *from,
                          hmac_ctx_t *hmac, int handwindow, int offset)
{
    union
    {
        uint8_t hmac_result[SHA256_DIGEST_LENGTH];
        struct session_id sid;
    } result;

    /* Get the valid time quantisation for our hmac,
     * we divide time by handwindow/2 and allow the previous
     * and future session time if specified by offset */
    uint32_t session_id_time = ntohl((uint32_t)(now / ((handwindow + 1) / 2) + offset));

    hmac_ctx_reset(hmac);
    /* We do not care about endian here since it does not need to be
     * portable */
    hmac_ctx_update(hmac, (const uint8_t *)&session_id_time, sizeof(session_id_time));

    /* add client IP and port */
    switch (from->addr.sa.sa_family)
    {
        case AF_INET:
            hmac_ctx_update(hmac, (const uint8_t *)&from->addr.in4, sizeof(struct sockaddr_in));
            break;

        case AF_INET6:
            hmac_ctx_update(hmac, (const uint8_t *)&from->addr.in6, sizeof(struct sockaddr_in6));
            break;
    }

    /* add session id of client */
    hmac_ctx_update(hmac, client_sid.id, SID_SIZE);

    hmac_ctx_final(hmac, result.hmac_result);

    return result.sid;
}
```

`session_id_hmac_init()` 以 SHA256 新建 HMAC 上下文并用 `rand_bytes()` 生成 32 字节随机密钥。`calculate_session_id_hmac()` 把当前时间按 `handwindow` 折半分桶：`now / ((handwindow + 1) / 2) + offset`，转为网络字节序后写入 HMAC；随后按地址族写入对端 IPv4 或 IPv6 sockaddr 结构，再写入客户端 session id 的 `SID_SIZE` 字节，最终取 HMAC 摘要的前段作为服务端 session id。该 cookie 绑定时间片、对端地址与客户端会话标识。

### 7. 三步握手的 HMAC 与 packet id 校验

原文件 `src/openvpn/ssl_pkt.c` L499-562：
```c
bool
check_session_hmac_and_pkt_id(struct tls_pre_decrypt_state *state,
                              const struct openvpn_sockaddr *from,
                              hmac_ctx_t *hmac,
                              int handwindow,
                              bool pkt_is_ack)
{
    if (!from)
    {
        return false;
    }

    struct buffer buf = state->newbuf;
    struct reliable_ack ack;

    if (!reliable_ack_parse(&buf, &ack, &state->server_session_id))
    {
        return false;
    }

    /* Check if the packet ID of the packet or ACKED packet  is <= 1 */
    for (int i = 0; i < ack.len; i++)
    {
        /* This packet ACKs a packet that has a higher packet id than the
         * ones expected in the three-way handshake, consider it as invalid
         * for the session */
        if (ack.packet_id[i] > 1)
        {
            return false;
        }
    }

    if (!pkt_is_ack)
    {
        packet_id_type message_id;
        /* Extract the packet ID from the packet */
        if (!reliable_ack_read_packet_id(&buf, &message_id))
        {
            return false;
        }

        /* similar check. Anything larger than 1 is not considered part of the
         * three-way handshake */
        if (message_id > 1)
        {
            return false;
        }
    }


    /* check adjacent timestamps too, the handwindow is split in 2 for the
     * offset, so we check the current timeslot and the two before that */
    for (int offset = -2; offset <= 0; offset++)
    {
        struct session_id expected_id =
            calculate_session_id_hmac(state->peer_session_id, from, hmac, handwindow, offset);

        if (memcmp_constant_time(&expected_id, &state->server_session_id, SID_SIZE) == 0)
        {
            return true;
        }
    }
    return false;
}
```

`check_session_hmac_and_pkt_id()` 先解析 ACK 记录并检查每个被确认的 packet id 不大于 1；若当前包不是纯 ACK，还读取消息 id 并要求不大于 1，注释说明超过 1 的包不属于三步握手。随后遍历 `offset` 从 -2 到 0 的三个时间片，分别用 `calculate_session_id_hmac()` 计算期望的服务端 session id 并与收到的值比对，从而接受当前时间片与前两个时间片、容忍一定时钟偏差。

## 二、入站分流、可靠层与重放窗口

### 8. 入站包分流、操作码与角色检查

原文件 `src/openvpn/ssl.c` L3685-3789：
```c
tls_pre_decrypt(struct tls_multi *multi, const struct link_socket_actual *from, struct buffer *buf,
                struct crypto_options **opt, bool floated, const uint8_t **ad_start)
{
    if (buf->len <= 0)
    {
        buf->len = 0;
        *opt = NULL;
        return false;
    }

    struct gc_arena gc = gc_new();
    bool ret = false;

    /* get opcode  */
    uint8_t pkt_firstbyte = *BPTR(buf);
    int op = pkt_firstbyte >> P_OPCODE_SHIFT;

    if ((op == P_DATA_V1) || (op == P_DATA_V2))
    {
        handle_data_channel_packet(multi, from, buf, opt, floated, ad_start);
        return false;
    }

    /* get key_id */
    int key_id = pkt_firstbyte & P_KEY_ID_MASK;

    /* control channel packet */
    bool do_burst = false;
    bool new_link = false;
    struct session_id sid; /* remote session ID */

    /* verify legal opcode */
    if (op < P_FIRST_OPCODE || op > P_LAST_OPCODE)
    {
        if (op == P_CONTROL_HARD_RESET_CLIENT_V1 || op == P_CONTROL_HARD_RESET_SERVER_V1)
        {
            msg(D_TLS_ERRORS, "Peer tried unsupported key-method 1");
        }
        msg(D_TLS_ERRORS, "TLS Error: unknown opcode received from %s op=%d",
            print_link_socket_actual(from, &gc), op);
        goto error;
    }

    /* hard reset ? */
    if (is_hard_reset_method2(op))
    {
        /* verify client -> server or server -> client connection */
        if (((op == P_CONTROL_HARD_RESET_CLIENT_V2 || op == P_CONTROL_HARD_RESET_CLIENT_V3)
             && !multi->opt.server)
            || ((op == P_CONTROL_HARD_RESET_SERVER_V2) && multi->opt.server))
        {
            msg(D_TLS_ERRORS,
                "TLS Error: client->client or server->server connection attempted from %s",
                print_link_socket_actual(from, &gc));
            goto error;
        }
    }

    /*
     * Authenticate Packet
     */
    dmsg(D_TLS_DEBUG, "TLS: control channel, op=%s, IP=%s", packet_opcode_name(op),
         print_link_socket_actual(from, &gc));

    /* get remote session-id */
    {
        struct buffer tmp = *buf;
        buf_advance(&tmp, 1);
        if (!session_id_read(&sid, &tmp) || !session_id_defined(&sid))
        {
            msg(D_TLS_ERRORS, "TLS Error: session-id not found in packet from %s",
                print_link_socket_actual(from, &gc));
            goto error;
        }
    }

    int i;
    /* use session ID to match up packet with appropriate tls_session object */
    for (i = 0; i < TM_SIZE; ++i)
    {
        struct tls_session *session = &multi->session[i];
        struct key_state *ks = &session->key[KS_PRIMARY];

        dmsg(
            D_TLS_DEBUG,
            "TLS: initial packet test, i=%d state=%s, mysid=%s, rec-sid=%s, rec-ip=%s, stored-sid=%s, stored-ip=%s",
            i, state_name(ks->state), session_id_print(&session->session_id, &gc),
            session_id_print(&sid, &gc), print_link_socket_actual(from, &gc),
            session_id_print(&ks->session_id_remote, &gc),
            print_link_socket_actual(&ks->remote_addr, &gc));

        if (session_id_equal(&ks->session_id_remote, &sid))
        /* found a match */
        {
            if (i == TM_LAME_DUCK)
            {
                msg(D_TLS_ERRORS, "TLS ERROR: received control packet with stale session-id=%s",
                    session_id_print(&sid, &gc));
                goto error;
            }
            dmsg(D_TLS_DEBUG, "TLS: found match, session[%d], sid=%s", i,
                 session_id_print(&sid, &gc));
            break;
        }
    }
```

`tls_pre_decrypt()` 先读首字节操作码，若为 `P_DATA_V1` 或 `P_DATA_V2` 立即交给 `handle_data_channel_packet()` 并返回假；控制通道包继续取 key id。操作码小于 3 或大于 11 时报错：key-method 1 的硬重置额外打印 `Peer tried unsupported key-method 1`，随后统一打印 `unknown opcode received`。硬重置包还检查角色：客户端硬重置出现在非服务端，或服务端硬重置出现在服务端，都报 `client->client or server->server connection attempted`。随后读取 8 字节对端 session id 并在三个会话中匹配，命中 `TM_LAME_DUCK` 时打印 `stale session-id` 并拒绝。

### 9. 新会话硬重置、单会话限制与包级鉴别

原文件 `src/openvpn/ssl.c` L3796-3842：
```c
    if (i == TM_SIZE && is_hard_reset_method2(op))
    {
        /*
         * No match with existing sessions,
         * probably a new session.
         */
        struct tls_session *session = &multi->session[TM_INITIAL];

        /*
         * If --single-session, don't allow any hard-reset connection request
         * unless it is the first packet of the session.
         */
        if (multi->opt.single_session && multi->n_sessions)
        {
            msg(D_TLS_ERRORS,
                "TLS Error: Cannot accept new session request from %s due "
                "to session context expire or --single-session",
                print_link_socket_actual(from, &gc));
            goto error;
        }

        if (!read_control_auth(buf, tls_session_get_tls_wrap(session, key_id), from, session->opt))
        {
            goto error;
        }

#ifdef ENABLE_MANAGEMENT
        if (management)
        {
            management_set_state(management, OPENVPN_STATE_AUTH, NULL, NULL, NULL, NULL, NULL);
        }
#endif

        /*
         * New session-initiating control packet is authenticated at this point,
         * assuming that the --tls-auth command line option was used.
         *
         * Without --tls-auth, we leave authentication entirely up to TLS.
         */
        msg(D_TLS_DEBUG_LOW, "TLS: Initial packet from %s, sid=%s",
            print_link_socket_actual(from, &gc), session_id_print(&sid, &gc));

        do_burst = true;
        new_link = true;
        i = TM_INITIAL;
        session->untrusted_addr = *from;
    }
```

当三个会话都未匹配且包为 key-method 2 硬重置时，代码使用 `TM_INITIAL` 会话。若启用了 `--single-session` 且已存在会话，打印 `Cannot accept new session request ... due to session context expire or --single-session` 并拒绝；否则调用 `read_control_auth()` 做包级鉴别，失败即跳错。通过后若管理接口启用则设置状态为 `OPENVPN_STATE_AUTH`，记录 `TLS: Initial packet from ...`，置 `do_burst` 与 `new_link`，选择 `TM_INITIAL` 并记录不可信来源地址。

### 10. key id 一致性、ACK 清理与可靠层入队

原文件 `src/openvpn/ssl.c` L3967-4046：
```c
    if (ks->key_id != key_id)
    {
        msg(D_TLS_ERRORS, "TLS ERROR: local/remote key IDs out of sync (%d/%d) ID: %s", ks->key_id,
            key_id, print_key_id(multi, &gc));
        goto error;
    }

    /*
     * Process incoming ACKs for packets we can now
     * delete from reliable send buffer
     */
    {
        /* buffers all packet IDs to delete from send_reliable */
        struct reliable_ack send_ack;

        if (!reliable_ack_read(&send_ack, buf, &session->session_id))
        {
            msg(D_TLS_ERRORS, "TLS Error: reading acknowledgement record from packet");
            goto error;
        }
        reliable_send_purge(ks->send_reliable, &send_ack);
    }

    if (op != P_ACK_V1 && reliable_can_get(ks->rec_reliable))
    {
        packet_id_type id;

        /* Extract the packet ID from the packet */
        if (reliable_ack_read_packet_id(buf, &id))
        {
            /* A hard reset always is the first packet of a session, so it
             * always must use packet id 0. Ignore it if it claims another id.
             * In a specific existing bug these packets were replays of an
             * already handled reset, so ignoring it is better than aborting
             * the connection attempt.
             */
            if (is_hard_reset_method2(op) && id != 0)
            {
                msg(D_TLS_ERRORS,
                    "TLS Error: received %s with packet id " packet_id_format
                    " from %s -- 0 was expected, ignoring packet",
                    packet_opcode_name(op), (packet_id_print_type)id,
                    print_link_socket_actual(from, &gc));
            }
            /* Avoid deadlock by rejecting packet that would de-sequentialize receive buffer */
            else if (reliable_wont_break_sequentiality(ks->rec_reliable, id))
            {
                if (reliable_not_replay(ks->rec_reliable, id))
                {
                    /* Save incoming ciphertext packet to reliable buffer */
                    struct buffer *in = reliable_get_buf(ks->rec_reliable);
                    ASSERT(in);
                    if (!buf_copy(in, buf))
                    {
                        msg(D_MULTI_DROPPED, "Incoming control channel packet too big, dropping.");
                        goto error;
                    }
                    reliable_mark_active_incoming(ks->rec_reliable, in, id, op);
                }

                /* Process outgoing acknowledgment for packet just received, even if it's a replay
                 */
                reliable_ack_acknowledge_packet_id(ks->rec_ack, id);
            }
        }
    }
    /* Remember that we received a valid control channel packet */
    ks->peer_last_packet = now;

done:
    buf->len = 0;
    *opt = NULL;
    gc_free(&gc);
    return ret;

error:
    ++multi->n_soft_errors;
    tls_clear_error();
    goto done;
}
```

入站控制包先比对 `ks->key_id`，不一致打印 `local/remote key IDs out of sync`；随后读取 ACK 记录并调用 `reliable_send_purge()` 清除已确认的发送缓冲。非纯 ACK 且接收缓冲可写时读取 packet id：硬重置包要求 packet id 为 0，否则打印 `0 was expected, ignoring packet` 并忽略；通过 `reliable_wont_break_sequentiality()` 与 `reliable_not_replay()` 后把密文复制到可靠层缓冲，缓冲区不足打印 `Incoming control channel packet too big, dropping.`；无论是否为重放都确认该 packet id。成功路径更新 `peer_last_packet`，所有错误路径在 `error` 标签累加 `multi->n_soft_errors` 并清空缓冲。

### 11. 可靠层常量与 ACK 结构

原文件 `src/openvpn/reliable.h` L43-81：
```c
#define RELIABLE_ACK_SIZE 8
/**< The maximum number of packet IDs
 *   waiting to be acknowledged which can
 *   be stored in one \c reliable_ack
 *   structure. */

#define RELIABLE_CAPACITY 12
/**< The maximum number of packets that
 *   the reliability layer for one VPN
 *   tunnel in one direction can store. */

#define N_ACK_RETRANSMIT 3
/**< We retry sending a packet early if
 *   this many later packets have been
 *   ACKed. */

#define RELIABLE_MAX_TIMEOUT_SHIFT 6
/**< Maximum shift or doubling in exponential backoff
 * we allow. This is a safeguard against an unbounded
 * exponential backoff. With the default timeout of 2s this
 * equals 128s */

#define RELIABLE_MAX_INITIAL_TIMEOUT (1 << 16)
/**< Maximum initial timeout (--tls-timeout) we accept.
 * Bounded so that shifting it by RELIABLE_MAX_TIMEOUT_SHIFT
 * cannot overflow an int. */

/**
 * The acknowledgment structure in which packet IDs are stored for later
 * acknowledgment.
 */
struct reliable_ack
{
    int len;
    packet_id_type packet_id[RELIABLE_ACK_SIZE];
};

/* The size of the ACK header */
#define ACK_SIZE(n) (sizeof(uint8_t) + ((n) ? SID_SIZE : 0) + sizeof(packet_id_type) * (n))
```

头文件定义 `RELIABLE_ACK_SIZE`=8（单个 ACK 结构最多保存的待确认包 ID 数）、`RELIABLE_CAPACITY`=12（单方向可靠层最多保存的包数）、`N_ACK_RETRANSMIT`=3（后续包被确认达到该数量时提前重传）、`RELIABLE_MAX_TIMEOUT_SHIFT`=6（退避最大左移位数，默认 2 秒超时对应 128 秒上限）与 `RELIABLE_MAX_INITIAL_TIMEOUT`=`1 << 16`（防止左移溢出的初始超时上限）。`struct reliable_ack` 保存长度与固定 8 项数组，`ACK_SIZE(n)` 计算 ACK 头字节数。

### 12. 数据通道 packet id 常量与回溯默认值

原文件 `src/openvpn/packet_id.h` L46-95：
```c
#define PACKET_ID_MAX       UINT32_MAX
#define PACKET_ID_EPOCH_MAX 0x0000ffffffffffffull
/** Mask of the bits that contain the 48-bit of the per-epoch packet
 * counter in the packet id*/
#define PACKET_ID_MASK      0x0000ffffffffffffull
typedef uint32_t net_time_t;

/*
 * In TLS mode, when a packet ID gets to this level,
 * start thinking about triggering a new
 * SSL/TLS handshake.
 */
#define PACKET_ID_WRAP_TRIGGER 0xFF000000

/* convert a packet_id_type from host to network order */
#define htonpid(x) htonl(x)

/* convert a packet_id_type from network to host order */
#define ntohpid(x) ntohl(x)

/* convert a time_t in host order to a net_time_t in network order */
#define htontime(x) htonl((net_time_t)x)

/* convert a net_time_t in network order to a time_t in host order */
#define ntohtime(x) ((time_t)ntohl(x))


/*
 * Printf formats for special types
 */
#define packet_id_format "%" PRIu64
typedef uint64_t packet_id_print_type;

/*
 * Maximum allowed backtrack in
 * sequence number due to packets arriving
 * out of order.
 */
#define MIN_SEQ_BACKTRACK     0
#define MAX_SEQ_BACKTRACK     65536
#define DEFAULT_SEQ_BACKTRACK 64

/*
 * Maximum allowed backtrack in
 * seconds due to packets arriving
 * out of order.
 */
#define MIN_TIME_BACKTRACK     0
#define MAX_TIME_BACKTRACK     600
#define DEFAULT_TIME_BACKTRACK 15
```

`PACKET_ID_MAX` 为 `UINT32_MAX`，`PACKET_ID_EPOCH_MAX` 与 `PACKET_ID_MASK` 使用 48 位掩码表示每 epoch 的包计数；`PACKET_ID_WRAP_TRIGGER` 为 `0xFF000000`，提示接近回绕时触发新握手。回溯上限定义为序号 `MIN_SEQ_BACKTRACK`=0、`MAX_SEQ_BACKTRACK`=65536、`DEFAULT_SEQ_BACKTRACK`=64；时间 `MIN_TIME_BACKTRACK`=0、`MAX_TIME_BACKTRACK`=600 秒、`DEFAULT_TIME_BACKTRACK`=15 秒。这些默认值决定 UDP 回溯窗口的宽容度与 TCP 严格递增口径。

### 13. packet_id_test 的回溯与非回溯判定

原文件 `src/openvpn/packet_id.c` L219-311：
```c
bool
packet_id_test(struct packet_id_rec *p, const struct packet_id_net *pin)
{
    uint64_t diff;

    packet_id_debug(D_PID_DEBUG, p, pin, "PID_TEST", 0);

    ASSERT(p->initialized);

    if (!pin->id)
    {
        return false;
    }

    if (p->seq_backtrack)
    {
        /*
         * In backtrack mode, we allow packet reordering subject
         * to the seq_backtrack and time_backtrack constraints.
         *
         * This mode is used with UDP.
         */
        if (pin->time == p->time)
        {
            /* is packet-id greater than any one we've seen yet? */
            if (pin->id > p->id)
            {
                return true;
            }

            /* check packet-id sliding window for original/replay status */
            diff = p->id - pin->id;

            /* keep track of maximum backtrack seen for debugging purposes */
            if (diff > p->max_backtrack_stat)
            {
                p->max_backtrack_stat = diff;
                packet_id_debug(D_PID_DEBUG_LOW, p, pin, "PID_ERR replay-window backtrack occurred",
                                p->max_backtrack_stat);
            }

            if (diff >= (packet_id_type)CIRC_LIST_SIZE(p->seq_list))
            {
                packet_id_debug(D_PID_DEBUG_LOW, p, pin, "PID_ERR large diff", diff);
                return false;
            }

            {
                const time_t v = CIRC_LIST_ITEM(p->seq_list, diff);
                if (v == 0)
                {
                    return true;
                }
                else
                {
                    /* raised from D_PID_DEBUG_LOW to reduce verbosity */
                    packet_id_debug(D_PID_DEBUG_MEDIUM, p, pin, "PID_ERR replay", diff);
                    return false;
                }
            }
        }
        else if (pin->time < p->time) /* if time goes back, reject */
        {
            packet_id_debug(D_PID_DEBUG_LOW, p, pin, "PID_ERR time backtrack", 0);
            return false;
        }
        else /* time moved forward */
        {
            return true;
        }
    }
    else
    {
        /*
         * In non-backtrack mode, all sequence number series must
         * begin at some number n > 0 and must increment linearly without gaps.
         *
         * This mode is used with TCP.
         */
        if (pin->time == p->time)
        {
            return !p->id || pin->id == p->id + 1;
        }
        else if (pin->time < p->time) /* if time goes back, reject */
        {
            return false;
        }
        else /* time moved forward */
        {
            return pin->id == 1;
        }
    }
}
```

`packet_id_test()` 拒绝序号为 0 的包。回溯模式（UDP）下：同一时间片内，序号大于历史最大值的包直接通过；否则计算与历史最大值的差 `diff`，超出环形列表容量时记录 `PID_ERR large diff` 并拒绝，窗口内已出现过则记录 `PID_ERR replay` 并拒绝，未出现则通过；时间倒退记录 `PID_ERR time backtrack` 并拒绝，时间前进直接通过。非回溯模式（TCP）下要求同一时间片严格递增 1、时间倒退拒绝、时间前进时新序号必须为 1。

### 14. 接收端重放检查与 epoch 切换

原文件 `src/openvpn/crypto.c` L375-418：
```c
bool
crypto_check_replay(struct crypto_options *opt, const struct packet_id_net *pin, uint16_t epoch,
                    const char *error_prefix, struct gc_arena *gc)
{
    bool ret = false;
    struct packet_id_rec *recv;

    if (epoch == 0 || opt->key_ctx_bi.decrypt.epoch == epoch)
    {
        recv = &opt->packet_id.rec;
    }
    else if (epoch == opt->epoch_retiring_data_receive_key.epoch)
    {
        recv = &opt->epoch_retiring_key_pid_recv;
    }
    else
    {
        /* We have an epoch that is neither current or old recv key but
         * is authenticated, ie we need to move to a new current recv key */
        msg(D_GENKEY,
            "Received data packet with new epoch %d. Updating "
            "receive key",
            epoch);
        epoch_replace_update_recv_key(opt, epoch);
        recv = &opt->packet_id.rec;
    }

    packet_id_reap_test(recv);
    if (packet_id_test(recv, pin))
    {
        packet_id_add(recv, pin);
        if (opt->pid_persist && (opt->flags & CO_PACKET_ID_LONG_FORM))
        {
            packet_id_persist_save_obj(opt->pid_persist, &opt->packet_id);
        }
        ret = true;
    }
    else
    {
        if (!(opt->flags & CO_MUTE_REPLAY_WARNINGS))
        {
            msg(D_REPLAY_ERRORS,
                "%s: bad packet ID (may be a replay): %s -- "
                "see the man page entry for --replay-window for "
```

`crypto_check_replay()` 按数据包 epoch 选择接收端包序号记录：epoch 为 0 或等于当前解密密钥 epoch 时用当前记录；等于退役密钥 epoch 时用退役记录；否则打印 `Received data packet with new epoch ... Updating receive key` 并调用 `epoch_replace_update_recv_key()` 切换接收密钥后使用当前记录。随后调用 `packet_id_reap_test()`、`packet_id_test()`，通过则 `packet_id_add()`，并在长格式且启用持久化时保存包序号；失败且未静音重放告警时打印 `bad packet ID (may be a replay)` 提示查看 `--replay-window` 手册。

## 三、握手状态、密钥方法载荷与数据通道门控

### 15. 协商状态枚举、认证三态与延迟认证结构

原文件 `src/openvpn/ssl_common.h` L78-180：
```c
#define S_ERROR         (-2)    /**< Error state.  */
#define S_ERROR_PRE     (-1)    /**< Error state but try to send out alerts
                                 *  before killing the keystore and moving
                                 *  it to S_ERROR */
#define S_UNDEF           0     /**< Undefined state, used after a \c
                                 *   key_state is cleaned up. */
#define S_INITIAL         1     /**< Initial \c key_state state after
                                 *   initialization by \c key_state_init()
                                 *   before start of three-way handshake. */
#define S_PRE_START_SKIP  2     /**< Waiting for the remote OpenVPN peer
                                 *   to acknowledge during the initial
                                 *   three-way handshake. */
#define S_PRE_START       3     /**< Waiting for the remote OpenVPN peer
                                 *   to acknowledge during the initial
                                 *   three-way handshake. */
#define S_START           4     /**< Three-way handshake is complete,
                                 *   start of key exchange. */
#define S_SENT_KEY        5     /**< Local OpenVPN process has sent its
                                 *   part of the key material. */
#define S_GOT_KEY         6     /**< Local OpenVPN process has received
                                 *   the remote's part of the key
                                 *   material. */
#define S_ACTIVE          7     /**< Operational \c key_state state
                                 *   immediately after negotiation has
                                 *   completed while still within the
                                 *   handshake window.  Deferred auth and
                                 *   client connect can still be pending. */
#define S_GENERATED_KEYS  8     /**< The data channel keys have been generated
                                 *  The TLS session is fully authenticated
                                 *  when reaching this state. */
/* clang-format on */
/* Note that earlier versions also had a S_OP_NORMAL state that was
 * virtually identical with S_ACTIVE and the code still assumes everything
 * >= S_ACTIVE to be fully operational */
/** @} name Control channel negotiation states */
/** @} addtogroup control_processor */

/**
 * Container for one half of random material to be used in %key method 2
 * \ref key_generation "data channel key generation".
 * @ingroup control_processor
 */
struct key_source
{
    uint8_t pre_master[48]; /**< Random used for master secret
                             *   generation, provided only by client
                             *   OpenVPN peer. */
    uint8_t random1[32];    /**< Seed used for master secret
                             *   generation, provided by both client
                             *   and server. */
    uint8_t random2[32];    /**< Seed used for key expansion, provided
                             *   by both client and server. */
};


/**
 * Container for both halves of random material to be used in %key method
 * 2 \ref key_generation "data channel key generation".
 * @ingroup control_processor
 */
struct key_source2
{
    struct key_source client; /**< Random provided by client. */
    struct key_source server; /**< Random provided by server. */
};


/**
 * This reflects the (server side) authentication state after the TLS
 * session has been established and key_method_2_read is called. If async auth
 * is enabled the state will first move to KS_AUTH_DEFERRED before eventually
 * being set to KS_AUTH_TRUE or KS_AUTH_FALSE
 * Only KS_AUTH_TRUE is fully authenticated
 */
enum ks_auth_state
{
    KS_AUTH_FALSE,    /**< Key state is not authenticated  */
    KS_AUTH_DEFERRED, /**< Key state authentication is being deferred,
                       * by async auth */
    KS_AUTH_TRUE      /**< Key state is authenticated. TLS and user/pass
                       * succeeded. This includes AUTH_PENDING/OOB
                       * authentication as those hold the
                       * connection artificially in KS_AUTH_DEFERRED
                       */
};

struct auth_deferred_status
{
    char *auth_control_file;
    char *auth_pending_file;
    char *auth_failed_reason_file;
    unsigned int auth_control_status;
};

/* key_state_test_auth_control_file return values, these specify the
 * current status of a deferred authentication */
enum auth_deferred_result
{
    ACF_PENDING,   /**< deferred auth still pending */
    ACF_SUCCEEDED, /**< deferred auth has suceeded */
    ACF_DISABLED,  /**< deferred auth is not used */
    ACF_FAILED     /**< deferred auth has failed */
};
```

头文件定义 `S_ERROR`=-2、`S_ERROR_PRE`=-1、`S_UNDEF`=0、`S_INITIAL`=1、`S_PRE_START_SKIP`=2、`S_PRE_START`=3、`S_START`=4、`S_SENT_KEY`=5、`S_GOT_KEY`=6、`S_ACTIVE`=7、`S_GENERATED_KEYS`=8；`key_source` 保存 48 字节预主密、32 字节 random1 与 32 字节 random2，`key_source2` 分客户端与服务端两半。认证枚举 `ks_auth_state` 为 `KS_AUTH_FALSE`、`KS_AUTH_DEFERRED`、`KS_AUTH_TRUE`，注释强调只有真值算完全认证；`auth_deferred_status` 保存三个控制文件路径与状态，`auth_deferred_result` 为 `ACF_PENDING`、`ACF_SUCCEEDED`、`ACF_DISABLED`、`ACF_FAILED`。

### 16. 三会话、两密钥与会话状态枚举

原文件 `src/openvpn/ssl_common.h` L544-594：
```c
#define TM_ACTIVE 0    /**< Active \c tls_session. */
#define TM_INITIAL                                           \
    1                  /**< As yet un-trusted \c tls_session \
                        *   being negotiated. */
#define TM_LAME_DUCK 2 /**< Old \c tls_session. */
#define TM_SIZE                                              \
    3                  /**< Size of the \c tls_multi.session \
                        *   array. */
/** @} name Index of tls_session objects within a tls_multi structure */
/** @} addtogroup control_processor */


/*
 * The number of keys we will scan on encrypt or decrypt.  The first
 * is the "active" key.  The second is the lame_duck or retiring key
 * associated with the active key's session ID.  The third is a detached
 * lame duck session that only occurs in situations where a key renegotiate
 * failed on the active key, but a lame duck key was still valid.  By
 * preserving the lame duck session, we can be assured of having a data
 * channel key available even when network conditions are so bad that
 * we can't negotiate a new key within the time allotted.
 */
#define KEY_SCAN_SIZE 3


/* multi state (originally client authentication state (=CAS))
 * CAS_NOT_CONNECTED must be 0 since non multi code paths still check
 * this variable but do not explicitly initialise it and depend
 * on zero initialisation */

/* CAS_NOT_CONNECTED is the initial state for every context. When the *first*
 * tls_session reaches S_ACTIVE, this state machine moves to CAS_PENDING (server)
 * or CAS_CONNECT_DONE (client/p2p) as clients skip the stages associated with
 * connect scripts/plugins */
enum multi_status
{
    CAS_NOT_CONNECTED,
    CAS_WAITING_AUTH,             /**< Initial TLS connection established but deferred auth is not yet finished */
    CAS_PENDING,                  /**< Options import (Connect script/plugin, ccd,...) */
    CAS_PENDING_DEFERRED,         /**< Waiting on an async option import handler */
    CAS_PENDING_DEFERRED_PARTIAL, /**< at least handler succeeded but another is still pending */
    CAS_FAILED,                   /**< Option import failed or explicitly denied the client */
    CAS_WAITING_OPTIONS_IMPORT,   /**< client with pull or p2p waiting for first time options import
                                   */
    /** session has already successful established (CAS_CONNECT_DONE) but has a
     * reconnect and needs to redo some initialisation, this state is similar
     * CAS_WAITING_OPTIONS_IMPORT but skips a few things. The normal connection
     * skips this step. */
    CAS_RECONNECT_PENDING,
    CAS_CONNECT_DONE,
};
```

`TM_ACTIVE`=0、`TM_INITIAL`=1、`TM_LAME_DUCK`=2、`TM_SIZE`=3 定义三个会话槽；注释说明 `KEY_SCAN_SIZE`=3 的扫描顺序是当前活动密钥、同一会话的退役密钥、以及独立保留的退役会话密钥，用于在重协商失败时仍保有可用数据通道密钥。`enum multi_status` 从 `CAS_NOT_CONNECTED` 开始，依次有 `CAS_WAITING_AUTH`、`CAS_PENDING`、`CAS_PENDING_DEFERRED`、`CAS_PENDING_DEFERRED_PARTIAL`、`CAS_FAILED`、`CAS_WAITING_OPTIONS_IMPORT`、`CAS_RECONNECT_PENDING` 与 `CAS_CONNECT_DONE`，并注释说明客户端与点对点会跳过连接脚本阶段。

### 17. 握手状态推进：超时、S_START 与发送可靠包

原文件 `src/openvpn/ssl.c` L2807-2880：
```c
static bool
tls_process_state(struct tls_multi *multi, struct tls_session *session, struct buffer *to_link,
                  struct link_socket_actual **to_link_addr,
                  struct link_socket_info *to_link_socket_info, interval_t *wakeup)
{
    /* This variable indicates if we should call this method
     * again to process more incoming/outgoing TLS state/data
     * We want to repeat this until we either determined that there
     * is nothing more to process or that further processing
     * should only be done after the outer loop (sending packets etc.)
     * has run once more */
    bool continue_tls_process = false;
    struct key_state *ks = &session->key[KS_PRIMARY]; /* primary key */

    /* Initial handshake */
    if (ks->state == S_INITIAL)
    {
        continue_tls_process = session_move_pre_start(session, ks, false);
    }

    /* Are we timed out on receive? */
    if (now >= ks->must_negotiate && ks->state >= S_UNDEF && ks->state < S_ACTIVE)
    {
        msg(D_TLS_ERRORS,
            "TLS Error: TLS key negotiation failed to occur within %d seconds (check your network connectivity)",
            session->opt->handshake_window);
        goto error;
    }

    /* Check if the initial three-way Handshake is complete.
     * We consider the handshake to be complete when our own initial
     * packet has been successfully ACKed. */
    if (ks->state == S_PRE_START && reliable_empty(ks->send_reliable))
    {
        ks->state = S_START;
        continue_tls_process = true;

        /* New connection, remove any old X509 env variables */
        tls_x509_clear_env(session->opt->es);
        dmsg(D_TLS_DEBUG_MED, "STATE S_START");
    }

    /* Wait for ACK */
    if (((ks->state == S_GOT_KEY && !session->opt->server)
         || (ks->state == S_SENT_KEY && session->opt->server))
        && reliable_empty(ks->send_reliable))
    {
        session_move_active(multi, session, to_link_socket_info, ks);
        continue_tls_process = true;
    }

    /* Reliable buffer to outgoing TCP/UDP (send up to CONTROL_SEND_ACK_MAX ACKs
     * for previously received packets) */
    if (!to_link->len && reliable_can_send(ks->send_reliable))
    {
        int opcode;

        struct buffer *buf = reliable_send(ks->send_reliable, &opcode);
        ASSERT(buf);
        struct buffer b = *buf;
        INCR_SENT;

        write_control_auth(session, ks, &b, to_link_addr, opcode, CONTROL_SEND_ACK_MAX, true);
        *to_link = b;
        dmsg(D_TLS_DEBUG, "Reliable -> TCP/UDP");

        /* This changed the state of the outgoing buffer. In order to avoid
         * running this function again/further and invalidating the key_state
         * buffer and accessing the buffer that is now in to_link after it being
         * freed for a potential error, we shortcircuit exiting of the outer
         * process here. */
        return false;
    }

```

`tls_process_state()` 在 `S_INITIAL` 调用 `session_move_pre_start()`；若 `now >= ks->must_negotiate` 且状态处于 `S_UNDEF` 与 `S_ACTIVE` 之间，打印 `TLS key negotiation failed to occur within %d seconds` 并转错误。`S_PRE_START` 且发送可靠层为空时进入 `S_START`，并调用 `tls_x509_clear_env()` 清掉上一轮的 X509 环境变量。客户端 `S_GOT_KEY` 或服务端 `S_SENT_KEY` 且发送可靠层为空时调用 `session_move_active()`。若待发缓冲为空且可靠层可发送，则取下一包调用 `write_control_auth()` 并使用 `CONTROL_SEND_ACK_MAX` 附带 ACK，随后立即返回避免缓冲失效。

### 18. 握手状态推进：早期 TLV、明文读取与密钥方法交换

原文件 `src/openvpn/ssl.c` L2892-2992：
```c
    struct reliable_entry *entry = reliable_get_entry_sequenced(ks->rec_reliable);
    if (entry)
    {
        /* The first packet from the peer (the reset packet) is special and
         * contains early protocol negotiation */
        if (entry->packet_id == 0 && is_hard_reset_method2(entry->opcode))
        {
            if (!parse_early_negotiation_tlvs(&entry->buf, session, ks))
            {
                goto error;
            }
        }
        else
        {
            if (!read_incoming_tls_ciphertext(&entry->buf, ks, &continue_tls_process))
            {
                goto error;
            }
        }
    }

    /* Read incoming plaintext from TLS object */
    struct buffer *buf = &ks->plaintext_read_buf;
    if (!buf->len)
    {
        if (!read_incoming_tls_plaintext(ks, buf, wakeup, &continue_tls_process))
        {
            goto error;
        }
    }

    /* Send Key */
    buf = &ks->plaintext_write_buf;
    if (!buf->len
        && ((ks->state == S_START && !session->opt->server)
            || (ks->state == S_GOT_KEY && session->opt->server)))
    {
        if (!key_method_2_write(buf, multi, session))
        {
            goto error;
        }

        continue_tls_process = true;
        dmsg(D_TLS_DEBUG_MED, "STATE S_SENT_KEY");
        ks->state = S_SENT_KEY;
    }

    /* Receive Key */
    buf = &ks->plaintext_read_buf;
    if (buf->len
        && ((ks->state == S_SENT_KEY && !session->opt->server)
            || (ks->state == S_START && session->opt->server)))
    {
        if (!key_method_2_read(buf, multi, session))
        {
            goto error;
        }

        continue_tls_process = true;
        dmsg(D_TLS_DEBUG_MED, "STATE S_GOT_KEY");
        ks->state = S_GOT_KEY;
    }

    /* Write outgoing plaintext to TLS object */
    buf = &ks->plaintext_write_buf;
    if (buf->len)
    {
        int status = key_state_write_plaintext(&ks->ks_ssl, buf);
        if (status == -1)
        {
            msg(D_TLS_ERRORS, "TLS ERROR: Outgoing Plaintext -> TLS object write error");
            goto error;
        }
        if (status == 1)
        {
            continue_tls_process = true;
            dmsg(D_TLS_DEBUG, "Outgoing Plaintext -> TLS");
        }
    }
    if (!check_outgoing_ciphertext(ks, session, to_link, &continue_tls_process))
    {
        goto error;
    }

    return continue_tls_process;
error:
    tls_clear_error();

    /* Shut down the TLS session but do a last read from the TLS
     * object to be able to read potential TLS alerts */
    key_state_ssl_shutdown(&ks->ks_ssl);
    check_outgoing_ciphertext(ks, session, to_link, &continue_tls_process);

    /* Put ourselves in the pre error state that will only send out the
     * control channel packets but nothing else */
    ks->state = S_ERROR_PRE;

    msg(D_TLS_ERRORS, "TLS Error: TLS handshake failed");
    INCR_ERROR;
    return true;
}
```

当可靠层有序取出的包 packet id 为 0 且是 key-method 2 硬重置时，调用 `parse_early_negotiation_tlvs()` 解析早期协商 TLV，否则作为 TLS 密文读入；再读取 TLS 明文。发送侧在客户端 `S_START` 或服务端 `S_GOT_KEY` 时调用 `key_method_2_write()` 并进入 `S_SENT_KEY`；接收侧在客户端 `S_SENT_KEY` 或服务端 `S_START` 且已有明文时调用 `key_method_2_read()`。出错路径调用 `tls_clear_error()`、关闭 TLS 对象、置 `S_ERROR_PRE` 并打印 `TLS handshake failed`。

### 19. key_method_2_write 的载荷布局

原文件 `src/openvpn/ssl.c` L2114-2201：
```c
key_method_2_write(struct buffer *buf, struct tls_multi *multi, struct tls_session *session)
{
    struct key_state *ks = &session->key[KS_PRIMARY]; /* primary key */

    ASSERT(buf_init(buf, 0));

    /* write a uint32 0 */
    if (!buf_write_u32(buf, 0))
    {
        goto error;
    }

    /* write key_method + flags */
    if (!buf_write_u8(buf, KEY_METHOD_2))
    {
        goto error;
    }

    /* write key source material */
    if (!key_source2_randomize_write(ks->key_src, buf, session->opt->server))
    {
        goto error;
    }

    /* write options string */
    {
#ifdef USE_COMP
        if (multi->remote_usescomp && session->opt->mode == MODE_SERVER
            && multi->opt.comp_options.flags & COMP_F_MIGRATE)
        {
            if (!write_compat_local_options(buf, session->opt->local_options))
            {
                goto error;
            }
        }
        else
#endif
            if (!write_string(buf, session->opt->local_options, TLS_OPTIONS_LEN))
        {
            goto error;
        }
    }

    /* write username/password if specified or we are using a auth-token */
    if (auth_user_pass_enabled || (auth_token.token_defined && auth_token.defined))
    {
#ifdef ENABLE_MANAGEMENT
        auth_user_pass_setup(session->opt->auth_user_pass_file,
                             session->opt->auth_user_pass_file_inline,
                             session->opt->auth_user_pass_username_only, session->opt->sci);
#else
        auth_user_pass_setup(session->opt->auth_user_pass_file,
                             session->opt->auth_user_pass_file_inline,
                             session->opt->auth_user_pass_username_only, NULL);
#endif
        struct user_pass *up = &auth_user_pass;

        /*
         * If we have a valid auth-token, send that instead of real
         * username/password
         */
        if (auth_token.token_defined && auth_token.defined)
        {
            up = &auth_token;
        }
        unprotect_user_pass(up);

        if (!write_string(buf, up->username, -1))
        {
            msg(M_WARN, "WARNING: Failed to write auth username to TLS buffer");
            goto error;
        }
        else if (!write_string(buf, up->password, -1))
        {
            msg(M_WARN, "WARNING: Failed to write auth password to TLS buffer");
            goto error;
        }
        /* save username for auth-token which may get pushed later */
        if (session->opt->pull && up != &auth_token)
        {
            unprotect_user_pass(&auth_token);
            strncpynt(auth_token.username, up->username, USER_PASS_LEN);
            protect_user_pass(&auth_token);
        }
        protect_user_pass(up);
        /* respect auth-nocache */
        purge_user_pass(&auth_user_pass, false);
    }
```

函数先写入 4 字节 0 与 1 字节 `KEY_METHOD_2`，再调用 `key_source2_randomize_write()` 写入密钥源随机材料；选项串通过 `write_string()` 写出，长度上限为 `TLS_OPTIONS_LEN`（512 字节）。若启用用户名口令或持有有效认证令牌，则调用 `auth_user_pass_setup()`，当 `auth_token.token_defined && auth_token.defined` 时用令牌代替真实用户名口令写出；在 pull 模式下且发送的不是令牌时，把用户名另存到 `auth_token.username` 供后续令牌使用；最后解除敏感内存保护并调用 `purge_user_pass()`。

### 20. tls_multi_process 的会话遍历与错误处理

原文件 `src/openvpn/ssl.c` L3306-3401：
```c
tls_multi_process(struct tls_multi *multi, struct buffer *to_link,
                  struct link_socket_actual **to_link_addr,
                  struct link_socket_info *to_link_socket_info, interval_t *wakeup)
{
    struct gc_arena gc = gc_new();
    int active = TLSMP_INACTIVE;
    bool error = false;
    /* kept separate from 'active' on purpose: a restart request must not be
     * overwritten by a later TLSMP_ACTIVE/TLSMP_RECONNECT assignment */
    bool restart = false;

    tls_clear_error();

    /*
     * Process each session object having state of S_INITIAL or greater,
     * and which has a defined remote IP addr.
     */

    for (int i = 0; i < TM_SIZE; ++i)
    {
        struct tls_session *session = &multi->session[i];
        struct key_state *ks = &session->key[KS_PRIMARY];
        struct key_state *ks_lame = &session->key[KS_LAME_DUCK];

        /* set initial remote address. This triggers connecting with that
         * session. So we only do that if the TM_ACTIVE session is not
         * established */
        if (i == TM_INITIAL && ks->state == S_INITIAL && get_primary_key(multi)->state <= S_INITIAL
            && link_socket_actual_defined(&to_link_socket_info->lsa->actual))
        {
            ks->remote_addr = to_link_socket_info->lsa->actual;
        }

        dmsg(D_TLS_DEBUG,
             "TLS: tls_multi_process: i=%d state=%s, mysid=%s, stored-sid=%s, stored-ip=%s", i,
             state_name(ks->state), session_id_print(&session->session_id, &gc),
             session_id_print(&ks->session_id_remote, &gc),
             print_link_socket_actual(&ks->remote_addr, &gc));

        if ((ks->state >= S_INITIAL || ks->state == S_ERROR_PRE)
            && link_socket_actual_defined(&ks->remote_addr))
        {
            struct link_socket_actual *tla = NULL;

            update_time();

            if (tls_process(multi, session, to_link, &tla, to_link_socket_info, wakeup))
            {
                active = TLSMP_ACTIVE;
            }

            /*
             * If tls_process produced an outgoing packet,
             * return the link_socket_actual object (which
             * contains the outgoing address).
             */
            if (tla)
            {
                multi->to_link_addr = *tla;
                *to_link_addr = &multi->to_link_addr;
            }

            /*
             * If tls_process hits an error:
             * (1) If the session has an unexpired lame duck key, preserve it.
             * (2) Reinitialize the session.
             * (3) Increment soft error count
             */
            if (ks->state == S_ERROR)
            {
                ++multi->n_soft_errors;

                if (i == TM_ACTIVE || (i == TM_INITIAL && get_primary_key(multi)->state < S_ACTIVE))
                {
                    error = true;
                }

                if (i == TM_ACTIVE && ks_lame->state >= S_GENERATED_KEYS
                    && !multi->opt.single_session)
                {
                    move_session(multi, TM_LAME_DUCK, TM_ACTIVE, true, to_link);
                }
                else
                {
                    reset_session(multi, session, to_link);
                }
            }
        }
    }

    update_time();

    enum tls_auth_status tas = tls_authentication_status(multi);

    /* If we have successfully authenticated and are still waiting for the authentication to finish
     * move the state machine for the multi context forward */
```

`tls_multi_process()` 先清错误，再遍历 `TM_SIZE` 个会话；在 `TM_INITIAL` 处于 `S_INITIAL` 且主密钥尚未开始时把链路层远端地址赋给该会话以触发连接。对状态大于等于 `S_INITIAL` 或等于 `S_ERROR_PRE` 且有远端地址的会话调用 `tls_process()`，产生输出包时回填地址。若会话进入 `S_ERROR`，累加 `n_soft_errors`；`TM_ACTIVE` 出错或 `TM_INITIAL` 在主密钥未 `S_ACTIVE` 前出错则置硬错误标志；`TM_ACTIVE` 出错且退役密钥已达 `S_GENERATED_KEYS` 且非单会话时把退役会话提升为活动会话，否则重置该会话。遍历后调用 `tls_authentication_status()` 汇总认证状态。

### 21. 多会话数据通道密钥生成与状态推进

原文件 `src/openvpn/ssl.c` L3403-3500：
```c
    if (multi->multi_state >= CAS_CONNECT_DONE)
    {
        /* Only generate keys for the TM_ACTIVE session. We defer generating
         * keys for TM_INITIAL until we actually trust it.
         * For TM_LAME_DUCK it makes no sense to generate new keys. */
        struct tls_session *session = &multi->session[TM_ACTIVE];
        struct key_state *ks = &session->key[KS_PRIMARY];

        if (ks->state == S_ACTIVE && ks->authenticated == KS_AUTH_TRUE)
        {
            /* Session is now fully authenticated.
             * tls_session_generate_data_channel_keys will move ks->state
             * from S_ACTIVE to S_GENERATED_KEYS */
            enum key_gen_status status = tls_session_generate_data_channel_keys(multi, session);
            if (status != KEY_GEN_OK)
            {
                msg(D_TLS_ERRORS, "TLS Error: generate_key_expansion failed");
                ks->authenticated = KS_AUTH_FALSE;
                key_state_ssl_shutdown(&ks->ks_ssl);
                ks->state = S_ERROR_PRE;

                /* Invalidating the key state is not enough to recover from a
                 * DCO desync: the kernel peer has to be re-created, and the
                 * key state we just invalidated will never be retried, so ask
                 * for a restart right away */
                if (status == KEY_GEN_DCO_DESYNC)
                {
                    restart = true;
                }
            }

            /* Update auth token on the client if needed on renegotiation
             * (key id !=0) */
            if (session->key[KS_PRIMARY].key_id != 0)
            {
                resend_auth_token_renegotiation(multi, session);
            }
        }
    }

    if (multi->multi_state == CAS_WAITING_AUTH && tas == TLS_AUTHENTICATION_SUCCEEDED)
    {
        multi->multi_state = CAS_PENDING;
    }

    /*
     * If lame duck session expires, kill it.
     */
    if (lame_duck_must_die(&multi->session[TM_LAME_DUCK], wakeup))
    {
        tls_session_free(&multi->session[TM_LAME_DUCK], true, to_link);
        msg(D_TLS_DEBUG_LOW, "TLS: tls_multi_process: killed expiring key");
    }

    /*
     * If untrusted session achieves TLS authentication,
     * move it to active session, usurping any prior session.
     *
     * A semi-trusted session is one in which the certificate authentication
     * succeeded (if cert verification is enabled) but the username/password
     * verification failed.  A semi-trusted session can forward data on the
     * TLS control channel but not on the tunnel channel.
     */
    if (TLS_AUTHENTICATED(multi, &multi->session[TM_INITIAL].key[KS_PRIMARY]))
    {
        move_session(multi, TM_ACTIVE, TM_INITIAL, true, to_link);
        tas = tls_authentication_status(multi);
        msg(D_TLS_DEBUG_LOW,
            "TLS: tls_multi_process: initial untrusted "
            "session promoted to %strusted",
            tas == TLS_AUTHENTICATION_SUCCEEDED ? "" : "semi-");

        if (multi->multi_state == CAS_CONNECT_DONE)
        {
            multi->multi_state = CAS_RECONNECT_PENDING;
            active = TLSMP_RECONNECT;
        }
    }

    /*
     * A hard error means that TM_ACTIVE hit an S_ERROR state and that no
     * other key state objects are S_ACTIVE or higher.
     */
    if (error)
    {
        for (int i = 0; i < KEY_SCAN_SIZE; ++i)
        {
            if (get_key_scan(multi, i)->state >= S_ACTIVE)
            {
                goto nohard;
            }
        }
        ++multi->n_hard_errors;
    }
nohard:

#ifdef ENABLE_DEBUG
    /* DEBUGGING -- flood peer with repeating connection attempts */
```

当 `multi_state >= CAS_CONNECT_DONE` 且活动会话主密钥为 `S_ACTIVE`、认证状态为 `KS_AUTH_TRUE` 时，调用 `tls_session_generate_data_channel_keys()`；失败时打印 `generate_key_expansion failed`，把认证置假、关闭 TLS、状态改 `S_ERROR_PRE`，若原因为 DCO 不同步则请求重启。重协商时（key id 非 0）调用 `resend_auth_token_renegotiation()`。`CAS_WAITING_AUTH` 且认证成功时推进到 `CAS_PENDING`；`TM_INITIAL` 会话通过 `TLS_AUTHENTICATED` 判定后提升为 `TM_ACTIVE` 并可能触发 `TLSMP_RECONNECT`；若活动会话出错且所有扫描密钥状态都不再 `S_ACTIVE` 以上，则累加 `n_hard_errors`。

### 22. 数据通道包的认证与密钥门控

原文件 `src/openvpn/ssl.c` L3584-3657：
```c
static inline void
handle_data_channel_packet(struct tls_multi *multi, const struct link_socket_actual *from,
                           struct buffer *buf, struct crypto_options **opt, bool floated,
                           const uint8_t **ad_start)
{
    struct gc_arena gc = gc_new();

    uint8_t c = *BPTR(buf);
    int op = c >> P_OPCODE_SHIFT;
    int key_id = c & P_KEY_ID_MASK;

    for (int i = 0; i < KEY_SCAN_SIZE; ++i)
    {
        struct key_state *ks = get_key_scan(multi, i);

        /*
         * This is the basic test of TLS state compatibility between a local OpenVPN
         * instance and its remote peer.
         *
         * If the test fails, it tells us that we are getting a packet from a source
         * which claims reference to a prior negotiated TLS session, but the local
         * OpenVPN instance has no memory of such a negotiation.
         *
         * It almost always occurs on UDP sessions when the passive side of the
         * connection is restarted without the active side restarting as well (the
         * passive side is the server which only listens for the connections, the
         * active side is the client which initiates connections).
         */
        if (ks->state >= S_GENERATED_KEYS && key_id == ks->key_id
            && ks->authenticated == KS_AUTH_TRUE
            && (floated || link_socket_actual_match(from, &ks->remote_addr)))
        {
            ASSERT(ks->crypto_options.key_ctx_bi.initialized);
            /* return appropriate data channel decrypt key in opt */
            *opt = &ks->crypto_options;
            if (op == P_DATA_V2)
            {
                *ad_start = BPTR(buf);
            }
            ASSERT(buf_advance(buf, 1));
            if (op == P_DATA_V1)
            {
                *ad_start = BPTR(buf);
            }
            else if (op == P_DATA_V2)
            {
                if (buf->len < 4)
                {
                    msg(D_TLS_ERRORS,
                        "Protocol error: received P_DATA_V2 from %s but length is < 4",
                        print_link_socket_actual(from, &gc));
                    ++multi->n_soft_errors;
                    goto done;
                }
                ASSERT(buf_advance(buf, 3));
            }

            ++ks->n_packets;
            ks->n_bytes += buf->len;
            dmsg(D_TLS_KEYSELECT, "TLS: tls_pre_decrypt, key_id=%d, IP=%s", key_id,
                 print_link_socket_actual(from, &gc));
            gc_free(&gc);
            return;
        }
    }

    print_key_id_not_found_reason(multi, from, key_id);

done:
    gc_free(&gc);
    tls_clear_error();
    buf->len = 0;
    *opt = NULL;
}
```

`handle_data_channel_packet()` 解析首字节得到操作码与 key id，遍历 `KEY_SCAN_SIZE` 个密钥状态，只有满足 `state >= S_GENERATED_KEYS`、`key_id` 匹配、`authenticated == KS_AUTH_TRUE` 且来源地址匹配或处于 float 状态时才接受。接受后把对应 `crypto_options` 返回给调用方；`P_DATA_V2` 还会检查包长至少 4 字节并推进 3 字节 peer-id；随后累加包计数与字节数并返回。任何条件不满足则调用 `print_key_id_not_found_reason()` 打印未初始化、未认证或密钥不同步原因，清空缓冲并置 `opt` 为空。该函数是“认证未完成不能承载数据通道流量”的直接代码位置。
