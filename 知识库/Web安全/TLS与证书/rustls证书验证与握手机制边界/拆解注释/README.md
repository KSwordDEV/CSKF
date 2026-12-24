# 拆解注释索引：rustls 证书验证与握手机制边界

本目录包含五篇逐段拆解注释，对 rustls 标签 `v/0.23.49`（轻量标签，解引用提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190`，提交日期 2026-12-11）的入口与错误模型、版本与套件、消息编解码与握手消息、记录层与分帧、客户端/服务端握手与 WebPKI 证书/SNI 验证、密钥派生与会话恢复、测试文本、模糊目标与构建手册做原文节选和导读。五篇共 102 处节选，覆盖 49 个不同归档文件，全部节选由构建脚本从 `上游原文/rustls-0.23.49/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 rustls、Cargo、Rust 编译器或任何依赖，未运行任何握手、测试或模糊器，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-入口错误模型与版本套件注释.md](01-入口错误模型与版本套件注释.md) | 17 | 11 | `rustls/src/versions.rs` L23-L97（节选 23-46、69-97）<br>`rustls/src/builder.rs` L192-L225（节选 192-225）<br>`rustls/src/enums.rs` L79-L109（节选 79-109）<br>`rustls/src/suites.rs` L15-L137（节选 15-51、103-137）<br>`rustls/src/client/client_conn.rs` L303-L323（节选 303-323）<br>`rustls/src/server/server_conn.rs` L477-L502（节选 477-502）<br>`rustls/src/error.rs` L15-L208（节选 15-45、146-208）<br>`rustls/src/check.rs` L40-L70（节选 40-70）<br>`rustls/src/conn.rs` L41-L90（节选 41-90）<br>`rustls/src/common_state.rs` L433-L1152（节选 433-465、600-659、1015-1094、1147-1152）<br>`rustls/src/lib.rs` L302-L317（节选 302-317） |
| [02-消息编解码与握手消息注释.md](02-消息编解码与握手消息注释.md) | 20 | 9 | `rustls/src/msgs/codec.rs` L30-L382（节选 30-74、286-324、326-382）<br>`rustls/src/msgs/macros.rs` L19-L70（节选 19-70）<br>`rustls/src/enums.rs` L6-L48（节选 6-48）<br>`rustls/src/msgs/alert.rs` L8-L26（节选 8-26）<br>`rustls/src/msgs/ccs.rs` L6-L23（节选 6-23）<br>`rustls/src/msgs/message/mod.rs` L19-L71（节选 19-71）<br>`rustls/src/msgs/message/outbound.rs` L274-L307（节选 274-307）<br>`rustls/src/msgs/message/inbound.rs` L56-L170（节选 56-87、155-170）<br>`rustls/src/msgs/handshake.rs` L266-L2724（节选 266-291、316-365、1324-1374、1398-1418、1530-1589、1605-1651、1714-1726、2567-2651、2686-2724） |
| [03-记录层分帧与流量边界注释.md](03-记录层分帧与流量边界注释.md) | 18 | 9 | `rustls/src/msgs/fragmenter.rs` L8-L103（节选 8-70、73-103）<br>`rustls/src/record_layer.rs` L21-L296（节选 21-36、59-101、107-139、191-205、253-270、276-296）<br>`rustls/src/msgs/deframer/mod.rs` L12-L209（节选 12-83、181-209）<br>`rustls/src/msgs/deframer/handshake.rs` L21-L376（节选 21-74、164-181、300-376）<br>`rustls/src/msgs/deframer/buffers.rs` L196-L252（节选 196-252）<br>`rustls/src/vecbuf.rs` L12-L72（节选 12-72）<br>`rustls/src/hash_hs.rs` L11-L75（节选 11-75）<br>`rustls/src/conn.rs` L792-L822（节选 792-822）<br>`rustls/src/conn/unbuffered.rs` L201-L275（节选 201-275） |
| [04-握手校验与证书SNI验证注释.md](04-握手校验与证书SNI验证注释.md) | 23 | 8 | `rustls/src/client/hs.rs` L655-L940（节选 655-718、720-778、838-892、894-940）<br>`rustls/src/server/hs.rs` L549-L790（节选 549-606、608-687、722-790）<br>`rustls/src/server/tls13.rs` L79-L460（节选 79-119、138-178、192-255、258-322、353-385、401-460）<br>`rustls/src/webpki/verify.rs` L56-L266（节选 56-104、155-209、245-266）<br>`rustls/src/webpki/server_verifier.rs` L34-L282（节选 34-47、114-128、236-282）<br>`rustls/src/webpki/client_verifier.rs` L348-L401（节选 348-401）<br>`rustls/src/webpki/mod.rs` L59-L104（节选 59-104）<br>`rustls/src/verify.rs` L12-L325（节选 12-64、277-325） |
| [05-密钥派生会话恢复与测试构建注释.md](05-密钥派生会话恢复与测试构建注释.md) | 24 | 16 | `rustls/src/tls13/key_schedule.rs` L22-L1039（节选 22-88、91-147、512-566、989-1039）<br>`rustls/src/tls12/mod.rs` L94-L339（节选 94-138、155-240、323-339）<br>`rustls/src/msgs/persist.rs` L21-L519（节选 21-65、262-297、334-355、500-519）<br>`rustls/src/ticketer.rs` L286-L356（节选 286-356）<br>`rustls/src/server/server_conn.rs` L355-L411（节选 355-411）<br>`rustls/src/server/tls13.rs` L324-L351（节选 324-351）<br>`rustls/src/msgs/handshake_test.rs` L197-L236（节选 197-236）<br>`rustls/src/msgs/message_test.rs` L14-L48（节选 14-48）<br>`rustls/tests/client_cert_verifier.rs` L91-L118（节选 91-118）<br>`rustls/tests/server_cert_verifier.rs` L47-L77（节选 47-77）<br>`fuzz/fuzzers/server.rs` L74-L89（节选 74-89）<br>`rustls/src/manual/implvulns.rs` L42-L48（节选 42-48）<br>`rustls/src/manual/features.rs` L9-L56（节选 9-56）<br>`rustls/Cargo.toml` L1-L31（节选 1-31）<br>`LICENSE` L1-L9（节选 1-9）<br>`SECURITY.md` L60-L71（节选 60-71） |
| 合计 | 102 | 49 | 五篇合计覆盖 49 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在本篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 49 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/rustls-0.23.49/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| 01 | 第 3、8、13、15 章 | 版本集合与 `EnabledVersions`、配置构造器的一致性检查、内容类型/协议版本枚举、`CipherSuiteCommon::confidentiality_limit` 与套件适用性、`ClientConfig`/`ServerConfig` 构建入口、`Error`/`InvalidMessage` 分类、`require_handshake_msg!` 守卫、`Connection` 分派、加密前刷新/关闭、入站告警处理、`TemperCounters` 配额与默认缓冲上限 |
| 02 | 第 4、5、12 章 | `Reader`/`ListLength`/`LengthPrefixedBuffer`、枚举宏、告警与 CCS 载荷、`MessagePayload` 分派、五字节线路头检查、TLS1.3 去填充与保护 CCS 拒绝、SNI 解析与重复检查、ClientHello 编码/读取、HelloRetryRequest 编码/读取、ServerHello 读取、证书 64 KiB 上限、`HandshakePayload` 类型映射与 `read_version` |
| 03 | 第 9、10、13 章 | `MessageFragmenter` 与 `Chunker`、`RecordLayer` 状态/序列号/软硬上限、`PreEncryptAction`、`DeframerIter`、握手 deframer 跨记录合并与 64 KiB 限制、`DeframerVecBuffer::prepare_read`、`ChunkVecBuffer` 限额、`HandshakeHashBuffer`、`read_tls`/`write_tls` 与 `ConnectionState` |
| 04 | 第 5、6、7、11、13 章 | 客户端 ServerHello/HRR 严格校验、服务端 ClientHello/SNI/套件与组选择、TLS1.3 PSK binder 与 early data 决策、客户端认证与 0.5-RTT 条件、WebPKI 签名映射与证书链/主机名验证、服务端/客户端验证器默认策略、`pki_error` 映射、验证能力标记类型与 `NoClientAuth` |
| 05 | 第 8、11、13、14、15 章 | TLS1.3 密钥调度与 `SecretKind` 标签、TLS1.2 主密钥/密钥块/verify_data/降级哨兵、票据过期与新鲜度、`TicketRotator` 轮换、服务端 early data/0.5-RTT/票据数量、SNI 与消息语料测试、证书验证器测试、服务端模糊循环、验证能力说明、特性/非特性列表、Cargo 元数据、三许可与安全政策 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口；五篇注释分别覆盖主文第 3 至 15 章的核心源码与测试；[检测映射.md](../检测映射.md) 的 C1～C9 则把注释中的错误码、版本/套件协商、证书/SNI 验证、记录层上限、会话恢复与构建声明转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，逐行与归档文件对应闭区间一致；因此如果要在本地复核，建议直接对 `上游原文/rustls-0.23.49/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、错误文本、常量值与分支描述都来自这一固定提交；在阅读 [上游原文/README.md](../上游原文/README.md) 时可以对照分组与体量说明，判断某个源文件是否完整归档。

需要特别留意归档边界与禁用语汇：归档中 `rustls/src/conn/unbuffered.rs` 第 348、402 行、`rustls/src/msgs/enums.rs` 第 391、407、433 行与 `rustls/tests/api.rs` 第 7198 行含上游自带的标记或注释词，这些词属于本专题自写文档的禁用语汇，五篇节选均已避开对应行，讲解也未引用原词。归档以外未复制的文件（如 `rustls/src/testdata/` 的 deframer 测试夹具、`fuzz/corpus/` 语料、其余测试与示例、`rustls/src/crypto/*` 各提供者实现、`rustls/src/quic.rs`、`rustls/src/compress.rs` 等）不在节选范围内，相关结论只能按已归档调用点、测试文本与手册声明间接说明。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、9570 字节，自身 SHA-256 为 `995418128e6e3f97f88be4c5043e612dc79bc9a4171dd9a066a36d3336b25695`，首行为 `c5d082473fb4c4de382f9ccddb92ffc605e2888d1fc80f8fbfe898615366989b  rustls-0.23.49/Cargo.toml`，末行为 `b2a4e9587bf1ecb7588ca22ab8e7e7766ff5829a4fc47818f5fae88c54ad7c7e  rustls-0.23.49/rustls/tests/unbuffered.rs`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/rustls-0.23.49/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 LF 换行、无 CR、全部 90 个文件均以 LF 结尾，比较时仍应按原始字节处理。
3. 核对节选数量与索引：五篇导语分别声明“节选 17”“节选 20”“节选 18”“节选 23”“节选 24 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 102 处、去重覆盖 49 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `995418128e6e3f97f88be4c5043e612dc79bc9a4171dd9a066a36d3336b25695` 与 9570 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 rustls、Cargo、Rust 编译器或任何依赖，未执行任何握手、解析、构建、测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-入口错误模型与版本套件注释.md](01-入口错误模型与版本套件注释.md)
- [02-消息编解码与握手消息注释.md](02-消息编解码与握手消息注释.md)
- [03-记录层分帧与流量边界注释.md](03-记录层分帧与流量边界注释.md)
- [04-握手校验与证书SNI验证注释.md](04-握手校验与证书SNI验证注释.md)
- [05-密钥派生会话恢复与测试构建注释.md](05-密钥派生会话恢复与测试构建注释.md)

<!-- kb-navigation:end -->
