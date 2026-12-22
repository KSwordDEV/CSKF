# 注释 03：NameID、属性映射与会话建立

本注释静态阅读认证完成后的身份落地链路：SP 处理链收尾与 unsolicited 登录、IdP 断言构造与 NameID 回退/加密、NameID 生成器与持久化隐私边界、属性映射与白名单裁剪、Session 登录数据与会话存储、Auth State 的保存/加载，以及 Auth Source 与 core 登录控制器的完成回调。

固定上游：

- 仓库：`simplesamlphp/simplesamlphp`，标签 `v2.5.6`（annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed` 解引用到提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`），提交信息 `Release v2.5.6`，提交时间 2026-12-15 00:21:04 +0100（UTC 2026-12-14），许可 GNU LGPL-2.1，取得日期 2026-12-22。

原文件（路径相对归档根 `simplesamlphp-v2.5.6/`）：

- `modules/saml/src/Auth/Source/SP.php`（本页节选）
- `modules/saml/src/IdP/SAML2.php`（本页节选）
- `modules/saml/src/BaseNameIDGenerator.php`（本页节选）
- `modules/saml/src/Auth/Process/AttributeNameID.php`（本页节选）
- `modules/saml/src/Auth/Process/PersistentNameID.php`（本页节选）
- `modules/saml/src/Auth/Process/SQLPersistentNameID.php`（本页节选）
- `modules/saml/src/Auth/Process/SubjectID.php`（本页节选）
- `modules/saml/src/Auth/Process/PairwiseID.php`（本页节选）
- `modules/core/src/Auth/Process/AttributeMap.php`（本页节选）
- `modules/core/src/Auth/Process/AttributeLimit.php`（本页节选）
- `src/SimpleSAML/Session.php`（本页节选）
- `src/SimpleSAML/Auth/State.php`（本页节选）
- `src/SimpleSAML/Auth/Source.php`（本页节选）
- `modules/core/src/Controller/Login.php`（本页节选）

对应主文章节：第 11 章（重放缓存、多断言聚合与会话建立）、第 12 章（NameID 生成、属性过滤器与隐私边界）、第 13 章（会话与状态存储：超时、过期与注销关联）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的要点列表里。行号均指固定提交中 `simplesamlphp-v2.5.6/` 下的原文件行号，不是本页行号。节选范围已避开含遗留标记注释的行。全部判断来自静态阅读与源码文本分析，未安装、未执行、未实测 SimpleSAMLphp、PHP、Composer 或任何依赖与测试。

---

## 1. SP 处理链收尾与 IdP 断言生成

### 1.1 SP::handleResponse：sp 模式处理链

原文件 `modules/saml/src/Auth/Source/SP.php` L1155-1191：

```php
    public function handleResponse(array $state, string $idp, array $attributes): never
    {
        Assert::keyExists($state, 'LogoutState');
        Assert::keyExists($state['LogoutState'], 'saml:logout:Type');

        $idpMetadata = $this->getIdPMetadata($idp);

        $spMetadataArray = $this->metadata->toArray();
        $idpMetadataArray = $idpMetadata->toArray();

        /* Save the IdP in the state array. */
        $state['saml:sp:IdP'] = $idp;
        $state['PersistentAuthData'][] = 'saml:sp:IdP';

        $authProcState = [
            'saml:sp:IdP' => $idp,
            'saml:sp:State' => $state,
            'ReturnCall' => [SP::class, 'onProcessingCompleted'],

            'Attributes' => $attributes,
            'Destination' => $spMetadataArray,
            'Source' => $idpMetadataArray,
        ];

        if (isset($state['saml:sp:NameID'])) {
            $authProcState['saml:sp:NameID'] = $state['saml:sp:NameID'];
        }

        if (isset($state['saml:sp:SessionIndex'])) {
            $authProcState['saml:sp:SessionIndex'] = $state['saml:sp:SessionIndex'];
        }

        $pc = new Auth\ProcessingChain($idpMetadataArray, $spMetadataArray, 'sp');
        $pc->processState($authProcState);

        self::onProcessingCompleted($authProcState);
    }
```

要点：

1. 断言 state 含 `LogoutState` 且其 `saml:logout:Type` 存在；取 IdP 元数据，写入 `saml:sp:IdP` 并加入 `PersistentAuthData`。
2. 构造 `$authProcState`：`saml:sp:IdP`、`saml:sp:State=$state`、`ReturnCall=[SP::class,'onProcessingCompleted']`、`Attributes`、`Destination`（SP 元数据数组）、`Source`（IdP 元数据数组），并视情况带入 NameID 与 SessionIndex。
3. 创建 `new Auth\ProcessingChain($idpMetadataArray, $spMetadataArray, 'sp')` 并 `processState($authProcState)`。
4. 处理链结束后直接调用 `self::onProcessingCompleted($authProcState)`。

### 1.2 handleUnsolicitedAuth：直接登录并重定向

原文件 `modules/saml/src/Auth/Source/SP.php` L1220-1227：

```php
    public static function handleUnsolicitedAuth(string $authId, array $state, string $redirectTo): never
    {
        $session = Session::getSessionFromRequest();
        $session->doLogin($authId, Auth\State::getPersistentAuthData($state));

        $httpUtils = new Utils\HTTP();
        $httpUtils->redirectUntrustedURL($redirectTo);
    }
```

要点：

1. 取当前请求会话，调用 `doLogin($authId, Auth\State::getPersistentAuthData($state))`。
2. 随后 `redirectUntrustedURL($redirectTo)`；不经过 `completeAuth`/LoginCompletedHandler 路径。

### 1.3 onProcessingCompleted：注销回调、属性写回与会话完成

原文件 `modules/saml/src/Auth/Source/SP.php` L1235-1268：

```php
    public static function onProcessingCompleted(array $authProcState): never
    {
        Assert::keyExists($authProcState, 'saml:sp:IdP');
        Assert::keyExists($authProcState, 'saml:sp:State');
        Assert::keyExists($authProcState, 'Attributes');

        $idp = $authProcState['saml:sp:IdP'];
        $state = $authProcState['saml:sp:State'];

        $sourceId = $state['saml:sp:AuthId'];

        /** @var \SimpleSAML\Module\saml\Auth\Source\SP $source */
        $source = Auth\Source::getById($sourceId);
        if ($source === null) {
            throw new \Exception('Could not find authentication source with id ' . $sourceId);
        }

        // Register a callback that we can call if we receive a logout request from the IdP
        $source->addLogoutCallback($idp, $state);

        $state['Attributes'] = $authProcState['Attributes'];

        if (isset($state['saml:sp:isUnsolicited']) && (bool) $state['saml:sp:isUnsolicited']) {
            if (!empty($state['saml:sp:RelayState'])) {
                $redirectTo = $state['saml:sp:RelayState'];
            } else {
                $redirectTo = $source->getMetadata()->getOptionalString('RelayState', '/');
            }

            self::handleUnsolicitedAuth($sourceId, $state, $redirectTo);
        }

        Auth\Source::completeAuth($state);
    }
```

要点：

1. 断言 `saml:sp:IdP`、`saml:sp:State`、`Attributes` 存在；取 `sourceId=$state['saml:sp:AuthId']` 并解析认证源对象。
2. 调用 `$source->addLogoutCallback($idp, $state)` 注册注销回调；把处理链后的 `Attributes` 写回 state。
3. 若 `saml:sp:isUnsolicited` 为真：重定向地址取 `saml:sp:RelayState`，否则取 SP 元数据 `RelayState`（默认 `/`），并调用 `handleUnsolicitedAuth`（该函数不返回）。
4. 否则调用 `Auth\Source::completeAuth($state)`，删除 state 并执行 `LoginCompletedHandler`。

### 1.4 buildAssertion：签名、受众与生命周期

原文件 `modules/saml/src/IdP/SAML2.php` L1139-1165：

```php
        $signAssertion = $spMetadata->getOptionalBoolean('saml20.sign.assertion', null);
        if ($signAssertion === null) {
            $signAssertion = $idpMetadata->getOptionalBoolean('saml20.sign.assertion', true);
        }

        $config = Configuration::getInstance();

        $a = new Assertion();
        if ($signAssertion) {
            Message::addSign($idpMetadata, $spMetadata, $a);
        }

        $issuer = new Issuer();
        $issuer->setValue($state['IdPMetadata']['entityid']);
        $issuer->setFormat(Constants::NAMEID_ENTITY);
        $a->setIssuer($issuer);

        $audience = array_merge([$spMetadata->getString('entityid')], $spMetadata->getOptionalArray('audience', []));
        $a->setValidAudiences($audience);

        $a->setNotBefore($now - 30);

        $assertionLifetime = $spMetadata->getOptionalInteger('assertion.lifetime', null);
        if ($assertionLifetime === null) {
            $assertionLifetime = $idpMetadata->getOptionalInteger('assertion.lifetime', 300);
        }
        $a->setNotOnOrAfter($now + $assertionLifetime);
```

要点：

1. `saml20.sign.assertion` 以 SP 元数据优先、IdP 元数据默认 `true`；为真时以 `Message::addSign($idpMetadata,$spMetadata,$assertion)` 附带签名。
2. Issuer 使用 `IdPMetadata.entityid`，格式为 `NAMEID_ENTITY`。
3. 受众为 `[SP entityid]` 合并 SP 元数据可选 `audience` 数组。
4. `NotBefore = now - 30`；`assertion.lifetime` 以 SP 元数据优先、IdP 元数据默认 300；`NotOnOrAfter = now + lifetime`。

### 1.5 buildAssertion：AuthnContext、会话时长与 SubjectConfirmationData

原文件 `modules/saml/src/IdP/SAML2.php` L1167-1196：

```php
        $passAuthnContextClassRef = $config->getOptionalBoolean('proxymode.passAuthnContextClassRef', false);
        if (isset($state['saml:AuthnContextClassRef'])) {
            $a->setAuthnContextClassRef($state['saml:AuthnContextClassRef']);
        } elseif ($passAuthnContextClassRef && isset($state['saml:sp:AuthnContext'])) {
            // AuthnContext has been set by the upper IdP in front of the proxy, pass it back to the SP behind the proxy
            $a->setAuthnContextClassRef($state['saml:sp:AuthnContext']);
        } elseif ($httpUtils->isHTTPS()) {
            $a->setAuthnContextClassRef(Constants::AC_PASSWORD_PROTECTED_TRANSPORT);
        } else {
            $a->setAuthnContextClassRef(Constants::AC_PASSWORD);
        }

        $sessionStart = $now;
        if (isset($state['AuthnInstant'])) {
            $a->setAuthnInstant($state['AuthnInstant']);
            $sessionStart = $state['AuthnInstant'];
        }

        $sessionLifetime = $config->getOptionalInteger('session.duration', 8 * 60 * 60);
        $a->setSessionNotOnOrAfter($sessionStart + $sessionLifetime);

        $randomUtils = new Utils\Random();
        $a->setSessionIndex($randomUtils->generateID());

        $sc = new SubjectConfirmation();
        $scd = new SubjectConfirmationData();
        $scd->setNotOnOrAfter($now + $assertionLifetime);
        $scd->setRecipient($state['saml:ConsumerURL']);
        $scd->setInResponseTo($state['saml:RequestId']);
        $sc->setSubjectConfirmationData($scd);
```

要点：

1. AuthnContext 顺序：state `saml:AuthnContextClassRef` → 全局 `passAuthnContextClassRef` 且 state 有 `saml:sp:AuthnContext` → HTTPS 时 `AC_PASSWORD_PROTECTED_TRANSPORT` → 否则 `AC_PASSWORD`。
2. `AuthnInstant` 取 state 同名字段（若有）并作为会话起点；`session.duration` 默认 8 小时，`SessionNotOnOrAfter = sessionStart + lifetime`。
3. `SessionIndex` 由 `Utils\Random::generateID()` 随机生成。
4. `SubjectConfirmationData` 设置 `NotOnOrAfter = now + $assertionLifetime`、`Recipient = $state['saml:ConsumerURL']`、`InResponseTo = $state['saml:RequestId']`。

### 1.6 buildAssertion：属性、NameID 与 NameID 加密

原文件 `modules/saml/src/IdP/SAML2.php` L1251-1271：

```php
        // add attributes
        if ($spMetadata->getOptionalBoolean('simplesaml.attributes', true)) {
            $attributeNameFormat = self::getAttributeNameFormat($idpMetadata, $spMetadata);
            $a->setAttributeNameFormat($attributeNameFormat);
            $attributes = self::encodeAttributes($idpMetadata, $spMetadata, $state['Attributes']);
            $a->setAttributes($attributes);
        }

        $nameId = self::generateNameId($idpMetadata, $spMetadata, $state);
        $state['saml:idp:NameID'] = $nameId;
        $a->setNameId($nameId);

        $encryptNameId = $spMetadata->getOptionalBoolean('nameid.encryption', null);
        if ($encryptNameId === null) {
            $encryptNameId = $idpMetadata->getOptionalBoolean('nameid.encryption', false);
        }
        if ($encryptNameId) {
            $a->encryptNameId(Message::getEncryptionKey($spMetadata));
        }

        return $a;
```

要点：

1. 当 SP 元数据 `simplesaml.attributes`（默认 `true`）为真时，设置属性名格式并调用 `encodeAttributes` 写入属性。
2. 调用 `generateNameId` 生成 NameID，写入 state `saml:idp:NameID` 并设置到断言。
3. `nameid.encryption` 以 SP 元数据优先、IdP 元数据默认 `false`；为真时调用 `$a->encryptNameId(Message::getEncryptionKey($spMetadata))`。
4. 返回断言对象；响应级签名与加密在 `sendResponse` 后续阶段完成。

### 1.7 generateNameId：格式选择、transient 回退与随机值

原文件 `modules/saml/src/IdP/SAML2.php` L1283-1333：

```php
        Logger::debug('Determining value for NameID');
        $nameIdFormat = null;

        if (isset($state['saml:NameIDFormat'])) {
            $nameIdFormat = $state['saml:NameIDFormat'];
        }

        if ($nameIdFormat === null || !isset($state['saml:NameID'][$nameIdFormat])) {
            // either not set in request, or not set to a format we supply. Fall back to old generation method
            $nameIdFormat = current($spMetadata->getOptionalArrayizeString('NameIDFormat', []));
            if ($nameIdFormat === false) {
                $nameIdFormat = current(
                    $idpMetadata->getOptionalArrayizeString('NameIDFormat', [Constants::NAMEID_TRANSIENT]),
                );
            }
        }

        if (isset($state['saml:NameID'][$nameIdFormat])) {
            Logger::debug(sprintf('NameID of desired format %s found in state', var_export($nameIdFormat, true)));
            return $state['saml:NameID'][$nameIdFormat];
        }

        // We have nothing else to work with, so default to transient
        if ($nameIdFormat !== Constants::NAMEID_TRANSIENT) {
            Logger::notice(sprintf(
                'Requested NameID of format %s, but can only provide transient',
                var_export($nameIdFormat, true),
            ));
            $nameIdFormat = Constants::NAMEID_TRANSIENT;
        }

        $randomUtils = new Utils\Random();
        $nameIdValue = $randomUtils->generateID();

        $spNameQualifier = $spMetadata->getOptionalString('SPNameQualifier', null);
        if ($spNameQualifier === null) {
            $spNameQualifier = $spMetadata->getString('entityid');
        }

        Logger::info(sprintf(
            'Setting NameID to (%s, %s, %s)',
            var_export($nameIdFormat, true),
            var_export($nameIdValue, true),
            var_export($spNameQualifier, true),
        ));
        $nameId = new NameID();
        $nameId->setFormat($nameIdFormat);
        $nameId->setValue($nameIdValue);
        $nameId->setSPNameQualifier($spNameQualifier);

        return $nameId;
```

要点：

1. 先取 state `saml:NameIDFormat`；若未设置或 state 中没有对应格式对象，回退 SP 元数据 `NameIDFormat` 首个值，再回退 IdP 元数据 `NameIDFormat`（缺省 `[NAMEID_TRANSIENT]`）。
2. 若 state 中存在目标格式对象则直接返回。
3. 否则若目标格式不是 `transient`，记 notice `Requested NameID of format ... but can only provide transient` 并强制改为 `transient`。
4. 以 `Utils\Random::generateID()` 生成值；`SPNameQualifier` 取 SP 元数据配置或 SP entityid；返回设置 Format、Value、SPNameQualifier 的 `NameID`。

### 1.8 encryptAssertion：加密开关、共享密钥与证书密钥

原文件 `modules/saml/src/IdP/SAML2.php` L1356-1406：

```php
        $encryptAssertion = $spMetadata->getOptionalBoolean('assertion.encryption', null);
        if ($encryptAssertion === null) {
            $encryptAssertion = $idpMetadata->getOptionalBoolean('assertion.encryption', false);
        }
        if (!$encryptAssertion) {
            // we are _not_ encrypting this assertion, and are therefore done
            return $assertion;
        }


        $sharedKey = $spMetadata->getOptionalString('sharedkey', null);
        if ($sharedKey !== null) {
            $algo = $spMetadata->getOptionalString('sharedkey_algorithm', null);
            if ($algo === null) {
                // If no algorithm is configured, use a sane default
                $algo = $idpMetadata->getOptionalString('sharedkey_algorithm', XMLSecurityKey::AES128_GCM);
            }

            $key = new XMLSecurityKey($algo);
            $key->loadKey($sharedKey);
        } else {
            $keys = $spMetadata->getPublicKeys('encryption');
            if (!empty($keys)) {
                $key = $keys[0];
                switch ($key['type']) {
                    case 'X509Certificate':
                        $pemKey = "-----BEGIN CERTIFICATE-----\n" .
                            chunk_split($key['X509Certificate'], 64) .
                            "-----END CERTIFICATE-----\n";
                        break;
                    default:
                        throw new Error\Exception('Unsupported encryption key type: ' . $key['type']);
                }

                // extract the public key from the certificate for encryption
                $key = new XMLSecurityKey(XMLSecurityKey::RSA_OAEP_MGF1P, ['type' => 'public']);
                $key->loadKey($pemKey);
            } elseif ($idpMetadata->getOptionalBoolean('encryption.optional', false) === true) {
                return $assertion;
            } else {
                throw new Error\ConfigurationError(
                    'Missing encryption key for entity `' . $spMetadata->getString('entityid') . '`',
                    $spMetadata->getString('metadata-set') . '.php',
                    null,
                );
            }
        }

        $ea = new EncryptedAssertion();
        $ea->setAssertion($assertion, $key);
        return $ea;
```

要点：

1. `assertion.encryption` 以 SP 元数据优先、IdP 元数据默认 `false`；关闭时直接返回原断言。
2. 启用且有 SP `sharedkey` 时，算法取 SP `sharedkey_algorithm`，缺省取 IdP 元数据同名项，再缺省 `AES128_GCM`；装载共享密钥。
3. 否则取 `$spMetadata->getPublicKeys('encryption')` 首个密钥：类型必须为 `X509Certificate`，包装 PEM 并以 `RSA_OAEP_MGF1P` 公钥装载；其他类型抛 `Unsupported encryption key type`。
4. 没有公钥时：若 IdP 元数据 `encryption.optional` 为真则直接返回未加密断言；否则抛 `ConfigurationError('Missing encryption key for entity ...')`。
5. 最后构造 `EncryptedAssertion` 并 `setAssertion($assertion,$key)` 返回。

## 2. NameID 生成器与隐私边界

### 2.1 BaseNameIDGenerator：NameQualifier 与 SPNameQualifier 默认值

原文件 `modules/saml/src/BaseNameIDGenerator.php` L57-72：

```php
    public function __construct(array $config, $reserved)
    {
        parent::__construct($config, $reserved);

        if (isset($config['NameQualifier'])) {
            $this->nameQualifier = $config['NameQualifier'];
        } else {
            $this->nameQualifier = false;
        }

        if (isset($config['SPNameQualifier'])) {
            $this->spNameQualifier = $config['SPNameQualifier'];
        } else {
            $this->spNameQualifier = true;
        }
    }
```

要点：

1. 调用父构造完成通用配置解析。
2. `NameQualifier` 未配置时默认 `false`；`SPNameQualifier` 未配置时默认 `true`。
3. 配置值可为布尔或字符串，后续 `process` 按布尔/字符串分别处理。

### 2.2 BaseNameIDGenerator::process：限定符填充与 state 写入

原文件 `modules/saml/src/BaseNameIDGenerator.php` L88-123：

```php
    public function process(array &$state): void
    {
        Assert::string($this->format);

        $value = $this->getValue($state);
        if ($value === null) {
            return;
        }

        $nameId = new NameID();
        $nameId->setValue($value);
        $nameId->setFormat($this->format);

        if ($this->nameQualifier === true) {
            if (isset($state['IdPMetadata']['entityid'])) {
                $nameId->setNameQualifier($state['IdPMetadata']['entityid']);
            } else {
                Logger::warning('No IdP entity ID, unable to set NameQualifier.');
            }
        } elseif (is_string($this->nameQualifier)) {
            $nameId->setNameQualifier($this->nameQualifier);
        }

        if ($this->spNameQualifier === true) {
            if (isset($state['SPMetadata']['entityid'])) {
                $nameId->setSPNameQualifier($state['SPMetadata']['entityid']);
            } else {
                Logger::warning('No SP entity ID, unable to set SPNameQualifier.');
            }
        } elseif (is_string($this->spNameQualifier)) {
            $nameId->setSPNameQualifier($this->spNameQualifier);
        }

        /** @psalm-suppress PossiblyNullArrayOffset */
        $state['saml:NameID'][$this->format] = $nameId;
    }
```

要点：

1. 断言 `format` 为字符串；调用子类 `getValue($state)`，返回 `null` 时直接返回，不写 NameID。
2. 构造 `NameID`，设置 Value 与 Format。
3. `NameQualifier === true` 时取 state `IdPMetadata.entityid`（缺失记 warning）；为字符串时直接设置。
4. `SPNameQualifier === true` 时取 state `SPMetadata.entityid`（缺失记 warning）；为字符串时直接设置。
5. 结果写入 `$state['saml:NameID'][$this->format]`，供 `generateNameId` 按格式取用。

### 2.3 AttributeNameID：唯一非空属性取值

原文件 `modules/saml/src/Auth/Process/AttributeNameID.php` L70-108：

```php
    protected function getValue(array &$state): ?string
    {
        foreach ($this->identifyingAttributes as $attr) {
            if (isset($state['Attributes'][$attr])) {
                if (count($state['Attributes'][$attr]) === 1) {
                    // just in case the first index is no longer 0
                    $value = array_values($state['Attributes'][$attr]);
                    $value = strval($value[0]);

                    if (!empty($value)) {
                        // Found the attribute
                        break;
                    } else { // empty value
                        unset($value);
                        Logger::warning(
                            'Empty value in attribute ' . var_export($attr, true) .
                            ' on user - not using for attribute NameID.',
                        );
                    }
                } else { // multi-valued attribute
                    Logger::warning(
                        'More than one value in attribute ' . var_export($attr, true) .
                        ' on user - not using for attribute NameID.',
                    );
                }
            } else { // attribute not returned
                Logger::warning(
                    'Missing attribute ' . var_export($attr, true) .
                    ' on user - not using for attribute NameID.',
                );
            }
        }
        unset($attr);

        if (!isset($value)) {
            return null;
        }
        return $value;
    }
```

要点：

1. 按配置的 `identifyingAttributes` 顺序遍历，找到第一个满足条件的属性即 break。
2. 属性恰好一个值时才接受：`array_values` 后取首值并转字符串；非空则采用。
3. 空值记 warning `Empty value in attribute ... - not using for attribute NameID.`；多值记 warning `More than one value ...`；属性缺失记 warning `Missing attribute ...`。
4. 所有候选均不满足时返回 `null`，由基类决定不写 NameID。

### 2.4 PersistentNameID：长度前缀拼接与 secretSalt 哈希

原文件 `modules/saml/src/Auth/Process/PersistentNameID.php` L56-108：

```php
    protected function getValue(array &$state): ?string
    {
        if (!isset($state['Destination']['entityid'])) {
            Logger::warning('No SP entity ID - not generating persistent NameID.');
            return null;
        }
        $spEntityId = $state['Destination']['entityid'];

        if (!isset($state['Source']['entityid'])) {
            Logger::warning('No IdP entity ID - not generating persistent NameID.');
            return null;
        }
        $idpEntityId = $state['Source']['entityid'];

        if (
            !isset($state['Attributes'][$this->identifyingAttribute])
            || count($state['Attributes'][$this->identifyingAttribute]) === 0
        ) {
            Logger::warning(
                'Missing attribute ' . var_export($this->identifyingAttribute, true) .
                ' on user - not generating persistent NameID.',
            );
            return null;
        }
        if (count($state['Attributes'][$this->identifyingAttribute]) > 1) {
            Logger::warning(
                'More than one value in attribute ' . var_export($this->identifyingAttribute, true) .
                ' on user - not generating persistent NameID.',
            );
            return null;
        }
        // just in case the first index is no longer 0
        $uid = array_values($state['Attributes'][$this->identifyingAttribute]);
        $uid = $uid[0];

        if (empty($uid)) {
            Logger::warning(
                'Empty value in attribute ' . var_export($this->identifyingAttribute, true) .
                ' on user - not generating persistent NameID.',
            );
            return null;
        }

        $configUtils = new Utils\Config();
        $secretSalt = $configUtils->getSecretSalt();

        $uidData = 'uidhashbase' . $secretSalt;
        $uidData .= strlen($idpEntityId) . ':' . $idpEntityId;
        $uidData .= strlen($spEntityId) . ':' . $spEntityId;
        $uidData .= strlen($uid) . ':' . $uid;
        $uidData .= $secretSalt;

        return sha1($uidData);
```

要点：

1. 要求 state `Destination.entityid`（SP）与 `Source.entityid`（IdP）存在，否则记 warning 返回 `null`。
2. `identifyingAttribute` 必须存在、值数量在 1～1、且唯一值非空，否则分别记 warning 返回 `null`。
3. 从 `Utils\Config` 取 `secretSalt`；按 `'uidhashbase' . salt . len(idp):idp . len(sp):sp . len(uid):uid . salt` 拼接，长度前缀避免拼接歧义。
4. 返回 `sha1($uidData)`；同一用户在同一 IdP-SP 对下稳定，跨 SP 不可关联，但 `secretSalt` 变更会导致标识全部变化。

### 2.5 SQLPersistentNameID：格式过滤

原文件 `modules/saml/src/Auth/Process/SQLPersistentNameID.php` L103-127：

```php
    protected function getValue(array &$state): ?string
    {
        if (!isset($state['saml:NameIDFormat']) && !$this->allowUnspecified) {
            Logger::debug(
                'SQLPersistentNameID: Request did not specify persistent NameID format, ' .
                'not generating persistent NameID.',
            );
            return null;
        }

        $validNameIdFormats = @array_filter([
            $state['saml:NameIDFormat'],
            $state['SPMetadata']['NameIDFormat'],
        ]);
        if (
            count($validNameIdFormats)
            && !in_array($this->format, $validNameIdFormats, true)
            && !$this->allowDifferent
        ) {
            Logger::debug(
                'SQLPersistentNameID: SP expects different NameID format (' .
                implode(', ', $validNameIdFormats) . '),  not generating persistent NameID.',
            );
            return null;
        }
```

要点：

1. 若 state 未指定 `saml:NameIDFormat` 且 `allowUnspecified` 为假，记 debug 并返回 `null`。
2. 收集 state `saml:NameIDFormat` 与 SP 元数据 `NameIDFormat`，`array_filter` 掉空值。
3. 若期望格式列表非空、当前 `format` 不在其中且 `allowDifferent` 为假，记 debug 并返回 `null`。
4. 仅通过格式过滤后才进入实体 ID 与属性校验。

### 2.6 SQLPersistentNameID：查找、AllowCreate 策略与创建

原文件 `modules/saml/src/Auth/Process/SQLPersistentNameID.php` L171-198：

```php
        $value = SQLNameID::get($idpEntityId, $spEntityId, $uid, $this->storeConfig);
        if ($value !== null) {
            Logger::debug(
                'SQLPersistentNameID: Found persistent NameID ' . var_export($value, true) . ' for user ' .
                var_export($uid, true) . '.',
            );
            return $value;
        }

        if ((!isset($state['saml:AllowCreate']) || !$state['saml:AllowCreate']) && !$this->alwaysCreate) {
            Logger::warning(
                'SQLPersistentNameID: Did not find persistent NameID for user, and not allowed to create new NameID.',
            );
            throw new SAMLError(
                C::STATUS_RESPONDER,
                C::STATUS_INVALID_NAMEID_POLICY,
            );
        }

        $value = bin2hex(openssl_random_pseudo_bytes(20));
        Logger::debug(
            'SQLPersistentNameID: Created persistent NameID ' . var_export($value, true) . ' for user ' .
            var_export($uid, true) . '.',
        );
        SQLNameID::add($idpEntityId, $spEntityId, $uid, $value, $this->storeConfig);

        return $value;
    }
```

要点：

1. 调用 `SQLNameID::get($idpEntityId, $spEntityId, $uid, $this->storeConfig)`；找到即记 debug 并返回。
2. 未找到时若 `saml:AllowCreate` 非真且 `alwaysCreate` 非真：记 warning，并抛 `SAMLError(STATUS_RESPONDER, STATUS_INVALID_NAMEID_POLICY)`。
3. 否则以 `bin2hex(openssl_random_pseudo_bytes(20))` 生成 40 位十六进制值，调用 `SQLNameID::add` 持久化后返回。
4. 注意 SP-initiated 请求未携带 AllowCreate 时 IdP 侧 `saml:AllowCreate` 默认为 false，会走到上述拒绝路径（除非 alwaysCreate 为真）。

### 2.7 SubjectID：@scope 标识与校验

原文件 `modules/saml/src/Auth/Process/SubjectID.php` L138-157：

```php
    public function process(array &$state): void
    {
        $userID = $this->getIdentifyingAttribute($state);
        $scope = $this->getScopeAttribute($state);

        if ($scope === null || $userID === null) {
            // Attributes missing, precondition not met
            return;
        }

        if ($this->hashed === true) {
            $value = strtolower($this->calculateHash($userID) . '@' . $scope);
        } else {
            $value = strtolower($userID . '@' . $scope);
        }

        $this->validateGeneratedIdentifier($value);

        $state['Attributes'][Constants::ATTR_SUBJECT_ID] = [$value];
    }
```

要点：

1. 取 identifying 属性与 scope 属性；任一为 `null` 时直接返回（前置条件不满足）。
2. `hashed` 为真时值为 `strtolower(calculateHash($userID) . '@' . $scope)`；否则 `strtolower($userID . '@' . $scope)`。
3. 调用 `validateGeneratedIdentifier` 校验生成值。
4. 写入 `$state['Attributes'][Constants::ATTR_SUBJECT_ID]`，值为单元素数组。

### 2.8 PairwiseID：按 SP 实体隔离的成对标识

原文件 `modules/saml/src/Auth/Process/PairwiseID.php` L61-85：

```php
    public function process(array &$state): void
    {
        $userID = $this->getIdentifyingAttribute($state);
        $scope = $this->getScopeAttribute($state);

        if ($scope === null || $userID === null) {
            // Attributes missing, precondition not met
            return;
        }

        if (!empty($state['saml:RequesterID'])) {
            // Proxied request - use actual SP entity ID
            $sp_entityid = $state['saml:RequesterID'][0];
        } else {
            $sp_entityid = $state['core:SP'];
        }

        // Calculate hash
        $hash = $this->calculateHash($userID . '|' . $sp_entityid);

        $value = strtolower($hash . '@' . $scope);
        $this->validateGeneratedIdentifier($value);

        $state['Attributes'][Constants::ATTR_PAIRWISE_ID] = [$value];
    }
```

要点：

1. 取 identifying 属性与 scope；任一缺失直接返回。
2. `saml:RequesterID` 非空时取第一个元素作为 SP entityID（代理场景），否则取 `state['core:SP']`。
3. 计算 `$this->calculateHash($userID . '|' . $sp_entityid)` 并转小写，拼 `@scope`。
4. 校验生成值后写入 `Attributes[Constants::ATTR_PAIRWISE_ID]`。

## 3. 属性映射与白名单裁剪

### 3.1 AttributeMap：属性重命名与重复保留

原文件 `modules/core/src/Auth/Process/AttributeMap.php` L122-152：

```php
    public function process(array &$state): void
    {
        Assert::keyExists($state, 'Attributes');

        $mapped_attributes = [];

        foreach ($state['Attributes'] as $name => $values) {
            if (array_key_exists($name, $this->map)) {
                if (!is_array($this->map[$name])) {
                    if ($this->duplicate) {
                        $mapped_attributes[$name] = $values;
                    }
                    $mapped_attributes[$this->map[$name]] = $values;
                } else {
                    foreach ($this->map[$name] as $to_map) {
                        $mapped_attributes[$to_map] = $values;
                    }
                    if ($this->duplicate && !in_array($name, $this->map[$name], true)) {
                        $mapped_attributes[$name] = $values;
                    }
                }
            } else {
                if (array_key_exists($name, $mapped_attributes)) {
                    continue;
                }
                $mapped_attributes[$name] = $values;
            }
        }

        $state['Attributes'] = $mapped_attributes;
    }
```

要点：

1. 要求 state 含 `Attributes`；遍历原属性名与值数组。
2. 映射值为字符串：写入新名称；若开启 `duplicate` 同时保留原名称。
3. 映射值为数组：逐个目标名复制同一值数组；若开启 `duplicate` 且原名称不在目标数组中，再保留原名称。
4. 未配置映射的属性原样保留（若同名已存在则跳过）；最后以 `$mapped_attributes` 替换 `$state['Attributes']`。

### 3.2 AttributeLimit：允许列表来源与过滤执行

原文件 `modules/core/src/Auth/Process/AttributeLimit.php` L136-193：

```php
    public function process(array &$state): void
    {
        assert::keyExists($state, 'Attributes');

        if ($this->isDefault) {
            $allowedAttributes = self::getSPIdPAllowed($state) ?? [];
            $allowedAttributeRegex = self::getSPIdPAllowedRegex($state) ?? [];
            if (empty($allowedAttributes) && empty($allowedAttributeRegex)) {
                $allowedAttributes = $this->allowedAttributes ?? [];
                $allowedAttributeRegex = $this->allowedAttributeRegex ?? [];
            }
        } elseif (!(empty($this->allowedAttributes) && empty($this->allowedAttributeRegex))) {
            $allowedAttributes = $this->allowedAttributes ?? [];
            $allowedAttributeRegex = $this->allowedAttributeRegex ?? [];
        } else {
            $allowedAttributes = self::getSPIdPAllowed($state) ?? [];
            $allowedAttributeRegex = self::getSPIdPAllowedRegex($state) ?? [];
        }

        if (empty($allowedAttributes) && empty($allowedAttributeRegex)) {
            // No limit on attributes
            return;
        }

        $attributes = &$state['Attributes'];

        foreach ($attributes as $name => $values) {
            if (!in_array($name, $allowedAttributes, true)) {
                // the attribute name is not in the array of allowed attributes
                if (array_key_exists($name, $allowedAttributes)) {
                    // but it is an index of the array
                    if (!is_array($allowedAttributes[$name])) {
                        throw new Error\Exception(sprintf(
                            'AttributeLimit: Values for %s must be specified in an array.',
                            var_export($name, true),
                        ));
                    }

                    $attributes[$name] = $this->filterAttributeValues($attributes[$name], $allowedAttributes[$name]);
                    if (!empty($attributes[$name])) {
                        continue;
                    }
                } elseif (($regexpMatch = self::matchAnyRegex($name, $allowedAttributeRegex)) !== null) {
                    if (array_key_exists($regexpMatch, $allowedAttributeRegex)) {
                        $attributes[$name] = $this->filterAttributeValues(
                            $attributes[$name],
                            $allowedAttributeRegex[$regexpMatch],
                        );
                    }
                    if (!empty($attributes[$name])) {
                        continue;
                    }
                }

                unset($attributes[$name]);
            }
        }
    }
```

要点：

1. 允许列表选择：`isDefault` 时优先取 SP（Destination）或 IdP（Source）的 `attributes` 与 `attributesRegex`，都为空才用自身配置；非 default 且自身有配置时用自身，否则回退 SP/IdP。
2. 名称与正则允许列表都为空时直接返回，即不做限制。
3. 属性名不在允许列表中时：若属性名是允许数组的键，要求其值配置为数组，否则抛异常；按值列表过滤后非空则保留。
4. 否则若属性名匹配正则允许项，命中项的配置值为数组时按值过滤，非空保留；其余情况 `unset` 该属性。

## 4. 会话登录数据、状态保存与登录完成

### 4.1 Session::doLogin：Authority、过期钳制与 RawAttributes

原文件 `src/SimpleSAML/Session.php` L620-668：

```php
    public function doLogin(string $authority, array $data = []): void
    {
        Logger::debug('Session: doLogin("' . $authority . '")');

        $this->markDirty();

        if (isset($this->authData[$authority])) {
            // we are already logged in, log the user out first
            $this->doLogout($authority);
        }

        $data['Authority'] = $authority;

        if (!isset($data['AuthnInstant'])) {
            $data['AuthnInstant'] = time();
        }

        $maxSessionExpire = time() + self::$config->getOptionalInteger('session.duration', 8 * 60 * 60);
        if (!isset($data['Expire']) || $data['Expire'] > $maxSessionExpire) {
            // unset, or beyond our session lifetime. Clamp it to our maximum session lifetime
            $data['Expire'] = $maxSessionExpire;
        }

        // check if we have non-serializable attribute values
        foreach ($data['Attributes'] as $attribute => $values) {
            foreach ($values as $idx => $value) {
                if (is_string($value) || is_int($value)) {
                    continue;
                }

                // at this point, this should be a DOMNodeList object...
                if (!is_a($value, DOMNodeList::class)) {
                    continue;
                }

                /* @var \DOMNodeList $value */
                if ($value->length === 0) {
                    continue;
                }

                /** @psalm-var \DOMNode $node   We made sure value has at least 1 item in the check above */
                $node = $value->item(0);

                // create an AttributeValue object and save it to 'RawAttributes', using same attribute name and index
                $attrval = new AttributeValue($node->parentNode);
                $data['RawAttributes'][$attribute][$idx] = $attrval;
            }
        }

```

要点：

1. 记录 debug 并 `markDirty()`；若同一 authority 已登录，先 `doLogout($authority)`。
2. 设置 `Authority`；`AuthnInstant` 未设置时取当前时间。
3. `Expire` 未设置或超过 `time() + session.duration`（默认 8 小时）时，钳制到最大会话过期时间。
4. 遍历 `Attributes` 值：非字符串/整数且为 `DOMNodeList` 时，取首节点构造 `AttributeValue` 并写入 `RawAttributes` 同名同索引，避免会话序列化原始 DOM 对象。
5. 本区间之后保存 `authData`、生成随机 `authToken` 并写入认证令牌 Cookie；Cookie 设置失败会清理登录数据并抛异常。

### 4.2 Session::setData：数据存储默认超时

原文件 `src/SimpleSAML/Session.php` L912-950：

```php
    public function setData(string $type, string $id, mixed $data, int|string|null $timeout = null): void
    {
        if (is_string($timeout)) {
            Assert::same($timeout, self::DATA_TIMEOUT_SESSION_END);
        }

        if ($timeout === null) {
            // use the default timeout
            $timeout = self::$config->getOptionalInteger('session.datastore.timeout', null);
            if ($timeout !== null) {
                if ($timeout <= 0) {
                    throw new \Exception(
                        'The value of the session.datastore.timeout' .
                        ' configuration option should be a positive integer.',
                    );
                }
            }
        }

        if ($timeout === self::DATA_TIMEOUT_SESSION_END) {
            $expires = self::DATA_TIMEOUT_SESSION_END;
        } else {
            $expires = time() + intval($timeout);
        }

        $dataInfo = [
            'expires' => $expires,
            'timeout' => $timeout,
            'data'    => $data,
        ];

        if (!array_key_exists($type, $this->dataStore)) {
            $this->dataStore[$type] = [];
        }

        $this->dataStore[$type][$id] = $dataInfo;

        $this->markDirty();
    }
```

要点：

1. 字符串超时只允许 `DATA_TIMEOUT_SESSION_END` 常量。
2. `timeout` 为 `null` 时读取全局 `session.datastore.timeout`（默认模板 4 小时）；该配置为非 null 且 <=0 时抛异常。
3. 超时为会话结束常量时 `expires` 保持字符串，否则 `expires = time() + intval(timeout)`。
4. 以 `['expires','timeout','data']` 存入 `$this->dataStore[$type][$id]` 并 `markDirty()`。

### 4.3 Auth\State::saveState：序列化 state 存会话

原文件 `src/SimpleSAML/Auth/State.php` L217-233：

```php
    public static function saveState(array &$state, string $stage, bool $rawId = false): string
    {
        $return = self::getStateId($state, $rawId);
        $id = $state[self::ID];

        // Save stage
        $state[self::STAGE] = $stage;

        // Save state
        $serializedState = serialize($state);
        $session = Session::getSessionFromRequest();
        $session->setData('\SimpleSAML\Auth\State', $id, $serializedState, self::getStateTimeout());

        Logger::debug('Saved state: ' . var_export($return, true));

        return $return;
    }
```

要点：

1. `getStateId($state, $rawId)` 生成对外返回 ID；实际存储 id 取 `$state[self::ID]`。
2. 把 `stage` 写入 state 后 `serialize($state)`。
3. 通过当前请求 Session 以 type `\SimpleSAML\Auth\State`、id `$id` 保存，超时来自 `getStateTimeout()`（`session.state.timeout`，默认 1 小时）。
4. 记 debug 并返回 ID；该 ID 会出现在 RelayState、Redirect URL 或 AuthState 查询参数中。

### 4.4 Auth\State::loadState：ID 解析、缺失重定向与 stage 校验

原文件 `src/SimpleSAML/Auth/State.php` L279-327：

```php
    public static function loadState(string $id, string $stage, bool $allowMissing = false): ?array
    {
        Logger::debug('Loading state: ' . var_export($id, true));

        $sid = self::parseStateID($id);

        $session = Session::getSessionFromRequest();
        $state = $session->getData('\SimpleSAML\Auth\State', $sid['id']);

        $httpUtils = new Utils\HTTP();
        if ($state === null) {
            // Could not find saved data
            if ($allowMissing) {
                return null;
            }

            if ($sid['url'] === null) {
                throw new Error\NoState();
            }

            $httpUtils->redirectUntrustedURL($sid['url']);
        }

        $state = unserialize($state);
        Assert::isArray($state);
        Assert::keyExists($state, self::ID);
        Assert::keyExists($state, self::STAGE);

        // Verify stage
        if ($state[self::STAGE] !== $stage) {
            /* This could be a user trying to bypass security, but most likely it is just
             * someone using the back-button in the browser. We try to restart the
             * request if that is possible. If not, show an error.
             */

            $msg = 'Wrong stage in state. Was \'' . $state[self::STAGE] .
                '\', should be \'' . $stage . '\'.';

            Logger::warning($msg);

            if ($sid['url'] === null) {
                throw new Exception($msg);
            }

            $httpUtils->redirectUntrustedURL($sid['url']);
        }

        return $state;
    }
```

要点：

1. `parseStateID($id)` 拆分为存储 id 与可选 URL；从 Session 读取 type `\SimpleSAML\Auth\State`。
2. 取不到时：`allowMissing` 为真返回 `null`；无 URL 抛 `NoState`；有 URL 则 `redirectUntrustedURL($sid['url'])`。
3. 反序列化后断言为数组且含 ID 与 STAGE。
4. stage 不匹配时记 warning `Wrong stage in state...`；无 URL 抛异常，有 URL 则重定向；匹配则返回 state。

### 4.5 Auth\Source::initLogin：登录状态初始化与异常转交

原文件 `src/SimpleSAML/Auth/Source.php` L172-202：

```php
    public function initLogin(string|array $return, ?string $errorURL = null, array $params = []): void
    {
        $state = array_merge($params, [
            '\SimpleSAML\Auth\Source.id' => $this->authId,
            '\SimpleSAML\Auth\Source.Return' => $return,
            '\SimpleSAML\Auth\Source.ErrorURL' => $errorURL,
            'LoginCompletedHandler' => [static::class, 'loginCompleted'],
            'LogoutCallback' => [static::class, 'logoutCallback'],
            'LogoutCallbackState' => [
                '\SimpleSAML\Auth\Source.logoutSource' => $this->authId,
            ],
        ]);

        if (is_string($return)) {
            $state['\SimpleSAML\Auth\Source.ReturnURL'] = $return;
        }

        if ($errorURL !== null) {
            $state[State::EXCEPTION_HANDLER_URL] = $errorURL;
        }

        try {
            $this->authenticate($state);
        } catch (Error\Exception $e) {
            State::throwException($state, $e);
        } catch (\Exception $e) {
            $e = new Error\UnserializableException($e);
            State::throwException($state, $e);
        }
        self::loginCompleted($state);
    }
```

要点：

1. 把调用方参数与 `Source.id`、`Source.Return`、`Source.ErrorURL`、`LoginCompletedHandler=[static::class,'loginCompleted']`、`LogoutCallback=[static::class,'logoutCallback']`、`LogoutCallbackState` 合并。
2. Return 为字符串时写入 `Source.ReturnURL`；errorURL 非空时写 `EXCEPTION_HANDLER_URL`。
3. 调用 `authenticate($state)`；捕获 `Error\Exception` 直接交 `State::throwException`，其它异常包装为 `UnserializableException` 后交 `State::throwException`。
4. 正常返回时调用 `loginCompleted($state)`（若 `authenticate` 未终止流程）。

### 4.6 Auth\Source::loginCompleted：会话登录与返回跳转

原文件 `src/SimpleSAML/Auth/Source.php` L212-234：

```php
    public static function loginCompleted(array $state): void
    {
        Assert::keyExists($state, '\SimpleSAML\Auth\Source.Return');
        Assert::keyExists($state, '\SimpleSAML\Auth\Source.id');
        Assert::keyExists($state, 'Attributes');
        Assert::true(!array_key_exists('LogoutState', $state) || is_array($state['LogoutState']));

        $return = $state['\SimpleSAML\Auth\Source.Return'];

        // save session state
        $session = Session::getSessionFromRequest();
        $authId = $state['\SimpleSAML\Auth\Source.id'];
        $session->doLogin($authId, State::getPersistentAuthData($state));

        if (is_string($return)) {
            // redirect...
            $httpUtils = new Utils\HTTP();
            $httpUtils->redirectTrustedURL($return);
        } else {
            call_user_func($return, $state);
        }
        Assert::true(false);
    }
```

要点：

1. 断言 `Source.Return`、`Source.id`、`Attributes` 存在，且 `LogoutState` 若存在必须是数组。
2. 取当前请求 Session，调用 `doLogin($authId, State::getPersistentAuthData($state))` 建立认证会话。
3. Return 为字符串时经 `redirectTrustedURL` 跳转；否则以 `$state` 调用回调。
4. 最后 `Assert::true(false)` 表明该函数不返回。

### 4.7 core Login 控制器：用户名密码登录尝试与错误回写

原文件 `modules/core/src/Controller/Login.php` L151-257：

```php
    private function handleLogin(Request $request, UserPassBase|UserPassOrgBase $source, array $state): Response
    {
        $authStateId = $request->query->get('AuthState');
        $this->authState::validateStateId($authStateId);

        $organizations = $organization = null;
        if ($source instanceof UserPassOrgBase) {
            $organizations = $source::listOrganizations($authStateId);
            $organization = $this->getOrganizationFromRequest($request, $source, $state);
        }

        $username = $this->getUsernameFromRequest($request, $source, $state);
        $password = $this->getPasswordFromRequest($request);

        $errorCode = null;
        $errorParams = null;
        $codeClass = '';

        if (isset($state['error'])) {
            $errorCode = $state['error']['code'];
            $errorParams = $state['error']['params'];
            $codeClass = $state['error']['codeclass'];
        }

        $cookies = [];
        if ($organizations === null || $organization !== '') {
            if (!empty($username) || !empty($password)) {
                $httpUtils = new Utils\HTTP();
                $sameSiteNone = $httpUtils->canSetSamesiteNone() ? Cookie::SAMESITE_NONE : null;

                // Either username or password set - attempt to log in
                if (array_key_exists('forcedUsername', $state) && ($state['forcedUsername'] !== false)) {
                    $username = $state['forcedUsername'];
                }

                if ($source->getRememberUsernameEnabled()) {
                    if (
                        $request->request->has('remember_username')
                        && ($request->request->get('remember_username') === 'Yes')
                    ) {
                        $expire = time() + 3153600;
                    } else {
                        $expire = time() - 300;
                    }

                    $cookies[] = $this->renderCookie(
                        $source->getAuthId() . '-username',
                        $username,
                        $expire,
                        '/',   // path
                        null,  // domain
                        null,  // secure
                        true,  // httponly
                        false, // raw
                        $sameSiteNone,
                    );
                }

                if (($source instanceof UserPassBase) && $source->isRememberMeEnabled()) {
                    if ($request->request->has('remember_me') && ($request->request->get('remember_me') === 'Yes')) {
                        $state['RememberMe'] = true;
                        $authStateId = Auth\State::saveState($state, $source::STAGEID);
                    }
                }

                if (($source instanceof UserPassOrgBase) && $source->getRememberOrganizationEnabled()) {
                    if (
                        $request->request->has('remember_organization')
                        && ($request->request->get('remember_organization') === 'Yes')
                    ) {
                        $expire = time() + 3153600;
                    } else {
                        $expire = time() - 300;
                    }

                    $cookies[] = $this->renderCookie(
                        $source->getAuthId() . '-organization',
                        $organization,
                        $expire,
                        '/',   // path
                        null,  // domain
                        null,  // secure
                        true,  // httponly
                        false, // raw
                        $sameSiteNone,
                    );
                }

                try {
                    if ($source instanceof UserPassOrgBase) {
                        $source::handleLogin($authStateId, $username, $password, $organization);
                    } else {
                        $source::handleLogin($authStateId, $username, $password);
                    }
                } catch (Error\Error $e) {
                    // Login failed. Extract error code and parameters, to display the error
                    $errorCode = $e->getErrorCode();
                    $errorParams = $e->getParameters();
                    $codeClass = get_class($e->getErrorCodes());

                    $state['error'] = [
                        'code' => $errorCode,
                        'params' => $errorParams,
                        'codeclass' => $codeClass,
                    ];
                    $authStateId = Auth\State::saveState($state, $source::STAGEID);
                }
```

要点：

1. `handleLogin` 先校验 `AuthState` 参数；对 `UserPassOrgBase` 列出组织并取组织值，随后取用户名与密码。
2. 若 state 已有 `error`，读取错误码、参数与错误码类名用于表单展示。
3. 用户名或密码非空时尝试登录：`forcedUsername` 可覆盖用户名；按 remember 配置写用户名/组织 Cookie；`remember_me=Yes` 时写入 `RememberMe` 并重新保存 state。
4. 调用 `UserPassBase::handleLogin` 或 `UserPassOrgBase::handleLogin`；捕获 `Error\Error` 后提取错误码/参数/错误码类写入 `$state['error']` 并重新保存 state。
5. 登录成功后清除 state 中的 `error`；本区间之后继续构造模板与组装错误码字典。
