# 密码学基础

本目录收录密码学操作与 PKI 方向的命令卡，对应 [RED-HANDOFF](../../../RED-HANDOFF.md) 第七节「命令卡：密码学与 PKI」（R-CRY-01 至 R-CRY-29）。命令卡在本地授权靶场实测，原始输出与靶场配置保存在仓库忽略目录 `work/redteam/lab-20261223/`。

## 目录

| 文件 | 内容 |
| --- | --- |
| [命令卡/README.md](命令卡/README.md) | 29 张密码学命令卡的索引、证据状态与判读要点 |

## 相关

- 身份与口令方向：[口令攻击与凭据复用](../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/README.md)、[ADCS与PKI攻击](../../身份权限/凭据获取与身份攻击/ADCS与PKI攻击/README.md)
- 证书运维机制：[证书身份与运维](../../身份权限/证书身份与运维/README.md)
- Web 侧 JWT：[JWT安全集成](../../Web安全/JWT安全集成/README.md)

<!-- kb-navigation:start -->

- [libsodium密码原语与误用边界/](libsodium密码原语与误用边界/README.md)
- [命令卡/](命令卡/README.md)
- [协议密码机制/](协议密码机制/README.md)
- [隐私增强密码/](隐私增强密码/README.md)

<!-- kb-navigation:end -->

## 防守检查卡

- [密码学误用检测检查卡](检查卡/密码学误用检测.md)：Padding Oracle、长度扩展、弱随机与静态误用的离线检测命令与误报基线。
