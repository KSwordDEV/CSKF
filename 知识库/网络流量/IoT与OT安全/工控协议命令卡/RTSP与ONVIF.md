# RTSP/ONVIF 摄像头服务只读探测（R-KALI-256）

- 服务：RTSP 流媒体服务与 ONVIF 设备服务只读探测 ｜ 端口：554/tcp、80/tcp、443/tcp ｜ 动作：枚举 RTSP 支持方法、读取流编码/分辨率、发送 ONVIF GetDeviceInformation 只读请求 ｜ 工具：`nmap`（`rtsp-methods`）、`ffprobe`、`curl` ｜ 适用系统与版本：Kali GNU/Linux Rolling（Nmap 7.993，含 `rtsp-methods` 脚本；FFmpeg 9.1 的 `ffprobe`；curl） ｜ 前提：仅限书面授权的摄像头/隔离 IoT 靶场；只做只读方法/流参数/设备信息查询，不修改配置、云台、用户、固件或录像；RTSP 凭据可能出现在进程列表/历史，ONVIF 写入操作禁止 ｜ 占位符：`<TARGET_IP>`、`<STREAM_PATH>`、`<USER>`、`<PASSWORD>`、`<ONVIF_PROBE_XML>` ｜ 证据状态：文档核对

## RTSP 方法枚举

`nmap -Pn -p 554 --script rtsp-methods <TARGET_IP>`
条件：已确认 `<TARGET_IP>` 属于授权摄像头/靶场，554/tcp 可达，需要只读确认 RTSP 服务支持的方法时使用。
作用：`rtsp-methods` 脚本连接 RTSP 服务并输出 `OPTIONS`/`DESCRIBE`/`SETUP`/`PLAY`/`TEARDOWN` 等支持方法；默认查询 `*`，可用 `--script-args rtsp-methods.path=/<STREAM_PATH>` 指定路径；命中方法不等于无需认证或可读取视频。

## RTSP 流参数读取

`ffprobe -v error -rtsp_transport tcp -show_entries 'format=format_name,bit_rate:stream=codec_name,width,height' -of default=noprint_wrappers=1 'rtsp://<USER>:<PASSWORD>@<TARGET_IP>:554/<STREAM_PATH>'`
条件：已有授权测试账号与流路径，需要只读核对编码、分辨率与码率时使用；URL 中的凭据会出现在进程参数与 shell 历史。
作用：用 TCP 传输 RTSP，读取容器格式、码率与视频流的编码/宽高；`-v error` 降低日志噪声，`-show_entries` 限定字段，`-of default=noprint_wrappers=1` 去掉多余包装；失败时检查认证方式、路径、端口与 UDP/TCP 策略。

## ONVIF 设备信息只读请求

`curl --digest --user '<USER>' -H 'Content-Type: application/soap+xml; charset=utf-8' --data-binary @<ONVIF_PROBE_XML> http://<TARGET_IP>/onvif/device_service`
条件：已确认目标为授权 ONVIF 设备、`/onvif/device_service` 可达，且允许使用测试账号做只读设备信息查询时使用。
作用：以 HTTP Digest 认证发送 SOAP 1.2 请求；`<ONVIF_PROBE_XML>` 应为包含 `GetDeviceInformation` 的 SOAP Envelope（ONVIF device.wsdl 命名空间），输出厂商、型号、固件与序列号等设备信息；`--user '<USER>'` 交互输入口令，避免把口令写进命令行。

## 预期输出与失败分支

- `nmap` 报 `Script "rtsp-methods" not found`：当前 Nmap 包未带该脚本或 `--datadir` 路径不对；用 `nmap --script-help rtsp-methods` 核对版本，不要从不明来源下载脚本。
- 554/tcp closed/filtered：`-Pn` 只跳过主机发现，不会绕过防火墙；有些设备改用 8554 等端口，应在授权端口范围内复核，不能把端口关闭当成无摄像头。
- `ffprobe` 返回 401/403/404：认证方式、用户名/口令、URL 编码或流路径不匹配；口令含 `@`/`:`/`/` 时必须百分号编码，失败时不要反复尝试触发锁定。
- `ffprobe` 长时间无输出：UDP 被过滤或摄像头发送异常；先用 `-rtsp_transport tcp`，并在授权环境用 `timeout` 限制运行时间，避免挂起。
- ONVIF 返回 401/400 或 SOAP Fault：`--digest` 只适用于 Digest；若设备仅 Basic/WS-Security，需按厂商文档确认认证方式后再用 `--anyauth`，不要盲目改 XML 或写操作。
- ONVIF XML 错误：确认 SOAP 1.2 Envelope、`GetDeviceInformation` 的 device.wsdl 命名空间和 `/onvif/device_service` 路径；400 常见于命名空间/Content-Type 不匹配。
- 凭据泄露：RTSP URL 与 `curl --user` 可能进入进程列表、shell 历史和代理日志；只使用测试账号，测试后清理历史与抓包文件，不在报告中保留真实口令。
- 自动化边界：`cameradar` 等字典/暴力探测未纳入本卡；如确需使用，必须单独核对授权范围、并发、锁定策略与对设备的负载影响。

## 对应检测观测

- 摄像头/NVR/网关日志：RTSP `OPTIONS`/`DESCRIBE`/`SETUP` 请求、554/tcp 连接、HTTP `/onvif/device_service` 的 401/200 与 SOAP POST；关注非维护窗口、异常源 IP、短时间多路径尝试。
- 网络与端点：`nmap`、`ffprobe`、`curl` 的进程/命令行（RTSP URL 中可能含账号）、554/80/443 连接与 DNS 解析；终端 EDR 可记录工具落地与参数。
- 认证与影响：ONVIF 认证失败、RTSP 401/403、账号锁定或设备告警；只读请求不应改变配置，若出现配置/云台/用户变更应另查写操作。
- ATT&CK：服务与端口发现对应 T1046（Network Service Discovery）；发现结果可为后续设备漏洞验证提供目标，但本卡不执行利用。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在真实摄像头运行 `nmap`/`ffprobe`/`curl`，未读取视频或修改设备。
- Nmap 7.993（Kali 包）与 `scripts/rtsp-methods.nse`（v7.992 标签与 master 同文件，SHA-256 `74B270F19DF1F5BC1889106E5F41904AA587554DB142CD04F3E28E37741263A0`）：脚本类别 `default`/`safe`，用法 `nmap -p 554 --script rtsp-methods <ip>`，输出支持方法。
- FFmpeg 9.1 `ffprobe` 文档：`-show_entries`、`-of`/`-print_format`、`-rtsp_transport` 选项；ONVIF Core/Device Service 的 `GetDeviceInformation` 与 SOAP 1.2 绑定；curl `--digest`/`--data-binary` 文档。
- 取得 2027-01-01 UTC；仅限授权摄像头/隔离 IoT 靶场，其他固件/厂商的认证方式与端点需按设备文档复核。
