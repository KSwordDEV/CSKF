# ACL mask 与 chmod 的交互

```bash
# 仅用于一次性 Sandbox。依赖 Bash、mktemp、acl 工具；1001 应替换为实验读取者的 UID，且不同于文件所有者。
f=$(mktemp)
# -m 修改访问 ACL；u:1001:rw 指定该 UID 的读写项；m::rw 显式给出命名用户和组类条目的上限。
setfacl -m u:1001:rw,m::rw "$f"
# 存在 ACL mask 时，chmod 的 group 位对应 mask；g-w 会同时压低命名用户的有效写权限。
chmod g-w "$f"
# -n 用数值 UID，避免用户名解析差异；观察 user:1001:rw- 后的 effective:r-- 和 mask::r--。
getfacl -n "$f"
# 只删除本次 mktemp 创建且路径仍保存在 f 中的文件。
rm -- "$f"
```

mask 限制命名用户、文件所属组和命名组的有效权限，不限制 owner 和 other。setfacl 默认可能重算 mask；若只想改条目而保留现有 mask，应使用 -n，并再次核对 effective 字段。示例只展示 ACL 元数据的变化，没有切换到 UID 1001 测试写入。

来源：[acl(5) — CORRESPONDENCE BETWEEN ACL ENTRIES AND FILE PERMISSION BITS、ACL TEXT FORMS](https://man7.org/linux/man-pages/man5/acl.5.html#CORRESPONDENCE_BETWEEN_ACL_ENTRIES_AND_FILE_PERMISSION_BITS)；[setfacl(1) — OPTIONS，-n](https://man7.org/linux/man-pages/man1/setfacl.1.html#OPTIONS)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Bash、acl/getfacl、acl/setfacl 和 coreutils，适用于 Linux POSIX ACL。Ubuntu 24.04、Debian 12 等发行版须安装 acl 包，文件系统和挂载设置也须支持 ACL。输入为新建临时文件及不同于 owner 的实验 UID。

命令只创建、修改并删除这个临时文件，不改已有文件。预期命名用户 ACL 项仍有 rw，但 chmod 把 mask 改为 r，有效权限因而显示 r。本次未执行命令。

## 本地参考原文

- Linux设置文件访问控制列表：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux设置文件访问控制列表/原文.html`；许可未核实，未公开分发。
- Linux访问控制表：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux访问控制表/原文.html`；许可未核实，未公开分发。
