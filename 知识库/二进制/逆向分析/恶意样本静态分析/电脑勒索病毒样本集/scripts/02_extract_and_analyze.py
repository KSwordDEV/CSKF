# -*- coding: utf-8 -*-
import base64, hashlib, math, os, re, sys
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\电脑勒索病毒"
BAT = os.path.join(BASE, "DISK MURDERER 2.0.bat")
OUT = os.path.join(BASE, "unpacked")
os.makedirs(OUT, exist_ok=True)

text = open(BAT, "rb").read().decode("utf-8-sig", errors="replace")
lines = text.splitlines()

# Print all non-certificate lines
in_cert = False
cert_lines = []
script_lines = []
for i, l in enumerate(lines, 1):
    if "-----BEGIN CERTIFICATE-----" in l:
        in_cert = True
        continue
    if "-----END CERTIFICATE-----" in l:
        in_cert = False
        continue
    if in_cert:
        cert_lines.append(l.strip())
    else:
        script_lines.append((i, l))

print(f"Total script lines (excluding cert): {len(script_lines)}")
print("\n[Control flow / Labels / Set / If / Certutil / Echo prompts]")
for i, l in script_lines:
    s = l.strip()
    if not s: continue
    if (s.startswith(":") or re.search(r"(goto |if |set |certutil|start |call |rundll32|shutdown|taskkill|bcdedit|diskpart|mbr|password|pass|recover|decrypt|murder|echo )", s, re.I)):
        if not s.lower().startswith("reg add"):
            print(f"  L{i:04d}: {s[:160]}")

reg_lines = [l.strip() for _, l in script_lines if l.strip().lower().startswith("reg ")]
assoc_lines = [l.strip() for _, l in script_lines if l.strip().lower().startswith(("assoc ", "ftype "))]
print(f"\n[Summary counts] reg commands: {len(reg_lines)}, assoc/ftype commands: {len(assoc_lines)}")
for r in reg_lines[:15]:
    print("  REG:", r[:150])
print(f"  ... ({max(0, len(reg_lines)-15)} more reg commands)")

# Decode embedded PE
b64 = "".join(cert_lines)
pe_bytes = base64.b64decode(b64)
out_pe = os.path.join(OUT, "embedded_cert_payload.exe")
open(out_pe, "wb").write(pe_bytes)
print(f"\n[Embedded Certificate Payload] size={len(pe_bytes):,} B | MD5={hashlib.md5(pe_bytes).hexdigest()} | SHA256={hashlib.sha256(pe_bytes).hexdigest()}")
if pe_bytes[:2] == b"MZ":
    pe = pefile.PE(data=pe_bytes, fast_load=False)
    print(f"  PE Arch={'x64' if pe.FILE_HEADER.Machine==0x8664 else 'x86'} EP=0x{pe.OPTIONAL_HEADER.AddressOfEntryPoint:X} ImageBase=0x{pe.OPTIONAL_HEADER.ImageBase:X}")
    for s in pe.sections:
        nm = s.Name.rstrip(b"\x00").decode("latin1","replace")
        print(f"  SEC {nm:<8} VA=0x{s.VirtualAddress:08X} VS=0x{s.Misc_VirtualSize:08X} RS=0x{s.SizeOfRawData:08X}")
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for e in pe.DIRECTORY_ENTRY_IMPORT:
            dll = e.dll.decode("latin1","replace")
            fns = [imp.name.decode("latin1","replace") if imp.name else f"ord_{imp.ordinal}" for imp in e.imports]
            print(f"  IMP {dll}: {', '.join(fns[:20])}")
    strs = [s.decode("latin1","replace") for s in re.findall(rb"[\x20-\x7e]{6,}", pe_bytes)]
    print(f"  ASCII Strings ({len(strs)}, sample):")
    for s in strs[:40]:
        print(f"    {s[:140]}")
