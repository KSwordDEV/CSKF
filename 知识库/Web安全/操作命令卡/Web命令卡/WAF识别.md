# WAF 识别与请求计数（R-WEB-15）

- 服务：HTTP 服务 ｜ 端口：`<PORT>` ｜ 动作：识别前置 WAF 指纹并观察探测请求次数 ｜ 工具：`wafw00f` ｜ 适用系统与版本：wafw00f 2.4.2（Kali Linux） ｜ 前提：目标可访问且已获得授权；目标可能没有 WAF 或使用自定义 WAF ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<URL>` ｜ 证据状态：靶场实测

## 入口探测与路径探测

`wafw00f http://<TARGET_IP>:<PORT>/`
条件：需要判断常规入口是否由已知 WAF 前置时使用。
作用：执行通用探测并匹配 WAF 指纹，同时输出探测请求次数；无 WAF 的本地 Flask 服务返回 `No WAF detected by the generic detection`，请求数 7。
`wafw00f http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要针对特定路径、带特定响应头的端点识别 WAF 时使用。
作用：对指定 URL 发送探测请求并比对已知 WAF 签名；带模拟 Cloudflare 响应头的端点返回 `behind Cloudflare (Cloudflare Inc.) WAF`，请求数 2。

## 预期输出与失败分支

- 未匹配到已知指纹时输出 `Generic Detection results:`、`No WAF detected by the generic detection` 与 `Number of requests: <n>`；这只表示通用检测未命中，不代表目标一定没有 WAF。
- 匹配时输出 `The site <URL> is behind <产品名> (<厂商>) WAF.` 与请求次数；本地实验中通过模拟的 `Server: cloudflare`、`CF-RAY` 等响应头触发 Cloudflare 指纹，说明响应头可被伪造或由 CDN 注入。
- 部分 WAF 会对探测请求返回 403、429 或连接重置；若基线请求即被拦截，应降低请求频率并结合正常业务请求复测。
- 目标不可达或端口关闭时可能出现连接错误/超时，需先用 curl 验证基础连通性；HTTPS 证书问题时按 [curl代理与TLS.md](curl代理与TLS.md) 处理。

## 对应检测观测

- WAF 日志与源站访问日志中的探测请求突发（如入口短时间多次异常路径/异常头请求）、wafw00f 的特征请求序列和默认 User-Agent。
- 若目标为 CDN/WAF 代理，源站访问日志可能只看到 WAF 回源请求；需结合 CDN 边缘日志、响应头 `CF-RAY`/`Server` 与请求计数综合判断。
- 同一来源对多个路径重复调用 wafw00f 或随后进行目录/参数枚举，可与 [WAF与CRS](../../WAF与CRS/README.md) 的防护规则命中关联。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 wafw00f 2.4.2（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `wafw00f -h` 核对；wafw00f 为 BSD-3-Clause 许可（以仓库为准）。
