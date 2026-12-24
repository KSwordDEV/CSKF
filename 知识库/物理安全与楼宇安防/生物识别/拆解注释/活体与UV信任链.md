# 活体检测、深伪呈现边界与 WebAuthn UV 信任链拆解注释（R-DEEP-147）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 R-DEEP-147 行，把三条边界串成一条信任链：活体检测（liveness）与呈现攻击检测（PAD）能证明什么、深伪与合成呈现停在哪里；Windows Hello 生物识别如何经 VBS/TPM 2.0 绑定密钥而不导出模板；WebAuthn `authData` 的 UV 标志由谁置位、依赖方（RP）何时才能把它当作认证因子。关联库内 [WebAuthn 注册与断言校验/机制与源码拆解.md](../../../Web安全/多因素认证/WebAuthn注册与断言校验/机制与源码拆解.md)、[检测映射.md](../../../Web安全/多因素认证/WebAuthn注册与断言校验/检测映射.md) 与 [生物识别机制与源码拆解.md](../机制与源码拆解.md)。

证据状态：**来源报告**。内容取自 W3C WebAuthn 规范源码、py_webauthn 固定提交源码与 Microsoft Learn 官方页面；未在本机编译/运行 WebAuthn 库、未在自有 Windows 设备上开启 ESS 或读取 TPM、未制作深伪或呈现攻击样本、未做活体绕过实测。上游原文与哈希见 [上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 活体检测与深伪呈现的能力边界

活体检测（liveness）在 ISO/IEC 30107 术语中归入呈现攻击检测（PAD）：判断当前样本是否来自真实活体本人，而非打印照片、屏幕翻拍、面具或合成/深伪渲染。按 [机制与源码拆解.md](../机制与源码拆解.md) 第 2.6 节引用的 NIST SP 800-63B-3 第 5.1.3 节，生物特征只能与物理认证器组合作为多因素，FMR 须达到 1/1000 或更好（零努力冒名条件，ISO/IEC 30107-1），PAD 应按 ISO/IEC 30107-3 Clause 12 测试并对每类攻击物种达到至少 90% 抵抗；PAD 判定可在端侧或中心验证端完成。

边界在于：PAD 通过不等于「生物特征匹配成功」，匹配成功也不等于「密钥被授权使用」；深伪视频或实时换脸对不同模态（人脸 2D RGB、红外、3D 结构光、声纹）的冲击不同，且 ISO/IEC 30107-3 具体等级定义与攻击物种分类未取得标准正文，写卡时核对。任何针对真实身份系统的呈现攻击或深伪生成均不在本库收录范围。

### 2.2 Windows Hello：VBS 隔离与 TPM 2.0 密钥绑定

Microsoft 官方页面 [Microsoft-WindowsHello-EnhancedSignInSecurity.html](上游原文/Microsoft-WindowsHello-EnhancedSignInSecurity.html) 的「How does Enhanced Sign-in Security protect biometric data」给出 ESS 的关键段落：

> Virtualization Based Security (VBS) and Trusted Platform Module 2.0 are used to isolate and protect user's authentication data, and to secure the data communication channel.
> Face templates are generated in VBS by the protected face algorithm. When not in use, face template data is encrypted using keys generated and only accessible to VBS, and then stored on disk.
> ESS is only supported on fingerprint sensors with match on sensor capabilities... Sensors that support ESS have a certificate embedded during manufacturing. The certificate can be validated by the Windows biometric components running in VBS, and is used to establish a secure session with the sensor.
> The Windows biometric components running in VBS establish a secure channel to the TPM using information shared with VBS by the TPM during boot. When a matching operation is a success, the biometric components in VBS use the secure channel to authorize the usage of Windows Hello keys...

据此，Windows Hello 的信任链是「传感器/摄像头 → VBS 受保护路径与算法 → 模板加密落盘（仅 VBS 可解）→ 匹配成功 → VBS 经安全通道授权 TPM 2.0 内的 Windows Hello 密钥」。生物特征模板不直接送往 RP，RP 看到的是由 TPM 密钥签名的认证结果；非 ESS 设备或不具备 match-on-sensor 的指纹传感器不满足上述隔离前提。[Microsoft-WindowsHello.html](上游原文/Microsoft-WindowsHello.html) 概述 Windows Hello 与伴随设备框架，不替代 ESS 的硬件前提说明。

### 2.3 WebAuthn：authData 的 UP/UV 位与 RP 信任条件

[w3c-webauthn/index.bs L4704-4726](上游原文/w3c-webauthn/index.bs#L4704-L4726) 定义 `authData` 布局：32 字节 `rpIdHash`、1 字节 `flags`、4 字节大端 `signCount`，以及可选 `attestedCredentialData`/`extensions`。摘录关键位定义：

```text
Flags (bit 0 is the least significant bit):
- Bit 0: User Present (UP) result.
- Bit 2: User Verified (UV) result.
- Bit 3: Backup Eligibility (BE).
- Bit 4: Backup State (BS).
- Bit 6: Attested credential data included (AT).
- Bit 7: Extension data included (ED).
```

[index.bs L4767-4773](上游原文/w3c-webauthn/index.bs#L4767-L4773) 规定：`UP` 当且仅当认证器执行了 user presence 测试时置位，`UV` 当且仅当认证器执行了 user verification 时置位；两者可在同一次 authorization gesture 中同时置位。UV 可由 PIN、生物识别或其他本地验证完成，因此 **UV=1 只说明认证器执行了用户验证，不说明采用了活体生物识别**。

[index.bs L1113-1127](上游原文/w3c-webauthn/index.bs#L1113-L1127) 的 `uvInitialized` 记录项给出了最关键的信任建立约束：

```text
When this is TRUE, the RP MAY consider the authData/flags/UV flag as an authentication factor...
When this is FALSE, including an authentication ceremony where it would be updated to TRUE,
the authData/flags/UV flag MUST NOT be relied upon as an authentication factor.
This is because the first time a public key credential source sets the authData/flags/UV flag to 1,
there is not yet any trust relationship established between the RP and the authenticator's user verification.
Therefore, updating uvInitialized from FALSE to TRUE SHOULD require authorization by an additional authentication factor equivalent to WebAuthn user verification.
```

`UserVerificationRequirement` 由 RP 在选项中指定为 `required`/`preferred`/`discouraged`（[index.bs L4381-4397](上游原文/w3c-webauthn/index.bs#L4381-L4397)）；`preferred` 下 UV 未置位不应直接判失败，而 `required` 下客户端必须返回错误。RP 的校验实现见 [verify_authentication_response.py L55、L153-155](上游原文/duo-labs-py_webauthn/webauthn/authentication/verify_authentication_response.py#L153-L155)：`require_user_verification` 为真且 `not auth_data.flags.uv` 时抛出 `InvalidAuthenticationResponse("User verification is required but user was not verified during authentication")`。

[parse_authenticator_data.py L10-45](上游原文/duo-labs-py_webauthn/webauthn/helpers/parse_authenticator_data.py#L10-L45) 给出最小 37 字节校验与位掩码解析：

```python
    if len(val) < 37:
        raise InvalidAuthenticatorDataStructure(
            f"Authenticator data was {len(val)} bytes, expected at least 37 bytes"
        )
    flags_bytes = ord(val[pointer : pointer + 1])
    flags = AuthenticatorDataFlags(
        up=flags_bytes & (1 << 0) != 0,
        uv=flags_bytes & (1 << 2) != 0,
        be=flags_bytes & (1 << 3) != 0,
        bs=flags_bytes & (1 << 4) != 0,
        at=flags_bytes & (1 << 6) != 0,
        ed=flags_bytes & (1 << 7) != 0,
    )
```

### 2.4 三段信任关系汇总

1. **PAD/活体**：只回答「样本是否来自真实活体呈现」，受攻击物种、测试集与阈值约束；不等同用户身份确认。
2. **Windows Hello/TPM**：模板留在 VBS 或 match-on-sensor 硬件内，匹配成功后由 VBS 经安全通道授权 TPM 密钥；RP 不接触模板，硬件与驱动前提决定是否具备 ESS 隔离。
3. **WebAuthn UV**：认证器自报 `UV` 位，且首次置位前 RP 与认证器 UV 无信任关系；只有 `uvInitialized=true` 且当次 `UV=1`（并核对 `rpIdHash`、挑战、签名与凭据）时，RP 才把 UV 当作认证因子。

## 3. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| WebAuthn 断言 | `authData.flags` 字节（bit 0 UP、bit 2 UV、bit 3 BE、bit 4 BS、bit 6 AT、bit 7 ED）、`rpIdHash`、`signCount`、`aaguid`；`userVerification` 选项为 `required`/`preferred`/`discouraged` | 无 UV 的 `preferred` 流程、PIN 验证产生的 UV=1、凭据同步导致 BE/BS 变化均属合法；UV=1 不代表生物识别 | 写卡时核对 |
| 端侧生物识别与 TPM | Windows `Microsoft-Windows-Biometrics` 操作日志、ESS 启用状态、传感器证书校验结果与 VBS/TPM 2.0 状态（具体事件 ID 写卡时核对） | 设备升级、驱动重装、BITLOCKER/TPM 状态变化会改变遥测；普通非 ESS 设备无 ESS 事件不代表异常 | 写卡时核对 |
| PAD 与质量 | 端侧 PAD 分数、质量分数、连续失败次数、认证器/客户端上报的 UV 方式 | 弱光、姿态、湿手指、口罩与眼镜反光引起误拒；PAD 分数无跨平台统一量纲 | 写卡时核对 |
| 应用与策略 | `require_user_verification` 拒绝分支、`uvInitialized` 记录变更时的二次认证要求 | 仅按 `UV=1` 跳过密码而不核对 `uvInitialized`，属于策略配置问题而非authenticator 故障 | 写卡时核对 |

核对清单（限自有设备）：

1. 在自己的 Windows 设备上核对 ESS、VBS、TPM 2.0 与传感器 match-on-sensor 能力，不读取或导出他人模板。
2. 解析自有测试 RP 的 `authData` 时校验最小 37 字节、`rpIdHash`、挑战绑定与签名；记录 `UP`/`UV`/`BE`/`BS` 位含义，不把 `UV=1` 直接写成「活体通过」。
3. 检查 RP 是否维护 `uvInitialized`，并在首次从 `false` 到 `true` 时要求等效认证因子。
4. 不制作深伪或呈现攻击材料，不对真实身份系统、边检或他人账户做活体绕过测试；PAD 等级与 Clause 12 测试口径写卡时核对标准原文。

## 4. 来源与许可

- 来源项目：`w3c/webauthn`（提交 `2769f8cc0573b64b46c466ed3c84b087f59f74d3`，W3C Software and Document License）、`duo-labs/py_webauthn`（提交 `79ff4533e6b1d54271a9da45ac5d91d51f198104`，BSD-3-Clause），<https://github.com/w3c/webauthn>、<https://github.com/duo-labs/py_webauthn>；取得时间 2026-12-24。
- 官方公开文档：Microsoft Learn「Windows Hello Enhanced Sign-in Security」（<https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/windows-hello-enhanced-sign-in-security>）与「Windows Hello」（<https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/windows-hello>），原始 HTML 存于 [上游原文/](上游原文/README.md)，抓取日期 2026-12-24；微软文档使用条款适用，仅作引用。
- 标准依据：W3C WebAuthn（规范源码固定提交如上）、ISO/IEC 30107-1/-3、NIST SP 800-63B-3 第 5.1.3 节；ISO 标准正文未取得，条款号写卡时核对。
- 适用条件：第三方原文独立归档，不并入自写 MIT 内容；仅作静态信任链拆解与自有设备核对，不含深伪生成、呈现攻击或真实账户绕过步骤。本文补写部分为项目原创，采用 MIT 许可（见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)）。
- 证据状态：**来源报告**（依据上述官方规范、源码与文档；无本机 WebAuthn/TPM/活体实测输出）。
