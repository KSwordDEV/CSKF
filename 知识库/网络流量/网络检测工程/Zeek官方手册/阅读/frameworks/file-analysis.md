# File Analysis Framework

## Supported Protocols

Zeek ships with file analysis for the following protocols:
`FTP <plugin-zeek-ftp>`,
`HTTP <plugin-zeek-http>`,
`IRC <plugin-zeek-irc>`,
`Kerberos <plugin-zeek-krb>`,
`MIME <plugin-zeek-mime>`,
`RDP <plugin-zeek-rdp>`,
`SMTP <plugin-zeek-smtp>`, and
`SSL/TLS/DTLS <plugin-zeek-ssl>`.
Protocol analyzers are regular `Zeek plugins <writing-plugins>`, so users
are welcome to provide additional ones in separate Zeek packages.

## File Lifecycle Events

The key events that may occur during the lifetime of a file are:
`file_new`, `file_over_new_connection`,
`file_sniff`, `file_timeout`, `file_gap`, and
`file_state_remove`.  Handling any of these events provides
some information about the file such as which network
`connection` and protocol are transporting the file, how many
bytes have been transferred so far, and its MIME type.

Here's a simple example:

[file_analysis_01.zeek](../../上游原文/frameworks/file_analysis_01.zeek)

```zeek
event connection_state_remove(c: connection)
    {
    print "connection_state_remove";
    print c$uid;
    print c$id;
    for ( s in c$service )
        print s;
    }

event file_state_remove(f: fa_file)
    {
    print "file_state_remove";
    print f$id;
    for ( cid in f$conns )
        {
        print f$conns[cid]$uid;
        print cid;
        }
    print f$source;
    }

```

```console
$ zeek -r http/get.trace file_analysis_01.zeek
file_state_remove
FakNcS1Jfe01uljb3
CHhAvVGS1DHFjwGM9
[orig_h=141.142.228.5, orig_p=59856/tcp, resp_h=192.150.187.43, resp_p=80/tcp]
HTTP
connection_state_remove
CHhAvVGS1DHFjwGM9
[orig_h=141.142.228.5, orig_p=59856/tcp, resp_h=192.150.187.43, resp_p=80/tcp]
HTTP
```

This doesn't perform any interesting analysis yet, but does highlight
the similarity between analysis of connections and files.  Connections
are identified by the usual 5-tuple or a convenient UID string while
files are identified just by a string of the same format as the
connection UID.  So there's unique ways to identify both files and
connections and files hold references to a connection (or connections)
that transported it.

## File Type Identification

Zeek ships with its own library of content signatures to determine the type of a
file, conveyed as MIME types in the `file_sniff` event. You can find
those signatures in the Zeek distribution's `scripts/base/frameworks/files/magic/`
directory. (Despite the name, Zeek does *not* rely on libmagic for content analysis.)

## Adding Analysis

Zeek supports customized file analysis via *file analyzers* that users can
attach to observed files. You can attach analyzers selectively to individual
files, or register them for auto-attachment under certain conditions. Once
attached, file analyzers start receiving the contents of files as Zeek parses
them from ongoing network connections.

Zeek comes with the following built-in analyzers:

- `plugin-zeek-filedataevent` to access file content via
  events (as data streams or content chunks),
- `plugin-zeek-fileentropy` to compute various entropy for a file,
- `plugin-zeek-fileextract` to extract files to disk,
- `plugin-zeek-filehash` to produce common hash values for files,
- `plugin-zeek-pe` to parse executables in PE format, and
- `plugin-zeek-x509` to extract information about x509 certificates.

Like protocol parsers, file analyzers are regular `Zeek plugins
<writing-plugins>`. Users are free to contribute additional ones via Zeek
packages.

### Per-file analyzer registration

To attach an analyzer to a specific file, call `Files::add_analyzer`
with the analyzer's component tag (such as `Files::ANALYZER_MD5`;
consult the above analyzers for details). Some file analyzers support parameters
that you can provide to this function via a `Files::AnalyzerArgs`
record, while others introduce additional event types and tunable script-layer
settings.

You can add multiple analyzers to a file, and add the same analyzer type
multiple times, assuming you use varying `Files::AnalyzerArgs`
parameterization. You may remove these selectively from files via calls to
`Files::remove_analyzer`. You may also enable and disable file
analyzers globally by calling `Files::enable_analyzer` and
`Files::disable_analyzer`, respectively.

### Generic analyzer registration

The framework provides mechanisms for automatically attaching analyzers to
files. For example, the `Files::register_for_mime_types` function
ensures that Zeek automatically attaches a given analyzer to all files of a
given MIME type. For fully customized auto-attachment logic take a look at
`Files::register_analyzer_add_callback`, and refer to
[base/frameworks/files/main.zeek](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripts/base/frameworks/files/main.zeek.rst)
for additional APIs and data structures.

Regardless of which file analyzers end up acting on a file, general
information about the file (e.g. size, time of last data transferred,
MIME type, etc.) is logged in `files.log`.

### Protocol-specific state

Some protocol analyzers redefine the `fa_file` record to add additional
state. For example, `base/protocols/http/entities.zeek`, which Zeek loads by
default as part of the HTTP analyzer, makes the transaction's
`HTTP::Info` record available via `f$http` to provide HTTP
context. As always, make sure to test the presence of optional fields via the
`a?$b` `record field operator <record-field-operators>` before accessing
them.

### Examples

#### File hashing

The following script uses the MD5 file analyzer to calculate the hashes of plain
text files:

[file_analysis_02.zeek](../../上游原文/frameworks/file_analysis_02.zeek)

```zeek
event file_sniff(f: fa_file, meta: fa_metadata)
    {
	if ( ! meta?$mime_type ) return;
    print "new file", f$id;
    if ( meta$mime_type == "text/plain" )
        Files::add_analyzer(f, Files::ANALYZER_MD5);
    }

event file_hash(f: fa_file, kind: string, hash: string)
    {
    print "file_hash", f$id, kind, hash;
    }

```

```console
$ zeek -r http/get.trace file_analysis_02.zeek
new file, FakNcS1Jfe01uljb3
file_hash, FakNcS1Jfe01uljb3, md5, 397168fd09991a0e712254df7bc639ac
```

#### File extraction

The following example sets up extraction of observed files to disk:

```zeek
global idx: count = 0;

event file_new(f: fa_file)
    {
    Files::add_analyzer(f, Files::ANALYZER_EXTRACT,
                        [$extract_filename=fmt("file-%04d", ++idx)]);
    }
```

The file extraction analyzer now writes the content of each observed file to a
separate file on disk. The output file name results from concatenating the
`FileExtract::prefix` (normally `./extract_files/`) and the
enumerated `file-NNNN` strings.

In a production setting you'll likely want to include additional information in
the output, for example from state attached to the provided file record. The
Zeek distribution ships with a starting point for such approaches: the
`policy/frameworks/files/extract-all-files.zeek` script. For additional
configurability, take a look at the [file-extraction](https://github.com/hosom/file-extraction) Zeek package.

#### Script-level content analysis

The `FileDataEvent` analyzer provides script-layer access to file content for
customized analysis. Since observed files can be very large, Zeek cannot buffer
these files and provide their entire content to the script layer once
complete. Instead, the `FileDataEvent` analyzer reflects the incremental
nature of file content as Zeek observes it, and supports two types of events to
allow you to process it: user-provided *stream events* receive new file content
as supplied by connection-oriented protocols, while *chunk events* receive
observed data as provided by protocols that do not feature stream semantics.

The following example manually computes the SHA256 hash of each observed file by
building up hash state and feeding streamed file content into the hash
computation. When Zeek removes a file's state (because it has fully observed it,
or perhaps because its state is timing out), it prints the resulting hash to the
console:

```zeek
global hashstate: table[string] of opaque of sha256;

event file_stream(f: fa_file, data: string)
    {
    if ( f$id !in hashstate )
        hashstate[f$id] = sha256_hash_init();

    sha256_hash_update(hashstate[f$id], data);
    }

event file_new(f: fa_file)
    {
    Files::add_analyzer(f, Files::ANALYZER_DATA_EVENT, [$stream_event=file_stream]);
    }

event file_state_remove(f: fa_file)
    {
    if ( f$id in hashstate )
        {
        print(sha256_hash_finish(hashstate[f$id]));
        delete hashstate[f$id];
        }
    }
```

Be careful with this approach, as it can quickly prove expensive to route all
file content through the script layer. Make sure to add the analyzer only for
relevant files, and consider removing it via `Files::remove_analyzer`
when you no longer require content analysis. For performance-critical
applications a new file analyzer plugin could be a better approach.

## Input Framework Integration

The FAF comes with a simple way to integrate with the [Input
Framework](input.md), so that Zeek can analyze files from external sources
in the same way it analyzes files that it sees coming over traffic from
a network interface it's monitoring.  It only requires a call to
`Input::add_analysis`:

[file_analysis_03.zeek](../../上游原文/frameworks/file_analysis_03.zeek)

```zeek
redef exit_only_after_terminate = T;

event file_new(f: fa_file)
    {
    print "new file", f$id;
    Files::add_analyzer(f, Files::ANALYZER_MD5);
    }

event file_state_remove(f: fa_file)
    {
    print "file_state_remove";
    Input::remove(f$source);
    terminate();
    }

event file_hash(f: fa_file, kind: string, hash: string)
    {
    print "file_hash", f$id, kind, hash;
    }

event zeek_init()
    {
    local source: string = "./myfile";
    Input::add_analysis([$source=source, $name=source]);
    }

```

Note that the "source" field of `fa_file` corresponds to the
"name" field of `Input::AnalysisDescription` since that is what
the input framework uses to uniquely identify an input stream.

Example output of the above script may be:

```console
$ echo "Hello world" > myfile
$ zeek file_analysis_03.zeek
new file, FZedLu4Ajcvge02jA8
file_hash, FZedLu4Ajcvge02jA8, md5, f0ef7081e1539ac00ef5b761b4fb01b3
file_state_remove
```

Nothing that special, but it at least verifies the MD5 file analyzer
saw all the bytes of the input file and calculated the checksum
correctly!


---

## 来源与格式说明

- 标题：File Analysis Framework；发布者：The Zeek Project。
- 原文：[frameworks/file-analysis.rst](../../上游原文/frameworks/file-analysis.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/frameworks/file-analysis.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`140e8df3d8668ca886c74765810c3906a70cf3756492870e881f78f3143d9935`。
