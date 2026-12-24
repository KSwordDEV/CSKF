# 申报与共享交换接口专题：上游原文归档说明

取得日期：2026-12-24。本目录保存 R-DEEP-176 选定的 Apache WSS4J（WS-Security SOAP 报文签名/验签、Merlin 密钥库与信任验证配置）与阿里巴巴 DataX（批量数据同步任务编排、切分与通道限速）固定提交源码，供离线核对申报报文签名与前置机批量交换机制。Git 来源以 `git clone --depth 1 --filter=blob:none` 拉取后按固定提交复制（WSS4J 为补齐 `ws-security-common` 路径执行了 `git sparse-checkout add`），未改写文件字节；单文件均小于 5 MB。

各上游许可均非本项目自写 MIT（Apache-2.0），按「独立归档，不并入自写 MIT 内容」处理；保留各自许可证原文文件。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 文件数（不含本说明与清单） |
| --- | --- | --- | --- |
| `ws-wss4j/` | [apache/ws-wss4j](https://github.com/apache/ws-wss4j)，提交 `535da2a415910cdd8b8ef769c922582d29070bf2`（默认分支浅克隆 HEAD） | Apache-2.0（[LICENSE](ws-wss4j/LICENSE)）；独立归档，不并入自写 MIT 内容 | 5 |
| `DataX/` | [alibaba/DataX](https://github.com/alibaba/DataX)，提交 `c729e4cda9bb490f115ec211bd40ae6c4746ab85`（默认分支 `master` 浅克隆 HEAD） | Apache-2.0（[license.txt](DataX/license.txt)，Copyright 1999-2022 Alibaba Group Holding Ltd.）；独立归档，不并入自写 MIT 内容 | 4 |

## 文件说明与选取理由

### ws-wss4j（4 个源码文件 + LICENSE）

- [ws-security-common/src/main/java/org/apache/wss4j/common/ConfigurationConstants.java](ws-wss4j/ws-security-common/src/main/java/org/apache/wss4j/common/ConfigurationConstants.java)：WSS4J 处理器配置键名基准。含 `SIGNATURE_USER`（L209，`signatureUser`）、`PW_CALLBACK_REF`（L252，`passwordCallbackRef`）、`SIG_PROP_FILE`（L292，`signaturePropFile`）、`SIGNATURE_PARTS`（L671，`signatureParts`）、`NONCE_CACHE_INSTANCE`（L964，`nonceCacheInstance`）、`TIMESTAMP_CACHE_INSTANCE`（L972，`timestampCacheInstance`）。
- [ws-security-common/src/main/java/org/apache/wss4j/common/crypto/Merlin.java](ws-wss4j/ws-security-common/src/main/java/org/apache/wss4j/common/crypto/Merlin.java)：JCA 密钥库 Crypto 实现。定义 `KEYSTORE_FILE`（L101）、`KEYSTORE_PASSWORD`（L102）、`KEYSTORE_TYPE`（L103）及旧式属性名 `OLD_KEYSTORE_FILE = "file"`（L88）；`loadProperties`（L164）读取密钥库配置，并支持口令解密器（`PasswordEncryptor`）；`verifyTrust(X509Certificate[], boolean, ...)`（L927 起）处理证书链与吊销检查的信任判定。
- [ws-security-dom/src/main/java/org/apache/wss4j/dom/action/SignatureAction.java](ws-wss4j/ws-security-dom/src/main/java/org/apache/wss4j/dom/action/SignatureAction.java)：出站 SOAP 报文签名动作。`execute`（L43）从 handler/requestData 获取 `CallbackHandler` 回调取口令（L45–59），设置签名属性与附件签名回调，并调用 `wsSign.addReferencesToSign(parts)`（L159 附近）按配置构建待签名引用集合。
- [ws-security-dom/src/main/java/org/apache/wss4j/dom/engine/WSSecurityEngine.java](ws-wss4j/ws-security-dom/src/main/java/org/apache/wss4j/dom/engine/WSSecurityEngine.java)：入站 SOAP 安全头处理入口 `processSecurityHeader`（L104–124 等多重重载）。主循环（L317–380）遍历 `<Security>` 子节点：重复 `wsu:Timestamp` 触发 BSP 规则 `R3227`（L328–331），按元素 QName 取注册的 `Processor` 执行 `handleToken`（L338–344），并在配置了 `validateSamlSubjectConfirmation` 时校验 SAML Subject Confirmation（L371–374）。
- [LICENSE](ws-wss4j/LICENSE)：Apache-2.0 全文。

### DataX（3 个配置/源码文件 + license.txt）

- [core/src/main/java/com/alibaba/datax/core/job/JobContainer.java](DataX/core/src/main/java/com/alibaba/datax/core/job/JobContainer.java)：DataX 作业容器生命周期（注释 L105 明确列出 `init、prepare、split、scheduler` 等阶段）。`start()` 中执行 `split()` 并调整通道数（L129–131、L201–204，通道数 `<=0` 时归一为 1）；`preHandle()`（L331）、`postHandle()`（L366）；`split()`（L405 起）按 `needChannelNumber` 调用 `doReaderSplit` / `doWriterSplit` 切分任务。
- [core/src/main/job/job.json](DataX/core/src/main/job/job.json)：上游自带的最小作业样例。`job.setting.speed.channel = 2`、`job.setting.errorLimit.record = 0`（脏数据容忍上限为 0），`content` 中声明 `reader`（`streamreader` 示例）与 `writer`（`streamwriter` 示例）。
- [core/src/main/conf/core.json](DataX/core/src/main/conf/core.json)：全局核心配置。含 `common.column` 日期时间格式与时区（`timeZone: "GMT+8"`）、`core.dataXServer` 地址与超时、`core.transport.channel`（内存 `MemoryChannel`、字节/记录限速默认值 `-1`、`capacity: 512`、`byteCapacity: 67108864`、`flowControlInterval: 20`）以及 `core.container` 任务组默认通道参数。
- [license.txt](DataX/license.txt)：Apache-2.0 许可声明。

## 未取得的材料与排除范围

- **社保/税务行业报文接口规范全文（如金税三期/金税四期接口规范、全国社会保险基金/社保核心平台交换接口规范）**：上述业务接口文档由主管部门与承建厂商按项目范围发布，无统一可自由克隆的开源仓库；本目录不以通用 SOAP/WS-Security 代码冒充具体省份税务或社保接口字段表，具体字段码值与证书 DN 命名规则列为现场核对项。
- **前置机真实接口证书、交换平台账号口令与生产数据样本**：均未收集；命令卡中全部路径、地址、别名用尖括号占位符。
- 未复制 DataX 各数据库 reader/writer 插件目录（数十个模板 JSON）、测试资源与 WSS4J 测试用例目录。
