# Ubuntu权限隔离

实收 Canonical Ubuntu security documentation 的三篇完整说明：AppArmor、Snap confinement、Disabling AppArmor。原始HTML、阅读稿、来源与图片状态保存在本主题 `本地阅读/站点文章/`，三页共31个标题、117段落、37个列表项；正文pre、表格和明确img均为0。本批没有新增代码块或原图。

## 按问题查阅

| 问题 | 本地文章标题 | 重点 |
| --- | --- | --- |
| UNIX文件权限允许后，应用为何仍被拒绝 | AppArmor | 区分DAC与MAC；结合实际profile、执行模式和拒绝记录判断，不能仅凭UID或文件所有者判断最终访问权限 |
| Snap包是否真正隔离 | Snap confinement | 查strict、classic、devmode以及已连接interfaces；包格式相同不等于隔离强度相同 |
| 应用被AppArmor限制时怎样处理 | Disabling AppArmor | 优先定位具体profile、提交问题或修改局部策略；排错时需说明临时模式的影响，避免关闭整机保护 |

### 判断前提

- AppArmor页保留Ubuntu 14.04至24.04的组件版本列表。这是上游页面列出的对应关系，不表示本库测试过这些系统，也不把列表未出现的版本判断为不支持。
- Snap的strict模式通过AppArmor、系统调用过滤、设备访问控制、capabilities、mount namespaces和传统权限共同约束。classic与devmode的行为不能套用strict结论；接口连接还可能在安装或刷新时自动发生。
- 文档明确列出内核版本会影响AppArmor规则支持，并区别core24及以后与core22及以前的设备过滤条件。排查时同时保留宿主内核、snapd、base与连接接口信息；单看应用版本不足以解释边界。
- Snap页说明`snap-confine`不设置`PR_SET_NO_NEW_PRIVS`，相关权限仍受AppArmor约束。不能把“使用Snap”解释为所有进程均启用了该内核标志。
- Snap配置值的可见范围需要单独核对。上游提醒非特权用户可以读取通过`snap set`设置的配置；不应把它当作秘密存储接口。

Snap页把seccomp过滤描述为eBPF；本库保留原文，但没有独立核实这一术语是否准确，不能据此编写过滤器实现或断定底层BPF类型。本文是查阅导读，不替代具体版本的接口文档。

## 保存与核验

离线核对每份原始HTML的唯一`article#furo-main-content`与Markdown阅读稿，规范化连续文字全等，代码内容和次序一致（原pre均为0）。归档检查核实6项原文／阅读稿摘要、12个文章载荷的实际Git忽略。网页导航及站外参考没有镜像，阅读稿中的相对网站链接不保证离线可用。

另一个Ubuntu server安全建议候选发生跨host重定向，未跟随、未取得正文，不计入三篇。没有执行文章中的命令、修改AppArmor策略或安装Snap。

## 来源、快照与许可

发布者：Canonical Ltd.，Ubuntu security documentation。取得日期：2026-12-20 UTC；以每篇来源说明中的取得时间、响应头和SHA-256定位快照，HTTP Last-Modified与页脚更新时间分开记录，不推定为发表日期。

| 文章 | 原始地址 | 可见Last updated |
| --- | --- | --- |
| AppArmor | https://documentation.ubuntu.com/security/security-features/privilege-restriction/apparmor/ | 2026-03-09 |
| Snap confinement | https://documentation.ubuntu.com/security/security-features/privilege-restriction/snap-confinement/ | 2026-01-06 |
| Disabling AppArmor | https://documentation.ubuntu.com/security/common-mistakes/disabling-apparmor/ | 2026-05-01 |

三页原始HTML页脚明确写有“This page is licensed under CC-BY-SA-3.0”，对应页面声明已随原件保留；完整HTML模板及外链材料范围未扩大推定，本批全文继续仅本地保存。本文为本库原创导读，采用MIT。
