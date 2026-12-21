# -*- coding: utf-8 -*-
"""
08_analyze_scs_dll.py - Deep static analysis of scs_unpacked.dll:
1. Inspect E-Language header, DLL import table, and user constants in .rdata/.data.
2. Disassemble user code region 0x10001000..0x10001600 and identify VMP entries.
3. Inspect the VMP0 VM entry @ 0x10191898 and check if scs() is pure algorithm/crypto or calls system APIs.
"""
import base64
import os
import re
import struct
import sys
import pefile
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PATH = r"T:\病毒分析\sample1\unpacked\scs_unpacked.dll"


def main():
    raw = open(PATH, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase

    # 1. Decode the Base64 string we found at 0x1007C314
    b64_str = b"aj7OFTk4bxTB7Q0O1DfEXwR99BLDHnYOMhPFNThj1Q8="
    dec = base64.b64decode(b64_str)
    print(f"[Base64 @ 0x1007C314] {b64_str.decode()} -> len={len(dec)}, hex={dec.hex()}")

    # 2. Dump all printable strings in .rdata (0x7B000..0x8E000) that aren't standard CRT/MFC
    rdata_off = 0x7B000
    rdata_sz = 0x1278E
    rdata = raw[rdata_off:rdata_off + rdata_sz]
    print("\n[All notable ASCII/GBK strings in .rdata 0x1007B000..0x1007D500]")
    pos = 0
    while pos < min(0x2500, len(rdata)):
        end = rdata.find(b"\x00", pos)
        if end == -1:
            break
        seg = rdata[pos:end]
        if len(seg) >= 3:
            try:
                txt = seg.decode("gbk")
                if all(32 <= ord(c) < 127 or "\u4e00" <= c <= "\u9fff" or c in "\r\n\t，。！？：；（）【】《》、\\/:._-+= " for c in txt):
                    print(f"  0x{ib + rdata_off + pos:08X}: {txt!r}")
            except Exception:
                pass
        pos = end + 1

    # 3. Search for E-Language user DLL commands in .rdata
    # In E-Lang static compile, DLL names & func names appear near the support library GUIDs
    print("\n[Search for .dll strings in .rdata/.data]")
    for m in re.finditer(rb"[A-Za-z0-9_.-]+\.(?:dll|exe|sys|drv)\x00", raw[0x7B000:0xB0000], re.I):
        va = ib + 0x7B000 + m.start()
        print(f"  0x{va:08X}: {m.group(0)[:-1].decode('latin1', errors='replace')}")

    # 4. Disassemble 0x10001380 .. 0x10001560 (around export 'scs' @ 0x100013EE and helper thunks)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    print("\n[Disassembly 0x100013A0 .. 0x10001520]")
    for ins in md.disasm(raw[0x13A0:0x1520], ib + 0x13A0):
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")

    # 5. Check what 0x100010B8 -> 0x10191898 looks like in .vmp0
    print("\n[VMP0 target of 0x100010B8 -> 0x10191898]")
    voff = 0x191898
    for i, ins in enumerate(md.disasm(raw[voff:voff + 0x80], ib + voff)):
        if i >= 25:
            break
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")

    # 6. Check Original Import Table in .rdata!
    # Search for KERNEL32.dll / USER32.dll / WS2_32.dll etc. in .rdata
    print("\n[Original Import Strings in .rdata 0x1007B000..0x1008D78E]")
    for m in re.finditer(rb"(?:KERNEL32|USER32|ADVAPI32|WS2_32|WININET|WINHTTP|SHELL32|NTDLL|CRYPT32|WTSAPI32|URLMON)\.dll", rdata, re.I):
        va = ib + rdata_off + m.start()
        ctx = rdata[max(0, m.start()-40):m.start()+80].replace(b"\x00", b"|")
        print(f"  0x{va:08X}: {ctx.decode('latin1', errors='replace')}")


if __name__ == "__main__":
    main()
