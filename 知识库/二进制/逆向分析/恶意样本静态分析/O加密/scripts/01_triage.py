# -*- coding: utf-8 -*-
import hashlib, math, os, re, sys
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SAMPLE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def ent(d):
    if not d: return 0.0
    f = [0]*256
    for b in d: f[b]+=1
    n = len(d)
    return -sum((c/n)*math.log2(c/n) for c in f if c)

for fn in sorted(os.listdir(SAMPLE_DIR)):
    fp = os.path.join(SAMPLE_DIR, fn)
    if not os.path.isfile(fp): continue
    if fn.endswith(".md"): continue
    raw = open(fp, "rb").read()
    print("=" * 76)
    print(f"FILE: {fn} | Size: {len(raw):,} B | Ent: {ent(raw):.3f}")
    print(f"MD5:    {hashlib.md5(raw).hexdigest()}")
    print(f"SHA256: {hashlib.sha256(raw).hexdigest()}")
    if fn.lower().endswith(".txt"):
        for enc in ("utf-8-sig", "gb18030", "latin1"):
            try:
                t = raw.decode(enc)
                print(f"[TXT ({enc})]\n{t[:1500]}")
                break
            except Exception:
                pass
        continue
    if raw[:2] != b"MZ":
        print(f"Not PE, head={raw[:32].hex()}")
        continue
    pe = pefile.PE(data=raw, fast_load=False)
    arch = "x64" if pe.FILE_HEADER.Machine == 0x8664 else "x86"
    clr = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14]
    sec_dir = pe.OPTIONAL_HEADER.DATA_DIRECTORY[4]
    ov = pe.get_overlay_data_start_offset()
    ov_sz = len(raw) - ov if ov is not None else 0
    print(f"Arch={arch} | TS=0x{pe.FILE_HEADER.TimeDateStamp:08X} | IB=0x{pe.OPTIONAL_HEADER.ImageBase:X} | EP=0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X} | CLR=0x{clr.VirtualAddress:X} | Sig={sec_dir.Size} B | Overlay={ov_sz:,} B")
    for s in pe.sections:
        nm = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        print(f"  SEC {nm:<10} VA=0x{s.VirtualAddress:08X} VS=0x{s.Misc_VirtualSize:08X} RS=0x{s.SizeOfRawData:08X} ent={ent(s.get_data()):.3f} ch=0x{s.Characteristics:08X}")
    # Signatures
    sigs = []
    for k, pat in [("UPX", b"UPX!"), ("VMP", b".vmp"), ("PyInstaller", b"MEI\x0c\x0b\x0a\x0b\x0e"), ("AutoIt", b"AU3!EA06"), ("NSIS", b"NullsoftInst"), ("Inno", b"Inno Setup"), ("E-Lang", b"krnln"), ("Delphi", b"Borland"), ("Go", b"Go buildinfo"), ("7zSFX", b"7z\xbc\xaf\x27\x1c"), ("RarSFX", b"Rar!\x1a\x07"), ("PureBasic-B2E", b"\xff\xff\xff\xff\x04\x00\x00\x00\xff\xff\xff\xff\x04\x00\x00\x00\xff\xff\xff\xff")]:
        if pat in raw: sigs.append(k)
    print(f"  Signatures: {sigs}")
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for e in pe.DIRECTORY_ENTRY_IMPORT[:12]:
            dll = e.dll.decode("latin1", "replace")
            fns = [i.name.decode("latin1", "replace") if i.name else f"ord_{i.ordinal}" for i in e.imports]
            print(f"  IMP {dll} ({len(fns)}): {', '.join(fns[:18])}")
    if hasattr(pe, "FileInfo") and pe.FileInfo:
        for fi in pe.FileInfo:
            for item in fi:
                if hasattr(item, "StringTable"):
                    for st in item.StringTable:
                        for k, v in st.entries.items():
                            print(f"  VER {k.decode('latin1','replace')}: {v.decode('latin1','replace')}")
    # Interesting strings
    kw = re.compile(rb"(http://|https://|PhysicalDrive|MBR|schtasks|reg add|taskkill|bcdedit|DisableTaskMgr|NtRaiseHardError|RtlAdjustPrivilege|NtSetInformationProcess|BitBlt|StretchBlt|PatBlt|CreateRemoteThread|WriteProcessMemory|VirtualAllocEx|URLDownload|WinExec|ShellExecute|cmd\.exe|powershell|miku|chuyin|electium|qbittorrent|heibao|edge|virus|trojan|ransom|password|mutex|CurrentVersion\\Run)", re.I)
    hits = []
    seen = set()
    for m in re.findall(rb"[\x20-\x7e]{6,}", raw):
        if kw.search(m):
            t = m.decode("latin1", "replace")[:130]
            if t not in seen:
                seen.add(t); hits.append(t)
    print(f"  Interesting ASCII ({len(hits)}, top 25):")
    for h in hits[:25]: print("   ", h)
    uhits = []
    useen = set()
    for m in re.findall(rb"(?:[\x20-\x7e]\x00){6,}", raw):
        t = m.decode("utf-16le", "replace")
        if kw.search(t.encode("latin1", "ignore")):
            t = t[:130]
            if t not in useen:
                useen.add(t); uhits.append(t)
    if uhits:
        print(f"  Interesting UTF-16LE ({len(uhits)}, top 20):")
        for h in uhits[:20]: print("   ", h)
