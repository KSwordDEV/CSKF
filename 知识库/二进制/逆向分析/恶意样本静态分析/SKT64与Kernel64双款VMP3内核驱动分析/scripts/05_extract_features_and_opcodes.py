# -*- coding: utf-8 -*-
import re
from pathlib import Path
import pefile

SAMPLE4 = Path(r"T:\病毒分析\sample4")
WORK = SAMPLE4 / "_work"
SKT_EXE = SAMPLE4 / "SKT64-Release.exe"
K64_EXE = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64_Fast_1.0.2.4_Release.exe"


def dump_skt_ui_strings():
    pe = pefile.PE(str(SKT_EXE), fast_load=True)
    rdata = b""
    for s in pe.sections:
        if s.Name.rstrip(b"\x00") == b".rdata":
            rdata = s.get_data()
            break
    pe.close()

    # Check ASCII/English ImGui UI labels
    ascii_s = [m.group(0).decode("ascii", "ignore") for m in re.finditer(rb"[\x20-\x7e]{4,100}", rdata)]
    kw = re.compile(
        r"(Process|Thread|Module|Driver|Kernel|Callback|Hook|SSDT|IDT|GDT|DPC|Timer|Hotkey|"
        r"Registry|File|Disk|Network|Port|WFP|Service|Startup|Task|Dump|Inject|Protect|Hide|"
        r"Kill|Terminate|Unload|Suspend|Resume|MiniFilter|Filter|Object|Handle|Memory|Vad|"
        r"Patch|Symbol|PDB|ArkDrv|SKT64|Unlink|Force|Delete|Scan|Debug|Privilege|Token)",
        re.I,
    )
    hits = []
    seen = set()
    for s in ascii_s:
        if kw.search(s) and len(s) <= 80 and s not in seen:
            seen.add(s)
            hits.append(s)
    print(f"=== SKT64-Release.exe ASCII UI/Feature strings ({len(hits)}, showing 100) ===")
    for h in hits[:100]:
        print(" ", h)


def dump_k64_utf16_features():
    pe = pefile.PE(str(K64_EXE), fast_load=True)
    rdata = b""
    for s in pe.sections:
        if s.Name.rstrip(b"\x00") == b".rdata":
            rdata = s.get_data()
            break
    pe.close()

    # Properly decode UTF-16LE null-terminated strings
    out = []
    seen = set()
    for m in re.finditer(rb"(?:[\x00-\xff][\x00\x30-\x9f\xff]){4,60}\x00\x00", rdata):
        raw_s = m.group(0)[:-2]
        if len(raw_s) % 2 != 0:
            continue
        try:
            s = raw_s.decode("utf-16le")
        except Exception:
            continue
        if re.search(r"[\u4e00-\u9fff]{2,}", s) and all(ord(c) >= 0x20 for c in s):
            if s not in seen and len(s) <= 50:
                seen.add(s)
                out.append(s)

    kw = re.compile(r"(内核|进程|驱动|回调|钩子|SSDT|IDT|DPC|微过滤|WFP|注入|强杀|保护|隐藏|卸载|转储|符号|硬件断点|内存|磁盘|注册表|计划任务|启动项|服务|痕迹|PiDDB)")
    filtered = [s for s in out if kw.search(s)]
    print(f"\n=== Kernel64 UTF-16LE Feature strings ({len(filtered)}, showing 100) ===")
    for s in filtered[:100]:
        print(" ", s)


if __name__ == "__main__":
    dump_skt_ui_strings()
    dump_k64_utf16_features()
