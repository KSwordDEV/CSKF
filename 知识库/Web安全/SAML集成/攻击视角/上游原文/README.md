# 上游原文归档说明（SAML 攻击视角）

本目录保存 SAML 攻击视角专题引用的两套开源 SAML 实现源码与许可证副本，仅用于离线核对与引用。取得日期 **2026-12-24**；未改写上游源码；文件均小于 5 MB，不含 vendor、依赖包、缓存或测试数据。

## 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定版本 | 许可 | 选取范围 |
| --- | --- | --- | --- | --- |
| `simplesamlphp-v2.5.6/` | simplesamlphp/simplesamlphp；https://github.com/simplesamlphp/simplesamlphp | 标签 `v2.5.6`（annotated tag 对象 `c035d4528ea18f662df65645971692181ee144ed`，解引用提交 `fb4e0f9d5c7f303c4a9e24cd2af04c9545b50459`，提交时间 2026-12-15 00:21:04 +0100） | GNU LGPL-2.1（[LICENSE](simplesamlphp-v2.5.6/LICENSE)、[COPYING](simplesamlphp-v2.5.6/COPYING)） | `modules/saml/src/Message.php`、`modules/saml/src/Controller/ServiceProvider.php`、`LICENSE`、`COPYING` |
| `pysaml2/` | IdentityPython/pysaml2；https://github.com/IdentityPython/pysaml2 | 提交 `2fb5b50ad348e31f4847252c80261b89ccd9f053`（2026-09-29） | Apache-2.0（[LICENSE](pysaml2/LICENSE)） | `src/saml2/sigver.py`、`src/saml2/response.py`、`src/saml2/validate.py`、`LICENSE` |

两者均为非 MIT 上游，**独立归档，不并入自写 MIT 内容**；再分发或引用时保留各自 LICENSE/COPYING 与署名。

## 内容说明

- SimpleSAMLphp `Message.php`：`checkSign`、`validateMessage`、`processResponse`、`processAssertion`，包含响应/断言签名策略、`InResponseTo`、Issuer 绑定、时钟偏斜、Destination 与 Audience 校验调用点。
- SimpleSAMLphp `Controller/ServiceProvider.php`：ACS 入口、重复响应检测、`saml.AssertionReceived` 断言重放缓存（按断言 ID 写入至 `NotOnOrAfter + 60s`）、多断言聚合时属性合并与末尾断言取值。
- pysaml2 `sigver.py`：`_check_signature` 的 XMLDSig 约束检查（单一 `Reference`、`URI=#<enclosing-ID>`、仅允许 enveloped 与 c14n 变换、拒绝 `<ds:Object>`）、证书轮换与 `Education` 边界。
- pysaml2 `response.py`：`AuthnResponse` 的签名开关默认值（`want_assertions_signed` / `want_assertions_or_response_signed` / `want_response_signed`）、`load_instance` 失败后回退、`check_subject_confirmation_in_response_to`、`allow_unsolicited` 分支、`condition_ok` 与 Subject/NameID 提取。
- pysaml2 `validate.py`：`validate_on_or_after`、`validate_before` 等时间字段比较。XMLDSig 的规范化与验签最终由外部 `xmlsec1` 或 `xmlsec` 完成，相关依赖未归档。

## 校验

在 `上游原文` 目录执行 `sha256sum -c SHA256SUMS.txt`，预期每行 `OK`；清单共 8 个文件。

## 引用与边界

- 仅做源码静态阅读；未安装 PHP/Composer/Python 依赖、未运行两套实现、未发起 SAML 请求或构造攻击报文。
- XML 签名包装（XSW）、注释注入、签名剥离等条件是对实现检查点与 XML 规范化差异的机制分析，不是对特定版本的漏洞复现；具体产品版本的可用性与修复状态须另查公告并标注版本时点。
- 上游文档中的链接、样例域名与证书仅作引用；本库正文示例使用 `<SP_ENTITY_ID>`、`<IDP_ENTITY_ID>`、`<ASSERTION_ID>` 等占位符。
