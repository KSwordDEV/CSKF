在 PHP 8.2+、启用 fileinfo 的 Linux 环境中处理单个 `avatar` 文件，允许 image/png，最大 1 MiB。入口先配置会话认证、CSRF 防护、Web 服务器请求体限额和 PHP 的 `upload_max_filesize`、`post_max_size`，再执行下面的上传检查。

```php
<?php
// PHP 8.2+，fileinfo 已启用；本端点先由认证与 CSRF 中间件保护。
$f = $_FILES['avatar'] ?? null;
// 拒绝缺失、数组型字段及上传错误；HTTP 413 的超限情况还需 Web 服务器配合处理。
if (!is_array($f) || !isset($f['error'], $f['tmp_name']) || !is_int($f['error']) || !is_string($f['tmp_name']) || $f['error'] !== UPLOAD_ERR_OK) { http_response_code(400); exit; }
$tmp = $f['tmp_name'];
if (!is_uploaded_file($tmp)) { http_response_code(400); exit; }
// 检查实际临时文件长度，1 MiB 是此头像实验的业务上限。
$size = filesize($tmp);
if ($size === false || $size === 0 || $size > 1048576) { http_response_code(413); exit; }
// 不信任浏览器提供的 type；检测 MIME 只是一层筛选，仍需安全图像解码/重编码。
if ((new finfo(FILEINFO_MIME_TYPE))->file($tmp) !== 'image/png') { http_response_code(415); exit; }
// 目录由服务私有，位于 Web 根外；tempnam 独占创建新名字，不使用原文件名。
$dest = tempnam('/srv/toy/private-uploads', 'avatar-');
if ($dest === false) { http_response_code(500); exit; }
if (!move_uploaded_file($tmp, $dest)) { unlink($dest); http_response_code(500); exit; }
http_response_code(201);
```

上传目录必须预先存在且只允许服务账户写入，Web 服务器不得直接映射它。后续读取需检查权限，并使用固定响应类型。这里仅存储实验文件，未做完整图片解码；MIME 检测通过也不能保证图片完全安全。

代码根据 PHP 上传处理接口与 OWASP File Storage Location 另写，未复制手册示例：https://www.php.net/manual/en/features.file-upload.php ；https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html#file-storage-location 。

OWASP 材料可离线阅读本地[文件上传防护原文](文件上传速查/原文.md)，其版本和许可见文末。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期纯文本伪 PNG 返回 415，通过这些校验的文件被移入私有目录并返回 201。示例不返回磁盘路径，实验后按服务记录的路径清理文件。代码未执行。

相关阅读：

- [上传：用无执行代码的文本文件检查是否盲信 Content-Type](上传：用无执行代码的文本文件检查是否盲信%20Content-Type.md)

## 本地参考原文

- [OWASP文件上传安全：全文](../../参考资料/引用原文/OWASP文件上传安全/原文正文.md)
- [PHP文件上传说明：全文](../../参考资料/引用原文/PHP文件上传说明/原文.html)
