# 上游原文：subset36 与 etcs-wireshark（ERTMS/ETCS 车载 Balise 与解析）

## 来源与固定版本

### subset36

| 项目 | 内容 |
| --- | --- |
| 来源仓库 | https://github.com/FokkeB/subset36 |
| 固定版本 | 默认分支快照（`v0.4.0` 标签在 GitHub 上不存在，克隆默认分支；作者 README 标注 v4.0.0 对应 SUBSET-036） |
| 固定 commit | `54a01650104bf090ddebe7c624b06492745186fc`（2026-03-26） |
| 取得时间 | 2026-12-24 |
| 取得方式 | PowerShell `git clone --depth 1 https://github.com/FokkeB/subset36.git` 到 `work/20261223-orchestrator/tmp/b32/subset36`，选取文件复制到本目录 |
| 许可 | 仓库根 `LICENSE.txt` 为 GPL 文本（含 Free Software Foundation 地址与 GPL 2.0 风格条款），`COPYING.LESSER` 为 LGPL-3.0 文本；作者 README 声称 LGPL。两者原文均已归档，实际使用须以仓库中的许可文件为准并自行确认兼容性 |
| 归档性质 | 独立归档，不并入自写 MIT 内容 |

### etcs-wireshark

| 项目 | 内容 |
| --- | --- |
| 来源仓库 | https://github.com/kosztadani/etcs-wireshark |
| 固定版本 | 默认分支快照 |
| 固定 commit | `e7d6189a7370d552074f6805c485cf758fa77f1e`（2026-12-06） |
| 取得时间 | 2026-12-24 |
| 取得方式 | PowerShell `git clone --depth 1` 到 `work/20261223-orchestrator/tmp/b32/etcs-wireshark`，选取插件源文件复制到本目录 |
| 许可 | 双许可文件：`LICENSE.CC0-1.0`（Java 离线工具 `mdb-to-pcapng` 标为 CC0-1.0）与 `LICENSE.GPL-2.0-only`（Lua/C Wireshark 插件标为 GPL-2.0-only）；两份原文均已归档 |
| 归档性质 | 独立归档，不并入自写 MIT 内容 |

## 文件清单与用途

| 相对路径 | 上游位置 | 说明 |
| --- | --- | --- |
| `subset36-54a0165/ss36/telegram.cpp` | 仓库同路径 | SUBSET-036 电报编解码：`determine_U_tick`、`determine_S`、`scramble`/`descramble`、10↔11 bit 转换、CRC、错误码枚举 |
| `subset36-54a0165/ss36/telegram.h` | 仓库同路径 | 电报结构体、位长常量（短报文 341 bit / 长报文 1023 bit）与接口声明 |
| `subset36-54a0165/ss36/balise_codec.cpp` | 仓库同路径 | 报文比特流与字节流编解码、校验与错误传播实现 |
| `subset36-54a0165/balise_codec/main.cpp` | 仓库同路径 | 命令行程序 `balise_codec`：编码、解码、检错、输出格式与退出码 |
| `subset36-54a0165/py_balise_codec/balise_codec.py` | 仓库同路径 | Python 侧编解码/校验实现，便于对照算法与字符串输出 |
| `subset36-54a0165/LICENSE.txt` | 仓库同路径 | GPL 许可文本（仓库内实际许可文件） |
| `subset36-54a0165/COPYING.LESSER` | 仓库同路径 | LGPL-3.0 文本 |
| `etcs-wireshark-e7d6189/wireshark-plugin/etcs.c` | 仓库同路径 | Wireshark 插件主入口：协议注册、端口绑定、`decode-as` 提示与字段注册 |
| `etcs-wireshark-e7d6189/wireshark-plugin/etcs-common.h` | 仓库同路径 | 常量与公共结构（消息方向、协议字段定义、版本枚举） |
| `etcs-wireshark-e7d6189/wireshark-plugin/etcs-common.c` | 仓库同路径 | 公共辅助函数与字段读取 |
| `etcs-wireshark-e7d6189/wireshark-plugin/etcs-vars.c` | 仓库同路径 | 解码状态/会话变量（消息版本、跟踪方向等） |
| `etcs-wireshark-e7d6189/wireshark-plugin/etcs-messages.c` | 仓库同路径 | ETCS 应用层消息解码：`NID_MESSAGE`、`NID_PACKET`、消息方向与专家字段/异常字段 |
| `etcs-wireshark-e7d6189/wireshark-plugin/etcs-packets.c` | 仓库同路径 | 数据包（报文/电台帧）解码与字段树 |
| `etcs-wireshark-e7d6189/LICENSE.CC0-1.0` | 仓库同路径 | CC0-1.0 许可原文 |
| `etcs-wireshark-e7d6189/LICENSE.GPL-2.0-only` | 仓库同路径 | GPL-2.0-only 许可原文 |

## 选取与排除范围

- 选取 subset36 核心编解码 4 个源文件 + 许可 2 个；选取 etcs-wireshark Wireshark 插件 6 个 C 源文件 + 许可 2 个。
- 排除 Java 工具 `mdb-to-pcapng` 源码与 jar（与解析字段核对关系较弱，仅正文文字提及）、构建脚本、测试数据、GitHub 工作流与文档目录。
- ERA 标准原文（SUBSET-036 v4.0.0、SUBSET-026-8、ETCS SRS 等）未归档；Euroradio / GSM-R / RBC 切换没有对应的开源实现归档，正文中如实写“上游原文未取得（原因）”并标注写卡时核对点。

## 校验方式

`SHA256SUMS.txt` 记录本目录已复制文件的 SHA-256（格式 `<hash>  <相对路径>`），取得日期 2026-12-24：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $hash, $rel = $_ -split '  ', 2
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $rel).Hash.ToLower()
    if ($actual -ne $hash) { Write-Warning "Mismatch: $rel" }
}
```

## 适用条件

- subset36 许可是 GPL/LGPL 混合文件，自写文档不复制其源码实现进 MIT 内容；如未来要复用代码须单独做许可合规评估。
- etcs-wireshark 插件为 GPL-2.0-only，仅归档供字段名与专家字段名对照；不将其代码链接进本仓库其他内容。
- Balise 编码与 ETCS 报文解码只适用于授权测试台架/离线文件分析；不得用于干扰真实铁路信号设备或列车无线通信。
