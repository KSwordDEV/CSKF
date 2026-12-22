# certutil 与 bitsadmin（R-WTOOL-14）

- 服务：Windows 内置证书/哈希工具 `certutil` 与 BITS 后台传输服务（`bitsadmin`） ｜ 端口：—（BITS 传输走 HTTP/HTTPS 出站） ｜ 动作：计算文件哈希、查看 URL 缓存、解码十六进制文件；列出 BITS 传输任务 ｜ 工具：`certutil`、`bitsadmin` ｜ 适用系统与版本：Windows 10/11；BITSADMIN 3.0（随系统版本，较新系统已标记弃用但通常仍可用） ｜ 前提：`certutil -hashfile` 无权限要求；`bitsadmin /list` 需管理员；`certutil -urlcache` 只显示当前用户的缓存 ｜ 占位符：`<FILE>`、`<OUT>`、`<URL>`、`<USER>` ｜ 证据状态：靶场实测

## certutil：哈希、缓存、解码

`certutil -hashfile <FILE> SHA256`
条件：需要核对文件完整性、与来源公布值比对时使用；普通用户可执行。
作用：`-hashfile` 按指定算法（此处 `SHA256`）计算并输出哈希；不要只比对 MD5。
`certutil -urlcache *`
条件：需要查看当前用户的 URL 缓存条目（下载痕迹、CRL/OCSP 缓存等）时使用。
作用：`-urlcache` 列出缓存项，`*` 表示全部；输出可能出现 `Visited: <USER>@https://...` 形式的访问记录，只作线索。
`certutil -decodehex <FILE> <OUT> 32`
条件：已知输入是十六进制文本、要还原为二进制文件时使用；输入文件必须存在。
作用：`-decodehex` 把十六进制文本解码写入 `<OUT>`，最后一个参数 `32` 为行宽。

## bitsadmin：传输任务

`bitsadmin /list /verbose`
条件：管理员会话下列出当前用户的 BITS 传输任务及详细进度。
作用：`/list` 列出任务，`/verbose` 展开每个任务的详情（状态、字节进度、远端 URL 等）。

## 预期输出与失败分支

- `-hashfile <FILE> SHA256` 输出哈希值一行与 `CertUtil: -hashfile 命令成功完成。`，rc=0；应与 `Get-FileHash` 或 `sigcheck -h` 的 SHA256 一致。
- `-urlcache *` 每行一条缓存记录（URL 与类型/时间），条目数随系统更新、浏览器与下载活动变化；常见系统更新、CRL/OCSP 与下载缓存，异常 URL 或 `Visited:` 记录要复核来源。
- `-decodehex` 在输入不存在时报 `DecodeFile 返回了 系统找不到指定的文件。 0x80070002` → 先核对输入路径与参数顺序（`infile outfile` 后跟可选行宽）。
- `bitsadmin /list /verbose` 非提权报 `Unable to enum jobs - 0x80070005 拒绝访问。`；管理员会话会列出任务，常见系统更新器任务（如 `Edge Component Updater`、`Chrome Component Updater` 等）状态为 `TRANSFERRED`，失败任务显示 `ERROR`。
- 判读：BITS 是合法下载通道，攻击者也会用它做下载与持久化（`bitsadmin /transfer`、`/addfile`）；任务数与状态随主机活动变化。

## 对应检测观测

- 命令行出现 `certutil -urlcache -split -f <URL> <OUT>` 是常见的下载用法；`certutil -decode`/`-decodehex` 也常用于还原落地载荷。
- BITS 任务创建在 `Microsoft-Windows-BITS-Client/Operational` 日志与 4688 中可见。

## 来源与许可

- Microsoft `certutil`、`bitsadmin` 官方文档与帮助输出。
- 项目自行补写，许可 MIT。
