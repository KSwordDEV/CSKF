# 工具差异命令卡（R-TRAP-01..13）

本目录收录工具版本、参数与入口名的差异，帮助核对命令卡与当前工具版本是否一致。所有条目在 Kali Rolling 2026.3（WSL2）与宿主机 Windows 10（PowerShell 5.1 / pwsh 7.6.6）上实测，原始输出在 `work/redteam/lab-20261236/raw/`。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-TRAP-01 | [impacket.md](impacket.md) | impacket 0.13.1 入口名 `impacket-*`、旧 `psexec.py` 缺失、`-hashes/-k/-aesKey` 参数 | 靶场实测 |
| R-TRAP-02 | [netexec.md](netexec.md) | `nxc`/`netexec` 1.5.1 与 `crackmapexec` 模块差异、SyntaxWarning 噪声 | 靶场实测 |
| R-TRAP-03 | [凭据工具.md](凭据工具.md) | mimikatz/Rubeus 是包装脚本、`certipy-ad` 5.1.0 子命令结构 | 靶场实测 |
| R-TRAP-04 | [BloodHound.md](BloodHound.md) | `bloodhound-python`（LEGACY）与 `bloodhound-ce-python`（CE）区分、SharpHound 2.17.1 | 靶场实测 |
| R-TRAP-05 | [PowerShell.md](PowerShell.md) | 5.1 vs 7.6.6：`-EncodedCommand` 必须 UTF-16LE、引号/反引号/数组传参 | 靶场实测 |
| R-TRAP-06 | [Shell转义.md](Shell转义.md) | bash/cmd/PowerShell 反斜杠与引号差异、CRLF 脚本 | 靶场实测 |
| R-TRAP-07 | [探测工具.md](探测工具.md) | nmap 非 root 降级、curl 代理环境变量与证书、ssh 退出码 255 | 靶场实测 |
| R-TRAP-08 | [sqlmap.md](sqlmap.md) | sqlmap 1.10.10#stable `-r` 请求文件、`--batch` 提示行为 | 靶场实测 |
| R-TRAP-09 | [nuclei.md](nuclei.md) | nuclei v3.11.1 模板校验、`-disable-update-check`、DSL 函数报错 | 靶场实测 |
| R-TRAP-10 | [密码工具.md](密码工具.md) | hashcat 无 OpenCL、John 1.9.0-jumbo 格式名与 potfile | 靶场实测 |
| R-TRAP-11 | [抓包工具.md](抓包工具.md) | tcpdump/tshark 非 root 权限、BPF vs 显示过滤、root 写文件权限 | 靶场实测 |
| R-TRAP-12 | [Volatility.md](Volatility.md) | volatility3 2.28.2 入口 `vol`、全名插件、无 v2 `vol.py` | 靶场实测 |
| R-TRAP-13 | [移动工具.md](移动工具.md) | frida/objection 版本兼容要点（本机未安装，文档核对） | 文档核对 |

## 实测环境与证据

- 环境：Kali Rolling 2026.3（WSL2，kernel 6.18.33.2-microsoft-standard-WSL2）；Windows 10 专业工作站版 19045，PowerShell 5.1.19041.7940 与 pwsh 7.6.6。
- 原始输出：`work/redteam/lab-20261236/raw/run1.txt`（版本与入口）、`run2.txt`/`run2b.txt`（模块、nmap）、`run3.txt`–`run5.txt`（curl/ssh/sqlmap/nuclei/hashcat/john/vol）、`run6.txt`（mimikatz/rubeus/certipy/bloodhound）、`run7.txt`–`run9.txt`（root 抓包）、`runw1.txt`（PowerShell 5.1 vs 7）。

## 证据状态说明

- **靶场实测**：命令在本机真实运行并保存原始输出（R-TRAP-01..12）。
- **文档核对**：工具未安装或组件缺失，内容依据官方文档与其他版本行为（R-TRAP-13）。

## 相关

- 上级：[横向移动机制](../../README.md)
- 基础信息收集：[信息收集/README.md](../信息收集/README.md)
- 凭据与提权：[凭据获取与身份攻击/命令卡/README.md](../../../../../身份权限/凭据获取与身份攻击/命令卡/README.md)
- 扫描与结果判读：[扫描与结果判读/README.md](../../../../../Web安全/扫描与结果判读/README.md)

## 来源与许可

- 项目自行补写（MIT），实测日期 2026-12-22。工具版本：impacket 0.13.1、nxc 1.5.1、certipy-ad 5.1.0、bloodhound-ce-python 1.9.1、sqlmap 1.10.10#stable、nuclei 3.11.1、hashcat 7.1.2、john 1.9.0-jumbo-1、tcpdump 4.99.6、tshark 4.6.9、volatility3 2.28.2、powershell 5.1.19041.7940、pwsh 7.6.6。

<!-- kb-navigation:start -->

- [BloodHound.md](BloodHound.md)
- [PowerShell.md](PowerShell.md)
- [Shell转义.md](Shell转义.md)
- [Volatility.md](Volatility.md)
- [impacket.md](impacket.md)
- [netexec.md](netexec.md)
- [nuclei.md](nuclei.md)
- [sqlmap.md](sqlmap.md)
- [凭据工具.md](凭据工具.md)
- [密码工具.md](密码工具.md)
- [抓包工具.md](抓包工具.md)
- [探测工具.md](探测工具.md)
- [移动工具.md](移动工具.md)

<!-- kb-navigation:end -->
