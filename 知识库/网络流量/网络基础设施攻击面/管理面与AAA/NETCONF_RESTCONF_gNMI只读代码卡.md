# NETCONF/RESTCONF/gNMI 只读查询代码卡（R-DEEP-104）

范围：按 RFC 6241/6242、RFC 7950、RFC 8040 与 openconfig/gnmi 的 `gnmi.proto` 核对网络设备管理面的三种只读查询方式——NETCONF 的 get-config、RESTCONF 的 GET 与 gNMI 的 GetRequest，并给出一个只发送 RESTCONF GET 的 Python 标准库脚本，显式处理 401/403 鉴权失败分支。本卡只读运行，不发送 edit-config、RESTCONF 写方法或 gNMI Set，不接触真实设备，示例命名空间与数据树均为自造占位。

语言/运行时：Python 3.11+（仅标准库） ｜ 平台与架构：跨平台（Linux/Windows/macOS） ｜ 依赖与版本：Python 3.11+ 标准库；gNMI 侧仅静态对照 `gnmi.proto`（gNMI service 标注 0.10.0） ｜ 前提与权限：已获授权的网络设备管理面只读账号；可访问设备 RESTCONF 的 HTTPS 端口；不执行任何配置写入 ｜ 动作：拼装 YANG 模型片段、NETCONF get-config、RESTCONF GET 与 gNMI GetRequest，发出 RESTCONF 只读请求并按 401/403/404 与传输错误分支返回 ｜ 占位符：`<DEVICE_HOST>`、`<RESTCONF_PORT>`、`<USER>`、`<PASS>`、`<INTERFACE>` ｜ 证据状态：文档核对

## 机制与材料拆解

### 机制 1：NETCONF 的 XML RPC、四层模型与 SSH 分帧

- [RFC 6241](上游原文/文档/RFC6241.html) 第 1.2 节把 NETCONF 分为内容、操作、消息、安全传输四层，并定义会话是客户端与网络设备之间的逻辑连接；第 2.1 节要求连接是有状态、长连接、可靠有序。
- 第 4.1 节原文：“The `<rpc>` element has a mandatory attribute "message-id", which is a string chosen by the sender of the RPC that will commonly encode a monotonically increasing integer.” 第 7.1 节说明 get-config 的 `source` 参数取 running 等配置数据存储，省略 `filter` 会返回全部配置，成功返回 rpc-reply 内的数据，失败返回 rpc-error。
- [RFC 6242](上游原文/文档/RFC6242.html) 第 3 节要求 NETCONF 作为 SSH 子系统 `netconf` 运行，并写明：“NETCONF servers MUST default to providing access to the "netconf" SSH subsystem only when the SSH session is established using the IANA-assigned TCP port 830.”
- 第 4.1 节规定 hello 之后必须以字符序列 `]]>]]>` 结束；若双方都声明 `:base:1.1`，后续改用分块分帧。阅读设备响应时必须按协商结果解析，不能把 1.1 会话当作旧结束符切分。
- 相邻入口：[管理端口开放探测](../命令卡/管理端口开放探测.md)；[管理面 HTTP 响应与标题检查](../命令卡/管理面HTTP响应与标题检查.md)。

### 机制 2：YANG 模型与子树过滤

- [RFC 7950](上游原文/文档/RFC7950.html) 定义 YANG 1.1 的数据建模语法；RESTCONF 与 NETCONF 的数据资源由 `module`、`container`、`list`、`leaf`、`key`、`default` 等语句描述。
- 本卡脚本内嵌 `example-interfaces` 片段：命名空间 `urn:example:params:xml:ns:yang:example-interfaces`，列表 `interface` 以 `name` 为键、叶 `enabled` 为布尔值；它与任何厂商真实模型无关，只用于说明路径、键值与命名空间前缀的对应关系。
- RFC 6241 第 6.2 节列出子树过滤的五类组件：命名空间选择、属性匹配、包含节点、选择节点、内容匹配节点。脚本在 get-config 过滤器里用命名空间和 `name` 内容匹配节点限定单个接口。

### 机制 3：RESTCONF 的 HTTPS、资源路径与错误分支

- [RFC 8040](上游原文/文档/RFC8040.html) 第 3.1 节要求客户端先访问 `/.well-known/host-meta` 发现 `restconf` 根资源，再以该前缀拼后续路径；第 3.5 节规定数据资源通过 `{+restconf}/data` 访问。
- 第 2.1 节原文：“RESTCONF requires that the transport-layer protocol provide both data integrity and confidentiality. A RESTCONF server MUST support the Transport Layer Security (TLS) protocol ... The RESTCONF protocol MUST NOT be used over HTTP without using the TLS protocol.”
- 第 4.3 节规定 GET 用于读取资源，若用户无读取权限应返回 `401 Unauthorized` 与 `access-denied` 错误标签，也可返回 `404 Not Found`；因此脚本把 401/403 明确归为鉴权/授权失败，把 404 归为资源或模型路径不存在。
- 媒体类型使用 `application/yang-data+json`；响应若返回 XML 或其他类型，脚本按 `Content-Type` 不匹配处理，避免误把 HTML 登录页当作 YANG 数据解析。

### 机制 4：gNMI 与版本协商

- [gnmi.proto](上游原文/gnmi/proto/gnmi/gnmi.proto) 定义 `service gNMI` 的四个 RPC：`Capabilities`、`Get`、`Set`、`Subscribe`；`GetRequest` 包含重复的 `Path path`、`DataType type` 与 `Encoding encoding`，`Path` 使用 `PathElem`（`name` 与 `key` 映射）。
- 该固定提交中 `option (gnmi_service) = "0.10.0"`；`CapabilityResponse` 含 `string gNMI_version` 字段。批次条目写的 gNMI 0.9/1.0 兼容性，写卡时应以设备 Capabilities 响应的 `gNMI_version` 与 `supported_models` 为准，不能仅凭端口猜测。
- `Encoding` 枚举支持 `JSON`、`BYTES`、`PROTO`、`ASCII`、`JSON_IETF`；脚本用 JSON 视图展示 `GetRequest` 的路径与 `JSON_IETF` 编码，不实际发起 gRPC 连接，避免引入第三方 gRPC 依赖。

### 机制 5：脚本结构与只读边界

- 第 1/3 段定义 `Target`、YANG 片段以及 NETCONF/RESTCONF/gNMI 三种只读请求的构造；NETCONF 请求固定使用 get-config，不包含 edit-config、commit 或 kill-session。
- 第 2/3 段只向 RESTCONF 发送一次 HTTPS GET，保留 TLS 证书校验，不关闭 `ssl` 验证；401/403/404、Content-Type 不匹配、连接拒绝与超时分别返回结构化结果。
- 第 3/3 段先打印请求计划，再执行一次 RESTCONF GET；成功与失败用退出码区分，便于在授权靶场或自备设备上静态核对后按需选用。
- 与 [TACACS 与 RADIUS 机制及配置拆解](TACACS与RADIUS机制及配置拆解.md) 区分：本卡关注配置查询协议与请求分支，后者关注 AAA 报文与认证服务器配置。

## 代码卡

### 1. 模型片段与只读请求构造

下面的代码定义脚本的输入对象、YANG 模型片段与三种协议的只读请求构造。

```python
# netconf_restconf_gnmi_readonly.py 第 1/3 段：YANG 模型片段与只读请求构造
"""只读展示 NETCONF/RESTCONF/gNMI 请求形态；不发送任何配置写入。"""
from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

# 自造 YANG 1.1 片段：命名空间与节点名仅用于路径说明，不来自任何厂商模型。
YANG_FRAGMENT = """module example-interfaces {
  yang-version 1.1;
  namespace "urn:example:params:xml:ns:yang:example-interfaces";
  prefix exif;

  container interfaces {
    list interface {
      key "name";
      leaf name { type string; }
      leaf enabled { type boolean; default "true"; }
    }
  }
}"""


@dataclass(frozen=True)
class Target:
    """目标设备连接参数；口令仅保存在内存中，不写入文件。"""
    host: str
    user: str
    password: str
    restconf_port: int = 443
    netconf_port: int = 830


def build_netconf_get_config(iface: str, message_id: str = "101") -> str:
    """构造 RFC 6241 7.1 的只读 get-config，过滤器用子树匹配指定接口。"""
    # message-id 在单个会话内单调递增；这里固定 101 仅作静态示例。
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rpc message-id="{message_id}" xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <get-config>
    <source><running/></source>
    <filter type="subtree">
      <interfaces xmlns="urn:example:params:xml:ns:yang:example-interfaces">
        <interface>
          <name>{iface}</name>
        </interface>
      </interfaces>
    </filter>
  </get-config>
</rpc>"""


def build_restconf_request(target: Target, iface: str) -> tuple[str, dict[str, str]]:
    """构造 RFC 8040 3.5 的数据资源 URL 与 Basic 认证请求头。"""
    # 路径前缀固定为 /restconf/data，键值直接拼在列表名后用等号连接。
    url = (f"https://{target.host}:{target.restconf_port}/restconf/data/"
           f"example-interfaces:interfaces/interface={iface}")
    raw = f"{target.user}:{target.password}".encode("utf-8")
    headers = {
        "Accept": "application/yang-data+json",
        "Authorization": "Basic " + base64.b64encode(raw).decode("ascii"),
    }
    return url, headers


def build_gnmi_get_request(iface: str) -> dict:
    """以 JSON 视图表示 gnmi.proto 的 GetRequest，不发起 gRPC 调用。"""
    # PathElem 的 key 映射对应 YANG list 的键；JSON_IETF 对应 RFC 7951 编码。
    return {
        "path": [{
            "elem": [
                {"name": "interfaces"},
                {"name": "interface", "key": {"name": iface}},
            ],
        }],
        "encoding": "JSON_IETF",
        "type": "ALL",
    }
```

条件：仅在授权的隔离靶场或自备网络设备上使用；脚本只读，不调用 `Set`、不提交配置。
检测/噪声：NETCONF 会话按 `netconf` SSH 子系统与 830/tcp 观测，RESTCONF 请求日志按 `GET /restconf/data/...` 与 401/403 观测；自动化监控也会产生同类只读查询。

### 2. RESTCONF 只读 GET 与鉴权失败分支

下面的代码发出一次只读 GET，并把 401/403、404、Content-Type 异常与网络错误分开返回。

```python
# netconf_restconf_gnmi_readonly.py 第 2/3 段：RESTCONF 只读 GET 与鉴权失败分支

def send_restconf_get(target: Target, iface: str, timeout: float = 10.0) -> dict:
    """发送一次只读 GET；鉴权失败与传输失败返回可判断的结构化结果。"""
    url, headers = build_restconf_request(target, iface)
    # urllib 默认使用系统信任库校验证书；不要通过关闭 TLS 校验绕过错误。
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            # 只读取前 64 KiB，避免异常大响应占满内存。
            body = response.read(65536)
            content_type = response.headers.get("Content-Type", "")
            if "json" not in content_type.lower():
                return {"ok": False, "status": response.status,
                        "error": f"unexpected Content-Type: {content_type}"}
            return {"ok": True, "status": response.status,
                    "data": json.loads(body.decode("utf-8"))}
    except urllib.error.HTTPError as exc:
        # 401/403 是 RFC 8040 4.3 读取被拒的典型信号，区分于资源不存在。
        if exc.code in (401, 403):
            return {"ok": False, "status": exc.code,
                    "error": "authentication-or-authorization-denied"}
        if exc.code == 404:
            return {"ok": False, "status": 404,
                    "error": "resource-or-model-not-found"}
        return {"ok": False, "status": exc.code, "error": str(exc.reason)}
    except urllib.error.URLError as exc:
        # 连接拒绝、DNS 失败或证书校验失败都归入传输层错误。
        return {"ok": False, "status": None,
                "error": f"transport-error: {exc.reason}"}
    except (TimeoutError, json.JSONDecodeError) as exc:
        # 超时或响应体不是合法 JSON 时保留异常类型，便于定位设备行为。
        return {"ok": False, "status": None,
                "error": f"{type(exc).__name__}: {exc}"}


def explain_auth_failure(result: dict) -> str:
    """把返回分支翻译成只读核对提示，避免把 403 误判成设备离线。"""
    status = result.get("status")
    if status in (401, 403):
        return ("鉴权失败：核对用户权限、设备是否禁用 Basic 认证，"
                "以及是否要求 HTTPS 客户端证书或令牌")
    if status == 404:
        return "资源不存在：核对接口键值、命名空间前缀与 RESTCONF 根路径"
    if status is None:
        return "传输层失败：核对主机端口、TLS 证书与网络可达性"
    if not result.get("ok"):
        return "服务器返回其他错误：查看状态码与响应头，不重试写操作"
    return "只读请求已成功返回"
```

条件：仅对授权设备执行；请求只包含 GET 与读取头，不发送 PATCH/POST/PUT/DELETE。
检测/噪声：设备 HTTP 访问日志中的 401/403/404 可能是口令错误、权限不足或路径写错；正常监控探活也会周期访问同一路径。

### 3. 请求计划输出与命令行入口

下面的代码打印三种只读请求，并按结果返回退出码，便于在授权靶场逐条核对。

```python
# netconf_restconf_gnmi_readonly.py 第 3/3 段：请求计划输出与命令行入口

def print_readonly_plan(target: Target, iface: str) -> None:
    """打印 YANG 片段与三种只读请求，不改变设备状态。"""
    print("== YANG model fragment ==")
    print(YANG_FRAGMENT)
    print("== NETCONF get-config ==")
    print(build_netconf_get_config(iface))
    print("== RESTCONF GET ==")
    url, _ = build_restconf_request(target, iface)
    print(f"GET {url}")
    print("== gNMI GetRequest (JSON view) ==")
    print(json.dumps(build_gnmi_get_request(iface),
                     ensure_ascii=False, indent=2))


def parse_cli(argv: list[str]) -> tuple[Target, str]:
    """解析 主机 端口 用户 口令 接口名 五个位置参数。"""
    if len(argv) != 6:
        raise ValueError(
            "usage: netconf_restconf_gnmi_readonly.py "
            "<DEVICE_HOST> <RESTCONF_PORT> <USER> <PASS> <INTERFACE>")
    host, port, user, password, iface = argv[1:]
    # 端口必须是十进制整数，避免把非数字字符串传给 HTTPSConnection。
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ValueError("RESTCONF_PORT 必须是 1-65535 的十进制端口")
    return Target(host, user, password, restconf_port=int(port)), iface


def main(argv: list[str]) -> int:
    """先输出请求计划，再执行一次 RESTCONF 只读 GET 并返回状态码。"""
    try:
        target, iface = parse_cli(argv)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print_readonly_plan(target, iface)
    result = send_restconf_get(target, iface)
    print("== RESTCONF result ==")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(explain_auth_failure(result))
    # 成功返回 0；鉴权、资源或传输失败返回 1；参数错误返回 2。
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```

条件：仅在已授权且可复核的设备上运行；口令经命令行传入会留在当前进程参数列表中，测试后清理终端记录。
检测/噪声：脚本成功时应对应设备上的只读查询审计记录；若使用低权限账号，401/403 属于预期失败分支。

校验：将三段代码按序保存为 `netconf_restconf_gnmi_readonly.py` 后运行 `python -m py_compile netconf_restconf_gnmi_readonly.py`。

## 预期行为与失败分支

- 正常只读：输出 YANG 片段、NETCONF get-config、RESTCONF GET URL 与 gNMI GetRequest JSON 视图；RESTCONF 返回 200 且 `Content-Type` 为 JSON 时打印数据与“只读请求已成功返回”，退出码 `0`。
- 鉴权失败：RESTCONF 返回 401 或 403 时返回 `authentication-or-authorization-denied`，提示检查用户权限、Basic 认证是否被禁用或是否需要客户端证书，退出码 `1`；不重试、不改用写方法。
- 资源/模型不存在：返回 404 时提示核对接口键值、命名空间前缀与 RESTCONF 根路径，退出码 `1`；若设备返回 HTML 登录页或其他非 JSON 类型，按 `unexpected Content-Type` 处理。
- 传输失败：DNS 失败、连接拒绝、TLS 证书校验失败或超时返回 `transport-error` 或异常类型，退出码 `1`；参数不是 5 个或端口越界时退出码 `2`。
- NETCONF/gNMI 仅生成请求文本，不执行发送；若人工复制请求到设备，认证失败或能力不支持时应以设备日志与 Capabilities 响应为准，不修改脚本绕过校验。

## 对应检测观测

- NETCONF：SSH 登录日志中的 `netconf` 子系统、非 830 端口上的 netconf 会话、用户名与源 IP、会话建立后的 hello 能力与失败断开；配置差异应为空，若出现候选配置或提交日志则超出只读范围。
- RESTCONF：HTTPS 访问日志中的 `GET /restconf/data/...`、状态码 200/401/403/404、`Accept: application/yang-data+json`、`Content-Type` 异常、TLS 握手失败；注意日志中不要记录 `Authorization` 头原文。
- gNMI：gRPC/HTTP2 长连接上的 `/gnmi.gNMI/Get`、`/gnmi.gNMI/Capabilities` 方法、TLS 证书主体、`gNMI_version` 与 `supported_models`；端口按设备配置核对，不写死默认值。
- 鉴权失败核对：区分 401（凭据/认证方式不匹配）与 403（已认证但无读取权限）；404 可能表示 RESTCONF 未启用、根路径不同或接口键值不存在，写卡时以设备日志复核。
- 误报边界：网络监控、配置备份与自动化巡检也会周期性执行同类只读请求；同一账号在多个管理源出现 GET 不必然异常。设备关闭 RESTCONF 时返回 404/501 属正常配置状态。
- 关联观测：端口暴露见 [管理端口开放探测](../命令卡/管理端口开放探测.md)，管理面日志字段见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 与 [边界设备与虚拟化管理面](../../../网络流量/防守检查命令卡/边界设备与虚拟化管理面.md)。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 清理与回滚

- 脚本不修改设备配置，无需设备侧回滚；若人工复用请求文本时误用了 edit-config、PATCH、POST 或 Set，应立即停止并按设备配置备份恢复，核对配置差异日志。
- 测试结束后删除本地生成的请求输出、终端记录与临时脚本副本；确认命令行历史中没有保留 `<PASS>` 实值。
- 若在自备设备上临时创建了只读测试账号或 ACL，测试结束按资产变更流程回收账号与临时放行规则，并复核管理面审计日志。
- 重复执行不会累积设备状态；每次运行只发送一次 RESTCONF GET，失败分支不重试。

## 来源与许可

- 来源：openconfig/gnmi（https://github.com/openconfig/gnmi），固定提交 `a4e40e60426e5b30ce29fd8115809d2dbe47584f`，许可 Apache License 2.0（[上游原文/gnmi/LICENSE](上游原文/gnmi/LICENSE)）；IETF RFC 6241/6242/7950/8040（https://www.rfc-editor.org/），许可见 RFC 文档版权条款。
- 取得时间：2026-12-24；见 [上游原文清单](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：仅作管理面只读查询的静态核对与授权靶场验证；不连接真实生产设备，不写配置，不复制任何真实地址、凭据或厂商模型文件。
- 证据状态：文档核对（脚本与字段对照已归档 RFC 与固定提交源码核对，未在本机连接设备运行）。
