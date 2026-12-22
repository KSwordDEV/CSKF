# -*- coding: utf-8 -*-
import hashlib
import json
import math
import re
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

SAMPLE4 = Path(r"T:\病毒分析\sample4")
WORK = SAMPLE4 / "_work"
SKT_EXE = SAMPLE4 / "SKT64-Release.exe"
K64_EXE = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64_Fast_1.0.2.4_Release.exe"
K64_SYS = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64Drv.vmp.sys"


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return round(-sum((c / n) * math.log2(c / n) for c in counts if c), 4)


def inspect_resources_and_extract_pe(pe_path: Path, out_prefix: str):
    raw = pe_path.read_bytes()
    pe = pefile.PE(data=raw, fast_load=False)
    print(f"\n=== Resources of {pe_path.name} ===")
    extracted = []
    if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
        for rtype in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            tname = str(rtype.name) if rtype.name else pefile.RESOURCE_TYPE.get(rtype.struct.Id, str(rtype.struct.Id))
            if not hasattr(rtype, "directory"):
                continue
            for rid in rtype.directory.entries:
                iname = str(rid.name) if rid.name else str(rid.struct.Id)
                if not hasattr(rid, "directory"):
                    continue
                for rlang in rid.directory.entries:
                    if not hasattr(rlang, "data"):
                        continue
                    size = rlang.data.struct.Size
                    rva = rlang.data.struct.OffsetToData
                    data = pe.get_data(rva, size)
                    if size >= 10240 or data[:2] == b"MZ" or data[:4] in (b"PK\x03\x04", b"7z\xbc\xaf"):
                        print(f"  [{tname}/{iname}] size={size} ent={entropy(data)} magic={data[:8].hex()}")
                    if data[:2] == b"MZ" and size > 4096:
                        out_file = WORK / f"{out_prefix}_rsrc_{tname}_{iname}.bin"
                        out_file.write_bytes(data)
                        extracted.append(out_file)
                        print(f"    -> Extracted embedded PE to {out_file.name} (sha256={hashlib.sha256(data).hexdigest()})")
    pe.close()
    return extracted


def find_iat_thunks(pe: pefile.PE, target_apis: set):
    """Return map {api_name: [iat_va, ...]}"""
    ib = pe.OPTIONAL_HEADER.ImageBase
    found = {}
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            for imp in entry.imports:
                if imp.name:
                    name = imp.name.decode("latin1", "replace")
                    if name in target_apis:
                        found.setdefault(name, []).append(imp.address)
    return found


def find_rip_refs_to_va(pe: pefile.PE, target_vas: dict):
    """Scan .text for FF 15 disp32 (call [rip+disp32]) or 48 8B .. / FF 25 targeting IAT VAs."""
    ib = pe.OPTIONAL_HEADER.ImageBase
    va_to_api = {}
    for api, vas in target_vas.items():
        for va in vas:
            va_to_api[va] = api

    text_sec = None
    for s in pe.sections:
        if s.Name.rstrip(b"\x00") == b".text":
            text_sec = s
            break
    if not text_sec:
        return {}

    code = text_sec.get_data()
    base_va = ib + text_sec.VirtualAddress
    hits = {api: [] for api in target_vas}

    # Fast scan for FF 15 (call qword ptr [rip+disp32]) and FF 25 (jmp qword ptr [rip+disp32])
    n = len(code)
    for i in range(n - 6):
        b0 = code[i]
        if b0 == 0xFF and code[i + 1] in (0x15, 0x25):
            disp = int.from_bytes(code[i + 2 : i + 6], "little", signed=True)
            target = base_va + i + 6 + disp
            if target in va_to_api:
                hits[va_to_api[target]].append((base_va + i, i))
    return hits, text_sec, code, base_va


def extract_ioctls_from_exe(pe_path: Path):
    print(f"\n=== IOCTL & Network/Service API Xrefs in {pe_path.name} ===")
    pe = pefile.PE(str(pe_path), fast_load=False)
    apis = {
        "DeviceIoControl",
        "CreateServiceW", "CreateServiceA", "StartServiceW", "StartServiceA",
        "WinHttpOpen", "WinHttpConnect", "WinHttpOpenRequest",
        "InternetOpenW", "InternetOpenA", "InternetOpenUrlW", "InternetOpenUrlA",
        "URLDownloadToFileW", "URLDownloadToFileA",
        "connect", "WSAConnect", "getaddrinfo", "GetAddrInfoW",
        "NtLoadDriver", "ZwLoadDriver",
    }
    thunks = find_iat_thunks(pe, apis)
    print("  Found IAT APIs:", {k: [hex(v) for v in vs] for k, vs in thunks.items()})
    hits, text_sec, code, base_va = find_rip_refs_to_va(pe, thunks)
    for api, locs in hits.items():
        if locs:
            print(f"  {api}: {len(locs)} call/jmp sites (sample VAs: {[hex(x[0]) for x in locs[:8]]})")

    # Disassemble 48 bytes before each DeviceIoControl call to extract EDX (dwIoControlCode)
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    ioctls = set()
    for va, off in hits.get("DeviceIoControl", []):
        start = max(0, off - 64)
        chunk = code[start : off + 6]
        insns = list(md.disasm(chunk, base_va + start))
        # Look backwards for mov edx, imm32
        for ins in reversed(insns):
            if ins.mnemonic == "mov" and ins.op_str.startswith("edx, 0x"):
                try:
                    val = int(ins.op_str.split(", ")[1], 16)
                    if val >= 0x10000:
                        ioctls.add((val, hex(va)))
                        break
                except Exception:
                    pass
    unique_codes = sorted(set(x[0] for x in ioctls))
    print(f"  Extracted {len(unique_codes)} unique static IOCTL codes from DeviceIoControl call sites:")
    for c in unique_codes[:80]:
        dev_type = (c >> 16) & 0xFFFF
        access = (c >> 14) & 0x3
        func = (c >> 2) & 0xFFF
        method = c & 0x3
        print(f"    0x{c:08X}  (DevType=0x{dev_type:04X}, Access={access}, Func=0x{func:03X}, Method={method})")
    if len(unique_codes) > 80:
        print(f"    ... ({len(unique_codes) - 80} more)")
    pe.close()


def dump_all_urls_and_domains(pe_path: Path):
    raw = pe_path.read_bytes()
    ascii_s = [m.group(0).decode("ascii", "ignore") for m in re.finditer(rb"[\x20-\x7e]{6,220}", raw)]
    utf16_s = [m.group(0).decode("utf-16le", "ignore") for m in re.finditer(rb"(?:[\x20-\x7e]\x00){6,220}", raw)]
    all_s = ascii_s + utf16_s

    url_rx = re.compile(r"https?://[^\s\"'<>|]+", re.I)
    dom_rx = re.compile(r"\b[a-z0-9][a-z0-9\-]{1,40}\.(?:com|cn|net|org|io|top|xyz|cc|me|ru|vip|club|icu|shop|info|gov|edu)\b", re.I)
    urls = sorted(set(m for s in all_s for m in url_rx.findall(s)))
    doms = sorted(set(m.lower() for s in all_s for m in dom_rx.findall(s)))
    print(f"\n=== All URLs in {pe_path.name} ({len(urls)}) ===")
    for u in urls:
        print(" ", u)
    print(f"=== All Domains in {pe_path.name} ({len(doms)}) ===")
    for d in doms:
        print(" ", d)


def main():
    skt_extracted = inspect_resources_and_extract_pe(SKT_EXE, "SKT64")
    k64_extracted = inspect_resources_and_extract_pe(K64_EXE, "Kernel64")

    extract_ioctls_from_exe(SKT_EXE)
    extract_ioctls_from_exe(K64_EXE)

    dump_all_urls_and_domains(SKT_EXE)
    dump_all_urls_and_domains(K64_EXE)


if __name__ == "__main__":
    main()
