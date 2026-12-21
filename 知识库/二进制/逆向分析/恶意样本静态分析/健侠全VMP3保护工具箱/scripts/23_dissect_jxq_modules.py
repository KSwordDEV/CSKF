# -*- coding: utf-8 -*-
"""
23_dissect_jxq_modules.py - Deep functional dissection of every major un-virtualized
subsystem in jianxiaquan_unpacked.exe:
1. Crypto API (CryptCreateHash algid, callers)
2. Registry + WOW64 reflection bypass (0x0041E5BF..0x0041E820)
3. NtRenameKey wrapper (0x004EB900..0x004EBA40)
4. CreateProcessW piped command runner (0x004EAE80..0x004EB600)
5. SendARP + WMI COM hardware/network query (0x004C3480..0x004C4950)
6. Process owner SID lookup & TerminateProcess callers (0x004035A0..0x004036D0, 0x0048BF00..0x0048C550)
7. WinInet HTTP client functions (0x004A2200..0x004A2E40, 0x004AFC00..0x004B0840)
8. All callers of the high-risk wrappers in .text + .vmp0
9. E-Language krnln static program header & window/control event-handler table!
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
DLL_NAME_ARR_VA = 0x005E6874
FUNC_NAME_ARR_VA = 0x005E6BA8
NUM_DLL_CMDS = 205
E_CALL_DLL_CMD_VA = 0x004F940D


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

    def read_cstr_va(va, maxlen=160):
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

    t_v0, t_v1, t_p0, t_psz = sec_map[".text"]
    r_v0, r_v1, r_p0, r_psz = sec_map[".rdata"]
    vmp0_v0, vmp0_v1, _, _ = sec_map[".vmp0"]
    text_bytes = raw[t_p0:t_p0 + t_psz]

    dll_cmds = {}
    for i in range(NUM_DLL_CMDS):
        d_va = struct.unpack_from("<I", raw, va_to_off(DLL_NAME_ARR_VA + i * 4))[0]
        f_va = struct.unpack_from("<I", raw, va_to_off(FUNC_NAME_ARR_VA + i * 4))[0]
        dll_cmds[i] = f"{read_cstr_va(d_va) or '?'}!{read_cstr_va(f_va) or '?'}"

    # Helper: find all E8 call xrefs in .text to target_va
    def find_callers(target_va):
        callers = []
        for pos in range(len(text_bytes) - 5):
            if text_bytes[pos] == 0xE8:
                rel = struct.unpack_from("<i", text_bytes, pos + 1)[0]
                if ((t_v0 + pos + 5 + rel) & 0xFFFFFFFF) == target_va:
                    callers.append(t_v0 + pos)
        return callers

    def find_func_start(va):
        off = va_to_off(va)
        p = raw.rfind(b"\x55\x8B\xEC", max(t_p0, off - 0x800), off)
        return t_v0 + (p - t_p0) if p >= t_p0 else va

    md = Cs(CS_ARCH_X86, CS_MODE_32)

    def summarize_func(title, call_va):
        fstart = find_func_start(call_va)
        callers = find_callers(fstart)
        print(f"\n=== {title} ===")
        print(f"  Wrapper func start: 0x{fstart:08X} (contains API call @ 0x{call_va:08X})")
        print(f"  Direct .text callers ({len(callers)}): {[hex(c) for c in callers[:15]]}")
        # Scan func body up to next ret (max 0x400 bytes) for strings, constants, and API calls
        off = va_to_off(fstart)
        code = raw[off:off + 0x500]
        strs = []
        apis = []
        imms = []
        last_eax = None
        for ins in md.disasm(code, fstart):
            if ins.mnemonic == "mov" and ins.op_str.startswith("eax, 0x"):
                try:
                    last_eax = int(ins.op_str.split("0x", 1)[1], 16)
                except Exception:
                    last_eax = None
            elif ins.mnemonic == "call":
                try:
                    tgt = int(ins.op_str, 16)
                    if tgt == E_CALL_DLL_CMD_VA and last_eax in dll_cmds:
                        apis.append(f"0x{ins.address:08X}: {dll_cmds[last_eax]}")
                except Exception:
                    pass
            elif ins.mnemonic == "push" and insn_is_hex(ins.op_str):
                val = int(ins.op_str, 16)
                if r_v0 <= val < r_v1:
                    s = read_cstr_va(val, 100)
                    if s:
                        strs.append(f"0x{val:08X}={s!r}")
                elif val in (0x8003, 0x8004, 0x800C, 0x800D, 0x800E, 0x00000018, 0xF0000000, 0x4649524D, 0x52534D42, 0x80000000, 0x80000001, 0x80000002):
                    imms.append(f"0x{ins.address:08X}: push 0x{val:X}")
            if ins.mnemonic in ("ret", "retn") and ins.address > call_va:
                break
        print(f"  External APIs in func: {apis}")
        if imms:
            print(f"  Notable constants: {imms[:10]}")
        if strs:
            print(f"  Referenced .rdata strings: {strs[:15]}")

    def insn_is_hex(s):
        return s.startswith("0x") and all(c in "0123456789abcdefABCDEF" for c in s[2:])

    TARGETS = [
        ("TerminateProcess wrapper", 0x00403658),
        ("WOW64 Registry Reflection + RegSetValueExA", 0x0041E72C),
        ("ShellExecuteW wrapper", 0x00447280),
        ("Process Owner SID (NtQuerySystemInformation / WinStationGetProcessSid)", 0x0048BF48),
        ("SMBIOS VMware Detection (GetSystemFirmwareTable)", 0x0049EF0C),
        ("WinCrypto Hash (CryptCreateHash)", 0x0049F6DB),
        ("WinInet HTTP Client #1", 0x004A225C),
        ("WinInet HTTP Client #2", 0x004AFC6F),
        ("SendARP MAC/LAN Query", 0x004C36C7),
        ("WMI COM Query (CoCreateInstance)", 0x004C415E),
        ("mouse_event Automation", 0x004C7479),
        ("CreateProcessW Piped Cmd Runner", 0x004EB1DA),
        ("NtRenameKey Wrapper", 0x004EB9E0),
    ]
    for title, cva in TARGETS:
        summarize_func(title, cva)

    # Also check ALL callers of TerminateProcess wrapper (0x004035xx) and what strings are near those callers!
    print("\n=== Tracing Callers of Key Wrappers (Strings in Caller Functions) ===")
    for name, cva in [("TerminateProcess", 0x00403658), ("NtRenameKey", 0x004EB9E0), ("CreateProcessW", 0x004EB1DA), ("ShellExecuteW", 0x00447280), ("SendARP", 0x004C36C7), ("CryptCreateHash", 0x0049F6DB)]:
        fstart = find_func_start(cva)
        callers = find_callers(fstart)
        print(f"\n[{name} @ 0x{fstart:08X}] -> {len(callers)} direct .text callers")
        for c in callers[:8]:
            cf = find_func_start(c)
            off = va_to_off(cf)
            code = raw[off:off + 0x250]
            c_strs = []
            for ins in md.disasm(code, cf):
                for m in re.finditer(r"0x([0-9a-fA-F]{6,8})", ins.op_str):
                    val = int(m.group(1), 16)
                    if r_v0 <= val < r_v1:
                        s = read_cstr_va(val, 60)
                        if s and s not in c_strs:
                            c_strs.append(s)
                if ins.mnemonic in ("ret", "retn") and ins.address > c:
                    break
            print(f"  caller 0x{c:08X} (func 0x{cf:08X}): strings={c_strs[:6]}")

    # Check E-Language static header (magic 0x03007319 or `CNWTE` / E-Language krnln header in .rdata)
    print("\n=== E-Language Program & Window Metadata ===")
    # Search for E-Language window title / `_启动窗口` in .rdata
    for kw in ["_启动窗口", "健侠全", "一键解毒", "禁止软件运行", "结束非系统进程", "禁用任务管理器"]:
        b = kw.encode("gbk")
        hits = [r_v0 + m.start() for m in re.finditer(re.escape(b), raw[r_p0:r_p0 + r_psz])]
        print(f"  {kw!r}: {len(hits)} hits in .rdata -> {[hex(h) for h in hits[:6]]}")


if __name__ == "__main__":
    main()
