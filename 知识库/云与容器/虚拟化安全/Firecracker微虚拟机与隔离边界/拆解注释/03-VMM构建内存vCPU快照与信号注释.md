# 拆解注释 03：VMM 构建、内存、vCPU、快照与信号

本篇围绕 Firecracker 标签 `v1.19.0`（annotated tag 对象 `70df2d2d9f934895f3bf04e563f4c3fa6bd14dfb`，解引用提交 `2877ca690fcb45557ec9322bd5cca36a5883d941`，提交日期 2026-12-16）的 VMM 构建流程、VM 与 vCPU 核心、guest 内存映射与 memfd、快照格式与创建/恢复/握手、信号处理器、x86_64 启动配置与 ACPI 表构造，节选 26 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/firecracker-v1.19.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Firecracker、jailer、Cargo、Rust 编译器或任何依赖，未运行任何 microVM、快照恢复或测试，结论未执行、未实测。

## 一、microVM 构建与 VM/vCPU 核心

### 1. builder.rs：启动构建的前半段与 vCPU 上限

原文件 `src/vmm/src/builder.rs` L161-230：
```rust
fn kvm_vcpu_count(machine_config: &MachineConfig) -> Result<u8, StartMicrovmError> {
    if machine_config.vcpu_count > MAX_SUPPORTED_KVM_VCPUS {
        return Err(StartMicrovmError::TooManyVcpus {
            requested: machine_config.vcpu_count,
            max: MAX_SUPPORTED_KVM_VCPUS,
        });
    }
    Ok(u8::try_from(machine_config.vcpu_count)
        .expect("vcpu_count validated <= MAX_SUPPORTED_KVM_VCPUS"))
}

/// Builds and starts a microVM based on the current Firecracker VmResources configuration.
///
/// The built microVM and all the created vCPUs start off in the paused state.
/// To boot the microVM and run those vCPUs, `Vmm::resume_vm()` needs to be
/// called.
pub fn build_microvm_for_boot(
    instance_info: &InstanceInfo,
    vm_resources: &super::resources::VmResources,
    event_manager: &mut EventManager,
    seccomp_filters: &BpfThreadMap,
) -> Result<Arc<Mutex<Vmm>>, StartMicrovmError> {
    // Timestamp for measuring microVM boot duration.
    let request_ts = TimestampUs::default();
    vm_resources.validate()?;

    // Reject an out-of-range vCPU count before doing any work for the boot.
    let vcpu_count = kvm_vcpu_count(&vm_resources.machine_config)?;

    let boot_config = vm_resources
        .boot_source
        .builder
        .as_ref()
        .ok_or(StartMicrovmError::MissingKernelConfig)?;

    let (guest_memory, mut memfd_backing) = vm_resources
        .allocate_guest_memory()
        .map_err(StartMicrovmError::GuestMemory)?;

    // Clone the command-line so that a failed boot doesn't pollute the original.
    // If the user didn't provide boot_args, use the KVM-specific default.
    #[allow(unused_mut)]
    let mut boot_cmdline = match boot_config.cmdline.clone() {
        Some(cmdline) => cmdline,
        None => build_cmdline(DEFAULT_KERNEL_CMDLINE)?,
    };

    let cpu_template = vm_resources
        .machine_config
        .cpu_template
        .get_cpu_template()?;

    let kvm = Kvm::new(cpu_template.kvm_capabilities.clone())?;
    // Set up KVM VM and register memory regions.
    // Build custom CPU config if a custom template is provided.
    let mut vm = KvmVm::new(kvm)?;
    vm.register_dram_memory_regions(guest_memory)?;

    // Allocate memory as soon as possible to make hotpluggable memory available to all consumers,
    // before they clone the GuestMemoryMmap object
    let virtio_mem_addr = if let Some(memory_hotplug) = &vm_resources.memory_hotplug {
        let addr = allocate_virtio_mem_address(&vm, memory_hotplug.total_size_mib)?;
        let hotplug_memory_region = vm_resources
            .allocate_memory_region(
                addr,
                u64_to_usize(u32_mib_to_bytes(memory_hotplug.total_size_mib)),
                memfd_backing.as_mut(),
            )
            .map_err(StartMicrovmError::GuestMemory)?;
        vm.register_hotpluggable_memory_region(
```

`kvm_vcpu_count` 在 vCPU 数超过 `MAX_SUPPORTED_KVM_VCPUS` 时返回 `TooManyVcpus`，否则转为 `u8`。`build_microvm_for_boot` 先校验资源、拒绝越界 vCPU 数、取必填的 boot source、分配 guest 内存；若未提供命令行则使用默认内核命令行，再取 CPU 模板能力并用 `Kvm::new` 与 `KvmVm::new` 建立 KVM VM、注册 DRAM 区域。配置了内存热插拔时，会在其他使用者克隆 guest 内存之前先分配热插拔区域并注册到 KVM。

### 2. builder.rs：Vmm 构造、vCPU 启动、暂停态与 SharedMemfd 启动握手

原文件 `src/vmm/src/builder.rs` L382-446：
```rust
    let vmm = Vmm {
        instance_info: instance_info.clone(),
        machine_config: vm_resources.machine_config.clone(),
        boot_source_config: vm_resources.boot_source.config.clone(),
        shutdown_exit_code: None,
        vm,
        device_manager,
        can_create_diff_snapshots: true,
    };
    let vmm = Arc::new(Mutex::new(vmm));

    #[cfg(feature = "gdb")]
    let (gdb_tx, gdb_rx) = mpsc::channel();

    #[cfg(feature = "gdb")]
    vcpus
        .iter_mut()
        .for_each(|vcpu| vcpu.attach_debug_info(gdb_tx.clone()));

    // Move vcpus to their own threads and start their state machine in the 'Paused' state.
    kvm_vm
        .start_vcpus(
            vcpus,
            seccomp_filters
                .get("vcpu")
                .ok_or_else(|| StartMicrovmError::MissingSeccompFilters("vcpu".to_string()))?
                .clone(),
        )
        .map_err(VmmError::VcpuStart)?;
    vmm.lock().unwrap().instance_info.state = VmState::Paused;

    #[cfg(feature = "gdb")]
    if let Some(gdb_socket_path) = &vm_resources.machine_config.gdb_socket_path {
        gdb::gdb_thread(vmm.clone(), gdb_rx, entry_point.entry_addr, gdb_socket_path)
            .map_err(StartMicrovmError::GdbServer)?;
    } else {
        debug!("No GDB socket provided not starting gdb server.");
    }

    // Hand guest memory to the memory backend, if one is configured, with the memfd as the only
    // fd: there is nothing to populate on a boot. This is the last step of the build that can
    // fail: a boot failing after the handshake would leave the backend with the memfd of a
    // microVM that never runs, and a retried `InstanceStart` would send it a second one. Only
    // resuming the vCPUs follows, and the API does not allow a retry when that fails.
    if let Some(mem_backend) = &vm_resources.machine_config.mem_backend {
        assert_eq!(
            mem_backend.backend_type,
            MemBackendType::SharedMemfd,
            "only SharedMemfd is accepted as the memory backend of a boot"
        );
        let backing = memfd_backing
            .as_ref()
            .expect("memory is memfd-backed when a memory backend is configured");
        Handshake::new(
            kvm_vm.guest_memory().iter().map(|region| &region.inner),
            vm_resources.machine_config.huge_pages,
        )
        .send(&mem_backend.backend_path, &[backing.file.as_raw_fd()])
        .map_err(StartMicrovmError::MemBackend)?;
    }

    event_manager.add_subscriber(vmm.clone());

    Ok(vmm)
}
```

此处构造 `Vmm` 并把 `can_create_diff_snapshots` 置为真，随后取 `vcpu` 过滤器（缺失即报 `MissingSeccompFilters("vcpu")`）并调用 `start_vcpus`，把实例状态设为 `Paused`；gdb 特性下按配置启动调试线程。若机器配置带 `mem_backend`，断言其类型必须是 `SharedMemfd`，并以握手把 memfd 文件描述符交给后端。注释明确此处是构建流程最后一个可能失败的步骤：握手后只剩恢复 vCPU，若之后失败 API 不允许重试 InstanceStart，避免后端收到第二个 memfd。最后把 Vmm 注册为事件订阅者。

### 3. builder.rs：从快照构建 microVM 的入口段

原文件 `src/vmm/src/builder.rs` L570-640：
```rust
pub fn build_microvm_from_snapshot(
    instance_info: &InstanceInfo,
    event_manager: &mut EventManager,
    microvm_state: MicrovmState,
    guest_memory: Vec<GuestRegionMmap>,
    uffd: Option<Uffd>,
    seccomp_filters: &BpfThreadMap,
    vm_resources: &mut VmResources,
    clock_realtime: bool,
    resume_vm: bool,
) -> Result<Arc<Mutex<Vmm>>, BuildMicrovmFromSnapshotError> {
    // Build Vmm.
    debug!("event_start: build microvm from snapshot");
    vm_resources.validate()?;

    // Reject an out-of-range vCPU count before doing any work for the restore.
    let vcpu_count = kvm_vcpu_count(&vm_resources.machine_config)?;

    let kvm = Kvm::new(microvm_state.kvm_state.kvm_cap_modifiers.clone())
        .map_err(StartMicrovmError::Kvm)?;
    // Set up KVM VM and register memory regions.
    // Build custom CPU config if a custom template is provided.
    let mut vm = KvmVm::new(kvm).map_err(StartMicrovmError::KvmVm)?;

    vm.restore_memory_regions(guest_memory, &microvm_state.vm_state.memory)
        .map_err(StartMicrovmError::KvmVm)?;
    vm.set_uffd(uffd);

    let kvm_vm = Arc::new(vm);
    let pmem_devices = microvm_state
        .device_states
        .restore_pmem_devices(&kvm_vm, kvm_vm.guest_memory())?;

    // All memslots are registered by now, see `create_vcpus`.
    let mut vcpus = kvm_vm
        .create_vcpus(vcpu_count)
        .map_err(StartMicrovmError::KvmVm)?;

    #[cfg(target_arch = "x86_64")]
    {
        // Scale TSC to match, extract the TSC freq from the state if specified
        if let Some(state_tsc) = microvm_state.vcpu_states[0].tsc_khz {
            // Scale the TSC frequency for all VCPUs. If a TSC frequency is not specified in the
            // snapshot, by default it uses the host frequency.
            if vcpus[0].kvm_vcpu.is_tsc_scaling_required(state_tsc)? {
                for vcpu in &vcpus {
                    vcpu.kvm_vcpu.set_tsc_khz(state_tsc)?;
                }
            }
        }
    }

    // Restore vcpus kvm state.
    for (vcpu, state) in vcpus.iter_mut().zip(microvm_state.vcpu_states.iter()) {
        vcpu.kvm_vcpu
            .restore_state(state)
            .map_err(VcpuError::VcpuResponse)
            .map_err(BuildMicrovmFromSnapshotError::RestoreVcpus)?;
    }

    // A paused, non-realtime load arms its timers when it restores the clocks on first resume.
    let defer_clocks = !resume_vm && !clock_realtime;
    #[cfg(target_arch = "x86_64")]
    restore_tscs(&vcpus, &microvm_state.vcpu_states, defer_clocks)?;

    #[cfg(target_arch = "aarch64")]
    {
        if clock_realtime {
            return Err(BuildMicrovmFromSnapshotError::UnsupportedClockRealtime);
        }
        let mpidrs = construct_kvm_mpidrs(&microvm_state.vcpu_states);
```

`build_microvm_from_snapshot` 同样先 `vm_resources.validate()` 并检查 vCPU 数，然后用快照保存的 KVM 能力修饰符创建 KVM，恢复内存区域并挂上可选的 UFFD，恢复 pmem 设备后按 vCPU 数创建 vCPU。x86_64 分支在快照给出 TSC 频率时对全部 vCPU 设置 TSC 缩放；随后把快照中的 vCPU 状态逐个恢复到 KVM vCPU。注释说明若恢复后处于暂停且不使用实时时钟，则时钟延迟到首次恢复运行时再启用。

### 4. vstate/vm.rs：KVM vCPU 上限、错误与路由结构

原文件 `src/vmm/src/vstate/vm.rs` L55-80：
```rust
pub const MAX_SUPPORTED_KVM_VCPUS: u16 = 64;

/// The KVM vCPU plumbing narrows the count to a `u8`, so the limit must fit in
/// one for that narrowing to be infallible.
const _: () = assert!(MAX_SUPPORTED_KVM_VCPUS <= u8::MAX as u16);

/// Error type for [`KvmVm::start_vcpus`].
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum StartVcpusError {
    /// Failed to set terminal mode: {0}
    SetTerminalMode(#[from] vmm_sys_util::errno::Error),
    /// Vcpu handle error: {0}
    VcpuHandle(#[from] StartThreadedError),
}

#[derive(Debug, Serialize, Deserialize)]
/// A struct representing an interrupt line used by some device of the microVM
pub struct RoutingEntry {
    entry: kvm_irq_routing_entry,
    masked: bool,
}

/// Architecture independent parts of a VM.
#[derive(Debug)]
pub struct VmCommon {
    /// The KVM file descriptor used to access this KvmVm.
```

`MAX_SUPPORTED_KVM_VCPUS` 固定为 64，并用编译期断言保证该上限不超过 `u8::MAX`，因为 KVM vCPU 管道把数量收窄为 `u8`，断言让收窄不可能失败。随后定义 `StartVcpusError`（终端模式设置失败或线程启动失败）、保存中断路由的 `RoutingEntry` 以及 `VmCommon` 的注释开头。

### 5. vstate/vm.rs：KVM_CREATE_VM 的 EINTR 重试与 VmCommon 初始化

原文件 `src/vmm/src/vstate/vm.rs` L172-228：
```rust
impl KvmVm {
    /// Create a KVM VM
    pub fn create_common(kvm: Kvm) -> Result<VmCommon, VmError> {
        // It is known that KVM_CREATE_VM occasionally fails with EINTR on heavily loaded machines
        // with many VMs.
        //
        // The behavior itself that KVM_CREATE_VM can return EINTR is intentional. This is because
        // the KVM_CREATE_VM path includes mm_take_all_locks() that is CPU intensive and all CPU
        // intensive syscalls should check for pending signals and return EINTR immediately to allow
        // userland to remain interactive.
        // https://lists.nongnu.org/archive/html/qemu-devel/2014-01/msg01740.html
        //
        // However, it is empirically confirmed that, even though there is no pending signal,
        // KVM_CREATE_VM returns EINTR.
        // https://lore.kernel.org/qemu-devel/8735e0s1zw.wl-maz@kernel.org/
        //
        // To mitigate it, QEMU does an infinite retry on EINTR that greatly improves reliabiliy:
        // - https://github.com/qemu/qemu/commit/94ccff133820552a859c0fb95e33a539e0b90a75
        // - https://github.com/qemu/qemu/commit/bbde13cd14ad4eec18529ce0bf5876058464e124
        //
        // Similarly, we do retries up to 5 times. Although Firecracker clients are also able to
        // retry, they have to start Firecracker from scratch. Doing retries in Firecracker makes
        // recovery faster and improves reliability.
        const MAX_ATTEMPTS: u32 = 5;
        let mut attempt = 1;
        let fd = loop {
            match kvm.fd.create_vm() {
                Ok(fd) => break fd,
                Err(e) if e.errno() == libc::EINTR && attempt < MAX_ATTEMPTS => {
                    info!("Attempt #{attempt} of KVM_CREATE_VM returned EINTR");
                    // Exponential backoff (1us, 2us, 4us, and 8us => 15us in total)
                    std::thread::sleep(std::time::Duration::from_micros(2u64.pow(attempt - 1)));
                }
                Err(e) => return Err(VmError::CreateVm(e)),
            }

            attempt += 1;
        };

        let vcpus_exit_evt = EventFd::new(libc::EFD_NONBLOCK).map_err(VmError::EventFd)?;

        Ok(VmCommon {
            fd,
            max_memslots: kvm.max_nr_memslots(),
            guest_memory: GuestMemoryMmap::default(),
            next_kvm_slot: AtomicU32::new(0),
            interrupts: Mutex::new(HashMap::with_capacity(GSI_MSI_END as usize + 1)),
            resource_allocator: Mutex::new(ResourceAllocator::new()),
            mmio_bus: Arc::new(Bus::new()),
            kvm,
            uffd: None,
            vcpus_handles: Mutex::new(Vec::new()),
            vcpus_exit_evt,
            #[cfg(test)]
            fail_set_user_memory_region_in: AtomicU32::new(0),
        })
    }
```

注释详细解释 `KVM_CREATE_VM` 在高负载下会返回 `EINTR`：内核路径包含耗时的 `mm_take_all_locks()` 并在有挂起信号时返回，但实践中即使无挂起信号也可能出现。Firecracker 最多重试 5 次，每次失败后以 1、2、4、8 微秒指数退避（合计 15 微秒），超过后返回 `CreateVm`；相比让客户端从头重启 Firecracker，应用内重试恢复更快。随后初始化非阻塞事件 fd、memslot 计数、中断表、资源分配器、MMIO 总线与 vCPU 句柄列表。

### 6. vstate/vcpu.rs：实时信号偏移、退出超时与 vCPU 配置

原文件 `src/vmm/src/vstate/vcpu.rs` L36-74：
```rust
pub const VCPU_RTSIG_OFFSET: i32 = 0;

/// Maximum time to wait for a vCPU thread to exit when dropping its handle.
const VCPU_JOIN_TIMEOUT: Duration = Duration::from_secs(1);

/// Errors associated with the wrappers over KVM ioctls.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum VcpuError {
    /// Error creating vcpu config: {0}
    VcpuConfig(GuestConfigError),
    /// Received error signaling kvm exit: {0}
    FaultyKvmExit(String),
    /// Failed to create KvmVcpu: {0}
    KvmVcpu(KvmVcpuError),
    /// Failed to signal vcpu: {0}
    SignalVcpu(vmm_sys_util::errno::Error),
    /// Unexpected kvm exit received: {0}
    UnhandledKvmExit(String),
    /// Failed to run action on vcpu: {0}
    VcpuResponse(KvmVcpuError),
    /// Cannot spawn a new vCPU thread: {0}
    VcpuSpawn(io::Error),
    /// Vcpu not present in TLS
    VcpuTlsNotPresent,
    /// Error with gdb request sent: {0}
    #[cfg(feature = "gdb")]
    GdbRequest(GdbTargetError),
}

/// Encapsulates configuration parameters for the guest vCPUS.
#[derive(Debug)]
pub struct VcpuConfig {
    /// Number of guest VCPUs.
    pub vcpu_count: u8,
    /// Enable simultaneous multithreading in the CPUID configuration.
    pub smt: bool,
    /// Configuration for vCPU
    pub cpu_config: CpuConfiguration,
}
```

vCPU 唤醒使用 `sigrtmin()` 加偏移 0，即不额外偏移的实时信号；`VCPU_JOIN_TIMEOUT` 为 1 秒，用于 Drop 时等待线程退出。`VcpuError` 覆盖 vCPU 配置错误、KVM 退出错误、信号发送失败、线程启动失败与 GDB 请求错误；`VcpuConfig` 保存 `vcpu_count: u8`、是否在 CPUID 中启用 SMT 的 `smt` 标志以及 CPU 配置。

### 7. vstate/vcpu.rs：VcpuEvent 与 VcpuResponse 消息集

原文件 `src/vmm/src/vstate/vcpu.rs` L551-612：
```rust
pub enum VcpuEvent {
    /// The vCPU thread will end when receiving this message.
    Finish,
    /// Pause the Vcpu.
    Pause,
    /// Event to resume the Vcpu.
    Resume,
    /// Event to save the state of a paused Vcpu.
    SaveState,
    /// Event to dump CPU configuration of a paused Vcpu.
    DumpCpuConfig,
    /// Event to restore the guest clock of a paused Vcpu.
    RestoreClock(ClockRestore),
}

/// List of responses that the Vcpu reports.
pub enum VcpuResponse {
    /// Requested action encountered an error.
    Error(VcpuError),
    /// Vcpu is stopped.
    Exited(FcExitCode),
    /// Requested action not allowed.
    NotAllowed(String),
    /// Vcpu is paused.
    Paused,
    /// Vcpu is resumed.
    Resumed,
    /// Vcpu state is saved.
    SavedState(Box<VcpuState>),
    /// Vcpu is in the state where CPU config is dumped.
    DumpedCpuConfig(Box<CpuConfiguration>),
    /// Guest clock is restored.
    RestoredClock(ClockRestored),
}

impl fmt::Debug for VcpuResponse {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        use crate::VcpuResponse::*;
        match self {
            Paused => write!(f, "VcpuResponse::Paused"),
            Resumed => write!(f, "VcpuResponse::Resumed"),
            Exited(code) => write!(f, "VcpuResponse::Exited({:?})", code),
            SavedState(_) => write!(f, "VcpuResponse::SavedState"),
            Error(err) => write!(f, "VcpuResponse::Error({:?})", err),
            NotAllowed(reason) => write!(f, "VcpuResponse::NotAllowed({})", reason),
            DumpedCpuConfig(_) => write!(f, "VcpuResponse::DumpedCpuConfig"),
            RestoredClock(restored) => write!(f, "VcpuResponse::RestoredClock({:?})", restored),
        }
    }
}

/// Wrapper over Vcpu that hides the underlying interactions with the Vcpu thread.
#[derive(Debug)]
pub struct VcpuHandle {
    event_sender: Sender<VcpuEvent>,
    response_receiver: Receiver<VcpuResponse>,
    /// VcpuFd
    pub vcpu_fd: VcpuFd,
    // Rust JoinHandles have to be wrapped in Option if you ever plan on 'join()'ing them.
    // We want to be able to join these threads in tests.
    vcpu_thread: Option<thread::JoinHandle<()>>,
}
```

`VcpuEvent` 列出 vCPU 线程可接收的指令：结束、暂停、恢复、在暂停状态下保存状态、转储 CPU 配置与恢复 guest 时钟；`VcpuResponse` 描述响应，包括错误、带退出码的退出、不允许的操作（附原因）、暂停、恢复、保存状态、转储配置与时钟恢复结果。`VcpuHandle` 封装事件发送端、响应接收端、KVM vCPU fd 与可选线程句柄，形成主线程与 vCPU 线程之间严格配对的请求-响应模型。

### 8. vstate/vcpu.rs：send_event 的 immediate_exit、内存屏障与 Drop 超时

原文件 `src/vmm/src/vstate/vcpu.rs` L644-700：
```rust
    pub fn send_event(&mut self, event: VcpuEvent) -> Result<(), VcpuSendEventError> {
        // Use expect() to crash if the other thread closed this channel.
        self.event_sender
            .send(event)
            .expect("event sender channel closed on vcpu end.");
        // Kick the vcpu so it picks up the message.
        // Add a fence to ensure the write is visible to the vpu thread
        self.vcpu_fd.set_kvm_immediate_exit(1);
        fence(Ordering::Release);
        self.vcpu_thread
            .as_ref()
            // Safe to unwrap since constructor make this 'Some'.
            .unwrap()
            .kill(sigrtmin() + VCPU_RTSIG_OFFSET)?;
        Ok(())
    }

    /// Returns a reference to the [`Received`] from which the vcpu's responses can be read.
    pub fn response_receiver(&self) -> &Receiver<VcpuResponse> {
        &self.response_receiver
    }

    /// Asks the paused vCPU to restore its guest clock and waits for the outcome.
    pub fn restore_clock(&mut self, restore: ClockRestore) -> Result<ClockRestored, VmmError> {
        self.send_event(VcpuEvent::RestoreClock(restore))
            .map_err(|_| VmmError::VcpuMessage)?;
        match self.response_receiver.recv_timeout(RECV_TIMEOUT_SEC) {
            Ok(VcpuResponse::RestoredClock(restored)) => Ok(restored),
            Ok(VcpuResponse::Error(err)) => Err(VmmError::RestoreGuestClock(err)),
            _ => Err(VmmError::VcpuMessage),
        }
    }
}

// Wait for the Vcpu thread to finish execution
impl Drop for VcpuHandle {
    fn drop(&mut self) {
        // The vCPU thread owns the response sender, so the channel disconnects
        // once it exits. Wait for that disconnect (draining any stale responses)
        // with a timeout rather than joining unconditionally, so a thread that
        // never finished (e.g. a missed Finish event) fails fast instead of
        // hanging teardown forever.
        let thread = self.vcpu_thread.take().unwrap();
        loop {
            match self.response_receiver.recv_timeout(VCPU_JOIN_TIMEOUT) {
                // Sender dropped: the thread has exited.
                Err(RecvTimeoutError::Disconnected) => break,
                Err(RecvTimeoutError::Timeout) => {
                    let name = thread.thread().name().unwrap_or("<unnamed>");
                    panic!("Timed out waiting for vCPU thread '{name}' to exit")
                }
                // Unexpected: a response was still queued at teardown. Discard
                // it and keep waiting for the thread to exit.
                Ok(response) => {
                    warn!("Discarding unexpected vCPU response during teardown: {response:?}");
                }
            }
```

`send_event` 先把事件写入 channel，再调用 `set_kvm_immediate_exit(1)` 并加入 `Release` 屏障，最后向 vCPU 线程发送实时信号，使可能阻塞在 `KVM_RUN` 的线程尽快返回并处理消息。`restore_clock` 发送恢复时钟事件并以 30 秒超时等待响应。`Drop` 不无限 join，而是在 1 秒超时内循环读取响应，直到发送端断开才认定线程退出；超时则 panic 并带线程名，避免丢失 Finish 事件时拖死整个清理流程。

### 9. vmm lib.rs：save_state 的保存顺序与状态组成

原文件 `src/vmm/src/lib.rs` L594-632：
```rust
    pub fn save_state(&mut self, vm_info: &VmInfo) -> Result<MicrovmState, MicrovmStateError> {
        // We need to save device state before saving KVM state.
        // Some devices, (at the time of writing this comment block device with async engine)
        // might modify the VirtIO transport and send an interrupt to the guest. If we save KVM
        // state before we save device state, that interrupt will never be delivered to the guest
        // upon resuming from the snapshot.
        let device_states = self.device_manager.save();
        let kvm_vm = self
            .vm
            .as_kvm()
            .ok_or_else(|| MicrovmStateError::NotAllowed("save_state requires KVM".into()))?;
        let mut vcpu_states = kvm_vm.save_vcpu_states()?;
        let kvm_state = kvm_vm.kvm().save_state();
        let mut vm_state = {
            #[cfg(target_arch = "x86_64")]
            {
                kvm_vm
                    .save_state()
                    .map_err(MicrovmStateError::SaveVmState)?
            }
            #[cfg(target_arch = "aarch64")]
            {
                let mpidrs = construct_kvm_mpidrs(&vcpu_states);

                kvm_vm
                    .save_state(&mpidrs)
                    .map_err(MicrovmStateError::SaveVmState)?
            }
        };
        kvm_vm.copy_deferred_clocks_to_snapshot(&mut vm_state, &mut vcpu_states);

        Ok(MicrovmState {
            vm_info: vm_info.clone(),
            kvm_state,
            vm_state,
            vcpu_states,
            device_states,
        })
    }
```

`save_state` 先保存设备状态，注释解释原因：异步块设备操作可能在保存 vCPU 状态后继续修改 virtio transport，若设备状态后保存会丢失这些更新；随后要求 VM 必须是 KVM 形态，保存 vCPU 状态、KVM 状态与 VM 状态，并在 aarch64 上构造多处理器 ID 表。最后把延迟时钟复制进快照，返回含 `vm_info`、KVM 状态、VM 状态、vCPU 状态与设备状态的 `MicrovmState`。

### 10. signal_handler.rs：信号处理器退出前写指标与 SIGSYS 判定

原文件 `src/vmm/src/signal_handler.rs` L17-74：
```rust
const SI_OFF_SYSCALL: isize = 6;

const SYS_SECCOMP_CODE: i32 = 1;

#[inline]
fn exit_with_code(exit_code: FcExitCode) {
    // Write the metrics before exiting.
    if let Err(err) = METRICS.write() {
        error_unrestricted!("Failed to write metrics while stopping: {}", err);
    }
    // SAFETY: Safe because we're terminating the process anyway.
    unsafe { libc::_exit(exit_code as i32) };
}

macro_rules! generate_handler {
    ($fn_name:ident ,$signal_name:ident, $exit_code:ident, $signal_metric:expr, $body:ident) => {
        #[inline(always)]
        extern "C" fn $fn_name(num: c_int, info: *mut siginfo_t, _unused: *mut c_void) {
            // SAFETY: Safe because we're just reading some fields from a supposedly valid argument.
            let si_signo = unsafe { (*info).si_signo };
            // SAFETY: Safe because we're just reading some fields from a supposedly valid argument.
            let si_code = unsafe { (*info).si_code };

            if num != si_signo || num != $signal_name {
                exit_with_code(FcExitCode::UnexpectedError);
            }
            $signal_metric.store(1);

            error_unrestricted!(
                "Shutting down VM after intercepting signal {}, code {}.",
                si_signo,
                si_code
            );

            $body(si_code, info);

            match si_signo {
                $signal_name => exit_with_code(crate::FcExitCode::$exit_code),
                _ => exit_with_code(FcExitCode::UnexpectedError),
            };
        }
    };
}

fn log_sigsys_err(si_code: c_int, info: *mut siginfo_t) {
    if si_code != SYS_SECCOMP_CODE {
        // We received a SIGSYS for a reason other than `bad syscall`.
        exit_with_code(FcExitCode::UnexpectedError);
    }

    // SAFETY: Other signals which might do async unsafe things incompatible with the rest of this
    // function are blocked due to the sa_mask used when registering the signal handler.
    let syscall = unsafe { *(info as *const i32).offset(SI_OFF_SYSCALL) };
    error_unrestricted!(
        "Shutting down VM after intercepting a bad syscall ({}).",
        syscall
    );
}
```

`exit_with_code` 先尝试写指标，再调用 `_exit` 立即结束进程；`generate_handler` 宏生成的处理器校验传入信号号与 `siginfo` 中的信号号一致，否则以 `UnexpectedError` 退出，记录信号指标与错误日志后执行信号专用主体，最终按信号映射到对应退出码。`log_sigsys_err` 只接受 seccomp 产生的 `SYS_SECCOMP_CODE`，从 `siginfo` 偏移 6 读取被拦截的系统调用号并记录 `Shutting down VM after intercepting a bad syscall`。

### 11. signal_handler.rs：SIGPIPE 只计数与八个处理器注册

原文件 `src/vmm/src/signal_handler.rs` L134-170：
```rust
extern "C" fn sigpipe_handler(num: c_int, info: *mut siginfo_t, _unused: *mut c_void) {
    // Just record the metric and allow the process to continue, the EPIPE error needs
    // to be handled at caller level.

    // SAFETY: Safe because we're just reading some fields from a supposedly valid argument.
    let si_signo = unsafe { (*info).si_signo };
    // SAFETY: Safe because we're just reading some fields from a supposedly valid argument.
    let si_code = unsafe { (*info).si_code };

    if num != si_signo || num != SIGPIPE {
        error_unrestricted!("Received invalid signal {}, code {}.", si_signo, si_code);
        return;
    }

    // Do not log here: the write that raised SIGPIPE is usually a log write, so
    // logging would re-enter the logger mid-write on this same thread.
    METRICS.signals.sigpipe.inc();
}

/// Registers all the required signal handlers.
///
/// Custom handlers are installed for: `SIGBUS`, `SIGSEGV`, `SIGSYS`
/// `SIGXFSZ` `SIGXCPU` `SIGPIPE` `SIGHUP` and `SIGILL`.
pub fn register_signal_handlers() -> vmm_sys_util::errno::Result<()> {
    // Call to unsafe register_signal_handler which is considered unsafe because it will
    // register a signal handler which will be called in the current thread and will interrupt
    // whatever work is done on the current thread, so we have to keep in mind that the registered
    // signal handler must only do async-signal-safe operations.
    register_signal_handler(SIGSYS, sigsys_handler)?;
    register_signal_handler(SIGBUS, sigbus_handler)?;
    register_signal_handler(SIGSEGV, sigsegv_handler)?;
    register_signal_handler(SIGXFSZ, sigxfsz_handler)?;
    register_signal_handler(SIGXCPU, sigxcpu_handler)?;
    register_signal_handler(SIGPIPE, sigpipe_handler)?;
    register_signal_handler(SIGHUP, sighup_handler)?;
    register_signal_handler(SIGILL, sigill_handler)?;
    Ok(())
```

SIGPIPE 处理器只校验信号号并递增 `METRICS.signals.sigpipe`，随后返回继续运行；注释说明触发 SIGPIPE 的写操作通常正是日志写，如果在处理器里再写日志会重入同一线程的日志器。`register_signal_handlers` 依次注册 SIGSYS、SIGBUS、SIGSEGV、SIGXFSZ、SIGXCPU、SIGPIPE、SIGHUP 与 SIGILL 共八个自定义处理器，并在注释中提醒处理器只应执行异步信号安全操作；而 `docs/prod-host-setup.md` 明确指出当前实现写日志和刷指标使用锁，并不满足该要求。

## 二、guest 内存、memfd 与快照格式

### 12. vstate/memory.rs：2 MiB 对齐与 HUGETLB 标志掩码

原文件 `src/vmm/src/vstate/memory.rs` L38-47：
```rust
pub type GuestMemoryMmap = vm_memory::GuestRegionCollection<GuestRegionMmapExt>;

/// The alignment used to allocate guest memory.
/// Chosen to enable optimizations on host kernel, e.g. allow huge pages at the beginning of the memory space.
const GUEST_MEMORY_ALIGNMENT: usize = mib_to_bytes(2);
/// A mask to extract mmap's flags related to HUGETLB
const HUGETLB_FLAG_MASK: libc::c_int = libc::MAP_HUGETLB | (0x3F << libc::MAP_HUGE_SHIFT);

/// Errors associated with dumping guest memory to file.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
```

`GuestMemoryMmap` 被定义为 `GuestRegionCollection<GuestRegionMmapExt>`；`GUEST_MEMORY_ALIGNMENT` 为 2 MiB，注释说明该对齐是为了利用内核优化，例如允许大页落在内存空间开头。`HUGETLB_FLAG_MASK` 组合 `MAP_HUGETLB` 与 6 位大页大小字段掩码，用于从 mmap 返回的标志中提取与 hugetlb 相关的部分。

### 13. vstate/memory.rs：MemfdBacking 与 snapshot_file/mark_dirty_host

原文件 `src/vmm/src/vstate/memory.rs` L1045-1146：
```rust
pub struct MemfdBacking {
    /// The memfd. In an [Arc], so it can be placed inside a [FileOffset].
    pub file: Arc<File>,
    /// Size of the part of the memfd that regions have been mapped from so far. The next region
    /// is mapped at this offset.
    allocated_size: u64,
    /// Guest address at which the last allocated region ends. The next region must start at or
    /// after it.
    next_guest_addr: GuestAddress,
}

impl MemfdBacking {
    /// Creates a sealed memfd of `total_size` bytes.
    pub fn new(total_size: u64, huge_pages: HugePageConfig) -> Result<Self, MemoryError> {
        let memfd_file = create_memfd(total_size, huge_pages.into())?.into_file();
        Ok(Self {
            file: Arc::new(memfd_file),
            allocated_size: 0,
            next_guest_addr: GuestAddress(0),
        })
    }

    /// Maps `regions` `MAP_SHARED` from the memfd, one after the other, right after the regions
    /// allocated so far. Fails if they do not fit in what is left of the memfd, if they are not in
    /// increasing guest address order, or if any of them starts below the end of a previously
    /// allocated region.
    pub fn allocate(
        &mut self,
        regions: &[(GuestAddress, usize)],
        track_dirty_pages: bool,
        huge_pages: HugePageConfig,
    ) -> Result<Vec<GuestRegionMmap>, MemoryError> {
        let mut next_guest_addr = self.next_guest_addr;
        for &(start, size) in regions {
            if start < next_guest_addr {
                return Err(MemoryError::RegionsOutOfOrder(start.0, next_guest_addr.0));
            }
            next_guest_addr = start
                .checked_add(size as u64)
                .ok_or(MemoryError::OffsetTooLarge)?;
        }

        let guest_memory = memory_regions_from_ranges_file_backed(
            regions,
            libc::MAP_SHARED | huge_pages.mmap_flags(),
            FileOffset::from_arc(Arc::clone(&self.file), self.allocated_size),
            track_dirty_pages,
            huge_pages.madvise_flags(),
        )?;
        // `memory_regions_from_ranges_file_backed` checked that every region ends within the
        // memfd.
        self.allocated_size += guest_memory.iter().map(|r| r.len()).sum::<u64>();
        self.next_guest_addr = next_guest_addr;
        Ok(guest_memory)
    }
}

/// Creates a GuestMemoryMmap given a `file` containing the data
/// and a `state` containing mapping information.
pub fn snapshot_file(
    file: File,
    regions: &[(GuestAddress, usize)],
    track_dirty_pages: bool,
    huge_pages: HugePageConfig,
) -> Result<Vec<GuestRegionMmap>, MemoryError> {
    memory_regions_from_ranges_file_backed(
        regions,
        libc::MAP_PRIVATE,
        FileOffset::new(file, 0),
        track_dirty_pages,
        huge_pages.madvise_flags(),
    )
}

/// Marks as dirty the `len` bytes of guest memory mapped at host address `ptr`.
///
/// `[ptr, ptr + len)` must lie within a single region of `mem`, as ranges resolved with
/// `get_slice` do.
///
/// # Panics
///
/// Panics if `len > 0` and the range does not fall within a single region.
pub fn mark_dirty_host(mem: &GuestMemoryMmap, ptr: *const u8, len: usize) {
    if len == 0 {
        return;
    }
    let start = ptr as usize;
    let end = start.strict_add(len);
    for region in mem.iter() {
        let region_start = region.as_ptr() as usize;
        let region_end = region_start.strict_add(region.size());
        if region_start <= start && end <= region_end {
            region
                .bitmap()
                .mark_dirty(start.strict_sub(region_start), len);
            return;
        }
    }
    unreachable!("host range {ptr:p}+{len:#x} is not within a single guest memory region");
}

/// Marks dirty in `bitmap` the pages whose bits are set in `bits`.
```

`MemfdBacking` 持有一个带密封的 memfd 文件与已分配大小、下一个 guest 地址；`new` 按总大小创建 memfd，`allocate` 要求区域按 guest 地址递增且不重叠、不越界，以 `MAP_SHARED` 加上大页标志映射并在失败时返回具体错误。`snapshot_file` 以 `MAP_PRIVATE` 映射快照内存文件，`mark_dirty_host` 只接受落在单个区域内的主机地址范围，找不到区域直接 `unreachable!` panic；注释强调调用方必须先保证范围在同一区域内。

### 14. vstate/memory.rs：GuestMemoryExtension trait 的脏页与转储接口

原文件 `src/vmm/src/vstate/memory.rs` L1158-1200：
```rust
pub trait GuestMemoryExtension
where
    Self: Sized,
{
    /// Describes GuestMemoryMmap through a GuestMemoryState struct.
    fn describe(&self) -> GuestMemoryState;

    /// Mark memory range as dirty
    fn mark_dirty(&self, addr: GuestAddress, len: usize);

    /// Dumps all contents of GuestMemoryMmap to a writer.
    fn dump<T: WriteVolatile + std::io::Seek>(&self, writer: &mut T) -> Result<(), MemoryError>;

    /// Dumps all pages of GuestMemoryMmap present in `dirty_bitmap` to a writer.
    fn dump_dirty<T: WriteVolatile + std::io::Seek>(
        &self,
        writer: &mut T,
        dirty_bitmap: &DirtyBitmap,
    ) -> Result<(), MemoryError>;

    /// Takes Firecracker's dirty bits, one bitmap per region, clearing them. Every region must
    /// track dirty pages.
    #[must_use]
    fn take_dirty(&self) -> DirtyBitmap;

    /// Resets all the memory region bitmaps
    #[cfg(test)]
    fn reset_dirty(&self);

    /// ORs into `dirty_bitmap` each plugged slot's log, as `read_log` returns it. Stops at the
    /// first log that fails to read.
    fn merge_slot_kvm_dirty_logs<E, F>(
        &self,
        dirty_bitmap: &mut DirtyBitmap,
        read_log: F,
    ) -> Result<(), E>
    where
        F: FnMut(&GuestMemorySlot<'_>) -> Result<Vec<u64>, E>;

    /// Marks dirty again every page set in `dirty_bitmap`.
    fn store_dirty_bitmap(&self, dirty_bitmap: &DirtyBitmap);

    /// Apply a function to each region in a memory range
```

扩展 trait 把 guest 内存操作抽象为：`describe` 生成 `GuestMemoryState`、`mark_dirty` 标记范围、`dump` 全量写出、`dump_dirty` 只写脏位图标记的页、`take_dirty` 取出并清除 Firecracker 脏位图、`merge_slot_kvm_dirty_logs` 把 KVM 槽日志按位或进脏位图、`store_dirty_bitmap` 重新标记脏页、`try_for_each_region_in_range` 遍历范围内区域。这些方法是差异快照与热插拔内存跟踪的基础。

### 15. vstate/memory.rs：create_memfd 的密封流程

原文件 `src/vmm/src/vstate/memory.rs` L1428-1456：
```rust
fn create_memfd(
    mem_size: u64,
    hugetlb_size: Option<memfd::HugetlbSize>,
) -> Result<memfd::Memfd, MemoryError> {
    // Create a memfd.
    let opts = memfd::MemfdOptions::default()
        .hugetlb(hugetlb_size)
        .allow_sealing(true);
    let mem_file = opts.create("guest_mem").map_err(MemoryError::Memfd)?;

    // Resize to guest mem size.
    mem_file
        .as_file()
        .set_len(mem_size)
        .map_err(MemoryError::MemfdSetLen)?;

    // Add seals to prevent further resizing.
    let mut seals = memfd::SealsHashSet::new();
    seals.insert(memfd::FileSeal::SealShrink);
    seals.insert(memfd::FileSeal::SealGrow);
    mem_file.add_seals(&seals).map_err(MemoryError::Memfd)?;

    // Prevent further sealing changes.
    mem_file
        .add_seal(memfd::FileSeal::SealSeal)
        .map_err(MemoryError::Memfd)?;

    Ok(mem_file)
}
```

`create_memfd` 允许大页选项并启用密封，创建名为 `guest_mem` 的 memfd 后把长度设置为请求大小；随后加入禁止缩小与禁止增长的密封，最后再加 `SealSeal` 禁止再次修改密封集合。这样共享给外部进程的 memfd 在大小上不可变，也防止后端进程或 guest 侧协作方重新打开大小调整能力。

### 16. persist.rs：SNAPSHOT_VERSION 与 create_snapshot 步骤

原文件 `src/vmm/src/persist.rs` L145-210：
```rust
pub const SNAPSHOT_VERSION: Version = Version::new(13, 0, 0);

/// Creates a Microvm snapshot.
pub fn create_snapshot(
    vmm: &mut Vmm,
    vm_info: &VmInfo,
    params: &CreateSnapshotParams,
) -> Result<(), CreateSnapshotError> {
    vmm.can_snapshot(params.snapshot_type)
        .map_err(CreateSnapshotError::MicrovmState)?;

    let microvm_state = vmm
        .save_state(vm_info)
        .map_err(CreateSnapshotError::MicrovmState)?;

    snapshot_state_to_file(
        &microvm_state,
        &params.snapshot_path,
        params.sync_snapshot_files,
    )?;

    let kvm_vm = vmm.vm.as_kvm().ok_or_else(|| {
        CreateSnapshotError::MicrovmState(MicrovmStateError::NotAllowed(
            "snapshot requires KVM".into(),
        ))
    })?;
    // Devices record which queue pages they wrote, but only report them to the dirty bitmap
    // when asked, to keep the data path free of contention on the bitmap.
    vmm.device_manager.commit_dirty();

    kvm_vm.snapshot_memory_to_path(
        &params.mem_file_path,
        params.snapshot_type,
        params.sync_snapshot_files,
    )?;
    // The memory file now holds all of the guest memory, so Diff snapshots can build on it
    vmm.can_create_diff_snapshots = true;

    Ok(())
}

fn snapshot_state_to_file(
    microvm_state: &MicrovmState,
    snapshot_path: &Path,
    sync_snapshot_files: bool,
) -> Result<(), CreateSnapshotError> {
    use self::CreateSnapshotError::*;
    let mut snapshot_file = OpenOptions::new()
        .create(true)
        .write(true)
        .truncate(true)
        .open(snapshot_path)
        .map_err(|err| SnapshotBackingFile("open", err))?;

    let snapshot = Snapshot::new(microvm_state);
    snapshot.save(&mut snapshot_file)?;
    snapshot_file
        .flush()
        .map_err(|err| SnapshotBackingFile("flush", err))?;
    if sync_snapshot_files {
        snapshot_file
            .sync_all()
            .map_err(|err| SnapshotBackingFile("sync_all", err))?;
    }
    Ok(())
}
```

当前快照状态版本为 `13.0.0`，与 1.19.0 变更日志中 aarch64 GPIO 控制器状态加入导致版本提升一致。`create_snapshot` 先检查当前 VMM 允许创建该类型快照，调用 `save_state`，再把状态写到快照路径（打开文件时创建/写/截断，序列化后 flush，按 `sync_snapshot_files` 决定是否 `sync_all`）；随后要求 VM 为 KVM、让设备管理器提交已记录的脏页，并调用 KVM 的 `snapshot_memory_to_path` 写出内存。完成后把 `can_create_diff_snapshots` 置真，因为内存文件已含全部 guest 内存。

### 17. persist.rs：快照状态 sanity 检查的错误集与逻辑

原文件 `src/vmm/src/persist.rs` L283-371：
```rust
pub enum SnapShotStateSanityCheckError {
    /// No memory region defined.
    NoMemory,
    /// No DRAM memory region defined.
    NoDramMemory,
    /// DRAM memory has more than a single slot.
    DramMemoryTooManySlots,
    /// DRAM memory is unplugged.
    DramMemoryUnplugged,
    /// Hotpluggable memory needs exactly one region and a memory hotplug device.
    HotpluggableMemoryMismatch,
    /// Memory hotplug device size of {0} bytes is not a whole number of MiB that fits in 32 bits.
    MemoryHotplugSizeNotMib(u64),
    /// Memory hotplug config error: {0}
    MemoryHotplugConfig(#[from] MemoryHotplugConfigError),
    /// Memory hotplug device {0} is not a multiple of its block size.
    MemoryHotplugDeviceUnaligned(&'static str),
    /// Memory hotplug device {0} is larger than its region.
    MemoryHotplugDeviceTooLarge(&'static str),
    /// Memory hotplug device does not have one plugged bit per block.
    MemoryHotplugBlockCountMismatch,
    /// Hotpluggable memory region does not match the device's address, size or slot count.
    MemoryHotplugRegionMismatch,
    /// Hotpluggable memory slot {0} plug state does not match its blocks.
    MemoryHotplugSlotMismatch(usize),
}

/// Performs sanity checks against the state file and returns specific errors.
pub fn snapshot_state_sanity_check(
    microvm_state: &MicrovmState,
) -> Result<(), SnapShotStateSanityCheckError> {
    // Check that the snapshot contains at least 1 mem region, that at least one is Dram,
    // that Dram region contains a single plugged slot, and that a hotpluggable region matches
    // the memory hotplug device.
    // Upper bound check will be done when creating guest memory by comparing against
    // KVM max supported value kvm_context.max_memslots().
    let regions = &microvm_state.vm_state.memory.regions;

    if regions.is_empty() {
        return Err(SnapShotStateSanityCheckError::NoMemory);
    }

    if !regions
        .iter()
        .any(|r| r.region_type == GuestRegionType::Dram)
    {
        return Err(SnapShotStateSanityCheckError::NoDramMemory);
    }

    for dram_region in regions
        .iter()
        .filter(|r| r.region_type == GuestRegionType::Dram)
    {
        if dram_region.plugged.len() != 1 {
            return Err(SnapShotStateSanityCheckError::DramMemoryTooManySlots);
        }

        if !dram_region.plugged[0] {
            return Err(SnapShotStateSanityCheckError::DramMemoryUnplugged);
        }
    }

    let memory_device = match &microvm_state.device_states.virtio_state {
        VirtioDevicesState::Mmio(mmio_state) => mmio_state
            .memory_device
            .as_ref()
            .map(|device| &device.device_state),
        VirtioDevicesState::Pci(pci_state) => pci_state
            .virtio_devices
            .memory_device
            .as_ref()
            .map(|device| &device.device_state),
    };
    let mut hotpluggable = regions
        .iter()
        .filter(|r| r.region_type == GuestRegionType::Hotpluggable);
    match (hotpluggable.next(), hotpluggable.next(), memory_device) {
        (None, _, None) => {}
        (Some(region), None, Some(device)) => device.validate_layout(region)?,
        _ => return Err(SnapShotStateSanityCheckError::HotpluggableMemoryMismatch),
    }

    #[cfg(target_arch = "x86_64")]
    validate_cpu_vendor(microvm_state);
    #[cfg(target_arch = "aarch64")]
    validate_cpu_manufacturer_id(microvm_state);

    Ok(())
}
```

错误枚举列出所有内存结构不一致情形：没有区域、没有 DRAM、DRAM 槽数不是 1、DRAM 未插入、热插拔区域与设备不匹配、热插拔设备大小不是整 MiB 或过大、块数量不匹配、区域地址/大小/槽数不匹配等。检查逻辑要求至少一个区域且至少一个 DRAM、每个 DRAM 恰好有一个已插入槽且为真、热插拔区域与热插拔设备必须同时存在或同时缺失并通过 `validate_layout`；x86_64 上调用 CPU 厂商检查，aarch64 上检查制造商 ID。

### 18. persist.rs：restore_from_snapshot 的参数重写与内存后端分派

原文件 `src/vmm/src/persist.rs` L398-507：
```rust
pub fn restore_from_snapshot(
    instance_info: &InstanceInfo,
    event_manager: &mut EventManager,
    seccomp_filters: &BpfThreadMap,
    params: &LoadSnapshotParams,
    vm_resources: &mut VmResources,
) -> Result<Arc<Mutex<Vmm>>, RestoreFromSnapshotError> {
    let mut microvm_state = snapshot_state_from_file(&params.snapshot_path)?;
    match &mut microvm_state.device_states.virtio_state {
        VirtioDevicesState::Mmio(devices) => apply_device_overrides(devices, params)?,
        VirtioDevicesState::Pci(pci) => apply_device_overrides(&mut pci.virtio_devices, params)?,
    }

    let track_dirty_pages = params.track_dirty_pages;

    let vcpu_count = microvm_state
        .vcpu_states
        .len()
        .try_into()
        .map_err(|_| MachineConfigError::InvalidVcpuCount)
        .map_err(BuildMicrovmFromSnapshotError::VmUpdateConfig)?;

    // Due to questionable past API design decisions whether the restored VM
    // uses PCI is decided by the snapshot and not by the --enable-pci flag of
    // the process doing the restore. Set the option based on the snapshot
    // state.
    let pci_enabled = matches!(
        microvm_state.device_states.virtio_state,
        VirtioDevicesState::Pci(_)
    );
    if pci_enabled != vm_resources.pci_enabled {
        warn!(
            "The snapshot's PCI configuration does not match --enable-pci; \
             following the snapshot configuration."
        );
    }
    vm_resources.pci_enabled = pci_enabled;

    vm_resources
        .update_machine_config(&MachineConfigUpdate {
            vcpu_count: Some(vcpu_count),
            mem_size_mib: Some(u64_to_usize(microvm_state.vm_info.mem_size_mib)),
            smt: Some(microvm_state.vm_info.smt),
            cpu_template: Some(microvm_state.vm_info.cpu_template),
            track_dirty_pages: Some(track_dirty_pages),
            huge_pages: Some(params.huge_pages.resolve(microvm_state.vm_info.huge_pages)),
            pcie_hotplug_ports: Some(microvm_state.vm_info.pcie_hotplug_ports),
            mem_backend: Some(None),
            #[cfg(feature = "gdb")]
            gdb_socket_path: None,
        })
        .map_err(BuildMicrovmFromSnapshotError::VmUpdateConfig)?;
    // Report the backend this restore uses in the machine configuration, whatever its type.
    // It is set here and not through the update above, which only accepts what
    // `PUT /machine-config` does: a `SharedMemfd` backend to share memory with at boot.
    vm_resources.machine_config.mem_backend = Some(params.mem_backend.clone());

    // Some sanity checks before building the microvm.
    snapshot_state_sanity_check(&microvm_state)?;

    let mem_backend_path = &params.mem_backend.backend_path;
    let mem_state = &microvm_state.vm_state.memory;

    let (guest_memory, uffd) = match params.mem_backend.backend_type {
        MemBackendType::File => {
            if vm_resources.machine_config.huge_pages.is_hugetlbfs() {
                return Err(RestoreFromSnapshotGuestMemoryError::File(
                    GuestMemoryFromFileError::HugetlbfsSnapshot,
                )
                .into());
            }
            (
                guest_memory_from_file(
                    mem_backend_path,
                    mem_state,
                    track_dirty_pages,
                    vm_resources.machine_config.huge_pages,
                )
                .map_err(RestoreFromSnapshotGuestMemoryError::File)?,
                None,
            )
        }
        MemBackendType::Uffd => guest_memory_from_uffd(
            mem_backend_path,
            mem_state,
            track_dirty_pages,
            vm_resources.machine_config.huge_pages,
        )
        .map_err(RestoreFromSnapshotGuestMemoryError::Uffd)?,
        MemBackendType::SharedMemfd => guest_memory_from_shared_memfd(
            mem_backend_path,
            mem_state,
            track_dirty_pages,
            vm_resources.machine_config.huge_pages,
        )
        .map_err(RestoreFromSnapshotGuestMemoryError::SharedMemfd)?,
    };
    builder::build_microvm_from_snapshot(
        instance_info,
        event_manager,
        microvm_state,
        guest_memory,
        uffd,
        seccomp_filters,
        vm_resources,
        params.clock_realtime,
        params.resume_vm,
    )
    .map_err(RestoreFromSnapshotError::Build)
}
```

恢复流程先读状态文件并应用设备覆盖（网络、vsock、驱动、pmem 等），把 vCPU 数从状态中的长度转成配置值；PCI 模式以快照内容决定，与命令行 `--enable-pci` 不一致时仅告警并采用快照设置。随后以快照中的内存大小、SMT、CPU 模板、脏页跟踪、大页解析结果与热插拔端口更新机器配置，并把实际使用的内存后端写入配置。完成 `snapshot_state_sanity_check` 后按后端类型加载内存：File 后端拒绝 hugetlbfs，Uffd 与 SharedMemfd 分别建立缺页处理握手，最后调用 `build_microvm_from_snapshot`。

### 19. persist.rs：三种内存后端与 SharedMemfd 的 fd 顺序

原文件 `src/vmm/src/persist.rs` L600-664：
```rust
fn guest_memory_from_file(
    mem_file_path: &Path,
    mem_state: &GuestMemoryState,
    track_dirty_pages: bool,
    huge_pages: HugePageConfig,
) -> Result<Vec<GuestRegionMmap>, GuestMemoryFromFileError> {
    let mem_file = File::open(mem_file_path)?;
    let guest_mem = memory::snapshot_file(
        mem_file,
        &mem_state.regions(),
        track_dirty_pages,
        huge_pages,
    )?;
    Ok(guest_mem)
}

/// Error type for [`guest_memory_from_uffd`], [`guest_memory_from_shared_memfd`] and
/// [`register_uffd`]
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum GuestMemoryFromUffdError {
    /// Failed to restore guest memory: {0}
    Restore(#[from] MemoryError),
    /// Failed to UFFD object: {0}
    Create(userfaultfd::Error),
    /// Failed to register memory address range with the userfaultfd object: {0}
    Register(userfaultfd::Error),
    /// {0}
    Handshake(#[from] HandshakeError),
}

/// Creates anonymous guest memory for a restore served by a page fault handler. The handler at
/// `mem_uds_path` receives the userfaultfd.
fn guest_memory_from_uffd(
    mem_uds_path: &Path,
    mem_state: &GuestMemoryState,
    track_dirty_pages: bool,
    huge_pages: HugePageConfig,
) -> Result<(Vec<GuestRegionMmap>, Option<Uffd>), GuestMemoryFromUffdError> {
    let guest_memory = memory::anonymous(&mem_state.regions(), track_dirty_pages, huge_pages)?;
    let uffd = register_uffd(&guest_memory)?;
    Handshake::new(guest_memory.iter(), huge_pages).send(mem_uds_path, &[uffd.as_raw_fd()])?;
    Ok((guest_memory, Some(uffd)))
}

/// Like [`guest_memory_from_uffd`], with guest memory in a memfd that the handshake carries
/// after the uffd.
fn guest_memory_from_shared_memfd(
    mem_uds_path: &Path,
    mem_state: &GuestMemoryState,
    track_dirty_pages: bool,
    huge_pages: HugePageConfig,
) -> Result<(Vec<GuestRegionMmap>, Option<Uffd>), GuestMemoryFromUffdError> {
    let regions = mem_state.regions();
    let total_size = regions
        .iter()
        .try_fold(0u64, |acc, &(_, size)| acc.checked_add(size as u64))
        .ok_or(MemoryError::OffsetTooLarge)?;
    let mut backing = MemfdBacking::new(total_size, huge_pages)?;
    let guest_memory = backing.allocate(&regions, track_dirty_pages, huge_pages)?;
    let uffd = register_uffd(&guest_memory)?;
    // The uffd comes first and the memfd last; this order is part of the API.
    Handshake::new(guest_memory.iter(), huge_pages)
        .send(mem_uds_path, &[uffd.as_raw_fd(), backing.file.as_raw_fd()])?;
    Ok((guest_memory, Some(uffd)))
}
```

`guest_memory_from_file` 直接打开内存文件交给 `memory::snapshot_file`；`guest_memory_from_uffd` 分配匿名内存、注册 userfaultfd，并通过握手只发送 uffd 描述符；`guest_memory_from_shared_memfd` 先用 `checked_add` 求出全部区域总大小，以密封 memfd 作为后端分配映射并注册 uffd，握手同时发送两个描述符。代码注释明确 uffd 必须在前、memfd 必须在后，这个顺序是握手 API 的一部分。

### 20. snapshot/mod.rs：魔数、10 MB 反序列化上限与头部结构

原文件 `src/vmm/src/snapshot/mod.rs` L41-80：
```rust
const SNAPSHOT_MAGIC_ID: u64 = 0x0710_1984_8664_0000u64;

#[cfg(target_arch = "aarch64")]
const SNAPSHOT_MAGIC_ID: u64 = 0x0710_1984_AAAA_0000u64;

/// Maximum size in bytes for snapshot deserialization to prevent DOS attacks.
/// Snapshots contain VM state which can be large, but we set a reasonable upper bound.
/// This limit is 10MB which should be sufficient for any legitimate snapshot.
const SNAPSHOT_DESERIALIZATION_BYTES_LIMIT: usize = 10_000_000;

/// Error definitions for the Snapshot API.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum SnapshotError {
    /// CRC64 validation failed
    Crc64,
    /// Invalid data version: {0}
    InvalidFormatVersion(Version),
    /// Magic value does not match arch: {0}
    InvalidMagic(u64),
    /// An error occurred during bitcode serialization: {0}
    Bitcode(#[from] bitcode::Error),
    /// IO Error: {0}
    Io(#[from] std::io::Error),
    /// Snapshot size exceeds limit of {0} bytes
    SizeLimitExceeded(usize),
}

fn serialize<S: Serialize, W: Write>(data: &S, write: &mut W) -> Result<(), SnapshotError> {
    let encoded = bitcode::serialize(data)?;
    write.write_all(&encoded).map_err(SnapshotError::Io)
}

/// Firecracker snapshot header
#[derive(Debug, Serialize, Deserialize)]
struct SnapshotHdr {
    /// magic value
    magic: u64,
    /// Snapshot data version
    version: Version,
}
```

快照魔数按架构区分：x86_64 为 `0x0710_1984_8664_0000`，aarch64 为 `0x0710_1984_AAAA_0000`。为防拒绝服务，快照反序列化限制为 10 MB；错误枚举包括 CRC64 校验失败、版本不兼容、魔数不匹配、bitcode 反序列化失败、IO 错误与大小超限。序列化直接调用 bitcode，`SnapshotHdr` 只包含 64 位魔数与版本。

### 21. snapshot/mod.rs：load 的 CRC64 验证与 save 的校验和追加

原文件 `src/vmm/src/snapshot/mod.rs` L135-232：
```rust
pub struct Snapshot<Data> {
    header: SnapshotHdr,
    /// The data stored int his [`Snapshot`]
    pub data: Data,
}

impl<Data> Snapshot<Data> {
    /// Constructs a new snapshot with the given `data`.
    pub fn new(data: Data) -> Self {
        Self {
            header: SnapshotHdr {
                magic: SNAPSHOT_MAGIC_ID,
                version: SNAPSHOT_VERSION,
            },
            data,
        }
    }

    /// Gets the version of this snapshot
    pub fn version(&self) -> &Version {
        &self.header.version
    }
}

impl<Data: DeserializeOwned> Snapshot<Data> {
    pub(crate) fn load_without_crc_check(buf: &[u8]) -> Result<Self, SnapshotError> {
        // Check size limit to prevent DOS attacks
        if buf.len() > SNAPSHOT_DESERIALIZATION_BYTES_LIMIT {
            return Err(SnapshotError::SizeLimitExceeded(
                SNAPSHOT_DESERIALIZATION_BYTES_LIMIT,
            ));
        }

        let snapshot: Self = bitcode::deserialize(buf)?;

        // Validate the header
        if snapshot.header.magic != SNAPSHOT_MAGIC_ID {
            return Err(SnapshotError::InvalidMagic(snapshot.header.magic));
        }

        if snapshot.header.version.major() != SNAPSHOT_VERSION.major()
            || snapshot.header.version.minor() > SNAPSHOT_VERSION.minor()
        {
            return Err(SnapshotError::InvalidFormatVersion(snapshot.header.version));
        }

        Ok(snapshot)
    }

    /// Loads a snapshot from the given [`Read`] instance, performing all validations
    /// (CRC, snapshot magic value, snapshot version).
    pub fn load<R: Read>(reader: &mut R) -> Result<Self, SnapshotError> {
        // Check size limit before reading the full file to prevent DOS attacks
        let mut buf = Vec::new();
        let bytes_read = reader
            .take((SNAPSHOT_DESERIALIZATION_BYTES_LIMIT + 1) as u64)
            .read_to_end(&mut buf)?;

        if bytes_read > SNAPSHOT_DESERIALIZATION_BYTES_LIMIT {
            return Err(SnapshotError::SizeLimitExceeded(
                SNAPSHOT_DESERIALIZATION_BYTES_LIMIT,
            ));
        }

        // The last 8 bytes are the CRC, so we need to separate them
        if buf.len() < 8 {
            return Err(SnapshotError::Io(std::io::Error::new(
                std::io::ErrorKind::UnexpectedEof,
                "File too short to contain CRC",
            )));
        }

        let (data_buf, _crc_buf) = buf.split_at(buf.len() - 8);
        let snapshot = Self::load_without_crc_check(data_buf)?;

        let computed_checksum = crc64(0, buf.as_slice());
        // When we read the entire file, we also read the checksum into the buffer. The CRC has the
        // property that crc(0, buf.as_slice()) == 0 iff the last 8 bytes of buf are the checksum
        // of all the preceding bytes, and this is the property we are using here.
        if computed_checksum != 0 {
            return Err(SnapshotError::Crc64);
        }
        Ok(snapshot)
    }
}

impl<Data: Serialize> Snapshot<Data> {
    /// Saves `self` to the given [`Write`] instance, computing the CRC of the written data,
    /// and then writing the CRC into the `Write` instance, too.
    pub fn save<W: Write>(&self, writer: &mut W) -> Result<(), SnapshotError> {
        let mut crc_writer = CRC64Writer::new(writer);
        serialize(self, &mut crc_writer)?;
        // Write the CRC as raw bytes, not bitcode-serialized
        crc_writer
            .writer
            .write_all(&crc_writer.checksum().to_le_bytes())
            .map_err(SnapshotError::Io)
    }
```

`load_without_crc_check` 先检查缓冲区不超 10 MB，反序列化后校验魔数，并要求快照主版本与当前版本相同、次版本不大于当前次版本。`load` 用 `take(limit + 1)` 读入全部内容，拒绝不足 8 字节的文件，切出末尾 8 字节前的数据调用前者，然后计算整段缓冲区的 `crc64(0, buf)`，只有结果为 0 才认为末尾校验和正确，否则报 `Crc64`。`save` 通过 `CRC64Writer` 边序列化边计算校验和，最后以小端原始字节写出校验和。

## 三、x86_64 启动配置与 ACPI 表

### 22. arch/x86_64：E820 常量、最大内存与地址空洞切分

原文件 `src/vmm/src/arch/x86_64/mod.rs` L74-163：
```rust
const E820_RAM: u32 = 1;

// Reserved area that should be avoided during memory allocations
const E820_RESERVED: u32 = 2;
const MEMMAP_TYPE_RAM: u32 = 1;

/// Errors thrown while configuring x86_64 system.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum ConfigurationError {
    /// Invalid e820 setup params.
    E820Configuration,
    /// Error writing MP table to memory: {0}
    MpTableSetup(#[from] mptable::MptableError),
    /// Error writing the zero page of guest memory.
    ZeroPageSetup,
    /// Error writing module entry to guest memory.
    ModlistSetup,
    /// Error writing memory map table to guest memory.
    MemmapTableSetup,
    /// Error writing hvm_start_info to guest memory.
    StartInfoSetup,
    /// Cannot copy kernel file fd
    KernelFile,
    /// Cannot load kernel due to invalid memory configuration or invalid kernel image: {0}
    KernelLoader(linux_loader::loader::Error),
    /// bzImage does not provide a 64-bit entry point
    BzImageMissing64BitEntry,
    /// Cannot load command line string: {0}
    LoadCommandline(linux_loader::loader::Error),
    /// Failed to create guest config: {0}
    CreateGuestConfig(#[from] GuestConfigError),
    /// Error configuring the vcpu for boot: {0}
    VcpuConfigure(#[from] KvmVcpuConfigureError),
    /// Error configuring ACPI: {0}
    Acpi(#[from] crate::acpi::AcpiError),
}

/// Largest guest memory size that fits in the address space alongside the MMIO gaps.
pub const MAX_GUEST_MEM_SIZE: usize = usize::MAX
    - u64_to_usize(MMIO32_MEM_SIZE)
    - u64_to_usize(MMIO64_MEM_SIZE)
    - u64_to_usize(PAST_64BITS_MMIO_SIZE);

/// Returns a Vec of the valid memory addresses.
/// These should be used to configure the GuestMemoryMmap structure for the platform.
/// For x86_64 all addresses are valid from the start of the kernel except an 1GB
/// carve out at the end of 32bit address space, a second 256GB one at the 256GB limit
/// and a third 512GB one at the 512GB limit for pmem and virtio-mem.
pub fn arch_memory_regions(size: usize) -> Result<Vec<(GuestAddress, usize)>, MemoryError> {
    // If we get here with size == 0 something has seriously gone wrong. Firecracker should never
    // try to allocate guest memory of size 0
    assert!(size > 0, "Attempt to allocate guest memory of length 0");

    if size > MAX_GUEST_MEM_SIZE {
        return Err(MemoryError::GuestMemoryTooLarge(size, MAX_GUEST_MEM_SIZE));
    }
    let dram_size = size;

    let mut regions = vec![];

    if let Some((start_past_32bit_gap, remaining_past_32bit_gap)) = arch_memory_regions_with_gap(
        &mut regions,
        0,
        dram_size,
        u64_to_usize(MMIO32_MEM_START),
        u64_to_usize(MMIO32_MEM_SIZE),
    ) && let Some((start_past_64bit_gap, remaining_past_64bit_gap)) =
        arch_memory_regions_with_gap(
            &mut regions,
            start_past_32bit_gap,
            remaining_past_32bit_gap,
            u64_to_usize(MMIO64_MEM_START),
            u64_to_usize(MMIO64_MEM_SIZE),
        )
        && let Some((start_past_pmem_gap, remaining_past_pmem_gap)) = arch_memory_regions_with_gap(
            &mut regions,
            start_past_64bit_gap,
            remaining_past_64bit_gap,
            u64_to_usize(FIRST_ADDR_PAST_64BITS_MMIO),
            u64_to_usize(PAST_64BITS_MMIO_SIZE),
        )
    {
        regions.push((
            GuestAddress(start_past_pmem_gap as u64),
            remaining_past_pmem_gap,
        ));
    }

    Ok(regions)
}
```

模块定义 E820 的 RAM 与保留类型编号，并给出 `MAX_GUEST_MEM_SIZE`：可用地址空间要扣除 MMIO32、MMIO64 与 64 位以上 MMIO 三段空洞。`arch_memory_regions` 在大小为 0 时断言，超过上限返回 `GuestMemoryTooLarge`，否则依次按 MMIO32、MMIO64 与 64 位以上 MMIO 的起止地址切分 DRAM 区域，把超出空洞的部分继续放到更高地址，最后一个区域 pushed 后返回。

### 23. arch/x86_64：configure_system_for_boot 的启动环境构造

原文件 `src/vmm/src/arch/x86_64/mod.rs` L239-303：
```rust
pub fn configure_system_for_boot(
    kvm: &Kvm,
    vm: &KvmVm,
    device_manager: &mut DeviceManager,
    vcpus: &mut [Vcpu],
    vcpu_count: u8,
    smt: bool,
    cpu_template: &CustomCpuTemplate,
    entry_point: EntryPoint,
    initrd: &Option<InitrdConfig>,
    boot_cmdline: Cmdline,
) -> Result<(), ConfigurationError> {
    configure_vcpus_for_boot(
        kvm,
        vcpus,
        vcpu_count,
        smt,
        cpu_template,
        vm.guest_memory(),
        entry_point,
    )?;

    // Write the kernel command line to guest memory. This is x86_64 specific, since on
    // aarch64 the command line will be specified through the FDT.
    let cmdline_size = boot_cmdline
        .as_cstring()
        .map(|cmdline_cstring| cmdline_cstring.as_bytes_with_nul().len())
        .expect("Cannot create cstring from cmdline string");

    load_cmdline(
        vm.guest_memory(),
        GuestAddress(crate::arch::x86_64::layout::CMDLINE_START),
        &boot_cmdline,
    )
    .map_err(ConfigurationError::LoadCommandline)?;

    // Note that this puts the mptable at the last 1k of Linux's 640k base RAM
    mptable::setup_mptable(vm.guest_memory(), &mut vm.resource_allocator(), vcpu_count)
        .map_err(ConfigurationError::MpTableSetup)?;

    match entry_point.protocol {
        BootProtocol::PvhBoot => {
            configure_pvh(vm.guest_memory(), GuestAddress(CMDLINE_START), initrd)?;
        }
        BootProtocol::LinuxBoot => {
            configure_64bit_boot(
                vm.guest_memory(),
                GuestAddress(CMDLINE_START),
                cmdline_size,
                initrd,
                entry_point.setup_header,
            )?;
        }
    }

    // Create ACPI tables and write them in guest memory
    // For the time being we only support ACPI in x86_64
    create_acpi_tables(
        vm.guest_memory(),
        device_manager,
        &mut vm.resource_allocator(),
        vcpus,
    )?;
    Ok(())
}
```

该函数先配置 vCPU 启动状态，再把内核命令行写到 guest 内存固定地址；随后在 640 KiB 基础内存末端建立 MP 表，并根据启动协议选择 `configure_pvh` 或 `configure_64bit_boot` 写入启动信息与 initrd 地址。最后调用 `create_acpi_tables` 生成 ACPI 表；注释说明当前仅 x86_64 支持 ACPI。任何一步失败都会映射成 `ConfigurationError` 的对应变体。

### 24. acpi-tables rsdp.rs：RSDP 签名、版本与双校验和

原文件 `src/acpi-tables/src/rsdp.rs` L26-56：
```rust
pub struct Rsdp {
    signature: [u8; 8],
    checksum: u8,
    oem_id: [u8; 6],
    revision: u8,
    rsdt_addr: U32,
    length: U32,
    xsdt_addr: U64,
    extended_checksum: u8,
    reserved: [u8; 3],
}

impl Rsdp {
    pub fn new(oem_id: [u8; 6], xsdt_addr: u64) -> Self {
        let mut rsdp = Rsdp {
            // Space in the end of string is needed!
            signature: *b"RSD PTR ",
            checksum: 0,
            oem_id,
            revision: 2,
            rsdt_addr: U32::ZERO,
            length: U32::new(std::mem::size_of::<Rsdp>().try_into().unwrap()),
            xsdt_addr: U64::new(xsdt_addr),
            extended_checksum: 0,
            reserved: [0u8; 3],
        };

        rsdp.checksum = checksum(&[&rsdp.as_bytes()[..20]]);
        rsdp.extended_checksum = checksum(&[rsdp.as_bytes()]);
        rsdp
    }
```

RSDP 结构按 packed 布局排列 signature、checksum、oem_id、revision、rsdt 地址、length、xsdt 地址、扩展校验和与保留字节。构造函数把签名固定为带尾部空格的 `RSD PTR `（注释强调末尾空格必须有），revision 设为 2，长度取结构大小；随后先对前 20 字节计算旧版校验和，再对完整结构计算扩展校验和，使同一结构同时满足 ACPI 1.0 与 2.0 及以上的查找与校验规则。

### 25. acpi-tables xsdt.rs：XSDT 表项编码与校验和

原文件 `src/acpi-tables/src/xsdt.rs` L19-72：
```rust
pub struct Xsdt {
    header: SdtHeader,
    tables: Vec<u8>,
}

impl Xsdt {
    pub fn new(
        oem_id: [u8; 6],
        oem_table_id: [u8; 8],
        oem_revision: u32,
        tables: Vec<u64>,
    ) -> Self {
        let mut tables_bytes = Vec::with_capacity(8 * tables.len());
        for addr in tables {
            tables_bytes.extend(&addr.to_le_bytes());
        }

        let header = SdtHeader::new(
            *b"XSDT",
            (std::mem::size_of::<SdtHeader>() + tables_bytes.len())
                .try_into()
                .unwrap(),
            1,
            oem_id,
            oem_table_id,
            oem_revision,
        );

        let mut xsdt = Xsdt {
            header,

            tables: tables_bytes,
        };

        xsdt.header.checksum = checksum(&[xsdt.header.as_bytes(), (xsdt.tables.as_slice())]);

        xsdt
    }
}

impl Sdt for Xsdt {
    fn len(&self) -> usize {
        std::mem::size_of::<SdtHeader>() + self.tables.len()
    }

    fn write_to_guest<M: GuestMemory>(&mut self, mem: &M, address: GuestAddress) -> Result<()> {
        mem.write_slice(self.header.as_bytes(), address)?;
        let address = address
            .checked_add(size_of::<SdtHeader>() as u64)
            .ok_or(AcpiError::InvalidGuestAddress)?;
        mem.write_slice(self.tables.as_slice(), address)?;
        Ok(())
    }
}
```

`Xsdt::new` 把传入的 64 位表地址逐个转成小端 8 字节序列，构造签名为 `XSDT`、revision 为 1、长度包含头与表项数据的 `SdtHeader`，再对头与表项整体计算校验和。`write_to_guest` 先写头，再以 `checked_add` 计算表项起始地址并在溢出时返回错误，最后写入表项字节；该结构用于列出最高层 ACPI 表地址。

### 26. acpi-tables fadt.rs：FADT 版本、设置函数与写出前重算校验和

原文件 `src/acpi-tables/src/fadt.rs` L109-160：
```rust
    pub fn new(oem_id: [u8; 6], oem_table_id: [u8; 8], oem_revision: u32) -> Self {
        let header = SdtHeader::new(
            *b"FACP",
            // It's fine to unwrap here, we know that the size of the Fadt structure fits in 32
            // bits.
            std::mem::size_of::<Self>().try_into().unwrap(),
            6, // revision 6
            oem_id,
            oem_table_id,
            oem_revision,
        );

        Fadt {
            header,
            fadt_minor_version: 5,
            ..Default::default()
        }
    }

    /// Set the address of the DSDT table
    ///
    /// This sets the 64bit variant, X_DSDT field of the FADT table
    pub fn set_x_dsdt(&mut self, addr: u64) {
        self.x_dsdt = U64::new(addr);
    }

    /// Set the FADT flags
    pub fn set_flags(&mut self, flags: u32) {
        self.flags = U32::new(flags);
    }

    /// Set the IA-PC specific flags
    pub fn setup_iapc_flags(&mut self, flags: u16) {
        self.iapc_boot_arch = U16::new(flags);
    }

    /// Set the hypervisor vendor ID
    pub fn set_hypervisor_vendor_id(&mut self, hypervisor_vendor_id: [u8; 8]) {
        self.hypervisor_vendor_id = hypervisor_vendor_id;
    }
}

impl Sdt for Fadt {
    fn len(&self) -> usize {
        self.header.length.get().try_into().unwrap()
    }

    fn write_to_guest<M: GuestMemory>(&mut self, mem: &M, address: GuestAddress) -> Result<()> {
        self.header.checksum = checksum(&[self.as_bytes()]);
        mem.write_slice(self.as_bytes(), address)?;
        Ok(())
    }
```

`Fadt::new` 以 `FACP` 签名、revision 6、minor 5 及结构体大小构造头，其余字段使用零默认值；随后提供 `set_x_dsdt`、`set_flags`、`setup_iapc_flags` 与 `set_hypervisor_vendor_id` 四个设置函数。`Sdt::write_to_guest` 在写入 guest 内存前重新对整张表计算校验和，确保前面设置函数修改字段后表校验和仍然一致。
