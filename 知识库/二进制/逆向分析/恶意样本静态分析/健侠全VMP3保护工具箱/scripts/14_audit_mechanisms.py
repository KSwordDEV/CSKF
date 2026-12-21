# -*- coding: utf-8 -*-
"""
14_audit_mechanisms.py - Audit all critical mechanisms in jianxiaquan_unpacked.exe
and inspect the crash point in scs_full_oep.dll tracing.
1. Dump 0x005EC000..0x005EDE00 user strings (system repair / bat scripts / commands).
2. Find all xrefs in .text to key strings (anti-VM/dbg, DisallowRun, .ppp\, exefile,
   shutdow, scs.dll, f5wf4sf2sw, NtRenameKey, RegisterShellHookWindow).
3. Inspect 0x104294C0..0x10429520 in scs_full_oep.dll.
"""
import struct
import sys
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

JXQ_PATH = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"
STR_TXT = r"T:\病毒分析\sample1\unpacked\jianxiaquan_strings_full.txt"
SCS_PATH = r"T:\病毒分析\sample1\unpacked\scs_full_oep.dll"


def main():
    lines = open(STR_TXT, encoding="utf-8").readlines()
    print("=== [1] USER STRINGS 0x005EC000 .. 0x005EDE00 (Commands / Scripts / System Actions) ===")
    shown = 0
    for ln in lines:
        va_s, val_s = ln.split("\t", 1)
        va = int(va_s, 16)
        if 0x005EC000 <= va < 0x005EDE00:
            val = eval(val_s.strip())
            if len(val) >= 3:
                print(f"  0x{va:08X}: {val[:140]!r}")
                shown += 1
                if shown >= 120:
                    print("  ... (truncated at 120)")
                    break

    # 2. Scan .text (0x1000..0x1E5000) of jianxiaquan_unpacked.exe for 32-bit immediate xrefs
    raw = open(JXQ_PATH, "rb").read()
    text = raw[0x1000:0x1E5000]
    ib = 0x00400000
    targets = {
        "OllyDBG.EXE": 0x005F390D,
        "vmtoolsd.exe": 0x005F394D,
        "HRSword.exe": 0x005F397C,
        "DisallowRun": 0x005EF673,
        "DisallowRun\\": 0x005EF6D8,
        "shutdow": 0x005EF784,
        "\\scs.dll": 0x005EF7BF,
        "exefile": 0x005F3ACD + 2,  # '1@exefile' -> 'exefile' at +2
        ".ppp\\": 0x005F3AD7,
        "f5wf4sf2sw": 0x005F325E,
        "w8x56s9w2x3f4s": 0x005F3269,
        "weiyun_url_cjk": 0x005F1BE4,
        "weiyun_dec_blob": 0x005F130A,
        "VMware": 0x005F0C47,
        "一键解毒": 0x005EF0BA,
        "结束所有非系统进程": 0x005EF2A8,
    }
    print("\n=== [2] .text XREFS TO CRITICAL STRINGS ===")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    for name, tva in targets.items():
        pat = struct.pack("<I", tva)
        offs = []
        idx = 0
        while True:
            idx = text.find(pat, idx)
            if idx == -1:
                break
            offs.append(ib + 0x1000 + idx)
            idx += 1
        print(f"  {name:<20} (0x{tva:08X}): {len(offs)} xrefs -> {[hex(x) for x in offs[:8]]}")

    # Also check xrefs in .vmp0 (0x380000..0x27EC000) for a couple of key targets!
    vmp0 = raw[0x380000:0x27EC000]
    print("\n=== [3] .vmp0 DIRECT IMM XREFS (sample check) ===")
    for name in ("OllyDBG.EXE", "DisallowRun", "shutdow", "\\scs.dll", "weiyun_url_cjk", ".ppp\\"):
        tva = targets[name]
        pat = struct.pack("<I", tva)
        cnt = vmp0.count(pat)
        print(f"  {name:<20} in .vmp0: {cnt} direct occurrences")

    # 4. Disassemble around the OllyDBG.EXE and .ppp\ and DisallowRun xrefs if found in .text!
    for name in ("OllyDBG.EXE", "DisallowRun", ".ppp\\", "f5wf4sf2sw"):
        tva = targets[name]
        idx = text.find(struct.pack("<I", tva))
        if idx != -1:
            va = ib + 0x1000 + idx
            print(f"\n--- Disasm around {name} xref @ 0x{va:08X} ---")
            start = max(0, idx - 0x40)
            for ins in md.disasm(text[start:idx + 0x60], ib + 0x1000 + start):
                mark = "  <===" if ins.address <= va < ins.address + ins.size else ""
                print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{mark}")

    # 5. Inspect scs_full_oep.dll around 0x104294EE
    scs_raw = open(SCS_PATH, "rb").read()
    print("\n=== [4] scs_full_oep.dll around 0x104294EE ===")
    off = 0x4294D0
    for ins in md.disasm(scs_raw[off:off + 0x40], 0x10000000 + off):
        mark = "  <=== CRASH" if ins.address == 0x104294EE else ""
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{mark}")


if __name__ == "__main__":
    main()
