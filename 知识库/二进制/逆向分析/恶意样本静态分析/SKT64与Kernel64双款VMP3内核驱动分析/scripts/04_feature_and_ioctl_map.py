# -*- coding: utf-8 -*-
import datetime
import re
from pathlib import Path
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

SAMPLE4 = Path(r"T:\病毒分析\sample4")
WORK = SAMPLE4 / "_work"
SKT_EXE = SAMPLE4 / "SKT64-Release.exe"
SKT_SYS = WORK / "SKT64_rsrc_COREDRV_101.bin"
K64_EXE = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64_Fast_1.0.2.4_Release.exe"
K64_SYS = WORK / "Kernel64_Fast_1.0.2.4_Release" / "Kernel64Drv.vmp.sys"


def show_timestamps():
    print("=== PE Compile Timestamps (UTC) ===")
    for p in (SKT_EXE, SKT_SYS, K64_EXE, K64_SYS):
        pe = pefile.PE(str(p), fast_load=True)
        ts = pe.FILE_HEADER.TimeDateStamp
        dt = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        print(f"  {p.name:40s} TimeDateStamp=0x{ts:08x} ({dt})")
        pe.close()


def extract_cjk_strings(pe_path: Path, limit=160):
    raw = pe_path.read_bytes()
    pe = pefile.PE(data=raw, fast_load=True)
    # Focus on .rdata for clean UI strings
    rdata = b""
    for s in pe.sections:
        if s.Name.rstrip(b"\x00") in (b".rdata", b".data"):
            rdata += s.get_data()
    pe.close()

    found = []
    seen = set()
    # UTF-8 Chinese strings (ImGui uses UTF-8)
    for m in re.finditer(rb"(?:[\xe4-\xe9][\x80-\xbf]{2}|[\x20-\x7e]){4,120}", rdata):
        try:
            s = m.group(0).decode("utf-8")
        except UnicodeDecodeError:
            continue
        if re.search(r"[\u4e00-\u9fff]{2,}", s):
            s = s.strip()
            if s not in seen and 2 <= len(s) <= 80:
                seen.add(s)
                found.append(("utf8", s))

    # UTF-16LE Chinese strings (MFC uses UTF-16LE)
    for m in re.finditer(rb"(?:[\x00-\xff][\x4e-\x9f]|[\x20-\x7e]\x00){3,80}", rdata):
        try:
            s = m.group(0).decode("utf-16le")
        except UnicodeDecodeError:
            continue
        if re.search(r"[\u4e00-\u9fff]{2,}", s):
            s = s.strip()
            if s not in seen and 2 <= len(s) <= 80:
                seen.add(s)
                found.append(("utf16", s))

    print(f"\n=== Chinese UI/Feature Strings in {pe_path.name} (total={len(found)}, showing sample) ===")
    # Filter high-signal ARK feature keywords
    ark_rx = re.compile(
        r"(进程|线程|模块|句柄|内存|驱动|内核|回调|钩子|Hook|SSDT|Shadow|IDT|GDT|DPC|定时器|热键|"
        r"注册表|文件|磁盘|扇区|网络|端口|WFP|防火墙|服务|启动项|计划任务|镜像|签名|隐藏|保护|强杀|"
        r"结束|卸载|摘除|暂停|恢复|注入|转储|Dump|反汇编|符号|PDB|蓝屏|清空|痕迹|驱动加载|反调试|"
        r"对象|过滤|Minifilter|微过滤|内核对象|驱动对象|设备对象|系统线程|IOCTL|消息钩子|窗口|权限|令牌)"
    )
    high = [s for _, s in found if ark_rx.search(s)]
    print(f"  High-signal ARK strings: {len(high)}")
    for s in high[:limit]:
        print("   ", s)


def inspect_skt_driver_loader():
    print("\n=== SKT64-Release.exe Driver Loader & Resource Strings ===")
    raw = SKT_EXE.read_bytes()
    for pat in (b"COREDRV", b"ArkDrv64", b"SKT64", b"CreateService", b"StartService"):
        for enc_pat, enc in ((pat, "ascii"), (pat.decode().encode("utf-16le"), "utf16")):
            pos = 0
            cnt = 0
            while True:
                idx = raw.find(enc_pat, pos)
                if idx == -1 or cnt >= 5:
                    break
                seg = raw[max(0, idx - 32) : min(len(raw), idx + 80)]
                if enc == "ascii":
                    t = re.sub(rb"[^\x20-\x7e]+", b" ", seg).decode("ascii", "ignore")
                else:
                    t = re.sub(r"[^\x20-\x7e\u4e00-\u9fff]+", " ", seg.decode("utf-16le", "ignore"))
                print(f"  [{pat.decode()}/{enc}@{hex(idx)}] {t}")
                pos = idx + len(enc_pat)
                cnt += 1


def inspect_k64_driver_client_and_urldownload():
    print("\n=== Kernel64 DriverClient / DriverLoader / ClearDriver / URLDownload Strings ===")
    raw = K64_EXE.read_bytes()
    for needle in ("DriverClient", "DriverLoader", "ClearDriver", "PiDDB", "MmUnloaded", "Kernel64Link", "Kernel64Drv", "0xC8FF", "URLDownload", "RemotePdb", "syssrv"):
        for enc_pat, enc in ((needle.encode("ascii"), "ascii"), (needle.encode("utf-16le"), "utf16")):
            pos = 0
            cnt = 0
            while True:
                idx = raw.find(enc_pat, pos)
                if idx == -1 or cnt >= 4:
                    break
                seg = raw[max(0, idx - 24) : min(len(raw), idx + 96)]
                if enc == "ascii":
                    t = re.sub(rb"[^\x20-\x7e]+", b" ", seg).decode("ascii", "ignore")
                else:
                    t = re.sub(r"[^\x20-\x7e\u4e00-\u9fff]+", " ", seg.decode("utf-16le", "ignore"))
                print(f"  [{needle}/{enc}@{hex(idx)}] {t}")
                pos = idx + len(enc_pat)
                cnt += 1


def main():
    show_timestamps()
    inspect_skt_driver_loader()
    inspect_k64_driver_client_and_urldownload()
    extract_cjk_strings(SKT_EXE, limit=120)
    extract_cjk_strings(K64_EXE, limit=120)


if __name__ == "__main__":
    main()
