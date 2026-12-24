# 上游原文说明：Wi-Fi 公开案例与复现材料（KRACK、Dragonblood、WPS Pixie Dust、PMKID）

本目录归档 `WiFi公开案例对照.md`（R-DEEP-037）引用的公开测试脚本与源码，取得与归档日期均为 **2026-12-24**。所有上游文件按原样复制，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。全部材料仅用于自有设备与隔离靶场的授权复现核对，本批未运行这些攻击脚本。

## 来源 1：krackattacks-scripts（KRACK 密钥重装测试套件）

- 仓库：<https://github.com/vanhoefm/krackattacks-scripts>
- 固定提交：`2dc8012adc18ee1c567b428e095837d0bc0793fd`（`git clone --depth 1`）
- 取得方式：浅克隆后从 `krackattack/` 子目录原样复制测试脚本与配置相关说明，未复制其内嵌完整 hostap 树
- 许可：BSD 2-Clause（项目自身许可说明见 `README.upstream`：`Software of project krackattacks is licensed under the 2-clause BSD license`；`COPYING` 为内嵌 hostap/wpa_supplicant 的 BSD 许可文本；脚本头注释标 `BSD license`）
- 说明：**独立归档，不并入自写 MIT 内容**；脚本会启动自带 `hostapd` 并向无线接口发包，只能在隔离授权靶场使用。

| 文件 | 上游原路径与内容 |
| --- | --- |
| [krackattacks-scripts/krack-test-client.py](krackattacks-scripts/krack-test-client.py) | `krackattack/krack-test-client.py`；客户端密钥重装测试主脚本，`-i` 指定接口解析（`argv_get_interface`，L573）、`-i` 启动时拉起自带 hostapd 与缺失报错（L470–478）、`--help` 与参数表（L618–620：`--replay-broadcast`、`--group`、`--tptk`、`--tptk-rand`、`--gtkinit`、`--debug`）及主流程参数消费（L632 起） |
| [krackattacks-scripts/krack-ft-test.py](krackattacks-scripts/krack-ft-test.py) | `krackattack/krack-ft-test.py`；FT（802.11r）握手密钥重装测试脚本，把剩余参数转交被测 `wpa_supplicant` 进程（L111 `subprocess.Popen(sys.argv[1:])`），`-i` 与 `--help` 参数处理（L135–153） |
| [krackattacks-scripts/README.upstream](krackattacks-scripts/README.upstream) | 仓库根 `README`：项目说明与 BSD 2-Clause 许可声明（对应脚本内提示的 README 说明） |
| [krackattacks-scripts/COPYING](krackattacks-scripts/COPYING) | 仓库根 `COPYING`：内嵌 hostap/wpa_supplicant BSD 许可原文 |

## 来源 2：pixiewps（WPS Pixie Dust 离线 PIN 计算）

- 仓库：<https://github.com/wiire-a/pixiewps>
- 固定提交：`30c22cf59e09c732682a733227a652cc9fe0685f`（`git clone --depth 1`）
- 许可：GPL-3.0（原文见 [pixiewps/LICENSE.md](pixiewps/LICENSE.md)）
- 说明：**独立归档，不并入自写 MIT 内容**；离线数学计算程序，输入为抓包或测试报文导出的 WPS M1/M2/M3 参数。

| 文件 | 上游原路径与内容 |
| --- | --- |
| [pixiewps/pixiewps.c](pixiewps/pixiewps.c) | `src/pixiewps.c`；Pixie Dust 与 PIN 离线枚举入口、模式参数处理（`mode_auto` L478、`--mode` 等参数分支 L505–604）、用法与模式名打印（`v_usage` 输出 L627–633） |
| [pixiewps/pixiewps.h](pixiewps/pixiewps.h) | `src/pixiewps.h`；退出码常量（`PIN_FOUND 0` L34、`PIN_ERROR 1` L35、`ARG_ERROR 3` L37）、`MODE_LEN = 5`（L29）、`p_mode_name` 弱随机源模式表（L69：`RT/MT/CL`、`eCos simple`、`RTL819x`、`eCos simplest`、`eCos Knuth`）与 `v_usage` 参数说明（L181 起） |
| [pixiewps/LICENSE.md](pixiewps/LICENSE.md) | GPL-3.0 许可原文 |

## 来源 3：dragondrain-and-time（Dragonblood SAE DoS 与计时侧信道测试）

- 仓库：<https://github.com/vanhoefm/dragondrain-and-time>
- 固定提交：`82616a731032b0abca69acebfeda4574960bd5f4`（`git clone --depth 1`）
- 许可：GPL-2.0-or-later（`dragondrain.c` 文件头声明 `either version 2 of the License, or (at your option) any later version`，许可正文见 `LICENSE`；另附 `LICENSE.OpenSSL` 说明 OpenSSL 双重许可）
- 说明：**独立归档，不并入自写 MIT 内容**；`dragondrain` 与 `dragontime` 会向无线接口注入 SAE Commit 帧，仅限书面授权的隔离靶场。

| 文件 | 上游原路径与内容 |
| --- | --- |
| [dragondrain-and-time/dragondrain.c](dragondrain-and-time/dragondrain.c) | `src/dragondrain.c`；SAE Commit 洪泛/CPU 消耗测试，`usage`（L676 起）列明 `-d iface`、`-a bssid`、`-c chan`、`-g group`（19/21）、`-r rate`、`-n num` 伪造 MAC 数（默认 256）、`-i`/`-p` burst 与 `-M` 队列行为等选项 |
| [dragondrain-and-time/dragontime.c](dragondrain-and-time/dragontime.c) | `src/dragontime.c`；SAE Commit 响应时间差测量，`usage`（L869 起）列明 `-d`、`-c`、`-a`、`-o file`（测量输出文件）、`-g group`、`-i` 注入间隔与 `-t` 超时 |
| [dragondrain-and-time/LICENSE](dragondrain-and-time/LICENSE) | GPL-2.0 许可正文 |
| [dragondrain-and-time/LICENSE.OpenSSL](dragondrain-and-time/LICENSE.OpenSSL) | OpenSSL 许可说明 |

## 已核对但未全文归档的公开分析报告

- KRACK 官方研究报告页 <https://www.krackattacks.com/>（对应仓库 <https://github.com/vanhoefm/krackattacks>，提交 `e3745400ba9ead2dec7e1393e0e521cf14c18d55`，`index.html`）：2026-12-24 核对；网页未声明再分发开源许可，按库内建设目标不全文归档，主文档仅登记出处、版本并引用摘要级结论。
- Dragonblood 官方研究页 <https://wpa3.mathyvanhoef.com/>（对应仓库 <https://github.com/vanhoefm/dragonblood>，提交 `fb7a2394afae8db6f69a27cc92fc8b9a63e332e2`，`index.html`）：2026-12-24 核对，同上不全文归档。
- hashcat 官方论坛公告 `New attack on WPA/WPA2 using PMKID`（<https://hashcat.net/forum/thread-7717.html>）：2026-12-24 通过 `Invoke-WebRequest` 核对页面标题 `New attack on WPA/WPA2 using PMKID` 与正文摘要；论坛网页未声明再分发许可，不全文归档，主文档按来源报告口径归纳其原理、影响与限制。
- 上述网页与脚本的原始下载副本为可再生下载件，本库不重复发布；离线阅读以库内源码归档与主文档中的出处信息为准。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`README.md` 与 `SHA256SUMS.txt` 自身未列入清单。
