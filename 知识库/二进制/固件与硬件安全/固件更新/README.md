# 固件更新

本目录收录固件更新协议、信任链与反回滚机制专题及共用上游源码归档，2026-12-24 新增：

- [UEFI-capsule与fwupd.md](UEFI-capsule与fwupd.md)：UEFI Capsule 头部与标志位、EDK2 `CapsuleApp`/`DxeCapsuleLib`/FMP `SetImage` 与 ESRT `FwVersionLowest`、fwupd 2.1.9（ESP 暂存 + EFI 变量）与 LVFS JCat/PKCS#7 元数据签名防重放；附 `fwupdmgr get-devices/get-updates/verify` 源码核对只读命令卡（R-DEEP-065，证据状态 `静态摘录`）。
- [AB分区与OTA签名.md](AB分区与OTA签名.md)：Android `CrAU` payload 布局、`metadata_signature_message`/`payload_signatures_message` 验证链路、差分操作类型与 `max_timestamp`、bootctrl `bootloader_control` 槽位位域/回滚窗口；附 `check_ota_package_signature.py`/`delta_generator`/`avbtool.py` 签名核对命令卡（R-DEEP-066，证据状态 `静态摘录`）。
- [上游原文/README.md](上游原文/README.md)：fwupd、EDK2、AOSP `update_engine`、`boot_control` HAL 与 `releasetools` 固定 commit、许可说明与 SHA-256 清单。
