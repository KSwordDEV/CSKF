# 固件与硬件安全

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)

<!-- kb-navigation:end -->

## 本方向机制专题导读（手写补充）

以下专题于 2026-12-24 新增或补充；因并行任务期间不运行全局 `generate-navigation`，先在此提供手写入口，维护者统一生成导航时会自动把有公开材料的子目录纳入上方机器块：

- [设备启动链与信任根/README.md](设备启动链与信任根/README.md)：U-Boot v2025.10 FIT 签名与必填密钥、MCUboot v2.1.0 镜像槽与防回滚、TF-A v2.13 BL2/BL31 认证链；QEMU 与自建测试密钥实验设计及熔丝/计数器/启动日志观测（R-DEEP-001，证据状态 `静态摘录`）。
- [RTOS内核安全边界/README.md](RTOS内核安全边界/README.md)：FreeRTOS v11.1.0 `heap_5`、MPU 封装 V1/V2、任务栈边界与 Zephyr v4.1 用户模式/系统调用/MCUboot 构建链；镜像符号与内存布局基线（R-DEEP-002，证据状态 `静态摘录`）。
- [嵌入式Linux配置与根文件系统.md](嵌入式Linux配置与根文件系统.md)：OpenWrt 24.10 与 Buildroot 2025.02 的 SquashFS/overlayfs、init/procd、只读根与 UCI delta/commit，附「只读挂载与包清单核对」Shell 代码卡与检测映射，与 `命令卡/固件命令卡/` 互补（R-DEEP-003，证据状态 `静态摘录`）。
