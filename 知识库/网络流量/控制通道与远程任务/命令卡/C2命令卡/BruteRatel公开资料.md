# Brute Ratel C4 公开资料与许可边界（R-C2-18）

- 服务：Brute Ratel C4 官方发布、许可与 External C2 公开资料核对 ｜ 端口：`<CALLBACK_PORT>`、`<EXTERNAL_C2_PORT>` ｜ 动作：读取官方发布说明与 EULA、核对下载包摘要、查看 MITRE ATT&CK 软件条目与 External C2 规范，明确商业许可下的静态研究边界 ｜ 工具：`curl`、`grep`、`md5sum`、`git`、浏览器或 PDF 阅读器 ｜ 适用系统与版本：Brute Ratel C4 官方商业版本；本卡未安装或运行该软件，按官网、EULA、MITRE ATT&CK 与公开规范核对（发布版本以官网当前页面为准） ｜ 前提：仅在合法授权和有效商业许可下使用；不得下载、分发、破解或绕过许可；不尝试获取未授权下载包；公开资料只用于检测映射、合规评估和授权演练准备 ｜ 占位符：`<RELEASE_NOTES_FILE>`、`<INSTALLER_FILE>`、`<EULA_PDF>`、`<EXTC2_DIR>`、`<MITRE_HTML>`、`<LICENSE_USER_ID>`、`<ACTIVATION_KEY>`、`<C2_HOST>`、`<EXTERNAL_C2_HOST>` ｜ 证据状态：文档核对

## 官方发布与完整性核对

`curl -sS https://bruteratel.com/release_notes/releases.txt -o <RELEASE_NOTES_FILE>`
条件：需要核对当前公开版本、发布日期与发布说明时使用；只访问官方域名，下载文件保存在隔离目录，不执行其内容。
作用：保存官方发布说明文本；官网发布说明记录当前版本、历史版本、状态（Active、Previous、Deprecated）及对应 MD5，用于版本基线核对。
`grep -Ei 'Catalyst|Mercury|Odyssey|MD5|v2\\.' <RELEASE_NOTES_FILE> | head -n 40`
条件：已获得官方发布说明文件后核对版本名称与摘要字段时使用；不同时间页面内容会变化，需记录核对日期。
作用：提取版本名、状态和 MD5 行；公开资料显示 2026 年曾列出 Catalyst、Mercury、Odyssey 等版本条目，具体以当日官方文本为准。
`md5sum <INSTALLER_FILE>`
条件：只有从合法商业账号下载到安装包、且已核对文件来源时才使用；本卡不提供下载地址或激活信息。
作用：计算安装包 MD5 并与官方发布说明中的 MD5 对比；不一致时停止安装并重新核验来源，不能忽略校验直接运行。
`curl -sS https://bruteratel.com/assets/Brute-Ratel-EULA.pdf -o <EULA_PDF>`
条件：部署前核对许可条款时使用；PDF 仅用于阅读，不在公共仓库保存带个人信息的授权文件。
作用：保存官方 EULA；公开条款说明其为商业限时许可，限制分发、反向工程、反编译以及单用户/单服务器使用范围，具体以实际签署版本为准。

## 功能与检测资料核对

`curl -sS https://attack.mitre.org/software/S1063 -o <MITRE_HTML>`
条件：需要把 Brute Ratel 行为映射到公开检测资料时使用；页面用于研究检测点，不提供绕过检测或规避终端安全的方法。
作用：保存 MITRE ATT&CK 软件条目 S1063；公开条目汇总端口扫描、TCP External C2、加密载荷配置、哈希 API 等已公开 TTP，可作为检测规则和日志字段设计的参考资料。
`git clone https://github.com/paranoidninja/Brute-Ratel-External-C2-Specification.git <EXTC2_DIR>`
条件：需要理解 External C2 公开接口协议时使用；仓库为独立公开规范，不代表官方客户端下载源，使用前核对 README、提交时间与许可。
作用：获取 External C2 规范仓库；公开说明描述 SMB/TCP badger 通过命名管道连接并传输加密/编码数据，阅读时应接受 `<EXTERNAL_C2_HOST>` 等占位符，不连接真实目标。
`grep -RIn -E 'named pipe|SMB|TCP|base64|encrypt' <EXTC2_DIR> | head -n 30`
条件：静态阅读规范或示例时使用；只查看本地克隆文本，不执行仓库内脚本，不构造针对真实主机的连接。
作用：定位命名管道、SMB/TCP 与编码相关描述；可结合 MITRE 条目与网络传感器日志建立 External C2 检测假设，具体字段以实际版本和规范为准。

## 授权与使用边界（文档核对）

- 官方下载与激活需要有效 License User-ID 与 Activation Key；本卡不记录、不展示、不传播任何授权凭据或序列号。
- 公开功能页列出的能力包括 DOH 与 HTTPS 通道、Badger SMB/TCP、通过合法外部服务提供的 External C2、间接系统调用与进程注入等；这些描述用于威胁建模和授权演练规划，不用于绕过终端防护。
- 商业许可限制反向工程、反编译、修改、分发与多用户共享；检测研究应使用公开文档和自有实验记录，禁止分发安装包或破解版本。

## 预期输出与失败分支

- 官方页面可访问时，发布说明与 EULA 应成功保存为非空文件；若返回重定向、404、证书错误或空文件，先核对 URL 与网络状态，不应从第三方镜像补下载安装包。
- `md5sum` 输出与官方发布说明不一致时，说明文件损坏、来源不对或被替换；停止执行并重新从合法账号下载核验。
- MITRE ATT&CK 页面与 GitHub 公开规范可能随站点调整路径或内容；保存文件为空、HTML 不是目标条目或仓库克隆失败时，记录核对日期与错误，改用官方文档或浏览器人工核对。
- 本卡未在本地安装或运行 Brute Ratel C4，所有命令输出均为官方资料与文件格式的文档核对，不给出实际回调、payload 生成或会话结果。
- 无法获得合法许可时，只保留公开资料层面的静态分析，不使用任何破解、绕过许可或未授权下载方式。

## 对应检测观测

- 主机侧关注异常 External C2 命名管道、安装/许可相关文件、异常认证与授权页面访问；若合法部署用于演练，应记录安装路径、版本、服务进程和许可使用范围。
- 网络侧关注 DOH 与 HTTPS 回连、Badger SMB/TCP 连接、External C2 中继与周期性通信；检测假设应与公开的 MITRE S1063 条目和传感器字段交叉验证，参考 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 与 [Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md)。
- 公开规范中的命名管道与 SMB/TCP 传输可与 [SMB命名管道远程通道](../../代码卡/transport/SMB命名管道远程通道.md)、[命名管道P2P](../../代码卡/channel/命名管道P2P.md) 对照；演练后按 [收尾与销毁](收尾与销毁.md) 保全证据并清理。

## 来源与许可

- 官网：`https://bruteratel.com/`；功能页：`https://bruteratel.com/tabs/features`；发布说明：`https://bruteratel.com/release_notes/releases.txt`；EULA：`https://bruteratel.com/assets/Brute-Ratel-EULA.pdf`。
- 公开检测与接口资料：MITRE ATT&CK `https://attack.mitre.org/software/S1063`；External C2 规范仓库 `https://github.com/paranoidninja/Brute-Ratel-External-C2-Specification`（许可以上游仓库为准）。
- Brute Ratel C4 为 Dark Vortex 商业专有软件，本卡未下载、安装或执行该软件；本文为原创整理，采用 MIT 许可，仅引用公开文档与公开信息。
