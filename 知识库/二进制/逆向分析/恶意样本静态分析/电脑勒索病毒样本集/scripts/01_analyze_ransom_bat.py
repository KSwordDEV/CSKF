# -*- coding: utf-8 -*-
import hashlib, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\电脑勒索病毒"
for fn in sorted(os.listdir(BASE)):
    fp = os.path.join(BASE, fn)
    if not os.path.isfile(fp): continue
    raw = open(fp, "rb").read()
    print("=" * 70)
    print(f"FILE: {fn} | Size: {len(raw):,} B")
    print(f"MD5:    {hashlib.md5(raw).hexdigest()}")
    print(f"SHA256: {hashlib.sha256(raw).hexdigest()}")

txt_p = os.path.join(BASE, "锁机电脑病毒翻译.txt")
if os.path.exists(txt_p):
    print("\n[锁机电脑病毒翻译.txt]")
    print(open(txt_p, "rb").read().decode("utf-8-sig", errors="replace")[:2500])

bat_p = os.path.join(BASE, "DISK MURDERER 2.0.bat")
raw = open(bat_p, "rb").read()
text = raw.decode("utf-8-sig", errors="replace")
lines = text.splitlines()
print(f"\n[DISK MURDERER 2.0.bat] lines={len(lines)}")
print("[First 40 lines]")
for i, l in enumerate(lines[:40], 1):
    print(f"  L{i:04d}: {l[:160]}")
print("[Last 30 lines]")
for i in range(max(1, len(lines)-29), len(lines)+1):
    print(f"  L{i:04d}: {lines[i-1][:160]}")

kw = re.compile(r"(certutil|powershell|reg\s|bcdedit|vssadmin|takeown|icacls|format|del\s|rd\s|taskkill|shutdown|net\s+user|password|pass|key|encrypt|cipher|diskpart|mbr|physicaldrive|TVqQ|echo\s+.*>|vbs|ps1|exe|dll)", re.I)
matches = [(i, l[:180]) for i, l in enumerate(lines, 1) if kw.search(l)]
print(f"\n[Keyword-matched lines: {len(matches)} (showing up to 60)]")
for i, l in matches[:60]:
    print(f"  L{i:04d}: {l}")
