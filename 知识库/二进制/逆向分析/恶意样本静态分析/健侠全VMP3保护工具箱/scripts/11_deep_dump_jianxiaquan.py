# -*- coding: utf-8 -*-
"""
11_deep_dump_jianxiaquan.py - Exhaustive static extraction of jianxiaquan_unpacked.exe:
1. Full E-Language DLL API import list (0x005E6E00..0x005E8C00).
2. Complete categorized user-string dump across all of .rdata and .data.
3. Inspection of ZLIB streams and high-entropy / Base64 blobs in .rdata/.data.
Saves full dump to T:\\病毒分析\\sample1\\unpacked\\jianxiaquan_strings_full.txt
and prints the most critical findings to stdout.
"""
import base64
import os
import re
import struct
import sys
import zlib
import pefile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PATH = r"T:\病毒分析\sample1\unpacked\jianxiaquan_unpacked.exe"
OUT_TXT = r"T:\病毒分析\sample1\unpacked\jianxiaquan_strings_full.txt"


def extract_cstrings(data: bytes, base_va: int):
    res = []
    pos = 0
    n = len(data)
    while pos < n:
        end = data.find(b"\x00", pos)
        if end == -1:
            break
        seg = data[pos:end]
        if 2 <= len(seg) <= 1024:
            try:
                s = seg.decode("gbk")
                # Check printable ratio
                ok = sum(1 for c in s if 32 <= ord(c) < 127 or "\u4e00" <= c <= "\u9fff" or c in "\r\n\t，。！？：；（）【】《》、·—…“”‘’")
                if ok == len(s) and len(s.strip()) >= 2:
                    res.append((base_va + pos, s))
            except Exception:
                pass
        pos = end + 1
    return res


def main():
    raw = open(PATH, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    ib = pe.OPTIONAL_HEADER.ImageBase

    sec_map = {}
    for s in pe.sections:
        nm = s.Name.rstrip(b"\x00").decode("latin1", errors="replace")
        sec_map[nm] = (ib + s.VirtualAddress, s.get_data())

    rdata_va, rdata = sec_map[".rdata"]
    data_va, ddata = sec_map[".data"]

    # 1. Extract E-Language DLL command table (0x005E6E00..0x005E8C00)
    dll_area = rdata[0x0E00:0x2C00]
    dll_strs = extract_cstrings(dll_area, rdata_va + 0x0E00)
    print(f"=== [1] E-Language External DLL Commands Area ({len(dll_strs)} entries) ===")
    dlls = [s for _, s in dll_strs if s.lower().endswith((".dll", ".exe", ".drv"))]
    apis = [s for _, s in dll_strs if not s.lower().endswith((".dll", ".exe", ".drv")) and re.match(r"^[A-Za-z_][A-Za-z0-9_@]+$", s)]
    print(f"  DLLs ({len(dlls)}): {', '.join(sorted(set(dlls)))}")
    print(f"  APIs ({len(apis)}):")
    for i in range(0, len(apis), 6):
        print("   ", ", ".join(apis[i:i+6]))

    # 2. Extract ALL strings from .rdata (0x005E6000 .. end of .rdata)
    all_rdata_strs = extract_cstrings(rdata, rdata_va)
    # Find where krnln / MFC boilerplate starts (usually after user strings!)
    # Let's dump all strings to file AND categorize the interesting ones!
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        for va, s in all_rdata_strs:
            f.write(f"0x{va:08X}\t{s!r}\n")
    print(f"\n[+] Saved {len(all_rdata_strs)} total .rdata strings to {OUT_TXT}")

    # Categorize security-relevant strings across ALL of .rdata
    cats = {
        "ANTI_ANALYSIS_VM_DBG_AV": re.compile(r"(Olly|x32dbg|x64dbg|IDA|HRSword|vmtools|vm3d|VGAuth|VBox|Sandbox|ProcessHacker|Wireshark|Fiddler|PCHunter|360|火绒|电脑管家|金山|安全卫士|杀毒|调试|虚拟机|沙箱|抓包|破解|反编译|拉黑|盗版|封号|违规|监控)", re.I),
        "NETWORK_C2_AUTH_QQ_WX": re.compile(r"(http://|https://|ftp://|\.com|\.cn|\.net|\.top|\.xyz|\.vip|api\.|qq\.com|weixin|wechat|公众号|粉丝|付费|卡密|授权|激活|验证|服务器|联网|心跳|登录|会员|机器码|硬件码|scs\.dll|User-Agent|POST|GET |Cookie|Authorization|token|sign|key|aes|rc4|md5|base64)", re.I),
        "DESTRUCTIVE_MALICIOUS_SYS": re.compile(r"(PhysicalDrive|MBR|GPT|VBR|蓝屏|BSOD|NtRaiseHardError|RtlAdjustPrivilege|SeShutdownPrivilege|SeDebugPrivilege|format |diskpart|bcdedit|vssadmin|wbadmin|cipher|schtasks|reg add|reg delete|net user|net localgroup|icacls|takeown|attrib|del /|rd /s|rmdir|taskkill|sc create|sc delete|sc stop|sc config|SetWindowsHook|WriteProcessMemory|CreateRemoteThread|VirtualAllocEx|NtUnmapViewOfSection|ZwTerminateProcess|ZwShutdownSystem|LockWorkStation|BlockInput|SwapMouseButton|ShellExecute|WinExec|cmd\.exe|cmd /c|powershell|wscript|cscript|mshta|certutil|bitsadmin|rundll32|regsvr32|startup|CurrentVersion\\Run|Winlogon|Image File Execution|DisallowRun|DisableTaskMgr|DisableRegistryTools|DisableCMD|NoRun|NoControlPanel|Policies\\System|Policies\\Explorer)", re.I),
        "BASE64_OR_HEX_BLOBS": re.compile(r"^[A-Za-z0-9+/]{28,}={0,2}$"),
    }

    for cname, pat in cats.items():
        hits = []
        seen = set()
        for va, s in all_rdata_strs:
            if pat.search(s) and s not in seen:
                # Skip obvious MFC/krnln boilerplate
                if any(b in s for b in ("系统核心支持库", "Microsoft Visual C++", "CCmdTarget", "CTemp", "Afx")):
                    continue
                seen.add(s)
                hits.append((va, s))
        print(f"\n=== [{cname}] ({len(hits)} unique hits, showing up to 80) ===")
        for va, s in hits[:80]:
            print(f"  0x{va:08X}: {s[:160]!r}")

    # 3. Check ZLIB streams in .rdata
    print("\n=== [ZLIB Streams in .rdata] ===")
    idx = 0
    z_cnt = 0
    while True:
        idx = rdata.find(b"\x78\x9c", idx)
        if idx == -1:
            break
        try:
            d = zlib.decompress(rdata[idx:idx + 0x200000])
            if len(d) >= 32:
                z_cnt += 1
                preview = d[:80].replace(b"\x00", b".")
                print(f"  ZLIB #{z_cnt} @ 0x{rdata_va + idx:08X}: decompressed {len(d):,} bytes | head={preview[:60]!r}")
        except Exception:
            pass
        idx += 2

    # 4. Also scan .data for suspicious strings (like decrypted configs or URLs)
    data_strs = extract_cstrings(ddata, data_va)
    print(f"\n=== [Notable strings in .data] (total={len(data_strs)}) ===")
    shown = 0
    for va, s in data_strs:
        if any(p.search(s) for p in (cats["ANTI_ANALYSIS_VM_DBG_AV"], cats["NETWORK_C2_AUTH_QQ_WX"], cats["DESTRUCTIVE_MALICIOUS_SYS"])):
            if not any(b in s for b in ("Microsoft", "Afx", "CTemp", "CWin", "COle")):
                print(f"  0x{va:08X}: {s[:160]!r}")
                shown += 1
                if shown >= 50:
                    break


if __name__ == "__main__":
    main()
