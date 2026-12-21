import hashlib
import json
import math
import os
import re
import struct
import sys
from collections import Counter
from datetime import datetime, timezone

try:
    import pefile
except ImportError:
    pefile = None

RAW_DIR = r"T:\病毒分析\sample3\raw"
OUT_JSON = r"T:\病毒分析\sample3\scripts\triage_summary.json"


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    total = len(data)
    return -sum((c / total) * math.log2(c / total) for c in counts.values())


def extract_pdb_paths(data: bytes):
    found = re.findall(rb"[A-Za-z]:\\[^\x00-\x1f\"<>|*?\r\n]{3,200}\.pdb", data, re.IGNORECASE)
    return sorted(set(x.decode("utf-8", errors="ignore") for x in found))[:10]


def extract_interesting_strings(data: bytes, filename: str):
    # Limit scanning on huge >10MB known miners to avoid huge output, but still scan for pools/urls/wallets
    urls = sorted(set(m.decode("ascii", "ignore") for m in re.findall(rb"(?:https?|stratum\+tcp|stratum\+ssl|wss?)://[^\x00-\x20\"'<>\\]{4,160}", data)))
    # UTF-16LE URLs
    urls_u16 = []
    for m in re.findall(rb"(?:h\x00t\x00t\x00p\x00(?:s\x00)?:\x00/\x00/\x00[^\x00]{4,200})", data):
        pass
    # Better UTF-16LE string extraction for files <= 10MB
    u16_urls = []
    ips = sorted(set(m.decode("ascii", "ignore") for m in re.findall(rb"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b", data)))
    ips = [ip for ip in ips if not ip.startswith(("0.", "127.", "255.", "1.0.", "2.0.", "3.0.", "4.0.", "5.0.", "6.0.", "10.0.0."))]

    # Check markers
    markers = []
    for pat, label in [
        (b"Go build ID:", "Go"),
        (b"runtime.main", "Go"),
        (b"rustc/", "Rust"),
        (b"UPX0", "UPX"),
        (b"UPX1", "UPX"),
        (b".vmp0", "VMProtect"),
        (b".themida", "Themida"),
        (b"PyInstaller", "PyInstaller"),
        (b"MEI\x0c\x0b\x0a\x0b\x0e", "PyInstaller"),
        (b"ScreenConnect", "ScreenConnect"),
        (b"bzminer", "BzMiner"),
        (b"lolMiner", "lolMiner"),
        (b"SRBMiner", "SRBMiner"),
        (b"xmrig", "XMRig"),
        (b"XMRig", "XMRig"),
        (b"WinRing0", "WinRing0"),
        (b"stratum", "Stratum"),
        (b"schtasks", "schtasks"),
        (b"powershell", "PowerShell"),
        (b"Windows Defender", "Defender"),
        (b"Add-MpPreference", "DefenderExclusion"),
        (b"ExclusionPath", "DefenderExclusion"),
        (b"RunServices", "RegistryRun"),
        (b"CurrentVersion\\Run", "RegistryRun"),
        (b"Taskmgr", "AntiTaskmgr"),
        (b"ProcessHacker", "AntiAnalysis"),
        (b"procexp", "AntiAnalysis"),
    ]:
        if pat in data:
            markers.append(label)
    return {
        "urls": urls[:20],
        "ips": ips[:20],
        "markers": sorted(set(markers)),
    }


def analyze_pe(path: str):
    with open(path, "rb") as f:
        data = f.read()

    info = {
        "filename": os.path.basename(path),
        "size": len(data),
        "md5": hashlib.md5(data).hexdigest(),
        "sha1": hashlib.sha1(data).hexdigest(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "entropy": round(shannon_entropy(data), 4),
        "pdb_paths": extract_pdb_paths(data),
        "strings": extract_interesting_strings(data, os.path.basename(path)),
    }

    if pefile is None:
        info["pe_error"] = "pefile not installed"
        return info

    try:
        pe = pefile.PE(data=data, fast_load=False)
        machine = pe.FILE_HEADER.Machine
        arch = {0x14C: "x86", 0x8664: "x64", 0xAA64: "ARM64"}.get(machine, hex(machine))
        ts = pe.FILE_HEADER.TimeDateStamp
        try:
            ts_str = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        except Exception:
            ts_str = str(ts)

        sections = []
        for s in pe.sections:
            sname = s.Name.rstrip(b"\x00").decode("latin1", errors="ignore")
            sdata = s.get_data()
            sections.append({
                "name": sname,
                "vsize": s.Misc_VirtualSize,
                "rsize": s.SizeOfRawData,
                "entropy": round(shannon_entropy(sdata), 3),
                "chars": hex(s.Characteristics),
            })

        is_dotnet = False
        if len(pe.OPTIONAL_HEADER.DATA_DIRECTORY) > 14:
            clr = pe.OPTIONAL_HEADER.DATA_DIRECTORY[14]
            if clr.VirtualAddress != 0 and clr.Size != 0:
                is_dotnet = True

        imports = {}
        if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
            for entry in pe.DIRECTORY_ENTRY_IMPORT:
                dll = entry.dll.decode("latin1", errors="ignore")
                funcs = []
                for imp in entry.imports:
                    if imp.name:
                        funcs.append(imp.name.decode("latin1", errors="ignore"))
                    else:
                        funcs.append(f"ord_{imp.ordinal}")
                imports[dll] = funcs

        exports = []
        if hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
            for exp in pe.DIRECTORY_ENTRY_EXPORT.symbols:
                name = exp.name.decode("latin1", errors="ignore") if exp.name else f"ord_{exp.ordinal}"
                exports.append(name)

        ver_info = {}
        if hasattr(pe, "FileInfo"):
            for fi in pe.FileInfo:
                for entry in fi:
                    if hasattr(entry, "StringTable"):
                        for st in entry.StringTable:
                            for k, v in st.entries.items():
                                ver_info[k.decode("utf-8", "ignore")] = v.decode("utf-8", "ignore")

        overlay_offset = pe.get_overlay_data_start_offset()
        overlay_size = (len(data) - overlay_offset) if overlay_offset is not None else 0

        info["pe"] = {
            "arch": arch,
            "is_dll": bool(pe.is_dll()),
            "is_driver": bool(pe.OPTIONAL_HEADER.Subsystem == 1),
            "subsystem": pe.OPTIONAL_HEADER.Subsystem,
            "timestamp": ts_str,
            "timestamp_raw": ts,
            "entry_point": hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint),
            "image_base": hex(pe.OPTIONAL_HEADER.ImageBase),
            "is_dotnet": is_dotnet,
            "sections": sections,
            "import_dlls": list(imports.keys()),
            "import_count": sum(len(v) for v in imports.values()),
            "export_count": len(exports),
            "exports_sample": exports[:20],
            "version_info": ver_info,
            "overlay_size": overlay_size,
        }
        pe.close()
    except Exception as e:
        info["pe_error"] = str(e)

    return info


def main():
    results = []
    for name in sorted(os.listdir(RAW_DIR)):
        p = os.path.join(RAW_DIR, name)
        if os.path.isfile(p):
            results.append(analyze_pe(p))

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"Analyzed {len(results)} files -> {OUT_JSON}")
    print("-" * 120)
    for r in results:
        pe = r.get("pe", {})
        arch = pe.get("arch", "?")
        dotnet = ".NET" if pe.get("is_dotnet") else "Native"
        ts = pe.get("timestamp", "?")
        orig = pe.get("version_info", {}).get("OriginalFilename", "")
        prod = pe.get("version_info", {}).get("ProductName", "")
        mk = ",".join(r["strings"]["markers"])
        print(f"{r['filename']:<44} | {r['size']:>10} B | {arch:<3} | {dotnet:<6} | ent={r['entropy']:.2f} | {ts} | {orig} ({prod}) | [{mk}]")


if __name__ == "__main__":
    main()
