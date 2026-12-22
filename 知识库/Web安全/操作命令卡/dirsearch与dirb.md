# dirsearch 与 dirb（R-WEB-11）

- 服务：HTTP Web 站点（目录与文件） ｜ 端口：HTTP `<PORT>` ｜ 动作：字典驱动的目录与文件枚举 ｜ 工具：`dirsearch`、`dirb` ｜ 适用系统与版本：dirsearch 0.4.x（核对 0.4.4，Kali Rolling 2026.3）；dirb（Kali 自带，文档核对） ｜ 前提：目标 HTTP 可访问；准备字典 `<WORDLIST>` ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<WORDLIST>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## dirsearch

`dirsearch -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -t 5 --no-color -q`
条件：需要快速筛出目标存在的路径并只保留命中时使用；省略 `-w` 则用内置字典。
作用：-u 指定目标，-w 自定义字典，-t 5 限制线程，--no-color 去掉 ANSI 着色，-q 只输出命中结果。

命中行形如 `[hh:mm:ss] 200 -    8B - http://<TARGET_IP>:<PORT>/<路径>`；状态码为 200/302/401/405 等，`302` 行尾 `-> /` 表示跳转目标。

判读要点：dirsearch 默认按响应体大小排除「所有请求同一大小」的误报；结果按发现顺序输出、没有排序，需按状态码分类整理。

## dirb（文档核对，未在靶场运行）

`dirb http://<TARGET_IP>:<PORT>/ <WORDLIST> -S -r -o <OUTFILE>`
条件：使用 dirb 做静默、不递归的目录枚举并保存输出时使用。
作用：-S 静默不显示 404，-r 不递归，-o 写输出文件。

`dirb` 使用内置字典 `/usr/share/dirb/wordlists/`，参数与 dirsearch 不同：`-X` 追加扩展名，`-a` 指定 User-Agent。具体参数以 `dirb -h` 为准。

## 预期输出与失败分支

- 结果为空但目标有响应：确认服务端是否对 404 返回 200（统一错误页）。
- 报 `connect ECONNREFUSED`：端口不可达或服务已停止。
- 命中 405/401 的路径要分别验证：405 可能只是方法限制，401 需认证。

## 对应检测观测

- 与 ffuf/gobuster 相同：短时间高频 404/401；可对照 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md) 中的 http 规则。

## 来源与许可

- 项目自行补写，MIT 许可；dirsearch 0.4.4（Kali Rolling 2026.3）在授权靶场核对，dirb 部分为文档核对；dirsearch 为 MIT 许可，dirb 为 GPL 许可。
