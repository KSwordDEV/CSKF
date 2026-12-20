# Microsoft PE/COFF 格式：DOS 头、PE 标记和 COFF 字段

本条登记 Microsoft Learn 的 PE/COFF 格式参考：https://learn.microsoft.com/en-us/windows/win32/debug/pe-format 。只保留来源信息，未保存原页；PE 解析函数由本库独立编写。

再分发许可尚未确认。既有核对涉及 Microsoft Learn 通用条款的 Personal and Non-Commercial Use Limitation，但尚未确认该规范对应仓库文件的独立开放许可和适用例外，不能据此批量归档。条款地址为 https://learn.microsoft.com/en-us/legal/termsofuse 。

参考页面限定为 https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#ms-dos-stub-image-only、https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#signature-image-only、https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#coff-file-header-object-and-image 。不收证书表和签名验证研究、完整 Windows SDK 或可执行文件下载。示例只适用 PE/PE32+ image 的共有 DOS/COFF 前缀，不适用无 DOS 头的普通 COFF object。

2026-12-20 的核对记录显示：MS-DOS Stub (Image Only) 说明文件位置 0x3c 保存 PE 标记的文件偏移；Signature (Image Only) 说明该偏移处为四字节 PE\0\0；COFF File Header (Object and Image) 表列出 Machine 位于偏移 0、宽 2 字节，NumberOfSections 位于偏移 2、宽 2 字节，COFF 头紧随 image 的 PE 标记。

