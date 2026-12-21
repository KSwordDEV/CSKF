# -*- coding: utf-8 -*-
"""
03_unpack_locker.py - Offline static Unicorn unpacker for 解锁和锁定磁盘和文件夹.exe
Pure CPU emulation in isolated memory (no host execution, no real OS APIs).
"""
import os
import struct
import sys
import pefile
import capstone
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_PROT_ALL
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
    UC_X86_REG_EIP, UC_X86_REG_EFLAGS,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SAMPLE_PATH = r"T:\病毒分析\sample1\解锁和锁定磁盘和文件夹.exe"
OUT_DIR = r"T:\病毒分析\sample1\unpacked"
os.makedirs(OUT_DIR, exist_ok=True)


def align_up(v, a=0x1000):
    return (v + a - 1) & ~(a - 1)


def main():
    pe = pefile.PE(SAMPLE_PATH, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    size_img = align_up(pe.OPTIONAL_HEADER.SizeOfImage, 0x1000)
    ep = ib + pe.OPTIONAL_HEADER.AddressOfEntryPoint

    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    mu.mem_map(ib, size_img, UC_PROT_ALL)

    # Map PE headers + sections
    raw = open(SAMPLE_PATH, "rb").read()
    mu.mem_write(ib, raw[:pe.OPTIONAL_HEADER.SizeOfHeaders])
    for s in pe.sections:
        data = s.get_data()
        if data:
            mu.mem_write(ib + s.VirtualAddress, data)

    # Setup fake stack
    stack_base = 0x00100000
    stack_size = 0x00100000
    mu.mem_map(stack_base, stack_size, UC_PROT_ALL)
    esp_init = stack_base + stack_size - 0x1000
    mu.reg_write(UC_X86_REG_ESP, esp_init)
    mu.reg_write(UC_X86_REG_EBP, esp_init)

    # Setup fake API stubs for IAT
    stub_base = 0x70000000
    mu.mem_map(stub_base, 0x00100000, UC_PROT_ALL)
    api_map = {}
    cur_stub = stub_base
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("latin1", errors="replace")
            for imp in entry.imports:
                name = imp.name.decode("latin1", errors="replace") if imp.name else f"ord_{imp.ordinal}"
                mu.mem_write(cur_stub, b"\x90\xc3")  # nop; ret (we handle in hook)
                mu.mem_write(imp.address, struct.pack("<I", cur_stub))
                api_map[cur_stub] = (dll, name)
                cur_stub += 0x10

    # Heap for VirtualAlloc
    heap_base = 0x20000000
    mu.mem_map(heap_base, 0x04000000, UC_PROT_ALL)
    heap_ptr = [heap_base]

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    insn_count = [0]
    oep_found = [None]
    # Note: EP is 0x498188 (at end of .text). If EIP jumps far into lower .text (< 0x490000), that's likely OEP!
    # Let's track writes to .text and jumps into rewritten .text.

    def hook_code(uc, address, size, user_data):
        insn_count[0] += 1
        if address in api_map:
            dll, name = api_map[address]
            esp = uc.reg_read(UC_X86_REG_ESP)
            ret_addr = struct.unpack("<I", uc.mem_read(esp, 4))[0]
            args = struct.unpack("<4I", uc.mem_read(esp + 4, 16))
            print(f"[API @ {insn_count[0]}] {dll}!{name}({', '.join(hex(a) for a in args)}) ret=0x{ret_addr:08X}")
            # Handle common stdcall APIs
            ret_val = 1
            nargs = 0
            if name in ("VirtualProtect",):
                # VirtualProtect(addr, size, newProt, oldProt)
                if args[3]:
                    uc.mem_write(args[3], struct.pack("<I", 0x40))
                nargs = 4
            elif name in ("VirtualAlloc",):
                sz = align_up(args[1] if args[1] else 0x1000)
                ret_val = heap_ptr[0]
                heap_ptr[0] += sz
                nargs = 4
            elif name in ("GetModuleHandleA", "LoadLibraryA"):
                ret_val = ib
                nargs = 1
            elif name == "GetProcAddress":
                # Read proc name
                try:
                    pname = bytes(uc.mem_read(args[1], 64)).split(b"\x00")[0].decode("latin1", errors="replace")
                except Exception:
                    pname = hex(args[1])
                print(f"    -> GetProcAddress({pname})")
                ret_val = cur_stub
                nargs = 2
            elif name in ("GetVersion", "GetCurrentProcessId", "GetCurrentThreadId"):
                ret_val = 0x0A00
                nargs = 0
            else:
                # Likely already in OEP / CRT startup!
                print(f"[!] Hit non-packer API {dll}!{name}, stopping near OEP!")
                oep_found[0] = ret_addr
                uc.emu_stop()
                return
            uc.reg_write(UC_X86_REG_EAX, ret_val)
            uc.reg_write(UC_X86_REG_ESP, esp + 4 + nargs * 4)
            uc.reg_write(UC_X86_REG_EIP, ret_addr)
            return

        # Detect jump from stub (>= 0x497000) to unpacked .text (< 0x497000)
        if 0x00401000 <= address < 0x00497000:
            code = bytes(uc.mem_read(address, 32))
            print(f"\n[+] Reached lower .text at 0x{address:08X} after {insn_count[0]} instructions!")
            for ins in md.disasm(code, address):
                print(f"    0x{ins.address:08X}: {ins.mnemonic:<8} {ins.op_str}")
            oep_found[0] = address
            uc.emu_stop()
            return

        if insn_count[0] >= 50_000_000:
            print(f"[!] Instruction limit reached at EIP=0x{address:08X}")
            uc.emu_stop()

    def hook_unmapped(uc, access, address, size, value, user_data):
        eip = uc.reg_read(UC_X86_REG_EIP)
        print(f"[!] Unmapped memory access at 0x{address:08X} (size={size}, access={access}) from EIP=0x{eip:08X} (insns={insn_count[0]})")
        return False

    mu.hook_add(UC_HOOK_CODE, hook_code)
    mu.hook_add(UC_HOOK_MEM_UNMAPPED, hook_unmapped)

    print(f"[*] Starting offline Unicorn emulation at EP 0x{ep:08X}...")
    try:
        mu.emu_start(ep, 0)
    except Exception as e:
        print(f"[*] Emulation stopped: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}, insns={insn_count[0]}")

    if oep_found[0]:
        dump_path = os.path.join(OUT_DIR, "locker_unpacked_mem.bin")
        img = bytes(mu.mem_read(ib, size_img))
        with open(dump_path, "wb") as f:
            f.write(img)
        print(f"[+] Dumped unpacked memory image ({len(img):,} bytes) to {dump_path}")
        print(f"[+] OEP = 0x{oep_found[0]:08X} (RVA 0x{oep_found[0]-ib:08X})")

        # Build a clean PE file with fixed section raw offsets & OEP
        pe_out = bytearray(img)
        # Update AddressOfEntryPoint
        e_lfanew = struct.unpack_from("<I", pe_out, 0x3C)[0]
        struct.pack_into("<I", pe_out, e_lfanew + 0x28, oep_found[0] - ib)
        # Fix each section's PointerToRawData = VirtualAddress, SizeOfRawData = VirtualSize (aligned)
        num_sec = struct.unpack_from("<H", pe_out, e_lfanew + 6)[0]
        opt_sz = struct.unpack_from("<H", pe_out, e_lfanew + 20)[0]
        sec_off = e_lfanew + 24 + opt_sz
        for i in range(num_sec):
            off = sec_off + i * 40
            vsize, vaddr = struct.unpack_from("<II", pe_out, off + 8)
            rsize = align_up(vsize, 0x1000)
            struct.pack_into("<II", pe_out, off + 16, rsize, vaddr)
        pe_path = os.path.join(OUT_DIR, "locker_unpacked.exe")
        with open(pe_path, "wb") as f:
            f.write(pe_out)
        print(f"[+] Wrote reconstructed PE to {pe_path}")


if __name__ == "__main__":
    main()
