# -*- coding: utf-8 -*-
"""
05_inspect_unpacked.py - Deep static inspection of unpacked locker_unpacked.exe and scs_unpacked.dll.
Checks sections, entropy, E-language signatures, ASCII/UTF-16/GBK strings,
embedded PE files, URLs, IPs, registry paths, file paths, and exports.
"""
import math
import os
import re
import sys
import pefile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

UNPACKED_DIR = r"T:\病毒分析\sample1\unpacked"


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    freq = [0] * 256
    for b in data:
        freq[b] += 1
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in freq if c)


def extract_gbk_strings(data: bytes, min_chars: int = 4):
    """Extract plausible GBK Chinese strings from binary data."""
    # Match sequences of GBK double-byte chars (0xB0-0xF7, 0xA1-0xFE) mixed with printable ASCII
    pat = re.compile(rb"(?:[\xb0-\xf7][\xa1-\xfe]|[\x20-\x7e]){6,}")
    out = []
    seen = set()
    for m in pat.finditer(data):
        raw = m.group(0)
        # Must contain at least 2 GBK chars
        if sum(1 for b in raw if b >= 0xB0) < 4:
            continue
        try:
            s = raw.decode("gbk")
        except Exception:
            continue
        # Filter out random gibberish: require mostly CJK unified ideographs or ASCII
        cjk = sum(1 for ch in s if "\u4e00" <= ch <= "\u9fff")
        if cjk >= min_chars and s not in seen:
            seen.add(s)
            out.append((m.start(), s[:140]))
    return out


def inspect_file(path: str):
    print("=" * 80)
    print(f"UNPACKED FILE: {os.path.basename(path)}")
    raw = open(path, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    print(f"Size: {len(raw):,} bytes | ImageBase: 0x{ib:08X} | EP RVA: 0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:08X}")
    print("\n[Sections]")
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        d = s.get_data()
        nz = sum(1 for b in d if b != 0)
        print(f"  {name:<10} VA=0x{s.VirtualAddress:08X} VSize=0x{s.Misc_VirtualSize:08X} RawSize=0x{s.SizeOfRawData:08X} NonZero={nz:,} Ent={shannon_entropy(d):.3f}")

    # Check embedded MZ / PE headers inside .rdata / .data / .vmp0
    print("\n[Embedded MZ/PE search]")
    idx = 0x1000
    found_mz = []
    while True:
        idx = raw.find(b"MZ", idx)
        if idx == -1:
            break
        if idx + 0x40 < len(raw):
            lfa = int.from_bytes(raw[idx + 0x3C:idx + 0x40], "little")
            if 0x40 <= lfa <= 0x400 and idx + lfa + 4 <= len(raw) and raw[idx + lfa:idx + lfa + 4] == b"PE\x00\x00":
                found_mz.append(idx)
        idx += 2
    print(f"  Embedded PE count: {len(found_mz)} -> {[hex(x) for x in found_mz[:20]]}")

    # Check E-language / krnln markers
    for m_name, m_bytes in [
        ("CNWTE (E-Lang)", b"CNWTE"),
        ("krnln", b"krnln"),
        ("GetNewSock", b"GetNewSock"),
        ("scs.dll", b"scs.dll"),
        ("HKEY_", b"HKEY_"),
        ("SOFTWARE\\", b"SOFTWARE\\"),
        ("http://", b"http://"),
        ("https://", b"https://"),
        ("PhysicalDrive", b"PhysicalDrive"),
        ("cmd.exe", b"cmd.exe"),
        ("powershell", b"powershell"),
        ("reg add", b"reg add"),
        ("schtasks", b"schtasks"),
        ("icacls", b"icacls"),
        ("cacls", b"cacls"),
        ("attrib", b"attrib"),
        ("netsh", b"netsh"),
        ("taskkill", b"taskkill"),
        ("vssadmin", b"vssadmin"),
        ("bcdedit", b"bcdedit"),
    ]:
        pos = raw.find(m_bytes)
        if pos != -1:
            ctx = raw[max(0, pos - 8):pos + 64].replace(b"\x00", b" ")
            print(f"  [Marker] {m_name} @ 0x{pos:X}: {ctx.decode('gbk', errors='replace')[:100]}")

    # Inspect .text + .rdata + .data (skip .vmp1 high-entropy noise)
    clean_region = bytearray()
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        if name in (".text", ".rdata", ".data", ".rsrc"):
            clean_region.extend(s.get_data())

    # URLs / IPs / Domains
    urls = set(re.findall(rb"https?://[A-Za-z0-9._:/?&=+%#-]{4,}", clean_region))
    ips = set(re.findall(rb"\b(?:\d{1,3}\.){3}\d{1,3}\b", clean_region))
    print(f"\n[URLs in clean sections] ({len(urls)})")
    for u in sorted(urls)[:30]:
        print(" ", u.decode("latin1", errors="replace"))
    print(f"[IPs in clean sections] ({len(ips)})")
    for ip in sorted(ips)[:30]:
        print(" ", ip.decode("latin1", errors="replace"))

    # GBK Chinese strings in .rdata + .data
    rdata_data = b""
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        if name in (".rdata", ".data"):
            rdata_data += s.get_data()
    gbk_strs = extract_gbk_strings(rdata_data, min_chars=3)
    print(f"\n[GBK Chinese Strings in .rdata/.data] ({len(gbk_strs)} found, showing up to 80)")
    for off, st in gbk_strs[:80]:
        print(f"  {st}")

    # Interesting ASCII strings in .rdata/.data
    asc = re.findall(rb"[\x20-\x7e]{6,}", rdata_data)
    kw = re.compile(rb"(\.exe|\.dll|\.sys|\.bat|\.vbs|\.ps1|\.ini|\.txt|\.dat|HKEY|SOFTWARE|CurrentVersion|Run|Winlogon|Policies|Explorer|cmd|powershell|taskkill|icacls|cacls|attrib|mkdir|rmdir|subst|mountvol|diskpart|PhysicalDrive|DeviceIoControl|CreateService|OpenSCManager|WriteProcessMemory|VirtualAllocEx|CreateRemoteThread|URLDownload|WinHttp|InternetOpen|socket|connect|send|recv|scs|lock|unlock|pass|key|aes|rc4|md5|sha|base64|mutex|admin|system32|appdata|temp|startup|desktop)", re.I)
    seen_a = set()
    matched_a = []
    for a in asc:
        if kw.search(a):
            txt = a.decode("latin1", errors="replace")[:120]
            if txt not in seen_a:
                seen_a.add(txt)
                matched_a.append(txt)
    print(f"\n[Interesting ASCII Strings in .rdata/.data] ({len(matched_a)} found, showing up to 80)")
    for a in matched_a[:80]:
        print(f"  {a}")


if __name__ == "__main__":
    for fn in ["locker_unpacked.exe", "scs_unpacked.dll"]:
        p = os.path.join(UNPACKED_DIR, fn)
        if os.path.exists(p):
            inspect_file(p)
