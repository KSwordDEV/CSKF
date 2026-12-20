# 区分 Azure Blob 账号开关与容器匿名级别

```bash
# Bash；账号名、资源组和订阅均来自资产台账，不在命令中切换默认订阅。
sub='00000000-0000-0000-0000-000000000000'
rg='rg-audit-example'
account='examplestorageaudit'
# false 会覆盖账号内容器的匿名许可；此调用只读取 ARM 配置。
az storage account show --subscription "$sub" --resource-group "$rg" \
  --name "$account" --query '{id:id,allowBlobPublicAccess:allowBlobPublicAccess}' -o json
# --auth-mode login 使用当前 Entra 身份，不检索账号密钥。
# 需要合适的数据面列举权限与存储网络可达性；受阻时保留失败证据。
az storage container list --account-name "$account" --auth-mode login \
  --query '[].{name:name,publicAccess:properties.publicAccess}' -o json
```

账号 `allowBlobPublicAccess=false` 会阻止匿名读取，即使某容器保留公共级别。账号允许匿名时，仍需容器级设置允许后才会匿名开放：`blob` 允许匿名读对象但不列举容器，`container` 还允许列举；私有容器不因账号允许就自动变公共。

属性缺失或 null 不按 false 归类，继续核对资源 API、账号类型及创建时行为。账号级关闭匿名不会阻止合法 SAS 或账号密钥授权请求；这些属于另一条授权路径。此处没有发起匿名请求，也没有修改账号或容器。命令查询结果用于配置审查，真实外部可达性仍受网络限制影响。

依据：Microsoft，[Remediate anonymous read access to blob data](https://learn.microsoft.com/en-us/azure/storage/blobs/anonymous-read-access-prevent)，Disallow anonymous access for the storage account。2026-12-20 核对。原文许可 CC BY 4.0；本卡为原创注释，未存原件。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 Azure CLI 2.x，输入订阅、账号资源组及账号名。审查身份需有 Azure Resource Manager 存储账号读取权限和 Blob 容器列举的数据面权限。运行时只读 ARM 和 Blob 数据面元数据，不调用 listKeys；本次未执行。

预期分别得到账号开关和容器公共级别；数据面拒绝访问时，不能据此断言容器私有。

## 本地参考原文

- [Azure存储匿名访问阻止：全文](../../参考资料/引用原文/Azure存储匿名访问阻止/原文正文.md)
