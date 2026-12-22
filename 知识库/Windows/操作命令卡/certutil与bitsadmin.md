# certutil 与 bitsadmin（R-WTOOL-14）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，BITSADMIN 3.0。
- 前提：`certutil -hashfile` 无权限要求；`bitsadmin /list` 需管理员。
- 占位符：`<FILE>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:467-513`、`run7.txt:103-121`。

## certutil：哈希、缓存、解码

```powershell
certutil -hashfile C:\Windows\System32\notepad.exe SHA256
certutil -urlcache *
certutil -decodehex <FILE> <OUT> 32
```

实测（`run2.txt:467-472`）：`-hashfile ... SHA256` 输出 `2cf2946fa55d394e2424a8632ea33a5cf852b06ccd668150e4460b9c3e58952b`，与 `sigcheck -h` 的 SHA256 一致。`-urlcache *`（`run2.txt:473-495`）540 行，含 `pan.baidu.com`、Visual Studio、OCSP/CRL URL、`Visited: Administrator@https://...` 等。`-decodehex` 在本机报 `DecodeFile 返回了 系统找不到指定的文件。 0x80070002`（`run2.txt:496-501`），说明输入文件路径不存在时要先核对。

## bitsadmin：传输任务

```powershell
bitsadmin /list /verbose
```

实测：非提权报 `Unable to enum jobs - 0x80070005 拒绝访问。`（`run2.txt:502-513`）；管理员会话（`run7.txt:103-121`）列出 15 个任务，主要是 `Edge Component Updater`（`TRANSFERRED 1 / 1 20795 / 20795`）、`Chrome Component Updater`、`VsBitsDownloadJob - 854242436`（`3092480 / 3092480`），其中 1 个为 `ERROR`。判读：BITS 是合法下载通道，攻击者也会用它做持久化下载（`bitsadmin /transfer`、`/addfile`）。

## 失败输出与下一分支

- `-decodehex` 报 `0x80070002` → 检查输入文件是否存在、输出参数顺序（`infile outfile` 后跟可选偏移）。
- `bitsadmin` 拒绝访问 → 管理员会话重试。
- 想校验下载文件的完整性 → `certutil -hashfile <文件> SHA256` 后与来源公布值对比；不要只比对 MD5。

## 对应检测观测

- 命令行里出现 `certutil -urlcache -split -f <URL> <本地路径>` 是常见凭据/LOLBin 下载用法；`certutil -decode` 也常用于解码落地载荷。
- BITS 任务创建在 `Microsoft-Windows-BITS-Client/Operational` 日志与 4688 中可见。

## 来源与许可

- Microsoft certutil/bitsadmin 参考；本机实测 `run2.txt:467-513`、`run7.txt:103-121`。
- 项目自行补写，许可 MIT。
