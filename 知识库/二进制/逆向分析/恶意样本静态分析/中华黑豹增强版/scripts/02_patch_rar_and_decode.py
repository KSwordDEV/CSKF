# -*- coding: utf-8 -*-
import hashlib, os, re, subprocess, sys
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\中华黑豹增强版"
EXE = os.path.join(BASE, "中华黑豹增强版.exe")
OUT = os.path.join(BASE, "unpacked")
RAR_OUT = os.path.join(OUT, "rar_files")
SZ = r"C:\ProgramData\chocolatey\bin\7z.exe"
os.makedirs(RAR_OUT, exist_ok=True)

raw = open(EXE, "rb").read()
pe = pefile.PE(data=raw, fast_load=True)
ov_off = pe.get_overlay_data_start_offset()
ov = bytearray(raw[ov_off:])
print(f"Overlay @ 0x{ov_off:X}, size={len(ov):,} B, raw magic={bytes(ov[:7]).hex()}")
if ov[:4] == b"Ra\xaa!":
    ov[2] = 0x72  # Patch anti-extract 0xAA -> 'r' (Rar!)
    print("Patched byte[2]: 0xAA -> 0x72 ('r')")
rar_p = os.path.join(OUT, "patched_overlay.rar")
open(rar_p, "wb").write(ov)
r = subprocess.run([SZ, "x", "-y", "-bd", "-p", f"-o{RAR_OUT}", rar_p], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
print(f"7z extract rc={r.returncode}")

def decode_vbs(path):
    txt = open(path, "rb").read().decode("gb18030", errors="replace")
    m = re.search(r"array\(([^)]+)\)", txt, re.I)
    if not m: return ""
    out = bytearray()
    for n in [int(x.strip()) for x in m.group(1).split(",") if x.strip()]:
        if 0 <= n <= 255: out.append(n)
        else:
            u = n & 0xFFFF
            out.extend([(u >> 8) & 0xFF, u & 0xFF])
    return out.decode("gbk", errors="replace")

for fn in sorted(os.listdir(RAR_OUT)):
    fp = os.path.join(RAR_OUT, fn)
    if not os.path.isfile(fp): continue
    b = open(fp, "rb").read()
    print(f"  {fn:<22} {len(b):>10,} B  SHA256={hashlib.sha256(b).hexdigest()[:16]}...")
print("\n[1.vbs decoded]\n" + decode_vbs(os.path.join(RAR_OUT, "1.vbs")))
print("[3.vbs decoded (first 400 chars)]\n" + decode_vbs(os.path.join(RAR_OUT, "3.vbs"))[:400])
