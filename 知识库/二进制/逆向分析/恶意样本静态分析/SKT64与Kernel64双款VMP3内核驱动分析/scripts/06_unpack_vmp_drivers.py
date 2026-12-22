# -*- coding: utf-8 -*-
import struct
import sys
import time
from pathlib import Path
import pefile
from unicorn import (
    Uc, UC_ARCH_X86, UC_MODE_64,
    UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_HOOK_INSN,
    UC_PROT_ALL, UcError,
)
from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBX, UC_X86_REG_RCX, UC_X86_REG_RDX,
    UC_X86_REG_RSI, UC_X86_REG_RDI, UC_X86_REG_RBP, UC_X86_REG_RSP,
    UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R10, UC_X86_REG_R11,
    UC_X86_REG_RIP, UC_X86_REG_GS_BASE,
    UC_X86_INS_CPUID, UC_X86_INS_RDTSC,
)

WORK = Path(r"T:\病毒分析\sample4\_work")

KERNEL_MODS = [
    ("ntoskrnl.exe", r"\SystemRoot\system32\ntoskrnl.exe", r"C:\Windows\System32\ntoskrnl.exe", 0xFFFFF80010000000),
    ("hal.dll",      r"\SystemRoot\system32\hal.dll",      r"C:\Windows\System32\hal.dll",      0xFFFFF80012000000),
    ("FLTMGR.SYS",   r"\SystemRoot\System32\drivers\fltmgr.sys",   r"C:\Windows\System32\drivers\fltmgr.sys",   0xFFFFF80014000000),
    ("fwpkclnt.sys", r"\SystemRoot\System32\drivers\fwpkclnt.sys", r"C:\Windows\System32\drivers\fwpkclnt.sys", 0xFFFFF80016000000),
    ("NETIO.SYS",    r"\SystemRoot\System32\drivers\netio.sys",    r"C:\Windows\System32\drivers\netio.sys",    0xFFFFF80018000000),
    ("WDFLDR.SYS",   r"\SystemRoot\System32\drivers\WdfLdr.sys",   r"C:\Windows\System32\drivers\WdfLdr.sys",   0xFFFFF8001A000000),
]


def align_up(v, a=0x1000):
    return (v + a - 1) & ~(a - 1)


def unpack_driver(drv_path: Path, out_path: Path, max_insns=2_500_000_000):
    print(f"\n==================== UNPACKING {drv_path.name} ====================")
    t0 = time.time()
    raw = drv_path.read_bytes()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    size_of_image = align_up(pe.OPTIONAL_HEADER.SizeOfImage, 0x1000)
    ep = ib + pe.OPTIONAL_HEADER.AddressOfEntryPoint

    # Identify original sections (.text, INIT) for OEP detection
    oep_ranges = []
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        if sn in (".text", "INIT"):
            oep_ranges.append((sn, ib + s.VirtualAddress, ib + s.VirtualAddress + align_up(s.Misc_VirtualSize, 0x1000)))
    print(f"ImageBase={hex(ib)} SizeOfImage={hex(size_of_image)} EP={hex(ep)}")
    print(f"OEP watch ranges: {[(n, hex(a), hex(b)) for n, a, b in oep_ranges]}")

    mu = Uc(UC_ARCH_X86, UC_MODE_64)

    # 1. Map driver image at ImageBase
    mu.mem_map(ib, size_of_image, UC_PROT_ALL)
    img_bytes = pe.get_memory_mapped_image(ImageBase=ib)
    mu.mem_write(ib, img_bytes)

    # 2. Map real host kernel modules (read-only harvest of headers + export tables)
    mod_records = []
    export_va_map = {}
    for short_name, full_nt_path, host_path, base in KERNEL_MODS:
        mpe = pefile.PE(host_path, fast_load=False)
        msize = align_up(mpe.OPTIONAL_HEADER.SizeOfImage, 0x1000)
        mu.mem_map(base, msize, UC_PROT_ALL)
        mimg = mpe.get_memory_mapped_image(ImageBase=base)
        mu.mem_write(base, mimg)
        if hasattr(mpe, "DIRECTORY_ENTRY_EXPORT"):
            for exp in mpe.DIRECTORY_ENTRY_EXPORT.symbols:
                if exp.name:
                    ename = exp.name.decode("latin1", "replace")
                    export_va_map[base + exp.address] = f"{short_name}!{ename}"
        mod_records.append((base, msize, full_nt_path))
        mpe.close()
    # Add self driver to loaded modules list
    mod_records.append((ib, size_of_image, f"\\SystemRoot\\System32\\drivers\\{drv_path.name}"))

    # 3. Map stub page, heap, stack, KPCR, DriverObject
    STUB_BASE = 0xFFFFF80001000000
    mu.mem_map(STUB_BASE, 0x10000, UC_PROT_ALL)
    mu.mem_write(STUB_BASE, b"\xC3" * 0x10000)  # all RET

    KPCR_BASE = 0xFFFFF80002000000
    mu.mem_map(KPCR_BASE, 0x10000, UC_PROT_ALL)
    # Put fake Self pointer & fake KTHREAD at gs:[0x18] and gs:[0x188]
    mu.mem_write(KPCR_BASE + 0x18, struct.pack("<Q", KPCR_BASE))
    mu.mem_write(KPCR_BASE + 0x188, struct.pack("<Q", KPCR_BASE + 0x2000))
    mu.reg_write(UC_X86_REG_GS_BASE, KPCR_BASE)

    HEAP_BASE = 0xFFFFFA0000000000
    HEAP_SIZE = 128 * 1024 * 1024  # 128 MB
    mu.mem_map(HEAP_BASE, HEAP_SIZE, UC_PROT_ALL)
    heap_ptr = [HEAP_BASE + 0x10000]

    DRV_OBJ = 0xFFFFFA0010000000
    mu.mem_map(DRV_OBJ, 0x10000, UC_PROT_ALL)
    REG_PATH = DRV_OBJ + 0x2000
    reg_str = f"\\Registry\\Machine\\System\\CurrentControlSet\\Services\\{drv_path.stem}".encode("utf-16le")
    mu.mem_write(REG_PATH + 0x20, reg_str + b"\x00\x00")
    mu.mem_write(REG_PATH, struct.pack("<HH4xQ", len(reg_str), len(reg_str) + 2, REG_PATH + 0x20))

    STACK_BASE = 0x000000007FE00000
    STACK_SIZE = 0x200000
    mu.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_ALL)
    rsp = STACK_BASE + STACK_SIZE - 0x1000
    SENTINEL_RET = STUB_BASE + 0xF000
    mu.mem_write(rsp, struct.pack("<Q", SENTINEL_RET))

    # 4. Wire driver's outer IAT to our stubs
    stub_map = {}
    stub_idx = 0
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("latin1", "replace")
            for imp in entry.imports:
                fname = imp.name.decode("latin1", "replace") if imp.name else f"ord_{imp.ordinal}"
                sva = STUB_BASE + stub_idx * 0x10
                stub_idx += 1
                stub_map[sva] = (dll, fname)
                mu.mem_write(imp.address, struct.pack("<Q", sva))

    print(f"Wired {len(stub_map)} outer IAT stubs. Starting emulation...")

    state = {
        "oep": None,
        "oep_sec": None,
        "api_calls": {},
        "mdl_map": {},
        "perf_cnt": 1000000,
        "rdtsc": 10000000,
        "unmapped_err": None,
    }

    def alloc_mem(sz):
        sz = align_up(max(sz, 0x100), 0x100)
        p = heap_ptr[0]
        heap_ptr[0] += sz
        return p

    def hook_stub(uc, address, size, user_data):
        if address == SENTINEL_RET:
            print("Reached SENTINEL_RET!")
            uc.emu_stop()
            return
        if address not in stub_map:
            return
        dll, fname = stub_map[address]
        state["api_calls"][fname] = state["api_calls"].get(fname, 0) + 1
        if state["api_calls"][fname] <= 12:
            cnt = state["api_calls"][fname]; print(f"    [API #{cnt}] {dll}!{fname}(rcx={hex(uc.reg_read(UC_X86_REG_RCX))}, rdx={hex(uc.reg_read(UC_X86_REG_RDX))}, r8={hex(uc.reg_read(UC_X86_REG_R8))}, r9={hex(uc.reg_read(UC_X86_REG_R9))})")
        rcx = uc.reg_read(UC_X86_REG_RCX)
        rdx = uc.reg_read(UC_X86_REG_RDX)
        r8 = uc.reg_read(UC_X86_REG_R8)
        r9 = uc.reg_read(UC_X86_REG_R9)

        if fname == "NtQuerySystemInformation":
            # (InfoClass=rcx, Buffer=rdx, Length=r8, ReturnLength=r9)
            if rcx == 11:  # SystemModuleInformation
                # RTL_PROCESS_MODULES: ULONG NumberOfModules (+4 pad) + N * 296-byte entries
                entry_sz = 296
                needed = 8 + len(mod_records) * entry_sz
                if r9:
                    uc.mem_write(r9, struct.pack("<I", needed))
                if r8 < needed or rdx == 0:
                    uc.reg_write(UC_X86_REG_RAX, 0xC0000004)  # STATUS_INFO_LENGTH_MISMATCH
                else:
                    buf = bytearray(needed)
                    struct.pack_into("<I", buf, 0, len(mod_records))
                    for idx, (mbase, msz, mpath) in enumerate(mod_records):
                        off = 8 + idx * entry_sz
                        # 0x00 Section(8), 0x08 MappedBase(8), 0x10 ImageBase(8), 0x18 ImageSize(4), 0x1C Flags(4),
                        # 0x20 LoadOrderIndex(2), 0x22 InitOrderIndex(2), 0x24 LoadCount(2), 0x26 OffsetToFileName(2), 0x28 FullPathName[256]
                        pb = mpath.encode("ascii")[:255]
                        fname_off = mpath.rfind("\\") + 1
                        struct.pack_into("<QQQIIHHHH", buf, off, 0, mbase, mbase, msz, 0, idx, 0, 1, fname_off)
                        buf[off + 0x28 : off + 0x28 + len(pb)] = pb
                    uc.mem_write(rdx, bytes(buf))
                    uc.reg_write(UC_X86_REG_RAX, 0)
            else:
                if r9:
                    uc.mem_write(r9, struct.pack("<I", 0))
                uc.reg_write(UC_X86_REG_RAX, 0)
        elif fname in ("ExAllocatePool", "ExAllocatePoolWithTag"):
            p = alloc_mem(rdx)
            uc.reg_write(UC_X86_REG_RAX, p)
        elif fname in ("ExFreePoolWithTag", "ExFreePool"):
            uc.reg_write(UC_X86_REG_RAX, 0)
        elif fname == "IoAllocateMdl":
            # (VirtualAddress=rcx, Length=rdx, ...)
            mdl = alloc_mem(0x60)
            state["mdl_map"][mdl] = (rcx, rdx)
            uc.mem_write(mdl + 0x20, struct.pack("<QI", rcx & ~0xFFF, rdx))
            uc.reg_write(UC_X86_REG_RAX, mdl)
        elif fname == "MmMapLockedPagesSpecifyCache":
            # (Mdl=rcx, ...)
            va, _ = state["mdl_map"].get(rcx, (0, 0))
            uc.reg_write(UC_X86_REG_RAX, va)
        elif fname in ("MmProbeAndLockPages", "MmUnlockPages", "IoFreeMdl", "KeSetSystemAffinityThread", "KeRevertToUserAffinityThread", "DbgPrint"):
            uc.reg_write(UC_X86_REG_RAX, 0)
        elif fname == "KeQueryActiveProcessors":
            uc.reg_write(UC_X86_REG_RAX, 1)
        elif fname == "KeQueryPerformanceCounter":
            if rcx:
                uc.mem_write(rcx, struct.pack("<Q", 10_000_000))
            state["perf_cnt"] += 12345
            uc.reg_write(UC_X86_REG_RAX, state["perf_cnt"])
        else:
            uc.reg_write(UC_X86_REG_RAX, 0)

    def hook_oep(uc, address, size, user_data):
        if state["oep"] is None:
            for sn, a, b in oep_ranges:
                if a <= address < b:
                    state["oep"] = address
                    state["oep_sec"] = sn
                    print(f"[+] HIT OEP in {sn}! RIP={hex(address)} (RVA={hex(address - ib)}) in {time.time()-t0:.2f}s")
                    uc.emu_stop()
                    return

    def hook_cpuid(uc, user_data):
        eax = uc.reg_read(UC_X86_REG_RAX) & 0xFFFFFFFF
        if eax == 0:
            uc.reg_write(UC_X86_REG_RAX, 0x16)
            uc.reg_write(UC_X86_REG_RBX, 0x756E6547)  # Genu
            uc.reg_write(UC_X86_REG_RDX, 0x49656E69)  # ineI
            uc.reg_write(UC_X86_REG_RCX, 0x6C65746E)  # ntel
        elif eax == 1:
            uc.reg_write(UC_X86_REG_RAX, 0x000906EA)
            uc.reg_write(UC_X86_REG_RBX, 0x00100800)
            uc.reg_write(UC_X86_REG_RCX, 0x7FFAFBBF)  # bit 31 (hypervisor) = 0!
            uc.reg_write(UC_X86_REG_RDX, 0xBFEBFBFF)
        else:
            uc.reg_write(UC_X86_REG_RAX, 0)
            uc.reg_write(UC_X86_REG_RBX, 0)
            uc.reg_write(UC_X86_REG_RCX, 0)
            uc.reg_write(UC_X86_REG_RDX, 0)

    def hook_rdtsc(uc, user_data):
        state["rdtsc"] += 500
        v = state["rdtsc"]
        uc.reg_write(UC_X86_REG_RAX, v & 0xFFFFFFFF)
        uc.reg_write(UC_X86_REG_RDX, (v >> 32) & 0xFFFFFFFF)

    def hook_unmapped(uc, access, address, size, value, user_data):
        rip = uc.reg_read(UC_X86_REG_RIP)
        state["unmapped_err"] = f"access={access} addr={hex(address)} size={size} rip={hex(rip)}"
        print(f"[!] UNMAPPED MEM: {state['unmapped_err']}")
        return False

    mu.hook_add(UC_HOOK_CODE, hook_stub, begin=STUB_BASE, end=STUB_BASE + 0x10000)
    for _, a, b in oep_ranges:
        mu.hook_add(UC_HOOK_CODE, hook_oep, begin=a, end=b)
    mu.hook_add(UC_HOOK_INSN, hook_cpuid, None, 1, 0, UC_X86_INS_CPUID)
    mu.hook_add(UC_HOOK_MEM_UNMAPPED, hook_unmapped)

    mu.reg_write(UC_X86_REG_RSP, rsp)
    mu.reg_write(UC_X86_REG_RCX, DRV_OBJ)
    mu.reg_write(UC_X86_REG_RDX, REG_PATH)

    try:
        mu.emu_start(ep, 0, timeout=95 * 1_000_000, count=max_insns)
    except UcError as e:
        rip = mu.reg_read(UC_X86_REG_RIP)
        print(f"[!] UcError: {e} at RIP={hex(rip)} (RVA={hex(rip - ib) if ib <= rip < ib + size_of_image else 'ext'})")

    print(f"Elapsed: {time.time()-t0:.2f}s | RIP={hex(mu.reg_read(UC_X86_REG_RIP))} | API calls: {state['api_calls']}")
    # Dump unpacked memory-mapped image anyway to inspect how much decompressed!
    dumped = bytes(mu.mem_read(ib, size_of_image))
    # Check non-zero bytes in .text and .rdata
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        if sn in (".text", ".rdata", ".data", "INIT"):
            chunk = dumped[s.VirtualAddress : s.VirtualAddress + s.Misc_VirtualSize]
            nz = sum(1 for b in chunk if b != 0)
            print(f"  Post-emu section {sn:8s}: VSize={s.Misc_VirtualSize:9d} non_zero={nz:9d} ({nz*100.0/max(1,len(chunk)):.1f}%)")

    # Fix PE section headers so RawOffset=VirtualAddress and RawSize=aligned VSize, save as loadable PE!
    dump_mut = bytearray(dumped)
    e_lfanew = struct.unpack_from("<I", dump_mut, 0x3C)[0]
    num_sec = struct.unpack_from("<H", dump_mut, e_lfanew + 6)[0]
    opt_sz = struct.unpack_from("<H", dump_mut, e_lfanew + 20)[0]
    sec_off = e_lfanew + 24 + opt_sz
    for i in range(num_sec):
        so = sec_off + i * 40
        vsize, va = struct.unpack_from("<II", dump_mut, so + 8)
        raw_sz = align_up(vsize, 0x1000)
        struct.pack_into("<II", dump_mut, so + 16, raw_sz, va)
    if state["oep"]:
        struct.pack_into("<I", dump_mut, e_lfanew + 40, state["oep"] - ib)
    out_path.write_bytes(dump_mut)
    print(f"[+] Wrote unpacked image to {out_path} ({len(dump_mut)} bytes)")

    # Scan dumped .rdata/.data for pointers into our mapped kernel modules (recovered IAT!)
    found_imports = []
    seen_imp = set()
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        if sn in (".rdata", ".data", ".text"):
            chunk = dumped[s.VirtualAddress : s.VirtualAddress + s.Misc_VirtualSize]
            for off in range(0, len(chunk) - 8, 8):
                val = struct.unpack_from("<Q", chunk, off)[0]
                if val in export_va_map:
                    sym = export_va_map[val]
                    if sym not in seen_imp:
                        seen_imp.add(sym)
                        found_imports.append((hex(ib + s.VirtualAddress + off), sym))
    print(f"[+] Recovered {len(found_imports)} resolved kernel APIs in unpacked image!")
    for loc, sym in found_imports[:60]:
        print(f"    {loc}: {sym}")
    if len(found_imports) > 60:
        print(f"    ... (+{len(found_imports)-60} more)")

    pe.close()
    return state["oep"], found_imports


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg in ("all", "kernel64"):
        unpack_driver(WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64Drv.vmp.sys", WORK / "Kernel64Drv_unpacked.sys")
    if arg in ("all", "skt64"):
        unpack_driver(WORK / "SKT64.sys", WORK / "SKT64_unpacked.sys")
