# 分开读取 GCS 公共访问防止与统一桶级访问

```bash
# Bash；gsutil 5.x 只读样例，桶名取自资产台账。
bucket='gs://example-private-audit'
# PAP 输出 enforced 或 inherited 等状态；不会修改组织策略或桶配置。
gsutil pap get "$bucket"
# UBLA 显示统一桶级访问是否开启及锁定时间信息；不会停用既有 ACL。
gsutil uniformbucketlevelaccess get "$bucket"
```

公共访问防止（PAP）生效时，阻止经 `allUsers` 和 `allAuthenticatedUsers` 取得的公共访问。`enforced` 表示桶自身强制开启；`inherited` 需要继续核对祖先资源上的 `storage.publicAccessPrevention` 组织策略，不能直接解读为已开启或已关闭。PAP 不会删除原有公共绑定；若之后取消限制，旧配置可能重新产生影响。

统一桶级访问（UBLA）关闭对象 ACL 授权路径，让访问控制集中到 IAM；它本身不等于禁止公共 IAM 绑定。UBLA 开启连续达到 90 天后不能关闭，变更前需评估依赖对象 ACL 的应用。这里的命令只读配置，不切换模式。

PAP 不阻止签名 URL 这类特定授权路径，也不阻止具名主体的合法 IAM 访问。因此应把两项状态分开记录，并另审查 IAM 与其它分享机制。

依据：Google Cloud，[Public access prevention](https://cloud.google.com/storage/docs/public-access-prevention)，Overview / Inheritance / Considerations；[Uniform bucket-level access](https://cloud.google.com/storage/docs/uniform-bucket-level-access)，Overview；[gsutil pap](https://cloud.google.com/storage/docs/gsutil/commands/pap) 与 [uniformbucketlevelaccess](https://cloud.google.com/storage/docs/gsutil/commands/uniformbucketlevelaccess) 命令页。2026-12-20 核对。正文 CC BY 4.0、上游代码 Apache 2.0；本卡为原创注释。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 gsutil 5.x 读取 Cloud Storage 的 PAP enforced/inherited 状态与 UBLA 设置。提供目标桶 URI 和 storage.buckets.get 等读取权限；组织策略另需相应可见性。命令仅读取桶的访问控制模式，本次未执行。

预期分别记录 PAP 与 UBLA 状态；PAP 为 inherited 时，还需取得组织策略证据。

## 本地参考原文

- [GoogleCloud统一存储桶访问：全文](../../参考资料/引用原文/GoogleCloud统一存储桶访问/原文.html)
- [GoogleCloud存储桶统一访问机制：全文](../../参考资料/引用原文/GoogleCloud存储桶统一访问机制/原文.html)
- [Google存储gsutil公共访问阻止：全文](../../参考资料/引用原文/Google存储gsutil公共访问阻止/原文正文.md)
- [Google存储公共访问阻止：全文](../../参考资料/引用原文/Google存储公共访问阻止/原文正文.md)
