# 拆解注释：Malleable C2 —— jQuery 风格 profile（threatexpress）

- 原文件 A：`上游原文/malleable-c2-threatexpress/jquery-c2.4.9.profile`（Cobalt Strike Malleable C2 profile），754 行。
- 原文件 B：`上游原文/malleable-c2-threatexpress/MalleableExplained.md`（字段说明），482 行。
- 上游与许可：threatexpress/malleable-c2，commit `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8`，**GPL-3.0**（`上游原文/malleable-c2-threatexpress/LICENSE` 随附 GPLv3 全文）。
- 说明：仅静态阅读；未加载进 Cobalt Strike、未运行。profile 中不含可直接执行的载荷——它是一个**配置文本**，描述“C2 的 HTTP 请求/响应长什么样”。

> 说明：profile 里的 `prepend`/`append` 是大段 jQuery 源码文本（290、293、622、625、690、691 行），用于把二进制响应夹在合法 JS 里；本注释不复述其内容，只标注位置和用途。

## 1. 文件分区（按行号）

| 行段 | 内容 |
| --- | --- |
| 1–44 | 注释头：参数值的引号、反斜杠转义规则；34 行提醒 `http-post.client` 编译后须 <252 字节 |
| 45–106 | 全局：`sample_name`（45）、`sleeptime "45000"`（57）、`jitter "37"`（64）、`data_jitter "100"`（71）、`headers_remove`（74 起）、`useragent`（95，IE11 UA） |
| 108–127 | `https-certificate`：CN/S 设为 jquery.com 风格 |
| 138–162 | `http-beacon`（159–162）：`library "winhttp"`；`tasks_*` 尺寸（147–149） |
| 164–200 | TCP/SMB Beacon：`tcp_port "42585"`（180）、`tcp_frame_header "\x80"`（181）、`pipename`（198）、`pipename_stager`（199）、`smb_frame_header "\x80"`（200） |
| 203–243 | DNS Beacon：`dns_idle "74.125.196.113"`（226，Google 的一个 IP）、`dns_max_txt "252"`、`dns_sleep "0"`、`dns_ttl "5"`、`maxdns "255"`、`dns_stager_prepend`/`dns_stager_subhost`（231–232）、`put_metadata "e.md."`（239） |
| 245–255 | SSH Beacon：`ssh_banner`（254）、`ssh_pipename "wkssvc##"`（255） |
| 257–276 | Staging 说明与 `host_stage "true"`（275）、域前置 Host 注释（270）、“数据变换在 staging 不支持”（272） |
| 277–305 | `http-stager` 块：`uri_x86`/`uri_x64`（278–279）、`server` 响应头（282–286）、`prepend`/`append`（290–293）、`print`（294）、`client` 请求头（299–303） |
| 307–480 | `stage` 块：`allocator "VirtualAlloc"`（412）、`magic_pe "NO"`（415）、`userwx "false"`（416）、`obfuscate "true"`（418）、`cleanup "true"`（419）、`sleep_mask "true"`（421）、`name "srv.dll"`（432）、`rich_header`（433）、`syscall_method "None"`（446）、`transform-x86`（449）、`stringw "jQuery"`（461） |
| 485–570 | `process-inject`：`allocator "NtMapViewOfSection"`（488）、`bof_allocator`/`bof_reuse_memory`、`min_alloc`、`transform` |
| 571–580 | `block_useragents "curl*,lynx*,wget*"`（571） |
| 590–629 | `http-get` 块 |
| 650–695 | `http-post` 块 |
| 700–745 | 注释掉的 GET-only 变体（700 起） |
| 747–754 | 变体说明 |

## 2. beacon 节奏：决定时间维度的三个字段

- `sleeptime`（57 行）= 45000 ms；`jitter`（64 行）= 37%，即实际间隔在 45s 的 ~63%–100% 间随机（Cobalt Strike 的 jitter 语义）。
- `data_jitter`（71 行）= 100：在 HTTP 响应/请求中追加随机长度的 null 数据，改变**字节长度**特征。
- `MalleableExplained.md:115` 明确说：蓝队可以按“周期性间隔”识别 beacon，jitter 就是为打散这一特征。因此检测应看“**近似周期 + 小抖动**”而不是精确等间隔。

## 3. `http-stager`：stage1 的下载外观（277–305 行）

```text
http-stager {
    set uri_x86 "/jquery-3.3.1.slim.min.js";
    set uri_x64 "/jquery-3.3.2.slim.min.js";
    server {
        header "Server" "NetDNA-cache/2.2";
        header "Cache-Control" "max-age=0, no-cache";
        header "Pragma" "no-cache";
        header "Connection" "keep-alive";
        header "Content-Type" "application/javascript; charset=utf-8";
        output { prepend "/*! jQuery v3.3.1 ... */"; append "..."; print; }
    }
    client {
        header "Accept" "text/html,application/xhtml+xml,...,*/*;q=0.8";
        #header "Host" "code.jquery.com";
        header "Referer" "http://code.jquery.com/";
        header "Accept-Encoding" "gzip, deflate";
    }
}
```

- stage 的响应是“**开头一段合法 jQuery 注释、结尾一段合法 JS、中间夹二进制**”（`prepend` 290 行、`append` 293 行、`print` 294 行）。因为 stage 不支持数据变换（272 行），二进制不会被 base64url 包装——它直接夹在文本之间。
- 301 行的 `Host` 被注释掉，270 行解释了原因：**仅在域前置时**才显式指定 Host，否则 CDN 会按 Host 路由导致失败。这正是第 4 节域前置的配置面。
- 响应的 `Server: NetDNA-cache/2.2` 与 `Content-Type: application/javascript` 是“模仿 jQuery CDN 缓存节点”的伪装头。检测上它们属于**易改的静态特征**（改一行 profile 就没了），应作为弱特征使用。

## 4. `http-get` / `http-post`：beacon 的常规通道（590–695 行）

**http-get（590–629）**：

```text
http-get {
    set uri "/jquery-3.3.1.min.js";
    set verb "GET";
    client {
        header "Accept" "...";
        #header "Host" "code.jquery.com";
        header "Referer" "http://code.jquery.com/";
        header "Accept-Encoding" "gzip, deflate";
        metadata { base64url; prepend "__cfduid="; header "Cookie"; }
    }
    server {
        header "Server" "NetDNA-cache/2.2";
        ... 
        output { mask; base64url; prepend "..."; append "..."; print; }
    }
}
```

- `metadata` 段（602–606）：把 beacon 元数据（主机/用户/进程等）**base64url 编码，前加 `__cfduid=`，放到 `Cookie` 头里**。`__cfduid` 是 Cloudflare 的真实 cookie 名——这是把“Cookie 携带 base64url 段”伪装成 CDN 行为。
- `output` 段（617–627）：先 `mask`（XOR 掩码），再 `base64url`，然后 `prepend` 大段 JS 文本，`print` 输出——即响应体看起来是一段 jQuery 源码，其中夹着 base64url+mask 的 beacon 指令。
- 因此 **http-get 的检测面**：`GET /jquery-*.min.js`、`Cookie: __cfduid=<base64url>`、响应里“大段 JS + 含 `=`/`_`/`-` 的 base64url 串”。

**http-post（650–695）**：

- `uri "/jquery-3.3.2.min.js"`、`verb "POST"`；
- `id` 段（662–666）：`mask; base64url; parameter "__cfduid";` ——把 beacon id 作为表单参数 `__cfduid` 提交；
- `output`（668–672）：`mask; base64url; print;` ——提交的数据体是 base64url+mask；
- `server` 段（676–693）同 http-get 的响应伪装。

**两者的共同点**：`uri` 都用真实 jQuery 文件名（`.min.js` 版本），`Referer` 都是 `http://code.jquery.com/`，`Server` 都是 `NetDNA-cache/2.2`，并且 `metadata`/`id`/`output` 三段都经过 `mask`/`base64url` 变换。检测应组合这些**同一 profile 内互相一致**的弱特征（URI + Referer + Cookie 名 + 编码方式），而不是只看单个字段。

## 5. DNS / TCP / SMB / SSH 字段

- `dns-beacon`（224–243）：`dns_idle "74.125.196.113"` 是**空闲时**用来“保持通道”的固定应答（Google 的 IP，看起来像正常流量）；`dns_ttl "5"` 很短，意味着 DNS 缓存很快过期、响应需频繁回源；`dns_max_txt "252"` 与 `maxdns "255"` 控制单条应答/请求的字节上限；`dns_stager_prepend ".resources.123456."` 与 `dns_stager_subhost ".feeds.123456."` 是 stage 请求的子域构造（数字串是占位符）。
- `tcp_frame_header "\x80"` 与 `smb_frame_header "\x80"`（181、200 行）：在 TCP/SMB 消息前加一个 `0x80` 字节作为帧头。这类**单字节固定帧头**在自定义协议的流量里是可观察的。
- `pipename "mojo.5688.8052.183894939787088877##"`（198 行）与 `pipename_stager`（199）模仿 Chrome 的 Mojo 命名管道格式；`ssh_banner "OpenSSH_7.4 Debian (protocol 2.0)"`（254）模仿 Linux OpenSSH；`ssh_pipename "wkssvc##"`（255）。

## 6. 与 stager 相关的 `stage` 块（409–461 行）

- `allocator "VirtualAlloc"`（412）、`userwx "false"`（416）、`obfuscate "true"`（418）、`cleanup "true"`（419）、`sleep_mask "true"`（421）、`syscall_method "None"`（446）等字段属于**载荷自身的构建参数**，不直接改变网络外形，但会影响主机侧检测面（内存权限、PE 特征）。
- `magic_pe "NO"`（415）：让 stage 不以 `MZ` 开头，反射加载时绕过以 `MZ` 为入口的内存扫描（配合 `userwx false` 与 `sleep_mask`）。
- `name "srv.dll"`（432）、`rich_header`（433）、`stringw "jQuery"`（461）：把 payload 伪装成 `srv.dll` 并注入伪造的 Rich 头与字符串——属于“二进制层伪装”，本专题不展开，归 [终端检测机制深挖](../../../../检测响应/终端检测机制深挖/README.md) 等相邻专题。
- `MalleableExplained.md` 对这些字段的说明分别在 5–17（cleanup/library）、19–27（syscall_method）、29–48（bof_allocator）、50–69（tasks_* 尺寸）、71–88（stage 选项）、90–120（示例 profile 辅助字段）行。

## 7. 数据变换语言（mask/base64url/prepend/append/print/parameter/header）

profile 用一串语句描述一段数据的变换链（如 `metadata { base64url; prepend "__cfduid="; header "Cookie"; }`）。`MalleableExplained.md` 没有逐条列出所有变换，但 profile 的写法说明了语义：

- `mask`：用固定字节做 XOR；
- `base64url`：URL 安全 base64（`-`/`_`，无填充）；
- `prepend`/`append`：在前后拼接文本；
- `print`/`parameter`/`header`：输出到响应体 / 表单参数 / HTTP 头。

回归检测时，应注意：**同一个变换链会在请求/响应留下固定结构**（例如 `__cfduid=` 前缀 + 无填充 base64url），而“mask”会把密文的字节分布打乱——所以基于“高熵”的检测法对 `mask` 后的数据可能依然有效（XOR 不改熵），但对 `base64url` 的解码尝试才是关键。

## 8. 可引用的检查点

| 检查点 | 行号（profile） |
| --- | --- |
| 时间与 jitter | 57、64、71 |
| `http-beacon` library | 159–162 |
| TCP/SMB 帧头 `\x80` | 181、200 |
| DNS beacon 参数 | 224–243 |
| staging 的 Host 注释与变换限制 | 270、272、274–275 |
| `http-stager` 请求/响应 | 277–305 |
| `stage` 块 | 409–461 |
| `http-get` metadata/output | 590–629 |
| `http-post` id/output | 650–695 |
| 字段说明（MalleableExplained.md） | 5–17、19–27、29–48、50–69、71–88、90–120 |

主文档对应：第 2.2 节（stager）、第 3 节（profile）、第 4 节（域前置）；检测字段与规则方向见 [../检测映射.md](../检测映射.md)。
