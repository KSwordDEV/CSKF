# -*- coding: utf-8 -*-
import hashlib, math, os, re, sys
import pefile, capstone
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\Windows Customization Tool"
TARGET = os.path.join(BASE, "Windows Customization Tool.exe")
raw = open(TARGET, "rb").read()
print(f"FILE: {os.path.basename(TARGET)} | Size: {len(raw):,} B")
print(f"MD5:    {hashlib.md5(raw).hexdigest()}")
print(f"SHA1:   {hashlib.sha1(raw).hexdigest()}")
print(f"SHA256: {hashlib.sha256(raw).hexdigest()}")

def ent(d):
    if not d: return 0.0
    f = [0]*256
    for b in d: f[b]+=1
    n = len(d)
    return -sum((c/n)*math.log2(c/n) for c in f if c)

pe = pefile.PE(data=raw, fast_load=False)
arch = "x64" if pe.FILE_HEADER.Machine == 0x8664 else "x86"
print(f"Arch: {arch} | Timestamp: 0x{pe.FILE_HEADER.TimeDateStamp:08X} | ImageBase: 0x{pe.OPTIONAL_HEADER.ImageBase:X} | EP RVA: 0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X}")
clr = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14]
print(f"CLR (.NET) Dir: RVA=0x{clr.VirtualAddress:X}, Size=0x{clr.Size:X}")
for s in pe.sections:
    nm = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
    print(f"  SEC {nm:<10} VA=0x{s.VirtualAddress:08X} VS=0x{s.Misc_VirtualSize:08X} RS=0x{s.SizeOfRawData:08X} ent={ent(s.get_data()):.3f} chars=0x{s.Characteristics:08X}")
if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
    for e in pe.DIRECTORY_ENTRY_IMPORT:
        dll = e.dll.decode("latin1", errors="replace")
        fns = [i.name.decode("latin1", errors="replace") if i.name else f"ord_{i.ordinal}" for i in e.imports]
        print(f"  IMP {dll} ({len(fns)}): {', '.join(fns[:20])}")
if hasattr(pe, "FileInfo") and pe.FileInfo:
    for fi in pe.FileInfo:
        for item in fi:
            if hasattr(item, "StringTable"):
                for st in item.StringTable:
                    for k, v in st.entries.items():
                        print(f"  VER {k.decode('latin1','replace')}: {v.decode('latin1','replace')}")
# Strings
astrs = [s.decode("latin1","replace") for s in re.findall(rb"[\x20-\x7e]{5,}", raw)]
ustrs = [s.decode("utf-16le","replace") for s in re.findall(rb"(?:[\x20-\x7e]\x00){5,}", raw)]
kw = re.compile(r"(http|reg|cmd|powershell|taskkill|mbr|physicaldrive|shutdown|bcdedit|delete|encrypt|ransom|gdi|bitblt|patblt|ntraise|rtladjust|ntsetinformation|shell|system32|explorer|desktop|wallpaper|cursor|sound|beep|mutex|startup|run|policy|disable|taskmgr|regedit|vssadmin|format|cipher|virus|trojan|custom|tool)", re.I)
print("\n[Interesting ASCII Strings]")
for s in dict.fromkeys(x[:140] for x in astrs if kw.search(x)):
    print(" ", s)
print("\n[Interesting UTF-16LE Strings]")
for s in dict.fromkeys(x[:140] for x in ustrs if kw.search(x)):
    print(" ", s)
