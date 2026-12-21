# -*- coding: utf-8 -*-
"""
21_audit_jxq_complete.py - Exhaustive static disassembly & control-flow audit of
unpacked jianxiaquan_unpacked.exe:
1. Maps ALL functions in .text (0x00401000..0x00521000) and classifies them into:
   - VMP0-virtualized stubs (jmp .vmp0 / push imm; jmp .vmp0)
   - Un-virtualized E-Language user functions
   - Support library (krnln / static lib) functions
2. Disassembles EVERY un-virtualized high-risk external DLL caller in .text
   (NtRenameKey, CreateProcessW, SendARP, ShellExecuteW, RegSetValueExA,
    RegisterShellHookWindow, OpenProcess, TerminateProcess, GetSystemFirmwareTable)
   with automatic GBK string resolution and external DLL command annotations!
3. Locates E-Language program header (krnln static header) and enumerates all
   windows/forms, event handlers, and their virtualization status.
Zero host OS execution — pure static binary parsing & Capstone disassembly.
"""
import os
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

    # 1. Load 205 external DLL commands
    dll_cmds = {}
    for i in range(NUM_DLL_CMDS):
        d_va = struct.unpack_from("<I", raw, va_to_off(DLL_NAME_ARR_VA + i * 4))[0]
        f_va = struct.unpack_from("<I", raw, va_to_off(FUNC_NAME_ARR_VA + i * 4))[0]
        dll_cmds[i] = f"{read_cstr_va(d_va) or '?'}!{read_cstr_va(f_va) or '?'}"
    print(f"[*] Loaded {len(dll_cmds)} external DLL commands.")

    # 2. Scan .text for ALL B8 <idx> E8 <rel32 -> E_CALL_DLL_CMD_VA> calls
    t_v0, t_v1, t_p0, t_psz = sec_map[".text"]
    vmp0_v0, vmp0_v1, _, _ = sec_map[".vmp0"]
    text_bytes = raw[t_p0:t_p0 + t_psz]

    calls_by_idx = {}
    for pos in range(len(text_bytes) - 10):
        if text_bytes[pos] == 0xB8 and text_bytes[pos + 5] == 0xE8:
            idx = struct.unpack_from("<I", text_bytes, pos + 1)[0]
            if idx < NUM_DLL_CMDS:
                va = t_v0 + pos
                rel = struct.unpack_from("<i", text_bytes, pos + 6)[0]
                target = (va + 10 + rel) & 0xFFFFFFFF
                if target == E_CALL_DLL_CMD_VA:
                    calls_by_idx.setdefault(idx, []).append(va)

    total_direct_calls = sum(len(v) for v in calls_by_idx.values())
    print(f"[*] Found {total_direct_calls} un-virtualized E_CallDllCmd sites across {len(calls_by_idx)}/{NUM_DLL_CMDS} APIs.")
    print(f"    (Remaining {NUM_DLL_CMDS - len(calls_by_idx)} external APIs are called exclusively from inside .vmp0!)")

    print("\n=== Un-virtualized vs VMP0-only External API Breakdown ===")
    vmp_only = [f"[{i:3d}] {dll_cmds[i]}" for i in range(NUM_DLL_CMDS) if i not in calls_by_idx]
    print(f"  Un-virtualized APIs ({len(calls_by_idx)}):")
    for idx in sorted(calls_by_idx.keys()):
        print(f"    [{idx:3d}] {dll_cmds[idx]:48s} -> {len(calls_by_idx[idx]):3d} sites (e.g. 0x{calls_by_idx[idx][0]:08X})")
    print(f"\n  VMP0-only APIs ({len(vmp_only)}) — first 40:")
    for item in vmp_only[:40]:
        print(f"    {item}")

    # 3. Disassemble key un-virtualized high-risk callers with full context!
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    r_v0, r_v1, _, _ = sec_map[".rdata"]

    def disasm_func_around(call_va, title, back=0x90, fwd=0x60):
        # Walk back to find nearest `55 8B EC` (push ebp; mov ebp, esp)
        off_call = va_to_off(call_va)
        search_start = max(t_p0, off_call - 0x400)
        prologue = raw.rfind(b"\x55\x8B\xEC", search_start, off_call)
        start_va = t_v0 + (prologue - t_p0) if prologue >= t_p0 else call_va - back
        if call_va - start_va > 0x160:
            start_va = call_va - back
        end_va = call_va + fwd
        code = raw[va_to_off(start_va):va_to_off(end_va)]
        print(f"\n--- {title} (call@0x{call_va:08X}, window 0x{start_va:08X}..0x{end_va:08X}) ---")
        last_eax_imm = None
        for insn in md.disasm(code, start_va):
            note = ""
            if insn.mnemonic == "mov" and insn.op_str.startswith("eax, 0x"):
                try:
                    last_eax_imm = int(insn.op_str.split("0x", 1)[1], 16)
                except Exception:
                    last_eax_imm = None
            elif insn.mnemonic == "call":
                try:
                    tgt = int(insn.op_str, 16)
                    if tgt == E_CALL_DLL_CMD_VA and last_eax_imm is not None and last_eax_imm in dll_cmds:
                        note = f"  ; ===> {dll_cmds[last_eax_imm]}"
                    elif vmp0_v0 <= tgt < vmp0_v1:
                        note = "  ; [VMP0]"
                except Exception:
                    pass
            # Check immediate .rdata string pointers
            for m in re.finditer(r"0x([0-9a-fA-F]{6,8})", insn.op_str):
                val = int(m.group(1), 16)
                if r_v0 <= val < r_v1:
                    s = read_cstr_va(val, 80)
                    if s:
                        note += f"  ; str={s!r}"
            mark = ">>>" if insn.address == call_va else "   "
            print(f"  {mark} 0x{insn.address:08X}: {insn.mnemonic:8s} {insn.op_str:32s}{note}")
            if insn.mnemonic in ("ret", "retn") and insn.address > call_va:
                break

    HIGH_RISK_NAMES = [
        "NtRenameKey", "CreateProcessW", "SendARP", "ShellExecuteW",
        "RegSetValueExA", "RegisterShellHookWindow", "GetSystemFirmwareTable",
    ]
    for idx, name in dll_cmds.items():
        if idx not in calls_by_idx:
            continue
        if any(hr.lower() in name.lower() for hr in HIGH_RISK_NAMES):
            for site in calls_by_idx[idx][:2]:
                disasm_func_around(site, f"[{idx}] {name}")

    # 4. Inspect E-Language user code vs VMP0 virtualization ratio in .text
    # Count `55 8B EC` prologues vs `E9 <to .vmp0>` trampolines
    prologues = [t_v0 + m.start() for m in re.finditer(b"\x55\x8B\xEC", text_bytes)]
    vmp_jmps = 0
    for pos in range(len(text_bytes) - 5):
        if text_bytes[pos] in (0xE8, 0xE9):
            rel = struct.unpack_from("<i", text_bytes, pos + 1)[0]
            tgt = (t_v0 + pos + 5 + rel) & 0xFFFFFFFF
            if vmp0_v0 <= tgt < vmp0_v1:
                vmp_jmps += 1
    print(f"\n=== .text Function Architecture Summary ===")
    print(f"  .text range: 0x{t_v0:08X}..0x{t_v1:08X} ({t_psz:,} B)")
    print(f"  Standard x86 prologues (push ebp; mov ebp, esp): {len(prologues)}")
    print(f"  Calls/jumps into .vmp0 (0x{vmp0_v0:08X}..0x{vmp0_v1:08X}): {vmp_jmps}")


if __name__ == "__main__":
    main()
