# PE：先检查边界，再读取 DOS 指针与 COFF 字段

Python 3.11+ 函数，接收调用方已限额取得的 bytes。它只检查内存中的头部前缀，不读取文件，也不调用系统加载器。

```python
import struct

def pe_prefix(data: bytes) -> tuple[int, int]:
    # 0x3c 处有四字节指针，因此至少需要 0x40 字节 DOS 前缀。
    # 1 MiB 是本教学函数的输入策略，不是 PE 格式本身的大小上限。
    if not 0x40 <= len(data) <= 1024 * 1024 or data[:2] != b'MZ':
        raise ValueError('DOS prefix or size')
    # <I 指定小端无符号 32 位；不采用宿主机字节序。
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    # PE 标记四字节 + COFF 头二十字节，均须在缓冲区内。
    if pe < 0x40 or pe > len(data) - 24:
        raise ValueError('PE offset outside buffer')
    # ASCII P=0x50、E=0x45；标记末尾两个字节为零。
    if data[pe:pe + 4] != bytes((0x50, 0x45, 0, 0)):
        raise ValueError('PE marker')
    # COFF 起点为 pe+4；前两个 little-endian WORD 是机器类型与节数量。
    machine, sections = struct.unpack_from('<HH', data, pe + 4)
    return machine, sections
```

返回值保留原始数值，机器类型由调用方按规范解释。函数不检查 optional header、节表范围或完整 PE 有效性，也不能判断文件是否安全。实验只使用自造 bytes 或自有小文件。

出处：[Microsoft PE Format / MS-DOS Stub、Signature、COFF File Header](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)。代码为本库原创。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Python 3.11+ 和标准库 struct，适用于 PE image 的共有前缀，不适用于普通 COFF object。输入为 0x40 字节至 1 MiB 的内存 bytes，调用方在读入时也须限额。解析不执行、不映射文件，也不访问网络。

预期符合前缀约束时返回 (machine, sections)，头部截断、偏移无效或标记错误时抛出 ValueError。本次未执行函数或解析真实二进制，尚无实测结果。

## 本地参考原文

- [WindowsPE文件格式：全文](../../参考资料/引用原文/WindowsPE文件格式/原文.html)
