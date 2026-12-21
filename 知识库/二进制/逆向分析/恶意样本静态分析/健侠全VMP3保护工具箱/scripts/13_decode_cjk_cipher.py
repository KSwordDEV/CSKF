# -*- coding: utf-8 -*-
"""
13_decode_cjk_cipher.py - Exact decoder for the rare-CJK hex-nibble substitution cipher
and the 3-digit decimal blob in jianxiaquan_unpacked.exe.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

IN_TXT = r"T:\病毒分析\sample1\unpacked\jianxiaquan_strings_full.txt"

NIBBLE_MAP = {
    "靐": 0x0,
    "龖": 0x1,
    "齉": 0x2,
    "齾": 0x3,
    "爩": 0x4,
    "龗": 0x5,
    "厵": 0x6,
    "麤": 0x7,
    "彠": 0x8,
    "蠿": 0x9,
    "龘": 0xA,
    "羃": 0xB,
    "瀪": 0xC,
    "麣": 0xD,
    "鼶": 0xE,
    "矲": 0xF,
}


def decode_cjk_hex(s: str) -> bytes:
    """Decode strings of the form ('瀪' + hi_cjk + lo_cjk)*."""
    out = bytearray()
    i = 0
    while i + 2 < len(s):
        if s[i] == "瀪" and s[i + 1] in NIBBLE_MAP and s[i + 2] in NIBBLE_MAP:
            out.append((NIBBLE_MAP[s[i + 1]] << 4) | NIBBLE_MAP[s[i + 2]])
            i += 3
        else:
            i += 1
    return bytes(out)


def main():
    lines = open(IN_TXT, encoding="utf-8").readlines()
    print("=== [1] DECODED RARE-CJK CIPHER STRINGS (ALL OCCURRENCES) ===")
    for ln in lines:
        va_s, val_s = ln.split("\t", 1)
        va = int(va_s, 16)
        val = eval(val_s.strip())
        if val.startswith("瀪") and len(val) >= 3 and len(val) % 3 == 0:
            raw = decode_cjk_hex(val)
            try:
                txt = raw.decode("utf-8")
            except Exception:
                txt = raw.decode("gbk", errors="replace")
            print(f"  0x{va:08X} ({len(raw):3d}B): {txt!r}")

    # Analyze 0x005F130A: 3-digit decimal numbers!
    print("\n=== [2] DECODING 0x005F130A (3-DIGIT DECIMAL BLOB) ===")
    for ln in lines:
        va_s, val_s = ln.split("\t", 1)
        if int(va_s, 16) == 0x005F130A:
            val = eval(val_s.strip())
            nums = [int(val[i:i+3]) for i in range(0, len(val) - len(val) % 3, 3)]
            print(f"  Total numbers: {len(nums)}, first 24: {nums[:24]}")
            # Notice every 6 bytes starts with [189, 93] -> 2 bytes per CJK char?
            # 189,93 = 0xBD,0x5D; next 2 bytes, next 2 bytes -> 3 CJK chars = 6 bytes!
            # What single-byte XOR or add maps (189, 93) to GBK of '瀪'?!
            # Let's check GBK of '瀪':
            t_gbk = "瀪".encode("gbk")
            print(f"  GBK('瀪') = {list(t_gbk)} (0x{t_gbk.hex()})")
            xor0 = nums[0] ^ t_gbk[0]
            xor1 = nums[1] ^ t_gbk[1]
            sub0 = (nums[0] - t_gbk[0]) & 0xFF
            sub1 = (nums[1] - t_gbk[1]) & 0xFF
            print(f"  XOR diff vs '瀪': ({xor0}, {xor1}) | ADD diff: ({sub0}, {sub1})")
            # Try XOR with xor0 (if xor0 == xor1) or add/sub
            for mode, fn in [
                (f"XOR {xor0}", lambda b: b ^ xor0),
                (f"SUB {sub0}", lambda b: (b - sub0) & 0xFF),
                ("NEG/NOT", lambda b: (~b) & 0xFF),
                ("255-b", lambda b: 255 - b),
            ]:
                bs = bytes(fn(x) for x in nums)
                try:
                    s_gbk = bs.decode("gbk")
                    if s_gbk.startswith("瀪"):
                        dec = decode_cjk_hex(s_gbk)
                        print(f"  [MATCH {mode}] -> CJK='{s_gbk[:30]}...' -> PLAINTEXT={dec.decode('utf-8', errors='replace')!r}")
                except Exception:
                    pass
            # Also try all 256 single-byte XORs & ADDs against '瀪'
            for k in range(256):
                if (nums[0] ^ k) == t_gbk[0] and (nums[1] ^ k) == t_gbk[1]:
                    bs = bytes(x ^ k for x in nums)
                    s_gbk = bs.decode("gbk", errors="replace")
                    dec = decode_cjk_hex(s_gbk)
                    print(f"  [XOR 0x{k:02X}] -> {dec.decode('utf-8', errors='replace')!r}")
                if ((nums[0] - k) & 0xFF) == t_gbk[0] and ((nums[1] - k) & 0xFF) == t_gbk[1]:
                    bs = bytes((x - k) & 0xFF for x in nums)
                    s_gbk = bs.decode("gbk", errors="replace")
                    dec = decode_cjk_hex(s_gbk)
                    print(f"  [SUB {k}] -> {dec.decode('utf-8', errors='replace')!r}")
            # What if it's UTF-8 or 2-byte big-endian UTF-16?
            t_u8 = "瀪".encode("utf-8")
            print(f"  UTF8('瀪') = {list(t_u8)}")
            # Check what (189, 93) XOR'd with every byte gives for UTF-8 or GBK
            # Wait: check 6-byte repeating pattern!
            print("  6-byte groups (first 8):")
            for g in range(8):
                print("   ", nums[g*6:(g+1)*6])


if __name__ == "__main__":
    main()
