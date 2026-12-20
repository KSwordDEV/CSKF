# 同时核对 S3 账号与桶级 Block Public Access

```bash
# Bash；替换为资产台账中的账号 ID、桶名及所属区域。
account_id='111122223333'
bucket='example-private-audit'
region='us-east-1'
# 账号级设置约束该账号的桶；需要 s3:GetAccountPublicAccessBlock。
aws s3control get-public-access-block --account-id "$account_id" \
  --region "$region" --output json
# 桶级设置需要 s3:GetBucketPublicAccessBlock；expected-bucket-owner 防止桶归属填错。
aws s3api get-public-access-block --bucket "$bucket" \
  --expected-bucket-owner "$account_id" --region "$region" --output json
```

预期两次响应均有 `PublicAccessBlockConfiguration`。`BlockPublicAcls` 拒绝新的公共 ACL 写入；`IgnorePublicAcls` 让公共 ACL 不参与授权；`BlockPublicPolicy` 拒绝写入被判为公共的桶策略；`RestrictPublicBuckets` 限制带公共策略桶的访问范围。`BlockPublicAcls=true` 不会删除既有 ACL；仅看它不足以判断旧授权。

账号和桶的相应限制会共同生效，通常由更严格的设置约束访问；若组织还配置了 S3 Block Public Access 组织策略，需继续核对。`NoSuchPublicAccessBlockConfiguration` 表示该层未配置，不能当作四项 true；`AccessDenied` 表示证据不足。访问点另有设置。开关不枚举具名跨账号授权，完整的数据访问审计还需核对这些授权。

依据：Amazon Web Services，[Blocking public access to your Amazon S3 storage](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html)，Block public access settings / Performing block public access operations。2026-12-20 在线核对；命令为原创只读审查样例。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 AWS CLI v2 查询 S3 与 S3 Control API。输入为同一账号下的桶、所属区域，执行身份需有只读审查权限。两条命令只调用配置读取 API，本次未执行。

预期可以对照账号和桶两层的四项布尔设置；缺失配置与无权读取应分别记录。

## 本地参考原文

- AWS-S3阻止公共访问：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/AWS-S3阻止公共访问/原文.html`；许可未核实，未公开分发。
