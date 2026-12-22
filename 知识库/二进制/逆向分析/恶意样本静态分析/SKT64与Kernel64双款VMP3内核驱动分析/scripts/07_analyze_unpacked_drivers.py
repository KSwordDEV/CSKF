# -*- coding: utf-8 -*-
import re
import struct
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

WORK = Path(r"T:\病毒分析\sample4\_work")

KERNEL_MODS = [
    ("ntoskrnl.exe", r"C:\Windows\System32\ntoskrnl.exe", 0xFFFFF80010000000),
    ("hal.dll",      r"C:\Windows\System32\hal.dll",      0xFFFFF80012000000),
    ("FLTMGR.SYS",   r"C:\Windows\System32\drivers\fltmgr.sys",   0xFFFFF80014000000),
    ("fwpkclnt.sys", r"C:\Windows\System32\drivers\fwpkclnt.sys", 0xFFFFF80016000000),
    ("NETIO.SYS",    r"C:\Windows\System32\drivers\netio.sys",    0xFFFFF80018000000),
    ("WDFLDR.SYS",   r"C:\Windows\System32\drivers\WdfLdr.sys",   0xFFFFF8001A000000),
]


def build_export_map():
    m = {}
    for sname, hpath, base in KERNEL_MODS:
        pe = pefile.PE(hpath, fast_load=False)
        if hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
            for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols:
                if exp.name:
                    m[base + exp.address] = f"{sname}!{exp.name.decode('latin1', 'replace')}"
        pe.close()
    return m


def analyze_unpacked(path: Path, export_map: dict):
    print(f"\n==================== DEEP AUDIT OF UNPACKED {path.name} ====================")
    raw = path.read_bytes()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    print(f"ImageBase={hex(ib)} EP_RVA={hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint)} Size={len(raw)}")

    sec_map = {}
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        sd = s.get_data()
        nz = sum(1 for b in sd if b != 0)
        sec_map[sn] = (s.VirtualAddress, sd)
        if sn in (".text", ".rdata", ".data", "INIT", ".pdata") or nz > 10000:
            print(f"  Sec {sn:8s} VA={hex(s.VirtualAddress):10s} VSize={s.Misc_VirtualSize:9d} non_zero={nz:9d} ({nz*100.0/max(1,len(sd)):.1f}%)")

    # 1. Recover resolved kernel APIs in .rdata/.data/.text
    resolved = []
    seen = set()
    for sn in (".rdata", ".data", ".text", "INIT"):
        if sn not in sec_map:
            continue
        va, sd = sec_map[sn]
        for off in range(0, len(sd) - 8, 8):
            val = struct.unpack_from("<Q", sd, off)[0]
            if val in export_map:
                sym = export_map[val]
                if sym not in seen:
                    seen.add(sym)
                    resolved.append((hex(ib + va + off), sym))
    print(f"\n[+] Resolved kernel APIs in memory: {len(resolved)}")
    for loc, sym in resolved[:80]:
        print(f"    {loc}: {sym}")

    # 2. Extract ALL interesting strings from unpacked .rdata + .data + INIT + .text
    blob = b""
    for sn in (".rdata", ".data", "INIT"):
        if sn in sec_map:
            blob += sec_map[sn][1]

    a_strs = [m.group(0).decode("ascii", "ignore") for m in re.finditer(rb"[\x20-\x7e]{5,200}", blob)]
    u_strs = [m.group(0).decode("utf-16le", "ignore") for m in re.finditer(rb"(?:[\x20-\x7e]\x00){5,200}", blob)]
    all_s = []
    seen_s = set()
    for s in a_strs + u_strs:
        s = s.strip()
        if s and s not in seen_s:
            seen_s.add(s)
            all_s.append(s)
    print(f"\n[+] Unpacked .rdata/.data/INIT unique strings: {len(all_s)} (ascii={len(a_strs)}, utf16={len(u_strs)})")

    cats = {
        "Devices / Symlinks / SDDL": re.compile(r"(?:\\Device\\|\\DosDevices\\|\\\\\.\\|D:P\(|S:P\(|SDDL|IoCreateDevice)", re.I),
        "URLs / IPs / Domains / Network": re.compile(r"(?:https?://|\b\d{1,3}(?:\.\d{1,3}){3}\b|Wsk|Tdi|Ndis|Fwp|socket|connect|http|tcp|udp)", re.I),
        "PDB / Source / DbgPrint": re.compile(r"(?:\.pdb|\.cpp|\.c\b|\[.*\]|DbgPrint|Kernel64|SKT64|ArkDrv|DriverEntry)", re.I),
        "Kernel Internals / Rootkit / BYOVD": re.compile(
            r"(?:PiDDB|MmUnloaded|g_KernelHash|CiOptions|g_Ci|SSDT|Shadow|KeService|PsLookup|PspCreate|ObRegister|"
            r"FltUnregister|FltRegister|ZwTerminate|MmCopyVirtual|MmMapIoSpace|KeStackAttach|EPROCESS|ETHREAD|"
            r"KPCR|MSR|CR0|CR3|IDT|GDT|PatchGuard|DSE|HVCI|Hyper|EPT|VMX|SVM|MiniFilter|Callback|Unlink|Protect|"
            r"Critical|VAD|Apc|Shellcode|Inject|Hook|Process|Thread|Driver|Registry|File|Disk|Physical)",
            re.I,
        ),
        "Security Products / AntiCheat": re.compile(
            r"(?:360|Huorong|HuoRong|hrfw|sysdiag|Defender|MsMpEng|WdFilter|CrowdStrike|Sentinel|Kaspersky|"
            r"ACE-BASE|TenProtect|TesSafe|EasyAntiCheat|BattlEye|vgk|Vanguard|GameGuard|XIGNCODE|nProtect|Baidu|QQPC|Kingsoft)",
            re.I,
        ),
    }
    for cname, rx in cats.items():
        hits = [s for s in all_s if rx.search(s)]
        print(f"\n  --- {cname} ({len(hits)}) ---")
        for h in hits[:45]:
            print(f"    {h[:150]}")

    # 3. Check for x64 code patterns in .text (e.g. mov cr0, wrmsr, rdmsr, invlpg, cli, sti, int 2e, syscall)
    if ".text" in sec_map:
        tva, tsd = sec_map[".text"]
        priv_ops = {
            "mov cr0/cr3/cr4 (0F 20/22)": len(re.findall(rb"\x0f[\x20\x22]", tsd)),
            "rdmsr (0F 32)": tsd.count(b"\x0f\x32"),
            "wrmsr (0F 30)": tsd.count(b"\x0f\x30"),
            "cli (FA) / sti (FB) near cr0": len(re.findall(rb"\xfa.{0,20}\x0f\x22", tsd, re.S)),
            "vmxon/vmcall (0F 01 C1)": tsd.count(b"\x0f\x01\xc1"),
            "sidt (0F 01 0D/4C)": len(re.findall(rb"\x0f\x01[\x0d\x4c]", tsd)),
            "sgdt (0F 01 05/44)": len(re.findall(rb"\x0f\x01[\x05\x44]", tsd)),
        }
        print(f"\n[+] Privileged x64 instructions in unpacked .text:")
        for k, v in priv_ops.items():
            print(f"    {k}: {v}")

        # Scan .text for IOCTL constants (0x0022xxxx or 0xC8FFC448)
        ioctls = set()
        for m in re.finditer(rb"[\x00-\xff]{2}\x22\x00", tsd):
            val = struct.unpack_from("<I", tsd, m.start())[0]
            if 0x00220000 <= val <= 0x0022FFFF and (val & 3) == 0:
                ioctls.add(val)
        has_c8ff = tsd.count(struct.pack("<I", 0xC8FFC448))
        print(f"    IOCTL 0xC8FFC448 occurrences in .text: {has_c8ff}")
        print(f"    0x0022xxxx (METHOD_BUFFERED) constants in .text: {len(ioctls)} (sample: {[hex(x) for x in sorted(ioctls)[:25]]})")

    pe.close()


if __name__ == "__main__":
    emap = build_export_map()
    analyze_unpacked(WORK / "Kernel64Drv_unpacked.sys", emap)
    analyze_unpacked(WORK / "SKT64_unpacked.sys", emap)
