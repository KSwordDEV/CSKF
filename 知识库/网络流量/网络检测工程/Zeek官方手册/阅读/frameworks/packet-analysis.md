# Packet Analysis

## The Flow of Packets

The basic packet flow through Zeek is as follows.  First, an `IOSource` deals with
getting the packets into Zeek. While an `IOSource` can be used to interface all
sorts of capturing mechanisms, the default source makes use of libpcap to either
read PCAP files or sniff an interface. Once acquired, a packet is handed into
the packet analysis and processed layer by layer.

![Nesting of Protocol Data Units (PDUs)](../../上游原文/frameworks/packet-analysis-pdu.svg)

Nesting of Protocol Data Units (PDUs).At the lower layers, Protocol Data Units (PDUs) typically consist of a header
and a payload, where the payload is the next layer's PDU and the header carries
a numeric identifier that determines the encapsulated protocol (see figure
above, where "ID" denotes the location of such a numeric protocol identifier
within the header).

Each packet analyzer parses the packet's header according to the implemented
protocol, determines a suitable analyzer for the encapsulated protocol and hands its
payload to that next analyzer. Once the IP layer is reached, packet analysis is
finished and Zeek continues by constructing a session for the observed
connection. After session analysis, which includes processing of TCP and UDP,
the packet continues its journey into the land of application layer analyzers.
There, Dynamic Protocol Detection is used to determine the application layer
protocol and continue the analysis.

## Packet Analyzer Configuration

The following script shows an example configuration of the Ethernet packet
analyzer:

[packet-analysis-1-ethernet.zeek](../../上游原文/frameworks/packet-analysis-1-ethernet.zeek)

```zeek
module PacketAnalyzer::ETHERNET;

export {
	## Default analyzer
	const default_analyzer: PacketAnalyzer::Tag = PacketAnalyzer::ANALYZER_IP &redef;

	## IEEE 802.2 SNAP analyzer
	global snap_analyzer: PacketAnalyzer::Tag &redef;
	## Novell raw IEEE 802.3 analyzer
	global novell_raw_analyzer: PacketAnalyzer::Tag &redef;
	## IEEE 802.2 LLC analyzer
	global llc_analyzer: PacketAnalyzer::Tag &redef;
}

event zeek_init() &priority=20
	{
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x8847, PacketAnalyzer::ANALYZER_MPLS);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x0800, PacketAnalyzer::ANALYZER_IP);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x86DD, PacketAnalyzer::ANALYZER_IP);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x0806, PacketAnalyzer::ANALYZER_ARP);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x8035, PacketAnalyzer::ANALYZER_ARP);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x8100, PacketAnalyzer::ANALYZER_VLAN);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x88A8, PacketAnalyzer::ANALYZER_VLAN);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x9100, PacketAnalyzer::ANALYZER_VLAN);
	PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ETHERNET, 0x8864, PacketAnalyzer::ANALYZER_PPPOE);
	}

```

Within `zeek_init`, various EtherType-to-PacketAnalyzer mappings are
registered by using `PacketAnalyzer::register_packet_analyzer`.  For
example, for EtherType `0x8864`, the packet's payload is passed to the PPPoE
analyzer.

The `default_analyzer` analyzer specifies which packet analyzer to use if
none of the mappings matched. In case of Ethernet, we try to fall back to IP.

Furthermore, Ethernet needs to handle different types of frames, with three of
them identified using the first payload bytes (see [Wikipedia](https://en.wikipedia.org/wiki/Ethernet_frame#Types)).
As the EtherType needs to be interpreted with respect to the frame type in these
cases, the Ethernet analyzer provides three additional configuration parameters,
`snap_analyzer`, `novell_raw_analyzer`, and `llc_analyzer`.
to configure analyzers that handle the different frame types.

> **note**
> There are a few conventions involved here:
> 
> - The name of the module is expected to be `PacketAnalyzer::<analyzer's canonical name>`.
> - The default analyzer is expected to be named `default_analyzer`.

Packet analysis starts at a root analyzer that dispatches based on the link
types obtained from the `IOSource`. Accordingly
[/scripts/base/packet-protocols/root/main.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/base/packet-protocols/root/main.zeek.rst) contains the following
call to integrate the Ethernet analyzer:

```zeek
PacketAnalyzer::register_packet_analyzer(PacketAnalyzer::ANALYZER_ROOT, DLT_EN10MB, PacketAnalyzer::ANALYZER_ETHERNET);
```

## Packet Analyzer API

Just like for other parts of Zeek, a plugin may provide a packet analyzer by
adding a packet analysis component that instantiates an analyzer. The packet
analyzer itself is implemented by inheriting from
`zeek::packet_analysis::Analyzer` and overriding the `AnalyzePacket()`
method. The following is an excerpt from a test case that shows the exemplary
analysis of LLC:

[packet-analysis-2-llc.cc](../../上游原文/frameworks/packet-analysis-2-llc.cc)

```C++
bool LLCDemo::AnalyzePacket(size_t len, const uint8_t* data, Packet* packet)
	{
	// Rudimentary parsing of 802.2 LLC
	if ( 17 >= len )
		{
		packet->Weird("truncated_llc_header");
		return false;
		}

	if ( ! llc_demo_message )
		return true;

	auto dsap = data[14];
	auto ssap = data[15];
	auto control = data[16];

	event_mgr.Enqueue(llc_demo_message,
		val_mgr->Count(dsap),
		val_mgr->Count(ssap),
		val_mgr->Count(control));

	return true;
	}

```

First, we verify that the size of the packet matches what we expect. If that is
not the case, we create a weird using the `Packet` object that is passed along
the chain of analyzers. To signal that the analysis failed, the method returns
`false`. For valid packets, we just read some protocol-specific values. As of
now, there is no mechanism to pass extracted meta data on to other analyzers.
While it is possible to trigger events that receive these values as parameters,
keep in mind that handling events for every packet can be *extremely
expensive*. However, for our test case we defined an event as follows in a
separate `.bif` file:

```zeek
event llc_demo_message%(dsap: count, ssap: count, control: count%);
```

Before we can expect the event to be generated, we need to integrate the
analyzer. The configuration might be included in the scripts that are shipped
with the packet analyzer. For example, one could add a new EtherType by
adding a call to `PacketAnalyzer::register_packet_analyzer` from
within a `zeek_init` event handler.
For the LLC example we redefine one of the additional constants:

```zeek
redef PacketAnalyzer::ETHERNET::llc_analyzer = PacketAnalyzer::ANALYZER_LLC_DEMO;
```

In this example, packet analysis as well as all further analysis ends with the
LLC analyzer. The `ForwardPacket()` method can be used to pass data to another
packet analyzer. The method takes a pointer to the beginning of the data to
process (usually the start of the payload in the current context), the length of
the data to process, a pointer to the `Packet` object and an identifier. The
identifier would be used to lookup the next analyzer based on which other
analyzers were previously associated with LLC as a parent analyzer in a call to
`PacketAnalyzer::register_packet_analyzer`.  If there is no
previously-registered analyzer that matches the identifier, it will fall back
to the `default_analyzer` if available.

In case a packet analyzer requires initialization, e.g., reading additional
configuration values from script-land, this can be implemented by overriding
the `Initialize()` method. When overriding this method, always make sure to
call the base-class version to ensure proper initialization.

With the addition of the transport-layer analyzer to the packet analysis framework,
it's now possible to register for ports as the identifier. This is natural, given
that a port number is just another numeric identifier for moving from one
protocol to another. Packet analyzers should call
`PacketAnalyzer::register_for_port` or `PacketAnalyzer::register_for_ports`
to ensure that the ports are also stored in the global `Analyzer::ports` table for
use with BPF filters.

The packet analysis framework also provides a `register_protocol_detection`
method that is used to register a packet analyzer to use protocol detection
instead of using a numeric identifier. Analyzers can use this method and then
override `Analyzer::DetectProtocol` to search the packet data for byte strings
or other markers to detect whether a protocol exists in the data. This is similar
to how DPD works for non-packet analyzers, but is not limited to pattern matching.

> **note**
> When writing your own packet analyzer, take a look into the existing code to
> identify idiomatic ways to handle tasks like looking up configuration values.


---

## 来源与格式说明

- 标题：Packet Analysis；发布者：The Zeek Project。
- 原文：[frameworks/packet-analysis.rst](../../上游原文/frameworks/packet-analysis.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/frameworks/packet-analysis.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`b486761e213f4df10bf06643734242bf292ecebf1787aaa9598a8edbd42b5e3a`。
