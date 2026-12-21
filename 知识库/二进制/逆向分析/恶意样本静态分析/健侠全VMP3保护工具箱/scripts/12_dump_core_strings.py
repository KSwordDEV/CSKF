# -*- coding: utf-8 -*-
"""
12_dump_core_strings.py - Dump all user-defined strings in the core logic region
of jianxiaquan_unpacked.exe (.rdata 0x005EDE00 .. 0x005F4500) so we see EVERY
registry key, anti-debug target, Weiyun cloud auth/C2 detail, punishment/malicious
action, and obfuscated string blob.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

IN_TXT = r"T:\病毒分析\sample1\unpacked\jianxiaquan_strings_full.txt"


def main():
    lines = open(IN_TXT, encoding="utf-8").readlines()
    print("=== CORE USER STRINGS (0x005EDE00 .. 0x005F4500) ===")
    for ln in lines:
        va_s, val = ln.split("\t", 1)
        va = int(va_s, 16)
        if 0x005EDE00 <= va <= 0x005F4500:
            print(f"0x{va:08X}: {val.strip()}")


if __name__ == "__main__":
    main()
