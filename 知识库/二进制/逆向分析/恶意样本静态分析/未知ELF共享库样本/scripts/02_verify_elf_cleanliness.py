# -*- coding: utf-8 -*-
import hashlib, math, os, re, struct, sys
import lief
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\未知文件（加密）"
DANGER_SYMS = {"system", "popen", "execve", "execl", "execlp", "execvp", "fork", "vfork", "ptrace", "socket", "connect", "bind", "listen", "sendto", "recvfrom", "chmod", "chown"}

for fn in sorted(os.listdir(BASE)):
    fp = os.path.join(BASE, fn)
    if not os.path.isfile(fp) or not fn.endswith(".so"): continue
    raw = open(fp, "rb").read()
    print("=" * 72)
    print(f"FILE: {fn} | Size: {len(raw):,} B | SHA256: {hashlib.sha256(raw).hexdigest()}")
    elf = lief.ELF.parse(list(raw))
    if not elf:
        print("  Failed to parse ELF")
        continue
    print(f"  Class={elf.header.identity_class} Machine={elf.header.machine_type} Entry=0x{elf.header.entrypoint:X}")
    print(f"  DT_NEEDED: {list(elf.libraries)}")
    imp_names = {s.name for s in elf.imported_functions}
    exp_names = [s.name for s in elf.exported_functions]
    danger_hits = sorted(imp_names & DANGER_SYMS)
    jni_hits = [x for x in exp_names if x.startswith(("Java_", "JNI_"))]
    init_sec = elf.get_section(".init_array")
    init_sz = init_sec.size if init_sec else 0
    comment_sec = elf.get_section(".comment")
    comment_txt = bytes(comment_sec.content).replace(b"\x00", b" ").decode("latin1", errors="replace").strip() if comment_sec else ""
    print(f"  Exported funcs: {len(exp_names)} | JNI exports: {len(jni_hits)} | .init_array size: {init_sz} B")
    print(f"  Dangerous POSIX imports hit: {danger_hits}")
    if comment_txt:
        print(f"  Compiler .comment: {comment_txt[:160]}")
    if jni_hits:
        print(f"  Sample JNI exports: {jni_hits[:8]}")
    # Check URLs / IPs / shell paths
    urls = sorted(set(m.decode("latin1") for m in re.findall(rb"https?://[A-Za-z0-9._:/?=&%-]{6,}", raw)))
    ips = sorted(set(m.decode("latin1") for m in re.findall(rb"\b(?:\d{1,3}\.){3}\d{1,3}\b", raw)))
    print(f"  URLs: {urls[:5]} | IP-like strings: {ips[:5]}")
