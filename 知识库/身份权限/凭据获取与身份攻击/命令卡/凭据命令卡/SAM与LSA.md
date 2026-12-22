# SAM 与 LSA 机密（R-CRD-02）

- 服务：Windows SAM / SECURITY 注册表配置单元与 LSA 机密 ｜ 端口：— ｜ 动作：用 `reg save` 导出 SAM、SYSTEM、SECURITY 配置单元，并离线解析本地账户哈希与 LSA 机密 ｜ 工具：`reg`、`pypykatz` ｜ 适用系统与版本：Windows 10/11（管理员高完整性会话）；pypykatz 0.6.x ｜ 前提：管理员会话可 `reg save` 导出 `HKLM\SAM`、`HKLM\SYSTEM`、`HKLM\SECURITY`；导出文件含主机口令哈希与 LSA 密钥，仅限受控实验室保存，测试后删除 ｜ 占位符：`<SAM_PATH>`、`<SYSTEM_PATH>`、`<SECURITY_PATH>` ｜ 证据状态：靶场实测

## 导出三个配置单元

`reg save HKLM\SAM <SAM_PATH> /y`
条件：管理员高完整性会话中导出本地 SAM 配置单元到受控路径时使用；`/y` 覆盖已存在的同名文件。
作用：成功返回 `The operation completed successfully.`，生成 SAM hive 二进制文件；文件大小随系统账户数量变化。非提权会话报 `ERROR: A required privilege is not held by the client.`。
`reg save HKLM\SYSTEM <SYSTEM_PATH> /y`
条件：与 SAM 配套导出 SYSTEM 配置单元，供离线解 Boot Key 时使用。
作用：输出 SYSTEM hive，含解 SAM 哈希与 LSA 密钥所需的 Boot Key 材料；缺少它无法离线解密。
`reg save HKLM\SECURITY <SECURITY_PATH> /y`
条件：需要解析 LSA 机密（服务账户口令、NL$KM 等）时导出。
作用：输出 SECURITY hive；与 SYSTEM 一起才能解出 LSA Key 与各项 secrets，导出文件属敏感材料。

## 直接读机密路径会失败

`reg query "HKLM\SECURITY\Policy\Secrets"`
条件：验证是否可直接读取 SECURITY 下 Secrets 键时使用；只读查询。
作用：即使管理员高完整性也返回 `ERROR: Access is denied.`，说明正确做法是 `reg save` 导出整棵 hive 后离线解析，而不是在线 `reg query`。

## 离线解析 SAM

`pypykatz registry --sam <SAM_PATH> <SYSTEM_PATH>`
条件：在离线分析机（pypykatz 0.6.x）用 SAM + SYSTEM hive 解本地账户 NTLM 哈希时使用；缺 SYSTEM 无法解 Boot Key。
作用：输出 `CurrentControlSet`、`Boot Key` 以及形如 `RID:LM:NTLM` 的本地账户行（RID 500 为内置 Administrator）。未提供 SECURITY/SOFTWARE 时会提示 `WARNING: ... hive path not supplied!`，不影响 SAM 解析。`Guest`、`DefaultAccount` 等账户的 NTLM 常为空口令的标准值，禁用/沙箱账户的哈希不应直接当可用口令。

## 离线解析 LSA 机密

`pypykatz registry --security <SECURITY_PATH> <SYSTEM_PATH>`
条件：用 SECURITY + SYSTEM hive 解 LSA 机密时使用。
作用：输出 `Iteration count`（默认常见 10240）、`Secrets structure format`（如 `VISTA`）、`LSA Key`、`NK$LM Key`、`LSA DPAPI secret`（含 machine key / user key）与 `LSASecret NL$KM` 等段；密钥值属凭据材料，只记录段名与是否成功解出，不写入卡片与报告。

## 看 LSA 配置基线

`reg query HKLM\SYSTEM\CurrentControlSet\Control\Lsa`
条件：只读查看 LSA 安全基线（匿名、空口令、LSA 保护标记）时使用。
作用：列出该键值；关注 `NoLmHash`、`LimitBlankPasswordUse`、`restrictanonymoussam`、`SecureBoot`、`LsaCfgFlagsDefault`（0 表示未默认启用 LSA 保护）、`LsaPid`（lsass 进程 PID）。这些是配置事实，不等于当前存在凭据泄露。

## 预期输出与失败分支

- `reg save` 报 `ERROR: A required privilege is not held by the client.`：当前不是提升后的管理员令牌（仅有 Administrators 组、中完整性不足）；先确认令牌完整性级别。
- `reg query "HKLM\SECURITY\Policy\Secrets"` 返回 `Access is denied.` 属预期，不是命令或路径写错。
- `pypykatz registry --sam` 只给 SAM 会提示缺 SECURITY/SOFTWARE，属正常警告；未给 `<SYSTEM_PATH>` 时解不出 Boot Key，输出不可用。
- `Iteration count` 与 `Secrets structure format` 取值随系统版本/策略变化，按实际输出核对；若显示 `WINDOWS_NT` 等旧格式说明目标为较旧系统。
- 有域控时本地 SAM 不够，还需 `NTDS.dit`（本卡未覆盖），见 [NTDS目录数据库提取-T1003.003.md](../../NTDS目录数据库提取-T1003.003.md)。
- 离线破解哈希应在独立卡中进行，引用 [口令攻击与凭据复用](../../口令攻击与凭据复用/README.md)；本卡只解出并核对格式，不保存哈希明文。

## 对应检测观测

- 对 `HKLM\SAM`/`SYSTEM`/`SECURITY` 的注册表读取与 `reg.exe save` 进程创建（4688），以及 `.hiv` 等大文件写入（Sysmon 11）。
- `HKLM\SECURITY` 的句柄请求被拒记在 4656/4663（需开启对象审核；`AuditBaseObjects` 默认 0）。
- 导出文件常出现在系统盘临时目录，可结合文件创建事件按 `.hiv`、`.save` 等扩展名检索。

## 相关

- 机制正文：[SAM与LSA机密-T1003.002-004.md](../../SAM与LSA机密-T1003.002-004.md)
- 同一批次：[LSASS转储.md](LSASS转储.md)、[DPAPI与浏览器.md](DPAPI与浏览器.md)
- 检测规则：[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)

## 来源与许可

- `reg.exe`（Windows 自带）；pypykatz 0.6.x（MIT）；项目自行补写，MIT 许可。
- 导入的 hive 与解析输出不入库，卡片只保留命令与判读。
