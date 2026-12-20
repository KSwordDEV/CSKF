# Linux 6.12 官方 cgroup v2 文档

资料由 Linux kernel project 的 Tejun Heo 及贡献者编写，选定 Linux 6.12 文档：https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html 。本批只登记来源，未下载内核源码包。

许可登记为 GPL-2.0-only。cgroup-v2.rst 无独立 SPDX 文件头，仓库 COPYING 声明 GPL v2 only，另有其他文件级许可和 syscall 例外。本文档不依靠 syscall 例外放宽复制义务；以后归档须保留 COPYING、作者、文件版本与声明。许可地址为 https://raw.githubusercontent.com/torvalds/linux/v6.12/COPYING 。

拟从 v6.12 单独取 Documentation/admin-guide/cgroup-v2.rst、COPYING、LICENSES/preferred/GPL-2.0，不收 Documentation/translations/**、tools/**、arch/**。既有核对日期为 2026-12-20，核过上述文档和许可地址，以及 https://raw.githubusercontent.com/torvalds/linux/v6.12/Documentation/admin-guide/cgroup-v2.rst 。

该次记录中的 latest 已显示 7.4.0-rc7，因此本条固定使用 6.12 文档，避免混用新增字段。内容面向 cgroup v2 统一层级，控制器和接口仍以运行内核为准。

