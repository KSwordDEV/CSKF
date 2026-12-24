# 密码学基础检测映射

本目录保存密码误用与签名/密钥使用环节的检测映射文档，把密码参数与协议异常映射到主机日志、流量规则、YARA 与离线关联脚本。

## 文档列表

- [密码误用检测映射.md](密码误用检测映射.md)：ECDSA 同 r 私钥泄露、非低 S、RSA 小指数与共模、AEAD nonce 重用、TLS 降级与无盐加密密文的离线脚本与 Suricata/Sigma 规则方向。
- [签名与密钥使用审计.md](签名与密钥使用审计.md)：Authenticode/PE 签名验证（Sysmon 6/7、PowerShell、signtool）与密钥使用审计（PKCS#11 C_Login/C_Sign、bpftrace uprobe 与私钥文件 YARA）检测映射。

## 来源与许可

本页为项目自写说明，许可 MIT；取得时间 2026-12-24；各文档证据状态均为 `文档核对`，规则未经 Suricata/Sigma 引擎编译或靶场回放验证。
