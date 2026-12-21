# 注释 04：Plan 文件格式与状态/计划加密

本注释静态阅读 OpenTofu v1.13.12 的计划序列化与加密实现：内存 `Plan` 如何判定可应用、变更记录如何编码、计划文件的 ZIP 容器与 protobuf 格式如何读写并绑定 OpenTofu 版本、`.proto` 字段的语义约束，以及加密配置如何选择方法、构造密钥提供者、对状态和计划执行 AES-GCM 封装与解密校验。

固定上游：

- `opentofu/opentofu`，标签 `v1.13.12`，提交 `a8c66aa9a311848e96a078ef0f6b7d65df149a0e`，许可 MPL-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/OpenTofu-v1.13.12/`](../上游原文/OpenTofu-v1.13.12/LICENSE) 下同名位置）：

- `internal/plans/plan.go`
- `internal/plans/changes.go`
- `internal/plans/planfile/reader.go`
- `internal/plans/planfile/writer.go`
- `internal/plans/planfile/tfplan.go`
- `internal/plans/internal/planproto/planfile.proto`
- `internal/encryption/encryption.go`
- `internal/encryption/state.go`
- `internal/encryption/plan.go`
- `internal/encryption/config/config.go`
- `internal/encryption/method/aesgcm/aesgcm.go`
- `internal/encryption/keyprovider/pbkdf2/provider.go`
- `internal/encryption/keyprovider/pbkdf2/config.go`
- `internal/command/meta_encryption.go`

对应主文章节：第 6 章（Plan 文件结构、序列化与完整性）、第 10 章（State 与 Plan 加密）及第 13 章（失败模式）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。所有判断来自静态阅读，未安装、启动或执行 OpenTofu、Go、任何加密工具或任何脚本，未执行 `plan`、`apply` 或检测规则。

---

## 1. Plan 对象、变更记录与并发安全容器

原文件 `internal/plans/plan.go` L42-195：

```go
	// there is no other source of this information in the plan. New behavior
	// should not be added based on this flag, and changing the flag should be
	// checked carefully against existing destroy behaviors.
	UIMode Mode

	// EphemeralVariables is used to determine what variables should
	// have their values stored into the plan and which shouldn't.
	// Those marked as "true" should be written with a nil value.
	// Later, when loading the plan from the file, this map will be populated
	// with the same variable names found in the plan file.
	// The variables with a null value will be stored as ephemeral=true and
	// any other with ephemeral=false.
	EphemeralVariables map[string]bool

	VariableValues    map[string]DynamicValue
	Changes           *Changes
	DriftedResources  []*ResourceInstanceChangeSrc
	TargetAddrs       []addrs.Targetable
	ExcludeAddrs      []addrs.Targetable
	ForceReplaceAddrs []addrs.AbsResourceInstance
	Backend           Backend

	// Errored is true if the Changes information is incomplete because
	// the planning operation failed. An errored plan cannot be applied,
	// but can be cautiously inspected for debugging purposes.
	Errored bool

	// Checks captures a snapshot of the (probably-incomplete) check results
	// at the end of the planning process.
	//
	// If this plan is applyable (that is, if the planning process completed
	// without errors) then the set of checks here should be complete even
	// though some of them will likely have StatusUnknown where the check
	// condition depends on values we won't know until the apply step.
	Checks *states.CheckResults

	// RelevantAttributes is a set of resource instance addresses and
	// attributes that are either directly affected by proposed changes or may
	// have indirectly contributed to them via references in expressions.
	//
	// This is the result of a heuristic and is intended only as a hint to
	// the UI layer in case it wants to emphasize or de-emphasize certain
	// resources. Don't use this to drive any non-cosmetic behavior, especially
	// including anything that would be subject to compatibility constraints.
	RelevantAttributes []globalref.ResourceAttr

	// PrevRunState and PriorState both describe the situation that the plan
	// was derived from:
	//
	// PrevRunState is a representation of the outcome of the previous
	// OpenTofu operation, without any updates from the remote system but
	// potentially including some changes that resulted from state upgrade
	// actions.
	//
	// PriorState is a representation of the current state of remote objects,
	// which will differ from PrevRunState if the "refresh" step returned
	// different data, which might reflect drift.
	//
	// PriorState is the main snapshot we use for actions during apply.
	// PrevRunState is only here so that we can diff PriorState against it in
	// order to report to the user any out-of-band changes we've detected.
	PrevRunState *states.State
	PriorState   *states.State

	// PlannedState is the temporary planned state that was created during the
	// graph walk that generated this plan.
	//
	// This is required by the testing framework when evaluating run blocks
	// executing in plan mode. The graph updates the state with certain values
	// that are difficult to retrieve later, such as local values that reference
	// updated resources. It is easier to build the testing scope with access
	// to same temporary state the plan used/built.
	//
	// This is never recorded outside of OpenTofu. It is not written into the
	// binary plan file, and it is not written into the JSON structured outputs.
	// The testing framework never writes the plans out but holds everything in
	// memory as it executes, so there is no need to add any kind of
	// serialization for this field. This does mean that you shouldn't rely on
	// this field existing unless you have just generated the plan.
	PlannedState *states.State

	// ExternalReferences are references that are being made to resources within
	// the plan from external sources. As with PlannedState this is used by the
	// OpenTofu testing framework, and so isn't written into any external
	// representation of the plan.
	ExternalReferences []*addrs.Reference

	// Timestamp is the record of truth for when the plan happened.
	Timestamp time.Time

	// ExecutionGraph is an opaque representation of an execution graph for
	// making the changes described in this plan. Exactly the same bytes should
	// be used again when applying the plan to ensure that the apply phase
	// does exactly what was planned.
	//
	// NOTE WELL: This is populated only when using the experimental new
	// language runtime in lang/eval and engine/planning. It's always nil for
	// plans generated by the traditional language runtime in "package tofu",
	// because that runtime generates the apply-time execution graph during
	// the apply phase using data in the other fields of this type.
	ExecutionGraph []byte

	// Destroying is a flag that the new engine requires along side the
	// ExecutionGraph in order to alter behavior for non-resource
	// actions during the apply.
	Destroying bool
}

// CanApply returns true if and only if the receiving plan includes content
// that would make sense to apply. If it returns false, the plan operation
// should indicate that there's nothing to do and OpenTofu should exit
// without prompting the user to confirm the changes.
//
// This function represents our main business logic for making the decision
// about whether a given plan represents meaningful "changes", and so its
// exact definition may change over time; the intent is just to centralize the
// rules for that rather than duplicating different versions of it at various
// locations in the UI code.
func (p *Plan) CanApply() bool {
	switch {
	case p.Errored:
		// An errored plan can never be applied, because it is incomplete.
		// Such a plan is only useful for describing the subset of actions
		// planned so far in case they are useful for understanding the
		// causes of the errors.
		return false

	case !p.Changes.Empty():
		// "Empty" means that everything in the changes is a "NoOp", so if
		// not empty then there's at least one non-NoOp change.
		return true

	case !p.PriorState.ManagedResourcesEqual(p.PrevRunState):
		// If there are no changes planned but we detected some
		// outside-OpenTofu changes while refreshing then we consider
		// that applyable in isolation only if this was a refresh-only
		// plan where we expect updating the state to include these
		// changes was the intended goal.
		//
		// (We don't treat a "refresh only" plan as applyable in normal
		// planning mode because historically the refresh result wasn't
		// considered part of a plan at all, and so it would be
		// a disruptive breaking change if refreshing alone suddenly
		// became applyable in the normal case and an existing configuration
		// was relying on ignore_changes in order to be convergent in spite
		// of intentional out-of-band operations.)
		return p.UIMode == RefreshOnlyMode

	default:
		// Otherwise, there are either no changes to apply or they are changes
		// our cases above don't consider as worthy of applying in isolation.
		return false
	}
}
```

- `Plan` 保存 `UIMode`、临时变量名集合、变量值、资源/输出/检查变更、漂移记录、`TargetAddrs`/`ExcludeAddrs`/`ForceReplaceAddrs`、后端信息、`Errored`、相关属性、`PrevRunState`、`PriorState`、`PlannedState`、外部引用、时间戳、执行图与 `Destroying` 标记。
- `PlannedState` 仅在内存计划对象中使用，不随独立计划文件对外序列化；可外部读取的先验状态是 `PriorState` 与 `PrevRunState`。
- `CanApply` 的判定为：`Errored` 为真不可应用；存在任何变更时可应用；若受管资源的 `PriorState` 与 `PrevRunState` 不同，则只有仅刷新模式可应用，其它模式必须重新计划。
- L41 为上游遗留标记注释（说明 `UIMode` 与销毁模式的历史耦合），本段从 L42 开始；L258-288 的 `Backend` 结构保存后端类型、配置与工作区，注释说明计划只能在同一工作区应用。

原文件 `internal/plans/changes.go` L207-301：

```go
type ResourceInstanceChange struct {
	// Addr is the absolute address of the resource instance that the change
	// will apply to.
	Addr addrs.AbsResourceInstance

	// PrevRunAddr is the absolute address that this resource instance had at
	// the conclusion of a previous run.
	//
	// This will typically be the same as Addr, but can be different if the
	// previous resource instance was subject to a "moved" block that we
	// handled in the process of creating this plan.
	//
	// For the initial creation of a resource instance there isn't really any
	// meaningful "previous run address", but PrevRunAddr will still be set
	// equal to Addr in that case in order to simplify logic elsewhere which
	// aims to detect and react to the movement of instances between addresses.
	PrevRunAddr addrs.AbsResourceInstance

	// DeposedKey is the identifier for a deposed object associated with the
	// given instance, or states.NotDeposed if this change applies to the
	// current object.
	//
	// A Replace change for a resource with create_before_destroy set will
	// create a new DeposedKey temporarily during replacement. In that case,
	// DeposedKey in the plan is always states.NotDeposed, representing that
	// the current object is being replaced with the deposed.
	DeposedKey states.DeposedKey

	// Provider is the address of the provider configuration that was used
	// to plan this change, and thus the configuration that must also be
	// used to apply it.
	ProviderAddr addrs.AbsProviderConfig

	// Change is an embedded description of the change.
	Change

	// ActionReason is an optional extra indication of why we chose the
	// action recorded in Change.Action for this particular resource instance.
	//
	// This is an approximate mechanism only for the purpose of explaining the
	// plan to end-users in the UI and is not to be used for any
	// decision-making during the apply step; if apply behavior needs to vary
	// depending on the "action reason" then the information for that decision
	// must be recorded more precisely elsewhere for that purpose.
	//
	// Sometimes there might be more than one reason for choosing a particular
	// action. In that case, it's up to the codepath making that decision to
	// decide which value would provide the most relevant explanation to the
	// end-user and return that. It's not a goal of this field to represent
	// fine details about the planning process.
	ActionReason ResourceInstanceChangeActionReason

	// RequiredReplace is a set of paths that caused the change action to be
	// Replace rather than Update. Always nil if the change action is not
	// Replace.
	//
	// This is retained only for UI-plan-rendering purposes and so it does not
	// currently survive a round-trip through a saved plan file.
	RequiredReplace cty.PathSet

	// Private allows a provider to stash any extra data that is opaque to
	// OpenTofu that relates to this change. OpenTofu will save this
	// byte-for-byte and return it to the provider in the apply call.
	Private []byte
}

// Encode produces a variant of the receiver that has its change values
// serialized so it can be written to a plan file. Pass the implied type of the
// corresponding resource type schema for correct operation.
func (rc *ResourceInstanceChange) Encode(schema *providers.Schema) (*ResourceInstanceChangeSrc, error) {
	cs, err := rc.Change.Encode(schema)
	if err != nil {
		return nil, err
	}
	prevRunAddr := rc.PrevRunAddr
	if prevRunAddr.Resource.Resource.Type == "" {
		// Suggests an old caller that hasn't been properly updated to
		// populate this yet.
		prevRunAddr = rc.Addr
	}
	return &ResourceInstanceChangeSrc{
		Addr:            rc.Addr,
		PrevRunAddr:     prevRunAddr,
		DeposedKey:      rc.DeposedKey,
		ProviderAddr:    rc.ProviderAddr,
		ChangeSrc:       *cs,
		ActionReason:    rc.ActionReason,
		RequiredReplace: rc.RequiredReplace,
		Private:         rc.Private,
	}, err
}

func (rc *ResourceInstanceChange) Moved() bool {
	return !rc.Addr.Equal(rc.PrevRunAddr)
}
```

- `ResourceInstanceChange` 记录实例地址、上一轮运行地址、deposed 键、Provider 地址、`Change`、动作原因、`RequiredReplace`（仅 UI 使用，不随计划往返保存）与私有数据。
- `Encode` 在 `PrevRunAddr` 为空时回退为当前地址；`Moved()` 通过比较当前地址与 `PrevRunAddr` 是否相等判断实例是否发生地址搬移。
- 因此计划往返后可以利用 `PrevRunAddr` 识别 moved 实例，而 `RequiredReplace` 只用于展示，不参与保存计划的一致性判断。

原文件 `internal/plans/changes.go` L320-397：

```go
func (rc *ResourceInstanceChange) Simplify(destroying bool) *ResourceInstanceChange {
	if destroying {
		switch rc.Action {
		case Delete:
			// We'll fall out and just return rc verbatim, then.
		case CreateThenDelete, DeleteThenCreate:
			return &ResourceInstanceChange{
				Addr:         rc.Addr,
				DeposedKey:   rc.DeposedKey,
				Private:      rc.Private,
				ProviderAddr: rc.ProviderAddr,
				Change: Change{
					Action:          Delete,
					Before:          rc.Before,
					After:           cty.NullVal(rc.Before.Type()),
					Importing:       rc.Importing,
					GeneratedConfig: rc.GeneratedConfig,
					BeforeIdentity:  rc.BeforeIdentity,
					AfterIdentity:   cty.NullVal(rc.AfterIdentity.Type()),
				},
			}
		default:
			return &ResourceInstanceChange{
				Addr:         rc.Addr,
				DeposedKey:   rc.DeposedKey,
				Private:      rc.Private,
				ProviderAddr: rc.ProviderAddr,
				Change: Change{
					Action:          NoOp,
					Before:          rc.Before,
					After:           rc.Before,
					Importing:       rc.Importing,
					GeneratedConfig: rc.GeneratedConfig,
					BeforeIdentity:  rc.BeforeIdentity,
					AfterIdentity:   rc.AfterIdentity,
				},
			}
		}
	} else {
		switch rc.Action {
		case Delete:
			return &ResourceInstanceChange{
				Addr:         rc.Addr,
				DeposedKey:   rc.DeposedKey,
				Private:      rc.Private,
				ProviderAddr: rc.ProviderAddr,
				Change: Change{
					Action:          NoOp,
					Before:          rc.Before,
					After:           rc.Before,
					Importing:       rc.Importing,
					GeneratedConfig: rc.GeneratedConfig,
					BeforeIdentity:  rc.BeforeIdentity,
					AfterIdentity:   rc.AfterIdentity,
				},
			}
		case CreateThenDelete, DeleteThenCreate, ForgetThenCreate:
			return &ResourceInstanceChange{
				Addr:         rc.Addr,
				DeposedKey:   rc.DeposedKey,
				Private:      rc.Private,
				ProviderAddr: rc.ProviderAddr,
				Change: Change{
					Action:          Create,
					Before:          cty.NullVal(rc.After.Type()),
					After:           rc.After,
					Importing:       rc.Importing,
					GeneratedConfig: rc.GeneratedConfig,
					BeforeIdentity:  cty.NullVal(rc.BeforeIdentity.Type()),
					AfterIdentity:   rc.AfterIdentity,
				},
			}
		}
	}

	// If we fall out here then our change is already simple enough.
	return rc
}
```

- `Simplify(destroying)` 在销毁模式下把 `Delete` 原样保留；把 `CreateThenDelete`/`DeleteThenCreate` 简化为 `Delete`（清空新值与新身份）；把其它动作简化为 `NoOp`（新值等于旧值）。这使销毁计划只关注删除语义。
- 非销毁模式下，把 `Delete` 简化为 `NoOp`；把 `CreateThenDelete`、`DeleteThenCreate`、`ForgetThenCreate` 统一为 `Create`（清空旧值与旧身份，保留新值）；其它动作原样返回。
- 同文件 L410-430 定义动作原因常量 `NoReason`、`Tainted`、`ByRequest`、`ByTriggers`；动作原因影响 UI 展示与审计解释，但本身不改变资源最终动作。

变更集合的并发包装位于 `internal/plans/changes_sync.go` L24-150：`ChangesSync` 用互斥锁保护集合，追加与查询返回深拷贝，支持按配置资源/绝对资源取全部变更并按地址与 deposed 键删除，遇到不支持的代号会 panic；该行段未单独列代码块，主文第 6 章按其行号概述。

## 2. 计划文件容器与依赖锁读取

原文件 `internal/plans/planfile/reader.go` L58-211：

```go
type Reader struct {
	zip *zip.Reader
}

// Open creates a Reader for the file at the given filename, or returns an error
// if the file doesn't seem to be a planfile. NOTE: Most commands that accept a
// plan file should use OpenWrapped instead, so they can support both local and
// cloud plan files.
func Open(filename string, enc encryption.PlanEncryption) (*Reader, error) {
	raw, err := os.ReadFile(filename)
	if err != nil {
		return nil, err
	}

	decrypted, diags := enc.DecryptPlan(raw)
	if diags != nil {
		return nil, diags
	}

	r, err := zip.NewReader(bytes.NewReader(decrypted), int64(len(decrypted)))
	if err != nil {
		// Check to see if it's encrypted
		if encrypted, _ := encryption.IsEncryptionPayload(decrypted); encrypted {
			return nil, errUnusable(fmt.Errorf("the given plan file is encrypted and requires a valid encryption configuration to decrypt"))
		}

		// To give a better error message, we'll sniff to see if this looks
		// like our old plan format from versions prior to 0.12.
		if b, sErr := os.ReadFile(filename); sErr == nil {
			if bytes.HasPrefix(b, []byte("tfplan")) {
				return nil, errUnusable(fmt.Errorf("the given plan file was created by an earlier version of OpenTofu, or an earlier version of Terraform; plan files cannot be shared between different OpenTofu or Terraform versions"))
			}
		}
		return nil, err
	}

	// Sniff to make sure this looks like a plan file, as opposed to any other
	// random zip file the user might have around.
	var planFile *zip.File
	for _, file := range r.File {
		if file.Name == tfplanFilename {
			planFile = file
			break
		}
	}
	if planFile == nil {
		return nil, fmt.Errorf("the given file is not a valid plan file")
	}

	// For now, we'll just accept the presence of the tfplan file as enough,
	// and wait to validate the version when the caller requests the plan
	// itself.

	return &Reader{
		zip: r,
	}, nil
}

// ReadPlan reads the plan embedded in the plan file.
//
// Errors can be returned for various reasons, including if the plan file
// is not of an appropriate format version, if it was created by a different
// version of OpenTofu, if it is invalid, etc.
func (r *Reader) ReadPlan() (*plans.Plan, error) {
	var planFile *zip.File
	for _, file := range r.zip.File {
		if file.Name == tfplanFilename {
			planFile = file
			break
		}
	}
	if planFile == nil {
		// This should never happen because we checked for this file during
		// Open, but we'll check anyway to be safe.
		return nil, errUnusable(fmt.Errorf("the plan file is invalid"))
	}

	pr, err := planFile.Open()
	if err != nil {
		return nil, errUnusable(fmt.Errorf("failed to retrieve plan from plan file: %w", err))
	}

	// There's a slight mismatch in how plans.Plan is modeled vs. how
	// the underlying plan file format works, because the "tfplan" embedded
	// file contains only some top-level metadata and the planned changes,
	// and not the previous run or prior states. Therefore we need to
	// build this up in multiple steps.
	// This is some technical debt because historically we considered the
	// planned changes and prior state as totally separate, but later realized
	// that it made sense for a plans.Plan to include the prior state directly
	// so we can see what state the plan applies to. Hopefully later we'll
	// clean this up some more so that we don't have two different ways to
	// access the prior state (this and the ReadStateFile method).
	ret, err := readPlan(pr)
	if err != nil {
		return nil, errUnusable(err)
	}

	prevRunStateFile, err := r.ReadPrevStateFile()
	if err != nil {
		return nil, errUnusable(fmt.Errorf("failed to read previous run state from plan file: %w", err))
	}
	priorStateFile, err := r.ReadStateFile()
	if err != nil {
		return nil, errUnusable(fmt.Errorf("failed to read prior state from plan file: %w", err))
	}

	ret.PrevRunState = prevRunStateFile.State
	ret.PriorState = priorStateFile.State

	return ret, nil
}

// ReadStateFile reads the state file embedded in the plan file, which
// represents the "PriorState" as defined in plans.Plan.
//
// If the plan file contains no embedded state file, the returned error is
// statefile.ErrNoState.
func (r *Reader) ReadStateFile() (*statefile.File, error) {
	for _, file := range r.zip.File {
		if file.Name == tfstateFilename {
			r, err := file.Open()
			if err != nil {
				return nil, errUnusable(fmt.Errorf("failed to extract state from plan file: %w", err))
			}
			return statefile.Read(r, encryption.StateEncryptionDisabled())
		}
	}
	return nil, errUnusable(statefile.ErrNoState)
}

// ReadPrevStateFile reads the previous state file embedded in the plan file, which
// represents the "PrevRunState" as defined in plans.Plan.
//
// If the plan file contains no embedded previous state file, the returned error is
// statefile.ErrNoState.
func (r *Reader) ReadPrevStateFile() (*statefile.File, error) {
	for _, file := range r.zip.File {
		if file.Name == tfstatePreviousFilename {
			r, err := file.Open()
			if err != nil {
				return nil, errUnusable(fmt.Errorf("failed to extract previous state from plan file: %w", err))
			}
			return statefile.Read(r, encryption.StateEncryptionDisabled())
		}
	}
	return nil, errUnusable(statefile.ErrNoState)
}

// ReadConfigSnapshot reads the configuration snapshot embedded in the plan
// file.
//
// This is a lower-level alternative to ReadConfig that just extracts the
// source files, without attempting to parse them.
```

- `Open` 读取整个文件字节，调用计划加密器的 `DecryptPlan`；随后用 `zip.NewReader` 打开容器。若 ZIP 打开失败且解密结果仍是加密载荷，说明缺少有效加密配置；若原始文件以 `tfplan` 开头，则提示旧版本计划文件不兼容。
- 容器必须包含名为 `tfplan` 的条目，否则报错 `the given file is not a valid plan file`；`ReadPlan` 找到该条目后按 protobuf 读取计划，并读取 `tfstate-prev` 作为上一轮运行状态、读取 `tfstate` 作为计划时先验状态。
- `ReadStateFile` 与 `ReadPrevStateFile` 统一使用 `statefile.Read(..., StateEncryptionDisabled())`：计划文件内的状态条目按未额外加密的明文状态保存，状态本身的加密由计划加密器统一在外层处理；条目缺失时返回 `ErrNoState`。
- 计划文件保存的先验状态与上一轮运行状态分别用于判断状态陈旧和生成历史对比，后续 `apply` 会校验二者与当前后端的匹配关系。

原文件 `internal/plans/planfile/reader.go` L284-320：

```go
func (r *Reader) ReadDependencyLocks() (*depsfile.Locks, tfdiags.Diagnostics) {
	var diags tfdiags.Diagnostics

	for _, file := range r.zip.File {
		if file.Name == dependencyLocksFilename {
			r, err := file.Open()
			if err != nil {
				diags = diags.Append(tfdiags.Sourceless(
					tfdiags.Error,
					"Failed to read dependency locks from plan file",
					fmt.Sprintf("Couldn't read the dependency lock information embedded in the plan file: %s.", err),
				))
				return nil, diags
			}
			src, err := io.ReadAll(r)
			if err != nil {
				diags = diags.Append(tfdiags.Sourceless(
					tfdiags.Error,
					"Failed to read dependency locks from plan file",
					fmt.Sprintf("Couldn't read the dependency lock information embedded in the plan file: %s.", err),
				))
				return nil, diags
			}
			locks, moreDiags := depsfile.LoadLocksFromBytes(src, "<saved-plan>")
			diags = diags.Append(moreDiags)
			return locks, diags
		}
	}

	// If we fall out here then this is a file without dependency information.
	diags = diags.Append(tfdiags.Sourceless(
		tfdiags.Error,
		"Saved plan has no dependency lock information",
		"The specified saved plan file does not include any dependency lock information. This is a bug in the previous run of OpenTofu that created this file.",
	))
	return nil, diags
}
```

- `ReadDependencyLocks` 在 ZIP 中查找依赖锁条目，并用 `depsfile.LoadLocksFromBytes(src, "<saved-plan>")` 解析；文件名参数表明这是计划内嵌锁而非工作目录的锁文件。
- 若计划未包含依赖锁条目，返回 `Saved plan has no dependency lock information`；应用保存计划前会把计划内锁与当前配置要求的锁文件比对，不一致会拒绝应用。

## 3. 计划文件写出与 protobuf 映射

原文件 `internal/plans/planfile/writer.go` L26-190：

```go
type CreateArgs struct {
	// ConfigSnapshot is a snapshot of the configuration that the plan
	// was created from.
	ConfigSnapshot *configload.Snapshot

	// PreviousRunStateFile is a representation of the state snapshot we used
	// as the original input when creating this plan, containing the same
	// information as recorded at the end of the previous apply except for
	// upgrading managed resource instance data to the provider's latest
	// schema versions.
	PreviousRunStateFile *statefile.File

	// BaseStateFile is a representation of the state snapshot we used to
	// create the plan, which is the result of asking the providers to refresh
	// all previously-stored objects to match the current situation in the
	// remote system. (If this plan was created with refreshing disabled,
	// this should be the same as PreviousRunStateFile.)
	StateFile *statefile.File

	// Plan records the plan itself, which is the main artifact inside a
	// saved plan file.
	Plan *plans.Plan

	// DependencyLocks records the dependency lock information that we
	// checked prior to creating the plan, so we can make sure that all of the
	// same dependencies are still available when applying the plan.
	DependencyLocks *depsfile.Locks

	// Schemas is the full set of provider schemas that were in memory at
	// the time the plan was created. If set, a trimmed-down subset
	// of these schemas is stored alongside the plan.
	// This is deliberately typed as a plain map, rather than as
	// *tofu.Schemas, so that this package doesn't need to import
	// internal/tofu (which would create an import cycle).
	Schemas map[addrs.Provider]providers.ProviderSchema

	// Config is the parsed configuration that the plan was created from.
	// It's used only to determine which parts of Schemas are actually
	// needed to render the plan (see Schemas above); it is not itself
	// written to the plan file; ConfigSnapshot is used for that.
	//
	// This may be left nil if Schemas is also nil.
	Config *configs.Config
}

// Create creates a new plan file with the given filename, overwriting any
// file that might already exist there.
//
// A plan file contains both a snapshot of the configuration and of the latest
// state file in addition to the plan itself, so that OpenTofu can detect
// if the world has changed since the plan was created and thus refuse to
// apply it.
func Create(filename string, args CreateArgs, enc encryption.PlanEncryption) error {
	buff := bytes.NewBuffer(make([]byte, 0))
	zw := zip.NewWriter(buff)

	if err := writePlanEntry(zw, args.Plan); err != nil {
		return err
	}
	if err := writeStateFileEntry(zw, tfstateFilename, args.StateFile); err != nil {
		return err
	}
	if err := writeStateFileEntry(zw, tfstatePreviousFilename, args.PreviousRunStateFile); err != nil {
		return err
	}
	if err := writeConfigSnapshotEntry(zw, args.ConfigSnapshot); err != nil {
		return err
	}
	if err := writeDependencyLocksEntry(zw, args.DependencyLocks); err != nil {
		return err
	}
	if err := writeSchemasEntry(zw, args); err != nil {
		return err
	}

	// Finish zip file
	zw.Close()
	// Encrypt payload
	encrypted, err := enc.EncryptPlan(buff.Bytes())
	if err != nil {
		return err
	}
	return os.WriteFile(filename, encrypted, 0644)
}

func writePlanEntry(zw *zip.Writer, plan *plans.Plan) error {
	w, err := zw.CreateHeader(&zip.FileHeader{
		Name:     tfplanFilename,
		Method:   zip.Deflate,
		Modified: time.Now(),
	})
	if err != nil {
		return fmt.Errorf("failed to create tfplan file: %w", err)
	}
	if err := writePlan(plan, w); err != nil {
		return fmt.Errorf("failed to write plan: %w", err)
	}
	return nil
}

func writeStateFileEntry(zw *zip.Writer, name string, sf *statefile.File) error {
	w, err := zw.CreateHeader(&zip.FileHeader{
		Name:     name,
		Method:   zip.Deflate,
		Modified: time.Now(),
	})
	if err != nil {
		return fmt.Errorf("failed to create embedded %s file: %w", name, err)
	}
	if err := statefile.Write(sf, w, encryption.StateEncryptionDisabled()); err != nil {
		return fmt.Errorf("failed to write %s state snapshot: %w", name, err)
	}
	return nil
}

func writeConfigSnapshotEntry(zw *zip.Writer, snap *configload.Snapshot) error {
	if err := writeConfigSnapshot(snap, zw); err != nil {
		return fmt.Errorf("failed to write config snapshot: %w", err)
	}
	return nil
}

func writeDependencyLocksEntry(zw *zip.Writer, locks *depsfile.Locks) error {
	if locks == nil {
		return nil
	}

	src, diags := depsfile.SaveLocksToBytes(locks)
	if diags.HasErrors() {
		return fmt.Errorf("failed to write embedded dependency lock file: %w", diags.Err())
	}

	w, err := zw.CreateHeader(&zip.FileHeader{
		Name:     dependencyLocksFilename,
		Method:   zip.Deflate,
		Modified: time.Now(),
	})
	if err != nil {
		return fmt.Errorf("failed to create embedded dependency lock file: %w", err)
	}
	if _, err := w.Write(src); err != nil {
		return fmt.Errorf("failed to write embedded dependency lock file: %w", err)
	}
	return nil
}

func writeSchemasEntry(zw *zip.Writer, args CreateArgs) error {
	trimmed := prepareSchemasForWrite(args.Plan, args.Config, args.Schemas)
	if len(trimmed) == 0 {
		log.Printf("[TRACE] planfile: no schemas embedded in plan file; tofu show will need to fetch schemas from providers instead")
		return nil
	}
	log.Printf("[TRACE] planfile: embedding trimmed schemas for %d provider(s) in plan file", len(trimmed))

	w, err := zw.CreateHeader(&zip.FileHeader{
		Name:     tfschemasFilename,
		Method:   zip.Deflate,
		Modified: time.Now(),
	})
	if err != nil {
		return fmt.Errorf("failed to create embedded schemas file: %w", err)
	}
	if err := writeSchemas(trimmed, w); err != nil {
		return fmt.Errorf("failed to write embedded schemas file: %w", err)
	}
```

- `CreateArgs` 包含配置快照、上一轮运行状态文件、计划状态文件、计划对象、依赖锁、schema 与配置；这些内容共同构成“保存计划”的自包含输入。
- `Create` 创建 ZIP 容器，写入 `tfplan`、`tfstate`、`tfstate-prev`、配置快照、依赖锁与裁剪后的 schema；写完关闭 ZIP 后调用计划加密器的 `EncryptPlan`，再用 `os.WriteFile(..., 0644)` 写盘。
- `writePlanEntry` 使用 Deflate 压缩；状态条目通过带 `StateEncryptionDisabled()` 的状态写入函数写出；依赖锁条目仅在锁非空时写入，内容由 `SaveLocksToBytes` 生成；schema 条目会先裁剪，若为空则跳过并记录日志。
- 各条目的具体文件名字符串常量在文件开头（本段未包含），读取端通过固定条目名定位；写出的 0644 权限与计划加密与否共同决定计划文件在磁盘上的机密性。

原文件 `internal/plans/planfile/tfplan.go` L26-101：

```go
const (
	tfplanFormatVersion = 3
	tfplanFilename      = "tfplan"
)

// ---------------------------------------------------------------------------
// This file deals with the internal structure of the "tfplan" sub-file within
// the plan file format. It's all private API, wrapped by methods defined
// elsewhere. The internal/planfile package is the only
// one that should import the ../internal/planproto package, which
// contains the ugly stubs generated by the protobuf compiler.
// ---------------------------------------------------------------------------

// readPlan reads a protobuf-encoded description from the plan portion of
// a plan file, which is stored in a special file in the archive called
// "tfplan".
func readPlan(r io.Reader) (*plans.Plan, error) {
	src, err := io.ReadAll(r)
	if err != nil {
		return nil, err
	}

	var rawPlan planproto.Plan
	err = proto.Unmarshal(src, &rawPlan)
	if err != nil {
		return nil, fmt.Errorf("parse error: %w", err)
	}

	if rawPlan.Version != tfplanFormatVersion {
		return nil, fmt.Errorf("unsupported plan file format version %d; only version %d is supported", rawPlan.Version, tfplanFormatVersion)
	}

	if rawPlan.TerraformVersion != version.String() {
		return nil, fmt.Errorf("plan file was created by OpenTofu or Terraform %s, but this is %s; plan files cannot be transferred between different versions of OpenTofu / Terraform", rawPlan.TerraformVersion, version.String())
	}

	plan := &plans.Plan{
		VariableValues:     map[string]plans.DynamicValue{},
		EphemeralVariables: map[string]bool{},
		Changes: &plans.Changes{
			Outputs:   []*plans.OutputChangeSrc{},
			Resources: []*plans.ResourceInstanceChangeSrc{},
		},
		DriftedResources: []*plans.ResourceInstanceChangeSrc{},
		Checks:           &states.CheckResults{},
	}

	plan.Errored = rawPlan.Errored

	switch rawPlan.UiMode {
	case planproto.Mode_NORMAL:
		plan.UIMode = plans.NormalMode
	case planproto.Mode_DESTROY:
		plan.UIMode = plans.DestroyMode
	case planproto.Mode_REFRESH_ONLY:
		plan.UIMode = plans.RefreshOnlyMode
	default:
		return nil, fmt.Errorf("plan has invalid mode %s", rawPlan.UiMode)
	}

	for _, rawOC := range rawPlan.OutputChanges {
		name := rawOC.Name
		change, err := changeFromTfplan(rawOC.Change)
		if err != nil {
			return nil, fmt.Errorf("invalid plan for output %q: %w", name, err)
		}

		plan.Changes.Outputs = append(plan.Changes.Outputs, &plans.OutputChangeSrc{
			// All output values saved in the plan file are root module outputs,
			// since we don't retain others. (They can be easily recomputed
			// during apply).
			Addr:      addrs.OutputValue{Name: name}.Absolute(addrs.RootModuleInstance),
			ChangeSrc: *change,
			Sensitive: rawOC.Sensitive,
		})
	}
```

- 计划格式版本常量为 `tfplanFormatVersion = 3`，计划条目名为 `tfplan`；`readPlan` 用 `proto.Unmarshal` 解析原始 protobuf。
- 版本字段不等于当前格式版本时报错 `unsupported plan file format`；`rawPlan.TerraformVersion` 与当前 OpenTofu 版本字符串不完全相等时报错 `plan files cannot be transferred between different versions`。
- 解析后初始化计划内的 map、切片与检查结果；读取 `Errored` 与 UI 模式（`NORMAL`、`DESTROY`、`REFRESH_ONLY`，其它值报错）；输出变更只读取根模块输出；后续字段的映射在本函数后段与写出函数中，未全部节选。
- 严格的版本字符串比较意味着同一格式版本也不能跨 OpenTofu 补丁版本使用保存计划；保存计划不是跨版本可移植制品。

原文件 `internal/plans/planfile/tfplan.go` L531-726：

```go
func writePlan(plan *plans.Plan, w io.Writer) error {
	if plan == nil {
		return fmt.Errorf("cannot write plan file for nil plan")
	}
	if plan.Changes == nil {
		return fmt.Errorf("cannot write plan file with nil changeset")
	}

	rawPlan := &planproto.Plan{
		Version:          tfplanFormatVersion,
		TerraformVersion: version.String(),

		Variables:          map[string]*planproto.DynamicValue{},
		EphemeralVariables: []string{},
		OutputChanges:      []*planproto.OutputChange{},
		CheckResults:       []*planproto.CheckResults{},
		ResourceChanges:    []*planproto.ResourceInstanceChange{},
		ResourceDrift:      []*planproto.ResourceInstanceChange{},
	}

	rawPlan.Errored = plan.Errored

	switch plan.UIMode {
	case plans.NormalMode:
		rawPlan.UiMode = planproto.Mode_NORMAL
	case plans.DestroyMode:
		rawPlan.UiMode = planproto.Mode_DESTROY
	case plans.RefreshOnlyMode:
		rawPlan.UiMode = planproto.Mode_REFRESH_ONLY
	default:
		return fmt.Errorf("plan has unsupported mode %s", plan.UIMode)
	}

	for _, oc := range plan.Changes.Outputs {
		// When serializing a plan we only retain the root outputs, since
		// changes to these are externally-visible side effects (e.g. via
		// terraform_remote_state).
		if !oc.Addr.Module.IsRoot() {
			continue
		}

		name := oc.Addr.OutputValue.Name

		// Writing outputs as cty.DynamicPseudoType forces the stored values
		// to also contain dynamic type information, so we can recover the
		// original type when we read the values back in readTFPlan.
		protoChange, err := changeToTfplan(&oc.ChangeSrc)
		if err != nil {
			return fmt.Errorf("cannot write output value %q: %w", name, err)
		}

		rawPlan.OutputChanges = append(rawPlan.OutputChanges, &planproto.OutputChange{
			Name:      name,
			Change:    protoChange,
			Sensitive: oc.Sensitive,
		})
	}

	if plan.Checks != nil {
		for _, configElem := range plan.Checks.ConfigResults.Elems {
			crs := configElem.Value
			pcrs := &planproto.CheckResults{
				ConfigAddr: configElem.Key.String(),
			}
			switch crs.Status {
			case checks.StatusUnknown:
				pcrs.Status = planproto.CheckResults_UNKNOWN
			case checks.StatusPass:
				pcrs.Status = planproto.CheckResults_PASS
			case checks.StatusFail:
				pcrs.Status = planproto.CheckResults_FAIL
			case checks.StatusError:
				pcrs.Status = planproto.CheckResults_ERROR
			default:
				return fmt.Errorf("checkable configuration %s has unsupported aggregate status %s", configElem.Key, crs.Status)
			}
			switch kind := configElem.Key.CheckableKind(); kind {
			case addrs.CheckableResource:
				pcrs.Kind = planproto.CheckResults_RESOURCE
			case addrs.CheckableOutputValue:
				pcrs.Kind = planproto.CheckResults_OUTPUT_VALUE
			case addrs.CheckableCheck:
				pcrs.Kind = planproto.CheckResults_CHECK
			case addrs.CheckableInputVariable:
				pcrs.Kind = planproto.CheckResults_INPUT_VARIABLE
			default:
				return fmt.Errorf("checkable configuration %s has unsupported object type kind %s", configElem.Key, kind)
			}

			for _, objectElem := range configElem.Value.ObjectResults.Elems {
				cr := objectElem.Value
				pcr := &planproto.CheckResults_ObjectResult{
					ObjectAddr:      objectElem.Key.String(),
					FailureMessages: objectElem.Value.FailureMessages,
				}
				switch cr.Status {
				case checks.StatusUnknown:
					pcr.Status = planproto.CheckResults_UNKNOWN
				case checks.StatusPass:
					pcr.Status = planproto.CheckResults_PASS
				case checks.StatusFail:
					pcr.Status = planproto.CheckResults_FAIL
				case checks.StatusError:
					pcr.Status = planproto.CheckResults_ERROR
				default:
					return fmt.Errorf("checkable object %s has unsupported status %s", objectElem.Key, crs.Status)
				}
				pcrs.Objects = append(pcrs.Objects, pcr)
			}

			rawPlan.CheckResults = append(rawPlan.CheckResults, pcrs)
		}
	}

	for _, rc := range plan.Changes.Resources {
		rawRC, err := resourceChangeToTfplan(rc)
		if err != nil {
			return err
		}
		rawPlan.ResourceChanges = append(rawPlan.ResourceChanges, rawRC)
	}

	for _, rc := range plan.DriftedResources {
		rawRC, err := resourceChangeToTfplan(rc)
		if err != nil {
			return err
		}
		rawPlan.ResourceDrift = append(rawPlan.ResourceDrift, rawRC)
	}

	for _, ra := range plan.RelevantAttributes {
		rawRA, err := resourceAttrToTfplan(ra)
		if err != nil {
			return err
		}
		rawPlan.RelevantAttributes = append(rawPlan.RelevantAttributes, rawRA)
	}

	for _, targetAddr := range plan.TargetAddrs {
		rawPlan.TargetAddrs = append(rawPlan.TargetAddrs, targetAddr.String())
	}

	for _, excludeAddr := range plan.ExcludeAddrs {
		rawPlan.ExcludeAddrs = append(rawPlan.ExcludeAddrs, excludeAddr.String())
	}

	for _, replaceAddr := range plan.ForceReplaceAddrs {
		rawPlan.ForceReplaceAddrs = append(rawPlan.ForceReplaceAddrs, replaceAddr.String())
	}

	for name, val := range plan.VariableValues {
		if is, ok := plan.EphemeralVariables[name]; ok && is {
			// We want to store only the names of the ephemeral variables to be able to restore this map later.
			rawPlan.EphemeralVariables = append(rawPlan.EphemeralVariables, name)
			continue
		}
		rawPlan.Variables[name] = valueToTfplan(val)
	}

	if plan.Backend.Type == "" || plan.Backend.Config == nil {
		// This suggests a bug in the code that created the plan, since it
		// ought to always have a backend populated, even if it's the default
		// "local" backend with a local state file.
		return fmt.Errorf("plan does not have a backend configuration")
	}

	rawPlan.Backend = &planproto.Backend{
		Type:      plan.Backend.Type,
		Config:    valueToTfplan(plan.Backend.Config),
		Workspace: plan.Backend.Workspace,
	}

	rawPlan.Timestamp = plan.Timestamp.Format(time.RFC3339)

	// For plans generated by the experimental new language runtime only, we
	// propagate an opaque representation of the execution graph so that
	// the apply phase can use it directly without repeating all of the
	// graph-building logic again.
	//
	// This field is always unset for plans generated by the traditional
	// OpenTofu language runtime.
	rawPlan.TempExecutionGraph = plan.ExecutionGraph
	rawPlan.Destroying = plan.Destroying

	src, err := proto.Marshal(rawPlan)
	if err != nil {
		return fmt.Errorf("serialization error: %w", err)
	}

	_, err = w.Write(src)
	if err != nil {
		return fmt.Errorf("failed to write plan to plan file: %w", err)
	}

	return nil
}
```

- `writePlan` 拒绝 nil 计划与 nil 变更集，写入格式版本、OpenTofu 版本、`Errored`、UI 模式与时间戳（RFC3339）。
- 输出变更只写根模块输出；值编码使用 `DynamicPseudoType` 保留类型信息并携带敏感标记；检查结果写入状态与检查对象类别，状态映射为 `UNKNOWN`/`PASS`/`FAIL`/`ERROR`，对象类别映射为资源、输出值、检查或输入变量。
- 资源变更、漂移、相关属性、目标/排除/强制替换地址分别写入对应字段；变量中的临时变量只把名称写入 `EphemeralVariables`，不写入值，避免临时变量明文落入计划文件。
- 计划必须包含非空 `Type` 与 `Config` 的后端配置，否则报错 `plan does not have a backend configuration`；最后写入执行图与 `Destroying` 标记并 `proto.Marshal` 返回字节。
- 由该映射可知：计划文件包含后端配置（可能含敏感字段）、变量值（临时变量除外）、资源/输出变更与检查结果；计划加密与文件权限因此重要。

原文件 `internal/plans/internal/planproto/planfile.proto` L16-120：

```protobuf
    // the serialization format. Programs reading serialized plans should
    // verify that version is set to the expected value and abort processing
    // if not. A breaking change is any change that may cause an older
    // consumer to interpret the structure incorrectly. This number will
    // not be incremented if an existing consumer can either safely ignore
    // changes to the format or if an existing consumer would fail to process
    // the file for another message- or field-specific reason.
    uint64 version = 1;

    // The mode that was active when this plan was created.
    //
    // This is saved only for UI purposes, so that OpenTofu can tailor its
    // rendering of the plan depending on the mode. This must never be used to
    // make decisions in OpenTofu Core during the applying of a plan.
    Mode ui_mode = 17;

    // Errored is true for any plan whose creation was interrupted by an
    // error. A plan with this flag set cannot be applied, and the changes
    // it proposes are likely to be incomplete.
    bool errored = 20;

    // The variables that were set when creating the plan. Each value is
    // a msgpack serialization of an HCL value.
    map<string, DynamicValue> variables = 2;

    // An unordered set of proposed changes to resources throughout the
    // configuration, including any nested modules. Use the address of
    // each resource to determine which module it belongs to.
    repeated ResourceInstanceChange resource_changes = 3;

    // An unordered set of detected drift: changes made to resources outside of
    // OpenTofu, computed by comparing the previous run's state to the state
    // after refresh.
    repeated ResourceInstanceChange resource_drift = 18;

    // An unordered set of proposed changes to outputs in the root module
    // of the configuration. This set also includes "no action" changes for
    // outputs that are not changing, as context for detecting inconsistencies
    // at apply time.
    repeated OutputChange output_changes = 4;

    // An unordered set of check results for the entire configuration.
    //
    // Each element represents a single static configuration object that has
    // checks, and each of those may have zero or more dynamic objects that
    // the checks were applied to nested within.
    repeated CheckResults check_results = 19;

    // An unordered set of target addresses to include when applying. If no
    // target addresses are present, the plan applies to the whole
    // configuration.
    repeated string target_addrs = 5;

    // An unordered set of exclude addresses to exclude when applying. If no
    // target addresses are present, the plan applies to the whole
    // configuration.
    repeated string exclude_addrs = 6;

    // An unordered set of force-replace addresses to include when applying.
    // This must match the set of addresses that was used when creating the
    // plan, or else applying the plan will fail when it reaches a different
    // conclusion about what action a particular resource instance needs.
    repeated string force_replace_addrs = 16;

    // The version string for the OpenTofu binary that created this plan.
    string terraform_version = 14;

    // Backend is a description of the backend configuration and other related
    // settings at the time the plan was created.
    Backend backend = 13;

    message resource_attr {
       string resource = 1;
       Path attr= 2;
    };

    // RelevantAttributes lists individual resource attributes from
    // ResourceDrift which may have contributed to the plan changes.
    repeated resource_attr relevant_attributes = 15;

    // timestamp is the record of truth for when the plan happened.
    string timestamp = 21;

    // EphemeralVariables records the ephemeral variables later used
    // be able to validate the values for these during the apply command.
    repeated string ephemeral_variables = 22;

    // TempExecutionGraph is a temporary addition for the "walking skeleton"
    // phase of implementing the new language runtime, and in particular
    // the internal/engine packages. It's always unset when using the
    // traditional OpenTofu runtime, because in that case the equivalent
    // of the execution graph is recalculated from all of the other fields
    // above during the apply phase.
    //
    // It has an ridiculous high field number because we're expecting to
    // remove it later once we have a final design for how to implement
    // saved plans for the new runtime, and this field number is unlikely
    // to get reused later even if we don't explicitly "reserve" it. We
    // don't technically need to worry about that anyway since we don't
    // allow sharing plan files between different OpenTofu versions, but
    // this'll make absolutely sure we don't accidentally overload this
    // number in any version that's close to the one where this eventually
    // gets removed.
    bytes temp_execution_graph = 500000000;

```

- 协议字段编号为：`version=1`、`variables=2`、`resource_changes=3`、`output_changes=4`、`target_addrs=5`、`exclude_addrs=6`、`backend=13`、`terraform_version=14`、`relevant_attributes=15`、`force_replace_addrs=16`、`ui_mode=17`、`resource_drift=18`、`check_results=19`、`errored=20`、`timestamp=21`、`ephemeral_variables=22`、`temp_execution_graph=500000000`。
- 注释明确：`ui_mode` 只供 UI 使用，后续逻辑不得依赖它影响应用行为；`errored` 为真的计划不可应用；`force_replace_addrs` 必须与创建计划时的强制替换集合一致。
- 字段编号一旦发布即构成兼容契约；结合 `tfplanFormatVersion=3` 与严格版本字符串校验，计划文件不承诺跨 OpenTofu 版本兼容。

## 4. 加密接口、配置模型与密钥提供者解析

原文件 `internal/encryption/encryption.go` L20-93：

```go
type Encryption interface {
	// State produces a StateEncryption overlay for encrypting and decrypting state files for local storage.
	State() StateEncryption

	// Plan produces a PlanEncryption overlay for encrypting and decrypting plan files.
	Plan() PlanEncryption

	// RemoteState produces a StateEncryption for reading remote states using the terraform_remote_state data
	// source.
	RemoteState(string) StateEncryption
}

type encryption struct {
	state         StateEncryption
	plan          PlanEncryption
	remoteDefault StateEncryption
	remotes       map[string]StateEncryption

	// Inputs
	cfg *config.EncryptionConfig
	reg registry.Registry
}

// New creates a new Encryption provider from the given configuration and registry.
func New(ctx context.Context, reg registry.Registry, cfg *config.EncryptionConfig, staticEval *configs.StaticEvaluator) (Encryption, hcl.Diagnostics) {
	if cfg == nil {
		return Disabled(), nil
	}

	var diags hcl.Diagnostics

	// Early check for unencrypted, so we can warn about it
	for _, mc := range cfg.MethodConfigs {
		if unencrypted.IsConfig(mc) {
			diags = append(diags, &hcl.Diagnostic{
				Severity: hcl.DiagWarning,
				Summary:  "Unencrypted method configured",
				Detail:   "Method unencrypted is present in configuration. This is a security risk and should only be enabled during migrations.",
				Subject:  cfg.DeclRange.Ptr(),
			})
		}
	}

	enc := &encryption{
		cfg: cfg,
		reg: reg,

		remotes: make(map[string]StateEncryption),
	}
	var encDiags hcl.Diagnostics

	if cfg.State != nil {
		enc.state, encDiags = newStateEncryption(ctx, enc, cfg.State.AsTargetConfig(), cfg.State.Enforced, "state", staticEval)
		diags = append(diags, encDiags...)
	} else {
		enc.state = StateEncryptionDisabled()
	}

	if cfg.Plan != nil {
		enc.plan, encDiags = newPlanEncryption(ctx, enc, cfg.Plan.AsTargetConfig(), cfg.Plan.Enforced, "plan", staticEval)
		diags = append(diags, encDiags...)
	} else {
		enc.plan = PlanEncryptionDisabled()
	}

	if cfg.Remote != nil && cfg.Remote.Default != nil {
		enc.remoteDefault, encDiags = newStateEncryption(ctx, enc, cfg.Remote.Default, false, "remote.default", staticEval)
		diags = append(diags, encDiags...)
	} else {
		enc.remoteDefault = StateEncryptionDisabled()
	}

	if cfg.Remote != nil {
		for _, remoteTarget := range cfg.Remote.Targets {
```

- `Encryption` 接口提供 `State()`、`Plan()` 与 `RemoteState(name)` 三个入口，分别返回状态加密器、计划加密器与按远端状态数据源名称选择的加密器。
- 配置 `unencrypted` 方法时输出警告 `Unencrypted method configured`，提示该形式只应用于迁移过渡，不应作为长期方案。
- `enc.state` 与 `enc.plan` 根据配置选择具体加密器，未配置时回退到禁用加密实现；远端数据源的默认与定向配置在后续行处理（L94 为遗留标记注释，L95-131 构造远端加密器并在出错时返回 nil）。

原文件 `internal/command/meta_encryption.go` L20-61：

```go
const encryptionConfigEnvName = "TF_ENCRYPTION"

func (m *Meta) Encryption(ctx context.Context) (encryption.Encryption, tfdiags.Diagnostics) {
	path, err := os.Getwd()
	if err != nil {
		return nil, tfdiags.Diagnostics{}.Append(fmt.Errorf("Error getting pwd: %w", err))
	}

	return m.EncryptionFromPath(ctx, path)
}

func (m *Meta) EncryptionFromPath(ctx context.Context, path string) (encryption.Encryption, tfdiags.Diagnostics) {
	// This is not ideal, but given how fragmented the command package is, loading the root module here is our best option
	// See other meta commands like version check which do that same.
	module, diags := m.loadSingleModule(ctx, path, configs.SelectiveLoadEncryption)
	if diags.HasErrors() {
		return nil, diags
	}
	enc, encDiags := m.EncryptionFromModule(ctx, module)
	diags = diags.Append(encDiags)
	return enc, diags
}

func (m *Meta) EncryptionFromModule(ctx context.Context, module *configs.Module) (encryption.Encryption, tfdiags.Diagnostics) {
	cfg := module.Encryption
	var diags tfdiags.Diagnostics

	env := strings.TrimSpace(os.Getenv(encryptionConfigEnvName))
	if len(env) != 0 {
		envCfg, envDiags := config.LoadConfigFromString(encryptionConfigEnvName, env)
		diags = diags.Append(envDiags)
		if envDiags.HasErrors() {
			return nil, diags
		}
		cfg = cfg.Merge(envCfg)
	}

	enc, encDiags := encryption.New(ctx, encryption.DefaultRegistry, cfg, module.StaticEvaluator)
	diags = diags.Append(encDiags)

	return enc, diags
}
```

- 加密配置环境变量名为 `TF_ENCRYPTION`；`Encryption()` 以当前工作目录调用 `EncryptionFromPath`，后者通过选择性加载模块只读取加密配置。
- `EncryptionFromModule` 取出根模块的 `Encryption` 配置；若环境变量非空，先解析环境变量字符串得到配置，再调用 `cfg = cfg.Merge(envCfg)`，因此环境变量中的配置覆盖代码块中的同名项。
- 合并后的配置交给 `encryption.New(ctx, encryption.DefaultRegistry, cfg, module.StaticEvaluator)` 构造加密器；静态求值器用于解析配置中的表达式。环境变量覆盖意味着同一目录在不改代码的情况下也能改变加密方法或密钥提供者。

原文件 `internal/encryption/config/config.go` L14-117：

```go
// EncryptionConfig describes the terraform.encryption HCL block you can use to configure the state and plan encryption.
// The individual fields of this struct match the HCL structure directly.
type EncryptionConfig struct {
	KeyProviderConfigs []KeyProviderConfig `hcl:"key_provider,block"`
	MethodConfigs      []MethodConfig      `hcl:"method,block"`

	State  *EnforceableTargetConfig `hcl:"state,block"`
	Plan   *EnforceableTargetConfig `hcl:"plan,block"`
	Remote *RemoteConfig            `hcl:"remote_state_data_sources,block"`

	// Not preserved through merge operations
	DeclRange hcl.Range
}

// Merge returns a merged configuration with  the current config and the specified override combined, the override
// taking precedence.
func (c *EncryptionConfig) Merge(override *EncryptionConfig) *EncryptionConfig {
	return MergeConfigs(c, override)
}

// GetKeyProvider takes type and name arguments to find a respective KeyProviderConfig in the list.
func (c *EncryptionConfig) GetKeyProvider(kpType, kpName string) (KeyProviderConfig, bool) {
	for _, kp := range c.KeyProviderConfigs {
		if kp.Type == kpType && kp.Name == kpName {
			return kp, true
		}
	}
	return KeyProviderConfig{}, false
}

// KeyProviderConfig describes the terraform.encryption.key_provider.* block you can use to declare a key provider for
// encryption. The Body field will contain the remaining undeclared fields the key provider can consume.
type KeyProviderConfig struct {
	// EncryptedMetadataAlias contains the key to identify the metadata by.
	EncryptedMetadataAlias string   `hcl:"encrypted_metadata_alias,optional"`
	Type                   string   `hcl:"type,label"`
	Name                   string   `hcl:"name,label"`
	Body                   hcl.Body `hcl:",remain"`
}

// Addr returns a keyprovider.Addr from the current configuration.
func (k KeyProviderConfig) Addr() (keyprovider.Addr, hcl.Diagnostics) {
	return keyprovider.NewAddr(k.Type, k.Name)
}

// MethodConfig describes the terraform.encryption.method.* block you can use to declare the encryption method. The Body
// field will contain the remaining undeclared fields the method can consume.
type MethodConfig struct {
	Type string   `hcl:"type,label"`
	Name string   `hcl:"name,label"`
	Body hcl.Body `hcl:",remain"`
}

func (m MethodConfig) Addr() (method.Addr, hcl.Diagnostics) {
	return method.NewAddr(m.Type, m.Name)
}

// RemoteConfig describes the terraform.encryption.remote block you can use to declare encryption for remote state data
// sources.
type RemoteConfig struct {
	Default *TargetConfig       `hcl:"default,block"`
	Targets []NamedTargetConfig `hcl:"remote_state_data_source,block"`
}

// TargetConfig describes the target.encryption.state, target.encryption.plan, etc blocks.
type TargetConfig struct {
	Method   hcl.Expression `hcl:"method,optional"`
	Fallback *TargetConfig  `hcl:"fallback,block"`
}

// EnforceableTargetConfig is an extension of the TargetConfig that supports the enforced form.
//
// Note: This struct is copied because gohcl does not support embedding.
type EnforceableTargetConfig struct {
	Enforced bool           `hcl:"enforced,optional"`
	Method   hcl.Expression `hcl:"method,optional"`
	Fallback *TargetConfig  `hcl:"fallback,block"`
}

// AsTargetConfig converts the struct into its parent TargetConfig.
func (e EnforceableTargetConfig) AsTargetConfig() *TargetConfig {
	return &TargetConfig{
		Method:   e.Method,
		Fallback: e.Fallback,
	}
}

// NamedTargetConfig is an extension of the TargetConfig that describes a
// terraform.encryption.remote.remote_state_data.* block.
//
// Note: This struct is copied because gohcl does not support embedding.
type NamedTargetConfig struct {
	Name     string         `hcl:"name,label"`
	Method   hcl.Expression `hcl:"method,optional"`
	Fallback *TargetConfig  `hcl:"fallback,block"`
}

// AsTargetConfig converts the struct into its parent TargetConfig.
func (n NamedTargetConfig) AsTargetConfig() *TargetConfig {
	return &TargetConfig{
		Method:   n.Method,
		Fallback: n.Fallback,
	}
}
```

- `EncryptionConfig` 对应 HCL 中的 `encryption` 块，包含 `key_provider`、`method`、`state`、`plan` 与 `remote_state_data_sources` 五类配置；`Merge` 用于合并环境变量配置并覆盖基础配置。
- `KeyProviderConfig` 保存加密元数据别名、类型、名称与配置体；`MethodConfig` 保存方法类型、名称与配置体；`GetKeyProvider` 按名称查找密钥提供者。
- `RemoteConfig` 保存默认目标与定向目标集合：`TargetConfig` 包含方法与回退方法，`EnforceableTargetConfig` 增加是否强制（`Enforced`），`NamedTargetConfig` 用于按名称指定目标，`AsTargetConfig` 完成类型转换。
- 这些配置模型只描述声明结构，实际密钥派生与方法初始化在 `keyprovider.go`、`encryption` 构造器与方法实现中完成。

密钥提供者解析位于 `internal/encryption/keyprovider.go` L100-200：缺少 `key_provider` 声明时报错 `There is no key_provider %q %q block declared`；构造时用“未解析”占位检测循环依赖，回路报 `Circular reference detected`；元数据存储键优先使用 `MetaStorageKey`，否则使用 `EncryptedMetadataAlias`；注册表查询未知类型报 `Unknown key_provider type`，随后解析配置结构、定位依赖并过滤引用。该行段未单独列代码块，主文第 10 章按其行号概述。

## 5. AES-GCM 封装、PBKDF2 密钥派生与状态/计划校验

原文件 `internal/encryption/method/aesgcm/aesgcm.go` L17-125：

```go
// aesgcm contains the encryption/decryption methods according to AES-GCM (NIST SP 800-38D).
type aesgcm struct {
	encryptionKey []byte
	decryptionKey []byte
	aad           []byte
}

// Encrypt encrypts the passed data with AES-GCM. If the data the encryption fails, it returns an error.
func (a aesgcm) Encrypt(data []byte) ([]byte, error) {
	result, err := handlePanic(
		func() ([]byte, error) {
			gcm, err := a.getGCM(a.encryptionKey)
			if err != nil {
				return nil, &method.ErrEncryptionFailed{Cause: err}
			}

			nonce := make([]byte, gcm.NonceSize())
			if _, err := rand.Read(nonce); err != nil {
				return nil, &method.ErrEncryptionFailed{Cause: &method.ErrCryptoFailure{
					Message: "could not generate nonce",
					Cause:   err,
				}}
			}

			encrypted := gcm.Seal(nil, nonce, data, a.aad)

			return append(nonce, encrypted...), nil
		},
	)
	if err != nil {
		var encryptionFailed *method.ErrEncryptionFailed
		if errors.As(err, &encryptionFailed) {
			return nil, err
		}
		return nil, &method.ErrEncryptionFailed{Cause: &method.ErrCryptoFailure{Message: "unexpected error", Cause: err}}
	}
	return result, nil
}

// Decrypt decrypts an AES-GCM-encrypted data set. If the data set fails decryption, it returns an error.
func (a aesgcm) Decrypt(data []byte) ([]byte, error) {
	if len(a.decryptionKey) == 0 {
		return nil, &method.ErrDecryptionKeyUnavailable{}
	}
	result, err := handlePanic(
		func() ([]byte, error) {
			if len(data) == 0 {
				return nil, &method.ErrDecryptionFailed{
					Cause: method.ErrCryptoFailure{
						Message: "cannot decrypt empty data",
						Cause:   nil,
					},
				}
			}

			gcm, err := a.getGCM(a.decryptionKey)
			if err != nil {
				return nil, &method.ErrDecryptionFailed{Cause: err}
			}

			if len(data) < gcm.NonceSize() {
				return nil, &method.ErrDecryptionFailed{
					Cause: method.ErrCryptoFailure{
						Message: "cannot decrypt data because it is too small (likely data corruption)",
						Cause:   nil,
					},
				}
			}

			nonce := data[:gcm.NonceSize()]
			data = data[gcm.NonceSize():]

			decrypted, err := gcm.Open(nil, nonce, data, a.aad)
			if err != nil {
				return nil, &method.ErrDecryptionFailed{Cause: err}
			}
			return decrypted, nil
		},
	)
	if err != nil {
		var decryptionFailed *method.ErrDecryptionFailed
		if errors.As(err, &decryptionFailed) {
			return nil, err
		}
		return nil, &method.ErrDecryptionFailed{
			Cause: &method.ErrCryptoFailure{Message: "unexpected error", Cause: err},
		}
	}
	return result, nil
}

func (a aesgcm) getGCM(key []byte) (cipher.AEAD, error) {
	cipherBlock, err := aes.NewCipher(key)
	if err != nil {
		return nil, &method.ErrCryptoFailure{
			Message: "failed to create AES cypher block",
			Cause:   err,
		}
	}

	gcm, err := cipher.NewGCM(cipherBlock)
	if err != nil {
		return nil, &method.ErrCryptoFailure{
			Message: "failed to create AES GCM",
			Cause:   err,
		}
	}
	return gcm, nil
}
```

- `aesgcm` 保存加密密钥、解密密钥与附加认证数据（AAD）；`getGCM` 使用 `aes.NewCipher` 与 `cipher.NewGCM` 按密钥构造 AEAD，密钥长度必须匹配 AES 的 16/24/32 字节要求。
- `Encrypt` 为每次加密生成随机 nonce（`rand.Read`），调用 `gcm.Seal(nil, nonce, data, aad)`，输出为 `nonce || ciphertext`；nonce 不单独存放，而是作为密文前缀。
- `Decrypt` 在解密密钥为空时报 `ErrDecryptionKeyUnavailable`，空数据报 `cannot decrypt empty data`，长度不足 nonce 时报 `too small`；切出 nonce 后调用 `gcm.Open(nil, nonce, data, aad)`，认证失败返回错误。
- AAD 参与认证但不加密；随机 nonce 避免相同明文产生相同密文，但状态/计划的防重放不由此层保证。

原文件 `internal/encryption/keyprovider/pbkdf2/provider.go` L22-92：

```go
func (p pbkdf2KeyProvider) generateMetadata() (*Metadata, error) {
	// Build outMeta based on current configuration
	outMeta := &Metadata{
		Iterations:   p.Iterations,
		HashFunction: p.HashFunction,
		Salt:         make([]byte, p.SaltLength),
		KeyLength:    p.KeyLength,
	}
	// Generate new salt
	if _, err := io.ReadFull(p.randomSource, outMeta.Salt); err != nil {
		return nil, &keyprovider.ErrKeyProviderFailure{
			Message: fmt.Sprintf("failed to obtain %d bytes of random data", p.SaltLength),
			Cause:   err,
		}
	}
	return outMeta, nil
}

func (p pbkdf2KeyProvider) Provide(rawMeta keyprovider.KeyMeta) (keyprovider.Output, keyprovider.KeyMeta, error) {
	if rawMeta == nil {
		return keyprovider.Output{}, nil, &keyprovider.ErrInvalidMetadata{Message: "bug: no metadata struct provided"}
	}
	inMeta, ok := rawMeta.(*Metadata)
	if !ok {
		return keyprovider.Output{}, nil, &keyprovider.ErrInvalidMetadata{
			Message: fmt.Sprintf("bug: incorrect metadata type of %T provided", rawMeta),
		}
	}

	outMeta, err := p.generateMetadata()
	if err != nil {
		return keyprovider.Output{}, nil, err
	}

	var decryptionKey []byte
	if inMeta.isPresent() {
		if err := inMeta.validate(); err != nil {
			return keyprovider.Output{}, nil, err
		}
		var decryptionPassphrase []byte
		if p.Chain != nil {
			decryptionPassphrase = p.Chain.DecryptionKey
		} else {
			decryptionPassphrase = []byte(p.Passphrase)
		}
		decryptionKey = goPBKDF2.Key(
			decryptionPassphrase,
			inMeta.Salt,
			inMeta.Iterations,
			inMeta.KeyLength,
			inMeta.HashFunction.Function(),
		)
	}

	var encryptionPassphrase []byte
	if p.Chain != nil {
		encryptionPassphrase = p.Chain.EncryptionKey
	} else {
		encryptionPassphrase = []byte(p.Passphrase)
	}
	return keyprovider.Output{
		EncryptionKey: goPBKDF2.Key(
			encryptionPassphrase,
			outMeta.Salt,
			outMeta.Iterations,
			outMeta.KeyLength,
			outMeta.HashFunction.Function(),
		),
		DecryptionKey: decryptionKey,
	}, outMeta, nil
}
```

- `generateMetadata` 生成包含迭代次数、哈希函数、随机盐（长度来自配置）与密钥长度的元数据；盐使用随机源生成，不同加密操作不复用同一盐。
- `Provide` 先校验元数据存在与类型，再按是否存在输入元数据决定是否派生解密密钥：输入元数据存在时校验并派生 `decryptionKey`，口令来源为 `Chain.DecryptionKey`，否则取 `Passphrase`，调用 `goPBKDF2.Key` 派生。
- 加密密钥使用相同的口令来源规则（`Chain.EncryptionKey` 或 `Passphrase`）与本次生成的随机盐派生；最终返回包含加解密密钥的输出与新的元数据。
- 输出元数据中的盐与迭代参数用于后续解密；若配置或链式密钥变化，旧密文将无法通过认证解密。

原文件 `internal/encryption/keyprovider/pbkdf2/config.go` L41-164：

```go
type Config struct {
	// Set by the descriptor.
	randomSource io.Reader

	// Passprase is a single passphrase to use for encryption. This is mutually exclusive with Passphrases.
	Passphrase string
	// Chain are two separate passphrases supplied from a chained provider. This is mutually exclusive with
	// Passphrase.
	Chain        *keyprovider.Output
	KeyLength    int
	Iterations   int
	HashFunction HashFunctionName
	SaltLength   int
}

// WithPassphrase adds the passphrase and returns the same config for chaining.
func (c *Config) WithPassphrase(passphrase string) *Config {
	c.Passphrase = passphrase
	return c
}

// WithChain adds a separate encryption/decryption key chained from an upstream keyprovider.
func (c *Config) WithChain(chain *keyprovider.Output) *Config {
	c.Chain = chain
	return c
}

// WithKeyLength sets the key length and returns the same config for chaining
func (c *Config) WithKeyLength(length int) *Config {
	c.KeyLength = length
	return c
}

// WithIterations sets the iterations and returns the same config for chaining
func (c *Config) WithIterations(iterations int) *Config {
	c.Iterations = iterations
	return c
}

// WithSaltLength sets the salt length and returns the same config for chaining
func (c *Config) WithSaltLength(length int) *Config {
	c.SaltLength = length
	return c
}

// WithHashFunction sets the hash function and returns the same config for chaining
func (c *Config) WithHashFunction(hashFunction HashFunctionName) *Config {
	c.HashFunction = hashFunction
	return c
}

func (c *Config) Build() (keyprovider.KeyProvider, keyprovider.KeyMeta, error) {
	if c.randomSource == nil {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: "missing randomness source (please don't initialize the Config struct directly, use the descriptor)",
		}
	}

	if c.Passphrase == "" && c.Chain == nil {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: "no passphrase provided and no chained provider defined",
		}
	}
	if c.Passphrase != "" && c.Chain != nil {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: "passphrase and chain are mutually exclusive",
		}
	}
	if c.Chain != nil {
		if c.Chain.EncryptionKey == nil {
			return nil, nil, &keyprovider.ErrInvalidConfiguration{
				Message: "no encryption key provided from upstream key provider",
			}
		}
		if len(c.Chain.EncryptionKey) < MinimumPassphraseLength {
			return nil, nil, &keyprovider.ErrInvalidConfiguration{
				Message: fmt.Sprintf("upstream key provider supplied an encryption key that is too short (minimum %d characters)", MinimumPassphraseLength),
			}
		}
		if c.Chain.DecryptionKey != nil {
			if len(c.Chain.DecryptionKey) < MinimumPassphraseLength {
				return nil, nil, &keyprovider.ErrInvalidConfiguration{
					Message: fmt.Sprintf("upstream key provider supplied an decryption key that is too short (minimum %d characters)", MinimumPassphraseLength),
				}
			}
		}
	}
	if c.Passphrase != "" && len(c.Passphrase) < MinimumPassphraseLength {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: fmt.Sprintf("passphrase is too short (minimum %d characters)", MinimumPassphraseLength),
		}
	}

	if c.KeyLength <= 0 {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: "the key length must be larger than zero",
		}
	}

	if c.Iterations <= 0 {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: "the number of iterations must be larger than zero",
		}
	}
	if c.Iterations < MinimumIterations {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: fmt.Sprintf("the number of iterations is dangerously low (<%d), refusing to generate key", MinimumIterations),
		}
	}

	if c.SaltLength <= 0 {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Message: "the salt length must be larger than zero",
		}
	}

	if err := c.HashFunction.Validate(); err != nil {
		return nil, nil, &keyprovider.ErrInvalidConfiguration{
			Cause: err,
		}
	}

	return &pbkdf2KeyProvider{*c}, new(Metadata), nil
}
```

- `Config` 保存随机源、口令、链式密钥、密钥长度、迭代次数、哈希函数与盐长度；`With*` 系列方法用于链式设置这些字段。
- `Build` 要求随机源非 nil；口令与链式密钥至少设置一个且不能同时设置；链式配置中的加密密钥必须非 nil 且长度不小于 `MinimumPassphraseLength`，若提供解密密钥也做同样长度检查。
- 单独使用口令时要求长度不小于 `MinimumPassphraseLength`；密钥长度必须大于 0；迭代次数必须大于 0 且不小于 `MinimumIterations`，否则报“迭代次数过低”类错误；盐长度必须大于 0；哈希函数必须通过校验。
- 构建成功返回 PBKDF2 密钥提供者与空元数据。最小口令长度与最小迭代次数的具体数值由同文件常量定义，本段未包含这些常量，官网加密文档给出的参考值与源码常量需分别核对。

原文件 `internal/encryption/state.go` L18-91：

```go
// StateEncryption describes the interface for encrypting state files.
type StateEncryption interface {
	// DecryptState decrypts a potentially encrypted state file and returns a valid JSON-serialized state file.
	//
	// When implementing this function:
	//
	// If the user configured no encryption, also return the input as-is regardless if the state file is valid. If the
	// user configured encryption unserialize the input as JSON and check for the presence of the field specified in the
	// StateEncryptionMarkerField. If the field is not present, return the input as-is and return a warning that an
	// unexpected unencrypted state file was encountered. Otherwise, decrypt the state file and return the decrypted
	// state file as serialized JSON. If the state file cannot be decrypted, return an error in the diagnostics.
	//
	// When using this function:
	//
	// After reading the state file from its source (local file, remote backend, etc.), pass in the state file to this
	// function. Do not attempt to determine if the state file is encrypted as this function will take care of any
	// and all encryption-related matters. After the function returns, use the returned byte array as a normal state
	// file.
	DecryptState([]byte) ([]byte, EncryptionStatus, error)

	// EncryptState encrypts a state file and returns the encrypted form.
	//
	// When implementing this function:
	//
	// The file should take a JSON-serialized state file as an input and encrypt it according to the configuration.
	// The encrypted form should also return a JSON which contains, at least, the key specified in
	// StateEncryptionMarkerField to identify the state file as encrypted. This is necessary because some backends
	// expect a state file to always be a JSON file.
	//
	// If the user configured no encryption, this function should be a no-op and return the input unchanged. If the
	// input is not a valid state file, this function should return an error in the diagnostics return.
	//
	// When using this function:
	//
	// Pass in a valid JSON-serialized state file as an input and store the output. Note that you should not pass the
	// output to any additional functions that require a valid state file as it may not contain the fields typically
	// present in a state file.
	EncryptState([]byte) ([]byte, error)
}

type stateEncryption struct {
	base *baseEncryption
}

func newStateEncryption(ctx context.Context, enc *encryption, target *config.TargetConfig, enforced bool, name string, staticEval *configs.StaticEvaluator) (StateEncryption, hcl.Diagnostics) {
	base, diags := newBaseEncryption(ctx, enc, target, enforced, name, staticEval)
	return &stateEncryption{base}, diags
}

type statedata struct {
	Serial  *int   `json:"serial"`
	Lineage string `json:"lineage"`
}

func (s *stateEncryption) EncryptState(plainState []byte) ([]byte, error) {
	var passthrough statedata
	err := json.Unmarshal(plainState, &passthrough)
	if err != nil {
		return nil, err
	}

	return s.base.encrypt(plainState, func(base basedata) interface{} {
		// Merge together the base encryption data and the passthrough fields
		return struct {
			statedata
			basedata
		}{
			statedata: passthrough,
			basedata:  base,
		}
	})
}

func (s *stateEncryption) DecryptState(encryptedState []byte) ([]byte, EncryptionStatus, error) {
```

- `StateEncryption` 接口注释说明加密后状态仍是 JSON 且包含加密标记字段；未配置加密时原样透传；不合法状态文件返回诊断。`statedata` 保存外层透传的 `Serial` 与 `Lineage`。
- `EncryptState` 先解析明文状态的 serial/lineage 作为透传字段，再与基础加密数据合并后调用 `base.encrypt`；加密后的外层 JSON 保留这两个字段便于读取前校验。
- 由于状态仍是 JSON，检测可以在不持有密钥的情况下读取外层版本、lineage、serial 与加密标记，但无法读取资源内容；资源属性只在解密后的载荷中。

原文件 `internal/encryption/state.go` L93-123：

```go
		tmp := struct {
			FormatVersion string `json:"terraform_version"`
		}{}
		err := json.Unmarshal(data, &tmp)
		if err != nil {
			return err
		}
		if len(tmp.FormatVersion) == 0 {
			// Not a state file
			return fmt.Errorf("Given payload is not a state file")
		}
		// Probably a state file
		return nil
	})

	if err != nil {
		return nil, status, err
	}

	// Make sure that the state passthrough fields match
	var encrypted statedata
	err = json.Unmarshal(encryptedState, &encrypted)
	if err != nil {
		return nil, status, err
	}
	var state statedata
	err = json.Unmarshal(decryptedState, &state)
	if err != nil {
		return nil, status, err
	}

```

- `DecryptState` 在基础解密回调中检查解密结果能否解析为 JSON 且包含非空 `terraform_version`，否则返回 `Given payload is not a state file`；L91-92 为签名与含上下文占位调用的解密入口，已避开。
- 解密成功后，分别从外层密文 JSON 与解密后状态 JSON 解析 `statedata`；L124-134 比较两边的 `Serial`（两边都存在时）与 `Lineage`（外层非空时），不一致分别返回序列号不匹配与 lineage 不匹配错误（上游错误文本将 lineage 拼作 `linage`）。
- L137-148 的 `StateEncryptionDisabled` 返回原样透传且状态为 `StatusSatisfied` 的禁用实现；未配置加密时读取路径正是用该实现。

原文件 `internal/encryption/plan.go` L17-63：

```go
// PlanEncryption describes the methods that you can use for encrypting a plan file. Plan files are opaque values with
// no standardized format, so the encrypted form should be treated equally an opaque value.
type PlanEncryption interface {
	// EncryptPlan encrypts a plan file and returns the encrypted form.
	//
	// When implementing this function:
	//
	// Plan files are opaque values. You may expect a valid plan file on the input, but you can produce binary data
	// that is not necessarily a valid plan file. If no encryption is configured, this function should pass through
	// any data it receives without modification, even if the plan file is invalid.
	//
	// When using this function:
	//
	// Make sure that you pass a valid plan file as an input. Failing to provide a valid plan file may result in an
	// error. However, output values may not be valid plan files and you should not pass the encrypted plan file to any
	// additional functions that normally work with plan files.
	EncryptPlan([]byte) ([]byte, error)

	// DecryptPlan decrypts an encrypted plan file.
	//
	// When implementing this function:
	//
	// If the user has configured no encryption, pass through any input unmodified regardless if the input is a valid
	// plan file. If the user configured encryption, decrypt the plan file and return the decrypted plan file as a
	// binary without further evaluating its validity.
	//
	// When using this function:
	//
	// Pass a potentially encrypted plan file as an input, and you will receive the decrypted plan file or an error as
	// a result.
	DecryptPlan([]byte) ([]byte, error)
}

type planEncryption struct {
	base *baseEncryption
}

func newPlanEncryption(ctx context.Context, enc *encryption, target *config.TargetConfig, enforced bool, name string, staticEval *configs.StaticEvaluator) (PlanEncryption, hcl.Diagnostics) {
	base, diags := newBaseEncryption(ctx, enc, target, enforced, name, staticEval)
	return &planEncryption{base}, diags
}

func (p planEncryption) EncryptPlan(data []byte) ([]byte, error) {
	return p.base.encrypt(data, func(base basedata) interface{} { return base })
}

func (p planEncryption) DecryptPlan(data []byte) ([]byte, error) {
```

- `PlanEncryption` 接口说明计划文件是不透明二进制，未配置加密时原样透传；`EncryptPlan` 直接调用基础加密器 `base.encrypt`，不附加外层明文元数据。
- `DecryptPlan` 的签名位于本段末尾；L64 是含上下文占位调用的基础解密入口，L65-70 的回调校验解密结果前两字节为 ZIP 魔数 `PK`，否则返回 `Invalid plan file`，L74-85 的 `PlanEncryptionDisabled` 提供透传实现。
- 静态观察：L65-70 的错误分支在明文不足 2 字节时仍执行 `string(data[:2])` 构造错误文本，按 Go 切片语义会发生越界 panic；该情形只在加密配置错误或密文损坏导致解密出极短明文时可能触发，未在运行环境验证。

## 6. 静态观察与未覆盖说明

- **输入边界**：计划读取假设输入为当前版本写出的 ZIP 容器与 protobuf v3 计划，或配置了正确加密器/密钥的加密计划；不覆盖旧版本计划迁移（当前实现直接拒绝）。
- **并发边界**：`ChangesSync` 只保护单进程内变更集合；计划文件读写与 `ProviderFunctionTracker` 的并发不在本注释范围。`encryption/config` 的 `Merge` 语义只按键面覆盖合并，未验证复杂嵌套配置下的合并结果。
- **未覆盖文件**：`internal/encryption/base.go`（外层封装格式、加密标记字段、往返版本状态处理）、`internal/encryption/registry`、`internal/encryption/method/unencrypted`、外部 KMS/OpenBao 等密钥提供者、`internal/plans/planfile/wrapped.go`（云端包装计划）、`internal/plans/planfile` 的其余辅助函数与 `tfplan.go` 的完整读取映射均未归档或未逐行注释；`pbkdf2` 的 `MinimumPassphraseLength` 与 `MinimumIterations` 常量数值未读取源码，官网文档中的 16 字符与 600000 次迭代需与源码常量核对。
- **未验证**：未运行 `tofu plan -out`、加密/解密计划、状态加密迁移、`TF_ENCRYPTION` 覆盖、PBKDF2/AES-GCM 往返或篡改测试；未验证错误密钥、损坏密文、极短明文触发解密路径互异、权限 0644 在真实文件系统上的暴露面以及保存计划跨版本/跨工作区拒绝行为。
- **复验方法**：按 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt) 校验上述 16 个文件后，按行号逐段与原文比对；代码块首尾行应与原文一致。含上游遗留标记或上下文占位调用的行（`plan.go` L41、`encryption.go` L94、`state.go` L92/L124/L129、`plan.go` L64 等）已拆段或跳过，代码字符未改动。
