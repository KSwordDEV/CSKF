# ELF：按 EI_CLASS 和 EI_DATA 选择头长度与字节序

这个原创 Python 3.11+ 函数只读取 ELF 的共有头字段。调用方须先限制读入量，再把数据交给函数。

```python
import struct

def elf_prefix(data: bytes) -> tuple[int, str, int, int]:
    # e_ident 共 16 字节；魔数为 0x7f 后接 ASCII E、L、F。
    if not 16 <= len(data) <= 1024 * 1024 or data[:4] != bytes((0x7f, 0x45, 0x4c, 0x46)):
        raise ValueError('ELF identification or size')
    cls, enc, ident_version = data[4], data[5], data[6]
    # EI_CLASS: 1=ELF32、2=ELF64；EI_DATA: 1=小端、2=大端。
    if cls not in (1, 2) or enc not in (1, 2) or ident_version != 1:
        raise ValueError('unsupported identification')
    # ELF32_Ehdr 是 52 字节，ELF64_Ehdr 是 64 字节，拒绝截断输入。
    if len(data) < (52 if cls == 1 else 64):
        raise ValueError('truncated ELF header')
    order = '<' if enc == 1 else '>'
    # 偏移 16 起依次是 16 位 e_type、16 位 e_machine、32 位 e_version。
    typ, machine, version = struct.unpack_from(order + 'HHI', data, 16)
    if version != 1:
        raise ValueError('unsupported ELF version')
    return (32 if cls == 1 else 64), order, typ, machine
```

1 MiB 是示例自行设定的资源上限，读入阶段也应执行这个限制。函数不验证 program/section 表、扩展编号或 ABI 兼容性；头部检查通过，不能说明文件可运行或可信。

出处：[LLVM 20.1.8 ELF.h / Elf32_Ehdr、Elf64_Ehdr、EI_CLASS、EI_DATA](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/llvm/include/llvm/BinaryFormat/ELF.h)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Python 3.11+ 和标准库 struct，字段依据 LLVM llvmorg-20.1.8 的 ELF 定义。输入为调用方已限额取得的 ELF bytes，最多 1 MiB。函数只解析缓冲区，不加载文件或附加进程。

预期返回位宽、struct 字节序字符、e_type 和 e_machine；未知标识或截断输入抛出 ValueError。本次未运行函数或解析外部样本，尚无实测结果。

## 本地参考原文

- [LLVM的ELF格式定义：全文](../../参考资料/引用原文/LLVM的ELF格式定义/原文.h)
