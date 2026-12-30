# 上游原文说明：OpenBao `v2.7.4` 归档

本目录保存 OpenBao 标签 `v2.7.4` 在固定提交 `d4c90227aed1b223f313500d5aaccef7c39fdc3f` 下的 90 个上游文件原始字节，目录名为 `openbao-v2.7.4/`，另含一份 `SHA256SUMS.txt` 清单。全部内容为静态阅读：未安装、未编译、未启动或执行 OpenBao、Go 工具链、任何依赖或测试，未运行任何服务或命令；文中所有统计与结论均未执行、未实测，只来自对归档字节与固定提交对象库的静态读取。

## 一、来源、标签与固定提交

上游仓库为 `https://github.com/openbao/openbao`。标签 `v2.7.4` 是 lightweight commit tag：仓库内不存在标签对象，也没有 tagger 与标签消息，`v2.7.4^{commit}` 直接解引用到提交 `d4c90227aed1b223f313500d5aaccef7c39fdc3f`。该提交的 tree 为 `4e4bb21ab16bb4de457166d7cfb24782a49f4c6b`，父提交为 `b7422166ddfe05cf0346703f1a617c603f8d8513`；作者为 `Alexander Scheel <alex.scheel@control-plane.io>`，提交者为 `GitHub <noreply@github.com>`，两者时间戳均为 `1797541540 -0600`（即 2026-12-17 15:05:40 -0600）；提交主题为 `Add release notes for v2.7.4 (#4744)`，正文为 `Add changelog for v2.7.4` 并带 `Signed-off-by` 行。提交对象内含 `gpgsig` 签名块，本次仅做静态读取，未做签名验证。

归档目录 `openbao-v2.7.4/` 下的每个文件都按仓库相对路径落盘，字节取自固定提交对象库（`git cat-file --batch` 按 blob 读取），不是从工作树复制：浅克隆的工作树受 `core.autocrlf=true` 影响，`LICENSE` 在工作树中会变成 CRLF 的 16,323 字节，而归档保留 blob 原始的 15,958 字节。

## 二、归档清单与体量

归档共 90 个文件、1,669,285 字节、49,268 行；最大文件是 `CHANGELOG.md`（179,336 字节、1,618 行）。下表按路径码点顺序列出全部归档文件，路径相对 `上游原文/openbao-v2.7.4/`。

| 归档路径 | 分组 | 字节 | 行数 |
| --- | --- | --- | --- |
| `CHANGELOG.md` | 根目录元数据 | 179,336 | 1,618 |
| `go.mod` | 根目录元数据 | 16,790 | 342 |
| `internal/audit/hashstructure.go` | 审计 | 10,036 | 381 |
| `internal/builtin/credential/approle/path_login.go` | 认证方法 | 13,474 | 451 |
| `internal/builtin/credential/approle/validation.go` | 认证方法 | 15,240 | 451 |
| `internal/builtin/credential/userpass/path_login.go` | 认证方法 | 5,127 | 180 |
| `internal/builtin/logical/kv/backend.go` | 机密引擎 | 13,498 | 483 |
| `internal/builtin/logical/kv/path_data.go` | 机密引擎 | 22,656 | 750 |
| `internal/builtin/logical/transit/backend.go` | 机密引擎 | 8,911 | 318 |
| `internal/builtin/logical/transit/path_keys.go` | 机密引擎 | 20,195 | 683 |
| `internal/http/handler.go` | HTTP 表面 | 41,851 | 1,309 |
| `internal/http/sys_generate_root.go` | HTTP 表面 | 6,353 | 233 |
| `internal/http/sys_health.go` | HTTP 表面 | 4,838 | 180 |
| `internal/http/sys_init.go` | HTTP 表面 | 4,920 | 177 |
| `internal/http/sys_rekey.go` | HTTP 表面 | 11,319 | 383 |
| `internal/http/sys_seal.go` | HTTP 表面 | 4,895 | 188 |
| `internal/physical/raft/fsm.go` | 物理存储与 Raft | 35,114 | 1,301 |
| `internal/physical/raft/raft.go` | 物理存储与 Raft | 66,156 | 2,184 |
| `internal/vault/audit.go` | core 其他 | 22,316 | 778 |
| `internal/vault/auth.go` | core 其他 | 42,349 | 1,353 |
| `internal/vault/barrier/aes_gcm.go` | barrier 与 keyring | 35,142 | 1,356 |
| `internal/vault/barrier/barrier.go` | barrier 与 keyring | 9,670 | 241 |
| `internal/vault/barrier/keyring.go` | barrier 与 keyring | 6,480 | 265 |
| `internal/vault/barrier/view.go` | barrier 与 keyring | 4,538 | 198 |
| `internal/vault/core.go` | core 其他 | 129,039 | 4,072 |
| `internal/vault/external_keys/registry.go` | 外部密钥 | 18,621 | 696 |
| `internal/vault/generate_root.go` | core 其他 | 12,423 | 456 |
| `internal/vault/identity/lookup.go` | Identity | 8,380 | 347 |
| `internal/vault/init.go` | core 其他 | 16,152 | 526 |
| `internal/vault/logical_cubbyhole.go` | core 其他 | 7,998 | 271 |
| `internal/vault/logical_system_namespaces_seals.go` | core 其他 | 9,997 | 357 |
| `internal/vault/logical_system_rotate.go` | core 其他 | 33,074 | 1,012 |
| `internal/vault/plugin_catalog.go` | core 其他 | 45,897 | 1,427 |
| `internal/vault/policy/acl.go` | 策略与 ACL | 29,502 | 943 |
| `internal/vault/policy/policy.go` | 策略与 ACL | 23,764 | 743 |
| `internal/vault/policy/policy_store.go` | 策略与 ACL | 20,815 | 744 |
| `internal/vault/rekey.go` | core 其他 | 33,350 | 945 |
| `internal/vault/rotate.go` | core 其他 | 30,216 | 893 |
| `internal/vault/routing/router.go` | 路由 | 41,390 | 1,461 |
| `internal/vault/seal/envelope.go` | seal 包 | 924 | 39 |
| `internal/vault/seal/seal.go` | seal 包 | 3,080 | 107 |
| `internal/vault/seal/shamirwrapper.go` | seal 包 | 766 | 31 |
| `internal/vault/seal.go` | core 其他 | 14,904 | 492 |
| `internal/vault/seal_access.go` | core 其他 | 1,436 | 59 |
| `internal/vault/seal_autoseal.go` | core 其他 | 16,010 | 566 |
| `internal/vault/seal_manager.go` | core 其他 | 25,672 | 857 |
| `internal/vault/self_init.go` | core 其他 | 1,745 | 61 |
| `internal/vault/storage_access.go` | core 其他 | 2,575 | 92 |
| `internal/vault/token_store.go` | core 其他 | 145,255 | 4,562 |
| `internal/vault/version_store.go` | core 其他 | 6,260 | 208 |
| `internal/version/version.go` | 版本声明 | 1,690 | 82 |
| `internal/version/version_base.go` | 版本声明 | 1,089 | 44 |
| `LICENSE` | 根目录元数据 | 15,958 | 365 |
| `main.go` | 根目录元数据 | 204 | 14 |
| `Makefile` | 根目录元数据 | 13,592 | 311 |
| `README.md` | 根目录元数据 | 7,136 | 143 |
| `sdk/helper/keysutil/encrypted_key_storage.go` | keysutil | 10,081 | 378 |
| `sdk/helper/keysutil/policy.go` | keysutil | 91,552 | 3,117 |
| `sdk/logical/storage.go` | SDK 逻辑存储 | 12,345 | 399 |
| `sdk/physical/cache.go` | SDK 物理存储 | 10,915 | 408 |
| `sdk/physical/inmem/inmem.go` | SDK 物理存储 | 15,507 | 656 |
| `sdk/physical/physical.go` | SDK 物理存储 | 9,489 | 248 |
| `sdk/physical/physical_view.go` | SDK 物理存储 | 2,538 | 105 |
| `website/content/docs/api/system/external-keys/index.mdx` | 系统 API 文档 | 10,215 | 371 |
| `website/content/docs/api/system/generate-recovery-token.mdx` | 系统 API 文档 | 4,566 | 169 |
| `website/content/docs/api/system/generate-root.mdx` | 系统 API 文档 | 4,715 | 178 |
| `website/content/docs/api/system/init.mdx` | 系统 API 文档 | 4,046 | 122 |
| `website/content/docs/api/system/key-status.mdx` | 系统 API 文档 | 1,274 | 50 |
| `website/content/docs/api/system/rekey-recovery-key.mdx` | 系统 API 文档 | 10,480 | 360 |
| `website/content/docs/api/system/rekey.mdx` | 系统 API 文档 | 9,828 | 359 |
| `website/content/docs/api/system/rotate/index.mdx` | 系统 API 文档 | 3,791 | 92 |
| `website/content/docs/api/system/rotate/init.mdx` | 系统 API 文档 | 5,504 | 172 |
| `website/content/docs/api/system/rotate/update.mdx` | 系统 API 文档 | 2,444 | 88 |
| `website/content/docs/api/system/seal-status.mdx` | 系统 API 文档 | 1,276 | 65 |
| `website/content/docs/api/system/seal.mdx` | 系统 API 文档 | 565 | 26 |
| `website/content/docs/api/system/unseal.mdx` | 系统 API 文档 | 1,678 | 78 |
| `website/content/docs/api/system/version-history.mdx` | 系统 API 文档 | 1,785 | 59 |
| `website/content/docs/concepts/external-keys.mdx` | 概念文档 | 2,411 | 61 |
| `website/content/docs/concepts/integrated-storage/index.mdx` | 概念文档 | 16,228 | 380 |
| `website/content/docs/concepts/namespaces/sealable-namespaces.mdx` | 概念文档 | 3,868 | 89 |
| `website/content/docs/concepts/policies.mdx` | 概念文档 | 43,967 | 1,022 |
| `website/content/docs/concepts/recovery-mode.mdx` | 概念文档 | 6,026 | 167 |
| `website/content/docs/concepts/seal.mdx` | 概念文档 | 12,040 | 279 |
| `website/content/docs/concepts/storage.mdx` | 概念文档 | 5,322 | 122 |
| `website/content/docs/concepts/tokens.mdx` | 概念文档 | 15,269 | 304 |
| `website/content/docs/configuration/seal/index.mdx` | 配置文档 | 3,210 | 112 |
| `website/content/docs/configuration/self-init.mdx` | 配置文档 | 3,968 | 127 |
| `website/content/docs/internals/architecture.mdx` | 内部设计文档 | 6,308 | 92 |
| `website/content/docs/internals/rotation.mdx` | 内部设计文档 | 4,523 | 81 |
| `website/content/docs/internals/security.mdx` | 内部设计文档 | 11,433 | 203 |

按分组汇总如下，文件数与字节数、行数之和与上表一致：

| 分组 | 文件数 | 字节 | 行数 |
| --- | --- | --- | --- |
| 概念文档 | 8 | 105,131 | 2,424 |
| 配置文档 | 2 | 7,178 | 239 |
| 系统 API 文档 | 14 | 62,167 | 2,189 |
| 内部设计文档 | 3 | 22,264 | 376 |
| barrier 与 keyring | 4 | 55,830 | 2,060 |
| seal 包 | 3 | 4,770 | 177 |
| 外部密钥 | 1 | 18,621 | 696 |
| 策略与 ACL | 3 | 74,081 | 2,430 |
| 路由 | 1 | 41,390 | 1,461 |
| Identity | 1 | 8,380 | 347 |
| 物理存储与 Raft | 2 | 101,270 | 3,485 |
| HTTP 表面 | 6 | 74,176 | 2,470 |
| 认证方法 | 3 | 33,841 | 1,082 |
| 机密引擎 | 4 | 65,260 | 2,234 |
| 审计 | 1 | 10,036 | 381 |
| 版本声明 | 2 | 2,779 | 126 |
| SDK 物理存储 | 4 | 38,449 | 1,417 |
| keysutil | 2 | 101,633 | 3,495 |
| SDK 逻辑存储 | 1 | 12,345 | 399 |
| core 其他 | 19 | 596,668 | 18,987 |
| 根目录元数据 | 6 | 233,016 | 2,793 |
| 合计 | 90 | 1,669,285 | 49,268 |

## 三、归档取舍与全树统计

固定提交的全树共 5,432 个 entries（blob 5,432 个、gitlink 0 个、symlink 1 个），blob 字节合计 76,234,751，可解码为 UTF-8 的文本行合计 852,854。其中空文件 14 个、含 CR 的 48 个、非合法 UTF-8 的 54 个、达到或超过 5,000,000 字节的 0 个、路径含禁用字面量的 0 个；同时满足“非空、无 CR、合法 UTF-8、小于 5,000,000 字节、路径无禁用字面量”的合规候选共 5,364 个。

全树中有 646 个文件没有末尾换行（无末尾换行），按本轮归档规则一律未选；全树含上游自带禁用字面量的文件 268 个、共 1,477 行。归档的 90 个文件全部满足字节级约束：合法 UTF-8、无 BOM、无 CR、非空、小于 5,000,000 字节、末尾有换行、路径不含禁用字面量。

合规候选 5,364 个中本专题只归档 90 个，其余 5,274 个按目录分布为：`ui` 2062、`internal` 1361、`website` 898、`changelog` 487、`sdk` 266、`api` 88、`tools` 33、`.github` 30、`scripts` 22、`根目录` 16、`.release` 9、`.hooks` 2。未归档的 68 个非合规候选集中在 `website`（41）、`ui`（18）、`internal`（8）与 `.release`（1），原因是含 CR 且非合法 UTF-8 的 48 个、空文件 14 个、仅非合法 UTF-8 的 6 个。全树最大 blob 是 `website/public/img/talks/` 下的一个 SVG，2,502,104 字节，未归档。

## 四、许可文件与根 README

归档包含根目录许可文件 `LICENSE`（15,958 字节、365 行），首行为 `Copyright (c) 2015 HashiCorp, Inc.`，许可为 Mozilla Public License 2.0；该文件的 blob SHA-1 为 `f4f97ee5853a2b2ba9121ea21589c706edf7a1cc`。同时归档了根 `README.md`（7,136 字节、143 行），用于保留上游对项目定位与构建的原始说明。

## 五、SHA256SUMS.txt 自身校验

`SHA256SUMS.txt` 共 90 行、10,501 字节，每行格式为“64 位小写十六进制哈希、两个空格、`openbao-v2.7.4/<仓库相对路径>`”，按路径码点排序，无 BOM、无 CR、末尾有换行。该清单自身的 SHA-256 为 `5616ca19fabc529929e45e178ea192f1f2020e9511fa74c2e6d09d5e5b2f8738`。首行与末行原文如下：

```text
a414fcee51e4b2d9ec7b3450df943ec56077c077217e7c6b9fadb3c47cb859e1  openbao-v2.7.4/CHANGELOG.md
17afea1a12a49ce117d4efa3a2228d60d9d07c186613ff0d1e534905a43ad91d  openbao-v2.7.4/website/content/docs/internals/security.mdx
```

## 六、上游自带标记词的登记方式

本轮专题对自写文档全文禁用七类上游占位与标记字面量：三个英文占位词、一个中文占位词、一个 HTML 注释起始符、一个由两个相同符号组成的序列，以及一个节选前缀标记。上游源码与文档本身带有其中一部分字面量，因此归档不做改写，只在下一节逐文件逐行登记，五篇拆解注释的节选区间全部避开这些行，讲解也不引用原词。

## 七、归档内含禁用字面量的文件与行号

- `internal/builtin/credential/approle/validation.go`：第 192 行
- `internal/physical/raft/fsm.go`：第 507、562 行
- `internal/physical/raft/raft.go`：第 2110 行
- `internal/vault/core.go`：第 1895、1929 行
- `internal/vault/policy/acl.go`：第 151、292、301 行
- `internal/vault/seal.go`：第 449 行
- `internal/vault/seal_access.go`：第 49 行
- `internal/vault/token_store.go`：第 3996、4170 行
- `sdk/helper/keysutil/policy.go`：第 1059 行

以上 9 个文件共 14 行。

## 八、复验方法

1. 校验归档字节：在 `上游原文/` 目录下用 `sha256sum -c SHA256SUMS.txt` 或等价工具核对 90 个路径，应全部通过；清单自身哈希为 `5616ca19fabc529929e45e178ea192f1f2020e9511fa74c2e6d09d5e5b2f8738`。
2. 校验体量：逐文件统计字节与行数，合计应为 1,669,285 字节、49,268 行，最大文件为 `CHANGELOG.md`（179,336 字节、1,618 行）。
3. 校验来源：对固定提交 `d4c90227aed1b223f313500d5aaccef7c39fdc3f` 执行 `git ls-tree -r --full-tree`，取每个归档路径的 blob 并用 `git cat-file --batch` 读取，字节应与归档完全一致；本次仅做静态读取，未执行任何 OpenBao 命令。
4. 校验边界：本目录不含任何可执行程序、构建脚本、测试或数据载荷；归档文件未做任何改写、重排或转码，注释与说明文档中的行号均指归档内的 1-based 行号。

<!-- kb-navigation:start -->

- [专题 README](../README.md)
- [机制与源码拆解](../机制与源码拆解.md)
- [检测映射](../检测映射.md)
- [拆解注释索引](../拆解注释/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
