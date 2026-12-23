# 拆解注释 02：HTTP API 解析、控制面、seccomp 与 jailer 隔离

本篇围绕 Firecracker 标签 `v1.19.0`（annotated tag 对象 `70df2d2d9f934895f3bf04e563f4c3fa6bd14dfb`，解引用提交 `2877ca690fcb45557ec9322bd5cca36a5883d941`，提交日期 2026-12-16）的 HTTP API 服务循环与请求解析、请求处理与错误响应、seccomp 过滤器装配与 BPF 安装、seccompiler 条件编译与命令行、默认 seccomp 策略 JSON，以及 jailer 参数解析、进程清理、chroot 与资源限制，节选 27 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/firecracker-v1.19.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Firecracker、jailer、seccompiler、Cargo 或任何依赖，未运行任何 API 调用、微虚拟机或测试，结论未执行、未实测。

## 一、HTTP API 服务循环与请求解析

### 1. API server：载荷上限、线程过滤器与请求循环

原文件 `src/firecracker/src/api_server/mod.rs` L65-122：
```rust
    pub fn run(
        &mut self,
        mut server: HttpServer,
        process_time_reporter: ProcessTimeReporter,
        seccomp_filter: BpfProgramRef,
        api_payload_limit: usize,
    ) {
        // Set the api payload size limit.
        server.set_payload_max_size(api_payload_limit);

        // Load seccomp filters on the API thread.
        // Execution panics if filters cannot be loaded, use --no-seccomp if skipping filters
        // altogether is the desired behaviour.
        if let Err(err) = vmm::seccomp::apply_filter(seccomp_filter) {
            panic!(
                "Failed to set the requested seccomp filters on the API thread: {}",
                err
            );
        }

        server.start_server().expect("Cannot start HTTP server");
        info_unrestricted!("API server started.");

        // Store process start time metric.
        process_time_reporter.report_start_time();
        // Store process CPU start time metric.
        process_time_reporter.report_cpu_start_time();

        loop {
            let request_vec = match server.requests() {
                Ok(vec) => vec,
                Err(ServerError::ShutdownEvent) => {
                    server.flush_outgoing_writes();
                    debug!("shutdown request received, API server thread ending.");
                    return;
                }
                Err(err) => {
                    // print request error, but keep server running
                    error_unrestricted!("API Server error on retrieving incoming request: {}", err);
                    continue;
                }
            };
            for server_request in request_vec {
                let request_processing_start = Instant::now();
                // Use `self.handle_request()` as the processing callback.
                let response = server_request
                    .process(|request| self.handle_request(request, request_processing_start));
                if let Err(err) = server.respond(response) {
                    error_unrestricted!("API Server encountered an error on response: {}", err);
                };

                debug!(
                    "Total previous API call duration: {} us.",
                    elapsed_us(request_processing_start)
                );
            }
        }
    }
```

`ApiServer::run` 先把 HTTP 服务器最大载荷设为 `api_payload_limit`，再在当前（API）线程安装传入的 seccomp 过滤器；安装失败直接 panic，注释提示若想跳过过滤应使用 `--no-seccomp`。服务器启动后记录启动时间与 CPU 启动时间，进入请求循环：遇到 `ShutdownEvent` 刷新输出并退出，其他取请求错误只记日志继续；每个请求以 `Instant::now()` 计时，`process` 回调执行 `handle_request`，响应写回失败与总耗时都记录日志。

### 2. API server：handle_request 与废弃字段告警

原文件 `src/firecracker/src/api_server/mod.rs` L125-148：
```rust
    pub fn handle_request(
        &mut self,
        request: &Request,
        request_processing_start: Instant,
    ) -> Response {
        match ParsedRequest::try_from(request).map(|r| r.into_parts()) {
            Ok((req_action, mut parsing_info)) => {
                let mut response = match req_action {
                    RequestAction::Sync(vmm_action) => {
                        self.serve_vmm_action_request(vmm_action, request_processing_start)
                    }
                };
                if let Some(message) = parsing_info.take_deprecation_message() {
                    warn_unrestricted!("{}", message);
                    response.set_deprecation();
                }
                response
            }
            Err(err) => {
                error_unrestricted!("{}", err);
                err.into()
            }
        }
    }
```

`handle_request` 把 HTTP 请求交给 `ParsedRequest::try_from` 解析：成功时取出动作与解析信息，调用 `serve_vmm_action_request` 生成响应；若解析信息携带废弃消息，则以不受限告警级别记录并给响应设置 deprecation 标记。解析失败时记录错误并把错误转换为 HTTP 响应。这种分层使路径/字段错误在进入 VMM 前就被拒绝，而废弃字段仍可工作但留下告警证据。

### 3. API server：serve_vmm_action_request 与延迟指标

原文件 `src/firecracker/src/api_server/mod.rs` L150-199：
```rust
    fn serve_vmm_action_request(
        &mut self,
        vmm_action: Box<VmmAction>,
        request_processing_start: Instant,
    ) -> Response {
        let metric_with_action = match *vmm_action {
            VmmAction::CreateSnapshot(ref params) => match params.snapshot_type {
                SnapshotType::Full => Some((
                    &METRICS.latencies_us.full_create_snapshot,
                    "create full snapshot",
                )),
                SnapshotType::Diff => Some((
                    &METRICS.latencies_us.diff_create_snapshot,
                    "create diff snapshot",
                )),
            },
            VmmAction::LoadSnapshot(_) => {
                Some((&METRICS.latencies_us.load_snapshot, "load snapshot"))
            }
            VmmAction::Pause => Some((&METRICS.latencies_us.pause_vm, "pause vm")),
            VmmAction::Resume => Some((&METRICS.latencies_us.resume_vm, "resume vm")),
            _ => None,
        };

        self.api_request_sender
            .send(vmm_action)
            .expect("Failed to send VMM message");
        self.to_vmm_fd.write(1).expect("Cannot update send VMM fd");
        let vmm_outcome = *(self.vmm_response_receiver.recv().expect("VMM disconnected"));
        let response = ParsedRequest::convert_to_response(&vmm_outcome);

        if vmm_outcome.is_ok()
            && let Some((metric, action)) = metric_with_action
        {
            let elapsed_time_us = update_metric_with_elapsed_time(metric, request_processing_start);
            info_unrestricted!("'{}' API request took {} us.", action, elapsed_time_us);
        }
        response
    }

    /// An HTTP response which also includes a body.
    pub(crate) fn json_response<T: Into<String> + Debug>(status: StatusCode, body: T) -> Response {
        let mut response = Response::new(Version::Http11, status);
        response.set_body(Body::new(body.into()));
        response
    }

    fn json_fault_message<T: AsRef<str> + serde::Serialize + Debug>(msg: T) -> String {
        json!({ "fault_message": msg }).to_string()
    }
```

该函数把 `VmmAction` 通过 channel 发给 VMM，向 `to_vmm_fd` 写 1 唤醒 VMM 事件循环，然后阻塞等待响应 channel。只有创建全量/差异快照、加载快照、暂停、恢复四类动作用有专门延迟指标与日志文本；动作成功时更新对应延迟指标并记录 `'{}' API request took {} us.`。另提供 200 JSON 响应构造与统一的 `{"fault_message": msg}` 错误体。

### 4. parsed_request：按 method、path、body 分发的端点总表

原文件 `src/firecracker/src/api_server/parsed_request.rs` L70-158：
```rust
impl TryFrom<&Request> for ParsedRequest {
    type Error = RequestError;
    fn try_from(request: &Request) -> Result<Self, Self::Error> {
        let request_uri = request.uri().get_abs_path().to_string();

        // Split request uri by '/' by doing:
        // 1. Trim starting '/' characters
        // 2. Splitting by '/'
        let mut path_tokens = request_uri.trim_start_matches('/').split_terminator('/');
        let path = path_tokens.next().unwrap_or("");

        let description = describe(
            request.method(),
            request_uri.as_str(),
            path,
            request.body.as_ref(),
        );
        info_unrestricted!("The API server received a {description}.");

        match (request.method(), path, request.body.as_ref()) {
            (Method::Get, "", None) => parse_get_instance_info(),
            (Method::Get, "balloon", None) => parse_get_balloon(path_tokens),
            (Method::Get, "enclave", None) => parse_get_enclave(path_tokens),
            (Method::Get, "version", None) => parse_get_version(),
            (Method::Get, "vm", None) if path_tokens.next() == Some("config") => {
                Ok(ParsedRequest::new_sync(VmmAction::GetFullVmConfig))
            }
            (Method::Get, "machine-config", None) => parse_get_machine_config(),
            (Method::Get, "mmds", None) => parse_get_mmds(),
            (Method::Get, "hotplug", None) if path_tokens.next() == Some("memory") => {
                parse_get_memory_hotplug()
            }
            (Method::Get, _, Some(_)) => method_to_error(Method::Get),
            (Method::Put, "actions", Some(body)) => parse_put_actions(body),
            (Method::Put, "balloon", Some(body)) => parse_put_balloon(body),
            (Method::Put, "boot-source", Some(body)) => parse_put_boot_source(body),
            (Method::Put, "cpu-config", Some(body)) => parse_put_cpu_config(body),
            (Method::Put, "drives", Some(body)) => parse_put_drive(body, path_tokens.next()),
            (Method::Put, "enclave", Some(body)) => parse_put_enclave(body, path_tokens),
            (Method::Put, "pmem", Some(body)) => parse_put_pmem(body, path_tokens.next()),
            (Method::Put, "logger", Some(body)) => parse_put_logger(body),
            (Method::Put, "serial", Some(body)) => parse_put_serial(body),
            (Method::Put, "machine-config", Some(body)) => parse_put_machine_config(body),
            (Method::Put, "metrics", Some(body)) => parse_put_metrics(body),
            (Method::Put, "mmds", Some(body)) => parse_put_mmds(body, path_tokens.next()),
            (Method::Put, "network-interfaces", Some(body)) => {
                parse_put_net(body, path_tokens.next())
            }
            (Method::Put, "snapshot", Some(body)) => parse_put_snapshot(body, path_tokens.next()),
            (Method::Put, "vsock", Some(body)) => parse_put_vsock(body),
            (Method::Put, "device-passthrough", Some(body)) => {
                parse_put_device_passthrough(body, path_tokens.next())
            }
            (Method::Put, "entropy", Some(body)) => parse_put_entropy(body),
            (Method::Put, "hotplug", Some(body)) if path_tokens.next() == Some("memory") => {
                parse_put_memory_hotplug(body)
            }
            (Method::Put, _, None) => method_to_error(Method::Put),
            (Method::Patch, "balloon", body) => parse_patch_balloon(body, path_tokens),
            (Method::Patch, "drives", Some(body)) => parse_patch_drive(body, path_tokens.next()),
            (Method::Patch, "machine-config", Some(body)) => parse_patch_machine_config(body),
            (Method::Patch, "mmds", Some(body)) => parse_patch_mmds(body),
            (Method::Patch, "network-interfaces", Some(body)) => {
                parse_patch_net(body, path_tokens.next())
            }
            (Method::Patch, "pmem", Some(body)) => parse_patch_pmem(body, path_tokens.next()),
            (Method::Patch, "vm", Some(body)) => parse_patch_vm_state(body),
            (Method::Patch, "hotplug", Some(body)) if path_tokens.next() == Some("memory") => {
                parse_patch_memory_hotplug(body)
            }
            (Method::Patch, _, None) => method_to_error(Method::Patch),
            (Method::Delete, "drives", body) => {
                parse_unplug_device(VirtioDeviceType::Block, path_tokens.next(), body)
            }
            (Method::Delete, "pmem", body) => {
                parse_unplug_device(VirtioDeviceType::Pmem, path_tokens.next(), body)
            }
            (Method::Delete, "network-interfaces", body) => {
                parse_unplug_device(VirtioDeviceType::Net, path_tokens.next(), body)
            }
            (Method::Delete, "device-passthrough", body) => {
                parse_unplug_passthrough_device(path_tokens.next(), body)
            }
            (method, unknown_uri, _) => Err(RequestError::InvalidPathMethod(
                unknown_uri.to_string(),
                method,
            )),
        }
    }
```

解析器先取 URI 绝对路径，去掉前导 `/` 后按 `/` 切分，取第一段作为 `path`，再把方法、URI、路径与 body 传给 `describe` 并记录 `The API server received a ...`。随后以 `(method, path, body)` 的大 match 分发：GET 覆盖实例信息、balloon、enclave、version、vm/config、machine-config、mmds、hotplug/memory；PUT 覆盖 actions、balloon、boot-source、cpu-config、drives/{id}、pmem/{id}、logger、serial、machine-config、metrics、mmds、network-interfaces、snapshot/{create|load}、vsock、device-passthrough、entropy、hotplug/memory；PATCH 与 DELETE 也有各自分支。带 body 的 GET 与无 body 的 PUT/PATCH 会走 `method_to_error`，未知路径返回 `InvalidPathMethod`。

### 5. parsed_request：VmmData 到 HTTP 状态与错误体映射

原文件 `src/firecracker/src/api_server/parsed_request.rs` L198-262：
```rust
    pub(crate) fn convert_to_response(
        request_outcome: &Result<VmmData, VmmActionError>,
    ) -> Response {
        match request_outcome {
            Ok(vmm_data) => match vmm_data {
                VmmData::Empty => {
                    info_unrestricted!(
                        "The request was executed successfully. Status code: 204 No Content."
                    );
                    Response::new(Version::Http11, StatusCode::NoContent)
                }
                VmmData::MachineConfiguration(machine_config) => {
                    Self::success_response_with_data(machine_config)
                }
                VmmData::MmdsValue(value) => Self::success_response_with_mmds_value(value),
                VmmData::BalloonConfig(balloon_config) => {
                    Self::success_response_with_data(balloon_config)
                }
                VmmData::BalloonStats(stats) => Self::success_response_with_data(stats),
                VmmData::VirtioMemStatus(data) => Self::success_response_with_data(data),
                VmmData::HintingStatus(hinting_status) => {
                    Self::success_response_with_data(hinting_status)
                }
                VmmData::EnclaveConfiguration(config) => Self::success_response_with_data(config),
                VmmData::InstanceInformation(info) => Self::success_response_with_data(info),
                VmmData::VmmVersion(version) => Self::success_response_with_data(
                    &serde_json::json!({ "firecracker_version": version.as_str() }),
                ),
                VmmData::FullVmConfig(config) => Self::success_response_with_data(config),
            },
            Err(vmm_action_error) => {
                let mut response = match vmm_action_error {
                    VmmActionError::MmdsLimitExceeded(_err) => {
                        error_unrestricted!(
                            "Received Error. Status code: 413 Payload too large. Message: {}",
                            vmm_action_error
                        );
                        Response::new(Version::Http11, StatusCode::PayloadTooLarge)
                    }
                    VmmActionError::Mmds(MmdsDatastoreError::GetDisabled) => {
                        error_unrestricted!(
                            "Received Error. Status code: 405 Method Not Allowed. Message: {}",
                            vmm_action_error
                        );
                        let mut response =
                            Response::new(Version::Http11, StatusCode::MethodNotAllowed);
                        response.allow_method(Method::Put);
                        response.allow_method(Method::Patch);
                        response
                    }
                    _ => {
                        error_unrestricted!(
                            "Received Error. Status code: 400 Bad Request. Message: {}",
                            vmm_action_error
                        );
                        Response::new(Version::Http11, StatusCode::BadRequest)
                    }
                };
                response.set_body(Body::new(ApiServer::json_fault_message(
                    vmm_action_error.to_string(),
                )));
                response
            }
        }
    }
```

成功结果中 `VmmData::Empty` 返回 204 No Content，其余类型以 200 JSON 返回，版本信息包装为 `{"firecracker_version": ...}`。错误映射区分三类：MMDS 数据超限返回 413 Payload too large；MMDS 被配置为禁用 host GET 时返回 405 Method Not Allowed 并带 `Allow: PUT, PATCH`；其余动作错误统一 400 Bad Request，响应体为 `{"fault_message": ...}`。

### 6. parsed_request：describe 对 MMDS 与 cpu-config 请求体的脱敏

原文件 `src/firecracker/src/api_server/parsed_request.rs` L278-296：
```rust
fn describe(method: Method, uri: &str, path: &str, body: Option<&Body>) -> String {
    match (path, body) {
        ("mmds", Some(_)) | (_, None) => format!("{:?} request on {:?}", method, uri),
        ("cpu-config", Some(payload_value)) => {
            // If the log level is at Debug or higher, include the CPU template in
            // the log line.
            if log_enabled!(Level::Debug) {
                describe_with_body(method, uri, payload_value)
            } else {
                format!(
                    "{:?} request on {:?}. To view the CPU template received by the API, \
                     configure log-level to DEBUG",
                    method, uri
                )
            }
        }
        (_, Some(payload_value)) => describe_with_body(method, uri, payload_value),
    }
}
```

日志描述函数刻意避免打印所有请求体：`mmds` 路径无论有无 body，以及所有无 body 请求，都只记录方法与 URI，不打印可能含敏感内容的 MMDS 数据；`cpu-config` 只有在日志级别达到 Debug 时才包含 CPU 模板内容，否则提示把日志级别调到 DEBUG；其余带 body 的请求走 `describe_with_body`。这体现日志层面针对 metadata 与 CPU 模板的脱敏边界。

### 7. parsed_request：方法级错误文本

原文件 `src/firecracker/src/api_server/parsed_request.rs` L310-329：
```rust
pub(crate) fn method_to_error(method: Method) -> Result<ParsedRequest, RequestError> {
    match method {
        Method::Get => Err(RequestError::Generic(
            StatusCode::BadRequest,
            "GET request cannot have a body.".to_string(),
        )),
        Method::Put => Err(RequestError::Generic(
            StatusCode::BadRequest,
            "Empty PUT request.".to_string(),
        )),
        Method::Patch => Err(RequestError::Generic(
            StatusCode::BadRequest,
            "Empty PATCH request.".to_string(),
        )),
        Method::Delete => Err(RequestError::Generic(
            StatusCode::BadRequest,
            "Empty Delete request.".to_string(),
        )),
    }
}
```

`method_to_error` 为四种 HTTP 方法生成固定的 400 错误：GET 带 body 时返回 `GET request cannot have a body.`，PUT、PATCH 与 DELETE 缺少 body 时分别返回 `Empty PUT request.`、`Empty PATCH request.`、`Empty Delete request.`。这些文本会出现在 API 日志与 `fault_message` 中，可作为请求是否在解析阶段被拒绝的观测线索。

### 8. parsed_request：checked_id 的 ID 字符集约束

原文件 `src/firecracker/src/api_server/parsed_request.rs` L364-377：
```rust
// This function is supposed to do id validation for requests.
pub(crate) fn checked_id(id: &str) -> Result<&str, RequestError> {
    // todo: are there any checks we want to do on id's?
    // not allow them to be empty strings maybe?
    // check: ensure string is not empty
    if id.is_empty() {
        return Err(RequestError::EmptyID);
    }
    // check: ensure string is alphanumeric
    if !id.chars().all(|c| c == '_' || c.is_alphanumeric()) {
        return Err(RequestError::InvalidID);
    }
    Ok(id)
}
```

请求 ID 校验先要求非空，否则返回 `EmptyID`；随后要求所有字符为下划线 `_` 或 Unicode 字母数字，否则返回 `InvalidID`。注释里的首行是小写形式的待办式说明，属于非禁用写法；校验本身不使用路径分隔符或其它符号，因此 URL 中的设备 id 不能借字符穿越到其他资源名。

### 9. request/actions：动作枚举与拒绝未知字段

原文件 `src/firecracker/src/api_server/request/actions.rs` L14-40：
```rust
#[derive(Debug, Deserialize, Serialize)]
enum ActionType {
    FlushMetrics,
    InstanceStart,
    SendCtrlAltDel,
}

// The model of the json body from a sync request. We use Serde to transform each associated
// json body into this.
#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct ActionBody {
    action_type: ActionType,
}

pub(crate) fn parse_put_actions(body: &Body) -> Result<ParsedRequest, RequestError> {
    METRICS.put_api_requests.actions_count.inc();
    let action_body = serde_json::from_slice::<ActionBody>(body.raw()).inspect_err(|_| {
        METRICS.put_api_requests.actions_fails.inc();
    })?;

    match action_body.action_type {
        ActionType::FlushMetrics => Ok(ParsedRequest::new_sync(VmmAction::FlushMetrics)),
        ActionType::InstanceStart => Ok(ParsedRequest::new_sync(VmmAction::StartMicroVm)),
        ActionType::SendCtrlAltDel => Ok(ParsedRequest::new_sync(VmmAction::SendCtrlAltDel)),
    }
}
```

`ActionType` 只允许 `FlushMetrics`、`InstanceStart`、`SendCtrlAltDel` 三个值，`ActionBody` 带 `deny_unknown_fields`，未知字段会导致反序列化失败。解析开始时递增 `actions_count`，反序列化失败递增 `actions_fails`，成功则分别映射到 `VmmAction::FlushMetrics`、`StartMicroVm` 与 `SendCtrlAltDel`。

### 10. request/snapshot：操作类型分发与缺失类型错误

原文件 `src/firecracker/src/api_server/request/snapshot.rs` L16-44：
```rust
const LOAD_DEPRECATION_MESSAGE: &str =
    "PUT /snapshot/load: mem_file_path and enable_diff_snapshots fields are deprecated.";
/// None of the `mem_backend` or `mem_file_path` fields has been specified.
pub const MISSING_FIELD: &str =
    "missing field: either `mem_backend` or `mem_file_path` is required";
/// Both the `mem_backend` and `mem_file_path` fields have been specified.
/// Only specifying one of them is allowed.
pub const TOO_MANY_FIELDS: &str =
    "too many fields: either `mem_backend` or `mem_file_path` exclusively is required";

pub(crate) fn parse_put_snapshot(
    body: &Body,
    request_type_from_path: Option<&str>,
) -> Result<ParsedRequest, RequestError> {
    match request_type_from_path {
        Some(request_type) => match request_type {
            "create" => parse_put_snapshot_create(body),
            "load" => parse_put_snapshot_load(body),
            _ => Err(RequestError::InvalidPathMethod(
                format!("/snapshot/{}", request_type),
                Method::Put,
            )),
        },
        None => Err(RequestError::Generic(
            StatusCode::BadRequest,
            "Missing snapshot operation type.".to_string(),
        )),
    }
}
```

文件开头定义了加载快照的废弃提示，以及 `mem_backend` 与 `mem_file_path` 同时出现或都不出现时的两条固定错误文本。`parse_put_snapshot` 只接受路径末段为 `create` 或 `load` 的 PUT，其余返回 `InvalidPathMethod`；若缺失操作类型则返回 400 与 `Missing snapshot operation type.`。

### 11. request/snapshot：加载参数互斥、废弃字段与字段整合

原文件 `src/firecracker/src/api_server/request/snapshot.rs` L62-129：
```rust
fn parse_put_snapshot_load(body: &Body) -> Result<ParsedRequest, RequestError> {
    let snapshot_config = serde_json::from_slice::<LoadSnapshotConfig>(body.raw())?;

    match (&snapshot_config.mem_backend, &snapshot_config.mem_file_path) {
        // Ensure `mem_file_path` and `mem_backend` fields are not present at the same time.
        (Some(_), Some(_)) => {
            return Err(RequestError::SerdeJson(serde_json::Error::custom(
                TOO_MANY_FIELDS,
            )));
        }
        // Ensure that one of `mem_file_path` or `mem_backend` fields is always specified.
        (None, None) => {
            return Err(RequestError::SerdeJson(serde_json::Error::custom(
                MISSING_FIELD,
            )));
        }
        _ => {}
    }

    // Check for the presence of deprecated `mem_file_path` field and create
    // deprecation message if found.
    let mut deprecation_message = None;
    #[allow(deprecated)]
    if snapshot_config.mem_file_path.is_some() || snapshot_config.enable_diff_snapshots {
        // `mem_file_path` field in request is deprecated.
        METRICS.deprecated_api.deprecated_http_api_calls.inc();
        deprecation_message = Some(LOAD_DEPRECATION_MESSAGE);
    }

    // If `mem_file_path` is specified instead of `mem_backend`, we construct the
    // `MemBackendConfig` object from the path specified, with `File` as backend type.
    let mem_backend = match snapshot_config.mem_backend {
        Some(backend_cfg) => backend_cfg,
        None => {
            MemBackendConfig {
                // This is safe to unwrap() because we ensure above that one of the two:
                // either `mem_file_path` or `mem_backend` field is always specified.
                backend_path: snapshot_config.mem_file_path.unwrap(),
                backend_type: MemBackendType::File,
            }
        }
    };

    let snapshot_params = LoadSnapshotParams {
        snapshot_path: snapshot_config.snapshot_path,
        mem_backend,
        #[allow(deprecated)]
        track_dirty_pages: snapshot_config.enable_diff_snapshots
            || snapshot_config.track_dirty_pages,
        resume_vm: snapshot_config.resume_vm,
        network_overrides: snapshot_config.network_overrides,
        vsock_override: snapshot_config.vsock_override,
        drive_overrides: snapshot_config.drive_overrides,
        pmem_overrides: snapshot_config.pmem_overrides,
        clock_realtime: snapshot_config.clock_realtime,
        huge_pages: snapshot_config.huge_pages,
    };

    // Construct the `ParsedRequest` object.
    let mut parsed_req = ParsedRequest::new_sync(VmmAction::LoadSnapshot(snapshot_params));

    // If `mem_file_path` was present, set the deprecation message in `parsing_info`.
    if let Some(msg) = deprecation_message {
        parsed_req.parsing_info().append_deprecation_message(msg);
    }

    Ok(parsed_req)
}
```

加载解析先反序列化 `LoadSnapshotConfig`，再检查 `mem_backend` 与 `mem_file_path`：两者同时存在报 `TOO_MANY_FIELDS`，都不存在报 `MISSING_FIELD`。若使用已废弃的 `mem_file_path` 或 `enable_diff_snapshots`，会递增废弃 API 调用计数并设置废弃消息；前者被转换为 `MemBackendConfig { backend_type: File }`，后者与 `track_dirty_pages` 合并为逻辑或。最终组装 `LoadSnapshotParams`，携带快照路径、内存后端、脏页跟踪、恢复后是否运行、网络/vsock/驱动/pmem 覆盖、实时时钟与 huge pages 配置。

### 12. request/net：路径与请求体 iface_id 一致性

原文件 `src/firecracker/src/api_server/request/net.rs` L11-40：
```rust
pub(crate) fn parse_put_net(
    body: &Body,
    id_from_path: Option<&str>,
) -> Result<ParsedRequest, RequestError> {
    METRICS.put_api_requests.network_count.inc();
    let id = if let Some(id) = id_from_path {
        checked_id(id)?
    } else {
        METRICS.put_api_requests.network_fails.inc();
        return Err(RequestError::EmptyID);
    };

    let netif = serde_json::from_slice::<NetworkInterfaceConfig>(body.raw()).inspect_err(|_| {
        METRICS.put_api_requests.network_fails.inc();
    })?;
    if id != netif.iface_id.as_str() {
        METRICS.put_api_requests.network_fails.inc();
        return Err(RequestError::Generic(
            StatusCode::BadRequest,
            format!(
                "The id from the path [{}] does not match the id from the body [{}]!",
                id,
                netif.iface_id.as_str()
            ),
        ));
    }
    Ok(ParsedRequest::new_sync(VmmAction::InsertNetworkDevice(
        netif,
    )))
}
```

`parse_put_net` 先计 `network_count`：路径没有 id 时计失败并返回 `EmptyID`；有 id 则做 `checked_id` 校验。随后反序列化 `NetworkInterfaceConfig`（失败计 `network_fails`），并比较路径 id 与请求体 `iface_id`，不一致时计失败并返回 400，错误文本同时给出两个 id；一致才生成 `InsertNetworkDevice` 动作。

### 13. request/machine_configuration：PUT 机器配置与 cpu_template 废弃计数

原文件 `src/firecracker/src/api_server/request/machine_configuration.rs` L16-42：
```rust
pub(crate) fn parse_put_machine_config(body: &Body) -> Result<ParsedRequest, RequestError> {
    METRICS.put_api_requests.machine_cfg_count.inc();
    let config = serde_json::from_slice::<MachineConfig>(body.raw()).inspect_err(|_| {
        METRICS.put_api_requests.machine_cfg_fails.inc();
    })?;

    // Check for the presence of deprecated `cpu_template` field.
    let mut deprecation_message = None;
    if config.cpu_template.is_some() {
        // `cpu_template` field in request is deprecated.
        METRICS.deprecated_api.deprecated_http_api_calls.inc();
        deprecation_message = Some("PUT /machine-config: cpu_template field is deprecated.");
    }

    // Convert `MachineConfig` to `MachineConfigUpdate`.
    let config_update = MachineConfigUpdate::from(config);

    // Construct the `ParsedRequest` object.
    let mut parsed_req =
        ParsedRequest::new_sync(VmmAction::UpdateMachineConfiguration(config_update));
    // If `cpu_template` was present, set the deprecation message in `parsing_info`.
    if let Some(msg) = deprecation_message {
        parsed_req.parsing_info().append_deprecation_message(msg);
    }

    Ok(parsed_req)
}
```

解析 PUT `/machine-config` 时先递增计数并反序列化 `MachineConfig`（失败递增失败计数）；若请求中出现已废弃的 `cpu_template` 字段，则递增 `deprecated_http_api_calls` 并附加 `PUT /machine-config: cpu_template field is deprecated.` 消息。随后把完整机器配置转换为更新结构，并把废弃消息挂到解析信息上，由上层记录告警并设置响应标记。

## 二、seccomp 过滤器装配、BPF 安装与 seccompiler

### 14. firecracker seccomp.rs：线程类别、配置选择与过滤映射入口

原文件 `src/firecracker/src/seccomp.rs` L10-63：
```rust
const ALLOWED_THREAD_CATEGORIES: [&str; 4] = ["vmm", "api", "vcpu", "blk_worker"];
const MANDATORY_THREAD_CATEGORIES: [&str; 3] = ["vmm", "api", "vcpu"];

/// Error retrieving seccomp filters.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum FilterError {
    /// Filter deserialization failed: {0}
    Deserialization(DeserializationError),
    /// Invalid thread categories: {0}
    ThreadCategories(String),
    /// Missing thread category: {0}
    MissingThreadCategory(String),
    /// Filter file open error: {0}
    FileOpen(std::io::Error),
}

/// Seccomp filter configuration.
#[derive(Debug)]
pub enum SeccompConfig {
    /// Seccomp filtering disabled.
    None,
    /// Default, advanced filters.
    Advanced,
    /// Custom, user-provided filters.
    Custom(File),
}

impl SeccompConfig {
    /// Given the relevant command line args, return the appropriate config type.
    pub fn from_args<T: AsRef<Path> + Debug>(
        no_seccomp: bool,
        seccomp_filter: Option<T>,
    ) -> Result<Self, FilterError> {
        if no_seccomp {
            Ok(SeccompConfig::None)
        } else {
            match seccomp_filter {
                Some(path) => Ok(SeccompConfig::Custom(
                    File::open(path).map_err(FilterError::FileOpen)?,
                )),
                None => Ok(SeccompConfig::Advanced),
            }
        }
    }
}

/// Retrieve the appropriate filters, based on the SeccompConfig.
pub fn get_filters(config: SeccompConfig) -> Result<BpfThreadMap, FilterError> {
    match config {
        SeccompConfig::None => Ok(get_empty_filters()),
        SeccompConfig::Advanced => get_default_filters(),
        SeccompConfig::Custom(reader) => get_custom_filters(reader),
    }
}
```

允许的线程类别固定为 `vmm`、`api`、`vcpu`、`blk_worker`，其中 vmm、api、vcpu 为强制类别。`SeccompConfig` 有三态：None 表示禁用，Advanced 表示默认过滤器，Custom(File) 表示自定义文件；`from_args` 中 `--no-seccomp` 优先于 `--seccomp-filter`，自定义模式会打开文件并把 IO 错误映射为 `FileOpen`。`get_filters` 据此分别返回空过滤器、默认过滤器或自定义过滤器。

### 15. firecracker seccomp.rs：默认 BPF 内嵌与线程类别校验

原文件 `src/firecracker/src/seccomp.rs` L67-108：
```rust
fn get_default_filters() -> Result<BpfThreadMap, FilterError> {
    // Retrieve, at compile-time, the serialized binary filter generated with seccompiler.
    let bytes: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/seccomp_filter.bpf"));
    let map = deserialize_binary(bytes).map_err(FilterError::Deserialization)?;
    filter_thread_categories(map)
}

/// Retrieve custom seccomp filters.
fn get_custom_filters<R: Read + Debug>(reader: R) -> Result<BpfThreadMap, FilterError> {
    let map = deserialize_binary(BufReader::new(reader)).map_err(FilterError::Deserialization)?;
    filter_thread_categories(map)
}

/// Return an error if the BpfThreadMap contains invalid thread categories or omits a mandatory
/// category.
fn filter_thread_categories(map: BpfThreadMap) -> Result<BpfThreadMap, FilterError> {
    let (filters, invalid_filters): (BpfThreadMap, BpfThreadMap) = map
        .into_iter()
        .partition(|(k, _)| ALLOWED_THREAD_CATEGORIES.contains(&k.as_str()));
    if !invalid_filters.is_empty() {
        // build the error message
        let mut thread_categories_string =
            invalid_filters
                .keys()
                .fold("".to_string(), |mut acc, elem| {
                    acc.push_str(elem);
                    acc.push(',');
                    acc
                });
        thread_categories_string.pop();
        return Err(FilterError::ThreadCategories(thread_categories_string));
    }

    for &category in MANDATORY_THREAD_CATEGORIES.iter() {
        let category_string = category.to_string();
        if !filters.contains_key(&category_string) {
            return Err(FilterError::MissingThreadCategory(category_string));
        }
    }

    Ok(filters)
}
```

默认过滤器通过 `include_bytes!(concat!(env!("OUT_DIR"), "/seccomp_filter.bpf"))` 在编译期把构建脚本生成的序列化过滤器嵌入二进制，再用 `deserialize_binary` 反序列化；自定义过滤器则从 `BufReader` 读取。`filter_thread_categories` 把不在允许列表的类别分区出来，用逗号拼接上报 `ThreadCategories` 错误，并逐个检查强制类别是否存在，缺失时报 `MissingThreadCategory`。

### 16. vmm seccomp.rs：反序列化大小上限、空过滤器与键小写化

原文件 `src/vmm/src/seccomp.rs` L12-80：
```rust
const DESERIALIZATION_BYTES_LIMIT: usize = 100_000;

/// Each BPF instruction is 8 bytes long and 4 byte aligned.
/// This alignment needs to be satisfied in order for a BPF code to be accepted
/// by the syscalls. Using u64 here is is safe as it has same size and even bigger alignment.
pub type BpfInstruction = u64;

/// Program made up of a sequence of BPF instructions.
pub type BpfProgram = Vec<BpfInstruction>;

/// Reference to program made up of a sequence of BPF instructions.
pub type BpfProgramRef<'a> = &'a [BpfInstruction];

/// Type that associates a thread category to a BPF program.
pub type BpfThreadMap = HashMap<String, Arc<BpfProgram>>;

/// Binary filter deserialization errors.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum DeserializationError {
    /// Failed to read input: {0}
    InputRead(std::io::Error),
    /// Input size {0} exceeds limit of {1} bytes
    SizeLimitExceeded(usize, usize),
    /// Bitcode deserialization failed: {0}
    Bitcode(#[from] bitcode::Error),
}

/// Retrieve empty seccomp filters.
pub fn get_empty_filters() -> BpfThreadMap {
    let mut map = BpfThreadMap::new();
    map.insert("vmm".to_string(), Arc::new(vec![]));
    map.insert("api".to_string(), Arc::new(vec![]));
    map.insert("vcpu".to_string(), Arc::new(vec![]));
    map.insert("blk_worker".to_string(), Arc::new(vec![]));
    map
}

/// Deserialize binary with bpf filters
pub fn deserialize_binary<R: Read>(reader: R) -> Result<BpfThreadMap, DeserializationError> {
    // Check size limit before reading the full file to prevent DOS attacks
    let mut buf = Vec::new();
    let bytes_read = reader
        .take((DESERIALIZATION_BYTES_LIMIT + 1) as u64)
        .read_to_end(&mut buf)
        .map_err(DeserializationError::InputRead)?;

    if bytes_read > DESERIALIZATION_BYTES_LIMIT {
        return Err(DeserializationError::SizeLimitExceeded(
            bytes_read,
            DESERIALIZATION_BYTES_LIMIT,
        ));
    }

    let result: HashMap<String, _> = bitcode::deserialize(&buf)?;

    Ok(result
        .into_iter()
        .map(|(k, v)| (k.to_lowercase(), Arc::new(v)))
        .collect())
}

/// Filter installation errors.
#[derive(Debug, thiserror::Error, displaydoc::Display)]
pub enum InstallationError {
    /// Filter length exceeds the maximum size of {BPF_MAX_LEN:} instructions
    FilterTooLarge,
    /// prctl` syscall failed with error code: {0}
    Prctl(std::io::Error),
}
```

反序列化上限为 100000 字节，`BpfInstruction` 用 `u64` 保证 8 字节长度与对齐；`BpfThreadMap` 是线程类别到 `Arc<BpfProgram>` 的映射。`get_empty_filters` 为四个类别各提供一个空程序，供禁用 seccomp 时使用。`deserialize_binary` 用 `take(limit + 1)` 读取以在超限时早停并返回 `SizeLimitExceeded`，随后用 bitcode 反序列化并把所有键转成小写，允许自定义文件使用大小写混合的类别名。

### 17. vmm seccomp.rs：prctl 与 seccomp 系统调用安装 BPF

原文件 `src/vmm/src/seccomp.rs` L83-138：
```rust
pub const BPF_MAX_LEN: usize = 4096;

/// BPF structure definition for filter array.
/// See /usr/include/linux/filter.h .
#[repr(C)]
#[derive(Debug)]
struct SockFprog {
    len: u16,
    filter: *const BpfInstruction,
}

/// Apply bpf filter.
pub fn apply_filter(bpf_filter: BpfProgramRef) -> Result<(), InstallationError> {
    // If the program is empty, don't install the filter.
    if bpf_filter.is_empty() {
        return Ok(());
    }

    // If the program length is greater than the limit allowed by the kernel,
    // fail quickly. Otherwise, `prctl` will give a more cryptic error code.
    if BPF_MAX_LEN < bpf_filter.len() {
        return Err(InstallationError::FilterTooLarge);
    }

    let bpf_filter_len =
        u16::try_from(bpf_filter.len()).map_err(|_| InstallationError::FilterTooLarge)?;

    // SAFETY: Safe because the parameters are valid.
    unsafe {
        {
            let rc = libc::prctl(libc::PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
            if rc != 0 {
                return Err(InstallationError::Prctl(std::io::Error::last_os_error()));
            }
        }

        let bpf_prog = SockFprog {
            len: bpf_filter_len,
            filter: bpf_filter.as_ptr(),
        };
        let bpf_prog_ptr = &bpf_prog as *const SockFprog;
        {
            let rc = libc::syscall(
                libc::SYS_seccomp,
                libc::SECCOMP_SET_MODE_FILTER,
                0,
                bpf_prog_ptr,
            );
            if rc != 0 {
                return Err(InstallationError::Prctl(std::io::Error::last_os_error()));
            }
        }
    }

    Ok(())
}
```

`BPF_MAX_LEN` 为 4096，空程序直接返回成功（即不安装过滤器）；超过上限或长度无法转成 `u16` 时返回 `FilterTooLarge`。安装时先把过滤器长度与指针放进 C 结构的 `SockFprog`，先调用 `prctl(PR_SET_NO_NEW_PRIVS, 1)`，再调用 `seccomp(SECCOMP_SET_MODE_FILTER, 0, &bpf_prog)`；任一步失败都会把 errno 映射为 `Prctl` 错误，避免内核返回难以理解的错误码。

### 18. seccompiler types.rs：dword 值宽度与错误定义

原文件 `src/seccompiler/src/types.rs` L62-85：
```rust
const DWORD_MASK: u64 = 0x0000_0000_FFFF_FFFF;

/// Invalid `dword` condition.
#[derive(Debug, PartialEq, Eq, thiserror::Error, displaydoc::Display)]
pub enum DwordError {
    /// `dword` is only supported with `eq` and `masked_eq`, not `{0}`. Use `qword` to compare all 64 bits.
    UnsupportedOp(&'static str),
    /// `dword` value {0:#x} does not fit in 32 bits
    ValueTooWide(u64),
    /// `dword` mask {0:#x} does not fit in 32 bits
    MaskTooWide(u64),
}

impl SeccompCondition {
    /// `val` of a `dword` condition, rejected if it does not fit in 32 bits.
    ///
    /// libseccomp masks the datum, so the upper bits would be silently
    /// dropped and the condition would match more than it says.
    fn dword_val(&self) -> Result<u64, DwordError> {
        if self.val > DWORD_MASK {
            return Err(DwordError::ValueTooWide(self.val));
        }
        Ok(self.val)
    }
```

`DWORD_MASK` 为 32 位全 1；`DwordError` 区分不支持的运算符、值超出 32 位与掩码超出 32 位。注释解释了 `dword_val` 必须在编译期拒绝高位非零的原因：libseccomp 会静默截断高位，使生成的比较条件比声明更宽；因此这里显式报 `ValueTooWide`，而不是把值截成 32 位。

### 19. seccompiler types.rs：条件到 libseccomp 比较的映射

原文件 `src/seccompiler/src/types.rs` L87-134：
```rust
    pub fn to_scmp_type(&self) -> Result<scmp_arg_cmp, DwordError> {
        let (op, datum_a, datum_b) = match (&self.op, &self.val_len) {
            // When using EQ libseccomp compares the whole 64 bits. In
            // general this is not a problem, but for example we have
            // observed musl `ioctl` to leave garbage in the upper bits of
            // the `request` argument. There is a GH issue to allow 32bit
            // comparisons (see
            // https://github.com/seccomp/libseccomp/issues/383) but is not
            // merged yet. Until that is available, do a masked comparison
            // with the upper 32bits set to 0, so we will compare that `hi32
            // & 0x0 == 0`, which is always true. This costs one additional
            // instruction, but will be likely be optimized away by the BPF
            // JIT.
            (SeccompCmpOp::Eq, SeccompCmpArgLen::Dword) => (
                scmp_compare::SCMP_CMP_MASKED_EQ,
                DWORD_MASK,
                self.dword_val()?,
            ),
            (SeccompCmpOp::Eq, SeccompCmpArgLen::Qword) => (scmp_compare::SCMP_CMP_EQ, self.val, 0),
            // A mask with upper bits set would make a `dword` condition
            // compare the upper half of the argument.
            (SeccompCmpOp::MaskedEq(m), SeccompCmpArgLen::Dword) => {
                if *m > DWORD_MASK {
                    return Err(DwordError::MaskTooWide(*m));
                }
                (scmp_compare::SCMP_CMP_MASKED_EQ, *m, self.dword_val()?)
            }
            (SeccompCmpOp::MaskedEq(m), SeccompCmpArgLen::Qword) => {
                (scmp_compare::SCMP_CMP_MASKED_EQ, *m, self.val)
            }
            // libseccomp has no 32-bit form of the remaining operators, so a
            // `dword` condition would silently compare all 64 bits, including
            // any garbage in the upper half. Reject it rather than emit a
            // filter that does not match the documented semantics.
            (op, SeccompCmpArgLen::Dword) => return Err(DwordError::UnsupportedOp(op.name())),
            (SeccompCmpOp::Ge, SeccompCmpArgLen::Qword) => (scmp_compare::SCMP_CMP_GE, self.val, 0),
            (SeccompCmpOp::Gt, SeccompCmpArgLen::Qword) => (scmp_compare::SCMP_CMP_GT, self.val, 0),
            (SeccompCmpOp::Le, SeccompCmpArgLen::Qword) => (scmp_compare::SCMP_CMP_LE, self.val, 0),
            (SeccompCmpOp::Lt, SeccompCmpArgLen::Qword) => (scmp_compare::SCMP_CMP_LT, self.val, 0),
            (SeccompCmpOp::Ne, SeccompCmpArgLen::Qword) => (scmp_compare::SCMP_CMP_NE, self.val, 0),
        };
        Ok(scmp_arg_cmp {
            arg: u32::from(self.index),
            op,
            datum_a,
            datum_b,
        })
    }
```

映射逻辑对 `dword` 的 `eq` 使用 `SCMP_CMP_MASKED_EQ` 加 32 位掩码，原因注释指出 musl 的 `ioctl` 可能在 64 位参数高 32 位留垃圾，而 libseccomp 尚未支持 32 位比较，用掩码比较以多一条指令换取语义正确；`qword` 的 `eq` 使用普通等于。`masked_eq` 对 dword 检查掩码不超 32 位；其余 `ge/gt/le/lt/ne` 在 dword 上直接报 `UnsupportedOp`，因为库没有 32 位形式，避免静默比较全部 64 位。

### 20. seccompiler bin.rs：命令行接口与弃用的 basic 开关

原文件 `src/seccompiler/src/bin.rs` L1-47：
```rust
// Copyright 2024 Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: Apache-2.0

use clap::Parser;
use seccompiler::{CompilationError, compile_bpf};

const DEFAULT_OUTPUT_FILENAME: &str = "seccomp_binary_filter.out";

#[derive(Debug, Parser)]
#[command(version = format!("v{}", env!("CARGO_PKG_VERSION")))]
struct Cli {
    #[arg(
        short,
        long,
        help = "The computer architecture where the BPF program runs. Supported architectures: \
                x86_64, aarch64."
    )]
    target_arch: String,
    #[arg(short, long, help = "File path of the JSON input.")]
    input_file: String,
    #[arg(short, long, help = "Optional path of the output file.", default_value = DEFAULT_OUTPUT_FILENAME)]
    output_file: String,
    #[arg(
        short,
        long,
        help = "Deprecated! Transforms the filters into basic filters. Drops all argument checks \
                and rule-level actions. Not recommended."
    )]
    basic: bool,
    #[arg(
        long,
        help = "Output individual BPF files for each thread instead of a single combined file. \
                Used for testing purposes."
    )]
    split_output: bool,
}

fn main() -> Result<(), CompilationError> {
    let cli = Cli::parse();
    compile_bpf(
        &cli.input_file,
        &cli.target_arch,
        &cli.output_file,
        cli.basic,
        cli.split_output,
    )
}
```

seccompiler 命令行需要目标架构与输入 JSON 路径，默认输出文件名为 `seccomp_binary_filter.out`；`-b/--basic` 被标为已弃用且不推荐，因为它会丢弃参数检查与规则级动作；`--split-output` 为每个线程输出独立 BPF 文件，注释说明仅用于测试。`main` 只做参数解析并调用 `compile_bpf`，没有交互式状态，编译结果依赖输入 JSON 与目标架构。

### 21. 默认 seccomp 策略 JSON：vmm 规则头部与 trap 默认动作

原文件 `resources/seccomp/x86_64-unknown-linux-musl.json` L1-30：
```json
{
    "vmm": {
        "default_action": "trap",
        "filter_action": "allow",
        "filter": [
            {
                "syscall": "stat",
                "comment": "Used when creating snapshots in vmm::vstate::vm::snapshot_memory_to_path through std::fs::File::metadata"
            },
            {
                "syscall": "epoll_create1",
                "comment": "Used by the threaded block worker's EventManager::new(), which runs on the spawned worker thread under the inherited vmm filter before it applies its own blk_worker filter"
            },
            {
                "syscall": "epoll_ctl"
            },
            {
                "syscall": "epoll_pwait"
            },
            {
                "syscall": "exit"
            },
            {
                "syscall": "exit_group"
            },
            {
                "syscall": "open"
            },
            {
                "syscall": "openat"
```

x86_64 musl 策略文件顶层先给出 `vmm` 类别：`default_action` 为 `trap`，`filter_action` 为 `allow`，即未列出的系统调用会被拒绝并触发陷阱，列出的规则才允许。头部规则包括 `stat`（注释说明用于创建快照时读取文件元数据）、`epoll_create1`（注释说明块 worker 线程在继承 vmm 过滤器的短窗口内创建事件管理器）、`epoll_ctl`、`epoll_pwait`、`exit`、`exit_group`、`open`、`openat`，说明默认策略是按实际调用点逐项收紧的。

## 三、jailer 参数、进程清理与 chroot/资源限制

### 22. jailer main.rs：参数表、必填项与默认值

原文件 `src/jailer/src/main.rs` L161-236：
```rust
pub fn build_arg_parser() -> ArgParser<'static> {
    ArgParser::new()
        .arg(
            Argument::new("id")
                .required(true)
                .takes_value(true)
                .help("Jail ID."),
        )
        .arg(
            Argument::new("exec-file")
                .required(true)
                .takes_value(true)
                .help("File path to exec into."),
        )
        .arg(
            Argument::new("uid")
                .required(true)
                .takes_value(true)
                .help("The user identifier the jailer switches to after exec."),
        )
        .arg(
            Argument::new("gid")
                .required(true)
                .takes_value(true)
                .help("The group identifier the jailer switches to after exec."),
        )
        .arg(
            Argument::new("chroot-base-dir")
                .takes_value(true)
                .default_value("/srv/jailer")
                .help("The base folder where chroot jails are located."),
        )
        .arg(
            Argument::new("netns")
                .takes_value(true)
                .help("Path to the network namespace this microVM should join."),
        )
        .arg(Argument::new("daemonize").takes_value(false).help(
            "Daemonize the jailer before exec, by invoking setsid(), and redirecting the standard \
             I/O file descriptors to /dev/null.",
        ))
        .arg(
            Argument::new("new-pid-ns")
                .takes_value(false)
                .help("Exec into a new PID namespace."),
        )
        .arg(Argument::new("cgroup").allow_multiple(true).help(
            "Cgroup and value to be set by the jailer. It must follow this format: \
             <cgroup_file>=<value> (e.g cpu.shares=10). This argument can be used multiple times \
             to add multiple cgroups.",
        ))
        .arg(Argument::new("resource-limit").allow_multiple(true).help(
            "Resource limit values to be set by the jailer. It must follow this format: \
             <resource>=<value> (e.g no-file=1024). This argument can be used multiple times to \
             add multiple resource limits. Current available resource values are:\n\t\tfsize: The \
             maximum size in bytes for files created by the process.\n\t\tno-file: Specifies a \
             value one greater than the maximum file descriptor number that can be opened by this \
             process.",
        ))
        .arg(
            Argument::new("cgroup-version")
                .takes_value(true)
                .default_value("1")
                .help("Select the cgroup version used by the jailer."),
        )
        .arg(
            Argument::new("parent-cgroup")
                .takes_value(true)
                .help("Parent cgroup in which the cgroup of this microvm will be placed."),
        )
        .arg(
            Argument::new("version")
                .takes_value(false)
                .help("Print the binary version number."),
        )
}
```

jailer 把 `id`、`exec-file`、`uid`、`gid` 设为必填；`chroot-base-dir` 默认 `/srv/jailer`，`cgroup-version` 默认 `1`；`cgroup` 与 `resource-limit` 允许重复出现，前者格式为 `<cgroup_file>=<value>`，后者支持 `fsize` 与 `no-file`；另有 `netns`、`daemonize`、`new-pid-ns`、`parent-cgroup` 与 `version`。这些参数最终决定 chroot 位置、降权身份、命名空间、cgroup 写入与资源上限。

### 23. jailer main.rs：关闭继承 fd 与清空环境变量

原文件 `src/jailer/src/main.rs` L259-301：
```rust
fn close_fds_by_close_range() -> Result<(), JailerError> {
    // First try using the close_range syscall to close all open FDs in the range of 3..UINT_MAX
    // SAFETY: if the syscall is not available then ENOSYS will be returned
    SyscallReturnCode(unsafe {
        libc::syscall(
            libc::SYS_close_range,
            3,
            libc::c_uint::MAX,
            libc::CLOSE_RANGE_UNSHARE,
        )
    })
    .into_empty_result()
    .map_err(JailerError::CloseRange)
}

// Closes all FDs other than 0 (STDIN), 1 (STDOUT) and 2 (STDERR)
fn close_inherited_fds() -> Result<(), JailerError> {
    // We use the close_range syscall which is available on kernels > 5.9.
    close_fds_by_close_range()?;
    Ok(())
}

fn sanitize_process() -> Result<(), JailerError> {
    // First thing to do is make sure we don't keep any inherited FDs
    // other that IN, OUT and ERR.
    close_inherited_fds()?;

    // Cleanup environment variables.
    clean_env_vars();
    Ok(())
}

fn clean_env_vars() {
    // Remove environment variables received from
    // the parent process so there are no leaks
    // inside the jailer environment
    for (key, _) in p_env::vars() {
        // SAFETY: the function is safe to call in a single-threaded program
        unsafe {
            p_env::remove_var(key);
        }
    }
}
```

`close_fds_by_close_range` 调用 `close_range(3, c_uint::MAX, CLOSE_RANGE_UNSHARE)`，把 3 以上的所有文件描述符关闭；注释指出该调用在内核 5.9 以上可用，否则返回 `ENOSYS` 映射为 `CloseRange` 错误。`sanitize_process` 先关闭继承 fd，再遍历 `p_env::vars()` 逐个移除环境变量，防止父进程环境泄漏到 jailer 与后续 exec 的进程。

### 24. jailer main.rs：main_exec 的清理、解析与运行入口

原文件 `src/jailer/src/main.rs` L327-361：
```rust
fn main_exec() -> Result<(), JailerError> {
    sanitize_process()
        .unwrap_or_else(|err| panic!("Failed to sanitize the Jailer process: {}", err));

    let mut arg_parser = build_arg_parser();
    arg_parser
        .parse_from_cmdline()
        .map_err(JailerError::ArgumentParsing)?;
    let arguments = arg_parser.arguments();

    if arguments.flag_present("help") {
        println!("Jailer v{}\n", JAILER_VERSION);
        println!("{}\n", arg_parser.formatted_help());
        println!("Any arguments after the -- separator will be supplied to the jailed binary.\n");
        return Ok(());
    }

    if arguments.flag_present("version") {
        println!("Jailer v{}\n", JAILER_VERSION);
        return Ok(());
    }

    Env::new(
        arguments,
        get_time_us(ClockType::Monotonic),
        get_time_us(ClockType::ProcessCpu),
        PROC_MOUNTS,
    )
    .and_then(|env| {
        fs::create_dir_all(env.chroot_dir())
            .map_err(|err| JailerError::CreateDir(env.chroot_dir().to_owned(), err))?;
        env.run()
    })?;
    Ok(())
}
```

`main_exec` 第一步执行 `sanitize_process`，失败直接 panic；随后解析命令行，`help` 与 `version` 分支打印版本后提前返回。正常路径构造 `Env`，传入单调时钟与进程 CPU 时钟的当前时间以及 `PROC_MOUNTS`，调用 `fs::create_dir_all` 创建 chroot 目录，再执行 `env.run()`；创建目录失败会带上路径映射为 `CreateDir` 错误。

### 25. jailer chroot.rs：unshare、bind mount 与 pivot_root

原文件 `src/jailer/src/chroot.rs` L19-101：
```rust
pub fn chroot(path: &Path) -> Result<(), JailerError> {
    // We unshare into a new mount namespace.
    // SAFETY: The call is safe because we're invoking a C library
    // function with valid parameters.
    SyscallReturnCode(unsafe { libc::unshare(libc::CLONE_NEWNS) })
        .into_empty_result()
        .map_err(JailerError::UnshareNewNs)?;

    // Recursively change the propagation type of all the mounts in this namespace to SLAVE, so
    // we can call pivot_root.
    // SAFETY: Safe because we provide valid parameters.
    SyscallReturnCode(unsafe {
        libc::mount(
            null(),
            ROOT_DIR.as_ptr(),
            null(),
            libc::MS_SLAVE | libc::MS_REC,
            null(),
        )
    })
    .into_empty_result()
    .map_err(JailerError::MountPropagationSlave)?;

    // We need a CString for the following mount call.
    let chroot_dir = to_cstring(path)?;

    // Bind mount the jail root directory over itself, so we can go around a restriction
    // imposed by pivot_root, which states that the new root and the old root should not
    // be on the same filesystem.
    // SAFETY: Safe because we provide valid parameters.
    SyscallReturnCode(unsafe {
        libc::mount(
            chroot_dir.as_ptr(),
            chroot_dir.as_ptr(),
            null(),
            libc::MS_BIND | libc::MS_REC,
            null(),
        )
    })
    .into_empty_result()
    .map_err(JailerError::MountBind)?;

    // Change current dir to the chroot dir, so we only need to handle relative paths from now on.
    env::set_current_dir(path).map_err(JailerError::SetCurrentDir)?;

    // Create the old_root folder we're going to use for pivot_root, using a relative path.
    // SAFETY: The call is safe because we provide valid arguments.
    SyscallReturnCode(unsafe { libc::mkdir(OLD_ROOT_DIR.as_ptr(), libc::S_IRUSR | libc::S_IWUSR) })
        .into_empty_result()
        .map_err(JailerError::MkdirOldRoot)?;

    // We are now ready to call pivot_root. We have to use sys_call because there is no libc
    // wrapper for pivot_root.
    // SAFETY: Safe because we provide valid parameters.
    SyscallReturnCode(unsafe {
        libc::syscall(
            libc::SYS_pivot_root,
            CURRENT_DIR.as_ptr(),
            OLD_ROOT_DIR.as_ptr(),
        )
    })
    .into_empty_result()
    .map_err(JailerError::PivotRoot)?;

    // pivot_root doesn't guarantee that we will be in "/" at this point, so switch to "/"
    // explicitly.
    // SAFETY: Safe because we provide valid parameters.
    SyscallReturnCode(unsafe { libc::chdir(ROOT_DIR.as_ptr()) })
        .into_empty_result()
        .map_err(JailerError::ChdirNewRoot)?;

    // Umount the old_root, thus isolating the process from everything outside the jail root folder.
    // SAFETY: Safe because we provide valid parameters.
    SyscallReturnCode(unsafe { libc::umount2(OLD_ROOT_DIR.as_ptr(), libc::MNT_DETACH) })
        .into_empty_result()
        .map_err(JailerError::UmountOldRoot)?;

    // Remove the no longer necessary old_root directory.
    // SAFETY: Safe because we provide valid parameters.
    SyscallReturnCode(unsafe { libc::rmdir(OLD_ROOT_DIR.as_ptr()) })
        .into_empty_result()
        .map_err(JailerError::RmOldRootDir)
}
```

`chroot` 先在独立挂载命名空间内执行 `unshare(CLONE_NEWNS)`，递归把挂载传播设为 `MS_SLAVE` 以便 pivot；随后把 chroot 目录自身 bind mount（绕过 pivot_root 要求新根与旧根不在同一文件系统的限制），切换当前目录后创建权限为 0700 的 `old_root`。调用 `pivot_root(".", "old_root")` 后显式 `chdir("/")`，再以 `MNT_DETACH` 卸载旧根并删除 `old_root` 目录；每一步都有对应的 `JailerError` 变体。

### 26. jailer resource_limits.rs：资源名称与默认 no-file

原文件 `src/jailer/src/resource_limits.rs` L12-24：
```rust
const NO_FILE: u64 = 2048;
// File size resource argument name.
pub(crate) const FSIZE_ARG: &str = "fsize";
// Number of files resource argument name.
pub(crate) const NO_FILE_ARG: &str = "no-file";

#[derive(Debug, Clone, Copy)]
pub enum Resource {
    // Size of created files.
    RlimitFsize,
    // Number of open file descriptors.
    RlimitNoFile,
}
```

实现把默认 `no-file` 定为 2048，并定义 `fsize` 与 `no-file` 两个参数名以及只含 `RlimitFsize`、`RlimitNoFile` 的 `Resource` 枚举。这个 2048 与 `docs/jailer.md` 的默认值描述一致，但与 `docs/prod-host-setup.md` 磁盘一节写出的 4096 不一致；本专题只如实登记该文本差异，不判断哪一方为预期。

### 27. jailer resource_limits.rs：setrlimit 的硬限与软限设置

原文件 `src/jailer/src/resource_limits.rs` L78-115：
```rust
pub struct ResourceLimits {
    file_size: Option<u64>,
    no_file: u64,
}

impl Default for ResourceLimits {
    fn default() -> Self {
        ResourceLimits {
            file_size: None,
            no_file: NO_FILE,
        }
    }
}

impl ResourceLimits {
    pub fn install(self) -> Result<(), JailerError> {
        if let Some(file_size) = self.file_size {
            // Set file size limit.
            ResourceLimits::set_limit(Resource::RlimitFsize, file_size)?;
        }
        // Set limit on number of file descriptors.
        ResourceLimits::set_limit(Resource::RlimitNoFile, self.no_file)?;

        Ok(())
    }

    fn set_limit(resource: Resource, target: libc::rlim_t) -> Result<(), JailerError> {
        let rlim: libc::rlimit = libc::rlimit {
            rlim_cur: target,
            rlim_max: target,
        };

        // SAFETY: Safe because `resource` is a known-valid constant, and `&rlim`
        // is non-dangling.
        SyscallReturnCode(unsafe { libc::setrlimit(resource.into(), &rlim) })
            .into_empty_result()
            .map_err(|_| JailerError::Setrlimit(resource.to_string()))
    }
```

`ResourceLimits` 的默认值为 `file_size: None`、`no_file: 2048`；`install` 若配置了文件大小上限则先设置 `fsize`，随后总是设置 `no-file`。`set_limit` 把 `rlim_cur` 与 `rlim_max` 都设为同一目标值，即同时收紧软限与硬限，使被降权的 Firecracker 无法再自行提高上限；失败时把资源显示名带入 `Setrlimit` 错误。
