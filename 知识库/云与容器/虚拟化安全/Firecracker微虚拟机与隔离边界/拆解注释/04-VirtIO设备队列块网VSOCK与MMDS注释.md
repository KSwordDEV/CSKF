# 拆解注释 04：VirtIO 设备、队列、块/网络/VSOCK、Balloon 与 MMDS

本篇围绕 Firecracker 标签 `v1.19.0`（annotated tag 对象 `70df2d2d9f934895f3bf04e563f4c3fa6bd14dfb`，解引用提交 `2877ca690fcb45557ec9322bd5cca36a5883d941`，提交日期 2026-12-16）的 virtio 设备接口与队列、块设备请求与拓扑、网络设备 MMDS 转发与 TAP、vsock 与 balloon 设备、PCI 段、MMDS JSON 补丁与令牌、数据存储上限以及令牌桶限速器，节选 28 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/firecracker-v1.19.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Firecracker、jailer、Cargo 或任何依赖，未运行任何设备 I/O、microVM、MMDS 请求或测试，结论未执行、未实测。

## 一、virtio 设备接口与队列机制

### 1. virtio/device.rs：设备状态、设备类型与已协商特性不变量

原文件 `src/vmm/src/devices/virtio/device.rs` L28-110：
```rust
pub struct ActiveState {
    pub mem: GuestMemoryMmap,
    pub interrupt: Arc<dyn VirtioInterrupt>,
}

/// Enum that indicates if a VirtioDevice is inactive or has been activated
/// and memory attached to it.
#[derive(Debug)]
pub enum DeviceState {
    Inactive,
    Activated(ActiveState),
}

impl DeviceState {
    /// Checks if the device is activated.
    pub fn is_activated(&self) -> bool {
        match self {
            DeviceState::Inactive => false,
            DeviceState::Activated(_) => true,
        }
    }

    /// Gets the memory and interrupt attached to the device if it is activated.
    pub fn active_state(&self) -> Option<&ActiveState> {
        match self {
            DeviceState::Activated(state) => Some(state),
            DeviceState::Inactive => None,
        }
    }
}

/// Type of a virtio device
/// Represent it as u8 to give it a known size.
/// All used types fit in u8.
#[allow(clippy::cast_possible_truncation)]
#[repr(u8)]
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum VirtioDeviceType {
    Net = virtio_ids::VIRTIO_ID_NET as u8,
    Block = virtio_ids::VIRTIO_ID_BLOCK as u8,
    Rng = virtio_ids::VIRTIO_ID_RNG as u8,
    Balloon = virtio_ids::VIRTIO_ID_BALLOON as u8,
    Vsock = virtio_ids::VIRTIO_ID_VSOCK as u8,
    Mem = virtio_ids::VIRTIO_ID_MEM as u8,
    Pmem = virtio_ids::VIRTIO_ID_PMEM as u8,
}

/// Unique identifier for a virtio device: its type and string ID.
pub type VirtioDeviceId = (VirtioDeviceType, String);

/// Identifies a virtio device in log lines. Displays as `<type>:<id>`, e.g.
/// `Block:rootfs`; use it as `"[{}] ..."`.
#[derive(Debug, Clone, Copy)]
pub struct VirtioDeviceLabel<'a> {
    device_type: VirtioDeviceType,
    id: &'a str,
}

impl fmt::Display for VirtioDeviceLabel<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:?}:{}", self.device_type, self.id)
    }
}

/// Trait for virtio devices to be driven by a virtio transport.
///
/// The lifecycle of a virtio device is to be moved to a virtio transport, which will then query the
/// device. The virtio devices needs to create queues, events and event fds for interrupts and
/// expose their queue configuration, events, and interrupt state to the transport.
pub trait VirtioDevice: AsAny + MutEventSubscriber + Send {
    /// Get the available features offered by device.
    fn avail_features(&self) -> u64;

    /// Get acknowledged features of the driver.
    fn acked_features(&self) -> u64;

    /// Set acknowledged features of the driver.
    /// This function must maintain the following invariant:
    /// - self.avail_features() & self.acked_features() = self.get_acked_features()
    fn set_acked_features(&mut self, acked_features: u64);

    /// Check if virtio device has negotiated given feature.
    fn has_feature(&self, feature: u64) -> bool {
```

`ActiveState` 保存激活后的 guest 内存与中断对象，`DeviceState` 只有未激活与已激活两态；`VirtioDeviceType` 枚举网络、块、随机数、balloon、vsock、virtio-mem 与 pmem 七类设备并给出日志标签格式 `<类型>:<id>`。`VirtioDevice` trait 要求实现者维护不变量：可用特性与已协商特性按位与后等于设备实际已协商特性，且通过 `set_acked_features` 更新；该不变量防止 guest 声明设备从未提供的特性。

### 2. virtio/device.rs：事件 fd 通知、排空与激活门控

原文件 `src/vmm/src/devices/virtio/device.rs` L277-311：
```rust
    /// Notify all queues by writing to the eventfds.
    fn notify_queue_events(&mut self) {
        info!("[{}] notifying queues", self.label());
        for i in 0..self.num_queues() {
            let eventfd = self
                .queue_event(i)
                .expect("queue event must exist for each advertised queue");
            if let Err(err) = eventfd.write(1) {
                error!("[{}] error notifying queue {}: {}", self.label(), i, err);
            }
        }
    }

    /// Drain all queue notification eventfds, discarding any pending
    /// notifications. This is used if a notification arrives while a device
    /// is being reset and before it's activated again.
    fn drain_queue_events(&self) {
        for i in 0..self.num_queues() {
            let event = self
                .queue_event(i)
                .expect("queue event must exist for each advertised queue");
            let _ = event.read();
        }
    }

    /// Kick the device, as if it had received external events.
    fn kick(&mut self) {
        if self.is_activated() {
            self.notify_queue_events();
        }
    }

    /// Prepare the device for saving its state
    fn prepare_save(&mut self) {}
}
```

`notify_queue_events` 遍历所有队列向各自 eventfd 写 1，写失败记录错误但不中断；`drain_queue_events` 读掉所有队列通知，用于设备复位后、再次激活前丢弃迟到通知。`kick` 只在设备已激活时通知队列，避免向尚未激活的设备注入无效事件；`prepare_save` 默认空实现，供设备在保存前执行自定义准备。

### 3. virtio/queue.rs：队列常量、错误与 InvalidAvailIdx 的安全说明

原文件 `src/vmm/src/devices/virtio/queue.rs` L22-55：
```rust
const RING_HEADER_SIZE: usize = 2 * std::mem::size_of::<u16>();

/// Max size of virtio queues offered by firecracker's virtio devices.
pub(super) const FIRECRACKER_MAX_QUEUE_SIZE: u16 = 256;

#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum QueueError {
    /// Descriptor index out of bounds: {0}.
    DescIndexOutOfBounds(u16),
    /// Failed to write value into the virtio queue used ring: {0}
    MemoryError(#[from] vm_memory::GuestMemoryError),
    /// Pointer is not aligned properly: {0:#x} not {1}-byte aligned.
    PointerNotAligned(usize, usize),
    /// Attempt to use virtio queue that is not marked ready
    NotReady,
    /// Virtio queue with invalid size: {0}
    InvalidSize(u16),
}

/// Error type indicating the guest configured a virtio queue such that the avail_idx field would
/// indicate there are more descriptors to process than the queue actually has space for.
///
/// Should this error bubble up to the event loop, we exit Firecracker, since this could be a
/// potential malicious driver scenario. This way we also eliminate the risk of repeatedly
/// logging and potentially clogging the microVM through the log system.
#[derive(Debug, thiserror::Error, PartialEq, Eq)]
#[error(
    "The number of available virtio descriptors {reported_len} is greater than queue size: \
     {queue_size}!"
)]
pub struct InvalidAvailIdx {
    queue_size: u16,
    reported_len: u16,
}
```

队列环形索引头部大小为两个 `u16`，Firecracker 各 virtio 设备支持的最大队列长度为 256。`QueueError` 覆盖描述符索引越界、guest 内存错误、指针对齐错误、队列未就绪与非法大小；单独的 `InvalidAvailIdx` 用于 guest 报告的可用描述符数量大于队列容量，文档注释指出若该错误冒泡到事件循环就会退出 Firecracker，因为这可能是恶意驱动，同时避免反复打日志拖垮 microVM。

### 4. virtio/queue.rs：DescriptorChain 的 ttl 与边界检查

原文件 `src/vmm/src/devices/virtio/queue.rs` L89-175：
```rust
pub struct DescriptorChain {
    desc_table: GuestMemorySlice,

    queue_size: u16,
    ttl: u16, // used to prevent infinite chain cycles

    /// Index into the descriptor table
    pub index: u16,

    /// Guest physical address of device specific data
    pub addr: GuestAddress,

    /// Length of device specific data
    pub len: u32,

    /// Includes next, write, and indirect bits
    pub flags: u16,

    /// Index into the descriptor table of the next descriptor if flags has
    /// the next bit set
    pub next: u16,
}

impl DescriptorChain {
    /// Creates a new `DescriptorChain` from the given descriptor table.
    ///
    /// Note that the desc_table and queue_size are assumed to be validated by the caller.
    fn checked_new(desc_table: GuestMemorySlice, queue_size: u16, index: u16) -> Option<Self> {
        if queue_size <= index {
            return None;
        }

        // SAFETY: initialization aligns the table, and descriptor-sized offsets preserve
        // alignment. The caller keeps the mapping alive.
        let desc = unsafe {
            desc_table
                .read_obj::<Descriptor>(usize::from(index) * std::mem::size_of::<Descriptor>())
        }
        .expect("virtio ring access outside the range validated at activation");
        let chain = DescriptorChain {
            desc_table,
            queue_size,
            ttl: queue_size,
            index,
            addr: GuestAddress(desc.addr),
            len: desc.len,
            flags: desc.flags,
            next: desc.next,
        };

        if chain.is_valid() { Some(chain) } else { None }
    }

    fn is_valid(&self) -> bool {
        !self.has_next() || self.next < self.queue_size
    }

    /// Gets if this descriptor chain has another descriptor chain linked after it.
    pub fn has_next(&self) -> bool {
        self.flags & VIRTQ_DESC_F_NEXT != 0 && self.ttl > 1
    }

    /// If the driver designated this as a write only descriptor.
    ///
    /// If this is false, this descriptor is read only.
    /// Write only means the emulated device can write and the driver can read.
    pub fn is_write_only(&self) -> bool {
        self.flags & VIRTQ_DESC_F_WRITE != 0
    }

    /// Gets the next descriptor in this descriptor chain, if there is one.
    ///
    /// Note that this is distinct from the next descriptor chain returned by [`Queue::pop`], which
    /// is the head of the next _available_ descriptor chain.
    #[inline(always)]
    pub fn next_descriptor(&self) -> Option<Self> {
        if self.has_next() {
            DescriptorChain::checked_new(self.desc_table, self.queue_size, self.next).map(
                |mut c| {
                    c.ttl = self.ttl - 1;
                    c
                },
            )
        } else {
            None
        }
    }
```

`DescriptorChain` 含描述符表切片、队列大小、用于防止无限环的 `ttl`（初值等于队列大小）以及当前描述符字段。`checked_new` 在索引不小于队列大小时直接返回空；读取描述符后构造链并校验：若标志包含 NEXT 且 `ttl` 大于 1，则 `next` 必须小于队列大小，否则链无效。`next_descriptor` 在存在下一个描述符时递归构造并把 `ttl` 减一，直到 `ttl` 为 1 时 `has_next` 返回假，从而把环遍历限制在队列大小步内。

### 5. virtio/queue.rs：队列对齐要求与 initialize 约束

原文件 `src/vmm/src/devices/virtio/queue.rs` L338-377：
```rust
    pub fn initialize<M: GuestMemoryBackend + DirtyTracking>(
        &mut self,
        mem: &M,
    ) -> Result<(), QueueError> {
        if !self.config.ready {
            return Err(QueueError::NotReady);
        }

        if self.config.size > self.config.max_size
            || self.config.size == 0
            || (self.config.size & (self.config.size - 1)) != 0
        {
            return Err(QueueError::InvalidSize(self.config.size));
        }

        // The ring accessors use aligned volatile accesses, so the addresses below must be
        // aligned. A broken or fuzzed snapshot can restore a misaligned one.
        //
        // Specification of the alignments:
        // https://docs.oasis-open.org/virtio/virtio/v1.2/csd01/virtio-v1.2-csd01.html#x1-350007
        // > ================ ==========
        // > Virtqueue Part    Alignment
        // > ================ ==========
        // > Descriptor Table 16
        // > Available Ring   2
        // > Used Ring        4
        // > ================ ==========
        Self::check_alignment(self.config.desc_table_address, 16)?;
        Self::check_alignment(self.config.avail_ring_address, 2)?;
        Self::check_alignment(self.config.used_ring_address, 4)?;

        self.desc_table =
            GuestMemorySlice::new(mem, self.config.desc_table_address, self.desc_table_size())?;
        self.avail_ring =
            GuestMemorySlice::new(mem, self.config.avail_ring_address, self.avail_ring_size())?;
        self.used_ring =
            GuestMemorySliceMut::new(mem, self.config.used_ring_address, self.used_ring_size())?;

        Ok(())
    }
```

`initialize` 依次检查队列 `ready` 标志（否则 `NotReady`）、大小非 0、为 2 的幂且不超过最大大小（否则 `InvalidSize`）；然后按规范检查描述符表 16 字节、可用环 2 字节、已用环 4 字节对齐，注释指出快照恢复的错误地址也可能触发这些检查。通过后才创建描述符表只读切片、可用环只读切片与已用环可变切片，使后续越界访问在切片构造时即被拒绝。

### 6. virtio/queue.rs：可用环通知抑制、avail_event 与 prepare_kick

原文件 `src/vmm/src/devices/virtio/queue.rs` L607-680：
```rust
    fn try_enable_notification(&mut self) -> Result<bool, InvalidAvailIdx> {
        // If the device doesn't use notification suppression, we'll continue to get notifications
        // no matter what.
        if !self.uses_notif_suppression {
            return Ok(true);
        }

        let len = self.len();
        if len != 0 {
            // The number of descriptor chain heads to process should always
            // be smaller or equal to the queue size.
            if len > self.config.size {
                return Err(InvalidAvailIdx {
                    queue_size: self.config.size,
                    reported_len: len,
                });
            }
            return Ok(false);
        }

        // Set the next expected avail_idx as avail_event.
        self.used_ring_avail_event_set(self.next_avail.0);

        // Make sure all subsequent reads are performed after we set avail_event.
        fence(Ordering::SeqCst);

        // If the actual avail_idx is different than next_avail one or more descriptors can still
        // be consumed from the available ring.
        Ok(self.next_avail.0 == self.avail_ring_idx_get())
    }

    /// Enable notification suppression.
    pub fn enable_notif_suppression(&mut self) {
        self.uses_notif_suppression = true;
    }

    /// Arm `avail_event` at the current `avail.idx` so the driver's next
    /// publish produces a notification. Unlike [`Self::try_enable_notification`],
    /// does not require the queue to be drained and does not recheck
    /// `avail.idx`; only correct when the driver does not add to the avail
    /// ring until it has observed our used-ring update.
    pub fn enable_notification(&mut self) {
        if !self.uses_notif_suppression {
            return;
        }

        self.used_ring_avail_event_set(self.avail_ring_idx_get());
        fence(Ordering::Release);
    }

    /// Check if we need to kick the guest.
    ///
    /// Please note this method has side effects: once it returns `true`, it considers the
    /// driver will actually be notified, and won't return `true` again until the driver
    /// updates `used_event` and/or the notification conditions hold once more.
    ///
    /// This is similar to the `vring_need_event()` method implemented by the Linux kernel.
    pub fn prepare_kick(&mut self) -> bool {
        // If the device doesn't use notification suppression, always return true
        if !self.uses_notif_suppression {
            return true;
        }

        // We need to expose used array entries before checking the used_event.
        fence(Ordering::SeqCst);

        let new = self.next_used;
        let old = self.next_used - self.num_added;
        let used_event = Wrapping(self.avail_ring_used_event_get());

        self.num_added = Wrapping(0);

        new - used_event - Wrapping(1) < new - old
    }
```

`try_enable_notification` 在不使用通知抑制时直接返回真；否则若队列仍有待处理描述符且数量超过队列大小，返回 `InvalidAvailIdx`，否则继续处理；队列为空时把下一个可用索引写入 `avail_event`，以 `SeqCst` 屏障后比较实际可用索引是否等于它。`enable_notification` 以当前可用索引写 `avail_event` 并加 `Release` 屏障。`prepare_kick` 通过 `new - used_event - 1 < new - old` 判断是否需要中断 guest，并把本轮计数清零。

## 二、块设备、网络与 TAP

### 7. block request.rs：请求完成状态、错误计数与状态字节写回

原文件 `src/vmm/src/devices/virtio/block/virtio/request.rs` L98-141：
```rust
pub struct PendingRequest {
    r#type: RequestType,
    data_len: u32,
    status_addr: GuestAddress,
    desc_idx: u16,
}

impl PendingRequest {
    fn write_status_and_finish(
        self,
        status: &Status,
        mem: &GuestMemoryMmap,
        block_metrics: &BlockDeviceMetrics,
    ) -> FinishedRequest {
        let (num_bytes_to_mem, status_code) = match status {
            Status::Ok { num_bytes_to_mem } => {
                (*num_bytes_to_mem, u8::try_from(VIRTIO_BLK_S_OK).unwrap())
            }
            Status::IoErr {
                num_bytes_to_mem,
                err,
            } => {
                block_metrics.invalid_reqs_count.inc();
                error!(
                    "Failed to execute {:?} virtio block request: {:?}",
                    self.r#type, err
                );
                (*num_bytes_to_mem, u8::try_from(VIRTIO_BLK_S_IOERR).unwrap())
            }
            Status::Unsupported { op } => {
                block_metrics.invalid_reqs_count.inc();
                error!("Received unsupported virtio block request: {}", op);
                (0, u8::try_from(VIRTIO_BLK_S_UNSUPP).unwrap())
            }
        };

        let num_bytes_to_mem = mem
            .write_obj(status_code, self.status_addr)
            .map(|_| {
                // Account for the status byte
                num_bytes_to_mem + 1
            })
            .unwrap_or_else(|err| {
                error!("Failed to write virtio block status: {:?}", err);
```

`PendingRequest::write_status_and_finish` 按 `Status` 决定写回 guest 的 virtio-blk 状态字节与已传输字节数：成功写 `VIRTIO_BLK_S_OK`，IO 错误递增 `invalid_reqs_count` 并记录错误后写 `VIRTIO_BLK_S_IOERR`，不支持的操作同样计数并写 `VIRTIO_BLK_S_UNSUPP`。写状态字节到 guest 失败时也记录错误并把返回长度视为 0，即丢弃该描述符的完成长度。

### 8. block request.rs：请求头、discard 结构、小端假设与链解析

原文件 `src/vmm/src/devices/virtio/block/virtio/request.rs` L211-310：
```rust
pub struct RequestHeader {
    request_type: u32,
    _reserved: u32,
    sector: u64,
}

// SAFETY: Safe because RequestHeader only contains plain data.
unsafe impl ByteValued for RequestHeader {}

#[derive(Debug, Copy, Clone, Default)]
#[repr(C)]
pub struct DiscardWriteZeroes {
    sector: u64,
    num_sectors: u32,
    flags: u32,
}

// SAFETY: Safe because DiscardWriteZeroes only contains plain data and has no padding.
unsafe impl ByteValued for DiscardWriteZeroes {}

/// Size of a single discard range descriptor, as fixed by the virtio specification.
const DISCARD_RANGE_SIZE: u32 = 16;
const _: () = assert!(size_of::<DiscardWriteZeroes>() == DISCARD_RANGE_SIZE as usize);

impl RequestHeader {
    pub fn new(request_type: u32, sector: u64) -> RequestHeader {
        RequestHeader {
            request_type,
            _reserved: 0,
            sector,
        }
    }
    /// Reads the request header from GuestMemoryMmap starting at `addr`.
    ///
    /// Virtio 1.0 specifies that the data is transmitted by the driver in little-endian
    /// format. Firecracker currently runs only on little endian platforms so we don't
    /// need to do an explicit little endian read as all reads are little endian by default.
    /// When running on a big endian platform, this code should not compile, and support
    /// for explicit little endian reads is required.
    #[cfg(target_endian = "little")]
    fn read_from(memory: &GuestMemoryMmap, addr: GuestAddress) -> Result<Self, VirtioBlockError> {
        let request_header: RequestHeader = memory
            .read_obj(addr)
            .map_err(VirtioBlockError::GuestMemory)?;
        Ok(request_header)
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct Request {
    pub r#type: RequestType,
    pub data_len: u32,
    pub status_addr: GuestAddress,
    sector: u64,
    data_addr: GuestAddress,
}

impl Request {
    pub fn parse(
        avail_desc: &DescriptorChain,
        mem: &GuestMemoryMmap,
        num_disk_sectors: u64,
    ) -> Result<Request, VirtioBlockError> {
        // The head contains the request type which MUST be readable.
        if avail_desc.is_write_only() {
            return Err(VirtioBlockError::UnexpectedWriteOnlyDescriptor);
        }

        let request_header = RequestHeader::read_from(mem, avail_desc.addr)?;
        let mut req = Request {
            r#type: RequestType::from(request_header.request_type),
            sector: request_header.sector,
            data_addr: GuestAddress(0),
            data_len: 0,
            status_addr: GuestAddress(0),
        };

        let data_desc;
        let status_desc;
        let desc = avail_desc
            .next_descriptor()
            .ok_or(VirtioBlockError::DescriptorChainTooShort)?;

        if !desc.has_next() {
            status_desc = desc;
            // Only flush requests are allowed to skip the data descriptor.
            if req.r#type != RequestType::Flush {
                return Err(VirtioBlockError::DescriptorChainTooShort);
            }
        } else {
            data_desc = desc;
            status_desc = data_desc
                .next_descriptor()
                .ok_or(VirtioBlockError::DescriptorChainTooShort)?;

            if data_desc.is_write_only()
                && (req.r#type == RequestType::Out || req.r#type == RequestType::Discard)
            {
                return Err(VirtioBlockError::UnexpectedWriteOnlyDescriptor);
            }
```

请求头由类型、保留字段与 64 位扇区号组成并实现 `ByteValued`；`DiscardWriteZeroes` 为 16 字节并用编译期断言检查大小。注释说明 virtio 1.0 要求小端传输，而 Firecracker 仅在 little-endian 平台运行，因此直接读取结构体；到 big-endian 平台该代码应无法编译。`Request::parse` 要求头部描述符可读，缺少后续描述符或除 Flush 外缺少数据描述符时报 `DescriptorChainTooShort`，并拒绝类型为 Out 或 Discard 的只写数据描述符。

### 9. block device.rs：磁盘文件打开权限与 VMDK 只读要求

原文件 `src/vmm/src/devices/virtio/block/virtio/device.rs` L63-110：
```rust
pub struct DiskProperties {
    pub file_engine: FileEngine,
    pub nsectors: u64,
    pub image_id: [u8; VIRTIO_BLK_ID_BYTES as usize],
}

impl DiskProperties {
    // Helper function that opens the file with the proper access permissions
    fn open_file(disk_image_path: &str, is_disk_read_only: bool) -> Result<File, VirtioBlockError> {
        OpenOptions::new()
            .read(true)
            .write(!is_disk_read_only)
            .open(PathBuf::from(&disk_image_path))
            .map_err(|x| VirtioBlockError::BackingFile(x, disk_image_path.to_string()))
    }

    // Helper function that gets the size of the file
    fn file_size(disk_image_path: &str, disk_image: &mut File) -> Result<u64, VirtioBlockError> {
        let disk_size = disk_image
            .seek(SeekFrom::End(0))
            .map_err(|x| VirtioBlockError::BackingFile(x, disk_image_path.to_string()))?;

        // We only support disk size, which uses the first two words of the configuration space.
        // If the image is not a multiple of the sector size, the tail bits are not exposed.
        if disk_size % u64::from(SECTOR_SIZE) != 0 {
            warn!(
                "Disk size {} is not a multiple of sector size {}; the remainder will not be \
                 visible to the guest.",
                disk_size, SECTOR_SIZE
            );
        }

        Ok(disk_size)
    }

    fn from_disk_image(
        disk_image_path: &str,
        mut disk_image: File,
        is_disk_read_only: bool,
        file_engine_type: FileEngineType,
        image_format: DiskImageFormat,
    ) -> Result<(FileEngine, u64), VirtioBlockError> {
        match image_format {
            DiskImageFormat::Vmdk => {
                if !is_disk_read_only {
                    return Err(VirtioBlockError::FileEngine(block_io::BlockIoError::Vmdk(
                        block_io::VmdkIoError::RequiresReadOnly,
                    )));
```

`DiskProperties` 保存文件引擎、扇区数、镜像 id 与缓冲；`open_file` 总是允许读，写权限取决于 `is_disk_read_only` 的反值，失败时错误携带路径。`file_size` 通过 seek 到末尾取大小，若大小不是扇区大小整数倍则告警并说明余数对 guest 不可见。`from_disk_image` 对 VMDK 镜像要求必须只读，否则返回 `VmdkIoError::RequiresReadOnly`，说明 VMDK 解析路径不支持写语义。

### 10. block device.rs：块大小与拓扑计算、配置空间结构

原文件 `src/vmm/src/devices/virtio/block/virtio/device.rs` L278-337：
```rust
fn calculate_blk_size_and_topology(
    attrs: BlockDeviceAttributes,
) -> Option<(u32, VirtioBlkTopology)> {
    // It is used as a divisor, so check just in case
    if attrs.logical_block_size == 0 {
        return None;
    }

    // This can technically be replaced by `(physical / logical).trailing_zeroes()`, but it assumes
    // that the devision always results in a power of 2 value. Just in case we do the loop
    // approach.
    let mut physical_block_exp: u8 = 0;
    let mut size = attrs.physical_block_size;
    while attrs.logical_block_size < size {
        physical_block_exp += 1;
        size >>= 1;
    }

    let min_io_size =
        u16::try_from(attrs.min_io_size / attrs.logical_block_size).unwrap_or(u16::MAX);
    let opt_io_size = attrs.opt_io_size / attrs.logical_block_size;

    let topology = VirtioBlkTopology {
        physical_block_exp,
        alignment_offset: 0,
        min_io_size,
        opt_io_size,
    };
    Some((attrs.logical_block_size, topology))
}

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[repr(C)]
pub struct VirtioBlkTopology {
    /// number of logical blocks per physical block (log2)
    pub physical_block_exp: u8,
    /// offset of first aligned logical block
    pub alignment_offset: u8,
    /// suggested minimum I/O size in blocks
    pub min_io_size: u16,
    /// optimal (suggested maximum) I/O size in blocks
    pub opt_io_size: u32,
}

#[derive(Debug, Clone, Copy, Eq, PartialEq)]
#[repr(C)]
pub struct ConfigSpace {
    pub capacity: u64,
    pub size_max: u32,
    pub seg_max: u32,
    pub geometry: u32,
    pub blk_size: u32,
    pub topology: VirtioBlkTopology,
    pub wce: u8,
    pub unused: u8,
    pub num_queues: u16,
    pub max_discard_sectors: u32,
    pub max_discard_seg: u32,
    pub discard_sector_alignment: u32,
}
```

`calculate_blk_size_and_topology` 在逻辑块大小为 0 时返回 `None`，因为后续要作为除数；物理块指数用循环右移逐位计算，注释说明不假设物理/逻辑商一定是 2 的幂；`min_io_size` 除以逻辑块大小后饱和到 `u16::MAX`，`opt_io_size` 同样按逻辑块单位换算，alignment offset 固定 0。`VirtioBlkTopology` 与 `ConfigSpace` 都用 `repr(C)` 布局，后者包含容量、段上限、几何、块大小、拓扑、写缓存使能与队列/丢弃相关字段，反映 guest 可见的设备配置。

### 11. net device.rs：MMDS 转发、TOCTOU 说明、MAC 欺骗计数与 TAP 写出

原文件 `src/vmm/src/devices/virtio/net/device.rs` L500-592：
```rust
    fn write_to_mmds_or_tap(
        mmds_ns: Option<&mut MmdsNetworkStack>,
        rate_limiter: &mut RateLimiter,
        headers: &mut [u8],
        frame_iovec: &IoVecBuffer,
        tap: &mut Tap,
        guest_mac: Option<MacAddr>,
        net_metrics: &NetDeviceMetrics,
    ) -> Result<bool, NetError> {
        // There is a potential for a TOCTOU race condition here where,
        // when MMDS is enabled, the guest can rewrite packet headers between
        // the time that we check that a packet should be detoured to MMDS,
        // and the time that we forward it to the TAP.
        //
        // The implication of this is that a malicious guest can construct a
        // packet destined for the TAP (i.e., dest_ip != 169.254.169.254), then race
        // to overwrite the destination IP to 169.254.169.254. the packet will
        // then be sent over the TAP towards the host's IMDS store.
        //
        // We do not plan to fix this for a few reasons:
        //
        // 1. Without MMDS enabled, packets with destination IP 169.254.169.254
        //    will be forwarded to the TAP without filtering. Operators should
        //    not rely on MMDS for IMDS access control.
        // 2. Guest originated traffic is treated as untrusted and Firecracker
        //    does not filter IPv4 packets. Operators deploying Firecracker
        //    based services should implement host-level firewall rules to
        //    restrict guest egress traffic.
        // 3. Preventing this TOCTOU by copying packets to a host buffer
        //    before routing decisions would significantly reduce guest-to-host
        //    TCP throughput, which is not justifiable given the mitigations
        //    available at host-level.

        // Read the frame headers from the IoVecBuffer
        let max_header_len = headers.len();
        let header_len = frame_iovec
            .read_volatile_at(&mut &mut *headers, 0, max_header_len)
            .map_err(|err| {
                error!("Received malformed TX buffer: {:?}", err);
                net_metrics.tx_malformed_frames.inc();
                NetError::VnetHeaderMissing
            })?;

        let headers = frame_bytes_from_buf(&headers[..header_len]).inspect_err(|_| {
            error!("VNET headers missing in TX frame");
            net_metrics.tx_malformed_frames.inc();
        })?;

        if let Some(ns) = mmds_ns
            && ns.is_mmds_frame(headers)
        {
            let mut frame = vec![0u8; frame_iovec.len() as usize - vnet_hdr_len()];
            // Ok to unwrap here, because we are passing a buffer that has the exact size
            // of the `IoVecBuffer` minus the VNET headers.
            frame_iovec
                .read_exact_volatile_at(&mut frame, vnet_hdr_len())
                .unwrap();
            let _ = ns.detour_frame(&frame);
            METRICS.mmds.rx_accepted.inc();

            // MMDS frames are not accounted by the rate limiter.
            Self::rate_limiter_replenish_op(rate_limiter, u64::from(frame_iovec.len()));

            // MMDS consumed the frame.
            return Ok(true);
        }

        // This frame goes to the TAP.

        // Check for guest MAC spoofing.
        if let Some(guest_mac) = guest_mac {
            let _ = EthernetFrame::from_bytes(headers).map(|eth_frame| {
                if guest_mac != eth_frame.src_mac() {
                    net_metrics.tx_spoofed_mac_count.inc();
                }
            });
        }

        let _metric = net_metrics.tap_write_agg.record_latency_metrics();
        match frame_iovec.writev_to(tap) {
            Ok(_) => {
                let len = u64::from(frame_iovec.len());
                net_metrics.tx_bytes_count.add(len);
                net_metrics.tx_packets_count.inc();
                net_metrics.tx_count.inc();
            }
            Err(err) => {
                error!("Failed to write to tap: {:?}", err);
                net_metrics.tap_write_fails.inc();
            }
        };
        Ok(false)
    }
```

函数开头用大段注释记录一个已知 TOCTOU 竞争：guest 可在判定为 MMDS 帧之后、转发 TAP 之前改写目的 IP，使数据包发往主机 IMDS；注释说明不修复的三点理由——未启用 MMDS 时该地址本就直接转发、guest 流量应视为不可信且由主机防火墙过滤、先复制再路由会显著降低吞吐。随后读取帧头，头部畸形或缺 VNET 头时递增 `tx_malformed_frames` 并返回错误；若判定为 MMDS 帧则复制去头帧交给命名空间 `detour_frame`，递增 `rx_accepted` 并补回速率限制器令牌（MMDS 帧不计限速），返回已消费。发往 TAP 的帧若源 MAC 与配置不符只递增 `tx_spoofed_mac_count` 而不阻断，写出成功后统计字节/包数，失败递增 `tap_write_fails`。

### 12. net device.rs：process_tx 的队列消费、限速与 MMDS 响应触发

原文件 `src/vmm/src/devices/virtio/net/device.rs` L712-789：
```rust
    fn process_tx(&mut self) -> Result<(), DeviceError> {
        // This is safe since we checked in the event handler that the device is activated.
        let mem = &self.device_state.active_state().unwrap().mem;

        // The MMDS network stack works like a state machine, based on synchronous calls, and
        // without being added to any event loop. If any frame is accepted by the MMDS, we also
        // trigger a process_rx() which checks if there are any new frames to be sent, starting
        // with the MMDS network stack.
        let mut process_rx_for_mmds = false;
        let mut used_any = false;
        let tx_queue = &mut self.queues[TX_INDEX];

        while let Some(head) = tx_queue.pop_or_enable_notification()? {
            self.metrics
                .tx_remaining_reqs_count
                .add(tx_queue.len().into());
            let head_index = head.index;
            // Parse IoVecBuffer from descriptor head
            // SAFETY: This descriptor chain is only loaded once
            // virtio requests are handled sequentially so no two IoVecBuffers
            // are live at the same time, meaning this has exclusive ownership over the memory
            if unsafe { self.tx_buffer.load_descriptor_chain(mem, head).is_err() } {
                self.metrics.tx_fails.inc();
                tx_queue.add_used(head_index, 0)?;
                continue;
            };

            // We only handle frames that are up to MAX_BUFFER_SIZE
            if self.tx_buffer.len() as usize > MAX_BUFFER_SIZE {
                error!("net: received too big frame from driver");
                self.metrics.tx_malformed_frames.inc();
                tx_queue.add_used(head_index, 0)?;
                continue;
            }

            if !Self::rate_limiter_consume_op(
                &mut self.tx_rate_limiter,
                u64::from(self.tx_buffer.len()),
            ) {
                tx_queue.undo_pop();
                self.metrics.tx_rate_limiter_throttled.inc();
                break;
            }

            let frame_consumed_by_mmds = Self::write_to_mmds_or_tap(
                self.mmds_ns.as_mut(),
                &mut self.tx_rate_limiter,
                &mut self.tx_frame_headers,
                &self.tx_buffer,
                &mut self.tap,
                self.guest_mac,
                &self.metrics,
            )
            .unwrap_or(false);
            if frame_consumed_by_mmds && self.rx_buffer.used_bytes == 0 {
                // MMDS consumed this frame/request, let's also try to process the response.
                process_rx_for_mmds = true;
            }

            tx_queue.add_used(head_index, 0)?;
            used_any = true;
        }

        if !used_any {
            self.metrics.no_tx_avail_buffer.inc();
        }

        // Cleanup tx_buffer to ensure no two buffers point at the same memory
        self.tx_buffer.clear();
        self.try_signal_queue(NetQueue::Tx)?;

        // An incoming frame for the MMDS may trigger the transmission of a new message.
        if process_rx_for_mmds {
            self.process_rx()
        } else {
            Ok(())
        }
    }
```

`process_tx` 循环从发送队列取描述符链：加载失败记 `tx_fails` 并归还描述符，帧长超过 `MAX_BUFFER_SIZE` 记 `tx_malformed_frames` 并归还；随后尝试消耗 TX 限速令牌，失败时撤销取出动作、递增 `tx_rate_limiter_throttled` 并跳出循环，保留剩余请求待下次。成功则调用 `write_to_mmds_or_tap`，若该帧被 MMDS 消费且接收缓冲为空，标记需要运行 `process_rx`；每个请求处理完都归还描述符。循环结束后按是否处理过任何请求计 `no_tx_avail_buffer`，清理发送缓冲并尝试通知发送队列，最后必要时处理 MMDS 响应。

### 13. net tap.rs：/dev/net/tun 打开、IFF_TAP 标志与 offload ioctl

原文件 `src/vmm/src/devices/virtio/net/tap.rs` L119-185：
```rust
impl Tap {
    /// Create a TUN/TAP device given the interface name.
    /// # Arguments
    ///
    /// * `if_name` - the name of the interface.
    pub fn open_named(if_name: &str) -> Result<Tap, TapError> {
        // SAFETY: Open calls are safe because we give a constant null-terminated
        // string and verify the result.
        let fd = unsafe {
            libc::open(
                c"/dev/net/tun".as_ptr(),
                libc::O_RDWR | libc::O_NONBLOCK | libc::O_CLOEXEC,
            )
        };
        if fd < 0 {
            return Err(TapError::OpenTun(IoError::last_os_error()));
        }

        // SAFETY: We just checked that the fd is valid.
        let tuntap = unsafe { File::from_raw_fd(fd) };

        let terminated_if_name = build_terminated_if_name(if_name)?;
        let ifreq = IfReqBuilder::new()
            .if_name(&terminated_if_name)
            .flags(
                i16::try_from(generated::IFF_TAP | generated::IFF_NO_PI | generated::IFF_VNET_HDR)
                    .unwrap(),
            )
            .execute(&tuntap, TUNSETIFF())
            .map_err(|io_error| TapError::IfreqExecuteError(io_error, if_name.to_owned()))?;

        Ok(Tap {
            tap_file: tuntap,
            // SAFETY: Safe since only the name is accessed, and it's cloned out.
            if_name: unsafe { ifreq.ifr_ifrn.ifrn_name },
        })
    }

    /// Retrieve the interface's name as a str.
    pub fn if_name_as_str(&self) -> &str {
        let len = self
            .if_name
            .iter()
            .position(|x| *x == 0)
            .unwrap_or(IFACE_NAME_MAX_LEN);
        std::str::from_utf8(&self.if_name[..len]).unwrap_or("")
    }

    /// Set the offload flags for the tap interface.
    pub fn set_offload(&self, flags: c_uint) -> Result<(), TapError> {
        // SAFETY: ioctl is safe. Called with a valid tap fd, and we check the return.
        if unsafe { ioctl_with_val(&self.tap_file, TUNSETOFFLOAD(), c_ulong::from(flags)) } < 0 {
            return Err(TapError::SetOffloadFlags(IoError::last_os_error()));
        }

        Ok(())
    }

    /// Set the size of the vnet hdr.
    pub fn set_vnet_hdr_size(&self, size: c_int) -> Result<(), TapError> {
        // SAFETY: ioctl is safe. Called with a valid tap fd, and we check the return.
        if unsafe { ioctl_with_ref(&self.tap_file, TUNSETVNETHDRSZ(), &size) } < 0 {
            return Err(TapError::SetSizeOfVnetHdr(IoError::last_os_error()));
        }

        Ok(())
    }
```

`Tap::open_named` 以 `O_RDWR | O_NONBLOCK | O_CLOEXEC` 打开 `/dev/net/tun`，构造以 NUL 结尾的接口名并把标志设为 `IFF_TAP | IFF_NO_PI | IFF_VNET_HDR` 后调用 `TUNSETIFF`；失败时把接口名带入错误。接口名查询在首个 NUL 处截断，非 UTF-8 时返回空串。`set_offload` 调用 `TUNSETOFFLOAD`，`set_vnet_hdr_size` 调用 `TUNSETVNETHDRSZ`，两者都检查返回值并在失败时映射到专门的 `TapError` 变体。

## 三、vsock、balloon 与 PCI 段

### 14. vsock packet.rs：44 字节 vsock 包头布局与解析校验

原文件 `src/vmm/src/devices/virtio/vsock/packet.rs` L199-268：
```rust
impl VsockPacketTx {
    /// Clear the packet buffer.
    pub fn clear(&mut self) {
        self.hdr = Default::default();
        self.buffer.clear();
    }

    /// Create the packet wrapper from a TX virtq chain head.
    ///
    /// ## Errors
    /// Returns
    /// - [`VsockError::UnreadableDescriptor`] if the provided descriptor chain contains any
    ///   descriptor not marked as writable.
    /// - [`VsockError::DescChainTooShortForHeader`] if the descriptor chain's total buffer length
    ///   is insufficient to hold the 44 byte vsock header
    /// - [`VsockError::InvalidPktLen`] if the contained vsock header describes a vsock packet whose
    ///   length would exceed [`defs::MAX_PKT_BUR_SIZE`].
    /// - [`VsockError::DescChainTooShortForPacket`] if the contained vsock header describes a vsock
    ///   packet whose length exceeds the descriptor chain's actual total buffer length.
    pub fn parse(
        &mut self,
        mem: &GuestMemoryMmap,
        chain: DescriptorChain,
    ) -> Result<(), VsockError> {
        // SAFETY: This descriptor chain is only loaded once
        // virtio requests are handled sequentially so no two IoVecBuffers
        // are live at the same time, meaning this has exclusive ownership over the memory
        unsafe { self.buffer.load_descriptor_chain(mem, chain)? };

        let mut hdr = VsockPacketHeader::default();
        match self.buffer.read_exact_volatile_at(hdr.as_mut_slice(), 0) {
            Ok(()) => (),
            Err(Error::PartialBuffer { completed, .. }) => {
                return Err(VsockError::DescChainTooShortForHeader(completed));
            }
            Err(err) => return Err(VsockError::GuestMemoryMmap(err.into())),
        }

        if hdr.len > defs::MAX_PKT_BUF_SIZE {
            return Err(VsockError::InvalidPktLen(hdr.len));
        }

        if hdr.len > self.buffer.len() - VSOCK_PKT_HDR_SIZE {
            return Err(VsockError::DescChainTooShortForPacket(
                self.buffer.len(),
                hdr.len,
            ));
        }
        self.hdr = hdr;
        Ok(())
    }

    pub fn write_from_offset_to<T: WriteVolatile + Debug>(
        &self,
        dst: &mut T,
        offset: u32,
        count: u32,
    ) -> Result<u32, VsockError> {
        if offset
            .checked_add(count)
            .is_none_or(|end| end > self.buf_size())
        {
            return Err(VsockError::GuestMemoryBounds);
        }

        self.buffer
            .read_volatile_at(dst, (offset + VSOCK_PKT_HDR_SIZE) as usize, count as usize)
            .map_err(|err| VsockError::GuestMemoryMmap(GuestMemoryError::from(err)))
            .and_then(|read| read.try_into().map_err(|_| VsockError::DescChainOverflow))
    }
```

`VsockPacketTx::parse` 先从描述符链加载缓冲区，再读取固定 44 字节包头：缓冲区不足时返回带已完成字节数的 `DescChainTooShortForHeader`。随后要求包头声明的数据长度不超过 `MAX_PKT_BUF_SIZE`，且不超过描述符链剩余缓冲长度，否则分别返回 `InvalidPktLen` 与 `DescChainTooShortForPacket`。`write_from_offset_to` 用 `checked_add` 检查偏移与计数不越过数据区边界，并从包头之后偏移读取，成功转换长度失败时返回 `DescChainOverflow`。

### 15. vsock device.rs：传输复位事件的写入、通知与 pending 标志

原文件 `src/vmm/src/devices/virtio/vsock/device.rs` L265-299：
```rust
    pub fn send_transport_reset_event(&mut self) -> Result<(), DeviceError> {
        let metrics = Arc::clone(&self.metrics);
        // This is safe since we checked in the caller function that the device is activated.
        let mem = &self.device_state.active_state().unwrap().mem;

        let queue = &mut self.queues[EVQ_INDEX];
        let head = queue.pop()?.ok_or_else(|| {
            metrics.ev_queue_event_fails.inc();
            DeviceError::VsockError(VsockError::EmptyQueue)
        })?;

        mem.write_obj::<u32>(VIRTIO_VSOCK_EVENT_TRANSPORT_RESET, head.addr)
            .unwrap_or_else(|err| error!("Failed to write virtio vsock reset event: {:?}", err));

        queue.add_used(head.index, head.len).unwrap_or_else(|err| {
            error!("Failed to add used descriptor {}: {}", head.index, err);
        });
        queue.advance_used_ring_idx();

        // The evq is only popped here, not via a drain loop, so
        // `avail_event` is not advanced by `pop_or_enable_notification`.
        // Arm it so the driver's refill of the consumed head is not
        // suppressed by EVENT_IDX.
        queue.enable_notification();

        self.pending_event_ack = true;

        // NOTE: kick() will be called on resume and it will trigger the interrupt again. As calling
        // it multiple times should not cause any harm, it would be safer to call it here as well
        // as part of the sequence of actions that signal the reset event, prior to saving the
        // transport state.
        self.signal_used_queue(EVQ_INDEX)?;

        Ok(())
    }
```

`send_transport_reset_event` 从事件队列弹出一个描述符，若队列为空则递增 `ev_queue_event_fails` 并返回 `EmptyQueue`；否则向描述符地址写入 `VIRTIO_VSOCK_EVENT_TRANSPORT_RESET`，归还描述符并推进已用环索引。注释说明事件队列此处只弹出一次而不走排空循环，因此需要显式调用 `enable_notification` 以免 EVENT_IDX 抑制驱动补充缓冲后的通知。随后设置 `pending_event_ack` 为真并发出队列中断；注释还建议在保存状态前调用一次 `kick`，以在恢复时再次触发中断也无害。

### 16. balloon device.rs：统计标签上限、描述符长度上限与 MiB 换算

原文件 `src/vmm/src/devices/virtio/balloon/device.rs` L41-64：
```rust
const SIZE_OF_U32: usize = std::mem::size_of::<u32>();
const SIZE_OF_STAT: usize = std::mem::size_of::<BalloonStat>();
/// Upper bound on the number of stats tags a guest may report.
/// The VirtIO spec currently defines 16, but newer kernel versions can
/// add more (e.g. Linux 6.12 added several, see 74c025c5d7e4). We use a
/// generous limit that still bounds computation without breaking on future
/// kernels.
const MAX_STATS_TAGS: u32 = 256;
/// Maximum valid stats descriptor length in bytes.
/// Descriptors exceeding this are rejected to prevent unbounded iteration.
#[allow(clippy::cast_possible_truncation)]
const MAX_STATS_DESC_LEN: u32 = MAX_STATS_TAGS * std::mem::size_of::<BalloonStat>() as u32;

fn mib_to_pages(amount_mib: u32) -> Result<u32, BalloonError> {
    amount_mib
        .checked_mul(MIB_TO_4K_PAGES)
        .ok_or(BalloonError::TooMuchMemoryRequested(
            u32::MAX / MIB_TO_4K_PAGES,
        ))
}

fn pages_to_mib(amount_pages: u32) -> u32 {
    amount_pages / MIB_TO_4K_PAGES
}
```

常量区把 `MAX_STATS_TAGS` 设为 256：注释说明 virtio 规范当前定义 16 个标签，但较新内核会增加，留出裕量同时限制计算量；`MAX_STATS_DESC_LEN` 等于标签上限乘单个统计结构大小，超过该长度的描述符会被拒绝以防止无界迭代。`mib_to_pages` 使用 `checked_mul` 乘以每 MiB 页数，溢出时返回 `TooMuchMemoryRequested` 且携带可接受的最大 MiB；`pages_to_mib` 只做整数除法。

### 17. balloon device.rs：process_inflate 的 PFN 缓冲、压缩与 discard_range

原文件 `src/vmm/src/devices/virtio/balloon/device.rs` L420-471：
```rust
                    // desc.
                    if MAX_PAGE_COMPACT_BUFFER - pfn_buffer_idx < len / SIZE_OF_U32 {
                        queue.undo_pop();
                        break;
                    }

                    // This is safe, `len` was validated above.
                    for index in (0..len).step_by(SIZE_OF_U32) {
                        let addr = head
                            .addr
                            .checked_add(index as u64)
                            .ok_or(BalloonError::MalformedDescriptor)?;

                        let page_frame_number = mem
                            .read_obj::<u32>(addr)
                            .map_err(|_| BalloonError::MalformedDescriptor)?;

                        self.pfn_buffer[pfn_buffer_idx] = page_frame_number;
                        pfn_buffer_idx += 1;
                    }
                }

                // Acknowledge the receipt of the descriptor.
                // 0 is number of bytes the device has written to memory.
                queue.add_used(head.index, 0)?;
                needs_interrupt = true;
            }

            // Compact pages into ranges.
            let page_ranges = compact_page_frame_numbers(&mut self.pfn_buffer[..pfn_buffer_idx]);
            pfn_buffer_idx = 0;

            // Remove the page ranges.
            for (page_frame_number, range_len) in page_ranges {
                let guest_addr =
                    GuestAddress(u64::from(page_frame_number) << VIRTIO_BALLOON_PFN_SHIFT);

                if let Err(err) = mem.discard_range(
                    guest_addr,
                    usize::try_from(range_len).unwrap() << VIRTIO_BALLOON_PFN_SHIFT,
                ) {
                    error!("Error removing memory range: {:?}", err);
                }
            }
        }
        queue.advance_used_ring_idx();

        if needs_interrupt {
            self.signal_used_queue(INFLATE_INDEX)?;
        }

        Ok(())
```

处理 inflate 队列时，若剩余 PFN 缓冲容量不足以容纳当前描述符中的页帧号数量，则撤销弹出并停止处理，防止溢出；随后按 4 字节步进，用 `checked_add` 计算地址并在越界时返回 `MalformedDescriptor`，把页帧号写入本地缓冲。每个描述符归还并标记需要中断。处理完一批后把连续页帧号压缩成范围，对每个范围计算 guest 地址并调用 `discard_range` 通知回收；回收失败只记录错误，最后推进已用环并在需要时发出中断。

### 18. balloon device.rs：process_stats_queue 的重复缓冲与超大描述符处理

原文件 `src/vmm/src/devices/virtio/balloon/device.rs` L493-538：
```rust
    pub(crate) fn process_stats_queue(&mut self) -> Result<(), BalloonError> {
        // This is safe since we checked in the event handler that the device is activated.
        let mem = &self.device_state.active_state().unwrap().mem;
        self.metrics.stats_updates_count.inc();

        while let Some(head) = self.queues[STATS_INDEX].pop()? {
            if let Some(prev_stats_desc) = self.stats_desc_index {
                // We shouldn't ever have an extra buffer if the driver follows
                // the protocol, but return it if we find one.
                error!("balloon: driver is not compliant, more than one stats buffer received");
                self.queues[STATS_INDEX].add_used(prev_stats_desc, 0)?;
                self.queues[STATS_INDEX].advance_used_ring_idx();
                self.signal_used_queue(STATS_INDEX)?;
            }

            // Reject oversized descriptors to prevent a guest from causing
            // excessive iteration on the VMM event loop.
            // We still hold onto the descriptor (via stats_desc_index below)
            // so that the stats request/response protocol is preserved and
            // trigger_stats_update can return it to the guest later.
            if head.len > MAX_STATS_DESC_LEN {
                warn!(
                    "balloon: stats descriptor too large: {} > {}, skipping",
                    head.len, MAX_STATS_DESC_LEN
                );
                self.stats_desc_index = Some(head.index);
                continue;
            }

            for index in (0..head.len).step_by(SIZE_OF_STAT) {
                // Read the address at position `index`. The only case
                // in which this fails is if there is overflow,
                // in which case this descriptor is malformed,
                // so we ignore the rest of it.
                let addr = head
                    .addr
                    .checked_add(u64::from(index))
                    .ok_or(BalloonError::MalformedDescriptor)?;
                let stat = mem
                    .read_obj::<BalloonStat>(addr)
                    .map_err(|_| BalloonError::MalformedDescriptor)?;
                self.latest_stats.update_with_stat(&stat, &self.metrics);
            }

            self.stats_desc_index = Some(head.index);
        }
```

统计队列处理循环中，如果上一轮还保留着统计描述符却又收到新缓冲，则记录“驱动不遵循协议”的错误并把旧描述符归还，保持请求/响应协议不丢。对于长度超过 `MAX_STATS_DESC_LEN` 的描述符，记录告警但不归还，而是把索引保存在 `stats_desc_index` 中稍后交还，避免 guest 借超大描述符拖垮事件循环；正常描述符按单个统计结构大小步进，地址计算用 `checked_add`，越界返回 `MalformedDescriptor`，逐项更新最新统计。

### 19. PCI 段：根总线、MMCONFIG 窗口与 x86 配置端口

原文件 `src/vmm/src/devices/pci/pci_segment.rs` L78-150：
```rust
    fn build(
        id: u16,
        vm: &Arc<KvmVm>,
        pci_irq_slots: &[u8; 32],
        num_root_ports: u8,
    ) -> Result<PciSegment, PciManagerError> {
        let pci_buses = Arc::new(PciBuses::new(num_root_ports));
        pci_buses
            .root_bus()
            .lock()
            .expect("Poisoned lock")
            .add_device(0, Arc::new(Mutex::new(PciHostBridge::new(None))))
            .expect("Slot 0 of the root bus is free");

        let pci_config_mmio = Arc::new(Mutex::new(PciConfigMmio::new(pci_buses.clone())));
        let mmio_config_address = PCI_MMCONFIG_START + PCI_MMIO_CONFIG_SIZE_PER_SEGMENT * id as u64;

        vm.common.mmio_bus.insert(
            pci_config_mmio.clone(),
            mmio_config_address,
            PCI_MMIO_CONFIG_SIZE_PER_SEGMENT,
        )?;

        let resource_allocator = vm.resource_allocator();

        let start_of_mem32_area = resource_allocator.mmio32_memory.base();
        let end_of_mem32_area = resource_allocator.mmio32_memory.end();

        let start_of_mem64_area = resource_allocator.mmio64_memory.base();
        let end_of_mem64_area = resource_allocator.mmio64_memory.end();

        let segment = PciSegment {
            id,
            pci_buses,
            _pci_config_mmio: pci_config_mmio,
            mmio_config_address,
            proximity_domain: 0,
            #[cfg(target_arch = "x86_64")]
            pci_config_io: None,
            start_of_mem32_area,
            end_of_mem32_area,
            start_of_mem64_area,
            end_of_mem64_area,
            pci_irq_slots: *pci_irq_slots,
            root_ports: Vec::new(),
            hotplug_completion: Arc::new(
                HotplugCompletion::new().map_err(PciManagerError::HotplugCompletion)?,
            ),
        };

        Ok(segment)
    }

    #[cfg(target_arch = "x86_64")]
    pub(crate) fn new(
        id: u16,
        vm: &Arc<KvmVm>,
        pci_irq_slots: &[u8; 32],
        num_root_ports: u8,
    ) -> Result<PciSegment, PciManagerError> {
        let mut segment = Self::build(id, vm, pci_irq_slots, num_root_ports)?;
        let pci_config_io = Arc::new(Mutex::new(PciConfigIo::new(segment.pci_buses.clone())));

        vm.pio_bus.insert(
            pci_config_io.clone(),
            PCI_CONFIG_IO_PORT,
            PCI_CONFIG_IO_PORT_SIZE,
        )?;

        segment.pci_config_io = Some(pci_config_io);

        info!(
            "pci: adding PCI segment: id={:#x}, PCI MMIO config address: {:#x}, mem32 area: \
```

`PciSegment::build` 创建 PCI 总线集合，把 `PciHostBridge` 放到根总线槽 0，并把 `PciConfigMmio` 插入到 `PCI_MMCONFIG_START + 每段配置大小 × 段号` 对应的 MMIO 总线范围。随后从资源分配器取 32 位与 64 位 MMIO 区域的起止地址，连同中断槽位表、空的根端口列表和热插拔完成对象组成 `PciSegment`。x86_64 的 `new` 额外在配置端口插入 `PciConfigIo` 并记录带段号、配置地址与 mem32 起始地址的日志。

### 20. MMDS mod.rs：JSON Merge Patch 与 URI 斜杠折叠

原文件 `src/vmm/src/mmds/mod.rs` L72-109：
```rust
pub fn json_patch(target: &mut Value, patch: &Value) {
    if patch.is_object() {
        if !target.is_object() {
            // Replace target with a serde_json object so we can recursively copy patch values.
            *target = Value::Object(Map::new());
        }

        // This is safe since we make sure patch and target are objects beforehand.
        let doc = target.as_object_mut().unwrap();
        for (key, value) in patch.as_object().unwrap() {
            if value.is_null() {
                // If the value in the patch is null we remove the entry.
                doc.remove(key.as_str());
            } else {
                // Recursive call to update target document.
                // If `key` is not in the target document (it's a new field defined in `patch`)
                // insert a null placeholder and pass it as the new target
                // so we can insert new values recursively.
                json_patch(doc.entry(key.as_str()).or_insert(Value::Null), value);
            }
        }
    } else {
        *target = patch.clone();
    }
}

// Make the URI a correct JSON pointer value.
fn sanitize_uri(mut uri: String) -> String {
    let mut len = u32::MAX as usize;
    // Loop while the deduping decreases the sanitized len.
    // Each iteration will attempt to dedup "//".
    while uri.len() < len {
        len = uri.len();
        uri = uri.replace("//", "/");
    }

    uri
}
```

`json_patch` 实现 RFC 7396 的合并补丁：补丁为对象时若目标不是对象则替换为空对象，遍历补丁键，值为 null 则删除目标键，否则对目标对应键递归（不存在时先插入 null 占位）；补丁不是对象时直接替换整个目标。`sanitize_uri` 循环把连续双斜杠 `//` 替换为单斜杠直到长度不再变化，从而把重复斜杠的 URI 归一化为严格 JSON 路径，避免通过不同斜杠形态绕过路径判断。

## 四、MMDS 令牌与数据上限、令牌桶限速

### 21. MMDS mod.rs：v2 GET 请求的令牌头与 401 分支

原文件 `src/vmm/src/mmds/mod.rs` L165-197：
```rust
fn respond_to_get_request_v2(mmds: &Mmds, request: Request) -> Response {
    // Check whether a token exists.
    let token = match get_header_value_pair(
        request.headers.custom_entries(),
        &[X_METADATA_TOKEN_HEADER, X_AWS_EC2_METADATA_TOKEN_HEADER],
    ) {
        Some((_, token)) => token,
        None => {
            METRICS.mmds.rx_no_token.inc();
            let error_msg = VmmMmdsError::NoTokenProvided.to_string();
            return build_response(
                request.http_version(),
                StatusCode::Unauthorized,
                MediaType::PlainText,
                Body::new(error_msg),
            );
        }
    };

    // Validate the token.
    match mmds.is_valid_token(token) {
        true => respond_to_get_request(mmds, request),
        false => {
            METRICS.mmds.rx_invalid_token.inc();
            build_response(
                request.http_version(),
                StatusCode::Unauthorized,
                MediaType::PlainText,
                Body::new(VmmMmdsError::InvalidToken.to_string()),
            )
        }
    }
}
```

`respond_to_get_request_v2` 从请求头中查找 `X-aws-ec2-metadata-token` 或带 `X-AWS-EC2-METADATA-TOKEN` 前缀的兼容头；找不到时递增 `rx_no_token` 并返回 401 与 `NoTokenProvided` 文本。找到后用 `is_valid_token` 验证：有效才进入实际数据读取；无效则递增 `rx_invalid_token` 并返回 401 与 `InvalidToken`。v2 模式下读取元数据被严格门控在有效令牌之后。

### 22. MMDS mod.rs：PUT 令牌端点的头检查与 TTL 处理

原文件 `src/vmm/src/mmds/mod.rs` L242-330：
```rust
fn respond_to_put_request(mmds: &mut Mmds, request: Request) -> Response {
    let custom_headers = request.headers.custom_entries();

    // Reject `PUT` requests that contain `X-Forwarded-For` header.
    if let Some((header, _)) = get_header_value_pair(custom_headers, &[X_FORWARDED_FOR_HEADER]) {
        let error_msg =
            RequestError::HeaderError(HttpHeaderError::UnsupportedName(header.to_string()))
                .to_string();
        return build_response(
            request.http_version(),
            StatusCode::BadRequest,
            MediaType::PlainText,
            Body::new(error_msg),
        );
    }

    let uri = request.uri().get_abs_path();
    // Sanitize the URI into a strict json path.
    let json_path = sanitize_uri(uri.to_string());

    // Only accept PUT requests towards TOKEN_PATH.
    if json_path != PATH_TO_TOKEN {
        let error_msg = VmmMmdsError::ResourceNotFound(String::from(uri)).to_string();
        return build_response(
            request.http_version(),
            StatusCode::NotFound,
            MediaType::PlainText,
            Body::new(error_msg),
        );
    }

    // Get token lifetime value.
    let (header, ttl_seconds) = match get_header_value_pair(
        custom_headers,
        &[
            X_METADATA_TOKEN_TTL_SECONDS_HEADER,
            X_AWS_EC2_METADATA_TOKEN_SSL_SECONDS_HEADER,
        ],
    ) {
        // Header found
        Some((header, value)) => match value.parse::<u32>() {
            Ok(ttl_seconds) => (header, ttl_seconds),
            Err(_) => {
                return build_response(
                    request.http_version(),
                    StatusCode::BadRequest,
                    MediaType::PlainText,
                    Body::new(
                        RequestError::HeaderError(HttpHeaderError::InvalidValue(
                            header.into(),
                            value.into(),
                        ))
                        .to_string(),
                    ),
                );
            }
        },
        // Header not found
        None => {
            return build_response(
                request.http_version(),
                StatusCode::BadRequest,
                MediaType::PlainText,
                Body::new(VmmMmdsError::NoTtlProvided.to_string()),
            );
        }
    };

    // Generate token.
    let result = mmds.generate_token(ttl_seconds);
    match result {
        Ok(token) => {
            let mut response = build_response(
                request.http_version(),
                StatusCode::OK,
                MediaType::PlainText,
                Body::new(token),
            );
            let custom_headers = [(header.into(), ttl_seconds.to_string())].into();
            // Safe to unwrap because the header name and the value are valid as US-ASCII.
            // - `header` is either `X_METADATA_TOKEN_TTL_SECONDS_HEADER` or
            //   `X_AWS_EC2_METADATA_TOKEN_SSL_SECONDS_HEADER`.
            // - `ttl_seconds` is a decimal number between `MIN_TOKEN_TTL_SECONDS` and
            //   `MAX_TOKEN_TTL_SECONDS`.
            response.set_custom_headers(&custom_headers).unwrap();
            response
        }
        Err(err) => build_response(
            request.http_version(),
```

`respond_to_put_request` 先拒绝携带 `X-Forwarded-For` 的请求并返回 400，防止代理链头部被误用；随后归一化 URI，只接受路径等于 `/latest/api/token` 的 PUT，其它路径返回 404 `ResourceNotFound`。从两个 TTL 头名中取其一并解析为 `u32`：解析失败返回 400 `InvalidValue`，缺失返回 400 `NoTtlProvided`。调用 `generate_token` 成功后以纯文本返回令牌，并把解析到的 TTL 数值回显在响应头中；注释说明值域由令牌模块的上下限保证。

### 23. MMDS token.rs：令牌结构常量、TTL 范围与长度上限

原文件 `src/vmm/src/mmds/token.rs` L13-33：
```rust
pub const IV_LEN: usize = 12;
/// Length of the key used for encryption.
pub const KEY_LEN: usize = 32;
/// Length of encryption payload.
pub const PAYLOAD_LEN: usize = std::mem::size_of::<u64>();
/// Length of encryption tag.
pub const TAG_LEN: usize = 16;

/// Minimum lifetime of token.
pub const MIN_TOKEN_TTL_SECONDS: u32 = 1;
/// Maximum lifetime of token.
pub const MAX_TOKEN_TTL_SECONDS: u32 = 21600;

/// Path to token.
pub const PATH_TO_TOKEN: &str = "/latest/api/token";

/// Token length limit to ensure we don't bother decrypting huge character
/// sequences. Tokens larger than this are automatically rejected. The value
/// is computed based on the expected length of the base64 encoded Token struct
/// including a small deviation.
const TOKEN_LENGTH_LIMIT: usize = 70;
```

令牌加密参数固定为 12 字节 IV、32 字节密钥、8 字节过期时间载荷和 16 字节认证标签；TTL 最小 1 秒、最大 21600 秒（6 小时）；令牌获取路径固定为 `/latest/api/token`。令牌长度上限设为 70，注释说明该值来自 Base64 编码后的令牌结构预期长度加少量余量，超长字符串直接拒绝，避免在无效输入上执行昂贵的解密。

### 24. MMDS token.rs：create_token 与 is_valid 的长度、解码和过期判断

原文件 `src/vmm/src/mmds/token.rs` L102-154：
```rust
    fn create_token(&mut self, ttl_seconds: u32) -> Result<Token, MmdsTokenError> {
        // Validate token time to live against bounds.
        if !TokenAuthority::check_ttl(ttl_seconds) {
            return Err(MmdsTokenError::InvalidTtlValue(ttl_seconds));
        }

        let expiry = Instant::now() + Duration::from_secs(u64::from(ttl_seconds));
        // Encrypt expiry (RandomizedNonceKey generates nonce automatically).
        self.encrypt_expiry(expiry)
    }

    /// Encrypt expiry using AES-GCM block cipher and return token obtained.
    fn encrypt_expiry(&self, expiry: Instant) -> Result<Token, MmdsTokenError> {
        // `u64` holds over 500 million years of milliseconds.
        let expiry_ms =
            u64::try_from(expiry.saturating_duration_since(self.epoch).as_millis()).unwrap();
        let mut expiry_as_bytes = expiry_ms.to_le_bytes();
        let aad = Aad::from(self.aad.as_bytes());

        let (nonce, tag) = self
            .cipher
            .seal_in_place_separate_tag(aad, &mut expiry_as_bytes)
            .map_err(|_| MmdsTokenError::TokenEncryption)?;

        // Tag must be of size `TAG_LEN`.
        let tag_as_bytes: [u8; TAG_LEN] = tag
            .as_ref()
            .try_into()
            .map_err(|_| MmdsTokenError::TokenEncryption)?;

        Ok(Token::new(*nonce.as_ref(), expiry_as_bytes, tag_as_bytes))
    }

    /// Attempts to decrypt expiry value within token sequence. Returns false if expiry
    /// cannot be decrypted. If decryption succeeds, returns true if token has not expired
    /// (i.e. current time is greater than expiry) and false otherwise.
    pub fn is_valid(&self, encoded_token: &str) -> bool {
        // Check size of encoded token struct.
        if encoded_token.len() > TOKEN_LENGTH_LIMIT {
            return false;
        }

        // Decode token struct from base64.
        let token = match Token::base64_decode(encoded_token) {
            Ok(token) => token,
            Err(_) => return false,
        };

        match self.decrypt_expiry(&token) {
            Ok(expiry) => expiry > Instant::now(),
            Err(_) => false,
        }
    }
```

`create_token` 先调用 `check_ttl` 校验 TTL 闭区间，不通过返回携带值的 `InvalidTtlValue`；过期时间等于当前时刻加 TTL 秒数，再调用加密函数。`encrypt_expiry` 把过期时间换算成相对纪元的毫秒数，以 `Aad` 为附加认证数据调用带独立标签的 AES-GCM 封装，得到随机 nonce 与标签并组成令牌。`is_valid` 先拒绝长度超过 70 的字符串，再 Base64 解码，失败即假；随后解密过期时间，只有解密成功且过期时刻晚于当前时间才返回真。

### 25. MMDS token.rs：decrypt_expiry、密钥生成与计数到上限后的重播种

原文件 `src/vmm/src/mmds/token.rs` L157-216：
```rust
    fn decrypt_expiry(&self, token: &Token) -> Result<Instant, MmdsTokenError> {
        // Create Nonce object from initialization vector.
        let nonce = Nonce::assume_unique_for_key(token.iv);
        let aad = Aad::from(self.aad.as_bytes());

        // Combine payload and tag for aws-lc-rs
        let mut ciphertext_and_tag = [0; PAYLOAD_LEN + TAG_LEN];
        ciphertext_and_tag[..PAYLOAD_LEN].copy_from_slice(&token.payload);
        ciphertext_and_tag[PAYLOAD_LEN..].copy_from_slice(&token.tag);

        // Decrypt in place
        let plaintext = self
            .cipher
            .open_in_place(nonce, aad, &mut ciphertext_and_tag)
            .map_err(|_| MmdsTokenError::ExpiryExtraction)?;

        let expiry_as_bytes: [u8; PAYLOAD_LEN] = plaintext
            .try_into()
            .map_err(|_| MmdsTokenError::ExpiryExtraction)?;

        self.epoch
            .checked_add(Duration::from_millis(u64::from_le_bytes(expiry_as_bytes)))
            .ok_or(MmdsTokenError::ExpiryExtraction)
    }

    /// Create a new AES-GCM cipher entity.
    fn create_cipher() -> Result<RandomizedNonceKey, MmdsTokenError> {
        // Randomly generate a 256-bit key to be used for encryption/decryption purposes.
        let mut key = [0u8; KEY_LEN];
        aws_lc_rs::rand::fill(&mut key).map_err(|_| MmdsTokenError::KeyGeneration)?;

        // Create cipher entity to handle encryption/decryption.
        RandomizedNonceKey::new(&AES_256_GCM, &key).map_err(|_| MmdsTokenError::KeyGeneration)
    }

    /// Make sure to reinitialize the cipher under a new key before reaching
    /// a count of 2^32 encrypted tokens under the same cipher entity.
    fn check_encryption_count(&mut self) -> Result<(), MmdsTokenError> {
        // Make sure no more than 2^32 - 1 tokens are encrypted under
        // the same encryption key.
        if self.num_encrypted_tokens == u32::MAX {
            // Reinitialize the cipher entity under a new key when limit is exceeded.
            // As a result, all valid tokens created under the previous key are invalidated.
            // By design, we don't retain the cipher used to encrypt previous tokens,
            // because reaching the limit is very unlikely and should not happen under
            // healthy interactions with MMDS. However, if it happens, we expect the
            // customer code to have a retry mechanism in place and regenerate the
            // session token if the previous ones become invalid.
            self.cipher = TokenAuthority::create_cipher()?;
            // Reset encrypted tokens count.
            self.num_encrypted_tokens = 0;
            crate::logger::warn!(
                "The limit of tokens generated under current MMDS token authority
                has been reached. MMDS's token authority entity has been reseeded
                and all previously created tokens are now invalid."
            );
        }

        Ok(())
    }
```

`decrypt_expiry` 用令牌 IV 构造 nonce，把载荷与标签合并为一个缓冲后调用 AES-GCM 原地解密，附加认证数据不匹配或标签错误都会失败；解出的 8 字节按小端解释为毫秒并加回纪元时刻，加法溢出返回提取错误。密钥生成用随机源填充 32 字节并创建 AES-256-GCM 的随机 nonce 加密键。`check_encryption_count` 在已加密令牌数达到 `u32::MAX` 时重新生成密钥并清零计数，同时告警说明此前所有令牌失效；注释解释这是为了避免同一密钥加密过多令牌，并把重试责任交给调用方。

### 26. MMDS data_store.rs：PUT 与 PATCH 的数据大小上限与原子替换

原文件 `src/vmm/src/mmds/data_store.rs` L158-184：
```rust
    pub fn put_data(&mut self, data: Value) -> Result<(), MmdsDatastoreError> {
        // It is safe to unwrap because any map keys are all strings and
        // we are using default serializer which does not return error.
        if to_vec(&data).unwrap().len() > self.data_store_limit {
            Err(MmdsDatastoreError::DataStoreLimitExceeded)
        } else {
            self.data_store = data;
            self.is_initialized = true;

            Ok(())
        }
    }

    /// patch update MMDS data store with `patch_data`
    pub fn patch_data(&mut self, patch_data: Value) -> Result<(), MmdsDatastoreError> {
        self.check_data_store_initialized()?;
        let mut data_store_clone = self.data_store.clone();

        super::json_patch(&mut data_store_clone, &patch_data);
        // It is safe to unwrap because our data store keys are all strings and
        // we are using default serializer which does not return error.
        if to_vec(&data_store_clone).unwrap().len() > self.data_store_limit {
            return Err(MmdsDatastoreError::DataStoreLimitExceeded);
        }
        self.data_store = data_store_clone;
        Ok(())
    }
```

`put_data` 把待存储 JSON 序列化后与 `data_store_limit` 比较，超限返回 `DataStoreLimitExceeded` 且不修改存储；否则整体替换并置初始化标志。`patch_data` 先要求数据存储已初始化，然后克隆当前存储、应用 JSON Merge Patch，并在写回前检查合并结果的大小；超限时直接返回错误并保留原存储不变。先克隆后替换的写法保证超限补丁不会留下半更新状态。

### 27. rate_limiter mod.rs：令牌桶补充与 reduce 的 one-time burst 与超消费语义

原文件 `src/vmm/src/rate_limiter/mod.rs` L166-250：
```rust
    fn auto_replenish(&mut self) {
        // Compute time passed since last refill/update, according to the bucket's clock.
        let now = self.clock.now();
        let time_delta = (now - self.last_update).as_nanos();

        if time_delta >= u128::from(self.refill_time * NANOSEC_IN_ONE_MILLISEC) {
            self.budget = self.size;
            self.last_update = now;
        } else {
            // At each 'time_delta' nanoseconds the bucket should refill with:
            // refill_amount = (time_delta * size) / (complete_refill_time_ms * 1_000_000)
            // `processed_capacity` and `processed_refill_time` are the result of simplifying above
            // fraction formula with their greatest-common-factor.

            let processed_capacity = u128::from(self.processed_capacity);
            let processed_refill_time = u128::from(self.processed_refill_time);

            // `time_delta` < `refill_time * NANOSEC_IN_ONE_MILLISEC`, which fits into a u64
            // (checked in the constructor), and the `processed_*` values are u64, so this
            // u128 multiplication cannot overflow.
            // Since `time_delta` is less than the full refill time, `tokens` is less than
            // `self.size`, so this cast cannot truncate.
            let tokens = ((time_delta * processed_capacity) / processed_refill_time) as u64;

            // Increment `last_update` by the minimum time required to generate `tokens`.
            // Rounding up carries the unused fractional token time over to the next call.
            let time_adjustment = self.time_to_refill(tokens);

            debug_assert!(time_adjustment.as_nanos() <= time_delta);
            debug_assert!(
                (time_delta - time_adjustment.as_nanos()) * processed_capacity
                    <= processed_refill_time
            );

            self.last_update += time_adjustment;
            self.budget = std::cmp::min(self.budget.saturating_add(tokens), self.size);
        }
    }

    /// Attempts to consume `tokens` from the bucket and returns whether the action succeeded.
    pub fn reduce(&mut self, mut tokens: u64) -> BucketReduction {
        // First things first: consume the one-time-burst budget.
        if self.one_time_burst > 0 {
            // We still have burst budget for *all* tokens requests.
            if self.one_time_burst >= tokens {
                self.one_time_burst -= tokens;
                self.last_update = self.clock.now();
                // No need to continue to the refill process, we still have burst budget to consume
                // from.
                return BucketReduction::Success;
            } else {
                // We still have burst budget for *some* of the tokens requests.
                // The tokens left unfulfilled will be consumed from current `self.budget`.
                tokens -= self.one_time_burst;
                self.one_time_burst = 0;
            }
        }

        if tokens > self.budget {
            // Hit the bucket bottom, let's auto-replenish and try again.
            self.auto_replenish();

            // This operation requests a bandwidth higher than the bucket size
            if tokens > self.size {
                crate::logger::error!(
                    "Consumed {} tokens from bucket of size {}",
                    tokens,
                    self.size
                );
                // Empty the bucket and report the time required to replenish
                // the tokens consumed in excess of the bucket capacity
                tokens -= self.budget;
                self.budget = 0;
                return BucketReduction::OverConsumption(self.time_to_refill(tokens));
            }

            if tokens > self.budget {
                // Still not enough tokens, consume() fails, return false.
                return BucketReduction::Failure;
            }
        }

        self.budget -= tokens;
        BucketReduction::Success
    }
```

`auto_replenish` 按与上次更新之间的纳秒差补充令牌：若间隔已满完整补充周期则直接补满并刷新时间；否则按预简化分数计算整令牌数量，用向上取整的补充时间推进 `last_update` 以保留不足一枚令牌的时间余量，并把预算截断到桶大小。`reduce` 优先消耗 one-time burst，足够则成功且刷新上次时间；不足则扣完 burst 再对剩余部分判断预算，预算不足时先自动补充。若请求量仍大于桶容量，则记录错误、清空预算并返回 `OverConsumption(补充超额部分所需时间)`，否则不足返回 `Failure`，足够则扣减并成功。

### 28. rate_limiter mod.rs：consume 的定时器阻断与 sub-ms 债务保留

原文件 `src/vmm/src/rate_limiter/mod.rs` L448-485：
```rust
    pub fn consume(&mut self, tokens: u64, token_type: TokenType) -> bool {
        // If the timer is active, we can't consume tokens from any bucket and the function fails.
        if self.is_blocked() {
            return false;
        }

        // Identify the required token bucket.
        let token_bucket = match token_type {
            TokenType::Bytes => self.bandwidth.as_mut(),
            TokenType::Ops => self.ops.as_mut(),
        };
        // Try to consume from the token bucket.
        if let Some(bucket) = token_bucket {
            match bucket.reduce(tokens) {
                // When we report budget is over, there will be no further calls here,
                // register a timer to replenish the bucket and resume processing;
                // make sure there is only one running timer for this limiter.
                BucketReduction::Failure => {
                    if !self.is_blocked() {
                        self.activate_timer(REFILL_TIMER_DURATION);
                    }
                    false
                }
                // The operation succeeded and further calls can be made.
                BucketReduction::Success => true,
                // The operation succeeded as the tokens have been consumed
                // but the timer still needs to be armed.
                BucketReduction::OverConsumption(duration) => {
                    // The operation "borrowed" tokens from the bucket. `duration` is
                    // the minimum time required to replenish the borrowed tokens.
                    //
                    // Use the duration directly so that sub-millisecond debts are
                    // preserved instead of being truncated to zero.
                    self.activate_timer(duration);
                    true
                }
            }
        } else {
```

`consume` 先检查速率限制器是否被定时器阻断，阻断中直接返回失败；随后按令牌类型选择带宽桶或操作数桶，未配置桶时视为不限速并成功。桶内 `Failure` 时若当前未阻断则激活固定 100 毫秒补充定时器并返回失败；`Success` 直接返回真；`OverConsumption(duration)` 则把补充时长直接用于设置一次性定时器并返回真。注释特别说明使用计算出的 `duration` 而非截断到毫秒，可保留亚毫秒级债务。
