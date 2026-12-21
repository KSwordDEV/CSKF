# -*- coding: utf-8 -*-
"""
17_analyze_jxq_danger.py - Static analysis of jianxiaquan_unpacked.exe:
1. Parse the exact E-Language external DLL command table (index -> DLL!API).
2. Find all un-virtualized calls in .text (0x00401000..0x004F9400) to dangerous APIs
   (scs, NtRenameKey, TerminateProcess, RegSetValueExA, WinExec, ShellExecuteW,
   CreateProcessW, GetSystemFirmwareTable, HttpSendRequestA, SHEmptyRecycleBinA).
3. Disassemble the VMware detection function around 0x0049F0C8.
4. Inspect the raw bytes around 0x005F3A80..0x005F3B80 (.ppp\ / exefile) and
   0x005EF760..0x005EF850 (shutdow / scs.dll).
"""
import struct
import sys
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

JXQ_PATH = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"
IB = 0x00400000


def read_cstr(raw: bytes, va: int) -> str:
    off = va - IB
    if 0 <= off < len(raw):
        end = raw.find(b"\x00", off, min(len(raw), off + 256))
        if end > off:
            return raw[off:end].decode("gbk", errors="replace")
    return ""


def main():
    raw = open(JXQ_PATH, "rb").read()
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)

    # 1. Inspect the E-Language thunk table around 0x004F93E0 .. 0x004F9440
    print("=== [1] E-Language Thunk Table (0x004F93E0 .. 0x004F9440) ===")
    for ins in md.disasm(raw[0xF93E0:0xF9440], IB + 0xF93E0):
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")

    # 2. Find the E-Language header / DLL command table pointers in .rdata (0x5E6000..0x5E7000)
    # In E-Lang, the DLL command table has two parallel DWORD arrays:
    #   DllNamePtrs[N] and FuncNamePtrs[N] (pointing into 0x005E6EDC..0x005E8BC0).
    # Let's locate those arrays in .rdata (0x5E6000..0x5E6EDC)!
    print("\n=== [2] Locating E-Language DLL Command Table ===")
    # Search for pointer to 0x005E6EDC ('kernel32.dll') or 0x005E72B2 ('scs.dll')
    scs_dll_va = 0x005E72B2
    scs_fn_va = 0x005E7D97
    for label, tva in [("scs.dll", scs_dll_va), ("scs", scs_fn_va), ("NtRenameKey", 0x005E83E4)]:
        pat = struct.pack("<I", tva)
        pos = raw.find(pat, 0x1E6000, 0x2F6000)
        if pos != -1:
            print(f"  Ptr to {label} (0x{tva:08X}) found at VA 0x{IB + pos:08X}")

    # Find start of DllNamePtrs array and FuncNamePtrs array around those pointers
    p_scs_dll = raw.find(struct.pack("<I", scs_dll_va), 0x1E6000, 0x2F6000)
    p_scs_fn = raw.find(struct.pack("<I", scs_fn_va), 0x1E6000, 0x2F6000)
    dll_table = []
    if p_scs_dll != -1 and p_scs_fn != -1:
        # Walk backwards from p_scs_dll while pointers point into 0x005E6E00..0x005E8C00
        start_dll = p_scs_dll
        while start_dll >= 4:
            v = struct.unpack_from("<I", raw, start_dll - 4)[0]
            if 0x005E6E00 <= v < 0x005E7800:
                start_dll -= 4
            else:
                break
        idx_scs = (p_scs_dll - start_dll) // 4
        start_fn = p_scs_fn - idx_scs * 4
        print(f"  DllNameArray @ 0x{IB + start_dll:08X}, FuncNameArray @ 0x{IB + start_fn:08X}, scs index={idx_scs}")
        i = 0
        while True:
            dv = struct.unpack_from("<I", raw, start_dll + i * 4)[0]
            fv = struct.unpack_from("<I", raw, start_fn + i * 4)[0]
            if not (0x005E6E00 <= dv < 0x005E8C00 and 0x005E6E00 <= fv < 0x005E8C00):
                break
            dll_table.append((i, read_cstr(raw, dv), read_cstr(raw, fv)))
            i += 1
        print(f"  Total E-Language external DLL commands: {len(dll_table)}")
        interesting_idxs = {}
        for idx, dn, fn in dll_table:
            if any(k in fn.lower() for k in ("scs", "rename", "terminate", "winexec", "shellexecute", "createprocess", "regset", "regdelete", "firmware", "arp", "http", "internet", "emptyrecycle", "hook", "ntquery")):
                interesting_idxs[idx] = f"{dn}!{fn}"
                print(f"    [{idx:3d}] {dn}!{fn}")

        # Scan .text for `mov eax, <idx>; call 0x4F940D` (or whichever thunk is E_CallDllCmd!)
        # First let's check which thunk in 0x4F93E0..0x4F9440 is called right after `mov eax, imm`!
        print("\n=== [3] Un-virtualized .text calls to key DLL commands ===")
        # Pattern: B8 <idx:4> E8 <rel:4>
        for idx, label in sorted(interesting_idxs.items()):
            pat = b"\xB8" + struct.pack("<I", idx) + b"\xE8"
            pos = 0x1000
            hits = []
            while True:
                pos = raw.find(pat, pos, 0xF9400)
                if pos == -1:
                    break
                rel = struct.unpack_from("<i", raw, pos + 6)[0]
                tgt = (IB + pos + 10 + rel) & 0xFFFFFFFF
                if 0x004F93E0 <= tgt <= 0x004F9440:
                    hits.append((IB + pos, tgt))
                pos += 1
            if hits:
                print(f"  [{idx:3d}] {label:<35} -> {len(hits)} un-virtualized calls: {[hex(h[0]) for h in hits[:8]]}")

    # 4. Disassemble the VMware check function around 0x0049F0C8 (from 0x0049EFE0 to 0x0049F220)
    print("\n=== [4] VMware Check Function (0x0049EFE0 .. 0x0049F1C0) ===")
    for ins in md.disasm(raw[0x9EFE0:0x9F1C0], IB + 0x9EFE0):
        c = ""
        if ins.mnemonic in ("push", "mov") and "0x5" in ins.op_str:
            for m in ins.op_str.replace(",", " ").split():
                if m.startswith("0x5"):
                    s = read_cstr(raw, int(m, 16))
                    if s:
                        c = f"  ; {s!r}"
        print(f"  0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}{c}")

    # 5. Raw context around .ppp\ (0x005F3AC0..0x005F3B50) and shutdow (0x005EF760..0x005EF830)
    print("\n=== [5] Raw ASCII/GBK around .ppp\\ and shutdow ===")
    for label, s_va, e_va in [("exefile/.ppp\\", 0x005F3AC0, 0x005F3B60), ("shutdow/scs.dll", 0x005EF760, 0x005EF830)]:
        print(f"--- {label} (0x{s_va:08X}..0x{e_va:08X}) ---")
        chunk = raw[s_va - IB:e_va - IB]
        print(" ", chunk.decode("gbk", errors="replace").replace("\x00", " | "))


if __name__ == "__main__":
    main()
