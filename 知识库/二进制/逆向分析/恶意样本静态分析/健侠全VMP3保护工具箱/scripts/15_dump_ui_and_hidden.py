# -*- coding: utf-8 -*-
"""
15_dump_ui_and_hidden.py - Inspect all UI controls/windows/timers, remaining system
commands (0x005ED000..0x005EDE00), and the VMware xref @ 0x0049F0C8 in jianxiaquan_unpacked.exe.
Also scans for any additional obfuscated/decimal/hex/base64 blobs or hidden payloads.
"""
import re
import struct
import sys
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

JXQ_PATH = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"
STR_TXT = r"T:\病毒分析\sample1\unpacked\jianxiaquan_strings_full.txt"


def main():
    lines = open(STR_TXT, encoding="utf-8").readlines()

    print("=== [1] REMAINING STRINGS 0x005ED090 .. 0x005EDE00 ===")
    for ln in lines:
        va_s, val_s = ln.split("\t", 1)
        va = int(va_s, 16)
        if 0x005ED090 <= va < 0x005EDE00:
            val = eval(val_s.strip())
            if len(val) >= 3:
                print(f"  0x{va:08X}: {val[:140]!r}")

    print("\n=== [2] E-LANGUAGE WINDOWS, TIMERS, AND KEY BUTTONS (0x005F4500 .. 0x00615000) ===")
    ui_kw = re.compile(r"(窗口|时钟|按钮|拦截|监控|解毒|病毒|锁|解锁|启动|进程|删除|禁用|注册表|保护|验证|登录|激活|授权|使用码|粉丝|健侠|关机|重启|蓝屏|格式化|磁盘|文件夹|隐藏|破坏|惩罚|拉黑|调试|虚拟机)", re.I)
    ui_hits = []
    seen = set()
    for ln in lines:
        va_s, val_s = ln.split("\t", 1)
        va = int(va_s, 16)
        if 0x005F4500 <= va <= 0x00620000:
            val = eval(val_s.strip())
            if 2 <= len(val) <= 80 and ui_kw.search(val) and val not in seen:
                seen.add(val)
                ui_hits.append((va, val))
    print(f"  Found {len(ui_hits)} matching UI control/label strings (showing up to 120):")
    for va, val in ui_hits[:120]:
        print(f"  0x{va:08X}: {val!r}")

    print("\n=== [3] LONG DIGIT-ONLY OR ENCODED BLOBS IN .rdata ===")
    for ln in lines:
        va_s, val_s = ln.split("\t", 1)
        va = int(va_s, 16)
        val = eval(val_s.strip())
        if len(val) >= 30 and (val.isdigit() or re.match(r"^[0-9a-fA-F]{32,}$", val)):
            print(f"  0x{va:08X} (len={len(val)}): {val[:100]!r}")

    print("\n=== [4] DISASM AROUND VMware XREF @ 0x0049F0C8 ===")
    raw = open(JXQ_PATH, "rb").read()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    off = 0x0049F0C8 - 0x00400000
    for ins in md.disasm(raw[off - 0x30:off + 0x50], 0x0049F0C8 - 0x30):
        mark = "  <=== VMware" if ins.address <= 0x0049F0C8 < ins.address + ins.size else ""
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{mark}")

    print("\n=== [5] CHECKING .text FOR NON-VMP USER CODE BOUNDARY ===")
    # Check where E-Lang user code ends and krnln starts (look for int3 padding / jmp dword ptr thunks)
    # Also check how many user functions exist in 0x00401000..0x004C0000
    vmp0_start, vmp0_end = 0x00780000, 0x02BEC000
    # Wait: .vmp0 VA is 0x00380000 + 0x00400000 = 0x00780000!
    jmp_cnt = 0
    for o in range(0x1000, 0x1E5000 - 5):
        if raw[o] == 0xE9:
            rel = struct.unpack_from("<i", raw, o + 1)[0]
            tgt = (0x00400000 + o + 5 + rel) & 0xFFFFFFFF
            if vmp0_start <= tgt < vmp0_end:
                jmp_cnt += 1
    print(f"  Direct E9 jumps from .text into .vmp0 (0x{vmp0_start:08X}..0x{vmp0_end:08X}): {jmp_cnt}")


if __name__ == "__main__":
    main()
