# 注释 03：CertificateGroup 接口、PKI 信任列表与证书链验证

本注释静态拆解 open62541 v1.5.11 的证书与信任管理链路：从 `UA_CertificateGroup` 插件接口与 `UA_CertificateUtils_*` 工具函数开始，观察 `AcceptAll` 的放行语义、服务端 `validateCertificate` 的 ApplicationUri 与 EKU 规则、Filestore 后端的目录结构/信任列表读写/拒收证书落盘/重载检测、mbedTLS 与 OpenSSL 两套内存存储中自行实现的证书链验证、CRL 匹配、拒收列表管理、SAN URI/密钥长度/EKU 解析，以及默认配置如何用传入的信任列表初始化 `secureChannelPKI` 与 `sessionPKI`。重点区分“证书格式解析”“链构建与信任判定”“应用层规则（URI/EKU）”三层职责，以及各层返回的具体 StatusCode 与折叠处理。全部为源码静态阅读，未加载、生成或验证任何真实证书。

固定上游：

- `open62541/open62541`，标签 `v1.5.11`，提交 `0efcedd79fde32de822acac48d1fc38007cea9ea`，许可 MPL-2.0（根目录 `LICENSE`），取得日期 2026-12-21。

原文件（路径相对归档根 `上游原文/open62541-v1.5.11/`，原文见 [`../上游原文/open62541-v1.5.11/LICENSE`](../上游原文/open62541-v1.5.11/LICENSE) 所在目录）：

- `include/open62541/plugin/certificategroup.h`（本页节选）
- `plugins/crypto/ua_certificategroup_none.c`（本页节选）
- `plugins/crypto/ua_certificategroup_filestore.c`（本页节选）
- `plugins/crypto/mbedtls/certificategroup.c`（本页节选）
- `plugins/crypto/openssl/certificategroup.c`（本页节选）
- `src/server/ua_server_utils.c`（本页节选）
- `plugins/ua_config_default.c`（本页节选）

对应主文章节：第 6 章（证书、信任列表、PKI 目录与链验证）、第 11 章（默认配置与安全默认值）、第 14 章（证据边界与已知缺口）。

说明：代码块为上游原文逐行节选（归档原文为 Git blob 原始字节、LF 行尾，抽取时未改动代码字符）；中文说明写在每个代码块后的条目里。行号均指固定提交中 `open62541-v1.5.11/` 下的原文件行号，不是本页行号。全部判断来自静态阅读，未安装、编译、启动或运行 open62541 或任何 OPC UA 工具，未执行任何检测步骤。

---

## 1. CertificateGroup 接口、证书工具与 AcceptAll 策略

### 1.1 CertificateGroup 插件结构：信任列表、拒收列表、CRL 与验证回调

原文件 `include/open62541/plugin/certificategroup.h` L34-73：

```c
struct UA_CertificateGroup {
    /* The NodeId of the certificate group this pki store is associated with */
    UA_NodeId certificateGroupId;

    /* Context-pointer to be set by the CertificateGroup plugin implementation */
    void *context;

    /* Pointer to logging pointer in the server/client configuration. If the
     * logging pointer is changed outside of the plugin, the new logger is used
     * automatically. */
    const UA_Logger *logging;

    UA_StatusCode (*getTrustList)(UA_CertificateGroup *certGroup,
                                  UA_TrustListDataType *trustList);

    UA_StatusCode (*setTrustList)(UA_CertificateGroup *certGroup,
                                  const UA_TrustListDataType *trustList);

    UA_StatusCode (*addToTrustList)(UA_CertificateGroup *certGroup,
                                    const UA_TrustListDataType *trustList);

    UA_StatusCode (*removeFromTrustList)(UA_CertificateGroup *certGroup,
                                         const UA_TrustListDataType *trustList);

    UA_StatusCode (*getRejectedList)(UA_CertificateGroup *certGroup,
                                     UA_ByteString **rejectedList,
                                     size_t *rejectedListSize);

    /* Provides all associated CRLs for a CA certificate. */
    UA_StatusCode (*getCertificateCrls)(UA_CertificateGroup *certGroup,
                                        const UA_ByteString *certificate,
                                        const UA_Boolean isTrusted,
                                        UA_ByteString **crls,
                                        size_t *crlsSize);

    UA_StatusCode (*verifyCertificate)(UA_CertificateGroup *certGroup,
                                       const UA_ByteString *certificate);

    void (*clear)(UA_CertificateGroup *certGroup);
};
```

`UA_CertificateGroup` 以 `certificateGroupId` 标识所属证书组，提供信任列表的读取/整体设置/追加/移除、拒收证书列表读取、按证书获取相关 CRL、单个证书验证与清理回调。服务器配置中 `secureChannelPKI` 对应 DefaultApplicationGroup、`sessionPKI` 对应 DefaultUserTokenGroup，分别验证信道应用证书与 X.509 用户令牌证书；验证不通过时是否/如何记录拒收列表由具体插件实现，部分回调在精简后端中可为空。

### 1.2 证书工具函数与 EKU 枚举

原文件 `include/open62541/plugin/certificategroup.h` L75-143：

```c
/* Verify that the certificate has the applicationURI in the subject name. */
UA_EXPORT UA_StatusCode
UA_CertificateUtils_verifyApplicationUri(const UA_ByteString *certificate,
                                         const UA_String *applicationUri);

/* Get the expire date from certificate */
UA_EXPORT UA_StatusCode
UA_CertificateUtils_getExpirationDate(UA_ByteString *certificate,
                                      UA_DateTime *expiryDateTime);

UA_EXPORT UA_StatusCode
UA_CertificateUtils_getSubjectName(UA_ByteString *certificate,
                                   UA_String *subjectName);

UA_EXPORT UA_StatusCode
UA_CertificateUtils_getThumbprint(UA_ByteString *certificate,
                                  UA_String *thumbprint);

UA_EXPORT UA_StatusCode
UA_CertificateUtils_getKeySize(UA_ByteString *certificate,
                               size_t *keySize);

/* Extended key usages are a set. A value of UA_CERTIFICATEEKU_NONE means that
 * the certificate does not contain an Extended Key Usage extension. The
 * UA_CERTIFICATEEKU_OTHER flag is set if the extension contains at least one
 * purpose that is not represented by the other flags. */
typedef enum {
    UA_CERTIFICATEEKU_NONE       = 0,
    UA_CERTIFICATEEKU_SERVERAUTH = 1 << 0,
    UA_CERTIFICATEEKU_CLIENTAUTH = 1 << 1,
    UA_CERTIFICATEEKU_ANY        = 1 << 2,
    UA_CERTIFICATEEKU_OTHER      = 1 << 3
} UA_CertificateEku;

UA_EXPORT UA_StatusCode
UA_CertificateUtils_getExtendedKeyUsage(const UA_ByteString *certificate,
                                        UA_CertificateEku *extendedKeyUsage);

/* Compares the public keys from two byte strings, which can represent either
 * certificates or Certificate Signing Requests (CSR). This function extracts
 * the public keys from the provided byte strings and compares them to determine
 * if they are identical.
 *
 * @param certificate1 Containing either a certificate or a CSR.
 * @param certificate2 Containing either a certificate or a CSR.
 * @return UA_STATUSCODE_GOOD if the public keys are identical,
 *         UA_STATUSCODE_BADNOMATCH if the public keys do not match,
 *         UA_STATUSCODE_BADINTERNALERROR if an error occurs. */
UA_EXPORT UA_StatusCode
UA_CertificateUtils_comparePublicKeys(const UA_ByteString *certificate1,
                                      const UA_ByteString *certificate2);

UA_EXPORT UA_StatusCode
UA_CertificateUtils_checkKeyPair(const UA_ByteString *certificate,
                                 const UA_ByteString *privateKey);

UA_EXPORT UA_StatusCode
UA_CertificateUtils_checkCA(const UA_ByteString *certificate);

/* Decrypt a private key in PEM format using a password. The output is the key
 * in the binary DER format. Also succeeds if the PEM private key does not
 * require a password or is already in the DER format. The outDerKey memory is
 * allocated internally.
 *
 * Returns UA_STATUSCODE_BADSECURITYCHECKSFAILED if the password is wrong. */
UA_EXPORT UA_StatusCode
UA_CertificateUtils_decryptPrivateKey(const UA_ByteString privateKey,
                                      const UA_ByteString password,
                                      UA_ByteString *outDerKey);
```

`UA_CertificateUtils_*` 把证书字段访问与后端解耦：验证 SubjectAltName 中的 ApplicationUri、读取过期时间/主题名/SHA-1 指纹/RSA 密钥位数、解析 EKU 位标志（serverAuth、clientAuth、any、other）、比较证书与 CSR 公钥、检查密钥对匹配、检查证书是否为 CA，以及用密码解密 PEM 私钥为 DER。EKU 解析保留 `NONE` 表示扩展不存在、`ANY` 表示 anyExtendedKeyUsage、`OTHER` 表示含未分类用途，为上层规则区分“缺失”与“不允许”提供输入。

### 1.3 AcceptAll：记录告警后接受任意证书

原文件 `plugins/crypto/ua_certificategroup_none.c` L10-37：

```c
static UA_StatusCode
verifyCertificateAllowAll(UA_CertificateGroup *certGroup,
                          const UA_ByteString *certificate) {
    UA_LOG_WARNING(certGroup->logging, UA_LOGCATEGORY_APPLICATION,
                   "No certificate store configured. Accepting the certificate.");
    return UA_STATUSCODE_GOOD;
}

static void
clearVerifyAllowAll(UA_CertificateGroup *certGroup) {

}

void UA_CertificateGroup_AcceptAll(UA_CertificateGroup *certGroup) {
    /* Clear the structure, as it may have already been initialized. */
    UA_NodeId groupId = certGroup->certificateGroupId;
    if(certGroup->clear)
        certGroup->clear(certGroup);
    UA_NodeId_copy(&groupId, &certGroup->certificateGroupId);
    certGroup->verifyCertificate = verifyCertificateAllowAll;
    certGroup->clear = clearVerifyAllowAll;
    certGroup->getTrustList = NULL;
    certGroup->setTrustList = NULL;
    certGroup->addToTrustList = NULL;
    certGroup->removeFromTrustList = NULL;
    certGroup->getRejectedList = NULL;
    certGroup->getCertificateCrls = NULL;
}
```

`verifyCertificateAllowAll` 只输出一条“未配置证书存储，接受该证书”的告警并返回 GOOD；`UA_CertificateGroup_AcceptAll` 清空旧插件状态后仅设置验证回调与清理回调，其余信任列表/拒收列表/CRL 回调全部设为 NULL。该后端在默认配置中用于 `secureChannelPKI` 与 `sessionPKI` 的初始值，也用于客户端默认 `certificateVerification`，因此“默认接受所有证书”是 open62541 的兼容性默认行为，生产部署必须显式替换为内存或文件存储并载入信任锚。

### 1.4 无加密构建下的证书工具占位实现

原文件 `plugins/crypto/ua_certificategroup_none.c` L39-94：

```c
#ifndef UA_ENABLE_ENCRYPTION
UA_StatusCode
UA_CertificateUtils_verifyApplicationUri(const UA_ByteString *certificate,
                                         const UA_String *applicationURI) {
    return UA_STATUSCODE_GOOD;
}

UA_StatusCode
UA_CertificateUtils_getExpirationDate(UA_ByteString *certificate,
                                      UA_DateTime *expiryDateTime){
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_getSubjectName(UA_ByteString *certificate,
                                   UA_String *subjectName){
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_getThumbprint(UA_ByteString *certificate,
                                  UA_String *thumbprint){
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_getKeySize(UA_ByteString *certificate,
                               size_t *keySize) {
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_getExtendedKeyUsage(const UA_ByteString *certificate,
                                        UA_CertificateEku *extendedKeyUsage) {
    if(extendedKeyUsage)
        *extendedKeyUsage = UA_CERTIFICATEEKU_NONE;
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_comparePublicKeys(const UA_ByteString *certificate1,
                                      const UA_ByteString *certificate2) {
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_checkKeyPair(const UA_ByteString *certificate,
                                 const UA_ByteString *privateKey) {
    return UA_STATUSCODE_BADNOTSUPPORTED;
}

UA_StatusCode
UA_CertificateUtils_checkCA(const UA_ByteString *certificate) {
    return UA_STATUSCODE_BADNOTSUPPORTED;
}
#endif
```

当未启用任何加密后端时（`UA_ENABLE_ENCRYPTION` 未定义），`UA_CertificateUtils_*` 的函数被编译为占位：`verifyApplicationUri` 直接返回 GOOD，其余过期时间/主题名/指纹/密钥长度/公钥比较/密钥对/CA 检查返回 `BADNOTSUPPORTED`，EKU 查询把输出置为 NONE 后返回 `BADNOTSUPPORTED`。这说明无加密构建只能配合 None 策略与 AcceptAll 使用，无法在证书层提供任何实际约束；检测映射中若看到此类返回值应视为构建能力缺失而非证书内容错误。

## 2. 服务端统一证书校验入口

### 2.1 validateCertificate：ApplicationUri、clientAuth EKU 与 CertificateGroup 验证

原文件 `src/server/ua_server_utils.c` L465-564：

```c
UA_StatusCode
validateCertificate(UA_Server *server, UA_CertificateGroup *cg,
                    const UA_SecurityPolicy *securityPolicy,
                    UA_SecureChannel *channel, UA_Session *session,
                    const char *logPrefix,
                    const UA_ApplicationDescription *ad,
                    const UA_ByteString certificate) {
    /* Verify the ApplicationUri */
    UA_StatusCode res = UA_STATUSCODE_GOOD;
    if(ad) {
        res = UA_CertificateUtils_verifyApplicationUri(&certificate,
                                                       &ad->applicationUri);
        if(res != UA_STATUSCODE_GOOD) {
            if(server->config.allowAllCertificateUris <= UA_RULEHANDLING_WARN) {
                if(session) {
                    UA_LOG_ERROR_SESSION(server->config.logging, session,
                                         "%s: The client's ApplicationUri "
                                         "could not be verified against the "
                                         "ApplicationUri %S from the client's "
                                         "ApplicationDescription", logPrefix,
                                         ad->applicationUri);
                } else if(channel) {
                    UA_LOG_ERROR_CHANNEL(server->config.logging, channel,
                                         "%s: The client certificate's ApplicationUri "
                                         "could not be verified against the "
                                         "ApplicationUri %S from the client's "
                                         "ApplicationDescription", logPrefix,
                                         ad->applicationUri);
                } else {
                    UA_LOG_ERROR(server->config.logging, UA_LOGCATEGORY_SERVER,
                                 "%s: The server certificate's ApplicationUri "
                                 "could not be verified against the "
                                 "ApplicationUri %S from its "
                                 "ApplicationDescription", logPrefix,
                                 ad->applicationUri);
                }
            }
            if(server->config.allowAllCertificateUris <= UA_RULEHANDLING_ABORT) {
                if(res == UA_STATUSCODE_BADCERTIFICATEURIINVALID) {
                    return UA_STATUSCODE_BADCERTIFICATEURIINVALID;
                } else {
                    return UA_STATUSCODE_BADCERTIFICATEINVALID;
                }
            }
        }
    }

    /* The server receives client application and user certificates. RSA
     * application certificates require clientAuth. For ECC application and user
     * certificates the extension is optional, but restrictive values apply. */
    if(securityPolicy && securityPolicy->policyType != UA_SECURITYPOLICYTYPE_NONE) {
        UA_Boolean applicationCertificate =
            (cg == &server->config.secureChannelPKI);
        UA_Boolean ekuRequired = applicationCertificate &&
            securityPolicy->policyType == UA_SECURITYPOLICYTYPE_RSA;
        res = UA_CertificateUtils_checkExtendedKeyUsage(
            &certificate, UA_CERTIFICATEEKU_CLIENTAUTH, ekuRequired);
        if(res == UA_STATUSCODE_BADCERTIFICATEUSENOTALLOWED) {
            if(server->config.certificateEkuRule <= UA_RULEHANDLING_WARN) {
                UA_LOG_WARNING(server->config.logging, UA_LOGCATEGORY_SECURITYPOLICY,
                               "%s: The client certificate does not permit clientAuth",
                               logPrefix);
            }
            if(server->config.certificateEkuRule == UA_RULEHANDLING_ABORT)
                return res;
        } else if(res != UA_STATUSCODE_GOOD) {
            return res;
        }
    }

    if(!cg->verifyCertificate) {
        UA_LOG_ERROR(server->config.logging, UA_LOGCATEGORY_SERVER,
                     "%s: Could not validate the certificate "
                     "as the CertificateGroup is not configured", logPrefix);
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    /* Validate in the CertificateGroup */
    res = cg->verifyCertificate(cg, &certificate);
    if(res != UA_STATUSCODE_GOOD) {
        const char *descr = UA_StatusCode_name(res);
        if(session) {
            UA_LOG_ERROR_SESSION(server->config.logging, session,
                                 "%s: The client certificate failed the verification "
                                 "in the CertificateGroup with StatusCode %s",
                                 logPrefix, descr);
        } else if(channel) {
            UA_LOG_ERROR_CHANNEL(server->config.logging, channel,
                                 "%s: The client certificate failed the verification "
                                 "in the CertificateGroup with StatusCode %s",
                                 logPrefix, descr);
        } else {
            UA_LOG_ERROR(server->config.logging, UA_LOGCATEGORY_SERVER,
                         "%s: The client certificate failed the verification "
                         "in the CertificateGroup with StatusCode %s",
                         logPrefix, descr);
        }
    }
    return res;
}
```

`validateCertificate` 是服务端证书校验的统一入口。若提供 `ApplicationDescription`，先比对证书 SAN URI 与 `applicationUri`，并按 `allowAllCertificateUris` 的 WARN/ABORT 规则记录或返回 `BADCERTIFICATEURIINVALID`/`BADCERTIFICATEINVALID`；随后在非 None 策略下调用 `UA_CertificateUtils_checkExtendedKeyUsage` 检查 clientAuth：RSA 应用证书强制要求扩展存在，ECC 与用户证书可选但存在时必须允许 clientAuth，由 `certificateEkuRule` 决定放行、告警或返回 `BADCERTIFICATEUSENOTALLOWED`。最后检查 `CertificateGroup` 是否配置了 `verifyCertificate`，并调用插件完成链/信任/吊销验证，失败时日志包含具体 StatusCode，但返回给调用方的仍是插件给出的精确错误码（后续在 OPN/会话层可能再折叠）。

## 3. Filestore PKI 目录、信任列表与拒收落盘

### 3.1 PKI 目录布局与七个子目录创建

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L437-526：

```c
static UA_StatusCode
FileCertStore_setupStorePath(char *directory, char *rootDirectory,
                             size_t rootDirectorySize, UA_String *out,
                             const UA_Logger *logger) {
    char path[UA_PATH_MAX] = {0};
    int pathLen = mp_snprintf(path, UA_PATH_MAX, "%.*s%s",
                              (int)rootDirectorySize, rootDirectory, directory);
    if(pathLen < 0 || pathLen >= UA_PATH_MAX)
        return UA_STATUSCODE_BADINTERNALERROR;

    *out = UA_STRING_ALLOC(path);
    if(out->data == NULL)
        return UA_STATUSCODE_BADOUTOFMEMORY;

    if(mkpath(path, 0777) != 0) {
        UA_LOG_ERROR(logger, UA_LOGCATEGORY_APPLICATION,
                     "Could not create PKI directory %s (errno %i)", path, errno);
        return UA_STATUSCODE_BADINTERNALERROR;
    }
    return UA_STATUSCODE_GOOD;
}

static UA_StatusCode
FileCertStore_createPkiDirectory(UA_CertificateGroup *certGroup, const UA_String directory) {
    if(certGroup == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    if(!context)
        return UA_STATUSCODE_BADINTERNALERROR;

    char rootDirectory[UA_PATH_MAX] = {0};
    size_t rootDirectorySize = 0;

    if(directory.length <= 0 || directory.length >= UA_PATH_MAX)
        return UA_STATUSCODE_BADINTERNALERROR;

    memcpy(rootDirectory, directory.data, directory.length);
    rootDirectorySize = UA_strnlen(rootDirectory, UA_PATH_MAX);

    /* Add Certificate Group Id */
    UA_NodeId applCertGroup =
        UA_NODEID_NUMERIC(0, UA_NS0ID_SERVERCONFIGURATION_CERTIFICATEGROUPS_DEFAULTAPPLICATIONGROUP);
    UA_NodeId httpCertGroup =
        UA_NODEID_NUMERIC(0, UA_NS0ID_SERVERCONFIGURATION_CERTIFICATEGROUPS_DEFAULTHTTPSGROUP);
    UA_NodeId userTokenCertGroup =
        UA_NODEID_NUMERIC(0, UA_NS0ID_SERVERCONFIGURATION_CERTIFICATEGROUPS_DEFAULTUSERTOKENGROUP);

    if(UA_NodeId_equal(&certGroup->certificateGroupId, &applCertGroup)) {
        strncpy(&rootDirectory[rootDirectorySize], "/ApplCerts", UA_PATH_MAX - rootDirectorySize);
    } else if(UA_NodeId_equal(&certGroup->certificateGroupId, &httpCertGroup)) {
        strncpy(&rootDirectory[rootDirectorySize], "/HttpCerts", UA_PATH_MAX - rootDirectorySize);
    } else if(UA_NodeId_equal(&certGroup->certificateGroupId, &userTokenCertGroup)) {
        strncpy(&rootDirectory[rootDirectorySize], "/UserTokenCerts", UA_PATH_MAX - rootDirectorySize);
    } else {
        UA_String nodeIdStr;
        UA_String_init(&nodeIdStr);
        UA_NodeId_print(&certGroup->certificateGroupId, &nodeIdStr);
        strncpy(&rootDirectory[rootDirectorySize], (char *)nodeIdStr.data, UA_PATH_MAX - rootDirectorySize);
        UA_String_clear(&nodeIdStr);
    }
    rootDirectorySize = UA_strnlen(rootDirectory, UA_PATH_MAX);

    context->rootFolder = UA_STRING_ALLOC(rootDirectory);

    UA_StatusCode retval = UA_STATUSCODE_GOOD;
    retval |= FileCertStore_setupStorePath("/trusted/certs", rootDirectory,
                                           rootDirectorySize, &context->trustedCertFolder,
                                           certGroup->logging);
    retval |= FileCertStore_setupStorePath("/trusted/crl", rootDirectory,
                                           rootDirectorySize, &context->trustedCrlFolder,
                                           certGroup->logging);
    retval |= FileCertStore_setupStorePath("/issuer/certs", rootDirectory,
                                           rootDirectorySize, &context->issuerCertFolder,
                                           certGroup->logging);
    retval |= FileCertStore_setupStorePath("/issuer/crl", rootDirectory,
                                           rootDirectorySize, &context->issuerCrlFolder,
                                           certGroup->logging);
    retval |= FileCertStore_setupStorePath("/rejected/certs", rootDirectory,
                                           rootDirectorySize, &context->rejectedCertFolder,
                                           certGroup->logging);
    retval |= FileCertStore_setupStorePath("/own/certs", rootDirectory,
                                           rootDirectorySize, &context->ownCertFolder,
                                           certGroup->logging);
    retval |= FileCertStore_setupStorePath("/own/private", rootDirectory,
                                           rootDirectorySize, &context->ownKeyFolder,
                                           certGroup->logging);

    return retval;
}
```

`FileCertStore_createPkiDirectory` 根据 `certificateGroupId` 在根路径后追加 `ApplCerts`、`HttpCerts`、`UserTokenCerts` 或 NodeId 字符串，再创建 `trusted/certs`、`trusted/crl`、`issuer/certs`、`issuer/crl`、`rejected/certs`、`own/certs`、`own/private` 七个子目录（`mkpath` 递归创建，权限 0777）。该布局与文档给出的 `pki/ApplCerts/{issuer,own,rejected,trusted}` 一致，把信任锚、签发者中间证书、CRL、自身证书与私钥、被拒收证书分开存放，便于运维盘点与只读挂载控制。

### 3.2 读取与整体设置信任列表：先重载内存存储再落盘

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L565-597：

```c
static UA_StatusCode
FileCertStore_getTrustList(UA_CertificateGroup *certGroup, UA_TrustListDataType *trustList) {
    /* Check parameter */
    if(certGroup == NULL || trustList == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    /* It will only re-read the Cert store on the file system if there have been changes to files. */
    UA_StatusCode retval = reloadTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    return context->store->getTrustList(context->store, trustList);
}

static UA_StatusCode
FileCertStore_setTrustList(UA_CertificateGroup *certGroup, const UA_TrustListDataType *trustList) {
    /* Check parameter */
    if(certGroup == NULL || trustList == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    /* It will only re-read the Cert store on the file system if there have been changes to files. */
    UA_StatusCode retval = reloadTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    retval = context->store->setTrustList(context->store, trustList);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    return writeTrustStore(certGroup, trustList->specifiedLists);
}
```

`FileCertStore_getTrustList` 与 `FileCertStore_setTrustList` 都先调用 `reloadTrustStore` 同步磁盘变化，再委托内嵌的 `MemoryCertStore` 执行实际读写；整体设置时先更新内存中的信任列表，成功后再调用 `writeTrustStore` 把 `specifiedLists` 标记的各部分写回对应目录。这种“内存存储为逻辑核心、文件为持久层”的包装方式复用了 mbedTLS/OpenSSL 后端的证书解析与链验证逻辑，同时把磁盘目录作为对外可管理的 PKI 视图。

### 3.3 追加与移除信任列表并写回磁盘

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L599-635：

```c
static UA_StatusCode
FileCertStore_addToTrustList(UA_CertificateGroup *certGroup, const UA_TrustListDataType *trustList) {
    /* Check parameter */
    if(certGroup == NULL || trustList == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    /* It will only re-read the Cert store on the file system if there have been changes to files. */
    UA_StatusCode retval = reloadTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    retval = context->store->addToTrustList(context->store, trustList);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    return writeTrustStore(certGroup, trustList->specifiedLists);
}

static UA_StatusCode
FileCertStore_removeFromTrustList(UA_CertificateGroup *certGroup, const UA_TrustListDataType *trustList) {
    /* Check parameter */
    if(certGroup == NULL || trustList == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    /* It will only re-read the Cert store on the file system if there have been changes to files. */
    UA_StatusCode retval = reloadTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    retval = context->store->removeFromTrustList(context->store, trustList);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    return writeTrustStore(certGroup, trustList->specifiedLists);
}
```

`addToTrustList` 和 `removeFromTrustList` 同样先 `reloadTrustStore`，再调用内存存储的对应操作，成功后按 `trustList->specifiedLists` 写回磁盘。两步顺序保证文件变更不会绕过内存校验，但内存更新与文件写入并非事务：若 `writeTrustStore` 部分失败，内存状态可能已改变而磁盘只写入一部分，后续重载或异常退出时的状态需结合具体写盘实现评估；本页未逐行展开 `writeTrustStore`/`writeTrustList`。

### 3.4 拒收列表读取与验证失败后的证书落盘条件

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L637-693：

```c
static UA_StatusCode
FileCertStore_getRejectedList(UA_CertificateGroup *certGroup, UA_ByteString **rejectedList, size_t *rejectedListSize) {
    /* Check parameter */
    if(certGroup == NULL || rejectedList == NULL || rejectedListSize == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    return context->store->getRejectedList(context->store, rejectedList, rejectedListSize);
}

static UA_StatusCode
FileCertStore_getCertificateCrls(UA_CertificateGroup *certGroup, const UA_ByteString *certificate,
                                 const UA_Boolean isTrusted, UA_ByteString **crls,
                                 size_t *crlsSize) {
    /* Check parameter */
    if(certGroup == NULL || certificate == NULL || crls == NULL) {
        return UA_STATUSCODE_BADINTERNALERROR;
    }
    FileCertStore *context = (FileCertStore *)certGroup->context;
    /* It will only re-read the Cert store on the file system if there have been changes to files. */
    UA_StatusCode retval = reloadTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    return context->store->getCertificateCrls(context->store, certificate, isTrusted, crls, crlsSize);
}

static UA_StatusCode
FileCertStore_verifyCertificate(UA_CertificateGroup *certGroup, const UA_ByteString *certificate) {
    /* Check parameter */
    if(certGroup == NULL || certificate == NULL)
        return UA_STATUSCODE_BADINVALIDARGUMENT;

    FileCertStore *context = (FileCertStore *)certGroup->context;
    /* It will only re-read the Cert store on the file system if there have been changes to files. */
    UA_StatusCode retval = reloadTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD) {
        return retval;
    }

    retval = context->store->verifyCertificate(context->store, certificate);
    if(retval == UA_STATUSCODE_BADCERTIFICATEUNTRUSTED ||
       retval == UA_STATUSCODE_BADCERTIFICATEUSENOTALLOWED ||
       retval == UA_STATUSCODE_BADCERTIFICATEREVOCATIONUNKNOWN ||
       retval == UA_STATUSCODE_BADCERTIFICATEISSUERREVOCATIONUNKNOWN) {
        /* write rejectedList to filestore */
        UA_ByteString *rejectedList = NULL;
        size_t rejectedListSize = 0;
        const UA_String fileExtCert = UA_STRING_STATIC(".der");
        context->store->getRejectedList(context->store, &rejectedList, &rejectedListSize);
        writeTrustList(certGroup, rejectedList, rejectedListSize, context->rejectedCertFolder,
                       fileExtCert);
        UA_Array_delete(rejectedList, rejectedListSize, &UA_TYPES[UA_TYPES_BYTESTRING]);
    }

    return retval;
}
```

`FileCertStore_getRejectedList` 直接转发给内存存储；`FileCertStore_verifyCertificate` 先重载，再调用内嵌存储验证证书。只有在返回 `BADCERTIFICATEUNTRUSTED`、`BADCERTIFICATEUSENOTALLOWED`、`BADCERTIFICATEREVOCATIONUNKNOWN` 或 `BADCERTIFICATEISSUERREVOCATIONUNKNOWN` 时，才读取内存存储的拒收列表并以 `.der` 扩展名写入 `rejected/certs`；证书格式非法、签名错误、时间无效、已吊销等返回不会触发这次写盘。该条件集合意味着被拒收目录主要记录“链完整但信任/吊销状态不足或用途不符”的证书，而不是所有验证失败。

### 3.5 Filestore 构造：包装内存存储、Linux inotify 与初始加载

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L727-797：

```c
UA_StatusCode
UA_CertificateGroup_Filestore(UA_CertificateGroup *certGroup,
                              UA_NodeId *certificateGroupId,
                              const UA_String storePath,
                              const UA_Logger *logger,
                              const UA_KeyValueMap *params) {
    if(certGroup == NULL || certificateGroupId == NULL) {
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    UA_StatusCode retval = UA_STATUSCODE_GOOD;

    /* Clear if the plugin is already initialized */
    if(certGroup->clear)
        certGroup->clear(certGroup);

    UA_NodeId_copy(certificateGroupId, &certGroup->certificateGroupId);
    certGroup->logging = logger;

    certGroup->getTrustList = FileCertStore_getTrustList;
    certGroup->setTrustList = FileCertStore_setTrustList;
    certGroup->addToTrustList = FileCertStore_addToTrustList;
    certGroup->removeFromTrustList = FileCertStore_removeFromTrustList;
    certGroup->getRejectedList = FileCertStore_getRejectedList;
    certGroup->getCertificateCrls = FileCertStore_getCertificateCrls;
    certGroup->verifyCertificate = FileCertStore_verifyCertificate;
    certGroup->clear = FileCertStore_clear;

    /* Set PKI Store context data */
    FileCertStore *context = (FileCertStore *)UA_calloc(1, sizeof(FileCertStore));
    if(!context) {
        retval = UA_STATUSCODE_BADOUTOFMEMORY;
        goto cleanup;
    }
    certGroup->context = context;

    retval = FileCertStore_createPkiDirectory(certGroup, storePath);
    if(retval != UA_STATUSCODE_GOOD) {
        UA_LOG_ERROR(logger, UA_LOGCATEGORY_APPLICATION,
                     "Could not create the PKI directory structure");
        goto cleanup;
    }

    context->store = (UA_CertificateGroup*)UA_calloc(1, sizeof(UA_CertificateGroup));
    retval = UA_CertificateGroup_Memorystore(context->store, certificateGroupId, NULL, logger, params);
    if(retval != UA_STATUSCODE_GOOD) {
        UA_LOG_ERROR(logger, UA_LOGCATEGORY_APPLICATION,
                     "Could not initialize the PKI memory store");
        goto cleanup;
    }

#ifdef __linux__
    retval = FileCertStore_createInotifyEvent(certGroup);
    if(retval != UA_STATUSCODE_GOOD) {
        goto cleanup;
    }
#endif /* __linux__ */

    retval = reloadAndWriteTrustStore(certGroup);
    if(retval != UA_STATUSCODE_GOOD) {
        UA_LOG_ERROR(logger, UA_LOGCATEGORY_APPLICATION,
                     "Could not load the PKI trust store from the filestore");
        goto cleanup;
    }

    return UA_STATUSCODE_GOOD;

    cleanup:
        certGroup->clear(certGroup);
    return retval;
}
```

`UA_CertificateGroup_Filestore` 清空旧状态后绑定 Filestore 的八个回调，分配上下文并创建 PKI 目录，然后分配内嵌 `UA_CertificateGroup` 并以 `UA_CertificateGroup_Memorystore(..., NULL, params)` 初始化；在 Linux 上额外创建 inotify 监听（失败则清理），最后调用 `reloadAndWriteTrustStore` 从磁盘加载信任列表并回写规范化内容。内嵌存储使文件后端与纯内存后端共享验证语义，但目录创建、文件读写、`.der` 落盘与事件监听只在文件后端存在。

### 3.6 reloadTrustStore 的 Linux inotify 事件读取

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L313-325：

```c
static UA_StatusCode
reloadTrustStore(UA_CertificateGroup *certGroup) {
    if(certGroup == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

 #ifdef __linux__
    FileCertStore *context = (FileCertStore *)certGroup->context;

    char buffer[BUF_LEN];
    const ssize_t length = read(context->inotifyFd, buffer, BUF_LEN );
    if(length == -1 && errno != EAGAIN)
        return UA_STATUSCODE_BADINTERNALERROR;
#else
```

`reloadTrustStore` 在 Linux 下从 `inotifyFd` 非阻塞读取事件缓冲区：若读取返回 -1 且错误不是 EAGAIN，说明事件通道本身出错，返回 `BADINTERNALERROR`；读取长度为 0 或小于 0（无事件）时直接返回 GOOD，不触发重载。只有读到事件时才继续调用 `reloadAndWriteTrustStore`，因此它把磁盘变更检测收敛到“有事件才重载”，而不是每次验证都重新扫描目录。

### 3.7 非 Linux 平台的占位分支与总返回路径

原文件 `plugins/crypto/ua_certificategroup_filestore.c` L327-338：

```c
    const ssize_t length = 0;
#endif /* __linux__ */

    /* No events, which means no changes to the pki folder */
    /* If the nonblocking read() found no events to read, then
     * it returns -1 with errno set to EAGAIN. In that case,
     * we exit the loop. */
    if(length <= 0)
        return UA_STATUSCODE_GOOD;

    return reloadAndWriteTrustStore(certGroup);
}
```

紧接 `#else` 之后，非 Linux（包含 Windows 构建）分支把读取长度固定为 0，上游在此保留了一行未实现的变更检测说明；因此非 Linux 平台下 `reloadTrustStore` 永远走“无事件返回 GOOD”的路径，不会重新加载磁盘内容。这意味着文档声称的“文件后端自动感知 PKI 目录变化”在非 Linux 平台并不成立，外部更新信任列表后可能需要显式调用 set/add/remove 或重建配置才能生效。

## 4. mbedTLS 内存存储：CRL、拒收列表与证书链验证

### 4.1 CRL 匹配与按 CA 证书查找关联 CRL

原文件 `plugins/crypto/mbedtls/certificategroup.c` L131-200：

```c
static UA_StatusCode
mbedtlsCheckCrlMatch(mbedtls_x509_crt *cert, mbedtls_x509_crl *crl) {
    char certSubject[MBEDTLS_X509_MAX_DN_NAME_SIZE];
    char crlIssuer[MBEDTLS_X509_MAX_DN_NAME_SIZE];

    mbedtls_x509_dn_gets(certSubject, sizeof(certSubject), &cert->subject);
    mbedtls_x509_dn_gets(crlIssuer, sizeof(crlIssuer), &crl->issuer);

    if(strncmp(certSubject, crlIssuer, MBEDTLS_X509_MAX_DN_NAME_SIZE) == 0)
        return UA_STATUSCODE_GOOD;

    return UA_STATUSCODE_BADNOMATCH;
}

static UA_StatusCode
mbedtlsFindCrls(UA_CertificateGroup *certGroup, const UA_ByteString *certificate,
             const UA_ByteString *crlList, const size_t crlListSize,
             UA_ByteString **crls, size_t *crlsSize) {
    mbedtls_x509_crt cert;
    mbedtls_x509_crt_init(&cert);
    UA_StatusCode retval = UA_mbedTLS_LoadCertificate(certificate, &cert);
    if(retval != UA_STATUSCODE_GOOD) {
        UA_LOG_WARNING(certGroup->logging, UA_LOGCATEGORY_SECURITYPOLICY,
            "An error occurred while parsing the certificate.");
        return retval;
    }

    /* Check if the certificate is a CA certificate.
     * Only a CA certificate can have a CRL. */
    if(!mbedtlsCheckCA(&cert)) {
        UA_LOG_WARNING(certGroup->logging, UA_LOGCATEGORY_SECURITYPOLICY,
               "The certificate is not a CA certificate and therefore does not have a CRL.");
        mbedtls_x509_crt_free(&cert);
        return UA_STATUSCODE_GOOD;
    }

    UA_Boolean foundMatch = false;
    for(size_t i = 0; i < crlListSize; i++) {
        mbedtls_x509_crl crl;
        mbedtls_x509_crl_init(&crl);
        retval = UA_mbedTLS_LoadCrl(&crlList[i], &crl);
        if(retval != UA_STATUSCODE_GOOD) {
            UA_LOG_WARNING(certGroup->logging, UA_LOGCATEGORY_SECURITYPOLICY,
                "An error occurred while parsing the crl.");
            mbedtls_x509_crt_free(&cert);
            return retval;
        }

        retval = mbedtlsCheckCrlMatch(&cert, &crl);
        mbedtls_x509_crl_free(&crl);
        if(retval != UA_STATUSCODE_GOOD) {
            continue;
        }

        /* Continue the search, as a certificate may be associated with multiple CRLs. */
        foundMatch = true;
        retval = UA_Array_appendCopy((void **)crls, crlsSize, &crlList[i],
                                 &UA_TYPES[UA_TYPES_BYTESTRING]);
        if(retval != UA_STATUSCODE_GOOD) {
            mbedtls_x509_crt_free(&cert);
            return retval;
        }
    }
    mbedtls_x509_crt_free(&cert);

    if(!foundMatch)
        return UA_STATUSCODE_BADNOMATCH;

    return UA_STATUSCODE_GOOD;
}
```

`mbedtlsCheckCrlMatch` 把证书 subject 与 CRL issuer 格式化为 DN 字符串后比较前缀；`mbedtlsFindCrls` 先解析证书并确认其是 CA（非 CA 时返回 GOOD 但不返回 CRL），再遍历信任列表中的 CRL，逐个解析、匹配 DN 并追加所有匹配项（同一 CA 可关联多个 CRL）。该函数服务于 GetCertificateCrls 语义，与链验证中的吊销检查分离：前者按需返回相关 CRL 给调用方，后者在验证时使用已加载的 CRL 判断吊销。

### 4.2 拒收列表去重与超限时的整体清空

原文件 `plugins/crypto/mbedtls/certificategroup.c` L225-250：

```c
static UA_StatusCode
MemoryCertStore_addToRejectedList(UA_CertificateGroup *certGroup, const UA_ByteString *certificate) {
    /* Check parameter */
    if(certGroup == NULL || certificate == NULL) {
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    MemoryCertStore *context = (MemoryCertStore *)certGroup->context;

    /* check duplicate certificate */
    for(size_t i = 0; i < context->rejectedCertificatesSize; i++) {
        if(UA_ByteString_equal(certificate, &context->rejectedCertificates[i]))
            return UA_STATUSCODE_GOOD; /* certificate already exist */
    }

    /* Store rejected certificate */
    if(context->maxRejectedListSize == 0 || context->rejectedCertificatesSize < context->maxRejectedListSize) {
        return UA_Array_appendCopy((void**)&context->rejectedCertificates, &context->rejectedCertificatesSize,
                                   certificate, &UA_TYPES[UA_TYPES_BYTESTRING]);
    }
    UA_Array_delete(context->rejectedCertificates, context->rejectedCertificatesSize, &UA_TYPES[UA_TYPES_BYTESTRING]);
    context->rejectedCertificates = NULL;
    context->rejectedCertificatesSize = 0;
    return UA_Array_appendCopy((void**)&context->rejectedCertificates, &context->rejectedCertificatesSize,
                               certificate, &UA_TYPES[UA_TYPES_BYTESTRING]);
}
```

`MemoryCertStore_addToRejectedList` 先线性扫描已有拒收证书，重复则直接返回；未超过 `maxRejectedListSize`（或上限为 0 表示不限）时追加副本；一旦达到上限，它会删除全部已有拒收证书、重置列表，再只追加当前证书。因此超限行为不是丢弃最旧单条，而是“清空后只保留最新一条”，拒收列表的取证连续性会在此处丢失；这与默认配置中可能把上限设为 0（不限）的行为形成对照。

### 4.3 信任列表重载：解析可信/签发者证书与两类 CRL

原文件 `plugins/crypto/mbedtls/certificategroup.c` L279-332：

```c
static UA_StatusCode
reloadCertificates(UA_CertificateGroup *certGroup) {
    /* Check parameter */
    if(certGroup == NULL) {
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    MemoryCertStore *context = (MemoryCertStore *)certGroup->context;
    UA_ByteString data;
    UA_ByteString_init(&data);
    int err = 0;

    mbedtls_x509_crt_free(&context->trustedCertificates);
    mbedtls_x509_crt_init(&context->trustedCertificates);
    for(size_t i = 0; i < context->trustList.trustedCertificatesSize; ++i) {
        data = UA_mbedTLS_CopyDataFormatAware(&context->trustList.trustedCertificates[i]);
        err = mbedtls_x509_crt_parse(&context->trustedCertificates, data.data, data.length);
        UA_ByteString_clear(&data);
        if(err)
            return UA_STATUSCODE_BADINTERNALERROR;
    }

    mbedtls_x509_crt_free(&context->issuerCertificates);
    mbedtls_x509_crt_init(&context->issuerCertificates);
    for(size_t i = 0; i < context->trustList.issuerCertificatesSize; ++i) {
        data = UA_mbedTLS_CopyDataFormatAware(&context->trustList.issuerCertificates[i]);
        err = mbedtls_x509_crt_parse(&context->issuerCertificates, data.data, data.length);
        UA_ByteString_clear(&data);
        if(err)
            return UA_STATUSCODE_BADINTERNALERROR;
    }

    mbedtls_x509_crl_free(&context->trustedCrls);
    mbedtls_x509_crl_init(&context->trustedCrls);
    for(size_t i = 0; i < context->trustList.trustedCrlsSize; i++) {
        data = UA_mbedTLS_CopyDataFormatAware(&context->trustList.trustedCrls[i]);
        err = mbedtls_x509_crl_parse(&context->trustedCrls, data.data, data.length);
        UA_ByteString_clear(&data);
        if(err)
            return UA_STATUSCODE_BADINTERNALERROR;
    }

    mbedtls_x509_crl_free(&context->issuerCrls);
    mbedtls_x509_crl_init(&context->issuerCrls);
    for(size_t i = 0; i < context->trustList.issuerCrlsSize; i++) {
        data = UA_mbedTLS_CopyDataFormatAware(&context->trustList.issuerCrls[i]);
        err = mbedtls_x509_crl_parse(&context->issuerCrls, data.data, data.length);
        UA_ByteString_clear(&data);
        if(err)
            return UA_STATUSCODE_BADINTERNALERROR;
    }

    return UA_STATUSCODE_GOOD;
}
```

`reloadCertificates` 释放并重新初始化存储中的四类 mbedTLS 对象：可信证书、签发者证书、可信 CRL、签发者 CRL。每个条目先经 `UA_mbedTLS_CopyDataFormatAware` 处理（兼容 DER/PEM 或带格式副本），再交给对应的 `mbedtls_x509_crt_parse`/`mbedtls_x509_crl_parse`；任何条目解析失败都会使整个重载返回 `BADINTERNALERROR`，不会保留“部分加载”的成功状态。Memorystore 在构造时以及 `reloadRequired` 置位后执行该函数。

### 4.4 CA 判定、DN 比较与签发者候选遍历

原文件 `plugins/crypto/mbedtls/certificategroup.c` L343-410：

```c
static UA_Boolean
mbedtlsCheckCA(mbedtls_x509_crt *cert) {
    /* The Basic Constraints extension must be set and the cert acts as CA */
    if(!(cert->MBEDTLS_PRIVATE(ext_types) & MBEDTLS_X509_EXT_BASIC_CONSTRAINTS) ||
       !cert->MBEDTLS_PRIVATE(ca_istrue))
        return false;

    /* The Key Usage extension must be set to cert signing and CRL issuing */
    if(!(cert->MBEDTLS_PRIVATE(ext_types) & MBEDTLS_X509_EXT_KEY_USAGE) ||
       mbedtls_x509_crt_check_key_usage(cert, MBEDTLS_X509_KU_KEY_CERT_SIGN) != 0 ||
       mbedtls_x509_crt_check_key_usage(cert, MBEDTLS_X509_KU_CRL_SIGN) != 0)
        return false;

    return true;
}

static UA_Boolean
mbedtlsSameName(UA_String name, const mbedtls_x509_name *name2) {
    char buf[UA_MBEDTLS_MAX_DN_LENGTH];
    int len = mbedtls_x509_dn_gets(buf, UA_MBEDTLS_MAX_DN_LENGTH, name2);
    if(len < 0)
        return false;
    UA_String nameString = {(size_t)len, (UA_Byte*)buf};
    return UA_String_equal(&name, &nameString);
}

static UA_Boolean
mbedtlsSameBuf(mbedtls_x509_buf *a, mbedtls_x509_buf *b) {
    if(a->len != b->len)
        return false;
    return (memcmp(a->p, b->p, a->len) == 0);
}

/* Return the first matching issuer candidate AFTER prev.
 * This can return the cert itself if self-signed. */
static mbedtls_x509_crt *
mbedtlsFindNextIssuer(MemoryCertStore *ctx, mbedtls_x509_crt *stack,
                      mbedtls_x509_crt *cert, mbedtls_x509_crt *prev) {
    char inbuf[UA_MBEDTLS_MAX_DN_LENGTH];
    int nameLen = mbedtls_x509_dn_gets(inbuf, UA_MBEDTLS_MAX_DN_LENGTH, &cert->issuer);
    if(nameLen < 0)
        return NULL;
    UA_String issuerName = {(size_t)nameLen, (UA_Byte*)inbuf};
    do {
        for(mbedtls_x509_crt *i = stack; i; i = i->next) {
            if(prev) {
                if(prev == i)
                    prev = NULL; /* This was the last issuer we tried to verify */
                continue;
            }
            /* Compare issuer name and subject name.
             * Skip when the key does not match the signature. */
            if(mbedtlsSameName(issuerName, &i->subject) &&
               mbedtls_pk_can_do(&i->pk, cert->MBEDTLS_PRIVATE(sig_pk)))
                return i;
        }

        /* Switch from the stack that came with the cert to the issuer list and
         * then to the trust list. */
        if(stack == &ctx->trustedCertificates)
            stack = NULL;
        else if(stack == &ctx->issuerCertificates)
            stack = &ctx->trustedCertificates;
        else
            stack = &ctx->issuerCertificates;
    } while(stack);
    return NULL;
}
```

`mbedtlsCheckCA` 要求证书同时带 BasicConstraints 且 `ca_istrue` 为真，并带 KeyUsage 且允许 keyCertSign 与 cRLSign；`mbedtlsSameName` 用格式化后的 DN 字符串比较，`mbedtlsSameBuf` 比较原始缓冲区。`mbedtlsFindNextIssuer` 从待验证证书的 issuer DN 出发，在“随证书附带的链 → 签发者列表 → 信任列表”三个集合中依次查找 subject 匹配且公钥类型能验证签名的候选，并支持传入上一次候选以尝试下一条路径，为链回溯与多路径选择提供基础。

### 4.5 吊销检查与证书签名验证

原文件 `plugins/crypto/mbedtls/certificategroup.c` L412-474：

```c
static UA_StatusCode
mbedtlsCheckRevoked(UA_CertificateGroup *cg, MemoryCertStore *ctx, mbedtls_x509_crt *cert) {
    /* Parse the Issuer Name */
    char inbuf[UA_MBEDTLS_MAX_DN_LENGTH];
    int nameLen = mbedtls_x509_dn_gets(inbuf, UA_MBEDTLS_MAX_DN_LENGTH, &cert->issuer);
    if(nameLen < 0)
        return UA_STATUSCODE_BADINTERNALERROR;
    UA_String issuerName = {(size_t)nameLen, (UA_Byte*)inbuf};

    if(ctx->trustedCrls.raw.len == 0 && ctx->issuerCrls.raw.len == 0) {
        UA_LOG_WARNING(cg->logging, UA_LOGCATEGORY_SECURITYPOLICY,
                       "Zero revocation lists have been loaded. "
                       "This seems intentional - omitting the check.");
        return UA_STATUSCODE_GOOD;
    }

    /* Loop over the crl and match the Issuer Name */
    UA_StatusCode res = UA_STATUSCODE_BADCERTIFICATEREVOCATIONUNKNOWN;
    for(mbedtls_x509_crl *crl = &ctx->trustedCrls; crl; crl = crl->next) {
        /* Is the CRL for certificates from the cert issuer?
         * Is the serial number of the certificate contained in the CRL? */
        if(mbedtlsSameName(issuerName, &crl->issuer)) {
            if(mbedtls_x509_crt_is_revoked(cert, crl) != 0)
                return UA_STATUSCODE_BADCERTIFICATEREVOKED;
            res = UA_STATUSCODE_GOOD; /* There was at least one crl that did not revoke (so far) */
        }
    }

    /* Loop over the issuer crls separately */
    for(mbedtls_x509_crl *crl = &ctx->issuerCrls; crl; crl = crl->next) {
        if(mbedtlsSameName(issuerName, &crl->issuer)) {
            if(mbedtls_x509_crt_is_revoked(cert, crl) != 0)
                return UA_STATUSCODE_BADCERTIFICATEREVOKED;
            res = UA_STATUSCODE_GOOD;
        }
    }

    return res;
}

/* Verify that the public key of the issuer was used to sign the certificate */
static UA_Boolean
mbedtlsCheckSignature(const mbedtls_x509_crt *cert, mbedtls_x509_crt *issuer) {
    size_t hash_len;
    unsigned char hash[MBEDTLS_MD_MAX_SIZE];
    mbedtls_md_type_t md = cert->MBEDTLS_PRIVATE(sig_md);
#if !defined(MBEDTLS_USE_PSA_CRYPTO)
    const mbedtls_md_info_t *md_info = mbedtls_md_info_from_type(md);
    hash_len = mbedtls_md_get_size(md_info);
    if(mbedtls_md(md_info, cert->tbs.p, cert->tbs.len, hash) != 0)
        return false;
#else
    if(psa_hash_compute(mbedtls_md_psa_alg_from_type(md), cert->tbs.p,
                        cert->tbs.len, hash, sizeof(hash), &hash_len) != PSA_SUCCESS)
        return false;
#endif
    const mbedtls_x509_buf *sig = &cert->MBEDTLS_PRIVATE(sig);
    void *sig_opts = cert->MBEDTLS_PRIVATE(sig_opts);
    mbedtls_pk_type_t pktype = cert->MBEDTLS_PRIVATE(sig_pk);
    return (mbedtls_pk_verify_ext(pktype, sig_opts, &issuer->pk, md,
                                  hash, hash_len, sig->p, sig->len) == 0);
}

```

`mbedtlsCheckRevoked` 在没有加载任何 CRL（trustedCrls 与 issuerCrls 原始长度均为 0）时输出告警并直接返回 GOOD，即默认省略吊销检查；否则按 issuer DN 同时匹配可信 CRL 与签发者 CRL，命中被吊销序列号返回 `BADCERTIFICATEREVOKED`，存在匹配 CRL 但未吊销则返回 GOOD，否则返回 `BADCERTIFICATEREVOCATIONUNKNOWN`。`mbedtlsCheckSignature` 按证书声明的签名摘要算法计算 TBS 哈希，再用 issuer 公钥与签名参数调用 `mbedtls_pk_verify_ext`，失败即认为该候选签发者不成立。

### 4.6 递归链验证：CA 用途、自签名终点、吊销、环路与有效期

原文件 `plugins/crypto/mbedtls/certificategroup.c` L475-564：

```c
static UA_StatusCode
mbedtlsVerifyChain(UA_CertificateGroup *cg, MemoryCertStore *ctx, mbedtls_x509_crt *stack,
                   mbedtls_x509_crt **old_issuers, mbedtls_x509_crt *cert, int depth) {
    /* Maxiumum chain length */
    if(depth == UA_MBEDTLS_MAX_CHAIN_LENGTH)
        return UA_STATUSCODE_BADCERTIFICATECHAININCOMPLETE;


    /* Return the most specific error code. BADCERTIFICATECHAININCOMPLETE is
     * returned only if all possible chains are incomplete. */
    mbedtls_x509_crt *issuer = NULL;
    UA_StatusCode ret = UA_STATUSCODE_BADCERTIFICATECHAININCOMPLETE;
    while(ret != UA_STATUSCODE_GOOD) {
        /* Find the issuer. This can return the same certificate if it is
         * self-signed (subject == issuer). We come back here to try a different
         * "path" if a subsequent verification fails. */
        issuer = mbedtlsFindNextIssuer(ctx, stack, cert, issuer);
        if(!issuer)
            break;

        /* Verification Step: Certificate Usage
         * Can the issuer act as CA? Omit for self-signed leaf certificates. */
        if((depth > 0 || issuer != cert) && !mbedtlsCheckCA(issuer)) {
            ret = UA_STATUSCODE_BADCERTIFICATEISSUERUSENOTALLOWED;
            continue;
        }

        /* Verification Step: Signature */
        if(!mbedtlsCheckSignature(cert, issuer)) {
            ret = UA_STATUSCODE_BADCERTIFICATEINVALID;  /* Wrong issuer, try again */
            continue;
        }

        /* The certificate is self-signed. We have arrived at the top of the
         * chain. We check whether the certificate is trusted below. This is the
         * only place where we return UA_STATUSCODE_BADCERTIFICATEUNTRUSTED.
         * This signals that the chain is complete (but can be still
         * untrusted).
         *
         * Break here as we have reached the end of the chain. Omit the
         * Revocation Check for self-signed certificates. */
        if(issuer == cert || mbedtlsSameBuf(&cert->tbs, &issuer->tbs)) {
            ret = UA_STATUSCODE_BADCERTIFICATEUNTRUSTED;
            break;
        }

        /* Verification Step: Revocation Check */
        ret = mbedtlsCheckRevoked(cg, ctx, cert);
        if(depth > 0) {
            if(ret == UA_STATUSCODE_BADCERTIFICATEREVOKED)
                ret = UA_STATUSCODE_BADCERTIFICATEISSUERREVOKED;
            if(ret == UA_STATUSCODE_BADCERTIFICATEREVOCATIONUNKNOWN)
                ret = UA_STATUSCODE_BADCERTIFICATEISSUERREVOCATIONUNKNOWN;
        }
        if(ret != UA_STATUSCODE_GOOD)
            continue;

        /* Detect (endless) loops of issuers */
        for(int i = 0; i < depth; i++) {
            if(old_issuers[i] == issuer)
                return UA_STATUSCODE_BADCERTIFICATECHAININCOMPLETE;
        }
        old_issuers[depth] = issuer;

        /* We have found the issuer certificate used for the signature. Recurse
         * to the next certificate in the chain (verify the current issuer). */
        ret = mbedtlsVerifyChain(cg, ctx, stack, old_issuers, issuer, depth + 1);
    }

    /* The chain is complete, but we haven't yet identified a trusted
     * certificate "on the way down". Can we trust this certificate? */
    if(ret == UA_STATUSCODE_BADCERTIFICATEUNTRUSTED) {
        for(mbedtls_x509_crt *t = &ctx->trustedCertificates; t; t = t->next) {
            if(mbedtlsSameBuf(&cert->tbs, &t->tbs)) {
                ret = UA_STATUSCODE_GOOD;
                break;
            }
        }
    }

    if(ret == UA_STATUSCODE_GOOD) {
        /* Verification Step: Validity Period */
        if(mbedtls_x509_time_is_future(&cert->valid_from) ||
        mbedtls_x509_time_is_past(&cert->valid_to))
            return (depth == 0) ? UA_STATUSCODE_BADCERTIFICATETIMEINVALID :
                UA_STATUSCODE_BADCERTIFICATEISSUERTIMEINVALID;
    }

    return ret;
}
```

`mbedtlsVerifyChain` 限制最大链长 10；循环尝试不同签发者候选：检查签发者 CA 资格（自签发叶证书跳过）、验证签名（失败则换候选继续）、遇到自签/相同 TBS 的证书视为链顶并返回“链完整但未信任”的标记、对非顶端证书执行吊销检查并把深度大于 0 的吊销错误映射为 issuer 级错误、检测签发者环路后递归验证上一层。返回未信任标记时再在可信证书列表中按 TBS 精确比对，命中才转为 GOOD；成功后检查有效期：叶证书返回 `BADCERTIFICATETIMEINVALID`，上层证书返回 `BADCERTIFICATEISSUERTIMEINVALID`。该实现不直接调用 mbedTLS 的 `x509_crt_verify`，而是按 Part 6 6.1.3 步骤自行组织错误码优先级。

### 4.7 verifyCertificate：解析整链、拒绝 CA 作叶证书并记录拒收

原文件 `plugins/crypto/mbedtls/certificategroup.c` L568-632：

```c
static UA_StatusCode
verifyCertificate(UA_CertificateGroup *certGroup, const UA_ByteString *certificate) {
    /* Check parameter */
    if (certGroup == NULL || certGroup->context == NULL) {
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    MemoryCertStore *context = (MemoryCertStore *)certGroup->context;
    if(context->reloadRequired) {
        UA_StatusCode retval = reloadCertificates(certGroup);
        if(retval != UA_STATUSCODE_GOOD) {
            return retval;
        }
        context->reloadRequired = false;
    }

    /* Verification Step: Certificate Structure
     * This parses the entire certificate chain contained in the bytestring. */
    mbedtls_x509_crt cert;
    mbedtls_x509_crt_init(&cert);
    int mbedErr = mbedtls_x509_crt_parse(&cert, certificate->data,
                                         certificate->length);
    if(mbedErr)
        return UA_STATUSCODE_BADCERTIFICATEINVALID;

    /* Verification Step: Certificate Usage
     * Check whether the certificate is a User certificate or a CA certificate.
     * Refer the test case CTT/Security/Security Certificate Validation/029.js
     * for more details. */
    if(mbedtlsCheckCA(&cert)) {
        mbedtls_x509_crt_free(&cert);
        return UA_STATUSCODE_BADCERTIFICATEUSENOTALLOWED;
    }

    /* These steps are performed outside of this method.
     * Because we need the server or client context.
     * - Security Policy
     * - Host Name
     * - URI */

    /* Verification Step: Build Certificate Chain
     * We perform the checks for each certificate inside. */
    mbedtls_x509_crt *old_issuers[UA_MBEDTLS_MAX_CHAIN_LENGTH];
    UA_StatusCode ret = mbedtlsVerifyChain(certGroup, context, &cert, old_issuers, &cert, 0);
    mbedtls_x509_crt_free(&cert);
    return ret;
}

static UA_StatusCode
MemoryCertStore_verifyCertificate(UA_CertificateGroup *certGroup,
                                  const UA_ByteString *certificate) {
    /* Check parameter */
    if(certGroup == NULL || certificate == NULL) {
        return UA_STATUSCODE_BADINVALIDARGUMENT;
    }

    UA_StatusCode retval = verifyCertificate(certGroup, certificate);
    if(retval != UA_STATUSCODE_GOOD) {
        if(MemoryCertStore_addToRejectedList(certGroup, certificate) != UA_STATUSCODE_GOOD) {
            UA_LOG_WARNING(certGroup->logging, UA_LOGCATEGORY_SECURITYPOLICY,
                           "Could not append certificate to rejected list");
        }
    }
    return retval;
}
```

`verifyCertificate` 在需要时先重载证书，再用 `mbedtls_x509_crt_parse` 解析传入字节串（可含整条链）；若叶子证书本身是 CA，直接返回 `BADCERTIFICATEUSENOTALLOWED`。注释明确列出由上层完成的步骤：安全策略、主机名、URI；本函数只负责结构、用途、链构建与内部各步检查。`MemoryCertStore_verifyCertificate` 在验证失败时调用 `addToRejectedList` 记录整段输入（失败仅告警），这是 Filestore 与默认服务端配置观察失败证书的共同来源。

### 4.8 Memorystore 构造：默认上限、参数覆盖与初始加载

原文件 `plugins/crypto/mbedtls/certificategroup.c` L634-695：

```c
UA_StatusCode
UA_CertificateGroup_Memorystore(UA_CertificateGroup *certGroup,
                                UA_NodeId *certificateGroupId,
                                const UA_TrustListDataType *trustList,
                                const UA_Logger *logger,
                                const UA_KeyValueMap *params) {

    if(certGroup == NULL || certificateGroupId == NULL) {
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    UA_StatusCode retval = UA_STATUSCODE_GOOD;

    /* Clear if the plugin is already initialized */
    if(certGroup->clear)
        certGroup->clear(certGroup);

    UA_NodeId_copy(certificateGroupId, &certGroup->certificateGroupId);
    certGroup->logging = logger;

    certGroup->getTrustList = MemoryCertStore_getTrustList;
    certGroup->setTrustList = MemoryCertStore_setTrustList;
    certGroup->addToTrustList = MemoryCertStore_addToTrustList;
    certGroup->removeFromTrustList = MemoryCertStore_removeFromTrustList;
    certGroup->getRejectedList = MemoryCertStore_getRejectedList;
    certGroup->getCertificateCrls = MemoryCertStore_getCertificateCrls;
    certGroup->verifyCertificate = MemoryCertStore_verifyCertificate;
    certGroup->clear = MemoryCertStore_clear;

    /* Set PKI Store context data */
    MemoryCertStore *context = (MemoryCertStore *)UA_calloc(1, sizeof(MemoryCertStore));
    if(!context) {
        retval = UA_STATUSCODE_BADOUTOFMEMORY;
        goto cleanup;
    }
    certGroup->context = context;
    /* Default values */
    context->maxTrustListSize = 65535;
    context->maxRejectedListSize = 100;

    if(params) {
        const UA_UInt32 *maxTrustListSize = (const UA_UInt32*)
        UA_KeyValueMap_getScalar(params, MemoryCertStoreParameters[MEMORYCERTSTORE_PARAMINDEX_MAXTRUSTLISTSIZE].name,
                                 &UA_TYPES[UA_TYPES_UINT32]);

        const UA_UInt32 *maxRejectedListSize = (const UA_UInt32*)
        UA_KeyValueMap_getScalar(params, MemoryCertStoreParameters[MEMORYCERTSTORE_PARAMINDEX_MAXREJECTEDLISTSIZE].name,
                                 &UA_TYPES[UA_TYPES_UINT32]);

        if(maxTrustListSize) {
            context->maxTrustListSize = *maxTrustListSize;
        }

        if(maxRejectedListSize) {
            context->maxRejectedListSize = *maxRejectedListSize;
        }
    }

    UA_TrustListDataType_add(trustList, &context->trustList);
    reloadCertificates(certGroup);

    return UA_STATUSCODE_GOOD;
```

`UA_CertificateGroup_Memorystore` 清空旧插件并绑定八个回调，分配上下文后先设置默认值 `maxTrustListSize=65535`、`maxRejectedListSize=100`，若传入 `params` 则读取 `max-trust-listsize` 与 `max-rejected-listsize` 覆盖。随后把初始信任列表合并进上下文并调用 `reloadCertificates`。需要注意：`UA_ServerConfig_setDefaultWithSecurityPolicies` 传入的参数直接取 `conf->maxTrustListSize` 与 `conf->maxRejectedListSize`（`setDefaultConfig` 中初始化为 0），因此该默认路径会把上限覆盖为 0（按服务端头文件注释为不限），而不是保留 65535/100；这与随仓库文档的“默认 64 KiB/100”存在差异，属于静态阅读发现的文档-代码不一致。

### 4.9 ApplicationUri 校验：从 SAN URI 项精确比较

原文件 `plugins/crypto/mbedtls/certificategroup.c` L781-820：

```c
UA_StatusCode
UA_CertificateUtils_verifyApplicationUri(const UA_ByteString *certificate,
                                         const UA_String *applicationURI) {
    /* Parse the certificate */
    mbedtls_x509_crt remoteCertificate;
    mbedtls_x509_crt_init(&remoteCertificate);

    UA_StatusCode retval = UA_mbedTLS_LoadCertificate(certificate, &remoteCertificate);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

#if MBEDTLS_VERSION_NUMBER >= 0x03040000
    /* Get the Subject Alternative Name and compare */
    mbedtls_x509_subject_alternative_name san;
    mbedtls_x509_sequence *cur = &remoteCertificate.subject_alt_names;
    retval = UA_STATUSCODE_BADCERTIFICATEURIINVALID;
    for(; cur; cur = cur->next) {
        int res = mbedtls_x509_parse_subject_alt_name(&cur->buf, &san);
        if(res != 0)
            continue;
        if(san.type != MBEDTLS_X509_SAN_UNIFORM_RESOURCE_IDENTIFIER) {
            mbedtls_x509_free_subject_alt_name(&san);
            continue;
        }

        UA_String uri = {san.san.unstructured_name.len, san.san.unstructured_name.p};
        UA_Boolean found = UA_String_equal(&uri, applicationURI);
        mbedtls_x509_free_subject_alt_name(&san);
        if(found) {
            retval = UA_STATUSCODE_GOOD;
            break;
        }
    }
#else
    retval = verifySanUri(&remoteCertificate.v3_ext, applicationURI);
#endif

    mbedtls_x509_crt_free(&remoteCertificate);
    return retval;
}
```

`UA_CertificateUtils_verifyApplicationUri` 解析证书后遍历 Subject Alternative Name 序列：在 mbedTLS 3.4 及以上直接解析每项 SAN，只处理类型为 URI 的条目并与传入的 ApplicationUri 做精确字符串比较，命中返回 GOOD，否则返回 `BADCERTIFICATEURIINVALID`；较低版本回退到自行解析 v3 扩展 DER 的 `verifySanUri`。该检查要求应用证书的 SAN 中至少存在一个与 `ApplicationDescription.applicationUri` 完全一致的 URI，且由上层 `allowAllCertificateUris` 决定该错误是告警放行还是拒绝。

### 4.10 RSA 密钥位数与 EKU 位集合解析

原文件 `plugins/crypto/mbedtls/certificategroup.c` L912-968：

```c
UA_StatusCode
UA_CertificateUtils_getKeySize(UA_ByteString *certificate,
                               size_t *keySize){
    mbedtls_x509_crt publicKey;
    mbedtls_x509_crt_init(&publicKey);

    UA_StatusCode retval = UA_mbedTLS_LoadCertificate(certificate, &publicKey);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    if(!mbedtls_pk_can_do(&publicKey.pk, MBEDTLS_PK_RSA)) {
        mbedtls_x509_crt_free(&publicKey);
        return UA_STATUSCODE_BADINTERNALERROR;
    }

    mbedtls_rsa_context *rsa = mbedtls_pk_rsa(publicKey.pk);

#if MBEDTLS_VERSION_NUMBER >= 0x02060000 && MBEDTLS_VERSION_NUMBER < 0x03000000
    *keySize = rsa->len * 8;
#else
    *keySize = mbedtls_rsa_get_len(rsa) * 8;
#endif
    mbedtls_x509_crt_free(&publicKey);

    return UA_STATUSCODE_GOOD;
}

UA_StatusCode
UA_CertificateUtils_getExtendedKeyUsage(const UA_ByteString *certificate,
                                        UA_CertificateEku *extendedKeyUsage) {
    if(!certificate || !extendedKeyUsage)
        return UA_STATUSCODE_BADINVALIDARGUMENT;

    *extendedKeyUsage = UA_CERTIFICATEEKU_NONE;
    mbedtls_x509_crt cert;
    mbedtls_x509_crt_init(&cert);
    UA_StatusCode retval = UA_mbedTLS_LoadCertificate(certificate, &cert);
    if(retval != UA_STATUSCODE_GOOD)
        return retval;

    for(mbedtls_x509_sequence *eku = &cert.ext_key_usage;
        eku && eku->buf.p; eku = eku->next) {
        UA_CertificateEku purpose = UA_CERTIFICATEEKU_OTHER;
        if(MBEDTLS_OID_CMP(MBEDTLS_OID_SERVER_AUTH, &eku->buf) == 0)
            purpose = UA_CERTIFICATEEKU_SERVERAUTH;
        else if(MBEDTLS_OID_CMP(MBEDTLS_OID_CLIENT_AUTH, &eku->buf) == 0)
            purpose = UA_CERTIFICATEEKU_CLIENTAUTH;
        else if(MBEDTLS_OID_CMP(MBEDTLS_OID_ANY_EXTENDED_KEY_USAGE,
                                &eku->buf) == 0)
            purpose = UA_CERTIFICATEEKU_ANY;
        *extendedKeyUsage = (UA_CertificateEku)(*extendedKeyUsage | purpose);
    }

    mbedtls_x509_crt_free(&cert);
    return UA_STATUSCODE_GOOD;
}

```

`UA_CertificateUtils_getKeySize` 解析证书并要求公钥可作 RSA，返回 `rsa->len * 8` 位（不足 3.0 与 3.x API 分支不同），非 RSA 密钥返回内部错误；`UA_CertificateUtils_getExtendedKeyUsage` 遍历 `ext_key_usage` 序列，把 serverAuth、clientAuth、anyExtendedKeyUsage 映射为对应位，其余 OID 归入 `OTHER`，结果按位或累计；无扩展时返回 GOOD 且输出为 NONE。上层 `validateCertificate` 正是根据该输出与 `ekuRequired`（RSA 应用证书强制）决定是否拒绝。

### 4.11 密钥对匹配检查与 CA 判定工具

原文件 `plugins/crypto/mbedtls/certificategroup.c` L1066-1123：

```c
UA_StatusCode
UA_CertificateUtils_checkKeyPair(const UA_ByteString *certificate,
                                 const UA_ByteString *privateKey) {
    mbedtls_x509_crt cert;
    mbedtls_pk_context pk;

    mbedtls_x509_crt_init(&cert);
    mbedtls_pk_init(&pk);

    UA_StatusCode retval = UA_mbedTLS_LoadCertificate(certificate, &cert);
    if(retval != UA_STATUSCODE_GOOD)
        goto cleanup;

    retval = (UA_mbedTLS_LoadPrivateKey(privateKey, &pk, NULL)? UA_STATUSCODE_BADSECURITYCHECKSFAILED : UA_STATUSCODE_GOOD);
    if(retval != UA_STATUSCODE_GOOD)
        goto cleanup;

    /* Verify the private key matches the public key in the certificate */
    if(!mbedtls_pk_can_do(&pk, mbedtls_pk_get_type(&cert.pk))) {
        retval = UA_STATUSCODE_BADSECURITYCHECKSFAILED;
        goto cleanup;
    }

    /* Check if the public key from the certificate matches the private key */
#if MBEDTLS_VERSION_NUMBER >= 0x02060000 && MBEDTLS_VERSION_NUMBER < 0x03000000
    if(mbedtls_pk_check_pair(&cert.pk, &pk) != 0) {
        retval = UA_STATUSCODE_BADSECURITYCHECKSFAILED;
    }
#else
    if(mbedtls_pk_check_pair(&cert.pk, &pk, mbedtls_entropy_func, NULL) != 0) {
        retval = UA_STATUSCODE_BADSECURITYCHECKSFAILED;
    }
#endif

cleanup:
    mbedtls_pk_free(&pk);
    mbedtls_x509_crt_free(&cert);

    return retval;
}

UA_StatusCode
UA_CertificateUtils_checkCA(const UA_ByteString *certificate) {
    mbedtls_x509_crt cert;
    mbedtls_x509_crt_init(&cert);

    UA_StatusCode retval = UA_mbedTLS_LoadCertificate(certificate, &cert);
    if(retval != UA_STATUSCODE_GOOD)
        goto cleanup;

    retval = mbedtlsCheckCA(&cert) ? UA_STATUSCODE_GOOD : UA_STATUSCODE_BADNOMATCH;

cleanup:
    mbedtls_x509_crt_free(&cert);

    return retval;
}

```

`UA_CertificateUtils_checkKeyPair` 分别解析证书与私钥，先确认私钥算法类型能完成证书公钥算法，再调用 `mbedtls_pk_check_pair`（mbedTLS 3.x 需传熵源回调）确认公私钥匹配，任何失败折叠为 `BADSECURITYCHECKSFAILED`；`UA_CertificateUtils_checkCA` 解析证书并调用前文的 `mbedtlsCheckCA`，是 CA 返回 GOOD，否则返回 `BADNOMATCH`。两者常用于配置加载或更新证书时确认本地密钥材料与证书一致，避免服务端持有不匹配私钥却在握手阶段才失败。

## 5. OpenSSL 对等实现与默认信任列表装配

### 5.1 OpenSSL 递归链验证：相同步骤与具体错误码

原文件 `plugins/crypto/openssl/certificategroup.c` L513-604：

```c
static UA_StatusCode
openSSL_verifyChain(UA_CertificateGroup *cg, MemoryCertStore *ctx, STACK_OF(X509) *stack,
                    X509 **old_issuers, X509 *cert, int depth) {
    /* Maxiumum chain length */
    if(depth == UA_OPENSSL_MAX_CHAIN_LENGTH)
        return UA_STATUSCODE_BADCERTIFICATECHAININCOMPLETE;

    /* Return the most specific error code. BADCERTIFICATECHAININCOMPLETE is
     * returned only if all possible chains are incomplete. */
    X509 *issuer = NULL;
    UA_StatusCode ret = UA_STATUSCODE_BADCERTIFICATECHAININCOMPLETE;
    while(ret != UA_STATUSCODE_GOOD) {
        /* Find the issuer. We jump back here to find a different path if a
         * subsequent check fails. */
        issuer = openSSLFindNextIssuer(ctx, stack, cert, issuer);
        if(!issuer)
            break;

        /* Verification Step: Certificate Usage
         * Can the issuer act as CA? Omit for self-signed leaf certificates. */
        if((depth > 0 || issuer != cert) && !openSSLCheckCA(issuer)) {
            ret = UA_STATUSCODE_BADCERTIFICATEISSUERUSENOTALLOWED;
            continue;
        }

        /* Verification Step: Signature */
        int opensslRet = X509_verify(cert, X509_get0_pubkey(issuer));
        if(opensslRet == -1) {
            return UA_STATUSCODE_BADCERTIFICATEINVALID; /* Ill-formed signature */
        } else if(opensslRet == 0) {
            ret = UA_STATUSCODE_BADCERTIFICATEINVALID;  /* Wrong issuer, try again */
            continue;
        }

        /* The certificate is self-signed. We have arrived at the top of the
         * chain. We check whether the certificate is trusted below. This is the
         * only place where we return UA_STATUSCODE_BADCERTIFICATEUNTRUSTED.
         * This signals that the chain is complete (but can be still
         * untrusted).
         *
         * Break here as we have reached the end of the chain. Omit the
         * Revocation Check for self-signed certificates. */
        if(cert == issuer || X509_cmp(cert, issuer) == 0) {
            ret = UA_STATUSCODE_BADCERTIFICATEUNTRUSTED;
            break;
        }

        /* Verification Step: Revocation Check */
        ret = openSSLCheckRevoked(cg, ctx, cert);
        if(depth > 0) {
            if(ret == UA_STATUSCODE_BADCERTIFICATEREVOKED)
                ret = UA_STATUSCODE_BADCERTIFICATEISSUERREVOKED;
            if(ret == UA_STATUSCODE_BADCERTIFICATEREVOCATIONUNKNOWN)
                ret = UA_STATUSCODE_BADCERTIFICATEISSUERREVOCATIONUNKNOWN;
        }
        if(ret != UA_STATUSCODE_GOOD)
            continue;

        /* Detect (endless) loops of issuers. The last one can be skipped by the
         * check for self-signed just before. */
        for(int i = 0; i < depth; i++) {
            if(old_issuers[i] == issuer)
                return UA_STATUSCODE_BADCERTIFICATECHAININCOMPLETE;
        }
        old_issuers[depth] = issuer;

        /* We have found the issuer certificate used for the signature. Recurse
         * to the next certificate in the chain (verify the current issuer). */
        ret = openSSL_verifyChain(cg, ctx, stack, old_issuers, issuer, depth + 1);
    }

    /* Is the certificate in the trust list? If yes, then we are done. */
    if(ret == UA_STATUSCODE_BADCERTIFICATEUNTRUSTED) {
        for(int i = 0; i < sk_X509_num(ctx->trustedCertificates); i++) {
            if(X509_cmp(cert, sk_X509_value(ctx->trustedCertificates, i)) == 0) {
                ret = UA_STATUSCODE_GOOD;
                break;
            }
        }
    }

    if (ret == UA_STATUSCODE_GOOD) {
        /* Verification Step: Validity Period */
        ASN1_TIME *notBefore = X509_get_notBefore(cert);
        ASN1_TIME *notAfter = X509_get_notAfter(cert);
        if(X509_cmp_current_time(notBefore) != -1 || X509_cmp_current_time(notAfter) != 1)
            return (depth == 0) ? UA_STATUSCODE_BADCERTIFICATETIMEINVALID :
                UA_STATUSCODE_BADCERTIFICATEISSUERTIMEINVALID;
    }

    return ret;
}
```

`openSSL_verifyChain` 与 mbedTLS 版本结构对称：最大链长由 `UA_OPENSSL_MAX_CHAIN_LENGTH` 限制；按 issuer DN 在证书链、签发者列表、信任列表间寻找候选；对非自签层级检查 CA 用途，用 `X509_verify` 验证签名（返回 -1 视为签名格式损坏直接报 `BADCERTIFICATEINVALID`，返回 0 则换候选），自签/相同证书视为链顶并标记未信任，非顶端执行吊销检查并映射为 issuer 级错误，检测环路后递归。信任锚通过与 `trustedCertificates` 栈逐项 `X509_cmp` 比较确认，成功后检查 `notBefore`/`notAfter` 并区分叶证书与签发者时间错误。

### 5.2 OpenSSL verifyCertificate：加载证书栈与拒绝 CA 作叶证书

原文件 `plugins/crypto/openssl/certificategroup.c` L608-652：

```c
static UA_StatusCode
verifyCertificate(UA_CertificateGroup *certGroup, const UA_ByteString *certificate) {
    /* Check parameter */
    if(certGroup == NULL || certGroup->context == NULL)
        return UA_STATUSCODE_BADINTERNALERROR;

    UA_StatusCode ret = UA_STATUSCODE_GOOD;
    MemoryCertStore *context = (MemoryCertStore *)certGroup->context;
    if(context->reloadRequired) {
        ret = reloadCertificates(certGroup);
        if(ret != UA_STATUSCODE_GOOD)
            return ret;
        context->reloadRequired = false;
    }

    /* Verification Step: Certificate Structure */
    STACK_OF(X509) *stack = openSSLLoadCertificateStack(*certificate);
    if(!stack || sk_X509_num(stack) < 1) {
        sk_X509_pop_free(stack, X509_free);
        return UA_STATUSCODE_BADCERTIFICATEINVALID;
    }

    /* Verification Step: Certificate Usage
     * Check whether the certificate is a User certificate or a CA certificate.
     * Refer the test case CTT/Security/Security Certificate Validation/029.js
     * for more details. */
    X509 *leaf = sk_X509_value(stack, 0);
    if(openSSLCheckCA(leaf)) {
        sk_X509_pop_free(stack, X509_free);
        return UA_STATUSCODE_BADCERTIFICATEUSENOTALLOWED;
    }

    /* These steps are performed outside of this method.
     * Because we need the server or client context.
     * - Security Policy
     * - Host Name
     * - URI */

    /* Verification Step: Build Certificate Chain
     * We perform the checks for each certificate inside. */
    X509 *old_issuers[UA_OPENSSL_MAX_CHAIN_LENGTH];
    ret = openSSL_verifyChain(certGroup, context, stack, old_issuers, leaf, 0);
    sk_X509_pop_free(stack, X509_free);
    return ret;
}
```

`verifyCertificate` 在需要时重载证书列表，调用 `openSSLLoadCertificateStack` 解析传入的证书栈（至少包含一张证书），检查栈顶叶子证书不是 CA（否则返回 `BADCERTIFICATEUSENOTALLOWED`），随后以 `openSSL_verifyChain` 从深度 0 开始验证并释放证书栈。其注释同样说明安全策略、主机名与 URI 检查由调用方完成，链验证本身只覆盖结构、用途、签发者、签名、吊销、信任锚与有效期。

### 5.3 默认安全配置：用传入信任列表初始化两个 Memorystore

原文件 `plugins/ua_config_default.c` L1384-1456：

```c
    if(trustListSize > 0) {
        UA_TrustListDataType list;
        UA_TrustListDataType_init(&list);
        list.specifiedLists |= UA_TRUSTLISTMASKS_TRUSTEDCERTIFICATES;
        retval = UA_Array_copy(trustList, trustListSize,
                               (void**)&list.trustedCertificates,
                               &UA_TYPES[UA_TYPES_BYTESTRING]);
        if(retval != UA_STATUSCODE_GOOD)
            return retval;
        list.trustedCertificatesSize = trustListSize;

        if(issuerListSize > 0) {
            list.specifiedLists |= UA_TRUSTLISTMASKS_ISSUERCERTIFICATES;
            retval = UA_Array_copy(issuerList, issuerListSize,
                                   (void**)&list.issuerCertificates,
                                   &UA_TYPES[UA_TYPES_BYTESTRING]);
            if(retval != UA_STATUSCODE_GOOD) {
                UA_TrustListDataType_clear(&list);
                return retval;
            }
            list.issuerCertificatesSize = issuerListSize;
        }

        if(revocationListSize > 0) {
            list.specifiedLists |= UA_TRUSTLISTMASKS_TRUSTEDCRLS;
            retval = UA_Array_copy(revocationList, revocationListSize,
                                   (void**)&list.trustedCrls,
                                   &UA_TYPES[UA_TYPES_BYTESTRING]);
            if(retval != UA_STATUSCODE_GOOD) {
                UA_TrustListDataType_clear(&list);
                return retval;
            }
            list.trustedCrlsSize = revocationListSize;
        }

        /* Set up the parameters */
        UA_KeyValuePair params[2];
        size_t paramsSize = 2;

        params[0].key = UA_QUALIFIEDNAME(0, "max-trust-listsize");
        UA_Variant_setScalar(&params[0].value, &conf->maxTrustListSize,
                             &UA_TYPES[UA_TYPES_UINT32]);
        params[1].key = UA_QUALIFIEDNAME(0, "max-rejected-listsize");
        UA_Variant_setScalar(&params[1].value, &conf->maxRejectedListSize,
                             &UA_TYPES[UA_TYPES_UINT32]);

        UA_KeyValueMap paramsMap;
        paramsMap.map = params;
        paramsMap.mapSize = paramsSize;

        UA_NodeId defaultApplicationGroup =
            UA_NS0ID(SERVERCONFIGURATION_CERTIFICATEGROUPS_DEFAULTAPPLICATIONGROUP);
        retval = UA_CertificateGroup_Memorystore(&conf->secureChannelPKI,
                                                 &defaultApplicationGroup, &list,
                                                 conf->logging, &paramsMap);
        if(retval != UA_STATUSCODE_GOOD) {
            UA_TrustListDataType_clear(&list);
            return retval;
        }

        UA_NodeId defaultUserTokenGroup =
            UA_NS0ID(SERVERCONFIGURATION_CERTIFICATEGROUPS_DEFAULTUSERTOKENGROUP);
        retval = UA_CertificateGroup_Memorystore(&conf->sessionPKI,
                                                 &defaultUserTokenGroup, &list,
                                                 conf->logging, &paramsMap);
        UA_TrustListDataType_clear(&list);
        if(retval != UA_STATUSCODE_GOOD)
            return retval;
    } else {
        UA_LOG_WARNING(conf->logging, UA_LOGCATEGORY_APPLICATION,
                       "Empty trustlist passed. Leaving the previously "
                       "configured certificate verification in place");
    }
```

`UA_ServerConfig_setDefaultWithSecurityPolicies`（本片段所在函数）只有在 `trustListSize > 0` 时，才把调用方提供的可信证书、签发者证书与 CRL 组装成 `UA_TrustListDataType`，并把 `maxTrustListSize`/`maxRejectedListSize` 作为参数分别初始化 `secureChannelPKI`（DefaultApplicationGroup）与 `sessionPKI`（DefaultUserTokenGroup），两者共享同一份初始信任列表并各自独立存储；传入空信任列表时只打告警并保留先前配置（默认是 AcceptAll）。这意味着“提供了证书/私钥但未提供信任列表”的默认配置不会自动把该证书加入信任锚，仍可能接受任意对端证书。
