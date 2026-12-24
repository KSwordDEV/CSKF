# Malleable C2 Profile：http-get 与 http-post 块
语言/运行时：Cobalt Strike Malleable C2 Profile（纯文本配置；附带 Python 3.11+ 校验脚本） ｜ 平台与架构：Cobalt Strike teamserver（自有许可副本，Linux/Windows）+ Beacon 客户端 ｜ 依赖与版本：Cobalt Strike 4.x（以自有许可版本实际支持为准）、`c2lint`（随许可副本提供）、Python 3.11+（本卡自带 lint 辅助脚本，仅标准库） ｜ 前提与权限：仅使用自有许可副本或公开模板自行改写；仅隔离靶场与自有域名；不得复制或分发无许可的 Cobalt Strike 二进制/完整商业 profile ｜ 动作：编写并替换占位符，得到含 `http-get`/`http-post`、`sleep`/`jitter`/`useragent` 与 `http-config` 的 profile，先用本卡脚本做结构检查，再用授权副本的 `c2lint` 校验并由 teamserver 加载 ｜ 占位符：`<C2_HOST>`、`<URI>`、`<SLEEP_MS>` ｜ 证据状态：文档核对

## 用途、范围与许可边界

本卡对应 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的需求行 R-C2X-13，交付 Cobalt Strike Malleable C2 profile 中决定 HTTP Beacon 外观与节奏的配置：全局 `set sleeptime`/`set jitter`/`set useragent` 等选项、`http-config`、`http-get` 与 `http-post` 的 `set uri`、`client`/`server` 下的 `header`/`metadata`/`id`/`output`，以及校验流程。`http-stager` 只作概述；`stage`、`post-ex`、`process-inject` 属于 R-C2X-90，`dns-beacon`/`smb-beacon`/TCP/SSH 传输块属于 R-C2X-91，本卡不展开。

安全与许可边界：

- Cobalt Strike 是商业软件，使用 teamserver、Beacon 与随附的 `c2lint` 需要有效许可。本卡不提供破解、盗版、许可文件或任何绕过许可的步骤，也不分发其二进制与完整商业 profile。
- 示例 profile 为本卡原创，依据公开语法说明与公开 reference profile 整理语法，不是官方完整模板；也可以改用公开模板自行改写，但须遵守原模板许可并核对版本。
- 仅用于已授权红队行动或隔离靶场、自有域名与自有测试主机。示例中的 `lab.example`、`https://lab.example/portal/`、`/api/v1/feed` 均为虚构值，不写真实 C2 地址、令牌、凭据与密钥。
- Malleable C2 只改变 Beacon 通信在 HTTP 事务中的外观与节奏，不改变 Beacon 的任务执行、注入与内存逻辑。改 UA/URI 只降低简单规则命中，不能据此声称绕过所有检测。

证据状态为「文档核对」。本机没有授权的 Cobalt Strike 副本，**c2lint 未运行**，文中的 `c2lint` 输出是公开资料里的示意而非本机结果；本卡自带的 Python 结构检查脚本已在本机运行自检，记录见「代码单元：结构检查脚本」之后。

## 与 D02/D03/D04 的关系

Malleable C2 profile 是 Cobalt Strike 自有的声明式配置语言，**不复用**库内自研 C2 的 D03 信封与 D04 服务端 API；两者不兼容，也不能互相加载：

| 维度 | 自研 C2（D03/D04） | 本卡 Cobalt Strike Malleable C2 |
| --- | --- | --- |
| 线路格式 | 4 字节大端长度前缀 + UTF-8 JSON 信封（`v`/`type`/`sid`/`tid`/`seq`/`total`/`enc`/`ts`/`data`），或 HTTP 上的同名字段 JSON 信封 | profile 只描述 Beacon 自带数据（元数据、会话 id、任务输出）如何变换与存放；载荷内部格式由 Beacon 决定，profile 不定义字段 |
| HTTP 端点 | `<URI>/register`、`<URI>/poll`、`<URI>/result` 等，`Authorization: Bearer` 鉴权 | `http-get`/`http-post` 的 `set uri` 指定事务路径，没有 Bearer 头概念；会话与数据保护由 Beacon 自身机制处理 |
| 节奏 | `interval ×（1 ± jitter/100）`，`jitter` 0–90 | `set sleeptime`（毫秒）与 `set jitter`（0–99 的百分比），另有 `data_jitter` 改变响应长度 |
| 校验 | D03/D04 短码与退出码 | 自有许可副本随附的 `c2lint`；本卡脚本只做结构检查 |

可沿用 D02 的部分：占位符尖括号写法与隔离靶场取值约束（`<C2_HOST>`、`<URI>`）、不写真实地址与凭据、证据状态四级标签、辅助脚本的退出码分类（0 成功、1 参数错误、3 校验失败）。D02 固定表没有 `<SLEEP_MS>`，它由本卡定义：单位为毫秒，对应 `set sleeptime`；按 D02 默认 `<BEACON_INTERVAL>` 60 秒换算为 `60000`。`jitter` 取 D02 默认 `<JITTER>` 的 `20`。

## 语法与语义

以下关键字按 2026-12-22 可公开访问的 Cobalt Strike 官方页面、`Cobalt-Strike/Malleable-C2-Profiles` 仓库的 `normal/reference.profile` 与库内 `malleable-c2-threatexpress` 资料核对。不同 Cobalt Strike 4.x 版本支持的选项有增减，最终以自有许可版本随附的文档与 `c2lint` 为准。

### 词法与书写规则

- 语句以 `;` 结尾，块用 `{ ... }` 包裹，赋值写成 `set <选项> "<值>";`；`#` 到行尾是注释。
- 字符串值必须用双引号，不能用单引号。字符串内双引号写 `\"`，反斜杠写 `\\`；公开资料列出的转义还有 `\n`、`\r`、`\t`、`\xHH`（如 `\x1F\x8B`）与 `\uHHHH`。字符串内的分号不需要转义，`!@#$%^&*()` 等字符无需转义（`jquery-c2.4.9.profile` 第 16–34 行的参数写法提示）。
- 字符串不能跨行书写；缺少分号、引号未闭合、使用单引号都会让 `c2lint` 编译失败。

### 全局选项

写在文件顶层、任何块之外：

| 选项 | 写法与取值 | 语义 |
| --- | --- | --- |
| `sleeptime` | `set sleeptime "60000";`，毫秒 | Beacon 默认休眠与回连间隔 |
| `sleep` | 参考 profile 注释给出的替代写法 `set sleep "20 25";`（20 秒、25% 抖动）或 `set sleep "1d 13h 34m 45s 25j";` | 把休眠与抖动写在一个选项里；与 `sleeptime` 二选一，是否支持取决于版本 |
| `jitter` | `set jitter "20";`，0–99 | 回连间隔的抖动百分比。公开资料对实际区间的描述不完全一致（±jitter 或 `[sleeptime×(1−jitter), sleeptime]`），检测时按「近似周期 + 抖动带」处理，不依赖精确公式 |
| `useragent` | `set useragent "Mozilla/5.0 ...";` | `http-get`/`http-post` 请求使用的 User-Agent；库内 `MalleableExplained.md:119` 记录 CS 4.2 前上限 128 字符、4.2 起 255 字符 |
| `data_jitter` | `set data_jitter "64";`，非负整数 | 向 `http-get`/`http-post` 服务端输出追加长度不超过该值的随机内容，使响应长度不固定 |
| `host_stage` | `set host_stage "false";` | 是否由 teamserver 托管 stager；不用分阶段载荷时设 `false` |
| `sample_name` | `set sample_name "CSKF Lab HTTP Profile";` | profile 名称，出现在报告里，不改变流量 |
| `headers_remove` | `set headers_remove "header-1,header-2";` | 从 HTTP 客户端请求中移除的默认头列表（reference profile 列出） |

`trust_x_forwarded_for` 不是顶层全局选项，而是 `http-config` 块内的选项，见下节。

### http-get

下面代码块是 `http-get` 的块结构示意，列出一个可校验组合的层级与注释：

```text
http-get {
    set uri "<URI>";                 # 必需；可用空格分隔多个 URI，Beacon 按主机随机选一个
    set verb "GET";                  # 事务方法
    client {                         # Beacon 发出的请求
        header "Name" "Value";       # 追加请求头，可多条
        parameter "k" "v";           # 追加固定查询参数，可多条
        metadata {                   # 元数据（主机、用户、进程等）的变换与存放位置
            base64url;               # 变换，可多条，按书写顺序执行
            prepend "sid=";          # 前缀
            header "Cookie";         # 终止语句：放进指定请求头
        }
    }
    server {                         # teamserver 返回的响应
        header "Name" "Value";       # 响应头
        output {                     # 下发任务的变换与存放位置
            mask;
            base64url;
            prepend "{\"data\":\"";
            append "\"}";
            print;                   # 终止语句：放进响应体
        }
    }
}
```
条件：仅作语法示意，不单独运行；关键字与块层级按公开文档与 reference profile 核对，可校验的完整 profile 见下文「代码单元：原创示例 profile」。
检测/噪声：不产生流量；这些固定关键字也是配置文本扫描的字段共现对象，见 [检测映射](../../C2流量与协议特征/检测映射.md) 第 3.1 节。

- `set uri` 是 `http-get` 的必需局部选项。公开写法说明要求 `http-get` 与 `http-post` 的 URI 互不重复；本卡脚本据此报错，`c2lint` 与 teamserver 的实际行为以许可版本为准。
- `metadata` 块描述 Beacon 元数据的变换链与终止位置。官方默认 profile 与库内 jQuery profile 都把它放进 `Cookie` 头（`base64; header "Cookie";` 或 `base64url; prepend "__cfduid="; header "Cookie";`）。
- `server.output` 必须以 `print` 终止（公开写法说明与 reference profile 一致），否则 `c2lint` 报错。

### http-post

下面代码块是 `http-post` 的块结构示意：

```text
http-post {
    set uri "<URI>/submit";
    set verb "POST";                 # CS 3.6 起也可设 "GET"
    client {
        header "Name" "Value";
        id {                         # 会话标识的变换与存放位置
            base64url;
            parameter "id";          # 终止语句：放进查询参数
        }
        output {                     # 任务输出的变换与存放位置
            mask;
            base64url;
            print;                   # 终止语句：放进请求体
        }
    }
    server {
        header "Name" "Value";
        output { base64url; print; } # 同样必须以 print 终止
    }
}
```
条件：仅作语法示意，不单独运行；`http-post.client` 的 `id` 与 `output` 两个块缺一不可。
检测/噪声：不产生流量；`parameter`、`print` 等关键字同样是配置文本与流量侧的特征点。

- `http-post.client` 必须同时有 `id` 与 `output` 两个块：`id` 标识会话，`output` 承载任务输出；缺少任意一个都会校验失败。
- Beacon 不处理 `http-post` 的服务端响应内容（bluescreenofjeff），但 `server.output` 仍需合法并以 `print` 终止。
- 公开资料指出：`http-post.client.output` 若以 `header`、`parameter` 或 `uri-append` 终止，Beacon 会把数据分块后分多次请求发送。

### http-config

下面代码块是 `http-config` 的块结构示意，示例取值与下文示例 profile 一致：

```text
http-config {
    set headers "Date, Server, Content-Length, Content-Type, Connection";
    header "Server" "nginx";
    header "Connection" "keep-alive";
    set trust_x_forwarded_for "false";
    set block_useragents "curl*,lynx*,wget*";
}
```
条件：仅作语法示意，不单独运行；`trust_x_forwarded_for` 只在自有可信重定向器后设为 `"true"`。
检测/噪声：不产生流量；`http-config` 设置的 `Server`、`Connection` 等响应头会出现在实际响应与代理日志里。

- `http-config` 影响 teamserver 的所有 HTTP 响应。`set headers` 给出响应头的集合与顺序；未列出的头如何排列随版本，用授权副本的 `c2lint` 预览与实际响应核对。
- `set trust_x_forwarded_for` 取 `"true"` 或 `"false"`：teamserver 在重定向器后面时设 `"true"`，让服务端从 `X-Forwarded-For` 取客户端地址；没有自有可信重定向器时保持 `"false"`，否则客户端可以伪造该头影响日志与访问判断。
- `set block_useragents` 与 `set allow_useragents` 按通配符屏蔽或放行 UA（reference profile 默认 `curl*,lynx*,wget*`）。

### 数据变换与终止语句

`metadata`、`id`、`output` 块内按书写顺序从上到下执行，最后必须有一个终止语句：

| 类别 | 关键字 | 写法 | 语义 |
| --- | --- | --- | --- |
| 变换 | `base64` | `base64;` | 标准 Base64，输出可能含 `+`、`/`、`=` |
| 变换 | `base64url` | `base64url;` | URL 安全 Base64；放进 URI、查询参数或头时优先用它 |
| 变换 | `mask` | `mask;` | 每次事务生成随机 4 字节值对数据做异或，并把该 4 字节前置，便于对端还原（Cobalt Strike 3.9 发布说明） |
| 变换 | `netbios`、`netbiosu` | `netbios;`、`netbiosu;` | NetBIOS 编码（小写字母表、大写字母表） |
| 变换 | `prepend`、`append` | `prepend "text";`、`append "text";` | 在数据前或后拼接字符串，必须带一个双引号参数 |
| 终止 | `print` | `print;` | 放进 HTTP 消息体；`server.output` 只能用 `print` |
| 终止 | `header` | `header "Name";` | 放进指定请求头或响应头 |
| 终止 | `parameter` | `parameter "key";` | 放进指定 URI 查询参数 |
| 终止 | `uri-append` | `uri-append;` | 直接拼到请求 URI 后面；与 `base64` 同用可能把 `+`、`/`、`=` 带进 URI，应改用 `base64url` |

- `strrep` 不在上述数据变换语言里：它是 `stage`、`process-inject`、`post-ex` 块内 `transform-x86`/`transform-x64` 的二进制字符串替换语句（reference profile），不能写进 `metadata`/`id`/`output`。
- `parameter` 有两种用法：在 `client` 块内写 `parameter "name" "value";` 是追加固定查询参数；在 `metadata`/`id`/`output` 块内写 `parameter "key";` 是终止语句。
- `http-get.client.metadata` 用 `header`、`parameter` 或 `uri-append` 存放数据；公开资料与官方示例不把 `print` 用于 GET 元数据（GET 没有请求体），`c2lint` 是否接受以实际版本为准。

### http-stager（概述）

`http-stager` 控制分阶段载荷的下载请求：`set uri_x86 "..."`、`set uri_x64 "..."` 指定两种架构的 stager 路径；`client { header ...; parameter ...; }` 定义请求头与参数；`server { header ...; output { prepend ...; append ...; print; } }` 定义响应头与前后拼接内容。reference profile 注释说明 stager 只支持 GET；`output` 只使用 `prepend`/`append`/`print`，不做 `mask`/`base64url` 数据变换（`jquery-c2.4.9.profile:272` 与 reference profile）。完整字段见 R-C2X-90。

### 注释、转义与 c2lint

- 注释：`#` 到行尾；被注释掉的语句（如 `# header "Host" "<C2_HOST>";`）不参与编译。
- 转义：`\"`、`\\`、`\n`、`\r`、`\t`、`\xHH`、`\uHHHH`；值外层必须是双引号。
- `c2lint` 随 Cobalt Strike 分发，在许可副本目录执行 `./c2lint <profile>`（公开资料提到 Windows 副本带 `c2lint.bat`）。它检查语法、生成模拟事务并打印 `http-get`/`http-post` 的请求与响应预览，同时做单元测试，输出 `[+]` 通过、`[!]` 或 `[OPSEC]` 警告、`[-]` 错误；不同版本文字略有差异。
- 公开资料记录的检查项包括 `POST 3x check passed`、`.http-get.server.output size is good`、`.http-get.client size is good`、`.http-post.client size is good`、`.http-get.client.metadata transform+mangle+recover passed (N byte[s])`；失败示例为 `Program .http-get.client size check failed. ... must have a compiled size less than 252 bytes`。`http-get.client`/`http-post.client` 编译后体积须小于 252 字节，头与参数过多会超限。

## 占位符与替换

| 占位符 | 出现位置 | 替换规则 | 隔离靶场示例值 |
| --- | --- | --- | --- |
| `<URI>` | `http-get` 的 `set uri`、`http-post` 的 `set uri "<URI>/submit"` | 按 D02：以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，不含 `?`、`#`、空格与连续 `//` | `/api/v1/feed`（也可用 D02 默认 `/api/v1`） |
| `<SLEEP_MS>` | 顶层 `set sleeptime "<SLEEP_MS>";` | 十进制毫秒，建议 1000–86400000；等于 D02 `<BEACON_INTERVAL>`（秒）× 1000 | `60000`（对应 D02 默认 60 秒） |
| `<C2_HOST>` | 仅注释中的可选 `header "Host" "<C2_HOST>";` | 按 D02 host 格式；只在经重定向器或需要固定 Host 时取消注释 | `lab.example`（虚构）或 `127.0.0.1` |

- profile 没有「C2 地址」选项：Beacon 回连的地址、端口与是否走 HTTPS 由监听器与生成的 payload 决定，`<C2_HOST>` 只用于可选的 `Host` 头与运行说明。
- 替换方式：用编辑器查找替换，或在系统临时目录用 `sed` 生成副本（命令见下文校验步骤）。替换后的副本含靶场真实值，只放临时目录，用完删除，不提交仓库。

## 检测视角

profile 决定的都是弱特征与可迁移的结构特征，单条命中不足以定性，需要与 TLS、时序、主机侧行为关联（详见 [检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2 节与第 4 节盲区表）：

- 固定 URI 与固定 UA：示例的 `GET /api/v1/feed` 与 `POST /api/v1/feed/submit` 是固定路径；`set uri` 写多个路径时按主机固定选一个，不会每次变化。UA 固定为 profile 的 `useragent`，可能与真实浏览器版本、TLS 指纹不一致。
- 头集合与顺序：`header` 决定 `Accept`、`Accept-Language`、`Referer`、`Content-Type` 等头及其顺序，可进入 JA4H 等 HTTP 客户端指纹；`Referer` 指向的页面若与目标站点无关或不存在，是弱信号。
- 元数据与输出编码：`Cookie: sid=<base64url>`、查询参数 `?id=<base64url>`、JSON 外壳 `{"data":"..."}` 与 `{"payload":"..."}`，以及 `mask` 前置的 4 字节随机值，形成固定的前缀、字符集与长度分布；`mask` 不改变长度关系，`base64url` 无填充。
- 长度规律：`data_jitter` 让响应长度带随机尾部，但存在最小长度与固定前缀、后缀；请求体长度随任务输出变化。
- 周期与抖动：`sleeptime` 与 `jitter` 决定回连间隔落在近似周期的一个带内；`http-config` 的 `Connection: keep-alive` 与短间隔会产生长连接或复用连接。
- 服务端头与内容：`http-config` 的 `Server: nginx`、各事务的 `Content-Type: application/json; charset=utf-8`、`Cache-Control: no-cache` 与真实站点基线可能不符；响应体的 JSON 外壳内是高熵 base64url 串。
- 改 UA/URI 的局限：只换 `useragent` 与 `uri` 能避开按字面量匹配的简单规则；TLS 指纹（JA3/JA4，由 Beacon 使用的库与系统 TLS 栈决定，profile 不能直接设定）、回连时序、连接持续与复用、主机侧进程与内存行为仍然可以把流量与主机关联起来。

## 代码单元：原创示例 profile

下面代码块是本卡原创的最小 profile，保存为 `cskf-lab-http.profile`（UTF-8 无 BOM）。它含 `<URI>`、`<SLEEP_MS>` 占位符与注释中的 `<C2_HOST>`，**不是替换后可直接运行的 profile**；按上一节替换后再做结构检查与 `c2lint`。

```text
# cskf-lab-http.profile
# R-C2X-13 原创最小示例（不是 Cobalt Strike 官方完整模板，也不复制任何商业 profile）。
# 语法核对自公开文档与 Cobalt-Strike/Malleable-C2-Profiles 的 reference.profile（取得日期 2026-12-22）。
# 使用前把 <URI>、<SLEEP_MS> 换成隔离靶场值；<C2_HOST> 只出现在注释里，按需启用 Host 头。
# 本文件含占位符，不能直接交给 teamserver 或 c2lint；替换后再跑 c2lint。

set sample_name "CSKF Lab HTTP Profile";
set sleeptime "<SLEEP_MS>";
set jitter "20";
set useragent "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.109 Safari/537.36";
set data_jitter "64";
set host_stage "false";

# 作用于 teamserver 所有 HTTP 响应；信任 X-Forwarded-For 只在有重定向器时打开。
http-config {
    set headers "Date, Server, Content-Length, Content-Type, Connection";
    header "Server" "nginx";
    header "Connection" "keep-alive";
    set trust_x_forwarded_for "false";
    set block_useragents "curl*,lynx*,wget*";
}

# GET 事务：Beacon 用 Cookie 提交元数据，teamserver 在 JSON 响应体里回传任务。
http-get {
    set uri "<URI>";
    set verb "GET";
    client {
        header "Accept" "application/json, text/plain, */*";
        header "Accept-Language" "en-US,en;q=0.9";
        header "Referer" "https://lab.example/portal/";
        # 只有经重定向器或需要固定 Host 时才取消下一行注释，并替换 <C2_HOST>。
        # header "Host" "<C2_HOST>";
        metadata {
            base64url;
            prepend "sid=";
            header "Cookie";
        }
    }
    server {
        header "Content-Type" "application/json; charset=utf-8";
        header "Cache-Control" "no-cache";
        output {
            mask;
            base64url;
            prepend "{\"data\":\"";
            append "\"}";
            print;
        }
    }
}

# POST 事务：Beacon 用查询参数 id 标识会话，用 JSON 请求体回传任务输出。
http-post {
    set uri "<URI>/submit";
    set verb "POST";
    client {
        header "Accept" "application/json, text/plain, */*";
        header "Content-Type" "application/json; charset=utf-8";
        header "Referer" "https://lab.example/portal/";
        id {
            base64url;
            parameter "id";
        }
        output {
            mask;
            base64url;
            prepend "{\"payload\":\"";
            append "\"}";
            print;
        }
    }
    server {
        header "Content-Type" "application/json; charset=utf-8";
        output {
            base64url;
            print;
        }
    }
}
```
条件：仅在已授权隔离靶场或自有域名环境使用；替换 `<URI>`、`<SLEEP_MS>`（以及取消注释时的 `<C2_HOST>`）后才能交给 `c2lint` 与 teamserver；示例中的 `lab.example`、`/api/v1/feed` 为虚构值。本机未运行 `c2lint`，首次在许可副本上校验时如出现版本相关的警告或错误，按提示修改后重跑。
检测/噪声：产生固定 URI/UA/头顺序的 HTTP 请求与带固定外壳的响应；替换占位符后由 `c2lint` 与网络侧日志观察，检测观测见「对应检测观测」。

## 代码单元：结构检查脚本

下面代码块是本卡自带的 Python 3.11+ 结构检查脚本，保存为 `profile_lint.py`，只用标准库；它做词法与块结构检查，不调用 Cobalt Strike，不是 `c2lint` 的替代品。`--selftest` 用内置的合法与非法样例验证脚本自身。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Malleable C2 profile 结构检查（R-C2X-13 自带辅助脚本，不是 Cobalt Strike 官方 c2lint）。

用途：在自有许可副本运行 c2lint 之前做静态结构检查，包括花括号配对、字符串与转义、
顶层关键字、http-get/http-post 的 set uri 与 client/server 块、metadata/id/output 的
数据变换与终止语句、占位符残留、URI 冲突、sleep/jitter/useragent 取值。
边界：只读文本，不联网，不加载 Cobalt Strike，不执行 profile。只报告结构问题，
      不能替代授权副本随附的 c2lint，也不能判断编译后字节数、transform+mangle+recover 等单元测试。
依赖：Python 3.11+ 标准库（re、string、sys、dataclasses、pathlib）。
退出码（沿用 R-C2X-D02 第 5 节）：0 无结构错误（可有警告）；1 参数或文件错误（E_ARG）；3 结构校验失败（E_VERIFY）。
用法：python profile_lint.py <profile>
      python profile_lint.py --selftest
"""
from __future__ import annotations

import re
import string
import sys
from dataclasses import dataclass, field
from pathlib import Path

EXIT_OK = 0
EXIT_ARG = 1
EXIT_VERIFY = 3

USAGE = "用法: python profile_lint.py <profile> | python profile_lint.py --selftest"

# 占位符写法沿用 R-C2X-D02：尖括号加大写字母、数字、下划线，如 <URI>、<SLEEP_MS>。
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]*>")

# 本卡范围内检查的顶层块。
KNOWN_TOP_BLOCKS = {
    "http-get",
    "http-post",
    "http-stager",
    "http-config",
    "stage",
    "post-ex",
    "process-inject",
}
# 参考 profile 中出现、但不属于本卡检查范围的顶层块；只提示，不判错。
RECOGNIZED_OUT_OF_SCOPE_BLOCKS = {
    "https-certificate",
    "http-beacon",
    "dns-beacon",
    "http-host-profiles",
    "code-signer",
}
# 顶层 set 的已知选项（按 2026-12-22 取得的 Cobalt-Strike/Malleable-C2-Profiles reference.profile 整理，仅用于拼写提示）。
GLOBAL_SET_KEYS = {
    "sample_name",
    "sleeptime",
    "sleep",
    "jitter",
    "useragent",
    "data_jitter",
    "host_stage",
    "headers_remove",
    "checkin_delay",
    "pipename",
    "pipename_stager",
    "smb_frame_header",
    "tcp_frame_header",
    "tcp_port",
    "ssh_banner",
    "ssh_pipename",
    "maxdns",
    "dns_idle",
    "tasks_max_size",
    "tasks_proxy_max_size",
    "tasks_dns_proxy_max_size",
    "steal_token_access_mask",
}
HTTP_CONFIG_SET_KEYS = {
    "headers",
    "trust_x_forwarded_for",
    "block_useragents",
    "allow_useragents",
}
# metadata / id / output 块内允许的关键字：数据变换与终止语句分开列出，均按公开文档核对。
TRANSFORMS = {"base64", "base64url", "mask", "netbios", "netbiosu"}
STRING_TRANSFORMS = {"prepend", "append"}
TERMINATORS = {"print", "uri-append", "header", "parameter"}


@dataclass
class Token:
    kind: str  # word | string | lbrace | rbrace | semi
    text: str
    line: int


@dataclass
class Issue:
    level: str  # ERROR | WARN
    line: int
    message: str


@dataclass
class Node:
    kind: str  # stmt | block
    keyword: str
    line: int
    args: list[Token] = field(default_factory=list)
    children: list["Node"] = field(default_factory=list)


def tokenize(text: str) -> tuple[list[Token], list[Issue]]:
    """把 profile 文本切成词、字符串和 { } ; 记号；注释 # 到行尾在词法层丢弃。"""
    tokens: list[Token] = []
    issues: list[Issue] = []
    i, n, line = 0, len(text), 1
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch in " \t\r":
            i += 1
            continue
        if ch == "#":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "{":
            tokens.append(Token("lbrace", "{", line))
            i += 1
            continue
        if ch == "}":
            tokens.append(Token("rbrace", "}", line))
            i += 1
            continue
        if ch == ";":
            tokens.append(Token("semi", ";", line))
            i += 1
            continue
        if ch == '"':
            start_line = line
            buf: list[str] = []
            i += 1
            closed = False
            while i < n:
                c = text[i]
                if c == "\n":
                    # profile 字符串不能跨行，遇到换行按未闭合处理，由外层继续计行。
                    break
                if c == "\\":
                    if i + 1 >= n:
                        break
                    nxt = text[i + 1]
                    if nxt in ('"', "\\"):
                        buf.append(nxt)
                        i += 2
                        continue
                    if nxt == "n":
                        buf.append("\n")
                        i += 2
                        continue
                    if nxt == "r":
                        buf.append("\r")
                        i += 2
                        continue
                    if nxt == "t":
                        buf.append("\t")
                        i += 2
                        continue
                    if nxt in ("x", "u"):
                        width = 2 if nxt == "x" else 4
                        digits = text[i + 2:i + 2 + width]
                        if len(digits) == width and all(d in string.hexdigits for d in digits):
                            buf.append(chr(int(digits, 16)))
                            i += 2 + width
                            continue
                        issues.append(Issue("ERROR", start_line, f"invalid \\{nxt} escape: expected {width} hex digits"))
                        i += 2
                        continue
                    issues.append(Issue("ERROR", start_line, f"unsupported escape \\{nxt} in string; allowed: \\\\ \\\" \\n \\r \\t \\xHH \\uHHHH"))
                    i += 2
                    continue
                if c == '"':
                    closed = True
                    i += 1
                    break
                buf.append(c)
                i += 1
            if not closed:
                issues.append(Issue("ERROR", start_line, "unterminated string literal (missing closing double quote, or newline inside string)"))
            tokens.append(Token("string", "".join(buf), start_line))
            continue
        if ch == "'":
            issues.append(Issue("ERROR", line, "single-quoted string is not allowed; profile values use double quotes"))
            i += 1
            while i < n and text[i] not in "'\n":
                i += 1
            if i < n and text[i] == "'":
                i += 1
            tokens.append(Token("string", "", line))
            continue
        start = i
        while i < n and text[i] not in ' \t\r\n{};"#':
            i += 1
        tokens.append(Token("word", text[start:i], line))
    return tokens, issues


def parse(tokens: list[Token]) -> tuple[list[Node], list[Issue]]:
    """按“关键字 参数... ;”与“关键字 { 子项... }”两种形式建树，并报告缺失分号、未闭合块。"""
    issues: list[Issue] = []
    pos = 0

    def parse_items(open_line: int | None) -> list[Node]:
        nonlocal pos
        items: list[Node] = []
        while pos < len(tokens):
            tok = tokens[pos]
            if tok.kind == "rbrace":
                pos += 1
                if open_line is None:
                    issues.append(Issue("ERROR", tok.line, "unexpected '}' without a matching '{'"))
                    continue
                return items
            if tok.kind in ("semi", "lbrace"):
                issues.append(Issue("ERROR", tok.line, f"unexpected '{tok.text}'; expected a statement or block keyword"))
                pos += 1
                continue
            if tok.kind == "string":
                issues.append(Issue("ERROR", tok.line, "string literal cannot start a statement; expected a keyword such as set, header, print"))
                pos += 1
                continue
            keyword, line = tok.text, tok.line
            pos += 1
            args: list[Token] = []
            children: list[Node] | None = None
            closed = False
            while pos < len(tokens):
                t = tokens[pos]
                if t.kind == "semi":
                    pos += 1
                    closed = True
                    break
                if t.kind == "lbrace":
                    pos += 1
                    children = parse_items(line)
                    closed = True
                    break
                if t.kind == "rbrace":
                    issues.append(Issue("ERROR", line, f"statement '{keyword}' is missing ';' before '}}'"))
                    closed = True
                    break
                if t.kind == "word":
                    if keyword == "set" and not args:
                        args.append(t)
                        pos += 1
                        continue
                    # 值必须是双引号字符串；这里出现裸词，多半是上一行漏了分号。
                    issues.append(Issue("ERROR", t.line, f"unexpected bare word '{t.text}' in '{keyword}' statement; string values must be double-quoted and the previous statement may be missing ';'"))
                    closed = True
                    break
                args.append(t)
                pos += 1
            if not closed:
                issues.append(Issue("ERROR", line, f"statement '{keyword}' is missing ';' at end of file"))
            if children is not None:
                if args:
                    issues.append(Issue("ERROR", line, f"block '{keyword}' has arguments before '{{'; check for a missing ';' on the previous statement"))
                items.append(Node("block", keyword, line, args, children))
            else:
                items.append(Node("stmt", keyword, line, args, []))
        if open_line is not None:
            issues.append(Issue("ERROR", open_line, f"unterminated block opened at line {open_line}: missing '}}'"))
        return items

    nodes = parse_items(None)
    return nodes, issues


def check_header_stmt(node: Node, issues: list[Issue]) -> None:
    if len(node.args) != 2 or any(a.kind != "string" for a in node.args):
        issues.append(Issue("ERROR", node.line, "'header' requires a name and a value, both double-quoted: header \"Name\" \"Value\";"))
        return
    name, value = node.args[0].text, node.args[1].text
    if not name.strip():
        issues.append(Issue("ERROR", node.line, "'header' name is empty"))
    if not value.strip():
        issues.append(Issue("WARN", node.line, f"'header' \"{name}\" has an empty value"))


def check_parameter_pair(node: Node, issues: list[Issue]) -> None:
    if len(node.args) != 2 or any(a.kind != "string" for a in node.args) or not node.args[0].text.strip():
        issues.append(Issue("ERROR", node.line, "'parameter' in client requires a name and a value, both double-quoted: parameter \"name\" \"value\";"))


def check_data_block(block: Node, *, server_output: bool, get_metadata: bool, issues: list[Issue]) -> None:
    """检查 metadata / id / output 块：变换语句在前，终止语句决定数据放在哪里。"""
    label = block.keyword
    children = block.children
    if not children:
        issues.append(Issue("ERROR", block.line, f"'{label}' block is empty; it needs at least one terminator (print/header/parameter/uri-append)"))
        return
    terminators: list[tuple[str, int]] = []
    transforms: list[str] = []
    for idx, child in enumerate(children):
        if child.kind == "block":
            issues.append(Issue("ERROR", child.line, f"unexpected nested block '{child.keyword}' inside '{label}'"))
            continue
        kw = child.keyword
        if kw in TRANSFORMS:
            if child.args:
                issues.append(Issue("ERROR", child.line, f"'{kw}' takes no arguments in '{label}'"))
            transforms.append(kw)
        elif kw in STRING_TRANSFORMS:
            if len(child.args) != 1 or child.args[0].kind != "string":
                issues.append(Issue("ERROR", child.line, f"'{kw}' requires exactly one double-quoted string in '{label}'"))
            transforms.append(kw)
        elif kw in TERMINATORS:
            if kw in ("print", "uri-append"):
                if child.args:
                    issues.append(Issue("ERROR", child.line, f"'{kw}' takes no arguments in '{label}'"))
            else:
                if len(child.args) != 1 or child.args[0].kind != "string" or not child.args[0].text.strip():
                    issues.append(Issue("ERROR", child.line, f"'{kw}' terminator requires exactly one non-empty double-quoted name in '{label}'"))
            terminators.append((kw, child.line))
            if idx != len(children) - 1:
                issues.append(Issue("WARN", child.line, f"statements after terminator '{kw}' in '{label}' are not reached; move '{kw}' last"))
        else:
            issues.append(Issue("ERROR", child.line, f"unknown keyword '{kw}' in '{label}'; transforms: base64, base64url, mask, netbios, netbiosu, prepend, append; terminators: print, header, parameter, uri-append"))
    if not terminators:
        issues.append(Issue("ERROR", block.line, f"'{label}' block has no terminator (print/header/parameter/uri-append)"))
        return
    term, term_line = terminators[0]
    if len(terminators) > 1:
        issues.append(Issue("WARN", term_line, f"'{label}' has {len(terminators)} terminators; only the first one ('{term}') takes effect"))
    if server_output and term != "print":
        issues.append(Issue("ERROR", term_line, f"server output must terminate with 'print', found '{term}'"))
    if get_metadata and term == "print":
        issues.append(Issue("WARN", term_line, "http-get.client.metadata terminated with 'print': GET has no request body; public examples use header, parameter or uri-append — verify with c2lint"))
    if term == "uri-append" and "base64" in transforms:
        issues.append(Issue("WARN", term_line, "'base64' followed by 'uri-append' can put '+', '/' and '=' into the URI; use 'base64url' instead"))


def check_client(block: Node, kind: str, issues: list[Issue]) -> None:
    label = f"http-{kind}.client"
    seen: set[str] = set()
    for child in block.children:
        if child.kind == "block":
            if child.keyword == "metadata" and kind == "get":
                seen.add("metadata")
                check_data_block(child, server_output=False, get_metadata=True, issues=issues)
            elif child.keyword == "id" and kind == "post":
                seen.add("id")
                check_data_block(child, server_output=False, get_metadata=False, issues=issues)
            elif child.keyword == "output":
                seen.add("output")
                check_data_block(child, server_output=False, get_metadata=False, issues=issues)
            else:
                issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside {label}"))
            continue
        if child.keyword == "header":
            check_header_stmt(child, issues)
        elif child.keyword == "parameter":
            check_parameter_pair(child, issues)
        else:
            issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' inside {label}; allowed: header, parameter, metadata/id/output blocks"))
    if kind == "get" and "metadata" not in seen:
        issues.append(Issue("ERROR", block.line, "http-get.client requires a metadata { ... } block"))
    if kind == "post":
        if "id" not in seen:
            issues.append(Issue("ERROR", block.line, "http-post.client requires an id { ... } block"))
        if "output" not in seen:
            issues.append(Issue("ERROR", block.line, "http-post.client requires an output { ... } block"))


def check_server(block: Node, kind: str, issues: list[Issue]) -> None:
    label = f"http-{kind}.server"
    has_output = False
    for child in block.children:
        if child.kind == "block":
            if child.keyword == "output":
                has_output = True
                check_data_block(child, server_output=True, get_metadata=False, issues=issues)
            else:
                issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside {label}; only output is allowed"))
            continue
        if child.keyword == "header":
            check_header_stmt(child, issues)
        else:
            issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' inside {label}; allowed: header and output block"))
    if not has_output:
        if kind == "get":
            issues.append(Issue("ERROR", block.line, "http-get.server requires an output { ... } block"))
        else:
            issues.append(Issue("WARN", block.line, "http-post.server has no output block; response body will be empty/default"))


def check_http_transaction(node: Node, kind: str, uri_sink: list[tuple[str, int]], issues: list[Issue]) -> None:
    label = f"http-{kind}"
    uri_line: int | None = None
    client: Node | None = None
    server: Node | None = None
    for child in node.children:
        if child.kind == "block":
            if child.keyword == "client":
                if client is not None:
                    issues.append(Issue("ERROR", child.line, f"duplicate client block in {label}"))
                client = child
            elif child.keyword == "server":
                if server is not None:
                    issues.append(Issue("ERROR", child.line, f"duplicate server block in {label}"))
                server = child
            else:
                issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside {label}; only client and server are allowed"))
            continue
        if child.keyword != "set":
            issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' inside {label}; use 'set uri', 'set verb', or client/server blocks"))
            continue
        if len(child.args) != 2 or child.args[0].kind != "word" or child.args[1].kind != "string":
            issues.append(Issue("ERROR", child.line, f"'set' inside {label} requires an option name and one double-quoted value"))
            continue
        key, val = child.args[0].text, child.args[1].text
        if key == "uri":
            uri_line = child.line
            parts = val.split()
            if not parts:
                issues.append(Issue("ERROR", child.line, f"'set uri' in {label} is empty"))
            for part in parts:
                uri_sink.append((part, child.line))
                if PLACEHOLDER_RE.search(part):
                    continue
                if not part.startswith("/"):
                    issues.append(Issue("ERROR", child.line, f"URI '{part}' in {label} must start with '/'"))
        elif key == "verb":
            verb = val.upper()
            if kind == "get" and verb != "GET":
                issues.append(Issue("WARN", child.line, f"http-get usually uses verb GET, got '{val}'"))
            if kind == "post" and verb not in ("GET", "POST"):
                issues.append(Issue("ERROR", child.line, f"'set verb' in http-post must be GET or POST, got '{val}'"))
        else:
            issues.append(Issue("WARN", child.line, f"unchecked option 'set {key}' inside {label}"))
    if uri_line is None:
        issues.append(Issue("ERROR", node.line, f"{label} requires 'set uri \"...\";' (uri is a required option)"))
    if client is None:
        issues.append(Issue("ERROR", node.line, f"{label} requires a client {{ ... }} block"))
    else:
        check_client(client, kind, issues)
    if server is None:
        if kind == "get":
            issues.append(Issue("ERROR", node.line, "http-get requires a server { output { ... } } block"))
        else:
            issues.append(Issue("WARN", node.line, "http-post has no server block; the POST response uses defaults"))
    else:
        check_server(server, kind, issues)


def check_http_config(node: Node, issues: list[Issue]) -> None:
    for child in node.children:
        if child.kind == "block":
            issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside http-config"))
            continue
        if child.keyword == "header":
            check_header_stmt(child, issues)
            continue
        if child.keyword != "set":
            issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' inside http-config"))
            continue
        if len(child.args) != 2 or child.args[0].kind != "word" or child.args[1].kind != "string":
            issues.append(Issue("ERROR", child.line, "'set' inside http-config requires an option name and one double-quoted value"))
            continue
        key, val = child.args[0].text, child.args[1].text
        if key not in HTTP_CONFIG_SET_KEYS:
            issues.append(Issue("WARN", child.line, f"unknown http-config option '{key}'"))
        elif key == "trust_x_forwarded_for" and val not in ("true", "false") and not PLACEHOLDER_RE.search(val):
            issues.append(Issue("ERROR", child.line, f"'trust_x_forwarded_for' must be \"true\" or \"false\", got '{val}'"))
        elif key == "headers" and not val.strip():
            issues.append(Issue("WARN", child.line, "'headers' is empty; response header order falls back to defaults"))


def check_http_stager(node: Node, issues: list[Issue]) -> None:
    seen: set[str] = set()
    for child in node.children:
        if child.kind == "stmt":
            if child.keyword != "set" or len(child.args) != 2 or child.args[0].kind != "word" or child.args[1].kind != "string":
                issues.append(Issue("ERROR", child.line, "http-stager accepts 'set uri_x86/uri_x64 \"...\";' or client/server blocks"))
                continue
            key, val = child.args[0].text, child.args[1].text
            if key in ("uri_x86", "uri_x64"):
                seen.add(key)
                parts = val.split()
                if not parts or (not PLACEHOLDER_RE.search(parts[0]) and not parts[0].startswith("/")):
                    issues.append(Issue("ERROR", child.line, f"'set {key}' must start with '/'"))
            else:
                issues.append(Issue("WARN", child.line, f"unchecked option 'set {key}' inside http-stager"))
        elif child.kind == "block" and child.keyword == "client":
            for c in child.children:
                if c.kind == "stmt" and c.keyword == "header":
                    check_header_stmt(c, issues)
                elif c.kind == "stmt" and c.keyword == "parameter":
                    check_parameter_pair(c, issues)
                else:
                    issues.append(Issue("WARN", c.line, f"unchecked item '{c.keyword}' inside http-stager.client"))
        elif child.kind == "block" and child.keyword == "server":
            for c in child.children:
                if c.kind == "stmt" and c.keyword == "header":
                    check_header_stmt(c, issues)
                elif c.kind == "block" and c.keyword == "output":
                    check_data_block(c, server_output=True, get_metadata=False, issues=issues)
                    for g in c.children:
                        if g.kind == "stmt" and g.keyword in (TRANSFORMS | {"uri-append", "header", "parameter"}):
                            issues.append(Issue("WARN", g.line, f"'{g.keyword}' is not shown in http-stager output in the public reference profile; staging uses prepend/append/print — verify with c2lint"))
                else:
                    issues.append(Issue("WARN", c.line, f"unchecked item '{c.keyword}' inside http-stager.server"))
        elif child.kind == "block":
            issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside http-stager"))
    for key in ("uri_x86", "uri_x64"):
        if key not in seen:
            issues.append(Issue("WARN", node.line, f"http-stager has no 'set {key}'; stager URI falls back to defaults"))


def check_globals(seen: dict[str, tuple[str, int]], issues: list[Issue]) -> None:
    if "sleeptime" in seen and "sleep" in seen:
        issues.append(Issue("WARN", seen["sleep"][1], "both 'sleeptime' and 'sleep' are set; keep only the form your Cobalt Strike version documents"))
    if "sleeptime" in seen:
        val, line = seen["sleeptime"]
        if PLACEHOLDER_RE.search(val):
            pass  # 占位符残留由统一扫描提示
        elif not re.fullmatch(r"\d+", val):
            issues.append(Issue("ERROR", line, f"'sleeptime' must be an integer number of milliseconds in double quotes, got '{val}'"))
        else:
            ms = int(val)
            if ms < 1000:
                issues.append(Issue("WARN", line, f"'sleeptime' {ms} ms is shorter than 1 s; beacons will call back very often"))
            if ms > 86_400_000:
                issues.append(Issue("WARN", line, f"'sleeptime' {ms} ms exceeds 24 h; beacons look dead and tasks take long to deliver"))
    if "jitter" in seen:
        val, line = seen["jitter"]
        if not PLACEHOLDER_RE.search(val) and (not re.fullmatch(r"\d+", val) or int(val) > 99):
            issues.append(Issue("ERROR", line, f"'jitter' must be an integer percentage 0-99 in double quotes, got '{val}'"))
    if "data_jitter" in seen:
        val, line = seen["data_jitter"]
        if not PLACEHOLDER_RE.search(val) and not re.fullmatch(r"\d+", val):
            issues.append(Issue("ERROR", line, f"'data_jitter' must be a non-negative integer in double quotes, got '{val}'"))
    if "useragent" in seen:
        val, line = seen["useragent"]
        if not val.strip() and not PLACEHOLDER_RE.search(val):
            issues.append(Issue("ERROR", line, "'useragent' is empty; set a non-empty User-Agent string"))


def validate(nodes: list[Node]) -> list[Issue]:
    issues: list[Issue] = []
    seen_blocks: dict[str, int] = {}
    globals_seen: dict[str, tuple[str, int]] = {}
    uris: dict[str, list[tuple[str, int]]] = {"http-get": [], "http-post": []}

    for node in nodes:
        if node.kind == "stmt":
            if node.keyword != "set":
                issues.append(Issue("ERROR", node.line, f"top-level statement '{node.keyword}' is not allowed; top level accepts only 'set <option> \"<value>\";' or a known block"))
                continue
            if len(node.args) != 2 or node.args[0].kind != "word" or node.args[1].kind != "string":
                issues.append(Issue("ERROR", node.line, "'set' at top level requires an option name and exactly one double-quoted value"))
                continue
            key, val = node.args[0].text, node.args[1].text
            if key not in GLOBAL_SET_KEYS:
                issues.append(Issue("WARN", node.line, f"unknown global option '{key}'; check the spelling against your licensed version's documentation or c2lint"))
            globals_seen[key] = (val, node.line)
            continue

        name = node.keyword
        if name in RECOGNIZED_OUT_OF_SCOPE_BLOCKS:
            issues.append(Issue("WARN", node.line, f"block '{name}' is outside R-C2X-13 scope and is not structurally checked"))
            continue
        if name not in KNOWN_TOP_BLOCKS:
            issues.append(Issue("ERROR", node.line, f"unknown top-level block '{name}'"))
            continue
        if name in seen_blocks:
            issues.append(Issue("ERROR", node.line, f"duplicate top-level block '{name}' (first at line {seen_blocks[name]})"))
        seen_blocks[name] = node.line
        if name == "http-config":
            check_http_config(node, issues)
        elif name == "http-get":
            check_http_transaction(node, "get", uris["http-get"], issues)
        elif name == "http-post":
            check_http_transaction(node, "post", uris["http-post"], issues)
        elif name == "http-stager":
            check_http_stager(node, issues)
        else:
            issues.append(Issue("WARN", node.line, f"block '{name}' is outside R-C2X-13 scope and is not structurally checked"))

    check_globals(globals_seen, issues)

    if not uris["http-get"] and not uris["http-post"]:
        issues.append(Issue("WARN", 1, "no http-get/http-post block found; HTTP Beacon falls back to built-in defaults"))
    post_uris = {u: ln for u, ln in uris["http-post"]}
    reported: set[str] = set()
    for u, _ln in uris["http-get"]:
        if u in post_uris and u not in reported and not PLACEHOLDER_RE.search(u):
            reported.add(u)
            issues.append(Issue("ERROR", post_uris[u], f"URI '{u}' is used by both http-get and http-post; URIs must be unique across the two transactions"))
    return issues


def analyze_text(text: str) -> list[Issue]:
    """对 profile 文本做完整静态检查，返回按行号排序的问题列表。"""
    tokens, issues = tokenize(text)
    nodes, parse_issues = parse(tokens)
    issues.extend(parse_issues)
    issues.extend(validate(nodes))
    for tok in tokens:
        if tok.kind == "string":
            for m in PLACEHOLDER_RE.finditer(tok.text):
                issues.append(Issue("WARN", tok.line, f"placeholder {m.group(0)} remains in a string value; replace it with a lab value before running c2lint"))
    issues.sort(key=lambda it: it.line)
    return issues


def analyze_bytes(raw: bytes) -> list[Issue]:
    """检查 UTF-8 BOM 并解码；解码失败抛 UnicodeDecodeError，由调用方按 E_VERIFY 处理。"""
    extra: list[Issue] = []
    if raw.startswith(b"\xef\xbb\xbf"):
        extra.append(Issue("ERROR", 1, "file starts with a UTF-8 BOM; save the profile as UTF-8 without BOM"))
        raw = raw[3:]
    return extra + analyze_text(raw.decode("utf-8"))


def run_selftest() -> int:
    """用内置的合法与非法样例验证检查器本身；不读取外部文件，不调用 Cobalt Strike。"""
    valid = r'''
# selftest: minimal valid profile
set sample_name "Selftest";
set sleeptime "60000";
set jitter "20";
set useragent "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Selftest/1.0";
http-config {
    set headers "Date, Server, Content-Length, Content-Type, Connection";
    header "Server" "nginx";
    set trust_x_forwarded_for "false";
}
http-get {
    set uri "/api/v1/feed";
    set verb "GET";
    client {
        header "Accept" "application/json";
        metadata { base64url; prepend "sid="; header "Cookie"; }
    }
    server {
        header "Content-Type" "application/json";
        output { mask; base64url; prepend "{\"data\":\""; append "\"}"; print; }
    }
}
http-post {
    set uri "/api/v1/feed/submit";
    set verb "POST";
    client {
        header "Content-Type" "application/json";
        id { base64url; parameter "id"; }
        output { mask; base64url; print; }
    }
    server {
        header "Content-Type" "application/json";
        output { base64url; print; }
    }
}
'''
    cases: list[tuple[str, str, list[str], list[str], bool]] = [
        ("valid-minimal", valid, [], [], True),
        ("missing-semicolon", valid.replace('header "Accept" "application/json";', 'header "Accept" "application/json"', 1), ["missing ';'"], [], False),
        ("unterminated-string", 'set useragent "unterminated\nset jitter "20";\n', ["unterminated string"], [], False),
        ("single-quotes", "set sample_name 'Selftest';\n", ["single-quoted"], [], False),
        ("missing-closing-brace", 'http-get {\n    set uri "/a";\n', ["unterminated block"], [], False),
        ("extra-closing-brace", 'set jitter "20";\n}\n', ["unexpected '}'"], [], False),
        ("unknown-top-block", 'http-gett { set uri "/a"; }\n', ["unknown top-level block 'http-gett'"], [], False),
        ("missing-uri", 'http-get {\n    client { metadata { base64url; header "Cookie"; } }\n    server { output { print; } }\n}\n', ["requires 'set uri"], [], False),
        ("missing-server-output", 'http-get {\n    set uri "/a";\n    client { metadata { base64url; header "Cookie"; } }\n    server { header "Content-Type" "text/plain"; }\n}\n', ["requires an output"], [], False),
        ("missing-server-block", 'http-get {\n    set uri "/a";\n    client { metadata { base64url; header "Cookie"; } }\n}\n', ["requires a server"], [], False),
        ("post-missing-id-output", 'http-post {\n    set uri "/b";\n    client { header "Content-Type" "application/json"; }\n    server { output { print; } }\n}\n', ["requires an id", "requires an output"], [], False),
        ("unknown-data-keyword", 'http-get {\n    set uri "/a";\n    client { metadata { base65; header "Cookie"; } }\n    server { output { print; } }\n}\n', ["unknown keyword 'base65'"], [], False),
        ("server-output-not-print", 'http-get {\n    set uri "/a";\n    client { metadata { base64url; header "Cookie"; } }\n    server { output { base64url; header "X-Data"; } }\n}\n', ["must terminate with 'print'"], [], False),
        ("duplicate-uri", 'http-get { set uri "/same"; client { metadata { base64url; header "Cookie"; } } server { output { print; } } }\nhttp-post { set uri "/same"; client { id { base64url; parameter "id"; } output { base64url; print; } } server { output { print; } } }\n', ["used by both http-get and http-post"], [], False),
        ("placeholder-warning", 'http-get { set uri "<URI>"; client { metadata { base64url; header "Cookie"; } } server { output { print; } } }\n', [], ["placeholder <URI> remains"], True),
        ("empty-useragent", 'set useragent "";\nhttp-get { set uri "/a"; client { metadata { base64url; header "Cookie"; } } server { output { print; } } }\n', ["'useragent' is empty"], [], False),
        ("jitter-out-of-range", 'set jitter "150";\nhttp-get { set uri "/a"; client { metadata { base64url; header "Cookie"; } } server { output { print; } } }\n', ["'jitter' must be"], [], False),
        ("base64-uri-append-warning", 'http-get { set uri "/a"; client { metadata { base64; uri-append; } } server { output { print; } } }\n', [], ["use 'base64url'"], True),
    ]
    failed = 0
    for name, text, error_subs, warn_subs, expect_clean in cases:
        issues = analyze_text(text)
        errs = [it for it in issues if it.level == "ERROR"]
        warns = [it for it in issues if it.level == "WARN"]
        problems: list[str] = []
        if expect_clean and errs:
            problems.append(f"expected no errors, got {len(errs)}: {errs[0].message}")
        for sub in error_subs:
            if not any(sub in e.message for e in errs):
                problems.append(f"missing error containing {sub!r}")
        for sub in warn_subs:
            if not any(sub in w.message for w in warns):
                problems.append(f"missing warning containing {sub!r}")
        if problems:
            failed += 1
            print(f"[FAIL] {name}: " + "; ".join(problems))
        else:
            print(f"[PASS] {name}: errors={len(errs)} warnings={len(warns)}")
    print(f"selftest: {len(cases) - failed}/{len(cases)} passed")
    return EXIT_OK if failed == 0 else EXIT_VERIFY


def main(argv: list[str]) -> int:
    args = argv[1:]
    if not args:
        print(USAGE, file=sys.stderr)
        return EXIT_ARG
    if args[0] in ("-h", "--help"):
        print(USAGE)
        return EXIT_OK
    if args[0] == "--selftest":
        return run_selftest()
    if len(args) != 1 or args[0].startswith("-"):
        print(f"E_ARG: {USAGE}", file=sys.stderr)
        return EXIT_ARG
    path = Path(args[0])
    if not path.is_file():
        print(f"E_ARG: profile file not found: {path}", file=sys.stderr)
        return EXIT_ARG
    try:
        raw = path.read_bytes()
    except OSError as exc:
        print(f"E_ARG: cannot read {path}: {exc}", file=sys.stderr)
        return EXIT_ARG
    try:
        issues = analyze_bytes(raw)
    except UnicodeDecodeError as exc:
        print(f"E_VERIFY: profile is not valid UTF-8: {exc}", file=sys.stderr)
        return EXIT_VERIFY
    print("profile-lint: structural check only (not Cobalt Strike c2lint); c2lint from a licensed copy is authoritative.")
    for it in issues:
        print(f"{path}: L{it.line} {it.level}: {it.message}")
    errors = sum(1 for it in issues if it.level == "ERROR")
    warnings = sum(1 for it in issues if it.level == "WARN")
    code = EXIT_VERIFY if errors else EXIT_OK
    print(f"summary: errors={errors} warnings={warnings} -> exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```
条件：Python 3.11+；只读本地 profile 文本，不联网、不执行 profile；输出到标准输出，退出码 0（无结构错误，可有警告）、1（参数或文件错误，`E_ARG`）、3（结构错误或非 UTF-8，`E_VERIFY`）。
检测/噪声：不产生网络流量；文件只在操作者本机被读取，不落盘、不修改 profile；检查范围不含编译后大小、transform+mangle+recover 与选项版本差异。

本机自检记录（Python 3.13.14，Windows）：`python -m py_compile profile_lint.py` 通过；`python profile_lint.py --selftest` 18/18 通过；对含占位符的示例 profile 输出 3 条占位符 `WARN`、`errors=0`、退出 0；把 `<URI>` 替换为 `/api/v1/feed`、`<SLEEP_MS>` 替换为 `60000` 后输出 `errors=0 warnings=0`、退出 0；不存在的文件、无参数、未知选项退出 1；带 BOM 与非 UTF-8 文件退出 3。这些只说明脚本与示例的结构检查结果，**c2lint 未运行**，不代表 profile 已通过 Cobalt Strike 校验。

## 代码单元：授权环境中的 c2lint 校验步骤

下面代码块给出在自有许可副本环境中的完整校验流程：先在系统临时目录生成替换后的副本，用本卡脚本做结构检查，再用随附 `c2lint` 校验。

```bash
work="$(mktemp -d)"                         # 临时目录，结束后删除
sed -e 's|<URI>|/api/v1/feed|g' -e 's|<SLEEP_MS>|60000|g' cskf-lab-http.profile > "$work/lab.profile"
python profile_lint.py "$work/lab.profile"  # 结构检查：预期 errors=0
cd /opt/cobaltstrike                        # 替换为自有许可副本目录
./c2lint "$work/lab.profile"                # 随许可副本分发的 c2lint；Windows 用 c2lint.bat
echo "c2lint exit=$?"
rm -rf "$work"                              # 删除替换后的副本，不留在仓库
```
条件：必须持有有效的 Cobalt Strike 许可副本；`c2lint` 只从该副本运行，不下载、不借用第三方二进制；`/opt/cobaltstrike` 与示例值按本机靶场替换。
检测/噪声：`c2lint` 只在本地生成模拟事务并打印预览，不启动 teamserver、不发起真实回连；执行记录只留摘要，不提交替换后的 profile。

下面代码块是公开资料中 `c2lint` 输出的示意（不是本机运行结果），用于判断通过与否。

```text
http-get
GET /api/v1/feed HTTP/1.1
Accept: application/json, text/plain, */*
Cookie: sid=...
User-Agent: Mozilla/5.0 ...
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json; charset=utf-8
...
[+] POST 3x check passed
[+] .http-get.server.output size is good
[+] .http-get.client size is good
[+] .http-post.client size is good
[+] .http-get.client.metadata transform+mangle+recover passed (1 byte[s])
```
条件：不同 Cobalt Strike 4.x 版本的输出文字、顺序与检查项有差异；只有 `[-]` 行消失、所有检查为 `[+]` 且进程退出码为 0 才算通过，`[!]`/`[OPSEC]` 行需逐条判断。
检测/噪声：示意文本仅用于比对格式；若输出 `[-] Program .http-get.client size check failed`，减少 client 的头或参数后重跑，不改 `c2lint` 本身。

校验：`python -m py_compile profile_lint.py && python profile_lint.py --selftest`（Python 3.11+，本机按 3.13.14 自检）；`python profile_lint.py <替换后的 profile>`；在自有许可的 Cobalt Strike 4.x 目录执行 `./c2lint <替换后的 profile>`（`c2lint` 随许可副本提供，本机未运行）。

## 预期行为与失败分支

正常链路：替换占位符 → `profile_lint.py` 报 `errors=0` → `c2lint` 打印事务预览且全部检查为 `[+]`、退出 0 → 在自有许可副本启动 teamserver 并加载 profile（公开资料中的提示形如 `I see you're into threat replication. <profile> loaded.`）→ 创建 HTTP/HTTPS 监听器并生成 Beacon → Beacon 按 `sleeptime`/`jitter` 以 `http-get` 元数据回连，teamserver 以 `server.output` 下发任务，Beacon 以 `http-post` 的 `id`/`output` 回传结果。

| 情况 | 表现 | 处理 |
| --- | --- | --- |
| 语法错误：缺分号、花括号不配对、字符串未闭合 | `c2lint` 编译失败并给出行号；脚本报 `missing ';'`、`unterminated block`、`unterminated string` | 按行号补齐；用脚本先定位结构错误 |
| 未知关键字（把 `strrep` 写进 `output`、拼错 `base64url`、用了当前版本不支持的选项） | `c2lint` 报错；脚本对 `metadata`/`id`/`output` 内的未知词报 `unknown keyword`，对未知顶层块报 `unknown top-level block`，对未知全局选项给 `WARN` | 只使用许可版本文档与 `c2lint` 接受的关键字，不猜键名 |
| 引号与转义错误（单引号、`\"` 或 `\\` 漏写、`\x` 后不是两位十六进制） | `c2lint` 编译失败；脚本报 `single-quoted`、`unterminated string`、`invalid \x escape`、`unsupported escape` | 值一律双引号，按转义表改写 |
| 占位符未替换 | 脚本给 `WARN: placeholder ... remains`；带 `<URI>` 的请求会变成字面量路径，teamserver 返回 404，`c2lint` 也可能拒绝非 `/` 开头的 URI | 按「占位符与替换」一节替换后再校验 |
| URI 冲突或格式错误 | `http-get` 与 `http-post` 用同一 URI 时脚本报 `used by both`；不以 `/` 开头时报 `must start with '/'`；`c2lint` 或 teamserver 拒绝，或事务错乱 | 两个事务用不同路径（如示例的 `/api/v1/feed` 与 `/api/v1/feed/submit`） |
| `http-get` 缺少 `server` 或 `server.output` | 脚本报 `requires a server` / `requires an output`；`c2lint` 报错 | 补 `server { output { ...; print; } }` |
| `http-post.client` 缺 `id` 或 `output` | 脚本报 `requires an id` / `requires an output`；`c2lint` 报错 | 两个块都补齐，并各带一个终止语句 |
| 编码或终止语句不支持 | `server.output` 未用 `print` 时脚本报 `must terminate with 'print'`；块内出现未知词或嵌套块时报错；`base64` + `uri-append` 或 stage output 用数据变换时给 `WARN` | 响应体用 `print`；URI 场景用 `base64url`；stage 只用 `prepend`/`append`/`print` |
| 编译后体积超限 | `c2lint` 输出 `[-] Program .http-get.client size check failed. ... less than 252 bytes` | 减少 `client` 的 `header`/`parameter`；脚本不检查体积 |
| teamserver 拒绝加载 profile | 启动时报 profile 解析错误或未知选项，teamserver 退出 | 换用与许可版本匹配的写法；不修改或绕过 `c2lint` 与 teamserver |
| `useragent` 为空 | 脚本报 `'useragent' is empty`；请求缺少 UA 或校验失败 | 填入非空、与伪装目标一致的 UA 字符串 |
| `sleeptime` 过短或过长、`jitter` 越界 | 脚本对 `<1000 ms` 或 `>86400000 ms` 给 `WARN`，对 `jitter` 非 0–99 整数报 `ERROR`；`c2lint` 或 teamserver 对越界值报错 | 休眠取合理区间（示例 60000 ms），`jitter` 取 0–99；回连过频或过疏在流量上都显眼 |
| 代理或重定向器改写头，元数据无法还原 | teamserver 日志出现无法从 HTTP 事务恢复数据的错误（Cobalt Strike 博客 *Broken Promises and Malleable C2 Profiles* 的情形：Cookie 被改写、空格被删除等） | 在自有重定向器或代理后先核对实际收到的头与 `c2lint` 预览一致，再调整 profile |
| `X-Forwarded-For` 处理不当 | `trust_x_forwarded_for "false"` 时 teamserver 把重定向器地址当客户端地址；设为 `"true"` 且没有可信重定向器时，客户端可伪造 `X-Forwarded-For` 影响日志与访问判断 | 只在自有重定向器后设 `"true"`，并让重定向器覆盖该头；否则保持 `"false"` |
| 使用未授权副本或第三方二进制运行 `c2lint` | 违反许可，且无法保证与目标版本一致 | 只用自有许可副本；本卡不提供替代校验器 |

## 对应检测观测

以下为写卡时按公开文档与库内检测资料整理的观测点，未在隔离靶场抓包验证，具体字段与阈值需按 D15/D16 在靶场核对。

- 网络事务（Zeek `http.log`、Suricata `eve.json` 的 `http` 字段、代理日志）：`method` 与 `uri` 固定（示例 `GET /api/v1/feed`、`POST /api/v1/feed/submit`），`user_agent` 固定，`referrer` 指向与站点无关的固定地址；请求头集合与顺序固定（JA4H 类指纹可用）；`Cookie` 形如 `sid=<base64url>`，查询串形如 `id=<base64url>`；POST 体以 `{"payload":"` 开头、以 `"}` 结尾；响应头含 `Server: nginx`、`Content-Type: application/json; charset=utf-8`、`Cache-Control: no-cache`；响应体带固定 JSON 外壳与高熵 base64url 段，长度有下限且受 `data_jitter` 影响。
- 连接与时序（`conn.log`、`ssl.log`、NetFlow）：同一目的地址按 `sleeptime` ± `jitter` 的近似周期出现连接或请求；`Connection: keep-alive` 与短周期会产生复用或长连接；`duration`、`orig_bytes`/`resp_bytes` 呈「请求小、响应带固定外壳」的分布。
- TLS 与域名：SNI、证书签发者（自签或靶场 CA 与公网证书不同）、ALPN；JA3/JA4 由 Beacon 使用的 HTTP 库（`http-beacon.library` 的 `wininet`/`winhttp`，见 R-C2X-91）与系统 TLS 栈决定，profile 本身不设定 TLS 指纹；TLS 被中间终止时才能直接看到 HTTP 头。指纹构造见 [JA3 与 JA4 指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)。
- 重定向器与代理：访问日志中的固定路径与 UA、被拦截的非匹配请求（`block_useragents` 或重定向器规则回退的 404 或诱饵页）、`X-Forwarded-For` 的取值来源、请求时间间隔。
- 主机侧（Sysmon/EDR）：Sysmon 事件 ID 3（NetworkConnect）记录发起周期连接的 `Image` 与目的地址端口；事件 ID 22（DnsQuery）记录域名解析；事件 ID 1（ProcessCreate）与 7（ImageLoad）用于把进程与网络连接关联；操作者或靶机上保存的 profile 文本会出现在文件创建或写入（事件 ID 11）与文件扫描中，可按 [检测映射](../../C2流量与协议特征/检测映射.md) 第 3.1 节的字段共现思路匹配配置文本。profile 不改变 Beacon 逻辑，主机侧内存、注入与命令执行行为仍由其他卡与主机检测覆盖。字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- 跨层关联：同一主机在近似周期内同时出现「固定 UA 的 HTTP 请求 + 与 UA 不匹配的 JA3/JA4 + 非浏览器进程发起连接」，比任一单层特征更有判别力；基线比对时把固定 UA、固定路径与低流量长周期一起看。
- ATT&CK：T1071.001（Application Layer Protocol: Web Protocols，命令与控制战术，`https://attack.mitre.org/techniques/T1071/001/`，2026-12-22 核对页面）；经 HTTPS 时另参考 T1573（Encrypted Channel，写卡时未单独抓取页面）。T1102（Web Service，`https://attack.mitre.org/techniques/T1102/`，2026-12-22 核对页面）指经第三方 Web 服务中转，本卡自有域名靶场不套用。
- 库内衔接：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.2 HTTP(S)/Malleable profile、§2.3 TLS 指纹、§3 规则方向、§4 盲区）、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)（§3 Malleable C2 profile）、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)；库内专门的 ATT&CK 技术映射条目：写卡时回填。

## 清理与回滚

- 停止 teamserver 与监听器：在运行 teamserver 的终端按 Ctrl+C，或用 `taskkill`/`kill` 结束自建进程；确认 50050 管理端口与本次监听端口不再监听（`ss -ltnp` 或 `netstat -ano`），客户端不再有 Beacon 回连。
- 删除测试 profile 副本：删除系统临时目录中的 `lab.profile`、`work` 临时目录及任何替换后的副本；确认仓库与共享目录中没有填了靶场真实值的 profile。
- 清理运行产物：删除 teamserver 运行目录下本次生成的日志、`https-certificate` 相关 keystore 与证书、`c2lint` 输出记录、生成的 payload 与 `.cobaltstrike` 数据目录（按所用版本的实际生成物核对）；清理浏览器或代理中保存的测试记录。
- 恢复网络与重定向器：若临时把 `trust_x_forwarded_for` 设为 `"true"`，改回 `"false"` 并恢复重定向器配置（UA 与路径过滤、`X-Forwarded-For` 覆盖规则、诱饵回退）；删除靶场 DNS 记录与测试域名解析；确认防火墙或安全组规则回到实验前状态。
- 证书与快照：删除自签测试证书与私钥，移除测试机信任库中导入的测试 CA（如曾导入）；用实验前快照恢复测试虚拟机，并复核 `c2lint` 记录、profile 副本与监听端口均已不存在。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、退出码与证据状态。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：自研 C2 的信封与传输层帧，与本卡不兼容，仅用于差异对照。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：自研服务端端点，与本卡不兼容，仅用于差异对照。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-13 的用途、依赖说明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)、[Malleable C2 jQuery profile 注释](../../C2流量与协议特征/拆解注释/Malleable-C2-jQuery-profile注释.md)、[JA3 与 JA4 指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- 库内归档的上游原文：[MalleableExplained.md](../../C2流量与协议特征/上游原文/malleable-c2-threatexpress/MalleableExplained.md)、[jquery-c2.4.9.profile](../../C2流量与协议特征/上游原文/malleable-c2-threatexpress/jquery-c2.4.9.profile)（threatexpress/malleable-c2，commit `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8`，GPL-3.0；仅作语法与行号对照，未复制其内容到本卡示例）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-13 需求行、使用说明与完成标准。

### 公开文档与页面（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Cobalt Strike：Malleable C2 | https://www.cobaltstrike.com/features/malleable-c2 | Malleable C2 用于设定回连节奏与流量外观；`c2lint` 随 Cobalt Strike 分发并做语法、检查与单元测试 |
| Cobalt-Strike/Malleable-C2-Profiles 仓库 | https://github.com/Cobalt-Strike/Malleable-C2-Profiles | 官方 profile 集合；推荐从修改现有 profile 入手 |
| 仓库 reference.profile（master） | https://raw.githubusercontent.com/Cobalt-Strike/Malleable-C2-Profiles/master/normal/reference.profile | `sleeptime`/`sleep`/`jitter`/`useragent`/`data_jitter`/`host_stage`/`headers_remove`、`http-config`（`headers`、`trust_x_forwarded_for`、`block_useragents`、`allow_useragents`）、`http-get`/`http-post`/`http-stager`、`metadata`/`id`/`output` 的变换与终止语句、`transform-x86`/`transform-x64` 的 `strrep`、`stage`/`process-inject`/`post-ex` 块 |
| Cobalt Strike 博客：User-defined Storage-based Covert Communication | https://www.cobaltstrike.com/?p=2670 | 数据变换链与终止语句（`print`/`header`/`parameter`/`uri-append`）的概念 |
| Cobalt Strike 博客：Cobalt Strike 3.9 – Livin' in a Stager's Paradise | https://www.cobaltstrike.com/blog/cobalt-strike-3-9-livin-in-a-stagers-paradise | `mask` 生成随机 4 字节值并前置；`http-stager` 的 `uri_x86`/`uri_x64`、`parameter` 与 `prepend`/`print` 示例 |
| Cobalt Strike 博客：Broken Promises and Malleable C2 Profiles | https://www.cobaltstrike.com/?p=2772 | 代理或 CDN 改写 Cookie、头会破坏变换链的还原；`c2lint` 预览与团队服务器恢复逻辑的关系 |
| BlueScreenofJeff：How to Write Malleable C2 Profiles for Cobalt Strike | https://bluescreenofjeff.com/2017-01-24-how-to-write-malleable-c2-profiles-for-cobalt-strike/ | `http-get`/`http-post` 结构、URI 在两类事务间唯一、`server.output` 必须 `print`、`http-post` 响应被 Beacon 忽略、`./c2lint <profile>` 用法与 252 字节约束 |
| 腾讯云开发者社区：CS 学习笔记 24、C2lints 实例演示（第三方） | https://cloud.tencent.com/developer/article/1706294 | `c2lint` 输出示例（`[+] POST 3x check passed`、`[+] .http-get.server.output size is good`、`[-] Program .http-get.client size check failed ...`） |
| MITRE ATT&CK：T1071.001 | https://attack.mitre.org/techniques/T1071/001/ | Application Layer Protocol: Web Protocols，命令与控制战术 |
| MITRE ATT&CK：T1102 | https://attack.mitre.org/techniques/T1102/ | Web Service，命令与控制战术；本卡自有域名靶场不套用 |

Cobalt Strike 官方文档站点的部分手册页在本次核对时返回拒绝访问，未引用其正文；`c2lint` 的预览文字与退出行为以公开资料中的输出示例为参照，未在本机运行。

### 许可

Cobalt Strike 及其 `c2lint`、示例 profile 为商业软件与各自发布方所有，使用需有效许可；本卡不复制、不分发其二进制、`c2lint` 或完整商业 profile。本卡的示例 profile、Python 检查脚本与说明文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。示例中的 `lab.example`、`https://lab.example/portal/`、`/api/v1/feed`、`60000` 等均为虚构靶场值；文中不含真实 C2 地址、令牌、凭据与密钥。

取得日期：2026-12-22。
