# -*- coding: utf-8 -*-
import hashlib, os, re, sys, base64
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\彩虹猫+CMD+专业删C盘（加密）"
TARGET = os.path.join(BASE, "彩虹猫+CMD+专业删C盘.bat")

raw = open(TARGET, "rb").read()
print(f"FILE: {os.path.basename(TARGET)}")
print(f"Size: {len(raw):,} bytes")
print(f"MD5:    {hashlib.md5(raw).hexdigest()}")
print(f"SHA1:   {hashlib.sha1(raw).hexdigest()}")
print(f"SHA256: {hashlib.sha256(raw).hexdigest()}")
print(f"First 64 bytes hex: {raw[:64].hex()}")

# Try decoding
for enc in ("utf-8-sig", "gb18030", "latin1"):
    try:
        text = raw.decode(enc)
        print(f"Decoded as: {enc}, total chars={len(text)}, lines={text.count(chr(10))+1}")
        break
    except Exception:
        pass

lines = text.splitlines()
print("\n[First 40 lines (truncated to 160 chars)]")
for i, l in enumerate(lines[:40], 1):
    print(f"  L{i:04d}: {l[:160]}")

print("\n[Last 30 lines (truncated to 160 chars)]")
for i in range(max(1, len(lines)-29), len(lines)+1):
    print(f"  L{i:04d}: {lines[i-1][:160]}")

# Find dangerous commands / keywords
kw = re.compile(r"(certutil|powershell|reg\s+add|reg\s+delete|bcdedit|vssadmin|wbadmin|takeown|icacls|format\s|del\s|rd\s|rmdir|taskkill|shutdown|net\s+user|mbr|physicaldrive|start\s|cscript|wscript|mshta|bitsadmin|curl|wget|http|base64|echo\s+.*>>|echo\s+.*>|TVqQ)", re.I)
matches = []
for i, l in enumerate(lines, 1):
    if kw.search(l):
        matches.append((i, l[:180]))
print(f"\n[Keyword-matched lines: {len(matches)} (showing up to 60)]")
for i, l in matches[:60]:
    print(f"  L{i:04d}: {l}")

# Check for embedded Base64 PE (TVqQ) or large echo blocks
b64_blocks = re.findall(r"TVqQ[A-Za-z0-9+/=\s\r\n]{100,}", text)
print(f"\n[Embedded Base64 MZ/PE blocks: {len(b64_blocks)}]")
for idx, blk in enumerate(b64_blocks):
    clean = re.sub(r"[^A-Za-z0-9+/=]", "", blk)
    print(f"  Block {idx}: b64_len={len(clean)}")
