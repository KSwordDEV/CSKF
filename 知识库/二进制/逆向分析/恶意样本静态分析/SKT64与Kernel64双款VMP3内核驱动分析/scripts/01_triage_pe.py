# -*- coding: utf-8 -*-
import hashlib
import json
import math
import os
import re
from pathlib import Path
import pefile

WORK_DIR = Path(r"T:\病毒分析\sample4\_work")
OUT_JSON = Path(r"T:\病毒分析\sample4\scripts\triage_summary.json")

TARGETS = [
    Path(r"T:\病毒分析\sample4\SKT64-Release.exe"),
    WORK_DIR / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64_Fast_1.0.2.4_Release.exe",
    WORK_DIR / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64Drv.vmp.sys",
]


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    ent = 0.0
    for c in counts:
        if c:
            p = c / n
            ent -= p * math.log2(p)
    return round(ent, 4)


def extract_strings(data: bytes):
    ascii_re = re.compile(rb"[\x20-\x7e]{5,200}")
    utf16_re = re.compile(rb"(?:[\x20-\x7e]\x00){5,200}")
    a_strs = [m.group(0).decode("ascii", "ignore") for m in ascii_re.finditer(data)]
    u_strs = [m.group(0).decode("utf-16le", "ignore") for m in utf16_re.finditer(data)]
    return a_strs, u_strs


def filter_interesting(strs):
    patterns = {
        "urls": re.compile(r"https?://[^\s\"'<>]{4,}", re.I),
        "ips": re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
        "devices": re.compile(r"(?:\\\\\.\\|\\Device\\|\\DosDevices\\|\\Driver\\|\\Registry\\)[^\s\"']{2,}", re.I),
        "pdbs": re.compile(r"[A-Za-z]:\\[^\r\n\"']+\.pdb\b", re.I),
        "paths": re.compile(r"(?:[A-Za-z]:\\|C:\\Windows\\|SystemRoot\\)[^\s\"']{3,}", re.I),
        "drivers_sys": re.compile(r"[A-Za-z0-9_\-\.]+\.sys\b", re.I),
        "keywords": re.compile(
            r"(?:Kernel64|SKT64|DeviceIoControl|CreateService|StartService|NtLoadDriver|ZwLoadDriver|"
            r"MmCopyVirtualMemory|PsLookupProcessByProcessId|ObRegisterCallbacks|PsSetCreateProcessNotify|"
            r"CmRegisterCallback|KeStackAttachProcess|MmMapIoSpace|ZwMapViewOfSection|SeDebugPrivilege|"
            r"ReadProcessMemory|WriteProcessMemory|VirtualAllocEx|CreateRemoteThread|"
            r"VMProtect|Themida|Enigma|Qt5|Qt6|ImGui|wxWidgets|MFC|EasyAntiCheat|BattlEye|ACE-BASE|vgk|TenProtect|"
            r"AntiCheat|Rootkit|Bypass|Inject|Hook|SSDT|IDT|EPT|VT-x|SVM|HVCI|DSE|PG|PatchGuard|"
            r"QQ|WeChat|Telegram|Discord|github|gitee|pan\.baidu|123pan|lanzou|aliyun|oss-cn|auth|login|license|vip|key|token)",
            re.I,
        ),
    }
    res = {k: [] for k in patterns}
    seen = {k: set() for k in patterns}
    for s in strs:
        for k, rx in patterns.items():
            for m in rx.findall(s):
                val = m if k != "keywords" else s[:160]
                if val not in seen[k]:
                    seen[k].add(val)
                    res[k].append(val)
    for k in res:
        res[k] = res[k][:120]
    return res


def analyze_pe(path: Path):
    raw = path.read_bytes()
    info = {
        "filename": path.name,
        "path": str(path),
        "size": len(raw),
        "md5": hashlib.md5(raw).hexdigest(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "file_entropy": shannon_entropy(raw),
    }
    pe = pefile.PE(data=raw, fast_load=False)
    info["machine"] = hex(pe.FILE_HEADER.Machine)
    info["timestamp"] = pe.FILE_HEADER.TimeDateStamp
    info["subsystem"] = pe.OPTIONAL_HEADER.Subsystem
    info["entry_point"] = hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
    info["image_base"] = hex(pe.OPTIONAL_HEADER.ImageBase)
    info["dll_characteristics"] = hex(pe.OPTIONAL_HEADER.DllCharacteristics)
    info["overlay_offset"] = pe.get_overlay_data_start_offset()
    info["overlay_size"] = (len(raw) - info["overlay_offset"]) if info["overlay_offset"] else 0

    # Sections
    secs = []
    for s in pe.sections:
        sname = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        sdata = s.get_data()
        secs.append({
            "name": sname,
            "va": hex(s.VirtualAddress),
            "vsize": s.Misc_VirtualSize,
            "raw_offset": hex(s.PointerToRawData),
            "raw_size": s.SizeOfRawData,
            "entropy": shannon_entropy(sdata),
            "chars": hex(s.Characteristics),
        })
    info["sections"] = secs

    # Imports
    imports = {}
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("latin1", "replace")
            funcs = []
            for imp in entry.imports:
                funcs.append(imp.name.decode("latin1", "replace") if imp.name else f"ord_{imp.ordinal}")
            imports[dll] = funcs
    info["imports_summary"] = {dll: {"count": len(fns), "sample": fns[:25]} for dll, fns in imports.items()}
    info["imports_full"] = imports

    # Exports
    exports = []
    if hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
        for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            exports.append({
                "ordinal": exp.ordinal,
                "rva": hex(exp.address),
                "name": exp.name.decode("latin1", "replace") if exp.name else None,
            })
    info["exports"] = exports[:100]

    # Debug / PDB
    pdbs = []
    if hasattr(pe, "DIRECTORY_ENTRY_DEBUG"):
        for dbg in pe.DIRECTORY_ENTRY_DEBUG:
            if hasattr(dbg, "entry") and hasattr(dbg.entry, "PdbFileName"):
                pdbs.append(dbg.entry.PdbFileName.rstrip(b"\x00").decode("utf-8", "replace"))
    info["pdb"] = pdbs

    # Security directory (Authenticode)
    sec_dir = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
    info["has_authenticode"] = sec_dir.VirtualAddress != 0 and sec_dir.Size > 0
    info["authenticode_size"] = sec_dir.Size

    # Version info
    ver_info = {}
    if hasattr(pe, "FileInfo"):
        for fi in pe.FileInfo:
            for item in fi:
                if item.Key == b"StringFileInfo":
                    for st in item.StringTable:
                        for k, v in st.entries.items():
                            ver_info[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
    info["version_info"] = ver_info

    # Resources summary
    rsrc_list = []
    if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
        for rtype in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            tname = str(rtype.name) if rtype.name else pefile.RESOURCE_TYPE.get(rtype.struct.Id, str(rtype.struct.Id))
            if hasattr(rtype, "directory"):
                for rid in rtype.directory.entries:
                    iname = str(rid.name) if rid.name else str(rid.struct.Id)
                    if hasattr(rid, "directory"):
                        for rlang in rid.directory.entries:
                            if hasattr(rlang, "data"):
                                d = pe.get_data(rlang.data.struct.OffsetToData, rlang.data.struct.Size)
                                rsrc_list.append({
                                    "type": tname,
                                    "id": iname,
                                    "size": rlang.data.struct.Size,
                                    "entropy": shannon_entropy(d),
                                    "magic": d[:8].hex(),
                                })
    info["resources"] = rsrc_list[:60]

    # Embedded MZ headers check (excluding offset 0)
    mz_hits = []
    pos = 0x400
    while True:
        idx = raw.find(b"MZ", pos)
        if idx == -1:
            break
        if idx + 0x40 < len(raw):
            e_lfanew = int.from_bytes(raw[idx + 0x3C : idx + 0x40], "little")
            if 0x40 <= e_lfanew <= 0x400 and idx + e_lfanew + 4 < len(raw):
                if raw[idx + e_lfanew : idx + e_lfanew + 4] == b"PE\x00\x00":
                    mz_hits.append(hex(idx))
        pos = idx + 2
        if len(mz_hits) >= 20:
            break
    info["embedded_pe_offsets"] = mz_hits

    a_strs, u_strs = extract_strings(raw)
    info["string_counts"] = {"ascii": len(a_strs), "utf16": len(u_strs)}
    info["interesting_strings"] = filter_interesting(a_strs + u_strs)

    pe.close()
    return info


def main():
    results = {}
    for t in TARGETS:
        print(f"Analyzing {t.name} ...")
        res = analyze_pe(t)
        results[t.name] = res
        print(f"  Size={res['size']} SHA256={res['sha256'][:16]}... Ent={res['file_entropy']} Auth={res['has_authenticode']}")
        print(f"  Sections: {[(s['name'], s['raw_size'], s['entropy']) for s in res['sections']]}")
        print(f"  Imports DLLs: {list(res['imports_summary'].keys())}")
        print(f"  PDB: {res['pdb']} | Embedded PEs: {res['embedded_pe_offsets']}")
        print(f"  VersionInfo: {res['version_info']}")
        print(f"  Devices: {res['interesting_strings']['devices'][:10]}")
        print(f"  URLs: {res['interesting_strings']['urls'][:10]}")
        print(f"  IPs: {res['interesting_strings']['ips'][:10]}")
        print(f"  Drivers(.sys): {res['interesting_strings']['drivers_sys'][:10]}")

    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved full triage JSON to {OUT_JSON}")


if __name__ == "__main__":
    main()
