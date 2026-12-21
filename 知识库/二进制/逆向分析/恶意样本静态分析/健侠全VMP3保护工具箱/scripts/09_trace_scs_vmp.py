# -*- coding: utf-8 -*-
"""
09_trace_scs_vmp.py - Offline Unicorn static tracer for scs_full_oep.dll's
VMP0-virtualized export function `scs(const char* input)` (0x100010A1).
Logs every transition from .vmp0 into .text (krnln helpers) and prints inputs/outputs
to completely recover the algorithm inside scs.dll without running it on Windows.
"""
import os
import struct
import sys
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_PROT_ALL
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
    UC_X86_REG_EIP, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES,
    UC_X86_REG_FS, UC_X86_REG_SS, UC_X86_REG_GDTR,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DLL_PATH = r"T:\病毒分析\sample1\unpacked\scs_full_oep.dll"


def align_up(v, a=0x1000):
    return (v + a - 1) & ~(a - 1)


def make_gdt_entry(base, limit, access, flags):
    e = (limit & 0xFFFF)
    e |= (base & 0xFFFFFF) << 16
    e |= (access & 0xFF) << 40
    e |= ((limit >> 16) & 0xF) << 48
    e |= (flags & 0xF) << 52
    e |= ((base >> 24) & 0xFF) << 56
    return struct.pack("<Q", e)


def read_cstr(uc, addr, maxlen=128):
    if not (0x00010000 <= addr < 0x7FFF0000):
        return None
    try:
        b = bytes(uc.mem_read(addr, maxlen))
        nul = b.find(b"\x00")
        if nul > 0:
            s = b[:nul]
            if all(32 <= x < 127 or x in (9, 10, 13) for x in s):
                return s.decode("ascii")
    except Exception:
        pass
    return None


def trace_scs(test_input: str):
    raw = open(DLL_PATH, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    size_img = align_up(len(raw), 0x1000)

    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(ib, size_img, UC_PROT_ALL)
    mu.mem_write(ib, raw)

    # Stack + GDT/TEB
    stack_base = 0x00100000
    stack_size = 0x00100000
    mu.mem_map(stack_base, stack_size, UC_PROT_ALL)

    mu.mem_map(0x00010000, 0x20000, UC_PROT_ALL)
    gdt_addr = 0x00010000
    teb_addr = 0x00020000
    gdt = (
        make_gdt_entry(0, 0, 0, 0)
        + make_gdt_entry(0, 0xFFFFF, 0x9A, 0xC)
        + make_gdt_entry(0, 0xFFFFF, 0x92, 0xC)
        + make_gdt_entry(teb_addr, 0xFFF, 0x92, 0x4)
    )
    mu.mem_write(gdt_addr, gdt)
    mu.reg_write(UC_X86_REG_GDTR, (0, gdt_addr, len(gdt) - 1, 0))
    mu.reg_write(UC_X86_REG_CS, 0x08)
    mu.reg_write(UC_X86_REG_DS, 0x10)
    mu.reg_write(UC_X86_REG_ES, 0x10)
    mu.reg_write(UC_X86_REG_SS, 0x10)
    mu.reg_write(UC_X86_REG_FS, 0x18)
    mu.mem_write(teb_addr + 0x00, struct.pack("<I", 0xFFFFFFFF))
    mu.mem_write(teb_addr + 0x18, struct.pack("<I", teb_addr))

    # Heap for E-Language malloc (0x100014A0) and HeapAlloc
    heap_base = 0x20000000
    mu.mem_map(heap_base, 0x04000000, UC_PROT_ALL)
    heap_ptr = [heap_base + 0x1000]

    def e_malloc(sz):
        addr = heap_ptr[0]
        heap_ptr[0] += align_up(max(sz, 16), 16)
        return addr

    # Put input string and pointer on heap
    in_str_addr = e_malloc(len(test_input) + 16)
    mu.mem_write(in_str_addr, test_input.encode("gbk") + b"\x00")
    in_ptr_addr = e_malloc(16)
    mu.mem_write(in_ptr_addr, struct.pack("<I", in_str_addr))

    ret_sentinel = 0x00015000
    mu.mem_write(ret_sentinel, b"\x90\xC3")

    # Setup stack for 0x100010A1(&in_str_addr)
    esp_init = stack_base + stack_size - 0x2000
    mu.mem_write(esp_init, struct.pack("<II", ret_sentinel, in_ptr_addr))
    mu.reg_write(UC_X86_REG_ESP, esp_init)
    mu.reg_write(UC_X86_REG_EBP, esp_init + 0x100)

    # Hook E-Language malloc (0x100014A0) and free (0x1000149A) so we don't need CRT heap init!
    # Also hook .text entry transitions to trace every krnln call made by .vmp0!
    calls_logged = []

    def hook_alloc_free(uc, address, size, user_data):
        esp = uc.reg_read(UC_X86_REG_ESP)
        ret_addr = struct.unpack("<I", uc.mem_read(esp, 4))[0]
        arg0 = struct.unpack("<I", uc.mem_read(esp + 4, 4))[0]
        if address == 0x100014A0:  # E_malloc(size) - cdecl!
            p = e_malloc(arg0)
            uc.reg_write(UC_X86_REG_EAX, p)
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
            uc.reg_write(UC_X86_REG_EIP, ret_addr)
        elif address == 0x1000149A:  # E_free(ptr) - cdecl!
            uc.reg_write(UC_X86_REG_EAX, 0)
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
            uc.reg_write(UC_X86_REG_EIP, ret_addr)

    # Track calls into .text functions (beyond 0x100014B8, i.e., krnln library commands)
    seen_targets = set()

    def hook_text_calls(uc, address, size, user_data):
        if address in (0x100014A0, 0x1000149A):
            return
        if address == ret_sentinel:
            uc.emu_stop()
            return
        # Check if we just entered a krnln wrapper (0x10001494..0x100014B2)
        if address in (0x100014A6, 0x100014AC, 0x100014B2, 0x10001494):
            ebx = uc.reg_read(UC_X86_REG_EBX)
            eax = uc.reg_read(UC_X86_REG_EAX)
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret_a = struct.unpack("<I", uc.mem_read(esp, 4))[0]
            args = struct.unpack("<6I", uc.mem_read(esp + 4, 24))
            info = f"  [E_CALL] thunk=0x{address:08X} ebx=0x{ebx:08X} eax=0x{eax:08X} ret=0x{ret_a:08X} args={[hex(a) for a in args]}"
            calls_logged.append(info)
            if len(calls_logged) <= 40:
                print(info)

    def hook_unmapped(uc, access, address, size, value, user_data):
        eip = uc.reg_read(UC_X86_REG_EIP)
        print(f"  [!] Unmapped access 0x{address:08X} (sz={size}, acc={access}) at EIP=0x{eip:08X}")
        return False

    mu.hook_add(UC_HOOK_CODE, hook_alloc_free, begin=0x1000149A, end=0x100014A1)
    mu.hook_add(UC_HOOK_CODE, hook_text_calls, begin=0x10001494, end=0x100014B3)
    mu.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: uc.emu_stop(), begin=ret_sentinel, end=ret_sentinel + 2)
    mu.hook_add(UC_HOOK_MEM_UNMAPPED, hook_unmapped)

    print(f"\n[*] Tracing scs({test_input!r}) @ 0x100010A1...")
    try:
        mu.emu_start(0x100010A1, 0, timeout=15_000_000)
    except Exception as e:
        print(f"  [!] Exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")

    eax = mu.reg_read(UC_X86_REG_EAX)
    eip = mu.reg_read(UC_X86_REG_EIP)
    out_s = read_cstr(mu, eax, 256)
    print(f"  [RESULT] EIP=0x{eip:08X} EAX=0x{eax:08X} -> str={out_s!r} (calls={len(calls_logged)})")
    if eax and not out_s and 0x10000000 <= eax < 0x30000000:
        print(f"  [RESULT raw] {bytes(mu.mem_read(eax, 64)).hex()}")


if __name__ == "__main__":
    trace_scs("test")
    trace_scs("123456")
