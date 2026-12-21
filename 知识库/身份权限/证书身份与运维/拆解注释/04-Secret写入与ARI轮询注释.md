# 目标 Secret 写入与 ARI 轮询：逐段注释

对应原文（均在上游 `cert-manager/cert-manager` 标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d`，Apache-2.0；两份文件头版权行均为 `Copyright 2020 The cert-manager Authors.`）：

- `上游原文/cert-manager/pkg/controller/certificates/issuing/internal/secret.go`（原路径 `pkg/controller/certificates/issuing/internal/secret.go`），覆盖 L41-67、L95-143、L153-246、L248-388；
- `上游原文/cert-manager/pkg/controller/certificates/readiness/readiness_controller.go`（原路径 `pkg/controller/certificates/readiness/readiness_controller.go`），覆盖 L241-315、L348-521。

代码块保留原文，`//` 后中文为本库补写注释；行号均指固定提交原文件，节选中 `...` 表示省略。一篇讲“签发结果如何落成 Kubernetes Secret”（证书、私钥、CA、额外格式、口令与元数据），一篇讲“续期依据如何从 ACME 服务器取回并写进 Certificate 状态”（尤其是 ARI 轮询与随机续期时刻持久化）。

## 1. 默认密钥库口令与 Secret 归属选项（`secret.go` L41-67）

```go
// secret.go L41-67（节选）
// DefaultPassword is the string "changeit", a commonly-used password for keystore files.
const DefaultKeystorePassword = "changeit"                   // 源码中声明的默认口令常量；实际写入路径见第 5 节的口令必填检查

const (
	reasonKeystorePasswordSecretNotFound = "KeystorePasswordSecretNotFound"
	reasonSecretDataFailed               = "SecretDataFailed"
)

// SecretsManager creates and updates secrets with certificate and key data.
type SecretsManager struct {
	secretClient coreclient.SecretsGetter
	secretLister internalinformers.SecretLister
	recorder     record.EventRecorder

	// fieldManager is the manager name used for the Apply operations on Secrets.
	fieldManager string

	// if true, Secret resources created by the controller will have an
	// 'owner reference' set, meaning when the Certificate is deleted, the
	// Secret resource will be automatically deleted.
	// This option is disabled by default.                       // 默认不设 ownerReference：删 Certificate 不删 Secret
	enableSecretOwnerReferences bool
}
```

`enableSecretOwnerReferences` 默认关闭，对应官网 `certificate.md` L611-617 的说明：默认删除 `Certificate` 不会删除证书 Secret，方便工作负载继续使用现有证书，但证书不再续期；只有控制器启动参数打开 `--enable-certificate-owner-ref`（Helm 值 `enableCertificateOwnerRef: true`）时才建立级联删除。这条选项直接关系到“密钥销毁”：关闭时删资源只停续期，不销毁私钥材料。

## 2. 服务端 Apply 覆盖写入（`secret.go` L95-143）

```go
// L95-143（节选）
// UpdateData will ensure the Secret resource contains the given secret data as
// well as appropriate metadata using an Apply call.
// If the Secret resource does not exist, it will be created on Apply.
// UpdateData will also update deprecated annotations if they exist.
func (s *SecretsManager) UpdateData(ctx context.Context, crt *cmapi.Certificate, data SecretData) error {
	secret, err := s.getCertificateSecret(crt)
	...
	if err := s.setValues(crt, secret, data); err != nil {
		// setValues is the single choke point for every failure to build the
		// Secret contents. ...
		s.recorder.Eventf(crt, corev1.EventTypeWarning, reasonSecretDataFailed, "Failed to build Secret data: %s", err.Error())
		return err
	}

	// Build Secret apply configuration and options.
	applyOpts := metav1.ApplyOptions{FieldManager: s.fieldManager, Force: true} // Force=true：与其他 field manager 冲突时由本控制器接管
	applyCnf := applycorev1.Secret(secret.Name, secret.Namespace).
		WithAnnotations(secret.Annotations).WithLabels(secret.Labels).
		WithData(secret.Data).WithType(secret.Type)

	// If Secret owner reference is enabled, set it on the Secret. ...
	if s.enableSecretOwnerReferences {
		ref := *metav1.NewControllerRef(crt, certificateGvk)
		applyCnf = applyCnf.WithOwnerReferences(&applymetav1.OwnerReferenceApplyConfiguration{ ... })
	}

	log.V(logf.DebugLevel).Info("applying secret")

	_, err = s.secretClient.Secrets(secret.Namespace).Apply(ctx, applyCnf, applyOpts)
	if err != nil {
		return fmt.Errorf("failed to apply secret %s/%s: %w", secret.Namespace, secret.Name, err)
	}

	return nil
}
```

签发成功后控制器通过服务端 Apply 写入目标 Secret，`Force: true` 表示同名 Secret 上若存在其他字段管理器拥有的同名字段，签发结果会强制接管。这意味着手工修改目标 Secret 的 `tls.crt`/`tls.key` 不是可靠的“长期自定义”，下次签发或状态补齐可能被覆盖；需要自定义字段时应写入其他键（或使用 `secretTemplate` 管理标签/注解）。

## 3. `setValues`：键名、模板与注解（`secret.go` L153-211）

```go
// L153-211（节选）
func (s *SecretsManager) setValues(crt *cmapi.Certificate, secret *corev1.Secret, data SecretData) error {
	if err := s.setKeystores(crt, secret, data); err != nil {
		return fmt.Errorf("failed to add keystores to Secret: %w", err)
	}

	// Add additional output formats if enabled.
	if err := setAdditionalOutputFormats(crt, secret, data); err != nil {
		return fmt.Errorf("failed to add additional output formats to Secret: %w", err)
	}

	secret.Data[corev1.TLSPrivateKeyKey] = data.PrivateKey        // tls.key：私钥 PEM
	secret.Data[corev1.TLSCertKey] = data.Certificate           // tls.crt：叶证书+链 PEM
	if len(data.CA) > 0 {
		secret.Data[cmmeta.TLSCAKey] = data.CA                  // ca.crt：仅在拿到签发者 CA 时写入
	}

	if secret.Annotations == nil {
		secret.Annotations = make(map[string]string)
	}
	if secret.Labels == nil {
		secret.Labels = make(map[string]string)
	}

	if crt.Spec.SecretTemplate != nil {
		maps.Copy(secret.Labels, crt.Spec.SecretTemplate.Labels)       // 用户模板标签先拷入
		maps.Copy(secret.Annotations, crt.Spec.SecretTemplate.Annotations)
	}

	var certificate *x509.Certificate
	if len(data.Certificate) > 0 {
		var err error
		certificate, err = utilpki.DecodeX509CertificateBytes(data.Certificate)
		...
	}

	certificateDetailsAnnotations := certificates.AnnotationsForCertificate(certificate)
	maps.Copy(secret.Annotations, certificateDetailsAnnotations)   // 证书详情注解后写入，覆盖模板中的同名键

	// Add the certificate name and issuer details to the secret annotations.
	// If the annotations are not set/ empty, we do not use them to determine
	// if the secret needs to be updated.
	if data.CertificateName != "" {
		secret.Annotations[cmapi.CertificateNameKey] = data.CertificateName
	}
	if data.IssuerName != "" || data.IssuerKind != "" || data.IssuerGroup != "" {
		secret.Annotations[cmapi.IssuerNameAnnotationKey] = data.IssuerName
		secret.Annotations[cmapi.IssuerKindAnnotationKey] = data.IssuerKind
		secret.Annotations[cmapi.IssuerGroupAnnotationKey] = data.IssuerGroup
	}

	secret.Labels[cmapi.PartOfCertManagerControllerLabelKey] = "true"

	return nil
}
```

写入顺序决定覆盖关系：`SecretTemplate` 的标签/注解先拷入，随后控制器用证书详情注解、证书名与 issuer 注解覆盖同名键，最后强制打上 `app.kubernetes.io/part-of: cert-manager`（键名常量 `PartOfCertManagerControllerLabelKey`）。因此用户模板不能覆盖控制器的身份注解；检测时应以 `cert-manager.io/certificate-name`、`cert-manager.io/issuer-name` 与 `part-of` 标签为归属判据，而不是只看 Secret 名。

## 4. 保留已有 Secret 的类型（`secret.go` L213-246）

```go
// L213-246（节选）
// getCertificateSecret will return a secret which is ready for fields to be
// applied. Only the Secret Type will be persisted from the original Secret.
func (s *SecretsManager) getCertificateSecret(crt *cmapi.Certificate) (*corev1.Secret, error) {
	// Get existing secret if it exists.
	existingSecret, err := s.secretLister.Secrets(crt.Namespace).Get(crt.Spec.SecretName)
	...
	// Only copy Secret Type to not take ownership of annotations or labels on
	// Apply.
	return &corev1.Secret{
		Name:      crt.Spec.SecretName,
		Namespace: crt.Namespace,
		Data:      make(map[string][]byte),
		// Use the existing Secret's type since this may not be of type
		// `kubernetes.io/tls`, if for example it was created beforehand. Type is
		// immutable, so we must keep it to its original value.   // 保留已有类型，避免对不可变字段的修改失败
		Type: existingSecret.Type,
	}, nil
}
```

新建 Secret 时类型为 `kubernetes.io/tls`；若目标已存在，无论它是什么类型，Apply 时都沿用原类型。这一细节可解释为什么某个目标 Secret 不是 `kubernetes.io/tls` 却仍被 cert-manager 正常续写。同时，控制器只接管它通过 Apply 写入的字段，不复制原 Secret 的其他标签和注解。

## 5. `setKeystores`：口令来源与密钥库文件（`secret.go` L248-369 节选）

```go
// L248-308（节选）
func (s *SecretsManager) setKeystores(crt *cmapi.Certificate, secret *corev1.Secret, data SecretData) error {
	if crt.Spec.Keystores == nil {
		return nil
	}

	// Handle PKCS#12 keystores
	if crt.Spec.Keystores.PKCS12 != nil && crt.Spec.Keystores.PKCS12.Create {
		var pw []byte

		ref := crt.Spec.Keystores.PKCS12.PasswordSecretRef

		switch {
		case ref.Name != "":
			pwSecret, err := s.secretLister.Secrets(crt.Namespace).Get(ref.Name)

			if apierrors.IsNotFound(err) {
				s.recorder.Eventf(crt, corev1.EventTypeWarning, reasonKeystorePasswordSecretNotFound, "PKCS12 keystore password Secret %q not found", ref.Name)
			}

			if err != nil {
				return fmt.Errorf("fetching PKCS12 keystore password from Secret: %v", err)
			}

			if pwSecret.Data == nil || len(pwSecret.Data[ref.Key]) == 0 {
				return fmt.Errorf("PKCS12 keystore password Secret contains no data for key %q", ref.Key)
			}

			pw = pwSecret.Data[ref.Key]                         // 方式一：从同命名空间 Secret 的指定键读取

		case crt.Spec.Keystores.PKCS12.Password != nil:
			if len(*crt.Spec.Keystores.PKCS12.Password) == 0 {
				return fmt.Errorf("PKCS12 literal password cannot be empty")
			}

			pw = []byte(*crt.Spec.Keystores.PKCS12.Password)    // 方式二：Certificate spec 中的字面量口令

		default:
			return fmt.Errorf("either passwordSecretRef or password must be set for PKCS#12 keystore") // 两者都没有：报错，不套用 changeit
		}

		profile := crt.Spec.Keystores.PKCS12.Profile

		keystoreData, err := encodePKCS12Keystore(profile, string(pw), data.PrivateKey, data.Certificate, data.CA)
		if err != nil {
			return fmt.Errorf("error encoding PKCS12 bundle: %w", err)
		}

		// always overwrite the keystore entry for now
		secret.Data[cmapi.PKCS12SecretKey] = keystoreData            // keystore.p12

		if len(data.CA) > 0 {
			truststoreData, err := encodePKCS12Truststore(profile, string(pw), data.CA)
			...
			secret.Data[cmapi.PKCS12TruststoreKey] = truststoreData // truststore.p12：仅在拿到 CA 时生成
		}
	}
```

```go
// L310-366（节选）
	// Handle JKS keystores
	if crt.Spec.Keystores.JKS != nil && crt.Spec.Keystores.JKS.Create {
		var pw []byte
		ref := crt.Spec.Keystores.JKS.PasswordSecretRef
		switch {
		case ref.Name != "":
			pwSecret, err := s.secretLister.Secrets(crt.Namespace).Get(ref.Name)
			...
			pw = pwSecret.Data[ref.Key]
		case crt.Spec.Keystores.JKS.Password != nil:
			if len(*crt.Spec.Keystores.JKS.Password) == 0 {
				return fmt.Errorf("JKS literal password cannot be empty")
			}
			pw = []byte(*crt.Spec.Keystores.JKS.Password)
		default:
			return fmt.Errorf("either passwordSecretRef or password must be set for JKS keystore")
		}

		alias := "certificate"                                  // 未指定 alias 时用固定的 "certificate"
		if crt.Spec.Keystores.JKS.Alias != nil {
			alias = *crt.Spec.Keystores.JKS.Alias
		}

		keystoreData, err := encodeJKSKeystore(pw, alias, data.PrivateKey, data.Certificate, data.CA)
		...
		secret.Data[cmapi.JKSSecretKey] = keystoreData             // keystore.jks
		if len(data.CA) > 0 {
			truststoreData, err := encodeJKSTruststore(pw, data.CA)
			...
			secret.Data[cmapi.JKSTruststoreKey] = truststoreData   // truststore.jks
		}
	}
```

两个关键事实：第一，`create: true`（源码字段 `Create`）分支里 `password` 与 `passwordSecretRef` 必须给出至少一个，且口令非空，否则 `setValues` 直接返回错误并记录 `SecretDataFailed` 事件；上面的 `DefaultKeystorePassword = "changeit"` 常量并没有在这条路径里被当作缺省口令使用。第二，密钥库文件与 `tls.key`、`tls.crt` 写在同一个 Secret 里，口令只是对 `.p12`/`.jks` 文件的二次加密，**口令 Secret 与目标 Secret 的任何读权限组合都会还原出私钥**；只保护口令 Secret 而不保护目标 Secret 没有意义。

## 6. 附加输出格式（`secret.go` L371-388）

```go
// L371-388
// setAdditionalOutputFormat will set extra Secret Data keys with additional
// output formats according to any OutputFormats which have been configured.
func setAdditionalOutputFormats(crt *cmapi.Certificate, secret *corev1.Secret, data SecretData) error {
	for _, format := range crt.Spec.AdditionalOutputFormats {
		switch format.Type {
		case cmapi.CertificateOutputFormatDER:
			// Store binary format of the private key
			secret.Data[cmapi.CertificateOutputFormatDERKey] = certificates.OutputFormatDER(data.PrivateKey) // key.der
		case cmapi.CertificateOutputFormatCombinedPEM:
			// Combine tls.key and tls.crt
			secret.Data[cmapi.CertificateOutputFormatCombinedPEMKey] = certificates.OutputFormatCombinedPEM(data.PrivateKey, data.Certificate) // tls-combined.pem
		default:
			return fmt.Errorf("unknown additional output format %s", format.Type)
		}
	}

	return nil
}
```

`key.der` 与 `tls-combined.pem` 都是私钥的另一种编码或拼接形式，和 `tls.key` 同属敏感材料；`tls-combined.pem` 常用于要求“私钥+链”单文件的设备或代理，但让 Secret 中多出一份明文私钥副本。是否开启这类格式应结合读取该 Secret 的主体清单决定。

## 7. readiness 控制器：状态字段与续期时刻（`readiness_controller.go` L241-315）

```go
// readiness_controller.go L241-315（节选）
	switch {
	case input.Secret != nil && input.Secret.Data != nil:
		x509cert, err := pki.DecodeX509CertificateBytes(input.Secret.Data[corev1.TLSCertKey])
		if err != nil {
			// clear status fields if we cannot decode the certificate bytes
			crt.Status.NotAfter = nil
			crt.Status.NotBefore = nil
			crt.Status.RenewalTime = nil
			crt.Status.ACME = nil
			break
		}

		notBefore := metav1.NewTime(x509cert.NotBefore)
		notAfter := metav1.NewTime(x509cert.NotAfter)

		renewalTime := c.useARIForRenewal(ctx, crt, x509cert, input.Secret, key) // 先尝试 ARI，返回 nil 表示不使用 ARI

		// If there is no renewal time from ARI or if the featuregate is disabled.
		if renewalTime == nil || renewalTime.IsZero() {
			// If status already carries an ARI-derived renewal time that is
			// still valid for the certificate in the Secret, keep it rather
			// than recalculating from renewBefore. ...
			if t := ariRenewalTimeFromStatus(crt, x509cert); t != nil {
				renewalTime = t
			} else {
				renewalTime, err = c.renewalTimeCalculator(x509cert.NotBefore, x509cert.NotAfter, crt.Spec.RenewBefore, crt.Spec.RenewBeforePercentage, crt.Spec.Renewal)
			}
		}
		if err != nil {
			reason := policies.WindowError
			message := fmt.Sprintf("Could not calculate renewal time: %v", err)
			// Only replace a Ready=True condition. ...             // 仅在 Ready=True 时用它覆盖条件，避免遮住更具体的策略链原因
			if condition.Status == cmmeta.ConditionTrue {
				apiutil.SetCertificateCondition(crt, crt.Generation, cmapi.CertificateConditionReady, cmmeta.ConditionFalse, reason, message)
			}
			c.recorder.Event(crt, corev1.EventTypeWarning, reason, message)
		}

		// update Certificate's Status
		crt.Status.NotBefore = &notBefore
		crt.Status.NotAfter = &notAfter
		crt.Status.RenewalTime = renewalTime                       // 持久化下一步续期时刻（含 ARI 随机时刻）

	default:
		// clear status fields if the secret does not have any data
		crt.Status.NotAfter = nil
		crt.Status.NotBefore = nil
		crt.Status.RenewalTime = nil
	}
```

readiness 控制器每轮先把 Secret 里的证书解码出 `NotBefore`/`NotAfter`，再决定 `status.renewalTime`：优先 ARI 得到的时刻，其次保留“已在状态里且仍落在当前 ARI 窗口内的时刻”，否则按 `renewBefore`/百分比/默认规则重算。若 Secret 缺失或证书无法解码，它会把 `notBefore`、`notAfter`、`renewalTime`、`acme` 全部清空（L245-249、L292-297），避免旧状态继续误导触发控制器。

## 8. readiness 控制器：ARI 取回、轮询与陈旧处理（`readiness_controller.go` L348-521）

```go
// L348-521（节选）
func (c *controller) computeNextCheck(now time.Time, retryAfter time.Duration) time.Time {
	d := retryAfter
	if d <= 0 {
		d = defaultARIPoll                                      // 默认 6h（同文件 L68）
	}
	if d < minARIPoll {                                         // 下限 1h（L69）
		d = minARIPoll
	}
	if d > maxARIPoll {                                         // 上限 7 天（L70）
		d = maxARIPoll
	}

	randJit, _ := rand.Int(rand.Reader, big.NewInt(int64(2*ariJitterPct*float64(d))))
	jit := time.Duration(randJit.Int64()) - time.Duration(ariJitterPct*float64(d)) // ±10% 抖动（ariJitterPct=0.1）
	return now.Add(d + jit)
}

func (c *controller) useARIForRenewal(ctx context.Context, crt *cmapi.Certificate, x509cert *x509.Certificate, secret *corev1.Secret, key types.NamespacedName) *metav1.Time {
	...
	if !acmeutil.ARIEnabledForIssuer(genericIssuer) {           // 门控关闭或 issuer 配置关闭 ARI
		crt.Status.ACME = nil
		return nil
	}

	if !apiutil.SecretIssuerAnnotationsMatch(secret, crt.Spec.IssuerRef) {
		c.recorder.Eventf(crt, corev1.EventTypeWarning, policies.ARIError, "Secret %s/%s does not have matching issuer annotations for Certificate %s/%s", ...)
		crt.Status.ACME = nil
		return nil
	}

	now := c.clock.Now()

	var nextCheck *metav1.Time
	if crt.Status.ACME != nil && crt.Status.ACME.ARI != nil {
		nextCheck = crt.Status.ACME.ARI.NextCheck
	}

	currCertID, err := acmeapi.CertificateARIID(x509cert)       // 就地按当前叶证书计算 ARI CertID
	if err != nil {
		...
		crt.Status.ACME = nil
		return nil
	}

	var staleForCurrentCert bool
	if crt.Status.ACME != nil && crt.Status.ACME.ARI != nil {
		staleForCurrentCert = crt.Status.ACME.ARI.CertID != "" && currCertID != crt.Status.ACME.ARI.CertID
	}
	// The ACME server may move a suggested window at any time, so the periodic
	// poll has to keep running even when the certificate has not been replaced.
	needFetch := nextCheck == nil || !now.Before(nextCheck.Time) || staleForCurrentCert
	if !needFetch {
		// Re-arm the poll: a restart loses timers for a future nextCheck
		// until the informer resync or an unrelated event.       // 未到检查点：仅把定时器重新挂上，不发请求
		c.scheduledWorkQueue.Add(key, nextCheck.Time.Sub(now))
		return nil
	}

	ariInfo, err := c.getARIInfo(ctx, genericIssuer, x509cert)
	...
	switch {
	case errors.Is(err, acmeapi.ErrCADoesNotSupportARI):
		crt.Status.ACME = nil                                   // CA 明确不支持 ARI：清空 ARI 状态，回落常规续期
	case err != nil:
		ariStatus.LastChecked = &metav1.Time{Time: now}
		ariStatus.LastError = err.Error()
		if staleForCurrentCert {
			ariStatus.SuggestedWindow = nil
			ariStatus.ExplanationURL = ""
		}
		ariStatus.CertID = currCertID
		...
		ariStatus.NextCheck = &metav1.Time{Time: c.computeNextCheck(now, retryAfter)} // 失败后仍会按 Retry-After 或默认间隔重试
	default:
		ariStatus.LastChecked = &metav1.Time{Time: now}
		existing := crt.Status.RenewalTime
		ariStatus.ExplanationURL = ariInfo.ExplanationURL
		ariStatus.CertID = currCertID
		ariStatus.SuggestedWindow = &cmapi.ACMERenewalWindow{
			Start: &metav1.Time{Time: ariInfo.SuggestedWindow.Start},
			End:   &metav1.Time{Time: ariInfo.SuggestedWindow.End},
		}
		if existing != nil &&
			existing.Time.After(x509cert.NotBefore) &&
			!existing.Time.Before(ariInfo.SuggestedWindow.Start) &&
			!existing.Time.After(ariInfo.SuggestedWindow.End) {
			renewalTime = existing                              // 已有状态里的随机时刻仍在窗口内：沿用，避免每轮重抽
			_, err = c.renewalTimeCalculator(..., pki.WithARIInfo(ariInfo)) // 仍再算一次以暴露潜在窗口配置错误
		} else {
			// On error the returned time is a random time in the ARI
			// suggested window. Keep it, so status.renewalTime matches the
			// time the trigger controller gates on.
			renewalTime, err = c.renewalTimeCalculator(..., pki.WithARIInfo(ariInfo)) // 在窗口内重新随机取点
		}
		ariStatus.LastError = ""
		...
		ariStatus.NextCheck = &metav1.Time{Time: c.computeNextCheck(now, ariInfo.RetryAfter)}
	}

	if crt.Status.ACME != nil && crt.Status.ACME.ARI != nil && crt.Status.ACME.ARI.NextCheck != nil {
		c.scheduledWorkQueue.Add(key, crt.Status.ACME.ARI.NextCheck.Time.Sub(now)) // 预约下一轮 ARI 检查
	}

	return renewalTime
}
```

这段代码把 ARI 做成“带轮询的状态同步”而不是“每次 reconcile 都问 CA”：

- 是否请求由 `status.acme.ari.nextCheck` 与 CertID 是否过期决定，避免证书没变时反复打 ACME 服务器；
- 轮询间隔取 CA 返回的 `Retry-After`（若给），夹在 1 小时到 7 天之间并加 ±10% 抖动，默认 6 小时（L68-75、L348-365）；
- 拿到建议窗口后在窗口内随机取一个时刻写入 `status.renewalTime`；后续轮询如果发现状态里的时刻仍落在（CA 可能移动过的）窗口内，就沿用该时刻，不重新抽签；
- 遇到 `ErrCADoesNotSupportARI` 就清空 `status.acme`；其他错误写入 `lastError` 并安排重试，续期则继续走非 ARI 路径。

安全侧要看到：这一流程把 ACME 服务器返回的窗口与错误写进 `Certificate.status`，并据此影响签发节奏；能伪造或劫持 ACME 服务器响应（或能修改 `status.acme.ari` 与 `status.renewalTime` 的主体）可以把续期提前或推迟，但最终签发仍受 `Issuing` 条件与密钥管理器约束，且 `CertID` 必须与 Secret 中当前证书匹配才生效。
