# -*- coding: utf-8 -*-
"""
06_analyze_elang.py - Static E-Language (易语言) user-code & constant-pool analyzer
for locker_unpacked.exe and scs_unpacked.dll.
Disassembles the beginning of .text (where E-Language places user subroutines),
checks which functions are VMP-redirected (jmp/call into .vmp0/.vmp1), and dumps
user-defined strings, E-Language window/form data, and DLL call tables.
"""
import os
import re
import struct
import sys
import pefile
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def analyze_elang(path: str):
    print("=" * 80)
    print(f"E-LANG STATIC ANALYSIS: {os.path.basename(path)}")
    raw = open(path, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase

    # Find .vmp0 / .vmp1 VA ranges if present
    vmp_ranges = []
    sec_map = {}
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        start = ib + s.VirtualAddress
        end = start + max(s.Misc_VirtualSize, s.SizeOfRawData)
        sec_map[name] = (start, end, s.get_data())
        if "vmp" in name.lower():
            vmp_ranges.append((name, start, end))

    text_start, text_end, text_data = sec_map[".text"]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    # Scan .text for VMP jumps/calls (E8/E9 targeting .vmp0/.vmp1)
    vmp_jumps = []
    if vmp_ranges:
        for off in range(0, len(text_data) - 5):
            op = text_data[off]
            if op in (0xE8, 0xE9):
                rel = struct.unpack_from("<i", text_data, off + 1)[0]
                va = text_start + off
                tgt = (va + 5 + rel) & 0xFFFFFFFF
                for vname, vs, ve in vmp_ranges:
                    if vs <= tgt < ve:
                        vmp_jumps.append((va, "call" if op == 0xE8 else "jmp", tgt, vname))
                        break
        print(f"[VMP Redirects in .text] total={len(vmp_jumps)}")
        for va, mnem, tgt, vname in vmp_jumps[:40]:
            print(f"  0x{va:08X}: {mnem:<4} 0x{tgt:08X} ({vname})")

    # Check E-Language krnln user-code boundary:
    # In E-Language static binaries, user code starts at .text+0 (0x401000 / 0x10001000).
    # Let's disassemble the first 0x1000 bytes of .text to find user functions & exports!
    print(f"\n[First 120 instructions of .text @ 0x{text_start:08X}]")
    for i, ins in enumerate(md.disasm(text_data[:0x600], text_start)):
        if i >= 120:
            break
        extra = ""
        if ins.mnemonic in ("call", "jmp") and ins.op_str.startswith("0x"):
            t = int(ins.op_str, 16)
            for vname, vs, ve in vmp_ranges:
                if vs <= t < ve:
                    extra = f"  ; --> {vname}!"
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{extra}")

    # Check exports specifically (e.g., scs @ 0x100013EE)
    if hasattr(pe, "DIRECTORY_ENTRY_EXPORT") and pe.DIRECTORY_ENTRY_EXPORT:
        for e in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            ename = e.name.decode("latin1", errors="replace") if e.name else f"ord_{e.ordinal}"
            eva = ib + e.address
            print(f"\n[Export '{ename}' @ 0x{eva:08X}]")
            eoff = eva - text_start
            if 0 <= eoff < len(text_data):
                for i, ins in enumerate(md.disasm(text_data[eoff:eoff + 0x100], eva)):
                    if i >= 40:
                        break
                    print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")

    # Dump E-Language user strings right at the beginning of .rdata / .data (before krnln boilerplate!)
    # In E-Lang, user constants are at the start of .rdata (0x0000..0x3000) or .data!
    for sname in (".rdata", ".data"):
        if sname not in sec_map:
            continue
        s_va, _, s_data = sec_map[sname]
        print(f"\n[User Strings at start of {sname} (first 0x4000 bytes)]")
        chunk = s_data[:0x4000]
        # Split on null bytes and decode printable ASCII or GBK
        pos = 0
        shown = 0
        while pos < len(chunk) and shown < 80:
            end = chunk.find(b"\x00", pos)
            if end == -1:
                break
            seg = chunk[pos:end]
            if len(seg) >= 3:
                try:
                    txt = seg.decode("gbk")
                    if all(32 <= ord(c) < 127 or "\u4e00" <= c <= "\u9fff" or c in "\r\n\t，。！？：；（）【】《》、" for c in txt):
                        print(f"  0x{s_va + pos:08X}: {txt!r}")
                        shown += 1
                except Exception:
                    pass
            pos = end + 1


if __name__ == "__main__":
    for fn in ["locker_unpacked.exe", "scs_unpacked.dll"]:
        p = os.path.join(r"T:\病毒分析\sample1\unpacked", fn)
        if os.path.exists(p):
            analyze_elang(p)
