# -*- coding: utf-8 -*-
import base64, hashlib, io, math, os, re, sys, zipfile
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\彩虹猫+CMD+专业删C盘（加密）"
TARGET = os.path.join(BASE, "彩虹猫+CMD+专业删C盘.bat")
OUT = os.path.join(BASE, "unpacked")
os.makedirs(OUT, exist_ok=True)

text = open(TARGET, "rb").read().decode("utf-8-sig", errors="replace")
lines = text.splitlines()

b64_chunks = []
non_b64 = []
del_c = del_d = 0
for i, l in enumerate(lines, 1):
    m = re.match(r"^\s*echo\s+([A-Za-z0-9+/=]+)\s*>{1,2}\s*x\s*$", l)
    if m:
        b64_chunks.append(m.group(1))
    else:
        if l.strip().lower() == "del/f/s/q c:\\":
            del_c += 1
        elif l.strip().lower() == "del/f/s/q d:\\":
            del_d += 1
        else:
            if l.strip():
                non_b64.append((i, l))

print(f"Total lines: {len(lines)}")
print(f"Base64 echo lines: {len(b64_chunks)}")
print(f"Repeated 'del/f/s/q C:\\' count: {del_c}")
print(f"Repeated 'del/f/s/q D:\\' count: {del_d}")
print(f"\n[All {len(non_b64)} non-b64/non-del control lines]")
for i, l in non_b64[:80]:
    print(f"  L{i:05d}: {l[:180]}")

# Decode Base64 ZIP
zip_bytes = base64.b64decode("".join(b64_chunks))
zp = os.path.join(OUT, "embedded_x.zip")
open(zp, "wb").write(zip_bytes)
print(f"\n[Decoded Base64 -> embedded_x.zip] size={len(zip_bytes):,} B, SHA256={hashlib.sha256(zip_bytes).hexdigest()}")

with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
    for info in zf.infolist():
        data = zf.read(info.filename)
        ep = os.path.join(OUT, os.path.basename(info.filename))
        open(ep, "wb").write(data)
        print(f"  ZIP member: {info.filename} | size={len(data):,} B | MD5={hashlib.md5(data).hexdigest()} | SHA256={hashlib.sha256(data).hexdigest()}")
        if data[:2] == b"MZ":
            pe = pefile.PE(data=data, fast_load=False)
            print(f"    PE Arch={'x64' if pe.FILE_HEADER.Machine==0x8664 else 'x86'} EP=0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X} ImageBase=0x{pe.OPTIONAL_HEADER.ImageBase:X}")
            for s in pe.sections:
                nm = s.Name.rstrip(b"\x00").decode("latin1","replace")
                print(f"    SEC {nm:<8} VA=0x{s.VirtualAddress:08X} VS=0x{s.Misc_VirtualSize:08X} RS=0x{s.SizeOfRawData:08X}")
            if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
                for e in pe.DIRECTORY_ENTRY_IMPORT:
                    dll = e.dll.decode("latin1","replace")
                    fns = [imp.name.decode("latin1","replace") if imp.name else f"ord_{imp.ordinal}" for imp in e.imports]
                    print(f"    IMP {dll}: {', '.join(fns[:20])}")
            strs = [s.decode("latin1","replace") for s in re.findall(rb"[\x20-\x7e]{6,}", data)]
            print(f"    Strings ({len(strs)}, sample):")
            for s in strs[:30]:
                print(f"      {s[:120]}")
