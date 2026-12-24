# Windows 端点攻防

本目录是「Windows」方向下的端点攻防主题，集中存放 Windows 端点侧的攻防机制、命令卡与代码卡资料；当前规划的代码卡承接 [RED-C2X-HANDOFF.md](../../../RED-C2X-HANDOFF.md) 第四、十四节（R-C2X-43–51、226–247），目录与命名遵循 [目录设计](../../../项目文档/目录设计.md)。

## 子目录与入口

- [代码卡](代码卡/README.md)：白加黑与持久化组合代码卡，共 31 张（已交付 9 张、其余 22 张待交付），按 `白加黑/`、`sideload/`、`com/`、`persist/`、`verify/`、`pack/` 分组；涵盖 DLL 侧加载与重定向、导出转发、COM/服务/计划任务/启动项持久化、PE 元数据与自签验签，以及验证、打包与清理脚本。后续机制正文、命令卡等子目录入库后再在本页登记。

## 相邻主题

- [Windows 方向总目录](../README.md)
- [检测响应 / 免杀与终端规避](../../检测响应/免杀与终端规避/README.md)
- [网络流量 / 控制通道与远程任务](../../网络流量/控制通道与远程任务/README.md)

## 来源与许可

本页目录说明基于 [RED-C2X-HANDOFF.md](../../../RED-C2X-HANDOFF.md) 的规划整理；原创部分采用 MIT 许可，取得日期 2026-12-22。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [Windows令牌与对象权限](Windows令牌与对象权限/README.md)：用户令牌、完整性级别、特权、ACL和继承如何决定进程、文件、注册表及服务访问？
- [Windows服务与IPC](Windows服务与IPC边界/README.md)：服务身份、命名管道、RPC、COM及管理接口如何认证调用方；模拟、权限检查和服务账户如何配合？
- [软件安装、更新与加载](安装更新与加载权限/README.md)：安装程序、更新器、插件和库加载使用哪些目录及账户；写权限、搜索路径和更新阶段如何对应？
- [Linux文件、挂载与IPC](Linux文件挂载与IPC/README.md)：文件描述符、符号链接、命名空间、挂载传播、Unix socket和共享内存各自有什么访问边界？
- [LSM与服务沙箱配置](LSM与服务沙箱/README.md)：SELinux、AppArmor、seccomp和systemd限制各自控制什么；默认策略、例外与业务兼容如何记录？
- [UAC 绕过与提权机制](UAC绕过机制/README.md)：auto-elevating COM/EXE、fodhelper、computerdefaults、sdclt、silentcleanup、CMSTPLUA、ICMLuaUtil、UIAccess、完整性级别与白名单；失败条件与日志。
- [令牌、特权与访问控制](令牌与特权/README.md)：令牌类型、完整性级别、SeDebugPrivilege/SeTakeOwnership/SeBackup/SeRestore/SeImpersonate/SeAssignPrimaryToken、ACL、继承与所有权。
- [COM、RPC 与 ALPC](COM_RPC与ALPC/README.md)：COM 激活、AppID、DCOM 配置、RPC 接口、ALPC 端口、命名管道、身份验证、模拟与安全描述符。
- [AppLocker、WDAC 与代码完整性](AppLocker与WDAC/README.md)：AppLocker 规则、WDAC 策略、CI 策略、Smart App Control、CIG、签名、白名单绕过与版本差异。
- [Windows Defender 与安全中心](Defender与安全中心/README.md)：实时保护、排除项、篡改保护、受控文件夹访问、ASR、云保护、扫描接口、更新机制、配置与日志。
- [Credential Guard、VBS、HVCI 与 TPM](CredentialGuard与VBS/README.md)：虚拟化安全、HVCI、Credential Guard、VBS、TPM、BitLocker、Secure Boot 的启用条件、影响与已知绕过/配置差异。
- [Windows Hello、FIDO2 与 passkeys](WindowsHello与FIDO/README.md)：生物识别、TPM 绑定、PIN、WebAuthn、凭据提供程序、密钥存储、设备注册与企业策略。
- [事件日志与注册表取证](事件日志与注册表取证/README.md)：EVTX、Security/System/Application、Windows 事件转发、注册表 hive、事务日志、LastWriteTime、AmCache、Prefetch、ShimCache、USN。
- [DLL 搜索顺序与侧加载](DLL搜索顺序与侧加载/README.md)：DLL search order、KnownDLLs、App Paths、PATH、manifest、签名、安装目录权限、搜索路径劫持与版本差异。
- [Windows 更新、MSI 与安装器](更新与安装器攻击面/README.md)：MSI、MSP、Windows Update、WSUS、Intune、软件分发、更新器、服务账户、临时目录、回滚与权限。

<!-- red-candidate-topics:end -->

<!-- kb-navigation:start -->

- [Windows凭据存储/](Windows凭据存储/README.md)
- [Windows容器/](Windows容器/README.md)
- [Windows枚举/](Windows枚举/README.md)
- [代码卡/](代码卡/README.md)

<!-- kb-navigation:end -->
