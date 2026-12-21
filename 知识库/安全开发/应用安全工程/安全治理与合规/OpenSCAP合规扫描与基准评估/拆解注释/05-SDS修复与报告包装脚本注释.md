# 拆解注释 05：SDS、修复、SCE 与报告包装脚本

本注释围绕源数据流（SDS）组件选择与导出、远端资源与本地文件、SDS 合成与版本识别、修复候选筛选与执行、修复脚本生成、SCE 检查引擎、XSLT 报告转换以及 `oscap-ssh`、`oscap-docker` 包装脚本，节选 27 处上游源码与脚本片段并逐段说明。所有行号均对应固定提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`（标签 `1.4.6`）的仓库相对路径，代码块由构建脚本从 Git blob 原文按闭区间抽取。内容均为静态阅读，未安装、编译或执行 `oscap`、SCE 脚本、远程命令或容器操作，结论未经运行验证。

## 一、源数据流会话：组件选择、依赖导出与远端资源

### 1. SDS 会话结构与创建条件

**节选位置：`src/DS/ds_sds_session.c:45-80`**

```c
struct ds_sds_session {
	struct oscap_source *source;            ///< Source DataStream raw representation
	struct ds_sds_index *index;             ///< Source DataStream index
	char *temp_dir;                         ///< Temp directory managed by the session
	const char *target_dir;                 ///< Target directory for current split
	const char *datastream_id;              ///< ID of selected datastream
	const char *checklist_id;               ///< ID of selected checklist
	const char *checklist_uri;              ///< URI of selected checklist
	struct oscap_htable *component_sources;	///< oscap_source for parsed components
	struct oscap_htable *component_uris;    ///< maps component refs to component URIs
	bool fetch_remote_resources;            ///< Allows loading of external components;
	download_progress_calllback_t progress;	///< Callback to report progress of download.
	const char *local_files;            ///< Path to the directory where local copies of remote components are located
};

/**
 * "null object" for download callback
 */
void download_progress_empty_calllback (bool warning, const char * format, ...) {
	; // no action
}

struct ds_sds_session *ds_sds_session_new_from_source(struct oscap_source *source)
{
	if (oscap_source_get_scap_type(source) != OSCAP_DOCUMENT_SDS) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not create Source DataStream "
				"session: File is not Source DataStream.");
		return NULL;
	}
	struct ds_sds_session *sds_session = (struct ds_sds_session *) calloc(1, sizeof(struct ds_sds_session));
	sds_session->source = source;
	sds_session->component_sources = oscap_htable_new();
	sds_session->component_uris = oscap_htable_new();
	sds_session->progress = download_progress_empty_calllback;
	return sds_session;
}
```

`struct ds_sds_session` 保存原始数据流源、索引、临时目录、目标目录、选中的数据流 ID、清单 ID 与 URI、组件源哈希表、组件引用到 URI 的映射、是否允许拉取远端资源、下载进度回调与本地文件目录。`ds_sds_session_new_from_source` 先确认源类型必须是 `OSCAP_DOCUMENT_SDS`，否则报错返回空；成功后分配会话、保存源、创建两个哈希表并把进度回调设为空的默认回调。会话把同一数据流内解析出的组件按相对路径缓存，是数据流内 XCCDF、OVAL、CPE 共享文档对象的容器。

### 2. 选择清单：按数据流/组件 ID 或基准 ID

**节选位置：`src/DS/ds_sds_session.c:196-236`**

```c
struct oscap_source *ds_sds_session_select_checklist(struct ds_sds_session *session, const char *datastream_id, const char *component_id, const char *benchmark_id)
{
	session->datastream_id = datastream_id;
	session->checklist_id = component_id;

	// We only use benchmark ID if datastream ID and/or component ID were NOT supplied.
	if (!datastream_id && !component_id && benchmark_id) {
		if (ds_sds_index_select_checklist_by_benchmark_id(ds_sds_session_get_sds_idx(session), benchmark_id,
				(const char **) &(session->datastream_id), (const char **) &(session->checklist_id)) != 0) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Failed to locate a datastream with component-ref "
				"that points to a component containing Benchmark with ID '%s'.", benchmark_id);
			return NULL;
		}
	}
	else {
		if (benchmark_id) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Not using benchmark ID ('%s') for component-ref lookup, "
				"datastream ID ('%s') and/or component-ref ID ('%s') were supplied, using them instead.",
				benchmark_id, datastream_id, component_id);
		}

		if (ds_sds_index_select_checklist(ds_sds_session_get_sds_idx(session), (const char **) &(session->datastream_id),
				(const char **) &(session->checklist_id)) != 0) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Failed to locate a datastream with ID matching "
					"'%s' ID and checklist inside matching '%s' ID.",
					datastream_id == NULL ? "<any>" : datastream_id,
					component_id == NULL ? "<any>" : component_id);
			return NULL;
		}
	}
	if (ds_sds_session_register_component_with_dependencies(session, "checklists", session->checklist_id, session->checklist_id) != 0) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not extract %s with all dependencies from datastream.", session->checklist_id);
		return NULL;
	}
	session->checklist_uri = oscap_htable_get(session->component_uris, session->checklist_id);
	struct oscap_source *xccdf = oscap_htable_get(session->component_sources, session->checklist_id);
	if (xccdf == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Internal error: Could not acquire handle to '%s' source.", session->checklist_id);
	}
	return xccdf;
}
```

`ds_sds_session_select_checklist` 保存数据流 ID 与组件 ID；只有当两者都未提供而提供了基准 ID 时，才调用 `ds_sds_index_select_checklist_by_benchmark_id` 按基准 ID 反查；否则调用 `ds_sds_index_select_checklist` 按给定条件匹配（允许通配）。若同时提供基准 ID 与数据流/组件 ID，会警告忽略基准 ID。选定后注册 `checklists` 容器中的清单及其依赖，目标文件名为清单 ID，并从缓存取 URI 与源对象返回；注册或取源失败返回空。这一优先级规则决定多数据流包中实际被评估的 XCCDF 清单。

### 3. 组件引用解析与目标文件名分派

**节选位置：`src/DS/ds_sds_session.c:304-338`**

```c
int ds_sds_session_register_component_with_dependencies(struct ds_sds_session *session, const char *container_name, const char *component_id, const char *target_filename)
{
	xmlNode *datastream = ds_sds_session_get_selected_datastream(session);
	if (!datastream) {
		return -1;
	}

	xmlNodePtr container = node_get_child_element(datastream, container_name);
	if (!container) {
		if (ds_sds_session_get_datastream_id(session) == NULL)
			oscap_seterr(OSCAP_EFAMILY_XML, "No '%s' container element found in file '%s' in the first datastream.",
					container_name, oscap_source_readable_origin(session->source));
		else
			oscap_seterr(OSCAP_EFAMILY_XML, "No '%s' container element found in file '%s' in datastream of id '%s'.",
					container_name, oscap_source_readable_origin(session->source), ds_sds_session_get_datastream_id(session));
		return -1;
	}

	int res = -1;
	xmlNode *component_ref = containter_get_component_ref_by_id(container, component_id);
	if (component_ref != NULL) {
		if (target_filename == NULL) {
			res = ds_sds_dump_component_ref(component_ref, session);
		} else {
			res = ds_sds_dump_component_ref_as(component_ref, session, "." , target_filename);
		}
	}
	else {
		oscap_seterr(OSCAP_EFAMILY_XML, "No '%s' component ref found in file '%s' in datastream of id '%s'.",
				component_id, oscap_source_readable_origin(session->source), ds_sds_session_get_datastream_id(session));
		return -1;
	}

	return res;
}
```

`ds_sds_session_register_component_with_dependencies` 先取得所选数据流节点，再按 `container_name` 找容器（如 `checklists`、`checks`、`dictionaries`），容器缺失时区分是否指定了数据流 ID 并给出对应错误。随后在容器中按 `component_id`（为空时可匹配任意项）找组件引用：找到后若目标文件名为空，调用 `ds_sds_dump_component_ref`；否则调用 `ds_sds_dump_component_ref_as` 以 `"."` 为子目录、给定文件名为相对路径导出。找不到组件引用时报错并返回 -1。该函数把容器名、组件 ID 与导出路径连接起来。

### 4. 远端资源与 `--local-files` 的版本检查

**节选位置：`src/DS/ds_sds_session.c:340-364`**

```c
void ds_sds_session_configure_remote_resources(struct ds_sds_session *session, bool allowed, const char *local_files, download_progress_calllback_t callback)
{
	session->fetch_remote_resources = allowed;
	session->local_files = local_files;
	session->progress = (callback != NULL) ? callback : download_progress_empty_calllback;
	if (local_files != NULL) {
		struct ds_sds_index *idx = ds_sds_session_get_sds_idx(session);
		struct ds_stream_index_iterator *streams = ds_sds_index_get_streams(idx);
		while (ds_stream_index_iterator_has_more(streams)) {
			struct ds_stream_index *stream = ds_stream_index_iterator_next(streams);
			const char *version = ds_stream_index_get_version(stream);
			if (strcmp(version, "1.3")) {
				ds_sds_session_remote_resources_progress(session)(
					true,
					"WARNING: The '--local-files' option can be used only with "
					"SCAP 1.3 source data streams, but the provided data stream "
					"is version '%s'. No local files will be used.\n",
					version);
				break;
			}

		}
		ds_stream_index_iterator_free(streams);
	}
}
```

`ds_sds_session_configure_remote_resources` 保存是否允许下载、本地文件目录与进度回调（为空时用空回调替代）。若提供了本地文件目录，会解析数据流索引并遍历所有数据流版本，只要发现某个流的版本不是 `"1.3"`，就发出“该选项只能用于 SCAP 1.3 源数据流，本地文件不会被使用”的警告并跳出循环。静态可见该分支只打印警告，没有把 `session->local_files` 清空；后续是否仍使用本地文件取决于解析与导出流程的取值，本专题未运行验证其实际效果。

### 5. 组件内部内容分派：脚本与 XML

**节选位置：`src/DS/sds.c:249-266`**

```c
static int ds_sds_register_component(struct ds_sds_session *session, xmlDoc* doc, xmlNodePtr component_inner_root, const char* component_id, const char* target_filename_dirname, const char* relative_filepath)
{
	if (component_inner_root == NULL)
	{
		oscap_seterr(OSCAP_EFAMILY_XML, "Found component (id='%s') but it has no element contents, nothing to dump, skipping...", component_id);
		return -1;
	}

	// If the inner root is script, we have to treat it in a special way
	if (strcmp((const char*)component_inner_root->name, "script") == 0) {
		return ds_sds_register_sce(session, component_inner_root, component_id, target_filename_dirname, relative_filepath);
	} else {
		// Otherwise we create a new XML doc we will dump the contents to.
		// We can't just dump node "innerXML" because namespaces have to be
		// handled.
		return ds_sds_register_xmlDoc(session, doc, component_inner_root, relative_filepath);
	}
}
```

`ds_sds_register_component` 在组件内部根节点为空时报错并返回 -1；若内部根元素名为 `script`，则交给 `ds_sds_register_sce` 按 SCE 脚本方式导出；否则把内嵌节点复制成独立的 XML 文档再注册。源码注释说明不能直接导出 innerXML 片段，因为命名空间必须被正确处理。该分派使数据流中的 XCCDF、OVAL、CPE 与 SCE 脚本都能以统一的相对路径登记到会话缓存。

### 6. 未允许下载时的远端引用处理

**节选位置：`src/DS/sds.c:366-429`**

```c
static int _handle_disabled_downloads(struct ds_sds_session *session, const char *relative_filepath, const char *xlink_href, const char *component_id, const char *target_filename_dirname, const char *cref_id, const char *url)
{
	/*
	 * If fetching remote resources isn't allowed by the user let's take a look
	 * whether there exists a file whose file name is equal to @name attribute
	 * of the uri element within the catalog of the previously processed
	 * component-ref which pointed us to the currently processed component-ref.
	 * Note that the @name attribute value has been passed as relative_filepath
	 * in the recursive call of ds_sds_dump_component_ref_as. If such file
	 * exists, we will assume that it's a local copy of the remote component
	 * located at the URL defined in @xlink:href. This way people can provide
	 * the previously downloaded component which might be useful on systems with
	 * limited internet access. This behavior is allowed only when --local-files
	 * is used on the command line.
	 * See: https://bugzilla.redhat.com/show_bug.cgi?id=1970527
	 * See: https://access.redhat.com/solutions/5185891
	 */
	const char *local_files = ds_sds_session_local_files(session);
	if (local_files == NULL) {
		static bool fetch_remote_resources_suggested = false;
		if (!fetch_remote_resources_suggested) {
			fetch_remote_resources_suggested = true;
			ds_sds_session_remote_resources_progress(session)(true,
				"WARNING: Datastream component '%s' points out to the remote '%s'. Use '--fetch-remote-resources' option to download it.\n",
				cref_id, url);
		}

		ds_sds_session_remote_resources_progress(session)(true,
			"WARNING: Skipping '%s' file which is referenced from datastream\n",
			url);
		// -2 means that remote resources were not downloaded
		return -2;
	}
	char *local_filepath = oscap_path_join(local_files, relative_filepath);
	struct stat sb;
	if (stat(local_filepath, &sb) == 0) {
		ds_sds_session_remote_resources_progress(session)(true,
			"WARNING: Using local file '%s' instead of '%s'",
			local_filepath, xlink_href);
		struct oscap_source *source_file = oscap_source_new_from_file(local_filepath);
		xmlDoc *doc = oscap_source_pop_xmlDoc(source_file);
		if (doc == NULL) {
			free(local_filepath);
			oscap_source_free(source_file);
			return -1;
		}
		xmlNodePtr inner_root = ds_sds_get_component_root_by_id(doc, component_id);

		if (ds_sds_register_component(session, doc, inner_root, component_id, target_filename_dirname, relative_filepath) != 0) {
			oscap_source_free(source_file);
			free(local_filepath);
			return -1;
		}
		free(local_filepath);
		oscap_source_free(source_file);
		return 0;
	}
	ds_sds_session_remote_resources_progress(session)(true,
		"WARNING: Data stream component '%s' points out to the remote '%s'. " \
		"The option --local-files '%s' has been provided, but the file '%s' can't be used locally: %s.\n",
		cref_id, url, local_files, local_filepath, strerror(errno));
	free(local_filepath);
	return -2;
}
```

`_handle_disabled_downloads` 在用户未开启远端拉取时处理指向 URL 的组件引用：若没有 `--local-files`，首次只提示一次“使用 `--fetch-remote-resources` 下载”的警告，并提示跳过该远程文件，返回 -2；若提供了 `--local-files`，按 `local_files` 与相对路径拼出本地文件，存在且可解析时提示“使用本地文件替代远程 URL”并注册组件，解析或注册失败返回 -1；本地文件不存在时打印无法使用本地路径的警告并返回 -2。返回 -2 被上层视为“远程组件未导出但可继续”。注释还记录了该本地替代逻辑对应的上游问题单与知识库链接。

### 7. 按 `xlink:href` 形式分派组件导出

**节选位置：`src/DS/sds.c:431-484`**

```c
static int ds_sds_dump_component_by_href(struct ds_sds_session *session, char* xlink_href, char *target_filename_dirname, const char* relative_filepath, char* cref_id, char **component_id)
{
	if (!xlink_href || strlen(xlink_href) < 2)
	{
		oscap_seterr(OSCAP_EFAMILY_XML, "No or invalid xlink:href attribute on given component-ref.");
		return -1;
	}

	if (xlink_href[0] == '#')
	{
		*component_id = xlink_href + 1;

		return ds_sds_dump_local_component(*component_id, session, target_filename_dirname, relative_filepath);

	} else if (oscap_str_startswith(xlink_href, "file:")){

		char* sep = strchr(xlink_href, '#');

		const char *filename = xlink_href + strlen("file:");

		if (sep == NULL) {
			*component_id = NULL;
		} else {
			*sep = '\0';
			*component_id = sep + 1;
		}

		return ds_sds_dump_file_component(filename, *component_id, session, target_filename_dirname, relative_filepath);

	} else if (oscap_acquire_url_is_supported(xlink_href)){
		char *sep = strchr(xlink_href, '#');

		char* url = xlink_href;

		if (sep == NULL) {
			*component_id = NULL;
		} else {
			*sep = '\0';
			*component_id = sep + 1;
		}

		if (!ds_sds_session_fetch_remote_resources(session)) {
			return _handle_disabled_downloads(
				session, relative_filepath, xlink_href, *component_id,
				target_filename_dirname, cref_id, url);
		}

		return ds_dsd_dump_remote_component(url, *component_id, session, target_filename_dirname, relative_filepath);
	} else {
		oscap_seterr(OSCAP_EFAMILY_XML, "Unsupported type of xlink:href attribute on given component-ref - '%s'.", xlink_href);
		return -1;
	}
	return 0;
}
```

`ds_sds_dump_component_by_href` 要求 href 非空且长度至少为 2：以 `#` 开头时取出组件 ID 并调用本地组件导出函数；以 `file:` 开头时切掉前缀并可选按 `#` 拆出组件 ID，交给文件组件导出函数；若 `oscap_acquire_url_is_supported` 判定为支持的 URL，则在 `#` 处拆分 URL 与组件 ID，未允许下载时走 `_handle_disabled_downloads`，允许下载时调用远端下载函数；其他形式报“不支持的 xlink:href 类型”并返回 -1。函数会就地把 `#` 改成 NUL，因此调用方在调用前保存了 href 副本。

### 8. 组件引用递归：深度上限、ID 与 URI 记录

**节选位置：`src/DS/sds.c:492-536`**

```c
static int _ds_sds_dump_component_ref_as(const xmlNodePtr component_ref, struct ds_sds_session *session, const char* sub_dir, const char* relative_filepath, int depth)
{
	if (depth > DS_SDS_MAX_COMPONENT_REF_DEPTH) {
		oscap_seterr(OSCAP_EFAMILY_XML, "Catalog component-ref nesting too deep or cyclic; aborting.");
		return -1;
	}
	char* cref_id = (char*)xmlGetProp(component_ref, BAD_CAST "id");
	if (!cref_id)
	{
		oscap_seterr(OSCAP_EFAMILY_XML, "No or invalid id attribute on given component-ref.");
		xmlFree(cref_id);
		return -1;
	}

	char* xlink_href = (char*)xmlGetNsProp(component_ref, BAD_CAST "href", BAD_CAST xlink_ns_uri);

	char* target_filename_dirname = compose_target_filename_dirname(relative_filepath, sub_dir);

	char* component_id = NULL;

	// make a copy of xlink_href because ds_sds_dump_component_by_href modifies its second argument
	char *xlink_href_copy = oscap_strdup(xlink_href);
	int ret = ds_sds_dump_component_by_href(session, xlink_href, target_filename_dirname, relative_filepath, cref_id, &component_id);
	if (!oscap_htable_add(ds_sds_session_get_component_uris(session), cref_id, xlink_href_copy)) {
		free(xlink_href_copy);
	}

	xmlFree(cref_id);

	// NB: component_id may point into the xlink_href buffer (see
	// ds_sds_dump_component_by_href), so xlink_href must stay allocated until
	// the last use of component_id below, hence it is freed on every exit path
	// instead of here.

	if (ret == -2) {
		// A remote component was not dumped
		// It should be ok to continue without it
		xmlFree(xlink_href);
		free(target_filename_dirname);
		return 0;
	} else if (ret != 0) {
		xmlFree(xlink_href);
		free(target_filename_dirname);
		return -1;
	}
```

`_ds_sds_dump_component_ref_as` 首先检查递归深度是否超过 `DS_SDS_MAX_COMPONENT_REF_DEPTH`（值 30），超过则报“嵌套过深或存在环”并失败；接着要求组件引用带 `id`，读取 `xlink:href`，拼接目标目录名，并在调用导出函数前复制 href。导出后把 `cref_id -> href 副本` 记录到会话的 `component_uris`；若导出返回 -2（远程未下载）则按“可以继续”返回 0，其他非零返回 -1。注释说明 href 缓冲区必须保留到 `component_id` 最后一次使用之后，因此不在调用后立即释放。

### 9. 组件引用递归：catalog 中的依赖展开

**节选位置：`src/DS/sds.c:538-605`**

```c
	xmlNodePtr catalog = node_get_child_element(component_ref, "catalog");
	if (catalog)
	{
		xmlNodePtr uri = catalog->children;

		for (; uri != NULL; uri = uri->next)
		{
			if (uri->type != XML_ELEMENT_NODE)
				continue;

			if (strcmp((const char*)(uri->name), "uri") != 0)
				continue;

			char* name = (char*)xmlGetProp(uri, BAD_CAST "name");

			if (!name)
			{
				oscap_seterr(OSCAP_EFAMILY_XML, "No 'name' attribute for a component referenced in the catalog of component '%s'.", component_id);
				xmlFree(xlink_href);
				free(target_filename_dirname);
				return -1;
			}

			char* str_uri = (char*)xmlGetProp(uri, BAD_CAST "uri");

			if (!str_uri || strlen(str_uri) < 2)
			{
				oscap_seterr(OSCAP_EFAMILY_XML, "No or invalid 'uri' attribute for a component referenced in the catalog of component '%s'.", component_id);
				xmlFree(str_uri);
				xmlFree(name);
				xmlFree(xlink_href);
				free(target_filename_dirname);
				return -1;
			}

			// the pointer arithmetics simply skips the first character which is '#'
			assert(str_uri[0] == '#');
			xmlNodePtr cat_component_ref = ds_sds_find_component_ref(ds_sds_session_get_selected_datastream(session), str_uri + 1 * sizeof(char));

			if (!cat_component_ref)
			{
				oscap_seterr(OSCAP_EFAMILY_XML, "component-ref with given id '%s' wasn't found in the document! We are looking for it because it's in the catalog of component '%s'.", str_uri + 1 * sizeof(char), component_id);
				xmlFree(str_uri);
				xmlFree(name);
				xmlFree(xlink_href);
				free(target_filename_dirname);
				return -1;
			}
			xmlFree(str_uri);

			if (_ds_sds_dump_component_ref_as(cat_component_ref, session, target_filename_dirname, name, depth + 1) != 0)
			{
				xmlFree(name);
				xmlFree(xlink_href);
				free(target_filename_dirname);
				return -1; // no need to call oscap_seterr here, it's already set
			}

			xmlFree(name);
		}
	}

	xmlFree(xlink_href);
	free(target_filename_dirname);


	return 0;
}
```

导出当前组件后，函数查找该组件引用的 `catalog` 子元素；对其中每个 `uri` 元素读取 `name` 与 `uri` 属性，要求 `name` 非空、`uri` 长度至少为 2 且以 `#` 开头，然后以去掉 `#` 的 ID 在所选数据流中查找目标 `component-ref`；找不到时报错。找到则以 `target_filename_dirname` 为子目录、`name` 为相对文件名，深度加一递归导出，任一子依赖失败即返回 -1。这样数据流声明的外部文件依赖会按 catalog 的 `name` 落盘到嵌套路径，形成可拆分的组件目录树。

### 10. 相对路径校验与组件引用导出入口

**节选位置：`src/DS/sds.c:607-631`**

```c
int ds_sds_dump_component_ref_as(const xmlNodePtr component_ref, struct ds_sds_session *session, const char* sub_dir, const char* relative_filepath)
{
	if (!ds_path_is_valid_filename(relative_filepath)) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Invalid component path '%s'.", relative_filepath ? relative_filepath : "(null)");
		return -1;
	}
	return _ds_sds_dump_component_ref_as(component_ref, session, sub_dir, relative_filepath, 0);
}

int ds_sds_dump_component_ref(const xmlNodePtr component_ref, struct ds_sds_session *session)
{
	char* cref_id = (char*)xmlGetProp(component_ref, BAD_CAST "id");
	if (!cref_id)
	{
		oscap_seterr(OSCAP_EFAMILY_XML, "No or invalid id attribute on given component-ref.");
		xmlFree(cref_id);
		return -1;
	}

	int result = ds_sds_dump_component_ref_as(component_ref, session, ".", cref_id);
	xmlFree(cref_id);

	// if result is -1, oscap_seterr was already called, no need to call it again
	return result;
}
```

`ds_sds_dump_component_ref_as` 在递归前用 `ds_path_is_valid_filename` 校验相对路径，不合法时报错返回 -1，通过则以深度 0 进入递归；`ds_sds_dump_component_ref` 取组件引用的 `id` 属性，缺失时报错返回 -1，否则以 `"."` 为子目录、cref_id 为相对文件名调用前者，并在调用后释放 id 字符串。导出失败时错误信息已由内部设置，入口不重复设置。路径校验把恶意或错误的 `name`、组件 ID 限制在合法相对路径内。

### 11. 由 XCCDF 合成 1.2 数据流文档

**节选位置：`src/DS/sds.c:1239-1326`**

```c
xmlDocPtr ds_sds_compose_xmlDoc_from_xccdf_source(struct oscap_source *xccdf_source)
{
	xmlDocPtr doc = xmlNewDoc(BAD_CAST "1.0");
	xmlNodePtr root = xmlNewNode(NULL, BAD_CAST "data-stream-collection");
	xmlDocSetRootElement(doc, root);

	xmlNsPtr ds_ns = xmlNewNs(root, BAD_CAST datastream_ns_uri, BAD_CAST "ds");
	xmlSetNs(root, ds_ns);

	// we will need this namespace later when creating xlink:href attr in
	// component-ref
	xmlNewNs(root, BAD_CAST xlink_ns_uri, BAD_CAST "xlink");

	const char *xccdf_file = oscap_source_get_filepath(xccdf_source);
	char* mangled_xccdf_file = ds_sds_mangle_filepath(xccdf_file);
	char* collection_id = oscap_sprintf("scap_org.open-scap_collection_from_xccdf_%s", mangled_xccdf_file);
	xmlSetProp(root, BAD_CAST "id", BAD_CAST collection_id);
	free(collection_id);

	xmlSetProp(root, BAD_CAST "schematron-version", BAD_CAST "1.2");

	// we will need this namespace later when creating component-ref
	// dependency catalog
	xmlNewNs(root, BAD_CAST cat_ns_uri, BAD_CAST "cat");

	xmlNodePtr datastream = xmlNewNode(ds_ns, BAD_CAST "data-stream");
	xmlAddChild(root, datastream);

	char* datastream_id = oscap_sprintf("scap_org.open-scap_datastream_from_xccdf_%s", mangled_xccdf_file);
	xmlSetProp(datastream, BAD_CAST "id", BAD_CAST datastream_id);
	free(datastream_id);

	xmlSetProp(datastream, BAD_CAST "scap-version", BAD_CAST "1.2");

	xmlSetProp(datastream, BAD_CAST "use-case", BAD_CAST "OTHER");

	xmlNodePtr dictionaries = xmlNewNode(ds_ns, BAD_CAST "dictionaries");
	xmlAddChild(datastream, dictionaries);

	xmlNodePtr checklists = xmlNewNode(ds_ns, BAD_CAST "checklists");
	xmlAddChild(datastream, checklists);

	xmlNodePtr checks = xmlNewNode(ds_ns, BAD_CAST "checks");
	xmlAddChild(datastream, checks);

	xmlNodePtr extended_components = xmlNewNode(ds_ns, BAD_CAST "extended-components");
	xmlAddChild(datastream, extended_components);

	char* cref_id = oscap_sprintf("scap_org.open-scap_cref_%s", mangled_xccdf_file);
	if (ds_sds_compose_add_component_source_with_ref(doc, datastream, xccdf_source, cref_id) != 0)
	{
		// oscap_seterr already called
		free(cref_id);
		free(mangled_xccdf_file);
		xmlFreeDoc(doc);
		return NULL;
	}
	free(cref_id);

	// the XSD of source data stream enforces that the collection elements are
	// not empty if they are there, we will therefore now removes collections
	// where nothing has been added

	if (dictionaries->children == NULL)
	{
		xmlUnlinkNode(dictionaries);
		xmlFreeNode(dictionaries);
	}
	if (checklists->children == NULL)
	{
		xmlUnlinkNode(checklists);
		xmlFreeNode(checklists);
	}
	if (checks->children == NULL)
	{
		xmlUnlinkNode(checks);
		xmlFreeNode(checks);
	}
	if (extended_components->children == NULL)
	{
		xmlUnlinkNode(extended_components);
		xmlFreeNode(extended_components);
	}

	free(mangled_xccdf_file);

	return doc;
}
```

`ds_sds_compose_xmlDoc_from_xccdf_source` 新建 XML 文档与 `ds:data-stream-collection` 根节点，声明 `ds`、`xlink`、`cat` 命名空间；把 XCCDF 文件路径经过 `ds_sds_mangle_filepath` 处理，生成集合 ID `scap_org.open-scap_collection_from_xccdf_<mangled>`、数据流 ID `scap_org.open-scap_datastream_from_xccdf_<mangled>`，并把根节点的 `schematron-version` 设为 `"1.2"`。数据流设置 `scap-version="1.2"`、`use-case="OTHER"`，创建 `dictionaries`、`checklists`、`checks`、`extended-components` 四个容器，再以 cref ID `scap_org.open-scap_cref_<mangled>` 调用组件源添加函数。最后按 XSD 不允许空容器的要求删除仍无子节点的容器，并返回文档。该函数是 `oscap ds sds-compose` 的核心。

### 12. 数据流版本检测：根元素与 `schematron-version`

**节选位置：`src/DS/sds.c:1353-1377`**

```c
char *ds_sds_detect_version(xmlTextReader *reader)
{
	/* find root element */
	while (xmlTextReaderRead(reader) == 1 && xmlTextReaderNodeType(reader) != XML_READER_TYPE_ELEMENT)
		;

	char *element_name = (char *) xmlTextReaderConstLocalName(reader);
	if (!element_name) {
		oscap_setxmlerr(xmlGetLastError());
		return NULL;
	}
	if (strcmp(element_name, "data-stream-collection")) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP,
			"Expected root element name for SCAP source datastream is" \
			"'data-stream-collection' but actual root element name is '%s'.",
			element_name);
		return NULL;
	}
	char *schematron_version = (char *) xmlTextReaderGetAttribute(reader, BAD_CAST "schematron-version");
	if (!schematron_version) {
		oscap_setxmlerr(xmlGetLastError());
		return NULL;
	}
	return schematron_version;
}
```

`ds_sds_detect_version` 用 `xmlTextReader` 找到首个元素，取本地名：不为 `data-stream-collection` 时报错返回空；再读取根元素的 `schematron-version` 属性，缺失时设置 XML 错误并返回空，存在则原样返回该字符串作为文档版本。它不做版本白名单检查，得到的值随后用于 Schema 表与 Schematron 表查找；因此该属性的内容直接决定数据流走 1.2 还是 1.3 的校验与组件解析路径。

## 二、修复候选、修复执行与修复脚本生成

### 13. 修复候选筛选：平台、系统、破坏性与重启

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:312-345`**

```c
static struct oscap_list *_filter_fixes_by_distruption_and_reboot(struct oscap_list *fixes)
{
	bool reboot = true;	// Let's assuming worse case and flip when fix/@rebot=false is found
	xccdf_level_t disruption = XCCDF_HIGH;

	struct oscap_iterator *fix_it = oscap_iterator_new(fixes);
	while (oscap_iterator_has_more(fix_it)) {
		struct xccdf_fix *fix = (struct xccdf_fix *) oscap_iterator_next(fix_it);
		if (!xccdf_fix_get_reboot(fix))
			reboot = false;
	}
	oscap_iterator_reset(fix_it);
	while (oscap_iterator_has_more(fix_it)) {
		struct xccdf_fix *fix = (struct xccdf_fix *) oscap_iterator_next(fix_it);
		if (reboot == false && xccdf_fix_get_reboot(fix)) {
			oscap_iterator_detach(fix_it);
		} else {
			xccdf_level_t dis = xccdf_fix_get_disruption(fix);
			if (dis == XCCDF_MEDIUM || dis == XCCDF_LOW)
				// Preferring "medium" and "low" over any other
				disruption = dis;
		}
	}
	if (disruption == XCCDF_MEDIUM || disruption == XCCDF_LOW) {
		oscap_iterator_reset(fix_it);
		while (oscap_iterator_has_more(fix_it)) {
			struct xccdf_fix *fix = (struct xccdf_fix *) oscap_iterator_next(fix_it);
			if (disruption != xccdf_fix_get_disruption(fix))
				oscap_iterator_detach(fix_it);
		}
	}
	oscap_iterator_free(fix_it);
	return fixes;
}
```

`_filter_fixes_by_distruption_and_reboot` 先遍历候选 fix，若有任一 fix 不要求重启，则把 `reboot` 由初值真翻为假；第二遍删除“存在不重启候选时却要求重启”的 fix。对保留项，若破坏性为 `MEDIUM` 或 `LOW`，记录到 `disruption` 变量（后遍历的 medium/low 覆盖先前值）；最后若存在 medium 或 low，则只保留破坏性等于该值的 fix。这里“不重启优先于低破坏性”的顺序由实现决定，注释里说明了偏好 medium/low，但代码对多个 medium/low 仅保留最后一次确定的级别。

### 14. 选择最合适修复的五步启发式

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:347-370`**

```c
static inline struct xccdf_fix *_find_suitable_fix(struct xccdf_policy *policy, struct xccdf_rule_result *rr)
{
	/* In XCCDF 1.2, there is nothing like a default fix. However we use
	 * the following heuristics to find out some suitable fix:
	 * 	- remove fixes which are not appplicable (CPE)
	 * 	- remove fixes we cannot execute
	 * 	- choose fixes with the least disruption
	 * 	- choose fixes which do not require reboot
	 * 	- choose the first fix
	 */
	struct xccdf_fix *fix = NULL;
	const struct xccdf_rule *rule = _lookup_rule_by_rule_result(policy, rr);
	if (rule == NULL)
		return NULL;
	struct oscap_list *fixes = _filter_fixes_by_applicability(policy, rule);
	fixes = _filter_fixes_by_system(fixes, _get_supported_interpret, NULL);
	fixes = _filter_fixes_by_distruption_and_reboot(fixes);
	struct xccdf_fix_iterator *fix_it = oscap_iterator_new(fixes);
	if (xccdf_fix_iterator_has_more(fix_it))
		fix = xccdf_fix_iterator_next(fix_it);
	xccdf_fix_iterator_free(fix_it);
	oscap_list_free0(fixes);
	return fix;
}
```

`_find_suitable_fix` 通过 rule-result 的 `idref` 在基准中查找规则，找不到返回空；随后依次用 `_filter_fixes_by_applicability` 删除 CPE 平台不适用的 fix、用 `_get_supported_interpret` 删除当前机器上没有可用解释器的 fix、用 `_filter_fixes_by_distruption_and_reboot` 按破坏性与重启偏好筛选；最后取剩余列表的第一个 fix 返回，并释放列表容器但不释放 fix 节点（节点仍属于规则）。注释列出五步启发式：CPE 适用、可执行、最小破坏性、不需重启、取第一个；XCCDF 1.2 本身没有默认 fix 语义。

### 15. 解释器映射与 Ansible 不能被直接执行的设定

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:210-243`**

```c
static const char *_get_supported_interpret(const char *sys, const struct _interpret_map *unused)
{
	static const struct _interpret_map _openscap_supported_interprets[] = {
#if defined(OS_FREEBSD)
		{"urn:xccdf:fix:commands",		"/usr/local/bin/bash"},
		{"urn:xccdf:fix:script:sh",		"/usr/local/bin/bash"},
		{"urn:xccdf:fix:script:perl",		"/usr/local/bin/perl"},
#else
		{"urn:xccdf:fix:commands",		"/bin/bash"},
		{"urn:xccdf:fix:script:sh",		"/bin/bash"},
		{"urn:xccdf:fix:script:perl",		"/usr/bin/perl"},
#endif

#ifdef PREFERRED_PYTHON_PATH
		{"urn:xccdf:fix:script:python",		PREFERRED_PYTHON_PATH},
#endif
#ifdef PYTHON2_PATH
		{"urn:xccdf:fix:script:python2",	PYTHON2_PATH},
#endif
#ifdef PYTHON3_PATH
		{"urn:xccdf:fix:script:python3",	PYTHON3_PATH},
#endif
		{"urn:xccdf:fix:script:csh",		"/bin/csh"},
		{"urn:xccdf:fix:script:tclsh",		"/usr/bin/tclsh"},
		{"urn:xccdf:fix:script:javascript",	"/usr/bin/js"},

		// Current Ansible remediations are only Ansible snippets and are
		// not runnable without header.
		// {"urn:xccdf:fix:script:ansible",	"/usr/bin/ansible-playbook"},
		{NULL,					NULL}
	};
	const char *interpret = _search_interpret_map(sys, _openscap_supported_interprets);
	return _file_exists(interpret) ? interpret : NULL;
}
```

`_get_supported_interpret` 在静态映射表中把 `urn:xccdf:fix:commands`、`script:sh` 映射到 Bash（FreeBSD 路径与 Linux 不同），`script:perl` 映射到 Perl，可选编译期的 python/python2/python3 路径，另支持 `csh`、`tclsh`、`javascript`；`urn:xccdf:fix:script:ansible` 项被注释掉，因为当前 Ansible 修复只是片段，需要头文件才能执行。函数按 `sys` 查表得到解释器路径，再用 `_file_exists` 检查该路径是否真实存在，不存在返回空。因此“支持的系统 URI”与“本机可执行”是两个独立条件。

### 16. 修复文本的 XML 解码与未解析子元素保护

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:372-411`**

```c
static inline int _xccdf_fix_decode_xml(struct xccdf_fix *fix, char **result)
{
	/* We need to decode &amp; and similar sequences. That is a process reverse
	 * to the xmlEncodeSpecialChars()). Further we need to drop XML commentaries
	 * and expand CDATA blobs.
	 */
	*result = NULL;
	char *str = oscap_sprintf("<x xmlns:xhtml='http://www.w3.org/1999/xhtml'>%s</x>",
		xccdf_fix_get_content(fix));
        xmlDoc *doc = xmlReadMemory(str, strlen(str), NULL, NULL, XML_PARSE_RECOVER |
		XML_PARSE_NOERROR | XML_PARSE_NOWARNING | XML_PARSE_NONET | XML_PARSE_NSCLEAN);
	dI("Following script will be executed: '''%s'''", str);
	free(str);

        xmlBuffer *buff = xmlBufferCreate();
	xmlNodePtr child = xmlDocGetRootElement(doc)->children;
	while (child != NULL) {
		switch (child->type) {
		case XML_ELEMENT_NODE:{
			/* Remaining child elements are suspicious. Perhaps it is an unresolved
			 * substitution element The execution would be dangerous, i.e. bash could
			 * interpret < and > characters of the element as pipe commands. */
			xmlFreeDoc(doc);
			xmlBufferFree(buff);
			return 1;
			}; break;
		case XML_TEXT_NODE:
		case XML_CDATA_SECTION_NODE:{
			xmlNodeBufGetContent(buff, child);
			}; break;
		default:
			break;
		}
		child = child->next;
        }
	xmlFreeDoc(doc);
	*result = oscap_strdup((char *)xmlBufferContent(buff));
	xmlBufferFree(buff);
	return 0;
}
```

`_xccdf_fix_decode_xml` 把 fix 内容包进带 XHTML 命名空间的 `<x>` 根元素，用 `xmlReadMemory` 并启用恢复、无错误/警告、禁网、清理命名空间等选项解析；随后遍历根的子节点：只要仍存在元素节点，就认为存在未解析的占位符元素并返回 1，防止把 `<`、`>` 之类标签当作 shell 管道或重定向执行；文本与 CDATA 节点被拼接进缓冲区，其他节点跳过。成功时返回 0 并输出解码后的字符串。该检查是文本替换失败后阻断修复执行的安全闸门。

### 17. 离线临时脚本、fork/execve 与输出回收

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:450-520`**

```c
	char *temp_file = NULL;
	int fd = oscap_acquire_temp_file(temp_dir, "fix-XXXXXXXX", &temp_file);
	if (fd == -1) {
		_rule_add_info_message(rr, "mkstemp failed: %s", strerror(errno));
		free(temp_file);
		goto cleanup;
	}

	if (_write_text_to_fd(fd, fix_text) != 0) {
		_rule_add_info_message(rr, "Could not write to the temp file: %s", strerror(errno));
		(void) close(fd);
		free(temp_file);
		goto cleanup;
	}

	if (close(fd) != 0)
		_rule_add_info_message(rr, "Could not close temp file: %s", strerror(errno));

	int pipefd[2];
	if (pipe(pipefd) == -1) {
		_rule_add_info_message(rr, "Could not create pipe: %s", strerror(errno));
		free(temp_file);
		goto cleanup;
	}

	int fork_result = fork();
	if (fork_result >= 0) {
		/* fork succeeded */
		if (fork_result == 0) {
			/* Execute fix and forward output to the parent. */
			close(pipefd[0]);
			dup2(pipefd[1], fileno(stdout));
			dup2(pipefd[1], fileno(stderr));
			close(pipefd[1]);

			char *const argvp[3] = {
				(char *)interpret,
				temp_file,
				NULL
			};

			// We are inheriting openscap environment
			execve(interpret, argvp, environ);
			/* Wow, execve returned. In this special case, we failed to execute the fix
			 * and we return 0 from function. At least the following error message will
			 * indicate the problem in xccdf:message. */
			printf("Error while executing fix script: execve returned: %s\n", strerror(errno));
			exit(42);
		} else {
			free(temp_file);
			close(pipefd[1]);
			char *stdout_buff = oscap_acquire_pipe_to_string(pipefd[0]);
			int wstatus;
			waitpid(fork_result, &wstatus, 0);
			_rule_add_info_message(rr, "Fix execution completed and returned: %d", WEXITSTATUS(wstatus));
			if (stdout_buff != NULL && stdout_buff[0] != '\0')
				_rule_add_info_message(rr, stdout_buff);
			free(stdout_buff);
			/* We return zero to indicate success. Rather than returning the exit code. */
			result = 0;
		}
	} else {
		_rule_add_info_message(rr, "Failed to fork. %s", strerror(errno));
		free(temp_file);
	}

cleanup:
	oscap_acquire_cleanup_dir(&temp_dir);
	free(fix_text);
	return result;
}
```

代码创建临时目录与名为 `fix-XXXXXXXX` 的临时文件，把解码后的修复文本写入并关闭；创建管道后 `fork`：子进程关闭读端，把 stdout 与 stderr 都 `dup2` 到管道写端，以解释器为 `argv[0]`、临时脚本路径为参数调用 `execve`，失败时打印错误并以 42 退出；父进程释放临时文件名，关闭写端，从管道读取全部输出并 `waitpid`，把“Fix execution completed and returned: <退出码>”和输出文本追加进规则结果消息，然后无论子进程退出码为何都把函数返回值设为 0。临时目录在 cleanup 中清理。脚本执行结果与“修复是否成功”在此层被解耦，后续由重新检查判定。

### 18. 规则修复：仅处理失败结果、文本替换与执行

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:539-585`**

```c
int xccdf_policy_rule_result_remediate(struct xccdf_policy *policy, struct xccdf_rule_result *rr, struct xccdf_fix *fix, struct xccdf_result *test_result)
{
	if (policy == NULL || rr == NULL)
		return 1;
	if (xccdf_rule_result_get_result(rr) != XCCDF_RESULT_FAIL)
		return 0;

	// if a miscellaneous error happens (fix unsuitable or if we want to skip it for any reason
	// we set misc_error to one, and the fix will be reported as error (and not skipped without log like before)
	int misc_error=0;

	if (fix == NULL) {
		fix = _find_suitable_fix(policy, rr);
		if (fix == NULL) {
			// We want to append xccdf:message about missing fix.
			_rule_add_info_message(rr, "No suitable fix found.");
			xccdf_rule_result_set_result(rr, XCCDF_RESULT_FAIL);
			misc_error=1;
		}
	}

	struct xccdf_check *check = NULL;
	struct xccdf_check_iterator *check_it = xccdf_rule_result_get_checks(rr);
	while (xccdf_check_iterator_has_more(check_it))
		check = xccdf_check_iterator_next(check_it);
	xccdf_check_iterator_free(check_it);

	if(misc_error == 0){
		/* Initialize the fix. */
		struct xccdf_fix *cfix = xccdf_fix_clone(fix);
		int res = xccdf_policy_resolve_fix_substitution(policy, cfix, rr, test_result);
		xccdf_rule_result_add_fix(rr, cfix);
		if (res != 0) {
			_rule_add_info_message(rr, "Fix execution was aborted: Text substitution failed.");
			xccdf_rule_result_set_result(rr, XCCDF_RESULT_ERROR);
			misc_error=1;
		}else{

			/* Execute the fix. */
			res = _xccdf_fix_execute(rr, cfix);
			if (res != 0) {
				_rule_add_info_message(rr, "Fix was not executed. Execution was aborted.");
				xccdf_rule_result_set_result(rr, XCCDF_RESULT_ERROR);
				misc_error=1;
			}
		}
	}
```

`xccdf_policy_rule_result_remediate` 只处理结果恰好为 `XCCDF_RESULT_FAIL` 的规则结果，其他结果直接返回 0；若未传入 fix，则调用 `_find_suitable_fix`，找不到时追加“No suitable fix found.”消息、把结果保持为 `FAIL` 并记录 `misc_error=1`。否则取出 rule-result 的最后一个 check；在 `misc_error==0` 时克隆 fix，调用 `xccdf_policy_resolve_fix_substitution` 做值替换并加入规则结果，替换失败则记错误消息、把结果改为 `ERROR`；替换成功再调用 `_xccdf_fix_execute`，执行失败同样设 `ERROR` 与 `misc_error=1`。

### 19. 修复后的重新验证与结果状态变更

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:587-619`**

```c
	/* We report rule during remediation even if fix isn't executed due to a miscellaneous error */
	int report = 0;
	struct xccdf_rule *rule = _lookup_rule_by_rule_result(policy, rr);
	if (rule == NULL) {
		// Sadly, we cannot handle this since b9d123d53140c6e369b7f2206e4e3e63dc556fd1.
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not find xccdf:Rule/@id=%s.", xccdf_rule_result_get_idref(rr));
	}
	else {
		report = xccdf_policy_report_cb(policy, XCCDF_POLICY_OUTCB_START, (void *) rule);
		if (report != 0)
			return report;
	}

	if(misc_error == 0){
		/* Verify fix if applied by calling OVAL again */
		if (check == NULL) {
			xccdf_rule_result_set_result(rr, XCCDF_RESULT_ERROR);
			_rule_add_info_message(rr, "Failed to verify applied fix: Missing xccdf:check.");
		} else {
			int new_result = xccdf_policy_check_evaluate(policy, check);
			if (new_result == XCCDF_RESULT_PASS)
				xccdf_rule_result_set_result(rr, XCCDF_RESULT_FIXED);
			else {
				xccdf_rule_result_set_result(rr, XCCDF_RESULT_ERROR);
				_rule_add_info_message(rr, "Failed to verify applied fix: Checking engine returns: %s",
					new_result <= 0 ? "internal error" : xccdf_test_result_type_get_text(new_result));
			}
		}
	}

	xccdf_rule_result_set_time_current(rr);
	return rule == NULL ? 0 : xccdf_policy_report_cb(policy, XCCDF_POLICY_OUTCB_END, (void *) rr);
}
```

无论是否执行成功，函数都会查找对应规则并在找到时触发 `XCCDF_POLICY_OUTCB_START` 回调；若先前无杂项错误，则用最后一个 check 再次调用 `xccdf_policy_check_evaluate` 做修复后验证：检查通过则把结果置为 `XCCDF_RESULT_FIXED`；检查返回非通过，或 rule-result 没有保存 check，则把结果置为 `XCCDF_RESULT_ERROR` 并追加“Failed to verify applied fix”消息；`check==NULL` 时提示缺少 check。最后更新 rule-result 时间，并触发 `OUTCB_END` 回调。修复结果因此只可能为 `FAIL`、`FIXED` 或 `ERROR`，不是“执行脚本退出 0 即固定”。

### 20. 修复脚本类型、解释器与头部选择

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:1310-1350`**

```c
static int _write_script_header_to_fd(struct xccdf_policy *policy, struct xccdf_result *result, const char *sys, const char *input_file_name, const char *tailoring_file_name, int output_fd, int raw)
{
	if (!(oscap_streq(sys, "") || oscap_streq(sys, "urn:xccdf:fix:script:sh") || oscap_streq(sys, "urn:xccdf:fix:commands") ||
		  oscap_streq(sys, "urn:xccdf:fix:script:ansible") || oscap_streq(sys, "urn:redhat:osbuild:blueprint") || oscap_streq(sys, "urn:xccdf:fix:script:kickstart") ))
		return 0; // no header required

	const char *oscap_version = oscap_get_version();
	char *how_to_apply = "";
	char *format = (char *)sys;
	char *remediation_type = "Unknown";
	char *shebang_with_newline = "";

	if (oscap_streq(sys, "urn:xccdf:fix:script:ansible")) {
		how_to_apply = "# $ ansible-playbook -i \"localhost,\" -c local playbook.yml\n"
		               "# $ ansible-playbook -i \"192.168.1.155,\" playbook.yml\n"
		               "# $ ansible-playbook -i inventory.ini playbook.yml";
		format = "ansible";
		remediation_type = "Ansible Playbook";
	}

	if (oscap_streq(sys, "urn:redhat:osbuild:blueprint")) {
		how_to_apply = "# composer-cli blueprints push blueprint.toml";
		format = "blueprint";
		remediation_type = "Blueprint";
	}

	if (oscap_streq(sys, "") || oscap_streq(sys, "urn:xccdf:fix:script:sh") || oscap_streq(sys, "urn:xccdf:fix:commands")) {
		how_to_apply = "# $ sudo ./remediation-script.sh";
		format = "bash";
		remediation_type = "Bash Remediation Script";
		shebang_with_newline = "#!/usr/bin/env bash\n";
	}

	if (oscap_streq(sys, "urn:xccdf:fix:script:kickstart")) {
		how_to_apply = "# Review the kickstart and customize the kickstart for your deployment.\n"
			"# Pay attention to items marked as \"required for security compliance\".\n"
			"# Install the operating system using this kickstart.";
		format = "kickstart";
		remediation_type = "Kickstart";
	}

```

`_write_script_header_to_fd` 只对空系统 URI、`script:sh`、`commands`、`script:ansible`、`osbuild:blueprint`、`script:kickstart` 生成头部，其他类型直接返回 0。根据不同系统 URI，它设置如何应用的说明、头部格式名、修复类型名称，以及 Bash 类型的 shebang `#!/usr/bin/env bash`；Ansible 给出本地与 inventory playbook 的调用示例，blueprint 给出 `composer-cli blueprints push blueprint.toml`，kickstart 提示审阅并用于安装。函数后续会按 profile 模式或结果模式填充头部字段。Bash 脚本与 Ansible/blueprint/kickstart 的头部结构在此分流。

### 21. 修复脚本生成入口：profile 模式与结果模式

**节选位置：`src/XCCDF_POLICY/xccdf_policy_remediate.c:2087-2155`**

```c
int xccdf_policy_generate_fix(struct xccdf_policy *policy, struct xccdf_result *result, const char *sys, const char *input_file_name, struct oscap_source *tailoring, int output_fd, int raw)
{
	__attribute__nonnull__(policy);
	int ret = 0;
	const char *tailoring_file_name = tailoring ? oscap_source_get_filepath(tailoring) : NULL;

	struct oscap_list *rules_to_fix = oscap_list_new();
	if (result == NULL) {
		// No TestResult is available. Generate fix from the stock profile.
		dI("Generating profile-oriented fixes for policy(profile/@id=%s)", xccdf_policy_get_id(policy));
		struct xccdf_benchmark *benchmark = xccdf_policy_get_benchmark(policy);

		if (benchmark == NULL) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not find benchmark model for policy id='%s' when generating fixes.", xccdf_policy_get_id(policy));
			oscap_list_free(rules_to_fix, NULL);
			return 1;
		}

		if (_write_script_header_to_fd(policy, result, sys, input_file_name, tailoring_file_name, output_fd, raw) != 0) {
			oscap_list_free(rules_to_fix, NULL);
			return 1;
		}

		struct xccdf_item_iterator *item_it = xccdf_benchmark_get_content(benchmark);
		while (xccdf_item_iterator_has_more(item_it)) {
			struct xccdf_item *item = xccdf_item_iterator_next(item_it);
			ret = _xccdf_item_recursive_gather_selected_rules(policy, item, rules_to_fix);
			if (ret != 0)
				break;
		}
		xccdf_item_iterator_free(item_it);
	}
	else {
		dI("Generating result-oriented fixes for policy(result/@id=%s)", xccdf_result_get_id(result));

		if (_write_script_header_to_fd(policy, result, sys, input_file_name, tailoring_file_name, output_fd, raw) != 0) {
			oscap_list_free(rules_to_fix, NULL);
			return 1;
		}

		struct xccdf_rule_result_iterator *rr_it = xccdf_result_get_rule_results(result);
		while (xccdf_rule_result_iterator_has_more(rr_it)) {
			struct xccdf_rule_result *rr = xccdf_rule_result_iterator_next(rr_it);
			if (xccdf_rule_result_get_result(rr) != XCCDF_RESULT_FAIL)
				continue;
			struct xccdf_rule *rule = _lookup_rule_by_rule_result(policy, rr);
			oscap_list_add(rules_to_fix, rule);
		}
		xccdf_rule_result_iterator_free(rr_it);
	}

	// Ansible Playbooks are generated using a different function because
	// in Ansible we have to generate variables first and then tasks
	if (strcmp(sys, "urn:xccdf:fix:script:ansible") == 0) {
		ret = _xccdf_policy_generate_fix_ansible(rules_to_fix, policy, sys, output_fd);
	} else if (strcmp(sys, "urn:redhat:osbuild:blueprint") == 0) {
		ret = _xccdf_policy_generate_fix_blueprint(rules_to_fix, policy, sys, output_fd, raw);
	} else if (strcmp(sys, "urn:xccdf:fix:script:kickstart") == 0) {
		ret = _xccdf_policy_generate_fix_kickstart(rules_to_fix, policy, sys, input_file_name, tailoring, raw, output_fd);
	} else if (strcmp(sys, "urn:xccdf:fix:script:bootc") == 0) {
		ret = _xccdf_policy_generate_fix_bootc(rules_to_fix, policy, sys, output_fd);
	} else {
		ret =  _xccdf_policy_generate_fix_other(rules_to_fix, policy, sys, output_fd);
	}

	oscap_list_free(rules_to_fix, NULL);

	return ret;
}
```

`xccdf_policy_generate_fix` 根据 `result` 是否为空选择两种模式：为空时从基准顶层遍历所有条目，调用递归收集函数取出已选中的规则；不为空时遍历全部 rule-result，只把结果为 `FAIL` 的规则加入待修复列表。两种模式都先写脚本头部。随后按系统 URI 分派生成器：Ansible 走 `_xccdf_policy_generate_fix_ansible`，osbuild blueprint 走 blueprint 生成器，kickstart 走 kickstart 生成器，bootc 走 bootc 生成器，其余走通用脚本生成器。最后释放规则列表并返回结果。该入口对应 `oscap xccdf generate fix` 的两种主要调用方式。

## 三、SCE 检查引擎与 XSLT 报告转换

### 22. SCE 检查入口：脚本定位与 100 偏移结果码

**节选位置：`src/SCE/sce_engine.c:368-426`**

```c
xccdf_test_result_type_t sce_engine_eval_rule(struct xccdf_policy *policy, const char *rule_id, const char *id, const char *href,
		struct xccdf_value_binding_iterator *value_binding_it,
		struct xccdf_check_import_iterator *check_import_it,
		void *usr)
{
	dI("Executing SCE check '%s'", href);
	struct sce_parameters* parameters = (struct sce_parameters*)usr;
	const char* xccdf_directory = parameters->xccdf_directory;
	bool use_sce_wrapper = false; // use osca-run-sce-script ?

	char* tmp_href = oscap_sprintf("%s/%s", xccdf_directory, href);

	if (access(tmp_href, F_OK))
	{
		// we only do this check to provide helpful error message
		// there is an inherent race condition, the file might
		// not exist anymore at the time we execve it!

		// the script hasn't been found, perhaps another sce instance
		// with a different XCCDF directory can find it?
		oscap_seterr(OSCAP_EFAMILY_SCE, "SCE couldn't find script file '%s'. "
				"Expected location: '%s'.", href, tmp_href);
		free(tmp_href);
		return XCCDF_RESULT_NOT_CHECKED;
	}

	if (access(tmp_href, F_OK | X_OK))
	{
		// use the sce wrapper if it's not possible to acquire +x rights
		use_sce_wrapper = true;
		dI("%s isn't executable, oscap-run-sce-script will be used.", tmp_href);
	}

	// all the result codes are shifted by 100, because otherwise syntax errors in scripts
	// or even their nonexistence would cause XCCDF_RESULT_PASS to be the result

	char* argvp[3] = {
		tmp_href,
		tmp_href, // the second tmp_href is added in case we use the wrapper (oscap-run-sce-script)
		NULL      // which need the path of the script to eval as first parameter.
	};

	// bound values in KEY=VALUE form, ready to be passed as environment variables
	char ** env_values = malloc(10 * sizeof(char * ));
	size_t env_value_count = 10;
	const size_t index_of_first_env_value_not_compiled_in = 10;

	env_values[0] = "PATH=/bin:/sbin:/usr/bin:/usr/local/bin:/usr/sbin";

	env_values[1] = "XCCDF_RESULT_PASS=101";
	env_values[2] = "XCCDF_RESULT_FAIL=102";
	env_values[3] = "XCCDF_RESULT_ERROR=103";
	env_values[4] = "XCCDF_RESULT_UNKNOWN=104";
	env_values[5] = "XCCDF_RESULT_NOT_APPLICABLE=105";
	env_values[6] = "XCCDF_RESULT_NOT_CHECKED=106";
	env_values[7] = "XCCDF_RESULT_NOT_SELECTED=107";
	env_values[8] = "XCCDF_RESULT_INFORMATIONAL=108";
	env_values[9] = "XCCDF_RESULT_FIXED=109";

```

`sce_engine_eval_rule` 把 XCCDF 文件所在目录与 `href` 拼成脚本路径，访问失败时写入“找不到 SCE 脚本”错误并返回 `NOT_CHECKED`（注释说明该检查存在竞态，只为提供更友好的错误）；若脚本存在但不可执行，则标记使用 `oscap-run-sce-script` 包装器。注释强调所有结果码整体偏移 100，避免脚本语法错误或不存在的脚本被误当成 `PASS`（退出码 0 与 100 的差异）。argv 同时放入脚本路径两次，第二个路径用于包装器作为参数。环境变量初值包含 PATH 与 101 至 109 的 XCCDF 结果常量。

### 23. SCE 值绑定到环境变量

**节选位置：`src/SCE/sce_engine.c:427-510`**

```c
	while (xccdf_value_binding_iterator_has_more(value_binding_it))
	{
		struct xccdf_value_binding* binding = xccdf_value_binding_iterator_next(value_binding_it);

		void *new_env_values = realloc(env_values, (env_value_count + 3) * sizeof(char *));
		if (new_env_values == NULL) {
			dE("Unable to re-allocate memory");
			free_env_values(env_values, index_of_first_env_value_not_compiled_in, env_value_count);
			return XCCDF_RESULT_ERROR;
		}
		env_values = new_env_values;

		char* name = xccdf_value_binding_get_name(binding);
		xccdf_value_type_t type = xccdf_value_binding_get_type(binding);
		char* value = xccdf_value_binding_get_setvalue(binding);
		if (value == NULL)
		{
			value = xccdf_value_binding_get_value(binding);
			if (value == NULL) {
				value = "";
			}
		}
		xccdf_operator_t operator = xccdf_value_binding_get_operator(binding);

		char* type_str;
		switch (type)
		{
		case XCCDF_TYPE_BOOLEAN:
			type_str = "BOOLEAN";
			break;
		case XCCDF_TYPE_NUMBER:
			type_str = "NUMBER";
			break;
		case XCCDF_TYPE_STRING:
			type_str = "STRING";
			break;
		default:
			assert(0);
			type_str = NULL;
			break;
		}

		char* env_type_entry = oscap_sprintf("XCCDF_TYPE_%s=%s", name, type_str);
		char* env_value_entry = oscap_sprintf("XCCDF_VALUE_%s=%s", name, value);

		char* operator_str;
		switch (operator)
		{
		case XCCDF_OPERATOR_EQUALS:
			operator_str = "EQUALS";
			break;
		case XCCDF_OPERATOR_NOT_EQUAL:
			operator_str = "NOT_EQUAL";
			break;
		case XCCDF_OPERATOR_GREATER:
			operator_str = "GREATER";
			break;
		case XCCDF_OPERATOR_GREATER_EQUAL:
			operator_str = "GREATER_EQUAL";
			break;
		case XCCDF_OPERATOR_LESS:
			operator_str = "LESS";
			break;
		case XCCDF_OPERATOR_LESS_EQUAL:
			operator_str = "LESS_EQUAL";
			break;
		case XCCDF_OPERATOR_PATTERN_MATCH:
			operator_str = "PATTERN_MATCH";
			break;
		default:
			assert(0);
			operator_str = NULL;
			break;
		}

		char* env_operator_entry = oscap_sprintf("XCCDF_OPERATOR_%s=%s", name, operator_str);

		env_values[env_value_count] = env_type_entry;
		env_value_count++;
		env_values[env_value_count] = env_value_entry;
		env_value_count++;
		env_values[env_value_count] = env_operator_entry;
		env_value_count++;
	}
```

代码遍历 XCCDF 值绑定迭代器，每次为三个环境变量扩容：把值绑定的名称、类型、值与操作符分别转成 `XCCDF_TYPE_<name>`、`XCCDF_VALUE_<name>`、`XCCDF_OPERATOR_<name>`；类型映射为 BOOLEAN、NUMBER、STRING，操作符映射为 EQUALS、NOT_EQUAL、GREATER、GREATER_EQUAL、LESS、LESS_EQUAL、PATTERN_MATCH，未知枚举触发 `assert(0)`。`set-value` 优先于 `value`，两者皆空时用空串。扩容失败时释放已有环境变量并返回 `ERROR`。因此 SCE 脚本可通过环境变量读取绑定值与比较语义，而不只依赖命令行参数。

### 24. SCE 子进程输出回收、退出码解码与结果记录

**节选位置：`src/SCE/sce_engine.c:620-726`**

```c
						strerror(errno));
				free_env_values(env_values, index_of_first_env_value_not_compiled_in, env_value_count);
				return XCCDF_RESULT_ERROR;
			}
			retval = fcntl(stderr_pipefd[0], F_SETFL, flag_stderr | O_NONBLOCK);
			if (retval == -1) {
				oscap_seterr(OSCAP_EFAMILY_SCE,
						"Failed to set nonblocking flag on stderr pipe: %s",
						strerror(errno));
				free_env_values(env_values, index_of_first_env_value_not_compiled_in, env_value_count);
				return XCCDF_RESULT_ERROR;
			}

			// we have to read from both pipes at the same time to avoid stalling
			struct oscap_string *stdout_string = oscap_string_new();
			struct oscap_string *stderr_string = oscap_string_new();

			bool stdout_eof = false;
			bool stderr_eof = false;

			while (!stdout_eof || !stderr_eof) {
				if (!stdout_eof)
					_pipe_try_read_into_string(stdout_pipefd[0], stdout_string, &stdout_eof);

				if (!stderr_eof)
					_pipe_try_read_into_string(stderr_pipefd[0], stderr_string, &stderr_eof);

				// sleep for 10ms to avoid wasting CPU
				usleep(10 * 1000);
			}

			close(stdout_pipefd[0]);
			close(stderr_pipefd[0]);

			char *stdout_buffer = oscap_string_bequeath(stdout_string);
			char *stderr_buffer = oscap_string_bequeath(stderr_string);

			// we are the parent process
			int wstatus;
			waitpid(fork_result, &wstatus, 0);

			// we subtract 100 here to shift the exit code to xccdf_test_result_type_t enum range
			int raw_result = WEXITSTATUS(wstatus) - 100;
			if (raw_result <= 0 || raw_result > XCCDF_RESULT_FIXED)
			{
				// the script returned invalid exit code, we need to safeguard us against that
				raw_result = XCCDF_RESULT_ERROR;
			}

			struct sce_session* session = sce_parameters_get_session(parameters);
			if (session)
			{
				struct sce_check_result* check_result = sce_check_result_new();
				sce_check_result_set_href(check_result, tmp_href);
				char *base_name = oscap_basename(tmp_href);
				sce_check_result_set_basename(check_result, base_name);
				free(base_name);
				sce_check_result_set_stdout(check_result, stdout_buffer);
				sce_check_result_set_stderr(check_result, stderr_buffer);
				sce_check_result_set_exit_code(check_result, WEXITSTATUS(wstatus));
				sce_check_result_set_xccdf_result(check_result, (xccdf_test_result_type_t)raw_result);

				for (size_t i = 0; i < env_value_count; ++i)
				{
					sce_check_result_add_environment_variable(check_result, env_values[i]);
				}

				sce_session_add_check_result(session, check_result);
			}

			free_env_values(env_values, index_of_first_env_value_not_compiled_in, env_value_count);

			// lets interpret the check imports passed to us
			xccdf_check_import_iterator_reset(check_import_it);
			while (xccdf_check_import_iterator_has_more(check_import_it))
			{
				struct xccdf_check_import * check_import = xccdf_check_import_iterator_next(check_import_it);
				const char *name = xccdf_check_import_get_name(check_import);

				if (strcmp(name, "stdout") == 0)
				{
					xccdf_check_import_set_content(check_import, stdout_buffer);
				}
				else if (strcmp(name, "stderr") == 0)
				{
					xccdf_check_import_set_content(check_import, stderr_buffer);
				}
			}

			free(tmp_href);
			free(stdout_buffer);
			free(stderr_buffer);

			return (xccdf_test_result_type_t)raw_result;
		}
	}
	else
	{
		free_env_values(env_values, index_of_first_env_value_not_compiled_in, env_value_count);

		close(stdout_pipefd[0]);
		close(stdout_pipefd[1]);
		close(stderr_pipefd[0]);
		close(stderr_pipefd[1]);
		return XCCDF_RESULT_ERROR;
	}
}
```

父进程把 stdout 与 stderr 两个管道都设为非阻塞，然后在两个流都未到 EOF 前循环读取，每轮 `usleep(10 * 1000)` 即休眠 10 毫秒；读取完成后关闭读端、取出字符串、`waitpid` 等待子进程。子进程退出码减去 100 得到 XCCDF 结果枚举，若结果小于等于 0 或大于 `XCCDF_RESULT_FIXED` 则强制改为 `XCCDF_RESULT_ERROR`。若配置了 SCE 会话，则创建检查结果记录 href、basename、stdout、stderr、原始退出码、映射后的 XCCDF 结果与全部环境变量并加入会话；同时把 stdout/stderr 写入名为 `stdout`/`stderr` 的 check import 内容。最后释放临时路径与缓冲区并返回结果。

### 25. XSLT 转换：路径解析、命名空间兼容与参数引号

**节选位置：`src/source/xslt.c:110-192`**

```c
static xmlDoc *apply_xslt_path_internal(struct oscap_source *source, const char *xsltfile, const char **params, const char *path_to_xslt, xsltStylesheet **stylesheet)
{
	xmlDoc *doc = oscap_source_get_xmlDoc(source);
	if (doc == NULL || stylesheet == NULL || xsltfile == NULL) {
		return NULL;
	}

	size_t argc = 0;
	while(params[argc]) argc += 2;

	// Should we change all XCCDF namespaces (versioned) to one?
	// This is a workaround needed to make XSLTs work with multiple versions.
	// (currently 1.1 and 1.2)
	bool ns_workaround = false;

	/* is it an absolute path? */
	char *xsltpath;
	if (strstr(xsltfile, "/") == xsltfile) {
		xsltpath = oscap_strdup(xsltfile);
		if (access(xsltpath, R_OK)) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "XSLT file '%s' not found when trying to transform '%s'",
				xsltfile, oscap_source_readable_origin(source));
			free(xsltpath);
			return NULL;
		}
	}
	else {
		xsltpath = oscap_sprintf("%s%s%s", path_to_xslt, "/", xsltfile);
		if (access(xsltpath, R_OK)) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "XSLT file '%s' not found in path '%s' when trying to transform '%s'",
				xsltfile, path_to_xslt, oscap_source_readable_origin(source));
			free(xsltpath);
			return NULL;
		}

		if (strcmp(xsltfile, "xccdf-report.xsl") == 0 ||
				strcmp(xsltfile, "legacy-fix.xsl") == 0 ||
				strcmp(xsltfile, "xccdf-guide.xsl") == 0)
			ns_workaround = true;
	}

	*stylesheet = xsltParseStylesheetFile(BAD_CAST xsltpath);
	if (*stylesheet == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not parse XSLT file '%s'", xsltpath);
		free(xsltpath);
		return NULL;
	}

	if (ns_workaround) {
		if (xccdf_ns_xslt_workaround(doc, xmlDocGetRootElement(doc)) != 0) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "Had problems employing XCCDF XSLT namespace workaround for XML document '%s'",
				oscap_source_readable_origin(source));
			free(xsltpath);
			xsltFreeStylesheet(*stylesheet);
			*stylesheet = NULL;
			return NULL;
		}
	}

	char **args = calloc(argc + 1, sizeof(char *));

	for (size_t i = 0; i < argc; i += 2) {
		args[i] = (char*) params[i];
		if (params[i+1]) args[i+1] = oscap_sprintf("'%s'", params[i+1]);
	}

	xmlDoc *transformed = xsltApplyStylesheet(*stylesheet, doc, (const char **) args);
	for (size_t i = 0; args[i]; i += 2) {
		free(args[i+1]);
	}
	free(args);
	if (transformed == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not apply XSLT %s to XML file: %s", xsltpath,
			oscap_source_readable_origin(source));
		free(xsltpath);
		xsltFreeStylesheet(*stylesheet);
		*stylesheet = NULL;
		return NULL;
	}
	free(xsltpath);
	return transformed;

}
```

`apply_xslt_path_internal` 从源取得 XML DOM，统计参数对数（每对键值占两项）；若 XSLT 文件以 `/` 开头则视为绝对路径，否则拼到 `path_to_xslt` 目录下并检查可读性。仅当文件名是 `xccdf-report.xsl`、`legacy-fix.xsl` 或 `xccdf-guide.xsl`（且非绝对路径）时启用 XCCDF 命名空间兼容修正，把 1.1 命名空间改成 1.2。随后解析样式表，按需执行命名空间修正；把每个参数值用单引号包裹后构造参数数组，调用 `xsltApplyStylesheet` 转换 XML，转换失败时释放样式表并返回空。该函数是报告、指南与部分修复生成的共同 XSLT 通道。

## 四、远程与容器包装脚本

### 26. `oscap-ssh`：选项路径重写与输入文件约定

**节选位置：`utils/oscap-ssh:214-271`**

```bash
# We have to rewrite various paths to a remote temp dir
for i in $(seq 0 `expr $# - 1`); do
    let j=i+1

    case "${oscap_args[i]}" in
    ("--tailoring-file")
        LOCAL_TAILORING_PATH=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/tailoring.xml"
      ;;
    ("--stig-viewer")
	STIG_RESULTS=${oscap_args[j]}
	oscap_args[j]="$REMOTE_TEMP_DIR/stig_results.xml"
      ;;
    ("--local-files")
        LOCAL_LOCAL_FILES_PATH=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/local_files"
      ;;
    ("--cpe")
        LOCAL_CPE_PATH=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/cpe.xml"
      ;;
    ("--variables")
        LOCAL_VARIABLES_PATH=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/variables.xml"
      ;;
    ("--directives")
        LOCAL_DIRECTIVES_PATH=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/directives.xml"
      ;;
    ("--results")
        TARGET_RESULTS=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/results.xml"
      ;;
    ("--results-arf")
        TARGET_RESULTS_ARF=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/results-arf.xml"
      ;;
    ("--report")
        TARGET_REPORT=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/report.html"
      ;;
    ("--syschar")
        TARGET_SYSCHAR=${oscap_args[j]}
        oscap_args[j]="$REMOTE_TEMP_DIR/syschar.xml"
      ;;
    ("--oval-results")
        OVAL_RESULTS="yes"
      ;;
    *)
      ;;
    esac
done

if [ "$1" != "--v" ] && [ "$1" != "--version" ] && [ "$1" != "-h" ] && [ "$1" != "--help" ]; then
    # Last argument should be the content path
    LOCAL_CONTENT_PATH="${oscap_args[`expr $# - 1`]}"
    oscap_args[`expr $# - 1`]="$REMOTE_TEMP_DIR/input.xml"
fi
```

脚本把 `oscap` 参数逐个复制到数组并重写路径型选项：`--tailoring-file`、`--cpe`、`--variables`、`--directives` 改为远端临时目录下的固定文件名并记录本地路径；`--results`、`--stig-viewer`、`--results-arf`、`--report`、`--syschar` 改为远端固定输出名并记录本地目标；`--local-files` 改为远端 `local_files` 目录；`--oval-results` 置标记。除版本/帮助外，最后一个参数被视为输入内容路径，改写成远端 `input.xml`。随后对收集到的本地路径逐一检查文件或目录是否存在。这种固定命名使远端 `oscap` 在受控当前目录中运行，并把任意本地路径与远端执行解耦。

### 27. `oscap-docker`：子命令、参数透传与异常退出

**节选位置：`utils/oscap-docker.in:32-96`**

```python
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='oscap docker',
                                     epilog='See `man oscap` to learn \
                                     more about OSCAP-ARGUMENTS')
    parser.add_argument('--oscap', dest='oscap_binary', default='',
                        help='Set the oscap binary to use')
    subparser = parser.add_subparsers(help="commands")

    # Scan CVEs in image
    image_cve = subparser.add_parser('image-cve', help='Scan a docker image \
                                    for known vulnerabilities.')
    image_cve.set_defaults(action="scan_cve", is_image=True)
    image_cve.add_argument('scan_target', help='Container or image to scan')

    # Scan an Image
    image = subparser.add_parser('image', help='Scan a docker image')
    image.add_argument('scan_target',
                       help='Container or image to scan')

    image.set_defaults(action="scan", is_image=True)
    # Scan a container
    container = subparser.add_parser('container', help='Scan a running docker\
                                      container of given name.')
    container.add_argument('scan_target',
                           help='Container or image to scan')
    container.set_defaults(action="scan", is_image=False)

    # Scan CVEs in container
    container_cve = subparser.add_parser('container-cve', help='Scan a \
                                         running container for known \
                                         vulnerabilities.')

    container_cve.set_defaults(action="scan_cve", is_image=False)
    container_cve.add_argument('scan_target',
                               help='Container or image to scan')

    args, leftover_args = parser.parse_known_args()

    if "action" not in args:
        parser.print_help()
        sys.exit(2)

    try:
        ODS = OscapDockerScan(args.scan_target, args.is_image, args.oscap_binary)
        if args.action == "scan":
            rc = OscapDockerScan.scan(ODS, leftover_args)
        elif args.action == "scan_cve":
            rc = OscapDockerScan.scan_cve(ODS, leftover_args)
        else:
            parser.print_help()
            sys.exit(2)

    except (ValueError, RuntimeError) as e:
        raise e
        sys.exit(255)
    except(FileNotFoundError) as e:
        sys.stderr.write("Target {0} not found.\n".format(target))
        sys.exit(255)
    except Exception as exc:
        traceback.print_exc(file=sys.stdout)
        sys.stderr.write("!!! WARNING !!! This software has crashed, so you should "
                         "check that no temporary container is still running\n")
        sys.exit(255)

    sys.exit(rc)
```

脚本用 argparse 定义 `--oscap` 与四个子命令：`image-cve`、`container-cve` 把 action 设为 `scan_cve`，`image`、`container` 设为 `scan`，前两者 `is_image` 为真、后两者为假；每个子命令要求一个 `scan_target` 位置参数，并用 `parse_known_args` 把剩余参数保留给外部 `oscap`。未提供子命令时打印帮助并以 2 退出；正常路径构造 `OscapDockerScan` 并调用 `scan` 或 `scan_cve`，最后以返回码退出。异常处理中 `ValueError`/`RuntimeError` 直接重新抛出，其后的 `sys.exit(255)` 不可达；`FileNotFoundError` 分支格式化消息时引用了未定义的变量 `target`，可能再触发 `NameError`；其他异常打印 traceback，并警告临时容器可能仍在运行，以 255 退出。

## 静态观察与未执行声明

- 本注释全部内容来自固定提交源码与脚本的静态阅读，没有运行 `oscap`、SCE 引擎、修复脚本、XSLT 转换、`oscap-ssh`、`oscap-docker`、SSH/SCP 或容器命令。
- 静态可见边界：`--local-files` 对非 1.3 数据流只发警告而未清空字段；数据流远端组件返回 -2 时递归按成功继续；catalog 依赖按 `name` 落盘且递归深度上限为 30；修复候选“不重启优先”于“低破坏性”；修复脚本执行退出码不直接决定 `FIXED`，而是以重新检查为准，重新检查前 `check==NULL` 记 `ERROR`；SCE 通过退出码加 100 区分正常结果与脚本错误，不行使的可执行权限由包装器兜底；XSLT 仅对三个指定文件名做 XCCDF 命名空间兼容；`oscap-ssh` 固定远端文件名、`oscap-docker` 异常分支引用未定义变量。以上均未在运行环境复现，未实测。
- 需要核对原文时，按每节题注的 `路径:起-止` 打开 [上游原文/README.md](../上游原文/README.md) 所列归档目录中的对应文件；完整性校验见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
