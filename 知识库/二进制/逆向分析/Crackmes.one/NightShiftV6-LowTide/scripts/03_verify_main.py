"""用 Unicorn 2.1.4 执行 Low Tide 原样本的 x64 main。

用法  python scripts/03_verify_main.py NightShiftV6.exe sequence.txt
只模拟重定向输入输出所需的 C 运行库函数。跳过 Windows 加载器和 CRT 启动。
不改写原文件、代码段或题目表。结果来自程序传给 puts 的字符串和 main 返回值。
"""
import hashlib
from pathlib import Path
from struct import unpack_from, pack
import sys

import unicorn as uc
from unicorn.x86_const import UC_X86_REG_RSP, UC_X86_REG_RCX, UC_X86_REG_RAX, UC_X86_REG_RIP

EXPECTED = "b67250fbf31ecd96dffc5b2cd1cad843a2fd8a105f233f0f4f7599d060ffe8d8"

def run(exe, line):
    if hashlib.sha256(exe).hexdigest() != EXPECTED:
        raise ValueError("Unexpected build of NightShiftV6.exe")
    base, stack, crt, end = 0x400000, 0x600000, 0x800000, 0x810000
    cpu = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
    cpu.mem_map(base, 0x32000)
    cpu.mem_write(base, exe[:0x400])
    pe, = unpack_from("<I", exe, 0x3c)
    sections, = unpack_from("<H", exe, pe+6)
    opt, = unpack_from("<H", exe, pe+20)
    for i in range(sections):
        rva, size, raw = unpack_from("<III", exe, pe+24+opt+i*40+12)
        cpu.mem_write(base+rva, exe[raw:raw+size])
    cpu.mem_map(stack, 0x100000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    sp = stack + 0xfff08
    cpu.mem_write(sp, pack("<Q", end))
    cpu.reg_write(UC_X86_REG_RSP, sp)
    # Resolve only the C imports used on the redirected-input path.
    imports = {0xc288:"_crt_atexit", 0xc2e8:"__acrt_iob_func", 0xc308:"_fileno",
               0xc310:"_isatty", 0xc318:"_setmode", 0xc320:"ferror",
               0xc328:"fflush", 0xc340:"getchar", 0xc348:"puts"}
    cpu.mem_map(crt, 0x1000)
    functions = {}
    for i, (slot, name) in enumerate(imports.items()):
        address = crt+i*16
        functions[address] = name
        cpu.mem_write(address, b"\xc3")
        cpu.mem_write(base+slot, pack("<Q", address))
    cpu.mem_protect(crt, 0x1000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_protect(base+0x1000, 0x6000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_protect(base+0x7000, 0x6000, uc.UC_PROT_READ)
    stdin = iter(line.encode("ascii")+b"\r\n")
    stdout = []
    def libc(cpu, address, size, data):
        name = functions[address]
        arg = cpu.reg_read(UC_X86_REG_RCX)
        if name == "getchar":
            value = next(stdin, 0xffffffff)
        elif name == "puts":
            buf = bytes(cpu.mem_read(arg, 128)).split(b"\x00", 1)[0]
            stdout.append(buf.decode("ascii"))
            value = len(buf)+1
        elif name == "__acrt_iob_func":
            value = 0x900000 + arg
        elif name == "_fileno":
            value = arg - 0x900000
        elif name == "_setmode":
            value = 0x4000
        else:
            value = 0
        cpu.reg_write(UC_X86_REG_RAX, value)
    cpu.hook_add(uc.UC_HOOK_CODE, libc, begin=crt, end=crt+0xfff)
    try:
        cpu.emu_start(base+0x2f60, end, timeout=15000000, count=50000000)
    except uc.UcError:
        print("RIP", hex(cpu.reg_read(UC_X86_REG_RIP)), "stack", cpu.mem_read(cpu.reg_read(UC_X86_REG_RSP),16).hex())
        raise
    if cpu.reg_read(UC_X86_REG_RIP) != end:
        raise RuntimeError("main did not return")
    return stdout, cpu.reg_read(UC_X86_REG_RAX) & 0xffffffff

if __name__ == "__main__":
    exe = Path(sys.argv[1]).read_bytes()
    line = Path(sys.argv[2]).read_text(encoding="ascii").rstrip("\r\n")
    if len(line) != 64 or "\n" in line:
        raise ValueError("需要一行 64 个字符")
    first = "2" if line[0] != "2" else "3"
    last = "6" if line[-1] != "6" else "7"
    print("SHA-256", hashlib.sha256(exe).hexdigest())
    print("Unicorn", uc.__version__, "x64 main @ 0x402f60, redirected stdin")
    for case, sample in [("original", line), ("first character changed", first+line[1:]),
                         ("last character changed", line[:-1]+last)]:
        out, code = run(exe, sample)
        print(case, sample, "->", repr(out), "return", code)
        expected = (["ACCEPTED"],0) if case=="original" else (["REJECTED"],1)
        if (out,code)!=expected:
            raise RuntimeError("unexpected application result")
