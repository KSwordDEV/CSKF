# -*- coding: utf-8 -*-
"""
12_extract_disasm_evidence.py
Read-only static extraction of exact hashes, section layouts, and Capstone x64
disassembly evidence blocks for sample4 (SKT64 & Kernel64Drv).
"""
import hashlib
import math
import os
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

import capstone
import pefile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

WORK = Path(r"T:\病毒分析\sample4\_work")
md64 = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    freq = [0] * 256
    for b in data:
        freq[b] += 1
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in freq if c)


def hashes(data: bytes):
    return (
        hashlib.md5(data).hexdigest(),
        hashlib.sha1(data).hexdigest(),
        hashlib.sha256(data).hexdigest(),
    )


def dump_pe_summary(label: str, data: bytes):
    m, s1, s2 = hashes(data)
    print(f"=== PE SUMMARY: {label} ===")
    print(f"  Size:   {len(data):,} bytes")
    print(f"  MD5:    {m}")
    print(f"  SHA1:   {s1}")
    print(f"  SHA256: {s2}")
    try:
        pe = pefile.PE(data=data, fast_load=False)
    except Exception as e:
        print(f"  Not PE: {e}")
        return None
    ts = pe.FILE_HEADER.TimeDateStamp
    ts_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    ib = pe.OPTIONAL_HEADER.ImageBase
    ep = pe.OPTIONAL_HEADER.AddressOfEntryPoint
    print(f"  Arch:   0x{pe.FILE_HEADER.Machine:04X} | Subsystem: {pe.OPTIONAL_HEADER.Subsystem} | Timestamp: {ts_str} (0x{ts:08X})")
    print(f"  Base:   0x{ib:X} | EP RVA: 0x{ep:X} (VA: 0x{ib+ep:X}) | SizeOfImage: 0x{pe.OPTIONAL_HEADER.SizeOfImage:X}")
    print(f"  {'Name':<10} {'VAddr':<10} {'VSize':<10} {'RawOff':<10} {'RawSize':<10} {'Entropy':<7} {'Chars'}")
    for s in pe.sections:
        nm = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        sd = s.get_data()
        print(
            f"  {nm:<10} 0x{s.VirtualAddress:08X} 0x{s.Misc_VirtualSize:08X} "
            f"0x{s.PointerToRawData:08X} 0x{s.SizeOfRawData:08X} {entropy(sd):<7.3f} 0x{s.Characteristics:08X}"
        )
    return pe


def disasm_va(pe: pefile.PE, va: int, length: int, title: str, max_insns: int = 80):
    ib = pe.OPTIONAL_HEADER.ImageBase
    rva = va - ib
    data = pe.get_data(rva, length)
    print(f"\n--- DISASM: {title} (VA 0x{va:X}, len=0x{length:X}) ---")
    for i, ins in enumerate(md64.disasm(data, va)):
        if i >= max_insns:
            break
        hx = ins.bytes.hex()
        print(f"  0x{ins.address:016X}: {hx:<24} {ins.mnemonic:<10} {ins.op_str}")


def main():
    skt_exe = (WORK / "SKT64-Release.exe").read_bytes()
    skt_sys = (WORK / "SKT64.sys").read_bytes()
    skt_unp = (WORK / "SKT64_unpacked.sys").read_bytes()
    k64_exe = (WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64_Fast_1.0.2.4_Release.exe").read_bytes()
    k64_sys = (WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64Drv.vmp.sys").read_bytes()
    k64_unp = (WORK / "Kernel64Drv_unpacked.sys").read_bytes()

    dump_pe_summary("SKT64-Release.exe", skt_exe)
    pe_skt_sys = dump_pe_summary("SKT64.sys (Packed)", skt_sys)
    pe_skt_unp = dump_pe_summary("SKT64_unpacked.sys", skt_unp)
    dump_pe_summary("Kernel64_Fast_1.0.2.4_Release.exe", k64_exe)
    pe_k64_sys = dump_pe_summary("Kernel64Drv.vmp.sys (Packed)", k64_sys)
    pe_k64_unp = dump_pe_summary("Kernel64Drv_unpacked.sys", k64_unp)

    # Embedded payloads in SKT64_unpacked.sys
    mbr_bytes = skt_unp[0x48000 : 0x48000 + 512]
    m, s1, s2 = hashes(mbr_bytes)
    print(f"\n=== EMBEDDED PAYLOAD: SKT64 MBR (.data @ 0x48000) ===")
    print(f"  Size: 512 bytes | MD5: {m} | SHA256: {s2} | Sig: {mbr_bytes[-2:].hex()}")

    bootkit_bytes = skt_unp[0x48240 : 0x48240 + 24576]
    pe_bk = dump_pe_summary("SKT64 Embedded BOOTKIT.efi (.data @ 0x48240)", bootkit_bytes)

    ti_bytes = skt_unp[0x4F690 : 0x4F690 + 11776]
    pe_ti = dump_pe_summary("SKT64 Embedded TrustedInstaller Starter (.data @ 0x4F690)", ti_bytes)

    # Disassembly blocks
    disasm_va(pe_skt_sys, 0x142CAAEC6, 0x80, "SKT64.sys VMP3 Entry", 20)
    disasm_va(pe_k64_sys, 0x140880C80, 0x80, "Kernel64Drv.vmp.sys VMP3 Entry", 20)

    if pe_bk:
        bk_ep = pe_bk.OPTIONAL_HEADER.ImageBase + pe_bk.OPTIONAL_HEADER.AddressOfEntryPoint
        disasm_va(pe_bk, bk_ep, 0x130, "BOOTKIT.efi EfiMain", 65)

    if pe_ti:
        ti_ep = pe_ti.OPTIONAL_HEADER.ImageBase + pe_ti.OPTIONAL_HEADER.AddressOfEntryPoint
        disasm_va(pe_ti, 0x180001000, 0x120, "Embedded TrustedInstaller Starter Core", 50)

    disasm_va(pe_skt_unp, 0x140017820, 0x50, "SKT64 VT-x IA32_FEATURE_CONTROL / VMXON Init", 25)
    disasm_va(pe_skt_unp, 0x14001DFEE, 0x160, "SKT64 VT-x VMCALL Hypercall Dispatcher (0x1145141919810)", 90)
    disasm_va(pe_skt_unp, 0x140003E68, 0x38, "SKT64 IA32_LSTAR (0xC0000082) WRMSR Hook", 20)
    disasm_va(pe_skt_unp, 0x14000E9B8, 0x50, "SKT64 Kernel-to-User TrustedInstaller Injector", 25)
    disasm_va(pe_skt_unp, 0x140001EF0, 0x48, "SKT64 BOOTKIT.efi Reference Site", 20)

    disasm_va(pe_k64_unp, 0x140001350, 0xC8, "Kernel64Drv AMD-V SVM vmload/vmrun/vmsave Loop (MSVM)", 65)
    disasm_va(pe_k64_unp, 0x14001C3F8, 0x50, "Kernel64Drv Hyper-V Synthetic MSR 0x40000021 WRMSR", 25)
    disasm_va(pe_k64_unp, 0x14000E1E0, 0xD0, "Kernel64Drv IOCTL 0xC8FFC448 Dispatcher", 55)
    disasm_va(pe_k64_unp, 0x14000F3A8, 0x70, "Kernel64Drv 256-Byte Caller Auth Gate", 35)


if __name__ == "__main__":
    main()
