# sigcheck 与文件信息（R-WTOOL-06）

- 服务：Windows 可执行文件签名、哈希与证书存储检查（sigcheck） ｜ 端口：— ｜ 动作：查看单文件签名/版本/哈希、导出 CSV、枚举本机证书存储 ｜ 工具：`sigcheck64.exe` ｜ 适用系统与版本：Windows 10/11；Sysinternals Sigcheck 2.x（核对 2.93） ｜ 前提：无需管理员；输出默认为 UTF-16LE，读取或重定向时注意编码 ｜ 占位符：`<TOOL>`、`<FILE>`、`<OUT>` ｜ 证据状态：靶场实测

## 单文件签名与哈希

`& <TOOL>\sigcheck64.exe -accepteula -nobanner <FILE>`
条件：快速查看单个文件的签名状态、发布者、描述与版本时使用。
作用：默认输出 `Verified`（`Signed`/`Unsigned` 等）、`Company`、`Description`、`Product`、`File version` 等字段；默认文本为 UTF-16LE。
`& <TOOL>\sigcheck64.exe -accepteula -nobanner -h -a <FILE>`
条件：需要哈希值或更完整的文件属性时使用。
作用：`-h` 输出 `MD5`、`SHA1`、`PESHA1`、`PE256`、`SHA256`、`IMP` 哈希；`-a` 显示扩展版本信息（含 `Entropy` 与 `Original Name` 等）。
`& <TOOL>\sigcheck64.exe -accepteula -nobanner -c <FILE> | Out-File <OUT>\sig.csv -Encoding Unicode`
条件：需要 CSV 便于批量处理时使用。
作用：`-c` 以逗号分隔 CSV 输出，`-Encoding Unicode` 与工具默认的 UTF-16LE 编码一致，避免乱码。

## 证书存储检查

`& <TOOL>\sigcheck64.exe -accepteula -nobanner -t * | Out-File <OUT>\certs.txt -Encoding Unicode`
条件：需要枚举本机证书存储（发现自定义根证书、测试 CA）时使用。
作用：`-t` 转储指定证书存储内容，`*` 表示全部存储（默认机器存储，`-tu` 查用户存储）；输出行数随系统证书数量变化。

## 预期输出与失败分支

- 单文件输出的 `Verified` 为 `Signed`、`Unsigned` 或证书链错误文本；另含 `Publisher`/`Company`、`Description`、`Product`、`File Version`、`Original Name`、`Running`、`Loaded` 等字段。
- `-h` 每个算法一行（`MD5 <值>`、`SHA1 <值>`、`PESHA1`、`PE256`、`SHA256`、`IMP`）；同一文件的 SHA256 应与 `certutil -hashfile <FILE> SHA256` 的结果一致（见 [certutil与bitsadmin.md](certutil与bitsadmin.md)）。
- `-c` CSV 表头：`Path,Verified,Date,Publisher,Company,Description,Product,Product Version,File Version,Machine Type,MD5,SHA1,PESHA1,PESHA256,SHA256,IMP`。
- 判读：系统目录下的组件若 `Verified` 为 `Unsigned`、`Company` 非 Microsoft 或 `Original Name` 与文件名不符，说明文件可能被替换或为第三方替换版，不要只凭文件名判定。
- `-t` 输出形如 `Machine\AuthRoot: <主体> Cert Status: Valid`；`Machine\AuthRoot` 等存储下出现未知 CA 或名称含 `Test CA` 的自定义根证书且状态为 `Valid`，属要复核的事件。
- 输出乱码或 PowerShell 打印成 `c : \ w i n ...` → 按 UTF-16 读取文件（`-Encoding Unicode`），或改用 `-c` 导出 CSV。
- `-q`（静默）在部分版本下会抑制版本行输出 → 不要用 `-q` 做批量校验，改用 `-nobanner`。
- 失败分支：`Unsigned` 但文件看起来是系统组件 → 核对 `Original Name` 与哈希，可能是被替换或绿色版；不要单凭名字判定。

## 对应检测观测

- 文件哈希与签名在进程创建、文件落地时可由 EDR 采集；黄金路径外签名无效或缺失的二进制值得追查。
- 自定义根证书的增删对应 Registry/证书存储审计事件。

## 来源与许可

- Sigcheck 官方文档（`-h`、`-a`、`-c`、`-t`、`-nobanner` 等开关）。
- 项目自行补写，许可 MIT。
