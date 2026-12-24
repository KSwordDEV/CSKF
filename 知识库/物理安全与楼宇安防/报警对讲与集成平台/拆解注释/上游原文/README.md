# 上游原文说明（R-DEEP-157 集成平台权限与联动）

本目录保存 ZoneMinder 权限/JWT/配置脱敏/MQTT 拆解引用的固定 commit 源码（GPLv2）与两份 NVD 来源报告 JSON。**非 MIT 材料独立归档，不并入自写 MIT 内容。** 逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## ZoneMinder 源码（GPLv2）

- 仓库：<https://github.com/ZoneMinder/zoneminder>
- 固定 commit：`f47395b70d9301694da5e79db83dd20bf41e779b`（2026-12-24 浅克隆取得，源码快照早于或等于该日 HEAD）
- 取得时间：2026-12-24
- 许可：GPL-2.0（原文保留于 [zoneminder/LICENSE](zoneminder/LICENSE) 与 [zoneminder/COPYING](zoneminder/COPYING)）。独立归档，不并入自写 MIT 内容。
- 归档的 6 个源码文件：
  1. [web/api/app/Controller/AppController.php](zoneminder/web/api/app/Controller/AppController.php)：`beforeFilter` 检查 `ZM_OPT_USE_API`、调用 `zm_authenticate_request()`、旧式 `user`/`pass` 参数登录（`ZM_OPT_USE_LEGACY_API_AUTH`）、`stateful` 会话与 `zm_session_regenerate_id_login()` 防会话固定。
  2. [web/api/app/Controller/HostController.php](zoneminder/web/api/app/Controller/HostController.php)：`_getCredentials` 使用 `ZM_AUTH_HASH_SECRET` 以 HS256 签发 access（默认 2 小时，`ZM_AUTH_HASH_TTL`）与 refresh（24 小时）JWT，注释说明 token 模式不支持 `ZM_AUTH_HASH_IPS`。
  3. [web/api/app/Controller/ConfigsController.php](zoneminder/web/api/app/Controller/ConfigsController.php)：`isSecretConfig`/`redactSecret` 隐藏 `Private=1` 及 `ZM_DB_*` 配置、`filterReferencesValue` 阻断按 `Value` 过滤泄露密钥（GHSA-8g63-hqg8-82cv）、`edit` 对 `System`/`Readonly`/`authHashSecretValid` 的写入限制。
  4. [web/includes/auth.php](zoneminder/web/includes/auth.php)：`password_type`（plain/mysql/bcrypt/mysql+bcrypt）与 `migrateHash` 迁移 bcrypt、`ZM_DEFAULT_PASSWORD`（`'admin'`）拒用检查、`ZM_AUTH_HASH_SECRET_MIN_LENGTH = 32` 与默认 secret 拒绝、`validateToken` HS256 校验与 token `type` 检查。
  5. [src/zm_mqtt.cpp](zoneminder/src/zm_mqtt.cpp)：`MQTT::connect` 仅在用户名非空时设置口令、调用 `mosquittopp::connect(host, port, 60)` 明文连接（未启用 TLS）；`MQTT::send` 发布到 `<prefix>/monitor/<Id>`，默认参数发布；`on_message` 将 topic 与 payload 写入 Debug 日志。
  6. [scripts/ZoneMinder/lib/ZoneMinder/ConfigData.pm.in](zoneminder/scripts/ZoneMinder/lib/ZoneMinder/ConfigData.pm.in)：`ZM_OPT_USE_AUTH`（默认 `'1'`）、`ZM_AUTH_RELAY`（默认 `'hashed'`，`plain` 已弃用说明）、`ZM_AUTH_HASH_SECRET`（默认 `'...Change me to something unique...'`，`private => 1`）、`ZM_AUTH_HASH_TTL`（默认 `'2'`）、`ZM_OPT_USE_LEGACY_API_AUTH`（源码默认 `'1'`）、`ZM_MQTT_HOSTNAME`（`'mqtt.zoneminder.com'`）、`ZM_MQTT_PORT`（`'1883'`）、MQTT 用户名/口令空默认与 `ZM_MQTT_TOPIC_PREFIX`（`'ZoneMinder'`）。

## 关联但未归档在本目录的库内原件（避免重复保存）

- `db/zm_create.sql.in`（默认 `admin` 行与 `Users` 权限枚举）与 `web/api/app/Config/routes.php`（API 路由映射）未在上述 6 个源码文件内，主文档对这两处的引用给出固定 commit 的 GitHub 行号链接（如 `https://github.com/ZoneMinder/zoneminder/blob/f47395b70d9301694da5e79db83dd20bf41e779b/db/zm_create.sql.in#L1021-L1046`）。
- 大华设备 CA 根证书通报 HTML（DHCC-SA-202606-001）已归档在相邻 CCTV 目录：[DHCC-SA-202606-001-dahua-ca.html](../../../CCTV与视频监控/命令卡/上游原文/DHCC-SA-202606-001-dahua-ca.html)，本目录不重复复制。

## NVD 来源报告（[NVD-NOTICE.txt](NVD-NOTICE.txt)）

- [NVD/NVD-CVE-2008-6756.json](NVD/NVD-CVE-2008-6756.json)：<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2008-6756>，ZoneMinder 1.23.3 在 Gentoo 上 `/etc/zm.conf` 权限 `0644` 导致本地用户读取数据库用户名/口令，取得 2026-12-24，用于配置文件权限核对（历史版本问题，不代表现行版本仍存在）。
- [NVD/NVD-CVE-2016-10140.json](NVD/NVD-CVE-2016-10140.json)：<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2016-10140>，ZoneMinder v1.29/v1.30 自带 Apache 配置导致信息泄露与未授权浏览 `/events` 视频图像，取得 2026-12-24，用于 Web 服务器配置边界核对。
