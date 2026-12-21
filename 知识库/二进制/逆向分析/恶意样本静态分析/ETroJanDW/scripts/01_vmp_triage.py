import os, math, hashlib
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

FP = r"T:\病毒分析\ETroJanDW\ETroJanDW.exe"
with open(FP, "rb") as f:
    data = f.read()

def ent(b):
    if not b: return 0.0
    freq = [0]*256
    for x in b: freq[x] += 1
    n = len(b)
    return -sum((c/n)*math.log2(c/n) for c in freq if c)

pe = pefile.PE(data=data, fast_load=False)
print(f"ETroJanDW.exe: {len(data)} B | MD5={hashlib.md5(data).hexdigest()} | SHA256={hashlib.sha256(data).hexdigest()}")
print(f"Arch=x86 | ImageBase={hex(pe.OPTIONAL_HEADER.ImageBase)} | EP_RVA={hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint)} | SizeOfImage={hex(pe.OPTIONAL_HEADER.SizeOfImage)}")
for s in pe.sections:
    nm = s.Name.rstrip(b'\x00').decode('latin1','replace')
    print(f"  {nm:8s} VA={hex(s.VirtualAddress):10s} VSize={hex(s.Misc_VirtualSize):10s} RawOff={hex(s.PointerToRawData):10s} RawSize={hex(s.SizeOfRawData):10s} Ent={ent(s.get_data()):.2f}")
ep_off = pe.get_offset_from_rva(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
md = Cs(CS_ARCH_X86, CS_MODE_32)
print("EP Disassembly (VMProtect 3.x stub):")
for i, ins in enumerate(md.disasm(data[ep_off:ep_off+64], pe.OPTIONAL_HEADER.ImageBase + pe.OPTIONAL_HEADER.AddressOfEntryPoint)):
    if i >= 12: break
    print(f"  0x{ins.address:08x}: {ins.mnemonic} {ins.op_str}")
