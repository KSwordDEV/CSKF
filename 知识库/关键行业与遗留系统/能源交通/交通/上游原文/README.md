# 收费与信号运维系统专题：上游原文归档说明

取得日期：2026-12-24。本目录保存 R-DEEP-177 选定的 chrony（NTP 时钟同步、跳变阈值与认证）与 OpenSSL（X.509 验证参数与证书链错误码）固定提交源码，用于离线核对「时钟同步与旧证书接口」机制。Git 来源以 `git clone --depth 1`（chrony 为 GitLab 官方仓库）或 `git clone --depth 1 --filter=blob:none --sparse`（openssl，仅 `crypto/x509` 等目录）拉取后按固定提交复制，未改写文件字节；单文件均小于 5 MB。

chrony 为 GPL-2.0（非 MIT），OpenSSL 为 Apache-2.0（非 MIT）；二者均「独立归档，不并入自写 MIT 内容」，并完整保留各自许可证原文文件（`COPYING`、`LICENSE.txt`）。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 文件数（不含本说明与清单） |
| --- | --- | --- | --- |
| `chrony/` | [chrony 官方仓库（GitLab）](https://gitlab.com/chrony/chrony)，提交 `484d5c507665f6f69fe7892431328c47bcc2315a`（默认分支浅克隆 HEAD） | GPL-2.0（[COPYING](chrony/COPYING)，文件头注明 `version 2 of the GNU General Public License`）；独立归档，不并入自写 MIT 内容 | 4 |
| `openssl/` | [openssl/openssl](https://github.com/openssl/openssl)，提交 `7c7d4fdd966d4b73fb65ca769f433797120854b3`（默认分支浅克隆 HEAD） | Apache-2.0（[LICENSE.txt](openssl/LICENSE.txt)）；独立归档，不并入自写 MIT 内容 | 4 |

## 文件说明与选取理由

### chrony（3 个 C 源文件 + COPYING）

- [conf.c](chrony/conf.c)：chronyd 配置文件指令解析器。`conf.c` 中 `makestep`（L671–673）调用 `parse_makestep`（定义在 L1220–1233：按 `threshold limit` 两个参数解析浮点阈值与整数次数，`sscanf` 返回非 2 则清零并调用 `command_parse_error()`；若 chronyd 以 `-R` 重启模式运行且 `make_step_limit > 0` 则强制清零）；同段还有 `authselectmode`（L598）、`maxchange`（L675–677）、`maxclockerror`（L679 前相邻项）、`maxdistance`（L679–681）等指令分派。
- [reference.c](chrony/reference.c)：时钟参考源合成与跳变裁决。全局 `make_step_limit` 与 `make_step_threshold`（L86–87）从 `CNF_GetMakeStep` 读取（L228）；`is_step_limit_reached`（L486–493）在 `make_step_limit == 0` 时不允许步进，在 `make_step_limit > 0` 时递减剩余次数并判断 `fabs(offset - offset_correction) > make_step_threshold`；`REF_SetReference`（L705 起）维护参考源状态与跃迁（手工源 refid `0x4D414E55` 见 L863）。
- [ntp_auth.c](chrony/ntp_auth.c)：NTP 报文认证。`NAU_Instance_Record`（L44–49）区分无认证、对称密钥与 NTS 模式；`generate_symmetric_auth`（L53 起）按 NTPv4 最大 MAC 长度截断（注释明确提到 RFC 7822 扩展字段解析），调用 `KEY_GenerateAuth(key_id, ...)` 生成消息认证码并写入网络序 key_id；`NAU_CreateSymmetricInstance`（L133）与 `NAU_CreateNtsInstance`（L150）分别构造对称密钥实例和 NTS 实例。
- [COPYING](chrony/COPYING)：GNU GPL v2 全文。

### openssl（3 个 C 源文件 + LICENSE.txt）

- [crypto/x509/x509_vpm.c](openssl/crypto/x509/x509_vpm.c)：X.509 验证参数结构维护。`X509_VERIFY_PARAM_set_flags`（L537，含策略掩码转 `X509_V_FLAG_POLICY_CHECK` 逻辑）、`X509_VERIFY_PARAM_set_purpose`（L569）、`X509_VERIFY_PARAM_set_time`（L600 附近，置位 `X509_V_FLAG_USE_CHECK_TIME` 见 L603）、`X509_VERIFY_PARAM_set1_host`（L668，域名/SAN 核对）、`X509_VERIFY_PARAM_set1_ip`（L708，IP SAN 核对）；参数合并时处理 `X509_V_FLAG_USE_CHECK_TIME`（L468–470），默认参数表含 `X509_V_FLAG_TRUSTED_FIRST`。
- [crypto/x509/x509_vfy.c](openssl/crypto/x509/x509_vfy.c)：证书链验证主实现。`X509_verify_cert`（L321）入口；日期有效性检查失败置 `X509_V_ERR_CERT_NOT_YET_VALID`（L2495、L2551）与 `X509_V_ERR_CERT_HAS_EXPIRED`（L2516、L2570）；颁发者缺失错误映射为 `X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT` 或 `X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT_LOCALLY`（L4298 附近）。
- [crypto/x509/x509_txt.c](openssl/crypto/x509/x509_txt.c)：`X509_verify_cert_error_string`（L21）将 `X509_V_ERR_*` 数值错误码映射为可读字符串（命令卡与运维日志解读错误码的依据）。
- [LICENSE.txt](openssl/LICENSE.txt)：Apache-2.0 全文。

## 未取得的材料与排除范围

- **ETC 收费清分与轨道交通 AFC 票务行业规范全文（如 GB/T 20851 电子收费 DSRC 系列、交通运输部收费公路联网收费运营和服务规则细则、城市轨道交通 AFC 系统行业规范全文）**：上述规范受标准出版或行业发行约束，公开网络无稳定可自由再分发的官方全文仓库；GitHub 检索到的同名小型演示项目多数未声明许可证（0–2 stars），不符合上游归档质量要求，故未采用。
- 信号维护终端部分不在此重复归档 CBTC 上游源码，直接相对链接库内已核对的 [CBTC 机制与源码拆解](../../../../车联网与交通/铁路航空海事/CBTC/机制与源码拆解.md) 与 [CBTC 检测映射](../../../../车联网与交通/铁路航空海事/CBTC/检测映射.md)；本文按批次要求**不展开 Modbus/DNP3 协议细节**。
- 未复制 openssl 头文件目录全部内容、测试证书与私钥夹具、chrony 构建脚本与 `examples`（部分示例文件在浅克隆工作区仅生成占位内容，故不选入）。
