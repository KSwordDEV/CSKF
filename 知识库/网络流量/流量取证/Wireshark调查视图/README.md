# Wireshark调查视图

实收官方用户指南四个完整小节：Expert Information、Protocol Hierarchy、Conversations、Endpoints，另存六张PNG原图。原始HTML、阅读稿、图片表、版本与文档许可证据位于本主题 `本地阅读/站点文章/`。已有TCP Analysis全文复用，不计新增。

## 先写清统计对象

每次调查至少说明捕获时间范围、采集位置、显示过滤器，以及统计窗口是否限制到显示过滤器。捕获文件只能代表采集点所见，还需考虑截断、丢包和单向采集。

| 要回答的问题 | 本地小节标题 | 记录重点 |
| --- | --- | --- |
| 哪些协议层次占比较高 | The “Protocol Hierarchy” Window | 协议层次、统计分母、包数／字节／PDU口径 |
| 哪些端点需要继续检查 | Endpoints | 协议页、地址或地址与端口、方向、过滤范围及聚合视图 |
| 哪两端之间集中通信 | Conversations | 双端标识、双向计数、时间区间、速率单位和后续过滤条件 |
| 哪些包需要回到明细核对 | Expert Information | Packet #、Summary、Group、Protocol、Severity及具体字段 |

### 协议与端点统计

一包可能同时计入IP、TCP和上层协议，Protocol Hierarchy各层Percent Packets相加可以超过100%。End Packets表示该协议为包中最高已解析层的包数；重组、协议开销和未解析数据会影响父子层统计关系。同一包也可能含多个相同协议的PDU，不能把PDUs直接等同于Packets。

Endpoints中的端点由所选协议层决定。IPv4按地址，TCP和UDP按地址与端口组合；广播、多播还会作为附加端点显示，行数不能直接当作物理主机数。IPv4聚合视图另受偏好及subnets文件影响，交接时需保留这些条件。

### 会话统计

Conversations需要区分Rel Start、Abs Start和持续时间。双向平均速率单位为bits/s，不能按bytes/s记录。Total Packets与Percent Filtered说明过滤子集和总量的关系，截图和导出结果应附过滤条件。

TCP页的Flows描述单向发送阶段，与Follow Stream中的轮次相关，不是新建TCP连接数；所选协议页不同，列也可能不同。本文没有运行Wireshark来验证界面行为。

### Expert提示只是起点

提示的数量和内容依赖各协议dissector。存在提示未必发生故障，没有提示也不能排除问题；Malformed还可能与dissector缺陷有关。颜色和最高严重性用于定位，结论应回到具体包号、字段及上下文，不直接把提示写成攻击成立。

六张原图分别展示Expert对话框、明细树颜色、Expert列表列、协议层次、会话窗口和端点窗口。原图与说明保留，没有用OCR文字替代界面布局。

## 图件、完整性与缺口

- 正文明确img共11项，成功保存6项PNG，未取5项SVG提示图标，含重复引用。
- Endpoints另有一条未渲染成img的IPv4聚合图指令；该图未取得，不纳入11项img分母，未猜测地址下载。
- 四节无pre代码块，字段表达式与inline code随原文保留，不把它们算作独立程序。
- 原HTML共12个table元素，其中Expert有1张数据表，其余用于图件或提示框排版；转换警告保留，HTML中的原始跨行／跨列关系仍可核查。

独立离线核对四节连续规范化文字、15个标题与69段落的首尾和顺序一致；Expert数据表含表头4行×4列，逐单元格相同。六张PNG的摘要、字节、尺寸、签名与完整解码通过，八项原件／阅读稿摘要相符；32个本地文件实际被Git忽略、零跟踪。图件及缺图位置逐项对应后参与正文比较，未通过删去段落来获得一致结果。

没有抓包、下载样例PCAP、执行字段表达式或访问文章涉及的目标。没有镜像未选章节及站点资源，原始HTML只作字节原件，不直接作为离线网页打开。

## 来源、版本与许可

发布者：Wireshark官方用户指南；同批首页署名Richard Sharpe、Ed Warnicke、Ulf Lamping。取得日期：2026-12-20 UTC；首页实际显示Version 5.1.0，不据此宣称稳定版、固定提交或本机版本。逐篇响应信息、取得／离线归档时间和SHA-256分别保留。

| 完整小节 | 原始地址 |
| --- | --- |
| Expert Information | https://www.wireshark.org/docs/wsug_html_chunked/ChAdvExpert.html |
| Protocol Hierarchy | https://www.wireshark.org/docs/wsug_html_chunked/ChStatHierarchy.html |
| Conversations | https://www.wireshark.org/docs/wsug_html_chunked/ChStatConversations.html |
| Endpoints | https://www.wireshark.org/docs/wsug_html_chunked/ChStatEndpoints.html |

文档自己的AppGPL章明确声明GNU GPL并附GPL v2文本，原件已保存，不从软件许可反推，也不自行确定only/or-later。全文、原图和许可证据本批继续本地保存。本文为本库原创导读，采用MIT。
