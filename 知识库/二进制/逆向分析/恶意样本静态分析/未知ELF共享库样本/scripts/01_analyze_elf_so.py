# -*- coding: utf-8 -*-
import hashlib, math, os, re, struct, sys
import lief
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\未知文件（加密）"

def entropy(data):
    if not data: return 0.0
    freq = [0]*256
    for b in data: freq[b] += 1
    n = len(data)
    return -sum((c/n)*math.log2(c/n) for c in freq if c)

for fn in sorted(os.listdir(BASE)):
    fp = os.path.join(BASE, fn)
    if not os.path.isfile(fp) or not fn.endswith(".so"): continue
    raw = open(fp, "rb").read()
    print("=" * 70)
    print(f"FILE: {fn} | Size: {len(raw):,} B | Entropy: {entropy(raw):.3f}")
    print(f"MD5:    {hashlib.md5(raw).hexdigest()}")
    print(f"SHA256: {hashlib.sha256(raw).hexdigest()}")
    elf = lief.parse(fp)
    if elf:
        print(f"Arch: {elf.header.machine_type} | Class: {elf.header.identity_class} | Type: {elf.header.file_type}")
        print(f"Libraries (DT_NEEDED): {list(elf.libraries)}")
        exps = [s.name for s in elf.exported_functions][:20]
        print(f"Exported funcs ({len(list(elf.exported_functions))}): {exps}")
        jni = [s.name for s in elf.exported_functions if "Java_" in s.name or "JNI_" in s.name]
        print(f"JNI exports ({len(jni)}): {jni[:15]}")
    # Interesting strings
    strs = re.findall(rb"[\x20-\x7e]{8,}", raw)
    kw = re.compile(rb"(wechat|tencent|mmkv|silk|wmpf|wxa|xlog|http|https|socket|exec|system|/bin/sh|su\b|root|chmod|ptrace|frida|xposed|Android|clang|GCC)", re.I)
    hits = []
    seen = set()
    for s in strs:
        if kw.search(s):
            t = s.decode("latin1", errors="replace")[:120]
            if t not in seen:
                seen.add(t)
                hits.append(t)
    print(f"Interesting strings ({len(hits)}, top 15):")
    for h in hits[:15]:
        print(f"  {h}")
