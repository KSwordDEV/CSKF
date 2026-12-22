# sigcheck 与文件信息（R-WTOOL-06）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，sigcheck 2.93。
- 前提：无；输出默认 UTF-16LE，读取时注意编码。
- 占位符：`<TOOL>`、`<FILE>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run4.txt:1-71`、`run1b.txt:111-132`、`run2.txt:467-472`。

## 单文件签名与哈希

```powershell
# 默认：只给签名/公司/描述（默认输出是 UTF-16LE）
& <TOOL>\sigcheck64.exe -accepteula -nobanner C:\Windows\System32\notepad.exe
# -h 加所有哈希（MD5/SHA1/PESHA1/PE256/SHA256/IMP）；-a 加熵与原始文件名
& <TOOL>\sigcheck64.exe -accepteula -nobanner -h -a C:\Windows\System32\notepad.exe
# -c 输出 CSV（便于批量）
& <TOOL>\sigcheck64.exe -accepteula -nobanner -c C:\Windows\System32\notepad.exe | Out-File <OUT>\sig.csv -Encoding Unicode
```

实测（`run4.txt:1-71`）：本机 `C:\Windows\System32\notepad.exe` 实为 Notepad2 4.21.11.3986（用户替换，不是系统原件），`Verified: Unsigned`，`Company: Florian Balmer et al.`，`Description: Notepad2 Text Editor`；`-h` 得到 `MD5 CB97DF0FDD3F5F50DB0DCD89B4C86721`、`SHA1 AF5C0E0E5C63028BFF78F882FC583AE9640ECFAD`、`PESHA1 0016ED27A23B8C4D4C1EA51E0FDF4DDC2224B392`、`PE256 EC63BD559EBD500566A9EEEB9BF63E6EBACFBC1823D4CB11863FB489EB9F29CA`、`SHA256 2CF2946FA55D394E2424A8632EA33A5CF852B06CCD668150E4460B9C3E58952B`、`IMP 56EC30C32587771F82DE1A910675DDEE`，`Entropy 6.593`，`Original Name Notepad2.exe`。CSV 表头（`run4.txt:61-71`）：`Path,Verified,Date,Publisher,Company,Description,Product,Product Version,File Version,Machine Type,MD5,SHA1,PESHA1,PESHA256,SHA256,IMP`。

## 证书存储检查

```powershell
# -t 看证书存储（实测 695 行）
& <TOOL>\sigcheck64.exe -accepteula -nobanner -t | Out-File <OUT>\certs.txt -Encoding Unicode
```

实测（`run1b.txt:118-132`）：输出里出现 `Machine\AuthRoot: Pikachu Test CA RSA Cert Status: Valid`。判读：自定义根证书要核对来源，测试 CA 出现在 `AuthRoot` 是要复核的事件。

## 失败输出与下一分支

- 输出乱码或 PowerShell 打印成 `c : \ w i n ...` → 用 `-Encoding Unicode` 读取文件，或 `-c` 导出 CSV。
- `-q` 模式下没有输出 → 本机实测 `-q` 抑制了版本号打印（`run1b.txt:111-114`）；不要用 `-q` 做批量校验。
- 签名 `Unsigned` 但文件看起来是微软组件 → 核对 `Original Name` 与哈希，可能是被替换/绿色版；不要单凭名字判定。

## 对应检测观测

- 文件哈希与签名在进程创建、文件落地时可由 EDR 采集；黄金路径外签名无效或缺失的二进制值得追查。
- 自定义根证书的增删对应 Registry/证书存储审计事件。

## 来源与许可

- sigcheck 官方文档；本机实测 `run4.txt:1-71`、`run1b.txt:111-132`、`run2.txt:467-472`。
- 项目自行补写，许可 MIT。
