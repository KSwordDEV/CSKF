# 后渗透命令卡

本目录收录 RED-HANDOFF 第二十四节 `R-POST-01..28` 拆出的场景卡：一张卡对应一个服务或对象的一个动作，卡内并列该场景的命令单元。卡片统一使用 `<TARGET_IP>`、`<USER>`、`<PASS>`、`<HASH>`、`<TICKET>`、`<DOMAIN>`、`<DOMAIN_SID>` 等占位符，不写真实目标、凭据与运行记录；命令依据隔离靶场实测与官方文档核对整理，具体选项以各工具 `--help`/man 为准。

## 索引

| 编号 | 场景卡 | 服务与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-POST-01 | [环境确认.md](环境确认.md) | Windows 主机会话：身份、特权、网络与会话基线 | 靶场实测 |
| R-POST-02 | [主机测绘.md](主机测绘.md) | Windows 主机：硬件、网络、监听、进程与软件清单 | 靶场实测 |
| R-POST-03 | [补丁与配置.md](补丁与配置.md) | Windows 更新、Defender、防火墙与审计策略核对 | 靶场实测 |
| R-POST-04 | [域关系确认.md](域关系确认.md) | 域/工作组与 Kerberos：组、SID、域控与信任查询 | 靶场实测 |
| R-POST-05 | [本地凭据收集.md](本地凭据收集.md) | Windows 本地凭据：SAM/LSA、DPAPI、cmdkey 与权限前提 | 靶场实测 |
| R-POST-06 | [LSASS转储变体.md](LSASS转储变体.md) | LSASS 转储：procdump、comsvcs MiniDump 与权限分支 | 靶场实测 |
| R-POST-07 | [DPAPI与浏览器.md](DPAPI与浏览器.md) | DPAPI 与浏览器凭据存储：位置、加密与解密前提 | 靶场实测 |
| R-POST-08 | [凭据文件.md](凭据文件.md) | 文件凭据：unattend.xml、web.config、历史记录与密钥文件 | 靶场实测 |
| R-POST-09 | [云CLI凭据.md](云CLI凭据.md) | 云 CLI 与会话凭据缓存：aws/az/gcloud/kube/docker 路径核对 | 靶场实测 |
| R-POST-10 | [令牌模拟.md](令牌模拟.md) | Windows 令牌与会话：特权、模拟与 runas 前提 | 靶场实测 |
| R-POST-11 | [本机凭据搜索.md](本机凭据搜索.md) | 本机配置与文本：findstr、Select-String 与注册表关键词搜索 | 靶场实测 |
| R-POST-12 | [凭据分类.md](凭据分类.md) | 凭据材料：口令、哈希、票据、证书与 API Key 的能力映射 | 靶场实测 |
| R-POST-13 | [数据打包外传.md](数据打包外传.md) | 打包、编码、分块、校验；Base64、7z 加密、gpg、unzip、curl/copy/rclone 上传（R-KALI-195 补写） | 靶场实测；文档核对（R-KALI-195 补写） |
| R-POST-13 | [数据打包外传.md](数据打包外传.md) | 打包、编码、分块、校验与传输准备 | 靶场实测 |
| R-KALI-194 | [Linux出站传输与临时共享.md](Linux出站传输与临时共享.md) | curl PUT/POST/多部分上传与下载、scp/sftp/rsync、php -S 与 impacket SMB 临时共享 | 文档核对 |
| R-POST-14 | [Windows持久化.md](Windows持久化.md) | Run 键、服务、计划任务、WMI 订阅的创建与回滚 | 靶场实测 |
| R-POST-15 | [COM与DLL劫持.md](COM与DLL劫持.md) | COM 注册与 DLL 搜索顺序：可写目录与服务路径核对 | 靶场实测 |
| R-POST-16 | [后门账户.md](后门账户.md) | 本地账户、管理员组与 OpenSSH authorized_keys | 靶场实测 |
| R-POST-17 | [Linux持久化.md](Linux持久化.md) | systemd、cron、shell 启动、ld.so.preload、SSH 与 PAM | 靶场实测 |
| R-POST-18 | [域权限维持.md](域权限维持.md) | 目录 ACL、DCSync、票据维持、Skeleton Key 与 Shadow Credentials | 文档核对 |
| R-POST-19 | [票据管理.md](票据管理.md) | Kerberos 票据生成、格式转换、检查与清理 | 靶场实测 |
| R-POST-20 | [内网侦察.md](内网侦察.md) | 路由、ARP、端口探测与网段判断 | 靶场实测 |
| R-POST-21 | [横向执行记录.md](横向执行记录.md) | SMB/WinRM/SSH 通道验证与执行记录模板 | 靶场实测 |
| R-POST-22 | [C2通道测试.md](C2通道测试.md) | HTTP/TCP/DNS 出站连通性与通道选择 | 靶场实测 |
| R-POST-23 | [数据定位.md](数据定位.md) | 按扩展名、关键词与修改时间定位目标文件 | 靶场实测 |
| R-POST-24 | [数据打包.md](数据打包.md) | tar/zip/7z/robocopy/Compress-Archive 打包与校验 | 靶场实测 |
| R-POST-25 | [清理回滚.md](清理回滚.md) | 按创建逆序删除测试项并核对残留 | 靶场实测 |
| R-POST-26 | [会话撤收.md](会话撤收.md) | 结束进程、释放端口、退出会话与残留核对 | 靶场实测 |
| R-POST-27 | [后渗透报告.md](后渗透报告.md) | 时间线、操作清单、证据与未复现项模板 | 文档核对 |
| R-POST-28 | [检测联动.md](检测联动.md) | 后渗透动作的事件 ID、字段与审计前提映射 | 靶场实测 |

## 判读要点

- 后渗透命令按「环境确认 → 凭据获取 → 持久化/横向 → 清理撤收」顺序组织，单卡可独立使用。
- 非管理员（Medium 完整性）下服务创建、计划任务创建、Security 日志读取与 `auditpol` 都会失败；这些分支同样要记录，不能当成「无痕迹」。
- 凭据类材料（哈希、票据、密钥）与持久化测试项验证后立即清理，报告中只写占位符。
- 事件 ID 与审计前提一一对应：未开启审核策略时，相关操作不能声称可检测。
- R-KALI-195 补写中，7z 用 `-mhe=on` 加密文件头；gpg 2.4 非交互需 `--pinentry-mode loopback` 配合 `--passphrase-file`；unzip 6.0 不支持 AES 加密 zip；`base64 -w0`、`curl.exe -F`（multipart POST）与 `-T`（PUT）、`copy` 到 UNC 与 `rclone copy` 的上传语义各不相同。
- Linux 出站卡区分 curl `-T`（PUT）、`--data-binary`（POST 原始体）与 `-F`（multipart）；scp 端口用大写 `-P`，`-O` 才回退旧 SCP 协议；rsync 源路径末尾 `/` 决定是否多一层目录；`php -S` 与 `impacket-smbserver` 只作临时共享，结束即停止并清理。

## 相关目录

- 上级：[凭据获取与身份攻击](../README.md)
- 同方向命令卡：[凭据命令卡](../命令卡/凭据命令卡/README.md)、[提权命令卡](../命令卡/提权命令卡/README.md)、[身份命令卡](../命令卡/身份命令卡/README.md)
- Linux：[Linux 攻击面命令卡](../../../Linux/Linux攻击面/命令卡/README.md)、[Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)
- 任务来源：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；命令依据隔离靶场中 Windows PowerShell/cmd 与 Kali WSL 工具的实测输出及官方文档核对整理。
- `数据打包外传.md` 的 R-KALI-195 补写（`文档核对`）依据 Kali `coreutils 9.12-0.3`、`7zip 26.06+dfsg-1`、`gzip 1.14-1`、`gpg 2.4.9-9`、`unzip 6.0-32`、`curl 8.24.0-1`、`rclone 1.75.2-2` 的 man 页与 7zip 源码核对，Windows `copy`/`curl.exe` 依据 Microsoft 文档；原靶场实测段落未改动。
- `Linux出站传输与临时共享.md`（R-KALI-194）为文档核对补写：依据 Kali `curl 8.24.0-1`、`openssh-client 10.6p2-1`、`rsync 3.5.2+ds1-2`、`php8.4-cli 8.4.28-3`、`python3-impacket 0.13.1-1` 的 man 页与 `smbserver.py` 源码，未对真实远端执行上传或启动共享。

<!-- kb-navigation:start -->

- [C2通道测试.md](C2通道测试.md)
- [COM与DLL劫持.md](COM与DLL劫持.md)
- [DPAPI与浏览器.md](DPAPI与浏览器.md)
- [LSASS转储变体.md](LSASS转储变体.md)
- [Linux出站传输与临时共享.md](Linux出站传输与临时共享.md)
- [Linux持久化.md](Linux持久化.md)
- [Windows持久化.md](Windows持久化.md)
- [主机测绘.md](主机测绘.md)
- [云CLI凭据.md](云CLI凭据.md)
- [令牌模拟.md](令牌模拟.md)
- [会话撤收.md](会话撤收.md)
- [内网侦察.md](内网侦察.md)
- [凭据分类.md](凭据分类.md)
- [凭据文件.md](凭据文件.md)
- [后渗透报告.md](后渗透报告.md)
- [后门账户.md](后门账户.md)
- [域关系确认.md](域关系确认.md)
- [域权限维持.md](域权限维持.md)
- [数据定位.md](数据定位.md)
- [数据打包.md](数据打包.md)
- [数据打包外传.md](数据打包外传.md)
- [本地凭据收集.md](本地凭据收集.md)
- [本机凭据搜索.md](本机凭据搜索.md)
- [检测联动.md](检测联动.md)
- [横向执行记录.md](横向执行记录.md)
- [清理回滚.md](清理回滚.md)
- [环境确认.md](环境确认.md)
- [票据管理.md](票据管理.md)
- [补丁与配置.md](补丁与配置.md)

<!-- kb-navigation:end -->
| R-POST-23 | [数据定位.md](数据定位.md) | 按扩展名、关键词与修改时间定位；大小写不敏感文件名、私钥/历史与常见凭据文件（R-KALI-193 补写） | 靶场实测；文档核对（R-KALI-193 补写） |
- 数据定位补写（R-KALI-193）：`find -xdev` 不跨挂载点，`-iname` 忽略大小写，`-o` 条件要用 `\( \)` 分组；`grep -ri` 接 `head` 的 141 属管道现象，退出码 0/1/2 分别表示命中/无命中/出错；`/etc/passwd` 不含口令哈希，`/etc/shadow` 仅 root 可读。
- `数据定位.md` 的 R-KALI-193 补写（`文档核对`）依据 Kali `findutils 4.11.0-3`（`find.1`）、`grep 3.12-1`（`grep.1`）与 `coreutils 9.12` 核对，未在真实主机执行扫描；原靶场实测段落未改动。
| R-POST-25 | [清理回滚.md](清理回滚.md) | 按创建逆序删除测试项并核对残留；自建文件 shred/删除证据与 shell 历史边界（R-KALI-196 补写） | 靶场实测；文档核对（R-KALI-196 补写） |
- 清理回滚补写（R-KALI-196）：`shred` 只在就地覆盖的存储上接近不可恢复，日志/COW/压缩/网络文件系统、RAID、快照、SSD 与备份都可能留副本；`history -c` 只清当前 shell 内存，`history -w` 才覆盖历史文件且需 `HISTFILE` 已设置；审计与系统日志不得为清理而删除。
- `清理回滚.md` 的 R-KALI-196 补写（`文档核对`）依据 Kali `coreutils 9.12-0.3`（`shred.1`）与 `bash 5.3-4+b1`（`bash.1`）核对，未在真实主机执行清理；原靶场实测段落未改动。
