# 凭据命令卡（R-CRD-01..05）

本目录收录 `RED-HANDOFF.md`「九、命令卡：凭据获取与本地提权」中 Windows 与 Linux 本地凭据获取的 5 张命令卡。全部在本地授权靶场 `work/redteam/lab-20261234/` 上运行：Windows 侧为宿主机高完整性管理员会话（Windows 10 Pro for Workstations 10.0.19045.7943），Linux 侧为 Kali Rolling 2026.3（WSL2，内核 6.18.33.2-microsoft-standard-WSL2）；未对域环境或外部主机操作。转储与导出的文件只作解析验证，测试后删除；卡片中的密钥、哈希与账户材料均未抄录。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-CRD-01 | [LSASS转储.md](LSASS转储.md) | ProcDump `-ma`、comsvcs MiniDump、handle 失败输出、pypykatz 离线解析 | 靶场实测 |
| R-CRD-02 | [SAM与LSA.md](SAM与LSA.md) | `reg save` 三配置单元、`Policy\Secrets` 拒绝访问、pypykatz 解析 boot/LSA 密钥 | 靶场实测 |
| R-CRD-03 | [DPAPI与浏览器.md](DPAPI与浏览器.md) | Protect 目录、Credentials 列表、vaultcmd/cmdkey、Edge Login Data 复制、ProtectedData 往返 | 靶场实测（未解密浏览器密码） |
| R-CRD-04 | [Kerberos票据文件.md](Kerberos票据文件.md) | `klist` 空缓存、kirbi 搜索、ktutil keytab 生成与识别 | 靶场实测（无域，ccache 转换未测） |
| R-CRD-05 | [Linux本地凭据.md](Linux本地凭据.md) | `/etc/shadow` 权限、SSH 目录、私钥查找、impacket 包与脚本入口差异 | 靶场实测 |
| R-KALI-087 | [本地口令离线处置.md](本地口令离线处置.md) | chntpw 查看/交互式处置 SAM、ophcrack 彩虹表命令与表目录、johnny GUI 边界 | 文档核对 |

## 实测环境与证据

- 原始输出：`work/redteam/lab-20261234/raw/run_w1.txt`..`run_w4.txt`（Windows 宿主）、`run_k1.txt`..`run_k3.txt`（Kali WSL2），位于本地且被 `.gitignore` 忽略。
- 工具版本：ProcDump v12.02、handle 5.0、pypykatz 0.6.13、krb5 客户端（Kali 2026.3）。
- 敏感文件（`lsass.dmp`、`w_*.hiv`、`edge_login_data_copy.db`、`dpapi_blob.bin`）在写卡前已从 raw 目录清理。

## 相关

- 机制正文：[LSASS内存转储-T1003.001.md](../../LSASS内存转储-T1003.001.md)、[SAM与LSA机密-T1003.002-004.md](../../SAM与LSA机密-T1003.002-004.md)、[浏览器与密码管理器凭据-T1555.003-005.md](../../浏览器与密码管理器凭据-T1555.003-005.md)、[Kerberoasting与哈希传递-T1558.003-T1550.002.md](../../Kerberoasting与哈希传递-T1558.003-T1550.002.md)
- 相邻命令卡：[提权命令卡/README.md](../提权命令卡/README.md)、[身份命令卡/README.md](../身份命令卡/README.md)、[补充工具/README.md](../补充工具/README.md)
- 检测规则：[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)

## 来源与许可

- 各工具许可按上游：ProcDump/handle/AccessChk/Sigcheck（Sysinternals，Microsoft 许可）、pypykatz（MIT）、MIT krb5（MIT）。
- 项目自行补写；靶场输出在 `work/redteam/lab-20261234/raw/`。

<!-- kb-navigation:start -->

- [DPAPI与浏览器.md](DPAPI与浏览器.md)
- [Kerberos票据文件.md](Kerberos票据文件.md)
- [LSASS转储.md](LSASS转储.md)
- [Linux本地凭据.md](Linux本地凭据.md)
- [SAM与LSA.md](SAM与LSA.md)
- [本地口令离线处置.md](本地口令离线处置.md)

<!-- kb-navigation:end -->
