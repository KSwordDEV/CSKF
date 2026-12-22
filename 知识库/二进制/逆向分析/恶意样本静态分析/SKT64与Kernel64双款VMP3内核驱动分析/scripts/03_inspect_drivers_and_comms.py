# -*- coding: utf-8 -*-
import hashlib
import math
import re
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

SAMPLE4 = Path(r"T:\病毒分析\sample4")
WORK = SAMPLE4 / "_work"
SKT_EXE = SAMPLE4 / "SKT64-Release.exe"
SKT_SYS = WORK / "SKT64_rsrc_COREDRV_101.bin"
K64_EXE = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64_Fast_1.0.2.4_Release.exe"
K64_SYS = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64Drv.vmp.sys"


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b] += 1
    n = len(data)
    return round(-sum((c / n) * math.log2(c / n) for c in counts if c), 4)


def inspect_driver(path: Path):
    raw = path.read_bytes()
    pe = pefile.PE(data=raw, fast_load=False)
    print(f"\n================ DRIVER: {path.name} ================")
    print(f"Size={len(raw)} MD5={hashlib.md5(raw).hexdigest()} SHA256={hashlib.sha256(raw).hexdigest()}")
    print(f"Machine={hex(pe.FILE_HEADER.Machine)} Subsystem={pe.OPTIONAL_HEADER.Subsystem} TimeDateStamp={hex(pe.FILE_HEADER.TimeDateStamp)}")
    print(f"EP={hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint)} ImageBase={hex(pe.OPTIONAL_HEADER.ImageBase)}")
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        sd = s.get_data()
        print(f"  Sec {sn:10s} VA={hex(s.VirtualAddress):10s} VSize={s.Misc_VirtualSize:9d} Raw={s.SizeOfRawData:9d} Ent={entropy(sd)} Chars={hex(s.Characteristics)}")
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("latin1", "replace")
            fns = [imp.name.decode("latin1", "replace") if imp.name else f"ord_{imp.ordinal}" for imp in entry.imports]
            print(f"  Import {dll} ({len(fns)}): {fns[:40]}")
            if len(fns) > 40:
                print(f"    ... +{len(fns)-40} more")
    sec_dir = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
    print(f"  Authenticode: present={sec_dir.VirtualAddress != 0} size={sec_dir.Size}")
    pe.close()


def read_cstring_at_va(pe: pefile.PE, va: int):
    ib = pe.OPTIONAL_HEADER.ImageBase
    rva = va - ib
    if rva < 0 or rva >= pe.OPTIONAL_HEADER.SizeOfImage:
        return None
    try:
        data = pe.get_data(rva, 200)
    except Exception:
        return None
    # Check UTF-16LE
    if len(data) >= 4 and data[1] == 0 and data[3] == 0 and 0x20 <= data[0] <= 0x7E:
        end = data.find(b"\x00\x00")
        if end != -1:
            if end % 2 == 1:
                end += 1
            return "L\"" + data[:end].decode("utf-16le", "ignore") + "\""
    # Check ASCII
    if len(data) >= 4 and all(0x20 <= b <= 0x7E or b in (9, 10, 13) for b in data[:4]):
        end = data.find(b"\x00")
        if end != -1:
            return "\"" + data[:end].decode("ascii", "ignore") + "\""
    return None


def disasm_context(pe_path: Path, vas: list, before=96, after=48):
    pe = pefile.PE(str(pe_path), fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    for target_va in vas:
        rva = target_va - ib
        chunk = pe.get_data(max(0, rva - before), before + after)
        start_va = ib + max(0, rva - before)
        print(f"\n--- {pe_path.name} @ {hex(target_va)} ---")
        for ins in md.disasm(chunk, start_va):
            mark = ">>>" if ins.address == target_va else "   "
            extra = ""
            m = re.search(r"\[rip \+ (0x[0-9a-f]+)\]", ins.op_str)
            if m:
                disp = int(m.group(1), 16)
                ref_va = ins.address + ins.size + disp
                s = read_cstring_at_va(pe, ref_va)
                if s:
                    extra = f"  ; {s}"
            print(f"{mark} {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}{extra}")
    pe.close()


def search_domain_strings(pe_path: Path, needles):
    raw = pe_path.read_bytes()
    print(f"\n=== Context strings in {pe_path.name} ===")
    for n in needles:
        nb = n.encode("ascii")
        nb16 = n.encode("utf-16le")
        hits = []
        for pat, enc in ((nb, "ascii"), (nb16, "utf-16le")):
            pos = 0
            while True:
                idx = raw.find(pat, pos)
                if idx == -1:
                    break
                s = max(0, idx - 60)
                e = min(len(raw), idx + 120)
                seg = raw[s:e]
                if enc == "ascii":
                    txt = re.sub(rb"[^\x20-\x7e]+", b" ", seg).decode("ascii", "ignore").strip()
                else:
                    txt = seg.decode("utf-16le", "ignore")
                    txt = re.sub(r"[^\x20-\x7e\u4e00-\u9fff]+", " ", txt).strip()
                hits.append(f"[{enc}@{hex(idx)}] {txt[:140]}")
                pos = idx + len(pat)
                if len(hits) >= 8:
                    break
        print(f"  Needle '{n}':")
        for h in hits:
            print("   ", h)


def main():
    inspect_driver(SKT_SYS)
    inspect_driver(K64_SYS)

    # Disassemble Kernel64 network & DeviceIoControl call sites
    disasm_context(K64_EXE, [0x14002c281, 0x14011f951, 0x1400e4c44, 0x1400ec17d], before=80, after=40)

    # Check 163.com, qq.com, DriverClient, \\.\ in Kernel64
    search_domain_strings(K64_EXE, ["163.com", "qq.com", "saileaxh", "blackint3", "kanxue", "\\\\.\\", "Kernel64Drv"])


if __name__ == "__main__":
    main()
