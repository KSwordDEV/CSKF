# -*- coding: utf-8 -*-
import struct
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

WORK = Path(r"T:\病毒分析\sample4\_work")
SKT_UNP = WORK / "SKT64_unpacked.sys"
K64_UNP = WORK / "Kernel64Drv_unpacked.sys"
BOOTKIT = WORK / "SKT64_embedded_BOOTKIT.efi"
TI_HELPER = WORK / "SKT64_embedded_TrustedInstaller_helper.exe"


def find_rip_xrefs_in_text(pe: pefile.PE, target_rvas: dict):
    """Find LEA/MOV [rip+disp32] in .text referencing target_rvas {name: rva}."""
    ib = pe.OPTIONAL_HEADER.ImageBase
    tsec = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
    tsd = tsec.get_data()
    tva = tsec.VirtualAddress
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    hits = {k: [] for k in target_rvas}
    # Fast scan for RIP-relative ModRM (mod=00, rm=101 -> byte & 0xC7 == 0x05)
    n = len(tsd)
    for i in range(n - 7):
        b = tsd[i]
        if b in (0x48, 0x4C, 0x44, 0x49) and tsd[i + 1] in (0x8D, 0x8B):
            modrm = tsd[i + 2]
            if (modrm & 0xC7) == 0x05:
                disp = struct.unpack_from("<i", tsd, i + 3)[0]
                target = tva + i + 7 + disp
                for name, trva in target_rvas.items():
                    if abs(target - trva) <= 0x20:
                        hits[name].append((hex(ib + tva + i), hex(target)))
    return hits


def disasm_pe_entry(path: Path, label: str, max_insns=120):
    print(f"\n================ DISASM {label} ({path.name}) ================")
    pe = pefile.PE(str(path), fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    ep = pe.OPTIONAL_HEADER.AddressOfEntryPoint
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    chunk = pe.get_data(ep, 600)
    for idx, ins in enumerate(md.disasm(chunk, ib + ep)):
        if idx >= max_insns:
            break
        print(f"  {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")
    pe.close()


def main():
    # 1. Find where SKT64_unpacked.sys references MBR(0x48000), BOOTKIT(0x48240), TI_HELPER(0x4f690), blackint3 URL(0x456d0)
    pe = pefile.PE(str(SKT_UNP), fast_load=False)
    xrefs = find_rip_xrefs_in_text(pe, {
        "MBR_0x48000": 0x48000,
        "BOOTKIT_0x48240": 0x48240,
        "TI_HELPER_0x4f690": 0x4F690,
        "BLACKINT3_URL_0x456d0": 0x456D0,
    })
    print("=== SKT64_unpacked.sys .text Xrefs to Embedded Payloads ===")
    for k, v in xrefs.items():
        print(f"  {k}: {v}")

    # Disassemble SKT64 VMEXIT VMCALL handler around 0x14001dff0..0x14001e120
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    print("\n=== SKT64_unpacked.sys VT-x VMCALL/VMEXIT Handler @ 0x14001dfec ===")
    chunk = pe.get_data(0x1DFEE, 320)
    for ins in md.disasm(chunk, 0x14001DFEE):
        print(f"  {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")
    pe.close()

    # 2. Disassemble BOOTKIT.efi entry & main logic
    disasm_pe_entry(BOOTKIT, "BOOTKIT.efi EP", max_insns=100)

    # 3. Disassemble TrustedInstaller_helper.exe (main is usually called from EP, let's inspect .text 0x1000..0x1600)
    pe_ti = pefile.PE(str(TI_HELPER), fast_load=False)
    ib_ti = pe_ti.OPTIONAL_HEADER.ImageBase
    print("\n=== TrustedInstaller_helper.exe .text @ 0x1000..0x1300 (user main) ===")
    chunk_ti = pe_ti.get_data(0x1000, 768)
    for idx, ins in enumerate(md.disasm(chunk_ti, ib_ti + 0x1000)):
        if idx >= 110:
            break
        print(f"  {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")
    pe_ti.close()

    # 4. Disassemble Kernel64Drv_unpacked.sys SVM loop & VMEXIT handler + IOCTL 0xC8FFC448
    pe_k = pefile.PE(str(K64_UNP), fast_load=False)
    print("\n=== Kernel64Drv_unpacked.sys SVM VMRUN + VMEXIT @ 0x140001350 ===")
    chunk_k = pe_k.get_data(0x1350, 220)
    for ins in md.disasm(chunk_k, 0x140001350):
        print(f"  {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")

    print("\n=== Kernel64Drv_unpacked.sys IOCTL 0xC8FFC448 @ 0x14000e1e0 ===")
    chunk_io = pe_k.get_data(0xE1E0, 200)
    for ins in md.disasm(chunk_io, 0x14000E1E0):
        print(f"  {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")
    pe_k.close()


if __name__ == "__main__":
    main()
