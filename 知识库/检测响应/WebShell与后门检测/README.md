# WebShell 管理工具与查杀：菜刀 / 蚁剑 / 冰蝎 / 哥斯拉（R-AUDIT-17）

## 1. 标题与范围

本文补 RED-HANDOFF 的 R-AUDIT-17 行：四类常见 WebShell 管理客户端的通信与载荷特征、加密/流量形态对比、服务端线索与查杀规则、授权样本处理规范。证据状态为 `静态摘录`：蚁剑与 YARA 规则结论取自 [上游原文](上游原文/README.md) 的固定提交原文，未在本地部署 Web 服务、未运行任何客户端或 WebShell 样本、未抓包、未加载 YARA 规则，也未对第三方站点执行查杀。校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

适用范围：隔离靶场、自有代码仓库与已授权主机/日志的事后排查。所有连接参数用 `<WEBSHELL_URL>`、`<PASS>`、`<ENCODE_KEY>`、`<TARGET_HOST>` 表示；示例地址仅 `127.0.0.1`、`10.0.0.0/8`、`192.0.2.10`；不给出真实口令、真实 C2 地址、真实 WebShell 样本或构造投递步骤。

## 2. 机制与材料拆解

### 2.1 蚁剑（AntSword）：编码器与解码器的源码证据

上游 [AntSword/source/core/base.js](上游原文/AntSword/source/core/base.js) 的 `Base` 类在构造函数中设置默认 `encoder` 为 `'default'`，其 `__encoder__.default(pwd, data)` 实现为 `data[pwd] = data['_']; delete data['_']; return data;`，即把待执行内容直接放进以连接密码 `<PASS>` 命名的 POST 字段；同文件 `static get supportRawBody()` 返回 `true`，说明支持原始请求体模式，流量形态不唯一。

上游 [AntSword/source/core/php/encoder/base64.js](上游原文/AntSword/source/core/php/encoder/base64.js) 给出 PHP base64 编码器的精确输出形态：

```js
data[randomID] = Buffer.from(data['_']).toString('base64');
data[pwd] = `@eval(@base64_decode($_POST['${randomID}']));`;
```

其中 `randomID` 由 `use-random-variable` 配置决定：开启时取 `antSword['RANDOMWORDS']`，否则由 `RandomLowercase()` 与 `Math.random().toString(16).substr(2)` 拼接。因此**请求侧稳定特征不是固定字段名，而是"密码字段的值为一个 `@eval(...)` 形式的 PHP 短语句，另一个随机名字段承载 base64 载荷"**。

上游 [AntSword/source/core/php/decoder/default.js](上游原文/AntSword/source/core/php/decoder/default.js) 的 `asoutput()` 返回 `function asenc($out){ return $out; }`，即默认解码器对响应原样回传；其他解码器可替换 `asenc` 对输出做编码，故响应侧不应只匹配明文。

上游 [AntSword/source/core/php/template/base.js](上游原文/AntSword/source/core/php/template/base.js) 的基础信息模板常见标识符包括 `dirname($_SERVER["SCRIPT_FILENAME"])`、`php_uname()`、`posix_getpwuid(@posix_geteuid())`、`function_exists(...)` 与 `pdo_drivers()`；`probedb` 模板枚举 `mysql_close`、`mysqli_close`、`sqlsrv_close`、`pg_close` 等函数名。这些是**服务端链路/审计日志**中的可疑调用组合，而非单一文件名特征。

### 2.2 菜刀（China Chopper）：YARA 字节序列证据

上游 [yara-rules/webshells/WShell_ChinaChopper.yar](上游原文/yara-rules/webshells/WShell_ChinaChopper.yar) 给出两条静态规则：

- `webshell_ChinaChopper_php` 的字节序列对应 `<?php @eval($_POST[<密码字段>]);?>`，中间用 `??` 通配密码字段名；
- `webshell_ChinaChopper_aspx` 的字节序列含 `<%@ Page Language=...JavaScript...%>` 与 `<%eval(Request.Item[...` 及 `unsafe` 字面量。

规则作者与日期写在 `meta` 中，文件头注明 `This Yara ruleset is under the GNU-GPLv2 license`。该规则说明菜刀类小马的典型形态是**极短的一句话 `eval`/`assert` 加固定请求参数**，服务端文件体积极小、没有明显长字符串；仅靠文件大小或 `eval` 单词会产生大量误报，需结合字节通配结构与访问日志中的短 POST 高频请求。

### 2.3 冰蝎与哥斯拉：出处登记与核对边界

- **冰蝎（Behinder）**：上游仓库 https://github.com/rebeyond/Behinder（提交 `2e2817ae70462a02281c8d96d4cd44c19e5c55b0`）仅含 `README.md`、`SECURITY.md`，无源码且未附 LICENSE，本库**未复制其内容**。通信侧的密钥协商、动态二进制与加密细节标「写卡时核对」，不在本文断言具体字节或算法参数。
- **哥斯拉（Godzilla）**：上游仓库 https://github.com/BeichenDream/Godzilla（提交 `a5558e6c37139ebb0b7b4491dc3ea7ce8d8f9e49`）未附 LICENSE，本库**未复制其内容**。其 README 记载内置 3 种 Payload 与 6 种加密器，列有 `JavaDynamicPayload`（`JAVA_AES_BASE64`、`JAVA_AES_RAW`）、`CShapDynamicPayload`、`PhpDynamicPayload`（`PHP_XOR_BASE64`、`PHP_XOR_RAW`）及 `.jsp`/`.jspx`/`.aspx`/`.asmx`/`.ashx`/`.php` 后缀；此处仅作来源登记，具体加密封装与默认参数须「写卡时核对」。
- 两者共同趋势是**载荷加密 + 动态生成/内存加载**，使基于一句话明文的文件规则与基于固定字面量的网络规则失效；检测主战场转向服务端进程行为、Web 目录写入与会话/请求节律。

### 2.4 加密与流量形态对比

| 工具 | 请求形态（静态可核对部分） | 加密/编码形态 | 服务端线索 | 主要盲区 |
| --- | --- | --- | --- | --- |
| 菜刀 | 短 POST 到 `<WEBSHELL_URL>`，密码参数承载 `eval` 语句 | 明文一句话，少量 Base64 参数值 | 一句话 `eval($_POST[...])`；见 [ChinaChopper 规则](上游原文/yara-rules/webshells/WShell_ChinaChopper.yar) | 变形/加密免杀版本不适用 |
| 蚁剑 | 密码字段 + 随机名载荷字段；支持 Raw Body | 默认明文；可选 base64/rot13/chr 等编码器，`asenc` 控制响应编码 | `@eval(@base64_decode($_POST[...]))`、`asenc`、`php_uname()`、`pdo_drivers()` 等模板片段 | 自定义编码器与 Raw Body 会改写请求形态 |
| 冰蝎 | 加密 POST；具体握手与密钥字段「写卡时核对」 | 加密传输，明文特征少 | Web 目录新增脚本、异常进程树、加密请求对应的脚本执行 | 文件规则与字面量网络规则失效 |
| 哥斯拉 | 加密 POST（`BASE64`/`RAW` 形态）；默认参数「写卡时核对」 | README 记载 AES、XOR 类加密器与动态 Payload | `<WEBSHELL_URL>` 对应脚本的编译/动态执行与插件加载痕迹 | 动态 Payload 与内存加载无静态文件 |

### 2.5 服务端查杀规则与授权样本处理规范

上游 [yara-rules/webshells_index.yar](上游原文/yara-rules/webshells_index.yar) 以 `include` 组合 `WShell_ChinaChopper.yar`、`WShell_ASPXSpy.yar`、`WShell_THOR_Webshells.yar` 等规则；[WShell_ASPXSpy.yar](上游原文/yara-rules/webshells/WShell_ASPXSpy.yar) 的 `Backdoor_WebShell_asp` 用 `3 of ($string*) or $plugin` 组合 `CmdShell`、`ADSViewer`、`ASPXSpy.Bin`、`PortScan`、`Test.AspxSpyPlugins`；[WShell_THOR_Webshells.yar](上游原文/yara-rules/webshells/WShell_THOR_Webshells.yar) 的 `Weevely_Webshell` 以 `$php at 0 and all of ($s*) and filesize > 570 and filesize < 800` 约束脚本大小与混淆结构。这些规则可直接作为**规则写法范本**，但均为 GPL-2.0 独立归档，不并入自写 MIT 内容；上线前须按自有 Web 目录基线回归误报。

授权样本处理规范：

1. 只在隔离靶场或自有授权主机取样；样本入库前去除真实域名、真实口令、真实令牌与业务数据，占位为 `<PASS>`、`<DOMAIN>`、`<TARGET_HOST>`。
2. 不提交可执行 WebShell 文件、编译产物、内存转储与真实密钥；仅保留脱敏后的规则文本、哈希与静态摘录，哈希只作核对不直接当恶意判定。
3. `yara` 扫描只读挂载副本，不在生产 Web 目录执行样本；规则命中先做文件来源与变更单核对，再按事件响应流程隔离。
4. 证据状态区分「来源报告」与本机结果：本文为 `静态摘录`，未运行 YARA 或客户端；实际命中率、误报率与解密流量样例须在靶场实测后单独标注 `靶场实测`。

## 3. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| Web 访问日志 | `remote_addr`、`method`、`uri`、`status`、`request_body_len`、`body_bytes_sent`、`user_agent`、`request_time`；`<WEBSHELL_URL>` 的短 POST 高频、固定字节长度档位、单 UA 长周期复用 | 健康检查、API 轮询、合法上传接口与单点登录回调同样短 POST 高频；需按资产白名单和进程归因收敛 | 写卡时核对 |
| 反向代理 / WAF 日志 | `host`、`uri`、`http.header_names`、`http.user_agent`、`request_body_len`、`action`；密码字段与随机载荷字段共存形态 | 编码器变更、Raw Body 或加密传输会绕过字面量规则；误拦截合法 Base64 上传 | 写卡时核对 |
| 文件与主机遥测 | Web 目录新增/改动脚本；YARA 规则命中元数据；Sysmon EID 11（FileCreate）、EID 1（ProcessCreate）中 Web 服务进程派生 `cmd`/`sh`/`powershell` | 正常应用部署与 CMS 插件安装会写入脚本；`eval` 单关键字在 PHP 应用中极常见，须组合字节结构与变更窗口 | 写卡时核对 |
| 加密流量侧 | `conn.log` `duration`、`orig_bytes`/`resp_bytes` 长度分布；`ssl.log` 的 `server_name`/ALPN；TLS 终止后的 POST 节律 | 加密 WebShell 与正常 AJAX/API 在元数据层高度相似；无进程归因时不宜单独告警 | 写卡时核对 |
| 样本与规则治理 | 规则文件 SHA-256、命中规则名、样本来源工单号、脱敏复核记录 | 哈希与规则版本变化需同步更新台账；旧规则集 TLP 与许可不同，不得混用 | 写卡时核对 |

核对清单（逐项确认后再写检测规则或代码卡）：

1. [ ] 核对 Web 根目录清单与合法部署窗口，建立脚本新增基线；确认 Web 服务进程子进程白名单。
2. [ ] 核对代理是否记录请求体长度、头顺序与状态码；是否仅记录脱敏字段，不落盘 `<PASS>` 与载荷正文。
3. [ ] 按编码器/解密方式分别核对规则覆盖范围：明文一句话、编码器变形、加密动态 Payload 三类不能共用一套字面量规则。
4. [ ] 在隔离靶场加载 YARA 规则前核对 GPL-2.0 许可与自有规则集兼容性；规则命中仅作线索，不直接作为处置依据。
5. [ ] 核对样本脱敏、哈希归档与清除流程；未在靶场实测前不写 `靶场实测`，ATT&CK ID 未核对前写「写卡时核对」。

## 4. 来源与许可

- 来源 1：AntSwordProject/antSword，[base.js](上游原文/AntSword/source/core/base.js)、[template/base.js](上游原文/AntSword/source/core/php/template/base.js)、[encoder/base64.js](上游原文/AntSword/source/core/php/encoder/base64.js)、[decoder/default.js](上游原文/AntSword/source/core/php/decoder/default.js)；原始地址 https://github.com/AntSwordProject/antSword；固定提交 `4ab11f821d7e2545dfaa003f1c764087eb4086a1`；取得时间 2026-12-24；许可 MIT License（[LICENSE](上游原文/AntSword/LICENSE)）。
- 来源 2：yara-rules/rules，[webshells_index.yar](上游原文/yara-rules/webshells_index.yar)、[WShell_ChinaChopper.yar](上游原文/yara-rules/webshells/WShell_ChinaChopper.yar)、[WShell_ASPXSpy.yar](上游原文/yara-rules/webshells/WShell_ASPXSpy.yar)、[WShell_THOR_Webshells.yar](上游原文/yara-rules/webshells/WShell_THOR_Webshells.yar)；原始地址 https://github.com/yara-rules/rules；固定提交 `0f93570194a80d2f2032869055808b0ddcdfb360`；取得时间 2026-12-24；许可 GNU GPL v2（[LICENSE](上游原文/yara-rules/LICENSE)），**独立归档，不并入自写 MIT 内容**。
- 来源 3（仅登记，未复制原文）：https://github.com/rebeyond/Behinder 提交 `2e2817ae70462a02281c8d96d4cd44c19e5c55b0`、https://github.com/BeichenDream/Godzilla 提交 `a5558e6c37139ebb0b7b4491dc3ea7ce8d8f9e49`；两仓库均未附 LICENSE，无源码，仅作出处核对，细节标「写卡时核对」。详细归档说明见 [上游原文/README.md](上游原文/README.md)。
- 证据状态：`静态摘录`。未运行客户端、未生成或执行 WebShell、未加载 YARA 规则、未采集流量与主机事件；未归档上游的细节均按「写卡时核对」处理。
- 适用条件：仅用于授权靶场、自有代码与已授权事件的检测规则推导与样本治理；本文为项目原创补写，采用 MIT 许可（[本项目自写片段](../../参考资料/来源说明/本项目自写片段.md)）；第三方原文遵守各自许可与署名要求。
