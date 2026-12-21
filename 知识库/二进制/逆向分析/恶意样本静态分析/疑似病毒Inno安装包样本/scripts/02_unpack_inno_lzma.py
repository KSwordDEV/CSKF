# -*- coding: utf-8 -*-
import lzma, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"T:\病毒分析\疑似病毒样本"
RAW = open(os.path.join(BASE, "qbittorrent.exe"), "rb").read()
OUT = os.path.join(BASE, "unpacked")
os.makedirs(OUT, exist_ok=True)

def decomp_inno_chunked(buf, start_off, max_bytes=300000):
    stream = bytearray()
    p = start_off
    end = min(len(buf), start_off + max_bytes)
    while p < end:
        take = min(4096, end - p)
        stream.extend(buf[p:p+take])
        p += take + 4
    lz_in = bytes(stream[:5]) + b"\xff\xff\xff\xff\xff\xff\xff\xff" + bytes(stream[5:])
    return lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(lz_in)

for off in (0xFF66B, 0x110864):
    dec = decomp_inno_chunked(RAW, off, 350000)
    op = os.path.join(OUT, f"inno_block_0x{off:X}.bin")
    open(op, "wb").write(dec)
    urls = list(dict.fromkeys(m.decode("latin1","replace") for m in re.findall(rb"https?://[A-Za-z0-9._:/?=&%-]{6,}", dec)))
    u16_urls = list(dict.fromkeys(m.decode("utf-16le","replace") for m in re.findall(rb"(?:h\x00t\x00t\x00p\x00s?\x00:\x00/\x00/\x00(?:[\x20-\x7e]\x00){5,})", dec)))
    print(f"[0x{off:X}] Decompressed {len(dec):,} B | ASCII URLs={urls[:10]} | UTF16 URLs={u16_urls[:10]}")
