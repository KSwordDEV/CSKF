# xTap：LD_PRELOAD 符号钩子与重入守护注释

本文只做静态注释，绑定 `上游原文/xtap/src/` 的实际行号。代码块为原文节选：标题给出源行范围，保留语句逐字来自对应文件，`...` 表示省略行；完整原文见 [hooks/mod.rs](../上游原文/xtap/src/hooks/mod.rs)、[hooks/bind.rs](../上游原文/xtap/src/hooks/bind.rs)、[hooks/connect.rs](../上游原文/xtap/src/hooks/connect.rs)、[externs.rs](../上游原文/xtap/src/externs.rs)。代码块外为补写说明。`Cargo.toml` 声明 `MIT OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception`，本库按 MIT 选项归档，提交与日期见文末。未构建共享库，也未用 `LD_PRELOAD` 启动任何程序。

## 1. 导出符号替换与 dlsym(RTLD_NEXT)

原文摘录，`externs.rs:10-22`：

```rust
#[unsafe(no_mangle)]
pub unsafe extern "C" fn bind(sockfd: i32, addr: *const sockaddr, addrlen: socklen_t) -> i32 {
    Bind::bind(sockfd, addr, addrlen)
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn connect(sockfd: i32, addr: *const sockaddr, addrlen: socklen_t) -> i32 {
    Connect::connect(sockfd, addr, addrlen)
}
```

注释：

- 这是 ELF 符号层面的 interposition，不是改写 syscall 指令：函数以 C ABI、`no_mangle` 导出与 libc 同名的 `bind`/`connect` 符号。通过 `LD_PRELOAD` 把本共享库放到动态链接搜索顺序前面后，其他动态链接对象对本符号的绑定可被解析到这里。内联系统调用、静态链接程序、libc 内部直接调用/隐藏符号等路径不经过这个导出符号。上游 README 标题写“hook bind() and connect() syscalls”，严格说是 libc 符号层而非内核系统调用层。
- `#[unsafe(no_mangle)]` 是 Rust 2024 edition 的写法；同名普通 `pub fn bind` 也会被 Rust 用作符号名并触发导出语义，这里的显式属性说明作者意图。
- 包装函数入口本身没有检查指针有效性或锁；任何线程调用都直接进入 `Bind::_bind`/`Connect::_connect`。

原文摘录，`hooks/mod.rs:19-45`：

```rust
pub(crate) unsafe fn setup<F>(lock: &OnceLock<F>, symbol: &CStr) -> F
where
    F: Copy,
{
    *lock.get_or_init(|| unsafe {
        debug_log!("Initial setup for {:?}()", symbol);

        let addr = dlsym(RTLD_NEXT, symbol.as_ptr());
        assert!(!addr.is_null(), "Failed to find original {symbol:?}()");

        debug_log!("Resolved real {symbol:?}() to: {:?}", symbol, addr);

        std::mem::transmute_copy(&(addr as *const ()))
    })
}

// This function takes a reference to a thread-local boolean flag and returns the guard
// which will automatically Drop() at scope termination - similar to defer!
fn guard(flag: &'static LocalKey<Cell<bool>>) -> Option<ScopeGuard<(), impl FnOnce(())>> {
    if flag.with(|f| f.replace(true)) {
        None
    } else {
        Some(scopeguard::guard((), |_| {
            flag.with(|f| f.set(false));
        }))
    }
}
```

注释：

- `setup` 用每符号一个 `OnceLock` 懒初始化解引用；`dlsym(RTLD_NEXT, "bind")` 查找当前对象之后搜索顺序中的下一个定义（通常为 libc），结果经 `assert!(!addr.is_null())` 检查后 `transmute_copy` 为函数指针类型。`OnceLock::get_or_init` 在多线程同时首次调用时只执行一次初始化，但若初始化闭包内的 `dlsym`/日志再次触发本符号的钩子，就会在同线程重入并死锁/递归，代码没有为初始化阶段设置重入保护；这一点依赖 `dlsym` 不会回调 `bind`/`connect`，属于运行期前提。
- `assert!` 失败会 panic；从 `extern "C"` 包装函数跨 FFI 边界 panic 在默认设置下会 abort，而非向调用方返回错误。
- `guard` 用线程本地 `Cell<bool>` 实现“本线程当前是否已在钩子内”：`replace(true)` 若原值为 `false`，返回 `Some(ScopeGuard)`，作用域结束 Drop 时 `set(false)`；若原值已是 `true`（重入），返回 `None`。`ScopeGuard` 的闭包在析构时清零，正常返回、`?` 提前返回和 panic 展开都能清理（但 panic 跨 FFI 会 abort）。
- 守护是 **线程粒度**：同线程重入被拦截；其他线程有自己的 `Cell=false`，会各自执行钩子逻辑。共享的 `OnceLock` 与 `LazyLock` 负责跨线程的一次初始化。

## 2. bind 钩子主流程

原文摘录，`hooks/bind.rs:45-76`：

```rust
    fn _bind(sockfd: i32, addr: *const sockaddr, addrlen: socklen_t) -> i32 {
        let _guard = match guard(&IN_HOOK) {
            None => return unsafe { Self::raw()(sockfd, addr, addrlen) },
            Some(g) => g,
        };

        Self::unguarded(sockfd).unwrap_or_else(|| unsafe { Self::raw()(sockfd, addr, addrlen) })
    }
...
    fn unguarded(sockfd: i32) -> Option<i32> {
        if let Some(ip) = *IP {
            let (binded, bind_addrlen) = Self::try_ip(ip);
            Self::try_interface(sockfd, ip, &INTERFACE);

            unsafe { Some(Self::raw()(sockfd, binded, bind_addrlen)) }
        } else {
            debug_log!("No interface address specified, proceeding with raw bind");
            None
        }
    }
```

注释：

- 重入时（`guard` 返回 `None`）直接调用原始 `bind`，不再尝试附加绑定；首次进入则获取 guard，调用 `unguarded`，其返回 `None` 时回退原始 `bind`，返回 `Some`（哪怕值是失败返回码）时不再回退。
- `unguarded` 只在 `IP` 有值时生效：它忽略调用方传入的 `addr` 与 `addrlen`，改用配置的 IP 构造端口 0 的地址，先在 socket 上尝试 `SO_BINDTODEVICE`，再以构造地址调用原始 `bind`。对应用显式调用的 `bind`，这会**改写绑定地址与端口**；对监听型 socket，端口 0 表示交给内核选临时端口，对客户端 `bind` 则改变源地址。`addr` 参数只用于回退原始 `bind`。`IP` 并非只来自 IP 环境变量：`env::parse(&INTERFACE)`（`env.rs:74-87`）在接口已解析时取该接口的首个 IP，接口未指定或找不到时才按顺序读 `XTAP_IP_ENVS`（`env.rs:50-58`），因此仅配置接口变量也通常会得到 `Some(ip)`，进而使用该接口。
- 如果接口解析失败且 6 个 IP 环境变量都没有有效值，`*IP` 为 `None`，直接返回 `None` 走原始 `bind`，`try_interface` 不会执行。接口解析成功时，`IP` 取 `net::first_ip(interface)` 的结果，它本身也可能为 `None`；这时代码同样回退原始 bind，`INTERFACE` 虽有值也不会单独施加 `SO_BINDTODEVICE`。这是 `env::parse` 与 `unguarded` 组合出的边界。
- `unguarded` 在返回 `Some(Self::raw()(...))` 后不检查 errno/返回值，钩子调用方拿到的是原始 bind 的返回码；如果 `try_interface` 的 `setsockopt(SO_BINDTODEVICE)` 失败，仅记录 debug 日志并继续 bind，Rust `SO_BINDTODEVICE` 通常要求 `CAP_NET_RAW`（传统内核）或相应权限，失败会被静默忽略。

### 设备与 IP 构造

原文摘录，`hooks/bind.rs:88-121`：

```rust
    fn try_interface(sockfd: i32, ip: IpAddr, interface: &Option<Interface>) {
        let interface = interface
            .as_ref()
            .map(|i| {
                let name = Self::name_of(i);
                debug_log!(
                    "No IP specified, binding to interface: {}",
                    name.to_str().unwrap()
                );
                name
            })
            .or_else(|| net::interface_by(ip).map(|i| Self::name_of(&i)))
            .unwrap_or_else(|| {
                debug_log!("No interface specified, proceeding with connect without binding");
                CString::default()
            });

        let res = unsafe {
            setsockopt(
                sockfd,
                SOL_SOCKET,
                SO_BINDTODEVICE,
                interface.as_ptr().cast(),
                interface.as_bytes().len() as u32,
            )
        };

        if res != 0 {
            debug_log!(
                "Failed to bind to device: {}",
                std::io::Error::last_os_error()
            );
        }
    }
```

注释：

- 接口来源优先用环境变量解析出的 `INTERFACE`；没有时调用 `net::interface_by(ip)` 按 IP 查找本机接口；都没有时用空 `CString` 调用 `SO_BINDTODEVICE`。空字符串长度传给 `setsockopt`，按 `SO_BINDTODEVICE` 语义通常表示解除设备绑定；是否返回错误不作处理，只写 debug 日志。日志文案“proceeding with connect”是从 connect 场景复用的，实际此处是 bind 路径。
- `interface.as_ptr()` 指向 `CString` 的 NUL 结尾缓冲区，长度只传 `as_bytes().len()`（不含结尾 NUL）；内核对 `optlen` 的解释取决于 NETLINK/内核版本，是否要求包含 NUL 在不同实现中有差异，静态上看它传递的是无 NUL 的长度。
- `name_of` 使用 `CString::new(...).expect(...)`，接口名含 NUL 会 panic；接口通常来自内核/环境变量，异常输入时可触发。

原文摘录，`hooks/bind.rs:126-154`：

```rust
    fn try_ip(ip: IpAddr) -> (*const sockaddr, u32) {
        let sock_addr = SocketAddr::new(ip, 0);
        let mut storage = MaybeUninit::<sockaddr_storage>::uninit();
        let len = match sock_addr {
            SocketAddr::V4(_) => size_of::<sockaddr_in>(),
            SocketAddr::V6(_) => size_of::<sockaddr_in6>(),
        } as u32;

        debug_log!("Binding to interface IP: {:?}", ip);

        unsafe {
            let dst = storage.as_mut_ptr().cast::<u8>();
            let src = (&sock_addr as *const SocketAddr).cast::<u8>();

            std::ptr::copy_nonoverlapping(src, dst, len as usize);

            (storage.as_ptr().cast::<sockaddr>(), len)
        }
    }
...
    pub(crate) fn guarded(sockfd: i32) -> Option<i32> {
        let _guard = guard(&IN_HOOK)?;

        Self::unguarded(sockfd)
    }
```

注释：

- 关键静态缺陷 1（悬垂指针）：`storage` 是 `try_ip` 的局部 `MaybeUninit<sockaddr_storage>`，函数返回的是指向该栈局部变量的 `*const sockaddr`。返回后栈帧失效，`try_interface` 调用与后续 `Self::raw()(sockfd, binded, bind_addrlen)` 解引用这个指针，属于未定义行为；实际值可能被后续调用覆盖。这里不存在把 `storage` 拷贝到调用者缓冲区的步骤。
- 关键静态缺陷 2（布局假设）：代码把 `&SocketAddr`（Rust 枚举）的字节直接 `copy_nonoverlapping` 到 `sockaddr_storage`，长度取 `sockaddr_in`/`sockaddr_in6` 的大小。Rust 标准库没有承诺 `SocketAddr` 的内存布局与 Linux C `sockaddr_in`/`sockaddr_in6` 相同（`SocketAddr` 是枚举，包含判别字段与 `SocketAddrV4/V6` 结构）；若布局不一致，内核看到的 `sa_family` 与地址字段会错位。即便布局在某个版本碰巧兼容，也缺少 `#[repr(C)]` 转换或 `SocketAddr` 到 libc 结构的显式字段填充。
- `try_ip` 返回的 `len` 是 `sizeof(sockaddr_in)` 或 `sockaddr_in6`，而不是实际初始化字节数；端口设 0，地址为指定 IP。未初始化存储中超出复制范围的部分没有被清零，可能把栈残留作为 padding/scope id 传给内核。这同样属于未定义/信息泄漏面，设计上没有保证。
- `Bind::guarded(sockfd)` 供 `connect` 调用：获取的是 **bind 模块自己的** `IN_HOOK`，失败时 `?` 返回 `None`；成功时调用 `unguarded`。`connect.rs` 的 `IN_HOOK` 是另一个独立 `thread_local!` 静态项，因此 `_connect` 持有自己的 guard 不会阻止 `Bind::guarded` 取得 bind 模块的 guard。`Bind::guarded` 拿到 guard 后按 `unguarded` 的规则执行：`IP` 有值时构造源地址、设接口并调用原始 `bind`，否则返回 `None`。

## 3. connect 钩子：两个独立 guard 与预绑定

原文摘录，`hooks/connect.rs:29-49`：

```rust
    fn _connect(sockfd: i32, addr: *const sockaddr, addrlen: socklen_t) -> i32 {
        let _guard = match guard(&IN_HOOK) {
            None => {
                debug_log!("connect() already inside hook, calling raw");
                return unsafe { Self::raw()(sockfd, addr, addrlen) };
            }
            Some(g) => g,
        };

        debug_log!("connect() called");

        let sa = unsafe { &*(addr as *const sockaddr_in) };
        if sa.sin_family as c_int != AF_INET && sa.sin_family as c_int != AF_INET6 {
            debug_log!("not an AF_INET-type socket, calling raw");
            return unsafe { Self::raw()(sockfd, addr, addrlen) };
        }

        Bind::guarded(sockfd);

        unsafe { Self::raw()(sockfd, addr, addrlen) }
    }
```

注释：

- 读取 `addr` 时先强转为 `*const sockaddr_in` 并解引用 `sin_family`，没有检查 `addr` 是否为空、`addrlen` 是否至少覆盖 family 字段。对合法 `AF_UNIX` 等非 `AF_INET` 类型，仍先按 `sockaddr_in` 读第一个 16 位字段（Linux 上通常与 `sa_family` 偏移相同），但随后回退原始 `connect`。
- 第 46 行在 `_connect` 持有 `connect.rs::IN_HOOK` 的情况下调用 `Bind::guarded`。`Bind::guarded`（`bind.rs:150-154`）的 `guard(&IN_HOOK)` 中 `IN_HOOK` 解析为 `bind.rs:27` 的静态项，不是 `connect.rs:17` 的静态项；因此这次 guard 可以成功取得，静态上会进入 `Bind::unguarded`，并不存在“嵌套 guard 使预绑定空转”。进入 `unguarded` 后：`IP` 有值时构造源地址、设置设备并调用原始 `bind`，返回值包装为 `Some`；`IP` 无值时返回 `None`。`Bind::guarded` 的返回值在第 46 行被丢弃，随后原始 `connect` 总是执行。
- 这两个 `thread_local!` 静态项彼此独立，意味着 `connect` 钩子内部对原始 `connect` 的调用受 `connect.rs` guard 保护；它调用 `Bind::guarded` 时又受 `bind.rs` guard 保护，原始 `bind` 在同一线程若内部回调导出的 `bind`/`connect` 符号，会分别按各自标志回退原始函数。源码没有一个跨 `bind`/`connect` 的统一重入计数。
- 预绑定若执行，`unguarded` 调用的 `try_ip` 走前述悬垂指针与布局问题，`try_interface` 的 `SO_BINDTODEVICE` 失败只记日志；这些都发生在原始 `connect` 之前。对客户端 socket，原始 `bind(sockfd, 配置IP:0)` 成功可固定源地址/设备，失败时返回值被第 46 行丢弃，随后仍尝试原始 `connect`，因此失败不会由钩子向调用方呈现。
- 从检测角度，配置环境变量后 `connect` 路径比无变量时多出一次由钩子内部发起的原始 `bind`（固定源 IP、端口 0）和可能的 `setsockopt(SO_BINDTODEVICE)`，然后才执行原始 `connect`；无 IP 值时不预绑定。应用显式调用 `bind` 的路径同样被改写。以上都是对该提交的静态控制流结论，未运行验证。

## 4. 环境变量加载与触发条件

`env.rs:8-16` 定义接口变量 `XTAP_IFACE`、`XTAP_INTERFACE` 与 IP 变量 `XTAP_IP`、`BIND_IP`、`BIND_SRC`、`XTAP_ADDR`、`XTAP_BIND`、`XTAP_BIND_ADDR`（6 个）。`bind.rs:23-24` 用 `LazyLock` 首次访问时读取：`INTERFACE = env::parse_interface_envs()`，`IP = env::parse(&INTERFACE)`。`LazyLock` 结果在整个进程生命周期缓存，进程运行中再改环境变量不会重新解析。`LD_PRELOAD` 预加载使所有动态链接调用 `bind` 的进程都进入钩子，但无相关环境变量时是直接 raw 调用。

配套：[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)。

---
出处：xtap（上游仓库路径 `上游原文/xtap`，项目 README 标题 `xtap`），提交、地址与许可凭证见 [上游原文/README.md](../上游原文/README.md)；`Cargo.toml` 声明 `MIT OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception`，本库按 MIT 选项归档（[LICENSE-MIT](../上游原文/xtap/LICENSE-MIT)）；取得日期 2026-12-20。本文为静态补写注释，未编译或运行。
