# -*- coding: utf-8 -*-
"""
10_inspect_jianxiaquan.py - Deep static analysis of unpacked 健侠全粉丝专用.exe (84.6 MB).
Inspects sections, embedded PE/ZIP/RAR/7z/shellcode blobs, E-Language support libraries,
user strings (GBK & ASCII), URLs/IPs/domains, registry keys, commands, DLL imports,
and VMP0 redirects in .text.
"""
import math
from collections import Counter
import os
import re
import struct
import sys
import pefile
import capstone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PATH = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    sample = data[:1048576]
    cnt = Counter(sample)
    n = len(sample)
    return -sum((c / n) * math.log2(c / n) for c in cnt.values())


def main():
    raw = open(PATH, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase
    print("=" * 80)
    print(f"UNPACKED: jianxiaquan_unpacked.exe | Size={len(raw):,} bytes | IB=0x{ib:08X}")

    sec_map = {}
    print("\n[Sections]")
    for s in pe.sections:
        name = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        d = s.get_data()
        nz = len(d) - d.count(0)
        sec_map[name] = (ib + s.VirtualAddress, d)
        print(f"  {name:<10} VA=0x{s.VirtualAddress:08X} VSize=0x{s.Misc_VirtualSize:08X} RawSize=0x{s.SizeOfRawData:08X} NonZero={nz:,} Ent={shannon_entropy(d):.3f}")

    # Search for embedded PE (MZ + PE\0\0) in .rdata, .data, .rsrc, .text
    print("\n[Embedded PE / Archives in .text/.rdata/.data/.rsrc]")
    for sname in (".text", ".rdata", ".data", ".rsrc"):
        va, d = sec_map[sname]
        # MZ
        idx = 0
        mzs = []
        while True:
            idx = d.find(b"MZ", idx)
            if idx == -1:
                break
            if idx + 0x40 < len(d):
                lfa = struct.unpack_from("<I", d, idx + 0x3C)[0]
                if 0x40 <= lfa <= 0x400 and idx + lfa + 4 <= len(d) and d[idx + lfa:idx + lfa + 4] == b"PE\x00\x00":
                    mzs.append(va + idx)
            idx += 2
        if mzs:
            print(f"  {sname}: Embedded PEs ({len(mzs)}) -> {[hex(x) for x in mzs[:20]]}")
        for magic_name, magic in [("ZIP/PK", b"PK\x03\x04"), ("RAR", b"Rar!\x1a\x07"), ("7z", b"7z\xbc\xaf\x27\x1c"), ("ZLIB", b"\x78\x9c")]:
            cnt = d.count(magic)
            if cnt:
                first = d.find(magic)
                print(f"  {sname}: {magic_name} count={cnt} (first @ 0x{va + first:08X})")

    # Inspect .rdata and .data for URLs, IPs, DLL names, E-Language support libs, and user strings
    rdata_va, rdata = sec_map[".rdata"]
    data_va, ddata = sec_map[".data"]
    comb = rdata + ddata

    urls = sorted(set(re.findall(rb"https?://[A-Za-z0-9._:/?&=+%#-]{4,}", comb)))
    ips = sorted(set(re.findall(rb"\b(?:\d{1,3}\.){3}\d{1,3}\b", comb)))
    print(f"\n[URLs in .rdata/.data] ({len(urls)})")
    for u in urls[:50]:
        print(" ", u.decode("latin1", errors="replace"))
    print(f"\n[IPs in .rdata/.data] ({len(ips)})")
    for ip in ips[:30]:
        print(" ", ip.decode("latin1", errors="replace"))

    # Find all DLL / EXE / SYS / BAT / VBS / PS1 references in .rdata/.data
    files = sorted(set(re.findall(rb"[A-Za-z0-9_\\/:.-]{2,80}\.(?:dll|exe|sys|bat|cmd|vbs|ps1|reg|ini|dat|tmp|bin|txt)\x00", comb, re.I)))
    print(f"\n[Referenced Files / DLLs in .rdata/.data] ({len(files)})")
    for f in files[:100]:
        print(" ", f[:-1].decode("latin1", errors="replace"))

    # Extract E-Language user strings from start of .rdata (first 0x40000 bytes)
    # Specifically filter out krnln boilerplate!
    print("\n[User-Defined Strings & APIs in .rdata (first 0x30000 bytes, filtered)]")
    pos = 0
    limit = min(0x30000, len(rdata))
    interesting_user = []
    seen = set()
    kw = re.compile(
        r"(scs|健侠|粉丝|微信|公众号|付费|卡密|密码|注册|验证|拉黑|锁|解锁|磁盘|驱动|蓝屏|重启|关机|格式化|删除|破坏|加密|解密|病毒|木马|后门|注入|提权|管理员|权限|进程|服务|启动|注册表|系统|文件|目录|网络|连接|下载|上传|服务器|端口|命令|执行|壳|保护|调试|虚拟机|沙箱|杀毒|360|火绒|电脑管家|Defender|http|https|ftp|\.exe|\.dll|\.sys|\.bat|cmd|powershell|reg|schtasks|bcdedit|vssadmin|taskkill|netsh|icacls|PhysicalDrive|MBR|CreateProcess|VirtualAlloc|WriteProcessMemory|CreateRemoteThread|LoadLibrary|GetProcAddress|WinExec|ShellExecute|RegSetValue|OpenSCManager|CreateService|AdjustTokenPrivileges|NtRaiseHardError|RtlAdjustPrivilege|SetWindowsHookEx|keybd_event|mouse_event|BitBlt|URLDownload|InternetOpen|WinHttp|WSAStartup|socket|connect|send|recv)",
        re.I,
    )
    while pos < limit:
        end = rdata.find(b"\x00", pos)
        if end == -1:
            break
        seg = rdata[pos:end]
        if 3 <= len(seg) <= 200:
            try:
                txt = seg.decode("gbk")
                if all(32 <= ord(c) < 127 or "\u4e00" <= c <= "\u9fff" or c in "\r\n\t，。！？：；（）【】《》、\\/:._-+=!@#$%^&*()[]{}|;'\",.<>?~` " for c in txt):
                    if kw.search(txt) and txt not in seen:
                        seen.add(txt)
                        interesting_user.append((rdata_va + pos, txt))
            except Exception:
                pass
        pos = end + 1

    print(f"  Matched {len(interesting_user)} user strings (showing up to 120):")
    for va, txt in interesting_user[:120]:
        print(f"  0x{va:08X}: {txt!r}")

    # Also check how many VMP redirects exist in .text
    text_va, text_data = sec_map[".text"]
    vmp0_va, vmp0_d = sec_map[".vmp0"]
    vmp0_end = vmp0_va + len(vmp0_d)
    vmp_redirects = []
    for off in range(0, len(text_data) - 5):
        op = text_data[off]
        if op in (0xE8, 0xE9):
            rel = struct.unpack_from("<i", text_data, off + 1)[0]
            va = text_va + off
            tgt = (va + 5 + rel) & 0xFFFFFFFF
            if vmp0_va <= tgt < vmp0_end:
                vmp_redirects.append((va, "call" if op == 0xE8 else "jmp", tgt))
    print(f"\n[VMP0 Redirects in .text] total={len(vmp_redirects)}")
    for va, mn, tgt in vmp_redirects[:25]:
        print(f"  0x{va:08X}: {mn:<4} 0x{tgt:08X}")


if __name__ == "__main__":
    main()
