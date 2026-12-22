"""按文件偏移读取 Night Shift V6 的两段指令，输出带 PC 的双槽伪代码。
用法  python scripts/01_dump_vm.py NightShiftV6.exe
仅支持下述 SHA-256 对应的样本。全程只读，输出到 stdout。
"""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

BUILD = "b67250fbf31ecd96dffc5b2cd1cad843a2fd8a105f233f0f4f7599d060ffe8d8"
OPS = ("+", "-", "*", "/", "%", "^", "|", "&", "<<", ">>", "==", "<")


def slot(word, imm):
    opcode = word & 255
    dst, a, b = (f"r{(word >> n) & 15}" for n in (8, 12, 16))
    if opcode == 0:
        return ""
    if opcode == 1:
        return f"exit {dst}"
    if opcode == 2:
        expr = str(imm)
    elif opcode == 3:
        expr = a
    elif 4 <= opcode <= 27:
        # 两组算术指令仅右操作数来源不同。比较结果写入 0 或 1。
        right = b if opcode < 16 else str(imm)
        expr = f"{a} {OPS[(opcode-4) % 12]} {right}"
    elif opcode == 28:
        expr = f"M[{imm}+{a}]"
    elif opcode == 29:
        return f"M[{imm}+{a}] = {dst}"
    elif opcode == 30:
        # 此处 imm 表示模数所在的寄存器编号。
        expr = f"({a} * {b}) % r{imm}"
    elif opcode == 31:
        expr = f"{a} ? {b} : r{imm}"
    else:
        return {32: f"push {dst}", 33: f"pop {dst}", 34: f"goto {imm}",
                35: f"if !{dst} goto {imm}", 36: f"if {dst} goto {imm}",
                37: f"call {imm}", 38: "return"}[opcode]
    return f"{dst} = {expr}"


def dump(path):
    exe = Path(path).read_bytes()
    if sha256(exe).hexdigest() != BUILD:
        raise ValueError("EXE 与本题版本不符")
    for stage, rva, count in [(1, 0x9E70, 270), (2, 0xB0F0, 123)]:
        print(f"VM{stage}  RVA={rva:#x}  count={count}")
        for pc in range(count):
            offset = 0x5C00 + rva - 0x7000 + 16*pc
            # 两个操作字在前，两项附加参数在后。|| 两侧读取同一份旧状态。
            left, right, x, y = unpack_from("<4I", exe, offset)
            line = slot(left, x)
            if right:
                line += " || " + slot(right, y)
            print(f"{pc:03d}  {line}")


if __name__ == "__main__":
    dump(sys.argv[1] if len(sys.argv) > 1 else "NightShiftV6.exe")
