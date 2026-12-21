import os, re, math, hashlib
import pefile

BASE = r"T:\病毒分析\免杀远控 样本"

def ent(b):
    if not b: return 0.0
    freq = [0]*256
    for x in b: freq[x] += 1
    n = len(b)
    return -sum((c/n)*math.log2(c/n) for c in freq if c)

print("=== 1. Inventory & Build Matrix ===")
rows = []
for root, dirs, files in os.walk(BASE):
    if any(x in root for x in ["scripts", "unpacked"]): continue
    for fn in sorted(files):
        fp = os.path.join(root, fn)
        rel = os.path.relpath(fp, BASE)
        with open(fp, "rb") as f:
            d = f.read()
        md5 = hashlib.md5(d).hexdigest()
        sha = hashlib.sha256(d).hexdigest()
        if fn.endswith(".txt"):
            print(f"[TXT] {rel} ({len(d)} B) MD5={md5}: {d.decode('utf-8','replace').strip()!r}")
            continue
        if d[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            # MSI
            sa = [m.group().decode('ascii','ignore') for m in re.finditer(rb'[\x20-\x7e]{6,}', d)]
            msi_hits = [s for s in sa if any(k in s.lower() for k in [".exe", "cmd", "http", "service", "soft", "install", "custom", "msi"])]
            print(f"[MSI] {rel} ({len(d)} B) MD5={md5} SHA256={sha}")
            print(f"      MSI strings sample: {list(dict.fromkeys(msi_hits))[:20]}")
            continue
        if d[:2] != b"MZ":
            print(f"[OTHER] {rel} ({len(d)} B) MD5={md5}")
            continue
        pe = pefile.PE(data=d, fast_load=True)
        arch = "x64" if pe.FILE_HEADER.Machine == 0x8664 else "x86"
        secs = [s.Name.rstrip(b'\x00').decode('latin1','replace') for s in pe.sections]
        is_upx = any("UPX" in s for s in secs) or (b"UPX!" in d[:4096])
        go_ver = re.search(rb'go1\.\d+(?:\.\d+)?', d)
        has_buildinfo = b"\xff Go buildinf:" in d
        has_pclntab = any(m in d for m in [b"\xf1\xff\xff\xff\x00\x00", b"\xf0\xff\xff\xff\x00\x00"])
        # Check garble (no main.main or runtime.main obfuscated, or go.buildid stripped)
        has_main_sym = b"main.main" in d
        subsys = "GUI" if pe.OPTIONAL_HEADER.Subsystem == 2 else "CUI"
        print(f"  {rel:38s} | {len(d):9d} B | {arch} {subsys} | UPX={str(is_upx):5s} | Go={go_ver.group().decode() if go_ver else 'obf/unk':8s} | main.main={str(has_main_sym):5s} | secs={','.join(secs)} | MD5={md5}")

print("\n=== 2. Deep Dive on Unobfuscated / Debug Go Builds ===")
for target in [r"build_v1_base.exe", r"build_v9_console_debug.exe", r"v2\soft.exe", r"新版\final_v1_base.exe"]:
    fp = os.path.join(BASE, target)
    if not os.path.exists(fp): continue
    with open(fp, "rb") as f:
        d = f.read()
    print(f"\n--- {target} ({len(d)} B) ---")
    # Source .go files
    go_files = sorted(set(m.group().decode('utf-8','ignore') for m in re.finditer(rb'[A-Za-z]:/[^\x00\r\n"<>|]{3,120}\.go', d)))
    # Filter non-stdlib (not Go/src or pkg/mod)
    user_go = [g for g in go_files if "/src/" not in g and "/pkg/mod/" not in g]
    print(f"  User .go source paths ({len(user_go)}): {user_go[:25]}")
    # main.* symbols
    main_syms = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'main\.[A-Za-z0-9_.\(\)\*]{2,80}', d)))
    print(f"  main.* symbols ({len(main_syms)}):")
    for s in main_syms[:60]:
        print("   ", s)
    # IPs, URLs, domains, ports
    urls = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'(?:https?|wss?|tcp)://[A-Za-z0-9._:/\-\?&=%]{4,120}', d)))
    ips = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?\b', d)))
    # filter obvious non-C2 IPs (0.0.0.0, 127.0.0.1, 255.255.255.255, 8.8.8.8, etc.)
    ips = [ip for ip in ips if not ip.startswith(("0.", "255.", "224.", "1.2.3.", "2.5.4.", "1.3.6.", "2.16.840."))]
    print(f"  URLs ({len(urls)}): {[u for u in urls if 'golang' not in u and 'github.com/go' not in u and 'w3.org' not in u][:25]}")
    print(f"  IPs ({len(ips)}): {ips[:25]}")
