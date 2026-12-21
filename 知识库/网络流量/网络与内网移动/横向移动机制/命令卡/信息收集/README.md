# 信息收集命令卡（R-REC）

本目录收录 RED-HANDOFF「二、命令卡：基础信息收集」（R-REC-*）中已交付的命令卡。当前三张均为 `靶场实测`：在 Kali GNU/Linux Rolling 2026.3（WSL2）的本地授权靶场 `127.0.0.1` 上运行，未对环境外目标执行。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-REC-02 | [TLS证书.md](TLS证书.md) | `openssl s_client`/`x509`、SAN、自签校验、`curl --resolve` | 靶场实测 |
| R-REC-03 | [端口与服务.md](端口与服务.md) | `nmap -sT`/`-sS`/`-sV`、速率与输出保存、伪造指纹误识别 | 靶场实测 |
| R-REC-04 | [Web指纹.md](Web指纹.md) | 响应头指纹、whatweb、ffuf/gobuster/dirsearch 目录枚举 | 靶场实测 |

## 相关

- 上级：[横向移动机制](../../README.md)
- Web 侧详细命令卡：[Web 操作命令卡](../../../../../Web安全/操作命令卡/README.md)
- 扫描结果判读：[扫描与结果判读](../../../../../Web安全/扫描与结果判读/README.md)

## 来源与许可

- openssl 3.6.5、curl 8.22.0、nmap 7.991、whatweb 0.6.4、ffuf 2.3.0、gobuster、dirsearch 实测；工具许可按各自上游仓库。
