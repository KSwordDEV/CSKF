# 上游原文清单（BeEF 浏览器利用框架）

取得时间：2026-12-24。所有文件均为按固定提交复制的原文，未改写、未启动框架；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## beefproject/beef

- 来源 URL：https://github.com/beefproject/beef
- 固定提交：`3edbaec9f14e3a951cf7ca971292e494fa6d9991`（`git clone --depth 1`）
- 版本：`VERSION` 文件为 `0.6.0.0`（与 `config.yaml` 中 `beef.version` 一致）
- 许可：GNU GPL v2 with clarifications and exceptions（见 `beef/doc/COPYING`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态摘录挂钩脚本、会话标识与子网限制逻辑，用于授权靶场部署核对与检测侧观测；`config.yaml` 中的默认账号口令为上游示例值，本库不复述为可用凭据，真实部署须更换并限制监听网段

| 文件（相对本目录） | 用途 |
| --- | --- |
| `beef/doc/COPYING` | 许可全文与例外条款 |
| `beef/config.yaml` | 版本、凭据占位、挂钩/管理界面子网限制与扩展加载配置 |
| `beef/core/main/client/beef.js` | `BeefJS` 命名空间与命令/组件注册 |
| `beef/core/main/client/session.js` | `beef.session` 会话 ID 生成与 evercookie 持久化 |
| `beef/core/main/client/init.js` | `beef_init()` 启动与 `onpopstate`/`onclose` 钩子 |
| `beef/core/main/handlers/hookedbrowsers.rb` | `HookedBrowsers` 路由、`permitted_hooking_subnet` 与 `excluded_hooking_subnet` 校验 |
| `beef/core/main/handlers/commands.rb` | `Commands#setup` 的 `cid`、`beefhook`、`results` 参数校验与结果写库 |
