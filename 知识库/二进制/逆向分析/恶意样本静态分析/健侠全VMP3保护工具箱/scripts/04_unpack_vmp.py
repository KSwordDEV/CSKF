# -*- coding: utf-8 -*-
"""
04_unpack_vmp.py - High-speed offline static Unicorn unpacker for x86 VMProtect 3.x PEs.
Runs 100% isolated in Unicorn CPU memory with synthetic TEB/PEB/LDR and stubbed
ntdll/kernel32/Win32 APIs (zero host execution, zero real OS APIs).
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
    UC_X86_REG_EIP, UC_X86_REG_EFLAGS,
    UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_ES, UC_X86_REG_FS, UC_X86_REG_GS, UC_X86_REG_SS,
    UC_X86_REG_GDTR, UC_X86_INS_SYSENTER, UC_X86_INS_CPUID, UC_X86_INS_RDTSC,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def align_up(v, a=0x1000):
    return (v + a - 1) & ~(a - 1)


def make_gdt_entry(base, limit, access, flags):
    """Build 8-byte x86 GDT descriptor."""
    e = (limit & 0xFFFF)
    e |= (base & 0xFFFFFF) << 16
    e |= (access & 0xFF) << 40
    e |= ((limit >> 16) & 0xF) << 48
    e |= (flags & 0xF) << 52
    e |= ((base >> 24) & 0xFF) << 56
    return struct.pack("<Q", e)


def build_fake_dll(name: str, base: int, exports: list, wow64_stub: int = 0):
    """
    Build a minimal valid 32-bit PE DLL image with an Export Directory.
    exports: list of (func_name, ssn_or_none, nargs)
    Returns (image_bytes, stub_addr_to_info_dict)
    """
    img = bytearray(0x20000)
    # DOS header
    img[0:2] = b"MZ"
    struct.pack_into("<I", img, 0x3C, 0x80)
    # PE header at 0x80
    pe_off = 0x80
    img[pe_off:pe_off + 4] = b"PE\x00\x00"
    struct.pack_into("<HHIIIHH", img, pe_off + 4,
                     0x014C, 1, 0x60000000, 0, 0, 0xE0, 0x2102)
    opt = pe_off + 24
    struct.pack_into("<H", img, opt, 0x10B)  # PE32
    struct.pack_into("<I", img, opt + 0x1C, base)  # ImageBase
    struct.pack_into("<I", img, opt + 0x20, 0x1000)  # SectionAlignment
    struct.pack_into("<I", img, opt + 0x24, 0x1000)  # FileAlignment
    struct.pack_into("<I", img, opt + 0x38, 0x20000)  # SizeOfImage
    struct.pack_into("<I", img, opt + 0x3C, 0x1000)  # SizeOfHeaders
    struct.pack_into("<I", img, opt + 0x5C, 16)  # NumberOfRvaAndSizes

    # Export directory at RVA 0x2000
    exp_rva = 0x2000
    struct.pack_into("<II", img, opt + 0x60, exp_rva, 0x8000)

    # One section .text at RVA 0x1000 size 0x1F000
    sec = opt + 0xE0
    img[sec:sec + 8] = b".text\x00\x00\x00"
    struct.pack_into("<IIII", img, sec + 8, 0x1F000, 0x1000, 0x1F000, 0x1000)
    struct.pack_into("<I", img, sec + 36, 0x60000020)

    # Sort exports by name (required for binary search in EAT!)
    exports_sorted = sorted(exports, key=lambda x: x[0].encode("ascii"))
    n = len(exports_sorted)

    # Layout inside 0x2000..0x9FFF:
    # 0x2000: IMAGE_EXPORT_DIRECTORY (40 bytes)
    # 0x2040: DLL name
    # 0x2100: AddressOfFunctions (n * 4)
    # 0x2800: AddressOfNames (n * 4)
    # 0x3000: AddressOfNameOrdinals (n * 2)
    # 0x3800: Name strings
    # 0x10000: Function stubs (each 0x10 bytes)
    dll_name_rva = 0x2040
    img[dll_name_rva:dll_name_rva + len(name) + 1] = name.encode("ascii") + b"\x00"

    aof_rva = 0x2100
    aon_rva = 0x2800
    aoo_rva = 0x3000
    str_cur = 0x3800
    stub_rva_base = 0x10000

    struct.pack_into("<IIHHIIIIIII", img, exp_rva,
                     0, 0, 0, 0,
                     dll_name_rva, 1, n, n,
                     aof_rva, aon_rva, aoo_rva)

    stub_map = {}
    for idx, (fname, ssn, nargs) in enumerate(exports_sorted):
        stub_rva = stub_rva_base + idx * 0x10
        stub_va = base + stub_rva
        struct.pack_into("<I", img, aof_rva + idx * 4, stub_rva)
        struct.pack_into("<I", img, aon_rva + idx * 4, str_cur)
        struct.pack_into("<H", img, aoo_rva + idx * 2, idx)
        fb = fname.encode("ascii") + b"\x00"
        img[str_cur:str_cur + len(fb)] = fb
        str_cur += len(fb)

        if ssn is not None and wow64_stub:
            # Standard Win32/WOW64 Nt* stub:
            # mov eax, ssn (b8 xx xx xx xx)
            # mov edx, wow64_stub (ba xx xx xx xx)
            # call edx (ff d2)
            # ret nargs*4 (c2 xx xx) or ret (c3)
            stub_code = struct.pack("<BI", 0xB8, ssn) + struct.pack("<BI", 0xBA, wow64_stub) + b"\xFF\xD2"
            if nargs:
                stub_code += struct.pack("<BH", 0xC2, nargs * 4)
            else:
                stub_code += b"\xC3"
            img[stub_rva:stub_rva + len(stub_code)] = stub_code
        else:
            img[stub_rva:stub_rva + 2] = b"\x90\xC3"

        stub_map[stub_va] = (name, fname, ssn, nargs)

    return bytes(img), stub_map


def unpack_vmp(sample_path: str, out_path: str, is_dll: bool = True, max_time_sec: float = 60.0):
    t0 = time.time()
    print("=" * 80)
    print(f"[*] Unpacking VMP sample: {sample_path} (is_dll={is_dll})")
    pe = pefile.PE(sample_path, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    size_img = align_up(pe.OPTIONAL_HEADER.SizeOfImage, 0x1000)
    ep = ib + pe.OPTIONAL_HEADER.AddressOfEntryPoint

    # Locate .text bounds
    text_sec = pe.sections[0]
    text_start = ib + text_sec.VirtualAddress
    text_end = text_start + align_up(text_sec.Misc_VirtualSize, 0x1000)
    print(f"    ImageBase=0x{ib:08X} SizeOfImage=0x{size_img:08X} EP=0x{ep:08X}")
    print(f"    .text range: 0x{text_start:08X} - 0x{text_end:08X}")

    mu = Uc(UC_ARCH_X86, UC_MODE_32)

    # Map PE image
    mu.mem_map(ib, size_img, UC_PROT_ALL)
    raw = open(sample_path, "rb").read()
    mu.mem_write(ib, raw[:pe.OPTIONAL_HEADER.SizeOfHeaders])
    for s in pe.sections:
        data = s.get_data()
        if data:
            mu.mem_write(ib + s.VirtualAddress, data)

    # Stack
    stack_base = 0x00100000
    stack_size = 0x00200000
    mu.mem_map(stack_base, stack_size, UC_PROT_ALL)
    esp_init = stack_base + stack_size - 0x2000

    # GDT + TEB + PEB + LDR at 0x00010000 .. 0x00060000
    sys_base = 0x00010000
    mu.mem_map(sys_base, 0x50000, UC_PROT_ALL)
    gdt_addr = 0x00010000
    teb_addr = 0x00020000
    peb_addr = 0x00022000
    ldr_addr = 0x00024000
    wow64_stub = 0x00030000
    ret_sentinel = 0x00031000

    mu.mem_write(wow64_stub, b"\x90\xC3")
    mu.mem_write(ret_sentinel, b"\x90\xC3")

    # Setup GDT: 0=null, 1=code(0x08), 2=data(0x10), 3=fs/TEB(0x18)
    gdt = (
        make_gdt_entry(0, 0, 0, 0)
        + make_gdt_entry(0, 0xFFFFF, 0x9A, 0xC)   # CS = 0x08 (flat 4GB code)
        + make_gdt_entry(0, 0xFFFFF, 0x92, 0xC)   # DS/ES/SS = 0x10 (flat 4GB data)
        + make_gdt_entry(teb_addr, 0xFFF, 0x92, 0x4)  # FS = 0x18 (TEB)
    )
    mu.mem_write(gdt_addr, gdt)
    mu.reg_write(UC_X86_REG_GDTR, (0, gdt_addr, len(gdt) - 1, 0))
    mu.reg_write(UC_X86_REG_CS, 0x08)
    mu.reg_write(UC_X86_REG_DS, 0x10)
    mu.reg_write(UC_X86_REG_ES, 0x10)
    mu.reg_write(UC_X86_REG_SS, 0x10)
    mu.reg_write(UC_X86_REG_FS, 0x18)
    mu.reg_write(UC_X86_REG_GS, 0x10)

    # Populate TEB
    struct.pack_into("<I", bytearray(4), 0, 0xFFFFFFFF)
    mu.mem_write(teb_addr + 0x00, struct.pack("<I", 0xFFFFFFFF))  # SEH
    mu.mem_write(teb_addr + 0x04, struct.pack("<I", stack_base + stack_size))  # StackBase
    mu.mem_write(teb_addr + 0x08, struct.pack("<I", stack_base))  # StackLimit
    mu.mem_write(teb_addr + 0x18, struct.pack("<I", teb_addr))  # Self
    mu.mem_write(teb_addr + 0x20, struct.pack("<I", 0x1234))  # PID
    mu.mem_write(teb_addr + 0x24, struct.pack("<I", 0x5678))  # TID
    mu.mem_write(teb_addr + 0x30, struct.pack("<I", peb_addr))  # PEB
    mu.mem_write(teb_addr + 0xC0, struct.pack("<I", wow64_stub))  # WOW64 transition

    # Populate PEB
    mu.mem_write(peb_addr + 0x02, b"\x00")  # BeingDebugged = 0
    mu.mem_write(peb_addr + 0x08, struct.pack("<I", ib))  # ImageBaseAddress
    mu.mem_write(peb_addr + 0x0C, struct.pack("<I", ldr_addr))  # Ldr
    mu.mem_write(peb_addr + 0x18, struct.pack("<I", 0x30000000))  # ProcessHeap
    mu.mem_write(peb_addr + 0x64, struct.pack("<I", 4))  # NumberOfProcessors
    mu.mem_write(peb_addr + 0x68, struct.pack("<I", 0))  # NtGlobalFlag = 0
    mu.mem_write(peb_addr + 0xA4, struct.pack("<I", 10))  # OSMajorVersion
    mu.mem_write(peb_addr + 0xA8, struct.pack("<I", 0))   # OSMinorVersion

    # Build fake ntdll.dll & kernel32.dll & user32.dll
    ntdll_base = 0x77000000
    k32_base = 0x76000000
    u32_base = 0x75000000
    other_stub_base = 0x74000000

    nt_exports = [
        ("NtAllocateVirtualMemory", 0x18, 6),
        ("ZwAllocateVirtualMemory", 0x18, 6),
        ("NtProtectVirtualMemory", 0x50, 5),
        ("ZwProtectVirtualMemory", 0x50, 5),
        ("NtFreeVirtualMemory", 0x1E, 4),
        ("ZwFreeVirtualMemory", 0x1E, 4),
        ("NtQueryVirtualMemory", 0x23, 6),
        ("ZwQueryVirtualMemory", 0x23, 6),
        ("NtQueryInformationProcess", 0x19, 5),
        ("ZwQueryInformationProcess", 0x19, 5),
        ("NtQuerySystemInformation", 0x36, 4),
        ("ZwQuerySystemInformation", 0x36, 4),
        ("NtSetInformationThread", 0x0D, 4),
        ("ZwSetInformationThread", 0x0D, 4),
        ("NtClose", 0x0F, 1),
        ("ZwClose", 0x0F, 1),
        ("NtCreateSection", 0x4A, 7),
        ("NtMapViewOfSection", 0x28, 10),
        ("NtUnmapViewOfSection", 0x2A, 2),
        ("NtOpenFile", 0x33, 6),
        ("NtQuerySection", 0x51, 5),
        ("NtDelayExecution", 0x34, 2),
        ("RtlAllocateHeap", None, 3),
        ("RtlFreeHeap", None, 3),
        ("RtlAddVectoredExceptionHandler", None, 2),
        ("RtlRemoveVectoredExceptionHandler", None, 1),
        ("LdrLoadDll", None, 4),
        ("LdrGetProcedureAddress", None, 4),
        ("RtlInitUnicodeString", None, 2),
        ("RtlGetVersion", None, 1),
    ]
    k32_exports = [
        ("LoadLibraryA", None, 1),
        ("LoadLibraryW", None, 1),
        ("LoadLibraryExA", None, 3),
        ("LoadLibraryExW", None, 3),
        ("FreeLibrary", None, 1),
        ("GetModuleHandleA", None, 1),
        ("GetModuleHandleW", None, 1),
        ("GetProcAddress", None, 2),
        ("VirtualAlloc", None, 4),
        ("VirtualFree", None, 3),
        ("VirtualProtect", None, 4),
        ("VirtualQuery", None, 3),
        ("LocalAlloc", None, 2),
        ("LocalFree", None, 1),
        ("HeapAlloc", None, 3),
        ("HeapFree", None, 3),
        ("GetProcessHeap", None, 0),
        ("GetModuleFileNameA", None, 3),
        ("GetModuleFileNameW", None, 3),
        ("GetVersion", None, 0),
        ("GetVersionExA", None, 1),
        ("GetVersionExW", None, 1),
        ("GetProcessAffinityMask", None, 3),
        ("SetProcessAffinityMask", None, 2),
        ("SetThreadAffinityMask", None, 2),
        ("GetCurrentProcess", None, 0),
        ("GetCurrentThread", None, 0),
        ("GetCurrentProcessId", None, 0),
        ("GetCurrentThreadId", None, 0),
        ("GetSystemInfo", None, 1),
        ("GetTickCount", None, 0),
        ("QueryPerformanceCounter", None, 1),
        ("Sleep", None, 1),
        ("ExitProcess", None, 1),
        ("IsDebuggerPresent", None, 0),
        ("CheckRemoteDebuggerPresent", None, 2),
        ("GetSystemTimeAsFileTime", None, 1),
        ("InitializeCriticalSection", None, 1),
        ("EnterCriticalSection", None, 1),
        ("LeaveCriticalSection", None, 1),
        ("DeleteCriticalSection", None, 1),
        ("TlsAlloc", None, 0),
        ("TlsGetValue", None, 1),
        ("TlsSetValue", None, 2),
        ("TlsFree", None, 1),
        ("GetLastError", None, 0),
        ("SetLastError", None, 1),
        ("IsProcessorFeaturePresent", None, 1),
        ("GetSystemDirectoryW", None, 2),
        ("GetSystemDirectoryA", None, 2),
        ("CreateFileW", None, 7),
        ("CreateFileA", None, 7),
        ("ReadFile", None, 5),
        ("GetFileSize", None, 2),
        ("CloseHandle", None, 1),
        ("MultiByteToWideChar", None, 6),
        ("WideCharToMultiByte", None, 8),
        ("GetCommandLineA", None, 0),
        ("GetCommandLineW", None, 0),
        ("GetStartupInfoA", None, 1),
        ("GetStartupInfoW", None, 1),
        ("GetACP", None, 0),
        ("GetCPInfo", None, 2),
        ("GetEnvironmentStringsW", None, 0),
        ("FreeEnvironmentStringsW", None, 1),
    ]
    u32_exports = [
        ("GetProcessWindowStation", None, 0),
        ("GetUserObjectInformationW", None, 5),
        ("GetUserObjectInformationA", None, 5),
        ("MessageBoxA", None, 4),
        ("MessageBoxW", None, 4),
    ]

    nt_img, nt_map = build_fake_dll("ntdll.dll", ntdll_base, nt_exports, wow64_stub=wow64_stub)
    k32_img, k32_map = build_fake_dll("kernel32.dll", k32_base, k32_exports)
    u32_img, u32_map = build_fake_dll("user32.dll", u32_base, u32_exports)

    mu.mem_map(ntdll_base, len(nt_img), UC_PROT_ALL)
    mu.mem_write(ntdll_base, nt_img)
    mu.mem_map(k32_base, len(k32_img), UC_PROT_ALL)
    mu.mem_write(k32_base, k32_img)
    mu.mem_map(u32_base, len(u32_img), UC_PROT_ALL)
    mu.mem_write(u32_base, u32_img)
    mu.mem_map(other_stub_base, 0x100000, UC_PROT_ALL)

    # Setup PEB_LDR_DATA circular doubly-linked lists for: [sample, ntdll.dll, kernel32.dll, user32.dll]
    # LDR_DATA_TABLE_ENTRY layout (x86):
    # +0x00 InLoadOrderLinks (Flink, Blink)
    # +0x08 InMemoryOrderLinks (Flink, Blink)
    # +0x10 InInitializationOrderLinks (Flink, Blink)
    # +0x18 DllBase
    # +0x1C EntryPoint
    # +0x20 SizeOfImage
    # +0x24 FullDllName (UNICODE_STRING: Len, MaxLen, Buffer)
    # +0x2C BaseDllName (UNICODE_STRING: Len, MaxLen, Buffer)
    modules_ldr = [
        (os.path.basename(sample_path), f"C:\\{os.path.basename(sample_path)}", ib, size_img, ep),
        ("ntdll.dll", "C:\\Windows\\SysWOW64\\ntdll.dll", ntdll_base, len(nt_img), ntdll_base + 0x1000),
        ("kernel32.dll", "C:\\Windows\\SysWOW64\\kernel32.dll", k32_base, len(k32_img), k32_base + 0x1000),
        ("user32.dll", "C:\\Windows\\SysWOW64\\user32.dll", u32_base, len(u32_img), u32_base + 0x1000),
    ]
    entry_addrs = [ldr_addr + 0x100 + i * 0x100 for i in range(len(modules_ldr))]
    str_addr = ldr_addr + 0x1000

    def write_ustr(addr, s):
        nonlocal str_addr
        enc = s.encode("utf-16le")
        mu.mem_write(str_addr, enc + b"\x00\x00")
        mu.mem_write(addr, struct.pack("<HHI", len(enc), len(enc) + 2, str_addr))
        str_addr += len(enc) + 4

    for i, (bname, fname, mbase, msize, mep) in enumerate(modules_ldr):
        ea = entry_addrs[i]
        mu.mem_write(ea + 0x18, struct.pack("<III", mbase, mep, msize))
        write_ustr(ea + 0x24, fname)
        write_ustr(ea + 0x2C, bname)

    def link_list(head_addr, offsets_and_addrs):
        # Circular doubly linked list: head <-> n0 <-> n1 ... <-> head
        nodes = [head_addr] + offsets_and_addrs
        for i, cur in enumerate(nodes):
            nxt = nodes[(i + 1) % len(nodes)]
            prv = nodes[(i - 1) % len(nodes)]
            mu.mem_write(cur, struct.pack("<II", nxt, prv))

    link_list(ldr_addr + 0x0C, [a + 0x00 for a in entry_addrs])
    link_list(ldr_addr + 0x14, [a + 0x08 for a in entry_addrs])
    link_list(ldr_addr + 0x1C, [a + 0x10 for a in entry_addrs[1:]])

    # Build unified API dispatch map & patch sample IAT
    api_map = {}
    name_to_va = {}
    for m in (nt_map, k32_map, u32_map):
        for va, info in m.items():
            api_map[va] = info
            name_to_va[(info[0].lower(), info[1])] = va

    dll_handles = {
        "ntdll.dll": ntdll_base,
        "ntdll": ntdll_base,
        "kernel32.dll": k32_base,
        "kernel32": k32_base,
        "user32.dll": u32_base,
        "user32": u32_base,
    }
    next_dll_handle = [0x60000000]
    next_other_stub = [other_stub_base]
    dynamic_exports = {}  # (dll_handle, func_name) -> stub_va
    handle_to_dll = {ntdll_base: "ntdll.dll", k32_base: "kernel32.dll", u32_base: "user32.dll"}

    def get_or_create_stub(dll_name: str, func_name: str):
        key = (dll_name.lower(), func_name)
        if key in name_to_va:
            return name_to_va[key]
        va = next_other_stub[0]
        next_other_stub[0] += 0x10
        mu.mem_write(va, b"\x90\xC3")
        api_map[va] = (dll_name, func_name, None, 0)
        name_to_va[key] = va
        return va

    # Patch PE IAT
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("latin1", errors="replace")
            for imp in entry.imports:
                fname = imp.name.decode("latin1", errors="replace") if imp.name else f"ord_{imp.ordinal}"
                va = get_or_create_stub(dll, fname)
                mu.mem_write(imp.address, struct.pack("<I", va))

    # Heap for VirtualAlloc / LocalAlloc / HeapAlloc
    heap_base = 0x30000000
    heap_size = 0x20000000  # 512 MB
    mu.mem_map(heap_base, heap_size, UC_PROT_ALL)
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

    resolved_apis = []  # (dll, func, va)
    api_call_count = [0]
    oep_found = [None]
    tls_slots = {}
    next_tls = [1]

    def handle_syscall(uc, ssn, args_ptr):
        args = struct.unpack("<10I", uc.mem_read(args_ptr, 40))
        if ssn == 0x50:  # NtProtectVirtualMemory(Proc, *Base, *Size, NewProt, *OldProt)
            if args[4]:
                uc.mem_write(args[4], struct.pack("<I", 0x40))
            return 0
        elif ssn == 0x18:  # NtAllocateVirtualMemory(Proc, *Base, ZeroBits, *Size, Type, Prot)
            base_req = struct.unpack("<I", uc.mem_read(args[1], 4))[0] if args[1] else 0
            sz_req = struct.unpack("<I", uc.mem_read(args[3], 4))[0] if args[3] else 0x1000
            addr = alloc_mem(sz_req, base_req)
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", addr))
            if args[3]:
                uc.mem_write(args[3], struct.pack("<I", align_up(sz_req)))
            return 0
        elif ssn == 0x1E:  # NtFreeVirtualMemory
            return 0
        elif ssn == 0x23:  # NtQueryVirtualMemory(Proc, Base, InfoClass, Buf, Len, *RetLen)
            if args[2] == 0 and args[3] and args[4] >= 28:
                base_q = args[1] & ~0xFFF
                # MEMORY_BASIC_INFORMATION (28 bytes)
                mbi = struct.pack("<IIIIIII", base_q, ib if ib <= base_q < ib + size_img else base_q,
                                  0x40, 0x10000, 0x1000, 0x40, 0x1000000)
                uc.mem_write(args[3], mbi)
                if args[5]:
                    uc.mem_write(args[5], struct.pack("<I", 28))
            return 0
        elif ssn == 0x19:  # NtQueryInformationProcess(Proc, Class, Buf, Len, *RetLen)
            cls = args[1]
            print(f"    [SYSCALL] NtQueryInformationProcess(class=0x{cls:X}, buf=0x{args[2]:X}, len={args[3]})")
            if cls == 0x1E:  # ProcessDebugObjectHandle -> STATUS_PORT_NOT_SET
                if args[2] and args[3] >= 4:
                    uc.mem_write(args[2], struct.pack("<I", 0))
                return 0xC0000353
            elif cls == 0x1F:  # ProcessDebugFlags -> 1 means NO debugger!
                if args[2] and args[3] >= 4:
                    uc.mem_write(args[2], struct.pack("<I", 1))
                if args[4]:
                    uc.mem_write(args[4], struct.pack("<I", 4))
                return 0
            elif cls == 0x07:  # ProcessDebugPort -> 0 means NO debugger
                if args[2] and args[3] >= 4:
                    uc.mem_write(args[2], struct.pack("<I", 0))
                if args[4]:
                    uc.mem_write(args[4], struct.pack("<I", 4))
                return 0
            else:
                if args[2] and args[3]:
                    uc.mem_write(args[2], b"\x00" * min(args[3], 256))
                if args[4]:
                    uc.mem_write(args[4], struct.pack("<I", args[3]))
                return 0
        elif ssn == 0x36:  # NtQuerySystemInformation(Class, Buf, Len, *RetLen)
            cls = args[0]
            print(f"    [SYSCALL] NtQuerySystemInformation(class=0x{cls:X}, buf=0x{args[1]:X}, len={args[2]})")
            if cls == 0x23 and args[1] and args[2] >= 2:  # SystemKernelDebuggerInformation
                uc.mem_write(args[1], b"\x00\x01")  # Enabled=0, NotPresent=1
            elif args[1] and args[2]:
                uc.mem_write(args[1], b"\x00" * min(args[2], 256))
            if args[3]:
                uc.mem_write(args[3], struct.pack("<I", args[2]))
            return 0
        elif ssn in (0x0D, 0x0F, 0x34, 0x2A):  # SetInfoThread, Close, DelayExecution, UnmapViewOfSection
            return 0
        elif ssn == 0x33:  # NtOpenFile(FileHandle*, ...)
            if args[0]:
                uc.mem_write(args[0], struct.pack("<I", 0x1001))
            print("    [SYSCALL] NtOpenFile -> handle=0x1001")
            return 0
        elif ssn == 0x4A:  # NtCreateSection(SectionHandle*, ...)
            if args[0]:
                uc.mem_write(args[0], struct.pack("<I", 0x2001))
            print("    [SYSCALL] NtCreateSection -> handle=0x2001")
            return 0
        elif ssn == 0x28:  # NtMapViewOfSection(Sec, Proc, *Base, ZeroBits, Commit, Offset, *ViewSize, ...)
            mapped = alloc_mem(len(raw))
            uc.mem_write(mapped, raw)
            if args[2]:
                uc.mem_write(args[2], struct.pack("<I", mapped))
            if args[6]:
                uc.mem_write(args[6], struct.pack("<I", len(raw)))
            print(f"    [SYSCALL] NtMapViewOfSection -> base=0x{mapped:08X}, size=0x{len(raw):X}")
            return 0
        elif ssn == 0x51:  # NtQuerySection
            return 0
        else:
            print(f"    [SYSCALL] unhandled ssn=0x{ssn:X}")
            return 0

    def hook_wow64(uc, address, size, user_data):
        if address == wow64_stub:
            ssn = uc.reg_read(UC_X86_REG_EAX)
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret_to_stub = struct.unpack("<I", uc.mem_read(esp, 4))[0]
            # Caller args are at esp + 8 (ret_to_stub, ret_to_caller, arg0...)
            res = handle_syscall(uc, ssn, esp + 8)
            uc.reg_write(UC_X86_REG_EAX, res)
            uc.reg_write(UC_X86_REG_ESP, esp + 4)
            uc.reg_write(UC_X86_REG_EIP, ret_to_stub)
            return
        if address == ret_sentinel:
            print("[+] Returned to sentinel (DllMain finished)!")
            uc.emu_stop()
            return

    def hook_api(uc, address, size, user_data):
        if address not in api_map:
            return
        dll, fname, ssn, nargs = api_map[address]
        if ssn is not None:
            # Let the Nt* stub execute mov eax, ssn; mov edx, wow64_stub; call edx
            return
        api_call_count[0] += 1
        esp = uc.reg_read(UC_X86_REG_ESP)
        if api_call_count[0] <= 30:
            print(f"  [TRACE #{api_call_count[0]}] {dll}!{fname}")
        ret_addr = struct.unpack("<I", uc.mem_read(esp, 4))[0]
        args = struct.unpack("<8I", uc.mem_read(esp + 4, 32))
        ret_val = 0

        if fname in ("LoadLibraryA", "GetModuleHandleA"):
            nargs = 1
            s = read_cstr(uc, args[0]).lower() if args[0] else ""
            if not s:
                ret_val = ib
            else:
                if not s.endswith(".dll") and not s.endswith(".drv") and not s.endswith(".exe"):
                    s_dll = s + ".dll"
                else:
                    s_dll = s
                if s_dll in dll_handles:
                    ret_val = dll_handles[s_dll]
                else:
                    h = next_dll_handle[0]
                    next_dll_handle[0] += 0x10000
                    dll_handles[s_dll] = h
                    handle_to_dll[h] = s_dll
                    ret_val = h
            if api_call_count[0] <= 60:
                print(f"  [API #{api_call_count[0]}] {fname}('{s}') -> 0x{ret_val:08X} (ret=0x{ret_addr:08X})")
        elif fname in ("LoadLibraryW", "GetModuleHandleW"):
            nargs = 1
            s = read_wstr(uc, args[0]).lower() if args[0] else ""
            if not s:
                ret_val = ib
            else:
                s_dll = s if "." in s else s + ".dll"
                if s_dll in dll_handles:
                    ret_val = dll_handles[s_dll]
                else:
                    h = next_dll_handle[0]
                    next_dll_handle[0] += 0x10000
                    dll_handles[s_dll] = h
                    handle_to_dll[h] = s_dll
                    ret_val = h
        elif fname in ("LoadLibraryExA", "LoadLibraryExW"):
            nargs = 3
            s = (read_cstr if fname.endswith("A") else read_wstr)(uc, args[0]).lower()
            s_dll = s if "." in s else s + ".dll"
            if s_dll in dll_handles:
                ret_val = dll_handles[s_dll]
            else:
                h = next_dll_handle[0]
                next_dll_handle[0] += 0x10000
                dll_handles[s_dll] = h
                handle_to_dll[h] = s_dll
                ret_val = h
        elif fname == "GetProcAddress":
            nargs = 2
            dname = handle_to_dll.get(args[0], f"dll_{args[0]:x}")
            if args[1] < 0x10000:
                pname = f"ord_{args[1]}"
            else:
                pname = read_cstr(uc, args[1])
            ret_val = get_or_create_stub(dname, pname)
            resolved_apis.append((dname, pname, ret_val))
            if len(resolved_apis) <= 40:
                print(f"  [API #{api_call_count[0]}] GetProcAddress({dname}, {pname}) -> 0x{ret_val:08X}")
        elif fname == "VirtualAlloc":
            nargs = 4
            ret_val = alloc_mem(args[1], args[0])
        elif fname == "VirtualFree":
            nargs = 3
            ret_val = 1
        elif fname == "VirtualProtect":
            nargs = 4
            if args[3]:
                uc.mem_write(args[3], struct.pack("<I", 0x40))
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
        elif fname in ("HeapAlloc", "RtlAllocateHeap"):
            nargs = 3
            ret_val = alloc_mem(args[2])
        elif fname in ("HeapFree", "RtlFreeHeap"):
            nargs = 3
            ret_val = 1
        elif fname == "GetProcessHeap":
            nargs = 0
            ret_val = 0x30000000
        elif fname == "GetModuleFileNameW":
            nargs = 3
            p = f"C:\\{os.path.basename(sample_path)}"
            enc = p.encode("utf-16le") + b"\x00\x00"
            uc.mem_write(args[1], enc)
            ret_val = len(p)
        elif fname == "GetModuleFileNameA":
            nargs = 3
            p = f"C:\\{os.path.basename(sample_path)}"
            uc.mem_write(args[1], p.encode("latin1", errors="replace") + b"\x00")
            ret_val = len(p)
        elif fname == "GetProcessAffinityMask":
            nargs = 3
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 1))
            if args[2]:
                uc.mem_write(args[2], struct.pack("<I", 1))
            ret_val = 1
        elif fname in ("SetProcessAffinityMask", "SetThreadAffinityMask"):
            nargs = 2
            ret_val = 1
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
        elif fname in ("GetVersionExA", "GetVersionExW"):
            nargs = 1
            ret_val = 1
        elif fname in ("Sleep", "FreeLibrary", "CloseHandle", "SetLastError", "DeleteCriticalSection",
                       "InitializeCriticalSection", "EnterCriticalSection", "LeaveCriticalSection"):
            nargs = 1
            ret_val = 1
        elif fname in ("GetCurrentProcess", "GetCurrentThread"):
            nargs = 0
            ret_val = 0xFFFFFFFF
        elif fname in ("GetCurrentProcessId", "GetCurrentThreadId"):
            nargs = 0
            ret_val = 0x1234
        elif fname == "GetTickCount":
            nargs = 0
            ret_val = 0x100000
        elif fname == "QueryPerformanceCounter":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], struct.pack("<Q", 0x1000000))
            ret_val = 1
        elif fname == "GetSystemInfo":
            nargs = 1
            if args[0]:
                uc.mem_write(args[0], b"\x00" * 36)
                uc.mem_write(args[0] + 4, struct.pack("<I", 0x1000))  # dwPageSize
                uc.mem_write(args[0] + 20, struct.pack("<I", 4))  # dwNumberOfProcessors
            ret_val = 0
        elif fname == "IsDebuggerPresent":
            nargs = 0
            ret_val = 0
        elif fname == "CheckRemoteDebuggerPresent":
            nargs = 2
            if args[1]:
                uc.mem_write(args[1], struct.pack("<I", 0))
            ret_val = 1
            print(f"  [API #{api_call_count[0]}] CheckRemoteDebuggerPresent -> 0 (clean)")
        elif fname == "MessageBoxW":
            nargs = 4
            txt = read_wstr(uc, args[1])
            cap = read_wstr(uc, args[2])
            print(f"  [API #{api_call_count[0]}] MessageBoxW(cap='{cap}', text='{txt}')")
            ret_val = 1
        elif fname == "MessageBoxA":
            nargs = 4
            txt = read_cstr(uc, args[1])
            cap = read_cstr(uc, args[2])
            print(f"  [API #{api_call_count[0]}] MessageBoxA(cap='{cap}', text='{txt}')")
            ret_val = 1
        elif fname == "TlsAlloc":
            nargs = 0
            ret_val = next_tls[0]
            tls_slots[ret_val] = 0
            next_tls[0] += 1
        elif fname == "TlsGetValue":
            nargs = 1
            ret_val = tls_slots.get(args[0], 0)
        elif fname == "TlsSetValue":
            nargs = 2
            tls_slots[args[0]] = args[1]
            ret_val = 1
        elif fname == "ExitProcess":
            print(f"[!] ExitProcess({args[0]}) called from 0x{ret_addr:08X}!")
            uc.emu_stop()
            return
        else:
            print(f"  [API #{api_call_count[0]}] (unhandled) {dll}!{fname} nargs={nargs} args={[hex(a) for a in args[:4]]} ret=0x{ret_addr:08X}")
            ret_val = 0

        uc.reg_write(UC_X86_REG_EAX, ret_val)
        uc.reg_write(UC_X86_REG_ESP, esp + 4 + nargs * 4)
        uc.reg_write(UC_X86_REG_EIP, ret_addr)

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    def hook_text_oep(uc, address, size, user_data):
        code = bytes(uc.mem_read(address, 48))
        print(f"\n[+] HIT .text OEP at 0x{address:08X} (RVA 0x{address - ib:08X}) in {time.time() - t0:.2f}s! (APIs={api_call_count[0]}, resolved={len(resolved_apis)})")
        for i, ins in enumerate(md.disasm(code, address)):
            if i >= 12:
                break
            print(f"    0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")
        oep_found[0] = address
        uc.emu_stop()

    def hook_unmapped(uc, access, address, size, value, user_data):
        eip = uc.reg_read(UC_X86_REG_EIP)
        print(f"[!] Unmapped mem access at 0x{address:08X} (size={size}, access={access}) from EIP=0x{eip:08X}")
        return False

    def hook_intr(uc, intno, user_data):
        eip = uc.reg_read(UC_X86_REG_EIP)
        if intno == 0x2E:
            ssn = uc.reg_read(UC_X86_REG_EAX)
            edx = uc.reg_read(UC_X86_REG_EDX)
            res = handle_syscall(uc, ssn, edx)
            uc.reg_write(UC_X86_REG_EAX, res)
            return
        print(f"[!] Interrupt 0x{intno:X} at EIP=0x{eip:08X}")
        uc.emu_stop()

    def hook_cpuid(uc, user_data):
        eax = uc.reg_read(UC_X86_REG_EAX)
        if eax == 0:
            uc.reg_write(UC_X86_REG_EAX, 1)
            uc.reg_write(UC_X86_REG_EBX, 0x756E6547)  # Genu
            uc.reg_write(UC_X86_REG_EDX, 0x49656E69)  # ineI
            uc.reg_write(UC_X86_REG_ECX, 0x6C65746E)  # ntel
        else:
            uc.reg_write(UC_X86_REG_EAX, 0x000906EA)
            uc.reg_write(UC_X86_REG_EBX, 0x00100800)
            uc.reg_write(UC_X86_REG_ECX, 0x7FFAFBFF & ~(1 << 31))
            uc.reg_write(UC_X86_REG_EDX, 0xBFEBFBFF)

    def hook_rdtsc(uc, user_data):
        uc.reg_write(UC_X86_REG_EAX, 0x12345678)
        uc.reg_write(UC_X86_REG_EDX, 0x00000001)

    # Install targeted hooks ONLY (zero overhead inside .vmp1!)
    mu.hook_add(UC_HOOK_CODE, hook_wow64, begin=wow64_stub, end=ret_sentinel + 0x10)
    mu.hook_add(UC_HOOK_CODE, hook_api, begin=other_stub_base, end=ntdll_base + 0x20000)
    mu.hook_add(UC_HOOK_CODE, hook_text_oep, begin=text_start, end=text_end)
    mu.hook_add(UC_HOOK_MEM_UNMAPPED, hook_unmapped)
    mu.hook_add(UC_HOOK_INTR, hook_intr)
    mu.hook_add(UC_HOOK_INSN, hook_cpuid, None, 1, 0, UC_X86_INS_CPUID)
    # rdtsc native

    # Setup initial stack frame
    if is_dll:
        # DllMain(hinstDLL, DLL_PROCESS_ATTACH=1, lpvReserved=0)
        mu.mem_write(esp_init, struct.pack("<IIII", ret_sentinel, ib, 1, 0))
    else:
        mu.mem_write(esp_init, struct.pack("<I", ret_sentinel))
    mu.reg_write(UC_X86_REG_ESP, esp_init)
    mu.reg_write(UC_X86_REG_EBP, esp_init + 0x100)

    print(f"[*] Running Unicorn JIT emulation (timeout={max_time_sec}s)...")
    try:
        mu.emu_start(ep, 0, timeout=int(max_time_sec * 1_000_000))
    except Exception as e:
        print(f"[*] Stopped with exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")

    elapsed = time.time() - t0
    final_eip = mu.reg_read(UC_X86_REG_EIP)
    print(f"[*] Elapsed: {elapsed:.2f}s | Final EIP: 0x{final_eip:08X} | APIs called: {api_call_count[0]} | GetProcAddress: {len(resolved_apis)}")

    # Check if .text was unpacked (non-zero bytes)
    text_bytes = bytes(mu.mem_read(text_start, min(0x10000, text_end - text_start)))
    nonzero = sum(1 for b in text_bytes if b != 0)
    print(f"[*] .text first 64KB non-zero bytes: {nonzero:,} / {len(text_bytes):,}")

    if nonzero > 1000:
        img = bytearray(mu.mem_read(ib, size_img))
        # Fix section headers so raw offsets == virtual addresses
        e_lfanew = struct.unpack_from("<I", img, 0x3C)[0]
        if oep_found[0]:
            struct.pack_into("<I", img, e_lfanew + 0x28, oep_found[0] - ib)
        num_sec = struct.unpack_from("<H", img, e_lfanew + 6)[0]
        opt_sz = struct.unpack_from("<H", img, e_lfanew + 20)[0]
        sec_off = e_lfanew + 24 + opt_sz
        for i in range(num_sec):
            off = sec_off + i * 40
            vsize, vaddr = struct.unpack_from("<II", img, off + 8)
            rsize = align_up(vsize, 0x1000)
            struct.pack_into("<II", img, off + 16, rsize, vaddr)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(img)
        print(f"[+] Saved unpacked PE ({len(img):,} bytes) to {out_path}")

        # Also save resolved APIs map
        if resolved_apis:
            map_path = out_path + ".apis.txt"
            with open(map_path, "w", encoding="utf-8") as f:
                for d, fn, va in resolved_apis:
                    f.write(f"0x{va:08X}\t{d}!{fn}\n")
            print(f"[+] Saved {len(resolved_apis)} resolved APIs to {map_path}")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else r"T:\病毒分析\sample1\scs.dll"
    out = sys.argv[2] if len(sys.argv) > 2 else r"T:\病毒分析\sample1\unpacked\scs_unpacked.dll"
    is_dll = target.lower().endswith(".dll")
    max_t = float(sys.argv[3]) if len(sys.argv) > 3 else 600.0
    unpack_vmp(target, out, is_dll=is_dll, max_time_sec=max_t)
