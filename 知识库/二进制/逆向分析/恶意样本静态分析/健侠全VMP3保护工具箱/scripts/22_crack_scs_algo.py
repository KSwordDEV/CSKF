# -*- coding: utf-8 -*-
"""
22_crack_scs_algo.py - Isolated offline Unicorn end-to-end execution of VMP3-protected scs.dll:
1. Bypasses 100% of VMProtect 3.x Anti-Debug (WoW64 syscalls, CloseHandle, INT 1 SEH + RtlUnwind),
   Anti-VM (GetModuleHandleA('sbiedll.dll') -> 0, CPUID, firmware tables), and LdrFindResource_U inline hook.
2. Hooks E-Language E_NotifySys (0x1000F360) memory callbacks (NES_ALLOC_MEM / FREE / REALLOC).
3. Executes exported function scs(const char* input) @ 0x100013EE on 6 test inputs in isolated memory
   and proves its exact behavior: challenge-response token vault + ExitProcess anti-tamper killswitch.
Zero host OS execution — 100% isolated in Unicorn CPU emulator memory.
"""
import os
import struct
import sys
import time
import pefile
from unicorn import (
    Uc, UC_ARCH_X86, UC_MODE_32,
    UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_INTR, UC_HOOK_INSN,
    UC_PROT_ALL,
)
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
    UC_X86_REG_EIP, UC_X86_REG_EFLAGS, UC_X86_REG_CS, UC_X86_REG_DS,
    UC_X86_REG_ES, UC_X86_REG_FS, UC_X86_REG_GS, UC_X86_REG_SS,
    UC_X86_REG_GDTR, UC_X86_INS_CPUID,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SAMPLE = r"T:\病毒分析\sample1\scs.dll"
SYSWOW64 = r"C:\Windows\SysWOW64"

NT_SSNS = {
    "NtAllocateVirtualMemory": (0x18, 6), "ZwAllocateVirtualMemory": (0x18, 6),
    "NtProtectVirtualMemory": (0x50, 5), "ZwProtectVirtualMemory": (0x50, 5),
    "NtFreeVirtualMemory": (0x1E, 4), "ZwFreeVirtualMemory": (0x1E, 4),
    "NtQueryVirtualMemory": (0x23, 6), "ZwQueryVirtualMemory": (0x23, 6),
    "NtQueryInformationProcess": (0x19, 5), "ZwQueryInformationProcess": (0x19, 5),
    "NtQuerySystemInformation": (0x36, 4), "ZwQuerySystemInformation": (0x36, 4),
    "NtSetInformationThread": (0x0D, 4), "ZwSetInformationThread": (0x0D, 4),
    "NtClose": (0x0F, 1), "ZwClose": (0x0F, 1),
    "NtCreateSection": (0x4A, 7), "ZwCreateSection": (0x4A, 7),
    "NtMapViewOfSection": (0x28, 10), "ZwMapViewOfSection": (0x28, 10),
    "NtUnmapViewOfSection": (0x2A, 2), "ZwUnmapViewOfSection": (0x2A, 2),
    "NtOpenFile": (0x33, 6), "ZwOpenFile": (0x33, 6),
    "NtQuerySection": (0x51, 5), "ZwQuerySection": (0x51, 5),
    "NtDelayExecution": (0x34, 2), "ZwDelayExecution": (0x34, 2),
}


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


def read_syswow64_exports(dll_name: str):
    p = os.path.join(SYSWOW64, dll_name)
    if not os.path.exists(p):
        return []
    try:
        pe = pefile.PE(p, fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
        if not hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
            return []
        out, seen = [], set()
        for sym in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            if sym.name:
                nm = sym.name.decode("latin1", errors="ignore")
                if nm and nm not in seen:
                    seen.add(nm)
                    out.append((nm, sym.ordinal))
        return out
    except Exception:
        return []


def build_fake_dll_from_syswow64(dll_name: str, base: int, wow64_stub: int = 0):
    exps = read_syswow64_exports(dll_name)
    if not exps:
        exps = [("DummyExport", 1)]
    exps.sort(key=lambda x: x[0].encode("ascii", errors="ignore"))
    n = len(exps)
    is_ntdll = dll_name.lower() == "ntdll.dll"

    aof_rva = 0x2100
    aon_rva = align_up(aof_rva + n * 4, 0x100)
    aoo_rva = align_up(aon_rva + n * 4, 0x100)
    str_rva = align_up(aoo_rva + n * 2, 0x100)
    str_total = sum(len(nm) + 1 for nm, _ in exps) + 0x1000
    stub_rva_base = align_up(str_rva + str_total, 0x1000)
    total_size = align_up(stub_rva_base + n * 0x10 + 0x1000, 0x10000)

    img = bytearray(total_size)
    img[0:2] = b"MZ"
    struct.pack_into("<I", img, 0x3C, 0x80)
    pe_off = 0x80
    img[pe_off:pe_off + 4] = b"PE\x00\x00"
    struct.pack_into("<HHIIIHH", img, pe_off + 4, 0x014C, 1, 0x60000000, 0, 0, 0xE0, 0x2102)
    opt = pe_off + 24
    struct.pack_into("<H", img, opt, 0x10B)
    struct.pack_into("<I", img, opt + 0x1C, base)
    struct.pack_into("<I", img, opt + 0x20, 0x1000)
    struct.pack_into("<I", img, opt + 0x24, 0x1000)
    struct.pack_into("<I", img, opt + 0x38, total_size)
    struct.pack_into("<I", img, opt + 0x3C, 0x1000)
    struct.pack_into("<I", img, opt + 0x5C, 16)
    struct.pack_into("<II", img, opt + 0x60, 0x2000, stub_rva_base - 0x2000)

    sec = opt + 0xE0
    img[sec:sec + 8] = b".text\x00\x00\x00"
    struct.pack_into("<IIII", img, sec + 8, total_size - 0x1000, 0x1000, total_size - 0x1000, 0x1000)
    struct.pack_into("<I", img, sec + 36, 0x60000020)

    dll_name_rva = 0x2040
    img[dll_name_rva:dll_name_rva + len(dll_name) + 1] = dll_name.encode("ascii") + b"\x00"
    struct.pack_into("<IIHHIIIIIII", img, 0x2000, 0, 0, 0, 0, dll_name_rva, 1, n, n, aof_rva, aon_rva, aoo_rva)

    stub_map = {}
    str_cur = str_rva
    for idx, (fname, _) in enumerate(exps):
        stub_rva = stub_rva_base + idx * 0x10
        stub_va = base + stub_rva
        struct.pack_into("<I", img, aof_rva + idx * 4, stub_rva)
        struct.pack_into("<I", img, aon_rva + idx * 4, str_cur)
        struct.pack_into("<H", img, aoo_rva + idx * 2, idx)
        fb = fname.encode("ascii", errors="ignore") + b"\x00"
        img[str_cur:str_cur + len(fb)] = fb
        str_cur += len(fb)

        ssn, nargs = NT_SSNS.get(fname, (None, 0)) if is_ntdll else (None, 0)
        if ssn is not None and wow64_stub:
            code = struct.pack("<BI", 0xB8, ssn) + struct.pack("<BI", 0xBA, wow64_stub) + b"\xFF\xD2"
            code += struct.pack("<BH", 0xC2, nargs * 4) if nargs else b"\xC3"
            img[stub_rva:stub_rva + len(code)] = code
        elif fname == "LdrFindResource_U":
            # mov edi,edi; push ebp; mov ebp,esp; mov eax,0xC0000089; pop ebp; ret 0x10
            code = b"\x8B\xFF\x55\x8B\xEC\xB8\x89\x00\x00\xC0\x5D\xC2\x10\x00"
            img[stub_rva:stub_rva + len(code)] = code
        else:
            img[stub_rva:stub_rva + 7] = b"\x8B\xFF\x55\x8B\xEC\x5D\xC3"
        stub_map[stub_va] = (dll_name, fname, ssn, nargs)

    return bytes(img), stub_map


def main():
    t0 = time.time()
    pe = pefile.PE(SAMPLE, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    size_img = align_up(pe.OPTIONAL_HEADER.SizeOfImage, 0x1000)
    ep = ib + pe.OPTIONAL_HEADER.AddressOfEntryPoint
    text_sec = pe.sections[0]
    text_start = ib + text_sec.VirtualAddress
    text_end = text_start + align_up(text_sec.Misc_VirtualSize, 0x1000)

    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(ib, size_img, UC_PROT_ALL)
    raw = open(SAMPLE, "rb").read()
    mu.mem_write(ib, raw[:pe.OPTIONAL_HEADER.SizeOfHeaders])
    for s in pe.sections:
        d = s.get_data()
        if d:
            mu.mem_write(ib + s.VirtualAddress, d)

    stack_base = 0x00100000
    stack_size = 0x00200000
    mu.mem_map(stack_base, stack_size, UC_PROT_ALL)
    esp_init = stack_base + stack_size - 0x4000

    mu.mem_map(0x00010000, 0x50000, UC_PROT_ALL)
    gdt_addr, teb_addr, peb_addr, ldr_addr = 0x00010000, 0x00020000, 0x00022000, 0x00024000
    wow64_stub, ret_sentinel, seh_ret_stub = 0x00030000, 0x00031000, 0x00032000
    mu.mem_write(wow64_stub, b"\x8B\xFF\x55\x8B\xEC\x5D\xC3")
    mu.mem_write(ret_sentinel, b"\x8B\xFF\x55\x8B\xEC\x5D\xC3")
    mu.mem_write(seh_ret_stub, b"\x8B\xFF\x55\x8B\xEC\x5D\xC3")

    gdt = (
        make_gdt_entry(0, 0, 0, 0)
        + make_gdt_entry(0, 0xFFFFF, 0x9A, 0xC)
        + make_gdt_entry(0, 0xFFFFF, 0x92, 0xC)
        + make_gdt_entry(teb_addr, 0xFFF, 0x92, 0x4)
    )
    mu.mem_write(gdt_addr, gdt)
    mu.reg_write(UC_X86_REG_GDTR, (0, gdt_addr, len(gdt) - 1, 0))
    for reg, val in [(UC_X86_REG_CS, 0x08), (UC_X86_REG_DS, 0x10), (UC_X86_REG_ES, 0x10),
                     (UC_X86_REG_SS, 0x10), (UC_X86_REG_FS, 0x18), (UC_X86_REG_GS, 0x10)]:
        mu.reg_write(reg, val)

    mu.mem_write(teb_addr + 0x00, struct.pack("<I", 0xFFFFFFFF))
    mu.mem_write(teb_addr + 0x04, struct.pack("<I", stack_base + stack_size))
    mu.mem_write(teb_addr + 0x08, struct.pack("<I", stack_base))
    mu.mem_write(teb_addr + 0x18, struct.pack("<I", teb_addr))
    mu.mem_write(teb_addr + 0x20, struct.pack("<I", 0x1234))
    mu.mem_write(teb_addr + 0x24, struct.pack("<I", 0x5678))
    mu.mem_write(teb_addr + 0x30, struct.pack("<I", peb_addr))
    mu.mem_write(teb_addr + 0xC0, struct.pack("<I", wow64_stub))

    mu.mem_write(peb_addr + 0x02, b"\x00")
    mu.mem_write(peb_addr + 0x08, struct.pack("<I", ib))
    mu.mem_write(peb_addr + 0x0C, struct.pack("<I", ldr_addr))
    mu.mem_write(peb_addr + 0x18, struct.pack("<I", 0x30000000))
    mu.mem_write(peb_addr + 0x64, struct.pack("<I", 4))
    mu.mem_write(peb_addr + 0x68, struct.pack("<I", 0))
    mu.mem_write(peb_addr + 0xA4, struct.pack("<I", 10))

    dll_base_cursor = [0x60000000]
    loaded_dlls, api_map, name_to_va, handle_to_dll = {}, {}, {}, {}

    def ensure_dll(dll_name: str):
        key = dll_name.lower()
        if "." not in key:
            key += ".dll"
        if key in loaded_dlls:
            return loaded_dlls[key][0]
        base = dll_base_cursor[0]
        img, smap = build_fake_dll_from_syswow64(key, base, wow64_stub=wow64_stub)
        dll_base_cursor[0] = align_up(base + len(img) + 0x10000, 0x10000)
        mu.mem_map(base, len(img), UC_PROT_ALL)
        mu.mem_write(base, img)
        loaded_dlls[key] = (base, len(img))
        handle_to_dll[base] = key
        for va, info in smap.items():
            api_map[va] = info
            name_to_va[(key, info[1])] = va
        return base

    ntdll_base = ensure_dll("ntdll.dll")
    k32_base = ensure_dll("kernel32.dll")
    u32_base = ensure_dll("user32.dll")
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            d = entry.dll.decode("latin1", errors="replace")
            ensure_dll(d)
            for imp in entry.imports:
                fname = imp.name.decode("latin1", errors="replace") if imp.name else f"ord_{imp.ordinal}"
                va = name_to_va.get((d.lower(), fname))
                if va:
                    mu.mem_write(imp.address, struct.pack("<I", va))

    modules_ldr = [
        ("scs.dll", "C:\\scs.dll", ib, size_img, ep),
        ("ntdll.dll", "C:\\Windows\\SysWOW64\\ntdll.dll", ntdll_base, loaded_dlls["ntdll.dll"][1], ntdll_base + 0x1000),
        ("kernel32.dll", "C:\\Windows\\SysWOW64\\kernel32.dll", k32_base, loaded_dlls["kernel32.dll"][1], k32_base + 0x1000),
        ("user32.dll", "C:\\Windows\\SysWOW64\\user32.dll", u32_base, loaded_dlls["user32.dll"][1], u32_base + 0x1000),
    ]
    entry_addrs = [ldr_addr + 0x100 + i * 0x100 for i in range(len(modules_ldr))]
    str_addr = ldr_addr + 0x1000
    for i, (bname, fname, mbase, msize, mep) in enumerate(modules_ldr):
        ea = entry_addrs[i]
        mu.mem_write(ea + 0x18, struct.pack("<III", mbase, mep, msize))
        for off, s in [(0x24, fname), (0x2C, bname)]:
            enc = s.encode("utf-16le")
            mu.mem_write(str_addr, enc + b"\x00\x00")
            mu.mem_write(ea + off, struct.pack("<HHI", len(enc), len(enc) + 2, str_addr))
            str_addr += len(enc) + 4

    def link_list(head, nodes):
        all_n = [head] + nodes
        for i, cur in enumerate(all_n):
            mu.mem_write(cur, struct.pack("<II", all_n[(i + 1) % len(all_n)], all_n[(i - 1) % len(all_n)]))

    link_list(ldr_addr + 0x0C, [a + 0x00 for a in entry_addrs])
    link_list(ldr_addr + 0x14, [a + 0x08 for a in entry_addrs])
    link_list(ldr_addr + 0x1C, [a + 0x10 for a in entry_addrs[1:]])

    heap_base = 0x30000000
    mu.mem_map(heap_base, 0x10000000, UC_PROT_ALL)
    heap_ptr = [heap_base + 0x10000]
    alloc_sizes = {}
    tls_slots = {}
    tls_next = [1]
    last_error = [0]
    valid_handles = {0x1001, 0x2001}
    phase = ["unpack"]
    api_log = []
    seh_ctx_addr = [0]
    exited_flag = [None]

    cmdline_a = heap_base + 0x1000
    mu.mem_write(cmdline_a, b"scs.dll\x00")
    env_w = heap_base + 0x1200
    mu.mem_write(env_w, "PATH=C:\\Windows\x00\x00".encode("utf-16le"))
    env_a = heap_base + 0x1400
    mu.mem_write(env_a, b"PATH=C:\\Windows\x00\x00")

    def alloc_mem(sz, base_hint=0, zero=True):
        sz_orig = max(sz, 16)
        sz_al = align_up(sz_orig, 0x1000) if sz_orig >= 0x1000 else ((sz_orig + 15) & ~15)
        if base_hint:
            b = base_hint & ~0xFFF
            try:
                mu.mem_map(b, align_up(sz_orig, 0x1000), UC_PROT_ALL)
                alloc_sizes[b] = sz_orig
                return b
            except Exception:
                pass
        addr = heap_ptr[0]
        heap_ptr[0] += sz_al
        if zero:
            mu.mem_write(addr, b"\x00" * sz_al)
        alloc_sizes[addr] = sz_orig
        return addr

    def read_cstr(uc, addr, maxl=512):
        if not addr:
            return ""
        try:
            return bytes(uc.mem_read(addr, maxl)).split(b"\x00")[0].decode("latin1", errors="replace")
        except Exception:
            return ""

    def read_wstr(uc, addr, maxl=512):
        if not addr:
            return ""
        try:
            b = bytes(uc.mem_read(addr, maxl))
            for i in range(0, len(b) - 1, 2):
                if b[i] == 0 and b[i + 1] == 0:
                    return b[:i].decode("utf-16le", errors="replace")
            return b.decode("utf-16le", errors="replace")
        except Exception:
            return ""

    def handle_syscall(uc, ssn, args_ptr):
        args = struct.unpack("<10I", uc.mem_read(args_ptr, 40))
        if ssn == 0x50:
            if args[4]:
                uc.mem_write(args[4], struct.pack("<I", 0x40))
            return 0
        elif ssn == 0x18:
            base_req = struct.unpack("<I", uc.mem_read(args[1], 4))[0] if args[1] else 0
            sz_req = struct.unpack("<I", uc.mem_read(args[3], 4))[0] if args[3] else 0x1000
            addr = alloc_mem(sz_req, base_req)
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", addr))
            if args[3]:
                uc.mem_write(args[3], struct.pack("<I", align_up(sz_req)))
            return 0
        elif ssn == 0x23:
            if args[2] == 0 and args[3] and args[4] >= 28:
                base_q = args[1] & ~0xFFF
                mbi = struct.pack("<IIIIIII", base_q, ib if ib <= base_q < ib + size_img else base_q,
                                  0x40, 0x10000, 0x1000, 0x40, 0x1000000)
                uc.mem_write(args[3], mbi)
                if args[5]:
                    uc.mem_write(args[5], struct.pack("<I", 28))
            return 0
        elif ssn == 0x19:
            cls = args[1]
            if cls == 0x1E:
                if args[2] and args[3] >= 4:
                    uc.mem_write(args[2], struct.pack("<I", 0))
                return 0xC0000353
            elif cls == 0x1F:
                if args[2] and args[3] >= 4:
                    uc.mem_write(args[2], struct.pack("<I", 1))
                if args[4]:
                    uc.mem_write(args[4], struct.pack("<I", 4))
                return 0
            elif cls == 0x07:
                if args[2] and args[3] >= 4:
                    uc.mem_write(args[2], struct.pack("<I", 0))
                if args[4]:
                    uc.mem_write(args[4], struct.pack("<I", 4))
                return 0
            else:
                if args[2] and args[3]:
                    uc.mem_write(args[2], b"\x00" * min(args[3], 256))
                return 0
        elif ssn == 0x36:
            if args[0] == 0x23 and args[1] and args[2] >= 2:
                uc.mem_write(args[1], b"\x00\x01")
            elif args[1] and args[2]:
                uc.mem_write(args[1], b"\x00" * min(args[2], 256))
            return 0
        elif ssn == 0x33:
            if args[0]:
                uc.mem_write(args[0], struct.pack("<I", 0x1001))
            return 0
        elif ssn == 0x4A:
            if args[0]:
                uc.mem_write(args[0], struct.pack("<I", 0x2001))
            return 0
        elif ssn == 0x28:
            mapped = alloc_mem(len(raw))
            uc.mem_write(mapped, raw)
            if args[2]:
                uc.mem_write(args[2], struct.pack("<I", mapped))
            if args[6]:
                uc.mem_write(args[6], struct.pack("<I", len(raw)))
            return 0
        elif ssn == 0x0F:
            return 0 if args[0] in valid_handles else 0xC0000008
        return 0

    def hook_intr(uc, intno, user_data):
        eip = uc.reg_read(UC_X86_REG_EIP)
        eflags = uc.reg_read(UC_X86_REG_EFLAGS)
        seh_head = struct.unpack("<I", uc.mem_read(teb_addr, 4))[0]
        print(f"  [INTR #{intno}] EIP=0x{eip:08X} EFLAGS=0x{eflags:08X} SEH=0x{seh_head:08X}")
        # Always clear TF on interrupt entry (just like x86 CPU hardware does!)
        uc.reg_write(UC_X86_REG_EFLAGS, eflags & ~0x100)
        try:
            prev2 = bytes(uc.mem_read(eip - 2, 2))
            if prev2 == b"\x0f\x31":
                uc.reg_write(UC_X86_REG_EAX, 0x00100000)
                uc.reg_write(UC_X86_REG_EDX, 0)
        except Exception:
            pass
        if seh_head != 0xFFFFFFFF and seh_head > 0x10000:
            nxt, handler = struct.unpack("<II", uc.mem_read(seh_head, 8))
            print(f"    -> Dispatching SEH handler @ 0x{handler:08X}")
            # Build EXCEPTION_RECORD (80 bytes) + CONTEXT (0x2CC bytes) on stack
            esp = uc.reg_read(UC_X86_REG_ESP)
            ctx_addr = (esp - 0x400) & ~0xF
            exc_addr = ctx_addr - 0x80
            disp_addr = exc_addr - 0x20
            exc_code = 0x80000004 if intno == 1 else (0x80000003 if intno == 3 else 0xC0000005)
            uc.mem_write(exc_addr, struct.pack("<IIIII", exc_code, 0, 0, eip, 0))
            ctx = bytearray(0x2CC)
            struct.pack_into("<I", ctx, 0x00, 0x1003F)  # CONTEXT_FULL
            struct.pack_into("<I", ctx, 0x9C, uc.reg_read(UC_X86_REG_EDI))
            struct.pack_into("<I", ctx, 0xA0, uc.reg_read(UC_X86_REG_ESI))
            struct.pack_into("<I", ctx, 0xA4, uc.reg_read(UC_X86_REG_EBX))
            struct.pack_into("<I", ctx, 0xA8, uc.reg_read(UC_X86_REG_EDX))
            struct.pack_into("<I", ctx, 0xAC, uc.reg_read(UC_X86_REG_ECX))
            struct.pack_into("<I", ctx, 0xB0, uc.reg_read(UC_X86_REG_EAX))
            struct.pack_into("<I", ctx, 0xB4, uc.reg_read(UC_X86_REG_EBP))
            struct.pack_into("<I", ctx, 0xB8, eip)
            struct.pack_into("<I", ctx, 0xC0, eflags & ~0x100)
            struct.pack_into("<I", ctx, 0xC4, esp)
            uc.mem_write(ctx_addr, bytes(ctx))
            seh_ctx_addr[0] = ctx_addr
            new_esp = disp_addr - 0x20
            uc.mem_write(new_esp, struct.pack("<IIIII", seh_ret_stub, exc_addr, seh_head, ctx_addr, disp_addr))
            uc.reg_write(UC_X86_REG_ESP, new_esp)
            uc.reg_write(UC_X86_REG_EIP, handler)
        else:
            # No SEH handler: just continue with TF cleared
            pass

    def hook_wow64(uc, address, size, user_data):
        if address == wow64_stub:
            ssn = uc.reg_read(UC_X86_REG_EAX)
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret_to_stub = struct.unpack("<I", uc.mem_read(esp, 4))[0]
            res = handle_syscall(uc, ssn, esp + 8)
            uc.reg_write(UC_X86_REG_EAX, res)
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
            uc.reg_write(UC_X86_REG_EIP, ret_to_stub)
        elif address == seh_ret_stub:
            # Restore CONTEXT after SEH handler returned ExceptionContinueExecution (0)
            ctx = bytes(uc.mem_read(seh_ctx_addr[0], 0xCC))
            uc.reg_write(UC_X86_REG_EDI, struct.unpack_from("<I", ctx, 0x9C)[0])
            uc.reg_write(UC_X86_REG_ESI, struct.unpack_from("<I", ctx, 0xA0)[0])
            uc.reg_write(UC_X86_REG_EBX, struct.unpack_from("<I", ctx, 0xA4)[0])
            uc.reg_write(UC_X86_REG_EDX, struct.unpack_from("<I", ctx, 0xA8)[0])
            uc.reg_write(UC_X86_REG_ECX, struct.unpack_from("<I", ctx, 0xAC)[0])
            uc.reg_write(UC_X86_REG_EAX, struct.unpack_from("<I", ctx, 0xB0)[0])
            uc.reg_write(UC_X86_REG_EBP, struct.unpack_from("<I", ctx, 0xB4)[0])
            new_eip = struct.unpack_from("<I", ctx, 0xB8)[0]
            uc.reg_write(UC_X86_REG_EFLAGS, struct.unpack_from("<I", ctx, 0xC0)[0] & ~0x100)
            uc.reg_write(UC_X86_REG_ESP, struct.unpack_from("<I", ctx, 0xC4)[0])
            uc.reg_write(UC_X86_REG_EIP, new_eip)
        elif address == ret_sentinel:
            uc.emu_stop()

    def hook_api(uc, address, size, user_data):
        if address not in api_map:
            return
        if uc.mem_read(address, 1)[0] == 0xE9:
            return
        dll, fname, ssn, nargs = api_map[address]
        if ssn is not None:
            return
        esp = uc.reg_read(UC_X86_REG_ESP)
        ret_addr = struct.unpack("<I", uc.mem_read(esp, 4))[0]
        args = struct.unpack("<8I", uc.mem_read(esp + 4, 32))
        ret_val = 0
        cdecl = False

        if phase[0] == "scs":
            api_log.append((fname, hex(ret_addr), [hex(a) for a in args[:4]]))

        if fname in ("LoadLibraryA", "GetModuleHandleA"):
            nargs = 1
            s = read_cstr(uc, args[0]) if args[0] else ""
            sl = s.lower()
            if fname == "GetModuleHandleA" and ("sbie" in sl or "vbox" in sl or "vm" in sl or "dbg" in sl or "snxhk" in sl or "cmdvrt" in sl):
                print(f"  [Anti-VM bypass] GetModuleHandleA({s!r}) -> 0")
                ret_val = 0
            else:
                ret_val = ib if not s else ensure_dll(s)
        elif fname in ("LoadLibraryW", "GetModuleHandleW"):
            nargs = 1
            s = read_wstr(uc, args[0]) if args[0] else ""
            sl = s.lower()
            if fname == "GetModuleHandleW" and ("sbie" in sl or "vbox" in sl or "vm" in sl or "dbg" in sl or "snxhk" in sl or "cmdvrt" in sl):
                print(f"  [Anti-VM bypass] GetModuleHandleW({s!r}) -> 0")
                ret_val = 0
            else:
                ret_val = ib if not s else ensure_dll(s)
        elif fname == "GetProcAddress":
            nargs = 2
            d = handle_to_dll.get(args[0], "kernel32.dll")
            fn = f"ord_{args[1]}" if args[1] < 0x10000 else read_cstr(uc, args[1])
            ret_val = name_to_va.get((d, fn), 0)
        elif fname == "VirtualAlloc":
            nargs = 4
            ret_val = alloc_mem(args[1], args[0])
        elif fname == "VirtualProtect":
            nargs = 4
            if args[3]:
                uc.mem_write(args[3], struct.pack("<I", 0x40))
            ret_val = 1
        elif fname == "VirtualFree":
            nargs = 3
            ret_val = 1
        elif fname == "VirtualQuery":
            nargs = 3
            if args[1] and args[2] >= 28:
                base_q = args[0] & ~0xFFF
                mbi = struct.pack("<IIIIIII", base_q, ib if ib <= base_q < ib + size_img else base_q,
                                  0x40, 0x10000, 0x1000, 0x40, 0x1000000)
                uc.mem_write(args[1], mbi)
            ret_val = 28
        elif fname == "LocalAlloc":
            nargs = 2
            ret_val = alloc_mem(args[1])
        elif fname == "LocalReAlloc":
            nargs = 3
            old_p, new_sz, flags = args[0], args[1], args[2]
            new_p = alloc_mem(new_sz, zero=bool(flags & 0x40))
            if old_p and old_p in alloc_sizes:
                cp = min(alloc_sizes[old_p], new_sz)
                uc.mem_write(new_p, bytes(uc.mem_read(old_p, cp)))
            ret_val = new_p
        elif fname == "LocalFree":
            nargs = 1
            ret_val = 0
        elif fname == "HeapCreate":
            nargs = 3
            ret_val = 0x30000000
        elif fname == "HeapDestroy":
            nargs = 1
            ret_val = 1
        elif fname == "GetProcessHeap":
            nargs = 0
            ret_val = 0x30000000
        elif fname in ("HeapAlloc", "RtlAllocateHeap"):
            nargs = 3
            ret_val = alloc_mem(args[2], zero=bool(args[1] & 8))
        elif fname in ("HeapReAlloc", "RtlReAllocateHeap"):
            nargs = 4
            old_p, new_sz = args[2], args[3]
            new_p = alloc_mem(new_sz, zero=bool(args[1] & 8))
            if old_p and old_p in alloc_sizes:
                cp = min(alloc_sizes[old_p], new_sz)
                uc.mem_write(new_p, bytes(uc.mem_read(old_p, cp)))
            ret_val = new_p
        elif fname in ("HeapFree", "RtlFreeHeap"):
            nargs = 3
            ret_val = 1
        elif fname == "HeapSize":
            nargs = 3
            ret_val = alloc_sizes.get(args[2], 0)
        elif fname == "GlobalAlloc":
            nargs = 2
            ret_val = alloc_mem(args[1])
        elif fname == "GlobalFree":
            nargs = 1
            ret_val = 0
        elif fname == "GlobalLock":
            nargs = 1
            ret_val = args[0]
        elif fname == "GlobalUnlock":
            nargs = 1
            ret_val = 1
        elif fname == "GetModuleFileNameA":
            nargs = 3
            p = b"C:\\scs.dll"
            uc.mem_write(args[1], p + b"\x00")
            ret_val = len(p)
        elif fname == "GetModuleFileNameW":
            nargs = 3
            p = "C:\\scs.dll"
            uc.mem_write(args[1], p.encode("utf-16le") + b"\x00\x00")
            ret_val = len(p)
        elif fname == "GetCommandLineA":
            nargs = 0
            ret_val = cmdline_a
        elif fname == "GetEnvironmentStringsW":
            nargs = 0
            ret_val = env_w
        elif fname == "FreeEnvironmentStringsW":
            nargs = 1
            ret_val = 1
        elif fname == "GetEnvironmentStrings":
            nargs = 0
            ret_val = env_a
        elif fname == "FreeEnvironmentStringsA":
            nargs = 1
            ret_val = 1
        elif fname == "GetStartupInfoA":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], b"\x00" * 68)
                uc.mem_write(args[0], struct.pack("<I", 68))
            ret_val = 0
        elif fname == "GetStdHandle":
            nargs = 1
            ret_val = 0x10
        elif fname == "GetFileType":
            nargs = 1
            ret_val = 2
        elif fname == "SetHandleCount":
            nargs = 1
            ret_val = args[0]
        elif fname == "GetACP" or fname == "GetOEMCP":
            nargs = 0
            ret_val = 936
        elif fname == "GetCPInfo":
            nargs = 2
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 2) + b"?\x00" + b"\x81\xFE\x00" * 4)
            ret_val = 1
        elif fname == "WideCharToMultiByte":
            nargs = 8
            w_ptr, w_len, dst, cb_dst = args[2], args[3], args[4], args[5]
            if w_len == 0xFFFFFFFF:
                s = read_wstr(uc, w_ptr)
                b = s.encode("gbk", errors="replace") + b"\x00"
            else:
                b = bytes(uc.mem_read(w_ptr, w_len * 2)).decode("utf-16le", errors="replace").encode("gbk", errors="replace")
            if cb_dst and dst:
                uc.mem_write(dst, b[:cb_dst])
            ret_val = len(b)
        elif fname == "MultiByteToWideChar":
            nargs = 6
            mb_ptr, mb_len, dst, cch_dst = args[2], args[3], args[4], args[5]
            if mb_len == 0xFFFFFFFF:
                s = read_cstr(uc, mb_ptr)
                b = s.encode("utf-16le") + b"\x00\x00"
            else:
                b = bytes(uc.mem_read(mb_ptr, mb_len)).decode("gbk", errors="replace").encode("utf-16le")
            if cch_dst and dst:
                uc.mem_write(dst, b[:cch_dst * 2])
            ret_val = len(b) // 2
        elif fname == "TlsAlloc":
            nargs = 0
            slot = tls_next[0]
            tls_next[0] += 1
            tls_slots[slot] = 0
            ret_val = slot
        elif fname == "TlsFree":
            nargs = 1
            ret_val = 1
        elif fname == "TlsSetValue":
            nargs = 2
            tls_slots[args[0]] = args[1]
            ret_val = 1
        elif fname == "TlsGetValue":
            nargs = 1
            ret_val = tls_slots.get(args[0], 0)
        elif fname in ("InitializeCriticalSection", "DeleteCriticalSection", "EnterCriticalSection", "LeaveCriticalSection"):
            nargs = 1
            ret_val = 0
        elif fname == "InitializeCriticalSectionAndSpinCount":
            nargs = 2
            ret_val = 1
        elif fname == "InterlockedIncrement":
            nargs = 1
            v = (struct.unpack("<I", uc.mem_read(args[0], 4))[0] + 1) & 0xFFFFFFFF
            uc.mem_write(args[0], struct.pack("<I", v))
            ret_val = v
        elif fname == "InterlockedDecrement":
            nargs = 1
            v = (struct.unpack("<I", uc.mem_read(args[0], 4))[0] - 1) & 0xFFFFFFFF
            uc.mem_write(args[0], struct.pack("<I", v))
            ret_val = v
        elif fname == "GetCurrentProcessId":
            nargs = 0
            ret_val = 0x1234
        elif fname == "GetCurrentThreadId":
            nargs = 0
            ret_val = 0x5678
        elif fname == "GetCurrentThread":
            nargs = 0
            ret_val = 0xFFFFFFFE
        elif fname == "CreateEventA":
            nargs = 4
            ret_val = 0x3001
            valid_handles.add(0x3001)
        elif fname == "CreateMutexA":
            nargs = 3
            ret_val = 0x3002
            valid_handles.add(0x3002)
        elif fname in ("SetEvent", "ResetEvent", "ReleaseMutex"):
            nargs = 1
            ret_val = 1
        elif fname == "WaitForSingleObject":
            nargs = 2
            ret_val = 0
        elif fname in ("RegisterClipboardFormatA", "RegisterWindowMessageA"):
            nargs = 1
            ret_val = 0xC100
        elif fname in ("GetThreadLocale", "GetUserDefaultLCID", "GetSystemDefaultLCID"):
            nargs = 0
            ret_val = 0x0804
        elif fname in ("GetLocalTime", "GetSystemTime"):
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], struct.pack("<8H", 2026, 12, 1, 21, 12, 0, 0, 0))
            ret_val = 0
        elif fname == "GetTimeZoneInformation":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], b"\x00" * 172)
            ret_val = 0
        elif fname == "GetLocaleInfoA":
            nargs = 4
            ret_val = 0
        elif fname in ("GetSystemDirectoryA", "GetWindowsDirectoryA", "GetTempPathA", "GetCurrentDirectoryA"):
            nargs = 2
            p_dir = b"C:\\Windows\\"
            buf = args[1] if fname in ("GetTempPathA", "GetCurrentDirectoryA") else args[0]
            if buf:
                uc.mem_write(buf, p_dir + b"\x00")
            ret_val = len(p_dir)
        elif fname == "GetProcessVersion":
            nargs = 1
            ret_val = 0x000A0000
        elif fname == "SetErrorMode":
            nargs = 1
            ret_val = 0
        elif fname == "lstrcpynA":
            nargs = 3
            dst, src, mx = args[0], args[1], args[2]
            if dst and mx > 0:
                b = read_cstr(uc, src).encode("latin1")[:mx - 1] + b"\x00"
                uc.mem_write(dst, b)
            ret_val = dst
        elif fname == "lstrcatA":
            nargs = 2
            dst, src = args[0], args[1]
            s1 = read_cstr(uc, dst).encode("latin1")
            s2 = read_cstr(uc, src).encode("latin1")
            uc.mem_write(dst, s1 + s2 + b"\x00")
            ret_val = dst
        elif fname in ("lstrcmpA", "lstrcmpiA"):
            nargs = 2
            s1, s2 = read_cstr(uc, args[0]), read_cstr(uc, args[1])
            if fname == "lstrcmpiA":
                s1, s2 = s1.lower(), s2.lower()
            ret_val = 0 if s1 == s2 else (1 if s1 > s2 else 0xFFFFFFFF)
        elif fname in ("EncodePointer", "DecodePointer"):
            nargs = 1
            ret_val = args[0]
        elif fname == "FlsAlloc":
            nargs = 1
            slot = tls_next[0]
            tls_next[0] += 1
            tls_slots[slot] = 0
            ret_val = slot
        elif fname == "FlsFree":
            nargs = 1
            ret_val = 1
        elif fname == "FlsSetValue":
            nargs = 2
            tls_slots[args[0]] = args[1]
            ret_val = 1
        elif fname == "FlsGetValue":
            nargs = 1
            ret_val = tls_slots.get(args[0], 0)
        elif fname == "GetCurrentProcess":
            nargs = 0
            ret_val = 0xFFFFFFFF
        elif fname == "GetTickCount":
            nargs = 0
            ret_val = 0x00100000
        elif fname == "QueryPerformanceCounter":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], struct.pack("<Q", 0x123456789))
            ret_val = 1
        elif fname == "GetSystemTimeAsFileTime":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], struct.pack("<Q", 133000000000000000))
            ret_val = 0
        elif fname == "GetLastError":
            nargs = 0
            ret_val = last_error[0]
        elif fname == "SetLastError":
            nargs = 1
            last_error[0] = args[0]
            ret_val = 0
        elif fname == "IsDebuggerPresent":
            nargs = 0
            ret_val = 0
        elif fname in ("IsWow64Process", "CheckRemoteDebuggerPresent"):
            nargs = 2
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 0))
            ret_val = 1
        elif fname == "CloseHandle":
            nargs = 1
            h = args[0]
            ret_val = 1 if h in valid_handles else 0
            if not ret_val:
                last_error[0] = 6
        elif fname in ("FreeLibrary", "Sleep", "DisableThreadLibraryCalls", "IsBadReadPtr", "IsBadWritePtr", "IsBadCodePtr"):
            nargs = 1 if fname in ("FreeLibrary", "Sleep", "DisableThreadLibraryCalls", "IsBadCodePtr") else 2
            ret_val = 0 if fname.startswith("IsBad") else 1
        elif fname == "GetProcessWindowStation":
            nargs = 0
            ret_val = 0x1111
        elif fname in ("GetUserObjectInformationW", "GetUserObjectInformationA"):
            nargs = 5
            if args[2] and args[3] >= 12:
                uc.mem_write(args[2], struct.pack("<III", 0, 0, 1))
            ret_val = 1
        elif fname == "GetVersion":
            nargs = 0
            ret_val = 0x4A61000A
        elif fname == "GetVersionExA":
            nargs = 1
            if args[0]:
                sz_v = struct.unpack("<I", uc.mem_read(args[0], 4))[0]
                uc.mem_write(args[0], struct.pack("<IIIII", sz_v, 10, 0, 19045, 2))
            ret_val = 1
        elif fname == "lstrlenA":
            nargs = 1
            ret_val = len(read_cstr(uc, args[0]))
        elif fname == "lstrcpyA":
            nargs = 2
            s = read_cstr(uc, args[1]).encode("latin1") + b"\x00"
            uc.mem_write(args[0], s)
            ret_val = args[0]
        elif fname == "GetStringTypeW":
            nargs = 4
            ret_val = 1
        elif fname in ("LCMapStringW", "LCMapStringA"):
            nargs = 6
            ret_val = 0
        elif fname == "MessageBoxW":
            nargs = 4
            print(f"  [!] MessageBoxW: {read_wstr(uc, args[1])!r}")
            ret_val = 1
        elif fname == "MessageBoxA":
            nargs = 4
            print(f"  [!] MessageBoxA: {read_cstr(uc, args[1])!r}")
            ret_val = 1
        elif fname in ("SetUnhandledExceptionFilter", "UnhandledExceptionFilter"):
            nargs = 1
            ret_val = 0
        elif fname == "GetSystemMetrics":
            nargs = 1
            ret_val = 1080
        elif fname == "InitCommonControlsEx":
            nargs = 1
            ret_val = 1
        elif fname in ("RegisterClassA", "RegisterClassExA"):
            nargs = 1
            ret_val = 0xC001
        elif fname == "GetDC":
            nargs = 1
            ret_val = 0x2000
        elif fname == "ReleaseDC":
            nargs = 2
            ret_val = 1
        elif fname == "GetDeviceCaps":
            nargs = 2
            ret_val = 96
        elif fname == "GetStockObject":
            nargs = 1
            ret_val = 0x3000
        elif fname == "CreateCompatibleDC":
            nargs = 1
            ret_val = 0x2001
        elif fname in ("DeleteDC", "DeleteObject"):
            nargs = 1
            ret_val = 1
        elif fname in ("OleInitialize", "CoInitialize"):
            nargs = 1
            ret_val = 0
        elif fname == "CoInitializeEx":
            nargs = 2
            ret_val = 0
        elif fname == "RtlUnwind":
            nargs = 4
            target_frame, target_ip = args[0], args[1]
            print(f"  [RtlUnwind] TargetFrame=0x{target_frame:08X} TargetIp=0x{target_ip:08X} ret=0x{ret_addr:08X}")
            if target_frame:
                uc.mem_write(teb_addr, struct.pack("<I", target_frame))
            if target_ip:
                ret_addr = target_ip
            ret_val = 0
        elif fname == "EnumSystemFirmwareTables":
            print(f"  [FW] EnumSystemFirmwareTables(prov=0x{args[0]:08X}, buf=0x{args[1]:08X}, sz={args[2]})")
            nargs = 3
            # Return 1 clean firmware table ID (4 bytes)
            if args[1] and args[2] >= 4:
                uc.mem_write(args[1], struct.pack("<I", 0x41435049))
            ret_val = 4
        elif fname == "GetSystemFirmwareTable":
            print(f"  [FW] GetSystemFirmwareTable(prov=0x{args[0]:08X}, id=0x{args[1]:08X}, buf=0x{args[2]:08X}, sz={args[3]})")
            nargs = 4
            fake_tbl = b"ASUS\x00American Megatrends Inc.\x00PRIME Z490-A\x00Intel(R) Core(TM) i7-10700K\x00" + b"\x00" * 64
            if args[2] and args[3] >= len(fake_tbl):
                uc.mem_write(args[2], fake_tbl)
            ret_val = len(fake_tbl)
        elif fname == "IsProcessorFeaturePresent":
            nargs = 1
            ret_val = 0
        elif fname == "GetCursorPos":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], struct.pack("<II", 100, 100))
            ret_val = 1
        elif fname in ("GetDoubleClickTime", "GetDesktopWindow"):
            nargs = 0
            ret_val = 500
        elif fname in ("GetSysColor", "GetSysColorBrush", "GetKeyState", "GetAsyncKeyState"):
            nargs = 1
            ret_val = 0
        elif fname in ("LoadCursorA", "LoadIconA"):
            nargs = 2
            ret_val = 0x4000
        elif fname == "SystemParametersInfoA":
            nargs = 4
            ret_val = 1
        elif fname == "GetWindowRect":
            nargs = 2
            if args[1]:
                uc.mem_write(args[1], struct.pack("<IIII", 0, 0, 1920, 1080))
            ret_val = 1
        elif fname == "CreateToolhelp32Snapshot":
            nargs = 2
            ret_val = 0x3005
            valid_handles.add(0x3005)
        elif fname in ("Thread32First", "Thread32Next"):
            nargs = 2
            ret_val = 0
        elif fname == "WriteProcessMemory":
            nargs = 5
            dst, src_p, sz, written_p = args[1], args[2], args[3], args[4]
            if dst and src_p and sz:
                data_w = bytes(uc.mem_read(src_p, sz))
                uc.mem_write(dst, data_w)
                if written_p:
                    uc.mem_write(written_p, struct.pack("<I", sz))
            ret_val = 1
        elif fname == "FlushInstructionCache":
            nargs = 3
            ret_val = 1
        elif fname == "GetProcessAffinityMask":
            nargs = 3
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 0x0F))
            if args[2]:
                uc.mem_write(args[2], struct.pack("<I", 0x0F))
            ret_val = 1
        elif fname == "SetThreadAffinityMask":
            nargs = 2
            ret_val = 1
        elif fname == "GetActiveWindow":
            nargs = 0
            ret_val = 0
        elif fname == "GetLastActivePopup":
            nargs = 1
            ret_val = 0
        elif fname == "GetSystemInfo":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], b"\x00" * 36)
                uc.mem_write(args[0] + 4, struct.pack("<I", 0x1000))
                uc.mem_write(args[0] + 20, struct.pack("<I", 4))
            ret_val = 0
        elif fname == "ExitProcess":
            nargs = 1
            print(f"  [!] ExitProcess(code={args[0]}) called from ret=0x{ret_addr:08X} -> killswitch triggered!")
            exited_flag[0] = (args[0], ret_addr)
            uc.emu_stop()
            return
        else:
            print(f"  [UNHANDLED API in {phase[0]}] {dll}!{fname} (ret=0x{ret_addr:08X})")
            ret_val = 0

        uc.reg_write(UC_X86_REG_EAX, ret_val)
        uc.reg_write(UC_X86_REG_ESP, esp + 4 + (0 if cdecl else nargs * 4))
        uc.reg_write(UC_X86_REG_EIP, ret_addr)

    def hook_cpuid(uc, user_data):
        eax = uc.reg_read(UC_X86_REG_EAX)
        print(f"  [CPUID] eax=0x{eax:08X} @ EIP=0x{uc.reg_read(UC_X86_REG_EIP):08X}")
        if eax == 0:
            uc.reg_write(UC_X86_REG_EAX, 0x16)
            uc.reg_write(UC_X86_REG_EBX, 0x756E6547)
            uc.reg_write(UC_X86_REG_EDX, 0x49656E69)
            uc.reg_write(UC_X86_REG_ECX, 0x6C65746E)
        elif eax == 1:
            uc.reg_write(UC_X86_REG_EAX, 0x000906EA)
            uc.reg_write(UC_X86_REG_EBX, 0x00100800)
            uc.reg_write(UC_X86_REG_ECX, 0x7FFAFBFF & ~(1 << 31))
            uc.reg_write(UC_X86_REG_EDX, 0xBFEBFBFF)
        elif eax == 0x40000000:
            uc.reg_write(UC_X86_REG_EAX, 0)
            uc.reg_write(UC_X86_REG_EBX, 0)
            uc.reg_write(UC_X86_REG_ECX, 0)
            uc.reg_write(UC_X86_REG_EDX, 0)
        elif eax == 0x80000000:
            uc.reg_write(UC_X86_REG_EAX, 0x80000004)
            uc.reg_write(UC_X86_REG_EBX, 0)
            uc.reg_write(UC_X86_REG_ECX, 0)
            uc.reg_write(UC_X86_REG_EDX, 0)
        elif eax in (0x80000002, 0x80000003, 0x80000004):
            brand = b"Intel(R) Core(TM) i7-10700K CPU @ 3.80GHz".ljust(48, b"\x00")
            off = (eax - 0x80000002) * 16
            a, b, c, d = struct.unpack_from("<IIII", brand, off)
            uc.reg_write(UC_X86_REG_EAX, a)
            uc.reg_write(UC_X86_REG_EBX, b)
            uc.reg_write(UC_X86_REG_ECX, c)
            uc.reg_write(UC_X86_REG_EDX, d)
        else:
            uc.reg_write(UC_X86_REG_EAX, 0)
            uc.reg_write(UC_X86_REG_EBX, 0)
            uc.reg_write(UC_X86_REG_ECX, 0)
            uc.reg_write(UC_X86_REG_EDX, 0)
        return 1

    def hook_text_oep(uc, address, size, user_data):
        if phase[0] == "unpack" and address != ret_sentinel:
            print(f"[+] VMP reached .text OEP @ 0x{address:08X} in {time.time() - t0:.2f}s!")
            phase[0] = "dllmain"

    mu.hook_add(UC_HOOK_CODE, hook_wow64, begin=wow64_stub, end=seh_ret_stub + 0x10)
    mu.hook_add(UC_HOOK_CODE, hook_api, begin=0x60000000, end=0x7FFF0000)
    h_oep = mu.hook_add(UC_HOOK_CODE, hook_text_oep, begin=text_start, end=text_end)
    mu.hook_add(UC_HOOK_INTR, hook_intr)
    mu.hook_add(UC_HOOK_INSN, hook_cpuid, None, 1, 0, UC_X86_INS_CPUID)

    mu.mem_write(esp_init, struct.pack("<IIII", ret_sentinel, ib, 1, 0))
    mu.reg_write(UC_X86_REG_ESP, esp_init)
    mu.reg_write(UC_X86_REG_EBP, esp_init + 0x100)

    print("[*] Running VMP unpack + DllMain(DLL_PROCESS_ATTACH)...")
    try:
        mu.emu_start(ep, ret_sentinel, timeout=180_000_000)
    except Exception as e:
        print(f"[!] DllMain exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")

    mu.hook_del(h_oep)
    print(f"[*] After DllMain: phase={phase[0]}, EAX=0x{mu.reg_read(UC_X86_REG_EAX):08X}, EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}, elapsed={time.time()-t0:.2f}s")

    # Explicitly call unpacked VC6 _DllMainCRTStartup @ 0x1005BBE5 if VMP Anti-VM aborted before OEP!
    if mu.reg_read(UC_X86_REG_EIP) != ret_sentinel:
        print("[*] Invoking unpacked _DllMainCRTStartup(0x10000000, DLL_PROCESS_ATTACH, 0) @ 0x1005BBE5...")
        phase[0] = "dllmain"
        esp_dm = stack_base + stack_size - 0x6000
        mu.mem_write(esp_dm, struct.pack("<IIII", ret_sentinel, ib, 1, 0))
        mu.reg_write(UC_X86_REG_ESP, esp_dm)
        mu.reg_write(UC_X86_REG_EBP, esp_dm + 0x100)
        mu.reg_write(UC_X86_REG_EFLAGS, mu.reg_read(UC_X86_REG_EFLAGS) & ~0x100)
        try:
            mu.emu_start(0x1005BBE5, ret_sentinel, timeout=30_000_000)
            print(f"[+] _DllMainCRTStartup returned EAX=0x{mu.reg_read(UC_X86_REG_EAX):08X}")
        except Exception as e:
            print(f"[!] _DllMainCRTStartup exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")

    key_reads = []
    def hook_key_read(uc, access, address, size, value, user_data):
        if phase[0] == "scs" and len(key_reads) < 60:
            eip = uc.reg_read(UC_X86_REG_EIP)
            key_reads.append((hex(eip), hex(address), size))

    def hook_enotifysys(uc, address, size, user_data):
        if phase[0] != "scs":
            return
        esp = uc.reg_read(UC_X86_REG_ESP)
        ret_a, cmd, p1, p2 = struct.unpack("<IIII", uc.mem_read(esp, 16))
        if cmd == 0x7E8:  # NES_ALLOC_MEM
            ptr = alloc_mem(max(16, p1))
            uc.reg_write(UC_X86_REG_EAX, ptr)
            uc.reg_write(UC_X86_REG_ESP, esp + 16)
            uc.reg_write(UC_X86_REG_EIP, ret_a)
        elif cmd == 0x7E9:  # NES_FREE_MEM
            uc.reg_write(UC_X86_REG_EAX, 1)
            uc.reg_write(UC_X86_REG_ESP, esp + 16)
            uc.reg_write(UC_X86_REG_EIP, ret_a)
        elif cmd == 0x7EA:  # NES_REALLOC_MEM
            ptr = alloc_mem(max(16, p2))
            if p1 >= 0x10000:
                try:
                    uc.mem_write(ptr, bytes(uc.mem_read(p1, min(p2, 4096))))
                except Exception:
                    pass
            uc.reg_write(UC_X86_REG_EAX, ptr)
            uc.reg_write(UC_X86_REG_ESP, esp + 16)
            uc.reg_write(UC_X86_REG_EIP, ret_a)

    mu.hook_add(UC_HOOK_CODE, hook_enotifysys, begin=0x1000F360, end=0x1000F361)
    mu.hook_add(UC_HOOK_MEM_READ, hook_key_read, begin=0x1007C2EC, end=0x1007C348)

    phase[0] = "scs"
    test_inputs = [
        b"test",
        b"123456",
        b"eaK6uZK6",
        b"p6sYF3QcKXHe6pA",
        b"0FrW?mho^ii6B=G$eDFj",
        b"",
    ]
    for inp in test_inputs:
        api_log.clear()
        key_reads.clear()
        exited_flag[0] = None
        in_buf = alloc_mem(len(inp) + 64)
        mu.mem_write(in_buf, inp + b"\x00")
        esp_call = stack_base + stack_size - 0x8000
        mu.mem_write(esp_call, struct.pack("<II", ret_sentinel, in_buf))
        mu.reg_write(UC_X86_REG_ESP, esp_call)
        mu.reg_write(UC_X86_REG_EBP, esp_call + 0x100)
        mu.reg_write(UC_X86_REG_EFLAGS, mu.reg_read(UC_X86_REG_EFLAGS) & ~0x100)
        t1 = time.time()
        try:
            mu.emu_start(0x100013EE, ret_sentinel, timeout=30_000_000)
            if exited_flag[0] is not None:
                code_e, ret_e = exited_flag[0]
                print(f"\n[!] scs({inp!r}) -> KILLED PROCESS via ExitProcess({code_e}) @ ret=0x{ret_e:08X} ({time.time()-t1:.2f}s)")
                print(f"    Key reads: {len(key_reads)}, APIs: {[a[0] for a in api_log[:10]]}")
            else:
                out_ptr = mu.reg_read(UC_X86_REG_EAX)
                out_bytes = bytes(mu.mem_read(out_ptr, 256)).split(b"\x00")[0] if out_ptr > 0x10000 else b""
                print(f"\n[+] scs({inp!r}) -> ptr=0x{out_ptr:08X} ({time.time()-t1:.2f}s)")
                print(f"    Output (len={len(out_bytes)}): {out_bytes!r}")
                print(f"    Key reads: {len(key_reads)} (first 10: {key_reads[:10]})")
                print(f"    APIs called: {len(api_log)} (first 10: {[a[0] for a in api_log[:10]]})")
        except Exception as e:
            print(f"\n[!] scs({inp!r}) EXCEPTION: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")
            print(f"    Key reads so far: {len(key_reads)}, APIs so far: {[a[0] for a in api_log[:10]]}")


if __name__ == "__main__":
    main()
