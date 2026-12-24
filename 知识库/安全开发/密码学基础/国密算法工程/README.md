# 国密算法工程

本目录面向 SM2/SM3/SM4/ZUC 的工程实现与合规边界，对照 GmSSL 3.1.1 固定源码、GM/T 与 GB/T 标准编号、OpenSSL provider/引擎核对方法以及 hashcat 31100/35100 模式，记录机制、代码卡与离线证据。

- [机制与源码拆解.md](机制与源码拆解.md)：SM2/SM3/SM4/ZUC 算法参数与源码实现、OpenSSL 3.x/GmSSL 工程接入、hashcat 模式对照、检测观测与核对清单。
- [代码卡/SM2SM4示例.md](代码卡/SM2SM4示例.md)：C17 + GmSSL 3.1.1 的 SM3 摘要、SM2 签名验签与 SM4-CBC 加解密示例卡。
- [上游原文/README.md](上游原文/README.md)：GmSSL `v3.1.1`、hashcat 模式文件与 SHA-256 清单。

相关入口：[密码学基础](../README.md)、[写作规范](../../../../项目文档/写作规范.md)。

<!-- kb-navigation:start -->

- [机制与源码拆解.md](机制与源码拆解.md)
- [代码卡/](代码卡/README.md)
- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
