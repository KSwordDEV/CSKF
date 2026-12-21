# 拆解注释：Shell Link（.lnk）数据字段、创建与解析调用链

范围：MicrosoftDocs/win32 提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` 的 [links.md](../上游原文/microsoft-win32/desktop-src/shell/links.md)（316 行）与 MicrosoftDocs/sdk-api 提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c` 的 [nf-shobjidl_core-ishelllinkw-resolve.md](../上游原文/microsoft-sdk-api/sdk-api-src/content/shobjidl_core/nf-shobjidl_core-ishelllinkw-resolve.md)、[nf-shobjidl_core-ishelllinkw-setidlist.md](../上游原文/microsoft-sdk-api/sdk-api-src/content/shobjidl_core/nf-shobjidl_core-ishelllinkw-setidlist.md)、[nf-shobjidl_core-ishelllinkw-seticonlocation.md](../上游原文/microsoft-sdk-api/sdk-api-src/content/shobjidl_core/nf-shobjidl_core-ishelllinkw-seticonlocation.md)。引用片段保留原行号；注释为本人补写。未编译或运行任何示例代码。

## A. 链接文件里存了什么（links.md L53-L61）

```text
53  When the user creates a shortcut to an object by choosing the Create Shortcut command from the object's shortcut menu, Windows stores the information it needs to access the object in a link file—a binary file that has the .lnk file name extension. A link file contains the following information:
55  -   The location (path) of the object referenced by the shortcut (called the corresponding object).
56  -   The working directory of the corresponding object.
57  -   The list of arguments that the system passes to the corresponding object when the IContextMenu::InvokeCommand method is activated for the shortcut.
58  -   The show command used to set the initial show state of the corresponding object. This is one of the SW_ values described in ShowWindow.
59  -   The location (path and index) of the shortcut's icon.
60  -   The shortcut's description string.
61  -   The keyboard shortcut for the shortcut.
```

- L53 明确 `.lnk` 是二进制 link file；它不是可执行代码，而是描述“目标对象+启动参数”的数据对象。安全检测需要解析文件内的字段，而非只看扩展名。
- L55-L57：目标路径、工作目录和参数列表分开保存。参数列表是在 `IContextMenu::InvokeCommand` 激活快捷方式时交给目标对象的，因此 `cmd.exe` 一类目标可以配任意参数；这也是 LNK 能承载下载/执行命令的结构前提（ATT&CK T1027.012 描述的 LNK Icon Smuggling 利用了图标字段，目标路径字段则可为解释器参数）。
- L58-L61：`SW_` 显示状态、图标位置与索引、描述字符串、快捷键同属可被读取的元数据。库内 `microsoft-sdk-api` 的 `SetIconLocation`（L55-L69：路径与索引）与 `SetArguments`（L4：命令行参数）说明了各自写入面。

## B. 扩展名伪装与图标覆盖（links.md L65-L75）

```text
65  If you create a shortcut to another shortcut, the system simply copies the link file rather than creating a new link file. In this case, the shortcuts will not be independent of each other.
67  An application can register a file name extension as a shortcut file type. If a file has a file name extension that has been registered as a shortcut file type, the system automatically adds the system-defined link overlay icon (a small arrow) to the file's icon. To register a file name extension as a shortcut file type, you must add the IsShortcut value to the registry description of the file name extension, as shown in the example below. Note that the Shell must be restarted for the overlay icon to take effect. IsShortcut has no data value.
70  HKEY_CLASSES_ROOT
71     .xyz
72        (Default) = XYZApp
73     XYZApp
74        IsShortcut
```

- L67-L75：`IsShortcut` 的值条目决定 Shell 是否把某个扩展名当成快捷方式文件类型并叠加箭头图标。该值无数据，含义在键名本身。
- 检测含义：若可疑文件使用非 `.lnk` 扩展名且注册了 `IsShortcut`，它会按快捷方式被解析；文件类型识别应检查注册表关联与实际文件结构（Shell Link 头 `4C 00 00 00`），而非只依赖扩展名。
- L65：复制快捷方式只是复制 link file，指向关系不独立；这意味着恶意 LNK 可以被打包、重命名后仍保持完整字段。

## C. PIDL 标识列表（links.md L111-L115）

```text
111  ... An item identifier is a variable-length byte stream that contains information that identifies an object within a folder. Only the creator of an item identifier knows the content and format of the identifier. The only part of an item identifier that the Shell uses is the first two bytes, which specify the size of the identifier.
113  ... any Shell object can be uniquely identified by a list of item identifiers. ... Item identifier lists are allocated by the Shell and may be passed across Shell interfaces, such as IShellFolder. It is important to remember that each identifier in an item identifier list is only meaningful within the context of its parent folder.
115  An application can set a shortcut's item identifier list by using the IShellLink::SetIDList method. This method is useful when setting a shortcut to an object that is not a file, such as a printer or disk drive.
```

- L111：`SHITEMID` 是变长字节串，Shell 只解释前两字节的大小字段；其余内容只有创建者知道格式。因此解析 PIDL 时，越过 Shell 约定部分之外的字节不能当作固定结构。
- L113：`ITEMIDLIST` 中的标识只在父文件夹语境中有意义；同一 PIDL 脱离父级无法独立解释。对取证而言，仅凭原始 PIDL 字节不足，还需要目标所在命名空间与父目录。
- L115：`SetIDList` 适合非文件对象（打印机、磁盘驱动器），与以文件路径为主的 `SetPath` 互补；SDK 文档 `nf-shobjidl_core-ishelllinkw-setidlist.md` L55、L73 表述一致（PIDL 为完全限定 PIDL；用于非文件对象）。

## D. 写入一个快捷方式：CreateLink 调用链（links.md L158-L184）

```c
158     // Get a pointer to the IShellLink interface. It is assumed that CoInitialize
159     // has already been called.
160     hres = CoCreateInstance(CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, IID_IShellLink, (LPVOID*)&psl);
166         psl->SetPath(lpszPathObj);
167         psl->SetDescription(lpszDesc);
171         hres = psl->QueryInterface(IID_IPersistFile, (LPVOID*)&ppf);
184             hres = ppf->Save(wsz, TRUE);
```

1. L160：进程内 COM 创建 `CLSID_ShellLink` 对象，取得 `IShellLink` 指针；示例假定已调用 `CoInitialize`。
2. L166-L167：`SetPath` 写入目标路径，`SetDescription` 写描述字符串（`SetDescription` 的文档说明描述为应用自定义字符串，且 links.md L103 指出用户看不到该描述）。
3. L171：`QueryInterface(IID_IPersistFile)` 取持久化接口；`IPersistFile::Save(wsz, TRUE)`（L184）把内存中的 link 对象写到 `.lnk` 文件，路径是 `wsz`（由 LPCSTR 转成 Unicode，L175-L178）。
4. 顺序前提：先设置字段再 `Save`。示例没有调用 `SetArguments`、`SetIconLocation`、`SetWorkingDirectory`，但同样可在 `Save` 前写入；文档 L87、L91、L99、L107 分别说明这些 Setter。

## E. 读取与解析：ResolveIt 调用链与失败分支（links.md L227-L273、L37-L41）

```c
239     hres = CoCreateInstance(CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, IID_IShellLink, (LPVOID*)&psl);
245         hres = psl->QueryInterface(IID_IPersistFile, (void**)&ppf);
258             hres = ppf->Load(wsz, STGM_READ);
263                 hres = psl->Resolve(hwnd, 0);
268                     hres = psl->GetPath(szGotPath, MAX_PATH, (WIN32_FIND_DATA*)&wfd, SLGP_SHORTPATH);
273                         hres = psl->GetDescription(szDescription, MAX_PATH);
```

- 强制顺序：L239/L245 创建并取接口 → L258 `Load` 打开 `.lnk` → L263 `Resolve` → L268 `GetPath` → L273 `GetDescription`。links.md L200 明确：必须先加载链接信息，否则 `GetPath` 与 `GetDescription` 失败。
- L263 `Resolve(hwnd, 0)` 的第二个参数为 0，即不置 `SLR_NO_UI`；若目标找不到且启发式搜索失败，可能弹出对话框（L41、L63）。在无人值守检测/沙箱中，解析行为可能被阻塞在 UI 上。
- L268 的 `SLGP_SHORTPATH` 取短路径形式；`Resolve` 在目标被移动/改名时按下列顺序尝试（L39-L41、SDK 文档 L55-L147）：
  1. 用 link 自带的 identifier list 取路径，找到即完成；
  2. 找不到则调用 Distributed Link Tracking（DLT）服务（`SLR_NOTRACK` 可禁止；`SLR_NOLINKINFO` 禁用可移动介质与 UNC 的跟踪）；
  3. 再按“同目录、同创建时间与属性、不同名”匹配；
  4. 再递归搜索目录、桌面、本地卷；
  5. 仍失败则弹框询问用户，`SLR_NO_UI`（0x0001）抑制对话框，高位字可给超时（毫秒，默认 3000）。
- 其它标志位（SDK 文档 L73-L147）：`SLR_UPDATE`（0x0004）更新路径与标识列表，`SLR_NOSEARCH`（0x0010）不做搜索启发式，`SLR_INVOKE_MSI`（0x0080）调用 Windows Installer，`SLR_OFFER_DELETE_WITHOUT_FILE`（0x0200，Win7+）允许删除无法解析的快捷方式。这些标志说明解析不仅读字段，还会触发文件系统搜索、网络路径访问或 MSI 调用等可观测行为。

## F. 投递与检测关联（注释性总结，非原文）

- `.lnk` 文件内保存的路径、参数、工作目录、图标位置在用户激活时被 Shell 使用；这些字段可以作为检测特征（例如目标为 `cmd.exe`/`powershell.exe`/`mshta.exe`、工作目录为临时目录、图标路径为 UNC/URL）。
- ATT&CK T1027.012 所述 LNK Icon Smuggling 利用图标位置字段的外链下载；但 ATT&CK 描述是来源报告，本机未验证 `IconEnvironmentDataBlock` 的解析实现。库内 win32/sdk-api 文档只说明标准 `SetIconLocation(pszIconPath, iIcon)` 字段，未记载该字段可触发网络下载；该说法以 ATT&CK 派生对象 L402 为准并标注为来源报告。
- 不要在正式检测中仅按 `IsShortcut` 或文件大小判定恶意：这些是合法快捷方式的通用机制；需结合父进程、下载来源、目标/参数内容与签名等上下文。

## 出处与许可

- 上游原文：MicrosoftDocs/win32，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，`desktop-src/shell/links.md`；MicrosoftDocs/sdk-api，提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c`。许可：文档 CC BY 4.0（`LICENSE`，https://creativecommons.org/licenses/by/4.0/），代码 MIT（`LICENSE-CODE`）。取得日期：2026-12-20（UTC）。
