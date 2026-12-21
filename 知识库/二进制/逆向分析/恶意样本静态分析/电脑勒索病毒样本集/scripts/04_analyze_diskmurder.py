# -*- coding: utf-8 -*-
import hashlib, os, re, struct, sys, zlib
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

print("=== 1. FULL No Escape - 副本.bat (Windows Customization Tool) ===")
wct_bat = r"T:\病毒分析\Windows Customization Tool\unpacked\dec_C164C72A2B19104E893E4F0042E8ED24.txt"
txt = open(wct_bat, "rb").read().decode("gb18030", errors="replace")
print(txt)

print("\n=== 2. DECOMPRESS & ANALYZE DiskMurder.exe (电脑勒索病毒 Stage 3) ===")
blob_p = r"T:\病毒分析\电脑勒索病毒\unpacked\b2e_extracted\dec_3997C8F1FD80435DDA2D791E951974E1F7ED1BAA.bin"
blob = open(blob_p, "rb").read()
hdr = struct.unpack("<QQ", blob[:16])
print(f"16-byte header: qword0={hdr[0]} (0x{hdr[0]:X}), qword1={hdr[1]} (0x{hdr[1]:X})")
dm_exe = zlib.decompress(blob[16:])
out_p = r"T:\病毒分析\电脑勒索病毒\unpacked\b2e_extracted\DiskMurder.exe"
open(out_p, "wb").write(dm_exe)
print(f"Decompressed DiskMurder.exe: size={len(dm_exe):,} B | MD5={hashlib.md5(dm_exe).hexdigest()} | SHA256={hashlib.sha256(dm_exe).hexdigest()}")

pe = pefile.PE(data=dm_exe, fast_load=False)
arch = "x64" if pe.FILE_HEADER.Machine == 0x8664 else "x86"
clr = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14]
print(f"Arch={arch} | EP=0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X} | ImageBase=0x{pe.OPTIONAL_HEADER.ImageBase:X} | CLR=0x{clr.VirtualAddress:X}")
for s in pe.sections:
    nm = s.Name.rstrip(b"\x00").decode("latin1", "replace")
    print(f"  SEC {nm:<8} VA=0x{s.VirtualAddress:08X} VS=0x{s.Misc_VirtualSize:08X} RS=0x{s.SizeOfRawData:08X}")
if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
    for e in pe.DIRECTORY_ENTRY_IMPORT:
        dll = e.dll.decode("latin1", "replace")
        fns = [i.name.decode("latin1", "replace") if i.name else f"ord_{i.ordinal}" for i in e.imports]
        print(f"  IMP {dll} ({len(fns)}): {', '.join(fns[:25])}")

astrs = [s.decode("latin1", "replace") for s in re.findall(rb"[\x20-\x7e]{5,}", dm_exe)]
ustrs = [s.decode("utf-16le", "replace") for s in re.findall(rb"(?:[\x20-\x7e]\x00){5,}", dm_exe)]
kw = re.compile(r"(mbr|physicaldrive|disk|murder|ransom|pass|key|encrypt|decrypt|lock|unlock|bcdedit|shadow|vss|reg|task|cmd|powershell|shutdown|ntraise|rtladjust|gdi|bitblt|http|tcp|socket|password|code|recover|sector|writefile|createfile)", re.I)
print("\n[DiskMurder.exe Interesting ASCII Strings]")
for s in list(dict.fromkeys(x[:140] for x in astrs if kw.search(x)))[:50]:
    print(" ", s)
print("\n[DiskMurder.exe Interesting UTF-16LE Strings]")
for s in list(dict.fromkeys(x[:140] for x in ustrs if kw.search(x)))[:50]:
    print(" ", s)
