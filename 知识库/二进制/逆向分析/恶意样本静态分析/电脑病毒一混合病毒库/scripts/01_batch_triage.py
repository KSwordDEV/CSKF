import os, sys, re, math, hashlib, json
import pefile

TARGET_DIR = sys.argv[1]
OUT_JSON = sys.argv[2]

def ent_sample(b):
    if not b: return 0.0
    if len(b) > 262144:
        step = len(b) // 262144
        b = b[::step]
    freq = [0]*256
    for x in b: freq[x] += 1
    n = len(b)
    return -sum((c/n)*math.log2(c/n) for c in freq if c)

BEHAVIOR_LITERAL = [
    ("MBR/DiskWiper", [b"PhysicalDrive0", b"P\x00h\x00y\x00s\x00i\x00c\x00a\x00l\x00D\x00r\x00i\x00v\x00e", b"PhysicalDrive"]),
    ("BSOD/Critical", [b"NtRaiseHardError", b"RtlSetProcessIsCritical", b"RtlAdjustPrivilege", b"ZwRaiseHardError"]),
    ("GDI/AudioPrank", [b"BitBlt", b"StretchBlt", b"PatBlt", b"PlgBlt", b"waveOutOpen", b"mciSendString", b"DrawIcon"]),
    ("Lockout/RegHijack", [b"DisableTaskMgr", b"DisableRegistryTools", b"Image File Execution Options", b"Userinit", b"NoControlPanel"]),
    ("DestructiveCmd", [b"vssadmin", b"bcdedit", b"wbadmin", b"takeown", b"icacls", b"del /f"]),
    ("RAT/Backdoor/Net", [b"WSAStartup", b"InternetOpen", b"URLDownloadToFile", b"WinHttpOpen", b"HttpSendRequest"]),
    ("Inject/Hook", [b"VirtualAllocEx", b"WriteProcessMemory", b"CreateRemoteThread", b"SetWindowsHookEx", b"NtUnmapViewOfSection"]),
    ("Crypto/Ransom", [b"CryptEncrypt", b"CryptGenKey", b"BCryptEncrypt"]),
    ("Persistence", [b"CurrentVersion\\Run", b"schtasks", b"CreateService"]),
]

results = []
for root, dirs, files in os.walk(TARGET_DIR):
    if any(x in root for x in ["scripts", "unpacked"]): continue
    for fn in sorted(files):
        if fn.endswith((".md", ".json")): continue
        fp = os.path.join(root, fn)
        rel = os.path.relpath(fp, TARGET_DIR)
        with open(fp, "rb") as f:
            d = f.read()
        rec = {
            "rel": rel,
            "size": len(d),
            "md5": hashlib.md5(d).hexdigest(),
            "sha256": hashlib.sha256(d).hexdigest(),
            "entropy": round(ent_sample(d), 2),
        }
        if d[:2] == b"MZ":
            try:
                pe = pefile.PE(data=d, fast_load=True)
                pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DEBUG']])
                rec["type"] = "PE"
                rec["arch"] = "x64" if pe.FILE_HEADER.Machine == 0x8664 else ("x86" if pe.FILE_HEADER.Machine == 0x14c else hex(pe.FILE_HEADER.Machine))
                rec["dotnet"] = bool(pe.OPTIONAL_HEADER.DATA_DIRECTORY[14].VirtualAddress)
                rec["signed"] = bool(pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].VirtualAddress)
                secs = [s.Name.rstrip(b'\x00').decode('latin1','replace') for s in pe.sections]
                rec["sections"] = secs
                packers = []
                if any("UPX" in s for s in secs) or b"UPX!" in d[:4096]: packers.append("UPX")
                if any("nsp" in s.lower() for s in secs): packers.append("NsPack")
                if any("vmp" in s.lower() for s in secs): packers.append("VMProtect")
                if any("aspack" in s.lower() for s in secs): packers.append("ASPack")
                if b"NullsoftInst" in d: packers.append("NSIS")
                if b"Inno Setup" in d: packers.append("InnoSetup")
                if b"Rar!\x1a\x07" in d: packers.append("WinRAR-SFX")
                if b"MEI\x0c\x0b\x0a\x0b\x0e" in d: packers.append("PyInstaller")
                if b"krnln.fnr" in d or b"krnln.fne" in d or b".ecode" in d: packers.append("E-Language")
                if b"MSVBVM60.DLL" in d or b"MSVBVM60.dll" in d: packers.append("VB6")
                if b"Borland" in d or b"Delphi" in d or "CODE" in secs: packers.append("Delphi")
                if rec["dotnet"]: packers.append(".NET")
                rec["packers"] = packers
                if hasattr(pe, 'DIRECTORY_ENTRY_DEBUG'):
                    for dbg in pe.DIRECTORY_ENTRY_DEBUG:
                        if hasattr(dbg.entry, 'PdbFileName'):
                            rec["pdb"] = dbg.entry.PdbFileName.rstrip(b'\x00').decode('utf-8','replace')
                            break
            except Exception as e:
                rec["type"] = f"PE_ERR:{e}"
        elif d[:4] == b"\x7fELF":
            rec["type"] = "ELF"
            ei_class = "64-bit" if d[4] == 2 else "32-bit"
            e_mach = int.from_bytes(d[18:20], "little")
            mach_map = {3: "x86", 40: "ARM", 62: "x86_64", 183: "AArch64"}
            rec["arch"] = f"{ei_class} {mach_map.get(e_mach, hex(e_mach))}"
        elif d[:4] == b"PK\x03\x04":
            rec["type"] = "ZIP/APK"
        else:
            rec["type"] = "OTHER/SCRIPT"
        rec["tags"] = [tname for tname, lits in BEHAVIOR_LITERAL if any(lit in d for lit in lits)]
        results.append(rec)

with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"=== {os.path.basename(TARGET_DIR)}: {len(results)} files ===")
for r in results:
    pk = ",".join(r.get("packers", [])) or r.get("type", "?")
    tg = ",".join(r.get("tags", [])) or "-"
    pdb = f" | pdb={os.path.basename(r['pdb'])}" if r.get("pdb") else ""
    print(f"  {r['rel']:50s} | {r['size']:9d} B | {r.get('arch','-'):11s} | {pk:16s} | ent={r['entropy']:.2f} | {tg}{pdb}")
