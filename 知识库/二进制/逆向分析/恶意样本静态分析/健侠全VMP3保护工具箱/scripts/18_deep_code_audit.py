# -*- coding: utf-8 -*-
"""
18_deep_code_audit.py - Deep static code & resource audit of jianxiaquan_unpacked.exe and scs_unpacked.dll:
1. Disassemble key un-virtualized functions in jianxiaquan_unpacked.exe:
   - NtRenameKey @ 0x004EB9E0 (exefile / .ppp\ context)
   - CreateProcessW @ 0x004EB1DA
   - SendARP @ 0x004C36C7
   - ShellExecuteW @ 0x00447280
   - RegSetValueExA @ 0x0041E72C
   - TerminateProcess callers @ 0x00403658, 0x0048B67E
2. Scan .rsrc and .data of jianxiaquan_unpacked.exe for embedded PEs, batch/PS scripts, and URLs.
3. Inspect VMP0 VM entry/dispatcher architecture in scs_unpacked.dll (0x10191898 -> 0x100B1098)
   and jianxiaquan_unpacked.exe.
"""
import re
import struct
import sys
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

JXQ_PATH = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"
SCS_PATH = r"T:\病毒分析\sample1\unpacked\scs_unpacked.dll"
IB_JXQ = 0x00400000
IB_SCS = 0x10000000


def read_cstr(raw: bytes, ib: int, va: int) -> str:
    off = va - ib
    if 0 <= off < len(raw):
        end = raw.find(b"\x00", off, min(len(raw), off + 256))
        if end > off:
            s = raw[off:end]
            if len(s) >= 2 and all(b >= 0x20 or b in (9, 10, 13) or b >= 0x80 for b in s):
                return s.decode("gbk", errors="replace")
    return ""


def disasm_range(raw: bytes, ib: int, start_va: int, end_va: int, title: str, max_ins: int = 90):
    print(f"\n=== {title} (0x{start_va:08X} .. 0x{end_va:08X}) ===")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    off = start_va - ib
    for i, ins in enumerate(md.disasm(raw[off:end_va - ib], start_va)):
        if i >= max_ins:
            print("  ... (truncated)")
            break
        note = ""
        if "0x5" in ins.op_str or "0x6" in ins.op_str:
            for tok in re.findall(r"0x[0-9a-fA-F]+", ins.op_str):
                v = int(tok, 16)
                if 0x005E6000 <= v < 0x006F6000:
                    s = read_cstr(raw, ib, v)
                    if s:
                        note += f" ; {s[:80]!r}"
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{note}")


def main():
    raw = open(JXQ_PATH, "rb").read()

    # 1. Disassemble high-risk API call sites in .text
    disasm_range(raw, IB_JXQ, 0x004EB8E0, 0x004EBA80, "[1] NtRenameKey Caller Context", max_ins=80)
    disasm_range(raw, IB_JXQ, 0x004EB120, 0x004EB260, "[2] CreateProcessW Caller Context", max_ins=70)
    disasm_range(raw, IB_JXQ, 0x004C3640, 0x004C3740, "[3] SendARP Caller Context", max_ins=60)
    disasm_range(raw, IB_JXQ, 0x00447200, 0x00447320, "[4] ShellExecuteW Caller Context", max_ins=60)
    disasm_range(raw, IB_JXQ, 0x0041E6B0, 0x0041E7B0, "[5] RegSetValueExA Caller Context", max_ins=60)
    disasm_range(raw, IB_JXQ, 0x0048B620, 0x0048B700, "[6] TerminateProcess Caller Context @ 0x48B67E", max_ins=50)

    # 2. Check where exefile / .ppp\ strings (0x005F3AC0..0x005F3B50) are referenced
    print("\n=== [7] Xrefs to exefile / .ppp\\ / shutdow / DisallowRun / scs.dll ===")
    targets = [
        ("DisallowRun", 0x005EF673),
        ("shutdow", 0x005EF784),
        ("\\scs.dll", 0x005EF7BF),
        ("p6sYF3QcKXHe6pA", 0x005EF7C9),
        ("exefile", 0x005F3ACD),
        (".ppp\\", 0x005F3ADF),
        ("解毒完毕", 0x005F3B00),
        ("VMware", 0x005F0C47),
        ("OllyDBG.EXE", 0x005F3860),
    ]
    for name, va in targets:
        # locate exact va by searching bytes in .rdata
        pat_b = name.encode("gbk")
        p = raw.find(pat_b, 0x1E6000, 0x2F6000)
        if p != -1:
            exact_va = IB_JXQ + p
            # search .text (0x1000..0x1E6000) and .vmp0 (0x380000..0x27EC000) for exact_va
            t_hits = [IB_JXQ + m.start() for m in re.finditer(re.escape(struct.pack("<I", exact_va)), raw[0x1000:0x1E6000])]
            v_hits = [IB_JXQ + 0x380000 + m.start() for m in re.finditer(re.escape(struct.pack("<I", exact_va)), raw[0x380000:0x27EC000])]
            print(f"  {name:<16} @ 0x{exact_va:08X} -> .text xrefs={len(t_hits)} {[hex(x) for x in t_hits[:4]]}, .vmp0 xrefs={len(v_hits)}")

    # 3. Search .rsrc (0x05082000..) and .data (0x002F6000..0x00380000) for embedded scripts or PEs
    print("\n=== [8] Embedded Scripts / PEs / URLs in .rdata, .data, .rsrc ===")
    for sec_name, s_off, e_off in [(".data", 0x2F6000, 0x380000), (".rsrc", 0x5082000, len(raw))]:
        chunk = raw[s_off:e_off]
        mz_hits = [IB_JXQ + s_off + m.start() for m in re.finditer(rb"MZ\x90\x00", chunk)]
        bat_hits = [IB_JXQ + s_off + m.start() for m in re.finditer(rb"@echo|powershell|reg add|taskkill|netsh", chunk, re.I)]
        url_hits = re.findall(rb"https?://[A-Za-z0-9._/~:?#&=%+-]{6,100}", chunk)
        print(f"  {sec_name}: MZ_PE={len(mz_hits)} {[hex(x) for x in mz_hits[:5]]}, script_kw={len(bat_hits)}, urls={len(url_hits)}")
        for u in sorted(set(url_hits))[:10]:
            print(f"    URL: {u.decode('latin1', errors='replace')}")

    # Also dump full text of embedded batch/powershell commands in .rdata around '修复家庭版组策略' or 'Get-AppXPackage'
    for kw in [b"@echo off", b"Get-AppXPackage", b"gpedit.msc", b"DisallowRun"]:
        p = raw.find(kw, 0x1E6000, 0x2F6000)
        if p != -1:
            end = raw.find(b"\x00", p, p + 1024)
            txt = raw[p:end].decode("gbk", errors="replace")
            print(f"  [.rdata {kw.decode()} @ 0x{IB_JXQ + p:08X}]: {txt[:300]!r}")

    # 4. Inspect VMP0 VM entry in scs_unpacked.dll (0x10191898 -> 0x100B1098)
    scs_raw = open(SCS_PATH, "rb").read()
    disasm_range(scs_raw, IB_SCS, 0x100B1098, 0x100B1160, "[9] scs.dll VMP0 VM Entry Prologue @ 0x100B1098", max_ins=50)


if __name__ == "__main__":
    main()
