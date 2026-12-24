# 密码学攻击与 CTF：代码卡

本目录收录密码学攻击与修复主题的短代码实验卡，只面向自建回环与本地内存隔离环境。使用前先读各卡第 1 节边界说明与 [项目数据契约](../../../../../项目文档/数据契约.md)。

- [PaddingOracle复现与修复.md](PaddingOracle复现与修复.md)：CBC + PKCS#7 区分填充错误响应的 Padding Oracle 逐字节恢复与 CBC 字节翻转，在本地内存及 `127.0.0.1` 回环 HTTP 靶场对比 Encrypt-then-MAC（先验 MAC 后解密、异常归一）与 AES-GCM 修复效果（R-DEEP-133）。
