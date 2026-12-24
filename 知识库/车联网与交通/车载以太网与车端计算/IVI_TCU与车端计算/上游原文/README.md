# 上游原文清单：IVI/AAOS 与 TCU/Telematics

取得时间：2026-12-24。所有文件按固定 tag 或固定提交浅克隆后原样复制，或从库内已归档上游原文复制；未改写、未编译、未运行。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。本目录只归档用于静态核对与配置拆解的原文，不并入自写 MIT 内容。

## 1. AOSP CarService（android-14.0.0_r1）

- 来源 URL：<https://android.googlesource.com/platform/packages/services/Car>
- 固定 tag / 提交：`android-14.0.0_r1` / `f9a252f4a3b621daabd330531fce555300a1d4c0`（`git clone --depth 1 --branch android-14.0.0_r1`）
- 许可：Apache License 2.0；AOSP 单仓无独立 LICENSE 文件，许可声明见 `aosp-car-14/README.md` 头部与 `aosp-vehicle-hal-14/NOTICE`（Apache-2.0 全文）。Apache-2.0 原文独立归档，不并入自写 MIT 内容
- 适用条件：仅静态阅读 CarService 权限判定、Vehicle HAL 权限映射与值校验；不刷机、不接真实车机

| 文件（相对本目录） | 用途 |
| --- | --- |
| `aosp-car-14/service/src/com/android/car/CarPropertyService.java` | `getProperty`/`setProperty` 入口、`validateGetParameters`（961–967 行）与 `validateSetParameters`（969–1071 行） |
| `aosp-car-14/service/src/com/android/car/CarServiceUtils.java` | `assertPermission`（642–646 行）、`assertAnyPermission`（659–667 行）与各车控权限包装 |
| `aosp-car-14/service/src/com/android/car/hal/PropertyHalServiceIds.java` | `mHalPropIdToPermissions` 映射（326 行起）、`getReadPermission`/`getWritePermission`（936–972 行）、`PERMISSION_CAR_VENDOR_NOT_ACCESSIBLE`（321 行） |
| `aosp-car-14/car-lib/src/com/android/car/internal/CarPermission.java` | `checkGranted()`/`assertGranted()` 与 `SecurityException` 日志字段（40–60 行） |
| `aosp-car-14/README.md` | AAOS 源码结构与 Apache-2.0 许可头 |

## 2. AOSP CarService（android-15.0.0_r1，仅版本对照）

- 来源 URL：同上
- 固定 tag / 提交：`android-15.0.0_r1` / `eddd1b5e71510b8e4ab14f386203db2d936d856e`（`git clone --depth 1 --branch android-15.0.0_r1 --filter=blob:none --sparse`）
- 许可：Apache License 2.0，独立归档，不并入自写 MIT 内容
- 适用条件：仅与 14 版对比区域 ID 权限粒度与 `VehicleStub`/AIDL 路径差异，不运行

| 文件（相对本目录） | 用途 |
| --- | --- |
| `aosp-car-15/service/src/com/android/car/CarPropertyService.java` | `assertReadPermissionGranted`（1166–1172 行）、`validateSetParameters`（1206 行起）中 `areaIdConfigAccess` 特性开关 |
| `aosp-car-15/car-lib/src/com/android/car/internal/CarPermission.java` | 与 14 版一致的权限断言口径对照 |

## 3. AOSP Vehicle HAL AIDL（android-14.0.0_r1）

- 来源 URL：<https://android.googlesource.com/platform/hardware/interfaces>
- 固定 tag / 提交：`android-14.0.0_r1` / `40e9f1537e308ed49e3b561ce333e3f2bb64f31e`（稀疏检出 `automotive/vehicle/aidl`）
- 许可：Apache License 2.0（`NOTICE` 全文）；独立归档，不并入自写 MIT 内容
- 适用条件：仅核对 AIDL HAL 接口面与共享内存上限，不编译 HIDL/AIDL 实现

| 文件（相对本目录） | 用途 |
| --- | --- |
| `aosp-vehicle-hal-14/aidl_api/android.hardware.automotive.vehicle/1/android/hardware/automotive/vehicle/IVehicle.aidl` | `getAllPropConfigs`/`getValues`/`setValues`/`subscribe`、`MAX_SHARED_MEMORY_FILES_PER_CLIENT = 3`（36–45 行） |
| `aosp-vehicle-hal-14/aidl_api/android.hardware.automotive.vehicle/1/android/hardware/automotive/vehicle/VehiclePropConfig.aidl` | 属性配置字段（读写权限枚举、区域配置） |
| `aosp-vehicle-hal-14/README.md` | AIDL Vehicle HAL 说明 |
| `aosp-vehicle-hal-14/NOTICE` | Apache License 2.0 全文 |

## 4. Eclipse Mosquitto v2.1.4（TCU/MQTT 后端配置）

- 来源 URL：<https://github.com/eclipse-mosquitto/mosquitto>
- 固定 tag / 提交：`v2.1.4` / `d69b6b757d05857fc54fd3c12628f22cf4b1540d`（从库内 [Mosquitto 专题上游原文](../../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/README.md) 原样复制）
- 许可：EPL-2.0 OR BSD-3-Clause（`LICENSE.txt`、`epl-v20`、`edl-v10`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅核对 TLS/匿名/ACL 配置语义，不启动代理或连接真实 TCU 后端

| 文件（相对本目录） | 用途 |
| --- | --- |
| `mosquitto-v2.1.4/mosquitto.conf` | `certfile`/`keyfile`/`tls_version`/`require_certificate`/`cafile`/`allow_anonymous`/`acl_file` 注释（384–446、621、700 行附近） |
| `mosquitto-v2.1.4/aclfile.example` | ACL 文件语法样例 |
| `mosquitto-v2.1.4/LICENSE.txt`、`epl-v20`、`edl-v10` | 许可全文 |

## 5. Android Developers 官方文档（eSIM / EuiccManager）

- 原始 URL：<https://developer.android.com/reference/android/telephony/euicc/EuiccManager>
- 抓取日期：2026-12-24（`Invoke-WebRequest -UseBasicParsing`，保存原始 HTML，未改写）
- 许可：Android Developers 文档内容按 [Google Developers Site Policies](https://developers.google.com/terms/site-policies) 与页面所示许可使用；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅核对 `EuiccManager` 的 `getEid`、`downloadSubscription`、`switchToSubscription` 与 `ACTION_MANAGE_EMBEDDED_SUBSCRIPTIONS` 权限/回调语义；不含 SM-DP+ 私有接口

| 文件（相对本目录） | 用途 |
| --- | --- |
| `docs/android-euiccmanager.html` | `EuiccManager` 官方 API 参考页原始 HTML（2,301,075 字节，<5 MB） |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单，本说明文件亦不计入上游原件。
