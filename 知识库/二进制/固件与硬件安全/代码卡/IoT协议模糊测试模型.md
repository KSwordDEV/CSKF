# IoT 协议模糊测试模型：CoAP / MQTT / ONVIF（R-DEEP-016）

语言/运行时：Python 3.9+（boofuzz 0.3.x API）｜ 平台与架构：Linux x86-64 隔离靶场 ｜ 依赖与版本：boofuzz v0.3.0、Python 标准库；AFLNet 固定提交 `96032f86`、FirmAFL 固定提交 `19273af5`（仅静态摘录）｜ 前提与权限：仅对自有虚拟镜像或授权隔离实验台中的 CoAP/MQTT/ONVIF 服务操作；已建立只读基镜像与 qcow2 覆盖层，端口仅主机可达 ｜ 动作：以 boofuzz 报文模型按协议发送限次变异帧，用连接重置与进程监视器摘要作崩溃判据，并保留 AFLNet/FirmAFL 的状态反馈与增强进程仿真边界 ｜ 占位符：`<TARGET_HOST>`、`<TARGET_PORT>`、`<MAX_CASES>`、`<WORK_DIR>`、`<USER>`、`<PASS>`、`<BASE_QCOW2>`、`<OVERLAY_QCOW2>` ｜ 证据状态：静态摘录

## 1. 范围与机制材料拆解

本卡扩展 [嵌入式串口与 TCP 协议模糊测试扩展](嵌入式协议fuzz扩展.md)（R-DEEP-004）与 [嵌入式 TCP 协议模糊测试](嵌入式fuzz.md)（R-HW-14），面向 CoAP（UDP 二进制头）、MQTT（TCP 定长头 + 剩余长度）、ONVIF（HTTP POST SOAP XML）三类 IoT 协议，并衔接 R-OT-10 的工控协议 fuzz 实验台。上游归档见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

- boofuzz 0.3.2 核对：上游 GitHub 标签与 PyPI 版本从 `v0.3.0` 直接跳到 `v0.4.0`，不存在 `0.3.2` 发行版；本卡按已归档的 [sessions.py](上游原文/boofuzz-v0.3.0/boofuzz/sessions.py) 第 416–435 行 `Session(index_end=...)`、`crash_threshold_request=12`、`crash_threshold_element=3` 与第 942–974 行 `_check_crash` 设计限次与崩溃判据；[callback_monitor.py](上游原文/boofuzz-v0.3.0/boofuzz/monitors/callback_monitor.py) 第 42–56 行把 `BoofuzzTargetConnectionReset`/`BoofuzzTargetConnectionFailedError` 记为 `log_fail`，把 `BoofuzzTargetConnectionAborted` 记为 `log_info`。因此无进程监视器时，连接重置只是间接判据，不能区分服务崩溃、看门狗复位与主动保护性断连。
- boofuzz 报文模型原语见上游 v0.3.0 的 `boofuzz/__init__.py`（未复制原文，写卡时按部署版本核对）：`s_initialize`（217 行）、`s_block_start`/`s_block_end`（351/372 行）、`s_size`（483 行）、`s_checksum`（382 行）、`s_byte`（819 行）、`s_word`（889 行）、`s_string`（708 行）、`s_static`（681 行）。
- AFLNet：[aflnet.h](上游原文/AFLNet/aflnet.h) 定义 `region_t`/`message_t`/`state_info_t` 与 `extract_response_codes_*` 接口，[aflnet.c](上游原文/AFLNet/aflnet.c) 第 2165–2204 行 `extract_response_codes_mqtt()` 以响应首字节 `0x20`（CONNACK）、`0x90`（SUBACK）、`0xD0`（PINGRESP）等映射协议状态；[afl-fuzz.c](上游原文/AFLNet/afl-fuzz.c) 第 9052、9076 行提供 `-P MQTT` 与 `-P HTTP` 分支。ONVIF 的 SOAP 调用承载于 HTTP，可复用 `-P HTTP` 的状态码反馈；上游未内置 CoAP 专用提取器，需自行按 CoAP 响应码扩展（本卡不提供未核对的扩展实现）。
- FirmAFL：[README.md](上游原文/FirmAFL/README.md) 说明 augmented process emulation 结合系统态兼容性与用户态吞吐；[FirmAFL_setup.py](上游原文/FirmAFL/FirmAFL_setup.py) 组装系统态/用户态 QEMU、镜像与内核；[start.py](上游原文/FirmAFL/FirmAFL_config/start.py) 固定 `time.sleep(80)` 后执行 `test.py` 与 `user.sh`；[user.sh](上游原文/FirmAFL/FirmAFL_config/user.sh) 使用 `./afl-fuzz -m none -t 800000+ -Q -i ./inputs -o ./outputs -x keywords` 在 chroot 内运行目标。其超时与内存上限仅供隔离实验台对照，实际值写卡时核对。
- 隔离与证据边界：虚拟镜像只接仅主机/隔离 VLAN，示例地址仅用 `127.0.0.1`、`192.168.<LAN>.0/24` 或 `192.0.2.0/24`；每次运行前用 `qemu-img create -b <BASE_QCOW2> -f qcow2 <OVERLAY_QCOW2>` 建立覆盖层，崩溃或限次结束后丢弃覆盖层完成回滚；本卡未运行 boofuzz/AFLNet/FirmAFL，未采集任何崩溃输出。

## 2. 代码卡：三协议受限报文模型与崩溃判据

### 2.1 `iot_proto_fuzz.py 第 1/3 段：参数校验、隔离前提与会话构造`

解析命令参数并限制目标地址与限次上限，在导入 boofuzz 前拦截无效配置，再构造 `Target`/`Session` 与超时连接；`--dry-run` 只校验导入和模型，不建立网络连接。

```python
# iot_proto_fuzz.py 第 1/3 段：参数校验、隔离前提与会话构造
"""授权隔离实验台的 CoAP/MQTT/ONVIF 受限 fuzz 脚本（boofuzz 0.3.x API）。

输入：协议名、目标主机与端口、最大用例数、工作目录、可选 --dry-run。
输出：<WORK_DIR>/boofuzz-results/ 下的结果库与 stdout 状态行。
失败：参数错误 exit 1，依赖缺失 exit 3，运行/连接错误 exit 2。
"""
import argparse
import ipaddress
import os
import sys

ALLOWED_PROTOCOLS = ("coap", "mqtt", "onvif")
DEFAULT_PORTS = {"coap": 5683, "mqtt": 1883, "onvif": 80}
MAX_CASES_CAP = 500  # 硬上限，防止误配导致长时间或大量发帧


def build_parser():
    """构造命令行参数；目标地址不设默认值，必须由调用方显式给出。"""
    p = argparse.ArgumentParser(description="Isolated IoT protocol fuzz model")
    p.add_argument("--protocol", choices=ALLOWED_PROTOCOLS, required=True,
                   help="Target protocol: coap, mqtt or onvif")
    p.add_argument("--target-host", default=os.environ.get("CSKF_TARGET_HOST", ""),
                   help="Loopback or private lab address, e.g. <TARGET_HOST>")
    p.add_argument("--target-port", type=int, default=None,
                   help="Target port 1..65535 (default per protocol)")
    p.add_argument("--max-cases", type=int, default=int(os.environ.get("CSKF_MAX_CASES", "20")),
                   help="Hard cap on generated test cases (index_end)")
    p.add_argument("--timeout", type=float,
                   default=float(os.environ.get("CSKF_TIMEOUT", "1.0")),
                   help="Per-send/recv timeout in seconds")
    p.add_argument("--work-dir", default=os.environ.get("CSKF_WORK_DIR", "./fuzz-work"),
                   help="Writable directory for boofuzz results")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate imports and protocol model without connecting")
    return p


def validate(args):
    """拒绝公网地址、非法端口与超限用例数，确保只在隔离实验台运行。"""
    try:
        addr = ipaddress.ip_address(args.target_host)
    except ValueError:
        print("ERROR: --target-host must be a literal IP address", file=sys.stderr)
        return False
    if not (addr.is_loopback or addr.is_private):
        print("ERROR: only loopback/private lab addresses are allowed", file=sys.stderr)
        return False
    if args.max_cases < 1 or args.max_cases > MAX_CASES_CAP:
        print("ERROR: --max-cases must be in 1..%d" % MAX_CASES_CAP, file=sys.stderr)
        return False
    if args.timeout <= 0 or args.timeout > 10:
        print("ERROR: --timeout must be in (0, 10] seconds", file=sys.stderr)
        return False
    if args.target_port is None:
        args.target_port = DEFAULT_PORTS[args.protocol]
    elif not (1 <= args.target_port <= 65535):
        print("ERROR: --target-port out of range", file=sys.stderr)
        return False
    return True


def make_session(args, boofuzz):
    """按协议选择 TCP 或 UDP 连接，并把 index_end 作为限次硬边界。"""
    conn_mod = boofuzz.connections
    timeout_kwargs = dict(send_timeout=args.timeout, recv_timeout=args.timeout)
    if args.protocol == "coap":
        connection = conn_mod.UDPSocketConnection(args.target_host,
                                                  args.target_port, **timeout_kwargs)
    else:
        connection = conn_mod.TCPSocketConnection(args.target_host,
                                                  args.target_port, **timeout_kwargs)
    # timeout 由连接构造函数透传到 socket 的 SO_SNDTIMEO/SO_RCVTIMEO
    target = boofuzz.Target(connection=connection)
    # 0.3.x 的结果库固定写到当前工作目录下的 boofuzz-results/run-<timestamp>.db
    os.chdir(args.work_dir)
    # index_end 是 0.3.x 唯一可靠的限次入口；fuzz() 不接受 max_depth
    return boofuzz.Session(target=target, index_end=args.max_cases,
                           crash_threshold_request=12, crash_threshold_element=3,
                           restart_threshold=None)
```
  条件：仅在已授权的隔离虚拟镜像或仅主机网络使用；`--target-host` 必须为回环或私网字面量 IP。
  检测/噪声：会话建立与连接超时可在宿主防火墙/镜像口观察；`Session` 限次不产生崩溃事件，需配合进程监视器区分连接重置与真实崩溃。

### 2.2 `iot_proto_fuzz.py 第 2/3 段：CoAP/MQTT/ONVIF 报文模型`

按协议分别定义固定头与可变异字段，所有示例凭据与端点均为尖括号占位符；`s_size` 与 `s_checksum` 保持长度/校验字段与变异内容同步。

```python
# iot_proto_fuzz.py 第 2/3 段：CoAP/MQTT/ONVIF 报文模型
def define_protocol(args, boofuzz):
    """注册单一协议的 boofuzz 请求模型；每个模型只变异语义明确的字段。"""
    if args.protocol == "coap":
        # CoAP（RFC 7252）：Ver=1、T=CON(0)、TKL=2，Code=0.01 GET，Message ID 可变
        boofuzz.s_initialize("coap_get")
        boofuzz.s_static(b"\x40", name="ver_t_tkl")       # 0b01 00 0010
        boofuzz.s_byte(0x01, name="code_get")             # 0.01 = GET
        boofuzz.s_word(0x0001, endian=">", name="message_id")
        boofuzz.s_static(b"\xaa\xbb", name="token")       # TKL=2 对应 2 字节 token
        boofuzz.s_static(b"\x5b", name="option_uri_path") # 选项 delta=5, len=11
        boofuzz.s_string("/sensor/tmp", size=11, padding=b"\x00",
                         name="uri_path")                 # 示例资源路径，非真实端点
        boofuzz.s_static(b"\xff", name="payload_marker")  # 0xFF 分隔选项与负载
        boofuzz.s_bytes(b"<PAYLOAD>", name="payload")
        return "coap_get"

    if args.protocol == "mqtt":
        # MQTT 3.1.1 CONNECT：固定头 0x10 + 剩余长度 + 可变头 + 有效载荷
        boofuzz.s_initialize("mqtt_connect")
        boofuzz.s_byte(0x10, name="fixed_header_connect")
        # Size 在渲染期按名字解析引用块，故可先写长度字段、后定义目标块
        boofuzz.s_size("remaining_block", length=1, endian="<",
                       fuzzable=False, name="remaining_length")
        boofuzz.s_block_start("remaining_block")
        boofuzz.s_static(b"\x00\x04MQTT", name="protocol_name")  # 长度 4 + "MQTT"
        boofuzz.s_byte(0x04, name="protocol_level")              # 3.1.1
        boofuzz.s_byte(0x02, name="connect_flags")               # clean session
        boofuzz.s_word(60, endian=">", name="keep_alive")        # 60 秒
        boofuzz.s_string("<CLIENT_ID>", size=12, padding=b"\x00",
                         name="client_id")
        boofuzz.s_string("<USER>", size=8, padding=b"\x00", name="username")
        boofuzz.s_string("<PASS>", size=8, padding=b"\x00", name="password")
        boofuzz.s_block_end()
        return "mqtt_connect"

    # ONVIF：HTTP POST + SOAP Envelope，凭据只用占位符，不写真实设备账号
    boofuzz.s_initialize("onvif_get_device_info")
    boofuzz.s_static(b"POST /onvif/device_service HTTP/1.1\r\n", name="request_line")
    boofuzz.s_static(b"Host: <TARGET_HOST>:<TARGET_PORT>\r\n", name="host_header")
    boofuzz.s_static(b"Content-Type: application/soap+xml; charset=utf-8\r\n",
                     name="content_type")
    boofuzz.s_size("soap_block", length=4, output_format="ascii", endian=">",
                   fuzzable=False, name="content_length")
    boofuzz.s_static(b"Connection: close\r\n\r\n", name="header_end")
    boofuzz.s_block_start("soap_block")
    boofuzz.s_string(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope">'
        '<s:Body><GetDeviceInformation xmlns="http://www.onvif.org/ver10/device/wsdl"/>'
        '</s:Body></s:Envelope>',
        name="soap_xml")
    boofuzz.s_block_end()
    return "onvif_get_device_info"
```
  条件：CoAP 走 UDP，MQTT/ONVIF 走 TCP；ONVIF 设备若要求 WS-Security 摘要鉴权，则需按设备 WSDL 增补字段，示例未提供真实凭据。
  检测/噪声：`s_size` 同步失败会产生协议解析错误而非崩溃；ONVIF 每用例新建 HTTP 连接会在服务端留下大量 400/401 访问日志，需按限次上限核对噪声。

### 2.3 `iot_proto_fuzz.py 第 3/3 段：限次执行与退出分支`

调用 `Session.fuzz()` 执行限次变异，并对 boofuzz 缺失、目录不可写与连接错误分别返回退出码；不直接输出崩溃二进制或真实设备信息。

```python
# iot_proto_fuzz.py 第 3/3 段：限次执行与退出分支
def classify_failure(exc):
    """把 OSError 细分为连接类与文件系统类，便于事后核对崩溃判据。"""
    # errno 为 None 时多为连接超时或重置；有 errno 时可能是权限或路径问题
    errno = getattr(exc, "errno", None)
    if errno is None:
        return "connection_or_timeout"
    return "filesystem_errno_%s" % errno


def main(argv=None):
    """入口：先校验参数与依赖，再在 --dry-run 或限次模式下执行。"""
    args = build_parser().parse_args(argv)
    if not validate(args):
        return 1
    os.makedirs(args.work_dir, exist_ok=True)  # 仅写工作目录，不改动基镜像
    try:
        import boofuzz
    except ImportError:
        print("ERROR: boofuzz not installed (expected 0.3.x API)", file=sys.stderr)
        return 3
    try:
        name = define_protocol(args, boofuzz)
        print("PROTOCOL=%s HOST=%s PORT=%d MAX_CASES=%d"
              % (args.protocol, args.target_host, args.target_port, args.max_cases))
        if args.dry_run:
            # 只验证导入与模型，不构造 Session、不发包、不切换工作目录
            print("DRY_RUN_OK blocks=%d" % boofuzz.s_num_mutations())
            return 0
        session = make_session(args, boofuzz)
        session.fuzz()  # 0.3.x 不接受 max_depth；限次由 index_end 控制
        print("FUZZ_DONE protocol=%s first_block=%s" % (args.protocol, name))
        return 0
    except OSError as exc:
        # connection_or_timeout 不等于崩溃；需进程监视器证据才能确认
        print("ERROR: %s: %s" % (classify_failure(exc), exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```
  条件：执行前已为 `<BASE_QCOW2>` 建立 `<OVERLAY_QCOW2>` 并确认端口仅主机可达；`--dry-run` 不发包，可先于覆盖层启动校验模型。
  检测/噪声：`boofuzz-results/requests.db` 记录用例步骤；连接重置由 `CallbackMonitor` 记 `log_fail`，但需进程监视器的 core dump/致死信号证据才能判定崩溃（见 [process_monitor_unix.py](上游原文/boofuzz-v0.3.0/process_monitor_unix.py) 第 10–36 行）。

校验：`python -m py_compile iot_proto_fuzz.py`（依赖 Python 3.9+、boofuzz v0.3.0；隔离校验可加 `python iot_proto_fuzz.py --protocol mqtt --target-host 127.0.0.1 --dry-run`）。

## 3. 预期输出与失败分支

- `--dry-run`：输出 `PROTOCOL=... MAX_CASES=...` 与 `DRY_RUN_OK blocks=<n>`，退出码 0；`s_num_mutations()` 返回当前协议模型的变异总数，不建连接。
- 限次运行完成：输出 `FUZZ_DONE protocol=... first_block=...`，退出码 0；结果库位于 `<WORK_DIR>/boofuzz-results/run-<timestamp>.db`。
- 参数错误（公网地址、非法端口、`--max-cases` 越界、超时越界）：输出 `ERROR: ...`，退出码 1，不导入 boofuzz。
- 依赖缺失：`ERROR: boofuzz not installed`，退出码 3；连接或文件系统错误（如目标未监听、工作目录不可写）：`ERROR: connection_or_timeout: ...` 或 `ERROR: filesystem_errno_<n>: ...`，退出码 2。
- 崩溃判据边界：无进程监视器时，仅凭 TCP RST 或超时不能判定服务崩溃；`BoofuzzTargetConnectionAborted` 记 `log_info` 而非失败，需与看门狗复位和主动断连区分。

## 4. 对应检测观测

- 宿主侧：boofuzz 结果库的 `log_fail` 计数、进程监视器 core dump/致死信号摘要、AFLNet 状态反馈中的响应码序列（`0x20`/`0x90`/`0xD0` 等 MQTT 响应首字节）；FirmAFL 的 `-t 800000+` 超时与 `-m none` 内存上限仅作隔离实验台参数对照。
- 网络侧：仅主机或隔离 VLAN 镜像口上的 CoAP UDP/5683、MQTT TCP/1883、ONVIF TCP/80 连接建立频率与异常报文长度；ONVIF 大量 400/401 属限次 fuzz 的正常噪声。
- 误报边界：授权限次 fuzz 本身会触发服务异常日志、连接重置与看门狗重启；应与未授权来源、非实验时段或非白名单接口区分。
- ATT&CK ID：写卡时核对（本卡只提供报文模型与崩溃判据，不强行映射 technique ID）。

## 5. 清理与回滚

- 每次运行结束后丢弃 `<OVERLAY_QCOW2>`，保留 `<BASE_QCOW2>` 只读；清理 `<WORK_DIR>/boofuzz-results/` 中的临时文件与崩溃样本，不把固件镜像、崩溃二进制或真实凭据提交入库。
- 关闭 `qemu-img`/QEMU 进程并恢复仅主机虚拟交换机的原有端口映射；若使用 FirmAFL 的 chroot 环境，按 [FirmAFL_setup.py](上游原文/FirmAFL/FirmAFL_setup.py) 的拷贝清单逆向删除 `image_<firm_id>/` 临时目录，不动原始固件包。
- 主动探测须另获授权，禁止对第三方设备或生产网段运行本卡脚本。

## 6. 来源与许可

- 来源 1：jtpereyda/boofuzz（<https://github.com/jtpereyda/boofuzz>），库内 [上游原文/boofuzz-v0.3.0/](上游原文/boofuzz-v0.3.0/)；tag `v0.3.0`，提交 `a23b3ddb4cac70476d6b1cbcb3eacf5fe673b8b9`；取得 2026-12-24；许可 GNU GPL v2（[LICENSE.txt](上游原文/boofuzz-v0.3.0/LICENSE.txt)），**独立归档，不并入自写 MIT 内容**。
- 来源 2：aflnet/aflnet（<https://github.com/aflnet/aflnet>），库内 [上游原文/AFLNet/](上游原文/AFLNet/)；提交 `96032f86d0005dfeeb41ea7b31103f1d1ff8f168`；取得 2026-12-24；许可 Apache License 2.0（[LICENSE](上游原文/AFLNet/LICENSE)）。
- 来源 3：zyw-200/FirmAFL（<https://github.com/zyw-200/FirmAFL>），库内 [上游原文/FirmAFL/](上游原文/FirmAFL/)；提交 `19273af5306b89ca577a20b60b05100c297ed71f`；取得 2026-12-24；许可 GNU GPL v3（[LICENSE](上游原文/FirmAFL/LICENSE)），**独立归档，不并入自写 MIT 内容**。
- 自写正文与 `iot_proto_fuzz.py`：项目补写，MIT 许可；归档与校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；适用条件：仅静态摘录与授权隔离实验台设计，未编译、未运行、未采集崩溃输出。
- 证据状态：静态摘录。
