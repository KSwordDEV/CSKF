# -*- coding: utf-8 -*-
import hashlib, os, re, sys
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\O加密"
EDGE = os.path.join(BASE, "Microsoft Edge（假的，是电脑病毒）.exe")
OUT = os.path.join(BASE, "unpacked")
os.makedirs(OUT, exist_ok=True)
raw = open(EDGE, "rb").read()

mz_offs = [m.start() for m in re.finditer(b"MZ\x90\x00", raw) if m.start() > 0]
print(f"Found {len(mz_offs)} embedded PEs at offsets: {[hex(x) for x in mz_offs]}")
for idx, off in enumerate(mz_offs, 1):
    pe = pefile.PE(data=raw[off:], fast_load=False)
    end_off = max(s.PointerToRawData + s.SizeOfRawData for s in pe.sections)
    sub = raw[off:off+end_off]
    op = os.path.join(OUT, f"embedded_pe_{idx}_0x{off:X}.exe")
    open(op, "wb").write(sub)
    arch = "x64" if pe.FILE_HEADER.Machine == 0x8664 else "x86"
    subsys = pe.OPTIONAL_HEADER.Subsystem
    sig_sz = pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size
    imps = [e.dll.decode("latin1","replace") for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]
    print(f"  [{idx}] {os.path.basename(op)} | {len(sub):,} B | {arch} | Subsys={subsys} | Sig={sig_sz} B | MD5={hashlib.md5(sub).hexdigest()} | Imps={imps[:6]}")
    if hasattr(pe, "FileInfo") and pe.FileInfo:
        for fi in pe.FileInfo:
            for item in fi:
                if hasattr(item, "StringTable"):
                    for st in item.StringTable:
                        for k, v in st.entries.items():
                            if k in (b"CompanyName", b"ProductName", b"FileDescription", b"LegalCopyright"):
                                print(f"      {k.decode()}: {v.decode('latin1','replace')}")
