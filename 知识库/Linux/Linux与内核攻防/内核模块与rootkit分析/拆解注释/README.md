# 拆解注释目录

本目录收录对 `上游原文/` 中关键源文件的分段静态注释。每篇都只做静态阅读，绑定 `上游原文/<repo>/<file>` 的行号；代码块是上游原文节选（标题标出源行范围），保留语句未改动，`// ...` 表示删去中间行；代码块外的段落是补写说明。**未编译、未加载、未执行。**

## 篇目对照

| 文件 | 上游来源 | 覆盖的上游文件 | 对应机制文小节 |
| --- | --- | --- | --- |
| [diamorphine-系统调用表与隐藏机制.md](diamorphine-系统调用表与隐藏机制.md) | Diamorphine（BSD-3-Clause，`7f0aaf1a60797558330b2a30f45017a255da38ef`） | `Diamorphine/diamorphine.c`、`Diamorphine/diamorphine.h` | [机制与源码拆解.md §3](../机制与源码拆解.md)、[§4](../机制与源码拆解.md) |
| [lime-内存取证模块与内存导出.md](lime-内存取证模块与内存导出.md) | LiME（GPL-2.0-only，`7511bffe797df9d87ae4db853ef123745cc5bc2c`） | `LiME/src/main.c` | [机制与源码拆解.md §7](../机制与源码拆解.md) |
| [ftrace-hook-ftrace挂钩与防递归.md](ftrace-hook-ftrace挂钩与防递归.md) | ftrace-hook（GPL-2.0，`ff7bad4cd3de3d5ed8fe2baf8a1676d1cec7b5d8`） | `ftrace-hook/ftrace_hook.c` | [机制与源码拆解.md §5](../机制与源码拆解.md) |
| [kmod-insmod与lsmod的用户态路径.md](kmod-insmod与lsmod的用户态路径.md) | kmod（LGPL-2.1，`dfdaf669bf2c432527911341db17dac68c9c2dca`） | `kmod/tools/insmod.c`、`kmod/tools/lsmod.c`、`kmod/libkmod/libkmod-module.c`、`kmod/man/insmod.8.scd` | [机制与源码拆解.md §2](../机制与源码拆解.md)、[§6](../机制与源码拆解.md) |

[机制与源码拆解.md](../机制与源码拆解.md) 中关于 Linux 内核模块加载路径（`kernel/module/main.c`、`procfs.c`、`sysfs.c`、`signing.c`）的内容直接引用 `上游原文/linux/` 的行号，不再单独成篇。

## 阅读顺序建议

1. [kmod-insmod与lsmod的用户态路径.md](kmod-insmod与lsmod的用户态路径.md)：先看用户态如何触发加载、`lsmod` 看的是什么。
2. [diamorphine-系统调用表与隐藏机制.md](diamorphine-系统调用表与隐藏机制.md)：系统调用表/分发器改写、`getdents` 过滤、`kill` 后门、摘链隐藏模块。
3. [ftrace-hook-ftrace挂钩与防递归.md](ftrace-hook-ftrace挂钩与防递归.md)：不碰系统调用表的另一条挂钩路线。
4. [lime-内存取证模块与内存导出.md](lime-内存取证模块与内存导出.md)：合法 LKM 的全内存读能力，与 rootkit 检测的“内存层”对照。

## 出处与许可

- 各篇上游许可与固定提交见 [上游原文/README.md](../上游原文/README.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/内核模块与rootkit分析.md)。
- 引用行号对应固定提交的原文；上游更新后行号可能漂移。

<!-- kb-navigation:start -->

- [diamorphine-系统调用表与隐藏机制.md](diamorphine-系统调用表与隐藏机制.md)
- [ftrace-hook-ftrace挂钩与防递归.md](ftrace-hook-ftrace挂钩与防递归.md)
- [kmod-insmod与lsmod的用户态路径.md](kmod-insmod与lsmod的用户态路径.md)
- [lime-内存取证模块与内存导出.md](lime-内存取证模块与内存导出.md)

<!-- kb-navigation:end -->
