# 上游原文说明（ROS 1 / ROS 2、DDS 与 SROS 2 安全）

本目录为 `R-DEEP-098`（ROS 部分）配套的第三方上游原文归档，供核对 [机制与源码拆解](../机制与源码拆解.md)、[代码卡](../代码卡/SROS2策略配置.md) 与 [检测映射](../检测映射.md)。所有源码、XML/XSL 模板与网页均为固定提交原样副本或原始 HTML 快照。

- **取得时间**：`2026-12-24`。
- **哈希清单**：[SHA256SUMS.txt](SHA256SUMS.txt) 记录除自身外本目录所有文件（含 `README.md`）的 SHA-256。
- **许可声明**：第三方材料全部**独立归档，不并入自写 MIT 内容**。涉及 EPL-2.0 / EDL-1.0（双许可选项）、Apache-2.0、BSD-3-Clause（内嵌文件头）以及 CC BY 3.0 文档，各自遵循原许可条款。

## 1. 来源与许可总表

| 目录 | 上游 URL | 固定 tag / 分支与 commit | 许可证与依据 |
| --- | --- | --- | --- |
| `cyclonedds/` | https://github.com/eclipse-cyclonedds/cyclonedds | tag `0.10.5`，commit `2cdd114cbd18340c606573b4cc8dc20cc161ec5a` | [cyclonedds/LICENSE](cyclonedds/LICENSE) L1–5 明确提供 **Eclipse Public License v. 2.0 或 Eclipse Distribution License v. 1.0** 两个许可选项（文件内附两份全文）；本文档按 EPL-2.0 标注。独立归档，不并入自写 MIT 内容 |
| `sros2/` | https://github.com/ros2/sros2 | tag `0.13.6`，commit `80a08ffa1bccd2de602c2acd120b209ad5f8ce83` | Apache-2.0，[sros2/LICENSE](sros2/LICENSE)。独立归档，不并入自写 MIT 内容 |
| `ros_comm/` | https://github.com/ros/ros_comm | 分支 `noetic-devel`，commit `30483a9f218f1545eec16d3934bf3cb042e2cb5b` | BSD 3-Clause：上游仓库根目录**没有独立 LICENSE 文件**，但归档的 4 个源文件头部均内嵌 `Software License Agreement (BSD License)`（Copyright (c) 2008 Willow Garage）完整三条款文本，原样保留未删改。独立归档，不并入自写 MIT 内容 |
| `docs/` | https://design.ros2.org/articles/ros2_dds_security.html | 抓取日期 `2026-12-24` | 页面页脚明确写 `Creative Commons Attribution 3.0`（CC BY 3.0）。独立归档，不并入自写 MIT 内容 |

## 2. 文件清单与原文路径映射

### 2.1 `cyclonedds/`（4 个文件，EPL-2.0 或 EDL-1.0）

| 本地相对路径 | 上游仓库内路径 | 关键函数与行号 |
| --- | --- | --- |
| [cyclonedds/LICENSE](cyclonedds/LICENSE) | `LICENSE` | EPL-2.0 与 EDL-1.0 双许可说明及两份全文 |
| [cyclonedds/src/core/ddsi/src/q_ddsi_discovery.c](cyclonedds/src/core/ddsi/src/q_ddsi_discovery.c) | `src/core/ddsi/src/q_ddsi_discovery.c` | SPDP 参与者发现：`spdp_write`（L527，其中 L475–478 拼 `node/DDS_VERSION/DDS_HOST_NAME/DDS_TARGET_NAME` 到 `internals`，L498–514 处理安全信息与身份/权限 token 合并）、`include_multicast_locator_in_discovery`（L358）、`m_enable_spdp` 检查（L408）、`spdp_dispose_unregister`（L569 起，L579 附近注销 secure writer）、`respond_to_spdp`（L613，`spdp_response_delay_max` L624–626） |
| [cyclonedds/src/security/builtin_plugins/access_control/src/access_control.c](cyclonedds/src/security/builtin_plugins/access_control/src/access_control.c) | `src/security/builtin_plugins/access_control/src/access_control.c` | 权限插件：`TODO: implement access rights per participant`（L58）、域规则/主题查找（`find_domain_rule_in_governance` 声明 L78 定义 L1040、`find_topic_from_domain_rule` 定义 L1214）、`permissions_expiry` 到期定时器（L145–147、L208–210）、`rule_iter_next`（L1977–1987）、`rule_iter_init`（L1989–1998，按 `identity_subject_name` 查 `grant` 并过滤 `domain_id`）、`is_participant_allowed_by_permissions`（L2000–2010）、`is_topic_allowed_by_permissions`（L2012–2025）、`is_readwrite_allowed_by_permissions`（L2027–2040，首条匹配规则立即返回，否则走 `<default>`） |
| [cyclonedds/src/security/builtin_plugins/authentication/src/authentication.c](cyclonedds/src/security/builtin_plugins/authentication/src/authentication.c) | `src/security/builtin_plugins/authentication/src/authentication.c` | 认证插件：`validate_local_identity`（L655 起；L673–677 `DDS_SEC_PROP_AUTH_IDENTITY_CERT`、L679–683 `DDS_SEC_PROP_AUTH_IDENTITY_CA`、L685–689 `DDS_SEC_PROP_AUTH_PRIV_KEY` 缺失时抛 `DDS_AUTH_PLUGIN_CONTEXT` 异常文本 `"validate_local_identity: missing property '%s'"`；L691 密码属性与 L693–697 受信 CA 目录属性）、`validate_remote_identity`（L1006–1034） |

### 2.2 `sros2/`（7 个文件，Apache-2.0）

注意路径映射：上游仓库根下是包目录 `sros2/`，Python 包在 `sros2/sros2/` 下；本地扁平化了一层包目录（`上游原文/sros2/` 对应上游的 `sros2/sros2/`），完整对照如下：

| 本地相对路径 | 上游仓库内原始路径 | 关键内容 |
| --- | --- | --- |
| [sros2/LICENSE](sros2/LICENSE) | `LICENSE` | Apache License Version 2.0 全文（位于上游仓库根） |
| [sros2/keystore/_keystore.py](sros2/keystore/_keystore.py) | `sros2/sros2/keystore/_keystore.py` | `create_keystore`（L33–86）：`public`/`private`/`enclaves` 目录创建；L44–55 各 CA 文件命名；L66–72 默认只生成一套根 CA（`ca.cert.pem`/`ca.key.pem`）并把 `permissions_ca` 与 `identity_ca` 的证书和私钥全部软链到同一套根 CA（默认 CA 复用证据）；L75–86 `governance.xml` 生成与 `governance.p7s` S/MIME 签名 |
| [sros2/keystore/_enclave.py](sros2/keystore/_enclave.py) | `sros2/sros2/keystore/_enclave.py` | `create_enclave`（L35 起）：名称有效性校验（L39）、`normpath(identity.lstrip('/'))`（L42）、软链 `identity_ca.cert.pem`/`permissions_ca.cert.pem`（L47–54）和 `governance.p7s`（L57–62）、身份密钥证书生成入口（L64–66 起） |
| [sros2/keystore/_permission.py](sros2/keystore/_permission.py) | `sros2/sros2/keystore/_permission.py` | `_RMW_WITH_ROS_GRAPH_INFO_TOPIC`（L30–35）、`create_permission`（L38–43）、`create_permissions_from_policy_element`（L46–65，写 `permissions.xml` 并用权限 CA 生成 `permissions.p7s`）、`create_permission_file`（L68–95，加载 `permissions.xsl`/`permissions.xsd`，传入证书 `not_valid_before`/`not_valid_after`，按 RMW 设置 `allow_ros_discovery_topic`，覆盖 `domains/id` 为 `domain_id`，XSD 校验后 pretty_print 输出） |
| [sros2/policy/defaults/dds/governance.xml](sros2/policy/defaults/dds/governance.xml) | `sros2/sros2/policy/defaults/dds/governance.xml` | 默认 DDS 治理文件：`allow_unauthenticated_participants=false`（L9）、`enable_join_access_control=true`（L10）、discovery/liveliness `ENCRYPT`、RTPS `SIGN`（L11–13）、topic `*` 各访问控制 `true` 且 metadata/data `ENCRYPT`（L16–22） |
| [sros2/policy/defaults/policy.xml](sros2/policy/defaults/policy.xml) | `sros2/sros2/policy/defaults/policy.xml` | 默认宽松策略（21 行）：`policy version="0.2.0"`，enclave `/` 下 topics `/*` publish/subscribe 全 ALLOW、services `/*` reply/request 全 ALLOW、actions `/*` call/execute 全 ALLOW（L8–16） |
| [sros2/policy/templates/dds/permissions.xsl](sros2/policy/templates/dds/permissions.xsl) | `sros2/sros2/policy/templates/dds/permissions.xsl` | XSL 转换规则：`allow_ros_discovery_topic` 参数（L25）、`grant` 与 `subject_name` `CN=<path>`（L33–38）、先 `deny_rule`（L40–51）后 `allow_rule`（L52–63）及 discovery 额外 allow_rule（L64–78）、固定 `<default>DENY</default>`（L79）、`TranslatePermissions`（L96–116）、topics/services/actions 六种 mode 映射（L118–246）、FQN 解析规则（L248–286） |

注：本地保留了 `policy.xml` 位于 `policy/defaults/` 与 `governance.xml` 位于 `policy/defaults/dds/` 的原相对子目录差异（对应上游 Python 包 `sros2/policy/` 下的目录布局）。

### 2.3 `ros_comm/`（4 个文件，BSD-3-Clause 内嵌文件头）

| 本地相对路径 | 上游仓库内路径 | 关键函数与行号 |
| --- | --- | --- |
| [ros_comm/tools/rosmaster/src/rosmaster/master.py](ros_comm/tools/rosmaster/src/rosmaster/master.py) | `tools/rosmaster/src/rosmaster/master.py` | `DEFAULT_MASTER_PORT = 11311`（L49）、`Master` 类（L51）与 XML-RPC 服务端注册状态容器 |
| [ros_comm/tools/rosmaster/src/rosmaster/master_api.py](ros_comm/tools/rosmaster/src/rosmaster/master_api.py) | `tools/rosmaster/src/rosmaster/master_api.py` | XML-RPC API：`registerSubscriber`（L677–678 装饰器仅校验 `is_topic`、`valid_type_name`、`is_api('caller_api')`）、`registerPublisher`（L734–735 区域）、`lookupNode`（L799–802 区域） |
| [ros_comm/tools/rosgraph/src/rosgraph/network.py](ros_comm/tools/rosgraph/src/rosgraph/network.py) | `tools/rosgraph/src/rosgraph/network.py` | TCPROS 握手头编码：`encode_ros_handshake_header`（L380–406，注释格式 `(4-byte length + [4-byte field length + field=value ]*)`，实现 `struct.pack('<I', ...)` 拼接）与 `write_ros_handshake_header`（L408） |
| [ros_comm/clients/rospy/src/rospy/impl/tcpros_base.py](ros_comm/clients/rospy/src/rospy/impl/tcpros_base.py) | `clients/rospy/src/rospy/impl/tcpros_base.py` | TCPROS 传输基类：握手头读取（L329–336，`buff_size=4096` 与 `'topic' in header` 检查）与 `_validate_header`（L598） |

### 2.4 `docs/`（1 个网页 HTML）

| 本地相对路径 | 原始 URL | 抓取日期与许可 |
| --- | --- | --- |
| [docs/ros2-dds-security-design.html](docs/ros2-dds-security-design.html) | https://design.ros2.org/articles/ros2_dds_security.html | 2026-12-24；页面页脚明确标注 `Creative Commons Attribution 3.0`（CC BY 3.0），内容涵盖 Governance/Permissions（`permissions.p7s`）与 enclave 文件（`cert.pem`、`key.pem`、`permissions_ca.cert.pem`、`governance.p7s`、`permissions.p7s`）设计及 `ROS_SECURITY_KEYSTORE` 环境变量 |

## 3. 排除与未归档项

- **单文件体积限制**：未复制 CycloneDDS 内的大体积生成文档、测试数据库或二进制库；所有归档文件均小于 5 MB（最大源文件 `access_control.c` 约百 KB）。
- **未单独归档的包数据 schema 文件**：SROS 2 的 `permissions.xsd`（XML Schema 文件）与 `_utilities.py` 未复制归档；主文档只在引用 `_permission.py` L70–72 与 L90 调用关系时提及文件名，未创建指向不存在本地文件的链接。
- **`ros_comm` `rosenv.py` 未归档**：正文默认 URL `'http://localhost:%s/'` 仅作上下文说明并明确标注该文件未单独归档，端口值以已归档 `master.py` L49 为准。
- **Fast DDS（eProsima Fast-DDS）源码未归档**：本目录以 CycloneDDS `0.10.5` 为 DDS 实现代表；若现场 RMW 为 `rmw_fastrtps_cpp`，Fast DDS 的安全插件源码与日志字符串需另行按现场版本核对。
- **其他 DDS Security 辅助源码未归档**：如 CycloneDDS 的 `access_control_parser.c`（XML 解析打印）未复制，权限求值结论均直接引用已归档的 `access_control.c` 函数行号。

## 4. 使用条件

仅用于离线源码阅读、权限策略审计和授权隔离测试环境验证；EPL-2.0 / Apache-2.0 / BSD-3-Clause / CC BY 3.0 材料保留原版权与许可声明，不并入本项目自写 MIT 许可正文。
