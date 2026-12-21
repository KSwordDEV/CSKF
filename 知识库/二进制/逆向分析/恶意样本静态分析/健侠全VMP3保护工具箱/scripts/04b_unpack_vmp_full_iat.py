# -*- coding: utf-8 -*-
"""
04b_unpack_vmp_full_iat.py - Full-IAT offline static Unicorn unpacker for x86 VMProtect 3.x.
Populates fake DLL export tables by statically reading export names from local SysWOW64 DLLs
(read-only metadata only; zero host code execution) so VMP 3.x completes 100% of IAT resolution
and reaches the exact Original Entry Point (OEP).
"""
import os
import struct
import sys
import time
import pefile
import capstone
from unicorn import (
    Uc, UC_ARCH_X86, UC_MODE_32,
    UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_HOOK_INTR, UC_HOOK_INSN,
    UC_PROT_ALL,
)
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
    UC_X86_REG_EIP, UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES,
    UC_X86_REG_FS, UC_X86_REG_GS, UC_X86_REG_SS, UC_X86_REG_GDTR,
    UC_X86_INS_CPUID,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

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
    """Statically parse export names + ordinals from C:\\Windows\\SysWOW64\\<dll_name>."""
    p = os.path.join(SYSWOW64, dll_name)
    if not os.path.exists(p):
        return []
    try:
        pe = pefile.PE(p, fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
        if not hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
            return []
        out = []
        seen = set()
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
    """Build a valid 32-bit fake PE DLL image containing ALL real export names."""
    exps = read_syswow64_exports(dll_name)
    if not exps:
        exps = [("DummyExport", 1)]
    # Sort by ASCII name for EAT binary search
    exps.sort(key=lambda x: x[0].encode("ascii", errors="ignore"))
    n = len(exps)
    is_ntdll = dll_name.lower() == "ntdll.dll"

    # Compute sizes dynamically
    # 0x2000: IMAGE_EXPORT_DIRECTORY (40) + dll name (64)
    # aof: n*4, aon: n*4, aoo: n*2, strings: ~32*n, stubs: 16*n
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
    for idx, (fname, orig_ord) in enumerate(exps):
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
        else:
            img[stub_rva:stub_rva + 2] = b"\x90\xC3"
        stub_map[stub_va] = (dll_name, fname, ssn, nargs)

    return bytes(img), stub_map


def unpack_vmp_full(sample_path: str, out_path: str, max_time_sec: float = 120.0):
    t0 = time.time()
    is_dll = sample_path.lower().endswith(".dll")
    print("=" * 80)
    print(f"[*] Full-IAT VMP Unpack: {sample_path} (is_dll={is_dll})")
    pe = pefile.PE(sample_path, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    size_img = align_up(pe.OPTIONAL_HEADER.SizeOfImage, 0x1000)
    ep = ib + pe.OPTIONAL_HEADER.AddressOfEntryPoint
    text_sec = pe.sections[0]
    text_start = ib + text_sec.VirtualAddress
    text_end = text_start + align_up(text_sec.Misc_VirtualSize, 0x1000)

    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(ib, size_img, UC_PROT_ALL)
    raw = open(sample_path, "rb").read()
    mu.mem_write(ib, raw[:pe.OPTIONAL_HEADER.SizeOfHeaders])
    for s in pe.sections:
        d = s.get_data()
        if d:
            mu.mem_write(ib + s.VirtualAddress, d)

    stack_base = 0x00100000
    stack_size = 0x00200000
    mu.mem_map(stack_base, stack_size, UC_PROT_ALL)
    esp_init = stack_base + stack_size - 0x2000

    mu.mem_map(0x00010000, 0x50000, UC_PROT_ALL)
    gdt_addr, teb_addr, peb_addr, ldr_addr = 0x00010000, 0x00020000, 0x00022000, 0x00024000
    wow64_stub, ret_sentinel = 0x00030000, 0x00031000
    mu.mem_write(wow64_stub, b"\x90\xC3")
    mu.mem_write(ret_sentinel, b"\x90\xC3")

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

    # Build fake DLLs dynamically from SysWOW64 exports
    dll_base_cursor = [0x60000000]
    loaded_dlls = {}  # lower_name -> (base, size)
    api_map = {}
    name_to_va = {}
    handle_to_dll = {}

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

    # Pre-load ntdll, kernel32, user32 + all imported DLLs of sample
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

    # Setup LDR for [sample, ntdll, kernel32, user32]
    modules_ldr = [
        (os.path.basename(sample_path), f"C:\\{os.path.basename(sample_path)}", ib, size_img, ep),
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

    def alloc_mem(sz, base_hint=0):
        sz = align_up(max(sz, 0x1000), 0x1000)
        if base_hint:
            b = base_hint & ~0xFFF
            try:
                mu.mem_map(b, sz, UC_PROT_ALL)
                return b
            except Exception:
                pass
        addr = heap_ptr[0]
        heap_ptr[0] += sz
        return addr

    def read_cstr(uc, addr):
        if not addr:
            return ""
        try:
            return bytes(uc.mem_read(addr, 256)).split(b"\x00")[0].decode("latin1", errors="replace")
        except Exception:
            return ""

    def read_wstr(uc, addr):
        if not addr:
            return ""
        try:
            b = bytes(uc.mem_read(addr, 512))
            for i in range(0, len(b) - 1, 2):
                if b[i] == 0 and b[i + 1] == 0:
                    return b[:i].decode("utf-16le", errors="replace")
            return b.decode("utf-16le", errors="replace")
        except Exception:
            return ""

    oep_found = [None]
    api_calls = [0]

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
        return 0

    def hook_wow64(uc, address, size, user_data):
        if address == wow64_stub:
            ssn = uc.reg_read(UC_X86_REG_EAX)
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret_to_stub = struct.unpack("<I", uc.mem_read(esp, 4))[0]
            res = handle_syscall(uc, ssn, esp + 8)
            uc.reg_write(UC_X86_REG_EAX, res)
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
            uc.reg_write(UC_X86_REG_EIP, ret_to_stub)
        elif address == ret_sentinel:
            uc.emu_stop()

    def hook_api(uc, address, size, user_data):
        if address not in api_map:
            return
        dll, fname, ssn, nargs = api_map[address]
        if ssn is not None:
            return
        api_calls[0] += 1
        esp = uc.reg_read(UC_X86_REG_ESP)
        if api_calls[0] <= 50:
            print(f'  [CALL #{api_calls[0]}] {dll}!{fname}')
        ret_addr = struct.unpack("<I", uc.mem_read(esp, 4))[0]
        args = struct.unpack("<8I", uc.mem_read(esp + 4, 32))
        ret_val = 0

        if fname in ("LoadLibraryA", "GetModuleHandleA"):
            nargs = 1
            s = read_cstr(uc, args[0]) if args[0] else ""
            ret_val = ib if not s else ensure_dll(s)
            if api_calls[0] <= 40:
                print(f"  [API #{api_calls[0]}] {fname}('{s}') -> 0x{ret_val:08X}")
        elif fname in ("LoadLibraryW", "GetModuleHandleW"):
            nargs = 1
            s = read_wstr(uc, args[0]) if args[0] else ""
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
        elif fname == "LocalFree":
            nargs = 1
            ret_val = 0
        elif fname == "GetModuleFileNameW":
            nargs = 3
            p = f"C:\\{os.path.basename(sample_path)}"
            uc.mem_write(args[1], p.encode("utf-16le") + b"\x00\x00")
            ret_val = len(p)
        elif fname == "IsDebuggerPresent":
            nargs = 0
            ret_val = 0
        elif fname == "IsWow64Process":
            nargs = 2
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 0))
            ret_val = 1
        elif fname == "CheckRemoteDebuggerPresent":
            nargs = 2
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 0))
            ret_val = 1
        elif fname == "MessageBoxW":
            nargs = 4
            print(f"  [!] MessageBoxW: {read_wstr(uc, args[1])!r}")
            ret_val = 1
        elif fname in ("FreeLibrary", "Sleep", "CloseHandle"):
            nargs = 1
            ret_val = 1
        elif fname == "GetProcessWindowStation":
            nargs = 0
            ret_val = 0x1111
        elif fname == "GetUserObjectInformationW":
            nargs = 5
            if args[2] and args[3] >= 12:
                uc.mem_write(args[2], struct.pack("<III", 0, 0, 1))
            ret_val = 1
        elif fname == "GetVersion":
            nargs = 0
            ret_val = 0x4A61000A
        else:
            print(f"  [API #{api_calls[0]}] (unhandled) {dll}!{fname}")
            ret_val = 0

        uc.reg_write(UC_X86_REG_EAX, ret_val)
        uc.reg_write(UC_X86_REG_ESP, esp + 4 + nargs * 4)
        uc.reg_write(UC_X86_REG_EIP, ret_addr)

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    def hook_text_oep(uc, address, size, user_data):
        code = bytes(uc.mem_read(address, 48))
        print(f"\n[+] REACHED OEP in .text @ 0x{address:08X} (RVA 0x{address - ib:08X}) in {time.time() - t0:.2f}s! (APIs={api_calls[0]})")
        for i, ins in enumerate(md.disasm(code, address)):
            if i >= 12:
                break
            print(f"    0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")
        oep_found[0] = address
        uc.emu_stop()

    def hook_cpuid(uc, user_data):
        eax = uc.reg_read(UC_X86_REG_EAX)
        if eax == 0:
            uc.reg_write(UC_X86_REG_EAX, 1)
            uc.reg_write(UC_X86_REG_EBX, 0x756E6547)
            uc.reg_write(UC_X86_REG_EDX, 0x49656E69)
            uc.reg_write(UC_X86_REG_ECX, 0x6C65746E)
        else:
            uc.reg_write(UC_X86_REG_EAX, 0x000906EA)
            uc.reg_write(UC_X86_REG_EBX, 0x00100800)
            uc.reg_write(UC_X86_REG_ECX, 0x7FFAFBFF & ~(1 << 31))
            uc.reg_write(UC_X86_REG_EDX, 0xBFEBFBFF)

    mu.hook_add(UC_HOOK_CODE, hook_wow64, begin=wow64_stub, end=ret_sentinel + 0x10)
    mu.hook_add(UC_HOOK_CODE, hook_api, begin=0x60000000, end=0x7FFF0000)
    mu.hook_add(UC_HOOK_CODE, hook_text_oep, begin=text_start, end=text_end)
    mu.hook_add(UC_HOOK_INSN, hook_cpuid, None, 1, 0, UC_X86_INS_CPUID)

    if is_dll:
        mu.mem_write(esp_init, struct.pack("<IIII", ret_sentinel, ib, 1, 0))
    else:
        mu.mem_write(esp_init, struct.pack("<I", ret_sentinel))
    mu.reg_write(UC_X86_REG_ESP, esp_init)
    mu.reg_write(UC_X86_REG_EBP, esp_init + 0x100)

    print(f"[*] Loaded {len(loaded_dlls)} SysWOW64 export maps ({len(api_map)} exports). Emulating...")
    try:
        mu.emu_start(ep, 0, timeout=int(max_time_sec * 1_000_000))
    except Exception as e:
        print(f"[*] Exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")

    print(f"[*] Done in {time.time()-t0:.2f}s | OEP={hex(oep_found[0]) if oep_found[0] else None}")
    text_nz = sum(1 for b in bytes(mu.mem_read(text_start, 0x10000)) if b != 0)
    print(f'[*] .text first 64KB non-zero: {text_nz}/65536')
    if oep_found[0] or text_nz > 1000:
        img = bytearray(mu.mem_read(ib, size_img))
        e_lfanew = struct.unpack_from("<I", img, 0x3C)[0]
        if oep_found[0]:
            struct.pack_into("<I", img, e_lfanew + 0x28, oep_found[0] - ib)
        num_sec = struct.unpack_from("<H", img, e_lfanew + 6)[0]
        opt_sz = struct.unpack_from("<H", img, e_lfanew + 20)[0]
        sec_off = e_lfanew + 24 + opt_sz
        for i in range(num_sec):
            off = sec_off + i * 40
            vsize, vaddr = struct.unpack_from("<II", img, off + 8)
            struct.pack_into("<II", img, off + 16, align_up(vsize, 0x1000), vaddr)
        with open(out_path, "wb") as f:
            f.write(img)
        print(f"[+] Saved full-IAT unpacked PE to {out_path}")

        # Save stub VA -> dll!func map for IDA / offline tracing
        with open(out_path + ".stubs.txt", "w", encoding="utf-8") as f:
            for va, (d, fn, _, _) in sorted(api_map.items()):
                f.write(f"0x{va:08X}\t{d}!{fn}\n")


if __name__ == "__main__":
    unpack_vmp_full(
        sys.argv[1] if len(sys.argv) > 1 else r"T:\病毒分析\sample1\scs.dll",
        sys.argv[2] if len(sys.argv) > 2 else r"T:\病毒分析\sample1\unpacked\scs_full_oep.dll",
        float(sys.argv[3]) if len(sys.argv) > 3 else 120.0,
    )
