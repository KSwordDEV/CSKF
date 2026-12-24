# Open5GS 2.7.x 核心网配置拆解（R-DEEP-041）

语言/配置格式：YAML（Open5GS 2.7.x `amf.yaml` / `smf.yaml` / `upf.yaml`）｜ 平台与架构：Linux x86_64（隔离靶场/自备主机）｜ 依赖与版本：Open5GS `v2.7.6`（提交 `d9d3abdd480be96fac3bc8a997e83446648763ca`）、PyYAML、OpenSSL ｜ 前提与权限：仅自有隔离核心网；对配置目录有读写权限、对证书目录有最小权限；不接入真实公网或运营商网络 ｜ 动作：逐字段注释 PLMN、切片、证书与 N4/N6 关键配置，并给出离线语法与证书校验命令 ｜ 占位符：`<AMF_SBI_IP>`、`<SMF_SBI_IP>`、`<UPF_N4_IP>`、`<MCC>`、`<MNC>`、`<TAC>`、`<SST>`、`<SD>`、`<DNN>`、`<SCP_URI>`、`<AMF_CERT>`、`<AMF_KEY>`、`<CA_CERT>`、`<UE_SUBNET_V4>`、`<UE_GW_V4>`、`<UE_SUBNET_V6>`、`<UE_GW_V6>`、`<AMF_LOG_PATH>`、`<SMF_LOG_PATH>`、`<UPF_LOG_PATH>`、`<N3_IP>`、`<TEID_RANGE>`、`<SOURCE_INTERFACE>`、`<DNS_IPV4>`、`<MTU>`、`<AMF_REGION>`、`<AMF_SET>`、`<NETWORK_FULL_NAME>`、`<NETWORK_SHORT_NAME>`、`<AMF_NAME>`、`<SMF_PFCP_IP>`、`<TUN_DEV_V4>`、`<TUN_DEV_V6>` ｜ 证据状态：文档核对

本卡把 Open5GS 上游安装模板的激活项与注释示例拆成三份可复制的占位符模板，说明每个字段在接入、切片选择、N4 关联与 N6 地址池中的作用；协议字段语义见 [PFCP与GTP报文拆解.md](../机制长文/PFCP与GTP报文拆解.md) 与 [网络切片与ORAN安全边界.md](../机制长文/网络切片与ORAN安全边界.md)，上游原文清单见 [上游原文/README.md](../上游原文/README.md)。示例地址只用 `127.0.0.x`、`10.45.0.0/16` 与 `2001:db8:cafe::/48`；PLMN 示例 `999/70` 为测试用 MCC/MNC。

### amf.yaml 第 1/1 段：PLMN、GUAMI/TAI、切片与 SBI TLS

上游 [configs/open5gs/amf.yaml.in](../上游原文/open5gs/configs/open5gs/amf.yaml.in) 第 11–57 行给出激活配置：`guami`/`tai` 绑定 PLMN `999/70`，`plmn_support.s_nssai` 声明 `sst: 1`，`security.integrity_order` 与 `ciphering_order` 规定算法优先级；第 140–200 行给出 HTTPS/SBI TLS 与 `verify_client: true` 双向认证示例；第 271–284 行给出带 `sd` 的多切片写法。原样引用：

> `plmn_support: - plmn_id: mcc: 999 mnc: 70 s_nssai: - sst: 1`（第 40–45 行）
> `integrity_order : [ NIA2, NIA1, NIA0 ]` / `ciphering_order : [ NEA0, NEA1, NEA2 ]`（第 47–48 行）
> `verify_client: true`、`verify_client_cacert: @sysconfdir@/open5gs/tls/ca.crt`（第 188–189 行）

下面给出替换占位符后的 AMF 配置模板，字段与上游模板一一对应。

```yaml
# amf.yaml：5G AMF 配置模板；输入为替换尖括号占位符后的 YAML，输出为 AMF 启动时读取的 PLMN/GUAMI/TAI/切片/TLS
# 前提：隔离靶场运行 Open5GS 2.7.x；<MCC>/<MNC> 仅用测试 PLMN（如 999/70），不得使用真实运营商 PLMN
logger:
  file:
    path: <AMF_LOG_PATH>          # 日志文件绝对路径；level 可选 fatal|error|warn|info|debug|trace
    level: info                   # 排障时临时改 debug，收敛后恢复 info，避免过多鉴权细节落盘
global:
  max:
    ue: 1024                      # 最大 UE 上下文数；按靶场内存调整，过大占用更多内存
amf:
  sbi:
    server:
      - address: <AMF_SBI_IP>     # SBI 服务监听地址（模板默认 127.0.0.5），仅监听本机/隔离网段
        port: 7777                # SBI HTTP/HTTPS 端口；与 NRF/SCP 注册的 uri 保持一致
    client:
      scp:
        - uri: <SCP_URI>          # 间接通信经 SCP；直连 NRF 时改为 nrf: - uri: <NRF_URI>
  ngap:
    server:
      - address: <AMF_SBI_IP>     # NGAP/SCTP 监听地址；gNB 需能到达该地址与默认 38412 端口
  guami:
    - plmn_id:
        mcc: <MCC>                # 移动国家码；GUAMI 唯一标识一组 AMF
        mnc: <MNC>                # 移动网络码；与 plmn_support 中的 PLMN 一致
      amf_id:
        region: <AMF_REGION>      # AMF Region ID，参与 5G-S_GUTI 中 AMF ID 的计算
        set: <AMF_SET>            # AMF Set ID；多 AMF 分担时须区分，避免 GUAMI 冲突
  tai:
    - plmn_id:
        mcc: <MCC>
        mnc: <MNC>
      tac: <TAC>                  # 跟踪区码；gNB 广播的 TAC 必须落入此列表，否则注册被拒
  plmn_support:
    - plmn_id:
        mcc: <MCC>
        mnc: <MNC>
      s_nssai:
        - sst: <SST>              # Slice/Service Type；仅允许已声明的 S-NSSAI 入网
          sd: <SD>                # Slice Differentiator（3 字节十六进制）；省略则仅按 SST 匹配
  security:
    integrity_order: [ NIA2, NIA1, NIA0 ]  # 完整性算法优先级；NIA0 仅作无保护测试，生产禁用
    ciphering_order: [ NEA0, NEA1, NEA2 ]  # 加密算法优先级；NEA0 表示不加密，靶场外禁用
  network_name:
    full: <NETWORK_FULL_NAME>     # UE 侧显示的完整网络名
    short: <NETWORK_SHORT_NAME>   # UE 侧显示的短网络名
  amf_name: <AMF_NAME>            # 向 NRF 注册的 NF 实例名
default:                          # 启用 HTTPS 时保留；启用后 SBI 客户端需配置 cacert
  tls:
    server:
      scheme: https
      private_key: <AMF_KEY>      # 服务端私钥路径；权限仅属运行用户，不提交入库
      cert: <AMF_CERT>            # 服务端证书路径；自签样例见上游 configs/open5gs/tls/amf.crt
    client:
      scheme: https
      cacert: <CA_CERT>           # 校验对端证书的 CA 链；加 verify_client: true 启用双向认证
```
  条件：仅在隔离靶场使用测试 PLMN；启用 `default.tls` 前须先生成自有 CA 与服务端证书，私钥不得复用上游示例文件。
  检测/噪声：NGAP 注册拒绝、GUAMI/TAI 不匹配、TLS 握手失败会写入 `<AMF_LOG_PATH>` 与 gNB 侧日志；对应检测观测见下文清单。

### smf.yaml 第 1/1 段：SBI/N4 PFCP、GTP-C/U、地址池与 SmfInfo

上游 [configs/open5gs/smf.yaml.in](../上游原文/open5gs/configs/open5gs/smf.yaml.in) 第 11–53 行给出 `pfcp.server`/`pfcp.client.upf`（N4 对端）、`gtpc`/`gtpu`、`session` 地址池与 `mtu`；第 58–110 行说明 SMF 通过 `info` 向 NRF 注册 `SmfInfo(S-NSSAI, DNN, TAI)`，AMF 据此选择 SMF，且「At least 1 DNN is required in S-NSSAI」。原样引用：

> `pfcp: server: - address: 127.0.0.4 client: upf: - address: 127.0.0.7`（第 21–26 行）
> `# 1. SMF sends SmfInfo(S-NSSAI, DNN, TAI) to the NRF`/`# 3. AMF selects SMF based on S-NSSAI, DNN and TAI in SmfInfo.`（第 59–61 行）

下面给出替换占位符后的 SMF 配置模板，重点标注 N4 与 N6 侧字段。

```yaml
# smf.yaml：5G SMF 配置模板；输入为替换占位符后的 YAML，输出为 N4 PFCP 客户端、GTP-C/U 监听与 UE 地址池
# 前提：UPF 已在 <UPF_PFCP_IP> 监听 UDP 8805；session 地址池与隧道接口 ogstun 不冲突
logger:
  file:
    path: <SMF_LOG_PATH>          # SMF 日志文件路径；排障时可用 debug 查看 N4 消息
    level: info
global:
  max:
    ue: 1024                      # 最大 UE 会话数；按靶场内存调整
smf:
  sbi:
    server:
      - address: <SMF_SBI_IP>     # SBI 服务地址（模板默认 127.0.0.4）
        port: 7777
    client:
      scp:
        - uri: <SCP_URI>          # 经 SCP 发现 UDM/UDR/NRF；直连时改为 nrf
  pfcp:
    server:
      - address: <SMF_SBI_IP>     # PFCP 服务端地址（4G SGW-C 分离场景由 SGW-U 连接）
    client:
      upf:
        - address: <UPF_PFCP_IP>  # N4 对端 UPF 地址；SMF 主动发起 PFCP Association Setup
  gtpc:
    server:
      - address: <SMF_SBI_IP>     # GTPv2-C 监听地址（EPC 互操作）
  gtpu:
    server:
      - address: <SMF_SBI_IP>     # GTP-U 监听地址（EPC 互操作/漫游）
  session:
    - subnet: <UE_SUBNET_V4>      # IPv4 UE 地址池，示例 10.45.0.0/16（私网）
      gateway: <UE_GW_V4>         # UE 默认网关，示例 10.45.0.1；需在隧道接口配置
    - subnet: <UE_SUBNET_V6>      # IPv6 UE 地址池，示例 2001:db8:cafe::/48（文档网段）
      gateway: <UE_GW_V6>         # IPv6 网关，示例 2001:db8:cafe::1
  dns:
    - <DNS_IPV4>                  # 下发给 UE 的递归 DNS；靶场使用自建 DNS 或文档地址
  mtu: <MTU>                      # UE 接口 MTU（示例 1400），避免 GTP 封装后超过底层链路 MTU
  info:                           # SmfInfo：向 NRF 注册可被 AMF 选择的切片/DNN/TAI
    - s_nssai:
        - sst: <SST>              # 与 AMF plmn_support.s_nssai 中的 SST 一致
          sd: <SD>                # 与 AMF 的 SD 不一致会导致 SMF 选择失败
          dnn:
            - <DNN>               # 至少一个 DNN，示例 internet 或 ims
      tai:
        - plmn_id:
            mcc: <MCC>
            mnc: <MNC>
          tac: <TAC>              # 省略 tai 时任何 AMF 均可选中该 SMF
```
  条件：`<UPF_PFCP_IP>` 必须与 UPF 的 `pfcp.server` 一致；`info` 中的切片与 DNN 须和 AMF、UDM 签约数据一致。
  检测/噪声：PFCP Association 未建立或 SmfInfo 不匹配会在 `<SMF_LOG_PATH>` 留下 Association/SMF 选择失败记录；N4 消息可在 UDP 8805 抓包核对。

### upf.yaml 第 1/1 段：N4 PFCP、GTP-U 隧道范围与 DNN 会话

上游 [configs/open5gs/upf.yaml.in](../上游原文/open5gs/configs/open5gs/upf.yaml.in) 第 11–29 行给出 PFCP/GTP-U 监听与 `session` 地址池；第 49–88 行给出 `User Plane IP Resource information`（`teid_range_indication`、`teid_range`、`network_instance`、`source_interface`）与按 DNN 划分地址池的示例。原样引用：

> `# o User Plane IP Resource information`（第 49 行）
> `teid_range_indication: 4`、`teid_range: 10`、`network_instance: internet`、`source_interface: 0`（第 55–58 行）
> `# o Specific DNN/APN(e.g 'ims') uses 10.46.0.1/16, 2001:db8:babe::1/48`（第 69 行）

下面给出替换占位符后的 UPF 配置模板，重点标注 N4/N6 与 TEID 范围字段。

```yaml
# upf.yaml：5G UPF 配置模板；输入为替换占位符后的 YAML，输出为 N4 PFCP 服务端、N3 GTP-U 监听与 DNN 地址池
# 前提：仅监听隔离靶场地址；UPF 的 tunnel 接口与 SMF session.subnet 保持一致
logger:
  file:
    path: <UPF_LOG_PATH>          # UPF 日志文件路径；N4 会话建立失败时查此日志
    level: info
global:
  max:
    ue: 1024                      # 最大 UE 会话数；按靶场内存调整
upf:
  pfcp:
    server:
      - address: <UPF_N4_IP>      # N4 PFCP 监听地址（模板默认 127.0.0.7）；SMF client.upf 指向此处
    client:
      smf:                        # 可选：由 UPF 主动向 SMF 建链，默认由 SMF 发起 Association
        - address: <SMF_PFCP_IP>  # 仅当需要反向建链时取消注释并填写 SMF PFCP 地址
  gtpu:
    server:
      - address: <N3_IP>          # N3 GTP-U 监听地址；与 SMF 下发给 gNB 的 UPF 地址一致
      - address: <N3_IP>          # 第二地址示例：可换为独立 IPv6 或另一网络实例地址
        teid_range_indication: 4  # 向上游通知 TEID 范围指示（上游 upf.yaml.in 第 55 行）
        teid_range: <TEID_RANGE>  # 该地址可分配的 TEID 数量提示，示例 10
        network_instance: <DNN>   # 用户面 IP 资源所属网络实例，示例 internet/ims
        source_interface: <SOURCE_INTERFACE>  # 0=N3 接入侧，1=N6 外部网络侧（按实现核对）
  session:
    - subnet: <UE_SUBNET_V4>      # IPv4 会话地址池，示例 10.45.0.0/16
      gateway: <UE_GW_V4>         # 示例 10.45.0.1，需绑定隧道接口
      dnn: <DNN>                  # 限定该地址池服务的 DNN；省略时为默认 DNN
      dev: <TUN_DEV_V4>           # 可选：指定隧道接口名（如 ogstun），需与目标主机一致
    - subnet: <UE_SUBNET_V6>      # IPv6 会话地址池，示例 2001:db8:cafe::/48
      gateway: <UE_GW_V6>         # 示例 2001:db8:cafe::1
      dnn: <DNN>
      dev: <TUN_DEV_V6>           # 可选：IPv6 隧道接口名（如 ogstun2），与 IPv4 分开时填写
  dns:                            # 可选：UPF 侧 DNS 相关配置按部署版本核对，避免与 SMF dns 混淆
    - <DNS_IPV4>                  # 仅作占位示例，实际下发以 SMF 的 dns 字段为准
    # 提示：同一 DNN 若配置多个地址池，按会话 IP 版本与 tunnel 接口分别选择，避免路由重叠
  metrics:
    server:
      - address: <UPF_N4_IP>      # 指标监听地址；隔离管理网内可达即可
        port: 9090                # Prometheus 指标端口；不向公网暴露
```
  条件：`<N3_IP>` 与 `<UPF_N4_IP>` 可按靶场拓扑分离；`source_interface` 与 `network_instance` 取值需结合现网 DNN 规划核对。
  检测/噪声：TEID 分配失败、DNN 地址池耗尽会在 `<UPF_LOG_PATH>` 留下 Session Establishment/Resource 失败记录；N3 未知 TEID 丢弃可在 GTP-U 抓包与 UPF 统计中观察。

## 校验命令与字段核对

`校验：python -c "import yaml,sys; [yaml.safe_load(open(f, encoding='utf-8')) for f in sys.argv[1:]]" <AMF_YAML> <SMF_YAML> <UPF_YAML> && openssl x509 -in <AMF_CERT> -noout -subject -issuer -dates`

- 离线 YAML 语法检查只验证缩进与标量格式，不验证 PLMN/切片/证书是否匹配；Open5GS 命令行入口见 [src/main.c](../上游原文/open5gs/src/main.c) 第 32–46 行（`-c filename` 指定配置、`-h` 打印帮助），第 210 行 `ogs_app_initialize(OPEN5GS_VERSION, DEFAULT_CONFIG_FILENAME, argv_out)` 在进程启动时解析配置。
- 语义校验需在隔离靶场分别执行 `open5gs-amfd -c <AMF_YAML>`、`open5gs-smfd -c <SMF_YAML>`、`open5gs-upfd -c <UPF_YAML>`，观察启动日志无配置解析错误后再按测试计划停止进程；该命令会启动服务，不属于纯离线校验。

## 检测观测与核对清单

| 观测面 | 信号 / 日志事件字段 | 判读用途 |
| --- | --- | --- |
| AMF 配置与日志 | `guami`、`tai`、`plmn_support.s_nssai`、`security.integrity_order`；`<AMF_LOG_PATH>` 中注册拒绝与 GUAMI 不匹配 | 核对 PLMN/切片/算法优先级是否与靶场规划一致；`NIA0`/`NEA0` 靠前会暴露无保护空口 |
| SBI TLS | `default.tls.server.scheme`、`private_key`、`cert`、`cacert`、`verify_client`；`openssl x509` 输出 | 确认 HTTPS 证书链与双向认证状态；自签证书只用于隔离靶场 |
| N4 PFCP | `pfcp.client.upf`、`pfcp.server`、`pfcp.msg_type`、`pfcp.seid`、`pfcp.seqno` | 关联 SMF↔UPF PFCP Association Setup/Session Establishment 是否成对 |
| N3/N6 用户面 | `gtpu.server`、`session.subnet`、`gateway`、`dnn`、`teid_range`、`network_instance` | 核对 N3 TEID 与 N6 地址池/DNN 映射；地址池耗尽或 TEID 冲突导致 PDU 会话失败 |

- [ ] 先核对三份 YAML 的 `<MCC>`/`<MNC>`/`<SST>`/`<SD>`/`<DNN>` 一致性，再查运行时日志。
- [ ] `NIA0`/`NEA0` 排在首位可能是靶场刻意测试无保护空口，也可能是配置错误；仅在明确授权测试时启用。
- [ ] 证书过期、CA 不匹配或 `verify_client` 不一致均会导致 SBI 握手失败，不应当作无线侧攻击。
- [ ] 上游 `configs/open5gs/tls/*.key` 为示例私钥，只作静态阅读，不得部署到生产或提交真实密钥。
- [ ] ATT&CK 映射：本页为配置拆解，不填 Technique ID；写检测卡时按具体行为核对。

## 预期输出与失败分支

- 离线校验通过：`yaml.safe_load` 三份文件均返回字典且 `openssl x509` 打印 `<AMF_CERT>` 的 subject/issuer/有效期；`rc=0`。
- YAML 语法错误：Python 抛出 `yaml.scanner.ScannerError` 或 `yaml.parser.ParserError`，报出具体行号；按行修正缩进与未替换的尖括号占位符。
- 证书错误：`openssl x509` 报 `unable to load certificate` 或显示已过期；重新签发靶场 CA 与服务端证书并核对路径。
- 语义错误（启动阶段）：`open5gs-amfd`/`smfd`/`upfd` 在 `<AMF_LOG_PATH>`/`<SMF_LOG_PATH>`/`<UPF_LOG_PATH>` 打印配置解析或地址绑定失败；常见原因是 PLMN/切片不一致、`<UPF_PFCP_IP>` 与 UPF 监听地址不符、网关地址未绑定隧道接口。

## 对应检测观测

- 配置侧：核对 `security.integrity_order`/`ciphering_order` 是否含 `NIA0`/`NEA0`、`default.tls.server.scheme` 是否为 `https`、`verify_client` 是否按靶场策略设置。
- 运行侧：把 `pfcp.msg_type`/`pfcp.seid` 与 SMF/UPF 日志中的 Association/Session 事件按时间窗对齐；N3 侧用 `gtp.teid` 与 `gtp.message` 核对隧道是否按会话生命周期创建与释放，见 [PFCP与GTP报文拆解.md](../机制长文/PFCP与GTP报文拆解.md)。

## 清理与回滚

- 备份并恢复原 `<AMF_YAML>`/`<SMF_YAML>`/`<UPF_YAML>`；停止由校验命令启动的 `open5gs-amfd`/`smfd`/`upfd` 进程，确认 UDP 8805/2152、SCTP 38412 端口释放。
- 清理测试生成的日志、证书与 pcap；若创建过 `ogstun` 隧道接口，按靶场网络方案删除地址与接口，恢复原路由。
- 不提交私钥、证书、真实 PLMN 签约数据与抓包文件。

## 来源与许可

- 上游原文：Open5GS `v2.7.6` / `d9d3abdd480be96fac3bc8a997e83446648763ca`（AGPL-3.0-or-later，<https://github.com/open5gs/open5gs>），库内 [open5gs/](../上游原文/open5gs/)；Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（GPL-2.0-or-later，<https://github.com/wireshark/wireshark>），库内 [wireshark/](../上游原文/wireshark/)。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：3GPP TS 23.501/23.502/29.244 标准原文（需订阅）；字段语义以 Open5GS 模板注释与 Wireshark 解析字段核对。
- 自写部分：本库原创（配置模板与注释），采用 MIT 许可；证据状态为**文档核对**。适用条件：仅用于授权隔离靶场的 Open5GS 配置学习与检测字段核对，不含真实 PLMN、密钥或生产部署参数。

<!-- kb-navigation:start -->

- [上游原文/](../上游原文/README.md)

<!-- kb-navigation:end -->
