# default ACL 与创建 mode

```bash
# 仅在一次性目录操作；1001 为实验 UID，需与 owner 不同。
d=$(mktemp -d)
# -d 修改目录的默认 ACL；u:: 是 owner，u:1001 是命名用户，g:: 是所属组，m:: 是组类上限，o:: 是其他用户。
# 默认项只参与未来子项的创建；不会追溯修改现有文件，也不改变父目录本身的访问 ACL。
setfacl -d -m u::rwx,u:1001:rwx,g::---,m::rwx,o::--- "$d"
# touch 新建普通文件的请求 mode 通常为 0666；继承 ACL 的对应权限仍受这个 mode 裁剪。
touch "$d/new-file"
getfacl -n "$d/new-file"
# 文件名全部由本卡固定；仅清理本次新建文件和空目录。
rm -- "$d/new-file"
rmdir -- "$d"
```

命名用户项预期可以显示 rwx，但 mask 会把有效权限限为 rw-，因此 default ACL 不会让新文件自动获得执行权限。存在 default ACL 时，内核按继承规则和创建请求的 mode 计算新 ACL，不能简单解释成再按 umask 清一次权限位。

mktemp 创建的父目录权限为 0700，实验 UID 无法遍历。这个例子检查的是继承后的 ACL 元数据，不是可直接使用的共享目录配置。

来源：[acl(5) — OBJECT CREATION AND DEFAULT ACLs](https://man7.org/linux/man-pages/man5/acl.5.html#OBJECT_CREATION_AND_DEFAULT_ACLs)；[setfacl(1) — OPTIONS，-d](https://man7.org/linux/man-pages/man1/setfacl.1.html#OPTIONS)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

示例面向 Ubuntu 24.04 / Debian 12，在 Bash 中使用 acl 和 coreutils。文件须位于支持 POSIX ACL 的 Linux 本地文件系统，不适用于 NFSv4 ACL。

命令会新建空实验目录、写入默认 ACL，创建一个文件后清理该文件和目录。预期新文件的继承 ACL 受创建 mode 裁剪，不会自动获得有效执行位；本次未执行。

## 本地参考原文

- Linux设置文件访问控制列表：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux设置文件访问控制列表/原文.html`；许可未核实，未公开分发。
- Linux访问控制表：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux访问控制表/原文.html`；许可未核实，未公开分发。
