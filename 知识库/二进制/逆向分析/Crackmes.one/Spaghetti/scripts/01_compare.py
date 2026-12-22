# SPDX-License-Identifier: MIT
"""Spaghetti 两平台样本的只读结构统计。只接受报告记录的四个文件。
Python 3.9+，仅用标准库。参数顺序为发布 ELF、发布 PE、可选的展开 ELF、展开 PE。
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct

SAMPLES = {
    "linux_original": "f18b1c8344a90a76a5c2974c693ab125411f18c8e630796b66e7569180b03a84",
    "windows_original": "f80f946a259c2f011d62aac015e24c569dbcf09716d503cf5c3a2f62e125547a",
    "linux_expanded": "53b658b5ffee8239948930caa65a6fb802def87b1e6b27373c70bf7c830f123e",
    "windows_expanded": "28b1b49ec802ad42ff594c13d38466fe5be11653f45668ca548c64ebe2419874",
}


def u(data, pos, fmt):
    return struct.unpack_from("<" + fmt, data, pos)


def string(data, pos):
    return data[pos:data.index(b"\0", pos)].decode("ascii")


def entropy(data):
    n = len(data)
    return round(-sum((v/n) * math.log2(v/n) for v in Counter(data).values()), 4)


def elf(data):
    # ELF64 文件头的两个表偏移在 32 和 40 字节处，54 字节处起为各表的项长、项数等。
    ph, sh = u(data, 32, "QQ")
    psize, pn, ssize, sn, strings = u(data, 54, "HHHHH")
    result = {"program_headers": pn, "section_headers": sn, "load_segments": 0,
              "interpreter": None, "needed_count": None}
    for i in range(pn):
        kind, flags, off, va, _, fs, ms, _ = u(data, ph+i*psize, "IIQQQQQQ")
        # 1、3、2、4 分别是 LOAD、INTERP、DYNAMIC、NOTE。动态表缺失时保留 None。
        if kind == 1:
            result["load_segments"] += 1
        if kind == 3:
            result["interpreter"] = string(data, off)
        if kind == 2:
            result["needed_count"] = 0
            # 每项是 64 位标签和值。遇到 DT_NULL 终止，只统计 DT_NEEDED 并保存 DT_FLAGS_1。
            for tag, value in struct.iter_unpack("<QQ", data[off:off+fs]):
                if tag == 0:
                    break
                if tag == 1:
                    result["needed_count"] += 1
                if tag == 0x6ffffffb:
                    result["flags_1"] = hex(value)
        if kind == 4 and data[off+12:off+16] == b"GNU\0" and u(data, off+8, "I")[0] == 3:
            result["build_id"] = data[off+16:off+fs].hex()
    sections = {}
    if not sn:
        return result, sections
    # e_shstrndx 指向节名字符串表所在的节头，sh_offset 字段在该项内偏移 24。
    names = u(data, sh+ssize*strings+24, "Q")[0]
    for i in range(1, sn):
        namepos, typ, _, _, start, length = u(data, sh+ssize*i, "IIQQQQ")
        name = string(data, names+namepos)
        if typ == 8:  # SHT_NOBITS
            if name == ".bss":
                result["bss_bytes"] = length
        else:
            sections[name] = data[start:start+length]
    result["compiler_note"] = string(sections[".comment"], 0)
    result["rela_types"] = dict(Counter(str(info & 0xffffffff) for _, info, _ in
                                        struct.iter_unpack("<QQq", sections[".rela.dyn"])))
    # 本样本使用 32 位记录长度，.eh_frame_hdr 的计数编码为 udata4。
    frame = sections[".eh_frame"]
    pos = cie = fde = 0
    while pos+4 <= len(frame):
        size = u(frame, pos, "I")[0]
        if size == 0:
            break
        if u(frame, pos+4, "I")[0] == 0:
            cie += 1
        else:
            fde += 1
        pos += size+4
    result["unwind"] = {"cie": cie, "fde": fde,
                        "header_count": u(sections[".eh_frame_hdr"], 8, "I")[0]}
    return result, sections


def pe(data):
    # DOS 头的 e_lfanew 在 0x3c。跳过 4 字节 PE 标记和 20 字节 COFF 头即为可选头。
    nt = u(data, 60, "I")[0]
    _, count, _, sym, nsyms, optsize, _ = u(data, nt+4, "HHIIIHH")
    opt = nt+24
    sections, ranges, end = {}, {}, 0
    result = {"section_count": count, "image_bytes": u(data, opt+56, "I")[0],
              "coff_symtab_pointer": sym, "coff_symbols": nsyms}
    for i in range(count):
        name, vsize, va, raw, off = u(data, opt+optsize+40*i, "8sIIII")
        name = name.rstrip(b"\0").decode("ascii")
        ranges[name] = (va, vsize, off)
        end = max(end, off+raw)
        # 仅保留有文件内容的有效部分，排除磁盘对齐填充和虚拟零填充。
        sections[name] = data[off:off+min(raw, vsize)]
        if name == ".bss":
            result["bss_bytes"] = vsize
    result["raw_section_names"] = list(sections)
    # 本题两个 PE 在最后一个节后都恰有 14 字节。直接测量，避免沿用发布版越界的 COFF 指针。
    result["tail_bytes"] = len(data)-end
    result["coff_tail_length"] = u(data, end, "I")[0]
    result["tail_label"] = string(data, end+4)

    def file_position(rva):
        for va, size, pos in ranges.values():
            if va <= rva < va+size:
                return pos+rva-va
        raise ValueError("RVA 超出本样本节范围")

    # PE32+ 的数据目录始于可选头偏移 112，第二个目录项为导入表。
    pos = file_position(u(data, opt+120, "I")[0])
    dlls = {}
    while True:
        lookup, _, _, name, address = u(data, pos, "IIIII")
        if not name:
            break
        # 导入描述符长 20 字节。没有单独的查找表时读取 IAT，每个 64 位表项占 8 字节。
        start = file_position(lookup or address)
        n = 0
        while u(data, start+n*8, "Q")[0]:
            n += 1
        dlls[string(data, file_position(name))] = n
        pos += 20
    result["import_counts"] = dlls
    result["import_total"] = sum(dlls.values())
    if ".pdata" in sections:
        # 每条 x64 RUNTIME_FUNCTION 含起点、终点与展开信息三个 RVA。
        entries = list(struct.iter_unpack("<III", sections[".pdata"]))
        code, csize, _ = ranges[".text"]
        unwind, usize, _ = ranges[".xdata"]
        result["unwind"] = {
            "records": len(entries),
            "contained": sum(code <= a < b <= code+csize and unwind <= p < unwind+usize
                             for a, b, p in entries),
            "ordered_disjoint": all(x[1] <= y[0] for x, y in zip(entries, entries[1:])),
        }
    return result, sections


def matches(src, dst, size):
    # 只对源节按 size 对齐，末尾不足一块的内容不参与。目标节允许任意起点。
    chunks = [src[i:i+size] for i in range(0, len(src)-size+1, size)]
    return {"full_blocks": len(chunks), "distinct": len(set(chunks)),
            "found": sum(block in dst for block in chunks)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("samples", nargs="+", type=Path)
    files = cli.parse_args().samples
    if len(files) not in (2, 4):
        cli.error("请按顺序指定两个发布样本，或再附两个展开样本")
    report, expanded = {}, []
    for (key, expected), path in zip(SAMPLES.items(), files):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected:
            cli.error(f"{key} 文件指纹不符，请检查文件版本和顺序")
        info, sections = (elf if key.startswith("linux") else pe)(data)
        info.update(sha256=digest, file_bytes=len(data), entropy=entropy(data))
        if key.endswith("_expanded"):
            expanded.append(sections)
            for name in (".text", ".data"):
                content = sections[name]
                info[name] = {"bytes": len(content), "entropy": entropy(content),
                              "file_percent": round(len(content)*100/len(data), 4)}
        report[key] = info
    if expanded:
        a, b = expanded
        report["comparison"] = {
            name: {str(n): {"ELF_to_PE": matches(a[name], b[name], n),
                            "PE_to_ELF": matches(b[name], a[name], n)} for n in (256,4096)}
            for name in (".text", ".data")
        }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
