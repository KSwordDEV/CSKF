# -*- coding: utf-8 -*-
import hashlib, math, os, re, struct, sys
import pefile, capstone
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\Windows Customization Tool"
TARGET = os.path.join(BASE, "Windows Customization Tool.exe")
OUT = os.path.join(BASE, "unpacked")
os.makedirs(OUT, exist_ok=True)

raw = open(TARGET, "rb").read()
pe = pefile.PE(data=raw, fast_load=False)

print("[Resources Detail]")
if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
    for rt in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        tname = pefile.RESOURCE_TYPE.get(rt.struct.Id, str(rt.struct.Id)) if rt.name is None else str(rt.name)
        for rn in rt.directory.entries:
            nname = str(rn.struct.Id) if rn.name is None else str(rn.name)
            for rl in rn.directory.entries:
                off = rl.data.struct.OffsetToData
                sz = rl.data.struct.Size
                data = pe.get_data(off, sz)
                print(f"  Type={tname} Name={nname} RVA=0x{off:X} Size={sz:,} Head={data[:24].hex()}")
                if tname not in ("RT_ICON", "RT_GROUP_ICON", "RT_VERSION", "RT_MANIFEST"):
                    out_p = os.path.join(OUT, f"rsrc_{tname}_{nname}.bin")
                    open(out_p, "wb").write(data)
                    # check printable preview
                    prev = data[:120].decode("latin1", errors="replace")
                    print(f"    Saved -> {os.path.basename(out_p)} | preview={repr(prev[:80])}")

# Disassemble entry point (.code at 0x401000)
ep_rva = pe.OPTIONAL_HEADER.AddressOfEntryPoint
ib = pe.OPTIONAL_HEADER.ImageBase
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
code = pe.get_data(ep_rva, 256)
print(f"\n[EntryPoint Disasm @ 0x{ib+ep_rva:08X}]")
for i, ins in enumerate(md.disasm(code, ib + ep_rva)):
    if i >= 45: break
    print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")

# Check .rdata high-entropy strings or encrypted blobs
for s in pe.sections:
    nm = s.Name.rstrip(b"\x00").decode("latin1", "replace")
    if nm == ".rdata":
        rd = s.get_data()
        print(f"\n[.rdata head 128B hex]: {rd[:128].hex()}")
