import os, re, hashlib
import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_64
from unicorn.x86_const import UC_X86_REG_RSP, UC_X86_REG_RIP

BASE = r"T:\病毒分析\instell_s2.0.07"
FP = os.path.join(BASE, "instell_s2.0.07.exe")
UNP = os.path.join(BASE, "unpacked")
os.makedirs(UNP, exist_ok=True)

with open(FP, "rb") as f:
    data = f.read()
pe = pefile.PE(data=data, fast_load=False)
# Layer 0: extract 0xDE77 shellcode from VA 0x14004A110 (RVA 0x4A110)
sc_off = pe.get_offset_from_rva(0x4A110)
sc = data[sc_off:sc_off+0xDE77]
with open(os.path.join(UNP, "shellcode_0xDE77.bin"), "wb") as f:
    f.write(sc)
print(f"Layer 0 extracted shellcode_0xDE77.bin ({len(sc)} B) @ file {hex(sc_off)}, SHA256={hashlib.sha256(sc).hexdigest()}")

# Layer 1: Unicorn x64 offline emulation of polymorphic decoder until PEB walk (gs:[0x60])
EMU_BASE = 0x10000000
STACK = 0x20000000
mu = Uc(UC_ARCH_X86, UC_MODE_64)
mu.mem_map(EMU_BASE, 0x100000)
mu.mem_map(STACK - 0x100000, 0x200000)
mu.mem_write(EMU_BASE, sc)
mu.reg_write(UC_X86_REG_RSP, STACK)
try:
    mu.emu_start(EMU_BASE, EMU_BASE + len(sc), count=500000)
except Exception as e:
    print(f"Layer 1 Unicorn stopped at RIP={hex(mu.reg_read(UC_X86_REG_RIP))} ({e})")
mem = bytes(mu.mem_read(EMU_BASE, len(sc)))
with open(os.path.join(UNP, "shellcode_decrypted.bin"), "wb") as f:
    f.write(mem)

# Layer 2: 20-byte repeating XOR decryption of embedded Stage-3 headerless PE
key = b"x4@e!c!bSL2AeimnwyD4"
dec = bytes(mem[i] ^ key[i % len(key)] for i in range(len(mem)))
with open(os.path.join(UNP, "stage3_xor_decrypted.bin"), "wb") as f:
    f.write(dec)
print(f"Layer 2 XOR-decrypted stage3_xor_decrypted.bin ({len(dec)} B), key={key!r}, SHA256={hashlib.sha256(dec).hexdigest()}")
for s in re.findall(rb'[\x20-\x7e]{10,}', dec[:0xc000]):
    st = s.decode('ascii', 'ignore')
    if any(k in st.lower() for k in ["mp", "powershell", "vbs", "shutdown", "jdbcc", "wshell", "temp", "public", "privilege"]):
        print("  IOC:", st)
