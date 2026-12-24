# IVI 与 Android Automotive OS（AAOS）车端计算机制拆解（R-DEEP-084）

## 1. 标题与范围

面向车载以太网之上的 IVI/车控域控制器，拆解 AOSP 14/15 `CarService` 的权限判定链、`Vehicle HAL` 属性配置与读写接口，并把车控权限、调试端口与证书校验转成蓝队基线核对项。TCU/Telematics 侧的 eSIM 与 TLS/MQTT 后端见同目录 [TCU与Telematics机制.md](TCU与Telematics机制.md)，观测字段汇总见 [检测映射.md](检测映射.md)。

- 上游原文与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指 `上游原文/<项目>/` 下对应原仓库路径的 1-based 行号。
- 证据状态：**静态摘录**。只读 AOSP 14/15 固定标签源码与 AIDL 冻结接口，未编译 AOSP、未启动模拟器或车机、未连接真实 Vehicle HAL 或车载以太网。
- 安全边界：仅用于离线配置核对与隔离实验台设计；不连接生产车机、不对第三方车辆发送车控请求、不绕过车控权限。

## 2. 机制与材料拆解

### 2.1 调用者身份与权限断言（CarService / CarPermission）

[CarPermission.java](上游原文/aosp-car-14/car-lib/src/com/android/car/internal/CarPermission.java) 第 40–48 行给出 `checkGranted()` 的核心判据：

> `if (mName != null) { if (Binder.getCallingUid() != Process.myUid()) { return PackageManager.PERMISSION_GRANTED == mContext.checkCallingOrSelfPermission(mName); } } return true;`

第 51–60 行 `assertGranted()` 在失败时抛出 `SecurityException("client does not have permission:" + mName + " pid:" + Binder.getCallingPid() + " uid:" + Binder.getCallingUid())`。这里的关键边界是：同 UID（服务进程自身）调用直接放行，跨 UID 调用才检查调用者权限；异常文本固定携带权限名、调用 PID 与 UID，可直接作为车机 logcat 的观测字段。

[CarServiceUtils.java](上游原文/aosp-car-14/service/src/com/android/car/CarServiceUtils.java) 第 642–646 行 `assertPermission()` 用 `checkCallingOrSelfPermission(permission) != PackageManager.PERMISSION_GRANTED` 判定并抛 `SecurityException("requires " + permission)`；第 659–667 行 `assertAnyPermission()` 对多个权限取「任一满足」。第 581–638 行给出具体车控权限包装，例如 `PERMISSION_MOCK_VEHICLE_HAL`（581 行）、`PERMISSION_CAR_POWER`（596 行）、`PERMISSION_CAR_DIAGNOSTIC_READ_ALL` 与 `PERMISSION_CAR_DIAGNOSTIC_CLEAR`（612–613 行）。这些是 Android 权限模型中的 signature/特权权限，与库内 [Android 权限模型](../../../移动安全/安卓/权限模型/README.md) 及 [导出 Service 调用权限](../../../移动安全/安卓/组件安全/Android：为确需导出的 Service 设置调用权限.md) 的普通应用权限口径一致但保护级别更高，须核对车机系统签名与预装白名单。

### 2.2 属性读写与车辆 HAL 权限映射

[CarPropertyService.java](上游原文/aosp-car-14/service/src/com/android/car/CarPropertyService.java) 第 961–967 行 `validateGetParameters()` 的顺序是：`getCarPropertyConfig` → `assertConfigIsNotNull` → `assertPropertyIsReadable` → `assertReadPermissionGranted` → `assertAreaIdIsSupported`。写入侧 `validateSetParameters()`（第 969–1071 行）先要求属性访问模式为 `VEHICLE_PROPERTY_ACCESS_WRITE` 或 `READ_WRITE`（第 978–983 行），再取 `mPropertyHalService.getWritePermission(propertyId)`；若为 `null` 则抛 `Platform does not have permission to write value for property ID`（第 987–991 行），随后调用 `CarServiceUtils.assertPermission(mContext, writePermission)`（第 992 行）。显示单位类属性还需额外 `PERMISSION_VENDOR_EXTENSION`（第 994–996 行）。第 1000–1070 行继续校验值类型、区域 ID 的 `minValue`/`maxValue`/`supportedEnumValues` 以及 `PROPERTY_ID_TO_UNWRITABLE_STATES` 黑名单，任何一项不符都会以 `IllegalArgumentException` 中止写入。

权限由 [PropertyHalServiceIds.java](上游原文/aosp-car-14/service/src/com/android/car/hal/PropertyHalServiceIds.java) 静态映射：第 326–334 行把 `VehicleProperty.DOOR_POS`、`DOOR_MOVE`、`DOOR_LOCK`、`DOOR_CHILD_LOCK_ENABLED` 的读写权限均设为 `Car.PERMISSION_CONTROL_CAR_DOORS`；第 936–972 行 `getReadPermission`/`getWritePermission` 对非映射表内的 vendor 属性（`isVendorProperty()` 第 974–976 行按 `VehiclePropertyGroup.MASK` 判定）回退到 `Car.PERMISSION_VENDOR_EXTENSION`，其余返回 `null` 并在 `p.first == null`/`p.second == null` 时记录 `propId is not available for reading : 0x...` / `propId is not writable : 0x...`。第 321 行定义 `PERMISSION_CAR_VENDOR_NOT_ACCESSIBLE = 0xF0000000`，第 1111–1112 行将其解析为 `null`，即供应商可对特定属性显式关闭 Android 侧访问。

AOSP 15 在 [CarPropertyService.java（15.0.0_r1）](上游原文/aosp-car-15/service/src/com/android/car/CarPropertyService.java) 中把读权限判断改为 `assertReadPermissionGranted()`（第 1166–1172 行）调用 `mPropertyHalService.isReadable(mContext, propertyId)`，并在 `validateSetParameters()`（第 1206–1219 行）引入 `mFeatureFlags.areaIdConfigAccess()`：按特性开关决定读取属性级还是「区域 ID 级」访问模式。基线与日志核对时应区分 14 与 15 的权限粒度，不能把 14 的报错文本直接套到 15 版。

### 2.3 Vehicle HAL AIDL 接口与配置边界

[IVehicle.aidl](上游原文/aosp-vehicle-hal-14/aidl_api/android.hardware.automotive.vehicle/1/android/hardware/automotive/vehicle/IVehicle.aidl) 第 35–45 行以 `@VintfStability` 冻结接口，声明 `getAllPropConfigs()`、`getPropConfigs(int[])`、`getValues(callback, GetValueRequests)`、`setValues(callback, SetValueRequests)`、`subscribe(callback, SubscribeOptions[], int maxSharedMemoryFileCount)`、`unsubscribe`、`returnSharedMemory`，并限定 `INVALID_MEMORY_ID = 0`、`MAX_SHARED_MEMORY_FILES_PER_CLIENT = 3`。[VehiclePropConfig.aidl](上游原文/aosp-vehicle-hal-14/aidl_api/android.hardware.automotive.vehicle/1/android/hardware/automotive/vehicle/VehiclePropConfig.aidl) 第 36–45 行定义 `prop`、`access`、`changeMode`、`areaConfigs`、`configArray`、`configString`、`minSampleRate`、`maxSampleRate`：CarService 的权限映射以上述 `prop` 与 `access` 为前提，HAL 实现的 `getAllPropConfigs` 返回内容决定车机实际暴露哪些属性。AOSP 14 的 `CarServiceUtils.java` 第 673–683 行还保留 HIDL 转换函数 `subscribeOptionsToHidl()` 并注明 HIDL 后端不支持 `areaId`，核对车载以太网上的旧 HIDL HAL 时需按该分支解读。

### 2.4 蓝队基线：权限、证书校验与调试端口关闭

- **车控权限基线**：核对 `Car.PERMISSION_CONTROL_CAR_DOORS`、`PERMISSION_CAR_POWER`、`PERMISSION_CAR_DIAGNOSTIC_*`、`PERMISSION_VENDOR_EXTENSION` 的授予清单，只授予系统签名或白名单预装包；对 `PERMISSION_CAR_VENDOR_NOT_ACCESSIBLE` 标记的属性确认无第三方应用可读。
- **证书校验基线**：IVI 与云端/TSP 的 TLS 连接须校验证书链、主机名与有效期，禁止 `setAllowAllHostnameVerifier`/自定义信任全部证书的调试实现；服务端侧 TLS 与 MQTT 认证/ACL 参数见 [TCU与Telematics机制.md](TCU与Telematics机制.md) 与 [Mosquitto 检测映射](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/检测映射.md)。
- **调试端口基线**：关闭或按诊断会话鉴权暴露 ADB（5555/tcp）、`adb root`、UDS/DoIP 诊断服务、车机 shell/串口与工程模式；仅允许在产线/维修认证窗口开启，并记录开启时长与授权工单。
- **配置留痕**：保存 `CarPropertyConfig` 列表、`getAllPropConfigs()` 属性清单、SELinux 策略与已授予车控权限包列表的哈希基线，变更须与 OTA/维修单关联。

### 2.5 AOSP 14 与 15 差异及调试面核对项

| 核对项 | AOSP 14 `android-14.0.0_r1` | AOSP 15 `android-15.0.0_r1` | 基线影响 |
| --- | --- | --- | --- |
| 读权限入口 | `validateGetParameters()` 调 `assertReadPermissionGranted(propertyId)`（[CarPropertyService.java](上游原文/aosp-car-14/service/src/com/android/car/CarPropertyService.java) 961–967 行） | `assertReadPermissionGranted()` 调 `mPropertyHalService.isReadable(mContext, propertyId)`（[CarPropertyService.java（15）](上游原文/aosp-car-15/service/src/com/android/car/CarPropertyService.java) 1166–1172 行） | 异常文本与可读判定来源不同，不能跨版本套用同一条日志指纹 |
| 写权限粒度 | 属性级 `getAccess()` 与 `getWritePermission(propertyId)`（14 版 978–998 行） | `mFeatureFlags.areaIdConfigAccess()` 决定按属性级还是 `getAreaIdConfig(areaId).getAccess()`（15 版 1214–1219 行） | 15 版可按区域 ID 精细化授权，基线需记录 `areaIdConfigAccess` 开关状态 |
| 权限断言类 | `CarPermission.checkGranted()`（[CarPermission.java](上游原文/aosp-car-14/car-lib/src/com/android/car/internal/CarPermission.java) 40–60 行） | 同文件字节一致（见 `aosp-car-15` 归档） | `SecurityException` 中的权限名、PID、UID 口径可跨版本复用 |

调试面配置核对顺序：

1. 核对系统属性与启动参数中是否开启 `adb root`、持续 ADB 网络监听或工程模式入口，记录监听地址与会话来源。
2. 核对车载以太网端口清单，区分正常诊断服务（DoIP/UDS）与未鉴权调试服务，记录每个端口的授权工单与开放时间窗。
3. 核对 `car_product/sepolicy/private/carservice_app.te` 一类 SELinux 策略是否限制非系统域访问车控 HAL 与诊断节点。
4. 核对 IVI 证书信任库与 TLS 主机名校验实现，确认无全局信任或忽略校验的调试代码残留。

## 3. 检测观测与核对清单

| 层次 | 信号与日志/事件字段 | 误报边界 |
| --- | --- | --- |
| 车控权限拒绝 | `SecurityException("client does not have permission:" + permission + " pid:" + <PID> + " uid:" + <UID>)`、`requires <PERMISSION>`；`CarPermission.assertGranted()` 抛出的调用 PID/UID | 系统 OTA 或诊断工具在授权窗口内调用高权限属性会产生同类拒绝；须与预装包白名单和维修工单核对 |
| 属性读写校验 | `Platform does not have permission to write value for property ID`、`propId is not writable : 0x...`、`Property is not writable`、`value to set must be greater than or equal to the area ID min value`、`unwritable states` | 应用传参错误、车型选装导致属性缺失、14/15 特性开关差异均会产生相同异常，不等于越权 |
| Vehicle HAL 接口 | `getAllPropConfigs()` 属性集合突增、vendor 属性 `PERMISSION_VENDOR_EXTENSION` 回退、共享内存文件数超过 `MAX_SHARED_MEMORY_FILES_PER_CLIENT = 3` | 供应商 HAL 升级、售后更换域控会改变属性清单；先比对基线哈希与变更单 |
| 调试与诊断面 | 5555/tcp ADB 监听、`adb root`/`su` 进程、DoIP/UDS 诊断会话开启、工程模式入口调用、串口 shell 登录 | 产线刷写、4S 店诊断与研发样车会短时开启；按授权窗口过滤 |
| TLS/证书与 MQTT | 证书链验证失败、主机名不匹配、过期证书、TLS 版本低于 1.2、匿名 CONNECT、ACL 拒绝主题与 `$SYS` 写入 | 测试台自签 CA 与离线调试代理会触发同类事件；仅与已部署 CA 基线核对 |
| 观测口径 | 以 `logcat` 中 `CarService`/`CarPropertyService`/`PropertyHalServiceIds` 标签、UID/PID、propertyId（十六进制）与时间戳做关联；网络侧以车载以太网 TCP/DoIP 会话和 TLS 握手记录为旁证 | 本地缓存的 `CarPropertyConfig` 不能证明 HAL 实际执行结果；权限拒绝只代表决策被拒，不代表车辆状态被改变 |

- 占位符与示例约束：实验记录使用 `<UID>`、`<PID>`、`<PROPERTY_ID>`、`<VIN>`、`<TSP_HOST>`、`<CA_BUNDLE>`；地址仅用回环或 `192.0.2.0/24` 文档网段，不写入真实车辆标识、VIN、证书或 TSP 端点。
- 核对顺序：先核对调用包签名与车控权限授予表，再核对 propertyId 与访问模式，最后结合调试端口与 TLS 握手记录判断是否存在异常会话。
- ATT&CK ID：写卡时核对（本页只提供 AOSP 源码机制与字段口径，不强行映射 technique ID）。
- 版本差异：本文以 AOSP 14 `android-14.0.0_r1` 为主、AOSP 15 `android-15.0.0_r1` 为对照；具体量产车机可能基于厂商分支或 HIDL/AIDL 混合后端，写卡时须重新核对属性清单与报错文本。

### 3.1 隔离核对流程（未执行）

1. 在离线台架记录 `getAllPropConfigs()` 属性清单、车控权限授予表与 `<CA_BUNDLE>` 指纹，形成只读基线并计算文件哈希。
2. 用无车控权限的测试包调用只读属性与写属性，核对 `SecurityException` 文本是否包含预期权限名、`<UID>` 与 `<PID>`；仅在自有台架进行。
3. 用带授权权限的测试包分别传入越界值与不可写状态，核对 `validateSetParameters()` 的最小/最大值、枚举与 `unwritable states` 拒绝分支。
4. 核对 ADB、DoIP/UDS 与串口调试面的默认关闭状态，记录开启授权窗口与关闭后的端口复查结果。
5. 将权限拒绝、值域拒绝、TLS 失败与调试面开启四类事件按时间线分列，不合并为单一结论；输出仅保留脱敏字段。

## 4. 来源与许可

- 来源 1：AOSP `platform/packages/services/Car`（<https://android.googlesource.com/platform/packages/services/Car>），库内 [上游原文/aosp-car-14/](上游原文/aosp-car-14/) 与 [上游原文/aosp-car-15/](上游原文/aosp-car-15/)；固定 tag `android-14.0.0_r1` / `f9a252f4a3b621daabd330531fce555300a1d4c0`、`android-15.0.0_r1` / `eddd1b5e71510b8e4ab14f386203db2d936d856e`；取得 2026-12-24；许可 Apache License 2.0（见 `aosp-car-14/README.md` 许可头与 `aosp-vehicle-hal-14/NOTICE`）。**独立归档，不并入自写 MIT 内容**。
- 来源 2：AOSP `platform/hardware/interfaces`（<https://android.googlesource.com/platform/hardware/interfaces>），库内 [上游原文/aosp-vehicle-hal-14/](上游原文/aosp-vehicle-hal-14/)；固定 tag `android-14.0.0_r1` / `40e9f1537e308ed49e3b561ce333e3f2bb64f31e`；取得 2026-12-24；许可 Apache License 2.0（`NOTICE`）。**独立归档，不并入自写 MIT 内容**。
- 来源 3：Eclipse Mosquitto `v2.1.4` / `d69b6b757d05857fc54fd3c12628f22cf4b1540d`（从库内 [Mosquitto 上游原文](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/README.md) 复制），库内 [上游原文/mosquitto-v2.1.4/](上游原文/mosquitto-v2.1.4/)；取得 2026-12-24；许可 EPL-2.0 OR BSD-3-Clause（`LICENSE.txt`、`epl-v20`、`edl-v10`）。**独立归档，不并入自写 MIT 内容**。
- 复用来源：[Android 权限模型](../../../移动安全/安卓/权限模型/README.md)、[Mosquitto 检测映射](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/检测映射.md)，均为库内相对链接，不重复归档。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录 AOSP 14/15 权限与 Vehicle HAL 条款用于 IVI 机制学习与蓝队基线核对，不编译 AOSP、不连接真实车辆或 TSP 服务。
- 证据状态：静态摘录。
