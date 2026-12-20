# AWS组织级安全参考架构

组织级日志、配置合规和安全服务的说明、架构图、模板与自动化源码。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [AWS-SRA-KEY-INFO.md](上游原文/AWS-SRA-KEY-INFO.md) — 1,232 字节
- [LICENSE](上游原文/LICENSE) — 14,849 字节
- [LICENSE-SAMPLECODE](上游原文/LICENSE-SAMPLECODE) — 926 字节
- [LICENSE-SUMMARY](上游原文/LICENSE-SUMMARY) — 489 字节
- [README.md](上游原文/README.md) — 13,700 字节
- [aws_sra_examples/docs/artifacts/easy-setup-process.png](上游原文/aws_sra_examples/docs/artifacts/easy-setup-process.png) — 80,778 字节
- [aws_sra_examples/docs/artifacts/organizations-setup-process.png](上游原文/aws_sra_examples/docs/artifacts/organizations-setup-process.png) — 143,790 字节
- [aws_sra_examples/docs/artifacts/where-to-start-process.png](上游原文/aws_sra_examples/docs/artifacts/where-to-start-process.png) — 256,543 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/README.md](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/README.md) — 9,705 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/customizations_for_aws_control_tower/README.md](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/customizations_for_aws_control_tower/README.md) — 312 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/customizations_for_aws_control_tower/manifest.yaml](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/customizations_for_aws_control_tower/manifest.yaml) — 1,720 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/documentation/sra-cloudtrail-org-terraform.png](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/documentation/sra-cloudtrail-org-terraform.png) — 294,380 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/documentation/sra-cloudtrail-org.png](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/documentation/sra-cloudtrail-org.png) — 143,223 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/lambda/src/app.py](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/lambda/src/app.py) — 15,138 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org-bucket.yaml](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org-bucket.yaml) — 9,835 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org-kms.yaml](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org-kms.yaml) — 6,774 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org-main-ssm.yaml](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org-main-ssm.yaml) — 15,595 字节
- [aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org.yaml](上游原文/aws_sra_examples/solutions/cloudtrail/cloudtrail_org/templates/sra-cloudtrail-org.yaml) — 19,447 字节
- [aws_sra_examples/solutions/config/config_org/README.md](上游原文/aws_sra_examples/solutions/config/config_org/README.md) — 8,828 字节
- [aws_sra_examples/solutions/config/config_org/documentation/sra-config-org.png](上游原文/aws_sra_examples/solutions/config/config_org/documentation/sra-config-org.png) — 287,191 字节
- [aws_sra_examples/solutions/config/config_org/lambda/src/app.py](上游原文/aws_sra_examples/solutions/config/config_org/lambda/src/app.py) — 22,143 字节
- [aws_sra_examples/solutions/config/config_org/lambda/src/common.py](上游原文/aws_sra_examples/solutions/config/config_org/lambda/src/common.py) — 7,830 字节
- [aws_sra_examples/solutions/config/config_org/lambda/src/config.py](上游原文/aws_sra_examples/solutions/config/config_org/lambda/src/config.py) — 7,731 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-aggregator-org-configuration.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-aggregator-org-configuration.yaml) — 2,735 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-configuration-role.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-configuration-role.yaml) — 7,380 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-configuration.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-configuration.yaml) — 33,857 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-delivery-kms-key.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-delivery-kms-key.yaml) — 6,292 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-delivery-s3-bucket.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-delivery-s3-bucket.yaml) — 8,478 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-global-events.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-global-events.yaml) — 2,992 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-main-ssm.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-main-ssm.yaml) — 33,023 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-org-sns-kms-key.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-org-sns-kms-key.yaml) — 3,169 字节
- [aws_sra_examples/solutions/config/config_org/templates/sra-config-sns.yaml](上游原文/aws_sra_examples/solutions/config/config_org/templates/sra-config-sns.yaml) — 4,302 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/README.md](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/README.md) — 8,148 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/customizations_for_aws_control_tower/README.md](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/customizations_for_aws_control_tower/README.md) — 284 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/customizations_for_aws_control_tower/manifest.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/customizations_for_aws_control_tower/manifest.yaml) — 2,302 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/documentation/guardduty-org-terraform.png](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/documentation/guardduty-org-terraform.png) — 535,151 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/documentation/guardduty-org.png](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/documentation/guardduty-org.png) — 231,310 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/lambda/src/app.py](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/lambda/src/app.py) — 18,250 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/lambda/src/common.py](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/lambda/src/common.py) — 7,360 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/lambda/src/guardduty.py](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/lambda/src/guardduty.py) — 28,795 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-configuration-role.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-configuration-role.yaml) — 7,097 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-configuration.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-configuration.yaml) — 26,405 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-delete-detector-role.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-delete-detector-role.yaml) — 3,563 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-delivery-kms-key.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-delivery-kms-key.yaml) — 7,268 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-delivery-s3-bucket.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-delivery-s3-bucket.yaml) — 10,899 字节
- [aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-main-ssm.yaml](上游原文/aws_sra_examples/solutions/guardduty/guardduty_org/templates/sra-guardduty-org-main-ssm.yaml) — 21,989 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/README.md](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/README.md) — 12,371 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/customizations_for_aws_control_tower/README.md](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/customizations_for_aws_control_tower/README.md) — 284 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/customizations_for_aws_control_tower/manifest.yaml](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/customizations_for_aws_control_tower/manifest.yaml) — 3,564 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/documentation/securityhub-org-terraform.png](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/documentation/securityhub-org-terraform.png) — 582,862 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/documentation/securityhub-org.png](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/documentation/securityhub-org.png) — 150,346 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/lambda/src/app.py](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/lambda/src/app.py) — 19,374 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/lambda/src/common.py](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/lambda/src/common.py) — 6,847 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/lambda/src/securityhub.py](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/lambda/src/securityhub.py) — 35,817 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-configuration-role.yaml](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-configuration-role.yaml) — 7,934 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-configuration.yaml](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-configuration.yaml) — 33,964 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-global-events.yaml](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-global-events.yaml) — 2,509 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-main-ssm.yaml](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-main-ssm.yaml) — 15,748 字节
- [aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-recorder-start-event.yaml](上游原文/aws_sra_examples/solutions/securityhub/securityhub_org/templates/sra-securityhub-org-recorder-start-event.yaml) — 3,192 字节

## 出处与范围

- 发布者与仓库：[aws-samples/aws-security-reference-architecture-examples](https://github.com/aws-samples/aws-security-reference-architecture-examples)。
- 上游固定提交：[`7966a3b893bdcad890f882ffc770c045df403f6b`](https://github.com/aws-samples/aws-security-reference-architecture-examples/tree/7966a3b893bdcad890f882ffc770c045df403f6b)。
- 原文件地址：在 `https://github.com/aws-samples/aws-security-reference-architecture-examples/blob/7966a3b893bdcad890f882ffc770c045df403f6b/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：文档 CC-BY-SA-4.0；示例代码 MIT-0（LICENSE-SUMMARY 分别指定 LICENSE 与 LICENSE-SAMPLECODE）；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：组织级日志、配置合规和安全服务的说明、架构图、模板与自动化源码。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
