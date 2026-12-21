# -*- coding: utf-8 -*-
"""
07_deobf_locker.py - Deobfuscate junk-code (花指令) in locker_unpacked.exe
and disassemble all E-Language user subroutines with string & API resolution.
"""
import os
import re
import struct
import sys
import pefile
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

IN_PATH = r"T:\病毒分析\sample1\unpacked\locker_unpacked.exe"
OUT_PATH = r"T:\病毒分析\sample1\unpacked\locker_deobf.exe"


def deobf_region(buf: bytearray, start_off: int, end_off: int) -> int:
    """Replace common E-Language junk-code patterns with NOPs."""
    patched = 0
    i = start_off
    while i < end_off:
        # Pattern 1: stc; jb +1; <1 junk byte> (F9 72 01 XX)
        if i + 4 <= end_off and buf[i:i+3] == b"\xF9\x72\x01":
            buf[i:i+4] = b"\x90" * 4
            patched += 1
            i += 4
            continue
        # Pattern 2: clc; jae +1; <1 junk byte> (F8 73 01 XX)
        if i + 4 <= end_off and buf[i:i+3] == b"\xF8\x73\x01":
            buf[i:i+4] = b"\x90" * 4
            patched += 1
            i += 4
            continue
        # Pattern 3: clc; clc; jae +1; <1 junk byte> (F8 F8 73 01 XX)
        if i + 5 <= end_off and buf[i:i+4] == b"\xF8\xF8\x73\x01":
            buf[i:i+5] = b"\x90" * 5
            patched += 1
            i += 5
            continue
        # Pattern 4: jmp +1; <1 junk byte> (EB 01 XX)
        if i + 3 <= end_off and buf[i:i+2] == b"\xEB\x01":
            buf[i:i+3] = b"\x90" * 3
            patched += 1
            i += 3
            continue
        # Pattern 5: call $+5; add dword ptr [esp], N; ret; <N-5 junk bytes>
        # E8 00 00 00 00 83 04 24 NN C3
        if i + 10 <= end_off and buf[i:i+8] == b"\xE8\x00\x00\x00\x00\x83\x04\x24" and buf[i+9] == 0xC3:
            skip = buf[i+8]
            total = 5 + skip
            if 10 <= total <= 20 and i + total <= end_off:
                buf[i:i+total] = b"\x90" * total
                patched += 1
                i += total
                continue
        # Pattern 6: jz/jnz pair to same target (74 03 75 01 XX or 75 03 74 01 XX)
        if i + 5 <= end_off and buf[i:i+4] in (b"\x74\x03\x75\x01", b"\x75\x03\x74\x01"):
            buf[i:i+5] = b"\x90" * 5
            patched += 1
            i += 5
            continue
        i += 1
    return patched


def read_gbk_at_va(img: bytes, ib: int, va: int):
    off = va - ib
    if 0 <= off < len(img):
        end = img.find(b"\x00", off, min(len(img), off + 256))
        if end > off:
            raw = img[off:end]
            try:
                s = raw.decode("gbk")
                if len(s) >= 1 and all(32 <= ord(c) < 127 or "\u4e00" <= c <= "\u9fff" or c in "\r\n\t，。！？：；（）【】《》、\\/:._- " for c in s):
                    return s
            except Exception:
                pass
    return None


def main():
    raw = bytearray(open(IN_PATH, "rb").read())
    pe = pefile.PE(data=bytes(raw), fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase

    # E-Lang user code is at 0x401000 .. ~0x402000 (let's find where user code ends by checking thunks)
    # Earlier we saw calls to 0x401760, 0x401772, 0x401784, 0x401790!
    patched = deobf_region(raw, 0x1000, 0x2000)
    print(f"[+] Patched {patched} junk-code blocks in 0x00401000..0x00402000")

    with open(OUT_PATH, "wb") as f:
        f.write(raw)
    print(f"[+] Saved deobfuscated PE to {OUT_PATH}")

    # Disassemble 0x00401000 .. 0x00401820 cleanly, skipping NOPs
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    print("\n=== DEOBFUSCATED USER CODE (0x00401000 .. 0x00401820) ===")
    for ins in md.disasm(bytes(raw[0x1000:0x1820]), ib + 0x1000):
        if ins.mnemonic == "nop":
            continue
        comment = ""
        # Check if operand has an immediate VA pointing to a string in .rdata/.data
        for tok in re.findall(r"0x[0-9a-fA-F]+", ins.op_str):
            val = int(tok, 16)
            if 0x00499000 <= val < 0x004F0000:
                s = read_gbk_at_va(raw, ib, val)
                if s:
                    comment = f"  ; str={s!r}"
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{comment}")


if __name__ == "__main__":
    main()
