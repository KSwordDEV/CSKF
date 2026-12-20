# Finding Potential Usage Errors

Usage errors concern variables used-but-not-guaranteed-set or
set-but-not-ever-used.  Zeek generates reports for these if you specify
the `-u` flag.  It exits after producing the report, so if it simply exits
with no output, then it did not find any usage errors.

Variables reported as "used without definition" appear to have a code path
to them the could access their value even though it has not been initialized.
If upon inspection you determine that there is no actual hazard, you can
mark the definition with an `&is_assigned` attribute to assure the optimizer
that the value will be set.

Variables reported as "assignment unused" have a value assigned to them
that is meaningless since prior to any use of that value, another value
is assigned to the same variable.  Such assignments are worth inspecting
as they sometimes reflect logic errors.  Similar logic applies to unused
event handlers, hooks, and functions.  You can suppress these reports by
adding an `&is_used` attribute to the original definition.  If the
determination is indeed incorrect, that represents a bug in Zeek's analysis,
so something to report via the Issue Tracker.


---

## 来源与格式说明

- 标题：Finding Potential Usage Errors；发布者：The Zeek Project。
- 原文：[scripting/usage.rst](../../上游原文/scripting/usage.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/scripting/usage.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`6e4129ead74f82968528b506f7036103089d8c5f0c9a3d72834420880bee97bc`。
