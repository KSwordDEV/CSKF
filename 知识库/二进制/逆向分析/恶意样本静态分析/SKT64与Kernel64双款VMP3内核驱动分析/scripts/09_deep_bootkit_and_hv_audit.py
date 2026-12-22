# -*- coding: utf-8 -*-
import hashlib
import re
import struct
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

WORK = Path(r"T:\病毒分析\sample4\_work")
SKT_UNP = WORK / "SKT64_unpacked.sys"
K64_UNP = WORK / "Kernel64Drv_unpacked.sys"


def extract_and_analyze_embedded_pe(data: bytes, offset: int, out_name: str):
    print(f"\n================ EMBEDDED PE @ {hex(offset)} ({out_name}) ================")
    pe = pefile.PE(data=data[offset:], fast_load=False)
    # Calculate exact PE size from last section
    max_end = 0
    for s in pe.sections:
        end = s.PointerToRawData + s.SizeOfRawData
        if end > max_end:
            max_end = end
    # Include security dir if present
    sec_dir = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
    if sec_dir.VirtualAddress and sec_dir.VirtualAddress + sec_dir.Size > max_end:
        max_end = sec_dir.VirtualAddress + sec_dir.Size
    blob = data[offset : offset + max_end]
    out_path = WORK / out_name
    out_path.write_bytes(blob)

    print(f"Size={len(blob)} SHA256={hashlib.sha256(blob).hexdigest()}")
    print(f"Machine={hex(pe.FILE_HEADER.Machine)} Subsystem={pe.OPTIONAL_HEADER.Subsystem} EP={hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint)} TS={hex(pe.FILE_HEADER.TimeDateStamp)}")
    for s in pe.sections:
        sn = s.Name.rstrip(b"\x00").decode("latin1", "replace")
        print(f"  Sec {sn:10s} VA={hex(s.VirtualAddress):8s} VSize={s.Misc_VirtualSize:7d} Raw={s.SizeOfRawData:7d} Chars={hex(s.Characteristics)}")
    if hasattr(pe, "DIRECTORY_ENTRY_DEBUG"):
        for d in pe.DIRECTORY_ENTRY_DEBUG:
            if hasattr(d, "entry") and hasattr(d.entry, "PdbFileName"):
                print(f"  PDB: {d.entry.PdbFileName.rstrip(b'\\x00').decode('utf-8', 'replace')}")
    if hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
        for e in pe.DIRECTORY_ENTRY_IMPORT:
            dll = e.dll.decode("latin1", "replace")
            fns = [i.name.decode("latin1", "replace") if i.name else f"ord_{i.ordinal}" for i in e.imports]
            print(f"  Import {dll}: {fns}")
    if hasattr(pe, "DIRECTORY_ENTRY_EXPORT"):
        exps = [x.name.decode("latin1", "replace") if x.name else f"ord_{x.ordinal}" for x in pe.DIRECTORY_ENTRY_EXPORT.symbols]
        print(f"  Exports: {exps}")

    a_s = [m.group(0).decode("ascii", "ignore") for m in re.finditer(rb"[\x20-\x7e]{5,150}", blob)]
    u_s = [m.group(0).decode("utf-16le", "ignore") for m in re.finditer(rb"(?:[\x20-\x7e]\x00){5,150}", blob)]
    uniq = list(dict.fromkeys(a_s + u_s))
    print(f"  All Strings ({len(uniq)}):")
    for s in uniq[:80]:
        print(f"    {s}")
    pe.close()


def inspect_skt_mbr_and_bootkit():
    raw = SKT_UNP.read_bytes()
    # Check 512-byte MBR at 0x48000 (0x48000..0x48200)
    mbr = raw[0x48000 : 0x48200]
    print("================ SKT64_unpacked.sys MBR @ 0x48000 ================")
    print(f"MBR tail signature: {mbr[510:512].hex()} (55aa = valid MBR!)")
    print(f"MBR SHA256: {hashlib.sha256(mbr).hexdigest()}")
    print(f"MBR strings: {[m.group(0).decode('ascii','ignore') for m in re.finditer(rb'[\\x20-\\x7e]{5,}', mbr)]}")

    extract_and_analyze_embedded_pe(raw, 0x48240, "SKT64_embedded_BOOTKIT.efi")
    extract_and_analyze_embedded_pe(raw, 0x4F690, "SKT64_embedded_TrustedInstaller_helper.exe")


def inspect_skt_hv_and_wsk():
    raw = SKT_UNP.read_bytes()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    tsec = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
    tsd = tsec.get_data()
    tva = tsec.VirtualAddress

    print("\n================ SKT64_unpacked.sys Hypervisor / VMX / WSK Audit ================")
    vmx_ops = {
        "vmxon (F3 0F C7)": len(re.findall(rb"\xf3\x0f\xc7", tsd)),
        "vmxoff (0F 01 C4)": tsd.count(b"\x0f\x01\xc4"),
        "vmclear (66 0F C7)": len(re.findall(rb"\x66\x0f\xc7", tsd)),
        "vmptrld (0F C7 /6)": len(re.findall(rb"\x0f\xc7[\x30-\x37\x70-\x77\xb0-\xb7]", tsd)),
        "vmread (0F 78)": tsd.count(b"\x0f\x78"),
        "vmwrite (0F 79)": tsd.count(b"\x0f\x79"),
        "vmlaunch (0F 01 C2)": tsd.count(b"\x0f\x01\xc2"),
        "vmresume (0F 01 C3)": tsd.count(b"\x0f\x01\xc3"),
        "vmcall (0F 01 C1)": tsd.count(b"\x0f\x01\xc1"),
        "invept (66 0F 38 80)": tsd.count(b"\x66\x0f\x38\x80"),
        "invvpid (66 0F 38 81)": tsd.count(b"\x66\x0f\x38\x81"),
        "vmrun SVM (0F 01 D8)": tsd.count(b"\x0f\x01\xd8"),
        "magic 0x1145141919810": tsd.count(struct.pack("<Q", 0x1145141919810)),
    }
    for k, v in vmx_ops.items():
        print(f"  {k:28s}: {v}")

    # Find xrefs to 0x1145141919810 in .text
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    magic_b = struct.pack("<Q", 0x1145141919810)
    pos = 0
    while True:
        idx = tsd.find(magic_b, pos)
        if idx == -1:
            break
        print(f"\n  --- SKT64 magic 0x1145141919810 @ VA {hex(ib + tva + idx)} ---")
        s0 = max(0, idx - 16)
        for ins in md.disasm(tsd[s0 : min(len(tsd), idx + 64)], ib + tva + s0):
            print(f"    {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")
        pos = idx + 8

    # Find xref to "http://msdl.blackint3.com/download/symbols/" in SKT64_unpacked.sys
    url_off = raw.find(b"http://msdl.blackint3.com/download/symbols/")
    print(f"\n  SKT64 URL 'http://msdl.blackint3.com/download/symbols/' at file/RVA offset {hex(url_off)}")
    pe.close()


def inspect_k64_hv_and_svm():
    raw = K64_UNP.read_bytes()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    tsec = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
    tsd = tsec.get_data()
    tva = tsec.VirtualAddress

    print("\n================ Kernel64Drv_unpacked.sys Hypervisor / SVM / IOCTL 0xC8FFC448 Audit ================")
    hv_ops = {
        "vmxon (F3 0F C7)": len(re.findall(rb"\xf3\x0f\xc7", tsd)),
        "vmxoff (0F 01 C4)": tsd.count(b"\x0f\x01\xc4"),
        "vmread (0F 78)": tsd.count(b"\x0f\x78"),
        "vmwrite (0F 79)": tsd.count(b"\x0f\x79"),
        "vmlaunch (0F 01 C2)": tsd.count(b"\x0f\x01\xc2"),
        "vmresume (0F 01 C3)": tsd.count(b"\x0f\x01\xc3"),
        "vmcall (0F 01 C1)": tsd.count(b"\x0f\x01\xc1"),
        "vmrun SVM (0F 01 D8)": tsd.count(b"\x0f\x01\xd8"),
        "vmload SVM (0F 01 DA)": tsd.count(b"\x0f\x01\xda"),
        "vmsave SVM (0F 01 DB)": tsd.count(b"\x0f\x01\xdb"),
        "vmmcall SVM (0F 01 D9)": tsd.count(b"\x0f\x01\xd9"),
        "clgi SVM (0F 01 DD)": tsd.count(b"\x0f\x01\xdd"),
        "stgi SVM (0F 01 DC)": tsd.count(b"\x0f\x01\xdc"),
    }
    for k, v in hv_ops.items():
        print(f"  {k:28s}: {v}")

    # Check strings near MySvmSvm and Generic_Driver_Entry_Type1 in .rdata
    for needle in (b"MySvmSvm", b"Generic_Driver_Entry_Type1", b"NtCreateFile", b"callback"):
        idx = raw.find(needle)
        if idx != -1:
            seg = raw[max(0, idx - 64) : min(len(raw), idx + 128)]
            strs = [m.group(0).decode("ascii", "ignore") for m in re.finditer(rb"[\x20-\x7e]{4,}", seg)]
            print(f"  Near {needle.decode()} @ {hex(idx)}: {strs}")

    # Disassemble IOCTL 0xC8FFC448 dispatcher in Kernel64Drv_unpacked.sys
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    c8_off = tsd.find(struct.pack("<I", 0xC8FFC448))
    if c8_off != -1:
        print(f"\n  --- Kernel64Drv IOCTL 0xC8FFC448 handler @ VA {hex(ib + tva + c8_off)} ---")
        s0 = max(0, c8_off - 48)
        for ins in md.disasm(tsd[s0 : min(len(tsd), c8_off + 96)], ib + tva + s0):
            print(f"    {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")

    # Disassemble vmrun / vmmcall if present
    for name, pat in (("vmrun", b"\x0f\x01\xd8"), ("vmmcall", b"\x0f\x01\xd9"), ("vmlaunch", b"\x0f\x01\xc2")):
        idx = tsd.find(pat)
        if idx != -1:
            print(f"\n  --- Kernel64Drv {name} @ VA {hex(ib + tva + idx)} ---")
            s0 = max(0, idx - 24)
            for ins in md.disasm(tsd[s0 : min(len(tsd), idx + 48)], ib + tva + s0):
                print(f"    {ins.address:016x}: {ins.mnemonic:8s} {ins.op_str}")

    pe.close()


if __name__ == "__main__":
    inspect_skt_mbr_and_bootkit()
    inspect_skt_hv_and_wsk()
    inspect_k64_hv_and_svm()
