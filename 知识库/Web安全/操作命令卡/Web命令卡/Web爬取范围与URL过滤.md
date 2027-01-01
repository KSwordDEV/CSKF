# katana 爬取范围与 URL 过滤（R-KALI-679）

- 服务：Web 爬取范围控制、URL 正则过滤与扩展名输出筛选 ｜ 端口：80/443（`<TARGET_URL>` 指定的自定义端口同） ｜ 动作：限定同根域或自定义 URL 范围爬取，排除登出/删除路径，按扩展名筛选输出，评估 `-ns` 的范围扩大 ｜ 工具：`katana`（v1.9.0） ｜ 适用系统与版本：Linux x86-64；katana v1.9.0（tag `v1.9.0`，提交 `886ef331`） ｜ 前提：仅对书面授权目标爬取；`-ns` 关闭主机默认范围且可能跟进外部主机；`-e` 只排除启动输入，`cdn` 值在 v1.9.0 为空操作；`-do` 只在有范围时输出越界 URL、不访问 ｜ 占位符：`<TARGET_URL>`、`<DOMAIN>`、`<OUT_FILE>` ｜ 证据状态：文档核对

## 同根域与 URL 正则

`katana -u <TARGET_URL> -cs '.*<DOMAIN>.*' -cos '/(logout|delete)/' -fs rdn -em php,html,js,none -silent -o <OUT_FILE>`
条件：需要保持注册域及子域范围、只跟进授权 URL，并排除登出/删除路径时使用；`-em` 的 `none` 用于保留无扩展名页面。
作用：`-fs rdn` 限定注册域及子域，`-cs` 只跟进匹配正则的 URL，`-cos` 优先排除越界/危险路径，`-em` 白名单筛选输出扩展名；`-em` 存在时 `-ef` 不生效。

## 越界输出与范围扩大

`katana -u <TARGET_URL> -fs rdn -do -silent -o <OUT_FILE>`
条件：保持 rdn 主机范围，需要记录页面引用的外部 URL 但不访问它们时使用。
作用：`-do` 把 out-of-scope URL 写入输出并跳过入队，只用于发现外部引用，不会请求这些地址；不要把它当放宽范围的开关。

`katana -u <TARGET_URL> -ns -cs 'https?://<DOMAIN>/.*' -silent -o <OUT_FILE>`
条件：仅当书面授权覆盖跨主机/第三方资源，且确实需要突破同根域范围时使用；`-ns` 会访问所有匹配 `-cs` 的发现主机。
作用：`-ns` 跳过主机范围校验，但仍执行 `-cs/-cos` URL 规则；锚定 `https?://<DOMAIN>/.*` 可把可访问面钉在授权域；不写 `-cs` 时 `-ns` 会跟进所有发现主机，`-e` 不能兜底。

## 预期输出与失败分支

- `-cs` 匹配完整 URL 字符串（含 query），`.*<DOMAIN>.*` 可能命中“查询串里带域名的外部 URL”；在没有 `-ns` 时主机范围仍会挡下，但 `-ns` + 松散正则会真实扩大请求面。应使用 `https?://<DOMAIN>/.*` 这类锚定写法。
- `-cos` 先于 `-cs` 判断，越界规则优先；`/(logout|delete)/` 只匹配路径片段，大小写和实际路径需按站点调整。
- `-ns` 只跳过 DNS/主机范围，`-cs/-cos` 仍生效；`-do` 在 `-ns` 下没有“越界”可输出，因为所有主机都被视为在范围内。需要外部引用清单时保留 `-fs rdn` 并单用 `-do`。
- `-e` 只对启动输入做主机排除（`Skipping excluded host`），不会拦截爬取过程中发现的链接；`cdn` 值在 v1.9.0 被直接跳过，`private-ips`/CIDR 也只作用于初始输入。不要用 `-e` 作为 `-ns` 的安全边界。
- `-fs dn` 是域名关键字子串匹配，可能纳入相似域；`fqdn` 只匹配完全相同主机；自定义正则按整主机名匹配；默认 `rdn` 有标签边界，通常更安全。
- `-em` 是输出白名单，给了它就不再应用 `-ef`；不含 `none` 时无扩展名页面（大量目录/路由页）不会出现在输出中，但爬虫仍可能访问过它们。
- `-ef` 只在没有 `-em` 时生效，和默认 denylist 一起过滤输出；两者都不阻止请求，只是不写结果。需要减少请求面时用 `-cos`、`-fs`、`-mdp`（单域页数上限）而不是扩展名过滤。
- `-cs` 或自定义 `-fs` 正则编译失败会启动报错；正则需用单引号包住，避免 shell 展开 `*`、`$`。
- 带认证爬取时不要跟随登出链接；`-cos` 可排除 logout/signout，避免会话被主动终止。标准引擎以 GET 为主，不执行表单提交。

## 对应检测观测

- 限定 `rdn` 时请求应集中在注册域及子域；`-do` 只会额外写出外部 URL，不应对其发起 DNS/HTTP 请求。
- `-ns` 会把爬取扇出到发现的外部主机，DNS/HTTP 日志表现为从初始目标向第三方域的连续请求；应能按授权清单核对。
- `-e` 跳过的初始主机会打印 `Skipping excluded host`（`-silent` 下可能不可见），但已发现链接不受其约束；检测侧不能以启动参数推断完整请求范围。
- `-em/-ef` 只影响输出，缺失某个扩展名不代表未请求；需要流量证据时看代理/服务端日志。
- 本机：`<OUT_FILE>` 中的 out-of-scope 记录带错误标记，不能当作已访问证据；输出与抓取范围分别核对。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 katana，未对真实目标爬取。
- katana v1.9.0（tag `v1.9.0`，提交 `886ef331c50a312f4494e4835aa5acf3614986c4`，MIT）：`cmd/katana/main.go` 的 `-cs/-cos/-fs/-ns/-do/-e/-em/-ef` 定义；`pkg/utils/scope/scope.go` 的 in/out scope 优先级与 `dn/rdn/fqdn` 语义；`pkg/engine/common/base.go` 的越界输出与不入队逻辑；`pkg/utils/extensions/extensions.go` 的 `-em` 白名单/`-ef` 过滤与默认 denylist；`internal/runner/executer.go` 的 `-e` 仅校验初始输入；`pkg/types/crawler_options.go` 的范围校验入口。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的目标与爬取范围。
