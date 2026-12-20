# Kubernetes工作负载权限规则

工作负载安全上下文的规则和单元测试，含非 root、能力集、只读根文件系统。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [LICENSE](上游原文/LICENSE) — 11,346 字节
- [README.md](上游原文/README.md) — 11,229 字节
- [doc/images/kubesec-demo.gif](上游原文/doc/images/kubesec-demo.gif) — 945,431 字节
- [doc/images/table-output.png](上游原文/doc/images/table-output.png) — 137,742 字节
- [pkg/ruler/report.go](上游原文/pkg/ruler/report.go) — 1,685 字节
- [pkg/ruler/rule.go](上游原文/pkg/ruler/rule.go) — 1,201 字节
- [pkg/ruler/rule_test.go](上游原文/pkg/ruler/rule_test.go) — 1,630 字节
- [pkg/ruler/ruleset.go](上游原文/pkg/ruler/ruleset.go) — 20,184 字节
- [pkg/ruler/ruleset_test.go](上游原文/pkg/ruler/ruleset_test.go) — 10,802 字节
- [pkg/ruler/schema.go](上游原文/pkg/ruler/schema.go) — 1,574 字节
- [pkg/ruler/schema_test.go](上游原文/pkg/ruler/schema_test.go) — 3,030 字节
- [pkg/rules/allowPrivilegeEscalation.go](上游原文/pkg/rules/allowPrivilegeEscalation.go) — 501 字节
- [pkg/rules/allowPrivilegeEscalation_test.go](上游原文/pkg/rules/allowPrivilegeEscalation_test.go) — 1,515 字节
- [pkg/rules/apparmorAny.go](上游原文/pkg/rules/apparmorAny.go) — 902 字节
- [pkg/rules/apparmorAny_test.go](上游原文/pkg/rules/apparmorAny_test.go) — 3,061 字节
- [pkg/rules/apparmorTestCases.go](上游原文/pkg/rules/apparmorTestCases.go) — 6,658 字节
- [pkg/rules/apparmorUnconfined.go](上游原文/pkg/rules/apparmorUnconfined.go) — 295 字节
- [pkg/rules/apparmorUnconfined_test.go](上游原文/pkg/rules/apparmorUnconfined_test.go) — 560 字节
- [pkg/rules/automountServiceAccountToken.go](上游原文/pkg/rules/automountServiceAccountToken.go) — 353 字节
- [pkg/rules/automountServiceAccountToken_test.go](上游原文/pkg/rules/automountServiceAccountToken_test.go) — 9,315 字节
- [pkg/rules/bindingsToSystemAnonymous.go](上游原文/pkg/rules/bindingsToSystemAnonymous.go) — 416 字节
- [pkg/rules/bindingsToSystemAnonymous_test.go](上游原文/pkg/rules/bindingsToSystemAnonymous_test.go) — 2,410 字节
- [pkg/rules/capDropAll.go](上游原文/pkg/rules/capDropAll.go) — 547 字节
- [pkg/rules/capDropAll_test.go](上游原文/pkg/rules/capDropAll_test.go) — 1,850 字节
- [pkg/rules/capDropAny.go](上游原文/pkg/rules/capDropAny.go) — 573 字节
- [pkg/rules/capDropAny_test.go](上游原文/pkg/rules/capDropAny_test.go) — 4,153 字节
- [pkg/rules/capSysAdmin.go](上游原文/pkg/rules/capSysAdmin.go) — 551 字节
- [pkg/rules/capSysAdmin_test.go](上游原文/pkg/rules/capSysAdmin_test.go) — 1,438 字节
- [pkg/rules/dockerSock.go](上游原文/pkg/rules/dockerSock.go) — 447 字节
- [pkg/rules/dockerSock_test.go](上游原文/pkg/rules/dockerSock_test.go) — 1,831 字节
- [pkg/rules/helper.go](上游原文/pkg/rules/helper.go) — 2,101 字节
- [pkg/rules/helper_test.go](上游原文/pkg/rules/helper_test.go) — 2,188 字节
- [pkg/rules/hostAliases.go](上游原文/pkg/rules/hostAliases.go) — 414 字节
- [pkg/rules/hostAliases_test.go](上游原文/pkg/rules/hostAliases_test.go) — 1,592 字节
- [pkg/rules/hostIPC.go](上游原文/pkg/rules/hostIPC.go) — 282 字节
- [pkg/rules/hostIPC_test.go](上游原文/pkg/rules/hostIPC_test.go) — 1,196 字节
- [pkg/rules/hostNetwork.go](上游原文/pkg/rules/hostNetwork.go) — 290 字节
- [pkg/rules/hostNetwork_test.go](上游原文/pkg/rules/hostNetwork_test.go) — 1,586 字节
- [pkg/rules/hostPID.go](上游原文/pkg/rules/hostPID.go) — 282 字节
- [pkg/rules/hostPID_test.go](上游原文/pkg/rules/hostPID_test.go) — 1,196 字节
- [pkg/rules/hostUsers.go](上游原文/pkg/rules/hostUsers.go) — 1,023 字节
- [pkg/rules/hostUsers_test.go](上游原文/pkg/rules/hostUsers_test.go) — 8,686 字节
- [pkg/rules/limitsCPU.go](上游原文/pkg/rules/limitsCPU.go) — 371 字节
- [pkg/rules/limitsCPU_test.go](上游原文/pkg/rules/limitsCPU_test.go) — 2,160 字节
- [pkg/rules/limitsMemory.go](上游原文/pkg/rules/limitsMemory.go) — 377 字节
- [pkg/rules/limitsMemory_test.go](上游原文/pkg/rules/limitsMemory_test.go) — 1,049 字节
- [pkg/rules/privileged.go](上游原文/pkg/rules/privileged.go) — 473 字节
- [pkg/rules/privileged_test.go](上游原文/pkg/rules/privileged_test.go) — 1,424 字节
- [pkg/rules/procMount.go](上游原文/pkg/rules/procMount.go) — 431 字节
- [pkg/rules/procMount_test.go](上游原文/pkg/rules/procMount_test.go) — 1,766 字节
- [pkg/rules/readOnlyRootFilesystem.go](上游原文/pkg/rules/readOnlyRootFilesystem.go) — 497 字节
- [pkg/rules/readOnlyRootFilesystem_test.go](上游原文/pkg/rules/readOnlyRootFilesystem_test.go) — 2,364 字节
- [pkg/rules/requestsCPU.go](上游原文/pkg/rules/requestsCPU.go) — 375 字节
- [pkg/rules/requestsCPU_test.go](上游原文/pkg/rules/requestsCPU_test.go) — 1,546 字节
- [pkg/rules/requestsMemory.go](上游原文/pkg/rules/requestsMemory.go) — 381 字节
- [pkg/rules/requestsMemory_test.go](上游原文/pkg/rules/requestsMemory_test.go) — 550 字节
- [pkg/rules/runAsGroup.go](上游原文/pkg/rules/runAsGroup.go) — 446 字节
- [pkg/rules/runAsGroup_test.go](上游原文/pkg/rules/runAsGroup_test.go) — 3,459 字节
- [pkg/rules/runAsNonRoot.go](上游原文/pkg/rules/runAsNonRoot.go) — 439 字节
- [pkg/rules/runAsNonRoot_test.go](上游原文/pkg/rules/runAsNonRoot_test.go) — 2,166 字节
- [pkg/rules/runAsUser.go](上游原文/pkg/rules/runAsUser.go) — 444 字节
- [pkg/rules/runAsUser_test.go](上游原文/pkg/rules/runAsUser_test.go) — 2,179 字节
- [pkg/rules/seccompAny.go](上游原文/pkg/rules/seccompAny.go) — 1,040 字节
- [pkg/rules/seccompAny_test.go](上游原文/pkg/rules/seccompAny_test.go) — 3,047 字节
- [pkg/rules/seccompTestCases.go](上游原文/pkg/rules/seccompTestCases.go) — 6,578 字节
- [pkg/rules/seccompUnconfined.go](上游原文/pkg/rules/seccompUnconfined.go) — 432 字节
- [pkg/rules/seccompUnconfined_test.go](上游原文/pkg/rules/seccompUnconfined_test.go) — 556 字节
- [pkg/rules/secretsAsEnvironmentVariables.go](上游原文/pkg/rules/secretsAsEnvironmentVariables.go) — 1,674 字节
- [pkg/rules/secretsAsEnvironmentVariables_test.go](上游原文/pkg/rules/secretsAsEnvironmentVariables_test.go) — 4,144 字节
- [pkg/rules/selector.go](上游原文/pkg/rules/selector.go) — 443 字节
- [pkg/rules/serviceAccountName.go](上游原文/pkg/rules/serviceAccountName.go) — 511 字节
- [pkg/rules/serviceAccountName_test.go](上游原文/pkg/rules/serviceAccountName_test.go) — 1,526 字节
- [pkg/rules/volumeClaimAccessModeReadWriteOnce.go](上游原文/pkg/rules/volumeClaimAccessModeReadWriteOnce.go) — 807 字节
- [pkg/rules/volumeClaimAccessModeReadWriteOnce_test.go](上游原文/pkg/rules/volumeClaimAccessModeReadWriteOnce_test.go) — 1,575 字节
- [pkg/rules/volumeClaimRequestsStorage.go](上游原文/pkg/rules/volumeClaimRequestsStorage.go) — 674 字节
- [pkg/rules/volumeClaimRequestsStorage_test.go](上游原文/pkg/rules/volumeClaimRequestsStorage_test.go) — 1,995 字节
- [test/asset/score-1-cap-drop-all.yml](上游原文/test/asset/score-1-cap-drop-all.yml) — 227 字节
- [test/asset/score-1-daemonset-default.yml](上游原文/test/asset/score-1-daemonset-default.yml) — 847 字节
- [test/asset/score-1-dep-apparmor-nonunconfined-container.yml](上游原文/test/asset/score-1-dep-apparmor-nonunconfined-container.yml) — 454 字节
- [test/asset/score-1-dep-apparmor-nonunconfined-ephemeralcontainer.yml](上游原文/test/asset/score-1-dep-apparmor-nonunconfined-ephemeralcontainer.yml) — 559 字节
- [test/asset/score-1-dep-apparmor-nonunconfined-initcontainer.yml](上游原文/test/asset/score-1-dep-apparmor-nonunconfined-initcontainer.yml) — 554 字节
- [test/asset/score-1-dep-apparmor-nonunconfined-spec-securitycontext.yml](上游原文/test/asset/score-1-dep-apparmor-nonunconfined-spec-securitycontext.yml) — 448 字节
- [test/asset/score-1-dep-default.yml](上游原文/test/asset/score-1-dep-default.yml) — 244 字节
- [test/asset/score-1-dep-empty-security-context.yml](上游原文/test/asset/score-1-dep-empty-security-context.yml) — 348 字节
- [test/asset/score-1-dep-invalid-security-context.yml](上游原文/test/asset/score-1-dep-invalid-security-context.yml) — 328 字节
- [test/asset/score-1-dep-podseccon-run-as-group-1.yml](上游原文/test/asset/score-1-dep-podseccon-run-as-group-1.yml) — 314 字节
- [test/asset/score-1-dep-podseccon-run-as-group-10001.yml](上游原文/test/asset/score-1-dep-podseccon-run-as-group-10001.yml) — 318 字节
- [test/asset/score-1-dep-podseccon-run-as-non-root.yml](上游原文/test/asset/score-1-dep-podseccon-run-as-non-root.yml) — 240 字节
- [test/asset/score-1-dep-podseccon-run-as-user-1.yml](上游原文/test/asset/score-1-dep-podseccon-run-as-user-1.yml) — 313 字节
- [test/asset/score-1-dep-podseccon-run-as-user-10001.yml](上游原文/test/asset/score-1-dep-podseccon-run-as-user-10001.yml) — 317 字节
- [test/asset/score-1-dep-resource-limit-cpu.yml](上游原文/test/asset/score-1-dep-resource-limit-cpu.yml) — 291 字节
- [test/asset/score-1-dep-resource-limit-memory.yml](上游原文/test/asset/score-1-dep-resource-limit-memory.yml) — 380 字节
- [test/asset/score-1-dep-ro-root-fs.yml](上游原文/test/asset/score-1-dep-ro-root-fs.yml) — 254 字节
- [test/asset/score-1-dep-seccomp-nonunconfined-container.yml](上游原文/test/asset/score-1-dep-seccomp-nonunconfined-container.yml) — 453 字节
- [test/asset/score-1-dep-seccomp-nonunconfined-ephemeralcontainer.yml](上游原文/test/asset/score-1-dep-seccomp-nonunconfined-ephemeralcontainer.yml) — 558 字节
- [test/asset/score-1-dep-seccomp-nonunconfined-initcontainer.yml](上游原文/test/asset/score-1-dep-seccomp-nonunconfined-initcontainer.yml) — 553 字节
- [test/asset/score-1-dep-seccomp-nonunconfined-spec-securitycontext.yml](上游原文/test/asset/score-1-dep-seccomp-nonunconfined-spec-securitycontext.yml) — 447 字节
- [test/asset/score-1-dep-seccon-run-as-group-1.yml](上游原文/test/asset/score-1-dep-seccon-run-as-group-1.yml) — 318 字节
- [test/asset/score-1-dep-seccon-run-as-group-10001.yml](上游原文/test/asset/score-1-dep-seccon-run-as-group-10001.yml) — 322 字节
- [test/asset/score-1-dep-seccon-run-as-non-root.yml](上游原文/test/asset/score-1-dep-seccon-run-as-non-root.yml) — 244 字节
- [test/asset/score-1-dep-seccon-run-as-user-1.yml](上游原文/test/asset/score-1-dep-seccon-run-as-user-1.yml) — 317 字节
- [test/asset/score-1-dep-seccon-run-as-user-10001.yml](上游原文/test/asset/score-1-dep-seccon-run-as-user-10001.yml) — 321 字节
- [test/asset/score-1-pod-automount-sa-set-to-false.yml](上游原文/test/asset/score-1-pod-automount-sa-set-to-false.yml) — 296 字节
- [test/asset/score-1-pod-automountservicetoken.yml](上游原文/test/asset/score-1-pod-automountservicetoken.yml) — 219 字节
- [test/asset/score-1-pod-default.yml](上游原文/test/asset/score-1-pod-default.yml) — 213 字节
- [test/asset/score-1-pod-hostUsers-set-to-false.yml](上游原文/test/asset/score-1-pod-hostUsers-set-to-false.yml) — 287 字节
- [test/asset/score-1-statefulset-default.yml](上游原文/test/asset/score-1-statefulset-default.yml) — 710 字节
- [test/asset/score-1-statefulset-novolumeclaimtemplate.yml](上游原文/test/asset/score-1-statefulset-novolumeclaimtemplate.yml) — 359 字节
- [test/asset/score-1-statefulset-volumeclaimtemplate.yml](上游原文/test/asset/score-1-statefulset-volumeclaimtemplate.yml) — 646 字节

## 出处与范围

- 发布者与仓库：[controlplaneio/kubesec](https://github.com/controlplaneio/kubesec)。
- 上游固定提交：[`29e1d5e2ff4c2dd4045a90c96705ecd6bc767f4a`](https://github.com/controlplaneio/kubesec/tree/29e1d5e2ff4c2dd4045a90c96705ecd6bc767f4a)。
- 原文件地址：在 `https://github.com/controlplaneio/kubesec/blob/29e1d5e2ff4c2dd4045a90c96705ecd6bc767f4a/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：Apache-2.0；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：工作负载安全上下文的规则和单元测试，含非 root、能力集、只读根文件系统。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)
- [迁移前-SHA256SUMS.txt](迁移前-SHA256SUMS.txt)

<!-- kb-navigation:end -->
