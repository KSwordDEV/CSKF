# -*- coding: utf-8 -*-
"""
01_triage.py - Static PE triage for T:\\病毒分析\\sample1
Strictly static analysis: hashes, PE headers, sections, entropy, imports, exports,
resources, TLS callbacks, overlays, digital signatures, and basic string/VMP profiling.
"""
import hashlib
import math
import os
import re
import struct
import sys
import pefile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = r"T:\病毒分析\sample1"
TARGETS = [
    "scs.dll",
    "健侠全粉丝专用.exe",
    "解锁和锁定磁盘和文件夹.exe",
]


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    freq = [0] * 256
    for b in data:
        freq[b] += 1
    n = len(data)
    ent = 0.0
    for c in freq:
        if c:
            p = c / n
            ent -= p * math.log2(p)
    return ent


def analyze_pe(path: str):
    print("=" * 80)
    print(f"FILE: {os.path.basename(path)}")
    raw = open(path, "rb").read()
    print(f"Size: {len(raw):,} bytes ({len(raw)/1024:.2f} KB)")
    print(f"MD5:    {hashlib.md5(raw).hexdigest()}")
    print(f"SHA1:   {hashlib.sha1(raw).hexdigest()}")
    print(f"SHA256: {hashlib.sha256(raw).hexdigest()}")

    try:
        pe = pefile.PE(data=raw, fast_load=False)
    except Exception as e:
        print(f"Not a valid PE: {e}")
        return

    arch = "x64 (AMD64)" if pe.FILE_HEADER.Machine == 0x8664 else (
        "x86 (I386)" if pe.FILE_HEADER.Machine == 0x14C else hex(pe.FILE_HEADER.Machine)
    )
    print(f"Arch: {arch} | TimeDateStamp: 0x{pe.FILE_HEADER.TimeDateStamp:08X} | Characteristics: 0x{pe.FILE_HEADER.Characteristics:04X}")
    print(f"ImageBase: 0x{pe.OPTIONAL_HEADER.ImageBase:X} | EntryPoint RVA: 0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X} (VA: 0x{pe.OPTIONAL_HEADER.ImageBase + pe.OPTIONAL_HEADER.AddressOfEntryPoint:X})")
    print(f"SizeOfImage: 0x{pe.OPTIONAL_HEADER.SizeOfImage:X} | Subsystem: {pe.OPTIONAL_HEADER.Subsystem} | DllCharacteristics: 0x{pe.OPTIONAL_HEADER.DllCharacteristics:04X}")

    # Sections
    print("\n[Sections]")
    print(f"  {'Name':<10} {'VirtAddr':<10} {'VirtSize':<10} {'RawOff':<10} {'RawSize':<10} {'Entropy':<8} {'Chars'}")
    ep_rva = pe.OPTIONAL_HEADER.AddressOfEntryPoint
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        ent = shannon_entropy(s.get_data())
        mark = " <-- EP" if s.VirtualAddress <= ep_rva < s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData) else ""
        print(f"  {name:<10} 0x{s.VirtualAddress:08X} 0x{s.Misc_VirtualSize:08X} 0x{s.PointerToRawData:08X} 0x{s.SizeOfRawData:08X} {ent:<8.3f} 0x{s.Characteristics:08X}{mark}")

    # Overlay
    overlay_off = pe.get_overlay_data_start_offset()
    if overlay_off is not None:
        ov = raw[overlay_off:]
        print(f"\n[Overlay] offset=0x{overlay_off:X}, size={len(ov):,} bytes, entropy={shannon_entropy(ov):.3f}, head={ov[:32].hex()}")

    # Security / Digital Signature
    sec_dir = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
    if sec_dir.VirtualAddress and sec_dir.Size:
        print(f"\n[Signature] offset=0x{sec_dir.VirtualAddress:X}, size={sec_dir.Size:,} bytes")

    # TLS Callbacks
    if hasattr(pe, "DIRECTORY_ENTRY_TLS") and pe.DIRECTORY_ENTRY_TLS:
        tls = pe.DIRECTORY_ENTRY_TLS.struct
        print(f"\n[TLS] AddressOfCallBacks=0x{tls.AddressOfCallBacks:X}")
        if tls.AddressOfCallBacks:
            cb_rva = tls.AddressOfCallBacks - pe.OPTIONAL_HEADER.ImageBase
            ptr_size = 8 if pe.FILE_HEADER.Machine == 0x8664 else 4
            fmt = "<Q" if ptr_size == 8 else "<I"
            cbs = []
            for i in range(16):
                try:
                    val = struct.unpack(fmt, pe.get_data(cb_rva + i * ptr_size, ptr_size))[0]
                except Exception:
                    break
                if val == 0:
                    break
                cbs.append(hex(val))
            print(f"  Callbacks: {cbs}")

    # Exports
    if hasattr(pe, "DIRECTORY_ENTRY_EXPORT") and pe.DIRECTORY_ENTRY_EXPORT:
        exps = pe.DIRECTORY_ENTRY_EXPORT.symbols
        print(f"\n[Exports] count={len(exps)}")
        for e in exps[:30]:
            nm = e.name.decode("latin1", errors="replace") if e.name else f"ord_{e.ordinal}"
            print(f"  ord={e.ordinal} rva=0x{e.address:08X} name={nm}")

    # Imports
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT") and pe.DIRECTORY_ENTRY_IMPORT:
        print(f"\n[Imports] DLL count={len(pe.DIRECTORY_ENTRY_IMPORT)}")
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("latin1", errors="replace")
            funcs = [
                (imp.name.decode("latin1", errors="replace") if imp.name else f"ord_{imp.ordinal}")
                for imp in entry.imports
            ]
            preview = ", ".join(funcs[:12]) + (f" ... (+{len(funcs)-12})" if len(funcs) > 12 else "")
            print(f"  {dll} ({len(funcs)}): {preview}")

    # Resources summary
    if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE") and pe.DIRECTORY_ENTRY_RESOURCE:
        print("\n[Resources]")
        for rt in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            tname = pefile.RESOURCE_TYPE.get(rt.struct.Id, str(rt.struct.Id)) if rt.name is None else str(rt.name)
            cnt = len(rt.directory.entries) if hasattr(rt, "directory") else 0
            print(f"  Type={tname} entries={cnt}")

    # Version info
    if hasattr(pe, "FileInfo") and pe.FileInfo:
        print("\n[VersionInfo]")
        for fi in pe.FileInfo:
            for item in fi:
                if hasattr(item, "StringTable"):
                    for st in item.StringTable:
                        for k, v in st.entries.items():
                            print(f"  {k.decode('latin1', errors='replace')}: {v.decode('latin1', errors='replace')}")

    # Interesting strings (ASCII & UTF-16LE)
    ascii_strs = re.findall(rb"[\x20-\x7e]{6,}", raw)
    interesting = []
    kw = re.compile(
        rb"(http|https|ftp|tcp|udp|\.exe|\.dll|\.sys|\.bat|\.ps1|cmd|powershell|reg |schtasks|vmp|VMProtect|krnln|scs\.dll|CreateProcess|VirtualAlloc|LoadLibrary|GetProcAddress|WinExec|ShellExecute|URLDownload|mutex|password|encrypt|decrypt|lock|unlock|disk|MBR|PhysicalDrive|UpX|Borland|Delphi|Qt|PyInstaller|AutoIt|NSIS)",
        re.I,
    )
    seen = set()
    for s in ascii_strs:
        if kw.search(s):
            txt = s.decode("latin1", errors="replace")[:120]
            if txt not in seen:
                seen.add(txt)
                interesting.append(txt)
    print(f"\n[Interesting ASCII Strings] ({len(interesting)} matched, showing up to 40)")
    for s in interesting[:40]:
        print(f"  {s}")

    # Check UTF-16LE strings
    u16_strs = re.findall(rb"(?:[\x20-\x7e]\x00){6,}", raw)
    u16_int = []
    seen16 = set()
    for s in u16_strs:
        txt = s.decode("utf-16le", errors="replace")
        if kw.search(txt.encode("latin1", errors="ignore")):
            txt = txt[:120]
            if txt not in seen16:
                seen16.add(txt)
                u16_int.append(txt)
    print(f"\n[Interesting UTF-16LE Strings] ({len(u16_int)} matched, showing up to 40)")
    for s in u16_int[:40]:
        print(f"  {s}")


if __name__ == "__main__":
    for name in TARGETS:
        p = os.path.join(BASE_DIR, name)
        if os.path.exists(p):
            analyze_pe(p)
