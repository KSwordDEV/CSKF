# -*- coding: utf-8 -*-
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

WORK = Path(r"T:\病毒分析\sample4\_work")
SKT_UNP = WORK / "SKT64_unpacked.sys"
K64_UNP = WORK / "Kernel64Drv_unpacked.sys"


def show_disasm(path: Path, title: str, rva: int, length: int = 160):
    pe = pefile.PE(str(path), fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    print(f"\n=== {title} ({path.name} @ {hex(ib + rva)}) ===")
    for ins in md.disasm(pe.get_data(rva, length), ib + rva):
        print(f"  {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")
    pe.close()


if __name__ == "__main__":
    show_disasm(SKT_UNP, "SKT64 xref to BOOTKIT.efi (0x48240)", 0x1EE0, 160)
    show_disasm(SKT_UNP, "SKT64 xref to MBR (0x48000)", 0x6F00, 140)
    show_disasm(SKT_UNP, "SKT64 xref to TrustedInstaller_helper (0x4f690)", 0xE9B0, 160)
    show_disasm(K64_UNP, "Kernel64Drv 0xC8FFC448 Auth Check (0x14000f3a8)", 0xF3A8, 220)
