# 拆解注释目录说明

本目录是“DNS 报文解析与 DNSSEC 校验边界”专题的逐段中文注释，共 5 篇。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：每个小节先给出 `原文件 \`路径\` L起-止：` 标注，紧跟代码围栏中的对应固定提交原文（由构建脚本按节选标记从归档原文逐行抽取），随后以中文段落解释该段源码的行为、默认值、分支、调用关系与可见边界。所有代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符（仅去除行尾回车符）；上游原文与中文补写分文件保存。全部内容为静态阅读，未安装、未编译、未启动或执行 miekg/dns、Go 工具链，未运行任何 DNS 查询、解析、DNSSEC/TSIG/SIG(0) 校验、区传送、截断或服务/客户端测试，结论未执行、未实测。

## 篇目与对应上游

固定上游：<https://github.com/miekg/dns>，标签 `v1.1.74`（轻量标签，无单独标签对象，`git cat-file -t v1.1.74` 返回 `commit`），提交 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`，提交日期 2026-12-02，根目录许可 BSD 3-Clause。下表“覆盖文件与行号范围”均相对 `上游原文/miekg-dns-v1.1.74/`，行号为该固定提交文件的行号。

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围（相对 `上游原文/miekg-dns-v1.1.74/`） |
| --- | ---: | ---: | --- |
| [01-报文编解码与名称压缩注释.md](01-报文编解码与名称压缩注释.md) | 28 | 5 | msg.go:22-47,50-72,94-116,168-193,206-245,246-310,311-348,354-360,381-452,472-505,535-557,582-605,619-649,653-674,739-825,827-872,971-1005,1105-1150,1152-1210<br>labels.go:12-38,107-148,154-212<br>msg_helpers.go:70-128,407-447,462-520,585-642<br>msg_generate.go:199-263<br>zmsg.go:815-853 |
| [02-资源记录与EDNS0解析注释.md](02-资源记录与EDNS0解析注释.md) | 28 | 6 | dns.go:8-18,31-73,116-158<br>types.go:24-66,129-158,198-216,266-276,498-529,919-961,985-991,1065-1071,1168-1208<br>zmsg.go:1439-1448,1151-1157,2978-2985,1003-1017,2743-2775<br>edns.go:13-33,161-190,193-230,319-368,370-403,445-462,870-884,928-970<br>scan.go:223-252,400-476<br>scan_rr.go:36-94 |
| [03-DNSSEC校验与TSIG-SIG0注释.md](03-DNSSEC校验与TSIG-SIG0注释.md) | 28 | 5 | dnssec.go:23-44,70-80,102-128,131-158,161-216,240-311,351-420,426-432,434-474,480-501,504-554,557-591,604-691<br>nsecx.go:10-44,47-95<br>tsig.go:17-33,37-75,97-108,171-216,231-260,263-322,325-381<br>sig0.go:16-72,76-143,144-193<br>xfr.go:49-85,87-138,140-204 |
| [04-传输服务客户端与截断注释.md](04-传输服务客户端与截断注释.md) | 27 | 8 | acceptfunc.go:1-59<br>msg_truncate.go:29-97,99-117<br>server.go:202-258,283-301,499-558,561-588,590-613,628-684,747-795<br>client.go:50-72,78-82,120-153,169-177,198-247,254-272,277-316,375-390<br>clientconfig.go:33-103,108-135<br>serve_mux.go:31-57,96-107<br>defaults.go:15-28,33-68,72-103,135-172<br>udp.go:41-66 |
| [05-测试解析器与边界验证注释.md](05-测试解析器与边界验证注释.md) | 28 | 19 | doc.go:1-32,99-123,159-171,278-291<br>README.md:99-112,133-160<br>go.mod:1-17<br>LICENSE:1-29<br>defaults.go:182-257,279-298,302-339<br>sanitize.go:7-50,56-86<br>duplicate.go:1-37<br>msg_test.go:291-309<br>labels_test.go:201-235,237-253<br>length_test.go:210-224<br>msg_truncate_test.go:138-158<br>parse_test.go:1228-1239<br>dns_test.go:99-126,170-206<br>tsig_test.go:127-184<br>dnssec_test.go:162-230<br>client_test.go:276-341<br>scan_test.go:174-197<br>server_test.go:239-293<br>acceptfunc_test.go:39-120 |
| 合计 | 139 | 41 | — |

上表由构建脚本根据五篇注释的节选标记自动生成，节选数与每处 `路径:起-止` 行号范围均与正文一致；合计 139 处，去重覆盖 41 个文件。各篇开头声明的节选数与表中数字相同。

## 与主文的对应关系

| 注释篇目 | 主题 | 对应主文章节 |
| --- | --- | --- |
| [01-报文编解码与名称压缩注释.md](01-报文编解码与名称压缩注释.md) | 报文常量与错误、`Msg`/`MsgHdr`、`compressionMap`、`packDomainName`/`UnpackDomainName`、TXT 编解码、`packRR`/`UnpackRRWithHeader`/`unpackRRslice`、打包与解包入口、`Question`/`Header` 编解码、`Msg.Len`、标签切分与比较、RR 头与 RDATA 边界、EDNS0 TLV、NSEC 位图、SVCB 键顺序、`msg_generate.go` 与生成代码 | [机制与源码拆解.md](../机制与源码拆解.md) 第 3、4、14 章 |
| [02-资源记录与EDNS0解析注释.md](02-资源记录与EDNS0解析注释.md) | `dns.go` 常量/RR 接口/`RFC3597`、类型与 Rcode/Opcode 常量、Header、Question、主要 RR 结构、生成代码的 pack/unpack、`OPT` 访问器、`EDNS0_SUBNET`/`EDNS0_COOKIE`/`EDNS0_EDE`/`EDNS0_ZONEVERSION`、`ZoneParser.SetIncludeAllowed`/`SetIncludeFS`、`$INCLUDE` 状态机、TXT 转义切片 | [机制与源码拆解.md](../机制与源码拆解.md) 第 4、6、14 章 |
| [03-DNSSEC校验与TSIG-SIG0注释.md](03-DNSSEC校验与TSIG-SIG0注释.md) | 算法常量与映射、DNSKEY 标志与 wire 结构、`KeyTag`/`ToDS`、`RRSIG.Sign`/`Verify`/`ValidityPeriod`、公钥解析、`rawSignatureData`、`HashName`、`NSEC3.Cover`/`Match`、TSIG 算法与 Provider、TSIG 结构、生成与验签、`tsigBuffer`、`stripTsig`、SIG(0) 签名/验证、`Transfer.In`/`inAxfr`/`inIxfr` | [机制与源码拆解.md](../机制与源码拆解.md) 第 7、8、9、10、11 章 |
| [04-传输服务客户端与截断注释.md](04-传输服务客户端与截断注释.md) | `DefaultMsgAcceptFunc`、`Msg.Truncate`/`truncateLoop`、`Server` 字段与默认值、`init`、UDP/TCP 服务循环、`serveDNS`、`response.WriteMsg`/`Write`、`Client` 字段、包级与客户端 `Exchange`、`DialContext`、`ExchangeWithConnContext`、`Conn.ReadMsg`/`ReadMsgHeader`、超时兜底、`ClientConfigFromReader`/`NameList`、`ServeMux`、消息构造辅助、`IsTsig`/`IsEdns0`/`popEdns0`、UDP 会话 | [机制与源码拆解.md](../机制与源码拆解.md) 第 5、12、13 章 |
| [05-测试解析器与边界验证注释.md](05-测试解析器与边界验证注释.md) | 包文档定位与呈现格式转义、TSIG 位置与 SIG(0) 范围、README 特性与 RFC 列表、`go.mod`、`LICENSE`、`IsDomainName`/`IsFqdn`/`IsRRset`/`CanonicalName`、`Dedup`/`normalizedString`、`IsDuplicate`、压缩/转义/规范化/长度/截断/畸形报文/父子域/RDATA/TSIG/DNSSEC/客户端错 ID/`$INCLUDE`/服务端位与 opcode/接受动作测试 | [机制与源码拆解.md](../机制与源码拆解.md) 第 1、5、6、14、15 章 |

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体架构，再按主题选读本目录篇目；观测面、字段与检测方向见 [检测映射.md](../检测映射.md)，上游清单与校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)，专题总览见 [专题 README](../README.md)。
- 行号对应固定提交 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`，不复用上游默认分支；需要核对原文时打开 `上游原文/miekg-dns-v1.1.74/<路径>` 按行号对照；原文与中文补写分文件保存，补写未改动上游字符。
- 每处的格式统一为：`原文件 \`路径\` L起-止：` 一行后紧跟代码围栏，围栏内为归档原文对应闭区间的逐行内容，围栏之后是该处中文注释。节选均避开了归档文件中含开发禁用标记的行（例如 `msg.go` L874 与 L1081、`dnssec.go` L421 与 L433、`client_test.go` L271、`server.go` L589 等未纳入节选）。
- 每篇末尾都有“静态观察与未执行声明”，总结该篇读到的语义边界；注释中凡标明“静态观察”“静态推断”“未执行”“未实测”的结论均未在运行环境复现。
- 本目录全部篇目的“未安装、未编译、未运行”声明一致：其中的报文编解码、压缩、截断、EDNS0、区域文件解析、DNSSEC/TSIG/SIG(0) 校验、区传送、服务端与客户端行为均来自固定提交源码与测试文本的阅读，不作实测结论。

## 复验方法

1. 校验原文完整性：进入 `上游原文/` 目录，使用 `sha256sum -c SHA256SUMS.txt`，或用 Python `hashlib.sha256` 逐行读取 `SHA256SUMS.txt` 并对其余列路径计算比对；应得到 90 个文件全部一致、无缺失或多余。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与其自身；其自身为 UTF-8 无 BOM、LF 换行，共 90 行、8742 字节，SHA-256 为 `cfba33aecf66658e3540a395afc864b2dd16f48e56d54e39f91f359bad7efefd`，首行为 `74a7b790488334d8a15bb0349ef1ceed3d4bb107f1c175460d5049217f0b5b89  miekg-dns-v1.1.74/AUTHORS`，末行为 `f0cf39e6b1c0cb13c749e50b5d4ea51b488185038da98e3845dd4681ebc271d6  miekg-dns-v1.1.74/ztypes.go`。
2. 校验提交一致：在取得克隆目录执行 `git -C <克隆目录> rev-parse HEAD`，应为 `5cb3c6e994c2375034f25fc4f21fa88b2c047587`；执行 `git -C <克隆目录> cat-file -t v1.1.74` 应返回 `commit`，说明 `v1.1.74` 为轻量标签、无单独标签对象；`git -C <克隆目录> rev-parse "v1.1.74^{}"` 应为同一提交。归档文件来自该提交的 Git blob，而非工作区副本。
3. 校验节选与行号：按每篇每处的 `原文件 \`路径\` L起-止：` 标记打开 `上游原文/miekg-dns-v1.1.74/<路径>`，核对代码块与原文第起行至止行逐行一致；代码块由构建脚本抽取生成，不手工改写；若行号或内容不符，以归档原文与 `SHA256SUMS.txt` 为准并记录差异。
4. 校验篇目与节选数：五篇注释的节选数应为 28、28、28、27、28，合计 139 处（各篇均在 15～28 处范围）；去重后覆盖 41 个文件；主文二级章节应为 16 章（见 [机制与源码拆解.md](../机制与源码拆解.md)）。
5. 链接与格式复验：剥离代码块后检查本目录与专题其它文档的相对链接是否指向仓库内实际存在且未被忽略的文件；本目录 README 的相邻链接（`../README.md`、`../机制与源码拆解.md`、`../检测映射.md`、`../上游原文/README.md`、`../上游原文/SHA256SUMS.txt` 等）均应可解析。检查文件为 UTF-8 无 BOM、LF 换行，且禁用标记为 0。
6. 本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 Go 工具链或 miekg/dns；未复制来源、许可与静态缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/DNS报文解析与DNSSEC校验边界.md)。

<!-- kb-navigation:start -->

- [01-报文编解码与名称压缩注释.md](01-报文编解码与名称压缩注释.md)
- [02-资源记录与EDNS0解析注释.md](02-资源记录与EDNS0解析注释.md)
- [03-DNSSEC校验与TSIG-SIG0注释.md](03-DNSSEC校验与TSIG-SIG0注释.md)
- [04-传输服务客户端与截断注释.md](04-传输服务客户端与截断注释.md)
- [05-测试解析器与边界验证注释.md](05-测试解析器与边界验证注释.md)

<!-- kb-navigation:end -->
