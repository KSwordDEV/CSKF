# -*- coding: utf-8 -*-
"""
02_inspect_eps.py - Disassemble entry points and inspect packer/VMP characteristics
of all three binaries in T:\\病毒分析\\sample1 (strictly static).
"""
import os
import sys
import pefile
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = r"T:\病毒分析\sample1"
TARGETS = [
    "解锁和锁定磁盘和文件夹.exe",
    "scs.dll",
    "健侠全粉丝专用.exe",
]


def inspect_ep(path: str):
    print("=" * 80)
    print(f"TARGET: {os.path.basename(path)}")
    pe = pefile.PE(path, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    ep_rva = pe.OPTIONAL_HEADER.AddressOfEntryPoint
    ep_va = ib + ep_rva
    data = pe.get_data(ep_rva, 128)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    print(f"EP VA: 0x{ep_va:08X} (RVA: 0x{ep_rva:08X})")
    for i, insn in enumerate(md.disasm(data, ep_va)):
        if i >= 25:
            break
        print(f"  0x{insn.address:08X}: {insn.mnemonic:<8} {insn.op_str}")

    # Check if E-language signature exists in raw bytes
    raw = open(path, "rb").read()
    for sig_name, sig in [
        ("E-Lang krnln", b"krnln"),
        ("E-Lang ecom", b"\x55\x8b\xec\x81\xc4"),
        ("E-Lang header CNWTE", b"CNWTE"),
        ("E-Lang header WT", b"E-Language"),
        ("VMProtect string", b"VMProtect"),
        ("UPX", b"UPX!"),
        ("PECompact", b"PEC2"),
        ("ASPack", b"ASPack"),
    ]:
        idx = raw.find(sig)
        if idx != -1:
            print(f"  [Sig] {sig_name} found at file offset 0x{idx:X}")

    # Check reloc count
    if hasattr(pe, "DIRECTORY_ENTRY_BASERELOC"):
        total = sum(len(b.entries) for b in pe.DIRECTORY_ENTRY_BASERELOC)
        print(f"  [Relocs] blocks={len(pe.DIRECTORY_ENTRY_BASERELOC)}, entries={total}")

    # For .vmp1 check first bytes & EP bytes
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        if name == ".vmp1":
            sdata = s.get_data()
            print(f"  [.vmp1] first 32 bytes: {sdata[:32].hex()}")


if __name__ == "__main__":
    for t in TARGETS:
        inspect_ep(os.path.join(BASE_DIR, t))
