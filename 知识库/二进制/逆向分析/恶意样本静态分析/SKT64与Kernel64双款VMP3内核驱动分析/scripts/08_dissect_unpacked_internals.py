# -*- coding: utf-8 -*-
import re
import struct
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

WORK = Path(r"T:\病毒分析\sample4\_work")


def find_embedded_pes(data: bytes, label: str):
    hits = []
    pos = 0x1000
    while True:
        idx = data.find(b"MZ", pos)
        if idx == -1:
            break
        if idx + 0x40 < len(data):
            e_lf = int.from_bytes(data[idx + 0x3C : idx + 0x40], "little")
            if 0x40 <= e_lf <= 0x400 and idx + e_lf + 4 < len(data):
                if data[idx + e_lf : idx + e_lf + 4] == b"PE\x00\x00":
                    hits.append(hex(idx))
        pos = idx + 2
    print(f"[{label}] Embedded PE headers (excluding 0): {hits}")


def dissect_driver(path: Path):
    print(f"\n==================== DISSECTING {path.name} ====================")
    raw = path.read_bytes()
    find_embedded_pes(raw, path.name)

    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    secs = {}
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        secs[sn] = (s.VirtualAddress, s.Misc_VirtualSize, s.get_data())

    # 1. Count functions in .pdata (RUNTIME_FUNCTION: 12 bytes each: BeginRVA, EndRVA, UnwindRVA)
    if ".pdata" in secs:
        pva, pvsz, pdata = secs[".pdata"]
        funcs = []
        for off in range(0, min(pvsz, len(pdata)) - 12, 12):
            b, e, u = struct.unpack_from("<III", pdata, off)
            if b and e > b:
                funcs.append((b, e))
        print(f"[.pdata] Total RUNTIME_FUNCTION entries: {len(funcs)}")
        if funcs:
            init_funcs = [f for f in funcs if ".text" in secs and f[0] >= secs["INIT"][0]] if "INIT" in secs else []
            print(f"  INIT functions ({len(init_funcs)}): {[(hex(ib+b), hex(ib+e), e-b) for b, e in init_funcs[:15]]}")

    # 2. Dump strings from .rdata + .data + INIT with offsets
    for sn in (".rdata", ".data", "INIT"):
        if sn not in secs:
            continue
        sva, svsz, sd = secs[sn]
        a_hits = [(m.start(), m.group(0).decode("ascii", "ignore")) for m in re.finditer(rb"[\x20-\x7e]{6,160}", sd)]
        u_hits = [(m.start(), m.group(0).decode("utf-16le", "ignore")) for m in re.finditer(rb"(?:[\x20-\x7e]\x00){5,160}", sd)]
        # Filter out Zydis/disassembler mnemonic noise (short lowercase instruction names)
        interesting = []
        for off, s in a_hits + u_hits:
            if len(s) >= 8 and not re.fullmatch(r"[a-z0-9_]{6,16}", s):
                interesting.append((hex(ib + sva + off), s))
        print(f"\n[{sn}] High-signal strings ({len(interesting)}, showing up to 80):")
        for va, s in interesting[:80]:
            print(f"  {va}: {s}")

    # 3. Disassemble key privileged/IOCTL sites in .text
    if ".text" in secs:
        tva, tvsz, tsd = secs[".text"]
        md = Cs(CS_ARCH_X86, CS_MODE_64)

        def show_pattern(name, pat, limit=6):
            matches = [m.start() for m in re.finditer(pat, tsd)]
            print(f"\n[.text] Pattern '{name}': {len(matches)} hits (showing up to {limit})")
            for off in matches[:limit]:
                s0 = max(0, off - 24)
                chunk = tsd[s0 : min(len(tsd), off + 32)]
                print(f"  --- around RVA {hex(tva + off)} (VA {hex(ib + tva + off)}) ---")
                for ins in md.disasm(chunk, ib + tva + s0):
                    mark = ">>>" if ins.address == ib + tva + off else "   "
                    print(f"  {mark} {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")

        show_pattern("vmcall (0F 01 C1)", rb"\x0f\x01\xc1", limit=4)
        show_pattern("wrmsr (0F 30)", rb"\x0f\x30", limit=6)
        show_pattern("cli + mov cr0 (FA ... 0F 22 C0)", rb"\xfa.{0,24}\x0f\x22\xc0", limit=4)
        show_pattern("IOCTL 0xC8FFC448", re.escape(struct.pack("<I", 0xC8FFC448)), limit=2)
        show_pattern("IOCTL 0x00220400", re.escape(struct.pack("<I", 0x00220400)), limit=2)

    pe.close()


if __name__ == "__main__":
    dissect_driver(WORK / "SKT64_unpacked.sys")
    dissect_driver(WORK / "Kernel64Drv_unpacked.sys")
