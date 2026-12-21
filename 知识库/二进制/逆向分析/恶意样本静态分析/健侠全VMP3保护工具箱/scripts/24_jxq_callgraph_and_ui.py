# -*- coding: utf-8 -*-
"""
24_jxq_callgraph_and_ui.py - Deep static dissection of:
1. E-Language GUI / window / button definitions in .rdata (around 0x005FF000..0x00615000)
2. Exact CryptCreateHash Algid & caller at 0x0049F4B1..0x0049F940
3. Exact WMI queries & SendARP usage at 0x004C3281..0x004C4950
4. Exact NtRenameKey & CreateProcessW & TerminateProcess call chains
5. Complete catalog of ALL .rdata strings belonging to functional modules
   (System Repair, Virus Removal, Process Killer, Startup Manager, Registry, Network, Auth)
Zero host OS execution — pure static binary analysis.
"""
import re
import struct
import sys
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

UNPACKED_EXE = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"
IB = 0x00400000


def main():
    raw = open(UNPACKED_EXE, "rb").read()
    pe = pefile.PE(data=raw, fast_load=True)
    sec_map = {}
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        sec_map[name] = (
            IB + s.VirtualAddress,
            IB + s.VirtualAddress + s.Misc_VirtualSize,
            s.PointerToRawData,
            s.SizeOfRawData,
        )

    def va_to_off(va):
        for name, (v0, v1, p0, psz) in sec_map.items():
            if v0 <= va < v0 + psz:
                return p0 + (va - v0)
        return None

    def read_cstr_va(va, maxlen=200):
        off = va_to_off(va)
        if off is None:
            return None
        nul = raw.find(b"\x00", off, min(len(raw), off + maxlen))
        if nul < 0 or nul == off:
            return None
        b = raw[off:nul]
        if any(c < 0x20 and c not in (9, 10, 13) for c in b):
            return None
        try:
            s = b.decode("gbk")
            if sum(1 for ch in s if ch.isprintable()) >= len(s) * 0.8:
                return s
        except Exception:
            pass
        return None

    md = Cs(CS_ARCH_X86, CS_MODE_32)
    r_v0, r_v1, r_p0, r_psz = sec_map[".rdata"]

    # 1. Inspect CryptCreateHash Algid at 0x0049F690..0x0049F710
    print("=== 1. CryptCreateHash (0x0049F690..0x0049F715) ===")
    off = va_to_off(0x0049F690)
    for ins in md.disasm(raw[off:off + 0x85], 0x0049F690):
        print(f"  0x{ins.address:08X}: {ins.mnemonic:8s} {ins.op_str}")

    # 2. Inspect WMI & SendARP strings in .rdata around WMI / SELECT / root\cimv2
    print("\n=== 2. WMI / Hardware / Network Strings in .rdata ===")
    rdata = raw[r_p0:r_p0 + r_psz]
    for pat in [b"SELECT ", b"Win32_", b"ROOT\\CIMV2", b"root\\cimv2", b"WbemScripting", b"arp", b"MAC"]:
        for m in re.finditer(re.escape(pat), rdata, re.I):
            va = r_v0 + m.start()
            # Walk back to null
            s0 = rdata.rfind(b"\x00", max(0, m.start() - 120), m.start()) + 1
            s1 = rdata.find(b"\x00", m.start(), min(len(rdata), m.start() + 200))
            if s1 > s0:
                try:
                    txt = rdata[s0:s1].decode("gbk", errors="replace")
                    if len(txt) <= 180 and sum(1 for c in txt if c.isprintable()) >= len(txt) * 0.75:
                        print(f"  0x{r_v0 + s0:08X}: {txt!r}")
                except Exception:
                    pass

    # 3. Extract ALL UI button/menu/window titles from E-Language GUI section in .rdata (0x005FE000..0x00618000)
    print("\n=== 3. E-Language GUI Resource Buttons & Windows (0x005FE000..0x00618000) ===")
    gui_start = va_to_off(0x005FE000)
    gui_end = va_to_off(0x00618000)
    gui_bytes = raw[gui_start:gui_end]
    # Find printable GBK Chinese strings (at least 2 CJK chars)
    seen = set()
    ui_items = []
    pos = 0
    while pos < len(gui_bytes):
        if gui_bytes[pos] >= 0x81 or 0x20 <= gui_bytes[pos] < 0x7F:
            end = gui_bytes.find(b"\x00", pos, min(len(gui_bytes), pos + 120))
            if end > pos + 3:
                chunk = gui_bytes[pos:end]
                if not any(c < 0x20 for c in chunk):
                    try:
                        s = chunk.decode("gbk")
                        cjk = sum(1 for ch in s if "\u4e00" <= ch <= "\u9fff")
                        if cjk >= 2 and sum(1 for ch in s if ch.isprintable()) == len(s):
                            if s not in seen and "宋体" not in s and "微软雅黑" not in s:
                                seen.add(s)
                                ui_items.append((0x005FE000 + pos, s))
                    except Exception:
                        pass
                pos = end + 1
                continue
        pos += 1
    print(f"  Found {len(ui_items)} unique Chinese UI labels/buttons/titles:")
    for va, s in ui_items[:120]:
        print(f"    0x{va:08X}: {s}")

    # 4. Find all function pointers into .text or .vmp0 inside E-Language event table!
    # Look for E-Language static program header (magic 0x03007319)
    print("\n=== 4. E-Language Program Header & Event Handler Map ===")
    for magic_name, magic in [("E-Lang 0x03007319", b"\x19\x73\x00\x03"), ("E-Lang 0x04007319", b"\x19\x73\x00\x04"), ("CNWTE", b"CNWTE")]:
        idx = raw.find(magic)
        print(f"  {magic_name}: offset={hex(idx) if idx >= 0 else 'not found'}")


if __name__ == "__main__":
    main()
