# 上游原文清单（Apache Tomcat manager 与 AJP 配置）

取得时间：2026-12-24。所有文件均为按固定提交复制的原文，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## Apache Tomcat

- 来源 URL：https://github.com/apache/tomcat
- 固定提交：`392b9ed335f013f131e1c16c00db011725cb7534`（`git clone --depth 1`）
- 许可：Apache License 2.0（见 `apache-tomcat/LICENSE`）
- 适用条件：仅用于核对默认配置文件中的角色、访问限制与 AJP 连接器写法；`conf/tomcat-users.xml` 中的示例账号与 `<must-be-changed>` 为占位，不是有效凭据，不用于真实部署

| 文件（相对本目录） | 用途 |
| --- | --- |
| `apache-tomcat/LICENSE` | Apache-2.0 许可全文 |
| `apache-tomcat/conf/server.xml` | HTTP 与 AJP/1.3 `Connector` 默认配置段 |
| `apache-tomcat/conf/tomcat-users.xml` | `manager-gui`、`manager-script`、`manager-jmx`、`manager-status` 角色说明与注释示例 |
| `apache-tomcat/webapps/manager/META-INF/context.xml` | `RemoteCIDRValve` 回环限制与 `CookieProcessor` 配置 |
| `apache-tomcat/webapps/manager/WEB-INF/web.xml` | `/html/*`、`/text/*`、`/jmxproxy/*`、`/status/*` 的 `auth-constraint` 角色映射 |
