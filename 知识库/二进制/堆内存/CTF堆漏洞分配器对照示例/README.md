# CTF堆漏洞分配器对照示例

按 glibc 版本保存的堆内存错误示例，C 源文件中的注释即正文；不收保护解码或隐藏载荷实现。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [LICENSE](上游原文/LICENSE) — 1,067 字节
- [first_fit.c](上游原文/first_fit.c) — 1,551 字节
- [glibc_2.23/fastbin_dup.c](上游原文/glibc_2.23/fastbin_dup.c) — 1,075 字节
- [glibc_2.23/house_of_spirit.c](上游原文/glibc_2.23/house_of_spirit.c) — 2,297 字节
- [glibc_2.23/overlapping_chunks.c](上游原文/glibc_2.23/overlapping_chunks.c) — 2,927 字节
- [glibc_2.23/poison_null_byte.c](上游原文/glibc_2.23/poison_null_byte.c) — 4,399 字节
- [glibc_2.23/unsafe_unlink.c](上游原文/glibc_2.23/unsafe_unlink.c) — 3,232 字节
- [glibc_2.23/unsorted_bin_attack.c](上游原文/glibc_2.23/unsorted_bin_attack.c) — 1,544 字节
- [glibc_2.27/fastbin_dup.c](上游原文/glibc_2.27/fastbin_dup.c) — 1,171 字节
- [glibc_2.27/house_of_spirit.c](上游原文/glibc_2.27/house_of_spirit.c) — 2,634 字节
- [glibc_2.27/overlapping_chunks.c](上游原文/glibc_2.27/overlapping_chunks.c) — 2,839 字节
- [glibc_2.27/poison_null_byte.c](上游原文/glibc_2.27/poison_null_byte.c) — 4,279 字节
- [glibc_2.27/unsafe_unlink.c](上游原文/glibc_2.27/unsafe_unlink.c) — 3,237 字节
- [glibc_2.27/unsorted_bin_attack.c](上游原文/glibc_2.27/unsorted_bin_attack.c) — 1,858 字节
- [glibc_2.31/fastbin_dup.c](上游原文/glibc_2.31/fastbin_dup.c) — 1,171 字节
- [glibc_2.31/house_of_spirit.c](上游原文/glibc_2.31/house_of_spirit.c) — 2,634 字节
- [glibc_2.31/overlapping_chunks.c](上游原文/glibc_2.31/overlapping_chunks.c) — 2,969 字节
- [glibc_2.31/poison_null_byte.c](上游原文/glibc_2.31/poison_null_byte.c) — 6,994 字节
- [glibc_2.31/unsafe_unlink.c](上游原文/glibc_2.31/unsafe_unlink.c) — 3,415 字节
- [glibc_2.35/fastbin_dup.c](上游原文/glibc_2.35/fastbin_dup.c) — 1,171 字节
- [glibc_2.35/house_of_spirit.c](上游原文/glibc_2.35/house_of_spirit.c) — 2,634 字节
- [glibc_2.35/overlapping_chunks.c](上游原文/glibc_2.35/overlapping_chunks.c) — 2,969 字节
- [glibc_2.35/poison_null_byte.c](上游原文/glibc_2.35/poison_null_byte.c) — 6,994 字节
- [glibc_2.35/unsafe_unlink.c](上游原文/glibc_2.35/unsafe_unlink.c) — 3,415 字节
- [glibc_2.39/fastbin_dup.c](上游原文/glibc_2.39/fastbin_dup.c) — 1,171 字节
- [glibc_2.39/house_of_spirit.c](上游原文/glibc_2.39/house_of_spirit.c) — 2,634 字节
- [glibc_2.39/overlapping_chunks.c](上游原文/glibc_2.39/overlapping_chunks.c) — 2,969 字节
- [glibc_2.39/poison_null_byte.c](上游原文/glibc_2.39/poison_null_byte.c) — 6,994 字节
- [glibc_2.39/unsafe_unlink.c](上游原文/glibc_2.39/unsafe_unlink.c) — 3,415 字节

## 出处与范围

- 发布者与仓库：[shellphish/how2heap](https://github.com/shellphish/how2heap)。
- 上游固定提交：[`0205b88e1da730f582de259f59638b10da4956e7`](https://github.com/shellphish/how2heap/tree/0205b88e1da730f582de259f59638b10da4956e7)。
- 原文件地址：在 `https://github.com/shellphish/how2heap/blob/0205b88e1da730f582de259f59638b10da4956e7/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：MIT；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：按 glibc 版本保存的堆内存错误示例，C 源文件中的注释即正文；不收保护解码或隐藏载荷实现。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)

<!-- kb-navigation:end -->
