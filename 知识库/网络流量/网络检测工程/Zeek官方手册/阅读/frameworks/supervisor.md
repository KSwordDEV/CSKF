# Supervisor Framework

The Supervisor framework enables an entirely new mode for Zeek, one that
supervises a set of Zeek processes that are meant to be persistent.  A
Supervisor automatically revives any process that dies or exits prematurely
and also arranges for an ordered shutdown of the entire process tree upon
its own termination.  This Supervisor mode for Zeek provides the basic
foundation for process configuration/management that could be used to
deploy a Zeek cluster similar to what ZeekControl does, but is also simpler
to integrate as a standard system service.

## Simple Example

A simple example of using the Supervisor to monitor one Zeek process
sniffing packets from an interface looks like the following:

```console
$ zeek -j simple-supervisor.zeek
```

simple-supervisor.zeek

[supervisor/simple-supervisor.zeek](../../上游原文/frameworks/supervisor/simple-supervisor.zeek)

```zeek
event zeek_init()
	{
	if ( Supervisor::is_supervisor() )
		{
		local sn = Supervisor::NodeConfig($name="foo", $interface="en0");
		local res = Supervisor::create(sn);

		if ( res == "" )
			print "supervisor created a new node";
		else
			print "supervisor failed to create node", res;
		}
	else
		print fmt("supervised node '%s' zeek_init()", Supervisor::node()$name);
	}

event zeek_done()
	{
	if ( Supervisor::is_supervised() )
		print fmt("supervised node '%s' zeek_done()", Supervisor::node()$name);
	else
		print "supervisor zeek_done()";
	}

```

The command-line argument of `-j` toggles Zeek to run in "Supervisor mode" to
allow for creation and management of child processes.  If you're going to test
this locally, be sure to change `en0` to a real interface name you can sniff.

Notice that the `simple-supervisor.zeek` script is loaded and executed by
both the main Supervisor process and also the child Zeek process that it spawns
via `Supervisor::create` with `Supervisor::is_supervisor`
or `Supervisor::is_supervised` being able to distinguish the
Supervisor process from the supervised child process, respectively.
You can also distinguish between multiple supervised child processes by
inspecting the contents of `Supervisor::node` (e.g. comparing node
names).

If you happened to be running this locally on an interface with checksum
offloading and want Zeek to ignore checksums, instead simply run with the
`-C` command-line argument like:

```console
$ zeek -j -C simple-supervisor.zeek
```

Most command-line arguments to Zeek are automatically inherited by any
supervised child processes that get created.  The notable ones that are *not*
inherited are the options to read pcap files and live interfaces, `-r` and
`-i`, respectively.

For node-specific configuration options, see `Supervisor::NodeConfig`
which gets passed as argument to `Supervisor::create`.

## Supervised Cluster Example

To run a full Zeek cluster similar to what you may already know, try the
following script:

```console
$ zeek -j cluster-supervisor.zeek
```

cluster-supervisor.zeek

[supervisor/cluster-supervisor.zeek](../../上游原文/frameworks/supervisor/cluster-supervisor.zeek)

```zeek
event zeek_init()
	{
	if ( ! Supervisor::is_supervisor() )
		return;

	Broker::listen("127.0.0.1", 9999/tcp);

	local cluster: table[string] of Supervisor::ClusterEndpoint;
	cluster["manager"] = [$role=Supervisor::MANAGER, $host=127.0.0.1, $p=10000/tcp];
	cluster["logger"] = [$role=Supervisor::LOGGER, $host=127.0.0.1, $p=10001/tcp];
	cluster["proxy"] = [$role=Supervisor::PROXY, $host=127.0.0.1, $p=10002/tcp];
	cluster["worker"] = [$role=Supervisor::WORKER, $host=127.0.0.1, $p=10003/tcp, $interface="en0"];

	for ( n, ep in cluster )
		{
		local sn = Supervisor::NodeConfig($name=n);
		sn$cluster = cluster;
		sn$directory = n;

		if ( ep?$interface )
			sn$interface = ep$interface;

		local res = Supervisor::create(sn);

		if ( res != "" )
			print fmt("supervisor failed to create node '%s': %s", n, res);
		}
	}

```

This script now spawns four nodes: a cluster manager, logger, worker, and
proxy.  It also configures each node to use a separate working directory
corresponding to the node's name within the current working directory of the
Supervisor process.  Any stdout/stderr output of the nodes is automatically
redirected through the Supervisor process and prefixes with relevant
information, like the node name that the output came from.

The Supervisor process also listens on a port of its own for further
instructions from other external/remote processes via
`Broker::listen`.  For example, you could use this other script to
tell the Supervisor to restart all processes, perhaps to re-load Zeek scripts
you've changed in the meantime:

```console
$ zeek supervisor-control.zeek
```

supervisor-control.zeek

[supervisor/supervisor-control.zeek](../../上游原文/frameworks/supervisor/supervisor-control.zeek)

```zeek
event zeek_init()
	{
	Broker::peer("127.0.0.1", 9999/tcp, 1sec);
	}

event Broker::peer_added(endpoint: Broker::EndpointInfo, msg: string)
	{
	Broker::publish(SupervisorControl::topic_prefix, SupervisorControl::restart_request, "", "");
	}

event SupervisorControl::restart_response(reqid: string, result: bool)
	{
	print fmt("got result of supervisor restart request: %s", result);
	terminate();
	}

```

Any Supervisor instruction you can perform via an API call in a local script
can also be triggered via an associated external event.

For further details, consult the `Supervisor` API at
[/scripts/base/frameworks/supervisor/api.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/base/frameworks/supervisor/api.zeek.rst) and
`SupervisorControl` API (for remote management) at
[/scripts/base/frameworks/supervisor/control.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/base/frameworks/supervisor/control.zeek.rst).

## Internal Architecture

The following details aren't necessarily important for most users, but instead
aim to give developers a high-level overview of how the process supervision
framework is implemented.  The process tree in "supervisor" mode looks like:

![上游原图](../../上游原文/frameworks/supervisor/zeek-supervisor-architecture.png)

The top-level "Supervisor" process does not directly manage any of the
supervised nodes that are created.  Instead, it spawns in intermediate process,
called "Stem", to manage the lifetime of supervised nodes.  This is done for
two reasons:

1. Avoids the need to `exec()` the supervised processes which requires
   executing whatever version of the `zeek` binary happens to exist on
   the filesystem at the time of call and it may have changed in the meantime.
   This can help avoid potential incompatibility or race-condition pitfalls
   associated with system maintenance/upgrades.  The one situation that does
   still require an `exec()` is if the Stem process dies prematurely, but
   that is expected to be a rare scenario.
2. Zeek run-time operation generally taints global state, so creating an early
   `fork()` for use as the Stem process provides a pure baseline image to use
   for supervised processes.

Ultimately, there are two tiers of process supervision happening: the
Supervisor will revive the Stem process if needed and the Stem process will
revive any of its children when needed.

Also, either the Stem or any of its supervised children processes will
automatically detect if they are orphaned from their parent process and
self-terminate.  The Stem checks for orphaning simply by waking up every second
from its `poll()` loop to look if its parent PID changed.  A supervised node
checks for orphaning similarly, but instead does so from a recurring `Timer`.
Other than the orphaning-check and how it establishes the desired
configuration from a combination of inheriting command-line arguments and
inspecting Supervisor-specific options, a supervised node does not operate
differently at run-time from a traditional Zeek process.

## Node Revival

The Supervisor framework assumes that supervised nodes run until something asks
the Supervisor to stop them. When a supervised node exits unexpectedly, the Stem
attempts to revive it during its periodic polling routine. This revival
procedure implements exponential delay, as follows: starting from a delay of one
second, the Stem revives the node up to 3 times. At that point, it doubles the
revival delay, and again tries up to 3 times. This continues indefinitely: the
Stem never gives up on a node, while the revival delay keeps growing. Once a
supervised node has remained up for at least 30 seconds, the revival state
clears and will start from scratch as just described, should the node exit
again. The Supervisor codebase currently hard-wires these thresholds and delays.


---

## 来源与格式说明

- 标题：Supervisor Framework；发布者：The Zeek Project。
- 原文：[frameworks/supervisor.rst](../../上游原文/frameworks/supervisor.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/frameworks/supervisor.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`142996c5775352a02f7ba5396351710063fdb04956a4de81b11344f87a788230`。
